"""Source-grounded dashboard aggregation and usage trend regression tests."""
from dataclasses import dataclass
from datetime import date

import pandas as pd
import pytest

from services.dashboard_stats import (
    select_tours, count_by, region_category_matrix, mapped_tours,
    festival_month_counts, festival_region_counts,
)
from services.usage_store import record_event, usage_daily, model_cost_breakdown


@pytest.fixture
def tours():
    return pd.DataFrame([
        {"contentid":"1", "region":"여수", "category":"자연", "subcategory":"해변",
         "latitude":34.7, "longitude":127.7},
        {"contentid":"2", "region":"여수", "category":"문화", "subcategory":"전시",
         "latitude":None, "longitude":None},
        {"contentid":"3", "region":"순천", "category":"자연", "subcategory":"공원",
         "latitude":34.9, "longitude":127.5},
    ])


def test_filter_counts_and_cross_analysis(tours):
    filtered = select_tours(tours, regions=["여수"], categories=["자연"])
    assert filtered["contentid"].tolist() == ["1"]
    assert count_by(tours, "region").set_index("region").loc["여수", "count"] == 2
    assert region_category_matrix(tours).loc["여수", "문화"] == 1
    assert len(mapped_tours(tours)) == 2
    assert len(tours) == 3, "원본 집계를 변경해서는 안 됨"


def test_unsupported_dimension_rejected(tours):
    with pytest.raises(ValueError):
        count_by(tours, "nonexistent")


def test_empty_filtered_result(tours):
    empty = select_tours(tours, regions=["없는 지역"])
    assert empty.empty
    assert count_by(empty, "region").empty
    assert region_category_matrix(empty).empty
    assert mapped_tours(empty).empty


@dataclass(frozen=True)
class Festival:
    region: str
    area: str
    start: date
    end: date


def test_festival_cross_month_counts_once_per_month():
    items = [
        Festival("여수", "전남", date(2026, 5, 30), date(2026, 6, 2)),
        Festival("여수", "전남", date(2026, 6, 8), date(2026, 6, 9)),
        Festival("광산구", "광주", date(2026, 6, 1), date(2026, 6, 2)),
    ]
    monthly = festival_month_counts(items, area="전남").set_index("month")["events"]
    assert monthly.loc["2026-05"] == 1
    assert monthly.loc["2026-06"] == 2
    region = festival_region_counts(items, area="전남")
    assert region.iloc[0]["events"] == 2


def test_daily_usage_and_model_pricing(tmp_path):
    path = tmp_path / "usage.sqlite3"
    record_event("trip_created", path=path)
    record_event("llm_call", model="test-model", input_tokens=1000,
                 output_tokens=100, path=path)
    daily = usage_daily(path=path)
    assert sum(item["calls"] for item in daily) == 2
    assert all(len(item["date_utc"]) == 10 for item in daily)
    result = model_cost_breakdown([{
        "event_type":"llm_call", "model":"test-model",
        "calls":1, "input_tokens":1000, "output_tokens":100
    }], {"test-model": (1.0, 2.0)})
    assert result[0]["estimated_usd"] == pytest.approx(0.0012)
    assert model_cost_breakdown([{
        "event_type":"llm_call", "model":"unknown",
        "calls":1, "input_tokens":100, "output_tokens":50
    }], {})[0]["estimated_usd"] is None
