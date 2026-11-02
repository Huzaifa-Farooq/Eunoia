from datetime import date
from unittest.mock import patch

import pytest

from app.pipelines.query_parser import query_parser as qp


TODAY = date(2026, 11, 2)

CASES = [
    ("I have a dentist appointment with Dr. Hamid on Friday at 4 pm, and I need to remember to bring my insurance card.", "memorize", "2026-11-06", "2026-11-06"),
    ("What did I do on Friday?", "recall", "2026-10-30", "2026-10-30"),
    ("What do I have on Friday?", "recall", "2026-11-06", "2026-11-06"),
    ("Watched Interstellar again last weekend with my cousins.", "memorize", "2026-10-31", "2026-11-01"),
    ("What are we doing this weekend?", "recall", "2026-11-07", "2026-11-08"),
    ("I met Sara 3 days ago.", "memorize", "2026-10-30", "2026-10-30"),
    ("I met Sara 2 weeks ago.", "memorize", "2026-10-19", "2026-10-25"),
    ("The exam is in 3 days.", "memorize", "2026-11-05", "2026-11-05"),
    ("Planning a trip to Lahore in December with Usman.", "memorize", "2026-12-01", "2026-12-31"),
    ("What did I do in March?", "recall", "2026-03-01", "2026-03-31"),
    ("What did I do in December?", "recall", "2025-12-01", "2025-12-31"),
    ("My birthday party was on 8 February 2025.", "memorize", "2025-02-08", "2025-02-08"),
    ("The visa interview was on March 15, 2025.", "memorize", "2025-03-15", "2025-03-15"),
    ("We met on Sep 5, 2025.", "memorize", "2025-09-05", "2025-09-05"),
    ("We met on 5th Sep, 2025.", "memorize", "2025-09-05", "2025-09-05"),
    ("What did I do in 2024?", "recall", "2024-01-01", "2024-12-31"),
    ("Yesterday I met my FYP supervisor.", "memorize", "2026-11-01", "2026-11-01"),
    ("I stopped drinking sugar last month.", "memorize", "2026-10-01", "2026-10-31"),
    # must NOT produce a date
    ("I may buy a new laptop soon.", "memorize", None, None),
    ("I started going to the gym, mostly leg day on Mondays and cardio on Thursdays.", "memorize", None, None),
    ("I bought a new laptop for 240000 rupees and the warranty lasts two years.", "memorize", None, None),
    ("I am trying to sleep by 11 pm every night and take vitamin D each morning.", "memorize", None, None),
    ("The march of progress is slow.", "memorize", None, None),
]


@pytest.mark.parametrize("text,operation,date_from,date_to", CASES)
def test_extract_date_range(text, operation, date_from, date_to):
    with patch.object(qp, "_today", return_value=TODAY):
        result = qp.extract_date_range(text)
    got = (result["date_from"], result["date_to"]) if result["matched"] else (None, None)
    assert got == (date_from, date_to)
