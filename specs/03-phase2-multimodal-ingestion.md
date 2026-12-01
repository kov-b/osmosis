# Spec 03: Phase 2 — Multimodal Social Link Ingestion Pipeline & SSE Triage

> **Phase:** Act II — Phase 2 (Weeks 4–5)  
> **Branch:** `feat/phase-2-multimodal-ingestion`  
> **Status:** Active  
> **Gate Target:** Gate 2 (URL canonicalizer + SHA-256 30-day cache, Upstash Redis/ARQ + thin-client async worker, SSE `/v1/jobs/{id}/stream`, X/IG/YouTube extractors + Whisper ASR + Gemini 4 Carbon Vision OCR, graceful Tier-2 `needs_user_assist` fallback with zero crashes, HITL triage approval)

---

## 1. Architectural Contracts

### 1.1 Tier 0: URL Canonicalizer, SSRF Guard & SHA-256 Cache (`apps/ai-engine/ingestion/url_router.py`)
1. **SSRF & Scheme Defense:**
   - Permits strictly `http` and `https` schemes (upgrades `http` → `https` on canonical social hosts).
   - Rejects `localhost`, loopback (`127.0.0.0/8`, `::1`), RFC1918 private networks (`10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`), link-local metadata (`169.254.0.0/16`), and raw IP literals with typed `UnsafeUrlError` (`400 Bad Request`).
2. **Canonical Normalization:**
   - Lowercases scheme + hostname; strips `www.` and `m.` prefixes on supported social domains; normalizes `twitter.com` → `x.com`; normalizes `youtu.be/<id>` and `youtube.com/shorts/<id>` consistently; normalizes `/reels/<id>` → `/reel/<id>`.
   - Strips tracking query parameters (`igsh`, `igshid`, `utm_*`, `fbclid`, `gclid`, `s`, `t`, `si`, `feature`, `ref`, `ref_src`) and URL fragments (`#...`), sorting any retained semantic query params (`v` on YouTube `watch`).
3. **SHA-256 `url_hash` Cache (`30`-Day TTL):**
   - Computes `url_hash = sha256(canonical_url.encode("utf-8")).hexdigest()`.
   - Stores extracted raw bundle (`transcript`, `ocr_text`, `caption`, `source_type`) with a `30`-day TTL so repeated pastes skip network/media extraction (`cache_hit = True`) while still running per-user slotting & HITL triage.

### 1.2 Tier 1: Platform Extractors (`x_extractor.py`, `ig_extractor.py`, `ocr.py`)
- **`x_extractor.py`:**
  - `MOCK_AI=true`: Deterministic thread extraction fixture; simulates blocked/protected account when URL path contains `/private` or `protected` or `?blocked=1`.
  - `MOCK_AI=false`: Queries X syndication JSON (`cdn.syndication.twimg.com/tweet-result`) with `publish.twitter.com/oembed` fallback via `httpx.AsyncClient` (`timeout=10s`), raising `Tier1ExtractionBlockedError` on `401/403/404/429` or empty protected payloads.
- **`ig_extractor.py` + `ocr.py`:**
  - `MOCK_AI=true`: Deterministic `[ASR]` + `[Vision OCR]` multimodal extraction for public Instagram Reels and YouTube Shorts/videos; raises `Tier1ExtractionBlockedError` on private/login-walled URLs (`/private`, `login`, `?private=1`, unreachable mock domains).
  - `MOCK_AI=false`: Runs `yt-dlp` metadata/caption fetch + optional `FFmpeg` (`16 kHz` mono WAV → Whisper ASR; `3–5` scene-change keyframes → `ocr.py` invoking **Gemini 4 Carbon** Vision via `LLMAdapter`), strictly deleting temp media files inside `finally`. Any private link, login wall, rate limit, or missing media stream raises `Tier1ExtractionBlockedError` rather than crashing.

