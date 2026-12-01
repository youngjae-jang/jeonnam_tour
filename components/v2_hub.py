"""Phase 2 integrated Streamlit hub (isolated from the original search/planner)."""
from __future__ import annotations

import os
from pathlib import Path
import tempfile

import streamlit as st

from services.tour_catalog import TourCatalog
from services.tourism_rag import answer_tourism_question
from services.tour_live_data import tourism_metrics, weather_for_record


def _regional_options(catalog):
    return sorted(catalog.dataframe()["region"].dropna().unique().tolist())


def _render_chat(catalog, regions):
    st.subheader("관광 정보 AI 상담 · Hybrid RAG")
    question = st.text_input("관광지 질문", value="여수 해상케이블카", key="v2_question")
    region = st.selectbox("검색 지역", ["전체"] + regions, key="v2_rag_region")
    explain = st.checkbox("LangChain GPT-4o-mini 설명 생성 (API 비용 발생)", value=False,
                          key="v2_use_llm")
    if st.button("검색 및 답변", key="v2_ask"):
        try:
            result = answer_tourism_question(
                catalog, question, region=None if region == "전체" else region,
                use_llm=explain, limit=5,
            )
            st.write(result.answer)
            st.caption(f"검색 방식: {result.retrieval_mode} · 확인된 출처: {len(result.sources)}건")
            if result.sources:
                st.dataframe(
                    [{"관광지 ID": r.contentid, "이름": r.title, "지역": r.region,
                      "주소": r.address} for r in result.sources],
                    hide_index=True, use_container_width=True,
                )
        except (ValueError, ImportError, RuntimeError) as exc:
            st.error(f"관광 상담 실패: {exc}")


def _render_graph(catalog, regions):
    st.subheader("LangGraph 여행 에이전트")
    region = st.selectbox("여행 지역", regions, key="v2_agent_region")
    days = st.selectbox("여행 기간 (일)", [1, 2, 3], index=1, key="v2_agent_days")
    theme = st.selectbox("여행 테마",
                         ["전체", "자연·힐링", "역사·문화", "가족·체험", "전망·사진"],
                         key="v2_agent_theme")
    question = st.text_input("요청 내용", "추천할 관광지를 알려줘", key="v2_agent_question")
    st.caption("지역·기간·테마는 선택값이 우선하며, AI가 임의 관광지를 추가하지 않습니다.")
    if st.button("LangGraph 일정 생성", key="v2_agent_run"):
        try:
            from agents.tour_graph import run_agent
            result = run_agent(catalog, region=region, days=days, theme=theme,
                               question=question, use_llm=False)
            if result.get("error"):
                st.error(result["error"])
                return
            st.write(result.get("answer", ""))
            if result.get("warning"):
                st.warning(result["warning"])
            for i, ids in enumerate(result.get("itinerary", []), 1):
                st.markdown(f"**{i}일차**")
                if not ids:
                    st.info("추천할 장소가 없습니다.")
                for cid in ids:
                    r = catalog.get(cid)
                    if r:
                        st.write(f"• {r.title} — {r.address} (ID {r.contentid})")
            st.caption("이동 시간·운영 시간은 실시간 검증된 정보가 아닙니다.")
        except (ValueError, ImportError, RuntimeError) as exc:
            st.error(f"여행 에이전트 오류: {exc}")


def _render_image():
    st.subheader("관광 사진 · 음식 이미지 분석")
    st.caption("업로드한 사진은 분석 버튼을 누를 때만 OpenAI Vision API로 전송됩니다.")
    uploaded = st.file_uploader("사진 선택 (JPEG/PNG/WebP, 최대 10MB)",
                                type=["jpg", "jpeg", "png", "webp"], key="v2_image")
    if st.button("이미지 AI 분석", key="v2_analyze"):
        if uploaded is None:
            st.warning("이미지를 선택하세요.")
            return
        if not os.getenv("OPENAI_API_KEY"):
            st.warning("서버 OPENAI_API_KEY가 필요합니다.")
            return
        name = uploaded.name.lower()
        suffix = Path(name).suffix
        if suffix not in {".jpg", ".jpeg", ".png", ".webp"}:
            st.error("지원하지 않는 이미지 형식입니다.")
            return
        if uploaded.size > 10 * 1024 * 1024:
            st.error("10MB 이하의 이미지만 지원합니다.")
            return
        from services.image_ai import analyze_image
        path = None
        try:
            with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as f:
                path = Path(f.name)
                f.write(uploaded.getvalue())
            st.write(analyze_image(path))
        except (ValueError, OSError, ImportError, RuntimeError) as exc:
            st.error(f"이미지 분석 실패: {exc}")
        finally:
            if path is not None:
                path.unlink(missing_ok=True)
    st.info("CLIP 유사 사진 검색은 별도 승인 사진 자료와 로컬 인덱스가 있어야 사용 가능합니다.")


def _render_dashboard(catalog):
    st.subheader("관광지 데이터 분석 및 날씨")
    metrics = tourism_metrics(catalog)
    st.metric("서비스 등록 관광지", metrics["approved_tour_count"])
    st.caption(f"자료: {metrics['data_source']} · 등록 장소 수(방문객 수 아님)")
    st.markdown("**지역별 관광지 분포**")
    st.bar_chart(metrics["region_counts"])
    st.markdown("**관광 유형별 등록 장소**")
    st.bar_chart(metrics["subcategory_counts"])
    region_df = catalog.dataframe()
    valid = region_df.loc[region_df["latitude"].between(33, 36) &
                          region_df["longitude"].between(125, 128.2)]
    if valid.empty:
        return
    options = {str(row["contentid"]): f"{row['title']} ({row['region']})"
               for _, row in valid.iterrows()}
    selected = st.selectbox("날씨 확인 관광지", list(options), format_func=lambda x: options[x],
                            key="v2_weather_location")
    if st.button("현재 날씨 조회", key="v2_weather"):
        try:
            result = weather_for_record(catalog, selected)
            if result is None:
                st.info("기상 조회 가능한 좌표가 없습니다.")
            else:
                st.write(f"기온: {result.temperature_c}°C · 풍속: {result.wind_kmh} km/h")
                st.caption(f"{result.source} · 기상 기준: {result.observed_at} · 조회: {result.retrieved_at}")
        except Exception as exc:
            st.warning(f"기상 정보 조회 실패. 기존 관광 서비스는 계속 사용할 수 있습니다: {exc}")


def render_v2_hub(approved_df):
    """Only call from dedicated menu; legacy UI stays untouched."""
    catalog = TourCatalog(approved_df)
    st.title("전남 스마트 관광 AI 통합 서비스 · V2")
    st.caption("2차 프로젝트 시험 서비스: 기능별 검증을 거쳐 공개 전환합니다.")
    regions = _regional_options(catalog)
    tabs = st.tabs(["AI 관광 상담", "AI 여행 에이전트", "이미지 AI", "관광 분석·날씨"])
    with tabs[0]:
        _render_chat(catalog, regions)
    with tabs[1]:
        _render_graph(catalog, regions)
    with tabs[2]:
        _render_image()
    with tabs[3]:
        _render_dashboard(catalog)
