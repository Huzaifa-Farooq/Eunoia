import re
from datetime import date, datetime, timedelta
from calendar import monthrange
from typing import Optional

from app.ai.classifier import MessageClassifier
from functools import partial
from zoneinfo import ZoneInfo


# APP_TIMEZONE = ZoneInfo("Asia/Karachi")

_MONTH_RE = (
    r"(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|"
    r"jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|"
    r"nov(?:ember)?|dec(?:ember)?)"
)
_NUM_RE = r"(\d+|a|an|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)"


MONTH_MAP: dict[str, int] = {
    "january": 1,  
    "jan": 1,
    "february": 2, 
    "feb": 2,
    "march": 3,    
    "mar": 3,
    "april": 4,    
    "apr": 4,
    "may": 5,
    "june": 6,     
    "jun": 6,
    "july": 7,     
    "jul": 7,
    "august": 8,   
    "aug": 8,
    "september": 9,
    "sep": 9,
    "october": 10, 
    "oct": 10,
    "november": 11,
    "nov": 11,
    "december": 12,
    "dec": 12,
}

WEEKDAY_MAP = {
    "monday": 0, "mon": 0,
    "tuesday": 1, "tue": 1, "tues": 1,
    "wednesday": 2, "wed": 2,
    "thursday": 3, "thu": 3, "thur": 3, "thurs": 3,
    "friday": 4, "fri": 4,
    "saturday": 5, "sat": 5,
    "sunday": 6, "sun": 6,
}

NUMBER_WORDS = {
    "a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4,
    "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "eleven": 11, "twelve": 12,
}

_FUTURE_WORDS = re.compile(
    r"\b(will|going to|gonna|need to|needs to|have to|has to|must|should|"
    r"plan|plans|planning|planned|scheduled|upcoming|due|deadline|remind|"
    r"coming up|do i have)\b",
    re.IGNORECASE,
)
_PAST_WORDS = re.compile(
    r"\b(was|were|had|did|went|met|saw|bought|watched|visited|called|told|said|"
    r"got|took|finished|started|submitted|felt|stopped|paid|ate|ago)\b",
    re.IGNORECASE,
)


def _resolve_weekday(today, wd: int, mod: str | None):
    """Date of weekday `wd` for an optional this/next/last modifier."""
    week_start = today - timedelta(days=today.weekday())   # Monday of the current week
    if mod == "this":
        return week_start + timedelta(days=wd)
    if mod == "next":
        return week_start + timedelta(days=7 + wd)
    if mod in ("last", "past"):
        return week_start + timedelta(days=wd - 7)
    # no modifier / "coming": next occurrence, today included
    return today + timedelta(days=(wd - today.weekday()) % 7)


def _infer_direction(text):
    """'past' or 'future' (or None). Used to pick the year/day for dates that omit it."""
    future = len(_FUTURE_WORDS.findall(text))
    past = len(_PAST_WORDS.findall(text))
    if future > past:
        return "future"
    if past > future:
        return "past"
    return None


def _resolve_year(month, day, direction):
    """Month+day with no year: pick the year that matches the direction."""
    today = _today()
    d = _build_date(today.year, month, day)
    if d is None:
        return None
    if direction == "past" and d > today:
        d = _build_date(today.year - 1, month, day) or d
    elif direction == "future" and d < today:
        d = _build_date(today.year + 1, month, day) or d
    return d


def _resolve_month(month, direction):
    """Month with no year: (first_day, last_day) for the year that matches the direction."""
    today = _today()
    year = today.year
    if direction == "past" and date(year, month, 1) > today:
        year -= 1
    elif direction == "future" and _month_end(date(year, month, 1)) < today:
        year += 1
    first = date(year, month, 1)
    return first, _month_end(first)


def _period_containing(d, unit):
    if unit == "day":
        return d, d
    if unit == "week":
        return _week_start(d), _week_end(d)
    if unit == "month":
        return _month_start(d), _month_end(d)
    return _year_start(d), _year_end(d)


def _today():
    # return datetime.now(APP_TIMEZONE).date()
    return datetime.now().date()


