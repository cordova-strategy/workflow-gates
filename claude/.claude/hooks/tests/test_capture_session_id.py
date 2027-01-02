"""Tests for capture-session-id.sh."""
from __future__ import annotations

import json
import os
import shlex
import shutil
import subprocess
from pathlib import Path

import pytest
from helpers import (
    HOOKS_DIR,
    TRAVERSAL_SESSION_ID,
    plant_traversal_canary,
    real_binary_shim_env,
)
from process_ids import _dead_pid

from ._lib_sh_helpers import (
    ACTIVE_BYPASS_MARKER_IDLE_MINUTES,
    _active_bypass_marker_content,
    _write_active_bypass_marker_file,
)
from .conftest import _seed_session

CAPTURE_SESSION_ID_HOOK = HOOKS_DIR / "capture-session-id.sh"

# Idle ages either side of the active-bypass idle window.
_FRESH_MARKER_AGE_SECONDS = ACTIVE_BYPASS_MARKER_IDLE_MINUTES * 60 // 2
_EXPIRED_MARKER_AGE_SECONDS = ACTIVE_BYPASS_MARKER_IDLE_MINUTES * 60 + 100

_UNTIED_LIVE_PID_SESSION_ID = "resume-untied-live-pid-session"


def _resume_payload(session_id: str) -> str:
    return json.dumps({"hook_event_name": "SessionStart", "source": "resume", "session_id": session_id})


def _marker_state(marker: Path) -> tuple[bytes, int, int, int]:
    """Content, mtime, ctime and inode: ctime exposes an in-place write, the inode a rename."""
    marker_stat = marker.stat()
    return (marker.read_bytes(), marker_stat.st_mtime_ns, marker_stat.st_ctime_ns, marker_stat.st_ino)


def _assert_marker_untouched(marker: Path, state_before: tuple[bytes, int, int, int]) -> None:
    content_before, mtime_before, ctime_before, inode_before = state_before
    content_after, mtime_after, ctime_after, inode_after = _marker_state(marker)
    assert content_after == content_before, "content"
    assert mtime_after == mtime_before, "mtime"
    assert ctime_after == ctime_before, "ctime"
    assert inode_after == inode_before, "inode"


def _assert_marker_repointed_to_hook_pid(marker: Path, mtime_before: int) -> None:
    assert marker.read_text() == _active_bypass_marker_content(os.getpid()), "content"
    assert marker.stat().st_mtime_ns == mtime_before, "mtime"
    assert list(marker.parent.iterdir()) == [marker], "a repoint must leave no temp file beside the marker"


