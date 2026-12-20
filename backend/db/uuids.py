"""RFC 9562 UUIDv7 generator (time-ordered, globally unique primary keys)."""

from __future__ import annotations

import secrets
import time
import uuid


def uuid7() -> uuid.UUID:
    """Generate a lexicographically sortable UUIDv7 (48-bit Unix ms timestamp + 74 random bits)."""
    ts_ms = int(time.time() * 1000) & ((1 << 48) - 1)
    rand_a = secrets.randbits(12)
    rand_b = secrets.randbits(62)
    value = (ts_ms << 80) | (0x7 << 76) | (rand_a << 64) | (0x2 << 62) | rand_b
    return uuid.UUID(int=value)


def uuid7_str() -> str:
    return str(uuid7())
