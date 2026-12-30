# Copyright 2026 Autessa, Inc.
# SPDX-License-Identifier: Apache-2.0
"""Fake deploy API (Autessa CDK): preview, apply, deployments, rollback, files.

The stub remembers what each stage has (in memory, per stub run), so a second diff after a deploy
shows NOOP. A grant that is new, or whose level goes up (VIEW < USE < EDIT < ADMIN), WIDENS.
Like the real service, it fills in `{{name}}` placeholders from the request's `variables` (else the
manifest's defaults) before planning, and answers in the shapes the deploy API exports.

* An app's `auth` and `customDomain`, and a role's `permissions` strings, are refused or planned the way
  the deploy API does: a wider sign-in mode, a new domain or a role gaining tables WIDENS. A deploy
  can't turn on AUTH_CODE, and permission strings are `<table>_READ`, `<table>_WRITE` or `TABLE_*`.
* A resource already in the tenant (STUB_EXISTING, a comma list of logicalIds) is marked `adopted`, and a
  column the project dropped is marked `destructive`: dropped since the last deploy, or named in
  STUB_DROPPED_COLUMNS ("<table>.<column>,..."). Preview shows them; apply answers 400 without `adopt` and
  `allowDestructive`, like the real service.
* A `{{ref:name}}` in a tool's settings must name something in the project, or preview answers 400. The
  stub keeps file hashes, not contents, so it can't check sources; the libraries check those at build.
* Types and tools are stored by their source hash; SecretRefs are bound by name (the stub knows no
  values, and neither does the real service).
* A PhoneNumber with an explicit `number` is bound. One with a `requirement` binds a stub number in
  that area code (STUB_PHONE_NUMBERS, default "+12065550142"); with none, it is bought only when the
  request sets `allowPhonePurchase: true`, and the change is marked `costBearing` with a note that
  starts with WILL PURCHASE. Without it, preview warns and apply fails.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import threading
from datetime import datetime, timezone

from common import Reply, Request, error, new_id, ok

LEVELS = {"VIEW": 1, "USE": 2, "EDIT": 3, "ADMIN": 4}
ADOPT_FIELD = "ADOPT existing resource"
REF_TOKEN = re.compile(r"\{\{\s*ref:([A-Za-z][A-Za-z0-9_.-]*)\s*}}")
#: What `{{ref:...}}` can name.
REFERABLE = ("tables", "tools", "agents", "managers", "scheduledEvents", "webhooks", "mcpServers", "externalAgents", "externalConnectors")
#: Who can get in, narrowest first.
REACH = {"COMPANY_MEMBERS": 0, "TOKEN": 1, "AUTH_CODE": 2, "CUSTOM_AUTH": 3, "PUBLIC": 4}


def _squash(logical_id: str) -> str:
    return logical_id.replace("-", "").replace("_", "").upper()


def _refusal(manifest: dict, have: dict) -> str | None:
    """Why the deploy API would answer 400, or None."""
    resources = manifest.get("resources") or {}
    if manifest.get("firewallPolicies"):
        return "Firewall policies are gone: each agent has its own firewall config. Set it on the agent."
    known = {r.get("logicalId") for kind in REFERABLE for r in resources.get(kind) or []}
    known |= {a.get("logicalId") for a in manifest.get("apps") or []}
    for tool in resources.get("tools") or []:
        for name in REF_TOKEN.findall(json.dumps(tool)):
            if name not in known:
                return (f'Tool "{tool.get("logicalId")}" names {{{{ref:{name}}}}}, which is not a project table, tool, '
                        "agent, external agent, manager, schedule, webhook, MCP server or app.")
    tables = {_squash(str(t.get("logicalId"))) for t in resources.get("tables") or []}
    for role in (manifest.get("permissions") or {}).get("roles") or []:
        for raw in role.get("permissions") or []:
            name = str(raw).strip().upper()
            suffix = "_WRITE" if name.endswith("_WRITE") else "_READ" if name.endswith("_READ") else ""
            table = name[: -len(suffix)] if suffix else ""
            if not suffix or (table != "TABLE" and _squash(table) not in tables):
                return (f'Role "{role.get("logicalId")}": permission "{raw}" must be <table>_READ or <table>_WRITE, '
                        "where <table> is a project table or TABLE for all of them.")
    for app in manifest.get("apps") or []:
        lid, auth = app.get("logicalId"), app.get("auth") or {}
        if app.get("entry") and not any(f.get("path") == app["entry"] for f in app.get("files") or []):
            return f'App "{lid}": entry "{app["entry"]}" is not one of its files.'
        mode = str(auth.get("mode") or "COMPANY_MEMBERS")
        if auth and mode != "COMPANY_MEMBERS" and not auth.get("publicSlug"):
            return f'App "{lid}": auth.publicSlug is required for {mode}.'
        before = ((have.get(str(lid)) or {}).get("item") or {}).get("auth") or {}
        if mode == "AUTH_CODE" and before.get("mode") != "AUTH_CODE":
            return (f'App "{lid}": a deploy can\'t set an access code, because the code would be in the project. '
                    "Turn on the access code in the app's settings, then keep auth.mode AUTH_CODE here.")
        if app.get("customDomain") and mode == "COMPANY_MEMBERS":
            return f'App "{lid}": a custom domain needs an auth.mode other than COMPANY_MEMBERS.'
    return None


def _app_settings(lid: str, item: dict, before: dict | None) -> list[dict]:
    """One change per app setting, in the deploy API's shape (kind "apps")."""
    old = before or {}
    out = []
    was = str((old.get("auth") or {}).get("mode") or "COMPANY_MEMBERS")
    now = str((item.get("auth") or {}).get("mode") or "COMPANY_MEMBERS")
    if was != now:
        out.append({"logicalId": lid, "kind": "apps", "action": "UPDATE", "fields": ["auth.mode"],
                    "permission": {"subject": f"app {lid}", "before": was, "after": now, "widens": REACH[now] > REACH[was]}})
    if item.get("customDomain") and item["customDomain"] != old.get("customDomain"):
        out.append({"logicalId": lid, "kind": "apps", "action": "UPDATE", "fields": ["customDomain"],
                    "note": "After the deploy, point the domain's DNS at the address shown in the app's domain settings.",
                    "permission": {"subject": f"custom domain of app {lid}", "before": old.get("customDomain"),
                                   "after": item["customDomain"], "widens": True}})
    return out

