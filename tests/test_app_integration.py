"""Phase 6 Streamlit AppTest integration smoke/regression checks.

These execute the real app entrypoint with the bundled CSV. External REST and
embedding API calls are not needed. Folium rendering is not browser-click E2E.
"""
from pathlib import Path

from streamlit.testing.v1 import AppTest

APP_FILE = Path(__file__).resolve().parents[1] / "app.py"


def new_app():
    return AppTest.from_file(str(APP_FILE), default_timeout=20).run()


def test_first_load_shows_search_and_approved_count():
    app = new_app()
    assert not app.exception
    assert app.session_state["current_page"] == "search"
    assert app.session_state["service_section"] == "관광지 탐색"
    assert len(app.button) > 0
    assert any("579" in str(metric.value) for metric in app.metric)


def test_search_detail_back_keeps_page_and_filters():
    app = new_app()
    app.session_state["regions"] = ["여수시"]
    app.session_state["keyword"] = "여수"
    app.button(key="apply_search").click().run()
    assert not app.exception
    assert app.session_state["applied_filters"]["regions"] == ["여수시"]
    first = next(item for item in app.button if item.key and item.key.startswith("detail_"))
    selected_id = first.key.removeprefix("detail_")
    first.click().run()
    assert not app.exception
    assert app.session_state["selected_tour"] == selected_id
    assert app.session_state["current_page"] == "detail"
    assert app.button(key="back_to_search")
    app.button(key="back_to_search").click().run()
    assert not app.exception
    assert app.session_state["current_page"] == "search"
    assert app.session_state["applied_filters"]["regions"] == ["여수시"]


def test_itinerary_menu_back_from_detail_preserves_plan():
    app = new_app()
    app.sidebar.radio(key="service_section").set_value("AI 여행 일정").run()
    assert not app.exception
    assert app.session_state["active_section"] == "AI 여행 일정"
    app.selectbox(key="trip_region").set_value("여수시")
    app.selectbox(key="trip_days").set_value(2)
    app.selectbox(key="trip_theme").set_value("자연·힐링")
    app.button(key="FormSubmitter:trip_planner_form-일정 생성").click().run()
    assert not app.exception
    plan = app.session_state["trip_plan"]
    assert len(plan.days) == 2
    assert any(plan.days)
    first = next(item for item in app.button if item.key and item.key.startswith("trip_detail_"))
    first.click().run()
    assert not app.exception
    assert app.session_state["current_page"] == "detail"
    app.button(key="back_to_search").click().run()
    assert not app.exception
    assert app.session_state["service_section"] == "AI 여행 일정"
    assert app.session_state["active_section"] == "AI 여행 일정"
    assert app.session_state["trip_plan"].days == plan.days


def test_search_no_results_has_empty_state_instead_of_exception():
    app = new_app()
    app.session_state["keyword"] = "가상관광지123"
    app.button(key="apply_search").click().run()
    assert not app.exception
    assert any("조건에 맞는 관광지가 없습니다" in item.value for item in app.info)
