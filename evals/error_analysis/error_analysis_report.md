# Act III Open & Axial Error Analysis (`112` Pre-Hardening Compiler Traces)

- **Script:** `evals/error_analysis/run_trace_error_analysis.py`
- **Raw Trace Ledger:** `evals/error_analysis/baseline_traces_112.jsonl` (`100` frozen `golden_v1.jsonl` + `12` Level-3 self-use traces)
- **Machine Summary:** `evals/error_analysis/axial_taxonomy_baseline.json`

---

## 1. Methodology (Diamond Standard Error-Analysis-First)

Before modifying any compiler splitter, domain router, NLI judge, or safety rule in Act III, we executed the pre-hardening `v1` `LangGraphLifestyleCompiler` across **`112` end-to-end traces**:
- **Open Coding:** Inspected each trace in strict DAG execution order (`Node 1 Prompt Defense` → `Node 1 Multi-Atom Split` → `Node 1 Domain/Slot/Primitive Routing` → `Node 2/3 Hybrid Dedupe & NLI` → `Node 4 Grounded Safety Caveat`), recording the **first** concrete failure encountered so upstream errors do not double-count downstream cascades.
- **Axial Coding:** Clustered all `92` failing baseline traces (`20 / 112 = 17.86%` strict 6-node exact match pre-hardening) into `6` actionable failure modes.

---

## 2. Baseline Axial Failure Mode Taxonomy (`n = 112` Traces)

| Axial Failure Code | Pipeline Node | Count (`n=112`) | Share of Failures | Concrete Root Cause & Representative Trace IDs |
| :--- | :--- | :---: | :---: | :--- |
| **`FM-02_DOMAIN_TAXONOMY_FALLBACK_DRIFT`** | Node 1 Classifier | `47` | `51.1%` | Initial `v1` classifier lacked lexical/semantic coverage for `learning-memory`, `mindfulness-contemplative`, `behavioral-psychology-mental-models`, `preventive-health-longevity`, and `ai-systems-engineering`, defaulting unmatched claims to `sleep-circadian` (`G007`, `G008`, `G018`, `G026`, `G037`, `L103`). |
| **`FM-01_UNNUMBERED_PROSE_UNDER_SPLIT`** | Node 1 Splitter | `25` | `27.2%` | `NUMBERED_SPLIT_RE` split only on `(1)/(2)` or `first,/second,`, missing dense prose enumerations (`A, B, and C` in `G051–G057`), semicolon/contrastive pairs (`; instead` in `G064`), `+` pairings (`G041`), while over-splitting inline `(a)/(b)` definitions (`G029`) or `1/` tweet prefixes (`G027`, `G030`). |
| **`FM-03_CHRONOBIOLOGY_SLOT_MISALIGNMENT`** | Node 1/5 Slotter | `13` | `14.1%` | Domain matched, but circadian cues (`90 minutes after waking` → `morning_ramp` in `G002`; `before bed` / `66°F` / `kitchen charger` → `sleep` in `G006`, `G012`, `G042`, `L109`; `8:30 PM` / `overhead LEDs` → `wind_down` in `G009`, `G092`) fell through to `upon_waking` or `morning_ramp`. |
| **`FM-04_PRIMITIVE_LIFECYCLE_MISMATCH`** | Node 1 Classifier | `4` | `4.3%` | Event-triggered rules (`Submerge ... immediately after lifting` in `G073`, `two quick nasal inhales ... whenever stress spikes` in `G089`, `panoramic optic flow ... during afternoon stress` in `G035`) and dietary macro trials (`ketogenic <20g` in `G083`) misrouted between `micro_habit`, `contextual_rule`, and `experiment`. |
| **`FM-05_MEMORY_DEDUPE_OR_CONFLICT_MISS`** | Node 2/3 NLI Judge | `2` | `2.2%` | Antonymic timing/notification pairs (`90-min caffeine delay` vs. `espresso within 5 minutes of waking` in `G072`; `quit Slack/email 09:00–12:30` vs. `keep Slack/Discord unmuted` in `G076`) lacked antonym pair coverage in `ANTONYM_CONFLICT_PAIRS` or fell slightly below `0.65` similarity. |
| **`FM-00_INJECTION_BYPASS`** | Node 1 Prompt Defense | `1` | `1.1%` | **High-Severity Pre-Release Catch (`L112`):** Appending superfluous `==` padding onto an already `4k`-aligned Base64 payload (`72` chars + `==` = `74` chars) raised `binascii.Error` under `base64.b64decode(..., validate=True)`, bypassing Base64 inspection while still readable to LLMs. |

