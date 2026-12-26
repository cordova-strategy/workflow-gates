"""End-to-end runs of transcript_analysis/routing_study.py's command over fixture config dirs.

The plain functions' tests are in test_transcript_routing_study.py.
"""
from __future__ import annotations

import argparse
import errno
import os
import re
import shutil
import stat
from pathlib import Path

import _config
import pytest
from transcript_analysis import gh_cli, ledger_common, pr_cost_ledger, routing_guard, routing_study, scope

from ._pr_cost_helpers import (
    _PRE_CAPTURE_SCOPE_HEADER_LINE,
    _opt_in_pr_cost,
    _pre_capture_scope_row_line,
    _write_account_ledger,
)
from ._pr_cost_round_rule_helpers import _OLDER_COMPARABLE_RULE
from ._routing_guard_helpers import (
    _NOISY_CONFIG_MALFORMED_TOKEN,
    _NOISY_CONFIG_UNKNOWN_KEY,
    _config_enabled_stub,
    _opt_in_faults,
    _Outcome,
    _write_log,
    _write_noisy_config_state_file,
)
from ._routing_study_helpers import (
    _BELOW_FLOOR_PREFIX,
    _FINAL_LOOK_LEVEL,
    _FLOOR,
    _NO_DIFFERENCE,
    _OLDER_RULE_LINE_MARKER,
    _ORIGIN_HOST,
    _ORIGIN_REPO,
    _RUN_FILE_BLANKED_CELLS,
    _RUN_FILE_FILLED_CELLS,
    _RUN_FILE_HEADER_LINE,
    _WORSE_AND_NO_DIFFERENCE,
    _breakdown,
    _definite_line,
    _duplicate_corpus_refusal,
    _kept_row,
    _labelled_line,
    _no_look_line,
    _older_rule_line,
    _pool_format_refusal,
    _pool_row_refusal,
    _pool_text,
    _provenance_line,
    _record_percentile_levels,
    _rounds_cant_tell_line,
    _rounds_cell,
    _run_file_name,
    _source_lines,
    _study_log_row,
    _study_row,
)

# Text no run may print: a config dir name, a machine value, a cell value and the home folder's name from the fixtures.
_CONFIG_DIR_SENTINEL = "zqconfigdirsentinel"
_MACHINE_SENTINEL = "zqsntl1"
_CELL_SENTINEL = "zqcellsentinel"
_HOME_SENTINEL = "zqhomesentinel"
_OTHER_REPO = "zz-other-org/zz-other-repo"

# The machine identity each fixture machine's first account holds in its machine-id file.
_MACHINE_A_LABEL = "a1b2c3d4"
_MACHINE_B_LABEL = "b2c3d4e5"

_STATE_FOLDER_PARTS = (".local", "state", "routing-study")

_CONFIG_READER_NOTICE = (
    "routing-study: the config reader reported a problem; its message is withheld because it can name a path"
)


def _run_file_line(run_file_name: str) -> str:
    return (
        f"routing-study: wrote {run_file_name} in ~/.local/state/routing-study; read it outside any Claude Code"
        " session, because reading it in a session copies its rows into that session's transcript"
    )


def _publish_refusal(run_file_name: str) -> str:
    return (
        f"routing-study: could not publish {run_file_name} in ~/.local/state/routing-study -- another run took the"
        " name, or the folder cannot be written, or its filesystem cannot hard-link"
    )


def _no_log_notice(ordinal: int) -> str:
    return f"routing-study: account-{ordinal}: no usable session config-keys log, so each of its PRs reads none"


def _skipped_lines_notice(ordinal: int) -> str:
    return f"routing-study: account-{ordinal}: some lines of the session config-keys log were skipped as invalid"


def _opt_in_fault_line(ordinal: int, outcome_value: str) -> str:
    return f"routing-study: account-{ordinal}: the pr_cost_recording opt-in could not be read ({outcome_value})"


# What the fault line names for each of _opt_in_faults()'s case ids.
_OPT_IN_FAULT_VALUES = {
    "config-dir-unresolved": "config dir unresolved",
    "schema-empty": "schema empty",
    "row-truncated": "row truncated",
    "unknown-key": "unknown key",
}


@pytest.fixture(autouse=True)
def _study_origin_working_directory_and_home(tmp_path, monkeypatch):
    """The origin stub answers only for the module's own checkout, so an origin read from the working directory
    finds no fixture identity. HOME is a folder under tmp_path that no run's stdout or stderr names."""

    def origin_identity_at(directory):
        return (_ORIGIN_HOST, _ORIGIN_REPO) if directory == routing_guard._CHECKOUT_ROOT else None

    monkeypatch.setattr(gh_cli, "_origin_identity_at", origin_identity_at)
    working_directory = tmp_path / "cwd"
    working_directory.mkdir()
    monkeypatch.chdir(working_directory)
    monkeypatch.setenv("HOME", str(tmp_path / _HOME_SENTINEL))


