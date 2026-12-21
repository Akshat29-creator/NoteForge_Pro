"""Generate and ingest a blind 12-pair side-by-side rating sheet (CSV + standalone offline HTML).

Exports randomized A/B pairs comparing baseline ("old": single-pass mock draft) vs upgraded
("new": hierarchical summarizer draft from backend.summarizer) across 12 diverse golden cases.
The blind assignment key is written separately so reviewers cannot see which column is new.

Usage:
  python scripts/make_rating_sheet.py --out-dir evals/rating_sheets/latest --seed 42
  python scripts/make_rating_sheet.py --ingest rated.csv --key rating_key.json --out summary.md
"""

from __future__ import annotations

import argparse
import csv
import html
import json
import random
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.summarizer import summarize_pipeline  # noqa: E402
from evals.run import load_golden_cases, mock_generate_for_case  # noqa: E402

PREFERRED_SAMPLE_IDS = [
    "dsa_01_binary_search",
    "dsa_05_dijkstra",
    "ml_01_logistic_regression",
    "sd_01_rate_limiter",
    "os_01_deadlock",
    "db_01_indexing",
    "net_01_tcp_handshake",
    "sql_01_window_functions",
    "hi_01_hashmap_hinglish",
    "edge_01_currency_vs_math",
    "edge_02_conflicting_multisource",
    "code_01_lru_cache_impl",
]


def _pick_12_cases(cases: list[dict[str, Any]], count: int = 12) -> list[dict[str, Any]]:
    by_id = {str(c["id"]): c for c in cases}
    picked: list[dict[str, Any]] = []
    for cid in PREFERRED_SAMPLE_IDS:
        if cid in by_id and len(picked) < count:
            picked.append(by_id[cid])
    if len(picked) < count:
        seen = {str(c["id"]) for c in picked}
        for c in cases:
            if str(c["id"]) not in seen and len(picked) < count:
                picked.append(c)
                seen.add(str(c["id"]))
    return picked[:count]


def _build_new_draft(case: dict[str, Any]) -> str:
    res = summarize_pipeline(
        [{"id": str(case["id"]), "name": str(case["title"]), "text": str(case["source_text"])}],
        title=str(case["title"]),
        summary_mode="standard",
        target_pages=max(1, int(case.get("target_pages", 2))),
        has_files=True,
    )
    return str(res.get("markdown") or "")


