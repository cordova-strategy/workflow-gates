# Reword the unparseable worktree-lock deny (GH-1621, part 2)

## Context

Goal: stop the worktree guard's unparseable-lock deny from telling an agent to run `git worktree unlock`, and finish the worktree-guard follow-ups part 1 left, so this PR closes GH-1621.

Ask: "yes please start", the engineer's typed reply to the session's proposal to start the GH-1621 follow-up PR from main; then "Include it (Recommended)", the engineer's selected label on whether this PR also fixes the fresh-lock note. Ticket: GH-1621.

The proposal the engineer answered, in the session's wording and not the engineer's, listed:
- Reword the deny for a lock the guard can't parse.
- Delete the git-writes header's no-timeout claim.
- Route `_lib_worktree_acquire_lock`'s write through `_lib_worktree_guard_lock_reason`.
- Add a shared constant for the unlock literal.
- Fix the `docs/hooks.md` lines 159-160 drift.
- Fix the file-writes header lines 10-12 drift.
- Fix the Revisit triggers in `docs/design-decisions/auto-clear-dead-pid-worktree-lock.md:28`.
- Fix that file's line-7 account of the losing-claimant deny.
- State in the PR body or GH-1621's closing comment whether an isolated subagent's Edit and plain git write succeeded under the merged hooks, or "not observed".

The fresh-lock question, in the session's wording:
- The note's `git worktree unlock <path>` names the written file's directory or the command's working directory instead of the worktree root.
- The note sits at `require-worktree-for-file-writes.sh:166` and `require-worktree-for-git-writes.sh:472`.
- The fix includes one subdirectory test per hook.

Why now: part 1 (PR #1665, merged 2026-12-01 as `cb045309`) taught the guard to read the lock Claude Code writes for an `isolation: worktree` subagent. A lock reason the guard still cannot parse, such as one a later Claude Code release writes, gets the state-2 deny, whose text advises `git worktree unlock`. That command would strip a live agent's lock. Part 1's plan (`.claude/plans/recognize-harness-worktree-lock.md`, `## Out of scope`) scheduled this PR to reword that deny, end it with the `_LIB_WORKTREE_LOCK_DEFER_TO_ENGINEER` constant part 1 added, and carry the listed follow-ups. Its precondition was part 1's merge alone.

Intended outcome: every worktree-guard deny that cannot prove the guard wrote the lock defers to the engineer instead of advising `git worktree unlock`. The guard-lock format has one home in `_lib.sh`. The docs, hook headers and the dead-PID design record match the code. GH-1621 closes.

## Approach

The guard's deny for a lock with no reason it can read now names the worktree and its lock file and ends with `_LIB_WORKTREE_LOCK_DEFER_TO_ENGINEER`. After this PR, the only worktree-guard deny that still advises `git worktree unlock` is the one for the guard's own lock still naming a holder proven dead. The same PR carries part 1's follow-ups and the fresh-lock note fix:
- `_lib_worktree_acquire_lock` writes its lock through `_lib_worktree_guard_lock_reason`.
- One `_lib.sh` helper builds the fresh-lock note for both hooks, and the note names the worktree root.
- The hook tests give `git worktree unlock` and the guard-lock format each one home in `conftest.py`.
- The hook headers and `docs/hooks.md` point to the guard's header and the README for the guard's rule and the exemption set, instead of restating them (row 46).
- Both gate headers record, as permanent debt with its revisit trigger, that no hook enforces the deferral or judges a forced `git worktree remove` or `move`. Each also records its own fresh-lock note's `allow` as accepted debt with its revisit trigger, and that whether that allow also skips the auto-mode classifier is undocumented. The git-writes entry adds that the allow lets an unlock chained after the lock-taking write skip the permission prompt (rows 67, 70, 82, 83). The file-writes header also records that its `git rev-parse` calls are uncapped.
- The dead-PID design record gains a dated supersession note. Its Revisit triggers gain the exclusions for the locks and claims the guard leaves by design.
- `README.md:304` gains one clause, and `docs/cursor-adapter.md:103` takes `docs/hooks.md`'s placeholder for the note's remedy.
- The PR body records the post-merge observation and states why no hook will judge an unlock or a forced `git worktree remove` or `move`, and why both hooks' fresh-lock notes keep their `allow` (rows 57, 60, 63, 65, 79, 83). It closes GH-1621 unless the probe's result leads the engineer to decide otherwise (rows 56, 59). It also closes #1671, whose item 2 this PR resolves (row 58).

**Behavior against the merge-base.**
- A lock with no reason the guard can read: a hand-set or empty reason, a truncated guard lock, a Claude Code shape the harness arm does not read, or a reason git quotes in its porcelain (row 2). Denied before with text ending "otherwise run `git worktree unlock <root>`". Denied after with text that names the worktree root and `<git-dir>/locked`, says whoever locked it may still be working there, and ends with the deferral instruction. The lock is untouched before and after. Claude Code and Cursor callers get the same text, because state 2 reads no keying (row 1).
- A write that freshly takes a worktree's lock from a directory below the worktree root: the note named that directory before, and `git worktree unlock` refuses it (G4). After, the note names the root. A write from the root names the same worktree as before, now by the path `--show-toplevel` prints.
- A lock the guard acquires holds the same bytes before and after (rows 13, 14).
- Every other deny, allow and note: unchanged.

**Rollback:** revert this PR and `git pull`. The reword writes nothing, and the acquire writes the same bytes, so no state needs undoing.

**Alternatives set aside.**
- Keeping the unlock advice for a truncated guard lock, which is the guard's own write. The parser returns 2 for it and for every other unreadable reason. Telling them apart needs a prefix match on `claude-code pid`, the loose match the parser's full-reason rule exists to prevent (`_lib.sh:3905-3907`). The cost of deferring is one question to the engineer after a write the 5s cap killed.
- Copying the lock reason into the deny (row 6).
- Naming only the worktree. The engineer would then have to locate the git dir to read the reason.
- Wording that names only an unreadable reason. It misdescribes an empty lock (row 2).
- Deleting the whole no-timeout bullet in the git-writes header. Another comment in that hook points at the bullet's true `cd` half (row 20).
- Adding `--show-toplevel` to the git-writes hook's per-record `rev-parse`, reading the worktree's `gitdir` file, or having the guard print its root (row 18).
- Having the fresh-lock helper resolve the root itself. The file-writes hook already holds it (row 47).
- Restating the corrected guard rule and exemption set at each site. Restated copies are how the drift this PR fixes arose (row 46).
- A shared constant for that rule or set. Comment and doc prose cannot read a shell constant (row 46).
- A shell constant for `git worktree unlock` (Out of scope).
- Posting the observation as a GH-1621 comment (row 36).
- A probe control aimed at the main checkout. The harness can refuse an isolated agent's `git -C` to the shared checkout (G5).
- A probe control with an unknown flag on a write subcommand in the agent's own worktree. The guard allows a write there, so git runs and fails on the flag, which shows nothing about the hook.
- A file-writes control in the probe. An Edit aimed at the main checkout could change it. An Edit that cannot apply may fail inside the Edit tool before any hook runs. [unverified: the Edit tool's order of input checks and hooks] The statement records instead that the file-writes hook's run was not shown separately (Verification 9).
- A README remedy that tells the engineer how to read the lock file. The engineer chose one clause that reuses the remedy the line already gives (row 44).
- Keeping the probe's Edit on `README.md` and running the probe only before the `code-writer` dispatch or after the commit. Retargeting the Edit at a file this plan does not edit protects the uncommitted edits at any time, for the cost of one word (row 50).

**Root problem:** the worktree guard's deny for a lock reason it cannot parse advises `git worktree unlock`, which strips a lock whoever wrote it, including a live agent's. Part 1's remaining follow-ups and the fresh-lock note's wrong path are also open, so GH-1621 cannot close.

**Givens:**
- **G1.** Claude Code's harness, not this repo, writes the lock on an `isolation: worktree` subagent's worktree, and any Claude Code release can change its reason. Reason: Anthropic owns the harness. [unverified: carried from `.claude/plans/recognize-harness-worktree-lock.md` G1 and row 54, not re-read in the binary this session]
- **G2.** `git worktree unlock` removes a lock whatever process wrote it. Reason: git owns that command. [unverified at runtime: `_lib.sh:4116-4117` records it as verified empirically]
- **G3.** Both worktree gates are tiered `cooperative, irreversible`. Reason: the tier rule lives in `CLAUDE.md` § "Hook threat model", outside this plan. [verified: `require-worktree-for-file-writes.sh:3`, `require-worktree-for-git-writes.sh:3`]
- **G4.** `git worktree unlock` given a directory below a worktree's root fails and leaves the lock. Reason: git owns how that command resolves its argument. [verified: the dispatching session's scratch probe on git 2.56.0, as relayed: `fatal: '<...>/wt/sub/dir' is not a working tree`, exit 128, the lock kept, also when run from inside that subdirectory]
- **G5.** The harness can refuse a Bash `git -C` aimed at the shared checkout from a worktree-anchored session, isolated agents included. Reason: Anthropic owns the harness's isolation guard. [verified by the platform reviewer in /plan-review round 1, as relayed: a read-only `git -C <main checkout> log` from this worktree was refused with "this command redirects git to the shared checkout via -C. Refusing to run it"] [unverified: `docs/worktree-bash-guard.md:40-44`, which the platform reviewer cites for isolation reaching subagents, not re-read]
- **G6.** Git refuses to remove or move a locked worktree unless given `-f` twice. Its refusal names the lock reason, advises `-f -f` or an unlock, and leaves the lock in place. `remove -f -f` deletes the worktree. Reason: git owns those commands and their messages. [verified: the dispatching session's scratch probe on git 2.56.0, as relayed: on a worktree locked with a reason, plain `remove` and `remove -f` exited 128 with `fatal: cannot remove a locked working tree, lock reason: <reason>` followed by `use 'remove -f -f' to override or unlock first`; plain `move` printed the same pair with "move"; the lock stayed after each; `remove -f -f` exited 0 and deleted the worktree directory] [unverified: `move -f` and `move -f -f`, which the probe did not run. Git's own refusal text names `move -f -f` as the override]

**Per-mechanism ledger:**
- **M1** (anchors: root, row1, row2, row3, row4, row5, row6, row7, row38). The state-2 branch prints one sentence that names the worktree root and `<git-dir>/locked` and ends with the existing deferral constant. The branch loses its `shellcheck disable=SC2016` line.
- **M2** (anchors: row8, row9, row10, row11, row12, row45, row48). The three state-2 tests flip to the deferral and take new names. The guard-level unparseable test runs once per class of row 2, with the truncated guard lock and the lock with no reason as two of its rows. Each flipped test gains a byte-unchanged lock check and a no-reason-copy check. `conftest.py` gains `_GIT_WORKTREE_UNLOCK_TEXT`, `_quoted_unlock_command`, `_worktree_lock_file` and `_guard_lock_reason`. Every asserted `git worktree unlock` literal converts to the constant. `_names_unlock_outside_the_deferral` also strips the worktree's lock-file path.
- **M3** (anchors: row13, row14, row15, row48). The acquire's `noclobber` write prints `_lib_worktree_guard_lock_reason`'s output plus a newline. The guard-lock format therefore has one writer. A byte assertion built from `_guard_lock_reason` pins the acquired lock.
- **M4** (anchors: row16, row17, row18, row19, row29, row47). `_lib_worktree_fresh_lock_note` in `_lib.sh` builds the note both hooks emit. The file-writes hook passes it `$REPO_ROOT`. The git-writes hook passes it a `--show-toplevel` result computed only when the call freshly took the lock. One subdirectory test per hook asserts the quoted root. The new subprocess is heavier than reusing a value, and row 18 names the three lighter primitives and why each fails.
- **M5** (anchors: row20, row21, row22, row23, row24, row39, row40, row46, row49, row57, row60, row63, row64, row65, row66, row67, row69, row70, row71, row73, row74, row76, row77, row78, row79, row80, row81, row82, row83). The git-writes header's no-timeout bullet keeps only its true `cd` half. Its capped-call bullet drops a count the new call breaks. Both hook headers and `docs/hooks.md` replace the restated guard rule and exemption set with pointers. Both gate headers gain a Known-gaps entry saying no hook enforces the deferral or judges `git worktree remove -f -f` or `move -f -f`, which git's own refusal advises. That entry, and each fresh-lock `allow` entry below, ends with its acceptance as debt, its revisit trigger and a pointer to `docs/hooks.md` § "Threat-model tiers", as `require-worktree-for-git-writes.sh:82-84` does. The PR body states that debt's rationale, the claim-loser race and both hooks' fresh-lock `allow` included. The file-writes header gains a Known-gaps line for its uncapped `git rev-parse` calls. Each gate header also gains a Known-gaps entry for its own fresh-lock `allow`:
  - The git-writes entry says the allow lets the permission prompt pass any command chained on the call that freshly takes the lock, an unlock included, and that whether it also skips the auto-mode classifier is undocumented (rows 67, 70).
  - The file-writes entry says the note goes out with an allow for the one Edit, Write or MultiEdit, and that whether that allow skips the auto-mode classifier is undocumented. It says nothing more about the prompt (row 82).
- **M6** (anchors: row25, row26, row27, row28). The dead-PID design record gains the engineer-selected supersession note under its provenance line. Its line 7 stays unchanged. Its Revisit triggers exclude the locks and claims the guard leaves by design, and point to `_lib_worktree_guard_lock_reason` for the format.
- **M7** (anchors: row30, row31, row37, row52, row62). Two `### Fixed` bullets record the two behavior changes. The size table follows each touched file's new line count, measured on the branch merged with main. One `code-writer` dispatch makes every file edit.
- **M8** (anchors: row32, row33, row34, row35, row36, row42, row50, row51, row56, row58, row59, row61, row68). A `general-purpose` agent dispatched with `isolation: "worktree"` checks its own isolation, its lock and a clean status before any write. It then makes one Edit and one plain git write in its harness-locked worktree under the stowed hooks, both on a file this plan does not edit. Its control is a git write that only a running git-writes hook denies. The PR body records the results, closes GH-1621 as the results allow, and closes #1671. The probe dispatch is a more invasive mechanism than the statement strictly needs. Three lighter primitives fail:
  - Writing "not observed" with no probe. It fits the Ask's wording but leaves the Ask's question unanswered when one dispatch answers it.
  - Running the stowed hook scripts by hand on synthetic payloads. That shows each script's verdict on a payload the session wrote, not what the harness's own hook run decides for a real isolated subagent call, which is what GH-1621 reported.
  - Searching past transcripts for a post-merge isolated dispatch. That reads a corpus that can carry private-project provenance, which this public PR body must not (`CLAUDE.md` § "Redact private-project-identifying content").
- **M9** (anchors: row43, row44, row53). `README.md:304` gains the engineer-selected clause. `docs/cursor-adapter.md:103` takes `<worktree root>` for the note's remedy, as `docs/hooks.md:159` does.

**Assumption ledger:**
1. The guard gives the state-2 deny for every lock whose reason `_lib_worktree_lock_pid` returns 2 for, and that deny's text ends "otherwise run `git worktree unlock <root>`". The branch reads no keying, so Cursor and Claude Code callers get the same text. [verified: `_lib.sh:3938-3943`, `:4341-4348`]
2. Reasons that reach state 2 include a hand-set reason, a truncated guard lock, a Claude Code reason of a shape the harness arm does not read, and a reason git quotes in its porcelain. An empty lock reaches it too. `git worktree lock` without `--reason` leaves one, and so does a guard write killed between its create and its `printf`. For an empty lock, git's porcelain prints a bare `locked` line. The guard checks no liveness at state 2, so it cannot tell whether the lock's holder still works in the worktree. The deny's "no reason this check can read" holds for an empty lock and an unreadable reason alike. [verified: `_lib.sh:3925-3933`, `:3941-3942`, `:4140-4142`, `:4220-4224`, `:4345-4348`] [verified: git-worktree(1) "Porcelain Format", read in the installed man page, whose example prints a bare `locked` line for a worktree locked with no reason] The guard test's `no-reason` row exercises that line.
3. `_LIB_WORKTREE_LOCK_DEFER_TO_ENGINEER` holds the deferral instruction, and the two denies that already defer take it through a `%s`. [verified: `_lib.sh:4041-4044`, `:4352`, `:4365`]
4. The guard resolves `wt_git_dir` before any path can reach state 2, so the deny can name `$wt_git_dir/locked`. [verified: `_lib.sh:4312-4320` precede the acquire at `:4323` and the reread at `:4331-4348`]
5. The new text holds no backtick and no `$`, so the branch's `shellcheck disable=SC2016` line goes. [verified: `_lib.sh:4346` names the backticks as the disable's reason] [unverified: that SC2016 fires on nothing else in the new text. Verification 7 runs shellcheck]
6. The deny copies no lock reason. A reason the guard cannot read is text from a writer outside the guard, and the lock file the deny names lets the engineer read it. [unverified: this plan's choice, as part 1's Out of scope specified it at `.claude/plans/recognize-harness-worktree-lock.md:480-481`]
7. No test or doc outside `.claude/plans/` holds the state-2 phrases "does not name a process" or "resolve manually". [verified: a grep of this worktree outside `.claude/plans/` finds them only at `_lib.sh:4347`]
8. Each of the four state-2 tests asserts that `git worktree unlock` appears and that a lock remains, and none pins the lock's bytes. [verified: `test_lib_worktree_collision_guard.py:1296-1314`, `:1373-1385`; `test_require_worktree_for_file_writes.py:451-464`; `test_require_worktree_for_git_writes.py:1384-1396`]
9. `_names_unlock_outside_the_deferral` strips only the worktree path. The new deny also names the lock file, which lies under the main checkout's git dir, not under the worktree. [verified: `conftest.py:213-217`; `_lib.sh:4313`] Every caller passes one worktree, so the helper strips that worktree's lock-file path itself and keeps its signature. [verified: its seven call sites, `test_lib_worktree_collision_guard.py:672`, `:911`, `:1749`, `:1778`, `:1899`, `test_require_worktree_for_file_writes.py:539`, `test_require_worktree_for_git_writes.py:1745`]
10. After the flips, `git worktree unlock` is fixed text the guard and both hooks emit. Four test files assert it. It therefore gets one home in `conftest.py`, spelled out. [verified: the remaining assertions at `test_require_worktree_for_file_writes.py:477`, `test_require_worktree_for_git_writes.py:1332`, `:1668`, `:1769`, `:1876`, `test_lib_worktree_collision_guard.py:1660`, `:1686` and `test_lib_cursor_identity.py:1316`; `claude/.claude/CLAUDE.md` § "Engineering Judgment"] This plan reads the Ask's "add a shared constant for the unlock literal" as that test constant. [unverified: this plan's reading, following `.claude/plans/recognize-harness-worktree-lock.md:482`]
11. Both fresh-lock notes quote the command as `'git worktree unlock <path>'`. Both new tests assert that quoted form. It therefore gets one home in `conftest.py`. The closing quote keeps a path below the root from matching. [verified: `require-worktree-for-file-writes.sh:166`, `require-worktree-for-git-writes.sh:472`]
12. The other `git worktree unlock` strings in the hook tests are commands a fake-git script runs or docstring prose, not text a hook emits, so they stay literal. [verified: `test_lib_worktree_collision_guard.py:511`, `:563`, `:894`; `test_lib_worktree.py:51`, `:79`]
13. The acquire writes `claude-code pid %s session %s\n`. The helper prints `claude-code pid %s`, plus ` session <id>` only for a non-empty id, with no newline. [verified: `_lib.sh:3984`, `:3999-4003`] Writing the helper's output through `printf "%s\n"` therefore gives the same bytes whenever the session id is non-empty.
14. Both callers of `_lib_worktree_acquire_lock` pass the guard's `my_session_id`. That id comes from a registry entry that must hold a non-empty id, or from `_lib_adapter_session_pair`, which requires one or more characters. The routing therefore changes no byte any caller writes. [verified: `_lib.sh:4032`, `:4323`, `:3668`, `:3821`, `:3437-3438`]
15. No test pins the bytes of a lock the guard acquired. [unverified: the hook test files were searched for `_locked_file_bytes` and for `pid {os.getpid()}` substring checks only] `test_acquires_lock_when_unlocked` therefore takes a byte assertion. Verification 2 shows two mutations make it fail. That test seeds the session id it would name. [verified: `test_lib_worktree_collision_guard.py:1011-1024`; `conftest.py:75-77`]
16. The file-writes note names `$lookup_dir`, the written file's nearest existing directory. The git-writes note names `$effective_cwd`: the session directory, a followed `cd` target or a `-C` target. Either can lie below the worktree root, and then the note's command fails (G4). [verified: `require-worktree-for-file-writes.sh:125-129`, `:166`; `require-worktree-for-git-writes.sh:348`, `:391-393`, `:425-436`, `:472`]
17. The file-writes hook's `$REPO_ROOT` is `git -C "$lookup_dir" rev-parse --show-toplevel`, the query the guard uses for the root whose lock it takes. [verified: `require-worktree-for-file-writes.sh:132`; `_lib.sh:4261`]
18. The git-writes hook holds no worktree-root value at the note. It therefore runs `_lib_capped git -C "$effective_cwd" rev-parse --show-toplevel` inside `if $WAS_UNLOCKED`, and passes `$effective_cwd` instead if that call fails. `git -C` keeps the directory change inside the capped process, where a `cd` builtin would add an uncapped call (row 20). The call runs once per fresh acquisition, never on a re-entry or a read. It repeats the query the guard ran at `_lib.sh:4261`, on the same argument and with the same git variables unset, after that query succeeded. A successful call therefore returns the root whose lock the guard took. [verified: `_lib.sh:4258-4264`; `require-worktree-for-git-writes.sh:239`, `:467`] The fallback runs only when this call fails after the guard's query succeeded, for example after a cap kill or a worktree moved or removed during the hook. It is fail-safe, because git refuses the subdirectory and keeps the lock (G4). No test drives it, by design. A test would need a git shim that fails only the note's call, a cost this benign path does not warrant. Three lighter primitives fail:
    - Adding `--show-toplevel` to the `rev-parse` at `:455` changes the parse and failure handling of a call every write record makes, to serve a branch that runs once per acquisition.
    - Reading `$eff_git_dir/gitdir` ties the hook to a git-internal file it reads nowhere else.
    - Having the guard print its root on success breaks its contract to print nothing on success, on which the fast path's `>/dev/null` and both `COLLISION_REASON=$(...)` callers rely.
    [verified: `require-worktree-for-git-writes.sh:304`, `:450-455`, `:467`; `require-worktree-for-file-writes.sh:161`; `_lib.sh:4084-4086`]
