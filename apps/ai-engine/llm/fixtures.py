"""Deterministic offline fixtures for MOCK_AI=true mode (ADR-001)."""

import hashlib
import json


def build_fixture_id(task_name: str, prompt_payload: str) -> str:
    """Compute a stable 12-character SHA-256 fixture identifier."""
    digest = hashlib.sha256(f"{task_name}::{prompt_payload}".encode()).hexdigest()
    return f"fix_{digest[:12]}"


def render_mock_completion(task_name: str, prompt_payload: str) -> tuple[str, str]:
    """Return deterministic JSON payload and fixture ID without network calls."""
    fixture_id = build_fixture_id(task_name=task_name, prompt_payload=prompt_payload)
    payload = {
        "schema_version": "0.1.0-preprod",
        "mock": True,
        "fixture_id": fixture_id,
        "task_name": task_name,
        "status": "deterministic_mock_ok",
        "hitl_interrupt_required": True,
    }
    return json.dumps(payload, sort_keys=True), fixture_id
