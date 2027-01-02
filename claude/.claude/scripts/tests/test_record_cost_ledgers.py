"""Tests for record-cost-ledgers.py.

Each test's copied tree has no transcript_analysis package, so a script that imports the package fails.
"""
from __future__ import annotations

import json
import shutil
import signal
import stat
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from config_rows import append_config_rows
from helpers import HOOKS_DIR, SCRIPTS_DIR, init_git_repo_with_commit
from transcript_analysis import cli

from ._git_worktree_helpers import _INHERITED_GIT_VARIABLES, _clean_env, _git, _init_repo
from ._pr_cost_helpers import _opt_in_pr_cost, _revoke_pr_cost_opt_in

# Writes to both streams without flushing, so their order survives only in an unbuffered process.
_STUB_TRANSCRIPT_ANALYSIS = """\
import json
import os
import sys

with open(os.path.join(os.environ["CLAUDE_CONFIG_DIR"], "ledger-runs", ".gitignore")) as ignore_file:
    ignore_rule = ignore_file.read()
with open(os.environ["STUB_CALLS"], "a") as calls:
    call = {"argv": sys.argv[1:], "cwd": os.getcwd(), "env": sorted(os.environ), "stdin": sys.stdin.read()}
    call["ignore_rule"] = ignore_rule
    calls.write(json.dumps(call) + "\\n")
sys.stdout.write("out one\\n")
sys.stderr.write("warning two\\n")
sys.stdout.write("unfinished three")
if "STUB_SIGNAL" in os.environ:
    os.kill(os.getpid(), int(os.environ["STUB_SIGNAL"]))
sys.exit(int(os.environ.get("STUB_EXIT", "0")))
"""


class _CopiedScript:
    def __init__(self, tmp_path: Path) -> None:
        self.tmp_path = tmp_path
        self.config_dir = tmp_path / "config"
        self.hooks_dir = tmp_path / "tree" / "hooks"
        self.scripts_dir = tmp_path / "tree" / "scripts"
        self.calls_file = tmp_path / "stub-calls.jsonl"
        self.hooks_dir.mkdir(parents=True)
        self.scripts_dir.mkdir()
        for name in ("record-cost-ledgers.py", "_config.py", "_config_dir.py"):
            shutil.copy(SCRIPTS_DIR / name, self.scripts_dir / name)
        shutil.copy(HOOKS_DIR / "config-keys.psv", self.hooks_dir / "config-keys.psv")
        (self.scripts_dir / "transcript-analysis.py").write_text(_STUB_TRANSCRIPT_ANALYSIS)

    def run(
        self, directory: Path, *, cwd: Path | None = None, umask: int = -1, **env_overrides: str
    ) -> subprocess.CompletedProcess[str]:
        env = _clean_env(
            **{
                "HOME": str(self.tmp_path / "home"),
                "CLAUDE_CONFIG_DIR": str(self.config_dir),
                "STUB_CALLS": str(self.calls_file),
                "PYTHONUNBUFFERED": None,
                **env_overrides,
            }
        )
        return subprocess.run(
            [sys.executable, str(self.scripts_dir / "record-cost-ledgers.py"), str(directory)],
            cwd=cwd or self.tmp_path, env=env, umask=umask, capture_output=True, text=True, input="typed\n",
        )

    def stub_calls(self) -> list[dict]:
        if not self.calls_file.exists():
            return []
        return [json.loads(line) for line in self.calls_file.read_text().splitlines()]

    def run_files(self) -> list[Path]:
        return [path for path in (self.config_dir / "ledger-runs").iterdir() if path.name != ".gitignore"]


@pytest.fixture
def script(tmp_path: Path) -> _CopiedScript:
    return _CopiedScript(tmp_path)


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    path = tmp_path / "repo"
    _init_repo(path)
    return path


def _assert_refused_without_starting(
    script: _CopiedScript, result: subprocess.CompletedProcess[str], message: str
) -> None:
    assert result.returncode == 1, result.stderr
    assert message in result.stderr
    assert "Traceback" not in result.stderr
    assert script.stub_calls() == []
    assert not (script.config_dir / "ledger-runs").is_dir()


