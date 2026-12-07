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

Add a side-effect-free helper, `_lib_active_bypass_marker_stored_pid_in_window`, to `_lib.sh`, beside the predicate it is carved from (row 11). It prints a marker's stored PID only when the PID is well-formed and the marker is inside its 60-minute idle window. Only on a `SessionStart` whose `source` is `resume`, `capture-session-id.sh` repoints a marker when that helper passes and the stored PID is not a live process that `_lib_registered_live_sid` ties to this session id (row 24). The repoint keeps the marker's mtime. A resume therefore never revives an expired marker and never extends a live one's window. A failed repoint leaves the marker's prior bytes and prints one diagnostic. Every other event, a compaction or a `SubagentStart` included, writes nothing. The gate predicate and `marker.sh status` call the same helper, so the PID grammar has one home. The helper reads the window from `_LIB_ACTIVE_BYPASS_MARKER_IDLE_MINUTES`, its one home on `origin/main`.

Behavior of the hook, per `.*-active.d/<session id>` entry:
- Any payload but a `SessionStart` whose `source` is `resume` (a compaction, a `SessionStart` with no `source`, a `SubagentStart` with any `source`, or a payload with no `hook_event_name`): no write. Only a resume moves the session onto this process from another one, and a resume fires `SessionStart` (G1) with `source` `resume` (G3). On any other event a marker holding another process's PID stays that process's, so a gate's `kill -0` still ends its bypass when that process dies (row 24).
- Expired marker, any PID: no write. The next gate check or sweep evicts it, as today.
- Malformed PID (empty, non-numeric, negative, zero or zero-padded; row 19): no write. The predicate evicts it on its next read.
- Fresh marker holding a live PID that `_lib_registered_live_sid` ties to this session id: no write (row 16). That covers a second live process on the same session id, such as a headless `claude -p --continue`, and the hook's own PID at an in-process `/resume`, which the lookup write at `:106` has just registered to this session id.
- Fresh marker holding a live PID tied to another session id or to none (the pre-`/clear` process now running under a new id, a reused PID, or a PID whose `ps` failed): repointed, as a dead PID is below (row 16).
- Fresh marker holding a dead PID (a `--continue`/`--resume`): the content becomes the hook's PID and the mtime stays as it was.
  - The adopter is any process whose `SessionStart` on this session id carries `source` `resume`. Besides a real resume, that includes a headless `claude -p --continue` child run beside a live owner, if such a child fires `resume` (row 16). The hook cannot tell the two apart.
  - The adopted marker stays live while the adopter lives and gate checks keep refreshing it.
  - A fresh marker that a dead headless `claude -p --continue` child left on this session id is adopted too: the child and the pre-resume process both registered `sessions/<pid>` to this id, so nothing tells their markers apart.
  - The `resume` gate removes the compaction trigger, not this adoption.
- Any step of that write fails:
  - the entry keeps its prior bytes;
  - the temp file is removed;
  - one stderr line names the entry;
  - the loop moves on to the next directory;
  - the hook still exits 0;
  - no later event retries the repoint;
  - a marker whose stored PID is dead is then evicted at the first gate check, and the skill re-activates.
- Any payload: the hook never extends a marker's idle window, so a subagent spawn, a compaction or a resume no longer keeps a bypass alive.
  - Only the gate hooks' own checks and the handoff nudge's label refresh a marker (`docs/hooks.md:602-614`). This consequence is intended (row 5).
  - `require-plan-review.sh` and `require-memory-skill.sh` refresh only on narrow writes (`docs/hooks.md:605-606`). A `/plan-review` or memory-skill run that makes no such write for 60 minutes, as while `/plan-review`'s reviewers run, therefore loses its bypass and must re-activate.
  - A `/plan-review` run's own plan-file and `agent-reviews/` writes exit `require-plan-review.sh` before its refresh, so they are not such writes. Its bypass then lasts 60 minutes from activation unless the run makes another in-repo write.
  - `require-plan-review.sh`'s denial then names neither the idle expiry nor a way to re-activate, unlike the memory-skill denial (G3). This plan accepts that gap, and Out of scope names its follow-up.
  - A lapsed `/plan-review` bypass also ends the round-count exemption for that run's reviewer spawns. `require-architect-consult.sh` (`:89`) and `log-reviewer-round.sh` (`:81`) exempt a spawn only while the `.plan-review-active.d` marker reads live, and neither refreshes it. After the lapse:
    - `log-reviewer-round.sh` records a later reviewer spawn as a `/code-review` round in `.reviewer-round-state.d` only when its reviewed state, the head commit and staged diff, is not yet recorded there, and only up to the consult threshold. Several reviewers spawned at one state add one round.
    - Those entries outlive the run, so a later `/code-review` on the branch reaches its forced consult sooner.
    - Once that state file is at the threshold, `require-architect-consult.sh` can deny a reviewer spawn at a new state mid-review, with a demand for a `plan-architect` consult.
  - This plan accepts that consequence too, because a refresh in either reader would be the new refresher row 5 rejects. How often a `/plan-review` fan-out runs past the window is unmeasured. Out of scope names the consult denial in the same follow-up, with the skill-side re-activation that would keep the exemption live at each fan-out.
  - The first liveness read after a `/plan-review` lapse, such as a reviewer dispatch's, deletes its marker.
    - A resume whose `SessionStart` lacks `source` `resume` reaches the same deletion at any age, because the marker keeps the dead pre-resume PID (G3, row 29).
    - `require-routing-read.sh` checks only that marker's presence (`:62-63`) before its routing-read freshness test (`:65-67`), which denies an `Agent` spawn once the last ROUTING.md read is 60 minutes old.
    - After the deletion, the run's later spawns skip that re-read demand, which the subagent-spawn refresh used to keep reachable. That fails open.
    - Only a spawn between the deletion and the skill's deactivate meets the fail-open. The skill deactivates before its `plan-architect` revision dispatch (`plan-review/SKILL.md:296`, `:299`), so that dispatch was never routing-gated.
    - This plan accepts it in this PR (row 34). A refresh in `require-routing-read.sh` or another reader would be the new refresher row 5 rejects. A predicate that stops evicting would change every gate's dead-PID and idle recovery.
    - A `marker.sh activate plan-review` that `/plan-review` itself would run before a later reviewer fan-out would re-create the marker without either. Alternatives weighed records why row 5 does not reject it and why it waits for the follow-up Out of scope names.

Alternatives weighed:
- **A plain `printf >` rewrite inside the freshness check**, which refreshes the mtime on every resume. Rejected in row 5.
- **Removing the rewrite loop.** Rejected: a resumed session's markers keep the dead old PID, so the first gate check evicts every live bypass. That reverses the loop's stated purpose (`capture-session-id.sh:111-115`) and the Context's second intended outcome.
- **No hook write: every liveness reader also accepts a marker whose session is registered live under a new PID**, through `_lib_registered_live_sid`. `marker-clear-stale.py`'s review-pr branch already does this for its artifacts (`:33-38`, `:220`). Rejected: it moves resume continuity out of one gated write and into every liveness reader, and each move has a concrete cost.
  - The predicate cannot reuse `_lib_resolve_claude_pid`. With no registered ancestor, that function falls back to `_lib_adapter_session_pair`, which under the Cursor adapter returns the conversation's own id. A Cursor marker whose host PID died would then read live, so a host restart would no longer end its bypass.
  - A one-hop resolver such as `_lib_hook_claude_pid` is too shallow. `nudge-handoff-near-context-cap.sh` runs the base predicate in a `bash -c` under `timeout` (`:677`; `_lib.sh:133`), so that process's `$PPID` is `timeout`, two hops below `claude`. The evicting predicate would delete a resumed session's live marker there.
  - The predicate therefore needs a registered-only ancestor walk carved out of `_lib_resolve_claude_pid`, the resolver that every `marker.sh` write and the Cursor identity path share.
  - The sweep's generic branch (`marker-clear-stale.py:241-252`) must also accept a live registered session. Otherwise `marker.sh clear-stale` evicts every resumed session's live bypass.
  - Four gate headers state liveness as the stored PID's `kill -0` (`require-memory-skill.sh:25-26`, `require-plan-review.sh:23-25`, `require-ready-for-review.sh:21-23`, `require-respond-pr.sh:14-15`), as does `docs/hooks.md:598`. Each would be wrong after a resume.
  - The stored PID never becomes live again after a resume. Every gated call for the rest of the skill would pay one more capped `ps -o lstart=` in `_lib_registered_live_sid`.
  - Against those costs, the gated write's residual races need a `marker.sh` write or a gate refresh on the same session id during one `resume` `SessionStart`'s run (row 7).
- **Repointing on every `SessionStart`, a compaction included.** Rejected in row 24. A compaction keeps the process, so the repoint would hand the compacting process another process's fresh bypass. One example is a bypass that a dead headless `claude -p --continue` child left. The gate's `kill -0` should end that bypass instead.
- **Repointing a fresh marker whatever its stored PID's liveness.** Rejected in row 16.
- **Skipping every fresh marker whose stored PID is alive**, without tying that PID to the session. Rejected in row 16.
- **Calling `_lib_active_bypass_marker_live` from the hook.** Rejected: its `kill -0` fails on exactly the resumed session's dead old PID, and its eviction deletes the marker the rewrite exists to keep.
- **An inline grammar-and-window check in the hook.** Rejected: it would be a third copy of the grammar-and-window pair row 2 finds in the predicate and status.
- **Putting M1 in a helper file of its own.** Rejected in row 11.
- **Evicting expired markers from the hook.** Rejected: the next predicate read or sweep evicts them already, and an `rm` widens a fail-open informational hook's write surface for no gain.
- **Re-activating from `/plan-review` itself**: `claude-skills/skills/plan-review/SKILL.md` would re-run Step 0's `marker.sh activate plan-review` before each reviewer fan-out after the first, so the marker would be present and live at every spawn. It is the marker's normal writer, not the hook-side refresher row 5 rejects. Deferred to the follow-up Out of scope names:
  - Its placement must be designed against the ROUTING.md re-read. `marker.sh activate`'s plan-review backfill counts only a ROUTING.md read from the previous 5 minutes, so where the step sits decides whether the next spawn meets `require-routing-read.sh`'s re-read demand.
  - The lapse falls while the first fan-out's reviewers run, so a re-activation before the first fan-out changes nothing.
  - The Step 0 fixture comment (`plan-review/SKILL.md:17`) says "Do not duplicate the recipe elsewhere; the test re-reads it from here.", so a second activate step needs a shape that keeps one copy of the recipe.
  - That file lies outside this plan's Critical files.

`origin/main` holds #1689 (`08df1e02`), which also changes `_lib.sh`, `marker.sh`, `test_lib_markers.py`, `test_marker_script.py`, `test_log_reviewer_round.py` and `docs/hooks.md`. Line cites follow three rules:
- A line cite points at the file as it stood at `0898c725`, this branch's merge base before it merged `origin/main`.
- Where this plan describes #1689's code, it names the function, test or constant rather than a line.
- For `_lib.sh`, `marker.sh`, `test_marker_script.py` and `test_log_reviewer_round.py` code that #1689 or this change moved, it names the function or test rather than a line, except in rows 2 and 15.

**Assumption ledger**

**Root:** `capture-session-id.sh` rewrites every existing `.*-active.d/$SESSION_ID` entry with the hook's PID on every `SessionStart` and `SubagentStart`. It checks neither the stored PID's grammar nor the marker's age, and `printf >` resets the mtime. An idle-expired or malformed marker from an interrupted skill therefore gets a live PID and a fresh window, and its bypass revives (row 1).

