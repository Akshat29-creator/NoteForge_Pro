"""Remove ADMIN_BOOTSTRAP_PASSWORD from .env after first successful admin login (keeps username)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def scrub_admin_password(env_path: Path | None = None) -> bool:
    target = env_path or (ROOT / ".env")
    if not target.is_file():
        print(f"No .env file found at {target}")
        return False
    lines = target.read_text(encoding="utf-8").splitlines()
    changed = False
    out: list[str] = []
    for ln in lines:
        if ln.startswith("ADMIN_BOOTSTRAP_PASSWORD="):
            val = ln.split("=", 1)[1]
            if val:
                changed = True
            out.append("ADMIN_BOOTSTRAP_PASSWORD=")
        else:
            out.append(ln)
    target.write_text("\n".join(out) + "\n", encoding="utf-8")
    return changed


def main() -> int:
    parser = argparse.ArgumentParser(description="Scrub ADMIN_BOOTSTRAP_PASSWORD from .env")
    parser.add_argument("--env-file", default=None, help="Path to .env file")
    args = parser.parse_args()
    changed = scrub_admin_password(Path(args.env_file) if args.env_file else None)
    if changed:
        print("Removed ADMIN_BOOTSTRAP_PASSWORD from .env (kept ADMIN_BOOTSTRAP_USERNAME).")
    else:
        print("ADMIN_BOOTSTRAP_PASSWORD was already empty.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
