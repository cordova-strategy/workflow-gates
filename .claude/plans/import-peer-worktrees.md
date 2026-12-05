# Import a peer clone's worktrees into the live checkout

## Context

Goal: give the relocation runbook one command that brings each worktree of a second clone of this repo (the *peer clone*) into the live checkout, so no in-flight branch is lost when the checkouts are merged on each machine.

Ask: (carried from a handoff) "I need to take live work trees from both Claude config and workflow gates and merge them." (carried from a handoff) "I need to do it on 3 different machines, just me. So let's plan on doing that." (carried from a handoff) "For all machines, I want workflow-gates to ultimately end up at [the peer clone's current path]"

Why now: the relocation runbook ships as three pull requests. PR 1, the archive setup script, merged as #1679. This is PR 2. PR 3 is the runbook and merges last. It calls this script by the contract in "Interfaces PR 3 relies on" of `.claude/plans/relocation-runbook.md`. That plan is uncommitted, in the `relocation-runbook` worktree. Today nothing imports a peer clone's worktrees, so the engineer would rebuild each branch by hand on three machines.

Intended outcome: `claude/.claude/scripts/import-peer-worktrees.sh <peer>`, run from any tree of the live checkout, imports each clean peer worktree with its upstream and `agent-reviews/`, writes nothing in the peer, reports everything it skips, and ends a full run with a line starting `Import: complete`. It ships with tests, a `docs/scripts.md` entry and a CHANGELOG entry. The PR also carries PR 1's deferred docstring follow-ups in `setup-branch-records-archive.py`.

## Approach

`import-peer-worktrees.sh <peer>` is one bash script that reads the peer clone only through read-only git calls, with optional locks and fsmonitor off. For each clean peer worktree whose branch no live worktree holds, it fetches the branch into the live checkout, carries an `origin` upstream, attaches a worktree at `<live>/.claude/worktrees/<branch>` and copies `agent-reviews/`. Every other record gets a report line, and so does a failure confined to one record. A finished run ends with `Import: complete, <n> items`. A first, smaller dispatch fixes PR 1's six follow-ups.

**Contains.** The live `<b>` contains a peer tip when `git -C "$LIVE" cat-file -e <tip>^{commit}` and then `git -C "$LIVE" merge-base --is-ancestor <tip> refs/heads/<b>` both exit 0. Any other result, a missing live `<b>` included, means it does not. Both are reads, so a held branch costs no fetch.

**The run** (M1 to M4):

1. Set up, in this order:
   - Take exactly one argument, not starting with `-`, else exit 2.
   - Unset `GIT_DIR`, `GIT_WORK_TREE`, `GIT_COMMON_DIR`, `GIT_INDEX_FILE` and `GIT_CONFIG_PARAMETERS`. The last carries an inherited `git -c`, which would override the pairs below (row12).
   - Export `GIT_OPTIONAL_LOCKS=0`, `GIT_CONFIG_COUNT=2`, `GIT_CONFIG_KEY_0=status.showUntrackedFiles`, `GIT_CONFIG_VALUE_0=normal`, `GIT_CONFIG_KEY_1=core.fsmonitor` and `GIT_CONFIG_VALUE_1=false`.
   - Source `../hooks/_lib.sh` and `_worktree-lib.sh` as `worktree-ensure.sh:80-87` does, then `_branch-records-lib.sh` for `_branch_records_tree_is_plain`.
   - Define `collect_or_die` as `worktree-ensure.sh:107-113` does. It dies when `collect_all_worktrees` leaves `ALL_WT_PATHS` empty (row25). Every listing below goes through it.
2. `collect_or_die` from the working directory. `LIVE` is its first record, canonicalized.
3. Set `PEER_ARG` to `worktree_canon_path "$1"`. Every later peer call uses `PEER_ARG` or `PEER`, never `$1`. Refuse before any write, with exit 1 and no `Import:` line, when:
   - `PEER_ARG` does not start with `/`, or `git -C "$PEER_ARG" rev-parse --show-toplevel` fails;
   - the peer's absolute `--git-common-dir`, canonicalized, is the live checkout's;
   - `_lib_origin_owner_repo` fails for either checkout, or `_lib_case_insensitive_ne` finds the two results differ. The message names the checkout whose origin did not parse, or names both checkouts and says their origins differ. It prints neither result, which can carry a URL's password (row9).
