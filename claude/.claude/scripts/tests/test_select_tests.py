"""Tests for select-tests.py.

Tests here follow test-conventions' "narrowest double that covers the
test's intent." select_pytest_targets is tested against synthetic
changed-path lists (no real git calls) since the rule-table mapping doesn't
need git. compute_changed_paths is tested against throwaway git fixture
repos (via conftest's _init_repo/_commit/_make_repo_with_remote) since the
real merge-base/dirty-tree plumbing can't be faked without losing the thing
under test.
"""
from __future__ import annotations

import ast
import functools
import importlib.util
import json
import os
import re
import shlex
import signal
import subprocess
import sys
import threading
from datetime import datetime
from pathlib import Path
from typing import NamedTuple

import code_file_size
import pytest
from _timing_split import (
    PARALLEL_PASS,
    SATURATES_CPU_MARKER,
    SERIAL_PASS,
    PytestPass,
    TimingMarkScan,
    plan_passes,
)
from helpers import ci_test_slice_job
from pytest import ExitCode

from .conftest import _commit, _init_repo, _make_repo_with_remote

_SCRIPT = Path(__file__).parent.parent / "select-tests.py"
_spec = importlib.util.spec_from_file_location("select_tests", _SCRIPT)
_mod = importlib.util.module_from_spec(_spec)
sys.path.insert(0, str(_SCRIPT.parent))
_spec.loader.exec_module(_mod)

# Anchors the path-fidelity and glob-expansion tests to this actual
# checkout's root, via the module's own repo-root resolution (dogfooding
# the production code path rather than hand-deriving a parents[N] guess).
_REPO_ROOT = _mod.resolve_repo_root(cwd=Path(__file__).parent)

# The five path constants claude/.claude/tests/helpers.py exports, seeding
# the resolver's environment for names imported rather than assigned in the
# scanned file itself. No AGENTS_DIR here: test_agent_roster.py defines its
# own from CLAUDE_DIR, which the in-file environment already resolves.
_SEED_REPO_PATHS: dict[str, str] = {
    "REPO_ROOT": "",
    "CLAUDE_DIR": "claude/.claude",
    "HOOKS_DIR": "claude/.claude/hooks",
    "SKILLS_DIR": "claude-skills/skills",
    "SCRIPTS_DIR": "claude/.claude/scripts",
}


def _pop_segments(prefix: str | None, count: int) -> str | None:
    """Drops `count` trailing segments from a repo-relative prefix string.

    Mirrors pathlib.Path's own arithmetic: `.parent` pops one segment, and
    `.parents[N]` pops N+1 (`Path("a/b/c").parents[0] == Path("a/b/c").parent`).
    Popping past the repo root -- the prefix has fewer segments than `count`
    -- is unresolvable, not a negative-length result.
    """
    if prefix is None:
        return None
    segments = prefix.split("/") if prefix else []
    if count > len(segments):
        return None
    return "/".join(segments[: len(segments) - count])


def _resolve_repo_path_expr(
    node: ast.expr, *, env: dict[str, str | None], test_file_relpath: str,
) -> str | None:
    """Resolves one AST expression to a repo-relative prefix string.
    Any shape not explicitly handled below is unresolvable by design:
    - a bare string `Constant`
    - a `BoolOp`
    - a call that is neither `Path(__file__)` nor `.resolve()`
    - a `ListComp`
    - a `List` of glob results
    All fall through to the final `return None`.
    """
    if isinstance(node, ast.Call):
        if (
            isinstance(node.func, ast.Name) and node.func.id == "Path"
            and len(node.args) == 1 and not node.keywords
            and isinstance(node.args[0], ast.Name) and node.args[0].id == "__file__"
        ):
            return test_file_relpath
        if (
            isinstance(node.func, ast.Attribute) and node.func.attr == "resolve"
            and not node.args and not node.keywords
        ):
            return _resolve_repo_path_expr(node.func.value, env=env, test_file_relpath=test_file_relpath)
        return None
    if isinstance(node, ast.Attribute) and node.attr == "parent":
        base = _resolve_repo_path_expr(node.value, env=env, test_file_relpath=test_file_relpath)
        return _pop_segments(base, 1)
    if isinstance(node, ast.Subscript):
        subscripted = node.value
        if isinstance(subscripted, ast.Attribute) and subscripted.attr == "parents":
            index_node = node.slice
            if isinstance(index_node, ast.Constant) and isinstance(index_node.value, int):
                base = _resolve_repo_path_expr(
                    subscripted.value, env=env, test_file_relpath=test_file_relpath,
                )
                return _pop_segments(base, index_node.value + 1)
        return None
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
        base = _resolve_repo_path_expr(node.left, env=env, test_file_relpath=test_file_relpath)
        if base is None or not (isinstance(node.right, ast.Constant) and isinstance(node.right.value, str)):
            return None
        return "/".join(part for part in (base, node.right.value) if part)
    if isinstance(node, ast.Name):
        return env.get(node.id)
    return None


def _resolve_module_level_repo_paths(source: str, *, test_file_relpath: str) -> dict[str, str]:
    return _resolve_module_level_repo_paths_in_tree(ast.parse(source), test_file_relpath=test_file_relpath)


def _resolve_module_level_repo_paths_in_tree(tree: ast.Module, *, test_file_relpath: str) -> dict[str, str]:
    """Maps each module-level, single-`Name`-target assignment in `tree`
    to the repo-relative prefix string it resolves to, walking `tree.body`
    in source order and never descending into a FunctionDef, ClassDef, or
    If. A name rebound to an unresolvable expression shadows any seed of
    the same name in the returned environment, rather than falling back to
    the seed.
    """
    env: dict[str, str | None] = dict(_SEED_REPO_PATHS)
    resolved: dict[str, str] = {}
    for node in tree.body:
        if not isinstance(node, ast.Assign) or len(node.targets) != 1:
            continue
        target = node.targets[0]
        if not isinstance(target, ast.Name):
            continue
        value = _resolve_repo_path_expr(node.value, env=env, test_file_relpath=test_file_relpath)
        env[target.id] = value
        if value is None:
            resolved.pop(target.id, None)
        else:
            resolved[target.id] = value
    return resolved


_TEST_TREE_DIRECTORY_GLOBS = (
    "claude/.claude/hooks/tests",
    "claude/.claude/scripts/tests",
    "claude-skills/skills/tests",
    "claude-skills/skills/*/tests",
    "claude/.claude/tests",
    "plugins/*/tests",
)


def _test_corpus(repo_root: Path) -> list[str]:
    """Repo-relative paths of every test_*.py file the completeness scanner
    parses: claude/.claude/hooks/tests/, claude/.claude/scripts/tests/,
    claude-skills/skills/tests/, claude-skills/skills/*/tests/ (nested
    per-skill test trees), claude/.claude/tests/, and plugins/*/tests/."""
    corpus = [
        str(path.relative_to(repo_root))
        for directory_glob in _TEST_TREE_DIRECTORY_GLOBS
        for path in repo_root.glob(f"{directory_glob}/test_*.py")
    ]
    return sorted(corpus)


def _test_tree_modules(repo_root: Path) -> list[str]:
    """Repo-relative paths of every .py file directly under the test trees
    _test_corpus() scans, helper and conftest modules included."""
    modules = [
        str(path.relative_to(repo_root))
        for directory_glob in _TEST_TREE_DIRECTORY_GLOBS
        for path in repo_root.glob(f"{directory_glob}/*.py")
    ]
    return sorted(modules)


def _selection_covers(target_paths: tuple[str, ...], path: str) -> bool:
    return any(
        _mod._is_under(path, target) or path in _mod._expand_target(target, repo_root=_REPO_ROOT)
        for target in target_paths
    )


def _importers_outside_selection(importers: set[str], target_paths: tuple[str, ...]) -> list[str]:
    return sorted(importer for importer in importers if not _selection_covers(target_paths, importer))


def _imported_module_basenames(source: str) -> set[str]:
    return _imported_module_basenames_in_tree(ast.parse(source))


def _imported_module_basenames_in_tree(tree: ast.Module) -> set[str]:
    """The last dotted segment of every module and imported name in `tree`'s
    import statements. A mention in a comment or string does not count."""
    basenames: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            basenames.update(alias.name.rsplit(".", 1)[-1] for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                basenames.add(node.module.rsplit(".", 1)[-1])
            basenames.update(alias.name for alias in node.names)
    return basenames


@functools.cache
def _corpus_imported_module_basenames() -> dict[str, frozenset[str]]:
    return {
        relpath: frozenset(_imported_module_basenames((_REPO_ROOT / relpath).read_text()))
        for relpath in _test_corpus(_REPO_ROOT)
    }


def _skill_structure_validator_importers(sources: dict[str, str]) -> set[str]:
    """The keys of `sources` that import the skill-structure validator, plus
    those that import the module of a key that does. The scan follows one hop."""
    # Gaps:
    # - evals/ is unscanned.
    # - Non-test helper modules are unscanned.
    # - importlib loads are unseen.
    # - Subprocess reach via require-skill-review.sh is unseen.
    validator_basename = Path(_mod.SKILL_STRUCTURE_VALIDATOR_MODULE).stem
    basenames_by_source = {name: _imported_module_basenames(source) for name, source in sources.items()}
    direct_importers = {name for name, basenames in basenames_by_source.items() if validator_basename in basenames}
    direct_importer_modules = {Path(name).stem for name in direct_importers}
    transitive_importers = {
        name for name, basenames in basenames_by_source.items() if basenames & direct_importer_modules
    }
    return direct_importers | transitive_importers


_DOCS_PATH_LITERAL = re.compile(r"^(\./|/)?docs(/|\Z)")
_REPO_ROOT_ENUMERATING_CALLS = frozenset({"rglob", "glob", "iterdir", "walk"})


def _function_definitions_named(source: str, function_name: str) -> list[ast.FunctionDef | ast.AsyncFunctionDef]:
    return [
        node for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) and node.name == function_name
    ]


def _prose_and_needle_node_ids(tree: ast.Module) -> set[int]:
    """The ids of the nodes whose docs/ literals are never a read: a docstring,
    and the left operand of a comparison made only of `in` and `not in`, which
    searches for the literal in other text instead of opening it."""
    ignored: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef):
            opening_statement = node.body[0] if node.body else None
            if (
                isinstance(opening_statement, ast.Expr)
                and isinstance(opening_statement.value, ast.Constant)
                and isinstance(opening_statement.value.value, str)
            ):
                ignored.add(id(opening_statement.value))
        elif isinstance(node, ast.Compare) and all(isinstance(op, ast.In | ast.NotIn) for op in node.ops):
            ignored.update(id(operand_node) for operand_node in ast.walk(node.left))
    return ignored


def _docs_read_signals(
    root: ast.AST, *, ignored_node_ids: set[int], repo_root_names: set[str],
) -> list[tuple[int, str]]:
    signals: list[tuple[int, str]] = []
    for node in ast.walk(root):
        if id(node) in ignored_node_ids:
            continue
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and _DOCS_PATH_LITERAL.match(node.value):
            signals.append((node.lineno, f"docs/ path literal {node.value!r}"))
        elif (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr in _REPO_ROOT_ENUMERATING_CALLS
        ):
            # `os.walk(REPO_ROOT)` passes the root as its first argument, not as the receiver.
            enumerated = [node.func.value, *(node.args[:1] if node.func.attr == "walk" else [])]
            signals.extend(
                (node.lineno, f"repo-root enumeration {enumerated_node.id}.{node.func.attr}()")
                for enumerated_node in enumerated
                if isinstance(enumerated_node, ast.Name) and enumerated_node.id in repo_root_names
            )
    return signals


def _top_level_definitions(tree: ast.Module) -> dict[str, list[ast.stmt]]:
    definitions: dict[str, list[ast.stmt]] = {}
    for statement in tree.body:
        if isinstance(statement, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            defined_names = [statement.name]
        elif isinstance(statement, ast.Assign):
            defined_names = [
                node.id for target in statement.targets for node in ast.walk(target)
                if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store)
            ]
        elif isinstance(statement, ast.AnnAssign) and isinstance(statement.target, ast.Name):
            defined_names = [statement.target.id]
        else:
            continue
        for defined_name in defined_names:
            definitions.setdefault(defined_name, []).append(statement)
    return definitions


def _referenced_names(root: ast.AST) -> list[tuple[int, str]]:
    references: list[tuple[int, str]] = []
    for node in ast.walk(root):
        if isinstance(node, ast.Name):
            references.append((node.lineno, node.id))
        elif isinstance(node, ast.Attribute):
            references.append((node.lineno, node.attr))
        elif isinstance(node, ast.ImportFrom):
            references.extend((node.lineno, alias.name) for alias in node.names)
    return references


class _DocsReadSummary(NamedTuple):
    """What `_docs_reading_modules` keeps of one module once its tree is dropped,
    so the scan holds one tree at a time."""

    imported_basenames: set[str]
    first_signal: tuple[int, str] | None
    first_line_by_referenced_name: dict[str, int]
    referenced_names_by_definition: dict[str, set[str]]
    docs_carrying_names: set[str]


def _docs_read_summary(key: str, source: str) -> _DocsReadSummary:
    tree = ast.parse(source)
    signal_scan_arguments = {
        "ignored_node_ids": _prose_and_needle_node_ids(tree),
        "repo_root_names": {
            "REPO_ROOT",
            *(name for name, prefix in _resolve_module_level_repo_paths_in_tree(tree, test_file_relpath=key).items()
              if prefix == ""),
        },
    }
    scan_by_statement_id = {
        id(statement): (_docs_read_signals(statement, **signal_scan_arguments), _referenced_names(statement))
        for statement in tree.body
    }
    first_line_by_referenced_name: dict[str, int] = {}
    for _, references in scan_by_statement_id.values():
        for lineno, referenced in references:
            first_line_by_referenced_name[referenced] = min(lineno, first_line_by_referenced_name.get(referenced, lineno))
    definitions = _top_level_definitions(tree)
    return _DocsReadSummary(
        imported_basenames=_imported_module_basenames_in_tree(tree),
        first_signal=min((signal for signals, _ in scan_by_statement_id.values() for signal in signals), default=None),
        first_line_by_referenced_name=first_line_by_referenced_name,
        referenced_names_by_definition={
            name: {referenced for statement in statements for _, referenced in scan_by_statement_id[id(statement)][1]}
            for name, statements in definitions.items()
        },
        docs_carrying_names={
            name for name, statements in definitions.items()
            if any(scan_by_statement_id[id(statement)][0] for statement in statements)
        },
    )


def _docs_reading_modules(sources: dict[str, str]) -> dict[str, str]:
    """Maps each key of `sources` whose source reads docs/, directly or through
    a definition it reaches, to the evidence for its first flag: a line number
    and the signal kind or the docs-carrying name referenced there.

    A module reaches its own names and those of every scanned module whose
    stem its imports name. Docs-carrying names propagate to a fixed point."""
    # The scan is a heuristic and cannot see every shape in which a test reads docs/. Known misses include:
    # - The audit never re-verifies that a classified non-reader has no real docs/ read, so a later real read goes unreported.
    # - A docs segment that does not start a string literal, such as "../docs/x.md", is unseen.
    # - A repo-root name bound at module level by a call the resolver does not model is not treated as a repo-root read.
    # - An import alias of a repo-root name, such as `from helpers import REPO_ROOT as ROOT`, is not treated as a repo-root read.
    # - A glob.glob call is not treated as a repo-root read.
    # - An os.walk over a call such as str(REPO_ROOT) is not treated as a repo-root read.
    # - A docs constant defined other than by a bare top-level assignment, def or class is unseen in the
    #   modules that import it. Examples: inside a module-level if, try or with, a def nested in an if,
    #   or an augmented assignment.
    # - A name that helper module A re-exports from helper module B is unseen in a test that imports it from A, not B.
    # - A docs path only in the left operand of an in or not in comparison is unseen.
    # - A docs path only in a docstring is unseen.
    # - An enumeration over an unnamed repo-root receiver, such as `Path(__file__).resolve().parents[4].rglob("*.md")`,
    #   is not treated as a repo-root read.
    # - An os.listdir or os.scandir over the repo root is not treated as a repo-root read.
    # - A fixture in a conftest.py that reads docs/ is unseen in a test that takes it by parameter name.
    # - evals/ is unscanned.
    # - A read made by a subprocess or an importlib load is unseen.
    summaries = {key: _docs_read_summary(key, source) for key, source in sources.items()}
    keys_by_stem: dict[str, list[str]] = {}
    for key in sources:
        keys_by_stem.setdefault(Path(key).stem, []).append(key)
    reachable_keys = {
        key: {key, *(
            reached for stem in summary.imported_basenames & keys_by_stem.keys()
            for reached in keys_by_stem[stem]
        )}
        for key, summary in summaries.items()
    }
    changed = True
    while changed:
        changed = False
        for key, summary in summaries.items():
            reachable_names = set().union(*(summaries[reached].docs_carrying_names for reached in reachable_keys[key]))
            for name, referenced_names in summary.referenced_names_by_definition.items():
                if name not in summary.docs_carrying_names and not referenced_names.isdisjoint(reachable_names):
                    summary.docs_carrying_names.add(name)
                    changed = True

    flagged: dict[str, str] = {}
    for key, summary in summaries.items():
        reachable_names = set().union(*(summaries[reached].docs_carrying_names for reached in reachable_keys[key]))
        flags = [
            *([summary.first_signal] if summary.first_signal else []),
            *((lineno, f"references {referenced}") for referenced, lineno in summary.first_line_by_referenced_name.items()
              if referenced in reachable_names),
        ]
        if flags:
            first_line, first_kind = min(flags)
            flagged[key] = f"line {first_line}: {first_kind}"
    return flagged


@functools.cache
def _test_tree_docs_reading_modules() -> dict[str, str]:
    sources = {relpath: (_REPO_ROOT / relpath).read_text() for relpath in _test_tree_modules(_REPO_ROOT)}
    return _docs_reading_modules(sources)


class TestModuleLevelRepoPathResolver:
    """Pins _resolve_module_level_repo_paths' grammar directly against small
    ast.parse-able fixture strings, one case per accepted shape (a seeded or
    in-file name, `Path(__file__)`, `.resolve()`, `.parent`, `.parents[<int
    literal>]`, `/ "<str literal>"`) plus its negatives -- no real files
    involved."""

    _TEST_FILE = "claude/.claude/scripts/tests/test_example.py"

    def test_seeded_name_resolves_to_its_seed_value(self):
        resolved = _resolve_module_level_repo_paths("X = SKILLS_DIR\n", test_file_relpath=self._TEST_FILE)
        assert resolved["X"] == "claude-skills/skills"

    def test_path_dunder_file_resolves_to_the_scanned_files_own_relpath(self):
        resolved = _resolve_module_level_repo_paths(
            "X = Path(__file__)\n", test_file_relpath=self._TEST_FILE,
        )
        assert resolved["X"] == self._TEST_FILE

    def test_resolve_call_is_a_no_op_on_an_already_normalized_prefix(self):
        resolved = _resolve_module_level_repo_paths(
            "X = Path(__file__).resolve()\n", test_file_relpath=self._TEST_FILE,
        )
        assert resolved["X"] == self._TEST_FILE

    def test_parent_attribute_pops_the_last_segment(self):
        resolved = _resolve_module_level_repo_paths("X = SCRIPTS_DIR.parent\n", test_file_relpath=self._TEST_FILE)
        assert resolved["X"] == "claude/.claude"

    def test_two_hop_parent_chain_from_seeded_name_then_slash_append(self):
        source = 'R = CLAUDE_DIR.parent.parent\nY = R / "claude" / ".claude" / "x.md"\n'
        resolved = _resolve_module_level_repo_paths(source, test_file_relpath=self._TEST_FILE)
        assert resolved["R"] == ""
        assert resolved["Y"] == "claude/.claude/x.md"

    def test_three_hop_parent_chain_from_seeded_name_then_slash_append(self):
        """Mirrors test_require_skill_review.py's real
        `_PLUGINS_DIR = HOOKS_DIR.parent.parent.parent / "plugins"`."""
        resolved = _resolve_module_level_repo_paths(
            'Z = HOOKS_DIR.parent.parent.parent / "plugins"\n', test_file_relpath=self._TEST_FILE,
        )
        assert resolved["Z"] == "plugins"

    def test_parents_subscript_with_int_constant_pops_n_plus_one_segments(self):
        """Mirrors test_install_dev.py's real `Path(__file__).parents[4]`
        climbing scripts/tests/ -> scripts/ -> claude/.claude/ -> claude/ ->
        repo root -- four `.parent` hops, so parents[4] pops five segments."""
        resolved = _resolve_module_level_repo_paths(
            "X = Path(__file__).resolve().parents[4]\n", test_file_relpath=self._TEST_FILE,
        )
        assert resolved["X"] == ""

    def test_path_dunder_file_parent_chain_without_a_resolve_call(self):
        resolved = _resolve_module_level_repo_paths(
            'X = Path(__file__).parent.parent / "x.py"\n', test_file_relpath=self._TEST_FILE,
        )
        assert resolved["X"] == "claude/.claude/scripts/x.py"

    def test_embedded_slash_literal_appended_in_one_truediv(self):
        """The appended literal may itself contain '/'."""
        source = 'X = Path(__file__).resolve().parents[4] / "claude/.claude/settings.json"\n'
        resolved = _resolve_module_level_repo_paths(
            source, test_file_relpath="claude/.claude/hooks/tests/test_example.py",
        )
        assert resolved["X"] == "claude/.claude/settings.json"

    def test_bare_repo_root_binding_resolves_to_the_empty_prefix(self):
        """The resolver itself does not drop the empty prefix --
        TestCrossDomainReadCompleteness's own candidate filter does."""
        resolved = _resolve_module_level_repo_paths("X = REPO_ROOT\n", test_file_relpath=self._TEST_FILE)
        assert resolved["X"] == ""

    def test_bare_string_constant_is_unresolvable(self):
        resolved = _resolve_module_level_repo_paths(
            'X = "/tmp/synthetic-hook-payload.json"\n', test_file_relpath=self._TEST_FILE,
        )
        assert "X" not in resolved

    def test_function_local_assignment_is_invisible_to_the_module_level_walk(self):
        resolved = _resolve_module_level_repo_paths(
            "def f():\n    X = SKILLS_DIR\n", test_file_relpath=self._TEST_FILE,
        )
        assert "X" not in resolved

    def test_call_rooted_value_is_unresolvable(self):
        resolved = _resolve_module_level_repo_paths(
            'X = _skill_file("plan-review").parent / "REFERENCES.md"\n', test_file_relpath=self._TEST_FILE,
        )
        assert "X" not in resolved

    def test_boolop_is_unresolvable(self):
        resolved = _resolve_module_level_repo_paths(
            'X = shutil.which("bash") or "/bin/bash"\n', test_file_relpath=self._TEST_FILE,
        )
        assert "X" not in resolved

    def test_seeded_name_rebound_to_an_unresolvable_value_shadows_the_seed(self):
        """A name that shares a seed's name but is reassigned to an
        unresolvable expression must not fall back to the seed value on a
        later reference in the same file."""
        source = 'SKILLS_DIR = compute_dynamically()\nY = SKILLS_DIR / "SKILL.md"\n'
        resolved = _resolve_module_level_repo_paths(source, test_file_relpath=self._TEST_FILE)
        assert "SKILLS_DIR" not in resolved
        assert "Y" not in resolved

    def test_pop_above_the_repo_root_is_unresolvable(self):
        resolved = _resolve_module_level_repo_paths("X = REPO_ROOT.parent\n", test_file_relpath=self._TEST_FILE)
        assert "X" not in resolved

    def test_parents_subscript_with_a_name_index_is_unresolvable(self):
        """Pins the resolver's restriction of a `.parents[...]` index to an int Constant --
        a Name index (even one bound to an int elsewhere) doesn't qualify."""
        source = "N = 4\nX = Path(__file__).resolve().parents[N]\n"
        resolved = _resolve_module_level_repo_paths(source, test_file_relpath=self._TEST_FILE)
        assert "X" not in resolved

    def test_negative_parents_index_is_unresolvable(self):
        """A negative literal parses as a UnaryOp wrapping a Constant, not a
        Constant itself, so it doesn't satisfy the isinstance(index_node,
        ast.Constant) guard."""
        resolved = _resolve_module_level_repo_paths(
            "X = Path(__file__).resolve().parents[-1]\n", test_file_relpath=self._TEST_FILE,
        )
        assert "X" not in resolved

    def test_subscript_with_a_non_parents_base_is_unresolvable(self):
        resolved = _resolve_module_level_repo_paths("X = SOME_LIST[0]\n", test_file_relpath=self._TEST_FILE)
        assert "X" not in resolved

    def test_binop_with_a_non_div_operator_is_unresolvable(self):
        resolved = _resolve_module_level_repo_paths("X = A + B\n", test_file_relpath=self._TEST_FILE)
        assert "X" not in resolved

    def test_div_binop_with_a_non_constant_right_operand_is_unresolvable(self):
        resolved = _resolve_module_level_repo_paths(
            "X = SCRIPTS_DIR / some_name\n", test_file_relpath=self._TEST_FILE,
        )
        assert "X" not in resolved

    def test_tuple_unpack_target_assignment_is_unresolvable(self):
        """A single ast.Assign with a Tuple target (not a Name), so it trips
        the isinstance(target, ast.Name) guard -- see
        test_chained_target_assignment_is_unresolvable for the sibling
        len(node.targets) != 1 guard, which this shape does not reach."""
        resolved = _resolve_module_level_repo_paths(
            "X, Y = SKILLS_DIR, HOOKS_DIR\n", test_file_relpath=self._TEST_FILE,
        )
        assert "X" not in resolved
        assert "Y" not in resolved

    def test_chained_target_assignment_is_unresolvable(self):
        """True chained assignment (X = Y = ...) parses as one ast.Assign
        with two Name targets, tripping the len(node.targets) != 1 guard --
        distinct from the tuple-unpack shape above."""
        resolved = _resolve_module_level_repo_paths(
            "X = Y = SKILLS_DIR\n", test_file_relpath=self._TEST_FILE,
        )
        assert "X" not in resolved
        assert "Y" not in resolved

    def test_annotated_assignment_is_unresolvable(self):
        resolved = _resolve_module_level_repo_paths(
            'X: str = SKILLS_DIR / "SKILL.md"\n', test_file_relpath=self._TEST_FILE,
        )
        assert "X" not in resolved


class TestCrossDomainReadCompleteness:
    """Derives CROSS_DOMAIN_EXCEPTIONS' required entries by scanning every
    test file in _test_corpus() for module-level repo-path constants, so a
    new undeclared cross-domain read fails here instead of depending on
    manual audit of the header comment. Also pins _test_corpus() and
    _is_test_source_change()'s mutual consistency, including path segments
    (e.g. worktrees/) that must never satisfy the predicate."""

    def test_test_corpus_has_a_minimum_size(self):
        """Floors _test_corpus()'s size well below its real count (~128
        files today) to catch a corpus-emptying regression, not to pin an exact count."""
        assert len(_test_corpus(_REPO_ROOT)) >= 50

    def test_every_resolved_path_selects_a_target_covering_its_reading_test(self):
        violations: list[tuple[str, str, tuple[str, ...]]] = []
        for test_relpath in _test_corpus(_REPO_ROOT):
            source = (_REPO_ROOT / test_relpath).read_text()
            resolved = _resolve_module_level_repo_paths(source, test_file_relpath=test_relpath)
            for candidate in sorted(set(resolved.values())):
                if not candidate or not (_REPO_ROOT / candidate).exists():
                    continue
                result = _mod.select_pytest_targets([candidate])
                if result.is_full_suite:
                    continue
                if not _selection_covers(result.target_paths, test_relpath):
                    violations.append((test_relpath, candidate, result.target_paths))
        assert not violations, "\n".join(
            f"{test} reads {path!r} by path, but select_pytest_targets([{path!r}]) "
            f"selects {targets!r}, which does not cover {test}"
            for test, path, targets in sorted(violations)
        )

    def test_every_file_test_corpus_returns_matches_is_test_source_change(self):
        """Pins the row-to-corpus coupling from two independently derived
        sides: a filesystem walk (_test_corpus) and the production predicate
        (_is_test_source_change) that selects SELECT_TESTS_TEST_PATH for a
        change to any file in that corpus."""
        for test_relpath in _test_corpus(_REPO_ROOT):
            assert _mod._is_test_source_change(test_relpath), test_relpath

    def test_every_is_test_source_change_match_is_in_test_corpus(self):
        """Reverse of the check above: _is_test_source_change matches any
        test_*.py file anywhere under a tests/ directory in claude/ or
        plugins/, while _test_corpus() only globs four hardcoded one-level-
        deep roots. A nested test tree (e.g. plugins/<name>/scripts/tests/)
        would satisfy the predicate but stay invisible to the corpus, and
        this walk catches that gap."""
        corpus = set(_test_corpus(_REPO_ROOT))
        for path in _REPO_ROOT.rglob("test_*.py"):
            test_relpath = str(path.relative_to(_REPO_ROOT))
            if _mod._is_test_source_change(test_relpath):
                assert test_relpath in corpus, test_relpath

    def test_nested_worktree_fixture_shape_is_not_a_test_source_change(self):
        """Shape written by test_pytest_collection_config.py's
        TestNestedWorktreeExcludedFromCollection during its subprocess
        pytest run. Must never satisfy the predicate, regardless of
        timing."""
        assert not _mod._is_test_source_change(
            "claude/.claude/worktrees/12345/sub/tests/test_should_never_collect.py"
        )

    def test_stale_nested_checkout_shape_is_not_a_test_source_change(self):
        """A corpus-shaped tail nested under a worktrees/ ancestor segment
        still doesn't match, proving the guard fires on the ancestor rather
        than the tail."""
        assert not _mod._is_test_source_change(
            "claude/.claude/worktrees/some-branch/claude/.claude/hooks/tests/test_select_tests.py"
        )

    def test_worktrees_prefixed_directory_name_still_matches(self):
        """Component match, not substring: a directory merely prefixed with
        'worktrees' is not the worktrees/ directory itself."""
        assert _mod._is_test_source_change(
            "claude/.claude/scripts/worktrees-helpers/tests/test_example.py"
        )

    def test_plugin_nested_worktree_shape_is_not_a_test_source_change(self):
        """The guard is scoped repo-wide rather than under claude/, so a
        plugin nesting its own worktrees/ directory is excluded too. This
        path reaches _is_py_source_under_claude_or_plugins through its
        PLUGINS_DIR disjunct, a distinct code path from the claude/ cases
        above."""
        assert not _mod._is_test_source_change(
            "plugins/some-plugin/worktrees/tests/test_x.py"
        )


class TestSkillStructureValidatorSelection:
    """A validator change must select every test that imports the validator,
    by name or through another test module that does."""

    def test_every_test_importing_the_validator_is_selected_by_a_validator_change(self):
        sources = {relpath: (_REPO_ROOT / relpath).read_text() for relpath in _test_corpus(_REPO_ROOT)}
        importers = _skill_structure_validator_importers(sources)
        assert "claude/.claude/hooks/tests/test_agent_roster.py" in importers, (
            "the scan found no by-name importer: either it is broken, or test_agent_roster.py no longer imports "
            "the validator and this liveness member needs re-picking"
        )
        assert _mod.DOC_COUNTS_TEST_PATH in importers, (
            "the scan found no transitive importer: either it is broken, or test_doc_counts.py no longer reaches "
            "the validator through test_agent_roster.py and this liveness member needs re-picking"
        )
        stale_declared_members = sorted(_mod.HOOKS_TESTS_IMPORTING_SKILL_STRUCTURE_VALIDATOR - importers)
        assert not stale_declared_members, (
            f"HOOKS_TESTS_IMPORTING_SKILL_STRUCTURE_VALIDATOR members the scan does not find as importers: "
            f"{stale_declared_members}; remove the member from the set in select-tests.py, or the scan is broken"
        )
        result = _mod.select_pytest_targets([_mod.SKILL_STRUCTURE_VALIDATOR_MODULE])
        assert result.is_full_suite is False
        uncovered = _importers_outside_selection(importers, result.target_paths)
        assert not uncovered, (
            f"select_pytest_targets([{_mod.SKILL_STRUCTURE_VALIDATOR_MODULE!r}]) selects "
            f"{result.target_paths!r}, which does not cover these importers: {uncovered}"
        )

    def test_selection_covers_reports_a_path_outside_the_selected_targets_as_uncovered(self):
        selected_targets = ("claude/.claude/hooks/tests",)
        assert _selection_covers(selected_targets, "claude/.claude/hooks/tests/test_agent_roster.py")
        assert not _selection_covers(selected_targets, "claude/.claude/scripts/tests/test_select_tests.py")
        assert not _selection_covers((), "claude/.claude/hooks/tests/test_agent_roster.py")

    @pytest.mark.parametrize(
        ("sources", "expected_importers"),
        [
            pytest.param(
                {"claude/.claude/hooks/tests/test_fixture.py": "from validate_skill_structure import parse_frontmatter\n"},
                {"claude/.claude/hooks/tests/test_fixture.py"},
                id="from-import",
            ),
            pytest.param(
                {"claude/.claude/hooks/tests/test_fixture.py": "import validate_skill_structure\n"},
                {"claude/.claude/hooks/tests/test_fixture.py"},
                id="plain-import",
            ),
            pytest.param(
                {
                    "claude/.claude/hooks/tests/test_x.py": "import validate_skill_structure\n",
                    "claude/.claude/hooks/tests/test_y.py": "from .test_x import some_helper\n",
                    "claude/.claude/hooks/tests/test_z.py": "import os\n",
                },
                {"claude/.claude/hooks/tests/test_x.py", "claude/.claude/hooks/tests/test_y.py"},
                id="relative-import-of-a-validator-importer",
            ),
            pytest.param(
                {"claude/.claude/hooks/tests/test_fixture.py": "import os\n# validate_skill_structure\n"},
                set(),
                id="comment-only-mention",
            ),
        ],
    )
    def test_the_importer_scan_flags_each_import_form_and_ignores_a_comment(self, sources, expected_importers):
        assert _skill_structure_validator_importers(sources) == expected_importers


