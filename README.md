# 전남 관광 대시보드 V2

실제 관광 데이터 CSV를 기반으로 만든 Streamlit 관광 분석 웹앱입니다.

## 구조

- `app.py` — 진입점: 로딩 → 세션 → 필터 → 화면 실행
- `config.py` — 경로 / 관광분류 / 기본 필터 / CSS / 맛집 검색 설정
- `data_service.py` — Streamlit 캐시 어댑터
- `services/tour_data.py` — UI와 분리된 CSV 정규화·검색·정렬·필터
- `services/restaurant_api.py` — 카카오 로컬 음식점 반경 검색
- `services/restaurant_search.py` — 네이버·카카오 지도 검색 링크 생성
- `state.py` — 세션 초기화, 전체 필터 초기화, 즐겨찾기와 관광지 선택
- `filters.py` — 사이드바 위젯
- `views.py` — 지표·차트·품질 점검·다운로드
- `services/validation.py` — 필수 컬럼, 좌표 및 품질 점검
- `services/statistics.py` — 집계
- `components/map_view.py` — Folium 마커클러스터·팝업 지도
- `components/tour_card.py` — 관광지 카드·즐겨찾기·상세보기
- `tests/test_ui_detail.py` — Streamlit AppTest 상세보기 렌더링 검사
- `tests/` — 자동 테스트
- `data/jeonnam.csv` — 원본 데이터 (수정하지 않음)

## 실행 (VS Code 터미널)

```powershell
pip install -r requirements.txt
streamlit run app.py
```

실시간 주변 음식점 검색에는 카카오 REST API 키가 필요합니다. `KAKAO_REST_API_KEY` 환경 변수 또는 Streamlit Secrets에 설정하면 상세 보기에서 반경을 지정해 음식점을 거리순으로 볼 수 있습니다. 키가 없으면 네이버 지도·카카오맵 검색 링크를 계속 사용할 수 있습니다.

## 테스트

```powershell
pip install -r requirements-dev.txt
python -m pytest -q
```

## 기능

1. 필수 컬럼·사진·지역·좌표·중복 등 품질 점검
2. 관광지 클릭 상세보기 (원본 소개글이 없는 경우 기본 정보만 표기)
3. 관광지명/지역/주소 통합 검색
4. 지도 마커 클러스터, 장소명 툴팁 및 주소 팝업
5. `cat2` 세부분류
6. 이름 오름/내림차순, 지역명, 등록일 정렬
7. `st.session_state` 즐겨찾기·관광지 선택 상태 (브라우저 연결 종료 후 영구 유지하지 않음)
8. CSV mtime 기반 캐시 무효화 (`@st.cache_data`)
9. 카드와 테마 CSS, 2열 차트·지도 배치
10. pytest 데이터·필터·지도좌표 테스트
11. 선택 관광지 좌표 기준 음식점 반경 검색 (카카오 로컬 API 키 필요)
12. 새로운 관광 분류 코드도 코드와 함께 화면에 표시

## 주의사항

- 지도좌표 검증은 넓은 경위도 영역 검사입니다. **정확한 행정경계 검증은 아닙니다.**
- 즐겨찾기는 데이터베이스에 저장하지 않으며 브라우저 세션 동안만 유지됩니다.
- 원본 데이터에 관광지 상세 본문이 없을 수 있어 별도의 설명을 지어내지 않습니다.
- 이미지 URL이 없는 장소는 안내 문구로 대체됩니다.
- 사진 외부 호스팅이 차단되면 이미지가 표시되지 않을 수 있습니다.

## GitHub / Streamlit Cloud

전체 폴더를 GitHub 저장소 루트에 커밋하고 Streamlit Community Cloud에서 `app.py`를 메인 파일로 선택합니다.
민감한 API 키 등은 GitHub에 올리지 말고 앱의 Secrets에 저장하세요.

## 확장 자동 테스트 (V2 테스트 보강)
- 자세한 내용: [TESTING_GUIDE.md](TESTING_GUIDE.md)
- 설치: `python -m pip install -r requirements-dev.txt`
- 실행: `python -m pytest -q`
- 커버리지: `python -m pytest --cov=data_service --cov=state --cov=services --cov-report=term-missing`
- 커버리지 측정은 명령에 지정된 모듈만 포함합니다. AppTest 상세보기 테스트는 별도로 실행됩니다.