4. `cd "$PEER_ARG"`, `collect_or_die`, and copy the paths, branches and prunable reasons into `PEER_*` arrays. `PEER` is the canonical first record. `cd "$LIVE"` and `collect_or_die` again, so `ALL_WT_*` holds the live list that `worktree_ensure_target_check` reads during the loop.
5. For each peer record, apply the first rule below that matches. Before the rule's line, print `outside <path>` when the record's directory exists and its canonical path is neither `PEER` nor under `PEER/`.
   - prunable: `skipped <path>: directory gone (<git's reason>)`;
   - no branch: `skipped <path>: detached HEAD`;
   - a live record holds the branch: `held <branch>: <path> and <live path>; uncommitted changes: <answer>; commits the live branch lacks: <answer>`, then any copy note and the upstream note from step 6.
     - Each answer is `yes` or `no`, or `unknown` when its probe fails, `worktree_is_clean` returning 2 included.
     - When the live path is the import target with no `agent-reviews`, and the peer worktree has one, step 6's copy runs.
   - `worktree_is_clean` returns 1 or 2: `skipped <path>: uncommitted changes`, or the probe reason on 2;
   - `worktree_ensure_name_check` prints `bad-name`: `skipped <path>: branch name not usable`. Its `git-failed` dies;
   - the branch name holds more than one `/`: `skipped <path>: branch name has more than one /`;
   - `worktree_ensure_target_check "$LIVE" "$LIVE/.claude/worktrees/<branch>"` prints: `skipped <path>: <its message>`;
   - otherwise step 6.
6. Import, writing only in the live checkout:
   - Fetch: when the live `<b>` contains the peer tip, fetch nothing. Otherwise run `git -C "$LIVE" fetch --no-tags --no-recurse-submodules "$PEER" "refs/heads/<b>:refs/heads/<b>"`, with no `+`. It runs without `--quiet`, so git's reason for a refusal reaches stderr. A failure prints `skipped <path>: fetch failed`.
   - Upstream: when the live `<b>` has no `branch.<b>.remote` and the peer's is `origin`, write the peer's `branch.<b>.merge` and then its `branch.<b>.remote`. The key this check reads then exists only once both do. A failure prints `skipped <path>: upstream not written`.
   - Add: `git -C "$LIVE" worktree add <target> <b> >&2`, as `worktree-ensure.sh:214` sends its add, so git's checkout message stays out of the report. It runs without `--quiet`, so git's reason for a failure reaches stderr. A failure prints `skipped <path>: add failed`.
   - Copy when the peer worktree has an `agent-reviews` entry, with the guards of `_branch-records-lib.sh:507-519, 572-586` (row26). Only `diff -r`'s stdout goes to `/dev/null`, so every copy command keeps its stderr, which names a failure's file and cause:
     - a symlink, a non-directory, or a tree `_branch_records_tree_is_plain` refuses is not copied, with reason `not a plain directory`;
     - `mkdir` without `-p` creates `<target>/agent-reviews`, so the run owns it, else reason `destination not created`;
     - `cp -RPp <source>/. <target>/agent-reviews`, `_branch_records_tree_is_plain` on the copy, then `diff -r` of the two (row27). A failure removes only that directory, with reason `copy failed`. A failed removal ends the run in `die`, naming the directory, because a rerun would read the partial copy as finished.

     A success gives the copy note `; agent-reviews copied`, and a failure gives `; agent-reviews not copied (<reason>)`.
   - Upstream note: when the live `<b>` has no `branch.<b>.remote` and the peer's is set and not `origin`, the line ends `; upstream not carried (<remote>)`. It names `<remote>` only when the peer's `git remote` lists it, and otherwise ends `; upstream not carried`.
   - Print `imported <b>: <path> -> <target>`, then any copy failure note and the upstream note.
7. After the records:
   - `unpushed <b>` for each peer `refs/heads/<b>` whose tip the live `<b>` does not contain and in which `git -C "$PEER" rev-list -n1 <tip> --not --remotes` finds a commit. The branches come from `git -C "$PEER" for-each-ref refs/heads`, read through a command substitution so its failure dies, unlike row25's process substitution;
   - `stashes <n>`, counted from `git -C "$PEER" stash list`;
   - `Import: complete, <n> items`, then exit 0 when `<n>` is 0, else 1. Every report line before it is an item except `stashes 0`, an `imported` line and a `held` line answering `no` twice. Those last two are items too when they carry a `not carried` or `not copied` note.

**Failures.** A failure confined to one record prints that record's line from step 5 or 6, leaves git's message on stderr, and the loop goes on. Every other failing command ends the run in `die <token> <message>` with exit 1, as `worktree-ensure.sh:70-74` does, so a run that stops early prints no `Import:` line. An exit 1 from `git config --get` means the key is unset, not a failure.

