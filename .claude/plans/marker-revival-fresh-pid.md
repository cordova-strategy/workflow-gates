# Stop capture-session-id.sh from reviving idle-expired active-bypass markers

## Context

Goal: make `claude/.claude/hooks/capture-session-id.sh` rewrite an active-bypass marker's PID only when that marker is still within its 60-minute idle window, so an expired bypass stays expired.

Ask: "please continue" (carried from a handoff); "1681 is merged what's next" (carried from a handoff)

Today the hook's loop over `"$CONFIG_DIR"/.*-active.d` rewrites `<dir>/$SESSION_ID` to `$CLAUDE_PID` on every SessionStart and SubagentStart, with no freshness check. The rewrite exists so that a `--continue` resume, which runs under a new PID, does not have its live markers evicted by `kill -0` on the old PID. But it also gives an idle-expired marker from an interrupted skill a live PID and a fresh mtime on the next subagent spawn. That revives a bypass the 60-minute idle expiry was meant to end. A CISO review on the Cursor adapter Phase 5a-1 branch raised this. The engineer chose to fix it in its own PR, planned by the architect: "Separate PR and ask the architect to plan it" (carried from a handoff). Landing it before Cursor adapter Phase 5a-2 was the prior session agent's recommendation. The engineer then delegated that order to the architect (row 13).

The intended outcome:
- An expired marker is never revived.
- A fresh marker carrying a stale PID is still updated on resume.
- SubagentStart, which runs under the same `$CLAUDE_PID`, writes nothing.

## Approach

Add a side-effect-free helper, `_lib_active_bypass_marker_fresh_pid`, to `_lib.sh`, beside the predicate it is carved from (row 11). It prints a marker's stored PID only when the PID is well-formed and the marker is inside its 60-minute idle window. On `SessionStart` only, `capture-session-id.sh` repoints a marker when that helper passes and the stored PID differs from the hook's own PID. The repoint keeps the marker's mtime, and a failed repoint leaves the marker's prior bytes and prints one diagnostic. The gate predicate and `marker.sh status` call the same helper, so the PID grammar and the window have one home. A resume therefore never revives an expired marker and never extends a live one's window, and `SubagentStart` writes nothing.

Behavior of the hook, per `.*-active.d/<session id>` entry:
- Any event but `SessionStart` (a `SubagentStart`, or a payload with no `hook_event_name`): no write. Only a resume brings the session a new process, and a resume fires `SessionStart` (G1) with `hook_event_name` set (G3).
- Expired marker, any PID: no write. The next gate check or sweep evicts it, as today.
- Malformed PID (empty, non-numeric, negative): no write. The predicate evicts it on its next read.
- Fresh marker already holding the hook's PID (a compaction, or any other `SessionStart` in the same process): no write.
- Fresh marker holding another PID (a `--continue`/`--resume`): the content becomes the hook's PID and the mtime stays as it was.
- Any step of that write fails: the entry keeps its prior bytes, the temp file is removed, one stderr line names the entry, the loop moves on to the next directory, and the hook still exits 0.

