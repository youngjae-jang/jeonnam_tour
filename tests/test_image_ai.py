"""Offline tests for image validation and approved-ID CLIP index."""
import base64
import json
import types
import pytest
from services.image_ai import ClipTourIndex, _read_image, analyze_image, build_clip_index

PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/Q/8AAAAASUVORK5CYII=")


def test_image_type_and_size_enforced(tmp_path):
    good = tmp_path / "tiny.png"
    good.write_bytes(PNG)
    data, mime = _read_image(good)
    assert data == PNG and mime == "image/png"
    bad = tmp_path / "bad.png"
    bad.write_bytes(b"not a png")
    with pytest.raises(ValueError):
        _read_image(bad)
    with pytest.raises(ValueError):
        _read_image(tmp_path / "missing.gif")


def test_vision_is_explicit_and_uses_user_provided_client(tmp_path):
    img = tmp_path / "one.png"
    img.write_bytes(PNG)
    class Completions:
        def create(self, **kwargs):
            msg = kwargs["messages"][0]["content"]
            assert msg[1]["image_url"]["url"].startswith("data:image/png;base64,")
            return types.SimpleNamespace(choices=[types.SimpleNamespace(message=types.SimpleNamespace(content="사진 특징"))])
    client = types.SimpleNamespace(chat=types.SimpleNamespace(completions=Completions()))
    assert analyze_image(img, client=client) == "사진 특징"


def test_clip_index_cosine_and_excluded_ids(tmp_path):
    index = ClipTourIndex({"approved": [1, 0], "excluded": [0, 1], "second": [0.8, 0.6]},
                          {"approved", "second"})
    matches = index.search_vector([1, 0])
    assert [m.contentid for m in matches] == ["approved", "second"]
    saved = tmp_path / "vectors.json"
    index.save(saved)
    assert list(ClipTourIndex.load(saved, {"approved"}).vectors) == ["approved"]


def test_clip_index_build_injection_and_validation():
    idx = build_clip_index({"a": "img-a.png", "x": "img-x.png"},
                           {"a"}, encoder=lambda p: [1.0, 0.0])
    assert list(idx.vectors) == ["a"]
    with pytest.raises(ValueError):
        ClipTourIndex({"a": [0, 0]}, {"a"})
    with pytest.raises(ValueError):
        ClipTourIndex({"a": [1, 0], "b": [1, 2, 3]}, {"a", "b"})
