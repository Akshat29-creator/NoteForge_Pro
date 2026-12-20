"""Deterministic image anchor placement into Markdown sections (never after last section)."""

from __future__ import annotations

import re
from typing import Any


def _split_h2_sections(md_text: str) -> list[dict[str, Any]]:
    parts = re.split(r"(?=^##\s+)", md_text or "", flags=re.MULTILINE)
    out: list[dict[str, Any]] = []
    for idx, part in enumerate(parts):
        m = re.match(r"^##\s+(.+)$", part, flags=re.MULTILINE)
        out.append({
            "index": idx,
            "is_h2": bool(m),
            "title": m.group(1).strip() if m else "",
            "body": part,
        })
    return out


def _insert_after_first_paragraph(section_md: str, image_tag: str) -> str:
    """Insert image tag right after section heading + first prose paragraph."""
    lines = section_md.split("\n")
    if not lines:
        return section_md + "\n\n" + image_tag + "\n"
    # Find end of first non-empty prose paragraph after H2
    i = 1
    while i < len(lines) and not lines[i].strip():
        i += 1
    # If immediately hit a fence/table/callout, place right after heading instead of splitting block
    if i < len(lines) and lines[i].strip().startswith(("```", ":::", "|", "$$", "![[img:")):
        return "\n".join(lines[:i]) + "\n\n" + image_tag + "\n\n" + "\n".join(lines[i:])
    while i < len(lines) and lines[i].strip():
        i += 1
    head = "\n".join(lines[:i]).rstrip()
    tail = "\n".join(lines[i:]).lstrip("\n")
    if tail:
        return f"{head}\n\n{image_tag}\n\n{tail}"
    return f"{head}\n\n{image_tag}\n"


def format_image_tag(
    *,
    filename: str,
    caption: str,
    alt_text: str | None = None,
    size_class: str = "md",
    size_pct: int = 60,
    align: str = "center",
    slot_id: str = "",
    section_title: str = "",
) -> str:
    safe_cap = (caption or "").replace("|", " ").replace("]", "").strip()
    safe_alt = (alt_text or safe_cap).replace("|", " ").replace("]", "").strip()
    parts = [f"img:{filename}", safe_cap, f"size={size_class}", f"width={size_pct}", f"align={align}"]
    if safe_alt:
        parts.append(f"alt={safe_alt}")
    if slot_id:
        parts.append(f"slot={slot_id}")
    if section_title:
        parts.append(f"section={section_title.replace('|', ' ')}")
    return "![[" + "|".join(parts) + "]]"


def place_images_in_sections(
    md_text: str,
    placed_slots: list[dict[str, Any]],
    *,
    forbidden_keywords: list[str] | None = None,
) -> tuple[str, list[dict[str, Any]]]:
    """Deterministically anchor each accepted slot into its matching section (never after last section)."""
    forbidden = [k.lower() for k in (forbidden_keywords or [
        "quick revision", "interview", "practice", "glossary",
        "capacity", "data model", "schema", "requirement", "assumption",
    ])]
    # First remove any stray [[gen-img:...]] placeholders so none leak
    cleaned = re.sub(r"\[\[gen-img:[^\]]+\]\]", "", md_text or "")
    sections = _split_h2_sections(cleaned)
    h2_indices = [s["index"] for s in sections if s["is_h2"]]
    last_h2_idx = h2_indices[-1] if len(h2_indices) > 1 else None
    report: list[dict[str, Any]] = []

    for slot in placed_slots:
        fname = str(slot.get("filename") or "")
        if not fname:
            continue
        want_title = str(slot.get("section_title") or "").strip().lower()
        target_sec = None
        for sec in sections:
            if not sec["is_h2"]:
                continue
            if last_h2_idx is not None and sec["index"] == last_h2_idx:
                continue
            st_l = sec["title"].lower()
            if any(fk in st_l for fk in forbidden):
                continue
            if want_title and (want_title in st_l or st_l in want_title):
                target_sec = sec
                break
        if target_sec is None:
            # Never fall back to unrelated or forbidden or last section — skip honestly!
            report.append({"slot_id": slot.get("id"), "placed": False, "reason": "no_valid_section_anchor"})
            continue

        tag = format_image_tag(
            filename=fname,
            caption=str(slot.get("caption") or ""),
            alt_text=str(slot.get("alt_text") or slot.get("caption") or ""),
            size_class=str(slot.get("size_class") or "md"),
            size_pct=int(slot.get("size_pct") or 60),
            align=str(slot.get("align") or "center"),
            slot_id=str(slot.get("id") or ""),
            section_title=target_sec["title"],
        )
        target_sec["body"] = _insert_after_first_paragraph(target_sec["body"], tag)
        report.append({"slot_id": slot.get("id"), "placed": True, "section_title": target_sec["title"]})

    rebuilt = "".join(s["body"] for s in sections)
    return re.sub(r"\n{3,}", "\n\n", rebuilt).strip() + "\n", report
