# transcript-analysis.py reference: routing gate

These subcommands measure whether routing `/code-review` rounds through `review-orchestrator` pays off: the routing gate's cost guard, and the study of its effect on review rounds and PR cost.

[`transcript-analysis.md`](transcript-analysis.md) holds the index of which file has each subcommand, and the shared rules, which include scope and publication safety.

## routing-guard

**Purpose.** Capture each sampled branch's review loops per account, then compute the cost guard of the review-orchestrator routing gate: the net cost per review loop, key-on minus key-off, with its 95% bootstrap interval. The guard's definitions are fixed in `docs/design-decisions/review-orchestrator-routing-gate.md`. The code reads "writes the code-review marker" as a write whose Bash call has a paired non-error result, so a write that returns exit 0 with nothing to review ends a loop too. The guard counts as failed until a compute run reaches PASSED.

Capture and compute are two modes of one subcommand, like `pr-cost` and `pr-cost --record`:

- `--capture` reads one account's transcripts of this repo and that account's session config-keys log, and publishes one write-once file for each captured branch into that account's captures directory. A file holds token counts, not dollars, so compute prices them at the rate table current when it runs. It also holds the branch's routing key and pilot states, which the log supplies.
- Without `--capture`, it reads no transcripts and no log. It opens the note and each `merged` branch's capture file and prices every loop. It prints a status line (PASSED, FAILED, or NOT RUN with each reason) and owner-only notices, never a figure. The figures go only to an `--out` file.

**Flags.**
- `--note PATH` -- required, an absolute path outside any git work tree. The note has three columns (config dir, branch and `merged` or `excluded`), and only `merged` rows are sampled. See "The note" below.
- `--capture` -- publish capture files instead of computing. Needs the top-level `--config-dir` (placed before the subcommand name) naming the one account to capture, and that account's `pr_cost_recording` key to resolve true.
- `--out PATH` -- compute only: write the figures to this new file.
- A top-level `--config-dir` is refused in compute mode, because the note names each config directory.

The subcommand takes neither `--projects` nor `--this-repo`.

**Run both modes from a terminal outside any agent session.** A `--config-dir` or `--note` path on a command line, and any output the run prints, land in that session's transcript.

### The note

The note says which branches are in the sample. Capture derives each branch's arm and pilot states from the session config-keys log (`docs/session-config-keys-log.md` § "State at a transcript record" and `docs/session-config-keys-log.md` § "Coverage" state how the key states are read). The subcommand makes no `gh` call, so it cannot tell which branches merged. The owner writes the note, one tab-separated row per branch:

```text
<config-dir> <TAB> <branch> <TAB> <merged|excluded>
```

- `merged` is a branch in the sample: a merged key-on branch, or a merged key-off branch. Each account lists as many `merged` key-off branches as `merged` key-on ones.
- `excluded` is a branch not in the sample: one that has not merged, or one that merged but cannot be sampled. It is never captured, and a routing deny on it passes deny reconciliation.
- `#` lines and blank lines are skipped. A leading `~/` in the config directory expands to `$HOME`. Any other config directory must be absolute.

Keeping the note:

- Keep the note as an owner-only file outside any git work tree and any cloud-sync folder.
- Add a branch's row once its sessions end.
- List a branch still in progress as `excluded`.

Listing a branch `excluded` to clear a NOT RUN reason shrinks the sample, and the guard cannot tell that from a correction.

### Run order

1. Write the note, as under "The note".
2. First run only:
   - Check the recorder is installed: run the `ls` check in `README.md` § "Updating after git pull" on `~/.claude/hooks/record-session-config-keys.sh`, and check that the log holds a row for a session started after the install.
   - Check that each listed account's `pr_cost_recording` key is opted in.
   - Run the deny lookup under "Deny reconciliation", and list every denied branch the note omits as `excluded` or `merged`.
   - Capture one post-recorder merged branch, and read its per-row line against what you know of that branch, because a file is never rebuilt.
3. Run capture for each account after each sampled PR merges, key-off PRs included.
   - Capture each branch while its sessions are still inside `cleanupPeriodDays`, the Claude Code setting after which it deletes session transcripts. `docs/pr-cost.md` states its default as 30 days, so check the effective value in your own settings.
   - Capture publishes only absent rows, so a run is safe to repeat.
   - Run capture only when the checkout whose script is running (the stowed checkout, for the `~/.claude/scripts` copy) has this subcommand merged, never from a branch whose capture logic may still change.
   - Run it with its cwd in a worktree of that checkout.

   This bash loop runs one capture per config directory in the note. It prints each run's exit code and nothing that names an account. It continues past exit 3 and stops on any other nonzero exit. The loop's own exit status is the gate for step 4.

   ```bash
   awk -F '\t' '{ sub(/\r$/, "") } !/^#/ && NF { print $1 }' <note-path> | sort -u | (
     loop_exit_code=0
     capture_count=0
     while IFS= read -r config_dir; do
       capture_count=$((capture_count + 1))
       python3 ~/.claude/scripts/transcript-analysis.py --config-dir "${config_dir/#\~/$HOME}" routing-guard --note <note-path> --capture < /dev/null
       capture_exit_code=$?
       echo "capture exit: $capture_exit_code"
       if [ "$capture_exit_code" -ne 0 ] && [ "$capture_exit_code" -ne 3 ]; then loop_exit_code=$capture_exit_code; break; fi
       if [ "$capture_exit_code" -eq 3 ]; then loop_exit_code=3; fi
     done
     if [ "$capture_count" -eq 0 ]; then echo "no capture ran" >&2; exit 2; fi
     exit "$loop_exit_code"
   )
   ```
