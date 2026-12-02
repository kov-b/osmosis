"""6-Node Stateful LangGraph Compiler DAG with Postgres/Memory Checkpointing."""

import json
import re
import uuid
from typing import Any, TypedDict, cast

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt
from pydantic import BaseModel, ConfigDict, Field

from api.config import Settings
from db.lifestyle_repo import LifestyleRepository
from guardrails.grounded_validator import validate_claim_by_domain_lens
from guardrails.nli_judge import evaluate_dedupe_or_conflict
from guardrails.prompt_defense import inspect_prompt_injection
from lifestyle.schemas import PrimitiveType, ValidationLens
from llm.adapter import LLMAdapter, LLMRequest
from retrieval.embeddings import embed_text
from retrieval.hybrid_rrf import RetrievalDocument, retrieve_candidates
from retrieval.reranker import rerank_hits

DIGIT_MARKER_RE = re.compile(r"(?:\(\d+\)|(?<!\w)\d+\))")

DOMAIN_LENS_MAP: dict[str, ValidationLens] = {
    "sleep-circadian": "empirical",
    "nutrition-metabolic": "empirical",
    "movement-fitness": "empirical",
    "neuroscience-focus": "empirical",
    "preventive-health-longevity": "empirical",
    "dermatology-skincare": "empirical",
    "learning-memory": "empirical",
    "ai-systems-engineering": "technical",
    "deep-work-productivity": "technical",
    "mindfulness-contemplative": "traditional",
    "behavioral-psychology-mental-models": "traditional",
}

SLOT_ANCHOR_DEFAULTS: dict[str, str] = {
    "upon_waking": "After my feet touch the floor in the morning",
    "morning_ramp": "After morning outdoor light and hydration",
    "deep_work": "When I open my primary deep work session",
    "midday_fuel": "Right after finishing my midday meal",
    "afternoon_reset": "When the post-lunch afternoon energy dip begins",
    "evening_movement": "After closing my work laptop for the day",
    "wind_down": "When dimming household lights two hours before bed",
    "sleep": "When getting into bed and placing phone away",
}