def _render_html(rows: list[dict[str, str]]) -> str:
    cards: list[str] = []
    for r in rows:
        pid = html.escape(r["pair_id"])
        title = html.escape(r["title"])
        cat = html.escape(r["category"])
        opt_a = html.escape(r["draft_a"])
        opt_b = html.escape(r["draft_b"])
        cards.append(
            f"""<section class="pair" data-pair="{pid}">
  <div class="pair-head">
    <span class="pid">{pid}</span>
    <h2>{title}</h2>
    <span class="cat">{cat}</span>
  </div>
  <div class="grid">
    <article class="draft"><h3>Option A</h3><pre>{opt_a}</pre></article>
    <article class="draft"><h3>Option B</h3><pre>{opt_b}</pre></article>
  </div>
  <div class="controls">
    <label><input type="radio" name="w_{pid}" value="A"> Prefer A</label>
    <label><input type="radio" name="w_{pid}" value="B"> Prefer B</label>
    <label><input type="radio" name="w_{pid}" value="tie"> Tie</label>
    <input type="text" class="note" data-field="accuracy_note" placeholder="Accuracy / grounding note">
    <input type="text" class="note" data-field="clarity_note" placeholder="Clarity / structure note">
    <input type="text" class="note" data-field="layout_note" placeholder="Layout / conciseness note">
  </div>
</section>"""
        )
    joined = "\n".join(cards)
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>NoteForge Pro — Blind Rating Sheet ({len(rows)} pairs)</title>
<style>
  :root {{ --bg:#FAF9F5; --surface:#FFFFFF; --ink:#1F1E1D; --muted:#6B675F; --line:#E8E4DA; --accent:#C2532D; }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; font-family:system-ui,-apple-system,Segoe UI,sans-serif; background:var(--bg); color:var(--ink); line-height:1.45; }}
  header {{ max-width:1180px; margin:0 auto; padding:24px 20px 12px; display:flex; justify-content:space-between; align-items:flex-end; gap:16px; border-bottom:1px solid var(--line); }}
  h1 {{ margin:0; font-size:22px; }}
  .sub {{ margin:4px 0 0; color:var(--muted); font-size:13px; }}
  button {{ background:var(--accent); color:#fff; border:0; border-radius:6px; padding:9px 14px; font-weight:600; cursor:pointer; }}
  main {{ max-width:1180px; margin:0 auto; padding:16px 20px 40px; display:grid; gap:18px; }}
  .pair {{ background:var(--surface); border:1px solid var(--line); border-radius:8px; padding:14px; }}
  .pair-head {{ display:flex; align-items:center; gap:10px; margin-bottom:10px; }}
  .pair-head h2 {{ margin:0; font-size:16px; }}
  .pid {{ font-family:ui-monospace,Consolas,monospace; font-size:12px; color:var(--muted); }}
  .cat {{ margin-left:auto; font-size:11px; color:var(--muted); border:1px solid var(--line); border-radius:4px; padding:2px 7px; }}
  .grid {{ display:grid; grid-template-columns:1fr 1fr; gap:12px; }}
  .draft {{ border:1px solid var(--line); border-radius:6px; padding:10px; background:#FCFBF8; }}
  .draft h3 {{ margin:0 0 6px; font-size:12px; color:var(--muted); text-transform:uppercase; letter-spacing:0.04em; }}
  pre {{ margin:0; white-space:pre-wrap; word-break:break-word; font-family:ui-monospace,Consolas,monospace; font-size:12px; max-height:300px; overflow:auto; }}
  .controls {{ margin-top:10px; display:flex; flex-wrap:wrap; align-items:center; gap:10px; font-size:13px; }}
  .note {{ flex:1 1 180px; padding:6px 8px; border:1px solid var(--line); border-radius:5px; font-size:12px; }}
  @media (max-width:860px) {{ .grid {{ grid-template-columns:1fr; }} }}
</style>
</head>
<body>
<header>
  <div>
    <h1>NoteForge Pro — Blind Rating Sheet</h1>
    <p class="sub">{len(rows)} randomized side-by-side pairs. Pick A, B, or Tie; ratings stay offline in your browser until you export CSV.</p>
  </div>
  <button type="button" id="exportBtn">Export Rated CSV</button>
</header>
<main>{joined}</main>
<script>
document.getElementById('exportBtn').addEventListener('click', () => {{
  const header = ['pair_id','winner','accuracy_note','clarity_note','layout_note'];
  const esc = (v) => '"' + String(v ?? '').replace(/"/g, '""') + '"';
  const lines = [header.join(',')];
  document.querySelectorAll('.pair').forEach((sec) => {{
    const pid = sec.dataset.pair;
    const chosen = sec.querySelector('input[type=radio]:checked');
    const acc = sec.querySelector('[data-field=accuracy_note]').value;
    const clr = sec.querySelector('[data-field=clarity_note]').value;
    const lay = sec.querySelector('[data-field=layout_note]').value;
    lines.push([pid, chosen ? chosen.value : '', acc, clr, lay].map(esc).join(','));
  }});
  const blob = new Blob([lines.join('\\n') + '\\n'], {{type: 'text/csv;charset=utf-8'}});
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = 'rated_sheet.csv';
  a.click();
  URL.revokeObjectURL(a.href);
}});
</script>
</body>
</html>
"""


def generate_rating_sheet(
    *,
    out_dir: Path,
    count: int = 12,
    seed: int = 42,
    cases: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Export blind CSV, standalone offline HTML form, and private unblinding key JSON."""
    all_cases = cases if cases is not None else load_golden_cases()
    picked = _pick_12_cases(all_cases, count=count)
    rng = random.Random(seed)

    csv_rows: list[dict[str, str]] = []
    key_map: dict[str, dict[str, str]] = {}
    for idx, case in enumerate(picked, start=1):
        pid = f"P{idx:02d}"
        old_md, _, _ = mock_generate_for_case(case)
        new_md = _build_new_draft(case)
        flip = bool(rng.getrandbits(1))
        if flip:
            draft_a, draft_b = new_md, old_md
            key_map[pid] = {"case_id": str(case["id"]), "A": "new", "B": "old"}
        else:
            draft_a, draft_b = old_md, new_md
            key_map[pid] = {"case_id": str(case["id"]), "A": "old", "B": "new"}
        csv_rows.append(
            {
                "pair_id": pid,
                "case_id": str(case["id"]),
                "title": str(case["title"]),
                "category": str(case.get("category") or "general"),
                "draft_a": draft_a,
                "draft_b": draft_b,
                "winner": "",
                "accuracy_note": "",
                "clarity_note": "",
                "layout_note": "",
            }
        )

    out_dir.mkdir(parents=True, exist_ok=True)
    csv_path = out_dir / "rating_sheet.csv"
    html_path = out_dir / "rating_sheet.html"
    key_path = out_dir / "rating_key.json"

    fields = ["pair_id", "case_id", "title", "category", "draft_a", "draft_b", "winner", "accuracy_note", "clarity_note", "layout_note"]
    with csv_path.open("w", encoding="utf-8", newline="") as fp:
        writer = csv.DictWriter(fp, fieldnames=fields)
        writer.writeheader()
        writer.writerows(csv_rows)

    html_path.write_text(_render_html(csv_rows), encoding="utf-8")
    key_path.write_text(json.dumps({"seed": seed, "pairs": key_map}, indent=2), encoding="utf-8")
    return {
        "pair_count": len(csv_rows),
        "csv_path": str(csv_path),
        "html_path": str(html_path),
        "key_path": str(key_path),
    }


def ingest_ratings(*, rated_csv: Path, key_json: Path, out_md: Path | None = None) -> dict[str, Any]:
    """Unblind submitted A/B ratings against rating_key.json and write a Markdown summary."""
    key_data = json.loads(key_json.read_text(encoding="utf-8"))
    pairs_key: dict[str, dict[str, str]] = key_data.get("pairs") or {}

    counts = {"new": 0, "old": 0, "tie": 0, "unrated": 0}
    details: list[dict[str, str]] = []
    with rated_csv.open("r", encoding="utf-8", newline="") as fp:
        for row in csv.DictReader(fp):
            pid = str(row.get("pair_id") or "").strip()
            pick = str(row.get("winner") or "").strip()
            meta = pairs_key.get(pid)
            if not meta:
                continue
            if pick.upper() in {"A", "B"}:
                resolved = meta[pick.upper()]
            elif pick.lower() == "tie":
                resolved = "tie"
            else:
                resolved = "unrated"
            counts[resolved] = counts.get(resolved, 0) + 1
            details.append(
                {
                    "pair_id": pid,
                    "case_id": meta.get("case_id", ""),
                    "choice": pick or "—",
                    "resolved": resolved,
                    "note": " / ".join(
                        n.strip() for n in (row.get("accuracy_note", ""), row.get("clarity_note", ""), row.get("layout_note", "")) if n.strip()
                    ),
                }
            )

    lines = [
        "# Blind Side-by-Side Rating Summary",
        "",
        f"- **Pairs scored:** {counts['new'] + counts['old'] + counts['tie']} / {len(details)}",
        f"- **New wins:** {counts['new']}",
        f"- **Old wins:** {counts['old']}",
        f"- **Ties:** {counts['tie']}",
        f"- **Unrated:** {counts['unrated']}",
        "",
        "| Pair | Case | Choice | Unblinded Winner | Notes |",
        "| --- | --- | --- | --- | --- |",
    ]
    for d in details:
        lines.append(f"| `{d['pair_id']}` | `{d['case_id']}` | {d['choice']} | **{d['resolved']}** | {d['note']} |")
    lines.extend([
        "",
        "> Note: Blind human ratings complement deterministic checks (rules engine, sandbox, layout lint); they do not override hard-metric release gates.",
        "",
    ])
    md = "\n".join(lines)
    if out_md is not None:
        out_md.parent.mkdir(parents=True, exist_ok=True)
        out_md.write_text(md, encoding="utf-8")
    return {"counts": counts, "total": len(details), "summary_md": md}


def main() -> None:
    ap = argparse.ArgumentParser(description="Generate or ingest NoteForge Pro blind A/B rating sheets")
    ap.add_argument("--out-dir", default=str(ROOT / "evals" / "rating_sheets" / "latest"))
    ap.add_argument("--count", type=int, default=12)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--ingest", default=None, help="Path to rated CSV to unblind")
    ap.add_argument("--key", default=None, help="Path to rating_key.json")
    ap.add_argument("--out", default=None, help="Path for unblinded Markdown summary")
    args = ap.parse_args()

    if args.ingest:
        if not args.key:
            ap.error("--key is required with --ingest")
        res = ingest_ratings(
            rated_csv=Path(args.ingest),
            key_json=Path(args.key),
            out_md=Path(args.out) if args.out else None,
        )
        print(res["summary_md"])
    else:
        res = generate_rating_sheet(out_dir=Path(args.out_dir), count=args.count, seed=args.seed)
        print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
