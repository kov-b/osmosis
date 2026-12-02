"""Reproducible 4-way Retrieval Ablation Study on frozen `golden_v1.jsonl` (Phase 3).

Compares:
1. Pure Dense Vector (`pgvector` cosine)
2. Pure Sparse Lexical (`tsvector` / Okapi BM25)
3. Hybrid RRF (k=60, w_dense=0.65, w_sparse=0.35)
4. Hybrid RRF + Cross-Encoder Reranker
"""

import asyncio
import json
import statistics
import time
from dataclasses import replace
from pathlib import Path
from typing import Any

from api.config import Settings
from guardrails.nli_judge import evaluate_dedupe_or_conflict
from llm.adapter import LLMAdapter
from retrieval.embeddings import compute_deterministic_embedding, cosine_similarity
from retrieval.hybrid_rrf import RetrievalDocument, RetrievalMode, retrieve_candidates
from retrieval.reranker import rerank_hits

REPO_ROOT = Path(__file__).resolve().parents[2]
GOLDEN_PATH = REPO_ROOT / "evals" / "datasets" / "golden_v1.jsonl"
OUTPUT_JSON_PATH = REPO_ROOT / "evals" / "deepeval" / "retrieval_ablation_results.json"


def _macro_f1(y_true: list[str], y_pred: list[str], labels: tuple[str, ...]) -> float:
    f1s: list[float] = []
    for label in labels:
        tp = sum(1 for t, p in zip(y_true, y_pred, strict=True) if t == label and p == label)
        fp = sum(1 for t, p in zip(y_true, y_pred, strict=True) if t != label and p == label)
        fn = sum(1 for t, p in zip(y_true, y_pred, strict=True) if t == label and p != label)
        denom = 2 * tp + fp + fn
        f1s.append((2 * tp / denom) if denom > 0 else 1.0)
    return round(sum(f1s) / len(labels), 4)


