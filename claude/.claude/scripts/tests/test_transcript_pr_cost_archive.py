"""pr-cost's archive seam: a refusing archive ends a run before any `gh` call, and `--all-accounts --record` skips the
refusing account instead."""
import subprocess
from datetime import UTC, datetime

import pytest
from transcript_analysis import ledger_common, pr_cost, pr_cost_ledger, scope

from ._pr_cost_helpers import (
    _REMOVED_SLUG,
    _enable_pr_cost,
    _fake_pr_cost_subprocess_run,
    _ledger_rows,
    _merged_pr,
    _opt_in_pr_cost,
    _pr_cost_args,
    _sample_pr_cost_row,
    _stub_repo_slugs,
)
from ._transcript_archive_helpers import (
    UNREADABLE_CAUSE,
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


def _live_session(root) -> None:
    write_live_session(
        root.parent, _SLUG, "sess", [_priced("claude-sonnet-5", input=1_000_000, branch="feature-a")],
    )


def _link_archive_account_directory(home, config_dir, tmp_path) -> None:
    write_archive_file(home, config_dir, f"{_SLUG}/s.jsonl", [{"type": "user"}])
    link_account_directory(home, config_dir, tmp_path / f"elsewhere_{config_dir.name}")


def _seed_ledger(config_dir) -> bytes:
    ledger_path = config_dir / "pr-cost-ledger.tsv"
    pr_cost_ledger._write_pr_cost_ledger_file(ledger_path, [_sample_pr_cost_row(repo="owner/repo", pr_number=1, machine="ci1")])
    return ledger_path.read_bytes()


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
            monkeypatch.setattr(scope, "_archive_home", lambda: "relative-home")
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
        assert f"recorded {recorded} of 2 declared accounts (0 not opted in, {len(refusals)} skipped)" in captured.out

    @pytest.mark.parametrize("skip_reason", ["not-opted-in", "ledger-inside-a-git-working-tree"])
    def test_an_account_another_check_skips_never_reaches_the_archive_skip_or_sets_the_exit_status(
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

        pr_cost._pr_cost_report(_pr_cost_args(record=True, all_accounts=True), _NOW, roots)

        captured = capsys.readouterr()
        assert UNREADABLE_CAUSE not in captured.err
        recorded_rows = pr_cost_ledger._parse_pr_cost_ledger_file_text(
            (recording_config_dir / "pr-cost-ledger.tsv").read_text(),
        )
        assert len(recorded_rows) == 1
        if skip_reason == "not-opted-in":
            assert "account-2 is not opted in (pr_cost_recording)" in captured.err
            assert "recorded 1 of 2 declared accounts (1 not opted in, 0 skipped)" in captured.out
        else:
            assert "ledger path is inside a git working tree" in captured.err
            assert "recorded 1 of 2 declared accounts (0 not opted in, 1 skipped)" in captured.out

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
        call_log: list[list[str]] = []
        monkeypatch.setattr(
            subprocess, "run", _fake_pr_cost_subprocess_run(merged_prs=[_merged_pr(1, "feature-a")], call_log=call_log),
        )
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
