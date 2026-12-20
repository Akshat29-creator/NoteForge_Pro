"""Versioned Prompt Registry loading prompts/_core, prompts/stages, prompts/cs, and prompts/ with YAML front matter + Jinja2."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import jinja2
import yaml

from backend.config import PROMPTS_DIR


@dataclass
class PromptTemplate:
    id: str
    version: str
    stage: str
    body: str
    path: Path
    sampling_profile: str = "write"
    output_schema: str | None = None
    required_vars: list[str] = field(default_factory=list)
    token_budget: int = 800
    extra: dict[str, Any] = field(default_factory=dict)

    def render(self, variables: dict[str, Any] | None = None) -> str:
        ctx = variables or {}
        missing = [v for v in self.required_vars if v not in ctx]
        if missing:
            raise ValueError(f"Prompt '{self.id}' v{self.version} missing required vars: {missing}")
        env = jinja2.Environment(undefined=jinja2.Undefined, autoescape=False)
        return env.from_string(self.body).render(**ctx).strip()

    def trace(self) -> dict[str, str]:
        return {"id": self.id, "version": self.version, "stage": self.stage}


def _parse_prompt_md(path: Path) -> PromptTemplate:
    raw = path.read_text(encoding="utf-8", errors="replace")
    meta: dict[str, Any] = {}
    body = raw.strip()
    if raw.startswith("---"):
        parts = raw.split("---", 2)
        if len(parts) == 3:
            try:
                loaded = yaml.safe_load(parts[1])
                if isinstance(loaded, dict):
                    meta = loaded
            except Exception:
                meta = {}
            body = parts[2].strip()
    rel_parent = path.parent.name
    default_stage = "mode" if rel_parent == "cs" else rel_parent.lstrip("_") if rel_parent in {"_core", "stages"} else "mode"
    return PromptTemplate(
        id=str(meta.get("id") or path.stem),
        version=str(meta.get("version") or "1.0.0"),
        stage=str(meta.get("stage") or default_stage),
        body=body,
        path=path,
        sampling_profile=str(meta.get("sampling_profile") or "write"),
        output_schema=str(meta["output_schema"]) if meta.get("output_schema") else None,
        required_vars=[str(x) for x in (meta.get("required_vars") or [])],
        token_budget=int(meta.get("token_budget") or 800),
        extra={k: v for k, v in meta.items() if k not in {"id", "version", "stage", "sampling_profile", "output_schema", "required_vars", "token_budget"}},
    )


class PromptRegistry:
    """In-memory versioned prompt catalog with live reload."""

    def __init__(self, prompts_dir: Path | None = None) -> None:
        self.prompts_dir = prompts_dir or PROMPTS_DIR
        self._templates: dict[str, PromptTemplate] = {}
        self.reload()

    def reload(self) -> None:
        loaded: dict[str, PromptTemplate] = {}
        for sub in ("_core", "stages", "cs", ""):
            folder = (self.prompts_dir / sub) if sub else self.prompts_dir
            if not folder.is_dir():
                continue
            for fp in sorted(folder.glob("*.md")):
                tpl = _parse_prompt_md(fp)
                loaded[tpl.id] = tpl
        self._templates = loaded

    def get(self, prompt_id: str) -> PromptTemplate:
        if prompt_id in self._templates:
            return self._templates[prompt_id]
        # Convenience aliases (e.g. "dsa" -> "cs_dsa")
        alt = f"cs_{prompt_id}"
        if alt in self._templates:
            return self._templates[alt]
        raise KeyError(f"Prompt '{prompt_id}' not found in registry.")

    def get_optional(self, prompt_id: str | None) -> PromptTemplate | None:
        if not prompt_id:
            return None
        try:
            return self.get(prompt_id)
        except KeyError:
            return None

    def list_all(self) -> list[dict[str, Any]]:
        return [
            {
                "id": t.id,
                "version": t.version,
                "stage": t.stage,
                "sampling_profile": t.sampling_profile,
                "output_schema": t.output_schema,
                "required_vars": t.required_vars,
                "token_budget": t.token_budget,
                "path": str(t.path),
            }
            for t in self._templates.values()
        ]


default_registry = PromptRegistry()
