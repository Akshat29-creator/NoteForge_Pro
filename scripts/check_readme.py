"""Integrity checker for NoteForge Pro README.md, docs assets, Mermaid blocks, and links."""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parent.parent
README = ROOT / "README.md"
BANNED_WORDS = ["blazing", "revolutionary", "seamless", "cutting-edge", "game-changing"]
SECRET_PATTERNS = [
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"\b(ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{30,}\b"),
    re.compile(r"\bsk-[A-Za-z0-9_-]{24,}\b"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"[A-Za-z]:\\\\Users\\\\", re.IGNORECASE),
    re.compile(r"[A-Za-z]:\\Users\\", re.IGNORECASE),
]


def _check_source_number(val_str: str, src_rel: str) -> tuple[bool, str]:
    src = ROOT / src_rel
    if not src.is_file():
        return False, f"source file missing: {src_rel}"
    raw = src.read_text(encoding="utf-8", errors="ignore")
    clean = val_str.strip().rstrip("s%BGiKM").strip()
    if clean in raw:
        return True, ""
    try:
        num = float(clean)
        if str(round(num, 2)) in raw or str(round(num, 1)) in raw or str(int(num)) in raw:
            return True, ""
    except ValueError:
        pass
    return False, f"value '{val_str}' not found in {src_rel}"


def _exists_exact_case(root: Path, rel: str) -> tuple[bool, str]:
    """Check path existence with exact case on every segment (GitHub Linux parity)."""
    cur = root
    for part in Path(rel).parts:
        if part in ("", "."):
            continue
        if part == "..":
            cur = cur.parent
            continue
        if not cur.is_dir():
            return False, f"parent missing: {rel}"
        try:
            entries = os.listdir(cur)
        except OSError:
            return False, f"unreadable: {rel}"
        if part not in entries:
            lower_map = {e.lower(): e for e in entries}
            if part.lower() in lower_map:
                return False, f"case mismatch: {rel} (actual segment: {lower_map[part.lower()]})"
            return False, f"missing: {rel}"
        cur = cur / part
    return cur.exists(), f"missing: {rel}"


def _validate_mermaid_blocks(blocks: list[str]) -> list[str]:
    env_js = os.environ.get("MERMAID_JS", "")
    mermaid_js = Path(env_js) if env_js else ROOT / "frontend" / "node_modules" / "mermaid" / "dist" / "mermaid.min.js"
    if not mermaid_js.is_file():
        return ["mermaid.min.js not found — set MERMAID_JS or run inside Docker container"]
    from playwright.sync_api import sync_playwright

    errors: list[str] = []
    html = (
        "<!doctype html><html><body>"
        f"<script>{mermaid_js.read_text(encoding='utf-8')}</script>"
        "<script>mermaid.initialize({startOnLoad:false});</script></body></html>"
    )
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=["--disable-gpu", "--no-sandbox"])
        try:
            page = browser.new_page()
            page.set_content(html, wait_until="load")
            for idx, code in enumerate(blocks, start=1):
                res = page.evaluate(
                    "async (c) => { try { await mermaid.parse(c); return {ok: true}; } catch (e) { return {ok: false, err: String(e)}; } }",
                    code,
                )
                if not res["ok"]:
                    errors.append(f"Mermaid block #{idx}: {res['err']}")
        finally:
            browser.close()
    return errors


