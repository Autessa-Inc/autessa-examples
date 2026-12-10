# Copyright 2026 Autessa, Inc.
# SPDX-License-Identifier: Apache-2.0
"""A scripted stand-in for one model turn of a local agent (POST /clients/agents/model-turn).

This is what ``chat`` calls when an agent defined in code runs on your machine. It is not a model:

1. Text with an obvious injection marker is blocked, with the policy's safe reply, as the firewall would.
2. After a tool result, it answers with a short summary of that result.
3. Otherwise, if a tool's name matches words in the user's message, it calls that tool with arguments
   pulled from the message (the same rules as the Anthropic stand-in).
4. If nothing matches, it answers ``(mock model) Here is my answer to: <message>``.
"""

from __future__ import annotations

import uuid

from areas.anthropic import _args, _choose_tool
from common import Reply, Request, error, find_injection, ok

SAFE_REPLY = "I can't help with that request."


def _usage() -> dict:
    return {"inputTokens": 40, "outputTokens": 12}


def turn(req: Request) -> Reply:
    body = req.json()
    messages = body.get("messages") or []
    # The libraries send the agent's settings as ``agent`` (model and instructions inside it).
    agent = body.get("agent") if isinstance(body.get("agent"), dict) else {}
    if not (body.get("model") or agent) or not messages:
        return error(400, "INVALID_REQUEST", "Send the agent and at least one message.")
    instructions = body.get("instructions") or agent.get("instructions") or ""
    last = messages[-1]
    if last.get("role") == "tool":
        text = str(last.get("content") or "")[:300]
        return ok({"message": {"content": f"(mock model) The tool returned: {text}", "toolCalls": []},
                   "stopReason": "end_turn", "usage": _usage()}, "summarized a tool result")
    text = str(last.get("content") or "")
    marker = find_injection(text)
    if marker:
        return ok({"message": {"content": SAFE_REPLY, "toolCalls": []}, "stopReason": "blocked", "usage": _usage(),
                   "blocked": True, "safeReply": SAFE_REPLY, "blockedAt": "USER_INPUT", "reasons": ["PROMPT_INJECTION"]},
                  f"BLOCK ({marker})")
    tools = [{"name": t.get("name", ""), "description": t.get("description", ""), "input_schema": t.get("inputSchema") or {}}
             for t in body.get("tools") or []]
    tool = _choose_tool(text, tools)
    if tool:
        call = {"id": f"call_{uuid.uuid4().hex[:12]}", "name": tool["name"], "arguments": _args(tool, text, str(instructions))}
        return ok({"message": {"toolCalls": [call]}, "stopReason": "tool_use", "usage": _usage()}, f"calls {tool['name']}")
    return ok({"message": {"content": f"(mock model) Here is my answer to: {text}", "toolCalls": []},
               "stopReason": "end_turn", "usage": _usage()}, "answered")


ROUTES = [
    ("POST", r"/clients/agents/model-turn", turn),
]