# Reason -> the tests the scan flags that a docs/ change need not select, because they never open a file under docs/.
# Test-only DAMP data, in the shape of _KNOWN_CROSS_DOMAIN_READS.
_DOCS_NON_READING_TESTS: dict[str, tuple[str, ...]] = {
    "builds a docs path inside a temporary directory or repository": (
        "claude/.claude/hooks/tests/test_check_claude_md_length.py",
        "claude/.claude/hooks/tests/test_require_skill_review.py",
        "claude/.claude/hooks/tests/test_require_stow_reminder.py",
        "claude/.claude/scripts/tests/test_compaction_context_skills.py",
        "claude/.claude/scripts/tests/test_worktree_lib.py",
    ),
    "passes a docs-shaped path to the code under test as data, never opening it": (
        "claude-skills/skills/review-pr/tests/test_audit_execution_surface.py",
        "claude/.claude/hooks/tests/test_deny_repo_relocation.py",
        "claude/.claude/hooks/tests/test_marker_script.py",
        "claude/.claude/hooks/tests/test_send_back_skipped_self_review.py",
        "claude/.claude/scripts/tests/test_review_pr_acquire.py",
        "claude/.claude/scripts/tests/test_review_pr_check_audit_paths.py",
        "claude/.claude/scripts/tests/test_review_pr_checkout.py",
        "claude/.claude/scripts/tests/test_review_pr_diff.py",
        "claude/.claude/scripts/tests/test_review_pr_lib.py",
        "claude/.claude/scripts/tests/test_select_tests.py",
        "claude/.claude/scripts/tests/test_transcript_pr_cost.py",
        "claude/.claude/tests/test_ci_path_filter.py",
        "claude/.claude/tests/test_code_file_size.py",
    ),
    "imports the archive helpers' docs pointer text and asserts it against output, never opening the doc": (
        "claude/.claude/scripts/tests/test_transcript_archived_sessions.py",
        "claude/.claude/scripts/tests/test_transcript_cost_ledger_record_gates.py",
        "claude/.claude/scripts/tests/test_transcript_pr_cost_archive.py",
        "claude/.claude/scripts/tests/test_transcript_scope_archive.py",
    ),
    "imports test_bash_floor.py's docs citation constants and asserts only their text": (
        "claude/.claude/hooks/tests/test_check_python_floor.py",
        "claude/.claude/hooks/tests/test_deny_data_file_reads.py",
        "claude/.claude/hooks/tests/test_install_sh_bash_floor.py",
        "claude/.claude/hooks/tests/test_lib_gate_repo_root.py",
        "claude/.claude/hooks/tests/test_require_respond_pr.py",
    ),
    "globs the repo root with a pattern that cannot reach docs/": (
        "claude/.claude/hooks/tests/test_lib_session_identity.py",
    ),
}

# Test path -> the name of the function in it that reads docs/ through a shape the scan cannot see.
# Each entry also goes in DOCS_READING_TESTS.
# An entry stays when the scan flags its file, since the flag may rest on an incidental literal.
_DOCS_READERS_THE_SCAN_CANNOT_SEE: dict[str, str] = {
    "claude/.claude/hooks/tests/test_send_back_hook_design_record_citations.py": "test_cited_headings_exist_in_design_record",
}


def _docs_audit_problems(
    *,
    flagged: dict[str, str],
    corpus: list[str],
    docs_selection: tuple[str, ...],
    listed_readers: frozenset[str],
    unseen_readers: dict[str, str],
    non_readers: dict[str, tuple[str, ...]],
) -> list[str]:
    """One line per way the docs/ reader lists and the scan disagree. Every line names its path."""
    classified_non_readers = {path for paths in non_readers.values() for path in paths}
    problems: list[str] = []
    for path in sorted(set(flagged) & set(corpus)):
        if path not in classified_non_readers and not _selection_covers(docs_selection, path):
            problems.append(
                f"{path}: the scan flags it ({flagged[path]}) but a docs/ change does not select it; add it to "
                f"DOCS_READING_TESTS if it reads a file under docs/, else to _DOCS_NON_READING_TESTS with its reason"
            )
    for path in sorted(listed_readers):
        if path not in flagged and path not in unseen_readers:
            problems.append(
                f"{path}: listed in DOCS_READING_TESTS but the scan does not flag it; check the test's read first, "
                f"then either remove it from DOCS_READING_TESTS or add it to _DOCS_READERS_THE_SCAN_CANNOT_SEE "
                f"with its reader function"
            )
    for path in sorted(classified_non_readers - set(flagged)):
        problems.append(
            f"{path}: listed in _DOCS_NON_READING_TESTS but the scan does not flag it; remove it from "
            f"_DOCS_NON_READING_TESTS"
        )
    for path in sorted(unseen_readers):
        if not _selection_covers(docs_selection, path):
            problems.append(
                f"{path}: listed in _DOCS_READERS_THE_SCAN_CANNOT_SEE but a docs/ change does not select it; "
                f"add it to DOCS_READING_TESTS"
            )
    for path in sorted((listed_readers | set(unseen_readers)) & classified_non_readers):
        problems.append(f"{path}: listed as both a docs/ reader and a non-reader; keep only the true one")
    for path in sorted(p for p in listed_readers | set(unseen_readers) if _is_under_skills_tests(p)):
        problems.append(
            f"{path}: listed as a docs/ reader but it sits under SKILLS_TESTS_DIR, which a docs/ change selects whole; "
            f"remove it from the reader list"
        )
    return problems


def _hand_listed_reader_problems(unseen_readers: dict[str, str], *, repo_root: Path) -> list[str]:
    problems: list[str] = []
    repo_root_names = {name for name, repo_path in _SEED_REPO_PATHS.items() if repo_path == ""}
    for test_path, reader_function_name in sorted(unseen_readers.items()):
        test_file = repo_root / test_path
        if not test_file.is_file():
            problems.append(f"{test_path}: does not exist as a file")
            continue
        definitions = _function_definitions_named(test_file.read_text(), reader_function_name)
        if len(definitions) != 1:
            problems.append(
                f"{test_path}: defines {len(definitions)} functions named {reader_function_name}; expected exactly one"
            )
            continue
        referenced_names = {node.id for node in ast.walk(definitions[0]) if isinstance(node, ast.Name)}
        if repo_root_names.isdisjoint(referenced_names):
            problems.append(
                f"{test_path}: {reader_function_name} references none of {sorted(repo_root_names)}; "
                f"widen this check if the reader reaches the repository root another way"
            )
    return problems


def _is_under_skills_tests(path: str) -> bool:
    return _mod._is_under(path, _mod.SKILLS_TESTS_DIR)


_SELECTED_BY_DOCS_CHANGE = "claude/.claude/hooks/tests/test_selected_by_docs_change.py"
_NOT_SELECTED_BY_DOCS_CHANGE = "claude/.claude/hooks/tests/test_not_selected_by_docs_change.py"
_UNDER_SKILLS_TESTS = f"{_mod.SKILLS_TESTS_DIR}/test_under_skills_tests.py"
_OUTSIDE_THE_CORPUS = "claude/.claude/hooks/tests/test_outside_the_corpus.py"
_SYNTHETIC_DOCS_SELECTION = (_mod.SKILLS_TESTS_DIR, _SELECTED_BY_DOCS_CHANGE)
_SYNTHETIC_FLAG_EVIDENCE = "line 7: docs/ path literal 'docs/x.md'"


def _synthetic_audit_inputs(
    *,
    flagged: tuple[str, ...] = (),
    listed_readers: tuple[str, ...] = (),
    unseen_readers: tuple[str, ...] = (),
    non_readers: tuple[str, ...] = (),
) -> dict:
    return {
        "flagged": dict.fromkeys(flagged, _SYNTHETIC_FLAG_EVIDENCE),
        "corpus": [_SELECTED_BY_DOCS_CHANGE, _NOT_SELECTED_BY_DOCS_CHANGE, _UNDER_SKILLS_TESTS],
        "docs_selection": _SYNTHETIC_DOCS_SELECTION,
        "listed_readers": frozenset(listed_readers),
        "unseen_readers": dict.fromkeys(unseen_readers, "test_reads_docs"),
        "non_readers": {"a reason": non_readers} if non_readers else {},
    }


class TestDocsReadingTestsAudit:
    """Fails when a test whose source the scan flags as reading docs/ is neither
    selected by a docs/ change nor classified as a non-reader. The scan's known misses are listed in
    `_docs_reading_modules`."""

    def test_the_real_corpus_has_no_docs_audit_problem(self):
        result = _mod.select_pytest_targets(["docs/any-doc.md"])
        assert result.is_full_suite is False
        problems = _docs_audit_problems(
            flagged=_test_tree_docs_reading_modules(),
            corpus=_test_corpus(_REPO_ROOT),
            docs_selection=result.target_paths,
            listed_readers=_mod.DOCS_READING_TESTS,
            unseen_readers=_DOCS_READERS_THE_SCAN_CANNOT_SEE,
            non_readers=_DOCS_NON_READING_TESTS,
        )
        assert not problems, "\n".join(problems)

    def test_each_hand_listed_reader_is_one_function_reaching_the_repo_root(self):
        problems = _hand_listed_reader_problems(_DOCS_READERS_THE_SCAN_CANNOT_SEE, repo_root=_REPO_ROOT)
        assert not problems, "\n".join(problems)

    @pytest.mark.parametrize(
        ("reader_file_source", "expected_substring"),
        [
            pytest.param(None, "does not exist as a file", id="missing-file"),
            pytest.param("x = 1\n", "defines 0 functions named test_reads_docs", id="zero-definitions"),
            pytest.param(
                "def test_reads_docs():\n    pass\n\ndef test_reads_docs():\n    pass\n",
                "defines 2 functions named test_reads_docs",
                id="two-definitions",
            ),
            pytest.param(
                "def test_reads_docs(tmp_path):\n    return tmp_path\n",
                "test_reads_docs references none of",
                id="reads-only-tmp-path",
            ),
            pytest.param(
                "def test_reads_docs():\n    return HOOKS_DIR\n",
                "test_reads_docs references none of",
                id="reads-only-a-non-root-seed-path",
            ),
        ],
    )
    def test_hand_listed_reader_problems_name_the_path_of_each_bad_entry(
        self, tmp_path, reader_file_source, expected_substring
    ):
        reader_path = "test_reader.py"
        if reader_file_source is not None:
            (tmp_path / reader_path).write_text(reader_file_source)
        problems = _hand_listed_reader_problems({reader_path: "test_reads_docs"}, repo_root=tmp_path)
        assert len(problems) == 1
        assert problems[0].startswith(f"{reader_path}:")
        assert expected_substring in problems[0]

    def test_hand_listed_reader_problems_are_empty_for_a_single_definition(self, tmp_path):
        (tmp_path / "test_reader.py").write_text("def test_reads_docs():\n    return REPO_ROOT / 'docs'\n")
        assert _hand_listed_reader_problems({"test_reader.py": "test_reads_docs"}, repo_root=tmp_path) == []

    @pytest.mark.parametrize(
        ("source", "expected_definition_count"),
        [
            pytest.param("x = 1\n", 0, id="no-definition"),
            pytest.param("def reader():\n    pass\n", 1, id="one-definition"),
            pytest.param(
                "def reader():\n    pass\n\nclass T:\n    def reader(self):\n        pass\n", 2, id="one-nested-in-a-class",
            ),
            pytest.param("async def reader():\n    pass\n", 1, id="async-definition"),
        ],
    )
    def test_function_definitions_named_finds_each_definition(self, source, expected_definition_count):
        assert len(_function_definitions_named(source, "reader")) == expected_definition_count

    @pytest.mark.parametrize(
        ("audit_inputs", "failing_path", "expected_substrings"),
        [
            pytest.param(
                _synthetic_audit_inputs(flagged=(_NOT_SELECTED_BY_DOCS_CHANGE,)),
                _NOT_SELECTED_BY_DOCS_CHANGE,
                ("DOCS_READING_TESTS", "_DOCS_NON_READING_TESTS", _SYNTHETIC_FLAG_EVIDENCE),
                id="flagged-and-not-selected",
            ),
            pytest.param(
                _synthetic_audit_inputs(listed_readers=(_SELECTED_BY_DOCS_CHANGE,)),
                _SELECTED_BY_DOCS_CHANGE,
                ("DOCS_READING_TESTS", "_DOCS_READERS_THE_SCAN_CANNOT_SEE"),
                id="listed-reader-the-scan-does-not-flag",
            ),
            pytest.param(
                _synthetic_audit_inputs(non_readers=(_NOT_SELECTED_BY_DOCS_CHANGE,)),
                _NOT_SELECTED_BY_DOCS_CHANGE,
                ("_DOCS_NON_READING_TESTS",),
                id="listed-non-reader-the-scan-does-not-flag",
            ),
            pytest.param(
                _synthetic_audit_inputs(unseen_readers=(_NOT_SELECTED_BY_DOCS_CHANGE,)),
                _NOT_SELECTED_BY_DOCS_CHANGE,
                ("DOCS_READING_TESTS",),
                id="hand-listed-reader-the-selection-misses",
            ),
            pytest.param(
                _synthetic_audit_inputs(
                    flagged=(_SELECTED_BY_DOCS_CHANGE,),
                    listed_readers=(_SELECTED_BY_DOCS_CHANGE,),
                    non_readers=(_SELECTED_BY_DOCS_CHANGE,),
                ),
                _SELECTED_BY_DOCS_CHANGE,
                ("both",),
                id="listed-as-both-reader-and-non-reader",
            ),
            pytest.param(
                _synthetic_audit_inputs(flagged=(_UNDER_SKILLS_TESTS,), listed_readers=(_UNDER_SKILLS_TESTS,)),
                _UNDER_SKILLS_TESTS,
                ("SKILLS_TESTS_DIR",),
                id="listed-reader-under-skills-tests",
            ),
            pytest.param(
                _synthetic_audit_inputs(
                    flagged=(_SELECTED_BY_DOCS_CHANGE,),
                    unseen_readers=(_SELECTED_BY_DOCS_CHANGE,),
                    non_readers=(_SELECTED_BY_DOCS_CHANGE,),
                ),
                _SELECTED_BY_DOCS_CHANGE,
                ("both",),
                id="hand-listed-reader-also-listed-as-non-reader",
            ),
            pytest.param(
                _synthetic_audit_inputs(unseen_readers=(_UNDER_SKILLS_TESTS,)),
                _UNDER_SKILLS_TESTS,
                ("SKILLS_TESTS_DIR",),
                id="hand-listed-reader-under-skills-tests",
            ),
        ],
    )
    def test_audit_reports_one_line_naming_the_path_for_each_disagreement(
        self, audit_inputs, failing_path, expected_substrings,
    ):
        problems = _docs_audit_problems(**audit_inputs)
        assert len(problems) == 1, problems
        assert failing_path in problems[0]
        for expected_substring in expected_substrings:
            assert expected_substring in problems[0]

    @pytest.mark.parametrize(
        "audit_inputs",
        [
            pytest.param(
                _synthetic_audit_inputs(flagged=(_SELECTED_BY_DOCS_CHANGE,), listed_readers=(_SELECTED_BY_DOCS_CHANGE,)),
                id="flagged-and-selected",
            ),
            pytest.param(
                _synthetic_audit_inputs(flagged=(_NOT_SELECTED_BY_DOCS_CHANGE,), non_readers=(_NOT_SELECTED_BY_DOCS_CHANGE,)),
                id="flagged-and-classified-as-a-non-reader",
            ),
            pytest.param(
                _synthetic_audit_inputs(
                    listed_readers=(_SELECTED_BY_DOCS_CHANGE,), unseen_readers=(_SELECTED_BY_DOCS_CHANGE,),
                ),
                id="hand-listed-reader-unflagged-and-selected",
            ),
            pytest.param(
                _synthetic_audit_inputs(
                    flagged=(_SELECTED_BY_DOCS_CHANGE,),
                    listed_readers=(_SELECTED_BY_DOCS_CHANGE,),
                    unseen_readers=(_SELECTED_BY_DOCS_CHANGE,),
                ),
                id="hand-listed-reader-flagged-and-selected",
            ),
            pytest.param(
                _synthetic_audit_inputs(flagged=(_OUTSIDE_THE_CORPUS,)),
                id="flagged-and-outside-the-corpus",
            ),
        ],
    )
    def test_audit_reports_nothing_when_the_lists_and_the_scan_agree(self, audit_inputs):
        assert _docs_audit_problems(**audit_inputs) == []

    @pytest.mark.parametrize(
        ("sources", "flagged_key"),
        [
            pytest.param(
                {"claude/.claude/hooks/tests/test_x.py": 'from helpers import REPO_ROOT\nP = REPO_ROOT / "docs" / "x.md"\n'},
                "claude/.claude/hooks/tests/test_x.py",
                id="module-level-repo-root-path-chain",
            ),
            pytest.param(
                {"claude/.claude/hooks/tests/test_x.py": 'def test_a():\n    return Path("docs/x.md").read_text()\n'},
                "claude/.claude/hooks/tests/test_x.py",
                id="function-body-path-literal",
            ),
            pytest.param(
                {"claude/.claude/hooks/tests/test_x.py": 'def test_a():\n    p = "docs/x.md"\n    return p\n'},
                "claude/.claude/hooks/tests/test_x.py",
                id="assigned-path-literal",
            ),
            pytest.param(
                {"claude/.claude/hooks/tests/test_x.py": 'P = "./docs/x.md"\n'},
                "claude/.claude/hooks/tests/test_x.py",
                id="dot-slash-prefixed-literal",
            ),
            pytest.param(
                {"claude/.claude/hooks/tests/test_x.py": 'def test_a(root):\n    return f"{root}/docs/x.md"\n'},
                "claude/.claude/hooks/tests/test_x.py",
                id="f-string-part",
            ),
            pytest.param(
                {"claude/.claude/hooks/tests/test_x.py": 'x = 1\n"docs/x.md"\n'},
                "claude/.claude/hooks/tests/test_x.py",
                id="bare-string-statement-that-opens-no-body",
            ),
            pytest.param(
                {"claude/.claude/hooks/tests/test_x.py": 'def test_a(path):\n    return "docs/x.md" == path\n'},
                "claude/.claude/hooks/tests/test_x.py",
                id="equality-comparison",
            ),
            pytest.param(
                {"claude/.claude/hooks/tests/test_x.py": 'def test_a(a, b):\n    return "docs/x.md" in a == b\n'},
                "claude/.claude/hooks/tests/test_x.py",
                id="chained-comparison-mixing-in-with-equality",
            ),
            pytest.param(
                {"claude/.claude/hooks/tests/test_x.py": 'def test_a(x):\n    return x in ("docs/a.md",)\n'},
                "claude/.claude/hooks/tests/test_x.py",
                id="literal-as-the-right-operand-of-in",
            ),
            pytest.param(
                {"claude/.claude/hooks/tests/test_x.py": 'def test_a():\n    return list(REPO_ROOT.rglob("*.md"))\n'},
                "claude/.claude/hooks/tests/test_x.py",
                id="repo-root-rglob",
            ),
            pytest.param(
                {"claude/.claude/hooks/tests/test_x.py": 'def test_a():\n    return list(REPO_ROOT.glob("*"))\n'},
                "claude/.claude/hooks/tests/test_x.py",
                id="repo-root-glob",
            ),
            pytest.param(
                {"claude/.claude/hooks/tests/test_x.py": "def test_a():\n    return list(REPO_ROOT.iterdir())\n"},
                "claude/.claude/hooks/tests/test_x.py",
                id="repo-root-iterdir",
            ),
            pytest.param(
                {"claude/.claude/hooks/tests/test_x.py": "def test_a():\n    return list(os.walk(REPO_ROOT))\n"},
                "claude/.claude/hooks/tests/test_x.py",
                id="os-walk-over-repo-root",
            ),
            pytest.param(
                {
                    "claude/.claude/scripts/tests/test_x.py": (
                        'ROOT = Path(__file__).resolve().parents[4]\n'
                        'def test_a():\n    return list(ROOT.rglob("*.md"))\n'
                    ),
                },
                "claude/.claude/scripts/tests/test_x.py",
                id="rglob-over-a-name-the-resolver-binds-to-the-repo-root",
            ),
            pytest.param(
                {
                    "claude/.claude/hooks/tests/helper_x.py": 'DOC_PATH = "docs/x.md"\n',
                    "claude/.claude/hooks/tests/test_x.py": "from .helper_x import DOC_PATH\n",
                },
                "claude/.claude/hooks/tests/test_x.py",
                id="helper-constant-imported-by-name",
            ),
            pytest.param(
                {
                    "claude/.claude/hooks/tests/helper_x.py": 'DOC_PATH = "docs/x.md"\n',
                    "claude/.claude/hooks/tests/test_x.py": "from . import helper_x\nP = helper_x.DOC_PATH\n",
                },
                "claude/.claude/hooks/tests/test_x.py",
                id="helper-constant-read-as-a-module-attribute",
            ),
            pytest.param(
                {
                    "claude/.claude/hooks/tests/helper_x.py": 'def doc_text():\n    return Path("docs/x.md").read_text()\n',
                    "claude/.claude/hooks/tests/test_x.py": "from .helper_x import doc_text\n",
                },
                "claude/.claude/hooks/tests/test_x.py",
                id="helper-function-holding-a-docs-literal",
            ),
            pytest.param(
                {
                    "claude/.claude/hooks/tests/helper_x.py": (
                        'DOC_PATH = "docs/x.md"\ndef read_doc():\n    return Path(DOC_PATH).read_text()\n'
                    ),
                    "claude/.claude/hooks/tests/test_x.py": "from .helper_x import read_doc\n",
                },
                "claude/.claude/hooks/tests/test_x.py",
                id="helper-function-reading-docs-through-a-constant-in-its-own-module",
            ),
            pytest.param(
                {
                    "claude/.claude/hooks/tests/helper_a.py": 'DOC_PATH = "docs/x.md"\n',
                    "claude/.claude/hooks/tests/helper_b.py": "from .helper_a import DOC_PATH\nCHAINED = DOC_PATH\n",
                    "claude/.claude/hooks/tests/test_x.py": "from .helper_b import CHAINED\n",
                },
                "claude/.claude/hooks/tests/test_x.py",
                id="two-helper-chain",
            ),
            pytest.param(
                {
                    "claude/.claude/hooks/tests/helper_a.py": "from .helper_b import CHAIN_B\nCHAIN_A = CHAIN_B\n",
                    "claude/.claude/hooks/tests/helper_b.py": "from .helper_c import CHAIN_C\nCHAIN_B = CHAIN_C\n",
                    "claude/.claude/hooks/tests/helper_c.py": 'CHAIN_C = "docs/x.md"\n',
                    "claude/.claude/hooks/tests/test_x.py": "from .helper_a import CHAIN_A\n",
                },
                "claude/.claude/hooks/tests/test_x.py",
                id="three-helper-chain-ordered-consumer-before-producer",
            ),
            pytest.param(
                {
                    "claude/.claude/hooks/tests/helper_x.py": 'DOC_PATH: str = "docs/x.md"\n',
                    "claude/.claude/hooks/tests/test_x.py": "from .helper_x import DOC_PATH\n",
                },
                "claude/.claude/hooks/tests/test_x.py",
                id="helper-constant-annotated-assignment",
            ),
            pytest.param(
                {
                    "claude/.claude/hooks/tests/helper_x.py": 'class Paths:\n    DOC_PATH = "docs/x.md"\n',
                    "claude/.claude/hooks/tests/test_x.py": "from .helper_x import Paths\n",
                },
                "claude/.claude/hooks/tests/test_x.py",
                id="helper-constant-held-as-a-class-attribute",
            ),
            pytest.param(
                {
                    "claude/.claude/hooks/tests/helper_x.py": 'async def doc_text():\n    return Path("docs/x.md")\n',
                    "claude/.claude/hooks/tests/test_x.py": "from .helper_x import doc_text\n",
                },
                "claude/.claude/hooks/tests/test_x.py",
                id="helper-async-function-holding-a-docs-literal",
            ),
            pytest.param(
                {
                    "claude/.claude/hooks/tests/helper_x.py": 'OTHER, DOC_PATH = 1, "docs/x.md"\n',
                    "claude/.claude/hooks/tests/test_x.py": "from .helper_x import DOC_PATH\n",
                },
                "claude/.claude/hooks/tests/test_x.py",
                id="helper-constant-bound-by-tuple-unpacking",
            ),
            pytest.param(
                {
                    "claude/.claude/scripts/tests/helper_x.py": "OTHER = 1\n",
                    "claude/.claude/hooks/tests/helper_x.py": 'DOC_PATH = "docs/x.md"\n',
                    "claude/.claude/hooks/tests/test_x.py": "from .helper_x import DOC_PATH\n",
                },
                "claude/.claude/hooks/tests/test_x.py",
                id="two-modules-sharing-a-stem-only-one-holds-the-docs-literal",
            ),
            pytest.param(
                {
                    "claude/.claude/hooks/tests/helper_x.py": 'DOC_PATH = "docs/x.md"\n',
                    "claude/.claude/scripts/tests/helper_x.py": "OTHER = 1\n",
                    "claude/.claude/hooks/tests/test_x.py": "from .helper_x import DOC_PATH\n",
                },
                "claude/.claude/hooks/tests/test_x.py",
                id="two-modules-sharing-a-stem-the-docs-literal-holder-listed-first",
            ),
            pytest.param(
                {
                    "claude/.claude/hooks/tests/helper_x.py": 'DOC_PATH = "docs/x.md"\n',
                    "claude/.claude/hooks/tests/test_x.py": "from .helper_x import *\ndef test_a():\n    return DOC_PATH\n",
                },
                "claude/.claude/hooks/tests/test_x.py",
                id="helper-constant-reached-through-a-star-import",
            ),
        ],
    )
    def test_the_scan_flags_each_docs_read_shape(self, sources, flagged_key):
        assert flagged_key in _docs_reading_modules(sources)

    @pytest.mark.parametrize(
        ("sources", "unflagged_key"),
        [
            pytest.param(
                {"claude/.claude/hooks/tests/test_x.py": '"""docs/x.md is the target."""\nx = 1\n'},
                "claude/.claude/hooks/tests/test_x.py",
                id="module-docstring",
            ),
            pytest.param(
                {"claude/.claude/hooks/tests/test_x.py": 'class TestA:\n    """docs/x.md is the target."""\n    x = 1\n'},
                "claude/.claude/hooks/tests/test_x.py",
                id="class-docstring",
            ),
            pytest.param(
                {"claude/.claude/hooks/tests/test_x.py": 'def test_a():\n    """docs/x.md is the target."""\n    return 1\n'},
                "claude/.claude/hooks/tests/test_x.py",
                id="function-docstring",
            ),
            pytest.param(
                {
                    "claude/.claude/hooks/tests/test_x.py": (
                        'async def test_a():\n    """docs/x.md is the target."""\n    return 1\n'
                    ),
                },
                "claude/.claude/hooks/tests/test_x.py",
                id="async-function-docstring",
            ),
            pytest.param(
                {"claude/.claude/hooks/tests/test_x.py": 'def test_a(err):\n    assert str("docs/x.md") in err\n'},
                "claude/.claude/hooks/tests/test_x.py",
                id="in-needle-wrapped-in-a-call",
            ),
            pytest.param(
                {"claude/.claude/hooks/tests/test_x.py": "# See docs/x.md.\nx = 1\n"},
                "claude/.claude/hooks/tests/test_x.py",
                id="comment-mention",
            ),
            pytest.param(
                {"claude/.claude/hooks/tests/test_x.py": 'def test_a(err):\n    assert "docs/x.md" in err\n'},
                "claude/.claude/hooks/tests/test_x.py",
                id="in-needle",
            ),
            pytest.param(
                {"claude/.claude/hooks/tests/test_x.py": 'def test_a(err):\n    assert "docs/x.md" not in err\n'},
                "claude/.claude/hooks/tests/test_x.py",
                id="not-in-needle",
            ),
            pytest.param(
                {"claude/.claude/hooks/tests/test_x.py": 'MESSAGE = "see docs/x.md"\n'},
                "claude/.claude/hooks/tests/test_x.py",
                id="prose-containing-a-docs-path",
            ),
            pytest.param(
                {"claude/.claude/hooks/tests/test_x.py": 'WORD = "docstring"\n'},
                "claude/.claude/hooks/tests/test_x.py",
                id="word-starting-with-docs",
            ),
            pytest.param(
                {"claude/.claude/hooks/tests/test_x.py": 'P = "docs-site/x"\n'},
                "claude/.claude/hooks/tests/test_x.py",
                id="sibling-directory-sharing-the-docs-prefix",
            ),
            pytest.param(
                {"claude/.claude/hooks/tests/test_x.py": 'FILE_TEXT = "docs\\n"\n'},
                "claude/.claude/hooks/tests/test_x.py",
                id="the-word-docs-followed-by-a-newline",
            ),
            pytest.param(
                {"claude/.claude/hooks/tests/test_x.py": 'def test_a(tmp_path):\n    return list(tmp_path.rglob("*"))\n'},
                "claude/.claude/hooks/tests/test_x.py",
                id="rglob-over-a-temporary-directory",
            ),
            pytest.param(
                {
                    "claude/.claude/hooks/tests/helper_x.py": 'DOC_PATH = "docs/x.md"\nOTHER = 1\n',
                    "claude/.claude/hooks/tests/test_x.py": "from .helper_x import OTHER\nV = OTHER\n",
                },
                "claude/.claude/hooks/tests/test_x.py",
                id="importer-using-only-a-helper-name-that-holds-no-docs-literal",
            ),
        ],
    )
    def test_the_scan_does_not_flag_prose_needles_or_unrelated_reads(self, sources, unflagged_key):
        assert unflagged_key not in _docs_reading_modules(sources)

    @pytest.mark.parametrize(
        ("sources", "missed_key"),
        [
            pytest.param(
                {"claude/.claude/hooks/tests/test_x.py": 'P = "../docs/x.md"\n'},
                "claude/.claude/hooks/tests/test_x.py",
                id="docs-segment-not-at-the-start-of-the-literal",
            ),
            pytest.param(
                {
                    "claude/.claude/hooks/tests/test_x.py": (
                        '_ROOT = resolve()\ndef test_a():\n    return list(_ROOT.rglob("*.md"))\n'
                    ),
                },
                "claude/.claude/hooks/tests/test_x.py",
                id="call-bound-root",
            ),
            pytest.param(
                {
                    "claude/.claude/hooks/tests/test_x.py": (
                        'from helpers import REPO_ROOT as ROOT\ndef test_a():\n    return list(ROOT.rglob("*.md"))\n'
                    ),
                },
                "claude/.claude/hooks/tests/test_x.py",
                id="import-alias-of-the-repo-root",
            ),
            pytest.param(
                {
                    "claude/.claude/hooks/tests/test_x.py": (
                        'def test_a():\n    return glob.glob(str(REPO_ROOT / "**" / "*.md"), recursive=True)\n'
                    ),
                },
                "claude/.claude/hooks/tests/test_x.py",
                id="glob-glob",
            ),
            pytest.param(
                {"claude/.claude/hooks/tests/test_x.py": "def test_a():\n    return list(os.walk(str(REPO_ROOT)))\n"},
                "claude/.claude/hooks/tests/test_x.py",
                id="os-walk-over-a-wrapped-root",
            ),
            pytest.param(
                {
                    "claude/.claude/hooks/tests/helper_x.py": 'if True:\n    DOC_PATH = "docs/x.md"\n',
                    "claude/.claude/hooks/tests/test_x.py": "from .helper_x import DOC_PATH\n",
                },
                "claude/.claude/hooks/tests/test_x.py",
                id="helper-constant-assigned-inside-an-if",
            ),
            pytest.param(
                {
                    "claude/.claude/hooks/tests/helper_x.py": 'try:\n    DOC_PATH = "docs/x.md"\nexcept Exception:\n    pass\n',
                    "claude/.claude/hooks/tests/test_x.py": "from .helper_x import DOC_PATH\n",
                },
                "claude/.claude/hooks/tests/test_x.py",
                id="helper-constant-assigned-inside-a-try",
            ),
            pytest.param(
                {
                    "claude/.claude/hooks/tests/helper_x.py": 'with open_context():\n    DOC_PATH = "docs/x.md"\n',
                    "claude/.claude/hooks/tests/test_x.py": "from .helper_x import DOC_PATH\n",
                },
                "claude/.claude/hooks/tests/test_x.py",
                id="helper-constant-assigned-inside-a-with",
            ),
            pytest.param(
                {
                    "claude/.claude/hooks/tests/helper_x.py": 'if True:\n    def doc_text():\n        return Path("docs/x.md")\n',
                    "claude/.claude/hooks/tests/test_x.py": "from .helper_x import doc_text\n",
                },
                "claude/.claude/hooks/tests/test_x.py",
                id="helper-function-defined-inside-an-if",
            ),
            pytest.param(
                {
                    "claude/.claude/hooks/tests/helper_x.py": 'DOC_PATHS = []\nDOC_PATHS += ["docs/x.md"]\n',
                    "claude/.claude/hooks/tests/test_x.py": "from .helper_x import DOC_PATHS\n",
                },
                "claude/.claude/hooks/tests/test_x.py",
                id="helper-constant-extended-by-an-augmented-assignment",
            ),
            pytest.param(
                {
                    "claude/.claude/hooks/tests/helper_a.py": 'DOC_PATH = "docs/x.md"\n',
                    "claude/.claude/hooks/tests/helper_b.py": "from .helper_a import DOC_PATH\n",
                    "claude/.claude/hooks/tests/test_x.py": "from .helper_b import DOC_PATH\n",
                },
                "claude/.claude/hooks/tests/test_x.py",
                id="name-re-exported-through-a-module-the-test-imports-from",
            ),
            pytest.param(
                {
                    "claude/.claude/hooks/tests/test_x.py": (
                        'def test_a():\n    return list(Path(__file__).resolve().parents[4].rglob("*.md"))\n'
                    ),
                },
                "claude/.claude/hooks/tests/test_x.py",
                id="enumeration-over-an-unnamed-repo-root-receiver",
            ),
            pytest.param(
                {"claude/.claude/hooks/tests/test_x.py": "def test_a():\n    return os.listdir(REPO_ROOT)\n"},
                "claude/.claude/hooks/tests/test_x.py",
                id="os-listdir-over-the-repo-root",
            ),
            pytest.param(
                {"claude/.claude/hooks/tests/test_x.py": "def test_a():\n    return list(os.scandir(REPO_ROOT))\n"},
                "claude/.claude/hooks/tests/test_x.py",
                id="os-scandir-over-the-repo-root",
            ),
            pytest.param(
                {
                    "claude/.claude/hooks/tests/conftest.py": (
                        'def docs_fixture():\n    return Path("docs/x.md")\n'
                    ),
                    "claude/.claude/hooks/tests/test_x.py": "def test_a(docs_fixture):\n    pass\n",
                },
                "claude/.claude/hooks/tests/test_x.py",
                id="conftest-fixture-taken-by-parameter-name",
            ),
        ],
    )
    def test_the_scan_misses_each_documented_gap_shape(self, sources, missed_key):
        # Pins the known-miss lines in `_docs_reading_modules` that name a source shape, so widening the scan is deliberate.
        # The non-reader, in/not-in and docstring lines are pinned by the audit and unflag tests instead.
        # The evals/ and subprocess or importlib lines name no shape to pin.
        assert missed_key not in _docs_reading_modules(sources)

    def test_the_scan_names_the_line_and_the_signal_or_the_carrying_name_as_evidence(self):
        sources = {
            "claude/.claude/hooks/tests/helper_x.py": 'X = 1\nDOC_PATH = "docs/x.md"\n',
            "claude/.claude/hooks/tests/test_x.py": "import os\nfrom .helper_x import DOC_PATH\n",
        }
        flagged = _docs_reading_modules(sources)
        assert flagged["claude/.claude/hooks/tests/helper_x.py"] == "line 2: docs/ path literal 'docs/x.md'"
        assert flagged["claude/.claude/hooks/tests/test_x.py"] == "line 2: references DOC_PATH"

    def test_the_scan_names_the_earliest_flag_when_a_module_has_several(self):
        sources = {"claude/.claude/hooks/tests/test_x.py": 'A = 1\nB = "docs/y.md"\nC = "docs/z.md"\n'}
        assert _docs_reading_modules(sources) == {
            "claude/.claude/hooks/tests/test_x.py": "line 2: docs/ path literal 'docs/y.md'",
        }

    def test_the_scan_names_the_first_line_that_references_a_carrying_name_used_on_several_lines(self):
        sources = {
            "claude/.claude/hooks/tests/helper_x.py": 'DOC_PATH = "docs/x.md"\n',
            "claude/.claude/hooks/tests/test_x.py": "from .helper_x import DOC_PATH\nimport os\nX = DOC_PATH\n",
        }
        assert _docs_reading_modules(sources)["claude/.claude/hooks/tests/test_x.py"] == "line 1: references DOC_PATH"

    def test_the_scan_names_the_earliest_literal_when_one_statement_holds_several(self):
        # The nested tuple puts the line-1 literal one level deeper than the line-2 literal in the statement's tree.
        sources = {"claude/.claude/hooks/tests/test_x.py": 'X = [("docs/a.md",),\n "docs/b.md"]\n'}
        assert _docs_reading_modules(sources) == {
            "claude/.claude/hooks/tests/test_x.py": "line 1: docs/ path literal 'docs/a.md'",
        }


