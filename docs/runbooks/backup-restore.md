# Backup, Point-in-Time Recovery & Graph Rebuild Runbook (`docs/runbooks/backup-restore.md`)

> **Automated Rehearsal Verifier:** `apps/ai-engine/tests/test_fault_injection_and_telemetry.py::test_backup_export_destructive_purge_and_full_restore_rehearsal` (`PASS`).

---

## 1. Polyglot Persistence Recovery Strategy

| Store | Role | Backup Mechanism | RPO / RTO |
| :--- | :--- | :--- | :--- |
| **Neon PostgreSQL 16 (`pgvector` + `RLS`)** | Canonical source of truth (`lifestyle_slots`, `raw_captures`, `knowledge_atoms`, `action_events`) | Continuous WAL Point-in-Time Recovery (`7–30d` window) + pre-deploy snapshot branches | `RPO ~ 0 s` / `RTO < 5 min` |
| **Neo4j AuraDB** | Derived relationship projection (`ANCHORED_TO`, `IN_DOMAIN`, `CONTRADICTS`) | Rebuilt deterministically from PostgreSQL `knowledge_atoms` + `action_events` via `Neo4jRelationshipStore.build_user_graph()` | `RPO = 0` (derived) / `RTO < 3 min` |
| **Cloudflare R2** | User export archives & transient keyframes (`users/{user_id}/*`) | Object versioning (excluding explicit GDPR `DELETE /v1/users/{id}/data` purges, which permanently erase all versions) | `RTO < 5 min` |
| **User Portable JSON Archive** | Per-user sovereign backup (`GET /v1/lifestyle/export`) | Self-contained `schema_version` JSON bundle downloadable in 1 click | Immediate |

---

## 2. Rehearsed Recovery Procedures

### 2.1 Full Database Point-in-Time Restore (Neon PITR)
```bash
# 1. Restore clean branch to exact timestamp prior to corruption
neonctl branches create \
  --name "restore-$(date +%Y%m%d-%H%M)" \
  --parent main \
  --timestamp "2026-12-01T05:00:00Z"

# 2. Verify row counts, RLS policies, and HNSW/GIN indexes against restored URI
TEST_DATABASE_URL="$RESTORED_ADMIN_URL" uv run --directory apps/ai-engine pytest tests/test_db_rls_and_seeds.py -v

# 3. Repoint Cloud Run DATABASE_URL secret to restored branch endpoint
```

### 2.2 Per-User Portable JSON Bundle Restore
1. Load the user's exported `osmosis-export-<user_id>.json` (`GET /v1/lifestyle/export`).
2. Replay `atoms` through `POST /v1/lifestyle/captures/manual` under the user's `X-Osmosis-User-Id` / JWT session (verified lossless in `test_backup_export_destructive_purge_and_full_restore_rehearsal`).
3. Refresh `GET /v1/lifestyle/graph` to regenerate `ANCHORED_TO` and `IN_DOMAIN` graph edges automatically.