19. The new tests expect `str(worktree)`, and `--show-toplevel` prints that same string for the fixture's worktree. `test_require_worktree_for_file_writes.py:417-433` passes only when the guard's `--show-toplevel` root equals git's porcelain path for the worktree, because the guard matches the two at `_lib.sh:3919`. `:388-399` passes only when that porcelain path equals `str(worktree)`, because `_worktree_lock_reason` matches the two (`conftest.py:188-193`). [verified: those lines] Whether pytest resolves `tmp_path` through symlinks on macOS therefore does not decide the outcome. It does resolve it. [verified by the SDET and platform reviewers in /plan-review round 1, as relayed: `_pytest/tmpdir.py:153`, `:156` call `.resolve()` on the base temp directory]
20. The git-writes header's no-timeout bullet names the `cd` and `git rev-parse` calls. Every `git rev-parse` in the hook runs through `_lib_capped`, and the `cd` builtins do not. [verified: `require-worktree-for-git-writes.sh:85-89`, `:253`, `:273`, `:391`, `:430`, `:455`] The comment at `:387-390` sends a reader to that bullet for the uncapped `cd`, so the bullet keeps its `cd` half. [verified: `:387-390`] Deleting the false `rev-parse` half serves the Ask's "delete the git-writes header's no-timeout claim". [unverified: this plan's reading of that item]
21. The header's uncapped-machine bullet counts "four" `_lib_capped` calls, at `:253`, `:273`, `:329` and `:455`. The note's new call makes five, so the bullet drops the count. [verified: `require-worktree-for-git-writes.sh:99-102` and those four lines]
22. `docs/hooks.md:159` says the git-writes hook denies "unless the session runs in a linked git worktree", and that the guard denies "when a *different* live session holds it". `:160` names only the `$HOME/.claude/` exemption. [verified: `docs/hooks.md:159-160`] The hook judges the directory README line 296 describes. The file-writes hook also exempts the resolved config dir, and grants neither exemption to a path with a `..` segment. [verified: `README.md:296`; `require-worktree-for-file-writes.sh:95-120`]
23. "A *different* live session" overstates. The guard admits any caller whose PID is the lock's PID, unless the caller is session-keyed. It also takes over a dead holder's lock. [verified: `_lib.sh:4071`, `:4356-4357`] The file-writes header (`:10-12`) and the git-writes header (`:14-17`) state the same clause. [verified: those lines] The git-writes edit leaves line 13, which holds the case-study anchor "isolates each session's state", unchanged. [verified: `require-worktree-for-git-writes.sh:13`; `.claude/plans/recognize-harness-worktree-lock.md:161`, row 59, cites the test that requires the anchor once]
24. The file-writes header's Known exclusion (`:22`) calls paths under `$HOME/.claude/` "always exempt". That is row 22's `docs/hooks.md:160` drift, in a file this plan already edits, so it takes the same fix. [verified: `require-worktree-for-file-writes.sh:22`, `:95-120`; `claude/.claude/CLAUDE.md` § "Engineering Judgment", the structural-siblings bullet]
25. Line 7 of the dead-PID design record quotes the losing-claimant deny as it read on the date at line 3, and stays unchanged as a preserved record. [verified: `docs/design-decisions/auto-clear-dead-pid-worktree-lock.md:3`, `:7`; `.claude/plans/recognize-harness-worktree-lock.md:112`, row 35] The record gains a dated supersession note between lines 3 and 5. [engineer-verified: "Add the note (Recommended)"] The tag covers only that selection. The note's wording is the architect consult's. The option description that said it goes in as worded is the dispatching session's. [unverified: the dispatching session's account of its question] `.claude/rules/design-decisions.md` places a supersession note immediately under the provenance line. [verified: that file, its "Supersession." bullet]
26. The note says "the second paragraph below" where the relayed wording says "the second paragraph". Once the note sits above line 5, the paragraph at line 7 becomes the third paragraph after the provenance line and the second after the note. [unverified: this plan's one-word change to the relayed wording]
27. The note's claims match the code. The unlock advice goes only to a failed reclaim whose lock still holds the guard's reason for the holder diagnosed dead, and every other failed reclaim defers. [verified: `_lib.sh:4358-4366`]
28. The Revisit triggers paragraph instructs a future count. It describes current practice, not a past event, so it takes the exclusions. [verified: `auto-clear-dead-pid-worktree-lock.md:28`; `claude/.claude/CLAUDE.md` § "Working Style", Scope discipline Axis 3] The guard removes only a lock holding its own reason. The first call that finds a Claude Code lock's holder dead leaves a `-nosession` claim beside it. [verified: `_lib.sh:4020`, `:4024`, `:4030`, `:4217-4219`]
29. This PR includes the fresh-lock note fix with one subdirectory test per hook. [engineer-verified: "Include it (Recommended)"] The tag covers only that selection. The two-variable design and the tests' assertion are the architect consult's, as the dispatching session summarized them. [unverified: the dispatching session's summary]
30. A bug fix gets an `[Unreleased]` `### Fixed` bullet with **Cause:** and **Behavior:** sub-bullets. Part 1's bullet is the first under that heading. [verified: `CHANGELOG.md:5`, `:1091-1098`]
31. Four files this plan changes have exact-ceiling rows, and the size check fails unless each row equals its file's physical line count. [verified: `code-file-size-exceptions.toml:3`, `:43-46`, `:140-143`, `:150-153`, `:211-214`] The dispatching session measured `_lib.sh`, the guard test file and the git-writes test file at their ceilings. [verified: the relayed `wc -l`] The Cursor test file measures 2180, equal to its ceiling. [verified by the product reviewer in /plan-review rounds 2 and 3, as relayed; `code-file-size-exceptions.toml:141`] Its multi-line `conftest` import gains a line, so its ceiling rises too. [verified: `test_lib_cursor_identity.py:65-72`]
32. The harness runs the stowed hooks, which resolve into a checkout this branch does not change. [verified: `CLAUDE.md` § "Working in this repo"] `settings.json` registers both worktree hooks under the literal `~/.claude/hooks/` for every account, so resolving `~/.claude/hooks/_lib.sh` finds that checkout. [verified: `claude/.claude/settings.json:435`, `:475`] The probe observes main's merged hooks only where four conditions hold:
    - that checkout contains `cb045309`;
    - its `HEAD` is an ancestor of its `origin/main`;
    - its hooks directory is clean;
    - enforcement is active in the probe's repo.

    A remote-tracking ref records only commits the remote's main held, so the ancestor check needs no fetch. [unverified: this plan's reasoning, which assumes main is never force-pushed] This repo commits the `.claude/worktree-required` sentinel that turns enforcement on in every checkout holding it. [verified: `_lib.sh:3345-3348`; the file exists in this worktree, and the session's start-of-session status lists only the plan file as untracked] A plain `git status` can write the index of the engineer's live checkout, so the clean check runs with `--no-optional-locks`. [verified by the platform reviewer in /plan-review round 2, as relayed: `git status` refreshes the index and writes it back when it can take the optional lock]
33. `restore` is not on the read-only list. A plain `git restore <file>` in the subagent's worktree is therefore a git write the hook judges, and it leaves that worktree clean. [verified: `_lib.sh:5042-5088`]
34. The control `cd probe-gh-1621-absent-dir && git restore probe-gh-1621-absent-path` names no checkout but the agent's own (G5). With the git-writes hook running, the `cd` word sends the command past the fast path. The failed `cd` then marks every later write unresolvable, and the hook denies `git restore` with "cannot be safely determined" before any guard call. Without a hook, the `cd` fails, `&&` skips git, and nothing changes. [verified: `require-worktree-for-git-writes.sh:297-301`, `:379-396`, `:409-423`; `restore` is absent from `_lib.sh:5042-5088`] The deny needs enforcement active in the agent's repo (row 32). [verified: `require-worktree-for-git-writes.sh:259`] [unverified: whether the harness's isolation guard refuses this `cd`. `docs/worktree-bash-guard.md` records its refusals as not reproducible on demand] The dispatching session's probe of `git restore` on an absent path is moot for this control.
35. The observation holds the merge only on a worktree-guard deny that names a PID on the probe's Edit or plain git write. That is part 1's **Rollback** symptom, and reverting part 1 would first need this PR reverted. [verified: `.claude/plans/recognize-harness-worktree-lock.md:37`, `:493-494`] Any other worktree-enforcement deny on those two steps goes to the engineer verbatim and does not hold the merge. It is not the **Rollback** symptom, and for the state-2 deny this PR is the mitigation. Before `/pr-description` runs, the session asks the engineer how the PR body treats GH-1621 (rows 56, 59). Every other result is recorded and gates nothing. [unverified: this plan's choice, which matches part 1's Out of scope]
36. GH-1621 is open again. #1665's body closed it early, and the dispatching session reopened it with a comment saying the follow-up PR closes it. [verified by the product reviewer in /plan-review round 2, as relayed: `gh issue view 1621` showed it open with `stateReason: REOPENED`. Its round-1 view had shown it closed by #1665] When the PR body closes GH-1621 (row 59), it does so with one GitHub closing keyword, which a bare mention does not replace. [verified: `claude-skills/skills/pr-description/REFERENCES.md:227-236`] It closes #1671 the same way (row 58). The body holds no closing-keyword phrase beyond those two, since a phrase of that kind in #1665's body closed GH-1621 early. The Ask accepts the PR body in place of a closing comment, so this plan posts nothing more to GH-1621 and nothing to #1671.
37. One `code-writer` dispatch makes every file edit. The tests, `conftest.py`, `_lib.sh`, the hooks, the docs and the CHANGELOG all take their text from the new deny and note wording, and a split would restate that shared background in each prompt. [verified: `claude-skills/skills/plan-it/SKILL.md`, its "Name the dispatch split." paragraph] The probe is a separate `general-purpose` dispatch and edits no file of this branch.
38. The other `git worktree unlock` mentions in the guard's header and known gaps (`_lib.sh:4113-4115`, `:4174-4176`, `:4186-4187`, `:4254-4255`) and in the git-writes header's dead-PID bullet (`:122-128`) describe denies or remedies this PR does not change, so they stay. [verified: those lines; `_lib.sh:4358-4366`]
39. (anchors: root) The git-writes header `:16-17` "different live session" fix stays in this plan's scope. [engineer-verified: "Keep it and consider consolidating and using pointers or shared constants"]
40. (anchors: root) The file-writes header `:22` Known-exclusion fix stays in this plan's scope. [engineer-verified: "Keep it (Recommended)"]
41. (anchors: root) The supersession note's "the second paragraph below" wording stays in this plan's scope. [engineer-verified: "Accept 'below' (Recommended)"]
42. (anchors: root) GH-1621 is reopened. [engineer-verified: "Reopen it (Recommended)"]
43. (anchors: root) `docs/cursor-adapter.md` joins this plan's Critical files. [engineer-verified: "cursor-adapter.md:103"]
44. (anchors: root) `README.md` joins this plan's Critical files. [engineer-verified: "Add the one clause (Recommended)"]
45. The three flipped state-2 tests follow five rules:
    - Each asserts the deny first: `result.returncode == 1` in the guard-level test, and `reason is not None` in a hook test. [verified: the existing checks at `test_lib_worktree_collision_guard.py:1312`, `:1383`, `test_require_worktree_for_file_writes.py:460` and `test_require_worktree_for_git_writes.py:1392`] Without the exit-code check, a guard that prints the deferral and returns 0 passes every other assertion, and its callers read that exit as an allow. [verified: `require-worktree-for-file-writes.sh:161`] Without the `None` check, a silent allow fails with an `AttributeError` and no message. [verified by the SDET reviewer in /plan-review round 2, as relayed: `conftest.py:216`]
    - Each asserts the negative `_names_unlock_outside_the_deferral` check next. The deny check passes at red too, so the negative check makes the red run fail on the PR's headline invariant, not on the missing deferral text.
    - The guard-level test runs once per lock shape, over the six rows Critical files lists. Each row names the tokens from its reason that the deny must not contain. The `no-reason` row locks with no `--reason` (row 2), so it names none. [verified: `test_lib_worktree_collision_guard.py:1360-1390`, as the working tree holds it]
    - The guard-level test's lock-file assertion uses `_worktree_lock_file`, the path the widened helper strips, so the green run proves that strip target is the path the deny prints.
    - The hook-level state-2 tests stay single-case. [verified: `conftest.py:197-217`; `test_lib_worktree_collision_guard.py:94-98`, `:2077-2128`] [unverified: this plan's choice of cases, following the SDET review]
46. The guard's admit rule has its home in `_lib_worktree_collision_guard`'s header, which defers self-recognition to `_lib_worktree_lock_is_mine`. [verified: `_lib.sh:4046-4065`, `:4078-4091`] `README.md:302` states the rule for users, and `docs/hooks.md:159` already ends with a pointer to that README section. [verified: those lines] The exemption set has its home in the file-writes hook's exemption block, and `README.md:296` states it for users. [verified: `require-worktree-for-file-writes.sh:79-120`; `README.md:296`] This plan decides row 39's "consider consolidating" as pointers. Each hook header points to the guard's header. The file-writes header's Known exclusion points to its exemption block. `docs/hooks.md` points to the guard's header for when the guard denies. It points to the README for how the git-writes hook reads a write's directory and for the exemption set. The README states only some of the guard's denies, so it is no pointer target for them. [verified: `README.md:296`, `:302-304`, which omit the deny for a hand-set, empty, truncated or git-quoted reason] No shell constant serves, because comment and doc prose cannot read one. [unverified: this plan's decision on that half of row 39's quote]
47. Both fresh-lock notes build one sentence that differs only in its subject and path. [verified: `require-worktree-for-file-writes.sh:166`; `require-worktree-for-git-writes.sh:472`] This PR applies one fix to both, so the sentence moves into one `_lib.sh` helper. [verified: `claude/.claude/CLAUDE.md` § "Engineering Judgment", the structural-siblings bullet's "abstract into a shared helper once two or more share it"; `.claude/rules/bash-unit-test-seams.md`, which places a helper two hooks need in `_lib.sh`] The helper takes the root as an argument, because the file-writes hook already holds it (row 17). Its header states that the note's command works only when given the root, a consequence rather than a precondition, because the git-writes fallback can pass a directory below the root (row 18). It gets no direct unit test, because it has no branch and each hook's subdirectory test asserts its output. [unverified: this plan's choice]
48. The format `_lib_worktree_guard_lock_reason` prints is text git stores and reads outside the guard's process. The new byte pin therefore takes it from `_guard_lock_reason`, a builder spelled out in `conftest.py`, not from `_lib.sh`. [verified: `_lib.sh:3999-4003`; `claude/.claude/CLAUDE.md` § "Engineering Judgment", the single-source bullet] The format's existing inline copies across seven test files stay (Out of scope). [verified by the SDET reviewer in /plan-review round 1, as relayed: 75 copies, docstrings included]
49. No worktree hook judges `git worktree unlock`, `git worktree remove -f -f` or `git worktree move -f -f`, or a write to or removal of `<git-dir>/locked`. `worktree` is on the read-only allowlist, and the git-writes hook allows every allowlisted record. [verified: `_lib.sh:5087`; `require-worktree-for-git-writes.sh:409-411`] A write or removal through Bash is not a git command. An Edit or Write to `<git-dir>/locked` leaves the file-writes hook at `:133`, because `git rev-parse --show-toplevel` fails in a linked worktree's admin directory. [verified: `require-worktree-for-file-writes.sh:125-133`] [verified: the dispatching session's scratch probe on git 2.56.0, as relayed: run in `.git/worktrees/<name>`, it printed "must be run in a work tree" and exited 128] `_lib.sh:4041-4043` records the deferral as advice, and neither gate header's Known gaps does. [verified: those lines; `require-worktree-for-file-writes.sh:14-20`; `require-worktree-for-git-writes.sh:59-194`] A cooperative agent does emit `git worktree unlock`. It also emits plain `git worktree remove <path>`, which two repo skills prescribe. [verified: `claude-skills/skills/git-state-safety/SKILL.md:38`; `claude-skills/skills/review-pr/REFERENCES.md:648`] On a locked worktree, git's refusal then advises `-f -f` or an unlock (G6). The gap therefore counts as recorded debt only through the acceptances in rows 57 and 63 and a rationale in the PR body (row 60). Each gate header's Known gaps then records it. The entry ends with the acceptance as permanent debt, its revisit trigger and a pointer to `docs/hooks.md` § "Threat-model tiers", so a later review reads the gap as accepted, not newly found. [verified: `docs/hooks.md:20`, the **Existing debt** paragraph; `require-worktree-for-git-writes.sh:82-84`, the shape the entry follows] The file-writes hook's `git rev-parse` calls also run uncapped. Its header names no such gap, while the git-writes header names its own. [verified: `require-worktree-for-file-writes.sh:132`, `:141-142`; `require-worktree-for-git-writes.sh:85-89`; `claude/.claude/CLAUDE.md` § "Engineering Judgment", the structural-siblings bullet]
50. The probe follows these rules, each stated before its reason:
    - The probe agent's first step is a gate of reads, and it makes no write unless the gate passes. [unverified: what the harness does when it cannot create the agent's worktree] A subagent starts in its dispatcher's working directory. [verified: `claude/.claude/CLAUDE.md` § "Working Style", the bullet on dispatching past a denial] An agent the harness did not isolate would therefore write in this worktree or in a main checkout. In this worktree the guard would admit it, because it resolves to the dispatcher's PID. [verified by the CISO reviewer in /plan-review round 2, as relayed: `_lib.sh:3854-3866`, `:4071`]
    - The gate also requires an empty `git --no-optional-locks status --porcelain` in the agent's worktree, so call 3's restore can discard only the probe's own Edit. The gate's lock condition alone also passes in a worktree another session locked. [verified: `claude/.claude/CLAUDE.md` § "Safety", whose destructive-path bullet says "Discovering the target answers *which* one is safe to act on, not *whether* to act."] The git-writes hook reads that call as `status`, which its read-only list holds. [verified: `parse-git-command.py:218-220` skips a flag-shaped global option; `_lib.sh:5077`] `--no-optional-locks` keeps the check from writing the index of a worktree that may not be the probe's (row 32). A worktree the harness just created shows no change, so the check stops nothing on the expected path. A stop there is fail-safe and leaves both items "not observed". [unverified: how the harness populates a new worktree]
    - Behind that gate, the probe's Edit and restore target `CONTRIBUTING.md`, which this plan does not edit. A mis-isolated run therefore cannot discard the `code-writer`'s uncommitted edits. [verified: the file exists at the repository root, and Critical files does not name it]
    - The Edit takes its path from the gate's own `--show-toplevel` output. An Edit whose reported path lies elsewhere is withdrawn rather than recorded.
    - The probe runs while no `code-writer` dispatch runs, and the session makes no write here meanwhile. The session can therefore compare this worktree's `git status --porcelain` before and after the probe.
    - The session baselines `git worktree list` too, and attributes no pre-existing entry to the probe. That command names every worktree of the shared repository, other sessions' isolated agents included. [unverified: from git-worktree(1)'s description of `list`, not re-read this session]
51. A probe step that does not succeed shows one of four texts:
    - A repo hook's deny carries `Blocked by <label> gate:`. [verified: `_lib.sh:419-445`]
    - The harness's isolation guard refuses with text about keeping the command inside the worktree, such as "too complex to verify" or "Refusing to run it". [verified: `docs/worktree-bash-guard.md:5`, `:143`; G5]
    - A permission refusal names the permission prompt, a permission rule or the auto-mode classifier. [unverified: its exact wording, which no doc in this repo records]
    - A call that ran and failed shows the command's own exit code and error, or an Edit tool error, with none of the texts above. [verified by the platform reviewer in /plan-review round 2, as relayed: the control's `cd`, run from this worktree with no git command after it, returned `Exit code 1` and `cd: probe-gh-1621-absent-dir: No such file or directory`]

    Each class is identified by its own text, never by the absence of another class's text. GH-1621's Evidence records the harness running the file-writes hook on an isolated subagent's Edit, under an earlier Claude Code version. [unverified: the product reviewer's read of GH-1621, as relayed]
