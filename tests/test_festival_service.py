"""Festival integration regression tests from uploaded 2026 nationwide snapshot."""
from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from services.festival_service import (
    load_festivals, search_festivals, festival_quality, festival_status,
)

DATA = Path(__file__).resolve().parents[1] / "data" / "festivals_region_2026.csv"
AS_OF = date(2026, 12, 1)


@pytest.fixture(scope="module")
def festivals():
    return load_festivals(DATA)


def test_uploaded_region_snapshot_is_not_tour_dataset(festivals):
    stats = festival_quality(festivals, as_of=AS_OF)
    assert stats["전체 지역 행사"] == 63
    assert stats["전남"] == 48
    assert stats["광주"] == 15
    assert stats["자료상 기간 중"] == 2
    assert stats["자료상 예정"] == 0
    assert all(item.contentid and item.title for item in festivals)
    assert len({item.contentid for item in festivals}) == 63


def test_date_overlap_query_does_not_return_old_festivals(festivals):
    result = search_festivals(festivals, start=date(2026, 12, 1), area="전남")
    assert [r.contentid for r in result] == ["4067214"]
    assert result[0].title == "2026 섬 방문의 해"
    assert festival_status(result[0], AS_OF) == "자료상 기간 중"
    assert not search_festivals(festivals, start=date(2027, 12, 1))


def test_spring_events_are_selected_by_date_and_city(festivals):
    result = search_festivals(
        festivals, start=date(2026, 5, 1), end=date(2026, 5, 5),
        area="전남", region="담양군", keyword="대나무",
    )
    assert [x.contentid for x in result] == ["506480"]
    assert all(x.start <= date(2026, 5, 5) and x.end >= date(2026, 5, 1) for x in result)


def test_gwangju_and_jeonnam_are_separate(festivals):
    gwangju = search_festivals(festivals, start=date(2026, 12, 1), area="광주")
    assert len(gwangju) == 1 and gwangju[0].region == "북구"
    all_regions = search_festivals(festivals, start=date(2026, 12, 1), area="전체")
    assert len(all_regions) == 2


def test_invalid_dates_raise(tmp_path):
    data = pd.DataFrame([{
        "contentid": "1", "title": "시험", "addr1": "전남광주통합특별시 여수시 샘플",
        "eventstartdate": "20261344", "eventenddate": "20261231",
    }])
    path = tmp_path / "bad.csv"
    data.to_csv(path, index=False)
    with pytest.raises(ValueError, match="날짜"):
        load_festivals(path)
    data.loc[0, "eventstartdate"] = "20261231"
    data.loc[0, "eventenddate"] = "20261101"
    data.to_csv(path, index=False)
    with pytest.raises(ValueError, match="종료일"):
        load_festivals(path)


def test_bad_windows_and_unknown_area_rejected(festivals):
    with pytest.raises(ValueError):
        search_festivals(festivals, start=date(2026, 12, 10), end=date(2026, 12, 9))
    with pytest.raises(ValueError):
        search_festivals(festivals, start=date(2026, 12, 1), area="전국")


def test_v2_festival_ui_loads_without_network():
    from streamlit.testing.v1 import AppTest
    app = AppTest.from_file(
        str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=25
    ).run()
    assert not app.exception
    app.sidebar.radio(key="main_menu").set_value("스마트 관광 AI V2").run()
    assert not app.exception
    assert app.selectbox(key="v2_festival_area")
    assert app.date_input(key="v2_festival_start")
