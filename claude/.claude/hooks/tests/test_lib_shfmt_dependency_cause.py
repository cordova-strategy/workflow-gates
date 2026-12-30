"""Unit tests for _lib.sh's shared shfmt check: _lib_shell_parse_probe and _lib_shfmt_dependency_cause.

Both run by sourcing _lib.sh.
Each cause text is spelled out in _shell_parse_expectations.py and not read from _lib.sh.
A case that runs real shfmt skips locally when shfmt is not installed and fails under GITHUB_ACTIONS.
"""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest
from helpers import (
    HOOKS_DIR,
    REPO_ROOT,
    assert_cap_engaged,
    build_path_without,
    production_shfmt_argv,
    scaled_shim_sleep,
    skip_without_timeout_binary,
    write_scaled_timeout_shim,
)

from ._lib_sh_helpers import _LIB_SH, run_bash_after_sourcing
from ._shell_parse_expectations import (
    CAP_KILL_STATUSES,
    CLEAN_COMMAND_TREE,
    CLEAN_COMMAND_TREE_WORDS,
    INVALID_BASH_CLAUSE,
    NO_PYTHON3_OR_AWK_CLAUSE,
    NO_SHFMT_CLAUSE,
    NOT_LINKED_CLAUSE,
    PARSE_STEP_FAILED_CLAUSE,
    PROBE_MISMATCH_CLAUSE,
    SHFMT_NEWER_VERSION,
    SHFMT_OLDER_VERSION,
    SHFMT_REQUIRED_VERSION,
    STDERR_MARKER,
    TREE_WITH_AN_UNKNOWN_TYPE,
    UNRECOGNIZED_TREE_CLAUSE,
    cap_kill_clause,
    copy_lib_without_module,
    lib_text,
    path_with_stub_shfmt,
    path_without_python3,
    path_without_shfmt,
    probe_command,
    tree_real_shfmt_prints_for,
    wrong_shfmt_version_clause,
)
from ._shell_syntax_tree_runners import COMMAND_HOLDING_TYPES, MODULE_PATH, iter_objects, shell_syntax_tree
from .test_shell_dialect import _read_text, _shipped_shell_files

# The statuses the probe and the check return, spelled out here and not read from _lib.sh.
_NO_SHFMT_STATUS = 6
_SHFMT_FAULT_STATUS = 8
_UNRECOGNIZED_TREE_STATUS = 5
_PROBE_MISMATCH_STATUS = 9
_WRONG_VERSION_STATUS = 10
_NO_PYTHON3_STATUS = 127
_MODULE_NOT_LINKED_STATUS = 2

# Every cause text a status class can print, so a case can show a line holds the text for its own status and no other.
_PROBE_CLAUSES = {
    _NO_SHFMT_STATUS: NO_SHFMT_CLAUSE,
    _SHFMT_FAULT_STATUS: PARSE_STEP_FAILED_CLAUSE,
    _UNRECOGNIZED_TREE_STATUS: UNRECOGNIZED_TREE_CLAUSE,
    _PROBE_MISMATCH_STATUS: PROBE_MISMATCH_CLAUSE,
    _NO_PYTHON3_STATUS: NO_PYTHON3_OR_AWK_CLAUSE,
    _MODULE_NOT_LINKED_STATUS: NOT_LINKED_CLAUSE,
}


def _run_lib(
    tmp_path: Path, script: str, *args: str, path: str | None = None, lib_path: Path = _LIB_SH
) -> subprocess.CompletedProcess[str]:
    """Source `lib_path`, then run `script` with `args` as its positional parameters, under PATH `path`."""
    return run_bash_after_sourcing(
        lib_path,
        script,
        *args,
        env={"PATH": os.environ["PATH"] if path is None else path, "HOME": str(tmp_path)},
    )


def _run_cause(
    tmp_path: Path, path: str | None = None, *, caps: tuple[int, int] = (5, 2), lib_path: Path = _LIB_SH
) -> subprocess.CompletedProcess[str]:
    """Run `_lib_shfmt_dependency_cause` with the caps, exiting with its status."""
    return _run_lib(
        tmp_path,
        '_lib_shfmt_dependency_cause "$@"',
        *(str(cap) for cap in caps),
        path=path,
        lib_path=lib_path,
    )


