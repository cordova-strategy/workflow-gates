"""Subprocess tests for setup-branch-records-archive.py, run against real sibling scripts and the real archive lib.

Each case builds its own HOME and config dir under `tmp_path`. `run_script` reports in `wrote` whether `tmp_path`
changed around the run, and each case that expects no write asserts it. The faults that need a patched seam are in
test_setup_branch_records_archive_faults.py. The doc's § "Setup" and the module docstring own the output.
"""

from __future__ import annotations

import errno
import os
import shlex
import shutil
import stat
import subprocess
import sys
from dataclasses import dataclass
from functools import partial
from pathlib import Path

import pytest
from helpers import REPO_ROOT

from . import _branch_records_helpers as records_helpers
from ._branch_records_helpers import (
    CALLER_UMASK,
    CONFIG_WRITE_NOTICE,
    ENABLING_LINE,
    KEY_OFF_LINE,
    SENTINEL_NAME,
    SETUP_ACCOUNT_LABEL,
    SETUP_ACCOUNT_PREFIX,
    SETUP_ARCHIVE_LABEL,
    SETUP_ARCHIVE_READY_PREFIX,
    SETUP_ARCHIVE_ROW_NEXT_STEP,
    SETUP_ARCHIVE_UNAVAILABLE_PREFIX,
    SETUP_CONFIG_UNUSABLE_REASON,
    SETUP_CONFIRM_DISK_MISMATCH_TEXT,
    SETUP_DID_NOT_END_READY_REASON,
    SETUP_DOC_PATH,
    SETUP_FOLDER_LABEL,
    SETUP_FOLDER_MISSING_REASON,
    SETUP_FOLDER_REFUSED_PREFIX,
    SETUP_HOME_UNUSABLE_REASON,
    SETUP_INTERRUPT_MARKER,
    SETUP_NEXT_HAND_FIX,
    SETUP_ROOT_CREATED_PREFIX,
    SETUP_ROOT_LABEL,
    SETUP_ROOT_NONE_LINE,
    SETUP_ROOT_READY_PREFIX,
    SETUP_ROOT_UNUSABLE_PREFIX,
    SETUP_SCRATCH_PREFIX,
    SETUP_SCRIPT,
    SETUP_STDERR_PREFIX,
    SUBPROCESS_TIMEOUT_SECONDS,
    account_component,
    account_config_file,
    account_directory,
    archive_root,
    assert_lib_env_confined,
    assert_setup_output_contract,
    build_archive_env,
    key_exit_status,
    make_empty_folder,
    mode_restored,
    parse_folder_line,
    read_only,
    real_form_arguments,
    reason_variables,
    requires_non_root,
    run_status,
    setup_line_labels,
    shim_path_env,
    snapshot_tree,
    write_cp_shim,
    write_shim,
)

# The fixtures live once in the helper module. An import would trip F811 on every test parameter that names one.
process_isolation = records_helpers.process_isolation

_NOT_A_MOUNT = "/not-a-mount-point"
_CP_FAILURE_MARKER = "cp-marker-5c1e"


@dataclass(frozen=True)
class ScriptRun:
    returncode: int
    stdout: str
    stderr: str
    wrote: bool

    @property
    def lines(self) -> list[str]:
        return self.stdout.splitlines()

    @property
    def prefixed_stderr_lines(self) -> list[str]:
        return [line for line in self.stderr.splitlines() if line.startswith(SETUP_STDERR_PREFIX)]


CALLER_CWD_NAME = "caller_cwd"


def run_script(
    tmp_path: Path, env: dict[str, str], *arguments: str, key_line_expected: bool = False, track_writes: bool = True
) -> ScriptRun:
    """Runs the script under `CALLER_UMASK`, then applies the output contract. `wrote` compares `tmp_path` around the run."""
    caller_cwd = tmp_path / CALLER_CWD_NAME
    caller_cwd.mkdir(exist_ok=True)
    assert_lib_env_confined(tmp_path, env, caller_cwd)
    before = snapshot_tree(tmp_path) if track_writes else None
    result = subprocess.run(
        ["bash", "-c", 'umask "$0" && exec "$@"', CALLER_UMASK, sys.executable, str(SETUP_SCRIPT), *arguments],
        env=env,
        cwd=caller_cwd,
        capture_output=True,
        text=True,
        check=False,
        timeout=SUBPROCESS_TIMEOUT_SECONDS,
    )
    wrote = track_writes and snapshot_tree(tmp_path) != before
    assert_setup_output_contract(
        result.stdout,
        result.stderr,
        returncode=result.returncode,
        is_check_run="--check" in arguments,
        key_line_expected=key_line_expected,
    )
    return ScriptRun(result.returncode, result.stdout, result.stderr, wrote)


def off_env(tmp_path: Path, **kwargs) -> dict[str, str]:
    """An account whose key reads off, with no archive root unless `create_root=True`."""
    kwargs.setdefault("create_root", False)
    env = build_archive_env(tmp_path, key_line=KEY_OFF_LINE, **kwargs)
    assert toml_bytes(env) == KEY_OFF_LINE.encode() + b"\n"
    return env


def toml_bytes(env: dict[str, str]) -> bytes:
    return account_config_file(Path(env["CLAUDE_CONFIG_DIR"])).read_bytes()


def account_line(env: dict[str, str]) -> str:
    return f"{SETUP_ACCOUNT_PREFIX}{Path(env['CLAUDE_CONFIG_DIR']).resolve()}"


def ready_root_line(env: dict[str, str]) -> str:
    return f"{SETUP_ROOT_READY_PREFIX}{archive_root(env).resolve()})"


def archive_ready_line(env: dict[str, str]) -> str:
    return f"{SETUP_ARCHIVE_READY_PREFIX}{account_directory(env)})"