class TestCaptureSessionId:
    """SessionStart hook that bootstraps the session_id ↔ claude-PID
    lookup file. Skill bodies running as Bash tool calls don't see the
    hook payload; they read sessions/$PPID under the resolved config
    directory to learn their own session_id (where $PPID is the claude
    main process PID).

    The hook must never block session startup, so every error path exits 0.
    """

    def _sessions_files(self, home: Path) -> list[Path]:
        sessions_dir = home / ".claude" / "sessions"
        if not sessions_dir.exists():
            return []
        return list(sessions_dir.iterdir())

    def test_valid_input_writes_lookup_file(self, isolated_home):
        sid = "abc-123-session"
        from helpers import run_hook
        run_hook(CAPTURE_SESSION_ID_HOOK, {"session_id": sid})
        files = self._sessions_files(isolated_home)
        assert len(files) == 1, f"expected one lookup file, got {files}"
        # Two-line format: session id, then the resolved claude PID's
        # `ps -o lstart=` start time -- not just the bare session id.
        lines = files[0].read_text().split("\n")
        assert lines[0] == sid
        assert lines[1] != "", "second line must hold the resolved process start time"
        # The hook is invoked with no shell (subprocess.run([str(hook)])), so
        # its own $PPID is this pytest process -- pin the exact value rather
        # than only checking it's a positive integer, or a hop-count error in
        # the derivation passes silently.
        assert files[0].name == str(os.getpid())

    def test_claude_pid_env_equal_to_ppid_is_accepted(self, isolated_home):
        """The one-hop bound has two accept disjuncts: $CLAUDE_PID equals
        $PPID exactly (no shim), or equals $PPID's immediate parent (shim
        case, covered by test_claude_pid_env_takes_precedence_over_ppid
        below). This is the no-shim disjunct's only dedicated coverage --
        without it, test_valid_input_writes_lookup_file only ever exercises
        the unset-$CLAUDE_PID default path, never this explicit-match branch,
        and a broken comparison here (wrong operator, wrong variable) would
        pass the full suite silently. This is plausibly the dominant real
        invocation shape: Claude Code exports $CLAUDE_PID unconditionally per
        this hook's own header comment, and settings.json registers this hook
        with no intervening shim."""
        from helpers import run_hook

        sid = "self-equal-claude-pid-session"
        run_hook(
            CAPTURE_SESSION_ID_HOOK,
            {"session_id": sid},
            extra_env={"CLAUDE_PID": str(os.getpid())},
        )
        files = self._sessions_files(isolated_home)
        assert len(files) == 1, f"expected one lookup file, got {files}"
        assert files[0].name == str(os.getpid())

    def test_claude_pid_env_takes_precedence_over_ppid(self, isolated_home, tmp_path):
        """$CLAUDE_PID is accepted when it differs from the hook's own $PPID,
        as long as it's $PPID's immediate parent -- the shim case the
        derivation exists for. Running the hook as a genuine child of `sh`
        (not `exec`, which would collapse the hop and make $PPID equal
        $CLAUDE_PID trivially) makes the hook's $PPID the shim's pid and
        $CLAUDE_PID (pytest's own pid) the shim's parent. This is the only
        way to observe the two candidates actually differing;
        test_valid_input_writes_lookup_file alone would pass even if the
        $CLAUDE_PID read were deleted outright, since under the autouse
        fixture the two candidates are identical there."""
        sid = "shim-session"
        payload = json.dumps({"session_id": sid})
        env = {**os.environ, "HOME": str(isolated_home), "CLAUDE_PID": str(os.getpid())}
        subprocess.run(
            ["sh", "-c", f'"{CAPTURE_SESSION_ID_HOOK}"; true'],
            input=payload,
            capture_output=True,
            text=True,
            check=False,
            env=env,
        )
        files = self._sessions_files(isolated_home)
        assert len(files) == 1, f"expected one lookup file, got {files}"
        assert files[0].name == str(os.getpid()), (
            "must land at the $CLAUDE_PID candidate (pytest's own pid), not the shim's $PPID"
        )

    def test_non_numeric_claude_pid_falls_back_to_ppid(self, isolated_home):
        """A non-numeric $CLAUDE_PID must fall back to $PPID and still write
        a file -- not become a path component, and not abort the write."""
        from helpers import run_hook

        sid = "non-numeric-claude-pid-session"
        run_hook(CAPTURE_SESSION_ID_HOOK, {"session_id": sid}, extra_env={"CLAUDE_PID": "abc"})
        files = self._sessions_files(isolated_home)
        assert len(files) == 1, f"expected one lookup file, got {files}"
        assert files[0].name == str(os.getpid())

    def test_whitespace_claude_pid_falls_back_to_ppid(self, isolated_home):
        """Validate-then-select: ${CLAUDE_PID:-$PPID}-style substitution would
        select a whitespace-only value before any check runs, since :- only
        fires on unset-or-empty. That must not happen here -- whitespace
        must fail the numeric check and fall back to $PPID."""
        from helpers import run_hook

        sid = "whitespace-claude-pid-session"
        run_hook(CAPTURE_SESSION_ID_HOOK, {"session_id": sid}, extra_env={"CLAUDE_PID": "   "})
        files = self._sessions_files(isolated_home)
        assert len(files) == 1, f"expected one lookup file, got {files}"
        assert files[0].name == str(os.getpid())

    def test_live_non_ancestor_claude_pid_is_rejected(self, isolated_home, live_pid):
        """A numeric, live $CLAUDE_PID outside the one-hop bound (not $PPID,
        not $PPID's immediate parent) must be rejected -- the sole invariant
        the one-hop design exists to enforce. A `sleep` child of pytest is
        live but not an ancestor of the hook process at all."""
        from helpers import run_hook

        sid = "non-ancestor-claude-pid-session"
        run_hook(
            CAPTURE_SESSION_ID_HOOK,
            {"session_id": sid},
            extra_env={"CLAUDE_PID": str(live_pid)},
        )
        files = self._sessions_files(isolated_home)
        assert len(files) == 1, f"expected one lookup file, got {files}"
        assert files[0].name == str(os.getpid()), (
            "a live non-ancestor CLAUDE_PID must be rejected, falling back to $PPID"
        )

    def _run_capturing_stderr(
        self, payload: str, extra_env: dict | None = None
    ) -> subprocess.CompletedProcess:
        env = {**os.environ, **extra_env} if extra_env else None
        return subprocess.run(
            [str(CAPTURE_SESSION_ID_HOOK)],
            input=payload,
            capture_output=True,
            text=True,
            check=False,
            env=env,
        )

    @pytest.mark.parametrize(
        "payload_fields",
        [{}, {"hook_event_name": "SessionStart", "source": "resume"}],
        ids=["no-event-name", "session-start"],
    )
    def test_empty_session_id_writes_nothing_with_stderr_diagnostic(self, isolated_home, payload_fields):
        """With a resume source beside it, an empty id must not take the resume source's place
        when the hook splits the two fields it reads from the payload."""
        result = self._run_capturing_stderr(json.dumps({**payload_fields, "session_id": ""}))
        assert result.returncode == 0
        assert self._sessions_files(isolated_home) == []
        assert "[capture-session-id]" in result.stderr
        assert "no session_id" in result.stderr

    def test_missing_session_id_field_writes_nothing_with_stderr_diagnostic(self, isolated_home):
        result = self._run_capturing_stderr(json.dumps({"some_other_field": "value"}))
        assert result.returncode == 0
        assert self._sessions_files(isolated_home) == []
        assert "[capture-session-id]" in result.stderr
        assert "no session_id" in result.stderr

    def test_empty_stdin_does_not_block_and_emits_stderr(self, isolated_home):
        """Empty payload must not block session start, but must leave a
        diagnostic trail on stderr (not stdout — stdout would pollute
        Claude's context)."""
        result = self._run_capturing_stderr("")
        assert result.returncode == 0
        assert self._sessions_files(isolated_home) == []
        assert "[capture-session-id]" in result.stderr
        assert "empty stdin" in result.stderr
        assert result.stdout == ""

    def test_malformed_json_does_not_block_and_emits_stderr(self, isolated_home):
        """SessionStart hook must never fail-closed on payload corruption —
        a broken hook would prevent the session from starting. Malformed
        JSON is treated as missing session_id."""
        result = self._run_capturing_stderr("not valid json {{")
        assert result.returncode == 0
        assert self._sessions_files(isolated_home) == []
        assert "[capture-session-id]" in result.stderr
        assert result.stdout == ""

    def test_uses_config_dir_sessions_when_set(self, isolated_home, tmp_path):
        """CLAUDE_CONFIG_DIR replaces the whole ~/.claude directory, not just
        $HOME (https://code.claude.com/docs/en/claude-directory) -- the
        lookup file lands under $CLAUDE_CONFIG_DIR/sessions, not
        $HOME/.claude/sessions."""
        from helpers import run_hook
        config_dir = tmp_path / "profile"
        config_dir.mkdir()
        sid = "config-dir-session"
        run_hook(
            CAPTURE_SESSION_ID_HOOK,
            {"session_id": sid},
            extra_env={"CLAUDE_CONFIG_DIR": str(config_dir)},
        )
        assert self._sessions_files(isolated_home) == []
        files = list((config_dir / "sessions").iterdir())
        assert len(files) == 1, f"expected one lookup file under CLAUDE_CONFIG_DIR, got {files}"
        lines = files[0].read_text().split("\n")
        assert lines[0] == sid

    def test_relative_config_dir_fails_open_with_stderr_diagnostic(self, isolated_home):
        """A relative CLAUDE_CONFIG_DIR is unresolvable per _lib_config_dir's
        call-site contract and must not silently collapse to a root-anchored
        write -- the hook fails open, writing nothing."""
        result = subprocess.run(
            [str(CAPTURE_SESSION_ID_HOOK)],
            input=json.dumps({"session_id": "rel-config-dir-session"}),
            capture_output=True,
            text=True,
            check=False,
            env={**os.environ, "CLAUDE_CONFIG_DIR": "relative/path"},
        )
        assert result.returncode == 0
        assert self._sessions_files(isolated_home) == []
        assert "[capture-session-id]" in result.stderr
        assert "could not resolve config dir" in result.stderr

    def test_happy_path_emits_no_stderr(self, isolated_home):
        """Successful runs must be silent — stderr noise on every session
        start would condition the user to ignore it."""
        result = self._run_capturing_stderr(json.dumps({"session_id": "abc-123"}))
        assert result.returncode == 0
        assert len(self._sessions_files(isolated_home)) == 1
        assert result.stderr == ""

    def test_pid_json_sidecar_survives_repeated_capture(self, isolated_home):
        """~/.claude/sessions is co-owned with Claude Code, which writes
        <pid>.json sidecars there. This hook writes only its own exact
        <pid> lookup path (never a glob), so a sidecar for that same pid
        must survive a second SessionStart in the same process tree."""
        from helpers import run_hook

        run_hook(CAPTURE_SESSION_ID_HOOK, {"session_id": "sidecar-session-1"})
        files = self._sessions_files(isolated_home)
        assert len(files) == 1
        pid = files[0].name
        sidecar = isolated_home / ".claude" / "sessions" / f"{pid}.json"
        sidecar.write_text('{"pid": 1, "sessionId": "x"}\n')

        run_hook(CAPTURE_SESSION_ID_HOOK, {"session_id": "sidecar-session-2"})

        assert sidecar.read_text() == '{"pid": 1, "sessionId": "x"}\n'

    def test_clear_leaves_predecessor_active_markers_under_the_old_id(self, isolated_home):
        """After /clear the same claude PID reports a new session_id. The ending
        session's active markers must stay byte-identical under their old id
        and none may appear under the new one: every gate keys on the caller's
        current id, so a carried-over bypass would silently authorize the new
        session."""
        old_id = "predecessor-session-before-clear"
        new_id = "successor-session-after-clear"
        config_dir = isolated_home / ".claude"
        old_marker_content = _active_bypass_marker_content(_dead_pid())
        pid_lookup = config_dir / "sessions" / str(os.getpid())

        started = self._run_capturing_stderr(
            json.dumps({"hook_event_name": "SessionStart", "source": "startup", "session_id": old_id})
        )
        assert started.returncode == 0
        assert pid_lookup.read_text().split("\n")[0] == old_id

        old_markers = [
            _write_active_bypass_marker_file(config_dir, marker_dir_name, old_id, old_marker_content)
            for marker_dir_name in (".handoff-active.d", ".ready-for-review-active.d")
        ]

        cleared = self._run_capturing_stderr(
            json.dumps({"hook_event_name": "SessionStart", "source": "clear", "session_id": new_id})
        )

        assert cleared.returncode == 0
        assert pid_lookup.read_text().split("\n")[0] == new_id
        for marker in old_markers:
            assert marker.read_text() == old_marker_content
        assert list((isolated_home / ".claude").glob(f".*-active.d/{new_id}")) == []

    def test_traversal_session_id_does_not_overwrite_active_marker_canary(
        self, isolated_home
    ):
        """The resume repoint builds `$_active_dir/$SESSION_ID` from the payload, so an unvalidated
        '../canary' id would replace a file one level up, in ~/.claude. The canary is planted in that shape."""
        active_dir = isolated_home / ".claude" / ".plan-review-active.d"
        active_dir.mkdir(parents=True)
        canary = plant_traversal_canary(isolated_home)
        canary.write_text(_active_bypass_marker_content(_dead_pid()))
        canary_state = _marker_state(canary)

        result = self._run_capturing_stderr(_resume_payload(TRAVERSAL_SESSION_ID))

        assert result.returncode == 0
        _assert_marker_untouched(canary, canary_state)
        assert self._sessions_files(isolated_home) == []
        assert "[capture-session-id]" in result.stderr
        assert "not a valid path component" in result.stderr

    def test_unresolvable_start_time_does_not_block_and_emits_stderr(
        self, isolated_home, tmp_path
    ):
        """CLAUDE_PID_START's resolution failure must fail open like every
        other step in this hook: no lookup file written, session startup not
        blocked, and a stderr diagnostic naming the branch. Forced by
        shadowing `ps` on PATH with a stub that fails only the `-o lstart=`
        invocation; $CLAUDE_PID is unset here (autouse fixture), so the
        derivation makes no `-o ppid=` call at all and resolves $PPID
        directly, isolating this failure to the new branch."""
        real_ps = shutil.which("ps")
        assert real_ps, "ps must be resolvable to build a stub that shadows it"
        stub_dir = tmp_path / "ps-stub"
        stub_dir.mkdir()
        stub_ps = stub_dir / "ps"
        stub_ps.write_text(
            "#!/bin/bash\n"
            'for arg in "$@"; do\n'
            '  [ "$arg" = "lstart=" ] && exit 1\n'
            "done\n"
            f'exec "{real_ps}" "$@"\n'
        )
        stub_ps.chmod(0o755)

        result = self._run_capturing_stderr(
            json.dumps({"session_id": "start-time-failure-session"}),
            extra_env={"PATH": f"{stub_dir}{os.pathsep}{os.environ['PATH']}"},
        )

        assert result.returncode == 0
        assert self._sessions_files(isolated_home) == []
        assert "[capture-session-id]" in result.stderr
        assert "could not resolve start time" in result.stderr

    def test_resume_skips_idle_expired_marker_and_repoints_fresh_one(self, isolated_home):
        """An idle-expired marker must stay expired across a resume: the hook never
        repoints it, whatever PID it holds. `.plan-review-active.d` sorts after
        `.handoff-active.d`, so its repoint shows the loop moves past a skipped entry.
        A fresh marker under a session id that extends the resumed one stays untouched, so
        the loop addresses only `<dir>/<session id>` and never a prefix match.
        An earlier-sorting directory with no entry for this session does not stop the loop."""
        sid = "resume-expired-and-fresh-session"
        config_dir = isolated_home / ".claude"
        stale_content = _active_bypass_marker_content(_dead_pid())
        other_session_marker = _write_active_bypass_marker_file(
            config_dir, ".aaa-active.d", "resume-other-session", stale_content, age_seconds=_FRESH_MARKER_AGE_SECONDS
        )
        expired_marker = _write_active_bypass_marker_file(
            config_dir, ".handoff-active.d", sid, stale_content, age_seconds=_EXPIRED_MARKER_AGE_SECONDS
        )
        sibling_marker = _write_active_bypass_marker_file(
            config_dir, ".handoff-active.d", f"{sid}-sibling", stale_content, age_seconds=_FRESH_MARKER_AGE_SECONDS
        )
        fresh_marker = _write_active_bypass_marker_file(
            config_dir, ".plan-review-active.d", sid, stale_content, age_seconds=_FRESH_MARKER_AGE_SECONDS
        )
        other_session_state = _marker_state(other_session_marker)
        expired_state = _marker_state(expired_marker)
        sibling_state = _marker_state(sibling_marker)
        fresh_mtime = fresh_marker.stat().st_mtime_ns

        result = self._run_capturing_stderr(_resume_payload(sid))

        assert result.returncode == 0
        _assert_marker_untouched(other_session_marker, other_session_state)
        _assert_marker_untouched(expired_marker, expired_state)
        _assert_marker_untouched(sibling_marker, sibling_state)
        _assert_marker_repointed_to_hook_pid(fresh_marker, fresh_mtime)
        assert result.stderr == ""

    @pytest.mark.parametrize(
        "malformed_content",
        ["", "0\n"],
        ids=["empty", "zero"],
    )
    def test_resume_leaves_fresh_malformed_pid_marker_untouched(self, isolated_home, malformed_content):
        """A fresh marker whose content is not a positive PID is left for the predicate to
        evict. An empty one is what `marker.sh activate`'s truncating write leaves before its
        content lands, so a resume on the same session id can meet one."""
        sid = "resume-malformed-pid-session"
        marker = _write_active_bypass_marker_file(
            isolated_home / ".claude",
            ".handoff-active.d",
            sid,
            malformed_content,
            age_seconds=_FRESH_MARKER_AGE_SECONDS,
        )
        state_before = _marker_state(marker)

        result = self._run_capturing_stderr(_resume_payload(sid))

        assert result.returncode == 0
        _assert_marker_untouched(marker, state_before)
        assert result.stderr == ""

    def test_resume_repoints_fresh_marker_and_keeps_its_mtime(self, isolated_home):
        """Keeping the mtime means a resume never moves the marker's idle window."""
        sid = "resume-fresh-session"
        marker = _write_active_bypass_marker_file(
            isolated_home / ".claude",
            ".handoff-active.d",
            sid,
            _active_bypass_marker_content(_dead_pid()),
            age_seconds=_FRESH_MARKER_AGE_SECONDS,
        )
        mtime_before = marker.stat().st_mtime_ns

        result = self._run_capturing_stderr(_resume_payload(sid))

        assert result.returncode == 0
        _assert_marker_repointed_to_hook_pid(marker, mtime_before)
        assert result.stderr == ""

    def test_resume_repoints_only_the_markers_under_the_config_dir_override(self, isolated_home, tmp_path):
        """A set CLAUDE_CONFIG_DIR replaces `$HOME/.claude` as the repoint's search root."""
        sid = "resume-config-dir-override-session"
        override_dir = tmp_path / "profile"
        override_marker = _write_active_bypass_marker_file(
            override_dir,
            ".handoff-active.d",
            sid,
            _active_bypass_marker_content(_dead_pid()),
            age_seconds=_FRESH_MARKER_AGE_SECONDS,
        )
        home_marker = _write_active_bypass_marker_file(
            isolated_home / ".claude",
            ".handoff-active.d",
            sid,
            _active_bypass_marker_content(_dead_pid()),
            age_seconds=_FRESH_MARKER_AGE_SECONDS,
        )
        override_mtime = override_marker.stat().st_mtime_ns
        home_state = _marker_state(home_marker)

        result = self._run_capturing_stderr(
            _resume_payload(sid), extra_env={"CLAUDE_CONFIG_DIR": str(override_dir)}
        )

        assert result.returncode == 0
        _assert_marker_repointed_to_hook_pid(override_marker, override_mtime)
        _assert_marker_untouched(home_marker, home_state)
        assert result.stderr == ""

    def test_resume_reads_the_live_owner_registry_under_the_config_dir_override(
        self, isolated_home, tmp_path, live_pid
    ):
        """The live-owner registry is read from the CLAUDE_CONFIG_DIR override, so a marker whose
        live owner is registered there stays untouched."""
        sid = "resume-config-dir-override-live-owner-session"
        # `_seed_session` writes under `<home>/.claude`, so `tmp_path` stands in as the override's
        # parent, and nothing is registered under `isolated_home`. The assertion fails loudly if a
        # fixture relayout makes HOME and the override one directory.
        override_dir = tmp_path / ".claude"
        assert override_dir.resolve() != (isolated_home / ".claude").resolve()
        _seed_session(tmp_path, sid, live_pid)
        marker = _write_active_bypass_marker_file(
            override_dir,
            ".handoff-active.d",
            sid,
            _active_bypass_marker_content(live_pid),
            age_seconds=_FRESH_MARKER_AGE_SECONDS,
        )
        state_before = _marker_state(marker)

        result = self._run_capturing_stderr(
            _resume_payload(sid), extra_env={"CLAUDE_CONFIG_DIR": str(override_dir)}
        )

        assert result.returncode == 0
        _assert_marker_untouched(marker, state_before)
        assert result.stderr == ""

    def test_resume_behind_shim_repoints_fresh_marker_to_claude_pid_not_shim_pid(self, isolated_home):
        """The hook runs as a child of `sh`, so its `$PPID` is the shell's pid. The marker must hold
        `$CLAUDE_PID` (pytest's own pid), the process the gates probe for liveness, and not the
        shell's pid, which exits as soon as the hook returns."""
        sid = "resume-behind-shim-session"
        marker = _write_active_bypass_marker_file(
            isolated_home / ".claude",
            ".handoff-active.d",
            sid,
            _active_bypass_marker_content(_dead_pid()),
            age_seconds=_FRESH_MARKER_AGE_SECONDS,
        )
        mtime_before = marker.stat().st_mtime_ns
        env = {**os.environ, "HOME": str(isolated_home), "CLAUDE_PID": str(os.getpid())}

        result = subprocess.run(
            ["sh", "-c", f'"{CAPTURE_SESSION_ID_HOOK}"; true'],
            input=_resume_payload(sid),
            capture_output=True,
            text=True,
            check=False,
            env=env,
        )

        _assert_marker_repointed_to_hook_pid(marker, mtime_before)
        assert result.stderr == ""

    @pytest.mark.parametrize("owner", ["second-process", "hook-own-pid"])
    def test_resume_leaves_fresh_marker_holding_live_pid_untouched(self, isolated_home, live_pid, owner):
        """A marker holding a live PID that the `sessions/` registry ties to the resumed id is
        left alone. A second live process on the same session id, such as a headless
        `claude -p --continue`, may also fire a `resume` SessionStart. Repointing the owner's
        marker to it would let the owner's next gate check evict the marker once
        that process exits. `hook-own-pid` models an in-process `/resume`. No `sessions/` entry
        is seeded, so only the hook's own lookup write ties the PID to the id. The case therefore
        pins that the lookup write runs before the loop. The later dead-PID marker's repoint shows
        the loop moves past that skip."""
        sid = "resume-live-owner-session"
        config_dir = isolated_home / ".claude"
        if owner == "second-process":
            owner_pid = live_pid
            _seed_session(isolated_home, sid, owner_pid)
        else:
            owner_pid = os.getpid()
        marker = _write_active_bypass_marker_file(
            config_dir,
            ".handoff-active.d",
            sid,
            _active_bypass_marker_content(owner_pid),
            age_seconds=_FRESH_MARKER_AGE_SECONDS,
        )
        later_marker = _write_active_bypass_marker_file(
            config_dir,
            ".plan-review-active.d",
            sid,
            _active_bypass_marker_content(_dead_pid()),
            age_seconds=_FRESH_MARKER_AGE_SECONDS,
        )
        state_before = _marker_state(marker)
        later_mtime = later_marker.stat().st_mtime_ns

        result = self._run_capturing_stderr(_resume_payload(sid))

        assert result.returncode == 0
        _assert_marker_untouched(marker, state_before)
        _assert_marker_repointed_to_hook_pid(later_marker, later_mtime)
        assert result.stderr == ""

    @pytest.mark.parametrize(
        ("registered_session_id", "registered_start_time"),
        [
            ("successor-session-after-clear", None),
            # No live process started at the epoch, so this start time never matches live_pid's.
            (_UNTIED_LIVE_PID_SESSION_ID, "Thu Jan  1 00:00:00 1970"),
        ],
        ids=["another-session", "stale-start-time"],
    )
    def test_resume_repoints_fresh_marker_holding_live_pid_not_tied_to_the_session(
        self, isolated_home, live_pid, registered_session_id, registered_start_time
    ):
        """A live stored PID that its `sessions/` entry does not tie to the resumed id is
        repointed. After a `/clear` the old process stays alive under another session id,
        so a resume of the old id in a second process must still take that id's markers.
        Otherwise the resumed bypass dies when the old process exits. A reused PID leaves
        an entry naming the resumed id under another process's start time, so the tie
        checks the start time too."""
        sid = _UNTIED_LIVE_PID_SESSION_ID
        _seed_session(isolated_home, registered_session_id, live_pid, start_time=registered_start_time)
        marker = _write_active_bypass_marker_file(
            isolated_home / ".claude",
            ".handoff-active.d",
            sid,
            _active_bypass_marker_content(live_pid),
            age_seconds=_FRESH_MARKER_AGE_SECONDS,
        )
        mtime_before = marker.stat().st_mtime_ns

        result = self._run_capturing_stderr(_resume_payload(sid))

        assert result.returncode == 0
        _assert_marker_repointed_to_hook_pid(marker, mtime_before)
        assert result.stderr == ""

    def test_unwritable_lookup_path_emits_only_the_hook_diagnostic(self, isolated_home):
        """A lookup path the hook cannot open yields its one diagnostic line, with
        bash's own redirect error kept off stderr."""
        lookup_path = isolated_home / ".claude" / "sessions" / str(os.getpid())
        lookup_path.mkdir(parents=True)

        result = self._run_capturing_stderr(json.dumps({"session_id": "unwritable-lookup-session"}))

        assert result.returncode == 0
        assert lookup_path.is_dir()
        assert result.stderr == (
            f"[capture-session-id] could not write lookup file {lookup_path}; "
            "respond-pr skill will fail at Step 0\n"
        )

    @pytest.mark.parametrize(
        ("failing_tool", "stub_failure_arm"),
        [
            ("mktemp", "echo 'stub mktemp failed' >&2; exit 1"),
            ("touch", "echo 'stub touch failed' >&2; exit 1"),
            ("mv", "echo 'stub mv failed' >&2; exit 1"),
            # The named temp's directory does not exist, so the `printf` redirect cannot open it.
            ("mktemp", "printf '%s\\n' \"${1%/*}/missing-dir/${1##*/}\"; exit 0"),
        ],
        ids=["mktemp", "touch", "mv", "printf-redirect"],
    )
    def test_failed_repoint_keeps_marker_and_moves_on(
        self, isolated_home, tmp_path, failing_tool, stub_failure_arm
    ):
        """A step failing partway leaves the marker's prior bytes, no temp file and one
        diagnostic. Neither the stub's own stderr line nor bash's redirect error may
        reach the hook's stderr."""
        sid = "resume-failed-repoint-session"
        config_dir = isolated_home / ".claude"
        stale_content = _active_bypass_marker_content(_dead_pid())
        failing_marker = _write_active_bypass_marker_file(
            config_dir, ".handoff-active.d", sid, stale_content, age_seconds=_FRESH_MARKER_AGE_SECONDS
        )
        later_marker = _write_active_bypass_marker_file(
            config_dir, ".plan-review-active.d", sid, stale_content, age_seconds=_FRESH_MARKER_AGE_SECONDS
        )
        failing_mtime = failing_marker.stat().st_mtime_ns
        later_mtime = later_marker.stat().st_mtime_ns
        stub_body = (
            'case "$*" in\n'
            f"  *{shlex.quote(str(failing_marker.parent))}*) {stub_failure_arm} ;;\n"
            "esac\n"
            'exec "$REAL" "$@"'
        )
        shim_env = real_binary_shim_env(tmp_path / "stub-bin", {failing_tool: stub_body})

        result = self._run_capturing_stderr(_resume_payload(sid), extra_env=shim_env)

        assert result.returncode == 0
        assert failing_marker.read_text() == stale_content
        assert failing_marker.stat().st_mtime_ns == failing_mtime
        assert list(failing_marker.parent.iterdir()) == [failing_marker]
        _assert_marker_repointed_to_hook_pid(later_marker, later_mtime)
        assert result.stderr == (
            f"[capture-session-id] could not repoint {failing_marker}; "
            "the next gate check evicts it if its stored PID is dead\n"
        )

    @pytest.mark.parametrize(
        "payload_fields",
        [
            {"hook_event_name": "SubagentStart"},
            {},
            {"source": "resume"},
            {"hook_event_name": "SessionStart", "source": "compact"},
            {"hook_event_name": "SessionStart"},
            {"hook_event_name": "SubagentStart", "source": "resume"},
            {"hook_event_name": "SessionStart", "source": "startup"},
            {"hook_event_name": "SessionStart", "source": "clear"},
        ],
        ids=[
            "subagent-start",
            "no-event-name",
            "resume-source-without-event-name",
            "compact",
            "session-start-without-source",
            "subagent-start-with-resume-source",
            "startup",
            "clear",
        ],
    )
    @pytest.mark.parametrize("stored_pid_owner", ["dead-pid", "hook-own-pid"])
    def test_non_resume_payload_leaves_fresh_marker_untouched(self, isolated_home, payload_fields, stored_pid_owner):
        """The event name must be positively `SessionStart`, so a payload with a `source` but no
        event name must not repoint."""
        sid = "non-resume-session"
        stored_pid = _dead_pid() if stored_pid_owner == "dead-pid" else os.getpid()
        marker = _write_active_bypass_marker_file(
            isolated_home / ".claude",
            ".handoff-active.d",
            sid,
            _active_bypass_marker_content(stored_pid),
            age_seconds=_FRESH_MARKER_AGE_SECONDS,
        )
        state_before = _marker_state(marker)

        result = self._run_capturing_stderr(json.dumps({**payload_fields, "session_id": sid}))

        assert result.returncode == 0
        _assert_marker_untouched(marker, state_before)
        assert result.stderr == ""

    @pytest.mark.parametrize(
        "payload_fields",
        [
            {"hook_event_name": "SubagentStart"},
            {"hook_event_name": "SessionStart", "source": "compact"},
            {"hook_event_name": "SessionStart", "source": "resume"},
        ],
        ids=["subagent-start", "compact", "resume"],
    )
    @pytest.mark.parametrize("stored_pid_owner", ["hook-own-pid", "live-pid-of-another-session"])
    def test_idle_expired_marker_holding_live_pid_is_never_repointed(
        self, isolated_home, live_pid, payload_fields, stored_pid_owner
    ):
        """An idle-expired marker is never repointed, whatever live PID it holds. The
        `hook-own-pid` marker is also protected by the registry skip, since the hook's lookup
        write ties its PID to the session id. The `live-pid-of-another-session` marker has no
        such tie, so on a resume only the idle-window check keeps it from the repoint, and on
        any other event the event gate and the idle-window check each do."""
        sid = "expired-live-pid-session"
        if stored_pid_owner == "hook-own-pid":
            stored_pid = os.getpid()
        else:
            stored_pid = live_pid
            _seed_session(isolated_home, "successor-session-after-clear", stored_pid)
        marker = _write_active_bypass_marker_file(
            isolated_home / ".claude",
            ".handoff-active.d",
            sid,
            _active_bypass_marker_content(stored_pid),
            age_seconds=_EXPIRED_MARKER_AGE_SECONDS,
        )
        state_before = _marker_state(marker)

        result = self._run_capturing_stderr(json.dumps({**payload_fields, "session_id": sid}))

        assert result.returncode == 0
        _assert_marker_untouched(marker, state_before)
        assert result.stderr == ""
        if stored_pid_owner == "hook-own-pid":
            lookup_lines = (isolated_home / ".claude" / "sessions" / str(os.getpid())).read_text().split("\n")
            assert lookup_lines[0] == sid, "the hook's lookup write must tie the stored PID to the session id"