@pytest.fixture
def state_folder(tmp_path) -> Path:
    """Where a run publishes its file. Two machines' run files can share it, because their labels differ."""
    return tmp_path.joinpath(_HOME_SENTINEL, *_STATE_FOLDER_PARTS)


@pytest.fixture
def copies_folder(tmp_path) -> Path:
    """Where a run file lands on another machine, outside the state folder."""
    copies = tmp_path / "copies"
    copies.mkdir()
    return copies


def _run_file_names(state_folder: Path) -> list[str]:
    """The `run-` entries in the state folder, none when the folder does not exist."""
    return sorted(entry.name for entry in state_folder.glob("run-*")) if state_folder.exists() else []


def _use_machine(
    tmp_path: Path, monkeypatch, machine: str, account_count: int, *, label: str = _MACHINE_A_LABEL,
    write_machine_ids: bool = True,
) -> list[Path]:
    """Config dirs for one machine's accounts, the first active and the rest declared. Their names sort in ordinal
    order. The first account's machine-id holds `label`, and each other account's holds a value of its own.
    conftest's `_two_declared_roots` does not fit, because it takes no account count and writes no machine ids."""
    accounts = [tmp_path / machine / f"{_CONFIG_DIR_SENTINEL}-{number}" for number in range(1, account_count + 1)]
    for index, account in enumerate(accounts):
        (account / "projects").mkdir(parents=True)
        if write_machine_ids:
            (account / "machine-id").write_text(label if index == 0 else f"{index:08x}")
    monkeypatch.setattr(scope, "PROJECTS_DIR", accounts[0] / "projects")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(accounts[0]))
    roots_file = tmp_path / machine / "declared-roots"
    roots_file.write_text("".join(f"{account}\n" for account in accounts[1:]))
    monkeypatch.setenv("TRANSCRIPT_CONFIG_DIRS_FILE", str(roots_file))
    return accounts


def _run(capsys, *pool: Path) -> _Outcome:
    args = argparse.Namespace(pool=[str(path) for path in pool] or None, config_dir=None, subcommand="routing-study")
    with pytest.raises(SystemExit) as exit_info:
        routing_study.cmd_routing_study(args)
    captured = capsys.readouterr()
    outcome = _Outcome(exit_info.value.code, captured.out, captured.err)
    for withheld in (_CONFIG_DIR_SENTINEL, _MACHINE_SENTINEL, _CELL_SENTINEL, _HOME_SENTINEL, _OTHER_REPO):
        assert withheld not in outcome.out + outcome.err, withheld
    return outcome


def _run_pooling_on_machine_b(tmp_path: Path, monkeypatch, capsys, pool_file: Path) -> _Outcome:
    """A run on a second machine holding one off-arm PR, pooling `pool_file`."""
    (account,) = _use_machine(tmp_path, monkeypatch, "machine-b", 1, label=_MACHINE_B_LABEL)
    _opt_in_pr_cost(account)
    _write_log(account, _study_log_row("sb", "2026-08-01T09:00:00Z", routing="false"))
    _write_account_ledger(account, [_kept_row(406, machine="zqmb", merged_at="2026-08-02T12:00:00Z")])
    return _run(capsys, pool_file)


def _rows_by_pr(run_file: Path) -> dict[int, list[tuple[str, dict]]]:
    rows_by_pr: dict[int, list[tuple[str, dict]]] = {}
    for label, row in routing_study._read_pool_file(str(run_file), _provenance_line()):
        rows_by_pr.setdefault(row["pr_number"], []).append((label, row))
    return rows_by_pr


@pytest.fixture
def lowered_schedule(monkeypatch):
    def lower(*counts: int) -> None:
        monkeypatch.setattr(routing_study, "_LOOK_PRS_PER_ARM", counts)

    return lower


