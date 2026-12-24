"""Structural validation for `.claude/rules/*.md` path-scoped rule files.

Validates `paths:` frontmatter on both project rules (`.claude/rules/`) and
stowed rules (`claude/.claude/rules/`, installs to `~/.claude/rules/` and
applies to every repo the user opens):
- Every entry is a non-empty string.
- A project rule's literal prefix resolves to a real path — a directory if
  a wildcard remainder follows, an existing file or directory if not.
- A stowed rule carries no leading literal path segment — every entry is
  `**/`-led.

This catches a syntactically-valid but wrong/typo'd glob such as
`"cluade/.claude/rules/**"`.

It does NOT catch a typo inside a wildcard-interior segment (e.g.
`"**/.github/wrokflows/*.yml"`) — rejecting that would also reject a
legitimate forward-looking portable glob like
`"**/.github/actions/**/action.yml"`, so the two are provably incompatible
checks (see `rule-authoring-conventions.md`).

Also flagged, lexically and before any filesystem lookup, on both project
and stowed rules:
- An empty or whitespace-only entry.
- An absolute path.
- A path containing `..`.

The much more common failure this check catches is `paths` being:
- Entirely absent.
- Empty.
- The wrong type.
- Containing a non-string entry.

Any of those ships a rule that either loads unconditionally by accident or
breaks Claude Code's frontmatter parsing outright. It drops the rule's
guidance across every one of the user's repos with no visible error.

Separately, every `~/.claude/rules/<name>` or repo-relative
`claude/.claude/rules/<name>` citation in a skill, agent, stowed rule or the
global CLAUDE.md must name a file in the stowed rules dir.

Repo-root resolution for project-rule prefixes is a working assumption
(unverified against a primary source for `paths:` itself; verified only for
the adjacent `claudeMdExcludes` setting).

Run with: pytest claude/.claude/
"""
from __future__ import annotations

import fnmatch
import itertools
import re
from pathlib import Path, PurePosixPath

import pytest
import yaml
from _skill_md_helpers import (
    _AGENTS_DIR,
    _GLOBAL_CLAUDE_MD,
    _ROUTING_MD_PATH,
    _plan_review_comment_discipline_spawn_text,
)

# pyproject.toml's pythonpath puts claude/.claude/tests on the import path,
# where this shared test helper lives.
from helpers import REPO_ROOT, SKILLS_DIR
from validate_skill_structure import parse_frontmatter

_REPO_ROOT = REPO_ROOT
_PROJECT_RULES_DIR = _REPO_ROOT / ".claude" / "rules"
_STOWED_RULES_DIR = _REPO_ROOT / "claude" / ".claude" / "rules"
_CLAUDE_MD_CONVENTIONS_RULE = _STOWED_RULES_DIR / "claude-md-conventions.md"
_HOOK_CONVENTIONS_RULE = _PROJECT_RULES_DIR / "hook-conventions.md"
_PLAN_FILES_RULE = _PROJECT_RULES_DIR / "plan-files.md"
_APPROVED_PLANS_RULE = _STOWED_RULES_DIR / "approved-plans.md"
# One representative path per instruction-file location shape this rule's
# `paths` list targets: bare root, one directory down, root `.claude/`, and
# a nested `.claude/` — plus CLAUDE.local.md, which has no `.claude/` form.
# Every basename (CLAUDE.md, AGENTS.md, CLAUDE.local.md) gets both a root
# and a `.claude/`-prefixed candidate so every `paths` pattern is exercised
# by at least one candidate below.
_CLAUDE_MD_CANDIDATE_PATHS = [
    "CLAUDE.md",
    "sub/CLAUDE.md",
    ".claude/CLAUDE.md",
    "sub/.claude/CLAUDE.md",
    "AGENTS.md",
    "sub/.claude/AGENTS.md",
    ".claude/AGENTS.md",
    "CLAUDE.local.md",
    "sub/CLAUDE.local.md",
]

# claude-md-conventions.md's expected `paths` list, in its own file order —
# pins against a substitution (e.g. a typo'd pattern) that a bare length
# check would miss.
_CLAUDE_MD_EXPECTED_PATHS = [
    "**/CLAUDE.md",
    "**/AGENTS.md",
    "**/CLAUDE.local.md",
    "**/.claude/CLAUDE.md",
    "**/.claude/AGENTS.md",
]

# hook-conventions.md also restrains the shared `_lib.sh` helpers, so the
# candidates cover a main gate, the main helper, a plugin gate and a plugin
# helper.
_HOOK_CONVENTIONS_CANDIDATE_PATHS = [
    "claude/.claude/hooks/deny-private-project-refs.sh",
    "claude/.claude/hooks/_lib.sh",
    "plugins/skill-management/hooks/require-skill-review.sh",
    "plugins/skill-management/hooks/_lib.sh",
]
_HOOK_CONVENTIONS_EXPECTED_PATHS = [
    "claude/.claude/hooks/**",
    "plugins/*/hooks/**",
]
_PLAN_FILES_CANDIDATE_PATHS = [".claude/plans/example-plan.md"]
_PLAN_FILES_EXPECTED_PATHS = [".claude/plans/**"]
_APPROVED_PLANS_CANDIDATE_PATHS = [
    ".claude/plans/example-plan.md",
    "sub/.claude/plans/example-plan.md",
    ".claude/worktrees/x/.claude/plans/example-plan.md",
]
_APPROVED_PLANS_EXPECTED_PATHS = ["**/.claude/plans/**"]

