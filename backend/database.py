"""SQLite access: schema, connections, transactions and mock data seeding."""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, timedelta

from config import settings

SCHEMA = """
CREATE TABLE IF NOT EXISTS doctors (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    name            TEXT NOT NULL UNIQUE,
    specialization  TEXT NOT NULL,
    bio             TEXT NOT NULL DEFAULT '',
    available_days  TEXT NOT NULL,          -- CSV of Mon,Tue,...
    slot_times      TEXT NOT NULL           -- CSV of HH:MM
);
CREATE TABLE IF NOT EXISTS patients (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    phone       TEXT NOT NULL UNIQUE,
    created_at  TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);
CREATE TABLE IF NOT EXISTS available_slots (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    doctor_id   INTEGER NOT NULL REFERENCES doctors(id) ON DELETE CASCADE,
    slot_date   TEXT NOT NULL,              -- YYYY-MM-DD
    slot_time   TEXT NOT NULL,              -- HH:MM
    is_booked   INTEGER NOT NULL DEFAULT 0 CHECK (is_booked IN (0,1)),
    UNIQUE (doctor_id, slot_date, slot_time)
);
CREATE TABLE IF NOT EXISTS appointments (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id        INTEGER NOT NULL REFERENCES patients(id),
    doctor_id         INTEGER NOT NULL REFERENCES doctors(id),
    slot_id           INTEGER NOT NULL REFERENCES available_slots(id),
    appointment_date  TEXT NOT NULL,
    appointment_time  TEXT NOT NULL,
    status            TEXT NOT NULL DEFAULT 'booked' CHECK (status IN ('booked','cancelled','completed')),
    created_at        TEXT NOT NULL DEFAULT (datetime('now','localtime')),
    cancelled_at      TEXT
);
-- Hard guarantee against double booking: one live appointment per slot.
CREATE UNIQUE INDEX IF NOT EXISTS uniq_live_appointment_per_slot
    ON appointments(slot_id) WHERE status IN ('booked','completed');
CREATE INDEX IF NOT EXISTS idx_slots_lookup ON available_slots(doctor_id, slot_date, is_booked);
CREATE INDEX IF NOT EXISTS idx_appt_patient ON appointments(patient_id, status);
"""

_MORNING = ["09:00", "09:30", "10:00", "10:30", "11:00", "11:30"]
_AFTERNOON = ["14:00", "14:30", "15:00", "15:30", "16:00", "16:30"]

