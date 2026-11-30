"""Hybrid retrieval regression tests. No external API access required."""
import pandas as pd
from config import DATA_FILE, EXCLUDED_TOUR_IDS
from services.tour_data import load_tours, service_tours, apply_filters
from services.hybrid_search import bm25_rank, hybrid_search, rrf_scores, tokenize


class FakeSemantic:
    ready = True
    def __init__(self, ids):
        self.ids = ids
    def search(self, query, valid_ids, limit=20):
        return self.ids[:limit]


def source():
    return service_tours(load_tours(DATA_FILE))


def test_rrf_deduplicates_per_ranker_and_prefers_both():
    result = rrf_scores([["a", "b", "a"], ["b", "a"]])
    assert set(result) == {"a", "b"}
    assert result["a"] == result["b"]
    assert abs(result["a"] - (1 / 61 + 1 / 62)) < 1e-9


def test_korean_tokenization_handles_compounds():
    assert "매화" in tokenize("광양 매화마을")
    assert "해수" in tokenize("여수 해수욕장")


def test_exact_tour_name_is_first():
    df = source()
    for query, cid in [("가거도", "127480"), ("광양 매화마을", "126669"), ("여수 해상케이블카", "1997202")]:
        ranked = hybrid_search(df, query).rows
        assert not ranked.empty
        assert str(ranked.iloc[0]["contentid"]) == cid


def test_structured_filters_are_hard_constraints():
    df = source()
    subset = apply_filters(df, regions=["여수시"], subcategories=["자연·경관"])
    assert len(subset) == 27
    ranked = hybrid_search(subset, "바다", semantic=FakeSemantic(["127480", "126323", *subset["contentid"].tolist()]))
    assert ranked.rows["region"].eq("여수시").all()
    assert ranked.rows["subcategory"].eq("자연·경관").all()
    assert not set(ranked.rows["contentid"]).intersection(EXCLUDED_TOUR_IDS)


def test_semantic_id_outside_candidate_pool_cannot_leak():
    df = source().head(5)
    fake = FakeSemantic(["126323", "999999", *df["contentid"].tolist()])
    result = hybrid_search(df, "여행", semantic=fake)
    assert set(result.rows["contentid"]).issubset(set(df["contentid"]))
    assert "126323" not in set(result.rows["contentid"])


def test_absent_query_has_no_lexical_matches():
    df = source()
    assert bm25_rank(df, "가상관광지123") == []
    assert hybrid_search(df, "가상관광지123").rows.empty


def test_no_keyword_returns_all_candidates_without_ai():
    df = source()
    output = hybrid_search(df, "")
    assert len(output.rows) == 579
    assert output.mode == "filter"


def test_semantic_ranker_receives_query_and_deduplicates():
    df = source()
    result = hybrid_search(df, "고인돌", semantic=FakeSemantic(["127190", "127190", "2614884"]))
    ids = result.rows["contentid"].tolist()
    assert len(ids) == len(set(ids))
    assert "127190" in ids
