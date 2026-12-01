"""Optional national event CSV -> Jeonnam/Gwangju festival search service.

The file is *not* implicitly downloaded or published. National events are
stored separately from the 579 approved tourist attractions.
'전남광주통합특별시' address labels need a second-token city/county/district
split; do not treat all of them as Jeonnam cities.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path
import re

import pandas as pd

REQUIRED = ("contentid", "title", "addr1", "eventstartdate", "eventenddate")
_COMBINED = "전남광주통합특별시"
_JEONNAM = ("전라남도", "전남")
_GWANGJU = ("광주광역시",)
_LOCATION = re.compile(r"^(\S+)\s+(\S+)")


def classify_address(address: str) -> tuple[str, str]:
    """Return (area, subregion); unknown areas never enter recommendations."""
    value = str(address or "").strip()
    match = _LOCATION.match(value)
    if not match:
        return ("other", "")
    prefix, second = match.groups()
    if prefix == _COMBINED:
        if second.endswith(("시", "군")):
            return ("jeonnam", second)
        if second.endswith("구"):
            return ("gwangju", second)
        return ("other", "")
    if prefix in _JEONNAM and second.endswith(("시", "군")):
        return ("jeonnam", second)
    if prefix in _GWANGJU and second.endswith("구"):
        return ("gwangju", second)
    return ("other", "")


def _date_value(value, field: str) -> date:
    text = str(value).strip()
    if not re.fullmatch(r"\d{8}", text):
        raise ValueError(f"{field}는 YYYYMMDD 형식이어야 합니다.")
    try:
        return date(int(text[:4]), int(text[4:6]), int(text[6:8]))
    except ValueError as exc:
        raise ValueError(f"{field}가 유효한 날짜가 아닙니다.") from exc


@dataclass(frozen=True)
class Festival:
    contentid: str
    title: str
    address: str
    region: str
    area: str
    start_date: date
    end_date: date
    image_url: str

    def status(self, on: date) -> str:
        if self.end_date < on:
            return "종료"
        if self.start_date > on:
            return "예정"
        return "진행 중"


class FestivalCatalog:
    """Independent, no-network catalog for verified dates and regional filtering."""

    def __init__(self, frame: pd.DataFrame):
        absent = [key for key in REQUIRED if key not in frame.columns]
        if absent:
            raise ValueError("축제 CSV 필수 컬럼 누락: " + ", ".join(absent))
        self.source_count = len(frame)
        self._festivals: list[Festival] = []
        self.skipped_invalid = 0
        self.skipped_outside = 0
        seen_ids: set[str] = set()

        for row in frame.to_dict("records"):
            cid = str(row.get("contentid") or "").strip()
            title = str(row.get("title") or "").strip()
            address = str(row.get("addr1") or "").strip()
            if not cid or cid.lower() in ("nan", "<na>") or cid in seen_ids or not title:
                self.skipped_invalid += 1
                continue
            seen_ids.add(cid)
            try:
                starts = _date_value(row["eventstartdate"], "eventstartdate")
                ends = _date_value(row["eventenddate"], "eventenddate")
                if ends < starts:
                    raise ValueError("축제 종료일이 시작일보다 빠릅니다.")
            except (TypeError, ValueError):
                self.skipped_invalid += 1
                continue
            area, region = classify_address(address)
            if area == "other":
                self.skipped_outside += 1
                continue
            image = str(row.get("firstimage") or "").strip()
            if not image.startswith(("https://", "http://")):
                image = ""
            self._festivals.append(Festival(
                cid, title, address, region, area, starts, ends, image
            ))

    @classmethod
    def from_csv(cls, path: str | Path) -> "FestivalCatalog":
        file = Path(path)
        try:
            frame = pd.read_csv(
                file, encoding="utf-8-sig", dtype="string", keep_default_na=False
            )
        except UnicodeDecodeError:
            frame = pd.read_csv(
                file, encoding="cp949", dtype="string", keep_default_na=False
            )
        return cls(frame)

    def counts(self) -> dict[str, int]:
        return {
            "source_total": self.source_count,
            "jeonnam": sum(x.area == "jeonnam" for x in self._festivals),
            "gwangju": sum(x.area == "gwangju" for x in self._festivals),
            "invalid": self.skipped_invalid,
            "outside_or_unknown": self.skipped_outside,
        }

    def search(self, *, start: date, end: date, region: str = "",
               keyword: str = "", include_gwangju: bool = False) -> tuple[Festival, ...]:
        """Date interval OVERLAP; supports festivals spanning several months."""
        if not isinstance(start, date) or not isinstance(end, date) or end < start:
            raise ValueError("검색 날짜 범위를 확인하세요.")
        word = str(keyword).strip().casefold()
        output = [
            f for f in self._festivals
            if (f.area == "jeonnam" or include_gwangju)
            and (not region or f.region == region)
            and f.start_date <= end
            and f.end_date >= start
            and (not word or word in (f.title + " " + f.address).casefold())
        ]
        return tuple(sorted(output, key=lambda item: (item.start_date, item.contentid)))

    def regions(self, include_gwangju: bool = False) -> tuple[str, ...]:
        return tuple(sorted({
            f.region for f in self._festivals
            if f.area == "jeonnam" or include_gwangju
        }))

    def latest_end(self, include_gwangju: bool = False) -> date | None:
        values = [f.end_date for f in self._festivals
                  if f.area == "jeonnam" or include_gwangju]
        return max(values, default=None)
