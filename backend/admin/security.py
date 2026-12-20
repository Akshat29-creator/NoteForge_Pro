"""Separate cryptographic primitives, TOTP/QR, redaction, and IP guards for Admin.

Strictly env-only secrets (`ADMIN_FERNET_KEY` and `ADMIN_CSRF_SECRET`).
Zero `.admin_*` disk files and zero SQLite dependencies.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import io
import ipaddress
import os
import re
import secrets
from datetime import datetime, timezone
from typing import Any

import pyotp
import qrcode
from cryptography.fernet import Fernet

from backend.auth.security import LoginRateLimiter, constant_time_equals, hash_token

# Strictly separate cookie, paths, secrets, and timeouts from regular user auth (`nf_user`)
ADMIN_COOKIE_NAME = "nf_admin"
ADMIN_COOKIE_PATH = "/admin"
ADMIN_IDLE_TIMEOUT_S = 30 * 60       # 30 minutes idle
ADMIN_ABS_TIMEOUT_S = 8 * 3600       # 8 hours absolute
ADMIN_STEP_UP_WINDOW_S = 5 * 60      # 5 minutes step-up freshness
BOOTSTRAP_TOKEN_TTL_S = 30 * 60      # 30 minutes single-use setup token

GENESIS_HASH = "0" * 64
_RUNTIME_ROTATED_CSRF: bytes | None = None


def _get_fernet() -> Fernet:
    env_key = (os.getenv("ADMIN_FERNET_KEY") or "").strip()
    if not env_key:
        raise RuntimeError("ADMIN_FERNET_KEY environment variable is required (disk secret files are disabled).")
    return Fernet(env_key.encode("ascii"))


def get_admin_csrf_master_secret() -> bytes:
    if _RUNTIME_ROTATED_CSRF is not None:
        return _RUNTIME_ROTATED_CSRF
    env_csrf = (os.getenv("ADMIN_CSRF_SECRET") or "").strip()
    if not env_csrf:
        raise RuntimeError("ADMIN_CSRF_SECRET environment variable is required (disk secret files are disabled).")
    return env_csrf.encode("ascii")


def rotate_admin_secrets() -> dict[str, str]:
    """Rotate in-memory CSRF master secret (persist by updating ADMIN_CSRF_SECRET in .env)."""
    global _RUNTIME_ROTATED_CSRF
    _RUNTIME_ROTATED_CSRF = secrets.token_hex(32).encode("ascii")
    return {
        "rotated": "admin_csrf_secret_memory",
        "note": "Update ADMIN_CSRF_SECRET in .env to persist across restarts.",
        "at": datetime.now(timezone.utc).isoformat(),
    }


def sign_admin_csrf(session_id: str, session_csrf_secret: str) -> str:
    msg = f"{session_id}:{session_csrf_secret}".encode("utf-8")
    return hmac.new(get_admin_csrf_master_secret(), msg, hashlib.sha256).hexdigest()


def verify_admin_csrf_token(provided: str | None, session_id: str, session_csrf_secret: str) -> bool:
    if not provided:
        return False
    return constant_time_equals(provided, sign_admin_csrf(session_id, session_csrf_secret))


def encrypt_secret(plaintext: str) -> str:
    return _get_fernet().encrypt(plaintext.encode("utf-8")).decode("ascii")


def decrypt_secret(ciphertext: str) -> str:
    return _get_fernet().decrypt(ciphertext.encode("ascii")).decode("utf-8")


def generate_totp_secret() -> str:
    return pyotp.random_base32()


def build_totp_qr_data_url(secret: str, username: str, issuer: str = "NoteForge Pro ADMIN") -> tuple[str, str]:
    uri = pyotp.TOTP(secret).provisioning_uri(name=username, issuer_name=issuer)
    qr = qrcode.QRCode(version=1, box_size=5, border=2)
    qr.add_data(uri)
    qr.make(fit=True)
    img = qr.make_image(fill_color="#1E1B4B", back_color="#FFFFFF")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return uri, f"data:image/png;base64,{b64}"


def verify_totp_code(secret_b32: str, code: str) -> bool:
    cleaned = re.sub(r"\s+|-", "", code or "")
    if not secret_b32 or not re.fullmatch(r"\d{6}", cleaned):
        return False
    try:
        return bool(pyotp.TOTP(secret_b32).verify(cleaned, valid_window=1))
    except Exception:
        return False


_BACKUP_ALPHA = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def generate_admin_backup_codes(count: int = 10) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    for _ in range(count):
        raw = "".join(secrets.choice(_BACKUP_ALPHA) for _ in range(10))
        pretty = f"{raw[:5]}-{raw[5:]}"
        out.append((pretty, hash_admin_backup_code(pretty)))
    return out


def hash_admin_backup_code(code: str) -> str:
    norm = re.sub(r"[^A-Z0-9]", "", (code or "").upper())
    return hash_token(f"adm-bk:{norm}")


def generate_invite_code() -> tuple[str, str]:
    raw = f"NFI-{secrets.token_urlsafe(12).replace('-', '').replace('_', '')[:16].upper()}"
    return raw, hash_invite_code(raw)


def hash_invite_code(code: str) -> str:
    norm = (code or "").strip().upper()
    return hash_token(f"adm-inv:{norm}")


def is_loopback_ip(ip_addr: str) -> bool:
    s = (ip_addr or "").strip()
    if s in {"127.0.0.1", "::1", "localhost", "testclient"}:
        return True
    try:
        return ipaddress.ip_address(s).is_loopback
    except ValueError:
        return False


def is_ip_allowed(ip_addr: str, cidrs: list[str] | None) -> bool:
    if not cidrs:
        return True
    if is_loopback_ip(ip_addr):
        return True
    try:
        ip = ipaddress.ip_address((ip_addr or "").strip())
    except ValueError:
        return False
    for raw in cidrs:
        try:
            if ip in ipaddress.ip_network(str(raw).strip(), strict=False):
                return True
        except ValueError:
            continue
    return False


def create_admin_rate_limiter() -> LoginRateLimiter:
    return LoginRateLimiter(
        window_s=900.0,
        max_account_failures=3,
        max_ip_failures=6,
        lockout_s=1800.0,
        max_signup_per_ip_hour=5,
    )


_SECRET_KEYS = re.compile(r"(password|secret|token|csrf|totp|cookie|authorization|api_?key|passphrase|recovery|backup_code)", re.I)
_CONTENT_KEYS = re.compile(r"(markdown|extracted_text|content_text|prompt|message|messages|query|note_text|file_bytes)", re.I)
_TOKEN_RE = re.compile(r"(Bearer\s+[A-Za-z0-9._\-]+|nf_(?:user|admin|session)=[^;\s]+)", re.I)


def redact_text(text: str) -> str:
    if not text:
        return ""
    s = _TOKEN_RE.sub("[REDACTED]", str(text))
    s = re.sub(r"([A-Za-z0-9+/]{80,}=*)", "[BLOB_REDACTED]", s)
    return s


def redact_value(val: Any, depth: int = 0) -> Any:
    if depth > 6 or val is None:
        return val
    if isinstance(val, dict):
        out: dict[str, Any] = {}
        for k, v in val.items():
            ks = str(k)
            if _SECRET_KEYS.search(ks):
                out[ks] = "[REDACTED]"
            elif _CONTENT_KEYS.search(ks):
                out[ks] = "[CONTENT_REDACTED]"
            else:
                out[ks] = redact_value(v, depth + 1)
        return out
    if isinstance(val, list):
        return [redact_value(x, depth + 1) for x in val[:50]]
    if isinstance(val, str):
        return redact_text(val)
    return val


def sanitize_landing_yaml_obj(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {k: sanitize_landing_yaml_obj(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [sanitize_landing_yaml_obj(x) for x in obj]
    if isinstance(obj, str):
        s = re.sub(r"<script\b[^>]*>.*?</script>", "", obj, flags=re.I | re.S)
        s = re.sub(r"\bon[a-z]+\s*=", "", s, flags=re.I)
        if re.match(r"^\s*(javascript|vbscript|data:text/html):", s, flags=re.I):
            return ""
        return s
    return obj


def validate_safe_url(url: str) -> bool:
    s = (url or "").strip()
    if not s or s.startswith("PLACEHOLDER_"):
        return True
    if s.startswith(("#", "./", "/")):
        return ".." not in s and "\x00" not in s
    if s.startswith(("https://", "http://", "mailto:")):
        return True
    return False
