"""Source-grounded Jeonnam/Gwangju festival schedule and date-window filtering.

Festival IDs remain distinct from tour IDs. This snapshot is NOT a live event feed.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd


REQUIRED = ("contentid", "title", "addr1", "eventstartdate", "eventenddate")
JEONNAM_GWANGJU_PREFIX = "전남광주통합특별시"
SNAPSHOT_YEAR = 2026


@dataclass(frozen=True)
class Festival:
    contentid: str
    title: str
    address: str
    region: str
    area: str
    start: date
    end: date

    def scheduled_on(self, target: date) -> bool:
        return self.start <= target <= self.end


def local_today() -> date:
    return datetime.now(ZoneInfo("Asia/Seoul")).date()


def _area_from_address(address: str) -> tuple[str, str] | None:
    """Interpret uploaded 2026 snapshot addresses, not official boundaries."""
    parts = str(address).split()
    if len(parts) < 2 or parts[0] != JEONNAM_GWANGJU_PREFIX:
        return None
    district = parts[1]
    if district.endswith(("시", "군")):
        return "전남", district
    if district.endswith("구"):
        return "광주", district
    return None


def load_festivals(path: str | Path) -> tuple[Festival, ...]:
    """Read strict YYYYMMDD dates, skip nationwide entries, reject bad regional rows."""
    source = pd.read_csv(path, encoding="utf-8-sig", dtype=str, keep_default_na=False)
    missing = set(REQUIRED) - set(source.columns)
    if missing:
        raise ValueError("축제 CSV 필수 열 누락: " + ", ".join(sorted(missing)))
    rows: list[Festival] = []
    seen: set[str] = set()
    for row in source.to_dict("records"):
        area = _area_from_address(row["addr1"])
        if area is None:
            continue
        cid = row["contentid"].strip()
        title = row["title"].strip()
        if not cid or not title or cid in seen:
            raise ValueError("축제명/축제 ID 누락 또는 중복입니다.")
        try:
            start = datetime.strptime(row["eventstartdate"].strip(), "%Y%m%d").date()
            end = datetime.strptime(row["eventenddate"].strip(), "%Y%m%d").date()
        except ValueError as exc:
            raise ValueError(f"축제 {cid}의 날짜 형식이 잘못되었습니다.") from exc
        if start > end:
            raise ValueError(f"축제 {cid}의 종료일이 시작일보다 빠릅니다.")
        rows.append(Festival(cid, title, row["addr1"].strip(), area[1], area[0], start, end))
        seen.add(cid)
    return tuple(rows)


def search_festivals(
    items: tuple[Festival, ...], *, start: date, end: date | None = None,
    area: str = "전남", region: str = "", keyword: str = "",
) -> tuple[Festival, ...]:
    """Find date-overlapping events; past and canceled listings are never claimed live."""
    if isinstance(start, datetime) or not isinstance(start, date):
        raise ValueError("검색 시작일은 날짜여야 합니다.")
    end = start if end is None else end
    if isinstance(end, datetime) or not isinstance(end, date) or end < start:
        raise ValueError("검색 종료일은 시작일 이후여야 합니다.")
    if area not in {"전남", "광주", "전체"}:
        raise ValueError("검색 지역 범위는 전남/광주/전체입니다.")
    q = keyword.strip().casefold()
    return tuple(sorted((
        item for item in items
        if (area == "전체" or item.area == area)
        and (not region or item.region == region)
        and item.start <= end and item.end >= start
        and (not q or q in (item.title + " " + item.address).casefold())
    ), key=lambda x: (x.start, x.end, x.contentid)))


def festival_status(event: Festival, as_of: date) -> str:
    if event.end < as_of:
        return "자료상 종료"
    if event.start > as_of:
        return "자료상 예정"
    return "자료상 기간 중"


def festival_quality(items: tuple[Festival, ...], *, as_of: date) -> dict[str, int]:
    return {
        "전체 지역 행사": len(items),
        "전남": sum(x.area == "전남" for x in items),
        "광주": sum(x.area == "광주" for x in items),
        "자료상 종료": sum(x.end < as_of for x in items),
        "자료상 기간 중": sum(x.start <= as_of <= x.end for x in items),
        "자료상 예정": sum(x.start > as_of for x in items),
    }



def festival_snapshot_overview(items: tuple[Festival, ...], *, as_of: date) -> dict[str, object]:
    """Summarize dated records without claiming live or confirmed festival status."""
    if not items:
        return {"count": 0, "first": None, "last": None, "remaining": 0, "historical_only": True}
    first = min(item.start for item in items)
    last = max(item.end for item in items)
    return {
        "count": len(items),
        "first": first,
        "last": last,
        "remaining": sum(item.end >= as_of for item in items),
        "historical_only": last < as_of,
    }
