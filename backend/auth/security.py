"""Cryptographic helpers, password policy, rate limiting, and safe per-user path isolation."""

from __future__ import annotations

import hashlib
import hmac
import math
import re
import secrets
import shutil
import threading
import time
from collections import deque
from pathlib import Path
from typing import Any

from backend.config import DATA_DIR

# Try argon2id first (preferred), fall back to bcrypt cleanly.
_ARGON2_HASHER = None
_HASH_ALGO = "none"
try:
    from argon2 import PasswordHasher, Type
    from argon2.exceptions import InvalidHashError, VerifyMismatchError

    _ARGON2_HASHER = PasswordHasher(
        time_cost=2,
        memory_cost=32768,  # 32 MiB — balanced for local Windows laptops
        parallelism=2,
        hash_len=32,
        salt_len=16,
        type=Type.ID,
    )
    _HASH_ALGO = "argon2id"
except Exception:
    _ARGON2_HASHER = None

_BCRYPT = None
try:
    import bcrypt as _bcrypt_mod

    _BCRYPT = _bcrypt_mod
    if _HASH_ALGO == "none":
        _HASH_ALGO = "bcrypt"
except Exception:
    _BCRYPT = None

if _HASH_ALGO == "none":
    raise RuntimeError("Neither argon2-cffi nor bcrypt is installed; cannot hash passwords safely.")

# Session & cookie defaults (strictly separate from admin `nf_admin` Path=/admin!)
SESSION_COOKIE_NAME = "nf_user"
IDLE_TIMEOUT_STANDARD_S = 2 * 3600       # 2 hours idle
ABS_TIMEOUT_STANDARD_S = 24 * 3600       # 24 hours absolute
IDLE_TIMEOUT_REMEMBER_S = 7 * 24 * 3600  # 7 days idle
ABS_TIMEOUT_REMEMBER_S = 30 * 24 * 3600  # 30 days absolute
GUEST_MAX_AGE_S = 24 * 3600              # 24 hours ephemeral guest workspace
MIN_PASSWORD_LEN = 10
DEFAULT_QUOTA_BYTES = 2 * 1024 * 1024 * 1024  # 2 GiB per user default

# Recovery code alphabet (excludes ambiguous 0/O/1/I/L)
_RECOVERY_ALPHABET = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"

# Bundled common/breached weak password set (checked case-insensitively)
COMMON_PASSWORDS: frozenset[str] = frozenset({
    "password", "password1", "password12", "password123", "password1234",
    "password!", "passw0rd", "p@ssword", "p@ssw0rd", "p@ssw0rd123",
    "1234567890", "12345678901", "123456789012", "0123456789", "9876543210",
    "qwertyuiop", "qwerty1234", "qwerty12345", "asdfghjkl", "zxcvbnm123",
    "letmein123", "letmein1234", "welcome123", "welcome1234", "admin12345",
    "administrator", "iloveyou12", "iloveyou123", "monkey1234", "dragon1234",
    "sunshine12", "princess12", "football12", "baseball12", "trustno123",
    "superman12", "batman1234", "master1234", "shadow1234", "michael123",
    "charlie123", "jessica123", "daniel1234", "jennifer12", "hunter1234",
    "starwars12", "pokemon123", "minecraft1", "noteforge1", "noteforge123",
    "noteforgepro", "changeme12", "changeme123", "default123", "secret1234",
    "testing123", "temp123456", "login12345", "access1234", "abc1234567",
    "abcdefghij", "aaaaaaaaaa", "bbbbbbbbbb", "1111111111", "0000000000",
    "qazwsxedcr", "1qaz2wsx3e", "1q2w3e4r5t", "zaq12wsxcde", "football99",
    "soccer1234", "basketball", "chocolate1", "computer12", "internet12",
    "security12", "freedom123", "whatever12", "killer1234", "buster1234",
    "jordan1234", "taylor1234", "thomas1234", "andrew1234", "anthony123",
    "matthew123", "nicholas12", "christopher", "alexander1", "benjamin12",
    "summer2024", "summer2025", "summer2026", "winter2024", "winter2025",
    "winter2026", "spring2025", "spring2026", "autumn2025", "autumn2026",
    "india12345", "delhi12345", "mumbai1234", "bangalore1", "student123",
    "college123", "university", "study12345", "notes12345", "localuser1",
    "password2024", "password2025", "password2026", "adminadmin", "rootroot12",
    "testtest12", "demo123456", "sample1234", "example123", "mysecret12",
    "hello12345", "helloworld", "goodmorning", "sunflower1", "butterfly1",
    "strawberry", "watermelon", "pepperoni1", "cinderella", "wonderful1",
    "beautiful1", "everything", "nothing123", "forever123", "love123456",
    "happy12345", "lucky12345", "ninja12345", "pirate1234", "ranger1234",
})


