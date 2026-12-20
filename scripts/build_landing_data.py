"""Compile config/site.yaml, content/landing.yaml, themes, and optional real eval/benchmark metrics into frontend/src/data/landingContent.json."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.render.themes import list_themes  # noqa: E402


def load_real_metrics() -> list[dict[str, str]]:
    """Read ONLY real measured stats from evals/ and benchmarks/ JSON/YAML result files.
    Returns empty list when no result files exist (never fabricates numbers)."""
    results: list[dict[str, str]] = []
    for folder_name in ("evals", "benchmarks"):
        folder = ROOT / folder_name
        if not folder.is_dir():
            continue
        for fp in sorted(folder.rglob("*")):
            if not fp.is_file() or fp.suffix.lower() not in {".json", ".yaml", ".yml"}:
                continue
            try:
                raw = fp.read_text(encoding="utf-8")
                data: Any = json.loads(raw) if fp.suffix.lower() == ".json" else yaml.safe_load(raw)
                if isinstance(data, dict):
                    metrics = data.get("summary") if isinstance(data.get("summary"), dict) else data
                    for k, v in metrics.items():
                        if isinstance(v, (int, float, str)) and len(str(v)) <= 32:
                            results.append({
                                "label": str(k).replace("_", " ").title(),
                                "value": str(v),
                                "source": f"{folder_name}/{fp.relative_to(folder).as_posix()}",
                            })
            except Exception:
                continue
    return results[:8]


def build_payload() -> dict[str, Any]:
    site_cfg = yaml.safe_load((ROOT / "config" / "site.yaml").read_text(encoding="utf-8"))
    landing_cfg = yaml.safe_load((ROOT / "content" / "landing.yaml").read_text(encoding="utf-8"))
    themes = [
        {
            "id": t["id"],
            "name": t["name"],
            "tagline": t.get("tagline", ""),
            "swatch": t.get("swatch", []),
            "is_dark_page": bool(t.get("is_dark_page", False)),
            "print_warning": bool(t.get("print_warning", False)),
        }
        for t in list_themes()
    ]
    return {
        "site": site_cfg.get("site", {}),
        "links": site_cfg.get("links", {}),
        "creator_profile": site_cfg.get("creator_profile", {}),
        "landing": landing_cfg,
        "themes": themes,
        "real_metrics": load_real_metrics(),
    }


def main() -> None:
    payload = build_payload()
    out_path = ROOT / "frontend" / "src" / "data" / "landingContent.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"WROTE {out_path} ({out_path.stat().st_size} bytes, {len(payload['themes'])} themes, {len(payload['real_metrics'])} real metrics)")


if __name__ == "__main__":
    main()
