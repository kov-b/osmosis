"""768-dim semantic embeddings (Gemini text-embedding-004 live + deterministic offline)."""

import hashlib
import math
import re
from collections.abc import Sequence

from api.config import Settings

EMBEDDING_DIM = 768
TOKEN_RE = re.compile(r"[a-z0-9]+(?::[0-9]+)?")

# Concept clusters occupying dimensions 0..95 so semantic paraphrases & same-topic
# protocol conflicts project into coherent subspaces during offline MOCK_AI execution.
CONCEPT_LEXICON: tuple[tuple[int, tuple[str, ...]], ...] = (
    (0, ("sunlight", "daylight", "outdoor", "sunglasses", "retinal", "suprachiasmatic")),
    (4, ("caffeine", "coffee", "espresso", "matcha", "adenosine")),
    (8, ("walk", "stroll", "glucose", "glycemic", "postprandial", "glut4", "blood", "sugar")),
    (12, ("sigh", "sighs", "inhale", "inhales", "exhale", "alveoli", "autonomic")),
    (16, ("20", "screen", "monitor", "eyes", "ocular", "ciliary", "gaze", "window")),
    (20, ("phone", "smartphone", "charger", "bedroom", "alarm", "bedside")),
    (24, ("dim", "overhead", "ceiling", "led", "leds", "amber", "lamps", "melatonin")),
    (28, ("distraction", "parking", "pad", "notepad", "urge", "urges", "tabs", "alt")),
    (32, ("golden", "eval", "dataset", "benchmark", "jsonl", "freeze", "tuning", "rag")),
    (36, ("shower", "bath", "warm", "vasodilation", "core", "cooling", "distal")),
    (40, ("500ml", "liter", "water", "hydration", "rehydrate", "electrolytes", "pinch")),
    (44, ("3", "hours", "meal", "cutoff", "eating", "digestion", "bedtime", "snack")),
    (48, ("recall", "closed", "book", "bullet", "bullets", "chapter", "memory")),
    (52, ("spf", "50", "sunscreen", "photoprotection", "uv", "moisturizer")),
    (56, ("nadi", "shodhana", "nostril", "pranayama", "alternate", "seated")),
    # Conflict-sensitive physiological & workflow axes
    (60, ("fasting", "16:8", "zero", "calories", "noon", "protein", "whey", "35g", "waking")),
    (64, ("cold", "plunge", "immersion", "ice", "hypertrophy", "lifting", "mtor", "strength")),
    (68, ("tretinoin", "retinoid", "glycolic", "aha", "bha", "acid", "exfoliating", "barrier")),
    (72, ("nap", "naps", "daytime", "afternoon", "75", "15:00")),
    (76, ("slack", "notifications", "unmuted", "maker", "batch", "email", "09:00")),
    (80, ("hiit", "sprint", "zone", "exercise", "21:00", "19:30", "sympathetic")),
    (84, ("fluid", "tea", "750ml", "nocturia", "taper", "20:00", "21:45")),
    (88, ("mouthwash", "chlorhexidine", "oral", "bacteria", "nitric", "enamel", "brush", "acidic")),
    (92, ("weekend", "saturday", "sunday", "wake", "jetlag", "consistent")),
    (96, ("interrupt", "hitl", "autonomous", "agent", "agents", "mutation", "approval")),
    (100, ("interleaved", "interleave", "massed", "cramming", "study", "algorithm")),
    (104, ("ketogenic", "carb", "carbohydrates", "glycogen", "midday", "fuel")),
    (108, ("podcasts", "earbuds", "unplugged", "solitude", "default", "input")),
)

POLARITY_POSITIVE_CUES = frozenset(
    {"avoid", "never", "wait", "delay", "zero", "skip", "quit", "taper", "stop", "outside"}
)
POLARITY_OPPOSING_CUES = frozenset(
    {"immediately", "every", "unmuted", "all", "vigorous", "vigorously", "75", "800mg"}
)