def _only_this_clause_is_in(output: str, status: int) -> None:
    """Assert `output` is the one line holding the clause for `status` and no other status's clause."""
    assert output == f"{_PROBE_CLAUSES[status]}\n", output
    for other_status, other_clause in _PROBE_CLAUSES.items():
        if other_status != status:
            assert other_clause not in output, (status, other_status, output)


# --- The probe against real shfmt ---------------------------------------------------


@pytest.mark.usefixtures("real_shfmt")
class TestTheProbeAgainstRealShfmt:
    def test_the_probe_matches_its_expected_words_and_the_check_prints_nothing(self, tmp_path: Path) -> None:
        probe = _run_lib(tmp_path, "_lib_shell_parse_probe 5")
        cause = _run_cause(tmp_path)

        assert (probe.returncode, probe.stdout, probe.stderr) == (0, "", ""), probe.stderr
        assert (cause.returncode, cause.stdout) == (0, ""), cause.stderr

    def test_the_probe_holds_every_command_holding_type_every_binary_operator_an_array_and_a_for_list(
        self, tmp_path: Path
    ) -> None:
        """A trimmed probe fails here, and so does a type or operator added to a set the probe lacks."""
        tree = json.loads(tree_real_shfmt_prints_for(probe_command(tmp_path)))
        objects = list(iter_objects(tree))
        types = {node["Type"] for node in objects if "Type" in node}
        operators = {node["Op"] for node in objects if node.get("Type") == "BinaryCmd"}

        assert types >= COMMAND_HOLDING_TYPES, sorted(COMMAND_HOLDING_TYPES - types)
        assert operators >= shell_syntax_tree.KNOWN_BINARY_OPERATORS, sorted(
            shell_syntax_tree.KNOWN_BINARY_OPERATORS - operators
        )

    def test_the_expected_words_hold_the_array_element_and_the_for_list_item(self, tmp_path: Path) -> None:
        """The two literals sit outside every command word group, so a projection that stops reading them changes the words."""
        tree = json.loads(tree_real_shfmt_prints_for(probe_command(tmp_path)))
        objects = list(iter_objects(tree))
        array_elements = [element for node in objects if "Array" in node for element in node["Array"]["Elems"]]
        for_list_items = [item for node in objects if node.get("Type") == "WordIter" for item in node["Items"]]
        assert array_elements and for_list_items, "the probe holds no array literal or no for list"
        expected_words = lib_text(tmp_path, "_LIB_SHELL_PARSE_PROBE_EXPECTED_WORDS").split("\n")

        literals = [
            shell_syntax_tree.flatten_word(word)
            for word in [element["Value"] for element in array_elements] + for_list_items
        ]

        assert {"array_element", "list_item"} <= set(literals), literals
        for literal in literals:
            assert literal in expected_words, literal

    def test_the_probe_holds_no_extglob(self, tmp_path: Path) -> None:
        tree = json.loads(tree_real_shfmt_prints_for(probe_command(tmp_path)))

        assert not [node for node in iter_objects(tree) if node.get("Type") == "ExtGlob"]


# --- No carriage return in the probe -----------------------------------------------


def _holds_no_carriage_return(tmp_path: Path, script_setting_the_value: str) -> bool:
    """Whether bash finds no carriage return in `$value`, which `script_setting_the_value` sets.

    The test runs inside bash because `_run_lib` reads stdout as text, and text mode turns a carriage return into a newline.
    """
    result = _run_lib(tmp_path, f'{script_setting_the_value}\n[[ "$value" != *$\'\\r\'* ]]')
    assert result.returncode in (0, 1), result.stderr
    return result.returncode == 0


def test_the_probe_holds_no_carriage_return(tmp_path: Path) -> None:
    assert _holds_no_carriage_return(tmp_path, 'value=$_LIB_SHELL_PARSE_PROBE_COMMAND')


