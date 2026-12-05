# Post-handoff resume announcement names a route that survives `/clear`

## Context

Goal: make the resume route that `announce-resume-command.sh` announces after a handoff or brief is written one that actually works for the engineer, including when the writing session reached its linked worktree mid-session (via the `EnterWorktree` tool) and the engineer then runs `/clear`.

Ask: the engineer invoked `/plan-it` on an agent-authored task brief whose §1 Goal reads "Make the message that appears after a `/handoff` (or `/brief`) file is written name a resume route that actually works for the engineer, including when the writing session reached its linked worktree mid-session (via the `EnterWorktree` tool) and the engineer then runs `/clear`." (cited from the brief, not the engineer's own words).

Problem: a session launched in the main checkout called `EnterWorktree` into a linked worktree. Later its worktree binding was cleared (the transcript's `worktree-state` record went null, apparently across a resume) and the session continued in the main checkout. A Bash `cd` then moved it back into the worktree without re-binding. It wrote a handoff whose resume command named that worktree as `--cwd`. The PostToolUse hook read the payload `.cwd` (the worktree), got verdict `load` from `_lib_resume_context_verdict`, and announced "run /clear, then `/resume-context`". After `/clear` the new session started in the main checkout, so `resume-context-same-session.sh` printed `SESSION_TARGET: none` plus candidate lines and loaded nothing. The payload `.cwd` cannot tell a bound session from one that only `cd`'d into the worktree, and only a bound session keeps the worktree across `/clear`.

Observed behavior (Claude Code transcripts, recent versions): a `/clear` taken while an `EnterWorktree` binding is active keeps the worktree, and the new session inherits the binding. A `/clear` taken after the session reached the worktree by `cd` alone, with no binding, starts in the launch directory.

Why now: the announcement is the only resume instruction the engineer sees, and following it verbatim failed, which left the engineer unsure whether the prior session had misled them.

Intended outcome: the announced route works in every session shape the hook can see, or the announcement states the precondition the hook cannot check, and the hook's Known gaps and the docs describe the resulting behavior.

## Approach

The announce hook names the slash route only when the directory `/clear` would start the next session in also gets `load` from today's verdict. With an active `EnterWorktree` binding, it predicts the binding's worktree, read from the transcript's last top-level `worktree-state` record. With no active binding, it predicts `CLAUDE_PROJECT_DIR`, the directory the session started in. Whatever it cannot determine gets the shell route.

The engineer chose to detect the binding (row 24). Transcripts show that `/clear` keeps the worktree whenever the session holds an `EnterWorktree` binding, and returns the session to where it started when it reached the worktree by `cd` alone (row 26). The prior draft's `CLAUDE_PROJECT_DIR`-only check would have sent every bound session launched in the main checkout, the usual `branch-management` flow, to the shell route to fix only that rarer shape. Under this design a bound session keeps the slash route, and the observed failure (row 1) gets the shell route with a reason naming the missing binding.

An active binding decides alone, and `CLAUDE_PROJECT_DIR` decides only when no binding is active. That precedence replaces the OR in the option's description (row 25). A bound `/clear` keeps the bound worktree even for a session that started elsewhere, where the OR would announce the slash route. The predicted directory goes through `_lib_linked_worktree_root` and `_lib_resume_context_verdict` with the file's own target, as the payload `.cwd` does (row 7). A subdirectory or symlinked spelling of the same worktree therefore still matches. The not-linked arm's predicted directory goes through the same two functions. A wrong prediction toward the slash route costs no more than today's failure: after `/clear` the script lists candidates, prints the shell command, or loads a pending file that targets the directory `/clear` landed in (row 9).

The binding reader is a new `_lib.sh` function beside `_lib_linked_worktree_root` (row 30). It:
- greps the whole transcript in text mode under the hook's 5-second cap (row 40);
- reads grep's exit status, and then jq's, before anything uses their output (row 42);
- parses each matching line on its own (row 28);
- trusts only top-level records (rows 27, 29, 33).

Claude Code does not document that format, so the hook header gains Known-gaps lines for the dependency. `docs/hooks.md` points to them (M7).

**The brief arm (row 14).** A brief whose post-`/clear` check fails takes the shell route, as the engineer chose.

Alternatives set aside:
- **Judge by `CLAUDE_PROJECT_DIR` alone (the prior draft):** it sends the usual bound flow to the shell route to fix only the unbound-`cd` shape. `anchors: row26`
- **Binding OR `CLAUDE_PROJECT_DIR` (row 25's description):** a session bound to one worktree, started in another and moved back there by `cd`, would get the slash route, though `/clear` keeps the binding. `anchors: row25`
- **Check only that a binding is present, not which worktree it names:** a session bound to one worktree whose `.cwd` sits in another would get the slash route, and the not-linked arm would get no answer. `anchors: row13`
- **Compare the record's `worktreePath` with the payload root as raw strings:** a subdirectory or symlinked spelling misses, where `_lib_linked_worktree_root` resolves both through git. `anchors: row7`
- **Read only a tail window of the transcript:** the last record in the window is the file's last record, but a window holding none cannot tell a session that never bound, such as a direct launch, from one whose last record lies earlier. A large transcript would then cost every unbound session the slash route. A whole-file fixed-string grep is linear and capped (row 40). `anchors: row27`
- **Reuse the Python transcript tooling:** no parser there knows the record, and a `python3` start per announce costs more than the grep and jq that hooks already use. `anchors: row28`
- **A hook-local reader:** its input matrix belongs in direct tests of a sourceable function, and `_lib.sh`'s resume-context section already holds its siblings. `anchors: row30`
- **Treat an unreadable transcript as no binding:** it announces a route the hook cannot confirm, against the hook's posture that an undetermined directory gets the shell route (`announce-resume-command.sh:60-62`). `anchors: row10`
- **The unselected options, a script-side soft landing or a nudge to re-run `EnterWorktree`:** the engineer chose binding detection (row 24). `anchors: row24`
- **Announce both routes:** it reverses the one-route-per-announce contract the engineer accepted (row 22) and `docs/skills.md:43` states. `anchors: row22`
- **Always the shell route for a file written in a linked worktree:** it drops the slash route for the usual bound flow, which `/clear` keeps (row 26), and misses the not-linked sibling (row 13). `anchors: row13`
- **Make `/clear` keep the worktree, through a `SessionStart` hook on `source: "clear"` or a `/resume-context` skill that calls `EnterWorktree` before loading:** a hook cannot set the new session's directory (G1). A skill-driven `EnterWorktree` moves the session anchor from a resume path and edits the skill and the script. Both restore same-session resume for an unbound session rather than name a route that works, which is a separate goal (Out of scope). `anchors: root`
- **Keep a brief's slash route, minus its "or run /clear in this one" clause, when the check fails** (row 16's description): the engineer chose the shell route (row 14). Both routes need a new terminal, and the shell route is one command, keeps the file in the system prompt (`docs/skills.md:40`), and needs no new brief lead or arm row. `anchors: row14`
- **A 2-second cap on the grep, as the hooks' transcript reads use (row 28):** those caps bound `tail` reads, not a whole-file scan, and at row 41's synthetic rate a 2-second cap fires near 120–150 MB. The hook's own per-call cap is 5 seconds. `anchors: row40`
- **A size check before the scan** (a round-1 review suggestion): it makes the outcome independent of load only above its own threshold, adds a second literal to ground, and gives the same shell route the cap gives. `anchors: row41`
- **Pipe grep straight into jq:** a killed or erroring grep's partial output would reach jq, and grep's status would survive only under the caller's `pipefail`. `anchors: row42`
- **Read a missing `worktreeSession` key as null, as jq does:** a record without the key is reshaped, and reading it as no binding hands the choice to `CLAUDE_PROJECT_DIR`, against the fail posture of row 10. `anchors: row10`
- **Skip the binding read for a process under the Cursor adapter** (a review suggestion): `_lib_adapter_session_pair` (`_lib.sh:3809`) tells such a process apart, but the skip changes the adapter's outcome only when Cursor's transcript holds a top-level `worktree-state` line (row 8). Such a line can choose the route but puts no text into it, the bound the any-writer Known gap already accepts for Claude Code transcripts (row 33). Under the adapter that function walks the process tree with no hop cap (`_lib.sh:3716-3717`). Its lighter first test, `CLAUDECODE` unset, rests on a variable Claude Code is observed but not documented to set (`_lib.sh:3786-3788`), so a Claude Code process without it would lose the slash route for the usual bound flow. `anchors: row8`
- **Name the predicted directory in the reason:** it would put a transcript-sourced path in the output, which rows 11 and 33 keep out. `anchors: row11`

**Over-powered-primitive check.** The mechanism reads an undocumented transcript record, which is heavier than the env-var read the prior draft used. Lighter primitives weighed:
1. **`CLAUDE_PROJECT_DIR` alone:** it fails the usual bound flow, as above. `anchors: row26`
2. **A documented hook input field or env var naming the binding:** none was found (row 32). `anchors: row32`
3. **A marker this repo writes from a PostToolUse hook on `EnterWorktree` and `ExitWorktree`:** keyed by session id, it loses the binding `/clear` hands to a new session id (row 27). Keyed by the Claude process instead (row 39), it survives `/clear`, but it models the binding from tool calls rather than reading the state Claude Code records. Any binding Claude Code drops without an `ExitWorktree` call inside the same process then leaves a stale marker, and an in-process `/resume` keeps the previous session's marker. Either key also adds a hook registration and a marker lifecycle. `anchors: row39`
4. **A static wording change** (always shell, or both routes): each fails as its alternative above says. `anchors: row13`

**Root:** The hook judges the slash route against the payload `.cwd`, but the engineer runs that route after `/clear`. `/clear` keeps the worktree only for a session holding an `EnterWorktree` binding, and otherwise starts the next session in the directory the session started in (row 26). A session that reached its worktree by `cd` alone is therefore told to run `/clear` and `/resume-context`, and that run loads nothing (row 1).

**Givens** (fixed, beyond this design's reach):
- **G1.** Claude Code alone decides which directory a `/clear`ed session starts in. No hook output sets it: `SessionStart` with `source: "clear"` can inject `additionalContext`, and `SessionEnd` has no output control (Step 3 docs evidence). The hook can only predict the directory. (rows 3, 26)
- **G2.** Claude Code exposes the session's `EnterWorktree` binding to a hook only through the transcript's `worktree-state` records, whose format it does not document. It exposes the start directory only as the `CLAUDE_PROJECT_DIR` env var. The vendor owns both. (rows 6, 27, 32)

**Mechanisms** (each anchored):
- **M1:** `resolve_worktree_state DIR`, a hook-local function, wraps today's `_lib_linked_worktree_root` block (`announce-resume-command.sh:145-156`) and sets `RESOLVED_STATE` (`linked`, `not-linked` or `unknown`) and `RESOLVED_ROOT`. The hook calls it directly, not inside `$(...)`, so the globals survive. After the payload `.cwd` call it copies them into `SESSION_STATE` and `WORKTREE_ROOT`, and after M3's call into `CLEAR_STATE` and `CLEAR_ROOT`. The second call therefore never touches the values the command and the reasons interpolate. `anchors: row17`
- **M2:** `_lib_transcript_worktree_binding TRANSCRIPT` in `_lib.sh`, directly after `_lib_linked_worktree_root`, with that function's three-outcome contract:
  - exit 0, path printed: the last top-level `worktree-state` record's `worktreeSession` is an object whose `worktreePath` is a single-line absolute path that passes `_lib_passes_path_char_allowlist`.
  - exit 0, empty stdout: TRANSCRIPT holds no top-level `worktree-state` record, or the last one's `worktreeSession` is null.
  - exit 1, empty stdout, and one stderr line naming the cause, with no path in it:
    - `_lib_transcript_worktree_binding: transcript unreadable`: TRANSCRIPT is empty, or not a readable, non-empty regular file.
    - `_lib_transcript_worktree_binding: transcript read failed (status N)`: grep exits with any status but 0 or 1, a fired cap's 124, 137 or 143 included.
    - `_lib_transcript_worktree_binding: record parse failed (status N)`: jq exits non-zero.
    - `_lib_transcript_worktree_binding: last worktree-state record reshaped`: the last record lacks the `worktreeSession` key, holds a non-null value that is not an object, `false` included, or names no usable `worktreePath`.

  Every capped call in M2 carries `2>/dev/null`, as `_lib_realpath_m`'s tests do (row 44), so the cause line is M2's only stderr. Its steps, in order:
  1. An empty TRANSCRIPT, or a failed `_lib_capped test -f`, `test -r` or `test -s` on it, gives `transcript unreadable`.
  2. It captures `_lib_capped grep -a -F -e '"type":"worktree-state"' -- TRANSCRIPT` into a local and reads grep's status through `|| status=$?`, as `_lib_linked_worktree_root` reads git's (row 42). By status:
     - 0: go on to the parse.
     - 1: no record.
     - any other: exit 1 before anything parses the output, whatever the caller's shell options.
  3. It pipes the captured lines to one `_lib_jq -n -R` call on stdin with `printf '%s\n'`, as `_lib_adapter_session_pair` feeds `_lib_jq` (`_lib.sh:3816`). It never passes them through `--arg`, which a long session's matches could push past ARG_MAX. The filter `reduce`s the lines that parse (`fromjson?`) as objects whose top-level `.type` is `worktree-state` to the last one, holding no other, and prints at most one line:
     - nothing, for no such record, or a last record that has the `worktreeSession` key with a null value;
     - `bound:` followed by the `worktreePath`, when `worktreeSession` is an object whose `worktreePath` is a string that starts with `/` and holds no newline, which `$(...)` would strip from its end;
     - `reshaped`, otherwise.
  4. It captures jq's output into a local and reads jq's status through `|| status=$?`. A non-zero status exits 1 before any check or print.
  5. A `bound:` path that fails `_lib_passes_path_char_allowlist`, and any output but nothing or a `bound:` line, gives `reshaped`.

  `anchors: row27`
- **M3:** only when `VERDICT` is `load` and `SLASH_NAME_ACCEPTED` is true, the hook reads `.transcript_path` as a string only, the `restore-session-state-on-compact.sh:45` idiom, and passes it to M2. The read carries no `|| exit 0`, so a failed read, an absent key or a non-string value leaves it empty, and M2 then exits 1. M2's outcome sets the post-`/clear` directory and its source:
  - path printed: that path, source `binding`;
  - exit 0, empty stdout: `"${CLAUDE_PROJECT_DIR-}"`, source `start`;
  - exit 1: empty.

  Either non-empty directory that fails `_lib_capped test -d` becomes empty (rows 10, 44). M1 resolves the directory, and `_lib_resume_context_verdict` runs on `CLEAR_STATE`, `CLEAR_ROOT` and the same `FILE_TARGET`, giving `CLEAR_VERDICT`. The slash branch (`:191`) also requires `CLEAR_VERDICT` to be `load`. `anchors: row26`
- **M4:** In the shell branch:
  - The refused-name reason moves to an `elif` on a `load` verdict with a refused name, unchanged in text.
  - A new `elif` on a remaining `load` verdict gives a post-`/clear` reason, placed before the file-mismatch `else`.
  - `CMD` stays `$RESUME_COMMAND`, and `PROVENANCE` stays the session-measured default, because on a `load` verdict `FILE_TARGET` equals the worktree root or is empty.
  - Each reason states what the hook found or expects, never the predicted directory itself (row 11).

  The reason checks `CLEAR_STATE` before the source:
  - state `unknown`: `/resume-context cannot confirm this file will load after /clear, because the directory /clear would start this session in could not be determined.`
  - source `binding`: `/resume-context cannot confirm this file will load after /clear, because this session's transcript shows an active EnterWorktree binding to another directory, which /clear is expected to keep.`
  - source `start`: `/resume-context cannot confirm this file will load after /clear, because no active EnterWorktree binding was found in this session's transcript, so /clear is expected to return this session to the directory it started in.`

  Both slash `PROVENANCE` strings also name the post-`/clear` check, so the slash route's account covers everything that decided it:
  - `:198` becomes `The command names the written file by its file name, and the route compares the working directory of this session, and the directory /clear is expected to start the next session in, with the file's own resume command`.
  - `:209` becomes `The route compares the working directory of this session, and the directory /clear is expected to start the next session in, with the file's own resume command, and the command names no file`.

  `anchors: row12`
- **M5:** the brief branch takes M3's condition unchanged, so a brief whose post-`/clear` check fails gets the shell route (row 14). `anchors: row14`
- **M6:** tests, red first, per Critical files: shared record builders and hook inputs in `helpers.py`, direct tests of M2, announce arms for every M3 branch, and a round trip that runs the script where row 26 says `/clear` lands. `anchors: row18`
- **M7:** the hook header, `docs/hooks.md`, `docs/skills.md`, `docs/scripts.md`, `docs/cursor-adapter.md` and `CHANGELOG.md` change per Critical files.
  - `docs/skills.md`'s `/resume-context` entry stays the home for which route applies.
  - The header stays the home for the slash condition and the shell reasons, and is the only home for the new Known gaps. `docs/hooks.md` points to them rather than restating them, because CLAUDE.md's single-source-of-truth rule makes a second copy a defect. The two existing lists already differ (row 20).
  - `docs/cursor-adapter.md`'s parity section gains one pointer to the header's Cursor bullet, because that section undertakes to note each known difference under the adapter (`docs/cursor-adapter.md:97`).
  - `CHANGELOG.md` gains one entry, because every stow consumer gets the route change on `git pull`.

  `anchors: row20`
- **M8:** one `code-writer` dispatch. The eleven files share one condition and one record format, and the tests and docs restate them, so a split would repeat the same background in every prompt. M2 also cannot land without its caller, because `test_every_shell_lib_function_is_referenced_outside_its_definition` (`claude/.claude/hooks/tests/test_shell_lib_function_liveness.py:196`) fails an unreferenced `_lib.sh` function. `anchors: root`

**Assumption rows:**

1. `[verified: the observed session's transcripts, read by the dispatching session and by a general-purpose subagent of this session]` A session launched in a main checkout entered a linked worktree with `EnterWorktree`. Its binding was later cleared, apparently across a resume into a new process, leaving the transcript's last `worktree-state` record null, and a Bash `cd` took it back into the worktree. It wrote a handoff whose resume command named that worktree as `--cwd`, and the hook announced `/clear`, then `/resume-context`. After `/clear` the new session started in the main checkout, and the no-argument script printed `SESSION_TARGET: none` plus `CANDIDATE:` lines and loaded nothing.
2. `[verified: .claude/plans/same-session-handoff-resume.md:13-18]` An earlier probe, one run with the Claude Code version not recorded, recorded "The worktree anchor (cwd) survives `/clear`" and "A `/clear` after `EnterWorktree` reloaded `CLAUDE.md` from the new worktree, but project hooks stayed bound to the launch directory." Row 26 agrees with the first claim for a session holding a binding. Nothing read this session bears on the second, which `docs/skills.md:41` restates.
3. `[unverified]` Where a `/clear`ed session starts is undocumented (Step 3 docs evidence). Row 26 is observed behavior across recent Claude Code versions, not a contract, so a later version could change it. M3 rests on it.
4. `[engineer-verified: "Proceed on docs + transcript (Recommended)"]` The plan runs no controlled probe (scratch config dir, scratch repo, `EnterWorktree`, `/clear`, logging hook) before choosing the fix. The label answered how the plan should treat that experiment.
5. `[unverified]` The description behind row 4's label is the session's own proposal, not the engineer's words: the ledger tags the post-`/clear` directory and `CLAUDE_PROJECT_DIR` under `claude --worktree` as unverified and relies on the fail-safe. Rows 3 and 8 carry those tags, and row 10 is the fail-safe.
6. `[verified: code.claude.com/docs/en/hooks.md#reference-scripts-by-path, as quoted by a Step 3 docs subagent]` "`${CLAUDE_PROJECT_DIR}`: the project root where the session started." When Claude enters a worktree during the session, "`${CLAUDE_PROJECT_DIR}` stays put: it still points at the project root where the session started … `cwd` follows Claude: the `cwd` field in the hook's input JSON is the worktree root after Claude enters a worktree". Both command forms export it to the hook process. No stdin common field carries the start directory.
7. `[verified: claude/.claude/hooks/_lib.sh:6171-6203]` `_lib_resume_context_verdict` is a pure function of state, root and file target. A linked state loads only when the target equals the root, a not-linked state loads only for an empty target, and anything else is `shell`. Two `load` verdicts for one file target therefore mean both directories sit in the same linked worktree, or both sit outside any linked worktree while the file names no `--cwd`.
8. `[unverified]` What `CLAUDE_PROJECT_DIR` holds in three launch contexts:
    - a `claude --worktree` launch;
    - desktop-app worktree sessions, for which the docs carve out an exception at worktrees.md#what-worktrees-share-with-the-main-checkout, per the Step 3 docs subagent;
    - the Cursor adapter, whose gate-matrix test environment sets it (`claude/.claude/hooks/tests/_cursor_gate_matrix_helpers.py:186-187`), though no shipped file does.

    The adapter forwards `transcript_path` as optional (`claude/.claude/scripts/cursor-adapter/field-table.json:7`). Nothing read this session shows a Cursor transcript holding a `worktree-state` record. Under M3 the variable matters only for a session with no active binding. Where it names a directory outside the session's worktree, that session gets the shell route where `/clear` might have kept the worktree, which is the safe direction (row 10). Under the adapter, an announce that would name the slash form keeps it in only two cases:
    - Cursor's readable transcript ends its top-level `worktree-state` records with one bound to a directory where the file loads.
    - Cursor's readable transcript holds no such record, and `CLAUDE_PROJECT_DIR` names a directory where the file loads.

    A header Known-gaps bullet states both, and `docs/cursor-adapter.md` points to it.
9. `[verified: claude/.claude/scripts/resume-context-same-session.sh:158-174, :299-339, :345-378; claude/.claude/hooks/announce-resume-command.sh:111-112]` After `/clear` the slash script judges the Bash `$PWD` through the same `_lib_linked_worktree_root` and `_lib_resume_context_verdict`. With no argument outside a linked worktree it classifies no file as a match and lists candidates, each with its shell command, moving nothing. With no argument inside a linked worktree, it loads a pending file that targets that worktree when that file is the only fresh one there. With a file-name argument it prints `SHELL_COMMAND:` when the verdict is `shell`.
10. `[verified: claude/.claude/hooks/_lib.sh:5970-5978, :6201; claude/.claude/hooks/announce-resume-command.sh:158-162, :216-241]` An empty directory makes `_lib_linked_worktree_root` exit 1 with no git call, and the verdict prints `shell` for that `unknown` state, so M3's empty post-`/clear` directory gets the shell route with no new verdict branch. A directory that no longer exists reads as not linked instead, which is why M3 empties a path that is not a directory. The shell route works from any session, because it runs in a new terminal and carries its own `--cwd` or none.
11. `[verified: claude/.claude/hooks/_lib.sh:5976-6002; claude/.claude/hooks/restore-session-state-on-compact.sh:45-46]` The binding path and `CLAUDE_PROJECT_DIR` reach only a directory test and `git -C`, as quoted arguments, and the hook interpolates neither into its output. M2's allowlist on the binding path is therefore a structural filter, not an output guard. A root that fails `_lib_passes_path_char_allowlist` reads as `unknown`. `transcript_path` reaches only file tests and `grep`, as it does in `restore-session-state-on-compact.sh`.
12. `[verified: claude/.claude/hooks/announce-resume-command.sh:216-238; claude/.claude/hooks/_lib.sh:5979-5999]` Today's shell reasons take this precedence: payload `unknown`, then a refused name (reached only on a `load` verdict), then file mismatch. The post-`/clear` reasons apply only where the slash form would otherwise be announced, so they sit after the refused name and before the mismatch. The transcript and the post-`/clear` directory are read only on that path. That path gains three `test` calls on the transcript, one grep, two jq calls, one directory test and up to four more git calls, each under the 5-second cap of row 40.
13. `[verified: claude/.claude/hooks/announce-resume-command.sh:191-241; claude/.claude/hooks/_lib.sh:6184-6202]` Sibling arms, judged by what the script does from the post-`/clear` directory:
    - Linked handoff, bare `/resume-context`: fails when that directory is outside this worktree, row 1's shape.
    - Linked brief: its "or run /clear in this one" clause fails the same way, and its "Start a new claude session there" clause works.
    - Not-linked handoff or brief, for a file naming no `--cwd`: fails when that directory sits in a linked worktree, where the script prints `SHELL_COMMAND:` for an empty target. That happens for a session bound to a worktree while its `.cwd` is outside it, and for an unbound session that started in a worktree.
    - Shell arms: unaffected, because they run in a new terminal.

    M3's one condition covers the first three.
14. `[engineer-verified: "Shell route (Recommended)"]` A brief takes the shell route under the same condition as a handoff, so a brief whose post-`/clear` check (M3) fails announces the shell route.
15. `[engineer-verified: "I think the recommended option you selected makes sense, but what does the architect think?"]` The engineer leans toward the `CLAUDE_PROJECT_DIR` option and asked for the architect's view. The quote states a lean, not a decision.
16. `[unverified]` That option's description is the session's own proposal: the slash route only when the start directory is in the same worktree as the payload `.cwd`, the shell route otherwise or when the variable is unset, and "The brief arm drops its '/clear in this one' clause in that case." Row 24's answer replaces that option, so its start-directory check survives only as M3's no-binding arm. The engineer's answer in row 14 replaces its third part.
17. `[verified: claude/.claude/hooks/announce-resume-command.sh:145-156; claude/.claude/scripts/resume-context-same-session.sh:159-174; .claude/rules/bash-unit-test-seams.md]` The state block runs twice in one hook, so it becomes a hook-local function. It stays out of `_lib.sh` for two reasons. The script's copy canonicalizes its root with `worktree_canon_path`, so the two copies differ. The rule moves a helper into `_lib.sh` only "once two or more hooks need the helper".
18. `[verified: claude/.claude/hooks/tests/test_announce_resume_command.py:49-68; claude/.claude/scripts/tests/test_resume_context_same_session.py:187-196, :1286-1297; claude/.claude/tests/helpers.py:1165-1178]` The hook test runner copies `os.environ`, and the script sandbox builds its environment from scratch, so `CLAUDE_PROJECT_DIR` is inherited in one and absent in the other. Neither runner puts `transcript_path` in the payload. Under M3 every slash expectation would turn into a shell route unless both runners supply a transcript and set the start directory explicitly.
19. `[verified: claude/.claude/scripts/tests/test_resume_context_same_session.py:1469-1513]` The route-parity table runs the script in the session's own directory, which models a `/clear` that keeps the worktree. No test runs it in another directory, which models where `/clear` lands for row 1's shape.
20. `[verified: docs/skills.md:25, :40-43; docs/hooks.md:213-228; docs/scripts.md:566; claude/.claude/hooks/announce-resume-command.sh:76-77]` `docs/skills.md`'s `/resume-context` entry calls itself the canonical home for which route applies. `docs/hooks.md:213` defers the slash condition and the shell reasons to the hook header. `docs/skills.md:41` concerns which `CLAUDE.md` and hooks load after `/clear`, which row 26 does not address, so it stays. `:42`'s advice stays true. `docs/scripts.md:566` restates the slash condition for the no-argument announce. `docs/hooks.md:214-228` restates the header's Known gaps, and the two lists already differ: `:219-220` list the NUL-byte and trailing-newline gaps, which the header states outside its list (`announce-resume-command.sh:76-77`).
21. `[verified: docs/handoff-nudge.md:65]` The nudge's resume-route sentence names `/clear` and `/resume-context` for a next step in this worktree, and says the post-write message "is authoritative where it differs from a route named earlier."
22. `[verified: .claude/plans/resume-route-deterministic.md:224-225]` An earlier plan records the engineer accepting one announced route per case, with the shell route reachable by hand.
23. `[unverified]` The description behind row 14's label is the session's own proposal relaying the architect's reasoning, not the engineer's words: "Architect's pick: same single condition as a handoff, so the brief announces `resume-context --cwd <worktree> <file>`. One command, keeps the file in the system prompt, no new wording." The rejected option was "Slash, drop /clear clause". The question also stated, in the session's words, "Note this is the usual branch-management flow, so most handoffs will now announce the shell route." The label answers what a brief announces and records no acceptance of that cost. Under M3 that stated cost no longer holds, because a session bound to its worktree keeps the slash route (row 26).
24. `[engineer-verified: "Detect the binding (Recommended)"]` The plan detects whether the session holds an `EnterWorktree` binding, instead of judging by `CLAUDE_PROJECT_DIR` alone. The label answered which direction the plan should take in place of that check, and it supersedes the lean in row 15.
25. `[unverified]` The description behind row 24's label is the dispatching session's own proposal, not the engineer's words: "Hook announces the slash route only when the session is bound to this worktree: the transcript's last `worktree-state` record (undocumented format, read via the payload's transcript_path) names it, OR CLAUDE_PROJECT_DIR is already in it (direct launches). Otherwise shell route. If Claude Code stops writing that record, the hook falls back to the always-working shell route." M2 and M3 adopt the transcript record and the fallback: missing records leave the choice to `CLAUDE_PROJECT_DIR`, which gives the shell route for a session started outside the file's worktree, and an unreadable transcript gives the shell route directly. They replace the OR with a precedence in which an active binding decides alone. The start directory cannot outrank an active binding: a bound `/clear` keeps the bound worktree (row 26), and a `cd` did not move where `/clear` landed in any observed case.
26. `[verified: a transcript scan by a general-purpose subagent of this session, across every local config root and recent Claude Code versions, relayed by the dispatching session; its counts stay private]` In every observed case, a `/clear` taken while the session held an active `EnterWorktree` binding kept the worktree, and the new session inherited the binding. A session launched directly in a worktree, with no `worktree-state` record, also kept it. The only observed returns to the launch directory came from sessions that had reached the worktree by a Bash `cd` with no active binding, row 1's included. In the bound cases, post-`/clear` `/resume-context` runs had `SESSION_TARGET` equal to the worktree.
27. `[verified: worktree-state records read this session from local transcripts of this repository's own sessions]` Each record is one compact JSON line shaped `{"type":"worktree-state","worktreeSession":{…,"worktreePath":"<absolute worktree root>",…,"sessionId":"<session that ran EnterWorktree>",…},"sessionId":"<this transcript's session>"}`, and a cleared binding writes `"worktreeSession":null`. A transcript can carry a record whose inner `sessionId` names an earlier session, the inherited binding row 26 describes. The record repeats many times through a transcript, but nothing documents when Claude Code writes it.
28. `[verified: a search of this repository for worktree-state found no match; claude/.claude/hooks/restore-session-state-on-compact.sh:48; claude/.claude/hooks/_lib.sh:5695; claude/.claude/hooks/session-marker-dashboard.sh:127; claude/.claude/hooks/nudge-handoff-near-context-cap.sh:234]` No existing parser reads `worktree-state` records. The Python transcript tooling would cost a `python3` start per announce, as `restore-session-state-on-compact.sh` pays under a 6-second cap. Hooks already parse JSONL one raw line at a time with `-R` and `fromjson?`, and cap their `tail` reads of a transcript at 2 seconds.
29. `[verified: local transcripts of this repository's own sessions, searched this session]` In transcripts written by Claude Code, where a transcript quotes a `worktree-state` record inside another record's text, the quotes are escaped (`\"type\":\"worktree-state\"`), and the unescaped `"type":"worktree-state"` appeared only right after an opening brace. M2's fixed-string grep for the unescaped form therefore skips quoted copies in such transcripts, and its top-level `.type` check excludes a nested object. A line from any other writer carries no such guarantee (row 33).
30. `[verified: .claude/rules/bash-unit-test-seams.md; claude/.claude/rules/shell-script-conventions.md; claude/.claude/hooks/_lib.sh:5960-6203; claude/.claude/hooks/tests/test_lib_resume_context.py:1-3, :231-341]` The shell conventions say "Keep the subprocess test to one case per branch; move the input matrix to the direct tests instead", and the reader has an input matrix of its own. The seam rule's first choice is to "Extend an existing sibling lib whose domain already covers it". `_lib.sh`'s resume-context section, with its direct tests in `test_lib_resume_context.py`, holds `_lib_linked_worktree_root` and `_lib_resume_context_verdict`. The rule's two-hook threshold for `_lib.sh` governs a helper with no such home. M1 stays hook-local because its only input matrix is `_lib_linked_worktree_root`'s, which `test_lib_resume_context.py` already covers (row 17).
31. `[verified: claude/.claude/tests/helpers.py:1604, :1648; claude/.claude/hooks/tests/conftest.py:252-314; CLAUDE.md § "Engineering Judgment", single-source-of-truth bullet]` Two test files run the hook, and both need a transcript and a start directory, setup their assertions do not depend on. CLAUDE.md puts such setup in one shared test module. It also puts there, spelled literally, a format the code under test parses from outside its process, here the `worktree-state` record. The record builders, `write_session_transcript` and `post_clear_hook_inputs` therefore go in `helpers.py` beside `write_continuity_file`. `_write_conditional_sleep_shim` writes a sleeping shim for any binary, but prints its fake output only after the sleep, so M6's print-first `grep` shims and its pass-through `jq` shim are test-local.
32. `[unverified]` No documented hook input field or env var names the session's `EnterWorktree` binding. Row 6's docs read covered the common input fields and `CLAUDE_PROJECT_DIR`, not every field of every event. If one exists, M2 should read it instead, in a follow-up.
33. `[verified: docs/hooks.md:14-18, :57-61; CLAUDE.md § "Hook threat model"; claude/.claude/hooks/announce-resume-command.sh:2, :63]` Threat-model tiers classify gates. This hook is `# hook-class: informational` with no tier line, so its tier does not change. As a non-gate hook it gets no cooperative-agent waiver. The transcript holds partly untrusted text, so M2 reads only top-level records. In a transcript written by Claude Code, that excludes quoted text (row 29). The path M2 returns reaches no output (row 11). A line from another writer, or one a steered agent appends, can still choose the predicted directory, and with it whether the slash or the shell route is announced, but no text from it reaches either output channel. Either way a wrong or forged record can only misname the route, because a PostToolUse hook cannot block (`:63`) and the script loads only a file that targets the directory it runs in (row 9).
34. `[unverified]` The payload's `transcript_path` names the file that receives this session's `worktree-state` records, including after `EnterWorktree` changes the session's project. `docs/handoff-nudge.md:137` records that a session that moved between worktrees has its transcript under the worktree's slug, so Claude Code decides where those records go. If the payload names another file, M2 finds no record, and a bound session launched in the main checkout gets the shell route with the `start` reason. The first live check confirms this row.
35. `[unverified]` Claude Code writes a `worktree-state` record to the transcript before a later tool call's PostToolUse hook fires. `docs/precompact-hook-behavior.md:117` records a hook whose `transcript_path` ended one line before the record its own event produced. A lagging record leaves the previous binding state in force. After an `EnterWorktree`, that state gives the shell route. After an `ExitWorktree`, a stale bound record gives the slash route only for a session whose `.cwd` still sits in the exited worktree, which is today's failure. The row also assumes that a session which inherited a binding across `/clear` (row 27) has the inherited record in its own transcript before its first handoff or brief write. If that record has not landed, M2 finds no record. The usual flow's post-`/clear` handoff then gets the shell route with the `start` reason, which is the safe direction. The third live check confirms this.
36. `[unverified]` No other agent's binding lands as a top-level `worktree-state` record in this session's transcript, for example a subagent dispatched with `isolation: "worktree"`. M2 filters on neither the outer `sessionId` nor `isSidechain`, and row 27 rules out the inner `sessionId`. Such a bound record names a worktree the file does not target and gives the shell route. Its null record leaves the choice to `CLAUDE_PROJECT_DIR`.
37. `[unverified]` For a session launched directly in a linked worktree nested under the main checkout (`<main>/.claude/worktrees/<name>`), `CLAUDE_PROJECT_DIR` names that worktree, not the main checkout. Row 6's docs wording, "the project root where the session started", leaves this open. Row 26 says such sessions carry no record, so under M3 they depend on this value alone. If it names the main checkout, they get the shell route, which a header Known-gaps bullet states. The second live check confirms this row.
38. `[unverified]` A hook's stderr on exit 0 reaches only Claude Code's debug log. `docs/design-decisions/skill-review-gate-disarms-on-empty-base-relative-diff.md:95` states "Stderr from a hook that exits 0 goes to the Claude Code debug log only, visible under `claude --debug` or `--debug-file` and absent otherwise", and this plan did not re-check it. If stderr reaches the engineer instead, they see one cause line on a rare failure.
39. `[verified: claude/.claude/hooks/_lib.sh:3627-3635]` `_lib_hook_claude_pid` resolves the Claude Code process for `capture-session-id.sh` and `record-session-end.sh`. A binding marker keyed by it lasts as long as that process does.
40. `[verified: claude/.claude/hooks/announce-resume-command.sh:15-16; claude/.claude/hooks/_lib.sh:39-41, :50-52, :129-140]` Every capped call in this hook runs under `_lib_capped` or `_lib_jq`, each a 5-second `_lib_capped_for` cap with a 2-second kill grace. The hook header states that cap. `_lib_capped_for` runs the command uncapped when neither `timeout` nor `gtimeout` is on PATH. M2's file tests and grep, and M3's directory test, reuse `_lib_capped`, so they add no new cap literal.
41. `[unverified]` Round-1 and round-2 reviewers timed one macOS machine's `/usr/bin/grep` fixed-string scan at about 60–75 MB/s on synthetic JSONL files. A round-2 reviewer reports that this grep identifies itself as ugrep 7.8.4, not FreeBSD grep. At that rate the 5-second cap fires near 300–375 MB on an idle machine, and sooner under load. The rate of FreeBSD grep 2.6.0, which that reviewer reports earlier macOS releases ship, and of GNU grep, which Linux consumers run, is unmeasured. Verification step 6 measures the implementer's grep and names it.
42. `[verified: claude/.claude/hooks/_lib.sh:107-120, :5979-5984, :6039-6044]` A fired cap exits 124, 137 or 143. `_lib_capped_for`'s header tells a caller to fail closed on any status it does not recognise. `_lib_linked_worktree_root` and `_lib_continuity_file_resume_cwd` each read their command's own status through `|| status=$?` and a `case`. The latter runs `grep -e … --`.
43. `[unverified]` Three round-1 reviewers report, from scratch runs this plan did not repeat, that row 41's grep prints "Binary file … matches" in place of the matching lines and exits 0 for a file holding a NUL byte, and that `-a` prints the lines. What GNU grep and FreeBSD grep print without `-a` is unverified. M6's NUL row asserts only the `-a` outcome.
44. `[verified: claude/.claude/hooks/_lib.sh:207, :227]` `_lib_realpath_m` runs its `test -e` and `test -L` calls through `_lib_capped`, with `2>/dev/null`. M3's directory test follows that form.
45. `[engineer-verified: "Proceed anyway"]` This plan goes ahead at its `Projected diff:` without a split. anchors: root

## Critical files

- `claude/.claude/hooks/_lib.sh`: M2, directly after `_lib_linked_worktree_root` (`:5976-6002`). Its header comment follows that function's: a purpose line, the three outcomes with their stderr lines, the capture-idiom line (`:5974-5975`), and one line saying Claude Code does not document the record format. Reuse `_lib_capped`, `_lib_jq` and `_lib_passes_path_char_allowlist`. No existing function changes.
- `claude/.claude/hooks/announce-resume-command.sh`:
  - Code: M1, M3, M4 and M5. Reuse `_lib_linked_worktree_root` and `_lib_resume_context_verdict` as they are. The hook leaves M2's stderr unredirected, so a debug log names the cause of an exit 1 (row 38).
  - Header, slash conditions (`:17-25`): add `#   - The same verdict returns load for the directory /clear would start the next session in: the worktree of an active EnterWorktree binding (_lib_transcript_worktree_binding), else CLAUDE_PROJECT_DIR, the directory the session started in.`
  - Header, shell reasons (`:27-36`): "one of four reasons" becomes "one of five reasons". After the refused-name bullet, add `#   - a directory /clear would start the next session in that gets shell from the verdict or could not be determined, given only when the verdict on .cwd is load and the name is accepted;`
  - Header, removed-worktree sentence (`:50-52`): "so such a session announces /resume-context for a file that names no --cwd." becomes "so such a session announces /resume-context for a file that names no --cwd, unless the directory /clear would start the next session in no longer exists." M3's directory test gives that exception, and the arms `post-clear-binding-to-missing-directory-not-linked` and `post-clear-unbound-start-missing-directory-not-linked` pin it.
  - Header, fail posture (`:60-62`), four lines after the git-call sentence:
    - `# Each of these also announces the shell route, with the post-/clear "could not be determined" reason:`
    - `#   - an unreadable or empty transcript, or a reshaped last worktree-state record;`
    - `#   - a transcript grep or jq call that fails or exceeds its 5s cap;`
    - `#   - a capped or erroring git call or directory test on the directory /clear would start the next session in.`
  - Header, Known gaps, eight bullets:
    - `#   - Where /clear starts the next session is observed Claude Code behavior, not documented: the worktree of an active EnterWorktree binding, else the directory the session started in.`
    - `#   - The binding comes from the last top-level worktree-state record in the payload's transcript_path, a format Claude Code does not document.`
    - `#   - The hook assumes that file holds this session's own records, written before the hook runs (unverified).`
    - `#   - The transcript is scanned whole, so where timeout or gtimeout is on PATH, a transcript too large to scan within the 5s cap gets the shell route.`
    - `#   - A session with no binding record gets the shell route when CLAUDE_PROJECT_DIR is unset, empty, or a directory where the file would not load.`
    - `#   - What CLAUDE_PROJECT_DIR holds is unverified for claude --worktree sessions, desktop-app worktree sessions and sessions launched in a worktree nested under the main checkout, so any of them might get the shell route.`
    - `#   - Under the Cursor adapter, the slash form needs a last top-level worktree-state record in Cursor's transcript bound to a directory where the file loads, or with no such record a CLAUDE_PROJECT_DIR where it loads, which no shipped file sets (unverified).`
    - `#   - A transcript line from any writer but Claude Code, an agent's own append included, can choose whether the slash or the shell route is announced, but no text from it reaches either output channel.`
- `claude/.claude/tests/helpers.py`, beside `write_continuity_file` (`:1604`). Among the test files, only this module spells the record's keys, `transcript_path` and `CLAUDE_PROJECT_DIR` (row 31):
  - `worktree_binding(worktree_path, *, binding_session_id="binding-session")` returns the `worktreeSession` object, `{"worktreePath": …, "sessionId": …}`, and leaves `worktreePath` out when `worktree_path` is `None`.
  - `worktree_state_record(binding, *, transcript_session_id="transcript-session", binding_key=True)` returns the top-level record, `{"type": "worktree-state", "worktreeSession": binding, "sessionId": …}`. `binding` may be any JSON value, `None` included, and `binding_key=False` leaves the `worktreeSession` key out. The two session-id defaults differ, so every bound record has row 27's inherited shape.
  - `transcript_line(record)` serializes one record as compact JSON (`separators=(",", ":")`, as row 27 shows Claude Code writes it).
  - `write_session_transcript(path, lines=(), *, trailing_ordinary=0, torn_tail="")` writes an ordinary record of another type, then each of `lines` followed by a newline, then `trailing_ordinary` more copies of that ordinary record, each followed by a newline, then `torn_tail` with none.
  - `post_clear_hook_inputs(payload, env, transcript, *, bindings=(), start_dir=<payload cwd>, transcript_state="written")` returns copies of the payload and the env. `transcript_state` takes three values:
    - `"written"` writes `transcript` with one `worktree_state_record` per entry of `bindings`, where `None` gives a null binding and a path gives `worktree_binding(path)`, and names it in `transcript_path`;
    - `"missing"` names `transcript` in `transcript_path`, writes no file, and fails the test when `transcript` already exists;
    - `"unnamed"` leaves `transcript_path` out of the payload.

    In every state, the env copy's `CLAUDE_PROJECT_DIR` is `start_dir`, the empty string included, or is removed when `start_dir` is `None`. `start_dir` defaults to the payload's `cwd`, or to `None` when the payload has none.
- `claude/.claude/hooks/tests/test_lib_resume_context.py`, a `TestLibTranscriptWorktreeBinding` class:
  - Its runner returns `(status, stdout, stderr)`, is shaped like `_linked_worktree_root` (`:187-207`), and takes a `shell_options` keyword defaulting to `set -euo pipefail`.
  - Every row builds its records with the `helpers.py` builders.
  - In every row, the stderr lines that start with `_lib_transcript_worktree_binding:` are exactly the row's one cause line for an exit-1 row, and absent for an exit-0 row. On the cap row, N may be 124, 137 or 143.
  - Rows:
    - no `worktree-state` record: `(0, "")`.
    - a bound record, then a null one: `(0, "")`.
    - a null record, then a bound one: `(0, <path>)`.
    - a record whose binding is the string `"bound"`, or one built with `binding_key=False`, parametrized, then a bound record: `(0, <bound path>)`. This pins that only the last record's shape decides.
    - a bound record, then `trailing_ordinary=201`, more lines than the `tail -n 200` window of a sibling transcript reader (`nudge-handoff-near-context-cap.sh:234`): `(0, <path>)`. This pins the whole-file scan.
    - a bound record, then a later record whose string content is the `transcript_line` of a record naming another path: `(0, <first path>)`.
    - a bound record, then a later record nesting a `worktree_state_record` below the top level: `(0, <first path>)`. The row first asserts that the nested record's `transcript_line` is a substring of the outer line, so grep still matches it.
    - a bound record, then the `transcript_line` of a JSON array holding a record naming another path, with the same substring assertion: `(0, <first path>)`. This pins the object guard.
    - a bound record, then a `torn_tail` cut from the `transcript_line` of a record naming another path, still holding the `"type":"worktree-state"` text: `(0, <first path>)`.
    - a bound record, a line holding a NUL byte, then a record naming a second path: `(0, <second path>)`. The row asserts only the `-a` outcome, and no test comment states what any grep prints without `-a` (row 43).
    - a reshaped last record, parametrized: a `worktreePath` that is relative, holds a space, is empty, spans two absolute lines, ends in a newline, or is absent; no `worktreeSession` key; and a `worktreeSession` that is a string, a number, an array, `true` or `false`: `(1, "")`.
    - an unreadable transcript, parametrized: an empty argument, a missing file, a directory and a zero-byte file: `(1, "")`.
    - a `grep` shim that prints one bound record and then exits 2, 124, 137, 143 or 127, parametrized, run both under `set -euo pipefail` and with no shell options: `(1, "")`.
    - marked `@pytest.mark.timing`, a `grep` shim that prints one bound record and then sleeps past the cap: `(1, "")` under `assert_cap_engaged(..., production_cap=5, command="grep")`, as `:333-341` does for git.
    - a `jq` shim that runs the real `jq` on M2's arguments and stdin, then exits 5 or 124, parametrized, on a transcript whose last record is bound: `(1, "")`. The test resolves the real `jq`'s absolute path before the shim goes on PATH.
  - The three shims are test-local. `_write_conditional_sleep_shim` (`conftest.py:252`) prints only after its sleep, so it cannot print and then exit, or pass a real binary's output through. The sleeping `grep` shim reuses `write_scaled_timeout_shim`, `scaled_shim_sleep` and `write_prewarmed_stub`.
- `claude/.claude/hooks/tests/test_announce_resume_command.py`:
  - `_run_hook_raw` gains keyword-only `bindings`, `start_dir` and `transcript_state`, and always builds its payload and env through `post_clear_hook_inputs`, with a transcript path under `home` that is new for each call, so a `"missing"` rerun never finds an earlier run's file:
    - `bindings` defaults to none, and `transcript_state` to `"written"`;
    - `start_dir` defaults to the helper's own default, the payload's `cwd`;
    - the runner spells neither `transcript_path` nor `CLAUDE_PROJECT_DIR`, so the start directory reaches the hook on every path, a missing or unnamed transcript included.
  - `_AnnounceArm` gains `transcript: str = "no-binding"` and `start: str = "session"`, and the arm test maps them.
    - `transcript` values:
      - `"no-binding"`: no record.
      - `"bound"`: one record naming `linked_worktree`.
      - `"cleared"`: that record, then a null one.
      - `"bound-other"`: one record naming a second linked worktree of `git_repo`, created only for this value.
      - `"bound-subdirectory"`: one record naming a subdirectory of `linked_worktree`.
      - `"bound-symlink"`: one record naming a symlink to `linked_worktree`.
      - `"bound-missing-directory"`: one record naming an absolute, allowlisted path that does not exist.
      - `"missing"`: `transcript_state="missing"`.
      - `"unnamed"`: `transcript_state="unnamed"`.
    - `start` values:
      - `"session"`: the runner's default.
      - `"main"`: `git_repo`.
      - `"linked"`: `linked_worktree`.
      - `"linked-subdirectory"`: a subdirectory of `linked_worktree`.
      - `"missing-directory"`: an absolute path that does not exist.
      - `"empty"`: the empty string.
      - `"unset"`: `None`.
  - `_LOAD_PROVENANCE` and `_LINKED_HANDOFF_LOAD_PROVENANCE` (`:93-100`) take M4's provenance text.
  - Fifteen new `_ANNOUNCE_ARMS` rows. Each shell row carries `_SESSION_MEASURED_PROVENANCE_SENTENCE`, and each slash row carries `load-linked-handoff`'s reason and provenance.
    - Slash, command `SLASH_COMMAND_BARE`, each a linked handoff whose file names `this-worktree`:
      - `load-linked-handoff-bound-from-main`: transcript `bound`, start `main`.
      - `load-linked-handoff-bound-to-subdirectory`: transcript `bound-subdirectory`, start `main`.
      - `load-linked-handoff-bound-through-symlink`: transcript `bound-symlink`, start `main`.
      - `load-linked-handoff-started-in-subdirectory`: transcript `no-binding`, start `linked-subdirectory`.
    - Shell, M4's `start` reason:
      - `post-clear-cleared-linked-handoff`: linked, handoff, `this-worktree`, transcript `cleared`, start `main`, command `resume-context --cwd {root} {fixture}`. This is row 1's shape.
      - `post-clear-cleared-linked-brief`: the same, as a brief.
      - `post-clear-unbound-not-linked-started-in-linked`: main, handoff, no `--cwd`, transcript `no-binding`, start `linked`, command `resume-context {fixture}`.
    - Shell, M4's `binding` reason:
      - `post-clear-bound-elsewhere-not-linked`: main, handoff, no `--cwd`, transcript `bound`, start `main`, command `resume-context {fixture}`.
      - `post-clear-bound-to-another-worktree-linked`: linked, handoff, `this-worktree`, transcript `bound-other`, start `main`, command `resume-context --cwd {root} {fixture}`. The arm test also asserts that the second worktree's path appears in neither channel.
    - Shell, M4's `unknown` reason, each a handoff with command `resume-context --cwd {root} {fixture}` when linked and `resume-context {fixture}` when main:
      - `post-clear-unreadable-transcript-linked`: linked, `this-worktree`, transcript `missing`, start `linked`. Its control is `load-linked-handoff`, which has the same start and a readable transcript, so the pair shows an unreadable transcript never falls back to `CLAUDE_PROJECT_DIR`. Its arm test also asserts that the hook's stderr holds M2's `transcript unreadable` line.
      - `post-clear-no-transcript-path-linked`: linked, `this-worktree`, transcript `unnamed`, start `linked`.
      - `post-clear-unbound-start-unset-linked`: linked, `this-worktree`, transcript `no-binding`, start `unset`.
      - `post-clear-unbound-start-empty-linked`: linked, `this-worktree`, transcript `no-binding`, start `empty`.
      - `post-clear-binding-to-missing-directory-not-linked`: main, no `--cwd`, transcript `bound-missing-directory`, start `main`. Without M3's directory test, git reads that path as not linked and the row gets the slash route.
      - `post-clear-unbound-start-missing-directory-not-linked`: main, no `--cwd`, transcript `no-binding`, start `missing-directory`.
  - New `test_the_post_clear_inputs_never_change_an_existing_shell_arm`, parametrized over every shell-route arm whose `transcript` and `start` are the defaults: both channels stay byte-identical when rerun with transcript `missing` and start `unset` (row 12). The rerun's stderr also holds no `_lib_transcript_worktree_binding:` line, the transcript counterpart of `test_non_matching_path_never_invokes_git` (`:1142`).
- `claude/.claude/scripts/tests/test_resume_context_same_session.py`:
  - `_announced_command` gains `bindings` (default none) and `start_dir` (default `session_cwd`), and builds its payload and env through `post_clear_hook_inputs`, with the transcript under `sandbox.tmp_path`.
  - `_announced_and_scripted_routes` gains optional `bindings`, `start` and `clear_dir` sandbox attribute names, and runs the script in `clear_dir`, defaulting to the session's own directory. The existing parity table leaves them unset.
  - New `test_the_route_the_announce_hook_names_is_the_scripts_outcome_after_clear`, rows of (session, bindings, start, file target, `clear_dir`, route). Each row spells `clear_dir` from row 26's observed landing rather than computing it:
    - `worktree_a`, (`worktree_a`), `main_checkout`, `worktree_a`, `worktree_a`, `load`: the usual bound flow.
    - `worktree_a`, (`worktree_a`, none), `main_checkout`, `worktree_a`, `main_checkout`, `shell`: row 1's shape.
    - `main_checkout`, (), `worktree_a`, `none`, `worktree_a`, `shell`: the not-linked sibling.
    - `worktree_a`, (`worktree_b`), `worktree_a`, `worktree_a`, `worktree_b`, `shell`: the binding outranks the start directory (row 25).
  - Reuse `_write_pending_naming`, `_route_of_scripted_outcome`, `announced_route` and `SLASH_COMMAND_BARE`.
- `docs/hooks.md`, the `announce-resume-command.sh` entry (`:213-228`):
  - after the `_lib_linked_worktree_root` sentence, add "When it would otherwise name the slash form, it also predicts the directory `/clear` starts the next session in, from the payload's `transcript_path` (`_lib_transcript_worktree_binding`, `_lib.sh`) and `CLAUDE_PROJECT_DIR`. It names the shell route when that directory fails the same verdict or cannot be determined, a capped transcript read included."
  - "Known gaps:" at the end of `:213` becomes "Known gaps, except those of the post-`/clear` prediction, which only the hook header lists:". `docs/skills.md:43`'s pointer to this list then stays true unedited.
  - The list gains no bullet (M7).
- `docs/skills.md`, the `/resume-context` entry: after `:43`'s first sentence, add "Because the engineer runs the slash route after `/clear`, the announce names it only when the directory `/clear` would start the next session in passes the same lookup. The hook takes that directory to be the worktree the session holds an `EnterWorktree` binding to, or else the directory the session started in, so a session that reached its worktree by `cd` alone gets the shell route." `:41` and `:42` stay (row 20).
- `docs/scripts.md:566`:
  - after "has a name the hook accepts for the slash form", add ", and the hook expects `/clear` to keep the session in that worktree".
  - "The skill's comparison of `SESSION_TARGET:` with the anchored worktree is prose, because no mechanical source for the anchor exists." becomes "The skill's comparison of `SESSION_TARGET:` with the anchored worktree is prose, because the script has no mechanical source for the anchor. The announce hook's binding reader needs a hook payload's `transcript_path`, which the script does not receive."
- `docs/cursor-adapter.md`, § "Parity with Claude Code": after the worktree-lock paragraph (`:103`), add one paragraph, "After a `/handoff` or `/brief` write, the announce can name the shell route under Cursor where Claude Code names `/resume-context`. The Cursor bullet under Known gaps in the `announce-resume-command.sh` header states when [unverified: what Cursor supplies as `transcript_path` and `CLAUDE_PROJECT_DIR` was not checked]."
- `CHANGELOG.md`, the `[Unreleased]` section's `### Changed` list: one entry, "**`announce-resume-command.sh` names the `/resume-context` route only when it predicts that `/clear` keeps the session where the written file loads.** It predicts from the transcript's `worktree-state` record, a format Claude Code does not document, and from `CLAUDE_PROJECT_DIR`. A session that reached its worktree by `cd` alone, with no `EnterWorktree` binding, now gets the shell command with a reason. Sessions where the hook cannot predict that directory also get the shell command. The hook header's Known gaps name them. The change is live on `git pull`."

Projected diff: about 590 lines, about 420 of them in the three test files and `helpers.py`.

## Verification

1. Red, before any `_lib.sh` or hook edit: add the M6 test changes, then run each of these.
   - `scripts/venv-run.sh pytest claude/.claude/hooks/tests/test_lib_resume_context.py -k TranscriptWorktreeBinding`: every row fails, because the function does not exist yet.
   - `scripts/venv-run.sh pytest claude/.claude/hooks/tests/test_announce_resume_command.py`:
     - every slash arm, old and new, fails on the extended provenance (M4);
     - the eleven shell `post-clear-*` arms fail on a slash command, because today's hook announces the slash route for every `load` verdict with an accepted name;
     - `test_the_post_clear_inputs_never_change_an_existing_shell_arm` and every other existing test pass.
   - `scripts/venv-run.sh pytest claude/.claude/scripts/tests/test_resume_context_same_session.py -k after_clear`:
     - the row-1-shape row and the binding-outranks row fail with "the script served neither route", because the hook announces bare `/resume-context` and the script, run elsewhere, lists candidates;
     - the not-linked row fails with an announced `load` against a scripted `shell`;
     - the bound-flow row passes.
2. Rows that step 1 cannot turn red for their own reason, and what shows each can fail:
   - The four new slash arms differ from today's output only in provenance, because today's hook reads neither the transcript nor the start directory. `post-clear-cleared-linked-handoff` is the twin that shows the transcript read changes the route.
   - The subdirectory, symlink and start-subdirectory slash arms fail only under the raw-string comparison the Approach rejects, which no code does today.
   - The round trip's bound-flow row passes before the change, and its twin is the row-1-shape row.
   - `test_the_post_clear_inputs_never_change_an_existing_shell_arm` passes before the change. Its stderr assertion fails only if M3 runs on a shell verdict, and `post-clear-unreadable-transcript-linked`'s stderr assertion shows the line appears whenever M3 runs.
   - The lib rows for the whole-file scan, the last-record rule and the object guard fail in step 1 only because the function is missing. Each fails under the shortcut it targets: a `tail -n 200` window, taking a path from every record before the last, or a filter without the object test.
   - `claude/.claude/hooks/tests/test_continuity_glob_parity.py` imports `_run_hook_raw` (`:25`) and expects the slash form (`:165`). It stays green under the runner's defaults, and step 3 runs it.
3. Green, after the `_lib.sh` and hook edits: `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py`. `helpers.py` is a global trigger path, so the script widens to the full suite on its own.
4. `scripts/list-shell-files.sh | xargs -0 scripts/venv-run.sh shellcheck`.
5. `scripts/venv-run.sh ruff check claude/.claude/tests/helpers.py claude/.claude/hooks/tests/test_lib_resume_context.py claude/.claude/hooks/tests/test_announce_resume_command.py claude/.claude/scripts/tests/test_resume_context_same_session.py`.
6. Time the scan on this machine, in a `mktemp -d` scratch directory outside the repository:
   - Write a synthetic JSONL transcript of exactly 200 MB, with one bound `worktree-state` record near its end.
   - Record `type -P grep` and that grep's version line.
   - Time one `_lib_transcript_worktree_binding` call on the file. Expect exit 0 with the bound record's path printed.
   - An exit 1 whose stderr names status 124, 137 or 143 means the cap fired. The PR body then says the cap fired before 200 MB instead of giving a rate, and that row 41's threshold does not hold for that grep.
   - Otherwise give the measured rate in the PR body as a synthetic figure, naming the grep by its path and version, and say whether row 41's threshold holds for it.
   - Compare the measured threshold with the largest transcript file of this repository's own sessions on the implementer's account. Report only "well under" or "near", per `docs/private-project-redaction.md` § "This repository, one account". A "near" result goes in the PR body as a follow-up candidate: a tail-first scan that falls back to the whole file.
   - Delete the scratch directory in this step, once the figures are recorded.
7. Grep the changed files:
   - "one of four reasons" is absent from the hook header;
   - `worktree-state` appears in the hook header and in `_lib.sh`;
   - `_lib_transcript_worktree_binding` and "except those of the post-`/clear` prediction" appear in `docs/hooks.md`;
   - `announce-resume-command.sh` appears in `docs/cursor-adapter.md`'s "Parity with Claude Code" section;
   - `EnterWorktree` binding wording appears in `docs/skills.md`'s `/resume-context` entry;
   - "observed in one probe run" still appears in `docs/skills.md`;
   - "no mechanical source for the anchor exists" is absent from `docs/scripts.md`.

Not verified by this plan, per row 4:
- where `/clear` lands, which is observed, not documented (rows 3, 26);
- what `CLAUDE_PROJECT_DIR` holds under `claude --worktree`, the desktop app, the Cursor adapter, and a direct launch in a nested worktree (rows 8, 37);
- whether the payload's `transcript_path` holds this session's own records, current when the hook runs (rows 34-36);
- whether a documented binding source exists (row 32);
- the scan rate of FreeBSD grep and GNU grep (row 41).

A wrong guess toward the shell route still works (row 10). A wrong guess toward the slash route makes the script list candidates, print the shell command, or load a pending file that targets the directory `/clear` landed in (row 9). Three live checks follow the merge:
- The next handoff written by a session that entered its worktree with `EnterWorktree` from the main checkout should announce `/resume-context`, which confirms row 34.
- The next handoff written by a session launched directly in a nested worktree should announce `/resume-context`, which confirms row 37.
- The next handoff written after `/clear` by a session that inherited such a binding should announce `/resume-context`, which confirms row 35's inherited record.

## Out of scope

- **Same-session resume for a session without an active binding** (a `/resume-context` skill that calls `EnterWorktree`, a `SessionStart` hook on `clear`, or a nudge to re-run `EnterWorktree` when the `.cwd` sits in a worktree with no binding): each restores the slash route rather than naming a route that works, and the engineer selected binding detection over the nudge (row 24). They are follow-up candidates.
- **A script-side soft landing** (a bare run outside any worktree printing `SHELL_COMMAND:` for a single fresh file): the engineer selected binding detection over it (row 24), and the script already lists each candidate with its shell command (row 9).
- **The nudge's resume-route sentence** (row 21): the same prediction, but it already defers to the post-write message, and changing it re-pins a tested constant.
- **`resume-context-same-session.sh`, `resume-context/SKILL.md` and every existing `_lib.sh` function:** the script measures the directory it actually runs in after `/clear` (row 9), so only the hook's prediction is wrong. M2 adds one `_lib.sh` function and edits none. The brief also bars a broad `_lib.sh` refactor and merging the two resume scripts.
- **`docs/skills.md:41-42`:** they concern which `CLAUDE.md` and hooks load after `/clear`, which the new evidence does not address (row 20).
- **A documented source for the binding** (row 32): a follow-up if one turns up.
- **The hook's other Known gaps** (a drifted `.cwd`, the raw `--cwd` comparison, no-argument selection by the Bash `$PWD`, and the rest): the brief excludes them.
- **Removing `docs/hooks.md`'s restated copy of the existing Known gaps:** the brief excludes the hook's other Known gaps, so only the new gaps follow the header-only rule (M7).
- **A registration `timeout` for the hook in `settings.json`:** no PostToolUse registration there sets one (`claude/.claude/settings.json:594-666`), and every call M2 and M3 add runs under the 5-second cap (row 40). A value below the capped worst case would cancel the hook and drop the announce.
- **The continuity-file glob and the path allowlist:** the brief excludes them.
- **The prior plans that record the earlier probe** (`.claude/plans/same-session-handoff-resume.md`, `.claude/plans/resume-route-deterministic.md`): preserved records under CLAUDE.md Scope discipline Axis 3.
- **A controlled probe of where `/clear` lands:** the engineer chose to proceed without one (row 4).