def _columns(table: dict | None) -> list[str]:
    return [str(c.get("columnName")) for c in ((table or {}).get("schema") or {}).get("columnDefinitions") or []]


def _env_list(name: str) -> list[str]:
    return [s.strip() for s in os.environ.get(name, "").split(",") if s.strip()]


def _drops(stage: str, lid: str, item: dict, before: dict | None) -> list[str]:
    """Columns this deploy deletes: dropped since the last deploy, or named in STUB_DROPPED_COLUMNS."""
    now = set(_columns(item))
    gone = [c for c in _columns(before) if c not in now]
    for entry in _env_list("STUB_DROPPED_COLUMNS"):
        table, _, column = entry.partition(".")
        if table == lid and column not in gone and (stage, entry) not in _dropped:
            gone.append(column)
    return gone


def _unmet(changes: list[dict], body: dict) -> str | None:
    """What the deploy API stops an apply for until the caller agrees, in its words."""
    adopted = [str(c["logicalId"]) for c in changes if c.get("adopted")]
    if adopted and not body.get("adopt"):
        return (f"These already exist in the tenant under the same name: {', '.join(adopted)}. Review the diff, then "
                "deploy with adopt: true to take them over; the project's version replaces them.")
    drops = [str(c["logicalId"]) for c in changes if c.get("destructive")]
    if drops and not body.get("allowDestructive"):
        return f"This deploy deletes columns and their data: {', '.join(drops)}. Review the diff, then deploy with allowDestructive: true."
    return None


_state: dict[str, dict[str, dict]] = {}   # stage -> logicalId -> {kind, hash, item}
_dropped: set[tuple[str, str]] = set()    # (stage, "<table>.<column>") from STUB_DROPPED_COLUMNS, once deleted
_deployments: dict[str, dict] = {}
_files: set[str] = set()
_lock = threading.Lock()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _digest(item) -> str:
    return hashlib.sha256(json.dumps(item, sort_keys=True, default=str).encode()).hexdigest()


