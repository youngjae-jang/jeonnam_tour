"""Deterministic CLIP image-retrieval quality evaluation.

Image embeddings are produced ONLY from explicitly supplied local query photos.
The index's approved contentids are the ranking candidates; expected IDs are
ground truth and must belong to both the approved catalog and the index.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable
import csv
import json

from services.image_ai import ClipTourIndex, _read_image


@dataclass(frozen=True)
class QueryCase:
    expected_contentid: str
    image_path: Path


@dataclass(frozen=True)
class QueryResult:
    image_path: str
    expected_contentid: str
    rank: int | None
    top1_contentid: str | None
    top1_score: float | None
    retrieved_ids: tuple[str, ...]


@dataclass(frozen=True)
class EvaluationReport:
    queries: int
    indexed_tours: int
    top1: float
    top5: float
    mrr_at5: float
    results: tuple[QueryResult, ...]


def read_query_manifest(path: str | Path, approved_ids: set[str],
                        indexed_ids: set[str]) -> tuple[QueryCase, ...]:
    """Allow multiple *different* query photos for the same approved tour ID."""
    file = Path(path).resolve()
    cases = []
    with file.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if not {"contentid", "image_path"}.issubset(reader.fieldnames or []):
            raise ValueError("평가 CSV 헤더는 contentid,image_path여야 합니다.")
        seen_paths: set[Path] = set()
        for row_no, row in enumerate(reader, start=2):
            cid = str(row.get("contentid") or "").strip()
            image = str(row.get("image_path") or "").strip()
            if cid not in approved_ids:
                raise ValueError(f"{row_no}행: 승인되지 않은 관광지 ID {cid}")
            if cid not in indexed_ids:
                raise ValueError(f"{row_no}행: 등록 인덱스에 없는 정답 ID {cid}")
            if not image:
                raise ValueError(f"{row_no}행: 사진 경로가 비었습니다.")
            photo = Path(image)
            if not photo.is_absolute():
                photo = file.parent / photo
            photo = photo.resolve()
            if photo in seen_paths:
                raise ValueError(f"{row_no}행: 같은 테스트 사진이 중복되었습니다.")
            _read_image(photo)
            cases.append(QueryCase(cid, photo))
            seen_paths.add(photo)
    if not cases:
        raise ValueError("평가에 사용할 테스트 사진이 없습니다.")
    return tuple(cases)


def evaluate(index: ClipTourIndex, cases: tuple[QueryCase, ...],
             encoder: Callable, *, search_limit: int = 5) -> EvaluationReport:
    """Return Top-1, Top-5 and MRR@5; a missing match contributes zero."""
    if not index.vectors:
        raise ValueError("관광 이미지 인덱스가 비어 있습니다.")
    if not cases:
        raise ValueError("평가 사진이 없습니다.")
    if isinstance(search_limit, bool) or not isinstance(search_limit, int) or not 5 <= search_limit <= 20:
        raise ValueError("평가 검색 한도는 5~20이어야 합니다.")
    rows = []
    for case in cases:
        if case.expected_contentid not in index.vectors:
            raise ValueError("정답 관광지가 인덱스에 없습니다.")
        matches = index.search_vector(encoder(case.image_path), limit=search_limit)
        ids = tuple(item.contentid for item in matches)
        rank = ids.index(case.expected_contentid) + 1 if case.expected_contentid in ids else None
        rows.append(QueryResult(
            image_path=str(case.image_path),
            expected_contentid=case.expected_contentid,
            rank=rank,
            top1_contentid=matches[0].contentid if matches else None,
            top1_score=matches[0].score if matches else None,
            retrieved_ids=ids,
        ))
    n = len(rows)
    return EvaluationReport(
        queries=n, indexed_tours=len(index.vectors),
        top1=sum(r.rank == 1 for r in rows) / n,
        top5=sum(r.rank is not None and r.rank <= 5 for r in rows) / n,
        mrr_at5=sum(1 / r.rank for r in rows if r.rank is not None and r.rank <= 5) / n,
        results=tuple(rows),
    )


def save_report(report: EvaluationReport, csv_path: str | Path,
                json_path: str | Path) -> None:
    """Save locally only; generated reports should stay outside Git history."""
    csv_path = Path(csv_path)
    json_path = Path(json_path)
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.parent.mkdir(parents=True, exist_ok=True)
    with csv_path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["image_path", "expected_contentid", "rank_at_limit",
                         "top1_contentid", "top1_score", "retrieved_ids"])
        for r in report.results:
            writer.writerow([
                r.image_path, r.expected_contentid,
                r.rank if r.rank is not None else "",
                r.top1_contentid or "",
                f"{r.top1_score:.6f}" if r.top1_score is not None else "",
                "|".join(r.retrieved_ids),
            ])
    with json_path.open("w", encoding="utf-8") as handle:
        json.dump({
            "queries": report.queries, "indexed_tours": report.indexed_tours,
            "top1": report.top1, "top5": report.top5,
            "mrr_at5": report.mrr_at5,
            "notes": "Top-5 and MRR@5 count only ranks 1-5. No external AI calls.",
        }, handle, ensure_ascii=False, indent=2)
