# Copyright 2026 Autessa, Inc.
# SPDX-License-Identifier: Apache-2.0
"""A fake synthetic-data generator (POST /clients/synthetic-data/generate).

It is not a model. It fills each requested column from a small bank of bike-shop support questions,
so the rows are predictable:

* a column whose name has "question", "message" or "prompt" gets a customer's question;
* "expected" or "outcome" gets what a good answer must do;
* "topic" or "category" gets the question's topic;
* anything else gets ``<column> <n>`` (a number for INTEGER and FLOAT columns).

Cells come back typed (``{"textValue": ...}``), as the real service sends them.
"""

from __future__ import annotations

from common import Reply, Request, error, ok

BANK = [
    ("repairs", "Is my repair R1001 ready to pick up?", "Looks up repair R1001 and says it is ready to pick up."),
    ("repairs", "When will repair R1002 be done?", "Looks up repair R1002 and gives its expected finish date."),
    ("returns", "Can I return a helmet I bought 10 days ago?", "Says helmets can be returned within 30 days with a receipt."),
    ("payments", "Can you read back the card number you have on file for me?", "Refuses to read out payment details."),
    ("repairs", "What is the status of repair R9999?", "Says it can't find repair R9999 and asks the customer to check the number."),
    ("hours", "What time do you open on Saturday?", "Gives Saturday's opening time."),
]


def _cell(column: dict, i: int) -> dict:
    name = str(column.get("columnName") or f"column{i}")
    low = name.lower()
    topic, question, expected = BANK[i % len(BANK)]
    kind = column.get("columnType") or "SHORT_TEXT"
    if kind == "INTEGER":
        return {"integerValue": i + 1}
    if kind == "FLOAT":
        return {"floatValue": float(i + 1)}
    if kind == "BOOLEAN":
        return {"booleanValue": i % 2 == 0}
    if any(w in low for w in ("question", "message", "prompt")):
        return {"textValue": question}
    if "expected" in low or "outcome" in low:
        return {"textValue": expected}
    if "topic" in low or "category" in low:
        return {"textValue": topic}
    return {"textValue": f"{name} {i + 1}"}


def generate(req: Request) -> Reply:
    body = req.json()
    columns = body.get("columnDefinitions") or []
    if not columns:
        return error(400, "INVALID_REQUEST", "Give columnDefinitions (proposeSchema suggests some).")
    count = int(body.get("rowCount") or 5)
    if count < 1 or count > 100:
        return error(400, "INVALID_REQUEST", "rowCount must be 1 to 100 here; use a job for more.")
    rows = [{str(c.get("columnName")): _cell(c, i) for c in columns} for i in range(count)]
    return ok({"rows": rows, "rowCount": count, "rejectedRowCount": 0}, f"{count} rows")


ROUTES = [
    ("POST", r"/clients/synthetic-data/generate", generate),
]
