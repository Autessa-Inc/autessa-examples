# Copyright 2026 Autessa, Inc.
# SPDX-License-Identifier: Apache-2.0
"""A Pipecat payment line, played from a recorded call, with Autessa features attached.

    python make_wav.py    # once: writes caller.wav + caller.transcript.json (synthetic)
    python bot.py

What Autessa adds (look for "Autessa" below):
  * AutessaFirewallProcessor checks what the caller says and what the bot is about to say.
  * AutessaRedactionProcessor records both sides, uploads the audio in chunks during the call, and
    when the call ends SecurePass redacts the card number from the FULL recording.

The caller is a WAV file, so no phone line is needed. Speech-to-text is replaced by the WAV's
transcript file and text-to-speech by soft tones, so the demo needs no speech keys. The LLM is
Claude through Pipecat's AnthropicLLMService. For a real phone call, see phone_server.py.
"""

from __future__ import annotations

import asyncio
import json
import os
import uuid
import wave
from pathlib import Path

import httpx
from pipecat.frames.frames import (
    EndFrame,
    Frame,
    InputAudioRawFrame,
    LLMFullResponseEndFrame,
    LLMTextFrame,
    OutputAudioRawFrame,
    StartFrame,
    TranscriptionFrame,
    TTSSpeakFrame,
)
from pipecat.pipeline.pipeline import Pipeline
from pipecat.pipeline.worker import PipelineParams, PipelineWorker
from pipecat.processors.aggregators.llm_context import LLMContext
from pipecat.processors.aggregators.llm_response_universal import LLMContextAggregatorPair
from pipecat.processors.frame_processor import FrameDirection, FrameProcessor
from pipecat.services.anthropic.llm import AnthropicLLMService
from pipecat.workers.runner import WorkerRunner

from pipecat_autessa_firewall import AutessaFirewallProcessor  # Autessa
from pipecat_autessa_redact import AutessaRedactionProcessor, AutessaRedactionResult  # Autessa

HERE = Path(__file__).resolve().parent
RATE = 8000
SYSTEM = (
    "You are the voice payment line for a city water utility. Help the caller pay their bill. "
    "Keep replies to one short sentence. Never repeat a card number back."
)


class RecordedCaller(FrameProcessor):
    """Plays caller.wav into the pipeline as caller audio, with each line's transcript after it."""

    def __init__(self, wav: Path, transcript: Path, turn_done: asyncio.Event, **kwargs):
        super().__init__(**kwargs)
        self._wav, self._turns, self._turn_done = wav, json.loads(transcript.read_text("utf-8")), turn_done
        self.finished = asyncio.Event()

    async def process_frame(self, frame: Frame, direction: FrameDirection) -> None:
        await super().process_frame(frame, direction)
        await self.push_frame(frame, direction)
        if isinstance(frame, StartFrame):
            self.create_task(self._play(), name="recorded-caller")

    async def _play(self) -> None:
        with wave.open(str(self._wav)) as w:
            rate, pcm = w.getframerate(), w.readframes(w.getnframes())
        step = rate * 2 // 50  # 20 ms of 16-bit mono
        pos = 0
        for turn in self._turns:
            end = int(turn["endSec"] * rate) * 2
            while pos < end:
                await self.push_frame(InputAudioRawFrame(audio=pcm[pos : pos + step], sample_rate=rate, num_channels=1))
                pos += step
                await asyncio.sleep(0.02)  # real time, like a live call
            print(f"\nCaller: {turn['text']}", flush=True)
            self._turn_done.clear()
            await self.push_frame(TranscriptionFrame(turn["text"], "caller", ""))
            try:
                await asyncio.wait_for(self._turn_done.wait(), timeout=60)
            except TimeoutError:
                print("(no reply from the bot)")
        self.finished.set()  # the caller hung up


