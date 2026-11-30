#!/usr/bin/env python3
"""Sets up the branch-records archive for one account, or checks whether it is ready.

Usage:
  setup-branch-records-archive.py --check [--folder <dir>]
  setup-branch-records-archive.py [--default-folder | --folder <dir> --confirm-disk <mount point>]
A call without --check, with no argument at all included, is the real form and turns the account's key on.

An agent follows docs/agent-branch-records.md § "Setup" before any real run, including before it passes a folder option or
--confirm-disk.

The account is the one CLAUDE_CONFIG_DIR names, or ~/.claude when it is unset. One run acts on one account and takes no account
option. The archive root is shared by every account under one HOME.

`--check` writes nothing. The real form creates the archive root only while nothing exists at its path, smoke-tests the folder it
will live in, makes the archive live, turns the account's key on with config-set.sh and confirms `Archive: ready`.

- The script never picks a folder itself.
- `--default-folder` creates ~/.local/state/agent-branch-records at mode 700.
- `--folder <dir>` links the root to a folder the engineer already created, empty, on the mounted volume. The script never
  creates or removes that folder. `--check --folder <dir>` prints the mount point of the disk the folder is on, and the real
  form refuses unless `--confirm-disk` equals the mount point it finds before its first write in the folder and again just
  before the archive goes live.
- A root that already holds its readiness file, linked or not, is used as it is. A matching folder option is accepted, and a
  contradicting one is refused. Anything else at the root path is refused, a dangling link included.

Output, on stdout and in this order:
  Account: <canonical config directory>
  Root: none | Root: ready (<resolved root>) | Root: unusable (<reason>)
  Folder: <canonical dir> (disk mounted at <mount point>) | Folder: refused (<reason>)
  Root: created (<resolved root>)
  Archive: ready (<account directory>) | Archive: unavailable (<reason>)
The `Archive:` line is review-ledger.sh `clear-stale --dry-run`'s own. A run prints at most one, from its last `clear-stale`
call or, when the real form refuses an unreadable key, from the key read. That line is the run's last stdout line, and an
earlier line that starts with `Archive:` comes from a path holding a line break and is not a verdict. A usage error (exit 2)
and an environment refusal (exit 1) print none of these lines. Every other run prints `Account:` and `Root:`. A refusal ends
a real run, and `--check` prints every line it reaches. `--check` prints no `Archive:` line when the key reads off or
`clear-stale` failed.
Every stderr line the script itself prints starts with `setup-branch-records-archive.py: `, and a refusal's reads
`<reason>; <next step>. See docs/agent-branch-records.md § "Setup" and ask the engineer.` A failed `clear-stale`'s stderr is
relayed unprefixed at once, and otherwise the last call's is relayed when the run does not end at `Archive: ready`.

`Root: unusable` reasons:
  the archive root path cannot be examined; the archive root is a link to a path that does not exist; the archive root link
  cannot be followed; the archive root is a link to something other than a directory; the archive root is neither a directory nor
  a link to one; the archive root has no readiness marker; the readiness marker cannot be checked; the readiness marker is not a
  regular file. Next step: an agent stops, and the engineer fixes it by hand (§ "Setup" step 5).

Other refusals and their next steps:
  environment (HOME or the config directory unset, relative, missing, not a directory or cannot be reached): set HOME, use an
    absolute CLAUDE_CONFIG_DIR, name an existing config directory, or restore the running user's search access to that
    directory and its parents.
  no archive root and no folder option: the engineer chooses the default folder or names one (step 2).
  `Folder: refused`, each rule with its own reason (not an existing directory the running user can list, with the errno text;
    not readable, writable and searchable; not empty, dotfiles included): the engineer chooses the default folder or names
    one (step 2).
  a folder option that contradicts a ready root: rerun --check, since moving an archive is manual.
  a disk mismatch, at either comparison: preview again with `--check --folder` and ask the engineer.
  a failed `clear-stale`: its stderr is relayed above the refusal, then rerun `--check`.
  an unreadable key, or a last `clear-stale` that exits 0 without `Archive: ready`: that `Archive:` line's row in "When a
    script refuses", or, when no `Archive:` line printed, the stderr the run printed, then rerun `--check`.
  any failed create or link in the real form (the state directory, the archive root, a readiness file, the scratch directory):
    an agent stops, and the engineer fixes it by hand (step 5), unless an entry appeared at the root path or a readiness path,
    which reruns `--check`. The reason names the step's role and the error's text, with no file name.
  a smoke-test failure: run § "Setup"'s smoke-test block on the staging folder to see the tool's own message, or choose another
    folder. The reason names the tool and its status, or the step's role and the error's text (a missing smoke tool included),
    and carries none of the tool's output.
  a failed `config-set.sh`: its own stderr and docs/config-file.md § "Writing a value".
  a sibling script (config-get.sh, config-set.sh or review-ledger.sh) that cannot start: the reason is the exception's type
    name only. Repair the claude-config install so it can run, then rerun --check.
  a scratch directory that could not be removed, or any other unexpected exception (the reason names the exception's type
    name, with no file name and no traceback): rerun `--check` and follow step 6.

Failure stages: before the archive goes live, a failed run, unless interrupted, removes the scratch directory, the readiness
file in the named folder and the empty root it created, but not the ~/.local and ~/.local/state directories, which stay. An
interrupt inside a create call or the scratch removal can leave what that call was creating or removing (see Known limits).
Once the archive is live, a failed run leaves it live, because another account may already have copied into it. A run that
called `config-set.sh` and does not end at `Archive: ready` leaves the key as it is and prints one stderr line saying the
setting may now be on, what that does while the archive is unavailable, and how to turn it off. A failed undo step prints
one stderr line naming what stayed by role.
SIGINT, SIGTERM and SIGHUP end the run with exit 1, after that key line and any undo, and one stderr line saying the run was
interrupted.

Exit status: 0 only when the run printed `Archive: ready` and refused nothing, 1 otherwise, and 2 for bad arguments.
`--check --folder` exits 1 while the root is absent, so its reader takes the `Folder:` line.

Known limits:
- No call is time-capped, so a stalled volume hangs the run until it is interrupted. A call stuck in uninterruptible I/O can
  outlast all three signals, and § "Setup" step 6 recovers what a SIGKILL then leaves.
- The disk check identifies a mount point, not a drive. It does not prove the folder is the same directory at both comparisons,
  and a volume that drops and returns between the readiness file's create and the recheck can pass it.
- When the disk recheck fails after the volume changed, the undo unlinks the readiness file by path and does not prove it is
  the file this run created.
- A SIGKILL, or a second signal during the key line or the undo, can leave a scratch directory, a readiness file in the named
  folder, an empty root that reads unusable, or a live archive with the key on, and can leave the key on unreported. One
  interrupt landing inside a create call or the scratch removal can leave that call's entry, or part of the scratch directory,
  because an entry is recorded for the undo only after its creating call returns.
- The named folder's owner is not checked, nor whether group and other are shut out of it.
- The default folder's disk is neither shown nor confirmed, and a link or a mount point at ~/.local or ~/.local/state moves it
  (§ "Setup" step 2).
- The real form does not compare the account with the engineer's approval (§ "Setup" step 4).
- The smoke test runs the cp, diff and mv that the running process's PATH finds, so it shows that process's access and tool
  choice.
"""
from __future__ import annotations

