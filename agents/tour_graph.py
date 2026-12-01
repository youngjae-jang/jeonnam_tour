"""Bounded, source-verified LangGraph workflow for Jeonnam travel planning.

No implicit network calls. LangGraph is imported only when the graph is built.
"""
from __future__ import annotations

from typing import Any, TypedDict

from services.tour_catalog import TourCatalog
from services.tourism_rag import answer_tourism_question
from services.itinerary import THEMES, STOPS_PER_DAY


class TourAgentState(TypedDict, total=False):
    catalog: TourCatalog
    question: str
    region: str
    days: int
    theme: str
    interest_keyword: str
    candidate_ids: list[str]
    use_llm: bool
    answer: str
    sources: list[dict[str, str]]
    itinerary: list[list[str]]
    warning: str
    valid: bool
    error: str


def normalize_request(state: TourAgentState) -> dict[str, Any]:
    region = str(state.get("region", "")).strip()
    question = str(state.get("question", "")).strip()
    days = state.get("days", 1)
    theme = state.get("theme", "전체")
    interest_keyword = str(state.get("interest_keyword", "")).strip()
    if not region or not question:
        return {"error": "지역과 질문을 입력하세요.", "valid": False}
    if isinstance(days, bool) or not isinstance(days, int) or not 1 <= days <= 3:
        return {"error": "여행 기간은 1~3일이어야 합니다.", "valid": False}
    if theme not in THEMES:
        return {"error": "지원하지 않는 여행 테마입니다.", "valid": False}
    if len(interest_keyword) > 100:
        return {"error": "관심 키워드는 100자 이하로 입력하세요.", "valid": False}
    if region not in set(state["catalog"].dataframe()["region"]):
        return {"error": "등록되지 않은 여행 지역입니다.", "valid": False}
    return {"region": region, "question": question, "days": days, "theme": theme,
            "interest_keyword": interest_keyword, "error": ""}


def retrieve_node(state: TourAgentState) -> dict[str, Any]:
    result = answer_tourism_question(
        state["catalog"], state["question"], region=state["region"],
        use_llm=bool(state.get("use_llm", False)),
    )
    return {
        "answer": result.answer,
        "sources": [{"contentid": r.contentid, "title": r.title, "region": r.region}
                    for r in result.sources],
    }


def plan_node(state: TourAgentState) -> dict[str, Any]:
    # Optional interest keyword is explicit. Never silently interpret arbitrary
    # natural-language requests as strict BM25 queries.
    plan = state["catalog"].itinerary(
        region=state["region"], days=state["days"], theme=state["theme"],
        query=state.get("interest_keyword", ""),
    )
    return {"itinerary": [list(day) for day in plan.days], "warning": plan.warning,
            "candidate_ids": plan.candidates["contentid"].astype(str).tolist()}


def validate_node(state: TourAgentState) -> dict[str, Any]:
    """Reject non-source, duplicated, wrong-region/theme and wrong-candidate IDs."""
    catalog = state["catalog"]
    allowed = catalog.dataframe().set_index("contentid", drop=False)
    candidates = set(state.get("candidate_ids", []))
    seen: set[str] = set()
    days = state.get("itinerary", [])
    if len(days) != state["days"]:
        return {"valid": False, "error": "여행 일수 검증에 실패했습니다."}
    for day in days:
        if not isinstance(day, list) or len(day) > STOPS_PER_DAY:
            return {"valid": False, "error": "하루 방문지 개수 검증에 실패했습니다."}
        for cid in day:
            if not isinstance(cid, str) or cid in seen or cid not in allowed.index or cid not in candidates:
                return {"valid": False, "error": "승인되지 않았거나 중복된 관광지입니다."}
            row = allowed.loc[cid]
            if str(row["region"]) != state["region"]:
                return {"valid": False, "error": "지역 조건과 다른 관광지입니다."}
            if THEMES[state["theme"]] and str(row["cat2"]) not in THEMES[state["theme"]]:
                return {"valid": False, "error": "여행 테마와 다른 관광지입니다."}
            seen.add(cid)
    return {"valid": True, "error": ""}


def finalize_node(state: TourAgentState) -> dict[str, Any]:
    if state.get("error"):
        return {"valid": False, "answer": state["error"], "itinerary": []}
    if not state.get("valid"):
        return {"answer": "관광지 검증을 통과하지 못했습니다.", "itinerary": []}
    return {}


def _after_normalize(state: TourAgentState) -> str:
    return "invalid" if state.get("error") else "ok"


def build_graph():
    """Build LangGraph at runtime; requirements-v2.txt installs it."""
    try:
        from langgraph.graph import StateGraph, START, END
    except ImportError as exc:
        raise ImportError("LangGraph가 필요합니다: pip install -r requirements-v2.txt") from exc
    graph = StateGraph(TourAgentState)
    graph.add_node("normalize", normalize_request)
    graph.add_node("retrieve", retrieve_node)
    graph.add_node("plan", plan_node)
    graph.add_node("validate", validate_node)
    graph.add_node("finalize", finalize_node)
    graph.add_edge(START, "normalize")
    graph.add_conditional_edges(
        "normalize", _after_normalize,
        {"invalid": "finalize", "ok": "retrieve"},
    )
    graph.add_edge("retrieve", "plan")
    graph.add_edge("plan", "validate")
    graph.add_edge("validate", "finalize")
    graph.add_edge("finalize", END)
    return graph.compile()


def run_agent(catalog: TourCatalog, *, region: str, question: str,
              days: int = 1, theme: str = "전체", use_llm: bool = False,
              interest_keyword: str = ""):
    """Run in-memory graph once; bounded execution protects public traffic."""
    graph = build_graph()
    return graph.invoke(
        {"catalog": catalog, "region": region, "question": question, "days": days,
         "theme": theme, "interest_keyword": interest_keyword,
         "use_llm": use_llm},
        config={"recursion_limit": 12},
    )