def _word_to_num(token):
    """Convert digit string or word number to int."""
    token = token.strip().lower()
    if token.isdigit():
        return int(token)
    return NUMBER_WORDS.get(token)


def _month_start(d):
    return d.replace(day=1)


def _month_end(d):
    return d.replace(day=monthrange(d.year, d.month)[1])


def _week_start(d):
    return d - timedelta(days=d.weekday())


def _week_end(d):
    return _week_start(d) + timedelta(days=6)


def _year_start(d):
    return d.replace(month=1, day=1)


def _year_end(d):
    return d.replace(month=12, day=31)


def _add_months(d, months: int):
    """Add (or subtract) N months, clamping day to month end."""
    month = d.month - 1 + months
    year = d.year + month // 12
    month = month % 12 + 1
    day = min(d.day, monthrange(year, month)[1])
    return d.replace(year=year, month=month, day=day)


def _parse_month_token(token) :
    return MONTH_MAP.get(token.lower().rstrip("."))


def _build_date(year: int, month: int, day: int) -> Optional[date]:
    try:
        return date(year, month, day)
    except ValueError:
        return None


# ── result dataclass (plain dict for simplicity) ─────────────────────────────

def _result(
    raw,
    date_from: Optional[date],
    date_to: Optional[date],
    label,
    is_range: bool = True,
) -> dict:
    return {
        "raw_match":  raw,
        "label":      label,
        "date_from":  date_from.isoformat() if date_from else None,
        "date_to":    date_to.isoformat()   if date_to   else None,
        "is_range":   is_range,
        "is_future":  date_from is not None and date_from > _today(),
    }


# ── pattern handlers (each returns a result dict or None) ────────────────────

def _try_last_n_units(text) :
    """
    last 2 months / last 3 weeks / last 6 days / last 2 years
    past 2 months / past 3 weeks ...
    """
    pat = re.compile(
        r"\b(last|past)\s+"
        r"(\d+|a|an|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)\s+"
        r"(day|days|week|weeks|month|months|year|years)\b",
        re.IGNORECASE,
    )
    m = pat.search(text)
    if not m:
        return None
    n = _word_to_num(m.group(2)) or 1
    unit = m.group(3).lower().rstrip("s")
    today = _today()
    if unit == "day":
        date_from = today - timedelta(days=n)
    elif unit == "week":
        date_from = today - timedelta(weeks=n)
    elif unit == "month":
        date_from = _add_months(today, -n)
    else:  # year
        date_from = today.replace(year=today.year - n)
    return _result(m.group(0), date_from, today, f"last {n} {unit}(s)")


def _try_next_n_units(text) :
    """
    next 2 months / next 3 weeks / next 6 days / next 2 years
    """
    pat = re.compile(
        r"\bnext\s+"
        r"(\d+|a|an|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)\s+"
        r"(day|days|week|weeks|month|months|year|years)\b",
        re.IGNORECASE,
    )
    m = pat.search(text)
    if not m:
        return None
    n = _word_to_num(m.group(1)) or 1
    unit = m.group(2).lower().rstrip("s")
    today = _today()
    if unit == "day":
        date_to = today + timedelta(days=n)
    elif unit == "week":
        date_to = today + timedelta(weeks=n)
    elif unit == "month":
        date_to = _add_months(today, n)
    else:
        date_to = today.replace(year=today.year + n)
    return _result(m.group(0), today, date_to, f"next {n} {unit}(s)")


