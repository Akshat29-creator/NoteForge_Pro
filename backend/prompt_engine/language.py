"""Offline language & script detection (`lingua-py` + Devanagari/Hinglish heuristics) and Style Profile builder."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml

from backend.config import CONFIG_DIR

STYLE_RULES_PATH = CONFIG_DIR / "style_rules.yaml"

_HINGLISH_MARKERS = frozenset({
    "hai", "hain", "kya", "kaise", "kyun", "matlab", "samjho", "yaani", "jab", "tab",
    "agar", "toh", "aur", "nahi", "nahin", "hota", "hoti", "karna", "karte", "isme",
    "usme", "yahan", "wahan", "bohot", "bahut", "wala", "wali", "liye", "se", "ko",
})

_DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")
_DETECTOR: Any = None


def _get_detector():
    global _DETECTOR
    if _DETECTOR is None:
        try:
            from lingua import Language, LanguageDetectorBuilder

            _DETECTOR = LanguageDetectorBuilder.from_languages(
                Language.ENGLISH,
                Language.HINDI,
            ).build()
        except Exception:
            _DETECTOR = False
    return _DETECTOR if _DETECTOR is not False else None


def load_style_rules(path: Path | None = None) -> dict[str, Any]:
    fp = path or STYLE_RULES_PATH
    if not fp.is_file():
        return {}
    return yaml.safe_load(fp.read_text(encoding="utf-8")) or {}


def detect_language_and_script(text: str) -> dict[str, str]:
    """Detect English, Hindi (Devanagari), or Hinglish (Roman script) completely offline."""
    sample = (text or "").strip()
    if not sample:
        return {"code": "en", "script": "Latin", "label": "English"}
    dev_count = len(_DEVANAGARI_RE.findall(sample))
    alpha_count = len(re.findall(r"[A-Za-z]", sample))
    if dev_count >= 5 and dev_count >= alpha_count * 0.12:
        return {"code": "hi", "script": "Devanagari", "label": "Hindi (Devanagari)"}

    words = [w.lower() for w in re.findall(r"[A-Za-z]+", sample[:2500])]
    hing_hits = sum(1 for w in words if w in _HINGLISH_MARKERS)
    if len(words) >= 8 and hing_hits / len(words) >= 0.08:
        return {"code": "hinglish", "script": "Latin", "label": "Hinglish (Roman)"}

    det = _get_detector()
    if det is not None and len(sample) >= 24:
        try:
            lang = det.detect_language_of(sample[:2000])
            if lang and lang.name == "HINDI":
                return {"code": "hi", "script": "Devanagari", "label": "Hindi (Devanagari)"}
        except Exception:
            pass
    return {"code": "en", "script": "Latin", "label": "English"}


def resolve_output_language(requested: str | None, input_text: str) -> str:
    req = (requested or "match").strip().lower()
    if req in {"en", "english"}:
        return "en"
    if req in {"hi", "hindi"}:
        return "hi"
    if req in {"hinglish", "hi-latn"}:
        return "hinglish"
    return detect_language_and_script(input_text)["code"]


def build_style_block(
    *,
    tone: str = "concise",
    reading_level: str = "intermediate",
    density: str = "standard",
    include_analogies: bool = False,
    rules: dict[str, Any] | None = None,
) -> str:
    r = rules if rules is not None else load_style_rules()
    tone_txt = (r.get("tone_blocks") or {}).get(tone.lower(), "Use tight, plain phrasing with active voice.")
    lvl_txt = (r.get("level_blocks") or {}).get(reading_level.lower(), "Assume basic CS fundamentals.")
    dens_txt = (r.get("density_blocks") or {}).get(density.lower(), "Balanced depth grounded in facts.")
    analogy_txt = (
        "Include one brief concrete analogy when helpful (never fabricate facts)."
        if include_analogies
        else "Skip analogies unless they appear directly in SOURCE FACTS."
    )
    return (
        "STYLE PROFILE\n"
        f"- Tone ({tone}): {tone_txt}\n"
        f"- Reading level ({reading_level}): {lvl_txt}\n"
        f"- Density ({density}): {dens_txt}\n"
        f"- Analogies: {analogy_txt}"
    )
