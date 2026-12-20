"""Local ComfyUI client for FLUX.2 Klein 4B FP8 image generation on 8 GB VRAM GPUs."""

from __future__ import annotations

import asyncio
import logging
import random
import subprocess
import time
from pathlib import Path
from typing import Any

import httpx

logger = logging.getLogger("noteforge.comfyui")

DIFFUSION_MODEL = "flux-2-klein-4b-fp8.safetensors"
TEXT_ENCODER = "qwen_3_4b_fp4_flux2.safetensors"
VAE_MODEL = "flux2-vae.safetensors"


def check_local_install(install_dir: str | Path) -> dict[str, Any]:
    root = Path(install_dir)
    comfy_main = root / "ComfyUI" / "main.py"
    py_exe = root / "python_embeded" / "python.exe"
    diff_p = root / "ComfyUI" / "models" / "diffusion_models" / DIFFUSION_MODEL
    te_p = root / "ComfyUI" / "models" / "text_encoders" / TEXT_ENCODER
    vae_p = root / "ComfyUI" / "models" / "vae" / VAE_MODEL
    return {
        "install_dir": str(root),
        "installed": comfy_main.is_file() and py_exe.is_file(),
        "diffusion_ready": diff_p.is_file() and diff_p.stat().st_size > 1_000_000_000,
        "text_encoder_ready": te_p.is_file() and te_p.stat().st_size > 1_000_000_000,
        "vae_ready": vae_p.is_file() and vae_p.stat().st_size > 100_000_000,
        "all_models_ready": (
            diff_p.is_file() and te_p.is_file() and vae_p.is_file()
        ),
    }


async def check_comfyui_health(base_url: str, install_dir: str) -> dict[str, Any]:
    disk = check_local_install(install_dir)
    online = False
    stats: dict[str, Any] = {}
    try:
        async with httpx.AsyncClient(timeout=2.5) as client:
            r = await client.get(f"{base_url.rstrip('/')}/system_stats")
            if r.status_code == 200:
                online = True
                stats = r.json()
    except Exception:
        online = False
    return {
        "online": online,
        "base_url": base_url,
        **disk,
        "system_stats": stats if online else None,
    }


async def ensure_comfyui_running(
    base_url: str,
    install_dir: str,
    *,
    timeout_s: float = 120.0,
) -> bool:
    """Start local ComfyUI portable headless if installed and not already listening."""
    health = await check_comfyui_health(base_url, install_dir)
    if health["online"]:
        return True
    if not health["installed"]:
        return False

    root = Path(install_dir)
    py_exe = root / "python_embeded" / "python.exe"
    main_py = root / "ComfyUI" / "main.py"
    port = base_url.rstrip("/").split(":")[-1]
    if not port.isdigit():
        port = "8188"
    cmd = [
        str(py_exe),
        "-s",
        str(main_py),
        "--windows-standalone-build",
        "--listen",
        "127.0.0.1",
        "--port",
        port,
        "--lowvram",
        "--disable-auto-launch",
    ]
    logger.info("Launching ComfyUI headless: %s", " ".join(cmd))
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    subprocess.Popen(
        cmd,
        cwd=str(root / "ComfyUI"),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=flags,
    )
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        await asyncio.sleep(1.5)
        try:
            async with httpx.AsyncClient(timeout=2.0) as client:
                r = await client.get(f"{base_url.rstrip('/')}/system_stats")
                if r.status_code == 200:
                    logger.info("ComfyUI is online at %s", base_url)
                    return True
        except Exception:
            pass
    return False


async def free_comfyui_vram(base_url: str) -> bool:
    """Release ComfyUI cached models and GPU memory immediately after generating images."""
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            await client.post(f"{base_url.rstrip('/')}/interrupt")
            r = await client.post(
                f"{base_url.rstrip('/')}/free",
                json={"unload_models": True, "free_memory": True},
            )
            ok = r.status_code == 200
            logger.info("ComfyUI /free -> %s", r.status_code)
            return ok
    except Exception as exc:
        logger.debug("ComfyUI /free skipped: %s", exc)
        return False


