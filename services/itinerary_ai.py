"""Optional OpenAI itinerary ordering, constrained to existing content IDs.

The LLM receives only verified candidate metadata; it cannot add locations or
invent opening hours, travel times, safety claims or restaurant information.
"""
import json

from services.itinerary import Itinerary, validate_itinerary


def reorder_with_ai(plan: Itinerary, approved, *, model="gpt-4o-mini") -> Itinerary:
    """Call OpenAI only on explicit user action; verify output before displaying it."""
    from openai import OpenAI

    selected = [cid for day in plan.days for cid in day]
    if len(selected) < 2:
        return plan
    allowed = set(selected)
    records = plan.candidates.loc[plan.candidates["contentid"].astype(str).isin(allowed)]
    data = [
        {"contentid": str(row["contentid"]), "name": str(row["title"]),
         "category": str(row["subcategory"]), "region": str(row["region"])}
        for _, row in records.iterrows()
    ]
    prompt = (
        f"여행 지역: {plan.region}; 테마: {plan.theme}; 여행 일수: {len(plan.days)}. "
        "아래 제공된 관광지의 contentid만 사용해 방문 순서만 조정하세요. "
        "새로운 ID나 관광지, 운영시간, 이동시간, 안전성, 가격, 숙박 정보는 만들지 마세요. "
        "모든 기존 ID를 정확히 한 번씩 포함하고, 일자별 방문지 개수는 원래와 같아야 합니다. "
        '출력은 JSON 객체 하나, 예: {"days":[["123","456"],["789"]]} 만 반환하세요. '
        f"기존 ID 순서: {json.dumps(plan.days, ensure_ascii=False)}; "
        f"후보 자료: {json.dumps(data, ensure_ascii=False)}"
    )
    response = OpenAI().chat.completions.create(
        model=model, temperature=0, response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": "검증 가능한 관광지 ID의 순서만 제안하는 여행 일정 편집기입니다."},
            {"role": "user", "content": prompt},
        ],
    )
    body = json.loads(response.choices[0].message.content or "{}")
    proposed = body.get("days")
    if not isinstance(proposed, list) or len(proposed) != len(plan.days):
        raise ValueError("AI가 반환한 일정 구조가 올바르지 않습니다.")
    if any(not isinstance(day, list) or len(day) != len(original)
           for day, original in zip(proposed, plan.days)):
        raise ValueError("AI가 일자별 방문지 수를 변경했습니다.")
    proposed_ids = [cid for day in proposed for cid in day]
    if any(not isinstance(cid, str) for cid in proposed_ids):
        raise ValueError("AI가 잘못된 관광지 ID 형식을 반환했습니다.")
    if len(proposed_ids) != len(set(proposed_ids)) or set(proposed_ids) != allowed:
        raise ValueError("AI가 없는 관광지를 추가하거나 기존 관광지를 누락했습니다.")
    result = Itinerary(plan.region, plan.theme, proposed, plan.candidates, "ai-reordered", plan.warning)
    validate_itinerary(result, approved)
    return result