Alternatives weighed:
- **A plain `printf >` rewrite inside the freshness check**, which refreshes the mtime on every resume. Rejected in row 5.
- **Removing the rewrite loop.** Rejected: a resumed session's markers keep the dead old PID, so the first gate check evicts every live bypass. That reverses the loop's stated purpose (`capture-session-id.sh:111-115`) and the Context's second intended outcome.
- **No hook write: every liveness reader also accepts a marker whose session is registered live under a new PID**, through `_lib_registered_live_sid` (`_lib.sh:3664`). `marker-clear-stale.py`'s review-pr branch already does this for its artifacts (`:33-38`, `:220`). Rejected: it moves resume continuity out of one gated write and into every liveness reader, and each move has a concrete cost.
  - The predicate cannot reuse `_lib_resolve_claude_pid`. With no registered ancestor, that function falls back to `_lib_adapter_session_pair` (`_lib.sh:3870`), which under the Cursor adapter returns the conversation's own id. A Cursor marker whose host PID died would then read live, so a host restart would no longer end its bypass.
  - A one-hop resolver such as `_lib_hook_claude_pid` is too shallow. `nudge-handoff-near-context-cap.sh` runs the base predicate in a `bash -c` under `timeout` (`:677`; `_lib.sh:133`), so that process's `$PPID` is `timeout`, two hops below `claude`. The evicting predicate would delete a resumed session's live marker there.
  - The predicate therefore needs a registered-only ancestor walk carved out of `_lib_resolve_claude_pid`, the resolver that every `marker.sh` write and the Cursor identity path share.
  - The sweep's generic branch (`marker-clear-stale.py:243-252`) must also accept a live registered session. Otherwise `marker.sh clear-stale` evicts every resumed session's live bypass.
  - Four gate headers state liveness as the stored PID's `kill -0` (`require-memory-skill.sh:25-26`, `require-plan-review.sh:23-25`, `require-ready-for-review.sh:21-23`, `require-respond-pr.sh:14-15`), as does `docs/hooks.md:598`. Each would be wrong after a resume.
  - The stored PID never becomes live again after a resume. Every gated call for the rest of the skill would pay one more capped `ps -o lstart=` (`_lib.sh:3673`).
  - Against those costs, the gated write's only residual race needs a second live process on the same session id during a resume's `SessionStart` (row 7).
- **Calling `_lib_active_bypass_marker_live` from the hook.** Rejected: its `kill -0` fails on exactly the resumed session's dead old PID, and its eviction deletes the marker the rewrite exists to keep (`_lib.sh:3502-3507`).
- **An inline grammar-and-window check in the hook.** Rejected: it would be a third copy of a pair `_lib.sh:3466-3467` already says must change together (row 2).
- **Putting M1 in a helper file of its own.** Rejected in row 11.
- **Evicting expired markers from the hook.** Rejected: the next predicate read or sweep evicts them already, and an `rm` widens a fail-open informational hook's write surface for no gain.

**Assumption ledger**

**Root:** `capture-session-id.sh` rewrites every existing `.*-active.d/$SESSION_ID` entry with the hook's PID on every `SessionStart` and `SubagentStart`. It checks neither the stored PID's grammar nor the marker's age, and `printf >` resets the mtime. An idle-expired or malformed marker from an interrupted skill therefore gets a live PID and a fresh window, and its bypass revives (row 1).

