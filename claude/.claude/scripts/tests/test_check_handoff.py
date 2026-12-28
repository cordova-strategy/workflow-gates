"""Tests for check-handoff.py."""
from __future__ import annotations

import importlib.util
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

_SCRIPT = Path(__file__).parent.parent / "check-handoff.py"
_spec = importlib.util.spec_from_file_location("check_handoff", _SCRIPT)
_mod = importlib.util.module_from_spec(_spec)
sys.path.insert(0, str(_SCRIPT.parent))
_spec.loader.exec_module(_mod)

CANONICAL_PREAMBLE = "PREAMBLE LINE ONE.\nPREAMBLE LINE TWO."


def _doc(overrides: dict[int, str] | None = None, omit: tuple[int, ...] = ()) -> str:
    """Build a minimal §1-§7 document. `overrides` replaces a section's body
    (empty string tests the empty-body case); `omit` drops a header entirely
    (tests the missing-header case)."""
    overrides = overrides or {}
    parts = []
    for n in range(1, 8):
        if n in omit:
            continue
        body = overrides.get(n, "content.")
        parts.append(f"## §{n} Body\n{body}\n")
    return "\n".join(parts)


class TestExtractFixture:
    def test_returns_none_when_no_matching_fixture_id_exists(self):
        skill_text = (
            "<!-- HOOK_TEST_FIXTURE: other-id -->\n```\nbody\n```\n"
        )
        assert _mod.extract_fixture(skill_text, "artifact-preamble") is None

    def test_returns_none_when_the_fixture_id_is_duplicated(self):
        skill_text = (
            "<!-- HOOK_TEST_FIXTURE: artifact-preamble -->\n```\nfirst\n```\n\n"
            "<!-- HOOK_TEST_FIXTURE: artifact-preamble -->\n```\nsecond\n```\n"
        )
        assert _mod.extract_fixture(skill_text, "artifact-preamble") is None


class TestCheckCodeFences:
    def test_passes_when_no_fences_are_present(self):
        assert _mod.check_code_fences(_doc()) == []

    def test_passes_when_a_fence_is_closed(self):
        draft = _doc(overrides={3: "```\ncode\n```"})
        assert _mod.check_code_fences(draft) == []

    def test_fails_when_a_fence_is_left_unterminated(self):
        draft = _doc(overrides={3: "```\ncode that never closes"})
        problems = _mod.check_code_fences(draft)
        assert any("never closed" in p for p in problems)

    def test_unterminated_fence_followed_by_later_placeholder_is_still_flagged(self):
        """An unterminated fence in one section must not pair with a later
        fence and hide a placeholder between them."""
        draft = _doc(overrides={
            3: "See below:\n```\nsome quoted diff\n",
            5: "TODO: still need to fill this in.\n```\nend of a real quoted block\n```",
        })
        fence_problems = _mod.check_code_fences(draft)
        placeholder_problems = _mod.check_placeholder_text(draft)
        assert fence_problems or placeholder_problems, (
            "neither check flagged a draft with an unterminated fence hiding "
            "a placeholder -- the draft would be silently accepted"
        )

    @pytest.mark.parametrize("opener", ["- ```", "> ```"])
    def test_fails_for_an_unterminated_list_item_or_blockquote_fence(self, opener):
        draft = _doc(overrides={3: f"{opener}\ncode that never closes"})
        problems = _mod.check_code_fences(draft)
        assert any("never closed" in p for p in problems)

    @pytest.mark.parametrize(
        "body,shown_closing_line",
        [
            ("> ```\n> x\nStatus is TBD.\n```", "'> ```'"),
            ("- ```\n  x\nStatus is TBD.\n```", "'  ```'"),
        ],
        ids=["blockquote", "list_item"],
    )
    def test_a_bare_run_does_not_close_a_prefixed_fence_and_the_exact_closing_line_is_shown(
        self, body, shown_closing_line
    ):
        problems = _mod.check_code_fences(body)
        assert [p.split(":")[0] for p in problems] == ["line 4", "line 1"]
        assert all(shown_closing_line in p for p in problems)

    @pytest.mark.parametrize(
        "body",
        [
            "``` x ``` is an inline span.",
            "``` `x` ``` wraps a backticked token.",
            "Write ``` `x` ``` mid-line.",
        ],
        ids=["line_starting_with_a_span", "span_around_a_token", "mid_line_span_around_a_token"],
    )
    def test_does_not_flag_a_triple_backtick_inline_span(self, body):
        draft = _doc(overrides={3: body})
        assert _mod.check_code_fences(draft) == []

    @pytest.mark.parametrize("run", ["```", "~~~"])
    def test_fails_for_an_unpaired_mid_line_run(self, run):
        draft = _doc(overrides={3: f"A fence opens with {run} in Markdown."})
        assert _mod.check_code_fences(draft) != []

    @pytest.mark.parametrize(
        "text,line_number",
        [
            ("first\nA fence opens with ``` in Markdown.", 2),
            ("```\ncode```\n```", 2),
            ("```\nls\n```bash\npwd\n```", 3),
            ("first\n\n~~~\ncode that never closes", 3),
        ],
        ids=[
            "run_outside_a_fence",
            "run_inside_a_fence",
            "next_opener_inside_an_unclosed_fence",
            "unclosed_fence",
        ],
    )
    def test_a_failure_names_its_line(self, text, line_number):
        problems = _mod.check_code_fences(text)
        assert problems[0].startswith(f"line {line_number}:")