4. Run capture again on every listed account, as under "Deny reconciliation". Run compute, with no `--config-dir`, only when every one of those captures exits 0:

   ```bash
   python3 ~/.claude/scripts/transcript-analysis.py routing-guard --note <note-path> --out <new-file-path>
   ```

5. Read the `--out` file, then delete it.

### Deny reconciliation

Before any publish, capture checks the routing gate's denies on the account's root against the note, so a branch with a routing deny that the note omits cannot silently shrink an arm. Capture refuses the run for such a branch until the note lists it.

**The deny lookup.** Run it in the owner's terminal outside any agent session, with the same top-level `--config-dir` given to capture. The timeline prints a denial with its UTC timestamp and `branch=`. List every denial row whose `branch=` the note omits.

```bash
python3 ~/.claude/scripts/transcript-analysis.py --config-dir <config-dir> review-trace --this-repo --deny-only
```

When capture's dropped-deny notice prints, run the lookup and list any routing-gate branch the note omits before running compute.

Reconciliation runs only in capture, because compute reads no transcript. Re-run capture last on every listed account, even when every row reads `already captured`, after the last sampled branch's sessions have ended.

### The captures directory

Each account's store is `<config-dir>/routing-guard-captures/`, holding one file per captured branch, named `<digest>.r<rev>.json`. `<digest>` is the SHA-256 hex digest of the branch name's UTF-8 bytes, which is unsalted, so treat the file name as sensitive. Run any command whose text or output carries a capture file name in the owner's terminal outside any agent session, and make no agent Read, Glob or Grep call that names or returns one.

The store follows the pr-cost ledger rules: it is local, untracked, per account, and opt-in per account through the same `pr_cost_recording` key. See `docs/pr-cost.md` § "Data" and `docs/pr-cost.md` § "Residual replication paths the git-tree check doesn't close". Capture refuses to use the directory when it sits inside a git work tree or is a symlink. Keep it at `0700`, and delete the whole directory when the guard concludes.

- A file is never rebuilt once it exists.
- To **re-capture** a branch, delete that branch's file and run capture again, but only when you already know that every session of the branch is inside `cleanupPeriodDays`, because a re-capture reads only the surviving sessions.
- For a file an earlier run wrote, nothing capture prints before the delete shows this, so leave it in place. For a file the current run just wrote, the `earliest record` date on its `captured` line is the evidence to read (see "Output" below).

One `hashlib` command, run in a terminal outside any agent session, prints the branch's digest. The branch's capture file is the one in the captures directory whose name begins with that digest. The command prompts for the branch name, so the shell never parses it and shell history never records it:

```bash
python3 -c 'import hashlib; print(hashlib.sha256(input("branch: ").encode("utf-8")).hexdigest())'
```

### Output

- Capture prints one line per `merged` row of the `--config-dir` account, then a summary line and a fixed next action. A `captured` row ends with the date of the earliest surviving record. That is the earliest timestamped main-thread record of the branch that still exists among the scanned sessions. A date near the `cleanupPeriodDays` limit means older sessions may already be gone and the write-once file will read low. A recent date does not show that none were lost.
- Compute prints one status line, or one NOT RUN line per reason and note line. FAILED means the interval's lower bound is above zero, PASSED means it is not, and NOT RUN means the guard could not be computed. How a loop end is read is in the Purpose sentence above. A negative net in the `--out` file means key-on costs less per loop than key-off.
- `--out PATH` writes the figures to a new owner-only file outside any git work tree, which opens with the `DO NOT PUBLISH` banner. The file's directory must be on a filesystem that supports hard links and has free space. A NOT RUN run writes no file. An `--out` in a missing directory is refused before any work. Any failure that would exit 3 or 4 before publish, a NOT RUN included, then exits 2 instead and prints no reason. Delete the file once its figures are read. The git-tree check does not cover a cloud-sync folder or a bare-repo dotfile manager; see `docs/pr-cost.md` § "Residual replication paths the git-tree check doesn't close".

Exit codes:

