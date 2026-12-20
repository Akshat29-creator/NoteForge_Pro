"""Disabled-by-default stub for local faster-whisper lecture audio transcription."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def is_faster_whisper_installed() -> bool:
    try:
        import importlib.util

        return importlib.util.find_spec("faster_whisper") is not None
    except Exception:
        return False


def transcribe_audio_stub(audio_path: Path, *, enabled: bool = False) -> dict[str, Any]:
    if not enabled:
        return {
            "ok": False,
            "message": "Audio transcription (faster-whisper) is disabled by default. Enable it in Settings once installed.",
        }
    if not is_faster_whisper_installed():
        return {
            "ok": False,
            "message": "faster-whisper is not installed in the 'noteforge' Conda env. Install it manually (`pip install faster-whisper`) if you want local lecture audio transcription.",
        }
    return {"ok": False, "message": "faster-whisper hook ready — plug model size in Settings."}