**Givens:**
- G1. A `--continue`/`--resume` keeps the session id, runs under a new claude PID, and fires `SessionStart`. Reason: Claude Code's hook contract imposes it. [verified: `docs/design-decisions/worktree-lock-session-id.md:18`, which cites Anthropic's Hooks reference; `capture-session-id.sh:111-115`] Two in-repo sources disagree on the id: `require-plan-review.sh:42` says a resumed session gets a new `session_id`, and `.claude/plans/cursor-adapter.md:1551` records that the sources conflict. The design's safety does not rest on G1. If a resume takes a new id, the loop matches no entry and writes nothing, so only resume continuity is lost.
- G2. BSD and GNU `touch -r` copy the reference file's mtime, and a same-directory `mv` (a rename) keeps the moved file's mtime. Reason: the OS userland imposes it. [unverified for the rename; `touch -r` precedent at `claude/.claude/scripts/_branch-records-lib.sh:386-387`] Verification step 1 settles the GNU half on CI, and step 2 settles the BSD half.
- G3. Every `SessionStart` payload, a `resume` one included, carries `hook_event_name: "SessionStart"`. Reason: Claude Code's hook contract imposes it. [verified for `compact`: `docs/precompact-hook-behavior.md:116` lists the field among an observed `compact` payload's seven keys] [unverified for `resume`: `check-python-floor.sh:26` already relies on it there, and Anthropic's Hooks reference, cited at `docs/design-decisions/worktree-lock-session-id.md:18`, is the primary source] No CI test settles the `resume` half, because every test payload supplies the field. The design's safety does not rest on G3. A payload without the field gets no write, so only resume continuity is lost.

**Mechanisms:**
- **M1.** Add `_lib_active_bypass_marker_fresh_pid MARKER_PATH` to `claude/.claude/hooks/_lib.sh`, directly above `_lib_active_bypass_marker_live`.
  - It keeps the predicate's arity-guard shape, with one argument.
  - It reads the PID with the predicate's existing `_lib_capped cat ... | _lib_capped tr -d '[:space:]'` line, `|| true` included.
  - It prints the PID and returns 0 only when the PID matches `^[0-9]+$` and `_lib_capped find "$marker" -mmin -60` prints the path. Otherwise it prints nothing and returns 1.
  - It prints with `printf '%s'`, so the output has no trailing newline. `_lib_registered_live_sid` prints its id the same way (`_lib.sh:3675`).
  - It never evicts, never touches, and never runs `kill -0`. The docstring states that last fact and why: the resume rewrite calls it on a marker whose stored PID is dead.
  - The docstring carries the `set -e` caller note in its siblings' words (`_lib.sh:3652-3653`): "Return 1 is an ordinary outcome, so a caller under `set -e` calls this in a conditional context."
  - It takes a path because all three callers already hold one. Session-id validation stays with each caller: the predicate (`_lib.sh:3480`), the hook (`capture-session-id.sh:68`), and status's documented caller contract (`marker.sh:335-336`).
  - The predicate's `|| true`/`pipefail` note and its `-mmin -60` idiom and touch-on-use note (`_lib.sh:3492-3501`) move into M1.

  anchors: root, row1, row2, row11
- **M2.** The predicate and `marker.sh status` call M1.
  - Predicate: `if stored_pid=$(_lib_active_bypass_marker_fresh_pid "$marker") && kill -0 "$stored_pid" 2>/dev/null; then return 0; fi`, followed by the existing `rm -f` and `return 1`. `local stored_pid` stays a separate declaration so the assignment's status is not masked.
  - `_status_report_active_bypass`: the probe pre-check at `marker.sh:348-350` becomes `stored_pid=$(_lib_active_bypass_marker_fresh_pid "$marker_path") && ! kill -0 "$stored_pid" 2>/dev/null`.
  - Delete both "must change together" notes (`_lib.sh:3466-3467`, `marker.sh:333-334`).
  - `marker.sh`'s second Known bound comment (`:339-340`) is followed by one line in its shape, carrying row 3's hung-`find` cost: "Known bound: a hung `find` costs that cap twice per well-formed marker."

  anchors: row2, row3
- **M3.** In `capture-session-id.sh`, the loop runs only when the payload's `hook_event_name` is `SessionStart`, read with `_lib_jq` the way `:59` reads `.session_id`. Inside it, an entry is repointed only when all three conditions hold:
  - `[ -f "$_entry" ]`;
  - M1 prints a PID for it;
  - that PID differs from `$CLAUDE_PID`.

  The loop comment states each of these facts in its own sentence:
  - The rewrite repoints a resumed session's markers that are still inside the idle window.
  - It runs on `SessionStart` only, because only a resume brings the session a new process.
  - It keeps the mtime, so a resume never moves that window.
  - The temp is dot-prefixed, so `marker-clear-stale.py`'s sweep skips it.
  - The rename can undo a `marker.sh deactivate` that a second live process on the same session id runs between `touch -r` and `mv`.

  anchors: root, row1, row4, row5, row7
- **M4.** The repoint writes through a same-directory temp, as one `&&` chain per entry. `_temp` is reset to empty before each entry, so a failure never acts on an earlier entry's temp.
  1. `_temp=$(mktemp "$_active_dir/.capture-session-id.XXXXXX")`. The `XXXXXX` suffix is the template both GNU and BSD accept (`_config.sh:1255` uses the same same-directory, dot-prefixed shape).
  2. `printf '%s\n' "$CLAUDE_PID"` into the temp, the format `marker.sh activate` writes (`marker.sh:905`).
  3. `touch -r "$_entry" -- "$_temp"`.
  4. `mv -f -- "$_temp" "$_entry"`.

  Each step's stderr is discarded. One cleanup arm runs when any step fails:
  - `rm -f -- "$_temp"` when `_temp` is set;
  - one stderr line, `[capture-session-id] could not repoint <entry path>; the next gate check evicts it if its stored PID is dead`, matching the header's one-line-diagnostic contract (`capture-session-id.sh:29-36`);
  - the loop continues with the next directory.

  The entry then holds either the new PID with its old mtime or its prior bytes. With one arm, a failure injected at any step exercises the same cleanup. That arm also covers `printf`, a builtin no test can shadow. M3's three conditions sit outside the chain, so an entry M3 skips never reaches the arm and prints nothing. Lighter primitives checked:
  - (a) An in-place `printf >` followed by a `touch -r` from a saved reference. It still needs a temp file, and a failed restore leaves a refreshed mtime, which fails in the same open direction as the bug.
  - (b) Reading the old mtime with `stat` and writing it back with `touch -t`/`-d`. It needs the GNU/BSD `stat` split `marker.sh:374-377` already carries plus a GNU/BSD `date` epoch-formatting split, and its failed restore fails open the same way.
  - (c) An embedded `python3 -c` `os.utime` call. `claude/.claude/rules/shell-script-conventions.md` reserves embedded Python for syscalls bash cannot express, and `touch -r` expresses this one.

  anchors: row5, row6, row7
- **M5.** In `docs/hooks.md`'s `capture-session-id.sh` entry (`:202`), "or a resume of that session picks them up again" becomes "or a resume of that session within those 60 idle minutes picks them up again".
  - No other sentence in the doc changes. Once the fix lands, `:598`'s eviction paragraph, `:602`'s list of refreshing hooks and `:614`'s status claim are accurate as written.
  - The kept mtime, the same-PID skip and the temp file are how the hook works. They live in M3's loop comment, not in the feature doc (CLAUDE.md §Durable text).

  anchors: root
- **M6.** Tests. Every marker fixture M6 adds gets the whole-second mtime `int(time.time()) - age` through `os.utime`.
  - The stamp is floored, never rounded, because rounding can make a stamp younger than its age. Flooring only makes it older, which every age M6 plans (1800, 3500, 3601, 3700) tolerates.
  - A whole-second stamp also keeps case 3's mtime equality independent of the precision `touch -r` copies.
  - The existing 3599- and 3601-second bracket tests (`test_lib_markers.py:588-607`) keep their float `time.time() - age` stamps, unchanged. A floored 3599 stamp starts less than a second inside the window, a margin the hook's startup can consume on a `find` that compares sub-second times, as GNU's is reported to [unverified].
  - `claude/.claude/hooks/tests/conftest.py` gains one shared marker builder, beside `_seed_session`.
    - It writes `<config dir>/<directory name>/<session id>` with the given content. Given an age, it sets the floored stamp. With no age, it sets no stamp.
    - It spells `marker.sh activate`'s `"<pid>\n"` content once (`marker.sh:905`), rather than deriving it from `marker.sh`.
    - `test_lib_markers.py`'s `_write_active_bypass_marker` (`:209`) becomes a thin call to it that passes no age, so every existing predicate test keeps its current mtime. The hook tests use the builder directly.
  - `test_lib_markers.py`, direct M1 tests through `_lib_sh_helpers._run_lib_call`:
    - A fresh marker holding `_dead_pid()` prints exactly that PID and returns 0. This pins that M1 checks no liveness.
    - A `"<pid>\n"` marker prints the PID with no trailing newline.
    - A marker 3500 seconds old returns 0, which pins the window from its fresh side.
    - Each of these returns exactly 1 with empty stdout and empty stderr: a marker 3601 seconds old, empty contents, non-numeric contents, negative contents, a missing file, and a call with no argument after `set -u`.
    - In every case where the file exists, it still exists afterwards with its mtime unchanged.
    - The module docstring's function list gains M1.
  - `test_capture_session_id.py`, one subprocess case per hook branch. The hook's PID is `os.getpid()`, as `test_valid_input_writes_lookup_file` pins (`:51`). Every fixture holds `"<pid>\n"` content. A no-write assertion compares content, `st_mtime_ns`, `st_ctime_ns` and `st_ino` before and after the run.
    1. A `SessionStart` `resume` payload, with `.handoff-active.d/<id>` 3700 seconds old and `.plan-review-active.d/<id>` 1800 seconds old, both holding `_dead_pid()`: no write to the first, the second is repointed, and stderr is empty. The second directory sorts after the first, so this pins that the loop moves on past a skipped entry.
    2. A `SessionStart` payload with `source` `compact`, and a fresh marker holding the hook's own PID: no write, and stderr is empty.
    3. A `SessionStart` `resume` payload, and a fresh marker holding `_dead_pid()`: the content is exactly `f"{os.getpid()}\n"`, the mtime equals the pre-run stamp, the directory lists only the marker, and stderr is empty.
    4. As case 3, with the marker in `.handoff-active.d` and a second fresh `_dead_pid()` marker in `.plan-review-active.d`, which sorts after it. The case is parametrized over `mktemp`, `touch` and `mv`.
       - Each variant shadows one tool through `helpers.real_binary_shim_env`. The stub writes a line to stderr and exits 1 on a call naming the first marker's directory, and runs `$REAL` on every other call.
       - Each asserts exit 0, the first marker's content and `st_mtime_ns` unchanged, and a listing of only the marker in its directory.
       - Each asserts the second marker is repointed as in case 3, which pins that the loop moves on past a failed repoint.
       - Each asserts stderr equals exactly M4's diagnostic line for the first marker.
       - No variant shadows `printf`, for the reason M4 gives.
    5. A fresh marker holding `_dead_pid()`, parametrized over a `SubagentStart` payload and a payload with no `hook_event_name`: no write, and stderr is empty.
       - A subagent spawn is where the revival was first reported.
       - The second variant pins M3's allow-list: a check that skips only `SubagentStart` fails it.
  - The existing predicate tests (`test_lib_markers.py:179-607`) and status tests (`TestMarkerScriptStatusActiveBypassProbe`, `test_marker_script.py:5755`) are M2's regression suite, unchanged.

  anchors: row3, row8

**Rows:**
1. The loop rewrites `<dir>/$SESSION_ID` with `$CLAUDE_PID` whenever the file exists. It has no grammar check, no freshness check and no same-PID check, and `printf >` resets the mtime. [verified: `capture-session-id.sh:116-122`]
2. The predicate and `_status_report_active_bypass` each carry the PID read, the `^[0-9]+$` grammar and the `find -mmin -60` window, and both docstrings say they must change together. No other shell file under `claude/.claude` applies `-mmin -60` to an active-bypass marker. [verified: `_lib.sh:3466-3467`, `:3497-3503`; `marker.sh:333-334`, `:348-350`; a grep for `mmin -60` over `claude/.claude/**/*.sh` finds one other hit, `require-routing-read.sh:67`, on a different marker]
3. Reordering the checks to grammar, then window, then `kill -0` changes no verdict and no eviction, because all three are side-effect-free reads joined by `&&`.
   - Cost in the predicate: every gate check that finds a marker forks one more subshell for M1's `$(...)` capture, and a dead-PID marker pays one capped `find` before its eviction.
   - Cost in `marker.sh status`: the pre-check and the predicate each call M1, so every well-formed marker pays two capped `find` calls where it paid one. The cost per failure mode:
     - A hung `find` costs `_lib_capped`'s cap (5 seconds plus its 2-second grace) twice per well-formed marker, where it cost it once.
     - A hung `cat` costs that cap twice, as it does today.
     - A stalled mount has no bound, as today, because the uncapped `[ -f ]` and `rm -f` stall first (`marker.sh:345`; `_lib.sh:3490`, `:3506`).
   - The capped-read timing tests still hold. A hung `cat` empties the PID and fails the grammar before any `find` runs (`test_lib_markers.py:496-543`). A hung `find` still withholds the bypass and evicts (`:446-493`).

   [verified: reads] [unverified: not run; Verification step 3 settles it]
4. The engineer delegated the choice of whether the resume rewrite keeps the marker's mtime. [engineer-verified: "Ask the architect"] The option descriptions shown with that question were the session's own proposal, and no row relies on them.
5. Decision under row 4: the rewrite keeps the mtime. [verified: `docs/hooks.md:602` and `:614`, and `_lib.sh:3510-3524`, list the only mtime refreshers: the four gate hooks' checks and `nudge-handoff-near-context-cap.sh`'s handoff label. Status reads never refresh.] Reasons:
   - A resume is not a gate check. A refreshing rewrite would make this hook an unlisted fifth refresher, which is the defect class this plan removes for `SubagentStart`.
   - The time between exit and resume is idle time for the interrupted skill.
   - With the mtime kept, the hook can never move the window. The race between M1's check and the rename then cannot revive an idle-expired marker (row 7).

   Cost: a resume late in the window keeps only the remainder. If no refreshing gate check runs before it lapses, the gate denies and the skill re-activates. That is the same fail-closed outcome as any idle expiry (`docs/hooks.md:598`, `:608`).
6. No reader sees the dot-prefixed temp. `marker-clear-stale.py` skips dotfiles. The predicate, status and the nudge enumeration address only `<dir>/<session id>`. A session id cannot start with `.`, so the temp cannot pose as a `.review-pr-active.d` `<session id>.<suffix>` sibling. [verified: `marker-clear-stale.py:160-165`; `_lib.sh:923`, `:3437-3438`, `:3489`; `marker.sh:343`; `nudge-handoff-near-context-cap.sh:677-693`]
   - Known bound: a hook killed between `mktemp` and `mv` orphans one temp, which the sweep never removes. It grants no bypass, because no reader addresses it.
7. M4 has three side effects.
   - The renamed marker takes `mktemp`'s 0600 mode instead of the umask-derived mode `marker.sh activate`'s `printf >` gives it (`marker.sh:905`). A reader running as another user would read an empty PID, which the predicate withholds and evicts (`_lib.sh:3497-3507`), so the change fails closed.
   - A removal landing between `touch -r` and `mv` is undone by the rename, which recreates the entry with the new PID and the pre-removal mtime.
     - After an idle eviction, that mtime is already expired, so the marker stays expired.
     - After a dead-PID eviction, the marker gets the repoint it was due.
     - A `marker.sh deactivate` (`marker.sh:929`) is the one removal the rename undoes. It needs a second live process on the same session id to deactivate during this hook's `SessionStart` run, because `SubagentStart` never writes.
     - A removal before `touch -r` makes `touch -r` fail, and nothing is written.
   - The writes stay uncapped, like the hook's own `mkdir -p` and `printf` (`capture-session-id.sh:101`, `:106`), which stall first on a hung filesystem.

   [verified: reads]
8. The tests follow `shell-script-conventions.md`'s split: the input matrix sits in M1's direct tests, and the hook's subprocess tests keep one case per branch. A no-write assertion compares ctime and inode as well as content and mtime. ctime catches an in-place write or an mtime restore. The inode catches a rename that keeps both content and mtime. [verified: `claude/.claude/rules/shell-script-conventions.md`, the "Extract pure bash" bullet]
9. `.claude/plans/cursor-adapter.md` describes the pre-fix rewrite at `:1551` and `:5521`. The first says a resume "also refreshes the file's mtime", so "the resumed session keeps the bypass if a gate checks within 60 minutes". Neither sentence feeds a Cursor-side mechanism, because the adapter registers no such hook. [verified: grep of `cursor-adapter.md`]
10. The hook fix with its hook tests, the shared helper with its direct tests, the predicate and `marker.sh status` rewiring, and the `docs/hooks.md` updates stay in this plan's scope. [engineer-verified: "These all sound reasonable but I have some comments. One, why are we adding more to lib.sh rather than a different helper file? And also the docs updates seem way too granular"]

    anchors: root
11. M1 goes in `_lib.sh`, directly above the predicate, rather than in a helper file of its own.
    - `.claude/rules/bash-unit-test-seams.md` ranks "Extend an existing sibling lib whose domain already covers it" first. That lib is `_lib.sh`, which holds the predicate and its touch wrapper (`_lib.sh:3441-3542`). No other `_`-prefixed lib under `claude/.claude/hooks/` or `claude/.claude/scripts/` references an active-bypass marker. The rule's second choice, `_lib.sh` "once two or more hooks need the helper", names it too.
    - All three callers already reach `_lib.sh`: the predicate is in it, `capture-session-id.sh:54` sources it, and so does `marker.sh:8`.
    - A file holding M1 alone would still have to be sourced by `_lib.sh`, because the predicate calls M1. Every hook would load the same code, and the active-bypass cluster would split across two files.
    - Moving the whole cluster (the predicate, its touch wrapper and M1) into its own file is a `_lib.sh` cluster move. `code-file-size-exceptions.toml:46` says "the gate for moving any cluster" is "recorded in #1117, which governs this file's shape and ceiling".
    - M1 adds little net length to `_lib.sh`. Its PID read, grammar, window and their comments move out of the predicate. M2 deletes the predicate's "must change together" note.

    [verified: the bash-unit-test-seams rule; a grep for `active\.d|active_bypass` over `claude/.claude/**/*.sh`, whose only `_`-prefixed hit is `_lib.sh`; `capture-session-id.sh:54`; `marker.sh:7-8`; `code-file-size-exceptions.toml:43-46`] [unverified: #1117's own text, which this session did not read]
12. `_lib.sh` and `marker.sh` each have an exact-ceiling row in `code-file-size-exceptions.toml`: 6271 and 1213 lines, each equal to the file's current count. `test_code_file_size.py` fails when a file's count differs from its row.
    - M1 and M2 change `_lib.sh`'s count, and M2 changes `marker.sh`'s, so both rows' `ceiling` values change with them.
    - `select-tests.py` selects that test for any `.sh` change.
    - `test_lib_markers.py` (607 lines), `test_capture_session_id.py` (358 lines) and `claude/.claude/hooks/tests/conftest.py` have no row, and the whole projected diff could not lift any of them past the 1,000-line limit.
    - `claude/.claude/tests/helpers.py` has a row whose reason sends a helper used by one test tree to that tree's local module. The shared marker builder serves only `claude/.claude/hooks/tests/`, so it goes in that tree's `conftest.py`, and `helpers.py` is unchanged.

    [verified: `code-file-size-exceptions.toml:43-46`, `:246-249`, `:488-491`; line counts by a whole-file grep in this checkout; `select-tests.py:203-209`, `:1142-1143`; `docs/design-decisions/code-file-line-limit.md`, "Exception ceilings are exact, in both directions"]
13. The engineer delegated to the architect the order of this fix versus Cursor adapter Phase 5a-2. [engineer-verified: "Ask the architect about order. It might be best for you to hand off the revival fix to a new session"]

    anchors: root
14. Decision under row 13: this PR merges before Cursor adapter Phase 5a-2, and 5a-2's `/plan-review` runs after this merge. This is `plan-architect`'s recommendation under row 13's delegation, not the engineer's choice. Reasons:
    - 5a-2's plan revision must restate this hook's resume behavior at `.claude/plans/cursor-adapter.md:1551` and `:5521` (row 9), so it should be revised against the merged fix.
    - Otherwise the two changes are independent, because the adapter registers no `capture-session-id.sh` hook (row 9).
    - Both may change the line counts of `_lib.sh` and `marker.sh`, whose ceilings are exact (row 12). Whichever PR merges second recomputes both ceilings against the merged files.

    [verified: row 9's grep; `docs/design-decisions/code-file-line-limit.md`, "Exception ceilings are exact, in both directions"]

## Critical files

- `claude/.claude/hooks/_lib.sh`: M1, and the predicate half of M2. Reuse `_lib_capped`.
- `claude/.claude/scripts/marker.sh`: the `_status_report_active_bypass` half of M2, and its Known bound comment.
- `claude/.claude/hooks/capture-session-id.sh`: M3, M4 and the loop comment. Reuse M1, `_lib_jq` as `:59` calls it, and the existing `_lib_valid_session_id_component` check at `:68`.
- `claude/.claude/hooks/tests/conftest.py`: the shared marker builder, beside `_seed_session` and `_dead_pid`.
- `claude/.claude/hooks/tests/test_lib_markers.py`: M1's direct tests. Reuse `_lib_sh_helpers._run_lib_call`, `_MARKER_DIR_NAME` and `_LIB_SH`. `_write_active_bypass_marker` (`:209`) becomes a thin call to the shared builder.
- `claude/.claude/hooks/tests/test_capture_session_id.py`: the five hook cases. Reuse `_run_capturing_stderr`, the shared builder, `helpers.real_binary_shim_env` (`claude/.claude/tests/helpers.py:3546`) for case 4's stubs, and `_dead_pid` (`from .conftest import _dead_pid`, as `test_log_reviewer_round.py:30` does).
- `docs/hooks.md`: M5.
- `code-file-size-exceptions.toml`: the `ceiling` of the `_lib.sh` and `marker.sh` rows, set to each file's new line count (row 12).

Dispatch split: one `code-writer` dispatch covers all eight files. The hook consumes M1's contract, and every file shares the same idle-window background, so a split would have to restate it.

Projected diff: ~355 lines.

## Verification

1. Write the five `test_capture_session_id.py` cases before editing the hook. Run `scripts/venv-run.sh pytest claude/.claude/hooks/tests/test_capture_session_id.py`, and confirm that each case fails against the current loop: cases 1, 4 and 5 on content, and cases 2 and 3 on mtime. After M3 and M4 land, all five pass, and CI's `ubuntu-24.04` run (`.github/workflows/tests.yml:28`) settles G2's GNU half.
2. Run the same file on macOS with coreutils' `libexec/gnubin` directory left out of `PATH`, so `touch`, `mv` and `mktemp` resolve to the stock tools under `/usr/bin` or `/bin` while `bash` still resolves to Homebrew's.
   - Do not put `/bin` or `/usr/bin` ahead of Homebrew's bin directory. The hook's `#!/usr/bin/env bash` would then run `/bin/bash` 3.2, which fails `_config.sh:40`'s floor check, so cases 1, 3 and 4 would fail for a reason unrelated to G2.
   - Record `command -v bash touch mv mktemp`, the `bash --version` line showing it clears the floor, and the result in the PR description.
   - `README.md:123`'s macOS setup puts gnubin first on `PATH`, so only such a run settles G2's BSD half. Without it, G2 stays unverified for BSD.
3. `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py` passes, with `test_code_file_size.py` among the tests it selects (row 12).
4. `scripts/list-shell-files.sh | xargs -0 scripts/venv-run.sh shellcheck` and `scripts/venv-run.sh ruff check claude/.claude/hooks/tests/` are clean.
5. `grep -n 'mmin -60' claude/.claude/hooks/_lib.sh claude/.claude/scripts/marker.sh` matches only lines inside M1 and nothing in `marker.sh`.

## Out of scope

- The stale sentences in `.claude/plans/cursor-adapter.md` (`:1551`, `:5521`; row 9). This plan confirms the deferral to that plan's Phase 5a-2 revision.
  - They are that plan's citations, verified at its own revision and governed by its own `/plan-review` and ledger rows.
  - Neither feeds a Cursor-side mechanism.
  - That revision should add the window condition and drop "also refreshes the file's mtime".
  - The PR description names both lines so the revision picks them up.
  - Row 14 places that revision after this PR merges.
- The other copies of the 60-minute threshold: `marker-clear-stale.py:241-251` and `session-marker-dashboard.sh`'s `age_min -ge 60` (`docs/hooks.md:598`). The Python sweep cannot call a bash helper, and a comment already cross-references it. Folding either copy into one source is a cross-language change beyond this bug.
- Cleanup of orphaned `.capture-session-id.*` temps (row 6).
- Moving the active-bypass cluster out of `_lib.sh` into its own file (row 11). `code-file-size-exceptions.toml:46` assigns any cluster move to #1117.
- A test that pins the set of shipped files referencing `.*-active.d`, so that a new writer fails CI until it is reviewed.
  - It guards against a future writer, not a defect this change introduces.
  - 21 non-test files under `claude/.claude` reference `active.d` today, most of them readers, so the pin would also fire on every new reader.
- Moving the pre-existing marker builders in `test_marker_script.py` (`_status_line`) and `test_require_memory_skill.py:70` onto the shared builder. Both predate this change and sit in files it does not otherwise touch.
