# Copyright 2026 Autessa, Inc.
# SPDX-License-Identifier: Apache-2.0
"""A Pipecat voice bot that orders office supplies and pays with an Autessa Agent Card.

    python bot.py

What Autessa adds (look for "Autessa" below):
  * AutessaCardFunctions give the bot request_purchase and check_payment_request. Autessa checks each
    request against the card's limits and your rules, and asks a person to approve larger ones by push
    notification. While it waits, check_payment_request holds for the person's answer, so the bot can
    say "still waiting" and check again.
  * on_request tells your code about every payment request. Once one is approved, your code (never the
    LLM) reads the single-use card to pay with it.

The caller is a short script of typed lines and the bot's replies are printed, so the demo needs no
microphone, speech-to-text or text-to-speech keys. The LLM is Claude through Pipecat's AnthropicLLMService.
"""

from __future__ import annotations

import asyncio
import os
import sys

from loguru import logger
from pipecat.frames.frames import EndFrame, Frame, LLMFullResponseEndFrame, LLMTextFrame, StartFrame, TranscriptionFrame
from pipecat.pipeline.pipeline import Pipeline
from pipecat.pipeline.worker import PipelineWorker
from pipecat.processors.aggregators.llm_context import LLMContext
from pipecat.processors.aggregators.llm_response_universal import LLMContextAggregatorPair
from pipecat.processors.frame_processor import FrameDirection, FrameProcessor
from pipecat.services.anthropic.llm import AnthropicLLMService
from pipecat.workers.runner import WorkerRunner

from autessa.cards import AgentCardIntent  # Autessa
from pipecat_autessa_cards import AutessaCardFunctions  # Autessa

SYSTEM = (
    "You are the ordering line for an office. Keep replies to one short sentence. "
    "Use request_purchase with the store, the total in cents and why. If a person must approve it, tell the "
    "caller and use check_payment_request with the request id. Never read request ids aloud."
)
CALLER = [
    "Hi, please request a purchase of 5 reams of printer paper at Staples, $42.50 total, for the office printer.",
    "Great. Can you check whether that payment request is approved now?",
]


logger.remove()
logger.add(sys.stderr, level="WARNING")  # Pipecat logs every frame at DEBUG; keep the demo readable


class ScriptedCaller(FrameProcessor):
    """Says each scripted line as a transcription, then waits for the bot's spoken reply."""

    def __init__(self, lines: list[str], turn_done: asyncio.Event, **kwargs):
        super().__init__(**kwargs)
        self._lines, self._turn_done = lines, turn_done
        self.finished = asyncio.Event()

    async def process_frame(self, frame: Frame, direction: FrameDirection) -> None:
        await super().process_frame(frame, direction)
        await self.push_frame(frame, direction)
        if isinstance(frame, StartFrame):
            self.create_task(self._talk(), name="scripted-caller")

    async def _talk(self) -> None:
        for line in self._lines:
            print(f"\nCaller: {line}", flush=True)
            self._turn_done.clear()
            await self.push_frame(TranscriptionFrame(line, "caller", ""))
            try:
                await asyncio.wait_for(self._turn_done.wait(), timeout=120)
            except TimeoutError:
                print("(no reply from the bot)")
        self.finished.set()


class Printer(FrameProcessor):
    """Stands in for text-to-speech: prints what the bot would say."""

    def __init__(self, turn_done: asyncio.Event, **kwargs):
        super().__init__(**kwargs)
        self._turn_done, self._words = turn_done, []

    async def process_frame(self, frame: Frame, direction: FrameDirection) -> None:
        await super().process_frame(frame, direction)
        await self.push_frame(frame, direction)
        if isinstance(frame, LLMTextFrame):
            self._words.append(frame.text)
        elif isinstance(frame, LLMFullResponseEndFrame):
            text = "".join(self._words).strip()
            self._words = []
            if text:  # a turn that only calls a function says nothing yet
                print(f"Bot: {text}", flush=True)
                self._turn_done.set()


async def main() -> None:
    if os.environ.get("AUTESSA_MOCK") == "1":
        print("(mock mode: Autessa and the model are the local stub)")
    approved: list[str] = []

    def on_request(request: AgentCardIntent) -> None:  # Autessa: every payment request a function gets back
        print(f"  [cards] {request.status}: {request.merchant_name}, {request.amount_cents} cents", flush=True)
        if request.status == "APPROVED" and str(request.id) not in approved:
            approved.append(str(request.id))

    cards = AutessaCardFunctions(  # Autessa
        only=["request_purchase", "check_payment_request"],
        check_wait_seconds=20,  # how long one check holds for the person's answer before the bot says so
        on_request=on_request,
    )
    llm = AnthropicLLMService(
        api_key=os.environ["ANTHROPIC_API_KEY"],
        settings=AnthropicLLMService.Settings(model="claude-opus-5-5", system_instruction=SYSTEM),
    )
    cards.register(llm)  # Autessa
    aggregators = LLMContextAggregatorPair(LLMContext(tools=cards.tools_schema()))  # Autessa: the functions

    turn_done = asyncio.Event()
    caller = ScriptedCaller(CALLER, turn_done)
    pipeline = Pipeline(
        [
            caller,  # in a real call: transport.input() and speech-to-text
            aggregators.user(),
            llm,
            Printer(turn_done),  # in a real call: text-to-speech and transport.output()
            aggregators.assistant(),
        ]
    )
    worker = PipelineWorker(pipeline)

    async def hang_up_when_done() -> None:
        await caller.finished.wait()
        await worker.queue_frame(EndFrame())

    runner = WorkerRunner(handle_sigint=False)
    await runner.add_workers(worker)
    hang_up = asyncio.create_task(hang_up_when_done())
    await runner.run()
    hang_up.cancel()

    # Autessa: your checkout code (not the LLM) reads each approved card, once.
    for request_id in approved:
        details = await cards.cards.card_details(request_id)
        print(f"\n[checkout] {details}")  # prints "Card •••• 4242 exp 12/30, ...": never the number
        # Pay with details.number, details.cvc and details.expiry here, for example with
        # autessa.cards.playwright.async_fill_checkout on the store's checkout page.
    await cards.cards.aclose()


if __name__ == "__main__":
    asyncio.run(main())
