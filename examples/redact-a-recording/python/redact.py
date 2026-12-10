# Copyright 2026 Autessa, Inc.
# SPDX-License-Identifier: Apache-2.0
"""Redact card numbers from a recording with SecurePass, then save the redacted audio."""

import sys
import urllib.request
from pathlib import Path

from autessa.redact import Redact

recording = sys.argv[1] if len(sys.argv) > 1 else str(Path(__file__).resolve().parents[1] / "sample.wav")

item = Redact().redact_file(recording, types=["CARD_NUMBER"])  # reads AUTESSA_API_KEY

print("status:", item.status)
for span in item.redactions or []:
    print(f"redacted {span.type} from {span.start_ms} ms to {span.end_ms} ms")

out = Path("redacted.wav")
with urllib.request.urlopen(item.redacted_audio_url) as resp:  # a short-lived download link
    out.write_bytes(resp.read())
print("saved", out, out.stat().st_size, "bytes")
