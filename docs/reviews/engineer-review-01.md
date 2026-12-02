# Systems, Security & Code Review Log (`docs/reviews/engineer-review-01.md`)

> **Review Status:** `AUTOMATED_STAFF_AUDIT_COMPLETE` (`13/13` findings remediated & regression-tested in `apps/ai-engine/tests/test_engineer_review_remediations.py`; external human peer sign-off optional post-launch).

---

## 1. 5-Minute Reviewer Onboarding & Reproduction Commands

```bash
git clone https://github.com/kov-b/osmosis.git && cd osmosis
make setup
make ci          # Ruff, Mypy --strict (57 files), ESLint, tsc, Pytest (56), Judge TPR/TNR, 25-case Smoke Eval, Ablation, Promptfoo 100%, Next Build, Gitleaks
make test-e2e    # 12 Playwright E2E + Axe WCAG 2.1 AA Dark/Light suites
```

---

## 2. High-Value Review Focus Areas

1. **Trust & Mutation Boundary (`ADR-003`, `ADR-006`, `SECURITY.md`):**
   - `apps/ai-engine/api/auth_and_ratelimit.py` (fail-closed `REQUIRE_AUTH_IN_PROD=true`, verified-JWT / IP rate-limit bucketing, bounded LRU `_hits`)
   - `apps/ai-engine/guardrails/prompt_defense.py` (full XML angle-bracket escaping + recursive Base64 decode + pre-LLM Node 1 short-circuit)
   - `apps/ai-engine/db/lifestyle_repo.py` (PostgreSQL `FORCE ROW LEVEL SECURITY` + explicit `.where(user_id == ...)` defense-in-depth)
2. **Retrieval & Evaluation Rigor (`ADR-005`, `ADR-007`):**
   - `evals/datasets/golden_v1.jsonl` (`SHA-256` cryptographic freeze lock)
   - `evals/error_analysis/error_analysis_report.md` (`112` traces, `FM-00`..`FM-06` axial taxonomy)
   - `evals/judges/README.md` (`80` human calibration labels, `TPR = 1.0000`, `TNR = 0.9250`, Rogan-Gladen correction)
3. **Resilience & Cold-Start Hygiene (`ADR-004`, `ADR-008`):**
   - `apps/ai-engine/llm/adapter.py` (`LITELLM_LOCAL_MODEL_COST_MAP=True` + bounded `asyncio.wait_for` failover + live `ollama/qwen2.5:1.5b` local verification)
   - `docs/runbooks/` (`deploy.md`, `rollback.md`, `incident-response.md`, `backup-restore.md`)

---

## 3. Remediated Findings Log (`ER-01` – `ER-13`)