**Reruns.** A rerun finishes a partial import. A failed fetch, upstream or add leaves the branch unheld, so step 6 runs again. An add whose post-checkout hook fails is the exception: git has attached the worktree, so the branch is held at the target with no `agent-reviews`. A failed copy leaves that same state, and the `held` rule's copy finishes it. A run killed during the copy, or one that dies because a failed copy's removal failed, leaves a partial `agent-reviews` that a rerun reads as done.

**Interface changes PR 3's plan needs** (`relocation-runbook.md:96-105`, G1):

- Exit status: "the report names nothing" becomes "the report names no item", with items as step 7 defines them. Under the old wording every run exits 1, because the peer's main worktree is a `held` record whenever the live checkout holds its branch.
- Unpushed branches: "each peer branch it did not import" becomes "each peer branch whose tip the live checkout's branch of that name does not contain". A rerun cannot tell which branches an earlier run imported, and containment is what shows their commits are kept.
- Upstream: "carries each imported branch's upstream" becomes "carries an imported branch's upstream when it is on `origin`, and names any other". Step 3 checks only `origin`'s URL, so another remote could point anywhere.
- Placement (no change): `<name>` is the branch name. PR 3's row9 hedge, "only when the import keeps the peer's name", holds exactly when the peer worktree sat at `<peer>/.claude/worktrees/<branch>`.
- Containment (no change): the script refuses the live repository itself but checks no containment, so PR 3's step 4 realpath check stays the only one.

**Alternatives set aside:**

- **`--dry-run`.** The session's proposal to drop it (row5) holds. PR 3 never runs it, the real run writes only in the live checkout, and a rerun writes nothing for an imported branch.
- **An `in use` skip through `collect_process_cwds`.** No interface bullet needs it. A session still writing in a peer worktree shows on a rerun as `uncommitted changes` or `commits the live branch lacks`. Its lsof branch also replaces the caller's EXIT trap (`_worktree-lib.sh:33-34`).
- **A `default branch` verdict through `_lib_default_branch_or_guess`.** The peer's main worktree is a `held` record like any other, and its two answers say whether it holds anything the live checkout lacks.
- **An inline `git check-ref-format --branch` in place of `worktree_ensure_name_check`.** The lib function already runs it (row24). Its narrower character set only turns a rare name into a reported skip.
- **A repo argument for `collect_all_worktrees`.** It changes a function five scripts source (`_worktree-lib.sh:4-6`) for one consumer, and a `cd` reaches the same listing.
- **`git worktree repair` on the peer's directories.** It rewrites each peer worktree's `.git` file, which is a write in the peer.
- **`worktree-ensure.sh`.** It refuses an existing branch and starts from the default tip (`worktree-ensure.sh:179-214`).
- **Fetching each held branch's tip to compare it.** It writes `FETCH_HEAD` on every rerun, against "a rerun writes nothing".
- **Removing the new worktree when its copy fails, in place of the `held` copy.** It needs a `--force` removal, and a failing post-checkout hook would make every rerun remove and re-add the tree.
- **Dying on a failed add or copy.** One record that fails on every run would stop every later record, and no run would print `Import: complete`.
- **An inline `find` in place of `_branch_records_tree_is_plain`.** It would copy the function, and sourcing the lib that owns it costs one line.
- **A pure-bash `_worktree-lib.sh` function for the verdicts.** Every rule but the slash count needs a git probe, so the input matrix is one subprocess case per rule. `shell-script-conventions.md`'s extraction rule allows that.

**Root problem.** PR 3's runbook needs one command that, before the move, carries each in-flight peer branch with its upstream and `agent-reviews/` into the live checkout, writes nothing in the peer, names what it leaves behind, and says by one line whether it finished. Nothing does that today (Context).

**Givens:**

