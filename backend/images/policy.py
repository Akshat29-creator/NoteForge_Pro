"""Deterministic AI image eligibility policy, budget calculation, slot planning & anchor validation."""

from __future__ import annotations

import math
import re
from pathlib import Path
from typing import Any

import yaml

from backend.config import CONFIG_DIR

IMAGE_POLICY_PATH = CONFIG_DIR / "image_policy.yaml"


def load_image_policy(path: Path | None = None) -> dict[str, Any]:
    cfg_path = path or IMAGE_POLICY_PATH
    with cfg_path.open("r", encoding="utf-8") as fh:
        return yaml.safe_load(fh) or {}


def normalize_image_mode(mode: str | None, policy: dict[str, Any] | None = None) -> str:
    pol = policy or load_image_policy()
    valid = {str(k).lower() for k in (pol.get("modes") or {}).keys()}
    m = (mode or "").strip().lower().replace(" ", "_").replace("-", "_")
    if m == "false":
        m = "off"
    if m in valid:
        return m
    return str(pol.get("default_mode") or "balanced")


def compute_image_budget(
    *,
    image_mode: str | None = None,
    target_pages: int = 4,
    layout: str = "flowing",
    user_cap: int | None = None,
    explicit_override: bool = False,
    policy: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Deterministic budget: max_images = min(user_cap, floor(target_pages / 3))."""
    pol = policy or load_image_policy()
    mode = normalize_image_mode(image_mode, pol)
    m_cfg = (pol.get("modes") or {}).get(mode, {})
    zero_layouts = set(pol.get("zero_image_layouts") or [])
    pages_per_img = max(1, int((pol.get("budget") or {}).get("pages_per_image", 3)))

    if mode == "off":
        return {"mode": mode, "allow_cover": False, "max_body_images": 0, "reason": "Image mode is Off."}
    if mode == "cover_only":
        return {"mode": mode, "allow_cover": True, "max_body_images": 0, "reason": "Cover only mode."}
    if layout in zero_layouts and not explicit_override:
        return {
            "mode": mode,
            "allow_cover": False,
            "max_body_images": 0,
            "reason": f"Layout '{layout}' suppresses body images unless explicitly requested.",
        }

    mode_cap = int(m_cfg.get("user_cap", 4))
    eff_cap = min(mode_cap, max(0, int(user_cap))) if user_cap is not None else mode_cap
    page_budget = max(0, int(math.floor(max(1, target_pages) / pages_per_img)))
    max_body = min(eff_cap, page_budget)
    # 3-4 page document gets at most 1 body illustration (plus optional cover)
    if 3 <= target_pages <= 4 and eff_cap >= 1:
        max_body = min(max_body, 1)
    reason = (
        f"{max_body} illustration(s) planned (min(cap={eff_cap}, floor({target_pages}/{pages_per_img})={page_budget}))"
        if max_body > 0
        else f"0 body illustrations budgeted for {target_pages} page(s)."
    )
    return {
        "mode": mode,
        "allow_cover": bool(m_cfg.get("allow_cover", True)),
        "max_body_images": max_body,
        "reason": reason,
    }


def is_section_eligible(
    *,
    title: str,
    elements: list[str] | None = None,
    section_text: str = "",
    has_user_image: bool = False,
    policy: dict[str, Any] | None = None,
) -> tuple[bool, str]:
    """Check whether a section may receive a generated AI body illustration."""
    pol = policy or load_image_policy()
    if has_user_image:
        return False, "user_uploaded_image_priority"

    t_low = (title or "").strip().lower()
    for kw in pol.get("forbidden_section_keywords") or []:
        if kw.lower() in t_low:
            return False, f"forbidden_section:{kw}"

    disq = set(e.lower() for e in (pol.get("disqualifying_section_elements") or []))
    for el in elements or []:
        el_l = str(el).lower().strip()
        if el_l in disq:
            return False, f"technical_element:{el_l}"

    # Check body density: code blocks / markdown tables / display math make a section non-eligible
    if section_text:
        if "```sql" in section_text.lower() or "```python" in section_text.lower() or "```cpp" in section_text.lower():
            return False, "code_heavy_section"
        table_lines = len(re.findall(r"^\s*\|.+\|\s*$", section_text, flags=re.MULTILINE))
        if table_lines >= 4:
            return False, "table_heavy_section"
        if len(re.findall(r"\$\$[\s\S]+?\$\$", section_text)) >= 2:
            return False, "math_heavy_section"

    return True, "eligible"


def _extract_visual_concept(section: dict[str, Any]) -> tuple[str, str] | tuple[None, None]:
    """Determine (purpose, concept) strictly from section metadata/facts — returns (None, None) if abstract."""
    explicit_purpose = str(section.get("image_purpose") or "").strip().lower()
    explicit_concept = str(section.get("image_concept") or "").strip()
    if explicit_purpose in {"analogy", "opener"} and explicit_concept and len(explicit_concept.split()) >= 4:
        return explicit_purpose, explicit_concept[:260]

    title_l = str(section.get("title") or "").lower()
    blob = f"{section.get('title', '')} {section.get('goal', '')} {section.get('text', '')}".lower()

    # Built-in concrete physical metaphors only when the concept explicitly appears in section facts/topic
    analogy_rules: list[tuple[tuple[str, ...], str]] = [
        (("latency", "throughput"), "One fast sports car on a narrow lane beside a wide multi-lane highway carrying slow cargo trucks"),
        (("load balanc", "traffic rout"), "A calm traffic conductor directing glowing parcels evenly into several parallel workshop lanes"),
        (("cache", "hot data"), "A small wooden desk tray holding frequently read books beside a tall distant library shelf"),
        (("queue", "backpressure", "batch"), "A neatly curved brass conveyor belt feeding evenly spaced parcels into a calm packing station"),
        (("rate limit", "token bucket"), "A clear glass funnel filled with smooth ceramic tokens releasing steady drops through a brass valve"),
        (("shard", "partition"), "Several matching archive cabinets neatly divided by brass dividers holding colored folders"),
        (("replication", "replica"), "One central wooden drafting table flanked by smaller identical copying desks connected by soft lines"),
    ]
    for kws, metaphor in analogy_rules:
        if all(k in blob for k in kws) if len(kws) == 2 and kws[0] == "latency" else any(k in blob for k in kws):
            return "analogy", metaphor

    # Major opener only when explicitly flagged as an overview/introduction/intuition section
    if any(k in title_l for k in ("overview", "intuition", "mental model", "core idea", "introduction")):
        goal = str(section.get("goal") or section.get("title") or "").strip()
        if goal and len(goal.split()) >= 4:
            return "opener", f"Editorial physical metaphor representing {goal[:120]}"

    return None, None


def plan_image_slots(
    *,
    sections: list[dict[str, Any]],
    image_mode: str | None = None,
    target_pages: int = 4,
    layout: str = "flowing",
    user_cap: int | None = None,
    explicit_override: bool = False,
    user_images_by_section: dict[str, list[str]] | None = None,
    policy: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Create deterministic image slots during the PLAN stage, logging every skipped candidate and reason."""
    pol = policy or load_image_policy()
    budget_info = compute_image_budget(
        image_mode=image_mode,
        target_pages=target_pages,
        layout=layout,
        user_cap=user_cap,
        explicit_override=explicit_override,
        policy=pol,
    )
    max_body = int(budget_info["max_body_images"])
    min_dist = int((pol.get("budget") or {}).get("min_distance_pages", 2))
    aspects = pol.get("aspect_ratios") or {}
    default_ar = "3:2" if "3:2" in aspects else next(iter(aspects.keys()), "3:2")
    ar_cfg = aspects.get(default_ar) or {"width": 960, "height": 640, "printed_width_in": 4.3}
    pl_cfg = pol.get("placement") or {}
    user_map = user_images_by_section or {}

    slots: list[dict[str, Any]] = []
    skipped: list[dict[str, str]] = []

    if max_body <= 0:
        for sec in sections:
            skipped.append({"section_id": str(sec.get("id") or ""), "section_title": str(sec.get("title") or ""), "reason": budget_info["reason"]})
        return {"budget": budget_info, "slots": [], "skipped": skipped}

    # Estimate cumulative page position for every section so min_distance_pages >= 2 is respected
    est_page = 1.0
    last_slot_page: float | None = None
    total_secs = len(sections)

    for idx, sec in enumerate(sections):
        sec_id = str(sec.get("id") or f"s{idx + 1}")
        sec_title = str(sec.get("title") or f"Section {idx + 1}")
        est_words = max(60, int(sec.get("est_words") or 180))
        sec_pages = max(0.35, est_words / 245.0)
        is_last = idx == total_secs - 1 and total_secs > 1

        if is_last and not pl_cfg.get("allow_after_last_section", False):
            skipped.append({"section_id": sec_id, "section_title": sec_title, "reason": "last_section_forbidden"})
            est_page += sec_pages
            continue

        if len(slots) >= max_body:
            skipped.append({"section_id": sec_id, "section_title": sec_title, "reason": "budget_exhausted"})
            est_page += sec_pages
            continue

        has_user = bool(user_map.get(sec_id) or user_map.get(sec_title.lower()))
        eligible, elig_reason = is_section_eligible(
            title=sec_title,
            elements=list(sec.get("elements") or []),
            section_text=str(sec.get("text") or ""),
            has_user_image=has_user,
            policy=pol,
        )
        if not eligible:
            skipped.append({"section_id": sec_id, "section_title": sec_title, "reason": elig_reason})
            est_page += sec_pages
            continue

        if last_slot_page is not None and (est_page - last_slot_page) < min_dist:
            skipped.append({
                "section_id": sec_id,
                "section_title": sec_title,
                "reason": f"min_distance_not_met:{est_page - last_slot_page:.1f}<{min_dist}",
            })
            est_page += sec_pages
            continue

        purpose, concept = _extract_visual_concept(sec)
        if not purpose or not concept:
            skipped.append({"section_id": sec_id, "section_title": sec_title, "reason": "no_concrete_visual_concept"})
            est_page += sec_pages
            continue

        size_pct = int(pl_cfg.get("opener_float_width_pct", 48)) if purpose == "opener" else int(pl_cfg.get("default_width_pct", 60))
        slots.append({
            "id": f"slot_{idx + 1}_{re.sub(r'[^a-z0-9]+', '_', sec_title.lower()).strip('_')[:18]}",
            "section_id": sec_id,
            "section_title": sec_title,
            "purpose": purpose,
            "concept": concept,
            "aspect_ratio": default_ar,
            "size_class": "half" if purpose == "opener" else "md",
            "size_pct": size_pct,
            "align": "right" if purpose == "opener" else "center",
            "width_px": int(ar_cfg["width"]),
            "height_px": int(ar_cfg["height"]),
            "est_page": round(est_page, 2),
        })
        last_slot_page = est_page
        est_page += sec_pages

    return {"budget": budget_info, "slots": slots, "skipped": skipped}
