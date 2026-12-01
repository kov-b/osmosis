# Production Rollback Runbook (`docs/runbooks/rollback.md`)

> **Target Recovery Time Objective (RTO):** `< 3 minutes` for compute/UI rollback; `< 10 minutes` for Neon branch point-in-time recovery.

---

## 1. Quantitative Rollback Triggers (`docs/scoping.md` Contract)

Initiate an immediate rollback without waiting for root-cause debugging if **any** condition holds over a 5-minute window:
1. **Safety / Tenant Breach (`SEV-1`):** Any single Promptfoo/production prompt-injection bypass, unflagged toxic recommendation, or `HTTP 200` cross-tenant response.
2. **Latency Breach:** Sync `GET /v1/lifestyle/dashboard` `P95 > 400 ms` or Async compilation `P95 > 15.0 s`.
3. **Unit-Economics Runaway:** Rolling 50-capture mean inference spend `> $0.006 / capture`.
4. **Error Rate:** `5xx` rate `> 1.0%` on `/v1/lifestyle/*` or `/v1/captures/url`.

---

## 2. Step-by-Step Rollback Execution

### 2.1 Pin Cloud Run Traffic to Previous Known-Good Revision (`< 60 seconds`)
```bash
# List last 5 revisions and identify previous healthy revision name
gcloud run revisions list --service osmosis-ai-engine --region us-central1 --limit 5

# Shift 100% traffic immediately to previous revision
gcloud run services update-traffic osmosis-ai-engine \
  --to-revisions="osmosis-ai-engine-00041-prev=100" \
  --region us-central1
```

### 2.2 Instant Vercel Frontend Alias Rollback (`< 30 seconds`)
```bash
vercel rollback --cwd apps/web --yes
```

### 2.3 Database Migration Rollback Policy
- All Alembic migrations follow **Expand-Contract** discipline so `N-1` application revisions remain compatible with schema `N`.
- If a migration corrupted data, restore from the pre-deploy Neon snapshot branch created in `deploy.md` Step 1 (`see docs/runbooks/backup-restore.md`) rather than running destructive `alembic downgrade` against live user rows.

---

## 3. Post-Rollback Verification
1. Confirm `GET /health` reports the rolled-back `service_version`.
2. Verify Sync `P95 < 250 ms` and `0%` `5xx` over 3 minutes.
3. Log incident timeline and root cause in `docs/learning-log.md` and `docs/build-journal.md`.