import argparse
import contextlib
import errno
import os
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from _config_dir import config_dir

SCRIPT_NAME = "setup-branch-records-archive.py"
STDERR_PREFIX = f"{SCRIPT_NAME}: "
DOC_SUFFIX = 'See docs/agent-branch-records.md § "Setup" and ask the engineer.'
SCRIPTS_DIR = Path(__file__).resolve().parent
# _branch-records-lib.sh owns both values. A drift ends the `--default-folder` happy-path test at `Archive: unavailable`.
ROOT_RELATIVE_PATH = Path(".local") / "state" / "agent-branch-records"
READINESS_FILE_NAME = ".agent-branch-records-root"
SCRATCH_PREFIX = ".agent-branch-records-setup."
KEY_NAME = "agent_branch_records"
ARCHIVE_LINE_PREFIX = "Archive: "
ARCHIVE_READY_PREFIX = "Archive: ready ("
KEY_ON, KEY_OFF, KEY_UNREADABLE = "on", "off", "unreadable"
ROOT_NONE, ROOT_READY, ROOT_UNUSABLE = "none", "ready", "unusable"
SMOKE_COMMANDS = (["cp", "-RPp", "sample", "copy"], ["diff", "-r", "sample", "copy"], ["mv", "copy/file", "copy/renamed"])

