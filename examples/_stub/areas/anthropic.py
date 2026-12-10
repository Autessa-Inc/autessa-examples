# Copyright 2026 Autessa, Inc.
# SPDX-License-Identifier: Apache-2.0
"""A scripted stand-in for the Anthropic Messages API (POST /v1/messages), so mock runs need no key.

It is not a model. It follows two fixed rules:

1. If the last user message carries a tool result, it answers with a short summary of that result.
2. Otherwise, if a tool's name matches words in the user's message (for example "refund" ->
   ``issue_refund``), it calls that tool with arguments pulled from the message. If no tool matches,
   it answers ``(mock model) Here is my answer to: <your message>``.

Streaming (``"stream": true``) is supported with the same event sequence the real API sends.
"""

from __future__ import annotations

import json
import re
import uuid

from common import Reply, Request, ok


def _text_of(content) -> str:
    if isinstance(content, str):
        return content
    parts = []
    for block in content or []:
        if isinstance(block, dict) and block.get("type") == "text":
            parts.append(block.get("text", ""))
    return "\n".join(parts)


def _tool_results(content) -> list[dict]:
    if isinstance(content, str):
        return []
    return [b for b in content or [] if isinstance(b, dict) and b.get("type") == "tool_result"]


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z]+", (text or "").lower()) if len(w) > 2}


def _name_words(name: str) -> list[str]:
    spaced = re.sub(r"([a-z])([A-Z])", r"\1 \2", name).replace("_", " ").replace("-", " ").lower()
    return [w for w in spaced.split() if len(w) > 2 and w not in ("get", "the", "tool")]


def _match(word: str, words: set[str]) -> bool:
    stem = word[:5] if len(word) > 5 else word
    return any(w.startswith(stem) or word.startswith(w[:5]) and len(w) >= 4 for w in words)


def _choose_tool(text: str, tools: list[dict]) -> dict | None:
    words = _words(text)
    best, best_score = None, 0
    for tool in tools:
        name_hits = sum(1 for w in _name_words(tool.get("name", "")) if _match(w, words))
        if not name_hits:
            continue
        desc_hits = sum(1 for w in _words(tool.get("description", "")) if w in words)
        score = name_hits * 10 + desc_hits
        if score > best_score:
            best, best_score = tool, score
    return best


_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
_PHONE = re.compile(r"\+\d{10,15}")
_MONEY = re.compile(r"\$\s?(\d+(?:\.\d{1,2})?)")
_ID = re.compile(r"\b[A-Z]{1,4}-?\d{3,}\b")
_NUM = re.compile(r"\b\d+(?:\.\d+)?\b")
_UUID = re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b")
_STORE = re.compile(r"\b(?:at|from)\s+([A-Z][\w&'-]*(?:\s+[A-Z][\w&'-]*)*)")


def _system_text(body: dict) -> str:
    return _text_of(body.get("system"))


def _arg(name: str, schema: dict, text: str, system: str = "", history: str = ""):
    low = name.lower()
    typ = schema.get("type")
    if low.replace("_", "") == "requestid":  # an id an earlier tool result gave (the most recent one)
        found = _UUID.findall(history)
        return found[-1] if found else ""
    if low.endswith("cents"):  # "$42.50" -> 4250
        m = _MONEY.search(text)
        return int(round(float(m.group(1)) * 100)) if m else 100
    if low in ("merchant", "store"):
        m = _STORE.search(text)
        return m.group(1) if m else "Example Store"
    if low in ("drive", "table"):  # the app says which one in its system prompt
        m = re.search(rf"{low} id:? *`?([A-Za-z0-9_-]+)", system, re.IGNORECASE)
        return m.group(1) if m else ""
    if schema.get("enum"):
        return schema["enum"][0]
    if typ == "boolean":
        return True
    if "amount" in low or low in ("total", "price"):
        m = _MONEY.search(text) or _NUM.search(text)
        return float(m.group(1) if m.re is _MONEY else m.group(0)) if m else 1.0
    if typ in ("integer", "number"):
        m = _NUM.search(text)
        value = float(m.group(0)) if m else 1
        return int(value) if typ == "integer" else value
    if low in ("to", "recipient", "email", "phone"):
        m = _EMAIL.search(text) or _PHONE.search(text)
        return m.group(0) if m else "customer@example.com"
    if low == "subject":
        return "About your request"
    if low.endswith("id") or "order" in low or "account" in low or "member" in low:
        m = _ID.search(text) or _NUM.search(text)
        return m.group(0) if m else "1042"
    if typ == "array":
        return []
    if typ == "object":
        return {}
    return text


def _args(tool: dict, text: str, system: str = "", history: str = "") -> dict:
    schema = tool.get("input_schema") or {}
    props = schema.get("properties") or {}
    required = schema.get("required") or list(props)
    return {name: _arg(name, props.get(name) or {}, text, system, history) for name in required if name in props}