def _try_singular_relative(text) :
    """
    yesterday, last week, last month, last year,
    tomorrow, next week, next month, next year,
    this week, this month, this year
    """
    today = _today()
    patterns = [
        # past
        (r"\byesterday\b",   today - timedelta(days=1), today - timedelta(days=1), "yesterday"),
        (r"\blast\s+week\b",  _week_start(today - timedelta(weeks=1)),
                              _week_end(today  - timedelta(weeks=1)),  "last week"),
        (r"\blast\s+month\b", _month_start(_add_months(today, -1)),
                              _month_end(_add_months(today, -1)),       "last month"),
        (r"\blast\s+year\b",  _year_start(today.replace(year=today.year - 1)),
                              _year_end(today.replace(year=today.year - 1)),  "last year"),
        # future
        (r"\btomorrow\b",    today + timedelta(days=1), today + timedelta(days=1), "tomorrow"),
        (r"\bnext\s+week\b",  _week_start(today + timedelta(weeks=1)),
                              _week_end(today  + timedelta(weeks=1)),   "next week"),
        (r"\bnext\s+month\b", _month_start(_add_months(today, 1)),
                              _month_end(_add_months(today, 1)),         "next month"),
        (r"\bnext\s+year\b",  _year_start(today.replace(year=today.year + 1)),
                              _year_end(today.replace(year=today.year + 1)),   "next year"),
        # current period
        (r"\bthis\s+week\b",  _week_start(today),  _week_end(today),   "this week"),
        (r"\bthis\s+month\b", _month_start(today), _month_end(today),  "this month"),
        (r"\bthis\s+year\b",  _year_start(today),  _year_end(today),   "this year"),
        (r"\btoday\b",        today,               today,              "today"),
        (r"\bthis\s+morning\b",today,              today,              "this morning"),
        (r"\btonight\b",      today,               today,              "tonight"),
        (r"\bthis\s+evening\b",today,              today,              "this evening"),
    ]
    for pat, d_from, d_to, label in patterns:
        m = re.search(pat, text, re.IGNORECASE)
        if m:
            return _result(m.group(0), d_from, d_to, label)
    return None


def _fix_order(df, dt, end_year_given: bool):
    """If a year-less range runs backwards (e.g. 'Nov 20 to Feb 5'), the end is next year."""
    if df and dt and dt < df and not end_year_given:
        dt = _build_date(dt.year + 1, dt.month, dt.day)
    return df, dt


