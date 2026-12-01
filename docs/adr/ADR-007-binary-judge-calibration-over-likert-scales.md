# ADR-007: Axial-Coding Binary PASS/FAIL Judges & TPR/TNR Calibration Over Likert Scales

- **Status:** Accepted
- **Date:** 2026-12-01
- **Deciders:** Principal Applied AI & Full-Stack Systems Engineer (Osmosis Act III)
- **Phase:** Act III — Post-Production

---

## 1. Context

Osmosis evaluates unstructured-to-structured behavioral compilation across multi-clause splitting, dual-axis (`11` domain × `8` circadian slot) routing, PubMed/Tavily grounding faithfulness, and topical/metabolic safety caveats. Industry teams frequently default to generic `1–5` Likert-scale LLM-as-a-Judge prompts ("Rate helpfulness from 1 to 5"), which suffer from central-tendency bias (`3.8–4.2` clustering), poor inter-annotator agreement, and uncalibrated false-positive rates that hide concrete regressions in CI.

---

## 2. Decision

1. **Error Analysis Before Judge Construction:** We run open coding (recording the first concrete failure per trace across `112` traces) followed by axial coding (`FM-01`..`FM-06`) *before* writing automated evaluators, ensuring every judge targets an observed failure mode rather than hypothetical rubric prose.
2. **Strict Binary `PASS` / `FAIL` Judges Only:** All evaluators in `evals/judges/binary_judges.py` emit a boolean `passed: bool` plus a single structured `failure_code` and `rationale`—never ordinal `1–5` scores.
3. **Empirical TPR/TNR Calibration (`80` Ground-Truth Labels):** Every binary judge is validated against `20` stratified ground-truth human-labeled positive and negative examples (`80` total across 4 judges in `evals/judges/human_calibration_labels.jsonl`). We publish exact Confusion Matrices (`TP`, `TN`, `FP`, `FN`), **True Positive Rate ($\text{TPR} = \frac{TP}{TP + FN}$)**, **True Negative Rate ($\text{TNR} = \frac{TN}{TN + FP}$)**, and the **Rogan-Gladen bias-corrected prevalence estimator**:
   $$\hat{p}_{\text{true}} = \text{clip}_{[0,1]}\!\left(\frac{\hat{p}_{\text{obs}} + \text{TNR} - 1}{\text{TPR} + \text{TNR} - 1}\right)$$
   requiring $\text{TPR} \ge 0.85$ and $\text{TNR} \ge 0.85$ ($\text{TPR} + \text{TNR} - 1 \ge 0.70$) before any judge is permitted to gate CI.

---

## 3. Alternatives Considered

- **`1–5` Likert Scale Judges:** Rejected due to arbitrary boundary variance between `3` and `4`, inability to compute binary `TPR`/`TNR` without post-hoc thresholding, and poor CI signal-to-noise.
- **Uncalibrated Reference-Free Judges:** Rejected because an uncalibrated judge with unknown `TNR` can report `95%` pass rates while silently missing `40%` of safety-caveat omissions.

---

## 4. Consequences

- Every CI failure in `make eval` pinpoints an exact failure code (`FM-01`..`FM-06`) and trace ID.
- Published `TPR`/`TNR` figures allow statistically honest bias-corrected reporting in `docs/metrics-ledger.md`.

---

## 5. Revisit Triggers

- Re-run open/axial coding and re-calibrate `human_calibration_labels.jsonl` whenever `>= 50` new Level-4 production user traces accumulate or when adding a 12th taxonomy domain.
