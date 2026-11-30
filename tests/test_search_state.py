"""Regression checks for pagination and search/detail navigation."""
import pandas as pd

from components.tour_card import PAGE_SIZE, page_slice
from state import init_filter_state, submit_filters, select_tour, back_to_results, reset_filters


def test_pagination_retains_ten_items_and_clamps_out_of_range():
    df = pd.DataFrame({"record_id": [str(i) for i in range(23)]})
    page, total, items = page_slice(df, 2)
    assert PAGE_SIZE == 10
    assert (page, total) == (2, 3)
    assert items["record_id"].tolist() == [str(i) for i in range(10, 20)]
    page, total, items = page_slice(df, 999)
    assert (page, total, len(items)) == (3, 3, 3)


def test_navigation_preserves_applied_filters_and_result_page(fresh_session):
    init_filter_state(["여수시", "순천시"], ["자연 관광"], ["자연·경관"])
    fresh_session["regions"] = ["여수시"]
    fresh_session["subcategories"] = ["자연·경관"]
    fresh_session["keyword"] = "바다"
    submit_filters()
    assert fresh_session["applied_filters"]["regions"] == ["여수시"]
    assert fresh_session["applied_filters"]["keyword"] == "바다"
    fresh_session["result_page"] = 3
    select_tour("127480")
    assert fresh_session["current_page"] == "detail"
    back_to_results()
    assert fresh_session["current_page"] == "search"
    assert fresh_session["selected_tour"] == ""
    assert fresh_session["result_page"] == 3
    assert fresh_session["applied_filters"]["keyword"] == "바다"


def test_staged_filters_do_not_change_results_until_submit(fresh_session):
    init_filter_state(["여수시", "순천시"], ["자연 관광"], ["자연·경관"])
    fresh_session["regions"] = ["여수시"]
    assert fresh_session["applied_filters"]["regions"] == []
    submit_filters()
    assert fresh_session["applied_filters"]["regions"] == ["여수시"]
    fresh_session["regions"] = ["순천시"]
    assert fresh_session["applied_filters"]["regions"] == ["여수시"]
    fresh_session["result_page"] = 4
    reset_filters()
    assert fresh_session["result_page"] == 1
    assert fresh_session["applied_filters"]["regions"] == []
