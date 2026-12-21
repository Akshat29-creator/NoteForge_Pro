"""Batch GPU hand-off image orchestrator (3 candidates/slot, QA, cache, ledger) + length adjust drop order."""

from __future__ import annotations

import logging
import re
import secrets
import time
from pathlib import Path
from typing import Any, Awaitable, Callable

from backend.images.comfy_client import (
    DIFFUSION_MODEL,
    build_flux2_klein_workflow,
    compute_workflow_hash,
    free_comfyui_vram,
    generate_image_bytes,
)
from backend.images.prompt_builder import (
    build_real_caption,
    build_structured_image_prompt,
    cache_key_for_candidate,
    compute_generation_size,
    load_image_style,
)
from backend.images.quality_checks import run_deterministic_checks, run_vision_check, select_best_candidate

logger = logging.getLogger("noteforge.img_orch")


def _new_id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(6)}"


def lookup_cached_png(cache_dir: Path, cache_key: str) -> bytes | None:
    p = cache_dir / f"{cache_key}.png"
    if p.is_file():
        return p.read_bytes()
    return None


def store_cached_png(cache_dir: Path, cache_key: str, png_bytes: bytes, *, metadata: dict[str, Any] | None = None) -> Path:
    cache_dir.mkdir(parents=True, exist_ok=True)
    p = cache_dir / f"{cache_key}.png"
    if metadata:
        from backend.visuals.metadata import embed_png_metadata

        png_bytes = embed_png_metadata(png_bytes, metadata)
    p.write_bytes(png_bytes)
    return p

DROP_ORDER: list[str] = [
    "images",
    "ai_added",
    "practice",
    "interview",
    "extra_subsections",
    "tighten_spacing",
]


def drop_one_optional_layer(md_text: str, layer: str, *, locked_slot_ids: set[str] | None = None) -> tuple[str, bool]:
    """Deterministically remove one optional layer for the length adjust loop without touching locked images."""
    locked = locked_slot_ids or set()
    if layer == "images":
        def _keep_locked(m: re.Match[str]) -> str:
            tag = m.group(0)
            sm = re.search(r"slot=([^|\]]+)", tag)
            if sm and sm.group(1).strip() in locked:
                return tag
            return ""
        nxt = re.sub(r"!\[\[img:[^\]]+\]\]", _keep_locked, md_text or "")
        return re.sub(r"\n{3,}", "\n\n", nxt).strip() + "\n", nxt != md_text

    if layer == "ai_added":
        nxt = re.sub(r":::\s*ai-added\s*\n[\s\S]*?\n:::\s*", "", md_text or "", flags=re.IGNORECASE)
        return re.sub(r"\n{3,}", "\n\n", nxt).strip() + "\n", nxt != md_text

    if layer == "practice":
        nxt = re.sub(r"(?m)^#{2,3}\s+Practice[^\n]*\n[\s\S]*?(?=^##\s+|\Z)", "", md_text or "", flags=re.IGNORECASE)
        return re.sub(r"\n{3,}", "\n\n", nxt).strip() + "\n", nxt != md_text

    if layer == "interview":
        nxt = re.sub(r"(?m)^#{2,3}\s+Interview[^\n]*\n[\s\S]*?(?=^##\s+|\Z)", "", md_text or "", flags=re.IGNORECASE)
        return re.sub(r"\n{3,}", "\n\n", nxt).strip() + "\n", nxt != md_text

    if layer == "extra_subsections":
        # Remove the last non-core H3 subsection
        matches = list(re.finditer(r"(?m)^###\s+([^\n]+)\n[\s\S]*?(?=^#{2,3}\s+|\Z)", md_text or ""))
        if not matches:
            return md_text, False
        last = matches[-1]
        nxt = md_text[: last.start()] + md_text[last.end() :]
        return re.sub(r"\n{3,}", "\n\n", nxt).strip() + "\n", True

    return md_text, False


def ensure_tldr_and_quick_revision(md_text: str, title: str, *, include_quick_revision: bool = True) -> str:
    """Guarantee a single-line TL;DR blockquote directly under H1 and optional Quick Revision recap."""
    out = (md_text or "").strip()
    if not re.search(r"^#\s+", out, flags=re.MULTILINE):
        out = f"# {title}\n\n{out}"
    if not re.search(r">\s*\*\*TL;DR:\*\*", out, flags=re.IGNORECASE):
        # Extract first meaningful sentence from body
        body_no_h = re.sub(r"^#.*$", "", out, flags=re.MULTILINE)
        body_no_h = re.sub(r"```[\s\S]*?```|:::[\s\S]*?:::|\|.*\|", "", body_no_h)
        sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+", body_no_h.replace("\n", " ")) if len(s.strip().split()) >= 6]
        tldr = sents[0][:190] if sents else f"Focused guide covering {title}."
        out = re.sub(r"(^#\s+[^\n]+)", rf"\1\n\n> **TL;DR:** {tldr}", out, count=1, flags=re.MULTILINE)
    if include_quick_revision and not re.search(r"^##\s+Quick\s+Revision", out, flags=re.IGNORECASE | re.MULTILINE):
        h2s = re.findall(r"^##\s+(.+)$", out, flags=re.MULTILINE)
        recap_items = [f"- **{re.sub(r'^\d+\.\s*', '', h).strip()}**: review core definition, metric, and trade-off." for h in h2s[:4]]
        if recap_items:
            out = out.rstrip() + "\n\n## Quick Revision\n" + "\n".join(recap_items) + "\n"
    return out.strip() + "\n"


