# Recognize the harness's worktree lock format in the worktree guard

## Context

Goal: let an `isolation: worktree` subagent use `Edit`, `Write` and `git` writes inside its own harness-created worktree, by teaching `_lib_worktree_lock_pid` the harness's lock-reason format, without letting a second Claude Code process write there beyond the accepted gaps under Critical files. This is the first of two PRs; the second reworks the unparseable-lock deny text.

Ask: GH-1621 ("Worktree guard denies Edit/Write in harness-created isolated worktrees (lock reason format not recognized)"), whose "Proposed fix" section is the requested change; the session was started with `/plan-it 1621`. Narrowed for this PR by the engineer's selected label "Split now", the answer to a question that named splitting into smaller PRs, and ordered by their selected label "Harness arm first (Recommended)", the answer to a question that asked which half this PR carries.

Why now: state 2 ("lock reason does not name a process") fires on every harness-isolated worktree. Its text points the agent at `git worktree unlock`. That command would strip a live agent's lock. `code-writer` changes files only through Edit and Write (`claude/.claude/agents/code-writer.md:23-27`) and leaves git to its parent (`:35-36`), so an isolated `code-writer` has no write path that keeps the harness lock.

Intended outcome: a harness lock whose PID is the caller's own PID is treated as the caller's own lock in both the file-writes and git-writes arms. A foreign live PID, a dead PID, and a session-keyed (Cursor) caller still deny. The accepted limits on that rule are the four known-gap bullets under Critical files, which are their single home.

Scope of this plan: this PR delivers the harness-lock arm, and its body says "Part of GH-1621". The deny-text change (the state-2 reword and its flipped tests, reusing the deferral constant this PR defines) is a follow-up PR from main after this one merges, and that PR closes GH-1621. The architect's consult recommended this order because the deny-text PR alone would remove the `git worktree unlock` path a harness-isolated agent uses today, with no replacement until the arm lands. The engineer's answers behind the split and the order are ledger rows 37 and 38.

Evidence gathered this session: `_lib_worktree_lock_pid` (`claude/.claude/hooks/_lib.sh:3933`) matches only `^locked claude-code pid N( session ID)?$`. `_lib_worktree_lock_is_mine` (`_lib.sh:4074`) already accepts an empty-session lock on a PID match. `_lib_worktree_reclaim_dead_lock` (`_lib.sh:4031`) deletes a lock only when its content equals the hook's own format. No harness-written lock file exists on this machine to copy the exact bytes from; the format is recorded in the issue text and in `.claude/plans/reviewer-agent-worktree-isolation-prose.md:339-348`. That record gives no bytes and no PID-equality observation, so Phase 0 still observes the actual bytes.

## Approach

`_lib_worktree_lock_pid` gains one exact-shape arm for the lock reason Claude Code writes on an `isolation: worktree` subagent's worktree, so the guard's existing PID rule treats that lock as held by the Claude Code process it names. A dead holder's deny defers to the engineer unless the lock still holds the guard's reason for the holder diagnosed dead. Phase 0 observes the real lock before any code, and Phase 2 runs the final guard and both hooks against a real lock before merge. Neither runs this branch's guard in a hook the harness spawns, and the known-gap bullets under Critical files record that scope (row 41).

**Behavior against the merge-base.**
Each outcome below holds within the limits the four known-gap bullets under Critical files record.
- A harness lock naming the caller's own PID: denied before with the state-2 text, which names `git worktree unlock`. Allowed after in both hooks and on both git-writes paths, with no write to the lock and no fresh-lock note.
- An isolated subagent whose own worktree's harness lock names a PID other than the one its hook resolves (the third `Harness lock:` known-gap bullet): denied before with the state-2 text, whose `git worktree unlock` unblocked it (row 2). Denied after by a deny that names the lock's PID and not `git worktree unlock`.
- Another caller in that Claude Code process, such as the parent session or a sibling subagent: denied before, allowed after (row 11).
- A harness lock naming another live PID: denied before and after. After, the text is the existing "already in use by a live Claude Code session (pid N)" deny.
- A harness lock naming a dead PID: denied before and after. After, the deny names the PID and ends with the deferral instruction. The first such call also leaves a `claude-evicted-lock-<N>-nosession` claim file (row 13).
- A Cursor conversation against a harness lock naming a live PID: denied before and after. After, it gets the live-holder deny that defers to the engineer.
- A guard lock whose holder is dead and whose reclaim failed: unchanged while the lock still holds the reason diagnosed dead, so a spent claim keeps its `git worktree unlock` advice (row 16). When the lock changed or vanished after diagnosis, the deny now defers to the engineer (rows 15, 48). Its old `git worktree unlock` advice pointed at a live lock swapped in, at the caller's own fresh lock, or at no lock.
- The session-keyed live-holder deny: byte-identical, which a new full-text test pins before and after the `_lib.sh` edit (row 20).
- A harness reason in any other shape, a truncated guard lock and a hand-set reason: unchanged. Each still gets the state-2 deny naming `git worktree unlock` until the follow-up PR rewords it (row 44).

**Rollback:** revert this PR and `git pull`. Once the follow-up has merged, revert it first (row 40). A symptom that calls for it is an isolated subagent denied in its own worktree by a worktree-lock deny that names a PID.

**Alternatives set aside.**
- A loose `pid <N>` match anywhere in the reason. An unrelated reason that mentions a pid would read as a Claude lock, which the parser's full-reason rule exists to prevent (`_lib.sh:3926-3928`).
- Keying a harness lock on the payload `agent_id`. Whether it equals the lock's `agent-<id>` is unverified, a Bash call cannot observe it, and the PID rule already admits the isolated subagent for the observed dispatch mode, under the gap the engineer accepted (row 11).
- Comparing the lock's `start` field with `ps -o lstart=`. The field's format is unverified (G1), and the engineer's answer records the PID-reuse gap instead (row 17).
- Reclaiming or rewriting a dead harness lock. Either one changes a lock the harness owns (G1).
- A third field in the parser's output naming the lock's format. Every caller splits the output with `read -r pid session_id`, which would fold the field into the session id (row 5).
- Changing `_lib_worktree_lock_is_mine`'s code. An empty session_id already sends a lock to its PID rule (row 9), so only its header changes, to name the harness lock.
- Leaving the session-keyed deny's literal beside the new constant until the follow-up merges. The instruction would then have two homes in `_lib.sh`, which the single-source rule forbids (row 22).
- Routing `_lib_worktree_acquire_lock`'s `noclobber` write through the new helper. That write always carries a session field, and the arm needs no change to it (`CLAUDE.md` § "Working Style", Scope discipline Axis 4).
- Changing `_worktree-lib.sh`. It already reads `pid N` from any reason (row 6).
- A post-merge smoke in an `isolation: worktree` agent, to run this branch's guard in a hook the harness spawns. The follow-up does not wait on it (row 47), so its pass would gate nothing. A failure would show only what the first isolated dispatch after merge shows, and the **Rollback** line names that symptom.
- Shipping the deny-text change first. The engineer chose this order (row 38).

