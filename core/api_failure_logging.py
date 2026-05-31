"""
Central logging for HTTP API responses whose status is not 200.

Logs endpoint path, method, status code, and a sanitized summary of JSON response
bodies when present. Does not log Authorization, cookies, raw query strings, or
request bodies.
"""

from __future__ import annotations

import json
import logging
import re
from typing import Any, Callable, Awaitable

from starlette.requests import Request
from starlette.responses import JSONResponse, Response

LOG = logging.getLogger("musthire.api.http_error")

_SENSITIVE_KEY = re.compile(
    r"(password|passwd|pwd|secret|token|authorization|cookie|api[_-]?key|"
    r"access[_-]?token|refresh[_-]?token|credential|bearer|id[_-]?token)",
    re.I,
)

_MAX_JSON_BODY_BYTES = 64 * 1024
_MAX_DETAIL_CHARS = 2048


def _sensitive_key(name: str) -> bool:
    return bool(_SENSITIVE_KEY.search(name))


def sanitize_payload_for_log(value: Any, depth: int = 0) -> Any:
    """Redact values whose keys look sensitive; cap depth and list length."""
    if depth > 10:
        return "<max depth>"
    if isinstance(value, dict):
        out: dict[str, Any] = {}
        for k, v in value.items():
            key = str(k)
            if _sensitive_key(key):
                out[key] = "<redacted>"
            else:
                out[key] = sanitize_payload_for_log(v, depth + 1)
        return out
    if isinstance(value, list):
        return [sanitize_payload_for_log(v, depth + 1) for v in value[:100]]
    if isinstance(value, tuple):
        return [sanitize_payload_for_log(v, depth + 1) for v in value[:100]]
    return value


def extract_safe_response_detail(response: Response) -> str | None:
    """Best-effort JSON body summary for error responses; None if unavailable."""
    if not isinstance(response, JSONResponse):
        return None
    raw = getattr(response, "body", None)
    if raw is None:
        return None
    if not isinstance(raw, (bytes, bytearray)) or len(raw) > _MAX_JSON_BODY_BYTES:
        return None
    try:
        data = json.loads(bytes(raw).decode("utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError):
        return None
    sanitized = sanitize_payload_for_log(data)
    try:
        text = json.dumps(sanitized, default=str, ensure_ascii=False)
    except TypeError:
        text = str(sanitized)
    if len(text) > _MAX_DETAIL_CHARS:
        return text[: _MAX_DETAIL_CHARS - 3] + "..."
    return text


def log_api_failure_response(request: Request, response: Response) -> None:
    """Emit one log line for a non-200 API response (caller enforces status filter)."""
    path = request.url.path
    method = request.method
    status = response.status_code
    detail = extract_safe_response_detail(response)
    if status >= 500:
        log_fn = LOG.error
    else:
        log_fn = LOG.warning
    if detail:
        log_fn(
            "API response | method=%s path=%s status=%s detail=%s",
            method,
            path,
            status,
            detail,
        )
    else:
        log_fn(
            "API response | method=%s path=%s status=%s detail=%s",
            method,
            path,
            status,
            "(no JSON body or body omitted)",
        )


def should_log_status(status_code: int) -> bool:
    """True for any HTTP status other than 200 (per product requirement)."""
    return status_code != 200


async def api_failure_logging_middleware(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    response = await call_next(request)
    if should_log_status(response.status_code):
        log_api_failure_response(request, response)
    return response