def test_the_carriage_return_check_finds_one_in_a_value_that_holds_one(tmp_path: Path) -> None:
    """A control: the check above can fail, which a read of the probe as text could not show."""
    assert not _holds_no_carriage_return(tmp_path, 'value="$_LIB_SHELL_PARSE_PROBE_COMMAND"$\'\\r\'')


# --- The probe's statuses ----------------------------------------------------------


class TestTheProbeAndTheCauseForEachProbeStatus:
    def test_a_missing_shfmt_returns_6_and_prints_the_no_shfmt_clause(self, tmp_path: Path) -> None:
        path = path_without_shfmt(tmp_path / "farm")

        probe = _run_lib(tmp_path, "_lib_shell_parse_probe 5", path=path)
        cause = _run_cause(tmp_path, path)

        assert probe.returncode == _NO_SHFMT_STATUS, probe.stderr
        assert cause.returncode == _NO_SHFMT_STATUS, cause.stderr
        _only_this_clause_is_in(cause.stdout, _NO_SHFMT_STATUS)

    @pytest.mark.parametrize("shfmt_exit_status", [1, 2, 126], ids=["exit-1", "exit-2", "exit-126"])
    def test_a_shfmt_that_exits_nonzero_on_the_valid_probe_reads_as_the_shfmt_fault_8(
        self, tmp_path: Path, shfmt_exit_status: int
    ) -> None:
        """Exit 1 is the syntax-error status the parse maps to 3, which the probe turns into 8 because the probe is valid bash."""
        path, _stub = path_with_stub_shfmt(tmp_path / "stubs", exit_status=shfmt_exit_status)

        probe = _run_lib(tmp_path, "_lib_shell_parse_probe 5", path=path)
        cause = _run_cause(tmp_path, path)

        assert probe.returncode == _SHFMT_FAULT_STATUS, probe.stderr
        assert cause.returncode == _SHFMT_FAULT_STATUS, cause.stderr
        _only_this_clause_is_in(cause.stdout, _SHFMT_FAULT_STATUS)
        assert INVALID_BASH_CLAUSE not in cause.stdout

    def test_an_unknown_type_tree_with_real_python3_returns_5(self, tmp_path: Path) -> None:
        path, _stub = path_with_stub_shfmt(tmp_path / "stubs", tree=TREE_WITH_AN_UNKNOWN_TYPE)

        cause = _run_cause(tmp_path, path)

        assert cause.returncode == _UNRECOGNIZED_TREE_STATUS, cause.stderr
        _only_this_clause_is_in(cause.stdout, _UNRECOGNIZED_TREE_STATUS)

    def test_a_valid_tree_whose_words_differ_returns_9(self, tmp_path: Path) -> None:
        path, _stub = path_with_stub_shfmt(tmp_path / "stubs", tree=CLEAN_COMMAND_TREE)

        probe = _run_lib(tmp_path, "_lib_shell_parse_probe 5", path=path)
        cause = _run_cause(tmp_path, path)

        assert probe.returncode == _PROBE_MISMATCH_STATUS, probe.stderr
        assert cause.returncode == _PROBE_MISMATCH_STATUS, cause.stderr
        _only_this_clause_is_in(cause.stdout, _PROBE_MISMATCH_STATUS)

    def test_an_unlinked_projection_module_returns_2(self, tmp_path: Path) -> None:
        path, _stub = path_with_stub_shfmt(tmp_path / "stubs", tree=CLEAN_COMMAND_TREE)
        lib_path = copy_lib_without_module(tmp_path / "hooks-copy")
        assert not (lib_path.parent / MODULE_PATH.name).exists()

        cause = _run_cause(tmp_path, path, lib_path=lib_path)

        assert cause.returncode == _MODULE_NOT_LINKED_STATUS, cause.stderr
        _only_this_clause_is_in(cause.stdout, _MODULE_NOT_LINKED_STATUS)

    def test_no_python3_returns_127(self, tmp_path: Path) -> None:
        farm_path = path_without_python3(tmp_path / "farm")
        stub_dir = tmp_path / "stubs"
        _stub_path, _stub = path_with_stub_shfmt(stub_dir, tree=CLEAN_COMMAND_TREE)
        path = f"{stub_dir}{os.pathsep}{farm_path}"

        cause = _run_cause(tmp_path, path)

        assert cause.returncode == _NO_PYTHON3_STATUS, cause.stderr
        _only_this_clause_is_in(cause.stdout, _NO_PYTHON3_STATUS)


