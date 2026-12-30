"""Security helpers for NexaCore: headers, CSRF validation, token auth, and input validation."""

from __future__ import annotations

import hmac
import secrets
from typing import Any

from flask import Flask, Response, current_app, request, session


def get_or_create_csrf_token() -> str:
    """Return a session-scoped CSRF token for safe browser state-changing requests."""
    token = session.get("_csrf_token")
    if not token or not isinstance(token, str):
        token = secrets.token_urlsafe(32)
        session["_csrf_token"] = token
    return token


def verify_demo_control_token() -> tuple[bool, int, str]:
    """Verify DEMO_CONTROL_TOKEN from header using constant-time comparison.

    Accepts:
      - X-Demo-Token: <token>
      - Authorization: Bearer <token>

    Fails closed (503) if DEMO_CONTROL_TOKEN is not configured in the environment.
    Never logs or echoes the expected or provided token.
    """
    expected = (current_app.config.get("DEMO_CONTROL_TOKEN") or "").strip()
    if not expected:
        return (
            False,
            503,
            "Controlled failure endpoints are disabled because DEMO_CONTROL_TOKEN is not configured.",
        )

    provided = (request.headers.get("X-Demo-Token") or "").strip()
    if not provided:
        auth_header = (request.headers.get("Authorization") or "").strip()
        if auth_header.lower().startswith("bearer "):
            provided = auth_header[7:].strip()

    if not provided:
        return (
            False,
            401,
            "Missing control token. Supply X-Demo-Token or Authorization Bearer header.",
        )

    if not hmac.compare_digest(provided.encode("utf-8"), expected.encode("utf-8")):
        return (
            False,
            403,
            "Invalid control token. Access to diagnostic endpoint denied.",
        )

    return True, 200, "Authorized"


def verify_csrf_if_cookie_session() -> bool:
    """Validate CSRF token when a browser sends a session cookie without a valid API token.

    For /api/test/* endpoints, callers already authenticate via X-Demo-Token header
    (not cookies), which is immune to CSRF attacks; if a browser UI sends X-CSRF-Token,
    it is also verified strictly.
    """
    if request.method in {"GET", "HEAD", "OPTIONS"}:
        return True
    header_token = request.headers.get("X-CSRF-Token", "")
    session_token = session.get("_csrf_token")
    if session_token and header_token:
        return hmac.compare_digest(header_token.encode("utf-8"), str(session_token).encode("utf-8"))
    if session_token and request.path.startswith("/api/test/"):
        # Allow automated API clients or browser console that authenticate via X-Demo-Token
        has_token_header = bool(
            request.headers.get("X-Demo-Token")
            or (request.headers.get("Authorization") or "").lower().startswith("bearer ")
        )
        return has_token_header
    return not bool(session_token)


def validate_safe_text(value: Any, *, field_name: str, max_length: int = 180, default: str = "") -> tuple[str | None, str | None]:
    """Validate and sanitize a short user-supplied message field."""
    if value is None:
        return default, None
    if not isinstance(value, str):
        return None, f"'{field_name}' must be a string."
    cleaned = value.replace("\r", " ").replace("\n", " ").strip()
    if len(cleaned) > max_length:
        return None, f"'{field_name}' must not exceed {max_length} characters."
    return cleaned or default, None


def validate_cpu_load_params(payload: dict[str, Any], max_duration: int) -> tuple[tuple[float, float] | None, str | None]:
    """Validate bounded CPU load test parameters."""
    raw_duration = payload.get("duration_seconds", 3)
    raw_intensity = payload.get("intensity", 0.55)

    try:
        duration = float(raw_duration)
    except (TypeError, ValueError):
        return None, "'duration_seconds' must be a number."

    if isinstance(raw_duration, bool) or duration < 0.5 or duration > max_duration:
        return None, f"'duration_seconds' must be between 0.5 and {max_duration}."

    try:
        intensity = float(raw_intensity)
    except (TypeError, ValueError):
        return None, "'intensity' must be a number."

    if isinstance(raw_intensity, bool) or intensity < 0.1 or intensity > 0.9:
        return None, "'intensity' must be between 0.1 and 0.9."

    return (duration, intensity), None


def apply_security_headers(response: Response, app: Flask) -> Response:
    """Attach production-minded HTTP security headers to every response."""
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "geolocation=(), microphone=(), camera=()")
    response.headers.setdefault(
        "Content-Security-Policy",
        "default-src 'self'; "
        "script-src 'self' https://cdn.jsdelivr.net https://unpkg.com; "
        "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net https://fonts.googleapis.com; "
        "font-src 'self' https://fonts.gstatic.com https://cdn.jsdelivr.net data:; "
        "img-src 'self' data:; "
        "connect-src 'self'; "
        "frame-ancestors 'none'; "
        "base-uri 'self'; "
        "form-action 'self';",
    )
    if app.config.get("ENVIRONMENT") == "production" and app.config.get("SESSION_COOKIE_SECURE"):
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")

    # Prevent caching of API responses and error states
    if request.path.startswith(("/api/", "/health", "/ready")):
        response.headers.setdefault("Cache-Control", "no-store, no-cache, must-revalidate, max-age=0")
        response.headers.setdefault("Pragma", "no-cache")

    return response
