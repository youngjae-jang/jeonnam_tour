# 2차 4단계: 멀티모달 관광 AI

- OpenAI Vision: `services/image_ai.py::analyze_image()`은 사용자가 선택한 JPEG/PNG/WebP만 명시적으로 전송합니다. 확장자와 실제 파일 시그니처를 교차 확인하고 파일 10MB 제한을 적용합니다.
- CLIP: `make_clip_encoder()`를 로컬 실행할 때에만 sentence-transformers와 Pillow 및 모델을 로드합니다. 낮은 사양의 PC / Streamlit Cloud에서는 자동 로드하지 않습니다.
- `build_clip_index()`는 image path → contentid 매핑을 받아 유효한 관광지 ID만 등록합니다. 수집된 실제 사진 dataset은 현재 GitHub에 들어 있지 않으므로 사용자 제공 매핑이 있어야 인덱스 생성 가능합니다.
- `ClipTourIndex`는 승인된 관광지 ID와 코사인 유사도를 사용하고 JSON 벡터 인덱스를 재활용합니다. 임의 관광지 신설 금지.
- `requirements-image.txt`는 **선택적 로컬 설치**입니다. 서비스 전체에 무거운 Torch/CLIP 패키지를 기본 설치하지 않습니다.
- 현재 자동 테스트는 fake Vision API 호출 및 fake CLIP 벡터 검증이며, 실사진 모델 성능 및 사용자 브라우저의 이미지 업로드 UI는 후속 실환경 확인이 필요합니다.

검증 기록: 병합 전 GitHub Actions의 필수 검사 성공을 확인합니다.
