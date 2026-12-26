"""Tests for the review-marks runner's pure functions. They launch no process, fake or real."""
from __future__ import annotations

import pytest
import run_review_marks
from review_marks_test_helpers import PATCH_NEAR_AND_FAR


class TestParseVerdict:
    @pytest.mark.parametrize(
        ("output", "verdict"),
        [
            ("Reasoning.\nVerdict: fix", "fix"),
            ("Verdict: not\n\n", "not"),
            ("**Verdict:** Fix.", "fix"),
            ("Verdict: `not`", "not"),
            ("Verdict: fix\nOn reflection I am unsure.", None),
            ("Verdict: not fix", None),
            ("Verdict: fix or not", None),
            ("fix", None),
            ("", None),
        ],
    )
    def test_only_a_final_verdict_line_counts(self, output, verdict):
        assert run_review_marks.parse_verdict(output) == verdict


class TestSelectHunks:
    def test_hunks_far_from_every_cited_range_are_left_out(self):
        selection = run_review_marks.select_hunks(PATCH_NEAR_AND_FAR, run_review_marks.parse_source("f.py:10-11"))

        assert "added_near" in selection.text
        assert "added_far" not in selection.text
        assert "diff --git" not in selection.text
        assert (selection.total, selection.near, selection.sent, selection.truncated) == (2, 1, 1, False)

    def test_each_comma_separated_range_brings_in_its_own_hunk(self):
        selection = run_review_marks.select_hunks(
            PATCH_NEAR_AND_FAR, run_review_marks.parse_source("dir/f.py:10-11,902"),
        )

        assert "added_near" in selection.text
        assert "added_far" in selection.text
        assert selection.sent == 2

    def test_an_empty_patch_selects_nothing(self):
        selection = run_review_marks.select_hunks("", [(10, 11)])

        assert (selection.text, selection.total, selection.truncated) == ("", 0, False)

    def test_an_oversized_hunk_keeps_the_lines_at_the_cited_range_within_the_cap(self):
        body = "".join(f"+line-{number:05d} {'x' * 100}\n" for number in range(1, 2001))

        selection = run_review_marks.select_hunks(f"@@ -0,0 +1,2000 @@\n{body}", [(1500, 1501)])

        assert selection.truncated
        assert len(selection.text) <= run_review_marks.MAX_HUNK_CHARS
        assert "line-01500" in selection.text
        assert "line-00001" not in selection.text

    def test_the_hunk_nearest_the_citation_is_kept_first_when_the_cap_is_short(self):
        def hunk(start: int, tag: str) -> str:
            body = "".join(f"+{tag} {'x' * 1000}\n" for _ in range(15))
            return f"@@ -{start},0 +{start},15 @@\n{body}"

        selection = run_review_marks.select_hunks(hunk(60, "farther") + hunk(100, "cited"), [(100, 101)])

        assert selection.truncated
        assert selection.text.count("+cited") == 15
        assert len(selection.text) <= run_review_marks.MAX_HUNK_CHARS

    def test_an_oversized_hunk_keeps_the_cited_line_after_many_removed_lines(self):
        removed = "".join(f"-gone-{number:05d} {'x' * 100}\n" for number in range(1, 401))
        kept = "".join(
            f"{' ' if number % 2 else '+'}line-{number:05d} {'x' * 100}\n\\ No newline at end of file\n"
            if number == 650 else f"{' ' if number % 2 else '+'}line-{number:05d} {'x' * 100}\n"
            for number in range(1, 1001)
        )

        selection = run_review_marks.select_hunks(f"@@ -1,900 +1,1000 @@\n{removed}{kept}", [(700, 701)])

        assert selection.truncated
        assert len(selection.text) <= run_review_marks.MAX_HUNK_CHARS
        assert "line-00700" in selection.text
        assert "line-00001" not in selection.text

    @pytest.mark.parametrize("marker", ["+", " "], ids=["added", "context"])
    def test_a_cited_line_right_after_a_removed_block_larger_than_the_cap_is_kept(self, marker):
        removed = "".join(f"-gone-{number:05d} {'x' * 100}\n" for number in range(1, 401))

        selection = run_review_marks.select_hunks(f"@@ -1,401 +1,1 @@\n{removed}{marker}cited-line\n", [(1, 1)])

        assert selection.truncated
        assert len(selection.text) <= run_review_marks.MAX_HUNK_CHARS
        assert "cited-line" in selection.text

    def test_omission_markers_between_kept_lines_count_toward_the_cap(self):
        body = "".join(f"-old-{number:05d}\n+new-{number:05d}\n" for number in range(1, 2001))

        selection = run_review_marks.select_hunks(f"@@ -1,2000 +1,2000 @@\n{body}", [(1, 2000)])

        assert selection.truncated
        assert len(selection.text) <= run_review_marks.MAX_HUNK_CHARS
        assert "new-00001" in selection.text

    def test_two_cited_ranges_in_one_oversized_hunk_are_both_kept_within_the_cap(self):
        body = "".join(f"+line-{number:05d} {'x' * 100}\n" for number in range(1, 2001))

        selection = run_review_marks.select_hunks(f"@@ -0,0 +1,2000 @@\n{body}", [(300, 301), (1500, 1501)])

        assert selection.truncated
        assert len(selection.text) <= run_review_marks.MAX_HUNK_CHARS
        assert "line-00300" in selection.text
        assert "line-01500" in selection.text

    def test_a_patch_holding_a_second_files_diff_is_refused(self):
        second_file = "diff --git a/src/other.py b/src/other.py\n@@ -10,0 +10,1 @@\n+other\n"

        with pytest.raises(ValueError):
            run_review_marks.select_hunks(PATCH_NEAR_AND_FAR + second_file, [(10, 11)])

    @pytest.mark.parametrize(
        ("new_start", "included"),
        [
            (101 + run_review_marks.HUNK_PROXIMITY_LINES, True),
            (102 + run_review_marks.HUNK_PROXIMITY_LINES, False),
            (100 - run_review_marks.HUNK_PROXIMITY_LINES, True),
            (99 - run_review_marks.HUNK_PROXIMITY_LINES, False),
        ],
        ids=["at-limit-after", "past-limit-after", "at-limit-before", "past-limit-before"],
    )
    def test_a_whole_hunk_is_included_up_to_the_proximity_limit(self, new_start, included):
        selection = run_review_marks.select_hunks(f"@@ -{new_start},0 +{new_start},1 @@\n+only-line\n", [(100, 101)])

        assert ("only-line" in selection.text) is included

    def test_a_cut_hunk_keeps_lines_up_to_the_proximity_limit_and_says_what_it_left_out(self):
        # The window around the citation is far under the character cap, so only the proximity limit cuts it.
        body = "".join(f"+line-{number:05d} {'x' * 30}\n" for number in range(1, 2001))
        case = run_review_marks.Case(
            finding="SYNTHETIC-FINDING", source="f.py:1000", excerpt="", patch=f"@@ -0,0 +1,2000 @@\n{body}",
        )
        first_kept = 1000 - run_review_marks.HUNK_PROXIMITY_LINES
        last_kept = 1000 + run_review_marks.HUNK_PROXIMITY_LINES

        prompt, selection = run_review_marks.build_prompt(case, None)

        assert selection.truncated
        assert f"line-{first_kept:05d}" in selection.text
        assert f"line-{first_kept - 1:05d}" not in selection.text
        assert f"line-{last_kept:05d}" in selection.text
        assert f"line-{last_kept + 1:05d}" not in selection.text
        lines = selection.text.split("\n")
        assert (lines[1], lines[-1]) == ("[... lines omitted ...]", "[... lines omitted ...]")
        assert "Diff hunks near the cited lines (some omitted or shortened):" in prompt

    def test_whole_hunks_carry_no_omission_note(self):
        case = run_review_marks.Case(
            finding="SYNTHETIC-FINDING", source="src/widget.py:10-11", excerpt="", patch=PATCH_NEAR_AND_FAR,
        )

        prompt, _selection = run_review_marks.build_prompt(case, None)

        assert "Diff hunks near the cited lines:" in prompt
        assert "[... lines omitted ...]" not in prompt

    @pytest.mark.parametrize("source", ["f.py", "f.py:", "f.py:a-b", "f.py:9-3", ":1-2"])
    def test_a_source_without_a_usable_line_range_is_refused(self, source):
        with pytest.raises(ValueError):
            run_review_marks.parse_source(source)
