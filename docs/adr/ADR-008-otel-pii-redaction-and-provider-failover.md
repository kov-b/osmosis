# ADR-008: PII-Redacted OpenTelemetry Tracing & Circuit-Breaking Provider Failover

- **Status:** Accepted
- **Date:** 2026-12-01
- **Deciders:** Principal Applied AI & Full-Stack Systems Engineer (Osmosis Act III)
- **Phase:** Act III — Post-Production

---

## 1. Context

In production, multimodal compilation spans FastAPI HTTP/SSE endpoints, ARQ background workers, external search APIs (PubMed/Tavily), and **Gemini 4 Carbon** inference calls. Two operational risks must be mitigated before launch:
1. **Telemetry PII Leakage (`OWASP LLM02`):** Raw captures, headers, or user notes may inadvertently contain email addresses, bearer tokens, phone numbers, or API keys that must never be exported to Langfuse Cloud or OTel collectors.
2. **Upstream Model Timeout / Rate-Limit Cascades (`OWASP LLM10`):** Transient `429` or `504` responses from primary cloud inference must neither hang async workers past our `12.0 s` P95 SLA nor exceed our `$0.004`/capture unit-economics ceiling.

---

## 2. Decision

1. **Deterministic Pre-Export PII Scrubber (`apps/ai-engine/api/telemetry.py`):**
   - Every span attribute, prompt preview, and error payload passes through `redact_pii()` before recording in memory or exporting to Langfuse/OTLP—masking emails (`[REDACTED_EMAIL]`), bearer/API tokens (`[REDACTED_SECRET]`), phone numbers (`[REDACTED_PHONE]`), and hashing raw `user_id` values (`sha256[:12]`) on external trace exports.
2. **Token & Unit-Economics Ledger in `LLMAdapter`:**
   - Every `LLMAdapter.complete()` call records prompt/completion token estimates, latency, and **Gemini 4 Carbon** unit-cost accounting (`$0.15 / 1M` input tokens, `$0.60 / 1M` output tokens), exposing real-time per-capture cost telemetry and hard `max_tokens` caps.
3. **Bounded Timeout + Automatic Secondary Failover (`apps/ai-engine/llm/adapter.py`):**
   - Primary calls enforce strict `llm_timeout_seconds` (`15 s` default; configurable per request). On `TimeoutError` or upstream provider error when `enable_provider_fallback=True`, `LLMAdapter` automatically fails over once to the configured local/secondary model (`ollama/qwen2.5:3b-instruct-q4_K_M` or deterministic structured extractor) and tags the span `fallback_triggered=true`.

---

## 3. Alternatives Considered

- ** Log-Everything & Redact Downstream in Langfuse UI:** Rejected because sensitive data would already traverse the network boundary and persist in ingestion buffers before masking.
- **Unbounded Exponential Backoff (`5+` Retries):** Rejected because long retries blow past the `<= 12.0 s` async compilation P95 target and amplify tail latency under provider brownouts.

---

## 4. Consequences

- Zero raw PII or credentials ever leave the FastAPI/worker process in trace attributes.
- Fault-injection tests (`tests/test_fault_injection_and_telemetry.py`) deterministically prove sub-second graceful failover when primary inference times out or errors.

---

## 5. Revisit Triggers

- If rolling 1-hour fallback rate exceeds `5%` in production telemetry, trigger PagerDuty/alerting runbook (`docs/runbooks/incident-response.md`) and inspect upstream Gemini quota or regional latency.
