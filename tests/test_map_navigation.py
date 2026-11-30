"""Map marker navigation and security checks for source-content IDs."""
import pandas as pd
from components.map_view import marker_id_from_event, handle_map_selection
from state import init_filter_state, back_to_results


def test_only_approved_contentid_is_selectable():
    allowed = ["127480", "1997202"]
    assert marker_id_from_event({"last_object_clicked_tooltip": "가거도 ID:127480"}, allowed) == "127480"
    assert marker_id_from_event({"last_object_clicked_tooltip": "가짜 ID:126323"}, allowed) is None
    assert marker_id_from_event({"last_object_clicked_tooltip": "가거도 ID:127480<script>"}, allowed) is None
    assert marker_id_from_event({"last_object_clicked_tooltip": None}, allowed) is None


def test_marker_click_navigates_and_same_event_is_ignored(fresh_session):
    init_filter_state([], [], [])
    fresh_session["view_mode"] = "지도"
    fresh_session["applied_filters"]["keyword"] = "가거도"
    fresh_session["result_page"] = 3
    points = pd.DataFrame({"contentid": ["127480"]})
    event = {"last_object_clicked_tooltip": "가거도 ID:127480", "last_object_clicked_count": 1}
    assert handle_map_selection(event, points) == "127480"
    assert fresh_session["selected_tour"] == "127480"
    assert fresh_session["current_page"] == "detail"
    assert handle_map_selection(event, points) is None
    back_to_results()
    assert fresh_session["result_page"] == 3
    assert fresh_session["view_mode"] == "지도"
    assert fresh_session["applied_filters"]["keyword"] == "가거도"
    assert fresh_session["map_last_handled_count"] == 0
    assert handle_map_selection(event, points) == "127480"


def test_invalid_map_event_does_not_change_selection(fresh_session):
    init_filter_state([], [], [])
    points = pd.DataFrame({"contentid": ["127480"]})
    assert handle_map_selection(None, points) is None
    assert handle_map_selection({"last_object_clicked_count": 1, "last_object_clicked_tooltip": "다른 장소 ID:126323"}, points) is None
    assert fresh_session["selected_tour"] == ""


def test_marker_without_click_counter_is_ignored(fresh_session):
    init_filter_state([], [], [])
    points = pd.DataFrame({"contentid": ["127480"]})
    assert handle_map_selection({"last_object_clicked_tooltip": "가거도 ID:127480"}, points) is None
    assert fresh_session["selected_tour"] == ""