# (rule file, representative candidate paths, expected `paths` list). A
# missing rule file fails these tests rather than skipping them, so a
# deleted rule cannot pass silently.
_PINNED_RULES = [
    (_CLAUDE_MD_CONVENTIONS_RULE, _CLAUDE_MD_CANDIDATE_PATHS, _CLAUDE_MD_EXPECTED_PATHS),
    (
        _HOOK_CONVENTIONS_RULE,
        _HOOK_CONVENTIONS_CANDIDATE_PATHS,
        _HOOK_CONVENTIONS_EXPECTED_PATHS,
    ),
    (_PLAN_FILES_RULE, _PLAN_FILES_CANDIDATE_PATHS, _PLAN_FILES_EXPECTED_PATHS),
    (
        _APPROVED_PLANS_RULE,
        _APPROVED_PLANS_CANDIDATE_PATHS,
        _APPROVED_PLANS_EXPECTED_PATHS,
    ),
]
_PINNED_RULE_CANDIDATE_CASES = [
    pytest.param(rule_file, candidate_path, id=f"{rule_file.name}:{candidate_path}")
    for rule_file, candidate_paths, _expected in _PINNED_RULES
    for candidate_path in candidate_paths
]
_PINNED_RULE_LIST_CASES = [
    pytest.param(rule_file, expected_paths, id=rule_file.name)
    for rule_file, _candidates, expected_paths in _PINNED_RULES
]

# The edges select-tests.py declares into the skills tests.
_CITING_MARKDOWN_ROOTS = (SKILLS_DIR, _AGENTS_DIR, _STOWED_RULES_DIR)
_CITING_MARKDOWN_FILES = (_GLOBAL_CLAUDE_MD,)
# Takes everything up to whitespace or closing punctuation, so a malformed
# spelling reaches the resolve check whole instead of going unmatched. The
# lookbehind keeps `claude/` a whole leading path segment, so a path nested
# under another directory's `claude/` is not a stowed-rule citation.
_STOWED_RULE_CITATION = re.compile(r"(?:~/|(?<![\w./-])claude/)\.claude/rules/([^\s`'\"(),]*)")
_STOWED_RULE_FILE_NAMES = frozenset(f.name for f in _STOWED_RULES_DIR.iterdir() if f.is_file())

# `{` is included even though `glob.has_magic()` doesn't treat it as magic.
# Claude Code's `paths:` dialect supports brace expansion (see
# rule-authoring-conventions.md). Therefore `{skills,agents}` is not literal
# text. `glob.has_magic()` would extend the literal prefix past a
# nonexistent directory and false-positive.
_GLOB_METACHARACTERS = frozenset("*?[{")


def _literal_prefix_segments(glob: str) -> tuple[str, ...]:
    """Return glob's leading run of path segments containing no glob metacharacter.

    Parsed with `PurePosixPath`, not `glob.split("/")`: `paths:` globs are
    `/`-separated regardless of host OS. `PurePosixPath` also absorbs `//`,
    a trailing `/`, and a leading `./` for free. This returns the full
    leading literal run, not just the first segment, so a typo in a later
    literal segment (`claude/.claude/skils/**`) is still caught.
    """
    def _is_literal_segment(segment: str) -> bool:
        return not any(ch in _GLOB_METACHARACTERS for ch in segment)

    parts = PurePosixPath(glob).parts
    return tuple(itertools.takewhile(_is_literal_segment, parts))


def _matches_paths_glob(candidate_path: str, pattern: str) -> bool:
    """True if `pattern` matches `candidate_path` under Claude Code's `paths:` dialect.

    Argument order mirrors `fnmatch.fnmatch(name, pat)`. A `**/`-led pattern
    also matches a root-level file, which `fnmatch` cannot express in a
    single pattern because it has no `**` path-segment concept — so the
    leading `**/` is stripped and both forms are tried. Provenance for the
    zero-segment behavior, and its stated limits, live in
    `docs/rules-references.md`.
    """
    forms = [pattern]
    if pattern.startswith("**/"):
        forms.append(pattern.removeprefix("**/"))
    return any(fnmatch.fnmatch(candidate_path, form) for form in forms)


def _stowed_rule_citation_tokens(text: str) -> list[str]:
    tokens = (token.rstrip(".;:!?") for token in _STOWED_RULE_CITATION.findall(text))
    return [token for token in tokens if token]


def _dangling_stowed_rule_citations(text: str, valid_file_names: frozenset[str]) -> list[str]:
    return [
        token
        for token in _stowed_rule_citation_tokens(text)
        if token not in valid_file_names
    ]


def _citing_markdown_files() -> list[Path]:
    return sorted(
        {
            *_CITING_MARKDOWN_FILES,
            *(
                markdown_file
                for citing_root in _CITING_MARKDOWN_ROOTS
                for markdown_file in citing_root.rglob("*.md")
            ),
        }
    )


def _discover_rule_files() -> list[tuple[Path, bool]]:
    files: list[tuple[Path, bool]] = []
    for rules_dir, is_stowed in ((_PROJECT_RULES_DIR, False), (_STOWED_RULES_DIR, True)):
        if rules_dir.is_dir():
            files.extend((f, is_stowed) for f in sorted(rules_dir.rglob("*.md")))
    return files


