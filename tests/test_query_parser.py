from datetime import date
from unittest.mock import patch

import pytest

from app.pipelines.query_parser import query_parser as qp


TODAY = date(2026, 11, 2)

# (text, operation, date_from, date_to, time)
CASES = [
    ("I have a dentist appointment with Dr. Hamid on Friday at 4 pm, and I need to remember to bring my insurance card.", "memorize", "2026-11-06", "2026-11-06", "16:00"),
    ("What did I do on Friday?", "recall", "2026-10-30", "2026-10-30", None),
    ("What do I have on Friday?", "recall", "2026-11-06", "2026-11-06", None),
    ("Watched Interstellar again last weekend with my cousins.", "memorize", "2026-10-31", "2026-11-01", None),
    ("What are we doing this weekend?", "recall", "2026-11-07", "2026-11-08", None),
    ("I met Sara 3 days ago.", "memorize", "2026-10-30", "2026-10-30", None),
    ("I met Sara 2 weeks ago.", "memorize", "2026-10-19", "2026-10-25", None),
    ("The exam is in 3 days.", "memorize", "2026-11-05", "2026-11-05", None),
    ("Planning a trip to Lahore in December with Usman.", "memorize", "2026-12-01", "2026-12-31", None),
    ("What did I do in March?", "recall", "2026-03-01", "2026-03-31", None),
    ("What did I do in December?", "recall", "2025-12-01", "2025-12-31", None),
    ("My birthday party was on 8 February 2025.", "memorize", "2025-02-08", "2025-02-08", None),
    ("The visa interview was on March 15, 2025.", "memorize", "2025-03-15", "2025-03-15", None),
    ("We met on Sep 5, 2025.", "memorize", "2025-09-05", "2025-09-05", None),
    ("We met on 5th Sep, 2025.", "memorize", "2025-09-05", "2025-09-05", None),
    ("What did I do in 2024?", "recall", "2024-01-01", "2024-12-31", None),
    ("Yesterday at 3 PM I met my FYP supervisor.", "memorize", "2026-11-01", "2026-11-01", "15:00"),
    ("I stopped drinking sugar last month.", "memorize", "2026-10-01", "2026-10-31", None),
    # must NOT produce a date (and therefore no time)
    ("I may buy a new laptop soon.", "memorize", None, None, None),
    ("I started going to the gym, mostly leg day on Mondays and cardio on Thursdays.", "memorize", None, None, None),
    ("I bought a new laptop for 240000 rupees and the warranty lasts two years.", "memorize", None, None, None),
    ("The march of progress is slow.", "memorize", None, None, None),
    # extra time cases: 24-hour, minutes, am, and a range (never gets a time)
    ("Team standup tomorrow at 09:30.", "memorize", "2026-11-03", "2026-11-03", "09:30"),
    ("Gym session on Thursday at 6:45 am.", "memorize", "2026-11-05", "2026-11-05", "06:45"),
    ("Flight on 20 December 2026 at 23:50.", "memorize", "2026-12-20", "2026-12-20", "23:50"),
    ("Workshop in December at 5pm.", "memorize", "2026-12-01", "2026-12-31", None),
    ("Camping last weekend, left at 7 am.", "memorize", "2026-10-31", "2026-11-01", None),
]


@pytest.mark.parametrize("text,operation,date_from,date_to,time", CASES)
def test_extract_date_range(text, operation, date_from, date_to, time):
    with patch.object(qp, "_today", return_value=TODAY):
        result = qp.extract_date_range(text)
    got = (result["date_from"], result["date_to"]) if result["matched"] else (None, None)
    assert got == (date_from, date_to)
    assert result["time"] == time
    # datetime is set exactly when a time is set
    if time:
        assert result["datetime"] == f"{date_from}T{time}"
    else:
        assert result["datetime"] is None