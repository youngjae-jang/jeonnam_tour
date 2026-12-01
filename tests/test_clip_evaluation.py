"""Offline CLIP evaluation regression tests; no model downloads or HTTP."""
import base64
import csv
import json

import pytest

from config import DATA_FILE
from services.tour_catalog import TourCatalog
from services.image_ai import ClipTourIndex
from services.clip_evaluation import QueryCase, evaluate, read_query_manifest, save_report
from scripts.evaluate_clip_search import run_evaluation

# The repository already tests that the raw image is a genuine 1px PNG. We
# reuse that fixture to test manifest validation instead of requiring Pillow.
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/Q/8AAAAASUVORK5CYII=")


def _photo(path):
    path.write_bytes(PNG)
    return path


def _manifest(path, rows):
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["contentid", "image_path"])
        writer.writerows(rows)
    return path


def test_metrics_use_real_rank_not_cosine_as_probability(tmp_path):
    ids = {str(i) for i in range(1, 7)}
    vectors = {str(i): [float(i == j) for j in range(1, 7)] for i in range(1, 7)}
    index = ClipTourIndex(vectors, ids)
    first = QueryCase("1", _photo(tmp_path / "q1.png"))
    second = QueryCase("3", _photo(tmp_path / "q2.png"))
    def encoder(path):
        if path.name == "q1.png":
            return [1, 0, 0, 0, 0, 0]
        # Choose rank 3 for expected ID 3 (scores: 1 > 2 > 3).
        return [0.9, 0.8, 0.7, 0, 0, 0]
    report = evaluate(index, (first, second), encoder)
    assert report.queries == 2
    assert report.indexed_tours == 6
    assert report.top1 == pytest.approx(0.5)
    assert report.top5 == pytest.approx(1.0)
    assert report.mrr_at5 == pytest.approx((1 + 1/3) / 2)
    assert report.results[0].rank == 1
    assert report.results[1].rank == 3
    save_report(report, tmp_path / "results.csv", tmp_path / "summary.json")
    summary = json.loads((tmp_path / "summary.json").read_text(encoding="utf-8"))
    assert summary["top1"] == 0.5
    assert len((tmp_path / "results.csv").read_text(encoding="utf-8-sig").splitlines()) == 3


def test_rank_outside_top5_scores_zero(tmp_path):
    ids = {str(i) for i in range(1, 7)}
    index = ClipTourIndex({str(i): [float(i == j) for j in range(1, 7)]
                           for i in range(1, 7)}, ids)
    case = QueryCase("6", _photo(tmp_path / "q6.png"))
    report = evaluate(index, (case,), lambda path: [1, 2, 3, 4, 5, 0])
    assert report.top1 == 0
    assert report.top5 == 0
    assert report.mrr_at5 == 0
    assert report.results[0].rank is None


def test_query_manifest_requires_approved_indexed_ids_and_unique_photos(tmp_path):
    photo = _photo(tmp_path / "valid.png")
    manifest = tmp_path / "eval.csv"
    approved = {"1997202", "126669"}
    indexed = {"1997202"}
    _manifest(manifest, [["126669", photo.name]])
    with pytest.raises(ValueError, match="인덱스에 없는"):
        read_query_manifest(manifest, approved, indexed)
    _manifest(manifest, [["999999", photo.name]])
    with pytest.raises(ValueError, match="승인되지"):
        read_query_manifest(manifest, approved, indexed)
    _manifest(manifest, [["1997202", photo.name], ["1997202", photo.name]])
    with pytest.raises(ValueError, match="중복"):
        read_query_manifest(manifest, approved, indexed)
    _manifest(manifest, [["1997202", "missing.png"]])
    with pytest.raises(OSError):
        read_query_manifest(manifest, approved, indexed)


def test_cli_workflow_generates_files_with_mock_encoder(tmp_path):
    catalog = TourCatalog.from_csv(DATA_FILE)
    image = _photo(tmp_path / "actual_test_photo.png")
    manifest = _manifest(tmp_path / "eval.csv", [["1997202", image.name]])
    vector_path = tmp_path / "tours.json"
    ClipTourIndex({"1997202": [1, 0, 0]}, {"1997202"}).save(vector_path)
    result = run_evaluation(
        manifest, index_path=vector_path, report_dir=tmp_path / "reports",
        catalog=catalog, encoder=lambda path: [1, 0, 0],
    )
    assert result.top1 == 1
    assert (tmp_path / "reports" / "summary.json").exists()
    assert (tmp_path / "reports" / "results.csv").exists()


def test_empty_cases_and_bad_rank_limit_raise():
    index = ClipTourIndex({"1": [1, 0]}, {"1"})
    with pytest.raises(ValueError):
        evaluate(index, (), lambda path: [1, 0])
    with pytest.raises(ValueError):
        evaluate(index, (QueryCase("1", __import__("pathlib").Path("not-reached")),),
                 lambda path: [1, 0], search_limit=1)