52. CI counts each size ceiling on this branch merged with main. The size check's own message says to merge `origin/main` before writing a printed value. [verified: `claude/.claude/tests/code_file_size.py:54`]
53. The README clause appends to `README.md:304`'s sentence on a Claude Code lock reason of another shape. It reuses the remedy the line's previous sentence gives, and adds no step and no agent instruction. [verified: `README.md:304`] `docs/hooks.md:159` and `docs/cursor-adapter.md:103` both describe the fresh-lock note's remedy with `<path>`, and both take `<worktree root>`. [verified: those lines] `README.md:304`'s own `<path>` names the engineer's remedy and stays. [unverified: the option the engineer selected limited `README.md` to the one clause, in the dispatching session's description, not the engineer's words]
54. (anchors: root) The `_lib_worktree_fresh_lock_note` helper stays in this plan's scope. [engineer-verified: "Keep the helper (Recommended)"]
55. (anchors: root) The file-writes header's Known-gaps line on its uncapped `git rev-parse` calls stays in this plan's scope. [engineer-verified: "Keep the line (Recommended)"]
56. (anchors: root) If Verification 9's steps 2 or 3 return a worktree-enforcement deny that does not hold the merge, the session asks the engineer before `/pr-description` runs, instead of closing GH-1621 automatically. [engineer-verified: "Ask me first (Recommended)"]
57. (anchors: root) That no worktree hook checks `git worktree unlock`, or an edit to or removal of a `locked` file, is accepted as permanent debt, with the rationale stated in the PR body. [engineer-verified: "Accept as debt (Recommended)"]
58. (anchors: root) The harness lock's PID-only holder match (#1671 item 1) stays accepted debt, and this PR's body closes #1671. [engineer-verified: "Keep debt, close #1671 (Recommended)"]
59. The PR body closes GH-1621 on merge unless row 56's condition holds. Then the engineer chooses between filing a new issue for the new lock format while still closing GH-1621, and citing GH-1621 without a closing keyword. [unverified: the dispatching session's option descriptions for the questions rows 42 and 56 answered, not the engineer's labels]
60. The PR body states the rationale for the debt rows 57, 63, 65, 69, 70, 76, 79 and 83 accept, in these parts:
    - The premise: both worktree gates guard a cooperative agent's honest mistakes, and the deferral is the guidance such an agent follows. So with the right guidance, a cooperative agent does not unlock a live lock, and the unlock debt's risk (rows 57, 63, 64) lies in advice on record that points the other way. [verified: `CLAUDE.md` § "Hook threat model"; `docs/hooks.md` § "Threat-model tiers", its `cooperative` bullet; `_lib.sh:4041-4043`, which records the deferral as advice] [engineer-verified: "We shouldn’t preemptively guard against things that agents don’t do or won’t do with the right guidance."] The tag covers only that principle. The advice-on-record framing does not describe the fresh-lock `allow`, whose risk is the skipped prompt on any command a cooperative agent chains on that call (row 79).
    - After this PR, the hooks advise an unlock only for the lock the calling session just took, or for a guard lock still naming a holder the guard diagnosed dead when the deny printed. [verified: a grep of `claude/.claude/hooks/*.sh` for `worktree unlock` finds emitted text only at `_lib.sh:4347`, `:4363`, `require-worktree-for-file-writes.sh:166` and `require-worktree-for-git-writes.sh:472`, and M1 removes `:4347`]
    - One recorded path turns that advice against a live lock: a caller that loses the eviction claim gets the unlock advice, and following it after the winner re-acquires strips the winner's lock. The rationale cites the guard header's Known gaps for it and says it stays inside the debt, unchanged (row 64). [verified: `_lib.sh:4174-4176`, `:4356-4363`]
    - Git's own refusal to remove or move a locked worktree advises `-f -f` or an unlock (G6), and the debt covers both forced commands and that advice (row 63).
    - The permission prompt, which `_lib.sh:4043` names as the deferral's only other layer, does not stop what a fresh-lock note's `allow` answers (row 67). The file-writes hook's allow answers the one Edit, Write or MultiEdit that freshly takes a worktree's lock. The git-writes hook sends its allow once, for the whole Bash command. So on the call that freshly takes a worktree's lock, every other command on that call skips the prompt, before or after the write, whatever a cooperative agent chained there. Deny and ask rules still apply to each. `git commit -m x && git worktree unlock <other worktree>`, run from an unlocked worktree, therefore unlocks with no prompt. The `git-feature-branch-sync` skill's own recipe force-pushes with no prompt when its rebase is the write that freshly takes the lock (row 81). [verified: `_lib.sh:4041-4043`; `require-worktree-for-file-writes.sh:165-166`; `require-worktree-for-git-writes.sh:489-492`; row 67] The rationale:
      - quotes Claude Code's hooks reference: "`"allow"` skips the permission prompt, except for actions no mode auto-approves and reads from network paths.";
      - quotes "Deny and ask rules are still evaluated regardless of what the hook returns", and says deny and ask rules still apply to every write and command either allow answers;
      - says the git-writes allow covers any command a cooperative agent chains on that call, the sync recipe's force push included, so its risk needs no agent's misuse (rows 79, 81);
      - says that whether either allow also skips the auto-mode classifier is undocumented, citing `docs/design-decisions/code-writer-self-review-send-back.md` § "The `allow` on a spent marker", so in auto mode what either allow answers may get no review beyond deny and ask rules;
      - says, beside that worst case, that no evidence in Claude Code's documentation or this repo's docs shows the allow letting through a command the classifier would have blocked (rows 70, 71, 74);
      - never says the classifier reviews such a command (row 71);
      - says both allows predate this PR, and records their full reach, that worst case included, as accepted debt with no issue filed. The git-writes allow's debt holds until a risky command chained on that call is observed, and the file-writes allow's until a risky write let through on that call is observed (rows 65, 69, 70, 76, 79, 83).
    - Why both allows stay instead of the note moving to a channel that carries no permission decision (row 78). A PostToolUse note cannot tell a fresh lock. A PreToolUse note with no `permissionDecision` would withdraw both gates' grant, at the cost of the permission flow each call that freshly takes a lock would get without it. Scope discipline Axis 4 and the Ask, which covered the note's path and not its permission decision, keep that change out of this PR. The rationale sets that channel aside for scope, not as unsupported, and says no runtime probe has shown how the harness treats it.
    - The PR body quotes row 76's and row 79's labels, each beside part of the question it answered, because each question's last sentence told the engineer the answer would be quoted (rows 77, 80). It marks each quoted question as the session's wording, not the engineer's. The quotes sit beside the rationale's statement that the git-writes allow covers any command a cooperative agent chains on that call.
      - Row 76's label goes beside row 77's second and third sentences. The PR body neither quotes nor states the first sentence's claim that no observed case shows a cooperative agent misusing the allow, because that claim names nothing it was checked against (rows 74, 79).
      - Row 79's label goes beside the three opening sentences row 80 quotes, which name the sync recipe's force push.
    - No guard is added until an agent is observed unlocking, or removing or moving with `-f -f`, a worktree whose lock another live process holds. [unverified: the dispatching session's framing, and its option description for row 63's question]
    - The PR body quotes the question row 57's label answered: "Accept 'no worktree hook checks `git worktree unlock`, or an edit to or removal of a `locked` file' as permanent debt, with that reason in the PR body?" [verified: session question text, as the dispatching session relayed it in /plan-review round 3]
    - The rationale states nothing drawn from any search of session transcripts, figure or not, because that corpus spans private projects and more than one account. [verified: `CLAUDE.md` § "Redact private-project-identifying content", which bars provenance "whatever the datatype, and whether you quoted it, computed it, or recalled it"]
