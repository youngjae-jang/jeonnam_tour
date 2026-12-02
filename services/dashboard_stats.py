"""Pure, source-grounded tourism dashboard aggregations (no Streamlit dependency)."""
from __future__ import annotations

from datetime import date
import pandas as pd


def select_tours(df: pd.DataFrame, *, regions=(), categories=()) -> pd.DataFrame:
    """Filter an approved catalog. Empty selection means all."""
    result = df
    if regions:
        result = result[result["region"].isin(regions)]
    if categories:
        result = result[result["category"].isin(categories)]
    return result.copy()


def count_by(df: pd.DataFrame, field: str) -> pd.DataFrame:
    if field not in {"region", "category", "subcategory"}:
        raise ValueError("지원하지 않는 집계 기준입니다.")
    if df.empty:
        return pd.DataFrame(columns=[field, "count"])
    return (df.assign(**{field: df[field].fillna("미분류")})
            .groupby(field, dropna=False).size().reset_index(name="count")
            .sort_values(["count", field], ascending=[False, True]).reset_index(drop=True))


def region_category_matrix(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return pd.DataFrame()
    return pd.crosstab(df["region"].fillna("지역 미상"),
                       df["category"].fillna("미분류"))


def mapped_tours(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return df.copy()
    lat = pd.to_numeric(df["latitude"], errors="coerce")
    lon = pd.to_numeric(df["longitude"], errors="coerce")
    return df.loc[lat.between(33, 36) & lon.between(125, 128.2)].copy()


def festival_month_counts(items, *, area="전체", region="") -> pd.DataFrame:
    """Count a multi-month event once in each month it overlaps, not visitors."""
    counts = {}
    for item in items:
        if area != "전체" and item.area != area:
            continue
        if region and item.region != region:
            continue
        year, month = item.start.year, item.start.month
        end = (item.end.year, item.end.month)
        while (year, month) <= end:
            key = f"{year}-{month:02d}"
            counts[key] = counts.get(key, 0) + 1
            year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    return pd.DataFrame([{"month": key, "events": value}
                         for key, value in sorted(counts.items())],
                        columns=["month", "events"])


def festival_region_counts(items, *, area="전체") -> pd.DataFrame:
    counts = {}
    for item in items:
        if area == "전체" or item.area == area:
            counts[item.region] = counts.get(item.region, 0) + 1
    return pd.DataFrame([{"region": k, "events": v}
                         for k, v in sorted(counts.items(), key=lambda x: (-x[1], x[0]))],
                        columns=["region", "events"])
