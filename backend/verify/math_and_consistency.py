"""Deterministic validators & repairs for:
- Pandoc dollar rule (currency vs math) + full KaTeX extraction & auto-repair
- Python-computed numeric examples (Little's Law, scaling/capacity) + cross-section contradiction checks
- Meta-phrase ban & Assumed values callout consolidation
- SQL dialect linting (PostgreSQL inline ENUM, MySQL/Postgres mismatch, undefined tables)
"""

from __future__ import annotations

import math
import re
from typing import Any

# Matches inline $...$ allowing backslash-escaped \$ inside math (fixes page-3 cost line!).
INLINE_MATH_RE = re.compile(r"(?<!\\)(?<!\$)\$(?!\s)((?:\\.|[^\$\n])+?)(?<!\s)\$(?!\$)")
BLOCK_MATH_RE = re.compile(r"(?m)^[ \t]*\$\$(?!\$)([\s\S]+?)(?<!\$)\$\$[ \t]*$")

# Pandoc rule: $ followed by a digit (optionally comma/dot/suffix) without LaTeX commands is currency.
_LATEX_HINT_RE = re.compile(r"\\[a-zA-Z]+|[_^{}]|=|\\times|\\div|\\frac|\\text")
_CURRENCY_RE = re.compile(r"(?<!\\)\$(\d[\d,]*(?:\.\d{1,2})?(?:[KMBkmb])?(?:/[a-zA-Z]+)*)")

META_PHRASE_PATTERNS: list[tuple[str, str]] = [
    (r"\bno\b[^.\n]{0,40}\b(?:in|from)\s+the\s+prompt\b[^.\n]*\.?", "in the prompt"),
    (r"\bin\s+the\s+prompt\b", "in the prompt"),
    (r"\b(?:was|were)\s+provided\b", "was provided"),
    (r"\bthe\s+source\s+(?:says|states|mentions|notes)\b", "the source says"),
    (r"\bas\s+an\s+ai(?:\s+language\s+model)?\b", "as an AI"),
    (r"\baccording\s+to\s+the\s+prompt\b", "according to the prompt"),
    (r"\buser(?:'s)?\s+prompt\b", "user prompt"),
    (r"\bbased\s+on\s+the\s+given\s+prompt\b", "based on the given prompt"),
]


def is_currency_span(inner: str) -> bool:
    """Pandoc dollar rule: treat '$50', '$1,000', '$500/month', and '$50/mo = **$1,000' as currency, not math."""
    s = (inner or "").strip()
    if not s:
        return True
    # Any markdown bold markers inside mean prose currency pair, never LaTeX
    if "**" in s:
        return True
    if _LATEX_HINT_RE.search(s) and not (re.match(r"^\d", s) and not re.search(r"\\[a-zA-Z]+|[_^{}]", s)):
        return False
    # Starts with a digit and has no LaTeX commands/subscripts/superscripts
    if re.match(r"^\d", s) and not re.search(r"\\[a-zA-Z]+|[_^{}]", s):
        return True
    return False


def _sanitize_math_inner(inner: str) -> tuple[str, bool]:
    """Repair common KaTeX issues (like raw currency \\$ or unmatched braces); return (fixed, repaired_flag)."""
    repaired = False
    s = inner.strip()
    # Replace bare \$ inside math with \text{\$}? KaTeX supports \$ in math mode, but \text{\$} renders crisply everywhere!
    if r"\$" in s:
        s = s.replace(r"\$", r"\text{\$}")
        repaired = True
    # Balance curly braces if off by 1-2
    opens = s.count("{") - s.count(r"\{")
    closes = s.count("}") - s.count(r"\}")
    if opens > closes:
        s = s + ("}" * (opens - closes))
        repaired = True
    elif closes > opens:
        extra = closes - opens
        for _ in range(extra):
            idx = s.rfind("}")
            if idx >= 0:
                s = s[:idx] + s[idx + 1 :]
        repaired = True
    return s, repaired


def _latex_to_plain_fallback(expr: str) -> str:
    s = expr.replace(r"\text{\$}", "$").replace(r"\$", "$")
    s = re.sub(r"\\text\{([^}]*)\}", r"\1", s)
    s = s.replace(r"\times", "×").replace(r"\cdot", "·").replace(r"\lceil", "⌈").replace(r"\rceil", "⌉")
    s = s.replace(r"\lambda", "λ").replace(r"\le", "≤").replace(r"\ge", "≥").replace(r"\approx", "≈")
    s = re.sub(r"\\([a-zA-Z]+)", r"\1", s)
    return re.sub(r"\s+", " ", s).strip()


