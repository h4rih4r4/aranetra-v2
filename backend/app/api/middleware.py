"""Epic 12 middlewares — ADR-014.

SecurityHeadersMiddleware
    Injects secure HTTP response headers on every response per ADR-014:
    - Content-Security-Policy
    - Strict-Transport-Security
    - X-Content-Type-Options
    - X-Frame-Options
    - Referrer-Policy

GlobalExceptionBoundaryMiddleware
    Catches every unhandled exception, assigns a unique Error-ID, logs the
    full traceback server-side, and returns a sanitised RFC 7807 Problem
    Details JSON payload (no stack traces leaked to the client).
"""

from __future__ import annotations

import logging
import traceback
import uuid

from fastapi import Request, Response
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp

logger = logging.getLogger("aranetra.middleware")

# ---------------------------------------------------------------------------
# Security Headers Middleware
# ---------------------------------------------------------------------------

_SECURITY_HEADERS: dict[str, str] = {
    "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none';",
    "Strict-Transport-Security": "max-age=63072000; includeSubDomains; preload",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "X-Request-ID": "",  # filled per-request
}


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Add security-related HTTP response headers to every response.

    Headers follow ADR-014 §2 (Secure Headers Middleware).
    """

    async def dispatch(self, request: Request, call_next) -> Response:  # type: ignore[override]
        response: Response = await call_next(request)
        for header, value in _SECURITY_HEADERS.items():
            if header == "X-Request-ID":
                continue  # handled separately
            response.headers.setdefault(header, value)
        return response


# ---------------------------------------------------------------------------
# Global Exception Boundary Middleware
# ---------------------------------------------------------------------------


class GlobalExceptionBoundaryMiddleware(BaseHTTPMiddleware):
    """Catch all unhandled exceptions and return RFC 7807 Problem Details.

    Per ADR-014 §3:
    - Generate a unique Error-ID (UUID4).
    - Log the full traceback at ERROR level with the Error-ID.
    - Return a sanitised JSON body without any internal stack trace text.
    """

    async def dispatch(self, request: Request, call_next) -> Response:  # type: ignore[override]
        try:
            return await call_next(request)
        except Exception:
            error_id = str(uuid.uuid4())
            logger.error(
                "Unhandled exception [Error-ID: %s] on %s %s\n%s",
                error_id,
                request.method,
                request.url.path,
                traceback.format_exc(),
            )
            return JSONResponse(
                status_code=500,
                content={
                    "type": "https://aranetra.local/errors/internal-server-error",
                    "title": "Internal Server Error",
                    "status": 500,
                    "detail": "An unexpected error occurred. Contact your administrator with the Error-ID.",
                    "error_id": error_id,
                },
                headers={"Content-Type": "application/problem+json"},
            )
