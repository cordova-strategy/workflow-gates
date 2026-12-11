"""In-process fault-injection tests for setup-branch-records-archive.py.

The script is loaded after each case's HOME and CLAUDE_CONFIG_DIR are set under `tmp_path`, so a path derived at
import also lands there. Its entry point runs in this process, with children still real unless a case patches
`run_child`, the one seam every child process goes through. The unpatched runs are in
test_setup_branch_records_archive.py.
"""
from __future__ import annotations

import errno
import importlib.util
import os
import signal
import sys
import types
from dataclasses import dataclass
from pathlib import Path

import pytest

from . import _branch_records_helpers as records_helpers
from ._branch_records_helpers import (
    KEY_OFF_LINE,
    SENTINEL_NAME,
    SETUP_ACCOUNT_LABEL,
    SETUP_ARCHIVE_ROW_NEXT_STEP,
    SETUP_CONFIRM_DISK_MISMATCH_TEXT,
    SETUP_HOME_UNUSABLE_REASON,
    SETUP_INTERRUPT_MARKER,
    SETUP_NEXT_HAND_FIX,
    SETUP_NEXT_RERUN_CHECK_JOIN,
    SETUP_ROOT_LABEL,
    SETUP_SCRATCH_PREFIX,
    SETUP_SCRIPT,
    SETUP_STDERR_PREFIX,
    account_config_file,
    archive_root,
    assert_lib_env_confined,
    assert_setup_output_contract,
    build_archive_env,
    key_exit_status,
    make_empty_folder,
    parse_folder_line,
    real_form_arguments,
    setup_line_labels,
    snapshot_tree,
)

# The fixtures live once in the helper module. An import would trip F811 on every test parameter that names one.
process_isolation = records_helpers.process_isolation

_HANDLED_SIGNALS = (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)


@dataclass(frozen=True)
class InProcessRun:
    returncode: int
    stdout: str
    stderr: str

    @property
    def lines(self) -> list[str]:
        return self.stdout.splitlines()


class Harness:
    def __init__(self, module, env: dict[str, str], tmp_path: Path, capfd):
        self.module = module
        self.env = env
        self.tmp_path = tmp_path
        self.capfd = capfd

    @property
    def root(self) -> Path:
        return archive_root(self.env)

    @property
    def toml_path(self) -> Path:
        return account_config_file(Path(self.env["CLAUDE_CONFIG_DIR"]))

    def run(self, *arguments: str, key_line_expected: bool = False, confine: bool = True) -> InProcessRun:
        """Calls the entry point and applies the output contract. A KeyboardInterrupt that escapes fails the case."""
        if confine:
            assert_lib_env_confined(self.tmp_path, dict(os.environ), Path.cwd())
        self.capfd.readouterr()
        try:
            returncode = self.module.main(list(arguments))
        except KeyboardInterrupt:
            pytest.fail(f"main({list(arguments)}) let a KeyboardInterrupt escape")
        captured = self.capfd.readouterr()
        assert_setup_output_contract(
            captured.out,
            captured.err,
            returncode=returncode,
            is_check_run="--check" in arguments,
            key_line_expected=key_line_expected,
        )
        return InProcessRun(returncode, captured.out, captured.err)

    def mount_point_of(self, folder: Path) -> str:
        return parse_folder_line(self.run("--check", "--folder", str(folder)).lines[2])[1]


@pytest.fixture()
def harness(tmp_path, monkeypatch, capfd) -> Harness:
    env = build_archive_env(tmp_path, key_line=KEY_OFF_LINE, create_root=False)
    monkeypatch.setenv("HOME", env["HOME"])
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", env["CLAUDE_CONFIG_DIR"])
    spec = importlib.util.spec_from_file_location("setup_branch_records_archive_under_test", SETUP_SCRIPT)
    module = importlib.util.module_from_spec(spec)
    # The module's dataclasses look their own module up in sys.modules while they are defined.
    monkeypatch.setitem(sys.modules, spec.name, module)
    spec.loader.exec_module(module)
    saved_handlers = {signal_number: signal.getsignal(signal_number) for signal_number in _HANDLED_SIGNALS}
    yield Harness(module, env, tmp_path, capfd)
    for signal_number, handler in saved_handlers.items():
        signal.signal(signal_number, handler)


def spy_on_os(function_name: str, recorded_calls: list[str]):
    """Records a call and still runs the real function, because pytest's own teardown calls `os` too."""
    real_function = getattr(os, function_name)

    def spy(*args, **kwargs):
        recorded_calls.append(function_name)
        return real_function(*args, **kwargs)

    return spy