def recording_cp_env(tmp_path: Path, env: dict[str, str], shim_dir_name: str = "shims") -> tuple[dict[str, str], Path]:
    """`env` with a `cp` shim first on PATH, and the shim's log, which stays empty until some run calls `cp`.

    The smoke test creates and removes a scratch directory, so a snapshot of the tree cannot show that it ran.
    """
    shim_dir = tmp_path / shim_dir_name
    copy_log = shim_dir / "cp.log"
    write_cp_shim(shim_dir, f'echo "$@" >> {shlex.quote(str(copy_log))}\nexec "$REAL_CP" "$@"')
    copy_log.touch()
    return shim_path_env(env, shim_dir), copy_log


def preview_folder(tmp_path: Path, folder: Path | str) -> tuple[str, str]:
    """The `Folder:` line of a `--check --folder` run from a scratch account, split into its folder and mount point."""
    scratch_env, copy_log = recording_cp_env(
        tmp_path, off_env(tmp_path, home_name="preview_home", config_dir=tmp_path / "preview_config"), "preview_shims"
    )
    run = run_script(tmp_path, scratch_env, "--check", "--folder", str(folder))
    assert copy_log.read_text() == ""
    return parse_folder_line(run.lines[2])


def preview_mount_point(tmp_path: Path, folder: Path) -> str:
    return preview_folder(tmp_path, folder)[1]


def seed_state_entry(env: dict[str, str]) -> Path:
    seeded = Path(env["HOME"]) / ".local" / "state" / "other-tool" / "seed.txt"
    seeded.parent.mkdir(parents=True)
    seeded.write_text("seed\n")
    return seeded


def _dangling_link(tmp_path):
    return build_archive_env(tmp_path, root_symlink_target=tmp_path / "gone_volume", create_symlink_target=False)


def _directory_without_marker(tmp_path):
    return build_archive_env(tmp_path, create_sentinel=False)


def _link_to_directory_without_marker(tmp_path):
    return build_archive_env(tmp_path, root_symlink_target=tmp_path / "volume", create_sentinel=False)


def _link_to_regular_file(tmp_path):
    env = build_archive_env(tmp_path, create_root=False)
    target = tmp_path / "plain_file"
    target.write_text("")
    archive_root(env).parent.mkdir(parents=True)
    archive_root(env).symlink_to(target)
    return env


def _link_to_itself(tmp_path):
    env = build_archive_env(tmp_path, create_root=False)
    archive_root(env).parent.mkdir(parents=True)
    archive_root(env).symlink_to(archive_root(env))
    return env


def _regular_file_at_root(tmp_path):
    env = build_archive_env(tmp_path, create_root=False)
    archive_root(env).parent.mkdir(parents=True)
    archive_root(env).write_text("")
    return env


def _marker_is_a_directory(tmp_path):
    env = build_archive_env(tmp_path, create_sentinel=False)
    (archive_root(env) / SENTINEL_NAME).mkdir()
    return env


def _state_is_a_regular_file(tmp_path):
    env = build_archive_env(tmp_path, create_root=False)
    (Path(env["HOME"]) / ".local").mkdir()
    (Path(env["HOME"]) / ".local" / "state").write_text("")
    return env


_UNUSABLE_ROOTS = [
    pytest.param(_dangling_link, "the archive root is a link to a path that does not exist", id="dangling-link"),
    pytest.param(_directory_without_marker, "the archive root has no readiness marker", id="directory-without-marker"),
    pytest.param(_link_to_directory_without_marker, "the archive root has no readiness marker", id="link-to-directory"),
    pytest.param(
        _link_to_regular_file, "the archive root is a link to something other than a directory", id="link-to-regular-file"
    ),
    pytest.param(_link_to_itself, "the archive root link cannot be followed (", id="link-to-itself"),
    pytest.param(
        _regular_file_at_root, "the archive root is neither a directory nor a link to one", id="regular-file"
    ),
    pytest.param(_marker_is_a_directory, "the readiness marker is not a regular file", id="marker-is-a-directory"),
    pytest.param(_state_is_a_regular_file, "the archive root path cannot be examined (", id="state-is-a-regular-file"),
]


def assert_unusable_root_line(line: str, reason_start: str) -> None:
    assert line.startswith(f"{SETUP_ROOT_UNUSABLE_PREFIX}{reason_start}") and line.endswith(")"), line


class TestUsage:
    @pytest.mark.parametrize(
        "arguments",
        [
            pytest.param(["--default-folder", "--folder", "/volume", "--confirm-disk", "/"], id="both-folder-options"),
            pytest.param(["--confirm-disk", "/"], id="confirm-disk-without-folder"),
            pytest.param(["--folder", "/volume"], id="folder-without-confirm-disk"),
            pytest.param(["--check", "--default-folder"], id="check-with-default-folder"),
            # The folder satisfies every other rule, so only the `--check` rule's confirm-disk clause can refuse.
            pytest.param(["--check", "--folder", "/volume", "--confirm-disk", "/"], id="check-with-confirm-disk"),
            pytest.param(["--folder", "relative/volume", "--confirm-disk", "/"], id="relative-folder"),
            pytest.param(["--check", "extra"], id="positional-argument"),
            pytest.param(["-h"], id="short-help"),
            pytest.param(["--help"], id="long-help"),
            pytest.param(["--chec"], id="abbreviated-option"),
        ],
    )
    def test_bad_arguments_exit_2_with_one_prefixed_line_and_write_nothing(self, tmp_path, arguments):
        env = off_env(tmp_path)

        run = run_script(tmp_path, env, *arguments)

        assert run.returncode == 2
        assert run.stdout == ""
        assert len(run.stderr.splitlines()) == 1
        assert run.prefixed_stderr_lines == run.stderr.splitlines()
        assert not run.wrote


