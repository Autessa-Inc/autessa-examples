# Copyright 2026 Autessa, Inc.
# SPDX-License-Identifier: Apache-2.0
"""Generate test questions with Autessa's synthetic data, have the agent answer them, and grade each answer
with Autessa's evaluations. Exits 1 when any answer fails, so it can gate a release.

    AUTESSA_API_KEY=... ANTHROPIC_API_KEY=... python synth_to_evals.py
"""
from __future__ import annotations

import sys

from autessa.evals import Evals
from autessa.synth import Synth

from agent import answer
from pipeline import run


def main() -> int:
    results = run(Synth(), Evals(), answer)
    for r in results:
        print(f"{'PASS' if r.passed else 'FAIL'}  {r.question}")
        print(f"      {r.answer[:160]}")
    passed = sum(r.passed for r in results)
    print(f"\ngraded {len(results)} answers: {passed} passed, {len(results) - passed} failed")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