NEXT_ENVIRONMENT = (
    "set HOME, use an absolute CLAUDE_CONFIG_DIR, name an existing config directory, "
    "or restore the running user's search access to that directory and its parents"
)
NEXT_CHOOSE_FOLDER = "the engineer chooses the default folder or names one (step 2)"
NEXT_HAND_FIX = "an agent stops, and the engineer fixes it by hand (step 5)"
NEXT_PREVIEW_AGAIN = "preview again with --check --folder and ask the engineer, and never reuse a mount point from a refusal"
NEXT_SMOKE_BLOCK = "run the smoke-test block on that folder to see the tool's own message, or choose another folder"
NEXT_RERUN_CHECK = "rerun --check"
NEXT_STEP_6 = "rerun --check and follow step 6"
NEXT_KEY_ROW = (
    'see that Archive: line\'s row in "When a script refuses", '
    "or, when no Archive: line printed, the stderr the run printed, then rerun --check"
)
NEXT_CLEAR_STALE = "see the review-ledger.sh stderr above, then rerun --check"
NEXT_REPAIR_INSTALL = "repair the claude-config install so it can run, then rerun --check"
NEXT_CONFIG_SET = 'see config-set.sh\'s own stderr and docs/config-file.md § "Writing a value"'

KEY_LINE = (
    f"{STDERR_PREFIX}this run asked config-set.sh to turn this account's archive setting on, so it may be on now. "
    "While it is on and the archive is unavailable, the cleanup scripts refuse and the ledger sweep keeps due files, "
    'except where docs/agent-branch-records.md § "Fail direction" says a failure reads the setting as off. '
    'Turning it off goes through docs/config-file.md § "Writing a value", and the next ledger sweep then deletes due ledger '
    'files with no copy (docs/agent-branch-records.md § "Ledger copies").'
)
INTERRUPT_LINE = f'{STDERR_PREFIX}the run was interrupted; rerun --check and follow docs/agent-branch-records.md § "Setup" step 6'


class UsageError(Exception):
    pass


class Refusal(Exception):
    def __init__(self, reason: str, next_step: str):
        super().__init__(reason)
        self.reason = reason
        self.next_step = next_step


class _ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str):
        raise UsageError(message)


@dataclass(frozen=True)
class ChildResult:
    returncode: int
    stdout: str
    stderr: str


@dataclass(frozen=True)
class RootState:
    kind: str
    detail: str = ""


def say(line: str) -> None:
    """The only writer of stdout, flushed so a later SIGKILL loses no printed line."""
    print(line, flush=True)


def warn(message: str) -> None:
    print(f"{STDERR_PREFIX}{message}", file=sys.stderr, flush=True)


def warn_refusal(refusal: Refusal) -> None:
    warn(f"{refusal.reason}; {refusal.next_step}. {DOC_SUFFIX}")


def run_child(argv: list[str], *, cwd: Path | None = None, capture_stderr: bool = False) -> ChildResult:
    """Runs every child process, so the in-process tests patch this one seam. stdout is always captured."""
    completed = subprocess.run(
        argv,
        cwd=cwd,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE if capture_stderr else None,
        text=True,
        errors="replace",
        check=False,
    )
    return ChildResult(completed.returncode, completed.stdout or "", completed.stderr or "")


def run_sibling_script(script_name: str, *arguments: str, capture_stderr: bool = False) -> ChildResult:
    """Runs a script beside this one. An OSError starting it is a refusal that names only the exception type."""
    try:
        return run_child([str(SCRIPTS_DIR / script_name), *arguments], capture_stderr=capture_stderr)
    except OSError as error:
        raise Refusal(type(error).__name__, NEXT_REPAIR_INSTALL) from None