class ToneSpeaker(FrameProcessor):
    """Stands in for text-to-speech: prints the bot's words and sends a soft tone as its audio."""

    def __init__(self, turn_done: asyncio.Event, **kwargs):
        super().__init__(**kwargs)
        self._turn_done, self._words = turn_done, []

    async def process_frame(self, frame: Frame, direction: FrameDirection) -> None:
        await super().process_frame(frame, direction)
        await self.push_frame(frame, direction)
        if isinstance(frame, LLMTextFrame):
            self._words.append(frame.text)
        elif isinstance(frame, LLMFullResponseEndFrame):
            await self._speak("".join(self._words))
            self._words = []
        elif isinstance(frame, TTSSpeakFrame):
            await self._speak(frame.text)

    async def _speak(self, text: str) -> None:
        if not text.strip():
            return
        print(f"Bot: {text.strip()}", flush=True)
        seconds = min(3.0, 0.06 * len(text.split()) + 0.4)
        samples = int(RATE * seconds)
        audio = b"".join(int(1500 * ((i // 20) % 2 * 2 - 1)).to_bytes(2, "little", signed=True) for i in range(samples))
        await self.push_frame(OutputAudioRawFrame(audio=audio, sample_rate=RATE, num_channels=1))
        self._turn_done.set()


def build_autessa(session_id: str, caller_id: str | None):
    """The Autessa processors: two firewall checks and the recorder.

    session_id: one per call, made by the server (never chosen by the caller, never a fixed one).
    caller_id: your id for the caller (subject_id), so checks that follow a person work across their calls.
    """
    policy = os.environ.get("AUTESSA_POLICY") or None  # a named firewall policy; None = the company default
    check_caller = AutessaFirewallProcessor(session_id=session_id, subject_id=caller_id, check="input",
                                            policy_name=policy)  # Autessa
    check_bot = AutessaFirewallProcessor(session_id=session_id, subject_id=caller_id, check="output",
                                         policy_name=policy)  # Autessa
    recorder = AutessaRedactionProcessor(  # Autessa
        external_id=session_id,
        types=["CARD_NUMBER", "CARD_EXPIRY", "CARD_CVV"],
        sample_rate=RATE,
        chunk_seconds=4,  # upload every 4 s of audio (default 10)
        wait=True,  # hold the end of the call until redaction finishes, so the demo can print it
        on_result=show_redaction,
    )
    for check in (check_caller, check_bot):

        @check.event_handler("on_result")
        async def on_result(processor, phase, result):
            reasons = f" {result.reasons}" if result.reasons else ""
            print(f"  [firewall] {phase} -> {result.action}{reasons}", flush=True)

    return check_caller, check_bot, recorder


async def show_redaction(result: AutessaRedactionResult) -> None:
    print(f"\n[securepass] {result.status}  item {result.item_id}")
    for span in result.spans:
        print(f"  redacted {span['type']} from {span['startMs']} ms to {span['endMs']} ms (channel {span.get('channel')})")
    if result.redacted_audio_url:
        out = HERE / "output" / "redacted.wav"
        out.parent.mkdir(exist_ok=True)
        async with httpx.AsyncClient() as client:
            out.write_bytes((await client.get(result.redacted_audio_url)).content)
        print(f"  saved the redacted call to {out.relative_to(HERE)}")


async def main() -> None:
    if os.environ.get("AUTESSA_MOCK") == "1":
        print("(mock mode: Autessa and the model are the local stub)")
    session_id = f"payment-call-{uuid.uuid4()}"  # Autessa: a new id for each call, never a fixed one
    turn_done = asyncio.Event()
    caller = RecordedCaller(HERE / "caller.wav", HERE / "caller.transcript.json", turn_done)
    llm = AnthropicLLMService(
        api_key=os.environ["ANTHROPIC_API_KEY"],
        settings=AnthropicLLMService.Settings(model="claude-opus-5-5", system_instruction=SYSTEM),
    )
    aggregators = LLMContextAggregatorPair(LLMContext())
    speaker = ToneSpeaker(turn_done)
    check_caller, check_bot, recorder = build_autessa(session_id, caller_id="caller-demo")  # the one caller in caller.wav

    pipeline = Pipeline(
        [
            caller,  # in a real call: transport.input() and speech-to-text
            check_caller,  # Autessa: checks what the caller said, before the LLM sees it
            aggregators.user(),
            llm,
            check_bot,  # Autessa: checks the bot's reply, before it is spoken
            speaker,  # in a real call: text-to-speech and transport.output()
            recorder,  # Autessa: records both sides; redacts the full call when it ends
            aggregators.assistant(),
        ]
    )
    worker = PipelineWorker(pipeline, params=PipelineParams(audio_in_sample_rate=RATE, audio_out_sample_rate=RATE))

    async def hang_up_when_done() -> None:
        await caller.finished.wait()
        await worker.queue_frame(EndFrame())  # ends the call: the recorder finalizes and redacts

    runner = WorkerRunner(handle_sigint=False)
    await runner.add_workers(worker)
    hang_up = asyncio.create_task(hang_up_when_done())
    await runner.run()
    hang_up.cancel()


if __name__ == "__main__":
    asyncio.run(main())
