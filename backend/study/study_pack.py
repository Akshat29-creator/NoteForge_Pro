"""P1a: Study Pack generator (flashcards, fact-cited quiz, 1-page cheat sheet, interview Q&A)."""

from __future__ import annotations

import re
from typing import Any

from backend.verify.sandbox import extract_expected_output, run_python_sandbox


def generate_study_pack(
    *,
    title: str,
    facts: list[dict[str, Any]],
    verify_code_in_sandbox: bool = False,
) -> dict[str, Any]:
    """Generate flashcards, fact-cited quiz, 1-page cheat sheet, and interview Q&A from canonical facts only."""
    flashcards: list[dict[str, Any]] = []
    quiz: list[dict[str, Any]] = []
    interview_qa: list[dict[str, Any]] = []
    cheat_lines: list[str] = [f"# {title} — One-Page Cheat Sheet", ""]

    prose_facts = [f for f in facts if f.get("kind") not in {"code", "table"} and str(f.get("text") or "").strip()]
    distractor_pool = [re.sub(r"^\*{0,2}[^:]{2,30}:\s*", "", str(f["text"])).strip()[:80] for f in prose_facts]

    for f in facts:
        fid = str(f.get("id") or "")
        topic = str(f.get("heading") or title).strip()
        kind = str(f.get("kind") or "fact")
        txt = str(f.get("text") or "").strip()
        if not fid or not txt:
            continue

        # Code recall + trace-the-output quiz card
        if kind == "code" and "```python" in txt.lower():
            m_code = re.search(r"```python[^\n]*\n([\s\S]*?)```", txt, re.IGNORECASE)
            if m_code:
                code = m_code.group(1).strip()
                flashcards.append(
                    {
                        "id": f"fc_{fid}_code",
                        "card_type": "code",
                        "topic": topic,
                        "front": f"What does this Python snippet do?\n{code.splitlines()[0]}",
                        "back": code,
                        "fact_id": fid,
                    }
                )
                exp = extract_expected_output(code)
                if verify_code_in_sandbox and not exp:
                    run_r = run_python_sandbox(code)
                    if run_r.get("verified") and run_r.get("stdout"):
                        exp = str(run_r["stdout"]).strip()
                if exp:
                    quiz.append(
                        {
                            "id": f"qz_{fid}_trace",
                            "type": "trace_output",
                            "topic": topic,
                            "prompt": f"Trace the output of:\n```python\n{code}\n```",
                            "answer": exp,
                            "explanation": f"Derived from verified code snippet ({fid}).",
                            "fact_id": fid,
                        }
                    )
            continue

        if kind == "table":
            continue

        # Basic + Cloze flashcards
        dm = re.match(r"^\*{0,2}([A-Za-z][A-Za-z0-9 ()_-]{2,36}?)\*{0,2}\s*(?::|\bis\b|\bmeans\b|\brefers to\b)\s*(.+)$", txt)
        if dm:
            term, defn = dm.group(1).strip(), dm.group(2).strip().rstrip(".")
            flashcards.append({"id": f"fc_{fid}_basic", "card_type": "basic", "topic": topic, "front": f"Define: {term}", "back": defn, "fact_id": fid})
            flashcards.append({"id": f"fc_{fid}_cloze", "card_type": "cloze", "topic": topic, "front": f"{{{{c1::{term}}}}} — {defn}", "back": term, "fact_id": fid})
            # MCQ grounded strictly in fact
            opts = [defn[:80]]
            for cand in distractor_pool:
                if cand and cand != defn[:80] and cand not in opts:
                    opts.append(cand)
                if len(opts) >= 4:
                    break
            if len(opts) >= 2:
                quiz.append(
                    {
                        "id": f"qz_{fid}_mcq",
                        "type": "mcq",
                        "topic": topic,
                        "prompt": f"Which statement accurately describes {term}?",
                        "options": opts,
                        "answer": opts[0],
                        "explanation": f"{term}: {defn}",
                        "fact_id": fid,
                    }
                )
            interview_qa.append(
                {
                    "question": f"How would you explain {term} concisely?",
                    "answer": defn,
                    "fact_id": fid,
                }
            )
        else:
            flashcards.append(
                {
                    "id": f"fc_{fid}_basic",
                    "card_type": "basic",
                    "topic": topic,
                    "front": f"{topic}: key fact ({fid})?",
                    "back": txt,
                    "fact_id": fid,
                }
            )
            quiz.append(
                {
                    "id": f"qz_{fid}_short",
                    "type": "short_answer",
                    "topic": topic,
                    "prompt": f"Briefly state the core rule in '{topic}' ({fid}).",
                    "answer": txt,
                    "explanation": f"Directly supported by {fid}.",
                    "fact_id": fid,
                }
            )

    # Compact 1-page cheat sheet from top-salience facts
    top = sorted(prose_facts, key=lambda x: (-int(x.get("importance", 2)), -float(x.get("salience", 0.0))))[:12]
    for f in top:
        short = " ".join(str(f["text"]).split()[:22])
        cheat_lines.append(f"- **{f.get('heading', 'Key')}:** {short} {{{f['id']}}}")

    return {
        "title": title,
        "flashcards": flashcards,
        "quiz": quiz,
        "interview_qa": interview_qa,
        "cheat_sheet_md": "\n".join(cheat_lines).strip() + "\n",
    }