_BROKEN_ENVIRONMENTS = [
    pytest.param(lambda tmp_path: {"HOME": "relative_home"}, SETUP_HOME_UNUSABLE_REASON, id="relative-home"),
    pytest.param(
        lambda tmp_path: {"HOME": str(tmp_path / "missing_home")}, SETUP_HOME_UNUSABLE_REASON, id="missing-home"
    ),
    pytest.param(
        lambda tmp_path: {"CLAUDE_CONFIG_DIR": "relative_config"}, SETUP_CONFIG_UNUSABLE_REASON, id="relative-config"
    ),
    pytest.param(
        lambda tmp_path: {"CLAUDE_CONFIG_DIR": str(tmp_path / "missing_config")},
        SETUP_CONFIG_UNUSABLE_REASON,
        id="missing-config",
    ),
]


class TestEnvironment:
    @pytest.mark.parametrize("mode", [["--check"], ["--default-folder"]], ids=["check", "real"])
    @pytest.mark.parametrize(("build_overrides", "reason"), _BROKEN_ENVIRONMENTS)
    def test_environment_refusal_exits_1_before_any_line_and_writes_nothing(self, tmp_path, mode, build_overrides, reason):
        env = off_env(tmp_path)
        env.update(build_overrides(tmp_path))

        run = run_script(tmp_path, env, *mode)

        assert run.returncode == 1
        assert run.stdout == ""
        assert len(run.prefixed_stderr_lines) == 1
        assert run.prefixed_stderr_lines[0].startswith(f"{SETUP_STDERR_PREFIX}{reason}; ")
        assert not run.wrote
        assert not (tmp_path / "missing_config").exists()
        assert not (tmp_path / "missing_home").exists()

    @pytest.mark.parametrize(
        ("arguments", "key_line", "writes_expected"),
        [(["--check"], ENABLING_LINE, False), ([], KEY_OFF_LINE, True)],
        ids=["check", "real"],
    )
    def test_symlinked_config_dir_is_named_and_written_by_its_target(
        self, tmp_path, arguments, key_line, writes_expected
    ):
        target = tmp_path / "real_config"
        env = build_archive_env(tmp_path, key_line=key_line, config_dir=target)
        link = tmp_path / "linked_config"
        link.symlink_to(target)

        run = run_script(tmp_path, {**env, "CLAUDE_CONFIG_DIR": str(link)}, *arguments)

        assert run.lines[0] == f"{SETUP_ACCOUNT_PREFIX}{target}"
        assert run.lines[-1] == f"{SETUP_ARCHIVE_READY_PREFIX}{archive_root(env) / account_component(target)})"
        assert run.returncode == 0
        assert run.wrote == writes_expected
        assert account_config_file(target).read_text() == ENABLING_LINE + "\n"
        assert os.path.islink(link)

    @pytest.mark.parametrize(
        ("spell_config_dir", "account_is_home_default"),
        [
            pytest.param(lambda config_dir: None, True, id="unset"),
            pytest.param(lambda config_dir: "", True, id="empty"),
            pytest.param(lambda config_dir: str(config_dir), False, id="plain"),
            pytest.param(lambda config_dir: f"{config_dir}/", False, id="trailing-slash"),
            pytest.param(lambda config_dir: f"{config_dir}//", False, id="doubled-trailing-slash"),
        ],
    )
    def test_each_config_dir_spelling_writes_only_the_account_it_names(
        self, tmp_path, spell_config_dir, account_is_home_default
    ):
        home_name = "spelled_home"
        home_default_config_dir = tmp_path / home_name / ".claude"
        config_dir = home_default_config_dir if account_is_home_default else tmp_path / "named_config"
        env = off_env(tmp_path, create_root=True, config_dir=config_dir, home_name=home_name)
        assert home_default_config_dir == Path(env["HOME"]) / ".claude"
        home_default_config_file = account_config_file(home_default_config_dir)
        if not account_is_home_default:
            home_default_config_dir.mkdir()
            home_default_config_file.write_text(KEY_OFF_LINE + "\n")
        # run_script creates its working directory, so create it first to keep it out of the changed paths.
        (tmp_path / CALLER_CWD_NAME).mkdir()
        before = snapshot_tree(tmp_path)

        spelling = spell_config_dir(config_dir)
        run_env = {name: value for name, value in env.items() if name != "CLAUDE_CONFIG_DIR"}
        if spelling is not None:
            run_env["CLAUDE_CONFIG_DIR"] = spelling

        run = run_script(tmp_path, run_env)

        after = snapshot_tree(tmp_path)
        changed_paths = {path for path in before.keys() | after.keys() if before.get(path) != after.get(path)}
        assert run.lines[0] == f"{SETUP_ACCOUNT_PREFIX}{config_dir.resolve()}"
        assert run.lines[-1] == f"{SETUP_ARCHIVE_READY_PREFIX}{archive_root(env) / account_component(config_dir)})"
        assert run.returncode == 0
        assert account_config_file(config_dir).read_text() == ENABLING_LINE + "\n"
        assert changed_paths == {str(account_config_file(config_dir).relative_to(tmp_path))}