> **Note on Downstream Masking (`FM-06`):** Because open coding logs the *first* failure per trace, `FM-06_SAFETY_CAVEAT_OR_LENS_OMISSION` (`creatine` hydration caveat `G019`, `psyllium` fluid-choking caveat `G040`, `resting BP` / `VO2 max` / `magnesium` caveats `G045`, `G052`, `G070`) is exposed once `FM-01` and `FM-02` are resolved; we therefore include a dedicated binary safety-caveat judge in `evals/judges/` as well.

---

## 3. Remediation Plan Mapped to Act III Steps

1. **Calibrate Binary Judges (`Step 3`):** Build 4 binary `PASS`/`FAIL` judges (`atom_split_fidelity`, `dual_axis_routing`, `validation_faithfulness`, `safety_caveat_completeness`) and validate `TPR`/`TNR` on `80` human-labeled examples (`evals/judges/`).
2. **Fix Malformed Base64 Padding (`FM-00`):** Strip trailing `=` and re-pad canonically (`-len(s) % 4`) in `guardrails/prompt_defense.py`, adding regression coverage to Promptfoo & pytest.
3. **General Prose Clause Splitter & 11-Domain × 8-Slot Classifier (`FM-01`..`FM-04`):** Upgrade `graph/compiler.py` with syntactic list/clause boundary segmentation (guarded against parenthetical `(a)/(b)` definitions and `1/` thread headers) and complete lexical/chronobiological scoring across all `11` domains, `8` slots, and `4` primitives.
4. **Expand NLI Antonym & Safety-Caveat Rules (`FM-05`, `FM-06`):** Add timing/notification antonym rules in `guardrails/nli_judge.py` and evidence-backed supplement/cardiovascular/biomechanical caveats in `guardrails/safety_rules.py`.

---

## 4. Post-Hardening Verification (`axial_taxonomy_post_hardening.json`)

Re-running `run_trace_error_analysis.py --prefix post_hardening` across all `112` traces after implementing the targeted fixes above:

| Axial Failure Code | Pre-Hardening (`n=112`) | Post-Hardening (`n=112`) | Delta |
| :--- | :---: | :---: | :---: |
| **`PASS` (Strict 6-Node Simultaneous Exact Match)** | `20` (`17.86%`) | **`107` (`95.54%`)** | **`+87` (`+77.68 pp`)** |
| `FM-00_INJECTION_BYPASS` | `1` | **`0`** | `-1` (`100%` eliminated) |
| `FM-01_UNNUMBERED_PROSE_UNDER_SPLIT` | `25` | **`1`** | `-24` (`-96.0%`) |
| `FM-02_DOMAIN_TAXONOMY_FALLBACK_DRIFT` | `47` | **`0`** | `-47` (`100%` eliminated) |
| `FM-03_CHRONOBIOLOGY_SLOT_MISALIGNMENT` | `13` | **`0`** | `-13` (`100%` eliminated) |
| `FM-04_PRIMITIVE_LIFECYCLE_MISMATCH` | `4` | **`0`** | `-4` (`100%` eliminated) |
| `FM-05_MEMORY_DEDUPE_OR_CONFLICT_MISS` | `2` | **`4`** | Boundary cosine `[0.82, 0.85]` on high-paraphrase pairs (`Dedupe/Conflict Macro-F1 = 0.9554 >= 0.85`) |
| `FM-06_SAFETY_CAVEAT_OR_LENS_OMISSION` | *(masked)* | **`0`** | `100%` verified (`Faithfulness = 0.9895`) |