def _try_explicit_range(text) :
    """
    Feb 8 to Sep 29
    Feb 8 2024 to Sep 29 2024
    March 2024 to June 2024
    January 1 to December 31 2024
    February to April
    """
    today = _today()

    # Month Day [Year] to Month Day [Year]
    pat_full = re.compile(
        r"\b(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|"
        r"jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|"
        r"nov(?:ember)?|dec(?:ember)?)"
        r"\.?\s+(\d{1,2})(?:st|nd|rd|th)?(?:\s+(\d{4}))?"
        r"\s+(?:to|-|through|until)\s+"
        r"(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|"
        r"jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|"
        r"nov(?:ember)?|dec(?:ember)?)"
        r"\.?\s+(\d{1,2})(?:st|nd|rd|th)?(?:\s+(\d{4}))?",
        re.IGNORECASE,
    )
    m = pat_full.search(text)
    if m:
        m1  = _parse_month_token(m.group(1))
        d1  = int(m.group(2))
        y1  = int(m.group(3)) if m.group(3) else today.year
        m2  = _parse_month_token(m.group(4))
        d2  = int(m.group(5))
        y2  = int(m.group(6)) if m.group(6) else y1
        df  = _build_date(y1, m1, d1)
        dt  = _build_date(y2, m2, d2)
        if df and dt:
            return _result(m.group(0), df, dt, "explicit day range")

    _MON = (r"(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|"
            r"jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|"
            r"nov(?:ember)?|dec(?:ember)?)")
    _MOD = r"(?:(this|next|last|past|coming)\s+)?"
    _WD = r"(mon(?:day)?|tue(?:s(?:day)?)?|wed(?:nesday)?|thu(?:r(?:s(?:day)?)?)?|fri(?:day)?|sat(?:urday)?|sun(?:day)?)"
    _SEP = r"\s*(?:to|-|through|until)\s*"
    _DAY = r"(\d{1,2})(?:st|nd|rd|th)?\b"
    # Day Month [Year] to Day Month [Year]
    # e.g. "8 Feb to 29 Sep", "8th February 2024 to 29 September 2024"
    pat_dmy = re.compile(
        rf"\b{_DAY}(?:\s+of)?\s+{_MON}\.?(?:,?\s+(\d{{4}}))?"
        rf"{_SEP}"
        rf"{_DAY}(?:\s+of)?\s+{_MON}\.?(?:,?\s+(\d{{4}}))?",
        re.IGNORECASE,
    )
    m = pat_dmy.search(text)
    if m:
        d1  = int(m.group(1))
        m1  = _parse_month_token(m.group(2))
        y1  = int(m.group(3)) if m.group(3) else today.year
        d2  = int(m.group(4))
        m2  = _parse_month_token(m.group(5))
        y2  = int(m.group(6)) if m.group(6) else y1
        df  = _build_date(y1, m1, d1)
        dt  = _build_date(y2, m2, d2)
        df, dt = _fix_order(df, dt, bool(m.group(6)))
        if df and dt:
            return _result(m.group(0), df, dt, "explicit day range")

    # Month [Year] to Month [Year]
    pat_mon = re.compile(
        r"\b(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|"
        r"jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|"
        r"nov(?:ember)?|dec(?:ember)?)"
        r"\.?(?:\s+(\d{4}))?"
        r"\s+(?:to|-|through|until)\s+"
        r"(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|"
        r"jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|"
        r"nov(?:ember)?|dec(?:ember)?)"
        r"\.?(?:\s+(\d{4}))?",
        re.IGNORECASE,
    )
    m = pat_mon.search(text)
    if m:
        mn1 = _parse_month_token(m.group(1))
        y1  = int(m.group(2)) if m.group(2) else today.year
        mn2 = _parse_month_token(m.group(3))
        y2  = int(m.group(4)) if m.group(4) else y1
        df  = _build_date(y1, mn1, 1)
        dt  = _month_end(_build_date(y2, mn2, 1))
        if df and dt:
            return _result(m.group(0), df, dt, "month range")

    # Day to Day (shared month), either order:
    #   "8 to 15 March", "8-15 March 2024", "8th through 15th of March"
    #   "March 8 to 15", "March 8-15, 2024"
    pat_d2d_a = re.compile(
        rf"\b{_DAY}{_SEP}{_DAY}(?:\s+of)?\s+{_MON}\.?(?:,?\s+(\d{{4}}))?",
        re.IGNORECASE,
    )
    pat_d2d_b = re.compile(
        rf"\b{_MON}\.?\s+{_DAY}{_SEP}{_DAY}(?:,?\s+(\d{{4}}))?",
        re.IGNORECASE,
    )
    m = pat_d2d_a.search(text)
    if m:
        d1, d2 = int(m.group(1)), int(m.group(2))
        mn = _parse_month_token(m.group(3))
        yr = int(m.group(4)) if m.group(4) else today.year
    else:
        m = pat_d2d_b.search(text)
        if m:
            mn = _parse_month_token(m.group(1))
            d1, d2 = int(m.group(2)), int(m.group(3))
            yr = int(m.group(4)) if m.group(4) else today.year

    if m:
        df = _build_date(yr, mn, d1)
        dt = _build_date(yr, mn, d2)
        if df and dt and df <= dt:
            return _result(m.group(0), df, dt, "day range")

    # Weekday to Weekday
    # e.g. "Sunday to Monday", "Mon-Fri", "this Monday to Wednesday",
    #      "next Tuesday through Thursday", "between Friday and Sunday"
    pat_wd = re.compile(rf"\b{_MOD}{_WD}\b{_SEP}{_MOD}{_WD}\b", re.IGNORECASE)
    m = pat_wd.search(text)
    if m:
        mod1, wd1 = (m.group(1) or "").lower() or None, WEEKDAY_MAP[m.group(2).lower()[:3]]
        mod2, wd2 = (m.group(3) or "").lower() or None, WEEKDAY_MAP[m.group(4).lower()[:3]]

        df = _resolve_weekday(today, wd1, mod1)
        if mod2:
            dt = _resolve_weekday(today, wd2, mod2)
        else:
            # end = first wd2 after the start (same weekday -> a full week later)
            dt = df + timedelta(days=(wd2 - df.weekday()) % 7 or 7)

        if dt >= df:
            return _result(m.group(0), df, dt, "weekday range")

    return None