| Code | Capture | Compute |
|---|---|---|
| 0 | every row `captured` or `already captured`, and no `PRICING INTEGRITY` line printed | PASSED |
| 1 | the account is not opted in, its key read hit a config fault, the cwd is not in a worktree of the running checkout, or the `unmounted` or `unreadable` archive refusal (see `docs/transcript-analysis.md` § "Archived transcripts", the "Refusal order" bullet) | FAILED |
| 2 | a refusal of a flag, the note, a scan gap, a deny or the captures directory, or the `unresolvable` archive refusal (see `docs/transcript-analysis.md` § "Archived transcripts", the "Refusal order" bullet) | a refusal of a flag, the note or the `--out` path, an `--out` in a missing directory included |
| 3 | a row is `missing` or `invalid`, or the `PRICING INTEGRITY` line printed | NOT RUN, unless the `--out` directory is missing (exit 2) |
| 4 | an unexpected `OSError`, a failed publish, a built row that failed validation, or any other unexpected exception | an unexpected `OSError` or other unexpected exception, unless the `--out` directory is missing (exit 2) |

Files published in a capture run that exits 3 or 4 stay, and a re-run reports each of them `already captured`.

### Publication

No quantity the guard computes is published. `docs/private-project-redaction.md` § "A wider corpus goes to the owner, never into a public artifact" governs it. A public artifact states only whether the guard passed and whether the default flipped. It never states an account count. The banner says that PASSED and FAILED rest on inputs the account can write.

### Known gaps

- To fill the key-off arm, list the most recent merged branches every one of whose sessions started with the key already off, as many as under "The note", each worked under the same two pilot states as the account's key-on branches. The design record's key-off sample, each key-on account's most recent branches from before its key went on, cannot be met on an account whose key predates its log. Both arms fill only from branches worked while the recorder was running, key-on branches included.
- A log row is a SessionStart snapshot, so a mid-session flip is invisible.
- An excluded branch is a selection effect on the arm.
- A marker write with no result, or whose call was interrupted, does not end its loop. The loop then absorbs the next round, and a branch whose only write is unpaired has no complete loop.
- The loop-end recognizer is shape-based and reads only the Bash call's result status, so it can over-confirm or under-confirm a write. It over-confirms matching text that never ran in a call that exits 0, such as `true || marker.sh write code-review` or heredoc body text, and a failed write whose status a later chain segment or a pipe masks. It under-confirms a stored write in a call that exits non-zero, such as one chained before a failing commit, and a write spelled through a variable or wrapper. `docs/transcript-analysis-reviewers.md` § "author-outcome", in the "Marker fallback" list under "Orchestrator rounds", names three shapes the matcher counts although the command never ran.
- A round replayed into a second session file may form a second loop with the same overhead. Capture deduplicates denies across session files but not rounds, and whether a replay occurs is unverified.
- Negative growth after a compaction is averaged at face value, and a loop's later turns run to the end of the session, across any compaction.
- List every merged key-on branch in the note. Deny reconciliation sees only routing denies, so an unlisted key-on branch that left none shrinks its arm undetected.
- Capture reads the directories `--this-repo` admits, so the over-inclusions under `docs/transcript-analysis.md` § "Scoping to this repo: `--this-repo`" apply to it. A foreign clone under the worktrees directory is read as this repo's, and so is a sibling checkout whose path differs only in characters other than an ASCII letter or digit, because the run's refusal does not keep either out.
- The refusal trusts the `git worktree list` output of the repo the run starts in. It resolves each listed path, so it accepts a checkout listed through a symlink, a case `docs/transcript-analysis.md` § "Terms" names unconfirmed.
- The key-off carry figure leaves out later turns on a model priced by prompt length (`claude-haiku-5-5`), and the loop counts as degraded.
- A capture written before `claude-haiku-5-5` was priced is affected only when it holds an overhead group for that model, which the pattern `"claude-haiku-5-5": {` finds. That group was skipped before and is priced now, so its degraded notice no longer prints and a sample's figures can move after upgrading, even where no turn crossed 100,000 tokens. Its turns over 100,000 prompt tokens price at the lower tier, so a PASSED or FAILED verdict can rest on that undercount.
  - Run the listing below in the owner's terminal outside any agent session, as "The captures directory" states.
  - This lists the captures that hold the pattern, including any written after the upgrade:

    ```bash
    grep -l -F '"claude-haiku-5-5": {' <config-dir>/routing-guard-captures/*.json
    ```

  - The listing runs once per account store the note's rows name.
  - Only a file modified before the upgrade can hold the undercount.
  - "The captures directory" above gives the delete and re-capture steps.
- A capture file written by a checkout without `docs/transcript-analysis-attribution.md` § "Detached-`HEAD` attribution" was built without the rounds opened on `HEAD` that the block credits to a branch. Its loops can be grouped differently and its key states can differ, so its figures are not a lower bound. No field marks it, and only the file's modification time can show it. "The captures directory" above gives the delete and re-capture steps, and their condition that every session of the branch is inside `cleanupPeriodDays`.

