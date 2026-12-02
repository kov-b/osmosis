"""Tier 1 Instagram Reel & YouTube multimodal extractor (yt-dlp + FFmpeg + Whisper + OCR)."""

import asyncio
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Literal

import httpx

from ingestion.ocr import extract_keyframes_ocr
from ingestion.url_router import ExtractedMediaBundle, Tier1ExtractionBlockedError
from llm.adapter import LLMAdapter


def _is_simulated_private_media(canonical_url: str) -> bool:
    lowered = canonical_url.lower()
    return any(
        marker in lowered
        for marker in ("private", "login", "blocked=1", "cors-blocked", "restricted")
    )


def _locate_ffmpeg() -> str | None:
    system_ffmpeg = shutil.which("ffmpeg")
    if system_ffmpeg:
        return system_ffmpeg
    pw_cache = Path.home() / "Library" / "Caches" / "ms-playwright"
    if pw_cache.is_dir():
        for candidate in pw_cache.glob("ffmpeg-*/ffmpeg-mac*"):
            if candidate.is_file():
                return str(candidate)
    return None


async def _transcribe_wav_groq_whisper(wav_path: Path, groq_api_key: str) -> str:
    if not groq_api_key.strip() or not wav_path.is_file():
        return ""
    async with httpx.AsyncClient(timeout=20.0) as client:
        with wav_path.open("rb") as audio_fp:
            resp = await client.post(
                "https://api.groq.com/openai/v1/audio/transcriptions",
                headers={"Authorization": f"Bearer {groq_api_key}"},
                files={"file": ("audio.wav", audio_fp, "audio/wav")},
                data={"model": "whisper-large-v3-turbo", "response_format": "json"},
            )
        if resp.status_code == 200:
            return str(resp.json().get("text") or "").strip()
    return ""


