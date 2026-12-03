"""Offline reviewed-question goldenset, input validation, and citation-ID audit."""
import pytest

from config import DATA_FILE
from services.tour_catalog import TourCatalog
from services.golden_query_evaluation import (
    parse_golden_csv, evaluate_golden_questions, summary_golden, audit_answer_references,
)


@pytest.fixture(scope="module")
def catalog():
    return TourCatalog.from_csv(DATA_FILE)


def csv_bytes(lines):
    return ("question,expected_contentid,region\n" + "\n".join(lines) + "\n").encode("utf-8-sig")


def test_reviewed_questions_import_and_evaluate(catalog):
    data = csv_bytes([
        "여수 해상케이블카는 어디에 있나요?,1997202,여수시",
        "여수 해상케이블카에 대해 알려줘,1997202,여수시",
    ])
    cases = parse_golden_csv(data, catalog)
    assert len(cases) == 2
    results = evaluate_golden_questions(catalog, cases)
    score = summary_golden(results)
    assert score["cases"] == 2
    assert score["safe"] is True
    assert 0 <= score["top1_percent"] <= 100
    assert 0 <= score["top5_percent"] <= 100


@pytest.mark.parametrize("lines", [
    [],
    ["가짜 관광지는?,999999999,여수시"],
    ["여수 해상케이블카?,1997202,목포시"],
    ["질문,1997202,여수시", "질문,1997202,여수시"],
    ["질문,1997202,여수시,여분"],
])
def test_invalid_reviewed_data_rejected(catalog, lines):
    with pytest.raises(ValueError):
        parse_golden_csv(csv_bytes(lines), catalog)


def test_malformed_encoding_or_length_rejected(catalog):
    with pytest.raises(ValueError):
        parse_golden_csv(b"\xff\xfe", catalog)
    with pytest.raises(ValueError):
        parse_golden_csv(b"x" * (64 * 1024 + 1), catalog)


def test_reference_id_audit_checks_explicit_citations_only():
    safe = audit_answer_references(
        "여수 해상케이블카 (ID 1997202) 안내", {"1997202"}
    )
    assert safe["status"] == "ID 기준 통과"
    suspect = audit_answer_references(
        "여수 관광지 (contentid=1997202) 및 다른 곳 (ID 99999999)",
        {"1997202"},
    )
    assert suspect["unexpected_ids"] == ("99999999",)
    # A source-safe ID is not a semantic fact-check of the prose.
    assert audit_answer_references("운영시간은 24시간입니다.", {"1997202"})["status"] == "ID 기준 통과"
