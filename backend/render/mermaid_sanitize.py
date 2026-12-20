"""Deterministic balanced-delimiter Mermaid sanitizer + strict Mermaid 11 prompt rules.

Prevents & repairs the most frequent LLM mistakes (especially qwen3.5:9b) in flowcharts and graphs:
- Unquoted labels containing (), [], {}, <br/>, :, /, ,, ;, &, #, <=, >=
- Nested brackets inside node labels (e.g. Init[Window = [], MaxSum = 0], Cond[list[i] == target])
- LaTeX $...$ math delimiters inside Mermaid labels
- Typos like 'dir TB' instead of 'direction TB'
- Reserved lowercase node id 'end' colliding with subgraph terminator
- Unquoted / untagged subgraph titles and unclosed subgraphs
- Special characters inside edge labels (|...| and -- label -->)
- Clashing style / classDef / linkStyle overrides that conflict with NoteForge themes
"""

from __future__ import annotations

import re

MERMAID_PROMPT_RULES = """STRICT MERMAID 11 RULES (must follow exactly so diagrams always render):
- Always specify direction: `flowchart TD` or `flowchart LR` (never bare `flowchart`, never `dir TB` — write `direction TB`).
- ALWAYS wrap node label text in double quotes when it contains ANY punctuation, spaces, brackets, math, or HTML:
  - Rectangle: `A["Redis Cache (Read-Through)"]`, `Init["Window = [], MaxSum = 0"]`
  - Diamond: `C{"low <= high?"}`
  - Stadium: `S(["Start"])`
  - Cylinder: `DB[("PostgreSQL / Sharded")]`
  - Circle: `U(("Client"))`
- NEVER put LaTeX `$...$` or `\\leq` inside Mermaid labels — use plain ASCII (`<=`, `>=`, `!=`, `==`, `list[i]`).
- NEVER use `end` (lowercase) as a node ID — use `EndNode` or `Done` instead (lowercase `end` is reserved for closing `subgraph`).
- ALWAYS quote edge labels with punctuation: `A -->|"HTTPS / JSON"| B` (avoid `-- text -->` with symbols).
- For `subgraph`, always give a short ID and quoted title: `subgraph sg_api ["API Layer (L7)"]` and close every `subgraph` with `end`.
- NEVER output `style`, `classDef`, or `linkStyle` lines (NoteForge styles diagrams automatically per theme).
- Never put double quotes `"` inside a label (use single quotes `'` if needed)."""

_FLOWCHART_HEADER_RE = re.compile(r"^(flowchart|graph)(?:\s+(TB|TD|BT|LR|RL))?\s*$", re.IGNORECASE)
_OTHER_HEADER_RE = re.compile(
    r"^(sequencediagram|classdiagram|erdiagram|statediagram(?:-v2)?|mindmap|timeline|gitgraph|pie|journey|gantt|quadrantchart|requirementdiagram|c4context|c4container|c4component|zenuml|sankey-beta|xychart-beta|block-beta|packet-beta|kanban|architecture-beta)",
    re.IGNORECASE,
)
_NODE_ID_CHARS = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_")
_SPECIAL_LABEL_CHARS = set("()[]{}<>:/&,;#=+$?*!@%")

_LATEX_REPLACEMENTS: list[tuple[str, str]] = [
    (r"\\leq\b|\\le\b", "<="),
    (r"\\geq\b|\\ge\b", ">="),
    (r"\\neq\b|\\ne\b", "!="),
    (r"\\times\b", "x"),
    (r"\\cdot\b", "*"),
    (r"\\to\b|\\rightarrow\b", "->"),
    (r"\\leftarrow\b", "<-"),
    (r"\\approx\b", "~="),
    (r"\\infty\b", "inf"),
    (r"\\sum\b", "sum"),
]


def _clean_label_text(lbl: str) -> str:
    """Strip LaTeX $ wrappers / commands and replace inner double quotes that break Mermaid parsing."""
    s = lbl.strip()
    # Replace smart quotes & Unicode math symbols
    s = (
        s.replace("\u201c", "'")
        .replace("\u201d", "'")
        .replace("\u2018", "'")
        .replace("\u2019", "'")
        .replace("\u2264", "<=")
        .replace("\u2265", ">=")
        .replace("\u2260", "!=")
    )
    # Remove LaTeX $...$ wrappers (keep math content inside)
    if "$" in s:
        s = s.replace("$$", "").replace("$", "")
    for pat, repl in _LATEX_REPLACEMENTS:
        s = re.sub(pat, repl, s)
    # Preserve <br/> / <br> tags, neutralize stray double quotes
    s = s.replace('"', "'")
    return s.strip()


