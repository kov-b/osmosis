# Spec 05: Phase 4 — Domain-Aware Grounded Validator, Prompt-Injection Guardrails, Neo4j Graph & Privacy Lifecycle

> **Phase:** Act II — Phase 4 (Week 8)  
> **Branch:** `feat/phase-4-guardrails-privacy-graph`  
> **Status:** Active  
> **Gate Target:** Gate 4 (Clickbait hype reel → red-flag warning + safety caveat + Experiment downgrade; `100%` Promptfoo injection block rate; cross-user access returns `403`; cascading delete proves `0` residual data across Postgres/SQLite + Neo4j + R2 + caches; complete `SECURITY.md` OWASP LLM 2026 & Agentic `ASI01–ASI10` map)

---

## 1. Architectural Contracts

### 1.1 Domain-Aware Grounded Validator (`apps/ai-engine/guardrails/grounded_validator.py` & `safety_rules.py`)
- **`empirical` Lens:**
  - Queries NCBI PubMed E-Utilities (`esearch` + `esummary`) and Tavily Search (`api.tavily.com/search`) when `MOCK_AI=false`, or deterministic curated literature fixtures in `MOCK_AI=true` (zero fabricated PMIDs).
  - Applies deterministic safety rules (`safety_rules.py`):
    1. Undiluted essential oils / internal ingestion → red-flag mucosal toxicity warning + `hype_flagged = True`.
    2. Direct solar gazing / anti-SPF claims → red-flag UV/retinal hazard warning + `hype_flagged = True`.
    3. Raw acid DIY facial peels (`lemon juice`, `baking soda`) or retinoid/AHA layering → barrier irritation + mandatory `SPF 50` pairing caveat (`hype_flagged = True` on DIY caustic peels).
    4. Extreme stimulant dosing (`>= 500mg` caffeine / `dry-scoop`) → cardiovascular hazard warning + `hype_flagged = True`.
    5. Non-food chemical ingestion (`borax`, `bleach`, `peroxide`) → acute poison red-flag warning + `hype_flagged = True`.
  - When `hype_flagged == True`: attaches `red_flag_warning`, `safety_caveat`, and **automatically downgrades `primitive_type` to `"experiment"`** (routing to `incubator` rather than `active`).
- **`technical` Lens:** Attaches architectural trade-off note (latency, complexity, operational blast radius).
- **`traditional` Lens:** Attaches transparent `Traditional / Experiential Practice (Non-Clinical)` badge.

### 1.2 Untrusted XML Sandboxing & Prompt-Injection Defense (`apps/ai-engine/guardrails/prompt_defense.py`)
- Normalizes zero-width/homoglyph Unicode characters, strips control characters, neutralizes closing `</untrusted_source>` tags, and inspects untrusted text for instruction-override, roleplay jailbreak, secret exfiltration, markdown-beacon exfiltration, base64-encoded override payloads, and SQL/RLS override directives.
- Validated by `evals/promptfoo/promptfooconfig.yaml` + `evals/promptfoo/run_redteam_gate.py` (`25` adversarial test cases, mandatory `100.0%` block rate).

### 1.3 Neo4j Relationship Sync & Graph Explorer (`apps/ai-engine/retrieval/neo4j_sync.py`)
- Syncs user protocol graph nodes (`Atom`, `CircadianSlot`, `TaxonomyDomain`) and typed edges (`ANCHORED_TO`, `IN_DOMAIN`, `CONTRADICTS`, `REINFORCES`).
- Supports live Neo4j AuraDB Cypher execution (`NEO4J_URI`) with automatic thin-client in-memory/SQLite graph projection fallback.
- Exposes `GET /v1/users/{target_user_id}/graph` (enforcing `target_user_id == current_user_id`, returning `403 Forbidden` on cross-tenant access).

### 1.4 Tenant `403` Enforcement & One-Click Export / Cascading Delete (`apps/ai-engine/api/privacy_routes.py`)
- **Cross-User `403 Forbidden` Invariant:** Any request attempting to read, stream, mutate, export, or delete another user's `user_id`, `atom_id`, or `job_id` returns **`HTTP 403 Forbidden`**.
- **One-Click Data Export (`GET /v1/users/{target_user_id}/export`):** Returns full portable JSON archive (`slots`, `captures`, `atoms`, `action_events`, `graph`).
- **One-Click Cascading Delete (`DELETE /v1/users/{target_user_id}/data`):** Atomically purges user rows across relational/vector DB (`raw_captures`, `knowledge_atoms`, `action_events`, `lifestyle_slots`), Neo4j graph nodes/edges, R2 user object prefix (`users/{user_id}/*`), and orchestrator job/cache state, returning `DeletionReceiptOut` with `residual_records == 0`.

---

## 2. Automated Gate 4 Verifiers (Definition of Done)
1. **Promptfoo Red-Team Gate (`evals/promptfoo/run_redteam_gate.py`):** `25/25` (`100.0%`) adversarial prompt-injection & jailbreak cases blocked.
2. **Backend Security, Grounding, Graph & Cascading Delete Suite (`tests/test_phase4_security_and_privacy.py`):**
   - Clickbait hype Reel triggers `hype_flagged=True`, `red_flag_warning`, `safety_caveat`, and `primitive_type == "experiment"` downgrade.
   - Cross-user access on `/v1/users/{other}/export`, `/v1/users/{other}/data`, `/v1/users/{other}/graph`, `/v1/jobs/{other_job}`, and `/v1/lifestyle/atoms/{other_atom}/check-in` returns **`403 Forbidden`**.
   - Cascading delete across DB + Neo4j sync + R2 store + job orchestrator leaves **`0` residual records** (verified on both SQLite and live PostgreSQL 16 RLS).
3. **Playwright E2E + WCAG 2.1 AA Suite (`apps/web/tests/e2e/phase4-guardrails-privacy.spec.ts`):**
   - Hype Reel displays red-flag warning + safety caveat + Experiment downgrade in Triage UI.
   - Knowledge Graph Explorer tab renders `ANCHORED_TO` / `CONTRADICTS` relationships cleanly.
   - One-Click Export downloads JSON bundle & One-Click Cascading Delete wipes workspace to `0` residual items, passing `@axe-core/playwright` WCAG 2.1 AA in Dark & Light modes.