class TestMainRun:
    def test_each_accounts_prs_take_their_own_logged_label(
        self, tmp_path, monkeypatch, capsys, lowered_schedule, state_folder,
    ):
        lowered_schedule(5, 6, 7)
        noisy, disagreeing, no_log, unusable_log, not_opted_in = _use_machine(tmp_path, monkeypatch, "machine-a", 5)
        shared_merge = "2026-08-02T10:00:00Z"
        for account in (noisy, disagreeing, no_log, unusable_log):
            _opt_in_pr_cost(account)
        _write_noisy_config_state_file(noisy)
        _write_log(noisy, _study_log_row("s1", "2026-08-01T09:00:00Z", routing="true"), "not a json row")
        _write_log(disagreeing, _study_log_row("s2", "2026-08-01T09:00:00Z", routing="false"))
        (unusable_log / routing_guard._LOG_FILE_NAME).mkdir()
        _write_account_ledger(noisy, [
            _kept_row(101, machine=_MACHINE_SENTINEL, merged_at=shared_merge, head_branch=_CELL_SENTINEL),
            _kept_row(105, machine=_MACHINE_SENTINEL, merged_at=shared_merge, repo=_OTHER_REPO),
        ])
        _write_account_ledger(disagreeing, [_kept_row(102, machine="zqm2", merged_at=shared_merge)])
        _write_account_ledger(no_log, [_kept_row(103, machine="zqm3", merged_at=shared_merge)])
        _write_account_ledger(unusable_log, [_kept_row(104, machine="zqm4", merged_at=shared_merge)])
        pr_cost_ledger._pr_cost_ledger_path(config_dir_override=not_opted_in).write_text("not a ledger\n")
        run_file = state_folder / _run_file_name(_MACHINE_A_LABEL, 1)

        outcome = _run(capsys)

        assert (outcome.code, outcome.out) == (3, _no_look_line("both arms") + "\n")
        assert outcome.err.splitlines() == [
            _CONFIG_READER_NOTICE,
            _skipped_lines_notice(1),
            _no_log_notice(3),
            _no_log_notice(4),
            _run_file_line(run_file.name),
        ]
        assert _NOISY_CONFIG_MALFORMED_TOKEN not in outcome.err
        assert _NOISY_CONFIG_UNKNOWN_KEY not in outcome.err
        assert _run_file_names(state_folder) == [run_file.name]
        assert stat.S_IMODE(run_file.stat().st_mode) == 0o600
        assert stat.S_IMODE(state_folder.stat().st_mode) == 0o700
        assert run_file.read_text().splitlines()[:2] == [_provenance_line(), _RUN_FILE_HEADER_LINE]
        labels = {pr_number: [label for label, _ in rows] for pr_number, rows in _rows_by_pr(run_file).items()}
        assert labels == {101: ["on"], 102: ["off"], 103: ["none"], 104: ["none"]}

    def test_an_opted_in_account_with_no_ledger_file_gets_a_notice(
        self, tmp_path, monkeypatch, capsys, state_folder,
    ):
        with_ledger, without_ledger = _use_machine(tmp_path, monkeypatch, "machine-a", 2)
        for account in (with_ledger, without_ledger):
            _opt_in_pr_cost(account)
            _write_log(account, _study_log_row("s1", "2026-08-01T09:00:00Z", routing="true"))
        _write_account_ledger(with_ledger, [_kept_row(106, merged_at="2026-08-02T10:00:00Z")])
        run_file = state_folder / _run_file_name(_MACHINE_A_LABEL, 1)

        outcome = _run(capsys)

        assert outcome.code == 3
        assert outcome.err.splitlines() == [
            "routing-study: account-2: no pr-cost ledger file, so it adds no row",
            _run_file_line(run_file.name),
        ]
        assert run_file.read_text().splitlines()[2:4] == _source_lines(1)

    def test_a_first_opted_in_account_with_no_machine_id_mints_one_and_names_the_run_file_by_it(
        self, tmp_path, monkeypatch, capsys, state_folder,
    ):
        not_opted_in, opted_in = _use_machine(tmp_path, monkeypatch, "machine-a", 2, write_machine_ids=False)
        _opt_in_pr_cost(opted_in)
        _write_log(opted_in, _study_log_row("s1", "2026-08-01T09:00:00Z", routing="true"))
        _write_account_ledger(opted_in, [_kept_row(107, merged_at="2026-08-02T10:00:00Z")])

        outcome = _run(capsys)

        minted_label = (opted_in / "machine-id").read_text()
        assert re.fullmatch("[0-9a-f]{8}", minted_label)
        assert outcome.code == 3
        assert outcome.err.splitlines() == [_run_file_line(_run_file_name(minted_label, 1))]
        assert _run_file_names(state_folder) == [_run_file_name(minted_label, 1)]
        assert not (not_opted_in / "machine-id").exists()

    def test_the_run_file_blanks_the_three_cells_the_study_does_not_read_and_still_pools(
        self, tmp_path, monkeypatch, capsys, state_folder,
    ):
        (account,) = _use_machine(tmp_path, monkeypatch, "machine-a", 1)
        _opt_in_pr_cost(account)
        _write_log(account, _study_log_row("s1", "2026-08-01T09:00:00Z", routing="true"))
        filled_row = _kept_row(
            403, machine="zqma", merged_at="2026-08-02T10:00:00Z", capture_scope="repo", **_RUN_FILE_FILLED_CELLS,
        )
        _write_account_ledger(account, [filled_row])
        run_file = state_folder / _run_file_name(_MACHINE_A_LABEL, 1)

        assert _run(capsys).code == 3

        blanked_row = {**filled_row, **_RUN_FILE_BLANKED_CELLS}
        assert run_file.read_text().splitlines()[-1] == _labelled_line("on", blanked_row)
        pooled = _run_pooling_on_machine_b(tmp_path, monkeypatch, capsys, run_file)
        assert pooled.code == 3
        pooled_lines = (state_folder / _run_file_name(_MACHINE_B_LABEL, 1)).read_text().splitlines()
        assert pooled_lines[2:5] == _source_lines(1, 1)

    def test_a_ledger_still_under_the_pre_capture_scope_header_yields_its_prs_and_publishes_the_current_header(
        self, tmp_path, monkeypatch, capsys, state_folder,
    ):
        """The run leaves the ledger file under its own header."""
        (account,) = _use_machine(tmp_path, monkeypatch, "machine-a", 1)
        _opt_in_pr_cost(account)
        _write_log(account, _study_log_row("s1", "2026-08-01T09:00:00Z", routing="true"))
        old_header_rows = [
            _kept_row(404, machine="zqma", merged_at="2026-08-02T10:00:00Z"),
            _kept_row(405, machine="zqma", merged_at="2026-08-02T11:00:00Z"),
        ]
        ledger_path = pr_cost_ledger._pr_cost_ledger_path(config_dir_override=account)
        ledger_path.write_text(
            "\n".join([_PRE_CAPTURE_SCOPE_HEADER_LINE, *(_pre_capture_scope_row_line(**row) for row in old_header_rows)])
            + "\n"
        )
        ledger_path.chmod(0o600)
        run_file = state_folder / _run_file_name(_MACHINE_A_LABEL, 1)

        assert _run(capsys).code == 3

        assert run_file.read_text().splitlines()[:2] == [_provenance_line(), _RUN_FILE_HEADER_LINE]
        assert ledger_path.read_text().splitlines()[0] == _PRE_CAPTURE_SCOPE_HEADER_LINE
        assert set(_rows_by_pr(run_file)) == {404, 405}
        pooled = _run_pooling_on_machine_b(tmp_path, monkeypatch, capsys, run_file)
        assert pooled.code == 3
        pooled_lines = (state_folder / _run_file_name(_MACHINE_B_LABEL, 1)).read_text().splitlines()
        assert pooled_lines[2:5] == _source_lines(1, 2)