def build_flux2_klein_workflow(
    prompt: str,
    object_info: dict[str, Any],
    *,
    width: int = 1024,
    height: int = 640,
    steps: int = 4,
    seed: int | None = None,
    filename_prefix: str = "noteforge",
) -> dict[str, Any]:
    """Construct a native ComfyUI API prompt graph for FLUX.2 Klein 4B FP8 (auto-adapts to node names in /object_info)."""
    actual_seed = seed if seed is not None else random.randint(1, 2_147_483_647)

    # Pick exact latent node supported by installed ComfyUI build
    latent_cls = "EmptyFlux2LatentImage" if "EmptyFlux2LatentImage" in object_info else (
        "EmptySD3LatentImage" if "EmptySD3LatentImage" in object_info else "EmptyLatentImage"
    )
    # Pick exact scheduler node
    use_flux2_sched = "Flux2Scheduler" in object_info

    # Detect exact CLIP loader type enum (flux2 vs flux)
    clip_type = "flux2"
    try:
        clip_inputs = object_info.get("CLIPLoader", {}).get("input", {}).get("required", {})
        types_opt = clip_inputs.get("type", [[]])[0]
        if isinstance(types_opt, list) and "flux2" not in types_opt:
            clip_type = "flux" if "flux" in types_opt else (types_opt[0] if types_opt else "sd3")
    except Exception:
        pass

    wf: dict[str, Any] = {
        "1": {
            "class_type": "UNETLoader",
            "inputs": {"unet_name": DIFFUSION_MODEL, "weight_dtype": "default"},
        },
        "2": {
            "class_type": "CLIPLoader",
            "inputs": {"clip_name": TEXT_ENCODER, "type": clip_type, "device": "default"},
        },
        "3": {
            "class_type": "VAELoader",
            "inputs": {"vae_name": VAE_MODEL},
        },
        "4": {
            "class_type": "CLIPTextEncode",
            "inputs": {"text": prompt, "clip": ["2", 0]},
        },
        "5": {
            "class_type": "ConditioningZeroOut",
            "inputs": {"conditioning": ["4", 0]},
        },
        "6": {
            "class_type": latent_cls,
            "inputs": {"width": width, "height": height, "batch_size": 1},
        },
        "7": {
            "class_type": "RandomNoise",
            "inputs": {"noise_seed": actual_seed},
        },
        "8": {
            "class_type": "KSamplerSelect",
            "inputs": {"sampler_name": "euler"},
        },
        "9": (
            {
                "class_type": "Flux2Scheduler",
                "inputs": {"steps": steps, "width": width, "height": height},
            }
            if use_flux2_sched
            else {
                "class_type": "BasicScheduler",
                "inputs": {"scheduler": "simple", "steps": steps, "denoise": 1.0, "model": ["1", 0]},
            }
        ),
        "10": {
            "class_type": "CFGGuider",
            "inputs": {"cfg": 1.0, "model": ["1", 0], "positive": ["4", 0], "negative": ["5", 0]},
        },
        "11": {
            "class_type": "SamplerCustomAdvanced",
            "inputs": {
                "noise": ["7", 0],
                "guider": ["10", 0],
                "sampler": ["8", 0],
                "sigmas": ["9", 0],
                "latent_image": ["6", 0],
            },
        },
        "12": {
            "class_type": "VAEDecode",
            "inputs": {"samples": ["11", 0], "vae": ["3", 0]},
        },
        "13": {
            "class_type": "SaveImage",
            "inputs": {"filename_prefix": filename_prefix, "images": ["12", 0]},
        },
    }
    return wf


def compute_workflow_hash(wf: dict[str, Any]) -> str:
    """Stable short hash of a ComfyUI workflow graph structure (nodes + model names, excluding seed/prompt)."""
    import hashlib as _hl
    import json as _js
    stable = {}
    for k, node in sorted(wf.items()):
        inp = dict(node.get("inputs") or {})
        inp.pop("noise_seed", None)
        inp.pop("text", None)
        inp.pop("filename_prefix", None)
        stable[k] = {"class_type": node.get("class_type"), "inputs": inp}
    return _hl.sha256(_js.dumps(stable, sort_keys=True).encode("utf-8")).hexdigest()[:16]


