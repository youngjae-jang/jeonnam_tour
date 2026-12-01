"""Offline graph node tests: no LangGraph installation or external API needed."""
from config import DATA_FILE
from services.tour_catalog import TourCatalog
from agents.tour_graph import normalize_request, retrieve_node, plan_node, validate_node, finalize_node


def test_node_pipeline_preserves_verified_venue_ids():
    catalog = TourCatalog.from_csv(DATA_FILE)
    state = {"catalog": catalog, "region": "여수시", "days": 2, "theme": "자연·힐링",
             "question": "여수 해상케이블카", "use_llm": False}
    state.update(normalize_request(state))
    assert not state["error"]
    state.update(retrieve_node(state))
    assert state["sources"]
    state.update(plan_node(state))
    state.update(validate_node(state))
    state.update(finalize_node(state))
    assert state["valid"]
    assert len(state["itinerary"]) == 2
    assert all(cid in set(catalog.dataframe()["contentid"]) for day in state["itinerary"] for cid in day)


def test_invalid_requests_fail_before_agent_execution():
    assert normalize_request({"region": "", "question": "여행", "days": 1})["error"]
    assert normalize_request({"region": "여수시", "question": "여행", "days": 4})["error"]
    assert normalize_request({"region": "여수시", "question": "여행", "days": 1, "theme": "불명"})["error"]


def test_cross_region_and_duplicate_venues_are_rejected():
    catalog = TourCatalog.from_csv(DATA_FILE)
    cid = catalog.filter(regions=["담양군"]).iloc[0]["contentid"]
    state = {"catalog": catalog, "region": "여수시", "days": 1,
             "itinerary": [[cid]]}
    assert not validate_node(state)["valid"]
    local = catalog.filter(regions=["여수시"]).iloc[0]["contentid"]
    state["itinerary"] = [[local, local]]
    assert not validate_node(state)["valid"]


def test_finalize_does_not_report_unvalidated_itinerary():
    state = {"error": "조건 오류", "valid": False, "itinerary": [["1"]]}
    assert finalize_node(state)["itinerary"] == []