def rule_frontmatter_violations(
    rule_file: Path, *, is_stowed: bool, repo_root: Path | None = None
) -> list[str]:
    """Return violation messages for rule_file's `paths` frontmatter.

    Empty list means the file passes. Missing `paths` is always a bug here,
    even though Claude Code treats an absent key as a legitimate
    unconditional-load choice in general.

    `is_stowed` selects which glob-portability rule applies. A stowed rule
    (`claude/.claude/rules/`) must carry no leading literal path segment,
    since its referent is every consumer's repo, not this one. A project
    rule (`.claude/rules/`) may have a literal prefix. A fully literal glob
    (no wildcard remainder) must resolve to an existing path; a glob with a
    wildcard remainder must resolve its literal prefix to an existing
    directory, both under `repo_root`.

    `repo_root` defaults to `_REPO_ROOT`. Tests pass a synthetic
    `tmp_path`-rooted tree instead, so a directory-resolution fixture
    doesn't depend on this repo's real layout.
    """
    repo_root = _REPO_ROOT if repo_root is None else repo_root
    content = rule_file.read_text()
    # A BOM-prefixed rule file fails this check although `parse_frontmatter` strips the BOM; no tracked file has one.
    if not content.startswith("---"):
        return [f"{rule_file} has no YAML frontmatter (must start with '---')"]

    try:
        frontmatter = parse_frontmatter(rule_file)
    except (yaml.YAMLError, ValueError) as exc:
        # ValueError covers FrontmatterError and an impossible date such as 2024-02-30.
        return [f"{rule_file} has invalid or unterminated YAML frontmatter: {exc}"]

    if "paths" not in frontmatter:
        return [
            f"{rule_file} frontmatter is missing a `paths` key — path-scope "
            "it as a real rule, or move edit-time reference material to "
            "`docs/` instead"
        ]

    paths = frontmatter["paths"]
    if not (isinstance(paths, list) and paths):
        return [f"{rule_file} `paths` must be a non-empty list, got: {paths!r}"]

    non_string_entries = [p for p in paths if not isinstance(p, str)]
    if non_string_entries:
        return [
            f"{rule_file} `paths` entries must all be strings, "
            f"found non-string entries: {non_string_entries!r}"
        ]

    violations: list[str] = []
    for glob in paths:
        if not glob.strip():
            violations.append(
                f"{rule_file} `paths` entry {glob!r} is empty or whitespace-only"
            )
            continue

        parsed = PurePosixPath(glob)
        if parsed.is_absolute():
            violations.append(
                f"{rule_file} `paths` entry {glob!r} is an absolute path — "
                "rule globs must be repo-relative"
            )
            continue
        if ".." in parsed.parts:
            violations.append(
                f"{rule_file} `paths` entry {glob!r} contains `..` — "
                "rule globs must not escape the repo root"
            )
            continue

        prefix = _literal_prefix_segments(glob)
        if is_stowed:
            if prefix:
                violations.append(
                    f"{rule_file} `paths` entry {glob!r} carries a leading literal "
                    "path segment — a stowed rule's globs apply in every stow "
                    "consumer's repo, so every entry must be `**/`-led. A leading "
                    "literal directory assumes some other repo's layout. A bare "
                    "filename or a `.claude/`-anchored literal matches a strict "
                    "subset of its `**/`-led form, which covers the root-level file "
                    "as well as nested ones. Matching a root-level file and no "
                    "nested one has no representable form here."
                )
        else:
            is_fully_literal = bool(prefix) and len(prefix) == len(parsed.parts)
            if is_fully_literal:
                # No wildcard remainder: the glob targets one exact file, so
                # existence (file or directory) is the right check, not
                # is_dir() — a literal single-file paths: entry is valid.
                if not repo_root.joinpath(*prefix).exists():
                    violations.append(
                        f"{rule_file} `paths` entry {glob!r} does not resolve "
                        f"to an existing path under {repo_root}"
                    )
            elif prefix and not repo_root.joinpath(*prefix).is_dir():
                violations.append(
                    f"{rule_file} `paths` entry {glob!r} does not resolve to "
                    f"an existing directory under {repo_root}"
                )

    return violations


_RULE_FILES = _discover_rule_files()
_RULE_IDS = [str(f.relative_to(_REPO_ROOT)) for f, _ in _RULE_FILES]


def test_rule_files_exist():
    """Sanity check the discovery glob itself isn't silently empty."""
    assert _RULE_FILES, (
        f"Expected at least one rule file under {_PROJECT_RULES_DIR} or "
        f"{_STOWED_RULES_DIR}"
    )


@pytest.mark.parametrize("rule_file,is_stowed", _RULE_FILES, ids=_RULE_IDS)
def test_rule_has_parseable_paths_frontmatter(rule_file: Path, is_stowed: bool):
    """Every discovered rule file has a non-empty `paths` list of portable, resolving globs."""
    violations = rule_frontmatter_violations(rule_file, is_stowed=is_stowed)
    assert not violations, "; ".join(violations)


def find_duplicate_paths_sets(
    entries: list[tuple[Path, list[str]]],
) -> dict[frozenset[str], list[Path]]:
    """Group entries by identical `paths` set, returning only groups with
    more than one file.

    Extracted from test_no_two_rule_files_declare_the_same_full_paths_set so
    the duplicate-detection logic can be exercised against a constructed
    fixture, independent of whatever this repo's real rule corpus currently
    contains.
    """
    paths_set_to_files: dict[frozenset[str], list[Path]] = {}
    for rule_file, paths in entries:
        paths_set_to_files.setdefault(frozenset(paths), []).append(rule_file)
    return {
        paths_set: files
        for paths_set, files in paths_set_to_files.items()
        if len(files) > 1
    }


