# Copyright 2026 Autessa, Inc.
# SPDX-License-Identifier: Apache-2.0
"""Fake Agent Cards: /clients/cards/* (one card, a few vendors, payment requests).

A request over STUB_CARD_APPROVAL_OVER cents (default 2500, so $25) waits for a person: it is
PENDING_APPROVAL on the first check, then decided by STUB_CARD_DECISION (APPROVED by default;
DECLINED, or PENDING to never decide). Smaller requests are APPROVED at once. The approved card is
the well-known test number 4242 4242 4242 4242, handed out once per request (a second read is 410).
"""

from __future__ import annotations

import os
import threading
import uuid
from datetime import datetime, timedelta, timezone

from common import Reply, Request, ok

CARD_ID = "0b6f3c1e-8a2d-4c57-9e10-2f4a6b8c0d11"
CARD = {
    "id": CARD_ID, "name": "Office supplies", "mode": "SINGLE_USE", "status": "ACTIVE", "billPayEnabled": True,
    "perPaymentCapCents": 20000, "dailyCapCents": 50000, "monthlyCapCents": 200000, "aiReview": "BEFORE_PAYMENT",
    "approvalThresholdCents": 2500, "spentTodayCents": 0, "spentThisMonthCents": 0,
}
VENDORS = [
    {"id": "5a9c1d2e-3f40-4b51-8c62-7d83e94f0a15", "name": "Acme Cleaning", "status": "ACTIVE",
     "accountLast4": "6789", "routingLast4": "0021", "proposedByAgent": False},
]
TEST_NUMBER = "4242424242424242"

_requests: dict[str, dict] = {}
_lock = threading.Lock()


def _refuse(status: int, message: str, note: str) -> Reply:
    return Reply(status=status, body={"errors": [message]}, note=note)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(when: datetime) -> str:
    return when.isoformat().replace("+00:00", "Z")


def _money(cents: int) -> str:
    text = f"{cents / 100:,.2f}"
    return f"${text[:-3] if text.endswith('.00') else text}"


def _threshold() -> int:
    return int(os.environ.get("STUB_CARD_APPROVAL_OVER", "2500"))


def _decide(rec: dict, status: str) -> None:
    rec["status"] = status
    rec["decidedAt"] = _iso(_now())
    if status == "APPROVED":
        rec["decidedByUserId"] = 7
        if rec["type"] == "BILL_PAY":
            rec["cardSummary"] = None
        else:
            rec["cardSummary"] = f"card ready ••••{TEST_NUMBER[-4:]}, {_money(rec['amountCents'])} limit, {rec.get('merchantName') or 'the merchant'}"
            rec["expiresAt"] = _iso(_now() + timedelta(hours=1))
    elif status == "DECLINED":
        rec["declineReason"] = "The approver said no: please buy this through the usual supplier."


def list_cards(req: Request) -> Reply:
    return ok({"cards": [CARD]}, "1 card")


def balance(req: Request) -> Reply:
    if (req.json().get("cardId") or "") != CARD_ID:
        return _refuse(404, "No such card for this key.", "unknown card")
    return ok({"cardId": CARD_ID, "spendableCents": 20000, "balanceCents": 500000, "leftTodayCents": 50000,
               "leftThisMonthCents": 200000, "perPaymentCapCents": 20000})


