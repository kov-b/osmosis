"""Tier 0 URL Canonicalizer, SSRF Firewall, Source Router, and 30-Day SHA-256 Cache."""

import hashlib
import ipaddress
import json
import time
from dataclasses import asdict, dataclass
from typing import Literal
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

SourcePlatform = Literal["instagram_reel", "x_thread", "youtube", "manual_text"]

TRACKING_QUERY_PARAMS = frozenset(
    {
        "igsh",
        "igshid",
        "fbclid",
        "gclid",
        "s",
        "t",
        "si",
        "feature",
        "pp",
        "ref",
        "ref_src",
        "ref_url",
        "share_id",
    }
)

BLOCKED_HOSTNAMES = frozenset(
    {
        "localhost",
        "localhost.localdomain",
        "metadata.google.internal",
        "metadata",
        "0.0.0.0",
    }
)

CACHE_TTL_SECONDS = 30 * 24 * 60 * 60  # 30 days


class UnsafeUrlError(ValueError):
    """Raised when a URL violates scheme or SSRF network safety rules."""


class Tier1ExtractionBlockedError(RuntimeError):
    """Raised when Tier 1 cannot extract due to login wall, privacy, or rate limits."""


@dataclass(frozen=True)
class CanonicalUrlResult:
    canonical_url: str
    url_hash: str
    source_type: SourcePlatform
    hostname: str


@dataclass(frozen=True)
class ExtractedMediaBundle:
    canonical_url: str
    url_hash: str
    source_type: SourcePlatform
    transcript_text: str
    ocr_text: str
    caption_text: str
    extraction_tier: int

    def combined_untrusted_text(self) -> str:
        sections: list[str] = []
        if self.caption_text.strip():
            sections.append(f"[Caption/Thread]\n{self.caption_text.strip()}")
        if self.transcript_text.strip():
            sections.append(f"[Audio ASR]\n{self.transcript_text.strip()}")
        if self.ocr_text.strip():
            sections.append(f"[Keyframe Vision OCR]\n{self.ocr_text.strip()}")
        return "\n\n".join(sections).strip()


def _validate_host_not_ssrf(hostname: str) -> None:
    lowered = hostname.lower().strip(".")
    if not lowered or lowered in BLOCKED_HOSTNAMES or lowered.endswith(".local"):
        raise UnsafeUrlError(f"Blocked internal or local hostname: {hostname}")

    try:
        ip_obj = ipaddress.ip_address(lowered)
    except ValueError:
        if "." not in lowered:
            raise UnsafeUrlError(f"Hostname must be a public domain: {hostname}") from None
        return

    if (
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
        or ip_obj.is_unspecified
    ):
        raise UnsafeUrlError(f"Blocked private/reserved IP address: {hostname}")


def canonicalize_url(raw_url: str) -> CanonicalUrlResult:
    """Validate, strip tracking params, normalize social variants, and hash."""
    cleaned_input = raw_url.strip()
    if not cleaned_input:
        raise UnsafeUrlError("URL must not be empty.")

    parsed = urlsplit(cleaned_input)
    scheme = parsed.scheme.lower()
    if scheme not in ("http", "https"):
        raise UnsafeUrlError(f"Unsupported URL scheme '{scheme}'; expected https.")
    if parsed.username or parsed.password:
        raise UnsafeUrlError("URLs containing embedded credentials are forbidden.")

    raw_host = (parsed.hostname or "").lower()
    _validate_host_not_ssrf(raw_host)

    # Strip mobile/www prefixes and unify twitter.com -> x.com
    host = raw_host
    for prefix in ("www.", "m.", "mobile."):
        if host.startswith(prefix):
            host = host[len(prefix) :]
    if host == "twitter.com":
        host = "x.com"

    path = parsed.path or "/"
    while "//" in path:
        path = path.replace("//", "/")

    # Retain non-tracking query parameters
    retained_params: list[tuple[str, str]] = []
    for k, v in parse_qsl(parsed.query, keep_blank_values=False):
        k_low = k.lower()
        if k_low.startswith("utm_") or k_low in TRACKING_QUERY_PARAMS:
            continue
        retained_params.append((k, v))

    # Normalize YouTube short links: youtu.be/<id> -> youtube.com/watch?v=<id>
    if host == "youtu.be":
        vid = path.strip("/").split("/")[0]
        if vid:
            host = "youtube.com"
            path = "/watch"
            retained_params = [("v", vid)] + [(k, v) for k, v in retained_params if k != "v"]

    # Normalize Instagram /reels/<id> -> /reel/<id>
    if host == "instagram.com" and path.startswith("/reels/"):
        path = "/reel/" + path[len("/reels/") :]

    if len(path) > 1 and path.endswith("/"):
        path = path.rstrip("/")

    retained_params.sort(key=lambda item: item[0])
    canonical_query = urlencode(retained_params)
    canonical_url = urlunsplit(("https", host, path, canonical_query, ""))
    url_hash = hashlib.sha256(canonical_url.encode("utf-8")).hexdigest()

    source_type: SourcePlatform
    if host == "instagram.com":
        source_type = "instagram_reel"
    elif host == "x.com":
        source_type = "x_thread"
    elif host in ("youtube.com", "music.youtube.com"):
        source_type = "youtube"
    else:
        # Other public web articles normalize under youtube/manual_text fallback
        source_type = "youtube"

    return CanonicalUrlResult(
        canonical_url=canonical_url,
        url_hash=url_hash,
        source_type=source_type,
        hostname=host,
    )


class UrlExtractionCache:
    """30-day SHA-256 `url_hash` extraction cache (in-memory + optional Redis)."""

    def __init__(self, redis_url: str | None = None, ttl_seconds: int = CACHE_TTL_SECONDS) -> None:
        self._ttl = ttl_seconds
        self._redis_url = redis_url
        self._memory: dict[str, tuple[float, ExtractedMediaBundle]] = {}

    async def get(self, url_hash: str) -> ExtractedMediaBundle | None:
        now = time.time()
        cached = self._memory.get(url_hash)
        if cached is not None:
            expires_at, bundle = cached
            if expires_at > now:
                return bundle
            self._memory.pop(url_hash, None)

        if self._redis_url:
            import redis.asyncio as aioredis

            client = aioredis.from_url(self._redis_url, decode_responses=True)  # type: ignore[no-untyped-call]
            try:
                raw_json = await client.get(f"osmosis:url_cache:{url_hash}")
                if raw_json:
                    data = json.loads(raw_json)
                    return ExtractedMediaBundle(**data)
            finally:
                await client.aclose()
        return None

    async def set(self, bundle: ExtractedMediaBundle) -> None:
        self._memory[bundle.url_hash] = (time.time() + self._ttl, bundle)
        if self._redis_url:
            import redis.asyncio as aioredis

            client = aioredis.from_url(self._redis_url, decode_responses=True)  # type: ignore[no-untyped-call]
            try:
                await client.setex(
                    f"osmosis:url_cache:{bundle.url_hash}",
                    self._ttl,
                    json.dumps(asdict(bundle)),
                )
            finally:
                await client.aclose()

    def clear(self) -> None:
        self._memory.clear()
