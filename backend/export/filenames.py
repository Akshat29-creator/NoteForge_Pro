"""Clean, Windows-safe, real-title filenames & RFC 5987 Content-Disposition headers for NoteForge Pro exports."""

from __future__ import annotations

import re
import unicodedata
from urllib.parse import quote

_ILLEGAL_WIN_RE = re.compile(r'[<>:"/\\|?*\x00-\x1f]+')
_RESERVED_WIN = {
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}


def safe_real_filename(title: str, ext: str = ".pdf", fallback: str = "NoteForge Notes") -> str:
    """Turn a document/PDF title into a readable, Windows-safe filename preserving spaces & real name."""
    raw = re.sub(r"[`*_#]+", "", str(title or "")).strip()
    raw = _ILLEGAL_WIN_RE.sub(" - ", raw)
    raw = re.sub(r"\s+", " ", raw).strip(" .-_")
    # Avoid duplicating extension if title already ends with it
    if ext and raw.lower().endswith(ext.lower()):
        raw = raw[: -len(ext)].strip(" .-_")
    if not raw or raw.upper() in _RESERVED_WIN:
        raw = fallback
    raw = raw[:96].rstrip(" .-_") or fallback
    return f"{raw}{ext}" if ext else raw


def content_disposition_header(disposition: str, filename: str) -> str:
    """RFC 5987 Content-Disposition preserving exact UTF-8 real filenames safely in Chrome/Edge/Firefox."""
    ascii_fallback = (
        unicodedata.normalize("NFKD", filename)
        .encode("ascii", "ignore")
        .decode("ascii")
        .replace('"', "'")
        .strip()
    )
    if not ascii_fallback or not ascii_fallback.endswith(filename[filename.rfind(".") :] if "." in filename else ""):
        ext = filename[filename.rfind(".") :] if "." in filename else ""
        ascii_fallback = f"document{ext}"
    encoded = quote(filename, safe="")
    return f'{disposition}; filename="{ascii_fallback}"; filename*=UTF-8\'\'{encoded}'


def extract_doc_title(markdown_text: str, fallback: str = "NoteForge Notes") -> str:
    """Extract the real H1 title from Markdown if present, else fallback."""
    m = re.search(r"^#\s+(.+)$", markdown_text or "", flags=re.MULTILINE)
    if m:
        t = re.sub(r"[`*_]+", "", m.group(1)).strip()
        if t:
            return t[:140]
    return (fallback or "NoteForge Notes")[:140]