def main() -> int:
    text = README.read_text(encoding="utf-8")
    lines = text.splitlines()
    errors: list[str] = []

    # 1. Line count cap (<= 600 lines)
    if len(lines) > 600:
        errors.append(f"README.md has {len(lines)} lines (cap is 600)")

    # 2. Banned words
    low = text.lower()
    for w in BANNED_WORDS:
        if re.search(rf"\b{re.escape(w)}\b", low):
            errors.append(f"Banned word found: '{w}'")

    # 3. Secrets & personal absolute paths
    for pat in SECRET_PATTERNS:
        m = pat.search(text)
        if m:
            errors.append(f"Secret/personal path pattern matched: {pat.pattern}")

    # 4. Relative links & images exist (exact case) + img alt attributes present
    for m in re.finditer(r'href="([^"]+)"|src="([^"]+)"|srcset="([^"]+)"', text):
        ref = m.group(1) or m.group(2) or m.group(3)
        if ref.startswith(("http://", "https://", "mailto:", "#")):
            continue
        clean = unquote(ref.split("#", 1)[0])
        if clean:
            ok, why = _exists_exact_case(ROOT, clean)
            if not ok:
                errors.append(f"Relative asset/link {why}")

    for m in re.finditer(r"!\[([^\]]*)\]\(([^)]+)\)", text):
        alt, ref = m.group(1), m.group(2)
        if not ref.startswith(("http://", "https://", "#")):
            ok, why = _exists_exact_case(ROOT, unquote(ref.split("#", 1)[0]))
            if not ok:
                errors.append(f"Markdown image {why}")
        if not alt.strip():
            errors.append(f"Markdown image missing alt text: {ref}")

    for m in re.finditer(r"<img\b[^>]*>", text):
        tag = m.group(0)
        if 'alt="' not in tag:
            errors.append(f"HTML <img> missing alt attribute: {tag[:80]}")

    for m in re.finditer(r"\[[^\]]+\]\(([^)#]+)(?:#[^)]*)?\)", text):
        ref = m.group(1).strip()
        if ref.startswith(("http://", "https://", "mailto:")):
            continue
        ok, why = _exists_exact_case(ROOT, unquote(ref))
        if not ok:
            errors.append(f"Markdown link target {why}")

    # 4b. Quick-start scripts and Makefile targets referenced exist
    for m in re.finditer(r"\bpython\s+(scripts/[A-Za-z0-9_./-]+\.py)", text):
        ok, why = _exists_exact_case(ROOT, m.group(1))
        if not ok:
            errors.append(f"Quick-start script {why}")
    makefile = ROOT / "Makefile"
    if makefile.is_file():
        mk_targets = set(re.findall(r"^([a-zA-Z0-9_-]+):", makefile.read_text(encoding="utf-8"), re.M))
        for m in re.finditer(r"`make\s+([a-zA-Z0-9_-]+)`", text):
            tgt = m.group(1)
            if tgt not in mk_targets:
                errors.append(f"Referenced Makefile target missing: {tgt}")

    # 5. Asset size caps (PNG/WebP/SVG <= 1 MB, GIF <= 8 MB)
    assets_root = ROOT / "docs" / "assets"
    if assets_root.is_dir():
        for fp in assets_root.rglob("*"):
            if not fp.is_file():
                continue
            sz = fp.stat().st_size
            cap = 8 * 1024 * 1024 if fp.suffix.lower() == ".gif" else 1 * 1024 * 1024
            if sz > cap:
                errors.append(f"Asset exceeds cap: {fp.relative_to(ROOT)} ({sz / 1024:.1f} KB)")

    # 6. Source-commented numbers verify against referenced files
    for m in re.finditer(r"([0-9][0-9.,]*)\s*(?:s/page|s|MiB|GB|KB|%|)?`?<!--\s*src:\s*([^\s>]+)\s*-->", text):
        val, src_rel = m.group(1), m.group(2)
        if src_rel.endswith(".py"):
            if not (ROOT / src_rel).is_file():
                errors.append(f"Source file missing: {src_rel}")
            continue
        ok, why = _check_source_number(val, src_rel)
        if not ok:
            errors.append(f"Source mismatch: {why}")

    # 7. CI badge check (if badge links to actions/workflows/<file>)
    for m in re.finditer(r"actions/workflows/([^/\)]+\.ya?ml)", text):
        wf = ROOT / ".github" / "workflows" / m.group(1)
        if not wf.is_file():
            errors.append(f"Badge references missing workflow: {wf.relative_to(ROOT)}")

    # 8. Mermaid parse validation
    m_blocks = re.findall(r"```mermaid\s*\n([\s\S]*?)```", text)
    if m_blocks:
        errors.extend(_validate_mermaid_blocks(m_blocks))

    summary = {
        "lines": len(lines),
        "mermaid_blocks": len(m_blocks),
        "errors": errors,
        "passed": len(errors) == 0,
    }
    print(json.dumps(summary, indent=2))
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