PLACEHOLDER = re.compile(r"\{\{\s*([A-Za-z_][A-Za-z0-9_.-]*)\s*}}")


def _substitute(manifest: dict, values: dict | None) -> dict:
    """Fill {{name}} for every declared variable: the request's value, else the variable's default."""
    declared = manifest.get("variables") or {}
    if isinstance(declared, list):
        declared = {v.get("name"): v for v in declared if isinstance(v, dict)}
    resolved = {}
    for name, spec in declared.items():
        default = spec.get("default", spec.get("defaultValue")) if isinstance(spec, dict) else spec
        value = (values or {}).get(name, default)
        if value is not None:
            resolved[name] = str(value)

    def walk(node):
        if isinstance(node, str):
            return PLACEHOLDER.sub(lambda m: resolved.get(m.group(1), m.group(0)), node)
        if isinstance(node, list):
            return [walk(v) for v in node]
        if isinstance(node, dict):
            return {k: (v if k == "variables" else walk(v)) for k, v in node.items()}
        return node
    return walk(manifest)


def _flatten(manifest: dict) -> dict[str, dict]:
    """logicalId -> {kind, item} for every resource and permission entry."""
    out: dict[str, dict] = {}
    for kind, items in (manifest.get("resources") or {}).items():
        if isinstance(items, dict):
            items = [{"logicalId": k, **v} if isinstance(v, dict) else {"logicalId": k} for k, v in items.items()]
        for item in items or []:
            lid = str(item.get("logicalId") or item.get("name"))
            out[lid] = {"kind": _kind_name(kind), "item": item}
    for kind, items in (manifest.get("permissions") or {}).items():
        for item in items or []:
            if kind == "grants":
                lid = item.get("logicalId") or f"grant:{_principal(item)}->{item.get('resource')}"
            else:
                lid = item.get("logicalId") or item.get("name") or _digest(item)[:8]
            out[str(lid)] = {"kind": _kind_name(kind), "item": item}
    for app in manifest.get("apps") or []:
        out[str(app.get("logicalId") or app.get("name"))] = {"kind": "App", "item": app}
    return out


def _principal(grant: dict) -> str:
    p = grant.get("principal")
    if isinstance(p, dict):
        return ":".join(str(v) for v in p.values())
    return str(p)


def _kind_name(key: str) -> str:
    names = {"tables": "Table", "tools": "Tool", "types": "Type", "agents": "Agent", "managers": "Manager",
             "triggers": "Trigger", "scheduledEvents": "ScheduledEvent", "webhooks": "Webhook", "mcpServers": "McpServer",
             "customApps": "App", "apps": "App", "phoneNumbers": "PhoneNumber", "roles": "Role", "grants": "Grant",
             "externalAgents": "ExternalAgent", "rowLevelSecurity": "RowLevelSecurity", "apiKeyScopes": "ApiKeyScope", "secrets": "SecretRef", "secretRefs": "SecretRef"}
    return names.get(key, key[:1].upper() + key[1:].rstrip("s"))


def _stub_numbers() -> list[str]:
    raw = os.environ.get("STUB_PHONE_NUMBERS", "+12065550142")
    return [n.strip() for n in raw.split(",") if n.strip()]


def _phone_plan(item: dict, allow_purchase: bool) -> tuple[dict, str | None]:
    """(extra change fields, warning) for a PhoneNumber: bind an owned number, or buy one."""
    if item.get("number"):
        return {"note": f"binds {item['number']}"}, None
    req = item.get("requirement") or {}
    area = str(req.get("areaCode") or "")
    country = str(req.get("country") or "US")
    for number in _stub_numbers():
        if not area or number.startswith(f"+1{area}"):
            return {"note": f"binds {number} (meets the requirement)"}, None
    want = f"a {country} number" + (f" in area code {area}" if area else "")
    if allow_purchase:
        return {"costBearing": True, "note": f"WILL PURCHASE {want} (monthly charge applies)"}, None
    return {"note": f"no company number meets the requirement; set allowPhonePurchase: true on the stage to buy {want}"},         f"PhoneNumber {item.get('logicalId')}: no company number meets the requirement and the stage does not allow buying one."


