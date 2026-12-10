# Copyright 2026 Autessa, Inc.
# SPDX-License-Identifier: Apache-2.0
"""Fake SecurePass: chunked items, one-shot file redaction, jobs and evidence.

The stub can't transcribe, so it pretends the middle third of every recording held a card number
(plus one span per PHI type you asked for). The "redacted" audio it serves back really is silenced
over those spans, so you can listen to the result.

* finalize checks `totalChunks` per channel (`{"0": n, "1": m}`, or a bare number for channel 0) and
  answers 422 MISSING_CHUNKS with `missing: [{channel, seq}]` when chunks are absent. Otherwise it
  answers 202 QUEUED at once, and a repeat call answers the status it finds. Reading the item then
  shows QUEUED, ASSEMBLING, TRANSCRIBING and the result, like the real worker.
* STUB_ASSEMBLY=failed ends a finalized item FAILED with `errorCode` and `error`.
* STUB_ASSEMBLY=expired ends it EXPIRED (`errorCode: ABANDONED`), as if it was never finalized in time.
* STUB_DROP_CHUNK="<channel>:<seq>" acknowledges that chunk's first upload but drops it, so you can see
  a library re-send it after the 422.
* STUB_BUDGET=exhausted answers 402 BUDGET_EXCEEDED (the account is out of credit) on redact, jobs and finalize.
"""

from __future__ import annotations

import io
import json
import os
import threading
import wave
from datetime import datetime, timezone

from common import Reply, Request, error, new_id, ok

_dropped: set[tuple[int, int]] = set()
_RUNNING = ("QUEUED", "ASSEMBLING", "TRANSCRIBING")
_CHUNKED_ONLY = ("RECEIVING", "QUEUED", "ASSEMBLING")


def _redact_error(status: int, code: str, message: str, **extra) -> Reply:
    """Call redaction's own error shape: {errorCode, errorMessage, ...}."""
    return Reply(status=status, body={"errorCode": code, "errorMessage": message, **extra}, note=code)


def _over_budget() -> Reply | None:
    if os.environ.get("STUB_BUDGET", "").lower() == "exhausted":
        return _redact_error(402, "BUDGET_EXCEEDED", "The company's AI budget is used up.")
    return None


def _drop_once(channel: int, seq: int) -> bool:
    spec = os.environ.get("STUB_DROP_CHUNK", "")
    if not spec or ":" not in spec:
        return False
    try:
        want = tuple(int(x) for x in spec.split(":", 1))
    except ValueError:
        return False
    with _lock:
        if want == (channel, seq) and want not in _dropped:
            _dropped.add(want)
            return True
    return False

_items: dict[str, dict] = {}
_lock = threading.Lock()

PHI_TYPES = {
    "MRN", "HEALTH_PLAN_ID", "HEALTH_PLAN_GROUP", "MEDICARE_MBI", "MEDICAID_ID", "RX_NUMBER", "CLAIM_NUMBER",
    "MEDICATION", "MEDICAL_CONDITION", "PROVIDER_NAME", "DATE_OF_SERVICE",
}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _pcm_of(item: dict) -> tuple[bytes, int, int]:
    """(pcm16 bytes, sample rate, channels) assembled from the item's chunks or file."""
    fmt = item["format"]
    raw = item.get("file")
    if raw is None:
        per_channel = []
        for ch in sorted(item["chunks"]):
            per_channel.append(b"".join(item["chunks"][ch][s] for s in sorted(item["chunks"][ch])))
        raw = per_channel[0] if per_channel else b""
        if fmt == "wav" and raw[:4] != b"RIFF":
            fmt = "pcm16"
    if fmt == "wav" or raw[:4] == b"RIFF":
        try:
            with wave.open(io.BytesIO(raw)) as w:
                return w.readframes(w.getnframes()), w.getframerate(), w.getnchannels()
        except (wave.Error, EOFError):
            return raw, item["sampleRateHz"], 1
    if fmt == "mulaw":
        return _mulaw_to_pcm(raw), item["sampleRateHz"], 1
    return raw, item["sampleRateHz"], 1