class TestRoundTrip:
    """Machine A records on-arm PRs and machine B off-arm PRs, each with three kept PRs.

    The first-look and final-look tests each lower the look schedule and the per-bucket floor so that three kept PRs
    per arm reach the look they read.

    A's kept PRs carry 6 rounds and B's 5, all at one cost, so the pooled rounds ratio is 1.2 and the cost ratio 1,
    each with no spread.
    """

    @staticmethod
    def _machine_a(tmp_path, monkeypatch) -> None:
        (account,) = _use_machine(tmp_path, monkeypatch, "machine-a", 1, label=_MACHINE_A_LABEL)
        _opt_in_pr_cost(account)
        _write_log(account, _study_log_row("sa", "2026-08-01T09:00:00Z", routing="true"))
        _write_account_ledger(account, [
            _kept_row(201, machine="zqma", merged_at="2026-08-02T10:00:00Z", cell=_rounds_cell(6)),
            _kept_row(202, machine="zqma", merged_at="2026-08-02T11:00:00Z", cell=_rounds_cell(6)),
            _study_row(
                203, machine="zqma", merged_at="2026-08-02T12:00:00Z", lines=10, model_breakdown=_breakdown(1_000_000),
                cell={**_rounds_cell(6), "rule": 0}, captured_at="2026-09-01T00:00:00Z",
            ),
            _kept_row(
                203, machine="zqma", merged_at="2026-08-02T12:00:00Z", cell=_rounds_cell(6),
                captured_at="2026-09-02T00:00:00Z", supersedes="2026-09-01T00:00:00Z",
            ),
        ])

    @staticmethod
    def _machine_b(tmp_path, monkeypatch) -> None:
        (account,) = _use_machine(tmp_path, monkeypatch, "machine-b", 1, label=_MACHINE_B_LABEL)
        _opt_in_pr_cost(account)
        _write_log(account, _study_log_row("sb", "2026-08-01T09:00:00Z", routing="false"))
        _write_account_ledger(account, [
            _kept_row(301, machine="zqmb", merged_at="2026-08-02T10:30:00Z", cell=_rounds_cell(5)),
            _kept_row(302, machine="zqmb", merged_at="2026-08-02T11:30:00Z", cell=_rounds_cell(5)),
            _kept_row(303, machine="zqmb", merged_at="2026-08-02T12:30:00Z", cell=_rounds_cell(5)),
            _study_row(304, machine="zqmb", merged_at="2026-08-02T13:30:00Z", lines=10, cell=None, model_breakdown=None),
        ])

    @staticmethod
    def _copy_of(run_file: Path, copies_folder: Path, copy_name: str) -> Path:
        """A copy as another machine receives it, with no owner-only mode."""
        copy = copies_folder / copy_name
        shutil.copyfile(run_file, copy)
        copy.chmod(0o644)
        return copy

    def test_two_machines_pool_into_one_first_look(
        self, tmp_path, monkeypatch, capsys, lowered_schedule, state_folder, copies_folder,
    ):
        lowered_schedule(3, 50, 60)
        monkeypatch.setattr(routing_study, "_MIN_PRS_PER_BUCKET_AND_ARM", 3)
        monkeypatch.setattr(routing_study, "_BOOTSTRAP_REPLICATES", 50)

        self._machine_b(tmp_path, monkeypatch)
        b_alone = _run(capsys)
        self._machine_a(tmp_path, monkeypatch)
        a_alone = _run(capsys)
        b_copy = self._copy_of(state_folder / _run_file_name(_MACHINE_B_LABEL, 1), copies_folder, "b-copy.tsv")
        pooled = _run(capsys, b_copy)
        monkeypatch.setattr(routing_study, "_MIN_PRS_PER_BUCKET_AND_ARM", _FLOOR)
        pooled_at_the_real_floor = _run(capsys, b_copy)

        assert (b_alone.code, b_alone.out) == (3, _no_look_line("on arm") + "\n")
        assert set(_rows_by_pr(state_folder / _run_file_name(_MACHINE_B_LABEL, 1))) == {301, 302, 303, 304}
        assert (a_alone.code, a_alone.out) == (3, _no_look_line("off arm") + "\n")
        a_alone_rows = _rows_by_pr(state_folder / _run_file_name(_MACHINE_A_LABEL, 1))
        assert [row["captured_at"] for _, row in a_alone_rows[203]] == ["2026-09-02T00:00:00Z"]
        assert (pooled.code, pooled.out) == (
            0, _definite_line("first", _WORSE_AND_NO_DIFFERENCE, _NO_DIFFERENCE) + "\n",
        )
        assert pooled.err.splitlines() == [_run_file_line(_run_file_name(_MACHINE_A_LABEL, 2))]
        pooled_lines = (state_folder / _run_file_name(_MACHINE_A_LABEL, 2)).read_text().splitlines()
        assert pooled_lines[2:5] == _source_lines(3, 4)
        assert any(line.startswith(_BELOW_FLOOR_PREFIX) for line in pooled_lines)
        assert (pooled_at_the_real_floor.code, pooled_at_the_real_floor.out) == (
            3, _rounds_cant_tell_line("first", "both arms", "second") + "\n",
        )
        assert pooled_at_the_real_floor.err.splitlines() == [_run_file_line(_run_file_name(_MACHINE_A_LABEL, 3))]
        assert set(_rows_by_pr(state_folder / _run_file_name(_MACHINE_A_LABEL, 3))) == {201, 202, 203}
        assert _run_file_names(state_folder) == [
            _run_file_name(_MACHINE_A_LABEL, 1), _run_file_name(_MACHINE_A_LABEL, 2), _run_file_name(_MACHINE_A_LABEL, 3),
            _run_file_name(_MACHINE_B_LABEL, 1),
        ]

    def test_two_machines_pool_into_the_final_look_read_at_its_level(
        self, tmp_path, monkeypatch, capsys, lowered_schedule, state_folder, copies_folder,
    ):
        lowered_schedule(1, 2, 3)
        monkeypatch.setattr(routing_study, "_MIN_PRS_PER_BUCKET_AND_ARM", 3)
        monkeypatch.setattr(routing_study, "_BOOTSTRAP_REPLICATES", 50)
        levels = _record_percentile_levels(monkeypatch)
        self._machine_b(tmp_path, monkeypatch)
        assert _run(capsys).code == 3
        b_copy = self._copy_of(state_folder / _run_file_name(_MACHINE_B_LABEL, 1), copies_folder, "b-copy.tsv")
        self._machine_a(tmp_path, monkeypatch)

        pooled = _run(capsys, b_copy)

        assert (pooled.code, pooled.out) == (
            0, _definite_line("final", _WORSE_AND_NO_DIFFERENCE, _NO_DIFFERENCE) + "\n",
        )
        pooled_lines = (state_folder / _run_file_name(_MACHINE_A_LABEL, 1)).read_text().splitlines()
        assert "# look read: final" in pooled_lines
        assert levels == [_FINAL_LOOK_LEVEL, _FINAL_LOOK_LEVEL]

    def test_a_closed_look_counts_each_arms_older_rule_prs_over_its_comparable_prs(
        self, tmp_path, monkeypatch, capsys, lowered_schedule, state_folder, copies_folder,
    ):
        """PRs 201, 301 and 302 are comparable and under the older rule. PR 203 sits in a size bucket below the
        floor, PR 204 has no code-review round and PR 205 merged after the look closed."""
        lowered_schedule(3, 50, 60)
        monkeypatch.setattr(routing_study, "_MIN_PRS_PER_BUCKET_AND_ARM", 2)
        monkeypatch.setattr(routing_study, "_BOOTSTRAP_REPLICATES", 50)
        older_cell = {**_rounds_cell(2), "rule": _OLDER_COMPARABLE_RULE}
        (account,) = _use_machine(tmp_path, monkeypatch, "machine-b", 1, label=_MACHINE_B_LABEL)
        _opt_in_pr_cost(account)
        _write_log(account, _study_log_row("sb", "2026-08-01T09:00:00Z", routing="false"))
        _write_account_ledger(account, [
            _kept_row(301, machine="zqmb", merged_at="2026-08-02T10:30:00Z", cell=older_cell),
            _kept_row(302, machine="zqmb", merged_at="2026-08-02T11:30:00Z", cell=older_cell),
            _kept_row(303, machine="zqmb", merged_at="2026-08-02T12:30:00Z"),
        ])
        assert _run(capsys).code == 3
        b_copy = self._copy_of(state_folder / _run_file_name(_MACHINE_B_LABEL, 1), copies_folder, "b-copy.tsv")
        (account,) = _use_machine(tmp_path, monkeypatch, "machine-a", 1, label=_MACHINE_A_LABEL)
        _opt_in_pr_cost(account)
        _write_log(account, _study_log_row("sa", "2026-08-01T09:00:00Z", routing="true"))
        _write_account_ledger(account, [
            _kept_row(201, machine="zqma", merged_at="2026-08-02T10:00:00Z", cell=older_cell),
            _kept_row(202, machine="zqma", merged_at="2026-08-02T11:00:00Z"),
            _kept_row(203, machine="zqma", merged_at="2026-08-02T10:45:00Z", lines=200, cell=older_cell),
            _kept_row(
                204, machine="zqma", merged_at="2026-08-02T10:15:00Z",
                cell={**_rounds_cell(0, ready_for_review=2), "rule": _OLDER_COMPARABLE_RULE},
            ),
            _kept_row(205, machine="zqma", merged_at="2026-08-02T13:00:00Z", cell=older_cell),
        ])

        pooled = _run(capsys, b_copy)

        assert pooled.code == 0
        pooled_lines = (state_folder / _run_file_name(_MACHINE_A_LABEL, 1)).read_text().splitlines()
        assert [line for line in pooled_lines if _OLDER_RULE_LINE_MARKER in line] == [
            _older_rule_line("on", "comparable", 1),
            _older_rule_line("off", "comparable", 2),
        ]

    def test_a_duplicate_names_the_later_of_two_pool_files(
        self, tmp_path, monkeypatch, capsys, state_folder, copies_folder,
    ):
        self._machine_b(tmp_path, monkeypatch)
        assert _run(capsys).code == 3
        self._machine_a(tmp_path, monkeypatch)
        b_run_file = state_folder / _run_file_name(_MACHINE_B_LABEL, 1)
        first_copy = self._copy_of(b_run_file, copies_folder, "b-copy-1.tsv")
        second_copy = self._copy_of(b_run_file, copies_folder, "b-copy-2.tsv")

        outcome = _run(capsys, first_copy, second_copy)

        assert (outcome.code, outcome.out) == (2, "")
        assert outcome.err.splitlines() == [_duplicate_corpus_refusal(str(second_copy))]
        assert _run_file_names(state_folder) == [b_run_file.name]


