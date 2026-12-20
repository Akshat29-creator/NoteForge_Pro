"""Generate .env from .env.example with strong random secrets and single bootstrap admin.

SAFETY:
- Never overwrites an existing .env without --force.
- NEVER prints generated secrets or the admin password to stdout, stderr, or logs.
- Restricts file permissions (0600 on POSIX; current-user-only ACL via icacls on Windows).
"""

from __future__ import annotations

import argparse
import base64
import os
import secrets
import stat
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _strong_secret(nbytes: int = 32) -> str:
    return secrets.token_urlsafe(nbytes)


def _restrict_permissions(path: Path) -> None:
    if os.name == "nt":
        user = os.environ.get("USERNAME") or ""
        if user:
            try:
                subprocess.run(
                    ["icacls", str(path), "/inheritance:r", "/grant:r", f"{user}:(R,W)"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    check=False,
                )
            except Exception:
                pass
    else:
        os.chmod(path, stat.S_IRUSR | stat.S_IWUSR)


def generate_env(
    *,
    env_example: Path | None = None,
    env_out: Path | None = None,
    admin_username: str = "akshat_owner",
    force: bool = False,
) -> Path:
    src = env_example or (ROOT / ".env.example")
    dst = env_out or (ROOT / ".env")
    if dst.exists() and not force:
        raise FileExistsError(f"{dst} already exists. Refusing to overwrite without --force.")
    if not src.is_file():
        raise FileNotFoundError(f"Template not found: {src}")

    pg_owner_pw = _strong_secret(24)
    pg_app_pw = _strong_secret(24)
    pg_meta_pw = _strong_secret(24)
    redis_pw = _strong_secret(24)
    minio_pw = _strong_secret(24)
    secret_key = _strong_secret(48)
    session_pepper = _strong_secret(32)
    admin_csrf = _strong_secret(32)
    admin_fernet_key = base64.urlsafe_b64encode(secrets.token_bytes(32)).decode("ascii")
    cfg_key = _strong_secret(32)
    # >= 24 characters URL-safe random admin password (never printed!)
    admin_pw = _strong_secret(24)
    pgadmin_pw = _strong_secret(20)
    grafana_pw = _strong_secret(20)

    replacements = {
        "SECRET_KEY": secret_key,
        "SESSION_PEPPER": session_pepper,
        "ADMIN_CSRF_SECRET": admin_csrf,
        "ADMIN_FERNET_KEY": admin_fernet_key,
        "CONFIG_ENCRYPTION_KEY": cfg_key,
        "ADMIN_BOOTSTRAP_USERNAME": admin_username.strip() or "akshat_owner",
        "ADMIN_BOOTSTRAP_PASSWORD": admin_pw,
        "POSTGRES_PASSWORD": pg_owner_pw,
        "POSTGRES_APP_PASSWORD": pg_app_pw,
        "POSTGRES_ADMIN_META_PASSWORD": pg_meta_pw,
        "DATABASE_URL": f"postgresql+asyncpg://noteforge_app:{pg_app_pw}@db:5432/noteforge",
        "MIGRATION_DATABASE_URL": f"postgresql+asyncpg://noteforge_owner:{pg_owner_pw}@db:5432/noteforge",
        "ADMIN_META_DATABASE_URL": f"postgresql+asyncpg://noteforge_admin_meta:{pg_meta_pw}@db:5432/noteforge",
        "REDIS_PASSWORD": redis_pw,
        "REDIS_CACHE_URL": f"redis://:{redis_pw}@redis:6379/0",
        "REDIS_QUEUE_URL": f"redis://:{redis_pw}@redis:6379/1",
        "MINIO_ROOT_PASSWORD": minio_pw,
        "PGADMIN_PASSWORD": pgadmin_pw,
        "GRAFANA_ADMIN_PASSWORD": grafana_pw,
    }

    lines_out: list[str] = []
    for raw_line in src.read_text(encoding="utf-8").splitlines():
        if raw_line.strip().startswith("#") or "=" not in raw_line:
            lines_out.append(raw_line)
            continue
        k, _ = raw_line.split("=", 1)
        key = k.strip()
        if key in replacements:
            lines_out.append(f"{key}={replacements[key]}")
        else:
            lines_out.append(raw_line)

    dst.write_text("\n".join(lines_out) + "\n", encoding="utf-8")
    _restrict_permissions(dst)
    return dst


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate .env with strong random secrets.")
    parser.add_argument("--admin-username", default="akshat_owner", help="Bootstrap owner admin username")
    parser.add_argument("--force", action="store_true", help="Overwrite existing .env")
    args = parser.parse_args()
    try:
        out = generate_env(admin_username=args.admin_username, force=args.force)
    except FileExistsError as exc:
        print(f"SKIPPED: {exc}")
        return 1
    print(f"Created {out.name} with restricted permissions.")
    print(f"Bootstrap admin username: {args.admin_username}")
    print("Admin password is stored ONLY in .env (never printed here). Open .env locally to read it once.")
    print("After your first admin login and TOTP setup, run: make scrub-admin-password")
    return 0


if __name__ == "__main__":
    sys.exit(main())
