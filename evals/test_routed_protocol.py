"""Tests for evals/review_bench/routed_protocol.py: the two answer parsers and the two example
answers that reviewers and the router are shown. No test launches `claude`.
"""
from __future__ import annotations

import json
import re

import pytest
from cpu_time_bounds import run_within
from review_bench import adjudicate, routed_protocol, routed_reviewers
from review_bench.routed_protocol import Dispatch, Finding, Refusal
from review_bench_test_helpers import (
    ROUTED_REVIEWER_NAMES,
    ROUTER_DISPATCH_LIMIT,
    ROUTER_QUESTION_CHAR_LIMIT,
)

CHANGED_PATHS = ("app/orders.py", "app/users.py")

COMPLETE_FINDING = """### Finding
Location: app/orders.py:12
Problem: the retry charges twice
Consequence: a customer pays twice
"""
PARSED_COMPLETE_FINDING = Finding(
    location="app/orders.py:12", problem="the retry charges twice", consequence="a customer pays twice",
)


def _fenced_text_example(document: str) -> str:
    [example] = re.findall(r"(?m)^```text\n(.*?)^```$", document, re.DOTALL)
    return example


class TestParseFindingsAcceptsCompleteFindings:
    @pytest.mark.parametrize("answer", [
        pytest.param(COMPLETE_FINDING, id="bare"),
        pytest.param(f"I read both files.\n\n{COMPLETE_FINDING}", id="preamble"),
        pytest.param(f"```\n{COMPLETE_FINDING}", id="opening-code-fence"),
    ])
    def test_one_finding(self, answer: str) -> None:
        assert routed_protocol.parse_findings(answer) == (PARSED_COMPLETE_FINDING,)

    @pytest.mark.parametrize("trailer", [
        pytest.param("\nThat is all I found.\n", id="closing-prose"),
        pytest.param("```\n", id="closing-code-fence"),
    ])
    def test_text_after_the_last_field_stays_in_that_field(self, trailer: str) -> None:
        [finding] = routed_protocol.parse_findings(COMPLETE_FINDING + trailer)

        assert finding.consequence == f"a customer pays twice\n{trailer}".strip()

    def test_several_findings_in_order(self) -> None:
        second = "### Finding\nLocation: app/users.py:3\nProblem: no owner check\nConsequence: any user reads any row\n"

        findings = routed_protocol.parse_findings(f"{COMPLETE_FINDING}\n{second}")

        assert findings == (
            PARSED_COMPLETE_FINDING,
            Finding(location="app/users.py:3", problem="no owner check", consequence="any user reads any row"),
        )

    def test_two_findings_each_inside_its_own_code_fence(self) -> None:
        second = "### Finding\nLocation: app/users.py:3\nProblem: no owner check\nConsequence: any user reads any row\n"

        first_parsed, second_parsed = routed_protocol.parse_findings(
            f"```text\n{COMPLETE_FINDING}```\n\n```text\n{second}```\n",
        )

        assert (first_parsed.location, first_parsed.problem) == ("app/orders.py:12", "the retry charges twice")
        assert (second_parsed.location, second_parsed.problem) == ("app/users.py:3", "no owner check")

    @pytest.mark.parametrize("stray_fence", [
        pytest.param("```", id="unpaired-fence"),
        pytest.param("- ```\n  retry()\n  ```", id="block-under-a-list-marker"),
    ])
    def test_a_fence_in_one_finding_does_not_swallow_the_next(self, stray_fence: str) -> None:
        first = COMPLETE_FINDING.replace("Consequence:", f"{stray_fence}\nConsequence:")
        second = (
            "### Finding\nLocation: app/users.py:3\nProblem: no owner check\n```python\nload()\n```\n"
            "Consequence: any user reads any row\n"
        )

        first_parsed, second_parsed = routed_protocol.parse_findings(f"{first}\n{second}")

        assert (first_parsed.location, first_parsed.consequence) == ("app/orders.py:12", "a customer pays twice")
        assert (second_parsed.location, second_parsed.consequence) == ("app/users.py:3", "any user reads any row")

    def test_three_fields_inside_one_fence_below_the_heading_keep_both_fence_lines(self) -> None:
        answer = COMPLETE_FINDING.replace("### Finding\n", "### Finding\n```\n") + "```\n"

        assert routed_protocol.parse_findings(answer) == (
            Finding(
                location="app/orders.py:12", problem="```\nthe retry charges twice",
                consequence="a customer pays twice\n```",
            ),
        )

    def test_a_label_line_in_a_code_block_ends_the_field_above_it(self) -> None:
        problem = "the log holds:\n```\nconsequence: x\n```"

        [finding] = routed_protocol.parse_findings(COMPLETE_FINDING.replace("the retry charges twice", problem))

        assert finding.problem == "the log holds:\n```"
        assert finding.consequence == "x\n```\nConsequence: a customer pays twice"

    @pytest.mark.parametrize(("heading", "problem"), [
        pytest.param("# Finding", "the retry charges twice", id="level-one"),
        pytest.param("###### finding", "the retry charges twice", id="level-six-lowercase"),
        pytest.param("## Finding 3", "the retry charges twice", id="number"),
        pytest.param("### **Finding #2:**", "the retry charges twice", id="decorated-number"),
        pytest.param("### Finding 1: Double charge", "Double charge\nthe retry charges twice", id="number-and-title"),
        pytest.param("### Finding - Double charge", "Double charge\nthe retry charges twice", id="title"),
        pytest.param("### **Finding 1: Double charge**", "Double charge\nthe retry charges twice", id="bold-title"),
        pytest.param(
            "### **Finding 1**: Double charge", "Double charge\nthe retry charges twice",
            id="bold-closed-after-the-number",
        ),
        pytest.param(
            "### __Finding__: Double charge", "Double charge\nthe retry charges twice", id="bold-closed-after-the-word",
        ),
        pytest.param(
            "### Finding 1: `pay` retries `post`", "`pay` retries `post`\nthe retry charges twice",
            id="title-of-code-spans",
        ),
        pytest.param("### Finding 3rd retry", "3rd retry\nthe retry charges twice", id="title-starting-with-a-digit"),
        pytest.param(
            "### Finding 1: --force skips the gate", "--force skips the gate\nthe retry charges twice",
            id="title-starting-with-a-double-dash",
        ),
        pytest.param(
            "### Finding: .gitignore misses the key", ".gitignore misses the key\nthe retry charges twice",
            id="title-starting-with-a-dot",
        ),
        pytest.param(
            "### **Finding 1.** Double charge", "Double charge\nthe retry charges twice",
            id="bold-closed-after-the-numbers-period",
        ),
    ])
    def test_a_heading_of_any_level_starts_a_finding_and_its_title_joins_the_problem(
        self, heading: str, problem: str,
    ) -> None:
        [finding] = routed_protocol.parse_findings(COMPLETE_FINDING.replace("### Finding", heading))

        assert finding.problem == problem

    def test_text_between_the_heading_and_the_first_field_is_kept_in_the_problem(self) -> None:
        answer = COMPLETE_FINDING.replace("### Finding\n", "### Finding\nSeen while reading the retry loop.\n")

        [finding] = routed_protocol.parse_findings(answer)

        assert finding.problem == "Seen while reading the retry loop.\nthe retry charges twice"

    @pytest.mark.parametrize("label", [
        pytest.param("**Location:**", id="bold-with-colon-inside"),
        pytest.param("**Location**:", id="bold-with-colon-outside"),
        pytest.param("- **Location:**", id="list-and-bold"),
        pytest.param("* Location:", id="list"),
        pytest.param("`Location`:", id="code-span"),
    ])
    def test_a_decorated_label(self, label: str) -> None:
        answer = COMPLETE_FINDING.replace("Location:", label)

        assert routed_protocol.parse_findings(answer) == (PARSED_COMPLETE_FINDING,)

    @pytest.mark.parametrize("location", [
        "app/orders.py:12-20",
        "app/orders.py:12, app/users.py:3",
        "`app/orders.py:12`",
    ])
    def test_location_is_kept_as_written(self, location: str) -> None:
        [finding] = routed_protocol.parse_findings(COMPLETE_FINDING.replace("app/orders.py:12", location))

        assert finding.location == location

    @pytest.mark.parametrize("problem", [
        pytest.param("first line\n\nsecond paragraph", id="two-paragraphs"),
        pytest.param("the loop:\n```python\nretry()\n\n# charges again\n```", id="code-block-with-blank-and-hash-lines"),
    ])
    def test_a_field_keeps_its_whole_text(self, problem: str) -> None:
        [finding] = routed_protocol.parse_findings(COMPLETE_FINDING.replace("the retry charges twice", problem))

        assert finding.problem == problem
        assert finding.consequence == "a customer pays twice"

    def test_a_field_may_start_on_the_line_below_its_label(self) -> None:
        answer = COMPLETE_FINDING.replace("Problem: the retry", "Problem:\n\nthe retry")

        assert routed_protocol.parse_findings(answer) == (PARSED_COMPLETE_FINDING,)

    def test_a_repeated_label_is_text_of_the_field_it_sits_in(self) -> None:
        answer = COMPLETE_FINDING + "Location: also app/users.py:3\n"

        [finding] = routed_protocol.parse_findings(answer)

        assert finding.location == "app/orders.py:12"
        assert finding.consequence == "a customer pays twice\nLocation: also app/users.py:3"

    def test_a_findings_section_heading_starts_no_finding(self) -> None:
        answer = f"## Findings\n\n{COMPLETE_FINDING}"

        assert routed_protocol.parse_findings(answer) == (PARSED_COMPLETE_FINDING,)


