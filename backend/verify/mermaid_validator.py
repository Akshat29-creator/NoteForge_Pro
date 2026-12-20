"""Local Mermaid renderer & syntax validator via Playwright Chromium (--disable-gpu, 0 MB VRAM) with 2-retry LLM auto-fix + bullet fallback."""

from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import Any

from playwright.sync_api import sync_playwright

from backend.config import PLAYWRIGHT_CHROMIUM_ARGS, ROOT_DIR
from backend.llm.ollama_client import OllamaClient, OllamaError
from backend.render.mermaid_sanitize import MERMAID_PROMPT_RULES, sanitize_mermaid_code

logger = logging.getLogger("noteforge.mermaid")

MERMAID_JS_PATH: Path = ROOT_DIR / "frontend" / "node_modules" / "mermaid" / "dist" / "mermaid.min.js"


def mermaid_to_bullet_fallback(code: str, error_msg: str = "") -> str:
    """Deterministic fallback converting a broken Mermaid block into a crisp bulleted list."""
    bullets: list[str] = []
    for raw in code.splitlines():
        line = raw.strip()
        if not line or line.startswith(("flowchart", "graph", "sequenceDiagram", "classDiagram", "erDiagram", "mindmap", "timeline", "%%")):
            continue
        cleaned = re.sub(r"(-->|->|==>|\|[^|]*\|)", " → ", line)
        cleaned = re.sub(r'[\[\]"{}]', "", cleaned).strip()
        if cleaned:
            bullets.append(f"- {cleaned}")
    if not bullets:
        bullets.append("- *(Diagram omitted after syntax validation fallback)*")
    note = f"> *Mermaid fallback (syntax error: {error_msg[:120]})*\n\n" if error_msg else ""
    return note + "\n".join(bullets)


def validate_and_render_mermaid_sync(
    code: str, *, dark_theme: bool = False
) -> dict[str, Any]:
    """Render Mermaid locally in headless Chromium (--disable-gpu). Returns {ok, svg, error}."""
    if not MERMAID_JS_PATH.exists():
        return {"ok": False, "svg": "", "error": f"Local mermaid.min.js not found at {MERMAID_JS_PATH}"}

    sanitized = sanitize_mermaid_code(code)
    mermaid_js = MERMAID_JS_PATH.read_text(encoding="utf-8", errors="replace")
    theme_name = "dark" if dark_theme else "default"
    safe_code_json = __import__("json").dumps(sanitized)
    html_doc = f"""<!doctype html>
<html><head><meta charset="utf-8"/></head>
<body>
<div id="out"></div>
<script>{mermaid_js}</script>
<script>
window.__result = null;
(async () => {{
  try {{
    mermaid.initialize({{ startOnLoad: false, securityLevel: 'strict', theme: '{theme_name}' }});
    const code = {safe_code_json};
    await mermaid.parse(code);
    const rendered = await mermaid.render('nf_mmd_svg', code);
    window.__result = {{ ok: true, svg: rendered.svg, error: '' }};
  }} catch (e) {{
    window.__result = {{ ok: false, svg: '', error: String(e && e.message ? e.message : e) }};
  }}
}})();
</script>
</body></html>"""

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, args=PLAYWRIGHT_CHROMIUM_ARGS)
            try:
                page = browser.new_page()
                page.set_content(html_doc, wait_until="load")
                page.wait_for_function("window.__result !== null", timeout=12000)
                res = page.evaluate("window.__result")
                return dict(res)
            finally:
                browser.close()
    except Exception as exc:
        return {"ok": False, "svg": "", "error": str(exc)}


def validate_mermaid_batch_sync(
    codes: list[str], *, dark_theme: bool = False
) -> list[dict[str, Any]]:
    """Validate many Mermaid blocks inside ONE headless Chromium launch (--disable-gpu, 0 MB VRAM)."""
    import json as _json

    if not codes:
        return []
    if not MERMAID_JS_PATH.exists():
        err = f"Local mermaid.min.js not found at {MERMAID_JS_PATH}"
        return [{"ok": False, "svg": "", "error": err} for _ in codes]

    mermaid_js = MERMAID_JS_PATH.read_text(encoding="utf-8", errors="replace")
    theme_name = "dark" if dark_theme else "default"
    payload_json = _json.dumps([sanitize_mermaid_code(c) for c in codes])
    html_doc = f"""<!doctype html>
<html><head><meta charset="utf-8"/></head>
<body>
<div id="out"></div>
<script>{mermaid_js}</script>
<script>
window.__results = null;
(async () => {{
  mermaid.initialize({{ startOnLoad: false, securityLevel: 'strict', theme: '{theme_name}' }});
  const items = {payload_json};
  const out = [];
  for (let i = 0; i < items.length; i++) {{
    const code = items[i];
    if (!code || !code.trim()) {{
      out.push({{ ok: false, svg: '', error: 'Empty diagram' }});
      continue;
    }}
    try {{
      await mermaid.parse(code);
      const rendered = await mermaid.render('nf_mmd_batch_' + i, code);
      out.push({{ ok: true, svg: rendered.svg, error: '' }});
    }} catch (e) {{
      out.push({{ ok: false, svg: '', error: String(e && e.message ? e.message : e) }});
    }}
  }}
  window.__results = out;
}})();
</script>
</body></html>"""
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, args=PLAYWRIGHT_CHROMIUM_ARGS)
            try:
                page = browser.new_page()
                page.set_content(html_doc, wait_until="load")
                page.wait_for_function("window.__results !== null", timeout=20000)
                return list(page.evaluate("window.__results"))
            finally:
                browser.close()
    except Exception as exc:
        return [{"ok": False, "svg": "", "error": str(exc)} for _ in codes]


