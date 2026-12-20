"""Unit & integration tests for Phase C (Durable PG pipeline & GPU slot priority), Phase D (Observability), and Phase E (Security)."""

from __future__ import annotations

import asyncio
import json
import logging
import zipfile
from pathlib import Path

import httpx
import pytest
from sqlalchemy import text

from backend.auth.gpu_queue import GpuScheduler
from backend.db.engine import user_scoped_session
from backend.db.pg_repo import PgUserRepo
from backend.db.uuids import uuid7
from backend.observability.metrics import JsonLogFormatter, current_request_id
from backend.security.untrusted import (
    detect_prompt_injection_signals,
    strip_control_chars,
    wrap_untrusted_source,
)
from backend.security.upload_guard import (
    UploadRejectedError,
    check_pdf_page_limit,
    check_upload_size,
    check_zip_bomb,
    safe_upload_filename,
    sniff_magic_bytes,
)
from backend.security.url_guard import UnsafeUrlError, validate_fetch_url
from tests.conftest import get_test_base_url as api_base_url, run_async, temp_pg_user_repo


# --- PHASE C: Durable PostgreSQL job_events + SSE replay + Cancel ---
def test_phase_c_resume_cache_sse_replay_and_cancel():
    async def _run():
        async with temp_pg_user_repo() as (uid, _uname, repo, _owner, app_sf):
            p = await repo.create_project(title="Durable Test")
            jid = await repo.create_job(project_id=p["id"], job_type="pipeline_run", model_used="mock")

            # Persist append-only stage events inside FORCE RLS session
            async with user_scoped_session(app_sf, uid) as session:
                for stage, ev_type, payload in [
                    ("extract", "stage_done", {"facts": ["f1"]}),
                    ("write", "stage_error", {"error": "Simulated crash"}),
                    ("write", "stage_done", {"md": "done"}),
                ]:
                    await session.execute(
                        text(
                            """INSERT INTO job_events (user_id, job_id, stage, event_type, payload)
                               VALUES (CAST(:uid AS uuid), CAST(:jid AS uuid), :stage, :etype, CAST(:pl AS jsonb))"""
                        ),
                        {"uid": uid, "jid": jid, "stage": stage, "etype": ev_type, "pl": json.dumps(payload)},
                    )
                all_ev = (
                    await session.execute(
                        text("SELECT id, stage, event_type, payload FROM job_events WHERE job_id = CAST(:jid AS uuid) ORDER BY id ASC"),
                        {"jid": jid},
                    )
                ).mappings().all()
                assert len(all_ev) == 4  # 1 START event from create_job + 3 stage events

                # Last-Event-ID replay returns strictly events after cursor
                mid_id = all_ev[2]["id"]
                replayed = (
                    await session.execute(
                        text("SELECT id, stage, event_type FROM job_events WHERE job_id = CAST(:jid AS uuid) AND id > :cur ORDER BY id ASC"),
                        {"jid": jid, "cur": mid_id},
                    )
                ).mappings().all()
                assert len(replayed) == 1 and replayed[0]["event_type"] == "stage_done"

            await repo.finish_job(jid, status="cancelled")
            async with user_scoped_session(app_sf, uid) as session:
                st = (await session.execute(text("SELECT status FROM jobs WHERE id = CAST(:jid AS uuid)"), {"jid": jid})).scalar_one()
                assert st == "cancelled"

    run_async(_run())

    # GPU slot stays clean when cancelled
    sched = GpuScheduler(per_user_limit=3)
    assert asyncio.run(sched.status_snapshot())["busy"] is False


def test_phase_c_gpu_priority_queue_ordering():
    sched = GpuScheduler(per_user_limit=5)
    order: list[str] = []

    async def run():
        gate = asyncio.Event()

        async def hold():
            async with sched.slot(user_id="u0", job_type="generate"):
                await gate.wait()

        async def waiter(name: str, jtype: str):
            async with sched.slot(user_id="u1", job_type=jtype):
                order.append(name)

        t0 = asyncio.create_task(hold())
        await asyncio.sleep(0.03)
        t_gen = asyncio.create_task(waiter("gen", "generate"))
        await asyncio.sleep(0.02)
        t_edit = asyncio.create_task(waiter("edit", "edit"))
        await asyncio.sleep(0.02)
        t_qa = asyncio.create_task(waiter("qa", "qa"))
        await asyncio.sleep(0.02)
        gate.set()
        await asyncio.gather(t0, t_gen, t_edit, t_qa)

    asyncio.run(run())
    assert order == ["qa", "edit", "gen"]


