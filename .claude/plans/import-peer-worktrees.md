# Import a peer clone's worktrees into the live checkout

## Context

Goal: give the relocation runbook one command that brings each worktree of a second clone of this repo (the *peer clone*) into the live checkout, so no in-flight branch is lost when the checkouts are merged on each machine.

Ask: (carried from a handoff) "I need to take live work trees from both Claude config and workflow gates and merge them." (carried from a handoff) "I need to do it on 3 different machines, just me. So let's plan on doing that." (carried from a handoff) "For all machines, I want workflow-gates to ultimately end up at [the peer clone's current path]"

Why now: the relocation runbook ships as three pull requests. PR 1, the archive setup script, merged as #1679. This is PR 2. PR 3 is the runbook and merges last. It calls this script by the contract in "Interfaces PR 3 relies on" of `.claude/plans/relocation-runbook.md`. That plan is uncommitted, in the `relocation-runbook` worktree. Today nothing imports a peer clone's worktrees, so the engineer would rebuild each branch by hand on three machines.

Intended outcome: `claude/.claude/scripts/import-peer-worktrees.sh <peer>`, run from any tree of the live checkout, imports each clean peer worktree with its upstream and `agent-reviews/`, writes nothing in the peer, reports everything it skips, and ends a full run with a line starting `Import: complete`. It ships with tests, a `docs/scripts.md` entry and a CHANGELOG entry. The PR also carries PR 1's deferred docstring follow-ups in `setup-branch-records-archive.py`.

## Approach

`import-peer-worktrees.sh <peer>` is one bash script that reads the peer clone only through read-only git calls, with optional locks and fsmonitor off. For each clean peer worktree whose branch no live worktree holds, it fetches the branch into the live checkout, carries an `origin` upstream, attaches a worktree at `<live>/.claude/worktrees/<branch>` and copies `agent-reviews/`. Every other record gets a report line, and so does a failure confined to one record. A finished run ends with `Import: complete, <n> items`. A first, smaller dispatch fixes PR 1's six follow-ups.

**Contains.** The live `<b>` contains a peer tip when `git -C "$LIVE" cat-file -e <tip>^{commit} 2>/dev/null` and then `git -C "$LIVE" merge-base --is-ancestor <tip> refs/heads/<b> 2>/dev/null` both exit 0. Any other result, a missing live `<b>` or a probe error included, means it does not. Both are reads, so a held branch costs no fetch. Their stderr is discarded because each prints `fatal:` for an absent object or branch, an ordinary answer here. A real error still surfaces. On a held branch, the line's second answer is `yes`, which makes it an item. On an unheld branch, the fetch reports the error itself.

**The run** (M1 to M4):

1. Set up, in this order:
   - Take exactly one argument, not starting with `-`, else exit 2.
   - Unset every variable `git rev-parse --local-env-vars` prints, before the exports. Read the list by an assignment whose failure dies, then unset each non-empty line with `unset -v -- "$name"` in a `while IFS= read -r name` loop. The reasons:
     - Git supplies the list at run time, so the script keeps no copy of it (row41).
     - The list holds `GIT_CONFIG_PARAMETERS`, which carries an inherited `git -c` that would override the pairs below (row12).
     - The list also holds `GIT_CONFIG_COUNT`, so an unset after the exports would drop the pairs.
     - The read loop passes shellcheck with no suppression, while `unset $(…)` draws SC2046 and hides git's failure (the platform review's shellcheck 0.11.0 probe).
   - Export `GIT_OPTIONAL_LOCKS=0`, `GIT_CONFIG_COUNT=2`, `GIT_CONFIG_KEY_0=status.showUntrackedFiles`, `GIT_CONFIG_VALUE_0=normal`, `GIT_CONFIG_KEY_1=core.fsmonitor` and `GIT_CONFIG_VALUE_1=false`.
   - Export `LC_ALL=C`, so the run's own add writes the untranslated `initializing` lock reason that the `held` rule matches (row32).
   - Source `../hooks/_lib.sh` and `_worktree-lib.sh` as `worktree-ensure.sh:80-87` does, then `_branch-records-lib.sh` for `_branch_records_tree_is_plain`.
   - Define `collect_or_die` as `worktree-ensure.sh:107-113` does. It dies when `collect_all_worktrees` leaves `ALL_WT_PATHS` empty (row25). Every listing below goes through it.
2. `collect_or_die` from the working directory. `LIVE` is its first record, canonicalized.
3. Set `PEER_ARG` to `worktree_canon_path "$1"`. Every later peer call uses `PEER_ARG` or `PEER`, never `$1`. Every common-dir read in this step is `git -C <dir> rev-parse --path-format=absolute --git-common-dir`, the form `hooks/_lib.sh:628, 4271, 5986` and `cleanup-merged-branches.sh:365` use, so each prints absolute and canonical rather than as a main worktree's relative `.git` (row39). Refuse before any write, with exit 1 and no `Import:` line, when:
   - `PEER_ARG` does not start with `/`, or `git -C "$PEER_ARG" rev-parse --show-toplevel` fails;
   - the peer's common dir is the live checkout's;
   - the peer's common dir is that of the checkout whose path the first line of `$HOME/.claude-config-source` holds (row30). That file is the repo's record of the stowed checkout. This refusal catches a run started in a tree of the peer with the stowed checkout as its argument.
     - The check is skipped when `HOME` is unset, the file is absent, or git reads no common dir at that path. That probe's stderr is discarded, as Contains' is, because a missing path is an ordinary answer.
     - The message names the file and the checkout it records. It gives two ways forward: run the script from a tree of that checkout with the other clone as the argument, or run `./install.sh` from the checkout meant to stay live, which rewrites the file (row30).
   - `_lib_origin_owner_repo` fails for either checkout, or `_lib_case_insensitive_ne` finds the two results differ. The message names the checkout whose origin did not parse, or names both checkouts and says their origins differ. It prints neither result, which can carry a URL's password (row9).
4. `cd "$PEER_ARG"`, `collect_or_die`, and copy the paths, branches and prunable reasons into `PEER_*` arrays. `PEER` is the canonical first record. `cd "$LIVE"` and `collect_or_die` again, so `ALL_WT_*` holds the live list that `worktree_ensure_target_check` reads during the loop.
5. For each peer record, apply the first rule below that matches. Before the rule's line, print `outside <path>` when the record's directory exists and its canonical path is neither `PEER` nor under `PEER/`.
   - prunable: `skipped <path>: directory gone (<git's reason>)`. git gives a locked record no prunable reason (row43), so a locked record whose directory is gone meets the later rules like any other. An import of it has nothing to copy, and its line names the missing path;
   - no branch: `skipped <path>: detached HEAD`;
   - a live record holds the branch: `held <branch>: <path> and <live path>; uncommitted changes: <answer>; commits the live branch lacks: <answer>`, with these answers and notes, the notes in this order:
     - The first answer is `no`, `yes` or `unknown` as `worktree_is_clean` returns 0, 1 or 2. The second is `no` when Contains holds, and `yes` otherwise, a probe error included.
     - When the live record's lock reason is exactly `initializing`, the note is `; live worktree unfinished`, and no copy runs.
     - Otherwise, step 6's copy runs and adds its note when the live path is the import target with no `agent-reviews` entry and the peer worktree has one. A dangling symlink counts as an entry.
     - Last, step 6's upstream note.
   - `worktree_is_clean` returns 1 or 2: `skipped <path>: uncommitted changes`, or the probe reason on 2;
   - `worktree_ensure_name_check` prints `bad-name`: `skipped <path>: branch name not usable`. Its `git-failed` dies;
   - the branch name holds more than one `/`: `skipped <path>: branch name has more than one /`;
   - `worktree_ensure_target_check "$LIVE" "$LIVE/.claude/worktrees/<branch>"` prints: `skipped <path>: <its message>`;
   - otherwise step 6.
