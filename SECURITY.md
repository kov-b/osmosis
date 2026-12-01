# Security Policy & Threat Model Foundation (`SECURITY.md`)

> **Status:** Act I Baseline (Full OWASP LLM Top 10 2026 & Agentic ASI01–ASI10 control verification completes in Act II Phase 4)

## Core Security Invariants (Enforced from Day 1)
1. **Zero Hardcoded Secrets:** Credentials live exclusively in `.env` (gitignored) or cloud secret managers. `.env.example` contains placeholder keys only.
2. **Human-in-the-Loop Mutation Boundary:** Extracted claims from external links/text are untrusted inputs. No agent node may write active habits or mutate routines without pausing at LangGraph `interrupt()` for explicit user approval.
3. **Untrusted Input Sandboxing:** All external transcripts, OCR text, captions, and web snippets must be wrapped in `<untrusted_source>` XML delimiters and sanitized prior to prompt assembly.
4. **Tenant Isolation:** PostgreSQL Row-Level Security (RLS) on `user_id` is mandatory before storing multi-user data, accompanied by automated cross-tenant `403` tests and one-click cascading export/delete before outside user testing.

## Reporting Issues
During local pre-production, log any discovered security defect immediately in `docs/build-journal.md` and block promotion across phase gates until remediated with a regression test.