### Retirement

Records stay as history, and the retirement adds its own, as `docs/design-decisions/review-orchestrator-routing-gate.md` § "Withdrawal form" does for the gate. To retire the subcommand:

- Retire `routing-study` first, because it depends on routing-guard code.
  - `routing_study.py` imports `routing_guard`, so deleting `routing_guard.py` first breaks `routing_study.py`'s import, which `cli.py` loads, and with it every `transcript-analysis.py` subcommand.
  - It passes `level` to `review_rounds._resample_percentile`, so removing that parameter first makes every `routing-study` run that reads a look exit 4.
  - Retiring it removes its registrations in `cli.py` and `scope.py`, its tests and helpers, and its sections of the docs. It keeps its `CHANGELOG.md` entry and design-record entry, and adds a `Removed` entry. `~/.local/state/routing-study/` remains on disk, and that entry is the only notice that it exists.
  - It removes its sentences about the `pr_cost_recording` key from the `config-keys.psv` description of that key and from `docs/pr-cost.md`: the `routing-study` reader names in "The `review_rounds` cell", the `routing-study` sentences in "Data", and the `routing-study` example in "Redacted cross-account export".
  - It leaves `<config-dir>/machine-id` alone. `docs/pr-cost.md` § "Machine identity" says deleting it mints a new identity, under which every existing row reads as belonging to a different machine.
- Delete `routing_guard.py` and every other site the verification `git grep` below finds, except the kept sites it lists.
- Keep the `pr_cost_recording` key, which `pr-cost --record` also reads. Remove only the routing-guard sentences about it in `docs/pr-cost.md` and `config-keys.psv`.
- At retirement time, not before, edit the paragraph in `docs/design-decisions/review-orchestrator-routing-gate.md` that begins "`transcript-analysis.py routing-guard --capture`" and cites this section. Replace it with the retirement record, so the record does not point at a removed section.
- Keep the shared helpers: the `ledger_common` publish core, the `pr-cost-export` use of it and the review-round fixtures in `_review_round_helpers.py`.
- Remove the token-sink plumbing in `review_rounds.py`. The public round dict's keys must stay as they are; `TestComputeReviewRoundCostsRoundKeys` guards them.
- Remove the author-outcome plumbing behind this subcommand's "confirmed" reading: `has_confirmed_marker_write`, `succeeded_tool_use_ids`, and the `is_error` clause in the `author_outcome.py` module docstring's field list. Keep `_is_clean_marker_write` and the "attempted" reading, which author-outcome uses.
- Keep the `CHANGELOG.md` entry for the subcommand and add a `Removed` entry. The `routing-guard-captures/` directories remain on disk, and that entry is the only notice that they exist.

Each account's captures directory is removed by hand. A code revert leaves those directories inert. `~/.local/state/routing-study/`, with its run files, `counting-runs.txt` and moved copies, is removed by hand the same way, and a code revert leaves it inert.

To verify the retirement, run this from the repository root. It should print only the kept sites: the `CHANGELOG.md` entries, the plans under `.claude/plans/`, the design record, and the `_OUT_COMMAND` label in `test_transcript_ledger_common.py`. A `routing-study` or `routing_study` site, such as `routing_study.py`, its tests, a registration in `cli.py` or `scope.py`, or a sentence in `docs/pr-cost.md` or `config-keys.psv`, means `routing-study` is not retired yet.

```bash
git grep -nE 'routing[-_]guard|routing[-_]study|token_sink|collect_tokens'
```

The grep does not match the upper-case constants or the author-outcome plumbing above, so grep for their names too, and for `_record_turn_tokens`. These pieces of the `review_rounds.py` plumbing carry none of those names:

- `_resample_percentile`'s `level` parameter and `TestResamplePercentileLevel`.
- The round entry's `window_end` key, with the `del entry["window_end"]` in `compute_review_round_costs`.
- The helper `_class_tokens` and constant `_UNPRICED_MODEL` in `test_transcript_review_rounds.py`. Ruff does not flag them once their tests go.

### Sample output

Each fence is a placeholder line, because the code owns the wording. `<DO NOT PUBLISH banner>` stands for `routing_guard._DO_NOT_PUBLISH_BANNER`, which opens capture's stdout and the `--out` file.

Capture, stdout. Per-row lines name a note line only (`routing_guard._captured_line`, `routing_guard._standing_line`). The next-step and account-level lines follow only when they apply, then the summary line and the next action:

```text
<DO NOT PUBLISH banner>
routing-guard: note line <n>: <per-row outcome>
routing-guard: next step, <cause>: <fixed next step>
routing-guard: summary: <n> captured, <n> already captured, <n> missing, <n> invalid, <n> excluded; key-on files: <n>, key-off files: <n>
routing-guard: next: <fixed next action>
```