# Shapes whose backtick or tilde runs are easy to pair wrongly.
_FENCE_HAZARDS = {
    "opener_after_a_label": "- **Command:** ```bash\nls\n```",
    "opener_after_a_task_box": "- [ ] ```bash\nls\n```",
    "glued_closer": "```\nls```",
    "closer_followed_by_inline_code": "```\nls\n``` `pwd`",
    "info_string_opener_while_open": "```\nls\n```bash",
    "quoted_list_item_fence_line": "```\n- ```\n```",
    "unpaired_mid_line_run": "A fence opens with ``` in Markdown.",
    "tilde_opener_after_a_label": "- **Command:** ~~~bash\nls\n~~~",
    "tilde_glued_closer": "~~~\nls~~~",
    "tilde_unpaired_mid_line_run": "A fence opens with ~~~ in Markdown.",
    "quoted_blockquote_fence_line": "```\n> ```\n```",
    "quoted_indented_fence_line": "```\n    ```\n```",
    "deeper_blockquote_fence_line": "> ```\n> > ```\n> ```",
}


class TestFenceHazards:
    @pytest.mark.parametrize("hazard", _FENCE_HAZARDS.values(), ids=_FENCE_HAZARDS.keys())
    @pytest.mark.parametrize(
        "template",
        ["{hazard}\nStatus is TBD.", "{hazard}\nStatus is TBD.\n```\ncode\n```"],
        ids=["before_the_tbd", "before_the_tbd_and_a_later_fence"],
    )
    def test_one_hazard_does_not_silently_hide_a_placeholder(self, template, hazard):
        draft = _doc(overrides={3: template.format(hazard=hazard)})
        assert _mod.check_code_fences(draft) or _mod.check_placeholder_text(draft)

    @pytest.mark.parametrize("second", _FENCE_HAZARDS.values(), ids=_FENCE_HAZARDS.keys())
    @pytest.mark.parametrize("first", _FENCE_HAZARDS.values(), ids=_FENCE_HAZARDS.keys())
    def test_a_pair_of_hazards_does_not_silently_hide_a_placeholder(self, first, second):
        draft = _doc(overrides={3: f"{first}\nStatus is TBD.\n{second}"})
        assert _mod.check_code_fences(draft) or _mod.check_placeholder_text(draft)

    @pytest.mark.parametrize(
        "block",
        [
            "```bash\nTBD\n```",
            "````\n- ```\nTBD\n````",
            "````\n```\nTBD\n````",
            "        - ```\n          TBD\n          ```",
            "10. ```\n    TBD\n    ```",
            "~~~\n```\nTBD\n~~~",
            "> ```\n> TBD\n> ```",
            "- ```\n  TBD\n  ```",
            "```\nTBD\n`````",
            "```\r\nTBD\r\n```\r",
        ],
        ids=[
            "info_string",
            "four_backticks_quoting_a_list_item_fence_line",
            "four_backticks_quoting_a_bare_fence_line",
            "deeply_indented_bullet",
            "two_digit_marker",
            "tildes_quoting_a_backtick_fence_line",
            "blockquote",
            "list_item",
            "longer_closer",
            "crlf_line_endings",
        ],
    )
    def test_a_real_fence_passes_and_hides_only_its_own_content(self, block):
        draft = _doc(overrides={3: block})
        assert _mod.check_code_fences(draft) == []
        assert _mod.check_placeholder_text(draft) == []

        with_later_placeholder = _doc(overrides={3: f"{block}\nStatus is TBD."})
        assert _mod.check_code_fences(with_later_placeholder) == []
        assert _mod.check_placeholder_text(with_later_placeholder) != []

    def test_a_fence_problem_in_one_section_stops_both_scans_skipping_fences_in_section_3(self):
        """The fence check's messages say neither scan skipped fenced text."""
        draft = _doc(overrides={
            1: "A fence opens with ``` in Markdown.",
            3: "```\nrm -rf /tmp/scratch\nTBD\n```",
        })
        assert _mod.check_section3_anchor_shapes(draft) != []
        assert _mod.check_placeholder_text(draft) != []


