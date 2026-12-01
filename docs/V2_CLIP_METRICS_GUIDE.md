# CLIP 관광 사진 검색 품질 자동 평가

이 문서는 실제 관광 사진을 **등록용**과 **테스트용**으로 분리하여 Top-1 / Top-5 / MRR@5를 자동 측정하는 절차입니다.

## 평가 전제

- 인덱스(등록용)는 `scripts.build_tour_image_index`로 먼저 생성합니다.
- 검색 테스트 사진은 **인덱스에 사용한 사진과 다른 원본 사진**이어야 합니다.
- 관광지별 인덱스 사진 1장, 평가 사진 1장 이상을 준비합니다.
- 처음에는 관광지 20곳(등록 사진 20장 + 평가 사진 20장)을 권장합니다. 5곳만으로 시험하면 Top-5가 거의 당연히 100%라 판별력이 낮습니다.
- `contentid`는 `data/jeonnam.csv`에 포함된 승인 ID만 사용합니다.
- 사진 파일과 평가 보고서는 `.local_tour_photos/`, `.local_image_index/` 아래에 보관하여 Git 업로드를 방지합니다.

## 1. 등록 사진 CSV

`.local_tour_photos/photos.csv`

```csv
contentid,image_path
1997202,registered/cablecar_db.jpg
```

위의 ID는 확인된 예시입니다. 나머지 사진은 해당 관광지의 실제 ID를 `data/jeonnam.csv`에서 찾아 연결하세요.

```powershell
python -m pip install -r requirements-image.txt
python -m scripts.build_tour_image_index --manifest .local_tour_photos/photos.csv
```

생성 결과: `.local_image_index/tours.json`. 첫 실행에서 CLIP 모델 다운로드가 필요할 수 있습니다.

## 2. 평가 사진 CSV

`.local_tour_photos/eval.csv`

```csv
contentid,image_path
1997202,queries/cablecar_new_angle.jpg
```

- 다른 각도, 계절, 시간에 촬영한 사진을 선택합니다.
- 평가용 사진을 등록용 인덱스에도 포함하지 마세요.
- 한 관광지에 여러 테스트 사진을 등록할 수 있지만, 같은 파일 경로를 반복해서 넣을 수는 없습니다.
- 정답 ID는 평가 인덱스에 등록된 ID여야 합니다.

## 3. 자동 측정 실행

```powershell
python -m scripts.evaluate_clip_search --manifest .local_tour_photos/eval.csv
```

프로그램은 **등록된 벡터 인덱스를 재활용**하고, 평가 사진에 대해서만 CLIP 모델을 실행합니다.
OpenAI API를 호출하지 않습니다. CLIP 모델 다운로드/CPU 처리 시간이 필요할 수 있습니다.

출력 예시(아래 숫자는 가상값):

```text
Evaluation: 20 queries / 20 indexed tours
Top-1=70.0% Top-5=90.0% MRR@5=0.7800
Results: .local_image_index/evaluation/results.csv
Summary: .local_image_index/evaluation/summary.json
```

두 파일의 사용법:

- `results.csv`: 사진별 정답 ID, 상위 결과 ID, 정답 순위, 점수. `rank_at_limit` 빈값은 정답이 검색 상위 5개 안에 없음을 뜻합니다.
- `summary.json`: 전체 검색 수, 인덱스 관광지 수, Top-1 정확도, Top-5 정확도, MRR@5.

## 지표 해석

- **Top-1**: 정답 관광지가 1위로 검색된 비율
- **Top-5**: 정답이 상위 5개 안에 포함된 비율
- **MRR@5**: 정답 순위가 1~5일 때 역순위 평균. 5위 밖은 0으로 계산
- 코사인 유사도는 **정답 확률이 아닙니다**.
- 평가 결과는 테스트 사진의 구성과 DB에 등록된 경쟁 관광지 수에 따라 달라집니다. 향후 동일 평가셋에서 모델별 성능을 비교하세요.

## 오답 개선 순서

1. `results.csv`에서 `rank_at_limit`이 비거나 2~5인 사진을 먼저 검토.
2. `contentid`와 실제 사진 속 관광지가 올바르게 연결됐는지 확인.
3. 강한 랜드마크 특징이 있는 사진과 유사한 풍경/계절/각도가 다른 사진을 함께 평가.
4. 인덱스 생성과 검색에 **동일한 CLIP 모델**을 사용했는지 확인.
5. 한 관광지당 이미지 1장이라는 현 구조의 한계를 파악하고, 추후 다중 이미지·FAISS로 확장.

## 재현성과 개인정보

- 평가용 이미지와 결과 보고서는 로컬에만 저장하고 Git에 업로드하지 않습니다.
- 테스트 사진은 본인이 촬영했거나 이용허가를 확인한 사진을 사용합니다.
- 실제 사진에 인물의 얼굴이나 개인정보가 포함되면 필요 없는 정보는 제거하세요.
- 현재 PR의 자동 테스트는 **합성 벡터 및 작은 PNG 파일**을 사용합니다. 실사진 CLIP 품질을 측정했다고 간주하지 않습니다.

## CI 확인

실제 사진에 대한 모델 정확도와 자동 평가 코드의 단위 테스트 통과 여부를 구분해 기록합니다.