class TestCheck:
    def test_absent_root_with_key_off_prints_account_and_root_only(self, tmp_path):
        env = off_env(tmp_path)

        run = run_script(tmp_path, env, "--check")

        assert run.lines == [account_line(env), SETUP_ROOT_NONE_LINE]
        assert run.returncode == 1
        assert not run.wrote

    def test_ready_root_with_key_on_prints_the_archive_line_and_exits_0(self, tmp_path):
        env = build_archive_env(tmp_path)

        run = run_script(tmp_path, env, "--check")

        assert run.lines == [account_line(env), ready_root_line(env), archive_ready_line(env)]
        assert run.returncode == 0
        assert not run.wrote

    def test_ready_root_with_key_off_prints_no_archive_line_and_exits_1(self, tmp_path):
        env = off_env(tmp_path, create_root=True)

        run = run_script(tmp_path, env, "--check")

        assert run.lines == [account_line(env), ready_root_line(env)]
        assert run.returncode == 1
        assert not run.wrote

    def test_quoted_non_boolean_key_prints_the_lib_reason_though_config_get_exits_1(self, tmp_path):
        env = build_archive_env(tmp_path, key_line='agent_branch_records = "true"')

        run = run_script(tmp_path, env, "--check")

        assert key_exit_status(env) == 1
        assert run.lines[2] == f"{SETUP_ARCHIVE_UNAVAILABLE_PREFIX}{reason_variables()['KEY_UNREADABLE']})"
        assert run.returncode == 1
        assert not run.wrote

    @pytest.mark.parametrize(("build_env", "reason_start"), _UNUSABLE_ROOTS)
    def test_unusable_root_prints_its_own_reason_and_leaves_it_unchanged(self, tmp_path, build_env, reason_start):
        env = build_env(tmp_path)

        run = run_script(tmp_path, env, "--check")

        assert run.lines[0] == account_line(env)
        assert_unusable_root_line(run.lines[1], reason_start)
        assert len(run.lines) == 3
        assert run.lines[2].startswith(SETUP_ARCHIVE_UNAVAILABLE_PREFIX)
        assert run.returncode == 1
        assert len(run.prefixed_stderr_lines) == 1
        assert not run.wrote

    @requires_non_root
    def test_root_directory_this_process_cannot_search_is_unusable_without_saying_the_marker_is_missing(self, tmp_path):
        env = build_archive_env(tmp_path)

        with mode_restored(archive_root(env), 0o600):
            run = run_script(tmp_path, env, "--check", track_writes=False)

        assert_unusable_root_line(run.lines[1], "the readiness marker cannot be checked (")
        assert "missing" not in run.lines[1]
        assert "no readiness marker" not in run.lines[1]

    def test_named_folder_with_an_absent_root_prints_the_folder_line_and_exits_1(self, tmp_path):
        env, copy_log = recording_cp_env(tmp_path, off_env(tmp_path))
        folder = make_empty_folder(tmp_path)

        run = run_script(tmp_path, env, "--check", "--folder", str(folder))

        folder_in_line, mount_point = parse_folder_line(run.lines[2])
        assert run.lines[:2] == [account_line(env), SETUP_ROOT_NONE_LINE]
        assert folder_in_line == str(folder.resolve())
        assert os.path.ismount(mount_point)
        assert run.returncode == 1
        assert not run.wrote
        assert copy_log.read_text() == ""

    def test_named_folder_contradicting_a_ready_root_is_refused_beside_the_archive_line(self, tmp_path):
        env, copy_log = recording_cp_env(tmp_path, build_archive_env(tmp_path))
        folder = make_empty_folder(tmp_path)

        run = run_script(tmp_path, env, "--check", "--folder", str(folder))

        assert run.lines == [
            account_line(env),
            ready_root_line(env),
            f"{SETUP_FOLDER_REFUSED_PREFIX}the archive root already exists and contradicts the folder option)",
            archive_ready_line(env),
        ]
        assert run.returncode == 1
        assert not run.wrote
        assert copy_log.read_text() == ""

    def test_a_stale_ledger_file_adds_no_line_beyond_the_documented_ones(self, tmp_path):
        env = build_archive_env(tmp_path)
        ledger = Path(env["CLAUDE_CONFIG_DIR"]) / "review-narrative-ledger" / "stale.jsonl"
        ledger.parent.mkdir()
        ledger.write_text("{}\n")
        sixty_days_ago = ledger.stat().st_mtime - 60 * 24 * 3600
        os.utime(ledger, (sixty_days_ago, sixty_days_ago))

        control_env = build_archive_env(tmp_path, config_dir=tmp_path / "control_config", home_name="control_home")
        control_ledger = Path(control_env["CLAUDE_CONFIG_DIR"]) / "review-narrative-ledger" / ledger.name
        control_ledger.parent.mkdir()
        shutil.copy2(ledger, control_ledger)
        assert_lib_env_confined(tmp_path, control_env, tmp_path)
        sweep = subprocess.run(
            [str(SETUP_SCRIPT.parent / "review-ledger.sh"), "clear-stale"],
            env=control_env,
            capture_output=True,
            check=True,
            timeout=SUBPROCESS_TIMEOUT_SECONDS,
        )
        assert not control_ledger.exists(), f"the control sweep kept the aged file: {sweep.stdout!r} {sweep.stderr!r}"

        run = run_script(tmp_path, env, "--check")

        assert run.lines == [account_line(env), ready_root_line(env), archive_ready_line(env)]
        assert ledger.exists()
        assert not run.wrote


