"""The three tools the LLM may call. The LLM only *requests* them; every database
operation happens here in Python.

Safety design: a phone number must be read back to the caller and confirmed before any
booking/cancellation. `phone_confirmed=true` from the model is not trusted on its own:
the number must first have been read back, and the caller must have spoken at least once
since (tracked in ToolSession.user_turns).
"""
from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field

import appointment_service as appts
import doctor_service
from validators import (ValidationError, normalize_phone, parse_date, parse_time,
                        phone_for_speech, speak_date, speak_time)

log = logging.getLogger("tools")


@dataclass
class ToolSession:
    """Per-call state shared between the voice pipeline and the tools."""
    user_turns: int = 0                                  # incremented on every caller utterance
    readback_turn: dict = field(default_factory=dict)    # phone -> user_turns when we asked

    def gate_phone(self, phone: str, claimed_confirmed: bool) -> dict | None:
        """Return a 'please confirm' response, or None when the number is verified."""
        asked_at = self.readback_turn.get(phone)
        if asked_at is not None and claimed_confirmed and self.user_turns > asked_at:
            return None
        self.readback_turn[phone] = self.user_turns if asked_at is None or not claimed_confirmed else asked_at
        return {
            "success": False,
            "needs_phone_confirmation": True,
            "phone_read_back": phone_for_speech(phone),
            "instruction": (
                "Do not proceed yet. Read the number back to the caller digit by digit and ask "
                "'Is that correct?'. Only after the caller says yes, call this tool again with "
                "phone_confirmed=true and the same number."
            ),
        }


def _group_slots(slots: list[dict], max_days: int = 3, max_times: int = 8) -> list[dict]:
    days: dict[str, list[str]] = {}
    for s in slots:
        days.setdefault(s["slot_date"], []).append(s["slot_time"])
    return [
        {"date": d, "day": speak_date(d), "times": [speak_time(t) for t in times[:max_times]]}
        for d, times in list(days.items())[:max_days]
    ]


# --------------------------------------------------------------------------- tools
def check_doctor_availability(query: str | None = None, date: str | None = None) -> dict:
    """List doctors, optionally filtered by name/specialization, with open slots (optionally on one date)."""
    on_date = None
    if date:
        try:
            on_date = parse_date(date)
        except ValidationError as exc:
            return {"success": False, "error": str(exc)}

    doctors = doctor_service.search_doctors(query)
    if not doctors:
        everyone = doctor_service.list_doctors(slots_per_doctor=0)
        return {
            "success": False,
            "error": f"No doctor matches '{query}'.",
            "doctors_we_have": [f"{d['name']} ({d['specialization']})" for d in everyone],
        }
    results = []
    for d in doctors[:6]:
        slots = doctor_service.get_open_slots(d["id"], on_date, limit=60)
        results.append({
            "doctor_id": d["id"], "name": d["name"], "specialization": d["specialization"],
            "works_on": d["available_days"],
            "availability": _group_slots(slots),
        })
    note = f" on {speak_date(on_date)}" if on_date else ""
    if on_date and all(not r["availability"] for r in results):
        note += " (no free slots that day; try another date)"
    return {"success": True, "doctors": results, "filter": query or "all doctors", "note": note.strip()}


def book_appointment(phone_number: str, phone_confirmed: bool = False, doctor: str | int | None = None,
                     date: str | None = None, time: str | None = None, *,
                     session: ToolSession | None = None) -> dict:
    """Book one slot. Returns a confirmation dict, or a dict telling the model what to ask next."""
    try:
        phone = normalize_phone(phone_number)
    except ValidationError as exc:
        return {"success": False, "error": str(exc), "instruction": "Ask the caller to say the number again."}

    gate = session.gate_phone(phone, bool(phone_confirmed)) if session else (
        None if phone_confirmed else ToolSession().gate_phone(phone, False))
    if gate:
        return gate

    if not doctor:
        return {"success": False, "error": "Which doctor or specialization does the caller want?",
                "instruction": "Ask the caller, or call check_doctor_availability to offer options."}
    chosen, candidates = doctor_service.resolve_doctor(doctor)
    if chosen is None:
        names = [f"{d['name']} ({d['specialization']})" for d in candidates]
        return {"success": False, "error": "Could not pick a single doctor.", "candidates": names,
                "instruction": "Ask the caller which doctor they mean." if names else "No such doctor; offer the real list."}

    if not date or not time:
        try:
            wanted_day = parse_date(date) if date else None
        except ValidationError as exc:
            return {"success": False, "error": str(exc)}
        slots = doctor_service.get_open_slots(chosen["id"], wanted_day, limit=60)
        return {"success": False, "needs_slot": True, "doctor": chosen["name"], "availability": _group_slots(slots),
                "instruction": "Ask the caller which date and time they prefer from these options."}
    try:
        slot_date, slot_time = parse_date(date), parse_time(time)
        appt = appts.book(phone, chosen["id"], slot_date, slot_time)
    except ValidationError as exc:
        return {"success": False, "error": str(exc)}
    except appts.BookingError as exc:
        alt = doctor_service.get_open_slots(chosen["id"], slot_date, limit=8)
        return {"success": False, "error": str(exc), "other_open_times": _group_slots(alt),
                "instruction": "Apologise briefly and offer the other times, or another day."}
    return {
        "success": True,
        "appointment": appt,
        "confirmation": (f"Booked with {appt['doctor_name']} on {speak_date(appt['appointment_date'])} "
                         f"at {speak_time(appt['appointment_time'])}. Reference number {appt['id']}."),
    }