## 보안 및 이메일 개인정보 보호

API 키 저장 방법, 로컬 Git 작성자 이메일 설정과 자동 보안 검사는 [SECURITY.md](SECURITY.md)를 참고하세요. 실제 비밀값은 소스에 넣지 않습니다.

## 하이브리드 검색 (개발 브랜치)

- 지역·분류·즐겨찾기는 Pandas의 강제 필터입니다. 키워드 입력은 BM25 후보 20건과 (있는 경우) FAISS 후보 20건을 RRF(k=60)로 합칩니다.
- 정확한 관광지명은 최상위로 우선합니다. 제외 대상 4건은 검색·지도에 포함하지 않습니다.
- 기본 설치(`pip install -r requirements.txt`)에서는 **BM25 검색만** 동작합니다. FAISS 없이도 기능을 사용할 수 있습니다.
- 의미 검색을 켜려면 별도로 `pip install -r requirements-semantic.txt`를 실행하고 `OPENAI_API_KEY`를 설정한 후, 앱의 **FAISS 인덱스 생성 또는 재생성** 버튼을 누릅니다. 생성 시 OpenAI 임베딩 API 요금이 발생합니다.
- 서비스 대상 579건에 대한 FAISS 인덱스는 `.local_search_index/`에 저장되며 Git 추적에서 제외합니다. 인덱스의 데이터·모델·분류 버전이 바뀌면 재생성해야 합니다.
- 기존 다른 프로젝트의 FAISS 저장물은 메타데이터·식별자 구조가 다르므로 자동으로 호환되지 않습니다.
- 기존 CSV에는 상세 본문이 없으므로 의미 검색 품질에는 한계가 있습니다. 실제 Precision@5 등 성능 검증 결과는 아직 없습니다.
- 검색 질의가 있을 때 기존 FAISS 인덱스를 이용하더라도 OpenAI 질의 임베딩 호출 비용이 발생할 수 있습니다. API 키가 없다면 BM25 모드로 사용하십시오.

## 5차: 여행 일정 추천 (Draft PR)

- 메뉴에서 **AI 여행 추천**을 선택해 지역, 당일/1박 2일/2박 3일, 테마, 선택 키워드를 입력합니다.
- 기존 서비스 정책을 통과한 CSV 579건에서만 후보를 고릅니다. 테마는 자연·힐링(A0101, A0102), 역사·문화(A0201), 가족·체험(A0202~A0204), 전망·사진(A0205/A0101), 전체입니다.
- 관심 키워드를 입력하면 기존 BM25 또는 준비된 FAISS+RRF로 후보를 검색하며, 키워드가 없으면 CSV에 등록된 순서의 후보를 사용합니다. 하루 최대 3곳이며, 실제로 후보가 부족하면 채우지 않습니다.
- 방문지 순서는 참고용 직선거리 기반입니다. 실시간 교통, 실제 주행·도보 경로, 소요 시간, 운영시간, 안전성은 보장하지 않습니다.
- OpenAI API 키가 있을 때 **AI로 방문 순서 조정** 버튼을 누르면 `gpt-4o-mini`가 이미 선택된 관광지 ID의 순서만 재배열합니다. 응답에서 없는 ID, 중복 ID, 누락, 일자별 개수 변동이 발견되면 거부하고 기존 일정을 보존합니다.
- OpenAI API 키가 없어도 기본 일정 생성·일자별 목록·전체 관광지 지도가 작동합니다. AI 순서 조정 및 FAISS 임베딩 호출에는 API 비용이 발생할 수 있습니다.
- 관광지 상세보기에서 이전 화면으로 복귀할 때 검색 또는 일정 메뉴 상태를 유지합니다. 일정 정보는 현재 브라우저 세션에서만 유지됩니다.
- 자동 테스트는 데이터 적합성·중복·존재하지 않는 ID 차단 및 AI 응답 검증을 검사합니다. 실제 브라우저 상호작용과 일정의 여행 편의성은 별도 수동 검증이 필요합니다.
