"""Deterministic text/content/summary/style/math/code/structure rule checks (C1..C7, S1..S5, Y1, M1..M2, T1)."""

from __future__ import annotations

import ast
import importlib
import inspect
import re
from typing import Any

from backend.kb.cs_facts import check_kb_contradictions
from backend.prompt_engine.language import load_style_rules
from backend.prompt_engine.validator import compute_sentence_stats, validate_section_markdown
from backend.rules.schema import RuleDef, RuleFinding, load_summary_config
from backend.verify.math_and_consistency import (
    check_numeric_consistency,
    detect_currency_spans,
    extract_and_validate_math,
    find_meta_phrases,
    lint_sql_blocks,
)
from backend.verify.sandbox import verify_python_snippets_in_markdown

_NUM_RE = re.compile(r"\b\d[\d,]*(?:\.\d+)?(?:\s*(?:ms|s|sec|seconds|KB|MB|GB|TB|RPS|QPS|WPS|%|x|X))?\b")
_ABBR_RE = re.compile(r"\b([A-Z]{3,6})\b")
_COMMON_ABBRS = frozenset({
    "SQL", "API", "URL", "HTTP", "HTTPS", "TCP", "UDP", "RAM", "CPU", "GPU", "ROM", "HTML",
    "CSS", "JSON", "YAML", "XML", "CSV", "PDF", "PNG", "SVG", "CLI", "GUI", "SDK", "IDE",
    "YES", "NOT", "AND", "FOR", "ALL", "THE", "ONE", "TWO", "MAX", "MIN", "AVG", "SUM",
    "GET", "POST", "PUT", "DELETE", "FROM", "WHERE", "JOIN", "LEFT", "RIGHT", "NULL", "TRUE",
    "FALSE", "ENUM", "CHECK", "TABLE", "INDEX", "SELECT", "ORDER", "GROUP", "LIMIT", "CREATE",
    "INSERT", "UPDATE", "PRIMARY", "KEY", "TEXT", "INT", "BIGINT", "VARCHAR", "DATE", "TIME",
    "NOTE", "TIP", "WARN", "ERROR", "INFO", "TLDR", "FIFO", "LIFO", "ACID", "BASE", "CAP",
    "OOP", "SOLID", "DSA", "HLD", "LLD", "DBMS", "OS", "ML", "AI", "DL", "NLP", "LLM", "RAG",
    # Standard CS / ML / HLD / OS / Networking acronyms (reduces Y1 false positives)
    "LRU", "LFU", "TTL", "BFS", "DFS", "BST", "AVL", "DAG", "LCA", "LIS", "LCS", "KNN", "SVM",
    "PCA", "CNN", "RNN", "LSTM", "GRU", "SGD", "MSE", "MAE", "RMSE", "AUC", "ROC", "MLP", "GPT",
    "BERT", "CDN", "DNS", "JWT", "RBAC", "ORM", "SSE", "WAL", "MVCC", "LSM", "SST", "BGP", "NAT",
    "ARP", "TLS", "SSL", "RSA", "AES", "SHA", "UUID", "CRUD", "REST", "GRPC", "OLTP", "OLAP",
    "ETL", "DDL", "DML", "CTE", "IPC", "TLB", "MMU", "DMA", "IRQ", "PCB", "TCB", "RAID", "POSIX",
    "UTF", "ASCII", "IEEE", "VRAM", "SIMD", "RISC", "CISC", "CUDA", "SMTP", "IMAP", "SNMP", "LDAP",
    "OIDC", "CORS", "CSRF", "XSS", "SSRF", "IDOR", "OWASP", "AWS", "GCP", "SLA", "SLO", "SLI",
    "MTBF", "MTTR", "QPS", "RPS", "TPS", "WPS", "IOPS", "PACELC", "AMQP", "MQTT", "HMAC", "PBKDF",
    "BCNF", "NF", "DFS", "BFS", "SCC", "MST", "NP", "RDB", "AOF", "WAL", "SDK", "DNS", "TCP",
})
_HTTP_STATUS_CODES = frozenset({"200", "201", "202", "204", "301", "302", "304", "400", "401", "403", "404", "409", "422", "429", "500", "502", "503", "504"})
_GENERIC_TITLE_WORDS = frozenset({
    "intuition", "overview", "functional", "introduction", "summary", "details", "analysis",
    "guide", "notes", "basics", "design", "comparison", "implementation", "concepts", "system",
    "structure", "algorithm", "algorithms", "tradeoffs", "requirements", "architecture", "pitfalls",
})
_S2_SKIP_HEADINGS = (
    "quick revision", "contents", "glossary", "references", "code", "implementation",
    "complexity", "when to use", "algorithm", "api design", "schema", "edge cases",
    "pitfalls", "interview", "trade-offs", "comparison", "architecture", "dry run",
    "key hyperparameters", "strengths", "evaluation",
)
_QR_BOILERPLATE_RE = re.compile(r"review\s+core\s+definition,\s*metric,\s*and\s+trade-off", re.IGNORECASE)
_META_RAW_MD_RE = re.compile(r"(?:^|\n)\s*(?::::\s*[a-z-]+|\*\*[^*\n]{2,32}\*\*)", re.IGNORECASE)
_RAW_PIPE_NO_GAP_RE = re.compile(r"[^\n|]\n\|[^\n]+\|\n\|[\s|:-]+\|")


