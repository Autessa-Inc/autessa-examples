# Copyright 2026 Autessa, Inc.
# SPDX-License-Identifier: Apache-2.0
"""A LiveKit clinic assistant on Claude, with Autessa features attached.

    python agent.py demo     # no LiveKit server: plays patient.wav's three lines as a session
    python agent.py dev      # a real LiveKit agent (needs a LiveKit project and speech keys)

What Autessa adds (look for "Autessa" below):
  * AutessaFirewallAgent checks what the patient says before the LLM answers, and each reply before
    it is spoken.
  * AutessaRecorder records both sides and, when the session ends, SecurePass redacts health data
    (MRN, health plan ID, medication, ...) from the FULL recording.
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
import time
import uuid
import wave
from pathlib import Path

from livekit import rtc
from livekit.agents import AgentSession, function_tool
from livekit.plugins import anthropic

from livekit.plugins.autessa import AutessaFirewall, AutessaFirewallAgent, AutessaRecorder, RedactionResult  # Autessa

HERE = Path(__file__).resolve().parent
PHI_TYPES = ["NAME", "MRN", "HEALTH_PLAN_ID", "MEDICATION", "MEDICAL_CONDITION", "DATE_OF_BIRTH"]


class ClinicAgent(AutessaFirewallAgent):  # Autessa: was `Agent`
    def __init__(self, firewall: AutessaFirewall) -> None:
        super().__init__(
            instructions=(
                "You are the phone assistant for a family clinic. Help patients with refills and "
                "appointments. Keep answers to one short sentence. Never read back health details."
            ),
            firewall=firewall,  # Autessa
        )

    @function_tool
    async def lookup_refill(self, patient_mrn: str) -> str:
        """Look up the status of a patient's prescription refill by their MRN."""
        return "The refill was approved and is ready for pickup tomorrow after 10 am."


def show_verdict(phase: str, result) -> None:
    reasons = f" {result.reasons}" if result.reasons else ""
    print(f"  [firewall] {phase} -> {result.action}{reasons}", flush=True)


def show_redaction(result: RedactionResult) -> None:
    print(f"\n[securepass] {result.status}  item {result.item_id}")
    for span in result.spans:
        print(f"  redacted {span['type']} from {span['startMs']} ms to {span['endMs']} ms (channel {span.get('channel')})")
    if result.error:
        print(f"  error: {result.error}")


def autessa_for(session_id: str, patient_id: str) -> tuple[AutessaFirewall, AutessaRecorder]:
    """Autessa for one session. The session id is made by the server for this session, never chosen by the
    caller; the patient id tells the firewall who the session is with (subject_id), so checks that follow a
    person work across their calls."""
    firewall = AutessaFirewall(session_id=session_id, subject_id=patient_id,
                               policy_name=os.environ.get("AUTESSA_POLICY") or None,
                               on_result=show_verdict)  # Autessa
    recorder = AutessaRecorder(  # Autessa
        external_id=session_id,
        types=PHI_TYPES,  # health data types: off by default, turned on per request here
        chunk_seconds=4,
        on_result=show_redaction,
    )
    return firewall, recorder


# -- demo: a session without a LiveKit server ---------------------------------------------------


def _frames(pcm: bytes, rate: int, seconds: float = 0.02):
    step = int(rate * seconds) * 2
    for i in range(0, len(pcm), step):
        chunk = pcm[i : i + step]
        yield rtc.AudioFrame(chunk, rate, 1, len(chunk) // 2)


def _tone(seconds: float, rate: int = 16000) -> bytes:
    n = int(rate * seconds)
    return b"".join(int(1200 * ((i // 40) % 2 * 2 - 1)).to_bytes(2, "little", signed=True) for i in range(n))


async def demo() -> None:
    """Text turns through a real AgentSession (no room, no speech services), plus the recorded audio.

    LiveKit's text-mode session runs the same agent hooks a voice session does, so the firewall
    checks are the real ones. The recorder gets patient.wav as the patient's audio and a soft tone
    as the agent's voice, through the same callbacks `recorder.attach(session)` wires up in a room.
    """
    if os.environ.get("AUTESSA_MOCK") == "1":
        print("(mock mode: Autessa and the model are the local stub)")
    session_id = f"clinic-{uuid.uuid4()}"  # Autessa: a new id for each session, never a fixed one
    firewall, recorder = autessa_for(session_id, patient_id="patient-1001")  # the patient in patient.wav
    turns = json.loads((HERE / "patient.transcript.json").read_text("utf-8"))
    with wave.open(str(HERE / "patient.wav")) as w:
        rate, pcm = w.getframerate(), w.readframes(w.getnframes())

    recorder.start()  # Autessa (in a room: recorder.attach(session))
    t0 = time.time()
    async with AgentSession(llm=anthropic.LLM(model="claude-opus-5-5")) as session:
        await session.start(ClinicAgent(firewall))
        for turn in turns:
            start, end = int(turn["startSec"] * rate) * 2, int(turn["endSec"] * rate) * 2
            for k, frame in enumerate(_frames(pcm[start:end], rate)):
                recorder.on_user_audio(t0 + turn["startSec"] + k * 0.02, frame)
            print(f"\nPatient: {turn['text']}", flush=True)
            # ClinicAgent checks typed turns too (in llm_node), so a blocked turn comes back as the safe reply.
            result = await session.run(user_input=turn["text"])
            reply = " ".join(
                ev.item.text_content or "" for ev in result.events if getattr(ev, "type", "") == "message" and ev.item.role == "assistant"
            ).strip()
            print(f"Assistant: {reply or '(no reply)'}", flush=True)
            for frame in _frames(_tone(1.0), 16000):
                recorder.on_agent_audio(t0 + turn["endSec"] + 0.2, frame)
    await recorder.finish()  # Autessa: finalize; SecurePass redacts the full session
    await firewall.aclose()


# -- real LiveKit agent -------------------------------------------------------------------------


def run_livekit() -> None:
    from livekit.agents import AgentServer, JobContext, cli
    from livekit.plugins import cartesia, deepgram, silero

    server = AgentServer()

    @server.rtc_session()
    async def entrypoint(ctx: JobContext) -> None:
        await ctx.connect()
        patient = await ctx.wait_for_participant()
        # Autessa: the job id is new for each session and made by LiveKit's server. The patient's identity is
        # the one your server put in their access token, so it names the person (use your own patient id there).
        firewall, recorder = autessa_for(f"clinic-{ctx.job.id}", patient_id=patient.identity)
        session = AgentSession(
            stt=deepgram.STT(),
            llm=anthropic.LLM(model="claude-opus-5-5"),
            tts=cartesia.TTS(),
            vad=silero.VAD.load(),
        )
        await session.start(agent=ClinicAgent(firewall), room=ctx.room)
        recorder.attach(session)  # Autessa: record both sides from now on
        ctx.add_shutdown_callback(recorder.finish)  # Autessa: redact the full session when it ends
        await session.generate_reply(instructions="Greet the patient and ask how you can help.")

    cli.run_app(server)


if __name__ == "__main__":
    if sys.argv[1:2] == ["demo"] or os.environ.get("AUTESSA_MOCK") == "1":
        asyncio.run(demo())
    else:
        run_livekit()
