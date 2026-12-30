# Copyright 2026 Autessa, Inc.
# SPDX-License-Identifier: Apache-2.0
"""Optional: the same payment bot on a real Autessa phone number.

Autessa answers the call and streams the caller's audio to this server over a websocket; the
Pipecat pipeline is the brain. The firewall and recorder are the same three processors as in bot.py.

    pip install -r requirements.txt -r requirements-phone.txt
    export AUTESSA_API_KEY=... AUTESSA_FIREWALL_ID=... ANTHROPIC_API_KEY=... AGENT_WS_SECRET=...
    export DEEPGRAM_API_KEY=... CARTESIA_API_KEY=... CARTESIA_VOICE_ID=...
    uvicorn phone_server:app --port 8765

Put it behind wss:// and route a number to it, with the same firewallId:

    python -c "from autessa.phone import Phone; print(Phone().connect_external_agent('<number id>', 'wss://<your host>/call', firewall_id='<firewallId>', auth_secret_name='agent-ws-secret').phone_number)"
"""

from __future__ import annotations

import os

from fastapi import FastAPI, WebSocket
from pipecat.pipeline.pipeline import Pipeline
from pipecat.pipeline.worker import PipelineParams, PipelineWorker
from pipecat.processors.aggregators.llm_context import LLMContext
from pipecat.processors.aggregators.llm_response_universal import LLMContextAggregatorPair
from pipecat.services.anthropic.llm import AnthropicLLMService
from pipecat.services.cartesia.tts import CartesiaTTSService
from pipecat.services.deepgram.stt import DeepgramSTTService
from pipecat.workers.runner import WorkerRunner

from bot import RATE, SYSTEM, build_autessa
from pipecat_autessa_phone import AutessaPhoneTransport, read_start  # Autessa

app = FastAPI()


@app.websocket("/call")
async def call(websocket: WebSocket) -> None:
    await websocket.accept()
    started = await read_start(websocket, auth_secret=os.environ["AGENT_WS_SECRET"])  # Autessa
    transport = AutessaPhoneTransport(websocket, started)  # Autessa: mu-law 8 kHz in and out
    print("Call from", started.from_number)

    stt = DeepgramSTTService(api_key=os.environ["DEEPGRAM_API_KEY"])
    llm = AnthropicLLMService(
        api_key=os.environ["ANTHROPIC_API_KEY"],
        settings=AnthropicLLMService.Settings(model="claude-opus-5-5", system_instruction=SYSTEM),
    )
    tts = CartesiaTTSService(api_key=os.environ["CARTESIA_API_KEY"], voice_id=os.environ.get("CARTESIA_VOICE_ID", ""))
    aggregators = LLMContextAggregatorPair(LLMContext())
    # Autessa: the call id is made by Autessa for this call. The caller is named by the number they call from, which
    # identifies the line, not the person, and can be spoofed: once you've verified the caller against your own
    # records, pass your id for them instead.
    check_caller, check_bot, recorder = build_autessa(started.call_id, caller_id=started.from_number, call_id=started.call_id)

    pipeline = Pipeline(
        [
            transport.input(),
            stt,
            check_caller,
            aggregators.user(),
            llm,
            check_bot,
            tts,
            transport.output(),
            recorder,
            aggregators.assistant(),
        ]
    )
    worker = PipelineWorker(pipeline, params=PipelineParams(audio_in_sample_rate=RATE, audio_out_sample_rate=RATE))
    runner = WorkerRunner(handle_sigint=False)
    await runner.add_workers(worker)
    await runner.run()
