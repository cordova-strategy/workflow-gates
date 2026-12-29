"""pr-cost's archive seam: a refusing archive ends a run before any `gh` call, and `--all-accounts --record` skips the
refusing account instead. `--record` reads no transcript of an account that another check stops."""
import subprocess
from datetime import UTC, datetime
from pathlib import Path

import pytest
from config_rows import append_config_rows
from transcript_analysis import ledger_common, pr_cost, pr_cost_ledger, session_scan

from ._pr_cost_helpers import (
    _LEGACY_PR_COST_OPT_IN_FILENAME,
    _MAIN_SLUG,
    _REMOVED_SLUG,
    _all_accounts_summary_line,
    _enable_pr_cost,
    _fake_pr_cost_subprocess_run,
    _ledger_rows,
    _merged_pr,
    _not_opted_in_skip_line,
    _opt_in_pr_cost,
    _pr_cost_args,
    _sample_pr_cost_row,
    _stub_repo_slugs,
)
from ._pr_cost_record_helpers import _stub_merged_prs
from ._routing_guard_helpers import _install_path_spies
from ._transcript_archive_helpers import (
    UNREADABLE_CAUSE,
    account_directory_for,
    build_archive_home,
    link_account_directory,
    pr_cost_skip_line,
    refusal_line,
    spy_on_parsed_reads,
    write_archive_file,
    write_live_session,
)
from .conftest import _priced, _two_declared_roots

_NOW = datetime(2026, 8, 10, tzinfo=UTC)
_SLUG = "-home-user-testrepo"


def _live_session(root, slug: str = _SLUG) -> None:
    write_live_session(
        root.parent, slug, "sess", [_priced("claude-sonnet-5", input=1_000_000, branch="feature-a")],
    )


def _link_archive_account_directory(home, config_dir, tmp_path) -> None:
    write_archive_file(home, config_dir, f"{_SLUG}/s.jsonl", [{"type": "user"}])
    link_account_directory(home, config_dir, tmp_path / f"elsewhere_{config_dir.name}")


def _seed_ledger(config_dir) -> bytes:
    ledger_path = config_dir / "pr-cost-ledger.tsv"
    pr_cost_ledger._write_pr_cost_ledger_file(ledger_path, [_sample_pr_cost_row(repo="owner/repo", pr_number=1, machine="ci1")])
    return ledger_path.read_bytes()


def _make_opt_in_unusable(config_dir, *, beside_legacy_file: bool) -> None:
    """The reader rejects a quoted boolean, so the key falls back to the legacy file.
    It reads on beside that file and off without it.
    """
    append_config_rows(config_dir, 'pr_cost_recording = "false"\n')
    if beside_legacy_file:
        (config_dir / _LEGACY_PR_COST_OPT_IN_FILENAME).touch()


def _paths_under(paths, directory: Path) -> list[object]:
    return [path for path in paths if Path(path).is_relative_to(directory)]


