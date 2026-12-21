"""Integration test for short-prompt clarify flow (POST /api/advisor/analyze -> POST /api/pipeline/run)."""

from __future__ import annotations

import json
import secrets
from unittest.mock import AsyncMock, patch

import httpx

from backend.api import pg_studio_routes
from backend.main import app
from tests.conftest import run_async, temp_pg_engines


def test_short_prompt_clarify_concept_notes_and_gk_label(pg_owner_cleanup) -> None:
    """Confirm tiny prompt triggers clarify ('Concept notes') and pipeline honors clarify_choice + labels GK."""
    captured_pipe_kwargs: list[dict] = []

    async def _run() -> None:
        async with temp_pg_engines() as (app_eng, *_):
            from backend.db.engine import make_session_factory
            from backend.db.runtime import pg_runtime

            prev_sf = pg_runtime.session_factory
            pg_runtime.session_factory = make_session_factory(app_eng)
            try:
                transport = httpx.ASGITransport(app=app)
                async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as ac:
                    uname = f"clr_{secrets.token_hex(4)}"
                    r_su = await ac.post("/api/auth/signup", json={"username": uname, "password": "Birch!Harbor#7711"})
                    assert r_su.status_code == 200, r_su.text
                    uid = r_su.json()["user"]["id"]
                    pg_owner_cleanup([uid])
                    csrf = ac.cookies.get("nf_csrf") or r_su.json().get("csrf_token", "")
                    hdrs = {"X-CSRF-Token": csrf}

                    r_proj = await ac.post("/api/projects", json={"title": "Mutex vs Semaphore"}, headers=hdrs)
                    assert r_proj.status_code == 200
                    pid = r_proj.json()["id"]

                    # 1. Analyze tiny prompt -> must return clarify_required=True with 'Concept notes' option
                    r_adv = await ac.post(
                        "/api/advisor/analyze",
                        headers=hdrs,
                        json={"project_id": pid, "text": "Mutex vs Semaphore"},
                    )
                    assert r_adv.status_code == 200, r_adv.text
                    adv = r_adv.json()
                    assert adv["clarify_required"] is True
                    opts = [o["label"] for o in adv["clarify"]["options"]]
                    assert any("concept notes" in lbl.lower() for lbl in opts), opts

                    # 2. Submit pipeline with clarify_choice='Concept notes' and expand_general_knowledge=True
                    async def _fake_pipe(**kwargs):
                        captured_pipe_kwargs.append(kwargs)
                        return {
                            "markdown": "# Mutex vs Semaphore\n\n> **TL;DR:** Mutex enforces owner-based mutual exclusion; Semaphore tracks counts without ownership.\n\n## Core Definitions\nMutex has an owner; semaphore is a counter.\n",
                            "title": "Mutex vs Semaphore",
                            "fact_coverage": 1.0,
                        }

                    async def _fake_fit(**kwargs):
                        return kwargs["markdown_text"], {"target_min": 2, "target_max": 2, "actual_pages": 2, "within_15pct": True, "label": "Target 2 pages, actual 2"}, {"html": "<html></html>"}, {"page_count": 2}, {"passed": True, "warnings": []}

                    req_id = f"clr_req_{secrets.token_hex(4)}"
                    pg_studio_routes._SEEN_REQUEST_IDS.pop(req_id, None)
                    with (
                        patch("backend.prompt_engine.pipeline.run_staged_pipeline", side_effect=_fake_pipe),
                        patch("backend.pdf.page_fit.fit_markdown_and_render_pdf", side_effect=_fake_fit),
                    ):
                        r_run = await ac.post(
                            "/api/pipeline/run",
                            headers=hdrs,
                            json={
                                "project_id": pid,
                                "prompt": "Mutex vs Semaphore",
                                "prompt_id": "cs_core",
                                "clarify_choice": "Concept notes",
                                "expand_general_knowledge": True,
                                "target_min": 2,
                                "target_max": 2,
                                "request_id": req_id,
                            },
                        )
                    assert r_run.status_code == 200, r_run.text
                    assert captured_pipe_kwargs
                    assert captured_pipe_kwargs[0]["expand_gk"] is True
                    assert any("Concept notes" in c["text"] for c in captured_pipe_kwargs[0]["chunks"])
                    rep_line = r_run.text.split("event: markdown_replace\ndata: ", 1)[1].splitlines()[0]
                    md_out = json.loads(rep_line)["markdown"]
                    assert "general knowledge" in md_out.lower() and "sourced" in md_out.lower()
            finally:
                pg_runtime.session_factory = prev_sf

    run_async(_run())
