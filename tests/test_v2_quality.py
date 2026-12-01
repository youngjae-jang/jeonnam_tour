"""Regression tests for stricter itinerary checks and local real-image indexing."""
import base64
import csv

from agents.tour_graph import normalize_request, plan_node, validate_node, run_agent
from config import DATA_FILE
from services.tour_catalog import TourCatalog
from scripts.build_tour_image_index import create_index, read_manifest
from services.image_ai import ClipTourIndex

PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/Q/8AAAAASUVORK5CYII=")


def catalog():
    return TourCatalog.from_csv(DATA_FILE)


def test_agent_uses_explicit_interest_as_real_retrieval_constraint():
    c = catalog()
    state = {"catalog": c, "region": "여수시", "days": 1, "theme": "전체",
             "question": "여행 계획을 추천해 줘", "interest_keyword": "해상케이블카"}
    state.update(normalize_request(state))
    state.update(plan_node(state))
    assert "1997202" in state["candidate_ids"]
    ids = [cid for day in state["itinerary"] for cid in day]
    assert "1997202" in ids
    state.update(validate_node(state))
    assert state["valid"]


def test_agent_rejects_forged_candidates_wrong_theme_and_day_limit():
    c = catalog()
    good = c.itinerary(region="여수시", days=1, theme="자연·힐링")
    state = {"catalog": c, "region": "여수시", "days": 1,
             "theme": "자연·힐링", "candidate_ids": good.candidates["contentid"].tolist(),
             "itinerary": [list(good.days[0])]}
    assert validate_node(state)["valid"]
    wrong_id = c.filter(regions=["여수시"]).loc[
        lambda d: ~d["contentid"].isin(state["candidate_ids"])
    ].iloc[0]["contentid"]
    state["itinerary"] = [[wrong_id]]
    assert not validate_node(state)["valid"]
    state["candidate_ids"] = [wrong_id]
    assert not validate_node(state)["valid"] or str(
        c.get(wrong_id).cat2
    ) in ("A0101", "A0102")
    state["itinerary"] = [[good.days[0][0]] * 4]
    assert not validate_node(state)["valid"]


def test_agent_rejects_unapproved_region_and_oversized_keyword():
    c = catalog()
    invalid = normalize_request({
        "catalog": c, "region": "제주시", "question": "여행", "days": 1, "theme": "전체"
    })
    assert invalid["error"]
    invalid = normalize_request({
        "catalog": c, "region": "여수시", "question": "여행", "days": 1,
        "theme": "전체", "interest_keyword": "가" * 101,
    })
    assert invalid["error"]


def test_langgraph_end_to_end_keyword_selects_real_tour():
    result = run_agent(catalog(), region="여수시", question="관광 추천",
                       days=1, theme="전체", interest_keyword="해상케이블카")
    assert result["valid"]
    assert "1997202" in [cid for day in result["itinerary"] for cid in day]


def test_real_png_manifest_builds_and_reuses_index(tmp_path):
    c = catalog()
    image = tmp_path / "photo.png"
    image.write_bytes(PNG)
    manifest = tmp_path / "photos.csv"
    with manifest.open("w", encoding="utf-8", newline="") as out:
        writer = csv.writer(out)
        writer.writerow(["contentid", "image_path"])
        writer.writerow(["1997202", "photo.png"])
    output = tmp_path / "index.json"
    assert create_index(manifest, output, catalog=c, encoder=lambda p: [1, 0, 0]) == 1
    index = ClipTourIndex.load(output, set(c.dataframe()["contentid"]))
    assert index.search_vector([1, 0, 0])[0].contentid == "1997202"


def test_manifest_rejects_unapproved_id_and_invalid_photo(tmp_path):
    c = catalog()
    image = tmp_path / "photo.png"
    image.write_bytes(PNG)
    manifest = tmp_path / "photos.csv"
    manifest.write_text("contentid,image_path\n126323,photo.png\n", encoding="utf-8")
    try:
        read_manifest(manifest, set(c.dataframe()["contentid"]))
    except ValueError as exc:
        assert "승인되지 않은" in str(exc)
    else:
        assert False, "excluded image ID was accepted"
    manifest.write_text("contentid,image_path\n1997202,missing.png\n", encoding="utf-8")
    import pytest
    with pytest.raises((OSError, ValueError)):
        read_manifest(manifest, set(c.dataframe()["contentid"]))
