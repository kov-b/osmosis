# Production Deployment Runbook (`docs/runbooks/deploy.md`)

> **Target Topology:** Next.js Frontend (`Vercel`) + FastAPI/LangGraph AI Engine & ARQ Worker (`Google Cloud Run`) + `Neon PostgreSQL 16` (`pgvector` + `RLS`) + `Upstash Redis` + `Neo4j AuraDB` + `Cloudflare R2`.

---

## 1. Pre-Deployment Gate Checklist (Mandatory)

Do **not** promote any commit to production unless all checks below exit `0` on the release SHA:

```bash
make ci
make test-e2e
cd apps/ai-engine && uv run --no-sync python ../../evals/deepeval/run_compiler_eval.py --mode full
```

Verify secret hygiene and RLS role configuration:
- `DATABASE_URL` in Cloud Run Secret Manager **must** authenticate as `osmosis_app_rls` (`NOSUPERUSER NOBYPASSRLS`)—never `postgres` superuser.
- `MOCK_AI=false`, `PRIMARY_MODEL=gemini/gemini-4-carbon`, `LITELLM_LOCAL_MODEL_COST_MAP=True`, `ENABLE_PROVIDER_FALLBACK=true`.

---

## 2. Ordered Zero-Downtime Rollout Sequence

1. **Create Pre-Deploy Neon Snapshot Branch:**
   ```bash
   neonctl branches create --name "pre-deploy-$(git rev-parse --short HEAD)" --parent main
   ```
2. **Apply Backward-Compatible Alembic Migrations (Expand-Contract Only):**
   ```bash
   DATABASE_URL="$ADMIN_MIGRATION_DATABASE_URL" make migrate
   DATABASE_URL="$ADMIN_MIGRATION_DATABASE_URL" make seed
   ```
3. **Deploy Cloud Run AI Engine Revision (`0%` Initial Traffic Tag):**
   ```bash
   gcloud run deploy osmosis-ai-engine \
     --source apps/ai-engine \
     --region us-central1 \
     --no-traffic \
     --tag "cand-$(git rev-parse --short HEAD)"
   ```
4. **Run Post-Deploy Canary Smoke Probe Against Tagged Revision URL:**
   - `GET https://cand-<sha>---osmosis-ai-engine.a.run.app/health` → `200 OK`
   - Run k6 canary check: `k6 run -e API_BASE_URL=https://cand-<sha>... infra/load/k6_sync_and_async.js`
5. **Shift Cloud Run Traffic (`10%` → `100%`) & Promote Vercel Production Alias:**
   ```bash
   gcloud run services update-traffic osmosis-ai-engine --to-latest --region us-central1
   vercel deploy --prod --cwd apps/web
   ```