DOCTORS = [
    ("Dr. Anjali Sharma", "Cardiologist", "Heart rhythm and blood pressure care.", "Mon,Wed,Fri", _MORNING),
    ("Dr. Rohan Mehta", "Dermatologist", "Skin, hair and allergy conditions.", "Tue,Thu,Sat", _MORNING[2:] + _AFTERNOON[:3]),
    ("Dr. Priya Nair", "Pediatrician", "Child health, vaccination and growth.", "Mon,Tue,Thu,Fri", _MORNING + _AFTERNOON[:2]),
    ("Dr. Vikram Singh", "Orthopedic Surgeon", "Bone, joint and sports injuries.", "Wed,Thu,Sat", _AFTERNOON),
    ("Dr. Fatima Khan", "General Physician", "Everyday illness and preventive checkups.", "Mon,Tue,Wed,Thu,Fri", _MORNING + _AFTERNOON),
    ("Dr. Arjun Patel", "Neurologist", "Headache, migraine and nerve disorders.", "Tue,Fri", _MORNING[1:] + _AFTERNOON[:2]),
]


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(settings.db_path, timeout=15, isolation_level=None, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


@contextmanager
def connection():
    """Read-oriented connection (autocommit)."""
    conn = _connect()
    try:
        yield conn
    finally:
        conn.close()


@contextmanager
def transaction():
    """Write transaction. BEGIN IMMEDIATE takes the write lock up-front, so two
    callers racing for the same slot are serialised and the second one fails cleanly."""
    conn = _connect()
    try:
        conn.execute("BEGIN IMMEDIATE")
        yield conn
        conn.execute("COMMIT")
    except BaseException:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        raise
    finally:
        conn.close()


def ensure_slots(conn: sqlite3.Connection | None = None, today: date | None = None) -> int:
    """Create slots for the next N days from each doctor's weekly schedule. Idempotent."""
    today = today or date.today()
    if conn is None:
        with transaction() as c:
            return ensure_slots(c, today)
    added = 0
    for doc in conn.execute("SELECT id, available_days, slot_times FROM doctors").fetchall():
        days = {d.strip() for d in doc["available_days"].split(",")}
        for offset in range(settings.slot_horizon_days):
            day = today + timedelta(days=offset)
            if day.strftime("%a") not in days:
                continue
            for t in doc["slot_times"].split(","):
                cur = conn.execute(
                    "INSERT OR IGNORE INTO available_slots(doctor_id, slot_date, slot_time) VALUES (?,?,?)",
                    (doc["id"], day.isoformat(), t),
                )
                added += cur.rowcount
    return added


def _seed_demo_appointments(conn: sqlite3.Connection, today: date) -> None:
    """A few realistic appointments so the dashboard is not empty on first run."""
    def book(phone, doctor_name, day, time, status="booked"):
        doc = conn.execute("SELECT id FROM doctors WHERE name=?", (doctor_name,)).fetchone()
        conn.execute("INSERT OR IGNORE INTO patients(phone) VALUES (?)", (phone,))
        pid = conn.execute("SELECT id FROM patients WHERE phone=?", (phone,)).fetchone()["id"]
        conn.execute(
            "INSERT OR IGNORE INTO available_slots(doctor_id, slot_date, slot_time) VALUES (?,?,?)",
            (doc["id"], day.isoformat(), time),
        )
        slot = conn.execute(
            "SELECT id FROM available_slots WHERE doctor_id=? AND slot_date=? AND slot_time=?",
            (doc["id"], day.isoformat(), time),
        ).fetchone()
        conn.execute("UPDATE available_slots SET is_booked=1 WHERE id=?", (slot["id"],))
        conn.execute(
            "INSERT INTO appointments(patient_id, doctor_id, slot_id, appointment_date, appointment_time, status) VALUES (?,?,?,?,?,?)",
            (pid, doc["id"], slot["id"], day.isoformat(), time, status),
        )

    book("9876543210", "Dr. Fatima Khan", today - timedelta(days=6), "10:00", "completed")
    book("9123456780", "Dr. Priya Nair", today - timedelta(days=3), "09:30", "completed")
    # Upcoming ones land on the doctor's next real working day.
    for phone, name, time in [("9876543210", "Dr. Anjali Sharma", "10:00"), ("9988776655", "Dr. Fatima Khan", "14:30")]:
        row = conn.execute(
            "SELECT slot_date FROM available_slots s JOIN doctors d ON d.id=s.doctor_id "
            "WHERE d.name=? AND s.slot_time=? AND s.slot_date>? AND s.is_booked=0 ORDER BY s.slot_date LIMIT 1",
            (name, time, today.isoformat()),
        ).fetchone()
        if row:
            book(phone, name, date.fromisoformat(row["slot_date"]), time)


def init_db(reset: bool = False, seed: bool = True) -> None:
    """Create tables, seed mock doctors/slots/appointments (first run only), top up slots."""
    if reset:
        with connection() as c:
            for table in ("appointments", "available_slots", "patients", "doctors"):
                c.execute(f"DROP TABLE IF EXISTS {table}")
    with connection() as c:
        c.executescript(SCHEMA)
    with transaction() as c:
        fresh = c.execute("SELECT COUNT(*) n FROM doctors").fetchone()["n"] == 0
        if fresh and seed:
            for name, spec, bio, days, times in DOCTORS:
                c.execute(
                    "INSERT INTO doctors(name, specialization, bio, available_days, slot_times) VALUES (?,?,?,?,?)",
                    (name, spec, bio, days, ",".join(times)),
                )
        ensure_slots(c)
        if fresh and seed:
            _seed_demo_appointments(c, date.today())


def now_local() -> datetime:
    return datetime.now()