class TestPrCostArchive:
    @pytest.mark.parametrize(
        ("scenario", "root_state", "refusals"),
        [
            ("linked-account-directory", "marked", {2: "unreadable"}),
            ("unmarked-root", "empty", {1: "unmounted", 2: "unmounted"}),
            ("relative-home", "marked", {1: "unresolvable", 2: "unresolvable"}),
        ],
    )
    def test_all_accounts_record_skips_each_opted_in_account_whose_archive_refuses_and_exits_one_after_the_summary(
        self, tmp_path, monkeypatch, capsys, scenario, root_state, refusals,
    ):
        roots = _two_declared_roots(tmp_path, monkeypatch)
        config_dirs = {1: roots[0].parent, 2: roots[1].parent}
        home = build_archive_home(tmp_path, monkeypatch, root_state)
        if scenario == "linked-account-directory":
            _link_archive_account_directory(home, config_dirs[2], tmp_path)
        if scenario == "relative-home":
            monkeypatch.setattr(session_scan, "_archive_home", lambda: "relative-home")
        _live_session(roots[0])
        ledger_bytes_before = {}
        for ordinal, config_dir in config_dirs.items():
            if ordinal in refusals:
                _opt_in_pr_cost(config_dir)
                ledger_bytes_before[ordinal] = _seed_ledger(config_dir)
            else:
                _enable_pr_cost(config_dir)
        monkeypatch.setattr(
            subprocess, "run", _fake_pr_cost_subprocess_run(merged_prs=[_merged_pr(1, "feature-a")]),
        )

        with pytest.raises(SystemExit) as exit_info:
            pr_cost._pr_cost_report(_pr_cost_args(record=True, all_accounts=True), _NOW, roots)

        captured = capsys.readouterr()
        assert exit_info.value.code == 1
        for ordinal, outcome in refusals.items():
            assert pr_cost_skip_line(ordinal, outcome) in captured.err
            assert (config_dirs[ordinal] / "pr-cost-ledger.tsv").read_bytes() == ledger_bytes_before[ordinal]
            assert not (config_dirs[ordinal] / ledger_common._MACHINE_IDENTITY_FILENAME).exists()
        for ordinal in set(config_dirs) - set(refusals):
            recorded_rows = pr_cost_ledger._parse_pr_cost_ledger_file_text(
                (config_dirs[ordinal] / "pr-cost-ledger.tsv").read_text(),
            )
            assert len(recorded_rows) == 1
        recorded = 2 - len(refusals)
        assert _all_accounts_summary_line(recorded, 2, 0, len(refusals)) in captured.out

    @pytest.mark.parametrize("skip_reason", ["not-opted-in", "ledger-inside-a-git-working-tree"])
    def test_an_account_another_check_skips_never_reaches_the_archive_skip_and_only_the_git_tree_skip_exits_one(
        self, tmp_path, monkeypatch, capsys, skip_reason,
    ):
        roots = _two_declared_roots(tmp_path, monkeypatch)
        recording_config_dir, skipped_config_dir = roots[0].parent, roots[1].parent
        home = build_archive_home(tmp_path, monkeypatch)
        write_archive_file(home, recording_config_dir, f"{_SLUG}/s.jsonl", [{"type": "user"}])
        _link_archive_account_directory(home, skipped_config_dir, tmp_path)
        _live_session(roots[0])
        _enable_pr_cost(recording_config_dir)
        if skip_reason == "ledger-inside-a-git-working-tree":
            _opt_in_pr_cost(skipped_config_dir)
            skipped_ledger_path = skipped_config_dir / "pr-cost-ledger.tsv"
            monkeypatch.setattr(
                ledger_common, "_ledger_path_is_git_tracked", lambda ledger_path, command: ledger_path == skipped_ledger_path,
            )
        monkeypatch.setattr(
            subprocess, "run", _fake_pr_cost_subprocess_run(merged_prs=[_merged_pr(1, "feature-a")]),
        )
        args = _pr_cost_args(record=True, all_accounts=True)

        if skip_reason == "not-opted-in":
            pr_cost._pr_cost_report(args, _NOW, roots)
        else:
            with pytest.raises(SystemExit) as exit_info:
                pr_cost._pr_cost_report(args, _NOW, roots)
            assert exit_info.value.code == 1

        captured = capsys.readouterr()
        assert UNREADABLE_CAUSE not in captured.err
        recorded_rows = pr_cost_ledger._parse_pr_cost_ledger_file_text(
            (recording_config_dir / "pr-cost-ledger.tsv").read_text(),
        )
        assert len(recorded_rows) == 1
        if skip_reason == "not-opted-in":
            assert _not_opted_in_skip_line(2) in captured.err
            assert _all_accounts_summary_line(1, 2, 1, 0) in captured.out
        else:
            assert "ledger path is inside a git working tree" in captured.err
            assert _all_accounts_summary_line(1, 2, 0, 1) in captured.out

    def test_all_accounts_record_lists_and_parses_nothing_of_an_account_that_is_not_opted_in(
        self, tmp_path, monkeypatch, capsys,
    ):
        roots = _two_declared_roots(tmp_path, monkeypatch)
        recording_config_dir, skipped_config_dir = roots[0].parent, roots[1].parent
        home = build_archive_home(tmp_path, monkeypatch)
        for config_dir in (recording_config_dir, skipped_config_dir):
            write_live_session(config_dir, _MAIN_SLUG, "sess", [_priced("claude-sonnet-5", input=1, branch="feature-a")])
            write_archive_file(
                home, config_dir, f"{_REMOVED_SLUG}/gone.jsonl",
                [_priced("claude-sonnet-5", input=1, branch="feature-a")],
            )
        _enable_pr_cost(recording_config_dir)
        _stub_repo_slugs(monkeypatch)
        monkeypatch.setattr(subprocess, "run", _fake_pr_cost_subprocess_run(merged_prs=[_merged_pr(1, "feature-a")]))
        listed = _install_path_spies(monkeypatch).listed
        parsed_reads = spy_on_parsed_reads(monkeypatch)

        pr_cost._pr_cost_report(_pr_cost_args(projects=None, record=True, all_accounts=True), _NOW, roots)

        captured = capsys.readouterr()
        for reads in (listed, parsed_reads):
            assert _paths_under(reads, skipped_config_dir / "projects") == []
            assert _paths_under(reads, account_directory_for(home, skipped_config_dir)) == []
            assert _paths_under(reads, recording_config_dir / "projects")
            assert _paths_under(reads, account_directory_for(home, recording_config_dir))
        assert _not_opted_in_skip_line(2) in captured.err
        assert _all_accounts_summary_line(1, 2, 1, 0) in captured.out
        assert len(_ledger_rows(recording_config_dir / "pr-cost-ledger.tsv")) == 1
        assert not (skipped_config_dir / "pr-cost-ledger.tsv").exists()

    @pytest.mark.parametrize(
        "skip_reason",
        ["ledger-inside-a-git-working-tree", "unusable-beside-the-legacy-file", "unusable-without-the-legacy-file"],
    )
    def test_all_accounts_record_reads_nothing_of_an_account_it_skips_with_exit_one(
        self, tmp_path, monkeypatch, capsys, skip_reason,
    ):
        roots = _two_declared_roots(tmp_path, monkeypatch)
        skipped_config_dir, recording_config_dir = roots[0].parent, roots[1].parent
        home = build_archive_home(tmp_path, monkeypatch)
        _live_session(roots[0], _MAIN_SLUG)
        _live_session(roots[1], _MAIN_SLUG)
        write_archive_file(home, skipped_config_dir, f"{_REMOVED_SLUG}/gone.jsonl", [{"type": "user"}])
        _enable_pr_cost(recording_config_dir)
        _stub_repo_slugs(monkeypatch)
        if skip_reason == "ledger-inside-a-git-working-tree":
            _opt_in_pr_cost(skipped_config_dir)
            skipped_ledger_path = skipped_config_dir / "pr-cost-ledger.tsv"
            monkeypatch.setattr(
                ledger_common, "_ledger_path_is_git_tracked", lambda ledger_path, command: ledger_path == skipped_ledger_path,
            )
            expected_line = "pr-cost: account-1's ledger path is inside a git working tree -- skipped"
        else:
            _make_opt_in_unusable(skipped_config_dir, beside_legacy_file=skip_reason == "unusable-beside-the-legacy-file")
            expected_line = "pr-cost: account-1's opt-in (pr_cost_recording) cannot be used -- skipped"
        monkeypatch.setattr(subprocess, "run", _fake_pr_cost_subprocess_run(merged_prs=[_merged_pr(1, "feature-a")]))
        listed = _install_path_spies(monkeypatch).listed
        parsed_reads = spy_on_parsed_reads(monkeypatch)

        with pytest.raises(SystemExit) as exit_info:
            pr_cost._pr_cost_report(_pr_cost_args(projects=None, record=True, all_accounts=True), _NOW, roots)

        captured = capsys.readouterr()
        assert exit_info.value.code == 1
        for reads in (listed, parsed_reads):
            assert _paths_under(reads, skipped_config_dir / "projects") == []
            assert _paths_under(reads, account_directory_for(home, skipped_config_dir)) == []
            assert _paths_under(reads, recording_config_dir / "projects")
        assert expected_line in captured.err
        assert _all_accounts_summary_line(1, 2, 0, 1) in captured.out
        assert len(_ledger_rows(recording_config_dir / "pr-cost-ledger.tsv")) == 1
        assert not (skipped_config_dir / "pr-cost-ledger.tsv").exists()

    @pytest.mark.parametrize(
        "opt_in_state", ["not-opted-in", "unusable-beside-the-legacy-file", "unusable-without-the-legacy-file"],
    )
    def test_single_account_record_parses_no_transcript_and_exits_one_without_a_usable_opt_in(
        self, tmp_path, monkeypatch, capsys, opt_in_state,
    ):
        roots = _two_declared_roots(tmp_path, monkeypatch)
        config_dir = roots[0].parent
        build_archive_home(tmp_path, monkeypatch)
        _live_session(roots[0])
        if opt_in_state == "not-opted-in":
            expected_line = "pr-cost: --record is not opted in (pr_cost_recording) -- see docs/pr-cost.md"
        else:
            _make_opt_in_unusable(config_dir, beside_legacy_file=opt_in_state == "unusable-beside-the-legacy-file")
            expected_line = "pr-cost: --record cannot use the opt-in (pr_cost_recording) -- see docs/pr-cost.md"
        monkeypatch.setattr(subprocess, "run", _fake_pr_cost_subprocess_run(merged_prs=[_merged_pr(1, "feature-a")]))
        parsed_reads = spy_on_parsed_reads(monkeypatch)

        with pytest.raises(SystemExit) as exit_info:
            pr_cost._pr_cost_report(_pr_cost_args(record=True), _NOW, roots[:1])

        captured = capsys.readouterr()
        assert exit_info.value.code == 1
        assert parsed_reads == []
        assert expected_line in captured.err.splitlines()
        assert not (config_dir / "pr-cost-ledger.tsv").exists()

    def test_the_default_repo_scope_reads_a_removed_worktree_that_only_the_archive_holds(
        self, tmp_path, monkeypatch,
    ):
        config_dir = tmp_path / "acct-a"
        root = config_dir / "projects"
        root.mkdir(parents=True)
        monkeypatch.setenv("TRANSCRIPT_CONFIG_DIRS_FILE", str(tmp_path / "no-declared-roots"))
        _enable_pr_cost(config_dir)
        _stub_repo_slugs(monkeypatch)
        home = build_archive_home(tmp_path, monkeypatch)
        write_archive_file(
            home, config_dir, f"{_REMOVED_SLUG}/gone.jsonl",
            [_priced("claude-sonnet-5", input=2_000_000, branch="feature-a", ts="2026-05-20T10:00:00.000Z")],
        )
        monkeypatch.setattr(subprocess, "run", _fake_pr_cost_subprocess_run(merged_prs=[_merged_pr(1, "feature-a")]))

        pr_cost._pr_cost_report(_pr_cost_args(projects=None, record=True), _NOW, [root])

        (row,) = _ledger_rows(config_dir / "pr-cost-ledger.tsv")
        assert row["capture_scope"] == pr_cost_ledger._PR_COST_CAPTURE_SCOPE_REPO
        assert row["input_tokens"] == 2_000_000
        assert row["input_usd"] == pytest.approx(4.0)
        assert row["session_count"] == 1

    @pytest.mark.parametrize("run_shape", ["single-account-record", "two-account-read"])
    def test_every_other_run_refuses_before_any_gh_call_or_read(self, tmp_path, monkeypatch, capsys, run_shape):
        roots = _two_declared_roots(tmp_path, monkeypatch)
        build_archive_home(tmp_path, monkeypatch, "empty")
        _live_session(roots[0])
        ledger_bytes = _seed_ledger(roots[0].parent)
        call_log = _stub_merged_prs(monkeypatch, _merged_pr(1, "feature-a"))
        parsed_reads = spy_on_parsed_reads(monkeypatch)
        if run_shape == "single-account-record":
            args, scanned_roots = _pr_cost_args(record=True), roots[:1]
        else:
            args, scanned_roots = _pr_cost_args(all_accounts=True), roots

        with pytest.raises(SystemExit) as exit_info:
            pr_cost._pr_cost_report(args, _NOW, scanned_roots)

        captured = capsys.readouterr()
        assert exit_info.value.code == 1
        assert captured.err == refusal_line("unmounted") + "\n"
        assert captured.out == ""
        assert [command for command in call_log if command[0] == "gh"] == []
        assert parsed_reads == []
        assert (roots[0].parent / "pr-cost-ledger.tsv").read_bytes() == ledger_bytes