class TestRealFormRefusals:
    @pytest.mark.parametrize(("build_env", "reason_start"), _UNUSABLE_ROOTS)
    def test_unusable_root_ends_the_run_before_any_write(self, tmp_path, build_env, reason_start):
        env = build_env(tmp_path)
        # With the key off, a run that went on to turn it on would change the bytes.
        account_config_file(Path(env["CLAUDE_CONFIG_DIR"])).write_text(KEY_OFF_LINE + "\n")
        before = toml_bytes(env)

        run = run_script(tmp_path, env)

        assert len(run.lines) == 2
        assert run.lines[0] == account_line(env)
        assert_unusable_root_line(run.lines[1], reason_start)
        assert run.returncode == 1
        assert not run.wrote
        assert toml_bytes(env) == before

    @pytest.mark.parametrize(
        ("build_env", "named", "reason"),
        [
            pytest.param(_directory_without_marker, False, "the archive root has no readiness marker", id="default-folder"),
            pytest.param(
                _dangling_link, True, "the archive root is a link to a path that does not exist", id="named-folder-confirmed"
            ),
        ],
    )
    def test_unusable_root_is_refused_under_the_default_folder_and_a_confirmed_named_folder(
        self, tmp_path, build_env, named, reason
    ):
        env = build_env(tmp_path)
        folder = make_empty_folder(tmp_path)
        arguments = real_form_arguments(folder, named, partial(preview_mount_point, tmp_path))

        run = run_script(tmp_path, env, *arguments)

        assert run.lines == [account_line(env), f"{SETUP_ROOT_UNUSABLE_PREFIX}{reason})"]
        assert run.returncode == 1
        assert not run.wrote
        if named:
            assert os.listdir(folder) == []

    def test_dangling_link_at_the_state_directory_reads_none_and_the_real_form_refuses_to_create_it(self, tmp_path):
        env = off_env(tmp_path)
        local = Path(env["HOME"]) / ".local"
        local.mkdir()
        (local / "state").symlink_to(tmp_path / "gone_state")

        check_run = run_script(tmp_path, env, "--check")
        real_run = run_script(tmp_path, env, "--default-folder")

        assert check_run.lines == [account_line(env), SETUP_ROOT_NONE_LINE]
        assert real_run.lines == [account_line(env), SETUP_ROOT_NONE_LINE]
        assert real_run.returncode == 1
        assert len(real_run.prefixed_stderr_lines) == 1
        assert SETUP_NEXT_HAND_FIX in real_run.prefixed_stderr_lines[0]
        assert not real_run.wrote
        assert not (tmp_path / "gone_state").exists()

    def test_no_root_and_no_folder_option_refuses_and_writes_nothing(self, tmp_path):
        env = off_env(tmp_path)

        run = run_script(tmp_path, env)

        assert run.lines == [account_line(env), SETUP_ROOT_NONE_LINE]
        assert run.returncode == 1
        assert 'See docs/agent-branch-records.md § "Setup" and ask the engineer.' in run.stderr
        assert SETUP_DOC_PATH in run.stderr
        assert not run.wrote

    @pytest.mark.parametrize(
        "key_line", ['agent_branch_records = "true"', "agent_branch_records true"], ids=["quoted-non-boolean", "unparsable-line"]
    )
    def test_unreadable_key_refuses_before_any_write_and_prints_the_lib_reason(self, tmp_path, key_line):
        env = build_archive_env(tmp_path, key_line=key_line, create_root=False)

        run = run_script(tmp_path, env, "--default-folder")

        assert run.lines == [
            account_line(env),
            SETUP_ROOT_NONE_LINE,
            f"{SETUP_ARCHIVE_UNAVAILABLE_PREFIX}{reason_variables()['KEY_UNREADABLE']})",
        ]
        assert run.returncode == 1
        assert SETUP_ARCHIVE_ROW_NEXT_STEP in run.prefixed_stderr_lines[0]
        assert not run.wrote


class TestDefaultFolder:
    @pytest.mark.parametrize("seeded", [False, True], ids=["no-local-directory", "state-holds-other-content"])
    def test_creates_a_mode_700_root_holding_only_the_marker_and_turns_the_key_on(self, tmp_path, seeded):
        env = off_env(tmp_path)
        seeded_file = seed_state_entry(env) if seeded else None

        run = run_script(tmp_path, env, "--default-folder")

        root = archive_root(env)
        assert setup_line_labels(run.lines) == [SETUP_ACCOUNT_LABEL, SETUP_ROOT_LABEL, SETUP_ROOT_LABEL, SETUP_ARCHIVE_LABEL]
        assert run.lines[1] == SETUP_ROOT_NONE_LINE
        assert run.lines[2] == f"{SETUP_ROOT_CREATED_PREFIX}{root.resolve()})"
        assert run.lines[3] == archive_ready_line(env)
        assert run.returncode == 0
        assert stat.S_IMODE(root.stat().st_mode) == 0o700
        assert os.listdir(root) == [SENTINEL_NAME]
        assert list(root.parent.glob(f"{SETUP_SCRATCH_PREFIX}*")) == []
        assert key_exit_status(env) == 0
        assert run_status(tmp_path, env).state == "ready"
        if seeded_file is not None:
            assert seeded_file.read_text() == "seed\n"

    def test_rerun_after_success_writes_nothing_and_runs_no_copy(self, tmp_path):
        env = off_env(tmp_path)
        first_run_env, first_run_copy_log = recording_cp_env(tmp_path, env, "first_run_shims")
        first_run = run_script(tmp_path, first_run_env, "--default-folder")
        shimmed_env, copy_log = recording_cp_env(tmp_path, env)

        second_run = run_script(tmp_path, shimmed_env, "--default-folder")

        assert first_run.returncode == 0
        assert "-RPp" in first_run_copy_log.read_text()
        assert CONFIG_WRITE_NOTICE in first_run.stderr
        assert second_run.lines == [account_line(env), ready_root_line(env), archive_ready_line(env)]
        assert second_run.returncode == 0
        assert not second_run.wrote
        # snapshot_tree ignores mtime, so a rewrite that changes no byte shows only in config-set.sh's own stderr line.
        assert CONFIG_WRITE_NOTICE not in second_run.stderr
        assert copy_log.read_text() == ""

    @pytest.mark.parametrize("unrelated_row", [None, "handoff_nudge = false"], ids=["no-config-file", "no-archive-row"])
    def test_account_without_an_archive_row_ends_ready_with_the_key_on_and_other_rows_kept(self, tmp_path, unrelated_row):
        env = build_archive_env(tmp_path, key_line=unrelated_row, create_root=False)
        if unrelated_row is None:
            account_config_file(Path(env["CLAUDE_CONFIG_DIR"])).unlink()
        unrelated_bytes = None if unrelated_row is None else toml_bytes(env)

        run = run_script(tmp_path, env, "--default-folder")

        assert run.lines[-1] == archive_ready_line(env)
        assert run.returncode == 0
        assert key_exit_status(env) == 0
        if unrelated_bytes is not None:
            assert unrelated_bytes in toml_bytes(env)


def _missing_folder(tmp_path: Path) -> Path:
    return tmp_path / "volume" / "missing"


def _regular_file_folder(tmp_path: Path) -> Path:
    folder = tmp_path / "volume_file"
    folder.write_text("")
    return folder


def _folder_with_a_dotfile(tmp_path: Path) -> Path:
    folder = make_empty_folder(tmp_path)
    (folder / ".DS_Store").write_text("")
    return folder