def test_no_two_rule_files_declare_the_same_full_paths_set():
    """No two discovered rule files (project-scope ∪ user-scope) declare the
    identical full `paths` set.

    A single shared glob between two files is not itself a defect — two
    orthogonal rules legitimately co-fire on the same trigger, the same way
    multiple hooks can match one tool call (e.g. `review-pipeline-dispatch.md`
    and `skill-and-agent-self-review.md` both match `SKILL.md`/agent-file
    edits with unrelated content). What this test catches is two files whose
    entire `paths` set is identical — a full redundant copy of a rule with no
    way for a reader to tell which is canonical (e.g. two files both
    declaring `paths: ["**/settings.json"]`).
    `test_rule_has_parseable_paths_frontmatter` checks frontmatter shape
    only — its own docstring disclaims verifying that any glob is
    well-formed or matches a real target — so it provides no coverage of
    this.
    """
    entries: list[tuple[Path, list[str]]] = []
    for rule_file, _is_stowed in _RULE_FILES:
        try:
            frontmatter = parse_frontmatter(rule_file)
        except (yaml.YAMLError, ValueError):
            # Malformed frontmatter is already flagged by
            # test_rule_has_parseable_paths_frontmatter above.
            continue
        paths = frontmatter.get("paths")
        if not isinstance(paths, list) or not all(isinstance(p, str) for p in paths):
            continue
        entries.append((rule_file, paths))

    duplicates = find_duplicate_paths_sets(entries)
    assert not duplicates, "; ".join(
        f"{sorted(paths_set)!r} declared identically by multiple rule files: "
        f"{[str(f.relative_to(_REPO_ROOT)) for f in files]}"
        for paths_set, files in duplicates.items()
    )


@pytest.mark.parametrize(("rule_file", "candidate_path"), _PINNED_RULE_CANDIDATE_CASES)
def test_pinned_rule_globs_match_representative_paths(rule_file: Path, candidate_path: str):
    """Self-consistency check: a pinned rule's `paths` globs (see
    `_PINNED_RULES`), taken together, must fire on every representative path
    the rule targets.

    Matches via `_matches_paths_glob`, not plain `fnmatch`, so a root-level
    candidate is covered the same way Claude Code's real harness covers it
    (provenance: `docs/rules-references.md`). This only catches the
    typo/self-inconsistency class this module's own docstring names (e.g.
    `"cluade/.claude/rules/**"`): a candidate path matched by none of the
    rule's globs signals a broken or dropped pattern. `_matches_paths_glob`
    uses `fnmatch`, whose `*` also matches `/`, so a pass shows a match under
    that approximation, not under the harness's matcher.
    """
    frontmatter = parse_frontmatter(rule_file)
    paths = frontmatter["paths"]
    matched = [pattern for pattern in paths if _matches_paths_glob(candidate_path, pattern)]
    assert matched, (
        f"{candidate_path!r} matched none of {paths!r} — "
        f"typo or dropped pattern in {rule_file.name}'s paths list"
    )


@pytest.mark.parametrize(("rule_file", "expected_paths"), _PINNED_RULE_LIST_CASES)
def test_pinned_rule_paths_list_is_unchanged(rule_file: Path, expected_paths: list[str]):
    """Pins a rule's `paths` list to its exact expected contents, in order.

    An exact-list comparison catches a substitution (a typo'd pattern that
    preserves the count), which no count assertion can. Revisit the rule's
    candidate paths in `_PINNED_RULES` alongside any change to its list.
    """
    frontmatter = parse_frontmatter(rule_file)
    assert frontmatter["paths"] == expected_paths, (
        f"{rule_file.name}'s `paths` list changed — revisit its candidate "
        "paths in _PINNED_RULES alongside this change"
    )


def test_every_stowed_rule_citation_names_a_file_in_the_stowed_rules_dir():
    dangling = sorted(
        f"{markdown_file.relative_to(_REPO_ROOT)} cites {token}"
        for markdown_file in _citing_markdown_files()
        for token in set(
            _dangling_stowed_rule_citations(markdown_file.read_text(), _STOWED_RULE_FILE_NAMES)
        )
    )
    assert not dangling, f"citations naming no file in {_STOWED_RULES_DIR.relative_to(_REPO_ROOT)}: {dangling}"


def test_plan_review_routing_cites_the_approved_plans_rule():
    spawn_bullet_text = _plan_review_comment_discipline_spawn_text(_ROUTING_MD_PATH)
    assert _APPROVED_PLANS_RULE.name in _stowed_rule_citation_tokens(spawn_bullet_text)


