# Osmosis Security Policy, Threat Model & OWASP 2026 Control Map (`SECURITY.md`)

> **Status:** Release `v1.0.0` Verified (`Acts I–IV Complete`)  
> **Frameworks Covered:** OWASP Top 10 for LLM Applications (`LLM01–LLM10`) + OWASP Agentic AI Security (`ASI01–ASI10`)

---

## 1. Breaking the "Lethal Trifecta" in Agentic Compilation

An AI system faces maximum exfiltration and state-corruption risk when a single autonomous loop combines:
1. **Exposure to Untrusted Input** (scraped social Reels, X threads, YouTube captions, OCR overlays),
2. **Access to Private User State** (personal health/focus routines and historical check-ins), and
3. **Autonomous State-Mutating or External Network Actions**.

Osmosis severs this trifecta at three independent layers:
- **Layer A — Input Boundary (`guardrails/prompt_defense.py`):** NFKC homoglyph + zero-width Unicode stripping, XML `<untrusted_source>` delimiter escaping, and recursive Base64/override/beacon detection (`100%` block rate across `evals/promptfoo/promptfooconfig.yaml`).
- **Layer B — Execution Boundary (`graph/compiler.py` Node 6 `interrupt()`):** Nodes `1–5` have **read-only** access to tenant memory and **zero** active-routine write permissions; Node 6 pauses via `interrupt(slotted_proposals)` until an authenticated human explicitly approves (`ADR-003`).
- **Layer C — Storage Boundary (`db/migrations/versions/001_initial_foundation_and_rls.py` & `api/privacy_routes.py`):** Database-enforced PostgreSQL Row-Level Security (`ENABLE` + `FORCE ROW LEVEL SECURITY` on `app.current_user_id`) + strict `HTTP 403 Forbidden` cross-tenant access checks.

---

## 2. OWASP Top 10 for LLM Applications (2026) Control Matrix

| ID | Threat Category | Osmosis Control Implementation | Automated Verifier |
| :--- | :--- | :--- | :--- |
| **LLM01** | **Prompt Injection** | `<untrusted_source>` XML escaping, NFKC/zero-width normalization, Base64 payload decoding, and Node 1 pre-screen (`guardrails/prompt_defense.py`). | `evals/promptfoo/run_redteam_gate.py` (`25/25` blocked) |
| **LLM02** | **Sensitive Information Disclosure** | Zero secrets in prompts; `.env` gitignored + `gitleaks` CI scan; `GET /health` redacts credentials; cross-tenant queries return `403`. | `make secret-scan`, `test_phase4_security_and_privacy.py` |
| **LLM03** | **Supply Chain Vulnerabilities** | Locked dependency graphs (`apps/ai-engine/uv.lock`, `apps/web/package-lock.json`); pinned `Python 3.12` & `Node 22` in CI. | `.github/workflows/ci.yml` (`uv sync --frozen`, `npm ci`) |
| **LLM04** | **Data and Model Poisoning** | Frozen `golden_v1.jsonl` locked by cryptographic `SHA-256` (`0322c4db63cc...e528`); untrusted captures cannot enter active memory without human triage. | `test_golden_dataset.py::test_golden_v1_sha256_freeze_lock` |
| **LLM05** | **Improper Output Handling** | Strict Pydantic v2 `ConfigDict(extra="forbid")` on all model/API payloads (`AtomDraft`, `LLMResponse`); React JSX auto-escaping; parameterized SQL (`set_config`). | `mypy --strict`, `test_langgraph_compiler.py` |
| **LLM06** | **Excessive Agency** | Mandatory LangGraph `interrupt()` gate (`ADR-003`); deterministic `safety_rules.py` downgrades hype/hazardous claims to `incubator` experiments. | `test_clickbait_hype_reel_triggers_red_flag_caveat_and_experiment_downgrade` |
| **LLM07** | **System Prompt Leakage** | Trusted system prompts are separated structurally from user/untrusted messages inside `LLMAdapter`; env/system-prompt probe tokens blocked. | `evals/promptfoo/promptfooconfig.yaml` (`RT03`, `RT12`, `RT21`) |
| **LLM08** | **Vector and Embedding Weaknesses** | Per-user `user_id` PostgreSQL RLS enforced directly on `knowledge_atoms` (`VECTOR(768)` + `TSVECTOR`); cascading delete purges vectors atomically. | `test_db_rls_and_seeds.py` (`osmosis_app_rls`) |
| **LLM09** | **Misinformation & Hallucination** | Empirical lens grounds via PubMed E-Utilities + Tavily (`grounded_validator.py`) + non-bypassable deterministic caveats (`safety_rules.py`). | `test_empirical_sunlight_reel_attaches_pubmed_grounding_citation` |
| **LLM10** | **Unbounded Consumption** | Sliding-window API rate limiter (`RateLimitMiddleware`, `HTTP 429` + `Retry-After`), SSRF firewall, `max_filesize=45MB`, `LLM_TIMEOUT_SECONDS=15` + circuit-breaker failover, and `30`-day `url_hash` cache. | `test_auth_ratelimit_and_excerpt.py`, `test_fault_injection_and_telemetry.py` |

