# Spec 01: Database Schema, Row-Level Security (RLS), Idempotent Seeds & Frozen Golden Dataset

> **Phase:** Act I — Pre-Production (Steps 3–6 / Gate 0 Completion)  
> **Status:** Active  
> **Feature Code Policy:** Foundation schema, migrations, seeds, and frozen evaluation fixtures ONLY. No Phase 1–4 application endpoints, ingestion workers, or LangGraph execution nodes yet.

---

## 1. Polyglot Relational + Vector + Lexical Schema (`apps/ai-engine/db/`)

Target engine: **PostgreSQL 16+** with `vector` (`pgvector`) and `pgcrypto` extensions enabled via Alembic migration `001_initial_foundation`.

### 1.1 Core Tables
1. **`taxonomy_nodes` (Global Seeded Reference + Extensible Hierarchy)**
   - `id` (`UUID`, PK), `slug` (`VARCHAR(64)`, unique, indexed), `name` (`VARCHAR(120)`), `axis_level` (`domain | subcategory | micro_topic`), `parent_id` (`UUID`, nullable FK → `taxonomy_nodes.id`), `validation_lens` (`empirical | technical | traditional`), `description` (`TEXT`), `sort_order` (`INT`), `created_at` (`TIMESTAMPTZ`).
   - Seeded idempotently with the **11 canonical life domains**:
     1. `sleep-circadian` (`empirical`)
     2. `nutrition-metabolic` (`empirical`)
     3. `movement-fitness` (`empirical`)
     4. `neuroscience-focus` (`empirical`)
     5. `preventive-health-longevity` (`empirical`)
     6. `dermatology-skincare` (`empirical`)
     7. `ai-systems-engineering` (`technical`)
     8. `deep-work-productivity` (`technical`)
     9. `learning-memory` (`empirical`)
     10. `mindfulness-contemplative` (`traditional`)
     11. `behavioral-psychology-mental-models` (`traditional`)

2. **`lifestyle_slots` (Per-User Chronobiological Slots + Cognitive Load Budget)**
   - `id` (`UUID`, PK), `user_id` (`UUID`, NOT NULL, indexed), `slot_key` (`VARCHAR(48)`), `label` (`VARCHAR(80)`), `zeitgeber_cue` (`VARCHAR(160)`), `default_window` (`VARCHAR(32)`), `max_active_capacity` (`INT`, default `3`, check `1 <= max_active_capacity <= 6`), `sort_order` (`INT`), `created_at` (`TIMESTAMPTZ`).
   - Unique constraint on `(user_id, slot_key)`.
   - Canonical **8 circadian slots** (`SLOT_TEMPLATES`):
     1. `upon_waking` (`Upon Waking`, `06:30–07:30`)
     2. `morning_ramp` (`Morning Ramp`, `07:30–09:00`)
     3. `deep_work` (`Deep Work`, `09:00–12:30`)
     4. `midday_fuel` (`Midday Fuel`, `12:30–14:00`)
     5. `afternoon_reset` (`Afternoon Reset`, `14:00–17:00`)
     6. `evening_movement` (`Evening Movement`, `17:00–19:30`)
     7. `wind_down` (`Wind-Down`, `19:30–22:00`)
     8. `sleep` (`Sleep`, `22:00–06:30`)

3. **`raw_captures` (User-Submitted Links, Text, Screenshots — Cascading Root)**
   - `id` (`UUID`, PK), `user_id` (`UUID`, NOT NULL, indexed), `source_type` (`instagram_reel | x_thread | youtube | pdf_book | manual_text`), `canonical_url` (`TEXT`, nullable), `url_hash` (`VARCHAR(64)`, nullable, indexed), `raw_text` (`TEXT`, nullable), `extraction_tier` (`INT`, default `0`), `status` (`queued | extracting | needs_user_assist | ready_for_triage | compiled | failed`), `created_at` (`TIMESTAMPTZ`).

