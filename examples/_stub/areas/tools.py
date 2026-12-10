# Copyright 2026 Autessa, Inc.
# SPDX-License-Identifier: Apache-2.0
"""Fake agent tools: /clients/agent-tools (built-ins plus two pretend tenant tools).

Messaging and approvals ride on these too (send_sms, send_email, request_approval, get_approval).
Approvals are decided by STUB_APPROVAL (APPROVED by default; DENIED or PENDING to try the others).
"""

from __future__ import annotations

import os
import threading
from datetime import datetime, timezone

from common import Reply, Request, error, new_id, ok
from areas.rag import drive_hits, DOCS, ROWS

_S = "string"

BUILTIN = [
    {"name": "autessadb_search", "title": "Search a table", "description": "Search an Autessa table by meaning.",
     "inputSchema": {"type": "object", "properties": {"table": {"type": _S, "description": "The table id."}, "query": {"type": _S}, "topK": {"type": "integer"}}, "required": ["table", "query"]}},
    {"name": "drive_search", "title": "Search Drive", "description": "Search the company's Drive files by meaning and return matching passages.",
     "inputSchema": {"type": "object", "properties": {"drive": {"type": _S, "description": "The Drive's table id."}, "query": {"type": _S, "description": "What to look for."}, "path": {"type": _S}, "topK": {"type": "integer"}}, "required": ["drive", "query"]}},
    {"name": "drive_read", "title": "Read a Drive file", "description": "Read the text of one Drive file.",
     "inputSchema": {"type": "object", "properties": {"drive": {"type": _S, "description": "The Drive's table id."}, "path": {"type": _S}}, "required": ["drive", "path"]}},
    {"name": "send_sms", "title": "Send a text message", "description": "Send an SMS through the company's messaging tool.",
     "inputSchema": {"type": "object", "properties": {"to": {"type": _S, "description": "E.164 phone number."}, "body": {"type": _S}}, "required": ["to", "body"]}},
    {"name": "send_email", "title": "Send an email", "description": "Send an email through the company's messaging tool.",
     "inputSchema": {"type": "object", "properties": {"to": {"type": _S}, "subject": {"type": _S}, "body": {"type": _S}, "from": {"type": _S, "description": "Which of the company's senders to use."}}, "required": ["to", "subject", "body"]}},
    {"name": "request_approval", "title": "Ask a person to approve", "description": "Ask a person to approve an action.",
     "inputSchema": {"type": "object", "properties": {"title": {"type": _S}, "details": {"type": _S}, "approvers": {"type": "array", "items": {"type": _S}}, "timeoutSec": {"type": "integer"}}, "required": ["title"]}},
    {"name": "get_approval", "title": "Check an approval", "description": "Get the decision for an approval request.",
     "inputSchema": {"type": "object", "properties": {"approvalId": {"type": _S}}, "required": ["approvalId"]}},
]

TENANT = [
    {"name": "lookup_account", "title": "Look up an account", "description": "Look up a customer's account summary by member ID.",
     "inputSchema": {"type": "object", "properties": {"memberId": {"type": _S}}, "required": ["memberId"]},
     "source": "TENANT", "toolId": "tl_lookup_account"},
    {"name": "lookup_order", "title": "Look up an order", "description": "Look up an order's status by order number.",
     "inputSchema": {"type": "object", "properties": {"orderId": {"type": _S}}, "required": ["orderId"]},
     "source": "TENANT", "toolId": "tl_lookup_order"},
]

_approvals: dict[str, dict] = {}
_lock = threading.Lock()


def list_tools(req: Request) -> Reply:
    include = (req.q("include") or "builtin,tenant").lower()
    tools = []
    if "builtin" in include:
        tools += [{**t, "source": "BUILTIN"} for t in BUILTIN]
    if "tenant" in include:
        tools += TENANT
    return ok({"tools": tools}, f"{len(tools)} tools")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _table_refusal(inp: dict, field: str) -> Reply | None:
    """Table and Drive ids are required, and they are strings: a numeric id is refused, like the real service."""
    raw = str(inp.get(field) or "")
    if not raw:
        return error(400, "VALIDATION_ERROR", f"{field} is required.")
    if raw.isdigit():
        return error(400, "VALIDATION_ERROR", f"{field} is not a valid table id.")
    return None


def invoke(req: Request) -> Reply:
    name = req.params["name"]
    body = req.json()
    inp = body.get("input") or {}
    field = {"drive_search": "drive", "drive_read": "drive", "autessadb_search": "table"}.get(name)
    refused = _table_refusal(inp, field) if field else None
    if refused:
        return refused
    if name == "drive_search":
        out = {"results": drive_hits(inp.get("query", ""), int(inp.get("topK") or 3), inp.get("path"))}
    elif name == "drive_read":
        doc = next((d for d in DOCS if d["path"] == inp.get("path")), DOCS[0])
        out = {"path": doc["path"], "text": doc["text"]}
    elif name == "autessadb_search":
        out = {"results": [{"recordId": r["recordId"], "score": 0.8, "text": r["answer"]} for r in ROWS]}
    elif name in ("send_sms", "send_email"):
        out = {"messageId": new_id("msg"), "status": "QUEUED", "to": inp.get("to")}
    elif name == "request_approval":
        aid = new_id("apr")
        with _lock:
            _approvals[aid] = {"approvalId": aid, "title": inp.get("title"), "polls": 0}
        out = {"approvalId": aid}
    elif name == "get_approval":
        rec = _approvals.get(str(inp.get("approvalId")))
        if rec is None:
            return ok({"output": {"message": "No such approval."}, "isError": True}, "unknown approval")
        rec["polls"] += 1
        decision = os.environ.get("STUB_APPROVAL", "APPROVED").upper()
        if rec["polls"] < 2 and decision != "PENDING":
            out = {"approvalId": rec["approvalId"], "decision": "PENDING"}
        else:
            out = {"approvalId": rec["approvalId"], "decision": decision, "by": "approver@example.com", "at": _now()}
    elif name == "lookup_account":
        out = {"memberId": inp.get("memberId"), "name": "Jordan Sample", "checkingBalance": 2450.17, "savingsBalance": 10300.0}
    elif name == "lookup_order":
        out = {"orderId": inp.get("orderId"), "status": "DELIVERED", "total": 129.99, "deliveredAt": "2026-10-28"}
    elif name == "transfer_call":
        allowed = [x.strip() for x in os.environ.get("STUB_TRANSFER_ALLOW", "").split(",") if x.strip()]
        to = str(inp.get("to") or "")
        if allowed and not any(to.startswith(prefix) for prefix in allowed):
            return ok({"output": {"code": "TRANSFER_NOT_ALLOWED", "message": f"Transfers to {to} are not allowed for this number."},
                       "isError": True}, "TRANSFER_NOT_ALLOWED")
        out = {"transferred": True, "to": to}
    else:
        return ok({"output": {"message": f"Unknown tool {name}."}, "isError": True}, "unknown tool")
    note = out.get("decision") if isinstance(out, dict) and "decision" in out else ""
    return ok({"output": out, "isError": False}, note)


ROUTES = [
    ("GET", r"/clients/agent-tools", list_tools),
    ("POST", r"/clients/agent-tools/(?P<name>[^/]+)/invoke", invoke),
]
