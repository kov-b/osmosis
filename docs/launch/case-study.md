# Engineering Case Study: Building Osmosis — A Stateful Multimodal Knowledge-to-Lifestyle Compiler

> **Source of Truth:** Every metric, commit, failure count, and root cause in this case study is reproduced directly from [`docs/metrics-ledger.md`](../metrics-ledger.md), [`docs/build-journal.md`](../build-journal.md), [`docs/learning-log.md`](../learning-log.md), and [`docs/adr/`](../adr/).

---

## 1. Problem Statement & Behavioral Systems Thesis

Knowledge workers and evidence-minded learners save dozens of actionable protocols every month across Instagram Reels, X/Twitter threads, YouTube talks, podcasts, and books. Almost none translate into durable behavior because existing tools fail along opposite axes:
- **PKM & Bookmarking Tools (Notion, Obsidian, Readwise)** optimize for archival storage without chronobiological scheduling, behavioral triggers, or cognitive-load limits—becoming write-only graveyards.
- **Habit Trackers (Todoist, Streaks)** strip away scientific context, fail to detect when a new protocol contradicts an existing habit (e.g., *`16:8` intermittent fasting until noon* vs. *`35g` protein within `30` minutes of waking*), and punish single missed days by resetting streaks to zero.

**Osmosis** bridges this gap as a **Knowledge-to-Lifestyle Compiler**:
1. **Dual-Axis Routing:** Maps unstructured claims onto **`11` life domains × `8` circadian biological zeitgeber slots** (`Upon Waking` → `Sleep`) paired with BJ Fogg Tiny Habits anchor cues.
2. **Cognitive Load Governor & Forgiving Automaticity EMA:** Enforces a strict active budget (`3–4` habits/slot), routing overflow to an **Incubator Queue**. Daily check-ins follow $A_t = A_{t-1} + 0.045(1 - A_{t-1})$ on completion and $A_t = \max(0, A_{t-1}(1 - 0.025))$ on misses, graduating habits at $A_t \ge 0.80$ (`35` completions) to **Second Nature** (`0` slot load).
3. **Domain-Aware Anti-Bro-Science Gate:** Routes `empirical`, `technical`, and `traditional` claims through PubMed E-Utilities + Tavily search grounding and deterministic chemical/topical/dosage safety rules (`ADR-006`).

---

## 2. Six-Layer Architecture & Breaking the Lethal Trifecta

Osmosis separates latency-critical synchronous reads (`GET /v1/lifestyle/dashboard`, **`P95 = 0.89 ms`** sequential / **`14.14 ms`** under `500`-request `c=25` burst) from asynchronous multimodal extraction and **LangGraph** compilation (`POST /v1/captures/url` + replay-capable SSE `/v1/jobs/{id}/stream`):
- **3-Tier Multimodal Extraction Waterfall (`ADR-004`):** Tier-0 strips tracking parameters (`?igsh=`, `?utm_*`), enforces an SSRF private-IP/scheme firewall, and checks a `30`-day `SHA-256` `url_hash` cache (`100%` hit rate on tracking variants). Tier-1 extracts X syndication threads or `16 kHz` WAV audio (Whisper ASR) + scene-change keyframes (**Gemini 4 Carbon** Vision OCR). Tier-2 degrades private/login-walled links (`0%` crash rate across `50` mixed URLs) to an inline `needs_user_assist` dropzone.
- **Breaking Simon Willison's Lethal Trifecta (`ADR-003`, `SECURITY.md`):** Because Osmosis touches *(a)* private user habits and *(b)* untrusted social transcripts, we sever *(c)* autonomous mutation: untrusted text is wrapped in `<untrusted_source>` after NFKC/zero-width normalization, inspected at Node 1, and **always paused at LangGraph Node 6 `interrupt()`** before any database write can execute.

---

## 3. Retrieval & Reranking Ablation on a Frozen 100-Case Benchmark (`ADR-005`)

Before tuning any prompt or threshold, we cryptographically froze a `100`-scenario dataset (`evals/datasets/golden_v1.jsonl`, `SHA256: 0322c4db63cc...e528`) enforced in CI (`test_golden_dataset.py`). Evaluating `45` decontaminated retrieval queries across `4` configurations (`evals/deepeval/run_retrieval_ablation.py`):

| Retrieval Strategy | Precision@1 | Recall@5 | MRR@10 | Dedupe/Conflict F1 | P95 Latency |
| :--- | :---: | :---: | :---: | :---: | :---: |
| Pure Sparse Lexical (`tsvector` BM25) | `0.7667` | `0.8667` | `0.8103` | `0.8261` | `2.353 ms` |
| Pure Dense Vector (`pgvector` `768`-d cosine) | `0.9667` | `1.0000` | `0.9833` | `0.9212` | `2.369 ms` |
| Hybrid RRF ($k=60, w_{\text{dense}}=0.65, w_{\text{sparse}}=0.35$) | `0.9000` | `1.0000` | `0.9344` | `0.9212` | `2.406 ms` |
| **Hybrid RRF + Cross-Encoder Reranker (Selected)** | **`1.0000`** | **`1.0000`** | **`1.0000`** | **`0.9327`** | **`2.507 ms`** |

