"""Booking, cancelling and listing appointments. All writes are transactional."""
from __future__ import annotations

import sqlite3
from datetime import datetime

from database import connection, transaction


class BookingError(Exception):
    """A business-rule failure (slot taken, not found, ...). Message is safe to speak aloud."""


_SELECT = """SELECT a.id, p.phone, a.doctor_id, d.name AS doctor_name, d.specialization,
                    a.appointment_date, a.appointment_time, a.status, a.created_at, a.cancelled_at
             FROM appointments a JOIN patients p ON p.id=a.patient_id JOIN doctors d ON d.id=a.doctor_id"""


def mark_completed() -> int:
    """Booked appointments whose time has passed become 'completed'."""
    now = datetime.now()
    with transaction() as c:
        return c.execute(
            "UPDATE appointments SET status='completed' WHERE status='booked' AND "
            "(appointment_date < ? OR (appointment_date = ? AND appointment_time <= ?))",
            (now.date().isoformat(), now.date().isoformat(), now.strftime("%H:%M")),
        ).rowcount


def list_appointments(phone: str | None = None, active_only: bool = False) -> list[dict]:
    mark_completed()
    sql, args = _SELECT, []
    where = []
    if phone:
        where.append("p.phone = ?"); args.append(phone)
    if active_only:
        where.append("a.status = 'booked'")
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY a.appointment_date DESC, a.appointment_time DESC, a.id DESC"
    with connection() as c:
        return [dict(r) for r in c.execute(sql, args).fetchall()]


def get_appointment(appointment_id: int) -> dict | None:
    with connection() as c:
        row = c.execute(_SELECT + " WHERE a.id=?", (appointment_id,)).fetchone()
        return dict(row) if row else None


def book(phone: str, doctor_id: int, slot_date: str, slot_time: str) -> dict:
    """Book an exact doctor/date/time. Raises BookingError if it cannot be done."""
    now = datetime.now()
    try:
        with transaction() as c:
            slot = c.execute(
                "SELECT s.id, s.is_booked, d.name FROM available_slots s JOIN doctors d ON d.id=s.doctor_id "
                "WHERE s.doctor_id=? AND s.slot_date=? AND s.slot_time=?",
                (doctor_id, slot_date, slot_time),
            ).fetchone()
            if slot is None:
                raise BookingError("That doctor has no slot at that date and time.")
            if slot["is_booked"]:
                raise BookingError("That slot has just been taken by someone else.")
            if f"{slot_date} {slot_time}" <= now.strftime("%Y-%m-%d %H:%M"):
                raise BookingError("That time has already passed.")

            c.execute("INSERT OR IGNORE INTO patients(phone) VALUES (?)", (phone,))
            pid = c.execute("SELECT id FROM patients WHERE phone=?", (phone,)).fetchone()["id"]

            clash = c.execute(
                "SELECT d.name FROM appointments a JOIN doctors d ON d.id=a.doctor_id "
                "WHERE a.patient_id=? AND a.status='booked' AND a.appointment_date=? AND a.appointment_time=?",
                (pid, slot_date, slot_time),
            ).fetchone()
            if clash:
                raise BookingError(f"This number already has an appointment with {clash['name']} at that time.")

            cur = c.execute(
                "INSERT INTO appointments(patient_id, doctor_id, slot_id, appointment_date, appointment_time) VALUES (?,?,?,?,?)",
                (pid, doctor_id, slot["id"], slot_date, slot_time),
            )
            c.execute("UPDATE available_slots SET is_booked=1 WHERE id=?", (slot["id"],))
            appt_id = cur.lastrowid
    except sqlite3.IntegrityError as exc:  # unique index caught a race
        raise BookingError("That slot has just been taken by someone else.") from exc
    return get_appointment(appt_id)


def cancel(appointment_id: int, phone: str | None = None) -> dict:
    """Cancel a booked appointment and free its slot. If phone is given it must own it."""
    with transaction() as c:
        row = c.execute(_SELECT + " WHERE a.id=?", (appointment_id,)).fetchone()
        if row is None:
            raise BookingError("I could not find that appointment.")
        if phone and row["phone"] != phone:
            raise BookingError("That appointment does not belong to this phone number.")
        if row["status"] == "cancelled":
            raise BookingError("That appointment is already cancelled.")
        if row["status"] == "completed":
            raise BookingError("That appointment has already taken place and cannot be cancelled.")
        c.execute(
            "UPDATE appointments SET status='cancelled', cancelled_at=datetime('now','localtime') WHERE id=?",
            (appointment_id,),
        )
        c.execute(
            "UPDATE available_slots SET is_booked=0 WHERE doctor_id=? AND slot_date=? AND slot_time=?",
            (row["doctor_id"], row["appointment_date"], row["appointment_time"]),
        )
    return get_appointment(appointment_id)
