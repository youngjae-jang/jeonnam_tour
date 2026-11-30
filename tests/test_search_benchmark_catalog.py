"""Check all 20 pre-agreed search evaluation questions are grounded in source IDs."""
import json
from pathlib import Path

from config import DATA_FILE, EXCLUDED_TOUR_IDS
from services.tour_data import load_tours, service_tours


def test_benchmark_catalog_has_twenty_distinct_cases():
    cases = json.loads(Path(__file__).with_name("search_benchmark_cases.json").read_text(encoding="utf-8"))
    assert len(cases) == 20
    assert {case["id"] for case in cases} == {f"T{i:02d}" for i in range(1, 21)}
    assert all(case["question"] and case["type"] for case in cases)
    assert {case["status"] for case in cases} == {"confirmed", "review_required"}


def test_confirmed_reference_ids_exist_in_service_data():
    cases = json.loads(Path(__file__).with_name("search_benchmark_cases.json").read_text(encoding="utf-8"))
    raw = load_tours(DATA_FILE)
    approved_ids = set(service_tours(raw)["contentid"].astype(str))
    assert len(approved_ids) == 579
    assert not approved_ids.intersection(EXCLUDED_TOUR_IDS)
    for case in cases:
        for contentid in case["confirmed_ids"]:
            assert contentid in approved_ids, (case["id"], contentid)
