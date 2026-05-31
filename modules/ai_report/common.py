"""Shared helpers for interview report rendering (HTML / PDF)."""
from __future__ import annotations

import html
from typing import Any, Optional


def fmt_num(value: Any, digits: int = 1) -> str:
    if value is None:
        return "—"
    try:
        return f"{float(value):.{digits}f}"
    except (TypeError, ValueError):
        return str(value)


def escape_text(text: Optional[str], max_len: int = 8000) -> str:
    if not text:
        return "—"
    return html.escape(str(text)[:max_len])


def escape_multiline(text: Optional[str], max_len: int = 8000) -> str:
    if not text:
        return "—"
    return escape_text(text, max_len).replace("\n", "<br>\n")