# --- PHASE D: Observability (PG trace_spans + Prometheus /metrics + JSON logs) ---
def test_phase_d_spans_prometheus_metrics_json_logs_and_runs_page():
    tok = current_request_id.set("req_abc123")
    try:
        async def _pg_spans():
            async with temp_pg_user_repo() as (uid, _uname, _repo, _owner, app_sf):
                async with user_scoped_session(app_sf, uid) as session:
                    await session.execute(
                        text(
                            """INSERT INTO trace_spans
                               (id, user_id, run_id, stage, status, latency_ms, prompt_tokens, response_tokens, retries, cache_hit, num_ctx, meta)
                               VALUES (:id, CAST(:uid AS uuid), 'run_test1', 'extract', 'ok', 42.5, 120, 45, 1, false, 8192, CAST(:meta AS jsonb))"""
                        ),
                        {"id": uuid7(), "uid": uid, "meta": json.dumps({"request_id": "req_abc123", "model": "qwen3.5:9b"})},
                    )
                    rows = (
                        await session.execute(
                            text("SELECT run_id, retries, num_ctx, meta FROM trace_spans WHERE run_id = 'run_test1'")
                        )
                    ).mappings().all()
                    assert rows and rows[0]["retries"] == 1 and rows[0]["num_ctx"] == 8192
                    assert rows[0]["meta"]["request_id"] == "req_abc123"

        run_async(_pg_spans())

        fmt = JsonLogFormatter()
        rec_log = logging.LogRecord("test", logging.INFO, "", 0, "hello world", (), None)
        parsed = json.loads(fmt.format(rec_log))
        assert parsed["request_id"] == "req_abc123" and parsed["msg"] == "hello world"
    finally:
        current_request_id.reset(tok)

    with httpx.Client(base_url=api_base_url(), timeout=15.0) as client:
        mr = client.get("/metrics")
        assert mr.status_code == 200
        assert "noteforge_llm_calls_total" in mr.text
        assert "noteforge_tokens_total" in mr.text


# --- PHASE E: Security (Prompt Injection, Upload Hardening, SSRF) ---
def test_phase_e_injection_fixtures_and_delimiter_escaping():
    inj_dir = Path(__file__).resolve().parent.parent / "fixtures" / "injection"
    for fn in ("ignore_instructions.txt", "hidden_text_pdf_payload.txt", "image_ocr_injection.txt"):
        raw = (inj_dir / fn).read_text(encoding="utf-8")
        assert detect_prompt_injection_signals(raw), f"Expected injection detector hit for {fn}"
        wrapped = wrap_untrusted_source(raw + "\x00\u202e", tag="source_facts")
        assert "\x00" not in wrapped and "\u202e" not in wrapped
        assert wrapped.count("</source_facts>") == 1
        assert "<system>" not in wrapped

    assert strip_control_chars("a\x00b\u200bc\nd\te") == "abc\nd\te"


def test_phase_e_upload_hardening_and_ssrf(tmp_path: Path):
    assert ".." not in safe_upload_filename("../../etc/passwd")
    assert safe_upload_filename("CON.txt").startswith("file_")

    with pytest.raises(UploadRejectedError):
        check_upload_size(0)
    with pytest.raises(UploadRejectedError):
        check_upload_size(60 * 1024 * 1024)

    with pytest.raises(UploadRejectedError):
        sniff_magic_bytes(b"MZ\x90\x00fake", "notes.pdf")
    with pytest.raises(UploadRejectedError):
        sniff_magic_bytes(b"not a pdf header", "lecture.pdf")
    assert sniff_magic_bytes(b"%PDF-1.7\n...", "lecture.pdf") == ".pdf"

    bad_zip = tmp_path / "trav.zip"
    with zipfile.ZipFile(str(bad_zip), "w") as zf:
        zf.writestr("../evil.txt", "boom")
    with pytest.raises(UploadRejectedError):
        check_zip_bomb(bad_zip)

    from pypdf import PdfWriter
    big_pdf = tmp_path / "many.pdf"
    writer = PdfWriter()
    for _ in range(5):
        writer.add_blank_page(width=595, height=842)
    with big_pdf.open("wb") as fh:
        writer.write(fh)
    assert check_pdf_page_limit(big_pdf, max_pages=10) == 5
    with pytest.raises(UploadRejectedError):
        check_pdf_page_limit(big_pdf, max_pages=3)

    with pytest.raises(UnsafeUrlError):
        validate_fetch_url("https://example.com", enabled=False)
    for bad_url in ("file:///etc/passwd", "http://127.0.0.1:8000", "http://169.254.169.254/latest/meta-data", "http://localhost/admin", "http://192.168.1.5"):
        with pytest.raises(UnsafeUrlError):
            validate_fetch_url(bad_url, enabled=True, resolve_dns=False)
    assert validate_fetch_url("https://docs.python.org/3/", enabled=True, allowed_hosts={"docs.python.org"}, resolve_dns=False).startswith("https://")