def extract_and_validate_math(md_text: str) -> dict[str, Any]:
    """Count EVERY block + inline formula, respect Pandoc currency rule, auto-repair or fall back to plain text."""
    total = 0
    repaired = 0
    fallbacks = 0
    issues: list[dict[str, str]] = []
    formulas: list[str] = []

    # Protect fenced code blocks so shell variables / bash $VAR are untouched
    parts = re.split(r"(```[\s\S]*?```)", md_text or "")
    for pi in range(0, len(parts), 2):
        seg = parts[pi]

        def _check_block(m: re.Match[str]) -> str:
            nonlocal total, repaired, fallbacks
            raw = m.group(1)
            if not raw.strip():
                return m.group(0)
            total += 1
            fixed, did_rep = _sanitize_math_inner(raw)
            # Detect still-corrupted backslashes/environments
            if fixed.count(r"\begin{") != fixed.count(r"\end{"):
                fallbacks += 1
                issues.append({"kind": "katex_fallback", "expr": raw[:80], "message": "Unbalanced LaTeX environment; fell back to plain text."})
                return _latex_to_plain_fallback(raw)
            if did_rep:
                repaired += 1
            formulas.append(fixed)
            return f"$$\n{fixed}\n$$"

        def _check_inline(m: re.Match[str]) -> str:
            nonlocal total, repaired, fallbacks
            raw = m.group(1)
            if is_currency_span(raw):
                return m.group(0)  # Leave currency spans untouched; handled by currency escaper
            total += 1
            fixed, did_rep = _sanitize_math_inner(raw)
            # If someone put raw unescaped $ between digits inside inline math, fall back safely
            if re.search(r"(?<!\\)\$\d", fixed):
                fallbacks += 1
                issues.append({"kind": "katex_fallback", "expr": raw[:80], "message": "Currency inside math delimiter; converted to plain text."})
                return _latex_to_plain_fallback(raw)
            if did_rep:
                repaired += 1
            formulas.append(fixed)
            return f"${fixed}$"

        seg = BLOCK_MATH_RE.sub(_check_block, seg)
        seg = INLINE_MATH_RE.sub(_check_inline, seg)
        parts[pi] = seg

    return {
        "markdown": "".join(parts),
        "total": total,
        "repaired": repaired,
        "fallbacks": fallbacks,
        "formulas": formulas,
        "issues": issues,
    }


def detect_currency_spans(text: str) -> list[str]:
    """Return currency literals like '$50', '$500,000/month' (Pandoc dollar rule)."""
    clean = re.sub(r"```[\s\S]*?```", "", text or "")
    # Mask math blocks first so \$50 inside math is not double-reported
    clean = BLOCK_MATH_RE.sub("", clean)
    clean = INLINE_MATH_RE.sub(lambda m: "" if not is_currency_span(m.group(1)) else m.group(0), clean)
    return [f"${m.group(1)}" for m in _CURRENCY_RE.finditer(clean)]


def compute_capacity_numbers(
    *,
    target_rps: float = 10_000,
    instance_rps: float = 500,
    avg_latency_ms: float = 50,
    cost_per_instance_month: float = 50,
) -> dict[str, Any]:
    """Compute exact scaling & Little's Law numbers in Python (never leave arithmetic to the LLM!)."""
    w_sec = avg_latency_ms / 1000.0
    concurrency_total = target_rps * w_sec  # Little's Law: L = lambda * W
    concurrency_per_inst = instance_rps * w_sec
    instances_needed = max(1, math.ceil(target_rps / max(1.0, instance_rps)))
    monthly_cost = instances_needed * cost_per_instance_month
    return {
        "target_rps": int(target_rps),
        "instance_rps": int(instance_rps),
        "avg_latency_ms": float(avg_latency_ms),
        "w_sec": round(w_sec, 4),
        "concurrency_total": round(concurrency_total, 2),
        "concurrency_per_instance": round(concurrency_per_inst, 2),
        "instances_needed": instances_needed,
        "cost_per_instance_month": float(cost_per_instance_month),
        "monthly_cost_usd": round(monthly_cost, 2),
        "summary_markdown": (
            f"- Target throughput ($\\lambda$): **{int(target_rps):,} req/s**\n"
            f"- Average latency ($W$): **{avg_latency_ms:g} ms** ({w_sec:g} s)\n"
            f"- Required concurrency ($L = \\lambda \\times W$): **{int(target_rps):,} × {w_sec:g} = {concurrency_total:,.0f} in-flight requests**\n"
            f"- Single-instance capacity: **{int(instance_rps):,} req/s** ({concurrency_per_inst:,.0f} concurrent requests)\n"
            f"- Instances required ($N = \\lceil {int(target_rps):,} / {int(instance_rps):,} \\rceil$): **{instances_needed:,} instances**\n"
            f"- Estimated monthly compute cost: {instances_needed:,} × ${cost_per_instance_month:,.0f}/mo = **${monthly_cost:,.0f}/month**"
        ),
    }


