"""Tier 0 URL Canonicalizer, SSRF Firewall, Source Router, and 30-Day SHA-256 Cache."""

import hashlib
import ipaddress
import json
import socket
import time
from collections import OrderedDict
from dataclasses import asdict, dataclass
from typing import Any, Literal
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


def _is_non_public_ip(ip_obj: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    mapped = ip_obj.ipv4_mapped if isinstance(ip_obj, ipaddress.IPv6Address) else None
    target = mapped if mapped is not None else ip_obj
    return bool(
        target.is_private
        or target.is_loopback
        or target.is_link_local
        or target.is_multicast
        or target.is_reserved
        or target.is_unspecified
    )


def _validate_host_not_ssrf(hostname: str) -> None:
    lowered = hostname.lower().strip(".").strip("[]")
    if not lowered or lowered in BLOCKED_HOSTNAMES or lowered.endswith(".local"):
        raise UnsafeUrlError(f"Blocked internal or local hostname: {hostname}")

    try:
        ip_obj = ipaddress.ip_address(lowered)
    except ValueError:
        parts = lowered.split(".")
        if len(parts) < 2:
            raise UnsafeUrlError(f"Hostname must be a public domain: {hostname}") from None
        # Block dotted-octal / hex / numeric non-canonical IP notations (e.g. 0177.0.0.1)
        if all(part.isdigit() or part.startswith("0x") for part in parts if part):
            raise UnsafeUrlError(
                f"Blocked non-canonical numeric/octal IP notation: {hostname}"
            ) from None
        return

    if _is_non_public_ip(ip_obj):
        raise UnsafeUrlError(f"Blocked private/reserved IP address: {hostname}")


def verify_resolved_host_not_ssrf(hostname: str) -> None:
    """Resolve DNS (`getaddrinfo`) before live outbound HTTP to prevent DNS rebinding SSRF."""
    _validate_host_not_ssrf(hostname)
    try:
        infos = socket.getaddrinfo(hostname, None, proto=socket.IPPROTO_TCP)
    except OSError:
        return
    for info in infos:
        addr_str = str(info[4][0]).split("%")[0]
        try:
            ip_obj = ipaddress.ip_address(addr_str)
        except ValueError:
            continue
        if _is_non_public_ip(ip_obj):
            raise UnsafeUrlError(
                f"Blocked hostname '{hostname}' resolving to private/reserved IP {addr_str}"
            )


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
    """Bounded 30-day SHA-256 `url_hash` extraction cache (LRU in-memory + optional Redis)."""

    def __init__(
        self,
        redis_url: str | None = None,
        ttl_seconds: int = CACHE_TTL_SECONDS,
        max_entries: int = 2048,
    ) -> None:
        self._ttl = ttl_seconds
        self._redis_url = redis_url
        self._max_entries = max_entries
        self._memory: OrderedDict[str, tuple[float, ExtractedMediaBundle]] = OrderedDict()
        self._redis_client: Any = None

    def _get_redis_client(self) -> Any:
        if self._redis_client is None and self._redis_url:
            import redis.asyncio as aioredis

            self._redis_client = aioredis.from_url(  # type: ignore[no-untyped-call]
                self._redis_url, decode_responses=True
            )
        return self._redis_client

    async def get(self, url_hash: str) -> ExtractedMediaBundle | None:
        now = time.time()
        cached = self._memory.get(url_hash)
        if cached is not None:
            expires_at, bundle = cached
            if expires_at > now:
                self._memory.move_to_end(url_hash)
                return bundle
            self._memory.pop(url_hash, None)

        client = self._get_redis_client()
        if client is not None:
            raw_json = await client.get(f"osmosis:url_cache:{url_hash}")
            if raw_json:
                data = json.loads(raw_json)
                return ExtractedMediaBundle(**data)
        return None

    async def set(self, bundle: ExtractedMediaBundle) -> None:
        if bundle.url_hash not in self._memory and len(self._memory) >= self._max_entries:
            self._memory.popitem(last=False)
        self._memory[bundle.url_hash] = (time.time() + self._ttl, bundle)
        self._memory.move_to_end(bundle.url_hash)
        client = self._get_redis_client()
        if client is not None:
            await client.setex(
                f"osmosis:url_cache:{bundle.url_hash}",
                self._ttl,
                json.dumps(asdict(bundle)),
            )

    def clear(self) -> None:
        self._memory.clear()