# --- What the check sends shfmt ----------------------------------------------------


@pytest.mark.usefixtures("real_shfmt")
def test_the_one_parse_call_the_check_sends_holds_the_probe_command_under_the_production_argv(tmp_path: Path) -> None:
    expected_probe_command = probe_command(tmp_path)
    path, stub = path_with_stub_shfmt(tmp_path / "stubs", tree=tree_real_shfmt_prints_for(expected_probe_command))

    cause = _run_cause(tmp_path, path)

    assert (cause.returncode, cause.stdout) == (0, ""), cause.stderr
    parse_calls = [call for call in stub.calls() if call.argv != ["--version"]]
    assert len(parse_calls) == 1, stub.calls()
    assert parse_calls[0].argv == production_shfmt_argv()[1:]
    assert parse_calls[0].stdin.decode() == expected_probe_command


# --- The version compare -----------------------------------------------------------


class TestTheVersionCompare:
    def test_another_version_yields_one_line_naming_both_versions_even_when_the_probe_fails(
        self, tmp_path: Path
    ) -> None:
        path, _stub = path_with_stub_shfmt(
            tmp_path / "stubs", tree=CLEAN_COMMAND_TREE, version_line=SHFMT_NEWER_VERSION
        )

        probe = _run_lib(tmp_path, "_lib_shell_parse_probe 5", path=path)
        cause = _run_cause(tmp_path, path)

        assert probe.returncode == _PROBE_MISMATCH_STATUS, probe.stderr
        assert cause.returncode == _WRONG_VERSION_STATUS, cause.stderr
        assert cause.stdout == f"{wrong_shfmt_version_clause(SHFMT_NEWER_VERSION)}\n"
        assert PROBE_MISMATCH_CLAUSE not in cause.stdout

    @pytest.mark.usefixtures("real_shfmt")
    def test_another_version_yields_status_10_and_its_line_when_the_probe_passes(self, tmp_path: Path) -> None:
        """Status 10 is a version verdict, so it is returned while every gate still parses correctly."""
        path, _stub = path_with_stub_shfmt(
            tmp_path / "stubs",
            tree=tree_real_shfmt_prints_for(probe_command(tmp_path)),
            version_line=SHFMT_NEWER_VERSION,
        )

        probe = _run_lib(tmp_path, "_lib_shell_parse_probe 5", path=path)
        cause = _run_cause(tmp_path, path)

        assert (probe.returncode, probe.stdout) == (0, ""), probe.stderr
        assert cause.returncode == _WRONG_VERSION_STATUS, cause.stderr
        assert cause.stdout == f"{wrong_shfmt_version_clause(SHFMT_NEWER_VERSION)}\n"

    @pytest.mark.usefixtures("real_shfmt")
    def test_the_required_version_with_a_passing_probe_yields_nothing(self, tmp_path: Path) -> None:
        path, stub = path_with_stub_shfmt(
            tmp_path / "stubs",
            tree=tree_real_shfmt_prints_for(probe_command(tmp_path)),
            version_line=SHFMT_REQUIRED_VERSION,
        )

        cause = _run_cause(tmp_path, path)

        assert (cause.returncode, cause.stdout) == (0, ""), cause.stderr
        assert [call.argv for call in stub.calls()] == [production_shfmt_argv()[1:], ["--version"]]

    def test_the_required_version_with_a_mismatching_tree_yields_the_probe_clause_and_not_the_version_line(
        self, tmp_path: Path
    ) -> None:
        path, _stub = path_with_stub_shfmt(
            tmp_path / "stubs", tree=CLEAN_COMMAND_TREE, version_line=SHFMT_REQUIRED_VERSION
        )

        cause = _run_cause(tmp_path, path)

        assert cause.returncode == _PROBE_MISMATCH_STATUS, cause.stderr
        _only_this_clause_is_in(cause.stdout, _PROBE_MISMATCH_STATUS)

    @pytest.mark.usefixtures("real_shfmt")
    def test_a_stub_printing_no_version_and_passing_the_probe_yields_nothing_after_both_calls(
        self, tmp_path: Path
    ) -> None:
        path, stub = path_with_stub_shfmt(
            tmp_path / "stubs", tree=tree_real_shfmt_prints_for(probe_command(tmp_path)), version_line=""
        )

        cause = _run_cause(tmp_path, path)

        assert (cause.returncode, cause.stdout) == (0, ""), cause.stderr
        assert [call.argv for call in stub.calls()] == [production_shfmt_argv()[1:], ["--version"]]