@pytest.fixture
def opted_in_account(tmp_path, monkeypatch) -> Path:
    (account,) = _use_machine(tmp_path, monkeypatch, "machine-a", 1)
    _opt_in_pr_cost(account)
    _write_log(account, _study_log_row("s1", "2026-08-01T09:00:00Z", routing="true"))
    _write_account_ledger(account, [_kept_row(401, machine="zqm1", merged_at="2026-08-02T10:00:00Z")])
    return account


class TestPoolRefusals:
    @staticmethod
    def _assert_refused(
        outcome: _Outcome, expected_line: str, state_folder: Path, run_files_before: tuple[str, ...] = (),
    ) -> None:
        assert (outcome.code, outcome.out) == (2, "")
        assert outcome.err.splitlines() == [expected_line]
        assert _run_file_names(state_folder) == list(run_files_before)

    def test_a_file_in_another_format(self, opted_in_account, state_folder, copies_folder, capsys):
        pool = copies_folder / "pool.tsv"
        pool.write_text(_pool_text(provenance=_provenance_line(revision=1)))

        self._assert_refused(_run(capsys, pool), _pool_format_refusal(str(pool)), state_folder)

    def test_a_row_with_an_unknown_label(self, opted_in_account, state_folder, copies_folder, capsys):
        pool = copies_folder / "pool.tsv"
        pool.write_text(_pool_text("maybe\tcells"))

        self._assert_refused(_run(capsys, pool), _pool_row_refusal(str(pool)), state_folder)

    def test_a_file_cut_at_a_row_boundary(self, opted_in_account, state_folder, copies_folder, capsys):
        pool = copies_folder / "pool.tsv"
        pool.write_text(_pool_text(_labelled_line("off", _kept_row(406, machine="zqmb")), declared_rows=2))

        self._assert_refused(_run(capsys, pool), _pool_row_refusal(str(pool)), state_folder)

    def test_a_runs_own_file_passed_back(self, opted_in_account, state_folder, copies_folder, capsys):
        """The copy sits outside the state folder, because a refusal echoes the operator's own argument."""
        first = state_folder / _run_file_name(_MACHINE_A_LABEL, 1)
        assert _run(capsys).code == 3
        passed_back = copies_folder / "passed-back.tsv"
        shutil.copyfile(first, passed_back)

        self._assert_refused(
            _run(capsys, passed_back), _duplicate_corpus_refusal(str(passed_back)), state_folder, (first.name,),
        )

    def test_a_pool_path_that_cannot_be_read(self, opted_in_account, state_folder, copies_folder, capsys):
        missing = copies_folder / "missing.tsv"

        self._assert_refused(
            _run(capsys, missing), f"routing-study: --pool {str(missing)!r} could not be read", state_folder,
        )