class TestOptIn:
    def test_starts_nothing_when_only_another_declared_account_is_opted_in(self, script, repo, tmp_path):
        other_config_dir = tmp_path / "other-config"
        (other_config_dir / "projects").mkdir(parents=True)
        _opt_in_pr_cost(other_config_dir)
        roots_file = tmp_path / "transcript-config-dirs"
        roots_file.write_text(f"{other_config_dir}\n")
        _revoke_pr_cost_opt_in(script.config_dir)

        result = script.run(repo, TRANSCRIPT_CONFIG_DIRS_FILE=str(roots_file))

        assert result.returncode == 0, result.stderr
        assert script.stub_calls() == []
        assert not (script.config_dir / "ledger-runs").exists()

    @pytest.mark.parametrize(
        "rows",
        [
            pytest.param('pr_cost_recording = "true"\n', id="key reads as off"),
            pytest.param('pr_cost_recording = true\npr_cost_recording = "false"\n', id="key reads as on"),
        ],
    )
    def test_refuses_an_unusable_opt_in(self, script, repo, rows):
        append_config_rows(script.config_dir, rows)

        result = script.run(repo)

        _assert_refused_without_starting(
            script, result, "record-cost-ledgers: cannot use the opt-in (pr_cost_recording) -- see docs/pr-cost.md"
        )

    def test_refuses_when_the_schema_file_is_missing(self, script, repo):
        _opt_in_pr_cost(script.config_dir)
        (script.hooks_dir / "config-keys.psv").unlink()

        result = script.run(repo)

        _assert_refused_without_starting(
            script, result, "record-cost-ledgers: cannot read the schema for pr_cost_recording"
        )

    def test_refuses_a_relative_config_directory(self, script, repo):
        result = script.run(repo, CLAUDE_CONFIG_DIR="relative-config")

        _assert_refused_without_starting(
            script, result, "record-cost-ledgers: CLAUDE_CONFIG_DIR must be an absolute path"
        )


class TestRun:
    def test_records_for_the_given_directory_whatever_the_git_variables_and_starting_directory(
        self, script, repo, tmp_path
    ):
        _opt_in_pr_cost(script.config_dir)
        other_repo = tmp_path / "other-repo"
        _init_repo(other_repo)
        elsewhere = tmp_path / "elsewhere"
        elsewhere.mkdir()
        git_variables = dict.fromkeys(_INHERITED_GIT_VARIABLES, str(other_repo / ".git"))
        ledger_path = str(tmp_path / "ledger.tsv")

        result = script.run(repo, cwd=elsewhere, PR_COST_LEDGER_PATH=ledger_path, **git_variables)

        assert result.returncode == 0, result.stderr
        (run_file,) = script.run_files()
        lines = run_file.read_text().splitlines()
        first_line = json.loads(lines[0])
        assert first_line["directory"] == str(repo)
        assert first_line["git_common_dir"] == str(repo / ".git")
        started_at = datetime.fromisoformat(first_line["started_at"])
        ended_at = datetime.fromisoformat(json.loads(lines[-1])["ended_at"])
        assert started_at.utcoffset() == timedelta(0)
        assert ended_at.utcoffset() == timedelta(0)
        assert run_file.name.split("-")[1] == f"{started_at:%Y%m%dT%H%M%SZ}"
        assert "warning two" in lines
        assert json.loads(lines[-1])["exit_code"] == 0
        (call,) = script.stub_calls()
        assert call["cwd"] == str(repo)
        assert call["stdin"] == ""
        assert not set(git_variables) & set(call["env"])
        assert "PR_COST_LEDGER_PATH" in call["env"]
        assert call["ignore_rule"] == "*\n"
        assert first_line["command"][-len(call["argv"]):] == call["argv"]
        args = cli.build_parser().parse_args(call["argv"])
        assert (args.subcommand, args.record, args.all_accounts, args.this_repo) == ("pr-cost", True, True, True)

    @pytest.mark.parametrize(
        ("stub_env", "exit_code"),
        [
            pytest.param({"STUB_EXIT": "2"}, 2, id="exit status"),
            pytest.param({"STUB_SIGNAL": str(int(signal.SIGKILL))}, -int(signal.SIGKILL), id="signal"),
        ],
    )
    def test_keeps_the_output_in_order_and_records_a_failure(self, script, repo, stub_env, exit_code):
        _opt_in_pr_cost(script.config_dir)

        result = script.run(repo, **stub_env)

        assert result.returncode == 1, result.stderr
        (run_file,) = script.run_files()
        assert str(run_file) in result.stderr
        lines = run_file.read_text().splitlines()
        assert json.loads(lines[0])["directory"] == str(repo)
        assert lines[1:-1] == ["out one", "warning two", "unfinished three"]
        assert json.loads(lines[-1])["exit_code"] == exit_code


