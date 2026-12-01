"""Phase 2/Step 1: stable, Streamlit-free interface to approved tourism data.

The existing CSV loader and search/planning algorithms remain the source of truth.
This facade gives LangChain/LangGraph a small, ID-safe boundary in later phases.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from pathlib import Path

import pandas as pd

from config import EXCLUDED_TOUR_IDS
from services.tour_data import apply_filters, load_tours, service_tours
from services.hybrid_search import SearchResult, hybrid_search
from services.itinerary import Itinerary, generate_itinerary, validate_itinerary


def _text(value) -> str:
    if value is None or pd.isna(value):
        return ""
    return str(value).strip()


@dataclass(frozen=True)
class TourRecord:
    """Public, source-grounded tourism record for future tool/agent consumers."""

    contentid: str
    title: str
    region: str
    category: str
    subcategory: str
    cat2: str
    address: str
    latitude: float | None
    longitude: float | None
    image_url: str

    @classmethod
    def from_row(cls, row) -> "TourRecord":
        cid = _text(row.get("contentid"))
        if not cid or cid in EXCLUDED_TOUR_IDS:
            raise ValueError("승인되지 않은 관광지 ID입니다.")
        try:
            lat = float(row.get("latitude"))
            lon = float(row.get("longitude"))
            if not (isfinite(lat) and isfinite(lon) and 33 <= lat <= 36 and 125 <= lon <= 128.2):
                lat = lon = None
        except (ValueError, TypeError):
            lat = lon = None
        return cls(
            contentid=cid,
            title=_text(row.get("title")),
            region=_text(row.get("region")),
            category=_text(row.get("category")),
            subcategory=_text(row.get("subcategory")),
            cat2=_text(row.get("cat2")),
            address=_text(row.get("addr1")),
            latitude=lat,
            longitude=lon,
            image_url=_text(row.get("firstimage")),
        )


class TourCatalog:
    """Facade over approved rows; never mutates source or expands allowed IDs."""

    def __init__(self, normalized: pd.DataFrame):
        if "contentid" not in normalized.columns:
            raise ValueError("관광지 식별자(contentid) 컬럼이 필요합니다.")
        approved = service_tours(normalized)
        ids = approved["contentid"].astype("string")
        if ids.isna().any() or ids.str.strip().eq("").any() or ids.duplicated().any():
            raise ValueError("관광지 contentid가 비어 있거나 중복되었습니다.")
        self._approved = approved.copy(deep=True)
        self._by_id = {str(cid): i for i, cid in enumerate(self._approved["contentid"])}

    @classmethod
    def from_csv(cls, filepath: str | Path) -> "TourCatalog":
        return cls(load_tours(filepath))

    @property
    def count(self) -> int:
        return len(self._approved)

    def dataframe(self) -> pd.DataFrame:
        """Return a copy to prevent external mutation of the approved catalog."""
        return self._approved.copy(deep=True)

    def get(self, contentid: str) -> TourRecord | None:
        idx = self._by_id.get(str(contentid))
        if idx is None:
            return None
        return TourRecord.from_row(self._approved.iloc[idx])

    def records(self, limit: int | None = None) -> tuple[TourRecord, ...]:
        if limit is not None and (isinstance(limit, bool) or limit < 0):
            raise ValueError("limit는 0 이상의 정수여야 합니다.")
        rows = self._approved if limit is None else self._approved.head(limit)
        return tuple(TourRecord.from_row(row) for _, row in rows.iterrows())

    def filter(self, *, regions=None, categories=None, subcategories=None,
               keyword="", favorite_ids=None, favorites_only=False,
               sort_option="기본순") -> pd.DataFrame:
        return apply_filters(
            self._approved, regions=regions, categories=categories,
            subcategories=subcategories, keyword=keyword, favorite_ids=favorite_ids,
            favorites_only=favorites_only, sort_option=sort_option,
        ).copy()

    def search(self, query: str, *, regions=None, categories=None,
               subcategories=None, semantic=None, limit: int = 20) -> SearchResult:
        subset = self.filter(regions=regions, categories=categories, subcategories=subcategories)
        return hybrid_search(subset, query, semantic=semantic, limit=limit)

    def itinerary(self, *, region: str, days: int, theme: str, query: str = "",
                  semantic=None) -> Itinerary:
        result = generate_itinerary(
            self._approved, region, days, theme, query=query, semantic=semantic
        )
        validate_itinerary(result, self._approved)
        return result