# --- A PATH with no cap tool -------------------------------------------------------


def _path_with_no_cap_tool(tmp_path: Path, stub_dir: Path) -> str:
    """`stub_dir` ahead of a mirror of PATH that holds neither `timeout` nor `gtimeout`, so every cap is ignored."""
    farm_dir = tmp_path / "farm"
    farm_dir.mkdir()
    mirrored_path = build_path_without("timeout", farm_dir)
    (farm_dir / "gtimeout").unlink(missing_ok=True)
    path = f"{stub_dir}{os.pathsep}{mirrored_path}"
    assert _run_lib(tmp_path, "command -v timeout gtimeout", path=path).returncode != 0, "a cap tool is still on PATH"
    return path


class TestWithNoCapTool:
    """The check never looks for a cap tool, so it returns what it returns with one."""

    @pytest.mark.parametrize(
        ("version_line", "expected_status", "expected_stdout"),
        [
            pytest.param(
                SHFMT_NEWER_VERSION,
                _WRONG_VERSION_STATUS,
                f"{wrong_shfmt_version_clause(SHFMT_NEWER_VERSION)}\n",
                id="another-version",
            ),
            pytest.param(
                SHFMT_REQUIRED_VERSION, _PROBE_MISMATCH_STATUS, f"{PROBE_MISMATCH_CLAUSE}\n", id="a-mismatching-tree"
            ),
        ],
    )
    def test_a_stub_shfmt_gets_the_statuses_and_lines_it_gets_with_a_cap_tool(
        self, tmp_path: Path, version_line: str, expected_status: int, expected_stdout: str
    ) -> None:
        _stub_path, _stub = path_with_stub_shfmt(tmp_path / "stubs", tree=CLEAN_COMMAND_TREE, version_line=version_line)

        cause = _run_cause(tmp_path, _path_with_no_cap_tool(tmp_path, tmp_path / "stubs"))

        assert (cause.returncode, cause.stdout) == (expected_status, expected_stdout), cause.stderr

    @pytest.mark.usefixtures("real_shfmt")
    def test_a_passing_probe_yields_nothing(self, tmp_path: Path) -> None:
        _stub_path, _stub = path_with_stub_shfmt(
            tmp_path / "stubs",
            tree=tree_real_shfmt_prints_for(probe_command(tmp_path)),
            version_line=SHFMT_REQUIRED_VERSION,
        )

        cause = _run_cause(tmp_path, _path_with_no_cap_tool(tmp_path, tmp_path / "stubs"))

        assert (cause.returncode, cause.stdout) == (0, ""), cause.stderr


# --- Nothing a tool prints reaches the cause line ----------------------------------


