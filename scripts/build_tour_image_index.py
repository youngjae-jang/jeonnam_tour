"""Build an offline CLIP tourism image index from an explicit local manifest.

Usage:
 python -m scripts.build_tour_image_index --manifest photos.csv

photos.csv columns: contentid,image_path
No automatic image downloading, cloud uploads or hidden OpenAI charges.
"""
from __future__ import annotations

import argparse
import csv
from pathlib import Path

from config import DATA_FILE, BASE_DIR
from services.tour_catalog import TourCatalog
from services.image_ai import build_clip_index, _read_image

DEFAULT_OUTPUT = BASE_DIR / ".local_image_index" / "tours.json"


def read_manifest(manifest: str | Path, valid_ids: set[str]) -> dict[str, Path]:
    manifest = Path(manifest).resolve()
    mapping: dict[str, Path] = {}
    with manifest.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if not {"contentid", "image_path"}.issubset(reader.fieldnames or []):
            raise ValueError("CSV에는 contentid,image_path 헤더가 필요합니다.")
        for number, row in enumerate(reader, start=2):
            cid = str(row.get("contentid") or "").strip()
            photo = str(row.get("image_path") or "").strip()
            if cid not in valid_ids:
                raise ValueError(f"{number}행: 승인되지 않은 관광지 ID {cid}")
            if not photo or cid in mapping:
                raise ValueError(f"{number}행: 누락되거나 중복된 관광지 사진")
            path = Path(photo)
            if not path.is_absolute():
                path = manifest.parent / path
            path = path.resolve()
            _read_image(path)
            mapping[cid] = path
    if not mapping:
        raise ValueError("등록할 관광지 사진이 없습니다.")
    return mapping


def create_index(manifest, output=DEFAULT_OUTPUT, *, catalog=None, encoder=None) -> int:
    catalog = catalog or TourCatalog.from_csv(DATA_FILE)
    valid = set(catalog.dataframe()["contentid"].astype(str))
    mapping = read_manifest(manifest, valid)
    index = build_clip_index(mapping, valid, encoder=encoder)
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    index.save(output)
    return len(index.vectors)


def main():
    parser = argparse.ArgumentParser(description="Local photo-to-approved-tour-ID CLIP index")
    parser.add_argument("--manifest", required=True, help="CSV: contentid,image_path")
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT))
    args = parser.parse_args()
    count = create_index(args.manifest, args.output)
    print(f"{count}개 관광지 사진 인덱스 생성: {args.output}")


if __name__ == "__main__":
    main()
