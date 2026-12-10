# Copyright 2026 Autessa, Inc.
# SPDX-License-Identifier: Apache-2.0
"""Fake phone numbers (no real calls). Uses the 555-01xx fictional range."""

from __future__ import annotations

from common import Reply, Request, error, ok

_numbers = {
    "num_demo1": {"numberId": "num_demo1", "phoneNumber": "+12065550142", "country": "US", "areaCode": "206",
                  "capabilities": ["VOICE", "SMS"], "routing": None},
}


def list_numbers(req: Request) -> Reply:
    return ok({"items": list(_numbers.values()), "nextCursor": None, "hasMore": False})


def search(req: Request) -> Reply:
    area = str(req.json().get("areaCode") or "206")
    return ok({"numbers": [{"phoneNumber": f"+1{area}5550{n}", "country": "US", "areaCode": area, "capabilities": ["VOICE", "SMS"]} for n in (150, 151)]})


def routing(req: Request) -> Reply:
    num = _numbers.get(req.params["num"])
    if not num:
        return error(404, "NOT_FOUND", "No such number.")
    num["routing"] = req.json()
    return ok(num, str((num["routing"] or {}).get("type") or ""))


ROUTES = [
    ("GET", r"/clients/phone/numbers", list_numbers),
    ("POST", r"/clients/phone/numbers/search", search),
    ("POST", r"/clients/phone/numbers/(?P<num>[^/]+)/routing", routing),
]
