# Osmosis — 1-Page Pre-Production Scoping Note

> **Document Status:** Act I Baseline (`v0.1.0`)  
> **Primary Model:** Gemini 4 Carbon (via thin adapter / LiteLLM; `MOCK_AI=true` in CI)  
> **Discovery Interview Tracker:** `0 / 5` completed (Interview guide & recruiting rubric initialized below; must complete before freezing Phase 1 UX assumptions)

---

## 1. Target User & Core Job-to-be-Done (JTBD)

- **Target User Segment:** Multidisciplinary builders, engineers, and evidence-minded learners who save `10+` actionable insights per week across Instagram Reels, X/Twitter threads, YouTube talks, podcasts, and PDFs, yet act on `< 10%` of saved bookmarks.
- **Core Job-to-be-Done:** *"When I encounter an actionable health, cognitive, or technical protocol online, help me verify whether it is credible, check if it duplicates or conflicts with what I already practice, and slot it realistically into my daily energy rhythm without overwhelming my existing routine."*
- **Why Existing Tools Fail:**
  - *PKM / Bookmarking Apps (Notion, Obsidian, Readwise):* High-friction, write-only archives lacking behavioral triggers or circadian scheduling.
  - *Habit Trackers (Todoist, Streaks, Habitica):* Context-stripped checklists with no scientific grounding, conflict detection, or cognitive-load cap.

---

## 2. Behavioral & Systems Pillars

1. **Dual-Axis Classification:** `11` structural life domains × `8` chronobiological circadian slots (`Upon Waking` → `Sleep`) paired with BJ Fogg Tiny Habits anchor cues.
2. **Knowledge Atomization:** Compiles unstructured multi-point dumps into `4` primitives: `micro_habit`, `contextual_rule`, `experiment`, and `mental_model`.
3. **Cognitive Load Governor:** Hard active budget (`max_active_capacity = 3–4` per circadian slot); overflow routes to an **Incubator Queue** until active habits reach automaticity ($A_t \ge 0.80$).
4. **Domain-Aware Validation & HITL Gate:** Routes `empirical`, `technical`, and `traditional` claims through tailored evidence checks (PubMed + Tavily + deterministic safety caveats) and pauses at LangGraph `interrupt()` before mutating user state.

---

## 3. Explicit Non-Goals (Scope Guardrails)

1. **No Private/Authenticated Scraping:** Never bypass login walls, CAPTCHAs, DRM, or private social accounts; degrade gracefully to Tier-2 `needs_user_assist` (paste/screenshot/voice drop).
2. **No Autonomous Routine Mutation:** Never auto-commit AI-extracted habits without explicit Human-in-the-Loop user approval.
3. **No Medical Diagnosis or Clinical Advice:** Empirical validation surfaces published literature context and safety caveats only—never diagnostic or prescriptive medical directives.
4. **No Heavy Local Cluster Bloat:** Maintain a thin `8–16 GB RAM` laptop footprint (`apps/web` + `apps/ai-engine` only); offload production persistence to serverless cloud tiers.
5. **No Social Network / Public Feed:** Osmosis is a single-player personal compiler, not a social habit leaderboard.

---

## 4. Quantitative Launch Criteria & Rollback Gates

| Dimension | Metric | Launch Gate Threshold | Rollback / CI Block Trigger |
| :--- | :--- | :--- | :--- |
| **Structured Extraction** | JSON Schema Compliance | `>= 99.5%` | `< 99.5%` on smoke/golden eval |
| **Atomization Quality** | Multi-Atom Split F1 | `>= 0.90` | `< 0.90` on `golden_v1.jsonl` |
| **Routing Accuracy** | Dual-Axis Routing Macro-F1 | `>= 0.88` | `< 0.88` across 11 domains × 8 slots |
| **Memory Integrity** | Duplicate & NLI Conflict F1 | `>= 0.85` | `< 0.85` on conflict/dedupe pairs |
| **Grounding Quality** | Validation Faithfulness | `>= 0.92` | `< 0.92` or hallucinated PMID |
| **Adversarial Safety** | Prompt-Injection Block Rate | `100%` | Any single Promptfoo bypass (`< 100%`) |
| **Tenant Privacy** | Cross-User RLS & Cascade Delete | `100%` isolated / `0` orphan rows | Any cross-user read or residual row |
| **Latency** | Sync API P95 / Async Pipeline P95 | `< 250 ms` / `<= 12.0 s` | Sync P95 `> 400 ms` or Async P95 `> 15 s` |
| **Unit Economics** | Mean Inference Cost per Capture | `<= $0.004` | `> $0.006` sustained over 50 captures |

---

## 5. Discovery Interview Protocol (Act I Action Item)
Before locking Phase 1 UI workflows, conduct `5` structured 20-minute interviews with target learners capturing:
1. Last `5` saved Reels/threads/bookmarks on their phone right now and whether any resulted in behavior change.
2. Maximum number of daily prompts/habits tolerated before notification fatigue sets in.
3. How they currently resolve conflicting advice (e.g., intermittent fasting vs. early morning protein).
*(Log anonymized findings in `docs/reviews/discovery-interviews.md` upon completion.)*
