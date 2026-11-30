"""Folium map: stable content IDs for marker selection and safe detail navigation."""
import html
import re

import folium
import streamlit as st
from folium.plugins import MarkerCluster
from streamlit_folium import st_folium

from data_service import valid_map_points
from state import select_tour

_MARKER_ID = re.compile(r"(?:^|\\s)ID:([0-9]+)$")


def marker_id_from_event(event, valid_ids):
    """Resolve a clicked marker to an approved contentid; never use title or coordinate."""
    if not isinstance(event, dict):
        return None
    tooltip = event.get("last_object_clicked_tooltip")
    if not isinstance(tooltip, str):
        return None
    match = _MARKER_ID.search(tooltip.strip())
    if not match:
        return None
    candidate = match.group(1)
    return candidate if candidate in {str(value) for value in valid_ids} else None


def handle_map_selection(event, points):
    """Handle a *new* marker click once, even across Streamlit reruns."""
    if not isinstance(event, dict):
        return None
    click_count = event.get("last_object_clicked_count")
    if not isinstance(click_count, int) or click_count <= 0:
        return None
    last_count = st.session_state.get("map_last_handled_count", 0)
    if click_count <= last_count:
        return None
    st.session_state.map_last_handled_count = click_count
    selected = marker_id_from_event(event, points["contentid"])
    if selected:
        select_tour(selected)
    return selected


def render_map(df, *, interactive=False, map_key=None):
    """Render approved points; only result-list maps navigate to detail on marker click."""
    points = valid_map_points(df)
    if points.empty:
        st.info("표시할 수 있는 지도 좌표가 없습니다.")
        return
    center = [float(points.latitude.median()), float(points.longitude.median())]
    fmap = folium.Map(location=center, zoom_start=8, tiles="OpenStreetMap", control_scale=True)
    colors = {"자연 관광": "green", "인문·문화 관광": "blue"}
    cluster = MarkerCluster().add_to(fmap)
    for tour in points.itertuples():
        record_id = str(tour.contentid)
        popup = (
            "<b>" + html.escape(str(tour.title)) + "</b><br>"
            + html.escape(str(tour.region)) + "<br>"
            + html.escape(str(tour.addr1))
        )
        tooltip = f"{tour.title} ID:{record_id}"
        folium.Marker(
            [tour.latitude, tour.longitude],
            popup=folium.Popup(popup, max_width=260),
            tooltip=tooltip,
            icon=folium.Icon(color=colors.get(tour.category, "gray"), icon="info-sign"),
        ).add_to(cluster)

    events = ["last_object_clicked_tooltip", "last_object_clicked_count"] if interactive else []
    event = st_folium(
        fmap, height=430, use_container_width=True,
        returned_objects=events, key=map_key or ("tour_results_map" if interactive else "tour_detail_map"),
    )
    excluded = len(df) - len(points)
    if excluded:
        st.caption(f"좌표 유효성 검사로 지도에서 제외된 관광지: {excluded}개")
    if interactive and handle_map_selection(event, points):
        st.rerun()