class TestNamedFolder:
    def test_confirmed_folder_is_linked_and_the_archive_ends_ready(self, tmp_path):
        env = off_env(tmp_path)
        folder = make_empty_folder(tmp_path)
        folder_line, mount_point = preview_folder(tmp_path, folder)

        run = run_script(tmp_path, env, "--folder", str(folder), "--confirm-disk", mount_point)

        root = archive_root(env)
        assert setup_line_labels(run.lines) == [
            SETUP_ACCOUNT_LABEL,
            SETUP_ROOT_LABEL,
            SETUP_FOLDER_LABEL,
            SETUP_ROOT_LABEL,
            SETUP_ARCHIVE_LABEL,
        ]
        assert run.lines[1] == SETUP_ROOT_NONE_LINE
        assert run.lines[2] == f"{SETUP_FOLDER_LABEL} {folder_line} (disk mounted at {mount_point})"
        assert run.lines[3] == f"{SETUP_ROOT_CREATED_PREFIX}{folder.resolve()})"
        assert run.lines[4] == archive_ready_line(env)
        assert run.returncode == 0
        assert os.readlink(root) == str(folder.resolve())
        assert os.listdir(folder) == [SENTINEL_NAME]
        assert list(folder.glob(f"{SETUP_SCRATCH_PREFIX}*")) == []

    def test_folder_and_config_dir_names_with_a_space_and_an_accent_are_printed_and_linked_intact(self, tmp_path):
        env = off_env(tmp_path, config_dir=tmp_path / "Café config")
        folder = make_empty_folder(tmp_path, "My Drivé")
        _, mount_point = preview_folder(tmp_path, folder)

        run = run_script(tmp_path, env, "--folder", str(folder), "--confirm-disk", mount_point)

        assert run.lines == [
            account_line(env),
            SETUP_ROOT_NONE_LINE,
            f"{SETUP_FOLDER_LABEL} {folder.resolve()} (disk mounted at {mount_point})",
            f"{SETUP_ROOT_CREATED_PREFIX}{folder.resolve()})",
            archive_ready_line(env),
        ]
        assert run.returncode == 0
        assert os.readlink(archive_root(env)) == str(folder.resolve())

    def test_symlinked_alias_links_the_realpath_and_a_rerun_naming_the_alias_matches(self, tmp_path):
        env = off_env(tmp_path)
        folder = make_empty_folder(tmp_path)
        alias = tmp_path / "alias_to_volume"
        alias.symlink_to(folder)
        previewed_folder, mount_point = preview_folder(tmp_path, alias)

        first_run = run_script(tmp_path, env, "--folder", str(alias), "--confirm-disk", mount_point)
        rerun = run_script(tmp_path, env, "--folder", str(alias), "--confirm-disk", _NOT_A_MOUNT)

        assert previewed_folder == str(folder.resolve())
        assert first_run.returncode == 0
        assert os.readlink(archive_root(env)) == str(folder.resolve())
        assert rerun.lines == [account_line(env), ready_root_line(env), archive_ready_line(env)]
        assert rerun.returncode == 0
        assert not rerun.wrote

    @pytest.mark.parametrize("confirmation", ["far-off-path", "mount-point-joined-with-dot"])
    def test_a_different_disk_confirmation_refuses_and_writes_nothing(self, tmp_path, confirmation):
        env, copy_log = recording_cp_env(tmp_path, off_env(tmp_path))
        folder = make_empty_folder(tmp_path)
        # The dot names the same directory on every host, so only an exact string comparison refuses it.
        confirmed = _NOT_A_MOUNT if confirmation == "far-off-path" else os.path.join(preview_folder(tmp_path, folder)[1], ".")

        run = run_script(tmp_path, env, "--folder", str(folder), "--confirm-disk", confirmed)

        assert setup_line_labels(run.lines) == [SETUP_ACCOUNT_LABEL, SETUP_ROOT_LABEL, SETUP_FOLDER_LABEL]
        assert run.returncode == 1
        assert SETUP_CONFIRM_DISK_MISMATCH_TEXT in run.prefixed_stderr_lines[0]
        assert not run.wrote
        assert copy_log.read_text() == ""

    @pytest.mark.parametrize(
        ("build_folder", "reason"),
        [
            pytest.param(
                _missing_folder, f"{SETUP_FOLDER_MISSING_REASON} ({os.strerror(errno.ENOENT)})", id="missing"
            ),
            pytest.param(
                _regular_file_folder, f"{SETUP_FOLDER_MISSING_REASON} ({os.strerror(errno.ENOTDIR)})", id="regular-file"
            ),
            pytest.param(_folder_with_a_dotfile, "the named folder is not empty, hidden entries included", id="single-dotfile"),
        ],
    )
    def test_folder_refusal_names_its_own_rule_under_check_and_the_real_form(self, tmp_path, build_folder, reason):
        env, copy_log = recording_cp_env(tmp_path, off_env(tmp_path))
        folder = build_folder(tmp_path)
        expected_lines = [account_line(env), SETUP_ROOT_NONE_LINE, f"{SETUP_FOLDER_REFUSED_PREFIX}{reason})"]

        check_run = run_script(tmp_path, env, "--check", "--folder", str(folder))
        real_run = run_script(tmp_path, env, "--folder", str(folder), "--confirm-disk", "/")

        assert check_run.lines == expected_lines
        assert check_run.returncode == 1
        assert not check_run.wrote
        assert real_run.lines == expected_lines
        assert real_run.returncode == 1
        assert not real_run.wrote
        assert copy_log.read_text() == ""

    @requires_non_root
    @pytest.mark.parametrize(("mode", "case"), [(0o500, "unwritable"), (0o600, "unsearchable")])
    def test_folder_the_user_cannot_use_is_refused_under_check_and_the_real_form(self, tmp_path, mode, case):
        env, copy_log = recording_cp_env(tmp_path, off_env(tmp_path))
        folder = make_empty_folder(tmp_path, f"volume_{case}")
        expected_lines = [
            account_line(env),
            SETUP_ROOT_NONE_LINE,
            f"{SETUP_FOLDER_REFUSED_PREFIX}the named folder is not readable, writable and searchable by the running user)",
        ]

        with mode_restored(folder, mode):
            check_run = run_script(tmp_path, env, "--check", "--folder", str(folder), track_writes=False)
            real_run = run_script(tmp_path, env, "--folder", str(folder), "--confirm-disk", "/", track_writes=False)

        assert check_run.lines == expected_lines
        assert real_run.lines == expected_lines
        assert real_run.returncode == 1
        assert not archive_root(env).parent.exists()
        assert copy_log.read_text() == ""


