"""A skill's parts are gated, named for the gate to see, and reached through a round-order index in the SKILL.md."""
from __future__ import annotations

import re
from pathlib import Path

import pytest
import skill_part_probe_records as probe
from _skill_md_helpers import (
    _all_skill_md_files,
    _all_skill_md_paths,
    _all_skill_runtime_files,
    _all_skill_runtime_paths,
    _blank_frontmatter,
    _closed_fence_line_indices,
    _extract_citations,
    _extract_scope_anchor_region,
    _owning_skill_name,
    _point_skill_roots_at,
    _resolve_citation_target,
    _write_skill_files,
)

# pyproject.toml's pythonpath also puts claude/.claude/tests on the import
# path, where these shared test helpers live.
from helpers import (
    CODE_REVIEW_PART_NAMES,
    CODE_REVIEW_PARTS_DIR,
    GATED_SKILL_NAME,
    HOOKS_DIR,
    REPO_ROOT,
    SKILL_PART_GATED_COMMAND,
    SKILL_PART_STEM_PATTERN,
    SKILLS_DIR,
    heading_texts,
    link_shipped_skills,
    normalize_heading,
    run_hook_reason,
)

_PART_FILE_NAME_RE = re.compile(rf"{SKILL_PART_STEM_PATTERN}\.md")
# macOS Finder metadata, not a part.
_IGNORED_FILE_NAMES = frozenset({".DS_Store"})
_INDEX_ANCHOR = "ROUND_ORDER_INDEX"
_INDEX_START = f"<!-- {_INDEX_ANCHOR} start -->"


def _level_two_headings(markdown_text: str) -> list[str]:
    lines = _blank_frontmatter(markdown_text).split("\n")
    fenced_lines = _closed_fence_line_indices(lines)
    return [
        normalize_heading(line)
        for index, line in enumerate(lines)
        if index not in fenced_lines and line.startswith("## ")
    ]


def _headings_the_index_must_name(spine: Path) -> list[tuple[Path, str]]:
    spine_text = spine.read_text()
    parts_section = _level_two_headings(spine_text.split(_INDEX_START)[0])[-1:]
    required = [(spine, heading) for heading in _level_two_headings(spine_text) if heading not in parts_section]
    for part in sorted(spine.parent.glob("parts/*.md")):
        part_text = part.read_text()
        first_line = normalize_heading(part_text.partition("\n")[0])
        required += [(part, heading) for heading in dict.fromkeys([first_line, *_level_two_headings(part_text)])]
    return required


def _index_violations(spine: Path, skill_md_files: list[Path], repo_root: Path) -> list[str]:
    relative_spine = spine.relative_to(repo_root)
    try:
        index = _extract_scope_anchor_region(spine, _INDEX_ANCHOR)
    except ValueError as error:
        return [f"{relative_spine}: no readable round-order index: {error}"]
    violations: list[str] = []
    named: set[tuple[Path, str]] = set()
    for entry in filter(str.strip, index.split("\n")):
        citations = [citation for citation in _extract_citations(entry) if citation.target is not None]
        if len(citations) != 1:
            violations.append(f"{relative_spine}: index line is not one `target` § \"Heading\" citation: {entry!r}")
            continue
        resolved = _resolve_citation_target(
            citations[0].target, citing_file=spine, repo_root=repo_root, skill_md_files=lambda: skill_md_files
        )
        heading = normalize_heading(citations[0].heading)
        if resolved is None or heading not in heading_texts(resolved.read_text()):
            violations.append(f"{relative_spine}: index entry resolves to no heading: {entry!r}")
            continue
        named.add((resolved, heading))
    violations += [
        f"{relative_spine}: no index entry names {path.relative_to(repo_root)} § \"{heading}\""
        for path, heading in _headings_the_index_must_name(spine)
        if (path, heading) not in named
    ]
    return violations


def _manifest_violations(skill_md_files: list[Path], *, repo_root: Path) -> list[str]:
    violations: list[str] = []
    gated_skill_dir = repo_root / "claude-skills" / "skills" / GATED_SKILL_NAME
    for spine in skill_md_files:
        parts_dir = spine.parent / "parts"
        if not parts_dir.is_dir():
            continue
        if spine.parent != gated_skill_dir:
            violations.append(
                f"{parts_dir.relative_to(repo_root)}: require-skill-part-read.sh gates only "
                f"{gated_skill_dir.relative_to(repo_root)}/parts, so no gate requires a Read of these"
            )
        violations += [
            f"{path.relative_to(repo_root)}: not a `<NAME>.md` directly under parts/, so the gate does not require it"
            for path in sorted(parts_dir.rglob("*"))
            if path.is_file()
            and path.name not in _IGNORED_FILE_NAMES
            and (path.parent != parts_dir or not _PART_FILE_NAME_RE.fullmatch(path.name))
        ]
        violations += _index_violations(spine, skill_md_files, repo_root)
    return violations


def test_every_skill_with_parts_is_gated_well_named_and_indexed() -> None:
    violations = _manifest_violations(_all_skill_md_files(), repo_root=REPO_ROOT)

    assert not violations, "\n" + "\n".join(f"  {violation}" for violation in violations)


