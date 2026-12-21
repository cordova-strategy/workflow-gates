"""Tests for deny-data-file-reads.sh."""
from __future__ import annotations

import json
import shlex
import subprocess
from pathlib import Path

import pytest
from helpers import (
    HOOKS_DIR,
    bash_input,
    build_isolated_hook,
    edit_input,
    read_input,
    real_binary_shim_env,
    run_hook,
    run_hook_payload,
    run_hook_reason,
    write_input,
)

from .test_bash_floor import HOOKS_DOC_GATE_DEADLOCK_RECOVERY
from .test_data_file_lib import ARCHIVED_JSONL_COPY_PHRASE

DENY_DATA_FILE_READS_HOOK = HOOKS_DIR / "deny-data-file-reads.sh"

# A path no rule denies, and a path only the Downloads/ rule denies.
# A bootstrap deny that skips its `exit 0` prints a second JSON document on the second.
BENIGN_READ_PATH = "/proj/notes.txt"
DOWNLOADS_READ_PATH = "/home/dev/Downloads/notes.txt"

# A `readlink` shim body that fails any `-f` call, standing in for a readlink without `-f`.
FAILING_READLINK_BODY = (
    'for arg in "$@"; do\n'
    '  [ "$arg" = "-f" ] && exit 1\n'
    "done\n"
    'exec "$REAL" "$@"'
)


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

    # The name matrix is tested directly in test_data_file_lib.py; one deny per classifier arm and one allow stay here.

    def test_archived_jsonl_copy_deny_names_the_matched_pattern_not_the_suffix(self, isolated_home, read_guard):
        """The transcript archive (`docs/agent-branch-records.md` § "Transcript copies") stores a rewritten session
        beside its archive copy as `<id>.jsonl.<stamp>`, a name that does not end in `.jsonl`
        but still holds that session's records."""
        read_guard()
        reason = run_hook_reason(DENY_DATA_FILE_READS_HOOK, read_input("/tmp/session.jsonl.20260101T000000Z"))
        assert reason is not None
        assert f"the {ARCHIVED_JSONL_COPY_PHRASE} is a data-file shape" in reason
        assert "the '.20260101T000000Z' extension" not in reason

    def test_plain_extension_deny_names_the_extension(self, isolated_home, read_guard):
        read_guard()
        reason = run_hook_reason(DENY_DATA_FILE_READS_HOOK, read_input("/tmp/export.csv"))
        assert reason is not None
        assert "the '.csv' extension is a data-file shape" in reason

    def test_non_data_file_allowed(self, isolated_home, read_guard):
        read_guard()
        assert run_hook(DENY_DATA_FILE_READS_HOOK, read_input("/proj/src/main.py")) == "allow"

    # ------------------------------------------------------------------ #
    # Library bootstrap: _data-file-lib.sh and _lib.sh's _lib_file_size   #
    # ------------------------------------------------------------------ #

    @staticmethod
    def _isolated_hook_without_data_file_library(tmp_path: Path, library_state: str) -> Path:
        """An isolated copy of the hook whose `_data-file-lib.sh` link is replaced, never written through.

        `build_isolated_hook` links every helper to the checkout's own file, so opening the link for
        writing would empty the tracked library. `library_state` is `removed` or `empty`.
        """
        isolated_hook = build_isolated_hook(tmp_path, DENY_DATA_FILE_READS_HOOK)
        library_link = isolated_hook.parent / "_data-file-lib.sh"
        library_link.unlink()
        if library_state == "empty":
            library_link.write_text("")
        return isolated_hook

    @staticmethod
    def _replace_lib_with_shim_lacking_lib_file_size(isolated_hook: Path) -> None:
        """Replace the isolated `_lib.sh` link with a file that loads the checkout's `_lib.sh`, then drops `_lib_file_size`."""
        lib_shim = isolated_hook.parent / "_lib.sh"
        lib_shim.unlink()
        lib_shim.write_text(f". {shlex.quote(str(HOOKS_DIR / '_lib.sh'))}\nunset -f _lib_file_size\n")

    @pytest.mark.parametrize("read_path", [BENIGN_READ_PATH, DOWNLOADS_READ_PATH], ids=["benign path", "Downloads path"])
    @pytest.mark.parametrize("library_state", ["removed", "empty"])
    def test_armed_gate_denies_every_read_when_the_data_file_library_is_unusable(
        self, isolated_home, read_guard, tmp_path, library_state, read_path
    ):
        """A library that loads but defines nothing sources cleanly, so the `empty` case pins the
        `declare -F` check, and the Downloads path pins the deny's own `exit 0`."""
        read_guard()
        isolated_hook = self._isolated_hook_without_data_file_library(tmp_path, library_state)
        reason = run_hook_reason(isolated_hook, read_input(read_path))
        assert reason is not None
        assert "could not source _data-file-lib.sh" in reason
        assert str(isolated_hook.parent / "_data-file-lib.sh") in reason
        assert HOOKS_DOC_GATE_DEADLOCK_RECOVERY.text in reason

    def test_unarmed_gate_allows_without_the_data_file_library_or_lib_file_size(
        self, isolated_home, tmp_path
    ):
        """Pins that both bootstrap checks sit below the arming check: an unarmed gate loads neither."""
        isolated_hook = self._isolated_hook_without_data_file_library(tmp_path, "removed")
        self._replace_lib_with_shim_lacking_lib_file_size(isolated_hook)
        assert run_hook(isolated_hook, read_input("/tmp/export.csv")) == "allow"

    @pytest.mark.parametrize("read_path", [BENIGN_READ_PATH, DOWNLOADS_READ_PATH], ids=["benign path", "Downloads path"])
    def test_armed_gate_denies_every_read_when_lib_defines_no_lib_file_size(
        self, isolated_home, read_guard, tmp_path, read_path
    ):
        """Without the check, a `_lib.sh` lacking the function leaves the size rule's input empty and the rule skipped."""
        read_guard()
        isolated_hook = build_isolated_hook(tmp_path, DENY_DATA_FILE_READS_HOOK)
        self._replace_lib_with_shim_lacking_lib_file_size(isolated_hook)
        reason = run_hook_reason(isolated_hook, read_input(read_path))
        assert reason is not None
        assert "_lib.sh defines no _lib_file_size" in reason
        assert str(isolated_hook.parent / "_lib.sh") in reason
        assert HOOKS_DOC_GATE_DEADLOCK_RECOVERY.text in reason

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
        assert f"the symlink resolves to '{target.resolve()}', whose {ARCHIVED_JSONL_COPY_PHRASE} is a data-file shape" in reason

    def test_unresolvable_existing_symlink_denied(self, isolated_home, read_guard, tmp_path):
        """A link that exists but whose `readlink -f` fails (a readlink without
        `-f`) cannot be judged by its target, so it is denied (as
        deny-env-reads.sh does) instead of allowed."""
        read_guard()
        target = tmp_path / "notes.txt"
        target.write_text("plain text\n")
        link = tmp_path / "latest"
        link.symlink_to(target)
        shim_env = real_binary_shim_env(tmp_path / "failing-readlink-bin", {"readlink": FAILING_READLINK_BODY})
        reason = run_hook_reason(DENY_DATA_FILE_READS_HOOK, read_input(str(link)), extra_env=shim_env)
        assert reason is not None
        assert str(link) in reason
        assert "the symlink could not be resolved" in reason

    def test_regular_file_allowed_when_readlink_fails(self, isolated_home, read_guard, tmp_path):
        """Allow-side control: a failing `readlink -f` only matters for a symlink,
        so an existing regular non-data file is still allowed."""
        read_guard()
        regular_file = tmp_path / "notes.txt"
        regular_file.write_text("plain text\n")
        shim_env = real_binary_shim_env(tmp_path / "failing-readlink-bin", {"readlink": FAILING_READLINK_BODY})
        assert run_hook(DENY_DATA_FILE_READS_HOOK, read_input(str(regular_file)), extra_env=shim_env) == "allow"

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
    # Leading `~/` in the path is probed under $HOME                      #
    # ------------------------------------------------------------------ #

    def test_tilde_symlink_to_data_extension_denied_naming_path_as_given(self, isolated_home, read_guard):
        """`isolated_home` points $HOME at a temp dir, so `~/latest` only
        resolves once the hook expands the leading `~/`; the deny message
        still shows the path as given."""
        read_guard()
        target = isolated_home / "export-2026.csv"
        target.write_text("id,name\n1,x\n")
        (isolated_home / "latest").symlink_to(target)
        reason = run_hook_reason(DENY_DATA_FILE_READS_HOOK, read_input("~/latest"))
        assert reason is not None
        assert "Read of '~/latest'" in reason
        assert f"the symlink resolves to '{target.resolve()}', whose '.csv' extension" in reason

    def test_tilde_regular_file_over_size_cap_denied(self, isolated_home, read_guard):
        read_guard()
        (isolated_home / "big.log").write_bytes(b"x" * 5242881)
        reason = run_hook_reason(DENY_DATA_FILE_READS_HOOK, read_input("~/big.log"))
        assert reason is not None
        assert "is 5242881 bytes, over the 5 MB threshold" in reason

    def test_tilde_small_non_data_file_allowed(self, isolated_home, read_guard):
        read_guard()
        (isolated_home / "notes.txt").write_text("plain text\n")
        assert run_hook(DENY_DATA_FILE_READS_HOOK, read_input("~/notes.txt")) == "allow"

    def test_tilde_unresolvable_existing_symlink_denied_naming_path_as_given(
        self, isolated_home, read_guard, tmp_path
    ):
        read_guard()
        target = isolated_home / "notes.txt"
        target.write_text("plain text\n")
        (isolated_home / "latest").symlink_to(target)
        shim_env = real_binary_shim_env(tmp_path / "failing-readlink-bin", {"readlink": FAILING_READLINK_BODY})
        reason = run_hook_reason(DENY_DATA_FILE_READS_HOOK, read_input("~/latest"), extra_env=shim_env)
        assert reason is not None
        assert "Read of '~/latest'" in reason
        assert "the symlink could not be resolved" in reason

    def test_tilde_symlink_to_plain_text_allowed(self, isolated_home, read_guard):
        """Allow-side control for the unresolvable-symlink deny above: the real
        `readlink -f` resolves the link to a plain text file."""
        read_guard()
        target = isolated_home / "notes.txt"
        target.write_text("plain text\n")
        (isolated_home / "latest").symlink_to(target)
        assert run_hook(DENY_DATA_FILE_READS_HOOK, read_input("~/latest")) == "allow"

    def test_tilde_path_matches_home_anchored_glob_under_trailing_slash_home(self, isolated_home, read_guard):
        """A `$HOME` ending in `/` must not expand `~/exports/jan.txt` to a
        `//` path that a `$HOME`-anchored glob misses."""
        read_guard(f"{isolated_home}/exports/*\n")
        assert run_hook(
            DENY_DATA_FILE_READS_HOOK,
            read_input("~/exports/jan.txt"),
            extra_env={"HOME": f"{isolated_home}/"},
        ) == "deny"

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

    def test_tilde_prefixed_config_glob_denies_tilde_path_naming_path_as_given(self, isolated_home, read_guard):
        """A glob line written `~/...` matches the path as given: bash does not
        tilde-expand a `case` pattern that arrives through a variable."""
        read_guard("~/exports/*\n")
        reason = run_hook_reason(DENY_DATA_FILE_READS_HOOK, read_input("~/exports/jan.txt"))
        assert reason is not None
        assert "Read of '~/exports/jan.txt'" in reason
        assert "the path matches the glob '~/exports/*'" in reason
        assert "the symlink resolves to" not in reason

    def test_tilde_prefixed_config_glob_does_not_match_absolute_form_of_same_path(self, isolated_home, read_guard):
        """Pins the gap the hook's header records: a `~/` glob line is literal, so
        it never matches the absolute path Read normally receives."""
        read_guard("~/exports/*\n")
        exports_dir = isolated_home / "exports"
        exports_dir.mkdir()
        exported_file = exports_dir / "jan.txt"
        exported_file.write_text("plain text\n")
        assert run_hook(DENY_DATA_FILE_READS_HOOK, read_input(str(exported_file))) == "allow"

    def test_home_anchored_config_glob_denies_tilde_path_naming_path_as_given(self, isolated_home, read_guard):
        read_guard(f"{isolated_home}/exports/*\n")
        reason = run_hook_reason(DENY_DATA_FILE_READS_HOOK, read_input("~/exports/jan.txt"))
        assert reason is not None
        assert "Read of '~/exports/jan.txt'" in reason
        assert "the path matches the glob" in reason
        assert "the symlink resolves to" not in reason

    def test_tilde_prefixed_config_glob_allows_tilde_path_outside_it(self, isolated_home, read_guard):
        """Allow-side control for the two tilde-path glob denies above."""
        read_guard("~/exports/*\n")
        assert run_hook(DENY_DATA_FILE_READS_HOOK, read_input("~/other/jan.txt")) == "allow"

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
        ("relative_path", "guard_globs", "file_size_bytes", "read_via_symlink"),
        [
            pytest.param("export.csv", "", 1, False, id="extension rule"),
            pytest.param("session.jsonl.20260101T000000Z", "", 1, False, id="archived-name rule"),
            pytest.param("Downloads/notes.txt", "", 1, False, id="Downloads rule"),
            pytest.param("big.log", "", 6 * 1024 * 1024, False, id="size rule"),
            pytest.param("patient-exports/jan.txt", "**/patient-exports/**\n", 1, False, id="configured glob rule"),
            pytest.param("export.csv", "", 1, True, id="symlink-resolved arm"),
        ],
    )
    def test_subagent_read_denied_under_every_rule(
        self, isolated_home, read_guard, tmp_path, identity, relative_path, guard_globs, file_size_bytes,
        read_via_symlink,
    ):
        """The hook ignores the `agent_id` and `agent_type` keys: a Read payload
        carrying any of the four identity combinations parametrized here is
        denied under each rule class, the archived-name rule and the
        symlink-resolved arm included.
        This covers the hook's handling of the keys only, not whether the
        harness invokes the hook for a subagent Read.
        docs/security-hardening.md § "Limitations" relies on this."""
        read_guard(guard_globs)
        target = tmp_path / relative_path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b"x" * file_size_bytes)
        read_path = target
        if read_via_symlink:
            read_path = tmp_path / "latest"
            read_path.symlink_to(target)
        payload = {**read_input(str(read_path)), **identity}
        hook_output = run_hook_payload(DENY_DATA_FILE_READS_HOOK, payload)
        assert hook_output is not None
        assert hook_output["permissionDecision"] == "deny"
        assert str(read_path) in hook_output["permissionDecisionReason"]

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