async def generate_image_bytes(
    base_url: str,
    prompt: str,
    *,
    width: int = 1024,
    height: int = 640,
    steps: int = 4,
    seed: int | None = None,
    use_exact_prompt: bool = False,
    timeout_s: float = 180.0,
) -> bytes:
    """Queue a FLUX.2 Klein 4B image generation job on ComfyUI and return raw PNG bytes."""
    root = base_url.rstrip("/")
    async with httpx.AsyncClient(timeout=httpx.Timeout(30.0, read=60.0)) as client:
        info_r = await client.get(f"{root}/object_info")
        info_r.raise_for_status()
        object_info = info_r.json()

        if use_exact_prompt:
            clean_prompt = prompt.strip()
        else:
            # Build CLEAN, single-subject, text-free editorial illustration prompt!
            # CRITICAL: avoid words like 'diagram', 'chart', 'infographic', 'split before-vs-after', or hardcoded colors
            # because FLUX.2 Klein 4B turns those into garbled headline text and confusing abstract clutter!
            import re as _re
            base = _re.sub(r'["\'][^"\']{1,50}["\']', "", prompt).strip()
            base = _re.sub(
                r"\b(labeled|labelled|with text|showing text|words?|letters?|captions?|titles?|signs?|signage|diagram|infographic|chart|poster|slide|banner|headline|watermark)\b",
                "",
                base,
                flags=_re.IGNORECASE,
            )
            base = _re.sub(r"\s{2,}", " ", base).strip(" ,.-")
            clean_prompt = (
                f"Minimalist studio 3D matte clay editorial illustration of {base}. "
                "One clear, instantly understandable real-world physical scene on a smooth plain off-white seamless backdrop, "
                "soft diffused daylight, generous empty margins, tactile rounded shapes, clean composition. "
                "No text, no letters, no numbers, no typography, no header, no icons, no watermark, no floating UI."
            )
        wf = build_flux2_klein_workflow(clean_prompt, object_info, width=width, height=height, steps=steps, seed=seed)

        q_r = await client.post(f"{root}/prompt", json={"prompt": wf})
        if q_r.status_code != 200:
            raise RuntimeError(f"ComfyUI rejected workflow ({q_r.status_code}): {q_r.text[:300]}")
        prompt_id = q_r.json()["prompt_id"]

        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            await asyncio.sleep(1.0)
            h_r = await client.get(f"{root}/history/{prompt_id}")
            if h_r.status_code != 200:
                continue
            hist = h_r.json()
            if prompt_id not in hist:
                continue
            entry = hist[prompt_id]
            status = entry.get("status") or {}
            if status.get("status_str") == "error":
                raise RuntimeError(f"ComfyUI generation error: {str(status.get('messages'))[:300]}")
            outputs = entry.get("outputs") or {}
            for node_out in outputs.values():
                imgs = node_out.get("images") or []
                if imgs:
                    im = imgs[0]
                    v_r = await client.get(
                        f"{root}/view",
                        params={
                            "filename": im["filename"],
                            "subfolder": im.get("subfolder", ""),
                            "type": im.get("type", "output"),
                        },
                    )
                    v_r.raise_for_status()
                    return v_r.content
    raise TimeoutError(f"ComfyUI generation timed out after {timeout_s:.0f}s")