async def validate_mermaid_with_autofix(
    code: str,
    *,
    ollama: OllamaClient | None = None,
    model: str = "qwen3.5:9b",
    max_retries: int = 2,
    dark_theme: bool = False,
    offload_after: bool = False,
) -> dict[str, Any]:
    """Sanitize + validate Mermaid locally; on syntax error feed exact error back to LLM up to 2 retries, then bullet fallback."""
    import asyncio

    current_code = sanitize_mermaid_code(code)
    attempts: list[dict[str, str]] = []
    used_llm = False

    for attempt_idx in range(max_retries + 1):
        res = await asyncio.to_thread(
            validate_and_render_mermaid_sync, current_code, dark_theme=dark_theme
        )
        if res["ok"]:
            if used_llm and offload_after and ollama:
                await ollama.unload_model(model)
            return {
                "ok": True,
                "svg": res["svg"],
                "code": current_code,
                "retries": attempt_idx,
                "attempts": attempts,
                "fallback_md": None,
            }

        err_msg = str(res["error"] or "Unknown Mermaid syntax error")
        attempts.append({"attempt": str(attempt_idx), "error": err_msg[:300]})
        if attempt_idx >= max_retries or not ollama:
            break

        used_llm = True
        try:
            fixed = await ollama.chat_once(
                model=model,
                messages=[
                    {
                        "role": "system",
                        "content": (
                            "Fix the Mermaid diagram syntax error. Output ONLY valid raw Mermaid code "
                            "(no markdown fences, no prose explanation).\n\n"
                            + MERMAID_PROMPT_RULES
                        ),
                    },
                    {
                        "role": "user",
                        "content": (
                            f"EXACT MERMAID PARSER ERROR:\n{err_msg}\n\n"
                            f"BROKEN DIAGRAM:\n{current_code}\n\nReturn ONLY the fixed Mermaid code:"
                        ),
                    },
                ],
                options={"temperature": 0.45, "num_ctx": 4096, "top_p": 0.8},
                think=False,
                keep_alive="2m",
            )
            cleaned = sanitize_mermaid_code(fixed)
            if cleaned:
                current_code = cleaned
        except OllamaError as exc:
            attempts.append({"attempt": f"{attempt_idx}_llm_err", "error": exc.message})
            break

    if used_llm and offload_after and ollama:
        await ollama.unload_model(model)

    last_err = attempts[-1]["error"] if attempts else "Syntax error"
    return {
        "ok": False,
        "svg": "",
        "code": current_code,
        "retries": len(attempts) - 1,
        "attempts": attempts,
        "fallback_md": mermaid_to_bullet_fallback(code, last_err),
    }


async def validate_and_fix_markdown_mermaid(
    md_text: str,
    *,
    ollama: OllamaClient | None = None,
    model: str = "qwen3.5:9b",
    max_retries: int = 2,
    dark_theme: bool = False,
    offload_after: bool = False,
) -> dict[str, Any]:
    """Deterministically sanitize and locally validate EVERY ```mermaid block in a Markdown doc.

    Validates all blocks inside a single Chromium launch; only failing blocks trigger up to
    `max_retries` LLM repair calls (or crisp bullet fallback if still broken).
    """
    import asyncio

    block_re = re.compile(r"```mermaid\s*\n([\s\S]*?)```", flags=re.IGNORECASE)
    matches = list(block_re.finditer(md_text or ""))
    if not matches:
        return {
            "markdown": md_text,
            "total": 0,
            "fixed_deterministic": 0,
            "fixed_llm": 0,
            "fallbacks": 0,
            "changed": False,
            "report": [],
        }

    sanitized_list = [sanitize_mermaid_code(m.group(1)) for m in matches]
    det_fixed = sum(1 for m, s in zip(matches, sanitized_list) if s.strip() != m.group(1).strip())
    batch_res = await asyncio.to_thread(validate_mermaid_batch_sync, sanitized_list, dark_theme=dark_theme)

    replacements: list[str] = []
    report: list[dict[str, Any]] = []
    llm_fixed = 0
    fallbacks = 0
    used_llm = False

    for idx, (m, san_code, chk) in enumerate(zip(matches, sanitized_list, batch_res)):
        if chk["ok"]:
            replacements.append(f"```mermaid\n{san_code}\n```")
            report.append({"index": idx + 1, "status": "ok" if san_code.strip() == m.group(1).strip() else "sanitized"})
            continue

        # Failed deterministic sanitize -> run LLM retry loop (no offload until entire doc finishes)
        used_llm = used_llm or (ollama is not None)
        fix_res = await validate_mermaid_with_autofix(
            san_code,
            ollama=ollama,
            model=model,
            max_retries=max_retries,
            dark_theme=dark_theme,
            offload_after=False,
        )
        if fix_res["ok"]:
            llm_fixed += 1
            replacements.append(f"```mermaid\n{fix_res['code']}\n```")
            report.append({"index": idx + 1, "status": "llm_fixed", "retries": fix_res["retries"]})
        else:
            fallbacks += 1
            replacements.append(fix_res["fallback_md"] or mermaid_to_bullet_fallback(san_code, str(chk.get("error") or "")))
            report.append({"index": idx + 1, "status": "fallback", "error": str(chk.get("error") or "")[:160]})

    if used_llm and offload_after and ollama:
        try:
            await ollama.unload_model(model)
        except Exception:
            pass

    # Rebuild document from matches right-to-left so spans remain exact
    updated = md_text
    for m, repl in reversed(list(zip(matches, replacements))):
        updated = updated[: m.start()] + repl + updated[m.end() :]

    return {
        "markdown": updated,
        "total": len(matches),
        "fixed_deterministic": det_fixed,
        "fixed_llm": llm_fixed,
        "fallbacks": fallbacks,
        "changed": updated != md_text,
        "report": report,
    }