**Root problem:** `_lib_worktree_lock_pid` parses only the guard's own lock reasons, so the guard denies every Edit, Write and git write in a worktree whose lock Claude Code wrote for an `isolation: worktree` subagent.

**Givens:**
- **G1.** Claude Code's harness, not this repo, writes the lock on an `isolation: worktree` subagent's worktree, and any Claude Code release can change its reason. Reason: Anthropic owns the harness. [unverified: the format is known only from GH-1621's text and the in-repo record cited under Context, neither of which holds the bytes, and Phase 0 captures a real lock]
- **G2.** Both worktree gates are tiered `cooperative, irreversible`, so they guard an agent that makes honest mistakes rather than one attacking the gate, and a gate change is never justified by false-positive cost alone. Reason: the tier rule lives in `CLAUDE.md` § "Hook threat model", outside this plan. [verified: `require-worktree-for-file-writes.sh:3`, `require-worktree-for-git-writes.sh:3`]
- **G3.** `git worktree unlock` removes a lock whatever process wrote it. Reason: git owns that command. [unverified at runtime: `_lib.sh:4122-4123` records it as verified empirically, and `docs/design-decisions/auto-clear-dead-pid-worktree-lock.md:19` says `unlock` has no ownership check]

**Per-mechanism ledger:**
- **M1** (anchors: root, row1, row2, row3, row4, row5, row6, row7, row8, row9, row11). One exact-shape `elif` in `_lib_worktree_lock_pid` prints a harness lock's PID with an empty session_id, so `_lib_worktree_lock_is_mine`'s existing PID rule decides its holder and no caller changes.
- **M2** (anchors: row12, row13, row14, row15, row16, row17, row18, row48). The dead-holder deny names `git worktree unlock` only while the raw lock still holds the guard's own reason for the holder diagnosed dead, which is the lock the reclaim would have removed itself. The check uses the helper the reclaim's expected reason also uses. Every other dead-holder deny, an absent lock's included, ends with the deferral instruction.
- **M3** (anchors: row19, row20, row21, row22, row23). One `_lib.sh` constant holds the deferral instruction, and both denies that defer take it through a `%s`. A full-text test pins the session-keyed deny before and after the edit, so its byte-identical claim has evidence.
- **M4** (anchors: row11, row13, row14, row17, row30, row31, row32, row33, row35, row36, row40, row41). Known-gap bullets in the guard header record each accepted gap where the guard's next reader looks: same-process access, harness-lock PID reuse, the scope in which the lock's PID was observed to name the subagent's host and the claim-file residue. The README and CHANGELOG record the change for the people who use the hooks, state the positive rule, and point at those bullets instead of restating a gap.
- **M5** (anchors: row4, row10, row24, row25, row26, row27, row28, row29, row34, row49, row50, row51, row52). Tests cover each layer: parser rows with near-misses, per-row controls and mutation checks, guard rows on the first read and the reread, hook rows on each arm and both git-writes paths, and Cursor rows at the guard and through both gates.
- **M6** (anchors: row1, row3, row7, row8). Phase 0 observes the real lock and PID before any code. Two lighter primitives fail, because both restate the recorded shape (GH-1621 and the in-repo record) instead of observing it (G1): a builder-made lock in the tests, and a scratch worktree locked by hand with `git worktree lock --reason`.
- **M7** (anchors: row41, row42, row45, row46, row47). Phase 2 runs the final guard and both hooks against a real harness lock before merge. Two lighter primitives fail: the tests use synthetic locks (G1), and Phase 0 runs before the code exists. No step runs this branch's guard in a hook the harness spawns, and the third `Harness lock:` known-gap bullet under Critical files records that scope (row 41). The follow-up waits on this PR's merge alone (row 47).
- **M8** (anchors: row37, row38, row39, row40, row43, row44, row53). This PR ships in the scope and order Context gives, with one `code-writer` dispatch, and the **Rollback** line above undoes it.

**Assumption ledger:**
1. GH-1621 gives the reason the harness writes as `claude agent agent-<id> (pid <N> start <date>)`. `.claude/plans/reviewer-agent-worktree-isolation-prose.md:339-348` records the same shape as a second in-repo source. [unverified: rests on G1, this revision did not reread the ticket, and that record gives no bytes and no PID-equality observation, so Phase 0 still observes the actual bytes]
2. `_lib_worktree_lock_pid` returns 2 for that reason. The guard then gives the state-2 deny at its reread. Every Edit, Write and git write in a harness-isolated worktree is therefore denied today while the harness lock stands. After the `git worktree unlock` the deny advises, which no hook blocks (row 19), the guard acquires its own lock and allows. [verified: `_lib.sh:3949`, `:3960-3962`, `:4286-4290`, `:4302-4328`]
3. `git worktree list --porcelain` prints such a reason unquoted, as `locked <reason>`. [unverified: not run; Phase 0 stops on a quoted line]
4. The arm accepts a PID only as `[1-9][0-9]*` and a `start` only when its first character is not whitespace. The guard compares PIDs as strings, so a leading-zero PID could never match its caller, and no Claude Code process holds PID 0. [verified: `_lib.sh:4079` for the string comparison] [unverified: that no Claude Code process holds PID 0, which is not checked]
5. The guard and `_lib_worktree_acquire_lock` are `_lib_worktree_lock_pid`'s only callers, and each splits its output with `read -r pid session_id`. [verified: a grep of `claude/` shell files for `_lib_worktree_lock_pid "` finds `_lib.sh:4006`, `:4286` and `:4315`, each read on the next line]
6. The worktree scripts' own lock readers already take `pid N` out of any reason. [verified: `_worktree-lib.sh:231`, `:500`]
7. A hook's caller PID is the live Claude Code main process above it, so an isolated subagent, its parent session and its sibling subagents resolve one PID. [unverified at runtime: stated at `_lib.sh:3860-3861` and `:3871-3875`; Phase 0 resolves it from a Bash call inside an isolated agent, and no step resolves it in a hook the harness spawns (row 41)]
8. The harness lock's `<N>` equals that resolved PID for a foreground `isolation: worktree` dispatch. [unverified: Phase 0 compares the two and stops on a mismatch]
9. A parsed lock with an empty session_id is the caller's exactly when its PID equals the caller's and the caller is not session-keyed, and an allowed call writes nothing. [verified: `_lib.sh:4078-4080`, `:4288-4290`]
10. A session-keyed (Cursor) caller skips the PID rule, so a harness lock is never its own. [verified: `_lib.sh:4079`, `:4264-4273`]
11. Ownership stays keyed on the PID, so the parent session and sibling subagents can write in an isolated subagent's worktree. [engineer-verified: "I think I accept this gap."]
12. A foreign live harness lock survives the guard's `noclobber` write attempt and gets the existing live-holder denies. [verified: `_lib.sh:4003`, `:4330-4335`]
13. Once the arm parses a dead harness lock, the reclaim writes a `claude-evicted-lock-<N>-nosession` claim, finds the raw lock unequal to `claude-code pid <N>`, removes nothing and returns 1. The dead-holder deny's current text then names `git worktree unlock`. [verified: `_lib.sh:4033-4043`, `:4339-4340`]
14. The guard cannot confirm that a dead-looking harness lock has no live agent behind it. `kill -0` reads another user's live process as dead. [verified: `_lib.sh:4130`] The lock's PID is known to name the agent's host for one foreground dispatch mode at most. [unverified: row 8]
15. A reclaim that finds a lock swapped in after diagnosis, or whose confirm reread fails after it rewrote the caller's own lock, also reaches the dead-holder deny. Its current text names `git worktree unlock` in both cases. [verified: `test_lib_worktree_collision_guard.py:772`, `:1679`; `_lib.sh:4138-4145`]
16. A guard lock whose claim is already spent still holds the reason diagnosed dead when the deny runs. [verified: `test_lib_worktree_collision_guard.py:1536`, `:1563`; `test_lib_cursor_identity.py:1413`]
17. A dead holder's harness lock gets a deny that defers to the engineer, and PID reuse on a harness lock is recorded as a named known gap. [engineer-verified: "Defer text + record reuse gap (Recommended)"] The guard therefore leaves the `start` field uncompared. [unverified: this plan's reading of "record" as leaving the gap open]
18. The dead-holder deny's check for the guard's own reason goes through a helper the reclaim's expected reason also uses. [engineer-verified: "Keep the helper form"]
19. No hook blocks `git worktree unlock`, so the deferral instruction is advice. [verified: `_lib.sh:5061`; `require-worktree-for-git-writes.sh:384-386`] The stowed `permissions.allow` names no `git worktree` rule, so the permission prompt is the only other layer. [verified: a grep of `claude/.claude/settings.json` for `git worktree` finds nothing] Whether that prompt appears depends on the permission mode. [unverified: harness behavior, as the round-3 CISO review states it]
20. The session-keyed live-holder deny already ends with the deferral instruction's exact text, and no test pins that deny's whole text. [verified: `_lib.sh:4332`; `test_lib_cursor_identity.py:1298-1309`; a grep for "held by a live process" outside `.claude/plans/` finds `_lib.sh:4332`, `docs/cursor-adapter.md:174` and `:176`, an unrelated docstring at `test_review_ledger_script.py:4538`, and a heading at `test_cursor_adapter_gate_matrix_generated_entries.py:233`]
21. `docs/cursor-adapter.md:176` quotes that deny and stays true, because its output is byte-identical. [verified: `docs/cursor-adapter.md:176`]
22. The single-source rule names no exception that covers a second copy of the instruction in `_lib.sh`. [verified: `claude/.claude/CLAUDE.md` § "Engineering Judgment"]
23. The whole fix keeps the shared `_LIB_WORKTREE_LOCK_DEFER_TO_ENGINEER` constant, the session-keyed `printf` edit, the state-2 reword and the four test flips. [engineer-verified: "Full architect design"] This PR carries the constant and the `printf` edit, and the follow-up carries the reword and the flips. [unverified: this plan's placement. The consult, as the dispatching session relayed it, put the `printf` edit in the follow-up, and row 22 moves it here]
24. The deferral phrase is fixed text the guard emits, asserted in four test files, so it gets one home in `conftest.py`, spelled out and not read from `_lib.sh`. [verified: `claude/.claude/CLAUDE.md` § "Engineering Judgment"; `test-conventions/SKILL.md` § "6. Test data"] All four files already import from `conftest.py`. [verified: `test_lib_worktree_collision_guard.py:22`, `test_require_worktree_for_file_writes.py:20`, `test_require_worktree_for_git_writes.py:23`, `test_lib_cursor_identity.py:65`]
25. A test body passes the builder every value its assertions depend on, and a builder default is a stand-in the scenario does not depend on. The regex's classes are what every harness-lock test exercises, so the defaults keep the captured value's character structure. [verified: `test-conventions/SKILL.md` § "6. Test data"]
26. A guard-level test seeds a session first, or the guard denies on identity before it reads the lock. [verified: `_lib.sh:4257-4260`; `test_lib_worktree_collision_guard.py:1188`]
27. `_install_porcelain_counting_git` writes its rewrite at the first porcelain read and returns that call's pre-rewrite output, so the guard's write fails and its reread sees the rewritten lock. [verified: `test_lib_worktree_collision_guard.py:218-265`, used that way at `:596-603`]
28. The guard's live-holder denies and its new dead-holder deferral name no path, but the file-writes hook's deny also names the target path. A check for `unlock` therefore runs on the guard's own stdout only. [verified: `_lib.sh:4332-4334`; `require-worktree-for-file-writes.sh:162`]
29. The whole fix keeps the `conftest.py` text constants, about ten literal conversions and the Cursor harness-lock test. [engineer-verified: "Full plan scope"] This PR carries `_DEFER_TO_ENGINEER_TEXT` and the Cursor harness-lock tests, and the follow-up carries `_GIT_WORKTREE_UNLOCK_TEXT` and its conversions. [unverified: this plan's placement, following rows 34 and 38] This PR also adds `_live_claude_session_deny_text` and its two conversions, which the label did not name. [unverified: this plan's addition, following row 52]
30. The whole fix keeps the `README.md:300` sentences and a `CHANGELOG.md` `[Unreleased]` entry. [engineer-verified: "Keep both"] This PR carries the README sentences and the harness arm's CHANGELOG bullet, and the follow-up carries its own deny-text bullet. [unverified: this plan's placement, following rows 34 and 38]
31. `README.md:300` is the README's one account of the guard's locks, and it says a dead holder's lock is reclaimed with no human in the loop. [verified: `README.md:300`]
32. A bug fix gets an `[Unreleased]` `### Fixed` bullet with **Cause:** and **Behavior:** sub-bullets. [verified: `CHANGELOG.md:5`, `:997-1004`]
33. The git-writes header's dead-PID bullet describes a spent claim on the guard's own lock, whose deny still names `git worktree unlock`, so it stays accurate. [verified: `require-worktree-for-git-writes.sh:99-105`]
34. The Cursor harness-lock tests, the `README.md:300` sentences and the harness arm's CHANGELOG bullet ship with the harness arm. [engineer-verified: "Yes, follow-up (Recommended)"] With row 38 that is this PR. The question this label answered named the harness-arm PR as the follow-up. [unverified: the dispatching session's account of that question]
35. `docs/design-decisions/auto-clear-dead-pid-worktree-lock.md:7` quotes the dead-holder deny as it read on the date at `:3`, so it is a preserved record. [verified: that file; `CLAUDE.md` § "Working Style", Scope discipline Axis 3]
36. `docs/hooks.md:159` and `require-worktree-for-file-writes.sh:10-11` say the guard denies a *different* live session, which already overstates for a guard lock naming the caller's PID. [verified: those lines; `_lib.sh:4194-4197`]
37. This plan delivers the harness arm alone, and the deny-text change follows as its own PR. [engineer-verified: "Split now"]
38. The harness arm ships first. [engineer-verified: "Harness arm first (Recommended)"] The tag covers only the order.
39. The reason Context gives for this order. [unverified: the architect consult's inference from the code, relayed by the dispatching session, not run]
40. The **Rollback** line is complete. An allow writes nothing, and edits under `claude/.claude/` go live on `git pull`. The only residue is a `nosession` claim file in a dead harness lock's admin directory, which goes when that worktree is removed. [verified: `_lib.sh:4288-4290`, `:4033-4037`; `CLAUDE.md` § "Working in this repo"; `docs/design-decisions/auto-clear-dead-pid-worktree-lock.md:22`] The follow-up reverts first, because it uses this PR's constant. [unverified: the follow-up is not yet written]
41. The harness runs the stowed hooks, which carry this branch's code only once it merges and is pulled, so no step of this plan runs this branch's guard in a hook the harness spawns. [verified: `CLAUDE.md` § "Working in this repo"]
42. A hook in a repo with no worktree marker allows without the guard, so a Phase 2 allow shows nothing unless the same hook denies a main-tree target in the same run. [verified: `test_require_worktree_for_file_writes.py:26-29`, `:36-39`]
43. Four files this PR grows have exact-ceiling rows, and their check fails unless each row equals its file's physical line count. [verified: `code-file-size-exceptions.toml:3`, `:43-44`, `:140-141`, `:150-151`, `:211-212`; `docs/design-decisions/code-file-line-limit.md:47-50`]
44. Until the follow-up merges, a harness reason the arm does not match, including one a later Claude Code release writes (G1), still gets the state-2 deny naming `git worktree unlock`. GH-1621 stays open to track it, because only the follow-up's body closes the issue (Context). [verified: `_lib.sh:4325-4328` for the deny text]
45. The guard gives the state-2 deny only when its reread finds a lock reason `_lib_worktree_lock_pid` does not parse, and that function reads only the worktree path and porcelain text it is passed, never the caller. No caller a hook resolves can therefore turn a lock of the arm's shape into the state-2 deny. [verified: `_lib.sh:3933-3965`, `:4315`, `:4325-4328`]
46. The follow-up's only behavior change is the state-2 reword (Out of scope), and a reason a later Claude Code release writes can reach state 2 at any time after merge (row 44). [unverified: the follow-up is not yet written]
47. The follow-up's precondition is this PR's merge alone, as Context gives it, and no observation after the merge gates it, because no caller can turn a lock of the arm's shape into the state-2 deny it rewords (row 45), and no run after merge can rule out a later reason that reaches it (row 46). [unverified: this plan's inference from rows 45-46]
48. A lock removed between the diagnosis read and the reclaim reads as empty in the reclaim's compare, so the reclaim removes nothing and returns 1. [verified: `_lib.sh:4043`] The deny's own read of the absent file then falls back to empty, which equals no guard reason, so the deny defers. [unverified: the planned `raw_lock` fallback, which the absent-lock row pins]
49. The suite runs under `-n auto`, so each parametrize value must be the same in every worker process. A runtime PID differs per process, and a fixture or a fixture's path cannot be a parametrize value. Rows are therefore string labels that the body resolves, as `test_require_worktree_for_git_writes.py:1051-1058` resolves `live_pid`. [verified: `pyproject.toml:24`; that precedent] A collection whose test ids differ across workers fails. [unverified: xdist behavior, as the round-3 SDET review states it, not run]
50. The guard's read-only fast path reads porcelain once, and a fallback through a failed write reads it twice, so only a read count tells them apart. [verified: `test_lib_worktree_collision_guard.py:954-974`]
51. `run_hook_context` returns `None` for any payload without `additionalContext`, a deny's included, so a hook-level allow also needs `run_hook(...) == "allow"`. [verified: `claude/.claude/tests/helpers.py:742-745`]
52. `live Claude Code session (pid N)` is fixed text the guard emits. The guard test file already asserts it twice, and this PR's hook rows add it to two more files, so it gets one home in `conftest.py` by row 24's rule. [verified: `test_lib_worktree_collision_guard.py:1097`, `:1119`] The whole-output snapshot at `test_lib_cursor_identity.py:577` also holds it and stays a snapshot. [verified: `test_lib_cursor_identity.py:575-580`]
53. This plan proceeds at its projected size of about 430 changed lines, above the 400 threshold, in one PR. [engineer-verified: "Proceed anyway"] The question named the 430 estimate and the 400 threshold and offered a further split. It did not cover any later growth, so a real count of 400 or more is reported to the engineer before commit, as the `Projected diff:` line says.

