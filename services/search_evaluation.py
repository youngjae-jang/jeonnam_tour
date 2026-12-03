"""Offline, reproducible exact-title retrieval baseline for approved attractions.

Cases are generated from the approved CSV rather than from an external LLM.
This baseline is NOT a measure of real-user question quality or LLM factual accuracy.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from services.tour_catalog import TourCatalog


@dataclass(frozen=True)
class RetrievalCheck:
    query: str
    expected_id: str
    first_id: str
    matched_top1: bool
    matched_top5: bool
    source_safe: bool


def generate_exact_title_cases(catalog: TourCatalog, limit: int = 30) -> tuple[tuple[str, str], ...]:
    """Use only unique, nonempty titles with an approved content ID."""
    if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= 100:
        raise ValueError("평가 문항 수는 1~100이어야 합니다.")
    rows = catalog.dataframe()
    clean = rows.assign(_name=rows["title"].fillna("").astype(str).str.strip())
    clean = clean.loc[clean["_name"].ne("")]
    # Duplicate titles cannot be treated as unambiguous truth for top-1.
    counts = clean["_name"].value_counts()
    clean = clean.loc[clean["_name"].map(counts).eq(1)]
    clean = clean.sort_values(["_name", "contentid"], kind="stable")
    return tuple((str(row["_name"]), str(row["contentid"])) for _, row in clean.head(limit).iterrows())


def evaluate_retrieval(catalog: TourCatalog, limit: int = 30) -> list[RetrievalCheck]:
    """Never calls OpenAI/network; test only local retrieval and source ID boundaries."""
    cases = generate_exact_title_cases(catalog, limit=limit)
    allowed = set(catalog.dataframe()["contentid"].astype(str))
    results = []
    for query, expected_id in cases:
        ranked = catalog.search(query, limit=5)
        hits = ranked.rows["contentid"].astype(str).tolist()
        results.append(RetrievalCheck(
            query=query,
            expected_id=expected_id,
            first_id=hits[0] if hits else "",
            matched_top1=bool(hits and hits[0] == expected_id),
            matched_top5=expected_id in hits,
            source_safe=all(cid in allowed for cid in hits),
        ))
    return results


def summarize_retrieval(rows: Iterable[RetrievalCheck]) -> dict[str, float | int]:
    rows = list(rows)
    n = len(rows)
    return {
        "cases": n,
        "top1_percent": round(100 * sum(x.matched_top1 for x in rows) / n, 1) if n else 0.0,
        "top5_percent": round(100 * sum(x.matched_top5 for x in rows) / n, 1) if n else 0.0,
        "source_safe": all(x.source_safe for x in rows),
    }