def _needs_quoting(lbl: str) -> bool:
    if not lbl:
        return False
    return any(ch in _SPECIAL_LABEL_CHARS for ch in lbl)


def _format_quoted(lbl: str, *, always: bool = False) -> str:
    cleaned = _clean_label_text(lbl)
    if always or _needs_quoting(cleaned):
        return f'"{cleaned}"'
    return cleaned


def _find_matching_delimiter(text: str, start: int, open_ch: str, close_ch: str) -> int:
    """Find matching close delimiter at depth 0, respecting quotes and nested pairs. Returns -1 if not found."""
    depth = 0
    in_quote = False
    i = start
    n = len(text)
    while i < n:
        ch = text[i]
        if ch == '"' and (i == 0 or text[i - 1] != "\\"):
            in_quote = not in_quote
        elif not in_quote:
            if ch == open_ch:
                depth += 1
            elif ch == close_ch:
                depth -= 1
                if depth == 0:
                    return i
        i += 1
    return -1


def _find_matching_shape_closer(text: str, start: int, open_ch: str, close_ch: str, close_two: str) -> int:
    """For 2-char node shapes like ((...)), ([...]), [[...]], [(...)], {{...}}, track nested delimiters
    so e.g. U((User (Web))) stops at the OUTER '))', not inside '(Web)))'."""
    depth = 0
    in_quote = False
    i = start
    n = len(text)
    while i < n:
        ch = text[i]
        if ch == '"' and (i == 0 or text[i - 1] != "\\"):
            in_quote = not in_quote
        elif not in_quote:
            if ch == open_ch:
                depth += 1
            elif ch == close_ch:
                if depth == 0 and text[i : i + 2] == close_two:
                    return i
                if depth > 0:
                    depth -= 1
        i += 1
    return -1


def _match_node_shape(line: str, pos: int) -> tuple[str, str, str, int] | None:
    """At pos right after a node ID, parse Mermaid node shape using balanced delimiters.

    Returns (open_delim, inner_label, close_delim, end_index) or None.
    """
    n = len(line)
    if pos >= n:
        return None
    two = line[pos : pos + 2]
    one = line[pos]

    # Order matters: check 2-char openers before 1-char openers, with balanced inner nesting!
    if two == "([":
        end_idx = _find_matching_shape_closer(line, pos + 2, "[", "]", "])")
        if end_idx != -1:
            return ("([", line[pos + 2 : end_idx], "])", end_idx + 2)
    if two == "[[":
        end_idx = _find_matching_shape_closer(line, pos + 2, "[", "]", "]]")
        if end_idx != -1:
            return ("[[", line[pos + 2 : end_idx], "]]", end_idx + 2)
    if two == "[(":
        end_idx = _find_matching_shape_closer(line, pos + 2, "(", ")", ")]")
        if end_idx != -1:
            return ("[(", line[pos + 2 : end_idx], ")]", end_idx + 2)
    if two == "((":
        end_idx = _find_matching_shape_closer(line, pos + 2, "(", ")", "))")
        if end_idx != -1:
            return ("((", line[pos + 2 : end_idx], "))", end_idx + 2)
    if two == "{{":
        end_idx = _find_matching_shape_closer(line, pos + 2, "{", "}", "}}")
        if end_idx != -1:
            return ("{{", line[pos + 2 : end_idx], "}}", end_idx + 2)

    if one == "[":
        # Balanced scan so Init[Window = [], MaxSum = 0] or Cond[list[i] == target] stays intact!
        end_idx = _find_matching_delimiter(line, pos, "[", "]")
        if end_idx != -1:
            return ("[", line[pos + 1 : end_idx], "]", end_idx + 1)
    if one == "{":
        end_idx = _find_matching_delimiter(line, pos, "{", "}")
        if end_idx != -1:
            return ("{", line[pos + 1 : end_idx], "}", end_idx + 1)
    if one == "(":
        end_idx = _find_matching_delimiter(line, pos, "(", ")")
        if end_idx != -1:
            return ("(", line[pos + 1 : end_idx], ")", end_idx + 1)
    return None