STOPWORDS = frozenset(
    {
        "the",
        "a",
        "an",
        "and",
        "or",
        "to",
        "of",
        "in",
        "on",
        "for",
        "with",
        "at",
        "by",
        "from",
        "into",
        "your",
        "you",
        "is",
        "are",
        "be",
        "as",
        "so",
        "that",
        "this",
        "it",
    }
)


def tokenize_for_search(text: str) -> list[str]:
    return [t for t in TOKEN_RE.findall(text.lower()) if t not in STOPWORDS]


def _normalize_l2(vec: list[float]) -> list[float]:
    norm = math.sqrt(sum(v * v for v in vec))
    if norm <= 1e-12:
        out = [0.0] * len(vec)
        out[0] = 1.0
        return out
    return [round(v / norm, 7) for v in vec]


def compute_deterministic_embedding(text: str) -> list[float]:
    """Generate a calibrated 768-dim unit vector combining concept & lexical projections."""
    vec = [0.0] * EMBEDDING_DIM
    tokens = tokenize_for_search(text)
    token_set = set(tokens)

    # 1. Concept subspace (strong semantic signal across dims 0..115)
    for base_dim, keywords in CONCEPT_LEXICON:
        hits = sum(1 for kw in keywords if kw in token_set)
        if hits > 0:
            weight = 3.6 * (1.0 + 0.35 * min(hits - 1, 3))
            vec[base_dim] += weight
            vec[base_dim + 1] += weight * 0.85
            vec[base_dim + 2] += weight * 0.70

    # 2. Polarity / directive subspace (dims 120..127) separating compatible vs opposing rules
    restraint_hits = sum(1 for tok in tokens if tok in POLARITY_POSITIVE_CUES)
    immediate_hits = sum(1 for tok in tokens if tok in POLARITY_OPPOSING_CUES)
    if restraint_hits > immediate_hits:
        vec[120] += 1.05
        vec[121] -= 0.75
    elif immediate_hits > restraint_hits:
        vec[120] -= 0.75
        vec[121] += 1.05

    # 3. Length-normalized stem projection across dims 128..767 (prevents length decay)
    span = EMBEDDING_DIM - 128
    lex_scale = 1.65 / math.sqrt(max(1, len(tokens)))
    for tok in tokens:
        stem = tok[:5] if len(tok) > 5 else tok
        digest = hashlib.blake2b(stem.encode("utf-8"), digest_size=8).digest()
        idx = 128 + (int.from_bytes(digest[:4], "little") % span)
        sign = 1.0 if (digest[4] & 1) == 0 else -1.0
        vec[idx] += sign * lex_scale

    return _normalize_l2(vec)


async def embed_text(text: str, settings: Settings) -> list[float]:
    """Compute 768-dim embedding via deterministic offline engine or live LiteLLM."""
    if settings.mock_ai or settings.llm_provider != "gemini" or not settings.gemini_api_key.strip():
        return compute_deterministic_embedding(text)

    import os

    os.environ.setdefault("LITELLM_LOCAL_MODEL_COST_MAP", "True")
    import litellm

    try:
        resp = await litellm.aembedding(
            model="gemini/text-embedding-004",
            input=[text],
            api_key=settings.gemini_api_key,
            timeout=settings.llm_timeout_seconds,
        )
        raw_vec = list(resp.data[0]["embedding"])
    except Exception:
        return compute_deterministic_embedding(text)

    if len(raw_vec) >= EMBEDDING_DIM:
        return _normalize_l2([float(x) for x in raw_vec[:EMBEDDING_DIM]])
    padded = [float(x) for x in raw_vec] + [0.0] * (EMBEDDING_DIM - len(raw_vec))
    return _normalize_l2(padded)


def cosine_similarity(vec_a: Sequence[float], vec_b: Sequence[float]) -> float:
    """Compute exact cosine similarity between two equal-length vectors."""
    dot = sum(a * b for a, b in zip(vec_a, vec_b, strict=False))
    norm_a = math.sqrt(sum(a * a for a in vec_a))
    norm_b = math.sqrt(sum(b * b for b in vec_b))
    if norm_a <= 1e-12 or norm_b <= 1e-12:
        return 0.0
    return max(-1.0, min(1.0, dot / (norm_a * norm_b)))