def _parse_num(s: str) -> float | None:
    try:
        clean = s.replace(",", "").strip().lower()
        mult = 1.0
        if clean.endswith("k"):
            mult, clean = 1_000.0, clean[:-1]
        elif clean.endswith("m"):
            mult, clean = 1_000_000.0, clean[:-1]
        return float(clean) * mult
    except ValueError:
        return None


def check_numeric_consistency(md_text: str) -> list[dict[str, Any]]:
    """Detect same quantity stated with conflicting numbers across sections (e.g. throughput per instance)."""
    patterns: dict[str, list[str]] = {
        "throughput_per_instance_rps": [
            r"([\d,]+(?:\.\d+)?[kKmM]?)\s*(?:rps|req/sec|req/s|requests?\s+per\s+second)\s+(?:per|for\s+one|each)\s+(?:service\s+)?instance",
            r"(?:baseline\s+)?throughput\s+per\s+instance[^:\n]{0,30}:\s*\$?([\d,]+(?:\.\d+)?[kKmM]?)\s*(?:\\text\{)?\s*(?:rps|req/sec|req/s)",
            r"per\s+instance[^.\n]{0,25}([\d,]+(?:\.\d+)?[kKmM]?)\s*(?:rps|req/sec|req/s)",
        ],
        "availability_pct": [
            r"availability[^:\n]{0,20}:\s*([\d.]+)\s*%",
        ],
    }
    clean = re.sub(r"```[\s\S]*?```", "", md_text or "")
    conflicts: list[dict[str, Any]] = []
    for metric, pats in patterns.items():
        found: list[tuple[float, str]] = []
        for pat in pats:
            for m in re.finditer(pat, clean, flags=re.IGNORECASE):
                val = _parse_num(m.group(1))
                if val is not None:
                    excerpt = re.sub(r"\s+", " ", m.group(0)).strip()[:100]
                    found.append((val, excerpt))
        uniq_vals = sorted({round(v, 4) for v, _ in found})
        if len(uniq_vals) >= 2:
            lo, hi = uniq_vals[0], uniq_vals[-1]
            # Only flag meaningful conflict (>10% divergence)
            if hi > lo * 1.1:
                conflicts.append({
                    "metric": metric,
                    "values": uniq_vals,
                    "excerpts": [ex for _, ex in found[:4]],
                    "message": f"Conflicting values for {metric.replace('_', ' ')}: {uniq_vals}",
                })
    return conflicts


def find_meta_phrases(md_text: str) -> list[dict[str, str]]:
    """Find forbidden meta-phrases referring to the prompt/AI/source."""
    clean = re.sub(r"```[\s\S]*?```", "", md_text or "")
    hits: list[dict[str, str]] = []
    for pat, label in META_PHRASE_PATTERNS:
        for m in re.finditer(pat, clean, flags=re.IGNORECASE):
            hits.append({"phrase": label, "excerpt": m.group(0).strip()[:100]})
    return hits


def clean_meta_phrases_and_group_assumptions(md_text: str) -> tuple[str, list[str]]:
    """Remove meta-prompt phrases and consolidate loose Assumption bullets into one 'Assumed values' callout."""
    text = md_text or ""
    actions: list[str] = []
    parts = re.split(r"(```[\s\S]*?```)", text)
    for pi in range(0, len(parts), 2):
        seg = parts[pi]
        # Remove whole sentences mentioning "in the prompt" / "as an AI"
        new_lines: list[str] = []
        assumed_lines: list[str] = []
        for ln in seg.splitlines():
            if re.search(r"in\s+the\s+prompt|according\s+to\s+the\s+prompt|as\s+an\s+ai|was\s+provided|were\s+provided|the\s+source\s+says", ln, flags=re.IGNORECASE):
                # Strip the offending clause instead of dropping unrelated bullets if possible
                cleaned = re.sub(r"[^.\n]*(?:in\s+the\s+prompt|according\s+to\s+the\s+prompt|as\s+an\s+ai|was\s+provided|were\s+provided|the\s+source\s+says)[^.\n]*\.?", "", ln, flags=re.IGNORECASE).strip(" -*;")
                actions.append("Stripped meta-text phrase.")
                if cleaned:
                    new_lines.append(("- " if ln.lstrip().startswith("- ") else "") + cleaned)
                continue
            am = re.match(r"^\s*\*Assumption:\s*(.+?)\*\s*$", ln, flags=re.IGNORECASE)
            if am:
                assumed_lines.append(am.group(1).strip())
                actions.append("Consolidated loose assumption into Assumed values callout.")
                continue
            new_lines.append(ln)
        if assumed_lines:
            callout = "::: remember\n**Assumed values**\n" + "\n".join(f"- {a}" for a in assumed_lines) + "\n:::"
            # Insert callout right after first H2 or at top
            inserted = False
            for idx, ln in enumerate(new_lines):
                if ln.startswith("## "):
                    new_lines.insert(idx + 1, "\n" + callout + "\n")
                    inserted = True
                    break
            if not inserted:
                new_lines.append("\n" + callout)
        parts[pi] = "\n".join(new_lines)
    return "".join(parts), actions


