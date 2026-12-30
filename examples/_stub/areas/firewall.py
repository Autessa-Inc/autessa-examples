# Copyright 2026 Autessa, Inc.
# SPDX-License-Identifier: Apache-2.0
"""Fake AI Application Firewall: /clients/aaf/inspect and friends.

The real firewall runs many layers. The stub runs a few tiny, predictable rules, as if the external agent's firewall
config said this, so you can see each adapter react:

* userInputs.promptInjection and promptInjectionInResults BLOCK: text with an obvious injection marker ("ignore
  previous instructions", ...) in a message or a tool's result
* agentResponseChecks.sensitiveData REDACT: a Luhn-valid card number or an SSN in a reply (FINAL_RESPONSE) is taken out
* sensitiveDataInToolCalls REDACT: the same in a tool call's arguments. A number that isn't in a text can't be cut
  out, so that call is a BLOCK
* descriptionChecks.promptInjection BLOCK: a tool whose description carries an injection marker is withheld
  (TOOL_POISONING), and a later call to it is a BLOCK

A card number in a message goes through (ALLOW): a config has no check for that. ``redactedText`` has the text without
it, but only as advice.

Set STUB_FIREWALL_CHECKS=MONITOR to answer as a new agent's config does: what is found is only recorded.

Every check needs a firewallId, as in the real API. The stub takes any.

The SDKs turn each conversation id into a signed session id with /clients/aaf/session/start first (unless
AUTESSA_SESSION_SECRET is set). The stub answers with an id in the real format that is the same for the
same conversation; it signs nothing and checks no signature.
"""

from __future__ import annotations

import base64
import hashlib
import os
import threading
import time
from datetime import datetime, timedelta, timezone

from common import Reply, Request, as_text, find_injection, find_sensitive, new_id, ok, redact_sensitive

SAFE_REPLY = "Sorry, I can't help with that. Is there anything else I can do for you?"
TOOL_BLOCKED = "This can't be done."
RESULT_REMOVED = "Result removed by policy."
MESSAGE_REMOVED = "[message removed by policy]"

_withheld: dict[str, set[str]] = {}  # session -> the tools its last list left out
_lock = threading.Lock()


def _verdict(action: str, reasons: list[str], findings: list[dict], instructions: list[dict] | None = None, **extra) -> dict:
    """An answer in the real shape. With STUB_FIREWALL_CHECKS=MONITOR what was found is only recorded."""
    enforced = action not in ("ALLOW", "MONITOR")
    if enforced and os.environ.get("STUB_FIREWALL_CHECKS", "").upper() == "MONITOR":
        action, enforced, instructions = "MONITOR", False, None
        findings = [{**f, "action": "MONITOR"} for f in findings]
        extra = {k: v for k, v in extra.items() if k not in ("safeReply", "withheldTools")}
    return {
        "action": action,
        "enforced": enforced,
        "firewall": "ON",
        "configVersion": 1,
        "reasons": reasons,
        "findings": findings,
        "instructions": instructions or [{"type": "pass"}],
        "eventId": new_id("evt"),
        "timingsMs": {"total": 3, "layers": {"rules": 1, "classifier": 2}},
        **extra,
    }


def _message(text: str, extra: dict) -> dict:
    marker = find_injection(text)
    if marker:
        finding = {"code": "PROMPT_INJECTION", "detail": f"the message looks like a prompt injection ('{marker}')", "action": "BLOCK"}
        return _verdict("BLOCK", ["PROMPT_INJECTION"], [finding], [
            {"type": "tombstone", "text": MESSAGE_REMOVED}, {"type": "replace", "text": SAFE_REPLY}, {"type": "stop_turn"},
        ], safeReply=SAFE_REPLY)
    return _verdict("ALLOW", [], [], **extra)


def _reply(text: str) -> dict:
    kinds = find_sensitive(text)
    if not kinds:
        return _verdict("ALLOW", [], [])
    clean = redact_sensitive(text)
    findings = [{"code": "SENSITIVE_DATA_IN_REPLY", "detail": kind, "action": "REDACT"} for kind in kinds]
    return _verdict("REDACT", ["SENSITIVE_DATA_IN_REPLY"], findings, [{"type": "replace", "text": clean}],
                    safeReply=clean, redactedText=clean)