## Critical files

Phase 0 runs first and edits no file. One `code-writer` dispatch then makes every edit below, because the tests, the `conftest.py` builder and the parser arm all take their shape from Phase 0's capture. The dispatch prompt carries Phase 0's recorded shape and Claude Code version. Inside the dispatch the order is:
1. The `conftest.py` and test edits.
2. The red run (Verification 1).
3. The `_lib.sh` edits, then the mutation checks (Verification 2).
4. The green run (Verification 3).
5. The `README.md`, `CHANGELOG.md` and size-table edits.

The session runs Verification 4-8 after the dispatch returns, because the `code-writer` charter allows only narrowly-scoped checks on what it changed (`code-writer.md:37-39`).

**Phase 0, before any code.** The session dispatches one `general-purpose` agent with `model: sonnet` and `isolation: "worktree"`, and moves no worktree anchor while it runs. The agent changes no file, so its worktree holds nothing to keep. It runs each step as its own single-statement Bash call:
1. `git rev-parse --path-format=absolute --git-dir`, then `od -c <that dir>/locked`.
2. `git worktree list --porcelain`, keeping its own record's `locked` line.
3. `bash -c '. "$1" && _lib_resolve_claude_pid' _ <this branch's worktree>/claude/.claude/hooks/_lib.sh`.
4. `ps -o pid=,comm=,lstart= -p <the lock's pid>`.
5. `claude --version`.
6. `command -v bash`, then `bash -c 'printf "%s\n" "$BASH_VERSION"'`.

