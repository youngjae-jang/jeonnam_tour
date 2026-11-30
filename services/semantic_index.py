"""Optional FAISS semantic search. No embedding/network work at import or page load.

Build is explicit and writes a versioned local index using faiss + JSON metadata;
there is no pickle deserialization. Query requires a local trusted index.
"""
from __future__ import annotations
import hashlib
from functools import lru_cache
import json
import os
from pathlib import Path

MODEL = "text-embedding-3-small"
SCHEMA_VERSION = "jeonnam-579-cat2-v1"
DEFAULT_INDEX_DIR = Path(os.getenv("TOUR_FAISS_INDEX_DIR", ".local_search_index")).resolve()


def build_text(row):
    from services.hybrid_search import tour_document
    return tour_document(row)


def signature(df):
    payload = "\n".join(
        f"{row['contentid']}|{build_text(row)}"
        for _, row in df.iterrows()
    )
    return hashlib.sha256((SCHEMA_VERSION + "|" + MODEL + "|" + payload).encode("utf-8")).hexdigest()


def _embedding_client():
    from openai import OpenAI
    return OpenAI()


def _embed(texts, *, batch_size=100):
    client = _embedding_client()
    vectors = []
    for start in range(0, len(texts), batch_size):
        response = client.embeddings.create(model=MODEL, input=texts[start:start + batch_size])
        vectors.extend(item.embedding for item in sorted(response.data, key=lambda item: item.index))
    return vectors


def build_index(df, index_dir=DEFAULT_INDEX_DIR):
    """Explicit action only: user must approve embedding API costs."""
    import faiss
    import numpy as np

    if df.empty:
        raise ValueError("인덱싱할 관광지가 없습니다.")
    ids = df["contentid"].astype(str).tolist()
    if not all(ids) or len(ids) != len(set(ids)):
        raise ValueError("유효하고 고유한 contentid가 필요합니다.")
    texts = [build_text(row) for _, row in df.iterrows()]
    matrix = np.asarray(_embed(texts), dtype="float32")
    faiss.normalize_L2(matrix)
    index = faiss.IndexFlatIP(matrix.shape[1])
    index.add(matrix)
    folder = Path(index_dir).resolve()
    folder.mkdir(parents=True, exist_ok=True)
    faiss.write_index(index, str(folder / "tours.faiss"))
    manifest = {"model": MODEL, "schema": SCHEMA_VERSION, "signature": signature(df), "ids": ids}
    (folder / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
    return len(ids)


@lru_cache(maxsize=128)
def _cached_query_embedding(query):
    """Avoid repeat OpenAI API calls for unchanged searches and page navigation."""
    return tuple(_embed([query])[0])


class FaissTourSearch:
    def __init__(self, index, ids):
        self.index = index
        self.ids = ids
        self.ready = True

    def search(self, query, valid_ids, limit=20):
        import faiss
        import numpy as np

        valid_ids = {str(cid) for cid in valid_ids}
        if not valid_ids:
            return []
        q = np.asarray([_cached_query_embedding(query)], dtype="float32")
        faiss.normalize_L2(q)
        # Filter after search, retrieving the whole small corpus when constrained.
        distances, indexes = self.index.search(q, len(self.ids))
        return [
            self.ids[idx] for idx in indexes[0]
            if idx >= 0 and self.ids[idx] in valid_ids
        ][:limit]


def load_index(df, index_dir=DEFAULT_INDEX_DIR):
    """Return None for missing or stale index without calling OpenAI."""
    import faiss

    folder = Path(index_dir).resolve()
    file = folder / "tours.faiss"
    manifest_file = folder / "manifest.json"
    if not file.is_file() or not manifest_file.is_file():
        return None
    try:
        manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
        if (manifest.get("model") != MODEL or manifest.get("schema") != SCHEMA_VERSION
                or manifest.get("signature") != signature(df)):
            return None
        ids = manifest["ids"]
        index = faiss.read_index(str(file))
        if len(ids) != index.ntotal or len(ids) != len(set(ids)):
            return None
        return FaissTourSearch(index, ids)
    except (ValueError, KeyError, TypeError, OSError, RuntimeError, json.JSONDecodeError):
        return None