class FakeChildren:
    def __init__(
        self,
        module,
        stderr_by_script: dict[str, str] | None = None,
        stdout_by_script: dict[str, str] | None = None,
        **returncodes_by_script: int,
    ):
        self.module = module
        self.stderr_by_script = stderr_by_script or {}
        self.stdout_by_script = stdout_by_script or {}
        self.returncodes_by_script = returncodes_by_script
        self.calls: list[list[str]] = []

    def __call__(self, argv, *, cwd=None, capture_stderr=False):
        self.calls.append(argv)
        script_name = Path(argv[0]).name
        scripted_stderr = self.stderr_by_script.get(script_name, "")
        # A real child inherits the process's stderr unless the caller captures it.
        if not capture_stderr:
            sys.stderr.write(scripted_stderr)
        return self.module.ChildResult(
            self.returncodes_by_script[script_name],
            self.stdout_by_script.get(script_name, ""),
            scripted_stderr if capture_stderr else "",
        )


class TestHomeRefusal:
    @pytest.mark.parametrize("home_state", ["empty", "unset"])
    def test_unusable_home_refuses_before_any_line_or_write(self, harness, monkeypatch, home_state):
        recorded_calls = []
        # The spies below delegate, so a regressed HOME check would write relative to the cwd, which must not be the checkout.
        monkeypatch.chdir(harness.tmp_path)
        monkeypatch.setattr(harness.module, "run_child", lambda *args, **kwargs: recorded_calls.append("run_child"))
        for function_name in ("makedirs", "mkdir", "symlink", "open"):
            monkeypatch.setattr(os, function_name, spy_on_os(function_name, recorded_calls))
        if home_state == "empty":
            monkeypatch.setenv("HOME", "")
        else:
            monkeypatch.delenv("HOME")
            # A fallback through the password database would still land under tmp_path.
            fake_entry = types.SimpleNamespace(pw_dir=str(harness.tmp_path / "password_database_home"))
            monkeypatch.setattr("pwd.getpwuid", lambda uid: fake_entry)

        run = harness.run("--default-folder", confine=False)

        assert run.returncode == 1
        assert run.stdout == ""
        assert SETUP_HOME_UNUSABLE_REASON in run.stderr
        assert recorded_calls == []


class TestKeyRead:
    def test_config_get_exit_3_refuses_before_any_write(self, harness, monkeypatch):
        fake_children = FakeChildren(harness.module, **{"review-ledger.sh": 0, "config-get.sh": 3})
        monkeypatch.setattr(harness.module, "run_child", fake_children)
        before = snapshot_tree(harness.tmp_path)

        run = harness.run("--default-folder")

        assert run.returncode == 1
        assert setup_line_labels(run.lines) == [SETUP_ACCOUNT_LABEL, SETUP_ROOT_LABEL]
        assert "the archive setting could not be read" in run.stderr
        assert SETUP_ARCHIVE_ROW_NEXT_STEP in run.stderr
        assert [Path(argv[0]).name for argv in fake_children.calls] == ["review-ledger.sh", "config-get.sh"]
        assert snapshot_tree(harness.tmp_path) == before

    @pytest.mark.parametrize("mode", [["--check"], ["--default-folder"]], ids=["check", "real"])
    def test_failed_clear_stale_refuses_naming_the_command_and_prints_no_archive_line(self, harness, monkeypatch, mode):
        stderr_marker = "clear-stale-stderr-marker-7d2f"
        fake_children = FakeChildren(
            harness.module, {"review-ledger.sh": f"{stderr_marker}\n"}, **{"review-ledger.sh": 2, "config-get.sh": 1}
        )
        monkeypatch.setattr(harness.module, "run_child", fake_children)
        before = snapshot_tree(harness.tmp_path)

        run = harness.run(*mode)

        assert run.returncode == 1
        assert setup_line_labels(run.lines) == [SETUP_ACCOUNT_LABEL, SETUP_ROOT_LABEL]
        assert "review-ledger.sh clear-stale exited with status 2" in run.stderr
        assert run.stderr.count(stderr_marker) == 1
        assert run.stderr.index(stderr_marker) < run.stderr.index(SETUP_STDERR_PREFIX)
        assert snapshot_tree(harness.tmp_path) == before


def mount_point_until_the_marker_exists(folder: Path):
    """Keyed to the marker file, not to a call count, so the mark drops when the marker is created,
    however many comparisons come first.
    """
    folder_path = str(folder.resolve())
    return lambda path: str(path) == "/" or (str(path) == folder_path and not (folder / SENTINEL_NAME).exists())