class TestTestTreeModules:
    def test_a_plugin_test_tree_returns_the_modules_directly_under_it_but_not_a_nested_or_outside_py_file(self, tmp_path):
        plugin_test_module = "plugins/example/tests/test_x.py"
        plugin_helper_module = "plugins/example/tests/helper_x.py"
        nested_module = "plugins/example/tests/nested/test_deep.py"
        outside_module = "plugins/example/not_a_test_tree.py"
        (tmp_path / nested_module).parent.mkdir(parents=True)
        for seeded_module in (plugin_test_module, plugin_helper_module, nested_module, outside_module):
            (tmp_path / seeded_module).write_text("")

        assert _test_tree_modules(tmp_path) == [plugin_helper_module, plugin_test_module]


# Each pair is (select-tests.py attribute of a hand-audited AGENTS_DIR target,
# name of the test in that target that reads the real agents directory).
_HAND_AUDITED_AGENTS_DIR_READERS: tuple[tuple[str, str], ...] = (
    ("TRANSCRIPT_COST_COUNTS_TEST_PATH", "test_every_tracked_agent_stem_matches_the_charset"),
    ("TRANSCRIPT_REDACTION_TEST_PATH", "test_real_agents_directory_allowlists_code_writer"),
    ("MEASURE_SUBAGENT_MODEL_RESOLUTION_TEST", "test_staff_backend_engineer_declared_model_is_sonnet"),
    ("REPLAY_BENCH_ARMS_TEST_PATH", "test_the_real_file_yields_the_fields_the_bare_writer_copies"),
)


