"""Structured JSON-spec -> Mermaid generator with 10 CS templates, layout caps, repair loop, and fallback."""

from __future__ import annotations

import re
from typing import Any, Awaitable, Callable

MAX_NODES = 12
MAX_LABEL_LEN = 40

MERMAID_TEMPLATES: dict[str, dict[str, Any]] = {
    "architecture": {
        "kind": "flowchart",
        "direction": "LR",
        "nodes": [
            {"id": "CL", "label": "Client"},
            {"id": "LB", "label": "Load Balancer"},
            {"id": "AP", "label": "Stateless API"},
            {"id": "CA", "label": "Redis Cache"},
            {"id": "DB", "label": "Primary DB"},
        ],
        "edges": [["CL", "LB", "HTTPS"], ["LB", "AP", ""], ["AP", "CA", "lookup"], ["AP", "DB", "miss/write"]],
    },
    "request_flow": {
        "kind": "sequence",
        "participants": ["Client", "Gateway", "Service", "Store"],
        "steps": [
            {"from": "Client", "to": "Gateway", "label": "POST /request"},
            {"from": "Gateway", "to": "Service", "label": "auth + route"},
            {"from": "Service", "to": "Store", "label": "query"},
            {"from": "Store", "to": "Service", "label": "rows"},
            {"from": "Service", "to": "Client", "label": "200 OK"},
        ],
    },
    "state_machine": {
        "kind": "state",
        "transitions": [
            ["Idle", "Queued", "submit"],
            ["Queued", "Running", "slot acquired"],
            ["Running", "Done", "ok"],
            ["Running", "Failed", "error"],
            ["Failed", "Queued", "retry"],
        ],
    },
    "cache": {
        "kind": "flowchart",
        "direction": "LR",
        "nodes": [
            {"id": "APP", "label": "App"},
            {"id": "C", "label": "Cache"},
            {"id": "DB", "label": "Database"},
        ],
        "edges": [["APP", "C", "1. check"], ["C", "APP", "hit"], ["APP", "DB", "2. miss fetch"], ["APP", "C", "3. set TTL"]],
    },
    "queue": {
        "kind": "flowchart",
        "direction": "LR",
        "nodes": [
            {"id": "P", "label": "Producer"},
            {"id": "Q", "label": "Broker Queue"},
            {"id": "W1", "label": "Worker 1"},
            {"id": "W2", "label": "Worker 2"},
        ],
        "edges": [["P", "Q", "enqueue"], ["Q", "W1", "pull"], ["Q", "W2", "pull"]],
    },
    "replication": {
        "kind": "flowchart",
        "direction": "TB",
        "nodes": [
            {"id": "L", "label": "Leader (writes)"},
            {"id": "F1", "label": "Follower 1 (reads)"},
            {"id": "F2", "label": "Follower 2 (reads)"},
        ],
        "edges": [["L", "F1", "WAL sync/async"], ["L", "F2", "WAL sync/async"]],
    },
    "dfs_bfs_trace": {
        "kind": "flowchart",
        "direction": "TB",
        "nodes": [
            {"id": "A", "label": "Start A (step 1)"},
            {"id": "B", "label": "Node B (step 2)"},
            {"id": "C", "label": "Node C (step 3)"},
            {"id": "D", "label": "Goal D (step 4)"},
        ],
        "edges": [["A", "B", ""], ["A", "C", ""], ["B", "D", ""]],
    },
    "recursion_tree": {
        "kind": "flowchart",
        "direction": "TB",
        "nodes": [
            {"id": "R", "label": "f(n)"},
            {"id": "L1", "label": "f(n/2)"},
            {"id": "R1", "label": "f(n/2)"},
            {"id": "B1", "label": "base O(1)"},
            {"id": "B2", "label": "base O(1)"},
        ],
        "edges": [["R", "L1", ""], ["R", "R1", ""], ["L1", "B1", ""], ["R1", "B2", ""]],
    },
    "neural_net": {
        "kind": "flowchart",
        "direction": "LR",
        "nodes": [
            {"id": "X", "label": "Input x"},
            {"id": "H1", "label": "Linear + ReLU"},
            {"id": "H2", "label": "Linear + Norm"},
            {"id": "O", "label": "Softmax / Loss"},
        ],
        "edges": [["X", "H1", ""], ["H1", "H2", ""], ["H2", "O", ""]],
    },
    "pipeline": {
        "kind": "flowchart",
        "direction": "LR",
        "nodes": [
            {"id": "IN", "label": "Ingest"},
            {"id": "CL", "label": "Clean"},
            {"id": "TR", "label": "Transform"},
            {"id": "OUT", "label": "Store"},
        ],
        "edges": [["IN", "CL", ""], ["CL", "TR", ""], ["TR", "OUT", ""]],
    },
}


def _safe_id(raw: str) -> str:
    clean = re.sub(r"[^A-Za-z0-9_]", "_", str(raw or "N").strip())
    if not clean or clean[0].isdigit():
        clean = f"N_{clean}"
    return clean[:20]


def _safe_lbl(raw: str, max_len: int = MAX_LABEL_LEN) -> str:
    s = re.sub(r'["\[\]{}<>\r\n]+', " ", str(raw or "")).strip()
    if len(s) > max_len:
        s = s[: max_len - 1].rstrip() + "…"
    return s or "Item"