class TestMatchesPathsGlob:
    """Unit tests for `_matches_paths_glob()`, independent of any rule file's
    actual `paths` list — the parametrized test above only ever exercises
    the pinned rules' patterns in `_PINNED_RULES`.
    """

    def test_leading_double_star_matches_root_level_candidate(self):
        assert _matches_paths_glob("CLAUDE.md", "**/CLAUDE.md")

    def test_leading_double_star_matches_nested_candidate(self):
        assert _matches_paths_glob("sub/CLAUDE.md", "**/CLAUDE.md")

    def test_leading_double_star_rejects_non_matching_candidate(self):
        assert not _matches_paths_glob("sub/AGENTS.md", "**/CLAUDE.md")

    def test_non_double_star_pattern_matches_its_candidate(self):
        assert _matches_paths_glob("claude/.claude/rules/foo.md", "claude/.claude/rules/*.md")

    def test_non_double_star_pattern_rejects_non_matching_candidate(self):
        assert not _matches_paths_glob("other/foo.md", "claude/.claude/rules/*.md")

    def test_bare_double_star_slash_matches_nothing(self):
        """Pins the current behavior of the degenerate "**/" pattern: it
        matches nothing, via both fnmatch's translation and the
        stripped-empty fallback. No rule uses this shape, so False here is
        accepted rather than treated as a bug.
        """
        assert not _matches_paths_glob("CLAUDE.md", "**/")
        assert not _matches_paths_glob("sub/CLAUDE.md", "**/")


class TestStowedRuleCitations:
    """Controls that call `_stowed_rule_citation_tokens()` and
    `_dangling_stowed_rule_citations()` with seeded text, and for the latter a
    seeded name set, not the live rules directory.
    """

    _SEEDED_FILE_NAMES = frozenset({"approved-plans.md"})

    def test_trailing_sentence_punctuation_is_stripped(self):
        assert _stowed_rule_citation_tokens("See ~/.claude/rules/approved-plans.md.") == [
            "approved-plans.md"
        ]

    def test_bare_directory_mention_yields_no_token(self):
        assert _stowed_rule_citation_tokens("Rules live under `~/.claude/rules/` and apply") == []

    def test_resolving_name_is_not_dangling(self):
        text = "governed by `~/.claude/rules/approved-plans.md` then"
        assert _dangling_stowed_rule_citations(text, self._SEEDED_FILE_NAMES) == []

    def test_underscore_name_is_dangling_whole(self):
        text = "`~/.claude/rules/approved_plans.md`"
        assert _dangling_stowed_rule_citations(text, self._SEEDED_FILE_NAMES) == [
            "approved_plans.md"
        ]

    def test_name_with_bak_appended_is_dangling_whole(self):
        text = "(~/.claude/rules/approved-plans.md.bak)"
        assert _dangling_stowed_rule_citations(text, self._SEEDED_FILE_NAMES) == [
            "approved-plans.md.bak"
        ]

    def test_name_without_md_extension_is_dangling_whole(self):
        text = '"~/.claude/rules/approved-plans", then'
        assert _dangling_stowed_rule_citations(text, self._SEEDED_FILE_NAMES) == [
            "approved-plans"
        ]

    def test_resolving_repo_relative_name_is_not_dangling(self):
        text = "see `claude/.claude/rules/approved-plans.md` for"
        assert _dangling_stowed_rule_citations(text, self._SEEDED_FILE_NAMES) == []

    def test_misspelled_repo_relative_name_is_dangling_whole(self):
        text = "see `claude/.claude/rules/approved_plans.md` for"
        assert _dangling_stowed_rule_citations(text, self._SEEDED_FILE_NAMES) == [
            "approved_plans.md"
        ]

    def test_project_scope_citation_yields_no_token(self):
        assert _stowed_rule_citation_tokens("see `.claude/rules/plan-files.md` for") == []