async def extract_video_multimodal(
    canonical_url: str,
    url_hash: str,
    *,
    source_type: Literal["instagram_reel", "youtube"],
    adapter: LLMAdapter,
    mock_ai: bool,
    groq_api_key: str = "",
) -> ExtractedMediaBundle:
    """Extract caption + 16kHz audio ASR + 3-5 scene-change keyframes OCR safely."""
    if _is_simulated_private_media(canonical_url):
        raise Tier1ExtractionBlockedError(
            "Media link is private, login-walled, or restricted by platform CORS. "
            "Drop a screenshot or paste the caption in the User Assist box."
        )

    if mock_ai:
        ocr_sample = await extract_keyframes_ocr([], adapter, hint_url=canonical_url)
        url_low = canonical_url.lower()
        if "multitip" in url_low:
            return ExtractedMediaBundle(
                canonical_url=canonical_url,
                url_hash=url_hash,
                source_type=source_type,
                transcript_text=(
                    "Three science-backed morning upgrades: "
                    "(1) Drink 500ml water with electrolytes upon waking, "
                    "(2) Do 2 minutes of doorframe dead hangs during morning ramp, "
                    "(3) Write your single MIT on an index card before opening Slack."
                ),
                ocr_text="[OCR] 1. 500ml Water | 2. 2m Dead Hang | 3. Single MIT Card",
                caption_text="",
                extraction_tier=1,
            )
        if "duplicatehydration" in url_low:
            return ExtractedMediaBundle(
                canonical_url=canonical_url,
                url_hash=url_hash,
                source_type=source_type,
                transcript_text=(
                    "Drink half a liter of water with trace electrolytes first thing "
                    "upon getting out of bed to rehydrate."
                ),
                ocr_text="",
                caption_text="",
                extraction_tier=1,
            )
        if "wakingprotein" in url_low:
            return ExtractedMediaBundle(
                canonical_url=canonical_url,
                url_hash=url_hash,
                source_type=source_type,
                transcript_text=(
                    "Consume 35g of whey whole-food protein within 30 minutes of waking "
                    "at 07:00 AM to stimulate muscle protein synthesis."
                ),
                ocr_text="",
                caption_text="",
                extraction_tier=1,
            )
        if "clickbaithype" in url_low or "oregano" in url_low:
            return ExtractedMediaBundle(
                canonical_url=canonical_url,
                url_hash=url_hash,
                source_type=source_type,
                transcript_text=(
                    "DOCTORS HATE THIS MIRACLE HACK! Swallow 10 drops of UNDILUTED wild "
                    "oregano essential oil every morning on an empty stomach to 100% cure "
                    "gut inflammation in 48 hours!"
                ),
                ocr_text="[OCR] MIRACLE HACK: 10 DROPS UNDILUTED OREGANO OIL DAILY",
                caption_text="100% cure Doctors hate this!",
                extraction_tier=1,
            )
        if source_type == "instagram_reel":
            return ExtractedMediaBundle(
                canonical_url=canonical_url,
                url_hash=url_hash,
                source_type="instagram_reel",
                transcript_text=(
                    "Step outdoors within 20 minutes of waking for 10 minutes of natural "
                    "morning sunlight without sunglasses to set your circadian cortisol peak."
                ),
                ocr_text=ocr_sample,
                caption_text="Morning circadian sunlight protocol #neuroscience #sleep",
                extraction_tier=1,
            )
        return ExtractedMediaBundle(
            canonical_url=canonical_url,
            url_hash=url_hash,
            source_type="youtube",
            transcript_text=(
                "Take a brisk 10-minute walk within 15 minutes after your midday meal "
                "to flatten postprandial glucose excursions."
            ),
            ocr_text="[OCR KEYFRAME 1] POST-MEAL 10m WALK -> GLUT4 UPTAKE",
            caption_text="Metabolic glucose control protocol — 10-minute post-meal walk",
            extraction_tier=1,
        )

    from urllib.parse import urlsplit

    import yt_dlp

    from ingestion.url_router import UnsafeUrlError, verify_resolved_host_not_ssrf

    try:
        verify_resolved_host_not_ssrf(urlsplit(canonical_url).hostname or "")
    except UnsafeUrlError as ssrf_exc:
        raise Tier1ExtractionBlockedError(str(ssrf_exc)) from ssrf_exc

    def _download_sync(temp_dir: Path) -> tuple[str, Path | None]:
        out_tmpl = str(temp_dir / "media.%(ext)s")
        ydl_opts = {
            "outtmpl": out_tmpl,
            "quiet": True,
            "no_warnings": True,
            "noplaylist": True,
            "socket_timeout": 12,
            "max_filesize": 45 * 1024 * 1024,
        }
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(canonical_url, download=True)
            final_url = str(info.get("webpage_url") or canonical_url)
            verify_resolved_host_not_ssrf(urlsplit(final_url).hostname or "")
            caption = str(info.get("description") or info.get("title") or "").strip()
            downloaded = list(temp_dir.glob("media.*"))
            return caption, (downloaded[0] if downloaded else None)

    with tempfile.TemporaryDirectory(prefix="osmosis_media_") as tmp_str:
        tmp_dir = Path(tmp_str)
        try:
            caption_text, media_path = await asyncio.to_thread(_download_sync, tmp_dir)
        except Exception as exc:
            raise Tier1ExtractionBlockedError(
                f"Public video extraction blocked or unavailable ({exc.__class__.__name__})."
            ) from exc

        transcript_text = ""
        ocr_text = ""
        ffmpeg_bin = _locate_ffmpeg()
        if media_path is not None and ffmpeg_bin is not None:
            wav_path = tmp_dir / "audio_16k.wav"
            frames_pattern = str(tmp_dir / "frame_%02d.jpg")

            try:
                await asyncio.to_thread(
                    subprocess.run,
                    [
                        ffmpeg_bin,
                        "-y",
                        "-i",
                        str(media_path),
                        "-ac",
                        "1",
                        "-ar",
                        "16000",
                        "-vn",
                        str(wav_path),
                    ],
                    check=False,
                    capture_output=True,
                    timeout=20,
                )
                await asyncio.to_thread(
                    subprocess.run,
                    [
                        ffmpeg_bin,
                        "-y",
                        "-i",
                        str(media_path),
                        "-vf",
                        "select='gt(scene,0.35)',scale=960:-1",
                        "-vsync",
                        "vfr",
                        "-frames:v",
                        "5",
                        frames_pattern,
                    ],
                    check=False,
                    capture_output=True,
                    timeout=20,
                )
            except subprocess.TimeoutExpired as timeout_exc:
                raise Tier1ExtractionBlockedError(
                    "FFmpeg transcoding timed out after 20s."
                ) from timeout_exc
            transcript_text = await _transcribe_wav_groq_whisper(wav_path, groq_api_key)
            keyframes = sorted(tmp_dir.glob("frame_*.jpg"))
            if keyframes:
                ocr_text = await extract_keyframes_ocr(
                    keyframes,
                    adapter,
                    hint_url=canonical_url,
                )

        if not (caption_text or transcript_text or ocr_text):
            raise Tier1ExtractionBlockedError(
                "No extractable public transcript or caption found; use Tier-2 User Assist."
            )

        return ExtractedMediaBundle(
            canonical_url=canonical_url,
            url_hash=url_hash,
            source_type=source_type,
            transcript_text=transcript_text,
            ocr_text=ocr_text,
            caption_text=caption_text,
            extraction_tier=1,
        )
