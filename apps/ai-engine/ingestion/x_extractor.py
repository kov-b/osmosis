"""Tier 1 X/Twitter public syndication & oEmbed parser with anti-scraping resilience."""

import html
import re

import httpx

from ingestion.url_router import ExtractedMediaBundle, Tier1ExtractionBlockedError

TWEET_ID_RE = re.compile(r"/status/(\d+)")
HTML_TAG_RE = re.compile(r"<[^>]+>")


def _is_simulated_blocked_url(canonical_url: str) -> bool:
    lowered = canonical_url.lower()
    return any(
        token in lowered for token in ("/private", "/protected", "blocked=1", "private=1", "/login")
    )


async def extract_x_thread(
    canonical_url: str,
    url_hash: str,
    *,
    mock_ai: bool,
) -> ExtractedMediaBundle:
    """Extract public X post/thread text or raise Tier1ExtractionBlockedError."""
    if _is_simulated_blocked_url(canonical_url):
        raise Tier1ExtractionBlockedError(
            "X post is protected or requires login authentication. "
            "Drop a screenshot or paste the thread text below."
        )

    if mock_ai:
        return ExtractedMediaBundle(
            canonical_url=canonical_url,
            url_hash=url_hash,
            source_type="x_thread",
            transcript_text="",
            ocr_text="",
            caption_text=(
                "1/ Attention residue fix during deep work: Keep a physical Distraction "
                "Parking Pad beside your keyboard; whenever an off-task urge pops up, "
                "jot 3 words and stay inside your code editor."
            ),
            extraction_tier=1,
        )

    match = TWEET_ID_RE.search(canonical_url)
    if not match:
        raise Tier1ExtractionBlockedError(
            "Could not parse public status ID from X URL; please paste thread text."
        )
    tweet_id = match.group(1)

    try:
        async with httpx.AsyncClient(timeout=10.0, follow_redirects=True) as client:
            synd_resp = await client.get(
                f"https://cdn.syndication.twimg.com/tweet-result?id={tweet_id}&lang=en"
            )
            if synd_resp.status_code == 200:
                payload = synd_resp.json()
                text_body = str(payload.get("text") or "").strip()
                if text_body:
                    return ExtractedMediaBundle(
                        canonical_url=canonical_url,
                        url_hash=url_hash,
                        source_type="x_thread",
                        transcript_text="",
                        ocr_text="",
                        caption_text=text_body,
                        extraction_tier=1,
                    )

            oembed_resp = await client.get(
                "https://publish.twitter.com/oembed",
                params={"url": canonical_url, "omit_script": "true"},
            )
            if oembed_resp.status_code == 200:
                raw_html = str(oembed_resp.json().get("html") or "")
                stripped = html.unescape(HTML_TAG_RE.sub(" ", raw_html)).strip()
                if stripped:
                    return ExtractedMediaBundle(
                        canonical_url=canonical_url,
                        url_hash=url_hash,
                        source_type="x_thread",
                        transcript_text="",
                        ocr_text="",
                        caption_text=stripped,
                        extraction_tier=1,
                    )
    except httpx.HTTPError as exc:
        raise Tier1ExtractionBlockedError(
            f"Upstream X syndication unreachable ({exc.__class__.__name__})."
        ) from exc

    raise Tier1ExtractionBlockedError(
        "X post could not be fetched publicly (protected or rate-limited)."
    )