def _sanitize_flowchart_line(line: str) -> str:
    """Scan a flowchart line left-to-right, fixing reserved 'end' node IDs, node shapes, and edge labels."""
    # First normalize `-- label text -->` when label contains special chars (outside quotes)
    def _fix_dash_edge(m: re.Match[str]) -> str:
        raw_lbl = m.group(1).strip()
        if raw_lbl.startswith('"') and raw_lbl.endswith('"'):
            inner = _clean_label_text(raw_lbl[1:-1])
            return f'-->|"{inner}"|'
        cleaned = _clean_label_text(raw_lbl)
        if _needs_quoting(cleaned):
            return f'-->|"{cleaned}"|'
        return f" -- {cleaned} -->"

    line = re.sub(
        r"\s+--\s+(?!>)([^\n]+?)\s+-->",
        _fix_dash_edge,
        line,
    )

    out: list[str] = []
    i = 0
    n = len(line)
    # Preserve leading indentation
    while i < n and line[i] in (" ", "\t"):
        out.append(line[i])
        i += 1

    while i < n:
        ch = line[i]

        # Pipe edge label: |...|
        if ch == "|":
            end_pipe = line.find("|", i + 1)
            if end_pipe != -1:
                inner = line[i + 1 : end_pipe]
                # Leave already-quoted labels cleaned
                if len(inner) >= 2 and inner.startswith('"') and inner.endswith('"'):
                    out.append(f'|"{_clean_label_text(inner[1:-1])}"|')
                else:
                    cleaned = _clean_label_text(inner)
                    if _needs_quoting(cleaned):
                        out.append(f'|"{cleaned}"|')
                    else:
                        out.append(f"|{cleaned}|")
                i = end_pipe + 1
                continue

        # Potential identifier (node ID or keyword)
        if ch in _NODE_ID_CHARS:
            j = i
            while j < n and line[j] in _NODE_ID_CHARS:
                j += 1
            ident = line[i:j]

            # Standalone `end` keyword on flowchart line is handled at block level; here if attached to shape/arrow rename it
            shape = _match_node_shape(line, j)
            if shape is not None:
                open_d, inner, close_d, end_idx = shape
                safe_id = "EndNode" if ident == "end" else ident
                # Already quoted label? Just normalize inner content
                stripped_inner = inner.strip()
                if len(stripped_inner) >= 2 and stripped_inner.startswith('"') and stripped_inner.endswith('"'):
                    norm = _clean_label_text(stripped_inner[1:-1])
                    out.append(f'{safe_id}{open_d}"{norm}"{close_d}')
                else:
                    norm = _clean_label_text(inner)
                    # Always quote if special chars or nested delimiters/spaces with punctuation
                    if _needs_quoting(norm):
                        out.append(f'{safe_id}{open_d}"{norm}"{close_d}')
                    else:
                        out.append(f"{safe_id}{open_d}{norm}{close_d}")
                i = end_idx
                continue

            # Bare `end` node used in edges (e.g. `Found --> end` or `end --> Next`), NOT standalone `end`
            if ident == "end" and line.strip() != "end":
                prev_ok = (i == 0 or line[:i].rstrip().endswith(("-->", "-.->", "==>", "->", "---", "|", "&")))
                next_ok = line[j:].lstrip().startswith(("-->", "-.->", "==>", "->", "---", "&", ":::", ";"))
                if prev_ok or next_ok:
                    out.append("EndNode")
                    i = j
                    continue

            out.append(ident)
            i = j
            continue

        # Double-quoted stray segment (keep intact)
        if ch == '"':
            end_q = line.find('"', i + 1)
            if end_q != -1:
                out.append(line[i : end_q + 1])
                i = end_q + 1
                continue

        out.append(ch)
        i += 1

    return "".join(out)