class TestCheckPreamble:
    def test_passes_when_draft_opens_with_the_canonical_preamble(self):
        draft = CANONICAL_PREAMBLE + "\n\n" + _doc()
        assert _mod.check_preamble(draft, CANONICAL_PREAMBLE) == []

    def test_passes_when_only_whitespace_differs(self):
        """Whitespace-normalized, not byte-for-byte -- a draft may re-wrap
        the preamble's lines."""
        reflowed = "PREAMBLE LINE ONE.   \n  PREAMBLE LINE TWO.\n\n"
        draft = reflowed + _doc()
        assert _mod.check_preamble(draft, CANONICAL_PREAMBLE) == []

    def test_fails_when_preamble_text_differs(self):
        draft = "Some other opening text.\n\n" + _doc()
        assert _mod.check_preamble(draft, CANONICAL_PREAMBLE) != []

    def test_fails_when_preamble_is_not_at_the_top(self):
        draft = "## §1 Goal\nsomething first\n\n" + CANONICAL_PREAMBLE
        assert _mod.check_preamble(draft, CANONICAL_PREAMBLE) != []


class TestCheckSectionsPresentAndNonempty:
    def test_passes_when_every_section_is_present_and_nonempty(self):
        assert _mod.check_sections_present_and_nonempty(_doc()) == []

    def test_fails_when_a_section_header_is_missing(self):
        problems = _mod.check_sections_present_and_nonempty(_doc(omit=(6,)))
        assert any("§6" in p and "missing" in p for p in problems)

    def test_fails_when_a_section_body_is_empty(self):
        problems = _mod.check_sections_present_and_nonempty(_doc(overrides={3: ""}))
        assert any("§3" in p and "empty" in p for p in problems)

    def test_does_not_mistake_a_dotted_subsection_for_its_parent(self):
        """§2.5's header must not satisfy §2's presence check -- the two are
        distinct sections with distinct bodies."""
        draft = (
            "## §1 Body\ncontent.\n\n"
            "## §2.5 Incomplete prerequisites\nNone.\n\n"
            "## §3 Body\ncontent.\n\n"
            "## §4 Body\ncontent.\n\n"
            "## §5 Body\ncontent.\n\n"
            "## §6 Body\ncontent.\n\n"
            "## §7 Body\ncontent.\n"
        )
        problems = _mod.check_sections_present_and_nonempty(draft)
        assert any("§2" in p and "missing" in p for p in problems)


