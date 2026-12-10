# Copyright 2026 Autessa, Inc.
# SPDX-License-Identifier: Apache-2.0
"""Write sample.wav: a short, fully synthetic "call" (no real voices).

It is 8 kHz mono 16-bit PCM, about 6 seconds:
  * a 1 s greeting tone,
  * the keypad (DTMF) tones for the test card number 4111 1111 1111 1111,
  * a 1 s closing tone.

    python make_sample.py            # writes sample.wav next to this file
"""

from __future__ import annotations

import math
import struct
import wave
from pathlib import Path

RATE = 8000
DTMF = {
    "1": (697, 1209), "2": (697, 1336), "3": (697, 1477),
    "4": (770, 1209), "5": (770, 1336), "6": (770, 1477),
    "7": (852, 1209), "8": (852, 1336), "9": (852, 1477),
    "0": (941, 1336),
}
TEST_CARD = "4111111111111111"  # a Luhn-valid test number, never a real card


def tone(freqs: tuple[float, ...], seconds: float, volume: float = 0.3) -> list[int]:
    n = int(RATE * seconds)
    return [int(32767 * volume * sum(math.sin(2 * math.pi * f * i / RATE) for f in freqs) / len(freqs)) for i in range(n)]


def silence(seconds: float) -> list[int]:
    return [0] * int(RATE * seconds)


def build() -> list[int]:
    samples = tone((440.0,), 1.0) + silence(0.4)
    for digit in TEST_CARD:
        samples += tone(DTMF[digit], 0.12) + silence(0.08)
    samples += silence(0.4) + tone((660.0,), 1.0)
    return samples


def main() -> None:
    out = Path(__file__).resolve().parent / "sample.wav"
    samples = build()
    with wave.open(str(out), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(struct.pack(f"<{len(samples)}h", *samples))
    print(f"Wrote {out.name}: {len(samples) / RATE:.1f} s, {out.stat().st_size} bytes")


if __name__ == "__main__":
    main()