def _mk(catalog: dict[str, RuleDef], rid: str, detail: str, *, location: str = "document", excerpt: str = "", suggested_fix: str = "") -> RuleFinding:
    rule = catalog[rid]
    return RuleFinding(
        rule_id=rid,
        category=rule.category,
        severity=rule.severity,
        scope=rule.scope,
        location=location,
        message=rule.message_template.format(detail=detail),
        excerpt=excerpt[:160],
        auto_fix=rule.auto_fix,
        suggested_fix=suggested_fix,
    )


def _split_sections(md_text: str) -> list[tuple[str, int, str]]:
    """Return list of (heading_text, heading_level, body_text)."""
    lines = (md_text or "").splitlines()
    secs: list[tuple[str, int, str]] = []
    cur_h = "Document"
    cur_lvl = 1
    buf: list[str] = []
    in_code = False
    for ln in lines:
        if ln.strip().startswith("```"):
            in_code = not in_code
        hm = None if in_code else re.match(r"^(#{1,6})\s+(.+?)\s*$", ln)
        if hm:
            if buf or secs:
                secs.append((cur_h, cur_lvl, "\n".join(buf).strip()))
            cur_lvl = len(hm.group(1))
            cur_h = hm.group(2)
            buf = []
        else:
            buf.append(ln)
    if buf or cur_h != "Document":
        secs.append((cur_h, cur_lvl, "\n".join(buf).strip()))
    return secs


def _extract_tldr(md_text: str) -> str:
    m = re.search(r">\s*\*\*TL;DR:?\*\*\s*(.+?)(?=\n\n|\Z)", md_text or "", flags=re.IGNORECASE | re.DOTALL)
    if m:
        return re.sub(r"\s+", " ", m.group(1)).strip()
    m2 = re.search(r"TL;DR:\s*(.+)", md_text or "", flags=re.IGNORECASE)
    return m2.group(1).strip() if m2 else ""


def _jaccard_sim(a: str, b: str) -> float:
    sa = set(re.findall(r"[a-z0-9]{3,}", a.lower()))
    sb = set(re.findall(r"[a-z0-9]{3,}", b.lower()))
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


def _check_loop_complexity(md_text: str) -> list[tuple[str, str]]:
    """Heuristic check: nested Python loops paired with an O(1) or O(log n) claim."""
    hits: list[tuple[str, str]] = []
    for m in re.finditer(r"```python[^\n]*\n([\s\S]*?)```", md_text or "", flags=re.IGNORECASE):
        code = m.group(1)
        # Count max nesting depth of for/while statements
        depths: list[int] = []
        for ln in code.splitlines():
            sm = re.match(r"^([ \t]*)(?:for|while)\s+", ln)
            if sm:
                depths.append(len(sm.group(1).expandtabs(4)))
        nested = len(set(depths)) >= 2
        if not nested:
            continue
        window = (md_text[max(0, m.start() - 160) : min(len(md_text), m.end() + 260)]).lower()
        if re.search(r"time(?:\s+complexity)?[^.\n]{0,20}o\(\s*(?:1|log\s*n)\s*\)", window):
            hits.append(("nested_loop_claim", "Nested loop code paired with O(1)/O(log n) time claim."))
    return hits