class TestCheckPlaceholderText:
    def test_passes_when_no_placeholder_token_appears(self):
        assert _mod.check_placeholder_text(_doc()) == []

    def test_fails_when_todo_appears_in_prose(self):
        draft = _doc(overrides={3: "TODO: figure this out."})
        problems = _mod.check_placeholder_text(draft)
        assert any("TODO" in p for p in problems)

    def test_fails_when_tbd_appears_in_prose(self):
        draft = _doc(overrides={2: "Status is TBD."})
        problems = _mod.check_placeholder_text(draft)
        assert any("TBD" in p for p in problems)

    def test_fails_when_fill_in_later_appears_in_prose(self):
        draft = _doc(overrides={5: "Details -- fill in later."})
        problems = _mod.check_placeholder_text(draft)
        assert any("fill in later" in p for p in problems)

    def test_does_not_fire_on_todo_inside_inline_code_span(self):
        """Citing another file's `TODO:` marker as an inline code span is a
        quote, not a planned placeholder -- must not fire."""
        draft = _doc(overrides={3: "The old file had a `TODO:` marker here."})
        assert _mod.check_placeholder_text(draft) == []

    def test_fires_on_a_placeholder_between_two_inline_code_spans(self):
        draft = _doc(overrides={3: "Edit `a.py`, status TBD, then run `b.py`."})
        problems = _mod.check_placeholder_text(draft)
        assert any("TBD" in p for p in problems)

    def test_does_not_fire_on_todo_inside_fenced_code_block(self):
        draft = _doc(overrides={3: "```\nTODO: legacy comment\n```"})
        assert _mod.check_placeholder_text(draft) == []

    def test_same_token_outside_code_formatting_still_fires(self):
        """The code-span skip is scoped, not a blanket exemption -- the same
        literal string in plain prose (no backticks) still fires."""
        draft = _doc(overrides={3: "TODO: legacy comment, still unresolved"})
        problems = _mod.check_placeholder_text(draft)
        assert any("TODO" in p for p in problems)

    def test_mid_line_triple_backticks_do_not_hide_a_placeholder_between_them(self):
        draft = _doc(overrides={
            1: "A fence opens with ``` in Markdown.",
            2: "Status is TBD.",
            3: "It closes with ``` too.",
        })
        problems = _mod.check_placeholder_text(draft)
        assert any("TBD" in p for p in problems)

    @pytest.mark.parametrize(
        "body",
        [
            "Use ``` to open a fence.\nStatus is TBD.\n\n```\ncode\n```",
            "``` x ``` is an inline span.\nStatus is TBD.\n\n```\ncode\n```",
            "- ```\n  code\n  ```\nStatus is TBD.\n- ```\n  code\n  ```",
            "```\ncode\n``` Status is TBD.",
        ],
        ids=[
            "after_one_inline_mention",
            "after_a_line_starting_with_an_inline_span",
            "between_two_list_item_fences",
            "after_a_closing_fence_on_its_line",
        ],
    )
    def test_fires_on_a_placeholder_outside_every_fence(self, body):
        draft = _doc(overrides={3: body})
        problems = _mod.check_placeholder_text(draft)
        assert any("TBD" in p for p in problems)

    @pytest.mark.parametrize(
        "opener,indent",
        [
            ("- ", "  "),
            ("* ", "  "),
            ("+ ", "  "),
            ("1. ", "   "),
            ("1) ", "   "),
            ("> ", "> "),
            ("- > ", "  > "),
        ],
    )
    def test_list_item_or_blockquote_fence_closes_and_hides_its_content(self, opener, indent):
        draft = _doc(overrides={3: f"{opener}```\n{indent}TBD\n{indent}```"})
        assert _mod.check_code_fences(draft) == []
        assert _mod.check_placeholder_text(draft) == []


class TestCheckSection7ResolvedAndNamed:
    def test_passes_when_resolved_and_names_the_checked_file(self):
        draft = _doc(overrides={7: "resume-context /home/<username>/.claude/handoffs/my-task-handoff.md"})
        assert _mod.check_section7_resolved_and_named(draft, Path("my-task-handoff.md")) == []

    def test_fails_on_unresolved_config_dir_token(self):
        draft = _doc(overrides={7: "resume-context <config-dir>/handoffs/my-task-handoff.md"})
        problems = _mod.check_section7_resolved_and_named(draft, Path("my-task-handoff.md"))
        assert any("<config-dir>" in p for p in problems)

    def test_fails_on_unresolved_slug_token(self):
        draft = _doc(overrides={7: "resume-context /home/<username>/.claude/handoffs/<slug>-handoff.md"})
        problems = _mod.check_section7_resolved_and_named(draft, Path("<slug>-handoff.md"))
        assert any("<slug>" in p for p in problems)

    def test_fails_when_section7_names_a_different_file(self):
        draft = _doc(overrides={7: "resume-context /home/<username>/.claude/handoffs/other-task-handoff.md"})
        problems = _mod.check_section7_resolved_and_named(draft, Path("my-task-handoff.md"))
        assert any("does not name" in p for p in problems)

    def test_returns_no_problems_when_section7_is_missing(self):
        """A missing §7 header is already reported by
        check_sections_present_and_nonempty -- this check must not
        double-report it."""
        draft = _doc(omit=(7,))
        assert _mod.check_section7_resolved_and_named(draft, Path("anything.md")) == []


