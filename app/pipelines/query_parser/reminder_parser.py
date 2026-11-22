"""
Finds a reminder schedule in a message, e.g.

    "Take my tablet every day at 9am"         -> every day, 09:00
    "Call mom every sunday at 5PM"            -> Sundays, 17:00
    "Water the plants every weekend 11AM"     -> Saturdays and Sundays, 11:00
    "Gym on mondays and thursdays at 18:30"   -> Mondays and Thursdays, 18:30
    "Dentist on 12 September 2PM"             -> once, 12 September, 14:00
    "Pay the bill tomorrow at 10 am"          -> once, tomorrow, 10:00

A schedule is only returned when the message has BOTH a day (repeating or a single date) AND a
time of day. Past-tense messages ("I went to the dentist on 12 Sep at 2pm") never give one.
"""
import re
from datetime import date, datetime, time

from app.pipelines.query_parser.query_parser import WEEKDAY_MAP, _infer_direction, extract_date_range


ALL_DAYS = [0, 1, 2, 3, 4, 5, 6]
WEEKDAYS = [0, 1, 2, 3, 4]
WEEKEND = [5, 6]

_WD = (
    r"(?:monday|mon|tuesday|tues|tue|wednesday|wed|thursday|thurs|thur|thu|"
    r"friday|fri|saturday|sat|sunday|sun)"
)
_WD_FULL = r"(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)"
_JOIN = r"\s*(?:,|and|&|or)\s*(?:every\s+|on\s+)?"

# ── time of day ──────────────────────────────────────────────────────────────

_TIME_AMPM = re.compile(
    r"(?:\b(?:at|@|by|around)\s+)?\b(\d{1,2})(?:[:.](\d{2}))?\s*(a\.?m\.?|p\.?m\.?)(?![a-z])",
    re.IGNORECASE,
)
_TIME_24H = re.compile(r"(?:\b(?:at|@|by|around)\s+)?\b([01]?\d|2[0-3]):([0-5]\d)\b", re.IGNORECASE)
_TIME_WORDS = re.compile(r"(?:\b(?:at|by|around)\s+)?\b(noon|midday|midnight)\b", re.IGNORECASE)


def extract_time(text: str) -> tuple[time, str] | None:
    """The first time of day in the text and the words it came from, e.g. (17:00, "at 5PM")."""
    m = _TIME_AMPM.search(text)
    if m:
        hour, minute = int(m.group(1)), int(m.group(2) or 0)
        if not (1 <= hour <= 12 and minute < 60):
            return None
        pm = m.group(3).lower().startswith("p")
        hour = hour % 12 + (12 if pm else 0)
        return time(hour, minute), m.group(0)
    m = _TIME_24H.search(text)
    if m:
        return time(int(m.group(1)), int(m.group(2))), m.group(0)
    m = _TIME_WORDS.search(text)
    if m:
        return (time(0, 0) if m.group(1).lower() == "midnight" else time(12, 0)), m.group(0)
    return None


# ── repeating days ───────────────────────────────────────────────────────────

_EVERY_DAY = re.compile(
    r"\b(?:every\s*day|each\s+day|daily|every\s+(?:morning|afternoon|evening|night)|"
    r"each\s+(?:morning|afternoon|evening|night)|(?:every|each)\s+single\s+day)\b",
    re.IGNORECASE,
)
_WEEKDAYS = re.compile(r"\b(?:every\s+weekday|(?:on\s+)?weekdays)\b", re.IGNORECASE)
_WEEKEND = re.compile(r"\b(?:every\s+weekend|(?:on\s+)?weekends)\b", re.IGNORECASE)
# "every sunday", "every monday, wednesday and friday", "each tue"
_EVERY_WD = re.compile(rf"\b(?:every|each)\s+{_WD}\b(?:{_JOIN}{_WD}\b)*", re.IGNORECASE)
# "on sundays", "mondays and thursdays" (plural full names only)
_PLURAL_WD = re.compile(rf"(?:\bon\s+)?\b{_WD_FULL}s\b(?:{_JOIN}{_WD_FULL}s\b)*", re.IGNORECASE)


def _days_in(phrase: str) -> list[int]:
    found = re.findall(_WD, phrase, re.IGNORECASE)
    return sorted({WEEKDAY_MAP[d.lower()] for d in found})


