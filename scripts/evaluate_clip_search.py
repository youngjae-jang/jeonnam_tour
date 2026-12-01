"""Measure offline tourism photo search with CLIP: Top-1, Top-5, MRR@5.

Usage:
 python -m scripts.evaluate_clip_search --manifest .local_tour_photos/eval.csv

CSV columns: contentid,image_path
Use DIFFERENT photos for index and testing, ideally different days/angles.
"""
from __future__ import annotations

import argparse
from pathlib import Path

from config import BASE_DIR, DATA_FILE
from services.tour_catalog import TourCatalog
from services.image_ai import ClipTourIndex, make_clip_encoder
from services.clip_evaluation import evaluate, read_query_manifest, save_report

DEFAULT_INDEX = BASE_DIR / ".local_image_index" / "tours.json"
DEFAULT_REPORT_DIR = BASE_DIR / ".local_image_index" / "evaluation"


def run_evaluation(manifest, *, index_path=DEFAULT_INDEX, report_dir=DEFAULT_REPORT_DIR,
                   catalog=None, encoder=None):
    catalog = catalog or TourCatalog.from_csv(DATA_FILE)
    approved_ids = set(catalog.dataframe()["contentid"].astype(str))
    index = ClipTourIndex.load(index_path, approved_ids)
    cases = read_query_manifest(manifest, approved_ids, set(index.vectors))
    if encoder is None:
        encoder = make_clip_encoder()
    report = evaluate(index, cases, encoder)
    folder = Path(report_dir)
    save_report(report, folder / "results.csv", folder / "summary.json")
    return report


def main():
    parser = argparse.ArgumentParser(description="Measure tourism CLIP Top-1, Top-5, MRR@5")
    parser.add_argument("--manifest", required=True, help="CSV: contentid,image_path")
    parser.add_argument("--index", default=str(DEFAULT_INDEX))
    parser.add_argument("--output", default=str(DEFAULT_REPORT_DIR))
    args = parser.parse_args()

    result = run_evaluation(args.manifest, index_path=args.index, report_dir=args.output)
    print(f"Evaluation: {result.queries} queries / {result.indexed_tours} indexed tours")
    print(f"Top-1={result.top1:.1%} Top-5={result.top5:.1%} MRR@5={result.mrr_at5:.4f}")
    print(f"Results: {Path(args.output) / 'results.csv'}")
    print(f"Summary: {Path(args.output) / 'summary.json'}")


if __name__ == "__main__":
    main()