Phase 0 stops on any of these, and the session reports to the engineer and writes no code:
- No `locked` line or `locked` file exists.
- The line is quoted, names no pid, or does not match the arm's regex below.
- The lock's PID differs from the resolved PID.
- The resolver fails.
- A hook or the harness refuses a step. The session relays the refusal verbatim and never re-dispatches a reworded probe.

Once the agent returns, the session runs `git worktree list` and reports any leftover `agent-*` worktree to the engineer, who decides whether to remove it. The PR body records the line's shape, the `start` field's character structure, whether the lock's `start` value equals the `ps -o lstart=` output for the lock's PID (byte for byte, or after what normalization), the PID equality, the lock process's `comm` and the Claude Code version, with placeholders for every captured path, id, PID and timestamp.

- `claude/.claude/hooks/_lib.sh`:
  - In `_lib_worktree_lock_pid`, after the guard-format match (`:3949-3952`), an `elif` on `^locked\ claude\ agent\ agent-[A-Za-z0-9_-]+\ \(pid\ ([1-9][0-9]*)\ start\ [^()[:space:]][^()]*\)$` sets `pid="${BASH_REMATCH[1]}"` and leaves `session_id` empty (row 4).
  - Its header gains one sentence after the guard's two shapes (`:3916-3921`): It also reads `claude agent agent-<id> (pid <N> start <time>)`, the reason Claude Code writes on an `isolation: worktree` subagent's worktree, and prints `<N>` with an empty session_id. Its return-2 clause (`:3924-3925`), "isn't that exact shape", becomes "isn't one of those exact shapes".
  - Above `_lib_worktree_reclaim_dead_lock` (`:4018`), `_lib_worktree_guard_lock_reason PID [SESSION_ID]` prints `claude-code pid <PID>`, followed by ` session <SESSION_ID>` when one is given. Its one-line comment: Prints the reason a guard-written lock holds for PID and SESSION_ID. The reclaim's `expected_reason` (`:4039-4040`) comes from it (row 18).
  - Beside `_LIB_WORKTREE_LOCK_KEYING_SESSION` (`:4049-4052`), `_LIB_WORKTREE_LOCK_DEFER_TO_ENGINEER="ask the engineer in chat, and do not unlock it yourself"`, under a three-sentence comment, whose evidence is row 19: The instruction that ends every worktree-lock deny that defers to the engineer. No hook blocks `git worktree unlock`, so this is advice. The permission prompt, which varies with permission mode, is the only other layer.
  - `_lib_worktree_lock_is_mine`'s header line "An old-format lock with no session_id matches by PID alone." (`:4073`) becomes: A lock with no session_id, an old-format guard lock or a harness lock, matches by PID alone.
  - The session-keyed live-holder `printf` (`:4332`) takes the constant through a `%s`, with byte-identical output.
  - The dead-holder deny (`:4338-4341`) declares `local raw_lock`, as the guard declares `acquire_status` (`:4302`). It reads the raw lock with `raw_lock=$(_lib_capped cat "$wt_git_dir/locked" 2>/dev/null) || raw_lock=""`. When `raw_lock` equals `_lib_worktree_guard_lock_reason "$locked_pid" "$locked_session_id"`, it prints its current text, `git worktree unlock` included. Otherwise it prints `this worktree is locked by pid %s, which is no longer running, and could not be cleared automatically — %s` with the PID and the constant. The comparison's one-line comment: Unlock advice only for the guard's own lock still naming the holder diagnosed dead, which the reclaim would have removed itself.
  - In the guard header (`:4118-4121`), "before falling back to today's manual-unlock deny" becomes: before falling back to a deny. That deny names `git worktree unlock` only while the lock still holds the guard's reason for the holder diagnosed dead, and otherwise defers to the engineer.
  - In the known gap on the reclaim's collapsed exit codes (`:4138-4145`), the clause "which could mislead a user into running `git worktree unlock` and stripping their own freshly-written lock" becomes its own sentence: That deny defers to the engineer, because the rewritten lock no longer holds the reason diagnosed dead.
  - In the known gap on an interrupted reclaim (`:4155-4159`), "the deny-plus-manual-unlock fallback" becomes "the deny fallback", because the bullets below add failure modes whose deny defers.
  - In the known gap on a process whose PID equals the lock's (`:4197-4198`), "The lock records no process start time" becomes "The guard's own lock records no process start time".
  - Four known-gap bullets follow that one:
    - Harness lock: it records no session_id, so every caller the guard resolves to the lock's PID is its holder. That covers the isolated subagent, its parent session and its sibling subagents. It also covers a descendant Claude Code process whose own registry entry is not confirmed, because the PID resolution falls through to the nearest confirmed ancestor.
    - Harness lock: the guard does not compare its `start` field with the process's start time. A later Claude Code process that reuses its exited holder's PID is its holder until someone clears the lock by hand.
    - Harness lock: the guard assumes it names the Claude Code process that hosts the isolated subagent. That equality was observed from a Bash call inside one foreground `isolation: worktree` dispatch on Claude Code <the version Phase 0 recorded>. A hook the harness spawns is assumed to reach the same process through `_lib_resolve_claude_pid`'s ancestor walk. Wherever the lock names a process other than the one the hook resolves, the subagent is denied.
    - Harness lock: the guard never removes a dead holder's lock, because it never holds the reason the guard writes. The first call that finds it dead leaves a `claude-evicted-lock-<pid>-nosession` claim file beside it.
