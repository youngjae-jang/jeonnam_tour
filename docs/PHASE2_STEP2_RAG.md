# 2차 2단계: LangChain 관광 정보 RAG

- 조회 기준: `services/tour_catalog.py`의 승인 관광지 579건. 제외 ID를 RAG 근거에 포함하지 않습니다.
- 구현: `services/tourism_rag.py`, `answer_tourism_question()`.
- 첫 단계는 기존 BM25/선택적 FAISS/RRF 검색을 재사용하고 승인된 상위 1~10건만 인용합니다.
- LangChain의 `ChatPromptTemplate`과 `ChatOpenAI`는 **사용자가 LLM 설명을 선택했을 때만** 지연 로딩합니다.
- API 키가 없거나 LLM을 사용하지 않아도 출처 기반 결과를 표시합니다. AI 문장과 서비스에서 검증한 출처 목록을 구분합니다.
- 안전: 출처 필드에 없는 가격/운영시간/이동시간을 지어내지 않도록 프롬프트로 제한하고, 실제 표시 출처는 모델 출력이 아닌 DB 레코드에서만 추출합니다. 모델의 텍스트를 사실로 자동 검증하는 것은 아닙니다.
- `requirements-v2.txt`는 테스트 및 로컬 개발 선택 패키지입니다. 공개 배포 `requirements.txt`에는 추가하지 않습니다.
- 검증: 실 API 호출 없이 grounding, region, no-result, optional LLM mock.
- 다음 단계에서 LangGraph 플로우 및 UI와 연동합니다.

검증: 단계별 PR은 공개 main 병합 전 필수 GitHub Actions 검사를 통과해야 합니다.
