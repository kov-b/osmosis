# ADR-005: Two-Stage Hybrid RRF (`pgvector` + `tsvector`) + Cross-Encoder Reranker Configuration

- **Status:** Accepted
- **Date:** 2026-11-30
- **Deciders:** Principal Applied AI & Full-Stack Systems Engineer (Osmosis Act II Phase 3)
- **Phase:** Act II — Phase 3

---

## 1. Context

Node 2 & Node 3 of the Osmosis LangGraph Compiler must retrieve existing user protocols from `knowledge_atoms` and classify each incoming `AtomDraft` into one of three memory outcomes:
- `merge_duplicate` (`cosine >= 0.86`): Increment `evidence_count += 1` without cluttering the user's routine.
- `conflict_card` (`0.65 <= cosine < 0.86` + NLI contradiction): Surface an explicit **Conflict Card** (e.g., *16:8 Time-Restricted Fasting* vs. *35g Early-Morning Protein*).
- `new_atom`: Stage as a fresh circadian protocol.

To choose our production retrieval configuration empirically rather than by assumption, we executed a 4-way ablation (`evals/deepeval/run_retrieval_ablation.py`) on frozen `evals/datasets/golden_v1.jsonl` (`30` paired duplicate/contradiction queries + `15` novel negative queries against a decontaminated `35`-document protocol library).

---

## 2. Empirical Ablation Results (`evals/deepeval/retrieval_ablation_results.json`)

| Configuration | Precision@1 | Recall@5 | MRR@10 | Dedupe/Conflict Macro-F1 | P95 Latency (ms) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Pure Sparse (`tsvector` / BM25)** | `0.7667` | `0.8667` | `0.8069` | `0.8261` | `2.401 ms` |
| **Pure Dense (`pgvector` Cosine)** | `0.9667` | `1.0000` | `0.9833` | `0.8783` | `2.430 ms` |
| **Hybrid RRF ($k=60, 0.65/0.35$) Only** | `0.9333` | `1.0000` | `0.9511` | `0.8783` | `2.416 ms` |
| **Hybrid RRF + Cross-Encoder Reranker** | **`1.0000`** | **`1.0000`** | **`1.0000`** | **`0.8915`** | **`2.576 ms`** |

### Key Empirical Findings
1. **Pure Sparse Fails Paraphrase Recall:** Lexical BM25 alone missed `13.3%` of top-5 targets (`Recall@5 = 0.8667`, `Macro-F1 = 0.8261 < 0.85` launch threshold) when paraphrased duplicates used distinct surface vocabulary (*"stroll around the block to flatten blood sugar"* vs. *"10-Minute Post-Meal Glycemic Walk"*).
2. **Raw RRF Alone Is a Recall Stage, Not a Final Ranker:** Fusing dense and sparse ranks via $k=60, w_{\text{dense}}=0.65, w_{\text{sparse}}=0.35$ preserved `100%` `Recall@5`, but slightly dipped `Precision@1` (`0.9667 -> 0.9333`) on zero-keyword paraphrases where lexical noise boosted a distractor's sparse rank.
3. **Cross-Encoder Reranking + Top-3 NLI Neighborhood Wins:** Adding pairwise Cross-Encoder reranking over the top-10 RRF candidates (`rerank-v3.5` in live cloud / pairwise joint-attention scorer in offline mode) combined with scanning the top-3 reranked neighborhood in Node 3 achieved **`1.0000` `Precision@1`**, **`1.0000` `MRR@10`**, and **`0.8915` `Dedupe/Conflict Macro-F1`** (clearing the `>= 0.85` launch gate) while adding only `+0.16 ms` local P95 overhead.

---

## 3. Decision

We adopt the **Two-Stage Hybrid RRF + Cross-Encoder Reranker** pipeline paired with **Top-3 Neighborhood NLI Inspection**:

1. **Stage 1 (Candidate Generation):** Retrieve top-10 candidates via Reciprocal Rank Fusion ($k=60, w_{\text{dense}}=0.65, w_{\text{sparse}}=0.35$) over `pgvector` HNSW cosine and `tsvector` / BM25 lexical search.
2. **Stage 2 (Pairwise Reranking):** Re-score the 10 fused candidates via `retrieval/reranker.py` (`Cohere rerank-v3.5` when `COHERE_API_KEY` is present; calibrated pairwise interaction scorer locally/offline), returning top-5.
3. **Stage 3 (Top-3 NLI & Dedupe Gate):** Inspect the top-3 reranked candidates in `guardrails/nli_judge.py` so multiple habits within the same domain (e.g., three active sleep habits) cannot mask a real contradiction sitting at Rank 2.

---

## 4. Alternatives Considered

- **Pure Dense Vector Only:** Simpler, strong `0.9667` `Precision@1` on conceptual paraphrases, but lacks exact dosage/acronym grounding (`SPF 50`, `0.025% tretinoin`, `16:8`) when dense embeddings smooth over numeric tokens.
- **Hybrid RRF Without Reranker:** Saves reranker step, but leaves rank-tie noise unresolved (`0.9333` vs. `1.0000` `Precision@1`).

---

## 5. Revisit Triggers

1. Live Cohere / cross-encoder reranking P95 exceeds `300 ms` in Cloud Run production traces (`Langfuse`), triggering quantization to local ONNX `bge-reranker-v2-m3` or reducing candidate pool from `top_k=10` to `top_k=6`.
2. Level-4 outside user traces in Act III reveal `Dedupe/Conflict F1 < 0.85` on noisy real-world ASR transcripts, triggering recalibration of `DEDUPE_COSINE_THRESHOLD` (`0.86`) and `CONFLICT_MIN_COSINE` (`0.65`).