class TestRuleFrontmatterViolations:
    """Unit tests for rule_frontmatter_violations() — uses tmp_path fixtures.

    The parametrized test above only ever sees this repo's current,
    presumably-well-formed rule files — it has never observed its own
    assertions fail on a broken frontmatter shape. These fixtures prove the
    validation logic actually discriminates good from bad input, independent
    of what the current repo's rule files happen to contain (mirrors
    TestCorpusBudgetFunction in test_validate_skill_structure.py).
    """

    def _write_rule(self, tmp_path: Path, content: str) -> Path:
        rule_file = tmp_path / "rule.md"
        rule_file.write_text(content)
        return rule_file

    def _make_repo_root(
        self, tmp_path: Path, dirs: tuple[str, ...] = (), files: tuple[str, ...] = ()
    ) -> Path:
        """Build a synthetic repo-root tree, isolated from this repo's real layout."""
        root = tmp_path / "repo_root"
        for d in dirs:
            (root / d).mkdir(parents=True, exist_ok=True)
        for f in files:
            target = root / f
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("")
        return root

    def test_well_formed_rule_passes(self, tmp_path):
        f = self._write_rule(tmp_path, '---\npaths:\n  - "**/*.sql"\n---\n\nbody\n')
        assert rule_frontmatter_violations(f, is_stowed=False) == []

    def test_missing_frontmatter_fails(self, tmp_path):
        f = self._write_rule(tmp_path, "# heading, no frontmatter\n")
        violations = rule_frontmatter_violations(f, is_stowed=False)
        assert violations and "no YAML frontmatter" in violations[0]

    def test_unterminated_frontmatter_block_fails(self, tmp_path):
        f = self._write_rule(tmp_path, '---\npaths:\n  - "**/*.sql"\nno closing delimiter\n')
        violations = rule_frontmatter_violations(f, is_stowed=False)
        assert violations and "invalid or unterminated" in violations[0]

    def test_invalid_yaml_fails(self, tmp_path):
        f = self._write_rule(tmp_path, "---\npaths: [unterminated\n---\n\nbody\n")
        violations = rule_frontmatter_violations(f, is_stowed=False)
        assert violations and "invalid or unterminated" in violations[0]

    def test_missing_paths_key_fails(self, tmp_path):
        f = self._write_rule(tmp_path, "---\nother_key: x\n---\n\nbody\n")
        violations = rule_frontmatter_violations(f, is_stowed=False)
        assert violations and "missing a `paths` key" in violations[0]
        assert "move edit-time reference material to `docs/`" in violations[0]

    def test_empty_paths_list_fails(self, tmp_path):
        f = self._write_rule(tmp_path, "---\npaths: []\n---\n\nbody\n")
        violations = rule_frontmatter_violations(f, is_stowed=False)
        assert violations and "non-empty list" in violations[0]

    def test_paths_as_string_fails(self, tmp_path):
        f = self._write_rule(tmp_path, '---\npaths: "**/*.sql"\n---\n\nbody\n')
        violations = rule_frontmatter_violations(f, is_stowed=False)
        assert violations and "non-empty list" in violations[0]

    def test_non_string_path_entry_fails(self, tmp_path):
        f = self._write_rule(tmp_path, "---\npaths:\n  - 42\n---\n\nbody\n")
        violations = rule_frontmatter_violations(f, is_stowed=False)
        assert violations and "non-string entries" in violations[0]

    def test_typo_in_literal_prefix_of_project_rule_fails(self, tmp_path):
        f = self._write_rule(
            tmp_path, '---\npaths:\n  - "cluade/.claude/rules/**"\n---\n\nbody\n'
        )
        repo_root = self._make_repo_root(tmp_path, dirs=("claude/.claude/rules",))
        violations = rule_frontmatter_violations(f, is_stowed=False, repo_root=repo_root)
        assert violations and "does not resolve to an existing directory" in violations[0]

    def test_multiple_paths_entries_surfaces_only_the_failing_entry(self, tmp_path):
        f = self._write_rule(
            tmp_path,
            '---\npaths:\n  - "**/*.sql"\n  - "cluade/.claude/rules/**"\n---\n\nbody\n',
        )
        repo_root = self._make_repo_root(tmp_path, dirs=("claude/.claude/rules",))
        violations = rule_frontmatter_violations(f, is_stowed=False, repo_root=repo_root)
        assert len(violations) == 1
        assert "cluade" in violations[0]

    def test_two_violating_paths_entries_both_surface(self, tmp_path):
        f = self._write_rule(
            tmp_path,
            '---\npaths:\n  - "cluade/.claude/rules/**"\n'
            '  - "kalude/.claude/skills/**"\n---\n\nbody\n',
        )
        repo_root = self._make_repo_root(
            tmp_path, dirs=("claude/.claude/rules", "claude/.claude/skills")
        )
        violations = rule_frontmatter_violations(f, is_stowed=False, repo_root=repo_root)
        assert len(violations) == 2
        assert any("cluade" in v for v in violations)
        assert any("kalude" in v for v in violations)

    def test_portable_forward_looking_glob_in_stowed_rule_passes(self, tmp_path):
        f = self._write_rule(
            tmp_path,
            '---\npaths:\n  - "**/.github/actions/**/action.yml"\n---\n\nbody\n',
        )
        assert rule_frontmatter_violations(f, is_stowed=True) == []

    def test_bare_double_star_led_filename_glob_in_stowed_rule_passes(self, tmp_path):
        # The valid shape for a root-level file: a "**/"-led glob with no
        # literal segment before it.
        f = self._write_rule(tmp_path, '---\npaths:\n  - "**/CLAUDE.md"\n---\n\nbody\n')
        assert rule_frontmatter_violations(f, is_stowed=True) == []

    def test_dotclaude_anchored_double_star_led_glob_in_stowed_rule_passes(self, tmp_path):
        # The valid shape for a ".claude/"-nested file: a "**/"-led glob in
        # front of the ".claude/" anchor.
        f = self._write_rule(
            tmp_path, '---\npaths:\n  - "**/.claude/CLAUDE.md"\n---\n\nbody\n'
        )
        assert rule_frontmatter_violations(f, is_stowed=True) == []

    def test_nonportable_glob_in_stowed_rule_fails(self, tmp_path):
        f = self._write_rule(
            tmp_path, '---\npaths:\n  - "claude/.claude/skills/**"\n---\n\nbody\n'
        )
        violations = rule_frontmatter_violations(f, is_stowed=True)
        assert violations and "must be `**/`-led" in violations[0]

    def test_bare_filename_glob_in_stowed_rule_fails(self, tmp_path):
        # A bare filename with no wildcard anywhere matches a strict subset
        # of its `**/`-led form (`**/CLAUDE.md`), which already covers the
        # root-level file — not exempt from the leading-literal-segment
        # portability check.
        f = self._write_rule(tmp_path, '---\npaths:\n  - "CLAUDE.md"\n---\n\nbody\n')
        violations = rule_frontmatter_violations(f, is_stowed=True)
        assert violations and "must be `**/`-led" in violations[0]

    def test_dotclaude_anchored_literal_glob_in_stowed_rule_fails(self, tmp_path):
        # A ".claude/"-anchored literal matches a strict subset of its
        # `**/`-led form (`**/.claude/CLAUDE.md`) — not exempt, even though
        # ".claude/" itself is a Claude Code convention directory present or
        # absent uniformly across every consumer repo.
        f = self._write_rule(
            tmp_path, '---\npaths:\n  - ".claude/CLAUDE.md"\n---\n\nbody\n'
        )
        violations = rule_frontmatter_violations(f, is_stowed=True)
        assert violations and "must be `**/`-led" in violations[0]

    def test_dotclaude_anchored_deep_literal_glob_in_stowed_rule_fails(self, tmp_path):
        # A 3rd+ literal segment beneath ".claude/" names a specific skill,
        # agent, or rule — exactly as repo-specific as any other literal
        # path, and equally non-portable as the shallower 2-segment
        # ".claude/"-anchored case.
        f = self._write_rule(
            tmp_path,
            '---\npaths:\n  - ".claude/skills/repo-specific-skill/**"\n---\n\nbody\n',
        )
        violations = rule_frontmatter_violations(f, is_stowed=True)
        assert violations and "must be `**/`-led" in violations[0]

    def test_dotclaude_anchored_directory_glob_in_stowed_rule_fails(self, tmp_path):
        # A ".claude/"-anchored literal prefix is still a leading literal
        # segment with a wildcard remainder after it, same as the
        # no-remainder ".claude/CLAUDE.md" case above — it matches a strict
        # subset of its `**/`-led form (`**/.claude/skills/**`).
        f = self._write_rule(
            tmp_path, '---\npaths:\n  - ".claude/skills/**"\n---\n\nbody\n'
        )
        violations = rule_frontmatter_violations(f, is_stowed=True)
        assert violations and "must be `**/`-led" in violations[0]

    def test_dotclaude_anchored_brace_alternation_glob_in_stowed_rule_fails(self, tmp_path):
        # A brace group right after ".claude/" still leaves a 1-segment
        # leading literal prefix (".claude",) — `_literal_prefix_segments`
        # halts its walk at "{", a documented metacharacter — so it matches
        # a strict subset of its `**/`-led form the same as any other
        # `.claude/`-anchored literal.
        f = self._write_rule(
            tmp_path, '---\npaths:\n  - ".claude/{skills,agents}/**"\n---\n\nbody\n'
        )
        violations = rule_frontmatter_violations(f, is_stowed=True)
        assert violations and "must be `**/`-led" in violations[0]

    def test_multisegment_literal_glob_in_stowed_rule_fails(self, tmp_path):
        # A fully literal, multi-segment path with no wildcard remainder
        # anywhere and not ".claude/"-anchored — distinct from
        # test_nonportable_glob_in_stowed_rule_fails above, which carries a
        # wildcard remainder after its literal segments.
        f = self._write_rule(
            tmp_path, '---\npaths:\n  - "claude/.claude/skills/tests"\n---\n\nbody\n'
        )
        violations = rule_frontmatter_violations(f, is_stowed=True)
        assert violations and "must be `**/`-led" in violations[0]

    def test_fully_literal_single_file_glob_in_project_rule_passes(self, tmp_path):
        # No wildcard anywhere: the glob targets one exact file. Requiring
        # it to resolve to a directory (the wildcard-bearing branch's rule)
        # would wrongly reject a legitimate single-file paths: entry.
        f = self._write_rule(
            tmp_path, '---\npaths:\n  - "docs/notes.md"\n---\n\nbody\n'
        )
        repo_root = self._make_repo_root(tmp_path, files=("docs/notes.md",))
        assert rule_frontmatter_violations(f, is_stowed=False, repo_root=repo_root) == []

    def test_fully_literal_nonexistent_file_glob_in_project_rule_fails(self, tmp_path):
        # No wildcard, but the target doesn't exist — still a typo, just
        # without a wildcard remainder to trigger the directory-resolution
        # branch. The fully-literal carve-out must check existence, not
        # skip validation entirely.
        f = self._write_rule(
            tmp_path, '---\npaths:\n  - "docs/cluade-notes.md"\n---\n\nbody\n'
        )
        repo_root = self._make_repo_root(tmp_path, dirs=("docs",))
        violations = rule_frontmatter_violations(f, is_stowed=False, repo_root=repo_root)
        assert violations and "does not resolve to an existing path" in violations[0]

    def test_typo_in_third_segment_of_project_rule_fails(self, tmp_path):
        f = self._write_rule(
            tmp_path, '---\npaths:\n  - "claude/.claude/skils/**"\n---\n\nbody\n'
        )
        repo_root = self._make_repo_root(tmp_path, dirs=("claude/.claude",))
        violations = rule_frontmatter_violations(f, is_stowed=False, repo_root=repo_root)
        assert violations and "does not resolve to an existing directory" in violations[0]

    def test_question_mark_wildcard_terminates_literal_prefix_in_project_rule_passes(
        self, tmp_path
    ):
        f = self._write_rule(tmp_path, '---\npaths:\n  - "docs/re?dme.md/**"\n---\n\nbody\n')
        repo_root = self._make_repo_root(tmp_path, dirs=("docs",))
        assert rule_frontmatter_violations(f, is_stowed=False, repo_root=repo_root) == []

    def test_absolute_path_glob_in_project_rule_fails(self, tmp_path):
        f = self._write_rule(
            tmp_path, '---\npaths:\n  - "/opt/checkout/claude/**"\n---\n\nbody\n'
        )
        violations = rule_frontmatter_violations(f, is_stowed=False)
        assert violations and "absolute path" in violations[0]

    def test_absolute_path_glob_in_stowed_rule_fails(self, tmp_path):
        f = self._write_rule(
            tmp_path, '---\npaths:\n  - "/opt/checkout/claude/**"\n---\n\nbody\n'
        )
        violations = rule_frontmatter_violations(f, is_stowed=True)
        assert violations and "absolute path" in violations[0]

    def test_empty_string_path_entry_fails(self, tmp_path):
        f = self._write_rule(tmp_path, '---\npaths:\n  - ""\n---\n\nbody\n')
        violations = rule_frontmatter_violations(f, is_stowed=False)
        assert violations and "empty or whitespace-only" in violations[0]

    def test_whitespace_only_path_entry_fails(self, tmp_path):
        f = self._write_rule(tmp_path, '---\npaths:\n  - "   "\n---\n\nbody\n')
        violations = rule_frontmatter_violations(f, is_stowed=True)
        assert violations and "empty or whitespace-only" in violations[0]

    def test_post_wildcard_dotdot_escape_in_project_rule_fails(self, tmp_path):
        f = self._write_rule(
            tmp_path, '---\npaths:\n  - "docs/**/../secret/**"\n---\n\nbody\n'
        )
        violations = rule_frontmatter_violations(f, is_stowed=False)
        assert violations and "must not escape the repo root" in violations[0]

    def test_post_wildcard_dotdot_escape_in_stowed_rule_fails(self, tmp_path):
        f = self._write_rule(
            tmp_path, '---\npaths:\n  - "**/../../secrets/**"\n---\n\nbody\n'
        )
        violations = rule_frontmatter_violations(f, is_stowed=True)
        assert violations and "must not escape the repo root" in violations[0]

    def test_literal_prefix_resolving_to_file_not_directory_fails(self, tmp_path):
        f = self._write_rule(
            tmp_path, '---\npaths:\n  - "docs/rules-references.md/**"\n---\n\nbody\n'
        )
        repo_root = self._make_repo_root(tmp_path, files=("docs/rules-references.md",))
        violations = rule_frontmatter_violations(f, is_stowed=False, repo_root=repo_root)
        assert violations and "does not resolve to an existing directory" in violations[0]

    def test_relative_escape_prefix_in_project_rule_fails(self, tmp_path):
        f = self._write_rule(tmp_path, '---\npaths:\n  - "../claude/**"\n---\n\nbody\n')
        violations = rule_frontmatter_violations(f, is_stowed=False)
        assert violations and "must not escape the repo root" in violations[0]

    def test_brace_expansion_treated_as_metacharacter_in_project_rule_passes(self, tmp_path):
        f = self._write_rule(
            tmp_path, '---\npaths:\n  - "claude/{skills,agents}/**"\n---\n\nbody\n'
        )
        repo_root = self._make_repo_root(tmp_path, dirs=("claude",))
        assert rule_frontmatter_violations(f, is_stowed=False, repo_root=repo_root) == []

    def test_brace_segment_before_wildcard_in_project_rule_passes(self, tmp_path):
        # The brace segment precedes "**", so `_literal_prefix_segments()` must
        # actually inspect it to know where the literal run stops — a glob like
        # "**/*.{yml,yaml}" would halt at the leading "**" first and never reach it.
        f = self._write_rule(tmp_path, '---\npaths:\n  - "docs/{en,es}/**"\n---\n\nbody\n')
        repo_root = self._make_repo_root(tmp_path, dirs=("docs",))
        assert rule_frontmatter_violations(f, is_stowed=False, repo_root=repo_root) == []