async def run_batch_image_generation(
    *,
    db: Any | None = None,
    user_id: str,
    project_id: str,
    slots: list[dict[str, Any]],
    theme: dict[str, Any],
    uploads_dir: Path,
    cache_dir: Path,
    comfy_base_url: str,
    ollama_client: Any,
    model: str,
    speed_preset: str = "balanced",
    candidates_per_slot: int = 3,
    max_rounds: int = 2,
    reload_llm_after: bool = False,
    vram_getter: Callable[[], dict[str, Any]] | None = None,
    gen_bytes_fn: Callable[..., Awaitable[bytes]] | None = None,
    unload_llm_fn: Callable[[str], Awaitable[Any]] | None = None,
    free_comfy_fn: Callable[[str], Awaitable[Any]] | None = None,
    warmup_llm_fn: Callable[[str], Awaitable[Any]] | None = None,
    json_caller: Callable[..., Awaitable[dict[str, Any]]] | None = None,
    vision_checker_fn: Callable[..., Awaitable[dict[str, Any]]] | None = None,
    ledger_record_fn: Callable[[dict[str, Any]], Any] | None = None,
    on_event: Callable[[str, dict[str, Any]], Awaitable[None]] | None = None,
) -> dict[str, Any]:
    """Execute strict GPU hand-off batch image generation:
    1) Unload LLM (keep_alive 0)  2) Generate 3 candidates/slot w/ fixed seeds + cache + QA
    3) Free ComfyUI VRAM          4) Reload LLM ONLY if later stage needs it (Fast skips reload).
    """
    handoff_log: list[dict[str, Any]] = []
    accepted_slots: list[dict[str, Any]] = []
    dropped_slots: list[dict[str, str]] = []
    ledger_entries: list[dict[str, Any]] = []
    existing_dhashes: list[str] = []

    def _snap_vram(label: str) -> dict[str, Any]:
        snap = vram_getter() if vram_getter else {}
        entry = {"step": label, "ts": round(time.time(), 3), **snap}
        handoff_log.append(entry)
        return entry

    if not slots:
        return {"accepted": [], "dropped": [], "handoff_log": handoff_log, "reloaded_llm": False}

    style_cfg = load_image_style()
    gen_fn = gen_bytes_fn or generate_image_bytes
    unload_fn = unload_llm_fn or ollama_client.unload_model
    free_fn = free_comfy_fn or free_comfyui_vram
    vis_fn = vision_checker_fn or run_vision_check

    # 1. Pre-build structured prompts BEFORE unloading LLM
    prepared_prompts: dict[str, dict[str, Any]] = {}
    for slot in slots:
        prepared_prompts[slot["id"]] = await build_structured_image_prompt(
            concept=slot["concept"],
            theme=theme,
            purpose=slot["purpose"],
            json_caller=json_caller,
            style_cfg=style_cfg,
        )

    # 2. Unload LLM cleanly so ComfyUI owns 8 GB VRAM
    _snap_vram("before_unload_llm")
    try:
        await unload_fn(model)
    except Exception as exc:
        logger.debug("LLM unload warning: %s", exc)
    _snap_vram("after_unload_llm_before_comfy")

    # 3. Generate candidates per slot in batch with fixed seeds & content-hash cache
    uploads_dir.mkdir(parents=True, exist_ok=True)
    wf_stub = build_flux2_klein_workflow("stub", {}, width=960, height=640, steps=4, seed=1)
    wf_hash = compute_workflow_hash(wf_stub)
    is_thorough = speed_preset.lower() == "thorough"
    qc_cfg: dict[str, Any] = {}

    for slot in slots:
        sid = slot["id"]
        prep = prepared_prompts[sid]
        prompt_str = prep["prompt"]
        style_lock = prep["style_lock"]
        w_px, h_px = compute_generation_size(
            slot.get("aspect_ratio", "3:2"),
            multiple=int((style_cfg.get("workflow_notes") or {}).get("dimension_multiple", 64)),
        )
        caption = build_real_caption(concept=slot["concept"], purpose=slot["purpose"], section_title=slot["section_title"])
        slot_cands: list[dict[str, Any]] = []
        chosen: dict[str, Any] | None = None

        for rnd in range(max_rounds):
            for ci in range(candidates_per_slot):
                c_idx = rnd * candidates_per_slot + ci
                # Fixed deterministic seed per slot + candidate index
                seed = 10000 + abs(hash(sid)) % 80000 + c_idx * 137
                ck = cache_key_for_candidate(
                    prompt=prompt_str,
                    seed=seed,
                    style_lock=style_lock,
                    checkpoint=DIFFUSION_MODEL,
                    workflow_hash=wf_hash,
                )
                if on_event:
                    await on_event("candidate_start", {"slot_id": sid, "candidate_idx": c_idx, "round": rnd + 1, "seed": seed})
                t_c = time.perf_counter()
                png = lookup_cached_png(cache_dir, ck)
                cache_hit = png is not None
                if png is None:
                    png = await gen_fn(
                        comfy_base_url,
                        prompt_str,
                        width=w_px,
                        height=h_px,
                        steps=int((style_cfg.get("workflow_notes") or {}).get("default_steps", 4)),
                        seed=seed,
                        use_exact_prompt=True,
                    )
                    store_cached_png(cache_dir, ck, png)
                gen_ms = int((time.perf_counter() - t_c) * 1000)

                qa = run_deterministic_checks(png, theme=theme, existing_dhashes=existing_dhashes, qc_cfg=qc_cfg)
                fname = f"{sid}_c{c_idx}_{seed}_{_new_id('i')[:6]}.png"
                fpath = uploads_dir / fname
                fpath.write_bytes(png)

                entry = {
                    "id": _new_id("il"),
                    "slot_id": sid,
                    "section_id": slot.get("section_id", ""),
                    "section_title": slot.get("section_title", ""),
                    "purpose": slot.get("purpose", "analogy"),
                    "concept": slot.get("concept", ""),
                    "prompt": prompt_str,
                    "style_lock": style_lock,
                    "seed": seed,
                    "checkpoint": DIFFUSION_MODEL,
                    "workflow_hash": wf_hash,
                    "candidate_idx": c_idx,
                    "filename": fname,
                    "png_path": str(fpath),
                    "cache_key": ck,
                    "cache_hit": cache_hit,
                    "gen_ms": gen_ms,
                    "aspect_ratio": slot.get("aspect_ratio", "3:2"),
                    "size_pct": int(slot.get("size_pct", 60)),
                    "align": slot.get("align", "center"),
                    "caption": caption,
                    "alt_text": caption,
                    "checks": qa,
                    "vision": {"checked": False, "pass": True},
                    "decision": "candidate",
                    "locked": False,
                    "png_bytes": png,
                }
                slot_cands.append(entry)

            chosen = select_best_candidate(slot_cands)
            if chosen is not None:
                break

        # 4. Free ComfyUI VRAM BEFORE any vision check or LLM reload!
        if slot == slots[-1]:
            await free_fn(comfy_base_url)
            _snap_vram("after_free_comfy")

        # Optional Thorough-mode vision check (weak filter, after freeing ComfyUI VRAM)
        if is_thorough and slot_cands:
            for cand in slot_cands:
                if (cand.get("checks") or {}).get("passed"):
                    cand["vision"] = await vis_fn(ollama_client, model, cand["png_bytes"], slot["concept"])
            chosen = select_best_candidate(slot_cands)

        for cand in slot_cands:
            cand_copy = {k: v for k, v in cand.items() if k != "png_bytes"}
            if chosen is not None and cand["id"] == chosen["id"]:
                cand_copy["decision"] = "selected"
                existing_dhashes.append(str((cand.get("checks") or {}).get("dhash") or ""))
            elif chosen is None:
                cand_copy["decision"] = "rejected"
            ledger_entries.append(cand_copy)
            if ledger_record_fn is not None:
                res = ledger_record_fn(cand_copy)
                if hasattr(res, "__await__"):
                    await res

        if chosen is not None:
            accepted_slots.append({
                "id": sid,
                "section_id": slot.get("section_id", ""),
                "section_title": slot.get("section_title", ""),
                "filename": chosen["filename"],
                "png_path": chosen["png_path"],
                "caption": caption,
                "alt_text": caption,
                "size_class": slot.get("size_class", "md"),
                "size_pct": int(slot.get("size_pct", 60)),
                "align": slot.get("align", "center"),
                "seed": chosen["seed"],
                "candidate_id": chosen["id"],
            })
        else:
            dropped_slots.append({
                "slot_id": sid,
                "section_title": slot.get("section_title", ""),
                "reason": f"No suitable image for section '{slot.get('section_title', '')}' after {max_rounds} rounds.",
            })

    # 5. Conditional LLM reload (Fast skips reload if no later LLM stage is needed!)
    reloaded = False
    if reload_llm_after and speed_preset.lower() != "fast":
        _snap_vram("before_reload_llm")
        if warmup_llm_fn:
            await warmup_llm_fn(model)
        reloaded = True
        _snap_vram("after_reload_llm")

    return {
        "accepted": accepted_slots,
        "dropped": dropped_slots,
        "ledger_entries": ledger_entries,
        "handoff_log": handoff_log,
        "reloaded_llm": reloaded,
    }