class TestRunFiles:
    def test_are_private_kept_and_ignored_by_a_repository_holding_the_config_directory(self, script, repo, tmp_path):
        home_repo = tmp_path / "home-repo"
        _init_repo(home_repo)
        script.config_dir = home_repo / "config"
        _opt_in_pr_cost(script.config_dir)
        runs_dir = script.config_dir / "ledger-runs"

        first = script.run(repo, umask=0, STUB_EXIT="1")
        (runs_dir / ".gitignore").unlink()
        second = script.run(repo, umask=0, STUB_EXIT="1")

        assert (first.returncode, second.returncode) == (1, 1), second.stderr
        assert len(script.run_files()) == 2
        assert stat.S_IMODE(runs_dir.stat().st_mode) == 0o700
        assert {stat.S_IMODE(path.stat().st_mode) for path in runs_dir.iterdir()} == {0o600}
        status = _git(home_repo, "-c", "core.excludesFile=/dev/null", "status", "--porcelain", "--untracked-files=all")
        assert "config/claude-config.toml" in status
        assert "ledger-runs/" not in status

    def test_share_a_name_key_across_worktrees_of_one_repository_only(self, script, tmp_path):
        _opt_in_pr_cost(script.config_dir)
        main_checkout = init_git_repo_with_commit(tmp_path / "main-checkout")
        subdirectory = main_checkout / "subdirectory"
        subdirectory.mkdir()
        linked_worktree = tmp_path / "linked-worktree"
        _git(main_checkout, "worktree", "add", "-q", "-b", "side", str(linked_worktree))
        second_repo = tmp_path / "second-repo"
        _init_repo(second_repo)

        for directory in (subdirectory, linked_worktree, second_repo):
            result = script.run(Path("."), cwd=directory)
            assert result.returncode == 0, result.stderr

        key_by_directory = {
            json.loads(path.read_text().splitlines()[0])["directory"]: path.name.split("-")[0]
            for path in script.run_files()
        }
        assert key_by_directory[str(subdirectory)] == key_by_directory[str(linked_worktree)]
        assert key_by_directory[str(second_repo)] != key_by_directory[str(subdirectory)]


class TestFailureBeforeTheRun:
    @pytest.mark.parametrize("exists", [True, False], ids=["outside any repository", "missing"])
    def test_refuses_a_directory_git_cannot_answer_for(self, script, tmp_path, exists):
        _opt_in_pr_cost(script.config_dir)
        directory = tmp_path / "no-repository"
        if exists:
            directory.mkdir()

        result = script.run(directory)

        _assert_refused_without_starting(script, result, "record-cost-ledgers: cannot find the git repository of")

    def test_refuses_a_file_where_the_run_directory_belongs(self, script, repo):
        _opt_in_pr_cost(script.config_dir)
        (script.config_dir / "ledger-runs").write_text("")

        result = script.run(repo)

        _assert_refused_without_starting(script, result, "record-cost-ledgers: cannot run pr-cost or keep its output")