class TestCheckSection3AnchorShapes:
    def test_fires_for_a_plain_anchor_shape_match(self):
        draft = _doc(overrides={3: "Run rm -rf on the scratch dir."})
        warnings = _mod.check_section3_anchor_shapes(draft)
        assert any("rm -rf" in w for w in warnings)

    def test_does_not_fire_when_no_anchor_shape_is_present(self):
        draft = _doc(overrides={3: "Run the test suite and report results."})
        assert _mod.check_section3_anchor_shapes(draft) == []

    def test_does_not_fire_on_anchor_shape_inside_inline_code_span(self):
        """A §3 line quoting `rm -rf` as something explicitly *not* to run
        must not fire."""
        draft = _doc(overrides={3: "Do not run `rm -rf` here -- see §3.5 for why."})
        assert _mod.check_section3_anchor_shapes(draft) == []

    def test_does_not_fire_on_anchor_shape_inside_fenced_code_block(self):
        draft = _doc(overrides={3: "```\nrm -rf /tmp/scratch\n```"})
        assert _mod.check_section3_anchor_shapes(draft) == []

    def test_same_shape_outside_code_formatting_still_fires(self):
        """The code-span skip is scoped, not a blanket exemption."""
        draft = _doc(overrides={3: "gh pr merge 123 once tests pass"})
        warnings = _mod.check_section3_anchor_shapes(draft)
        assert any("gh pr merge" in w for w in warnings)


class TestCheckConfidenceTags:
    def test_fires_when_a_section_carries_no_confidence_tag(self):
        draft = _doc(overrides={2: "in-flight, no tag here"})
        warnings = _mod.check_confidence_tags(draft)
        assert any("§2" in w for w in warnings)

    def test_does_not_fire_when_the_section_carries_a_confidence_tag(self):
        draft = _doc(overrides={2: "in-flight [verified: ran tests]"})
        warnings = _mod.check_confidence_tags(draft)
        assert not any("§2" in w for w in warnings)

    @pytest.mark.parametrize("tag", ["[engineer-confirmed]", "[verified: ran tests]", "[assumed]"])
    def test_each_recognized_tag_satisfies_the_check(self, tag):
        draft = _doc(overrides={6: f"Some claim {tag}"})
        warnings = _mod.check_confidence_tags(draft)
        assert not any("§6" in w for w in warnings)

    def test_only_checks_sections_2_3_and_6(self):
        """§1/§4/§5/§7 carry no confidence-tag requirement at all -- leaving
        them untagged must not add a warning, as long as §2/§3/§6 (the only
        sections this check covers) each carry a tag."""
        draft = _doc(overrides={
            1: "untagged", 4: "untagged", 5: "untagged", 7: "untagged",
            2: "tagged [assumed]", 3: "tagged [assumed]", 6: "tagged [assumed]",
        })
        warnings = _mod.check_confidence_tags(draft)
        assert warnings == []