def _mulaw_to_pcm(data: bytes) -> bytes:
    out = bytearray()
    for b in data:
        b = ~b & 0xFF
        sign, exp, mant = b & 0x80, (b >> 4) & 0x07, b & 0x0F
        sample = ((mant << 3) + 0x84) << exp
        sample -= 0x84
        sample = -sample if sign else sample
        out += int(max(-32768, min(32767, sample))).to_bytes(2, "little", signed=True)
    return bytes(out)


def _complete(item: dict, base_url: str) -> None:
    pcm, rate, channels = _pcm_of(item)
    frame = 2 * channels
    frames = len(pcm) // frame if frame else 0
    duration_ms = int(frames * 1000 / rate) if rate else 0
    start, end = duration_ms // 3, (2 * duration_ms) // 3
    wanted = item.get("types") or []
    # A card span unless the request named only other types (for example health data).
    redactions = [{"type": "CARD_NUMBER", "startMs": start, "endMs": end, "channel": 0}] if not wanted or "CARD_NUMBER" in wanted else []
    asked = [t for t in (item.get("types") or []) if t in PHI_TYPES]
    step = max(1, (end - start) // max(1, len(asked) or 1))
    for i, t in enumerate(asked):
        redactions.append({"type": t, "startMs": start + i * step, "endMs": min(end, start + (i + 1) * step), "channel": 0})
    a, b = int(start * rate / 1000) * frame, int(end * rate / 1000) * frame
    silenced = pcm[:a] + bytes(max(0, b - a)) + pcm[b:]
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(2)
        w.setframerate(rate or 8000)
        w.writeframes(silenced)
    item["redactedWav"] = buf.getvalue()
    words = [{"w": "my"}, {"w": "card"}, {"w": "is"}, {"w": "[CARD_NUMBER]"}]
    words += [{"w": f"[{t}]"} for t in asked]
    item["transcript"] = {"words": words, "text": " ".join(w["w"] for w in words)}
    item.update({
        "status": "COMPLETED",
        "durationSeconds": round(duration_ms / 1000, 2),
        "channels": item.get("channels") or channels,
        "redactions": redactions,
        "redactedAudioUrl": f"{base_url}/_stub/files/{item['itemId']}/redacted.wav",
        "transcriptUrl": f"{base_url}/_stub/files/{item['itemId']}/transcript.json",
        "completedAt": _now(),
        "review": None,
    })


def _public(item: dict) -> dict:
    keys = ("itemId", "jobId", "externalId", "status", "durationSeconds", "channels", "transcriptUrl",
            "redactedAudioUrl", "redactions", "createdAt", "completedAt", "review", "errorCode", "errorMessage", "error")
    out = {k: item.get(k) for k in keys if k in item}
    if item["status"] in _CHUNKED_ONLY:  # the pipeline doesn't have the item yet
        out["format"] = item.get("format")
    return out


def create_item(req: Request) -> Reply:
    body = req.json()
    item = {
        "itemId": new_id("itm"), "jobId": new_id("job"), "status": "RECEIVING", "createdAt": _now(),
        "format": body.get("format") or "pcm16", "sampleRateHz": int(body.get("sampleRateHz") or 8000),
        "channels": int(body.get("channels") or 1), "externalId": body.get("externalId"),
        "language": body.get("language"), "types": _types_of(body), "chunks": {},
    }
    with _lock:
        _items[item["itemId"]] = item
    types = _types_note(body) + (f" language={item['language']}" if item["language"] else "")
    return ok({"itemId": item["itemId"], "status": "RECEIVING"}, f"{item['format']} {item['sampleRateHz']}Hz x{item['channels']}{types}")


def put_chunk(req: Request) -> Reply:
    item = _items.get(req.params["item"])
    if not item:
        return error(404, "NOT_FOUND", "No such item.")
    if item["status"] != "RECEIVING":
        return _redact_error(409, "ALREADY_FINALIZED", "This item is already finalized.")
    if len(req.body) > 5 * 1024 * 1024:
        return error(413, "TOO_LARGE", "A chunk is at most 5 MB.")
    seq, channel = int(req.params["seq"]), int(req.q("channel", "0") or 0)
    if _drop_once(channel, seq):
        return ok({"itemId": item["itemId"], "seq": seq, "channel": channel, "bytes": len(req.body)}, f"seq={seq} ch={channel} DROPPED (STUB_DROP_CHUNK)")
    item["chunks"].setdefault(channel, {})[seq] = req.body
    return ok({"itemId": item["itemId"], "seq": seq, "channel": channel, "bytes": len(req.body)}, f"seq={seq} ch={channel} {len(req.body)}B")


def finalize(req: Request) -> Reply:
    item = _items.get(req.params["item"])
    if not item:
        return error(404, "NOT_FOUND", "No such item.")
    if item["status"] != "RECEIVING":
        return ok({"itemId": item["itemId"], "status": item["status"]}, f"repeat: {item['status']}", status=202)
    budget = _over_budget()
    if budget:
        return budget
    total = req.json().get("totalChunks")
    if isinstance(total, bool) or (total is not None and not isinstance(total, (int, dict))):
        return _redact_error(400, "INVALID_REQUEST", "totalChunks is a number or {\"<channel>\": count}.")
    expected: dict[int, int] = {}
    if isinstance(total, int):
        expected[0] = total
    elif isinstance(total, dict):
        expected = {int(k): int(v) for k, v in total.items()}
    channels = set(item["chunks"]) | set(expected)
    missing = []
    for channel in sorted(channels):
        chunks = item["chunks"].get(channel, {})
        upto = expected.get(channel, (max(chunks) + 1) if chunks else 0)
        missing += [{"channel": channel, "seq": s} for s in range(upto) if s not in chunks]
    if missing:
        by_channel: dict[str, list[int]] = {}
        for m in missing:
            by_channel.setdefault(str(m["channel"]), []).append(m["seq"])
        listed = ", ".join(f"ch{m['channel']}#{m['seq']}" for m in missing)
        reply = _redact_error(422, "MISSING_CHUNKS", f"Chunks are missing: {listed}.", missing=missing,
                              missingByChannel=by_channel, missingSeqs=sorted({m["seq"] for m in missing}))
        reply.note = f"MISSING_CHUNKS {listed}"
        return reply
    item["status"] = "QUEUED"
    item["polls"] = 0
    counts = {str(ch): len(c) for ch, c in sorted(item["chunks"].items())}
    sent = f" totalChunks={total}" if total is not None else ""
    return ok({"itemId": item["itemId"], "status": "QUEUED"}, f"{counts}{sent}", status=202)


def get_item(req: Request) -> Reply:
    item = _items.get(req.params["item"])
    if not item:
        return error(404, "NOT_FOUND", "No such item.")
    if item["status"] in _RUNNING:
        item["polls"] = item.get("polls", 0) + 1
        _advance(item, req.base_url)
    return ok(_public(item), item["status"])


def _advance(item: dict, base_url: str) -> None:
    """One step per read. A chunked item is joined first; a file goes straight to transcription."""
    outcome = os.environ.get("STUB_ASSEMBLY", "")
    if item["status"] == "QUEUED" and "chunks" in item and item["chunks"]:
        item["status"] = "ASSEMBLING"
    elif item["status"] == "ASSEMBLING" and outcome == "failed":
        item.update(status="FAILED", errorCode="ASSEMBLY_FAILED", error="The chunks could not be joined. Upload the recording again.")
    elif item["status"] == "ASSEMBLING" and outcome == "expired":
        item.update(status="EXPIRED", errorCode="ABANDONED", error="This upload was never finished, so its chunks were deleted.")
    elif item["status"] in ("QUEUED", "ASSEMBLING"):
        item["status"] = "TRANSCRIBING"
    else:
        _complete(item, base_url)


def _types_of(body: dict) -> list:
    """The wire field is types; redact is the older alias, still accepted."""
    return body.get("types") or body.get("redact") or []


def _types_note(body: dict) -> str:
    """For the stub's log: the types asked for, and whether the client sent the deprecated redact field."""
    if body.get("types"):
        return f" types={body['types']}"
    if body.get("redact"):
        return f" types={body['redact']} (sent as the deprecated redact field)"
    return ""


def _multipart_options(req: Request) -> dict:
    """The JSON options part of a multipart upload (the libraries send types there)."""
    ctype = req.headers.get("content-type", "")
    if "boundary=" not in ctype:
        return {}
    boundary = ctype.split("boundary=", 1)[1].strip().strip('"').encode()
    for part in req.body.split(b"--" + boundary):
        head, _, value = part.partition(b"\r\n\r\n")
        if b'name="options"' in head and b"filename=" not in head:
            try:
                parsed = json.loads(value.strip().decode("utf-8"))
            except ValueError:
                return {}
            return parsed if isinstance(parsed, dict) else {}
    return {}


def _multipart_file(req: Request) -> bytes | None:
    ctype = req.headers.get("content-type", "")
    if "multipart/form-data" not in ctype or "boundary=" not in ctype:
        return None
    boundary = ctype.split("boundary=", 1)[1].strip().strip('"').encode()
    for part in req.body.split(b"--" + boundary):
        if b"\r\n\r\n" in part and b"filename=" in part.split(b"\r\n\r\n", 1)[0]:
            data = part.split(b"\r\n\r\n", 1)[1]
            return data[:-2] if data.endswith(b"\r\n") else data
    return None


def redact_now(req: Request) -> Reply:
    """POST /clients/call-redaction/redact: multipart file upload, or JSON {audioUrl|uploadId}."""
    budget = _over_budget()
    if budget:
        return budget
    data = _multipart_file(req)
    body = _multipart_options(req) if data is not None else req.json()
    item = {
        "itemId": new_id("itm"), "jobId": new_id("job"), "status": "QUEUED", "createdAt": _now(),
        "format": "wav", "sampleRateHz": 8000, "channels": 1, "externalId": body.get("externalId"),
        "types": _types_of(body), "chunks": {},
        "file": data if data is not None else _silence_wav(3),
    }
    with _lock:
        _items[item["itemId"]] = item
    _complete(item, req.base_url)
    src = f"file {len(data)}B" if data is not None else "url"
    return ok(_public(item), f"{src}{_types_note(body)} -> COMPLETED")


def _silence_wav(seconds: int) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(8000)
        w.writeframes(bytes(8000 * 2 * seconds))
    return buf.getvalue()


def evidence(req: Request) -> Reply:
    item = _items.get(req.params["item"])
    if not item:
        return error(404, "NOT_FOUND", "No such item.")
    by_type: dict[str, int] = {}
    for r in item.get("redactions") or []:
        by_type[r["type"]] = by_type.get(r["type"], 0) + 1
    return ok({
        "itemId": item["itemId"],
        "redactions": [{"type": r["type"], "startMs": r["startMs"], "endMs": r["endMs"], "channel": r.get("channel")} for r in item.get("redactions") or []],
        "countsByType": by_type,
        "verification": {"passed": True, "method": "RETRANSCRIBE", "remainingProtectedDigits": 0},
        "versions": {"model": "stub-1", "rules": "stub-1"},
        "generatedAt": _now(),
        "pdfUrl": f"{req.base_url}/_stub/files/{item['itemId']}/evidence.pdf",
        "signature": "hmac-sha256:stub-signature-not-valid",
    }, "evidence")


def file(req: Request) -> Reply:
    item = _items.get(req.params["item"])
    if not item:
        return error(404, "NOT_FOUND", "No such item.")
    name = req.params["name"]
    if name == "redacted.wav":
        return Reply(200, item.get("redactedWav", b""), content_type="audio/wav")
    if name == "transcript.json":
        return ok(item.get("transcript", {}))
    return Reply(200, b"%PDF-1.4\n% stub evidence report\n", content_type="application/pdf")


def submit_job(req: Request) -> Reply:
    budget = _over_budget()
    if budget:
        return budget
    body = req.json()
    return ok({"jobId": new_id("job"), "itemCount": len(body.get("items") or body.get("audioUrls") or [])}, status=202)


ROUTES = [
    ("POST", r"/clients/call-redaction/items", create_item),
    ("PUT", r"/clients/call-redaction/items/(?P<item>[^/]+)/chunks/(?P<seq>\d+)", put_chunk),
    ("POST", r"/clients/call-redaction/items/(?P<item>[^/]+)/finalize", finalize),
    ("GET", r"/clients/call-redaction/items/(?P<item>[^/]+)/evidence", evidence),
    ("GET", r"/clients/call-redaction/items/(?P<item>[^/]+)", get_item),
    ("POST", r"/clients/call-redaction/redact", redact_now),
    ("POST", r"/clients/call-redaction/jobs", submit_job),
    ("GET", r"/_stub/files/(?P<item>[^/]+)/(?P<name>[^/]+)", file),
]