def lint_sql_blocks(md_text: str, *, default_dialect: str = "postgresql") -> list[dict[str, str]]:
    """Lint fenced SQL blocks for dialect mismatches (e.g. inline ENUM in Postgres) and undefined table references."""
    issues: list[dict[str, str]] = []
    # Detect declared dialect from prose if mentioned
    low_doc = (md_text or "").lower()
    dialect = default_dialect.lower()
    if "mysql" in low_doc and "postgresql" not in low_doc and "postgres" not in low_doc:
        dialect = "mysql"
    elif "sqlite" in low_doc and "postgresql" not in low_doc and "postgres" not in low_doc:
        dialect = "sqlite"
    elif "postgres" in low_doc:
        dialect = "postgresql"

    sql_blocks = re.findall(r"```sql[^\n]*\n([\s\S]*?)```", md_text or "", flags=re.IGNORECASE)
    if not sql_blocks:
        return []

    defined_tables: set[str] = set()
    referenced_tables: set[str] = set()

    for block in sql_blocks:
        # 1. Dialect checks
        if dialect == "postgresql":
            if re.search(r"\bENUM\s*\(", block, flags=re.IGNORECASE) and not re.search(r"\bCREATE\s+TYPE\b", block, flags=re.IGNORECASE):
                issues.append({
                    "kind": "sql_dialect_enum",
                    "dialect": dialect,
                    "message": "Inline ENUM(...) inside CREATE TABLE is MySQL syntax, invalid in PostgreSQL. Use CREATE TYPE ... AS ENUM or CHECK (col IN (...)).",
                })
            if re.search(r"\bAUTO_INCREMENT\b", block, flags=re.IGNORECASE):
                issues.append({
                    "kind": "sql_dialect_autoincrement",
                    "dialect": dialect,
                    "message": "AUTO_INCREMENT is MySQL syntax. Use GENERATED ALWAYS AS IDENTITY or SERIAL in PostgreSQL.",
                })
        elif dialect == "mysql":
            if re.search(r"\bSERIAL\b", block, flags=re.IGNORECASE):
                issues.append({
                    "kind": "sql_dialect_serial",
                    "dialect": dialect,
                    "message": "SERIAL in MySQL should be INT AUTO_INCREMENT PRIMARY KEY.",
                })

        # 2. Optional sqlglot parse check when installed
        try:
            import sqlglot  # type: ignore[import-not-found]
            sg_dialect = "postgres" if dialect == "postgresql" else dialect
            for stmt in block.split(";"):
                if stmt.strip():
                    sqlglot.parse_one(stmt, read=sg_dialect)
        except ImportError:
            pass
        except Exception as exc:
            issues.append({"kind": "sql_syntax", "dialect": dialect, "message": f"SQL syntax warning ({dialect}): {str(exc)[:120]}"})

        # 3. Collect CREATE TABLE definitions & REFERENCES / JOIN / FROM references
        for m in re.finditer(r"\bCREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?([a-zA-Z_][a-zA-Z0-9_]*)", block, flags=re.IGNORECASE):
            defined_tables.add(m.group(1).lower())
        for m in re.finditer(r"\b(?:REFERENCES|JOIN|FROM)\s+([a-zA-Z_][a-zA-Z0-9_]*)", block, flags=re.IGNORECASE):
            tbl = m.group(1).lower()
            if tbl not in {"select", "lateral", "generate_series", "unnest"}:
                referenced_tables.add(tbl)

    # Also check "via TableName" mentions in Entity Relationships section
    er_m = re.search(r"###?\s+Entity\s+Relationships\s*\n([\s\S]*?)(?=^#{2,3}\s+|\Z)", md_text or "", flags=re.IGNORECASE | re.MULTILINE)
    if er_m:
        for m in re.finditer(r"\bvia\s+([A-Z][a-zA-Z0-9_]+)", er_m.group(1)):
            referenced_tables.add(m.group(1).lower())
        for m in re.finditer(r"\bwith\s+([A-Z][a-zA-Z0-9_]+)\b", er_m.group(1)):
            referenced_tables.add(m.group(1).lower())

    missing = sorted(t for t in referenced_tables if t not in defined_tables)
    for tbl in missing:
        issues.append({
            "kind": "sql_undefined_table",
            "dialect": dialect,
            "message": f"Table '{tbl}' is referenced but has no CREATE TABLE definition.",
        })
    return issues
