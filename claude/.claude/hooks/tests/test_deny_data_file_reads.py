"""Tests for deny-data-file-reads.sh."""
from __future__ import annotations

import json
import subprocess

import pytest
from helpers import (
    HOOKS_DIR,
    bash_input,
    edit_input,
    read_input,
    real_binary_shim_env,
    run_hook,
    run_hook_payload,
    run_hook_reason,
    write_input,
)

DENY_DATA_FILE_READS_HOOK = HOOKS_DIR / "deny-data-file-reads.sh"

DATA_EXTENSIONS = [
    "csv", "tsv", "parquet", "avro", "xlsx", "ndjson", "jsonl",
    "dump", "bak", "sqlite", "db", "dta", "sav", "pkl",
]


class TestDenyDataFileReads:
    @pytest.fixture
    def read_guard(self, isolated_home):
        """Writer for ~/.claude/data-file-read-guard.md inside the isolated
        $HOME. Calling it arms the hook; tests that never call it run
        against an unarmed (no-op) hook."""
        guard_file = isolated_home / ".claude" / "data-file-read-guard.md"

        def _write(content: str = ""):
            guard_file.write_text(content)
            return guard_file

        return _write

    # ------------------------------------------------------------------ #
    # Arming — opt-in via ~/.claude/data-file-read-guard.md presence      #
    # ------------------------------------------------------------------ #

    def test_unarmed_data_file_allowed(self, isolated_home):
        """No guard file — the hook is a no-op even for a .csv Read."""
        assert run_hook(DENY_DATA_FILE_READS_HOOK, read_input("/tmp/export.csv")) == "allow"

    def test_non_regular_config_file_treated_as_unarmed(self, isolated_home):
        """A broken symlink at the guard-file path is not a regular file:
        `[ -f ]` is false, so the hook stays dormant (allow) rather than
        erroring — the same guard that keeps a FIFO from blocking the read."""
        guard_file = isolated_home / ".claude" / "data-file-read-guard.md"
        guard_file.symlink_to("/nonexistent/data-file-read-guard-target")
        assert run_hook(DENY_DATA_FILE_READS_HOOK, read_input("/tmp/export.csv")) == "allow"

    # ------------------------------------------------------------------ #
    # Built-in rule: data-file extensions                                 #
    # ------------------------------------------------------------------ #

    @pytest.mark.parametrize("ext", DATA_EXTENSIONS)
    def test_data_extension_denied(self, isolated_home, read_guard, ext):
        read_guard()
        assert run_hook(DENY_DATA_FILE_READS_HOOK, read_input(f"/tmp/export.{ext}")) == "deny"

    @pytest.mark.parametrize("path", ["/tmp/session.jsonl.20260101T000000Z", "/tmp/schema.jsonl.md"])
    def test_archived_jsonl_copy_denied(self, isolated_home, read_guard, path):
        """An archive's beside copy `<id>.jsonl.<stamp>` does not end in `.jsonl` but holds the same records.

        `schema.jsonl.md` is the documented, accepted over-match of `*.jsonl.<suffix>`: any suffix is denied.
        """
        read_guard()
        assert run_hook(DENY_DATA_FILE_READS_HOOK, read_input(path)) == "deny"

    def test_archived_jsonl_copy_deny_names_the_matched_pattern_not_the_suffix(self, isolated_home, read_guard):
        read_guard()
        reason = run_hook_reason(DENY_DATA_FILE_READS_HOOK, read_input("/tmp/session.jsonl.20260101T000000Z"))
        assert reason is not None
        assert "the name (it matches '*.jsonl.<suffix>', the shape of an archived '.jsonl' copy) is a data-file shape" in reason
        assert "the '.20260101T000000Z' extension" not in reason

    def test_plain_extension_deny_names_the_extension(self, isolated_home, read_guard):
        read_guard()
        reason = run_hook_reason(DENY_DATA_FILE_READS_HOOK, read_input("/tmp/export.csv"))
        assert reason is not None
        assert "the '.csv' extension is a data-file shape" in reason

    @pytest.mark.parametrize("path", ["/proj/export.csv.1", "/proj/export.csv.gz", "/proj/export.CSV"])
    def test_names_outside_the_extension_rules_allowed(self, isolated_home, read_guard, path):
        """Pins the settled decision in the hook's Known-gaps block: only the
        `.jsonl.<suffix>` archived-copy shape is matched, so a rotated,
        compressed or uppercase-extension name is left to the other rules."""
        read_guard()
        assert run_hook(DENY_DATA_FILE_READS_HOOK, read_input(path)) == "allow"

    @pytest.mark.parametrize(
        "path",
        [
            "/proj/src/main.py",
            "/proj/README.md",
            "/proj/config.json",
            "/proj/notes.txt",
            "/proj/jsonl-format.md",
            "/proj/myjsonl.txt",
            "/proj/export.jsonlines",
        ],
    )
    def test_non_data_file_allowed(self, isolated_home, read_guard, path):
        read_guard()
        assert run_hook(DENY_DATA_FILE_READS_HOOK, read_input(path)) == "allow"

    # ------------------------------------------------------------------ #
    # Built-in rule: symlink resolving to a data-file extension           #
    # ------------------------------------------------------------------ #

    def test_symlink_without_extension_to_csv_denied(self, isolated_home, read_guard, tmp_path):
        read_guard()
        target = tmp_path / "export-2026.csv"
        target.write_text("id,name\n1,x\n")
        link = tmp_path / "latest"
        link.symlink_to(target)
        assert run_hook(DENY_DATA_FILE_READS_HOOK, read_input(str(link))) == "deny"

    def test_symlink_deny_message_names_resolved_target_and_extension(self, isolated_home, read_guard, tmp_path):
        read_guard()
        target = tmp_path / "export-2026.csv"
        target.write_text("id,name\n1,x\n")
        link = tmp_path / "latest"
        link.symlink_to(target)
        reason = run_hook_reason(DENY_DATA_FILE_READS_HOOK, read_input(str(link)))
        assert reason is not None
        assert str(link) in reason
        assert f"the symlink resolves to '{target.resolve()}'" in reason
        assert "whose '.csv' extension" in reason

    def test_symlink_chain_to_csv_denied(self, isolated_home, read_guard, tmp_path):
        """`readlink -f` follows the whole chain, so an intermediate link with
        no data extension does not hide the final target."""
        read_guard()
        target = tmp_path / "export-2026.csv"
        target.write_text("id,name\n1,x\n")
        inner = tmp_path / "inner"
        inner.symlink_to(target)
        outer = tmp_path / "latest"
        outer.symlink_to(inner)
        assert run_hook(DENY_DATA_FILE_READS_HOOK, read_input(str(outer))) == "deny"

    @pytest.mark.parametrize("target_name", ["notes.txt", "config.json", "README.md"])
    def test_symlink_to_non_data_file_allowed(self, isolated_home, read_guard, tmp_path, target_name):
        """Allow-side control: the symlink rule judges the target's extension,
        so a link named like the denied case but pointing at text is allowed."""
        read_guard()
        target = tmp_path / target_name
        target.write_text("plain text\n")
        link = tmp_path / "latest"
        link.symlink_to(target)
        assert run_hook(DENY_DATA_FILE_READS_HOOK, read_input(str(link))) == "allow"

    def test_dangling_symlink_to_csv_denied(self, isolated_home, read_guard, tmp_path):
        """A missing target is still judged by its resolved name, as a
        nonexistent `.csv` path is judged by the extension rule."""
        read_guard()
        link = tmp_path / "latest"
        link.symlink_to(tmp_path / "missing-export.csv")
        assert run_hook(DENY_DATA_FILE_READS_HOOK, read_input(str(link))) == "deny"

    def test_dangling_symlink_to_non_data_name_allowed(self, isolated_home, read_guard, tmp_path):
        read_guard()
        link = tmp_path / "latest"
        link.symlink_to(tmp_path / "missing-notes.txt")
        assert run_hook(DENY_DATA_FILE_READS_HOOK, read_input(str(link))) == "allow"

    def test_symlink_loop_allowed_unlike_env_hook_fail_closed(self, isolated_home, read_guard, tmp_path):
        """`readlink -f` yields nothing for a symlink loop, so no resolved
        name exists to judge. The hook falls through to its other rules and
        allows."""
        read_guard()
        first = tmp_path / "loop-a"
        second = tmp_path / "loop-b"
        first.symlink_to(second)
        second.symlink_to(first)
        assert run_hook(DENY_DATA_FILE_READS_HOOK, read_input(str(first))) == "allow"

    def test_symlink_loop_under_downloads_denied_by_the_links_own_path(self, isolated_home, read_guard, tmp_path):
        """With no resolved name, the other rules still judge the link's own path."""
        read_guard()
        downloads = tmp_path / "Downloads"
        downloads.mkdir()
        first = downloads / "loop-a"
        second = downloads / "loop-b"
        first.symlink_to(second)
        second.symlink_to(first)
        reason = run_hook_reason(DENY_DATA_FILE_READS_HOOK, read_input(str(first)))
        assert reason is not None
        assert "the path is under a Downloads/ directory" in reason
        assert "the symlink resolves to" not in reason

    def test_symlink_named_csv_to_text_file_denied_by_its_own_extension(self, isolated_home, read_guard, tmp_path):
        """The link's own name is judged before its target's, so the deny
        reads as a plain extension match, not a resolved-target one."""
        read_guard()
        target = tmp_path / "notes.txt"
        target.write_text("plain text\n")
        link = tmp_path / "export.csv"
        link.symlink_to(target)
        reason = run_hook_reason(DENY_DATA_FILE_READS_HOOK, read_input(str(link)))
        assert reason is not None
        assert "the '.csv' extension is a data-file shape" in reason
        assert "the symlink resolves to" not in reason

    def test_symlink_to_archived_jsonl_copy_denied_naming_target_and_pattern(self, isolated_home, read_guard, tmp_path):
        read_guard()
        target = tmp_path / "session.jsonl.20260101T000000Z"
        target.write_text("{}\n")
        link = tmp_path / "latest"
        link.symlink_to(target)
        reason = run_hook_reason(DENY_DATA_FILE_READS_HOOK, read_input(str(link)))
        assert reason is not None
        assert f"the symlink resolves to '{target.resolve()}', whose name (it matches" in reason
        assert "'*.jsonl.<suffix>', the shape of an archived '.jsonl' copy) is a data-file shape" in reason

    def test_unresolvable_existing_symlink_denied(self, isolated_home, read_guard, tmp_path):
        """A link that exists but whose `readlink -f` fails (a readlink without
        `-f`) cannot be judged by its target, so it is denied (as
        deny-env-reads.sh does) instead of allowed."""
        read_guard()
        target = tmp_path / "notes.txt"
        target.write_text("plain text\n")
        link = tmp_path / "latest"
        link.symlink_to(target)
        failing_readlink_body = (
            'for arg in "$@"; do\n'
            '  [ "$arg" = "-f" ] && exit 1\n'
            "done\n"
            'exec "$REAL" "$@"'
        )
        shim_env = real_binary_shim_env(tmp_path / "failing-readlink-bin", {"readlink": failing_readlink_body})
        reason = run_hook_reason(DENY_DATA_FILE_READS_HOOK, read_input(str(link)), extra_env=shim_env)
        assert reason is not None
        assert str(link) in reason
        assert "the symlink could not be resolved" in reason

    def test_symlink_into_downloads_denied_naming_resolved_target(self, isolated_home, read_guard, tmp_path):
        """The Downloads rule judges the resolved target, so an innocuously
        named link outside Downloads/ cannot reach a file inside it."""
        read_guard()
        downloads = tmp_path / "Downloads"
        downloads.mkdir()
        target = downloads / "notes.txt"
        target.write_text("plain text\n")
        link = tmp_path / "latest"
        link.symlink_to(target)
        reason = run_hook_reason(DENY_DATA_FILE_READS_HOOK, read_input(str(link)))
        assert reason is not None
        assert f"the symlink resolves to '{target.resolve()}', which is under a Downloads/ directory" in reason

    def test_symlink_matching_configured_glob_denied_naming_resolved_target(self, isolated_home, read_guard, tmp_path):
        read_guard("**/patient-exports/**\n")
        exports = tmp_path / "patient-exports"
        exports.mkdir()
        target = exports / "jan.txt"
        target.write_text("plain text\n")
        link = tmp_path / "latest"
        link.symlink_to(target)
        reason = run_hook_reason(DENY_DATA_FILE_READS_HOOK, read_input(str(link)))
        assert reason is not None
        assert f"the symlink resolves to '{target.resolve()}', which matches the glob '**/patient-exports/**'" in reason

    @pytest.mark.parametrize(
        ("link_dir_name", "guard_globs", "expected_subject"),
        [
            pytest.param("Downloads", "", "the path is under a Downloads/ directory", id="Downloads rule"),
            pytest.param(
                "patient-exports",
                "**/patient-exports/**\n",
                "the path matches the glob '**/patient-exports/**'",
                id="configured glob rule",
            ),
        ],
    )
    def test_symlink_inside_flagged_directory_denied_by_its_own_path(
        self, isolated_home, read_guard, tmp_path, link_dir_name, guard_globs, expected_subject
    ):
        """The path as given is judged as well as the resolved target, so a
        link inside a flagged directory is denied though its target is not."""
        read_guard(guard_globs)
        target = tmp_path / "notes.txt"
        target.write_text("plain text\n")
        link_dir = tmp_path / link_dir_name
        link_dir.mkdir()
        link = link_dir / "latest"
        link.symlink_to(target)
        reason = run_hook_reason(DENY_DATA_FILE_READS_HOOK, read_input(str(link)))
        assert reason is not None
        assert expected_subject in reason
        assert "the symlink resolves to" not in reason

    def test_symlink_outside_flagged_directory_to_plain_text_allowed(self, isolated_home, read_guard, tmp_path):
        """Allow-side control for the deny test above: a link and a target that
        both sit outside the flagged directory match no rule."""
        read_guard("**/patient-exports/**\n")
        target = tmp_path / "notes.txt"
        target.write_text("plain text\n")
        link = tmp_path / "latest"
        link.symlink_to(target)
        assert run_hook(DENY_DATA_FILE_READS_HOOK, read_input(str(link))) == "allow"

    def test_symlink_to_file_just_over_size_threshold_denied_naming_resolved_target(
        self, isolated_home, read_guard, tmp_path
    ):
        """The size rule must measure the resolved target, not the link's own
        few bytes of length."""
        read_guard()
        target = tmp_path / "big.log"
        target.write_bytes(b"x" * 5242881)
        link = tmp_path / "latest"
        link.symlink_to(target)
        reason = run_hook_reason(DENY_DATA_FILE_READS_HOOK, read_input(str(link)))
        assert reason is not None
        assert f"the symlink resolves to '{target.resolve()}', which is 5242881 bytes, over the 5 MB threshold" in reason

    def test_symlink_to_oversized_file_whose_name_ends_in_newline_denied(self, isolated_home, read_guard, tmp_path):
        """The resolved name loses a trailing newline to command substitution,
        so the size is measured through the path as given instead."""
        read_guard()
        target = tmp_path / "big.log\n"
        target.write_bytes(b"x" * 5242881)
        link = tmp_path / "latest"
        link.symlink_to(target)
        reason = run_hook_reason(DENY_DATA_FILE_READS_HOOK, read_input(str(link)))
        assert reason is not None
        assert "5 MB threshold" in reason

    # ------------------------------------------------------------------ #
    # Built-in rule: under a Downloads/ directory                         #
    # ------------------------------------------------------------------ #

    def test_downloads_directory_denied(self, isolated_home, read_guard):
        read_guard()
        assert run_hook(DENY_DATA_FILE_READS_HOOK, read_input("/home/dev/Downloads/notes.txt")) == "deny"

    def test_non_downloads_text_file_allowed(self, isolated_home, read_guard):
        read_guard()
        assert run_hook(DENY_DATA_FILE_READS_HOOK, read_input("/home/dev/Documents/notes.txt")) == "allow"

    def test_lowercase_downloads_allowed(self, isolated_home, read_guard):
        """The built-in rule matches `Downloads/` case-sensitively (the OS
        capitalization); a lowercase `downloads/` directory is not matched."""
        read_guard()
        assert run_hook(DENY_DATA_FILE_READS_HOOK, read_input("/home/dev/downloads/notes.txt")) == "allow"

    # ------------------------------------------------------------------ #
    # Built-in rule: file size over the 5 MB threshold                    #
    # ------------------------------------------------------------------ #

    def test_oversized_file_denied(self, isolated_home, read_guard, tmp_path):
        read_guard()
        big = tmp_path / "big.log"
        big.write_bytes(b"x" * (6 * 1024 * 1024))
        assert run_hook(DENY_DATA_FILE_READS_HOOK, read_input(str(big))) == "deny"

    def test_small_file_allowed(self, isolated_home, read_guard, tmp_path):
        read_guard()
        small = tmp_path / "small.log"
        small.write_bytes(b"x" * 1024)
        assert run_hook(DENY_DATA_FILE_READS_HOOK, read_input(str(small))) == "allow"

    def test_file_exactly_at_threshold_allowed(self, isolated_home, read_guard, tmp_path):
        """The size comparison is strict `-gt`: a file of exactly 5 MB
        (5242880 bytes) is not over the threshold."""
        read_guard()
        at = tmp_path / "at.log"
        at.write_bytes(b"x" * 5242880)
        assert run_hook(DENY_DATA_FILE_READS_HOOK, read_input(str(at))) == "allow"

    def test_file_one_byte_over_threshold_denied(self, isolated_home, read_guard, tmp_path):
        """One byte over 5 MB crosses the strict `-gt` threshold."""
        read_guard()
        over = tmp_path / "over.log"
        over.write_bytes(b"x" * 5242881)
        assert run_hook(DENY_DATA_FILE_READS_HOOK, read_input(str(over))) == "deny"

    # ------------------------------------------------------------------ #
    # Configured path globs                                               #
    # ------------------------------------------------------------------ #

    def test_config_glob_match_denied(self, isolated_home, read_guard):
        read_guard("**/patient-exports/**\n")
        assert run_hook(DENY_DATA_FILE_READS_HOOK, read_input("/srv/patient-exports/2024/jan.txt")) == "deny"

    def test_config_glob_no_match_allowed(self, isolated_home, read_guard):
        read_guard("**/patient-exports/**\n")
        assert run_hook(DENY_DATA_FILE_READS_HOOK, read_input("/srv/code/jan.txt")) == "allow"

    def test_config_comments_and_blanks_ignored(self, isolated_home, read_guard):
        read_guard("# a comment\n\n*.weirddata\n")
        assert run_hook(DENY_DATA_FILE_READS_HOOK, read_input("/tmp/x.weirddata")) == "deny"

    def test_config_glob_armed_at_config_dir_only_denied(self, isolated_home, tmp_path):
        """Guard armed only at the resolved CLAUDE_CONFIG_DIR location (no
        legacy copy) -- confirms the new path is read."""
        config_dir = tmp_path / "profile"
        config_dir.mkdir()
        (config_dir / "data-file-read-guard.md").write_text("**/patient-exports/**\n")
        assert run_hook(
            DENY_DATA_FILE_READS_HOOK,
            read_input("/srv/patient-exports/2024/jan.txt"),
            extra_env={"CLAUDE_CONFIG_DIR": str(config_dir)},
        ) == "deny"

    def test_config_glob_armed_at_legacy_location_falls_back_denied(self, isolated_home, read_guard, tmp_path):
        """Regression test: a guard armed only at the legacy $HOME/.claude
        location must still fire when CLAUDE_CONFIG_DIR points at a
        directory with no copy of the file -- proves continuity for a user
        who armed the guard before CLAUDE_CONFIG_DIR support existed."""
        read_guard("**/patient-exports/**\n")
        config_dir = tmp_path / "profile"
        config_dir.mkdir()
        assert run_hook(
            DENY_DATA_FILE_READS_HOOK,
            read_input("/srv/patient-exports/2024/jan.txt"),
            extra_env={"CLAUDE_CONFIG_DIR": str(config_dir)},
        ) == "deny"

    # ------------------------------------------------------------------ #
    # Agent identity: the hook ignores agent_id / agent_type keys        #
    # ------------------------------------------------------------------ #

    @pytest.mark.parametrize(
        "identity",
        [
            pytest.param(
                {"agent_id": "agent-0123456789abcdef", "agent_type": "general-purpose"},
                id="agent_id and general-purpose agent_type",
            ),
            pytest.param(
                {"agent_id": "agent-0123456789abcdef", "agent_type": "staff-sdet"},
                id="agent_id and roster agent_type",
            ),
            pytest.param({"agent_type": "general-purpose"}, id="agent_type only"),
            pytest.param({"agent_id": "agent-0123456789abcdef"}, id="agent_id only"),
        ],
    )
    @pytest.mark.parametrize(
        ("relative_path", "guard_globs", "file_size_bytes"),
        [
            pytest.param("export.csv", "", 1, id="extension rule"),
            pytest.param("Downloads/notes.txt", "", 1, id="Downloads rule"),
            pytest.param("big.log", "", 6 * 1024 * 1024, id="size rule"),
            pytest.param("patient-exports/jan.txt", "**/patient-exports/**\n", 1, id="configured glob rule"),
        ],
    )
    def test_subagent_read_denied_under_every_rule(
        self, isolated_home, read_guard, tmp_path, identity, relative_path, guard_globs, file_size_bytes
    ):
        """The hook ignores the `agent_id` and `agent_type` keys: a Read payload
        carrying any of the four identity combinations parametrized here is
        denied under each rule class.
        This covers the hook's handling of the keys only, not whether the
        harness invokes the hook for a subagent Read.
        docs/security-hardening.md § "Limitations" relies on this."""
        read_guard(guard_globs)
        target = tmp_path / relative_path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b"x" * file_size_bytes)
        payload = {**read_input(str(target)), **identity}
        hook_output = run_hook_payload(DENY_DATA_FILE_READS_HOOK, payload)
        assert hook_output is not None
        assert hook_output["permissionDecision"] == "deny"
        assert str(target) in hook_output["permissionDecisionReason"]

    # ------------------------------------------------------------------ #
    # Deny message names the path and the matched rule                    #
    # ------------------------------------------------------------------ #

    def test_deny_message_names_path(self, isolated_home, read_guard):
        read_guard()
        reason = run_hook_reason(DENY_DATA_FILE_READS_HOOK, read_input("/data/patients.csv"))
        assert reason is not None
        assert "/data/patients.csv" in reason

    # ------------------------------------------------------------------ #
    # Defense-in-depth: only the Read tool is gated                       #
    # ------------------------------------------------------------------ #

    @pytest.mark.parametrize(
        "payload",
        [
            bash_input("cat /tmp/export.csv"),
            edit_input("/tmp/export.csv"),
            write_input("/tmp/export.csv"),
        ],
    )
    def test_non_read_tools_pass_through(self, isolated_home, read_guard, payload):
        read_guard()
        assert run_hook(DENY_DATA_FILE_READS_HOOK, payload) == "allow"

    def test_non_string_file_path_handled(self, isolated_home, read_guard):
        """A non-string `file_path` field is a malformed Read tool call that
        the Read tool itself cannot execute — there is no file to gate, so
        the hook produces a clean allow without erroring under `set -u`."""
        read_guard()
        payload = {"tool_name": "Read", "tool_input": {"file_path": {"unexpected": "object"}}}
        assert run_hook(DENY_DATA_FILE_READS_HOOK, payload) == "allow"

    # ------------------------------------------------------------------ #
    # Fail-closed on malformed JSON                                       #
    # ------------------------------------------------------------------ #

    def test_malformed_json_denied(self):
        result = subprocess.run(
            [str(DENY_DATA_FILE_READS_HOOK)],
            input="not valid json",
            capture_output=True,
            text=True,
            check=False,
        )
        assert result.stdout.strip()
        payload = json.loads(result.stdout)
        assert payload["hookSpecificOutput"]["permissionDecision"] == "deny"
        # Assert the fail-closed path specifically fired — not some other deny.
        assert "could not parse" in payload["hookSpecificOutput"]["permissionDecisionReason"]