def active_hash_algo() -> str:
    return _HASH_ALGO


def new_unguessable_id(prefix: str = "") -> str:
    token = secrets.token_hex(12)  # 96 bits of entropy
    return f"{prefix}_{token}" if prefix else token


def hash_password(password: str) -> str:
    if _ARGON2_HASHER is not None:
        return _ARGON2_HASHER.hash(password)
    assert _BCRYPT is not None
    hashed = _BCRYPT.hashpw(password.encode("utf-8"), _BCRYPT.gensalt(rounds=12))
    return hashed.decode("ascii")


def verify_password(password: str, stored_hash: str) -> bool:
    if not stored_hash or not password:
        return False
    try:
        if stored_hash.startswith("$argon2") and _ARGON2_HASHER is not None:
            return bool(_ARGON2_HASHER.verify(stored_hash, password))
        if stored_hash.startswith(("$2a$", "$2b$", "$2y$")) and _BCRYPT is not None:
            return bool(_BCRYPT.checkpw(password.encode("utf-8"), stored_hash.encode("ascii")))
    except Exception:
        return False
    return False


def dummy_password_verify() -> None:
    """Spend comparable CPU time when a username does not exist (timing-attack defense)."""
    verify_password("timing_pad_password_12345", _DUMMY_HASH)


_DUMMY_HASH = hash_password("NoteForge!TimingPad#2026_NotARealAccount")


def hash_token(raw_token: str) -> str:
    return hashlib.sha256((raw_token or "").encode("utf-8")).hexdigest()


def constant_time_equals(a: str | None, b: str | None) -> bool:
    if not a or not b:
        return False
    return hmac.compare_digest(a.encode("utf-8"), b.encode("utf-8"))


def generate_session_token() -> tuple[str, str]:
    """Return (raw_opaque_token, sha256_hash_for_db)."""
    raw = secrets.token_urlsafe(32)
    return raw, hash_token(raw)


def generate_csrf_token() -> str:
    return secrets.token_urlsafe(32)


def generate_recovery_codes(count: int = 10) -> list[tuple[str, str]]:
    """Return list of (display_code, normalized_sha256_hash)."""
    out: list[tuple[str, str]] = []
    seen: set[str] = set()
    while len(out) < count:
        left = "".join(secrets.choice(_RECOVERY_ALPHABET) for _ in range(4))
        right = "".join(secrets.choice(_RECOVERY_ALPHABET) for _ in range(4))
        code = f"{left}-{right}"
        if code in seen:
            continue
        seen.add(code)
        out.append((code, hash_recovery_code(code)))
    return out


def normalize_recovery_code(code: str) -> str:
    return re.sub(r"[^A-Za-z0-9]", "", (code or "")).upper()


def hash_recovery_code(code: str) -> str:
    return hash_token("nf_rec:" + normalize_recovery_code(code))


def normalize_username(username: str) -> str:
    return (username or "").strip().lower()


def validate_username(username: str) -> tuple[bool, str]:
    u = normalize_username(username)
    if len(u) < 3 or len(u) > 32:
        return False, "Username must be 3 to 32 characters."
    if not re.fullmatch(r"[a-z0-9][a-z0-9._-]*[a-z0-9]", u):
        return False, "Use letters, numbers, dots, underscores, or hyphens (start/end alphanumeric)."
    if u in {"admin_system", "system", "root_internal", "guest_internal"}:
        return False, "That username is reserved."
    return True, ""


def validate_email_optional(email: str | None) -> tuple[bool, str]:
    e = (email or "").strip().lower()
    if not e:
        return True, ""
    if len(e) > 120 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", e):
        return False, "Enter a valid email address or leave it blank."
    return True, ""


