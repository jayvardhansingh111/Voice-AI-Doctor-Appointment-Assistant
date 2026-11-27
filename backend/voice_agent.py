"""Real-time voice pipeline built with Pipecat.

Browser mic (PCM16 16 kHz, binary WebSocket frames)
  -> VAD -> STT (ElevenLabs | faster-whisper)
  -> LLM (Ollama) <-> function calling -> tools.py -> SQLite
  -> TTS (ElevenLabs | Piper)
  -> PCM16 24 kHz audio frames back to the browser.

JSON control messages (transcripts, tool activity) travel on the same socket as text frames.
"""
from __future__ import annotations

import json
import logging

from fastapi import WebSocket

from ai_model import GREETING, build_llm, build_system_prompt, check_ollama
from config import settings
from events import hub
from tools import TOOL_SPECS, ToolSession, execute_tool

log = logging.getLogger("voice")


class VoiceSetupError(RuntimeError):
    """Raised when the pipeline cannot start (missing package, provider, model...)."""


def _imports():
    """Import Pipecat lazily so the REST API still runs if Pipecat is not installed."""
    try:
        try:
            from pipecat.adapters.llm.schemas.function_schema import FunctionSchema
            from pipecat.adapters.llm.schemas.tools_schema import ToolsSchema
        except ImportError:
            from pipecat.adapters.schemas.function_schema import FunctionSchema
            from pipecat.adapters.schemas.tools_schema import ToolsSchema
        from pipecat.audio.vad.silero import SileroVADAnalyzer
        from pipecat.audio.vad.vad_analyzer import VADParams
        from pipecat.frames import frames as F
        from pipecat.pipeline.pipeline import Pipeline
        from pipecat.pipeline.runner import PipelineRunner
        from pipecat.pipeline.task import PipelineParams, PipelineTask
        try:
            from pipecat.processors.aggregators.openai_llm_context import OpenAILLMContext
        except ImportError:
            from pipecat.processors.aggregators.llm_context import LLMContext as OpenAILLMContext
            from pipecat.processors.aggregators.llm_response_universal import LLMContextAggregatorPair
        try:
            from pipecat.processors.aggregators.llm_response_universal import LLMUserAggregatorParams
        except ImportError:
            LLMUserAggregatorParams = None
        from pipecat.processors.frame_processor import FrameDirection, FrameProcessor
        from pipecat.serializers.base_serializer import FrameSerializer
        try:
            from pipecat.serializers.base_serializer import FrameSerializerType
        except ImportError:
            FrameSerializerType = None
        try:
            from pipecat.transports.websocket.fastapi import FastAPIWebsocketParams, FastAPIWebsocketTransport
        except ImportError:
            from pipecat.transports.network.fastapi_websocket import FastAPIWebsocketParams, FastAPIWebsocketTransport
    except ImportError as exc:
        raise VoiceSetupError(
            f"Pipecat is not fully installed ({exc}). Run: pip install -r requirements.txt") from exc
    return locals()


# --------------------------------------------------------------------------- providers
def build_stt():
    provider = settings.resolved_stt
    if provider == "elevenlabs":
        try:
            try:
                from pipecat.services.elevenlabs.stt import ElevenLabsRealtimeSTTService as Service
            except ImportError:
                from pipecat.services.elevenlabs.stt import ElevenLabsSTTService as Service
            return Service(api_key=settings.elevenlabs_api_key)
        except ImportError:
            log.warning("ElevenLabs STT not available in this Pipecat version; using faster-whisper")
    try:
        from pipecat.services.whisper.stt import WhisperSTTService
    except ImportError as exc:
        raise VoiceSetupError("faster-whisper STT needs: pip install 'pipecat-ai[whisper]'") from exc
    return WhisperSTTService(model=settings.whisper_model)


