"""Grounded tour itinerary generation using approved Jeonnam CSV content IDs.

No travel-time, opening-hours, lodging or safety claims are invented. The ranker
may use optional FAISS, otherwise BM25; actual tour choices are deterministic.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import asin, cos, radians, sin, sqrt, isfinite

import pandas as pd

from config import EXCLUDED_TOUR_IDS
from services.hybrid_search import hybrid_search

THEMES = {
    "자연·힐링": ("A0101", "A0102"),
    "역사·문화": ("A0201",),
    "가족·체험": ("A0202", "A0203", "A0204"),
    "전망·사진": ("A0205", "A0101"),
    "전체": (),
}
MAX_DAYS = 3
STOPS_PER_DAY = 3


@dataclass
class Itinerary:
    region: str
    theme: str
    days: list[list[str]]
    candidates: pd.DataFrame
    retrieval_mode: str
    warning: str = ""


def distance_km(a, b):
    """Haversine straight-line distance, not real road distance."""
    lat1, lon1 = a
    lat2, lon2 = b
    if not all(isfinite(float(value)) for value in (lat1, lon1, lat2, lon2)):
        return float("inf")
    radius = 6371.0
    dl = radians(lat2 - lat1)
    dn = radians(lon2 - lon1)
    term = sin(dl / 2) ** 2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(dn / 2) ** 2
    return 2 * radius * asin(sqrt(min(1.0, max(0.0, term))))


def _coordinate(row):
    try:
        lat, lon = float(row["latitude"]), float(row["longitude"])
    except (ValueError, TypeError, KeyError):
        return None
    # Loose Jeonnam bounding box used by the current map service.
    if not (33 <= lat <= 36 and 125 <= lon <= 128.2):
        return None
    return lat, lon


def _route_order(chosen):
    """Nearest-next ordering starting from first-ranked candidate, never geocode."""
    if not chosen:
        return []
    remaining = list(chosen[1:])
    ordered = [chosen[0]]
    while remaining:
        prev = _coordinate(ordered[-1])
        if prev is None:
            ordered.extend(remaining)
            break
        idx = min(
            range(len(remaining)),
            key=lambda i: (
                distance_km(prev, _coordinate(remaining[i]))
                if _coordinate(remaining[i]) is not None else float("inf"),
                i,
            ),
        )
        ordered.append(remaining.pop(idx))
    return ordered


def generate_itinerary(approved, region, days, theme, query="", semantic=None,
                       stops_per_day=STOPS_PER_DAY):
    """Produce up to three days from verified IDs. Never return excluded rows."""
    if theme not in THEMES:
        raise ValueError("지원하지 않는 여행 테마입니다.")
    if isinstance(days, bool) or not isinstance(days, int) or not 1 <= days <= MAX_DAYS:
        raise ValueError("여행 기간은 1~3일이어야 합니다.")
    if not isinstance(stops_per_day, int) or isinstance(stops_per_day, bool) or not 1 <= stops_per_day <= 5:
        raise ValueError("하루 방문지는 1~5곳이어야 합니다.")
    if not region or not isinstance(region, str):
        raise ValueError("여행 지역을 선택하세요.")

    subset = approved.loc[
        approved["region"].eq(region)
        & ~approved["contentid"].astype(str).isin(EXCLUDED_TOUR_IDS)
    ].copy()
    if THEMES[theme]:
        subset = subset.loc[subset["cat2"].isin(THEMES[theme])].copy()

    if subset.empty:
        return Itinerary(region, theme, [[] for _ in range(days)], subset,
                         "no-match", "해당 지역·테마에 맞는 관광지가 없습니다.")

    # Query is optional. With no query, use stable CSV order; never invent relevance.
    mode = "filter"
    if query.strip():
        outcome = hybrid_search(subset, query.strip(), semantic=semantic)
        subset, mode = outcome.rows, outcome.mode
    if subset.empty:
        return Itinerary(region, theme, [[] for _ in range(days)], subset,
                         mode, "질문과 일치하는 관광지가 없습니다. 조건을 변경해 보세요.")

    # Map the stable ranked IDs to original candidate rows.
    max_stops = days * stops_per_day
    chosen = [row for _, row in subset.head(max_stops).iterrows()]
    chosen = _route_order(chosen)
    groups = [
        [str(row["contentid"]) for row in chosen[i * stops_per_day:(i + 1) * stops_per_day]]
        for i in range(days)
    ]
    return Itinerary(region, theme, groups, subset, mode)


def validate_itinerary(itinerary, approved):
    """Fail closed for unsupported, duplicated, or excluded content IDs."""
    authorized = set(approved["contentid"].astype(str))
    allowed = set(itinerary.candidates["contentid"].astype(str))
    seen = set()
    for group in itinerary.days:
        for cid in group:
            if cid in seen or cid in EXCLUDED_TOUR_IDS or cid not in authorized or cid not in allowed:
                raise ValueError("관광지 추천 결과에 유효하지 않은 ID가 있습니다.")
            seen.add(cid)
    return True