def _try_named_month(text, direction=None):
    """
    March 2025                -> whole month
    March 15 / March 15, 2025 -> single day
    in March / during May     -> whole month (needs a preposition, so the verb
                                 'may' and similar words are not treated as months)
    """
    # Month Year -> whole month (must run before Month Day)
    m = re.search(r"\b" + _MONTH_RE + r"\.?\s+((?:19|20)\d{2})\b", text, re.IGNORECASE)
    if m:
        first = _build_date(int(m.group(2)), _parse_month_token(m.group(1)), 1)
        if first:
            return _result(m.group(0), first, _month_end(first), "whole month")

    # Month Day [, Year]
    m = re.search(
        r"\b" + _MONTH_RE + r"\.?\s+(\d{1,2})(?:st|nd|rd|th)?\b(?:,?\s+((?:19|20)\d{2}))?",
        text, re.IGNORECASE,
    )
    if m:
        month = _parse_month_token(m.group(1))
        day = int(m.group(2))
        if m.group(3):
            d = _build_date(int(m.group(3)), month, day)
        else:
            d = _resolve_year(month, day, direction)
        if d:
            return _result(m.group(0), d, d, "specific date", is_range=False)

    # Month only: requires a preposition in front
    m = re.search(
        r"\b(?:in|during|since|until|till|by|from|of|early|late|mid)\s+" + _MONTH_RE + r"\b",
        text, re.IGNORECASE,
    )
    if m:
        first, last = _resolve_month(_parse_month_token(m.group(1)), direction)
        return _result(m.group(0), first, last, "whole month")

    return None