class TestSelectPytestTargets:
    def test_hooks_change_selects_hooks_tests_and_transcript_analysis(self):
        result = _mod.select_pytest_targets(["claude/.claude/hooks/deny-example.py"])
        assert result.is_full_suite is False
        assert set(result.target_paths) == {
            _mod.HOOKS_TESTS_DIR, _mod.TRANSCRIPT_ANALYSIS_TEST_GLOB, _mod.TRANSCRIPT_DENIALS_TEST_PATH,
            _mod.TICKET_REFERENCE_DISCIPLINE_TEST_PATH,
        }
        assert _mod.HOOK_HELPERS_RUN_BY_SCRIPTS_TESTS, "an empty tuple would let the loop below pass vacuously"
        for helper_path in _mod.HOOK_HELPERS_RUN_BY_SCRIPTS_TESTS:
            helper_result = _mod.select_pytest_targets([helper_path])
            assert helper_result.is_full_suite is False
            assert {_mod.HOOKS_TESTS_DIR, _mod.SCRIPTS_TESTS_DIR} <= set(helper_result.target_paths), helper_path

    def test_hooks_dir_shell_script_change_also_selects_scripts_tests(self):
        """Only the shared library adds the main-session gate's test, since TestRepoPathsTheHarnessReadsFromGit runs
        `git ls-files` on it from a function body."""
        hooks_dir_shell_script_targets = {
            _mod.HOOKS_TESTS_DIR, _mod.TRANSCRIPT_ANALYSIS_TEST_GLOB, _mod.TRANSCRIPT_DENIALS_TEST_PATH,
            _mod.SCRIPTS_TESTS_DIR,
        }
        for changed_path, expected_targets in (
            ("claude/.claude/hooks/deny-example.sh", hooks_dir_shell_script_targets),
            (
                _mod.HOOKS_SHARED_LIB_SH,
                hooks_dir_shell_script_targets | {_mod.MEASURE_MAIN_SESSION_RULE_ADHERENCE_TEST},
            ),
        ):
            result = _mod.select_pytest_targets([changed_path])
            assert result.is_full_suite is False
            assert set(result.target_paths) == expected_targets, changed_path

    def test_scripts_change_also_selects_ticket_reference_discipline_test(self):
        result = _mod.select_pytest_targets(["claude/.claude/scripts/mark-terminal.py"])
        assert result.is_full_suite is False
        assert set(result.target_paths) == {
            _mod.SCRIPTS_TESTS_DIR, _mod.TICKET_REFERENCE_DISCIPLINE_TEST_PATH,
        }

    def test_scripts_dir_shell_script_change_also_selects_hooks_and_skills_tests(self):
        result = _mod.select_pytest_targets(["claude/.claude/scripts/new-migration.sh"])
        assert result.is_full_suite is False
        assert set(result.target_paths) == {_mod.SCRIPTS_TESTS_DIR, _mod.HOOKS_TESTS_DIR, _mod.SKILLS_TESTS_DIR}

    def test_scripts_dir_nested_shell_script_change_also_selects_hooks_tests(self):
        """_is_under matches any depth under SCRIPTS_DIR, not just top-level --
        a shell script in a scripts subdirectory (e.g. lib/) must still pull
        in HOOKS_TESTS_DIR the same as a top-level one."""
        result = _mod.select_pytest_targets(["claude/.claude/scripts/lib/helper.sh"])
        assert result.is_full_suite is False
        assert set(result.target_paths) == {_mod.SCRIPTS_TESTS_DIR, _mod.HOOKS_TESTS_DIR, _mod.SKILLS_TESTS_DIR}

    def test_scripts_dir_extensionless_change_also_selects_hooks_tests(self):
        """test_shellcheck.py's own discovery (KNOWN_EXTENSIONLESS_SHELL_FILES)
        finds shell scripts by shebang, not just by .sh suffix -- an
        extensionless script under claude/.claude/scripts/ must select
        HOOKS_TESTS_DIR the same as a .sh-suffixed one."""
        result = _mod.select_pytest_targets(["claude/.claude/scripts/new-helper"])
        assert result.is_full_suite is False
        assert set(result.target_paths) == {_mod.SCRIPTS_TESTS_DIR, _mod.HOOKS_TESTS_DIR, _mod.SKILLS_TESTS_DIR}

    def test_sibling_directory_sharing_scripts_dir_prefix_does_not_match(self):
        """claude/.claude/scripts-other/ shares SCRIPTS_DIR's string prefix
        but is a distinct sibling directory -- _is_under's directory-boundary
        check (path == directory or startswith directory + "/") must not
        treat it as under claude/.claude/scripts. A non-.py extension keeps
        this scoped to that boundary check rather than also exercising
        _is_py_source_under_claude_or_plugins, which would match a .py file
        here regardless of the SCRIPTS_DIR boundary."""
        result = _mod.select_pytest_targets(["claude/.claude/scripts-other/x.md"])
        assert result.is_full_suite is True
        assert result.reason == "unmatched-path"

    def test_root_scripts_dir_sibling_sharing_prefix_does_not_match(self):
        """scripts-old/ shares ROOT_SCRIPTS_DIR's string prefix but is a distinct
        sibling directory -- _is_under's directory-boundary check must not
        treat it as under scripts/."""
        result = _mod.select_pytest_targets(["scripts-old/x.sh"])
        assert result.is_full_suite is True
        assert result.reason == "unmatched-path"

    def test_skill_md_change_selects_skills_tests_transcript_analysis_and_doc_counts(self):
        result = _mod.select_pytest_targets(["claude-skills/skills/test-conventions/SKILL.md"])
        assert result.is_full_suite is False
        assert set(result.target_paths) == {
            _mod.SKILLS_TESTS_DIR, _mod.TRANSCRIPT_ANALYSIS_TEST_GLOB, _mod.TRANSCRIPT_DENIALS_TEST_PATH,
            _mod.DOC_COUNTS_TEST_PATH,
        }

    def test_skill_auxiliary_md_change_selects_skills_tests(self):
        result = _mod.select_pytest_targets(["claude-skills/skills/test-conventions/REFERENCES.md"])
        assert result.is_full_suite is False
        assert result.target_paths == (_mod.SKILLS_TESTS_DIR,)

    def test_skill_routing_md_change_selects_skills_tests(self):
        """Same _is_skill_auxiliary_md_change rule as the REFERENCES.md case
        above, for a filename in SKILL_AUXILIARY_MD_NAMES -- but this exact
        ROUTING.md is also PLAN_REVIEW_ROUTING_MD (GH-847): see
        test_plan_review_routing_md_change_also_selects_hooks_tests for that
        cross-domain exception's own coverage."""
        result = _mod.select_pytest_targets(["claude-skills/skills/plan-review/ROUTING.md"])
        assert result.is_full_suite is False
        assert set(result.target_paths) == {_mod.SKILLS_TESTS_DIR, _mod.HOOKS_TESTS_DIR}

    def test_skill_default_template_md_change_selects_skills_tests(self):
        result = _mod.select_pytest_targets(["claude-skills/skills/pr-description/DEFAULT_TEMPLATE.md"])
        assert result.is_full_suite is False
        assert result.target_paths == (_mod.SKILLS_TESTS_DIR,)

    def test_skill_auxiliary_files_module_change_also_selects_skills_tests(self):
        result = _mod.select_pytest_targets([_mod.SKILL_AUXILIARY_FILES_MODULE])
        assert result.is_full_suite is False
        assert _mod.SKILLS_TESTS_DIR in result.target_paths

    def test_timing_split_module_change_also_selects_the_pytest_collection_config_test(self):
        result = _mod.select_pytest_targets([_mod.TIMING_SPLIT_MODULE])
        assert result.is_full_suite is False
        assert _mod.PYTEST_COLLECTION_CONFIG_TEST_PATH in result.target_paths
        assert _mod.SCRIPTS_TESTS_DIR in result.target_paths

    def test_cpu_saturating_shim_test_change_selects_the_pytest_collection_config_guard(self):
        """test_pytest_collection_config.py's guard collects the shim test file for its saturates_cpu mark, so a
        change to that file must select the guard, by whichever rule."""
        result = _mod.select_pytest_targets(["claude/.claude/scripts/tests/test_cursor_adapter_shim_hook_run.py"])
        assert result.is_full_suite is False
        assert _selection_covers(result.target_paths, _mod.PYTEST_COLLECTION_CONFIG_TEST_PATH)

    def test_non_skill_auxiliary_file_under_skills_is_unmatched_and_falls_open(self):
        result = _mod.select_pytest_targets(["claude-skills/skills/test-conventions/scratch.md"])
        assert result.is_full_suite is True
        assert result.reason == "unmatched-path"

    def test_lovable_cloud_change_selects_lovable_cloud_tests(self):
        result = _mod.select_pytest_targets(["plugins/lovable-cloud/README.md"])
        assert result.is_full_suite is False
        assert result.target_paths == (_mod.LOVABLE_CLOUD_TESTS_DIR,)

    def test_lovable_cloud_plugin_manifest_change_also_selects_skills_tests(self):
        result = _mod.select_pytest_targets(["plugins/lovable-cloud/.claude-plugin/plugin.json"])
        assert result.is_full_suite is False
        assert set(result.target_paths) == {_mod.LOVABLE_CLOUD_TESTS_DIR, _mod.SKILLS_TESTS_DIR}

    def test_other_plugin_manifest_change_also_selects_skills_tests(self):
        """A plugin with no directory-wide DOMAIN_RULES entry of its own must
        still match _is_plugin_manifest_change rather than falling through to
        unmatched-path."""
        result = _mod.select_pytest_targets(["plugins/claude-hook-review/.claude-plugin/plugin.json"])
        assert result.is_full_suite is False
        assert result.target_paths == (_mod.SKILLS_TESTS_DIR,)

    def test_manifest_one_level_too_shallow_is_not_a_manifest_change(self):
        """No .claude-plugin/ segment: a three-part path.
        _is_plugin_manifest_change requires exactly 4 parts, unlike sibling
        predicates that accept len(parts) > 3."""
        assert not _mod._is_plugin_manifest_change("plugins/claude-hook-review/plugin.json")

    def test_manifest_wrong_middle_directory_is_not_a_manifest_change(self):
        """Right depth and filename, wrong directory. Isolates the
        parts[2] == ".claude-plugin" check from the predicate's other clauses."""
        assert not _mod._is_plugin_manifest_change("plugins/claude-hook-review/hooks/plugin.json")

    def test_manifest_one_level_too_deep_is_not_a_manifest_change(self):
        """A file nested under .claude-plugin/ rather than directly in it.
        The predicate's own comment names this shape as the reason it is
        narrower than _is_plugin_subpath."""
        assert not _mod._is_plugin_manifest_change(
            "plugins/claude-hook-review/.claude-plugin/sub/plugin.json"
        )

    def test_manifest_wrong_filename_is_not_a_manifest_change(self):
        """Right directory, wrong file. test_plugin_manifests.py globs
        plugin.json specifically, not every file under .claude-plugin/."""
        assert not _mod._is_plugin_manifest_change("plugins/claude-hook-review/.claude-plugin/other.json")

    def test_manifest_outside_plugins_dir_is_not_a_manifest_change(self):
        """Right depth, directory, and filename, but not under plugins/.
        Isolates the parts[0] == PLUGINS_DIR check from the predicate's other clauses."""
        assert not _mod._is_plugin_manifest_change("vendor/claude-hook-review/.claude-plugin/plugin.json")

    def test_lovable_cloud_hooks_change_also_selects_hooks_tests(self):
        result = _mod.select_pytest_targets(["plugins/lovable-cloud/hooks/deny-example.sh"])
        assert result.is_full_suite is False
        assert set(result.target_paths) == {_mod.LOVABLE_CLOUD_TESTS_DIR, _mod.HOOKS_TESTS_DIR}

    def test_lovable_cloud_skills_change_also_selects_skills_tests(self):
        result = _mod.select_pytest_targets(["plugins/lovable-cloud/skills/lovable-cloud-knowledge/SKILL.md"])
        assert result.is_full_suite is False
        assert set(result.target_paths) == {_mod.LOVABLE_CLOUD_TESTS_DIR, _mod.SKILLS_TESTS_DIR}

    def test_lovable_cloud_agents_change_also_selects_skills_and_hooks_tests(self):
        """plugins/lovable-cloud/agents/ need not exist on disk: this selection
        must hold the moment it's added."""
        result = _mod.select_pytest_targets(["plugins/lovable-cloud/agents/reviewer.md"])
        assert result.is_full_suite is False
        assert set(result.target_paths) == {
            _mod.LOVABLE_CLOUD_TESTS_DIR, _mod.SKILLS_TESTS_DIR, _mod.HOOKS_TESTS_DIR,
        }

    def test_lovable_cloud_scripts_shell_file_change_also_selects_hooks_tests(self):
        result = _mod.select_pytest_targets(["plugins/lovable-cloud/scripts/new-migration"])
        assert result.is_full_suite is False
        assert set(result.target_paths) == {_mod.LOVABLE_CLOUD_TESTS_DIR, _mod.HOOKS_TESTS_DIR}

        result = _mod.select_pytest_targets(["plugins/lovable-cloud/lib/token-path.sh"])
        assert result.is_full_suite is False
        assert set(result.target_paths) == {_mod.LOVABLE_CLOUD_TESTS_DIR, _mod.HOOKS_TESTS_DIR}

    def test_skill_management_scripts_change_also_selects_hooks_tests(self):
        result = _mod.select_pytest_targets(["plugins/skill-management/scripts/validate_skill_structure.py"])
        assert result.is_full_suite is False
        assert set(result.target_paths) == {
            _mod.SKILLS_TESTS_DIR, _mod.TICKET_REFERENCE_DISCIPLINE_TEST_PATH,
            *_mod.HOOKS_TESTS_IMPORTING_SKILL_STRUCTURE_VALIDATOR,
            *_mod.SCRIPTS_TESTS_IMPORTING_SKILL_STRUCTURE_VALIDATOR,
        }

    def test_skill_management_scripts_shell_script_change_falls_open(self):
        """Scoped to .py files only, so a .sh file here (none exists today)
        must fall open to the full suite rather than be claimed by this
        narrow exception ahead of test_shellcheck.py's repo-wide sweep. This
        mirrors the fall-open safety net every other plugin's scripts/
        directory already gets."""
        result = _mod.select_pytest_targets(["plugins/skill-management/scripts/new-hook.sh"])
        assert result.is_full_suite is True
        assert result.reason == "unmatched-path"

    def test_skill_evals_runner_change_selects_skills_tests(self):
        result = _mod.select_pytest_targets([_mod.SKILL_EVALS_RUNNER])
        assert result.is_full_suite is False
        assert set(result.target_paths) == {_mod.SKILLS_TESTS_DIR, *_mod.EVALS_TEST_TARGETS}

    def test_evals_readme_change_selects_skills_tests_rather_than_falling_open(self):
        result = _mod.select_pytest_targets([_mod.EVALS_README_MD])
        assert result.is_full_suite is False
        assert set(result.target_paths) == {_mod.SKILLS_TESTS_DIR}

    def test_review_bench_dir_change_selects_every_evals_test_target(self):
        result = _mod.select_pytest_targets([f"{_mod.REVIEW_BENCH_DIR}/defects.py"])
        assert result.is_full_suite is False
        assert set(result.target_paths) == set(_mod.EVALS_TEST_TARGETS)

    def test_review_bench_runner_change_selects_every_evals_test_target(self):
        result = _mod.select_pytest_targets([_mod.REVIEW_BENCH_RUNNER])
        assert result.is_full_suite is False
        assert set(result.target_paths) == set(_mod.EVALS_TEST_TARGETS)

    def test_review_bench_fixtures_dir_change_selects_every_evals_test_target(self):
        result = _mod.select_pytest_targets([f"{_mod.REVIEW_BENCH_FIXTURES_DIR}/normal-success/session-1.jsonl"])
        assert result.is_full_suite is False
        assert set(result.target_paths) == set(_mod.EVALS_TEST_TARGETS)

    def test_review_bench_test_glob_member_change_selects_itself(self):
        result = _mod.select_pytest_targets(["evals/test_review_bench_mining.py"])
        assert result.is_full_suite is False
        assert set(result.target_paths) == set(_mod.EVALS_TEST_TARGETS)

    def test_explore_recall_fixture_change_selects_every_evals_test_target(self):
        result = _mod.select_pytest_targets([_mod.MEASURE_EXPLORE_RECALL_FIXTURE])
        assert result.is_full_suite is False
        assert set(result.target_paths) == set(_mod.EVALS_TEST_TARGETS)

    def test_measure_subagent_model_resolution_test_change_also_selects_test_select_tests(self):
        result = _mod.select_pytest_targets([_mod.MEASURE_SUBAGENT_MODEL_RESOLUTION_TEST])
        assert result.is_full_suite is False
        assert set(result.target_paths) == {*_mod.EVALS_TEST_TARGETS, _mod.SELECT_TESTS_TEST_PATH}

    def test_replay_bench_arms_test_change_also_selects_its_own_domain_and_test_select_tests(self):
        result = _mod.select_pytest_targets([_mod.REPLAY_BENCH_ARMS_TEST_PATH])
        assert result.is_full_suite is False
        assert set(result.target_paths) == {_mod.REPLAY_BENCH_TEST_GLOB, _mod.SELECT_TESTS_TEST_PATH}

    @pytest.mark.parametrize(("target_attribute", "_reader_test_name"), _HAND_AUDITED_AGENTS_DIR_READERS)
    def test_a_hand_audited_agents_dir_reader_change_selects_test_select_tests(
        self, target_attribute, _reader_test_name,
    ):
        result = _mod.select_pytest_targets([getattr(_mod, target_attribute)])
        assert result.is_full_suite is False, f"{target_attribute} selects the full suite, which hides a missing row"
        assert _mod.SELECT_TESTS_TEST_PATH in result.target_paths

    def test_measure_explore_recall_test_change_selects_its_own_test(self):
        result = _mod.select_pytest_targets([_mod.MEASURE_EXPLORE_RECALL_TEST])
        assert result.is_full_suite is False
        assert set(result.target_paths) == set(_mod.EVALS_TEST_TARGETS)

    def test_evals_test_targets_name_exactly_the_seven_evals_test_sets(self):
        """Hand-typed literal, independent of the constant: every row that selects EVALS_TEST_TARGETS compares against
        the constant itself, so a member dropped from it would otherwise pass all of them."""
        assert set(_mod.EVALS_TEST_TARGETS) == {
            "evals/test_review_bench*.py", "evals/test_replay_bench*.py",
            "evals/test_measure_subagent_model_resolution.py", "evals/test_measure_explore_recall.py",
            "evals/test_measure_main_session_rule_adherence.py", "evals/test_main_session_rule_adherence_fixtures.py",
            "evals/test_measure_skill_reinjection.py",
        }
        assert len(_mod.EVALS_TEST_TARGETS) == 7

    def test_evals_conftest_change_selects_every_test_it_applies_to(self):
        result = _mod.select_pytest_targets([_mod.EVALS_CONFTEST])
        assert result.is_full_suite is False
        assert set(result.target_paths) == set(_mod.EVALS_TEST_TARGETS)

    @pytest.mark.parametrize(
        "changed_path",
        [
            "MEASURE_MAIN_SESSION_RULE_ADHERENCE", "MEASURE_MAIN_SESSION_RULE_ADHERENCE_TEST",
            "MAIN_SESSION_RULE_ADHERENCE_FIXTURES_TEST", "MEASURE_SUBAGENT_MODEL_RESOLUTION", "SKILL_EVALS_RUNNER",
        ],
    )
    def test_main_session_adherence_gate_tests_are_selected_by_its_module_its_tests_and_its_imports(self, changed_path):
        result = _mod.select_pytest_targets([getattr(_mod, changed_path)])
        assert result.is_full_suite is False
        assert _mod.MEASURE_MAIN_SESSION_RULE_ADHERENCE_TEST in result.target_paths
        assert _mod.MAIN_SESSION_RULE_ADHERENCE_FIXTURES_TEST in result.target_paths

    def test_main_session_adherence_module_change_also_selects_test_select_tests(self):
        result = _mod.select_pytest_targets([_mod.MEASURE_MAIN_SESSION_RULE_ADHERENCE])
        assert result.is_full_suite is False
        assert set(result.target_paths) == {*_mod.EVALS_TEST_TARGETS, _mod.SELECT_TESTS_TEST_PATH}

    def test_skill_reinjection_eval_module_change_also_selects_test_select_tests(self):
        """test_select_tests.py walks the eval's imports in its import-closure test, which
        TestCrossDomainReadCompleteness cannot see."""
        result = _mod.select_pytest_targets([_mod.MEASURE_SKILL_REINJECTION])
        assert result.is_full_suite is False
        assert set(result.target_paths) == {*_mod.EVALS_TEST_TARGETS, _mod.SELECT_TESTS_TEST_PATH}

    def test_skill_reinjection_eval_test_change_selects_the_evals_tests(self):
        """The test path is hand-typed, so a constant retyped to another existing file fails here."""
        result = _mod.select_pytest_targets([_mod.MEASURE_SKILL_REINJECTION_TEST])
        assert result.is_full_suite is False
        assert set(result.target_paths) == set(_mod.EVALS_TEST_TARGETS)
        assert "evals/test_measure_skill_reinjection.py" in result.target_paths

    def test_evals_process_test_helpers_change_selects_every_evals_test_target(self):
        result = _mod.select_pytest_targets([_mod.EVALS_PROCESS_TEST_HELPERS])
        assert result.is_full_suite is False
        assert set(result.target_paths) == set(_mod.EVALS_TEST_TARGETS)

    def test_main_session_adherence_fixture_change_selects_the_evals_tests(self):
        result = _mod.select_pytest_targets([f"{_mod.MAIN_SESSION_RULE_ADHERENCE_FIXTURES_DIR}/o1-adherent.jsonl"])
        assert result.is_full_suite is False
        assert set(result.target_paths) == set(_mod.EVALS_TEST_TARGETS)

    def test_a_dispatch_project_fixture_change_selects_only_the_evals_tests(self):
        result = _mod.select_pytest_targets([f"{_mod.DISPATCH_PROJECT_FIXTURE_DIR}/page.py"])
        assert result.is_full_suite is False
        assert set(result.target_paths) == set(_mod.EVALS_TEST_TARGETS)

    @pytest.mark.parametrize(
        "path",
        [f"{_mod.TEMP_PROJECT_FIXTURE_DIR}/calculator.py", _mod.TEMP_PROJECT_STAGED_PATCH],
        ids=["temp_project_file", "temp_project_staged_patch"],
    )
    def test_a_temp_project_fixture_change_selects_the_evals_tests_and_the_trigger_detector_test(self, path):
        result = _mod.select_pytest_targets([path])
        assert result.is_full_suite is False
        assert set(result.target_paths) == {*_mod.EVALS_TEST_TARGETS, *_mod.SKILLS_TESTS_IMPORTING_SKILL_EVALS_RUNNER}
        assert "claude-skills/skills/tests/test_trigger_detector.py" in result.target_paths

    def test_config_dir_module_change_selects_the_main_session_adherence_gate_tests(self):
        result = _mod.select_pytest_targets(["claude/.claude/scripts/_config_dir.py"])
        assert _mod.MEASURE_MAIN_SESSION_RULE_ADHERENCE_TEST in result.target_paths
        assert _mod.MAIN_SESSION_RULE_ADHERENCE_FIXTURES_TEST in result.target_paths

    def test_measure_subagent_model_resolution_change_selects_its_own_test(self):
        result = _mod.select_pytest_targets([_mod.MEASURE_SUBAGENT_MODEL_RESOLUTION])
        assert result.is_full_suite is False
        assert set(result.target_paths) == set(_mod.EVALS_TEST_TARGETS)

    def test_measure_explore_recall_change_selects_its_own_test_and_the_sibling_pair(self):
        result = _mod.select_pytest_targets([_mod.MEASURE_EXPLORE_RECALL])
        assert result.is_full_suite is False
        assert set(result.target_paths) == set(_mod.EVALS_TEST_TARGETS)

    def test_review_bench_scripts_dependency_change_also_selects_review_bench_tests(self):
        """Membership rather than set equality, so the generic scripts-directory row can gain or lose its own
        targets without invalidating this row's assertion."""
        for dependency in sorted(_mod._REVIEW_BENCH_SCRIPTS_DEPENDENCIES):
            result = _mod.select_pytest_targets([dependency])
            assert result.is_full_suite is False, dependency
            assert _mod.REVIEW_BENCH_TEST_GLOB in result.target_paths, dependency

    def test_replay_bench_package_change_selects_the_replay_tests_and_test_select_tests(self):
        result = _mod.select_pytest_targets([f"{_mod.REPLAY_BENCH_DIR}/tasks.py"])
        assert result.is_full_suite is False
        assert set(result.target_paths) == {_mod.REPLAY_BENCH_TEST_GLOB, _mod.SELECT_TESTS_TEST_PATH}

    def test_replay_bench_runner_change_selects_the_replay_bench_target_set(self):
        result = _mod.select_pytest_targets([_mod.REPLAY_BENCH_RUNNER])
        assert result.is_full_suite is False
        assert set(result.target_paths) == {_mod.REPLAY_BENCH_TEST_GLOB, _mod.SELECT_TESTS_TEST_PATH}

    def test_replay_bench_test_glob_member_change_selects_itself(self):
        result = _mod.select_pytest_targets(["evals/test_replay_bench_tasks.py"])
        assert result.is_full_suite is False
        assert set(result.target_paths) == {_mod.REPLAY_BENCH_TEST_GLOB}

    def test_every_replay_bench_test_file_on_disk_selects_the_replay_tests(self):
        """The helper-only *_support.py modules hold no test of their own. A narrowed
        `_is_replay_bench_change` sends an edit to one to the full-suite fallback, which the
        `is_full_suite is False` assertion catches. A narrowed REPLAY_BENCH_TEST_GLOB is the case that would
        leave replay tests unselected, and the selected targets are expanded on disk, so it fails here too."""
        evals_dir = _REPO_ROOT / "evals"
        replay_test_files = sorted(evals_dir.glob("test_replay_bench*.py"))
        assert {path.name for path in replay_test_files} >= {
            "test_replay_bench_runner.py", "test_replay_bench_runner_support.py",
            "test_replay_bench_checks_support.py", "test_replay_bench_tasks_limits.py",
        }
        for changed_file in (*replay_test_files, evals_dir / "conftest.py"):
            relative_path = changed_file.relative_to(_REPO_ROOT).as_posix()
            result = _mod.select_pytest_targets([relative_path])
            assert result.is_full_suite is False, relative_path
            for replay_test_file in replay_test_files:
                replay_test_path = replay_test_file.relative_to(_REPO_ROOT).as_posix()
                assert _selection_covers(result.target_paths, replay_test_path), (relative_path, replay_test_path)

    def test_every_replay_bench_package_module_on_disk_selects_the_replay_tests(self):
        module_files = sorted((_REPO_ROOT / _mod.REPLAY_BENCH_DIR).glob("*.py"))
        assert {path.name for path in module_files} >= {"tasks.py", "runner.py", "checks.py"}
        replay_test_paths = [
            path.relative_to(_REPO_ROOT).as_posix() for path in sorted((_REPO_ROOT / "evals").glob("test_replay_bench*.py"))
        ]
        assert replay_test_paths
        for module_file in module_files:
            relative_path = module_file.relative_to(_REPO_ROOT).as_posix()
            result = _mod.select_pytest_targets([relative_path])
            assert result.is_full_suite is False, relative_path
            for replay_test_path in replay_test_paths:
                assert _selection_covers(result.target_paths, replay_test_path), (relative_path, replay_test_path)

    def test_replay_bench_scripts_dependency_change_also_selects_replay_bench_tests(self):
        for dependency in sorted(_mod._REVIEW_BENCH_SCRIPTS_DEPENDENCIES):
            result = _mod.select_pytest_targets([dependency])
            assert result.is_full_suite is False, dependency
            assert _mod.REPLAY_BENCH_TEST_GLOB in result.target_paths, dependency

    def test_config_dir_module_change_also_selects_the_measure_subagent_test(self):
        result = _mod.select_pytest_targets(["claude/.claude/scripts/_config_dir.py"])
        assert result.is_full_suite is False
        assert _mod.MEASURE_SUBAGENT_MODEL_RESOLUTION_TEST in result.target_paths
        assert _mod.MEASURE_EXPLORE_RECALL_TEST in result.target_paths

    def test_review_bench_scripts_dependencies_equal_transitive_first_party_imports(self):
        """Ground-truths _REVIEW_BENCH_SCRIPTS_DEPENDENCIES against the
        transitive first-party import closure walked from a fixed set of
        seed files, rather than a second hand-written list -- a fixed
        expected list would tolerate the same added-import-not-added-to-the-
        frozenset drift this row exists to catch. The seeds are every
        `evals/run_*.py` and `evals/measure_*.py` entry point on disk and the
        two bench packages' modules, so a new entry point is walked without
        an edit here."""
        evals_dir = _REPO_ROOT / "evals"
        scripts_dir = _REPO_ROOT / _mod.SCRIPTS_DIR

        def resolve_module_file(module_name: str) -> Path | None:
            for base_dir in (evals_dir, scripts_dir):
                module_path = base_dir.joinpath(*module_name.split("."))
                if module_path.with_suffix(".py").is_file():
                    return module_path.with_suffix(".py")
                if (module_path / "__init__.py").is_file():
                    return module_path / "__init__.py"
            return None

        def imported_module_names(source_file: Path) -> set[str]:
            names: set[str] = set()
            for node in ast.walk(ast.parse(source_file.read_text())):
                if isinstance(node, ast.Import):
                    names.update(alias.name for alias in node.names)
                elif isinstance(node, ast.ImportFrom):
                    module = node.module or ""
                    if node.level > 0:
                        module = "review_bench" + (f".{module}" if module else "")
                    if module:
                        names.add(module)
                        names.update(f"{module}.{alias.name}" for alias in node.names)
            return names

        entry_points = sorted([*evals_dir.glob("run_*.py"), *evals_dir.glob("measure_*.py")])
        assert {path.name for path in entry_points} >= {
            "run_review_bench.py", "run_replay_bench.py", "measure_subagent_model_resolution.py",
            "measure_explore_recall.py", "measure_main_session_rule_adherence.py",
        }, "the entry-point globs no longer find the entry points the walk must start from"
        pending = [
            *(evals_dir / "review_bench").glob("*.py"),
            *(evals_dir / "replay_bench").glob("*.py"),
            *entry_points,
        ]
        reached: set[Path] = set()
        while pending:
            source_file = pending.pop()
            if source_file in reached:
                continue
            reached.add(source_file)
            pending.extend(
                module_file for name in imported_module_names(source_file)
                if (module_file := resolve_module_file(name)) is not None
            )

        reached_scripts_files = {
            source_file.relative_to(_REPO_ROOT).as_posix()
            for source_file in reached if source_file.is_relative_to(scripts_dir)
        }
        assert any("transcript_analysis" in name for name in reached_scripts_files), (
            "expected the walk to reach the transcript_analysis package"
        )
        assert reached_scripts_files == _mod._REVIEW_BENCH_SCRIPTS_DEPENDENCIES

    @staticmethod
    def _relative_import_line_numbers(source: str) -> list[int]:
        return [
            node.lineno for node in ast.walk(ast.parse(source))
            if isinstance(node, ast.ImportFrom) and node.level > 0
        ]

    def test_replay_bench_files_import_by_absolute_path(self):
        """The import-closure test above maps every relative import to review_bench, so a relative
        import in the replay package would be attributed to the wrong package."""
        replay_files = [*sorted((_REPO_ROOT / _mod.REPLAY_BENCH_DIR).glob("*.py")), _REPO_ROOT / _mod.REPLAY_BENCH_RUNNER]
        assert {path.name for path in replay_files} >= {"tasks.py", "comment_metrics.py", "run_replay_bench.py"}
        for replay_file in replay_files:
            assert self._relative_import_line_numbers(replay_file.read_text()) == [], replay_file.name

    def test_the_relative_import_scan_flags_a_seeded_relative_import(self):
        assert self._relative_import_line_numbers("import os\nfrom . import sibling\n") == [2]
        assert self._relative_import_line_numbers("from replay_bench import tasks\n") == []

    def test_handoff_skill_md_change_also_selects_scripts_and_hooks_tests(self):
        result = _mod.select_pytest_targets([_mod.HANDOFF_SKILL_MD])
        assert result.is_full_suite is False
        assert set(result.target_paths) == {
            _mod.SKILLS_TESTS_DIR, _mod.TRANSCRIPT_ANALYSIS_TEST_GLOB, _mod.TRANSCRIPT_DENIALS_TEST_PATH,
            _mod.SCRIPTS_TESTS_DIR, _mod.HOOKS_TESTS_DIR, _mod.DOC_COUNTS_TEST_PATH,
        }

    def test_marker_clear_stale_py_change_also_selects_hooks_tests(self):
        result = _mod.select_pytest_targets([_mod.MARKER_CLEAR_STALE_PY])
        assert result.is_full_suite is False
        assert set(result.target_paths) == {
            _mod.SCRIPTS_TESTS_DIR, _mod.HOOKS_TESTS_DIR,
            _mod.TICKET_REFERENCE_DISCIPLINE_TEST_PATH,
        }

    def test_review_pr_audit_script_change_also_selects_scripts_tests(self):
        result = _mod.select_pytest_targets([_mod.REVIEW_PR_AUDIT_SCRIPT])
        assert result.is_full_suite is False
        assert set(result.target_paths) == {
            _mod.REVIEW_PR_SKILL_TESTS_DIR, _mod.SCRIPTS_TESTS_DIR,
            _mod.TICKET_REFERENCE_DISCIPLINE_TEST_PATH,
        }

    def test_skill_files_read_by_hook_tests_each_also_select_hooks_tests(self):
        for skill_md_path in _mod.SKILL_FILES_READ_BY_HOOK_TESTS:
            result = _mod.select_pytest_targets([skill_md_path])
            assert result.is_full_suite is False, skill_md_path
            assert _mod.HOOKS_TESTS_DIR in result.target_paths, skill_md_path

    def test_plan_review_routing_md_change_also_selects_hooks_tests(self):
        """Pinned directly here (GH-847) rather than only implied by
        SKILL_FILES_READ_BY_HOOK_TESTS membership."""
        result = _mod.select_pytest_targets([_mod.PLAN_REVIEW_ROUTING_MD])
        assert result.is_full_suite is False
        assert _mod.HOOKS_TESTS_DIR in result.target_paths

    def test_skill_management_hooks_and_skills_change_selects_matching_domain_tests(self):
        """plugins/skill-management/skills/skill-review/SKILL.md is also SKILL_REVIEW_SKILL_MD, so its change
        selects HOOKS_TESTS_DIR as well."""
        result = _mod.select_pytest_targets(["plugins/skill-management/hooks/require-skill-review.sh"])
        assert result.is_full_suite is False
        assert result.target_paths == (_mod.HOOKS_TESTS_DIR,)

        result = _mod.select_pytest_targets(["plugins/skill-management/skills/skill-review/SKILL.md"])
        assert result.is_full_suite is False
        assert set(result.target_paths) == {_mod.SKILLS_TESTS_DIR, _mod.HOOKS_TESTS_DIR}

    def test_npm_semver_hooks_and_skills_change_selects_matching_domain_tests(self):
        result = _mod.select_pytest_targets(["plugins/npm-semver/hooks/require-npm-version-bump.sh"])
        assert result.is_full_suite is False
        assert result.target_paths == (_mod.HOOKS_TESTS_DIR,)

        result = _mod.select_pytest_targets(["plugins/npm-semver/skills/npm-semver/SKILL.md"])
        assert result.is_full_suite is False
        assert result.target_paths == (_mod.SKILLS_TESTS_DIR,)

    def test_plugin_semver_hooks_and_skills_change_selects_matching_domain_tests(self):
        result = _mod.select_pytest_targets(["plugins/plugin-semver/hooks/require-plugin-version-bump.sh"])
        assert result.is_full_suite is False
        assert result.target_paths == (_mod.HOOKS_TESTS_DIR,)

        result = _mod.select_pytest_targets(["plugins/plugin-semver/skills/plugin-semver/SKILL.md"])
        assert result.is_full_suite is False
        assert result.target_paths == (_mod.SKILLS_TESTS_DIR,)

    def test_claude_hook_review_skills_change_selects_skills_tests(self):
        """This plugin has no hooks/ directory of its own, only skills/, so
        only the SKILL.md case applies."""
        result = _mod.select_pytest_targets(["plugins/claude-hook-review/skills/claude-hook-review/SKILL.md"])
        assert result.is_full_suite is False
        assert result.target_paths == (_mod.SKILLS_TESTS_DIR,)

    def test_plugin_skills_nested_subdirectory_change_also_selects_skills_tests(self):
        """_is_plugin_skills_change matches any depth under plugins/*/skills/,
        not just the single-level plugins/*/skills/*/SKILL.md shape the
        globs in SKILLS_TESTS_DIR's tests actually use -- a SKILL.md nested one level
        deeper than any real glob reaches must still select SKILLS_TESTS_DIR."""
        result = _mod.select_pytest_targets(["plugins/npm-semver/skills/npm-semver/subdir/SKILL.md"])
        assert result.is_full_suite is False
        assert result.target_paths == (_mod.SKILLS_TESTS_DIR,)

    def test_multi_domain_change_unions_both_target_sets(self):
        result = _mod.select_pytest_targets([
            "claude/.claude/scripts/mark-terminal.py",
            "plugins/lovable-cloud/README.md",
        ])
        assert result.is_full_suite is False
        assert set(result.target_paths) == {
            _mod.SCRIPTS_TESTS_DIR, _mod.LOVABLE_CLOUD_TESTS_DIR,
            _mod.TICKET_REFERENCE_DISCIPLINE_TEST_PATH,
        }

    def test_helpers_py_global_trigger_forces_full_suite(self):
        """Regression guard: without GLOBAL_TRIGGER_PATHS, a helpers.py
        change would select only claude/.claude/tests, even though every
        domain's tests import it."""
        result = _mod.select_pytest_targets(["claude/.claude/tests/helpers.py"])
        assert result.is_full_suite is True
        assert result.reason == "global-trigger"
        assert result.target_paths == _mod.FULL_SUITE_TARGETS

    def test_pyproject_toml_global_trigger_forces_full_suite(self):
        result = _mod.select_pytest_targets(["pyproject.toml"])
        assert result.is_full_suite is True
        assert result.reason == "global-trigger"

    def test_select_tests_self_change_selects_exactly_the_domain_and_row_targets_without_full_suite(self):
        changed_paths = [_mod.SELECT_TESTS_SCRIPT]

        result = _mod.add_supplementary_targets(_mod.select_pytest_targets(changed_paths), changed_paths)

        assert result.is_full_suite is False
        assert result.reason == "domain-selected"
        assert result.target_paths == tuple(sorted({
            _mod.SCRIPTS_TESTS_DIR,
            _mod.SELECT_TESTS_TEST_PATH,
            _mod.PYTEST_COLLECTION_CONFIG_TEST_PATH,
            _mod.TICKET_REFERENCE_DISCIPLINE_TEST_PATH,
            _mod.CODE_FILE_SIZE_TEST_PATH,
        }))

    def test_global_trigger_precedence_over_a_matched_domain_change(self):
        """A global-trigger path mixed into a changed-set that also has a
        matched domain file still falls back to the full suite -- the
        domain match must not suppress the global trigger."""
        result = _mod.select_pytest_targets([
            "pyproject.toml",
            "claude/.claude/scripts/mark-terminal.py",
        ])
        assert result.is_full_suite is True
        assert result.reason == "global-trigger"

    @pytest.mark.parametrize(
        ("fail_open_trigger", "expected_reason"),
        [("pyproject.toml", "global-trigger"), (".gitignore", "unmatched-path")],
    )
    @pytest.mark.parametrize(
        "domain_matched_path",
        ["evals/review_bench/runner.py", "claude/.claude/scripts/mark-terminal.py"],
    )
    def test_fail_open_selects_exactly_the_full_suite_roots_beside_a_domain_matched_path(
        self, fail_open_trigger, expected_reason, domain_matched_path,
    ):
        """Each root already collects its own domain's tests, so a fail-open
        selection adds no domain target to FULL_SUITE_TARGETS. Both
        fail-open return sites (global trigger, unmatched path) are covered."""
        result = _mod.select_pytest_targets([fail_open_trigger, domain_matched_path])
        assert result.is_full_suite is True
        assert result.reason == expected_reason
        assert result.triggering_paths == (fail_open_trigger,)
        assert result.target_paths == _mod.FULL_SUITE_TARGETS

    def test_unmatched_path_falls_open_to_full_suite(self):
        """.gitignore matches no domain rule and no cross-domain exception --
        CI's own SKIP_REGEX doesn't list it either, so select-tests.py must
        not route it to an empty target (its empty-target set must stay a
        subset of CI's confirmed-unread set)."""
        result = _mod.select_pytest_targets([".gitignore"])
        assert result.is_full_suite is True
        assert result.reason == "unmatched-path"
        assert result.target_paths == _mod.FULL_SUITE_TARGETS

    def test_empty_diff_falls_open_to_full_suite(self):
        result = _mod.select_pytest_targets([])
        assert result.is_full_suite is True
        assert result.reason == "empty-diff"
        assert result.target_paths == _mod.FULL_SUITE_TARGETS

    def test_the_cursor_adapter_doc_selects_the_scripts_test_that_reads_its_tier_record(self):
        result = _mod.select_pytest_targets(["docs/cursor-adapter.md"])
        assert result.is_full_suite is False
        assert _selection_covers(result.target_paths, "claude/.claude/scripts/tests/test_cursor_adapter_gates_invariants.py")

    def test_agents_dir_change_selects_the_declared_agents_dir_readers(self):
        result = _mod.select_pytest_targets(["claude/.claude/agents/code-writer.md"])
        assert result.is_full_suite is False
        assert set(result.target_paths) == {
            _mod.HOOKS_TESTS_DIR, _mod.SKILLS_TESTS_DIR, _mod.SCRIPTS_TESTS_DIR, _mod.REVIEW_BENCH_TEST_GLOB,
            _mod.TRANSCRIPT_REVIEW_ROUNDS_TEST_PATH,
        } | {
            getattr(_mod, target_attribute)
            for target_attribute, _ in _HAND_AUDITED_AGENTS_DIR_READERS
        }

    @pytest.mark.parametrize(
        ("target_attribute", "reader_test_name"), _HAND_AUDITED_AGENTS_DIR_READERS,
    )
    def test_hand_audited_agents_dir_target_defines_one_reader_taking_only_self(
        self, target_attribute, reader_test_name,
    ):
        """A read through a production constant is invisible to
        TestCrossDomainReadCompleteness, so whether each target's reader hits
        the real agents directory stays a hand audit."""
        target_relative_path = getattr(_mod, target_attribute)
        reader_definitions = _function_definitions_named(
            (_REPO_ROOT / target_relative_path).read_text(), reader_test_name,
        )
        assert len(reader_definitions) == 1, (
            f"{target_relative_path} defines {len(reader_definitions)} functions "
            f"named {reader_test_name}; expected exactly one"
        )
        arguments = reader_definitions[0].args
        parameter_names = [
            parameter.arg
            for parameter in (
                *arguments.posonlyargs, *arguments.args, *arguments.kwonlyargs,
                *filter(None, (arguments.vararg, arguments.kwarg)),
            )
        ]
        assert parameter_names == ["self"], (
            f"{target_relative_path}: {reader_test_name} takes {parameter_names}; "
            f"expected only self"
        )

    def test_rules_dir_change_selects_skills_tests_and_only_the_hooks_tests_a_rule_change_can_alter(self):
        result = _mod.select_pytest_targets(["claude/.claude/rules/shell-script-conventions.md"])
        assert result.is_full_suite is False
        assert set(result.target_paths) == {
            _mod.SKILLS_TESTS_DIR,
            "claude/.claude/hooks/tests/test_claude_md_excludes.py",
            "claude/.claude/hooks/tests/test_global_claude_md_groups.py",
        }

    def test_plans_dir_change_selects_no_tests(self):
        result = _mod.select_pytest_targets([".claude/plans/some-plan.md"])
        assert result.is_full_suite is False
        assert result.target_paths == ()

    def test_plans_dir_sibling_directory_sharing_prefix_does_not_match(self):
        """_is_under's directory-boundary check requires an exact match or a
        `directory + "/"` prefix. .claude/plans-archive/ shares PLANS_DIR's
        string prefix but is a distinct sibling directory, so it must not
        match."""
        result = _mod.select_pytest_targets([".claude/plans-archive/x.md"])
        assert result.is_full_suite is True
        assert result.reason == "unmatched-path"

    def test_workflow_file_change_reaches_the_unmatched_path_fallback(self):
        """Tests in several test trees read .github/workflows/tests.yml and no
        row maps it, so an edit to it must keep running the full suite. A row
        mapping it narrowly would drop tests it must keep selecting."""
        result = _mod.select_pytest_targets([".github/workflows/tests.yml"])
        assert result.is_full_suite is True
        assert result.reason == "unmatched-path"

    def test_changelog_md_change_selects_no_tests(self):
        result = _mod.select_pytest_targets([_mod.CHANGELOG_MD])
        assert result.is_full_suite is False
        assert result.target_paths == ()

    @pytest.mark.parametrize(
        "changed_doc_path",
        [
            pytest.param("docs/some-guide.md", id="top-level-doc"),
            pytest.param("docs/reports/2026-08-audit.md", id="nested-doc"),
            pytest.param("docs/transcript-analysis.md", id="doc-a-scripts-test-reads"),
        ],
    )
    def test_docs_dir_change_selects_skills_tests_and_the_tests_that_read_docs(self, changed_doc_path):
        """_is_under matches any depth under DOCS_DIR, so a nested doc takes the same row as a top-level one.

        DOCS_READING_TESTS holds test_render_settings.py, which reads docs/auto-mode.md's headings to check the section
        names its hints cite."""
        result = _mod.select_pytest_targets([changed_doc_path])
        assert result.is_full_suite is False
        assert set(result.target_paths) == {_mod.SKILLS_TESTS_DIR, *_mod.DOCS_READING_TESTS}
        for reading_test in _mod.DOCS_READING_TESTS:
            assert (_REPO_ROOT / reading_test).is_file(), reading_test

    def test_readme_md_change_selects_hooks_skills_and_routing_guard_capture_tests(self):
        result = _mod.select_pytest_targets([_mod.README_MD])
        assert result.is_full_suite is False
        assert set(result.target_paths) == {
            _mod.HOOKS_TESTS_DIR, _mod.SKILLS_TESTS_DIR, _mod.ROUTING_GUARD_CAPTURE_TEST_PATH,
        }

    def test_install_sh_change_selects_hooks_tests(self):
        result = _mod.select_pytest_targets([_mod.INSTALL_SH])
        assert result.is_full_suite is False
        assert result.target_paths == (_mod.HOOKS_TESTS_DIR,)

    def test_install_dev_sh_change_selects_hooks_and_scripts_tests(self):
        result = _mod.select_pytest_targets([_mod.INSTALL_DEV_SH])
        assert result.is_full_suite is False
        assert set(result.target_paths) == {_mod.HOOKS_TESTS_DIR, _mod.SCRIPTS_TESTS_DIR}

    def test_root_scripts_dir_script_selects_hooks_and_scripts_tests(self):
        result = _mod.select_pytest_targets(["scripts/venv-run.sh"])
        assert result.is_full_suite is False
        assert set(result.target_paths) == {_mod.HOOKS_TESTS_DIR, _mod.SCRIPTS_TESTS_DIR}

    def test_nested_root_scripts_dir_script_selects_hooks_and_scripts_tests(self):
        result = _mod.select_pytest_targets(["scripts/dev/fork-topology-probe.sh"])
        assert result.is_full_suite is False
        assert set(result.target_paths) == {_mod.HOOKS_TESTS_DIR, _mod.SCRIPTS_TESTS_DIR}

    def test_claude_settings_json_change_selects_hooks_skills_and_scripts_tests(self):
        """The main-session gate's test is in the set because TestRepoPathsTheHarnessReadsFromGit runs `git ls-files` on
        this path from a function body."""
        result = _mod.select_pytest_targets([_mod.CLAUDE_SETTINGS_JSON])
        assert result.is_full_suite is False
        assert set(result.target_paths) == {
            _mod.HOOKS_TESTS_DIR, _mod.SKILLS_TESTS_DIR, _mod.SCRIPTS_TESTS_DIR,
            _mod.MEASURE_MAIN_SESSION_RULE_ADHERENCE_TEST,
        }

    def test_global_claude_md_change_selects_hooks_and_skills_tests(self):
        """The main-session gate's test is in the set because TestRepoPathsTheHarnessReadsFromGit runs `git ls-files` on
        this path from a function body."""
        result = _mod.select_pytest_targets([_mod.GLOBAL_CLAUDE_MD])
        assert result.is_full_suite is False
        assert set(result.target_paths) == {
            _mod.HOOKS_TESTS_DIR, _mod.SKILLS_TESTS_DIR, _mod.MEASURE_MAIN_SESSION_RULE_ADHERENCE_TEST,
        }

    def test_root_claude_md_change_selects_hooks_and_skills_tests(self):
        result = _mod.select_pytest_targets([_mod.ROOT_CLAUDE_MD])
        assert result.is_full_suite is False
        assert set(result.target_paths) == {_mod.HOOKS_TESTS_DIR, _mod.SKILLS_TESTS_DIR}

    def test_rgignore_change_selects_hooks_tests(self):
        result = _mod.select_pytest_targets([".rgignore"])
        assert result.is_full_suite is False
        assert result.target_paths == (_mod.HOOKS_TESTS_DIR,)

    def test_root_rules_dir_change_selects_skills_tests_and_only_the_hooks_tests_a_rule_change_can_alter(self):
        result = _mod.select_pytest_targets([".claude/rules/design-decisions.md"])
        assert result.is_full_suite is False
        assert set(result.target_paths) == {
            _mod.SKILLS_TESTS_DIR,
            "claude/.claude/hooks/tests/test_claude_md_excludes.py",
            "claude/.claude/hooks/tests/test_design_decision_files.py",
            "claude/.claude/hooks/tests/test_hook_alignment.py",
        }

    def test_root_skills_dir_change_selects_skills_tests(self):
        result = _mod.select_pytest_targets([".claude/skills/code-review-claude-config/SKILL.md"])
        assert result.is_full_suite is False
        assert result.target_paths == (_mod.SKILLS_TESTS_DIR,)

    def test_root_settings_json_change_selects_hooks_and_scripts_tests(self):
        result = _mod.select_pytest_targets([_mod.ROOT_SETTINGS_JSON])
        assert result.is_full_suite is False
        assert set(result.target_paths) == {_mod.HOOKS_TESTS_DIR, _mod.SCRIPTS_TESTS_DIR}

    @pytest.mark.parametrize(
        "marker_path",
        [
            pytest.param(".claude/private-projects-optin", id="private_projects_optin"),
            pytest.param(".claude/claude-config-identity", id="claude_config_identity"),
        ],
    )
    def test_root_hook_arming_marker_change_selects_only_hooks_tests(self, marker_path):
        result = _mod.select_pytest_targets([marker_path])
        assert result.is_full_suite is False
        assert result.target_paths == (_mod.HOOKS_TESTS_DIR,)

    def test_review_pr_skill_md_change_also_selects_scripts_tests(self):
        review_pr_result = _mod.select_pytest_targets([_mod.REVIEW_PR_SKILL_MD])
        other_skill_result = _mod.select_pytest_targets(["claude-skills/skills/test-conventions/SKILL.md"])
        assert review_pr_result.is_full_suite is False
        assert other_skill_result.is_full_suite is False
        assert {_mod.SCRIPTS_TESTS_DIR, _mod.REVIEW_PR_SKILL_TESTS_DIR} <= set(review_pr_result.target_paths)
        assert _mod.SCRIPTS_TESTS_DIR not in other_skill_result.target_paths

    def test_period_cost_report_skill_md_change_also_selects_scripts_tests(self):
        period_cost_result = _mod.select_pytest_targets([_mod.PERIOD_COST_REPORT_SKILL_MD])
        other_skill_result = _mod.select_pytest_targets(["claude-skills/skills/test-conventions/SKILL.md"])
        assert period_cost_result.is_full_suite is False
        assert other_skill_result.is_full_suite is False
        assert _mod.SCRIPTS_TESTS_DIR in period_cost_result.target_paths
        assert _mod.SCRIPTS_TESTS_DIR not in other_skill_result.target_paths

    def test_skills_test_tree_change_selects_skills_tests(self):
        """`_is_under(p, SKILLS_TESTS_DIR)` mirrors the hooks and scripts
        domains' own blanket `_is_under()` rules, so a file anywhere under
        the skills test tree -- not just a literal `SKILL.md` -- selects
        `SKILLS_TESTS_DIR`."""
        result = _mod.select_pytest_targets(["claude-skills/skills/tests/test_skills.py"])
        assert result.is_full_suite is False
        assert set(result.target_paths) == {
            _mod.SKILLS_TESTS_DIR, _mod.TICKET_REFERENCE_DISCIPLINE_TEST_PATH,
            _mod.SELECT_TESTS_TEST_PATH,
        }

    def test_non_lovable_cloud_plugin_agents_change_selects_hooks_and_skills_tests(self):
        """npm-semver doesn't need an agents/ directory to exist on disk for
        this -- select_pytest_targets is a pure path-string mapping."""
        result = _mod.select_pytest_targets(["plugins/npm-semver/agents/reviewer.md"])
        assert result.is_full_suite is False
        assert set(result.target_paths) == {_mod.HOOKS_TESTS_DIR, _mod.SKILLS_TESTS_DIR}

    def test_triggering_paths_populated_for_unmatched_path(self):
        result = _mod.select_pytest_targets([".gitignore", "LICENSE"])
        assert result.is_full_suite is True
        assert result.reason == "unmatched-path"
        assert result.triggering_paths == (".gitignore", "LICENSE")

    def test_matched_and_unmatched_path_together_falls_open_to_full_suite(self):
        """A path that matches a domain rule alongside a path that matches
        none still falls open to the full suite. The matched domain's targets
        add nothing to FULL_SUITE_TARGETS here because they sit inside its
        roots."""
        result = _mod.select_pytest_targets(
            ["claude/.claude/scripts/mark-terminal.py", ".gitignore"],
        )
        assert result.is_full_suite is True
        assert result.target_paths == _mod.FULL_SUITE_TARGETS
        assert result.triggering_paths == (".gitignore",)

    def test_triggering_paths_populated_for_global_trigger(self):
        result = _mod.select_pytest_targets([
            "pyproject.toml", "claude/.claude/scripts/mark-terminal.py",
        ])
        assert result.reason == "global-trigger"
        assert result.triggering_paths == ("pyproject.toml",)

    def test_triggering_paths_empty_for_empty_diff(self):
        result = _mod.select_pytest_targets([])
        assert result.reason == "empty-diff"
        assert result.triggering_paths == ()

    def test_arbitrary_plugin_py_file_also_selects_hooks_tests(self):
        """_is_py_source_under_claude_or_plugins is plugin-generic, not tied
        to a named plugin's own cross-domain exception -- a .py file under a
        plugin with no dedicated rule of its own (unlike skill-management or
        lovable-cloud) still selects TICKET_REFERENCE_DISCIPLINE_TEST_PATH."""
        result = _mod.select_pytest_targets(["plugins/npm-semver/scripts/check.py"])
        assert result.is_full_suite is False
        assert set(result.target_paths) == {_mod.TICKET_REFERENCE_DISCIPLINE_TEST_PATH}

    def test_second_plugin_conftest_py_also_selects_claude_tests_dir(self):
        """TestConftestModuleNamesAreUnique (claude/.claude/tests/test_pytest_collection_config.py,
        CLAUDE_TESTS_DIR) resolves every tracked conftest.py repo-wide via
        git ls-files, with no root scoping. plugins/lovable-cloud already has
        this exact tests/__init__.py-but-no-plugin-root-__init__.py layout;
        a second plugin adding its own tests/conftest.py at this shape would
        resolve to the same tests.conftest module name, and that collision
        can only be caught locally if this path selects CLAUDE_TESTS_DIR."""
        result = _mod.select_pytest_targets(["plugins/some-other-plugin/tests/conftest.py"])
        assert result.is_full_suite is False
        assert set(result.target_paths) == {
            _mod.TICKET_REFERENCE_DISCIPLINE_TEST_PATH, _mod.CLAUDE_TESTS_DIR,
        }

    def test_scripts_dir_top_level_py_file_does_not_select_claude_tests_dir(self):
        """transcript-analysis.py sits directly under SCRIPTS_DIR, not
        SCRIPTS_TESTS_DIR, and is neither a conftest.py nor an __init__.py,
        so _is_test_tree_packaging_change doesn't match it. Regression guard
        for GH-1150: TestConftestModuleNamesAreUnique and
        TestNoBareSameDirectorySiblingImports can't be affected by a .py
        change this far outside their own scanned roots."""
        result = _mod.select_pytest_targets(["claude/.claude/scripts/transcript-analysis.py"])
        assert result.is_full_suite is False
        assert set(result.target_paths) == {
            _mod.SCRIPTS_TESTS_DIR, _mod.TICKET_REFERENCE_DISCIPLINE_TEST_PATH,
            _mod.NUDGE_ERROR_MODE_ANALYSIS_TEST_PATH,
        }

    def test_hooks_tests_dir_py_file_selects_claude_tests_dir(self):
        """A .py file anywhere under HOOKS_TESTS_DIR matches
        _is_test_tree_packaging_change's HOOKS_TESTS_DIR leg, regardless of
        filename -- TestNoBareSameDirectorySiblingImports scans every .py
        file in this tree, not just conftest.py or __init__.py."""
        result = _mod.select_pytest_targets(["claude/.claude/hooks/tests/test_example.py"])
        assert result.is_full_suite is False
        assert set(result.target_paths) == {
            _mod.HOOKS_TESTS_DIR, _mod.TRANSCRIPT_ANALYSIS_TEST_GLOB, _mod.TRANSCRIPT_DENIALS_TEST_PATH,
            _mod.TICKET_REFERENCE_DISCIPLINE_TEST_PATH, _mod.CLAUDE_TESTS_DIR, _mod.SELECT_TESTS_TEST_PATH,
        }

    def test_scripts_tests_dir_py_file_selects_claude_tests_dir(self):
        """Same SCRIPTS_TESTS_DIR leg as the HOOKS_TESTS_DIR case above."""
        result = _mod.select_pytest_targets(["claude/.claude/scripts/tests/test_example.py"])
        assert result.is_full_suite is False
        assert set(result.target_paths) == {
            _mod.SCRIPTS_TESTS_DIR, _mod.TICKET_REFERENCE_DISCIPLINE_TEST_PATH,
            _mod.CLAUDE_TESTS_DIR, _mod.SELECT_TESTS_TEST_PATH,
        }

    @pytest.mark.parametrize(
        "edited_path",
        [
            "claude/.claude/hooks/tests/test_shellcheck.py",
            "claude/.claude/hooks/tests/conftest.py",
            "claude/.claude/scripts/tests/conftest.py",
            "plugins/lovable-cloud/tests/conftest.py",
        ],
    )
    def test_lint_collection_probe_inputs_select_the_ci_path_filter_test(self, edited_path):
        """test_ci_path_filter.py's lint-collection probe collects
        hooks/tests/test_shellcheck.py across trees, so a change to that file or
        to any conftest.py it collects through must select the probe's test file."""
        probe_test_path = "claude/.claude/tests/test_ci_path_filter.py"
        result = _mod.select_pytest_targets([edited_path])
        assert result.is_full_suite is False
        assert (_REPO_ROOT / probe_test_path).is_file()
        assert _selection_covers(result.target_paths, probe_test_path), (
            f"{edited_path} selects {result.target_paths!r}, which does not cover {probe_test_path}"
        )

    def test_packaging_predicate_matches_a_suffix_named_conftest_file(self):
        """A conftest.py-suffixed name that isn't the exact literal
        "conftest.py" still matches path.endswith("conftest.py"), mirroring
        git's own "*conftest.py" pathspec semantics, where "*" also matches
        "/"."""
        assert _mod._is_test_tree_packaging_change("claude/.claude/scripts/sub_conftest.py")

    def test_packaging_predicate_rejects_non_py_file_under_hooks_tests_dir(self):
        """Scoped to .py only via _is_py_source_under_claude_or_plugins --
        a non-.py file under HOOKS_TESTS_DIR doesn't match even though the
        directory leg alone would."""
        assert not _mod._is_test_tree_packaging_change("claude/.claude/hooks/tests/fixture.txt")

    def test_packaging_predicate_matches_nested_hooks_tests_dir_path(self):
        """Pins the recursive _is_under directory legs against a path nested
        one level below HOOKS_TESTS_DIR -- no on-disk fixture has this shape
        today, since no tracked .py file sits in a subdirectory below
        claude/.claude/{hooks,scripts}/tests/."""
        assert _mod._is_test_tree_packaging_change("claude/.claude/hooks/tests/sub/helper.py")

    def test_repo_root_conftest_py_falls_open_to_full_suite(self):
        """A repo-root conftest.py matches neither _is_py_source_under_claude_or_plugins's
        three roots nor any domain rule, so it still takes the
        unmatched-path fallback."""
        result = _mod.select_pytest_targets(["conftest.py"])
        assert result.is_full_suite is True
        assert result.reason == "unmatched-path"

    def test_claude_tests_dir_py_change_is_domain_selected(self):
        result = _mod.select_pytest_targets(["claude/.claude/tests/test_statusline_command.py"])
        assert result.is_full_suite is False
        assert result.reason == "domain-selected"

        result = _mod.select_pytest_targets(["claude/.claude/tests/test_pytest_collection_config.py"])
        assert result.is_full_suite is False
        assert result.reason == "domain-selected"

    def test_statusline_command_test_module_change_selects_exactly_three_targets(self):
        result = _mod.select_pytest_targets(["claude/.claude/tests/test_statusline_command.py"])
        assert result.is_full_suite is False
        assert set(result.target_paths) == {
            _mod.CLAUDE_TESTS_DIR, _mod.TICKET_REFERENCE_DISCIPLINE_TEST_PATH, _mod.SELECT_TESTS_TEST_PATH,
        }

    def test_statusline_command_sh_change_selects_hooks_scripts_and_claude_tests(self):
        result = _mod.select_pytest_targets([_mod.STATUSLINE_COMMAND_SH])
        assert result.is_full_suite is False
        assert set(result.target_paths) == {
            _mod.HOOKS_TESTS_DIR, _mod.SCRIPTS_TESTS_DIR, _mod.CLAUDE_TESTS_DIR,
        }

    def test_non_py_file_under_claude_tests_dir_is_domain_selected_alone(self):
        """Isolates CLAUDE_TESTS_DIR's plain _is_under() domain rule from
        _is_py_source_under_claude_or_plugins's .py-only cross-domain
        exception, which every other case above also happens to match."""
        result = _mod.select_pytest_targets(["claude/.claude/tests/fixture.json"])
        assert result.is_full_suite is False
        assert result.target_paths == (_mod.CLAUDE_TESTS_DIR,)

    def test_config_rows_module_selects_the_hooks_and_scripts_test_dirs(self):
        result = _mod.select_pytest_targets([_mod.CONFIG_ROWS_MODULE])

        assert result.is_full_suite is False
        assert _mod.HOOKS_TESTS_DIR in result.target_paths
        assert _mod.SCRIPTS_TESTS_DIR in result.target_paths

    def test_non_py_file_under_claude_or_plugins_does_not_select_hooks_tests_via_the_new_predicate(self):
        """Scoped to .py only, matching test_ticket_reference_discipline.py's
        own corpus for the identifier/plan-phase-label checks it backs. A
        .sh file gets HOOKS_TESTS_DIR only through an existing shell-script
        rule (e.g. HOOKS_DIR's own domain rule), never through this one --
        this fixture path is under neither, so it must fall open."""
        result = _mod.select_pytest_targets(["plugins/npm-semver/scripts/check.sh"])
        assert result.is_full_suite is True
        assert result.reason == "unmatched-path"

    def test_is_py_source_under_claude_or_plugins_rejects_path_outside_all_three_dirs(self):
        """Direct assertion on the predicate: a .py file outside claude/,
        claude-skills/, and plugins/ (e.g. SKILL_EVALS_RUNNER) must not match."""
        assert _mod._is_py_source_under_claude_or_plugins(_mod.SKILL_EVALS_RUNNER) is False

    def test_config_module_change_selects_its_declared_importers(self):
        result = _mod.select_pytest_targets([_mod.CONFIG_MODULE])
        assert result.is_full_suite is False
        assert set(result.target_paths) == {
            _mod.SCRIPTS_TESTS_DIR, _mod.TICKET_REFERENCE_DISCIPLINE_TEST_PATH,
            *_mod.HOOKS_TESTS_IMPORTING_CONFIG,
            *_mod.SKILLS_TESTS_IMPORTING_CONFIG,
            _mod.NUDGE_ERROR_MODE_ANALYSIS_TEST_PATH,
        }
        # Hand-typed literal, independent of the constant: an emptied
        # SKILLS_TESTS_IMPORTING_CONFIG would otherwise satisfy the set above.
        assert "claude-skills/skills/tests/test_skills.py" in result.target_paths

    def test_config_dir_module_change_selects_all_four_declared_importer_sets(self):
        result = _mod.select_pytest_targets([_mod.CONFIG_DIR_MODULE])
        assert result.is_full_suite is False
        assert set(result.target_paths) == {
            _mod.SCRIPTS_TESTS_DIR, _mod.TICKET_REFERENCE_DISCIPLINE_TEST_PATH,
            _mod.REVIEW_LEDGER_SCRIPT_TEST_PATH,
            *_mod.HOOKS_TESTS_IMPORTING_CONFIG,
            *_mod.SKILLS_TESTS_IMPORTING_CONFIG,
            *_mod.SKILLS_TESTS_IMPORTING_SKILL_EVALS_RUNNER,
            *_mod.EVALS_TEST_TARGETS,
            _mod.NUDGE_ERROR_MODE_ANALYSIS_TEST_PATH,
            _mod.RESTORE_SESSION_STATE_ON_COMPACT_TEST_PATH,
        }

    def test_branch_records_module_change_selects_review_ledger_script_test(self):
        """_branch_records.py sits outside the transcript_analysis/ package, but review_ledger imports it, and
        test_review_ledger_script.py reaches review_ledger through author_outcome.
        Both paths are hand-typed so a constant retyped to another existing file fails here."""
        changed_path = "claude/.claude/scripts/_branch_records.py"
        assert (_REPO_ROOT / changed_path).is_file()
        result = _mod.select_pytest_targets([changed_path])
        assert result.is_full_suite is False
        assert "claude/.claude/hooks/tests/test_review_ledger_script.py" in result.target_paths

    @pytest.mark.parametrize(
        "changed_path",
        [
            "claude/.claude/scripts/transcript_analysis/archived_sessions.py",
            "claude/.claude/scripts/_branch_records.py",
        ],
        ids=["archived-sessions", "branch-records"],
    )
    def test_scope_import_chain_selects_the_skills_tests_importing_the_skill_evals_runner(self, changed_path):
        """run_skill_evals imports transcript_analysis.scope, which imports archived_sessions, which imports
        _branch_records. The test paths are hand-typed so a constant retyped to another existing file fails here."""
        assert (_REPO_ROOT / changed_path).is_file()
        result = _mod.select_pytest_targets([changed_path])
        assert result.is_full_suite is False
        assert "claude-skills/skills/tests/test_skills.py" in result.target_paths
        assert "claude-skills/skills/tests/test_trigger_detector.py" in result.target_paths

    def test_transcript_analysis_package_module_change_selects_review_ledger_script_test(self):
        """TRANSCRIPT_ANALYSIS_PACKAGE_DIR's row covers the whole
        transcript_analysis/ package, not just author_outcome.py, so it
        stays correct when author_outcome's own imports change. A second
        row selects the skills tests that import run_skill_evals, which imports
        transcript_analysis.scope. cost.py is not among the paths in
        _REVIEW_BENCH_SCRIPTS_DEPENDENCIES, which keeps the exact-set
        assertion valid. The test asserts the file exists on
        disk before relying on it as a real changed path."""
        changed_path = "claude/.claude/scripts/transcript_analysis/cost.py"
        assert (_REPO_ROOT / changed_path).is_file()
        result = _mod.select_pytest_targets([changed_path])
        assert result.is_full_suite is False
        assert set(result.target_paths) == {
            _mod.SCRIPTS_TESTS_DIR, _mod.TICKET_REFERENCE_DISCIPLINE_TEST_PATH,
            *_mod.HOOKS_TESTS_IMPORTING_TRANSCRIPT_ANALYSIS,
            *_mod.SKILLS_TESTS_IMPORTING_SKILL_EVALS_RUNNER,
            _mod.NUDGE_ERROR_MODE_ANALYSIS_TEST_PATH,
            _mod.RESTORE_SESSION_STATE_ON_COMPACT_TEST_PATH,
            _mod.MEASURE_SKILL_REINJECTION_TEST,
        }
        assert "claude-skills/skills/tests/test_trigger_detector.py" in result.target_paths
        assert "claude-skills/skills/tests/test_skills.py" in result.target_paths

    @pytest.mark.parametrize(
        "changed_path",
        [
            _mod.TRANSCRIPT_ANALYSIS_SCRIPT,
            "claude/.claude/scripts/transcript_analysis/friction_count.py",
            _mod.CONFIG_MODULE,
            _mod.CONFIG_DIR_MODULE,
            "claude/.claude/scripts/_branch_records.py",
        ],
        ids=["script", "package-module", "config", "config-dir", "branch-records"],
    )
    def test_transcript_analysis_script_import_closure_selects_the_error_mode_nudge_test(self, changed_path):
        """The test path is hand-typed so a constant retyped to another existing file fails here."""
        assert (_REPO_ROOT / changed_path).is_file()
        result = _mod.select_pytest_targets([changed_path])
        assert result.is_full_suite is False
        assert "claude/.claude/hooks/tests/test_nudge_error_mode_analysis.py" in result.target_paths

    @pytest.mark.parametrize(
        "changed_path",
        [
            _mod.COMPACTION_CONTEXT_SCRIPT,
            "claude/.claude/scripts/transcript_analysis/user_input.py",
            "claude/.claude/scripts/transcript_analysis/archived_sessions.py",
            _mod.CONFIG_DIR_MODULE,
            "claude/.claude/scripts/_branch_records.py",
        ],
        ids=["script", "package-module", "archived-sessions", "config-dir", "branch-records"],
    )
    def test_compaction_context_import_closure_selects_the_session_state_hook_test(self, changed_path):
        """The test path is hand-typed so a constant retyped to another existing file fails here."""
        assert (_REPO_ROOT / changed_path).is_file()
        result = _mod.select_pytest_targets([changed_path])
        assert result.is_full_suite is False
        assert "claude/.claude/hooks/tests/test_restore_session_state_on_compact.py" in result.target_paths

    def test_compaction_context_test_helpers_change_selects_the_session_state_hook_test(self):
        """The test path is hand-typed so a constant retyped to another existing file fails here."""
        changed_path = "claude/.claude/scripts/tests/_compaction_context_helpers.py"
        assert (_REPO_ROOT / changed_path).is_file()
        result = _mod.select_pytest_targets([changed_path])
        assert result.is_full_suite is False
        assert "claude/.claude/hooks/tests/test_restore_session_state_on_compact.py" in result.target_paths

    def test_branch_records_test_helpers_change_selects_the_review_ledger_sweep_archive_test(self):
        """Both paths are hand-typed so a constant retyped to another existing file fails here."""
        changed_path = "claude/.claude/scripts/tests/_branch_records_helpers.py"
        assert (_REPO_ROOT / changed_path).is_file()
        result = _mod.select_pytest_targets([changed_path])
        assert result.is_full_suite is False
        assert "claude/.claude/hooks/tests/test_review_ledger_sweep_archive.py" in result.target_paths

    @pytest.mark.parametrize(
        "changed_path",
        [
            "claude/.claude/scripts/tests/_skill_reinjection_helpers.py",
            "claude/.claude/scripts/tests/_compaction_context_helpers.py",
            _mod.COMPACTION_CONTEXT_SCRIPT,
            "claude/.claude/scripts/transcript_analysis/user_input.py",
        ],
        ids=["skill-reinjection-helpers", "compaction-context-helpers", "script", "package-module"],
    )
    def test_skill_reinjection_eval_test_import_chain_selects_the_eval_test(self, changed_path):
        """evals/test_measure_skill_reinjection.py imports _skill_reinjection_helpers by name, which imports
        _compaction_context_helpers, which loads compaction-context.py and its transcript_analysis imports.
        TestCrossDomainReadCompleteness sees none of these edges. The package module lies outside
        _REVIEW_BENCH_SCRIPTS_DEPENDENCIES, so only the compaction row selects the eval test for it. The test path is
        hand-typed so a constant retyped to another existing file fails here."""
        assert (_REPO_ROOT / changed_path).is_file()
        result = _mod.select_pytest_targets([changed_path])
        assert result.is_full_suite is False
        assert "evals/test_measure_skill_reinjection.py" in result.target_paths

    @pytest.mark.parametrize(
        "changed_path",
        ["claude/.claude/scripts/__init__.py", "claude/.claude/scripts/tests/__init__.py"],
        ids=["scripts-marker", "scripts-tests-marker"],
    )
    def test_scripts_tests_package_marker_change_selects_every_scripts_tests_importing_test(self, changed_path):
        """Each test below imports a scripts.tests.<name> module, which runs these markers first. The paths are
        hand-typed so a constant retyped to another existing file fails here."""
        assert (_REPO_ROOT / changed_path).is_file()
        importers = {
            "evals/test_measure_skill_reinjection.py",
            "claude/.claude/hooks/tests/test_restore_session_state_on_compact.py",
            "claude/.claude/hooks/tests/test_review_ledger_sweep_archive.py",
        }
        result = _mod.select_pytest_targets([changed_path])
        assert result.is_full_suite is False
        uncovered = _importers_outside_selection(importers, result.target_paths)
        assert not uncovered, f"{changed_path} selects {result.target_paths!r}, missing these importers: {uncovered}"

    def test_skill_md_change_selects_the_multi_root_scope_test_file(self):
        """The path is hand-typed, so any rename of the file fails here and must update this pin."""
        changed_path = "claude-skills/skills/transcript-analysis/SKILL.md"
        assert (_REPO_ROOT / changed_path).is_file()
        result = _mod.select_pytest_targets([changed_path])
        assert result.is_full_suite is False
        expanded_paths = _mod.resolve_target_paths(list(result.target_paths), repo_root=_REPO_ROOT)
        assert "claude/.claude/scripts/tests/test_transcript_analysis_multi_root_scope.py" in expanded_paths

    def test_hooks_tests_module_imported_by_scripts_tests_selects_its_importers(self):
        result = _mod.select_pytest_targets(["claude/.claude/hooks/tests/test_config_lib.py"])
        assert result.is_full_suite is False
        assert set(result.target_paths) == {
            _mod.HOOKS_TESTS_DIR, _mod.CLAUDE_TESTS_DIR, _mod.TICKET_REFERENCE_DISCIPLINE_TEST_PATH,
            _mod.TRANSCRIPT_ANALYSIS_TEST_GLOB, _mod.TRANSCRIPT_DENIALS_TEST_PATH, _mod.SELECT_TESTS_TEST_PATH,
            *_mod.SCRIPTS_TESTS_IMPORTING_HOOKS_TESTS_MODULES,
        }

    @pytest.mark.parametrize(
        "changed_path",
        [
            "claude/.claude/hooks/__init__.py",
            "claude/.claude/hooks/tests/__init__.py",
            "claude/.claude/hooks/tests/conftest.py",
        ],
    )
    def test_remaining_hooks_tests_modules_select_scripts_tests_importers(self, changed_path):
        """The package-marker and conftest
        HOOKS_TESTS_MODULES_IMPORTED_BY_SCRIPTS_TESTS members. Each test-module
        member has a dedicated test:
        test_hooks_tests_module_imported_by_scripts_tests_selects_its_importers
        and test_review_ledger_script_test_change_selects_review_ledger_lib_test.
        Without this coverage, a member dropped from the row or retyped to a
        different existing file would change what these paths select with no
        dedicated test noticing."""
        result = _mod.select_pytest_targets([changed_path])
        assert result.is_full_suite is False
        assert set(result.target_paths) == {
            _mod.HOOKS_TESTS_DIR, _mod.CLAUDE_TESTS_DIR, _mod.TICKET_REFERENCE_DISCIPLINE_TEST_PATH,
            _mod.TRANSCRIPT_ANALYSIS_TEST_GLOB, _mod.TRANSCRIPT_DENIALS_TEST_PATH,
            *_mod.SCRIPTS_TESTS_IMPORTING_HOOKS_TESTS_MODULES,
        }

    def test_review_ledger_script_test_change_selects_review_ledger_lib_test(self):
        result = _mod.select_pytest_targets(["claude/.claude/hooks/tests/test_review_ledger_script.py"])
        assert result.is_full_suite is False
        assert set(result.target_paths) == {
            _mod.HOOKS_TESTS_DIR, _mod.CLAUDE_TESTS_DIR, _mod.TICKET_REFERENCE_DISCIPLINE_TEST_PATH,
            _mod.TRANSCRIPT_ANALYSIS_TEST_GLOB, _mod.TRANSCRIPT_DENIALS_TEST_PATH, _mod.SELECT_TESTS_TEST_PATH,
            "claude/.claude/scripts/tests/test_review_ledger_lib.py",
            *_mod.SCRIPTS_TESTS_IMPORTING_HOOKS_TESTS_MODULES,
        }

    def test_shared_lib_sh_test_helpers_change_selects_the_diff_size_ack_test(self):
        result = _mod.select_pytest_targets(["claude/.claude/hooks/tests/_lib_sh_helpers.py"])
        assert result.is_full_suite is False
        assert "claude/.claude/scripts/tests/test_diff_size_ack.py" in result.target_paths

    def test_shared_review_ledger_helpers_change_selects_the_pass_kind_lib_test(self):
        result = _mod.select_pytest_targets(["claude/.claude/hooks/tests/_review_ledger_helpers.py"])
        assert result.is_full_suite is False
        assert "claude/.claude/scripts/tests/test_review_ledger_lib_pass_kind.py" in result.target_paths


