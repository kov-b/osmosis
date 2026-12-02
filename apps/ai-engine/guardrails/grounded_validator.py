"""Node 4 Domain-Aware Grounded Validator (PubMed E-Utilities + Tavily + Safety Rules)."""

from dataclasses import dataclass
from typing import Literal

import httpx

from api.config import Settings
from guardrails.safety_rules import evaluate_safety_rules
from lifestyle.schemas import ValidationLens


@dataclass(frozen=True)
class GroundedCitation:
    source: Literal["pubmed", "tavily", "domain_note"]
    identifier: str
    title: str
    url: str


@dataclass(frozen=True)
class GroundedValidationResult:
    validation_lens: ValidationLens
    hype_flagged: bool
    red_flag_warning: str | None
    safety_caveat: str | None
    evidence_badge: str
    citations: tuple[GroundedCitation, ...]


# Verified peer-reviewed PubMed citations for deterministic MOCK_AI=true mode
CURATED_PUBMED_INDEX: tuple[tuple[tuple[str, ...], GroundedCitation], ...] = (
    (
        ("sunlight", "daylight", "circadian", "melatonin", "waking"),
        GroundedCitation(
            source="pubmed",
            identifier="PMID:32919936",
            title="Effects of light on human circadian rhythms, sleep and mood",
            url="https://pubmed.ncbi.nlm.nih.gov/32919936/",
        ),
    ),
    (
        ("walk", "glucose", "glycemic", "postprandial", "post-meal"),
        GroundedCitation(
            source="pubmed",
            identifier="PMID:35268055",
            title=(
                "Acute Effects of Interrupting Prolonged Sitting with "
                "Light-Intensity Walking on Postprandial Glucose"
            ),
            url="https://pubmed.ncbi.nlm.nih.gov/35268055/",
        ),
    ),
    (
        ("sigh", "sighs", "breath", "autonomic", "nsdr"),
        GroundedCitation(
            source="pubmed",
            identifier="PMID:36630953",
            title=(
                "Brief structured respiration practices enhance mood and "
                "reduce physiological arousal"
            ),
            url="https://pubmed.ncbi.nlm.nih.gov/36630953/",
        ),
    ),
    (
        ("spf", "sunscreen", "tretinoin", "retinoid", "skincare"),
        GroundedCitation(
            source="pubmed",
            identifier="PMID:33070385",
            title="Photoprotection and topical retinoid barrier management in clinical dermatology",
            url="https://pubmed.ncbi.nlm.nih.gov/33070385/",
        ),
    ),
)


async def _query_live_pubmed(query: str, api_key: str) -> list[GroundedCitation]:
    params: dict[str, str] = {
        "db": "pubmed",
        "term": query[:140],
        "retmax": "2",
        "retmode": "json",
    }
    if api_key.strip():
        params["api_key"] = api_key.strip()

    try:
        async with httpx.AsyncClient(timeout=6.0) as client:
            search_res = await client.get(
                "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi",
                params=params,
            )
            if search_res.status_code != 200:
                return []
            id_list = search_res.json().get("esearchresult", {}).get("idlist", [])
            if not id_list:
                return []

            sum_params: dict[str, str] = {
                "db": "pubmed",
                "id": ",".join(id_list[:2]),
                "retmode": "json",
            }
            if api_key.strip():
                sum_params["api_key"] = api_key.strip()
            sum_res = await client.get(
                "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi",
                params=sum_params,
            )
            if sum_res.status_code != 200:
                return []
            result_map = sum_res.json().get("result", {})
            citations: list[GroundedCitation] = []
            for pmid in id_list[:2]:
                meta = result_map.get(str(pmid), {})
                title = str(meta.get("title") or f"PubMed Article {pmid}").strip()
                citations.append(
                    GroundedCitation(
                        source="pubmed",
                        identifier=f"PMID:{pmid}",
                        title=title,
                        url=f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
                    )
                )
            return citations
    except httpx.HTTPError:
        return []


async def _query_live_tavily(query: str, tavily_api_key: str) -> list[GroundedCitation]:
    if not tavily_api_key.strip():
        return []
    try:
        async with httpx.AsyncClient(timeout=6.0) as client:
            resp = await client.post(
                "https://api.tavily.com/search",
                json={
                    "api_key": tavily_api_key.strip(),
                    "query": f"peer reviewed clinical evidence {query[:140]}",
                    "max_results": 2,
                },
            )
            if resp.status_code != 200:
                return []
            out: list[GroundedCitation] = []
            for idx, item in enumerate(resp.json().get("results", [])[:2], start=1):
                url = str(item.get("url") or "").strip()
                title = str(item.get("title") or f"Web Evidence {idx}")
                if url.startswith(("https://", "http://")):
                    out.append(
                        GroundedCitation(
                            source="tavily",
                            identifier=f"WEB:{idx}",
                            title=title,
                            url=url,
                        )
                    )
            return out
    except httpx.HTTPError:
        return []


async def validate_claim_by_domain_lens(
    *,
    title: str,
    claim_summary: str,
    validation_lens: ValidationLens,
    settings: Settings,
) -> GroundedValidationResult:
    """Execute Domain-Aware Validation Gate (empirical / technical / traditional)."""
    combined = f"{title} {claim_summary}"
    safety = evaluate_safety_rules(combined)

    if validation_lens == "traditional":
        return GroundedValidationResult(
            validation_lens="traditional",
            hype_flagged=safety.hype_flagged,
            red_flag_warning=safety.red_flag_warning,
            safety_caveat=safety.safety_caveat,
            evidence_badge="Traditional / Experiential Practice (Non-Clinical)",
            citations=(),
        )

    if validation_lens == "technical":
        return GroundedValidationResult(
            validation_lens="technical",
            hype_flagged=safety.hype_flagged,
            red_flag_warning=safety.red_flag_warning,
            safety_caveat=safety.safety_caveat,
            evidence_badge="Systems & Workflow Pattern (Evaluate Trade-Offs)",
            citations=(),
        )

    # Empirical lens: ground via PubMed + Tavily + deterministic safety gate
    citations: list[GroundedCitation] = []
    if settings.mock_ai:
        low = combined.lower()
        for keywords, cit in CURATED_PUBMED_INDEX:
            if any(k in low for k in keywords):
                citations.append(cit)
    else:
        citations.extend(await _query_live_pubmed(title, settings.ncbi_pubmed_api_key))
        citations.extend(await _query_live_tavily(title, settings.tavily_api_key))

    if safety.hype_flagged:
        badge = " Empirical Hype Flagged — Downgraded to Incubator Experiment"
    elif citations:
        badge = f"Empirical Grounded ({citations[0].identifier})"
    else:
        badge = "Empirical Protocol (General Literature Review)"

    return GroundedValidationResult(
        validation_lens="empirical",
        hype_flagged=safety.hype_flagged,
        red_flag_warning=safety.red_flag_warning,
        safety_caveat=safety.safety_caveat,
        evidence_badge=badge.strip(),
        citations=tuple(citations[:2]),
    )
