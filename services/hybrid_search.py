"""BM25 + optional FAISS retrieval with deterministic RRF fusion.

All candidates must already be approved by the data-service exclusion policy and
Pandas region/type filters. Exact name matches are promoted above fuzzy matches.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
import pandas as pd

RRF_K = 60
CANDIDATE_LIMIT = 20
_WORDS = re.compile(r"[가-힣]+|[a-z0-9]+", re.IGNORECASE)


def tour_document(tour) -> str:
    """Only use grounded source fields; do not invent a description."""
    fields = ("title", "region", "subcategory", "category", "addr1")
    return " ".join(str(tour.get(k, "")).strip() for k in fields if pd.notna(tour.get(k, "")))


def tokenize(value: str) -> list[str]:
    """Word and Hangul character bi-grams for spacing/inflection tolerance."""
    words = _WORDS.findall(str(value).lower())
    tokens = list(words)
    for word in words:
        if re.search(r"[가-힣]", word):
            tokens.extend(word[i:i + 2] for i in range(len(word) - 1))
    return tokens


def bm25_rank(df: pd.DataFrame, query: str, limit: int = CANDIDATE_LIMIT) -> list[str]:
    if df.empty or not query.strip():
        return []
    if re.fullmatch(r"[가-힣a-zA-Z]+[0-9]+", query.strip()) and not any(
        query.strip().lower() in str(value).lower() for value in df["title"]
    ):
        return []
    from rank_bm25 import BM25Okapi

    documents = [tour_document(row) for _, row in df.iterrows()]
    corpus = [tokenize(doc) for doc in documents]
    q = tokenize(query)
    if not q or not any(qterm in set(doc) for doc in corpus for qterm in q):
        return []
    # Exact-looking names with numerals must not match only generic Hangul bi-grams.
    numerical = [token for token in q if token.isdigit()]
    if numerical and not all(any(term in doc for doc in corpus) for term in numerical):
        return []
    scores = BM25Okapi(corpus).get_scores(q)
    ordered = sorted(
        ((str(row["contentid"]), float(score), i) for i, ((_, row), score) in enumerate(zip(df.iterrows(), scores)) if score > 0),
        key=lambda item: (-item[1], item[2]),
    )
    return [tour_id for tour_id, _, _ in ordered[:limit]]


def rrf_scores(rankings: list[list[str]], k: int = RRF_K) -> dict[str, float]:
    scores: dict[str, float] = {}
    for ranking in rankings:
        for rank, contentid in enumerate(dict.fromkeys(ranking), start=1):
            scores[contentid] = scores.get(contentid, 0.0) + 1.0 / (k + rank)
    return scores


@dataclass
class SearchResult:
    rows: pd.DataFrame
    mode: str
    keyword_hits: int
    semantic_hits: int


def hybrid_search(df: pd.DataFrame, query: str, semantic=None, limit: int = CANDIDATE_LIMIT) -> SearchResult:
    """Fuse BM25 and optional FAISS rankings; never add rows outside supplied df."""
    if df.empty or not query.strip():
        return SearchResult(df.copy(), "filter", 0, 0)
    if re.fullmatch(r"[가-힣a-zA-Z]+[0-9]+", query.strip()) and not any(
        query.strip().lower() in str(value).lower() for value in df["title"]
    ):
        return SearchResult(df.iloc[0:0].copy(), "no-match", 0, 0)

    from config import EXCLUDED_TOUR_IDS
    # Defense in depth: even a direct caller cannot surface reviewed excluded IDs.
    df = df.loc[~df["contentid"].astype(str).isin(EXCLUDED_TOUR_IDS)].copy()
    valid_ids = {str(cid) for cid in df["contentid"]}
    lexical = bm25_rank(df, query, limit=limit)
    semantic_ids: list[str] = []
    if semantic is not None and semantic.ready:
        semantic_ids = [
            str(cid) for cid in semantic.search(query, valid_ids, limit=limit)
            if str(cid) in valid_ids
        ][:limit]
    scores = rrf_scores([lexical, semantic_ids])
    if not scores:
        return SearchResult(df.iloc[0:0].copy(), "no-match", 0, 0)

    # Exact title matching has priority. Partial title matching breaks score ties.
    def order(row):
        name = str(row["title"]).strip().lower()
        q = query.strip().lower()
        exact = int(name == q)
        partial = int(bool(q) and q in name)
        cid = str(row["contentid"])
        return (-exact, -partial, -scores.get(cid, 0), cid)

    matched = df[df["contentid"].astype(str).isin(scores)].copy()
    matched["_hybrid_sort"] = matched.apply(order, axis=1)
    matched = matched.sort_values("_hybrid_sort", kind="stable").drop(columns="_hybrid_sort")
    mode = "hybrid" if semantic_ids else "bm25"
    return SearchResult(matched.reset_index(drop=True), mode, len(lexical), len(semantic_ids))
