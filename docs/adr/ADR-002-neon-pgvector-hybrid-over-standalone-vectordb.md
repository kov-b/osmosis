# ADR-002: Unified PostgreSQL 16 (`pgvector` + `tsvector` + RLS) Over Standalone Vector DB

- **Status:** Accepted
- **Date:** 2026-11-30
- **Deciders:** Principal Applied AI & Full-Stack Systems Engineer (Osmosis Act I)
- **Phase:** Act I — Pre-Production

---

## 1. Context

Osmosis requires three simultaneous query and persistence guarantees on `knowledge_atoms`:
1. **Semantic Dense Retrieval:** Cosine similarity search (`>= 0.86` duplicate threshold; `0.65–0.86` NLI conflict candidate zone) across user-owned knowledge atoms.
2. **Exact Lexical Retrieval:** Acronym-, supplement-, and biomarker-sensitive keyword matching (e.g., `SPF 50`, `zone 2`, `magnesium L-threonate`, `HNSW`) fused with dense search via Reciprocal Rank Fusion (`RRF`).
3. **Strict Multi-Tenant Isolation & Atomic Cascading Deletes:** Every retrieval query must strictly enforce per-user access control (`user_id`), and our one-click privacy delete must leave **zero orphan vectors** when a user deletes a capture or account.

In addition, our Laptop-First Thin-Client operating rule requires minimizing operational sprawl and keeping stateful infrastructure within serverless free tiers (Neon PostgreSQL 16+) or lightweight local PostgreSQL 16.

---

## 2. Decision

We standardize on **PostgreSQL 16+** (Neon Serverless in staging/production; Homebrew `postgresql@16` + `pgvector` locally and `pgvector/pgvector:pg16` in CI) as our single transactional, vector, and full-text engine:

1. **Dense Vector Search:** `pgvector` (`VECTOR(768)`) indexed with HNSW (`USING hnsw (embedding vector_cosine_ops)`).
2. **Sparse Lexical Search:** Native PostgreSQL generated `TSVECTOR` column (`search_tsv`) indexed with `GIN` for fast lexical retrieval prior to Reciprocal Rank Fusion ($k=60, w_{dense}=0.65, w_{sparse}=0.35$).
3. **Database-Enforced Tenant Isolation:** Native PostgreSQL **Row-Level Security (`ENABLE ROW LEVEL SECURITY` + `FORCE ROW LEVEL SECURITY`)** bound to `current_setting('app.current_user_id', true)::uuid`, guaranteeing that even a bug in an application `WHERE` clause cannot leak another user's embeddings or habits.
4. **Transactional Integrity:** Foreign-key `ON DELETE CASCADE` from `raw_captures` → `knowledge_atoms` → `action_events` deletes relational rows, embeddings, and lexical tokens atomically in a single ACID transaction.

*(Note: Neo4j AuraDB remains scoped strictly to Phase 4 graph-traversal visualization of `CONTRADICTS` and `ANCHORED_TO` edges, with PostgreSQL remaining the transactional system of record.)*

---

## 3. Alternatives Considered

### Alternative A: Standalone Managed Vector DB (Pinecone / Qdrant Cloud / Weaviate) + Postgres
- *Pros:* Dedicated vector indexing features and horizontal sharding at `10M+` vector scale.
- *Cons:* Introduces dual-write consistency hazards between relational rows and remote vector namespaces; requires manual application-side metadata filtering instead of database-enforced PostgreSQL RLS; complicates atomic cascading user deletion; adds network hops and another cloud credential surface.
- *Verdict:* Rejected for current scale (`< 1M` total vectors).

### Alternative B: Local Embedded Vector Store (`ChromaDB` / `SQLite-VSS`)
- *Pros:* Zero daemon setup for single-user scripts.
- *Cons:* Lacks multi-tenant Row-Level Security, concurrent async Cloud Run stateless worker scaling, and unified `langgraph-checkpoint-postgres` compatibility.
- *Verdict:* Rejected.

---

## 4. Consequences

### Positive
- Single ACID transaction boundary covers habit state, vector embeddings, lexical search tokens, RLS tenant enforcement, and LangGraph checkpoints.
- Zero dual-write drift between relational state and vector index during updates or cascading privacy deletions.
- Reproducible CI verification via standard `pgvector/pgvector:pg16` service containers and local Unix-socket `postgresql@16` harnesses.

### Negative / Trade-offs
- PostgreSQL `tsvector` uses `ts_rank_cd` rather than true corpus-wide BM25 IDF out-of-the-box unless paired with `pg_search`; we will measure `Pure Vector` vs. `Hybrid RRF` vs. `Hybrid RRF + Reranker` empirically on `golden_v1.jsonl` in Phase 3 (`ADR-005`).
- Changing embedding dimensionality later requires an Alembic vector column migration and re-indexing.

---

## 5. Revisit Triggers

We will revisit this decision if any of the following empirical triggers occur (`docs/metrics-ledger.md`):
1. Hybrid `pgvector` + `tsvector` query P95 exceeds `80 ms` at `100k` rows under concurrent `k6` load.
2. HNSW index memory footprint exceeds Neon Serverless free/launch compute RAM limits.
3. Phase 3 retrieval ablation demonstrates `> 8%` Recall@5 deficit attributable specifically to `ts_rank_cd` vs. dedicated BM25/external hybrid engines.