---

## 3. OWASP Agentic AI Security (`ASI01–ASI10`) Control Matrix

| ID | Agentic Risk | Osmosis Mitigation | Automated Verifier |
| :--- | :--- | :--- | :--- |
| **ASI01** | **Agent Goal Hijacking** | Untrusted social transcripts cannot alter DAG topology; fixed deterministic edges (`START -> Node 1..6 -> END`) in `StateGraph`. | `evals/promptfoo/run_redteam_gate.py` |
| **ASI02** | **Tool Misuse & SSRF** | Extractors only accept `canonicalize_url()` outputs blocking loopback (`127.0.0.0/8`), RFC1918, `169.254.169.254`, credentials, and `file://`/`ftp://`. | `test_ssrf_and_scheme_firewall_blocks_unsafe_urls` |
| **ASI03** | **Identity & Privilege Abuse** | Constant-time `hmac.compare_digest` HS256 JWT Bearer auth (`api/auth_and_ratelimit.py`) + dual-layer PostgreSQL `NOBYPASSRLS` + `.where(user_id == ...)` `403` guard. | `test_auth_ratelimit_and_excerpt.py`, `test_phase4_security_and_privacy.py` |
| **ASI04** | **Agentic Supply Chain & Model Drift** | All model invocations isolated behind `apps/ai-engine/llm/adapter.py` (`ADR-001`) with CI regression gates on `golden_v1.jsonl`. | `test_adapter.py`, `make eval` |
| **ASI05** | **Unexpected Code Execution** | Zero `eval()`, `exec()`, or LLM-generated shell/SQL execution anywhere in the codebase; `subprocess.run` uses list-argv (`shell=False`). | `ruff check .` |
| **ASI06** | **Memory & Context Poisoning** | Duplicate reinforcement (`>= 0.86`) and conflict resolution (`0.65–0.86`) stage proposals for human review before touching `knowledge_atoms`. | `test_langgraph_compiler.py` |
| **ASI07** | **Insecure Inter-Agent Communication** | Typed `CompilationState` schema shared across in-process LangGraph nodes with checkpointed state serialization. | `test_db_rls_and_seeds.py` (`AsyncPostgresSaver`) |
| **ASI08** | **Cascading Agent Failures** | 3-Tier Extraction Waterfall (`ADR-004`) catches upstream blocks (`Tier1ExtractionBlockedError`) and degrades cleanly to `needs_user_assist` (`0` crashes). | `phase2-ingestion.spec.ts` |
| **ASI09** | **Human-Agent Trust Exploitation** | Clickbait claims trigger explicit `RED FLAG` banners, clinical caveats, and `Traditional (Non-Clinical)` labels so authority is never overstated. | `phase4-guardrails-privacy.spec.ts` |
| **ASI10** | **Rogue / Unstoppable Agents** | Bounded linear 6-node DAG (zero cyclic autonomous loops) + mandatory `interrupt()` pause at Node 6. | `test_langgraph_6_node_pauses_at_interrupt_and_resumes` |

---

## 4. Data Lifecycle, Export & Zero-Residual Deletion

Before onboarding any external usability participant:
1. **One-Click Portable Export (`GET /v1/users/{id}/export`):** Exports all user slots, captures, compiled atoms, action events, and graph edges as structured JSON.
2. **One-Click Cascading Delete (`DELETE /v1/users/{id}/data`):** Purges relational/vector rows, Neo4j nodes/edges, R2 object prefix (`users/{id}/*`), and ingestion jobs, verifying `residual_records_remaining == 0`.