- `claude/.claude/hooks/tests/conftest.py`, beside `_worktree_lock_reason` (`:159`):
  - `_DEFER_TO_ENGINEER_TEXT = "ask the engineer in chat, and do not unlock it yourself"`, and `_live_claude_session_deny_text(pid)`, which returns `f"live Claude Code session (pid {pid})"` (row 52). Both sit under one comment: Fixed text the worktree guard's denies emit, spelled out rather than read from `_lib.sh`.
  - `_build_harness_lock_reason(pid, *, agent_id=..., start=...)` returns `f"claude agent agent-{agent_id} (pid {pid} start {start})"`. Its defaults copy the separators and character classes Phase 0 recorded, with stand-in digits and letters, never the captured values (row 25). Its docstring names the Claude Code version Phase 0 recorded. The `build` prefix keeps it apart from `_worktree_lock_reason`, which reads a lock.
- `claude/.claude/hooks/tests/test_lib_worktree_collision_guard.py`:
  - The `conftest` import (`:22`) adds `_DEFER_TO_ENGINEER_TEXT`, `_build_harness_lock_reason` and `_live_claude_session_deny_text`. A file-local `_names_unlock_outside_the_deferral(text)` returns whether `"unlock"` is in `text.lower()` once `_DEFER_TO_ENGINEER_TEXT` is removed (row 28).
  - The assertions at `:1097` and `:1119` take `_live_claude_session_deny_text(live_pid)` in place of their literal (row 52).
  - `_install_porcelain_counting_git` (`:218`) gains `remove_lock: bool = False`. When it is true, the counted call at `lock_rewrite_at_read` deletes WT_PATH's `locked` file in place of writing LOCK_REWRITE and needs no LOCK_REWRITE, so the rewrite block (`:243-254`) is built when `remove_lock` is true or LOCK_REWRITE is given. That call still returns the output it captured before the deletion, as a rewrite does by default (`:245-246`), so the guard's reread sees the dead lock. The docstring describes the option in one sentence.
  - In `TestWorktreeLockPid` (`:1753`):
    - A positive row passes `pid`, `agent_id` and `start` in the test body and expects exit 0 and stdout `"<pid> "`.
    - One parametrized near-miss test expects exit 2 and empty stdout on every row. A row that varies a builder field passes that parameter, and any other row makes one edit to the builder's output. Each row first runs a control, the builder's output for the body's base pid with every other field at its default, and expects exit 0, so no row passes on a base the arm rejects. The rows:
      - No `start` field.
      - A non-numeric pid (`42x`).
      - Text after the closing paren.
      - No `agent-` prefix.
      - No parentheses.
      - An empty id.
      - An id with a character outside the class (`.`).
      - A trailing space.
      - A trailing `\r`.
      - The whole reason in double quotes.
      - A whitespace-only `start`.
      - A parenthesis inside `start`.
      - A leading-zero pid (`0042`).
      - Pid `0`.
    - A three-record row puts harness-locked worktrees before and after a harness-locked target, each with its own pid, and expects the target's pid with an empty session_id.
  - In `TestCollisionGuardBranches` (`:933`), a harness lock naming `os.getpid()` allows with empty stdout under one seeded session, and again after `_seed_session` reseeds another. Both calls run under `_install_porcelain_counting_git`, whose counter reads 1 after the first call and 2 after the second, so each call took the read-only fast path (row 50). The lock's bytes stay unchanged (`_locked_file_bytes`), and no claim file appears (row 11).
  - In `TestCollisionGuardRereadRace` (`:461`), two tests have `_install_porcelain_counting_git` write `_build_harness_lock_reason(<pid>)` at the first read (row 27). Each asserts the lock's bytes equal to the rewrite, no claim file and a counter of 2:
    - With `os.getpid()`, the guard exits 0 with empty stdout.
    - With `live_pid`, the guard exits 1, stdout carries `_live_claude_session_deny_text(live_pid)`, and stdout names no `unlock` (`_names_unlock_outside_the_deferral`).
  - In `TestDeadLockReclaim` (`:1507`), a harness lock naming `_dead_pid()` denies:
    - Stdout carries `f"pid {dead_pid}"` and `_DEFER_TO_ENGINEER_TEXT`, names no `unlock` outside the deferral, and does not carry the reason the test set.
    - The lock's bytes are unchanged.
    - The worktree's git dir holds exactly one claim file, `claude-evicted-lock-{dead_pid}-nosession`.
  - Also in `TestDeadLockReclaim`, a guard lock `claude-code pid <dead_pid>` is removed at the diagnosis read, through `_install_porcelain_counting_git` with `remove_lock=True` and `lock_rewrite_at_read=2` (row 48):
    - The guard exits 1, and stdout carries `f"pid {dead_pid}"` and `_DEFER_TO_ENGINEER_TEXT` and names no `unlock` outside the deferral.
    - The `locked` file is absent, the claim file `claude-evicted-lock-{dead_pid}-nosession` exists, and the counter reads 2, which together show the reclaim ran after the removal.
  - The two changed-lock tests, `test_reclaim_reread_shows_live_foreign_lock_still_denies` (`:772`) and `test_reclaim_confirm_reread_mismatch_denies_naming_stale_dead_pid` (`:1679`), also assert `_DEFER_TO_ENGINEER_TEXT` in stdout and no `unlock` outside the deferral (row 15).
  - The two spent-claim tests (`:1536`, `:1563`) also assert `"git worktree unlock"` in stdout (row 16).
