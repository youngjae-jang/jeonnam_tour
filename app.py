"""Jeonnam tourism dashboard: search cards, dedicated detail, and state restoration."""
import os
import streamlit as st
from config import DATA_FILE, get_restaurant_api_key
from data_service import load_data, apply_filters, service_tours
from state import init_filter_state, save_view_mode, save_service_section, restore_service_section
from filters import render_sidebar
from views import render_header, render_metrics, render_table, render_quality
from components.tour_card import render_cards, render_detail, PAGE_SIZE
from components.map_view import render_map
from components.itinerary_view import render_itinerary_page
from services.hybrid_search import hybrid_search
from services.semantic_index import build_index, load_index, signature, DEFAULT_INDEX_DIR


@st.cache_resource(show_spinner=False, max_entries=3)
def _cached_faiss_load(data_signature, index_mtime_ns, _service_df):
    """Cache loaded FAISS index. Signature and file mtime invalidate stale indexes."""
    return load_index(_service_df)


def main():
    st.set_page_config(page_title="전남 관광 대시보드", page_icon="🌊", layout="wide")
    render_header()
    if not DATA_FILE.exists():
        st.error(f"CSV 파일을 찾지 못했습니다: {DATA_FILE}")
        st.stop()
    try:
        raw_df = load_data(str(DATA_FILE), DATA_FILE.stat().st_mtime_ns)
    except (ValueError, UnicodeError, OSError) as exc:
        st.error(f"데이터를 불러오지 못했습니다: {exc}")
        st.stop()

    service_df = service_tours(raw_df)
    regions = sorted(service_df.region.dropna().unique().tolist())
    categories = sorted(service_df.category.dropna().unique().tolist())
    subcategories = sorted(service_df.subcategory.dropna().unique().tolist())
    init_filter_state(regions, categories, subcategories)

    if st.session_state.current_page != "detail":
        restore_service_section()
        with st.sidebar:
            st.markdown("### 스마트 관광 AI V2")
            st.radio("서비스 메뉴", [
                "관광지 탐색", "AI 여행 일정", "AI 관광 상담", "축제·행사",
                "이미지 AI", "관광 통계", "날씨 정보", "관리자"
            ], key="service_section", on_change=save_service_section)
    if st.session_state.current_page == "detail":
        try:
            secrets = st.secrets
        except Exception:
            secrets = None
        render_detail(service_df, get_restaurant_api_key(secrets))
        return

    section = st.session_state.get("service_section", "관광지 탐색")
    if section == "관광 통계":
        from components.statistics_dashboard import render_tourism_statistics
        render_tourism_statistics(service_df, raw_df)
        return
    if section in ("AI 관광 상담", "축제·행사", "이미지 AI", "날씨 정보", "관리자"):
        from components.v2_hub import render_v2_section
        render_v2_section(service_df, section)
        return
    if section == "AI 여행 일정":
        st.header("AI 여행 일정")
        mode = st.radio("일정 추천 방식", ["기본 일정 추천", "LangGraph AI 에이전트"],
                        key="v2_trip_mode", horizontal=True)
        if mode == "LangGraph AI 에이전트":
            from components.v2_hub import render_v2_section
            render_v2_section(service_df, "AI 여행 에이전트")
            return
        semantic = None
        if os.getenv("OPENAI_API_KEY"):
            try:
                index_file = DEFAULT_INDEX_DIR / "tours.faiss"
                if index_file.is_file():
                    semantic = _cached_faiss_load(
                        signature(service_df), index_file.stat().st_mtime_ns, service_df
                    )
            except (ImportError, OSError, RuntimeError):
                semantic = None
        render_itinerary_page(service_df, semantic=semantic)
        return
    render_sidebar(regions, categories, subcategories)
    saved = st.session_state.applied_filters
    filtered = apply_filters(
        service_df,
        regions=saved["regions"],
        categories=saved["categories"],
        subcategories=saved["subcategories"],
        keyword="",
        favorite_ids=st.session_state.favorites,
        favorites_only=saved["favorites_only"],
        sort_option="기본순",
    )
    query = saved["keyword"].strip()
    if query:
        semantic = None
        semantic_status = "BM25"
        try:
            index_file = DEFAULT_INDEX_DIR / "tours.faiss"
            file_mtime = index_file.stat().st_mtime_ns if index_file.is_file() else 0
            semantic = (
                _cached_faiss_load(signature(service_df), file_mtime, service_df)
                if os.getenv("OPENAI_API_KEY") and file_mtime else None
            )
            if semantic is not None:
                semantic_status = "BM25 + FAISS + RRF"
        except ImportError:
            pass
        try:
            ranked = hybrid_search(filtered, query, semantic=semantic)
        except Exception as exc:
            st.error(f"검색 요청에 실패했습니다: {exc}")
            st.stop()
        filtered = ranked.rows
        st.session_state.last_search_mode = ranked.mode
        st.caption(f"검색 방식: {semantic_status} · 검색 후보 {len(filtered)}건")
    else:
        st.session_state.last_search_mode = "filter"

    if saved["sort_option"] != "기본순":
        filtered = apply_filters(filtered, sort_option=saved["sort_option"])

    render_metrics(filtered)
    with st.expander("🧪 원본 데이터 품질 점검"):
        from services.validation import quality_summary
        st.dataframe(
            [{"점검 항목": key, "건수": value} for key, value in quality_summary(raw_df).items()],
            hide_index=True, use_container_width=True,
        )

    with st.expander("🔧 FAISS 의미 검색 설정", expanded=False):
        st.caption("FAISS는 선택 사항입니다. 기존 로컬 인덱스가 없다면 BM25만으로 검색합니다.")
        st.caption("인덱스 생성 시 OpenAI 임베딩 API 비용이 발생합니다. 실행 버튼을 눌렀을 때만 생성합니다.")
        if st.button("FAISS 인덱스 생성 또는 재생성", key="build_faiss_index"):
            if not os.getenv("OPENAI_API_KEY"):
                st.error("OPENAI_API_KEY 환경변수를 먼저 설정하세요.")
            else:
                try:
                    count = build_index(service_df)
                    st.success(f"FAISS 인덱스에 {count}건 저장했습니다. 다시 검색하세요.")
                except (ImportError, ValueError, OSError, RuntimeError) as exc:
                    st.error(f"FAISS 인덱스 생성 실패: {exc}")

    if filtered.empty:
        st.info("조건에 맞는 관광지가 없습니다. 필터를 초기화해 보세요.")
        return

    st.radio("검색 결과 보기", ["카드", "지도"], key="view_mode", horizontal=True, on_change=save_view_mode)
    if st.session_state.view_mode == "지도":
        st.subheader("🗺️ 검색 결과 지도")
        render_map(filtered, interactive=True, map_key=f"tour_results_map_{st.session_state.map_epoch}")
    else:
        render_cards(filtered, PAGE_SIZE)
    render_table(filtered)


if __name__ == "__main__":
    main()