def evaluate_password_strength(
    password: str,
    username: str = "",
    email: str | None = None,
) -> dict[str, Any]:
    """Return {ok, score (0-4), label, errors[], suggestions[]}."""
    pw = password or ""
    low = pw.lower()
    errors: list[str] = []
    suggestions: list[str] = []

    if len(pw) < MIN_PASSWORD_LEN:
        errors.append(f"Use at least {MIN_PASSWORD_LEN} characters.")
    if low in COMMON_PASSWORDS or re.sub(r"[0-9!@#$%^&*._-]+$", "", low) in COMMON_PASSWORDS:
        errors.append("This password is too common or easy to guess.")
    if len(set(pw)) < 4 and len(pw) >= 4:
        errors.append("Avoid repeating only a few characters.")
    # Check sequential/keyboard repeats
    if re.search(r"(.)\1{4,}", pw):
        errors.append("Avoid repeating the same character 5+ times.")
    u_norm = normalize_username(username)
    if u_norm and len(u_norm) >= 3 and u_norm in low:
        errors.append("Password must not contain your username.")
    if email:
        local = email.strip().lower().split("@", 1)[0]
        if len(local) >= 3 and local in low:
            errors.append("Password must not contain your email name.")

    # Compute entropy-inspired score 0..4
    charset = 0
    if re.search(r"[a-z]", pw):
        charset += 26
    else:
        suggestions.append("Add lowercase letters")
    if re.search(r"[A-Z]", pw):
        charset += 26
    else:
        suggestions.append("Add uppercase letters")
    if re.search(r"[0-9]", pw):
        charset += 10
    else:
        suggestions.append("Add a number")
    if re.search(r"[^A-Za-z0-9]", pw):
        charset += 32
    else:
        suggestions.append("Add a symbol")

    entropy = len(pw) * math.log2(max(charset, 1)) if pw else 0.0
    if errors:
        score = min(1, 0 if len(pw) < 6 else 1)
    elif entropy >= 72 or len(pw) >= 16:
        score = 4
    elif entropy >= 56:
        score = 3
    elif entropy >= 42:
        score = 2
    else:
        score = 1

    labels = ["Very weak", "Weak", "Fair", "Strong", "Very strong"]
    return {
        "ok": len(errors) == 0,
        "score": score,
        "label": labels[score],
        "errors": errors,
        "suggestions": suggestions[:2] if score < 3 else [],
        "hash_algo": _HASH_ALGO,
    }


# ---------------------------------------------------------------------------
# Sliding-window rate limiting + temporary lockout (per account & per IP)
# ---------------------------------------------------------------------------
class LoginRateLimiter:
    """Thread-safe in-memory rate limiter + lockout tracker."""

    def __init__(
        self,
        *,
        window_s: float = 900.0,
        max_account_failures: int = 5,
        max_ip_failures: int = 12,
        lockout_s: float = 900.0,
        max_signup_per_ip_hour: int = 15,
    ) -> None:
        self.window_s = window_s
        self.max_account_failures = max_account_failures
        self.max_ip_failures = max_ip_failures
        self.lockout_s = lockout_s
        self.max_signup_per_ip_hour = max_signup_per_ip_hour
        self._lock = threading.Lock()
        self._acct_fails: dict[str, deque[float]] = {}
        self._ip_fails: dict[str, deque[float]] = {}
        self._acct_locked_until: dict[str, float] = {}
        self._ip_locked_until: dict[str, float] = {}
        self._ip_signups: dict[str, deque[float]] = {}

    @staticmethod
    def _prune(dq: deque[float], cutoff: float) -> None:
        while dq and dq[0] < cutoff:
            dq.popleft()

    def check_login_allowed(self, account_key: str, ip: str) -> tuple[bool, int]:
        """Return (allowed, retry_after_seconds)."""
        now = time.monotonic()
        ak = (account_key or "").strip().lower()
        ik = (ip or "unknown").strip()
        with self._lock:
            a_lock = self._acct_locked_until.get(ak, 0.0)
            i_lock = self._ip_locked_until.get(ik, 0.0)
            until = max(a_lock, i_lock)
            if until > now:
                return False, max(1, int(math.ceil(until - now)))
            # Clear expired locks
            if a_lock and a_lock <= now:
                self._acct_locked_until.pop(ak, None)
            if i_lock and i_lock <= now:
                self._ip_locked_until.pop(ik, None)
        return True, 0

    def record_login_failure(self, account_key: str, ip: str) -> None:
        now = time.monotonic()
        cutoff = now - self.window_s
        ak = (account_key or "").strip().lower()
        ik = (ip or "unknown").strip()
        with self._lock:
            if ak:
                dq = self._acct_fails.setdefault(ak, deque())
                self._prune(dq, cutoff)
                dq.append(now)
                if len(dq) >= self.max_account_failures:
                    self._acct_locked_until[ak] = now + self.lockout_s
            if ik:
                dq_ip = self._ip_fails.setdefault(ik, deque())
                self._prune(dq_ip, cutoff)
                dq_ip.append(now)
                if len(dq_ip) >= self.max_ip_failures:
                    self._ip_locked_until[ik] = now + self.lockout_s

    def record_login_success(self, account_key: str, ip: str) -> None:
        ak = (account_key or "").strip().lower()
        with self._lock:
            self._acct_fails.pop(ak, None)
            self._acct_locked_until.pop(ak, None)

    def check_signup_allowed(self, ip: str) -> tuple[bool, int]:
        now = time.monotonic()
        cutoff = now - 3600.0
        ik = (ip or "unknown").strip()
        with self._lock:
            dq = self._ip_signups.setdefault(ik, deque())
            self._prune(dq, cutoff)
            if len(dq) >= self.max_signup_per_ip_hour:
                wait = max(1, int(math.ceil(dq[0] + 3600.0 - now)))
                return False, wait
            dq.append(now)
            return True, 0

    def reset_all(self) -> None:
        with self._lock:
            self._acct_fails.clear()
            self._ip_fails.clear()
            self._acct_locked_until.clear()
            self._ip_locked_until.clear()
            self._ip_signups.clear()


