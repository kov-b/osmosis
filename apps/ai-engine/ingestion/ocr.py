"""Keyframe Vision OCR extractor powered by Gemini 4 Carbon via LLMAdapter."""

import base64
from pathlib import Path

from llm.adapter import LLMAdapter, LLMRequest


async def extract_keyframes_ocr(
    keyframe_paths: list[Path],
    adapter: LLMAdapter,
    *,
    hint_url: str = "",
) -> str:
    """Encode up to 5 scene-change JPEG keyframes and run Gemini 4 Carbon Vision OCR."""
    bounded_paths = keyframe_paths[:5]
    encoded_frames = tuple(
        base64.b64encode(frame_path.read_bytes()).decode("ascii")
        for frame_path in bounded_paths
        if frame_path.is_file()
    )

    request = LLMRequest(
        task_name="vision_keyframe_ocr",
        system_prompt=(
            "Extract verbatim all visible on-screen text overlays, protocol steps, "
            "dosages, and timing cues from these video keyframes. Do not invent text."
        ),
        user_prompt=f"Transcribe on-screen protocol overlays for video source {hint_url}.",
        image_b64_jpegs=encoded_frames,
        temperature=0.0,
        max_tokens=768,
    )
    response = await adapter.complete(request)
    if response.mock:
        return (
            "[OCR KEYFRAME 1] 10 MIN MORNING OUTDOOR SUNLIGHT\n"
            "[OCR KEYFRAME 2] Skip sunglasses within 20m of waking to anchor circadian rhythm."
        )
    if response.fallback_used:
        return ""
    return response.content.strip()
