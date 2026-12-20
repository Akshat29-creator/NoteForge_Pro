"""HTTP security headers middleware, origin checks, and IP helpers (zero SQLite)."""

from __future__ import annotations

import uuid
from urllib.parse import urlparse

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware

from backend.observability.metrics import current_request_id, metrics_registry

STATE_CHANGING_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})

# Strict default CSP — no inline scripts in the SPA!
APP_CSP = (
    "default-src 'self'; "
    "script-src 'self'; "
    "style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data: blob:; "
    "font-src 'self' data:; "
    "connect-src 'self'; "
    "frame-src 'self'; "
    "object-src 'none'; "
    "base-uri 'self'; "
    "frame-ancestors 'none'"
)

# Isolated preview-html endpoint is rendered inside same-origin <iframe> with local Mermaid/KaTeX script tags
PREVIEW_CSP = (
    "default-src 'self' data: blob:; "
    "script-src 'self' 'unsafe-inline'; "
    "style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data: blob:; "
    "font-src 'self' data:; "
    "object-src 'none'; "
    "base-uri 'self'; "
    "frame-ancestors 'self'"
)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        req_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:16]
        token = current_request_id.set(req_id)
        try:
            response: Response = await call_next(request)
        finally:
            current_request_id.reset(token)
        metrics_registry.record_http(request.method, response.status_code)
        path = request.url.path
        response.headers.setdefault("X-Request-ID", req_id)
        if path.startswith("/api/admin") or path.startswith("/admin/api"):
            response.headers["Cache-Control"] = "no-store"
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        if path.startswith("/api/export/pdf/preview-html"):
            response.headers["Content-Security-Policy"] = PREVIEW_CSP
            response.headers["X-Frame-Options"] = "SAMEORIGIN"
        else:
            response.headers.setdefault("Content-Security-Policy", APP_CSP)
            response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        if request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https":
            response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
        return response


def client_ip(request: Request) -> str:
    return (request.client.host if request.client else "") or "127.0.0.1"


def is_https_request(request: Request) -> bool:
    return request.url.scheme == "https" or request.headers.get("x-forwarded-proto", "").lower() == "https"


def is_same_origin(request: Request) -> bool:
    """Validate Origin/Referer on unauthenticated auth mutations (login/signup/recover)."""
    origin = request.headers.get("origin")
    referer = request.headers.get("referer")
    check = origin or referer
    if not check:
        return True
    parsed = urlparse(check)
    req_host = (request.headers.get("host") or "").lower()
    if not parsed.netloc:
        return False
    cand_host = parsed.netloc.lower()
    if cand_host == req_host:
        return True
    req_name, _, req_port = req_host.partition(":")
    cand_name, _, cand_port = cand_host.partition(":")
    if (
        req_name in {"127.0.0.1", "localhost"}
        and cand_name in {"127.0.0.1", "localhost"}
        and req_port in {"", "8000", "8080", "5173"}
        and cand_port in {"", "8000", "8080", "5173"}
    ):
        return True
    return False