def sanitize_mermaid_code(code: str) -> str:
    """Deterministically repair common LLM Mermaid syntax mistakes and strip clashing inline style lines."""
    raw_text = (code or "").replace("\r\n", "\n").strip()
    # Strip accidental outer markdown fences if passed in
    raw_text = re.sub(r"^```(?:mermaid)?\s*\n?", "", raw_text, flags=re.IGNORECASE)
    raw_text = re.sub(r"\n?```\s*$", "", raw_text).strip()
    if not raw_text:
        return ""

    # Normalize global smart quotes & stray Unicode arrows outside comments
    raw_text = (
        raw_text.replace("\u201c", '"')
        .replace("\u201d", '"')
        .replace("\u2018", "'")
        .replace("\u2019", "'")
    )

    lines = raw_text.splitlines()
    # Detect diagram family from first non-comment, non-empty line
    header_idx = -1
    is_flowchart = False
    for idx, ln in enumerate(lines):
        st = ln.strip()
        if not st or st.startswith("%%"):
            continue
        header_idx = idx
        hm = _FLOWCHART_HEADER_RE.match(st)
        if hm:
            is_flowchart = True
            kw = hm.group(1).lower()
            direction = (hm.group(2) or "TD").upper()
            lines[idx] = f"{kw} {direction}"
        elif _OTHER_HEADER_RE.match(st):
            is_flowchart = False
        break

    out_lines: list[str] = []
    sg_depth = 0
    sg_counter = 0

    for idx, raw in enumerate(lines):
        st = raw.strip()
        # 1. Strip clashing style / classDef / linkStyle directives
        if re.match(r"^(?:style|classDef|linkStyle)\s+", st, flags=re.IGNORECASE):
            continue
        if st.startswith("%%{init:") and "%%" in st[3:]:
            # Drop inline init overrides so NoteForge theme variables stay consistent
            continue
        if idx == header_idx or not st or st.startswith("%%"):
            out_lines.append(raw)
            continue

        if is_flowchart:
            # 2. Fix common typo 'dir TB' -> 'direction TB'
            if re.match(r"^dir\s+(TB|TD|BT|LR|RL)\s*$", st, flags=re.IGNORECASE):
                out_lines.append(re.sub(r"\bdir\b", "direction", raw, count=1, flags=re.IGNORECASE))
                continue

            # 3. Normalize subgraph declarations & track nesting depth
            if re.match(r"^subgraph\b", st, flags=re.IGNORECASE):
                sg_depth += 1
                indent = raw[: len(raw) - len(raw.lstrip())]
                rest = st[len("subgraph") :].strip()
                # Case A: subgraph ID [Title]
                m_id_title = re.match(r"^([A-Za-z0-9_]+)\s*\[([\s\S]+)\]\s*$", rest)
                if m_id_title:
                    sg_id = m_id_title.group(1)
                    title = m_id_title.group(2).strip()
                    if title.startswith('"') and title.endswith('"'):
                        title = _clean_label_text(title[1:-1])
                    else:
                        title = _clean_label_text(title)
                    out_lines.append(f'{indent}subgraph {sg_id} ["{title}"]')
                    continue
                # Case B: subgraph "Title"
                if rest.startswith('"') and rest.endswith('"'):
                    sg_counter += 1
                    title = _clean_label_text(rest[1:-1])
                    out_lines.append(f'{indent}subgraph sg_{sg_counter} ["{title}"]')
                    continue
                # Case C: subgraph Bare Title (with spaces or punctuation)
                if any(ch in rest for ch in (" ", "(", ")", "/", ":", "-", ",")):
                    sg_counter += 1
                    title = _clean_label_text(rest)
                    out_lines.append(f'{indent}subgraph sg_{sg_counter} ["{title}"]')
                    continue
                out_lines.append(raw)
                continue

            if st == "end":
                if sg_depth > 0:
                    sg_depth -= 1
                    out_lines.append(raw)
                # Drop stray unmatched standalone `end`
                continue

            # Replace Unicode comparison arrows outside/inside labels cleanly
            cleaned_raw = (
                raw.replace("\u2192", "-->")
                .replace("\u2264", "<=")
                .replace("\u2265", ">=")
                .replace("\u2260", "!=")
            )
            # Repair flowchart node labels, diamonds, nested brackets, edges & reserved 'end' node ID
            out_lines.append(_sanitize_flowchart_line(cleaned_raw))
        else:
            # Non-flowchart diagrams (sequenceDiagram, classDiagram, erDiagram, mindmap, etc.):
            # preserve grammar carefully; only drop style lines (handled above) and normalize smart quotes.
            out_lines.append(raw)

    # Auto-close any unclosed subgraph blocks
    while sg_depth > 0:
        out_lines.append("end")
        sg_depth -= 1

    return "\n".join(out_lines)


def sanitize_mermaid_blocks_in_markdown(md_text: str) -> tuple[str, int]:
    """Sanitize every fenced ```mermaid block inside a Markdown document.

    Returns (updated_markdown, number_of_blocks_modified).
    """
    changed = 0

    def _repl(m: re.Match[str]) -> str:
        nonlocal changed
        orig = m.group(1)
        fixed = sanitize_mermaid_code(orig)
        if fixed.strip() != orig.strip():
            changed += 1
        return f"```mermaid\n{fixed}\n```"

    updated = re.sub(r"```mermaid\s*\n([\s\S]*?)```", _repl, md_text or "", flags=re.IGNORECASE)
    return updated, changed
