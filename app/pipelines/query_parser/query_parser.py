import re
from datetime import date, datetime, timedelta
from calendar import monthrange
from typing import Optional
from app.ai.classifier import MessageClassifier


# ── helpers ──────────────────────────────────────────────────────────────────

MONTH_MAP: dict[str, int] = {
    "january": 1,  "jan": 1,
    "february": 2, "feb": 2,
    "march": 3,    "mar": 3,
    "april": 4,    "apr": 4,
    "may": 5,
    "june": 6,     "jun": 6,
    "july": 7,     "jul": 7,
    "august": 8,   "aug": 8,
    "september": 9,"sep": 9, "sept": 9,
    "october": 10, "oct": 10,
    "november": 11,"nov": 11,
    "december": 12,"dec": 12,
}

WEEKDAY_MAP: dict[str, int] = {
    "monday": 0, "mon": 0,
    "tuesday": 1, "tue": 1, "tues": 1,
    "wednesday": 2, "wed": 2,
    "thursday": 3, "thu": 3, "thur": 3, "thurs": 3,
    "friday": 4, "fri": 4,
    "saturday": 5, "sat": 5,
    "sunday": 6, "sun": 6,
}

NUMBER_WORDS: dict[str, int] = {
    "a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4,
    "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "eleven": 11, "twelve": 12,
}


def _today() -> date:
    return date.today()


def _word_to_num(token: str) -> Optional[int]:
    """Convert digit string or word number to int."""
    token = token.strip().lower()
    if token.isdigit():
        return int(token)
    return NUMBER_WORDS.get(token)


def _month_start(d: date) -> date:
    return d.replace(day=1)


def _month_end(d: date) -> date:
    return d.replace(day=monthrange(d.year, d.month)[1])


def _week_start(d: date) -> date:
    return d - timedelta(days=d.weekday())          # Monday


def _week_end(d: date) -> date:
    return _week_start(d) + timedelta(days=6)       # Sunday


def _year_start(d: date) -> date:
    return d.replace(month=1, day=1)


def _year_end(d: date) -> date:
    return d.replace(month=12, day=31)


def _add_months(d: date, months: int) -> date:
    """Add (or subtract) N months, clamping day to month end."""
    month = d.month - 1 + months
    year = d.year + month // 12
    month = month % 12 + 1
    day = min(d.day, monthrange(year, month)[1])
    return d.replace(year=year, month=month, day=day)


def _parse_month_token(token: str) -> Optional[int]:
    return MONTH_MAP.get(token.lower().rstrip("."))


def _parse_day(token: str) -> Optional[int]:
    """Parse day token like '8', '8th', '21st' -> int."""
    token = re.sub(r"(st|nd|rd|th)$", "", token.strip())
    return int(token) if token.isdigit() else None


def _build_date(year: int, month: int, day: int) -> Optional[date]:
    try:
        return date(year, month, day)
    except ValueError:
        return None


# ── result dataclass (plain dict for simplicity) ─────────────────────────────

