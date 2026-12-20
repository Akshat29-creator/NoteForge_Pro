"""SSRF protection & domain allowlist for the disabled-by-default URL fetcher."""

from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urlparse


class UnsafeUrlError(ValueError):
    """Raised when a URL violates scheme, allowlist, or SSRF IP restrictions."""


def _is_blocked_ip(addr: str) -> bool:
    ip = ipaddress.ip_address(addr)
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def validate_fetch_url(
    url: str,
    *,
    enabled: bool = False,
    allowed_hosts: set[str] | None = None,
    resolve_dns: bool = True,
) -> str:
    """Validate URL before any outbound fetch. Blocks non-HTTP(S), private/loopback/metadata IPs, and non-allowlisted hosts."""
    if not enabled:
        raise UnsafeUrlError("URL fetcher is disabled by default for offline operation.")
    parsed = urlparse((url or "").strip())
    if parsed.scheme not in {"http", "https"}:
        raise UnsafeUrlError(f"Unsupported URL scheme: {parsed.scheme!r}. Only http/https allowed.")
    host = (parsed.hostname or "").lower().strip(".")
    if not host:
        raise UnsafeUrlError("URL is missing a hostname.")
    if host in {"localhost", "metadata.google.internal"} or host.endswith(".local"):
        raise UnsafeUrlError(f"Blocked internal hostname: {host}")

    # Direct IP literal check
    ip_obj = None
    try:
        ip_obj = ipaddress.ip_address(host)
    except ValueError:
        ip_obj = None
    if ip_obj is not None and _is_blocked_ip(host):
        raise UnsafeUrlError(f"Blocked non-public IP address: {host}")

    if allowed_hosts is not None:
        norm_allow = {h.lower().strip(".") for h in allowed_hosts}
        if host not in norm_allow and not any(host.endswith(f".{a}") for a in norm_allow):
            raise UnsafeUrlError(f"Host {host!r} is not on the URL allowlist.")

    if resolve_dns:
        try:
            infos = socket.getaddrinfo(host, parsed.port or (443 if parsed.scheme == "https" else 80), proto=socket.IPPROTO_TCP)
            for info in infos:
                ip_str = str(info[4][0])
                if _is_blocked_ip(ip_str):
                    raise UnsafeUrlError(f"Host {host!r} resolved to blocked IP {ip_str}.")
        except socket.gaierror as exc:
            raise UnsafeUrlError(f"Could not resolve host {host!r}: {exc}") from exc

    return url
