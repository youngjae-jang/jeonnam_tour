"""Streamlit trip planner: grounded day cards, map, and optional AI ordering."""
import os

import pandas as pd
import streamlit as st

from components.map_view import render_map
from services.itinerary import THEMES, generate_itinerary, validate_itinerary
from services.itinerary_ai import reorder_with_ai
from state import select_tour


def render_itinerary_page(approved, semantic=None):
    st.header("✨ AI 여행 일정 추천")
    st.caption("CSV에 등록된 관광지만 추천합니다. 교통시간·영업시간은 포함하지 않습니다.")
    regions = sorted(region for region in approved["region"].dropna().unique() if region != "지역 미상")
    if not regions:
        st.info("추천 가능한 관광지가 없습니다.")
        return

    with st.form("trip_planner_form"):
        region = st.selectbox("여행 지역", regions, key="trip_region")
        days = st.selectbox("여행 기간", [1, 2, 3], format_func=lambda d: {1:"당일", 2:"1박 2일", 3:"2박 3일"}[d], key="trip_days")
        theme = st.selectbox("여행 테마", list(THEMES), key="trip_theme")
        query = st.text_input("관심 키워드 (선택)", key="trip_keyword", placeholder="예: 해변, 케이블카, 고인돌")
        submitted = st.form_submit_button("일정 생성", use_container_width=True)

    if submitted:
        # Querying with BM25 does not require an API key. Semantic retrieval can
        # be integrated in a later audited step once embeddings are available.
        try:
            plan = generate_itinerary(approved, region, days, theme, query=query, semantic=semantic)
            validate_itinerary(plan, approved)
            st.session_state.trip_plan = plan
        except (ValueError, ImportError, KeyError) as exc:
            st.error(f"일정 생성 실패: {exc}")
            st.session_state.pop("trip_plan", None)

    plan = st.session_state.get("trip_plan")
    if plan is None:
        return

    if plan.warning:
        st.info(plan.warning)
    st.caption(f"{plan.region} · {plan.theme} · {len(plan.days)}일 · 기본 검색: {plan.retrieval_mode}")
    if any(plan.days) and os.getenv("OPENAI_API_KEY"):
        if st.button("🤖 AI로 방문 순서 조정", key="trip_ai_reorder"):
            try:
                updated = reorder_with_ai(plan, approved)
                st.session_state.trip_plan = updated
                plan = updated
                st.success("검증된 관광지 ID만 사용하여 방문 순서를 변경했습니다.")
            except (ValueError, KeyError, RuntimeError, ImportError, OSError) as exc:
                st.warning(f"AI 순서 조정 실패: {exc}. 기존 일정은 유지됩니다.")
    elif any(plan.days):
        st.caption("OPENAI_API_KEY가 없으면 AI 순서 조정 없이 기본 일정을 이용합니다.")

    lookup = plan.candidates.set_index(plan.candidates["contentid"].astype(str), drop=False)
    ids = []
    for index, day in enumerate(plan.days, start=1):
        st.subheader(f"{index}일차")
        if not day:
            st.info("추천 가능한 관광지가 부족합니다.")
            continue
        for cid in day:
            if cid not in lookup.index:
                st.error("관광지 정보가 변경되어 일정을 표시할 수 없습니다.")
                return
            tour = lookup.loc[cid]
            ids.append(cid)
            with st.container(border=True):
                st.markdown(f"**{tour['title']}**")
                st.caption(f"{tour['region']} · {tour['subcategory']}")
                st.write(tour["addr1"])
                st.button("관광지 상세보기", key=f"trip_detail_{cid}", on_click=select_tour, args=(cid,))

    if ids:
        st.subheader("🗺️ 전체 일정 관광지 지도")
        selected = approved.loc[approved["contentid"].astype(str).isin(ids)]
        render_map(selected, interactive=False, map_key="trip_itinerary_map")
        st.caption("지도는 관광지 위치를 표시하며 이동 경로나 실제 이동시간은 제공하지 않습니다.")