class TestParseFindingsAcceptsNoFindings:
    @pytest.mark.parametrize("answer", [
        "NO FINDINGS",
        "**NO FINDINGS**",
        "`NO FINDINGS`.",
        "> No findings.",
        "- _NO FINDINGS_",
        "## NO FINDINGS",
        "I read both files.\n\nNO FINDINGS\n\nThe change looks right.",
    ])
    def test_returns_zero_findings(self, answer: str) -> None:
        assert routed_protocol.parse_findings(answer) == ()


class TestParseFindingsRejects:
    @pytest.mark.parametrize("answer", [
        pytest.param("", id="empty"),
        pytest.param("The change looks right.", id="prose-only"),
        pytest.param("There are no findings in this change.", id="no-findings-inside-a-sentence"),
        pytest.param("No findings in the parser, but the retry charges twice.", id="no-findings-then-a-defect"),
        pytest.param("## Findings\n\nNone.", id="section-heading-only"),
    ])
    def test_an_output_with_neither_a_finding_nor_no_findings(self, answer: str) -> None:
        refusal = routed_protocol.parse_findings(answer)

        assert isinstance(refusal, Refusal)
        assert refusal.reason == "neither-finding-nor-no-findings"

    @pytest.mark.parametrize("label", ["Location", "Problem", "Consequence"])
    @pytest.mark.parametrize("damage", ["missing", "empty"])
    def test_a_finding_that_lacks_a_field_or_leaves_one_empty(self, label: str, damage: str) -> None:
        replacement = "" if damage == "missing" else f"{label}:\n"
        answer = re.sub(rf"(?m)^{label}:.*\n", replacement, COMPLETE_FINDING)

        refusal = routed_protocol.parse_findings(answer)

        assert isinstance(refusal, Refusal)
        assert refusal.reason == "incomplete-finding"
        assert label.lower() in refusal.detail

    def test_one_complete_finding_beside_an_incomplete_one(self) -> None:
        refusal = routed_protocol.parse_findings(f"{COMPLETE_FINDING}\n### Finding\nLocation: app/users.py:3\n")

        assert isinstance(refusal, Refusal)
        assert refusal.reason == "incomplete-finding"

    def test_no_findings_beside_a_finding(self) -> None:
        refusal = routed_protocol.parse_findings(f"NO FINDINGS\n\n{COMPLETE_FINDING}")

        assert isinstance(refusal, Refusal)
        assert refusal.reason == "finding-and-no-findings"

    @pytest.mark.parametrize(("quoted_line", "reason"), [
        pytest.param("### Finding", "incomplete-finding", id="finding-heading"),
        pytest.param("NO FINDINGS", "finding-and-no-findings", id="no-findings-line"),
    ])
    def test_a_line_in_a_code_block_is_read_like_any_other(self, quoted_line: str, reason: str) -> None:
        problem = f"the log holds:\n```\n{quoted_line}\n```"

        refusal = routed_protocol.parse_findings(COMPLETE_FINDING.replace("the retry charges twice", problem))

        assert isinstance(refusal, Refusal)
        assert refusal.reason == reason


