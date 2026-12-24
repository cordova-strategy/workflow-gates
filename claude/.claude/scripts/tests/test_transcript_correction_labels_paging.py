"""How the correction-labels actions cut their output to the byte budget: `_count_fitting` and `_lead_pages` over
in-memory lines, and the budget's effect on a `report` run's lead pages."""
import pytest
from transcript_analysis import correction_labels

from . import _correction_candidates_helpers as candidates_helpers
from . import _correction_labels_helpers as labels_helpers
from ._correction_labels_helpers import (
    BASH_TRUNCATION_THRESHOLD_BYTES,
    MOST_LEADS_PER_PAGE,
    lead_lines,
    output_bytes,
    page_header,
    run_action,
)

# The fixtures live once in the helper modules. An import would trip F811 on every test parameter that names one.
stubbed_git_check = candidates_helpers.stubbed_git_check
out_dir = candidates_helpers.out_dir
isolated_home = labels_helpers.isolated_home
make_candidate_file = labels_helpers.make_candidate_file
make_leads_file = labels_helpers.make_leads_file

_BUDGET_BYTES = 100
# Nine ASCII characters and the newline the harness counts.
_TEN_BYTE_LINE = "a" * 9


@pytest.fixture()
def small_budget(monkeypatch) -> int:
    monkeypatch.setattr(correction_labels, "_OUTPUT_BUDGET_BYTES", _BUDGET_BYTES)
    return _BUDGET_BYTES


def test_the_default_budget_is_below_the_bash_tools_truncation_threshold():
    assert correction_labels._OUTPUT_BUDGET_BYTES < BASH_TRUNCATION_THRESHOLD_BYTES


class TestCountFitting:
    @pytest.mark.parametrize(
        ("used_bytes", "expected_count"),
        [(50, 5), (51, 4), (0, 10)],
        ids=["lines-end-exactly-at-the-budget", "one-byte-over-drops-the-last-line", "every-line-fits"],
    )
    def test_lines_fit_up_to_the_budget_and_not_one_byte_past_it(self, small_budget, used_bytes, expected_count):
        lines = [_TEN_BYTE_LINE] * 10

        assert correction_labels._count_fitting(lines, used_bytes) == expected_count

    def test_the_first_line_is_kept_even_when_it_alone_passes_the_budget(self, small_budget):
        assert correction_labels._count_fitting([_TEN_BYTE_LINE] * 3, small_budget + 500) == 1

    def test_no_lines_fit_none(self, small_budget):
        assert correction_labels._count_fitting([], 0) == 0

    def test_a_line_costs_its_utf8_bytes_and_a_newline_not_its_characters(self, small_budget):
        three_byte_characters = "\u4e2d" * 5
        assert len(three_byte_characters.encode()) + 1 == 16

        assert correction_labels._count_fitting([three_byte_characters] * 10, 0) == 6
        assert correction_labels._count_fitting([three_byte_characters] * 10, 5) == 5


class TestLeadPages:
    def test_pages_hold_at_most_ten_leads_each_and_the_last_page_the_rest(self, monkeypatch):
        monkeypatch.setattr(correction_labels, "_OUTPUT_BUDGET_BYTES", 10_000)

        pages = correction_labels._lead_pages([_TEN_BYTE_LINE] * 12, 0)

        assert pages == [range(0, MOST_LEADS_PER_PAGE), range(MOST_LEADS_PER_PAGE, 12)]

    def test_pages_are_cut_where_the_budget_runs_out_and_the_next_starts_at_the_next_lead(self, small_budget):
        pages = correction_labels._lead_pages([_TEN_BYTE_LINE] * 7, 70)

        assert pages == [range(0, 3), range(3, 6), range(6, 7)]

    def test_a_lead_that_alone_passes_the_budget_still_gets_its_own_page(self, small_budget):
        pages = correction_labels._lead_pages([_TEN_BYTE_LINE] * 3, small_budget + 1)

        assert pages == [range(0, 1), range(1, 2), range(2, 3)]

    def test_no_leads_make_one_empty_page(self, small_budget):
        assert correction_labels._lead_pages([], 0) == [range(0, 0)]


class TestReportOutputBudget:
    def test_a_report_page_stops_at_the_budget_and_the_next_page_starts_at_the_next_lead(
        self, monkeypatch, capsys, make_leads_file,
    ):
        twelve_leads = make_leads_file(12, "wrong")
        _status, unbudgeted, _stderr = run_action(monkeypatch, capsys, "report", twelve_leads)
        _status, unbudgeted_rest, _stderr = run_action(monkeypatch, capsys, "report", twelve_leads, flags=("--page", "2"))
        leads = [*lead_lines(unbudgeted), *lead_lines(unbudgeted_rest)]
        fixed_bytes = output_bytes(*(line for line in unbudgeted.splitlines() if line not in leads))
        # One spare byte covers the wider header the page cut allows for.
        budget = fixed_bytes + 1 + output_bytes(leads[0], leads[1])
        monkeypatch.setattr(correction_labels, "_OUTPUT_BUDGET_BYTES", budget)

        pages = []
        # Each page holds at least one lead, so the page after len(leads) is always past the last.
        for page_number in range(1, len(leads) + 2):
            status, page, _stderr = run_action(monkeypatch, capsys, "report", twelve_leads, flags=("--page", str(page_number)))
            if status == 2:
                break
            pages.append(page)
        assert status == 2

        assert page_header("1-2", 12) in pages[0].splitlines()
        assert page_header("3-4", 12) in pages[1].splitlines()
        assert all(len(page.encode("utf-8")) <= budget for page in pages)
        assert [lead for page in pages for lead in lead_lines(page)] == leads
        assert len(pages) >= 6