**Givens:**
- G1. A `--continue`/`--resume` keeps the session id, runs under a new claude PID, and fires `SessionStart`. Reason: Claude Code's hook contract imposes it. [verified: `docs/design-decisions/worktree-lock-session-id.md:18`, which cites Anthropic's Hooks reference; `capture-session-id.sh:111-115`]
  - Two in-repo sources disagree on the id: `require-plan-review.sh:42` says a resumed session gets a new `session_id`, and `.claude/plans/cursor-adapter.md:1551` records that the sources conflict.
  - The design's safety does not rest on G1. If a resume takes a new id, the loop matches no entry and writes nothing, so only resume continuity is lost.
  - An in-process `/resume` instead keeps the claude PID and switches the process to the resumed session id. [unverified: not observed; the lookup write at `:106` registers the payload's id to this PID either way]
- G2. BSD and GNU `touch -r` copy the reference file's mtime, and a same-directory `mv` (a rename) keeps the moved file's mtime. Reason: the OS userland imposes it. [unverified for the rename; `touch -r` precedent at `claude/.claude/scripts/_branch-records-lib.sh:386-387`] Verification step 1 settles the GNU half on CI, and step 2 settles the BSD half.
- G3. A resume's `SessionStart` payload carries `hook_event_name: "SessionStart"` and `source: "resume"`, and a compaction's carries `source: "compact"`. Reason: Claude Code's hook contract imposes it.
  - [verified: each source below, with what it establishes]
    - `docs/design-decisions/worktree-lock-session-id.md:18` records that Anthropic's Hooks reference lists `resume` among `SessionStart`'s `source` matcher values.
    - `docs/hooks.md:259` says the `resume` matcher covers a genuine `--resume`/`--continue` resume.
    - `claude/.claude/hooks/check-python-floor.sh:26` already filters on `.hook_event_name == "SessionStart"` and `.source == "resume"`.
    - `docs/precompact-hook-behavior.md:116` lists both fields among an observed `compact` payload's seven keys, with `source` `"compact"`.
    - `<config-dir>/.session-config-keys-log.jsonl` holds `resume` rows. `record-session-config-keys.sh` exits unless `hook_event_name` is `SessionStart` (`:47-48`) before it logs `.source` (`:52`; `docs/session-config-keys-log.md:14`), so each such row came from a payload carrying both fields.
  - [unverified: each gap below]
    - Anthropic's Hooks reference itself, not read this session.
    - Which entry point, `--continue`, `--resume` or an in-process `/resume`, fired a logged `resume` row.
  - No CI test settles it, because every test payload supplies both fields.
  - The design's bypass safety does not rest on G3. A resume whose payload lacks `source` `resume` gets no repoint. The first gate check then evicts its markers, and the skill re-activates. Resume continuity is lost, and no bypass leaks. `require-routing-read.sh`, which the same marker switches on rather than off, then stops demanding the ROUTING.md re-read for that run (row 34).
  - What the user then sees depends on the gate, on `origin/main`:
    - `require-memory-skill.sh`, `require-respond-pr.sh` and `require-ready-for-review.sh` add a note to their denial that the marker was treated as expired, listing idle time, a failed liveness probe and a timed-out read as the possible causes (`_lib_active_bypass_marker_eviction_note`, and `docs/hooks.md`'s paragraph on those three gates' eviction denies). Each denial's own instruction says what to do.
    - The note appears only when the gate's own check is the read that evicts, and only on that call. A marker an earlier reader removed leaves none: another Bash gate's check, the handoff nudge's enumeration past its context threshold, or `marker.sh status` or `clear-stale` (`docs/hooks.md`'s list after that paragraph). The memory-skill denial still names the idle expiry without the note.
    - `require-plan-review.sh` adds no such note, so its user is not told why the bypass ended. Its denial still names the skill to run (`:333-341`).
  - Row 29 records why the gate stays `resume`-only despite this risk, and Verification step 8 checks real entry points.

**Mechanisms:**
- **M1.** Add `_lib_active_bypass_marker_stored_pid_in_window MARKER_PATH` to `claude/.claude/hooks/_lib.sh`, directly above `_lib_active_bypass_marker_live`'s docstring and below `origin/main`'s `_LIB_ACTIVE_BYPASS_MARKER_EVICTED_STATUS` and `_LIB_ACTIVE_BYPASS_MARKER_IDLE_MINUTES` constants.
  - The name puts the freshness on the marker, not the PID, so a caller does not read the printed PID as live.
  - It keeps the predicate's arity-guard shape, with one argument.
  - It reads the PID with the predicate's `_lib_capped cat ... | _lib_capped tr -d '[:space:]'` line, `|| true` included, plus a `2>/dev/null` on the `tr` leg, which the predicate's line lacks and status's line has.
  - With `cat`'s and `find`'s `2>/dev/null`, that keeps a `_lib_capped` fallback note (`_lib.sh:137`) off a caller's stderr.
  - It prints the PID and returns 0 only when the PID matches `^[1-9][0-9]*$` (row 19) and `_lib_capped find "$marker" -mmin "-$_LIB_ACTIVE_BYPASS_MARKER_IDLE_MINUTES"` prints the path. Otherwise it prints nothing and returns 1. The docstring calls the grammar "a positive decimal without leading zeros", and names the window by that constant, not as a minute count.
  - The constant stays the window's one home: no code or comment in M1 spells the minute count.
  - It prints with `printf '%s'`, so the output has no trailing newline. `_lib_registered_live_sid` prints its id the same way.
  - It never evicts, never touches, and never runs `kill -0`. The docstring states that last fact and why: the resume rewrite calls it on a marker whose stored PID is dead.
  - The docstring carries the `set -e` caller note in its siblings' words: "Return 1 is an ordinary outcome, so a caller under `set -e` calls this in a conditional context."
  - It takes a path because all three callers already hold one. Session-id validation stays with each caller: the predicate and the hook check it, and status documents it as its caller's contract.
  - The predicate's two comment blocks on its read move into M1 in `origin/main`'s wording: the `|| true`/`pipefail` note, and the block holding the `find -mmin` idiom and touch-on-use sentences.
  - `_lib_acquire_append_lock`'s header stops claiming the predicate's PID-liveness check and states its own: it evicts when the lock file's content is all digits and `kill -0` on it fails. The lock's grammar is unchanged (row 19).

  anchors: root, row1, row2, row11, row19
- **M2.** The predicate and `marker.sh status` call M1.
  - Predicate: `if stored_pid=$(_lib_active_bypass_marker_stored_pid_in_window "$marker") && kill -0 "$stored_pid" 2>/dev/null; then return 0; fi`, followed by `origin/main`'s eviction branch unchanged: its race comment, the capped `rm -f`, and `return "$_LIB_ACTIVE_BYPASS_MARKER_EVICTED_STATUS"`. `local stored_pid` stays a separate declaration so the assignment's status is not masked.
  - `_status_report_active_bypass`: `origin/main`'s probe pre-check, its PID read and its `^[0-9]+$`, `kill -0` and `find -mmin` tests, becomes `stored_pid=$(_lib_active_bypass_marker_stored_pid_in_window "$marker_path") && ! kill -0 "$stored_pid" 2>/dev/null`. `origin/main`'s `liveness_status` branches, which print `stale` only on the evicted status, stay unchanged.
  - Delete both "must change together" notes, in the predicate's docstring and in `_status_report_active_bypass`'s header.
  - The predicate's docstring says its "holds a PID" clause means M1's grammar, and lists a zero or zero-padded PID among its eviction causes (row 19).
  - `_status_report_active_bypass`'s second Known bound comment is followed by one line in its shape, carrying row 3's hung-`find` cost: "Known bound: a hung `find` costs that cap twice per well-formed marker."

  anchors: row2, row3, row19
- **M3.** In `capture-session-id.sh`, one `_lib_jq` call reads two `@tsv` fields: `session_id`, and `source` only when `hook_event_name` is `SessionStart`. That call replaces `:59`'s read of `.session_id` alone, so reading `source` adds no `jq` call. The loop runs only when the second field is `resume` (row 24). Every event but `SessionStart` yields an empty second field, so a `SubagentStart` carrying `source` `resume` never reaches the loop. The hook splits the line on its last tab with parameter expansion, because `@tsv` escapes a tab inside a field. An `IFS=$'\t' read -r` split would drop an empty leading field and let `resume` take an empty id's place. Inside the loop, an entry is skipped, in this order, when:
  - `[ -f "$_entry" ]` fails;
  - M1 prints no PID for it;
  - `kill -0` finds that PID alive and `_lib_registered_live_sid "$CONFIG_DIR"`, its stderr discarded, prints `$SESSION_ID` for it (row 16).

  Otherwise M4 repoints it. At an in-process `/resume`, a marker holding the hook's own PID meets the last skip. That PID passed `ps -o lstart=` at `:95`. The lookup write at `:106` has just registered it to `$SESSION_ID` with that start time. Only a failed `ps` would let it through, to a repoint that writes the same PID under the same mtime.

  The loop comment states each of these facts in its own sentence:
  - The rewrite repoints a resumed session's markers that are still inside the idle window.
  - It runs only on a `SessionStart` whose `source` is `resume`.
  - Only a resume moves the session onto this process from another one.
  - On any other event a marker holding another process's PID stays that process's, so a gate's `kill -0` still ends its bypass when that process dies.
  - A marker whose stored PID is a live process that `_lib_registered_live_sid` ties to this session id is left alone, so a second process on the same session id does not take it from its owner.
  - A live stored PID tied to another session id or to none is repointed, as after a `/clear`, a PID reuse or a failed `ps`.
  - A freshness probe that cannot run skips the entry silently, as an expired marker is skipped.
  - It keeps the mtime, so a resume never moves that window.
  - The temp is dot-prefixed, so `marker-clear-stale.py`'s sweep skips it.
  - A temp orphaned by a hook killed between `mktemp` and `mv` stays inert and is never removed.
  - The rename can replace a `marker.sh activate` that runs between the stored-PID read and `mv`.
  - The rename can also undo a `marker.sh deactivate` that runs between `touch -r` and `mv`.
  - Two kinds of process can run either command: a second live process on the same session id, and this process's own leftover background work after an in-process `/resume`.
  - Either process may run its command after the stored-PID read, which the registry skip cannot cover.
  - The `activate` replace fails closed once this process exits.
  - The `deactivate` undo is the one fail-open arm, and the entry's lifetime is still bounded by this process's own.

  anchors: root, row1, row4, row5, row6, row7, row16, row17, row24, row25, row29
- **M4.** The repoint writes through a same-directory temp, as one `&&` chain per entry. `_temp` is reset to empty before each entry, so a failure never acts on an earlier entry's temp.
  1. `_temp=$(mktemp "$_active_dir/.capture-session-id.XXXXXX")`. The `XXXXXX` suffix is the template both GNU and BSD accept (`_config.sh:1255` uses the same same-directory, dot-prefixed shape).
  2. `printf '%s\n' "$CLAUDE_PID"` into the temp, the format `marker.sh activate` writes. Its `2>/dev/null` comes before `> "$_temp"`, so bash's own error for a failed open is discarded too. The lookup write at `:106` takes the same order, so its failure also prints only the hook's one diagnostic.
  3. `touch -r "$_entry" -- "$_temp"`.
  4. `mv -f -- "$_temp" "$_entry"`.

  Each step's stderr is discarded. One cleanup arm runs when any step fails:
  - `rm -f -- "$_temp"` when `_temp` is set;
  - one stderr line, `[capture-session-id] could not repoint <entry path>; the next gate check evicts it if its stored PID is dead`, matching the header's one-line-diagnostic contract (`capture-session-id.sh:29-36`);
  - the loop continues with the next directory.

  The entry then holds either the new PID with its old mtime or its prior bytes. M3's skip conditions sit outside the chain, so an entry M3 skips never reaches the arm and prints nothing. With one arm, a failure injected at any step exercises the same cleanup. That arm also covers a failed `printf`. `printf` is a builtin, so no test can shadow it. M6's case 3 therefore reaches `printf`'s redirect through a `mktemp` stub that names a temp in a missing directory. Lighter primitives checked:
  - (a) An in-place `printf >` followed by a `touch -r` from a saved reference. It still needs a temp file, and a failed restore leaves a refreshed mtime, which fails in the same open direction as the bug.
  - (b) Reading the old mtime with `stat` and writing it back with `touch -t`/`-d`. It needs the GNU/BSD `stat` split `marker.sh` already carries plus a GNU/BSD `date` epoch-formatting split, and its failed restore fails open the same way.
  - (c) An embedded `python3 -c` `os.utime` call. `claude/.claude/rules/shell-script-conventions.md` reserves embedded Python for syscalls bash cannot express, and `touch -r` expresses this one.

  anchors: row5, row6, row7