class TestMountPoints:
    def test_walk_returns_the_nearest_marked_directory_and_the_input_itself(self, harness, monkeypatch):
        marked = {"/", str(harness.tmp_path / "mount")}
        monkeypatch.setattr(os.path, "ismount", lambda path: str(path) in marked)

        nested = harness.module.nearest_mount_point(str(harness.tmp_path / "mount" / "nested" / "folder"))
        itself = harness.module.nearest_mount_point(str(harness.tmp_path / "mount"))
        unmarked = harness.module.nearest_mount_point(str(harness.tmp_path / "elsewhere"))

        assert nested == str(harness.tmp_path / "mount")
        assert itself == str(harness.tmp_path / "mount")
        assert unmarked == "/"

    def test_preview_of_a_symlink_names_the_resolved_folder_and_the_mount_point_of_its_target(self, harness, monkeypatch):
        folder = make_empty_folder(harness.tmp_path)
        alias = harness.tmp_path / "alias_to_volume"
        alias.symlink_to(folder)
        resolved_folder = str(folder.resolve())
        # ismount is False for a symlink, so a walk that starts at the alias passes the target's mark and reaches "/".
        marked = {"/", resolved_folder}
        monkeypatch.setattr(os.path, "ismount", lambda path: str(path) in marked)

        run = harness.run("--check", "--folder", str(alias))

        assert parse_folder_line(run.lines[2]) == (resolved_folder, resolved_folder)

    def test_real_form_confirmed_against_the_target_mount_point_links_a_symlinked_folder(self, harness, monkeypatch):
        folder = make_empty_folder(harness.tmp_path)
        alias = harness.tmp_path / "alias_to_volume"
        alias.symlink_to(folder)
        resolved_folder = str(folder.resolve())
        # ismount is False for a symlink, so the disk recheck after the marker is created must walk from the resolved folder.
        marked = {"/", resolved_folder}
        monkeypatch.setattr(os.path, "ismount", lambda path: str(path) in marked)

        run = harness.run("--folder", str(alias), "--confirm-disk", resolved_folder)

        assert "disk changed" not in run.stderr
        assert os.readlink(harness.root) == resolved_folder

    def test_unmarking_the_directory_after_the_preview_refuses_the_earlier_confirmation(self, harness, monkeypatch):
        folder = make_empty_folder(harness.tmp_path)
        marked = {"/", str(folder.resolve())}
        monkeypatch.setattr(os.path, "ismount", lambda path: str(path) in marked)
        confirmed_mount_point = harness.mount_point_of(folder)
        marked.discard(str(folder.resolve()))
        before = snapshot_tree(harness.tmp_path)

        run = harness.run("--folder", str(folder), "--confirm-disk", confirmed_mount_point)

        assert confirmed_mount_point == str(folder.resolve())
        assert run.returncode == 1
        assert SETUP_CONFIRM_DISK_MISMATCH_TEXT in run.stderr
        assert snapshot_tree(harness.tmp_path) == before

    def test_mark_that_changes_once_the_marker_exists_undoes_the_run(self, harness, monkeypatch):
        folder = make_empty_folder(harness.tmp_path)
        folder_path = str(folder.resolve())
        monkeypatch.setattr(os.path, "ismount", mount_point_until_the_marker_exists(folder))
        toml_before = harness.toml_path.read_bytes()

        run = harness.run("--folder", str(folder), "--confirm-disk", folder_path)

        assert run.returncode == 1
        assert "disk changed" in run.stderr
        assert not os.path.lexists(harness.root)
        assert os.listdir(folder) == []
        assert harness.toml_path.read_bytes() == toml_before