### 1.3 Tier 2: Graceful `needs_user_assist` Fallback (`ADR-004`)
- When Tier 1 raises `Tier1ExtractionBlockedError` (private account, login wall, CORS/rate-limit block, timeout):
  - Job transitions cleanly to `stage = "needs_user_assist"` with human-readable `assist_reason` and **HTTP `200` / clean SSE event** (`zero 500 crashes`).
  - Client renders inline **Tier-2 User Assist Dropzone** allowing the user to paste caption/transcript text, drop a screenshot file (client/server OCR text), or submit a brief voice-note transcript (`POST /v1/jobs/{job_id}/assist`).
  - Resuming immediately advances the job through `validating → slotting → ready_for_triage`.

### 1.4 Async Orchestration, Upstash Redis/ARQ & SSE Progress Stream (`worker.py`, `ingestion_routes.py`)
- **Job Stages:**
  `queued → extracting → (needs_user_assist) → validating → slotting → ready_for_triage → (approved | rejected)`
- **Queue Modes:**
  - `USE_REDIS_QUEUE=true`: Enqueues `run_ingestion_job` onto **ARQ + Upstash Redis** (`WorkerSettings`) and stores job snapshots + `30`-day `url_hash` cache in Redis.
  - `USE_REDIS_QUEUE=false` (thin-client `dev-lite` & CI default): Dispatches `asyncio.create_task` in-process with `asyncio.Event` / subscriber queues and SQLite/in-memory `30`-day `url_hash` cache.
- **Endpoints:**
  1. `POST /v1/captures/url` (`202 Accepted`) → `{ job_id, canonical_url, url_hash, source_type, stage, cache_hit }`.
  2. `GET /v1/jobs/{job_id}` → current `IngestionJobOut` snapshot (enforcing `X-User-Id` tenant ownership; `404` on cross-tenant read).
  3. `GET /v1/jobs/{job_id}/stream` → `text/event-stream` SSE emitting `event: stage` JSON frames (`extracting`, `needs_user_assist`, `validating`, `slotting`, `ready_for_triage`) until terminal/interrupt stage.
  4. `POST /v1/jobs/{job_id}/assist` → submits Tier-2 user-assisted caption/screenshot/voice text and resumes pipeline to `ready_for_triage`.
  5. `POST /v1/jobs/{job_id}/triage` → mandatory **HITL Commit Gate (`ADR-003`)**: approves (with optional user edits to title/domain/slot/primitive) or rejects the staged proposal, routing approved atoms through Phase 1's **Slot Capacity Governor**!

---

## 2. Automated Gate 2 Verifiers (Definition of Done)
1. **Unit & Security Suite (`apps/ai-engine/tests/test_ingestion_pipeline.py`):**
   - URL canonicalization strips `?igsh=`, `?utm_*`, normalizes X/IG/YouTube variants to identical `url_hash`, and blocks SSRF (`http://127.0.0.1`, `http://169.254.169.254/latest/meta-data/`, `http://10.0.0.1`, `file:///etc/passwd`).
   - `30`-day `url_hash` cache hit skips duplicate extraction (`cache_hit=True`).
   - X, IG Reel, and YouTube links stream exact stage sequence `extracting → validating → slotting → ready_for_triage` over SSE (`/v1/jobs/{id}/stream`) and never mutate routine state until `POST /v1/jobs/{id}/triage` (`action="approve"`).
   - Private/login-walled URLs transition cleanly to `needs_user_assist` with zero exceptions, then complete via `POST /v1/jobs/{id}/assist`.
   - Cross-user `X-User-Id` access to another tenant's job returns `404`.
2. **Playwright E2E Suite (`apps/web/tests/e2e/phase2-ingestion.spec.ts`):**
   - Pastes X, IG Reel, and YouTube URLs in the UI, observes live pipeline progress reaching **HITL Triage Review**, approves proposal into Today's Flow.
   - Pastes a private IG Reel URL, verifies **Tier-2 User Assist Dropzone** appears cleanly without error crash, drops/pastes assisted caption, approves at Triage, and passes `@axe-core/playwright` WCAG 2.1 AA scan!