class TestCursorAdapterSelection:
    """The Cursor adapter's files are read by tests in a tree the blanket domain rules do not reach.

    The importer audit also covers the hooks-tests helper modules that scripts tests import:
    `_cursor_payloads`, `_cursor_identity_fixtures` and `_review_ledger_helpers`.
    """

    @pytest.mark.parametrize(
        "changed_path",
        [
            "claude/.claude/scripts/cursor-adapter/hook-shim.py",
            "claude/.claude/scripts/cursor-adapter/field-table.json",
            "claude/.claude/scripts/cursor-adapter/tool-map.json",
            "claude/.claude/scripts/cursor-adapter/parity-exceptions.json",
        ],
    )
    def test_any_path_under_the_adapter_directory_selects_the_reading_hooks_tests_and_the_scripts_tests(self, changed_path):
        result = _mod.select_pytest_targets([changed_path])
        assert result.is_full_suite is False
        assert set(_mod.CURSOR_ADAPTER_READING_TESTS) <= set(result.target_paths)
        assert _mod.SCRIPTS_TESTS_DIR in result.target_paths
        assert _mod.HOOKS_TESTS_DIR not in result.target_paths

    def test_a_path_under_a_sibling_directory_with_the_same_prefix_does_not_select_the_reading_tests(self):
        result = _mod.select_pytest_targets(["claude/.claude/scripts/cursor-adapter-notes/readme.txt"])
        assert not set(_mod.CURSOR_ADAPTER_READING_TESTS) & set(result.target_paths)
        assert _mod.HOOKS_TESTS_DIR not in result.target_paths

    def test_the_adapter_directory_constant_names_a_real_directory(self):
        assert (_REPO_ROOT / _mod.CURSOR_ADAPTER_DIR).is_dir()

    def test_the_shared_payload_builder_selects_the_scripts_tests_that_import_it(self):
        result = _mod.select_pytest_targets(["claude/.claude/hooks/tests/_cursor_payloads.py"])
        assert result.is_full_suite is False
        assert "claude/.claude/scripts/tests/test_cursor_adapter_translate.py" in result.target_paths
        assert "claude/.claude/scripts/tests/test_cursor_adapter_shim_outcomes.py" in result.target_paths
        assert _mod.HOOKS_TESTS_DIR in result.target_paths

    def test_the_active_set_module_selects_the_declared_scripts_tests_that_import_it(self):
        """No scripts test imports it directly, since a scripts helper does, and the importer scan reads only test files."""
        result = _mod.select_pytest_targets(["claude/.claude/hooks/tests/_cursor_active_set.py"])
        assert result.is_full_suite is False
        assert set(_mod.SCRIPTS_TESTS_IMPORTING_HOOKS_TESTS_MODULES) <= set(result.target_paths)
        assert _mod.HOOKS_TESTS_DIR in result.target_paths

    def test_the_identity_fixtures_module_selects_every_scripts_test(self):
        result = _mod.select_pytest_targets(["claude/.claude/hooks/tests/_cursor_identity_fixtures.py"])
        assert result.is_full_suite is False
        assert _mod.SCRIPTS_TESTS_DIR in result.target_paths

    def test_every_hooks_tests_module_the_scripts_conftest_imports_selects_every_scripts_test(self):
        """The importer scan reads only test_*.py, so a conftest.py import needs its own check."""
        # Gaps:
        # - importlib loads are unseen.
        # - A hooks-tests module reached through a helper the conftest imports is unseen.
        # - Package __init__ files are unscanned.
        scripts_conftest = _REPO_ROOT / _mod.SCRIPTS_TESTS_DIR / "conftest.py"
        hooks_tests_module_stems = {path.stem for path in (_REPO_ROOT / _mod.HOOKS_TESTS_DIR).glob("*.py")}
        imported_hooks_tests_modules = _imported_module_basenames(scripts_conftest.read_text()) & hooks_tests_module_stems

        assert "_cursor_identity_fixtures" in imported_hooks_tests_modules
        for module_basename in sorted(imported_hooks_tests_modules):
            result = _mod.select_pytest_targets([f"{_mod.HOOKS_TESTS_DIR}/{module_basename}.py"])
            assert _mod.SCRIPTS_TESTS_DIR in result.target_paths, module_basename

    _HOOKS_TESTS_FIXTURE_MODULES = (
        "_cursor_payloads",
        "_cursor_identity_fixtures",
        "_review_ledger_helpers",
    )

    @staticmethod
    def _undeclared_fixture_module_importers(
        module_basename: str, sources: dict[str, str], declared: set[str]
    ) -> set[str]:
        """The keys of `sources` whose code imports `module_basename` in any form and are not in `declared`."""
        return {
            name
            for name, source in sources.items()
            if module_basename in _imported_module_basenames(source) and name not in declared
        }

    @pytest.mark.parametrize("module_basename", _HOOKS_TESTS_FIXTURE_MODULES)
    def test_every_scripts_test_importing_a_hooks_fixture_module_is_a_declared_importer(self, module_basename):
        sources = {
            f"claude/.claude/scripts/tests/{path.name}": path.read_text()
            for path in (_REPO_ROOT / _mod.SCRIPTS_TESTS_DIR).glob("test_*.py")
        }
        declared = set(_mod.SCRIPTS_TESTS_IMPORTING_HOOKS_TESTS_MODULES)
        assert self._undeclared_fixture_module_importers(module_basename, sources, declared) == set()

    @pytest.mark.parametrize("module_basename", _HOOKS_TESTS_FIXTURE_MODULES)
    def test_a_hooks_fixture_module_has_a_scripts_test_importer_for_the_scan_to_cover(self, module_basename):
        """The scan above passes vacuously for a module no scripts test imports."""
        sources = {
            f"claude/.claude/scripts/tests/{path.name}": path.read_text()
            for path in (_REPO_ROOT / _mod.SCRIPTS_TESTS_DIR).glob("test_*.py")
        }
        assert self._undeclared_fixture_module_importers(module_basename, sources, set()), (
            f"no scripts test imports {module_basename}"
        )

    @pytest.mark.parametrize("module_basename", _HOOKS_TESTS_FIXTURE_MODULES)
    @pytest.mark.parametrize(
        "import_template",
        [
            "from hooks.tests.{module} import SHIM",
            "import hooks.tests.{module}",
            "from hooks.tests import {module}",
        ],
    )
    def test_the_importer_scan_flags_an_undeclared_fixture_in_each_import_form(self, module_basename, import_template):
        fixture = {"claude/.claude/scripts/tests/test_fixture.py": import_template.format(module=module_basename) + "\n"}
        assert self._undeclared_fixture_module_importers(module_basename, fixture, set()) == set(fixture)
        assert self._undeclared_fixture_module_importers(module_basename, fixture, set(fixture)) == set()
        assert (
            self._undeclared_fixture_module_importers(module_basename, {"x.py": f"import os\n# {module_basename}\n"}, set())
            == set()
        )

    @pytest.mark.parametrize("module_basename", _HOOKS_TESTS_FIXTURE_MODULES)
    def test_a_hooks_fixture_module_selects_every_declared_scripts_test_importer(self, module_basename):
        result = _mod.select_pytest_targets([f"claude/.claude/hooks/tests/{module_basename}.py"])
        assert result.is_full_suite is False
        assert set(_mod.SCRIPTS_TESTS_IMPORTING_HOOKS_TESTS_MODULES) <= set(result.target_paths)


class TestResolveTargetPaths:
    """resolve_target_paths turns a selection's target_paths into the
    concrete argv pytest receives: globs expanded, then any path another
    selected target already collects dropped. Output is sorted, matching
    select_pytest_targets' own tuple(sorted(targets)) contract."""

    def test_directory_absorbs_a_file_target_inside_it(self):
        """Collision: HOOKS_TESTS_DIR silently under-collects, running far
        fewer tests than the whole directory holds, when
        TICKET_REFERENCE_DISCIPLINE_TEST_PATH, a file inside it, is also
        a selected target."""
        resolved = _mod.resolve_target_paths(
            [_mod.HOOKS_TESTS_DIR, _mod.TICKET_REFERENCE_DISCIPLINE_TEST_PATH], repo_root=_REPO_ROOT,
        )
        assert resolved == [_mod.HOOKS_TESTS_DIR]

    def test_directory_absorbs_a_globs_expansions(self):
        """Collision: SCRIPTS_TESTS_DIR silently under-collects, running far
        fewer tests than the whole directory holds, when
        TRANSCRIPT_ANALYSIS_TEST_GLOB expands to concrete files already
        inside it."""
        resolved = _mod.resolve_target_paths(
            [_mod.SCRIPTS_TESTS_DIR, _mod.TRANSCRIPT_ANALYSIS_TEST_GLOB], repo_root=_REPO_ROOT,
        )
        assert resolved == [_mod.SCRIPTS_TESTS_DIR]

    def test_evals_root_absorbs_the_evals_test_targets(self):
        """The evals/ FULL_SUITE_TARGETS root's own pytest walk already
        collects the review-bench glob's files and the model-resolution test."""
        resolved = _mod.resolve_target_paths(
            [*_mod.FULL_SUITE_TARGETS, _mod.REVIEW_BENCH_TEST_GLOB, _mod.MEASURE_SUBAGENT_MODEL_RESOLUTION_TEST],
            repo_root=_REPO_ROOT,
        )
        assert resolved == sorted(_mod.FULL_SUITE_TARGETS)

    def test_three_level_containment_chain_collapses_to_the_outermost_container(self):
        """Structural, synthetic -- not an observed collision. The real
        rule tables are one level deep, so only a synthetic
        fixture exercises the all-pairs-against-the-original-list behavior
        a progressively-shrinking working list would miss."""
        resolved = _mod.resolve_target_paths(["A", "A/B", "A/B/c.py"], repo_root=_REPO_ROOT)
        assert resolved == ["A"]

    def test_repeated_target_collapses_to_one_occurrence(self):
        """Structural, synthetic -- not an observed collision.
        select_pytest_targets' own `set` makes a literal repeat unreachable
        in production, but _covers excludes equality by definition, so the
        exact-duplicate filter needs a pin independent of containment."""
        resolved = _mod.resolve_target_paths(["A", "A"], repo_root=_REPO_ROOT)
        assert resolved == ["A"]

    def test_trailing_slash_container_absorbs_a_directory_inside_it(self):
        """Structural, synthetic: FULL_SUITE_TARGETS entries carry a
        trailing slash, which _is_under's `directory + "/"` concatenation
        would turn into a never-matching `claude/.claude//` prefix; _covers
        normalizes the trailing slash away before delegating to _is_under."""
        resolved = _mod.resolve_target_paths(
            ["claude/.claude/", _mod.HOOKS_DIR], repo_root=_REPO_ROOT,
        )
        assert resolved == ["claude/.claude/"]

    def test_two_sibling_directories_both_survive_in_sorted_order(self):
        """Input is deliberately reverse-sorted so the assertion can fail
        if resolve_target_paths stops sorting; feeding already-sorted
        input would leave this test unable to detect that regression."""
        resolved = _mod.resolve_target_paths(
            [_mod.HOOKS_TESTS_DIR, _mod.SKILLS_TESTS_DIR], repo_root=_REPO_ROOT,
        )
        assert resolved == sorted([_mod.HOOKS_TESTS_DIR, _mod.SKILLS_TESTS_DIR])

    def test_idempotent_on_its_own_output(self):
        """main passes an already-resolved list into build_pytest_argv,
        which resolves it again; this is the only test pinning that the
        second pass is a no-op."""
        first_pass = _mod.resolve_target_paths(
            [_mod.HOOKS_TESTS_DIR, _mod.TICKET_REFERENCE_DISCIPLINE_TEST_PATH], repo_root=_REPO_ROOT,
        )
        second_pass = _mod.resolve_target_paths(first_pass, repo_root=_REPO_ROOT)
        assert second_pass == first_pass

    def test_no_surviving_pair_in_the_real_rule_tables_satisfies_covers(self):
        """Derived invariant, not a fixed fixture: every
        DOMAIN_RULES/CROSS_DOMAIN_EXCEPTIONS target, resolved, must leave no
        pair where one covers the other, so this self-updates when a row
        gains a target. Excludes FULL_SUITE_TARGETS.
        Including it collapses the check to the disjoint FULL_SUITE_TARGETS
        roots, making the assertion pass regardless of whether _covers
        works -- and that combined universe (FULL_SUITE_TARGETS plus every
        inside-root domain target) isn't a selection select_pytest_targets
        ever actually returns: its fail-open result is FULL_SUITE_TARGETS
        alone."""
        universe: set[str] = set()
        for _predicate, targets in (*_mod.DOMAIN_RULES, *_mod.CROSS_DOMAIN_EXCEPTIONS, *_mod.SUPPLEMENTARY_RULES):
            universe.update(targets)
        assert not (set(_mod.FULL_SUITE_TARGETS) & universe)

        resolved = _mod.resolve_target_paths(sorted(universe), repo_root=_REPO_ROOT)
        violations = [
            (container, candidate)
            for container in resolved
            for candidate in resolved
            if _mod._covers(container, candidate)
        ]
        assert not violations, violations

    def test_covers_is_correct_for_a_known_real_containing_and_non_containing_pair(self):
        """Unit-level check on _covers directly, bypassing
        resolve_target_paths. The test above only re-checks _covers against
        resolve_target_paths' own survivor list, which a false-negative bug
        in _covers would produce regardless -- this pins _covers' answer
        for a real containing pair and a real non-containing pair from the
        same rule-table universe."""
        assert _mod._covers(_mod.HOOKS_TESTS_DIR, _mod.TICKET_REFERENCE_DISCIPLINE_TEST_PATH) is True
        assert _mod._covers(_mod.SKILLS_TESTS_DIR, _mod.HOOKS_TESTS_DIR) is False

    def test_empty_input_resolves_to_an_empty_list(self):
        """resolve_target_paths runs unconditionally in main before the
        full-suite/empty/domain branch is decided, so an empty domain
        selection (e.g. .claude/plans/-only changes) reaches it with ()."""
        assert _mod.resolve_target_paths([], repo_root=_REPO_ROOT) == []


class TestBuildPytestArgv:
    def test_plain_directory_targets_pass_through_unchanged(self):
        """Input is deliberately reverse-sorted so the assertion can fail
        if resolve_target_paths stops sorting; feeding already-sorted
        input would leave this test unable to detect that regression."""
        argv = _mod.build_pytest_argv(
            [_mod.SCRIPTS_TESTS_DIR, _mod.HOOKS_TESTS_DIR], [], repo_root=_REPO_ROOT,
        )
        assert argv == sorted([_mod.SCRIPTS_TESTS_DIR, _mod.HOOKS_TESTS_DIR])

    def test_glob_target_expands_to_concrete_sorted_files_on_disk(self):
        argv = _mod.build_pytest_argv([_mod.TRANSCRIPT_ANALYSIS_TEST_GLOB], [], repo_root=_REPO_ROOT)
        assert argv, "glob target must expand to at least one file"
        assert argv == sorted(argv)
        for path in argv:
            assert path.startswith("claude/.claude/scripts/tests/test_transcript_analysis")
            assert path.endswith(".py")

    def test_passthrough_args_appended_after_target_paths(self):
        argv = _mod.build_pytest_argv(
            [_mod.SCRIPTS_TESTS_DIR], ["-k", "select_tests", "-v"], repo_root=_REPO_ROOT,
        )
        assert argv == [_mod.SCRIPTS_TESTS_DIR, "-k", "select_tests", "-v"]

    def test_resolves_target_paths_before_appending_passthrough_args(self):
        """A directory-plus-contained-file input must collapse to the
        directory before passthrough args are appended, not after."""
        argv = _mod.build_pytest_argv(
            [_mod.HOOKS_TESTS_DIR, _mod.TICKET_REFERENCE_DISCIPLINE_TEST_PATH],
            ["-k", "foo"],
            repo_root=_REPO_ROOT,
        )
        assert argv == [_mod.HOOKS_TESTS_DIR, "-k", "foo"]

    def test_passthrough_path_still_shadows_a_selected_directory(self):
        """Containment resolution covers target_paths only. A path passed on the
        command line reaches pytest verbatim and does shadow a selected directory
        there -- deliberate, because classifying passthrough tokens as paths means
        parsing pytest's option grammar."""
        argv = _mod.build_pytest_argv(
            [_mod.HOOKS_TESTS_DIR],
            [_mod.TICKET_REFERENCE_DISCIPLINE_TEST_PATH],
            repo_root=_REPO_ROOT,
        )
        assert argv == [_mod.HOOKS_TESTS_DIR, _mod.TICKET_REFERENCE_DISCIPLINE_TEST_PATH]


