"""Phase 2 integrated Streamlit hub (isolated from the original search/planner)."""
from __future__ import annotations

import os
from pathlib import Path
import tempfile
from datetime import timedelta

import streamlit as st

from services.tour_catalog import TourCatalog
from services.tourism_rag import answer_tourism_question
from services.tour_live_data import tourism_metrics, weather_for_record
from services.festival_service import load_festivals, search_festivals, festival_status, local_today
from config import BASE_DIR
from services.travel_request import parse_travel_request
from services.usage_store import record_event, usage_summary, usage_daily, model_cost_breakdown


@st.cache_resource(show_spinner="로컬 CLIP 모델을 로딩하는 중입니다…")
def _cached_clip_encoder():
    from services.image_ai import make_clip_encoder
    return make_clip_encoder()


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
            if result.used_llm and result.sources:
                from services.golden_query_evaluation import audit_answer_references
                audit = audit_answer_references(
                    result.answer, {str(r.contentid) for r in result.sources}
                )
                if audit["unexpected_ids"]:
                    st.warning("AI 답변에 검색 출처와 일치하지 않는 관광지 ID가 있습니다. 출처를 확인하세요.")
                    st.caption("미확인 ID: " + ", ".join(audit["unexpected_ids"]))
                else:
                    st.caption("답변의 명시적 관광지 ID가 검색 출처와 충돌하지 않았습니다. 내용의 사실성을 보증하는 검사는 아닙니다.")
            record_event('rag_answer')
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
    pending = st.session_state.pop("v2_pending_parsed", None)
    if pending:
        if pending.get("region") in regions:
            st.session_state["v2_agent_region"] = pending["region"]
        if pending.get("days") in (1, 2, 3):
            st.session_state["v2_agent_days"] = pending["days"]
        if pending.get("theme") in ("전체", "자연·힐링", "역사·문화", "가족·체험", "전망·사진"):
            st.session_state["v2_agent_theme"] = pending["theme"]
    region = st.selectbox("여행 지역", regions, key="v2_agent_region")
    days = st.selectbox("여행 기간 (일)", [1, 2, 3], index=1, key="v2_agent_days")
    theme = st.selectbox("여행 테마",
                         ["전체", "자연·힐링", "역사·문화", "가족·체험", "전망·사진"],
                         key="v2_agent_theme")
    question = st.text_input("요청 내용", "추천할 관광지를 알려줘", key="v2_agent_question")
    interest = st.text_input("관심 키워드 (선택, 예: 해수욕장·매화마을)",
                             value="", key="v2_agent_interest")
    st.caption("지역·기간·테마는 직접 선택이 기본입니다. 자동 추출은 명시적으로 실행할 때만 적용됩니다.")
    if st.button("요청 문장에서 조건 자동 추출", key="v2_parse_request"):
        try:
            parsed = parse_travel_request(question, regions)
            st.session_state["v2_pending_parsed"] = {"region": parsed.region, "days": parsed.days, "theme": parsed.theme}
            st.session_state["v2_parse_notice"] = "추출된 조건을 적용했습니다. " + " ".join(parsed.warnings)
            st.rerun()
        except ValueError as exc:
            st.warning(str(exc))
    if st.session_state.get("v2_parse_notice"):
        st.info(st.session_state["v2_parse_notice"])
    if st.button("LangGraph 일정 생성", key="v2_agent_run"):
        try:
            from agents.tour_graph import run_agent
            result = run_agent(catalog, region=region, days=days, theme=theme,
                               question=question, use_llm=False,
                               interest_keyword=interest)
            if result.get("error"):
                st.error(result["error"])
                return
            st.write(result.get("answer", ""))
            record_event("trip_created")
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


