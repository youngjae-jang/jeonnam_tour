"""Tour-facing data policy: preserve raw data, show approved rows only."""
from config import DATA_FILE, EXCLUDED_TOUR_IDS, subcategory_label
from services.tour_data import load_tours, service_tours, apply_filters


def test_raw_dataset_preserved_and_four_excluded():
    raw = load_tours(DATA_FILE)
    approved = service_tours(raw)
    assert len(raw) == 583
    assert len(approved) == 579
    assert len(EXCLUDED_TOUR_IDS) == 4
    assert not set(approved["contentid"]).intersection(EXCLUDED_TOUR_IDS)
    # The filter must not modify the original frame.
    assert len(raw) == 583
    assert set(raw["contentid"]).intersection(EXCLUDED_TOUR_IDS) == EXCLUDED_TOUR_IDS


def test_category_labels_and_counts_on_approved_data():
    expected = {
        "A0101": ("자연·경관", 203),
        "A0102": ("자연유산·지질", 12),
        "A0201": ("역사·문화", 202),
        "A0202": ("관광시설·휴양", 44),
        "A0203": ("체험·마을", 82),
        "A0204": ("농장·교육체험", 6),
        "A0205": ("전망·랜드마크", 30),
    }
    df = service_tours(load_tours(DATA_FILE))
    for code, (label, count) in expected.items():
        assert subcategory_label(code) == label
        subset = df[df["cat2"] == code]
        assert len(subset) == count
        assert set(subset["subcategory"]) == {label}
    assert df["cat2"].nunique() == 7


def test_existing_filters_only_see_approved_records():
    df = service_tours(load_tours(DATA_FILE))
    result = apply_filters(df, regions=["여수시"], subcategories=["자연·경관"])
    assert len(result) == 27
    assert result["region"].eq("여수시").all()
    assert result["subcategory"].eq("자연·경관").all()
    assert result["contentid"].isin(EXCLUDED_TOUR_IDS).sum() == 0
