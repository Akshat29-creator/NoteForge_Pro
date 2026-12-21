"""Prompt Composer with strict assembly order, hard-rule echoing, delimiter isolation & token budgeter."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from typing import Any

from backend.prompt_engine.language import build_style_block
from backend.prompt_engine.registry import PromptRegistry, default_registry
from backend.prompt_engine.sampling import load_sampling_config
from backend.prompt_engine.terminology import build_glossary_text
from backend.security.untrusted import strip_control_chars

logger = logging.getLogger("noteforge.composer")

SHORT_HARD_RULES_REMINDER = (
    "REMINDER (follow strictly): Use ONLY facts inside <source_facts> and keep source terminology. "
    "Never invent numbers, complexities, links, practice-problem descriptions, or filler callout advice. "
    "Never emit [diagram: ...] placeholders. Close every ::: callout and ``` fence. Use uniform "
    "table columns. Tag each paragraph/bullet group with valid {fN} fact ids. Avoid banned phrases "
    "('very', 'etc.', 'in order to', 'utilize', 'leverage', 'basically', 'delve', 'in conclusion', "
    "'as we can see', 'it is important to note'). No emojis or exclamation marks. Output Markdown only."
)


def estimate_tokens(text: str) -> int:
    """Fast deterministic token approximation (~4 chars/token, slightly conservative for code/symbols)."""
    if not text:
        return 0
    return max(1, (len(text) + 3) // 4)


@dataclass
class ComposedPrompt:
    system: str
    user: str
    token_estimate: int
    budget_limit: int
    dropped: list[str] = field(default_factory=list)
    prompt_trace: list[dict[str, str]] = field(default_factory=list)


class PromptComposer:
    """Assembles: core system + style guide + language + mode + glossary + facts + max 1 example + task."""

    def __init__(self, registry: PromptRegistry | None = None) -> None:
        self.registry = registry or default_registry

    def _budgets(self, num_ctx: int) -> dict[str, int]:
        cfg = load_sampling_config().get("token_budget_default") or {}
        base_ctx = int(cfg.get("num_ctx", 8192))
        scale = min(2.0, max(0.5, num_ctx / max(base_ctx, 1)))
        return {
            "system_style": int(cfg.get("system_style", 900) * scale),
            "mode": int(cfg.get("mode", 500) * scale),
            "example": int(cfg.get("example", 800) * scale),
            "glossary": int(cfg.get("glossary", 200) * scale),
            "facts": int(cfg.get("facts", 2000) * scale),
            "task": int(cfg.get("task", 300) * scale),
            "output_reserve": int(cfg.get("output_reserve", 2500) * scale),
            "num_ctx": num_ctx,
        }

    def compose(
        self,
        *,
        stage_prompt_id: str,
        stage_vars: dict[str, Any],
        mode_id: str | None = None,
        output_language: str = "en",
        style_profile: dict[str, Any] | None = None,
        facts: list[dict[str, Any]] | None = None,
        glossary: list[dict[str, str]] | dict[str, str] | None = None,
        few_shot_example: str | None = None,
        num_ctx: int = 8192,
        expand_gk: bool = False,
        include_core_system: bool = True,
    ) -> ComposedPrompt:
        budgets = self._budgets(num_ctx)
        input_budget = max(800, budgets["num_ctx"] - budgets["output_reserve"])
        dropped: list[str] = []
        trace: list[dict[str, str]] = []

        # 1. Core system prompt + Style block + Language block
        sys_parts: list[str] = []
        if include_core_system:
            core_tpl = self.registry.get("core_master_system")
            trace.append(core_tpl.trace())
            sys_parts.append(core_tpl.render())
            sp = style_profile or {}
            sys_parts.append(
                build_style_block(
                    tone=str(sp.get("tone", "concise")),
                    reading_level=str(sp.get("reading_level", "intermediate")),
                    density=str(sp.get("density", "standard")),
                    include_analogies=bool(sp.get("include_analogies", False)),
                )
            )
            sys_parts.append(f"EXPAND: {'ON (mark additions inside ::: ai-added)' if expand_gk else 'OFF (source facts only)'}")

        lang_tpl = self.registry.get("core_language")
        trace.append(lang_tpl.trace())
        sys_parts.append(lang_tpl.render({"output_language": output_language}))

        # 2. Mode block
        mode_block = ""
        if mode_id:
            mt = self.registry.get_optional(mode_id)
            if mt:
                trace.append(mt.trace())
                mode_block = mt.render()

        # 3. Stage task template (never truncated!)
        stage_tpl = self.registry.get(stage_prompt_id)
        trace.append(stage_tpl.trace())

        # Mutable budgetable slots
        cur_example = (few_shot_example or "").strip()
        cur_facts = list(facts) if facts else []
        cur_glossary = glossary
        if cur_example and estimate_tokens(cur_example) > budgets["example"]:
            dropped.append(f"example(exceeded {budgets['example']} tok slot)")
            cur_example = ""

        def _render_pair() -> tuple[str, str]:
            facts_str = (
                "\n".join(f"[{f.get('id')}] ({f.get('kind')}, imp={f.get('importance', 2)}) {strip_control_chars(str(f.get('text', '')))}" for f in cur_facts)
                if cur_facts
                else "(none)"
            )
            gloss_str = build_glossary_text(cur_glossary)
            vars_merged = {k: strip_control_chars(v) if isinstance(v, str) else v for k, v in stage_vars.items()}
            vars_merged.setdefault("facts_for_this_section", facts_str)
            vars_merged.setdefault("facts_json", json.dumps(cur_facts, ensure_ascii=False))
            vars_merged.setdefault("glossary", gloss_str)
            task_txt = stage_tpl.render(vars_merged)

            system_txt = "\n\n".join(sys_parts)
            if mode_block:
                system_txt += "\n\n" + mode_block
            # Wrap untrusted user/source content and echo hard rules at end
            user_parts: list[str] = []
            if cur_example:
                user_parts.append(f"<gold_example>\n{cur_example}\n</gold_example>")
            user_parts.append(task_txt)
            if include_core_system and stage_tpl.stage in {"write", "repair"}:
                user_parts.append(SHORT_HARD_RULES_REMINDER)
            return system_txt, "\n\n".join(user_parts)

        sys_out, usr_out = _render_pair()
        total_tok = estimate_tokens(sys_out) + estimate_tokens(usr_out)

        # Deterministic overflow drop order: (1) example -> (2) low-importance facts -> (3) glossary entries
        if total_tok > input_budget and cur_example:
            cur_example = ""
            dropped.append("example(budget_overflow)")
            sys_out, usr_out = _render_pair()
            total_tok = estimate_tokens(sys_out) + estimate_tokens(usr_out)

        if total_tok > input_budget and cur_facts:
            # Drop importance 1 first, then importance 2 (never drop importance 3 unless still impossible)
            for imp_level in (1, 2):
                while total_tok > input_budget and any(int(f.get("importance", 2)) == imp_level for f in cur_facts):
                    idx = max(i for i, f in enumerate(cur_facts) if int(f.get("importance", 2)) == imp_level)
                    rem = cur_facts.pop(idx)
                    dropped.append(f"fact:{rem.get('id')}(imp={imp_level})")
                    sys_out, usr_out = _render_pair()
                    total_tok = estimate_tokens(sys_out) + estimate_tokens(usr_out)

        if total_tok > input_budget and cur_glossary:
            dropped.append("glossary(budget_overflow)")
            cur_glossary = None
            sys_out, usr_out = _render_pair()
            total_tok = estimate_tokens(sys_out) + estimate_tokens(usr_out)

        if dropped:
            logger.info("PromptComposer budget drops for %s: %s", stage_prompt_id, ", ".join(dropped))

        return ComposedPrompt(
            system=sys_out,
            user=usr_out,
            token_estimate=total_tok,
            budget_limit=input_budget,
            dropped=dropped,
            prompt_trace=trace,
        )
