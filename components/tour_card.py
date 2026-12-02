"""Tour search cards and dedicated detail screen."""
import math
import streamlit as st
from state import toggle_favorite, select_tour, back_to_results
from components.restaurant_view import render_restaurants
from components.map_view import render_map

PAGE_SIZE = 10


def page_slice(df, page=1, page_size=PAGE_SIZE):
    """Return a clamped page and subset in the existing ranked order."""
    total_pages = max(1, math.ceil(len(df) / page_size))
    page = max(1, min(int(page), total_pages))
    start = (page - 1) * page_size
    return page, total_pages, df.iloc[start:start + page_size]


def render_cards(df, show_n=PAGE_SIZE):
    st.subheader("🏝️ 관광지 둘러보기")
    if df.empty:
        st.info("조건에 맞는 관광지가 없습니다.")
        return
    # Legacy callers can supply show_n; the search UI uses fixed 10 per page.
    page, pages, rows = page_slice(df, st.session_state.get("result_page", 1), show_n)
    st.session_state.result_page = page
    st.caption(f"총 {len(df)}건 · {page}/{pages}페이지 · 페이지당 {show_n}건")
    for start in range(0, len(rows), 2):
        cols = st.columns(2, gap="medium")
        for col, (_, tour) in zip(cols, rows.iloc[start:start + 2].iterrows()):
            with col:
                with st.container(border=True):
                    if tour["firstimage"]:
                        st.image(tour["firstimage"], use_container_width=True)
                    else:
                        st.info("🖼️ 등록된 사진이 없습니다.")
                    st.markdown("**" + str(tour["title"]) + "**")
                    st.caption(f"📍 {tour['region']} · {tour['subcategory']}")
                    buttons = st.columns(2)
                    tour_id = str(tour["record_id"])
                    buttons[0].button(
                        "★ 즐겨찾기 해제" if tour_id in st.session_state.favorites else "☆ 즐겨찾기",
                        key=f"fav_{tour_id}", on_click=toggle_favorite, args=(tour_id,), use_container_width=True,
                    )
                    buttons[1].button(
                        "상세보기", key=f"detail_{tour_id}", on_click=select_tour,
                        args=(tour_id,), use_container_width=True,
                    )
    if pages > 1:
        previous, center, following = st.columns([1, 2, 1])
        previous.button(
            "◀ 이전", key="result_prev", disabled=page <= 1,
            on_click=_set_page, args=(page - 1,), use_container_width=True,
        )
        center.caption(f"페이지 {page} / {pages}")
        following.button(
            "다음 ▶", key="result_next", disabled=page >= pages,
            on_click=_set_page, args=(page + 1,), use_container_width=True,
        )


def _set_page(page):
    st.session_state.result_page = page


def render_detail(df, restaurant_api_key=""):
    """Render one dedicated detail view. No other search cards share the screen."""
    chosen = str(st.session_state.get("selected_tour", ""))
    if not chosen:
        return
    match = df[df["record_id"].astype(str).eq(chosen)]
    if match.empty:
        st.session_state.selected_tour = ""
        st.session_state.current_page = "search"
        return
    tour = match.iloc[0]
    st.button("← 이전 화면으로 돌아가기", key="back_to_search", on_click=back_to_results)
    st.subheader(str(tour["title"]))
    st.write("**주소:**", tour["addr1"])
    st.write("**지역 / 유형:**", tour["region"], "/", tour["category"], "/", tour["subcategory"])
    st.write("**관광지 ID:**", tour["contentid"])
    if tour["firstimage"]:
        st.image(tour["firstimage"], use_container_width=True)
    else:
        st.info("등록된 사진이 없습니다.")
    from services.detail_web_search import missing_description
    description = tour.get("description", "")
    if not missing_description(description):
        st.write(str(description).strip())
    else:
        st.caption("원본 데이터에 상세 소개가 없어 기본 정보만 표시합니다.")
        st.markdown("**AI 웹 검색으로 상세정보 보완**")
        st.caption("등록 데이터는 변경하지 않습니다. 버튼을 눌렀을 때만 웹 검색을 수행하며 API 이용료가 발생할 수 있습니다.")
        if st.button("AI로 관광지 정보 검색", key=f"detail_ai_search_{chosen}"):
            if not __import__("os").getenv("OPENAI_API_KEY"):
                st.warning("OPENAI_API_KEY 환경변수를 먼저 설정하세요.")
            else:
                try:
                    from services.detail_web_search import search_missing_description
                    result = search_missing_description(str(tour["title"]), str(tour["region"]), str(tour["addr1"]))
                    st.session_state[f"detail_ai_result_{chosen}"] = result
                except Exception as exc:
                    st.error(f"AI 검색을 완료하지 못했습니다. 네트워크·API 설정을 확인하세요: {type(exc).__name__}")
        supplement = st.session_state.get(f"detail_ai_result_{chosen}")
        if supplement is not None:
            if supplement.sources:
                st.info("AI 웹 검색으로 보완한 정보입니다. 원본 관광지 데이터와 다를 수 있습니다.")
                st.write(supplement.summary)
                st.markdown("**확인에 사용한 웹 출처**")
                for label, url in supplement.sources:
                    st.markdown(f"- [{label}]({url})")
            else:
                st.info(supplement.summary)
    st.subheader("🗺️ 관광지 위치")
    render_map(match)
    render_restaurants(tour, restaurant_api_key)
