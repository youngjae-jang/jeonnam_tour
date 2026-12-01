"""Tourism grounding and optional LangChain behavior without network calls."""
import sys
import types
import pytest
from config import DATA_FILE, EXCLUDED_TOUR_IDS
from services.tour_catalog import TourCatalog
from services.tourism_rag import answer_tourism_question

@pytest.fixture(scope="module")
def catalog():
    return TourCatalog.from_csv(DATA_FILE)


def test_rag_returns_verified_records_without_api(catalog):
    result = answer_tourism_question(catalog, "여수 해상케이블카")
    assert result.sources
    assert result.sources[0].contentid == "1997202"
    assert not result.used_llm
    assert not ({r.contentid for r in result.sources} & EXCLUDED_TOUR_IDS)


def test_rag_filters_by_region(catalog):
    result = answer_tourism_question(catalog, "바다", region="여수시")
    assert all(r.region == "여수시" for r in result.sources)


def test_rag_handles_no_results_and_invalid_input(catalog):
    result = answer_tourism_question(catalog, "가상관광지123")
    assert not result.sources
    assert "없습니다" in result.answer
    with pytest.raises(ValueError):
        answer_tourism_question(catalog, "")
    with pytest.raises(ValueError):
        answer_tourism_question(catalog, "여수", limit=0)


def test_optional_langchain_uses_only_verified_context(catalog, monkeypatch):
    class Prompt:
        @classmethod
        def from_messages(cls, messages):
            return cls()
        def invoke(self, variables):
            return variables
    core = types.ModuleType("langchain_core")
    prompts = types.ModuleType("langchain_core.prompts")
    prompts.ChatPromptTemplate = Prompt
    monkeypatch.setitem(sys.modules, "langchain_core", core)
    monkeypatch.setitem(sys.modules, "langchain_core.prompts", prompts)
    class FakeLLM:
        def invoke(self, prompt):
            assert "1997202" in prompt["context"]
            assert "126323" not in prompt["context"]
            return types.SimpleNamespace(content="여수 해상케이블카 (ID 1997202)")
    result = answer_tourism_question(catalog, "여수 해상케이블카", use_llm=True, llm=FakeLLM())
    assert result.used_llm
    assert result.sources[0].contentid == "1997202"