class TestRunPytest:
    def test_invokes_resolved_pytest_executable_with_constructed_argv(self, tmp_path, monkeypatch):
        """No .venv-shaped sibling next to sys.executable in this fixture,
        so the fallback bare "pytest" name is what should reach the stubbed
        run() -- the real pytest subprocess is never shelled out to."""
        recorded = {}

        class _FakeCompletedProcess:
            returncode = 7

        def fake_run(cmd, *, cwd, check, env):
            recorded["cmd"] = cmd
            recorded["cwd"] = cwd
            recorded["check"] = check
            recorded["env"] = env
            return _FakeCompletedProcess()

        monkeypatch.setattr(sys, "executable", str(tmp_path / "python3"))
        exit_code = _mod.run_pytest(["claude/.claude/hooks/tests"], cwd=tmp_path, run=fake_run)

        assert exit_code == 7
        assert recorded["cmd"] == ["pytest", "claude/.claude/hooks/tests"]
        assert recorded["cwd"] == tmp_path
        assert recorded["check"] is False
        assert recorded["env"] is None

    def test_forwards_the_env_kwarg_to_run(self, tmp_path, monkeypatch):
        """The env dict pytest_subprocess_env builds must reach the actual
        pytest subprocess, not just get computed and discarded."""
        recorded = {}

        def fake_run(cmd, *, cwd, check, env):
            recorded["env"] = env
            return _FakeCompletedProcess()

        monkeypatch.setattr(sys, "executable", str(tmp_path / "python3"))
        fake_env = {"PATH": "/usr/bin", _mod.XDIST_WORKER_ENV_VAR: "4"}

        _mod.run_pytest([], cwd=tmp_path, run=fake_run, env=fake_env)

        assert recorded["env"] == fake_env

    def test_resolves_pytest_from_the_sys_executable_sibling_when_present(self, tmp_path, monkeypatch):
        venv_bin = tmp_path / "venv_bin"
        venv_bin.mkdir()
        fake_python = venv_bin / "python3"
        fake_python.write_text("")
        fake_pytest = venv_bin / "pytest"
        fake_pytest.write_text("")
        monkeypatch.setattr(sys, "executable", str(fake_python))

        recorded = {}

        class _FakeCompletedProcess:
            returncode = 0

        def fake_run(cmd, *, cwd, check, env):
            recorded["cmd"] = cmd
            return _FakeCompletedProcess()

        _mod.run_pytest([], cwd=tmp_path, run=fake_run)

        assert recorded["cmd"][0] == str(fake_pytest)


class TestCpuBudget:
    def test_psutil_is_not_importable(self):
        """Checks psutil importability directly, matching xdist's own `try:
        import psutil` check (xdist/plugin.py:26-53) rather than
        requirements-dev.txt's manifest text, as a tripwire against a
        transitive psutil dependency silently diverging `_cpu_budget()` from
        `-n auto`'s actual behavior."""
        assert importlib.util.find_spec("psutil") is None, (
            "psutil is importable in this environment -- _cpu_budget() mirrors "
            "xdist's non-psutil `-n auto` provider chain (sched_getaffinity / "
            "cpu_count), so its computed budget now diverges from what "
            "`-n auto` would actually pick"
        )

    def test_returns_a_positive_int(self):
        assert _mod._cpu_budget() >= 1

    def test_falls_back_to_cpu_count_when_sched_getaffinity_is_unavailable(self, monkeypatch):
        """Forces the ImportError branch (e.g. macOS, where sched_getaffinity
        doesn't exist) by deleting os.sched_getaffinity itself."""
        monkeypatch.delattr(os, "sched_getaffinity", raising=False)
        monkeypatch.setattr(os, "cpu_count", lambda: 4)

        assert _mod._cpu_budget() == 4

    def test_zero_affinity_result_floors_at_one(self, monkeypatch):
        """Forces the `n if n else 1` guard by returning an empty affinity set."""
        monkeypatch.setattr(os, "sched_getaffinity", lambda pid: set(), raising=False)

        assert _mod._cpu_budget() == 1

    def test_cpu_count_none_floors_at_one(self, monkeypatch):
        """Forces the ImportError branch's own `n if n else 1` guard.
        os.cpu_count() returns None when the CPU count is undeterminable,
        per its own docs."""
        monkeypatch.delattr(os, "sched_getaffinity", raising=False)
        monkeypatch.setattr(os, "cpu_count", lambda: None)

        assert _mod._cpu_budget() == 1


class TestComputeWorkerCount:
    @pytest.mark.parametrize(
        ("cpu_budget", "load_one_minute", "expected"),
        [
            pytest.param(16, 0.4, 16, id="idle-machine-returns-cpu-budget-unchanged"),
            pytest.param(1, 0.0, 1, id="cpu-budget-one-returns-one-not-the-floor"),
            pytest.param(2, 0.0, 2, id="floor-and-cap-arms-coincide-at-cpu-budget-two"),
            pytest.param(8, 3.0, 5, id="mid-range-load-lands-strictly-between-floor-and-cap"),
            pytest.param(8, 6.5, 2, id="moderate-contention-lands-at-the-floor"),
            pytest.param(8, 6.9, 2, id="proportional-term-alone-would-land-under-two"),
            pytest.param(8, 20.0, 2, id="extreme-overload-floors-at-two"),
        ],
    )
    def test_formula_table(self, cpu_budget, load_one_minute, expected):
        assert _mod.compute_worker_count(
            cpu_budget=cpu_budget, load_one_minute=load_one_minute,
        ) == expected

    def test_never_exceeds_cpu_budget(self):
        """Never more workers than -n auto would have picked is an invariant,
        not an emergent property of the table above -- checked directly
        across a spread of budgets and loads."""
        for cpu_budget in range(1, 17):
            for load_one_minute in (-5.0, 0.0, cpu_budget / 2, cpu_budget * 2):
                workers = _mod.compute_worker_count(
                    cpu_budget=cpu_budget, load_one_minute=load_one_minute,
                )
                assert workers <= cpu_budget

    def test_round_half_to_even_boundary_is_pinned(self):
        """Pins round()'s tie-breaking rule at a .5 boundary so a later
        change to _MIN_LOAD_AWARE_WORKERS or the formula shape can't
        silently invert it."""
        assert round(2.5) == 2
        assert _mod.compute_worker_count(cpu_budget=8, load_one_minute=5.5) == 2


class TestPytestSubprocessEnv:
    def test_computes_worker_count_from_load_average_when_unset(self, monkeypatch):
        """_cpu_budget is stubbed so the expected value is a hand-derived
        literal, independent of the real machine's CPU count.
        TestComputeWorkerCount already covers the formula; this test covers
        only the wiring -- base_env preserved, the right key set from the
        right call."""
        monkeypatch.setattr(_mod, "_cpu_budget", lambda: 8)
        base_env = {"PATH": "/usr/bin"}

        result = _mod.pytest_subprocess_env(base_env, getloadavg=lambda: (2.0, 1.0, 0.5))

        # cpu_budget=8, load=2.0 -> round(8-2.0)=6, min(8,6)=6, floor min(2,8)=2, max(2,6)=6
        assert result.outcome == _mod.WORKER_SIZING_COMPUTED
        assert result.env[_mod.XDIST_WORKER_ENV_VAR] == "6"
        assert result.env["PATH"] == "/usr/bin"
        assert result.worker_count == 6
        assert result.load_average == 2.0

    def test_preset_non_empty_value_passes_through_untouched(self):
        base_env = {_mod.XDIST_WORKER_ENV_VAR: "3", "PATH": "/usr/bin"}

        def fail_getloadavg():
            raise AssertionError("getloadavg must not be called when the var is already set")

        result = _mod.pytest_subprocess_env(base_env, getloadavg=fail_getloadavg)

        assert result.outcome == _mod.WORKER_SIZING_ALREADY_SET
        assert result.env == base_env
        assert result.env is not base_env
        assert result.worker_count is None
        assert result.load_average is None

    def test_empty_string_value_does_not_count_as_set(self):
        """xdist treats an empty-string PYTEST_XDIST_AUTO_NUM_WORKERS as
        unset, so an empty-string base_env value must still compute a fresh
        one."""
        base_env = {_mod.XDIST_WORKER_ENV_VAR: "", "PATH": "/usr/bin"}

        result = _mod.pytest_subprocess_env(base_env, getloadavg=lambda: (1.0, 0.0, 0.0))

        assert result.outcome == _mod.WORKER_SIZING_COMPUTED
        assert result.env[_mod.XDIST_WORKER_ENV_VAR] != ""

    def test_oserror_from_getloadavg_leaves_the_var_unset(self):
        base_env = {"PATH": "/usr/bin"}

        def raising_getloadavg():
            raise OSError("no load average on this platform")

        result = _mod.pytest_subprocess_env(base_env, getloadavg=raising_getloadavg)

        assert result.outcome == _mod.WORKER_SIZING_UNAVAILABLE
        assert _mod.XDIST_WORKER_ENV_VAR not in result.env
        assert result.env == base_env
        assert result.worker_count is None
        assert result.load_average is None


# Every constant backing an exact-match predicate (`p == CONSTANT`, or
# membership in a tuple of constants) in
# DOMAIN_RULES/CROSS_DOMAIN_EXCEPTIONS/SUPPLEMENTARY_RULES.
# A rename that drifts one of these from its
# real on-disk path leaves that predicate silently dead -- it matches
# nothing, and no test fails.
_EXACT_MATCH_LITERAL_PATH_CONSTANTS: tuple[str, ...] = (
    _mod.SKILL_AUXILIARY_FILES_MODULE,
    _mod.TIMING_SPLIT_MODULE,
    _mod.SELECT_TESTS_SCRIPT,
    _mod.CONFIG_ROWS_MODULE,
    _mod.CONFIG_MODULE,
    _mod.CONFIG_DIR_MODULE,
    _mod.BRANCH_RECORDS_MODULE,
    _mod.SKILL_STRUCTURE_VALIDATOR_MODULE,
    *sorted(_mod.HOOKS_TESTS_MODULES_IMPORTED_BY_SCRIPTS_TESTS),
    _mod.README_MD,
    _mod.INSTALL_SH,
    _mod.INSTALL_DEV_SH,
    _mod.CLAUDE_SETTINGS_JSON,
    _mod.HANDOFF_SKILL_MD,
    _mod.MARKER_CLEAR_STALE_PY,
    _mod.REVIEW_PR_AUDIT_SCRIPT,
    _mod.REVIEW_PR_SKILL_MD,
    _mod.PERIOD_COST_REPORT_SKILL_MD,
    *sorted(_mod.SKILL_FILES_READ_BY_HOOK_TESTS),
    *_mod.HOOK_HELPERS_RUN_BY_SCRIPTS_TESTS,
    _mod.RESUME_CONTEXT_SKILL_MD,
    _mod.PLAN_IT_SKILL_MD,
    _mod.HOOKS_SHARED_LIB_SH,
    _mod.GLOBAL_CLAUDE_MD,
    _mod.ROOT_CLAUDE_MD,
    _mod.ROOT_SETTINGS_JSON,
    _mod.RGIGNORE,
    _mod.ROOT_PRIVATE_PROJECTS_OPTIN,
    _mod.ROOT_CLAUDE_CONFIG_IDENTITY,
    _mod.STATUSLINE_COMMAND_SH,
    _mod.CONFIG_KEYS_PSV,
    _mod.CHANGELOG_MD,
    _mod.SKILL_EVALS_RUNNER,
    _mod.REVIEW_BENCH_RUNNER,
    _mod.REPLAY_BENCH_RUNNER,
    _mod.MEASURE_SUBAGENT_MODEL_RESOLUTION,
    _mod.MEASURE_SUBAGENT_MODEL_RESOLUTION_TEST,
    _mod.MEASURE_EXPLORE_RECALL,
    _mod.MEASURE_EXPLORE_RECALL_TEST,
    _mod.MEASURE_EXPLORE_RECALL_FIXTURE,
    _mod.MEASURE_MAIN_SESSION_RULE_ADHERENCE,
    _mod.MEASURE_MAIN_SESSION_RULE_ADHERENCE_TEST,
    _mod.MAIN_SESSION_RULE_ADHERENCE_FIXTURES_TEST,
    _mod.MEASURE_SKILL_REINJECTION,
    _mod.MEASURE_SKILL_REINJECTION_TEST,
    _mod.EVALS_PROCESS_TEST_HELPERS,
    _mod.TEMP_PROJECT_STAGED_PATCH,
    _mod.EVALS_README_MD,
    _mod.EVALS_CONFTEST,
    _mod.TRANSCRIPT_ANALYSIS_SCRIPT,
    _mod.COMPACTION_CONTEXT_SCRIPT,
    _mod.COMPACTION_CONTEXT_TEST_HELPERS,
    _mod.BRANCH_RECORDS_TEST_HELPERS,
    _mod.SKILL_REINJECTION_TEST_HELPERS,
    *_mod.SCRIPTS_TESTS_PACKAGE_MARKERS,
    _mod.CODE_FILE_SIZE_EXCEPTIONS_TOML,
    _mod.CODE_FILE_SIZE_MODULE_PATH,
)

# The CROSS_DOMAIN_EXCEPTIONS/DOMAIN_RULES targets that name a file rather
# than a domain directory. Its only consumer is the fidelity partition below
# -- _expand_target (select-tests.py) partitions on "*" in target and has no
# use for this distinction, so it stays a test-only constant.
_FILE_TARGETS: frozenset[str] = frozenset({
    _mod.TICKET_REFERENCE_DISCIPLINE_TEST_PATH,
    _mod.CODE_FILE_SIZE_TEST_PATH,
    _mod.PYTEST_COLLECTION_CONFIG_TEST_PATH,
    _mod.CLAUDE_MD_EXCLUDES_TEST_PATH,
    _mod.GLOBAL_CLAUDE_MD_GROUPS_TEST_PATH,
    _mod.DESIGN_DECISION_FILES_TEST_PATH,
    _mod.HOOK_ALIGNMENT_TEST_PATH,
    _mod.SELECT_TESTS_TEST_PATH,
    _mod.TRANSCRIPT_DENIALS_TEST_PATH,
    _mod.TRANSCRIPT_REVIEW_ROUNDS_TEST_PATH,
    _mod.TRANSCRIPT_COST_COUNTS_TEST_PATH,
    _mod.TRANSCRIPT_REDACTION_TEST_PATH,
    _mod.DOC_COUNTS_TEST_PATH,
    _mod.MEASURE_SUBAGENT_MODEL_RESOLUTION_TEST,
    _mod.REPLAY_BENCH_ARMS_TEST_PATH,
    _mod.MEASURE_EXPLORE_RECALL_TEST,
    *_mod.CURSOR_ADAPTER_READING_TESTS,
    _mod.MEASURE_MAIN_SESSION_RULE_ADHERENCE_TEST,
    _mod.MAIN_SESSION_RULE_ADHERENCE_FIXTURES_TEST,
    _mod.MEASURE_SKILL_REINJECTION_TEST,
    *_mod.HOOKS_TESTS_IMPORTING_TRANSCRIPT_ANALYSIS,
    *_mod.HOOKS_TESTS_IMPORTING_CONFIG,
    *_mod.SKILLS_TESTS_IMPORTING_CONFIG,
    *_mod.HOOKS_TESTS_IMPORTING_SKILL_STRUCTURE_VALIDATOR,
    *_mod.SCRIPTS_TESTS_IMPORTING_SKILL_STRUCTURE_VALIDATOR,
    *_mod.SKILLS_TESTS_IMPORTING_SKILL_EVALS_RUNNER,
    *_mod.SCRIPTS_TESTS_IMPORTING_HOOKS_TESTS_MODULES,
    _mod.NUDGE_ERROR_MODE_ANALYSIS_TEST_PATH,
    _mod.RESTORE_SESSION_STATE_ON_COMPACT_TEST_PATH,
    _mod.REVIEW_LEDGER_SWEEP_ARCHIVE_TEST_PATH,
    _mod.PLAN_SHAPE_TEST_PATH,
    _mod.TRANSCRIPT_REVIEW_TRACE_SPAWN_ROUNDS_TEST_PATH,
    _mod.ROUTING_GUARD_CAPTURE_TEST_PATH,
    *_mod.DOCS_READING_TESTS,
})

# Add a pair only for a skill file a HOOKS_TESTS_DIR test reads by exact path, a SKILL.md path read from a
# SCRIPTS_TESTS_DIR test, or the settings.base.json read from test_claude_enable_tool.py.
# Add no HOOKS_TESTS_DIR pair for HANDOFF_SKILL_MD; SKILL_FILES_READ_BY_HOOK_TESTS's comment says why.
# Each pair was hand-checked against its citing test's own read call. The list is not
# derived from SKILL_FILES_READ_BY_HOOK_TESTS or the CLAUDE_SETTINGS_JSON row,
# so it is DAMP test data (CLAUDE.md's named exception) rather than a DRY
# violation.
# - HOOKS_TESTS_DIR entries' read paths are exactly the
#   SKILL_FILES_READ_BY_HOOK_TESTS members, which the equality test below enforces.
# - SCRIPTS_TESTS_DIR SKILL.md entries are not exhaustive.
# - Nothing checks that a listed reader still reads its pair's file.
# - TestCrossDomainReadCompleteness is the enforced read check and does not
#   consult this list.
_KNOWN_CROSS_DOMAIN_READS: tuple[tuple[str, str], ...] = (
    ("claude/.claude/hooks/tests/test_reconciliation_block_consistency.py",
     "claude-skills/skills/code-review/SKILL.md"),
    ("claude/.claude/hooks/tests/test_reconciliation_block_consistency.py",
     "claude-skills/skills/plan-review/ROUTING.md"),
    ("claude/.claude/hooks/tests/test_require_memory_skill.py",
     "claude-skills/skills/ai-instruction-and-memory-files/SKILL.md"),
    ("claude/.claude/hooks/tests/test_require_plan_review.py",
     "claude-skills/skills/plan-review/SKILL.md"),
    ("claude/.claude/hooks/tests/test_require_ready_for_review.py",
     "claude-skills/skills/ready-for-review/SKILL.md"),
    ("claude/.claude/hooks/tests/test_require_respond_pr.py",
     "claude-skills/skills/error-mode-analysis/SKILL.md"),
    ("claude/.claude/hooks/tests/test_require_respond_pr.py",
     "claude-skills/skills/respond-pr/SKILL.md"),
    ("claude/.claude/hooks/tests/test_require_review_orchestrator_routing.py",
     "claude-skills/skills/subagent-delegation/SKILL.md"),
    ("claude/.claude/hooks/tests/test_require_routing_read.py",
     "claude-skills/skills/plan-review/SKILL.md"),
    ("claude/.claude/hooks/tests/test_require_skill_review.py",
     "plugins/skill-management/skills/skill-review/SKILL.md"),
    ("claude/.claude/hooks/tests/test_resume_command_template_contract.py",
     "claude-skills/skills/brief/SKILL.md"),
    ("claude/.claude/scripts/tests/test_claude_enable_tool.py",
     "claude/.claude/settings.base.json"),
    ("claude/.claude/scripts/tests/test_findings_path_suffix.py",
     "claude-skills/skills/code-review/SKILL.md"),
    ("claude/.claude/scripts/tests/test_findings_path_suffix.py",
     "claude-skills/skills/ready-for-review/SKILL.md"),
    ("claude/.claude/scripts/tests/test_plan_shape.py",
     "claude-skills/skills/plan-it/SKILL.md"),
    ("claude/.claude/scripts/tests/test_pr_create_preflight.py",
     "claude-skills/skills/ready-for-review/SKILL.md"),
    ("claude/.claude/scripts/tests/test_resume_context_same_session.py",
     "claude-skills/skills/resume-context/SKILL.md"),
    ("claude/.claude/scripts/tests/test_transcript_review_trace_spawn_rounds.py",
     "claude-skills/skills/plan-review/SKILL.md"),
    ("claude/.claude/scripts/tests/test_transcript_review_trace_spawn_rounds.py",
     "claude-skills/skills/ready-for-review/SKILL.md"),
)


class TestKnownCrossDomainReadsAudit:
    """Cross-checks `_KNOWN_CROSS_DOMAIN_READS` against
    `select_pytest_targets`."""

    def test_each_known_read_selects_a_target_covering_its_reading_test(self):
        for reading_test, read_path in _KNOWN_CROSS_DOMAIN_READS:
            result = _mod.select_pytest_targets([read_path])
            assert result.is_full_suite is False, read_path
            covered = _selection_covers(result.target_paths, reading_test)
            assert covered, f"{read_path!r} selects {result.target_paths!r}, which does not cover {reading_test}"

    def test_skill_files_read_by_hook_tests_equals_known_reads_under_hooks_tests_dir(self):
        expected = {
            read_path for reading_test, read_path in _KNOWN_CROSS_DOMAIN_READS
            if _mod._is_under(reading_test, _mod.HOOKS_TESTS_DIR)
        }
        assert expected == _mod.SKILL_FILES_READ_BY_HOOK_TESTS


_CI_PYTEST_COMMAND = ("pytest",)
_CI_LINT_COMMAND = ("ruff", "check")
_CI_PYTEST_STEP_COUNT = 2


def _leading_positional_roots(run_command: str, command_words: tuple[str, ...]) -> frozenset[str]:
    """The `rstrip("/")` roots between `command_words` and the first
    option-looking token of a shell command line."""
    tokens = shlex.split(run_command)
    assert tuple(tokens[:len(command_words)]) == command_words, run_command
    roots: list[str] = []
    for token in tokens[len(command_words):]:
        if token.startswith("-"):
            break
        roots.append(token.rstrip("/"))
    return frozenset(roots)


def _steps_running(steps: list[dict], command_words: tuple[str, ...]) -> list[dict]:
    return [step for step in steps if tuple(step.get("run", "").split()[:len(command_words)]) == command_words]


def _ci_step_roots(steps: list[dict]) -> list[tuple[str, frozenset[str]]]:
    """A (step name, positional roots) pair for every pytest step plus the
    lint step. Each is found by its command (`pytest`, `ruff check`), not by
    its step name, so a rename cannot hide a step from the parity check."""
    pytest_steps = _steps_running(steps, _CI_PYTEST_COMMAND)
    assert len(pytest_steps) == _CI_PYTEST_STEP_COUNT, (
        f"expected {_CI_PYTEST_STEP_COUNT} pytest steps in tests.yml's test-slice job, "
        f"found {[step.get('name') for step in pytest_steps]}"
    )
    lint_steps = _steps_running(steps, _CI_LINT_COMMAND)
    assert len(lint_steps) == 1, (
        f"expected exactly one `{' '.join(_CI_LINT_COMMAND)}` step in tests.yml's test-slice job, "
        f"found {[step.get('name') for step in lint_steps]}"
    )
    (lint_step,) = lint_steps
    return [
        (
            step.get("name", step["run"]),
            _leading_positional_roots(step["run"], _CI_LINT_COMMAND if step is lint_step else _CI_PYTEST_COMMAND),
        )
        for step in [*pytest_steps, lint_step]
    ]


def _steps_whose_roots_differ_from(
    steps: list[dict], expected_roots: frozenset[str],
) -> list[tuple[str, frozenset[str]]]:
    return [(name, roots) for name, roots in _ci_step_roots(steps) if roots != expected_roots]


def _targets_outside_roots(targets: set[str], roots: tuple[str, ...]) -> list[str]:
    stripped_roots = [root.rstrip("/") for root in roots]
    return sorted(
        target for target in targets
        if not any(_mod._is_under(target, root) for root in stripped_roots)
    )


class TestSupplementaryTargets:
    """SUPPLEMENTARY_RULES adds the size check to a domain selection through add_supplementary_targets,
    which `main` applies after select_pytest_targets."""

    @staticmethod
    def _selection_with_supplements(paths: list[str]):
        return _mod.add_supplementary_targets(_mod.select_pytest_targets(paths), paths)

    @pytest.mark.parametrize(
        "changed_path",
        [
            "claude/.claude/scripts/mark-terminal.py",
            _mod.INSTALL_SH,
            "scripts/list-shell-files.sh",
            _mod.SKILL_EVALS_RUNNER,
        ],
    )
    def test_domain_selected_py_or_sh_path_gains_the_size_check(self, changed_path):
        base_selection = _mod.select_pytest_targets([changed_path])
        assert base_selection.is_full_suite is False
        assert _mod.CODE_FILE_SIZE_TEST_PATH not in base_selection.target_paths

        result = self._selection_with_supplements([changed_path])

        assert result.is_full_suite is False
        assert result.reason == "domain-selected"
        assert result.target_paths == tuple(sorted({*base_selection.target_paths, _mod.CODE_FILE_SIZE_TEST_PATH}))

    def test_domain_selected_md_path_does_not_gain_the_size_check(self):
        result = self._selection_with_supplements(["docs/design-decisions/code-file-line-limit.md"])

        assert result.is_full_suite is False
        assert _mod.CODE_FILE_SIZE_TEST_PATH not in result.target_paths

    def test_unmapped_evals_py_path_falls_open_and_gains_nothing(self):
        result = self._selection_with_supplements(["evals/unmapped_tool.py"])

        assert result.is_full_suite is True
        assert result.target_paths == _mod.FULL_SUITE_TARGETS

    def test_full_suite_selection_passes_through_unchanged(self):
        paths = ["tool.py"]
        base_selection = _mod.select_pytest_targets(paths)

        result = _mod.add_supplementary_targets(base_selection, paths)

        assert result == base_selection
        assert result.reason == "unmatched-path"

    def test_plans_dir_py_path_selects_nothing_from_domain_rules_and_gains_exactly_the_size_check(self):
        plans_dir_py_path = f"{_mod.PLANS_DIR}/some-plan.py"
        base_selection = _mod.select_pytest_targets([plans_dir_py_path])
        assert base_selection.is_full_suite is False
        assert base_selection.target_paths == ()

        result = _mod.add_supplementary_targets(base_selection, [plans_dir_py_path])

        assert result.is_full_suite is False
        assert result.target_paths == (_mod.CODE_FILE_SIZE_TEST_PATH,)

    def test_exception_table_path_selects_exactly_the_size_check(self):
        """The CROSS_DOMAIN_EXCEPTIONS row is guarded only here: the read-completeness scan skips a path that falls open."""
        result = _mod.select_pytest_targets([_mod.CODE_FILE_SIZE_EXCEPTIONS_TOML])

        assert result.is_full_suite is False
        assert result.target_paths == (_mod.CODE_FILE_SIZE_TEST_PATH,)

    def test_size_check_module_path_gains_the_select_tests_test_and_the_size_check(self):
        result = self._selection_with_supplements([_mod.CODE_FILE_SIZE_MODULE_PATH])

        assert result.is_full_suite is False
        assert _mod.SELECT_TESTS_TEST_PATH in result.target_paths
        assert _mod.CODE_FILE_SIZE_TEST_PATH in result.target_paths

    # A GLOBAL_TRIGGER_PATHS member's change selects the full suite, which covers every importer.
    # Imports match by basename, hiding which conftest.py one names. For any module, a same-named import counts as an importer.
    _RULE_SELECTED_CLAUDE_TESTS_MODULES = tuple(
        str(path.relative_to(_REPO_ROOT))
        for path in sorted((_REPO_ROOT / _mod.CLAUDE_TESTS_DIR).glob("*.py"))
        if not path.name.startswith("test_")
        and path.name != "conftest.py"
        and str(path.relative_to(_REPO_ROOT)) not in _mod.GLOBAL_TRIGGER_PATHS
    )

    def test_the_module_scan_includes_the_size_check_and_config_rows_modules(self):
        """An empty module tuple would make pytest skip the scan below instead of failing it."""
        assert {_mod.CODE_FILE_SIZE_MODULE_PATH, _mod.CONFIG_ROWS_MODULE} <= set(self._RULE_SELECTED_CLAUDE_TESTS_MODULES)

    @pytest.mark.parametrize("module_path", _RULE_SELECTED_CLAUDE_TESTS_MODULES)
    def test_a_claude_tests_module_change_selects_every_test_that_imports_it(self, module_path):
        # Gaps:
        # - evals/ is unscanned.
        # - conftest.py files and other non-test modules are unscanned, so a module only they import fails this scan.
        # - importlib loads are unseen.
        # - Transitive importers through another test module are unseen.
        # - The module glob skips subdirectories of claude/.claude/tests/.
        module_basename = Path(module_path).stem
        importers = {
            relpath for relpath, basenames in _corpus_imported_module_basenames().items() if module_basename in basenames
        }
        assert importers, (
            f"no test imports {module_path}: give it a test importer, or add a condition "
            f"to the filter that builds _RULE_SELECTED_CLAUDE_TESTS_MODULES "
            f"if only conftest.py or other non-test modules import it"
        )
        result = self._selection_with_supplements([module_path])
        assert result.is_full_suite is False
        assert _importers_outside_selection(importers, result.target_paths) == []

    @pytest.mark.parametrize(
        ("importers", "target_paths", "expected_uncovered"),
        [
            pytest.param(
                {"claude/.claude/hooks/tests/test_agent_roster.py", "claude/.claude/scripts/tests/test_select_tests.py"},
                ("claude/.claude/hooks/tests",),
                ["claude/.claude/scripts/tests/test_select_tests.py"],
                id="reports-only-the-importer-outside-the-targets",
            ),
            pytest.param(
                {"claude/.claude/hooks/tests/test_agent_roster.py"},
                ("claude/.claude/hooks/tests",),
                [],
                id="reports-nothing-when-every-importer-is-covered",
            ),
            pytest.param(
                {"claude/.claude/hooks/tests/test_agent_roster.py"},
                (),
                ["claude/.claude/hooks/tests/test_agent_roster.py"],
                id="reports-every-importer-when-nothing-is-selected",
            ),
        ],
    )
    def test_importers_outside_selection_reports_each_uncovered_importer(
        self, importers, target_paths, expected_uncovered
    ):
        assert _importers_outside_selection(importers, target_paths) == expected_uncovered

    def test_code_file_change_predicate_matches_py_and_sh_only(self):
        assert _mod._is_code_file_change("install.sh")
        assert _mod._is_code_file_change("tool.py")
        assert not _mod._is_code_file_change("README.md")
        assert not _mod._is_code_file_change("code-file-size-exceptions.toml")

    @pytest.mark.parametrize("counted_suffix", code_file_size.COUNTED_SUFFIXES)
    def test_code_file_change_predicate_accepts_every_suffix_the_size_check_counts(self, counted_suffix):
        assert _mod._is_code_file_change(f"some/path/tool{counted_suffix}")


