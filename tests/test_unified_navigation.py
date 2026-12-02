"""Regression coverage for unified top-level navigation and detail state restoration."""
from unittest.mock import patch
from types import SimpleNamespace

from state import SERVICE_SECTIONS, legacy_section, save_service_section, restore_service_section


class State(dict):
    def __getattr__(self, key):
        return self[key]

    def __setattr__(self, key, value):
        self[key] = value


def test_unique_service_menu_names():
    assert len(SERVICE_SECTIONS) == 8
    assert len(set(SERVICE_SECTIONS)) == len(SERVICE_SECTIONS)
    assert "관광지 검색" not in SERVICE_SECTIONS
    assert "AI 여행 추천" not in SERVICE_SECTIONS


def test_legacy_navigation_migration():
    assert legacy_section("관광지 검색") == "관광지 탐색"
    assert legacy_section("AI 여행 추천") == "AI 여행 일정"
    assert legacy_section("관광 통계 대시보드") == "관광 통계"
    assert legacy_section("스마트 관광 AI V2") == "AI 관광 상담"
    assert legacy_section("unknown") == "관광지 탐색"


def test_detail_navigation_restores_same_section():
    state = {"service_section": "AI 여행 일정"}
    with patch("state.st.session_state", State(state)):
        save_service_section()
        assert state["active_section"] == "AI 여행 일정"
        del state["service_section"]
        restore_service_section()
        assert state["service_section"] == "AI 여행 일정"


def test_detail_navigation_restores_migrated_previous_menu():
    state = {"active_menu": "관광지 검색"}
    with patch("state.st.session_state", state):
        restore_service_section()
        assert state["service_section"] == "관광지 탐색"


def test_unknown_saved_section_is_safe():
    state = {"service_section": "removed feature"}
    with patch("state.st.session_state", state):
        restore_service_section()
        assert state["service_section"] == "관광지 탐색"
