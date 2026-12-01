# 전남 스마트 관광 AI 통합 서비스 V2 — 개발 및 실행 안내

기존 공개 `main` 앱을 유지하고 별도 브랜치에서 V2를 검증하는 **개발용 통합 프리뷰**입니다.

## 실행

```powershell
git fetch origin
git switch -c test/v2-phase6-integration --track origin/test/v2-phase6-integration
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Streamlit 사이드바에서 `스마트 관광 AI V2` 메뉴를 엽니다.

| 메뉴 | 준비물 | 특징 |
| --- | --- | --- |
| AI 관광 상담 | BM25는 기본, AI 설명은 선택 | LangChain, 관광지 출처 ID |
| AI 여행 에이전트 | LangGraph | 1~3일 조건·ID·지역 검증 |
| 이미지 AI | `OPENAI_API_KEY` | 명시적인 사진 전송, Vision 설명 |
| 관광 분석·날씨 | Open-Meteo 인터넷 연결 | 관광지 **등록 건수**와 모델 기상 데이터 |

주의: CLIP 사진 유사 검색의 인덱스 생성은 사용자가 승인한 이미지 파일과 `contentid` 매핑을 준비한 로컬 환경에서만 실행합니다. 이미지 처리 고용량 모델을 공개 Streamlit 서버에 자동 설치하지 않습니다.

## 배포 전 확인

- 기존 공개 버전 `main`에 바로 병합하지 않습니다.
- 원본 CSV 583건과 승인 579건 정책 유지.
- AI 토큰/날씨 API 요청과 보안/요금 검증.
- 이미지 업로드가 사용자의 명시적 버튼에 의해서만 처리되는지 확인.
- Python 3.11·3.12 및 기존 Streamlit 회귀 테스트.
- 실제 Cloud 배포 전 API 키는 Streamlit Secrets에서 관리.

각 단계 세부 문서: `docs/PHASE2_STEP1_ARCHITECTURE.md`, `docs/PHASE2_STEP2_RAG.md`, `docs/PHASE2_STEP3_LANGGRAPH.md`, `docs/PHASE2_STEP4_MULTIMODAL.md`, `docs/PHASE2_STEP5_LIVE_ANALYTICS.md`, `docs/PHASE2_STEP6_VALIDATION.md`.
