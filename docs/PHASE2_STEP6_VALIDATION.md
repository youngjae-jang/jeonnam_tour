# 2차 프로젝트 · 6단계 통합 검증 및 릴리스 점검

## 브랜치 정책

각 단계는 **기존 공개 `main`과 독립된 누적 Draft PR**로 개발합니다.

- Phase1: `feat/v2-phase1-data-contract` -> `main` (#14)
- Phase2: `feat/v2-phase2-langchain-rag` -> Phase1 (#15)
- Phase3: `feat/v2-phase3-langgraph-agent` -> Phase2 (#16)
- Phase4: `feat/v2-phase4-multimodal` -> Phase3 (#17)
- Phase5: `feat/v2-phase5-tour-data-api` -> Phase4 (#18)
- Phase6: `test/v2-phase6-integration` -> Phase5 (#19, 생성 후 확인)

마지막 검증된 헤드 하나로 릴리스 PR을 만드는 방식도 가능하며 **사전 승인 없이 공개 main 병합 금지**.

## 자동 검증

```powershell
python -m pip install -r requirements-dev.txt
python -m pytest -q
python -m streamlit run app.py
```

신규 테스트는 다음 내용을 확인합니다.

- 출처가 확인된 관광지만 반환하는 데이터 계약 + RAG.
- LangGraph StateGraph의 실제 컴파일 및 인메모리 실행(외부 AI 호출 없음).
- 승인된 여행지 ID/지역/일정 기간 검증.
- 이미지 파일 형식 검사, Vision Mock 및 CLIP 임베딩/ID 검증.
- 날씨 API Mock 및 통계 분포.
- V2 Streamlit 메뉴, RAG 검색, 일정 에이전트 버튼.
- 기존 1차 검색/지도/상세/일정 회귀 테스트.

## 최종 실환경 점검 (미완료인 항목은 완료라고 표시하지 않음)

1. 로컬 Python 3.12에서 `requirements.txt` 설치 및 테스트.
2. Streamlit V2 메뉴의 네 탭 UI 실제 브라우저 확인.
3. OPENAI_API_KEY 설정 후 LangChain RAG 유료 호출/출처 표시 확인.
4. 이미지 분석용 JPG/PNG/WebP 실제 업로드 및 Vision 응답 확인.
5. CLIP 모델 로컬 설치 후 **승인된 관광지 ID와 실제 이미지 파일 매핑**을 확보한 상태에서 임베딩 생성·유사 이미지 품질 확인.
6. Open-Meteo 실제 날씨 응답·기준 시각 확인. 운영 시 이용 약관/호출량 검토.
7. 공개 배포 이전 API 비용·속도·개인정보·자원(특히 CLIP, 인덱스 영속성) 점검.
8. 최종 승인 후에만 `main` 병합과 공개 Streamlit 자동 재배포.

## 한계와 향후 작업

- 자연어의 모든 여행 제약을 자동 파싱·준수하는 것은 아닙니다(현재는 명시적 지역/기간/테마 선택).
- 현 579건에는 운영시간·상세 설명이 부족합니다. RAG는 없는 사실을 임의 생성하지 않습니다.
- 외부 축제·숙소·관광객 실적 API는 제공자 조건을 검증하지 않았으므로 구현 범위에서 제외했습니다.
- 공개 Cloud에 로컬 CLIP 모델 및 인덱스를 올리지 않습니다. 이미지 유사 검색은 로컬에서 자료와 모델을 준비한 후 검증해야 합니다.
- 자동 테스트는 실제 브라우저 업로드/지도 클릭, 외부 API 품질을 보증하지 않습니다.
