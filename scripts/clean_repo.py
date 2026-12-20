"""Recursive repository cleanup script (DEFAULT: DRY RUN).

Scans recursively for:
  - unreferenced files under samples/ (rglob("*"))
  - regenerated build artifacts (dist-landing/, frontend/dist/, frontend/dist-admin/)
  - frontend/node_modules/ (reinstalled cleanly in Docker)
  - Python & tool caches (__pycache__, .pytest_cache, .mypy_cache, .ruff_cache)
  - stray logs / temp files and obsolete phase-1 test Dockerfile

Strictly protects:
  - source code, prompts/, themes/, config/, docs/, tests/, tests/fixtures/, kb/,
    fixture_ml_lecture_10pages.pdf, backups/, .env, data/ (handled by reset_all.py)
"""

from __future__ import annotations

import argparse
import os
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

PROTECTED_NAMES = {
    "fixture_ml_lecture_10pages.pdf",
}

REF_SCAN_DIRS = (
    "backend",
    "worker",
    "noteforge",
    "frontend/src",
    "scripts",
    "tests",
    "docs",
    "config",
    "content",
    "prompts",
    "themes",
    "kb",
    "evals",
    "migrations",
    "docker",
)

REF_SCAN_FILES = (
    "README.md",
    "Makefile",
    "Dockerfile",
    "docker-compose.yml",
    "pyproject.toml",
    "start.bat",
    "start_lan.bat",
    "eval.bat",
)


def _format_size(num: int) -> str:
    if num < 1024:
        return f"{num} B"
    if num < 1024 * 1024:
        return f"{num / 1024:.1f} KB"
    return f"{num / (1024 * 1024):.2f} MB"


def _dir_size(path: Path) -> tuple[int, int]:
    total = 0
    count = 0
    if path.is_file():
        return path.stat().st_size, 1
    for p in path.rglob("*"):
        if p.is_file():
            try:
                total += p.stat().st_size
                count += 1
            except OSError:
                pass
    return total, count


def _collect_reference_corpus() -> str:
    parts: list[str] = []
    skip_parts = {"__pycache__", "node_modules", ".pytest_cache", ".mypy_cache", ".ruff_cache", "dist", "dist-admin", "dist-landing"}
    text_exts = {".py", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".css", ".html", ".md", ".yaml", ".yml", ".json", ".toml", ".sh", ".ps1", ".bat", ".ini"}
    for fname in REF_SCAN_FILES:
        fp = ROOT / fname
        if fp.is_file():
            try:
                parts.append(fp.read_text(encoding="utf-8", errors="ignore"))
            except OSError:
                pass
    for dname in REF_SCAN_DIRS:
        d = ROOT / dname
        if not d.is_dir():
            continue
        for fp in d.rglob("*"):
            if not fp.is_file():
                continue
            if any(sp in fp.parts for sp in skip_parts):
                continue
            if fp.suffix.lower() not in text_exts:
                continue
            try:
                parts.append(fp.read_text(encoding="utf-8", errors="ignore"))
            except OSError:
                pass
    return "\n".join(parts)


def collect_candidates() -> list[tuple[Path, str, int, int]]:
    """Return list of (path, reason, size_bytes, file_count)."""
    candidates: list[tuple[Path, str, int, int]] = []
    corpus = _collect_reference_corpus()

    # 1. Recursive unreferenced files in samples/
    samples_dir = ROOT / "samples"
    if samples_dir.is_dir():
        for fp in sorted(samples_dir.rglob("*")):
            if not fp.is_file():
                continue
            if fp.name in PROTECTED_NAMES:
                continue
            rel = fp.relative_to(ROOT).as_posix()
            # Keep if filename or relative path appears anywhere in code/tests/docs/config
            if fp.name in corpus or rel in corpus:
                continue
            sz = fp.stat().st_size
            candidates.append((fp, "unreferenced sample", sz, 1))

    # 2. Build artifacts & node_modules (regenerated inside Docker)
    for rel_dir, reason in [
        ("dist-landing", "build artifact (regenerated in Docker)"),
        ("frontend/dist", "build artifact (regenerated in Docker)"),
        ("frontend/dist-admin", "build artifact (regenerated in Docker)"),
        ("frontend/node_modules", "node_modules (reinstalled in Docker)"),
    ]:
        p = ROOT / rel_dir
        if p.exists():
            sz, cnt = _dir_size(p)
            candidates.append((p, reason, sz, cnt))

    # 3. Caches (recursive, skipping frontend/node_modules & data/ & backups/)
    cache_names = {"__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache"}
    skip_roots = {"backups", "data", "node_modules"}
    seen_dirs: set[Path] = set()
    for root_dir, dirnames, _filenames in os.walk(ROOT):
        rp = Path(root_dir)
        # Do not descend into protected/already-queued dirs
        pruned = []
        for dn in sorted(dirnames):
            child = rp / dn
            if dn in skip_roots or child in seen_dirs:
                continue
            if dn in cache_names:
                sz, cnt = _dir_size(child)
                candidates.append((child, "cache", sz, cnt))
                seen_dirs.add(child)
                continue
            pruned.append(dn)
        dirnames[:] = pruned

    # 4. Obsolete Phase 1 test Dockerfile & stray logs at repo root
    p1_df = ROOT / "docker" / "Dockerfile.phase1test"
    if p1_df.is_file():
        candidates.append((p1_df, "obsolete Phase 1 temp Dockerfile", p1_df.stat().st_size, 1))

    for fp in sorted(ROOT.glob("*.log")):
        candidates.append((fp, "stray log", fp.stat().st_size, 1))

    return candidates


def main() -> int:
    parser = argparse.ArgumentParser(description="Clean unreferenced samples, build outputs, and caches (default DRY RUN).")
    parser.add_argument("--apply", action="store_true", help="Actually delete after confirmation (still prompts unless --yes).")
    parser.add_argument("--yes", action="store_true", help="Skip interactive CLEAN confirmation (CI only).")
    args = parser.parse_args()

    items = collect_candidates()
    total_bytes = sum(sz for _, _, sz, _ in items)
    total_files = sum(cnt for _, _, _, cnt in items)

    print("=== NoteForge Pro — clean_repo (DRY RUN)" if not args.apply else "=== NoteForge Pro — clean_repo (APPLY)")
    print(f"Found {len(items)} candidate entries ({total_files} files, {_format_size(total_bytes)} total):\n")
    for path, reason, sz, cnt in items:
        rel = path.relative_to(ROOT).as_posix()
        suffix = f" ({cnt} files)" if path.is_dir() else ""
        print(f"  [{reason}] {rel}{suffix} — {_format_size(sz)}")

    print("\nProtected (never deleted): fixture_ml_lecture_10pages.pdf, tests/fixtures/, prompts/, themes/, config/, docs/, kb/, backups/, .env, data/")
    print(f"TOTAL TO REMOVE: {total_files} files, {_format_size(total_bytes)}")

    if not args.apply:
        print("\nDRY RUN complete. Nothing was deleted.")
        return 0

    if not items:
        print("\nNothing to delete.")
        return 0

    if not args.yes:
        ans = input("\nType CLEAN to permanently delete the entries above: ").strip()
        if ans != "CLEAN":
            print("Aborted. Nothing was deleted.")
            return 1

    removed = 0
    for path, _reason, _sz, _cnt in items:
        if path.is_dir():
            shutil.rmtree(path)
        elif path.exists():
            path.unlink()
        removed += 1

    print(f"Removed {removed} entries.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