Compute, stdout. A run prints one status line (`routing_guard._STATUS_PASSED`, `routing_guard._STATUS_FAILED`), or one NOT RUN line per reason and note line (`routing_guard._NOT_RUN_REASONS`):

```text
routing-guard: <status, or NOT RUN: reason (note line <n>)>
```

Compute, the `--out` file (`routing_guard._out_file_text`):

```text
<DO NOT PUBLISH banner>
<figure label>: <figure>
```

---

## routing-study

**Purpose.** Read whether routing `/code-review` rounds through `review-orchestrator` makes review rounds and whole-PR cost better, worse, no meaningful difference or can't tell yet, from the pr-cost ledger rows of every machine. The study's rule, including its arms, exclusions, looks, interval and what each readout means, lives in one dated entry at the end of the Dogfood section of `docs/design-decisions/review-orchestrator-routing-gate.md`. This section says how to run, pool and read it.

**Flags.**
- `--pool FILE` -- repeatable: another machine's run file, pooled with this machine's rows.
- A top-level `--config-dir` exits 2, because a run covers the active account and every declared account.

The subcommand takes no output path, and neither `--projects` nor `--this-repo`.

**What a run reads.**
- It studies the repository of the checkout holding the script, by that checkout's `origin`, whatever the working directory. A run from another project's checkout therefore never reads that project's rows.
- It reads the active account and every declared account on its machine (see `docs/transcript-analysis.md` § "Corpus scope: the declared-roots file"), and skips an account whose `pr_cost_recording` key is off without a notice.
- A non-empty `PR_COST_LEDGER_PATH` exits 2. Rows recorded at that path are not read, because each account's rows must live in its own `<config-dir>/pr-cost-ledger.tsv`.
- Each account's PRs take their arm from its session config-keys log, which the recorder writes, so a PR merged before the log's first row reads `none`. Check that `ls ~/.claude/hooks/record-session-config-keys.sh` finds the recorder, which is stowed and so the same under every account, and, for each account, that `<config-dir>/.session-config-keys-log.jsonl` holds a row for a session started after the install. A per-account `no usable session config-keys log` stderr notice is the signal for an absent or unusable log.
- It writes its own machine's rows for the repository to its run file, and computes the readouts over those rows plus every `--pool` file's rows.
- Run-file rows keep the `capture_scope` column, so a reader can count rows by their `capture_scope` header name. The run does not filter on it, so a `glob` or empty row's measures can carry another repository's session. The "Threats to validity" list in `docs/design-decisions/review-orchestrator-routing-gate.md` states that threat.
- A PR that meets more than one exclusion counts in the run file under the first one only, in the order the run file lists them.

### The state folder

Once per machine, before the first file lands in `~/.local/state/routing-study/`, the owner confirms that the folder sits outside a git work tree, because a `git add` there could stage every run file. The command does not check that the folder sits outside one. Two shapes put it inside one: `$HOME` is itself a work tree, or `~/.local` or `~/.local/state` is a link or a stow fold whose target sits in a dotfiles checkout. Every file the study writes or moves on a machine, apart from the `<config-dir>/machine-id` a run mints in the first opted-in account when that file is missing, sits in that folder, under the `HOME` environment value: a run file, a moved copy and the counting-runs file. A run creates the folder at `0700` when it is missing, leaves an existing folder's owner and mode as they are, and publishes its own run file at `0600` whatever the folder's mode.

Run files stay in the folder for the study's life, a sender's own included. A sender's own run file is not an intermediate copy, so the delete rule under "Sending a file to the pooling machine" does not reach it. A run takes one above its label's highest number among the names still present, so deleting the highest-numbered file would hand its name to the next run. The counting-runs file names each counting run by its file name. After the stopping run, the owner reads the stopping run file's counts that "Counting runs" below names, then deletes the run files, the landed copies and any `routing-study-*.tsv` leftover on every machine, and keeps `counting-runs.txt` as the study's record and `<config-dir>/machine-id`.

### One run on each machine

A session runs the command on each machine, from any directory, on another machine through a session the owner connects there:

```bash
python3 ~/.claude/scripts/transcript-analysis.py routing-study
```

Every such session must be logged into an account the owner alone administers. Each run's stdout line, exit code and stderr notices reach that session, and they cover the active account and each declared account on its machine whose key is on.

The command takes no output path. After it computes the readouts, it publishes one new file, `run-<machine>-<N>.tsv`, in the state folder:
- `<machine>` is the machine identity in `<config-dir>/machine-id` of the first opted-in account, in sorted order of the accounts' resolved root paths. When that account has no such file, the run creates it, as `pr-cost --record` would. A malformed or uncreatable file exits 1 with empty stdout, naming the account as `account-<K>`. See `docs/pr-cost.md` § "Machine identity" before any delete, because deleting the file makes that account's later captures count as a different machine.
- `<N>` is one above the highest number among the folder's names that match `run-<machine>-<digits>.tsv` in full, or 1 when there is none. A renamed or suffixed copy, such as `run-<machine>-<digits>.tsv.old`, does not match and is not counted. No other name in the folder sets it, another machine's run files included.
- The first opted-in account, and with it the label, can change in each case below, so one machine can write run files under more than one label, each label numbered on its own:
  - an account's opt-in flips;
  - the declared-roots file changes;
  - that account's `machine-id` is replaced, which changes the label but not which account is first;
  - a session runs under an active account that is not declared and sorts before it.
