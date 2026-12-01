# 2차 프로젝트 · 1단계: 통합 아키텍처 및 관광 데이터 계약

상태: **개발 브랜치에서 검증 중** — 공개 Streamlit Cloud의 `main`에는 자동 반영하지 않습니다.

## 목적

기존 관광 검색/일정/지도 기능을 유지하면서 2차 LangChain·LangGraph·RAG·멀티모달 시스템에 재사용할 **Streamlit 독립 데이터 경계**를 확립합니다. 이 단계에서는 AI 에이전트나 신규 메뉴를 추가하지 않습니다.

## 서비스 구조

```text
Streamlit (app.py, components/)                 [기존 운영 UI]
    -> services/tour_data.py                    [CSV 정규화·승인 필터]
    -> services/tour_catalog.py                 [2차 공통 데이터 계약]
         |-- TourRecord: 수정 불가, 소스 근거형 관광지 레코드
         |-- TourCatalog: 승인 정책 + ID 조회 + 복사 반환
         |-- filter(): 기존 Pandas 필터 재사용
         |-- search(): 기존 BM25/선택적 FAISS/RRF 재사용
         `-- itinerary(): 기존 일정 생성·ID 검증 재사용
    -> services/hybrid_search.py                 [기존 검색 엔진]
    -> services/itinerary.py                     [기존 일정 엔진]

추후 2차-2단계: LangChain Retrieval Tool -> TourCatalog
추후 2차-3단계: LangGraph 검색·일정 노드 -> TourCatalog
```

## 공통 데이터 필드 계약

`TourRecord`는 `contentid`를 유일한 공개 참조키로 사용합니다.

| 필드 | 타입 | 출처/설명 |
| --- | --- | --- |
| contentid | str | 원본 관광 데이터 ID; 승인된 데이터만 허용 |
| title | str | 관광지명 |
| region | str | 주소로부터 정규화한 시·군 |
| category | str | 관광 분류명 |
| subcategory | str | 관광 세부 분류명 |
| cat2 | str | 원본 세부 분류 코드 |
| address | str | 원본 주소 `addr1` |
| latitude, longitude | float 또는 None | 유효한 지도 좌표만 보존 |
| image_url | str | 정규화한 이미지 URL, 없으면 빈 문자열 |

`TourRecord`는 frozen dataclass입니다. 누락 필드는 비어 있는 값으로 표현하며 운영시간·비용·교통시간·설명문을 생성하지 않습니다. 지도 좌표 범위는 정밀 행정 경계가 아닌 기존 범위 검사입니다.

## 데이터 승인 정책

- 원본 CSV `data/jeonnam.csv`: 583개 행, 수정 금지.
- 관광 서비스 승인: 4개 제외 ID `2754979`, `126323`, `588738`, `3454383` 제외 → 579개 관광지.
- `TourCatalog`는 승인 후 ID 중복·빈값을 거부합니다.
- `get(contentid)`은 승인된 관광지에만 접근하며 조회 실패는 `None`을 반환합니다.
- `dataframe()`은 방어적 복사본을 반환해 원본 객체의 변경을 방지합니다.
- `search()`와 `itinerary()`는 기존 검증 모듈을 사용하며 출처 없는 관광지 생성을 금지합니다.
- FAISS 및 OpenAI 호출은 이 단계에서 새로 유발하지 않습니다. 외부 API 없이 기본 검증이 가능합니다.

## 1단계 경계 및 이행 계획

- 변경 추가: `services/tour_catalog.py`, `tests/test_tour_catalog.py`, 이 설계 문서.
- 기존 UI, CSV, 필터, 검색·일정 생성 API의 동작은 변경하지 않습니다.
- 다음 단계에서 **기존 UI와 신규 에이전트가 동시에 같은 카탈로그를 사용하도록 점진적 연결**합니다.
- `main` 병합은 별도 검증 및 승인 후 진행합니다. 2차 개발 브랜치는 공개 앱에 자동 배포하지 않습니다.

## 실행 및 검증

```powershell
python -m pip install -r requirements-dev.txt
python -m pytest -q
python -m pytest -q tests/test_tour_catalog.py
python -m streamlit run app.py
```

수용 기준:
1. 583개 원본/579개 승인 레코드와 4개 제외 ID 정책 유지.
2. 새로운 공통 모델의 불변성·ID 안전성·복사 보장.
3. 기존 검색·일정 결과 및 제약 일치.
4. Python 3.11·3.12 자동 검사 통과.
5. 기존 Streamlit 검색·상세·지도·일정 흐름 회귀 없음.

## 현재 한계

이 단계는 코어 데이터 계약을 추가하는 단계입니다. 자연어 AI 상담, LangChain 체인, LangGraph 워크플로, Vision/CLIP, 관광 공공 API 및 운영 대시보드는 **후속 2~6단계의 범위**이며 구현 완료로 표시하지 않습니다.
