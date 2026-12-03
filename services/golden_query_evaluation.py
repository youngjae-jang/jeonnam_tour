"""Reviewable, CSV-imported tourism question benchmark and source-ID audit.

No OpenAI or other external API calls. The imported file is not retained and
the evaluator does not modify the source catalog.
"""
from __future__ import annotations

import csv
from dataclasses import dataclass
from io import StringIO
import re

from services.tour_catalog import TourCatalog

MAX_FILE_BYTES = 64 * 1024
MAX_CASES = 100
EXPECTED_COLUMNS = ("question", "expected_contentid", "region")


@dataclass(frozen=True)
class GoldenQuestion:
    question: str
    expected_contentid: str
    region: str


@dataclass(frozen=True)
class GoldenResult:
    question: str
    region: str
    expected_contentid: str
    first_contentid: str
    top1: bool
    top5: bool
    approved_only: bool
    region_safe: bool
    reason: str


def parse_golden_csv(data: bytes, catalog: TourCatalog) -> tuple[GoldenQuestion, ...]:
    """Reject malformed, oversized, ambiguous and unapproved evaluation rows."""
    if not isinstance(data, bytes) or len(data) > MAX_FILE_BYTES:
        raise ValueError("CSV 파일은 64KB 이하여야 합니다.")
    try:
        raw = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError("CSV 인코딩은 UTF-8이어야 합니다.") from exc
    try:
        reader = csv.DictReader(StringIO(raw, newline=""), strict=True)
        if reader.fieldnames is None or tuple(reader.fieldnames) != EXPECTED_COLUMNS:
            raise ValueError("컬럼은 question,expected_contentid,region 순서여야 합니다.")
        records = list(reader)
    except (csv.Error, UnicodeError) as exc:
        raise ValueError("CSV 내용을 읽을 수 없습니다.") from exc
    if not 1 <= len(records) <= MAX_CASES:
        raise ValueError("평가 질문은 1~100건이어야 합니다.")

    cases: list[GoldenQuestion] = []
    seen = set()
    for i, row in enumerate(records, start=2):
        if None in row or any(row.get(key) is None for key in EXPECTED_COLUMNS):
            raise ValueError(f"{i}행의 컬럼 개수가 올바르지 않습니다.")
        question = row["question"].strip()
        cid = row["expected_contentid"].strip()
        region = row["region"].strip()
        if not question or len(question) > 300 or any(ord(c) < 32 for c in question):
            raise ValueError(f"{i}행 질문이 비어 있거나 형식이 잘못되었습니다.")
        if len(cid) > 60 or not cid or not cid.isdigit():
            raise ValueError(f"{i}행 기대 관광지 ID가 올바르지 않습니다.")
        if len(region) > 80:
            raise ValueError(f"{i}행 지역명이 너무 깁니다.")
        record = catalog.get(cid)
        if record is None:
            raise ValueError(f"{i}행 기대 ID가 승인 관광지 목록에 없습니다: {cid}")
        if region and record.region != region:
            raise ValueError(f"{i}행의 지역과 기대 관광지 지역이 일치하지 않습니다.")
        key = (question.casefold(), cid, region)
        if key in seen:
            raise ValueError(f"{i}행에 중복 질문이 있습니다.")
        seen.add(key)
        cases.append(GoldenQuestion(question, cid, region))
    return tuple(cases)


def evaluate_golden_questions(catalog: TourCatalog,
                              cases: tuple[GoldenQuestion, ...]) -> list[GoldenResult]:
    """Search local approved records only, without calling the LLM."""
    if not 1 <= len(cases) <= MAX_CASES:
        raise ValueError("평가 질문은 1~100건이어야 합니다.")
    allowed = set(catalog.dataframe()["contentid"].astype(str))
    rows = []
    for case in cases:
        record = catalog.get(case.expected_contentid)
        if record is None or (case.region and record.region != case.region):
            raise ValueError("승인 관광지 및 지역 확인에 실패했습니다.")
        ranked = catalog.search(case.question,
                                regions=[case.region] if case.region else None, limit=5)
        hits = ranked.rows["contentid"].astype(str).tolist()
        first = hits[0] if hits else ""
        top1, top5 = first == case.expected_contentid, case.expected_contentid in hits
        approved_only = all(cid in allowed for cid in hits)
        region_safe = not case.region or all(
            str(r) == case.region for r in ranked.rows["region"].tolist()
        )
        if not approved_only:
            reason = "승인되지 않은 ID"
        elif not region_safe:
            reason = "지역 범위 위반"
        elif not hits:
            reason = "검색 결과 없음"
        elif not top5:
            reason = "Top-5 기대 ID 누락"
        elif not top1:
            reason = "Top-1 순위 오류"
        else:
            reason = "정상"
        rows.append(GoldenResult(case.question, case.region, case.expected_contentid,
                                 first, top1, top5, approved_only, region_safe, reason))
    return rows


def summary_golden(results: list[GoldenResult]) -> dict[str, float | int | bool]:
    n = len(results)
    return {
        "cases": n,
        "top1_percent": round(100 * sum(r.top1 for r in results) / n, 1) if n else 0.0,
        "top5_percent": round(100 * sum(r.top5 for r in results) / n, 1) if n else 0.0,
        "failure_count": sum(r.reason != "정상" for r in results),
        "safe": all(r.approved_only and r.region_safe for r in results),
    }


# This is a reference integrity test, NOT semantic factuality verification.
_ID_MARKER = re.compile(r"\b(?:contentid|ID)\s*[:=#]?\s*(\d{3,15})\b", flags=re.I)


def audit_answer_references(answer: str, source_ids: set[str]) -> dict[str, object]:
    """Find fabricated IDs explicitly marked in a generated answer."""
    found = tuple(dict.fromkeys(_ID_MARKER.findall(str(answer))))
    unexpected = tuple(cid for cid in found if cid not in source_ids)
    return {"referenced_ids": found, "unexpected_ids": unexpected,
            "status": "검토 필요" if unexpected else "ID 기준 통과"}
