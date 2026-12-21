"""Phase 7 Integration & IDOR tests for Study Pack, Practice/SM-2, Merge, Fact-Check,
Compare, Batch, Presets, PPTX export, Rules API, and Figures slot controls against isolated Postgres.
"""

from __future__ import annotations

import secrets
import uuid

from sqlalchemy import text

from backend.db.engine import user_scoped_session
from backend.db.uuids import uuid7
from tests.conftest import get_test_base_url as api_base_url
from tests.conftest import run_async, signup_http_user, temp_pg_engines


def test_phase7_study_features_and_idor_isolation(pg_owner_cleanup):
    ua = f"p7_a_{secrets.token_hex(4)}"
    ub = f"p7_b_{secrets.token_hex(4)}"
    ca, da, ha = signup_http_user(api_base_url(), ua, "Amber!Mountain#4411")
    cb, db, hb = signup_http_user(api_base_url(), ub, "Cedar!Valley#8822")
    pg_owner_cleanup([da["user"]["id"], db["user"]["id"]])

    try:
        # User A creates two projects with grounded Markdown + a Python snippet + a figure slot
        pa = ca.post("/api/projects", json={"title": "Binary Search P7"}, headers=ha).json()["id"]
        pa2 = ca.post("/api/projects", json={"title": "Two Pointers P7"}, headers=ha).json()["id"]
        md_a = (
            "# Binary Search\n\n"
            "> **TL;DR:** Binary search locates a target inside a sorted array by halving the search interval "
            "each step with lo and hi pointers while maintaining O(log n) worst-case time complexity and O(1) space.\n\n"
            "## Binary Search\n"
            "Binary Search: halves the sorted search interval each iteration for O(log n) lookup.\n\n"
            "## Complexity\n"
            "Best O(1), average O(log n), worst O(log n), space O(1).\n\n"
            "```python\n"
            "def bs(a, t):\n"
            "    lo, hi = 0, len(a) - 1\n"
            "    while lo <= hi:\n"
            "        m = (lo + hi) // 2\n"
            "        if a[m] == t: return m\n"
            "        if a[m] < t: lo = m + 1\n"
            "        else: hi = m - 1\n"
            "    return -1\n"
            "print(bs([1,3,5,7], 5))\n"
            "# Expected Output: 2\n"
            "```\n"
        )
        assert ca.put(f"/api/projects/{pa}/document", json={"markdown": md_a, "summary": "init"}, headers=ha).status_code == 200
        assert ca.put(f"/api/projects/{pa2}/document", json={"markdown": "# Two Pointers\n\nTwo Pointers: maintains two indices on sorted arrays.\n", "summary": "init"}, headers=ha).status_code == 200

        # 1. Study Pack + Quiz + SM-2 + Anki CSV
        rp = ca.post(f"/api/study/{pa}/pack", json={"verify_code": False}, headers=ha)
        assert rp.status_code == 200, rp.text
        pack = rp.json()
        assert pack["flashcards"] and pack["quiz"]

        r_sub = ca.post(f"/api/study/{pa}/quiz/submit", json={"answers": {pack["quiz"][0]["id"]: pack["quiz"][0]["answer"]}}, headers=ha)
        assert r_sub.status_code == 200 and r_sub.json()["total"] == len(pack["quiz"])

        r_due = ca.get(f"/api/study/flashcards/due?project_id={pa}")
        assert r_due.status_code == 200 and r_due.json()["due_count"] >= 1
        card_id = r_due.json()["due"][0]["id"]
        r_rev = ca.post(f"/api/study/flashcards/{card_id}/review", json={"quality": 5}, headers=ha)
        assert r_rev.status_code == 200 and r_rev.json()["interval_days"] == 1
        assert ca.get(f"/api/study/flashcards/export/anki.csv?project_id={pa}").status_code == 200

        # 2. Merge (preview + apply), Fact-Check, Compare, Batch, Presets, PPTX export
        r_mg = ca.post(f"/api/study/{pa}/merge", json={"new_text": "Overflow guard uses lo + (hi - lo) // 2.", "apply": False}, headers=ha)
        assert r_mg.status_code == 200 and r_mg.json()["added_count"] >= 1
        r_fc = ca.post(f"/api/study/{pa}/fact-check", json={"reference_outline": ["Binary Search", "Edge Cases"]}, headers=ha)
        assert r_fc.status_code == 200 and r_fc.json()["rewritten"] is False
        r_cmp = ca.post("/api/study/compare", json={"project_a_id": pa, "project_b_id": pa2}, headers=ha)
        assert r_cmp.status_code == 200 and "comparison_table_md" in r_cmp.json()
        r_bat = ca.post("/api/study/batch", json={"project_ids": [pa, pa2], "merge_master": True}, headers=ha)
        assert r_bat.status_code == 200 and r_bat.json()["mode"] == "master_book"
        r_pr = ca.post("/api/study/presets", json={"name": "Exam Crisp", "theme_id": "codex", "summary_mode": "standard", "print_profile": "screen"}, headers=ha)
        assert r_pr.status_code == 200
        preset_id = r_pr.json()["id"]
        assert ca.get("/api/study/presets").status_code == 200

        r_pptx = ca.get(f"/api/projects/{pa}/export/pptx")
        assert r_pptx.status_code == 200 and len(r_pptx.content) > 1000

        # 3. Rules API (verifies our store.py column fix against live Postgres!)
        r_rules = ca.get("/api/rules/catalog")
        assert r_rules.status_code == 200 and len(r_rules.json()["rules"]) == 39
        r_ev = ca.post("/api/rules/evaluate", json={"markdown": md_a, "auto_fix": False}, headers=ha)
        assert r_ev.status_code == 200 and r_ev.json()["rule_count"] == 39
        r_fa = ca.post("/api/rules/finding-action", json={"rule_id": "S1", "location": "document", "action": "accepted"}, headers=ha)
        assert r_fa.status_code == 200

        # 4. Figures ledger & action endpoint
        async def _seed_fig() -> None:
            async with temp_pg_engines() as (app_eng, *_):
                from backend.db.engine import make_session_factory
                sf = make_session_factory(app_eng)
                async with user_scoped_session(sf, da["user"]["id"]) as sess:
                    await sess.execute(
                        text(
                            "INSERT INTO figures (id, user_id, project_id, slot_id, section_title, purpose, concept, decision) "
                            "VALUES (:id, :uid, :pid, 's1', 'Intuition', 'analogy', 'halving a phonebook', 'candidate')"
                        ),
                        {"id": uuid7(), "uid": uuid.UUID(da["user"]["id"]), "pid": uuid.UUID(pa)},
                    )
        run_async(_seed_fig())
        r_led = ca.get(f"/api/images/ledger/{pa}")
        assert r_led.status_code == 200 and len(r_led.json()["slots"]) == 1
        r_lock = ca.post("/api/images/slot/s1/action", json={"project_id": pa, "action": "lock"}, headers=ha)
        assert r_lock.status_code == 200 and r_lock.json()["slots"][0]["locked"] is True

        # 5. IDOR checks: User B CANNOT read, modify, merge, export, or touch any of User A's resources!
        assert cb.get(f"/api/study/{pa}/pack").status_code == 404
        assert cb.post(f"/api/study/{pa}/pack", json={}, headers=hb).status_code == 404
        assert cb.post(f"/api/study/{pa}/quiz/submit", json={"answers": {}}, headers=hb).status_code == 404
        assert cb.post(f"/api/study/flashcards/{card_id}/review", json={"quality": 5}, headers=hb).status_code == 404
        assert cb.get(f"/api/study/flashcards/due?project_id={pa}").status_code == 404
        assert cb.post(f"/api/study/{pa}/merge", json={"new_text": "evil"}, headers=hb).status_code == 404
        assert cb.post(f"/api/study/{pa}/fact-check", json={}, headers=hb).status_code == 404
        assert cb.post("/api/study/compare", json={"project_a_id": pa, "project_b_id": pa2}, headers=hb).status_code == 404
        assert cb.delete(f"/api/study/presets/{preset_id}", headers=hb).status_code == 404
        assert cb.get(f"/api/projects/{pa}/export/pptx").status_code == 404
        assert cb.get(f"/api/images/ledger/{pa}").status_code == 404
        assert cb.post("/api/images/slot/s1/action", json={"project_id": pa, "action": "unlock"}, headers=hb).status_code == 404
        assert cb.get("/api/study/flashcards/due").json()["total"] == 0
    finally:
        ca.close()
        cb.close()
