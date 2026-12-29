"""Tests for evals/review_bench/routed_reviewers.py. Reading the source commit needs a checkout
with its history. No test launches `claude`.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest
import run_skill_evals
from review_bench import arms, routed_protocol, routed_reviewers, runner
from review_bench_test_helpers import (
    REVIEW_ARM_TOOLS_FIELD,
    ROUTED_REVIEWER_NAMES,
    ROUTER_DISPATCH_LIMIT,
    ROUTER_QUESTION_CHAR_LIMIT,
)
from test_review_bench_mining import _commit, _init_repo, _write

GENERIC_REVIEWER = "generic-reviewer"
SKILL_RELPATH = "claude-skills/skills/code-review/SKILL.md"
PROJECT_LAYER_RELPATH = ".claude/skills/code-review-claude-config/SKILL.md"
REVIEWER_RELPATH = "claude/.claude/agents/{}.md"

# Each routing section's heading, and the heading of the section that follows it in the skill file.
ROUTING_SECTIONS = (
    ("## Step 0 — Detect changed domains", "## Step 0.1 — Short-circuit already-reviewed diff"),
    ("## Step 0.6 — Pre-judgment table check", "## Step 1 — Implementation-fitness gate"),
    ("## Ripple effect triage", "## Reconciliation"),
    ("## Item ownership", "## Step — Record review completion"),
)

# Phrases that ask a reviewer for something other than a location, a problem and a consequence.
OUTPUT_INSTRUCTION_PHRASES = (
    "findings_path", "write-tool", "## output format", "foundation concern", 'concerns"', "concerns**",
    "approve with concerns", "request changes", "say so", 'say "', "return **", "state that and",
    "required property", "required control", "required behavior", "required outcome", "propose controls",
    "the untested invariant", "record in your findings", "record the intended check", "is recorded",
    "also noting", "name the fix", "name the destination", "naming the destination", "report the count",
    "concrete fix it needs",
    "give the compression", "name where the content", "remedy: cite", "text that remains as its fix",
    "name in the cut", "one line before your first finding", "quote the rule",
    "by section number", "cite `test-conventions`", "cite `test-evaluation`", "cite the rule in words",
)


def _reviewer_sources() -> dict[str, str]:
    relpaths = {name: REVIEWER_RELPATH.format(name) for name in ROUTED_REVIEWER_NAMES}
    texts = routed_reviewers.read_source_texts(tuple(relpaths.values()))
    return {name: texts[relpath] for name, relpath in relpaths.items()}


def _collapsed(text: str) -> str:
    return " ".join(text.split()).lower()


def _body(agent_text: str) -> str:
    _frontmatter, body = run_skill_evals.split_agent_frontmatter(agent_text)
    return body


def _fields(agent_text: str) -> dict:
    frontmatter, _body_text = run_skill_evals.split_agent_frontmatter(agent_text)
    return run_skill_evals.parse_frontmatter_block(frontmatter)


@pytest.fixture(scope="module")
def reviewer_sources() -> dict[str, str]:
    return _reviewer_sources()


@pytest.fixture(scope="module")
def rendered_reviewers() -> dict[str, str]:
    return routed_reviewers.render_reviewer_agents()


@pytest.fixture(scope="module")
def rendered_router() -> str:
    return routed_reviewers.render_router()


class TestRenderedReviewers:
    def test_there_are_the_nine_specialists_and_the_generic_reviewer(
        self, rendered_reviewers: dict[str, str],
    ) -> None:
        assert sorted(rendered_reviewers) == sorted((*ROUTED_REVIEWER_NAMES, GENERIC_REVIEWER))
        assert {name: _fields(text)["name"] for name, text in rendered_reviewers.items()} == {
            name: f"bench-{name}" for name in rendered_reviewers
        }

    def test_no_body_asks_for_output_outside_the_shared_section(self, rendered_reviewers: dict[str, str]) -> None:
        leftovers = [
            (name, phrase)
            for name, text in rendered_reviewers.items()
            for phrase in OUTPUT_INSTRUCTION_PHRASES
            if phrase in _collapsed(_body(text).removesuffix(routed_protocol.SHARED_OUTPUT_SECTION))
        ]

        assert leftovers == []

    def test_each_forbidden_phrase_is_one_the_source_files_hold(self, reviewer_sources: dict[str, str]) -> None:
        sources = _collapsed("\n".join(reviewer_sources.values()))

        assert [phrase for phrase in OUTPUT_INSTRUCTION_PHRASES if phrase not in sources] == []

    def test_every_body_ends_with_the_same_shared_section_under_an_inline_output_heading(
        self, rendered_reviewers: dict[str, str],
    ) -> None:
        last_sections = {"## " + text.rsplit("\n## ", 1)[1] for text in rendered_reviewers.values()}

        assert last_sections == {routed_protocol.SHARED_OUTPUT_SECTION}
        assert "Inline output" in routed_protocol.SHARED_OUTPUT_SECTION.splitlines()[0]

    def test_every_body_names_the_assignment_file(self, rendered_reviewers: dict[str, str]) -> None:
        assert [name for name, text in rendered_reviewers.items() if "`.bench/assignment.md`" not in _body(text)] == []

    def test_the_frontmatters_share_a_model_and_the_read_only_tools(
        self, rendered_reviewers: dict[str, str],
    ) -> None:
        fields = {name: _fields(text) for name, text in rendered_reviewers.items()}

        assert {reviewer["model"] for reviewer in fields.values()} == {"inherit"}
        assert {reviewer["tools"] for reviewer in fields.values()} == {REVIEW_ARM_TOOLS_FIELD}
        assert {name: reviewer["effort"] for name, reviewer in fields.items()} == {
            name: "high" if name == "comment-discipline-reviewer" else "xhigh" for name in fields
        }

    def test_the_generic_body_names_no_reviewer(self, rendered_reviewers: dict[str, str]) -> None:
        body = _body(rendered_reviewers[GENERIC_REVIEWER])

        assert [name for name in ROUTED_REVIEWER_NAMES if name in body] == []

    def test_the_generic_body_holds_no_angle_title_of_any_specialist(
        self, rendered_reviewers: dict[str, str], reviewer_sources: dict[str, str],
    ) -> None:
        angle_titles_by_reviewer = {}
        for name, text in reviewer_sources.items():
            sections = [section for section in re.split(r"(?m)^## ", text) if "review angles" in section.split("\n")[0].lower()]
            angle_titles_by_reviewer[name] = [
                title for section in sections for title in re.findall(r"(?m)^(?:- )?\*\*(.+?)\*\*", section)
            ]
        body = _collapsed(_body(rendered_reviewers[GENERIC_REVIEWER]))

        assert [name for name, titles in angle_titles_by_reviewer.items() if not titles] == []
        assert [
            title for titles in angle_titles_by_reviewer.values() for title in titles
            if re.search(rf"(?<!\w){re.escape(_collapsed(title))}(?!\w)", body)
        ] == []

    def test_every_source_block_that_asks_for_no_output_is_kept(
        self, rendered_reviewers: dict[str, str], reviewer_sources: dict[str, str],
    ) -> None:
        generic_source = routed_reviewers.GENERIC_REVIEWER_FILE.read_text(encoding="utf-8")
        lost = []
        for name, source in {**reviewer_sources, GENERIC_REVIEWER: generic_source}.items():
            rendered_body = _collapsed(_body(rendered_reviewers[name]))
            for section in re.split(r"(?m)^(?=## )", _body(source)):
                if section.startswith("## Output format\n"):
                    continue
                lost += [
                    (name, block) for block in map(_collapsed, section.split("\n\n"))
                    if block not in rendered_body and not any(phrase in block for phrase in OUTPUT_INSTRUCTION_PHRASES)
                ]

        assert lost == []

    def test_every_body_says_the_tree_is_read_only(self, rendered_reviewers: dict[str, str]) -> None:
        assert [
            name for name, text in rendered_reviewers.items()
            if "the tree under review is read-only." not in _collapsed(_body(text))
        ] == []


class TestTheSpecialistRendererRefusesAChangedFile:
    # A passage the renderer rewrites in this reviewer's file, and that file's read clause.
    REVIEWER = "staff-sdet"
    LISTED_PASSAGE = "say so and return **No testing concerns**"
    READ_CLAUSE = "Read changed tests fully"

    @pytest.fixture
    def source_text(self, reviewer_sources: dict[str, str]) -> str:
        return reviewer_sources[self.REVIEWER]

    def test_the_unchanged_file_renders(self, source_text: str) -> None:
        assert routed_reviewers.render_specialist(self.REVIEWER, source_text).startswith("---\n")

    @pytest.mark.parametrize(("passage", "replacement", "message"), [
        pytest.param(LISTED_PASSAGE, "stop", "passage .* found 0", id="listed-passage-absent"),
        pytest.param(READ_CLAUSE, "Skim changed tests", "read clause .* found 0", id="read-clause-absent"),
    ])
    def test_a_passage_or_read_clause_is_absent(
        self, source_text: str, passage: str, replacement: str, message: str,
    ) -> None:
        with pytest.raises(arms.ArmSnapshotError, match=message):
            routed_reviewers.render_specialist(self.REVIEWER, source_text.replace(passage, replacement))

    def test_a_listed_passage_occurs_twice(self, source_text: str) -> None:
        doubled = source_text.replace("## Scope\n", f"## Scope\n\n{self.LISTED_PASSAGE}\n")

        with pytest.raises(arms.ArmSnapshotError, match="passage .* found 2"):
            routed_reviewers.render_specialist(self.REVIEWER, doubled)

    def test_the_text_differs_from_its_pinned_digest_with_every_passage_still_there(self, source_text: str) -> None:
        edited = source_text.replace("## Scope\n", "## Scope\n\nOne more sentence.\n")

        with pytest.raises(arms.ArmSnapshotError, match="digest"):
            routed_reviewers.render_specialist(self.REVIEWER, edited)


def test_the_skills_named_by_either_path_form_and_test_evaluation() -> None:
    assert routed_reviewers.named_skill_names() == {
        "ai-instruction-and-memory-files", "error-handling", "feature-flags", "sql-query-conventions",
        "test-conventions", "test-evaluation",
    }


def test_a_skill_path_outside_the_home_directory_counts_only_from_the_skills_own_name(tmp_path: Path) -> None:
    repo = _init_repo(tmp_path / "repo")
    for name in ROUTED_REVIEWER_NAMES:
        _write(repo, REVIEWER_RELPATH.format(name), "`bare-skill/SKILL.md` and `some/nested-dir/SKILL.md`\n")
    _commit(repo, "reviewer files")

    assert routed_reviewers.named_skill_names(repo_root=repo, commit="HEAD") == {"bare-skill", "test-evaluation"}


class TestRenderedRouter:
    @pytest.mark.parametrize(("heading", "following_heading"), ROUTING_SECTIONS)
    def test_holds_each_routing_section_whole_and_no_further(
        self, rendered_router: str, heading: str, following_heading: str,
    ) -> None:
        skill = routed_reviewers.read_source_texts((SKILL_RELPATH,))[SKILL_RELPATH]
        section = skill[skill.index(f"\n{heading}\n") + 1:skill.index(f"\n{following_heading}\n")].rstrip()

        assert section in rendered_router
        assert f"\n{following_heading}\n" not in rendered_router

    def test_holds_the_projects_code_review_layer(self, rendered_router: str) -> None:
        layer = routed_reviewers.read_source_texts((PROJECT_LAYER_RELPATH,))[PROJECT_LAYER_RELPATH]

        assert _body(layer).strip() in rendered_router

    def test_states_the_nine_names_and_both_limits(self, rendered_router: str) -> None:
        assert [name for name in ROUTED_REVIEWER_NAMES if f"- `{name}`" not in rendered_router] == []
        assert f"at most {ROUTER_DISPATCH_LIMIT} entries" in rendered_router
        assert f"at most {ROUTER_QUESTION_CHAR_LIMIT} characters" in rendered_router

    def test_the_agent_files_frontmatter_matches_how_it_is_launched(self, rendered_router: str) -> None:
        fields = _fields(rendered_router)

        assert fields["name"] == "bench-router"
        assert fields["model"] == runner.REVIEWER_MODEL_ID
        assert fields["effort"] == runner.JUDGE_EFFORT
        assert fields["tools"] == "Read"
        assert "`.bench/router-input.md`" in _body(rendered_router)


def _source_repo(tmp_path: Path, *, headings: list[str], with_project_layer: bool) -> Path:
    repo = _init_repo(tmp_path / "repo")
    _write(repo, SKILL_RELPATH, "".join(f"{heading}\n\nrules under it\n\n" for heading in headings))
    if with_project_layer:
        _write(repo, PROJECT_LAYER_RELPATH, "---\nname: layer\n---\n\nlayer rule\n")
    _commit(repo, "routing rules")
    return repo


class TestTheRouterRenderer:
    HEADINGS = [heading for heading, _following in ROUTING_SECTIONS]

    def test_renders_from_a_commit_that_holds_every_section_and_the_layer(self, tmp_path: Path) -> None:
        repo = _source_repo(tmp_path, headings=self.HEADINGS, with_project_layer=True)

        rendered = routed_reviewers.render_router(repo_root=repo, commit="HEAD")

        assert "layer rule" in rendered
        assert rendered.count("rules under it") == 4

    @pytest.mark.parametrize("absent_heading", HEADINGS)
    def test_raises_when_a_routing_heading_is_absent(self, tmp_path: Path, absent_heading: str) -> None:
        headings = [heading for heading in self.HEADINGS if heading != absent_heading]
        repo = _source_repo(tmp_path, headings=headings, with_project_layer=True)

        with pytest.raises(arms.ArmSnapshotError, match=re.escape(absent_heading)):
            routed_reviewers.render_router(repo_root=repo, commit="HEAD")

    def test_raises_when_the_project_layer_is_absent(self, tmp_path: Path) -> None:
        repo = _source_repo(tmp_path, headings=self.HEADINGS, with_project_layer=False)

        with pytest.raises(arms.ArmSnapshotError, match="code-review-claude-config"):
            routed_reviewers.render_router(repo_root=repo, commit="HEAD")

    def test_reads_the_commit_and_not_an_edited_working_file(self, tmp_path: Path) -> None:
        repo = _source_repo(tmp_path, headings=self.HEADINGS, with_project_layer=True)
        _write(repo, PROJECT_LAYER_RELPATH, "---\nname: layer\n---\n\nedited after the commit\n")

        rendered = routed_reviewers.render_router(repo_root=repo, commit="HEAD")

        assert "layer rule" in rendered
        assert "edited after the commit" not in rendered