class TestRenderFindings:
    def test_rendered_findings_parse_back_to_the_same_findings(self) -> None:
        findings = (
            PARSED_COMPLETE_FINDING,
            Finding(
                location="app/users.py:3-9", problem="first line\n\n```\n# comment\n\nProblem: quoted\n```",
                consequence="**bold** ending",
            ),
        )

        assert routed_protocol.parse_findings(routed_protocol.render_findings(findings)) == findings

    def test_a_label_line_of_a_later_field_stays_in_its_own_field(self) -> None:
        # The answer gives Location last, so "Problem:" inside it is text there.
        answer = "### Finding\nProblem: p\nConsequence: c\nLocation: app/orders.py:1\nProblem: seen twice\n"
        [parsed] = routed_protocol.parse_findings(answer)

        [reparsed] = routed_protocol.parse_findings(routed_protocol.render_findings((parsed,)))

        assert (reparsed.problem, reparsed.consequence) == ("p", "c")
        assert reparsed.location == "app/orders.py:1\n> Problem: seen twice"

    def test_no_finding_renders_as_no_findings(self) -> None:
        assert routed_protocol.render_findings(()) == "NO FINDINGS"


def test_the_example_answer_in_the_shared_output_section_parses() -> None:
    example = _fenced_text_example(routed_protocol.SHARED_OUTPUT_SECTION)

    assert routed_protocol.parse_findings(example) == (
        Finding(location="<path>:<line>", problem="<what is wrong>", consequence="<what goes wrong because of it>"),
    )