def cancel_appointment(phone_number: str, phone_confirmed: bool = False, appointment_id: int | None = None, *,
                       session: ToolSession | None = None) -> dict:
    """Find the caller's upcoming appointments; cancel the one they select."""
    try:
        phone = normalize_phone(phone_number)
    except ValidationError as exc:
        return {"success": False, "error": str(exc), "instruction": "Ask the caller to say the number again."}

    gate = session.gate_phone(phone, bool(phone_confirmed)) if session else (
        None if phone_confirmed else ToolSession().gate_phone(phone, False))
    if gate:
        return gate

    mine = appts.list_appointments(phone=phone, active_only=True)
    if not mine:
        return {"success": False, "error": "There are no upcoming appointments for this number."}
    listing = [{"appointment_id": a["id"], "doctor": a["doctor_name"],
                "when": f"{speak_date(a['appointment_date'])} at {speak_time(a['appointment_time'])}"}
               for a in sorted(mine, key=lambda a: (a["appointment_date"], a["appointment_time"]))]
    if appointment_id is None:
        return {"success": False, "needs_selection": True, "appointments": listing,
                "instruction": "Read the appointments to the caller and ask which one to cancel."}
    try:
        done = appts.cancel(int(appointment_id), phone=phone)
    except (appts.BookingError, ValueError) as exc:
        return {"success": False, "error": str(exc), "appointments": listing}
    return {"success": True, "appointment": done,
            "confirmation": (f"Cancelled the appointment with {done['doctor_name']} on "
                             f"{speak_date(done['appointment_date'])} at {speak_time(done['appointment_time'])}.")}


# --------------------------------------------------------------------------- registry
TOOL_SPECS = [
    {
        "name": "check_doctor_availability",
        "description": "Look up doctors and their free appointment slots. Search by doctor name or specialization "
                       "(e.g. 'cardiologist', 'skin'); leave query empty to list every doctor. Optionally filter to one date.",
        "properties": {
            "query": {"type": "string", "description": "Doctor name or specialization. Omit to list all."},
            "date": {"type": "string", "description": "Optional date: YYYY-MM-DD, 'today', 'tomorrow' or a weekday."},
        },
        "required": [],
    },
    {
        "name": "book_appointment",
        "description": "Book an appointment. Requires the caller's phone number and a read-back confirmation. "
                       "Never invent doctors or times; use check_doctor_availability first.",
        "properties": {
            "phone_number": {"type": "string", "description": "Caller's phone number, digits only."},
            "phone_confirmed": {"type": "boolean", "description": "True only after the caller said the read-back number is correct."},
            "doctor": {"type": "string", "description": "Doctor's name or doctor_id."},
            "date": {"type": "string", "description": "YYYY-MM-DD (from availability results)."},
            "time": {"type": "string", "description": "Slot time, e.g. '10:30 AM'."},
        },
        "required": ["phone_number", "phone_confirmed"],
    },
    {
        "name": "cancel_appointment",
        "description": "Cancel one of the caller's upcoming appointments. Requires phone number with read-back confirmation. "
                       "Call first without appointment_id to list them, then again with the chosen appointment_id.",
        "properties": {
            "phone_number": {"type": "string", "description": "Caller's phone number, digits only."},
            "phone_confirmed": {"type": "boolean", "description": "True only after the caller said the read-back number is correct."},
            "appointment_id": {"type": "integer", "description": "ID of the appointment the caller chose to cancel."},
        },
        "required": ["phone_number", "phone_confirmed"],
    },
]


async def execute_tool(name: str, args: dict, session: ToolSession | None = None, hub=None) -> dict:
    """Run a tool off the event loop, then notify dashboards about state changes."""
    args = dict(args or {})
    try:
        if name == "check_doctor_availability":
            result = await asyncio.to_thread(check_doctor_availability, args.get("query"), args.get("date"))
        elif name == "book_appointment":
            result = await asyncio.to_thread(lambda: book_appointment(
                args.get("phone_number", ""), _as_bool(args.get("phone_confirmed")), args.get("doctor"),
                args.get("date"), args.get("time"), session=session))
        elif name == "cancel_appointment":
            result = await asyncio.to_thread(lambda: cancel_appointment(
                args.get("phone_number", ""), _as_bool(args.get("phone_confirmed")), args.get("appointment_id"),
                session=session))
        else:
            return {"success": False, "error": f"Unknown tool '{name}'."}
    except Exception:  # never let a tool crash the call
        log.exception("tool %s failed", name)
        return {"success": False, "error": "Something went wrong on our side. Please try again."}

    if hub is not None and result.get("success") and name in ("book_appointment", "cancel_appointment"):
        kind = "appointment_booked" if name == "book_appointment" else "appointment_cancelled"
        await hub.broadcast({"type": kind, "source": "voice", "appointment": result["appointment"]})
    return result


def _as_bool(v) -> bool:
    return v if isinstance(v, bool) else str(v).strip().lower() in ("true", "yes", "1")
