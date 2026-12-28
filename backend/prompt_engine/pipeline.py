"""7-Stage Staged Writing Pipeline (EXTRACT -> PLAN -> WRITE -> VALIDATE -> CRITIQUE -> REPAIR -> ASSEMBLE).

Designed for small local models (qwen3.5:9b on 8 GB VRAM) so every stage is focused,
schema-validated, token-budgeted, traceable to prompt versions & source facts, and
fast/balanced/thorough preset aware.
"""

from __future__ import annotations

import json
import re
import time
from typing import Any, Awaitable, Callable

import httpx

from backend.advisor.cost_model import apply_word_budget_to_sections, compute_layout_word_budget
from backend.prompt_engine.composer import PromptComposer
from backend.prompt_engine.examples import select_nearest_example
from backend.prompt_engine.language import load_style_rules, resolve_output_language
from backend.prompt_engine.repetition import RepetitionDetector
from backend.prompt_engine.sampling import load_sampling_config, pick_best_tldr, resolve_stage_options
from backend.prompt_engine.schemas import CritiqueReport, ExtractedChunkFacts, OutlinePlan, TitleTldrCandidate
from backend.prompt_engine.terminology import check_and_normalize_terminology
from backend.prompt_engine.validator import (
    extract_and_strip_fact_tags,
    normalize_markdown_fences_and_callouts,
    validate_section_markdown,
)

EmitFn = Callable[[str, dict[str, Any]], Awaitable[None]]


async def _ollama_json_call(
    *,
    base_url: str,
    model: str,
    system: str,
    user: str,
    schema_cls: Any,
    options: dict[str, Any],
    think: bool,
) -> dict[str, Any]:
    """Call Ollama `/api/chat` with structured JSON schema output.

    When `think=True`, omit the grammar `format` constraint (which causes qwen3.5:9b to stall past
    120s while reasoning) and extract the JSON object from the final answer; if thinking times out
    or produces invalid JSON, fall back once to `think=False` with strict schema decoding.
    """
    url = f"{base_url.rstrip('/')}/api/chat"
    if think:
        try:
            think_opts = {**options, "num_predict": max(int(options.get("num_predict", 0) or 0), 1536)}
            payload_t = {
                "model": model,
                "stream": False,
                "think": True,
                "options": think_opts,
                "messages": [
                    {"role": "system", "content": system + "\n\nRespond with ONLY a valid JSON object matching the requested schema."},
                    {"role": "user", "content": user},
                ],
            }
            async with httpx.AsyncClient(timeout=150.0) as client:
                r = await client.post(url, json=payload_t)
                r.raise_for_status()
                raw = (r.json().get("message") or {}).get("content") or ""
            m_json = re.search(r"\{[\s\S]*\}", raw)
            if m_json:
                return schema_cls.model_validate_json(m_json.group(0)).model_dump()
        except Exception:
            pass

    payload = {
        "model": model,
        "stream": False,
        "think": False,
        "format": schema_cls.model_json_schema(),
        "options": options,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    }
    async with httpx.AsyncClient(timeout=120.0) as client:
        r = await client.post(url, json=payload)
        r.raise_for_status()
        content = (r.json().get("message") or {}).get("content") or "{}"
    return schema_cls.model_validate_json(content).model_dump()


async def _ollama_stream_text(
    *,
    base_url: str,
    model: str,
    system: str,
    user: str,
    options: dict[str, Any],
    think: bool,
    on_token: Callable[[str], Awaitable[None]] | None = None,
    rep_detector: RepetitionDetector | None = None,
) -> tuple[str, str | None]:
    """Stream text from Ollama `/api/chat`, aborting immediately if RepetitionDetector trips."""
    payload = {
        "model": model,
        "stream": True,
        "think": think,
        "options": options,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    }
    chunks: list[str] = []
    aborted_reason: str | None = None
    async with httpx.AsyncClient(timeout=180.0) as client:
        async with client.stream("POST", f"{base_url.rstrip('/')}/api/chat", json=payload) as resp:
            resp.raise_for_status()
            async for line in resp.aiter_lines():
                if not line:
                    continue
                obj = json.loads(line)
                tok = (obj.get("message") or {}).get("content") or ""
                if tok:
                    chunks.append(tok)
                    if rep_detector and rep_detector.feed(tok):
                        aborted_reason = rep_detector.tripped_reason
                        break
                    if on_token:
                        await on_token(tok)
                if obj.get("done"):
                    break
    return "".join(chunks), aborted_reason