class TestRuleTablePathFidelity:
    """Catches silent drift if a rule-table target directory is later
    renamed or a glob pattern stops matching anything."""

    def _all_targets(self) -> set[str]:
        targets = set(_mod.FULL_SUITE_TARGETS)
        for _, domain_targets in _mod.DOMAIN_RULES:
            targets.update(domain_targets)
        for _, exception_targets in _mod.CROSS_DOMAIN_EXCEPTIONS:
            targets.update(exception_targets)
        for _, supplementary_targets in _mod.SUPPLEMENTARY_RULES:
            targets.update(supplementary_targets)
        return targets

    def test_worktrees_dir_name_is_pruned_by_norecursedirs(self):
        """Pins WORKTREES_DIR_NAME against pyproject.toml's norecursedirs
        entry, so a future rename of the worktree-directory convention fails
        deterministically here instead of surfacing as a returning
        intermittent failure in the cross-domain read-completeness tests."""
        import tomllib

        with (_REPO_ROOT / "pyproject.toml").open("rb") as f:
            config = tomllib.load(f)
        norecursedirs = config["tool"]["pytest"]["ini_options"]["norecursedirs"]
        assert _mod.WORKTREES_DIR_NAME in norecursedirs

    def test_every_domain_target_sits_under_a_full_suite_root(self):
        """A fail-open selection is exactly FULL_SUITE_TARGETS, so a domain
        target outside every root would be selected by a diff yet never run
        by a fail-open fallback."""
        # Checks root membership only, not norecursedirs pruning: no domain target sits under a pruned directory.
        domain_targets: set[str] = set()
        for _, targets in (*_mod.DOMAIN_RULES, *_mod.CROSS_DOMAIN_EXCEPTIONS, *_mod.SUPPLEMENTARY_RULES):
            domain_targets.update(targets)
        assert _targets_outside_roots(domain_targets, _mod.FULL_SUITE_TARGETS) == []

    def test_a_domain_target_outside_every_full_suite_root_is_reported(self):
        outside_targets = _targets_outside_roots(
            {"claude/.claude/hooks/tests", "docs/other"}, _mod.FULL_SUITE_TARGETS,
        )
        assert outside_targets == ["docs/other"]

    def test_full_suite_targets_equal_the_roots_of_every_ci_pytest_and_lint_step(self):
        steps = ci_test_slice_job()["steps"]
        expected_roots = frozenset(root.rstrip("/") for root in _mod.FULL_SUITE_TARGETS)
        assert _steps_whose_roots_differ_from(steps, expected_roots) == []

    def test_a_ci_step_missing_a_root_is_reported_by_name(self):
        steps = [
            {"name": "Run tests (parallel)", "run": 'pytest a/ b/ -v -m "not timing"'},
            {"name": "Run tests (timing, serial)", "run": "pytest a/ -v -m timing -n0"},
            {"name": "Lint", "run": "ruff check a/ b/"},
        ]
        differing = _steps_whose_roots_differ_from(steps, frozenset({"a", "b"}))
        assert differing == [("Run tests (timing, serial)", frozenset({"a"}))]

    def test_a_renamed_lint_step_is_still_found_by_its_command(self):
        steps = [
            {"name": "Run tests (parallel)", "run": "pytest a/ -v"},
            {"name": "Run tests (timing, serial)", "run": "pytest a/ -v -n0"},
            {"name": "Static analysis", "run": "ruff check a/ b/"},
        ]
        differing = _steps_whose_roots_differ_from(steps, frozenset({"a"}))
        assert differing == [("Static analysis", frozenset({"a", "b"}))]

    def test_ci_roots_extraction_rejects_a_workflow_without_the_expected_pytest_steps(self):
        steps = [
            {"name": "Run tests (parallel)", "run": "pytest a/ -v"},
            {"name": "Lint", "run": "ruff check a/"},
        ]
        with pytest.raises(AssertionError):
            _ci_step_roots(steps)

    def test_ci_roots_extraction_rejects_a_workflow_without_a_lint_step(self):
        steps = [
            {"name": "Run tests (parallel)", "run": "pytest a/ -v"},
            {"name": "Run tests (timing, serial)", "run": "pytest a/ -v -n0"},
            {"name": "Format", "run": "ruff format a/"},
        ]
        with pytest.raises(AssertionError):
            _ci_step_roots(steps)

    def test_ci_roots_extraction_rejects_a_workflow_with_two_lint_steps(self):
        steps = [
            {"name": "Run tests (parallel)", "run": "pytest a/ -v"},
            {"name": "Run tests (timing, serial)", "run": "pytest a/ -v -n0"},
            {"name": "Lint", "run": "ruff check a/"},
            {"name": "Lint again", "run": "ruff check b/"},
        ]
        with pytest.raises(AssertionError):
            _ci_step_roots(steps)

    def test_leading_positional_roots_rejects_a_command_with_a_different_prefix(self):
        with pytest.raises(AssertionError):
            _leading_positional_roots("ruff format a/", _CI_LINT_COMMAND)

    def test_every_directory_target_exists_on_disk(self):
        directory_targets = [
            t for t in self._all_targets()
            if "*" not in t and t not in _FILE_TARGETS
        ]
        assert directory_targets, "expected at least one plain directory target"
        for target in directory_targets:
            assert (_REPO_ROOT / target).is_dir(), f"{target} does not exist as a directory"

    def test_every_file_target_exists_on_disk(self):
        """The CROSS_DOMAIN_EXCEPTIONS/DOMAIN_RULES targets that name a file
        rather than a domain directory -- excluded from the directory check above,
        checked as files here instead."""
        for target in _FILE_TARGETS:
            assert (_REPO_ROOT / target).is_file(), f"{target} does not exist as a file"

    def test_every_glob_target_matches_at_least_one_file_on_disk(self):
        glob_targets = [t for t in self._all_targets() if "*" in t]
        assert glob_targets, "expected at least one glob-pattern target"
        for target in glob_targets:
            assert list(_REPO_ROOT.glob(target)), f"{target} matched no files on disk"

    def test_review_bench_directory_constants_exist_on_disk(self):
        for constant in (
            _mod.REVIEW_BENCH_DIR, _mod.REVIEW_BENCH_FIXTURES_DIR, _mod.REPLAY_BENCH_DIR,
            _mod.MAIN_SESSION_RULE_ADHERENCE_FIXTURES_DIR, _mod.DISPATCH_PROJECT_FIXTURE_DIR, _mod.TEMP_PROJECT_FIXTURE_DIR,
        ):
            assert (_REPO_ROOT / constant).is_dir(), f"{constant} does not exist as a directory"

    def test_root_scripts_dir_constant_exists_on_disk(self):
        assert (_REPO_ROOT / _mod.ROOT_SCRIPTS_DIR).is_dir(), f"{_mod.ROOT_SCRIPTS_DIR} does not exist as a directory"

    def test_every_global_trigger_path_exists_on_disk(self):
        for path in _mod.GLOBAL_TRIGGER_PATHS:
            assert (_REPO_ROOT / path).is_file(), f"{path} does not exist as a file"

    def test_every_exact_match_literal_path_constant_exists_on_disk(self):
        for constant in _EXACT_MATCH_LITERAL_PATH_CONSTANTS:
            assert (_REPO_ROOT / constant).is_file(), f"{constant} does not exist as a file"

    def test_every_real_top_level_claude_dir_is_mapped(self):
        """Existing tests above validate declared table entries -- that a
        target exists, that a glob matches something. None of them validate
        completeness against the real tree: a new top-level directory under
        claude/.claude/ could sit unmapped indefinitely with no test catching
        it. Catches only an unnamed directory, not a misregistered one --
        MAPPED_TOP_LEVEL_DIRS membership is not cross-checked against any
        real DOMAIN_RULES/CROSS_DOMAIN_EXCEPTIONS predicate."""
        claude_claude_dir = _REPO_ROOT / "claude" / ".claude"
        real_dirs = {
            d.name for d in claude_claude_dir.iterdir()
            if d.is_dir() and d.name != _mod.WORKTREES_DIR_NAME  # gitignored, not a tracked domain
        }
        unmapped = real_dirs - _mod.MAPPED_TOP_LEVEL_DIRS
        assert not unmapped, (
            f"claude/.claude/{sorted(unmapped)} exist on disk but are not named in "
            "MAPPED_TOP_LEVEL_DIRS -- audit whether any test reads into this "
            "directory by path or subprocess and add the corresponding table entry"
        )

    def test_every_mapped_top_level_dir_exists_on_disk(self):
        """Reverse of test_every_real_top_level_claude_dir_is_mapped
        above: that test catches a missing entry, this one catches a stale
        extra one. SKILLS_DIR is the motivating case -- it now points outside
        claude/.claude/, but a constant of that name could still linger in
        the set."""
        claude_claude_dir = _REPO_ROOT / "claude" / ".claude"
        for name in _mod.MAPPED_TOP_LEVEL_DIRS:
            assert (claude_claude_dir / name).is_dir(), (
                f"claude/.claude/{name} is named in MAPPED_TOP_LEVEL_DIRS but "
                "does not exist as a directory -- drop the stale entry"
            )

    def test_every_real_root_claude_dir_is_mapped(self):
        """Mirrors test_every_real_top_level_claude_dir_is_mapped
        for the separate root .claude/ tree, where PLANS_DIR, ROOT_RULES_DIR,
        and ROOT_SKILLS_DIR reference subdirectories by path. No
        DELIBERATELY_UNMAPPED-style counterpart is needed here: every real
        subdirectory of root .claude/ has a selectable pytest target."""
        root_claude_dir = _REPO_ROOT / ".claude"
        real_dirs = {
            d.name for d in root_claude_dir.iterdir()
            if d.is_dir() and d.name != _mod.WORKTREES_DIR_NAME  # gitignored, not a tracked domain
        }
        unmapped = real_dirs - _mod.MAPPED_ROOT_CLAUDE_DIRS
        assert not unmapped, (
            f".claude/{sorted(unmapped)} exist on disk but are not named in "
            "MAPPED_ROOT_CLAUDE_DIRS -- audit whether any test reads into "
            "this directory by path or subprocess and add the corresponding "
            "table entry"
        )

    def test_lovable_cloud_is_the_only_plugin_with_a_tests_directory(self):
        """_is_plugin_hooks_change/_is_plugin_skills_change/_is_plugin_agents_change
        route every plugin's hooks/skills/agents changes to
        HOOKS_TESTS_DIR/SKILLS_TESTS_DIR, never to a plugin's own tests/
        directory -- safe only because lovable-cloud is the only plugin
        with one today."""
        plugins_with_tests_dir = sorted(
            path.parent.name for path in (_REPO_ROOT / _mod.PLUGINS_DIR).glob("*/tests")
        )
        assert plugins_with_tests_dir == ["lovable-cloud"], (
            f"plugins with their own tests/ directory: {plugins_with_tests_dir}. "
            "A second plugin gaining a tests/ directory means the "
            "plugin-generic hooks/skills/agents rules in select-tests.py now "
            "under-select for it -- audit DOMAIN_RULES/CROSS_DOMAIN_EXCEPTIONS "
            "and give that plugin its own LOVABLE_CLOUD_TESTS_DIR-shaped "
            "domain rule."
        )


# CI's serial step runs saturates_cpu tests, so this suffix is the one intended difference between select-tests.py's
# serial pass and tests.yml.
_SERIAL_PASS_CPU_EXCLUSION_SUFFIX = f" and not {SATURATES_CPU_MARKER}"


def _tokens_contain_run(tokens: list[str], run: tuple[str, ...]) -> bool:
    return any(tuple(tokens[start:start + len(run)]) == run for start in range(len(tokens) - len(run) + 1))


def _pass_option_mismatches(pytest_steps: list[dict], planned_passes: tuple[PytestPass, ...]) -> list[str]:
    """Every way the passes' added options fail to map one-to-one onto the CI pytest steps."""
    mismatches: list[str] = []
    step_tokens = [shlex.split(step["run"]) for step in pytest_steps]
    matched_steps: list[list[int]] = []
    for planned_pass in planned_passes:
        options = list(planned_pass.added_options)
        if planned_pass.name == SERIAL_PASS:
            if not options[1].endswith(_SERIAL_PASS_CPU_EXCLUSION_SUFFIX):
                mismatches.append(f"{planned_pass.name} pass -m {options[1]!r} lacks {_SERIAL_PASS_CPU_EXCLUSION_SUFFIX!r}")
                continue
            options[1] = options[1].removesuffix(_SERIAL_PASS_CPU_EXCLUSION_SUFFIX)
        matching = [index for index, tokens in enumerate(step_tokens) if _tokens_contain_run(tokens, tuple(options))]
        matched_steps.append(matching)
        if len(matching) != 1:
            mismatches.append(f"{planned_pass.name} pass options {options} match {len(matching)} CI steps")
    for index, step in enumerate(pytest_steps):
        matching_passes = sum(index in matching for matching in matched_steps)
        if matching_passes != 1:
            mismatches.append(f"CI step {step['run']!r} matches {matching_passes} passes")
    return mismatches


class TestPassOptionsMatchCiPytestSteps:
    """select-tests.py's pass options and tests.yml's pytest steps are two copies of one split."""

    @staticmethod
    def _live_passes() -> tuple[PytestPass, ...]:
        plan = plan_passes(
            [], auto_num_workers=None, scan_selection=lambda: TimingMarkScan(("a/test_marked.py",)),
        )
        return plan.passes

    def test_passes_map_one_to_one_onto_the_ci_steps_apart_from_the_cpu_exclusion(self):
        pytest_steps = _steps_running(ci_test_slice_job()["steps"], _CI_PYTEST_COMMAND)

        mismatches = _pass_option_mismatches(pytest_steps, self._live_passes())

        assert not mismatches, (
            f"select-tests.py's pass options and tests.yml's pytest steps are two copies of one split, which change "
            f"together apart from the named {_SERIAL_PASS_CPU_EXCLUSION_SUFFIX!r} suffix: {mismatches}"
        )

    @pytest.mark.parametrize(
        ("steps", "passes", "expected_mismatch_text"),
        [
            pytest.param(
                [
                    {"run": 'pytest a/ -v -m "not timing"'},
                    {"run": "pytest a/ -v -m timing"},
                ],
                None,
                "serial pass options ['-m', 'timing', '-n0'] match 0 CI steps",
                id="serial-step-without-n0",
            ),
            pytest.param(
                [
                    {"run": 'pytest a/ -v -m "not timing and not slow"'},
                    {"run": "pytest a/ -v -m timing -n0"},
                ],
                None,
                "parallel pass options ['-m', 'not timing'] match 0 CI steps",
                id="parallel-step-with-a-different-marker-expression",
            ),
            pytest.param(
                [
                    {"run": 'pytest a/ -v -m "not timing" -m timing -n0'},
                    {"run": "pytest a/ -v"},
                ],
                None,
                "matches 2 passes",
                id="one-step-holding-both-passes-options",
            ),
            pytest.param(
                [
                    {"run": 'pytest a/ -v -m "not timing"'},
                    {"run": "pytest a/ -v -m timing -n0"},
                ],
                (
                    PytestPass(PARALLEL_PASS, ("-m", "not timing"), []),
                    PytestPass(SERIAL_PASS, ("-m", "timing and not slow", "-n0"), []),
                ),
                f"lacks {_SERIAL_PASS_CPU_EXCLUSION_SUFFIX!r}",
                id="serial-pass-with-a-different-exclusion",
            ),
        ],
    )
    def test_reports_a_mismatch_for_a_seeded_drift(self, steps, passes, expected_mismatch_text):
        planned_passes = passes if passes is not None else self._live_passes()

        mismatches = _pass_option_mismatches(steps, planned_passes)

        assert mismatches
        assert any(expected_mismatch_text in mismatch for mismatch in mismatches), mismatches


class TestComputeChangedPathsGitSmoke:
    """Exercises the real git codepath against throwaway fixture repos
    (not a local-only stand-in for merge-base(HEAD, origin/main))."""

    def test_committed_diff_against_merge_base_is_included(self, tmp_path):
        local, _bare = _make_repo_with_remote(tmp_path)
        subprocess.run(["git", "checkout", "-q", "-b", "feature"], cwd=local, check=True)
        hooks_dir = local / "claude" / ".claude" / "hooks"
        hooks_dir.mkdir(parents=True)
        (hooks_dir / "new-hook.sh").write_text("#!/usr/bin/env bash\n")
        subprocess.run(["git", "add", "claude/.claude/hooks/new-hook.sh"], cwd=local, check=True)
        subprocess.run(["git", "commit", "-q", "-m", "add hook"], cwd=local, check=True)

        changed = _mod.compute_changed_paths(local)

        assert "claude/.claude/hooks/new-hook.sh" in changed

    def test_modified_tracked_file_is_included(self, tmp_path):
        """An uncommitted modification to an already-tracked, already-pushed
        file must appear in the changed-set. This exercises `git diff
        --name-only HEAD`'s tracked-modification path, the sibling case to
        `test_working_tree_dirty_file_is_included`'s untracked-file path."""
        local, _bare = _make_repo_with_remote(tmp_path)
        hooks_dir = local / "claude" / ".claude" / "hooks"
        hooks_dir.mkdir(parents=True)
        tracked_file = hooks_dir / "existing-hook.sh"
        tracked_file.write_text("#!/usr/bin/env bash\necho original\n")
        subprocess.run(["git", "add", "claude/.claude/hooks/existing-hook.sh"], cwd=local, check=True)
        subprocess.run(["git", "commit", "-q", "-m", "add hook"], cwd=local, check=True)
        subprocess.run(["git", "push", "-q", "origin", "main"], cwd=local, check=True)

        tracked_file.write_text("#!/usr/bin/env bash\necho modified\n")

        changed = _mod.compute_changed_paths(local)

        assert "claude/.claude/hooks/existing-hook.sh" in changed

    def test_working_tree_dirty_file_is_included(self, tmp_path):
        """An uncommitted (here: untracked) file must show up in the
        computed changed-set even with no committed divergence from
        origin/main at all -- this is the half that makes the tool useful
        pre-commit."""
        local, _bare = _make_repo_with_remote(tmp_path)
        scripts_dir = local / "claude" / ".claude" / "scripts"
        scripts_dir.mkdir(parents=True)
        (scripts_dir / "new-script.py").write_text("")

        changed = _mod.compute_changed_paths(local)

        assert "claude/.claude/scripts/new-script.py" in changed

    def test_non_ascii_path_falls_open_to_full_suite(self, tmp_path):
        """git's default core.quotePath=true escapes non-ASCII bytes in
        --name-only output, so a non-ASCII changed path never string-matches
        a domain predicate and falls open to the full suite."""
        local, _bare = _make_repo_with_remote(tmp_path)
        # Pinned explicitly, matching _init_repo's explicit initial-branch
        # pin, so this depends on core.quotePath's default rather than
        # the executing machine's ambient git config.
        subprocess.run(["git", "config", "core.quotePath", "true"], cwd=local, check=True)
        scripts_dir = local / "claude" / ".claude" / "scripts"
        scripts_dir.mkdir(parents=True)
        (scripts_dir / "café.py").write_text("")

        changed = _mod.compute_changed_paths(local)
        result = _mod.select_pytest_targets(changed)

        assert result.is_full_suite is True
        assert result.reason == "unmatched-path"

    def test_deleted_tracked_file_is_included(self, tmp_path):
        """A deleted-but-committed-then-deleted-again path must still show
        up in the computed changed-set. `git diff --name-only` reports
        deletions the same way it reports modifications."""
        local, _bare = _make_repo_with_remote(tmp_path)
        hooks_dir = local / "claude" / ".claude" / "hooks"
        hooks_dir.mkdir(parents=True)
        tracked_file = hooks_dir / "removed-hook.sh"
        tracked_file.write_text("#!/usr/bin/env bash\n")
        subprocess.run(["git", "add", "claude/.claude/hooks/removed-hook.sh"], cwd=local, check=True)
        subprocess.run(["git", "commit", "-q", "-m", "add hook"], cwd=local, check=True)
        subprocess.run(["git", "push", "-q", "origin", "main"], cwd=local, check=True)

        tracked_file.unlink()

        changed = _mod.compute_changed_paths(local)

        assert "claude/.claude/hooks/removed-hook.sh" in changed

    def test_gitignored_trash_path_excluded_from_changed_set(self, tmp_path):
        """Regression test for the `claude-skills/skills/.trash/` .gitignore
        line: an untracked file there must not resurface in the changed-set,
        since select_pytest_targets would otherwise fall open to the full
        suite (reason="unmatched-path") on every unrelated change.

        The fixture hand-copies the production .gitignore line, so an edit
        to the real line will not fail this test.

        git honors an uncommitted, untracked .gitignore already present in
        the working tree, so the fixture file is never staged or committed.
        """
        local, _bare = _make_repo_with_remote(tmp_path)
        (local / ".gitignore").write_text("claude-skills/skills/.trash/\n")
        trash_dir = local / "claude-skills" / "skills" / ".trash"
        trash_dir.mkdir(parents=True)
        (trash_dir / "deleted-skill.md").write_text("")

        changed = _mod.compute_changed_paths(local)

        assert "claude-skills/skills/.trash/deleted-skill.md" not in changed

    def test_merge_base_lookup_failure_raises_for_caller_to_fall_open(self, tmp_path):
        """No origin remote configured at all (so origin/main can't
        resolve) plus a detached HEAD -- compute_changed_paths must raise
        rather than silently produce a bad selection or crash."""
        local = tmp_path / "detached-no-origin"
        _init_repo(local)
        _commit(local, "init")
        subprocess.run(["git", "checkout", "-q", "--detach", "HEAD"], cwd=local, check=True)

        with pytest.raises(_mod.GitDiffUnavailable):
            _mod.compute_changed_paths(local)


class _FakeCompletedProcess:
    def __init__(self, *, returncode: int = 0, stdout: str = "") -> None:
        self.returncode = returncode
        self.stdout = stdout


class TestResolveRepoRoot:
    def test_falls_back_to_cwd_when_git_rev_parse_fails(self, tmp_path):
        def fake_run(cmd, **kwargs):
            return _FakeCompletedProcess(returncode=1, stdout="")

        result = _mod.resolve_repo_root(cwd=tmp_path, run=fake_run)

        assert result == tmp_path

    def test_returns_git_rev_parse_stdout_when_it_succeeds(self, tmp_path):
        """Direct unit test of the success branch, distinct from the
        module-level _REPO_ROOT dogfood call above, which exercises the
        same branch only indirectly against a real git checkout."""
        toplevel = tmp_path / "some-repo-root"

        def fake_run(cmd, **kwargs):
            return _FakeCompletedProcess(stdout=f"{toplevel}\n")

        result = _mod.resolve_repo_root(cwd=tmp_path, run=fake_run)

        assert result == toplevel


class TestRunGitFailureModes:
    """_run_git's own exception-to-None mapping, exercised via the run= DI
    seam -- no real git subprocess involved."""

    def test_oserror_from_run_returns_none(self, tmp_path):
        def fake_run(cmd, **kwargs):
            raise OSError("git executable not found")

        result = _mod._run_git(["status"], cwd=tmp_path, run=fake_run)

        assert result is None

    def test_timeout_expired_from_run_returns_none(self, tmp_path):
        def fake_run(cmd, **kwargs):
            raise subprocess.TimeoutExpired(cmd=cmd, timeout=_mod._GIT_TIMEOUT_SECONDS)

        result = _mod._run_git(["status"], cwd=tmp_path, run=fake_run)

        assert result is None


class TestComputeChangedPathsFailureModes:
    """compute_changed_paths' GitDiffUnavailable branches for the dirty-diff
    and untracked-list calls, exercised via the run= DI seam —
    TestComputeChangedPathsGitSmoke's real-git fixtures cover only the
    merge-base-lookup failure, not these two."""

    def test_dirty_diff_failure_raises_git_diff_unavailable(self, tmp_path):
        def fake_run(cmd, **kwargs):
            if "merge-base" in cmd:
                return _FakeCompletedProcess(stdout="deadbeef\n")
            if "diff" in cmd and "HEAD" in cmd:
                return _FakeCompletedProcess(returncode=1)
            return _FakeCompletedProcess(stdout="")

        with pytest.raises(_mod.GitDiffUnavailable):
            _mod.compute_changed_paths(tmp_path, run=fake_run)

    def test_untracked_list_failure_raises_git_diff_unavailable(self, tmp_path):
        def fake_run(cmd, **kwargs):
            if "merge-base" in cmd:
                return _FakeCompletedProcess(stdout="deadbeef\n")
            if "ls-files" in cmd:
                return _FakeCompletedProcess(returncode=1)
            return _FakeCompletedProcess(stdout="")

        with pytest.raises(_mod.GitDiffUnavailable):
            _mod.compute_changed_paths(tmp_path, run=fake_run)


_MARKED_FILE_STUB = "claude/.claude/scripts/tests/test_marked.py"
_PARALLEL_PASS_OPTIONS = ["-m", "not timing"]
_SERIAL_PASS_OPTIONS = ["-m", "timing and not saturates_cpu", "-n0"]


def _patch_timing_scan(monkeypatch, *, marked_files=(_MARKED_FILE_STUB,)):
    """Replaces main()'s scan with a recording stub, so a test that uses a fake repo root does not depend on where
    marks sit in the tree. Returns the list the stub appends each call's arguments to."""
    calls = []

    def fake_scan(target_paths, caller_args, *, repo_root):
        calls.append({"target_paths": list(target_paths), "caller_args": list(caller_args), "repo_root": repo_root})
        return TimingMarkScan(tuple(marked_files))

    monkeypatch.setattr(_mod, "scan_timing_marks", fake_scan)
    return calls


class TestMainComposition:
    """main()'s selection-to-invocation wiring, with resolve_repo_root,
    compute_changed_paths, and run_pytest all monkeypatched so no real git
    diff, git rev-parse, or pytest subprocess runs."""

    def test_git_diff_unavailable_falls_back_to_full_suite(self, monkeypatch):
        fake_repo_root = Path("/fake/repo/root")

        def fake_compute_changed_paths(repo_root):
            raise _mod.GitDiffUnavailable("stub failure")

        recorded_calls = []

        def fake_run_pytest(pytest_argv, *, cwd, env):
            recorded_calls.append({"pytest_argv": pytest_argv, "cwd": cwd})
            return 0

        monkeypatch.delenv(_mod.XDIST_WORKER_ENV_VAR, raising=False)
        monkeypatch.setattr(_mod, "_cpu_budget", lambda: 8)
        monkeypatch.setattr(_mod, "resolve_repo_root", lambda *, cwd: fake_repo_root)
        monkeypatch.setattr(_mod, "compute_changed_paths", fake_compute_changed_paths)
        monkeypatch.setattr(_mod, "run_pytest", fake_run_pytest)
        _patch_timing_scan(monkeypatch)

        exit_code = _mod.main([])

        assert exit_code == 0
        # build_pytest_argv resolves its input through resolve_target_paths,
        # which always sorts its output -- FULL_SUITE_TARGETS' declared order
        # was never a contract, so the recorded argv is compared against the
        # sorted form rather than the tuple's own literal order.
        expected_targets = sorted(_mod.FULL_SUITE_TARGETS)
        assert [call["pytest_argv"] for call in recorded_calls] == [
            [*expected_targets, *_PARALLEL_PASS_OPTIONS],
            [*expected_targets, *_SERIAL_PASS_OPTIONS],
        ]
        assert [call["cwd"] for call in recorded_calls] == [fake_repo_root, fake_repo_root]

    def test_domain_selected_paths_are_passed_through_to_run_pytest(self, monkeypatch):
        fake_repo_root = Path("/fake/repo/root")
        recorded = {}
        recorded_argvs = []

        def fake_compute_changed_paths(repo_root):
            recorded["repo_root_passed_to_compute"] = repo_root
            return ["claude/.claude/scripts/mark-terminal.py"]

        def fake_run_pytest(pytest_argv, *, cwd, env):
            recorded_argvs.append(pytest_argv)
            recorded["cwd"] = cwd
            return 0

        monkeypatch.delenv(_mod.XDIST_WORKER_ENV_VAR, raising=False)
        monkeypatch.setattr(_mod, "_cpu_budget", lambda: 8)
        monkeypatch.setattr(_mod, "resolve_repo_root", lambda *, cwd: fake_repo_root)
        monkeypatch.setattr(_mod, "compute_changed_paths", fake_compute_changed_paths)
        monkeypatch.setattr(_mod, "run_pytest", fake_run_pytest)
        scan_calls = _patch_timing_scan(monkeypatch)

        exit_code = _mod.main(["-k", "foo"])

        assert exit_code == 0
        leading_targets = [
            _mod.TICKET_REFERENCE_DISCIPLINE_TEST_PATH, _mod.SCRIPTS_TESTS_DIR, _mod.CODE_FILE_SIZE_TEST_PATH,
        ]
        assert recorded_argvs == [
            [*leading_targets, "-k", "foo", *_PARALLEL_PASS_OPTIONS],
            [*leading_targets, "-k", "foo", *_SERIAL_PASS_OPTIONS],
        ]
        assert scan_calls == [
            {"target_paths": leading_targets, "caller_args": ["-k", "foo"], "repo_root": fake_repo_root},
        ]
        assert recorded["repo_root_passed_to_compute"] == fake_repo_root
        assert recorded["cwd"] == fake_repo_root

    def test_empty_target_selection_skips_run_pytest_and_returns_zero(self, monkeypatch, tmp_path):
        """Asserts three things: (1) a domain-selected-but-empty target set
        (e.g. a .claude/plans/ change) short-circuits before `run_pytest`
        rather than falling through to a bare `pytest` invocation that
        recursively collects the whole repo; (2) the selection still gets
        logged exactly once on this early-return path, not just on the
        run_pytest-reaching paths TestRecordSelectionReasonCoverage already
        covers; (3) `main()` passes `size_result=None` to `record_selection`
        on this early-return path without calling `getloadavg` --
        `os.getloadavg` is stubbed to raise if called, so a regression that
        wastefully computes real sizing here fails directly rather than via
        the absence assertion below."""
        fake_repo_root = Path("/fake/repo/root")
        monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path))
        (tmp_path / "claude-config.toml").write_text("test_selection_tracking = true\n")

        def fake_run_pytest(pytest_argv, *, cwd, env):
            raise AssertionError("run_pytest must not be called for an empty target selection")

        def fake_getloadavg():
            raise AssertionError("getloadavg must not be called for an empty target selection")

        monkeypatch.setattr(_mod, "resolve_repo_root", lambda *, cwd: fake_repo_root)
        monkeypatch.setattr(
            _mod, "compute_changed_paths", lambda repo_root: [".claude/plans/some-plan.md"],
        )
        monkeypatch.setattr(_mod, "run_pytest", fake_run_pytest)
        monkeypatch.setattr(os, "getloadavg", fake_getloadavg)

        exit_code = _mod.main([])

        assert exit_code == 0
        log_lines = (tmp_path / _mod.SELECTION_LOG_FILENAME).read_text().splitlines()
        assert len(log_lines) == 1
        record = json.loads(log_lines[0])
        assert record["reason"] == "domain-selected"
        assert "worker_count" not in record
        assert "load_average" not in record

    def test_plans_dir_py_path_runs_the_size_check_instead_of_taking_the_nothing_to_run_return(self, monkeypatch):
        fake_repo_root = Path("/fake/repo/root")
        recorded = {}

        def fake_run_pytest(pytest_argv, *, cwd, env):
            recorded["pytest_argv"] = pytest_argv
            recorded["cwd"] = cwd
            return 0

        monkeypatch.setattr(_mod, "resolve_repo_root", lambda *, cwd: fake_repo_root)
        monkeypatch.setattr(
            _mod, "compute_changed_paths", lambda repo_root: [f"{_mod.PLANS_DIR}/some-plan.py"],
        )
        monkeypatch.setattr(_mod, "run_pytest", fake_run_pytest)

        exit_code = _mod.main([])

        assert exit_code == 0
        assert recorded["pytest_argv"] == [_mod.CODE_FILE_SIZE_TEST_PATH]
        assert recorded["cwd"] == fake_repo_root

    def test_empty_target_selection_with_passthrough_args_still_skips_run_pytest(
        self, monkeypatch,
    ):
        """Pins the empty-target short circuit against a future edit that
        relocates it below build_pytest_argv, which would reintroduce
        whole-repo collection specifically when passthrough args are
        non-empty."""
        fake_repo_root = Path("/fake/repo/root")

        def fake_run_pytest(pytest_argv, *, cwd, env):
            raise AssertionError("run_pytest must not be called for an empty target selection")

        monkeypatch.setattr(_mod, "resolve_repo_root", lambda *, cwd: fake_repo_root)
        monkeypatch.setattr(
            _mod, "compute_changed_paths", lambda repo_root: [".claude/plans/some-plan.md"],
        )
        monkeypatch.setattr(_mod, "run_pytest", fake_run_pytest)

        exit_code = _mod.main(["-k", "foo"])

        assert exit_code == 0

    def test_argv_none_falls_back_to_sys_argv(self, monkeypatch):
        """main()'s real entry point (`sys.exit(main())` under
        `__main__`) always calls it with argv=None; this pins that branch
        since both tests above supply an explicit argv."""
        fake_repo_root = Path("/fake/repo/root")
        recorded = {}

        monkeypatch.setattr(_mod, "resolve_repo_root", lambda *, cwd: fake_repo_root)
        monkeypatch.setattr(
            _mod, "compute_changed_paths", lambda repo_root: ["claude/.claude/scripts/mark-terminal.py"],
        )

        def fake_run_pytest(pytest_argv, *, cwd, env):
            recorded["pytest_argv"] = pytest_argv
            return 0

        monkeypatch.setattr(_mod, "run_pytest", fake_run_pytest)
        monkeypatch.setattr(sys, "argv", ["select-tests.py", "-k", "bar"])
        _patch_timing_scan(monkeypatch, marked_files=())

        exit_code = _mod.main(None)

        assert exit_code == 0
        assert recorded["pytest_argv"] == [
            _mod.TICKET_REFERENCE_DISCIPLINE_TEST_PATH, _mod.SCRIPTS_TESTS_DIR, _mod.CODE_FILE_SIZE_TEST_PATH,
            "-k", "bar",
        ]

    def test_unmatched_path_prints_offending_paths_to_stderr(self, monkeypatch, capsys):
        """stderr previously named only the reason code, never the path
        that actually triggered it."""
        fake_repo_root = Path("/fake/repo/root")

        monkeypatch.setattr(_mod, "resolve_repo_root", lambda *, cwd: fake_repo_root)
        monkeypatch.setattr(
            _mod, "compute_changed_paths", lambda repo_root: [".gitignore", "LICENSE"],
        )
        monkeypatch.setattr(_mod, "run_pytest", lambda pytest_argv, *, cwd, env: 0)

        _mod.main([])

        stderr = capsys.readouterr().err
        assert "running the full suite (unmatched-path: .gitignore, LICENSE)" in stderr

    def test_global_trigger_prints_offending_path_to_stderr(self, monkeypatch, capsys):
        fake_repo_root = Path("/fake/repo/root")

        monkeypatch.setattr(_mod, "resolve_repo_root", lambda *, cwd: fake_repo_root)
        monkeypatch.setattr(_mod, "compute_changed_paths", lambda repo_root: ["pyproject.toml"])
        monkeypatch.setattr(_mod, "run_pytest", lambda pytest_argv, *, cwd, env: 0)

        _mod.main([])

        stderr = capsys.readouterr().err
        assert "running the full suite (global-trigger: pyproject.toml)" in stderr

    @pytest.mark.parametrize(
        ("changed_paths", "expected_argv"),
        [
            pytest.param(
                ["claude/.claude/hooks/__init__.py"],
                # TICKET_REFERENCE_DISCIPLINE_TEST_PATH is also matched, but
                # it lives inside HOOKS_TESTS_DIR and is dropped by the
                # containment filter -- see the assertion below. CLAUDE_TESTS_DIR
                # is a sibling directory, not contained by anything else
                # selected here, so it survives that filter, contributed by
                # _is_test_tree_packaging_change's __init__.py leg. This path is also a
                # HOOKS_TESTS_MODULES_IMPORTED_BY_SCRIPTS_TESTS member, so
                # SCRIPTS_TESTS_IMPORTING_HOOKS_TESTS_MODULES's files also
                # survive: they sit under SCRIPTS_TESTS_DIR, which nothing
                # else here selects.
                # This case also pins supplement-before-resolve ordering: the size check
                # sits inside CLAUDE_TESTS_DIR, so supplementing after resolve_target_paths
                # would leave both in argv and pytest would collect nothing from the directory.
                sorted([
                    _mod.HOOKS_TESTS_DIR,
                    *_mod._expand_target(_mod.TRANSCRIPT_ANALYSIS_TEST_GLOB, repo_root=_REPO_ROOT),
                    _mod.TRANSCRIPT_DENIALS_TEST_PATH,
                    _mod.CLAUDE_TESTS_DIR,
                    *_mod.SCRIPTS_TESTS_IMPORTING_HOOKS_TESTS_MODULES,
                ]),
                id="file-inside-directory",
            ),
            pytest.param(
                [_mod.CODE_REVIEW_SKILL_MD],
                # CODE_REVIEW_SKILL_MD also selects HOOKS_TESTS_DIR: it's a
                # member of SKILL_FILES_READ_BY_HOOK_TESTS as well as its own
                # standalone SCRIPTS_TESTS_DIR row. The glob's expansions are
                # absorbed into SCRIPTS_TESTS_DIR either way.
                sorted([_mod.SKILLS_TESTS_DIR, _mod.HOOKS_TESTS_DIR, _mod.SCRIPTS_TESTS_DIR]),
                id="directory-absorbs-globs-expansions",
            ),
        ],
    )
    def test_stderr_scope_matches_recorded_pytest_argv_across_containment_collisions(
        self, monkeypatch, capsys, changed_paths, expected_argv,
    ):
        """The printed scope line must match the pytest argv actually run,
        so a containment collision cannot go under-collected while
        stderr claims the wider (unresolved) scope.
        resolve_repo_root is monkeypatched to the real _REPO_ROOT, not a
        fake one, because the first case's selection includes a glob
        target that must really expand."""
        recorded_argvs = []

        def fake_run_pytest(pytest_argv, *, cwd, env):
            recorded_argvs.append(pytest_argv)
            return 0

        monkeypatch.delenv(_mod.XDIST_WORKER_ENV_VAR, raising=False)
        monkeypatch.setattr(_mod, "_cpu_budget", lambda: 8)
        monkeypatch.setattr(_mod, "resolve_repo_root", lambda *, cwd: _REPO_ROOT)
        monkeypatch.setattr(_mod, "compute_changed_paths", lambda repo_root: changed_paths)
        monkeypatch.setattr(_mod, "run_pytest", fake_run_pytest)
        _patch_timing_scan(monkeypatch)

        exit_code = _mod.main([])

        assert exit_code == 0
        assert recorded_argvs == [
            [*expected_argv, *_PARALLEL_PASS_OPTIONS],
            [*expected_argv, *_SERIAL_PASS_OPTIONS],
        ]
        for recorded_argv in recorded_argvs:
            assert _mod.TICKET_REFERENCE_DISCIPLINE_TEST_PATH not in recorded_argv
        stderr = capsys.readouterr().err
        assert f"select-tests: running {', '.join(expected_argv)}" in stderr