def _render_image(catalog):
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
            record_event("image_analysis")
        except (ValueError, OSError, ImportError, RuntimeError) as exc:
            st.error(f"이미지 분석 실패: {exc}")
        finally:
            if path is not None:
                path.unlink(missing_ok=True)
    st.divider()
    st.markdown("**CLIP 유사 관광 사진 검색 (로컬 모델)**")
    index_path = BASE_DIR / ".local_image_index" / "tours.json"
    if index_path.is_file():
        st.caption("로컬 관광 사진 인덱스가 준비되었습니다. 검색 버튼을 누를 때만 모델을 실행합니다.")
    else:
        st.info("CLIP 인덱스가 없습니다. docs/V2_IMAGE_EVALUATION.md에 따라 실제 관광 사진으로 먼저 생성하세요.")
    query_image = st.file_uploader(
        "유사 관광지 검색용 사진", type=["jpg", "jpeg", "png", "webp"], key="v2_clip_query"
    )
    if st.button("CLIP 사진 유사 검색", key="v2_clip_search"):
        if query_image is None:
            st.warning("검색할 사진을 선택하세요.")
        elif not index_path.is_file():
            st.warning("로컬 CLIP 이미지 인덱스를 먼저 생성해야 합니다.")
        elif query_image.size > 10 * 1024 * 1024:
            st.error("사진은 10MB 이하여야 합니다.")
        else:
            from services.image_ai import ClipTourIndex
            path = None
            try:
                with tempfile.NamedTemporaryFile(
                    suffix=Path(query_image.name).suffix.lower(), delete=False
                ) as f:
                    path = Path(f.name)
                    f.write(query_image.getvalue())
                valid_ids = set(catalog.dataframe()["contentid"].astype(str))
                index = ClipTourIndex.load(index_path, valid_ids)
                if not index.vectors:
                    st.warning("유효한 관광 이미지가 없습니다.")
                else:
                    encoder = _cached_clip_encoder()
                    matches = index.search_vector(encoder(path), limit=5)
                    st.dataframe(
                        [{"관광지": catalog.get(m.contentid).title, "ID": m.contentid,
                          "유사도": round(m.score, 4)} for m in matches
                         if catalog.get(m.contentid)],
                        hide_index=True, use_container_width=True,
                    )
                    st.caption("유사도는 CLIP 벡터 비교 점수이며 실제 장소를 확정하는 값이 아닙니다.")
            except (ImportError, ValueError, OSError, RuntimeError) as exc:
                st.error(f"로컬 CLIP 검색 실패: {exc}")
            finally:
                if path is not None:
                    path.unlink(missing_ok=True)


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


@st.cache_data(show_spinner=False)
def _load_festival_snapshot(path: str, modified_ns: int):
    return load_festivals(path)


def _render_festivals():
    st.subheader("축제·행사 일정 검색")
    st.caption("첨부 CSV에서 전남 48건·광주 15건을 추출한 2026년 자료입니다. 개최 확정 정보가 아닙니다.")
    snapshot = BASE_DIR / "data" / "festivals_region_2026.csv"
    if not snapshot.exists():
        st.warning("축제 일정 파일이 없습니다.")
        return
    try:
        items = _load_festival_snapshot(str(snapshot), snapshot.stat().st_mtime_ns)
    except (OSError, ValueError) as exc:
        st.error(f"축제 데이터 오류: {exc}")
        return
    today = local_today()
    from services.festival_service import festival_snapshot_overview
    coverage = festival_snapshot_overview(items, as_of=today)
    st.caption(f"CSV에 기록된 행사 기간: {coverage['first']} ~ {coverage['last']} · {coverage['count']}건")
    if coverage["historical_only"]:
        st.warning("모든 등록 행사가 현재 날짜 이전에 종료된 과거 자료입니다. 최신 행사 일정으로 사용하지 마세요.")
    else:
        st.info("현재 또는 미래 날짜에 겹치는 기록이 있어도 실제 개최 여부는 확인되지 않았습니다.")
    area = st.selectbox("행사 지역 범위", ["전남", "광주", "전체"], key="v2_festival_area")
    regions = sorted({item.region for item in items if area == "전체" or item.area == area})
    region = st.selectbox("시·군·구", ["전체"] + regions, key="v2_festival_region")
    left, right = st.columns(2)
    with left:
        start = st.date_input("검색 시작일", today, key="v2_festival_start")
    with right:
        end = st.date_input("검색 종료일", today + timedelta(days=30), key="v2_festival_end")
    keyword = st.text_input("축제명 또는 주소 검색", key="v2_festival_keyword")
    if st.button("축제 검색", key="v2_festival_search"):
        try:
            results = search_festivals(
                items, start=start, end=end, area=area,
                region="" if region == "전체" else region, keyword=keyword,
            )
        except ValueError as exc:
            st.error(str(exc))
            return
        st.metric("선택 기간에 해당하는 행사", len(results))
        if not results:
            st.info("선택 지역·기간에 해당하는 등록 행사가 없습니다. 2027년 이후 일정은 이 2026년 자료로 확인할 수 없습니다.")
        else:
            st.dataframe([
                {"축제명": x.title, "지역": x.region, "시작일": x.start.isoformat(),
                 "종료일": x.end.isoformat(), "자료 상태": festival_status(x, today),
                 "축제 ID": x.contentid, "주소": x.address}
                for x in results
            ], hide_index=True, use_container_width=True)
        st.caption("취소·일정 변경·운영시간은 주최기관 공지를 확인하세요.")


