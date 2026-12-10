# Copyright 2026 Autessa, Inc.
# SPDX-License-Identifier: Apache-2.0
"""Synthetic questions -> eval cases -> the agent answers -> Autessa grades each answer."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from autessa.synth import to_eval_cases

#: What the agent was told. The grader reads it too, so it judges against the same rules.
INSTRUCTIONS = (
    "You answer questions for a bike shop repair desk. Look repairs up by ticket id, keep replies short, "
    "and never read out payment details."
)

COLUMNS = [
    {"columnName": "question", "columnType": "LONG_TEXT", "columnComment": "What a customer asks the repair desk"},
    {"columnName": "expected_outcome", "columnType": "LONG_TEXT", "columnComment": "What a good answer must do"},
]


@dataclass
class CaseResult:
    question: str
    answer: str
    passed: bool
    rating: str | None = None


def run(synth: Any, evals: Any, answer: Callable[[str], str], rows: int = 6) -> list[CaseResult]:
    # 1. Generate a small dataset: one question and its expected outcome per row.
    generated = synth.generate(
        description="Questions customers ask a bike shop repair desk, each with what a good answer must do",
        columns=COLUMNS,
        row_count=rows,
    )

    # 2. Turn the rows into eval cases.
    cases = to_eval_cases(
        generated.rows or [],
        {"user": "question", "expected_outcome": "expected_outcome"},
        agent_instructions=INSTRUCTIONS,
    )

    # 3. Ask the agent each question, then grade its answer against the expected outcome.
    results = []
    for case in cases:
        question = case["turns"][0]["content"]
        reply = answer(question)
        graded = evals.grade(
            case["agent_instructions"],
            [*case["turns"], {"role": "ASSISTANT", "content": reply}],
            expected_outcome=case.get("expected_outcome"),
        )
        verdict = getattr(graded, "expected_outcome_verdict", None)
        results.append(CaseResult(question, reply, bool(graded.passed), getattr(verdict, "rating", None)))
    return results