def describe_status(returncode: int) -> str:
    return f"was killed by signal {-returncode}" if returncode < 0 else f"exited with status {returncode}"


def error_text(error: OSError) -> str:
    return os.strerror(error.errno) if error.errno else "I/O error"


@contextlib.contextmanager
def step_role(role: str, override: str | None = None) -> Iterator[None]:
    """Turns an OSError into a refusal that names the step's role and never the file the error carries."""
    try:
        yield
    except OSError as error:
        collided = isinstance(error, FileExistsError)
        detail = "an entry already exists there" if collided else error_text(error)
        next_step = override or (NEXT_RERUN_CHECK if collided else NEXT_HAND_FIX)
        raise Refusal(f"{role} failed ({detail})", next_step) from None


def parse_arguments(argv: list[str]) -> argparse.Namespace:
    parser = _ArgumentParser(prog=SCRIPT_NAME, add_help=False, allow_abbrev=False)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--default-folder", action="store_true")
    parser.add_argument("--folder")
    parser.add_argument("--confirm-disk")
    args = parser.parse_args(argv)
    if args.default_folder and args.folder is not None:
        raise UsageError("--default-folder and --folder cannot be combined")
    if args.confirm_disk is not None and args.folder is None:
        raise UsageError("--confirm-disk needs --folder")
    if args.check and (args.default_folder or args.confirm_disk is not None):
        raise UsageError("--check takes neither --default-folder nor --confirm-disk")
    if args.folder is not None and not os.path.isabs(args.folder):
        raise UsageError("--folder must be an absolute path")
    if args.folder is not None and not args.check and args.confirm_disk is None:
        raise UsageError("--folder needs --confirm-disk outside --check")
    return args


def validate_environment() -> tuple[Path, Path]:
    """Returns HOME and the canonical config directory, or refuses before any line is printed."""
    home = os.environ.get("HOME", "")
    if not os.path.isabs(home) or not os.path.isdir(home):
        raise Refusal("HOME is unset, relative or not a directory this user can reach", NEXT_ENVIRONMENT)
    config_reason = "the config directory is not a directory this user can reach"
    try:
        account = config_dir()
    except ValueError:
        raise Refusal(config_reason, NEXT_ENVIRONMENT) from None
    if not os.path.isdir(account):
        raise Refusal(config_reason, NEXT_ENVIRONMENT)
    return Path(home), Path(os.path.realpath(account))


def classify_root(root: Path) -> RootState:
    try:
        root_mode = os.lstat(root).st_mode
    except FileNotFoundError:
        return RootState(ROOT_NONE)
    except OSError as error:
        return RootState(ROOT_UNUSABLE, f"the archive root path cannot be examined ({error_text(error)})")
    if stat.S_ISLNK(root_mode):
        try:
            target_mode = os.stat(root).st_mode
        except FileNotFoundError:
            return RootState(ROOT_UNUSABLE, "the archive root is a link to a path that does not exist")
        except OSError as error:
            return RootState(ROOT_UNUSABLE, f"the archive root link cannot be followed ({error_text(error)})")
        if not stat.S_ISDIR(target_mode):
            return RootState(ROOT_UNUSABLE, "the archive root is a link to something other than a directory")
    elif not stat.S_ISDIR(root_mode):
        return RootState(ROOT_UNUSABLE, "the archive root is neither a directory nor a link to one")
    # Not os.path.isfile, which reads every OSError as "missing" and so cannot tell an unreachable marker from an absent one.
    try:
        marker_mode = os.stat(root / READINESS_FILE_NAME).st_mode
    except FileNotFoundError:
        return RootState(ROOT_UNUSABLE, "the archive root has no readiness marker")
    except OSError as error:
        return RootState(ROOT_UNUSABLE, f"the readiness marker cannot be checked ({error_text(error)})")
    if not stat.S_ISREG(marker_mode):
        return RootState(ROOT_UNUSABLE, "the readiness marker is not a regular file")
    return RootState(ROOT_READY, os.path.realpath(root))