class TestFindDuplicatePathsSets:
    """Unit tests for find_duplicate_paths_sets() — uses tmp_path fixtures.

    test_no_two_rule_files_declare_the_same_full_paths_set only ever sees
    this repo's current, presumably-duplicate-free rule files — it has never
    observed its own assertions fail on a constructed duplicate. These
    fixtures prove the grouping logic actually discriminates a duplicate
    `paths` set from a partial overlap, independent of what the current
    repo's rule files happen to contain (mirrors TestRuleFrontmatterViolations
    above).
    """

    def test_identical_paths_lists_are_flagged_as_duplicate(self, tmp_path):
        file_a = tmp_path / "a.md"
        file_b = tmp_path / "b.md"
        duplicates = find_duplicate_paths_sets(
            [(file_a, ["**/*.sql"]), (file_b, ["**/*.sql"])]
        )
        assert duplicates == {frozenset(["**/*.sql"]): [file_a, file_b]}

    def test_partial_overlap_paths_lists_are_not_flagged(self, tmp_path):
        file_a = tmp_path / "a.md"
        file_b = tmp_path / "b.md"
        duplicates = find_duplicate_paths_sets(
            [(file_a, ["**/*.sql", "**/*.py"]), (file_b, ["**/*.sql"])]
        )
        assert duplicates == {}

    def test_paths_lists_in_different_order_are_still_flagged_as_duplicate(self, tmp_path):
        file_a = tmp_path / "a.md"
        file_b = tmp_path / "b.md"
        duplicates = find_duplicate_paths_sets(
            [(file_a, ["**/*.sql", "**/*.py"]), (file_b, ["**/*.py", "**/*.sql"])]
        )
        assert duplicates == {frozenset(["**/*.sql", "**/*.py"]): [file_a, file_b]}
