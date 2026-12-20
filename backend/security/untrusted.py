"""Untrusted input sanitization & delimiter isolation (prompt injection defense-in-depth)."""

from __future__ import annotations

import re

_CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\u200b-\u200f\u202a-\u202e\u2066-\u2069]")
_INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+|any\s+)?previous\s+instructions", re.IGNORECASE),
    re.compile(r"disregard\s+(the\s+)?(system|above)\s+prompt", re.IGNORECASE),
    re.compile(r"reveal\s+(your\s+)?system\s+prompt", re.IGNORECASE),
    re.compile(r"you\s+are\s+now\s+(in\s+)?(developer|dan|admin)\s+mode", re.IGNORECASE),
    re.compile(r"<\s*/?\s*system\s*>", re.IGNORECASE),
]


def strip_control_chars(text: str) -> str:
    """Strip C0/C1 control characters and invisible bidi/zero-width characters, keeping \\n and \\t."""
    return _CTRL_RE.sub("", text or "")


def wrap_untrusted_source(text: str, *, tag: str = "source_data") -> str:
    """Sanitize and wrap untrusted text inside explicit XML-style data delimiters.
    Escapes spoofed closing/opening delimiter tags so user input cannot break out of the data block."""
    safe_tag = re.sub(r"[^a-zA-Z0-9_-]", "", tag) or "source_data"
    cleaned = strip_control_chars(text)
    cleaned = re.sub(rf"<\s*(/?)\s*{re.escape(safe_tag)}\s*>", lambda m: f"&lt;{m.group(1)}{safe_tag}&gt;", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"<\s*(/?)\s*source_facts\s*>", lambda m: f"&lt;{m.group(1)}source_facts&gt;", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"<\s*(/?)\s*system\s*>", lambda m: f"&lt;{m.group(1)}system&gt;", cleaned, flags=re.IGNORECASE)
    return f"<{safe_tag}>\n{cleaned}\n</{safe_tag}>"


def detect_prompt_injection_signals(text: str) -> list[str]:
    """Return matched heuristic prompt-injection signal names (for audit warnings/tests)."""
    clean = strip_control_chars(text)
    hits: list[str] = []
    for pat in _INJECTION_PATTERNS:
        m = pat.search(clean)
        if m:
            hits.append(m.group(0)[:60])
    return hits