class TestReadyRoot:
    @pytest.mark.parametrize(
        ("linked", "arguments"),
        [
            pytest.param(False, ["--default-folder"], id="matching-default-folder"),
            pytest.param(True, ["--folder", "{volume}", "--confirm-disk", _NOT_A_MOUNT], id="matching-folder-without-the-disk"),
        ],
    )
    def test_ready_root_with_key_on_and_no_contradicting_option_exits_0_and_writes_nothing(self, tmp_path, linked, arguments):
        volume = tmp_path / "volume"
        env = build_archive_env(tmp_path, root_symlink_target=volume if linked else None)

        run = run_script(tmp_path, env, *(argument.format(volume=volume) for argument in arguments))

        assert run.lines == [account_line(env), ready_root_line(env), archive_ready_line(env)]
        assert run.returncode == 0
        assert not run.wrote

    @pytest.mark.parametrize(
        ("linked", "arguments"),
        [
            pytest.param(False, ["--folder", "{other}", "--confirm-disk", "/"], id="folder-against-unlinked-root"),
            pytest.param(True, ["--default-folder"], id="default-folder-against-linked-root"),
            pytest.param(True, ["--folder", "{other}", "--confirm-disk", "/"], id="other-folder-against-linked-root"),
        ],
    )
    def test_contradicting_option_is_refused_and_writes_nothing(self, tmp_path, linked, arguments):
        env, copy_log = recording_cp_env(
            tmp_path, build_archive_env(tmp_path, root_symlink_target=tmp_path / "volume" if linked else None)
        )
        other = make_empty_folder(tmp_path, "other_volume")

        run = run_script(tmp_path, env, *(argument.format(other=other) for argument in arguments))

        assert run.lines[:2] == [account_line(env), ready_root_line(env)]
        assert run.lines[2] == f"{SETUP_FOLDER_REFUSED_PREFIX}the archive root already exists and contradicts the folder option)"
        assert len(run.lines) == 3
        assert run.returncode == 1
        assert not run.wrote
        assert copy_log.read_text() == ""


class TestLaterAccount:
    @pytest.mark.parametrize("linked", [False, True], ids=["unlinked-root", "linked-root"])
    def test_ready_root_with_key_off_gets_the_key_on_and_the_root_is_left_alone(self, tmp_path, linked):
        env = off_env(tmp_path, create_root=True, root_symlink_target=tmp_path / "volume" if linked else None)
        shimmed_env, copy_log = recording_cp_env(tmp_path, env)
        root_before = snapshot_tree(archive_root(env))

        run = run_script(tmp_path, shimmed_env)
        rerun = run_script(tmp_path, shimmed_env)

        assert run.lines == [account_line(env), ready_root_line(env), archive_ready_line(env)]
        assert run.returncode == 0
        assert key_exit_status(env) == 0
        assert snapshot_tree(archive_root(env)) == root_before
        assert copy_log.read_text() == ""
        assert rerun.returncode == 0
        assert not rerun.wrote


def _write_failing_tool_shim(shim_dir: Path, scenario: str) -> None:
    """One smoke-test failure. The `mv` shim fails only the smoke operand and hands every other call to the real `mv`."""
    if scenario == "altering-cp":
        write_cp_shim(shim_dir, '"$REAL_CP" "$@" && touch copy/dir/extra')
    elif scenario == "failing-mv":
        write_shim(shim_dir, "mv", f'if [ "$1" = copy/file ]; then exit 1; fi\nexec {shutil.which("mv")} "$@"')
    else:
        write_cp_shim(shim_dir, f"echo {_CP_FAILURE_MARKER}\necho {_CP_FAILURE_MARKER} >&2\nexit 17")


_SMOKE_SCENARIOS = [
    pytest.param("altering-cp", "diff exited with status 1", id="altering-cp"),
    pytest.param("failing-mv", "mv exited with status 1", id="failing-mv"),
    pytest.param("failing-cp", "cp exited with status 17", id="failing-cp"),
]


class TestSmokeTest:
    @pytest.mark.parametrize("named", [False, True], ids=["default-folder", "named-folder"])
    def test_cp_copies_inside_a_scratch_directory_before_any_readiness_marker_exists(self, tmp_path, named):
        env = off_env(tmp_path)
        shim_dir, copy_log = tmp_path / "shims", tmp_path / "shims" / "cp.log"
        write_cp_shim(
            shim_dir,
            f'printf "%s|%s|%s\\n" "$*" "$PWD" "$(find "$SCAN_ROOT" -name {SENTINEL_NAME} | wc -l | tr -d " ")" >> {copy_log}\n'
            'exec "$REAL_CP" "$@"',
        )
        copy_log.touch()
        folder = make_empty_folder(tmp_path)
        arguments = real_form_arguments(folder, named, partial(preview_mount_point, tmp_path))
        staging = folder if named else Path(env["HOME"]) / ".local" / "state"

        # tmp_path holds HOME and the named folder, so the scan covers every path the run can write.
        run = run_script(tmp_path, {**shim_path_env(env, shim_dir), "SCAN_ROOT": str(tmp_path)}, *arguments)

        assert run.returncode == 0
        (copy_arguments, working_directory, marker_count) = copy_log.read_text().strip().split("|")
        assert copy_arguments.split()[0] == "-RPp"
        assert Path(working_directory).resolve().parent == staging.resolve()
        assert Path(working_directory).name.startswith(SETUP_SCRATCH_PREFIX)
        assert marker_count == "0"

    @pytest.mark.parametrize("named", [False, True], ids=["default-folder", "named-folder"])
    @pytest.mark.parametrize(("scenario", "refusal_text"), _SMOKE_SCENARIOS)
    def test_failed_smoke_tool_refuses_and_leaves_nothing_behind(self, tmp_path, named, scenario, refusal_text):
        env = off_env(tmp_path)
        seed_state_entry(env)
        shim_dir = tmp_path / "shims"
        _write_failing_tool_shim(shim_dir, scenario)
        folder = make_empty_folder(tmp_path)
        arguments = real_form_arguments(folder, named, partial(preview_mount_point, tmp_path))

        run = run_script(tmp_path, shim_path_env(env, shim_dir), *arguments)

        assert run.returncode == 1
        assert refusal_text in run.prefixed_stderr_lines[0]
        assert _CP_FAILURE_MARKER not in run.stdout + run.stderr
        assert not run.wrote
        assert len(run.prefixed_stderr_lines) == 1


