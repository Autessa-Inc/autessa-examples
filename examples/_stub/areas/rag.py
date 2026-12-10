# Copyright 2026 Autessa, Inc.
# SPDX-License-Identifier: Apache-2.0
"""Fake AutessaDB search and Drive: a few synthetic help-center documents."""

from __future__ import annotations

from common import Reply, Request, ok

#: Synthetic documents in a pretend Drive folder.
DOCS = [
    {
        "nodeId": "101", "path": "/Support/Policies/refunds.md", "page": 1,
        "text": "Refunds: orders can be refunded within 30 days of delivery. Refunds over $100 need a manager's approval. "
                "Refunds go back to the original payment method within 5-7 business days.",
    },
    {
        "nodeId": "102", "path": "/Support/Policies/shipping.md", "page": 1,
        "text": "Shipping: standard shipping takes 3-5 business days. Express shipping takes 1-2 business days.",
    },
    {
        "nodeId": "103", "path": "/Support/Policies/accounts.md", "page": 1,
        "text": "Accounts: customers can reset their password from Settings > Security. Support never asks for a full card number.",
    },
]

ROWS = [
    {"recordId": 1, "answer": "Wire transfers sent before 3 pm ET arrive the same business day.", "topic": "transfers"},
    {"recordId": 2, "answer": "Overdraft fees are waived when the balance is restored within 24 hours.", "topic": "fees"},
    {"recordId": 3, "answer": "Debit cards can be frozen instantly from the mobile app.", "topic": "cards"},
]


def _score(query: str, text: str) -> float:
    words = {w.strip(".,?!:").lower() for w in (query or "").split() if len(w) > 2}
    if not words:
        return 0.1
    hits = sum(1 for w in words if w in text.lower())
    return round(0.2 + 0.8 * hits / len(words), 3)


def drive_hits(query: str, top_k: int = 3, folder: str | None = None) -> list[dict]:
    docs = [d for d in DOCS if not folder or d["path"].startswith(folder.rstrip("/") + "/") or folder in ("/", "")]
    ranked = sorted(docs, key=lambda d: _score(query, d["text"]), reverse=True)[: top_k or 3]
    return [{"nodeId": d["nodeId"], "path": d["path"], "page": d["page"], "score": _score(query, d["text"]),
             "snippet": d["text"], "source": "semantic"} for d in ranked]


def drive_search(req: Request) -> Reply:
    body = req.json()
    query = body.get("query") or body.get("q") or ""
    folder = body.get("folder") or body.get("path") or body.get("folderPath")
    hits = drive_hits(query, int(body.get("topK") or body.get("limit") or 3), folder)
    return ok({"results": hits}, f"'{query}' -> {len(hits)} hits")


def drive_read(req: Request) -> Reply:
    body = req.json()
    target = body.get("path") or body.get("nodeId")
    doc = next((d for d in DOCS if target in (d["path"], d["nodeId"])), DOCS[0])
    return ok({"text": doc["text"], "totalPages": 1, "path": doc["path"]}, doc["path"])


def drive_find(req: Request) -> Reply:
    return ok({"items": [{"nodeId": d["nodeId"], "path": d["path"], "name": d["path"].rsplit("/", 1)[1]} for d in DOCS], "hasMore": False})


def drive_grep(req: Request) -> Reply:
    pattern = (req.json().get("pattern") or "").lower()
    matches = [{"path": d["path"], "line": 1, "text": d["text"]} for d in DOCS if pattern and pattern in d["text"].lower()]
    return ok({"matches": matches})


def table_search(req: Request) -> Reply:
    body = req.json()
    query = body.get("query") or ""
    ranked = sorted(ROWS, key=lambda r: _score(query, r["answer"]), reverse=True)[: int(body.get("topK") or body.get("limit") or 3)]
    results = [{
        "recordId": r["recordId"], "score": _score(query, r["answer"]), "rank": i + 1,
        "rowData": {"answer": {"columnType": "LONG_TEXT", "textValue": r["answer"]},
                    "topic": {"columnType": "SHORT_TEXT", "textValue": r["topic"]}},
    } for i, r in enumerate(ranked)]
    return ok({"results": results}, f"'{query}' -> {len(results)} rows")


ROUTES = [
    ("POST", r"/clients/autessadb-drive/search", drive_search),
    ("POST", r"/clients/autessadb-drive/read", drive_read),
    ("POST", r"/clients/autessadb-drive/find", drive_find),
    ("POST", r"/clients/autessadb-drive/grep", drive_grep),
    ("POST", r"/clients/autessadb/search", table_search),
]