def extract_repeat_days(text: str) -> tuple[list[int], str] | None:
    """Repeating days (Monday = 0) and the words they came from, e.g. ([6], "every sunday")."""
    for pattern, days in ((_EVERY_DAY, ALL_DAYS), (_WEEKDAYS, WEEKDAYS), (_WEEKEND, WEEKEND)):
        m = pattern.search(text)
        if m:
            return days, m.group(0)
    for pattern in (_EVERY_WD, _PLURAL_WD):
        m = pattern.search(text)
        if m:
            days = _days_in(m.group(0))
            if days:
                return days, m.group(0)
    return None


# ── title ────────────────────────────────────────────────────────────────────

_REMIND_PREFIX = re.compile(
    r"^\s*(?:please\s+)?(?:(?:can|could)\s+you\s+)?(?:remind\s+me\s+(?:to\s+|about\s+|that\s+)?|"
    r"set\s+(?:a\s+)?reminder\s+(?:to\s+|for\s+)?|reminder\s*:?\s*(?:to\s+)?|i\s+(?:need|have|want)\s+to\s+)",
    re.IGNORECASE,
)


def _title_from(text: str, used: list[str]) -> str:
    title = text
    for phrase in used:
        if phrase:
            # drop the phrase together with a leading "on"/"at"/"from"
            title = re.sub(rf"(?:\b(?:on|at|from|starting)\s+)?{re.escape(phrase)}", " ", title, flags=re.IGNORECASE)
    title = _REMIND_PREFIX.sub("", title)
    title = re.sub(r"\s+", " ", title).strip(" ,.;:-!?")
    title = re.sub(r"\s+\b(?:on|at|every|each|from|is|are|will\s+be)$", "", title, flags=re.IGNORECASE).strip(" ,.;:-")
    if len(title) < 2:
        title = text.strip()
    title = title[:1].upper() + title[1:]
    return title[:200]


# ── main ─────────────────────────────────────────────────────────────────────

def extract_reminder_schedule(text: str, now: datetime | None = None) -> dict | None:
    """
    {"title", "time_of_day", "repeat_days", "scheduled_date", "label"} when the text has a day and
    a time, otherwise None. `scheduled_date` is set (and repeat_days empty) for a one-time reminder.
    """
    if not text or _infer_direction(text) == "past":
        return None
    found_time = extract_time(text)
    if not found_time:
        return None
    time_of_day, time_phrase = found_time
    now = now or datetime.now()

    repeat = extract_repeat_days(text)
    if repeat:
        days, phrase = repeat
        return {
            "title": _title_from(text, [phrase, time_phrase]),
            "time_of_day": time_of_day,
            "repeat_days": days,
            "scheduled_date": None,
            "label": phrase,
        }

    # one-time: a single day (not a range like "next week"), looking ahead for year-less dates
    parsed = extract_date_range(text, direction="future")
    if not parsed.get("matched") or not parsed.get("date_from"):
        return None
    if parsed.get("date_from") != parsed.get("date_to"):
        return None
    day = date.fromisoformat(parsed["date_from"])
    if datetime.combine(day, time_of_day) <= now:
        return None
    return {
        "title": _title_from(text, [parsed.get("raw_match") or "", time_phrase]),
        "time_of_day": time_of_day,
        "repeat_days": [],
        "scheduled_date": day,
        "label": parsed.get("raw_match"),
    }


_DAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def describe_schedule(schedule: dict) -> str:
    """e.g. "every Sunday at 5:00 PM", "on weekdays at 6:45 AM", "on Sat 12 Sep 2027 at 2:00 PM"."""
    t = schedule["time_of_day"]
    at = f"{t.hour % 12 or 12}:{t.minute:02d} {'PM' if t.hour >= 12 else 'AM'}"
    if schedule.get("scheduled_date"):
        return f"on {schedule['scheduled_date']:%a %d %b %Y} at {at}"
    days = schedule["repeat_days"]
    if days == ALL_DAYS:
        when = "every day"
    elif days == WEEKDAYS:
        when = "on weekdays"
    elif days == WEEKEND:
        when = "every weekend"
    else:
        names = [_DAY_NAMES[d] for d in days]
        when = "every " + (names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1])
    return f"{when} at {at}"