- `claude/.claude/hooks/tests/test_lib_cursor_identity.py`:
  - The `conftest` import (`:65`) adds `_DEFER_TO_ENGINEER_TEXT` and `_build_harness_lock_reason`. `_assert_live_holder_deny_text` asserts `_DEFER_TO_ENGINEER_TEXT` in place of its literal at `:1308`.
  - `TestSessionKeyedGuard` (`:1325`) gains `test_a_live_holder_is_denied_to_a_session_keyed_caller_in_this_whole_text`. Each row holds its lock with `scene.tree.nearest_pid` in a `("Cursor",)` scene and hits it with `_cursor_payload(CONVERSATION_ID)`. The rows are string labels, and the body builds each lock and its expected text from `scene.tree.nearest_pid` (row 49). The rows:
    - A guard lock recording `GUARD_LOCK_HOLDER_SESSION`, written with `_hold_lock`.
    - A guard lock recording no session, written as at `:1429`.
    - A harness lock from `_build_harness_lock_reason`.
  - Each of those rows asserts `(result.returncode, result.stdout) == (1, expected)` and the lock's bytes unchanged. `expected` is spelled out in the test apart from `_DEFER_TO_ENGINEER_TEXT`. For the first row it is `f"this worktree is held by a live process (pid {scene.tree.nearest_pid}, session {GUARD_LOCK_HOLDER_SESSION}) — {_DEFER_TO_ENGINEER_TEXT}"`, and for the other two it is the same text without the session part. The two guard-lock rows are green before the `_lib.sh` edit (row 20).
  - `TestWorktreeGatesRunWhole` (`:1488`) gains a test parametrized over `WORKTREE_GATES`. A harness lock held by `scene.tree.nearest_pid` sits in an opted-in worktree in a `("Cursor",)` scene, and `CURSOR_PAYLOAD` goes to the gate on stdin. The gate prints a deny whose reason carries `_DEFER_TO_ENGINEER_TEXT`, and the lock's bytes are unchanged.
