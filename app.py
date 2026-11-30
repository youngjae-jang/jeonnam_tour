"""Jeonnam tourism dashboard: search cards, dedicated detail, and state restoration."""
import streamlit as st
from config import DATA_FILE, get_restaurant_api_key
from data_service import load_data, apply_filters, service_tours
from state import init_filter_state, save_view_mode
from filters import render_sidebar
from views import render_header, render_metrics, render_table, render_quality
from components.tour_card import render_cards, render_detail, PAGE_SIZE
from components.map_view import render_map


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

    if st.session_state.current_page == "detail":
        try:
            secrets = st.secrets
        except Exception:
            secrets = None
        render_detail(service_df, get_restaurant_api_key(secrets))
        return

    render_sidebar(regions, categories, subcategories)
    saved = st.session_state.applied_filters
    filtered = apply_filters(
        service_df,
        regions=saved["regions"],
        categories=saved["categories"],
        subcategories=saved["subcategories"],
        keyword=saved["keyword"],
        favorite_ids=st.session_state.favorites,
        favorites_only=saved["favorites_only"],
        sort_option=saved["sort_option"],
    )
    render_metrics(filtered)
    with st.expander("🧪 원본 데이터 품질 점검"):
        from services.validation import quality_summary
        st.dataframe(
            [{"점검 항목": key, "건수": value} for key, value in quality_summary(raw_df).items()],
            hide_index=True, use_container_width=True,
        )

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
