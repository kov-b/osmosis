# Incident Response Playbook (`docs/runbooks/incident-response.md`)

---

## 1. Severity Classification Matrix

| Severity | Trigger Condition | Initial Response SLA | Immediate Action |
| :--- | :--- | :--- | :--- |
| **`SEV-1` (Critical Security / Safety)** | Cross-tenant RLS leak, prompt-injection bypass mutating state, secret leak, or missing `RED FLAG` on hazardous chemical claim | `< 5 min` | Flip Cloud Run kill-switch (`MOCK_AI=true` or maintenance `503`), rotate secrets, roll back per `rollback.md`. |
| **`SEV-2` (Provider Brownout / SLA Breach)** | `Gemini 4 Carbon` `429`/`504` spike (`fallback_triggered > 5%`), Sync `P95 > 400 ms`, or ARQ queue lag `> 60 s` | `< 15 min` | Verify `ENABLE_PROVIDER_FALLBACK=true` circuit-breaker active; scale ARQ worker concurrency or switch `LLM_PROVIDER=ollama` / secondary endpoint. |
| **`SEV-3` (Platform Extractor Drift)** | Instagram / X / YouTube DOM or syndication change increasing Tier-1 extraction misses `> 30%` | `< 4 hours` | Confirm Tier-2 `needs_user_assist` dropzone (`0%` crash rate) is serving users cleanly; update `yt-dlp` / parser fixtures on a feature branch. |

---

## 2. Diagnostic Triage Commands

1. **Inspect PII-Scrubbed Telemetry Spans & Fallback Rate:**
   - Check `TelemetryCollector` / Langfuse filter `fallback_triggered = true` and `primary_error` (`TimeoutError`, `RateLimitError`).
   - Confirm `LITELLM_LOCAL_MODEL_COST_MAP=True` is set in container env (prevents `5.3 s` cold-start GitHub DNS stall).
2. **Verify Tenant Isolation & Cascading Delete Health:**
   ```bash
   cd apps/ai-engine && uv run --no-sync pytest tests/test_phase4_security_and_privacy.py -v
   ```
3. **Secret Rotation (`SEV-1` Credential Exposure):**
   - Revoke exposed key in Google AI Studio / Neon / Upstash / Clerk / Cloudflare R2.
   - Update Google Cloud Secret Manager version and redeploy revision.
   - Run `make secret-scan` (`gitleaks`) across full Git history before reopening traffic.