# ------------------------------------------------------------------ #
# Seeded violations, in a temp tree                                   #
# ------------------------------------------------------------------ #

_STOWED_GATED_SKILL = f"claude-skills/skills/{GATED_SKILL_NAME}"

_INDEXED_SPINE = f"""## Kept step

## Parts

{_INDEX_START}
- `{GATED_SKILL_NAME}/SKILL.md` § "Kept step"
- `{GATED_SKILL_NAME}/parts/ALPHA.md` § "Alpha"
- `{GATED_SKILL_NAME}/parts/ALPHA.md` § "Alpha step"
<!-- {_INDEX_ANCHOR} end -->
"""
_PART_BODY = "# Alpha\n\n## Alpha step\n"


def _conforming_files(skill_dir: str = _STOWED_GATED_SKILL) -> dict[str, str]:
    return {f"{skill_dir}/SKILL.md": _INDEXED_SPINE, f"{skill_dir}/parts/ALPHA.md": _PART_BODY}


def _write_tree(root: Path, files: dict[str, str]) -> list[Path]:
    _write_skill_files(root, files)
    return [root / relative_path for relative_path in files if relative_path.endswith("/SKILL.md")]


def test_a_conforming_tree_has_no_violation(tmp_path: Path) -> None:
    skill_md_files = _write_tree(tmp_path, {**_conforming_files(), f"{_STOWED_GATED_SKILL}/parts/.DS_Store": ""})

    assert _manifest_violations(skill_md_files, repo_root=tmp_path) == []


@pytest.mark.parametrize(
    "skill_dir",
    ["claude-skills/skills/other-skill", f"plugins/placeholder-plugin/skills/{GATED_SKILL_NAME}"],
    ids=["stowed-root", "plugin-root"],
)
def test_parts_under_an_ungated_skill_are_a_violation(tmp_path: Path, skill_dir: str) -> None:
    skill_md_files = _write_tree(tmp_path, _conforming_files(skill_dir))

    violations = _manifest_violations(skill_md_files, repo_root=tmp_path)

    assert any(f"{skill_dir}/parts: require-skill-part-read.sh" in violation for violation in violations), violations


@pytest.mark.parametrize(
    "misnamed", ["parts/notes.md", "parts/ALPHA.txt", "parts/sub/BETA.md"], ids=["lowercase", "suffix", "nested"]
)
def test_a_part_the_gate_would_not_require_is_a_violation(tmp_path: Path, misnamed: str) -> None:
    misnamed_path = f"{_STOWED_GATED_SKILL}/{misnamed}"
    skill_md_files = _write_tree(tmp_path, {**_conforming_files(), misnamed_path: "# Misnamed\n"})

    violations = _manifest_violations(skill_md_files, repo_root=tmp_path)

    assert any(violation.startswith(f"{misnamed_path}:") for violation in violations), violations


@pytest.mark.parametrize("part_name", ["ABACUS", "BETA"], ids=["sorts-before-alpha", "sorts-after-alpha"])
def test_an_unindexed_heading_in_a_second_part_is_a_violation(tmp_path: Path, part_name: str) -> None:
    second_part_path = f"{_STOWED_GATED_SKILL}/parts/{part_name}.md"
    skill_md_files = _write_tree(tmp_path, {**_conforming_files(), second_part_path: "# Unindexed title\n"})

    violations = _manifest_violations(skill_md_files, repo_root=tmp_path)

    assert any(f'parts/{part_name}.md § "Unindexed title"' in violation for violation in violations), violations


@pytest.mark.parametrize(
    ("path_suffix", "old", "new", "expected"),
    [
        ("SKILL.md", '§ "Alpha step"', '§ "Absent step"', "resolves to no heading"),
        ("SKILL.md", "parts/ALPHA.md` § \"Alpha\"", "parts/GONE.md` § \"Alpha\"", "resolves to no heading"),
        ("SKILL.md", f'- `{GATED_SKILL_NAME}/SKILL.md` § "Kept step"', "- the kept step", "is not one"),
        ("SKILL.md", "## Parts", "## Unindexed step\n\n## Parts", '§ "Unindexed step"'),
        (
            "SKILL.md",
            f"<!-- {_INDEX_ANCHOR} end -->\n",
            f"<!-- {_INDEX_ANCHOR} end -->\n\n## Later step\n",
            '§ "Later step"',
        ),
        ("parts/ALPHA.md", "## Alpha step\n", "## Alpha step\n\n## Unindexed step\n", '§ "Unindexed step"'),
        ("parts/ALPHA.md", "# Alpha\n", "# Unindexed title\n", '§ "Unindexed title"'),
        ("parts/ALPHA.md", _PART_BODY, "Prose only.\n", 'parts/ALPHA.md § "Prose only."'),
        ("SKILL.md", _INDEX_START, "", "no readable round-order index"),
    ],
    ids=[
        "dangling-heading",
        "dangling-file",
        "entry-without-citation",
        "unindexed-spine-heading",
        "unindexed-spine-heading-after-index",
        "unindexed-part-heading",
        "unindexed-part-first-heading",
        "part-without-heading",
        "no-index",
    ],
)
def test_an_index_that_does_not_match_the_headings_is_a_violation(
    tmp_path: Path, path_suffix: str, old: str, new: str, expected: str
) -> None:
    files = _conforming_files()
    seeded_path = f"{_STOWED_GATED_SKILL}/{path_suffix}"
    assert old in files[seeded_path]
    files[seeded_path] = files[seeded_path].replace(old, new)
    skill_md_files = _write_tree(tmp_path, files)

    violations = _manifest_violations(skill_md_files, repo_root=tmp_path)

    assert any(expected in violation for violation in violations), violations