def compute_auto_image_budget(markdown_text: str, max_cap: int = 12) -> int:
    """Dynamically scale visual count to actual PDF size & section count (can exceed 3 on multi-section PDFs!)."""
    import re as _re

    skip_words = ("glossary", "reference", "contents", "table of contents", "attached visual", "appendix")
    h2s = [
        h for h in _re.findall(r"^##\s+(.+)$", markdown_text or "", flags=_re.MULTILINE)
        if not any(sw in h.lower() for sw in skip_words)
    ]
    h3s = [
        h for h in _re.findall(r"^###\s+(.+)$", markdown_text or "", flags=_re.MULTILINE)
        if not any(sw in h.lower() for sw in skip_words)
    ]
    words = len((markdown_text or "").split())
    est_pages = max(1, round(words / 280) + max(0, len(h2s) - 1) // 2)
    # Roughly 1 crisp visual per major concept (mixes labeled SVG diagrams + optional ComfyUI analogies)
    section_driven = max(len(h2s), min(len(h3s), 8))
    page_driven = max(2, min(12, round(est_pages * 0.75)))
    budget = max(section_driven, page_driven)
    return max(1, min(max(1, int(max_cap)), min(12, budget)))


async def plan_auto_illustrations(
    ollama_client: Any,
    model: str,
    topic: str,
    markdown_text: str,
    *,
    requested_count: int | None = None,  # None = AUTO (scales dynamically with PDF length!)
    max_images: int = 8,
    keep_alive: str = "5m",
) -> list[dict[str, Any]]:
    """Plan hybrid textbook visuals:
    - 'diagram_svg' for algorithms, DSA, math, tables, step flows, comparisons (crisp real text, 0 garbled pixels, 0 VRAM!)
    - 'ai_illustration' for tangible real-world analogies / physical scenes via ComfyUI (topic-specific legend, NO hardcoded blue/teal/coral!)
    """
    import json as _json
    import re as _re

    raw_headings = _re.findall(r"^(#{2,3})\s+(.+)$", markdown_text or "", flags=_re.MULTILINE)
    headings = [
        _re.sub(r"[`*_#]+", "", h).strip()
        for _, h in raw_headings
    ]
    headings = [
        h for h in headings
        if len(h) > 3 and not any(k in h.lower() for k in ("visual illustration", "glossary", "attached visual", "references", "table of contents"))
    ]
    if not headings:
        headings = [topic or "Overview"]

    budget = (
        compute_auto_image_budget(markdown_text, max_cap=max_images)
        if requested_count is None
        else max(1, min(max_images, int(requested_count)))
    )

    count_rule = (
        f"Plan between 1 and {budget} visuals scaled to how many distinct concepts exist in the document (do NOT stop at 3 when there are more concepts — cover each key concept clearly!)."
        if requested_count is None
        else f"Plan EXACTLY {budget} visuals covering the most important distinct headings."
    )
    sys_msg = (
        "You are an editorial textbook Visual Director.\n"
        "For EACH visual choose the BEST format:\n"
        '1. "diagram_svg" (PREFERRED for algorithms, search/sort, arrays, sliding window, DP tables, stacks/queues, trees, graphs, comparisons, step flows, OS/SQL/CS mechanics — renders crisp real text with ZERO garbled AI pixels!).\n'
        '   Supported svg_spec types:\n'
        '   - {"type":"comparison","title":"...","left":{"title":"...","badge":"O(n)","points":["..."],"summary":"..."},"right":{"title":"...","badge":"O(log n)","points":["..."],"summary":"..."}}\n'
        '   - {"type":"sliding_window","title":"...","values":[2,1,5,1,3,2],"left":1,"right":3,"note":"sum = 7"}\n'
        '   - {"type":"dp_table","title":"...","values":[0,1,1,2,3,5],"base":[0,1],"highlight":5,"formula":"dp[i] = dp[i-1] + dp[i-2]"}\n'
        '   - {"type":"stack_queue","title":"...","stack":["C","B","A"],"queue":["A","B","C"]}\n'
        '   - {"type":"array","title":"...","values":[2,5,8,12,16],"highlight":[2],"pointers":{"L":0,"M":2,"R":4}}\n'
        '   - {"type":"linked_list","title":"...","values":[10,20,30],"doubly":false}\n'
        '   - {"type":"tree","title":"...","values":[10,5,15,2,7,12,20],"highlight":["7"]}\n'
        '   - {"type":"graph","title":"...","nodes":["A","B","C","D"],"edges":[["A","B",2],["B","C",3],["A","D",1]],"directed":true}\n'
        '   - {"type":"concept_flow","title":"...","steps":[{"label":"Step 1","sub":"detail"},{"label":"Step 2","sub":"detail"},{"label":"Step 3","sub":"detail"}]}\n'
        '2. "ai_illustration" (ONLY for concrete real-world physical analogies — e.g. traffic officer directing cars, library card catalog, warehouse shelves, kitchen pass-through. NEVER use for abstract code, math, DFS, DP, or binary search!).\n'
        "   - Describe ONE simple, unmistakable everyday physical scene. NEVER mention text, letters, numbers, diagrams, charts, banners, or UI.\n"
        '   - Provide a topic-specific "legend" ONLY if colors encode distinct meanings in THAT exact scene (otherwise empty string ""). NEVER invent generic "incoming request / balanced path / failed node" legends unless the heading is literally about network load balancing!\n\n'
        "Output ONLY a valid JSON array (no markdown fences, no commentary). Each object:\n"
        '- "heading": exact heading text from HEADINGS\n'
        '- "kind": "diagram_svg" or "ai_illustration"\n'
        '- "caption": short clear human caption (3-7 words)\n'
        '- "svg_spec": object (required when kind is "diagram_svg")\n'
        '- "prompt": concrete everyday physical scene (required when kind is "ai_illustration")\n'
        '- "legend": "" or concise topic-specific semicolon-separated color key\n'
        f"{count_rule}"
    )
    user_msg = (
        f"TOPIC: {topic}\n"
        f"TARGET VISUAL COUNT: up to {budget}\n"
        "HEADINGS:\n" + "\n".join(f"- {h}" for h in headings[:16]) + "\n\n"
        f"DOCUMENT EXCERPT:\n{markdown_text[:4000]}"
    )

    raw_out = ""
    try:
        async for ch in ollama_client.stream_chat(
            model=model,
            messages=[
                {"role": "system", "content": sys_msg},
                {"role": "user", "content": user_msg},
            ],
            options={"temperature": 0.45, "top_p": 0.85, "num_predict": 2600},
            think=False,
            keep_alive=keep_alive,
        ):
            if ch.kind == "token":
                raw_out += ch.text
    except Exception as exc:
        logger.warning("LLM auto-illustration planner failed: %s", exc)

    # Resilient JSON parser: strips fences & trailing commas, and recovers individual objects if array truncated!
    def _parse_plan_items(txt: str) -> list[dict[str, Any]]:
        cleaned = _re.sub(r"^```(?:json)?\s*|\s*```$", "", (txt or "").strip(), flags=_re.IGNORECASE)
        cleaned = _re.sub(r",\s*([}\]])", r"\1", cleaned)
        m_arr = _re.search(r"\[[\s\S]*\]", cleaned)
        if m_arr:
            try:
                parsed = _json.loads(m_arr.group(0))
                if isinstance(parsed, list):
                    return [x for x in parsed if isinstance(x, dict)]
            except Exception as exc:
                logger.warning("Auto-illustration JSON parse warning (recovering per-object): %s", exc)
        # Object-by-object balanced brace recovery
        recovered: list[dict[str, Any]] = []
        depth = 0
        start = -1
        in_str = False
        esc = False
        for i, ch_c in enumerate(cleaned):
            if esc:
                esc = False
                continue
            if ch_c == "\\":
                esc = True
                continue
            if ch_c == '"':
                in_str = not in_str
                continue
            if in_str:
                continue
            if ch_c == "{":
                if depth == 0:
                    start = i
                depth += 1
            elif ch_c == "}":
                depth -= 1
                if depth == 0 and start != -1:
                    chunk = _re.sub(r",\s*([}\]])", r"\1", cleaned[start : i + 1])
                    try:
                        obj = _json.loads(chunk)
                        if isinstance(obj, dict) and ("heading" in obj or "svg_spec" in obj or "prompt" in obj):
                            recovered.append(obj)
                    except Exception:
                        pass
                    start = -1
        return recovered

    plan: list[dict[str, Any]] = []
    for it in _parse_plan_items(raw_out)[:budget]:
        kind = str(it.get("kind") or ("diagram_svg" if it.get("svg_spec") else "ai_illustration")).lower()
        legend = str(it.get("legend") or "").strip()
        if "incoming request" in legend.lower() and not any(
            w in f"{topic} {it.get('heading', '')}".lower()
            for w in ("load balanc", "network", "http", "api", "traffic", "proxy", "server", "hld", "url")
        ):
            legend = ""
        if kind == "diagram_svg" and isinstance(it.get("svg_spec"), dict) and it["svg_spec"].get("type"):
            plan.append({
                "heading": str(it.get("heading") or headings[0]).strip(),
                "kind": "diagram_svg",
                "caption": str(it.get("caption") or f"{it.get('heading') or topic} Diagram").strip(),
                "svg_spec": it["svg_spec"],
                "legend": "",
            })
        elif it.get("prompt"):
            plan.append({
                "heading": str(it.get("heading") or headings[0]).strip(),
                "kind": "ai_illustration",
                "caption": str(it.get("caption") or f"{topic} Visual").strip(),
                "prompt": str(it.get("prompt")).strip(),
                "legend": legend,
            })

    # Smart deterministic fallback so user NEVER waits and gets 0 visuals on a JSON hiccup!
    if not plan and headings:
        for h in headings[: min(budget, max(1, len(headings)))]:
            low = h.lower()
            if "sliding window" in low:
                spec: dict[str, Any] = {"type": "sliding_window", "title": h[:40], "values": [2, 1, 5, 1, 3, 2], "left": 1, "right": 3, "note": "Slide L & R in O(1) per step"}
            elif "dynamic" in low or "dp" in low:
                spec = {"type": "dp_table", "title": h[:40], "values": [0, 1, 1, 2, 3, 5], "base": [0, 1], "highlight": 5, "formula": "dp[i] = f(dp[i-1], dp[i-2])"}
            elif "stack" in low or "queue" in low or "dfs" in low or "bfs" in low or "traversal" in low:
                spec = {"type": "stack_queue", "title": h[:40], "stack": ["D", "B", "A"], "queue": ["A", "B", "C", "D"]}
            elif "binary" in low or "linear" in low or "search" in low or "vs" in low:
                spec = {"type": "comparison", "title": h[:40], "left": {"title": "Brute Force", "badge": "O(n)", "points": ["Check one by one", "No preprocessing"], "summary": "Simple baseline"}, "right": {"title": "Optimized", "badge": "O(log n)", "points": ["Exploit structure", "Cut search space"], "summary": "Fast at scale"}}
            else:
                spec = {"type": "concept_flow", "title": h[:40], "steps": [{"label": "Input", "sub": "Receive state"}, {"label": "Core Logic", "sub": h[:16]}, {"label": "Output", "sub": "Verify result"}]}
            plan.append({"heading": h, "kind": "diagram_svg", "caption": f"{h} Visual", "svg_spec": spec, "legend": ""})
    return plan