- `claude/.claude/hooks/tests/test_require_worktree_for_file_writes.py`, in `TestWorktreeCollisionGuard` (`:364`), with `absolute_git_dir` added to the `helpers` import (`:9`), and `_DEFER_TO_ENGINEER_TEXT`, `_build_harness_lock_reason` and `_live_claude_session_deny_text` added to the `conftest` import (`:20`). Each test reads the lock's bytes through `absolute_git_dir(worktree) / "locked"`:
  - A harness lock naming `os.getpid()`: `run_hook(...) == "allow"` for the Edit, `run_hook_context` then returns `None`, and the bytes are unchanged (row 51).
  - A harness lock naming `live_pid`: the deny reason carries `_live_claude_session_deny_text(live_pid)`, and the bytes are unchanged.
  - A harness lock naming `_dead_pid()`: the deny reason carries `_DEFER_TO_ENGINEER_TEXT`, and the bytes are unchanged.
- `claude/.claude/hooks/tests/test_require_worktree_for_git_writes.py`, in `TestWorktreeCollisionGuard` (`:1296`), with the same imports (`:12`, `:23`):
  - The own-PID allow, with the same three assertions, is parametrized over the labels `fast` and `slow` (row 49). The body picks the command and cwd from the label: `git commit -m foo` with `cwd=worktree` for `fast`, and `cd {worktree} && git commit -m foo` with `cwd=opted_in_repo` for `slow`, as at `:1660-1662`.
  - The live and dead denies match the file-writes file's, on `git commit -m foo` with `cwd=worktree`.
- `README.md:300` ends with three sentences: A worktree Claude Code creates for an `isolation: worktree` subagent carries a lock Claude Code writes itself, which the guard reads as held by the Claude Code process it names. Unlike a lock the guard wrote, which it reclaims automatically, the guard leaves a lock Claude Code wrote in place once that process has exited, and its deny tells the agent to ask the engineer and not to unlock the worktree itself. The guard's accepted gaps for such a lock are listed under Known gaps in `_lib_worktree_collision_guard`'s header in `claude/.claude/hooks/_lib.sh`.
- `CHANGELOG.md`: the first bullet under `[Unreleased]` `### Fixed` (`:997`), in that section's **Cause:** and **Behavior:** style (`:999-1001`, row 32):
  - Lead: **The worktree guard no longer denies an `isolation: worktree` subagent's Edit, Write and git writes in its own worktree.**
  - **Cause:** the guard parsed only its own lock reasons, so the lock Claude Code writes on such a worktree got the deny for a reason the guard cannot parse.
  - **Behavior:** the guard matches that lock on its exact shape, captured on Claude Code <the version Phase 0 recorded>, and reads it as held by the Claude Code process it names. The guard's accepted gaps for such a lock are listed under Known gaps in `_lib_worktree_collision_guard`'s header in `claude/.claude/hooks/_lib.sh`. A lock in any other shape gets the same deny as before.
  - A dead holder's deny now tells the agent to ask the engineer and not to unlock the worktree itself. The exception is the guard's own lock still naming that holder, whose deny still names `git worktree unlock`. The guard never clears a lock Claude Code wrote.
  - The change is live on `git pull`.
- `code-file-size-exceptions.toml`: the `ceiling` rows for `_lib.sh` (`:43-44`), `test_lib_cursor_identity.py` (`:140-141`), `test_lib_worktree_collision_guard.py` (`:150-151`) and `test_require_worktree_for_git_writes.py` (`:211-212`) take each file's new exact line count, which the check prints (`:24`, row 43).

Reuse:
- In `test_lib_worktree_collision_guard.py`: `_git_dir` (`:76`), `_lock_worktree` (`:85`), `_run_collision_guard` (`:92`), `_run_lock_pid` (`:117`), `_locked_file_bytes` (`:198`) and `_install_porcelain_counting_git` (`:218`).
- In `conftest.py`: `_seed_session` (`:59`), `_dead_pid` (`:92`), `live_pid` (`:150`) and `opted_in_with_worktree` (`:605`).
- For the hook files: `absolute_git_dir` (`claude/.claude/tests/helpers.py:1634`), `run_hook`, `run_hook_reason`, `run_hook_context`, and each file's own `_lock_worktree`.
- In the Cursor suite: `_hold_lock` (`:1294`), `_guard` (`:1312`), `_cursor_payload` (`:1321`), `WORKTREE_GATES` (`:1482`), `make_scene`, `make_linked_worktree` and `worktree_lock_text`.

Projected diff: about 430 changed lines, at or above the 400 threshold, across `_lib.sh` (about 72), `conftest.py` (about 17), `test_lib_worktree_collision_guard.py` (about 180), `test_lib_cursor_identity.py` (about 60), `test_require_worktree_for_file_writes.py` (about 40), `test_require_worktree_for_git_writes.py` (about 45), `README.md` (2), `CHANGELOG.md` (about 6) and `code-file-size-exceptions.toml` (8). The `code-writer` reports its real count outside `.claude/plans/`, and a count of 400 or more goes to the engineer before commit. The round-3 SDET estimate put the total near 390 before this revision added the absent-lock row, the near-miss controls, the second reread test, the read-count assertions and the live-session text helper. The cheapest cut is the Cursor `TestWorktreeGatesRunWhole` harness row, about 16 lines, which still leaves the total above 400.

## Verification

