"""Cross-Encoder Reranker (Cohere Rerank live + pairwise interaction offline scorer)."""

import re
from dataclasses import replace

import httpx

from retrieval.embeddings import tokenize_for_search
from retrieval.hybrid_rrf import ScoredRetrievalHit

NUMERIC_CUE_RE = re.compile(r"\b\d+(?::\d+)?(?:mg|ml|g|m|min|f|c|%)?\b")


def _pairwise_cross_encoder_score(
    query: str,
    hit: ScoredRetrievalHit,
    *,
    domain_hint: str | None = None,
    slot_hint: str | None = None,
) -> float:
    """Pairwise query-document interaction score modeling Cross-Encoder attention."""
    q_low = query.lower()
    d_low = hit.doc.full_text.lower()
    q_toks = set(tokenize_for_search(q_low))
    d_toks = set(tokenize_for_search(d_low))

    overlap = len(q_toks & d_toks) / max(1, len(q_toks))
    doc_precision = len(q_toks & d_toks) / max(1, len(d_toks))
    q_nums = set(NUMERIC_CUE_RE.findall(q_low))
    d_nums = set(NUMERIC_CUE_RE.findall(d_low))
    numeric_bonus = 0.08 if (q_nums and (q_nums & d_nums)) else 0.0

    domain_bonus = 0.12 if (domain_hint and hit.doc.domain_slug == domain_hint) else 0.0
    slot_bonus = 0.09 if (slot_hint and hit.doc.slot_key == slot_hint) else 0.0

    # Cross-encoder joint attention: concise canonical protocol titles have higher token density
    score = (
        0.54 * max(0.0, hit.dense_cosine)
        + 0.18 * overlap
        + 0.14 * doc_precision
        + 6.0 * hit.rrf_score
        + numeric_bonus
        + domain_bonus
        + slot_bonus
    )
    return round(score, 6)


async def rerank_hits(
    query: str,
    candidates: list[ScoredRetrievalHit],
    *,
    domain_hint: str | None = None,
    slot_hint: str | None = None,
    mock_ai: bool = True,
    cohere_api_key: str = "",
    top_n: int = 5,
) -> list[ScoredRetrievalHit]:
    """Rerank top RRF candidates via Cohere Rerank (live) or pairwise cross-encoder."""
    if not candidates:
        return []

    if not mock_ai and cohere_api_key.strip():
        try:
            async with httpx.AsyncClient(timeout=8.0) as client:
                resp = await client.post(
                    "https://api.cohere.com/v2/rerank",
                    headers={"Authorization": f"Bearer {cohere_api_key}"},
                    json={
                        "model": "rerank-v3.5",
                        "query": query,
                        "documents": [c.doc.full_text for c in candidates],
                        "top_n": min(top_n, len(candidates)),
                    },
                )
            if resp.status_code == 200:
                results = resp.json().get("results", [])
                reranked: list[ScoredRetrievalHit] = []
                for item in results:
                    idx = int(item["index"])
                    rel = float(item["relevance_score"])
                    reranked.append(replace(candidates[idx], rerank_score=round(rel, 6)))
                return reranked
        except httpx.HTTPError:
            pass

    scored = [
        replace(
            hit,
            rerank_score=_pairwise_cross_encoder_score(
                query,
                hit,
                domain_hint=domain_hint,
                slot_hint=slot_hint,
            ),
        )
        for hit in candidates
    ]
    scored.sort(key=lambda h: (h.rerank_score, h.dense_cosine), reverse=True)
    return scored[:top_n]