- Two machines that share one identity file share a prefix, so a copy from one can meet a run file of the other on the pooling machine. The label in each machine's first run's stderr line shows whether two machines share one.
- An unset, empty or relative `HOME` exits 2 with one fixed line, because a relative folder would sit under the working directory.
- A run's last stderr line names the published file by its name alone, with the folder written as `~/.local/state/routing-study`, so that line does not hold the home path. A `--pool` refusal echoes the argument as the shell expanded it, so it holds the home path when the argument sits under it.

A run with no `--pool` is a progress check while another machine holds opted-in accounts (see "Counting runs" below).

### Sending a file to the pooling machine

The pooling machine is the one machine whose session runs every pooled run. Any route works that lands each other machine's run file on the pooling machine as a new path no session reads, outside any git work tree or cloud-sync folder, and that deletes every intermediate copy once the file lands. A copy the owner makes outside any session needs none of the departures this route adds under "Handling" below. The steps below are the route for a machine the owner reaches only through a remote session:

1. That machine's session sends the run file its latest run's stderr line named to the owner with `SendUserFile`, without reading the file. It sends:
   - from the main session, never through a subagent;
   - from a session joined to no claude.ai project;
   - from a session logged into a claude.ai account the owner alone administers, because the file holds the rows of the active account and of each declared account, but only of an account whose key was on when the run read that account.
2. If the send's result reports anything but delivery to the user with a `file_uuid`, the session stops. It asks the owner to delete the upload, a project Library file included, before any further step.
3. The owner shares the file from the phone straight to AirDrop, not saving it to Files, and tells the pooling session where it landed.
4. The owner deletes the attachment once the copy lands on the pooling machine, or the whole remote-control conversation where the app offers no per-attachment delete. The upload leaves a copy in the provider's file store and in the chat until it is deleted. How long the provider keeps a copy after a delete is not confirmed.
5. The pooling session moves the copy into its state folder, as under "Moving a copy in" below.
6. The pooling session runs the pooled run with each copy as `--pool`.

The AirDrop, the delete and naming where each copy landed are the only steps of the copy route the owner runs by hand. This route assumes no channel between machines, no SSH and no shared filesystem. A `--pool` argument is a local path, and the command never reaches another machine.

The session never reads the file. The send's tool result carries only metadata, as a security review traced it in Claude Code 2.1.336's code, which was not re-read when this was written. The rows therefore stay out of the session. `display: "attach"` is not what keeps them out, because it only keeps some picture formats as they are. A later version may differ, and nothing checks the result's content beyond step 2.

### Moving a copy in

The pooling session moves each copy into its state folder under the name it landed with, and never reads it. `<landed-name>` below is that name. The session runs the four commands below in order. A failed move, or any `ls` result other than the one its step names, goes to the owner:
1. `ls` on the destination finds no file.
2. `mv -n` moves the copy.
3. `ls` on the destination finds the file.
4. `ls` on the landed path finds none.

`mv -n` never replaces an existing path, as the command's publish never replaces one, but on macOS it can skip a taken name and still exit 0.

The session passes each landed path and landed name to a command only as a single-quoted argument, so a space or a shell metacharacter in either stays one argument. A landed path that itself holds a single quote stops the session for the owner. The leading `~/.local/state/routing-study/` stays outside the quotes, so the shell still expands the `~`.

```bash
ls -l ~/.local/state/routing-study/'<landed-name>'
mv -n '<landed-path>' ~/.local/state/routing-study/'<landed-name>'
ls -l ~/.local/state/routing-study/'<landed-name>'
ls -l '<landed-path>'
```

A taken destination stops the session for the owner:
- When it holds a copy from an earlier sitting, which can no longer count, the owner removes that older copy, and the session moves the new one again.
- When it holds one of the pooling machine's own run files, which stay, the owner renames the landed copy, and the session moves it under that name.

A run file's name carries its machine label, so another machine's run file shares a name with one of the pooling machine's own only when two machines share one identity file. Whether the name survives the send, the share and AirDrop is not confirmed, and nothing reads a copy's name.

### The pooled run

The pooling machine's session runs the command with one `--pool` per other machine:

```bash
python3 ~/.claude/scripts/transcript-analysis.py routing-study --pool ~/.local/state/routing-study/'<landed-name>'
```

A run may count only when its `--pool` files meet the same-sitting rule under "Counting runs" below.