- **G1: PR 3's interface list binds this script.** Another branch owns that plan, uncommitted, so this plan proposes changes for it to absorb and edits nothing there. [verified: `relocation-runbook.md:86-105` in the `relocation-runbook` worktree]
- **G2: the repo is public.** Tests and docs use placeholder paths and branch names. [verified: repo-root `CLAUDE.md` § "Redact private-project-identifying content"]
- **G3: the move relinks worktrees only at `.claude/worktrees/<name>` and `.claude/worktrees/<ticket>/<name>`.** `relocate-claude-config.sh` is outside this plan. [verified: PR 3's row24, citing `relocate-claude-config.sh:838, 1005-1020`; the Step 3 report adds `:789-799, 855`]

**Rows:**

1. Asked whether to "create the PR 2 branch from current origin/main and run /plan-it for the import script", the engineer said "go ahead please". This approves the branch and planning the script, not any design in it. The offer's wording is the session's. [engineer-verified: "go ahead please"]
2. The engineer chose an import script over draining the peer's PRs. [unverified: PR 3's row25 records the label "Import script (Recommended)" from an earlier session]
3. The engineer called PR 1 overengineered. They prefer: [unverified: carried from earlier sessions' summaries]
    - weighing each fix's cost;
    - deletion or a narrow rewrite;
    - no shared-machine or permission hardening;
    - short, simple work.
4. The engineer chose PR 1's six follow-ups for this PR, each as a narrow rewrite or deletion. [unverified: the dispatching session's relay of #1679's review]
5. Dropping the pre-split `--dry-run` and keeping exit 2 for bad arguments are the dispatching session's proposals. [unverified: the session's, not the engineer's] PR 3's interface names no flag, and its skill cut the dry run. [verified: `relocation-runbook.md:96-105, 246`]
6. `collect_all_worktrees` runs `git worktree list --porcelain` in the working directory, takes no repo argument, and fills `ALL_WT_PATHS`, `ALL_WT_BRANCHES` and `ALL_WT_PRUNABLE_REASONS` with the main checkout first. [verified: `_worktree-lib.sh:468-509`]
7. `worktree_is_clean <path>` returns 0 for a missing directory, 2 for no `.git` or a failed `git status`, and otherwise 0 or 1 from `git --no-optional-locks status --porcelain --ignore-submodules=none`. [verified: `_worktree-lib.sh:295-310`] That status hides untracked files under `status.showUntrackedFiles=no`. [verified: the platform review's reading of `git-status.adoc:74-87` this session; not reopened here. M5's untracked-file case pins step 1's override.]
8. `worktree_ensure_target_check <canon-main> <target>` reads `ALL_WT_*` and prints `<token> <message>` for a symlinked, registered, non-directory, stray-`.git` or non-empty component, and nothing otherwise. [verified: `_worktree-lib.sh:629-687`]
9. `_lib_origin_owner_repo REPO_ROOT` prints the last two segments of origin's URL without `.git`, and returns 1 when origin is unset or does not parse. Callers compare results with `_lib_case_insensitive_ne`. A bare remote at a local path parses too, so two test clones of one bare remote match. [verified: `hooks/_lib.sh:785-827`] For a URL with userinfo and a one-segment path, the match starts after the userinfo's `:`, so the result keeps the password. [unverified: traced by hand from the `sed` at `hooks/_lib.sh:805`, by the ciso review and again this session, not run. Nothing rests on it, because step 3 prints no result.]
10. Fetching `refs/heads/b:refs/heads/b` from the peer creates b, fast-forwards it, refuses a diverged b with rc 1 and refuses a b checked out in a live worktree with rc 128. `worktree add <path> b` attaches an existing b. The peer reads, `--no-optional-locks status` and the fetch wrote nothing in the peer, and plain `git status` rewrote the peer's index. [verified: the dispatching session's scratch-clone probes this session, git 2.56.0]
11. Fetching a peer tip that is an ancestor of an unchecked-out live branch is refused as non-fast-forward. [unverified: not probed. Step 6 checks containment before fetching, so nothing rests on it.]
12. `GIT_OPTIONAL_LOCKS=0` makes every git call run as with `--no-optional-locks`, and `GIT_CONFIG_COUNT` with its numbered `GIT_CONFIG_KEY_<n>` and `GIT_CONFIG_VALUE_<n>` pairs adds config to every call, above every config file. [verified: the platform review's reading of `git.adoc:191-193, 1024-1030` and `git-config.adoc:484-494` this session; not reopened here. M5's untracked-file and fsmonitor cases pin the config pairs. No case pins the `GIT_OPTIONAL_LOCKS` export, which guards only a later peer call that reads the index, since `worktree_is_clean` already passes `--no-optional-locks` (row7).] An explicit `git -c`, which reaches a child git through `GIT_CONFIG_PARAMETERS`, overrides those pairs. [verified: the ciso review's reading of `git-config.adoc:492-494` this session; not reopened here. `isolated_git_env` drops that variable as ambient config (`tests/helpers.py:4354-4355`). The Import case's exported `GIT_CONFIG_PARAMETERS` pins step 1's unset.]
13. `worktree-ensure.sh` unsets the `GIT_*` variables (:76), sources both libs (:80-87), dies through one `die` (:70-74) and targets `$CANON_MAIN/.claude/worktrees/$BRANCH` (:192). Its header (:1-64) is the pattern for usage, ordered writes and exit codes. [verified: read this session]
14. Each new `scripts/*.sh` is bound by the executable-bit, shellcheck, `refs/remotes/origin/HEAD`-literal and memo-global-shadowing tests, and `select-tests.py` picks up the new script and test. [verified: the Step 3 report, citing `test_handoff_and_resume_skills.py:372-389`, `test_shellcheck.py:294-297`, `test_default_branch_resolution_is_shared.py`, `test_config_lib.py:3059` and `select-tests.py:786, 1064`; not reopened here]
15. `snapshot_tree` records kind, mode, link target and content but not mtime, so a same-bytes rewrite leaves it equal. [verified: `_branch_records_helpers.py:630-644`]
16. The follow-ups' premises hold. [verified: read this session, except where marked]
    - `setup-branch-records-archive.py:97-98` names the window between the create and the recheck. The marker is created at :503 and rechecked at :504, so the harmful window is a drop before :503 and a return before :504.
    - :107-108 says every undo entry is recorded after its call returns, but `link_target` is recorded first (:379-380, :506-508).
    - `test_setup_branch_records_archive_faults.py:219` names the smoke test, which never calls `ismount` [unverified: the Step 3 report].
    - :156's `NEXT_SMOKE_BLOCK` names no actor, and `docs/agent-branch-records.md:39` says the engineer runs that block. No test pins the string (grep this session).
    - :482 gives order as the reason. :483-490 reads both calls whatever the order. Only the `Archive:` line tells an off key (:487) from an unreadable one (:490).
17. Code files, tests included, stop at 1,000 lines. [verified: `docs/design-decisions/code-file-line-limit.md:24`]
18. PR 1's six follow-ups and `snapshot_tree`'s `with_mtime` keyword (Dispatch 1) stay in this plan's scope. anchors: root [engineer-verified: "Keep in PR 2 (Recommended)"]
19. This plan goes ahead at its `Projected diff:` without a split. anchors: root [engineer-verified: "Proceed anyway"]
20. The Ask line's three carried quotes still state this plan's goal. anchors: root [engineer-verified: "Yes, still the goal (Recommended)"]
21. The no-write tests reuse `capture_source_state` instead of adding `snapshot_tree`'s `with_mtime` field, which row18 had kept in scope. anchors: root [engineer-verified: "Reuse existing helper (Recommended)"]
22. `capture_source_state` records each regular file's bytes and `st_mtime_ns`, each directory's `st_mtime_ns`, each link's target and each other entry's type, but no mode. It raises on a regular file it cannot read. [verified: `_branch_records_helpers.py:747-769`]
23. With `core.fsmonitor` set, `git status` starts the fsmonitor daemon, whose socket goes in the `.git` directory, or runs the hook command the value names. [verified: the platform and ciso reviews' reading of `git-fsmonitor--daemon.adoc:55-57, 86` and git-config(1) this session; not reopened here. M5's hook case pins step 1's override.]
24. `git check-ref-format 'refs/heads/-x'` exits 0 and `git check-ref-format --branch -x` exits 128, so a peer can hold a dash-led branch. [verified: the ciso review's runs this session] `worktree_ensure_name_check` prints `bad-name` for that 128 or a character outside `[A-Za-z0-9._/-]`, and `git-failed <n>` when git cannot run. [verified: `_worktree-lib.sh:526-539`]
25. `collect_all_worktrees` reads `git worktree list` through a process substitution, so a failing git leaves the arrays empty. [verified: `_worktree-lib.sh:468-509`]
26. The archive's copy refuses a symlinked or non-directory `agent-reviews`, and a tree holding an entry that is neither a regular file nor a directory. It copies with `cp -RPp` under a directory its own `mkdir` without `-p` made, scans the copy again and runs `diff -r`, every output to `/dev/null`. `_branch_records_tree_is_plain` is a `find` without `-L`, and three scripts already source its lib. [verified: `_branch-records-lib.sh:4, 200-206, 507-519, 572-586`]
27. `cp -RPp <source>/. <dest>` copies `<source>`'s contents into an existing `<dest>` under both BSD and GNU `cp`. [unverified: recalled. The Import case's `diff -r` equality pins it.]
28. This plan goes ahead at its revised `Projected diff:` of about 740 changed lines without a split. anchors: root [engineer-verified: "Proceed anyway"]

**Mechanism justifications:**

- **M1: one bash script that reuses `_worktree-lib.sh`, `_lib.sh` and `_branch-records-lib.sh`** (anchors: root, G1, row2, row6, row8, row9, row13, row14, row24, row25, row26).
  - Bash, because every reused function is bash and `worktree-ensure.sh` is the sibling whose shape it copies.
  - The origin check calls `_lib_origin_owner_repo`, the repo's only URL normalizer. A raw URL comparison, the lighter primitive, refuses an ssh clone beside an https clone of one repository. An inline `sed` would copy the normalizer.
  - The name check calls `worktree_ensure_name_check`, so no dash-led peer branch reaches `worktree add` as an option (row24).
  - The header follows `worktree-ensure.sh:1-64`'s parts at under half its length: usage, the run's writes, the stdout grammar, exit codes and one line on the live checkout's hooks running at the add. `_worktree-lib.sh:4-6` and `_branch-records-lib.sh:4` gain the script in their "Sourced by" lists.
  - No global starts with `_lib` or `_LIB` (row14's shadowing test).
- **M2: the peer is read, never written** (anchors: root, row7, row10, row12, row23).
  - Every peer call is a read the probes cleared, run under `GIT_OPTIONAL_LOCKS=0`. The fetch runs from the live side, and `cp` and `diff` only read the peer.
  - The status override makes "untracked files included" hold whatever the peer's config says. The lighter choice, `worktree_is_clean` alone, misses untracked files under row7's config. A script-local status call would duplicate the lib's `.git` guard.
  - The fsmonitor override keeps row23's daemon and hook out of the peer, whatever any config file sets. Step 1's unset of `GIT_CONFIG_PARAMETERS` drops an inherited `git -c`, the one inherited source above the pairs (row12). The override rides on the status override's env pairs, so it adds no mechanism.
  - Every comparison against a peer tip runs in the live checkout through "contains", so a held branch writes nothing on either side.
- **M3: import by fetch and attach, idempotent per branch** (anchors: root, G3, row10, row11, row26, row27).
  - The fetch has no `+`, so a diverged live branch is reported, never overwritten (row10).
  - The target has G3's shape, and a branch with two or more `/` is skipped.
  - Upstream is carried only for `origin`, whose URL step 3 matched. Another remote's URL is unchecked, so its upstream is reported instead.
  - The upstream note is read from config on every run, so a rerun keeps reporting it until the live branch has an upstream. A `branch.<b>.remote` can hold a URL with credentials (the ciso review, not probed), so the note names only a remote the peer lists.
  - The copy keeps every guard of the archive's copy (row26). It writes only into a directory this run created, so its cleanup never removes what was there.
  - The order fetch, upstream, add, copy leaves each partial state either unheld or held at the target with no `agent-reviews`, and a rerun finishes both, apart from the residual the Reruns paragraph names. A rerun over complete imports writes nothing.
- **M4: the report and the exit rule** (anchors: root, G1, row5).
  - Each line starts with a fixed word, so a reader and the tests can find each kind. `Import: complete` prints only after step 7's counts.
  - A record's failure is an item, not a `die`, so one bad record cannot stop the other records or the `Import:` line. The one exception is a failed copy whose removal also fails (step 6).
  - The item rule leaves out lines that describe a finished import, so a rerun exits 0 once only finished imports remain. An `outside` line, a skip, a stash or an unpushed branch recurs on every run.
  - The interface changes above follow from the item rule, the containment test, the `origin`-only upstream and G3.
- **M5: tests in one new file** (anchors: root, row10, row14, row15, row17, row21, row22).
  - `test_import_peer_worktrees.py` builds two clones of one bare origin from the shared `conftest.py` and `helpers.py` builders, and names each case after the bullet of `relocation-runbook.md:97-104` it pins.
  - The no-write oracle is `capture_source_state` (row21). It records mtimes (row22), so it sees row10's index rewrite, which `snapshot_tree` cannot (row15).
  - Every case compares its whole stdout as one multiset, so an extra or missing line fails even when the item count matches.
- **M6: PR 1's follow-ups as one small dispatch** (anchors: row4, row16). Each is a short rewrite in a docstring, a message constant or a test docstring, with no behavior change.

## Critical files

Run two `code-writer` dispatches, one at a time, in either order. Their file sets do not overlap. The second only imports `capture_source_state`, which the first leaves unchanged.

**Dispatch 1: PR 1's follow-ups.** Verify with `scripts/venv-run.sh pytest claude/.claude/scripts/tests/test_setup_branch_records_archive.py claude/.claude/scripts/tests/test_setup_branch_records_archive_faults.py`, then `scripts/venv-run.sh ruff check` on the three files below.

- `claude/.claude/scripts/tests/_branch_records_helpers.py`: `snapshot_tree`'s docstring's first line becomes "A no-write oracle: equal snapshots mean no entry was added, removed or changed in kind, mode, link target or content."
- `claude/.claude/scripts/setup-branch-records-archive.py`:
  - :98 ends "and a volume that drops before the readiness file's create and returns before the recheck can pass it."
  - :108 ends "directory, because every entry but the root link is recorded for the undo only after its creating call returns."
  - :156 becomes `NEXT_SMOKE_BLOCK = "the engineer runs the smoke-test block on that folder for the tool's own message, or chooses another folder"`, 128 columns.
  - :482's docstring becomes two lines: "config-get.sh exits 1 for an off key and for an unreadable one." and "Only an off key leaves `clear-stale` with no `Archive:` line."
- `claude/.claude/scripts/tests/test_setup_branch_records_archive_faults.py`: :219's docstring becomes "Keyed to the marker file, not to a call count, so the first comparison still sees the mark."

**Dispatch 2: the import.** Verify with `scripts/venv-run.sh pytest claude/.claude/scripts/tests/test_import_peer_worktrees.py`, then Verification steps 2 and 3.

- `claude/.claude/scripts/import-peer-worktrees.sh` (new, executable), per the run above and M1. Reuse `collect_all_worktrees`, `worktree_canon_path`, `worktree_is_clean`, `worktree_ensure_name_check`, `worktree_ensure_target_check`, `_branch_records_tree_is_plain`, `_lib_origin_owner_repo` and `_lib_case_insensitive_ne`.
- `claude/.claude/scripts/_worktree-lib.sh`: add the script to the header's "Sourced by" list (:4-6).
- `claude/.claude/scripts/_branch-records-lib.sh`: add the script to the header's "Sourced by" list (:4), and `_branch_records_tree_is_plain` to its "Provides" list (:11-14).
- `claude/.claude/scripts/tests/test_import_peer_worktrees.py` (new).
  - The fixture is a bare origin from `bare_remote_with_default_branch`, with `live` and `peerside/peer` cloned from it under `tmp_path`, and a committed `.gitignore` listing `agent-reviews/`, `.claude/settings.local.json` and `.claude/worktrees/`. Runs use `_clean_env`, and peer worktrees are added with `_make_worktree`.
  - Every case compares stdout to its expected lines as one multiset (`sorted(lines) == sorted(expected)`). When the expected lines hold an `Import:` line, the case also asserts that the last line starts `Import: complete`. A case that expects no `Import:` line asserts that no line starts with `Import:`.
  - Import: `feat` (pushed, upstream `origin/feat`) and `ticket/name` (one unpushed commit). Each holds an `agent-reviews/` with a nested file. Each also holds an ignored `.claude/settings.local.json` at the worktree root. After the pushes, `git remote set-url` gives live `git@github.com:example/repo.git` and the peer `https://github.com/Example/repo`. The peer's `core.fsmonitor` then names a hook script outside the peer that creates a marker file. Run from a live linked worktree, with a `GIT_CONFIG_PARAMETERS` in the run's env that sets `core.fsmonitor` to the same hook, and assert:
    - both targets and their tips;
    - `feat`'s upstream pair;
    - `diff -r` equality of each `agent-reviews/`;
    - no `settings.local.json` in the live trees;
    - the expected stdout, ending `Import: complete, 0 items`, and exit 0;
    - an unchanged `capture_source_state(peer)`;
    - no marker file.

    Then run two positive controls. An `os.utime` with an explicit `ns=` on the peer's index must change `capture_source_state(peer)`. A plain `git -C <peer> status` must create the marker.
  - Rerun: run the Import fixture twice. The second run prints its expected stdout, in which every `held` line answers `no` twice. It leaves `capture_source_state(live)` unchanged and exits 0.
  - Report: the peer sets `status.showUntrackedFiles=no` in its own config and holds one of each fixture below. Assert the expected stdout with its item count, exit 1, and an unchanged `capture_source_state(tmp_path / "peerside")`. The fixtures:
    - a worktree with an untracked file;
    - a detached worktree at `peerside/detached`, outside the peer;
    - a worktree whose directory is gone;
    - a worktree on branch `a/b/c`;
    - a worktree on branch `-x`, set with `update-ref` and `symbolic-ref` because `git branch` refuses the name;
    - a worktree whose live target is a file;
    - a peer worktree on branch `d` with an unpushed commit, whose live `d` diverges and no live worktree holds, so its lines are `skipped <path>: fetch failed` and `unpushed d`;
    - a worktree at `peerside/peer-elsewhere`, outside the peer, which is imported. Its branch's `branch.<b>.remote` is `https://user:placeholder@example.invalid/repo`, so its line ends with the bare `; upstream not carried`, and the case asserts that `user:placeholder` appears in neither stdout nor stderr;
    - a worktree whose `agent-reviews/` holds a dangling symlink, which is imported with the note `; agent-reviews not copied (not a plain directory)`, and the case asserts that its `<target>/agent-reviews` does not exist;
    - a branch with no worktree and an unpushed commit;
    - one stash;
    - an untracked file in the peer's main worktree, which live `main` holds, so its `held` line answers `yes`, then `no`;
    - a branch a live worktree also holds, whose peer copy has an extra commit, so its `held` line answers `no`, then `yes`;
    - an upstream on a second remote.
  - Refusals, parametrized: a different origin, no origin, a live worktree as the peer, a plain directory, and a run from a directory outside any checkout. Each exits 1 with no `Import:` line and an unchanged `capture_source_state(live)`. The different-origin peer's origin is `https://user:placeholder@example.invalid/repo`. Its refusal names both checkout paths, and `placeholder` appears in neither stdout nor stderr.
  - Bad arguments, parametrized: none, two, and `--dry-run`. Each exits 2 with no `Import:` line.
  - Abort: the Import fixture, with a `_git_shim_that_fails_on_subcommand` (`conftest.py:587`) first on `PATH` failing step 7's `for-each-ref`. Assert exit 1, the Import case's record lines and no line starting `Import:`.
  - Add failure, marked `requires_non_root` (`_branch_records_helpers.py:108`): a read-only live `.claude/worktrees/` makes the add fail. Assert the `skipped <path>: add failed` line, an `Import: complete` line and exit 1. After access is restored, a rerun imports the branch.
  - Copy failure, marked `requires_non_root`: one file at mode 000 in a peer worktree's `agent-reviews/` makes `cp` fail. Assert the `imported` line's `; agent-reviews not copied (copy failed)`, exit 1 and no `<target>/agent-reviews`. After the mode is restored, a rerun's `held` line ends `; agent-reviews copied`, and `diff -r` finds the copy equal. The case takes no peer snapshot, because `capture_source_state` raises on the unreadable file (row22).
- `docs/scripts.md`: an entry after `worktree-ensure.sh`'s (:436-451). It says what the script imports (the branch, its `origin` upstream and `agent-reviews/`), what it skips and reports, that it writes nothing in the peer, and its exit codes, with step 7's item rule spelled out. PR 3's doc links this entry, so it is the item rule's durable home.
- `CHANGELOG.md`: one `[Unreleased]` entry for the script.

Changed-line budgets:

- the script at most 260;
- its test at most 445;
- the docs entry, CHANGELOG entry and two lib headers at most 30 together;
- Dispatch 1 at most 25.

Projected diff: at most 760 changed lines, the sum of the four budgets above.

## Verification

1. Both dispatches' commands above pass. Dispatch 1's pytest command runs the existing PR 1 tests unchanged, because its edits touch only docstrings and one message constant.
2. `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py`. Its selection must include `test_import_peer_worktrees.py`, `test_shellcheck.py` and the setup-archive tests (row14).
3. `scripts/venv-run.sh ruff check claude/.claude/ claude-skills/ plugins/ evals/` and `scripts/list-shell-files.sh | xargs -0 scripts/venv-run.sh shellcheck`.
4. The PR body lists each bullet of `relocation-runbook.md:97-105` with the test that pins it, which PR 3's Verification step 5 reads. It also lists the interface changes PR 3's plan needs, for that branch to absorb.
5. `/code-review`.

## Out of scope

- **Containment of the peer and the live checkout.** PR 3's step 4 checks it before the run. The script refuses only the live repository itself.
- **Detecting a process in a peer worktree.** The Approach sets it aside.
- **Carrying anything beyond each imported branch, its `origin` upstream and its `agent-reviews/`.** Stashes, tags, notes and other ignored files are reported or left, per PR 3's interface. An upstream on another remote is reported, per the upstream interface change above.
- **Branch names with more than one `/`.** The import skips them. `worktree-ensure.sh` creates such paths (`worktree-ensure.sh:192`, `_worktree-lib.sh:528`), and the move does not relink them (G3), so fixing that is its own change.
- **Editing PR 3's plan.** The interface changes above are for that branch to absorb.
- **Userinfo in `_lib_origin_owner_repo`'s result.** For a one-segment-path URL with userinfo, the parser keeps the password (row9). That behavior predates this plan and also feeds `require-respond-pr.sh` and the three `review-pr-*.sh` scripts, so stripping userinfo there is its own change. This script prints no result (step 3).