def _render_admin(approved_df=None):
    st.subheader("관리자 사용량 모니터링")
    from services.admin_auth import (admin_password, is_authenticated,
                                     remaining_lock_seconds, attempt_login, logout)
    try:
        secrets = st.secrets
    except (OSError, FileNotFoundError):
        secrets = None
    configured = admin_password(secrets)
    if not configured:
        st.warning("관리자 암호가 설정되지 않았습니다. TOUR_ADMIN_PASSWORD 환경변수 또는 Streamlit secrets를 확인하세요.")
        return
    if not is_authenticated(st.session_state, configured):
        st.session_state.pop("v2_admin_password_version", None)
        remaining = remaining_lock_seconds(st.session_state)
        if remaining:
            st.warning(f"로그인 시도가 잠시 제한되었습니다. 약 {remaining}초 후 다시 시도하세요.")
            return
        with st.form("v2_admin_login_form"):
            entered = st.text_input("관리자 암호", type="password", key="v2_admin_password")
            submitted = st.form_submit_button("관리자 로그인")
        if submitted:
            ok, reason = attempt_login(st.session_state, entered, configured)
            if ok:
                st.rerun()
            elif reason == "locked":
                st.warning("로그인 실패가 반복되어 60초간 시도가 제한됩니다.")
            else:
                st.error("관리자 암호가 올바르지 않습니다.")
        else:
            st.info("암호 입력 후 Enter 또는 관리자 로그인 버튼을 누르세요.")
        return
    if st.button("관리자 로그아웃", key="v2_admin_logout"):
        logout(st.session_state)
        st.session_state.pop("v2_answer_reviews", None)
        for key in ("v2_review_question", "v2_review_answer", "v2_review_sources",
                    "v2_review_note", "v2_review_fact", "v2_review_evidence"):
            st.session_state.pop(key, None)
        st.rerun()
    try:
        rows = usage_summary()
        st.dataframe(rows, hide_index=True, use_container_width=True)
        st.metric("사용 이벤트", sum(r["calls"] for r in rows))
        st.metric("확인된 입력 토큰", sum(r["input_tokens"] for r in rows))
        st.metric("확인된 출력 토큰", sum(r["output_tokens"] for r in rows))
        st.markdown("**일자별 서비스 이용 통계 (UTC 기준)**")
        daily = usage_daily()
        if daily:
            import pandas as pd
            frame = pd.DataFrame(daily)
            trend = frame.pivot_table(index="date_utc", columns="event_type",
                                      values="calls", aggfunc="sum", fill_value=0)
            st.line_chart(trend)
            st.dataframe(frame, hide_index=True, use_container_width=True)
        else:
            st.info("누적된 이용 기록이 없습니다.")

        st.markdown("**모델별 토큰·비용 추정**")
        import json
        import math
        pricing = {}
        raw_pricing = os.getenv("TOUR_MODEL_PRICING_JSON", "")
        if raw_pricing:
            try:
                loaded = json.loads(raw_pricing)
                if not isinstance(loaded, dict):
                    raise ValueError("요금표는 JSON 객체여야 합니다.")
                for model, values in loaded.items():
                    if not isinstance(values, (list, tuple)) or len(values) != 2:
                        raise ValueError("모델 요금은 [입력단가, 출력단가]여야 합니다.")
                    rates = tuple(float(x) for x in values)
                    if not all(math.isfinite(x) and 0 <= x < 10000 for x in rates):
                        raise ValueError("요금이 올바르지 않습니다.")
                    pricing[str(model)] = rates
            except (ValueError, TypeError) as exc:
                st.warning(f"모델별 요금 환경변수를 확인하세요: {exc}")
        by_model = model_cost_breakdown(rows, pricing)
        if by_model:
            st.dataframe(by_model, hide_index=True, use_container_width=True)
            estimated = [r["estimated_usd"] for r in by_model if r["estimated_usd"] is not None]
            if estimated:
                st.metric("계측·단가확인 모델의 추정 비용", f"USD {sum(estimated):.4f}")
            if any(r["estimated_usd"] is None for r in by_model):
                st.warning("일부 모델의 요금이 설정되지 않았습니다. 총 청구액을 의미하지 않습니다.")
        else:
            st.info("LLM 사용 기록이 없습니다.")
        st.caption("정확한 비용은 OpenAI 사용량·청구 내역을 확인하세요. 토큰 미계측 호출은 0으로 표시됩니다.")
        st.caption("로컬 SQLite 파일은 다중 서버/클라우드 재시작 시 영속성을 보장하지 않습니다.")
        st.divider()
        st.subheader("자유형 관광 질문 검색 평가 · 오프라인")
        st.caption("등록 관광지명을 사용해 생성한 설명·위치·여행 질문 30개로 검색 적중률과 실패 유형을 분석합니다. 실제 사용자 질문이나 AI 생성 답변의 사실성 검증은 아닙니다.")
        if st.button("자유형 질문 평가 실행", key="v2_natural_eval_run"):
            from services.conversational_evaluation import evaluate_conversational_queries, summarize_conversational
            from services.tour_catalog import TourCatalog
            with st.spinner("오프라인 질문 검색 평가 중..."):
                checks = evaluate_conversational_queries(TourCatalog(approved_df), limit=30)
            st.session_state["v2_natural_eval_rows"] = [
                {"질문": x.question, "지역": x.region, "질문 유형": x.pattern,
                 "기대 ID": x.expected_id, "검색 1위 ID": x.first_id,
                 "Top-1 성공": x.top1, "Top-5 성공": x.top5,
                 "승인 ID 안전": x.source_safe, "지역 안전": x.region_safe,
                 "실패 유형": x.failure_reason} for x in checks
            ]
            st.session_state["v2_natural_eval_summary"] = summarize_conversational(checks)
        if "v2_natural_eval_summary" in st.session_state:
            import pandas as pd
            score = st.session_state["v2_natural_eval_summary"]
            n1, n2, n3, n4 = st.columns(4)
            n1.metric("평가 문항", score["cases"])
            n2.metric("Top-1", f'{score["top1_percent"]}%')
            n3.metric("Top-5", f'{score["top5_percent"]}%')
            n4.metric("오류·미적중", score["failure_count"])
            if not score["all_approved"] or not score["all_in_region"]:
                st.error("승인 관광지 ID 또는 선택 지역 경계를 위반한 검색 결과가 있습니다.")
            frame = pd.DataFrame(st.session_state["v2_natural_eval_rows"])
            st.dataframe(frame, hide_index=True, use_container_width=True)
            failures = frame[frame["실패 유형"] != "정상"]
            st.markdown("**실패 사례 분석**")
            if failures.empty:
                st.success("이번 평가 문항에서 미적중 사례가 없습니다.")
            else:
                st.dataframe(failures, hide_index=True, use_container_width=True)
            st.download_button("질문 평가 전체 CSV", frame.to_csv(index=False).encode("utf-8-sig"),
                               "jeonnam_natural_query_eval.csv", "text/csv", key="v2_natural_eval_download")
        st.divider()
        st.subheader("검토형 관광 질문 평가 · CSV 골든셋")
        st.caption("관리자가 검토한 질문·기대 관광지 ID를 CSV로 업로드해 오프라인으로 평가합니다. 입력 파일은 서버에 저장하지 않습니다.")
        st.download_button(
            "골든셋 CSV 양식 내려받기",
            "question,expected_contentid,region\n여수 해상케이블카는 어디에 있나요?,1997202,여수시\n".encode("utf-8-sig"),
            file_name="tourism_questions_template.csv", mime="text/csv",
            key="v2_golden_template",
        )
        uploaded_golden = st.file_uploader(
            "검토 완료 질문 CSV (UTF-8, 최대 64KB, 최대 100행)",
            type=["csv"], key="v2_golden_upload"
        )
        if st.button("검토형 질문 평가 실행", key="v2_golden_run"):
            st.session_state.pop("v2_golden_rows", None)
            st.session_state.pop("v2_golden_summary", None)
            if uploaded_golden is None:
                st.warning("먼저 검토 완료된 질문 CSV를 업로드하세요.")
            else:
                try:
                    from services.golden_query_evaluation import (
                        parse_golden_csv, evaluate_golden_questions, summary_golden)
                    from services.tour_catalog import TourCatalog
                    catalog = TourCatalog(approved_df)
                    cases = parse_golden_csv(uploaded_golden.getvalue(), catalog)
                    with st.spinner("질문 검색 평가 중..."):
                        checks = evaluate_golden_questions(catalog, cases)
                    st.session_state["v2_golden_rows"] = [
                        {"질문": x.question, "지역": x.region,
                         "기대 관광지 ID": x.expected_contentid,
                         "검색 1위 ID": x.first_contentid,
                         "Top-1 성공": x.top1, "Top-5 성공": x.top5,
                         "승인 ID 안전": x.approved_only, "지역 안전": x.region_safe,
                         "평가 결과": x.reason} for x in checks
                    ]
                    st.session_state["v2_golden_summary"] = summary_golden(checks)
                except ValueError as exc:
                    st.error(f"평가 입력 또는 실행 오류: {exc}")
        if "v2_golden_summary" in st.session_state:
            import pandas as pd
            score = st.session_state["v2_golden_summary"]
            g1, g2, g3, g4 = st.columns(4)
            g1.metric("평가 문항", score["cases"])
            g2.metric("Top-1", f'{score["top1_percent"]}%')
            g3.metric("Top-5", f'{score["top5_percent"]}%')
            g4.metric("실패·미적중", score["failure_count"])
            if not score["safe"]:
                st.error("출처 ID 또는 지역 범위를 위반한 검색 결과가 있습니다.")
            result_df = pd.DataFrame(st.session_state["v2_golden_rows"])
            st.dataframe(result_df, hide_index=True, use_container_width=True)
            if score["failure_count"]:
                st.markdown("**검색 실패 사례**")
                st.dataframe(result_df[result_df["평가 결과"] != "정상"],
                             hide_index=True, use_container_width=True)
            st.download_button("검토형 평가 CSV 다운로드",
                result_df.to_csv(index=False).encode("utf-8-sig"),
                file_name="tourism_golden_evaluation.csv", mime="text/csv",
                key="v2_golden_export")
            st.caption("Top-1/Top-5는 검색 적중률입니다. AI 답변 문장의 사실성은 별도 전문가 검토가 필요합니다.")
        st.divider()
        st.subheader("관광 AI 답변 사실성·근거 수동 검토")
        st.caption("관리자가 검색 결과와 신뢰할 수 있는 원천 자료를 직접 비교하여 사실성·근거 일치를 판정합니다. 내용은 현재 세션에만 보관하며 저장소나 DB에 저장하지 않습니다.")
        with st.form("v2_answer_review_form"):
            review_question = st.text_area("검토할 관광 질문 (최대 500자)", key="v2_review_question")
            review_answer = st.text_area("검토할 AI 답변 (최대 5000자)", key="v2_review_answer", height=140)
            review_sources = st.text_input("답변 검색에 사용한 관광지 ID (쉼표 구분)", key="v2_review_sources", placeholder="1997202")
            review_fact = st.selectbox("사실성 판단", ["판단 보류", "확인됨", "오류 있음"], key="v2_review_fact")
            review_evidence = st.selectbox("근거 자료와 일치", ["판단 보류", "일치", "불일치"], key="v2_review_evidence")
            review_note = st.text_area("검토 메모 / 확인한 자료 (최대 1000자)", key="v2_review_note")
            review_submitted = st.form_submit_button("검토 결과 추가")
        if review_submitted:
            from services.answer_review import make_review, MAX_REVIEWS
            try:
                previous = st.session_state.get("v2_answer_reviews", [])
                if len(previous) >= MAX_REVIEWS:
                    st.warning("세션당 최대 100건입니다. CSV를 다운로드한 뒤 초기화하세요.")
                else:
                    entry = make_review(
                        TourCatalog(approved_df), question=review_question,
                        answer=review_answer, source_ids=review_sources,
                        fact_judgment=review_fact, evidence_judgment=review_evidence,
                        notes=review_note,
                    )
                    st.session_state["v2_answer_reviews"] = [*previous, entry]
                    st.success("검토 결과를 현재 브라우저 세션에 추가했습니다.")
            except ValueError as exc:
                st.error(f"검토 입력 오류: {exc}")
        answer_reviews = st.session_state.get("v2_answer_reviews", [])
        if answer_reviews:
            from services.answer_review import review_summary, export_reviews_csv
            import pandas as pd
            review_counts = review_summary(answer_reviews)
            r1, r2, r3, r4 = st.columns(4)
            r1.metric("검토 건수", review_counts["검토 건수"])
            r2.metric("사실 오류", review_counts["사실 오류"])
            r3.metric("근거 불일치", review_counts["근거 불일치"])
            r4.metric("ID 검토 필요", review_counts["출처 ID 검토 필요"])
            st.dataframe(pd.DataFrame(answer_reviews), hide_index=True, use_container_width=True)
            st.download_button(
                "수동 검토 CSV 다운로드", export_reviews_csv(answer_reviews),
                file_name="jeonnam_answer_reviews.csv", mime="text/csv",
                key="v2_review_export",
            )
            if st.button("현재 세션 검토 기록 초기화", key="v2_review_clear"):
                st.session_state.pop("v2_answer_reviews", None)
                st.rerun()
            st.caption("이 자료는 질문과 답변 원문을 포함하므로 다운로드 파일을 외부에 공개하지 마세요.")
        st.divider()
        st.subheader("관광 검색 품질 평가 · 로컬 전용")
        st.caption("승인된 관광지 고유 명칭 30개로 BM25 기반 정확한 이름 검색 성공률을 검사합니다. AI 생성 답변의 사실성이나 실제 사용자 검색 품질을 평가하는 것은 아닙니다.")
        if st.button("오프라인 검색 평가 실행", key="v2_admin_eval_run"):
            from services.search_evaluation import evaluate_retrieval, summarize_retrieval
            from services.tour_catalog import TourCatalog
            with st.spinner("관광지 검색 평가 중..."):
                checks = evaluate_retrieval(TourCatalog(approved_df), limit=30)
            st.session_state["v2_retrieval_eval_rows"] = [
                {"질문": x.query, "기대 ID": x.expected_id, "첫 번째 ID": x.first_id,
                 "Top-1 성공": x.matched_top1, "Top-5 성공": x.matched_top5,
                 "승인 ID만 사용": x.source_safe} for x in checks
            ]
            st.session_state["v2_retrieval_eval_summary"] = summarize_retrieval(checks)
        if "v2_retrieval_eval_summary" in st.session_state:
            score = st.session_state["v2_retrieval_eval_summary"]
            a1, a2, a3 = st.columns(3)
            a1.metric("평가 문항", score["cases"])
            a2.metric("Top-1", f'{score["top1_percent"]}%')
            a3.metric("Top-5", f'{score["top5_percent"]}%')
            if not score["source_safe"]:
                st.error("승인된 관광지 목록 밖 ID가 검색 결과에 포함되었습니다.")
            import pandas as pd
            eval_frame = pd.DataFrame(st.session_state["v2_retrieval_eval_rows"])
            st.dataframe(eval_frame, hide_index=True, use_container_width=True)
            st.download_button("검색 평가 CSV 다운로드", eval_frame.to_csv(index=False).encode("utf-8-sig"),
                               "jeonnam_search_evaluation.csv", "text/csv", key="v2_eval_download")
        st.divider()
        st.subheader("서비스 검증 센터 · 읽기 전용")
        st.caption("데이터·설정·축제 자료의 점검 결과입니다. 외부 API 호출이나 CSV 수정은 하지 않습니다.")
        if st.button("품질 및 설정 점검 실행", key="v2_admin_quality_check"):
            from services.quality_checks import build_quality_report
            from config import get_restaurant_api_key
            from config import BASE_DIR
            festival_csv = BASE_DIR / "data" / "festivals_region_2026.csv"
            report = build_quality_report(
                approved_df,
                festival_file=festival_csv,
                api_key_present=bool(os.getenv("OPENAI_API_KEY")),
                restaurant_key_present=bool(get_restaurant_api_key(secrets)),
                admin_password_present=bool(configured),
            )
            st.session_state["v2_quality_report"] = report
        report = st.session_state.get("v2_quality_report")
        if report:
            import pandas as pd
            report_frame = pd.DataFrame(report)
            st.dataframe(report_frame, hide_index=True, use_container_width=True)
            st.download_button("검증 결과 CSV 다운로드", report_frame.to_csv(index=False).encode("utf-8-sig"),
                               "jeonnam_quality_report.csv", "text/csv", key="v2_quality_export")
            st.caption("설정됨은 실제 API 연결 성공을 뜻하지 않습니다. 실시간 외부 연동은 별도 수동 검증이 필요합니다.")
    except (OSError, ValueError) as exc:
        st.error(f"DB 조회 실패: {exc}")