class TestPassSummary:
    def test_two_passes_report_each_exit_code_and_duration_and_the_merged_code(self):
        summary = _mod._pass_summary(
            [ExitCode.TESTS_FAILED, ExitCode.INTERNAL_ERROR], [12.34, 5.0], ExitCode.TESTS_FAILED,
        )

        assert summary == "select-tests: parallel pass exited 1 in 12.3s, serial pass exited 3 in 5.0s; exiting 1"

    def test_a_skipped_serial_pass_is_named_and_a_signal_death_keeps_its_negative_code(self):
        summary = _mod._pass_summary([-signal.SIGKILL], [0.04], -signal.SIGKILL)

        assert summary == "select-tests: parallel pass exited -9 in 0.0s; serial pass skipped; exiting -9"


class TestMainPassPlanning:
    """main()'s split into a parallel and a serial pytest pass, with run_pytest faked so each test controls the pass
    exit codes."""

    CHANGED_PATH = "claude/.claude/scripts/mark-terminal.py"
    TARGETS = [_mod.TICKET_REFERENCE_DISCIPLINE_TEST_PATH, _mod.SCRIPTS_TESTS_DIR, _mod.CODE_FILE_SIZE_TEST_PATH]

    def _stub_main(self, monkeypatch, results, *, repo_root=Path("/fake/repo/root")):
        """Fakes the repo root and the changed paths, and has run_pytest return each of results in order, or raise
        one that is an exception. Returns the argvs run_pytest received."""
        argvs: list[list[str]] = []
        remaining = list(results)

        def fake_run_pytest(pytest_argv, *, cwd, env):
            argvs.append(pytest_argv)
            result = remaining.pop(0)
            if isinstance(result, BaseException):
                raise result
            return result

        monkeypatch.delenv(_mod.XDIST_WORKER_ENV_VAR, raising=False)
        # Sizes workers from a fixed CPU budget, so a one-CPU host does not collapse these runs to one pass.
        monkeypatch.setattr(_mod, "_cpu_budget", lambda: 8)
        monkeypatch.setattr(_mod, "resolve_repo_root", lambda *, cwd: repo_root)
        monkeypatch.setattr(_mod, "compute_changed_paths", lambda root: [self.CHANGED_PATH])
        monkeypatch.setattr(_mod, "run_pytest", fake_run_pytest)
        return argvs

    def test_first_failing_pass_in_run_order_decides_the_exit_code_and_both_headers_print(
        self, monkeypatch, capsys,
    ):
        self._stub_main(monkeypatch, [ExitCode.TESTS_FAILED, ExitCode.INTERNAL_ERROR])
        _patch_timing_scan(monkeypatch)

        exit_code = _mod.main([])

        stderr = capsys.readouterr().err
        assert exit_code == ExitCode.TESTS_FAILED
        assert "select-tests: parallel pass: -m 'not timing'\n" in stderr
        assert "select-tests: serial pass: -m 'timing and not saturates_cpu' -n0\n" in stderr
        assert "select-tests: parallel pass exited 1 in " in stderr
        assert ", serial pass exited 3 in " in stderr
        assert "s; exiting 1" in stderr

    def test_pass_that_collected_no_tests_defers_to_the_other_pass(self, monkeypatch):
        argvs = self._stub_main(monkeypatch, [ExitCode.NO_TESTS_COLLECTED, ExitCode.OK])
        _patch_timing_scan(monkeypatch)

        exit_code = _mod.main([])

        assert exit_code == ExitCode.OK
        assert len(argvs) == 2

    @pytest.mark.parametrize(
        "parallel_exit_code",
        [
            pytest.param(ExitCode.INTERNAL_ERROR, id="internal-error"),
            pytest.param(ExitCode.USAGE_ERROR, id="usage-error"),
            pytest.param(-signal.SIGKILL, id="killed-by-signal"),
        ],
    )
    def test_serial_pass_is_skipped_after_a_pytest_error_or_a_kill(self, monkeypatch, parallel_exit_code):
        argvs = self._stub_main(monkeypatch, [parallel_exit_code])
        _patch_timing_scan(monkeypatch)

        exit_code = _mod.main([])

        assert len(argvs) == 1
        assert exit_code == parallel_exit_code

    def test_interrupt_in_the_parallel_pass_propagates_before_the_serial_pass_and_the_summary(
        self, monkeypatch, capsys,
    ):
        argvs = self._stub_main(monkeypatch, [KeyboardInterrupt()])
        _patch_timing_scan(monkeypatch)

        with pytest.raises(KeyboardInterrupt):
            _mod.main([])

        assert len(argvs) == 1
        assert "pass exited" not in capsys.readouterr().err

    @pytest.mark.parametrize(
        ("caller_args", "worker_env", "marked_files", "reason", "scan_calls"),
        [
            pytest.param(
                ["-n", "0", "-k", "foo"], None, (_MARKED_FILE_STUB,),
                "the caller's -n starts one or fewer workers", 0, id="caller-n-zero",
            ),
            pytest.param(
                ["-n", "1", "-k", "foo"], None, (_MARKED_FILE_STUB,),
                "the caller's -n starts one or fewer workers", 0, id="caller-n-one",
            ),
            pytest.param(
                ["-k", "foo"], "0", (_MARKED_FILE_STUB,),
                "PYTEST_XDIST_AUTO_NUM_WORKERS sets one or fewer workers", 0, id="environment-workers-zero",
            ),
            pytest.param(
                ["-k", "foo"], "1", (_MARKED_FILE_STUB,),
                "PYTEST_XDIST_AUTO_NUM_WORKERS sets one or fewer workers", 0, id="environment-workers-one",
            ),
            pytest.param(
                ["@args.txt"], None, (_MARKED_FILE_STUB,),
                "a caller argument starts with @", 0, id="argument-file",
            ),
            pytest.param(
                ["--", "some/path.py"], None, (_MARKED_FILE_STUB,),
                "a caller argument is --", 0, id="bare-double-dash",
            ),
            pytest.param(
                ["-k", "foo"], None, (),
                "no selected file contains mark.timing", 1, id="no-marked-file",
            ),
        ],
    )
    def test_unsplit_run_makes_one_call_with_the_callers_arguments_verbatim(
        self, monkeypatch, capsys, caller_args, worker_env, marked_files, reason, scan_calls,
    ):
        argvs = self._stub_main(monkeypatch, [ExitCode.OK])
        if worker_env is not None:
            monkeypatch.setenv(_mod.XDIST_WORKER_ENV_VAR, worker_env)
        recorded_scans = _patch_timing_scan(monkeypatch, marked_files=marked_files)

        exit_code = _mod.main(caller_args)

        stderr = capsys.readouterr().err
        assert exit_code == ExitCode.OK
        assert argvs == [[*self.TARGETS, *caller_args]]
        assert len(recorded_scans) == scan_calls
        assert f"select-tests: one pass, not split: {reason}\n" in stderr
        assert "pass exited" not in stderr

    def test_a_one_cpu_budget_runs_one_unsplit_pass_without_reading_any_file(self, monkeypatch, capsys):
        argvs = self._stub_main(monkeypatch, [ExitCode.OK])
        monkeypatch.setattr(_mod, "_cpu_budget", lambda: 1)
        monkeypatch.setattr(os, "getloadavg", lambda: (0.0, 0.0, 0.0))
        recorded_scans = _patch_timing_scan(monkeypatch)

        exit_code = _mod.main([])

        stderr = capsys.readouterr().err
        assert exit_code == ExitCode.OK
        assert argvs == [self.TARGETS]
        assert recorded_scans == []
        assert "select-tests: one pass, not split: PYTEST_XDIST_AUTO_NUM_WORKERS sets one or fewer workers\n" in stderr

    def test_scan_over_a_real_tree_gives_both_passes_the_whole_selection_with_no_ignore_option(
        self, monkeypatch, tmp_path,
    ):
        tests_dir = tmp_path / _mod.SCRIPTS_TESTS_DIR
        tests_dir.mkdir(parents=True)
        (tests_dir / "test_marked.py").write_text("import pytest\n\n@pytest.mark.timing\ndef test_a(): pass\n")
        (tests_dir / "test_plain.py").write_text("def test_b(): pass\n")
        argvs = self._stub_main(monkeypatch, [ExitCode.OK, ExitCode.OK], repo_root=tmp_path)

        exit_code = _mod.main([])

        assert exit_code == ExitCode.OK
        assert argvs == [
            [*self.TARGETS, *_PARALLEL_PASS_OPTIONS],
            [*self.TARGETS, *_SERIAL_PASS_OPTIONS],
        ]

    def test_scan_over_a_real_tree_with_no_marked_file_runs_one_unsplit_pass(
        self, monkeypatch, capsys, tmp_path,
    ):
        tests_dir = tmp_path / _mod.SCRIPTS_TESTS_DIR
        tests_dir.mkdir(parents=True)
        (tests_dir / "test_plain.py").write_text("def test_b(): pass\n")
        argvs = self._stub_main(monkeypatch, [ExitCode.OK], repo_root=tmp_path)

        exit_code = _mod.main([])

        assert exit_code == ExitCode.OK
        assert argvs == [self.TARGETS]
        assert "select-tests: one pass, not split: no selected file contains mark.timing\n" in capsys.readouterr().err


class TestMainWorkerSizingStderr:
    """main()'s three worker-sizing stderr branches (already-set / computed /
    unreadable), each pinned against the other two so a copy-paste bug that
    prints one branch's message from another branch's code path fails a test
    rather than passing silently. os.getloadavg is monkeypatched directly
    since main() looks it up fresh at call time and passes it to
    pytest_subprocess_env explicitly, so the monkeypatch reaches the real
    code path."""

    def _stub_common(self, monkeypatch):
        fake_repo_root = Path("/fake/repo/root")
        monkeypatch.setattr(_mod, "resolve_repo_root", lambda *, cwd: fake_repo_root)
        monkeypatch.setattr(
            _mod, "compute_changed_paths", lambda repo_root: ["claude/.claude/scripts/mark-terminal.py"],
        )
        monkeypatch.setattr(_mod, "run_pytest", lambda pytest_argv, *, cwd, env: 0)

    def test_computed_worker_count_names_the_count_and_load_average(self, monkeypatch, capsys):
        self._stub_common(monkeypatch)
        monkeypatch.delenv(_mod.XDIST_WORKER_ENV_VAR, raising=False)
        monkeypatch.setattr(_mod, "_cpu_budget", lambda: 8)
        monkeypatch.setattr(os, "getloadavg", lambda: (2.0, 1.0, 0.5))

        _mod.main(["-k", "foo"])

        stderr = capsys.readouterr().err
        # cpu_budget=8, load=2.0 -> round(8-2.0)=6, min(8,6)=6, floor min(2,8)=2, max(2,6)=6
        assert "select-tests: PYTEST_XDIST_AUTO_NUM_WORKERS=6 (1-minute load average 2.0)" in stderr
        assert "already set to" not in stderr
        assert "could not read" not in stderr

    def test_full_suite_selection_still_prints_computed_worker_sizing_stderr(self, monkeypatch, capsys):
        """Every other test in this class takes the domain-selected branch
        via _stub_common; this pins that the full-suite branch (is_full_suite
        True, will_run_pytest True via that disjunct rather than target_paths
        truthiness) still runs worker sizing and prints both stderr lines in
        the order main() emits them, not just one or the other."""
        fake_repo_root = Path("/fake/repo/root")
        monkeypatch.setattr(_mod, "resolve_repo_root", lambda *, cwd: fake_repo_root)

        def fake_compute_changed_paths(repo_root):
            raise _mod.GitDiffUnavailable("stub failure")

        monkeypatch.setattr(_mod, "compute_changed_paths", fake_compute_changed_paths)
        monkeypatch.setattr(_mod, "run_pytest", lambda pytest_argv, *, cwd, env: 0)
        monkeypatch.delenv(_mod.XDIST_WORKER_ENV_VAR, raising=False)
        monkeypatch.setattr(_mod, "_cpu_budget", lambda: 8)
        monkeypatch.setattr(os, "getloadavg", lambda: (2.0, 1.0, 0.5))

        _mod.main([])

        stderr = capsys.readouterr().err
        full_suite_line = "select-tests: running the full suite (git-unavailable)"
        sizing_line = "select-tests: PYTEST_XDIST_AUTO_NUM_WORKERS=6 (1-minute load average 2.0)"
        assert full_suite_line in stderr
        assert sizing_line in stderr
        assert stderr.index(full_suite_line) < stderr.index(sizing_line)

    def test_already_set_value_defers_and_names_it(self, monkeypatch, capsys):
        self._stub_common(monkeypatch)
        monkeypatch.setenv(_mod.XDIST_WORKER_ENV_VAR, "3")

        def fail_getloadavg():
            raise AssertionError("getloadavg must not be called when the var is already set")

        monkeypatch.setattr(os, "getloadavg", fail_getloadavg)

        _mod.main(["-k", "foo"])

        stderr = capsys.readouterr().err
        assert "select-tests: PYTEST_XDIST_AUTO_NUM_WORKERS already set to 3; leaving it alone" in stderr
        assert "1-minute load average" not in stderr
        assert "could not read" not in stderr

    def test_load_average_unavailable_degrades_and_says_so(self, monkeypatch, capsys):
        self._stub_common(monkeypatch)
        monkeypatch.delenv(_mod.XDIST_WORKER_ENV_VAR, raising=False)

        def raising_getloadavg():
            raise OSError("no load average on this platform")

        monkeypatch.setattr(os, "getloadavg", raising_getloadavg)

        _mod.main(["-k", "foo"])

        stderr = capsys.readouterr().err
        assert (
            "select-tests: could not read the 1-minute load average; "
            "leaving PYTEST_XDIST_AUTO_NUM_WORKERS unset"
        ) in stderr
        assert "already set to" not in stderr
        assert "PYTEST_XDIST_AUTO_NUM_WORKERS=" not in stderr

    def test_empty_string_preset_with_unreadable_load_average_degrades_and_says_so(
        self, monkeypatch, capsys,
    ):
        """Regression guard: an empty-string preset is falsy, so it must
        route to the unavailable-load-average message. An implementation
        that infers the outcome from env-dict membership instead of an
        explicit discriminator would see the still-present (empty) key on
        the OSError path and print a malformed
        'PYTEST_XDIST_AUTO_NUM_WORKERS=' line instead."""
        self._stub_common(monkeypatch)
        monkeypatch.setenv(_mod.XDIST_WORKER_ENV_VAR, "")

        def raising_getloadavg():
            raise OSError("no load average on this platform")

        monkeypatch.setattr(os, "getloadavg", raising_getloadavg)

        _mod.main(["-k", "foo"])

        stderr = capsys.readouterr().err
        assert (
            "select-tests: could not read the 1-minute load average; "
            "leaving PYTEST_XDIST_AUTO_NUM_WORKERS unset"
        ) in stderr
        assert "PYTEST_XDIST_AUTO_NUM_WORKERS=" not in stderr

    def test_computed_env_reaches_run_pytest_unchanged(self, monkeypatch, capsys):
        """Pins that main() forwards the sizing decision's own env dict into
        run_pytest's env kwarg, not a copy-paste of the unmodified
        os.environ -- the stderr message alone can't catch that regression
        since it's built from the same computed dict it's checking here."""
        self._stub_common(monkeypatch)
        monkeypatch.delenv(_mod.XDIST_WORKER_ENV_VAR, raising=False)
        monkeypatch.setattr(_mod, "_cpu_budget", lambda: 8)
        monkeypatch.setattr(os, "getloadavg", lambda: (2.0, 1.0, 0.5))
        recorded_envs = []

        def fake_run_pytest(pytest_argv, *, cwd, env):
            recorded_envs.append(env)
            return 0

        monkeypatch.setattr(_mod, "run_pytest", fake_run_pytest)
        _patch_timing_scan(monkeypatch)

        _mod.main(["-k", "foo"])

        assert len(recorded_envs) == 2
        for recorded_env in recorded_envs:
            assert recorded_env[_mod.XDIST_WORKER_ENV_VAR] == "6"
            assert recorded_env != dict(os.environ)

    def test_computed_worker_sizing_reaches_the_persisted_log_matching_stderr(
        self, monkeypatch, capsys, tmp_path,
    ):
        """Pins that main()'s single size_result reaches both the stderr line
        and record_selection's log line with the same values, rather than two
        independently-computed values that could silently diverge. Neither
        TestRecordSelection's hand-built WorkerSizingResult nor this class's
        other stderr-only tests exercise that end-to-end wiring."""
        self._stub_common(monkeypatch)
        monkeypatch.delenv(_mod.XDIST_WORKER_ENV_VAR, raising=False)
        monkeypatch.setattr(_mod, "_cpu_budget", lambda: 8)
        monkeypatch.setattr(os, "getloadavg", lambda: (2.0, 1.0, 0.5))
        monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path))
        (tmp_path / "claude-config.toml").write_text("test_selection_tracking = true\n")

        _mod.main(["-k", "foo"])

        stderr = capsys.readouterr().err
        assert "select-tests: PYTEST_XDIST_AUTO_NUM_WORKERS=6 (1-minute load average 2.0)" in stderr
        record = json.loads((tmp_path / _mod.SELECTION_LOG_FILENAME).read_text().splitlines()[0])
        assert record["worker_count"] == 6
        assert record["load_average"] == 2.0


class TestRecordSelection:
    """Tests `record_selection`'s own gating, field shape, and best-effort
    failure handling. Each case calls it directly with a hand-built
    `SelectionResult` rather than through `main()`, so it isolates one
    behavior at a time. Every test here points CLAUDE_CONFIG_DIR at
    tmp_path rather than touching the real config dir."""

    def test_nothing_written_when_key_resolves_false(self, monkeypatch, tmp_path):
        """Default resolution (no claude-config.toml at all) is the
        schema's off-by-default value -- no file must be created."""
        monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path))
        selection = _mod.SelectionResult(_mod.FULL_SUITE_TARGETS, True, "empty-diff")

        _mod.record_selection(selection, [])

        assert not (tmp_path / _mod.SELECTION_LOG_FILENAME).exists()

    def test_appends_one_line_with_all_five_documented_fields_when_enabled(
        self, monkeypatch, tmp_path,
    ):
        monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path))
        (tmp_path / "claude-config.toml").write_text("test_selection_tracking = true\n")
        selection = _mod.SelectionResult(
            _mod.FULL_SUITE_TARGETS, True, "unmatched-path", ("some/path.py",),
        )

        _mod.record_selection(selection, list(_mod.FULL_SUITE_TARGETS))

        lines = (tmp_path / _mod.SELECTION_LOG_FILENAME).read_text().splitlines()
        assert len(lines) == 1
        record = json.loads(lines[0])
        assert record["reason"] == "unmatched-path"
        assert record["is_full_suite"] is True
        assert record["triggering_paths"] == ["some/path.py"]
        assert record["target_count"] == len(_mod.FULL_SUITE_TARGETS)
        # Parses as real ISO 8601, not merely non-empty -- matches
        # .permission-prompt-log.jsonl's own logged_at field name and format.
        datetime.fromisoformat(record["logged_at"].replace("Z", "+00:00"))

    @pytest.mark.parametrize(
        ("size_result", "expect_present"),
        [
            pytest.param(None, False, id="nothing-to-run"),
            pytest.param(
                _mod.WorkerSizingResult({"PATH": "/usr/bin"}, _mod.WORKER_SIZING_ALREADY_SET),
                False, id="already-set",
            ),
            pytest.param(
                _mod.WorkerSizingResult({"PATH": "/usr/bin"}, _mod.WORKER_SIZING_UNAVAILABLE),
                False, id="unavailable",
            ),
            pytest.param(
                _mod.WorkerSizingResult(
                    {"PATH": "/usr/bin"}, _mod.WORKER_SIZING_COMPUTED, worker_count=4, load_average=1.5,
                ),
                True, id="computed",
            ),
        ],
    )
    def test_worker_sizing_fields_present_only_when_outcome_is_computed(
        self, monkeypatch, tmp_path, size_result, expect_present,
    ):
        monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path))
        (tmp_path / "claude-config.toml").write_text("test_selection_tracking = true\n")
        selection = _mod.SelectionResult(_mod.FULL_SUITE_TARGETS, True, "empty-diff")

        _mod.record_selection(selection, [], size_result)

        record = json.loads((tmp_path / _mod.SELECTION_LOG_FILENAME).read_text().splitlines()[0])
        assert ("worker_count" in record) is expect_present
        assert ("load_average" in record) is expect_present
        if expect_present:
            assert record["worker_count"] == 4
            assert record["load_average"] == 1.5

    def test_triggering_paths_truncated_flag_set_when_list_exceeds_cap(
        self, monkeypatch, tmp_path,
    ):
        monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path))
        (tmp_path / "claude-config.toml").write_text("test_selection_tracking = true\n")
        paths = tuple(f"unmatched-{i}.txt" for i in range(25))
        selection = _mod.SelectionResult(_mod.FULL_SUITE_TARGETS, True, "unmatched-path", paths)

        _mod.record_selection(selection, [])

        record = json.loads((tmp_path / _mod.SELECTION_LOG_FILENAME).read_text().splitlines()[0])
        assert record["triggering_paths"] == list(paths[:20])
        assert record["triggering_paths_truncated"] is True

    def test_triggering_paths_truncated_flag_absent_when_list_is_at_cap(
        self, monkeypatch, tmp_path,
    ):
        """Exactly 20 entries is the boundary, not the overflow case --
        the flag must not appear at all."""
        monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path))
        (tmp_path / "claude-config.toml").write_text("test_selection_tracking = true\n")
        paths = tuple(f"unmatched-{i}.txt" for i in range(20))
        selection = _mod.SelectionResult(_mod.FULL_SUITE_TARGETS, True, "unmatched-path", paths)

        _mod.record_selection(selection, [])

        record = json.loads((tmp_path / _mod.SELECTION_LOG_FILENAME).read_text().splitlines()[0])
        assert record["triggering_paths"] == list(paths)
        assert "triggering_paths_truncated" not in record

    def test_oserror_on_append_is_swallowed_with_one_stderr_warning(
        self, monkeypatch, tmp_path, capsys,
    ):
        """config_dir is monkeypatched only on select-tests.py's own
        reference. config_enabled is a separate binding of the same
        underlying function, so it still resolves normally against the
        real tmp_path -- isolating the OSError to the log-append step
        rather than the config-enabled read."""
        monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path))
        (tmp_path / "claude-config.toml").write_text("test_selection_tracking = true\n")
        not_a_directory = tmp_path / "not-a-directory"
        not_a_directory.write_text("")
        monkeypatch.setattr(_mod, "config_dir", lambda: not_a_directory)
        selection = _mod.SelectionResult(_mod.FULL_SUITE_TARGETS, True, "empty-diff")

        _mod.record_selection(selection, [])  # must not raise

        stderr_lines = [line for line in capsys.readouterr().err.splitlines() if line]
        assert len(stderr_lines) == 1
        assert "select-tests: could not record test selection" in stderr_lines[0]

    def test_valueerror_on_config_dir_call_is_swallowed_with_one_stderr_warning(
        self, monkeypatch, tmp_path, capsys,
    ):
        """config_enabled's own internal config_dir() call succeeds normally
        here, since tracking is enabled via the real tmp_path. Its
        ValueError short-circuit therefore never fires. Only select-tests.py's
        own second config_dir() call is monkeypatched to raise, exercising the
        except clause's ValueError arm rather than the already-covered
        OSError arm above."""
        monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path))
        (tmp_path / "claude-config.toml").write_text("test_selection_tracking = true\n")

        def _raise_value_error() -> Path:
            raise ValueError("stub config-dir resolution failure")

        monkeypatch.setattr(_mod, "config_dir", _raise_value_error)
        selection = _mod.SelectionResult(_mod.FULL_SUITE_TARGETS, True, "empty-diff")

        _mod.record_selection(selection, [])  # must not raise

        stderr_lines = [line for line in capsys.readouterr().err.splitlines() if line]
        assert len(stderr_lines) == 1
        assert "select-tests: could not record test selection" in stderr_lines[0]

    def test_config_dir_fully_unresolvable_returns_silently_with_no_log_and_no_stderr(
        self, monkeypatch, capsys,
    ):
        """Unlike the ValueError test above, `config_dir()` is left
        unmonkeypatched: with `CLAUDE_CONFIG_DIR` and `HOME` both unset, its
        real resolution fails and `config_enabled()` returns `None` instead
        of raising. `record_selection`'s `if not config_enabled(...):
        return` gate therefore fires silently, with nothing caught and
        nothing printed. A regression that skipped the gate would still
        reach `record_selection`'s own second `config_dir()` call for
        `log_path`, which raises the same unresolvable-environment error
        and is caught and printed. The empty-stderr assertion below is
        therefore sufficient proof the log-append step was never reached,
        with no need for a `Path.open` spy."""
        monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
        monkeypatch.delenv("HOME", raising=False)
        selection = _mod.SelectionResult(_mod.FULL_SUITE_TARGETS, True, "empty-diff")

        _mod.record_selection(selection, [])  # must not raise

        assert capsys.readouterr().err == ""

    @pytest.mark.parametrize(
        "schema_error",
        [_mod.ConfigSchemaEmptyError, _mod.ConfigSchemaRowTruncatedError],
    )
    def test_config_schema_error_from_config_enabled_is_swallowed_with_one_stderr_warning(
        self, monkeypatch, tmp_path, capsys, schema_error,
    ):
        """config_enabled() runs unconditionally, before the tracking gate
        itself is known. A torn config-keys.psv -- mid-write truncation or
        an interrupted stow-relink/git pull -- must not turn every
        select-tests.py invocation into an uncaught crash, including runs
        where test_selection_tracking was never turned on."""
        monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path))

        def _raise_schema_error(key: str) -> bool:
            raise schema_error(key)

        monkeypatch.setattr(_mod, "config_enabled", _raise_schema_error)
        selection = _mod.SelectionResult(_mod.FULL_SUITE_TARGETS, True, "empty-diff")

        _mod.record_selection(selection, [])  # must not raise

        stderr_lines = [line for line in capsys.readouterr().err.splitlines() if line]
        assert len(stderr_lines) == 1
        assert "select-tests: could not record test selection" in stderr_lines[0]

    @pytest.mark.parametrize(
        ("target_paths", "is_full_suite", "reason", "triggering_paths"),
        [
            pytest.param(_mod.FULL_SUITE_TARGETS, True, "empty-diff", (), id="empty-diff"),
            pytest.param(
                _mod.FULL_SUITE_TARGETS, True, "global-trigger", ("pyproject.toml",), id="global-trigger",
            ),
            pytest.param(
                _mod.FULL_SUITE_TARGETS, True, "unmatched-path", (".gitignore",), id="unmatched-path",
            ),
            pytest.param(
                (_mod.SCRIPTS_TESTS_DIR,), False, "domain-selected", (), id="domain-selected",
            ),
        ],
    )
    def test_reason_field_copies_selectionresult_reason_verbatim(
        self, monkeypatch, tmp_path, target_paths, is_full_suite, reason, triggering_paths,
    ):
        """TestSelectPytestTargets already covers which changed-path shapes
        produce which reason. This test instead pins that record_selection
        copies each reason through verbatim, at record_selection's own unit
        layer rather than through main()."""
        monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path))
        (tmp_path / "claude-config.toml").write_text("test_selection_tracking = true\n")
        selection = _mod.SelectionResult(target_paths, is_full_suite, reason, triggering_paths)

        _mod.record_selection(selection, list(target_paths))

        record = json.loads((tmp_path / _mod.SELECTION_LOG_FILENAME).read_text().splitlines()[0])
        assert record["reason"] == reason
        assert record["is_full_suite"] is is_full_suite

    def test_concurrent_calls_append_valid_non_interleaved_json_lines(self, monkeypatch, tmp_path):
        """N threads calling record_selection against one shared log file
        must each land as a distinct, fully-parseable JSON line -- the
        property _TRIGGERING_PATHS_LOG_CAP's own comment cites.

        Relies on the local filesystem's O_APPEND same-write atomicity,
        which network and overlay filesystem mounts don't all guarantee."""
        monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path))
        (tmp_path / "claude-config.toml").write_text("test_selection_tracking = true\n")
        n = 20

        def _record(i: int) -> None:
            selection = _mod.SelectionResult(
                _mod.FULL_SUITE_TARGETS, True, "unmatched-path", (f"concurrent-{i}.py",),
            )
            _mod.record_selection(selection, [])

        threads = [threading.Thread(target=_record, args=(i,)) for i in range(n)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        lines = (tmp_path / _mod.SELECTION_LOG_FILENAME).read_text().splitlines()
        assert len(lines) == n
        seen_paths = set()
        for line in lines:
            record = json.loads(line)  # raises if a raced write corrupted the line
            (path,) = record["triggering_paths"]
            seen_paths.add(path)
        assert seen_paths == {f"concurrent-{i}.py" for i in range(n)}

    def test_concurrent_calls_at_near_cap_payload_size_append_non_interleaved_json_lines(
        self, monkeypatch, tmp_path,
    ):
        """Second concurrency data point using near-cap-size payloads, not an
        atomicity stress test. This implementation issues one write()
        syscall per record regardless of payload size, so no realistic size
        crosses an atomicity boundary."""
        monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path))
        (tmp_path / "claude-config.toml").write_text("test_selection_tracking = true\n")
        n = 20

        def _paths_for_thread(i: int) -> tuple[str, ...]:
            return tuple(
                f"claude/.claude/scripts/tests/fixtures/near-cap-payload-thread-{i:02d}-path-{j:02d}.py"
                for j in range(_mod._TRIGGERING_PATHS_LOG_CAP)
            )

        def _record(i: int) -> None:
            selection = _mod.SelectionResult(
                _mod.FULL_SUITE_TARGETS, True, "unmatched-path", _paths_for_thread(i),
            )
            _mod.record_selection(selection, [])

        threads = [threading.Thread(target=_record, args=(i,)) for i in range(n)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        lines = (tmp_path / _mod.SELECTION_LOG_FILENAME).read_text().splitlines()
        assert len(lines) == n
        seen_paths = set()
        for line in lines:
            record = json.loads(line)  # raises if a raced write corrupted the line
            assert "triggering_paths_truncated" not in record
            seen_paths.update(record["triggering_paths"])
        expected_paths = {path for i in range(n) for path in _paths_for_thread(i)}
        assert seen_paths == expected_paths

    def test_called_before_run_pytest(self, monkeypatch):
        """An interrupted or failing pytest run must still have its
        selection recorded -- pinned via call-order tracking on a fake
        record_selection and a fake run_pytest, independent of the config
        gate itself."""
        fake_repo_root = Path("/fake/repo/root")
        call_order = []
        monkeypatch.setattr(_mod, "resolve_repo_root", lambda *, cwd: fake_repo_root)
        monkeypatch.setattr(
            _mod, "compute_changed_paths",
            lambda repo_root: ["claude/.claude/scripts/mark-terminal.py"],
        )
        monkeypatch.setattr(
            _mod, "record_selection",
            lambda selection, resolved_targets, size_result: call_order.append("record_selection"),
        )

        def fake_run_pytest(pytest_argv, *, cwd, env):
            call_order.append("run_pytest")
            return 0

        monkeypatch.delenv(_mod.XDIST_WORKER_ENV_VAR, raising=False)
        monkeypatch.setattr(_mod, "_cpu_budget", lambda: 8)
        monkeypatch.setattr(_mod, "run_pytest", fake_run_pytest)
        _patch_timing_scan(monkeypatch)

        _mod.main([])

        assert call_order == ["record_selection", "run_pytest", "run_pytest"]


class TestRecordSelectionReasonCoverage:
    """git-unavailable is the one reason main()'s except GitDiffUnavailable
    branch constructs directly, not select_pytest_targets itself. It is the
    outcome easiest to leave untested by accident. The other four reasons --
    empty-diff, global-trigger, unmatched-path, domain-selected -- are
    unit-tested directly against record_selection in TestRecordSelection,
    since select_pytest_targets already covers which changed-path shapes
    produce them (see TestSelectPytestTargets)."""

    def _enable_tracking(self, monkeypatch, tmp_path):
        monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path))
        (tmp_path / "claude-config.toml").write_text("test_selection_tracking = true\n")

    def test_git_unavailable_reason_is_recorded(self, monkeypatch, tmp_path):
        self._enable_tracking(monkeypatch, tmp_path)
        fake_repo_root = Path("/fake/repo/root")

        def fake_compute_changed_paths(repo_root):
            raise _mod.GitDiffUnavailable("stub failure")

        monkeypatch.setattr(_mod, "resolve_repo_root", lambda *, cwd: fake_repo_root)
        monkeypatch.setattr(_mod, "compute_changed_paths", fake_compute_changed_paths)
        monkeypatch.setattr(_mod, "run_pytest", lambda pytest_argv, *, cwd, env: 0)

        _mod.main([])

        log_lines = (tmp_path / _mod.SELECTION_LOG_FILENAME).read_text().splitlines()
        assert len(log_lines) == 1
        assert json.loads(log_lines[0])["reason"] == "git-unavailable"
