from services.usage_store import record_event, usage_summary, estimate_cost_usd

def test_persist_usage(tmp_path):
    path = tmp_path / "usage.sqlite3"
    record_event("llm_call", model="gpt-4o-mini", input_tokens=100,
                 output_tokens=20, path=path)
    record_event("trip_created", path=path)
    rows = usage_summary(path=path)
    assert sum(r["calls"] for r in rows) == 2
    llm = next(r for r in rows if r["event_type"] == "llm_call")
    assert (llm["input_tokens"], llm["output_tokens"]) == (100, 20)

def test_cost_requires_explicit_rates(monkeypatch):
    monkeypatch.delenv("TOUR_INPUT_USD_PER_M_TOKENS", raising=False)
    monkeypatch.delenv("TOUR_OUTPUT_USD_PER_M_TOKENS", raising=False)
    assert estimate_cost_usd([]) is None