class TestCli:
    """Subprocess-level, end-to-end wiring: argv handling, exit codes, and
    the combined PASS/FAIL/WARN printout. Individual check logic is covered
    above at the unit level -- these exercise the CLI only."""

    def _clean_draft(self, home_relative_name: str) -> str:
        skill_text = _mod.SKILL_MD_PATH.read_text(encoding="utf-8")
        preamble = _mod.extract_fixture(skill_text, "artifact-preamble")
        return (
            preamble
            + "\n\n"
            + _doc(overrides={
                2: "in-flight [verified: ran tests]",
                3: "Run the test suite. [assumed]",
                6: "None. [verified: checked]",
                7: f"resume-context /home/<username>/.claude/handoffs/{home_relative_name}",
            })
        )

    def test_exits_2_for_nonexistent_file(self, tmp_path):
        missing = tmp_path / "does-not-exist-handoff.md"
        result = subprocess.run(
            [sys.executable, str(_SCRIPT), str(missing)],
            capture_output=True, text=True,
        )
        assert result.returncode == 2
        assert "no such file" in result.stderr.lower()

    @pytest.mark.skipif(os.geteuid() == 0, reason="root bypasses file permission bits")
    def test_exits_2_for_unreadable_file(self, tmp_path):
        draft = tmp_path / "unreadable-handoff.md"
        draft.write_text("content.")
        draft.chmod(0o000)
        try:
            result = subprocess.run(
                [sys.executable, str(_SCRIPT), str(draft)],
                capture_output=True, text=True,
            )
        finally:
            draft.chmod(0o644)
        assert result.returncode == 2
        assert "cannot read" in result.stderr.lower()

    def test_exits_2_for_non_utf8_content(self, tmp_path):
        draft = tmp_path / "binary-handoff.md"
        draft.write_bytes(b"\xff\xfe\x00 not valid utf-8")
        result = subprocess.run(
            [sys.executable, str(_SCRIPT), str(draft)],
            capture_output=True, text=True,
        )
        assert result.returncode == 2
        assert "utf-8" in result.stderr.lower()

    def test_exits_2_for_wrong_argument_count(self):
        result = subprocess.run(
            [sys.executable, str(_SCRIPT)],
            capture_output=True, text=True,
        )
        assert result.returncode == 2
        assert "usage" in result.stderr.lower()

    def test_clean_fixture_passes_every_hard_check_and_exits_0(self, tmp_path):
        draft = tmp_path / "my-task-handoff.md"
        draft.write_text(self._clean_draft("my-task-handoff.md"))
        result = subprocess.run(
            [sys.executable, str(_SCRIPT), str(draft)],
            capture_output=True, text=True,
        )
        assert result.returncode == 0, result.stdout + result.stderr
        assert "FAIL" not in result.stdout

    def test_hard_failure_prints_fail_warn_and_unchecked_footer_and_exits_1(self, tmp_path):
        draft = tmp_path / "my-task-handoff.md"
        text = self._clean_draft("my-task-handoff.md")
        # A hard failure (placeholder text) that leaves §2's confidence tag
        # intact, and a soft warning (§3.5 anchor shape) that leaves §3's
        # confidence tag intact -- so exactly one FAIL and one WARN fire,
        # not an incidental extra from removing a tag along the way.
        text = text.replace(
            "in-flight [verified: ran tests]", "TODO in-flight [verified: ran tests]"
        )
        text = text.replace(
            "Run the test suite. [assumed]", "Run rm -rf on the scratch dir. [assumed]"
        )
        draft.write_text(text)
        result = subprocess.run(
            [sys.executable, str(_SCRIPT), str(draft)],
            capture_output=True, text=True,
        )
        assert result.returncode == 1, result.stdout + result.stderr
        assert "FAIL: placeholder text found: 'TODO'" in result.stdout
        assert "WARN: §3 matches a §3.5 anchor shape ('rm -rf')" in result.stdout
        assert "Not checked by this script" in result.stdout

    def test_soft_warning_alone_exits_0_and_suppresses_its_pass_line(self, tmp_path):
        draft = tmp_path / "my-task-handoff.md"
        text = self._clean_draft("my-task-handoff.md")
        draft.write_text(
            text.replace("Run the test suite. [assumed]", "Run rm -rf on the scratch dir. [assumed]")
        )
        result = subprocess.run(
            [sys.executable, str(_SCRIPT), str(draft)],
            capture_output=True, text=True,
        )
        assert result.returncode == 0, result.stdout + result.stderr
        assert "WARN: §3 matches a §3.5 anchor shape ('rm -rf')" in result.stdout
        assert "PASS: §3 vs §3.5 anchor shapes" not in result.stdout

    def test_preamble_section_7_and_every_confidence_tag_problem_are_printed(self, tmp_path):
        draft = tmp_path / "my-task-handoff.md"
        text = "Some other opening text.\n\n" + self._clean_draft("other-task-handoff.md")
        text = text.replace("in-flight [verified: ran tests]", "in-flight")
        text = text.replace("None. [verified: checked]", "None.")
        draft.write_text(text)
        result = subprocess.run(
            [sys.executable, str(_SCRIPT), str(draft)],
            capture_output=True, text=True,
        )
        assert result.returncode == 1, result.stdout + result.stderr
        assert "FAIL: preamble does not match" in result.stdout
        assert "FAIL: §7 does not name the file being checked" in result.stdout
        assert "WARN: §2 carries no confidence tag" in result.stdout
        assert "WARN: §6 carries no confidence tag" in result.stdout

    def test_unclosed_fence_prints_fail_with_its_line_and_exits_1(self, tmp_path):
        draft = tmp_path / "my-task-handoff.md"
        text = self._clean_draft("my-task-handoff.md")
        draft.write_text(
            text.replace("Run the test suite. [assumed]", "Run the test suite. [assumed]\n```\nls")
        )
        result = subprocess.run(
            [sys.executable, str(_SCRIPT), str(draft)],
            capture_output=True, text=True,
        )
        assert result.returncode == 1, result.stdout + result.stderr
        assert "FAIL: line" in result.stdout

    def test_output_states_what_the_script_does_not_check(self, tmp_path):
        draft = tmp_path / "my-task-handoff.md"
        draft.write_text(self._clean_draft("my-task-handoff.md"))
        result = subprocess.run(
            [sys.executable, str(_SCRIPT), str(draft)],
            capture_output=True, text=True,
        )
        assert "Not checked by this script" in result.stdout
        assert 'handoff/SKILL.md § "Pre-write checklist"' in result.stdout
        assert "PASS: §1-§7 present and non-empty (dotted sections such as §3.5 not checked)" in result.stdout

    def test_pass_lines_say_code_quoted_text_is_skipped(self, tmp_path):
        draft = tmp_path / "my-task-handoff.md"
        draft.write_text(self._clean_draft("my-task-handoff.md"))
        result = subprocess.run(
            [sys.executable, str(_SCRIPT), str(draft)],
            capture_output=True, text=True,
        )
        assert "PASS: no placeholder text (TBD, TODO, fill in later) outside code spans and fences" in result.stdout
        assert "PASS: §3 vs §3.5 anchor shapes outside code spans and fences" in result.stdout

    @pytest.mark.parametrize(
        "missing_section,suppressed_pass_line",
        [
            (2, "PASS: confidence tags in §2/§3/§6"),
            (3, "PASS: confidence tags in §2/§3/§6"),
            (3, "PASS: §3 vs §3.5 anchor shapes"),
            (6, "PASS: confidence tags in §2/§3/§6"),
            (7, "PASS: §7 names the checked file and has no <config-dir> or <slug> token"),
        ],
    )
    def test_no_pass_line_for_a_check_whose_section_is_missing(
        self, tmp_path, missing_section, suppressed_pass_line
    ):
        draft = tmp_path / "my-task-handoff.md"
        text = self._clean_draft("my-task-handoff.md")
        draft.write_text(text)
        result = subprocess.run(
            [sys.executable, str(_SCRIPT), str(draft)],
            capture_output=True, text=True,
        )
        assert suppressed_pass_line in result.stdout
        draft.write_text(text.replace(f"## §{missing_section} Body", "## Untitled"))
        result = subprocess.run(
            [sys.executable, str(_SCRIPT), str(draft)],
            capture_output=True, text=True,
        )
        assert f"FAIL: §{missing_section} header is missing" in result.stdout
        assert suppressed_pass_line not in result.stdout

    def test_skill_md_has_the_checklist_heading_the_output_points_to(self):
        skill_text = _mod.SKILL_MD_PATH.read_text(encoding="utf-8")
        assert re.search(r"^## Pre-write checklist$", skill_text, re.MULTILINE)
