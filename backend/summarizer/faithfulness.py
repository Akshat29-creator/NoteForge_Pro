"""Sentence-level entailment / faithfulness checker, numeric match, coverage report & redundancy."""

from __future__ import annotations

import re
from typing import Any

_TAG_RE = re.compile(r"\{((?:f\d+(?:\s*,\s*f\d+)*))\}")
_NUM_RE = re.compile(r"\b\d[\d,]*(?:\.\d+)?\b")
_STOP = {"the", "and", "for", "with", "that", "this", "from", "into", "are", "was", "were", "has", "have"}


def _toks(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9]{3,}", (text or "").lower()) if t not in _STOP}


def _redundancy(md_text: str) -> float:
    """Measure bullet near-duplication within each section/layer (intentional cross-layer recaps excluded)."""
    sections: list[list[set[str]]] = [[]]
    for ln in md_text.splitlines():
        st = ln.strip()
        if re.match(r"^#{1,6}\s+", st):
            sections.append([])
        elif re.match(r"^[-*]\s+", st):
            sections[-1].append(_toks(re.sub(r"^[-*]\s+", "", st)))
    total_bullets = 0
    dupes = 0
    for sets in sections:
        total_bullets += len(sets)
        for i in range(1, len(sets)):
            if not sets[i]:
                continue
            for j in range(i):
                u = sets[i] | sets[j]
                if u and len(sets[i] & sets[j]) / len(u) >= 0.72:
                    dupes += 1
                    break
    return round(dupes / total_bullets, 3) if total_bullets >= 2 else 0.0


def check_faithfulness_and_coverage(
    markdown: str,
    facts: list[dict[str, Any]],
    source_text: str,
) -> dict[str, Any]:
    """Check sentence-level entailment against cited facts + numeric support + key-fact coverage."""
    fact_map = {str(f["id"]): str(f.get("text") or "") for f in facts}
    src_toks = _toks(source_text)
    src_nums = {n.replace(",", "") for n in _NUM_RE.findall(source_text)}

    prose = re.sub(r"```[\s\S]*?```", "", markdown or "")
    lines = [
        ln.strip()
        for ln in prose.splitlines()
        if len(ln.strip().split()) >= 5 and not ln.strip().startswith(("#", ":::", "|", "$$", "_Provenance"))
    ]

    supported = 0
    disputed: list[str] = []
    for ln in lines:
        tags = [t.strip() for grp in _TAG_RE.findall(ln) for t in grp.split(",")]
        clean_ln = _TAG_RE.sub("", ln)
        ref_txt = " ".join(fact_map.get(t, "") for t in tags) if tags else source_text
        ref_toks = _toks(ref_txt) if ref_txt else src_toks
        lt = _toks(clean_ln)
        overlap = (len(lt & ref_toks) / len(lt)) if lt else 1.0
        ln_nums = {n.replace(",", "") for n in _NUM_RE.findall(clean_ln)}
        nums_ok = all(n in src_nums or int(float(n)) <= 12 for n in ln_nums if n.replace(".", "", 1).isdigit())
        if overlap >= 0.35 and nums_ok:
            supported += 1
        else:
            disputed.append(clean_ln[:120])

    faithfulness = round(supported / len(lines), 3) if lines else 1.0

    # Key-fact coverage (importance >= 3; fall back to top-salience non-code/table facts if none rated 3)
    key_facts = [f for f in facts if int(f.get("importance", 2)) >= 3 and f.get("kind") not in {"code", "table"}]
    if not key_facts:
        key_facts = sorted(
            [f for f in facts if f.get("kind") not in {"code", "table"}],
            key=lambda x: -float(x.get("salience", 0.0)),
        )[:5]
    low_md = (markdown or "").lower()
    covered = 0
    missing_ids: list[str] = []
    for f in key_facts:
        ft = _toks(f["text"])
        if not ft or sum(1 for t in ft if t in low_md) / len(ft) >= 0.45:
            covered += 1
        else:
            missing_ids.append(str(f["id"]))
    cov_ratio = round(covered / len(key_facts), 3) if key_facts else 1.0

    src_words = max(1, len((source_text or "").split()))
    out_words = len(prose.split())
    comp_ratio = round(out_words / src_words, 3)

    return {
        "coverage": cov_ratio,
        "coverage_report": f"covered {covered}/{len(key_facts)} key facts" + (f"; missing: {', '.join(missing_ids[:6])}" if missing_ids else ""),
        "covered_count": covered,
        "key_fact_count": len(key_facts),
        "missing_fact_ids": missing_ids,
        "faithfulness": faithfulness,
        "disputed_sentences": disputed[:8],
        "compression_ratio": comp_ratio,
        "redundancy": _redundancy(prose),
    }
