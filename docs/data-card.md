# Osmosis Data Card & Lifecycle Policy (`docs/data-card.md`)

> **Status:** Act III Verified Governance & Privacy Specification

---

## 1. Data Categories & Provenance

| Table / Store | Contents | Tenant Isolation | Retention & Disposal |
| :--- | :--- | :--- | :--- |
| `raw_captures` (Postgres/SQLite) | Canonicalized URL, `url_hash`, extracted transcript/OCR text, status | `FORCE ROW LEVEL SECURITY` + `user_id` `WHERE` guard | Retained until user deletes capture or triggers One-Click Cascading Delete |
| `knowledge_atoms` (Postgres/SQLite) | Compiled protocols, `768`-dim `pgvector` embeddings, `tsvector`, automaticity score | `FORCE ROW LEVEL SECURITY` + `user_id` `WHERE` guard | Retained until user deletes; `ON DELETE CASCADE` with user purge |
| `action_events` (Postgres/SQLite) | Check-in, graduation, swap, and archive transitions | `FORCE ROW LEVEL SECURITY` + `user_id` `WHERE` guard | Purged atomically on Cascading Delete |
| `Neo4jRelationshipStore` (`AuraDB`) | `ANCHORED_TO`, `IN_DOMAIN`, and `CONTRADICTS` protocol lineage edges | `user_id` property scoping | `MATCH (n {user_id: $uid}) DETACH DELETE n` on Cascading Delete |
| `R2ArtifactStore` (`Cloudflare R2`) | Portable export JSON bundles & transient media frames (`users/{user_id}/*`) | Per-user key prefix isolation | Prefix purge (`0` residual keys) on Cascading Delete; WAV strips deleted immediately post-ASR |
| `evals/datasets/golden_v1.jsonl` | `100` curated public-domain & synthetic test scenarios | N/A (`0` real user PII) | Cryptographically frozen (`SHA256: 0322c4db63cc...e528`) |

---

## 2. Consent, Sovereign Export & Zero-Residual Deletion

- **One-Click Portable Export (`GET /v1/lifestyle/export`):** Exports a versioned, self-contained JSON archive of all slots, captures, atoms, action events, and graph edges (`rehearsed lossless restore` in `tests/test_fault_injection_and_telemetry.py`).
- **Four-Tier Cascading Delete (`DELETE /v1/lifestyle/data`):** Atomically purges relational/vector rows, Neo4j graph entities, R2 prefix objects, and orchestrator jobs, returning a signed `CascadingDeleteReceiptOut` proving `residual_records_remaining == 0`.
- **Telemetry PII Scrubbing (`api/telemetry.py`):** `redact_pii()` scrubs email addresses, bearer/API tokens, and phone numbers and hashes `user_id` (`usr_<sha256[:12]>`) *before* any OpenTelemetry/Langfuse span is recorded.
