"""Offline itinerary generation tests; AI network access is never required."""
import json
import sys
import types

import pandas as pd
import pytest

from config import DATA_FILE, EXCLUDED_TOUR_IDS
from services.itinerary import (
    THEMES, distance_km, generate_itinerary, validate_itinerary,
)
from services.itinerary_ai import reorder_with_ai
from services.tour_data import load_tours, service_tours


def data():
    return service_tours(load_tours(DATA_FILE))


def selected_ids(plan):
    return [cid for day in plan.days for cid in day]


def test_damyang_history_three_days_and_no_duplicate_ids():
    approved = data()
    plan = generate_itinerary(approved, "담양군", 3, "역사·문화")
    assert len(plan.days) == 3
    assert all(len(day) <= 3 for day in plan.days)
    assert len(selected_ids(plan)) == 9
    assert len(set(selected_ids(plan))) == 9
    assert validate_itinerary(plan, approved)
    lookup = approved.set_index("contentid")
    assert all(lookup.loc[cid, "region"] == "담양군" for cid in selected_ids(plan))
    assert all(lookup.loc[cid, "cat2"] == "A0201" for cid in selected_ids(plan))


def test_region_theme_and_duration_are_hard_constraints():
    approved = data()
    plan = generate_itinerary(approved, "여수시", 2, "자연·힐링")
    assert len(plan.days) == 2
    assert len(selected_ids(plan)) == 6
    assert not set(selected_ids(plan)).intersection(EXCLUDED_TOUR_IDS)
    assert validate_itinerary(plan, approved)


def test_insufficient_venues_leave_days_unfilled_not_invented():
    plan = generate_itinerary(data(), "고흥군", 3, "가족·체험",
                              query="국립청소년우주센터")
    assert all(len(day) <= 3 for day in plan.days)
    assert set(selected_ids(plan)).issubset(set(data()["contentid"]))
    assert validate_itinerary(plan, data())


def test_out_of_scope_or_unsupported_theme_returns_no_ids():
    approved = data()
    plan = generate_itinerary(approved, "제주시", 2, "전체")
    assert len(plan.days) == 2
    assert selected_ids(plan) == []
    assert plan.warning
    with pytest.raises(ValueError):
        generate_itinerary(approved, "여수시", 0, "전체")
    with pytest.raises(ValueError):
        generate_itinerary(approved, "여수시", 4, "전체")
    with pytest.raises(ValueError):
        generate_itinerary(approved, "여수시", 2, "안전한 여행")


def test_keyword_cannot_leak_excluded_or_unrelated_ids():
    plan = generate_itinerary(data(), "담양군", 1, "전체", query="가상관광지123")
    assert selected_ids(plan) == []
    assert plan.warning
    plan2 = generate_itinerary(data(), "담양군", 1, "전체", query="담양호")
    assert "126323" not in selected_ids(plan2)


def test_distance_is_straight_line_and_no_fabricated_travel_times():
    assert distance_km((34.5, 127.5), (34.5, 127.5)) == 0
    assert 0 < distance_km((34.5, 127.5), (34.6, 127.5)) < 20


def test_ai_cannot_invent_or_duplicate_content_ids(monkeypatch):
    approved = data()
    plan = generate_itinerary(approved, "여수시", 1, "전체")
    original = selected_ids(plan)

    class FakeResponse:
        def __init__(self, days):
            self.choices = [types.SimpleNamespace(message=types.SimpleNamespace(
                content=json.dumps({"days": days})
            ))]

    def fake_openai(days):
        class Client:
            def __init__(self):
                self.chat = types.SimpleNamespace(
                    completions=types.SimpleNamespace(create=lambda **kwargs: FakeResponse(days))
                )
        monkeypatch.setitem(sys.modules, "openai", types.SimpleNamespace(OpenAI=Client))

    fake_openai([list(reversed(original))])
    updated = reorder_with_ai(plan, approved)
    assert selected_ids(updated) == list(reversed(original))
    assert validate_itinerary(updated, approved)

    fake_openai([[original[0], "999999", original[2]]])
    with pytest.raises(ValueError, match="없는 관광지"):
        reorder_with_ai(plan, approved)

    fake_openai([[original[0], original[0], original[2]]])
    with pytest.raises(ValueError):
        reorder_with_ai(plan, approved)


def test_ai_rejects_changed_day_lengths(monkeypatch):
    approved = data()
    plan = generate_itinerary(approved, "여수시", 2, "전체")
    fake = types.SimpleNamespace(
        chat=types.SimpleNamespace(
            completions=types.SimpleNamespace(
                create=lambda **kwargs: types.SimpleNamespace(
                    choices=[types.SimpleNamespace(message=types.SimpleNamespace(
                        content=json.dumps({"days": [selected_ids(plan)]})
                    ))]
                )
            )
        )
    )
    monkeypatch.setitem(sys.modules, "openai", types.SimpleNamespace(OpenAI=lambda: fake))
    with pytest.raises(ValueError, match="일정 구조"):
        reorder_with_ai(plan, approved)