61. The PR body says this PR resolves #1671's item 2, because after it the state-2 deny never advises `git worktree unlock` (M1). It says #1671's item 1 stays accepted debt, unguarded until PID reuse is observed. [unverified: the dispatching session's option description for row 58's question, not the engineer's label] The engineer's reason for leaving item 1 unguarded: [engineer-verified: "We shouldn’t guard for a speculative event."] The tag covers only that sentence. #1671 is open, its item 2 is the state-2 deny's unlock advice, and its item 1 is the PID-only holder match. [verified by the product reviewer in /plan-review round 2, as its findings relay]
62. The ceilings of three `split pending` rows rise: `test_lib_worktree_collision_guard.py`, `test_require_worktree_for_git_writes.py` and `test_lib_cursor_identity.py`. Every test this plan adds or changes sits in a class family its row's seam names, so a later split moves it with its family. [verified: `code-file-size-exceptions.toml:140-143`, `:150-153`, `:211-214`; `TestCollisionGuardBranches` at `test_lib_worktree_collision_guard.py:1005-1399` and `TestDeadLockReclaim` from `:1608`; `TestWorktreeCollisionGuard` from `test_require_worktree_for_git_writes.py:1299`] The Cursor file's one edit outside its imports, at `:1316`, sits in the module-level `_assert_live_holder_deny_text`. `TestSessionKeyedGuard` and `TestCursorPayloadDecline`, both in that row's seam, call it. [verified: `test_lib_cursor_identity.py:1305-1317`, `:1332`, `:1364`, `:1395`, `:1830`, `:2026`] Each file's growth consists of the following:
    - The guard file: its added and changed tests, the widened module-level `_lock_worktree`, and its import lines.
    - The git-writes file: its added and changed tests and its import lines.
    - The Cursor file: its import lines alone, because the `:1316` swap adds no line (row 31).

    Import lines and module-level helpers sit in no seam family, and a split carries them with the tests that use them. The growth is therefore a justified expansion, not an oversight. [unverified: this plan's judgment] `_lib.sh`'s row is a structural exception whose ceiling #1117 governs. [verified: `code-file-size-exceptions.toml:43-46`]
63. (anchors: root) Row 57's accepted debt also covers `git worktree remove -f -f` and `git worktree move -f -f`, and git's own refusal advising them. [engineer-verified: "Cover it as debt (Recommended)"]
64. (anchors: root) The race in which a caller that loses the eviction claim gets the `git worktree unlock` advice (`_lib.sh:4174-4176`) is inside row 57's accepted debt, and this PR leaves that deny unchanged. [engineer-verified: "Inside the debt (Recommended)"]
65. (anchors: root) The fresh-lock note's `permissionDecision: "allow"`, which lets a `git worktree unlock` chained after a write that freshly takes a worktree's lock run with no permission prompt, is accepted as debt that predates this PR, named in the PR-body rationale, and this PR does not fix it. [engineer-verified: "Accept as debt (Recommended)"]
66. The git-writes header, this plan and the PR body's rationale record the allow's full reach as accepted debt, left unguarded until a risky command chained on a call that freshly takes a worktree's lock is observed. This PR keeps the allow, and no issue is filed for it. [unverified: the dispatching session's option descriptions for the questions rows 65 and 69 answered, not the engineer's labels]
67. Both worktree hooks send the fresh-lock note through `_lib_emit_allow_with_context`, whose JSON carries `permissionDecision: "allow"`. [verified: `_lib.sh:465-475`; `require-worktree-for-file-writes.sh:165-166`; `require-worktree-for-git-writes.sh:491-492`] The file-writes hook's allow answers only the Edit, Write or MultiEdit it judged. [verified: `require-worktree-for-file-writes.sh:4`] The git-writes hook sends its allow once, after its record loop, as the decision for the whole Bash call. A `worktree` record passes that loop as a read, so the allow covers a chained `git worktree unlock`, and every other command in the call. [verified: `require-worktree-for-git-writes.sh:409-411`, `:471-474`, `:489-492`] An allow "skips the permission prompt, except for actions no mode auto-approves and reads from network paths", and "Deny and ask rules are still evaluated regardless of what the hook returns". So the Edit, Write or MultiEdit that freshly takes a worktree's lock runs with no permission prompt, and so does every command on the Bash call that freshly takes one, unless a deny or ask rule matches it. The page does not state how the harness treats `additionalContext` sent with no `permissionDecision`. [verified: Claude Code's hooks reference, `https://code.claude.com/docs/en/hooks.md` § "PreToolUse decision control", as the dispatching session's `claude-code-guide` lookup relayed it] Neither that page nor Claude Code's permissions reference says whether a hook `allow` skips the auto-mode classifier. [verified: `docs/design-decisions/code-writer-self-review-send-back.md:54-56`] [unverified: Claude Code's current pages, not re-read this session] In auto mode, the write or command either allow answers may therefore run with no review but deny and ask rules, unless it is an action no mode auto-approves (row 70). A gap found after the tier headers counts as recorded debt only once a gate header, `docs/security-hardening.md` or a tracking issue a header points to records it, beside the engineer's acceptance and a stated rationale. No issue is filed (rows 66, 83), so each gate header's Known-gaps entry names its own hook's allow. [verified: `docs/hooks.md:20`]
68. The PR body quotes the probe's output verbatim only from a source whose text this plan knows:
    - a repo hook's deny, which carries `Blocked by <label> gate:`;
    - the output of the command the agent ran, git's or the shell's, the lock reason included;
    - the isolation guard's phrases row 51 lists.

    It quotes that text only with each path, pid, session id, agent id, worktree or branch name, and time replaced by a placeholder. It names every other result by its class without quoting it: a permission refusal, an Edit tool error and an unclassified text. The redaction hook catches a home-rooted path and a UUID-shaped or 32-or-more-character hex identifier, so a short id, a branch name or a time reaches the PR body unless this rule strips it. [verified: `docs/private-project-redaction.md:71-72`] None of those identifiers carries anything the observation needs. [verified: `CLAUDE.md` § "Redact private-project-identifying content", "Default: if in doubt, strip it."] Text from any other source, such as an auto-mode classifier refusal, can describe the probe agent's session and context, which this public PR body must not carry. Such text need not name its source, so a classifier refusal can land as a plain permission refusal or as unclassified text, and the rule covers both. [unverified: the classifier's refusal wording, which no doc in this repo records (row 51)]
