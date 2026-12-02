# Spec 08 — Final v1.0.0 Completion Audit: JWT Auth, Rate Limiter & Direct Book/PDF Excerpt UI

- **Phase:** Final Blueprint Completeness Sweep (`v1.0.0` Tag Preparation)
- **Branch:** `feat/v1-final-auth-ratelimit-and-excerpt-intake`
- **Status:** In Progress

---

## 1. Objective

Close the final architectural polish items identified in a line-by-line audit of `docs/architecture.md` across all six system layers:
1. **JWT Bearer Authentication (`apps/ai-engine/api/auth_and_ratelimit.py`):**
   - Implement RFC 7519 HS256 JWT verification (`Authorization: Bearer <token>`) with constant-time `hmac.compare_digest` signature validation, `exp` expiration checking, and `sub` UUID resolution.
   - Reject malformed, forged, or expired Bearer tokens with `HTTP 401 Unauthorized`.
   - Enforce mandatory Bearer JWT in `APP_ENV=production` when `REQUIRE_AUTH_IN_PROD=true`, while seamlessly supporting `X-User-Id` / `X-Osmosis-User-Id` / `DEMO_SYSTEM_USER_ID` in local `MOCK_AI=true` and Zero-Signup Live Demo modes.
2. **Sliding-Window API Rate Limiter (`RateLimitMiddleware`):**
   - Protect `/v1/*` endpoints against burst abuse using a thread-safe per-tenant/IP sliding-window counter (`RATE_LIMIT_RPM`, default `240/min`), returning `HTTP 429 Too Many Requests` + `Retry-After: 60` + `X-RateLimit-Limit` / `X-RateLimit-Remaining` headers.
3. **Direct Book / Podcast / PDF Excerpt Intake UI (`SocialLinkIntakePanel.tsx`):**
   - Wire `POST /v1/captures/text` (`submitTextExcerpt` in `apps/web/lib/api.ts`) into a clean `Social URL` / `Book · PDF · Podcast Excerpt` intake toggle + `.txt`/excerpt file drop + 1-click `Sample Book Excerpt (3 Atoms)` demo button, plus Spaced-Repetition badge display for `mental_model` items in `TaxonomyBentoExplorer.tsx`.
4. **End-to-End Verification & `v1.0.0` Release Tag:**
   - Verify via `tests/test_auth_ratelimit_and_excerpt.py`, live PostgreSQL 16 RLS suite, `12/12` Playwright E2E + WCAG 2.1 AA tests, `make ci`, `gitleaks`, merge to `main`, and create annotated Git tag `v1.0.0`.
