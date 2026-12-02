"""Hybrid Dense (pgvector cosine) + Sparse (BM25/tsvector) Reciprocal Rank Fusion."""

import math
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from retrieval.embeddings import cosine_similarity, tokenize_for_search

RetrievalMode = Literal[
    "pure_dense",
    "pure_sparse",
    "hybrid_rrf",
    "hybrid_rrf_rerank",
]

RRF_K = 60
WEIGHT_DENSE = 0.65
WEIGHT_SPARSE = 0.35


@dataclass(frozen=True)
class RetrievalDocument:
    doc_id: str
    title: str
    claim_summary: str
    domain_slug: str
    slot_key: str
    embedding: list[float]

    @property
    def full_text(self) -> str:
        return f"{self.title} {self.claim_summary}"


@dataclass(frozen=True)
class ScoredRetrievalHit:
    doc: RetrievalDocument
    dense_cosine: float
    sparse_bm25: float
    rrf_score: float
    rerank_score: float


def compute_bm25_scores(
    query: str,
    docs: Sequence[RetrievalDocument],
    *,
    k1: float = 1.5,
    b: float = 0.75,
) -> dict[str, float]:
    """Compute Okapi BM25 lexical scores across candidate documents."""
    if not docs:
        return {}
    q_tokens = tokenize_for_search(query)
    if not q_tokens:
        return {d.doc_id: 0.0 for d in docs}

    doc_tokens: dict[str, list[str]] = {d.doc_id: tokenize_for_search(d.full_text) for d in docs}
    n_docs = len(docs)
    avgdl = max(1.0, sum(len(toks) for toks in doc_tokens.values()) / n_docs)

    df: Counter[str] = Counter()
    for toks in doc_tokens.values():
        for unique_tok in set(toks):
            df[unique_tok] += 1

    scores: dict[str, float] = {}
    for d in docs:
        toks = doc_tokens[d.doc_id]
        tf_counts = Counter(toks)
        dl = len(toks)
        doc_score = 0.0
        for qt in q_tokens:
            tf = tf_counts.get(qt, 0)
            if tf == 0:
                continue
            n_q = df.get(qt, 0)
            idf = math.log(1.0 + (n_docs - n_q + 0.5) / (n_q + 0.5))
            denom = tf + k1 * (1.0 - b + b * (dl / avgdl))
            doc_score += idf * ((tf * (k1 + 1.0)) / denom)
        scores[d.doc_id] = round(doc_score, 6)
    return scores


def reciprocal_rank_fusion(
    dense_ranked_ids: Sequence[str],
    sparse_ranked_ids: Sequence[str],
    *,
    k: int = RRF_K,
    w_dense: float = WEIGHT_DENSE,
    w_sparse: float = WEIGHT_SPARSE,
) -> dict[str, float]:
    """Fuse dense and sparse rankings via weighted Reciprocal Rank Fusion."""
    dense_rank = {doc_id: idx + 1 for idx, doc_id in enumerate(dense_ranked_ids)}
    sparse_rank = {doc_id: idx + 1 for idx, doc_id in enumerate(sparse_ranked_ids)}
    all_ids = set(dense_rank) | set(sparse_rank)

    fused: dict[str, float] = {}
    fallback_rank = len(all_ids) + 50
    for doc_id in all_ids:
        r_d = dense_rank.get(doc_id, fallback_rank)
        r_s = sparse_rank.get(doc_id, fallback_rank)
        score = (w_dense / (k + r_d)) + (w_sparse / (k + r_s))
        fused[doc_id] = round(score, 8)
    return fused


def retrieve_candidates(
    query_text: str,
    query_embedding: Sequence[float],
    docs: Sequence[RetrievalDocument],
    *,
    mode: RetrievalMode = "hybrid_rrf",
    top_k: int = 10,
) -> list[ScoredRetrievalHit]:
    """Execute configurable retrieval (`pure_dense`, `pure_sparse`, or `hybrid_rrf`)."""
    if not docs:
        return []

    dense_map = {d.doc_id: round(cosine_similarity(query_embedding, d.embedding), 6) for d in docs}
    sparse_map = compute_bm25_scores(query_text, docs)

    dense_sorted = sorted(docs, key=lambda d: dense_map[d.doc_id], reverse=True)
    sparse_nonzero = sorted(
        (d for d in docs if sparse_map[d.doc_id] > 0.0),
        key=lambda d: sparse_map[d.doc_id],
        reverse=True,
    )

    rrf_map = reciprocal_rank_fusion(
        [d.doc_id for d in dense_sorted],
        [d.doc_id for d in sparse_nonzero],
    )

    hits: list[ScoredRetrievalHit] = [
        ScoredRetrievalHit(
            doc=d,
            dense_cosine=0.0 if mode == "pure_sparse" else dense_map[d.doc_id],
            sparse_bm25=sparse_map[d.doc_id],
            rrf_score=rrf_map[d.doc_id],
            rerank_score=0.0,
        )
        for d in docs
    ]

    if mode == "pure_dense":
        hits.sort(key=lambda h: h.dense_cosine, reverse=True)
    elif mode == "pure_sparse":
        hits.sort(key=lambda h: h.sparse_bm25, reverse=True)
    else:
        hits.sort(key=lambda h: (h.rrf_score, h.dense_cosine), reverse=True)

    return hits[:top_k]