def build_tts(http_session):
    provider = settings.resolved_tts
    if provider == "elevenlabs":
        try:
            from pipecat.services.elevenlabs.tts import ElevenLabsTTSService
        except ImportError as exc:
            raise VoiceSetupError("ElevenLabs TTS needs: pip install 'pipecat-ai[elevenlabs]'") from exc
        return ElevenLabsTTSService(api_key=settings.elevenlabs_api_key, voice_id=settings.elevenlabs_voice_id,
                                    model=settings.elevenlabs_tts_model)
    try:
        from pipecat.services.piper.tts import PiperHttpTTSService as Service
    except ImportError as exc:
        try:
            from pipecat.services.piper.tts import PiperTTSService as Service
        except ImportError:
            raise VoiceSetupError(
                "Piper TTS needs: pip install 'pipecat-ai[piper]' and a running Piper server"
            ) from exc
    return Service(base_url=f"{settings.piper_base_url.rstrip('/')}/synthesize",
                   aiohttp_session=http_session)


# --------------------------------------------------------------------------- pipeline
async def run_voice_session(ws: WebSocket) -> None:
    """Run one phone call over an already-accepted WebSocket."""
    async def tell_client(kind: str, message: str) -> None:
        try:
            await ws.send_json({"type": kind, "message": message})
        except Exception:
            pass

    http_session = None
    audio_frame_logged = False
    try:
        ollama = await check_ollama()
        if not ollama["running"] or not ollama["available"]:
            raise VoiceSetupError(ollama["detail"])

        m = _imports()
        F = m["F"]
        MessageFrame = getattr(F, "OutputTransportMessageFrame", None) or F.TransportMessageFrame
        Interruption = getattr(F, "InterruptionFrame", None) or F.StartInterruptionFrame
        FrameProcessor, FrameDirection = m["FrameProcessor"], m["FrameDirection"]
        session = ToolSession()

        class BrowserSerializer(m["FrameSerializer"]):
            """Raw PCM16 for audio, JSON text for control messages. No protobuf needed in the browser."""

            @property
            def type(self):
                serializer_type = m["FrameSerializerType"]
                return serializer_type.BINARY if serializer_type else "binary"

            async def setup(self, frame):  # newer Pipecat versions call this
                return None

            async def serialize(self, frame):
                if isinstance(frame, F.OutputAudioRawFrame):
                    return frame.audio
                if isinstance(frame, Interruption):
                    return json.dumps({"type": "interrupt"})
                if isinstance(frame, MessageFrame):
                    return json.dumps(frame.message)
                return None

            async def deserialize(self, data):
                nonlocal audio_frame_logged
                if isinstance(data, (bytes, bytearray)) and len(data) > 1:
                    if not audio_frame_logged:
                        log.info("received caller audio frame (%d bytes)", len(data))
                        audio_frame_logged = True
                    return F.InputAudioRawFrame(audio=bytes(data), sample_rate=settings.input_sample_rate, num_channels=1)
                return None

        class UserTranscript(FrameProcessor):
            """Forwards finalized caller speech to the browser and counts caller turns."""

            async def process_frame(self, frame, direction):
                await super().process_frame(frame, direction)
                if isinstance(frame, F.TranscriptionFrame) and frame.text.strip():
                    session.user_turns += 1
                    await self.push_frame(MessageFrame(message={"type": "transcript", "role": "user", "text": frame.text.strip()}))
                await self.push_frame(frame, direction)

        class AssistantTranscript(FrameProcessor):
            """Collects the LLM's streamed words and forwards one transcript message per reply."""

            def __init__(self):
                super().__init__()
                self._buf: list[str] = []

            async def process_frame(self, frame, direction):
                await super().process_frame(frame, direction)
                if direction == FrameDirection.DOWNSTREAM:
                    if isinstance(frame, F.LLMFullResponseStartFrame):
                        self._buf = []
                    elif isinstance(frame, F.TextFrame) and not isinstance(
                            frame, (F.TranscriptionFrame, F.InterimTranscriptionFrame)):
                        self._buf.append(frame.text)
                    elif isinstance(frame, F.LLMFullResponseEndFrame):
                        text = "".join(self._buf).strip()
                        self._buf = []
                        if text:
                            await self.push_frame(MessageFrame(message={"type": "transcript", "role": "assistant", "text": text}))
                await self.push_frame(frame, direction)

        # ---- services
        llm = build_llm()
        stt = build_stt()
        import aiohttp
        http_session = aiohttp.ClientSession()
        tts = build_tts(http_session)

        # ---- function calling: Pipecat -> tools.py -> SQLite
        task_ref: dict = {}

        def make_handler(name):
            async def handler(params):
                await task_ref["task"].queue_frame(MessageFrame(message={"type": "tool", "name": name, "status": "running"}))
                result = await execute_tool(name, params.arguments, session=session, hub=hub)
                await task_ref["task"].queue_frame(MessageFrame(message={"type": "tool", "name": name, "status": "done",
                                                                        "success": bool(result.get("success"))}))
                await params.result_callback(result)
            return handler

        tools = m["ToolsSchema"](standard_tools=[
            m["FunctionSchema"](name=t["name"], description=t["description"], properties=t["properties"], required=t["required"])
            for t in TOOL_SPECS])
        for spec in TOOL_SPECS:
            llm.register_function(spec["name"], make_handler(spec["name"]))

        context = m["OpenAILLMContext"](
            [{"role": "system", "content": build_system_prompt()}, {"role": "assistant", "content": GREETING}], tools)
        vad_analyzer = m["SileroVADAnalyzer"](params=m["VADParams"](stop_secs=0.7))
        user_params = (m["LLMUserAggregatorParams"](vad_analyzer=vad_analyzer)
                       if m["LLMUserAggregatorParams"] else None)
        if hasattr(llm, "create_context_aggregator"):
            aggregators = (llm.create_context_aggregator(context, user_params=user_params)
                           if user_params else llm.create_context_aggregator(context))
        else:
            aggregators = (m["LLMContextAggregatorPair"](context, user_params=user_params)
                           if user_params else m["LLMContextAggregatorPair"](context))

        transport = m["FastAPIWebsocketTransport"](websocket=ws, params=m["FastAPIWebsocketParams"](
            audio_in_enabled=True, audio_out_enabled=True, add_wav_header=False,
            audio_in_sample_rate=settings.input_sample_rate, audio_out_sample_rate=settings.output_sample_rate,
            vad_analyzer=vad_analyzer,
            serializer=BrowserSerializer()))

        pipeline = m["Pipeline"]([
            transport.input(), stt, UserTranscript(), aggregators.user(), llm,
            AssistantTranscript(), tts, transport.output(), aggregators.assistant(),
        ])
        task = m["PipelineTask"](pipeline, params=m["PipelineParams"](
            audio_in_sample_rate=settings.input_sample_rate, audio_out_sample_rate=settings.output_sample_rate))
        task_ref["task"] = task

        @transport.event_handler("on_client_connected")
        async def _connected(_transport, _client):
            log.info("call started (stt=%s tts=%s model=%s)", settings.resolved_stt, settings.resolved_tts, settings.ollama_model)
            await task.queue_frames([
                MessageFrame(message={"type": "ready", "stt": settings.resolved_stt, "tts": settings.resolved_tts}),
                MessageFrame(message={"type": "transcript", "role": "assistant", "text": GREETING}),
                F.TTSSpeakFrame(GREETING),
            ])

        @transport.event_handler("on_client_disconnected")
        async def _disconnected(_transport, _client):
            log.info("call ended")
            await task.cancel()

        await m["PipelineRunner"](handle_sigint=False).run(task)

    except VoiceSetupError as exc:
        log.error("voice setup failed: %s", exc)
        await tell_client("error", str(exc))
    except Exception as exc:
        log.exception("voice session crashed")
        await tell_client("error", f"The voice session stopped unexpectedly ({exc.__class__.__name__}).")
    finally:
        if http_session is not None:
            await http_session.close()
        try:
            await ws.close()
        except Exception:
            pass
