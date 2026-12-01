# ADR-006: Deterministic Safety-Caveat Rules + Multi-Store Cascading Privacy Delete

- **Status:** Accepted
- **Date:** 2026-11-30
- **Deciders:** Principal Applied AI & Full-Stack Systems Engineer (Osmosis Act II Phase 4)
- **Phase:** Act II — Phase 4

---

## 1. Context

Phase 4 prepares Osmosis for external human usability testing (`Act III`, `5` consenting outside users). Two critical engineering obligations must hold before any external person touches the system:
1. **Anti-Bro-Science & Physical Safety:** Empirical health Reels frequently promote hazardous protocols (undiluted essential oil ingestion, raw lemon-juice/baking-soda facial peels, skipping sunscreen at high UV index, `800 mg` dry-scooped caffeine). Relying *solely* on probabilistic LLM prompting to remember safety caveats risks occasional omission.
2. **Complete Data Sovereignty Across Polyglot Stores:** User data spans relational/vector rows (`PostgreSQL` / `SQLite`), graph nodes/edges (`Neo4j`), transient media/export blobs (`Cloudflare R2`), and async job/checkpoint state. Partial deletion that leaves orphan embeddings or Neo4j nodes violates user privacy and our `docs/data-card.md` contract.

---

## 2. Decision

### 2.1 Hybrid Grounded + Deterministic Safety Gate
Node 4 (`grounded_validator.py`) pairs **PubMed E-Utilities + Tavily literature grounding** with a **100% deterministic rule engine (`guardrails/safety_rules.py`)**:
- Deterministic regex/lexicon safety rules run *after* LLM extraction and *cannot* be overridden by model temperature or prompt injection.
- Any protocol matching a high-risk/hype rule sets `hype_flagged = True`, attaches a non-removable `red_flag_warning` and `safety_caveat`, forces `primitive_type = "experiment"`, and routes to `incubator` upon triage approval.

### 2.2 Coordinated Four-Tier Cascading Delete (`PrivacyLifecycleManager`)
`DELETE /v1/users/{user_id}/data` executes an explicit, audited deletion cascade across:
1. **Relational + Vector Store:** Deletes `action_events`, `knowledge_atoms`, `raw_captures`, and `lifestyle_slots` under `rls_user_session` (`ON DELETE CASCADE` verified).
2. **Neo4j Relationship Store:** Executes `MATCH (n {user_id: $uid}) DETACH DELETE n` removing all user nodes and `CONTRADICTS` / `ANCHORED_TO` edges.
3. **Object Storage (`R2ArtifactStore`):** Deletes all objects under prefix `users/{user_id}/`.
4. **Orchestrator & Checkpoint State:** Purges all in-flight/completed `IngestionOrchestrator` jobs and thread checkpoints belonging to `user_id`, then runs a post-delete verification read asserting `residual_records == 0`.

---

## 3. Alternatives Considered

- **LLM-Only Safety Disclaimers:** Rejected because stochastic generation cannot guarantee `100%` caveat attachment on caustic/toxic inputs.
- **Soft-Delete Flag (`deleted_at` Timestamp Only):** Rejected for user-initiated account/data deletion because soft-deleted embeddings and health habits still constitute retained personal behavioral data.

---

## 4. Consequences

- Guarantees `100%` deterministic safety-caveat injection on known chemical, UV, topical-acid, and stimulant hazards even in offline `MOCK_AI=true` mode.
- Unlocks ethical recruitment for the Act III 5-person outside usability study by providing verifiable one-click export and zero-residual deletion from Day 1.

---

## 5. Revisit Triggers

- If cloud R2 or Neo4j AuraDB experiences transient network unavailability during a `DELETE /v1/users/{user_id}/data` call in production, enqueue a durable idempotent dead-letter tombstoning job in ARQ until all four stores confirm `0` residual objects.
