# Spec 02: Phase 1 — Core Lifestyle Engine & Accessible UI

> **Phase:** Act II — Phase 1 (Weeks 2–3)  
> **Branch:** `feat/phase-1-core-lifestyle-engine`  
> **Status:** Active  
> **Gate Target:** Gate 1 (EMA math, Slot Capacity Governor, Today's Flow, Taxonomy Bento Explorer, Incubator & Habit Swap, Playwright E2E + WCAG 2.1 AA Dark/Light contrast, Sync API P95 `< 250 ms`)

---

## 1. Scope & Behavioral Contracts

### 1.1 Forgiving Automaticity EMA Engine (`apps/ai-engine/lifestyle/automaticity.py`)
Given prior automaticity $A_{t-1} \in [0.0, 1.0]$:
- **Completed ($c_t = 1$):**
  $$A_t = A_{t-1} + 0.045 \times (1.0 - A_{t-1})$$
- **Missed ($c_t = 0$):**
  $$A_t = \max\bigl(0.0, A_{t-1} \times (1.0 - 0.025)\bigr)$$
- **Graduation Invariant:**
  - When $A_t \ge 0.80$ for an `active` atom, status transitions atomically to `second_nature`, freeing `1` active slot unit in its assigned `LifestyleSlot` and logging both `completed` and `graduated` `ActionEvent` records.
  - Response surfaces the top waiting `incubator` item in that slot (or global incubator) as `graduation_promotion_candidate`.

### 1.2 Cognitive Load Governor (`apps/ai-engine/lifestyle/governor.py`)
- Each circadian slot enforces `max_active_capacity` (default `3`, configurable `3..4` in standard Phase 1 UX, bounded `1..6` in DB).
- Only `status == "active"` atoms count toward `active_count`.
- When creating/approving a behavioral primitive (`micro_habit`, `contextual_rule`, `experiment`):
  - If `active_count < max_active_capacity` and `not hype_flagged`: `status = "active"`, `overflow_routed = False`.
  - If `active_count >= max_active_capacity` or `hype_flagged`: `status = "incubator"`, `overflow_routed = True`.
- When `primitive_type == "mental_model"`: stored for conceptual taxonomy browsing without consuming circadian slot capacity (`slot_id = None` optional or reference-only).
- **Atomic Habit Swap:** Given `active_atom_id` and `incubator_atom_id` targeting the same slot (or moving `incubator_atom_id` into `active_atom_id`'s slot), demotes `active_atom_id` → `incubator` and promotes `incubator_atom_id` → `active` in a single atomic transaction so `active_count` never exceeds `max_active_capacity`.

### 1.3 Sync REST API Contract (`apps/ai-engine/api/lifestyle_routes.py`)
All routes scope strictly to the caller's `user_id` (`X-User-Id` UUID header; defaults to `DEMO_SYSTEM_USER_ID` in local dev when header omitted, rejecting invalid UUIDs with `400` and isolating distinct UUIDs completely):
1. `GET /v1/lifestyle/dashboard` → `DashboardResponse` (`slots`, `incubator_queue`, `domains`, `stats`).
2. `POST /v1/lifestyle/captures/manual` → `ManualCaptureResponse` (creates `RawCapture` + governed `KnowledgeAtom`, returning placement outcome & overflow reason).
3. `POST /v1/lifestyle/atoms/{atom_id}/check-in` → `CheckInResponse` (`completed: bool`, updated atom, delta, `graduated: bool`, `promotion_candidate`).
4. `POST /v1/lifestyle/atoms/{atom_id}/promote` → `AtomOut` (promotes `incubator` → `active` if slot has free capacity; `409 Conflict` if full).
5. `POST /v1/lifestyle/swap` → `SwapResponse` (atomically swaps one `active` atom with one `incubator` atom).
6. `PATCH /v1/lifestyle/slots/{slot_key}/capacity` → `SlotOut` (updates `max_active_capacity` in `[3, 4]`).
7. `POST /v1/system/dev-reset` (enabled **only** when `MOCK_AI=true` for deterministic Playwright E2E test setup, optionally seeding a `0.792` near-graduation atom to verify single-click graduation deterministically).

### 1.4 Persistence Adapter Parity (`apps/ai-engine/db/lifestyle_repo.py`)
- `PostgresLifestyleRepository`: Uses SQLAlchemy 2.0 Async + `rls_user_session` against PostgreSQL 16 + RLS when `DATABASE_URL` is configured with `USE_POSTGRES_STORAGE=true`.
- `SqliteLifestyleRepository`: Uses lightweight local SQLite (`SQLITE_DB_PATH`, defaulting to `.local_osmosis.sqlite3` in dev / `:memory:` or temp path in tests) auto-seeded with the identical `11` domains and `8` circadian slots so `make dev-lite` and CI E2E run with two thin processes and zero daemon setup.

### 1.5 Accessible Next.js UI (`apps/web/`)
- **Today's Flow Timeline:** All `8` circadian slots with zeitgeber cues, time windows, `active_count / max_active_capacity` load meters, check-in actions (`Complete` / `Miss`), automaticity progress bars, `Second Nature` badges, and Graduation Promotion Banner.
- **Life Taxonomy Bento Explorer:** Interactive `11`-domain Bento grid with validation-lens pills (`empirical`, `technical`, `traditional`), per-domain counts, and filtered atom inspection.
- **Incubator Queue & Habit Swap Modal:** Accessible modal (`role="dialog"`, `aria-modal="true"`, keyboard `Escape` support) to swap an incubating protocol with an active protocol when a slot is full.
- **Quick Manual Capture Modal (`+ Capture Insight` & `Cmd+K` / `Ctrl+K`):** Accessible form for manual protocol entry.
- **Dark & Light Theme Support:** High-contrast theme switcher meeting **WCAG 2.1 AA** (`>= 4.5:1` text contrast) across both Dark and Light palettes.

---

## 2. Automated Gate 1 Verifiers (Definition of Done)
1. **Unit & Contract Suite (`apps/ai-engine/tests/test_lifestyle_engine.py`):**
   - Verifies exact EMA completion/miss floating-point math, graduation at `>= 0.80`, capacity overflow to `incubator`, `409` on full-slot promote, atomic Habit Swap, cross-user `X-User-Id` isolation, and parity against live PostgreSQL 16 + RLS.
2. **Playwright E2E + Axe WCAG 2.1 AA Suite (`apps/web/tests/e2e/phase1-lifestyle.spec.ts`):**
   - Manual capture into `Upon Waking` (`1/3 -> 2/3 -> 3/3`) + 4th capture overflowing automatically to **Incubator Queue** + **Habit Swap Modal** resolution.
   - Check-in crossing `80%` threshold → **Second Nature** graduation + one-click promotion of top Incubator item.
   - Life Taxonomy Bento Explorer navigation + `@axe-core/playwright` zero-violation scan in **both Dark Mode and Light Mode**.
3. **Sync API Latency Benchmark:**
   - Measure live HTTP P50/P95 latency on `/v1/lifestyle/dashboard` (`target P95 < 250 ms`) and record in `docs/metrics-ledger.md`.
