"""Conservative Korean travel-request parser. Explicit UI overrides are supported."""
from __future__ import annotations

import re
from dataclasses import dataclass

THEMES = ("전체", "자연·힐링", "역사·문화", "가족·체험", "전망·사진")
THEME_TERMS = {
    "자연·힐링": ("자연", "힐링", "숲", "산책", "휴식"),
    "역사·문화": ("역사", "문화", "유적", "박물관", "사찰"),
    "가족·체험": ("가족", "아이", "어린이", "체험"),
    "전망·사진": ("전망", "사진", "풍경", "야경"),
}

@dataclass(frozen=True)
class TravelRequest:
    region: str | None
    days: int | None
    theme: str | None
    keyword: str
    warnings: tuple[str, ...]

def parse_travel_request(text: str, valid_regions) -> TravelRequest:
    """Extract ONLY unambiguous supported values; never invent a region or duration."""
    text = str(text).strip()
    if len(text) > 500:
        raise ValueError("요청 내용은 500자 이하로 입력하세요.")
    regions = sorted({str(r).strip() for r in valid_regions if str(r).strip()},
                     key=len, reverse=True)
    matched = [r for r in regions if r in text]
    # Prefer the longest contained region, avoiding substring overlaps.
    matched = [r for r in matched if not any(r != other and r in other for other in matched)]
    warnings = []
    region = matched[0] if len(matched) == 1 else None
    if len(matched) > 1:
        warnings.append("여러 지역이 언급되어 지역을 자동 결정하지 않았습니다.")

    durations = set()
    if re.search(r"당일|하루|1\s*일\s*(?:여행|코스)", text):
        durations.add(1)
    for nights, days in re.findall(r"([1-2])\s*박\s*([2-3])\s*일", text):
        if int(days) == int(nights) + 1:
            durations.add(int(days))
    for num in re.findall(r"(?<!\d)([1-3])\s*일(?:간|동안|짜리|코스|여행)", text):
        durations.add(int(num))
    days = next(iter(durations)) if len(durations) == 1 else None
    if len(durations) > 1:
        warnings.append("서로 다른 여행 기간이 있어 자동 결정하지 않았습니다.")

    found_themes = [theme for theme, terms in THEME_TERMS.items()
                    if any(term in text for term in terms)]
    theme = found_themes[0] if len(found_themes) == 1 else None
    if len(found_themes) > 1:
        warnings.append("여러 테마가 언급되어 자동 결정하지 않았습니다.")

    # Do not send the full natural-language request as a strict BM25 keyword.
    # Keyword selection stays in the explicit interest input.
    return TravelRequest(region, days, theme, "", tuple(warnings))