def nearest_mount_point(directory: str) -> str:
    candidate = directory
    while not os.path.ismount(candidate):
        parent = os.path.dirname(candidate)
        if parent == candidate:
            break
        candidate = parent
    return candidate


def inspect_named_folder(raw_folder: str) -> tuple[str, str]:
    """Returns the folder's realpath and mount point, or refuses with the one rule it breaks."""
    folder = os.path.realpath(raw_folder)
    try:
        entries = os.listdir(folder)
    except OSError as error:
        reason = f"the named folder is not an existing directory the running user can list ({error_text(error)})"
        raise Refusal(reason, NEXT_CHOOSE_FOLDER) from None
    if not os.access(folder, os.R_OK | os.W_OK | os.X_OK):
        raise Refusal("the named folder is not readable, writable and searchable by the running user", NEXT_CHOOSE_FOLDER)
    if entries:
        raise Refusal("the named folder is not empty, hidden entries included", NEXT_CHOOSE_FOLDER)
    return folder, nearest_mount_point(folder)


def create_readiness_marker(directory: Path) -> Path:
    marker = directory / READINESS_FILE_NAME
    os.close(os.open(marker, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600))
    return marker


def warn_undo_failed(role: str) -> None:
    warn(f'could not undo a step of the run: {role} may remain; follow docs/agent-branch-records.md § "Setup" step 6.')


def remove_scratch(scratch: Path) -> bool:
    try:
        shutil.rmtree(scratch)
    except OSError:
        warn_undo_failed("the smoke-test scratch directory")
        return False
    return True