def _dedupe_facts(raw_facts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[str] = set()
    out: list[dict[str, Any]] = []
    for f in raw_facts:
        norm = re.sub(r"\s+", " ", str(f.get("text") or "").strip().lower())
        if len(norm) < 6 or norm in seen:
            continue
        seen.add(norm)
        f_copy = dict(f)
        f_copy["id"] = f"f{len(out) + 1}"
        out.append(f_copy)
    return out


def _ensure_high_imp_assigned(sections: list[dict[str, Any]], facts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Deterministic guarantee: every importance-3 fact is assigned to exactly one section."""
    if not sections:
        sections = [{"id": "s1", "title": "Core Concepts", "goal": "Cover key source facts.", "fact_ids": [], "elements": [], "est_words": 300, "ai_added": False}]
    valid_ids = {f["id"] for f in facts}
    assigned: set[str] = set()
    for sec in sections:
        deduped = []
        for fid in sec.get("fact_ids") or []:
            if fid in valid_ids and fid not in assigned:
                deduped.append(fid)
                assigned.add(fid)
        sec["fact_ids"] = deduped
    # Assign any missing importance-3 facts to the best matching section (or last section)
    for f in facts:
        if int(f.get("importance", 2)) == 3 and f["id"] not in assigned:
            sections[-1].setdefault("fact_ids", []).append(f["id"])
            assigned.add(f["id"])
    return sections


def _find_failing_paragraph(section_md: str, quote: str) -> tuple[int, str]:
    blocks = re.split(r"(\n\s*\n)", section_md)
    q_low = (quote or "").strip().lower()
    if q_low:
        for i in range(0, len(blocks), 2):
            if q_low[:28] in blocks[i].lower():
                return i, blocks[i]
    # Fallback: first non-heading prose paragraph
    for i in range(0, len(blocks), 2):
        s = blocks[i].strip()
        if s and not s.startswith("#") and len(s.split()) >= 5:
            return i, blocks[i]
    return 0, blocks[0] if blocks else section_md


async def run_staged_pipeline(
    *,
    chunks: list[dict[str, str]],
    mode_id: str = "cs_dsa",
    target_pages: int = 4,
    speed_preset: str = "balanced",
    output_language: str = "match",
    style_profile: dict[str, Any] | None = None,
    glossary: list[dict[str, Any]] | None = None,
    allowed_images: list[str] | None = None,
    expand_gk: bool = False,
    layout: str = "flowing",
    include_cover: bool = False,
    include_toc: bool = False,
    model: str = "qwen3.5:9b",
    ollama_base_url: str = "http://127.0.0.1:11434",
    num_ctx: int = 8192,
    use_embeddings: bool = True,
    emit: EmitFn | None = None,
    # Optional dependency-injected LLM callables for deterministic unit tests!
    json_caller: Callable[..., Awaitable[dict[str, Any]]] | None = None,
    stream_caller: Callable[..., Awaitable[tuple[str, str | None]]] | None = None,
) -> dict[str, Any]:
    """Execute the full 7-stage writing pipeline and return final Markdown, provenance, metrics & prompt trace."""
    t_all = time.perf_counter()
    composer = PromptComposer()
    sampling_cfg = load_sampling_config()
    preset_cfg = (sampling_cfg.get("speed_presets") or {}).get(speed_preset.lower(), {"critique_mode": "on_warning", "max_repair_rounds": 2})
    style_rules = load_style_rules()
    rep_cfg = sampling_cfg.get("repetition_guard") or {}

    call_json = json_caller or _ollama_json_call
    call_stream = stream_caller or _ollama_stream_text

    async def _send(ev: str, data: dict[str, Any]) -> None:
        if emit:
            await emit(ev, data)

    prompt_trace: list[dict[str, str]] = []
    drops_log: list[str] = []
    stage_timings: dict[str, float] = {}
    lang_code = resolve_output_language(output_language, "\n".join(c.get("text", "") for c in chunks))
    img_set = set(allowed_images or [])

    # ---------------- 1. EXTRACT ----------------
    t0 = time.perf_counter()
    await _send("stage", {"stage": "extract", "status": "running"})
    raw_facts: list[dict[str, Any]] = []
    extracted_terms: list[dict[str, str]] = []
    ex_opts, ex_think, _ = resolve_stage_options("extract", num_ctx=num_ctx, speed_preset=speed_preset, config=sampling_cfg)
    for idx, ch in enumerate(chunks, start=1):
        cid = ch.get("id") or f"c{idx}"
        comp = composer.compose(
            stage_prompt_id="stage_extract_facts",
            stage_vars={"chunk_id": cid, "chunk_text": ch.get("text", "")},
            output_language=lang_code,
            num_ctx=num_ctx,
            include_core_system=False,
        )
        prompt_trace.extend(comp.prompt_trace)
        drops_log.extend(comp.dropped)
        res = await call_json(base_url=ollama_base_url, model=model, system=comp.system, user=comp.user, schema_cls=ExtractedChunkFacts, options=ex_opts, think=ex_think)
        for f in res.get("facts") or []:
            f["source_chunk"] = f.get("source_chunk") or cid
            raw_facts.append(f)
        extracted_terms.extend(res.get("terms") or [])

    facts = _dedupe_facts(raw_facts)
    fact_map = {f["id"]: f for f in facts}
    valid_fact_ids = set(fact_map.keys())
    stage_timings["extract"] = round(time.perf_counter() - t0, 3)
    await _send("stage", {"stage": "extract", "status": "done", "fact_count": len(facts), "elapsed_s": stage_timings["extract"]})

    # Merge extracted terms with user glossary
    merged_glossary: list[dict[str, Any]] = list(glossary or [])
    existing_terms = {str(g.get("preferred") or g.get("term") or "").lower() for g in merged_glossary}
    for t in extracted_terms:
        tn = str(t.get("term") or "").strip()
        if tn and tn.lower() not in existing_terms:
            merged_glossary.append({"preferred": tn, "definition": ""})
            existing_terms.add(tn.lower())

    # ---------------- 2. PLAN ----------------
    t0 = time.perf_counter()
    await _send("stage", {"stage": "plan", "status": "running"})
    req_secs = list((style_rules.get("required_sections_by_mode") or {}).get(mode_id) or [])
    pre_budget = compute_layout_word_budget(
        target_pages=target_pages,
        layout=layout,
        include_cover=include_cover,
        include_toc=include_toc,
        code_blocks=sum(1 for f in facts if f.get("kind") == "code"),
        table_count=sum(1 for f in facts if f.get("kind") == "table"),
        equation_count=sum(1 for f in facts if f.get("kind") == "formula"),
        image_count=len(img_set),
    )
    pl_opts, pl_think, _ = resolve_stage_options("plan", num_ctx=num_ctx, speed_preset=speed_preset, config=sampling_cfg)
    comp_plan = composer.compose(
        stage_prompt_id="stage_plan_outline",
        stage_vars={
            "mode": mode_id,
            "target_pages": target_pages,
            "required_sections": ", ".join(req_secs) if req_secs else "(mode-appropriate)",
            "total_word_budget": pre_budget["total_word_budget"],
            "element_toggles": "table, diagram, code, formula, callout",
            "expand_gk": str(expand_gk),
        },
        mode_id=mode_id,
        facts=facts,
        output_language=lang_code,
        num_ctx=num_ctx,
        expand_gk=expand_gk,
        include_core_system=False,
    )
    prompt_trace.extend(comp_plan.prompt_trace)
    drops_log.extend(comp_plan.dropped)
    plan_res = await call_json(base_url=ollama_base_url, model=model, system=comp_plan.system, user=comp_plan.user, schema_cls=OutlinePlan, options=pl_opts, think=pl_think)
    sections = _ensure_high_imp_assigned(list(plan_res.get("sections") or []), facts)
    # Deterministically ensure required mode section headings exist across DSA, ML, HLD, and Core CS
    _alias_map: dict[str, tuple[str, ...]] = {
        "code": ("implementation", "python", "sql", "snippet", "pseudocode"),
        "algorithm": ("mechanism", "step", "approach", "method", "strateg", "workflow"),
        "intuition": ("overview", "prerequisite", "when to use", "concept", "core", "basics", "tradeoff"),
        "complexity": ("complexity", "big-o", "edge case", "performance", "analysis", "space"),
        "math": ("math", "formula", "equation", "loss", "regulariz", "derivation", "metric"),
        "evaluation": ("evaluation", "metric", "validation", "benchmark", "testing", "tradeoff", "trade-off", "regulariz"),
        "pitfalls": ("pitfall", "mistake", "edge", "failure", "limit", "risk", "overfit", "caveat"),
        "requirements": ("requirement", "goal", "scope", "strateg", "basics", "overview", "constraint", "use case"),
        "architecture": ("architecture", "design", "component", "implementation", "system", "flow", "diagram", "redis", "cache"),
        "trade-offs": ("trade-off", "tradeoff", "comparison", "vs", "strength", "weakness", "polic", "limit", "scal"),
    }
    if req_secs:
        existing_h = " ".join(str(s.get("title") or "") for s in sections).lower()
        for rname in req_secs:
            if rname.lower() in existing_h:
                continue
            rlow = rname.lower()
            aliases = _alias_map.get(rlow, (rlow,))
            matched_sec = None
            if rlow == "code":
                matched_sec = next(
                    (s for s in sections if "code" in (s.get("elements") or []) or any(fact_map.get(fid, {}).get("kind") == "code" for fid in s.get("fact_ids") or [])),
                    None,
                )
            if matched_sec is None:
                matched_sec = next(
                    (
                        s
                        for s in sections
                        if rlow not in str(s.get("title") or "").lower()
                        and any(a in (str(s.get("title") or "") + " " + str(s.get("goal") or "")).lower() for a in aliases)
                    ),
                    None,
                )
            if matched_sec is None and sections:
                # Fallback: pick section without an already-prepended required tag (or last section)
                matched_sec = next((s for s in reversed(sections) if ":" not in str(s.get("title") or "")), sections[-1])
            if matched_sec is not None and rname.lower() not in str(matched_sec.get("title") or "").lower():
                matched_sec["title"] = f"{rname}: {matched_sec['title']}"[:72]
                existing_h = " ".join(str(s.get("title") or "") for s in sections).lower()
    # Replace LLM-guessed est_words with deterministic element-weighted layout cost model
    sections, layout_budget = apply_word_budget_to_sections(
        sections,
        target_pages=target_pages,
        layout=layout,
        include_cover=include_cover,
        include_toc=include_toc,
    )
    stage_timings["plan"] = round(time.perf_counter() - t0, 3)
    await _send("stage", {"stage": "plan", "status": "done", "sections": len(sections), "word_budget": layout_budget["total_word_budget"], "elapsed_s": stage_timings["plan"]})

    # Select single nearest gold example once for the plan
    plan_summary = " ".join(s.get("title", "") + " " + s.get("goal", "") for s in sections)
    gold_ex = await select_nearest_example(mode_id, plan_summary, ollama_base_url=ollama_base_url, use_embeddings=use_embeddings)
    example_txt = gold_ex["content"] if gold_ex else None

    # ---------------- 3..6. WRITE -> VALIDATE -> CRITIQUE -> REPAIR (per section) ----------------
    critique_mode = str(preset_cfg.get("critique_mode", "on_warning"))
    max_repairs = int(preset_cfg.get("max_repair_rounds", 2))
    total_repair_rounds = 0
    all_section_mds: list[str] = []
    all_provenance: list[dict[str, Any]] = []
    validation_reports: list[dict[str, Any]] = []
    prev_title = "(start)"
    repetition_retries = 0

    for sec in sections:
        sec_title = str(sec.get("title") or "Section")
        sec_facts = [fact_map[fid] for fid in (sec.get("fact_ids") or []) if fid in fact_map]
        wr_opts, wr_think, _ = resolve_stage_options("write", num_ctx=num_ctx, speed_preset=speed_preset, config=sampling_cfg)
        comp_wr = composer.compose(
            stage_prompt_id="stage_write_section",
            stage_vars={
                "title": sec_title,
                "goal": sec.get("goal", ""),
                "elements": ", ".join(sec.get("elements") or []),
                "est_words": sec.get("est_words", 200),
                "previous_title": prev_title,
                "images_for_this_section": ", ".join(sorted(img_set)) if img_set else "(none)",
            },
            mode_id=mode_id,
            output_language=lang_code,
            style_profile=style_profile,
            facts=sec_facts,
            glossary=merged_glossary,
            few_shot_example=example_txt,
            num_ctx=num_ctx,
            expand_gk=expand_gk,
        )
        prompt_trace.extend(comp_wr.prompt_trace)
        drops_log.extend(comp_wr.dropped)

        # 3. WRITE with streaming repetition detector & single retry at higher presence_penalty
        t_w = time.perf_counter()
        rep_det = RepetitionDetector(
            ngram_size=int(rep_cfg.get("ngram_size", 8)),
            max_ngram_repeats=int(rep_cfg.get("max_ngram_repeats", 3)),
            max_identical_lines=int(rep_cfg.get("max_identical_lines", 3)),
        )
        draft, aborted = await call_stream(
            base_url=ollama_base_url,
            model=model,
            system=comp_wr.system,
            user=comp_wr.user,
            options=wr_opts,
            think=wr_think,
            on_token=lambda tok: _send("token", {"section": sec_title, "text": tok}),
            rep_detector=rep_det,
        )
        if aborted:
            repetition_retries += 1
            retry_pp = float(rep_cfg.get("retry_presence_penalty", 1.5))
            wr_opts_r, _, _ = resolve_stage_options("write", num_ctx=num_ctx, speed_preset=speed_preset, presence_penalty_override=retry_pp, config=sampling_cfg)
            draft, _ = await call_stream(
                base_url=ollama_base_url,
                model=model,
                system=comp_wr.system,
                user=comp_wr.user,
                options=wr_opts_r,
                think=wr_think,
                on_token=None,
                rep_detector=None,
            )
        stage_timings["write"] = round(stage_timings.get("write", 0.0) + (time.perf_counter() - t_w), 3)

        # 4. VALIDATE (deterministic, free) + check high-importance non-code/table facts actually appear
        t_v = time.perf_counter()
        sec_valid_ids = {f["id"] for f in sec_facts}
        val = validate_section_markdown(
            draft,
            valid_fact_ids=sec_valid_ids if sec_valid_ids else valid_fact_ids,
            allowed_images=img_set,
            style_rules=style_rules,
        )
        hi_sec_facts = [f for f in sec_facts if int(f.get("importance", 2)) >= 3 and f.get("kind") not in {"code", "table"}]
        def _missing_hi_facts(txt: str) -> list[dict[str, Any]]:
            low_t = (txt or "").lower()
            miss_list: list[dict[str, Any]] = []
            for hf in hi_sec_facts:
                ft = {w for w in re.findall(r"[a-z0-9]{3,}", str(hf.get("text") or "").lower()) if w not in {"the", "and", "for", "with", "that", "this", "from", "into", "are", "was", "were", "has", "have"}}
                if ft and (sum(1 for w in ft if w in low_t) / len(ft)) < 0.45:
                    miss_list.append(hf)
            return miss_list
        missing_hi = _missing_hi_facts(draft)
        stage_timings["validate"] = round(stage_timings.get("validate", 0.0) + (time.perf_counter() - t_v), 3)

        # 5. CRITIQUE (gated by speed preset)
        issues: list[dict[str, Any]] = []
        run_crit = critique_mode == "always" or (critique_mode == "on_warning" and (not val["valid"] or len(val["warnings"]) > 0))
        if run_crit:
            t_c = time.perf_counter()
            cr_opts, cr_think, _ = resolve_stage_options("critique", num_ctx=num_ctx, speed_preset=speed_preset, config=sampling_cfg)
            comp_cr = composer.compose(
                stage_prompt_id="stage_critic",
                stage_vars={"draft_markdown": draft, "required_elements": ", ".join(sec.get("elements") or [])},
                facts=sec_facts,
                output_language=lang_code,
                num_ctx=num_ctx,
                include_core_system=False,
            )
            prompt_trace.extend(comp_cr.prompt_trace)
            cr_res = await call_json(base_url=ollama_base_url, model=model, system=comp_cr.system, user=comp_cr.user, schema_cls=CritiqueReport, options=cr_opts, think=cr_think)
            issues = list(cr_res.get("issues") or [])
            stage_timings["critique"] = round(stage_timings.get("critique", 0.0) + (time.perf_counter() - t_c), 3)

        # 6. REPAIR (targeted failing-paragraph fix, max 2 rounds)
        last_valid_draft = draft
        rounds = 0
        pending_fixes = list(issues)
        if not pending_fixes and val["errors"]:
            pending_fixes = [{"type": e["kind"], "quote": "", "fix": e["message"]} for e in val["errors"]]
        if missing_hi:
            for hf in missing_hi[:2]:
                pending_fixes.insert(0, {"type": "missing_key_fact", "quote": "", "fix": f"Include this required key fact naturally with its tag {{{hf['id']}}}: {hf['text']}"})

        while pending_fixes and rounds < max_repairs:
            rounds += 1
            total_repair_rounds += 1
            t_r = time.perf_counter()
            top = pending_fixes[0]
            blocks = re.split(r"(\n\s*\n)", draft)
            idx_b, failing_para = _find_failing_paragraph(draft, top.get("quote", ""))
            rp_opts, rp_think, _ = resolve_stage_options("repair", num_ctx=num_ctx, speed_preset=speed_preset, config=sampling_cfg)
            comp_rp = composer.compose(
                stage_prompt_id="stage_repair",
                stage_vars={"failing_paragraph": failing_para, "fix_instruction": top.get("fix", "Fix formatting and unsupported claims.")},
                facts=sec_facts,
                output_language=lang_code,
                num_ctx=num_ctx,
                include_core_system=False,
            )
            prompt_trace.extend(comp_rp.prompt_trace)
            repaired_para, _ = await call_stream(
                base_url=ollama_base_url,
                model=model,
                system=comp_rp.system,
                user=comp_rp.user,
                options=rp_opts,
                think=rp_think,
                on_token=None,
                rep_detector=None,
            )
            if repaired_para.strip():
                blocks[idx_b] = repaired_para.strip()
                draft = "".join(blocks)
            val_after = validate_section_markdown(draft, valid_fact_ids=sec_valid_ids if sec_valid_ids else valid_fact_ids, allowed_images=img_set, style_rules=style_rules)
            if val_after["valid"]:
                last_valid_draft = draft
                val = val_after
                pending_fixes = pending_fixes[1:]
            else:
                val = val_after
                pending_fixes = pending_fixes[1:]
            stage_timings["repair"] = round(stage_timings.get("repair", 0.0) + (time.perf_counter() - t_r), 3)

        # Fallback with subtle check flag if still invalid after max repairs
        final_sec = last_valid_draft if not val["valid"] and rounds >= max_repairs else draft

        # Normalize inline-glued fences/callouts, strip fabricated image links & stray [diagram: ...] placeholders
        final_sec = re.sub(r"\s*\[diagram:[^\]]*\]", "", final_sec, flags=re.IGNORECASE)
        def _drop_unlisted_md_img(m: re.Match[str]) -> str:
            target = m.group(2).strip()
            if target.startswith(("http://", "https://", "data:")) or target in img_set:
                return m.group(0)
            return ""
        final_sec = re.sub(r"!\[([^\]]*)\]\(([^)]+)\)", _drop_unlisted_md_img, final_sec)
        final_sec, _norm_fx = normalize_markdown_fences_and_callouts(final_sec)
        # Deterministic C6 safety net: retain any still-dropped importance-3 fact as a crisp sourced note
        still_missing_hi = _missing_hi_facts(final_sec)
        if still_missing_hi:
            extra_bullets = "\n".join(f"- {hf['text'].strip()} {{{hf['id']}}}" for hf in still_missing_hi)
            final_sec = final_sec.rstrip() + "\n\n" + extra_bullets + "\n"
        # Re-validate after deterministic normalization so check flag only appears if truly broken
        val_post = validate_section_markdown(final_sec, valid_fact_ids=sec_valid_ids if sec_valid_ids else valid_fact_ids, allowed_images=img_set, style_rules=style_rules)
        if not val_post["valid"]:
            final_sec = final_sec.rstrip() + "\n\n> [check] Verify this section against source facts.\n"
        final_sec, _term_flags = check_and_normalize_terminology(final_sec, merged_glossary, auto_normalize=True)
        stripped_sec, prov = extract_and_strip_fact_tags(final_sec)
        stripped_sec, _ = normalize_markdown_fences_and_callouts(stripped_sec)
        all_provenance.extend(prov)
        all_section_mds.append(stripped_sec.strip())
        validation_reports.append({"section": sec_title, "repair_rounds": rounds, **val_post})
        prev_title = sec_title

    # ---------------- 7. ASSEMBLE (best-of-3 Title & TL;DR + deterministic Glossary) ----------------
    t0 = time.perf_counter()
    await _send("stage", {"stage": "assemble", "status": "running"})
    tl_opts, tl_think, tl_prof = resolve_stage_options("tldr", num_ctx=num_ctx, speed_preset=speed_preset, config=sampling_cfg)
    n_cands = 1 if speed_preset.lower() == "fast" else int(tl_prof.get("candidates", 3))
    comp_tl = composer.compose(
        stage_prompt_id="stage_assemble_tldr",
        stage_vars={
            "main_topic": plan_res.get("title") or sections[0]["title"],
            "section_headings": ", ".join(s["title"] for s in sections),
            "key_facts": "\n".join(f["text"] for f in facts[:12]),
        },
        output_language=lang_code,
        num_ctx=num_ctx,
        include_core_system=False,
    )
    prompt_trace.extend(comp_tl.prompt_trace)
    cands: list[dict[str, str]] = []
    for _ in range(n_cands):
        cands.append(
            await call_json(base_url=ollama_base_url, model=model, system=comp_tl.system, user=comp_tl.user, schema_cls=TitleTldrCandidate, options=tl_opts, think=tl_think)
        )
    best_tl = pick_best_tldr(
        cands,
        main_term=str(plan_res.get("title") or sections[0]["title"]),
        key_terms=[str(g.get("preferred") or g.get("term") or "") for g in merged_glossary[:8]],
        banned_phrases=list(style_rules.get("banned_phrases") or []),
    )

    doc_parts = [f"# {best_tl['title'] or plan_res.get('title') or 'Study Notes'}"]
    if best_tl["tldr"]:
        doc_parts.append(f"> **TL;DR:** {best_tl['tldr']}")
    doc_parts.extend(all_section_mds)
    final_md = "\n\n".join(doc_parts).strip() + "\n"
    # Deterministic C9/Y2/M1/T1 hygiene pass on assembled document (never touches code content)
    from backend.rules.auto_repair import apply_deterministic_fixes
    final_md, _hygiene_fx = apply_deterministic_fixes(final_md)
    final_md = re.sub(r"\n{3,}", "\n\n", final_md).strip() + "\n"
    stage_timings["assemble"] = round(time.perf_counter() - t0, 3)
    stage_timings["total"] = round(time.perf_counter() - t_all, 3)

    # Deduplicate prompt trace preserving id@version
    seen_tr: set[str] = set()
    uniq_trace: list[dict[str, str]] = []
    for tr in prompt_trace:
        k = f"{tr['id']}@{tr['version']}"
        if k not in seen_tr:
            seen_tr.add(k)
            uniq_trace.append(tr)

    # Fact coverage: share of high-importance facts cited across drafts
    hi_facts = {f["id"] for f in facts if int(f.get("importance", 2)) == 3}
    cited_all = set().union(*(set(v["cited_fact_ids"]) for v in validation_reports)) if validation_reports else set()
    fact_cov = round(len(hi_facts & cited_all) / len(hi_facts), 3) if hi_facts else 1.0

    await _send("stage", {"stage": "assemble", "status": "done", "elapsed_s": stage_timings["assemble"]})

    return {
        "markdown": final_md,
        "title": best_tl["title"],
        "tldr": best_tl["tldr"],
        "tldr_score": best_tl["score"],
        "language": lang_code,
        "facts": facts,
        "outline": sections,
        "glossary": merged_glossary,
        "provenance": all_provenance,
        "validation_reports": validation_reports,
        "prompt_trace": uniq_trace,
        "budget_drops": drops_log,
        "repetition_retries": repetition_retries,
        "repair_rounds": total_repair_rounds,
        "fact_coverage": fact_cov,
        "layout_budget": layout_budget,
        "gold_example_used": gold_ex["name"] if gold_ex else None,
        "stage_timings": stage_timings,
        "speed_preset": speed_preset,
    }