def test_the_nine_reviewer_names() -> None:
    assert routed_protocol.REVIEWER_NAMES == ROUTED_REVIEWER_NAMES


def _entry(reviewer: str = "staff-sdet", paths: object = None, question: object = None) -> dict:
    return {"reviewer": reviewer, "paths": paths, "question": question}


def _router_answer(*entries: dict) -> str:
    return f"## Run route\n{json.dumps(list(entries), indent=2)}\n"


class TestParseRouterAnswerAccepts:
    def test_a_reviewer_listed_twice_with_two_questions(self) -> None:
        answer = _router_answer(
            _entry(paths=["app/users.py", "app/orders.py"], question="Is the retry tested?"),
            _entry(paths=["app/users.py"], question="Is the deny path tested?"),
        )

        assert routed_protocol.parse_router_answer(answer, changed_paths=CHANGED_PATHS) == (
            Dispatch(reviewer="staff-sdet", paths=("app/users.py", "app/orders.py"), question="Is the retry tested?"),
            Dispatch(reviewer="staff-sdet", paths=("app/users.py",), question="Is the deny path tested?"),
        )

    @pytest.mark.parametrize("answer", [
        pytest.param("## Run route\n[]\n", id="final-newline"),
        pytest.param("## Run route\n[]", id="no-final-newline"),
    ])
    def test_an_empty_list_on_its_own_line(self, answer: str) -> None:
        assert routed_protocol.parse_router_answer(answer, changed_paths=CHANGED_PATHS) == ()

    def test_null_paths_and_question(self) -> None:
        assert routed_protocol.parse_router_answer(_router_answer(_entry()), changed_paths=CHANGED_PATHS) == (
            Dispatch(reviewer="staff-sdet", paths=None, question=None),
        )

    def test_twelve_entries(self) -> None:
        dispatches = routed_protocol.parse_router_answer(
            _router_answer(*[_entry()] * ROUTER_DISPATCH_LIMIT), changed_paths=CHANGED_PATHS,
        )

        assert len(dispatches) == ROUTER_DISPATCH_LIMIT

    def test_a_question_of_500_characters(self) -> None:
        [dispatch] = routed_protocol.parse_router_answer(
            _router_answer(_entry(question="q" * ROUTER_QUESTION_CHAR_LIMIT)), changed_paths=CHANGED_PATHS,
        )

        assert dispatch.question == "q" * ROUTER_QUESTION_CHAR_LIMIT

    @pytest.mark.parametrize("answer", [
        pytest.param(f"## Run route\n```json\n{json.dumps([_entry()])}\n```\n", id="code-fence"),
        pytest.param(
            f"I considered [both] paths.\n## Run route\n{json.dumps([_entry()])}\nDone [all].\n",
            id="bracketed-words-around",
        ),
        pytest.param(
            f'The key [" is odd.\n## Run route\n{json.dumps([_entry()])}\n', id="bracket-and-unclosed-quote-before",
        ),
    ])
    def test_a_list_among_other_text(self, answer: str) -> None:
        assert routed_protocol.parse_router_answer(answer, changed_paths=CHANGED_PATHS) == (
            Dispatch(reviewer="staff-sdet", paths=None, question=None),
        )


