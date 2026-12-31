#!/usr/bin/env python3
"""record-cost-ledgers.py <directory>: run `pr-cost --record` for the repository that holds <directory>.

docs/scripts.md describes the exit codes and the run files.

Imports no transcript_analysis module, so that a package that fails to import is recorded in a run file.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path

import _config
from _config_dir import config_dir

_OPT_IN_KEY = "pr_cost_recording"
# Removed so that the given directory alone decides which repository git works on.
_GIT_LOCATION_VARIABLES = ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE")


def _refuse(reason: str) -> int:
    print(f"record-cost-ledgers: {reason}", file=sys.stderr)
    return 1


def _private_opener(path: str, flags: int) -> int:
    return os.open(path, flags, 0o600)


def _record(directory: str, git_common_dir: str, runs_dir: Path, environment: dict[str, str]) -> int:
    runs_dir.mkdir(mode=0o700, exist_ok=True)
    # Written on every run, so that a repository holding the config directory never picks up a run file.
    with open(runs_dir / ".gitignore", "w", opener=_private_opener) as ignore_file:
        ignore_file.write("*\n")
    repository_key = hashlib.sha256(os.fsencode(git_common_dir)).hexdigest()[:16]
    started_at = datetime.now(UTC)
    command = [
        sys.executable, "-u", str(Path(__file__).resolve().parent / "transcript-analysis.py"),
        "pr-cost", "--record", "--all-accounts", "--this-repo",
    ]
    # mkstemp creates a file that only its owner can read, under a name no other run holds.
    descriptor, run_path = tempfile.mkstemp(
        prefix=f"{repository_key}-{started_at:%Y%m%dT%H%M%SZ}-", suffix=".log", dir=runs_dir
    )
    with open(descriptor, "w", encoding="utf-8") as run_file:
        first_line = {
            "directory": os.path.abspath(directory),
            "git_common_dir": git_common_dir,
            "command": command,
            "started_at": started_at.isoformat(),
        }
        run_file.write(json.dumps(first_line) + "\n")
        run_file.flush()
        # No timeout: each git call, gh call and ledger-lock wait inside pr-cost has its own limit.
        exit_code = subprocess.run(
            command, cwd=directory, env=environment, stdin=subprocess.DEVNULL, stdout=run_file, stderr=run_file,
        ).returncode
        last_line = {"ended_at": datetime.now(UTC).isoformat(), "exit_code": exit_code}
        # The leading newline ends a line that pr-cost left unfinished.
        run_file.write("\n" + json.dumps(last_line) + "\n")
    if exit_code != 0:
        print(f"record-cost-ledgers: pr-cost exited {exit_code}, output in {run_path}", file=sys.stderr)
    return exit_code


def main() -> int:
    parser = argparse.ArgumentParser(description="Record PR cost for one repository and keep the run's output.")
    parser.add_argument("directory", help="a directory inside the repository to record")
    directory = parser.parse_args().directory

    try:
        account_dir = config_dir()
        enabled = _config.config_enabled(_OPT_IN_KEY, config_dir_override=account_dir)
        unusable = _config.opt_in_unusable(_OPT_IN_KEY, account_dir)
    except ValueError as exc:
        return _refuse(str(exc))
    except KeyError:
        return _refuse(f"cannot read the schema for {_OPT_IN_KEY}")
    # Before the off case, because a bad line that the reader passes over can make the key read as off.
    if unusable:
        return _refuse(f"cannot use the opt-in ({_OPT_IN_KEY}) -- see docs/pr-cost.md")
    if not enabled:
        return 0

    environment = {name: value for name, value in os.environ.items() if name not in _GIT_LOCATION_VARIABLES}
    try:
        # The same limit scope.py puts on its local git calls.
        git_output = subprocess.run(
            ["git", "rev-parse", "--path-format=absolute", "--git-common-dir"],
            cwd=directory, env=environment, stdout=subprocess.PIPE, check=True, timeout=10,
        ).stdout
    except (OSError, subprocess.SubprocessError) as exc:
        return _refuse(f"cannot find the git repository of {directory!r}: {exc}")
    git_common_dir = os.fsdecode(git_output.removesuffix(b"\n"))

    try:
        exit_code = _record(directory, git_common_dir, account_dir / "ledger-runs", environment)
    except OSError as exc:
        return _refuse(f"cannot run pr-cost or keep its output: {exc}")
    return 0 if exit_code == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
