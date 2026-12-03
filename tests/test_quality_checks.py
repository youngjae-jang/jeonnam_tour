"""Tests for read-only quality report: no HTTP, OpenAI, or local DB required."""
from datetime import date

import pandas as pd

from services.quality_checks import build_quality_report, quality_counts


def catalog():
    return pd.DataFrame([
        {"contentid": "100", "title": "여수해변", "region": "여수시",
         "category": "자연", "latitude": 34.7, "longitude": 127.7,
         "addr1": "전남 여수시", "firstimage": "https://example.org/a.jpg",
         "description": "해변 소개"},
        {"contentid": "101", "title": "순천공원", "region": "순천시",
         "category": "자연", "latitude": None, "longitude": None,
         "addr1": "", "firstimage": "", "description": None},
    ])


def by_name(report, name):
    return next(row for row in report if row["점검 항목"] == name)


def test_quality_report_detects_missing_details_and_coords(tmp_path):
    festival = tmp_path / "festivals_region_2026.csv"
    festival.write_text("contentid,title\n1,test\n", encoding="utf-8")
    report = build_quality_report(catalog(), festival_file=festival,
                                  today=date(2027, 1, 1), api_key_present=True)
    assert by_name(report, "관광지 데이터")["상태"] == "정상"
    assert by_name(report, "관광지 데이터 품질")["상태"] == "주의"
    assert by_name(report, "상세설명 누락")["상태"] == "주의"
    assert "1건" in by_name(report, "상세설명 누락")["결과"]
    assert by_name(report, "축제 데이터")["상태"] == "주의"
    assert by_name(report, "AI 검색 설정")["상태"] == "설정됨"
    assert by_name(report, "주변 맛집 설정")["상태"] == "미설정"
    assert quality_counts(report)["주의"] >= 2


def test_quality_report_missing_file_and_missing_columns(tmp_path):
    report = build_quality_report(catalog().drop(columns=["description"]),
                                  festival_file=tmp_path / "no.csv")
    assert by_name(report, "상세설명 누락")["상태"] == "주의"
    assert by_name(report, "축제 데이터")["상태"] == "주의"
    missing = build_quality_report(pd.DataFrame({"title": ["test"]}))
    assert len(missing) == 1
    assert missing[0]["상태"] == "실패"


def test_quality_report_empty_data():
    empty = catalog().iloc[:0]
    report = build_quality_report(empty)
    assert report[0]["상태"] == "실패"


def test_quality_report_does_not_mutate_catalog():
    df = catalog()
    before = df.copy(deep=True)
    build_quality_report(df, today=date(2026, 12, 3))
    pd.testing.assert_frame_equal(df, before)
