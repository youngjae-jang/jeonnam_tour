from services.travel_request import parse_travel_request

REGIONS = ["여수", "순천", "담양", "광양"]

def test_extracts_natural_language_conditions():
    result = parse_travel_request("여수에서 1박 2일 가족 여행 추천해줘", REGIONS)
    assert (result.region, result.days, result.theme) == ("여수", 2, "가족·체험")
    assert result.keyword == ""

def test_ambiguous_regions_do_not_guess():
    result = parse_travel_request("여수와 순천으로 2박 3일 여행", REGIONS)
    assert result.region is None and result.days == 3
    assert result.warnings

def test_ambiguous_duration_does_not_guess():
    assert parse_travel_request("당일 또는 2박 3일", REGIONS).days is None

def test_unknown_values_not_hallucinated():
    result = parse_travel_request("추천해줘", REGIONS)
    assert result.region is None and result.days is None and result.theme is None
