"""Regression tests for offline natural-query evaluation and safety checks."""
import pytest

from config import DATA_FILE, EXCLUDED_TOUR_IDS
from services.conversational_evaluation import (
    make_conversational_cases, evaluate_conversational_queries,
    summarize_conversational, QueryCheck,
)
from services.tour_catalog import TourCatalog


@pytest.fixture(scope="module")
def catalog():
    return TourCatalog.from_csv(DATA_FILE)


def test_generated_cases_are_deterministic_and_grounded(catalog):
    cases = make_conversational_cases(catalog, limit=30)
    assert len(cases) == 30
    assert cases == make_conversational_cases(catalog, limit=30)
    assert len({case.question for case in cases}) == 30
    assert set(case.pattern for case in cases) == {"설명 질문", "위치 질문", "여행 질문"}
    for case in cases:
        expected = catalog.get(case.expected_id)
        assert expected is not None
        assert case.expected_id not in EXCLUDED_TOUR_IDS
        assert expected.region == case.region
        assert expected.title in case.question


def test_natural_query_evaluation_returns_grounded_failures(catalog):
    rows = evaluate_conversational_queries(catalog, limit=6)
    assert len(rows) == 6
    summary = summarize_conversational(rows)
    assert summary["cases"] == 6
    assert summary["all_approved"]
    assert summary["all_in_region"]
    assert 0 <= summary["top1_percent"] <= 100
    assert 0 <= summary["top5_percent"] <= 100
    assert all(row.failure_reason in (
        "정상", "승인되지 않은 ID 반환", "지역 필터 위반",
        "검색 결과 없음", "기대 관광지 Top-5 누락", "순위 오류(Top-5 내 존재)"
    ) for row in rows)


def test_bad_limit_and_empty_summary(catalog):
    for bad in (0, -1, 91, True, 1.5):
        with pytest.raises(ValueError):
            make_conversational_cases(catalog, limit=bad)
    summary = summarize_conversational([])
    assert summary["cases"] == 0
    assert summary["failure_count"] == 0


def test_failure_count_measures_issues():
    rows = [
        QueryCheck("어디", "a", "", "여수", "위치 질문", False, False, True, True, "검색 결과 없음"),
        QueryCheck("설명", "b", "b", "여수", "설명 질문", True, True, True, True, "정상"),
    ]
    result = summarize_conversational(rows)
    assert result["failure_count"] == 1
    assert result["top1_percent"] == 50
    assert result["top5_percent"] == 50