def _result(
    raw: str,
    date_from: Optional[date],
    date_to: Optional[date],
    label: str,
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

def _try_last_n_units(text: str) -> Optional[dict]:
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


def _try_next_n_units(text: str) -> Optional[dict]:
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


def _try_singular_relative(text: str) -> Optional[dict]:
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


def _try_explicit_range(text: str) -> Optional[dict]:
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

    return None


def _try_named_month(text: str) -> Optional[dict]:
    """
    February / February 2024 / Feb 2024  → whole month range
    February 8                           → single day
    February 8 2024
    """
    today = _today()

    # Month Year (4-digit) → whole month.  Must run BEFORE Month Day to avoid
    # "October 2024" being parsed as "October 20" day.
    pat_mon_year = re.compile(
        r"\b(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|"
        r"jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|"
        r"nov(?:ember)?|dec(?:ember)?)"
        r"\.?\s+(\d{4})\b",
        re.IGNORECASE,
    )
    m = pat_mon_year.search(text)
    if m:
        mn = _parse_month_token(m.group(1))
        yr = int(m.group(2))
        df = _build_date(yr, mn, 1)
        if df:
            dt = _month_end(df)
            return _result(m.group(0), df, dt, "whole month")

    # Month Day [Year]  (1-2 digit day, optional 4-digit year)
    pat_day = re.compile(
        r"\b(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|"
        r"jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|"
        r"nov(?:ember)?|dec(?:ember)?)"
        r"\.?\s+(\d{1,2})(?:st|nd|rd|th)?(?:\s+(\d{4}))?",
        re.IGNORECASE,
    )
    m = pat_day.search(text)
    if m:
        mn  = _parse_month_token(m.group(1))
        day = int(m.group(2))
        yr  = int(m.group(3)) if m.group(3) else today.year
        d   = _build_date(yr, mn, day)
        if d:
            return _result(m.group(0), d, d, "specific date", is_range=False)

    # Month only (no year, no day) → whole month this year
    pat_mon = re.compile(
        r"\b(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|"
        r"jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|"
        r"nov(?:ember)?|dec(?:ember)?)"
        r"\.?\b",
        re.IGNORECASE,
    )
    m = pat_mon.search(text)
    if m:
        mn = _parse_month_token(m.group(1))
        df = _build_date(today.year, mn, 1)
        dt = _month_end(df)
        if df:
            return _result(m.group(0), df, dt, "whole month")

    return None


def _try_iso_date(text: str) -> Optional[dict]:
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


def _try_specific_weekday(text: str) -> Optional[dict]:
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
    # "this" → nearest occurrence in current week
    d = today + timedelta(days=diff)
    return _result(m.group(0), d, d, f"{direction} {m.group(2)}", is_range=False)


# ── main pipeline ─────────────────────────────────────────────────────────────

# Priority order matters: more specific patterns before general ones
HANDLERS = [
    _try_explicit_range,       # "Feb 8 to Sep 29"   — must run before named_month
    _try_last_n_units,         # "last 2 months"
    _try_next_n_units,         # "next 3 weeks"
    _try_singular_relative,    # "yesterday", "next month"
    _try_specific_weekday,     # "last Monday"
    _try_iso_date,             # "2025-04-18"
    _try_named_month,          # "February 8" or "February 2024"
]


def extract_date_range(text: str) -> dict:
    """
    Main entry point.

    Returns a dict with keys:
      raw_match  : the matched substring
      label      : human-readable description
      date_from  : ISO date string  (start of range)
      date_to    : ISO date string  (end of range)
      is_range   : True if a period, False if a single day
      is_future  : True if date_from is after today
      matched    : True if any date expression was found
    """
    for handler in HANDLERS:
        result = handler(text)
        if result:
            result["matched"] = True
            return result

    return {
        "raw_match": None,
        "label":     "no date found",
        "date_from": None,
        "date_to":   None,
        "is_range":  False,
        "is_future": False,
        "matched":   False,
    }


def extract_topic_keywords(text: str) -> list[str]:
    """
    Lightweight keyword extractor using stopword removal + noun heuristics.
    No spaCy required. Good enough for M4 recall queries.
    """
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
    cleaned = re.sub(r"[^\w\s]", " ", text.lower())
    tokens  = cleaned.split()
    keywords = [t for t in tokens if t not in STOPWORDS and len(t) > 2 and not t.isdigit()]
    # Deduplicate while preserving order
    seen = set()
    result = []
    for kw in keywords:
        if kw not in seen:
            seen.add(kw)
            result.append(kw)
    return result


def extract_labels(text):
    classifier = MessageClassifier()
    labels = classifier.get_category_labels(text)
    return labels


def detect_intent(text: str) -> str:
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


def parse_query(text: str) -> dict:
    """
    Full query parser combining date extraction + topic keywords + categorization labels.

    Returns:
    {
        "original_query" : str,
        "date"           : { raw_match, label, date_from, date_to, ... },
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


# ── pretty printer ────────────────────────────────────────────────────────────

def _fmt(result: dict) -> str:
    d = result["date"]
    lines = [
        f"  Query   : {result['original_query']}",
        f"  Intent  : {result['intent']}",
        f"  Topics  : {result['topics']}",
        f"  Matched : {d['raw_match']!r}  ({d['label']})",
        f"  From    : {d['date_from']}",
        f"  To      : {d['date_to']}",
        f"  Future? : {d['is_future']}",
        f"  Range?  : {d['is_range']}",
    ]
    return "\n".join(lines)