class TestFaults:
    def test_every_interrupting_signal_raises_keyboard_interrupt_whatever_disposition_it_inherited(self, harness):
        signal.signal(signal.SIGINT, signal.SIG_IGN)

        harness.run("--check")

        for interrupting_signal in _HANDLED_SIGNALS:
            with pytest.raises(KeyboardInterrupt):
                signal.getsignal(interrupting_signal)(interrupting_signal, None)

    def test_interrupt_at_the_disk_recheck_undoes_the_run(self, harness, monkeypatch):
        folder = make_empty_folder(harness.tmp_path)
        folder_path = str(folder.resolve())
        confirmed_mount_point = harness.mount_point_of(folder)
        real_ismount = os.path.ismount

        def interrupt_once_the_marker_exists(path):
            if (folder / SENTINEL_NAME).exists():
                raise KeyboardInterrupt
            return real_ismount(path)

        monkeypatch.setattr(os.path, "ismount", interrupt_once_the_marker_exists)
        toml_before = harness.toml_path.read_bytes()

        run = harness.run("--folder", folder_path, "--confirm-disk", confirmed_mount_point)

        assert run.returncode == 1
        assert SETUP_INTERRUPT_MARKER in run.stderr
        assert not os.path.lexists(harness.root)
        assert os.listdir(folder) == []
        assert harness.toml_path.read_bytes() == toml_before

    @pytest.mark.parametrize("named", [False, True], ids=["default-folder", "named-folder"])
    def test_interrupt_right_after_the_go_live_call_returns_keeps_the_archive_live_and_undoes_nothing(
        self, harness, monkeypatch, named
    ):
        folder = make_empty_folder(harness.tmp_path)
        arguments = real_form_arguments(folder, named, harness.mount_point_of)
        real_symlink, real_open = os.symlink, os.open

        def interrupt_after_the_link_is_made(source, destination, *args, **kwargs):
            real_symlink(source, destination, *args, **kwargs)
            if Path(destination) == harness.root:
                raise KeyboardInterrupt

        def interrupt_after_the_root_marker_is_created(path, flags, *args, **kwargs):
            descriptor = real_open(path, flags, *args, **kwargs)
            if Path(path) == harness.root / SENTINEL_NAME:
                os.close(descriptor)
                raise KeyboardInterrupt
            return descriptor

        monkeypatch.setattr(os, "symlink", interrupt_after_the_link_is_made)
        monkeypatch.setattr(os, "open", interrupt_after_the_root_marker_is_created)
        toml_before = harness.toml_path.read_bytes()

        run = harness.run(*arguments)

        assert run.returncode == 1
        assert SETUP_INTERRUPT_MARKER in run.stderr
        assert os.path.isfile(harness.root / SENTINEL_NAME)
        assert harness.root.is_symlink() == named
        assert os.listdir(folder) == ([SENTINEL_NAME] if named else [])
        assert harness.toml_path.read_bytes() == toml_before

    @pytest.mark.parametrize(
        ("failing_script", "failure", "interrupt_expected"),
        [
            pytest.param("config-set.sh", KeyboardInterrupt, True, id="interrupt-at-config-set"),
            pytest.param("review-ledger.sh", KeyboardInterrupt, True, id="interrupt-at-the-last-clear-stale"),
            pytest.param("review-ledger.sh", RuntimeError, False, id="runtime-error-at-the-last-clear-stale"),
        ],
    )
    def test_fault_after_the_archive_is_live_keeps_it_and_prints_the_key_line(
        self, harness, monkeypatch, failing_script, failure, interrupt_expected
    ):
        real_run_child = harness.module.run_child
        calls = []

        def fail_at_the_chosen_call(argv, **kwargs):
            script_name = Path(argv[0]).name
            calls.append(script_name)
            # The key read is the first clear-stale call. Only the one after config-set.sh fails.
            if script_name == failing_script and (script_name == "config-set.sh" or calls.count("review-ledger.sh") == 2):
                raise failure("injected")
            return real_run_child(argv, **kwargs)

        monkeypatch.setattr(harness.module, "run_child", fail_at_the_chosen_call)

        run = harness.run("--default-folder", key_line_expected=True)

        assert run.returncode == 1
        assert os.path.isfile(harness.root / SENTINEL_NAME)
        assert calls.count("config-set.sh") == 1
        assert (SETUP_INTERRUPT_MARKER in run.stderr) == interrupt_expected
        if failure is RuntimeError:
            assert "RuntimeError" in run.stderr
            assert "injected" not in run.stderr
        if failing_script == "review-ledger.sh":
            assert key_exit_status(os.environ.copy()) == 0

    @pytest.mark.parametrize("named", [False, True], ids=["default-folder", "named-folder"])
    def test_enospc_creating_the_marker_refuses_by_role_and_undoes_the_run(self, harness, monkeypatch, named):
        folder = make_empty_folder(harness.tmp_path)
        arguments = real_form_arguments(folder, named, harness.mount_point_of)
        real_open = os.open

        def fail_for_the_marker(path, *args, **kwargs):
            if str(path).endswith(SENTINEL_NAME):
                raise OSError(errno.ENOSPC, os.strerror(errno.ENOSPC), str(path))
            return real_open(path, *args, **kwargs)

        monkeypatch.setattr(os, "open", fail_for_the_marker)

        run = harness.run(*arguments)

        assert run.returncode == 1
        assert "creating the readiness marker" in run.stderr
        assert "No space left on device" in run.stderr
        assert SETUP_NEXT_HAND_FIX in run.stderr
        assert not os.path.lexists(harness.root)
        assert os.listdir(folder) == []
        assert list(harness.root.parent.glob(f"{SETUP_SCRATCH_PREFIX}*")) == []

    @pytest.mark.parametrize("call_name", ["mkdir", "symlink"])
    def test_entry_that_appears_at_the_root_path_survives_and_the_run_leaves_nothing_of_its_own(
        self, harness, monkeypatch, call_name
    ):
        folder = make_empty_folder(harness.tmp_path)
        arguments = real_form_arguments(folder, call_name == "symlink", harness.mount_point_of)
        real_call = getattr(os, call_name)
        real_mkdir = os.mkdir

        def collide_at_the_root(path, *args, **kwargs):
            if Path(args[0] if call_name == "symlink" else path) == harness.root:
                real_mkdir(harness.root)
            return real_call(path, *args, **kwargs)

        monkeypatch.setattr(os, call_name, collide_at_the_root)

        run = harness.run(*arguments)

        refusal_line = next(line for line in run.stderr.splitlines() if "an entry already exists there" in line)
        assert run.returncode == 1
        assert SETUP_NEXT_RERUN_CHECK_JOIN in refusal_line
        assert SETUP_NEXT_HAND_FIX not in refusal_line
        assert harness.root.is_dir() and not harness.root.is_symlink()
        assert os.listdir(harness.root) == []
        assert os.listdir(folder) == []
        assert list(harness.root.parent.glob(f"{SETUP_SCRATCH_PREFIX}*")) == []

    def test_failed_undo_of_the_folder_marker_warns_once_by_role_without_a_path_and_ends_the_run(self, harness, monkeypatch):
        folder = make_empty_folder(harness.tmp_path)
        folder_path = str(folder.resolve())
        monkeypatch.setattr(os.path, "ismount", mount_point_until_the_marker_exists(folder))
        real_unlink = os.unlink

        def fail_for_the_folder_marker(path, *args, **kwargs):
            if Path(path) == folder.resolve() / SENTINEL_NAME:
                raise OSError(errno.EIO, os.strerror(errno.EIO), str(path))
            return real_unlink(path, *args, **kwargs)

        monkeypatch.setattr(os, "unlink", fail_for_the_folder_marker)

        run = harness.run("--folder", folder_path, "--confirm-disk", folder_path)

        undo_lines = [line for line in run.stderr.splitlines() if "could not undo" in line]
        assert run.returncode == 1
        assert "disk changed" in run.stderr
        assert len(undo_lines) == 1
        assert "the readiness marker in the named folder may remain" in undo_lines[0]
        assert folder_path not in run.stderr
        assert os.strerror(errno.EIO) not in run.stderr
        assert os.listdir(folder) == [SENTINEL_NAME]

    def test_scratch_directory_that_cannot_be_removed_refuses_and_warns_by_role(self, harness, monkeypatch):
        real_rmtree = harness.module.shutil.rmtree

        def fail_for_the_scratch_directory(path, *args, **kwargs):
            if Path(path).name.startswith(SETUP_SCRATCH_PREFIX):
                raise OSError(errno.EIO, os.strerror(errno.EIO), str(path))
            return real_rmtree(path, *args, **kwargs)

        monkeypatch.setattr(harness.module.shutil, "rmtree", fail_for_the_scratch_directory)

        run = harness.run("--default-folder")

        assert run.returncode == 1
        assert "the smoke-test scratch directory could not be removed" in run.stderr
        assert "could not undo a step of the run: the smoke-test scratch directory may remain" in run.stderr
        assert not os.path.lexists(harness.root)
        assert len(list(harness.root.parent.glob(f"{SETUP_SCRATCH_PREFIX}*"))) == 1

    def test_permission_error_linking_the_archive_root_refuses_for_the_engineer_and_undoes_the_run(self, harness, monkeypatch):
        folder = make_empty_folder(harness.tmp_path)
        confirmed_mount_point = harness.mount_point_of(folder)
        real_symlink = os.symlink

        def deny_the_root_link(source, destination, *args, **kwargs):
            if Path(destination) == harness.root:
                raise PermissionError(errno.EACCES, os.strerror(errno.EACCES), str(destination))
            return real_symlink(source, destination, *args, **kwargs)

        monkeypatch.setattr(os, "symlink", deny_the_root_link)
        toml_before = harness.toml_path.read_bytes()

        run = harness.run("--folder", str(folder), "--confirm-disk", confirmed_mount_point)

        assert run.returncode == 1
        assert "linking the archive root failed (Permission denied)" in run.stderr
        assert SETUP_NEXT_HAND_FIX in run.stderr
        assert not os.path.lexists(harness.root)
        assert os.listdir(folder) == []
        assert harness.toml_path.read_bytes() == toml_before

