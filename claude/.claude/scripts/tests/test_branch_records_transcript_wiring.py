"""Wiring tests for the transcript copy: `branch_records_status` and `branch_records_archive_worktree` in _branch-records-lib.sh.

The copy's own input matrix is in test_branch_records_transcript_archive.py, which calls the step directly.
These cases hold what only the public functions decide: where the config directory comes from, that the copy
runs before the snapshot lookup and not with the key off, and that a failed copy leaves no snapshot.
"""
from __future__ import annotations

import os
from pathlib import Path

import pytest

from . import _branch_records_helpers as records_helpers
from ._branch_records_helpers import (
    FIND_FAILS_AFTER_LISTING_BODY,
    SENTINEL_NAME,
    account_directory,
    archive_root,
    archived_files,
    build_archive_env,
    env_with_shims,
    make_archive_worktree,
    project_slug,
    quoted_archive_arguments,
    run_lib_checked,
    seed_transcripts,
)

# The fixtures live once in the helper module. An import would trip F811 on every test parameter that names one.
reason = records_helpers.reason
archive_worktree = records_helpers.archive_worktree
status_shell_options = records_helpers.status_shell_options
process_isolation = records_helpers.process_isolation

_SESSION_BYTES = b'{"turn":1}\n'


class TestConfigDirOutput:
    def test_ready_status_reports_the_canonical_config_dir(self, tmp_path, status_shell_options):
        real_config_dir = tmp_path / "real_config"
        env = build_archive_env(tmp_path, config_dir=real_config_dir)
        linked_config_dir = tmp_path / "linked_config"
        linked_config_dir.symlink_to(real_config_dir)
        env["CLAUDE_CONFIG_DIR"] = str(linked_config_dir)

        report = run_lib_checked(tmp_path, env, "call_status", status_shell_options).only

        assert (report.state, report.config_dir) == ("ready", str(real_config_dir.resolve()))

    @pytest.mark.parametrize(
        ("environment_change", "expected_state"),
        [
            pytest.param({"key_line": "agent_branch_records = false"}, "disabled", id="key-off"),
            pytest.param({"create_sentinel": False}, "unavailable", id="missing-sentinel"),
        ],
    )
    def test_status_that_is_not_ready_reports_no_config_dir(
        self, tmp_path, status_shell_options, environment_change, expected_state
    ):
        env = build_archive_env(tmp_path, **environment_change)

        report = run_lib_checked(tmp_path, env, "call_status", status_shell_options).only

        assert (report.state, report.config_dir) == (expected_state, "")

    def test_a_later_status_that_is_unavailable_clears_the_config_dir_a_ready_one_set(self, tmp_path):
        env = build_archive_env(tmp_path)
        sentinel = archive_root(env) / SENTINEL_NAME

        run = run_lib_checked(tmp_path, env, f"call_status\nrm -f {sentinel}\ncall_status")

        first, second = run.calls
        assert (first.state, second.state) == ("ready", "unavailable")
        assert (first.config_dir, second.config_dir) == (str(Path(env["CLAUDE_CONFIG_DIR"]).resolve()), "")


