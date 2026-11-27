"""LLM integration: Ollama (OpenAI-compatible API) through Pipecat, plus the system prompt."""
from __future__ import annotations

import asyncio
import json
import urllib.request
from datetime import datetime

from config import settings


def build_system_prompt(now: datetime | None = None) -> str:
    now = now or datetime.now()
    return f"""You are Clara, the friendly voice receptionist of CityCare Clinic. You talk with callers on the phone.
Today is {now.strftime('%A, %B %d, %Y')} (ISO {now.date().isoformat()}). The time is {now.strftime('%I:%M %p')}.

You can: (1) check doctor availability, (2) book an appointment, (3) cancel an appointment.
You must use the tools for ALL doctor, slot and appointment information. Never invent doctors, dates, times or bookings.

Speaking style (your words are read aloud):
- One to three short sentences per turn. Plain words. No lists, bullets, markdown, emojis or asterisks.
- Say times like "ten thirty AM" and dates like "Friday, November twenty seventh".
- Offer at most three options at a time.

Booking flow: find out which doctor or specialty -> call check_doctor_availability -> let the caller pick a date and time
-> ask for their phone number -> call book_appointment with the number. The tool will give you the number to read back:
read it digit by digit and ask if it is correct. Only after the caller says yes call the tool again with phone_confirmed=true.
Cancel flow: ask for the phone number -> call cancel_appointment (same read-back confirmation) -> read out their upcoming
appointments -> ask which one -> call cancel_appointment again with that appointment_id.
Never set phone_confirmed=true before the caller has said yes. If a tool returns an error, explain it simply and offer a fix.
You are not a doctor: for medical advice or emergencies, tell the caller to contact a clinician or emergency services.
After finishing a task, ask if there is anything else."""


GREETING = "Hello, this is Clara from CityCare Clinic. I can check doctor availability, book an appointment, or cancel one. How can I help?"


def build_llm():
    """Create the Pipecat LLM service pointing at the local Ollama server."""
    try:
        from pipecat.services.ollama.llm import OLLamaLLMService
    except ImportError:  # older Pipecat layout
        from pipecat.services.ollama import OLLamaLLMService  # type: ignore
    kwargs = dict(model=settings.ollama_model, base_url=settings.ollama_base_url)
    try:
        return OLLamaLLMService(params=OLLamaLLMService.InputParams(temperature=0.2), **kwargs)
    except (TypeError, AttributeError):
        return OLLamaLLMService(**kwargs)


def _ollama_root() -> str:
    base = settings.ollama_base_url.rstrip("/")
    return base[:-3] if base.endswith("/v1") else base


def _probe() -> dict:
    try:
        with urllib.request.urlopen(f"{_ollama_root()}/api/tags", timeout=2) as resp:
            names = [m["name"] for m in json.load(resp).get("models", [])]
    except Exception as exc:
        return {"running": False, "available": False, "detail": f"Ollama not reachable at {_ollama_root()} ({exc.__class__.__name__})."}
    wanted = settings.ollama_model
    have = any(n == wanted or n.split(":")[0] == wanted.split(":")[0] and ":" not in wanted for n in names)
    return {"running": True, "available": have,
            "detail": None if have else f"Model '{wanted}' is not installed. Run: ollama pull {wanted}"}


async def check_ollama() -> dict:
    return await asyncio.to_thread(_probe)