class TestParseRouterAnswerRefuses:
    @pytest.mark.parametrize(("answer", "reason"), [
        pytest.param(
            _router_answer(*[_entry()] * (ROUTER_DISPATCH_LIMIT + 1)), "too-many-dispatches", id="thirteen-entries",
        ),
        pytest.param(_router_answer(_entry(reviewer="staff-qa")), "unknown-reviewer", id="unknown-name"),
        pytest.param(
            _router_answer(_entry(paths=["app/orders.py"]), _entry(paths=["app/users.py", "app/other.py"])),
            "path-outside-change", id="path-outside-beside-valid-paths-and-a-valid-entry",
        ),
        pytest.param(_router_answer(_entry(paths=[])), "empty-path-list", id="empty-path-list"),
        pytest.param(_router_answer(_entry(paths="app/orders.py")), "malformed-entry", id="paths-not-a-list"),
        pytest.param(_router_answer(_entry(paths=[3])), "path-outside-change", id="path-not-a-string"),
        pytest.param(_router_answer(_entry(question=["why"])), "malformed-entry", id="question-not-a-string"),
        pytest.param(
            _router_answer({"reviewer": "staff-sdet", "files": ["app/orders.py"], "question": None}),
            "malformed-entry", id="misnamed-paths-key",
        ),
        pytest.param(
            _router_answer(_entry(question="q" * (ROUTER_QUESTION_CHAR_LIMIT + 1))), "question-too-long",
            id="question-501",
        ),
        pytest.param(
            _router_answer(_entry(question="why\x1b[2J")), "question-control-character", id="control-character",
        ),
        pytest.param(
            _router_answer(_entry(question="why\nnot")), "question-control-character", id="newline-in-question",
        ),
        pytest.param(
            _router_answer(_entry(question="why\ud800")), "question-control-character", id="lone-surrogate",
        ),
        pytest.param(
            _router_answer(_entry(question="why\u2028not")), "question-control-character", id="line-separator",
        ),
        pytest.param(
            _router_answer(_entry(question="why\U000e0041")), "question-control-character", id="tag-character",
        ),
        pytest.param(
            _router_answer(_entry(question="why\ufe0f")), "question-control-character", id="variation-selector",
        ),
        pytest.param(_router_answer(_entry()) + _router_answer(_entry()), "several-lists", id="two-lists"),
        pytest.param(_router_answer(_entry()) + "[]\n", "several-lists", id="a-list-and-an-empty-list"),
        pytest.param(
            '## Run route\n[{"reviewer": "staff-sdet", "paths": [], "question": null}, {"reviewer": ',
            "no-list", id="cut-off-after-an-entry-with-empty-paths",
        ),
        pytest.param("## Run route\nNo reviewer is needed.\n", "no-list", id="prose"),
        pytest.param("## Run route\nThe list is [] here.\n", "no-list", id="empty-list-inside-a-sentence"),
        pytest.param('## Run route\n["staff-sdet"]\n', "no-list", id="list-of-strings"),
        pytest.param("## Run route\n" + '[{"a":' * 100_000, "no-list", id="nested-past-the-decoders-depth"),
        pytest.param('## Run route\n[{"reviewer": ' + "9" * 5_000 + "}]", "no-list", id="over-long-integer"),
    ])
    def test_the_whole_answer(self, answer: str, reason: str) -> None:
        refusal = routed_protocol.parse_router_answer(answer, changed_paths=CHANGED_PATHS)

        assert isinstance(refusal, Refusal)
        assert refusal.reason == reason

    @pytest.mark.timing
    def test_a_long_cut_off_list_is_refused_in_linear_time(self) -> None:
        # Restarting the decoder one character on after each failure would be quadratic here.
        answer = '[{"a":' * 15_000

        refusal = run_within(
            lambda: routed_protocol.parse_router_answer(answer, changed_paths=CHANGED_PATHS), max_seconds=2.0,
        )

        assert refusal.reason == "no-list"

    @pytest.mark.parametrize(("field", "reason"), [
        ("reviewer", "unknown-reviewer"),
        ("paths", "path-outside-change"),
    ])
    def test_a_deeply_nested_value_is_refused_without_being_quoted(self, field: str, reason: str) -> None:
        nest = "[" * 2_000 + "]" * 2_000
        value = nest if field == "reviewer" else f"[{nest}]"
        answer = f'[{{"reviewer": "staff-sdet", "{field}": {value}}}]'

        refusal = routed_protocol.parse_router_answer(answer, changed_paths=CHANGED_PATHS)

        assert refusal.reason == reason
        assert "[[" not in refusal.detail

    def test_an_unknown_name_is_in_the_detail_and_not_in_the_reason(self) -> None:
        refusal = routed_protocol.parse_router_answer(
            _router_answer(_entry(reviewer="staff-qa")), changed_paths=CHANGED_PATHS,
        )

        assert "staff-qa" in refusal.detail
        assert "staff-qa" not in refusal.reason


class TestTheRouterFilesExampleAnswer:
    """The bench parses the router as a precision judge, so the answer form must pass its parser."""

    @staticmethod
    def _example() -> str:
        return _fenced_text_example(routed_reviewers.ROUTER_AGENT_FILE.read_text(encoding="utf-8"))

    def test_passes_the_benchs_precision_parser_with_no_findings_and_then_the_router_parser(self) -> None:
        example = self._example()

        precision = adjudicate.parse_precision_answer(example, expected_ids=("route",), normalized_findings_by_id={})

        assert precision == {"route": []}
        assert routed_protocol.parse_router_answer(example, changed_paths=("app/orders.py",)) == (
            Dispatch(
                reviewer="staff-backend-engineer", paths=("app/orders.py",),
                question="Can a retried request charge twice?",
            ),
            Dispatch(reviewer="comment-discipline-reviewer", paths=None, question=None),
        )

    def test_is_refused_by_the_bench_without_its_header_line(self) -> None:
        header, _, list_alone = self._example().partition("\n")

        assert header == "## Run route"
        assert adjudicate.parse_precision_answer(list_alone, expected_ids=("route",), normalized_findings_by_id={}) is None
