"""Regression test proving POST /api/pipeline/run calls the SAME shared fit_markdown_and_render_pdf() loop as evals."""

from __future__ import annotations

import json
import secrets
from unittest.mock import AsyncMock, patch

import httpx

from backend.api import pg_studio_routes
from backend.main import app
from tests.conftest import run_async, temp_pg_engines


def test_pipeline_run_invokes_shared_page_fit_loop(pg_owner_cleanup) -> None:
    """Confirm POST /api/pipeline/run executes run_staged_pipeline + fit_markdown_and_render_pdf and returns page_info."""
    captured_fit_calls: list[dict] = []

    async def _run() -> None:
        async with temp_pg_engines() as (app_eng, *_):
            from backend.db.engine import make_session_factory
            from backend.db.runtime import pg_runtime

            prev_sf = pg_runtime.session_factory
            pg_runtime.session_factory = make_session_factory(app_eng)
            try:
                fake_pipe = {
                    "markdown": "# Binary Search\n\n> **TL;DR:** Binary search halves a sorted array in O(log n) time and O(1) space.\n\n## Intuition\n\nDivide the sorted interval in half on every comparison step.\n",
                    "title": "Binary Search",
                    "fact_coverage": 1.0,
                }

                async def _fake_fit(**kwargs):
                    captured_fit_calls.append(kwargs)
                    pg = {
                        "target_min": kwargs["target_min"],
                        "target_max": kwargs["target_max"],
                        "actual_pages": 2,
                        "layout_used": "flowing",
                        "density_used": 1,
                        "within_15pct": True,
                        "delta_pages": 0,
                        "label": "Target 2 pages, actual 2",
                        "adjust_actions": ["density:->1"],
                    }
                    return kwargs["markdown_text"], pg, {"html": "<html></html>", "title": "Binary Search"}, {"page_count": 2}, {"passed": True, "warnings": []}

                transport = httpx.ASGITransport(app=app)
                async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as ac:
                    uname = f"pfit_{secrets.token_hex(4)}"
                    r_su = await ac.post("/api/auth/signup", json={"username": uname, "password": "Cedar!Mountain#9911"})
                    assert r_su.status_code == 200, r_su.text
                    uid = r_su.json()["user"]["id"]
                    pg_owner_cleanup([uid])
                    csrf = ac.cookies.get("nf_csrf") or r_su.json().get("csrf_token", "")
                    hdrs = {"X-CSRF-Token": csrf}

                    r_proj = await ac.post("/api/projects", json={"title": "PageFit Shared Loop"}, headers=hdrs)
                    assert r_proj.status_code == 200, r_proj.text
                    pid = r_proj.json()["id"]

                    req_id = f"pfit_req_{secrets.token_hex(4)}"
                    pg_studio_routes._SEEN_REQUEST_IDS.pop(req_id, None)
                    with (
                        patch("backend.prompt_engine.pipeline.run_staged_pipeline", new=AsyncMock(return_value=fake_pipe)),
                        patch("backend.pdf.page_fit.fit_markdown_and_render_pdf", side_effect=_fake_fit),
                    ):
                        resp = await ac.post(
                            "/api/pipeline/run",
                            headers=hdrs,
                            json={
                                "project_id": pid,
                                "prompt": "binary search notes",
                                "prompt_id": "cs_dsa",
                                "target_min": 2,
                                "target_max": 2,
                                "speed_preset": "balanced",
                                "request_id": req_id,
                            },
                        )
                    assert resp.status_code == 200, resp.text
                    assert len(captured_fit_calls) == 1
                    assert captured_fit_calls[0]["target_min"] == 2
                    assert captured_fit_calls[0]["target_max"] == 2
                    assert captured_fit_calls[0]["run_adjust_loop"] is True
                    assert "event: markdown_replace" in resp.text
                    assert "event: done" in resp.text
                    done_line = resp.text.split("event: done\ndata: ", 1)[1].splitlines()[0]
                    done_obj = json.loads(done_line)
                    assert done_obj["page_info"]["actual_pages"] == 2
                    assert done_obj["page_info"]["within_15pct"] is True
                    assert done_obj["page_info"]["adjust_actions"] == ["density:->1"]
            finally:
                pg_runtime.session_factory = prev_sf

    run_async(_run())
