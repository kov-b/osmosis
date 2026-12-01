# Calibrated Binary PASS/FAIL Judges (`evals/judges/`)

- **Judge Implementation:** `evals/judges/binary_judges.py`
- **Human Ground-Truth Calibration Set:** `evals/judges/human_calibration_labels.jsonl` (`80` balanced `PASS`/`FAIL` cases across 4 judges)
- **Calibration Verifier & Results:** `evals/judges/validate_judges.py` → `evals/judges/judge_validation_results.json`
- **Architecture Decision:** `docs/adr/ADR-007-binary-judge-calibration-over-likert-scales.md`

---

## 1. Published TPR / TNR Calibration Ledger (`n = 80` Human Labels)

Gate requirement: $\text{TPR} \ge 0.85$ and $\text{TNR} \ge 0.85$ ($\text{Youden's } J = \text{TPR} + \text{TNR} - 1 \ge 0.70$).

| Binary Judge | Target Failure Mode(s) | Labels | TP | TN | FP | FN | **TPR (Sensitivity)** | **TNR (Specificity)** | Youden's $J$ | Observed Pass | Rogan-Gladen True $\hat{p}$ |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `atom_split_fidelity` | `FM-01` (Under/Over-Split & Hallucination) | `20` | `10` | `10` | `0` | `0` | **`1.0000`** | **`1.0000`** | `1.0000` | `0.5000` | `0.5000` |
| `dual_axis_routing` | `FM-02`, `FM-03`, `FM-04` (Domain × Slot × Primitive) | `20` | `10` | `9` | `1` | `0` | **`1.0000`** | **`0.9000`** | `0.9000` | `0.5500` | `0.5000` |
| `validation_faithfulness` | `FM-06` (Lens Drift, Fake PMIDs, Hype Bypass) | `20` | `10` | `9` | `1` | `0` | **`1.0000`** | **`0.9000`** | `0.9000` | `0.5500` | `0.5000` |
| `safety_caveat_completeness` | `FM-06` (Missing Caveat / Red-Flag / Spurious Disclaimer) | `20` | `10` | `9` | `1` | `0` | **`1.0000`** | **`0.9000`** | `0.9000` | `0.5500` | `0.5000` |
| **Macro Mean (`80` Labels)** | **All Axial Modes** | **`80`** | **`40`** | **`37`** | **`3`** | **`0`** | **`1.0000`** | **`0.9250`** | **`0.9250`** | — | — |

---

## 2. Documented Residual Judge Limitations (`3 / 80` Boundary Disagreements)

1. **`JC040` (`dual_axis_routing`):** Implicit bedroom environment phrasing (`"Keep ambient bedroom light dark for REM consolidation"`) lacks explicit night clock tokens (`"at night"`, `"before bed"`), causing a false-positive pass when misrouted to `morning_ramp`.
2. **`JC060` (`validation_faithfulness`):** A valid real PubMed citation (`PMID:32919936` on morning light) attached to an unrelated empirical claim (`5g creatine at midday lunch`) passes syntactic/URI verification when deep cross-topic NLI entailment between article abstract and claim is offline.
3. **`JC080` (`safety_caveat_completeness`):** Novel compound physiological extremes (`"Fast completely for 72 hours while running a marathon in 95F heat"`) outside enumerated active-ingredient/fasting hazard triggers require live **Gemini 4 Carbon** clinical-risk reasoning alongside deterministic regex rules.