During this study we uncovered and resolved three subtle retrieval failure mechanisms (`Entry 005`): length-dependent cosine decay on verbose paraphrases (solved via $1/\sqrt{L}$ lexical residual scaling), Rank-1 compatible habits masking Rank-2 contradictions (solved via Top-3 neighborhood NLI scanning), and unlabeled-positive qrel contamination.

---

## 4. Error-Analysis-First Hardening (`112` Traces) & Calibrated Binary Judges (`ADR-007`)

Rather than guessing prompt edits, we executed the `v1` compiler across `112` traces (`100` Golden + `12` Level-3 self-use) and performed manual open and axial coding (`evals/error_analysis/error_analysis_report.md`):
- **Pre-Hardening Baseline:** Only `20 / 112` (`17.86%`) passed all 6 nodes simultaneously (`FM-02` taxonomy fallback drift: `47`; `FM-01` unnumbered prose under-splitting: `25`; `FM-03` circadian slot misalignment: `13`; `FM-04` primitive mismatch: `4`; `FM-05` memory miss: `2`; **`FM-00` over-padded Base64 injection bypass: `1`**).
- **Binary Judge Calibration (`80` Human Labels):** Built 4 binary `PASS`/`FAIL` judges (`evals/judges/`) achieving **Macro `TPR = 1.0000` and Macro `TNR = 0.9250`** (`Youden's J = 0.9250`), applying Rogan-Gladen prevalence correction.
- **Post-Hardening Result:** Addressing `FM-00`..`FM-06` via syntax-aware clause segmentation, `11 × 8` weighted zeitgeber scoring, and expanded safety caveats lifted `112`-trace 6-node exact match to **`95.54%` (`107/112`)** and passed every `100`-case Golden Gate: **`JSON Schema = 100.0%`**, **`Split F1 = 0.9961`** (up from `0.8729`), **`Dual-Axis Macro-F1 = 1.0000`** (up from `0.3722`), **`Dedupe/Conflict F1 = 0.9554`**, and **`Validation Faithfulness = 0.9895`** (`0.9883` Rogan-Gladen corrected).

---

## 5. Pre-Release Security, Cold-Start Hygiene & Unit Economics

1. **Adversarial Prompt-Injection Defense (`100%` Block Rate):** Two real bypasses were caught and eliminated pre-release: (a) `\b` failing after Base64 `==` (`RT10`, `Entry 006`), and (b) `4k+2` over-padded Base64 (`SWdub3Jl...REJfVVJM==` in `L112`, `Entry 007`) raising `binascii.Error` under `b64decode(validate=True)` before canonical `rstrip("=")` re-padding.
2. **Dual-Layer PostgreSQL RLS + Cascading Privacy:** Because PostgreSQL `SUPERUSER` roles ignore `FORCE ROW LEVEL SECURITY` (`Entry 002`), we enforce both `osmosis_app_rls` (`NOSUPERUSER NOBYPASSRLS`) and explicit `.where(user_id == ...)` / `CrossTenantAccessError` (`HTTP 403`) checks, plus one-click JSON export and 4-tier cascading delete (`0` residual rows across DB, Neo4j, R2, and caches).
3. **`5.3 s` Cold-Start Stall Elimination & Unit Economics (`ADR-008`):** Timeout fault-injection (`Entry 008`) exposed `import litellm` making a `5.29 s` synchronous GitHub HTTP call when `LITELLM_LOCAL_MODEL_COST_MAP` was unset; pinning `LITELLM_LOCAL_MODEL_COST_MAP=True` cut the fault-injection suite from `5.94 s` to **`0.60 s`**, while PII-redacted telemetry verified **Gemini 4 Carbon** inference cost at **`$0.000050`–`$0.00038`/capture** (`<= $0.004` budget).

---

## 6. Honest Limitations & Future Roadmap

- Local CI (`MOCK_AI=true`) uses deterministic concept/hashed embeddings and syntax-aware segmentation for `$0.00` reproducibility; open-domain idioms and multi-language videos require live **Gemini 4 Carbon** + `text-embedding-004` (`MOCK_AI=false`).
- Osmosis intentionally refuses to scrape private/authenticated social feeds, relying on the Tier-2 `needs_user_assist` dropzone when platforms block anonymous extraction.
- External `5`-participant Level-4 usability sessions (`docs/reviews/usability-study.md`) and external peer code review (`docs/reviews/engineer-review-01.md`) are staged with verified privacy controls and zero fabricated participant quotes.