- **M5.** `docs/hooks.md` changes at `:169`, `:430` and `:606`, and `docs/handoff-nudge.md` at `:39` and `:209`. Its `docs/` line cites and quoted before-texts are this branch's HEAD (`8b5100b7`).
  - In the `require-routing-read.sh` entry (`docs/hooks.md:169`), "active during a running `/plan-review` session" becomes "active while the session's `<config-dir>/.plan-review-active.d/<session id>` marker exists, from the skill's activation until the skill deactivates it or a liveness check evicts it, as one does after 60 idle minutes". The gate tests only that marker's presence (`require-routing-read.sh:62-63`).
  - In the `log-routing-read.sh` entry (`:430`), the second sentence changes and three new sentences follow it. The hook acts only on a Read whose `file_path` matches `*/skills/plan-review/ROUTING.md` (`log-routing-read.sh:20-23`).
    - "Writes a per-session routing-read marker when `~/.claude/skills/plan-review/ROUTING.md` is read during an active `/plan-review` session." becomes "Writes a per-session routing-read marker when a Read of a path ending `/skills/plan-review/ROUTING.md` lands while the session's `<config-dir>/.plan-review-active.d/<session id>` marker exists." That hook also tests only the marker's presence (`log-routing-read.sh:50-51`).
    - "`require-routing-read.sh` honors that marker for 60 minutes after its last write." is new (`require-routing-read.sh:65-67`).
    - "On every such Read, with no active-marker precondition, it also writes `<config-dir>/.plan-review-pending-read.d/<session id>`." is new (`log-routing-read.sh:43-44`).
    - "`marker.sh activate plan-review` then writes the routing-read marker when that record is under 5 minutes old, so a Read from the previous 5 minutes still satisfies `require-routing-read.sh` from activation." is new (`marker.sh:898-909`).
  - The `capture-session-id.sh` entry's clause "within those 60 idle minutes" (`:202`) is already committed at HEAD, so M5 makes no further edit there.
  - `:606`'s HEAD text "targeting `MEMORY.md`, or a `Write` that creates a new file under `memory/`" becomes "targeting `MEMORY.md`, a `Write` that creates a new file under `memory/`, or a Write/Edit/MultiEdit to a path under `<config-dir>/projects/` containing `/memory/` that the hook cannot resolve". That is the gate's refresh set: the unresolvable-path arm (`require-memory-skill.sh:103-106`) and the two write classes (`:109-121`) each reach the refresh at `:141`. This change makes that set the only thing that extends a memory-skill bypass.
  - In the `/handoff` active-bypass marker bullet (`docs/handoff-nudge.md:39`), "live until the skill deactivates it or the session ends" becomes "live until the skill deactivates it, the session ends, or 60 minutes pass with no nudge fire, since only a nudge fire refreshes it between activations" (rows 32 and 33). `nudge-handoff-near-context-cap.sh` touches that marker only through its label enumeration's `_lib_active_bypass_marker_live_and_touch` call, which runs after its threshold exit (`:601-603`) and its re-arm-spacing exit (`:622-624`).
  - In the Known limitations bullet on the same marker (`docs/handoff-nudge.md:209`), three sentences change and the last one, on the advisory nudge, stays (rows 32 and 33):
    - The bold lead's "is bounded only by PID liveness, not by the skill's own progress" becomes "is bounded by PID liveness and its 60-minute idle window, not by the skill's own progress".
    - The next sentence's "leaves the hard block suppressed for the remainder of that session, and `marker.sh clear-stale` cannot evict it since the owning process is still alive" becomes "leaves the hard block suppressed until the session ends or 60 minutes pass with no nudge fire". The dropped clause is false: the sweep evicts a live-PID marker idle 3600 seconds (`marker-clear-stale.py:241-252`).
    - "Run `~/.claude/scripts/marker.sh deactivate handoff` manually to clear it." becomes "Run `~/.claude/scripts/marker.sh deactivate handoff` manually to clear it sooner."
  - No other sentence in `docs/hooks.md` changes. Once the fix lands, `docs/hooks.md`'s `:598` eviction paragraph, `:602` list of refreshing hooks and `:614` status claim are accurate as written.
  - The kept mtime, the `resume` gate, the live-owner skip and the temp file are how the hook works. They live in M3's loop comment, not in the feature doc (CLAUDE.md §Durable text).

  anchors: root, row32, row33
- **M6.** Tests. Every marker fixture M6 adds or moves that carries an age gets the whole-second mtime `int(time.time()) - age` through `os.utime`.
  - The stamp is floored, never rounded, because rounding can make a stamp younger than its age. Flooring only makes it older, which every age M6 sets tolerates: half the window, the window minus 100 seconds, the window plus 1 second and the window plus 100 seconds in the new tests, and `_status_line`'s ages below.
  - A whole-second stamp also keeps case 2's mtime equality independent of the precision `touch -r` copies.
  - A test M6 adds writes each of its ages in terms of `ACTIVE_BYPASS_MARKER_IDLE_MINUTES * 60`, imported from `_lib_sh_helpers.py` as `origin/main`'s bracket tests import it, so no M6 test spells the window's length.
    - `test_capture_session_id.py`'s fresh age is half the window, and its expired age is the window plus 100 seconds.
    - M1's direct tests use the window minus 100 seconds and the window plus 1 second.
    - The existing `_status_line` call sites keep their literal ages.
  - `origin/main`'s bracket tests, `test_active_bypass_marker_live_one_second_inside_idle_window_still_live` and `test_active_bypass_marker_live_one_second_past_idle_window_already_expired`, keep their float `time.time() - age` stamps, unchanged. A floored stamp one second inside the window starts less than a second inside it. Startup time can consume that margin when `find` compares sub-second times.
  - `claude/.claude/hooks/tests/_lib_sh_helpers.py` gains `_active_bypass_marker_content(pid)` and one shared marker builder, `_write_active_bypass_marker_file`, beside `origin/main`'s `write_dead_pid_active_bypass_marker` (row 30). `claude/.claude/hooks/tests/conftest.py` gains only `_build_path_without_cap_binaries`, which drops both `timeout` and `gtimeout` from a PATH farm and asserts neither resolves. Its one consumer is M1's no-`timeout` test until the follow-up PR moves three older copies onto it (row 20).
    - The builder writes `<config dir>/<directory name>/<session id>` with the given content. Given an age, it sets the floored stamp. With no age, it sets no stamp.
    - `_active_bypass_marker_content` spells `marker.sh activate`'s `"<pid>\n"` content once, rather than deriving it from `marker.sh`. It takes the PID as an `int` or as text and keeps text verbatim, so a zero-padded PID keeps its padding. Every fixture and assertion this plan touches that means activate's bytes goes through it.
    - `test_lib_markers.py`'s `_write_active_bypass_marker` becomes a thin call to it that passes no age, so every existing predicate test keeps its current mtime. The hook tests use the builder directly.
    - `write_dead_pid_active_bypass_marker` becomes a one-line call, `_write_active_bypass_marker_file(home / ".claude", marker_dir_name, session_id, "99999999")`. It keeps its literal PID with no trailing newline, its signature and its comment, so its `origin/main` callers do not change.
    - The two helpers live in `_lib_sh_helpers.py`, not `conftest.py`, because the dead-PID helper calls the builder. Its comment keeps that module importable without the hooks conftest, for the scripts tests that import it.
    - The fixtures M6 adds or moves call the builder directly, with `_dead_pid()` where they need a dead PID.
  - `test_lib_markers.py`, direct M1 tests through `_lib_sh_helpers._run_lib_call`:
    - A fresh marker holding `_dead_pid()` prints exactly that PID and returns 0. This pins that M1 checks no liveness.
    - A `"<pid>\n"` marker prints the PID with no trailing newline.
    - A marker whose digits an interior space and tab split, `"12 \t34\n"`, prints `1234` and returns 0. This pins that M1 deletes interior blanks as well as the newline. The rest of the `[:space:]` class stays unpinned.
      - Its docstring says it pins the behavior M1's header documents, so a change that aligns M1 with the sweep updates the header and this case together (row 19).
    - A marker aged the window minus 100 seconds returns 0, which pins the window from its fresh side.
    - Each of these returns exactly 1 with empty stdout and empty stderr:
      - a marker aged the window plus 1 second;
      - empty contents;
      - non-numeric contents;
      - negative contents;
      - `0`;
      - `00`;
      - a live PID with a leading zero (the `zero-padded-live-pid` case);
      - a missing file;
      - a call with no argument after `set -u`.
    - The `0`, `00` and `zero-padded-live-pid` cases pin both halves of row 19's grammar.
    - In every case where the file exists, it still exists afterwards with its mtime unchanged.
    - With neither `timeout` nor `gtimeout` on PATH, a fresh well-formed marker prints its PID, returns 0 and leaves stderr empty. This pins that M1 discards `_lib_capped`'s fallback note (`_lib.sh:137`) for `cat`, `tr` and `find`. The PATH comes from conftest's `_build_path_without_cap_binaries`.
    - The module docstring's function list gains M1.
  - `test_capture_session_id.py`, one subprocess case per hook branch. The cases share these rules:
    - The hook's PID is `os.getpid()`, as `test_valid_input_writes_lookup_file` pins (`:51`).
    - Every fixture but case 8's holds `"<pid>\n"` content.
    - A no-write assertion compares content, `st_mtime_ns`, `st_ctime_ns` and `st_ino` before and after the run.
    - Cases 1, 3 and 5 put their first marker in `.handoff-active.d` and a second fresh `_dead_pid()` marker in `.plan-review-active.d`, which sorts after it. Each of those cases asserts that the second marker is repointed as in case 2. That pins that the loop moves on past each skip and past a failed repoint, where a `break` or an early `exit 0` would stop it.
    1. A `SessionStart` `resume` payload, and a first marker aged the window plus 100 seconds, holding `_dead_pid()`: no write to it, and stderr is empty.
       - Beside it in `.handoff-active.d` sits a fresh `_dead_pid()` marker under a session id that extends the payload's, so a prefix glob would match it. It takes no write either.
       - That pins that the loop addresses only `<dir>/<session id>`.
    2. A `SessionStart` `resume` payload, and a fresh marker holding `_dead_pid()`: the content is exactly `f"{os.getpid()}\n"`, the mtime equals the pre-run stamp, the directory lists only the marker, and stderr is empty.
    3. As case 2, with the failing repoint on the first marker. The case is parametrized over `mktemp`, `touch`, `mv` and `printf-redirect`.
       - Each variant shadows one tool through `helpers.real_binary_shim_env`, and its stub runs `$REAL` on every call not naming the first marker's directory.
       - On a call naming it, the `mktemp`, `touch` and `mv` stubs write a line to stderr and exit 1.
       - The `printf-redirect` variant's `mktemp` stub instead prints a temp path inside a missing directory and exits 0, so `printf`'s redirect cannot open it.
       - Each asserts exit 0, the first marker's content and `st_mtime_ns` unchanged, and a listing of only the marker in its directory.
       - Each asserts stderr equals exactly M4's diagnostic line for the first marker. Neither a stub's own line nor bash's redirect error may reach it.
       - No variant shadows `printf`, for the reason M4 gives.
    4. `test_non_resume_payload_leaves_fresh_marker_untouched`: a fresh marker holding `_dead_pid()`. The case is parametrized over eight payloads, and each yields no write and empty stderr.
       - The payloads:
         - `subagent-start`: a `SubagentStart` with no `source`;
         - `no-event-name`: no `hook_event_name` at all;
         - `resume-source-without-event-name`: `source` `resume` with no `hook_event_name`;
         - `compact`: a `SessionStart` with `source` `compact`;
         - `session-start-without-source`: a `SessionStart` with no `source`;
         - `subagent-start-with-resume-source`: a `SubagentStart` with `source` `resume`;
         - `startup`: a `SessionStart` with `source` `startup`;
         - `clear`: a `SessionStart` with `source` `clear`.
       - A subagent spawn is where the revival was first reported.
       - The `resume-source-without-event-name` variant pins M3's allow-list on the event name: a check that skips only `SubagentStart`, in place of the jq's `SessionStart` conjunct, fails it.
       - The `no-event-name` variant carries no `source`, so it cannot pin that allow-list. It pins only that a payload with neither field writes nothing.
       - The `compact`, `session-start-without-source`, `startup` and `clear` variants pin that the gate is the `resume` source, not the event name (row 24).
       - The `subagent-start-with-resume-source` variant pins the jq's `hook_event_name` conjunct.
    5. `test_resume_leaves_fresh_marker_holding_live_pid_untouched`: a `SessionStart` `resume` payload, and a fresh first marker holding a live PID tied to the payload's session id: no write to it, and stderr is empty. This pins row 16's live-owner skip. The case is parametrized over the owner, and its docstring covers both variants without stating a headless child's `SessionStart` source as fact (row 16):
       - `second-process`: the marker holds the hooks tree's `live_pid` fixture PID, which `_seed_session` registers to the payload's session id.
       - `hook-own-pid`: the marker holds `os.getpid()`, and no `sessions/` entry is seeded. Only the hook's own lookup write ties that PID to the session, so this pins that the lookup write runs before the loop, as an in-process `/resume` needs (G1).
    6. `test_resume_repoints_fresh_marker_holding_live_pid_not_tied_to_the_session`: a `SessionStart` `resume` payload, and one fresh marker holding `live_pid`. The marker is repointed as in case 2. The case is parametrized over the `sessions/<live_pid>` entry `_seed_session` writes, and its docstring covers both variants:
       - `another-session`: the entry names another session id, as a `/clear` leaves it. This pins that row 16's skip ties the PID to the session rather than trusting liveness alone.
       - `stale-start-time`: the entry names the payload's own session id, with a `start_time` argument other than `live_pid`'s `ps -o lstart=` output, as a reused PID leaves it. `_lib_registered_live_sid` returns 1 for it. This pins that the tie checks the start time, and that the hook repoints a live PID it cannot tie rather than skipping it.
    7. `test_unwritable_lookup_path_emits_only_the_hook_diagnostic`: a payload with only a `session_id`, and `sessions/<hook PID>` pre-created as a directory, so the lookup write at `:106` cannot open it. The run exits 0, and stderr equals exactly that branch's one diagnostic line. This pins the redirect order M4's step 2 gives the lookup write.
    8. `test_resume_leaves_fresh_malformed_pid_marker_untouched`: a `SessionStart` `resume` payload, and one fresh marker whose content fails M1's grammar. The case is parametrized over `empty` (`""`) and `zero` (`"0\n"`). Each yields no write and empty stderr.
       - Case 1 reaches M1's skip only through the window. This case reaches it through the grammar, so a hook that drops M1's grammar or ignores M1's status fails it (row 8).
       - An empty marker is what `marker.sh activate`'s truncating `printf >` leaves before its write, which the predicate's race comment on `origin/main` names, so a resume on the same session id can meet one.
    9. `test_resume_behind_shim_repoints_fresh_marker_to_claude_pid_not_shim_pid`: case 2's repoint, run behind the `sh -c '"<hook>"; true'` wrapper that `test_claude_pid_env_takes_precedence_over_ppid` uses, with `CLAUDE_PID` set to `os.getpid()`. A `SessionStart` `resume` payload and a fresh marker holding `_dead_pid()` leave the marker holding `f"{os.getpid()}\n"`, not the wrapper's PID, with its mtime kept and stderr empty.
       - Every other case runs the hook directly, so its `$PPID`, `$CLAUDE_PID` and `os.getpid()` are equal. Only behind a wrapper do they differ, as they do when a shim runs the hook (row 8).
       - The wrapper's PID exits with the hook, so a marker holding it would be evicted at the next gate check.
       - It asserts no exit status, because the wrapper exits with `true`'s status whatever the hook returns.
  - Five existing `test_capture_session_id.py` tests change.
    - `test_claude_pid_env_takes_precedence_over_ppid` drops its `returncode == 0` assertion, which the same wrapper makes vacuous.
    - `test_live_non_ancestor_claude_pid_is_rejected` takes its live non-ancestor PID from the `live_pid` fixture, in place of its inline `sleep 30` child and `try`/`finally`. Both are a live child of pytest that is no ancestor of the hook, so the test's verdict is unchanged, and the fixture is the one M6's cases 5 and 6 use.
    - The traversal canary test (`test_traversal_session_id_does_not_overwrite_active_marker_canary`) sends a `SessionStart` `resume` payload and plants a fresh canary holding `_dead_pid()`. Without `_lib_valid_session_id_component`, the repoint would replace the canary, so the canary still pins that check.
    - `test_empty_session_id_writes_nothing_with_stderr_diagnostic` gains a `session-start` variant that sends `hook_event_name` `SessionStart` and `source` `resume`. It pins M3's last-tab split: an empty id must not take the source's place.
    - `test_clear_leaves_predecessor_active_markers_under_the_old_id` writes its two old-id markers through the shared builder, holding `_active_bypass_marker_content(_dead_pid())` in place of the `"1\n"` sentinel. Its docstring states only the no-carry-over property. It gives the markers' PID no role and makes no claim about which PIDs the hook repoints, because a `clear` payload never reaches the loop (row 24).
  - `test_marker_script.py` takes activate's bytes from `_active_bypass_marker_content` (row 15), and its marker-writing steps from `_write_active_bypass_marker_file`. Moving those steps is also `plan-architect`'s addition under row 15's scope, not part of the engineer's answer.
    - `_status_line` writes its marker through the builder, passing its `age_seconds` through.
      - An age of 0 is an age, not "no age": the builder stamps it, floored to the whole second, where `_status_line` set no stamp.
      - An all-digit marker's content is its PID text passed verbatim to `_active_bypass_marker_content`. Other content is written raw, with no trailing newline.
      - The builder's floored stamp moves no status verdict at the ages this class uses: 0, 600, 3300 and 3700 seconds.
    - `test_probe_alive_keeps_a_dead_pid_marker_and_prints_live_without_touching_it`'s marker assertion compares against `_active_bypass_marker_content`.
    - `test_malformed_pid_marker_skips_the_probe_and_is_evicted` gains two cases, each keeping its probe-skipped, evicted and `stale` assertions:
      - `0`, whose status verdict row 19 moves from live to stale;
      - `_dead_pid()` with a leading zero, built inside the test. A `^[0-9]+$` pre-check in place of M1 would hand that PID to the probe, so this case pins that status's pre-check takes M1's grammar.
    - `test_activate_creates_active_marker_with_pid` and `test_activate_ready_for_review_writes_pid` assert `read_text() == _active_bypass_marker_content(os.getpid())`. Both call `_seed_session` with its default PID, `os.getpid()`, so the same expected bytes hold for both. These two assertions tie the helper to activate's real output.
    - The deactivate fixtures in `test_deactivate_exits_nonzero_when_the_marker_cannot_be_removed`, `test_deactivate_plan_review_exits_zero_when_only_a_best_effort_cleanup_fails` and `test_deactivate_exits_zero_and_removes_the_marker_when_only_an_artifact_directory_is_unwritable` write their marker through the builder, holding `_active_bypass_marker_content(os.getpid())`, with no age. The first takes `active_dir` from `marker.parent`, because it later `chmod`s that directory.
    - These sites' assertions depend on the content and age they pass, not on how the file is written. `claude/.claude/CLAUDE.md`'s "Single source of truth" bullet puts "a second test file's copy of ... setup steps whose details its assertions do not depend on" outside its exceptions.
    - `origin/main`'s `from ._lib_sh_helpers import ACTIVE_BYPASS_MARKER_IDLE_MINUTES, write_dead_pid_active_bypass_marker` line gains both helpers. The `from .conftest import` line below it is unchanged.
  - In `test_lib_markers.py`, `origin/main`'s `from ._lib_sh_helpers import (...)` block gains `_active_bypass_marker_content` and `_write_active_bypass_marker_file`. `_build_path_without_cap_binaries` and `_dead_pid` go in a `from .conftest import (...)` block below it. The module docstring keeps `origin/main`'s function list and adds M1.
  - `origin/main`'s predicate tests in `test_lib_markers.py` and status tests (`TestMarkerScriptStatusActiveBypassProbe`) are M2's regression suite.
    - Their verdict assertions stay as `origin/main` wrote them: the predicate's eviction cases compare against `_EVICTED_STATUS`, read from `_LIB_ACTIVE_BYPASS_MARKER_EVICTED_STATUS`, and status prints `stale` only on that status.
    - `_status_line`'s marker-writing steps move to the shared helpers.
    - The predicate's orphan-eviction matrix (`test_active_bypass_marker_live_evicts_orphan`) gains a `0` case, which row 19 turns from a live verdict into an eviction. It asserts `_EVICTED_STATUS`, as the matrix's other cases do.
    - The status cases M6 adds assert `stale`, which `origin/main`'s status prints only on the evicted status.

  anchors: row3, row8, row15, row16, row19, row20, row24, row25, row30
