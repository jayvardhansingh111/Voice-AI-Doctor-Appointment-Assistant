"""Pure input helpers: phone numbers, spoken digits, dates and times."""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta

_DIGIT_WORDS = {
    "zero": "0", "oh": "0", "o": "0", "one": "1", "two": "2", "to": "2", "too": "2", "three": "3",
    "four": "4", "for": "4", "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9",
}


class ValidationError(ValueError):
    """Raised for user-correctable input problems."""


def spoken_to_digits(text: str) -> str:
    """'nine eight seven 6' -> '9876'. Unknown words are ignored."""
    out = []
    for token in re.findall(r"[A-Za-z]+|\d", str(text)):
        if token.isdigit():
            out.append(token)
        elif token.lower() in _DIGIT_WORDS:
            out.append(_DIGIT_WORDS[token.lower()])
    return "".join(out)


def normalize_phone(raw: str) -> str:
    """Return a canonical phone number or raise ValidationError.

    Accepts 10-15 digits with optional leading '+', spaces, dashes, dots, brackets,
    or digits spoken as words. 10-digit numbers are kept as-is; longer ones get a '+'.
    """
    if raw is None or not str(raw).strip():
        raise ValidationError("A phone number is required.")
    text = str(raw).strip()
    has_plus = text.startswith("+")
    if re.search(r"[A-Za-z]", text):
        digits = spoken_to_digits(text)
    else:
        if re.search(r"[^\d\s\-\.\(\)\+]", text):
            raise ValidationError("The phone number contains invalid characters.")
        digits = re.sub(r"\D", "", text)
    if not 10 <= len(digits) <= 15:
        raise ValidationError(f"A phone number needs 10 to 15 digits; I heard {len(digits)}.")
    if len(set(digits)) == 1:
        raise ValidationError("That does not look like a real phone number.")
    return f"+{digits}" if (has_plus or len(digits) > 10) else digits


def phone_for_speech(phone: str) -> str:
    """'9876543210' -> '9 8 7 6 5 4 3 2 1 0' so TTS reads digit by digit."""
    return " ".join(re.sub(r"\D", "", phone))


_WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


def parse_date(text: str, today: date | None = None) -> str:
    """Accept YYYY-MM-DD, 'today', 'tomorrow', 'monday'/'next monday'. Returns ISO date."""
    today = today or date.today()
    if text is None or not str(text).strip():
        raise ValidationError("A date is required.")
    t = str(text).strip().lower().replace("next ", "").replace("this ", "")
    if t == "today":
        return today.isoformat()
    if t == "tomorrow":
        return (today + timedelta(days=1)).isoformat()
    if t in _WEEKDAYS:
        ahead = (_WEEKDAYS.index(t) - today.weekday()) % 7
        return (today + timedelta(days=ahead)).isoformat()
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%B %d", "%d %B", "%b %d", "%d %b"):
        try:
            parsed = datetime.strptime(t.title() if "%B" in fmt or "%b" in fmt else t, fmt)
        except ValueError:
            continue
        if "%Y" not in fmt:
            parsed = parsed.replace(year=today.year)
            if parsed.date() < today:
                parsed = parsed.replace(year=today.year + 1)
        return parsed.date().isoformat()
    raise ValidationError(f"I could not understand the date '{text}'. Use a format like 2026-12-01.")


def parse_time(text: str) -> str:
    """'10:30 am', '2 pm', '14:00', '9' -> 'HH:MM' (24h)."""
    if text is None or not str(text).strip():
        raise ValidationError("A time is required.")
    t = str(text).strip().lower().replace(".", "")
    m = re.fullmatch(r"(\d{1,2})(?::(\d{2}))?\s*(am|pm)?", t)
    if not m:
        raise ValidationError(f"I could not understand the time '{text}'.")
    hour, minute, meridiem = int(m.group(1)), int(m.group(2) or 0), m.group(3)
    if meridiem == "pm" and hour < 12:
        hour += 12
    if meridiem == "am" and hour == 12:
        hour = 0
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        raise ValidationError(f"'{text}' is not a valid time.")
    return f"{hour:02d}:{minute:02d}"


def speak_time(hhmm: str) -> str:
    h, m = map(int, hhmm.split(":"))
    suffix = "AM" if h < 12 else "PM"
    return f"{(h % 12) or 12}:{m:02d} {suffix}"


def speak_date(iso: str) -> str:
    d = datetime.strptime(iso, "%Y-%m-%d")
    return f"{d.strftime('%A')}, {d.strftime('%B')} {d.day}"
