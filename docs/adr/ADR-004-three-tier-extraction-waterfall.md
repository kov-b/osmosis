# ADR-004: 3-Tier Multimodal Extraction Waterfall & Anti-Scraping Resilience

- **Status:** Accepted
- **Date:** 2026-11-30
- **Deciders:** Principal Applied AI & Full-Stack Systems Engineer (Osmosis Act II Phase 2)
- **Phase:** Act II — Phase 2

---

## 1. Context

Users primarily save actionable protocols from **Instagram Reels**, **X/Twitter threads**, and **YouTube Shorts/videos**. Extracting structured text from social platforms faces four operational realities:
1. **Volatile Platform Anti-Bot Defenses:** Instagram and X frequently rotate GraphQL tokens, rate-limit unauthenticated cloud egress IPs, or gate posts behind login walls.
2. **Silent Visual Reels:** Many high-signal fitness, skincare, and productivity Reels contain background music only, placing 100% of the protocol inside rapid on-screen text overlays invisible to audio-only ASR.
3. **Duplicate Tracking Links:** Shared Reels and tweets append per-sharer tracking parameters (`?igsh=...`, `?utm_source=...`, `?s=20&t=...`), causing naive URL caches to miss identical underlying videos and waste ASR/Vision tokens.
4. **SSRF & Untrusted Content Risks:** Accepting arbitrary user URLs introduces Server-Side Request Forgery (SSRF) risks against internal cloud metadata endpoints (`169.254.169.254`) and prompt-injection payloads embedded in captions or OCR overlays.

---

## 2. Decision

We architect social media intake as a **3-Tier Resilient Waterfall** (`apps/ai-engine/ingestion/`) decoupled behind an async worker (`ARQ` + Upstash Redis in cloud; thin-client `asyncio` worker in `dev-lite`) streaming live stage transitions via Server-Sent Events (`SSE`):

### Tier 0: SSRF Firewall, URL Canonicalization & 30-Day `url_hash` Cache
- Rejects private/loopback/link-local IP ranges and non-`http(s)` schemes before any socket opens.
- Strips tracking query parameters (`igsh`, `utm_*`, `fbclid`, `s`, `t`, `si`) and normalizes host/path variants (`twitter.com` → `x.com`, `/reels/` → `/reel/`, `youtu.be/` → `youtube.com/watch?v=`).
- Computes `SHA-256(canonical_url)` (`url_hash`) against a `30`-day TTL extraction cache so duplicate links resolve in `< 5 ms` at `$0.00` media/vision cost.

### Tier 1: Best-Effort Public Multimodal Extraction
- **X/Twitter (`x_extractor.py`):** Queries public syndication/oEmbed endpoints with bounded timeouts (`10 s`), extracting thread text without headless browser overhead.
- **Instagram Reels & YouTube (`ig_extractor.py` + `ocr.py`):** Uses `yt-dlp` + `FFmpeg` (`16 kHz` mono WAV audio strip → Whisper ASR) combined with `3–5` scene-change keyframes (`ocr.py` → **Gemini 4 Carbon** Vision OCR via `LLMAdapter`) to capture both spoken explanations and silent text-overlay lists. Temporary media artifacts are wiped deterministically in `finally` blocks.

### Tier 2: Graceful `needs_user_assist` Fallback (Zero Hard Crashes)
- We **explicitly refuse** to use residential proxy farms, stealth headless browsers, CAPTCHA bypasses, or scraped user session cookies.
- Whenever Tier 1 encounters a private account, login wall, rate limit (`401/403/429`), or extractor timeout, it raises a typed `Tier1ExtractionBlockedError` that transitions the job cleanly to `stage = "needs_user_assist"` over SSE.
- The Next.js UI immediately presents an inline **User Assist Dropzone** (caption paste, screenshot upload/OCR text, or 10-second voice-note transcript), resuming compilation seamlessly into `validating → slotting → ready_for_triage`.

---

## 3. Alternatives Considered

### Alternative A: Headless Playwright + Residential Proxy Scraping on Cloud Run
- *Pros:* Higher automated scrape rate on login-walled Instagram pages temporarily.
- *Cons:* Violates platform boundaries and project non-goals (`docs/scoping.md`); bloats container RAM (`> 1.5 GB` per worker); fragile selector breakage; high proxy cost violating our `<= $0.004`/capture unit economics.
- *Verdict:* Rejected.

### Alternative B: Synchronous Blocking HTTP Extraction in `POST /v1/captures/url`
- *Pros:* Simpler REST handler without job IDs or SSE streams.
- *Cons:* Audio ASR + keyframe Vision OCR + LLM compilation takes `3–10 s`, causing mobile reverse-proxy timeouts, poor perceived latency, and blocked Uvicorn workers.
- *Verdict:* Rejected in favor of `202 Accepted` + SSE `/v1/jobs/{id}/stream`.

### Alternative C: Audio-Only Whisper ASR Without Keyframe Vision OCR
- *Pros:* Cheaper than multimodal keyframe OCR.
- *Cons:* Fails completely on the ~30% of Instagram Reels that use trending instrumental audio with on-screen protocol text overlays (explicitly represented in `golden_v1.jsonl` `G007–G012`).
- *Verdict:* Rejected; bounded to `3–5` scene-change keyframes to keep Vision token cost `< $0.0015`.

---

## 4. Consequences

### Positive
- **100% Pipeline Survivability:** Private, deleted, or rate-limited social URLs never surface `500` errors or dead ends; users complete capture in `< 10 seconds` via Tier-2 assist.
- **Zero-Cost Deduplication:** Popular viral Reels pasted with different `?igsh=` tokens hit Tier 0 cache immediately.
- **Strong Security Posture:** SSRF firewall + `<untrusted_source>` XML wrapping + mandatory HITL `interrupt()` triage before any database routine mutation.

### Negative / Trade-offs
- Private Instagram links require one user paste/drop action in Tier 2; we track Tier-1 vs. Tier-2 fallback rates explicitly in `docs/metrics-ledger.md`.

---

## 5. Revisit Triggers

We will revisit Tier-1 media/API strategies if:
1. Public YouTube/X Tier-1 extraction success rate drops below `80%` due to upstream syndication endpoint deprecation.
2. Keyframe Vision OCR pushes mean capture cost above `$0.004` (`docs/metrics-ledger.md`), triggering adaptive OCR (running Vision OCR *only* when Whisper ASR word density is `< 25 words / 15 seconds`).
