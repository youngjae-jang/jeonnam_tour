"""Interactive tourism statistics dashboard with explicit, local-data labels."""
from __future__ import annotations

from io import BytesIO

import pandas as pd
import streamlit as st

from config import BASE_DIR
from components.map_view import render_map
from services.dashboard_stats import (
    select_tours, count_by, region_category_matrix, mapped_tours,
    festival_month_counts, festival_region_counts,
)
from services.festival_service import load_festivals
from services.validation import quality_summary


def _csv_button(title, data, file_name, key):
    st.download_button(title, data.to_csv(index=False).encode("utf-8-sig"),
                       file_name=file_name, mime="text/csv", key=key)


def _excel_bytes(sheets: dict[str, pd.DataFrame]) -> bytes:
    output = BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        for name, frame in sheets.items():
            frame.to_excel(writer, sheet_name=name[:31], index=False)
    return output.getvalue()


def render_tourism_statistics(approved_df: pd.DataFrame, raw_df: pd.DataFrame | None = None):
    """Counts represent registered destinations, not arrivals or visitor traffic."""
    st.header("전남 관광 통계 대시보드")
    st.caption("데이터 출처: data/jeonnam.csv | 등록 관광지 기반 통계입니다. 실제 방문객 수·매출·증감률이 아닙니다.")

    regions = sorted(approved_df["region"].dropna().astype(str).unique().tolist())
    categories = sorted(approved_df["category"].dropna().astype(str).unique().tolist())
    left, right = st.columns(2)
    with left:
        selected_regions = st.multiselect("지역 선택 (미선택 시 전체)", regions,
                                           key="stats_regions")
    with right:
        selected_categories = st.multiselect("관광 유형 선택 (미선택 시 전체)", categories,
                                              key="stats_categories")
    selected = select_tours(approved_df, regions=selected_regions, categories=selected_categories)
    a, b, c, d = st.columns(4)
    a.metric("등록 관광지", f"{len(selected):,}곳")
    b.metric("지역", f"{selected['region'].nunique()}개")
    c.metric("관광 유형", f"{selected['category'].nunique()}개")
    d.metric("좌표 확인", f"{len(mapped_tours(selected)):,}곳")
    st.caption("필터는 관광지 차트·지도·내보내기에 적용됩니다. 축제 통계는 아래 별도의 지역 필터를 사용합니다.")

    reg = count_by(selected, "region")
    cats = count_by(selected, "category")
    subs = count_by(selected, "subcategory")
    a, b = st.columns(2)
    with a:
        st.subheader("지역별 등록 관광지")
        if reg.empty: st.info("해당 조건의 관광지가 없습니다.")
        else: st.bar_chart(reg.set_index("region")["count"])
    with b:
        st.subheader("관광 유형별 등록 관광지")
        if cats.empty: st.info("해당 조건의 관광지가 없습니다.")
        else: st.bar_chart(cats.set_index("category")["count"])
    st.subheader("관광 세부분류")
    if not subs.empty:
        st.bar_chart(subs.set_index("subcategory")["count"])
    st.subheader("지역 × 관광 유형 교차 분석")
    matrix = region_category_matrix(selected)
    if not matrix.empty:
        st.dataframe(matrix, use_container_width=True)
    else:
        st.info("교차 분석 대상이 없습니다.")

    st.subheader("관광지 위치 지도")
    located = mapped_tours(selected)
    if located.empty:
        st.info("지도에 표시할 유효한 좌표가 없습니다.")
    else:
        render_map(located, interactive=False, map_key="tour_statistics_map")
        st.caption("위치 분포 지도이며 관광객 밀집도·방문량을 나타내지 않습니다.")

    st.divider()
    st.subheader("축제·행사 통계 (2026년 정적 자료)")
    festival_file = BASE_DIR / "data" / "festivals_region_2026.csv"
    festival_monthly = pd.DataFrame(columns=["month", "events"])
    festival_regions = pd.DataFrame(columns=["region", "events"])
    if festival_file.is_file():
        try:
            items = load_festivals(festival_file)
            area = st.selectbox("축제 지역 범위", ["전체", "전남", "광주"], key="stats_festival_area")
            festival_names = sorted({f.region for f in items if area == "전체" or f.area == area})
            if st.session_state.get("stats_festival_region", "전체") not in ["전체"] + festival_names:
                st.session_state["stats_festival_region"] = "전체"
            festival_region = st.selectbox("축제 시군구", ["전체"] + festival_names, key="stats_festival_region")
            region_filter = "" if festival_region == "전체" else festival_region
            festival_monthly = festival_month_counts(items, area=area, region=region_filter)
            festival_regions = festival_region_counts(
                [f for f in items if not region_filter or f.region == region_filter], area=area)
            st.caption("월별 집계는 행사 기간과 겹치는 각 월에 1건씩 집계하므로 월별 합계가 행사 고유 건수보다 클 수 있습니다.")
            c1, c2 = st.columns(2)
            with c1:
                if festival_monthly.empty: st.info("해당 축제가 없습니다.")
                else: st.bar_chart(festival_monthly.set_index("month")["events"])
            with c2:
                if not festival_regions.empty:
                    st.bar_chart(festival_regions.set_index("region")["events"])
            st.caption("2026년 CSV의 등록 행사 통계입니다. 실제 개최·취소 여부나 2027년 일정은 반영하지 않습니다.")
        except (ValueError, OSError) as exc:
            st.warning(f"축제 자료 처리 오류: {exc}")
    else:
        st.info("축제 스냅샷 자료가 없습니다.")

    st.divider()
    st.subheader("관광 데이터 품질")
    quality = quality_summary(raw_df if raw_df is not None else approved_df)
    quality_df = pd.DataFrame([{"점검 항목": k, "건수": v} for k, v in quality.items()])
    st.dataframe(quality_df, hide_index=True, use_container_width=True)
    st.caption("품질 점검은 등록 데이터 기준이며, 좌표 범위 검사는 행정경계 판정이 아닙니다.")

    st.subheader("통계 자료 내려받기")
    if selected.empty: st.info("선택된 관광지 자료가 없어 관광지 다운로드를 생략합니다.")
    else: _csv_button("관광지 필터 결과 CSV", selected, "tourism_filtered.csv", "stats_csv_tours")
    _csv_button("지역별 통계 CSV", reg, "tourism_regions.csv", "stats_csv_regions")
    _csv_button("축제 월별 통계 CSV", festival_monthly, "festivals_monthly.csv", "stats_csv_festivals")
    # A changed filter must invalidate an earlier Excel export.
    filter_signature = (
        tuple(sorted(selected_regions)), tuple(sorted(selected_categories)),
        st.session_state.get("stats_festival_area", "전체"),
        st.session_state.get("stats_festival_region", "전체"),
    )
    if st.session_state.get("stats_export_filter_signature") != filter_signature:
        st.session_state.pop("stats_export_bytes", None)
        st.session_state["stats_export_filter_signature"] = filter_signature
    if st.button("Excel 통합 보고서 생성", key="stats_make_xlsx"):
        try:
            sheets = {"관광지": selected, "지역": reg, "관광유형": cats,
                      "세부분류": subs, "지역유형": matrix.reset_index(),
                      "축제월별": festival_monthly, "축제지역": festival_regions,
                      "품질": quality_df}
            st.session_state["stats_export_bytes"] = _excel_bytes(sheets)
        except (ImportError, ValueError, OSError) as exc:
            st.error(f"Excel 생성 실패: {exc}")
    if st.session_state.get("stats_export_bytes"):
        st.download_button("통계 보고서 Excel 다운로드", st.session_state["stats_export_bytes"],
                           file_name="jeonnam_tourism_statistics.xlsx",
                           mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                           key="stats_export_xlsx")