# ------------------------------------------------------------------ #
# The runtime corpus helpers                                          #
# ------------------------------------------------------------------ #


@pytest.mark.parametrize(
    ("runtime_variant", "skill_md_only"),
    [(_all_skill_runtime_files, _all_skill_md_files), (_all_skill_runtime_paths, _all_skill_md_paths)],
    ids=["files", "paths"],
)
def test_a_runtime_variant_adds_only_parts_to_its_skill_md_list(runtime_variant, skill_md_only) -> None:
    assert [path for path in runtime_variant() if path.parent.name != "parts"] == skill_md_only()


def test_each_runtime_variant_takes_in_single_level_parts(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    skill_dirs = ("claude-skills/skills/stowed", ".claude/skills/project", "plugins/placeholder/skills/plugin")
    _write_skill_files(
        tmp_path,
        {
            f"{skill_dir}/{name}": "# Heading\n"
            for skill_dir in skill_dirs
            for name in ("SKILL.md", "parts/ALPHA.md", "parts/sub/DEEP.md")
        },
    )
    _point_skill_roots_at(monkeypatch, tmp_path)

    def listed(paths: list[Path]) -> set[str]:
        return {str(path.relative_to(tmp_path)) for path in paths}

    stowed, _, plugin = skill_dirs
    assert listed(_all_skill_runtime_files()) == {
        f"{skill_dir}/{name}" for skill_dir in skill_dirs for name in ("SKILL.md", "parts/ALPHA.md")
    }
    assert listed(_all_skill_runtime_paths()) == {
        f"{skill_dir}/{name}" for skill_dir in (stowed, plugin) for name in ("SKILL.md", "parts/ALPHA.md")
    }


@pytest.mark.parametrize(
    "runtime_path", ["skills/owner/SKILL.md", "skills/owner/parts/ALPHA.md"], ids=["skill-md", "part"]
)
def test_the_owning_skill_of_a_runtime_file_is_its_skill_directory(runtime_path: str) -> None:
    assert _owning_skill_name(Path(runtime_path)) == "owner"


# ------------------------------------------------------------------ #
# The shipped code-review parts                                       #
# ------------------------------------------------------------------ #



def test_code_review_ships_exactly_the_literal_part_names() -> None:
    shipped = {path.name for path in CODE_REVIEW_PARTS_DIR.iterdir()} - _IGNORED_FILE_NAMES

    assert sorted(shipped) == sorted(CODE_REVIEW_PART_NAMES)


@pytest.mark.parametrize(
    "runtime_variant", [_all_skill_runtime_files, _all_skill_runtime_paths], ids=["files", "paths"]
)
def test_each_runtime_variant_takes_in_the_shipped_parts(runtime_variant) -> None:
    listed = [path.name for path in runtime_variant() if path.parent == CODE_REVIEW_PARTS_DIR]

    assert listed == sorted(CODE_REVIEW_PART_NAMES)


@pytest.mark.parametrize(
    ("earlier_label", "later_label"),
    [
        ("Test each DEFER against the closed list, then challenge", "Append each disposition to the ledger"),
        ("Append each disposition to the ledger", "Dispatch the fixes"),
        ("Append each disposition to the ledger", "Persist review findings"),
        ("Log the CONSULT row", "Retry the denied spawn"),
    ],
    ids=[
        "defer-challenge-before-ledger",
        "ledger-before-fix-dispatch",
        "ledger-before-persistence",
        "consult-row-before-retry",
    ],
)
def test_the_round_order_index_keeps_each_pair_in_order(earlier_label: str, later_label: str) -> None:
    index = _extract_scope_anchor_region(SKILLS_DIR / GATED_SKILL_NAME / "SKILL.md", _INDEX_ANCHOR)
    labels = [line.partition(":")[0].removeprefix("- ") for line in index.split("\n") if line.strip()]

    assert labels.index(earlier_label) < labels.index(later_label)


def test_the_gate_denies_a_closing_marker_write_against_the_shipped_parts(tmp_path: Path) -> None:
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    link_shipped_skills(config_dir)

    reason = run_hook_reason(
        HOOKS_DIR / "require-skill-part-read.sh",
        probe.claude_bash_payload(SKILL_PART_GATED_COMMAND),
        home=tmp_path,
        extra_env={"CLAUDE_CONFIG_DIR": str(config_dir)},
    )

    assert reason is not None
    assert str(config_dir / "skills" / GATED_SKILL_NAME / "parts") in reason