class TestNoToolTextReachesTheCauseLine:
    def test_a_marker_in_a_wrong_version_line_does_not_reach_the_line(self, tmp_path: Path) -> None:
        path, _stub = path_with_stub_shfmt(
            tmp_path / "stubs", tree=CLEAN_COMMAND_TREE, version_line=f"{SHFMT_OLDER_VERSION}-{STDERR_MARKER}"
        )

        cause = _run_cause(tmp_path, path)

        assert cause.returncode == _WRONG_VERSION_STATUS, cause.stderr
        assert cause.stdout == f"{wrong_shfmt_version_clause(SHFMT_OLDER_VERSION)}\n"
        assert STDERR_MARKER not in cause.stdout + cause.stderr

    def test_a_marker_in_a_failing_stubs_stderr_does_not_reach_the_line(self, tmp_path: Path) -> None:
        path, _stub = path_with_stub_shfmt(tmp_path / "stubs", exit_status=1, stderr_line=STDERR_MARKER)

        cause = _run_cause(tmp_path, path)

        assert cause.returncode == _SHFMT_FAULT_STATUS, cause.stderr
        _only_this_clause_is_in(cause.stdout, _SHFMT_FAULT_STATUS)
        assert STDERR_MARKER not in cause.stdout + cause.stderr

    def test_a_marker_in_a_mismatch_trees_words_does_not_reach_the_line(self, tmp_path: Path) -> None:
        tree = json.loads(CLEAN_COMMAND_TREE)
        tree["Stmts"][0]["Cmd"]["Args"][1]["Parts"][0]["Value"] = STDERR_MARKER
        path, _stub = path_with_stub_shfmt(tmp_path / "stubs", tree=json.dumps(tree))

        cause = _run_cause(tmp_path, path)

        assert cause.returncode == _PROBE_MISMATCH_STATUS, cause.stderr
        _only_this_clause_is_in(cause.stdout, _PROBE_MISMATCH_STATUS)
        assert STDERR_MARKER not in cause.stdout + cause.stderr


# --- The caps ----------------------------------------------------------------------

_CAP_PAIRS = pytest.mark.parametrize(
    ("parse_cap", "version_cap"),
    [(5, 2), (3, 4)],
    ids=["the-session-start-hook-caps", "other-caps"],
)


@pytest.mark.timing
@_CAP_PAIRS
def test_a_shfmt_that_hangs_on_the_parse_returns_a_cap_kill_status_with_its_clause_and_no_version_call(
    parse_cap: int, version_cap: int, tmp_path: Path
) -> None:
    skip_without_timeout_binary()
    path, stub = path_with_stub_shfmt(
        tmp_path / "stubs",
        tree=CLEAN_COMMAND_TREE,
        hang_parse_seconds=scaled_shim_sleep(10),
        version_line=SHFMT_REQUIRED_VERSION,
    )
    write_scaled_timeout_shim(tmp_path / "stubs")

    with assert_cap_engaged(tmp_path / "stubs", production_cap=parse_cap, command="shfmt"):
        cause = _run_cause(tmp_path, path, caps=(parse_cap, version_cap))

    assert cause.returncode in CAP_KILL_STATUSES, cause.stderr
    assert cause.stdout == f"{cap_kill_clause(cause.returncode)}\n"
    assert [call.argv for call in stub.calls()] == [production_shfmt_argv()[1:]]


@pytest.mark.timing
@pytest.mark.usefixtures("real_shfmt")
@_CAP_PAIRS
def test_a_shfmt_that_answers_the_parse_and_hangs_on_the_version_reads_as_no_version_under_the_version_cap(
    parse_cap: int, version_cap: int, tmp_path: Path
) -> None:
    skip_without_timeout_binary()
    path, stub = path_with_stub_shfmt(
        tmp_path / "stubs",
        tree=tree_real_shfmt_prints_for(probe_command(tmp_path)),
        hang_version_seconds=scaled_shim_sleep(10),
    )
    write_scaled_timeout_shim(tmp_path / "stubs")

    with assert_cap_engaged(tmp_path / "stubs", production_cap=version_cap, command="shfmt"):
        cause = _run_cause(tmp_path, path, caps=(parse_cap, version_cap))

    assert (cause.returncode, cause.stdout) == (0, ""), cause.stderr
    assert [call.argv for call in stub.calls()] == [production_shfmt_argv()[1:], ["--version"]]


# --- No gate consults the version or the probe -------------------------------------

_SHARED_SHFMT_CHECK_NAMES = ("_shfmt_version_status", "_lib_shell_parse_probe", "_lib_shfmt_dependency_cause")
_DEFINING_FILES = frozenset(
    (HOOKS_DIR / file_name).relative_to(REPO_ROOT).as_posix() for file_name in ("_lib.sh", "_config.sh")
)
# install.sh and its install library enforce the version when a human runs it, and the SessionStart hook only reports.
# The scan is a text match, so it sees neither the Cursor adapter's Python call to the check nor a wrapper added inside _lib.sh.
_ALLOWED_CALLERS = frozenset(
    [
        "install.sh",
        "claude/.claude/scripts/_shfmt-install-lib.sh",
        (HOOKS_DIR / "check-hook-dependencies.sh").relative_to(REPO_ROOT).as_posix(),
    ]
)
_REDACTION_GATES = tuple(
    (HOOKS_DIR / gate).relative_to(REPO_ROOT).as_posix()
    for gate in ("deny-pii-in-commits.sh", "deny-private-project-refs.sh", "deny-escaped-backticks-in-pr-body.sh")
)


