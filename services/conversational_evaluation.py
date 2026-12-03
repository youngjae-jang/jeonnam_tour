"""Offline conversational-query retrieval evaluation against approved catalog IDs.

Questions are synthetic templates built from known unique place names; they are
not actual user logs and cannot establish LLM answer factuality. This evaluator
does not invoke OpenAI, remote APIs or write to disk.
"""
from __future__ import annotations

from dataclasses import dataclass

from services.tour_catalog import TourCatalog


@dataclass(frozen=True)
class QueryCase:
    question: str
    expected_id: str
    region: str
    pattern: str


@dataclass(frozen=True)
class QueryCheck:
    question: str
    expected_id: str
    first_id: str
    region: str
    pattern: str
    top1: bool
    top5: bool
    source_safe: bool
    region_safe: bool
    failure_reason: str


def make_conversational_cases(catalog: TourCatalog, limit: int = 30) -> tuple[QueryCase, ...]:
    """Create up to 30 deterministic question variants without invented places."""
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 90:
        raise ValueError("평가 문항 수는 1~90이어야 합니다.")
    frame = catalog.dataframe()
    valid = frame.assign(
        _title=frame["title"].fillna("").astype(str).str.strip(),
        _region=frame["region"].fillna("").astype(str).str.strip(),
    )
    valid = valid[(valid["_title"] != "") & (valid["_region"] != "") &
                  (valid["_region"] != "지역 미상")]
    counts = valid["_title"].value_counts()
    valid = valid[valid["_title"].map(counts).eq(1)]
    valid = valid.sort_values(["_title", "contentid"], kind="stable")
    cases = []
    # Interleave variants across destinations to avoid selecting only one place.
    for _, row in valid.iterrows():
        title, region, cid = row["_title"], row["_region"], str(row["contentid"])
        cases.extend((
            QueryCase(f"{region}에 있는 {title}에 대해 알려줘", cid, region, "설명 질문"),
            QueryCase(f"{title}는 어디에 있나요?", cid, region, "위치 질문"),
            QueryCase(f"{region} 여행에서 {title}를 추천해줘", cid, region, "여행 질문"),
        ))
        if len(cases) >= limit:
            break
    return tuple(cases[:limit])


def evaluate_conversational_queries(catalog: TourCatalog, limit: int = 30) -> list[QueryCheck]:
    """Test retrieval for generated questions, with approved-ID/region checks."""
    allowed = set(catalog.dataframe()["contentid"].astype(str))
    results = []
    for case in make_conversational_cases(catalog, limit):
        ranked = catalog.search(case.question, regions=[case.region], limit=5)
        hits = ranked.rows["contentid"].astype(str).tolist()
        first = hits[0] if hits else ""
        is_allowed = all(cid in allowed for cid in hits)
        is_region_safe = all(str(region) == case.region for region in ranked.rows["region"])
        top1 = first == case.expected_id
        top5 = case.expected_id in hits
        if not is_allowed:
            reason = "승인되지 않은 ID 반환"
        elif not is_region_safe:
            reason = "지역 필터 위반"
        elif not hits:
            reason = "검색 결과 없음"
        elif not top5:
            reason = "기대 관광지 Top-5 누락"
        elif not top1:
            reason = "순위 오류(Top-5 내 존재)"
        else:
            reason = "정상"
        results.append(QueryCheck(case.question, case.expected_id, first, case.region,
                                  case.pattern, top1, top5, is_allowed, is_region_safe,
                                  reason))
    return results


def summarize_conversational(rows: list[QueryCheck]) -> dict[str, float | int | bool]:
    n = len(rows)
    return {
        "cases": n,
        "top1_percent": round(sum(x.top1 for x in rows) * 100 / n, 1) if n else 0.0,
        "top5_percent": round(sum(x.top5 for x in rows) * 100 / n, 1) if n else 0.0,
        "failure_count": sum(x.failure_reason != "정상" for x in rows),
        "all_approved": all(x.source_safe for x in rows),
        "all_in_region": all(x.region_safe for x in rows),
    }