# ---------------------------------------------------------------------------
# Per-user filesystem isolation (strict path traversal defense)
# ---------------------------------------------------------------------------
USERS_ROOT_DIR = DATA_DIR / "users"
BACKUPS_DIR = DATA_DIR / "backups"


def sanitize_user_id(user_id: str) -> str:
    uid = (user_id or "").strip()
    if not uid or not re.fullmatch(r"[A-Za-z0-9_-]{3,64}", uid):
        raise ValueError("Invalid user identifier.")
    return uid


def user_data_dir(user_id: str, subdir: str | None = None, *, create: bool = True) -> Path:
    """Return strictly isolated directory data/users/<user_id>[/<subdir>]."""
    uid = sanitize_user_id(user_id)
    base_root = USERS_ROOT_DIR.resolve()
    u_root = (base_root / uid).resolve()
    if base_root not in u_root.parents:
        raise ValueError("User path escapes storage root.")
    target = u_root
    if subdir:
        target = resolve_user_path(uid, subdir)
    if create:
        target.mkdir(parents=True, exist_ok=True)
    return target


def resolve_user_path(user_id: str, *parts: str) -> Path:
    """Resolve a path strictly inside data/users/<user_id>/, blocking traversal & null bytes."""
    uid = sanitize_user_id(user_id)
    base = (USERS_ROOT_DIR.resolve() / uid).resolve()
    if USERS_ROOT_DIR.resolve() not in base.parents:
        raise ValueError("Invalid user root.")
    cleaned_parts: list[str] = []
    for raw in parts:
        s = str(raw or "")
        if "\x00" in s:
            raise ValueError("Null byte in path rejected.")
        p = Path(s)
        if p.is_absolute() or (len(s) >= 2 and s[1] == ":"):
            raise ValueError("Absolute path rejected.")
        for seg in p.parts:
            if seg in ("", "."):
                continue
            if seg == "..":
                raise ValueError("Path traversal rejected.")
            cleaned_parts.append(seg)
    resolved = base.joinpath(*cleaned_parts).resolve()
    if resolved != base and base not in resolved.parents:
        raise ValueError("Resolved path escapes user sandbox.")
    return resolved


def is_path_within_user(user_id: str, candidate: Path) -> bool:
    try:
        uid = sanitize_user_id(user_id)
        base = (USERS_ROOT_DIR.resolve() / uid).resolve()
        res = candidate.resolve()
        return res == base or base in res.parents
    except Exception:
        return False


def user_disk_usage_bytes(user_id: str) -> int:
    try:
        u_dir = user_data_dir(user_id, create=False)
        if not u_dir.exists():
            return 0
        total = 0
        for p in u_dir.rglob("*"):
            if p.is_file() and not p.is_symlink():
                try:
                    total += p.stat().st_size
                except OSError:
                    pass
        return total
    except Exception:
        return 0


def wipe_user_files(user_id: str) -> int:
    """Delete data/users/<user_id>/ completely. Returns bytes freed."""
    u_dir = user_data_dir(user_id, create=False)
    if not u_dir.exists():
        return 0
    freed = user_disk_usage_bytes(user_id)
    shutil.rmtree(u_dir, ignore_errors=False)
    return freed
