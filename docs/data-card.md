# Osmosis Data Card & Lifecycle Policy (`docs/data-card.md`)

> **Status:** Act I Pre-Production Governance Baseline

## 1. Data Categories & Provenance
- **User-Submitted Captures (`raw_captures`):** Public URLs, user-pasted excerpts, uploaded screenshots, or short voice notes submitted explicitly by the user.
- **Compiled Knowledge Atoms (`knowledge_atoms`):** Structured habits, contextual rules, experiments, and mental models approved by the user at the HITL gate.
- **Evaluation Fixtures (`evals/datasets/golden_v1.jsonl`):** Synthetic and curated public-domain test cases containing zero real user PII.

## 2. Retention, Consent & Deletion Cascade (Enforced Before Level-4 User Testing)
- **Transient Media:** Extracted audio strips (`16 kHz` WAV) and temporary video files are deleted immediately post-extraction; R2 keyframe artifacts expire or cascade-delete with parent captures.
- **One-Click Export & Cascading Delete:** Implemented and verified in Act II Phase 4 across PostgreSQL (`RLS`), Neo4j (`AuraDB`), Cloudflare `R2`, and Redis caches prior to onboarding any outside usability study participant.
- **Telemetry Redaction:** OpenTelemetry / Langfuse spans redact auth headers, email addresses, and raw user identifiers before export.