- **M7.** `CHANGELOG.md` gains one entry, placed first under `[Unreleased]`'s `### Fixed` heading (`CHANGELOG.md:1105`), directly above the entry now at `:1107`. It takes that entry's shape (`:1107-1112`): a bold one-sentence headline, `**Cause:**` and `**Behavior:**` lines, and a closing "The change is live on `git pull`."
  - The headline: an interrupted skill's gate bypass now ends after 60 idle minutes instead of reviving on the next subagent spawn.
  - **Cause:** `capture-session-id.sh` wrote the current Claude Code process into every one of the session's bypass markers at each session start and subagent start, which gave an expired marker a live owner and a fresh 60-minute window.
  - **Behavior**, one fact per sentence. The `**Behavior:**` line carries the first four facts, and each later group is its own bullet before the closing sentence:
    - An idle-expired bypass stays expired.
    - A resumed session takes over its markers that are still inside the window.
    - A resume keeps each marker's idle clock, so a resume late in the window keeps only what is left of it.
    - A session resumed after the window must re-run the skill to get its bypass back.
    - Only the checks of the four gates that grant a bypass, and for `/handoff` the context-cap nudge, extend a bypass's idle clock. `require-architect-consult.sh` never does. A subagent spawn or a compaction no longer does.
    - For `/plan-review`, an in-repo write outside the plan files and `agent-reviews/`, while a plan is outstanding, extends the clock. For the memory skill, a `MEMORY.md` write or creating a new topic file does. For `/respond-pr` and `/ready-for-review`, every Bash call does.
    - A memory-skill run that goes 60 minutes without a `MEMORY.md` write or a new topic file loses its bypass.
    - A `/plan-review` run's own plan and findings writes do not extend the clock.
    - Its bypass can therefore lapse 60 minutes after activation, while its reviewers are still running.
    - After a memory-skill lapse, the skill's next gated write is denied until the skill runs again.
    - After a `/plan-review` lapse, only an in-repo write outside the plan files and `agent-reviews/` is denied.
    - After a `/plan-review` lapse, that run's later subagent spawns are no longer held for a recent ROUTING.md read.
    - Once a `/plan-review` bypass lapses, that run's later reviewer dispatches stop being exempt from round counting.
    - A reviewer dispatch at a reviewed state not yet recorded counts as a `/code-review` round, up to the consult threshold.
    - Once at the threshold, a reviewer dispatch can be denied mid-review until a `plan-architect` consult runs.
  - The memory skill's writes match `require-memory-skill.sh`'s two gated write classes (`:109-121`).
  - The `/plan-review` writes match `require-plan-review.sh`'s exits before its refresh, for `agent-reviews/` and plan-file targets and when no plan is outstanding (`docs/hooks.md:605`).
  - The entry says "a resumed session" and names no entry point, because G3 leaves unverified which entry points fire `resume` beyond the `--resume`/`--continue` that `docs/hooks.md:259` names.
  - It names no private project and cites no count or measurement.

  anchors: row5, row24, row25, row27
- **M8.** Three comments outside the files above describe the code this change moves, and each is corrected in place (row 31). Each edited comment names a function or the step itself, such as the PID grammar or the idle window, and never this plan's labels (CLAUDE.md §Durable text).
  - `claude/.claude/scripts/tests/test_post_crash_sessions.py`'s `_write_lookup_file` docstring (`:100`) names `capture-session-id.sh`'s lookup write in place of the line number `:106` it cites now, because M3's added lines shift that write. The edit keeps the docstring's line count, so that file's exact ceiling stays as it is (row 12).
  - `claude/.claude/hooks/nudge-handoff-near-context-cap.sh`'s enumeration comment (`:665-668`) adds the PID grammar check and the capped idle-window `find` to the probe steps it lists for `_lib_active_bypass_marker_live`. It drops its "10-15 uncapped subprocess spawns" figure rather than re-derive it, because those steps add spawns per marker (row 3). The `# shellcheck disable=SC2016` line below the comment stays where it is.
  - `claude/.claude/hooks/activate-handoff-bypass.sh`'s comment (`:87-88`) adds a zero or zero-padded PID to the markers `_lib_active_bypass_marker_live` evicts (row 19).
  - Verification step 9 checks that the edits are comment-only.

  anchors: row3, row12, row19, row31