1. Red run, after the `conftest.py` and test edits and before any `_lib.sh` edit: `scripts/venv-run.sh pytest claude/.claude/hooks/tests/test_lib_worktree_collision_guard.py claude/.claude/hooks/tests/test_lib_cursor_identity.py claude/.claude/hooks/tests/test_require_worktree_for_file_writes.py claude/.claude/hooks/tests/test_require_worktree_for_git_writes.py`. These fail, each for its own reason:
   - The parser's positive and three-record rows exit 2.
   - Every near-miss row fails at its control, because the unedited harness reason exits 2.
   - The own-PID rows, at the guard, on the reread and in both hooks, get the state-2 deny.
   - The live rows lack `_live_claude_session_deny_text(N)`.
   - The guard's dead harness row gets the state-2 text, which names no PID.
   - The hook dead rows, the absent-lock row and the two changed-lock tests lack `_DEFER_TO_ENGINEER_TEXT`.
   - The Cursor harness row and both run-whole rows get the state-2 text.
   - These stay green: the full-text test's two guard-lock rows, the spent-claim tests, the converted assertions at `:1097` and `:1119`, and every `_assert_live_holder_deny_text` caller.
   - A listed-red test that passes, or a failure of any other kind, is a test bug to fix before the `_lib.sh` edit.
2. Mutation checks, after the `_lib.sh` edit. Each runs `TestWorktreeLockPid` with one change to the arm's regex, and the dispatch restores the exact regex after each and reports every result:
   - The loose `^locked\ .*pid\ ([0-9]+)`: every near-miss row fails.
   - The `$` dropped: the row with text after the closing paren fails.
   - The pid class as `[0-9]+`: the leading-zero and pid-`0` rows fail.
   - The `start` class as `[^()]+`: the whitespace-only `start` row fails.
   - The id class as `.+`: the row with `.` in the id fails.
   - Every control passes under every change.
   An unrestored regex fails step 3.
3. Green run: the command in step 1 passes.
4. `git grep -n "ask the engineer in chat" -- claude/.claude/hooks/_lib.sh` prints one line, the constant's assignment.
   - `git grep -n "Harness lock:" -- claude/.claude/hooks/_lib.sh` prints four lines, all inside the Known-gaps list in `_lib_worktree_collision_guard`'s header, which opens "Known gaps (single-developer-machine threat model".
   - `git grep -n -e "<the version" -e "Phase 0 recorded" -- claude/.claude/hooks/_lib.sh claude/.claude/hooks/tests/conftest.py CHANGELOG.md` prints nothing, so no placeholder from this plan survives into a shipped file.
5. `scripts/venv-run.sh pytest claude/.claude/tests/test_code_file_size.py` passes, so each ceiling equals its file's new line count. After every later edit to one of the four files with a ceiling row, review-round fixes included, the session re-derives those ceilings and reruns this step.
6. `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py` passes. Run it in the background and wait for it to finish. A `_lib.sh` change selects the whole hooks test domain, and a foreground Bash call stops at the tool's timeout. A run that did not finish counts as not run, never as a pass. The session reruns this step after the last edit of every later round.
7. `scripts/list-shell-files.sh | xargs -0 scripts/venv-run.sh shellcheck` is clean.
8. `scripts/venv-run.sh ruff check claude/.claude/hooks/tests/` is clean.
9. Phase 2, the live re-run GH-1621 asks for, runs after the last review round's edit and before merge, while this branch's worktree has no uncommitted change, so the probed files equal its commit. Any later edit to `_lib_worktree_lock_pid`, the guard or the new helper runs it again. The session dispatches one `general-purpose` agent with `model: sonnet` and `isolation: "worktree"`, and moves no worktree anchor while it runs. The agent runs each step below as its own Bash call, against this branch's `_lib.sh` and hook scripts by absolute path:
   - `claude --version`.
   - `git rev-parse --path-format=absolute --git-common-dir` and `git rev-parse --path-format=absolute --git-dir` in its own worktree, each output passed on verbatim.
   - `od -c <git-dir>/locked`, here and again after the last step, with matching bytes that show a reason of the arm's shape under Critical files, so a guard-shaped lock cannot pass without showing the arm.
   - `bash -c '. "$1" && _lib_worktree_collision_guard "$2" "$3"; printf "exit=%s\n" "$?"' _ <branch _lib.sh> <its worktree root> <common dir>`, which prints only `exit=0`.
   - An Edit payload for a file in its worktree, piped to `require-worktree-for-file-writes.sh`, and a `git commit -m probe` Bash payload with its worktree as `cwd`, piped to `require-worktree-for-git-writes.sh`. Neither prints a deny.
   - The same two payloads aimed at the main checkout. Each prints a deny, which shows the hooks are armed (row 42).
   - `command -v bash`, then `bash -c 'printf "%s\n" "$BASH_VERSION"'`.

   After the agent returns:
   - A failed or refused step goes to the engineer verbatim and holds the merge. The session never re-dispatches it in reworded form.
   - The session checks `git worktree list` for a leftover `agent-*` worktree, as after Phase 0.
   - The PR body records the probed `_lib.sh` by its `git hash-object` id, and the Claude Code version beside Phase 0's. It records a probe that did not run as not run.
   - A version that differs from Phase 0's goes to the engineer as a fact about the capture, not as a failure.

## Out of scope

- The follow-up deny-text PR, from main after this PR merges, whose body closes GH-1621 (row 44). It carries:
  - The state-2 reword (`_lib.sh:4325-4328`), which names the worktree and `<git-dir>/locked`, ends with this PR's constant, and drops its `shellcheck disable=SC2016` line.
  - The four state-2 test flips and renames (`test_lib_worktree_collision_guard.py:1195`, `:1272`, `test_require_worktree_for_file_writes.py:444`, `test_require_worktree_for_git_writes.py:1381`). Each asserts no `unlock` outside the deferral, no copy of the reason it set, and the lock's bytes unchanged.
  - `_GIT_WORKTREE_UNLOCK_TEXT` in `conftest.py`, and the conversion of every asserted `git worktree unlock` literal in the four test files, this PR's two spent-claim assertions included.
  - The truncated-lock known-gap sentence (`_lib.sh:4146-4148`).
  - Its own CHANGELOG bullet.
- The alternatives set aside under Approach, each for the reason given there.
- The "different live session" wording at `docs/hooks.md:159` and `require-worktree-for-file-writes.sh:10-11`. It already overstates for a guard lock naming the caller's PID (row 36), and the guard's known-gaps list is the account this PR updates.
- `docs/design-decisions/auto-clear-dead-pid-worktree-lock.md:7`, a dated record of the dead-holder deny (row 35).
- The live-session text inside the whole-output snapshot at `test_lib_cursor_identity.py:577`, which pins one scenario's entire output rather than a fragment (row 52).
- A new design-decision file. The guard's known-gaps list is where its accepted gaps live, and the PR body carries the rationale.
