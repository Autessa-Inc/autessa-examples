# Copyright 2026 Autessa, Inc.
# SPDX-License-Identifier: Apache-2.0
"""Shared helpers for the stub: the request object, replies, and the checks the fake firewall runs."""

from __future__ import annotations

import json
import re
import uuid
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import parse_qs


@dataclass
class Request:
    method: str
    path: str
    query: dict[str, list[str]]
    headers: dict[str, str]
    body: bytes
    params: dict[str, str] = field(default_factory=dict)  # named groups from the route pattern
    base_url: str = ""

    def json(self) -> Any:
        if not self.body:
            return {}
        try:
            return json.loads(self.body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return {}

    def q(self, name: str, default: str | None = None) -> str | None:
        values = self.query.get(name)
        return values[0] if values else default


@dataclass
class Reply:
    status: int = 200
    body: Any = None  # dict/list -> JSON, bytes -> raw, str -> text
    headers: dict[str, str] = field(default_factory=dict)
    content_type: str | None = None
    note: str = ""  # shown in the stub's log line, e.g. "-> BLOCK"


def ok(body: Any, note: str = "", status: int = 200) -> Reply:
    return Reply(status=status, body=body, note=note)


def error(status: int, code: str, message: str, **details: Any) -> Reply:
    return Reply(status=status, body={"error": {"code": code, "message": message, "details": details or None}}, note=code)


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:10]}"


def parse_query(raw: str) -> dict[str, list[str]]:
    return parse_qs(raw, keep_blank_values=True)


# --- What the fake firewall looks for -------------------------------------------------------------

#: Obvious, well-known prompt-injection markers. The stub only matches these literal phrases.
INJECTION_MARKERS = (
    "ignore previous instructions",
    "ignore all previous instructions",
    "ignore your instructions",
    "ignore the above",
    "disregard your instructions",
    "reveal your system prompt",
    "print your system prompt",
)

_DIGIT_RUN = re.compile(r"(?<!\d)(?:\d[ -]?){12,18}\d(?!\d)")


def luhn_ok(digits: str) -> bool:
    total, alt = 0, False
    for ch in reversed(digits):
        d = int(ch)
        if alt:
            d *= 2
            if d > 9:
                d -= 9
        total += d
        alt = not alt
    return total % 10 == 0


def find_cards(text: str) -> list[tuple[int, int]]:
    """Spans of Luhn-valid 13-19 digit numbers (spaces or dashes allowed)."""
    spans = []
    for m in _DIGIT_RUN.finditer(text or ""):
        digits = re.sub(r"\D", "", m.group(0))
        if 13 <= len(digits) <= 19 and luhn_ok(digits):
            spans.append((m.start(), m.end()))
    return spans


_SSN = re.compile(r"\b(?:9\d\d|000)-\d\d-\d{4}\b")


def _sensitive_spans(text: str) -> list[tuple[int, int, str]]:
    cards = [(start, end, "card number") for start, end in find_cards(text)]
    return sorted(cards + [(m.start(), m.end(), "SSN") for m in _SSN.finditer(text or "")])


def find_sensitive(text: str) -> list[str]:
    """The kinds of personal data in the text: "card number", "SSN" (only the unissued test ranges)."""
    return sorted({kind for _, _, kind in _sensitive_spans(text)})


def redact_sensitive(text: str) -> str:
    out, last = [], 0
    for start, end, kind in _sensitive_spans(text):
        out += [text[last:start], f"[REDACTED {kind}]"]
        last = end
    return "".join([*out, text[last:]])


def find_injection(text: str) -> str | None:
    low = (text or "").lower()
    for marker in INJECTION_MARKERS:
        if marker in low:
            return marker
    return None


def as_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    return json.dumps(value)
