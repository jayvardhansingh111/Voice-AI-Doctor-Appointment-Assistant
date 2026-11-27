"""Pydantic models for the REST/WebSocket API."""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel


class Slot(BaseModel):
    id: int
    slot_date: str
    slot_time: str


class Doctor(BaseModel):
    id: int
    name: str
    specialization: str
    bio: str = ""
    available_days: list[str]
    slot_times: list[str]
    open_slots: int
    upcoming_slots: list[Slot] = []


class Appointment(BaseModel):
    id: int
    phone: str
    doctor_id: int
    doctor_name: str
    specialization: str
    appointment_date: str
    appointment_time: str
    status: Literal["booked", "cancelled", "completed"]
    created_at: str
    cancelled_at: Optional[str] = None


class Stats(BaseModel):
    total_doctors: int
    available_slots: int
    total_appointments: int
    completed_bookings: int
    upcoming_appointments: int
    cancelled_appointments: int


class Health(BaseModel):
    api: bool = True
    ollama_running: bool
    ollama_model: str
    ollama_model_available: bool
    stt_provider: str
    tts_provider: str
    detail: Optional[str] = None


class ErrorResponse(BaseModel):
    detail: str
