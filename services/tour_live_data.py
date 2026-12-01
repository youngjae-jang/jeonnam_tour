"""Real weather API adapter and catalog metrics with explicit source timestamps.

External data is optional; failure never breaks local tourism search/planning.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from math import isfinite
import pandas as pd
import requests

API_URL = "https://api.open-meteo.com/v1/forecast"


@dataclass(frozen=True)
class WeatherSnapshot:
    latitude: float
    longitude: float
    temperature_c: float | None
    weather_code: int | None
    wind_kmh: float | None
    observed_at: str
    retrieved_at: str
    source: str = "Open-Meteo Forecast API"


def get_weather(latitude: float, longitude: float, *, client=None) -> WeatherSnapshot:
    """Fetch only on request. Data is model-derived weather, not a safety guarantee."""
    lat, lon = float(latitude), float(longitude)
    if not all(isfinite(x) for x in (lat, lon)) or not (33 <= lat <= 36 and 125 <= lon <= 128.2):
        raise ValueError("전남 관광 서비스의 지원 좌표 범위를 벗어났습니다.")
    session = client or requests
    response = session.get(
        API_URL,
        params={"latitude": lat, "longitude": lon,
                "current": "temperature_2m,weather_code,wind_speed_10m",
                "timezone": "Asia/Seoul"},
        timeout=8,
    )
    response.raise_for_status()
    payload = response.json()
    current = payload.get("current") or {}
    observed = str(current.get("time") or "")
    if not observed:
        raise ValueError("날씨 API 응답에 기준 시각이 없습니다.")
    def number(name):
        value = current.get(name)
        return float(value) if value is not None else None
    code = current.get("weather_code")
    return WeatherSnapshot(
        latitude=lat, longitude=lon,
        temperature_c=number("temperature_2m"),
        weather_code=int(code) if code is not None else None,
        wind_kmh=number("wind_speed_10m"),
        observed_at=observed,
        retrieved_at=datetime.now(timezone.utc).isoformat(),
    )


def tourism_metrics(catalog) -> dict:
    """Approved local CSV aggregates, not live visitation or tourist-count data."""
    df = catalog.dataframe()
    regions = df["region"].fillna("지역 미상").value_counts().to_dict()
    types = df["subcategory"].fillna("분류 미상").value_counts().to_dict()
    return {"approved_tour_count": len(df), "region_counts": regions,
            "subcategory_counts": types, "data_source": "data/jeonnam.csv",
            "metric_meaning": "등록 관광지 수 (방문객 수가 아님)"}


def weather_for_record(catalog, contentid: str, *, client=None) -> WeatherSnapshot | None:
    row = catalog.get(contentid)
    if row is None:
        raise ValueError("승인되지 않은 관광지 ID입니다.")
    if row.latitude is None or row.longitude is None:
        return None
    return get_weather(row.latitude, row.longitude, client=client)