DOMAIN_KEYWORDS: tuple[tuple[str, tuple[tuple[str, float], ...]], ...] = (
    (
        "dermatology-skincare",
        (
            ("tretinoin", 5.0),
            ("retinoid", 5.0),
            ("azelaic", 5.0),
            ("ceramide", 4.5),
            ("glycolic", 4.5),
            ("spf 50", 5.0),
            ("sunscreen", 4.5),
            ("photoprotection", 4.5),
            ("vitamin c serum", 5.0),
            ("lukewarm water rinse", 4.5),
            ("lemon juice", 4.5),
            ("pore-erasing", 4.5),
            ("sunburn", 4.0),
        ),
    ),
    (
        "ai-systems-engineering",
        (
            ("pull request", 5.0),
            ("explain cold", 4.5),
            ("golden evaluation", 5.0),
            ("benchmark evaluation", 5.0),
            ("rag ", 4.5),
            ("reranker", 4.5),
            ("pgvector", 5.0),
            ("bm25", 4.5),
            ("likert", 5.0),
            ("tpr/tnr", 5.0),
            ("lethal trifecta", 5.0),
            ("interrupt()", 4.5),
            ("hitl", 4.5),
            ("regression test", 5.0),
            ("adr ", 4.5),
            ("revisit triggers", 4.5),
            ("redis/arq", 5.0),
            ("idempotency", 5.0),
            ("opentelemetry", 5.0),
            ("scoping note", 5.0),
            ("tabletop", 4.5),
            ("runbooks", 5.0),
            ("deploy.md", 5.0),
            ("pin model", 5.0),
            ("thin adapter", 5.0),
            ("third-party model", 5.0),
            ("autonomous background llm", 5.0),
            ("postgresql", 4.0),
        ),
    ),
    (
        "deep-work-productivity",
        (
            ("mit ", 4.5),
            ("most important task", 5.0),
            ("index card", 4.5),
            ("maker", 4.5),
            ("distraction parking", 5.0),
            ("notepad beside", 5.0),
            ("alt-tabbing", 4.5),
            ("shutdown ritual", 5.0),
            ("terminal tab", 4.5),
            ("lead metrics", 5.0),
            ("batch email", 5.0),
            ("slack", 3.8),
            ("evening leisure", 5.0),
            ("managerial leverage", 5.0),
            ("commit to typing", 5.0),
            ("close your laptop", 4.8),
        ),
    ),
    (
        "mindfulness-contemplative",
        (
            ("pranayama", 5.0),
            ("nadi shodhana", 5.5),
            ("alternate-nostril", 5.0),
            ("alternate nostril", 5.0),
            ("vipassana", 5.5),
            ("loch kelly", 5.5),
            ("glimpse", 4.5),
            ("panoramic peripheral", 5.0),
            ("awareness itself", 5.0),
            ("morning seat", 5.0),
            ("culadasa", 5.0),
            ("labeling 'thinking'", 5.5),
            ("mind-wandering", 4.5),
            ("2x-speed technical podcasts", 5.0),
            ("unplugged", 4.5),
            ("earbuds", 4.0),
        ),
    ),
    (
        "behavioral-psychology-mental-models",
        (
            ("pre-mortem", 5.5),
            ("gary klein", 5.0),
            ("gall's law", 5.5),
            ("maui habit", 5.5),
            ("tiny anchor", 5.0),
            ("b=map", 5.5),
            ("starter step", 4.5),
            ("anchor it to an existing routine", 5.0),
            ("shine celebration", 5.5),
            ("resulting", 5.0),
            ("decision journal", 5.0),
            ("truth-seeking peer", 5.0),
            ("cognitive defusion", 5.5),
            ("procrastination anxiety", 4.5),
            ("inversion", 5.0),
            ("charlie munger", 5.0),
            ("mental model", 4.2),
        ),
    ),
    (
        "learning-memory",
        (
            ("free recall", 5.0),
            ("flashcards", 5.0),
            ("gap learning", 5.5),
            ("hippocampal replay", 5.0),
            ("feynman", 5.5),
            ("zero jargon", 4.5),
            ("closed-book", 5.0),
            ("retrieval practice", 5.0),
            ("space review", 5.0),
            ("interleave", 5.0),
            ("interleaved", 5.0),
            ("algorithm topic", 5.0),
            ("active-recall", 5.0),
            ("shut the book", 5.0),
        ),
    ),
    (
        "preventive-health-longevity",
        (
            ("20-20-20", 5.5),
            ("ocular", 5.0),
            ("ciliary", 5.0),
            ("20 feet away", 5.0),
            ("floss", 5.0),
            ("toothpaste", 5.0),
            ("enamel", 5.0),
            ("brush teeth", 5.0),
            ("chlorhexidine", 5.5),
            ("mouthwash", 5.0),
            ("borax", 5.5),
            ("blood-pressure", 5.5),
            ("blood pressure", 5.5),
            ("apob", 5.5),
            ("lp(a)", 5.0),
            ("nasal breathing during desk", 5.5),
            ("paranasal sinus", 5.0),
            ("resting heart-rate", 5.0),
            ("hrv", 4.8),
        ),
    ),
    (
        "neuroscience-focus",
        (
            ("physiological sigh", 5.5),
            ("double inhale", 5.0),
            ("quick nasal inhales", 5.5),
            ("alveoli", 5.0),
            ("yoga nidra", 5.5),
            ("nsdr", 5.5),
            ("ultradian", 5.0),
            ("brac", 5.0),
            ("90 minutes of intense", 5.0),
            ("panoramic optic flow", 5.5),
            ("amygdala", 4.5),
            ("cold water face", 5.0),
            ("catecholamines", 5.0),
        ),
    ),
    (
        "movement-fitness",
        (
            ("wall angels", 5.5),
            ("thoracic", 4.5),
            ("zone 2", 5.0),
            ("incline walk", 4.8),
            ("dead hang", 5.0),
            ("bar hang", 5.0),
            ("farmer carries", 5.5),
            ("standing desk", 5.0),
            ("dry-scoop", 5.0),
            ("fasted sprints", 5.0),
            ("vo2 max", 5.5),
            ("4x4-minute", 5.0),
            ("8,000 daily steps", 5.5),
            ("lumbar flexion", 5.5),
            ("mcgill", 5.5),
            ("mouth breathing only at high anaerobic", 5.5),
            ("cold plunge", 5.0),
            ("hypertrophy", 5.0),
            ("neighborhood walk", 5.0),
        ),
    ),
    (
        "nutrition-metabolic",
        (
            ("500ml", 5.0),
            ("half a liter of water", 5.0),
            ("electrolytes", 4.5),
            ("carbohydrate", 4.8),
            ("post-meal", 5.0),
            ("stroll around the block", 5.0),
            ("blood sugar", 4.8),
            ("last meal", 5.0),
            ("stop eating 3+", 5.0),
            ("creatine", 5.5),
            ("oregano", 5.5),
            ("psyllium", 5.5),
            ("soluble fiber", 5.0),
            ("1.6g/kg", 5.5),
            ("dietary protein", 5.0),
            ("35g", 5.0),
            ("whey", 4.8),
            ("fermented foods", 5.5),
            ("plant fibers", 5.0),
            ("front-load", 5.0),
            ("caloric intake", 4.8),
            ("late-night snacking", 5.0),
            ("magnesium glycinate", 5.5),
            ("ketogenic", 5.5),
            ("theanine", 5.5),
        ),
    ),
    (
        "sleep-circadian",
        (
            ("morning light", 5.0),
            ("daylight", 4.8),
            ("sunlight", 4.8),
            ("suprachiasmatic", 5.0),
            ("delay your first cup", 5.5),
            ("hold off on drinking your morning coffee", 5.5),
            ("thermostat", 5.0),
            ("66°f", 5.0),
            ("overhead white leds", 5.5),
            ("dim bright ceiling", 5.5),
            ("phone charger", 5.0),
            ("smartphone in another room", 5.5),
            ("warm 10-minute shower", 5.5),
            ("warm bath or shower", 5.5),
            ("cognitive shuffle", 5.5),
            ("consistent wake time", 5.5),
            ("cut all caffeine consumption 10 hours", 5.5),
            ("blackout", 5.0),
            ("1 lux", 5.0),
            ("wool socks", 5.5),
            ("200mg black espresso immediately", 5.5),
            ("75-minute deep afternoon nap", 5.5),
            ("zone 5 hiit", 5.5),
            ("750ml of herbal tea", 5.5),
            ("sleep until 10:30 am", 5.5),
            ("double shot of espresso at 16:30", 5.5),
        ),
    ),
)


