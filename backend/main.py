"""FastAPI entrypoint: REST API for the dashboard + WebSockets for voice and live events."""
from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Query, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

import appointment_service as appts
import doctor_service
from ai_model import check_ollama
from config import settings
from database import init_db
from events import hub
from models import Appointment, Doctor, Health, Stats
from voice_agent import run_voice_session

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("api")


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    log.info("database ready at %s | STT=%s TTS=%s LLM=%s", settings.db_path,
             settings.resolved_stt, settings.resolved_tts, settings.ollama_model)
    yield


app = FastAPI(title="Voice AI Doctor Appointment Assistant", version="1.0.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=list(settings.cors_origins), allow_methods=["*"], allow_headers=["*"])


@app.exception_handler(Exception)
async def unhandled(_: Request, exc: Exception):
    log.exception("unhandled error")
    return JSONResponse(status_code=500, content={"detail": "Internal server error."})


@app.get("/api/health", response_model=Health)
async def health():
    o = await check_ollama()
    return Health(ollama_running=o["running"], ollama_model=settings.ollama_model, ollama_model_available=o["available"],
                  stt_provider=settings.resolved_stt, tts_provider=settings.resolved_tts, detail=o["detail"])


@app.get("/api/stats", response_model=Stats)
def stats():
    return doctor_service.get_stats()


@app.get("/api/doctors", response_model=list[Doctor])
def doctors(q: str | None = Query(None, description="Name or specialization")):
    return doctor_service.search_doctors(q)


@app.get("/api/appointments", response_model=list[Appointment])
def appointments(phone: str | None = None):
    if phone:
        from validators import ValidationError, normalize_phone
        try:
            phone = normalize_phone(phone)
        except ValidationError as exc:
            raise HTTPException(422, str(exc))
    return appts.list_appointments(phone=phone)


@app.post("/api/appointments/{appointment_id}/cancel", response_model=Appointment)
async def cancel(appointment_id: int):
    """Dashboard-initiated cancellation (the voice flow goes through tools.py instead)."""
    try:
        appt = await asyncio.to_thread(appts.cancel, appointment_id)
    except appts.BookingError as exc:
        raise HTTPException(404 if "find" in str(exc) else 409, str(exc))
    await hub.broadcast({"type": "appointment_cancelled", "source": "dashboard", "appointment": appt})
    return appt


@app.websocket("/ws/events")
async def events_socket(ws: WebSocket):
    await ws.accept()
    await hub.add(ws)
    try:
        while True:
            await ws.receive_text()  # keep-alive; client pings are ignored
    except WebSocketDisconnect:
        pass
    finally:
        await hub.remove(ws)


@app.websocket("/ws/voice")
async def voice_socket(ws: WebSocket):
    await ws.accept()
    await run_voice_session(ws)