def _changes(stage: str, manifest: dict, prune: bool, allow_purchase: bool = False, warnings: list | None = None) -> list[dict]:
    have = _state.get(stage, {})
    want = _flatten(manifest)
    changes = []
    for lid, entry in want.items():
        item, kind = entry["item"], entry["kind"]
        before = have.get(lid)
        change: dict = {"logicalId": lid, "kind": kind}
        if before is None:
            change.update(action="CREATE", fields=sorted(k for k in item if k != "logicalId"))
        elif before["hash"] != _digest(item):
            fields = sorted(k for k in set(item) | set(before["item"]) if item.get(k) != before["item"].get(k))
            change.update(action="UPDATE", fields=fields)
        else:
            change.update(action="NOOP", fields=[])
        if before is None and lid in _env_list("STUB_EXISTING"):
            change.update(adopted=True, fields=[ADOPT_FIELD, *change["fields"]],
                          note="Already in this tenant under this name. The deploy takes it over and the project's version replaces it.")
        if kind == "Table":
            gone = _drops(stage, lid, item, (before or {}).get("item"))
            if gone:
                added = [c for c in _columns(item) if c not in _columns((before or {}).get("item"))] if before else []
                change.update(action="UPDATE", destructive=True, fields=[*(f"+column {c}" for c in added),
                                                                         *(f"-column {c} (deletes its data)" for c in gone)])
        if kind == "PhoneNumber" and change["action"] == "CREATE":
            extra, warning = _phone_plan(item, allow_purchase)
            change.update(extra)
            if warning and warnings is not None:
                warnings.append(warning)
        if kind == "SecretRef" and change["action"] != "NOOP":
            change["note"] = f"bound by name to the secret '{item.get('name')}'"
        if kind == "Grant":
            old = before["item"] if before else None
            prev = str(old.get("level")) if old else None
            after = str(item.get("level"))
            widens = prev is None or LEVELS.get(after, 0) > LEVELS.get(prev, 0)
            if change["action"] != "NOOP":
                change["permission"] = {"subject": _principal(item), "before": prev, "after": after, "widens": bool(widens)}
        if kind == "Role":
            gained = sorted(set(item.get("permissions") or []) - set(((before or {}).get("item") or {}).get("permissions") or []))
            if gained:
                change.update(kind="role", permission={"subject": f"role {lid}", "before": None, "after": ", ".join(gained), "widens": True})
        changes.append(change)
        if kind == "App":
            changes.extend(_app_settings(lid, item, (before or {}).get("item")))
    for lid, entry in have.items():
        if lid not in want:
            changes.append({"logicalId": lid, "kind": entry["kind"], "action": "DELETE" if prune else "NOOP",
                            "fields": [], **({} if prune else {"note": "kept (no --prune)"})})
    return changes


def preview(req: Request) -> Reply:
    body = req.json()
    stage = str(body.get("stage") or "")
    if not body.get("manifest") and body.get("manifestHash"):
        return error(400, "VALIDATION_ERROR", "The stub keeps no uploaded manifests; send the manifest inline.")
    manifest = _substitute(body.get("manifest") or {}, body.get("variables"))
    if manifest.get("schemaVersion") != 2:
        return error(422, "INVALID_MANIFEST", "schemaVersion must be 2.")
    refused = _refusal(manifest, _state.get(stage, {}))
    if refused:
        return error(400, "INVALID_MANIFEST", refused)
    warnings: list[str] = []
    changes = _changes(stage, manifest, bool(body.get("prune")), bool(body.get("allowPhonePurchase")), warnings)
    widening = sum(1 for c in changes if (c.get("permission") or {}).get("widens"))
    buying = sum(1 for c in changes if c.get("costBearing"))
    adopting = sum(1 for c in changes if c.get("adopted"))
    deleting = sum(1 for c in changes if c.get("destructive"))
    return ok({"changes": changes, "warnings": warnings, "driftedPermissions": [], "widens": widening > 0,
               "costBearing": buying > 0, "adopts": adopting > 0, "destructive": deleting > 0},
              f"stage={stage} {len(changes)} changes, {widening} widen access, {buying} cost money, "
              f"{adopting} adopt, {deleting} delete data")


