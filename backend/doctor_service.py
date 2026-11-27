"""Doctor and slot queries."""
from __future__ import annotations

import re
from datetime import date, datetime

from database import connection

# Lets callers say "heart doctor" or "skin" instead of the formal specialization.
SYNONYMS = {
    "heart": "cardiolog", "cardio": "cardiolog", "skin": "dermatolog", "rash": "dermatolog", "hair": "dermatolog",
    "child": "pediatric", "kid": "pediatric", "baby": "pediatric", "paediatric": "pediatric", "pediatrician": "pediatric",
    "bone": "orthop", "joint": "orthop", "knee": "orthop", "fracture": "orthop", "orthopaedic": "orthop",
    "brain": "neurolog", "migraine": "neurolog", "headache": "neurolog", "nerve": "neurolog",
    "general": "general", "family": "general", "fever": "general", "cold": "general", "gp": "general",
}


def _doctor_row(row, slots=None) -> dict:
    return {
        "id": row["id"], "name": row["name"], "specialization": row["specialization"], "bio": row["bio"],
        "available_days": [d.strip() for d in row["available_days"].split(",")],
        "slot_times": row["slot_times"].split(","),
        "open_slots": row["open_slots"] if "open_slots" in row.keys() else 0,
        "upcoming_slots": slots or [],
    }


def _future_clause() -> tuple[str, tuple]:
    now = datetime.now()
    return "(s.slot_date > ? OR (s.slot_date = ? AND s.slot_time > ?))", (
        now.date().isoformat(), now.date().isoformat(), now.strftime("%H:%M"))


def list_doctors(slots_per_doctor: int = 12) -> list[dict]:
    clause, params = _future_clause()
    with connection() as c:
        rows = c.execute(
            f"""SELECT d.*, (SELECT COUNT(*) FROM available_slots s
                              WHERE s.doctor_id=d.id AND s.is_booked=0 AND {clause}) AS open_slots
                FROM doctors d ORDER BY d.name""", params).fetchall()
        out = []
        for r in rows:
            slots = get_open_slots(r["id"], limit=slots_per_doctor, conn=c)
            out.append(_doctor_row(r, slots))
        return out


def search_doctors(query: str | None) -> list[dict]:
    """Match by name or specialization (case-insensitive, 'Dr.' optional, plain-language synonyms)."""
    doctors = list_doctors()
    if not query or not query.strip():
        return doctors
    q = re.sub(r"\b(dr|doctor)\b\.?", " ", query.lower()).strip()
    stop = {"the", "for", "with", "and", "see", "need", "want", "any", "who", "can", "has", "from", "specialist", "specialists"}
    tokens = [t for t in re.findall(r"[a-z]+", q) if len(t) > 2 and t not in stop]
    if not tokens:
        return doctors
    wanted = {SYNONYMS.get(t, t) for t in tokens}
    hits = []
    for d in doctors:
        hay = f"{d['name']} {d['specialization']}".lower()
        if any(w in hay for w in wanted):
            hits.append(d)
    return hits


def get_doctor(doctor_id: int) -> dict | None:
    with connection() as c:
        row = c.execute("SELECT * FROM doctors WHERE id=?", (doctor_id,)).fetchone()
        return _doctor_row(row, get_open_slots(doctor_id, conn=c)) if row else None


def resolve_doctor(ref) -> tuple[dict | None, list[dict]]:
    """Resolve an id or a name/specialization to one doctor. Returns (doctor, candidates)."""
    if isinstance(ref, int) or (isinstance(ref, str) and ref.strip().isdigit()):
        d = get_doctor(int(ref))
        return d, ([d] if d else [])
    matches = search_doctors(str(ref))
    exact = [d for d in matches if str(ref).lower().replace("dr.", "").strip() in d["name"].lower()]
    pool = exact or matches
    return (pool[0], pool) if len(pool) == 1 else (None, pool)


def get_open_slots(doctor_id: int, on_date: str | None = None, limit: int = 40, conn=None) -> list[dict]:
    clause, params = _future_clause()
    sql = f"""SELECT s.id, s.slot_date, s.slot_time FROM available_slots s
              WHERE s.doctor_id=? AND s.is_booked=0 AND {clause}"""
    args = [doctor_id, *params]
    if on_date:
        sql += " AND s.slot_date=?"
        args.append(on_date)
    sql += " ORDER BY s.slot_date, s.slot_time LIMIT ?"
    args.append(limit)
    if conn is not None:
        return [dict(r) for r in conn.execute(sql, args).fetchall()]
    with connection() as c:
        return [dict(r) for r in c.execute(sql, args).fetchall()]


def get_stats() -> dict:
    from appointment_service import mark_completed
    mark_completed()
    clause, params = _future_clause()
    with connection() as c:
        one = lambda sql, p=(): c.execute(sql, p).fetchone()[0]
        return {
            "total_doctors": one("SELECT COUNT(*) FROM doctors"),
            "available_slots": one(f"SELECT COUNT(*) FROM available_slots s WHERE s.is_booked=0 AND {clause}", params),
            "total_appointments": one("SELECT COUNT(*) FROM appointments"),
            "completed_bookings": one("SELECT COUNT(*) FROM appointments WHERE status='completed'"),
            "upcoming_appointments": one("SELECT COUNT(*) FROM appointments WHERE status='booked'"),
            "cancelled_appointments": one("SELECT COUNT(*) FROM appointments WHERE status='cancelled'"),
        }
