"""Tests for centralized API failure response logging."""

import json

from starlette.responses import JSONResponse

from core.api_failure_logging import (
    extract_safe_response_detail,
    sanitize_payload_for_log,
    should_log_status,
)


def test_should_log_status_any_non_200():
    assert should_log_status(400) is True
    assert should_log_status(404) is True
    assert should_log_status(500) is True
    assert should_log_status(201) is True
    assert should_log_status(204) is True
    assert should_log_status(302) is True
    assert should_log_status(200) is False


def test_sanitize_redacts_sensitive_keys():
    payload = {
        "message": "Invalid login",
        "password": "supersecret",
        "nested": {"refresh_token": "abc", "ok": 1},
    }
    out = sanitize_payload_for_log(payload)
    assert out["message"] == "Invalid login"
    assert out["password"] == "<redacted>"
    assert out["nested"]["refresh_token"] == "<redacted>"
    assert out["nested"]["ok"] == 1


def test_extract_safe_response_detail_from_json_response():
    body = {"message": "Not found", "status_code": 404, "data": None}
    resp = JSONResponse(content=body, status_code=404)
    detail = extract_safe_response_detail(resp)
    assert detail is not None
    parsed = json.loads(detail)
    assert parsed["message"] == "Not found"
    assert parsed["status_code"] == 404


def test_extract_safe_response_detail_redacts_in_body():
    body = {"message": "Bad request", "errors": {"password": "too short"}}
    resp = JSONResponse(content=body, status_code=400)
    detail = extract_safe_response_detail(resp)
    assert detail is not None
    parsed = json.loads(detail)
    assert parsed["errors"]["password"] == "<redacted>"