6. Import, writing only in the live checkout:
   - Fetch: when the live `<b>` contains the peer tip, fetch nothing. Otherwise run `git -C "$LIVE" fetch --no-tags --no-recurse-submodules "$PEER" "refs/heads/<b>:refs/heads/<b>"`, with no `+`. It runs without `--quiet`, so git's reason for a refusal reaches stderr. A failure prints `skipped <path>: fetch failed`.
   - Upstream: when the live `<b>` has no `branch.<b>.remote` and the peer's is `origin`, write the peer's `branch.<b>.merge` and then its `branch.<b>.remote`. The key this check reads then exists only once both do. A failure prints `skipped <path>: upstream not written`.
   - Add: `git -C "$LIVE" worktree add <target> <b> >&2`, as `worktree-ensure.sh:214` sends its add, so git's checkout message stays out of the report. It runs without `--quiet`, so git's reason for a failure reaches stderr. A failure prints `skipped <path>: add failed`.
   - Copy when the peer worktree has an `agent-reviews` entry. The copy keeps the archive's source scan, its `cp -RPp <dir> <new path>` form and its verification (`_branch-records-lib.sh:508-520, 573-587`, row26), but stages the copy and renames it into place, so a present `agent-reviews` is a verified copy (row50). It runs these in order:
     - a source that `_branch_records_tree_is_plain` refuses is not copied, with reason `not a plain directory`. Its `find` runs without `-L`, so it refuses a symlinked `agent-reviews` too (row26). The run keeps no separate non-directory refusal, unlike the archive's `-e` arm (`_branch-records-lib.sh:518-520`). A regular file passes the scan, and the steps below carry it as a file, with the note `; agent-reviews copied` (row51);
     - a `<target>/agent-reviews` that exists or is a link, a dangling one included, stops the copy with reason `destination not created`. The run makes no `mkdir`. The check gives an existing entry this reason of its own, ahead of the `mv` below (row51);
     - one `&&` chain, in which a failure at any link gives reason `copy failed`:
       1. `mktemp -d "<live common dir>/agent-reviews-import.XXXXXX"` makes the staging directory `<staging>`;
       2. `cp -RPp <source> <staging>/agent-reviews`;
       3. `_branch_records_tree_is_plain <staging>/agent-reviews`;
       4. `diff -r <source> <staging>/agent-reviews`;
       5. `mv <staging>/agent-reviews <target>`. Its last operand is the worktree directory, so the copy lands at `<target>/agent-reviews` by rename(2). For a directory copy, an empty directory made there since the check above is replaced, and any other entry makes the `mv` fail, so the copy never lands inside an entry (row34, row51);
     - whatever the chain's outcome, `rm -rf <staging> || true` removes the staging directory when `mktemp` made one, and the loop goes on.

     Its streams:
     - `mktemp`: stdout read as the staging path, stderr kept.
     - `diff -r`: stdout to `/dev/null`, stderr kept.
     - `cp`, `mv` and the removal's `rm -rf`: both streams kept, unlike the archive's removal, which discards both (`_branch-records-lib.sh:196`).
     - `_branch_records_tree_is_plain`: discards `find`'s stderr (`_branch-records-lib.sh:205`).

     The kept stderr names a failure's file and cause. A success gives the copy note `; agent-reviews copied`, and a failure gives `; agent-reviews not copied (<reason>)`.
   - Upstream note: when the live `<b>` has no `branch.<b>.remote` and the peer's is set and not `origin`, the line ends `; upstream not carried (<remote>)`. It names `<remote>` only when the peer's `git remote` lists it, and otherwise ends `; upstream not carried`.
   - Print `imported <b>: <path> -> <target>`, then any copy failure note and the upstream note.
7. After the records:
   - `unpushed <b>` for each peer `refs/heads/<b>` whose tip the live `<b>` does not contain and in which `git -C "$PEER" rev-list -n1 <tip> --not --remotes` finds a commit. The branches come from `git -C "$PEER" for-each-ref refs/heads`. Read it through a command substitution so its failure dies, and walk it with step 1's read loop. Row25's process substitution would hide that failure;
   - `stashes <n>`, counted from `git -C "$PEER" stash list`;
   - `Import: complete, <n> items`, where `<n>` counts the items among the report lines before it. Every such line is an item, except:
     - `stashes 0`;
     - an `imported` line;
     - a `held` line answering `no` twice.

     An `imported` or `held` line is an item anyway when it carries any note other than `; agent-reviews copied`. The run then exits 0 when `<n>` is 0, else 1.

**Failures.** A failure confined to one record prints that record's line from step 5 or 6, leaves git's message on stderr, and the loop goes on. Every other failing command ends the run in `die <token> <message>` with exit 1, as `worktree-ensure.sh:70-74` does, so a run that stops early prints no `Import:` line. An exit 1 from `git config --get` means the key is unset, not a failure.

**Reruns.** A rerun finishes a partial import, except where noted. Each partial state, and what a rerun does with it:

- A failed fetch, upstream write or add leaves the branch unheld, so step 6 runs again.
- An add whose post-checkout hook fails has already attached the worktree. The branch is held at the target with no `agent-reviews`, and the `held` rule's copy finishes it.
- A failed copy leaves that same state, finished the same way.
- A run killed during the copy leaves that state too. Beyond it, a killed copy leaves only an inert `agent-reviews-import.*` staging directory under the live `.git`, which no rerun reads. A failed copy whose staging removal also fails leaves the same.
- A run killed during the add can leave the live record locked `initializing`. A rerun reports it as an item and does not finish it (row32). The docs entry names the live-side removal that clears it, after which a rerun imports the branch again.

One residual remains, and the docs entry names it: a held branch's peer `agent-reviews/` is neither compared nor carried, except to finish an import target that has no `agent-reviews` entry. The peer copy keeps any review a peer session writes after the import.

A `destination not created` note shows only on the run that made the import, because the entry that blocked the copy still counts on a rerun. The docs entry names that limit too.

**Interface changes PR 3's plan needs** (`relocation-runbook.md:96-105`, G1):

- Exit status: "the report names nothing" becomes "the report names no item", with items as step 7 defines them. Under the old wording every run exits 1, because the peer's main worktree is a `held` record whenever the live checkout holds its branch.
- Unpushed branches: "each peer branch it did not import" becomes "each peer branch whose tip the live checkout's branch of that name does not contain". A rerun cannot tell which branches an earlier run imported, and containment is what shows their commits are kept.
- Upstream: "carries each imported branch's upstream" (`:100`) becomes "carries an imported branch's upstream when it is on `origin`, and names any other". `:202`'s "its upstream", in the list the engineer reads before deleting the old copy, takes the same qualifier. Step 3 checks only `origin`'s URL, so another remote could point anywhere.
- Reruns: "A rerun writes nothing for a branch already imported" (`:97`, repeated at `:63` and `:246`) becomes "a rerun over a complete import writes nothing". A rerun after a failed copy writes the copy that finishes it, which the Copy failure case asserts.
- `agent-reviews/`: `:100`'s "carries each imported branch's ... `agent-reviews/`" gains "apart from the residual the `docs/scripts.md` entry names". PR 3's text on deleting the old copy (`:202`) can then point at that residual where the engineer decides.
- Duration (new): PR 3's step 4 call (`:61`) needs a timeout covering the whole run. A run makes a status probe per peer record and a checkout per import, so its time grows with the peer's worktree count. A killed run prints no `Import:` line.
- Placement (no change): `<name>` is the branch name. PR 3's row9 hedge, "only when the import keeps the peer's name", holds exactly when the peer worktree sat at `<peer>/.claude/worktrees/<branch>`.
- Containment (no change): the script refuses the live repository itself and the checkout `~/.claude-config-source` names, but checks no containment, so PR 3's step 4 realpath check stays the only one.

**Alternatives set aside:**