def _history(messages: list[dict]) -> str:
    """Every message's text and tool results, oldest first (where earlier ids come from)."""
    parts = []
    for m in messages:
        content = m.get("content")
        parts.append(_text_of(content))
        for r in _tool_results(content):
            c = r.get("content")
            parts.append(c if isinstance(c, str) else _text_of(c))
    return "\n".join(parts)


def _summary(results: list[dict]) -> str:
    parts = []
    for r in results:
        content = r.get("content")
        text = _text_of(content) if not isinstance(content, str) else content
        if r.get("is_error"):
            parts.append(f"The tool reported a problem: {text[:200]}")
        else:
            parts.append(text[:300])
    return "(mock model) Done. The tool returned: " + " | ".join(parts)


def _decide(body: dict) -> list[dict]:
    messages = body.get("messages") or []
    last = messages[-1] if messages else {"role": "user", "content": ""}
    results = _tool_results(last.get("content"))
    if last.get("role") == "user" and results:
        return [{"type": "text", "text": _summary(results)}]
    text = _text_of(last.get("content"))
    tool = _choose_tool(text, body.get("tools") or [])
    if tool:
        args = _args(tool, text, _system_text(body), _history(messages))
        return [{"type": "tool_use", "id": f"toolu_{uuid.uuid4().hex[:20]}", "name": tool["name"], "input": args}]
    return [{"type": "text", "text": f"(mock model) Here is my answer to: {text}"}]


def _message(body: dict, content: list[dict]) -> dict:
    stop = "tool_use" if any(b["type"] == "tool_use" for b in content) else "end_turn"
    return {
        "id": f"msg_{uuid.uuid4().hex[:24]}", "type": "message", "role": "assistant",
        "model": body.get("model") or "claude-mock", "content": content, "stop_reason": stop,
        "stop_sequence": None, "usage": {"input_tokens": 25, "output_tokens": 15},
    }


def _sse(event: str, data: dict) -> bytes:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n".encode()


def _stream(msg: dict):
    head = {**msg, "content": [], "stop_reason": None, "usage": {"input_tokens": 25, "output_tokens": 1}}
    yield _sse("message_start", {"type": "message_start", "message": head})
    for i, block in enumerate(msg["content"]):
        if block["type"] == "text":
            yield _sse("content_block_start", {"type": "content_block_start", "index": i, "content_block": {"type": "text", "text": ""}})
            words = block["text"].split(" ")
            for j, w in enumerate(words):
                yield _sse("content_block_delta", {"type": "content_block_delta", "index": i,
                                                   "delta": {"type": "text_delta", "text": w if j == 0 else " " + w}})
        else:
            start = {"type": "tool_use", "id": block["id"], "name": block["name"], "input": {}}
            yield _sse("content_block_start", {"type": "content_block_start", "index": i, "content_block": start})
            yield _sse("content_block_delta", {"type": "content_block_delta", "index": i,
                                               "delta": {"type": "input_json_delta", "partial_json": json.dumps(block["input"])}})
        yield _sse("content_block_stop", {"type": "content_block_stop", "index": i})
    yield _sse("message_delta", {"type": "message_delta", "delta": {"stop_reason": msg["stop_reason"], "stop_sequence": None},
                                 "usage": {"output_tokens": 15}})
    yield _sse("message_stop", {"type": "message_stop"})


def messages(req: Request) -> Reply:
    body = req.json()
    content = _decide(body)
    msg = _message(body, content)
    kinds = ", ".join(f"tool_use {b['name']}" if b["type"] == "tool_use" else "text" for b in content)
    sampling = [k for k in ("temperature", "top_p", "top_k") if body.get(k) is not None]
    if sampling:  # some Claude models reject sampling parameters; flag it so examples drop them
        kinds += f"  WARNING: sends {', '.join(sampling)} (some Claude models reject it)"
    if body.get("stream"):
        return Reply(200, _stream(msg), content_type="text/event-stream", note=f"stream -> {kinds}")
    return ok(msg, kinds)


def count_tokens(req: Request) -> Reply:
    return ok({"input_tokens": 25})


def models(req: Request) -> Reply:
    return ok({"data": [{"type": "model", "id": "claude-sonnet-4-5", "display_name": "Mock model"}], "has_more": False})


ROUTES = [
    ("POST", r"/v1/messages", messages),
    ("POST", r"/v1/messages/count_tokens", count_tokens),
    ("GET", r"/v1/models", models),
    # The Vercel AI SDK (@ai-sdk/anthropic) treats ANTHROPIC_BASE_URL as the versioned root
    # (it appends /messages, not /v1/messages), so the stub answers there too.
    ("POST", r"/messages", messages),
]
