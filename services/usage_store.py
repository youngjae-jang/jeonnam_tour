"""Privacy-minimizing local SQLite event and model-token ledger."""
from __future__ import annotations

import os
from pathlib import Path
import sqlite3
from datetime import datetime, timezone

DEFAULT_DB = Path(__file__).resolve().parents[1] / ".local_runtime" / "usage.sqlite3"
EVENTS = {"trip_created", "rag_answer", "image_analysis", "llm_call"}
def db_path() -> Path:
    return Path(os.getenv("TOUR_USAGE_DB", str(DEFAULT_DB))).expanduser()

def _connect(path=None):
    target = Path(path) if path is not None else db_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(str(target), timeout=5)
    db.execute("PRAGMA busy_timeout=5000")
    db.execute("""CREATE TABLE IF NOT EXISTS usage_events (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      created_at TEXT NOT NULL,
      event_type TEXT NOT NULL,
      model TEXT NOT NULL DEFAULT '',
      input_tokens INTEGER NOT NULL DEFAULT 0,
      output_tokens INTEGER NOT NULL DEFAULT 0
    )""")
    return db

def record_event(event_type, *, model="", input_tokens=0, output_tokens=0, path=None):
    """No prompts, images, IPs, usernames, or session IDs are stored."""
    if event_type not in EVENTS:
        raise ValueError("알 수 없는 사용 이벤트입니다.")
    if any(isinstance(v, bool) or not isinstance(v, int) or v < 0
           for v in (input_tokens, output_tokens)):
        raise ValueError("토큰 수는 음수가 아닌 정수여야 합니다.")
    with _connect(path) as db:
        db.execute(
            "INSERT INTO usage_events(created_at,event_type,model,input_tokens,output_tokens) VALUES(?,?,?,?,?)",
            (datetime.now(timezone.utc).isoformat(), event_type, str(model)[:100],
             input_tokens, output_tokens))

def usage_summary(*, path=None):
    with _connect(path) as db:
        rows = db.execute("""SELECT event_type, model, count(*), sum(input_tokens),
                             sum(output_tokens) FROM usage_events
                             GROUP BY event_type, model ORDER BY event_type, model""").fetchall()
    return [{"event_type": r[0], "model": r[1], "calls": r[2],
             "input_tokens": r[3], "output_tokens": r[4]} for r in rows]

def estimate_cost_usd(rows):
    """Cost only when explicit USD / million-token rates are configured."""
    try:
        input_rate = float(os.environ["TOUR_INPUT_USD_PER_M_TOKENS"])
        output_rate = float(os.environ["TOUR_OUTPUT_USD_PER_M_TOKENS"])
    except (KeyError, ValueError):
        return None
    if not (0 <= input_rate < 10000 and 0 <= output_rate < 10000):
        return None
    return sum((r["input_tokens"] * input_rate + r["output_tokens"] * output_rate)
               / 1_000_000 for r in rows)

def usage_daily(*, path=None):
    """UTC dates; daily event counts and token totals without personal identifiers."""
    with _connect(path) as db:
        rows = db.execute(
            """SELECT substr(created_at,1,10), event_type, COUNT(*),
                      SUM(input_tokens), SUM(output_tokens)
               FROM usage_events
               GROUP BY substr(created_at,1,10), event_type
               ORDER BY substr(created_at,1,10), event_type"""
        ).fetchall()
    return [{"date_utc": r[0], "event_type": r[1], "calls": r[2],
             "input_tokens": r[3], "output_tokens": r[4]} for r in rows]


def model_cost_breakdown(rows, rates):
    """Rates: {model: (input USD / million, output USD / million)}.
    Returns None for unpriced models, rather than claiming complete billing.
    """
    result = []
    for r in rows:
        if r["event_type"] != "llm_call":
            continue
        model = r["model"]
        pair = rates.get(model)
        if pair is None:
            usd = None
        else:
            a, b = pair
            if not (0 <= a < 10000 and 0 <= b < 10000):
                raise ValueError("토큰 단가가 범위를 벗어났습니다.")
            usd = (r["input_tokens"] * a + r["output_tokens"] * b) / 1_000_000
        result.append({**r, "estimated_usd": usd})
    return result