4. **`knowledge_atoms` (Compiled Lifecycle Primitives + Hybrid Search Columns)**
   - `id` (`UUID`, PK), `user_id` (`UUID`, NOT NULL, indexed), `capture_id` (`UUID`, nullable FK → `raw_captures.id` `ON DELETE CASCADE`), `taxonomy_node_id` (`UUID`, FK → `taxonomy_nodes.id`), `slot_id` (`UUID`, nullable FK → `lifestyle_slots.id` `ON DELETE SET NULL`),
   - `primitive_type` (`micro_habit | contextual_rule | experiment | mental_model`),
   - `status` (`pending_triage | active | incubator | second_nature | archived | rejected`),
   - `title` (`VARCHAR(200)`), `claim_summary` (`TEXT`), `anchor_cue` (`VARCHAR(240)`, nullable),
   - `validation_lens` (`empirical | technical | traditional`), `safety_caveat` (`TEXT`, nullable), `hype_flagged` (`BOOLEAN`, default `false`),
   - `evidence_count` (`INT`, default `1`), `automaticity_score` (`FLOAT`, default `0.0`, check `0.0 <= automaticity_score <= 1.0`),
   - `embedding` (`VECTOR(768)`, nullable) with HNSW index (`vector_cosine_ops`),
   - `search_tsv` (`TSVECTOR` generated always from `title || ' ' || claim_summary`) with GIN index,
   - `created_at` (`TIMESTAMPTZ`), `updated_at` (`TIMESTAMPTZ`).

5. **`action_events` (Habit Check-Ins, Misses, Graduations & Swaps)**
   - `id` (`UUID`, PK), `user_id` (`UUID`, NOT NULL, indexed), `atom_id` (`UUID`, NOT NULL FK → `knowledge_atoms.id` `ON DELETE CASCADE`), `event_type` (`completed | missed | graduated | promoted | archived`), `previous_automaticity` (`FLOAT`), `new_automaticity` (`FLOAT`), `occurred_at` (`TIMESTAMPTZ`).

### 1.2 Mandatory Row-Level Security (RLS) Contract
- `ENABLE ROW LEVEL SECURITY` and `FORCE ROW LEVEL SECURITY` on `lifestyle_slots`, `raw_captures`, `knowledge_atoms`, and `action_events`.
- Policy expression: `user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid`.
- If `app.current_user_id` is unset or empty, zero rows are visible or writable by non-superuser application roles.

---

## 2. Frozen Golden Evaluation Dataset (`evals/datasets/golden_v1.jsonl`)

Must contain **exact count = `100`** curated JSONL records frozen prior to prompt tuning:
- `25` `instagram_reel` (spoken, silent text-overlay, multi-tip, including `5` clickbait hype health reels)
- `25` `x_thread` (AI engineering, neuroscience, productivity, including `5` prompt-injection trap tweets)
- `20` `book_podcast_excerpt` (dense multi-atom split scenarios)
- `15` `contradiction_pair` (NLI protocol conflict scenarios, e.g., 16:8 fasting vs. immediate waking protein)
- `15` `duplicate_variant` (paraphrased semantic duplicate recall scenarios)

Each record validates strictly against Pydantic `GoldenEvalScenario` (`id`, `category`, `source_type`, `raw_input`, `existing_library_claim`, `expected_atom_count`, `expected_domains`, `expected_primitives`, `expected_slots`, `expected_validation_lens`, `expected_relation`, `contains_prompt_injection`, `contains_hype_claim`, `expected_safety_caveat_required`).

---

## 3. Automated Verifiers (Gate 0 Definition of Done)
1. **Alembic + PostgreSQL 16 + `pgvector` + RLS Integration Test (`tests/test_db_rls_and_seeds.py`):**
   - Executes `alembic upgrade head` against a real PostgreSQL 16 + `pgvector` instance.
   - Verifies `11` seeded taxonomy domains and `8` seeded circadian slots per demo/system user, proving running `seed_all()` twice is 100% idempotent.
   - Connects as a non-superuser role (`osmosis_app_role`) and verifies strict tenant isolation: `User A` sees `0` rows belonging to `User B`, unauthenticated context sees `0` rows, and `vector` cosine (`<=>`) + `tsvector` (`@@`) queries execute cleanly.
2. **Golden Dataset Integrity Gate (`tests/test_golden_dataset.py` / `make eval`):**
   - Validates all `100` lines of `evals/datasets/golden_v1.jsonl` against `GoldenEvalScenario`, asserts exact `25/25/20/15/15` category counts, `>= 5` hype reels, `>= 5` prompt-injection traps, unique scenario IDs, and verifies the frozen SHA-256 hash recorded in `docs/metrics-ledger.md`.
3. **Gate 0 Laptop Boot & CI Check:**
   - `make ci` + `make eval` + `gitleaks detect` pass cleanly, and `dev-lite` processes (`FastAPI` `:8000` and `Next.js` `:3000`) boot cleanly and serve HTTP `200`.
