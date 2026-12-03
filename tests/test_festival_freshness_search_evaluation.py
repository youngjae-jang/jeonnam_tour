"""Regression checks for festival snapshot coverage and offline retrieval baseline."""
from datetime import date

from config import DATA_FILE, EXCLUDED_TOUR_IDS
from services.festival_service import Festival, festival_snapshot_overview
from services.search_evaluation import generate_exact_title_cases, evaluate_retrieval, summarize_retrieval
from services.tour_catalog import TourCatalog


def _festival(start, end):
    return Festival("1", "모의 축제", "전남 여수시", "여수시", "전남", start, end)


def test_historical_snapshot_and_date_boundaries():
    festival = _festival(date(2026, 1, 1), date(2026, 12, 31))
    past = festival_snapshot_overview((festival,), as_of=date(2027, 1, 1))
    assert past["count"] == 1
    assert past["historical_only"] is True
    assert past["remaining"] == 0
    current = festival_snapshot_overview((festival,), as_of=date(2026, 12, 31))
    assert current["historical_only"] is False
    assert current["remaining"] == 1
    empty = festival_snapshot_overview((), as_of=date(2026, 1, 1))
    assert empty["historical_only"] is True and empty["count"] == 0


def test_exact_title_offline_evaluation_is_repeatable_and_source_safe():
    catalog = TourCatalog.from_csv(DATA_FILE)
    cases = generate_exact_title_cases(catalog, limit=5)
    assert len(cases) == 5
    assert len({query for query, _ in cases}) == 5
    assert not ({cid for _, cid in cases} & EXCLUDED_TOUR_IDS)
    assert cases == generate_exact_title_cases(catalog, limit=5)
    rows = evaluate_retrieval(catalog, limit=5)
    result = summarize_retrieval(rows)
    assert result["cases"] == 5
    assert result["source_safe"] is True
    assert all(row.expected_id not in EXCLUDED_TOUR_IDS for row in rows)
    assert all(0 <= result[key] <= 100 for key in ("top1_percent", "top5_percent"))


def test_evaluation_bad_limit_and_empty_summary():
    catalog = TourCatalog.from_csv(DATA_FILE)
    for limit in (0, -1, 101, True):
        try:
            generate_exact_title_cases(catalog, limit=limit)
        except ValueError:
            pass
        else:
            raise AssertionError(f"bad limit accepted: {limit}")
    result = summarize_retrieval([])
    assert result["cases"] == 0
    assert result["source_safe"] is True
