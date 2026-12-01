"""Phase 2 / Step 1 contract tests. Network, OpenAI and Streamlit are not required."""
import dataclasses

import pandas as pd
import pytest

from config import DATA_FILE, EXCLUDED_TOUR_IDS
from services.tour_catalog import TourCatalog, TourRecord
from services.tour_data import load_tours


@pytest.fixture(scope="module")
def catalog():
    return TourCatalog.from_csv(DATA_FILE)


def test_catalog_reuses_existing_579_policy(catalog):
    assert len(load_tours(DATA_FILE)) == 583
    assert catalog.count == 579
    assert len(catalog.records()) == 579
    assert not (set(row.contentid for row in catalog.records()) & EXCLUDED_TOUR_IDS)


def test_record_is_immutable_and_uses_exact_source_id(catalog):
    record = catalog.get("1997202")
    assert record is not None
    assert record.contentid == "1997202"
    assert record.title == "여수 해상케이블카"
    with pytest.raises(dataclasses.FrozenInstanceError):
        record.contentid = "999"


def test_missing_and_excluded_id_fail_closed(catalog):
    assert catalog.get("999999") is None
    assert all(catalog.get(value) is None for value in EXCLUDED_TOUR_IDS)
    with pytest.raises(ValueError):
        TourRecord.from_row({"contentid": "126323", "title": "excluded"})


def test_returned_dataframe_is_defensive_copy(catalog):
    one = catalog.dataframe()
    one.loc[0, "title"] = "changed"
    assert catalog.dataframe().iloc[0]["title"] != "changed"


def test_catalog_filter_and_search_preserve_hard_constraints(catalog):
    subset = catalog.filter(regions=["여수시"], subcategories=["자연·경관"])
    assert len(subset) == 27
    result = catalog.search("바다", regions=["여수시"], subcategories=["자연·경관"])
    assert result.rows["region"].eq("여수시").all()
    assert result.rows["subcategory"].eq("자연·경관").all()
    assert not set(result.rows["contentid"]).intersection(EXCLUDED_TOUR_IDS)


def test_catalog_itinerary_validates_grounded_ids(catalog):
    plan = catalog.itinerary(region="여수시", days=2, theme="자연·힐링")
    ids = [cid for day in plan.days for cid in day]
    assert len(plan.days) == 2
    assert len(ids) == len(set(ids))
    assert set(ids).issubset(set(catalog.dataframe()["contentid"]))


def test_no_coordinates_for_invalid_or_missing_position():
    record = TourRecord.from_row({
        "contentid": "100", "latitude": 0.0, "longitude": 0.0,
        "title": "임시 테스트",
    })
    assert record.latitude is None
    assert record.longitude is None
    assert record.address == ""


def test_duplicate_or_blank_id_rejected():
    rows = pd.DataFrame([
        {"contentid": "a"}, {"contentid": "a"}
    ])
    with pytest.raises(ValueError, match="중복"):
        TourCatalog(rows)
    blank = pd.DataFrame([{"contentid": ""}])
    with pytest.raises(ValueError, match="비어"):
        TourCatalog(blank)


def test_limit_is_explicit(catalog):
    assert len(catalog.records(limit=3)) == 3
    with pytest.raises(ValueError):
        catalog.records(limit=-1)
