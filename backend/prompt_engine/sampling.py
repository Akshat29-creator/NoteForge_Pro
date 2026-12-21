"""Per-stage sampling profile loader (`config/sampling.yaml`), anti-loop guardrails, and best-of-3 scorer."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml

from backend.config import CONFIG_DIR

SAMPLING_YAML_PATH = CONFIG_DIR / "sampling.yaml"


def load_sampling_config(path: Path | None = None) -> dict[str, Any]:
    fp = path or SAMPLING_YAML_PATH
    if not fp.is_file():
        return {}
    return yaml.safe_load(fp.read_text(encoding="utf-8")) or {}


def resolve_stage_options(
    stage: str,
    *,
    num_ctx: int = 8192,
    speed_preset: str = "balanced",
    presence_penalty_override: float | None = None,
    config: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], bool, dict[str, Any]]:
    """Return (ollama_options, think_flag, profile_meta). Never allows temp <= 0.3 for free-text writing."""
    cfg = config if config is not None else load_sampling_config()
    profiles = cfg.get("profiles") or {}
    prof = dict(profiles.get(stage) or profiles.get("write") or {})
    min_temp = float(cfg.get("min_writing_temperature", 0.35))

    temp = float(prof.get("temperature", 0.7))
    if stage in {"write", "repair", "tldr"} and temp <= 0.3:
        temp = min_temp

    pp = float(presence_penalty_override) if presence_penalty_override is not None else float(prof.get("presence_penalty", 1.2))
    preset_cfg = (cfg.get("speed_presets") or {}).get(speed_preset.lower(), {})
    think = bool(prof.get("think", False))
    if prof.get("think_in_thorough") and bool(preset_cfg.get("think_plan_critique", False)):
        think = True

    opts = {
        "num_ctx": max(2048, min(16384, int(num_ctx))),
        "temperature": round(temp, 3),
        "top_p": round(float(prof.get("top_p", 0.8)), 3),
        "top_k": int(prof.get("top_k", 20)),
        "presence_penalty": round(pp, 3),
    }
    return opts, think, prof


def score_tldr_candidate(
    title: str,
    tldr: str,
    *,
    main_term: str,
    key_terms: list[str],
    banned_phrases: list[str],
) -> tuple[float, dict[str, float]]:
    """Deterministic best-of-3 scorer: length window, no banned phrases, main term included, fact coverage."""
    t_clean = (title or "").strip()
    s_clean = (tldr or "").strip()
    low = s_clean.lower()
    wc = len(s_clean.split())

    length_score = 1.0 if 40 <= wc <= 70 else max(0.0, 1.0 - min(abs(wc - 40), abs(wc - 70)) / 35.0)
    title_score = 1.0 if (1 <= len(t_clean.split()) <= 8 and not t_clean.endswith(".")) else 0.3
    banned_hits = sum(1 for bp in banned_phrases if bp.lower() in low)
    banned_score = 1.0 if banned_hits == 0 else max(0.0, 1.0 - 0.5 * banned_hits)
    main_hit = 1.0 if (main_term and main_term.lower() in low) else 0.0
    if key_terms:
        cov = sum(1 for kt in key_terms[:8] if kt.lower() in low) / min(len(key_terms), 8)
    else:
        cov = 0.5
    no_punct_spam = 1.0 if ("!" not in s_clean and not re.search(r"[\U0001F300-\U0001FAFF]", s_clean)) else 0.2

    total = round(
        0.25 * length_score
        + 0.15 * title_score
        + 0.20 * banned_score
        + 0.15 * main_hit
        + 0.15 * cov
        + 0.10 * no_punct_spam,
        4,
    )
    return total, {
        "length": round(length_score, 2),
        "title": round(title_score, 2),
        "no_banned": round(banned_score, 2),
        "main_term": round(main_hit, 2),
        "coverage": round(cov, 2),
        "clean_style": round(no_punct_spam, 2),
    }


def pick_best_tldr(
    candidates: list[dict[str, str]],
    *,
    main_term: str,
    key_terms: list[str],
    banned_phrases: list[str],
) -> dict[str, Any]:
    best: dict[str, Any] = {"title": main_term or "Study Notes", "tldr": "", "score": -1.0, "breakdown": {}}
    for cand in candidates:
        sc, bd = score_tldr_candidate(
            cand.get("title", ""),
            cand.get("tldr", ""),
            main_term=main_term,
            key_terms=key_terms,
            banned_phrases=banned_phrases,
        )
        if sc > best["score"]:
            best = {"title": cand.get("title", "").strip(), "tldr": cand.get("tldr", "").strip(), "score": sc, "breakdown": bd}
    return best