**Rows:**
1. The loop rewrites `<dir>/$SESSION_ID` with `$CLAUDE_PID` whenever the file exists. It has no grammar check, no freshness check and no same-PID check, and `printf >` resets the mtime. [verified: `capture-session-id.sh:116-122`]
2. The predicate and `_status_report_active_bypass` each carry the PID read, the `^[0-9]+$` grammar and a `find -mmin` window check, and both docstrings say they must change together. On `origin/main` both window checks read `_LIB_ACTIVE_BYPASS_MARKER_IDLE_MINUTES`, which #1689 added. No other shell file under `claude/.claude` applies a `-mmin` window to an active-bypass marker. [verified: the merge base's `_lib.sh:3466-3467`, `:3497-3503` and `marker.sh:333-334`, `:348-350`; the predicate and `_status_report_active_bypass` on `origin/main`, read in this worktree's upstream side of the merge; a grep for `mmin` over `claude/.claude/**/*.sh`, whose other hits are `require-routing-read.sh:67` and `marker.sh`'s pending-read check, both on other markers]
3. Reordering the checks to grammar, then window, then `kill -0` changes no verdict and no eviction, because all three are side-effect-free reads joined by `&&`. Row 19's grammar, not the order, moves the one verdict that changes.
   - Cost in the predicate: every gate check that finds a marker forks one more subshell for M1's `$(...)` capture, and a dead-PID marker pays one capped `find` before its eviction.
   - Cost in `marker.sh status`: the pre-check and the predicate each call M1, so every well-formed marker pays two capped `find` calls where it paid one. The cost per failure mode:
     - A hung `find` costs `_lib_capped`'s cap (5 seconds plus its 2-second grace) twice per well-formed marker, where it cost it once.
     - A hung `cat` costs that cap twice, as it does today.
     - A stalled mount has no bound, as today, because the uncapped `[ -f ]` in status and in the predicate stalls first (the predicate's docstring on `origin/main`).
   - Cost in `nudge-handoff-near-context-cap.sh`: its enumeration runs the predicate on each marker inside one `_lib_capped_for 2` call (`:677`). M1 adds a forked subshell per marker, and a dead-PID marker also pays a capped `find`. A cap hit there empties `LIVE_SKILL_LABELS`, and with it the handoff marker's suppression of the hard block. The added cost is a few process spawns inside that existing 2-second budget.
   - Cost in the hook. Reading `source` adds no `_lib_jq` call, because it rides the `session_id` read. The fire's other `jq` call, in `_lib_declines_untranslated_cursor_payload`, is unchanged. Only a `resume` fire reaches the loop, where each existing entry pays in tiers:
     - M1's capped probe, always;
     - a `kill -0`, only when the marker is fresh;
     - `_lib_registered_live_sid`'s `$(...)` subshell, only when that PID is live. Its capped `ps -o lstart=` runs only when `sessions/<pid>` is readable and holds both lines, because the function returns first otherwise.
   - The hook's cost per failure mode:
     - A `ps` that hangs on one PID costs `_lib_capped`'s cap, 5 seconds plus its 2-second grace, for every entry holding that PID, because the hook does not reuse the result across `.*-active.d` directories. After a `/clear`, every marker under the old id holds the same old PID. Each such entry is then repointed, which fails closed (row 16).
     - A fire meets at most five entries, one per directory in `marker.sh`'s `ACTIVE_BYPASS_DIRS` (`:50-52`), because `.review-pr-active.d` holds only suffixed entries (row 6). That hung `ps` therefore costs about 35 seconds in one fire, before M1's own capped probes.
     - Neither of the hook's registrations sets a `timeout` (`settings.json:137`, `:243`), so the harness's 600-second default bounds the fire (`docs/hooks.md:584`). A harness kill mid-loop leaves each remaining entry on its old PID, as before the resume, and at most one inert temp (row 6).
     - A `ps` that hangs on every PID never reaches the loop, because the hook's own uncapped `ps` at `:95` stalls first.
   - The capped-read timing tests still hold. A hung `cat` empties the PID and fails the grammar before any `find` runs (`test_active_bypass_marker_live_cat_hang_capped_withholds_bypass`). A hung `find` still withholds the bypass and returns the evicted status (`test_active_bypass_marker_live_find_hang_capped_withholds_bypass`).

   [verified: reads] [unverified: not run; Verification step 3 settles it]
4. The engineer delegated the choice of whether the resume rewrite keeps the marker's mtime. [engineer-verified: "Ask the architect"] The option descriptions shown with that question were the session's own proposal, and no row relies on them.
5. Decision under row 4: the rewrite keeps the mtime. [verified: `docs/hooks.md:602` and `:614`, and `_lib_active_bypass_marker_live_and_touch`'s header, list the only mtime refreshers: the four gate hooks' checks and `nudge-handoff-near-context-cap.sh`'s handoff label. Status reads never refresh.] Reasons:
   - A resume is not a gate check. A refreshing rewrite would make this hook an unlisted fifth refresher, which is the defect class this plan removes for `SubagentStart`.
   - The time between exit and resume is idle time for the interrupted skill.
   - With the mtime kept, the hook can never move the window. The race between M1's check and the rename then cannot revive an idle-expired marker (row 7).

   Cost: a resume late in the window keeps only the remainder. If no refreshing gate check runs before it lapses, the gate denies and the skill re-activates. That is the same fail-closed outcome as any idle expiry (`docs/hooks.md:598`, `:608`).
6. No reader sees the dot-prefixed temp. `marker-clear-stale.py` skips dotfiles. The predicate, status and the nudge enumeration address only `<dir>/<session id>`. A session id cannot start with `.`, so the temp cannot pose as a `.review-pr-active.d` `<session id>.<suffix>` sibling. [verified: `marker-clear-stale.py:160-165`; `_lib_review_pr_artifact_path` and `_lib_valid_session_id_component`; the marker paths the predicate and `_status_report_active_bypass` build; `nudge-handoff-near-context-cap.sh:677-693`]
   - Known bound: a hook killed between `mktemp` and `mv` orphans one temp, which the sweep never removes. It grants no bypass, because no reader addresses it.
7. M4 has five side effects.
   - The renamed marker takes `mktemp`'s 0600 mode instead of the umask-derived mode `marker.sh activate`'s `printf >` gives it. A reader running as another user would read an empty PID, which the predicate withholds and evicts, so the change fails closed.
   - A `marker.sh activate` that a second live process on the same session id runs between the stored-PID read and `mv` is replaced by the rename.
     - The entry then holds the hook's live PID. Its mtime is the activate's when the activate landed before `touch -r`. When the activate landed after, the mtime is the earlier one, which was in window when M1 read it.
     - Neither outcome revives an expired marker or moves the window past the activate's.
     - The activating process's bypass is then tied to the hook's process. Once that process exits, the next gate check evicts the marker and the skill re-activates, which fails closed. An earlier mtime that lapses first ends the bypass at the next gate check instead, which also fails closed.
     - An activate landing before the stored-PID read is seen by it. That activate resolved its session id from its own process's `sessions/<pid>` entry (`_walk_session` and `_resolve_session_and_pid`, `marker.sh:138-169`), so the entry ties the stored PID to this session id. Row 16's skip then leaves the marker alone, unless the tie's capped `ps` fails or times out. The hook then repoints it, which is row 16's fail-closed case.
   - A gate check's mtime refresh that a second live process on the same session id makes between `touch -r` and `mv` is lost, because the rename restores the mtime `touch -r` copied. The window then ends earlier, which fails closed.
   - A removal landing between `touch -r` and `mv` is undone by the rename, which recreates the entry with the new PID and the pre-removal mtime.
     - After an idle eviction, that mtime is already expired, so the marker stays expired.
     - After a dead-PID eviction, the marker gets the repoint it was due.
     - A `marker.sh deactivate` is the one removal whose undo keeps a bypass live that should have ended. It needs a deactivate on this session id during this hook's `resume` run, because no other event writes. The deactivate comes from a second live process on that id. At an in-process `/resume` (G1) it can instead come from this process's own leftover background work, which resolves the resumed id once the lookup write at `:106` has rewritten `sessions/<pid>`.
       - When the deactivating process holds the PID the hook read, the undo needs the hook's registry check to have failed to tie that PID, as on a failed `ps`. A live owner the registry ties to this session id is skipped (row 16), so no rename runs.
       - A live stored owner tied to another id, as after a `/clear`, runs `marker.sh deactivate` under that other id, so it removes a different entry. `_resolve_session_and_pid` reads that id from the process's `sessions/<pid>` entry. A dead stored owner cannot deactivate.
       - A second live process on this session id, or this process's own leftover background work, may instead activate after the stored-PID read and deactivate between `touch -r` and `mv`.
         - The rename then undoes that deactivate, though the hook never read the process's PID. The undo leaves the bypass live, in the fail-open direction.
         - Reaching it takes a whole skill run, from the activate to the deactivate, inside one hook run's spawn window.
         - No third kind of process can resolve this session id, because every `marker.sh` caller walks to an ancestor registered in `sessions/<pid>` (`_walk_session` and `_resolve_session_and_pid`).
     - A removal before `touch -r` makes `touch -r` fail, and nothing is written.
   - The writes stay uncapped, like the hook's own `mkdir -p` and `printf` (`capture-session-id.sh:101`, `:106`), which stall first on a hung filesystem.

   [verified: reads, `marker.sh`'s `activate` and `deactivate` arms and `_resolve_session_and_pid`]
8. The tests follow `shell-script-conventions.md`'s split: the input matrix sits in M1's direct tests, and the hook's subprocess tests keep one case per branch. [verified: `claude/.claude/rules/shell-script-conventions.md`, the "Extract pure bash" bullet]
   - M1's skip branch gets two hook cases, because its window and its grammar are separate reasons to skip: case 1 reaches the window and case 8 the grammar.
   - Case 9 repeats case 2's repoint branch behind a wrapper shell. Only there do the hook's `$PPID` and `$CLAUDE_PID` differ. So only there can a test tell which one the repoint writes.
   - A no-write assertion compares ctime and inode as well as content and mtime. ctime catches an in-place write or an mtime restore. The inode catches a rename that keeps both content and mtime.
9. `.claude/plans/cursor-adapter.md` describes the pre-fix rewrite at `:1551`, `:3803` and `:5521`. The first says a resume "also refreshes the file's mtime", so "the resumed session keeps the bypass if a gate checks within 60 minutes". `:3803` says the hook "rewrites active-bypass PIDs (`:85-112`)". None of them feeds a Cursor-side mechanism, because the adapter registers no such hook. [verified: grep of `cursor-adapter.md`]
   - That plan also cites `capture-session-id.sh` lines that this change shifts: `:1551`'s `:111-115` and `:111-122`, `:3803`'s `:85-112`, `:4000`'s `:74` and `:5521`'s `:111-122`.
10. The hook fix with its hook tests, the shared helper with its direct tests, the predicate and `marker.sh status` rewiring, and the `docs/hooks.md` updates stay in this plan's scope. [engineer-verified: "These all sound reasonable but I have some comments. One, why are we adding more to lib.sh rather than a different helper file? And also the docs updates seem way too granular"]

    anchors: root
11. M1 goes in `_lib.sh`, directly above the predicate, rather than in a helper file of its own.
    - `.claude/rules/bash-unit-test-seams.md` ranks "Extend an existing sibling lib whose domain already covers it" first. That lib is `_lib.sh`, which holds the predicate and its touch wrapper. No other `_`-prefixed lib under `claude/.claude/hooks/` or `claude/.claude/scripts/` references an active-bypass marker. The rule's second choice, `_lib.sh` "once two or more hooks need the helper", names it too.
    - All three callers already reach `_lib.sh`: the predicate is in it, `capture-session-id.sh:54` sources it, and so does `marker.sh:8`.
    - A file holding M1 alone would still have to be sourced by `_lib.sh`, because the predicate calls M1. Every hook would load the same code, and the active-bypass cluster would split across two files.
    - Moving the whole cluster (the predicate, its touch wrapper and M1) into its own file is a `_lib.sh` cluster move. `code-file-size-exceptions.toml:46` says "the gate for moving any cluster" is "recorded in #1117, which governs this file's shape and ceiling".
    - M1 adds little net length to `_lib.sh`. Its PID read, grammar, window and their comments move out of the predicate. M2 deletes the predicate's "must change together" note.

    [verified: the bash-unit-test-seams rule; a grep for `active\.d|active_bypass` over `claude/.claude/**/*.sh`, whose only `_`-prefixed hit is `_lib.sh`; `capture-session-id.sh:54`; `marker.sh:7-8`; `code-file-size-exceptions.toml:43-46`] [unverified: #1117's own text, which this session did not read]
12. `_lib.sh`, `marker.sh` and `test_marker_script.py` each have an exact-ceiling row in `code-file-size-exceptions.toml`. `test_code_file_size.py` fails when a file's count differs from its row, and CI counts the branch merged with `origin/main` (`code_file_size.py:54`).
    - M1 and M2 change `_lib.sh`'s count, and M2 changes `marker.sh`'s, so both rows' `ceiling` values change with them.
    - M6's `test_marker_script.py` edits change its count, so its row's `ceiling` follows it in whichever direction it moves. That row's verdict is "split pending" under issue 1530.
    - `select-tests.py` selects that test for any `.sh` change.
    - The three rows read 6271, 1213 and 7550 at `0898c725`, and 6313, 1209 and 7561 on `origin/main` after #1689.
    - This branch has merged `origin/main` at `08df1e02`. In this worktree the rows read 6338, 1206 and 7571, each equal to its file's count.
    - Each row's `ceiling` stays equal to its file's count on the tree merged with the latest `origin/main`, as Verification step 3 checks.
    - `test_lib_markers.py`, `test_capture_session_id.py`, `claude/.claude/hooks/tests/conftest.py` and `claude/.claude/hooks/tests/_lib_sh_helpers.py` have no row. In this worktree they hold 906, 678, 680 and 349 lines.
      - `test_lib_markers.py` sits 94 lines under the 1,000-line limit.
      - A count over 1,000 in any of the four needs a new toml row, which this plan does not provide for (`code_file_size.py:345`). The work then stops and reports the count.
    - `claude/.claude/scripts/tests/test_post_crash_sessions.py` has an exact-ceiling row, 4631, equal to its count in this worktree. M8 keeps its line count, and if the count moves anyway, its row's `ceiling` follows it as the three above do.
    - `claude/.claude/tests/helpers.py` has a row whose reason sends a helper used by one test tree to that tree's local module. The shared marker builder serves `claude/.claude/hooks/tests/`, so it goes in that tree's `_lib_sh_helpers.py`, beside the dead-PID helper that calls it (row 30). `helpers.py` is unchanged.

    [verified: `code-file-size-exceptions.toml:43-46`, `:160-164`, `:246-249`, `:488-491` at `0898c725`; this worktree's three rows (`code-file-size-exceptions.toml:44`, `:161`, `:247`) and every count above, by a whole-file `^` count grep; `origin/main`'s three ceilings, read in the toml's conflict hunks during the merge; `test_post_crash_sessions.py`'s row (`code-file-size-exceptions.toml:322-323`); `code_file_size.py:54`; `select-tests.py:203-209`, `:1142-1143`; `docs/design-decisions/code-file-line-limit.md`, "Exception ceilings are exact, in both directions"] [unverified: the merge base `08df1e02`, from staff-platform-engineer's round-9 review]
13. The engineer delegated to the architect the order of this fix versus Cursor adapter Phase 5a-2. [engineer-verified: "Ask the architect about order. It might be best for you to hand off the revival fix to a new session"]

    anchors: root
14. Decision under row 13: this PR merges before Cursor adapter Phase 5a-2, and 5a-2's `/plan-review` runs after this merge. This is `plan-architect`'s recommendation under row 13's delegation, not the engineer's choice. Reasons:
    - 5a-2's plan revision must restate this hook's resume behavior at `.claude/plans/cursor-adapter.md:1551`, `:3803` and `:5521` (row 9), so it should be revised against the merged fix.
    - Otherwise the two changes are independent, because the adapter registers no `capture-session-id.sh` hook (row 9).
    - Both may change the line counts of files whose ceilings are exact (row 12). Whichever PR merges second resolves `code-file-size-exceptions.toml` by its Conflict rule (`:19-24`), whose last step writes the ceilings the check prints.
    - #1689 merged to `origin/main` first and changed the same three ceiling rows, so this branch resolved those rows against it, by the same rule (row 12). As the session relayed it, #1689's author has no further predicate changes pending and agrees this PR lands first.

    [verified: row 9's grep; `docs/design-decisions/code-file-line-limit.md`, "Exception ceilings are exact, in both directions"; `code-file-size-exceptions.toml:19-24`; the toml's conflicted rows in this worktree] [unverified: #1689's author's agreement, as the session relayed it]
15. `claude/.claude/hooks/tests/test_marker_script.py` stays in this plan's scope and joins its Critical files. [engineer-verified: "Bring it in (Recommended)"]
    - The question and its option labels were the session's wording, and "(Recommended)" marked the session's recommendation.
    - The question followed a round-2 staff-sdet code-review finding: `marker.sh activate`'s `"<pid>\n"` bytes were spelled both in conftest's `_active_bypass_marker_content` and in `_status_line`, and no test tied either spelling to activate's output.
    - The question's "two small test edits" was the session's estimate. The `:5812` assertion and the three deactivate fixtures M6 also moves are `plan-architect`'s additions under this scope, not part of the engineer's answer.

    anchors: root
16. The repoint skips an entry whose stored PID `kill -0` finds alive and `_lib_registered_live_sid` ties to this session id. It repoints every other fresh entry.
    - A second live process on the same session id, such as a headless `claude -p --continue`, would fire a `resume` `SessionStart`. `docs/precompact-hook-behavior.md:235` records such a child, run by the agent through its Bash tool, appending to the live session's own transcript, but not the `source` its `SessionStart` carried. If it fires another source, its hook run writes nothing, and the owner keeps its marker.
    - Without the skip, that process would repoint the owner's marker to its own PID. Once it exited, the owner's next gate check would evict the marker, and the skill would lose its bypass mid-run.
    - Liveness alone does not show ownership. After a `/clear`, the old process lives on under a new session id, and the hook's lookup write at `:106` re-registers its `sessions/<pid>` entry to that id. A resume of the old id in another process must still take that id's markers. Under a liveness-only skip they would stay tied to the old process, and the resumed session's bypass would be evicted once that process exits.
    - `_lib_registered_live_sid` ties a PID only when `sessions/<pid>` names the session id and records the start time `ps -o lstart=` reports for the live process. Each of these is repointed:
      - a live PID registered to another session id, as after a `/clear`;
      - a reused PID, whose entry is missing or records another process's start time;
      - any PID whose `ps` fails or times out under `_lib_capped`.
    - A failed `ps` repoints because the check cannot tie the PID. If the stored owner is in fact live, the repoint is the outcome the skip exists to prevent. That outcome fails closed: the owner's bypass is evicted once this hook's process exits. The window does not move and no expired marker revives.
    - `kill -0` runs first, so a dead PID pays no `ps`. It is the predicate's own test, bash's builtin under the session's uid, so the hook skips only an entry the predicate also reads alive.
      - A root-owned PID 1 under a non-root session reads as not alive to both, so the hook repoints it.
      - A container's PID 1 running as the session's uid reads alive to both. The hook still repoints it unless a `sessions/1` entry ties it to this session id.
      - `docs/hooks.md:616` records that `kill -0` can fail on a process that exists. The hook repoints such an entry rather than leaving it for the predicate to evict.
    - At an in-process `/resume` (G1), a marker holding the hook's own PID meets the same tie, because the lookup write at `:106` has just registered that PID to this session id with its `ps -o lstart=` start time.
    - It narrows row 7's deactivate undo, for a stored owner the hook read, to a live owner on this session id that the check fails to tie, as on a failed `ps`. Only then does the hook repoint a live stored owner on this session id.

    [verified: reads, `_lib_registered_live_sid`'s header and body, which list a failed or timed-out `ps` among its return-1 cases; `test_clear_leaves_predecessor_active_markers_under_the_old_id`, which pins that a `/clear` rewrites `sessions/<pid>` to the new id] [unverified: the PID 1 readings, not run; the `source` a headless `claude -p --continue` child's `SessionStart` carries]
17. The live-owner skip (row 16) stays in this plan's scope. [engineer-verified: "Keep it (Recommended)"]
    - The question and its option labels were the session's wording, and "(Recommended)" marked the session's recommendation.
    - The question described the skip as one a round-2 code reviewer added after the plan's commit, so that a second process on the same session id never takes the marker from its owner.

    anchors: root
18. This plan goes ahead at its `Projected diff:` without a split. [engineer-verified: "I didn't mean to split"]
    - The engineer first selected the session's "Split now" option, then corrected it with the quoted text in their next message.
    - The question and its option labels were the session's wording. The question cited the session's estimate of about 495 changed lines against a 400-line threshold.
    - Review findings accepted after that answer raised the projection above 495 lines. Row 23 records the engineer's later answer, given against about 710 lines.

    anchors: root
19. M1's grammar is `^[1-9][0-9]*$`, not the `^[0-9]+$` the predicate and status carried (row 2).
    - PID 0 names the caller's process group, so `kill -0 0` always succeeds. Under `^[0-9]+$` a `0` marker would read alive and never evict.
    - `marker-clear-stale.py`'s `pid_alive` (`:68`) already requires `^[1-9][0-9]*$`, so the sweep and the predicate now apply the same digit grammar. A zero-padded PID fails both.
    - They normalize whitespace differently. M1 deletes all whitespace before its test, while the sweep's caller strips only the ends (`:244`).
      - Content with interior whitespace, such as `12 34`, therefore reads as PID 1234 to the gate, status and the hook, and as malformed to the sweep.
      - No shipped writer makes that shape: `marker.sh activate` writes `"<pid>\n"`.
      - Where the two disagree, the sweep evicts a marker the gate would keep, so the mismatch fails closed.
      - M1's `_lib.sh` header states this handling. An M1 direct test pins it for an interior space and tab (M6).
      - The pin holds the header to the code. It does not make the divergence from the sweep a behavior this plan wants kept, so a change that aligns the two updates the header and the test together.
      - This reverses this row's earlier decision to leave the handling unpinned, under code-review ledger row `ca1b4cd8f035`. That decision's concern, that a test would freeze the divergence, is answered by the bullet above.
    - The verdict moves only for those shapes: a `0` or zero-padded marker that the predicate kept is now evicted, which fails closed. `marker.sh activate` writes neither shape.
    - It fails closed for every caller of the predicate, because each one acts only on status 0, or splits the evicted status from the rest:
      - the four gate hooks, through `_lib_active_bypass_marker_live_and_touch`, which also key their eviction note on the evicted status;
      - `require-architect-consult.sh` and `log-reviewer-round.sh`, which release only on status 0;
      - `nudge-handoff-near-context-cap.sh`'s enumeration, which prints a label only on status 0;
      - `marker.sh status`, which reads 0 as live, the evicted status as stale, and any other status as absent.
    - `_lib_acquire_append_lock` keeps its own `^[0-9]+$` lock test, so its header no longer claims to share the predicate's check (M1).

    [verified: `marker-clear-stale.py:60-68`, `:244`; M1's grammar comment in `_lib.sh`; `_lib_acquire_append_lock`'s header; a grep for the predicate and its touch wrapper over `claude/.claude/**/*.sh`, and each caller's line, in this worktree's `origin/main` copies]
20. The three older inline no-cap-binary PATH builds, in `test_lib_gate_diff_base_fallbacks.py`, `test_nudge_memory_store_audit.py` and `test_restore_session_state_on_compact.py`, move onto conftest's `_build_path_without_cap_binaries` in a follow-up PR, not this one. [engineer-verified: "Follow-up PR (Recommended)"]
    - The question and its option labels were the session's wording, and "(Recommended)" marked the session's recommendation.
    - The question followed a round-3 code-review finding: conftest's docstring admits only fixtures that two or more test files use, and the builder has one consumer until those copies move.
    - The three file names come from the session's record of that decision, not from the engineer's answer.
21. Row 16's narrowed skip stays in this plan's scope: a live stored PID is skipped only when `_lib_registered_live_sid` ties it to this session id. [engineer-verified: "Keep narrowed skip"]
    - The engineer selected that label on a multi-select question in the session's wording.
22. M1's rewording of the `_lib_acquire_append_lock` header stays in this plan's scope. [engineer-verified: "Keep lock header fix"]
    - The engineer selected that label on the same question.

    anchors: root
23. This plan goes ahead at its `Projected diff:` without a split. [engineer-verified: "Proceed anyway"]
    - The engineer selected that label on a question in the session's wording, which read in part: "This plan projects about 710 changed lines (an estimate; threshold 400). Split into smaller PRs now, or proceed?"
    - The question also said "about 440 of them in test files". That figure was the session's, and it was wrong. The session's `git diff HEAD --numstat` gives 573 changed lines in test files, out of 707 outside the plan.
    - Findings accepted after that answer add about 15 changed test lines, for a projection of about 720.

    anchors: root
24. The repoint runs only on a `SessionStart` whose `source` is `resume`. [engineer-verified: "Narrow, Fable-amended (Recommended)"]
    - The engineer selected that label on a question in the session's wording, which asked how this PR should handle the hook repointing markers on compaction. "(Recommended)" marked the session's recommendation.
    - The option's description was the session's own proposal, not the engineer's words, and no row relies on it as the engineer's.
    - The question followed a round-5 CISO code-review finding: under a gate on any `SessionStart`, a compaction repointed a fresh marker holding another process's dead or untied PID to the compacting process.
    - The gate removes the compaction trigger, not the adoption at a resume (the behavior list's dead-PID entry).

    anchors: root
25. Row 24's label, read against its question, covers only narrowing the repoint so that a compaction no longer repoints. The `resume`-only gate and its no-write outcomes for a compaction, a missing `source` and a `SubagentStart` come from the option's description, which was the session's wording. [unverified: the description as the session relayed it to `plan-architect`; what "Fable-amended" names, which no source available to this plan glosses]
    - As relayed, the description proposed: gate on `source == "resume"`; delete the same-PID skip and case 2, in the plan's numbering then; add `"source": "resume"` to the empty-id test's `session-start` variant; add compact, no-source and `SubagentStart`-with-`resume` deny variants; and add the resume-adoption bound and a source-evidence given to the plan.
    - Case 5's `hook-own-pid` variant tests the registry tie for the hook's own PID, not the deleted same-PID skip.
    - The gate leaves two costs, each stated in the behavior list: adoption by any `resume` process on the session id (the dead-PID entry), and a failed repoint that no later event retries (the write-failure entry).
26. The projected diff is about 825 changed lines outside the plan files, about 115 lines past row 23's question, which named about 710. It is `plan-architect`'s sum of the three figures below. [unverified: an estimate; Verification step 3 measures the committed count]
    - The code-review round-8 staged tree, merged with `origin/main`, held 802 changed lines outside the plan files. This is a past reading, not rerun by `plan-architect`. [verified: `git diff --cached --numstat` outside `.claude/plans`, 679 added plus 123 deleted, as staff-platform-engineer ran it in that round and staff-sdet re-ran it in the next plan review]
    - Round 8's code edits add about 10 to 15 lines, by `plan-architect`'s and staff-sdet's estimates. Those edits are M3's comment, M2's docstring, M6's interior-space case and dropped assertion, and M7's split bullets.
    - Round 11's edits add about 11 lines, by `plan-architect`'s count:
      - eight for M5's four one-line edits, the `docs/hooks.md:169` and `:430` entries and the `docs/handoff-nudge.md:39` and `:209` bullets, each one removed and one added line;
      - two for case 4's eighth payload, one parameter line and one id line;
      - one for M7's added Behavior bullet.
      - M5's `:606` rewording replaces a line the diff already changes, so it adds none.
    - The engineer's quoted answers in rows 18 and 23 state no number, so the projection contradicts no quote. Whether those answers still stand at this projection is the engineer's call, and the PR description flags the gap.
    - This row's figures supersede row 23's later figures, 573, 707 and 720, which came before row 24's narrowing.
    - The PR description records the count measured after the commit (Verification step 3).
27. A `CHANGELOG.md` entry stays in this plan's scope. [engineer-verified: "Add the entry (Recommended)"]
    - The engineer selected that label on a question in the session's wording. The question gave the user-visible impact: an interrupted skill's gate bypass now ends after 60 idle minutes instead of reviving on the next subagent spawn, and a session resumed after that window hits a gate denial and must re-run the skill. "(Recommended)" marked the session's recommendation.
    - The label covers adding the entry. M7's Cause and Behavior wording is `plan-architect`'s, not the engineer's.

    anchors: root
28. The engineer delegated to the architect the question of whether the `resume`-only gate (row 24) stands as the plan states it. [engineer-verified: "Ask the architect"]
    - The session asked the question in its own wording, with the options "Confirm the gate (Recommended)", "Gate on any SessionStart" and "Drop the gate until verified". The engineer typed this answer in place of choosing one.

    anchors: root
29. Decision under row 28: the `resume`-only gate ships as rows 24 and 25 state it, with no fallback for a `SessionStart` that lacks `source`. This is `plan-architect`'s consult recommendation under row 28's delegation, not the engineer's choice. Reasons:
    - A fallback that also repoints on a `SessionStart` with no `source` would reopen the compaction adoption that row 24 removed, on any harness that omits `source` from every payload.
    - The likelier miss is a resume that sends a `source` other than `resume`. Only a deny-list of non-resume sources would cover it, and a deny-list fails open on any value it does not name.
    - Residual risk: an entry point that keeps the session id but sends another `source`, such as an SDK or headless resume, or a future Claude Code release. Such a resume loses continuity, leaks no bypass, and gets a denial that names the skill to re-run (G3). For `require-routing-read.sh` it instead ends the re-read demand with no denial (row 34).
    - Blocking rule: a miss at Verification step 8's `--continue` or `--resume` arm blocks the PR. A miss at its in-process `/resume` arm is recorded only.
      - The `--resume` arm follows `--continue`'s rule because `docs/hooks.md:259` names both flags as a genuine resume.

    [verified: a compaction fires a `SessionStart`, with `source` `compact` in the observed payload (`docs/precompact-hook-behavior.md:116`)] [unverified: each reason above, which is `plan-architect`'s inference from that fact, M3 and G3 rather than a read; the consult's own return, which the session relayed]
30. `claude/.claude/hooks/tests/_lib_sh_helpers.py` stays in this plan's scope. [engineer-verified: "Add the file (Recommended)"]
    - The engineer selected that label on a question in the session's wording: "Main's #1689 added a dead-PID marker builder in `_lib_sh_helpers.py` that overlaps the one this branch adds to `conftest.py`. To keep one builder, the plan would also edit `_lib_sh_helpers.py`, which is not in its Critical files. Add it, or keep two builders?" The option labels and their descriptions were the session's wording, and "(Recommended)" marked the session's recommendation.
    - The label covers adding the file. Moving both helpers into it and making the dead-PID helper a call to the builder (M6) are `plan-architect`'s design, not part of the engineer's answer.

    anchors: root
31. The three stale comment sites (`claude/.claude/scripts/tests/test_post_crash_sessions.py`, `claude/.claude/hooks/nudge-handoff-near-context-cap.sh`, `claude/.claude/hooks/activate-handoff-bypass.sh`) stay in this plan's scope. [engineer-verified: "Fix them in this PR (Recommended)"]
    - The engineer selected that label on a question in the session's wording: "This change makes three comments or docstrings in files outside the plan's Critical files stale: `test_post_crash_sessions.py:100` (cites a `capture-session-id.sh` line number that moved), `nudge-handoff-near-context-cap.sh:665-668` (describes the marker probe without the new window and grammar steps) and `activate-handoff-bypass.sh:87-88` (its eviction list omits zero-padded PIDs). Fix them in this PR, or defer them?"
    - The option labels and their descriptions were the session's wording, and "(Recommended)" marked the session's recommendation.
    - The label covers fixing the three sites. M8's wording for each fix is `plan-architect`'s, not part of the engineer's answer.

    anchors: root
32. If the `docs/handoff-nudge.md` fix is the only fix, it is deferred. Otherwise the file joins this plan's Critical files and is fixed here. [engineer-verified: "If this is the only fix then defer otherwise add and fix"]
    - The session relays the question as this excerpt: "Product R1 ... docs/handoff-nudge.md:39 now overstates the /handoff bypass ... That file is outside the plan's Critical files ... Should this PR fix that one line?"
    - Its options were "Add the file, fix one line (Recommended)" and "Defer to the follow-up". The question and labels were the session's wording, and "(Recommended)" marked the session's recommendation.
    - The answer is neither label. Row 33 records how it was read.

    anchors: root
33. Decision under row 32: `docs/handoff-nudge.md` joins this plan's Critical files, and M5 fixes it. This is the dispatching session's reading of row 32's conditional answer, not the engineer's choice.
    - Round 11's review carries other fixes, which trip the answer's "otherwise" branch: M5's `docs/hooks.md:169` sentence, and case 4's eighth payload (row 26).
    - `plan-architect` notes that the other reading of "the only fix", as the only reason to revise the plan, reaches the same branch, because those fixes revise the plan too.
    - M5's `:209` fix is `plan-architect`'s addition under this scope, not part of the engineer's answer. Once `:39` names the idle window, `:209`'s claim that only PID liveness bounds the marker contradicts it.
    - M5's wording for both lines is `plan-architect`'s.

    [verified: M5 and M6's case 4 in this plan] [unverified: whether the engineer knew of those fixes when answering]
34. This PR accepts the routing-gate fail-open that a `/plan-review` lapse opens, with no tracking issue. [engineer-verified: "Accept, no tracking issue (Recommended)"]
    - The engineer selected that label on a question in the session's wording, which the session relays as: "whether to accept the routing-gate fail-open (after a /plan-review marker lapses, require-routing-read.sh stops demanding the ROUTING.md re-read with no denial) on the architect's terms: the plan states a second path (a resume with no `resume` source also leaves the gate open), a shipped doc says the demand stops after a lapse, and the PR body gives an interim recovery."
    - "(Recommended)" marked the session's recommendation.
    - Where each term lands is `plan-architect`'s mapping, not part of the engineer's answer:
      - the second path: the behavior list's lapse entry, G3 and row 29;
      - the shipped doc: M7's Behavior bullet on a lapsed run's later subagent spawns;
      - the interim recovery: Out of scope's follow-up bullet, which the PR description names.

    anchors: root

## Critical files

- `claude/.claude/hooks/_lib.sh`: M1, the predicate half of M2 with its docstring's PID grammar, and `_lib_acquire_append_lock`'s header line (row 19). Reuse `_lib_capped`.
- `claude/.claude/scripts/marker.sh`: the `_status_report_active_bypass` half of M2, and its Known bound comment.
- `claude/.claude/hooks/capture-session-id.sh`: M3, M4, the loop comment, and the lookup write's redirect order at `:106`. Reuse M1, `_lib_jq`, `_lib_registered_live_sid`, and the existing `_lib_valid_session_id_component` check at `:68`.
- `claude/.claude/hooks/tests/_lib_sh_helpers.py`: `_active_bypass_marker_content` and the shared marker builder, `_write_active_bypass_marker_file`, and `write_dead_pid_active_bypass_marker` as a one-line call to the builder (M6, row 30).
- `claude/.claude/hooks/tests/conftest.py`: `_build_path_without_cap_binaries`, beside `_seed_session` and `_dead_pid`. It reuses `helpers.build_path_without` (`claude/.claude/tests/helpers.py:3096`).
- `claude/.claude/hooks/tests/test_lib_markers.py`: M1's direct tests, its interior-space case included, and the predicate's `0` orphan case. `_write_active_bypass_marker` becomes a thin call to the shared builder. Reuse:
  - `_lib_sh_helpers`'s `_run_lib_call`, `_LIB_SH` and `ACTIVE_BYPASS_MARKER_IDLE_MINUTES`;
  - the module's `_MARKER_DIR_NAME` and `_EVICTED_STATUS`;
  - `_build_path_without_cap_binaries`, for the no-`timeout` case.
- `claude/.claude/hooks/tests/test_capture_session_id.py`: the changes below, reusing the helpers after them.
  - Changes:
    - the nine hook cases, with case 1's other-session marker, case 5's `hook-own-pid` variant and case 9's wrapper shell, which reuses `test_claude_pid_env_takes_precedence_over_ppid`'s `sh -c` shape;
    - the traversal canary's `SessionStart` payload;
    - the empty-id test's `session-start` variant;
    - the `/clear` test's dead-PID markers and docstring;
    - `test_live_non_ancestor_claude_pid_is_rejected`'s move onto `live_pid`;
    - no exit-status assertion in case 9, and the vacuous one dropped from `test_claude_pid_env_takes_precedence_over_ppid`.
  - Reuse:
    - `_run_capturing_stderr`;
    - the shared builder and `_active_bypass_marker_content`, from `_lib_sh_helpers.py`;
    - `helpers.real_binary_shim_env` (`claude/.claude/tests/helpers.py:3546`), for case 3's stubs;
    - the `live_pid` fixture, for cases 5 and 6 and `test_live_non_ancestor_claude_pid_is_rejected`;
    - `_lib_sh_helpers.ACTIVE_BYPASS_MARKER_IDLE_MINUTES`, for the fresh and expired age constants;
    - `_seed_session`, for cases 5 and 6, with its `start_time` argument for case 6's `stale-start-time` variant;
    - `_dead_pid`, imported as `from .conftest import _dead_pid`, as `test_log_reviewer_round.py` does.
- `claude/.claude/hooks/tests/test_marker_script.py`: M6's activate, status and deactivate edits, and two malformed-PID status cases.
  - The edits take activate's bytes from `_lib_sh_helpers.py`'s `_active_bypass_marker_content` (row 15).
  - The edits write markers through `_lib_sh_helpers.py`'s `_write_active_bypass_marker_file`.
  - The two status cases reuse the file's existing `_dead_pid` import from conftest.
- `docs/hooks.md`: M5, the `require-routing-read.sh` entry (`:169`), the `log-routing-read.sh` entry (`:430`) and the memory-skill refresh sentence (`:606`). The `capture-session-id.sh` entry's clause (`:202`) is already committed at HEAD.
- `docs/handoff-nudge.md`: M5, the `/handoff` active-bypass marker bullet (`:39`) and the Known limitations bullet on that marker (`:209`) gain the marker's 60-minute idle expiry (rows 32 and 33).
- `CHANGELOG.md`: M7, one `### Fixed` entry under `[Unreleased]` (row 27).
- `claude/.claude/scripts/tests/test_post_crash_sessions.py`: M8, `_write_lookup_file`'s docstring names the hook's lookup-write format by name, not by line number (row 31).
- `claude/.claude/hooks/nudge-handoff-near-context-cap.sh`: M8, the enumeration comment adds M1's window and grammar steps to its probe description and drops its spawn-count figure (row 31).
- `claude/.claude/hooks/activate-handoff-bypass.sh`: M8, the comment's eviction list names zero and zero-padded PIDs (row 31).
- `code-file-size-exceptions.toml`: the `ceiling` of the `_lib.sh`, `marker.sh` and `test_marker_script.py` rows, set to each file's new line count, and of `test_post_crash_sessions.py`'s row only if M8 moves its count (row 12).

Dispatch split: one `code-writer` dispatch covers all fifteen files. The hook consumes M1's contract. Every file also shares the same idle-window background, which a split would have to restate in each dispatch.

Projected diff: ~825 lines, outside this plan file (row 26).

## Verification

1. Red run against the old hook, in a throwaway worktree at this branch's merge base with `origin/main`:
   - Put this branch's `test_capture_session_id.py`, `conftest.py` and `_lib_sh_helpers.py` in place there, and run `scripts/venv-run.sh pytest claude/.claude/hooks/tests/test_capture_session_id.py`.
   - Confirm that each hook case fails against the old loop:
     - on content: cases 1, 3, 4 and 8, and case 5's `second-process` variant;
     - on mtime: cases 2, 6 and 9, and case 5's `hook-own-pid` variant;
     - on stderr: case 7.
   - Record the result in the PR description, then remove the throwaway worktree.
   - In this branch's worktree, every case passes. CI's `ubuntu-24.04` run (`.github/workflows/tests.yml:28`) settles G2's GNU half.
2. Run the same file on macOS with coreutils' `libexec/gnubin` directory left out of `PATH`, so `touch`, `mv` and `mktemp` resolve to the stock tools under `/usr/bin` or `/bin` while `bash` still resolves to Homebrew's.
   - Do not put `/bin` or `/usr/bin` ahead of Homebrew's bin directory. The hook's `#!/usr/bin/env bash` would then run `/bin/bash` 3.2, which fails `_config.sh:40`'s floor check, so cases 1, 2 and 3 would fail for a reason unrelated to G2.
   - Record `command -v bash touch mv mktemp`, the `bash --version` line showing it clears the floor, and the result in the PR description.
   - `README.md:123`'s macOS setup puts gnubin first on `PATH`, so only such a run settles G2's BSD half. Without it, G2 stays unverified for BSD.
3. On the tree merged with `origin/main`, `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py` passes, with `test_code_file_size.py` among the tests it selects (row 12). CI counts lines on that merged tree (`claude/.claude/tests/code_file_size.py:53-56`).
   - Run it again after a final `git fetch` and merge of `origin/main`, directly before the `/ready-for-review` push, and again whenever `origin/main` moves after that. CI counts against `origin/main`'s tip at run time, and this branch changes the counts of three exact-ceiling files.
   - Record in the PR description the ceilings and the changed-line count measured on that last run, since row 12's and row 26's figures are this worktree's, not the final tree's.
4. `scripts/list-shell-files.sh | xargs -0 scripts/venv-run.sh shellcheck` and `scripts/venv-run.sh ruff check claude/.claude/hooks/tests/` are clean.
5. Four greps confirm that the window and the grammar each have one home. Any match beyond the ones each names fails the step.
   - `grep -nE -e '-mmin[^|]*-[0-9]' claude/.claude/hooks/_lib.sh claude/.claude/scripts/marker.sh claude/.claude/hooks/capture-session-id.sh` matches only `marker.sh`'s pending-read check, whose `-mmin -5` is a different marker's window. Another match spells a minute count outside `_LIB_ACTIVE_BYPASS_MARKER_IDLE_MINUTES`.
   - `grep -nE -e '=~|-mmin' claude/.claude/hooks/capture-session-id.sh` matches nothing, so the hook keeps no grammar or window of its own and takes both from M1.
   - `sed -n '/^# _lib_active_bypass_marker_stored_pid_in_window/,/^}/p' claude/.claude/hooks/_lib.sh | grep -nE '(^|[^0-9])60([^0-9]|$)'` matches nothing, so M1's docstring and comments name the window by the constant.
   - `grep -nF 'stored_pid" =~' claude/.claude/hooks/_lib.sh claude/.claude/scripts/marker.sh` matches only M1's `^[1-9][0-9]*$` test and `_lib_acquire_append_lock`'s `^[0-9]+$` lock test (row 19).
6. Confirm that each assertion below fails under its temporary mutation, reverted before staging. Step 1's red run shows only that each hook case fails against the old hook's ungated rewrite. It cannot show that an assertion catches the near-miss each mutation below makes, so this step runs them.
   - Replacing the `continue` on the hook's live-owner skip with `break` fails case 5 on its second marker. On the M1 skip, it fails case 1 the same way.
   - Moving the loop above the lookup write fails case 5's `hook-own-pid` variant on its first marker's ctime or inode.
   - Repointing every entry that the glob `"$_active_dir/$SESSION_ID"*` matches, in place of the one entry path, fails case 1 on the other session id's marker.
   - Replacing the M1 call in `_status_report_active_bypass`'s pre-check with a read that accepts `^[0-9]+$` fails the zero-padded `_dead_pid()` status case on the probe sentinel.
   - Adding a `break` after the repoint diagnostic fails case 3 on its second marker.
   - Deleting the cleanup arm's `rm -f -- "$_temp"` fails case 3's `touch` and `mv` variants on the directory listing.
   - Deleting the `_lib_registered_live_sid` comparison from the live-owner skip fails both variants of case 6 on content.
   - Skipping the entry when `_lib_registered_live_sid` returns 1 fails case 6's `stale-start-time` variant on content.
   - Moving the `2>/dev/null` after `> "$_temp"` on the repoint's `printf` fails case 3's `printf-redirect` variant on stderr. The same move on the lookup write at `:106` fails case 7 on stderr.
   - Splitting M3's `@tsv` fields with `IFS=$'\t' read -r`, which drops an empty leading field, fails the empty-id test's `session-start` variant on its lookup-file listing.
   - Gating the loop on any `SessionStart` rather than on the `resume` source fails case 4's `compact`, `session-start-without-source`, `startup` and `clear` variants on content.
   - Writing `$PPID` in place of the resolved `$CLAUDE_PID` at the repoint's `printf` fails case 9 on content.
   - Dropping the jq's `hook_event_name == "SessionStart"` conjunct fails case 4's `subagent-start-with-resume-source` variant on content.
   - Replacing that conjunct with `hook_event_name != "SubagentStart"` fails case 4's `resume-source-without-event-name` variant on content.
   - Deleting the `_lib_valid_session_id_component` check fails the traversal canary test on the canary's state.
   - Removing the `2>/dev/null` on any one of M1's `cat`, `tr` and `find` legs fails the no-`timeout` test on stderr. Run this mutation once per leg.
   - Replacing the hook's M1 call with a raw read of the PID and a window-only `find -mmin` check fails every variant of case 8 on content.
   - Loosening M1's grammar to `^0*[1-9][0-9]*$` fails the `zero-padded-live-pid` case.
   - Narrowing M1's `tr -d '[:space:]'` to `tr -d '\n'` fails M1's interior-space case, and so does narrowing it to `tr -d ' \n'`.
7. After the commit, `git diff origin/main...HEAD -- CHANGELOG.md` shows M7's entry. Check two things by hand, because no test or CI job reads `CHANGELOG.md` (`select-tests.py:793`; `.github/workflows/tests.yml:83`):
   - The diff is one add-only hunk with zero deletions, and its added lines sit directly under the `### Fixed` heading, above the entry that was first there.
   - A reader check of the entry against M7: its headline, `**Cause:**` and `**Behavior:**` lines and closing sentence, its plain terms, and no private project, count or measurement.
8. Resume smoke test, run by the engineer because it needs interactive `claude` sessions. It is the only check that a real resume's payload carries `source` `resume` (G3).
   - In the PR description, record only each arm's observed `source` value and its pass or fail, never a log row or a session id.
   - In a scratch directory, start a session and have it run `~/.claude/scripts/marker.sh activate plan-review`. With no plan outstanding there, no write refreshes that marker. Note the activate time, and the content and mtime of `<config-dir>/.plan-review-active.d/<session id>`. Read the mtime with `stat -c %Y` where `stat` is GNU coreutils' (as under `README.md:123`'s gnubin-first `PATH`), or `stat -f %m` where it is BSD's.
   - Run three arms in that directory, exiting the previous session before each, all within 60 minutes of the activate. The resume keeps the mtime (row 5), so a correct build reads an arm run after that window as `stale`. If the window lapses before an arm, re-activate and restart all three arms.
     - `claude --continue`;
     - `claude --resume <session id>`;
     - a new session's in-process `/resume` of the same session.
   - After each arm, read the newest `<config-dir>/.session-config-keys-log.jsonl` row for the session id. `record-session-config-keys.sh` logs each `SessionStart`'s `source` there (`settings.json:208-212`; `docs/session-config-keys-log.md:14`).
     - No row logged under that id at the resume means the resume changed the id (G1).
     - A row whose `source` is not `resume` means G3 failed for that arm.
   - After each arm, also confirm that `marker.sh status` reads the marker live, that it holds the resumed process's PID (a Bash call's `$PPID`), and that its mtime is unchanged.
   - A miss at the `--continue` or `--resume` arm blocks the PR (row 29): stop and report it, because the Context's second intended outcome then fails. A miss at the `/resume` arm is recorded only, because it costs resume continuity and leaks no bypass (G3).
   - End with `~/.claude/scripts/marker.sh deactivate plan-review`.
9. After the commit, M8's edits are comment-only.
   - `git diff -U0 origin/main...HEAD -- claude/.claude/hooks/nudge-handoff-near-context-cap.sh claude/.claude/hooks/activate-handoff-bypass.sh | grep -E '^[+-]' | grep -vE '^(\+\+\+|---) ' | grep -vE '^[+-][[:space:]]*(#|$)'` prints nothing, so every changed line in the two hooks is a comment or blank.
   - `git diff --numstat origin/main...HEAD -- claude/.claude/scripts/tests/test_post_crash_sessions.py` shows equal added and removed counts, and `git diff` shows that hunk inside `_write_lookup_file`'s docstring.
   - No changed line in the three files contains `M1`, `M8` or `row ` followed by a digit.

## Out of scope

- The stale sentences in `.claude/plans/cursor-adapter.md` (`:1551`, `:3803`, `:5521`) and its shifted `capture-session-id.sh` line cites (row 9). This plan confirms the deferral to that plan's Phase 5a-2 revision.
  - They are that plan's citations, verified at its own revision and governed by its own `/plan-review` and ledger rows.
  - None feeds a Cursor-side mechanism.
  - That revision should add the window condition and drop "also refreshes the file's mtime".
  - The PR description names every site row 9 lists, and asks that revision to re-verify every `capture-session-id.sh` cite in that plan.
  - Row 14 places that revision after this PR merges.
- The other copies of the 60-minute threshold: `marker-clear-stale.py:241-252` and `session-marker-dashboard.sh`'s `age_min -ge 60` (`docs/hooks.md:598`). The Python sweep cannot call a bash helper, and a comment already cross-references it. Folding either copy into one source is a cross-language change beyond this bug.
- Cleanup of orphaned `.capture-session-id.*` temps (row 6).
- One follow-up PR for a `/plan-review` bypass that lapses mid-run (G3; the behavior list's last entries). This change makes the lapse reachable, by ending the subagent-spawn refresh. The follow-up carries two fixes:
  - Naming the lapse as a possible cause in the two denials it can reach mid-run.
    - `require-plan-review.sh`'s denial names neither the idle expiry nor a way to re-activate, and tells a skill already running to run itself. `_lib_active_bypass_marker_evicted_hint` already carries the text the other gates use.
    - The lapsed run's lost round-count exemption can reach `require-architect-consult.sh`'s consult denial. That denial demands a `plan-architect` consult. It names neither the idle expiry nor the lost exemption. The rounds the lapsed run recorded outlive it, so a later `/code-review` on the branch reaches the same denial sooner. Neither `require-architect-consult.sh` nor `log-reviewer-round.sh` refreshes the marker. Row 5 bars a refresher there.
  - The skill-side re-activation before each reviewer fan-out after the first, in `claude-skills/skills/plan-review/SKILL.md` (Alternatives weighed). With the marker present at each such fan-out, `require-routing-read.sh` reaches the routing-read freshness test that a lapse skips. The round-count exemption also holds for that fan-out's spawns.

  `require-plan-review.sh`, `require-architect-consult.sh` and `plan-review/SKILL.md` lie outside this plan's Critical files. The follow-up also edits `docs/hooks.md`'s refresher list at `:602` and `:614`, because the skill-side activate extends the marker's window. Until it lands, a lapsed run regains its marker by re-running Step 0's `marker.sh activate plan-review`. No tracking issue is filed (row 34). The PR description names this follow-up and that interim recovery. It also names the three consequences the follow-up covers: the plan-review denial, the consult denial, and the skipped routing-read freshness test. Under the consult denial it notes that a later `/code-review` on the branch reaches that denial sooner.
- The redirect order of `record-session-end.sh`'s record write (`:111`), which puts `2>/dev/null` after `>`. A failed open there prints bash's own error beside the hook's diagnostic, against its header's one-line-diagnostic contract (`:26-27`).
  - The file lies outside this plan's Critical files, and the cost is one extra stderr line on an unwritable record path.
  - M4's step 2 fixes the same order only in `capture-session-id.sh`, whose repoint and lookup write share it.
  - The PR description names it as a follow-up.
- Moving the active-bypass cluster out of `_lib.sh` into its own file (row 11). `code-file-size-exceptions.toml:46` assigns any cluster move to #1117.
- A test that pins the set of shipped files referencing `.*-active.d`, so that a new writer fails CI until it is reviewed.
  - It guards against a future writer, not a defect this change introduces.
  - 21 non-test files under `claude/.claude` reference `active.d` today, most of them readers, so the pin would also fire on every new reader.
- Moving the other hand-built marker fixtures onto the shared builder: `test_require_memory_skill.py`'s `_write_active_marker`, and the `test_marker_script.py` sites M6 does not edit. `origin/main` already moved that file's dead-PID orphan fixtures onto `write_dead_pid_active_bypass_marker`.
  - They predate this change and write a bare PID with no trailing newline, so they do not spell `marker.sh activate`'s bytes.
  - `test_require_memory_skill.py` is a file the change does not otherwise touch.
  - `test_marker_script.py` is split pending under issue 1530 (row 12), and M6 moves only the sites it already edits.
- Moving the three older inline no-cap-binary PATH builds onto `_build_path_without_cap_binaries` (row 20).
  - Those test files lie outside this plan's Critical files.
  - Until the follow-up PR lands, the builder has one consumer, against conftest's two-file rule (`conftest.py:3`).
  - The PR description names the follow-up.
- One shared test helper that runs a hook as a child of a wrapper shell with `CLAUDE_PID` set to the test's PID.
  - `test_capture_session_id.py` holds two copies of that recipe, in `test_claude_pid_env_takes_precedence_over_ppid` and case 9. `test_record_session_end.py` holds a third, with the same vacuous exit-status assertion, outside this plan's Critical files.
  - The follow-up PR that row 20 names takes it too. Adding it there is the round-8 code-review disposition, not part of the engineer's answer in row 20.
  - The PR description names it.
- A test pinning `_lib_active_bypass_marker_stored_pid_in_window`'s call sites, or pinning that no `hook-class: gate` hook calls it.
  - It guards against a future gate taking M1's exit 0 as its bypass verdict. No shipped gate calls M1: its callers are the predicate, `marker.sh status` and `capture-session-id.sh`.
  - M1's name puts the freshness on the marker, and its docstring states that it never runs `kill -0`.
  - The gate-only form needs `test_hook_alignment.py`'s `GATE_HOOKS` list, in a file outside this plan's Critical files. Rebuilding that list elsewhere would be a second copy of it.