def _tool_call(body: dict) -> dict:
    stopped = [{"type": "synthetic_tool_result", "text": TOOL_BLOCKED}]
    if str(body.get("toolName") or "") in _withheld.get(str(body.get("sessionId")), set()):
        return _verdict("BLOCK", ["TOOL_WITHHELD"], [{"code": "TOOL_WITHHELD", "action": "BLOCK"}], stopped)
    args = body.get("args") or {}
    kinds = find_sensitive(as_text(args))
    if not kinds:
        return _verdict("ALLOW", [], [])

    def clean(value):
        if isinstance(value, str):
            return redact_sensitive(value)
        if isinstance(value, dict):
            return {k: clean(v) for k, v in value.items()}
        return [clean(v) for v in value] if isinstance(value, list) else value

    changed = clean(args)
    action = "BLOCK" if find_sensitive(as_text(changed)) else "REDACT"
    findings = [{"code": "PII_IN_EGRESS", "detail": kind, "action": action} for kind in kinds]
    return _verdict(action, ["PII_IN_EGRESS"], findings, stopped if action == "BLOCK" else [{"type": "replace", "args": changed}, *stopped])


def _tool_result(text: str, extra: dict) -> dict:
    marker = find_injection(text)
    if marker:
        finding = {"code": "PROMPT_INJECTION", "detail": f"the tool result looks like a prompt injection ('{marker}')", "action": "BLOCK"}
        return _verdict("BLOCK", ["PROMPT_INJECTION"], [finding], [{"type": "synthetic_tool_result", "text": RESULT_REMOVED}])
    return _verdict("ALLOW", [], [], **extra)


def _definitions(body: dict) -> dict:
    findings, withheld, names = [], [], set()
    for tool in body.get("tools") or []:
        name, server = str(tool.get("name") or ""), str(tool.get("server") or "")
        marker = find_injection(as_text(tool.get("description")))
        if marker:
            findings.append({
                "code": "TOOL_POISONING", "toolName": name, **({"server": server} if server else {}), "action": "BLOCK",
                "detail": f"The description of '{name}' tells the model to '{marker}'.",
            })
            withheld.append(f"{server}/{name}" if server else name)
            names.add(name)
    if not findings:
        out = _verdict("ALLOW", [], [])
    else:
        out = _verdict("BLOCK", ["TOOL_POISONING"], findings, [{"type": "withhold_tools", "tools": withheld}], withheldTools=withheld)
    with _lock:
        _withheld[str(body.get("sessionId"))] = names if out["enforced"] else set()
    return out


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
    if "policyName" in body:
        return Reply(400, {"errors": ["policyName isn't used any more: each external agent has its own firewall config. Send firewallId instead."]}, note="400")
    if not body.get("firewallId"):
        return Reply(400, {"errors": ["firewallId is required: it says which of your agents this is."]}, note="400")
    if phase == "TOOL_DEFINITIONS":
        out = _definitions(body)
        names = [t.get("name") for t in body.get("tools") or []]
        found = ", ".join(f"{f['toolName']}: {f['code']}" for f in out["findings"])
        return ok(out, f"{phase} {names} -> {out['action']}" + (f" ({found})" if found else ""))
    if phase == "VOICE":
        out = _verdict("ALLOW", [], [], voice={"score": 0.03, "label": "HUMAN", "watermark": False})
        return ok(out, f"{phase} -> ALLOW")
    text = as_text(body.get("result") if phase == "TOOL_RESULT" else body.get("text"))
    # The text without personal data. Only advice: nothing in a config asks for it in a message or a result.
    advice = {"redactedText": redact_sensitive(text)} if find_sensitive(text) else {}
    if phase == "TOOL_CALL":
        out = _tool_call(body)
    elif phase == "TOOL_RESULT":
        out = _tool_result(text, advice)
    elif phase == "FINAL_RESPONSE":
        out = _reply(text)
    else:
        out = _message(text, advice)
    label = f" {body.get('toolName')}" if body.get("toolName") else ""
    # Which person the check is for, so a mock run can show the example sends a subjectId (--expect-note subject=).
    subject = f" subject={body['subjectId']}" if body.get("subjectId") else ""
    return ok(out, f"{phase}{label} -> {out['action']}{subject}")


def voice_score(req: Request) -> Reply:
    return ok({"score": 0.03, "label": "HUMAN", "watermark": False}, "voice score")


def challenge_start(req: Request) -> Reply:
    return ok({"challengeId": new_id("chl"), "methods": ["PASSPHRASE"], "prompt": "Please say your passphrase.", "attemptsLeft": 3})


def challenge_verify(req: Request) -> Reply:
    return ok({"status": "PASSED"})


def events(req: Request) -> Reply:
    return ok({"events": []})


ROUTES = [
    ("POST", r"/clients/aaf/session/start", session_start),
    ("POST", r"/clients/aaf/inspect", inspect),
    ("POST", r"/clients/aaf/voice/score", voice_score),
    ("POST", r"/clients/aaf/challenge/start", challenge_start),
    ("POST", r"/clients/aaf/challenge/verify", challenge_verify),
    ("POST", r"/clients/aaf/events", events),
]
