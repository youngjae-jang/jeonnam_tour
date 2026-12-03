"""Human-reviewed tourism AI answer checks and session-only CSV export.

A mechanical citation-ID audit is combined with explicit human judgments.
Neither a matching ID nor a reviewer selection automatically proves all claims.
No databases, network calls, or original user questions are collected here.
"""
from __future__ import annotations

import csv
from datetime import datetime, timezone
from io import StringIO
import re

from services.tour_catalog import TourCatalog

FACT_LABELS = ("확인됨", "오류 있음", "판단 보류")
EVIDENCE_LABELS = ("일치", "불일치", "판단 보류")
_ID_RE = re.compile(r"\b(?:contentid|ID)\s*[:=#]?\s*(\d{3,15})\b", flags=re.I)
MAX_REVIEWS = 100


def make_review(catalog: TourCatalog, *, question: str, answer: str,
                source_ids: str, fact_judgment: str, evidence_judgment: str,
                notes: str = "") -> dict[str, object]:
    """Validate an operator's review before putting it into session state."""
    question, answer, notes = (str(x).strip() for x in (question, answer, notes))
    if not question or not answer or len(question) > 500 or len(answer) > 5000:
        raise ValueError("질문(1~500자)과 답변(1~5000자)을 입력하세요.")
    if len(notes) > 1000:
        raise ValueError("검토 메모는 1000자 이하여야 합니다.")
    if fact_judgment not in FACT_LABELS or evidence_judgment not in EVIDENCE_LABELS:
        raise ValueError("사실성·근거 일치 여부를 사람이 판단해 선택하세요.")
    if not source_ids.strip():
        raise ValueError("검색에 사용된 출처 관광지 ID를 입력하세요.")
    items = [s.strip() for s in source_ids.split(",")]
    if len(items) > 10 or any(not x.isdecimal() for x in items):
        raise ValueError("출처는 관광지 ID 숫자 최대 10개를 쉼표로 구분하세요.")
    if len(set(items)) != len(items):
        raise ValueError("출처 관광지 ID가 중복되었습니다.")
    for cid in items:
        if catalog.get(cid) is None:
            raise ValueError("승인되지 않은 출처 관광지 ID가 포함되어 있습니다.")
    mentioned = tuple(dict.fromkeys(_ID_RE.findall(answer)))
    unknown = tuple(cid for cid in mentioned if cid not in items)
    return {
        "검토일시(UTC)": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "질문": question,
        "AI 답변": answer,
        "검색 출처 ID": ",".join(items),
        "답변 표기 ID": ",".join(mentioned),
        "출처 밖 표기 ID": ",".join(unknown),
        "ID 검사": "검토 필요" if unknown else "명시적 ID 충돌 없음",
        "사실성(사람 검토)": fact_judgment,
        "근거 일치(사람 검토)": evidence_judgment,
        "검토 메모": notes,
    }


def review_summary(rows: list[dict[str, object]]) -> dict[str, int]:
    return {
        "검토 건수": len(rows),
        "사실 오류": sum(row["사실성(사람 검토)"] == "오류 있음" for row in rows),
        "근거 불일치": sum(row["근거 일치(사람 검토)"] == "불일치" for row in rows),
        "출처 ID 검토 필요": sum(row["ID 검사"] == "검토 필요" for row in rows),
    }


def export_reviews_csv(rows: list[dict[str, object]]) -> bytes:
    """Create UTF-8 CSV; neutralize spreadsheet formula injection on user text."""
    if not rows:
        raise ValueError("내보낼 검토 결과가 없습니다.")
    output = StringIO(newline="")
    keys = list(rows[0].keys())
    writer = csv.DictWriter(output, fieldnames=keys, extrasaction="ignore")
    writer.writeheader()
    for row in rows:
        safe = {}
        for key in keys:
            value = str(row.get(key, ""))
            if value.lstrip().startswith(("=", "+", "-", "@", "\t", "\r")):
                value = "'" + value
            safe[key] = value
        writer.writerow(safe)
    return ("\ufeff" + output.getvalue()).encode("utf-8")
