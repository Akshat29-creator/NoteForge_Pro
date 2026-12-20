"""Loads predefined core & CS prompt templates from /prompts/*.md and /prompts/cs/*.md."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from backend.config import PROMPTS_DIR


def _parse_prompt_file(path: Path) -> dict[str, Any] | None:
    raw = path.read_text(encoding="utf-8", errors="replace")
    meta: dict[str, Any] = {
        "id": path.stem,
        "name": path.stem.replace("_", " ").title(),
        "category": "Computer Science" if path.parent.name == "cs" else "Core",
        "description": "",
        "default_theme": "modern_gradient",
        "default_layout": "flowing",
        "starter_prompt": "",
        "path": str(path),
    }
    body = raw.strip()
    if raw.startswith("---"):
        parts = raw.split("---", 2)
        if len(parts) == 3:
            try:
                front = yaml.safe_load(parts[1]) or {}
                if isinstance(front, dict):
                    meta.update(front)
            except Exception:
                pass
            body = parts[2].strip()
    meta["system_prompt"] = body
    return meta


def list_prompts() -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    for folder in (PROMPTS_DIR, PROMPTS_DIR / "cs"):
        if not folder.exists():
            continue
        for md_file in sorted(folder.glob("*.md")):
            item = _parse_prompt_file(md_file)
            if item:
                results.append(item)
    return results


def get_prompt_by_id(prompt_id: str | None) -> dict[str, Any] | None:
    if not prompt_id:
        return None
    for item in list_prompts():
        if item["id"] == prompt_id:
            return item
    return None