def _try_iso_date(text) :
    """YYYY-MM-DD or DD/MM/YYYY or MM/DD/YYYY"""
    # ISO
    m = re.search(r"\b(\d{4})-(\d{2})-(\d{2})\b", text)
    if m:
        d = _build_date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        if d:
            return _result(m.group(0), d, d, "ISO date", is_range=False)
    # DD/MM/YYYY
    m = re.search(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b", text)
    if m:
        day, month, year = int(m.group(1)), int(m.group(2)), int(m.group(3))
        d = _build_date(year, month, day) or _build_date(year, day, month)
        if d:
            return _result(m.group(0), d, d, "slash date", is_range=False)
    return None


def _try_specific_weekday(text) :
    """
    last Monday / next Friday / this Thursday
    """
    today = _today()
    pat = re.compile(
        r"\b(last|next|this)\s+"
        r"(monday|mon|tuesday|tue|tues|wednesday|wed|thursday|thu|thur|thurs|"
        r"friday|fri|saturday|sat|sunday|sun)\b",
        re.IGNORECASE,
    )
    m = pat.search(text)
    if not m:
        return None
    direction = m.group(1).lower()
    target_wd = WEEKDAY_MAP[m.group(2).lower()]
    current_wd = today.weekday()
    diff = target_wd - current_wd
    if direction == "last":
        if diff >= 0:
            diff -= 7
    elif direction == "next":
        if diff <= 0:
            diff += 7
    # "this" -> nearest occurrence in current week
    d = today + timedelta(days=diff)
    return _result(m.group(0), d, d, f"{direction} {m.group(2)}", is_range=False)


def _try_weekend(text):
    """last weekend / this weekend / next weekend  (Saturday + Sunday)"""
    m = re.search(r"\b(last|this|next)\s+weekend\b", text, re.IGNORECASE)
    if not m:
        return None
    which = m.group(1).lower()
    saturday = _week_start(_today()) + timedelta(days=5)
    start = saturday + timedelta(days={"last": -7, "this": 0, "next": 7}[which])
    return _result(m.group(0), start, start + timedelta(days=1), f"{which} weekend")


def _try_ago(text):
    """3 days ago / two weeks ago / 2 months ago / a year ago"""
    m = re.search(r"\b" + _NUM_RE + r"\s+(day|week|month|year)s?\s+ago\b", text, re.IGNORECASE)
    if not m:
        return None
    n = _word_to_num(m.group(1)) or 1
    unit = m.group(2).lower()
    today = _today()
    if unit == "day":
        target = today - timedelta(days=n)
    elif unit == "week":
        target = today - timedelta(weeks=n)
    elif unit == "month":
        target = _add_months(today, -n)
    else:
        target = _add_months(today, -12 * n)
    start, end = _period_containing(target, unit)
    return _result(m.group(0), start, end, f"{n} {unit}(s) ago", is_range=(unit != "day"))


def _try_in_n_units(text):
    """in 3 days / in two weeks / in a month"""
    m = re.search(r"\bin\s+" + _NUM_RE + r"\s+(day|week|month|year)s?\b", text, re.IGNORECASE)
    if not m:
        return None
    n = _word_to_num(m.group(1)) or 1
    unit = m.group(2).lower()
    today = _today()
    if unit == "day":
        target = today + timedelta(days=n)
    elif unit == "week":
        target = today + timedelta(weeks=n)
    elif unit == "month":
        target = _add_months(today, n)
    else:
        target = _add_months(today, 12 * n)
    start, end = _period_containing(target, unit)
    return _result(m.group(0), start, end, f"in {n} {unit}(s)", is_range=(unit != "day"))


def _try_bare_weekday(text, direction=None):
    """
    'on Friday', 'Friday at 4 pm'. Full singular names only, so recurring habits
    like 'on Mondays' are NOT dated. Always a different day than today.
    """
    m = re.search(
        r"\b(monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b",
        text, re.IGNORECASE,
    )
    if not m:
        return None
    target = WEEKDAY_MAP[m.group(1).lower()]
    today = _today()
    if direction == "past":
        delta = -((today.weekday() - target) % 7 or 7)
    else:  # future, or unknown: look ahead
        delta = (target - today.weekday()) % 7 or 7
    d = today + timedelta(days=delta)
    return _result(m.group(0), d, d, m.group(1).lower(), is_range=False)


def _try_day_month(text, direction=None):
    """8 February / 8th of February 2025 / 15 Mar, 2025  (day first)"""
    m = re.search(
        r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(?:of\s+)?" + _MONTH_RE
        + r"\b\.?(?:,?\s+((?:19|20)\d{2}))?",
        text, re.IGNORECASE,
    )
    if not m:
        return None
    day = int(m.group(1))
    month = _parse_month_token(m.group(2))
    if m.group(3):
        d = _build_date(int(m.group(3)), month, day)
    else:
        d = _resolve_year(month, day, direction)
    if not d:
        return None
    return _result(m.group(0), d, d, "specific date", is_range=False)


def _try_year_only(text):
    """in 2024 / during 2023"""
    m = re.search(r"\b(?:in|during|of)\s+((?:19|20)\d{2})\b", text, re.IGNORECASE)
    if not m:
        return None
    year = int(m.group(1))
    return _result(m.group(0), date(year, 1, 1), date(year, 12, 31), "whole year")

# ── time extraction ──────────────────────────────────────────────────────────
# A time is either 12-hour with am/pm ("4pm", "4:30 p.m.") or 24-hour with a
# colon ("16:30"). A bare number like "8" or "15" is never a time.
_TIME_RE = re.compile(
    r"(?<![\d:/-])"
    r"(?:"
    r"(?P<h12>(?:0?[1-9]|1[0-2]))(?::(?P<m12>[0-5]\d))?\s*(?P<mer>[ap])\.?m\b\.?"   # 4pm / 4:30 p.m.
    r"|"
    r"(?P<h24>(?:[01]?\d|2[0-3])):(?P<m24>[0-5]\d)"                                  # 16:30
    r")"
    r"(?![\d:/])",
    re.IGNORECASE,
)


def extract_time(text) -> dict:
    """First clock time in the text as 'HH:MM' (24-hour), or no time."""
    m = _TIME_RE.search(text)
    if not m:
        return {"time": None, "time_raw": None, "has_time": False}
    if m.group("h12"):
        h = int(m.group("h12")) % 12 + (12 if m.group("mer").lower() == "p" else 0)
        mi = int(m.group("m12") or 0)
    else:
        h, mi = int(m.group("h24")), int(m.group("m24"))
    return {"time": f"{h:02d}:{mi:02d}", "time_raw": m.group(0).strip(), "has_time": True}


def merge_time(result: dict, text: str) -> dict:
    """
    Attach a time to a date result, but only for a single date. A date range
    never carries a time, so ranges are left without one.
    """
    result.update({"time": None, "time_raw": None, "has_time": False, "datetime": None})
    d_from, d_to = result.get("date_from"), result.get("date_to")
    if not d_from or d_from != d_to:
        return result
    t = extract_time(text)
    result.update(t)
    if t["has_time"]:
        result["datetime"] = f"{d_from}T{t['time']}"
        result["is_future"] = datetime.fromisoformat(result["datetime"]) > datetime.now()
    return result


# ── main pipeline ─────────────────────────────────────────────────────────────

def extract_date_range(text) -> dict:
    direction = _infer_direction(text)
    handlers = [
        _try_explicit_range,
        _try_last_n_units,
        _try_next_n_units,
        _try_ago,
        _try_in_n_units,
        _try_weekend,
        _try_singular_relative,
        _try_specific_weekday,
        partial(_try_bare_weekday, direction=direction),
        _try_iso_date,
        partial(_try_day_month, direction=direction),
        partial(_try_named_month, direction=direction),
        _try_year_only,
    ]
    for handler in handlers:
        result = handler(text)
        if result:
            result["matched"] = True
            return merge_time(result, text)

    # No date, but there may still be a time ("remind me at 4pm") -> assume today
    no_date = {
        "raw_match": None,
        "label":     "no date found",
        "date_from": None,
        "date_to":   None,
        "is_range":  False,
        "is_future": False,
        "matched":   False,
    }
    t = extract_time(text)
    if t["has_time"]:
        today = _today().isoformat()
        no_date.update(date_from=today, date_to=today, label="today (time only)", is_range=False)
    no_date = merge_time(no_date, text)
    return no_date


def extract_topic_keywords(text):
    STOPWORDS = {
        "what", "did", "i", "say", "about", "when", "was", "is", "are", "do",
        "did", "have", "has", "tell", "me", "my", "the", "a", "an", "in",
        "on", "at", "for", "to", "of", "and", "or", "with", "from", "by",
        "that", "this", "those", "these", "which", "who", "how", "why",
        "last", "next", "this", "past", "recent", "show", "find", "get",
        "remember", "recall", "anything", "something", "everything",
        "week", "month", "year", "day", "today", "yesterday", "tomorrow",
        "morning", "evening", "tonight", "time",
    }
    # Remove punctuation, lowercase, split
    text = _TIME_RE.sub(" ", text)
    cleaned = re.sub(r"[^\w\s]", " ", text.lower())
    tokens  = cleaned.split()
    keywords = [t for t in tokens if t not in STOPWORDS and len(t) > 2 and not t.isdigit()]
    # Deduplicate while preserving order
    result = list(dict.fromkeys(keywords).keys())
    return result


def extract_labels(text):
    classifier = MessageClassifier()
    labels = classifier.get_category_labels(text)
    return labels


def detect_intent(text) :
    """
    intent can be of 3 types:
    - summarize
    - recall
    - memorize
    """
    lower = text.lower()
    if any(w in lower for w in ["summar", "overview", "recap", "digest"]):
        intent = "summarize"
    elif any(w in lower for w in ["what", "when", "where", "who", "how", "find", "show", "recall", "remember", '?']):
        intent = "recall"
    else:
        intent = "memorize"
    return intent


def parse_query(text):
    """
    Full query parser combining date extraction + topic keywords + categorization labels.

    Returns:
    {
        "original_query" ,
        "date"           : { raw_match, label, date_from, date_to, time, datetime, ... },
        "topics"         : [ "exams", "data science", ... ],
        "labels"         : [ "label1", "label2", ... ],
        "intent"         : "recall" | "summarize" | "delete" | "log"
    }
    """
    
    return {
        "original_query": text,
        "date":   extract_date_range(text),
        "topics": extract_topic_keywords(text),
        "labels": extract_labels(text),
        "intent": detect_intent(text),
    }