def spec_to_mermaid(spec: dict[str, Any]) -> tuple[str, list[str]]:
    """Compile a JSON diagram spec into clean, bounded Mermaid syntax (max 12 nodes, <=40 char labels)."""
    warnings: list[str] = []
    kind = str(spec.get("kind") or "flowchart").lower()

    if kind == "sequence":
        parts = [_safe_lbl(p, 24) for p in (spec.get("participants") or [])[:MAX_NODES]]
        lines = ["sequenceDiagram"]
        for p in parts:
            lines.append(f"  participant {_safe_id(p)} as {p}")
        for st in (spec.get("steps") or [])[:16]:
            src = _safe_id(st.get("from", "A"))
            dst = _safe_id(st.get("to", "B"))
            lbl = _safe_lbl(st.get("label", ""), 36)
            lines.append(f"  {src}->>{dst}: {lbl}")
        return "\n".join(lines), warnings

    if kind == "state":
        lines = ["stateDiagram-v2"]
        trs = list(spec.get("transitions") or [])
        if trs:
            first_s = _safe_id(trs[0][0])
            lines.append(f"  [*] --> {first_s}")
        for tr in trs[:16]:
            src = _safe_id(tr[0])
            dst = _safe_id(tr[1])
            lbl = f" : {_safe_lbl(tr[2], 28)}" if len(tr) > 2 and str(tr[2]).strip() else ""
            lines.append(f"  {src} --> {dst}{lbl}")
        return "\n".join(lines), warnings

    # Default: flowchart (auto direction: TB for trees/vertical/replication, else LR)
    raw_nodes = list(spec.get("nodes") or [])
    if len(raw_nodes) > MAX_NODES:
        warnings.append(f"Truncated diagram nodes from {len(raw_nodes)} to {MAX_NODES}.")
        raw_nodes = raw_nodes[:MAX_NODES]
    direction = str(spec.get("direction") or ("TB" if len(raw_nodes) >= 6 else "LR")).upper()
    if direction not in {"LR", "RL", "TB", "TD", "BT"}:
        direction = "LR"

    lines = [f"flowchart {direction}"]
    valid_ids: set[str] = set()
    for n in raw_nodes:
        nid = _safe_id(n.get("id", "N"))
        lbl = _safe_lbl(n.get("label", nid))
        valid_ids.add(nid)
        lines.append(f'  {nid}["{lbl}"]')
    for edge in (spec.get("edges") or [])[:24]:
        if len(edge) < 2:
            continue
        u, v = _safe_id(edge[0]), _safe_id(edge[1])
        if valid_ids and (u not in valid_ids or v not in valid_ids):
            continue
        lbl = _safe_lbl(edge[2], 24) if len(edge) > 2 and str(edge[2]).strip() else ""
        if lbl:
            lines.append(f'  {u} -->|"{lbl}"| {v}')
        else:
            lines.append(f"  {u} --> {v}")
    return "\n".join(lines), warnings


def _spec_to_fallback_list(spec: dict[str, Any]) -> str:
    """Clean Markdown table/list fallback if Mermaid validation fails after 2 repair rounds."""
    kind = str(spec.get("kind") or "flowchart").lower()
    if kind == "sequence":
        rows = [f"- **{s.get('from')} → {s.get('to')}:** {s.get('label', '')}" for s in (spec.get("steps") or [])]
        return "\n".join(rows)
    if kind == "state":
        rows = [f"- **{t[0]} → {t[1]}**" + (f" ({t[2]})" if len(t) > 2 and t[2] else "") for t in (spec.get("transitions") or [])]
        return "\n".join(rows)
    node_map = {_safe_id(n.get("id", "")): str(n.get("label", "")) for n in (spec.get("nodes") or [])}
    rows = []
    for e in spec.get("edges") or []:
        if len(e) >= 2:
            u = node_map.get(_safe_id(e[0]), str(e[0]))
            v = node_map.get(_safe_id(e[1]), str(e[1]))
            lbl = f" ({e[2]})" if len(e) > 2 and e[2] else ""
            rows.append(f"- **{u} → {v}**{lbl}")
    return "\n".join(rows) or "\n".join(f"- {n.get('label')}" for n in (spec.get("nodes") or []))


async def build_mermaid_with_fallback(
    spec: dict[str, Any],
    *,
    validate_fn: Callable[[str], str | None],
    repair_fn: Callable[[str, str], Awaitable[str]] | None = None,
    max_repairs: int = 2,
) -> dict[str, Any]:
    """Generate Mermaid from JSON spec, validate locally, repair up to 2 rounds, else return list fallback."""
    code, warnings = spec_to_mermaid(spec)
    err = validate_fn(code)
    rounds = 0
    capped = max(0, min(2, max_repairs))
    while err and repair_fn and rounds < capped:
        rounds += 1
        code = (await repair_fn(code, err)).strip()
        err = validate_fn(code)
    if not err:
        return {"ok": True, "format": "mermaid", "content": code, "repairs": rounds, "warnings": warnings}
    return {
        "ok": False,
        "format": "fallback_list",
        "content": _spec_to_fallback_list(spec),
        "repairs": rounds,
        "error": err,
        "warnings": warnings,
    }