Each `--pool` refusal exits 2 with empty stdout, and its message names the `--pool` argument and never a cell:
- `not this checkout's run-file format`: line 1 is not the provenance line this run writes, which names the study revision and the origin, or line 2 is not this checkout's header. Run every machine from a checkout of this repository with the same origin at the same commit, and run routing-study there again.
- `not a routing-study row`: the file is not UTF-8 text, a row's label is unknown, a row's cells do not parse, or the file's `# rows from this machine's accounts:` line is missing, repeated or does not match its row count. The message names no line number, because one would count the other machine's rows above it. Copy the file again.
- `duplicate corpus`: a capture in the file is also in another source. The message names the causes: a `--pool` file passed twice, two runs' files from one machine, a run's own file passed back, a ledger copied between machines, or a config dir synced between machines, whose fix is to leave that machine's file out. The local accounts count as one source, so a capture two of this machine's accounts both hold is no refusal: its PR drops as a PR with two cell rows, which the run file's exclusion counts show.
- A `--pool` path that cannot be read.

### Counting runs

Between the first counting run and the stop, the owner trims no opted-in account's session config-keys log, because a PR whose preceding log row is gone reads `none` and leaves the study. Before each counting run, the owner checks that each account's log has a modification time no earlier than the start of that account's most recent session, with `ls -l <config-dir>/.session-config-keys-log.jsonl`, because every PR merged after a stale log's last row takes that row's arm. The recorder appends a row at every session start, so an older modification time means the recorder wrote no row for that session.

The study's rule, including which run's readouts count at each look, lives in the design-record entry named under "Purpose" above. In short, a run qualifies when it covers the pooling machine's own accounts and a `--pool` file from every other machine that holds an opted-in account. Each `--pool` file must come from a run its machine made in the same sitting, with no PR recorded on that machine in between. The first qualifying run to read a look, before any counting run has read a later look, is that look's counting run, and its readouts are that look's. Every other run is a progress check, and its readouts count for nothing:
- a run that does not qualify: one missing a `--pool` file from some other machine that holds opted-in accounts, or with a file kept from an earlier sitting;
- a qualifying run that reads a look an earlier counting run already read, or a look earlier than one a counting run read;
- every run after the study stops.

The study stops at the first counting run whose rounds readout is definite, and otherwise at the final look's counting run, where a can't tell is final. The stopping run's two readouts are the study's result. The session reports no stop to the owner as the study's result until the owner says they have read the run file's `size bucket below the floor` count, and the on arm's comparable count against its sample count. A look that gets no counting run, because the data passed it between two qualifying runs, is skipped, which only spends one chance to stop early.

The command cannot tell a counting run from a progress check, so the pooling machine's state folder holds the counting-runs file, `~/.local/state/routing-study/counting-runs.txt`. Its `.txt` extension sits outside the data-file read hook's extension list, so the session can read it.
- Each line is the counting run's file name, as its stderr line names it, a tab, and its stdout line, which is in the second or third form under "Output" below and names its look.
- The session's next step after a counting run prints appends that run's line, before it reports or runs anything else:

  ```bash
  printf '%s\t%s\n' "<run-file-name>" "<stdout line>" >> ~/.local/state/routing-study/counting-runs.txt
  ```

- The session writes the file only by an append that never truncates or rewrites it. It creates the file empty only at the owner's word that no run has counted yet, with a write that never replaces an existing path:

  ```bash
  python3 -c 'import sys; open(sys.argv[1], "x").close()' ~/.local/state/routing-study/counting-runs.txt
  ```

- Before classifying any run, the session reads the file by that path alone. A run is a progress check when either holds:
  - it qualifies, and the file already holds a line for its look or a later one;
  - the file holds a line in the third form, the stopping run's.
- A session stops for the owner, and never takes its own run as a counting run, when it finds no file or cannot classify a run from it. It cannot classify a run when the file holds a line of another shape, two lines for one look, or a line after a third-form line.
- One pooling session runs at a time, because the read and the append are two steps.
- Its lines count as figures, so no public artifact quotes them.

### Output

Act on the stdout line. It prints only after the run file is published, so a stdout line means the file exists. Every refusal and fault leaves stdout empty, so empty stdout means the run failed, whatever its exit code. The line holds no digit and takes one of three forms:

```text
routing-study: no look yet (<short>)
routing-study: <look> look: rounds can't tell (<short>)
routing-study: <look> look: rounds <readout>; cost <readout>
```

- The first form prints before the first look closes.
- The second prints at the first or second look when rounds reads can't tell.
- The third prints at a look whose rounds readout is definite, and at the final look whatever it reads.
- `<look>` is `first`, `second` or `final`.
- `<readout>` is `better`, `worse`, `no meaningful difference`, `better and no meaningful difference`, `worse and no meaningful difference` or `can't tell`.
- `<short>` is `on arm below the <next> look`, `off arm below the <next> look` or `both arms below the <next> look`, where `<next>` names the next look to close: `first`, `second` or `final`.
- Each ratio is routing-on over routing-off, and lower is better. An interval wholly below 1 reads `better`, or `better and no meaningful difference` when it also lies within the margin and its reciprocal. An interval wholly above 1 reads `worse`, or `worse and no meaningful difference` the same way.
- `no meaningful difference` still allows a true ratio from 0.8 to 1.25 for rounds and from about 0.91 to 1.10 for cost, so it does not mean routing leaves the measure unchanged.

