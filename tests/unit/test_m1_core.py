"""M1 unit tests: sampling guardrails, OOM backoff, Length Advisor YAML, PostgreSQL FTS."""

from __future__ import annotations

from backend.config import AppSettings, SpeedPreset, load_length_config
from backend.llm.ollama_client import is_oom_error, next_smaller_ctx
from backend.llm.sampling import build_ollama_options
from tests.conftest import run_async, temp_pg_user_repo


def test_writing_temperature_guardrail_clamps_low_temp() -> None:
    s = AppSettings(temperature=0.1, presence_penalty=0.2)
    res = build_ollama_options(s, purpose="write")
    assert res.options["temperature"] >= 0.35
    assert res.options["presence_penalty"] >= 1.0
    assert res.think is False
    assert len(res.warnings) >= 2


def test_deep_think_blocked_for_write_allowed_for_plan() -> None:
    s = AppSettings(speed_preset=SpeedPreset.BALANCED)
    write_res = build_ollama_options(s, purpose="write", deep_think_requested=True)
    assert write_res.think is False

    plan_res = build_ollama_options(s, purpose="plan", deep_think_requested=True)
    assert plan_res.think is True

    fast_s = AppSettings(speed_preset=SpeedPreset.FAST)
    fast_plan = build_ollama_options(fast_s, purpose="plan", deep_think_requested=True)
    assert fast_plan.think is False


def test_oom_detection_and_ctx_backoff() -> None:
    assert is_oom_error("CUDA error: out of memory")
    assert is_oom_error("model requires more system memory than available")
    assert not is_oom_error("model not found")
    assert next_smaller_ctx(8192) == 6144
    assert next_smaller_ctx(6144) == 4096
    assert next_smaller_ctx(2048) is None


def test_length_yaml_loads() -> None:
    cfg = load_length_config()
    assert cfg["options"]["cheat_sheet"]["min_pages"] == 1
    assert cfg["options"]["cheat_sheet"]["max_pages"] == 6
    assert cfg["adjustment"]["tolerance_pct"] == 10
    assert cfg["additives"]["code_lines_per_page"] == 40


def test_postgres_fts_and_note_prefs() -> None:
    async def _run() -> None:
        async with temp_pg_user_repo() as (_uid, _uname, repo, _owner, _sf):
            p = await repo.create_project(title="Binary Search Mastery", tags=["dsa", "search"], cs_domain="dsa")
            await repo.save_document(p["id"], "# Binary Search\nDivide and conquer on sorted arrays.")
            hits = await repo.list_projects(search="sorted")
            assert len(hits) == 1
            assert hits[0]["id"] == p["id"]

            await repo.set_pref("note_preferences", {"dsa": {"choice": "standard", "glossary": True}})
            prefs = await repo.get_pref("note_preferences")
            assert prefs["dsa"]["choice"] == "standard"

    run_async(_run())
