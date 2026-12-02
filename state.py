"""Streamlit session state for search, detail navigation and restoration."""
import streamlit as st
from config import DEFAULT_FILTERS

FILTER_KEYS = ("regions", "categories", "subcategories", "keyword", "sort_option", "favorites_only")


def _snapshot():
    return {
        key: list(st.session_state[key]) if isinstance(st.session_state[key], list)
        else st.session_state[key]
        for key in FILTER_KEYS
    }


def init_filter_state(regions, categories, subcategories):
    for key, default in DEFAULT_FILTERS.items():
        if key not in st.session_state:
            st.session_state[key] = (
                st.session_state.applied_filters.get(key, default)
                if "applied_filters" in st.session_state and key in FILTER_KEYS
                else default.copy() if isinstance(default, list) else default
            )
            if isinstance(st.session_state[key], list):
                st.session_state[key] = list(st.session_state[key])
    for key, choices in (("regions", regions), ("categories", categories), ("subcategories", subcategories)):
        st.session_state[key] = [value for value in st.session_state[key] if value in choices]
    if "favorites" not in st.session_state:
        st.session_state.favorites = []
    if "selected_tour" not in st.session_state:
        st.session_state.selected_tour = ""
    if "current_page" not in st.session_state:
        st.session_state.current_page = "search"
    if "result_page" not in st.session_state:
        st.session_state.result_page = 1
    if "view_mode" not in st.session_state:
        st.session_state.view_mode = st.session_state.get("saved_view_mode", "카드")
    if "applied_filters" not in st.session_state:
        st.session_state.applied_filters = _snapshot()
    if "active_section" not in st.session_state:
        previous = st.session_state.get("active_menu", "관광지 탐색")
        st.session_state.active_section = legacy_section(previous)
    if "service_section" not in st.session_state:
        st.session_state.service_section = st.session_state.active_section
    if "last_search_mode" not in st.session_state:
        st.session_state.last_search_mode = "filter"
    if "map_epoch" not in st.session_state:
        st.session_state.map_epoch = 0


def submit_filters():
    """Apply staged widget values only after the Search button is clicked."""
    st.session_state.applied_filters = _snapshot()
    st.session_state.result_page = 1
    st.session_state.selected_tour = ""
    st.session_state.current_page = "search"
    st.session_state.map_last_handled_count = 0
    st.session_state.map_epoch = st.session_state.get("map_epoch", 0) + 1


def reset_filters():
    for key, default in DEFAULT_FILTERS.items():
        st.session_state[key] = default.copy() if isinstance(default, list) else default
    st.session_state.applied_filters = _snapshot()
    st.session_state.result_page = 1
    st.session_state.selected_tour = ""
    st.session_state.current_page = "search"
    st.session_state.map_last_handled_count = 0
    st.session_state.map_epoch = st.session_state.get("map_epoch", 0) + 1


def toggle_favorite(record_id):
    ids = st.session_state.favorites
    if record_id in ids:
        ids.remove(record_id)
    else:
        ids.append(record_id)


def select_tour(record_id):
    st.session_state.selected_tour = str(record_id)
    st.session_state.current_page = "detail"


def back_to_results():
    st.session_state.selected_tour = ""
    st.session_state.current_page = "search"
    st.session_state.map_last_handled_count = 0
    st.session_state.map_epoch = st.session_state.get("map_epoch", 0) + 1


def save_view_mode():
    st.session_state.saved_view_mode = st.session_state.view_mode
    st.session_state.map_last_handled_count = 0
    st.session_state.map_epoch = st.session_state.get("map_epoch", 0) + 1


def save_main_menu():
    """Persist menu separately from the Streamlit widget across detail-page hiding."""
    st.session_state.active_menu = st.session_state.main_menu


def restore_main_menu():
    """Rehydrate the removed widget key when returning from a detail page."""
    if "main_menu" not in st.session_state:
        st.session_state.main_menu = st.session_state.get("active_menu", "관광지 검색")


SERVICE_SECTIONS = (
    "관광지 탐색", "AI 여행 일정", "AI 관광 상담", "축제·행사",
    "이미지 AI", "관광 통계", "날씨 정보", "관리자",
)


def legacy_section(name):
    """Normalize navigation saved by older app versions."""
    aliases = {
        "관광지 검색": "관광지 탐색",
        "AI 여행 추천": "AI 여행 일정",
        "관광 통계 대시보드": "관광 통계",
        "스마트 관광 AI V2": "AI 관광 상담",
    }
    normalized = aliases.get(name, name)
    return normalized if normalized in SERVICE_SECTIONS else "관광지 탐색"


def save_service_section():
    """Remember the section while the standalone detail page hides its selector."""
    st.session_state.active_section = legacy_section(st.session_state.service_section)


def restore_service_section():
    """Recreate a removed widget key and migrate saved legacy menu values."""
    if "service_section" not in st.session_state:
        st.session_state.service_section = legacy_section(
            st.session_state.get("active_section",
                                 st.session_state.get("active_menu", "관광지 탐색"))
        )
    else:
        st.session_state.service_section = legacy_section(st.session_state.service_section)