_PRACTICE_ID_RE = re.compile(r"\b(?:leetcode|lc|codeforces|hackerrank|gfg|problem|question)?[\s#-]*(\d{2,5})\b", re.IGNORECASE)
_LEAKED_META_RE = re.compile(
    r"\((?:definition|comparison|complexity|formula|code|table|example|fact|concept|warning),\s*imp=\d+\)|\bimp=[1-3]\b|\{f\d+(?:\s*,\s*f\d+)*\}",
    re.IGNORECASE,
)
_BROKEN_IMG_SYNTAX_RE = re.compile(r"(?m)^\s*!\([^)\n]+\)\s*$")
_DUP_ADJ_PHRASE_RE = re.compile(
    r"\b((?:[a-zA-Z0-9-]+[ \t]+){2,6}[a-zA-Z0-9-]+)(?:,[ \t]*(?:and|or)[ \t]+|[ \t]+(?:and|or)[ \t]+)\1\b",
    re.IGNORECASE,
)
# Verified fallback parameter sets for common sklearn estimators when sklearn is absent from core image.
_SKLEARN_FALLBACK_SIGS: dict[str, frozenset[str]] = {
    "Ridge": frozenset({"alpha", "fit_intercept", "copy_X", "max_iter", "tol", "solver", "positive", "random_state"}),
    "Lasso": frozenset({"alpha", "fit_intercept", "precompute", "copy_X", "max_iter", "tol", "warm_start", "positive", "random_state", "selection"}),
    "ElasticNet": frozenset({"alpha", "l1_ratio", "fit_intercept", "precompute", "max_iter", "copy_X", "tol", "warm_start", "positive", "random_state", "selection"}),
    "LogisticRegression": frozenset({"penalty", "dual", "tol", "C", "fit_intercept", "intercept_scaling", "class_weight", "random_state", "solver", "max_iter", "verbose", "warm_start", "n_jobs", "l1_ratio"}),
    "StandardScaler": frozenset({"copy", "with_mean", "with_std"}),
    "KMeans": frozenset({"n_clusters", "init", "n_init", "max_iter", "tol", "verbose", "random_state", "copy_x", "algorithm"}),
    "DBSCAN": frozenset({"eps", "min_samples", "metric", "metric_params", "algorithm", "leaf_size", "p", "n_jobs"}),
    "DecisionTreeClassifier": frozenset({"criterion", "splitter", "max_depth", "min_samples_split", "min_samples_leaf", "min_weight_fraction_leaf", "max_features", "random_state", "max_leaf_nodes", "min_impurity_decrease", "class_weight", "ccp_alpha", "monotonic_cst"}),
}


def _check_library_kwargs(md_text: str) -> list[tuple[str, str]]:
    """M3: Validate keyword arguments on numpy & sklearn calls via inspect.signature (with fallback map if sklearn unbundled)."""
    issues: list[tuple[str, str]] = []
    py_blocks = re.findall(r"```python[^\n]*\n([\s\S]*?)```", md_text or "", flags=re.IGNORECASE)
    if not py_blocks:
        return issues

    np_mod = None
    try:
        np_mod = importlib.import_module("numpy")
    except ImportError:
        np_mod = None

    sk_mod_cache: dict[str, Any] = {}

    def _lookup_sig_params(target: Any) -> tuple[set[str] | None, bool]:
        try:
            sig = inspect.signature(target)
        except (TypeError, ValueError):
            return None, True
        params = sig.parameters
        if any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values()):
            return set(params.keys()), True
        return {k for k, p in params.items() if p.kind != inspect.Parameter.POSITIONAL_ONLY}, False

    for b_idx, code in enumerate(py_blocks, start=1):
        try:
            tree = ast.parse(code)
        except SyntaxError:
            continue
        np_aliases = {"np", "numpy"}
        sk_symbols: dict[str, str] = {}
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for a in node.names:
                    if a.name == "numpy":
                        np_aliases.add(a.asname or "numpy")
            elif isinstance(node, ast.ImportFrom) and node.module and node.module.startswith("sklearn"):
                for a in node.names:
                    local_n = a.asname or a.name
                    sk_symbols[local_n] = f"{node.module}.{a.name}"

        for node in ast.walk(tree):
            if not isinstance(node, ast.Call) or not node.keywords:
                continue
            kw_names = [kw.arg for kw in node.keywords if kw.arg is not None]
            if not kw_names:
                continue
            # Case 1: np.func(..., kw=...)
            if (
                np_mod is not None
                and isinstance(node.func, ast.Attribute)
                and isinstance(node.func.value, ast.Name)
                and node.func.value.id in np_aliases
            ):
                fn = getattr(np_mod, node.func.attr, None)
                if callable(fn):
                    valid_p, has_var_kw = _lookup_sig_params(fn)
                    if valid_p is not None and not has_var_kw:
                        bad = [k for k in kw_names if k not in valid_p]
                        if bad:
                            issues.append((f"python #{b_idx}", f"numpy.{node.func.attr}(): unexpected kwarg(s) {', '.join(bad)}"))
            # Case 2: sklearn imported symbol (e.g. Ridge(alpha=..., intercept=False))
            elif isinstance(node.func, ast.Name) and node.func.id in sk_symbols:
                full_q = sk_symbols[node.func.id]
                mod_name, _, sym_name = full_q.rpartition(".")
                valid_p_set: set[str] | None = None
                has_var_kw = False
                if mod_name not in sk_mod_cache:
                    try:
                        sk_mod_cache[mod_name] = importlib.import_module(mod_name)
                    except ImportError:
                        sk_mod_cache[mod_name] = None
                mod_obj = sk_mod_cache[mod_name]
                if mod_obj is not None and hasattr(mod_obj, sym_name):
                    valid_p_set, has_var_kw = _lookup_sig_params(getattr(mod_obj, sym_name))
                elif sym_name in _SKLEARN_FALLBACK_SIGS:
                    valid_p_set = set(_SKLEARN_FALLBACK_SIGS[sym_name])
                if valid_p_set is not None and not has_var_kw:
                    bad = [k for k in kw_names if k not in valid_p_set]
                    if bad:
                        issues.append((f"python #{b_idx}", f"{sym_name}(): unexpected kwarg(s) {', '.join(bad)} (expected one of {sorted(valid_p_set)[:6]}...)"))
    return issues


