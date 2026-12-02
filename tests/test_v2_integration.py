"""Phase 2 integrated UI and live LangGraph in-memory execution (no API calls)."""
from pathlib import Path

from streamlit.testing.v1 import AppTest

from agents.tour_graph import run_agent
from config import DATA_FILE
from services.tour_catalog import TourCatalog

APP_FILE = Path(__file__).resolve().parents[1] / "app.py"


def test_langgraph_in_memory_runs_with_verified_ids():
    catalog = TourCatalog.from_csv(DATA_FILE)
    result = run_agent(
        catalog, region="여수시", question="여수의 관광지를 추천해 줘",
        days=2, theme="자연·힐링", use_llm=False,
    )
    assert result["valid"] is True
    assert len(result["itinerary"]) == 2
    assert result["sources"]
    assert all(catalog.get(cid) is not None for day in result["itinerary"] for cid in day)


def test_langgraph_invalid_request_ends_without_api():
    catalog = TourCatalog.from_csv(DATA_FILE)
    result = run_agent(
        catalog, region="", question="여행", days=2, theme="전체"
    )
    assert result["valid"] is False
    assert "지역" in result["answer"]
    assert result["itinerary"] == []


def test_integrated_menu_renders_without_external_credentials():
    app = AppTest.from_file(str(APP_FILE), default_timeout=25).run()
    assert not app.exception
    app.sidebar.radio(key="service_section").set_value("관광 통계").run()
    assert not app.exception
    assert any("관광 통계 대시보드" in title.value for title in app.header)
    assert app.metric
    assert any("579" in str(metric.value) for metric in app.metric)


def test_v2_rag_search_uses_approved_catalog_and_no_llm():
    app = AppTest.from_file(str(APP_FILE), default_timeout=25).run()
    app.sidebar.radio(key="service_section").set_value("AI 관광 상담").run()
    assert not app.exception
    app.text_input(key="v2_question").set_value("여수 해상케이블카")
    app.button(key="v2_ask").click().run()
    assert not app.exception
    assert any("1997202" in str(item.value) for item in app.markdown) or app.dataframe


def test_v2_graph_button_runs_in_memory():
    app = AppTest.from_file(str(APP_FILE), default_timeout=25).run()
    app.sidebar.radio(key="service_section").set_value("AI 여행 일정").run()
    assert not app.exception
    app.radio(key="v2_trip_mode").set_value("LangGraph AI 에이전트").run()
    assert not app.exception
    app.selectbox(key="v2_agent_region").set_value("여수시")
    app.selectbox(key="v2_agent_days").set_value(2)
    app.selectbox(key="v2_agent_theme").set_value("자연·힐링")
    app.button(key="v2_agent_run").click().run()
    assert not app.exception
    assert any("1일차" in item.value for item in app.markdown)