def _files_naming_a_shfmt_check(texts_by_path: dict[str, str]) -> set[str]:
    """The paths whose non-comment lines name one of the shared shfmt checks, leaving out the files that define them."""
    return {
        path
        for path, text in texts_by_path.items()
        if path not in _DEFINING_FILES
        and any(
            name in line
            for line in text.splitlines()
            if not line.lstrip().startswith("#")
            for name in _SHARED_SHFMT_CHECK_NAMES
        )
    }


class TestNoGateConsultsTheVersionOrTheProbe:
    """A gate that denied on status 9 or 10 would deny every command on a build the strict check accepts.

    See `docs/design-decisions/tokenizing-gates-parse-with-shfmt.md` § "One place diagnoses the parse path".
    """

    def test_only_install_sh_and_the_session_start_check_call_the_version_check_the_probe_or_the_shared_check(
        self,
    ) -> None:
        texts_by_path = {path: _read_text(path) for path in _shipped_shell_files()}

        assert set(_REDACTION_GATES) <= set(texts_by_path), "the scan no longer covers the three redaction gates"
        assert _files_naming_a_shfmt_check(texts_by_path) == _ALLOWED_CALLERS

    @pytest.mark.parametrize("name", _SHARED_SHFMT_CHECK_NAMES)
    def test_the_scan_reports_a_gate_text_that_calls_a_check_and_not_one_that_names_it_in_a_comment(
        self, name: str
    ) -> None:
        gate_path = _REDACTION_GATES[0]

        calling = {gate_path: f'#!/usr/bin/env bash\n{name} 5 2 || exit 0\n'}
        commenting = {gate_path: f"#!/usr/bin/env bash\n  # {name} is not called here\nexit 0\n"}

        assert _files_naming_a_shfmt_check(calling) == {gate_path}
        assert _files_naming_a_shfmt_check(commenting) == set()


# --- Another version of shfmt that parses correctly still parses -------------------


class TestAnotherVersionThatParsesCorrectlyStillParses:
    """On the hook path the version check and the probe only diagnose a cause.

    So `_lib_command_words` never reads the version or the probe's words.
    """

    @pytest.mark.usefixtures("real_shfmt")
    def test_a_tree_valid_for_the_command_returns_its_words_with_status_0(self, tmp_path: Path) -> None:
        path, stub = path_with_stub_shfmt(
            tmp_path / "stubs",
            tree=tree_real_shfmt_prints_for("git status"),
            version_line=SHFMT_NEWER_VERSION,
        )

        words = _run_lib(tmp_path, '_lib_command_words "git status"', path=path)

        assert (words.returncode, words.stdout) == (0, "git\nstatus\n"), words.stderr
        assert [call.argv for call in stub.calls()] == [production_shfmt_argv()[1:]]

    def test_a_valid_tree_that_differs_from_the_probes_expected_words_gets_the_same_outcome(
        self, tmp_path: Path
    ) -> None:
        path, stub = path_with_stub_shfmt(
            tmp_path / "stubs", tree=CLEAN_COMMAND_TREE, version_line=SHFMT_NEWER_VERSION
        )

        probe = _run_lib(tmp_path, "_lib_shell_parse_probe 5", path=path)
        words = _run_lib(tmp_path, '_lib_command_words "git status"', path=path)

        assert probe.returncode == _PROBE_MISMATCH_STATUS, probe.stderr
        assert (words.returncode, words.stdout) == (0, CLEAN_COMMAND_TREE_WORDS), words.stderr
        assert [call.argv for call in stub.calls() if call.stdin == b"git status"] == [production_shfmt_argv()[1:]]