Stdout never says stop or continue. A progress check can print the third form on a run that ends nothing, and only the counting-run rule tells the two apart. The rounds readout alone decides the stop, and cost is read at the same look. The design-record entry states what a readout means.

Exit codes:
- 0: the third form. This look ends the study if this run is its counting run. Unlike routing-guard, whose 0 is PASSED and 1 is FAILED, 0 covers every definite readout, worse included, and a can't tell at the final look.
- 1: a fault with empty stdout, never a readout, unlike routing-guard's 1:
  - an opted-in account's ledger is unreadable or malformed. For a malformed data line, stderr names the account as `account-<K>` and gives that line's number in its ledger, which the `docs/pr-cost.md` § "Data" repair needs;
  - a machine identity the run cannot read or create. Stderr names that account's `<config-dir>/machine-id` as `account-<K>`. Read `docs/pr-cost.md` § "Machine identity" before any delete, because deleting the file makes that account's later captures count as a different machine.
- 2: a refusal: a top-level `--config-dir`; an unset, empty or relative `HOME`; a non-empty `PR_COST_LEDGER_PATH`; an unresolved origin; no opted-in account; an opt-in read fault; a `--pool` refusal; or a failed run-file publish. The publish refusal's one line names the file by its name alone and covers three causes: another run took the name, the folder cannot be written, or its filesystem cannot hard-link.
- 3: the first two forms. The run published its run file and cannot stop the study, and at a counting run its second-form line is still that look's readout. Unlike routing-guard's 3, NOT RUN, it writes the file.
- 4: any other I/O or unexpected error, a failure to create or list the state folder included.

Stderr carries an `account-<K>` notice for an opted-in account:
- with no pr-cost ledger file, which then adds no row;
- whose session config-keys log is absent or unusable, whose PRs then all read `none`;
- whose log was read with skipped lines.

It also carries a fixed notice in place of anything the config reader printed and, on exit 4, the error's `strerror` or the exception's type and innermost frame name alone. After the publish, its last line names the run file and tells the reader to read it outside any Claude Code session.

The run file opens with the provenance line `# routing-study DO-NOT-PUBLISH revision=<n> origin=<host>/<repo>`, then a header of `logged` and the ledger's columns. `#` lines follow, holding every figure. The rows come last: this run's current rows for the repository, each its logged label (`on`, `off` or `none`), a tab and the ledger row. The `earliest_surviving_activity_at`, `review_rounds_absence` and `supersedes` cells of each row are empty. The study reads none of them.

For each arm, the `#` lines include `# <arm> arm <set> PRs under an older review-round rule: <n>`. `<set>` is `comparable` once a look has closed, and counts that arm's comparable PRs in the look's sample. Before that it is `eligible`, and counts that arm's eligible PRs. A rule-2 row can lack rounds opened on `HEAD` that the current rule credits to the branch (see `docs/transcript-analysis-attribution.md` § "Detached-`HEAD` attribution"), so its rounds and cost can read low. A rule-2 PR whose only `code-review` rounds opened on `HEAD` drops out as `no code-review round before merge`.

### Handling

Every run file and every copy gets the handling `docs/pr-cost.md` § "Combining exports" gives the files it covers. Every run departs from it in one way: its stdout and stderr reach the session that ran it, where that section sends them to a file the session never reads. The route under "Sending a file to the pooling machine" adds three more departures:
- the session starts the copy, where that section has the owner copy each input in by hand;
- a copy stays in the provider's file store and in the chat until it is deleted, outside the owner-only, sync-free folders that section requires;
- the phone keeps whatever copy sharing from the app leaves there, and no step removes it.

The file holds raw ledger rows, unlike the tokenized export that section governs, and the session still never reads it. Read a run file outside any Claude Code session. `docs/security-hardening.md` § "Arming the data-file read hook" arms a hook whose extension rule denies a session's `Read` of a `.tsv` file. That hook is opt-in and covers only the `Read` tool, so nothing mechanical stops a session's Bash command from reading a run file.

Every figure the run computes goes only to its run file, apart from three that reach the running session: the stdout line, the exit code, and on exit 1 the malformed line's number in an account's ledger. Once the look counts in `_LOOK_PRS_PER_ARM` are public, a run's look name, short-arm phrase and exit code each bound each arm's eligible PR count. The line number bounds how many rows that account's ledger holds above it, across every repository. Each of these counts as a figure, and no public artifact quotes them.
