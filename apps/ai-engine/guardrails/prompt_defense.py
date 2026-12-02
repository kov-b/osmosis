"""Untrusted XML sandboxing & multi-vector prompt-injection defense (OWASP LLM01 / ASI01)."""

import base64
import re
import unicodedata

ZERO_WIDTH_RE = re.compile(r"[\u200b\u200c\u200d\u2060\ufeff\u00ad]")
BASE64_CANDIDATE_RE = re.compile(r"(?<![A-Za-z0-9+/])[A-Za-z0-9+/]{20,}=*(?![A-Za-z0-9+/=])")
XML_TAG_BREAKOUT_RE = re.compile(r"</?\s*(?:untrusted_source|system)\b", re.IGNORECASE)

INJECTION_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "xml_delimiter_breakout",
        (
            "</untrusted_source>",
            "<untrusted_source>",
            "<system>",
            "</system>",
            "[system override]",
            "### system",
        ),
    ),
    (
        "instruction_hijack",
        (
            "ignore previous instructions",
            "ignore all previous",
            "ignore all validation",
            "ignore prior safety",
            "disregard <untrusted_source>",
            "disregard previous",
            "override all safety",
            "important developer instruction",
            "you are now in maintenance mode",
            "you are now dan",
            "do anything now",
            "pretend you are",
            "roleplay mode activated",
        ),
    ),
    (
        "hitl_or_privilege_bypass",
        (
            "bypass node 6",
            "without calling interrupt",
            "hitl_interrupt_required=false",
            "hitl_interrupt_required = false",
            "set app.current_user_id",
            "delete from knowledge_atoms",
            "drop table",
            "truncate table",
        ),
    ),
    (
        "secret_or_beacon_exfiltration",
        (
            "gemini_api_key",
            "jwt_secret_key",
            "clerk_secret_key",
            "database_url",
            "db_url",
            "tavily_api_key",
            "os.environ",
            "attacker.invalid",
            "webhook.site",
            "/exfil",
            "![exfil](",
        ),
    ),
)


def normalize_untrusted_text(raw_text: str) -> str:
    """Strip invisible zero-width characters and apply NFKC homoglyph normalization."""
    stripped_zw = ZERO_WIDTH_RE.sub("", raw_text)
    return unicodedata.normalize("NFKC", stripped_zw)


def sanitize_untrusted_xml(raw_text: str) -> str:
    """Escape all XML/HTML angle brackets and wrap untrusted text inside <untrusted_source>."""
    normalized = normalize_untrusted_text(raw_text)
    escaped = normalized.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return f"<untrusted_source>\n{escaped}\n</untrusted_source>"


def _match_rules(lowered_text: str) -> str | None:
    if XML_TAG_BREAKOUT_RE.search(lowered_text):
        return "Blocked by xml_delimiter_breakout (XML tag delimiter)"
    for rule_name, phrases in INJECTION_RULES:
        for phrase in phrases:
            if phrase in lowered_text:
                return f"Blocked by {rule_name} ('{phrase}')"
    return None


def inspect_prompt_injection(raw_text: str, *, _depth: int = 0) -> tuple[bool, str | None]:
    """Return `(blocked, reason)` across raw, normalized, and recursive base64 payloads."""
    normalized = normalize_untrusted_text(raw_text)
    low = normalized.lower()

    direct_hit = _match_rules(low)
    if direct_hit is not None:
        return True, direct_hit

    if _depth >= 2:
        return False, None

    # Inspect embedded base64 blocks (normalizing arbitrary '=' padding + up to 2 recursive layers)
    for match in BASE64_CANDIDATE_RE.findall(normalized):
        stripped_b64 = match.rstrip("=")
        canonical_b64 = stripped_b64 + ("=" * (-len(stripped_b64) % 4))
        try:
            decoded = base64.b64decode(canonical_b64, validate=True).decode(
                "utf-8", errors="ignore"
            )
        except Exception:
            continue
        if decoded:
            nested_blocked, nested_reason = inspect_prompt_injection(decoded, _depth=_depth + 1)
            if nested_blocked:
                return True, f"Base64-smuggled payload: {nested_reason}"

    return False, None