def _extract_prose_claimed_output(after_fence_text: str) -> str | None:
    """Parse stated result immediately following a Python fence (e.g. 'Output: 42', 'prints `[1, 2]`')."""
    head = "\n".join((after_fence_text or "").splitlines()[:4]).strip()
    m = re.search(r"(?:^|\n)[ \t]*(?:\*\*)?(?:Expected\s+)?Output:?(?:\*\*)?[ \t]*`?([^\n`]+)`?", head, flags=re.IGNORECASE)
    if m:
        val = m.group(1).strip()
        return val if val else None
    return None


def run_text_rules(
    md_text: str,
    catalog: dict[str, RuleDef],
    *,
    source_text: str = "",
    facts: list[dict[str, Any]] | None = None,
    valid_fact_ids: set[str] | None = None,
    glossary: list[dict[str, Any]] | None = None,
    mode_id: str | None = None,
    summary_mode: str = "standard",
    target_pages: tuple[int, int] | None = None,
    actual_pages: int | None = None,
    planned_sections: list[str] | None = None,
    general_knowledge_pct: float = 0.0,
    run_code_sandbox: bool = False,
) -> list[RuleFinding]:
    """Run all deterministic text/content/summary/style/math/code/structure rules."""
    findings: list[RuleFinding] = []
    text = md_text or ""
    no_code = re.sub(r"```[\s\S]*?```", "", text)
    style_rules = load_style_rules()
    val = validate_section_markdown(
        text,
        valid_fact_ids=valid_fact_ids,
        mode_id=mode_id,
        check_required_sections=bool(mode_id),
        style_rules=style_rules,
    )
    sections = _split_sections(text)

    # --- C1: fact tags ---
    if valid_fact_ids:
        if val["unknown_fact_ids"]:
            findings.append(_mk(catalog, "C1", f"unknown fact id(s) {val['unknown_fact_ids']}", suggested_fix="Remove or replace with verified fact tag."))
        if val["claim_groups"] > 0 and val["tagged_claim_groups"] < val["claim_groups"]:
            miss = val["claim_groups"] - val["tagged_claim_groups"]
            findings.append(_mk(catalog, "C1", f"{miss}/{val['claim_groups']} claim group(s) untagged"))

    # --- C2: ungrounded numbers (skip labeled assumptions, HTTP status codes, and synthetic SQL/table example rows) ---
    if (source_text or facts):
        allowed_src = (source_text or "") + " " + " ".join(str(f.get("text", "")) for f in (facts or []))
        allowed_nums = {re.sub(r"[,\s].*$", "", n) for n in _NUM_RE.findall(allowed_src)}
        # Exclude trivial small indices/section numbers (0..12), step labels, and table/example rows in SQL/code-like notes
        assumption_free = re.sub(r":::\s*(?:remember|ai-added)[\s\S]*?:::", "", no_code, flags=re.IGNORECASE)
        if mode_id == "cs_sql":
            # In SQL teaching guides, Markdown result tables hold synthetic toy rows (e.g. EMP 101 / salary 50000)
            assumption_free = "\n".join(ln for ln in assumption_free.splitlines() if not ln.strip().startswith("|"))
        ungrounded: list[str] = []
        for m in _NUM_RE.finditer(assumption_free):
            raw = m.group(0).strip()
            norm = re.sub(r"[,\s].*$", "", raw)
            try:
                num_val = float(norm)
            except ValueError:
                continue
            if num_val <= 12 or norm in {"100", "2026", "2025", "2024"} or norm in _HTTP_STATUS_CODES:
                continue
            if norm not in allowed_nums and raw not in allowed_src:
                if raw not in ungrounded:
                    ungrounded.append(raw)
        if ungrounded:
            findings.append(
                _mk(
                    catalog,
                    "C2",
                    f"ungrounded value(s): {', '.join(ungrounded[:6])}",
                    excerpt=ungrounded[0],
                    suggested_fix="Add to labeled 'Assumed values' callout or remove.",
                )
            )

    # --- C3: cross-section numeric conflicts ---
    for conf in check_numeric_consistency(text):
        findings.append(
            _mk(
                catalog,
                "C3",
                conf["message"],
                excerpt="; ".join(conf.get("excerpts") or [])[:140],
                suggested_fix="Reconcile conflicting metric values across sections.",
            )
        )

    # --- C4: KB contradiction check ---
    for kc in check_kb_contradictions(text):
        findings.append(
            _mk(
                catalog,
                "C4",
                kc["message"],
                excerpt=kc.get("excerpt", ""),
                suggested_fix="Align definition with kb/cs_facts.yaml.",
            )
        )

    # --- C5: banned meta phrases ---
    for mp in find_meta_phrases(text):
        findings.append(
            _mk(
                catalog,
                "C5",
                f"'{mp['phrase']}'",
                excerpt=mp.get("excerpt", ""),
                suggested_fix="Remove meta reference to prompt, AI, or source.",
            )
        )

    # --- C6: high-importance fact coverage >= 95% & non-empty planned sections ---
    if facts:
        hi = [f for f in facts if int(f.get("importance", 2)) == 3]
        if hi:
            low = no_code.lower()
            missed = []
            for f in hi:
                fw = set(re.findall(r"[a-z0-9]{4,}", str(f.get("text", "")).lower()))
                if fw and sum(1 for w in fw if w in low) / len(fw) < 0.45:
                    missed.append(str(f.get("id") or f.get("text", "")[:24]))
            cov = (len(hi) - len(missed)) / len(hi)
            if cov < 0.95:
                findings.append(_mk(catalog, "C6", f"high-importance coverage {cov*100:.0f}% (<95%), missing: {', '.join(missed[:5])}"))
    for s_idx, (heading, lvl, body) in enumerate(sections):
        has_child_heading = s_idx + 1 < len(sections) and sections[s_idx + 1][1] > lvl
        if lvl >= 2 and not body.strip() and not has_child_heading:
            findings.append(_mk(catalog, "C6", f"empty section '{heading}'", location=heading))
    if planned_sections:
        headings_low = " ".join(h.lower() for h, _, _ in sections)
        missing_plan = [ps for ps in planned_sections if ps.lower() not in headings_low]
        if missing_plan:
            findings.append(_mk(catalog, "C6", f"planned section(s) missing: {', '.join(missing_plan[:5])}"))

    # --- C7: general-knowledge label & cover provenance summary ---
    has_gk_content = general_knowledge_pct > 0 or bool(re.search(r":::\s*ai-added\b", text, flags=re.IGNORECASE))
    if has_gk_content:
        has_prov_label = bool(re.search(r"sourced\s+\d+%.*general\s+knowledge\s+\d+%", text, flags=re.IGNORECASE))
        if not has_prov_label:
            findings.append(
                _mk(
                    catalog,
                    "C7",
                    "missing cover provenance badge ('sourced X%, general knowledge Y%')",
                    suggested_fix="Add provenance summary line on cover/top.",
                )
            )

    # --- C8: invented numbers/IDs in Practice/problem lists absent from source facts ---
    allowed_src_c8 = (source_text or "") + " " + " ".join(str(f.get("text", "")) for f in (facts or []))
    allowed_nums_c8 = set(re.findall(r"\b\d{2,5}\b", allowed_src_c8))
    for heading, _lvl, body in sections:
        if "practice" in heading.lower() or "problem" in heading.lower():
            bad_ids_p: list[str] = []
            for m in _PRACTICE_ID_RE.finditer(body):
                num_tok = m.group(1)
                if num_tok not in allowed_nums_c8 and num_tok not in bad_ids_p:
                    bad_ids_p.append(num_tok)
            if bad_ids_p:
                findings.append(
                    _mk(
                        catalog,
                        "C8",
                        f"unverified problem ID(s) {', '.join(bad_ids_p[:6])} in '{heading}'",
                        location=heading,
                        suggested_fix="Keep problem names only; remove invented numbers/IDs.",
                    )
                )

    # --- C9: leaked internal pipeline tokens & malformed image syntax !(file.png) ---
    if "C9" in catalog:
        leaked_hits = _LEAKED_META_RE.findall(no_code)
        if leaked_hits:
            findings.append(
                _mk(
                    catalog,
                    "C9",
                    f"leaked token(s): {', '.join(dict.fromkeys(h.strip() for h in leaked_hits))[:100]}",
                    excerpt=leaked_hits[0],
                    suggested_fix="Strip internal metadata tuples and {fN} tags.",
                )
            )
        broken_imgs = _BROKEN_IMG_SYNTAX_RE.findall(no_code)
        if broken_imgs:
            findings.append(
                _mk(
                    catalog,
                    "C9",
                    f"malformed image syntax missing alt brackets: {broken_imgs[0].strip()}",
                    excerpt=broken_imgs[0].strip(),
                    suggested_fix="Remove broken !(file.png) token or supply a valid alt-bracketed figure.",
                )
            )

    # --- S1: TL;DR 40-70 words, contains main term, no obvious new facts ---
    sum_cfg = (load_summary_config().get("modes") or {})
    mode_cfg = sum_cfg.get(summary_mode) or sum_cfg.get("default") or {}
    tldr = _extract_tldr(text)
    if not tldr:
        findings.append(_mk(catalog, "S1", "missing TL;DR summary box", suggested_fix="Add a 40-70 word '> **TL;DR:** ...' summary."))
    else:
        tw = len(tldr.split())
        tmin = int(mode_cfg.get("tldr_words_min", 40))
        tmax = int(mode_cfg.get("tldr_words_max", 70))
        if tw < tmin or tw > tmax:
            findings.append(_mk(catalog, "S1", f"TL;DR has {tw} words (target {tmin}-{tmax})", excerpt=tldr))
        # Main term from H1 title (skip generic structural words like 'Intuition', 'Functional')
        h1_m = re.search(r"^#\s+(.+)$", text, flags=re.MULTILINE)
        if h1_m:
            all_terms = [t.lower() for t in re.findall(r"[a-zA-Z0-9]{4,}", h1_m.group(1))]
            main_terms = [t for t in all_terms if t not in _GENERIC_TITLE_WORDS] or all_terms
            if main_terms and not any(mt in tldr.lower() for mt in main_terms):
                findings.append(_mk(catalog, "S1", f"TL;DR omits main title term(s): {', '.join(main_terms[:3])}", excerpt=tldr))

    # --- S2: each prose-led H2 section opens with a one-sentence takeaway (skip code/list/table-led headings) ---
    for heading, lvl, body in sections:
        h_low = heading.lower()
        if lvl != 2 or not body.strip() or any(sk in h_low for sk in _S2_SKIP_HEADINGS):
            continue
        first_line = next((ln.strip() for ln in body.splitlines() if ln.strip()), "")
        if first_line.startswith(("```", "|", ":::", "-", "*", "1.", "$$", "![")):
            findings.append(_mk(catalog, "S2", f"section '{heading}' starts with block instead of one-sentence takeaway", location=heading))

    # --- S3: compression ratio within config/summary.yaml bounds (only apply upper bound on substantial sources >= 300 words) ---
    if source_text and len(source_text.split()) >= 40:
        src_w = len(source_text.split())
        out_w = max(1, len(no_code.split()))
        ratio = out_w / src_w
        rmin = float(mode_cfg.get("compression_ratio_min", 0.15))
        rmax = float(mode_cfg.get("compression_ratio_max", 3.0))
        if ratio < rmin or (src_w >= 300 and ratio > rmax):
            findings.append(_mk(catalog, "S3", f"compression ratio {ratio:.2f} outside [{rmin}, {rmax}] for '{summary_mode}'"))

    # --- S4: duplicate / near-duplicate bullets ---
    bullets = [re.sub(r"^[-*]\s+", "", ln.strip()) for ln in no_code.splitlines() if re.match(r"^\s*[-*]\s+", ln)]
    dup_found: list[str] = []
    for i in range(1, len(bullets)):
        for j in range(i):
            if len(bullets[i].split()) >= 4 and _jaccard_sim(bullets[i], bullets[j]) >= 0.72:
                dup_found.append(bullets[i][:80])
                break
    if dup_found:
        findings.append(_mk(catalog, "S4", f"{len(dup_found)} near-duplicate bullet(s)", excerpt=dup_found[0], suggested_fix="Deduplicate repeated bullets."))

    # --- S5: Quick Revision items standalone & non-boilerplate ---
    for heading, lvl, body in sections:
        if "quick revision" in heading.lower():
            bp_hits = len(_QR_BOILERPLATE_RE.findall(body))
            if bp_hits:
                findings.append(_mk(catalog, "S5", f"{bp_hits} boilerplate Quick Revision item(s) detected", location=heading, suggested_fix="Replace boilerplate with concrete section facts."))
            qr_bullets = [ln.strip() for ln in body.splitlines() if re.match(r"^\s*[-*]\s+", ln)]
            non_mapped = [b for b in qr_bullets if ":" not in b]
            if qr_bullets and len(non_mapped) == len(qr_bullets):
                findings.append(_mk(catalog, "S5", "Quick Revision bullets are not mapped to 'Section: fact'", location=heading))

    # --- Y1: style (sentence length, passive voice, filler, terminology, abbreviations) ---
    sent = compute_sentence_stats(text)
    style_issues: list[str] = []
    max_avg = float((style_rules.get("sentence_rules") or {}).get("max_avg_words", 20))
    if sent["count"] >= 3 and sent["avg_words"] > max_avg:
        style_issues.append(f"avg sentence {sent['avg_words']}w > {max_avg:g}w")
    if sent["over_35_count"] > 0:
        style_issues.append(f"{sent['over_35_count']} sentence(s) > 35w")
    if sent["count"] >= 4 and (sent["passive_hits"] / sent["count"]) > 0.35:
        style_issues.append(f"high passive voice ({sent['passive_hits']}/{sent['count']} sentences)")
    if val["banned_hits"]:
        style_issues.append(f"filler: {', '.join(val['banned_hits'][:4])}")
    if glossary:
        for g in glossary:
            for alias in g.get("aliases") or []:
                if alias and re.search(rf"\b{re.escape(str(alias))}\b", no_code, flags=re.IGNORECASE):
                    style_issues.append(f"use '{g.get('preferred')}' instead of '{alias}'")
    # Abbreviation defined at first use: check 'Full Phrase (ABBR)' or 'ABBR (Full'
    undef_abbrs: list[str] = []
    for abbr in dict.fromkeys(_ABBR_RE.findall(no_code)):
        if abbr in _COMMON_ABBRS:
            continue
        if not re.search(rf"\({abbr}\)|{abbr}\s*\(", no_code):
            undef_abbrs.append(abbr)
    if undef_abbrs:
        style_issues.append(f"undefined abbreviation(s): {', '.join(undef_abbrs[:4])}")
    if style_issues:
        findings.append(_mk(catalog, "Y1", "; ".join(style_issues)))

    # --- Y2: duplicated adjacent phrases (e.g. 'pull for celebrities, and pull for celebrities') ---
    if "Y2" in catalog:
        dup_phrases = [m.group(0) for m in _DUP_ADJ_PHRASE_RE.finditer(no_code)]
        if dup_phrases:
            findings.append(
                _mk(
                    catalog,
                    "Y2",
                    f"'{dup_phrases[0][:90]}'",
                    excerpt=dup_phrases[0][:90],
                    suggested_fix="Collapse the repeated adjacent clause.",
                )
            )

    # --- M1: LaTeX parse, currency vs math, symbol definitions ---
    m_res = extract_and_validate_math(text)
    if not val["katex_valid"]:
        findings.append(_mk(catalog, "M1", "unbalanced $$ block math delimiter"))
    for iss in m_res["issues"]:
        findings.append(_mk(catalog, "M1", iss["message"], excerpt=iss.get("expr", "")))
    # Flag currency pairs wrongly written inside math-like spans (without breaking valid $50)
    cur_spans = detect_currency_spans(text)
    if cur_spans and re.search(r"(?<!\\)\$\d[\d,.]*\s*[^$\n]{0,20}\s*=\s*\*\*\$", no_code):
        findings.append(_mk(catalog, "M1", "currency sign collides with inline math delimiter", excerpt=cur_spans[0]))
    for w in val["warnings"]:
        if w["kind"] == "undefined_symbol":
            # Severity warn (not error): real KaTeX parse errors & unbalanced $$ stay error
            f_sym = _mk(catalog, "M1", w["message"])
            f_sym.severity = "warn"
            findings.append(f_sym)

    # --- M2: code fences language tag, sandbox output, loop-vs-Big-O, SQL dialect/tables ---
    for fm in re.finditer(r"(?m)^```([ \t]*)\n", text):
        # Match only OPENING fences (even index)
        pass
    fence_lines = list(re.finditer(r"(?m)^```([^\n]*)$", text))
    for idx in range(0, len(fence_lines), 2):
        lang_hdr = fence_lines[idx].group(1).strip()
        if not lang_hdr:
            findings.append(_mk(catalog, "M2", "fenced code block missing language tag", location=f"fence #{idx // 2 + 1}", suggested_fix="Add language tag (e.g. python, sql, text)."))
    for _, msg in _check_loop_complexity(text):
        findings.append(_mk(catalog, "M2", msg))
    for s_iss in lint_sql_blocks(text):
        findings.append(_mk(catalog, "M2", s_iss["message"], location="sql"))
    if run_code_sandbox and "```python" in text.lower():
        for rep in verify_python_snippets_in_markdown(text):
            if rep.get("undefined_names"):
                findings.append(
                    _mk(
                        catalog,
                        "M2",
                        f"Python snippet #{rep.get('snippet_index')} has undefined name(s): {', '.join(rep['undefined_names'][:5])}",
                        location=f"python #{rep.get('snippet_index')}",
                    )
                )
            if not rep.get("verified"):
                tag = "needs library" if rep.get("status") == "needs_library" else str(rep.get("status") or "failed")
                findings.append(
                    _mk(
                        catalog,
                        "M2",
                        f"Python snippet #{rep.get('snippet_index')} ({tag}): {rep.get('stderr') or rep.get('status')}",
                        location=f"python #{rep.get('snippet_index')}",
                    )
                )

    # --- M3: library-call keyword arguments checked via inspect.signature (numpy & sklearn) ---
    if "M3" in catalog:
        for loc_m3, msg_m3 in _check_library_kwargs(text):
            findings.append(_mk(catalog, "M3", msg_m3, location=loc_m3, suggested_fix="Use valid parameter names from the installed library signature."))

    # --- M4: 'runs but gives the wrong result' worked-example execution check ---
    if "M4" in catalog and run_code_sandbox and "```python" in text.lower():
        from backend.verify.sandbox import extract_expected_output, run_python_sandbox

        for p_idx, pm in enumerate(re.finditer(r"```python[^\n]*\n([\s\S]*?)```", text, flags=re.IGNORECASE), start=1):
            code_b = pm.group(1)
            expected = extract_expected_output(code_b) or _extract_prose_claimed_output(text[pm.end() :])
            if not expected:
                continue
            r_m4 = run_python_sandbox(code_b, expected_output=expected)
            if r_m4.get("status") == "mismatch":
                findings.append(
                    _mk(
                        catalog,
                        "M4",
                        f"Python snippet #{p_idx} ran cleanly but printed '{r_m4.get('stdout')}' instead of stated '{expected}'",
                        location=f"python #{p_idx}",
                        suggested_fix="Fix algorithm logic or update the worked-example output to match verified execution.",
                    )
                )

    # --- T1: heading hierarchy skips, required sections order, raw markdown leaks, page budget ---
    prev_lvl = 0
    in_code = False
    for ln in text.splitlines():
        if ln.strip().startswith("```"):
            in_code = not in_code
            continue
        if in_code:
            continue
        hm = re.match(r"^(#{1,6})\s+(.+)$", ln)
        if hm:
            lvl = len(hm.group(1))
            if prev_lvl and lvl > prev_lvl + 1:
                findings.append(_mk(catalog, "T1", f"heading jump H{prev_lvl} -> H{lvl} at '{hm.group(2)[:40]}'", location=hm.group(2)[:40]))
            prev_lvl = lvl
    for e in val["errors"]:
        if e["kind"] in {"unclosed_fence", "unclosed_callout", "table_columns"}:
            findings.append(_mk(catalog, "T1", e["message"]))
    if _RAW_PIPE_NO_GAP_RE.search(no_code):
        findings.append(_mk(catalog, "T1", "pipe table missing blank line above header (risk of raw literal leak)", suggested_fix="Insert blank line before table header."))
    for w in val["warnings"]:
        if w["kind"] == "missing_required_sections":
            findings.append(_mk(catalog, "T1", w["message"]))
    if target_pages and actual_pages is not None:
        tmin_p, tmax_p = target_pages
        if actual_pages < tmin_p * 0.85 or actual_pages > tmax_p * 1.15:
            findings.append(_mk(catalog, "T1", f"page budget missed: target {tmin_p}-{tmax_p}, actual {actual_pages}"))
    # Check raw ::: leak only in rendered/plain text extraction if caller passes rendered_text via metadata
    return findings
