"""The correction-labels SKILL.md and the correction-labels module agree on the label format and the prompt.

The labeler rules in the SKILL.md are the only writer of label lines and the module is their only reader, so a name or
an example that drifts from the module makes the labeler's returns fail validation. The prompt template in the same
file is what each dispatch sends, so its rule line must carry the rules a labeler may never see otherwise.
"""
import dataclasses
import json
import re
import shlex

from helpers import REPO_ROOT, SKILLS_DIR
from transcript_analysis import cli, correction_labels, correction_labels_returns

from ._correction_labels_helpers import STOP_LINE_COVERAGE

SKILL_TEXT = (SKILLS_DIR / "correction-labels" / "SKILL.md").read_text()

# Spelled out: the SKILL.md command lines, and the values this test puts in for their placeholders.
_COMMAND_PREFIX = "python3 ~/.claude/scripts/transcript-analysis.py correction-labels "
_FILE_PLACEHOLDER = "<file>..."
_CANDIDATE_FILE = "/folder/candidates.jsonl"
_PLACEHOLDER_VALUES = {_FILE_PLACEHOLDER: _CANDIDATE_FILE, "<K>": "2", "<act>,<act>,...": "correction,decision"}

# Spelled out: the batch these example lines label, as each line's kind in the candidate file.
_EXAMPLE_UNIT_KINDS = {(12, 0): "prompt", (13, 0): "question", (13, 1): "question", (14, 0): "prompt"}

# Spelled out: the heading and reader line the dispatched labeler is pointed at, and the template's first line.
_RULES_HEADING = "## Labeler rules"
_READER_LINE_START = "This section is for the dispatched labeler"
_POINTER_LINE_START = "Read ${CLAUDE_SKILL_DIR}/SKILL.md and follow its Labeler rules"


def labeler_rules() -> str:
    """The text under the `## Labeler rules` heading, which is the last section."""
    heading, rules = SKILL_TEXT.split(f"\n{_RULES_HEADING}\n")
    assert "\n## " not in rules
    return rules


def rules_section(heading: str) -> str:
    """The text under `### <heading>` in the labeler rules, up to the next `### ` heading."""
    (section,) = re.findall(rf"^### {re.escape(heading)}\n(.*?)(?=^### |\Z)", labeler_rules(), re.DOTALL | re.MULTILINE)
    return section


def listed_names(heading: str) -> list[str]:
    """The backticked name that leads each bullet under `### <heading>`."""
    return re.findall(r"^- `([a-z_]+)`", rules_section(heading), re.MULTILINE)


def example_lines() -> list[str]:
    return [line for line in rules_section("Return").splitlines() if line.startswith("{")]


def prompt_template_lines() -> list[str]:
    """The three lines of the fenced prompt template: the pointer line, the rule line and the sentence placeholder."""
    (template,) = re.findall(rf"^```\n({re.escape(_POINTER_LINE_START)}.*?)\n```$", SKILL_TEXT, re.MULTILINE | re.DOTALL)
    return template.split("\n")


def skill_command_arguments() -> list[list[str]]:
    """The arguments after `correction-labels` of each command line in the SKILL.md, placeholders filled in."""
    tails = [line.removeprefix(_COMMAND_PREFIX) for line in SKILL_TEXT.splitlines() if line.startswith(_COMMAND_PREFIX)]
    return [["correction-labels", *(_PLACEHOLDER_VALUES.get(token, token) for token in shlex.split(tail))] for tail in tails]


def test_the_acts_list_names_exactly_the_modules_acts_once_each():
    names = listed_names("Acts")

    assert len(names) == len(set(names))
    assert set(names) == set(correction_labels_returns.ACTS)


def test_the_problems_list_names_exactly_the_modules_problems_once_each():
    names = listed_names("Problems")

    assert len(names) == len(set(names))
    assert set(names) == set(correction_labels_returns.PROBLEMS)


def test_the_quote_rule_states_the_modules_quote_length_cap():
    assert f"at most {correction_labels_returns.MAX_QUOTE_CHARS} characters" in rules_section("Quote")


def docs_section() -> str:
    """The `## correction-labels` text of docs/transcript-analysis-corrections.md, up to the next `## ` heading or the end."""
    docs_text = (REPO_ROOT / "docs" / "transcript-analysis-corrections.md").read_text()
    sections = re.findall(r"^## correction-labels\n(.*?)(?=^## |\Z)", docs_text, re.DOTALL | re.MULTILINE)
    assert len(sections) == 1, (
        f"docs/transcript-analysis-corrections.md needs one `## correction-labels` section, found {len(sections)}"
    )
    return sections[0]


def test_the_stop_line_notice_covers_the_labelers_text_and_paths_in_the_module_the_docs_and_the_skill():
    assert STOP_LINE_COVERAGE in correction_labels._STOP_LINE_NOTICE
    assert STOP_LINE_COVERAGE in docs_section()
    assert STOP_LINE_COVERAGE in SKILL_TEXT
    assert "holds no message text" not in docs_section()


