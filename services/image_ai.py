"""Optional image AI: explicit Vision analysis and local CLIP similarity search.

Image uploads are untrusted. CLIP models are lazy-loaded for local/worker use,
never imported at Streamlit startup. Stored JSON contains only vectors and IDs.
"""
from __future__ import annotations

import base64
from dataclasses import dataclass
import json
from math import isfinite, sqrt
import mimetypes
from pathlib import Path

MAX_IMAGE_BYTES = 10 * 1024 * 1024
ALLOWED_TYPES = {"image/jpeg", "image/png", "image/webp"}


def _read_image(path: str | Path) -> tuple[bytes, str]:
    path = Path(path)
    mime = mimetypes.guess_type(path.name)[0]
    if mime not in ALLOWED_TYPES:
        raise ValueError("JPEG, PNG, WebP 이미지만 지원합니다.")
    if path.stat().st_size > MAX_IMAGE_BYTES:
        raise ValueError("이미지 크기는 10MB 이하여야 합니다.")
    data = path.read_bytes()
    if not data:
        raise ValueError("빈 이미지 파일입니다.")
    signatures = {
        "image/jpeg": data.startswith(b"\xff\xd8\xff"),
        "image/png": data.startswith(b"\x89PNG\r\n\x1a\n"),
        "image/webp": data.startswith(b"RIFF") and data[8:12] == b"WEBP",
    }
    if not signatures[mime]:
        raise ValueError("이미지 확장자와 실제 파일 형식이 일치하지 않습니다.")
    return data, mime


def analyze_image(path: str | Path, *, client=None, model: str = "gpt-4o-mini") -> str:
    """User-triggered OpenAI Vision analysis; no automatic upload on page load."""
    data, mime = _read_image(path)
    if client is None:
        from openai import OpenAI
        client = OpenAI()
    image_url = f"data:{mime};base64,{base64.b64encode(data).decode('ascii')}"
    response = client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": [
            {"type": "text", "text": (
                "이 사진을 보고 보이는 관광 풍경 또는 음식의 특징을 한국어로 간결하게 설명하세요. "
                "실제 장소명, 지역, 음식명은 사진만으로 확인할 수 없으면 추정임을 밝히고 "
                "주소·영업시간·가격·안전 정보를 지어내지 마세요."
            )},
            {"type": "image_url", "image_url": {"url": image_url}},
        ]}],
        max_tokens=350,
    )
    try:
        from services.usage_store import record_event
        usage = getattr(response, "usage", None)
        record_event("llm_call", model=model,
                     input_tokens=int(getattr(usage, "prompt_tokens", 0) or 0),
                     output_tokens=int(getattr(usage, "completion_tokens", 0) or 0))
    except (OSError, ValueError, TypeError):
        pass
    return str(response.choices[0].message.content or "").strip()


def _unit(vec) -> tuple[float, ...]:
    result = tuple(float(v) for v in vec)
    norm = sqrt(sum(x * x for x in result))
    if not result or not all(isfinite(x) for x in result) or norm <= 0:
        raise ValueError("유효한 CLIP 임베딩이 아닙니다.")
    return tuple(x / norm for x in result)


@dataclass(frozen=True)
class ImageMatch:
    contentid: str
    score: float


class ClipTourIndex:
    """Small reusable cosine index, constrained to approved source IDs."""

    def __init__(self, vectors: dict[str, list[float] | tuple[float, ...]], valid_ids):
        valid_ids = {str(x) for x in valid_ids}
        self.vectors = {
            str(cid): _unit(vector) for cid, vector in vectors.items()
            if str(cid) in valid_ids
        }
        dims = {len(v) for v in self.vectors.values()}
        if len(dims) > 1:
            raise ValueError("CLIP 임베딩 차원이 일치하지 않습니다.")

    def search_vector(self, vector, limit: int = 5) -> list[ImageMatch]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 20:
            raise ValueError("검색 한도는 1~20건이어야 합니다.")
        query = _unit(vector)
        matches = [ImageMatch(cid, sum(a*b for a, b in zip(query, v)))
                   for cid, v in self.vectors.items() if len(v) == len(query)]
        return sorted(matches, key=lambda m: (-m.score, m.contentid))[:limit]

    def save(self, path: str | Path):
        Path(path).write_text(json.dumps({"schema": 1, "vectors": self.vectors}), encoding="utf-8")

    @classmethod
    def load(cls, path: str | Path, valid_ids) -> "ClipTourIndex":
        obj = json.loads(Path(path).read_text(encoding="utf-8"))
        if obj.get("schema") != 1 or not isinstance(obj.get("vectors"), dict):
            raise ValueError("지원하지 않는 이미지 인덱스입니다.")
        return cls(obj["vectors"], valid_ids)


def make_clip_encoder(model_name: str = "clip-ViT-B-32"):
    """Local opt-in: return image encoder; requires sentence-transformers and PIL."""
    from sentence_transformers import SentenceTransformer
    from PIL import Image
    model = SentenceTransformer(model_name)
    def encode(path: str | Path):
        _read_image(path)
        with Image.open(path) as picture:
            vector = model.encode(picture.convert("RGB"))
        return list(map(float, vector))
    return encode


def build_clip_index(image_paths_by_id: dict[str, str | Path], valid_ids, encoder=None):
    """Explicit indexing only; never downloads models without caller approval."""
    valid_ids = {str(i) for i in valid_ids}
    if encoder is None:
        encoder = make_clip_encoder()
    vectors = {str(cid): encoder(path)
               for cid, path in image_paths_by_id.items() if str(cid) in valid_ids}
    return ClipTourIndex(vectors, valid_ids)