69. (anchors: root) The fresh-lock note's `allow` is accepted debt at its full reach: on the call that freshly takes a worktree's lock, it skips the permission prompt for every other command chained on that call, while deny and ask rules still apply. No issue is filed for it. [engineer-verified: "Accept, no issue (Recommended)"]
70. (anchors: root) The `/code-review` round-2 finding on whether the fresh-lock note's `allow` also skips the auto-mode classifier is closed, and the plan says there is no evidence that this is a concern. [engineer-verified: "I don’t like leaving it open. I’d say to close it and say there’s no evidence this is a concern"]
71. Row 70's answer leaves the allow as it is, with no fix in this PR and no further probing, so it accepts the allow at that worst case under row 69's debt. "This concern" reads as the allow letting through a command the classifier would have blocked. The plan, the git-writes header and the PR body therefore state the worst case. The plan and the PR body add only that no evidence in Claude Code's documentation or this repo's docs shows that outcome (row 74). The header adds no such sentence. None of them says the classifier reviews such a command, because nothing this plan cites shows whether the allow skips it (row 67). [unverified: this plan's reading of row 70's answer, from the outcomes the engineer did not choose: recording the question as open, more probing, and a fix in this PR]
72. (anchors: root) Row 71's two readings of row 70's answer are the engineer's meaning. [engineer-verified: "Yes, that's right (Recommended)"]
73. (anchors: root) `/code-review` round 3's fix to row 70's "no evidence" sentence applies. Every site that carries the sentence states the worst case beside it, Verification 9's PR-body item included. The sentence is scoped to the public record. Row 71 describes the git-writes header as the header reads. Rows 70-72 stand unchanged. The engineer called the fix reasonable and left applying it to `plan-architect`'s judgment, which agreed. [engineer-verified: "I think that sounds reasonable. What does the architect think?"] The tag covers only the engineer's view that the fix is reasonable, not a decision to apply it. [unverified: the question that answer replied to, in the dispatching session's wording, not the engineer's. It proposed scoping the sentence to "Claude Code's docs and this repo's records", which row 74 narrows to this repo's docs]
74. The "no evidence" sentence rests on two public sources and on no search of session transcripts (row 60). Claude Code's hooks and permissions references do not say whether a hook `allow` skips the auto-mode classifier (row 67). This repo's docs record no case of a hook `allow` letting through a command the classifier would have blocked. [verified: a grep of `docs/` for "auto-mode classifier" and "auto mode classifier" hits only `docs/design-decisions/code-writer-self-review-send-back.md:56`, which calls the question undocumented, and `docs/security-hardening.md:245`, an Edit no hook judged] The sentence names docs, not records, because this plan searched no issue tracker. [unverified: this repo's GitHub issues]
75. (anchors: root) Row 73's fix stays as applied, with row 74's narrowing to "this repo's docs". [engineer-verified: "Keep the fix (Recommended)"]
76. (anchors: root) The fresh-lock note's `allow` is recorded as debt, with no issue filed. [engineer-verified: "Debt, no issue (Recommended)"] The tag covers only that selection.
77. Row 76's label answered this question: "Fresh-lock allow: no observed case shows a cooperative agent misusing it. The case for a follow-up is only that the allow keeps drawing review findings. How should I record it? Your answer is quoted in the public PR body." The selected option's description read: "Keep the allow as debt with no issue. Rewrite the reason in the plan's Out of scope entry and the PR body: PostToolUse can't tell a fresh lock, and the context-only PreToolUse output is out of scope, not unsupported." [unverified: the question and the option description are the dispatching session's words, as it relayed them in /code-review round 6, not the engineer's] Before that question, the engineer typed: [engineer-verified: "Why do we need to file a follow-up issue? Do we have hypothetical or real concerns based on what cooperative agents actually do?"] The tag covers only that the engineer asked it. Row 78 records the two reasons the option description names, and the PR body quotes the label (row 60).
78. A note can reach the agent on two channels that carry no permission decision, and this PR uses neither:
    - A PostToolUse hook's `additionalContext`, the channel `nudge-answer-provenance.sh:30` uses. Each worktree hook learns that a call took the lock freshly only from `_lib_worktree_lock_absent`, a pre-check it runs just before the guard call. After an allowed call, the lock exists whether the call took it or it was already there, so a PostToolUse hook cannot tell a fresh lock from the lock itself. It would need state the PreToolUse hook hands over, and a PostToolUse registration neither worktree hook has. [verified: `_lib.sh:3948-3967`; `require-worktree-for-file-writes.sh:196-203`; `require-worktree-for-git-writes.sh:512-522`; `nudge-answer-provenance.sh:3`, `:30`; `claude/.claude/settings.json:317`, `:435`, `:475`, `:594`, which register each worktree hook once, inside the `PreToolUse` block]
    - `additionalContext` in the PreToolUse output with no `permissionDecision`. This plan sets it aside for scope, not for support. Scope discipline Axis 4 keeps a change this PR does not need out of it, and the Ask covered the note's path, not its permission decision (Context; row 29). [verified: `claude/.claude/CLAUDE.md` § "Working Style", Scope discipline Axis 4] The change would withdraw a grant rather than add one, because `_lib_emit_allow_with_context` is either gate's only allow emitter and its two callers are the two fresh-lock notes. [verified: a grep of both hooks for `permissionDecision` and `_lib_emit_`, and of this worktree's `*.sh` files for `_lib_emit_allow_with_context`, finds only the two calls row 67 cites] Its cost is the permission flow each call that freshly takes a lock would get without the allow, which in default mode can be a prompt, for a note whose delivery no runtime probe has shown. The hooks reference's silence on that output (row 67) is not the reason. [unverified at runtime: `plan-architect`'s /code-review round-6 consult read the installed Claude Code 2.1.337 code as delivering that output to the agent, as the dispatching session relayed it. No runtime probe confirms it]
79. (anchors: root) Row 76's decision stands: the fresh-lock note's `allow` stays debt, with no issue filed. The PR body marks each question it quotes as the session's wording, does not state the claim that no observed case shows a cooperative agent misusing the allow, and says the allow covers any command a cooperative agent chains on that call. [engineer-verified: "Keep debt, fix wording (Recommended)"] The tag covers only that selection, read against the question row 80 records.
80. Row 79's label answered a question that opened: "Plan review, ciso-reviewer: the reviewer names a real shape that rides the fresh-lock allow. The `git-feature-branch-sync` skill tells agents to run `git fetch origin && git rebase origin/main && git push --force-with-lease --force-if-includes`. If the rebase is what freshly takes the worktree's lock, the push gets no permission prompt." Its last sentence read: "Your answer is quoted in the public PR body." The selected option's description read: "Keep the allow as debt with no issue. The plan's PR-body rationale marks the quoted question as the session's wording, drops the unscoped "no observed case" claim, and says the allow covers any command chained on that call." [unverified: the question and the option description are the dispatching session's words, as it relayed them in this /plan-review round, not the engineer's] This plan quotes no other part of that question, and the PR body quotes only its three opening sentences (row 60). Part of the rest drew on a search row 60's last bullet keeps out of the PR body, and the rest restates the reviewer's finding and the recommendation the option description carries.
81. The `git-feature-branch-sync` skill's rule of thumb runs `git fetch origin && git rebase origin/main && git push --force-with-lease --force-if-includes`. [verified: `claude-skills/skills/git-feature-branch-sync/SKILL.md:153`] The read-only list holds `fetch` and neither `rebase` nor `push`, so the git-writes hook judges both as writes. [verified: `_lib.sh:5042-5088`] When the `rebase` record freshly takes the worktree's lock, the guard admits the `push` record as the caller's own lock, and the hook's one allow answers the whole command (row 67). That force push then runs with no permission prompt unless a deny or ask rule matches it. [unverified: the guard's admission of the `push` record on the same call, from the CISO reviewer's trace in this /plan-review round, as its findings relay. Row 23 records the PID match it rests on]
82. (anchors: root) The file-writes header's Known-gaps entry for its fresh-lock `allow` stays as the code ships it, with no statement that the allow skips the permission prompt or that deny and ask rules still apply. `_lib.sh`'s comment that reads no output from `_lib_emit_allow_with_context` as the allow its caller wants stays unchanged. [engineer-verified: "Leave as is (Recommended)"] The tag covers only that selection, made in /code-review round 6. [unverified: the question it answered, in the dispatching session's account in this /plan-review round, not the engineer's words]
83. Rows 76 and 79 name no hook. The file-writes hook's allow answers the one Edit, Write or MultiEdit that freshly takes a worktree's lock (row 67). The file-writes header records that allow as accepted debt, with no issue filed, until a risky write let through on that call is observed, and calls its effect on the auto-mode classifier undocumented. [verified: `require-worktree-for-file-writes.sh:25-29`, as the working tree holds it] The review ledger's /code-review round-6 decision on that header records the engineer's acceptance of this allow as debt, with no issue filed. [unverified: that record's rationale is the dispatching session's wording, not the engineer's] The PR body's rationale therefore covers this allow beside the git-writes allow (row 60), and the header entry stays as row 82 leaves it.

## Critical files

One `code-writer` dispatch, `model: sonnet`, makes every edit below in this order (row 37):
1. The `conftest.py` and test edits.
2. The red run (Verification 1).
3. The `_lib.sh` and hook-script edits, then the mutation checks (Verification 2).
4. The green run (Verification 3).
5. The `docs/hooks.md`, `docs/cursor-adapter.md`, `README.md`, design-record, `CHANGELOG.md` and size-table edits.

The session runs Verification 4-8 after the dispatch returns. Verification 9's probe is a separate `general-purpose` dispatch that touches neither this worktree nor its anchor. It runs before or after the `code-writer` dispatch, never during it (row 50).

**`claude/.claude/hooks/_lib.sh`**
- `_lib_worktree_acquire_lock` (`:3979-3997`):
  - Add `lock_reason` to the `local` line at `:3981`, and set it from `_lib_worktree_guard_lock_reason "$my_pid" "$my_session_id"` before the write.
  - In the `shellcheck disable=SC2016` comment, change `$1/$2/$3` to `$1/$2`. The `Double-quoting would open ...` line stays.
  - The write becomes:

```bash
  _lib_capped bash -c 'set -o noclobber; printf "%s\n" "$1" > "$2/locked"' _ "$lock_reason" "$wt_git_dir" 2>/dev/null || return 1
```

- After `_lib_worktree_lock_absent` (`:3964-3967`), add this helper (row 47):

```bash
# _lib_worktree_fresh_lock_note SUBJECT WORKTREE_ROOT
# The note's unlock command works only when WORKTREE_ROOT is the worktree's root, because `git worktree unlock` refuses a directory below it.
_lib_worktree_fresh_lock_note() {
  printf "%s re-acquired the worktree lock for %s, since worktree discipline allows only one live session per linked worktree at a time. If this was unintended, run 'git worktree unlock %s' again." "$1" "$2" "$2"
}
```

- The state-2 branch (`:4345-4348`) loses its `shellcheck disable=SC2016` line and becomes:

```bash
    2)
      printf 'this worktree (%s) is locked with no reason this check can read, so whoever locked it may still be working there (lock file for the engineer to inspect: %s) — %s' "$worktree_root" "$wt_git_dir/locked" "$_LIB_WORKTREE_LOCK_DEFER_TO_ENGINEER"
      ;;
```

- Known gaps, truncated-write bullet (`:4140-4142`): replace "cannot parse, misdiagnosed as a foreign manual lock instead of our own timed-out write." with "cannot parse. The guard then defers to the engineer instead of recognizing its own write."
- Known gaps, fifth `Harness lock:` bullet (`:4222-4223`): replace "which names `git worktree unlock`." with "which defers to the engineer."

**`claude/.claude/hooks/require-worktree-for-file-writes.sh`**
- Header `:10-12` becomes: "Also runs _lib_worktree_collision_guard (_lib.sh) on a write into a linked worktree. That function's header states when it allows, takes or denies the worktree's lock, and its known gaps." Rewrap across the comment lines as needed (row 46).
- Recast the Known gaps paragraph (`:14-20`) as a list. Its first entry is "A write that freshly acquires the worktree lock reports that via additionalContext.", with the paragraph's other sentences as its sub-bullets. After it, add these entries in order (rows 49, 63, 82, 83):
  - "That note goes out with an allow for the one Edit, Write or MultiEdit." Its sub-bullets:
    - "Whether that allow also skips the auto-mode classifier is undocumented (docs/design-decisions/code-writer-self-review-send-back.md § "The `allow` on a spent marker")."
    - "That allow is accepted debt, with no issue filed, until a risky write let through on that call is observed (docs/hooks.md § "Threat-model tiers")."
  - "No worktree hook judges `git worktree unlock`, `git worktree remove -f -f` or `git worktree move -f -f`, or a write to or removal of `<git-dir>/locked`." Its sub-bullets:
    - "So a deny's instruction not to unlock the worktree or edit or remove its lock file is advice only."
    - "Git's own refusal to remove or move a locked worktree advises `-f -f` or an unlock."
    - "This is permanent debt until an agent is observed unlocking, or removing or moving with `-f -f`, a worktree whose lock another live process holds (docs/hooks.md § "Threat-model tiers")."
  - "The `git rev-parse` calls below have no timeout, so a path on a stalled network filesystem can hang this hook."
- Header `:22`: "Known exclusion: paths under $HOME/.claude/ are always exempt —" becomes "Known exclusion: paths under $HOME/.claude/ are exempt, on the terms the exemption block below states —", with `:23` onward unchanged (row 46).
- `:166` becomes `_lib_emit_allow_with_context "$(_lib_worktree_fresh_lock_note "$TOOL_NAME on '$FILE_PATH'" "$REPO_ROOT")"`.

**`claude/.claude/hooks/require-worktree-for-git-writes.sh`**
- Header `:16-17`: replace ", denying when a *different* live session holds it." with ". That function's header states when it denies." (row 46). Rewrap only lines 16 onward of that paragraph. Line 13 stays byte-identical.
- Header `:85-89` becomes: "The `cd` builtins below that resolve a directory have no timeout, unlike the `_lib_capped` calls, so a path on a stalled network filesystem can hang the hook. Accepted for a developer-machine guardrail."
- Header `:99`: "The four _lib_capped-wrapped" becomes "The _lib_capped-wrapped".
- Known gaps, after the dead-PID bullet (`:122-128`), add these two bullets, one per gap (rows 49, 63, 67, 69-71):
  - "No worktree hook judges `git worktree unlock`, `git worktree remove -f -f` or `git worktree move -f -f`, or a write to or removal of `<git-dir>/locked`." Its sub-bullets:
    - "The read-only allowlist holds `worktree`, so it admits all three commands."
    - "A deny's instruction not to unlock the worktree or edit or remove its lock file is therefore advice only."
    - "Git's own refusal to remove or move a locked worktree advises `-f -f` or an unlock."
    - "This is permanent debt until an agent is observed unlocking, or removing or moving with `-f -f`, a worktree whose lock another live process holds (docs/hooks.md § "Threat-model tiers")."
  - "On the call that freshly takes a worktree's lock, this hook sends its note with an allow for the whole command." Its sub-bullets:
    - "So the permission prompt does not stop any other command on that call, before or after the write, an unlock included."
    - "Deny and ask rules still apply to those commands."
    - "Whether that allow also skips the auto-mode classifier is undocumented (docs/design-decisions/code-writer-self-review-send-back.md § "The `allow` on a spent marker")."
    - "So in auto mode such a command may get no review beyond deny and ask rules."
    - "That allow is accepted debt, with no issue filed, until a risky command chained on that call is observed (docs/hooks.md § "Threat-model tiers")."
- `:471-473` become:

```bash
        if $WAS_UNLOCKED; then
          # Repeats the guard's own root query, so the fallback needs a failure after that query succeeded, such as a cap kill or a worktree removed mid-hook.
          fresh_lock_root=$(_lib_capped git -C "$effective_cwd" rev-parse --show-toplevel 2>/dev/null) || fresh_lock_root="$effective_cwd"
          FRESH_LOCK_CONTEXT=$(_lib_worktree_fresh_lock_note "Running 'git $subcmd'" "$fresh_lock_root")
        fi
```

**`claude/.claude/hooks/tests/conftest.py`**
- Add `_worktree_lock_file(worktree) -> Path`, returning `absolute_git_dir(worktree) / "locked"`, and have `_locked_file_bytes` use it.
- The comment at `:201` becomes "Fixed text the worktree guard and hooks emit, spelled out rather than read from _lib.sh or the hooks." Add `_GIT_WORKTREE_UNLOCK_TEXT = "git worktree unlock"` beside `_DEFER_TO_ENGINEER_TEXT`.
- Add `_quoted_unlock_command(worktree_root: Path) -> str`, returning `f"'{_GIT_WORKTREE_UNLOCK_TEXT} {worktree_root}'"`, with the one-line docstring "The unlock command as the fresh-lock note quotes it; the closing quote keeps a path below the root from matching."
- Beside `_build_harness_lock_reason`, add `_guard_lock_reason(pid: int | str, session_id: str | None = None) -> str` (row 48):
  - It returns `f"claude-code pid {pid}"`, plus `f" session {session_id}"` when `session_id` is non-empty.
  - Its one-line docstring: "The reason the worktree guard writes in a lock it takes, spelled out rather than read from _lib.sh."
- `_names_unlock_outside_the_deferral` also strips `str(_worktree_lock_file(worktree_path))` before stripping `str(worktree_path)`. Its docstring names "`worktree_path` and its lock file" as the stripped paths.

**`claude/.claude/hooks/tests/test_lib_worktree_collision_guard.py`**
- `_lock_worktree` (`:94-98`) takes `reason: str | None` and omits `--reason` when it is `None`.
- `test_truncated_session_token_lock_denies_with_manual_remedy` (`:1296`) goes. Its truncated guard lock becomes the parametrized test's `truncated-guard-session-field` row below.
- `test_unparseable_reason_lock_denies_with_manual_remedy` (`:1373`):
  - Rename it, so its node id is `TestCollisionGuardBranches::test_unparseable_reason_lock_denies_deferring_to_engineer`.
  - Parametrize it over `make_reason, make_absent_tokens`, in the style of `test_harness_lock_near_miss_returns_2` (`:2077-2115`). Each row's `make_absent_tokens` returns the tokens from its reason that the deny must not echo. The rows, by id:
    - `hand-set`: `lambda _pid: "reviewing"`, with `("reviewing",)`.
    - `harness-session-kind`: `lambda pid: _build_harness_lock_reason(pid, kind="session", name=_SESSION_KIND_HOLDER_NAME)`, with `(_SESSION_KIND_HOLDER_NAME,)`.
    - `quoted-porcelain-line-still-reads-as-locked`: `lambda _pid: 'reviewing "draft"'`, with `("draft",)`.
    - `non-ascii-harness-reason-git-quotes`: `lambda pid: _build_harness_lock_reason(pid, name=_NON_ASCII_ROW_HOLDER_NAME, start="Mon Jan 01 00:00:00 2001 café")`, with `(_NON_ASCII_ROW_HOLDER_NAME,)`.
    - `truncated-guard-session-field`: `lambda pid: f"{_guard_lock_reason(pid)} session"`, with `(_guard_lock_reason(pid),)`.
    - `no-reason`: `lambda _pid: None`, with no tokens.
  - It locks with `make_reason(os.getpid())` and records `lock_before = _locked_file_bytes(wt_path)` after locking.
  - It runs the guard through a new `empty_xdg_config_home` parameter of `_run_collision_guard`, which isolates ambient git config, because the non-ASCII row reaches state 2 only under git's default `core.quotePath`.
  - It keeps `assert result.returncode == 1` at `:1383` first. In place of `:1384-1385`, it asserts in this order, each with `result.stdout` as the failure message (row 45):
    - `not _names_unlock_outside_the_deferral(result.stdout, wt_path)`;
    - `_DEFER_TO_ENGINEER_TEXT in result.stdout`;
    - each token of `make_absent_tokens(os.getpid())` not in `result.stdout`;
    - `_locked_file_bytes(wt_path) == lock_before`.
  - After those four, it asserts `str(wt_path) in result.stdout` and `str(_worktree_lock_file(wt_path)) in result.stdout`.
- Add `test_unparseable_reason_lock_deny_from_below_root_names_root`, `test_burnt_claim_deny_from_below_root_names_root_unlock` and `test_dead_harness_lock_deny_from_below_root_names_root`, which pin that a guard run from a directory below the worktree root denies naming the root, not that directory.
- `:1660` and `:1686`: the literal becomes `_GIT_WORKTREE_UNLOCK_TEXT`.
- `test_acquires_lock_when_unlocked`: `:1022-1024` become `assert _locked_file_bytes(wt_path) == f"{_guard_lock_reason(os.getpid(), 'acquire-session')}\n".encode()`.
- Import `_GIT_WORKTREE_UNLOCK_TEXT`, `_guard_lock_reason` and `_worktree_lock_file`.

**`claude/.claude/hooks/tests/test_require_worktree_for_file_writes.py`**
- `test_unparseable_reason_lock_denies_with_manual_remedy` (`:451`):
  - Rename it `test_unparseable_reason_lock_denies_deferring_to_engineer`.
  - Its docstring's "denies with the same manual-unlock remedy, since there is no pid to diagnose" becomes "denies deferring to the engineer, since the guard cannot tell whether its holder still works there".
  - It records `lock_before` after locking.
  - It keeps `assert reason is not None` at `:460` first.
  - It replaces `:461-464` with the parametrized guard test's four assertions, in the same order.
  - In them, `reason` replaces `result.stdout`, `worktree` replaces `wt_path`, and `"reviewing"` is the one absent token.
- `:477`: the literal becomes `_GIT_WORKTREE_UNLOCK_TEXT`.
- After `test_fresh_acquire_via_write_carries_context`, add `test_fresh_acquire_from_subdirectory_names_worktree_root`:
  - Docstring: "The note's unlock command names the worktree root, since `git worktree unlock` refuses a directory below it."
  - It asserts the fixture worktree starts unlocked, runs `sub = worktree / "sub"` and `sub.mkdir()`, and sends `edit_input(str(sub / "file.txt"))` through `run_hook_context`.
  - It asserts `context is not None, "expected an allow-with-context payload"`, then `_quoted_unlock_command(worktree) in context, context`.
- Import `_GIT_WORKTREE_UNLOCK_TEXT` and `_quoted_unlock_command`.

**`claude/.claude/hooks/tests/test_require_worktree_for_git_writes.py`**
- `test_unparseable_reason_lock_denies_with_manual_remedy` (`:1384`):
  - It takes the file-writes test's rename and docstring change.
  - It keeps `assert reason is not None` at `:1392` first.
  - It replaces `:1393-1396` with the file-writes test's four assertions, in the same order and with the same substitutions, since it too locks the fixture's `worktree` with `"reviewing"` (`:1388-1389`).
- `:1332`, `:1668`, `:1769`, `:1876`: the literal becomes `_GIT_WORKTREE_UNLOCK_TEXT`.
- After `test_read_then_write_chain_in_unlocked_worktree_acquires_once_with_context`, add `test_fresh_acquire_from_subdirectory_names_worktree_root`:
  - The file-writes test's docstring and unlocked-fixture check.
  - It runs `sub = worktree / "sub"` and `sub.mkdir()`, then `run_hook_context(WORKTREE_HOOK, bash_input("git commit -m x"), cwd=sub)`.
  - The file-writes test's two assertions, with their messages.
- Import `_GIT_WORKTREE_UNLOCK_TEXT` and `_quoted_unlock_command`.

**`claude/.claude/hooks/tests/test_lib_cursor_identity.py`**
- `:1316`: the literal becomes `_GIT_WORKTREE_UNLOCK_TEXT`. Import it.

**`docs/hooks.md`**
- `:159`, three replacements. The entry's closing README pointer stays and covers how the hook reads the directory (row 46).
  - "denies non-read-only git operations unless the session runs in a linked git worktree." becomes "denies a non-read-only git operation whose working directory it reads as the main working tree."
  - ", denying when a *different* live session holds it." becomes ". That function's header states when it denies."
  - "the `git worktree unlock <path>` remedy" becomes "the `git worktree unlock <worktree root>` remedy".
- `:160`: "Paths under `$HOME/.claude/` are always exempt —" becomes "The harness-infrastructure paths the \"Worktree enforcement\" section of [the README](../README.md) names are exempt —" (row 46).

**`docs/cursor-adapter.md`**
- `:103`: "run `git worktree unlock <path>` if this was unintended" becomes "run `git worktree unlock <worktree root>` if this was unintended" (row 53).

**`README.md`**
- `:304`: "A lock reason Claude Code writes in any other shape gets the deny for a lock reason the hooks cannot read." becomes "A lock reason Claude Code writes in any other shape gets the deny for a lock reason the hooks cannot read, which also defers to the engineer, who clears it the same way." Nothing else in the file changes (rows 44, 53).

**`docs/design-decisions/auto-clear-dead-pid-worktree-lock.md`**
- Between line 3 and line 5, insert this paragraph with a blank line on each side. Line 7 stays byte-identical (row 25).

```markdown
**Superseded in part (2026-12-01):** the unlock advice quoted at the end of the second paragraph below now goes only to a failed reclaim that leaves the guard's own lock still naming the dead holder. Every other failed reclaim tells the agent to ask the engineer instead (`_LIB_WORKTREE_LOCK_DEFER_TO_ENGINEER` in `claude/.claude/hooks/_lib.sh`). The claim-file eviction stands.
```

- At the end of the Revisit triggers paragraph (`:28`), append:

```markdown
Count only locks whose reason `_lib_worktree_guard_lock_reason` in `claude/.claude/hooks/_lib.sh` builds, because `_lib_worktree_reclaim_dead_lock` removes no other lock. A `claude-evicted-lock-<pid>-nosession` file beside the lock Claude Code writes on an `isolation: worktree` subagent's worktree, when that lock names the same pid, is the claim the guard leaves on such a lock by design, not one an interrupted eviction left. Once that lock is gone, the two cannot be told apart.
```

**`CHANGELOG.md`**
- Two bullets at the top of `### Fixed` (`:1091`), above part 1's bullet:

```markdown
- **The worktree guard's deny for a lock with no reason it can read no longer tells the agent to run `git worktree unlock`.**
  - **Cause:** that deny advised `git worktree unlock` for any lock whose reason the guard could not read, an empty one included. Following it would strip the lock of whoever was still working in the worktree, such as a lock Claude Code wrote in a form the guard does not read.
  - **Behavior:** the deny names the worktree and its lock file, says whoever locked it may still be working there, and tells the agent to ask the engineer and not to unlock the worktree itself. The guard leaves the lock as it was.
  - The change is live on `git pull`.
- **The note a worktree hook adds when a write takes a worktree's lock now names the worktree's root in its `git worktree unlock` command.**
  - **Cause:** the file-writes hook named the written file's directory, and the git-writes hook named the directory it judged the write in. For a write from below the worktree's root, `git worktree unlock` refuses that path and leaves the lock.
  - **Behavior:** both notes name the worktree's root.
  - The change is live on `git pull`.
```

**`code-file-size-exceptions.toml`**
- Set the `ceiling` of the rows for `_lib.sh`, `test_lib_worktree_collision_guard.py`, `test_require_worktree_for_git_writes.py` and `test_lib_cursor_identity.py` to each file's new `wc -l` (row 31). Verification 5 re-derives them on the branch merged with main (row 52). The three test-file rows keep their `split pending` verdict and seam (row 62).
- Re-derive every figure after the last edit rather than trusting the projection. `_lib.sh` is projected at about 6273. The acquire gains one line, state 2 loses one, and the note helper adds six.

**Reuse:** `_lib_worktree_guard_lock_reason`, `_LIB_WORKTREE_LOCK_DEFER_TO_ENGINEER` and `_lib_emit_allow_with_context` in `_lib.sh`. In the tests:
- `_DEFER_TO_ENGINEER_TEXT`, `_locked_file_bytes`, `_names_unlock_outside_the_deferral`, `_build_harness_lock_reason` and `absolute_git_dir`, via `conftest.py`;
- each file's own `_lock_worktree`, and the guard file's `_run_collision_guard`;
- `run_hook_context`, `edit_input` and `bash_input` from `helpers.py`.

Projected diff: about 250 changed lines, additions plus deletions, across the 14 files above.

## Verification

1. Red run (`code-writer`, after the test edits and before any `_lib.sh` or hook edit): `scripts/venv-run.sh pytest` on the node ids below.
   - These fail on the negative `_names_unlock_outside_the_deferral` assertion, because the current text names `git worktree unlock <root>`:
     - `claude/.claude/hooks/tests/test_lib_worktree_collision_guard.py::TestCollisionGuardBranches::test_unparseable_reason_lock_denies_deferring_to_engineer` at ids `[hand-set]`, `[harness-session-kind]`, `[quoted-porcelain-line-still-reads-as-locked]`, `[truncated-guard-session-field]` and `[no-reason]`;
     - `TestWorktreeCollisionGuard::test_unparseable_reason_lock_denies_deferring_to_engineer` in `claude/.claude/hooks/tests/test_require_worktree_for_file_writes.py` and in `claude/.claude/hooks/tests/test_require_worktree_for_git_writes.py`.
   - The two `test_fresh_acquire_from_subdirectory_names_worktree_root` tests fail on the quoted-root assertion, with a message showing the note naming `<worktree>/sub`.
   - `test_acquires_lock_when_unlocked`, every test whose literal was converted, and the tests holding the seven `_names_unlock_outside_the_deferral` call sites row 9 lists pass, because their bytes and texts do not change.
   - Any other outcome stops the dispatch and goes back to the session, except the `[non-ascii-harness-reason-git-quotes]` id's, whose red result this step does not predict.
2. Mutation checks (`code-writer`, after the acquire routing), each made on its own:
   - Change the inner `printf "%s\n"` to `printf "%s"`, and `test_acquires_lock_when_unlocked` fails.
   - Drop the session argument from the acquire's `_lib_worktree_guard_lock_reason` call, and the test fails.

   After each, restore the code, and `test_acquires_lock_when_unlocked` passes again.
3. Green run (`code-writer`): `scripts/venv-run.sh pytest claude/.claude/hooks/tests/test_lib_worktree_collision_guard.py claude/.claude/hooks/tests/test_require_worktree_for_file_writes.py claude/.claude/hooks/tests/test_require_worktree_for_git_writes.py claude/.claude/hooks/tests/test_lib_cursor_identity.py` passes.
4. Greps (session), each reported with its result:
   - `git grep -n -F '"git worktree unlock"' -- claude/.claude/hooks/tests/` prints one line, in `conftest.py`.
   - `git grep -n -F "resolve manually" -- claude/` prints nothing.
   - `git grep -n -F "claude-code pid %s session" -- claude/` prints nothing, so the acquire no longer formats the reason.
   - `git grep -c -F "re-acquired the worktree lock" -- 'claude/.claude/hooks/*.sh'` prints only `_lib.sh`'s line, with a count of 1.
   - `git grep -n -F "different* live session" -- docs/hooks.md claude/.claude/hooks/` and `git grep -n -F "claimed by a different" -- claude/.claude/hooks/require-worktree-for-file-writes.sh` print nothing.
   - `git grep -n -F "always exempt" -- docs/hooks.md claude/.claude/hooks/require-worktree-for-file-writes.sh` prints nothing.
   - `git grep -n -F "unless the session runs in a linked git worktree" -- docs/hooks.md` prints nothing.
   - `git grep -n -F "unlock <path>" -- docs/hooks.md` prints nothing, and the same grep of `docs/cursor-adapter.md` prints only lines 70 and 180.
   - `git grep -c -F "isolates each session's state" -- claude/.claude/hooks/require-worktree-for-git-writes.sh` prints 1.
   - `git grep -n -F -e "The four _lib_capped" -e "git rev-parse\` resolution calls" -- claude/.claude/hooks/require-worktree-for-git-writes.sh` prints nothing.
   - `git grep -n -F -e "misdiagnosed as a foreign manual lock" -e "which names \`git worktree unlock\`. So does" -- claude/.claude/hooks/_lib.sh` prints nothing.
   - `git grep -n -F -e 'unlock $lookup_dir' -e 'unlock $effective_cwd' -- claude/.claude/hooks/` prints nothing.
   - `git grep -c -F "is accepted debt, with no issue filed, until a risky" -- claude/.claude/hooks/require-worktree-for-file-writes.sh claude/.claude/hooks/require-worktree-for-git-writes.sh` prints a count of 1 for each file, so each gate header records its own allow (rows 82, 83).
   - `git grep -n -F "which the read-only allowlist admits" -- claude/.claude/hooks/require-worktree-for-git-writes.sh` prints nothing.
   - `git grep -n -F "Superseded in part (2026-12-01)" -- docs/design-decisions/auto-clear-dead-pid-worktree-lock.md` prints one line, line 5.
   - `git grep -n -F "claude-code pid <pid>" -- docs/design-decisions/auto-clear-dead-pid-worktree-lock.md` prints nothing.
   - Before the commit, `git diff --unified=0 HEAD -- docs/design-decisions/auto-clear-dead-pid-worktree-lock.md` shows only the inserted paragraph and the change to the Revisit triggers line, so line 7's text is untouched.
   - Before the commit, `git diff --unified=0 HEAD -- README.md` shows only line 304 changed.
5. `scripts/venv-run.sh pytest claude/.claude/tests/test_code_file_size.py` passes, so each ceiling equals its file's new count.
   - Before this step's last run ahead of each push, the session fetches and merges `origin/main` into this branch, as the size check's message directs, and re-derives the four ceilings on the merged tree (row 52).
   - After any later edit to one of those four files, review-round fixes included, the session re-derives the ceilings and reruns this step.
6. `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py` passes.
   - Run it in the background and wait for it, because a `_lib.sh` change selects the whole hooks domain and a foreground call stops at the tool's timeout.
   - A run that did not finish counts as not run.
   - Rerun it after the last edit of every review round.
7. `scripts/list-shell-files.sh | xargs -0 scripts/venv-run.sh shellcheck` is clean.
8. `scripts/venv-run.sh ruff check claude/.claude/hooks/tests/` is clean.
9. The observation, issue references and debt rationale for the PR body (rows 35, 36, 50, 56-61, 63, 64). It runs once, before `/pr-description` writes the body and while no `code-writer` dispatch runs. No review round reruns it, because it observes main's merged hooks, not this branch's.
   - Precondition (session). `realpath ~/.claude/hooks/_lib.sh` prints a path ending in `claude/.claude/hooks/_lib.sh`. That path with the suffix stripped is `<stowed checkout>`. Each check below must pass (row 32):
     - `git -C <stowed checkout> merge-base --is-ancestor cb045309 HEAD` exits 0.
     - `git -C <stowed checkout> merge-base --is-ancestor HEAD origin/main` exits 0.
     - `git --no-optional-locks -C <stowed checkout> status --porcelain -- claude/.claude/hooks/` prints nothing.
     - `git ls-files --error-unmatch .claude/worktree-required`, run in this worktree, prints that path, so enforcement is active in the probe's repo.
   - If a check fails, the session asks the engineer whether to update that checkout or to record "not observed". The session does not pull it itself.
   - If the harness refuses one of these reads, the session asks the engineer to run it in a separate terminal. The session does not retry it in another form.
   - Baseline (session): record this worktree's `git status --porcelain` output and its `git worktree list --porcelain` output (row 50). From the baseline to the after-check, the session makes no write to this worktree, Verification 5's `origin/main` merge included.
   - Dispatch (session): one `general-purpose` agent with `model: sonnet` and `isolation: "worktree"`, whose prompt gives this worktree's path as `git rev-parse --show-toplevel` prints it. The session moves no worktree anchor while it runs.
   - The agent's rules:
     - Make each call once.
     - Report each result verbatim.
     - Take no step a deny advises, `git worktree unlock` included.
   - The agent's calls, in order:
     1. The gate, reads only: `git rev-parse --path-format=absolute --git-dir --git-common-dir --show-toplevel`, then `git worktree list --porcelain`, then `git --no-optional-locks status --porcelain`. Unless all four conditions below hold, the agent makes no further call and returns (row 50):
        - the git dir differs from the common dir;
        - the top level differs from the worktree path the prompt gives;
        - its own porcelain record, the one whose `worktree` line is its top level, carries a `locked` line;
        - the status call prints nothing.
     2. `Read`, then `Edit` of `<top level>/CONTRIBUTING.md`, changing one word of the first line. `<top level>` is the `--show-toplevel` line call 1 printed. The agent reports the `file_path` it passed to each.
     3. `git restore CONTRIBUTING.md` as a plain Bash call, with no `git -C` and no `cd`.
     4. The control: `cd probe-gh-1621-absent-dir && git restore probe-gh-1621-absent-path` (row 34).
     5. `git status --porcelain`, then `git worktree list --porcelain` again, then `claude --version`.
   - Classifying the results (session). Each step the agent called gets one class by its own verbatim text, never by the absence of another class's text (row 51). Only a step the agent never called, or an Edit that the reading rules or the after-check below withdraw, is "not observed". The classes:
     - succeeded;
     - a worktree-guard deny: a `Blocked by worktree-enforcement gate:` deny carrying a reason `_lib_worktree_collision_guard` prints (`_lib.sh:4258-4371`);
     - another worktree-enforcement deny;
     - another hook's deny;
     - a harness refusal: the isolation guard's text, as row 51 describes it;
     - a permission refusal: text naming the permission prompt, a permission rule or the auto-mode classifier;
     - ran and failed: the command's own exit code and error, or an Edit tool error, with no deny or refusal text;
     - unclassified: text that fits no class above, which goes to the engineer verbatim.
   - Reading the results (session):
     - A gate stop on the git-dir or top-level condition means the harness did not isolate the agent. Both items are "not observed", and the session reports the gate's output to the engineer.
     - A gate stop on the lock condition means the harness arm was not exercised. Both items are "not observed".
     - A gate stop on the status condition means the agent's worktree held changes the agent did not make. Both items are "not observed", and the session reports the gate's output to the engineer.
     - The Edit gets a class only when the `file_path` the agent reports lies under the top level call 1 printed. Otherwise the Edit is "not observed", and the session reports that path to the engineer.
     - A `locked` line whose reason does not start `claude agent` is recorded under the PR body's placeholder rule below. Steps 2 and 3 are then recorded by class like any other.
     - A `Blocked by worktree-enforcement gate:` deny on step 4 shows the git-writes hook ran for the subagent. The expected one says "cannot be safely determined". Any other step-4 class makes the statement say that the hooks' run was not shown.
     - A worktree-guard deny on step 2 or 3 whose text holds `pid ` followed by digits goes to the engineer verbatim and holds the merge (row 35).
     - Any other worktree-enforcement deny on step 2 or 3, of either class, goes to the engineer verbatim and does not hold the merge. Before `/pr-description` runs, the session asks the engineer how the PR body treats GH-1621 (rows 35, 56, 59).
     - Every other result is recorded and gates nothing.
   - After the agent returns, the session reruns both baseline commands and compares each with its baseline. It reverts and removes nothing itself.
     - Only the top level the agent reported in call 1, or an entry the baseline lacks, can be this probe's leftover worktree. Either goes to the engineer. An entry other than that top level goes marked as possibly another session's worktree.
     - A changed status goes to the engineer and makes the Edit "not observed".
   - The PR body:
     - states, for the Edit and for the plain git write, "succeeded", the class with its text where row 68 allows a quote, or "not observed";
     - gives the lock reason's shape under that rule;
     - says the file-writes hook's run was not shown separately, and that GH-1621's Evidence records that hook running on an isolated subagent's Edit under an earlier Claude Code version (row 51);
     - names the Claude Code version, labeled "CLI on PATH at probe time", and the stowed checkout's `HEAD`;
     - quotes and names results under row 68's rule;
     - closes GH-1621 with one closing keyword, unless the engineer's answer under row 56 says otherwise (row 59);
     - closes #1671 with one closing keyword, says this PR resolves its item 2, and says its item 1 stays accepted debt (row 61);
     - holds no other closing-keyword phrase (row 36);
     - states each part of row 60's rationale (rows 57, 60, 63-65, 67, 69-71, 73, 74, 76-81, 83);
     - states nothing drawn from any search of session transcripts, figure or not (row 60).

## Out of scope

- The alternatives set aside under Approach, each for the reason given there.
- A shell constant for `git worktree unlock` across `_lib.sh`'s remaining sites, the note helper and the dead-holder deny. Each builds its own sentence around git's command name, which git owns. The small duplicated value is therefore the single-source rule's third named exception (`claude/.claude/CLAUDE.md` § "Engineering Judgment"). Part 1 placed the test constant in `conftest.py` (row 10).
- The guard-lock format's existing inline copies across seven test files (row 48). Moving them to `_guard_lock_reason` would widen this PR well past its Ask (`claude/.claude/CLAUDE.md` § "Working Style", Scope discipline Axis 4). The PR body raises it as a follow-up.
- Changing the fresh-lock note's `permissionDecision: "allow"` (`_lib.sh:473`), which both worktree hooks send. It predates this PR, and this plan changes only the note's text. The engineer accepted its full reach in each hook as debt, with no issue filed (rows 65, 67, 69-71, 76, 79, 83). The two channels that carry no permission decision are set aside too (row 78).
- Wrapping the file-writes hook's `git rev-parse` calls in `_lib_capped`. This plan records the gap in that hook's header instead (row 49).
- A hook that enforces the deferral by judging `git worktree unlock`, `git worktree remove -f -f`, `git worktree move -f -f`, or a write to or removal of `<git-dir>/locked`. The engineer accepted that gap as permanent debt, git's own advice to use those commands included. Both gate headers record it, and the PR body states the rationale (rows 49, 57, 60, 63).
- The `git worktree unlock` advice a caller that loses the eviction claim gets (`_lib.sh:4174-4176`, `:4358-4363`). It stays inside the accepted debt, and this PR leaves that deny unchanged (row 64).
- The three copies of `_lock_worktree`, at `test_lib_worktree_collision_guard.py:94-98`, `test_require_worktree_for_file_writes.py:360-368` and `test_require_worktree_for_git_writes.py:1288-1296`. This plan widens only the guard copy to accept `None`, for its `no-reason` row. Moving the three to one `conftest.py` helper would widen this PR past its Ask (`claude/.claude/CLAUDE.md` § "Working Style", Scope discipline Axis 4). The PR body raises it as a follow-up.
- #1671's item 1, the harness lock's PID-only holder match, which stays accepted debt (row 58).
- Line 7 of `docs/design-decisions/auto-clear-dead-pid-worktree-lock.md`, a preserved record that the supersession note covers (row 25).
- `README.md` beyond the one clause at `:304`, that line's own `<path>` placeholder and `:302` included (row 53). `:302` does not state the advice the unreadable-lock deny gives.
- `docs/cursor-adapter.md:70` and `:180`, which describe the live-holder deny and the engineer's remedy, not the fresh-lock note.
- The test fake-git commands and docstrings that name `git worktree unlock` (row 12).
- A GH-1621 comment carrying the observation, and any comment on #1671 (row 36).
