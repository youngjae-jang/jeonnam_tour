"""Weather adapter and real-source analytics contract; offline HTTP stubs."""
import types
import pytest
from config import DATA_FILE
from services.tour_catalog import TourCatalog
from services.tour_live_data import get_weather, tourism_metrics, weather_for_record, API_URL


class FakeHTTP:
    def get(self, url, params, timeout):
        assert url == API_URL
        assert params["timezone"] == "Asia/Seoul"
        assert timeout == 8
        return types.SimpleNamespace(
            raise_for_status=lambda: None,
            json=lambda: {"current": {"time": "2026-12-01T13:00",
                                      "temperature_2m": 12.5,
                                      "weather_code": 2,
                                      "wind_speed_10m": 6.0}},
        )


def test_weather_source_and_time_are_preserved():
    result = get_weather(34.76, 127.66, client=FakeHTTP())
    assert result.temperature_c == 12.5
    assert result.observed_at == "2026-12-01T13:00"
    assert result.source == "Open-Meteo Forecast API"
    assert result.retrieved_at


def test_out_of_scope_weather_coordinates_rejected():
    with pytest.raises(ValueError):
        get_weather(0, 0, client=FakeHTTP())


def test_statistics_are_approved_catalog_counts():
    catalog = TourCatalog.from_csv(DATA_FILE)
    metric = tourism_metrics(catalog)
    assert metric["approved_tour_count"] == 579
    assert sum(metric["region_counts"].values()) == 579
    assert "방문객" in metric["metric_meaning"]


def test_weather_lookup_fails_closed_on_unknown_id():
    catalog = TourCatalog.from_csv(DATA_FILE)
    with pytest.raises(ValueError):
        weather_for_record(catalog, "126323", client=FakeHTTP())
    with pytest.raises(ValueError):
        weather_for_record(catalog, "999999", client=FakeHTTP())


def test_weather_missing_time_is_rejected():
    class Bad(FakeHTTP):
        def get(self, *args, **kwargs):
            return types.SimpleNamespace(raise_for_status=lambda: None, json=lambda: {"current": {}})
    with pytest.raises(ValueError):
        get_weather(34.76, 127.66, client=Bad())