def render_v2_hub(approved_df):
    """Only call from dedicated menu; legacy UI stays untouched."""
    catalog = TourCatalog(approved_df)
    st.title("전남 스마트 관광 AI 통합 서비스 · V2")
    st.caption("2차 프로젝트 시험 서비스: 기능별 검증을 거쳐 공개 전환합니다.")
    regions = _regional_options(catalog)
    tabs = st.tabs(["AI 관광 상담", "AI 여행 에이전트", "축제·행사", "이미지 AI", "관광 분석·날씨", "관리자"])
    with tabs[0]:
        _render_chat(catalog, regions)
    with tabs[1]:
        _render_graph(catalog, regions)
    with tabs[2]:
        _render_festivals()
    with tabs[3]:
        _render_image(catalog)
    with tabs[4]:
        _render_dashboard(catalog)

    with tabs[5]:
        _render_admin()


def _render_weather_only(catalog):
    """Weather is deliberately separate from the tourism statistics dashboard."""
    st.subheader("관광지별 날씨 정보")
    region_df = catalog.dataframe()
    valid = region_df.loc[
        region_df["latitude"].between(33, 36)
        & region_df["longitude"].between(125, 128.2)
    ]
    if valid.empty:
        st.info("날씨를 조회할 수 있는 관광지 좌표가 없습니다.")
        return
    options = {str(row["contentid"]): f"{row['title']} ({row['region']})"
               for _, row in valid.iterrows()}
    selected = st.selectbox("날씨 확인 관광지", list(options),
                            format_func=lambda key: options[key],
                            key="v2_weather_only_location")
    if st.button("현재 날씨 조회", key="v2_weather_only_run"):
        try:
            result = weather_for_record(catalog, selected)
            if result is None:
                st.info("기상 조회 가능한 좌표가 없습니다.")
            else:
                st.write(f"기온: {result.temperature_c}°C · 풍속: {result.wind_kmh} km/h")
                st.caption(f"{result.source} · 기상 기준: {result.observed_at} · 조회: {result.retrieved_at}")
        except Exception as exc:
            st.warning(f"날씨 정보를 조회하지 못했습니다: {exc}")
    st.caption("기상 정보는 실시간 안전 보증이나 여행지 운영 여부를 의미하지 않습니다.")


def render_v2_section(approved_df, section: str):
    """Render one V2 feature; top-level navigation lives in app.py."""
    catalog = TourCatalog(approved_df)
    regions = _regional_options(catalog)
    sections = {
        "AI 관광 상담": lambda: _render_chat(catalog, regions),
        "AI 여행 에이전트": lambda: _render_graph(catalog, regions),
        "축제·행사": _render_festivals,
        "이미지 AI": lambda: _render_image(catalog),
        "날씨 정보": lambda: _render_weather_only(catalog),
        "관리자": lambda: _render_admin(approved_df),
    }
    if section not in sections:
        raise ValueError(f"지원하지 않는 통합 서비스 메뉴: {section}")
    sections[section]()