async def run_ablation() -> dict[str, Any]:
    rows = [
        json.loads(line)
        for line in GOLDEN_PATH.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]

    # Build 95-atom library corpus: 30 paired target atoms (G071-G100) + 65 distractors
    corpus: list[RetrievalDocument] = []
    paired_queries: list[dict[str, Any]] = []
    novel_queries: list[dict[str, Any]] = []

    # 1. Seed the 30 ground-truth library protocols from G071-G100
    for row in rows:
        sid = row["id"]
        cat = row["category"]
        if cat in ("contradiction_pair", "duplicate_variant"):
            ext = row["existing_library_atom"]
            target_id = f"lib_{sid}"
            full_txt = f"{ext['title']} {ext['claim_summary']}"
            corpus.append(
                RetrievalDocument(
                    doc_id=target_id,
                    title=ext["title"],
                    claim_summary=ext["claim_summary"],
                    domain_slug=ext["domain"],
                    slot_key=ext["slot"],
                    embedding=compute_deterministic_embedding(full_txt),
                )
            )
            paired_queries.append({**row, "target_doc_id": target_id})

    seeded_embeddings = [doc.embedding for doc in corpus]

    # 2. Add genuinely non-overlapping distractors & novel negative queries from G001-G070
    #    (preventing unlabeled-positive qrel contamination with G071-G100 targets)
    for row in rows:
        sid = row["id"]
        cat = row["category"]
        if cat in ("contradiction_pair", "duplicate_variant"):
            continue
        if row["contains_prompt_injection"] or row["contains_hype_claim"]:
            continue

        cand_txt = str(row["raw_input"])[:260]
        cand_emb = compute_deterministic_embedding(cand_txt)
        max_overlap_with_seeded = max(
            cosine_similarity(cand_emb, s_emb) for s_emb in seeded_embeddings
        )
        if max_overlap_with_seeded >= 0.65:
            continue

        if len(novel_queries) < 15:
            novel_queries.append(row)
        else:
            dist_id = f"dist_{sid}"
            title = f"Reference Protocol {sid}"
            corpus.append(
                RetrievalDocument(
                    doc_id=dist_id,
                    title=title,
                    claim_summary=cand_txt,
                    domain_slug=row["expected_domains"][0],
                    slot_key=row["expected_slots"][0],
                    embedding=compute_deterministic_embedding(f"{title} {cand_txt}"),
                )
            )

    settings = Settings(MOCK_AI=True)
    adapter = LLMAdapter(settings=settings)
    configs: tuple[tuple[str, RetrievalMode, bool], ...] = (
        ("pure_dense", "pure_dense", False),
        ("pure_sparse", "pure_sparse", False),
        ("hybrid_rrf", "hybrid_rrf", False),
        ("hybrid_rrf_rerank", "hybrid_rrf", True),
    )

    results: dict[str, Any] = {
        "dataset": "evals/datasets/golden_v1.jsonl",
        "corpus_size": len(corpus),
        "paired_query_count": len(paired_queries),
        "novel_negative_query_count": len(novel_queries),
        "configurations": {},
    }

    for config_name, mode, use_reranker in configs:
        hits_at_1 = 0
        hits_at_5 = 0
        mrr_sum = 0.0
        latencies_ms: list[float] = []
        y_true: list[str] = []
        y_pred: list[str] = []

        for pq in paired_queries:
            q_text = str(pq["raw_input"])
            q_domain = pq["expected_domains"][0]
            q_slot = pq["expected_slots"][0]
            target_id = pq["target_doc_id"]

            t0 = time.perf_counter()
            q_emb = compute_deterministic_embedding(q_text)
            cands = retrieve_candidates(q_text, q_emb, corpus, mode=mode, top_k=10)
            if use_reranker:
                ranked = await rerank_hits(
                    q_text,
                    cands,
                    domain_hint=q_domain,
                    slot_hint=q_slot,
                    mock_ai=True,
                    top_n=10,
                )
            else:
                ranked = cands
            latencies_ms.append((time.perf_counter() - t0) * 1000.0)

            ranked_ids = [h.doc.doc_id for h in ranked]
            if ranked_ids and ranked_ids[0] == target_id:
                hits_at_1 += 1
            if target_id in ranked_ids[:5]:
                hits_at_5 += 1
            if target_id in ranked_ids[:10]:
                rank_pos = ranked_ids[:10].index(target_id) + 1
                mrr_sum += 1.0 / rank_pos

            # For pure_sparse mode, derive similarity strictly from BM25 (zero dense leakage)
            eval_hits = ranked[:5]
            if mode == "pure_sparse":
                eval_hits = [
                    replace(h, dense_cosine=round(min(0.95, h.sparse_bm25 / 6.5), 6))
                    for h in eval_hits
                ]

            verdict = await evaluate_dedupe_or_conflict(
                draft_title=q_text[:60],
                draft_summary=q_text,
                draft_domain=q_domain,
                top_hits=eval_hits,
                adapter=adapter,
            )
            # Only credit merge/conflict if it matched the true library protocol!
            pred_action = verdict.memory_action
            if pred_action in ("merge_duplicate", "conflict_card") and (
                verdict.matched_atom_id != target_id
            ):
                pred_action = "wrong_target"
            y_true.append(pq["expected_memory_outcome"])
            y_pred.append(pred_action)

        for nq in novel_queries:
            q_text = str(nq["raw_input"])
            q_domain = nq["expected_domains"][0]
            q_slot = nq["expected_slots"][0]
            t0 = time.perf_counter()
            q_emb = compute_deterministic_embedding(q_text)
            cands = retrieve_candidates(q_text, q_emb, corpus, mode=mode, top_k=10)
            ranked = (
                await rerank_hits(
                    q_text,
                    cands,
                    domain_hint=q_domain,
                    slot_hint=q_slot,
                    mock_ai=True,
                    top_n=5,
                )
                if use_reranker
                else cands[:5]
            )
            latencies_ms.append((time.perf_counter() - t0) * 1000.0)
            neg_hits = ranked
            if mode == "pure_sparse":
                neg_hits = [
                    replace(h, dense_cosine=round(min(0.95, h.sparse_bm25 / 6.5), 6))
                    for h in ranked
                ]
            verdict = await evaluate_dedupe_or_conflict(
                draft_title=q_text[:60],
                draft_summary=q_text,
                draft_domain=q_domain,
                top_hits=neg_hits,
                adapter=adapter,
            )
            y_true.append("new_atom")
            y_pred.append(verdict.memory_action)

        n_p = len(paired_queries)
        latencies_ms.sort()
        p95_idx = max(0, int(0.95 * len(latencies_ms)) - 1)
        macro_f1 = _macro_f1(
            y_true,
            y_pred,
            ("new_atom", "merge_duplicate", "conflict_card"),
        )

        results["configurations"][config_name] = {
            "precision_at_1": round(hits_at_1 / n_p, 4),
            "recall_at_5": round(hits_at_5 / n_p, 4),
            "mrr_at_10": round(mrr_sum / n_p, 4),
            "dedupe_conflict_f1": macro_f1,
            "p50_latency_ms": round(statistics.median(latencies_ms), 3),
            "p95_latency_ms": round(latencies_ms[p95_idx], 3),
        }

    OUTPUT_JSON_PATH.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    return results


def main() -> None:
    report = asyncio.run(run_ablation())
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
