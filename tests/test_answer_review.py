"""Tests for manual evidence review, approved source IDs, privacy and export."""
from io import BytesIO

import pytest

from config import DATA_FILE
from services.tour_catalog import TourCatalog
from services.answer_review import make_review, review_summary, export_reviews_csv


@pytest.fixture(scope="module")
def catalog():
    return TourCatalog.from_csv(DATA_FILE)


def review(catalog, **kwargs):
    defaults = dict(question="여수 해상케이블카 소개", answer="여수 해상케이블카 (ID 1997202) 입니다.",
                    source_ids="1997202", fact_judgment="확인됨",
                    evidence_judgment="일치", notes="관광지 CSV 확인")
    defaults.update(kwargs)
    return make_review(catalog, **defaults)


def test_review_approved_sources_and_human_judgment(catalog):
    entry = review(catalog)
    assert entry["ID 검사"] == "명시적 ID 충돌 없음"
    assert entry["근거 일치(사람 검토)"] == "일치"
    assert review_summary([entry])["검토 건수"] == 1


def test_unknown_id_is_flagged_not_mislabeled_as_true(catalog):
    entry = review(catalog, answer="관광지 (ID 99999999)도 있습니다.",
                   fact_judgment="판단 보류", evidence_judgment="판단 보류")
    assert entry["ID 검사"] == "검토 필요"
    assert entry["출처 밖 표기 ID"] == "99999999"
    counts = review_summary([entry])
    assert counts["출처 ID 검토 필요"] == 1
    assert counts["사실 오류"] == 0


@pytest.mark.parametrize("kwargs", [
    {"source_ids": "99999999"},
    {"source_ids": ""},
    {"source_ids": "1997202,1997202"},
    {"fact_judgment": "무조건 사실"},
    {"evidence_judgment": "미확인 상태"},
    {"question": ""},
    {"answer": ""},
    {"notes": "가" * 1001},
])
def test_reject_invalid_reviews(catalog, kwargs):
    with pytest.raises(ValueError):
        review(catalog, **kwargs)


def test_csv_export_prevents_formula_execution(catalog):
    entry = review(catalog, question="=HYPERLINK(\"https://example.org\")",
                   answer="+SUM(1,2)", notes="@cmd")
    data = export_reviews_csv([entry]).decode("utf-8-sig")
    assert "'=HYPERLINK" in data
    assert "'+SUM(1,2)" in data
    assert "'@cmd" in data
    with pytest.raises(ValueError):
        export_reviews_csv([])
