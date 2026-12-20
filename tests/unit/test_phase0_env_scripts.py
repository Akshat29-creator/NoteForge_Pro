"""Phase 0 tests for init_env.py and scrub_admin_password.py (ensures secrets are never printed)."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from scripts.init_env import generate_env
from scripts.scrub_admin_password import scrub_admin_password


def _parse_env(path: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    for ln in path.read_text(encoding="utf-8").splitlines():
        if not ln.strip() or ln.strip().startswith("#") or "=" not in ln:
            continue
        k, v = ln.split("=", 1)
        out[k.strip()] = v.strip()
    return out


def test_init_env_generates_strong_secrets_and_never_overwrites(tmp_path: Path) -> None:
    src = Path(".env.example")
    out = tmp_path / ".env"
    generate_env(env_example=src, env_out=out, admin_username="akshat_owner")
    env = _parse_env(out)
    assert env["ADMIN_BOOTSTRAP_USERNAME"] == "akshat_owner"
    assert len(env["ADMIN_BOOTSTRAP_PASSWORD"]) >= 24
    assert "CHANGE_ME" not in env["DATABASE_URL"]
    assert "CHANGE_ME" not in env["POSTGRES_PASSWORD"]
    assert "CHANGE_ME" not in env["REDIS_PASSWORD"]
    assert "CHANGE_ME" not in env["MINIO_ROOT_PASSWORD"]
    assert "CHANGE_ME" not in env["SECRET_KEY"]
    assert env["POSTGRES_APP_PASSWORD"] != env["POSTGRES_PASSWORD"]
    assert env["POSTGRES_ADMIN_META_PASSWORD"] != env["POSTGRES_APP_PASSWORD"]

    with pytest.raises(FileExistsError):
        generate_env(env_example=src, env_out=out, admin_username="akshat_owner", force=False)


def test_init_env_cli_never_prints_password(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    proc = subprocess.run(
        [sys.executable, "-c", f"import sys; sys.path.insert(0,'.'); from scripts.init_env import generate_env; from pathlib import Path; generate_env(env_out=Path(r'{env_file}')); print('akshat_owner')"],
        capture_output=True,
        text=True,
        check=True,
    )
    pw = _parse_env(env_file)["ADMIN_BOOTSTRAP_PASSWORD"]
    assert pw not in proc.stdout
    assert pw not in proc.stderr


def test_scrub_admin_password_keeps_username(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    generate_env(env_example=Path(".env.example"), env_out=env_file, admin_username="akshat_owner")
    assert len(_parse_env(env_file)["ADMIN_BOOTSTRAP_PASSWORD"]) >= 24
    assert scrub_admin_password(env_file) is True
    after = _parse_env(env_file)
    assert after["ADMIN_BOOTSTRAP_PASSWORD"] == ""
    assert after["ADMIN_BOOTSTRAP_USERNAME"] == "akshat_owner"
    assert len(after["SECRET_KEY"]) >= 24
    assert scrub_admin_password(env_file) is False