class TestArchiveWorktreeCopiesTranscripts:
    def test_transcripts_of_the_worktree_are_copied_and_named_alongside_the_snapshot(
        self, tmp_path, archive_worktree, status_shell_options
    ):
        env = build_archive_env(tmp_path)
        config_dir = Path(env["CLAUDE_CONFIG_DIR"])
        seed_transcripts(
            config_dir, archive_worktree.worktree, {"session.jsonl": _SESSION_BYTES, "session/agent.jsonl": b"agent\n"}
        )

        report = run_lib_checked(
            tmp_path, env, f"call_archive {quoted_archive_arguments(archive_worktree)}", status_shell_options
        ).only

        destination = account_directory(env) / "projects" / project_slug(archive_worktree.worktree)
        assert (report.rc, report.reason, report.transcripts) == (0, "", destination)
        assert report.snapshot is not None
        assert sorted(archived_files(destination)) == ["session.jsonl", "session/agent.jsonl"]
        assert (destination / "session.jsonl").read_bytes() == _SESSION_BYTES

    def test_sessions_are_read_from_the_home_fallback_config_dir_when_the_variable_is_unset(self, tmp_path, archive_worktree):
        home_config_dir = tmp_path / "archive_home" / ".claude"
        env = build_archive_env(tmp_path, config_dir=home_config_dir)
        account_dir = account_directory(env)
        destination = account_dir / "projects" / project_slug(archive_worktree.worktree)
        del env["CLAUDE_CONFIG_DIR"]
        seed_transcripts(home_config_dir, archive_worktree.worktree, {"session.jsonl": _SESSION_BYTES})

        report = run_lib_checked(
            tmp_path, env, f"call_archive {quoted_archive_arguments(archive_worktree)}", account_dir=account_dir
        ).only

        assert (report.rc, report.reason, report.transcripts) == (0, "", destination)
        assert archived_files(destination) == {"session.jsonl": _SESSION_BYTES}

    def test_a_worktree_with_no_sessions_reports_no_transcripts_and_makes_no_projects_directory(self, tmp_path, archive_worktree):
        env = build_archive_env(tmp_path)

        report = run_lib_checked(tmp_path, env, f"call_archive {quoted_archive_arguments(archive_worktree)}").only

        assert (report.rc, report.transcripts) == (0, None)
        assert not (account_directory(env) / "projects").exists()

    def test_a_reused_snapshot_still_copies_a_transcript_written_since_the_first_call(self, tmp_path, archive_worktree):
        env = build_archive_env(tmp_path)
        config_dir = Path(env["CLAUDE_CONFIG_DIR"])
        seed_transcripts(config_dir, archive_worktree.worktree, {"first.jsonl": _SESSION_BYTES})
        arguments = quoted_archive_arguments(archive_worktree)
        second_call_seed = (
            f"printf 'later\\n' > {config_dir / 'projects' / project_slug(archive_worktree.worktree) / 'second.jsonl'}"
        )

        run = run_lib_checked(tmp_path, env, f"call_archive {arguments}\n{second_call_seed}\ncall_archive {arguments}")

        first, second = run.calls
        assert (first.rc, second.rc) == (0, 0)
        assert second.snapshot == first.snapshot
        destination = account_directory(env) / "projects" / project_slug(archive_worktree.worktree)
        assert sorted(archived_files(destination)) == ["first.jsonl", "second.jsonl"]

    def test_the_key_off_copies_no_transcript(self, tmp_path, archive_worktree):
        env = build_archive_env(tmp_path, key_line="agent_branch_records = false")
        seed_transcripts(Path(env["CLAUDE_CONFIG_DIR"]), archive_worktree.worktree, {"session.jsonl": _SESSION_BYTES})

        report = run_lib_checked(tmp_path, env, f"call_archive {quoted_archive_arguments(archive_worktree)}").only

        assert (report.rc, report.transcripts) == (0, None)
        assert not account_directory(env).exists()

    def test_an_unavailable_archive_copies_no_transcript_and_leaves_the_originals_unchanged(
        self, tmp_path, archive_worktree, reason
    ):
        env = build_archive_env(tmp_path, create_sentinel=False)
        seeded_source = seed_transcripts(
            Path(env["CLAUDE_CONFIG_DIR"]), archive_worktree.worktree, {"session.jsonl": _SESSION_BYTES}
        )

        report = run_lib_checked(
            tmp_path, env, f"call_archive {quoted_archive_arguments(archive_worktree)}", source_dir=seeded_source
        ).only

        assert (report.rc, report.reason, report.transcripts) == (1, reason["SENTINEL"], None)

    def test_a_failed_copy_returns_one_and_leaves_no_snapshot(self, tmp_path, archive_worktree, reason):
        env = build_archive_env(tmp_path)
        seed_transcripts(Path(env["CLAUDE_CONFIG_DIR"]), archive_worktree.worktree, {"session.jsonl": _SESSION_BYTES})
        failing_env = env_with_shims(env, tmp_path / "shims", {"find": FIND_FAILS_AFTER_LISTING_BODY})

        report = run_lib_checked(
            tmp_path, failing_env, f"call_archive {quoted_archive_arguments(archive_worktree)}",
            account_dir=account_directory(env),
        ).only

        assert (report.rc, report.reason, report.snapshot) == (1, reason["TRANSCRIPT_COPY_FAILED"], None)
        assert list(account_directory(env).rglob("manifest.json")) == []

    def test_a_later_call_without_sessions_does_not_report_the_earlier_calls_destination(self, tmp_path, archive_worktree):
        env = build_archive_env(tmp_path)
        seed_transcripts(Path(env["CLAUDE_CONFIG_DIR"]), archive_worktree.worktree, {"session.jsonl": _SESSION_BYTES})
        unseeded = make_archive_worktree(tmp_path, branch="feat/unseeded", worktree_name="unseeded_worktree")

        run = run_lib_checked(
            tmp_path, env,
            f"call_archive {quoted_archive_arguments(archive_worktree)}\ncall_archive {quoted_archive_arguments(unseeded)}",
        )

        seeded_report, unseeded_report = run.calls
        assert seeded_report.transcripts is not None
        assert (unseeded_report.rc, unseeded_report.transcripts) == (0, None)
        assert os.listdir(account_directory(env) / "projects") == [project_slug(archive_worktree.worktree)]