def create_intent(req: Request) -> Reply:
    body = req.json()
    if body.get("cardId") != CARD_ID:
        return _refuse(403, "This card isn't bound to this key.", "card not bound")
    kind = body.get("type")
    amount = body.get("amountCents")
    if kind not in ("PURCHASE", "SUBSCRIPTION", "BILL_PAY"):
        return _refuse(400, "type must be PURCHASE, SUBSCRIPTION or BILL_PAY.", "bad type")
    if not isinstance(amount, int) or amount <= 0:
        return _refuse(400, "amountCents must be a whole number of cents above zero.", "bad amount")
    if amount > CARD["perPaymentCapCents"]:
        status = "DECLINED"
    elif amount > _threshold():
        status = "PENDING_APPROVAL"
    else:
        status = "APPROVED"
    rec = {
        "id": str(uuid.uuid4()), "cardId": CARD_ID, "type": kind, "status": "PENDING_REVIEW",
        "merchantName": body.get("merchantName"), "merchantUrl": body.get("merchantUrl"),
        "vendorId": body.get("vendorId"), "amountCents": amount, "currency": body.get("currency") or "usd",
        "items": body.get("items"), "reason": body.get("reason"), "category": body.get("category") or "office supplies",
        "invoiceRef": body.get("invoiceRef"), "cadence": body.get("cadence"), "cardHandedOut": False,
        "createdAt": _iso(_now()), "polls": 0,
    }
    if status == "PENDING_APPROVAL":
        rec["status"] = status
        rec["decisionReasons"] = [{"code": "OVER_APPROVAL_THRESHOLD", "action": "REQUIRE_APPROVAL",
                                   "detail": f"Over {_money(_threshold())}: a person approves it."}]
        rec["expiresAt"] = _iso(_now() + timedelta(minutes=30))
    elif status == "DECLINED":
        rec["status"] = status
        rec["declineReason"] = f"Over this card's {_money(CARD['perPaymentCapCents'])} limit per payment."
    else:
        _decide(rec, "APPROVED")
    with _lock:
        _requests[rec["id"]] = rec
    return ok({"request": _public(rec)}, f"{kind} {_money(amount)} -> {rec['status']}")


def _public(rec: dict) -> dict:
    return {k: v for k, v in rec.items() if k != "polls" and v is not None}


def _find(req: Request) -> dict | None:
    return _requests.get(str(req.json().get("id") or ""))


def get_intent(req: Request) -> Reply:
    rec = _find(req)
    if rec is None:
        return _refuse(404, "No such payment request for this key.", "unknown request")
    if rec["status"] == "PENDING_APPROVAL":
        rec["polls"] += 1
        decision = os.environ.get("STUB_CARD_DECISION", "APPROVED").upper()
        if rec["polls"] >= 2 and decision in ("APPROVED", "DECLINED"):
            _decide(rec, decision)
    wait = req.json().get("waitSeconds")
    return ok({"request": _public(rec)}, f"{rec['status']}" + (f" (waitSeconds={wait})" if wait is not None else ""))


def reveal_card(req: Request) -> Reply:
    rec = _find(req)
    if rec is None:
        return _refuse(404, "No such payment request for this key.", "unknown request")
    if rec["status"] != "APPROVED" or rec["type"] == "BILL_PAY":
        return _refuse(409, "There is no approved card for this request.", "no card")
    if rec["cardHandedOut"]:
        return _refuse(410, "The card for this request was already handed out.", "already handed out")
    rec["cardHandedOut"] = True
    return ok({"number": TEST_NUMBER, "cvc": "123", "expMonth": 12, "expYear": 2030, "cardholderName": "Example Co",
               "billingPostalCode": "94105", "limitCents": rec["amountCents"], "merchant": rec.get("merchantName")},
              "card handed out")


def cancel_intent(req: Request) -> Reply:
    rec = _find(req)
    if rec is None:
        return _refuse(404, "No such payment request for this key.", "unknown request")
    if rec["status"] in ("USED", "DECLINED", "EXPIRED", "CANCELED", "FAILED"):
        return _refuse(409, f"This request is {rec['status'].lower()} and can't be canceled.", "can't cancel")
    rec["status"] = "CANCELED"
    return ok({"request": _public(rec)}, "CANCELED")


def vendors(req: Request) -> Reply:
    return ok({"vendors": VENDORS}, f"{len(VENDORS)} vendors")


def propose_vendor(req: Request) -> Reply:
    name = (req.json().get("name") or "").strip()
    if not name:
        return _refuse(400, "name is required.", "no name")
    vendor = {"id": str(uuid.uuid4()), "name": name, "status": "PENDING_DETAILS", "proposedByAgent": True}
    return ok({"vendor": vendor}, "PENDING_DETAILS")


ROUTES = [
    ("POST", r"/clients/cards/cards", list_cards),
    ("POST", r"/clients/cards/balance", balance),
    ("POST", r"/clients/cards/intents", create_intent),
    ("POST", r"/clients/cards/intents/get", get_intent),
    ("POST", r"/clients/cards/intents/card", reveal_card),
    ("POST", r"/clients/cards/intents/cancel", cancel_intent),
    ("POST", r"/clients/cards/vendors", vendors),
    ("POST", r"/clients/cards/vendors/propose", propose_vendor),
]
