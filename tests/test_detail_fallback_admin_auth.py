"""AI detail web-search fallback and admin auth regression tests (no network)."""
from types import SimpleNamespace as Obj

import pytest

from services.detail_web_search import (
    missing_description, search_missing_description, _safe_source
)
from services.admin_auth import (
    admin_password, attempt_login, is_authenticated, logout,
    remaining_lock_seconds,
)


class FakeResponses:
    def __init__(self, output, summary):
        self.output = output
        self.summary = summary
        self.calls = 0

    def create(self, **kwargs):
        self.calls += 1
        assert kwargs["tools"][0]["type"] == "web_search"
        assert "여수" in str(kwargs["input"])
        return Obj(output=self.output, output_text=self.summary)


def fake_client(output, summary):
    return Obj(responses=FakeResponses(output, summary))


def test_missing_description_placeholders():
    for value in (None, "", " ", "nan", "<NA>", "정보 없음", "미등록"):
        assert missing_description(value)
    assert not missing_description("섬과 해안 경관을 볼 수 있습니다.")


def test_web_detail_requires_cited_search():
    citation = Obj(type="url_citation", url="https://example.org/tour", title="공식 관광 정보")
    output = [
        Obj(type="web_search_call"),
        Obj(type="message", content=[Obj(annotations=[citation])]),
    ]
    client = fake_client(output, "여수에 있는 관광지입니다.")
    result = search_missing_description("해변", "여수", "전남 여수시", client=client)
    assert result.summary == "여수에 있는 관광지입니다."
    assert result.sources == (("공식 관광 정보", "https://example.org/tour"),)
    assert client.responses.calls == 1


def test_web_detail_rejects_uncited_or_no_search():
    answer = Obj(type="message", content=[Obj(annotations=[
        Obj(type="url_citation", url="https://example.org", title="출처")
    ])])
    result = search_missing_description("해변", "여수", client=fake_client([answer], "환각 정보"))
    assert not result.sources
    result2 = search_missing_description("해변", "여수", client=fake_client([
        Obj(type="web_search_call"), Obj(type="message", content=[Obj(annotations=[])])
    ], "환각 정보"))
    assert not result2.sources
    assert _safe_source("javascript:alert(1)", "") is None
    assert _safe_source("http://example.org", "") is None


def test_admin_env_precedence_and_unicode(monkeypatch):
    monkeypatch.delenv("TOUR_ADMIN_PASSWORD", raising=False)
    assert admin_password({"TOUR_ADMIN_PASSWORD": "비밀암호"}) == "비밀암호"
    monkeypatch.setenv("TOUR_ADMIN_PASSWORD", "환경암호")
    assert admin_password({"TOUR_ADMIN_PASSWORD": "다른암호"}) == "환경암호"


def test_admin_login_logout_and_rotation():
    state = {}
    ok, reason = attempt_login(state, "한글비밀번호", "한글비밀번호", now=10)
    assert ok and reason == "ok"
    assert is_authenticated(state, "한글비밀번호")
    assert not is_authenticated(state, "바뀐비밀번호")
    logout(state)
    assert not is_authenticated(state, "한글비밀번호")


def test_admin_failed_attempts_expire():
    state = {}
    for i in range(4):
        assert attempt_login(state, "잘못된암호", "정답", now=100)[1] == "invalid"
    assert attempt_login(state, "잘못된암호", "정답", now=100)[1] == "locked"
    assert not attempt_login(state, "정답", "정답", now=101)[0]
    assert remaining_lock_seconds(state, now=160) == 0
    assert attempt_login(state, "정답", "정답", now=160)[0]
