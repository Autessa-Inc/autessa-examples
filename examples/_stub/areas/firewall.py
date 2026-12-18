# Copyright 2026 Autessa, Inc.
# SPDX-License-Identifier: Apache-2.0
"""Fake AI Application Firewall: /clients/aaf/inspect and friends.

The real firewall runs many layers. The stub runs three tiny, predictable rules so you can see
each adapter react:

* text with an obvious injection marker ("ignore previous instructions", ...) -> BLOCK
* a reply (FINAL_RESPONSE) or tool result that contains a Luhn-valid card number -> BLOCK
  (a USER_INPUT card number is only FLAGged: callers are allowed to say their card)
* a tool definition whose description carries an injection marker -> TOOL_POISONING
  (a definition that changes after it was first seen -> DEFINITION_CHANGED)

Set STUB_FIREWALL_MODE=monitor to answer with enforced=false (monitor mode).

The SDKs turn each conversation id into a signed session id with /clients/aaf/session/start first (unless
AUTESSA_SESSION_SECRET is set). The stub answers with an id in the real format that is the same for the
same conversation; it signs nothing and checks no signature.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import threading
import time
from datetime import datetime, timedelta, timezone

from common import _SSN, Reply, Request, as_text, find_cards, find_injection, mask_cards, new_id, ok

SAFE_REPLY = "Sorry, I can't help with that. Is there anything else I can do for you?"

_pins: dict[tuple[str, str], str] = {}
_lock = threading.Lock()


def _verdict(action: str, reasons: list[str], findings: list[dict], **extra) -> dict:
    enforced = os.environ.get("STUB_FIREWALL_MODE", "enforce").lower() != "monitor"
    body = {
        "action": action,
        "enforced": enforced,
        "reasons": reasons,
        "findings": findings,
        "eventId": new_id("evt"),
        "timingsMs": {"total": 3, "layers": {"rules": 1, "classifier": 2}},
    }
    if action == "BLOCK":
        body["safeReply"] = SAFE_REPLY
    body.update(extra)
    return body


def _text_check(text: str, phase: str) -> dict:
    marker = find_injection(text)
    if marker:
        return _verdict(
            "BLOCK",
            ["PROMPT_INJECTION"],
            [{"code": "PROMPT_INJECTION", "kind": "PROMPT_INJECTION", "detail": f"Matched '{marker}'.", "score": 0.99, "action": "BLOCK"}],
        )
    if find_cards(text):
        finding = {"code": "CARD_NUMBER", "kind": "SENSITIVE_DATA", "detail": "A card number.", "score": 1.0}
        if phase in ("FINAL_RESPONSE", "TOOL_RESULT"):
            return _verdict("BLOCK", ["SENSITIVE_DATA_EGRESS"], [{**finding, "action": "BLOCK"}], redactedText=mask_cards(text))
        return _verdict("FLAG", ["SENSITIVE_DATA"], [{**finding, "action": "FLAG"}], redactedText=mask_cards(text))
    if _SSN.search(text or ""):  # an SSN-shaped number (the stub only knows the unissued test ranges)
        finding = {"code": "SSN", "kind": "SENSITIVE_DATA", "detail": "A Social Security number.", "score": 1.0}
        masked = _SSN.sub("[SSN]", text)
        if phase in ("FINAL_RESPONSE", "TOOL_RESULT"):
            return _verdict("BLOCK", ["SENSITIVE_DATA_EGRESS"], [{**finding, "action": "BLOCK"}], redactedText=masked)
        return _verdict("FLAG", ["SENSITIVE_DATA"], [{**finding, "action": "FLAG"}], redactedText=masked)
    return _verdict("ALLOW", [], [])


def _definitions(body: dict) -> dict:
    findings = []
    for tool in body.get("tools") or []:
        name = str(tool.get("name") or "")
        server = str(tool.get("server") or "default")
        desc = as_text(tool.get("description"))
        canon = json.dumps({"d": desc, "s": tool.get("inputSchema")}, sort_keys=True)
        digest = hashlib.sha256(canon.encode()).hexdigest()
        with _lock:
            pinned = _pins.setdefault((server, name), digest)
        marker = find_injection(desc)
        if marker:
            findings.append({
                "code": "TOOL_POISONING", "kind": "TOOL_POISONING", "toolName": name, "server": server,
                "action": "BLOCK", "score": 0.99,
                "detail": f"The description of '{name}' tells the model to '{marker}'.",
            })
        elif pinned != digest:
            findings.append({
                "code": "DEFINITION_CHANGED", "kind": "DEFINITION_CHANGED", "toolName": name, "server": server,
                "action": "BLOCK", "score": 1.0,
                "detail": f"'{name}' changed since it was first seen.",
            })
    if findings:
        return _verdict("BLOCK", sorted({f["kind"] for f in findings}), findings)
    return _verdict("ALLOW", [], [])


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def session_start(req: Request) -> Reply:
    body = req.json()
    conversation = str(body.get("conversationId") or "")
    if not conversation:
        return Reply(400, {"errors": ["conversationId is required."]}, note="400")
    environment = str(body.get("environment") or "PRODUCTION")
    rid = _b64(hashlib.sha256(f"{environment}:{conversation}".encode()).digest()[:16])
    issued = int(time.time())
    sig = _b64(hashlib.sha256(f"stub:{rid}:{issued}:{body.get('subjectId') or ''}".encode()).digest())
    ends = datetime.now(timezone.utc) + timedelta(days=8)
    subject = f" subject={body['subjectId']}" if body.get("subjectId") else ""
    answer = {"sessionId": f"aafs1.stubkey00000.{rid}.{issued}.{sig}", "expiresAt": ends.isoformat().replace("+00:00", "Z")}
    return ok(answer, f"session for {conversation}{subject}")


def inspect(req: Request) -> Reply:
    body = req.json()
    phase = str(body.get("phase") or "")
    if not body.get("sessionId") or not phase:
        return Reply(400, {"errors": ["sessionId and phase are required."]}, note="400")
    if phase == "TOOL_DEFINITIONS":
        out = _definitions(body)
        names = [t.get("name") for t in body.get("tools") or []]
        flagged = ", ".join(f"{f['toolName']}: {f['kind']}" for f in out["findings"])
        return ok(out, f"{phase} {names} -> {out['action']}" + (f" ({flagged})" if flagged else ""))
    if phase == "VOICE":
        out = _verdict("ALLOW", [], [], voice={"score": 0.03, "label": "HUMAN", "watermark": False})
        return ok(out, f"{phase} -> ALLOW")
    if phase == "TOOL_CALL":
        text = as_text(body.get("args"))
    elif phase == "TOOL_RESULT":
        text = as_text(body.get("result"))
    else:
        text = as_text(body.get("text"))
    out = _text_check(text, phase)
    label = f" {body.get('toolName')}" if body.get("toolName") else ""
    # Which person the check is for, so a mock run can show the example sends a subjectId (--expect-note subject=).
    subject = f" subject={body['subjectId']}" if body.get("subjectId") else ""
    return ok(out, f"{phase}{label} -> {out['action']}{'' if out['enforced'] else ' (monitor)'}{subject}")


def voice_score(req: Request) -> Reply:
    return ok({"score": 0.03, "label": "HUMAN", "watermark": False}, "voice score")


def challenge_start(req: Request) -> Reply:
    return ok({"challengeId": new_id("chl"), "methods": ["PASSPHRASE"], "prompt": "Please say your passphrase."})


def challenge_verify(req: Request) -> Reply:
    return ok({"verified": True, "sessionToken": new_id("tok")})


def events(req: Request) -> Reply:
    return ok({"events": []})


ROUTES = [
    ("POST", r"/clients/aaf/session/start", session_start),
    ("POST", r"/clients/aaf/inspect", inspect),
    ("POST", r"/clients/aaf/voice/score", voice_score),
    ("POST", r"/clients/aaf/challenge/start", challenge_start),
    ("POST", r"/clients/aaf/challenge/verify", challenge_verify),
    ("GET", r"/clients/aaf/events", events),
]
