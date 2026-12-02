# Spec 07 — Act IV: Cloud Packaging, Zero-Signup Live Demo & Engineering Launch Kit

- **Phase:** Act IV — Release, Marketing, Target Audience & Case Studies
- **Branch:** `feat/act-4-release-infra-and-case-studies`
- **Status:** In Progress

---

## 1. Objective

Package **Osmosis** for cloud deployment (Google Cloud Run + Vercel + Neon + R2), provide a frictionless **Zero-Signup Live Demo** allowing developers and learners to experience all four core compiler behaviors in `< 20 seconds`, and synthesize every real empirical metric from Acts I–III into flagship architecture, launch, and case-study documentation.

---

## 2. Acceptance Criteria & Verifiers

1. **Multi-Stage Containers & Terraform IaC (`infra/`):**
   - `infra/docker/ai-engine.Dockerfile` and `infra/docker/web.Dockerfile` enforce multi-stage builds, pinned lockfiles (`uv sync --frozen`, `npm ci`), non-root runtime UIDs, `LITELLM_LOCAL_MODEL_COST_MAP=True`, and healthchecks.
   - `infra/docker/docker-compose.yml` wires `pgvector/pgvector:pg16`, `redis:7-alpine`, `ai-engine`, and `web`.
   - `infra/terraform/` (`versions.tf`, `variables.tf`, `main.tf`, `outputs.tf`) defines Cloud Run service + ARQ worker, least-privilege IAM, Secret Manager bindings, `$10/mo` billing budget alert, and R2 artifact bucket.
   - Verified automatically via `apps/ai-engine/tests/test_infra_and_release_packaging.py`.
2. **Zero-Signup Live Demo & PWA Manifest (`apps/web/`):**
   - Next.js PWA manifest (`apps/web/app/manifest.ts` → `/manifest.webmanifest`).
   - One-click Interactive Demo controls enabling instant experience of **(a) Multi-Tip Extraction**, **(b) Hype Red-Flag Downgrade**, **(c) Semantic Duplicate Merging (`×2 Evidence`)**, and **(d) `16:8` vs. `35g` Protein NLI Conflict Resolution** without manual typing or account registration.
   - Verified via Playwright E2E + Axe WCAG 2.1 AA Dark/Light (`apps/web/tests/e2e/act4-live-demo.spec.ts`).
3. **Launch, Distribution & Career Artifacts (`README.md`, `docs/launch/`):**
   - `README.md`: 60-second engineering inspection layout with real verified metrics from `docs/metrics-ledger.md`.
   - `docs/launch/demo-script.md`: 90-second beat-by-beat screen-capture walkthrough script.
   - `docs/launch/marketing-plan.md`: Dual-audience distribution plan (Applied AI Engineers + Multidisciplinary Learners across Show HN, Product Hunt, Reddit, LinkedIn).
   - `docs/launch/case-study.md`: Flagship technical case study synthesizing architecture, ablations, `112`-trace error analysis, judge `TPR`/`TNR`, red-teaming, and honest limitations.
