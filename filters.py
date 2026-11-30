"""Sidebar search controls; edits are staged until Search is clicked."""
import streamlit as st
from config import SORT_OPTIONS
from state import reset_filters, submit_filters


def render_sidebar(regions, categories, subcategories):
    with st.sidebar:
        st.title("🔎 관광지 검색")
        st.multiselect("지역 선택", regions, key="regions", placeholder="전체 지역")
        st.multiselect("관광 대분류", categories, key="categories", placeholder="전체 유형")
        st.multiselect("관광 세부분류", subcategories, key="subcategories", placeholder="전체 유형")
        st.text_input("관광지명·키워드·자연어 검색", key="keyword", placeholder="예: 여수 바다 전망")
        st.selectbox("정렬 기준", SORT_OPTIONS, key="sort_option")
        st.checkbox("즐겨찾기만 보기", key="favorites_only")
        st.button("🔍 검색", key="apply_search", on_click=submit_filters, use_container_width=True)
        st.button("🔄 필터 초기화", key="reset_search", on_click=reset_filters, use_container_width=True)
        st.caption("조건 변경은 검색 버튼을 누를 때 적용됩니다. 즐겨찾기는 현재 브라우저 세션에 저장됩니다.")