- **`--dry-run`.** The session's proposal to drop it (row5) holds. PR 3 never runs it, the real run writes only in the live checkout, and a rerun over complete imports writes nothing.
- **An `in use` skip through `collect_process_cwds`.** No interface bullet needs it. A session still writing files `git status` sees in a peer worktree shows on a rerun as `uncommitted changes` or `commits the live branch lacks`. A session's writes under the ignored `agent-reviews/` show as neither, a residual the Reruns paragraph names. Its lsof branch also replaces the caller's EXIT trap (`_worktree-lib.sh:33-34`).
- **A `default branch` verdict through `_lib_default_branch_or_guess`.** The peer's main worktree is a `held` record like any other, and its two answers say whether it holds anything the live checkout lacks.
- **An inline `git check-ref-format --branch` in place of `worktree_ensure_name_check`.** The lib function already runs it (row24). Its narrower character set only turns a rare name into a reported skip.
- **A repo argument for `collect_all_worktrees`.** It changes a function five scripts source (`_worktree-lib.sh:4-6`) for one consumer, and a `cd` reaches the same listing.
- **`git worktree repair` on the peer's directories.** It rewrites each peer worktree's `.git` file, which is a write in the peer.
- **`worktree-ensure.sh`.** It refuses an existing branch and starts from the default tip (`worktree-ensure.sh:179-214`).
- **Fetching each held branch's tip to compare it.** It writes `FETCH_HEAD` on every rerun, against "a rerun over complete imports writes nothing".
- **Removing the new worktree when its copy fails, in place of the `held` copy.** It needs a `--force` removal, and a failing post-checkout hook would make every rerun remove and re-add the tree.
- **Dying on a failed add or copy.** One record that fails on every run would stop every later record, and no run would print `Import: complete`.
- **An inline `find` in place of `_branch_records_tree_is_plain`.** It would copy the function, and sourcing the lib that owns it costs one line.
- **A pure-bash `_worktree-lib.sh` function for the verdicts.** Every rule but the slash count needs a git probe, so the input matrix is one subprocess case per rule. `shell-script-conventions.md`'s extraction rule allows that.
- **The script's own location as the stowed checkout, for step 3's refusal.** `$(dirname "$0")` lands inside a repository only when `~/.claude/scripts` is a folded stow link, which the platform review measured on one machine only.
- **`rev-parse --verify --quiet` as Contains' existence probe.** It quiets only the tip half, since `merge-base --is-ancestor` still prints `fatal:` for an absent live branch unless a third probe runs first.
- **Counting any locked live record as unfinished.** The worktree gate and `cleanup-merged-branches.sh` lock routine live worktrees and leave the locks in place (row33). Each such record whose branch the peer also holds would be an item on every run, the relocation session's own worktree included.
- **A trap on INT, TERM and HUP that removes a partial copy, in place of staging.** No trap runs on SIGKILL, and a removal that fails inside the trap still needs the failed-removal recovery that staging drops.
- **A pending marker that the `held` rule reads before trusting a present `agent-reviews`, in place of staging.** It adds a branch to the `held` rule, and a rerun would still have to delete the partial destination before copying again.
- **`mv <staging> <target>/agent-reviews`, guarded by repeating the destination check just before it or by checking after it that the copy did not nest.** The repeated check only narrows the window in which an entry made at that path takes the copy inside it, which the platform review ran for a real directory (row34). The after-check needs a second removal target inside an entry the run did not make. Moving `<staging>/agent-reviews` into the worktree directory closes the window through rename(2) with no added step (row51).
- **Comparing a held branch's peer `agent-reviews/` with the live copy by `diff -r`.** A live session writing reviews after the import would raise a false item, and a peer main checkout's own `agent-reviews/` a standing one. No rerun follows PR 3's session quit (`relocation-runbook.md:63, 69`), so it cannot catch the late write it targets.
- **Repeating `destination not created` on a held line through an `lstat` of the target's `agent-reviews`.** It adds a held-rule branch for a branch that tracks `agent-reviews` as a link, which the first run already reports as an item. The docs entry names the drop-out instead.
- **Copying git's repository-local list into step 1, as `gh_cli.py:149-154` does.** That copy needs a test against git's output to stay current (`test_transcript_gh_cli.py:2276-2283`), and asking git needs none.
- **A short unset list, with the no-write claim naming the variables it leaves.** That hedge would follow the claim into M2 and the docs entry, and still leave two write redirects live (row41).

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
6. `collect_all_worktrees` runs `git worktree list --porcelain` in the working directory, takes no repo argument, and fills `ALL_WT_PATHS`, `ALL_WT_BRANCHES`, `ALL_WT_LOCK_REASONS` and `ALL_WT_PRUNABLE_REASONS` with the main checkout first. [verified: `_worktree-lib.sh:468-509`]
7. `worktree_is_clean <path>` returns 0 for a missing directory, 2 for no `.git` or a failed `git status`, and otherwise 0 or 1 from `git --no-optional-locks status --porcelain --ignore-submodules=none`. [verified: `_worktree-lib.sh:295-310`] That status hides untracked files under `status.showUntrackedFiles=no`. [verified: the platform review's reading of `git-status.adoc:74-87` this session; not reopened here. M5's untracked-file case pins step 1's override.]
8. `worktree_ensure_target_check <canon-main> <target>` reads `ALL_WT_*` and prints `<token> <message>` for a symlinked, registered, non-directory, stray-`.git` or non-empty component, and nothing otherwise. [verified: `_worktree-lib.sh:629-687`]
9. `_lib_origin_owner_repo REPO_ROOT` prints the last two segments of origin's URL without `.git`, and returns 1 when origin is unset or does not parse. Callers compare results with `_lib_case_insensitive_ne`. A bare remote at a local path parses too, so two test clones of one bare remote match. [verified: `hooks/_lib.sh:785-827`] For a URL with userinfo and a one-segment path, the match starts after the userinfo's `:`, so the result keeps the password. [verified: the SDET review ran the `sed` at `hooks/_lib.sh:805` on `https://user:placeholder@example.invalid/repo` this session and got `placeholder@example.invalid/repo`; not rerun here.] The Refusals case's `placeholder` assertion rests on it, since only a kept password could fail that assertion. Step 3 prints no result.
10. Fetching `refs/heads/b:refs/heads/b` from the peer creates b, fast-forwards it, refuses a diverged b with rc 1 and refuses a b checked out in a live worktree with rc 128. `worktree add <path> b` attaches an existing b. The peer reads, `--no-optional-locks status` and the fetch wrote nothing in the peer. Plain `git status` rewrote the peer's index. [verified: the dispatching session's scratch-clone probes this session, git 2.56.0]
11. Fetching a peer tip that is an ancestor of an unchecked-out live branch is refused as non-fast-forward. [unverified: not probed. git 2.56.0's installed `pull-fetch-param.adoc:58-62` applies push's fast-forward rules to a fetch into `refs/heads/*`, read this session, but that is prose, not a run.] The script does not rest on it, because step 6 checks containment before fetching. The Report's `e` record fails an always-fetch implementation either way: a refused fetch prints `fetch failed`, and a fetch that rewound `e` would drop the tracked link, so the copy would succeed and the expected note would not print.
12. `GIT_OPTIONAL_LOCKS=0` makes every git call run as with `--no-optional-locks`. `GIT_CONFIG_COUNT`, with its numbered `GIT_CONFIG_KEY_<n>` and `GIT_CONFIG_VALUE_<n>` pairs, adds config to every call, above every config file. [verified: the platform review's reading of `git.adoc:191-193, 1024-1030` and `git-config.adoc:484-494` this session; not reopened here. M5's untracked-file and fsmonitor cases pin the config pairs. No case pins the `GIT_OPTIONAL_LOCKS` export. It guards only a later peer call that reads the index, since `worktree_is_clean` already passes `--no-optional-locks` (row7).] An explicit `git -c`, which reaches a child git through `GIT_CONFIG_PARAMETERS`, overrides those pairs. [verified: the ciso review's reading of `git-config.adoc:492-494` this session; not reopened here. `isolated_git_env` drops that variable from its base (`tests/helpers.py:4364`), so the Import case adds it to a copy of the dict that call returns, the case's run env. That case's third positive control runs the `-c` under step 1's pairs, so its pin of step 1's unset cannot pass on a `-c` git ignores.]
13. `worktree-ensure.sh` unsets four `GIT_*` variables (:76), sources both libs (:80-87), dies through one `die` (:70-74) and targets `$CANON_MAIN/.claude/worktrees/$BRANCH` (:192). Its header (:1-64) is the pattern for usage, ordered writes and exit codes. [verified: read this session]
14. Each new `scripts/*.sh` is bound by the executable-bit, shellcheck, `refs/remotes/origin/HEAD`-literal and memo-global-shadowing tests, and `select-tests.py` picks up the new script and test. [verified: the Step 3 report, citing `test_handoff_and_resume_skills.py:372-389`, `test_shellcheck.py:294-297`, `test_default_branch_resolution_is_shared.py`, `test_config_lib.py:3059` and `select-tests.py:786, 1064`; not reopened here]
15. `snapshot_tree` records kind, mode, link target and content but not mtime, so a same-bytes rewrite leaves it equal. [verified: `_branch_records_helpers.py:630-644`]
16. The follow-ups' premises hold. [verified: read this session, except where marked]
    - `setup-branch-records-archive.py:97-98` names the window between the create and the recheck. The marker is created at :503 and rechecked at :504, so the harmful window is a drop before :503 and a return before :504.
    - :107-108 says every undo entry is recorded after its call returns, but `link_target` is recorded first (:379-380, :506-508).
    - `test_setup_branch_records_archive_faults.py:219` names the smoke test, which never calls `ismount` [verified: the SDET review's reading this session; not reopened here. `smoke_test` (`setup-branch-records-archive.py:517-535`) never reaches `nearest_mount_point` or `ismount`, and the fake's two users are `test_setup_branch_records_archive_faults.py:282, 448`].
    - :156's `NEXT_SMOKE_BLOCK` names no actor, and `docs/agent-branch-records.md:39` says the engineer runs that block. No test pins the string (grep this session).
    - :482 gives order as the reason. :483-490 reads both calls whatever the order. Only the `Archive:` line tells an off key (:487) from an unreadable one (:490).
17. Code files, tests included, stop at 1,000 lines. [verified: `docs/design-decisions/code-file-line-limit.md:24`]
18. PR 1's six follow-ups and `snapshot_tree`'s `with_mtime` keyword (Dispatch 1) stay in this plan's scope. anchors: root [engineer-verified: "Keep in PR 2 (Recommended)"]
19. This plan goes ahead at its `Projected diff:` without a split. anchors: root [engineer-verified: "Proceed anyway"]
20. The Ask line's three carried quotes still state this plan's goal. anchors: root [engineer-verified: "Yes, still the goal (Recommended)"]
21. The no-write tests reuse `capture_source_state` instead of adding `snapshot_tree`'s `with_mtime` field, which row18 had kept in scope. anchors: root [engineer-verified: "Reuse existing helper (Recommended)"]
22. `capture_source_state` records each regular file's bytes and `st_mtime_ns`, each directory's `st_mtime_ns`, each link's target and each other entry's type, but no mode. It raises on a regular file it cannot read. [verified: `_branch_records_helpers.py:747-769`]
23. With `core.fsmonitor` set, `git status` starts the fsmonitor daemon or runs the hook command the value names. The daemon's socket goes in the `.git` directory. [verified: the platform and ciso reviews' reading of `git-fsmonitor--daemon.adoc:55-57, 86` and git-config(1) this session; not reopened here. M5's hook case pins step 1's override.]
24. `git check-ref-format 'refs/heads/-x'` exits 0 and `git check-ref-format --branch -x` exits 128, so a peer can hold a dash-led branch. [verified: the ciso review's runs this session] `worktree_ensure_name_check` prints `bad-name` for that 128 or a character outside `[A-Za-z0-9._/-]`, and `git-failed <n>` when git cannot run. [verified: `_worktree-lib.sh:526-539`]
25. `collect_all_worktrees` reads `git worktree list` through a process substitution, so a failing git leaves the arrays empty. [verified: `_worktree-lib.sh:468-509`]
26. The archive's copy refuses a symlinked or non-directory `agent-reviews`, and a tree holding an entry that is neither a regular file nor a directory. It copies with `cp -RPp` under a directory its own `mkdir` without `-p` made, scans the copy again and runs `diff -r`. Its `mkdir`, `cp` and `diff -r` send stdout and stderr to `/dev/null`. `_branch_records_tree_is_plain` is a `find` without `-L`. Three scripts already source its lib. [verified: `_branch-records-lib.sh:4, 201-207, 508-520, 573-587`]
27. `cp -RPp <source>/. <dest>` copies `<source>`'s contents into an existing `<dest>` under both BSD and GNU `cp`. [verified: the platform review's runs this session of BSD `/bin/cp` and GNU `gcp`, each copying a dotfile, a file and a nested directory, with `diff -r` exiting 0; not rerun here. Step 6 copies with the archive's `cp -RPp <dir> <new path>` form instead (row26), so nothing rests on this row.]
28. This plan goes ahead at its revised `Projected diff:` of about 740 changed lines without a split. anchors: root [engineer-verified: "Proceed anyway"]
29. This plan goes ahead at its `Projected diff:` of about 810 changed lines without a split, superseding row 28's figure. anchors: root [engineer-verified: "Proceed anyway"]
30. `~/.claude-config-source` holds the path of the checkout `install.sh` last ran from. `install.sh:475` writes it, and `relocate-claude-config.sh:73` reads it. PR 3's resume entry reads it as the stowed checkout's location before the move (`relocation-runbook.md:77-82`). [verified: read this session]
31. Sourcing `_lib.sh`, `_config.sh`, `_worktree-lib.sh` and `_branch-records-lib.sh` reads no path under `HOME`. [verified: grep this session of each file's top-level lines. Besides function definitions and constants, four things run at source time: `_config.sh`'s floor check (:40-68), `_lib.sh`'s source of `_config.sh` (:25), `_lib.sh`'s array fill (:5230-5237), and `_worktree-lib.sh`'s array declaration (:101).]
32. `worktree add` locks its new record with the reason `initializing` until it finishes, so a killed add can leave that record. An add under a translated locale may write another reason. [verified: `worktree-ensure.sh:13-15, 55-56` and `_worktree-lib.sh:545, 560` state both.] [unverified: no test observes git writing the reason (`test_worktree_ensure.py:37-38`). Which signals let git remove its own unfinished record is not probed. The Report's `f` record hand-seeds the lock, as that file's `add-unfinished` case does.]
33. This repo's worktree gate locks each linked worktree a session writes in, by writing `<git-dir>/locked` with the reason `claude-code pid <n> session <id>` (`_lib.sh:3988`). `worktree list --porcelain` reports that lock. The lock outlives its session, because only another session's write reclaims a dead holder's lock. `cleanup-merged-branches.sh` locks each worktree it keeps. [verified: `_lib.sh:4106-4118`, `require-worktree-for-file-writes.sh:159-166` and `cleanup-merged-branches.sh:1182` read this session, and a grep found no lock call in `record-session-end.sh`]
34. `mv <dir> <path>` moves `<dir>` inside `<path>` when `<path>` is a symlink to a directory. [verified for BSD `mv`: `mv.1:58-59, 84-98`, read this session, whose `-h` exists to stop it] [unverified for GNU `mv`: recalled, not run] It does the same when `<path>` is an existing directory. [verified: the platform review's run this session; not rerun here] So step 6's `mv` names the target worktree as its last operand, never `<target>/agent-reviews` (row51).
35. Step 3's refusal of a peer whose common dir is that of the checkout `~/.claude-config-source` names stays in this plan's scope. anchors: root [engineer-verified: "Keep all three (Recommended)"]
36. The held rule's `; live worktree unfinished` note, counted as an item, stays in this plan's scope. anchors: root [engineer-verified: "Keep all three (Recommended)"]
37. The `docs/scripts.md` entry's residuals item, naming a partial `agent-reviews` copy and a held branch's uncompared peer `agent-reviews/`, stays in this plan's scope. anchors: root [engineer-verified: "Keep all three (Recommended)"]
38. `maintenance.auto`, default true, controls whether some commands run `git maintenance run --auto` after their normal work. That run detaches by default, and each `git maintenance run` takes a lock on the object database. So a git write the run makes in the live checkout can leave a background process that changes the live repository after the run returns. Setting the key to false in a repository's own config stops it. [verified: git 2.56.0's installed `git-config.html:7170-7187` and `git-maintenance.adoc:241-243`, read this session] [unverified: the docs name no command that triggers it, so whether the run's fetch does is not checked. Whether the lock is a file under `.git/objects`, whose create and delete change the directory mtime `capture_source_state` records (row22), is not checked either. The key removes the cause whether or not either holds.]
39. `git rev-parse --path-format=absolute --git-common-dir` prints the common dir absolute and canonical. [verified: git 2.56.0's installed `git-rev-parse.adoc:246-250, 256-268`, read this session] Without the flag, a main worktree's prints as a relative `.git`. [unverified: the SDET and backend reviews' statement; not run] The Import case's `.claude-config-source` naming live main fails an implementation that compares raw output, and the Refusals case's linked-worktree argument fails one that resolves only one side.
40. `isolated_git_env(base_env, empty_xdg_config_home)` drops every ambient `GIT_CONFIG_*` variable, sets `GIT_CONFIG_GLOBAL=/dev/null` and `GIT_CONFIG_NOSYSTEM=1`, points `XDG_CONFIG_HOME` at the given empty directory, and passes a repository's own config through. [verified: `tests/helpers.py:4348-4370`] The conftest repo builders call git with the inherited environment, so the contributor's global config still reaches a fixture. [verified: `test_worktree_ensure.py:18-22` states it for the same builders]
41. `git rev-parse --local-env-vars` prints git's repository-local variables, one per line, and exits 0 outside a repository. The list holds `worktree-ensure.sh:76`'s four names, `GIT_CONFIG_PARAMETERS` and `GIT_CONFIG_COUNT`. It also holds two write redirects. `GIT_CONFIG` sends a `git config` call without `--file` to the file it names. `GIT_OBJECT_DIRECTORY` makes the directory it names the object store. [verified: `test_transcript_gh_cli.py:2276-2283` runs it in a plain directory and asserts exit 0 and that its names are a subset of the 15 at `transcript_analysis/gh_cli.py:149-154`. That each name above is printed rests on the ciso review's run on git 2.56.0 this session. The two redirects rest on the ciso review's reading of `git-config.adoc:500-505` and `git.adoc:521-525` this session. Neither is reopened here.] When `GIT_OBJECT_DIRECTORY` names the peer's store, the fetch finds every wanted object present and transfers nothing, so live's new branch points at commits only the peer's store holds. [unverified: the ciso review's trace of fetch's existence check this session; not run] An unset that leaves `GIT_CONFIG` never writes live's `branch.feat` pair, so the Import case's upstream-pair assertion, read under the base env, fails. Either path reaches it: [unverified: traced from step 6's check-then-write order, not run]
    - a check through `git config` reads the peer's `branch.feat.remote` and skips the write;
    - any other check sends the write to the peer's file.
42. A clone made with `--shared` or `--reference` reads objects through `.git/objects/info/alternates`, and a `--shared` clone starts with no object of its own. `git repack -a` in it copies the source's objects into its own pack. [verified: git 2.56.0's installed `git-clone.adoc:80-85, 103-105, 107-111`, read this session] PR 3 renames the peer (`relocation-runbook.md:201`), which breaks an absolute alternates path. [unverified: the ciso review's reading this session; not reopened here] Whether any of the engineer's live clones borrows from its peer is not known.
43. git reports a worktree record prunable only when the record is unlocked, so a locked record whose directory is gone carries no prunable reason. [unverified: the SDET review's recall of git's `should_prune_worktree` this session; not run] The worktree gate's locks outlive their sessions (row33), so a peer worktree deleted by hand can leave a locked record.
44. `claude/.claude/scripts/tests/conftest.py`, `claude/.claude/scripts/tests/test_worktree_ensure.py` and `claude/.claude/scripts/tests/_worktree_lock_helpers.py` join this plan's Critical files. anchors: root [engineer-verified: "Keep and name them in the plan (Recommended)"]
45. `claude/.claude/scripts/tests/test_worktree_lib.py` joins this plan's Critical files. anchors: root [engineer-verified: "Yes, add it (Recommended)"]
46. This plan's `Projected diff:` rises to the final measured diff, superseding row 29's figure. anchors: root [engineer-verified: "Raise to the final measured diff (Recommended)"]
47. The plan's Cases text, citations and unwritten list that the shipped tests no longer match stay unedited, and the PR body lists each departure. anchors: root [engineer-verified: "List the departures in the PR body (Recommended)"]
48. A new `claude/.claude/scripts/tests/_worktree_probe_helpers.py`, and `claude/.claude/scripts/tests/test_worktree_removal_status.py`, which takes its `has no .git` text from it, join this plan's Critical files. anchors: root [engineer-verified: "Fix all five, name the files in the plan (Recommended)"]
49. `code-file-size-exceptions.toml` joins this plan's Critical files, for the `test_worktree_lib.py` row's ceiling rising from 1977 to 1979. anchors: root [engineer-verified: "Raise the row to 1979 (Recommended)"]
50. The copy of `agent-reviews/` is staged under a temporary name, verified, then renamed into place, so a present `agent-reviews/` means a verified copy. This supersedes the partial-copy half of row 37 and the staging decline. anchors: root [engineer-verified: "Yes and ask the architect to review your fixes and come up with a strategy"]
51. `mv <dir> <existing directory>` renames `<dir>` to `<existing directory>/<last component of dir>`. When that path holds an empty directory, the rename replaces it. When it holds anything else, a link included, the rename fails rather than moving `<dir>` inside it. [verified for BSD `mv`: `mv.1:58-70, 131-133` and the macOS SDK's `rename.2:65-74, 337-345`, read this session] [unverified for GNU `mv`: not run here, and coreutils 9.12's `gmv.1:17` says only "Rename SOURCE to DEST, or move SOURCE(s) to DIRECTORY"] A regular-file `agent-reviews` passes `_branch_records_tree_is_plain`, whose `find` prints only entries that are neither regular files nor directories (`_branch-records-lib.sh:205`). `cp -RPp`, `diff -r` and that `mv` then carry it as a file. [unverified: traced, not run]
52. Step 6's staging details are this plan's and the architect's proposal, not the engineer's words. They are the staging directory under the live common dir, the `<staging>/agent-reviews` name with the target worktree as `mv`'s last operand, the destination check kept for its own reason, the removal that ignores its own failure, dropping the failed-removal `die`, and carrying a regular file. Row 50's quote answers yes and asks for the architect's strategy, and it names none of these. [unverified: the plan's and the architect's proposal, not the engineer's]

**Mechanism justifications:**

- **M1: one bash script that reuses `_worktree-lib.sh`, `_lib.sh` and `_branch-records-lib.sh`** (anchors: root, G1, row2, row6, row8, row9, row13, row14, row24, row25, row26, row32).
  - Bash, because every reused function is bash and `worktree-ensure.sh` is the sibling whose shape it copies.
  - The origin check calls `_lib_origin_owner_repo`, the repo's only URL normalizer. A raw URL comparison, the lighter primitive, refuses an ssh clone beside an https clone of one repository. An inline `sed` would copy the normalizer.
  - The name check calls `worktree_ensure_name_check`, so no dash-led peer branch reaches `worktree add` as an option (row24).
  - The header follows `worktree-ensure.sh:1-64`'s parts at under half its length:
    - usage;
    - the run's writes, with the sibling's line on git's automatic maintenance (:23-24);
    - the stdout grammar;
    - exit codes, with the sibling's line on a run its caller's timeout killed (:55-56);
    - one line on the live checkout's hooks running at the add, under `LC_ALL=C`.
  - `_worktree-lib.sh:4-6` and `_branch-records-lib.sh:4` gain the script in their "Sourced by" lists.
  - No global starts with `_lib` or `_LIB` (row14's shadowing test).
- **M2: the peer is read, never written** (anchors: root, row7, row10, row12, row23, row30, row39, row41, row42).
  - Step 3 refuses the checkout `~/.claude-config-source` names as the peer (row30). A run started in a tree of the peer with the stowed checkout as its argument would otherwise pass every refusal and import into the peer.
  - Every peer call is a read the probes cleared, run under `GIT_OPTIONAL_LOCKS=0`. The fetch runs from the live side, and `cp` and `diff` only read the peer.
  - The status override makes "untracked files included" hold whatever the peer's config says. The lighter choice, `worktree_is_clean` alone, misses untracked files under row7's config. A script-local status call would duplicate the lib's `.git` guard.
  - The fsmonitor override keeps row23's daemon and hook out of the peer, whatever any config file sets. The override rides on the status override's env pairs, so it adds no mechanism. Step 1's unset drops an inherited `git -c`, the one inherited source above the pairs (row12).
  - The same unset drops two write redirects (row41). An inherited `GIT_CONFIG` would send the run's config write to the file it names, which can be the peer's. An inherited `GIT_OBJECT_DIRECTORY` would make the directory it names live's object store. Naming the peer's store, it leaves each imported branch resting on the peer's objects, with nothing fetched. Reading the list from git leaves no copy to fall behind a git release.
  - A live clone made with `--shared` or `--reference` against the peer reaches that same state through its alternates file, which no unset reaches (row42). The docs entry names it, with git-clone(1)'s `git repack -a`, rather than the run checking for it, because no live clone is known to borrow.
  - Every comparison against a peer tip runs in the live checkout through "contains", so a held branch writes nothing on either side.
- **M3: import by fetch and attach, idempotent per branch** (anchors: root, G3, row10, row11, row26, row32, row33, row34, row43, row50, row51, row52).
  - The fetch has no `+`, so a diverged live branch is reported, never overwritten (row10).
  - The target has G3's shape, and a branch with two or more `/` is skipped.
  - Upstream is carried only for `origin`, whose URL step 3 matched. Another remote's URL is unchecked, so its upstream is reported instead.
  - The upstream note is read from config on every run, so a rerun keeps reporting it until the live branch has an upstream. A `branch.<b>.remote` can hold a URL with credentials (the ciso review, not probed), so the note names only a remote the peer lists.
  - The copy keeps the archive's source scan, `cp -RPp`, rescan and `diff -r` (row26). Where the archive copies into a directory its own `mkdir` without `-p` made, this copy fills `agent-reviews` inside a staging directory under the live `.git` and renames it into the target worktree (row50, row52). So a present `agent-reviews` is a verified copy, and the cleanup removes only the staging directory this run made. Because the `mv` names the worktree directory, an entry made at `<target>/agent-reviews` after the destination check makes the `mv` fail, or is replaced when empty, rather than taking the copy inside it (row34, row51). The destination check gives an existing entry its own reason.
  - The order fetch, upstream, add, copy leaves each partial state either unheld or held at the target with no `agent-reviews`. A rerun finishes both, except a killed add's `initializing` record, which the next bullet covers. A rerun over complete imports writes nothing.
  - A rerun reports a live record that a killed add left locked `initializing` as `live worktree unfinished`, which is an item. It copies nothing into that record. Step 1's `LC_ALL=C` keeps the run's own add writing that reason untranslated (row32).
- **M4: the report and the exit rule** (anchors: root, G1, row5).
  - Each line starts with a fixed word, so a reader and the tests can find each kind. `Import: complete` prints only after step 7's counts.
  - A record's failure is an item, not a `die`, so one bad record cannot stop the other records or the `Import:` line.
  - The item rule leaves out lines that describe a finished import, so a rerun exits 0 once only finished imports remain. Any note but `; agent-reviews copied` makes the line an item, whichever line type carries it. An `outside` line, a skip, a stash or an unpushed branch recurs on every run.
  - The interface changes above follow from the item rule, the containment test, the `origin`-only upstream and G3.
- **M5: one new test file, with shared test code defined once** (anchors: root, row6, row10, row12, row14, row15, row17, row21, row22, row31, row38, row40, row41, row44, row45).
  - `test_import_peer_worktrees.py` builds two clones of one bare origin from the shared `conftest.py` and `helpers.py` builders, and names each case after the bullet of `relocation-runbook.md:97-104` it pins.
  - The new module `_worktree_lock_helpers.py` defines the `initializing` lock reason once, for `test_import_peer_worktrees.py`, `test_worktree_ensure.py` and `test_worktree_lib.py` (row44, row45).
  - `conftest.py`'s `_git_commit_is_present` takes an optional environment, so the import test reuses it rather than copying it (row44).
  - A lock-reason constant local to the import test, the lighter choice, would copy into a second test file fixed text the code under test parses outside its process. `test-conventions/SKILL.md` § "6. Test data" bars that copy. The parsing code is `_worktree-lib.sh:560`, which matches the reason `collect_all_worktrees` reads from `git worktree list --porcelain` (row6).
  - The no-write oracle is `capture_source_state` (row21). It records mtimes (row22), so it sees row10's index rewrite, which `snapshot_tree` cannot (row15).
  - Every case compares its whole stdout as one multiset, so an extra or missing line fails even when the item count matches.
  - Every script run sets `HOME` to a directory under `tmp_path` and runs under `isolated_git_env`. So neither the contributor's `~/.claude-config-source` nor their global, XDG or system git config reaches the script (row31, row40).
  - The fixture's own git calls still run under the contributor's config, as the sibling's tests state (row40). Each clone's three config keys keep that config from deciding upstreams, hooks or background maintenance (row38).
- **M6: PR 1's follow-ups as one small dispatch** (anchors: row4, row16). Each is a short rewrite in a docstring, a message constant or a test docstring, with no behavior change.

## Critical files

Dispatch 1 has run, and its output is staged in this worktree. Run Dispatch 2. The two file sets do not overlap. From Dispatch 1's files, Dispatch 2 only imports `capture_source_state` and `requires_non_root`, which Dispatch 1 left unchanged.

**Dispatch 1: PR 1's follow-ups, staged.** Verify with `scripts/venv-run.sh pytest claude/.claude/scripts/tests/test_setup_branch_records_archive.py claude/.claude/scripts/tests/test_setup_branch_records_archive_faults.py`, then `scripts/venv-run.sh ruff check` on the three files below.

- `claude/.claude/scripts/tests/_branch_records_helpers.py`: `snapshot_tree`'s docstring's first line becomes "Equal snapshots mean no entry was added, removed or changed in kind, mode, link target or content.", followed by a line on what leaves two snapshots equal.
- `claude/.claude/scripts/setup-branch-records-archive.py`:
  - :70-72, the module docstring's smoke-test failure entry, names the engineer as the one who runs § "Setup"'s smoke-test block, matching `NEXT_SMOKE_BLOCK`.
  - :98 ends "and a volume that drops before the readiness file's create and returns before the recheck can pass it."
  - :108 ends "directory, because every entry but the root link is recorded for the undo only after its creating call returns."
  - :156 becomes `NEXT_SMOKE_BLOCK = "the engineer runs the smoke-test block on that folder for the tool's own message, or chooses another folder"`, 128 columns.
  - :482's docstring becomes two lines: "config-get.sh exits 1 for an off key and for an unreadable one." and "Only an off key leaves `clear-stale` with no `Archive:` line."
- `claude/.claude/scripts/tests/test_setup_branch_records_archive_faults.py`: :219's docstring becomes "Keyed to the marker file, not to a call count, so the mark drops when the marker is created, however many comparisons come first."

**Dispatch 2: the import.** Verify with `scripts/venv-run.sh pytest claude/.claude/scripts/tests/test_import_peer_worktrees.py claude/.claude/scripts/tests/test_worktree_ensure.py claude/.claude/scripts/tests/test_worktree_lib.py claude/.claude/scripts/tests/test_worktree_removal_status.py claude/.claude/scripts/tests/test_review_pr_checkout.py claude/.claude/scripts/tests/test_review_pr_diff.py`. The last five are the three existing test files this dispatch edits and the two other callers of `_git_commit_is_present`, whose signature `conftest.py` widens. Then stage the script, after its `chmod +x`, its test, `_worktree_lock_helpers.py` and `_worktree_probe_helpers.py` with `git add`, and run Verification steps 2 and 3. Shellcheck lists files through `git ls-files` (`scripts/list-shell-files.sh:26`), as do the line-cap, tracker-ID and lib-liveness tests, so each skips an untracked file.

- `claude/.claude/scripts/import-peer-worktrees.sh` (new, executable), per the run above and M1. Reuse `collect_all_worktrees`, `worktree_canon_path`, `worktree_is_clean`, `worktree_ensure_name_check`, `worktree_ensure_target_check`, `_branch_records_tree_is_plain`, `_lib_origin_owner_repo` and `_lib_case_insensitive_ne`.
- `claude/.claude/scripts/_worktree-lib.sh`: add the script to the header's "Sourced by" list (:4-6).
- `claude/.claude/scripts/_branch-records-lib.sh`: add the script to the header's "Sourced by" list (:4), and `_branch_records_tree_is_plain` to its "Provides" list (:11-14).
- `claude/.claude/scripts/tests/test_import_peer_worktrees.py` (new).
  - The fixture is a bare origin from `bare_remote_with_default_branch`, with `live` and `peerside/peer` cloned from it under `tmp_path`, and a committed `.gitignore` listing `agent-reviews/`, `.claude/settings.local.json` and `.claude/worktrees/`. Peer worktrees are added with `_make_worktree`.
  - Right after cloning, both clones set three keys in their own config, in the form of `test_worktree_ensure.py:10-11`:
    - `branch.autoSetupMerge=false`, not the sibling's `always`, because `always` also sets up tracking for a branch made from a local branch (git 2.56.0's `git-config.html:2432-2435`). That upstream is on no remote the peer lists, so it would add `; upstream not carried` notes;
    - `core.hooksPath` to an empty directory under `tmp_path`;
    - `maintenance.auto=false`, so no background maintenance changes a repository after a snapshot (row38).
  - Runs use `isolated_git_env(_clean_env(...), <empty directory under tmp_path>)` (row40), with `HOME` set to `tmp_path / "home"`. That directory holds a `.claude-config-source` only in cases built on the Import fixture and in one Refusals case. The test file's docstring states row40's limit: the fixture's own git calls see the contributor's config.
  - Every case compares stdout to its expected lines as one multiset (`sorted(lines) == sorted(expected)`). When the expected lines hold an `Import:` line, the case also asserts that the last line starts `Import: complete`. A case that expects no `Import:` line asserts that no line starts with `Import:`.
  - Every `capture_source_state` snapshot a case compares must hold one entry the fixture created: `.git/index` under `peer` or `live`, `peer-elsewhere/.git` under `peerside`, and the one file under the `e` record's outside directory. So a wrong root cannot pass as two empty snapshots.
  - Import. The fixture:
    - peer worktrees on `feat` (pushed, upstream `origin/feat`) and `ticket/name` (one unpushed commit);
    - in each of them, an `agent-reviews/` with a nested file and an ignored `.claude/settings.local.json` at the worktree root;
    - an `agent-reviews/` with one file in the peer's main worktree, and none in live main;
    - after the pushes, `git remote set-url` giving live `git@github.com:example/repo.git` and the peer `https://github.com/Example/repo`;
    - then the peer's `core.fsmonitor` naming a hook script outside the peer that creates a marker file;
    - a `$HOME/.claude-config-source` naming live's main path in `install.sh`'s one-line form (row30), so the run passes through that check's production branch.

    The run:
    - starts from a live linked worktree under `live/.claude/worktrees/`, at a different depth from live main, so a `$1` resolved from live main after step 4's `cd` does not reach the peer;
    - passes the peer's main path relative to that worktree;
    - carries two variables: a `GIT_CONFIG_PARAMETERS` that sets `core.fsmonitor` to the same hook (row12), and a `GIT_CONFIG` naming the peer's `.git/config` (row41). The case keeps two envs. The base env is the dict `isolated_git_env` returns, left unmodified. The run env is a copy of it with both variables added, because the call drops a `GIT_CONFIG_PARAMETERS` from its base (row40).

    Assert:
    - that the run env holds both variables and the base env neither;
    - both targets and their tips;
    - `feat`'s upstream pair;
    - `diff -r` equality of each `agent-reviews/`;
    - no `agent-reviews` in live main;
    - no `settings.local.json` in the live trees;
    - the expected stdout, ending `Import: complete, 0 items`, and exit 0;
    - no stderr line starting `fatal:`, which pins Contains' discarded stderr, since live lacks both peer tips before the fetch;
    - an unchanged `capture_source_state(peer)`;
    - no marker file.

    Every assertion's git call, `feat`'s upstream-pair read included, runs under the base env. Under the run env, `git config` reads the peer's file, so that read would pass on a run that never wrote live's pair (row41).

    Then run three positive controls:
    - an `os.utime` with an explicit `ns=` on the peer's index must change `capture_source_state(peer)`;
    - `worktree_is_clean`'s status call (`git --no-optional-locks -C <peer> status --porcelain --ignore-submodules=none`, `_worktree-lib.sh:304`), under the base env, must create the marker through the peer's own config. Then remove the marker;
    - the same status, under the run env plus step 1's two pairs, must create the marker again through the `-c` alone (row12).
  - Rerun: run the Import fixture twice. Before the second run:
    - write `<admin>/locked` for the imported `feat` worktree with the worktree gate's reason form (row33), as `test_worktree_ensure.py:640` writes its lock, so a lock other than `initializing` adds no note;
    - point `.claude-config-source` at a path that does not exist, PR 3's resume state (`relocation-runbook.md:81`);
    - then take `capture_source_state(live)`.

    Assert that the second run prints its expected stdout, in which every `held` line answers `no` twice and carries no note. Assert that no stderr line starts `fatal:`, that `capture_source_state(live)` is unchanged, and exit 0.
  - Report: the peer sets `status.showUntrackedFiles=no` in its own config and holds one of each fixture below. Assert the expected stdout with its item count, exit 1, and an unchanged `capture_source_state(tmp_path / "peerside")`. The fixtures:
    - a worktree with an untracked file;
    - a detached worktree at `peerside/detached`, outside the peer;
    - a worktree whose directory is gone;
    - a worktree on branch `a/b/c`;
    - a worktree on branch `-x`, set with `update-ref` and `symbolic-ref` because `git branch` refuses the name;
    - a worktree whose live target is a file;
    - a peer worktree on branch `d` with an unpushed commit, whose live `d` diverges and no live worktree holds, so its lines are `skipped <path>: fetch failed` and `unpushed d`;
    - a worktree at `peerside/peer-elsewhere`, outside the peer, which is imported. Its branch's `branch.<b>.remote` is `https://user:placeholder@example.invalid/repo`, so its line ends with the bare `; upstream not carried`. Assert that `user:placeholder` appears in neither stdout nor stderr;
    - a worktree whose `agent-reviews/` holds a dangling symlink, which is imported with the note `; agent-reviews not copied (not a plain directory)`. Assert that its `<target>/agent-reviews` does not exist;
    - a branch with no worktree and an unpushed commit;
    - one stash;
    - an untracked file in the peer's main worktree, which live `main` holds, so its `held` line answers `yes`, then `no`;
    - a branch a live worktree also holds, whose peer copy has an extra commit, so its `held` line answers `no`, then `yes`. The live branch has no upstream, and the peer's `branch.<b>.remote` is the same userinfo URL as `peer-elsewhere`'s, so the line ends with the bare `; upstream not carried`. The `user:placeholder` assertion covers this line too;
    - a peer worktree on branch `e` with a plain `agent-reviews/`, whose live `e` is one commit ahead and no live worktree holds. That commit tracks `agent-reviews` as a symlink to a directory that holds one file. Add it with `add -f`. The directory sits under `tmp_path`, outside `live` and `peerside`. Its line is `imported e: <path> -> <target>; agent-reviews not copied (destination not created)`. Assert that `capture_source_state` of the link's target directory is unchanged;
    - a peer worktree on branch `f` with an `agent-reviews/`, whose live worktree sits at `f`'s import target with a hand-seeded lock reason `initializing`, as `test_worktree_ensure.py`'s `add-unfinished` case does (:634-645, seeding at :640). Its `held` line answers `no` twice and ends `; live worktree unfinished`. Assert that the live worktree has no `agent-reviews`;
    - an upstream on a second remote.
  - Refusals, parametrized: a different origin, no origin, a live worktree as the peer, a plain directory, a peer that a `.claude-config-source` in the run's `HOME` names, and a run from a directory outside any checkout. Each exits 1 with no `Import:` line and an unchanged `capture_source_state(live)`.
    - The different-origin peer's origin is `https://user:placeholder@example.invalid/repo`. Assert that its refusal names both checkout paths. Assert that `placeholder` appears in neither stdout nor stderr.
    - In the `.claude-config-source` case, the file names the peer's main path and the argument is a linked worktree of the peer, so a comparison of top-level paths would not refuse it. Assert that stderr names `.claude-config-source`.
  - Bad arguments, parametrized: none, two, and `--dry-run`. Each exits 2 with no `Import:` line.
  - Abort: the Import fixture, with a `_git_shim_that_fails_on_subcommand` (`conftest.py:587`) first on `PATH` failing step 7's `for-each-ref`. Assert exit 1, the Import case's record lines and no line starting `Import:`.
  - Add failure, marked `requires_non_root` (`_branch_records_helpers.py:108`): a read-only live `.claude/worktrees/` makes the add fail. Assert the `skipped <path>: add failed` line, an `Import: complete` line and exit 1. After access is restored, a rerun imports the branch.
  - Copy failure, marked `requires_non_root`: one file at mode 000 in a peer worktree's `agent-reviews/` makes `cp` fail. Three runs:
    - First run: assert the `imported` line's `; agent-reviews not copied (copy failed)`, exit 1 and no `<target>/agent-reviews`. Assert that no `agent-reviews-import.*` entry remains under live `.git`. `ticket/name`'s copy succeeds in the same run, so this one assertion pins the staging removal after a failed copy and after a successful one.
    - Rerun before the mode is restored: assert a `held` line that answers `no` twice and ends `; agent-reviews not copied (copy failed)`. Assert that the `Import:` line counts it, and exit 1.
    - Rerun after the mode is restored: assert a `held` line ending `; agent-reviews copied`, the case's expected stdout ending `Import: complete, 0 items`, and exit 0. It is the only `held` line carrying that note, so it pins the item rule's exemption for it. Assert that `diff -r` finds the copy equal.

    The case takes no peer snapshot, because `capture_source_state` raises on the unreadable file (row22).
  - Failed removal, marked `requires_non_root`: the Copy failure case's first run, with a failing `rm` from `_failing_tool_shims` (`conftest.py:2118`) first on `PATH`. Assert that run's expected stdout, ending `Import: complete, 1 items`, exit 1 and no `feat` `<target>/agent-reviews`. Assert that at least one `agent-reviews-import.*` entry remains under live `.git`. That assertion is the staging glob's positive control, so the Copy failure case reads the entries through the same helper.
  - Killed copy: the Import fixture, with two changes:
    - an untracked file in the `ticket/name` worktree, so that record is a skip in whichever order git lists it;
    - a `cp` shim first on `PATH` that runs the real `cp` and then sends SIGKILL to its parent.

    Assert a return code of `-signal.SIGKILL`, which fails the case if the kill missed the script, and that `os.path.lexists` finds no `feat` `<target>/agent-reviews`. Assert nothing on the first run's stdout, which depends on the listing order. Then rerun without the shim. Assert the expected stdout: `feat`'s `held` line answers `no` twice and ends `; agent-reviews copied`, `ticket/name` gives `skipped <path>: uncommitted changes` and `unpushed ticket/name`, and the last line is `Import: complete, 2 items`. Assert exit 1 and `diff -r` equality of `feat`'s copy. The case asserts no `git status`, because the fixture's `.gitignore` lists `agent-reviews/`, so status cannot see a partial copy.
- `claude/.claude/scripts/tests/conftest.py`: `_git_commit_is_present` takes an optional environment, so the import test reuses it (row44).
- `claude/.claude/scripts/tests/test_worktree_ensure.py`: its `initializing` lock seed uses the shared constant and `_lock_worktree` (row44).
- `claude/.claude/scripts/tests/_worktree_lock_helpers.py` (new): the one definition of the `initializing` lock reason that the three test files M5 names use (row44, row45).
- `claude/.claude/scripts/tests/test_worktree_lib.py`: its `add-unfinished` record and its near-miss case take the lock reason from the shared constant (row45). Its two `has no .git` assertions take the text from `no_git_reason` (row48).
- `claude/.claude/scripts/tests/_worktree_probe_helpers.py` (new): defines `no_git_reason` (row48). It holds the one spelling of the `has no .git` text that `_worktree-lib.sh`'s probes set and their callers print. `test_import_peer_worktrees.py`, `test_worktree_lib.py` and `test_worktree_removal_status.py` use it.
- `claude/.claude/scripts/tests/test_worktree_removal_status.py`: its two `has no .git` assertions take the text from `no_git_reason` (row48).
- `code-file-size-exceptions.toml`: the `test_worktree_lib.py` row's ceiling rises from 1977 to 1979 for the two import lines (row49).
- `docs/scripts.md`: an entry after `worktree-ensure.sh`'s (:436-451). PR 3's doc links this entry, so it is the item rule's durable home. It says:
  - what it imports: the branch, its `origin` upstream and `agent-reviews/`;
  - what it skips and reports;
  - that it writes nothing in the peer;
  - its exit codes, and that a refusal or a failure that ends the run prints no `Import:` line;
  - step 7's item rule, spelled out;
  - the residual the Reruns paragraph names, with the `diff -r` check that catches a review the peer wrote after the import, and that a `destination not created` note shows only on the run that made the import;
  - for `; live worktree unfinished`, a pointer to the `add-unfinished` bullet in `worktree-ensure.sh`'s entry (`docs/scripts.md:445`) for the removal, and that a rerun then imports the branch again;
  - that a live checkout whose `.git/objects/info/alternates` names the peer's object store, as a `--shared` or `--reference` clone's does, keeps the imported branches on the peer's objects, so `git repack -a` runs in it before the peer moves (row42).
- `CHANGELOG.md`: one `[Unreleased]` entry for the script.

Changed lines per bucket, measured rather than budgeted (row46):

- the script, 307;
- its test, 586;
- the docs entry, CHANGELOG entry and two lib headers, 34 together;
- Dispatch 1, 24;
- the shared test helpers in `conftest.py`, `test_worktree_ensure.py` and `_worktree_lock_helpers.py`, 14 together.

Each figure is a measurement taken when this revision was written. The staff-sdet review took it with `git diff --numstat 066a6bf6`, the merge-base, over `claude`, `docs` and `CHANGELOG.md`, staged and unstaged together. This revision did not rerun it. The figures predate `test_worktree_lib.py`'s edit (row45) and the code fixes still pending. Row 46 records the engineer raising row 29's 810 to the final measured diff. Verification step 5 measures that diff once those fixes land, and the PR body quotes it in place of the figure below.

Projected diff: about 965 changed lines, the sum of the five measurements above.

## Verification

1. Both dispatches' commands above pass. Dispatch 1's pytest command runs the existing PR 1 tests unchanged, because its edits touch only docstrings and one message constant.
2. With the four new files staged (Dispatch 2's verify line), `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py`. The `select-tests: running` line it prints to stderr must name `claude/.claude/scripts/tests` and `claude/.claude/hooks/tests`, or say it runs the full suite (`select-tests.py:1545-1552`).
   - The first directory holds the setup-archive tests and every test file Dispatch 2's verify line runs.
   - The second holds `test_shellcheck.py` (row14).
   - The line names directories, not files, so step 1 is what runs each edited test file and each caller of `_git_commit_is_present` by name.
3. `scripts/venv-run.sh ruff check claude/.claude/ claude-skills/ plugins/ evals/` and `scripts/list-shell-files.sh | xargs -0 scripts/venv-run.sh shellcheck`.
4. Once `test_worktree_lib.py`'s edit lands, `git grep -n -e '"initializing' -e "'initializing" -- claude/.claude/scripts/tests` prints only `_worktree_lock_helpers.py`'s definition (row45). The near-miss case in `test_worktree_lib.py` builds its value from `ADD_IN_FLIGHT_LOCK_REASON`. Likewise, `git grep -n 'has no \.git' -- claude/.claude/scripts/tests` prints only `_worktree_probe_helpers.py`'s definition (row48). Step 1 cannot catch a leftover literal, because a test passes with the literal as well as with the shared value.
5. Once the pending code fixes land, `test_worktree_lib.py`'s edit included, rerun `git diff --numstat` against the branch's merge-base with `origin/main`, over `claude`, `docs`, `CHANGELOG.md` and `code-file-size-exceptions.toml`, with every new file staged. The merge-base was `066a6bf6` when this revision was written. Sum the result into the five buckets above, with `test_worktree_lib.py`, `_worktree_probe_helpers.py`, `test_worktree_removal_status.py` and `code-file-size-exceptions.toml` in the shared test helpers. That total is row 46's final measured diff, and the PR body quotes it.
6. The PR body lists each bullet of `relocation-runbook.md:97-105` with the test that pins it, which PR 3's Verification step 5 reads. It also lists each place where the shipped tests no longer match this plan's Cases text, citations or unwritten list (row47). That list names the two-records-on-one-branch test, which no Cases bullet describes. Build both lists by reading the shipped tests, not this plan's Cases text. The PR body also lists the interface changes PR 3's plan needs, for that branch to absorb.
7. `/code-review`.

## Out of scope

- **Containment of the peer and the live checkout.** PR 3's step 4 checks it before the run. The script refuses only the live repository itself and the checkout `~/.claude-config-source` names.
- **Detecting a process in a peer worktree.** The Approach sets it aside.
- **Carrying anything beyond each imported branch, its `origin` upstream and its `agent-reviews/`.** Stashes, tags, notes and other ignored files are reported or left, per PR 3's interface. An upstream on another remote is reported, per the upstream interface change above.
- **Branch names with more than one `/`.** The import skips them. `worktree-ensure.sh` creates such paths (`worktree-ensure.sh:192`, `_worktree-lib.sh:528`), and the move does not relink them (G3), so fixing that is its own change.
- **Editing PR 3's plan.** The interface changes above are for that branch to absorb.
- **Userinfo in `_lib_origin_owner_repo`'s result.** For a one-segment-path URL with userinfo, the parser keeps the password (row9). That behavior predates this plan and also feeds `require-respond-pr.sh` and the three `review-pr-*.sh` scripts, so stripping userinfo there is its own change. This script prints no result (step 3).
- **Checking each peer record's path against the peer repository.**
  - A crafted path reaches the script because `collect_all_worktrees` parses porcelain without `-z` (`_worktree-lib.sh:507`). All five of its sourcers share that parser, so the fix belongs in the lib, as its own change.
  - A stale record needs an unpruned peer worktree whose exact path another repository's checkout later reuses.
  - Outside `PEER`, the `outside` line already makes such a record an item.
- **`worktree-ensure.sh:76`'s four-name unset.** It leaves row41's `GIT_CONFIG` and `GIT_OBJECT_DIRECTORY` redirects live for that script's own writes, so widening it is its own change.
- **Cases left unwritten:**
  - A failing live write of `branch.<b>.merge`. It needs a 10-line shim case for a two-line write order that step 6 already states, and only a failing live `git config` write triggers it.
  - A peer worktree whose `git status` fails. Its corrupt-index recipe is unprobed, and a failing peer status is rare. Step 5 states what the `unknown` answer and the skip print.
  - A rerun of the `e` record, or a branch that tracks a dangling `agent-reviews` link. Record `e`'s link points at a directory, so its rerun cannot tell a test that follows the link from one that does not. A dangling-link fixture would add a branch and a run only to pin a residual the docs entry names.
  - A locked peer record whose directory is gone. Step 5 states its outcome, which carries the branch with nothing to copy, and the binding test budget has no room for a second gone record (row43).