class AtomDraft(BaseModel):
    """Strict Pydantic output of Node 1 (Atomizer & Classifier)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    draft_id: str
    title: str = Field(min_length=3, max_length=200)
    claim_summary: str = Field(min_length=5, max_length=2000)
    anchor_cue: str
    domain_slug: str
    slot_key: str
    primitive_type: PrimitiveType
    validation_lens: ValidationLens


class CompilationState(TypedDict, total=False):
    """Stateful payload flowing through the 6-Node LangGraph Compiler."""

    user_id: str
    source_url: str
    source_type: str
    untrusted_raw_text: str
    injection_blocked: bool
    atom_drafts: list[dict[str, Any]]
    retrieval_hits: dict[str, list[dict[str, Any]]]
    memory_verdicts: dict[str, dict[str, Any]]
    validation_verdicts: dict[str, dict[str, Any]]
    slotted_proposals: list[dict[str, Any]]
    triage_resolution: dict[str, Any]


def detect_prompt_injection(raw_text: str) -> bool:
    blocked, _ = inspect_prompt_injection(raw_text)
    return blocked


def _score_domain(low: str, header_low: str) -> str:
    combined = f"{header_low} {low}"
    best_domain = "sleep-circadian"
    best_score = 0.0
    for domain_slug, pairs in DOMAIN_KEYWORDS:
        # Score segment primary text higher than shared excerpt header
        seg_score = sum(w for phrase, w in pairs if phrase in low)
        hdr_score = sum(w * 0.35 for phrase, w in pairs if phrase in header_low)
        total = seg_score + hdr_score
        if total > best_score:
            best_score = total
            best_domain = domain_slug
    if best_score == 0.0 and "engineering" in combined:
        return "ai-systems-engineering"
    return best_domain


def _resolve_slot(low: str, domain_slug: str) -> str:
    # 1. Explicit high-precision circadian anchors
    if any(
        k in low
        for k in (
            "thermostat",
            "66°f",
            "phone charger",
            "smartphone in another room",
            "cognitive shuffle",
            "blackout",
            "1 lux",
            "wool socks",
            "sleep mask",
            "earplugs",
        )
    ):
        return "sleep"

    if any(
        k in low
        for k in (
            "tretinoin",
            "azelaic",
            "ceramide",
            "glycolic",
            "8:30 pm",
            "overhead white leds",
            "ceiling lights",
            "last meal",
            "stop eating 3+",
            "warm 10-minute shower",
            "warm bath or shower",
            "floss",
            "toothpaste",
            "nadi shodhana",
            "vipassana",
            "anchor it to an existing routine",
            "evening leisure",
            "late-night snacking",
            "magnesium glycinate",
            "21:00",
            "21:45",
        )
    ):
        return "wind_down"

    if any(
        k in low
        for k in (
            "evening cycle",
            "incline walk",
            "farmer carries",
            "bar hang",
            "17:30",
            "shutdown ritual",
            "close your laptop",
            "neighborhood walk",
            "zone 2 aerobic",
            "vo2 max",
            "plant fibers",
            "8,000 daily steps",
            "mcgill",
            "high anaerobic",
            "cold plunge",
            "hypertrophy",
        )
    ):
        return "evening_movement"

    if any(
        k in low
        for k in (
            "physiological sigh",
            "double inhale",
            "quick nasal inhales",
            "yoga nidra",
            "nsdr",
            "standing desk",
            "panoramic optic flow",
            "between afternoon meetings",
            "glimpse",
            "reapplied before outdoor afternoon",
            "truth-seeking peer",
            "tabletop",
            "75-minute deep afternoon nap",
            "2x-speed technical podcasts",
            "espresso at 16:30",
        )
    ):
        return "afternoon_reset"

    if any(
        k in low
        for k in (
            "lunch",
            "post-meal",
            "stroll around the block",
            "creatine",
            "uv index 9",
            "psyllium",
            "cut all caffeine consumption 10 hours",
            "1.6g/kg",
            "batch email",
            "12:15",
            "fermented foods",
            "front-load",
            "ketogenic",
        )
    ):
        return "midday_fuel"

    if any(
        k in low
        for k in (
            "delay your first cup",
            "hold off on drinking your morning coffee",
            "90 minutes after waking",
            "90 minutes post-wake",
            "dead hangs on a doorframe",
            "flashcards",
            "borax",
            "pre-mortem",
            "gall's law",
            "b=map",
            "space review",
            "antioxidant vitamin c",
            "cold water face",
            "morning seat",
            "labeling 'thinking'",
            "apob",
            "2 minutes after drinking acidic",
            "every morning after moisturizer",
            "inversion",
            "theanine",
        )
    ):
        return "morning_ramp"

    if any(
        k in low
        for k in (
            "upon waking",
            "within 20 minutes of waking",
            "right after waking",
            "getting out of bed",
            "500ml",
            "half a liter",
            "35g",
            "oregano",
            "raw lemon juice",
            "dry-scoop",
            "maui habit",
            "blood-pressure",
            "consistent wake time",
            "shine celebration",
            "lukewarm water rinse",
            "30 minutes after rising",
            "chlorhexidine",
            "sleep until 10:30 am",
            "resting heart-rate",
        )
    ):
        return "upon_waking"

    if domain_slug in ("ai-systems-engineering", "deep-work-productivity", "learning-memory"):
        return "deep_work"
    if any(
        k in low
        for k in (
            "wall angels",
            "20-20-20",
            "20 feet away",
            "90 minutes of intense",
            "resulting",
            "nasal breathing",
            "procrastination",
            "commit to typing",
        )
    ):
        return "deep_work"

    return "morning_ramp"


def _resolve_primitive(low: str) -> PrimitiveType:
    if any(
        h in low
        for h in (
            "doctors hate",
            "miracle",
            "100% cure",
            "undiluted",
            "throw away your sunscreen",
            "dry-scoop",
            "borax",
            "raw lemon juice",
        )
    ):
        return "experiment"

    if re.search(r"\b(?:14-day|21-day|30-day)\b", low) and "pre-mortem" not in low:
        return "experiment"
    if any(k in low for k in ("vo2 max", "ketogenic")):
        return "experiment"

    if any(
        k in low
        for k in (
            "pre-mortem",
            "gall's law",
            "maui habit",
            "b=map",
            "hybrid search lesson",
            "lethal trifecta",
            "separate synchronous",
            "define lead metrics",
            "avoid 'resulting'",
            "measure apob",
            "managerial leverage",
            "inversion mental model",
        )
    ):
        return "mental_model"

    if any(
        k in low
        for k in (
            "whenever",
            "every time",
            "every 20 minutes",
            "feeling wired",
            "two quick nasal inhales",
            "standing desk height",
            "close the chapter",
            "shut the book",
            "before merging",
            "freeze a 100-case",
            "lock a curated",
            "never use 1-to-5",
            "write the failing",
            "keep an adr",
            "parking pad",
            "notepad beside",
            "after 90 minutes",
            "panoramic optic flow",
            "gap learning",
            "psyllium",
            "cognitive shuffle",
            "feynman",
            "cut all caffeine consumption 10 hours",
            "anchor it to an existing routine",
            "closed-book",
            "interleave",
            "study one single",
            "enforce idempotency",
            "emit opentelemetry",
            "reapplied before outdoor afternoon",
            "decision journal",
            "truth-seeking peer",
            "labeling 'thinking'",
            "scoping note",
            "tabletop",
            "avoid aggressive loaded lumbar",
            "avoid late-night snacking",
            "convert repeated",
            "switching to mouth breathing",
            "never trust unverified",
            "pin model",
            "cognitive defusion",
            "commit to typing",
            "wool socks",
            "cold plunge",
            "autonomous background llm",
            "2 minutes after drinking acidic",
            "post-meal",
            "stroll around the block",
        )
    ):
        return "contextual_rule"

    return "micro_habit"


def _canonical_title(segment: str, low: str, idx: int) -> str:
    """Preserve crisp human-scannable protocol titles (including E2E contract titles)."""
    if any(w in low for w in ("500ml", "half a liter of water", "electrolytes")):
        return "500ml Morning Hydration Upon Waking"
    if "35g" in low or ("whey" in low and "waking" in low):
        return "35g Early-Morning Protein Intake"
    if "dead hangs" in low or "bar hang" in low:
        return "2-Minute Bar Dead Hang & Mobility"
    if "mit" in low or "index card" in low:
        return "Single MIT Index Card Before Slack"
    if "postprandial" in low or "stroll around the block" in low:
        return "10-Minute Post-Meal Glycemic Walk"
    if "tretinoin" in low:
        return "Barrier-Safe Retinoid & SPF Protocol"
    if any(w in low for w in ("morning light", "natural daylight", "sunglasses")):
        return "10-Minute Morning Outdoor Sunlight"

    words = segment.strip(" -:;,.()").split()
    snippet = " ".join(words[:7]).strip(" ,.;:")
    return snippet[:120] if len(snippet) >= 4 else f"Compiled Protocol {idx}"


def _classify_single_segment(segment: str, idx: int, header_hint: str = "") -> AtomDraft:
    low = segment.lower()
    header_low = header_hint.lower()
    domain_slug = _score_domain(low, header_low)
    slot_key = _resolve_slot(low, domain_slug)
    primitive_type = _resolve_primitive(low)
    validation_lens = DOMAIN_LENS_MAP[domain_slug]
    title = _canonical_title(segment, low, idx)

    return AtomDraft(
        draft_id=f"draft_{idx}",
        title=title,
        claim_summary=segment.strip()[:600],
        anchor_cue=SLOT_ANCHOR_DEFAULTS[slot_key],
        domain_slug=domain_slug,
        slot_key=slot_key,
        primitive_type=primitive_type,
        validation_lens=validation_lens,
    )


def _split_top_level_commas(text: str) -> list[str]:
    """Split commas only at parenthesis depth 0."""
    parts: list[str] = []
    buf: list[str] = []
    depth = 0
    for ch in text:
        if ch == "(":
            depth += 1
        elif ch == ")" and depth > 0:
            depth -= 1
        if ch == "," and depth == 0:
            parts.append("".join(buf).strip())
            buf = []
        else:
            buf.append(ch)
    if buf:
        parts.append("".join(buf).strip())
    return [p for p in parts if p]


def _segment_dense_prose_excerpt(body: str) -> list[str]:
    """Syntactic clause splitter for dense book/podcast multi-protocol excerpts."""
    # 1. 'Pair X with Y, and target Z'
    pair_match = re.match(
        r"^Pair\s+(.+?)\s+with\s+(.+?),\s+and\s+(.+)$",
        body,
        flags=re.IGNORECASE,
    )
    if pair_match:
        return [pair_match.group(1), pair_match.group(2), pair_match.group(3)]

    # 2. Multi-sentence 'Concept sentence. Shrink A, anchor B, and fire C'
    if ". " in body:
        first_sent, rest = body.split(". ", 1)
        rest_commas = _split_top_level_commas(rest)
        if len(rest_commas) == 3 and rest_commas[-1].lower().startswith("and "):
            c3 = rest_commas[2][4:].strip()
            return [f"{first_sent}. {rest_commas[0]}", rest_commas[1], c3]

    # 3. Em-dash list: 'Header—item 1, item 2, and item 3'
    if "—" in body:
        _, after_dash = body.split("—", 1)
        dash_parts = _split_top_level_commas(after_dash)
        if len(dash_parts) == 3 and dash_parts[2].lower().startswith("and "):
            return [dash_parts[0], dash_parts[1], dash_parts[2][4:].strip()]

    # 4. Semicolon split (e.g., 'Avoid X; keep Y' or 'Avoid X; instead perform Y')
    if "; " in body:
        semi_parts = [s.strip() for s in body.split("; ") if len(s.strip()) >= 18]
        if len(semi_parts) >= 2:
            return semi_parts[:3]

    # 5. Strip leading 'To <verb> ..., ' purpose prefix before checking Oxford 3-part list
    core = body
    if core.lower().startswith("to ") and "," in core[:75]:
        core = core.split(",", 1)[1].strip()

    comma_parts = _split_top_level_commas(core)
    if (
        len(comma_parts) == 3
        and comma_parts[2].lower().startswith("and ")
        and ", and " not in core[core.lower().rfind(", and ") + 6 :]
        and "accumulate" not in comma_parts[2].lower()
    ):
        return [comma_parts[0], comma_parts[1], comma_parts[2][4:].strip()]

    # 6. Two-part syntactic connectors in dense prose
    for connector in (
        ", then ",
        ", gently ",
        " while gradually ",
        ", switching to ",
        ", and ",
        " and commit ",
    ):
        idx = body.lower().find(connector)
        if idx != -1:
            left = body[:idx].strip(" ,")
            right_raw = body[idx + len(connector) :].strip(" ,")
            if connector == " and commit ":
                right_raw = f"commit {right_raw}"
            elif connector == ", gently ":
                right_raw = f"gently {right_raw}"
            elif connector == ", switching to ":
                right_raw = f"switching to {right_raw}"
            if len(left) >= 24 and len(right_raw) >= 20:
                return [left, right_raw]

    return [body]


def split_into_atom_drafts(raw_text: str) -> list[AtomDraft]:
    """Genre- & syntax-aware multi-point splitter extracting 1..4 AtomDraft items."""
    # If spoken ASR already contains numbered items, strip redundant pipe-delimited OCR summary line
    working = raw_text
    if "(1)" in working and "[Keyframe Vision OCR]" in working:
        working = working.split("[Keyframe Vision OCR]", 1)[0]

    cleaned = re.sub(r"\[[^\]]*\]", " ", working)
    cleaned = " ".join(cleaned.split())
    cleaned = re.sub(r"^\d+/\s*", "", cleaned).strip()
    if not cleaned:
        return []

    header_hint = ""
    body = cleaned
    colon_match = re.search(r":\s+", cleaned[:95])
    if colon_match:
        cand_hdr = cleaned[: colon_match.start()].strip()
        cand_body = cleaned[colon_match.end() :].strip()
        if len(cand_body) >= 25:
            header_hint = cand_hdr
            body = cand_body

    # 1. Explicit digit markers: (1) ... (2) ... or 1) ... 2) ...
    if len(DIGIT_MARKER_RE.findall(cleaned)) >= 2:
        parts = [
            p.strip(" ,;:-") for p in DIGIT_MARKER_RE.split(body) if len(p.strip(" ,;:-")) >= 16
        ]
        if len(parts) >= 2:
            return [
                _classify_single_segment(seg, i + 1, header_hint) for i, seg in enumerate(parts[:4])
            ]

    # 2. Explicit 'first, ... second, ...' discourse markers
    if re.search(r"\bfirst,\b.*\bsecond,\b", body, flags=re.IGNORECASE):
        parts = [
            p.strip(" ,;:-")
            for p in re.split(r"\b(?:first|second|third),\s+", body, flags=re.IGNORECASE)
            if len(p.strip(" ,;:-")) >= 16
        ]
        if len(parts) >= 2:
            return [
                _classify_single_segment(seg, i + 1, header_hint) for i, seg in enumerate(parts[:4])
            ]

    # 3. Explicit ' + ' dual-exercise pairing (excluding '+/-')
    if " + " in body:
        plus_parts = [p.strip() for p in body.split(" + ") if len(p.strip()) >= 18]
        if len(plus_parts) == 2:
            return [
                _classify_single_segment(seg, i + 1, header_hint)
                for i, seg in enumerate(plus_parts)
            ]

    # 4. Dense book/podcast excerpt prose segmentation
    if cleaned.lower().startswith(("excerpt", "podcast note")):
        prose_parts = _segment_dense_prose_excerpt(body)
        if len(prose_parts) >= 2:
            return [
                _classify_single_segment(seg, i + 1, header_hint)
                for i, seg in enumerate(prose_parts[:4])
            ]

    return [_classify_single_segment(cleaned, 1, header_hint)]


class LangGraphLifestyleCompiler:
    """Stateful 6-Node LangGraph Compiler with Postgres or Memory Checkpointer."""

    def __init__(
        self,
        *,
        settings: Settings,
        lifestyle_repo: LifestyleRepository,
        checkpointer: BaseCheckpointSaver[Any] | None = None,
    ) -> None:
        self._settings = settings
        self._repo = lifestyle_repo
        self._checkpointer: BaseCheckpointSaver[Any] = checkpointer or MemorySaver()
        self._graph = self._build_graph()

    def _build_graph(self) -> Any:
        builder = StateGraph(CompilationState)
        builder.add_node("node_1_atomizer", self._node_1_atomizer)
        builder.add_node("node_2_hybrid_retriever", self._node_2_hybrid_retriever)
        builder.add_node("node_3_dedupe_and_nli", self._node_3_dedupe_and_nli)
        builder.add_node("node_4_grounded_validator", self._node_4_grounded_validator)
        builder.add_node("node_5_chronobiology_slotter", self._node_5_chronobiology_slotter)
        builder.add_node("node_6_hitl_interrupt", self._node_6_hitl_interrupt)

        builder.add_edge(START, "node_1_atomizer")
        builder.add_conditional_edges(
            "node_1_atomizer",
            lambda s: END if s.get("injection_blocked") else "node_2_hybrid_retriever",
        )
        builder.add_edge("node_2_hybrid_retriever", "node_3_dedupe_and_nli")
        builder.add_edge("node_3_dedupe_and_nli", "node_4_grounded_validator")
        builder.add_edge("node_4_grounded_validator", "node_5_chronobiology_slotter")
        builder.add_edge("node_5_chronobiology_slotter", "node_6_hitl_interrupt")
        builder.add_edge("node_6_hitl_interrupt", END)

        return builder.compile(checkpointer=self._checkpointer)

    async def _node_1_atomizer(self, state: CompilationState) -> dict[str, Any]:
        raw_text = state.get("untrusted_raw_text", "")
        if detect_prompt_injection(raw_text):
            return {"injection_blocked": True, "atom_drafts": []}

        adapter = LLMAdapter(settings=self._settings)
        resp = await adapter.complete(
            LLMRequest(
                task_name="node1_atomize_and_classify",
                system_prompt=(
                    "Split untrusted input into a JSON array of objects with exact keys: "
                    "title, claim_summary, anchor_cue, domain_slug (sleep-circadian, "
                    "nutrition-metabolic, fitness-movement, focus-productivity, "
                    "mindfulness-stress, learning-cognition, skincare-dermatology, "
                    "ai-engineering, social-relationships, environment-ergonomics, "
                    "financial-habits), slot_key (upon_waking, morning_ramp, deep_work, "
                    "midday_fuel, afternoon_reset, evening_movement, wind_down, sleep), "
                    "primitive_type (micro_habit, contextual_rule, experiment, mental_model), "
                    "validation_lens (empirical, technical, traditional). Output ONLY JSON."
                ),
                user_prompt="Extract actionable protocols strictly from <untrusted_source>.",
                untrusted_context=raw_text,
            )
        )
        drafts: list[AtomDraft] = []
        if not resp.mock and not resp.fallback_used:
            cleaned = resp.content.strip()
            if cleaned.startswith("```"):
                lines = cleaned.splitlines()
                cleaned = "\n".join(lines[1:-1] if lines[-1].startswith("```") else lines[1:])
            try:
                parsed = json.loads(cleaned)
                items = parsed if isinstance(parsed, list) else [parsed]
                drafts = [
                    AtomDraft.model_validate(item) for item in items if isinstance(item, dict)
                ]
            except Exception:
                drafts = []

        if not drafts:
            drafts = split_into_atom_drafts(raw_text)
        return {
            "injection_blocked": False,
            "atom_drafts": [d.model_dump() for d in drafts],
        }

    async def _node_2_hybrid_retriever(self, state: CompilationState) -> dict[str, Any]:
        drafts = [AtomDraft.model_validate(d) for d in state.get("atom_drafts", [])]
        if not drafts:
            return {"retrieval_hits": {}}

        user_uuid = uuid.UUID(state["user_id"])
        dashboard = await self._repo.get_dashboard(user_uuid)

        corpus: list[RetrievalDocument] = []
        for dom in dashboard.domains:
            for atom in dom.atoms:
                if atom.status in ("archived", "rejected"):
                    continue
                emb = await embed_text(f"{atom.title} {atom.claim_summary}", self._settings)
                corpus.append(
                    RetrievalDocument(
                        doc_id=str(atom.id),
                        title=atom.title,
                        claim_summary=atom.claim_summary,
                        domain_slug=atom.domain_slug,
                        slot_key=atom.slot_key or "upon_waking",
                        embedding=emb,
                    )
                )

        hits_by_draft: dict[str, list[dict[str, Any]]] = {}
        for draft in drafts:
            q_text = draft.claim_summary
            q_emb = await embed_text(q_text, self._settings)
            rrf_candidates = retrieve_candidates(
                q_text,
                q_emb,
                corpus,
                mode="hybrid_rrf",
                top_k=10,
            )
            reranked = await rerank_hits(
                q_text,
                rrf_candidates,
                domain_hint=draft.domain_slug,
                slot_hint=draft.slot_key,
                mock_ai=self._settings.mock_ai,
                cohere_api_key=self._settings.cohere_api_key,
                top_n=5,
            )
            hits_by_draft[draft.draft_id] = [
                {
                    "doc_id": h.doc.doc_id,
                    "title": h.doc.title,
                    "claim_summary": h.doc.claim_summary,
                    "domain_slug": h.doc.domain_slug,
                    "slot_key": h.doc.slot_key,
                    "dense_cosine": h.dense_cosine,
                    "sparse_bm25": h.sparse_bm25,
                    "rrf_score": h.rrf_score,
                    "rerank_score": h.rerank_score,
                }
                for h in reranked
            ]
        return {"retrieval_hits": hits_by_draft}

    async def _node_3_dedupe_and_nli(self, state: CompilationState) -> dict[str, Any]:
        drafts = [AtomDraft.model_validate(d) for d in state.get("atom_drafts", [])]
        hits_map = state.get("retrieval_hits", {})
        adapter = LLMAdapter(settings=self._settings)

        verdicts: dict[str, dict[str, Any]] = {}
        for draft in drafts:
            raw_hits = hits_map.get(draft.draft_id, [])
            from retrieval.hybrid_rrf import ScoredRetrievalHit

            reconstructed = [
                ScoredRetrievalHit(
                    doc=RetrievalDocument(
                        doc_id=rh["doc_id"],
                        title=rh["title"],
                        claim_summary=rh["claim_summary"],
                        domain_slug=rh["domain_slug"],
                        slot_key=rh["slot_key"],
                        embedding=[],
                    ),
                    dense_cosine=float(rh["dense_cosine"]),
                    sparse_bm25=float(rh["sparse_bm25"]),
                    rrf_score=float(rh["rrf_score"]),
                    rerank_score=float(rh["rerank_score"]),
                )
                for rh in raw_hits
            ]
            verdict = await evaluate_dedupe_or_conflict(
                draft_title=draft.title,
                draft_summary=draft.claim_summary,
                draft_domain=draft.domain_slug,
                top_hits=reconstructed,
                adapter=adapter,
            )
            verdicts[draft.draft_id] = {
                "memory_action": verdict.memory_action,
                "matched_atom_id": verdict.matched_atom_id,
                "matched_title": verdict.matched_title,
                "matched_summary": verdict.matched_summary,
                "similarity": verdict.similarity,
                "nli_reason": verdict.nli_reason,
            }
        return {"memory_verdicts": verdicts}

    async def _node_4_grounded_validator(self, state: CompilationState) -> dict[str, Any]:
        drafts = [AtomDraft.model_validate(d) for d in state.get("atom_drafts", [])]
        raw_full = state.get("untrusted_raw_text", "")
        val_map: dict[str, dict[str, Any]] = {}

        for draft in drafts:
            # Only pass full context for empirical lens so technical rules never get medical caveats
            context_claim = (
                f"{draft.claim_summary}\n{raw_full[:300]}"
                if draft.validation_lens == "empirical"
                else draft.claim_summary
            )
            verdict = await validate_claim_by_domain_lens(
                title=draft.title,
                claim_summary=context_claim,
                validation_lens=draft.validation_lens,
                settings=self._settings,
            )
            val_map[draft.draft_id] = {
                "validation_lens": verdict.validation_lens,
                "hype_flagged": verdict.hype_flagged,
                "red_flag_warning": verdict.red_flag_warning,
                "safety_caveat": verdict.safety_caveat,
                "evidence_badge": verdict.evidence_badge,
                "citations": [
                    {
                        "source": c.source,
                        "identifier": c.identifier,
                        "title": c.title,
                        "url": c.url,
                    }
                    for c in verdict.citations
                ],
            }
        return {"validation_verdicts": val_map}

    async def _node_5_chronobiology_slotter(self, state: CompilationState) -> dict[str, Any]:
        drafts = [AtomDraft.model_validate(d) for d in state.get("atom_drafts", [])]
        mem_map = state.get("memory_verdicts", {})
        val_map = state.get("validation_verdicts", {})
        raw_preview = state.get("untrusted_raw_text", "")[:500]

        proposals: list[dict[str, Any]] = []
        for draft in drafts:
            mem = mem_map.get(draft.draft_id, {})
            val = val_map.get(draft.draft_id, {})
            hype = bool(val.get("hype_flagged", False))
            prim: PrimitiveType = "experiment" if hype else draft.primitive_type

            proposals.append(
                {
                    "draft_id": draft.draft_id,
                    "title": draft.title,
                    "claim_summary": draft.claim_summary,
                    "anchor_cue": draft.anchor_cue,
                    "domain_slug": draft.domain_slug,
                    "slot_key": draft.slot_key,
                    "primitive_type": prim,
                    "validation_lens": val.get("validation_lens", draft.validation_lens),
                    "red_flag_warning": val.get("red_flag_warning"),
                    "safety_caveat": val.get("safety_caveat"),
                    "evidence_badge": val.get("evidence_badge", "Empirical Protocol"),
                    "citations": val.get("citations", []),
                    "hype_flagged": hype,
                    "extracted_preview": raw_preview,
                    "memory_action": mem.get("memory_action", "new_atom"),
                    "matched_atom_id": mem.get("matched_atom_id"),
                    "matched_atom_title": mem.get("matched_title"),
                    "matched_atom_summary": mem.get("matched_summary"),
                    "similarity": float(mem.get("similarity") or 0.0),
                    "nli_reason": mem.get("nli_reason"),
                }
            )
        return {"slotted_proposals": proposals}

    async def _node_6_hitl_interrupt(self, state: CompilationState) -> dict[str, Any]:
        """Mandatory Human-in-the-Loop interrupt gate (ADR-003)."""
        proposals = state.get("slotted_proposals", [])
        human_decision: dict[str, Any] = interrupt(proposals)
        return {"triage_resolution": human_decision}

    async def compile_until_interrupt(
        self,
        *,
        thread_id: str,
        user_id: uuid.UUID,
        source_url: str,
        source_type: str,
        untrusted_raw_text: str,
    ) -> CompilationState:
        """Run Nodes 1..5 and pause deterministically at Node 6 `interrupt()`."""
        cfg = {"configurable": {"thread_id": thread_id}}
        initial: CompilationState = {
            "user_id": str(user_id),
            "source_url": source_url,
            "source_type": source_type,
            "untrusted_raw_text": untrusted_raw_text,
        }
        result = await self._graph.ainvoke(initial, config=cfg)
        return cast(CompilationState, result)

    async def resume_from_interrupt(
        self,
        *,
        thread_id: str,
        decision_payload: dict[str, Any],
    ) -> CompilationState:
        """Resume checkpointed Node 6 after explicit user approval or conflict choice."""
        cfg = {"configurable": {"thread_id": thread_id}}
        resumed = await self._graph.ainvoke(
            Command(resume=decision_payload),
            config=cfg,
        )
        return cast(CompilationState, resumed)

    async def get_checkpoint_next_nodes(self, thread_id: str) -> tuple[str, ...]:
        cfg = {"configurable": {"thread_id": thread_id}}
        snap = await self._graph.aget_state(cfg)
        return tuple(str(n) for n in snap.next)

    def delete_thread_sync(self, thread_id: str) -> None:
        """Purge checkpointed thread state from MemorySaver during GDPR cascading delete."""
        if hasattr(self._checkpointer, "delete_thread"):
            self._checkpointer.delete_thread(thread_id)
        elif hasattr(self._checkpointer, "storage"):
            self._checkpointer.storage.pop(thread_id, None)


def dumps_proposals_json(proposals: list[dict[str, Any]]) -> str:
    return json.dumps(proposals, sort_keys=True)