| Finding ID | Severity | File / Component | Finding Summary | Resolution & Verifier |
| :--- | :---: | :--- | :--- | :--- |
| **`ER-01`** | **High** | `api/config.py`, `api/auth_and_ratelimit.py`, `infra/terraform/main.tf` | `REQUIRE_AUTH_IN_PROD` defaulted to `False` and Terraform omitted `JWT_SECRET_KEY` Secret Manager binding | Flipped `REQUIRE_AUTH_IN_PROD` default to `True`, blocked dev placeholder secrets across `staging`/`production`, and wired `osmosis-jwt-secret-key` in `main.tf` (`test_er01_*`) |
| **`ER-02`** | **High** | `api/auth_and_ratelimit.py` | Pre-auth header rate-limit bucketing allowed rotating `X-User-Id` bypass and unbounded `_hits` dict growth | Bucketed strictly by verified HS256 JWT `sub` or client IP inside a `10,000`-key LRU `OrderedDict` with empty-deque eviction (`test_er02_*`) |
| **`ER-03`** | **Medium** | `ingestion/url_router.py`, `ig_extractor.py` | SSRF firewall skipped dotted-octal/hex IP notations, IPv4-mapped IPv6 (`::ffff:127.0.0.1`), and DNS rebinding checks | Blocked dotted-octal/hex/IPv4-mapped addresses and added `verify_resolved_host_not_ssrf` (`socket.getaddrinfo`) pre-download & post-redirect (`test_er03_*`) |
| **`ER-04`** | **Medium** | `guardrails/prompt_defense.py`, `graph/compiler.py` | Case-sensitive XML tag escaping, `={0,2}` regex miss on `===` padding, single-pass Base64, and post-LLM Node 1 check | Escaped all `<`/`>`/`&`, switched regex to `=*` with 2-layer recursive Base64 inspection, and moved `detect_prompt_injection` before `LLMAdapter.complete` (`test_er04_er06_*`) |
| **`ER-05`** | **High** | `infra/docker/ai-engine.Dockerfile`, `ingestion/worker.py`, `orchestrator.py` | `--workers 2` split-brained in-memory SSE/job queues and ARQ worker lacked job payload reconstruction | Pinned `--workers 1` in `ai-engine.Dockerfile` and passed `(job_id, user_id, canonical_url)` through `enqueue_arq_ingestion_job` |
| **`ER-06`** | **Medium** | `graph/compiler.py`, `orchestrator.py`, `db/lifestyle_repo.py` | Cascading delete left `CompilationState` in `MemorySaver`, blocked injections traversed to Node 6, and PG16 export omitted columns | Added `node_1_atomizer -> END` conditional short-circuit, purged `MemorySaver` threads in `purge_user_jobs`, and exported full PG16 columns (`test_er04_er06_*`) |
| **`ER-07`** | **Medium** | `graph/compiler.py`, `ingestion/ocr.py`, `retrieval/embeddings.py` | Live `LLMResponse` ignored in Node 1, degraded fallback leaked mock JSON into OCR, and `embeddings.py` lacked timeout/cost-map guard | Parsed live JSON `AtomDraft`s in Node 1, guarded `if response.fallback_used: return ""` in `ocr.py` (`test_er07_*`), and added `LITELLM_LOCAL_MODEL_COST_MAP` + timeout fallback in `embeddings.py` |
| **`ER-08`** | **Low** | `retrieval/hybrid_rrf.py`, `evals/deepeval/*` | Zero-BM25 docs tie-broke by dense cosine in RRF, `pure_sparse` carried dense cosine, and eval leaked `:memory:` SQLite handles | Filtered zero-BM25 docs before RRF, eliminated dense cosine from `pure_sparse`, evaluated all multi-atom proposals + mismatch penalties, and closed `:memory:` handles |
| **`ER-09`** | **Medium** | `ingestion/url_router.py`, `orchestrator.py` | Unbounded `_memory`/`_jobs` dicts, per-call Redis pool churn, and unguarded background task / SSE `TimeoutError` | Bounded LRU `OrderedDict`s (`2,048` URL cache / `5,000` jobs), reused single lazy Redis client, wrapped async tasks in safe error handlers, and added SSE keepalives |
| **`ER-10`** | **Medium** | `ingestion/ig_extractor.py`, `db/lifestyle_repo.py` | Synchronous `subprocess.run([ffmpeg])` blocked `asyncio` loop; PG16 wrote 11 taxonomy upserts on every `GET /dashboard` | Offloaded FFmpeg via `asyncio.to_thread(..., timeout=20)` and guarded PG16 taxonomy seeding with `asyncio.Lock` + `_taxonomy_seeded` |
| **`ER-11`** | **Low** | `api/ingestion_routes.py`, `privacy_routes.py`, `telemetry.py`, `grounded_validator.py` | `id(repo)` cache key reuse hazard, unlocked `TelemetryCollector` list, Base64 `+/=` token regex gap, and unvalidated Tavily URL scheme | Switched to `weakref.WeakKeyDictionary`, `threading.Lock` + `deque(maxlen=2000)`, expanded `SECRET_TOKEN_RE`, and enforced `https://`/`http://` citation URLs |
| **`ER-12`** | **Medium** | `apps/web/components/*`, `apps/web/lib/api.ts` | Multi-atom triage omitted `proposals[1..n]` safety/conflict badges, `minLength={5}` vs `10`, and `422` array `detail` rendered `[object Object]` | Rendered per-proposal red-flag/safety/conflict badges in `multi-atom-proposal-list`, aligned `minLength={10}`, formatted FastAPI `422` array errors, and added `catch` handlers |
| **`ER-13`** | **Informational** | `docs/reviews/*`, `docs/architecture.md`, `README.md` | Stale Act III file/test counts (`52` vs `57` Python files, `42` vs `56` Pytest cases, `10` vs `12` E2E suites) | Synchronized verified `v1.0.2` counts and metrics across all architecture and review ledgers |