class TestInterrupt:
    @pytest.mark.parametrize("signal_name", ["TERM", "HUP"])
    def test_signal_during_the_smoke_test_undoes_the_run_and_leaves_the_key_alone(self, tmp_path, signal_name):
        env = off_env(tmp_path)
        seed_state_entry(env)
        shim_dir = tmp_path / "shims"
        write_cp_shim(shim_dir, f'kill -{signal_name} "$PPID"\nexec "$REAL_CP" "$@"')
        folder = make_empty_folder(tmp_path)
        _, mount_point = preview_folder(tmp_path, folder)

        run = run_script(tmp_path, shim_path_env(env, shim_dir), "--folder", str(folder), "--confirm-disk", mount_point)

        assert run.returncode == 1
        assert SETUP_INTERRUPT_MARKER in run.prefixed_stderr_lines[-1]
        assert not run.wrote


_MALFORMED_LINE_THAT_BLOCKS_WRITES = "this line is not valid"


class TestAfterTheArchiveIsLive:
    @pytest.mark.parametrize("named", [False, True], ids=["default-folder", "named-folder"])
    def test_failed_key_write_leaves_the_new_root_live_and_prints_the_key_line(self, tmp_path, named):
        env = build_archive_env(tmp_path, key_line=KEY_OFF_LINE + "\n" + _MALFORMED_LINE_THAT_BLOCKS_WRITES, create_root=False)
        folder = make_empty_folder(tmp_path)
        arguments = real_form_arguments(folder, named, partial(preview_mount_point, tmp_path))
        before = toml_bytes(env)

        run = run_script(tmp_path, env, *arguments, key_line_expected=True)

        assert run.returncode == 1
        assert run.lines[-1].startswith(SETUP_ROOT_CREATED_PREFIX)
        assert len(run.prefixed_stderr_lines) == 2
        assert "config-set.sh exited with status 1" in run.prefixed_stderr_lines[0]
        assert os.path.isfile(archive_root(env) / SENTINEL_NAME)
        assert os.path.islink(archive_root(env)) == named
        assert toml_bytes(env) == before

    @pytest.mark.parametrize("linked", [False, True], ids=["unlinked-root", "linked-root"])
    def test_existing_archive_and_its_content_survive_a_failed_key_write(self, tmp_path, linked):
        env = build_archive_env(
            tmp_path,
            key_line=KEY_OFF_LINE + "\n" + _MALFORMED_LINE_THAT_BLOCKS_WRITES,
            root_symlink_target=tmp_path / "volume" if linked else None,
        )
        content = account_directory(env) / "branches" / "kept" / "file.txt"
        content.parent.mkdir(parents=True)
        content.write_text("archived\n")
        root_before = snapshot_tree(archive_root(env))

        run = run_script(tmp_path, env, key_line_expected=True)

        assert run.returncode == 1
        assert len(run.prefixed_stderr_lines) == 2
        assert snapshot_tree(archive_root(env)) == root_before
        assert os.path.islink(archive_root(env)) == linked
        assert content.read_text() == "archived\n"

    @requires_non_root
    @pytest.mark.parametrize(
        ("key_line", "key_line_expected"), [(KEY_OFF_LINE, True), (ENABLING_LINE, False)], ids=["key-off", "key-on"]
    )
    def test_read_only_account_directory_ends_unavailable_and_keeps_the_archive(self, tmp_path, key_line, key_line_expected):
        env = build_archive_env(tmp_path, key_line=key_line)
        content = account_directory(env) / "branches" / "kept" / "file.txt"
        content.parent.mkdir(parents=True)
        content.write_text("archived\n")

        with read_only(account_directory(env)):
            run = run_script(tmp_path, env, key_line_expected=key_line_expected, track_writes=False)

        assert run.returncode == 1
        refusal_line = next(line for line in run.prefixed_stderr_lines if SETUP_DID_NOT_END_READY_REASON in line)
        assert SETUP_ARCHIVE_ROW_NEXT_STEP in refusal_line
        assert run.lines[-1] == f"{SETUP_ARCHIVE_UNAVAILABLE_PREFIX}{reason_variables()['ACCOUNT_NOT_WRITABLE']})"
        assert key_exit_status(env) == 0
        assert content.read_text() == "archived\n"
        assert os.path.isfile(archive_root(env) / SENTINEL_NAME)


class TestDocument:
    # Headings are spelled out, not imported from the script, so renaming one in the doc fails here.
    @pytest.mark.parametrize("heading", ["Setup", "Fail direction", "Ledger copies", "When a script refuses"])
    def test_heading_stays_because_the_script_cites_it(self, heading):
        assert f"\n## {heading}\n" in (REPO_ROOT / SETUP_DOC_PATH).read_text()