def apply(req: Request) -> Reply:
    body = req.json()
    stage = str(body.get("stage") or "")
    manifest = _substitute(body.get("manifest") or {}, body.get("variables"))
    refused = _refusal(manifest, _state.get(stage, {}))
    if refused:
        return error(400, "INVALID_MANIFEST", refused)
    warnings: list[str] = []
    changes = _changes(stage, manifest, bool(body.get("prune")), bool(body.get("allowPhonePurchase")), warnings)
    if warnings:
        return error(422, "NO_MATCHING_NUMBER", " ".join(warnings))
    unmet = _unmet(changes, body)
    if unmet:
        return error(400, "VALIDATION_ERROR", unmet)
    dep_id = new_id("dep")
    with _lock:
        state = _state.setdefault(stage, {})
        _dropped.update((stage, e) for e in _env_list("STUB_DROPPED_COLUMNS"))
        for lid, entry in _flatten(manifest).items():
            state[lid] = {"kind": entry["kind"], "hash": _digest(entry["item"]), "item": entry["item"]}
        if body.get("prune"):
            for lid in [l for l in state if l not in _flatten(manifest)]:
                del state[lid]
        _deployments[dep_id] = {"deploymentId": dep_id, "stage": stage, "status": "RUNNING", "changes": changes,
                                "startedAt": _now(), "polls": 0}
    return ok({"deploymentId": dep_id, "status": "RUNNING"}, f"stage={stage} -> {dep_id}")


def get_deployment(req: Request) -> Reply:
    dep = _deployments.get(req.params["dep"])
    if not dep:
        return error(404, "NOT_FOUND", "No such deployment.")
    dep["polls"] += 1
    if dep["status"] == "RUNNING" and dep["polls"] >= 1:
        dep.update(status="SUCCEEDED", finishedAt=_now())
    return ok({k: v for k, v in dep.items() if k != "polls"}, dep["status"])


def list_deployments(req: Request) -> Reply:
    stage = req.q("stage")
    items = [{k: v for k, v in d.items() if k not in ("polls", "changes")} for d in _deployments.values() if not stage or d["stage"] == stage]
    return ok({"items": items[::-1], "nextCursor": None})


def rollback(req: Request) -> Reply:
    dep_id = new_id("dep")
    _deployments[dep_id] = {"deploymentId": dep_id, "stage": req.json().get("stage"), "status": "ROLLED_BACK", "changes": [],
                            "startedAt": _now(), "finishedAt": _now(), "polls": 0}
    return ok({"deploymentId": dep_id, "status": "RUNNING"})


def missing(req: Request) -> Reply:
    hashes = req.query.get("hashes", [])
    if len(hashes) == 1 and "," in hashes[0]:
        hashes = hashes[0].split(",")
    still = [h for h in hashes if h not in _files]
    return ok({"missing": still, "hashes": still}, f"{len(hashes)} asked")


def upload(req: Request) -> Reply:
    names = re.findall(rb'name="([^"]+)"', req.body)
    stored = [n.decode() for n in names if n.decode() not in ("file", "files")] or []
    _files.update(stored)
    return ok({"hashes": stored}, f"{len(req.body)}B")


def schema(req: Request) -> Reply:
    return ok({"schema": {"$schema": "https://json-schema.org/draft/2020-12/schema", "title": "Autessa Manifest v2",
                          "type": "object", "required": ["schemaVersion"], "properties": {"schemaVersion": {"const": 2}}}})


ROUTES = [
    ("POST", r"/clients/deploy/preview", preview),
    ("POST", r"/clients/deploy/apply", apply),
    ("GET", r"/clients/deploy/deployments/(?P<dep>[^/]+)", get_deployment),
    ("GET", r"/clients/deploy/deployments", list_deployments),
    ("POST", r"/clients/deploy/rollback", rollback),
    ("GET", r"/clients/deploy/files/missing", missing),
    ("POST", r"/clients/deploy/files", upload),
    ("GET", r"/clients/deploy/schema", schema),
]
