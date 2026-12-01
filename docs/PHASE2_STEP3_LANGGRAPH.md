# 2차 3단계: LangGraph AI 여행 에이전트

- 파일: `agents/tour_graph.py`.
- Graph: START → normalize → [invalid이면 finalize] / [valid이면 retrieve → plan → validate] → finalize → END.
- `normalize`: 관광 지역/기간(1~3일)/테마 제약 확인. 질문으로부터 임의 조건을 추측하지 않음.
- `retrieve`: 2단계 RAG 근거 출처와 설명(LLM 선택).
- `plan`: 기존 승인 579건의 일정 생성 함수 재사용, 재생성 무한 루프 없음.
- `validate`: ID 중복·미존재, 지역 범위, 여행 일수 검증.
- `run_agent`: LangGraph 설치 시 인메모리 컴파일·실행. recursion_limit=12.
- 자동 테스트는 노드 단위를 오프라인 검사. 실제 LangGraph 컴파일·호출 및 AI 품질 검증은 선택 패키지 설치와 로컬 실행이 필요합니다.
- 입력 자연어의 여행 제약 자동 추출은 후속 개선 과제로 남겨 두고 사용자 선택 UI의 구조화된 조건을 우선합니다.

검증 기록: 병합 전 GitHub Actions의 필수 검사 성공을 확인합니다.

병합 확인: 상위 단계(main) 반영 이후 신규 필수 검사를 실행합니다.