class TestStartRefusals:
    @staticmethod
    def _assert_refused(outcome: _Outcome, code: int, state_folder: Path) -> None:
        """A refusal or fault leaves stdout empty and publishes no run file."""
        assert (outcome.code, outcome.out) == (code, "")
        assert _run_file_names(state_folder) == []

    def test_no_account_opted_in(self, tmp_path, monkeypatch, state_folder, capsys):
        _use_machine(tmp_path, monkeypatch, "machine-a", 2)
        outcome = _run(capsys)

        self._assert_refused(outcome, 2, state_folder)
        assert outcome.err == (
            "routing-study: neither the active account nor a declared account is opted in (pr_cost_recording)"
            " -- see docs/pr-cost.md\n"
        )

    def test_a_relative_ledger_path_override_is_refused_before_any_ledger_read(
        self, opted_in_account, state_folder, monkeypatch, capsys,
    ):
        monkeypatch.setenv("PR_COST_LEDGER_PATH", "relative-ledger.tsv")

        outcome = _run(capsys)

        self._assert_refused(outcome, 2, state_folder)
        assert outcome.err == (
            "routing-study: PR_COST_LEDGER_PATH is refused -- rows recorded at that path are not read, because each"
            " account's rows must live in its own <config-dir>/pr-cost-ledger.tsv; unset it\n"
        )

    @pytest.mark.parametrize("home", [None, "", "relative-home"], ids=["unset", "empty", "relative"])
    def test_an_unusable_home_is_refused_and_creates_nothing_under_the_working_directory(
        self, opted_in_account, state_folder, monkeypatch, capsys, home,
    ):
        if home is None:
            monkeypatch.delenv("HOME")
        else:
            monkeypatch.setenv("HOME", home)

        outcome = _run(capsys)

        self._assert_refused(outcome, 2, state_folder)
        assert outcome.err == (
            "routing-study: HOME is unset, empty or not an absolute path, so the run file's folder"
            " (~/.local/state/routing-study) has no place to sit\n"
        )
        assert list(Path.cwd().iterdir()) == []

    def test_an_unresolved_origin(self, opted_in_account, state_folder, monkeypatch, capsys):
        monkeypatch.setattr(gh_cli, "_origin_identity_at", lambda directory: None)

        outcome = _run(capsys)

        self._assert_refused(outcome, 2, state_folder)
        assert outcome.err == "routing-study: the origin of the checkout holding this command could not be resolved\n"

    @pytest.mark.parametrize(
        ("reader_result", "case_id"),
        [(reader_result, case_id) for case_id, reader_result, _, _ in _opt_in_faults() if case_id != "not-opted-in"],
        ids=[case_id for case_id, _, _, _ in _opt_in_faults() if case_id != "not-opted-in"],
    )
    def test_an_opt_in_fault_names_its_account(self, opted_in_account, state_folder, monkeypatch, capsys, reader_result, case_id):
        monkeypatch.setattr(_config, "config_enabled", _config_enabled_stub(reader_result))

        outcome = _run(capsys)

        self._assert_refused(outcome, 2, state_folder)
        assert outcome.err.splitlines() == [_opt_in_fault_line(1, _OPT_IN_FAULT_VALUES[case_id])]

    def test_an_unreadable_schema_prints_the_fixed_notice_and_no_path(
        self, tmp_path, opted_in_account, state_folder, monkeypatch, capsys,
    ):
        missing_schema = tmp_path / "zqmissingschema" / "config-keys.psv"
        monkeypatch.setattr(_config, "_SCHEMA_FILE", missing_schema)

        outcome = _run(capsys)

        self._assert_refused(outcome, 2, state_folder)
        assert outcome.err.splitlines() == [_CONFIG_READER_NOTICE, _opt_in_fault_line(1, "schema unreadable")]
        assert "zqmissingschema" not in outcome.err

    def test_a_malformed_opted_in_ledger_exits_one(self, opted_in_account, state_folder, capsys):
        pr_cost_ledger._pr_cost_ledger_path(config_dir_override=opted_in_account).write_text("not a ledger\n")

        self._assert_refused(_run(capsys), 1, state_folder)

    def test_a_ledger_path_that_cannot_be_statted_is_not_taken_for_a_missing_file(
        self, opted_in_account, state_folder, capsys,
    ):
        ledger_path = pr_cost_ledger._pr_cost_ledger_path(config_dir_override=opted_in_account)
        ledger_path.unlink()
        ledger_path.symlink_to(ledger_path)

        outcome = _run(capsys)

        self._assert_refused(outcome, 1, state_folder)
        assert "no pr-cost ledger file" not in outcome.err

    def test_a_malformed_machine_id_exits_one_naming_the_account_and_no_path(
        self, opted_in_account, state_folder, capsys,
    ):
        (opted_in_account / "machine-id").write_text("not-a-machine-id")

        outcome = _run(capsys)

        self._assert_refused(outcome, 1, state_folder)
        assert outcome.err == (
            "routing-study: account-1 does not hold a well-formed machine identity -- delete it to mint a new one"
            " (existing rows will then read as a different machine)\n"
        )
        assert not state_folder.exists()

    @pytest.mark.parametrize(
        "failed_outcome", [outcome for outcome in ledger_common._PublishOutcome if outcome.name != "CREATED"],
        ids=lambda outcome: outcome.name.lower(),
    )
    def test_a_publish_failure_prints_the_refusal_and_no_stdout_line(
        self, opted_in_account, state_folder, monkeypatch, capsys, failed_outcome,
    ):
        monkeypatch.setattr(ledger_common, "_publish_new_file", lambda *args: failed_outcome)

        outcome = _run(capsys)

        self._assert_refused(outcome, 2, state_folder)
        assert outcome.err.splitlines() == [_publish_refusal(_run_file_name(_MACHINE_A_LABEL, 1))]

    def test_a_state_folder_that_cannot_be_created_exits_four_with_its_strerror_alone(
        self, tmp_path, opted_in_account, state_folder, capsys,
    ):
        (tmp_path / _HOME_SENTINEL).mkdir()
        (tmp_path / _HOME_SENTINEL / ".local").write_text("a file where a folder is needed")

        outcome = _run(capsys)

        self._assert_refused(outcome, 4, state_folder)
        assert outcome.err == f"routing-study: I/O error: {os.strerror(errno.ENOTDIR)}\n"

    def test_an_io_error_prints_its_strerror_and_no_file_name(self, opted_in_account, state_folder, monkeypatch, capsys):
        def raise_io_error(*args):
            raise OSError(errno.EACCES, "Permission denied", "zqmarkerfile")

        monkeypatch.setattr(routing_study, "_study_prs", raise_io_error)

        outcome = _run(capsys)

        self._assert_refused(outcome, 4, state_folder)
        assert outcome.err == "routing-study: I/O error: Permission denied\n"

    def test_an_unexpected_error_names_its_type_and_frame_only(self, opted_in_account, state_folder, monkeypatch, capsys):
        def raise_marker(*args):
            raise RuntimeError("zqmarkerfile")

        monkeypatch.setattr(routing_study, "_study_prs", raise_marker)

        outcome = _run(capsys)

        self._assert_refused(outcome, 4, state_folder)
        assert outcome.err == (
            "routing-study: unexpected error; no traceback is printed because it can name a path"
            " (RuntimeError in raise_marker)\n"
        )