class ArchiveSetup:
    def __init__(self, args: argparse.Namespace, home: Path, account: Path):
        self.args = args
        self.account = account
        self.state_directory = home / ROOT_RELATIVE_PATH.parent
        self.root = home / ROOT_RELATIVE_PATH
        self.key_state = KEY_OFF
        self.ready = False
        self.refused = False
        self.clear_stale_stderr = ""
        # Undo bookkeeping. An entry is recorded only once the call that created it has returned,
        # except `link_target`, which is recorded first so a signal during the call still finds the link.
        self.folder_marker: Path | None = None
        self.link_target: str | None = None
        self.root_directory_created = False
        self.key_write_started = False

    def execute(self) -> int:
        try:
            try:
                say(f"Account: {self.account}")
                self.survey_and_apply()
            except Refusal as refusal:
                self.refuse(refusal)
            except Exception as error:
                self.refuse(Refusal(f"unexpected {type(error).__name__}", NEXT_STEP_6))
            if not self.ready and self.clear_stale_stderr:
                sys.stderr.write(self.clear_stale_stderr)
                sys.stderr.flush()
        finally:
            if self.key_write_started and not self.ready:
                print(KEY_LINE, file=sys.stderr, flush=True)
            self.undo_unfinished_archive()
        return 0 if self.ready and not self.refused else 1

    def refuse(self, refusal: Refusal) -> None:
        self.refused = True
        warn_refusal(refusal)

    def end_run_or_record_refusal(self, refusal: Refusal) -> None:
        """A real run ends at a refusal, and `--check` records it and goes on."""
        if not self.args.check:
            raise refusal
        self.refuse(refusal)

    def survey_and_apply(self) -> None:
        root_state = self.survey_root()
        folder = None
        if root_state.kind == ROOT_UNUSABLE:
            self.end_run_or_record_refusal(Refusal(f"the archive root is unusable: {root_state.detail}", NEXT_HAND_FIX))
        else:
            folder = self.review_folder_option(root_state)
        try:
            archive_line = self.read_key_state()
        except Refusal as refusal:
            self.end_run_or_record_refusal(refusal)
            return
        if self.key_state == KEY_UNREADABLE:
            if archive_line:
                self.set_verdict_and_print_archive_line(archive_line)
            self.end_run_or_record_refusal(Refusal("the archive setting could not be read", NEXT_KEY_ROW))
        elif self.args.check and self.key_state == KEY_ON and archive_line:
            self.set_verdict_and_print_archive_line(archive_line)
        if self.args.check:
            return
        if root_state.kind == ROOT_NONE:
            self.make_archive_live(folder)
        self.turn_key_on()

    def survey_root(self) -> RootState:
        root_state = classify_root(self.root)
        if root_state.kind == ROOT_NONE:
            say("Root: none")
        else:
            say(f"Root: {root_state.kind} ({root_state.detail})")
        return root_state

    def review_folder_option(self, root_state: RootState) -> str | None:
        """Prints the `Folder:` line and returns the named folder's realpath when the real form will use it."""
        args = self.args
        if root_state.kind == ROOT_READY:
            if (args.default_folder or args.folder is not None) and not self.option_matches_ready_root():
                refusal = Refusal(
                    "the archive root already exists and contradicts the folder option",
                    f"{NEXT_RERUN_CHECK}, since moving an archive is manual",
                )
                say(f"Folder: refused ({refusal.reason})")
                self.end_run_or_record_refusal(refusal)
            return None
        if args.folder is None:
            if not args.check and not args.default_folder:
                raise Refusal("no archive root exists and no folder option was given", NEXT_CHOOSE_FOLDER)
            return None
        try:
            folder, mount_point = inspect_named_folder(args.folder)
        except Refusal as refusal:
            say(f"Folder: refused ({refusal.reason})")
            self.end_run_or_record_refusal(refusal)
            return None
        say(f"Folder: {folder} (disk mounted at {mount_point})")
        if not args.check and mount_point != args.confirm_disk:
            raise Refusal("--confirm-disk does not match the disk the named folder is on", NEXT_PREVIEW_AGAIN)
        return folder

    def option_matches_ready_root(self) -> bool:
        if self.args.default_folder:
            return not os.path.islink(self.root)
        return os.path.islink(self.root) and os.path.realpath(self.root) == os.path.realpath(self.args.folder)

    def clear_stale_archive_line(self) -> str | None:
        """Runs `clear-stale --dry-run`, which prints the account's `Archive:` line unless the key reads off."""
        result = run_sibling_script("review-ledger.sh", "clear-stale", "--dry-run", capture_stderr=True)
        if result.returncode != 0:
            sys.stderr.write(result.stderr)
            sys.stderr.flush()
            self.clear_stale_stderr = ""
            raise Refusal(f"review-ledger.sh clear-stale {describe_status(result.returncode)}", NEXT_CLEAR_STALE)
        self.clear_stale_stderr = result.stderr
        return next((line for line in result.stdout.splitlines() if line.startswith(ARCHIVE_LINE_PREFIX)), None)

    def read_key_state(self) -> str | None:
        """Sets `key_state` and returns the `Archive:` line. Exit 1 of config-get.sh also covers an unreadable key."""
        archive_line = self.clear_stale_archive_line()
        returncode = run_sibling_script("config-get.sh", KEY_NAME).returncode
        if returncode == 0:
            self.key_state = KEY_ON
        elif returncode == 1 and archive_line is None:
            self.key_state = KEY_OFF
        else:
            self.key_state = KEY_UNREADABLE
        return archive_line

    def set_verdict_and_print_archive_line(self, archive_line: str) -> None:
        self.ready = archive_line.startswith(ARCHIVE_READY_PREFIX)
        say(archive_line)

    def make_archive_live(self, folder: str | None) -> None:
        with step_role("creating the state directory", NEXT_HAND_FIX):
            os.makedirs(self.state_directory, exist_ok=True)
        self.smoke_test(Path(folder) if folder else self.state_directory)
        if folder:
            with step_role("creating the readiness marker in the named folder"):
                self.folder_marker = create_readiness_marker(Path(folder))
            if nearest_mount_point(folder) != self.args.confirm_disk:
                raise Refusal("the named folder's disk changed during the run", NEXT_PREVIEW_AGAIN)
            self.link_target = folder
            with step_role("linking the archive root"):
                os.symlink(folder, self.root)
        else:
            with step_role("creating the archive root"):
                os.mkdir(self.root, 0o700)
            self.root_directory_created = True
            with step_role("creating the readiness marker in the archive root"):
                create_readiness_marker(self.root)
        say(f"Root: created ({os.path.realpath(self.root)})")

    def smoke_test(self, staging_folder: Path) -> None:
        """Mirrors the writers' `cp -RPp`, `diff -r` and `mv` in a scratch directory that is removed whatever the outcome."""
        with step_role("creating the smoke-test scratch directory"):
            scratch = Path(tempfile.mkdtemp(prefix=SCRATCH_PREFIX, dir=staging_folder))
        try:
            with step_role("running the smoke test", NEXT_SMOKE_BLOCK):
                (scratch / "sample" / "dir").mkdir(parents=True)
                sample_file = scratch / "sample" / "file"
                sample_file.write_text("text\n")
                sample_file.chmod(0o644)
                (scratch / "sample" / "dir").chmod(0o755)
                for argv in SMOKE_COMMANDS:
                    result = run_child(argv, cwd=scratch, capture_stderr=True)
                    if result.returncode != 0:
                        raise Refusal(f"the smoke test failed: {argv[0]} {describe_status(result.returncode)}", NEXT_SMOKE_BLOCK)
        finally:
            scratch_removed = remove_scratch(scratch)
        if not scratch_removed:
            raise Refusal("the smoke-test scratch directory could not be removed", NEXT_STEP_6)

    def turn_key_on(self) -> None:
        if self.key_state == KEY_OFF:
            self.key_write_started = True
            result = run_sibling_script("config-set.sh", KEY_NAME, "true")
            if result.returncode != 0:
                raise Refusal(f"config-set.sh {describe_status(result.returncode)}", NEXT_CONFIG_SET)
        archive_line = self.clear_stale_archive_line()
        if archive_line:
            self.set_verdict_and_print_archive_line(archive_line)
        if not self.ready:
            raise Refusal("the run did not end at an Archive: ready line", NEXT_KEY_ROW)

    def archive_went_live(self) -> bool:
        """Reads the disk, never a flag set after the go-live call, which a signal could skip."""
        if self.link_target is not None:
            try:
                return os.readlink(self.root) == self.link_target
            except FileNotFoundError:
                return False
            except OSError as error:
                if error.errno == errno.EINVAL:  # readlink on an entry that is not a link
                    return False
                raise
        if self.root_directory_created:
            try:
                os.lstat(self.root / READINESS_FILE_NAME)
            except FileNotFoundError:
                return False
            return True
        return False

    def undo_unfinished_archive(self) -> None:
        """Before the archive is live, removes what this run created by path. Once live, removes nothing."""
        try:
            went_live = self.archive_went_live()
        except OSError:
            warn_undo_failed("the archive root")
            return
        if went_live:
            return
        if self.folder_marker is not None:
            try:
                os.unlink(self.folder_marker)
            except OSError:
                warn_undo_failed("the readiness marker in the named folder")
        if self.root_directory_created:
            try:
                os.rmdir(self.root)
            except OSError:
                warn_undo_failed("the empty archive root")


def _raise_keyboard_interrupt(signal_number: int, frame) -> None:
    # The exact class matters: subprocess.run waits at most 0.25 s for its child only on a plain KeyboardInterrupt.
    raise KeyboardInterrupt


def run(argv: list[str]) -> int:
    try:
        args = parse_arguments(argv)
    except UsageError as error:
        warn(str(error))
        return 2
    try:
        home, account = validate_environment()
    except Refusal as refusal:
        warn_refusal(refusal)
        return 1
    return ArchiveSetup(args, home, account).execute()


def main(argv: list[str] | None = None) -> int:
    # SIGINT is installed too: Python leaves it ignored when the process inherited it ignored, as a background job does.
    for interrupting_signal in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        signal.signal(interrupting_signal, _raise_keyboard_interrupt)
    try:
        return run(sys.argv[1:] if argv is None else argv)
    except KeyboardInterrupt:
        print(INTERRUPT_LINE, file=sys.stderr, flush=True)
        return 1


if __name__ == "__main__":
    sys.exit(main())