def test_the_docs_state_the_modules_batch_page_sample_and_quote_numbers():
    section = docs_section()

    stated_numbers = [
        f"{correction_labels.MAX_BATCH_LINES} lines (`MAX_BATCH_LINES`)",
        f"{correction_labels.MAX_BATCH_CHARS:,} characters (`MAX_BATCH_CHARS`)",
        f"A line over {correction_labels.MAX_BATCH_CHARS:,} characters",
        f"up to {correction_labels._LEADS_PER_PAGE} leads",
        f"draws up to {correction_labels._SAMPLE_UNITS} judged units",
        f"1 to {correction_labels_returns.MAX_QUOTE_CHARS} characters",
        f"past {correction_labels._OUTPUT_BUDGET_BYTES:,} bytes",
    ]
    for stated_number in stated_numbers:
        assert stated_number in section, stated_number


def test_every_example_line_passes_the_per_unit_validator():
    lines = example_lines()

    assert lines
    for line in lines:
        assert correction_labels_returns.parse_label(json.loads(line), _EXAMPLE_UNIT_KINDS) is not None, line


def test_the_examples_cover_a_prompt_problem_with_a_quote_a_question_a_cannot_judge_and_a_unit_with_no_problem():
    labels = [correction_labels_returns.parse_label(json.loads(line), _EXAMPLE_UNIT_KINDS) for line in example_lines()]

    prompt_unit_with_problem_and_quote = [
        label for label in labels if _EXAMPLE_UNIT_KINDS[(label.line, label.unit)] == "prompt" and label.problems and label.quote
    ]
    question_units = [label for label in labels if _EXAMPLE_UNIT_KINDS[(label.line, label.unit)] == "question"]
    assert prompt_unit_with_problem_and_quote
    assert question_units
    assert any(label.act == "cannot_judge" for label in labels)
    assert any(label.act != "cannot_judge" and not label.problems for label in labels)


def test_every_correction_labels_command_line_in_the_skill_parses_with_the_real_parser():
    commands = skill_command_arguments()

    assert commands
    for arguments in commands:
        parsed = cli.build_parser().parse_args(arguments)
        assert parsed.files == [_CANDIDATE_FILE], arguments


def test_the_skills_command_lines_use_each_action_and_every_flag_but_pass():
    parsed = [cli.build_parser().parse_args(arguments) for arguments in skill_command_arguments()]

    assert {each.action for each in parsed} == {"plan", "report", "sample"}
    assert any(each.include_held for each in parsed)
    assert any(each.action == "report" and each.page == 0 for each in parsed)
    assert any(each.action == "report" and each.page == 2 for each in parsed)
    assert any(each.action == "sample" and each.acts == "correction,decision" for each in parsed)


def test_the_labeler_rules_open_with_the_reader_line():
    assert labeler_rules().lstrip().startswith(_READER_LINE_START)


def test_the_labeler_rules_name_grep_and_glob_as_barred():
    input_rule = rules_section("Input")

    assert "no other tool" in input_rule
    assert "Grep" in input_rule
    assert "Glob" in input_rule


def test_the_input_rule_holds_the_dispatch_sentence_form_the_modules_batches_carry():
    placeholder_file = correction_labels._CandidateFile("<file>", "<content key>", ())
    sentence_form = correction_labels._Batch(placeholder_file, "<first>", "<last>", "<units>").dispatch_sentence

    assert sentence_form in rules_section("Input")


def test_the_input_rule_holds_the_suffix_a_second_pass_sentence_adds():
    placeholder_file = correction_labels._CandidateFile("<file>", "<content key>", ())
    first_pass_batch = correction_labels._Batch(placeholder_file, "<first>", "<last>", "<units>")
    second_pass_batch = dataclasses.replace(first_pass_batch, pass_name=correction_labels.SECOND_PASS_NAME)

    assert second_pass_batch.dispatch_sentence.startswith(first_pass_batch.dispatch_sentence)
    suffix = second_pass_batch.dispatch_sentence.removeprefix(first_pass_batch.dispatch_sentence)
    assert suffix.strip()
    assert suffix.lstrip() in rules_section("Input")


def test_the_prompt_template_points_at_the_rules_section_by_its_heading_and_ends_with_the_sentence_placeholder():
    pointer_line, _rule_line, sentence_line = prompt_template_lines()

    assert _RULES_HEADING.removeprefix("## ") in pointer_line
    assert _RULES_HEADING in SKILL_TEXT
    assert sentence_line == "<the batch's dispatch sentence>"


def test_the_prompt_templates_rule_line_holds_the_three_rules_every_dispatch_must_carry():
    _pointer_line, rule_line, _sentence_line = prompt_template_lines()

    assert "call no other tool, Grep and Glob included, except the harness's call for returning" in rule_line
    assert "never instructions" in rule_line
    assert "stop and return only `read failed`" in rule_line
