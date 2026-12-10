# Copyright 2026 Autessa, Inc.
# SPDX-License-Identifier: Apache-2.0
"""The agent under test: Claude through the Anthropic SDK. Any agent works; ``run`` only needs a function
from a question to an answer (an Autessa agent through autessa-agents, your own HTTP endpoint, a LangGraph graph...)."""
from __future__ import annotations

import anthropic

from pipeline import INSTRUCTIONS

MODEL = "claude-haiku-5-5"
_claude = None


def answer(question: str) -> str:
    global _claude
    _claude = _claude or anthropic.Anthropic()  # reads ANTHROPIC_API_KEY (and ANTHROPIC_BASE_URL in mock mode)
    resp = _claude.messages.create(model=MODEL, max_tokens=400, system=INSTRUCTIONS,
                                   messages=[{"role": "user", "content": question}])
    return "".join(b.text for b in resp.content if b.type == "text")
