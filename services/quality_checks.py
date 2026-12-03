"""Read-only service readiness checks for the protected V2 admin screen.

A check does not call external APIs, alter CSVs, create databases, or expose secrets.
Warnings show configuration/data gaps, not proof that a live API call is broken.
"""
from __future__ import annotations

from datetime import date
from pathlib import Path
import re

import pandas as pd

from services.detail_web_search import missing_description
from services.validation import quality_summary


def _item(name: str, status: str, detail: str, next_action: str) -> dict[str, str]:
    return {"점검 항목": name, "상태": status, "결과": detail, "후속 보완": next_action}


def build_quality_report(
    approved_df: pd.DataFrame,
    *,
    festival_file: str | Path | None = None,
    today: date | None = None,
    api_key_present: bool = False,
    restaurant_key_present: bool = False,
    admin_password_present: bool = False,
) -> list[dict[str, str]]:
    """Summarize data integrity, snapshot age, and optional integrations."""
    today = today or date.today()
    results = []
    df = approved_df
    required = {"contentid", "title", "region", "category", "latitude", "longitude"}
    missing = sorted(required.difference(df.columns))
    if missing:
        return [_item("데이터 필수 열", "실패", ", ".join(missing) + " 누락",
                      "CSV 로더/정규화 단계 및 컬럼명을 확인")]
    if df.empty:
        return [_item("관광지 데이터", "실패", "서비스 대상 데이터가 0건입니다.",
                      "CSV 파일 경로와 승인 관광지 필터를 확인")]

    results.append(_item("관광지 데이터", "정상", f"등록 관광지 {len(df):,}건",
                         "정기적으로 CSV 갱신 여부 확인"))
    quality_input = df.copy()
    # Existing quality_summary assumes the normalized, public catalog schema.
    for col in ("addr1", "firstimage"):
        if col not in quality_input:
            quality_input[col] = ""
    counts = quality_summary(quality_input)
    anomalies = {k: v for k, v in counts.items() if k != "전체 건수" and v > 0}
    results.append(_item(
        "관광지 데이터 품질", "주의" if anomalies else "정상",
        " / ".join(f"{k}: {v}건" for k, v in anomalies.items()) if anomalies else "검사 항목에서 결함 미발견",
        "주소·좌표·이미지·중복 ID 원본 확인 후 갱신" if anomalies else "정기 검사 유지",
    ))

    if "description" in df.columns:
        incomplete = int(df["description"].map(missing_description).sum())
        results.append(_item(
            "상세설명 누락", "주의" if incomplete else "정상",
            f"설명 누락 {incomplete:,}건 (총 {len(df):,}건)",
            "출처 기반 AI 웹 검색은 사용자가 버튼을 눌렀을 때만 실행",
        ))
    else:
        results.append(_item("상세설명 누락", "주의", "description 열 없음",
                             "상세보기에서 출처 기반 보완 기능 사용"))

    if festival_file is not None:
        path = Path(festival_file)
        if not path.is_file():
            results.append(_item("축제 데이터", "주의", "스냅샷 파일을 찾을 수 없음",
                                 "축제 CSV 경로 확인"))
        else:
            year_match = re.search(r"(20\d{2})", path.stem)
            snapshot_year = int(year_match.group(1)) if year_match else None
            if snapshot_year is None:
                results.append(_item("축제 데이터", "주의", "스냅샷 기준연도 미상",
                                     "CSV의 기준연도 메타데이터 명시"))
            elif snapshot_year < today.year:
                results.append(_item("축제 데이터", "주의", f"{snapshot_year}년 과거 스냅샷",
                                     f"{today.year}년 행사 데이터로 갱신하고 실제 개최 여부 확인"))
            else:
                results.append(_item("축제 데이터", "정상", f"스냅샷 파일 존재 ({snapshot_year}년 기준)",
                                     "실시간 개최 확정 정보가 아니라는 표시 유지"))

    for name, enabled, action in (
        ("AI 검색 설정", api_key_present, "OPENAI_API_KEY를 배포 서버의 secrets에 설정"),
        ("주변 맛집 설정", restaurant_key_present, "KAKAO_REST_API_KEY를 안전하게 설정"),
        ("관리자 설정", admin_password_present, "TOUR_ADMIN_PASSWORD를 안전하게 설정"),
    ):
        results.append(_item(name, "설정됨" if enabled else "미설정",
                             "키 존재 여부만 검사 (실제 호출은 미검증)" if enabled else "선택 기능용 키 없음",
                             "실제 API 호출·권한은 별도 수동 점검" if enabled else action))
    return results


def quality_counts(report: list[dict[str, str]]) -> dict[str, int]:
    statuses = ("정상", "주의", "실패", "설정됨", "미설정")
    return {k: sum(item["상태"] == k for item in report) for k in statuses}
