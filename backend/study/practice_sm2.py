"""P1b & P1c: Practice quiz grading, weak-topic revision sheet, SM-2 spaced repetition & Anki CSV export."""

from __future__ import annotations

import csv
import io
from datetime import date, timedelta
from typing import Any


def grade_quiz_attempt(quiz: list[dict[str, Any]], user_answers: dict[str, str]) -> dict[str, Any]:
    """Score a quiz submission, track per-topic accuracy, and surface weak topics (< 70%)."""
    correct = 0
    per_topic: dict[str, list[bool]] = {}
    details: list[dict[str, Any]] = []

    for q in quiz:
        qid = str(q["id"])
        topic = str(q.get("topic") or "General")
        expected = str(q.get("answer") or "").strip().lower()
        got = str(user_answers.get(qid) or "").strip().lower()
        if q.get("type") in {"mcq", "trace_output"}:
            ok = bool(got) and (got == expected)
        else:
            exp_words = {w for w in expected.split() if len(w) >= 4}
            got_words = {w for w in got.split() if len(w) >= 4}
            ok = bool(got) and (not exp_words or len(exp_words & got_words) / len(exp_words) >= 0.45)
        if ok:
            correct += 1
        per_topic.setdefault(topic, []).append(ok)
        details.append({"id": qid, "topic": topic, "correct": ok, "expected": q.get("answer"), "fact_id": q.get("fact_id")})

    total = len(quiz)
    topic_scores = {t: round(sum(v) / len(v), 3) for t, v in per_topic.items()}
    weak_topics = sorted(t for t, sc in topic_scores.items() if sc < 0.70)
    return {
        "score": correct,
        "total": total,
        "accuracy": round(correct / total, 3) if total else 0.0,
        "topic_scores": topic_scores,
        "weak_topics": weak_topics,
        "details": details,
    }


def build_targeted_revision_sheet(weak_topics: list[str], facts: list[dict[str, Any]]) -> str:
    if not weak_topics:
        return "# Targeted Revision\n\nNo weak topics flagged — keep reviewing due cards.\n"
    weak_low = {t.lower() for t in weak_topics}
    lines = ["# Targeted Revision Sheet (Weak Topics)", ""]
    for t in weak_topics:
        matching = [f for f in facts if str(f.get("heading") or "").lower() == t.lower() or any(w in str(f.get("text") or "").lower() for w in weak_low if w == t.lower())]
        if not matching:
            continue
        lines.append(f"## {t}")
        for f in matching[:6]:
            lines.append(f"- {f['text']} {{{f['id']}}}")
        lines.append("")
    return "\n".join(lines).strip() + "\n"


def sm2_review(card: dict[str, Any], quality: int, *, today: date | None = None) -> dict[str, Any]:
    """Canonical SM-2 spaced repetition update (quality 0..5)."""
    q = max(0, min(5, int(quality)))
    reps = int(card.get("repetitions", 0))
    interval = int(card.get("interval_days", 0))
    ease = float(card.get("ease_factor", 2.5))
    ref_day = today or date.today()

    if q < 3:
        reps = 0
        interval = 1
    else:
        if reps == 0:
            interval = 1
        elif reps == 1:
            interval = 6
        else:
            interval = max(1, int(round(interval * ease)))
        reps += 1

    ease = max(1.3, round(ease + (0.1 - (5 - q) * (0.08 + (5 - q) * 0.02)), 3))
    due = (ref_day + timedelta(days=interval)).isoformat()
    return {
        **card,
        "repetitions": reps,
        "interval_days": interval,
        "ease_factor": ease,
        "due_date": due,
        "last_quality": q,
    }


def due_cards(cards: list[dict[str, Any]], *, today: date | None = None) -> list[dict[str, Any]]:
    iso = (today or date.today()).isoformat()
    return [c for c in cards if not c.get("due_date") or str(c["due_date"]) <= iso]


def export_anki_csv(cards: list[dict[str, Any]], *, deck_name: str = "NoteForge") -> str:
    """Export flashcards to Anki-importable CSV (Front, Back, Tags)."""
    buf = io.StringIO()
    w = csv.writer(buf)
    for c in cards:
        tags = f"{deck_name} {c.get('card_type', 'basic')} {str(c.get('topic', '')).replace(' ', '_')}"
        w.writerow([c.get("front", ""), c.get("back", ""), tags.strip()])
    return buf.getvalue()
