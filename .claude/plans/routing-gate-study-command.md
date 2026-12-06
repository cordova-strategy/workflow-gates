# Routing study command (GH-1131 follow-up, PR 2)

## Context

Goal: add one tested `transcript-analysis` command and one dated paragraph in `docs/design-decisions/review-orchestrator-routing-gate.md` stating the study's rule. At looks fixed in advance by PR count, the command reads the pooled pr-cost ledgers and prints whether routing `/code-review` rounds through `review-orchestrator` makes review rounds better, worse or no meaningful difference, or can't tell yet.

Ask: "way too complicated and over-engineered" (carried from a handoff); "don't put any dates, please, in the plan, because it's based on number of PRs, not time" (carried from a handoff); "Cite with time (Recommended)", selected for the per-arm count's citation, an exception to the no-dates rule for the time of the engineer's yes only; "Four-way readout (Recommended)", selected after the engineer asked why the study's conclusion runs in one direction only, which changes the goal from a worse-only check to the four-way readout (row 167); "you did all of this scope creep, just to support a user-chosen path that I didn't even ask for, when you could have done a very simple approach of just choosing a path name and asking me like you just did when I pushed back. Can you just do the simpler approach, please?", which replaces the operator-chosen output path with a fixed one the session proposed and the engineer confirmed (rows 216, 224).

Why now: PR 1 (#1641) made a gate-denied call open no review round, and every machine has since re-recorded its below-rule ledger rows with plain `pr-cost --record`. The rounds and cost cells the study reads are therefore countable for the first time.

Intended outcome: one command that each machine's session can run unattended, with output a session can act on, so the engineer runs as little as possible by hand. It prints only a fixed-text readout to the terminal and writes every computed figure to a private file.

Selections from the engineer this session, each the label they picked. The descriptions and question wording were the session's own:
- Study shape: "Yes, as described (Recommended)". The session summarized the shape as the architect's proposal from the PR 1 planning session: one tested command. It takes each account's arm (routing key on or off) from that account's config-keys log, applies the exclusions, computes size-adjusted means and one interval for review rounds and whole-PR cost, and prints PASS, FAIL or INCONCLUSIVE. Figures go only to a private file. Every PR counts from the start of its account's log, before PR 1 and after it. PASS is decided on rounds only. Cost can only fail the study and is always reported. Escapes are reported only. `routing-guard` stays untouched.
- Rounds margin: "1.25x (Recommended)". PASS means routing adds no more than that factor to review rounds per PR.
- Minimum PRs per arm: "Fixed number in the plan (Recommended)". The session proposed that the architect derive one fixed per-arm count from the spread in the current re-recorded ledgers, privately. The plan states only the count, and the command prints INCONCLUSIVE until both arms reach it.
- Data pool: "Pool opted-in accounts only (Recommended)". The session proposed that each machine export its ledger with the existing `pr-cost-export` and that the command pool those files. Accounts with no `pr_cost_recording` opt-in stay out, so no config changes are needed.

Later answers this session replace parts of the descriptions above. Each one is the label the engineer picked or the text they typed. Descriptions in parentheses are the session's own:
- Per-arm minimum method: "Size it from ledgers (Recommended)" (the session runs the plan's sizing recipe privately and brings only the count for a yes).
- Flip buffer: the engineer typed "Why are we flipping per account. Thats overly complicated".
- Arm assignment: "Arm per machine (Recommended)" (each machine is one arm for the whole study, and the config-keys log only reports PRs logged in the other state). This replaces the per-account arm and the count-from-each-account's-log-start parts of the study-shape description.
- Citing the count: "Cite with time (Recommended)" (the plan states the count and cites the engineer's yes with its timestamp; that is the plan's only date).
- Copying per-machine output files: the engineer typed "I’m going to use airdrop with my phone".
- Asked to pick a per-arm count from one machine's sizing run, the engineer typed "I thought we were looking PRs from all three of my machines". The session then sized from every machine's ledgers, pooled.
- Asked about the per-arm count again, the engineer typed "I think I misunderstood what you meant by “arm”. Are you treating each machine separately? I assumed you’d be pooling them all together." The session explained that an arm is the routing-on or routing-off group of PRs, and that a fixed arm per machine makes the verdict compare machines as well as routing.
- Grouping, asked after that explanation: "Per PR, pooled (Recommended)" (each PR's group comes from the routing key at its review time in the config-keys log, pooled across machines; the engineer toggles routing on any machine at any time, with no per-account schedule and no skip buffer). This replaces the "Arm per machine" selection above.
- Asked how the study should handle routing state and machine moving together in the current data, the engineer typed "You’re overthinking this. It’s possible I use machines differently, but I think it’s safe to say they are equivalent for the study. I might as well be running all my work on one giant machine." So the study treats all machines as one pool, with no machine adjustment.
- Asked about the resulting count, the engineer typed "Why are you now at [a superseded count, omitted], even more PRs with a pooped machine? I don’t understand these numbers. I’d like to hear from the architect." The architect explained that a pooled spread counts the gap between the routing groups as noise, and recommended sizing from each group's own spread.
- Per-arm minimum, asked after that: "[a superseded count, omitted] (90% power)" (the session's sizing from each routing group's own spread, pooled across all machines, at a 1.25x margin).
- Readout, asked after the engineer questioned a one-direction conclusion: "Four-way readout (Recommended)" (better, worse, no meaningful difference or can't tell, read from one interval). This replaces PASS, FAIL and INCONCLUSIVE in the study-shape description and the rounds-margin line above (rows 167, 168).
- Scope, asked after the engineer weighed pooling every account's repositories: "This repo only (Recommended)" (row 170).
- Check-ins, asked after the engineer typed "If we do 90, is it possible that we can just check in and see how statistically significant it is and if it’s not then we just keep waiting for more data": "Looks at 90/180/280 (Recommended)" (looks fixed in advance by per-arm PR count, each at a stricter interval, stopping at the first definite readout). This replaces the single fixed per-arm minimum (rows 171, 172). The counts' yes is row 180, and the error split's is row 182.

The data-pool description's `pr-cost-export` mechanism was the session's proposal. The Approach replaces it with each machine's run files, because an export file carries no logged routing label and no record of which machine a row came from. The engineer's pick of opted-in accounts only still holds.

Carried from the PR 1 planning session, not re-asked here: the whole-PR cost margin is 1.10x, a label the engineer picked then.

Publication limit: this plan, its commit and its PR carry no per-account, per-machine or per-branch figure, except rows 20 and 64's quotes, which the engineer kept verbatim (rows 205, 206). Row 20's names a superseded count sized from every machine's ledgers pooled. Row 64's names a superseded count sized from one machine's ledgers, a per-machine figure. The derived per-arm minimum is a chosen parameter, and the plan states it without the spread it came from.

## Approach

One new command, `transcript-analysis.py routing-study`, reads this repository's pr-cost ledger rows (row 170) from every declared account on the machine whose `pr_cost_recording` is on, plus the rows other machines' runs wrote. Rows recorded under a former name of the repository stay out, because none holds a current-rule cell (rows 163, 165). Each PR's arm, routing on or off, comes from its own account's config-keys log at its merge. PRs from every machine pool into the two arms as one corpus, because the engineer treats the machines as equivalent (row 63). The means compare PRs only within one size bucket. The study looks at the data at three per-arm PR counts fixed in this plan (rows 171, 180). At the latest look whose sample has closed, the command reads rounds and cost each as better, worse, no meaningful difference or can't tell (rows 167, 174). Every computed figure goes only to a private run file the command names itself, `run-<machine>-<N>.tsv` in `~/.local/state/routing-study/` (rows 216, 218, 224). The study stops at the first look whose rounds readout is definite, or at the final look. A look's readouts are those its counting run reads: the first qualifying run to read that look, before any counting run has read a later one (Counting runs). `routing-guard`'s measurement is unchanged. Its one edit is a notice parameter the study passes its own notice through (row 196). The shared git-tracked check stays as the merge-base has it, and the study does not call it (rows 218, 226). The study's rule lives in one dated paragraph of the routing-gate record.

**One run.** `routing-study [--pool FILE]...`, from any directory, with no output path to choose (row 216). It studies the repository its own module sits in, and a run covers every declared account on its machine (rows 16, 17). A top-level `--config-dir` would narrow the run to one account, so `routing-study` joins `scope._SUBCOMMANDS_REFUSING_TOP_LEVEL_CONFIG_DIR`. `cli.main()` refuses that flag with exit 2 and its shared line before the handler runs (rows 16, 87, 113). Every machine runs the same command (row 30). A run writes its own machine's rows to its run file and computes the readouts over those rows plus every `--pool` file's rows.
- A session runs the command on each machine, on another machine through a session the engineer connects there (row 31). Every such session is logged into a claude.ai account the engineer alone administers, because each run's stdout line, exit code and stderr notices reach that session and cover every opted-in account on its machine (rows 128, 212).
- Before the session writes or moves its first file into `~/.local/state/routing-study/` on a machine, it confirms that the user owns the folder and its mode is `700`. Any other result stops the session for the engineer.
  - The kinds: a sentinel file, a sizing file, a moved copy and the counting-runs file.
  - A run's own file needs no such check, because the command publishes it at `0600` whatever the folder's mode (Output, row 219).
  - `mkdir -p -m 700` keeps an existing folder's mode and exits 0, so creating the folder does not show its mode (row 139).
- Once per machine, before the first file lands in the folder, the engineer confirms that neither of two shapes puts the folder in a git work tree (row 221):
  - `$HOME` is itself a work tree;
  - `~/.local`, `~/.local/state` or the state folder is a link or a stow fold whose target sits in a dotfiles checkout.

  The command checks neither, as the folder's other files never had a code check.
- Run files stay in the folder for the study's life, a sender's own run file included, which is not an intermediate copy (row 231):
  - a run takes one above its label's highest number among the names still present, so deleting the highest-numbered file would hand its name to the next run;
  - the counting-runs file names each counting run by its file name (row 189).
- The pooled run runs on a Mac (row 75). Any route works that meets three conditions (row 212):
  - it lands each other machine's run file there as a new path no session reads;
  - that path sits outside any git working tree or cloud-sync folder;
  - it deletes every intermediate copy on the route once the file lands.
- A copy the engineer makes outside any session needs no sentinel check and none of the three departures the remote-session route adds below (row 212).
- For a machine the engineer reaches only through a remote session, the file reaches the Mac in these steps (rows 52, 75, 76, 77, 98, 99):
  1. That machine's session runs the sentinel check below, and goes on only when it passes.
  2. The session sends the run file its latest run's stderr line named to the engineer with `SendUserFile`:
     - from the main session that ran the sentinel check, never through a subagent (row 129);
     - from a session joined to no claude.ai project (row 117);
     - from a session logged into a claude.ai account the engineer alone administers, because the file holds every declared account's rows (row 128);
     - without reading the file.
  3. If the send's result reports anything but delivery to the user with a `file_uuid`, the session stops. It asks the engineer to delete the upload, a project Library file included, before any further step (rows 100, 117).
  4. The engineer shares the file from the phone straight to AirDrop, not saving it to Files, and tells the pooling session where it landed.
  5. The engineer deletes the attachment once the copy lands on the pooling Mac, or the whole remote-control conversation where the app offers no per-attachment delete. The upload leaves a copy in the provider's file store and in the chat until it is deleted (row 100). How long the provider keeps a copy after a delete is not confirmed (row 118).
  6. The pooling session moves the copy into its `~/.local/state/routing-study/` folder, `0700`, under the name it landed with:
     - A move never replaces an existing path, as the command's publish never replaces one (row 219).
     - The session checks that the destination does not exist before the move, and that the source is gone and the destination exists after it, because macOS's `mv -n` skips a taken name and still exits 0 (row 119).
     - A failed check goes to the engineer.
     - A taken destination that holds a copy from an earlier sitting, which can no longer count (row 121): the engineer removes that older copy, and the session moves the new one again (row 232).
     - A taken destination that holds one of the pooling Mac's own run files, which stay (row 231): the engineer renames the landed copy, and the session moves it under that name (row 232).

     A run file's name carries its machine label, so another machine's run file shares it only when two machines share one identity file (rows 224, 229). Whether the name survives the send, the share and AirDrop is not confirmed, and nothing reads a copy's name (row 232).
  7. The session runs the command with each copy as `--pool`.
- What keeps the file's rows out of the sending session is the send's tool result, which carries only metadata in Claude Code 2.1.336 (rows 100, 101). `display: "attach"` is not that control, because it only keeps some picture formats as they are (row 100). That evidence comes from one version's minified code. Every real send runs later, on whatever version its machine then has, so the sentinel check precedes each real send (row 116).
- The sentinel check:
  - The main session runs every step itself, never through a subagent, as it runs the real send. A step a subagent ran would print the control token into the subagent's transcript file, which never held the send (row 129).
  - The session writes a random sentinel of exactly 32 hex characters, one line, into a new file in the state folder with the same extension as the file it precedes. It writes the file's whole base64 encoding into a second file. Neither command prints anything, so the sentinel never appears in a command line or an output.
  - A self-check, whose commands print no sentinel, shows four things:
    - the sentinel file is one line of exactly 32 hex characters, which rules out an empty line, whose empty pattern would match every transcript line (row 130);
    - the encoding file is one line, since 33 bytes encode to 44 characters, inside GNU `base64`'s 76-column wrap (row 130);
    - decoding the encoding file reproduces the sentinel file byte for byte;
    - each file, used as its own grep pattern file, matches its one line, so the grep prints that file's path.
  - Every grep in the check, the self-check's included, runs as `command grep -rlF -f <pattern file>` and never with `-q` (row 156):
    - `command` skips a `grep` shell function, which in Claude Code's Bash tool can wrap an embedded ugrep;
    - `-l` prints each matching file's path, so a match shows on stdout as well as in the exit status.
  - A failed self-check counts as not run, and the real send does not happen.
  - The session sends the sentinel file with `SendUserFile`.
  - The session then runs a command that prints a fresh random hex control token and saves it to a third file.
  - The session then runs the three greps in one command over every transcript file in the sending account's transcript folder for the session's working directory, subagent files included:
    - the command names that folder once, so all three greps search the same folder and the control token vouches for the absence greps' folder too;
    - each grep takes one of the three files as its pattern file;
    - the command prints each grep's exit status after its output.
  - A printed path is a line naming a file under the searched folder. A line starting `grep:` is grep's error message on stderr, which the Bash tool shows beside stdout, and never a printed path (row 188).
  - The check passes only when:
    - the send's result reports delivery to the user with a `file_uuid` and nothing else;
    - the control-token grep exits 0 and prints exactly one path;
    - the sentinel grep and the encoding grep each exit with status 1 and print nothing.
  - An absence grep that prints a path at exit status 0 or 2 has found the sentinel or its encoding, and the check fails. GNU grep exits 2 on an error even after it selects a line (row 140).
  - Any other absence-grep result short of a pass counts as not run:
    - exit status 2 with nothing printed, because a grep that errors before a match prints nothing on stdout, as no match does (row 140);
    - a status and an output that disagree: exit status 0 with nothing printed, as the ugrep function's exit 0 with no match did, or exit status 1 with a path printed (row 156);
    - any exit status other than 0, 1 or 2.
  - The control token shows that a tool result after the send reached the one file that holds it. The `file_uuid` cannot show this, because the session's own command lines would hold it (row 120).
  - A fresh random sentinel turns up in no other session's file by chance.
  - Any outcome but a pass stops the session for the engineer, and its real send does not happen.
  - The sentinel attachment holds no ledger row, so it needs no delete.
- The re-size's sizing sends run the sentinel check first, from the list above (row 141). From dispatch 2 on, the docs state it once, carrying every rule that list states, and Verification step 4 rehearses it.
- Every run departs from `docs/pr-cost.md` § "Combining exports" in one way: its stdout and stderr reach the session that ran it, where that section sends them to a file the session never reads (row 212). The remote-session route adds three more departures (rows 77, 95, 98, 212):
  - the session starts the copy, where that section has the owner copy each input in by hand;
  - a copy stays with the provider and in the chat until it is deleted, outside the owner-only, sync-free folders that section requires;
  - the phone keeps whatever copy sharing from the app leaves there, and no step removes it.
- The file holds raw ledger rows, not the tokenized export that section governs. The session still never reads it.
- The AirDrop, the deletion and naming where each copy landed are the only steps done by hand. The design assumes no channel between machines, no SSH and no shared filesystem. A `--pool` argument is a local path, and the command never reaches another machine.
- A short-arm phrase names the arm or arms still below the next look's count, so a copy need not follow every progress check.

**Accounts.**
- Roots come from `scope.resolve_scan_roots(args)`: the active account and every declared one (row 16). Each root is an account's `projects` directory, so the opt-in read and the log path take its parent, the config dir, as `_read_account_ledger_rows` already does (ledger_rounds.py:143).
- `routing_guard._classify_capture_opt_in` reads each account's `pr_cost_recording` through `_read_opt_in` (rows 24, 46):
  - Its stderr redirect prints the study's own fixed notice in place of anything `_config` printed, because that text can name a path (rows 5, 115). The study passes that notice through `_classify_capture_opt_in`'s notice parameter (row 196).
  - It prints nothing when `_config` printed nothing (row 115).
  - Any outcome but opted in or not opted in exits 2 with one fixed line naming `account-<K>` and the outcome's value (row 46).
- A not-opted-in account prints nothing, and nothing more of it is read (row 69).
- An opted-in account with no ledger file gets a one-line `account-<K>` notice that it adds no row, and neither its ledger nor its log is read (row 210).
- An opted-in account whose config-keys log is absent or unusable gets a one-line `account-<K>` notice, because every PR of it then drops as `none` (Arm below).
- An opted-in account whose log was read with skipped lines gets another one-line `account-<K>` notice, as routing-guard reports them (routing_guard.py:1528-1529). A skipped row at a routing change gives the PRs after it the earlier state (row 38).
- Exit 2, with one fixed line, when no account is opted in.
- A non-empty `PR_COST_LEDGER_PATH` exits 2, because it would replace every account's ledger path with one file (row 87).
- The repository is the origin host and repository of the module's own checkout, from `gh_cli._origin_identity_at(routing_guard._CHECKOUT_ROOT)`, whatever the working directory (row 17). A run from another project's checkout therefore never puts that project's rows in its run file. An origin that does not resolve exits 2 with one fixed line.
- `ledger_rounds._read_account_ledger_rows` reads each opted-in ledger file that exists (row 3).
- `ledger_rounds._current_rows_for_repo`, given that account's rows as one group, keeps its current rows for origin's host and repository (row 2).

**Arm.** Each current row gets one logged label from its own account's config-keys log, and an `on` or `off` label is the PR's arm (rows 56, 57). The label:
- Read the log with `routing_guard._read_session_config_keys_log`, given an object whose `__contains__` always returns true as `wanted_session_ids`, so it keeps every session's rows (row 4).
- Take the latest of those rows at or before the PR's `merged_at`, the two compared as times.
- Among rows tied at that time, take the last in the reader's order, as routing-guard's `>=` does within one session (routing_guard.py:888). The reader's order takes the sessions in the order each first appears in the file, and each session's rows in file order (routing_guard.py:820-821). Within one session that is the later file line, the tie rule docs/session-config-keys-log.md:43 states for one session's rows. Across sessions that doc states no rule, and the reader keeps no file order to apply one (row 155).
- Classify each key in that row with `routing_guard._key_state_in_round_row`, passing the row as `_RoundRow(row, None)` (row 84).

First match wins (row 38):
- `none`: the log is absent or unusable, no row precedes the merge, or the routing key has no state because its value is `unreadable` or absent (row 6);
- `pilot`: `architect_disposition_challenge_pilot` reads on. An absent or `unreadable` pilot value is unknown, not on, so it never makes a PR `pilot` (rows 8, 72, 73);
- `on` or `off`: otherwise, from the routing key.

A `none` or `pilot` PR has no arm, so it leaves the study and the run file counts it by reason. The engineer changes any account's routing key whenever they like, with no schedule and no skip after a change (rows 39, 57). A PR takes the state logged before its merge, so a PR whose rounds ran across a change can take the wrong arm. A wrong arm pulls both ratios toward 1, which favors no meaningful difference and can hide a better or worse readout (rows 38, 179).

**Exclusions.**
- `ledger_rounds.select_ledger_prs` runs once, with every current row of every source passed as its own one-row group (rows 1, 2). Every row is already current. A second collapse could merge two rows that share a `machine` value through a shared identity file or a reused legacy label (row 60), and a `--pool` file mixes several accounts' rows with no account column to regroup them by.
- `select_ledger_prs`'s five exclusions apply as they do in `review-cost-by-size`, a PR with a cell row on two accounts or two machines included.
- A kept PR's row is its one current row whose `review_rounds` cell is not empty. That row brings its source and its logged label.

The study then excludes, first match counted:
- no `code-review` round before merge: the skill's pre-merge list from `select_ledger_prs` is absent or empty, tested for truth as `review-cost-by-size` does, because a skill whose rounds all fall after the merge keeps an empty list (rows 35, 109);
- a `model_breakdown` cell that is empty, is `{}` or holds a group `pricing._reprice_token_splits` cannot price, or a row whose `unpriced_turns` or `invalid_usage_records` is not 0, because each leaves the cost measure short (rows 11, 83, 108);
- a changed-line count in no size bucket, which only a negative sum of additions and deletions gives (rows 198, 199);
- a `none` logged label (row 6);
- a `pilot` logged label (rows 8, 72).

**Measures**, per PR:
- Rounds: `code-review` plus `ready-for-review` rounds before merge, the list lengths `select_ledger_prs` returns. They leave out after-merge rounds and `plan-review` rounds (rows 10, 34).
- Cost: each `model_breakdown` leaf's `tokens`, never its `usd_micros`, re-priced at the pooling checkout's rate table (row 11). Rows captured under different rate stamps then compare, because the exclusions keep only rows whose cell covers every turn (rows 83, 108).
- One source: a kept PR whose other rows hold no cell takes both measures from its one cell row, which covers only that row's machine. Its rounds and cost can then fall short of the whole PR's (row 110). So can a kept PR whose row on another machine sits under a former name, which the study does not read (row 166).

**Size buckets, adjustment and interval.**
- Each eligible PR falls in one of `review-cost-by-size`'s size buckets by its changed-line count, additions plus deletions (row 12). Both commands assign the bucket through `review_cost_by_size._size_bucket_index` (rows 85, 196). A bucket's lower edge is inclusive and its upper edge exclusive (row 85). A PR whose count fits no bucket never becomes eligible (row 198). PRs from every machine share the buckets (row 63).
- In the sample of the look a run reads, a bucket holding fewer than `_MIN_PRS_PER_BUCKET_AND_ARM` PRs of either arm is dropped. That floor is 20 at every look (rows 81, 88, 178). Its PRs enter neither the means nor the interval. The run file counts them under `size bucket below the floor`, beside the exclusion counts rather than among them, because the drop applies after the close (rows 69, 71). The PRs left are the comparable ones.
- A drop narrows that look's readouts to the kept buckets. The kept-bucket ratio can differ from the all-bucket ratio in either direction (rows 90, 91, 102). By row 89's proxy, the first look probably drops this repository's thinnest bucket and the later looks probably drop none (row 178). A look with no bucket left computes no ratio, and both measures read can't tell (Readout).
- For each measure, the adjusted off-arm mean is the off arm's bucket means weighted by the on arm's PR count per bucket. The ratio is the on arm's mean over that adjusted mean. This removes the gap between the arms' size mix across buckets, though not a gap inside one bucket.
- At the look a run reads, each ratio gets one percentile interval from a bootstrap:
  - Its level is 1 minus that look's share of the study's 5%: 0.001 at the first look, 0.001 at the second and 0.048 at the final look, so 99.9%, 99.9% and 95.2% (rows 173, 182, 192).
  - It runs 10,000 replicates with seed 0. The record chose that replicate count for routing-guard's 95% interval, and seed 0 is routing-guard's own code choice (rows 18, 112).
  - At the two 0.001 looks, 5 replicates lie beyond each bound, which raises each of those looks' miss by about 0.02 percentage points. The seed makes a re-run over the same sources read the same bounds (row 194).
  - A replicate resamples PRs with replacement inside each arm-and-bucket group, so every bucket keeps both arms and every ratio stays defined. A ratio over a zero denominator reads as infinite when its numerator is positive, and as 1 when its numerator is 0 too (routing_study.py:457-461).
  - Each replicate draws both measures from the same PRs.
  - The draw follows four rules:
    - each group's PRs are ordered by PR number;
    - the groups are drawn in bucket order;
    - within a bucket, the off arm is drawn first;
    - one generator, seeded once, draws every group.
  - Together these keep the bounds independent of the order of the sources.
  - Each measure's replicate ratios are sorted before `review_rounds._resample_percentile` takes the bounds (row 13).

**Looks.**
- A PR is eligible when no exclusion drops it.
- Eligible PRs are ordered by `merged_at`, compared as times, then by PR number.
- `_LOOK_PRS_PER_ARM` holds three per-arm counts: the first, second and final looks' (Per-arm minimum).
- Each look closes at the first PR at which both arms hold that look's count of eligible PRs, so a close turns on no bucket's floor (row 69).
- A look's sample holds every eligible PR up to its closing PR, and a PR merged later never enters it. Each look's sample therefore holds the one before it.
- A run reads the latest look whose sample has closed, and no other look (row 173).

A PR's arm rests on log rows written before its merge. So a re-run over the same sources reads the same look samples and arms while no account's log is trimmed (docs/session-config-keys-log.md:123). A late `pr-cost --record` or re-record, a newly pooled file or a rate-table change can still move a look's close, so a re-run is not by itself the same look (row 173).

**Counting runs.** A run qualifies when:
- it covers the pooling Mac's own accounts and a `--pool` file from every other machine that holds opted-in accounts (row 211);
- each `--pool` file comes from a run its machine made in the same sitting, with no PR recorded on that machine in between (row 121).

The first qualifying run to read a look, before any counting run has read a later look, is that look's counting run, and its readouts are that look's (row 211). The study stops at the first counting run whose rounds readout is definite, and otherwise at the final look's counting run, so a can't tell there is final (row 172). The stopping run's two readouts are the study's result.

Every other run is a progress check, and its readouts count for nothing (row 173):
- a run that does not qualify: one missing a `--pool` file from some other machine that holds opted-in accounts, or with a file kept from an earlier sitting;
- a qualifying run that reads a look an earlier counting run already read, or a look earlier than one a counting run read;
- every run after the study stops.

A look that gets no counting run, because the data passed it between two qualifying runs, is skipped. A skip only spends one chance to stop early (row 173). A look's sample is set by its count, not by when its counting run happens, so a progress check seen first does not change what the counting run reads, short of the late records Looks names.

The pooling Mac's state folder holds one counting-runs file, `~/.local/state/routing-study/counting-runs.txt`, the study's record of which runs counted (row 189). Its `.txt` extension sits outside the data-file read hook's list, which would deny the session's `Read` of a `.tsv` (row 138, docs/security-hardening.md:498-500).
- Each line is the counting run's file name, as its stderr line names it, a tab, and its stdout line, which is in the second or third form and names its look (Output).
- The session's next step after a counting run prints appends that run's line, before it reports or runs anything else.
- The session writes the file only by an append that never truncates or rewrites it. It creates the file empty only at the engineer's word that no run has counted yet, with a write that never replaces an existing path.
- Before classifying any run, the session reads the file by that path alone. A run is a progress check when either holds:
  - it qualifies, and the file already holds a line for its look or a later one;
  - the file holds a line in the third form, the stopping run's.
- A session stops for the engineer, and never takes its own run as a counting run, when it finds no file or cannot classify a run from it. It cannot classify a run when the file holds a line of another shape, two lines for one look, or a line after a third-form line.
- One pooling session runs at a time, because the read and the append are two steps.
- Its lines count as figures (row 187), so no public artifact quotes them.

The command cannot tell a counting run from a progress check, because it never learns how many machines record, when a file was made, or which looks earlier runs read. The rule therefore lives in the record paragraph and the docs.

**Readout.** At the look a run reads, each measure's interval reads four ways against its margin, 1.25 for rounds and 1.10 for cost (rows 22, 167, 168, 174, 185):
- better: the upper bound is below 1;
- worse: the lower bound is above 1;
- no meaningful difference: the lower bound is at or above the margin's reciprocal, and the upper bound is at or below the margin;
- both: an interval that is better or worse and also no meaningful difference reads `better and no meaningful difference` or `worse and no meaningful difference` (row 168);
- can't tell: none of these;
- no bucket left: a look whose sample keeps no bucket after the floor computes no ratio and runs no bootstrap, and both measures read can't tell (row 178).

A rounds readout other than can't tell is definite.

What the readouts mean:
- Rounds alone decides the stop.
- Cost is read at the same look and never stops the study, because its power is not sized (rows 82, 174).
- Each measure's readout is wrong at most 5% of the time, as far as each interval holds its level (row 173).
- The two measures are not adjusted for each other, so the chance that either readout is wrong can reach 10% (row 173).
- A counting run's can't tell still bounds the ratio. An upper bound at or below the margin rules out meaningful harm, and a lower bound at or above its reciprocal rules out meaningful benefit, within the same 5% (row 173). The run file holds both bounds.
- At a stop before the final look, the run file's point ratios tend to overstate the effect's size, so the readouts, not the ratios, are the study's result (row 190).
- Escapes stay out of the readouts, because the ledger holds no round args. The record's existing escape audit remains their report (rows 26, 33).

**Output.**
- Stdout carries one line with no digit, in one of three forms:
  - `routing-study: no look yet (<short>)`, before the first look closes;
  - `routing-study: <look> look: rounds can't tell (<short>)`, at the first or second look when rounds reads can't tell;
  - `routing-study: <look> look: rounds <readout>; cost <readout>`, at a look whose rounds readout is definite, and at the final look whatever it reads.
- The slots take fixed text only:
  - `<look>` reads `first`, `second` or `final`;
  - `<readout>` reads `better`, `worse`, `no meaningful difference`, `better and no meaningful difference`, `worse and no meaningful difference` or `can't tell`;
  - `<short>` reads `on arm below the <next> look`, `off arm below the <next> look` or `both arms below the <next> look`, where `<next>` names the next look to close: `first`, `second` or `final`.
- Once the schedule's counts are public, the line's look name and short-arm phrase, and the exit code, each count as a figure (row 187).
- Stdout never says stop or continue. A progress check can print the third form on a run that ends nothing, and only the counting-run rule tells the two apart (Counting runs).
- The line prints only after the run file is published, so a stdout line means the file exists. Every refusal and fault leaves stdout empty. A session acts on the stdout line, and empty stdout means the run failed, whatever its exit code.
- Exit codes:
  - 0 the third form: this look ends the study if this run is its counting run;
  - 3 the first two forms: this run cannot stop the study, and at a counting run its second-form line is still that look's readout (Counting runs);
  - 2 a refusal, an unusable `HOME`, an unresolved origin, an opt-in fault or a run-file publish failure (rows 219, 220);
  - 1 an unreadable or malformed opted-in ledger, on which the shared ledger reader exits itself, or a machine identity the shared resolver cannot read or create, on which it exits itself, always with empty stdout (rows 86, 228). No readout exits 1;
  - 4 any other I/O or unexpected error, a failure to create or list the state folder included.
- The `PR_COST_LEDGER_PATH` refusal and the origin check run before the first ledger read, which keeps the ledger-path reader's own exit 1 unreachable (pr_cost_ledger.py:162-173).
- Stderr carries:
  - the no-ledger, no-log and skipped-lines notices, and the fixed notice in place of `_config`'s text (row 210);
  - after the publish, one line naming the run file by its name alone, with the folder written as the literal `~/.local/state/routing-study`, and telling the reader to read it outside any Claude Code session, so neither stream holds the home path (rows 218, 220);
  - an I/O error line holding only the error's `strerror`, as routing-guard prints it;
  - the fixed unexpected-error line naming the innermost frame through `routing_guard._innermost_frame_name`, as routing-guard prints it (routing_guard.py:2033-2038).
- The run file (rows 216, 218):
  - Its folder is `~/.local/state/routing-study/` under the `HOME` environment value, the folder every study file already sits in (row 189). An unset, empty or relative `HOME` exits 2 with one fixed line, because a relative folder would sit under the working directory, which can be inside a checkout (row 220).
  - After the readouts are computed, the command creates the folder, missing parents included, at mode `0700` when it is missing. A folder another run creates at the same moment is no error. The command leaves an existing folder's owner and mode as they are.
  - Its name is `run-<machine>-<N>.tsv` (rows 224, 229):
    - `<machine>` is the machine identity of the first opted-in account in the order Accounts reads them, which is sorted resolved root path (row 229).
    - The command reads it through `ledger_common._resolve_machine_identity`, given that account's config dir and `account-<K>` as its location label, as `pr-cost --record --all-accounts` calls it (pr_cost.py:957-961).
    - It is the `machine` value that account's rows recorded under a generated identity carry (row 228).
    - An opted-in account always exists by then, because a run with none exits 2 before any ledger read.
    - The resolver mints an identity for an opted-in account that has none, so a run can create that account's `<config-dir>/machine-id`.
    - It never mints one for an account that did not opt in, the opt-in boundary pr-cost and cost-ledger also keep (row 228).
    - It exits 1 itself on a malformed identity file or a failed create, with stdout still empty. Its message is pr-cost's, which says to delete the file, so the docs send the operator to docs/pr-cost.md § "Machine identity" before any delete (row 228).
    - Every identity is exactly 8 lowercase hex characters, so the label holds no `/`, `.`, `-` or space, and the name parses back without ambiguity (row 228).
    - N is one above the highest number among the folder's names with this run's `run-<machine>-` prefix, compared as integers, or 1 when there is none. No other name in the folder sets N, another machine's run files included.
  - `ledger_common._publish_new_file` publishes it at `0600` under a temp name that keeps the `.tsv` extension, and never replaces an existing entry (row 219).
  - Every outcome but created exits 2 with one fixed line that names the file by its name alone and covers all three causes: another run took the name, or the folder cannot be written, or it cannot be hard-linked. The line does not say to run again, because only the first cause clears that way.
  - The command takes no output path and runs no git-tracked check on the folder (rows 217, 221).
  - The shared top-level `--config-dir` test runs each member of the refusal tuple with no other argument, which a command with no required argument satisfies (row 113).
- The run file holds, in order:
  - the provenance line, `# routing-study DO-NOT-PUBLISH revision=<_STUDY_REVISION> origin=<host>/<repo>`, naming this checkout's origin;
  - a header of `logged` and the ledger's current columns, tab-separated;
  - `#` lines holding every figure:
    - the number of `--pool` files, the row count from this machine's accounts, and the row count from each `--pool` file in argument order (row 209);
    - per arm, the eligible count;
    - once a look closes, for the look the run reads:
      - its name;
      - per arm, the sample count, the comparable count, each measure's mean over comparable PRs and the sample's count per bucket;
      - the off arm's adjusted mean of each measure, the only adjusted mean (Size buckets, adjustment and interval);
      - both ratios with their bounds;
      - each measure's readout;
    - the count per exclusion reason over every PR read, the `none` and `pilot` ones included;
    - once a look closes, beside those, the count under `size bucket below the floor` in the look the run reads;
  - this run's current rows for this repository, each its logged label, a tab, and the row formatted with `pr_cost_ledger._format_pr_cost_ledger_row` (row 15).

**Pooling.** Each machine writes its own file of rows, for two reasons:
- a PR's logged label needs its account's log, which stays on that machine (G2);
- the sample order, the PR-number dedup and the bootstrap each need every PR's own row.

The `--pool` reader:
- runs no owner, mode or folder check, because a copy arrives at whatever owner, mode and folder the receiving machine gives it (rows 52, 53);
- splits the file on newlines without stripping a line, because a row whose `review_rounds` cell is empty ends in a tab (docs/pr-cost.md:90);
- past the provenance line and the header, skips `#` lines, and skips blank lines as the ledger parser does (pr_cost_ledger.py:522-524).

Three content checks refuse a file that breaks the format, came from another checkout or was passed twice. They do not catch a copy cut at a line boundary or a cell changed to another valid value (row 53). Each exits 2 with empty stdout and a fixed message naming the operator's own argument and never a cell (row 69):
- `not this checkout's run-file format`: line 1 is missing or is not the provenance line this run writes, or line 2 is missing or is not this checkout's header (row 30). Its fix is to run every machine from a checkout of this repository with the same origin at the same commit, and run routing-study there again.
- `not a routing-study row`, with no line number, because one would count the other machine's rows above it (row 208): the file is not UTF-8 text, a row's label is unknown, or the rest of the row fails `pr_cost_ledger._parse_pr_cost_ledger_row_cells`. One handler serves all three (row 70). Its fix is to copy the file again.
- `duplicate corpus`: one capture appears in two sources' current rows, the rows a run file holds and `select_ledger_prs` reads (row 144). A capture is one `(host, repo, pr_number, machine, captured_at)` key.
  - The local accounts count as one source, and each `--pool` file as one. A capture repeated between two local accounts is therefore no refusal: its PR drops as a PR with two cell rows (row 230).
  - A file passed twice, two runs' files from one machine, or a run's own file passed back all repeat captures. `select_ledger_prs` would otherwise drop each such PR as a PR with two cell rows rather than refuse (row 1).
  - The message also names two other possible causes: a ledger copied between machines (row 80), and a config dir synced between them, whose fix is to leave that machine's file out.
  - Two machines that share a `machine` value through a shared identity file write different captures, so they pool (row 60).

A `--pool` path that cannot be read exits 2 with a fixed line naming that argument. A run writes only its own rows to its run file, so no file ever carries another machine's rows.

**Per-arm minimum.** `_LOOK_PRS_PER_ARM` holds the three looks' per-arm counts, fixed in this plan (rows 171, 180).
- The final look's count is the earlier pooled re-size's count, sized from the ledgers of all three machines with no new sizing run (rows 37, 58, 157).
- The first count is the recipe's formula at a 1.5x margin, computed by rescaling the final count with no further run. The second is a midpoint the session picked. Neither is sized for a readout the study reports (row 183).
- The synthetic check below has rerun on that run's scratch script text, unchanged, with the cross-session tie case and the shared-capture case as they now stand, and it passed (row 175).
- The engineer's yes to the counts for this plan is row 180, step 3 of the order below, which supersedes row 176.
- Row 20's count no longer sets any part of the design, which reads three looks (row 171). It was sized under an earlier form of the recipe below, and the engineer chose to re-size it under the current one (rows 104, 105, 106, 137).
- The re-size and its yes run in this order (rows 123, 124):
  1. the last plan-review round before the re-size, and the revision answering it (row 148);
  2. the re-size, which runs the recipe as this plan then states it;
  3. the engineer's yes to the schedule's counts, recorded in this plan as a review answer;
  4. this plan's approval;
  5. the module constant's yes, then dispatch 1 (Dispatch split).
- A revision that changes the recipe after step 2 and before step 4 sends the session back to step 2, so the count never carries a departure from the recipe this plan states (row 104).
- Row 182's split changes each look's level, not the recipe, so it sends the session back to no step.
- The earlier pooled re-size stands as step 2 (row 157):
  - It ran before the revision that added a former-name rewrite to the recipe, and that revision voided its count under the rule above.
  - Row 163 drops the rewrite, so the recipe it ran is the one this plan states again.
  - A later revision that changes the recipe before step 4 still voids it.
- On each machine, a scratch script outside this repository, its text the same on every machine (rows 55, 142):
  - reads the accounts Accounts reads, each opted in through `pr_cost_recording`, and only their rows on this checkout's origin host under its repository (rows 16, 17, 24);
  - keeps each account's current rows, as Accounts does (row 2);
  - applies the study's exclusions but the size-bucket one, the `none` and `pilot` ones included, so every kept PR holds an arm;
  - takes each label by the Arm rule, its tie rule included;
  - skips the size-bucket floor, as a look's close does, because the floor turns on which other-arm PRs exist rather than on rounds;
  - skips the exclusion of a changed-line count in no size bucket, because the spread reads rounds alone and never a PR's size, so a malformed size cell leaves the PR's rounds valid for the CV. The re-size's script predates that exclusion, so the final count carries no departure from this recipe (rows 198, 213);
  - writes one new private `.tsv` file in the `0700` state folder, outside any git working tree (rows 60, 127, 138):
    - its first line, a `DO-NOT-PUBLISH` provenance line;
    - each kept PR's number, arm and rounds measure;
    - every PR number holding a current row with a `review_rounds` cell, kept or not;
    - each current row's capture key.
- Every scratch run, the per-machine runs and the pooling run alike, prints only fixed text, with no figure, PR number or cell. The pooling run's count and its shared-capture answer are the one exception (row 138). A run that cannot keep to that sends its stdout and stderr to a new file in the state folder that the session never reads.
- Before any real run, the session checks both scripts on synthetic rows only (rows 104, 142):
  - The per-machine script's label and exclusion logic, and the pooling run's drop and shared-capture answer, run on synthetic ledger and log rows, with the expected kept set and answer spelled out by hand.
  - The rows cover the last sizing script's four departures, the cross-machine drop, the shared capture and the repository filter:
    - a merge before the account's first log row, dropped as `none` rather than counted as on;
    - the disposition-challenge pilot key on, dropped as `pilot`;
    - a nonzero `unpriced_turns`, dropped;
    - a tie at one `logged_at` across two sessions, won by the last row in the reader's order (Arm):
      - the log's lines read session s2 at an earlier time, then s1 at the tie time, then s2 at the tie time;
      - the two tied rows disagree on the routing key;
      - the reader's order picks s1's row, where file order and sorted session ids both pick s2's;
    - a PR with a cell row in two machines' files, dropped by the pooling run (row 127);
    - one capture in two machines' files, which the shared-capture answer reports;
    - a row under another repository on origin's host, left out.
  - A kept set or answer that differs from the spelled one is fixed in the script, and the check runs again, before any real run.
  - The synthetic rows hold no ledger figure, so the check needs no send.
- Each other machine's sizing file reaches the pooling Mac by One run's steps 1 to 6, in place of a run file: the sentinel check before the send, the result check, the share straight to AirDrop, the delete and the move rule (rows 125, 126).
- One pooling scratch run on the pooling Mac, over every machine's file, in this order:
  1. It drops a kept PR whose number holds a cell row in another machine's file. Every file holds one repository's rows, so a PR number names one PR. Each machine's run already drops a PR with two cell rows on that machine, so together they drop every PR that `select_ledger_prs`'s multi-row test drops, whatever other exclusion its rows meet (row 127).
  2. It checks whether any capture appears in two machines' files.
  3. When either arm holds fewer than 30 of the PRs left, it prints a fixed line naming the arm or arms below 30, and the shared-capture answer, with no count. The session then stops for the engineer before any ask (rows 145, 146, 147).
  4. Otherwise it computes each arm's CV and the count over the PRs left, by the formula below, and prints only the count and the shared-capture answer (rows 27, 55, 80).
- The shared-capture answer:
  - no shared capture settles row 80 for current rows, the rows `duplicate corpus` compares (row 144);
  - a shared capture means `duplicate corpus` would refuse every pooled run, so the session stops for the engineer before this plan's approval.
- The count is the smallest multiple of 10 at or above (1.959964 + 1.281552)² × (CV_on² + CV_off²) / (ln 1.25)². That is equal arms, a true ratio of 1, a 95% two-sided interval and approximately 90% power for its upper bound to fall at or below 1.25 (rows 20, 62).
- Each arm's CV is that arm's sample standard deviation of the rounds measure over that arm's own mean, with every machine's PRs of that arm pooled (row 63). Measuring each arm against its own mean keeps the gap between the arms out of the spread (row 62).
- The final look reads a 1 − 0.048 interval and needs both bounds inside the band for no meaningful difference, so the recipe's 90% does not carry to it. When routing makes no difference, a can't tell at the final look is likelier than the recipe's 10%, about 16% under the recipe's own approximation (rows 177, 186).
- The schedule's counts enter each of their two artifacts only after the engineer's own yes for that artifact: this plan and the module constant. No single-account publication command produces the final count (row 19).
  - This plan's yes is row 180, a review answer given before this plan's approval (row 123), holding the counts and their citation.
  - The module's yes comes after this plan's approval and before dispatch 1, which writes the counts with their citation comment. That yes is row 200, and the comment stays as written (rows 201, 202). Row 214 records what this plan holds of what that ask named.
  - Each yes comes in the session that writes its artifact, because a recalled yes does not count (row 19).
  - A yes for this plan covers no other artifact (rows 19, 65).
- Each ask names:
  - the three counts, each with its own source (row 183);
  - whether either earlier count came from a figure computed on the ledgers, which the ask then proposes as a figure of its own (docs/private-project-redaction.md:254-256);
  - whether the counts compose with an earlier authorized count, rows 20 and 64's included, and the check's result (docs/private-project-redaction.md:272-279, row 184);
  - the recipe;
  - the artifact;
  - every departure of the re-size from the recipe, or that it had none, with the synthetic check's result (row 142);
  - that the final count beside the recipe bounds the arms' rounds spread, so the yes covers that spread too, as row 92's did for row 20.
- The citation comment beside `_LOOK_PRS_PER_ARM` is one line naming:
  - each count with its own source (row 183):
    - the final count: the record's recipe;
    - the first count: the recipe's formula at a 1.5x margin, computed by rescaling the final count;
    - the second count: a midpoint the session picked;
  - any departure;
  - the artifact;
  - the time of the yes.
- The record paragraph names `_LOOK_PRS_PER_ARM` and states the recipe of its final count but no count, so it needs no yes.
- In this plan the counts appear only at these sites:
  - the schedule's counts: row 171's quote, row 180, which cites the yes, and the Context's selection list, which quotes row 171's label and the engineer's typed words;
  - row 20's count, which no longer sets the design: row 20's quote alone. The Context's selection list omits it from row 20's label, and row 89 names it only by its row;
  - an older count: row 64's quote alone (rows 78, 97).
  - Both quotes stay verbatim, and the Context's Publication limit names them as its one exception (rows 205, 206).
- The times of the yeses in rows 20, 64, 180 and 200 are this plan's only dates, because each look closes on PR counts, not time (rows 32, 50).
- No other artifact states any of the counts: not the record, the docs, the test file, the CHANGELOG, a commit message or the PR body.
- No test or fixture states any of the counts. Each test that depends on them sets its own lowered schedule of three counts, so the citation comment is the only guard against a silent edit of a count. A structural test that states no count guards the schedule's shape (row 19).

**Text.** One dated paragraph at the end of the record's § "Dogfood" is the rule's only home (row 45). It states:
- the rows read: this repository's, under its current name only, because no row recorded under a former name holds a current-rule cell (row 165);
- the per-PR arm from each account's config-keys log at merge, and the logged labels that drop a PR;
- the exclusions, a changed-line count in no size bucket among them (row 198), and the measures;
- the size buckets, with the floor that drops a bucket;
- the adjustment (row 131):
  - the off arm's bucket means weighted by the on arm's PR count per bucket;
  - it removes the gap between the arms' size mix across buckets, but not a gap inside one bucket;
  - that gap is widest in the top bucket, open above 800 changed lines;
- in one sentence, that a readout after a bucket drop covers only the kept buckets, and that whoever reads a counting run checks the run file's `size bucket below the floor` count and the on arm's comparable count against its sample count (rows 90, 91, 102, 133);
- the interval at each look (rows 173, 182, 192, 194):
  - a percentile bootstrap that resamples PRs within each arm-and-bucket group, with 10,000 replicates and seed 0;
  - its level, 1 minus that look's share of the 5%;
  - the shares, 0.1%, 0.1% and 4.8% in look order;
  - that the split needs no correlation between looks;
  - that at the two 0.1% looks 5 replicates lie beyond each bound, which raises each of those looks' miss by about 0.02 percentage points;
  - that the seed makes a re-run over the same sources read the same bounds;
- the three looks:
  - each closes on its count;
  - a run reads only the latest closed look;
  - each look's counting run, the first qualifying run to read it before any counting run has read a later look, its same-sitting `--pool` files included (rows 121, 211);
  - the counting-runs file that records each counting run (row 189);
  - the stop (row 172);
- the margins and their reciprocals;
- `_LOOK_PRS_PER_ARM`:
  - the sizing recipe of its final count;
  - that its first count is the same formula at a 1.5x margin and its second a midpoint, neither sized for a readout the study reports (row 183);
  - no count;
- the readouts, as Readout states them (rows 168, 173, 174, 190):
  - the four-way readout of each measure;
  - that rounds alone decides the stop;
  - that each measure's readout is wrong at most 5% of the time, and that the chance either is wrong can reach 10%, because the two are not adjusted for each other;
  - that a counting run's can't tell still bounds the ratio;
  - that at a stop before the final look, the run file's ratios tend to overstate the effect's size, so the readouts, not the ratios, are the study's result;
- that the machines count as one pool (row 63);
- what the comparison assumes, and which way each error pushes:
  - no drift over the study's span in rounds or in cost per PR beyond what the size buckets explain (rows 61, 111, 131):
    - re-pricing at one rate table removes rate changes only, not changes in model mix or in tokens per turn;
    - the off arm can fill from PRs merged long before the on arm's, so a readout can compare earlier PRs with later ones (rows 74, 96);
    - with the on arm later on average, a rising per-PR trend pushes a ratio up, toward worse, and a falling one down, toward better (rows 111, 179);
  - on-arm PRs larger than the off arm's inside one bucket push both ratios up, toward worse, and smaller ones down, toward better (rows 131, 179);
  - a capture made after some of a PR's sessions aged out leaves both its measures short, and no field marks it. A PR first recorded before the repository's move is a known source, because its current capture skipped the re-record contract's reproduction check. When such captures fall mostly in the off arm, as older PRs captured late do, both ratios move up, toward worse (rows 132, 179);
  - a PR on the wrong side of a routing change pulls both ratios toward 1, which favors no meaningful difference and can hide a better or worse readout (rows 38, 179);
  - a kept PR whose other rows hold no cell, or whose row on another machine sits under a former name, counts only its cell row's machine, which can leave its measures short, in no known direction for the ratios (rows 110, 166);
  - the recipe's power (rows 62, 177, 186):
    - its 90% is approximate, in no known direction;
    - it does not carry to the final look, where about one study in six ends can't tell when routing makes no difference;
  - a kept bucket near the floor in the off arm, when that bucket carries much of the on arm's weight, leaves the interval covering less than its level, mostly by a lower bound set too high. That leans toward a false worse readout, mainly when the true ratio sits near 1 (rows 81, 179);
  - the interval treats PRs as independent within one arm and bucket. Runs of related PRs inside one arm make it too narrow, so a definite readout comes more often than its level allows, in no fixed direction (rows 143, 179);
  - the cost readout's power is not sized, so it can read can't tell at the look where rounds stops the study (rows 82, 179);
- that the readouts rest on unauthenticated inputs, as routing-guard states of its own statuses (routing_guard.py:86-90):
  - ledger and config-keys log rows that any process running as an account can write;
  - `--pool` files that pass through whatever devices and services the route between machines uses (row 212);
  - the counting-runs file, which any process running as the user can edit, and which decides whose readouts are the study's result (row 189);
- that escapes stay with the escape audit;
- that routing-guard's measurement and the existing Dogfood criteria are unchanged (rows 26, 196);
- that a public artifact names no look, short-arm phrase or exit code, because with the counts public each of these bounds each arm's eligible PR count (row 187);
- that a public artifact states the study's result only once the owner clears the bound that result implies (rows 19, 187).

The module's margin, look-share, replicate, seed and floor constants each quote the line of the new paragraph that sets them, as routing-guard's level and replicate constants quote the record (routing_guard.py:63-69, row 112).

**Alternatives set aside.**
- Skipping PRs after each routing change, or a schedule for changes: the engineer called per-account flipping overly complicated (row 39), and the grouping the engineer accepted has neither (row 57). The record states which way the resulting wrong arms push instead (row 38).
- One arm per machine (row 48): it gives every PR on a machine one arm whatever its log shows, where the engineer chose each PR's arm from its log (row 56).
- Each account's current routing key as its PRs' arm: it labels every past PR with today's state.
- A machine key in the cells, machine fixed effects in a regression, or per-machine ratios combined by weight: the engineer treats the machines as equivalent for the study (row 63).
- Keeping a bucket with fewer than the floor of either arm. With no PR of one arm, the ratio is undefined, and a closed sample never escapes that. With a few, the interval covers less than its level, leaning toward a false worse readout (rows 81, 179).
- A lower floor at the first look, where the thinnest bucket probably drops: row 81 measured the undercoverage below 20 at a 95% level, and the looks' bounds sit further out in the tails (row 178).
- A fixed stdout suffix when a bucket drops: the record sentence already sends each counting run's reader to the run file (rows 90, 102).
- A floor of 10: it undercovered further than 20 in the simulation row 81 cites (row 88).
- Merging a bucket below the floor into its neighbour: it needs its own rule for a merged bucket still below the floor, while a drop applies once, to the closed sample (row 81).
- Closing a look on comparable PRs, judged again at each PR: the close would turn on other PRs' buckets, and the engineer chose the simpler close (row 69), at the power cost row 71 states.
- One look at the final count: it cannot stop early, and the engineer picked three looks (row 171).
- Boundaries from a group-sequential design, such as O'Brien–Fleming, which spends little of the 5% at the early looks, or Pocock, which uses one nominal level at every look. Each takes its boundary values from the correlation between looks. A bootstrap ratio over a bucket drop gives that correlation in no closed form. A Bonferroni split needs none, whatever its shares, so row 182's shares keep row 173's bound (rows 173, 182).
- Splitting the 5% evenly across the looks (row 172): when routing makes no difference, about one study in three would end can't tell at the final look, against about one in six under the front-loaded split the engineer chose. The front-loaded split stops a large effect less often at the early looks (rows 182, 186).
- A cost rule that can only fail the study, reported beside the rounds readout: no PASS is left for it to veto, and it reads one direction only, the reading the engineer questioned (rows 169, 174).
- Stopping on cost too, or on both measures: cost's power is not sized, so waiting for a definite cost readout could carry every study to its final look (rows 82, 174).
- Reading every closed look in one run: an earlier look's readout belongs to its own counting run, and a look the qualifying runs skipped only spends a chance to stop (row 173).
- `stop` or `continue` in the stdout line: a progress check would print `stop` on a run that ends nothing, so the exit code and the docs' counting-run rule carry it.
- Pooling every account's repositories: the engineer chose this repository only (row 170).
- A separate `--pool` refusal for each of the encoding, label and row faults: each has the same fix, copying the file again (row 69).
- A notice per not-opted-in account: it reports a setting the engineer chose and changes no figure (row 69).
- Per-row `account` or source columns in the run file: rows already current need no account to regroup by, and no bucket keys on a source (rows 2, 63).
- Pooling `pr-cost-export` files: they carry no logged label, tokenize the machine and PR, and keep only dates (row 28).
- Pooling per-arm, per-bucket totals from each machine in place of rows: totals cannot be ordered by merge, resampled by PR or checked for a PR on two machines.
- A `next:` line after the readout: with no machine left to name, it would only repeat the short-arm phrase.
- Copying each account's raw ledger and log: the engineer would copy two files per account and pick the opted-in accounts by hand (row 31).
- Pasting rows into a session to move them: every figure would land in its context, which the private run file exists to prevent. An attachment moves the file without the session reading it (rows 77, 101).
- Scripting the copy, over SSH or any other channel: the engineer moves each file from the session's attachment to the pooling Mac with AirDrop through their phone (rows 52, 75, 76), so a script would replace no step they run.
- An owner or mode check on `--pool` files, like the config-keys log reader's or routing-guard's `--note` notice (routing_guard.py:539-540, :794): a hand copy need not keep the run file's mode, and the content checks already refuse a copy that breaks the format (row 53).
- A row count or digest that the `--pool` reader verifies: it would catch a copy cut at a line boundary, but it adds a check the engineer's cut of `--pool` checks removed (row 69).
- Keying `duplicate corpus` on `machine` alone: two machines sharing an identity file would refuse every pooled run, and the append-only ledger leaves no way out (row 60).
- Counting a capture found in two sources once instead of refusing: an older and a newer copy of one machine's file would pool silently, and a PR re-recorded between them would drop as multi-row.
- Taking the repository from the working directory's origin, as `review-cost-by-size` does: a run from another project's checkout would put that project's rows in the run file and in the attachment.
- Taking the arm from each branch's transcripts, as routing-guard does: it needs a hand-written branch note, and transcripts age out of PRs the sample counts (rows 26, 31).
- Recording the arm in the ledger at capture: a schema change that cannot reach rows already written (root).
- A new `config_enabled` reader: `_read_opt_in` already reads `pr_cost_recording`, the only key the study reads from config, since the log sets the arm (row 46).
- A stderr redirect of the study's own around `routing_guard._read_opt_in`: it repeats `_classify_capture_opt_in`'s redirect, which a notice parameter lets the study reuse with its own notice (row 196).
- Editing routing-guard's log reader to keep every row: an object whose `__contains__` always returns true keeps every row with no edit (row 4), and each line added to `routing_guard.py` moves a size ceiling that must equal its line count (row 41).
- A log-log regression on lines: it compares geometric means, while the margin is on rounds per PR.
- Pooled bucket weights for both arms: they adjust both means where on-arm weights adjust one, for no gain in what the ratio compares.
- Taking every run's readout as a look: each run becomes an unplanned look at growing data, which raises the chance of a wrong definite readout above 5% (row 173).
- `review-cost-by-size --all-accounts` plus a manual comparison: no arm, interval or readout, and the engineer would run it by hand (row 31).
- Summing the as-recorded `*_usd` columns: not comparable across rate stamps (row 11).
- One opt-in helper for the four duplicated opt-in ladders: a refactor beyond this change (row 46).
- Checking the retired round-2 and the fix-plan pilot keys as well: neither changes how a round runs, and neither was on in any account's log (rows 8, 72).
- Grouping current rows by PR and calling `_row_exclusion_reason` and `_price_rounds_before_merge` directly: it re-implements `select_ledger_prs`'s loop, which one-row groups reuse whole.
- Moving ledger read faults off exit 1: the shared ledger reader exits 1 itself, so it needs a `SystemExit` catch, while empty stdout already marks every fault (row 86).
- A per-row `host` and `repo` check on `--pool` rows: the provenance line's origin refuses a whole file in one comparison.
- The command judging each look's counting run from a run time or a source count: it would need the number of machines that hold opted-in accounts, which it never learns. The run file's source-count lines only let a reader check a counting run's `--pool` coverage, and the counting-run rule still decides (row 209).
- Stating the counts in the record paragraph as well: a third artifact and a third yes for numbers the module constant already holds.
- Dropping `_STUDY_REVISION`: the header check sees only the ledger's columns, so a file labelled under other rules would pool unrefused, against row 30.
- Naming the sizing run's further departures in row 20's citation, as rows 79 and 93 chose for its first two: the engineer chose to re-size instead (rows 104, 106).
- An inline top-level `--config-dir` check, as routing-guard's compute has (routing_guard.py:1967-1968): it gives one refusal a second home beside the shared tuple (row 113).
- Comparing the sender's Claude Code version with one the docs name, and sending a sentinel only on a change: Claude Code updates itself, so the docs would carry a version to keep current. The compare would also miss a project binding that changes within one version (rows 116, 117).
- Blocking only a result that names a project's shared folder: a later version can add an outcome or reword that line, so the check lets only plain delivery through (row 117).
- The `file_uuid` as the sentinel check's positive control: the session's own command lines hold it, so its count cannot show that a tool result reached the file (row 120).
- A run time in the provenance line, with the sample capped at the earliest source's time, to keep a stale `--pool` file out: a module change for what the counting-run rule settles (row 121).
- Excluding a kept PR whose other rows hold no cell: it needs the study's own check after `select_ledger_prs`, heavier than the case warrants (row 110).
- Naming the sizing run's extra kept PRs, those with a cell row on another machine, as an accepted approximation: the count would then be sized on PRs the study drops, the mismatch row 104's re-size exists to remove (row 127).
- Separate sizing files for kept PRs, cell-row PR numbers and capture keys: each file adds a sentinel check, a send, an AirDrop and a delete on every machine, against row 31's ask to minimize manual steps.
- An unwrapped encoding through GNU `base64 -w 0`: its macOS counterpart was not checked here, while a 32-hex sentinel keeps the encoding on one line with one command (row 130).
- Reading ledger rows recorded under a former name of the repository, in this command and in `review-cost-by-size`, through a `--former-repo` flag that rewrites them to origin's repository before each account's collapse (rows 149, 159, 160):
  - no such row holds a current-rule `review_rounds` cell, so neither command would keep one more PR (row 165);
  - its only effects would be larger exclusion counts, and a multi-row drop of a PR with a cell row under each name on two machines (row 166);
  - it costs a flag on two commands, a provenance field, a `--pool` format clause, a lookup to confirm each name, and their tests and docs, against the handoff's "way too complicated and over-engineered";
  - the engineer chose to drop it (row 163).
- Taking the later file line across sessions on a `logged_at` tie, extending docs/session-config-keys-log.md:43 past one session: the reader keeps no line order across sessions, so it needs routing-guard's reader edited (row 26) or a spy on its membership calls (row 155).
- An `--out` path the operator chooses, guarded by the shared git-tracked check: the engineer never asked for a chosen path, and guarding one led this PR to widen that check for seven other write destinations (rows 216, 217).
- A run file named by date or time: while run files stay in the folder, the machine label and one above that label's highest number keep names unique across machines and order them by run, with no clock (rows 218, 224, 231).
- A counter file that keeps N rising after a run file is deleted: it adds a state file for a case the keep-every-run-file rule removes (row 231).
- Reusing `ledger_common._publish_new_owner_file`: its refusals name `--out` and tell the operator to pass a new path, which a run with no output path cannot do. `_publish_new_file` leaves each caller its own message, as routing-guard's capture uses it (row 219).
- `Path.home()` for the folder (row 220):
  - with `HOME` unset or empty, where `_config_dir.config_dir()` refuses, it falls through to the password database or a path that is not the owner's home;
  - it passes a relative `HOME` through.
- A git-tracked or mode check on the folder inside the command:
  - the engineer asked what the git-tracked check guards against (row 217);
  - the command's own file is `0600` whatever the folder's mode;
  - the session's folder check covers the files the session writes, and the engineer's once-per-machine confirmation covers the work-tree shapes (One run, row 221).
- A session check that a landed copy's name matches `run-<8 hex>-<N>.tsv` before the move: nothing reads a copy's name, and the move's destination check already refuses to replace any path, so the check would guard no property (row 232).
- Each local account as its own `duplicate corpus` source, refusing a capture two accounts share: two accounts sharing one identity file, a setup docs/pr-cost.md:261 supports, can capture one PR in one second under `pr-cost --record --all-accounts`, and every later run would then refuse with no way out of the append-only ledger (row 230).
- Run files numbered from 1 on every machine, with each landed copy renamed `pool-<N>.tsv` on the pooling Mac: the engineer chose the machine label in the name, so a copy lands under its own name (rows 222, 224).
- The active account's machine identity for the label: an active account that never opted in has none, and minting one there crosses the boundary pr-cost and cost-ledger keep (row 228).
- A fixed refusal when the labelled account has no identity file: the shared resolver already mints one for an opted-in account, as `pr-cost --record` would at its first capture (row 228).

**Assumption ledger**

**Root:** Whether routing `/code-review` rounds through `review-orchestrator` costs more review rounds or whole-PR cost than the engineer's margins allow can be read only from pr-cost ledger rows spread over several accounts and machines, and no ledger row records the routing state its PR ran under.

**Givens:**
- G1. A ledger row holds no session id, routing state or work-start time, its round lists hold no timestamps, and `head_branch` is a per-run opaque label. Reason: every recording machine has already written these rows (`pr_cost_ledger.py:26-60`, `docs/pr-cost.md:99`, `:397-399`).
- G2. Each account's config-keys log sits only in that account's config dir on its own machine. Reason: the recorder writes it there (`docs/session-config-keys-log.md:3-5`), and syncing logs between machines needs a decision outside this plan.
- G3. A figure computed from a multi-account read publishes only under the owner's per-figure, in-session yes. Reason: the repository owner sets that rule in CLAUDE.md (`docs/private-project-redaction.md:216-256`).
- G4. A row below the review-round rule whose transcripts have aged out stays below it. Reason: Claude Code's retention imposes it (`docs/pr-cost.md:88`).

**Mechanisms:**
- **M1.** One sibling command in one new module reuses the ledger, log, config, pricing, bucket, bootstrap and file-publish helpers, and changes no detector, pricing or ledger writer. anchors: root, row1, row2, row3, row4, row5, row11, row12, row13, row14, row15, row16, row17, row25, row26, row29, row36, row41, row46, row66, row68, row69, row84, row85, row86, row87, row94, row103, row108, row109, row110, row113, row114, row115, row122, row135, row161, row162, row163, row164, row165, row170, row193, row195, row196, row197, row203, row204, row207, row210, row216, row217, row218, row219, row220, row221, row226, row227, row228, row233
  - Over-powered check. Two lighter primitives fail. `review-cost-by-size --all-accounts` has no arm, interval or readout, and leaves the comparison to the engineer (row 31). routing-guard's compute needs a hand-written note and per-branch captures, and stays untouched (row 26).
- **M2.** Each PR's arm from its own account's config-keys log at its merge, pooled across machines, with a PR lacking an `on` or `off` logged label dropped and counted. anchors: root, row4, row6, row7, row8, row9, row38, row39, row56, row57, row72, row73, row84, row155
  - Over-powered check on the log read. Two lighter primitives fail. Each account's current routing key labels every past PR with today's state. One arm per machine gives every PR on a machine one arm whatever its log shows, against the engineer's per-PR choice (row 56).
- **M3.** Machines pool through each run's file, which any route may land on the pooling Mac and which a remote session sends as a session attachment after a sentinel send checks that the result carries no file content, moved to the pooling Mac by the engineer and then deleted from the chat: one file per machine, each row the ledger's own row format after one logged label, with three content checks on each `--pool` file. anchors: row1, row2, row15, row24, row28, row30, row31, row40, row52, row53, row58, row60, row63, row69, row70, row75, row76, row77, row80, row95, row98, row99, row100, row101, row116, row117, row118, row119, row120, row121, row125, row126, row128, row129, row130, row139, row140, row141, row144, row156, row188, row208, row212, row222, row223, row224, row225, row229, row230, row231, row232
  - Over-powered check. Three lighter primitives fail, even with no bucket keyed on machine. A `pr-cost-export` file carries no logged label and no shared PR key (row 28). Raw ledger and log files, copied per account, move the opt-in check into the engineer's hands (row 31). Per-arm, per-bucket totals from each machine cannot be ordered by merge, resampled by PR or checked for a PR on two machines.
- **M4.** Rounds and re-priced cost, adjusted against the off arm within size buckets shared by every machine, read at three looks fixed by per-arm counts of eligible PRs. At the latest closed look, buckets below the floor drop, each measure gets one bootstrap interval at that look's level and reads four ways, and the study stops at the first look's counting run whose rounds readout is definite, or at the final look's. anchors: row10, row11, row12, row13, row18, row22, row27, row33, row34, row35, row37, row40, row42, row44, row50, row51, row55, row58, row61, row62, row63, row65, row69, row71, row74, row78, row79, row81, row82, row83, row85, row88, row89, row92, row93, row96, row97, row102, row104, row105, row106, row108, row109, row110, row111, row112, row121, row123, row124, row125, row126, row127, row131, row132, row133, row134, row136, row137, row138, row142, row143, row144, row145, row146, row147, row148, row157, row158, row166, row167, row168, row169, row171, row172, row173, row174, row175, row176, row177, row178, row179, row180, row181, row182, row183, row184, row185, row186, row189, row190, row192, row194, row198, row199, row200, row201, row202, row205, row206, row209, row211, row213, row214
  - Over-powered check on the looks. Two lighter primitives fail. One look at the final count cannot stop early, against the three looks the engineer picked (row 171). Reading whatever run comes next, with no looks fixed in advance, raises a wrong readout's chance above 5% (row 173).
- **M5.** Stdout carries the look read and its readouts alone, only after the run file is published, every computed figure goes to that private file, and no public artifact quotes the line. anchors: row14, row19, row31, row47, row86, row113, row114, row167, row168, row187, row216, row219, row220
- **M6.** The record's dated paragraph is the rule's one home, and the docs say only how to run, export, pool and read the output. anchors: row19, row32, row45, row67, row69, row74, row77, row81, row82, row90, row91, row95, row96, row98, row99, row100, row102, row110, row111, row116, row117, row118, row119, row121, row128, row129, row130, row131, row132, row133, row139, row140, row141, row143, row156, row165, row166, row172, row173, row177, row179, row183, row187, row188, row189, row190, row211, row212, row218, row221, row222, row224, row228, row229, row231, row232

**Rows:**
1. `select_ledger_prs` keeps a PR with exactly one cell row across every group passed, a current rule, a join above `low` and priceable rounds, and counts each exclusion by reason. It returns each kept PR's lines and its pre-merge rounds by skill. [verified: ledger_rounds.py:15-23, :82-136]
2. `_current_rows_for_repo` collapses each group it is given by host, repository, PR number and `machine`, keeping the input row dicts, so a one-row group passes its row through unchanged. [verified: ledger_rounds.py:96-104; pr_cost_ledger.py:585-598]
3. `_read_account_ledger_rows(account_root, ordinal, subcommand)` reads one account's ledger, returns no rows for a missing file, and exits 1 with fixed messages. [verified: ledger_rounds.py:139-162]
4. `_read_session_config_keys_log(path, wanted_session_ids)` keeps a row only when its session id is `in wanted_session_ids`, after file-type, owner and line-size checks, and reports an absent or unusable log. [verified: routing_guard.py:782-826]
5. `_config.config_enabled(key, config_dir_override)` returns True, False or None, raises `KeyError` or a subtype on a schema fault, and can print the config file's path to stderr while it runs. [verified: _config.py:123-148, :431-441; routing_guard.py:565-572]
6. A log row's `keys` holds every schema key at that event. `false` is off, `unreadable` is unknown, any other value is on, and an absent key has no state. A flip shows only from the next event. [verified: docs/session-config-keys-log.md:15, :21-26, :48-51]
7. The routing key and the three pilot keys are per config dir and default to `false`. [verified: claude/.claude/hooks/config-keys.psv:99, :102, :103, :104]
8. The round-2 consult pilot is retired and no skill reads the architect fix-plan pilot's key, so neither changes how a `/code-review` round runs today. The disposition-challenge pilot has `plan-architect` challenge the `/code-review` orchestrator's dispositions, and `code-review/SKILL.md` reads its key. [verified: config-keys.psv:99, :102, :104; docs/design-decisions/architect-authored-fix-plan-pilot.md:5; docs/design-decisions/architect-disposition-challenge-pilot.md:1; a grep of claude-skills/skills/code-review/SKILL.md for the key]
9. routing-guard's sample skips a branch worked under a different pilot state. [verified: docs/design-decisions/review-orchestrator-routing-gate.md:80]
10. One `review-orchestrator` dispatch is one `code-review` round, and round detection opens a round on that spawn. [verified: claude-skills/skills/subagent-delegation/SKILL.md:196; .claude/plans/hook-denied-call-opens-no-round.md:37]
11. A `model_breakdown` leaf holds `tokens` and `usd_micros`. `_reprice_token_splits` prices a `{model: {variant: {class: int}}}` object or returns None. As-recorded dollars compare only across matching rate stamps. [verified: pr_cost_ledger.py:196-223; pricing.py:769-779; docs/pr-cost.md:59, :324]
12. `review-cost-by-size` buckets PRs at 0, 150, 400 and 800 changed lines through `_size_bucket_bounds()`. [verified: review_cost_by_size.py:21-22, :119-121]
13. `_resample_percentile(sorted_values, level)` returns percentile bounds by index. [verified: review_rounds.py:923-932]
14. Superseded by rows 218 and 219, under which the study calls neither function: `_refuse_unusable_out_path` refuses an existing path, a missing directory and a path inside a git work tree, and `_publish_new_owner_file` never overwrites. [verified: ledger_common.py:263-336; owner-only mode from the Step 3 exploration]
15. `_format_pr_cost_ledger_row` is the exact inverse of `_parse_pr_cost_ledger_row_cells(cells, line_no)`. [verified: pr_cost_ledger.py:394, :530-540]
16. `resolve_scan_roots` returns the active account's projects dir plus every declared one, or the top-level `--config-dir`'s alone. [verified: scope.py:510-550]
17. `_origin_identity_at(directory)` returns the case-folded host and owner/name of the origin of the repository holding an absolute directory, or None, printing nothing and making no gh call. `routing_guard._CHECKOUT_ROOT` is the resolved root of the checkout holding the module's own file. [verified: gh_cli.py:157-197; routing_guard.py:75]
18. The record chose a 95% level and 10,000 replicates for routing-guard's interval, and names no seed. Seed 0 is routing-guard's code choice (row 112). [verified: docs/design-decisions/review-orchestrator-routing-gate.md:76; routing_guard.py:63-71]
19. A figure computed from a multi-account read, or by a command that is not a single-account publication instrument, publishes only after the owner's in-session yes to that figure, its command and its artifact, cited beside the figure with what was proposed and the time of the yes. A second artifact is a fresh ask, and a recalled yes from another session does not count. [verified: docs/private-project-redaction.md:98-127, :216-256]
20. Superseded by row 171: `_MIN_PRS_PER_ARM` was the count this row's quote names, at the recipe's 90% power. Its citation in this plan: the engineer's yes to that count, for this plan as the artifact, given at 2026-12-04T20:52Z. The count was sized under the Per-arm minimum recipe above with two departures (row 55). A machine whose per-PR labels had not been collected had its PRs that held no logged label counted in the on arm instead of dropped. The `pilot` label then read the two older pilot keys rather than the disposition-challenge pilot key. [engineer-verified: "250 (90% power)"]
21. Superseded by rows 167 and 168: PASS needs the rounds ratio at or below 1.25. [engineer-verified: "1.25x (Recommended)"]
22. The whole-PR cost margin is 1.10. Row 174 sets how cost reads against it, replacing this plan's earlier rule that cost fails the study when the cost ratio's lower bound is above it. [unverified: the margin is carried from the PR 1 planning session's label "1.10x (Recommended)", and the earlier rule was this plan's]
23. Superseded by row 171: the per-arm minimum is one fixed count stated in this plan. [engineer-verified: "Fixed number in the plan (Recommended)"]
24. Only opted-in accounts pool. [engineer-verified: "Pool opted-in accounts only (Recommended)"]
25. The engineer accepted the study shape the session described. [engineer-verified: "Yes, as described (Recommended)"]
26. That shape has eight parts. It is one tested command, a sibling of `routing-guard`, which stays untouched. It applies the exclusions. It computes size-adjusted means and one interval for review rounds and whole-PR cost. It prints PASS, FAIL or INCONCLUSIVE, with figures only in a private file. PRs before PR 1 and after it both count. PASS rests on rounds only. Cost can only fail the study and is always reported. Escapes are reported only. Its arm from each account's config-keys log holds per PR under row 56, and so does its count from each account's log start, because a PR merged before its account's first log row has no arm. Rows 167, 168 and 174 replace its three verdicts and its cost rule. Row 196 keeps one edit to routing-guard, a notice parameter that leaves its behavior unchanged. [unverified: the session's option description, accepted under row 25's label]
27. The session sizes the count privately from every machine's ledgers, prints only the count, and brings it to the engineer for an explicit yes before it is written into this plan, the routing-gate record paragraph or the `routing_study.py` constant. [unverified: the session's option description, accepted under row 37's label, with row 58 widening its "on this machine" to every machine]
28. `pr-cost-export` rows tokenize host, repo, PR, branch and machine, truncate timestamps to a date, and carry no routing state. [verified: docs/pr-cost.md:412, :422-428; pr_cost_export.py:140-264]
29. The design stays one command and one module, with no new mode and no schema change. Its tests take two files split at the `_command` seam, with a helpers file both share (row 195). [unverified: carried from a handoff, "way too complicated and over-engineered"]
30. Every machine runs the same command, and a pooled run refuses another study revision. [unverified: carried from a handoff, "same script, same heuristic, no exceptions"]
31. A session runs each machine's one command on that machine, through a session the engineer connects there, and the copy between machines is the only manual step. [unverified: carried from a handoff, "you gotta minimize what I run manually though. please script as much as possible." and "let me know if you need to connect with another machine to run those scripts"]
32. The plan names no date other than the time of each of the engineer's yeses in rows 20, 64, 180 and 200, and the sample closes on PR counts. [unverified: carried from a handoff, "don't put any dates, please, in the plan, because it's based on number of PRs, not time"; the one exception is row 50's]
33. A round's fields hold no args, and the shipped analyses never extract them, so the ledger holds no escape signal. [verified: docs/pr-cost.md:91-99; docs/design-decisions/review-orchestrator-routing-gate.md:86]
34. The rounds measure counts `code-review` and `ready-for-review` rounds, because a routed round that misses findings shows up as more ready-for-review rounds, and leaves out `plan-review` rounds, which run before the code exists. [unverified: the architect's reading; the PR 1 planning session's label "ready-for-review rounds (Recommended)" answered a question this plan could not read]
35. `review-cost-by-size` reports only PRs with a `code-review` round before merge. [verified: review_cost_by_size.py:300]
36. The study changes neither round detection nor pricing and writes no ledger row, so `REVIEW_ROUND_RULE` stays. This answers the PR 1 plan's question for this PR. [verified: .claude/plans/hook-denied-call-opens-no-round.md:473; Critical files below edit no detector, pricing or ledger-writing file, and restore `ledger_common.py` to the merge-base (row 218)]
37. The per-arm minimum is sized from the ledgers. [engineer-verified: "Size it from ledgers (Recommended)"]
38. A PR's logged routing state is the latest log row of any session at or before its merge, and it sets the PR's arm as the nearest observable to the state its rounds ran under. A PR whose rounds ran across a routing change takes the state at merge, and a change made mid-session shows only from that account's next session start. A PR that takes the wrong arm this way moves each arm's mean toward the other's, which pulls both ratios toward 1: it favors PASS and can hide a cost FAIL. [unverified: the architect's reading; the log doc defines state per session and its lag (docs/session-config-keys-log.md:36-51), and merge time is the only field a ledger row shares with the log (G1); the direction is the analytics reviewer's reading, not measured]
39. The engineer judged per-account flipping overly complicated. [engineer-verified: "Why are we flipping per account. Thats overly complicated"]
40. Rows recorded under the repository's name before its move are keyed to that name. `review-cost-by-size` matches rows by the exact current name, so it does not read them. [verified: CHANGELOG.md:81; .claude/plans/hook-denied-call-opens-no-round.md:469; ledger_rounds.py:103]
41. `routing_guard.py` is over the line limit with a ceiling that must equal its line count. [verified: Step 3 exploration of code-file-size-exceptions.toml]
42. GH-1312 changes neither measure, because a round count and a row's cost do not depend on when a round window closes. [unverified: GH-1312 not read; the record says it closes an inline round early (docs/design-decisions/review-orchestrator-routing-gate.md:82)]
43. Superseded by row 173: re-testing growing data at every run raises the false-PASS rate above the interval's level, so only the counting run's verdict counts. [unverified: a standard property of repeated significance tests, not measured here]
44. The study does not surface why a row stayed below the rule, and empty-cell rows that only `--force` would re-record stay out. [unverified: the session's defaults, not engineer decisions]
45. The record takes one paragraph, its lines 78 and 80 stay unedited, and any other edit to it needs the engineer. [unverified: the dispatching session's relay and the PR 1 plan (.claude/plans/hook-denied-call-opens-no-round.md:470-471)]
46. Four sites duplicate the `config_enabled` opt-in ladder, which tells schema faults apart. One of them, `routing_guard._read_opt_in`, reads `pr_cost_recording` alone and returns one outcome per fault. The study turns every fault outcome into one exit 2. [verified: routing_guard.py:323-331, :550-562; _config.py:431-441; the other three from the Step 3 exploration]
47. routing-guard exits 0 on PASSED, 1 on FAILED, 3 on NOT RUN, 2 on a refusal and 4 on an I/O or unexpected error. [verified: routing_guard.py:1916-1919, :2005-2009, :2033-2038]
48. Superseded by row 56: each machine is one arm for the whole study. [engineer-verified: "Arm per machine (Recommended)"]
49. Superseded by rows 56 and 57: that arm assignment. Each machine is one arm, routed or control, for the whole study. Every PR recorded on it counts in that arm. The config-keys log only reports how many PRs ran with the key in the other state, and never moves or drops a PR. The command reads the arm from the machine's current routing key. The per-account flip timeline and the skip after a change go. [unverified: the session's option description, accepted under row 48's label]
50. This plan cites the engineer's yes to the per-arm count with the time of that yes. [engineer-verified: "Cite with time (Recommended)"]
51. That citation: the plan states the count and cites the engineer's yes with its timestamp, and that timestamp is the plan's only date. [unverified: the session's option description, accepted under row 50's label]
52. The engineer moves each machine's `--out` file to the pooling machine with AirDrop through their phone. [engineer-verified: "I’m going to use airdrop with my phone"]
53. A hand copy can arrive at another mode and folder than the `--out` file it copies, and keeps its bytes when shared as a file rather than opened in an app. [unverified: not tested on any machine; a change that breaks the format meets a Pooling refusal and exits 2, while a copy cut at a line boundary or a cell changed to another valid value pools unrefused]
54. Row 64's superseded yes answered the session's question whether this plan may state row 64's count as the per-arm minimum, cited with the yes and its time, and the question said the record paragraph and the module constant each get a separate ask. [unverified: the session's question wording, answered under row 64's label]
55. Row 20's count comes from one private run of the Per-arm minimum recipe above over every machine's opted-in ledgers, each PR's arm taken from its own account's config-keys log and each arm pooled across machines. The run departed from the recipe as it now stands in two ways. Where a machine's per-PR labels had not been collected, it counted that machine's PRs in the on arm, so any `none` PR there counted as on rather than dropping. Its `pilot` label read the round-2 and fix-plan pilot keys. Neither was on in any account's log (row 72), so it dropped no PR as `pilot`. The recipe now drops a PR whose disposition-challenge pilot key reads on. [unverified: the dispatching session's account of the run; the second departure is the architect's inference from this plan's `pilot` rule when the count was sized; this plan states no figure from it]
56. Each PR's arm comes from its own account's config-keys log, with PRs from every machine pooled, rather than one arm per machine. [engineer-verified: "Per PR, pooled (Recommended)"]
57. That grouping has five parts. Each PR's group comes from the routing key at its review time in the config-keys log, pooled across machines. The engineer toggles routing on any machine whenever they like. There is no per-account schedule and no skip buffer. Machine differences cancel if each machine spends time in both states. The architect re-sizes the count on this design. [unverified: the session's option description, accepted under row 56's label]
58. The study, and the sizing of its per-arm count, cover PRs from all three of the engineer's machines. [engineer-verified: "I thought we were looking PRs from all three of my machines"]
59. Superseded by row 63: rounds per PR can differ between machines, so routing changes made whenever the engineer likes can leave the two arms with different machine mixes and move a ratio that pools machines. [unverified: a design premise; this plan states no per-machine figure beyond row 64's quote (rows 205, 206)]
60. A ledger row's `machine` value is generated once per config directory. Two config directories share one only when the operator copies or syncs the identity file. A legacy row carries a hand-chosen value. A capture is one `(host, repo, pr_number, machine, captured_at)` row, and `captured_at` is when that row was written. A corpus passed twice therefore repeats its captures in two sources. Two machines that share a `machine` value write their own captures, which repeat only if both record one PR at the same `captured_at`. [verified: docs/pr-cost.md:17, :253, :261, :462, :542; pr_cost_ledger.py:28-30]
61. The comparison assumes rounds per PR do not drift over the study's span beyond what size explains, because routing changes when the engineer likes rather than on a schedule that would balance time between the arms. The span can reach back to each log's start, because the off arm can fill from PRs merged long before the on arm's (row 74). [unverified: a design premise, not tested]
62. The recipe treats each arm's log mean as normal with variance CV²/n, each arm with its own CV. It assumes arms of equal size and a true ratio of 1, and targets row 20's 90% power. That power is approximate, in no known direction. Leaving size out of each arm's spread overstates the on arm's, because the bootstrap resamples within size buckets. Weighting the off arm by the on arm's bucket counts can need more off-arm PRs than the pooled spread implies as the arms' size mixes diverge. [unverified: a delta-method approximation, not checked against the bootstrap; the weighting effect is the analytics reviewer's derivation]
63. The machines count as equivalent for the study, as if all work ran on one machine, so the study pools them with no machine adjustment. [engineer-verified: "You’re overthinking this. It’s possible I use machines differently, but I think it’s safe to say they are equivalent for the study. I might as well be running all my work on one giant machine."]
64. Superseded by row 20: the yes quoted here, given at 2026-12-04T08:14Z, let this plan state the count it names as `_MIN_PRS_PER_ARM`, and that count is withdrawn, because the engineer then asked that the study cover PRs from all three machines (row 58). [engineer-verified: "Yes, 200 in the plan"]
65. Row 20's yes answered the session's question which per-group minimum the plan should state. The question pinned it from the per-PR data, with each group's spread against its own average, pooled across all three machines, at a 1.25x margin. The option's description was the session's own. It gave a 1-in-10 chance of a permanent "can't tell" if routing makes no difference. It also gave how many PRs each arm still needs, a figure this plan does not state. [unverified: the session's question wording and option description, answered under row 20's label]
66. The `Ask:` line's two quotes carried from a handoff still state the engineer's goal for this PR. [engineer-verified: "Yes, both still hold"]
67. The `docs/pr-cost.md` edit stays in this plan's scope. [engineer-verified: "Keep it"]
68. This plan goes ahead at its `Projected diff:` without a split. [engineer-verified: "Proceed anyway"]
69. The plan takes the architect's four proposed cuts: fewer `--pool` checks, a simpler sample close, no opt-out notice, and leaner docs and tests. [engineer-verified: "Fewer pool checks, Simpler sample close, Drop opt-out notice, Lean docs + tests, I agree with all cuts."]
70. `_parse_pr_cost_ledger_row_cells` raises `_PrCostLedgerParseError`, a plain `Exception` subclass, on every malformed cell. Its two JSON cells reach that raise through `_load_json_cell` and validators that return a rule rather than raise. A strict UTF-8 decode raises `UnicodeDecodeError`. One handler over those two types, plus the label comparison, therefore gives one refusal. [verified: pr_cost_ledger.py:130, :196-223, :236-261, :350-383, :394-457]
71. Dropping buckets below the floor after a look's close can leave an arm with fewer comparable PRs than that look's count, and so less power than the recipe sized for. `--out` counts the dropped PRs. [unverified: a consequence of closing on eligible PRs, not measured on the ledgers]
72. `architect_disposition_challenge_pilot` was on in some config-keys log rows, and `round_consult_round2_pilot` and `architect_fix_plan_pilot` were on in none, across every machine's accounts. [unverified: a check of every machine's log with `routing_guard._key_state_in_round_row`, relayed from earlier sessions]
73. An absent or `unreadable` pilot key value is an unknown state, not on. [unverified: a correction the engineer approved in another session, relayed]
74. The engineer accepted that the verdict can compare earlier PRs against later ones. [unverified: carried from a handoff, "I accept before and after."]
75. The pooled run runs on a Mac, and each other machine's file reaches it from the engineer's phone. [engineer-verified: "Pool on a Mac. Each machine that uses airdrop exports the file which I can airdrop from my iOS phone using remote control"]
76. The Linux machine's session exports its file as an attachment in the Claude Code app's remote-control chat, and the engineer AirDrops it from their phone to the pooling Mac. [engineer-verified: "exports the file or files which show up as artifacts in the remote control chat interface in the Claude code app which I can then use my phone to airdrop to the Mac"]
77. A session sends each other machine's `--out` file to the engineer with `SendUserFile`, without reading it. That departs from `docs/pr-cost.md` § "Combining exports" in two ways. The session starts the copy, where that section says "the owner copies each input in by hand". A copy stays in the provider's file store and in the remote-control chat until it is deleted, where that section keeps each copy "outside any git working tree and any cloud-sync folder" in "an owner-only directory". The file also holds raw ledger rows, not the tokenized export that section governs. The route keeps that section's other handling. [unverified: the engineer kept the route and its exception (row 95) and accepted a stored copy with a delete step (row 98); the tool's behavior is rows 100 and 101]
78. Row 64's quote and the time of its yes stay as they are. [unverified: carried from a handoff, the engineer's selected label "Keep as is"]
79. Row 20's citation names how the sizing run departed from the recipe, rather than the count being re-sized. [unverified: carried from a handoff, the engineer's selected label "Name the departure (Recommended)"]
80. No ledger row was copied from one machine's ledger into another's, so no two machines' sources share a capture. [unverified: not checked on any machine; a copied ledger, as from setting one machine up from another's home directory, makes every pooled run refuse with `duplicate corpus` rather than misread, and the first pooled progress check shows it]
81. A size bucket needs a floor of PRs per arm because, on right-skewed measures, the percentile bootstrap's interval covers the true ratio less often than its 95% level when a bucket holds few PRs of an arm. The shortfall falls mostly on a lower bound set above the true ratio, toward a false FAIL, and cost is more exposed than rounds. The resample's (n−1)/n variance bias holds but is not the risk that sets the floor. The floor matters mostly for the off arm, whose bucket means take the on arm's weights. It applies to both arms because a both-arm rule is as simple as an off-arm-only one. [unverified: an adversarial review's synthetic simulation, not run on the ledgers: lognormal measures, two buckets, a true ratio of 1, a thin off-arm bucket carrying 40% of the on arm's weight, 400 trials. Coverage was 78–81% at 5 PRs, 83–86% at 10, 92–93% at 20, about 90% at 30 (within noise of 20) and 93–95% at 60. At 10 the lower bound sat above the true ratio 12–16% of the time, against a nominal 2.5%.]
82. The per-arm count is sized on the rounds spread alone, so the cost FAIL rule's power is not sized, and a PASS says nothing about cost staying within 1.10. [unverified: the analytics reviewer's delta-method reading, not checked on the ledgers]
83. `model_breakdown` covers priced turns only. A `{}` cell means recorded with no priced turns. A nonzero `unpriced_turns` means the dollar columns understate the row's cost, by turns whose model is never recorded. [verified: docs/pr-cost.md:23, :61-62]
84. `_key_state_in_round_row(key, round_row)` returns an on or off state for a key's value in the row, and no state with a cause for an absent or `unreadable` value or a `_RoundRow` holding no row. [verified: routing_guard.py:118-119, :867-905]
85. `_size_bucket_bounds()` returns each bucket's lower and upper edge. `_size_bucket_index(lines)` returns the bucket whose lower edge is at or below the count and whose upper edge is above it or open, or None for a negative count. Both `review-cost-by-size` and the study call it. [verified: review_cost_by_size.py:119-129, :161; routing_study.py:385, :550]
86. Superseded by row 219 as to its second clause, because the study no longer calls `_publish_new_owner_file`: `_read_account_ledger_rows` exits 1 on an unreadable or malformed ledger, and `_publish_new_owner_file` exits 2 on every failure, including a `WRITE_FAILED` outcome from `_publish_new_file`. [verified: ledger_rounds.py:152-162; ledger_common.py:297-333 at the merge-base]
87. The CLI refuses a top-level `--config-dir` only for subcommands in `scope._SUBCOMMANDS_REFUSING_TOP_LEVEL_CONFIG_DIR`, and a non-empty `PR_COST_LEDGER_PATH` replaces every account's ledger path. [verified: cli.py:185; scope.py:784; pr_cost_ledger.py:143-159]
88. `_MIN_PRS_PER_BUCKET_AND_ARM` is 20. [engineer-verified: "20 (Recommended)"]
89. On this repository's PR size mix the floor probably never drops a bucket. [unverified: the adversarial review's pooled proxy from `git log --shortstat` over origin/main's first-parent commits, which puts about 45 PRs in the thinnest expected bucket at row 20's count per arm; not split by arm]
90. The record paragraph says, in one sentence, that when the floor drops a size bucket the printed verdict covers only the kept buckets. [engineer-verified: "Add the sentence (Recommended)"]
91. That sentence also says that whoever reads the counting run checks the dropped-bucket count in `--out`, and the change needs no code. [unverified: the session's option description, accepted under row 90's label]
92. Row 20's yes also covers the arms' rounds spread a reader can back out from the count and the recipe's constants. [engineer-verified: "Yes, it covers it (Recommended)"]
93. Row 20's citation names the sizing run's second departure, its `pilot` label reading the round-2 and fix-plan pilot keys, rather than the count being re-sized. [engineer-verified: "Name the departure (Recommended)"]
94. This plan stays one PR at its `Projected diff:` of about 950 changed lines, which has grown since row 68's yes. [engineer-verified: "Still one PR (Recommended)"]
95. The chat-attachment export route and its named exception to `docs/pr-cost.md` § "Combining exports" stay in this plan's scope. [engineer-verified: "Keep it (Recommended)"]
96. The engineer still accepts that the verdict can compare earlier PRs against later ones (row 74). [engineer-verified: "Yes, still holds (Recommended)"]
97. Row 64's quote and the time of its yes stay as they are (row 78). [engineer-verified: "Yes, keep as is (Recommended)"]
98. A stored copy of a `--out` file, in the provider's file store and the remote-control chat, is acceptable with a delete step. [engineer-verified: "Yes, with a delete step (Recommended)"]
99. The docs name the stored copy and have the engineer delete the attachment once it lands on the pooling Mac. They also say to share it from the phone straight to AirDrop rather than saving it to Files. They say to send only from a session joined to no shared claude.ai project. [unverified: the session's option description, accepted under row 98's label]
100. In Claude Code 2.1.336, `SendUserFile` uploads the file and names the upload by `file_uuid`. Its permission text says it "reads file contents". Its `display: "attach"` option only keeps a BMP, TIFF, HEIC, HEIF or AVIF picture in that format. A session joined to a claude.ai project places the file "in the project's shared folder (visible in its Library)". [verified: strings in the installed Claude Code 2.1.336 binary under `~/.local/share/claude/versions/`, minified code rather than a documented contract]
101. The send's tool result carries only the path, the `file_uuid`, the project path and error fields, so the file's rows never reach the session's context. [unverified: the security review's trace of Claude Code 2.1.336, not read here; Verification step 4 rehearses one send]
102. The record sentence of row 90 also points the counting run's reader at the on arm's comparable count against its eligible count. The `size bucket below the floor` count adds both arms' PRs, so it cannot show how much of the on arm a verdict after a drop covers. [unverified: the analytics reviewer's reading, not checked on the ledgers]
103. This plan stays one PR at its `Projected diff:` of about 1,100 changed lines, which has grown since row 94's yes. [engineer-verified: "Still one PR (Recommended)"]
104. The per-arm count is re-sized under the current recipe. [engineer-verified: "Re-size on the new rules"]
105. That re-size reruns the sizing with the current rules on all machines and brings the engineer a new count to approve. [unverified: the session's option description, accepted under row 104's label]
106. The private sizing script behind row 20's count departed from the current recipe in two ways beyond those rows 55 and 93 name. It kept PRs whose `unpriced_turns` is not 0, which the recipe drops. On a tie at one `logged_at`, it took the first log row, where the Arm rule takes the last. It did exclude an empty cell, a `{}` cell and an unpriceable group, and it tested the pre-merge `code-review` list for truth. The session's question said neither departure changes the verdict's validity, because the count only sets how much evidence the study waits for. [unverified: the dispatching session's account of the script and its question; this plan states no figure from it]
107. Superseded by rows 171 and 176: until the engineer's yes to the re-sized count lands in this plan as a new ledger row, row 20's count stands for this plan alone, and no other artifact takes it from this plan. That row then supersedes row 20, and the departures rows 55, 93 and 106 name stop describing the count in force. [unverified: the dispatching session's instruction for how this plan treats row 20 until the re-size]
108. A nonzero `invalid_usage_records` means a row's token and dollar columns leave those turns out entirely, and `model_breakdown`'s leaf tokens sum to those columns. A row whose `review_rounds` cell is not empty was written after `invalid_usage_records` existed, so its value is measured rather than a legacy `0`. [verified: docs/pr-cost.md:34, :43, :63, :199]
109. `_price_rounds_before_merge` keeps each skill's key with an empty list when every one of that skill's rounds falls after the merge, so a key test admits a PR with no pre-merge `code-review` round. `review-cost-by-size` tests the skill's pre-merge list for truth instead. [verified: ledger_rounds.py:62-79; review_cost_by_size.py:300]
110. `select_ledger_prs` keeps a PR whose one cell row sits beside rows with no cell, and takes both measures from that cell row alone. A row's rounds come from one machine's transcripts. [verified: ledger_rounds.py:120-135; docs/pr-cost.md:102]
111. Cost per PR can drift over the study's span as rounds can, through model mix or tokens per turn, and re-pricing at one rate table removes rate changes only. When the on arm's PRs are on average later than the off arm's, a per-PR trend moves each ratio its own way: a rising trend toward FAIL, a falling trend toward PASS and away from a cost FAIL. [unverified: the analytics reviewer's derivation, not measured on the ledgers]
112. The record sets routing-guard's 95% level and 10,000 replicates and names no seed. Seed 0 is routing-guard's code choice. [verified: docs/design-decisions/review-orchestrator-routing-gate.md:76; routing_guard.py:66-71]
113. `cli.main()` refuses a top-level `--config-dir` with exit 2 for every member of `scope._SUBCOMMANDS_REFUSING_TOP_LEVEL_CONFIG_DIR`, before the handler runs. A shared test runs each member with only that flag, and an exact-set test pins the members that register no `--config-dir` of their own. [verified: cli.py:185-205; scope.py:775-789; test_transcript_cli.py:98-136, :156-193]
114. `pr-cost-export` refuses a missing `--out` in its handler rather than through argparse. [verified: pr_cost_export.py:299, :374]
115. `_config.schema()` reads `_SCHEMA_FILE` at each call and prints that path to stderr when the file cannot be read. `_opt_in_faults()` feeds a stub that prints nothing, and its first entry is the not-opted-in outcome. [verified: _config.py:58-83; _routing_guard_helpers.py:205-232]
116. Row 101's no-read property rests on one version's minified code, and every real send runs later, on whatever version its machine then has. A version whose result previews a text file would put that file's rows into the sending session's context at its first real send. [unverified: the security and backend reviewers' reading; no other version was read]
117. In Claude Code 2.1.336, an upload goes to a project's Library whenever the session is bound to a claude.ai project, shared or not, and the binding can change during a session. The result also has outcomes beyond delivery to the user: not uploaded, delivered only to the desktop app, reached one viewer, and an upload error. [unverified: the security review's trace of the 2.1.336 binary, not read here]
118. Whether the remote-control chat can delete one attachment, and how long the provider keeps a copy after a delete, are not confirmed. [unverified: the security review could not inspect the app, and no provider policy was read]
119. On macOS, `mv -n` skips an existing target and exits 0. [unverified: the security review's reading of the BSD source lineage, not run on macOS]
120. A transcript holds a command's output only in its tool result, while the command line holds every value the session types into it, a `file_uuid` included. So only a token a command printed can show that a tool result reached the file. [unverified: the architect's reading of how a transcript records tool calls, not checked against a transcript file]
121. A `--pool` file kept from an earlier sitting lacks every PR its machine recorded since, so a pooled run over it closes on a different cut for each machine, and the counting-run rule would freeze that verdict. [unverified: the backend reviewer's reading]
122. This plan stays one PR at its `Projected diff:` of about 1,250 changed lines (1,050 to 1,550), which has grown since row 103's yes. [engineer-verified: "Still one PR (Recommended)"]
123. The per-arm re-size runs before this plan is approved, so its count enters this plan as an ordinary review answer rather than as an edit to an approved plan. [engineer-verified: "Before approval (Recommended)"]
124. Plan review round 4 runs first, so the recipe stops changing. The re-size then runs on all three machines, and the session brings its count for approval before this plan is approved. [unverified: the session's option description, accepted under row 123's label]
125. Each machine's re-size sizing files reach the pooling machine the same way as an `--out` file, under the same controls. [engineer-verified: "Same route, same controls (Recommended)"]
126. That route filters the sizing files to this repository first, then sends each through the chat attachment with a sentinel check before the send and the result check, shares it straight to AirDrop, and deletes the attachment once it lands. [unverified: the session's option description, accepted under row 125's label]
127. `select_ledger_prs` tests for more than one row with a `review_rounds` cell before join confidence, rule and pricing, and the study's own exclusions apply after it. A PR with a cell row on two machines therefore drops as multi-row whatever other exclusion its rows meet, and a row an exclusion drops on its own machine is still a second cell row for the study. [verified: ledger_rounds.py:84-92, :120-125]
128. The upload and the remote-control chat sit under the sending session's claude.ai login. A login an organization administers would put every declared account's rows for this repository under that organization's retention and admin access, which the engineer's delete may not reach. [unverified: the security review's reading; what an organization's admins can see of a remote-control attachment, and whether remote control can drive a session under another login, are not confirmed]
129. A Bash step a subagent runs records its output in that subagent's transcript file, not the main session's. A control token printed there shows nothing about the file that holds the send, and the sentinel's absence there shows nothing either. [unverified: the test review's reading; no transcript file was checked here]
130. `grep -F -f` with a pattern file holding one empty line matches every line. GNU coreutils `base64` wraps at 76 columns, so a 64-hex sentinel's encoding takes two lines. A 32-hex sentinel with its newline is 33 bytes, which encode to 44 characters. [unverified: the security and test reviews' scratch runs under GNU grep 3.11 and GNU coreutils 9.4; BSD `base64`'s wrapping was not checked; the 44 is arithmetic]
131. The adjusted off-arm mean weights the off arm's bucket means by the on arm's PR count per bucket. That removes the gap between the arms' size mix across buckets but not a gap inside one bucket, which is widest in the top bucket, open above 800 changed lines. On-arm PRs larger than the off arm's inside a bucket push both ratios toward FAIL, and smaller ones toward PASS and away from a cost FAIL. Rows 61 and 111's no-drift assumption therefore holds only beyond what the size buckets explain. [unverified: the analytics review's derivation, not measured on the ledgers; the bucket edges are row 12's]
132. A capture made after some of a PR's sessions aged out undercounts its rounds, and no field marks that PR. Its cost falls short the same way, because a capture builds `model_breakdown` from the transcripts that survive. When such captures fall mostly in the off arm, as older PRs captured late do, both ratios move toward FAIL. A PR first recorded before the repository's move is one known source. Its current capture was recorded after the move under the current name, where the recorder found no earlier row, so the re-record contract's reproduction check never compared it with the first capture. [verified: the recorder looks the earlier row up under the current name, and the check returns false when there is none (pr_cost.py:478-481, :1048-1052, :1075-1082; docs/pr-cost.md:273-276); unverified: the analytics review's reading; the rounds undercount and its unmarked PR are docs/pr-cost.md:88 and :507, while the cost undercount and the direction were not checked here; whether any such capture is short, and each machine's retention, are not known]
133. The record sentence of row 90 points the counting run's reader at the on arm's comparable count against its sample count, the closed sample's count, not against the eligible count row 102 names. [unverified: the analytics review's round-3 reading, which the Text list follows]
134. Row 104's re-size replaces the choice rows 79 and 93 record, to name the sizing run's departures in row 20's citation rather than re-size the count. [unverified: the architect's reading of rows 79, 93 and 104; rows 79 and 93 still record the answers given]
135. Rows 94, 103 and 122 each record the label "Still one PR (Recommended)", which answers whether this plan stays one PR. Each row's `Projected diff:` figure, and that the figure had grown since the earlier yes, come from the session's side of the question, not from the label. [unverified: the analytics review's reading of the rows against their quotes; the questions were not read here]
136. The re-size runs before approval so that its count enters this plan as an ordinary review answer rather than as an edit to an approved plan. [unverified: a rationale row 123 states beyond its label "Before approval (Recommended)", which row 124's option description does not carry]
137. Row 20 names two departures of its sizing run from the recipe (row 55), and row 106 names two more, so that run departed in at least four ways from the recipe as it stood before this revision. Row 107 retires every departure once the re-sized count's row lands. [verified: this plan's rows 20, 55, 93, 106 and 107]
138. `docs/pr-cost.md` § "Combining exports" has every file its procedure writes open with a `DO-NOT-PUBLISH` provenance line, and sends the procedure's stdout and stderr to a file the session never reads, "so only a single pooled summary reaches the session". The data-file read hook's built-in rule covers a file by its `.tsv` extension wherever it sits. [verified: docs/pr-cost.md:536; docs/security-hardening.md:496-501]
139. `mkdir -p -m 700` on an existing folder keeps that folder's mode and exits 0. On the pooling Mac a copy arrives at whatever mode the machine gives it (row 53), and no step sets a sizing file's own mode, so the folder's mode is those files' only at-rest protection. [unverified: the security review's scratch probe under GNU coreutils, not run here; macOS not checked]
140. GNU grep exits 0 when it selects a line, 1 when it selects none and 2 on an error such as a missing pattern file, and without `-q` it exits 2 on an error even after it selects a line. A grep that errors before any match prints nothing on stdout, as no match does. In a Claude Code session's Bash tool, `grep` can be a shell function over Claude Code's embedded ugrep, which exited the same way in those runs but not in every run (row 156). [unverified: the test review's scratch runs under that ugrep function and GNU grep 3.11, and the security review's reading of GNU grep's EXIT STATUS man text, none run or read here; BSD grep not checked]
141. Dispatch 2 lands the docs after this plan's approval, and the re-size's sizing sends run before it. Until then One run's sentinel-check list is the check's only home, and the sizing sends run the check from it. [verified: this plan's Per-arm minimum order and Dispatch split]
142. The re-size's scratch script re-implements the Arm and Exclusions rules apart from the module, which does not exist when the re-size runs (row 123). The last sizing script departed from the recipe in four ways, each known only from the session's account of its own script, and the first departure hit one machine only (rows 55, 106, 137). [unverified: the test review's reading of rows 55, 106 and 137]
143. The bootstrap's 95% level holds only if the PRs in one arm-and-bucket group are independent draws. Related PRs, such as a plan split into several PRs or a fix after the PR it fixes, run alike. Each arm covers stretches of time, so a run of related PRs lands whole in one arm. The interval is then too narrow, and a PASS or FAIL comes more often than its level allows, in no fixed direction. [unverified: the analytics review's reading; nothing here measures its size]
144. Comparing current rows is enough for `duplicate corpus`. A superseded copy of a row never enters the selection. A still-current copy either shares a capture with its source, which the check refuses, or adds a second row, which cannot count the PR twice. A copy a re-record superseded is not a current row, so the sizing capture check settles row 80 for current rows only. [unverified: the analytics review's reading; `--out` writes current rows only (Output), and the collapse keeps the latest capture per PR and machine (row 2)]
145. When either arm has fewer than 30 PRs, the re-size's sizing brings that to the engineer instead of printing a count. [engineer-verified: "Add the 30-PR stop (Recommended)"]
146. That stop is one line in the sizing recipe. A run with enough PRs prints just the count as before. With too few, the engineer hears about it before approving a count built on a noisy spread. [unverified: the session's option description, accepted under row 145's label]
147. A spread estimated from few PRs is noisy. For roughly normal data the relative standard error of a variance from n draws is about √(2/(n−1)), about 47% at 10 and 26% at 30, and right-skewed round counts widen it. The count scales with CV_on² + CV_off², and it sets only power and how long the study waits, not any error rate of the verdict. The stop counts each arm's PRs left after the cross-machine drop, the PRs that arm's CV rests on. [unverified: the analytics review's reading and the session's question wording, not measured on the ledgers; counting after the drop is the architect's reading of row 145's question]
148. The re-size order's first step is the last plan-review round before the re-size and the revision answering it, not plan review round 4 as row 124's description names, because round 5's revision changed the recipe and a later round can too. Row 124 still records the description as given. [unverified: the backend review's reading of rows 123 and 124]
149. Superseded by row 163: the study does not ignore ledger rows recorded under the repository's former name. [engineer-verified: "WHY? It shouldn't ignore them!!!"]
150. Superseded by rows 163 and 165: row 149's quote answered the session's report that the study ignores ledger rows filed under the repository's former name. The engineer's message quoted that report back before their own words. The report's wording, its claim that a large share of the older recorded PRs sit under that name included, is the session's. [unverified: the dispatching session's relay; this plan states no count of those PRs]
151. Superseded by row 163: a ledger row's `repo` is the owner/name the recorder resolved when it captured the row. A repository renamed or transferred after some of its rows were recorded therefore holds rows under each name, and a PR recorded again after the move holds a row under each. The collapse keys on host, repository, PR number and `machine`, so two names of one PR on one machine stay two current rows, and `select_ledger_prs` drops a PR with two cell rows as multi-row. A PR keeps its number across the move, so origin's host, origin's repository and a PR number name one PR once the names are rewritten. [verified: pr_cost_ledger.py:563-566, :585-598; ledger_rounds.py:84-92, :103; unverified: that rows sit under both names, from the dispatching session's count on one machine, which this plan does not state; that the PRs under both names are re-records made after the move; that a PR keeps its number across a transfer, GitHub's behavior, not read here]
152. Superseded by row 163: GitHub serves a renamed or transferred repository's former URL as a redirect only until a repository is created at that name, so a lookup by a former name can stop resolving to this repository. [unverified: GitHub's transfer documentation as CHANGELOG.md:83 cites it; the documentation was not read here; the API's redirect for one former name today is row 154's run]
153. Superseded by row 163: `gh_cli._gh_call_with_backoff` sorts a failed call's stderr into auth, host mismatch, rate limit or network, with no not-found kind, and retries a network-kind failure up to 5 attempts or 15 minutes of backoff. A lookup of a name the token cannot see, or that no longer exists, therefore retries as a network fault, or at one attempt cannot be told from one. [verified: gh_cli.py:49-55, :84-92, :240-249, :296-347; unverified: gh's exact stderr for a 404, read here as matching none of the auth, host-mismatch or rate-limit patterns]
154. Superseded by row 163: each `--former-repo` value must be a former name of this repository, because a name that belongs to another repository on origin's host would pull that repository's rows into the study under origin's name, and into `review-cost-by-size`'s report the same way (row 159). The session's one confirmation before the re-size relies on `gh api` following GitHub's redirect for a former name and printing the current `full_name`. [verified: the session's run, from this checkout through its credential routing, of `gh api repos/<a former OWNER/NAME> --jq .full_name` printed this checkout's current origin owner/name, so `gh api` followed GitHub's rename redirect for that name at that run; unverified: that it still does when the re-size's lookup runs (row 152), so a failed lookup still stops the session for the engineer (Per-arm minimum)]
155. docs/session-config-keys-log.md's tie rule, "Among rows with equal `logged_at`, take the later line in the file", sits under § "State at a transcript record", which takes only the rows whose `session_id` equals the record's. Within one session the reader keeps file order, so the study's last-in-reader's-order rule agrees with it. Across sessions the reader groups rows by session in first-appearance order and keeps no line number, so its result cannot give the later file line. A file-order rule across sessions would differ from the study's only when two sessions' rows logged in one whole second disagree on a key the label reads. [verified: docs/session-config-keys-log.md:38-43; routing_guard.py:430-438, :820-821, :888; how often such a tie occurs is not measured]
156. In a Claude Code session's Bash tool on one Linux machine, `grep -rlq` through the ugrep shell function exited 0 with no match, where `/usr/bin/grep` found none. `command` runs the command found on `PATH` rather than a shell function of that name. [unverified: the dispatching session's observation; the function's other flag sets and macOS were not checked; `command`'s behavior is POSIX shell, not checked under zsh here]
157. The session ran the re-size's sizing runs, per machine and pooled, under the recipe as it stood before the revision that added the former-name rewrite. The engineer gave an answer to that count before a clarification, and this plan does not record it. That revision voided the count, because it changed the recipe after step 2 of the re-size order. Row 163 removes the rewrite with its recipe steps and synthetic cases. That returns the recipe to the form the run used, with the same scratch script text. The count therefore stands as the re-size's result, pending the synthetic check's rerun and the engineer's fresh yes (Per-arm minimum). This plan states neither the count nor the earlier answer. Row 20 stands under row 107 until the new count's row lands. [unverified: the dispatching session's account of the runs, the answer and the script text; the recipe as it stood before that revision was not read here]
158. The pooled sizing run of row 157 found no capture in two machines' files, over current rows under origin's repository. The study reads no other rows (row 163), so that answer settles row 80 for the rows `duplicate corpus` compares (row 144), once the synthetic check's shared-capture case passes on that run's script text. [unverified: the dispatching session's account of that run]
159. Superseded by row 163: this PR also fixes `review-cost-by-size`, which skips ledger rows recorded under the repository's former name in the same way. [engineer-verified: "Fix both in this PR (Recommended)"]
160. Superseded by rows 163 and 164: that fix moves the former-name rewrite into `ledger_rounds._current_rows_for_repo` as a former-names parameter, and gives `review-cost-by-size` the same `--former-repo` flag. [unverified: the shape the architect stated for that case with the open decision row 159 answers, relayed by the dispatching session; the option's description was the session's own and is not quoted here]
161. This plan stays one PR at its `Projected diff:` of about 1,430 changed lines with both commands fixed. [engineer-verified: "Still one PR (Recommended)"]
162. Row 161's figure, and the 1,350 the question set beside it for the routing-study fix alone, come from the session's side of the question, not from the label, as row 135 reads rows 94, 103 and 122. Row 163 then dropped the fix to `review-cost-by-size`, and later revisions grew the `Projected diff:` past row 161's figure (Critical files). [unverified: the dispatching session's relay of its question; the question was not read here]
163. This PR drops the former-name fix from both commands, so neither `routing-study` nor `review-cost-by-size` reads ledger rows recorded under a former name of the repository. [engineer-verified: "Drop the name fix (Recommended)"]
164. Row 163's question said that on one machine every former-name ledger row's `review_rounds` cell is empty, that the session's count of those rows by repository and rule found none with a rule, and so that the rewrite adds no kept PR and only a forced re-record could fill those rows. The option's description, the session's own, was to remove the old-name option from both commands, which saves about 100 lines and closes the security and testing gaps reviewers found, and that the old PRs stay out because they have no rounds data, not because of their name. [unverified: the session's question wording and option description, answered under row 163's label]
165. No ledger row recorded under a former name of the repository holds a `review_rounds` cell under the current rule, so `select_ledger_prs` would exclude every such row as no-cell or as another rule (ledger_rounds.py:84-92). With a stale origin, `pr-cost` exits 2 when gh's resolved repository differs from the git remote, and after the repoint it records under the current name, so no row was written under a former name after the move. The current rule arrived after the move. [verified: gh_cli.py:424-432; CHANGELOG.md:84; review_rounds.py:58; unverified: that the move preceded the current rule, the backend and analytics reviews' reading of the git history; the dispatching session's count over one machine's ledger, of which this plan states no figure]
166. A PR whose row on one account or machine sits under a former name, and whose row on another sits under origin's repository, is read from the latter alone. It is then kept from that one cell row, as row 110's one-source case, where a former-name rewrite would have dropped it as multi-row whenever both rows hold a cell (row 127). [unverified: the backend and analytics reviews' case analysis; whether any such PR exists was not checked]
167. The study reads each measure as better, worse, no meaningful difference or can't tell, instead of only checking whether routing is worse. [engineer-verified: "Four-way readout (Recommended)"]
168. That readout reads one interval of the rounds ratio, on over off, four ways. Better: the whole interval is below 1. Worse: the whole interval is above 1. No meaningful difference: the whole interval lies within 0.8 to 1.25, the 1.25 margin and its reciprocal. Can't tell: anything else. An interval that is both better and no meaningful difference reports both. The proposal read the 95% interval, and rows 172 and 182 later set each look's level. [unverified: the session's proposal, accepted under row 167's label]
169. The engineer asked why the study's conclusion runs in one direction only. [engineer-verified: "why is our conclusion as tame as seeing whether or not the review orchestrator is worse? Why can't we determine whether it's better or worse or makes no difference? Like, why is it just in one direction? It's not particularly meaningful, especially if we're doing this with all this data."]
170. The study uses this repository's PRs only. [engineer-verified: "This repo only (Recommended)"]
171. The study checks in at fixed per-arm PR counts, the three this label names, in order. Row 180 is the engineer's yes to those counts for this plan. [engineer-verified: "Looks at 90/180/280 (Recommended)"]
172. Superseded in its even split by row 182: those looks are fixed in advance by PR count, and the 5% error is split evenly across them (Bonferroni), so each look reads a 1 − 0.05/3 interval, about 98.33%. The study stops at the first look that gives a definite readout, better, worse or no meaningful difference, and a can't tell at the final look is final. [unverified: the session's proposal, accepted under row 171's label; the session's half-widths beside it are not stated here]
173. With the looks fixed by count and each look's interval at 1 minus that look's share of the 5% (row 182), each measure's chance of a wrong readout stays at or below 5%, whichever look stops the study and whether the qualifying runs skip a look. Every wrong readout needs the interval it rests on to miss the true ratio, and the chance that any of the three looks' intervals misses is at most the sum of their misses, whatever the shares. A look a run does not read only removes a chance to stop, so a run reads one look, the latest closed. A run taken as a look whenever it happens adds looks the sum does not cover, which is row 43's risk. The two measures are not adjusted for each other, so the chance that either readout is wrong can reach 10%. [unverified: the union bound applied to the four readouts, the architect's reading; it holds only as far as each bootstrap interval holds its level (rows 81, 143)]
174. Cost takes rounds' four-way readout at the same look, with 1.10 and its reciprocal bounding no meaningful difference, and never decides the stop. A rule under which cost can only fail the study has no PASS left to veto, and it reads one direction only, the reading row 169 questions. One readout for both measures is also less code than two rules. Stopping on rounds alone keeps the stop on the spread the final count was sized from, because cost's power is not sized (row 82). Waiting for a definite cost readout could also carry every study to its final look. [unverified: the architect's choice, which the dispatching session left to this plan; the 1.10 margin is row 22's carried label, and its reciprocal is this plan's extension]
175. The session reran the synthetic check on the earlier pooled re-size's scratch script text, unchanged, and it passed. The rerun included the cross-session tie case, built from a log file read through `routing_guard`'s reader, with a mutant that sorts session ids shown to fail it. It also included a shared-capture case across two sizing files read back through the file reader. That meets row 157's synthetic-check condition, and with row 158 it settles row 80 for current rows. [unverified: the dispatching session's account of the rerun; this plan states no figure from it]
176. Superseded by row 180: Row 171's label is not the engineer's yes to the counts in the form the Per-arm minimum's asks take, and no such yes has been given. As relayed, its question named the three counts but not the recipe, this plan as the artifact, the synthetic check's result or the spread the final count bounds, and no time of the selection was relayed for the citation row 50 requires. [unverified: the dispatching session's relay, which elides part of the question, read by the architect against the ask list and docs/private-project-redaction.md:225-243]
177. The recipe sized the final look's count for one 95% interval whose upper bound falls at or below 1.25. The final look reads a 1 − 0.048 interval (rows 182, 192) and needs both bounds inside 0.8 to 1.25 for no meaningful difference. So when routing makes no difference, its chance of a definite readout is below the recipe's 90%, and a can't tell there is likelier than 10%: about 16% under row 182's split, against about 34% under row 172's even split (row 186). [unverified: the architect's reading of row 62's approximation under rows 168 and 182, and row 186's simulation, neither computed on the ledgers or checked against the bootstrap]
178. The bucket floor stays 20 PRs per arm at every look. Row 89's proxy, scaled to each look's count, puts the thinnest expected bucket below the floor at the first look and above it at the later two. So the first look probably drops that bucket and reads the rest. A look whose sample keeps no bucket after the floor computes no ratio, and both measures read can't tell. The study then goes on to its next look, or ends with can't tell at the final look. [unverified: row 89's pooled proxy, not split by arm, scaled by the architect; row 81 measured the undercoverage below the floor at a 95% level, not at the looks' level]
179. Under the four-way readout, each push toward FAIL that rows 111, 131 and 132 state is a ratio pushed up, toward worse and away from better, and each push toward PASS is a ratio pushed down, toward better. Row 81's lower bound set too high leans toward a false worse readout. Row 38's pull toward 1 favors no meaningful difference and can hide a better or worse readout. Row 143's too-narrow interval gives a definite readout more often than its level allows. Row 82's unsized cost power now belongs to the cost readout, so a definite rounds readout says nothing about cost unless the cost readout is definite too. [unverified: the architect's reading of those rows under rows 168 and 174]
180. The study's looks are at 90, 180 and 280 PRs per arm. Its citation in this plan: the engineer's yes to those three counts, for this plan as the artifact, given at 2026-12-05T07:58Z. The question named 280 as the pooled re-size under the Per-arm minimum recipe, 90 as that recipe's formula at a 1.5x margin, and 180 as a midpoint the session picked. It also named no departure, the synthetic check's pass, and that the counts reveal the arms' rounds spread. anchors: root [engineer-verified: "Yes, 90/180/280 (Recommended)"]
181. The cost readout stays in this plan's scope: whole-PR cost reads four ways at each look and never decides the stop (row 174). anchors: root [engineer-verified: "Keep it (Recommended)"]
182. The 5% error splits across the three looks by the front-loaded split, in place of row 172's even split. Its shares go past this label, so row 192 holds them. anchors: root [engineer-verified: "Front-loaded (Recommended)"]
183. Row 180's question gave each count's source in the session's own words. It named the final count as the pooled re-size, the first as "the same formula at a 1.5x margin, so it's also computed from your ledgers", and the second as "a midpoint I picked", so it proposed each count separately with its source. It also named no departure, the synthetic check's pass, this plan as the artifact, that the counts reveal the arms' rounds spread, and that a can't tell at the final look is likelier than 10%. The session ran no second pooling run for the first count. It rescaled the final count's recipe by (ln 1.25)² / (ln 1.5)² over the same pooled spread and rounded up to a multiple of 10, so no scratch run printed anything beyond the final count. [unverified: the dispatching session's relay of its question and of its computation]
184. Superseded by row 215 as to rows 20 and 64's counts: the schedule's counts compose with no earlier authorized count into a further figure. The first count discloses nothing beyond the final count, because every unrounded final count that rounds up to the final count gives the first count at a 1.5x margin. The second count is a chosen midpoint and narrows nothing. No per-machine figure follows from rows 20 and 64's counts together with the schedule's, because their recipes differ and this plan states no per-machine PR count. docs/private-project-redaction.md:254-256 has each authorized figure cited on its own, because one citation spanning several figures does not establish that each was proposed and approved. Row 180's question proposed each count separately with its source (row 183), and the owner's merge review is the backstop for the citation (docs/private-project-redaction.md:241-243). [verified: the first-count arithmetic, since the recipe's count scales with 1 / (ln margin)² at a fixed spread and (ln 1.25)² / (ln 1.5)² is about 0.303; docs/private-project-redaction.md:241-243, :254-256; unverified: the security review's composition trace against rows 20 and 64, not re-derived here]
185. Row 181's question stated the cost readout's no-meaningful-difference band as 0.91 to 1.10, so the engineer kept the four-way cost readout with the band's lower edge in view. That lower edge is row 174's extension of row 22's margin. [unverified: the dispatching session's relay of its question]
186. Row 182's question gave each split's figures, the even split's first and the front-loaded split's second. When routing makes no difference, a can't tell at the final look: about 34% and about 16%. At a true ratio of 1.1, the same: about 49% and about 27%. At a true ratio of 1.5, a stop by the first look: about 83% and about 52%, and by the second look: about 99% and about 93%. [unverified: the dispatching session's relay of its question; the figures are the analytics review's simulation of the three looks, 200,000 trials under the recipe's normal approximation at the recipe's count and the counts' ratios, ignoring the bucket adjustment's extra variance, not computed on the ledgers or checked against the bootstrap]
187. Once the schedule's counts are public, in this plan and the module constant, a stdout line's look name or short-arm phrase, and its exit code, each bound each arm's eligible PR count. Each therefore counts as a figure from a multi-account read. A run with no `--pool`, as Verification step 4's rehearsal is, bounds one machine's counts. A published study result bounds the pooled counts too, read with the public stop rule: any result shows that each arm reached the first look's count, and a rounds can't tell shows that each reached the final look's. [unverified: the security review's reading of docs/private-project-redaction.md:216-221 and :308-314, not re-read here, and its trace of a published result]
188. The Bash tool's result shows a command's stderr beside its stdout, so a grep error line such as `grep: <path>: ...` at exit status 2 can read as a printed path. [unverified: the security review's reading, not checked against a transcript]
189. A counting run's stdout line survives only in the transcript of the session that ran it, which ages out (G4), and no `--out` file marks which run counted. So a session classifying a later run needs a record kept apart from both. [unverified: the backend review's reading]
190. At a stop before the final look, the point ratios in `--out` tend to overstate the effect's size, because an early look stops only when its interval clears a threshold. The cost readout at such a stop leans the way rounds does, because both measures draw on the same replicates. [unverified: the analytics review's reading, a general property of stopping on a threshold]
191. This plan stays one PR. The `Projected diff:` figure set beside this label goes past it, so row 193 holds it. anchors: root [engineer-verified: "Still one PR (Recommended)"]
192. Row 182's question named the front-loaded split's shares of the 5% as 0.001 at the first look, 0.001 at the second and 0.048 at the final look, mapped in order onto the looks at row 171's three counts. [unverified: the dispatching session's relay of its question wording, answered under row 182's label; the question was not read here]
193. Row 191's question set this plan's `Projected diff:` at about 1,550 changed lines, from 1,300 to 1,900. That figure comes from the session's side of the question, not from the label, as row 135 reads rows 94, 103 and 122, and it is past row 161's figure (row 162). [unverified: the dispatching session's relay of its question wording, answered under row 191's label; the question was not read here]
194. At level 1 − 0.001 and 10,000 replicates, `_resample_percentile` takes the bounds at indices 5 and 9,994, so 5 replicates lie beyond each bound. Each such look's miss then runs about 0.12% against its 0.1% share, about 0.04 percentage points across both early looks. A fixed seed over the same ordered input draws the same replicates, so a re-run reads the same bounds. [verified: review_rounds.py:923-932, where tail is 0.0005 and round(0.0005 × 9,999) is 5 and round(0.9995 × 9,999) is 9,994; unverified: the 0.12% is the analytics review's order-statistic reading, which assumes a smooth bootstrap distribution]
195. `claude/.claude/scripts/tests/test_transcript_routing_study_command.py` and `claude/.claude/scripts/tests/_routing_study_helpers.py` join this plan's Critical files. anchors: root [engineer-verified: "Keep both (Recommended)"]
196. Superseded by row 226 as to `ledger_common.py` and `test_transcript_ledger_common.py`, which this PR restores to the merge-base: the edits `/code-review` round 1's fixes made to `routing_guard.py`, `review_cost_by_size.py`, `ledger_common.py`, `claude/.claude/hooks/config-keys.psv`, `_pr_cost_helpers.py`, `test_transcript_pr_cost_ledger.py`, `test_transcript_review_cost_by_size.py`, `test_transcript_ledger_common.py` and `code-file-size-exceptions.toml` stay in this plan's scope, and those files join its Critical files. anchors: root [engineer-verified: "Keep them (Recommended)"]
197. Superseded by row 226 as to the `GIT_DISCOVERY_ACROSS_FILESYSTEM` edit, which this PR reverts: row 196's question named four of those edits: a notice parameter in `routing_guard.py`, the shared `_size_bucket_index` helper in `review_cost_by_size.py`, `GIT_DISCOVERY_ACROSS_FILESYSTEM` in `ledger_common.py`'s git-tracked check, and a `pr_cost_recording` description in `config-keys.psv` that names routing-study's reads. [verified: each edit is present at routing_guard.py:565-572, review_cost_by_size.py:124-129, ledger_common.py:226 and config-keys.psv:90. `_pr_cost_helpers.py:43` adds `_CURRENT_PR_COST_HEADER_LINE`, which test_transcript_pr_cost_ledger.py:381 and _routing_study_helpers.py:23 read. code-file-size-exceptions.toml:423-424 sets `test_transcript_pr_cost_ledger.py`'s ceiling at 1995, and :478-479 keeps `routing_guard.py`'s at 2072; unverified: the dispatching session's relay of its question; that each ceiling equals its file's line count, the staff-backend review's count]
198. A PR whose ledger changed-line count fits no size bucket is a study exclusion, counted as `changed-line count in no size bucket`. anchors: root [engineer-verified: "Count it as excluded (Recommended)"]
199. Row 198's question said such a count can arise only from a malformed ledger cell, because a PR's size is its additions plus deletions. [verified: the ledger parser accepts a negative integer in those cells (pr_cost_ledger.py:444-448); `_size_bucket_index` returns None only for a count below the lowest edge of 0 (review_cost_by_size.py:124-129); the study tests it after the cost exclusion and before the logged labels (routing_study.py:380-391); the recorder stores `gh`'s counts without a range check (docs/transcript-analysis.md:1849); unverified: that `gh` never reports a negative count, the session's question wording; whether that question named the reason `changed-line count in no size bucket`, which is otherwise the session's name for the exclusion]
200. `_LOOK_PRS_PER_ARM` holds the schedule's three counts with a one-line citation comment. Its citation: the engineer's yes to the question whether `_LOOK_PRS_PER_ARM` may hold the three counts with a one-line citation comment, for the module constant as the artifact, given at 2026-12-05T08:57Z. anchors: root [engineer-verified: "Yes, in the code (Recommended)"]
201. The citation comment beside `_LOOK_PRS_PER_ARM` stays as written. anchors: root [engineer-verified: "Keep as is"]
202. That comment is one line. It names the time of row 200's yes, each count's own source, no departure, and the constant as the artifact. It names no producing command, because a private scratch script produced the final count (Per-arm minimum). It does not say that the counts bound the arms' rounds spread, which row 180's question named. [verified: routing_study.py:41]
203. This plan stays one PR. The `Projected diff:` figure set beside this label goes past row 191's, so row 204 holds it. anchors: root [engineer-verified: "Still one PR (Recommended)"]
204. Row 203's question said this PR changes about 2,500 lines, excluding the plan file: about 2,480 added and 20 removed across 23 files, mostly tests. It noted that the last yes, row 191, was given at about 1,550, from 1,300 to 1,900 (row 193). Those figures come from the session's side of the question, not from the label, as row 135 reads rows 94, 103 and 122. [unverified: the dispatching session's relay of its question wording, answered under row 203's label; the question was not read here. The staff-backend review summed `git diff --cached --numstat` over every staged file but the plan to 2,477 added and 20 removed]
205. Rows 20 and 64's quotes stay verbatim, each with the count it names. anchors: root [engineer-verified: "Keep verbatim"]
206. Row 205's question asked whether rows 20 and 64's quotes could be cut to excerpts holding no figure, which would also drop their timestamps. Kept, each quote publishes one superseded count. Row 20's was sized from every machine's ledgers pooled. Row 64's was sized from one machine's ledgers, which makes it a per-machine figure under the Context's Publication limit. As the dispatching session relays it, the engineer accepts that remaining publication finding for those two quotes. [unverified: the dispatching session's relay of its question and of the engineer's acceptance; that row 64's count is per-machine is the security review's reading]
207. Superseded by row 226, under which this PR restores the merge-base's git-tracked check and takes the study off it: `ledger_common._ledger_path_is_git_tracked` sets `GIT_DISCOVERY_ACROSS_FILESYSTEM=1`, so it counts a path on a separately mounted filesystem nested inside a git work tree as inside that work tree. Every write-destination refusal reaches it: `pr-cost --record`'s ledger path; `cost-ledger --record`'s multi-root refusal; routing-guard's `--note` and its captures directory; and the `--out` of routing-guard, `pr-cost-export`, `correction-candidates` and routing-study, through `_refuse_unusable_out_path`. It changes whether a write is refused, not what any command writes or measures. [verified: ledger_common.py:224-226, :290; pr_cost.py:931; cost_ledger.py:572; routing_guard.py:532, :1419, :1970; pr_cost_export.py:306; correction_candidates.py:730; routing_study.py:674]
208. The `not a routing-study row` refusal names no line number, because a line number counts the other machine's rows above the bad line, and the refusal's stderr reaches the pooling session. [verified: routing_study.py:298-307; test_transcript_routing_study.py:718; unverified: that it came from `/code-review` round 1's security finding, the staff-sdet review's account]
209. `--out` opens its `#` lines with the number of `--pool` files, the row count from this machine's accounts and the row count from each `--pool` file in argument order. They let a reader check from the file that a counting run covered a `--pool` file from every machine that holds opted-in accounts. The command still cannot judge that, because it never learns how many such machines exist. [verified: routing_study.py:640-647, :656; unverified: that they came from `/code-review` round 1's backend finding, the staff-sdet review's account]
210. An opted-in account with no pr-cost ledger file prints `account-<K>: no pr-cost ledger file, so it adds no row`, and the study reads neither its ledger nor its log. Any other fault opening the ledger stays the ledger reader's to report (row 3). [verified: routing_study.py:236-253; unverified: that it came from `/code-review` round 1's fixes, the staff-sdet review's account]
211. A look's counting run is the first qualifying run to read it before any counting run has read a later look. A qualifying run that reads a look earlier than one a counting run read is a progress check, and so is one whose look, or a later one, already has a line in the counting-runs file. A run qualifies without a `--pool` file from a machine that holds no opted-in account. These keep the counted looks in look order, as the Counting runs skip rule intends, and each look is still read at most once, so row 173's bound holds. [verified: docs/design-decisions/review-orchestrator-routing-gate.md:94; docs/transcript-analysis.md:2632-2634, :2654; unverified: the architect's reading against row 173; no earlier row records these clauses, as the staff-backend and staff-analytics reviews found]
212. Any route works that lands each other machine's `--out` file on the pooling machine as a new path no session reads, outside any git work tree or cloud-sync folder, deleting every intermediate copy once it lands. A copy the engineer makes outside any session needs no sentinel check and none of the remote-session route's departures. That route, rows 52, 75 and 76's, stays the documented one for a machine reached only through a remote session. Every run departs from `docs/pr-cost.md` § "Combining exports" by its stdout and stderr reaching its session, so every session that runs the command, not only a sending one, is logged into an account the engineer alone administers. The remote-session route adds three departures, the third that the phone keeps whatever copy sharing from the app leaves there, which no step removes. [verified: docs/transcript-analysis.md:2507, :2517, :2697-2700; docs/design-decisions/review-orchestrator-routing-gate.md:94; unverified: what sharing from the app leaves on the phone, not checked]
213. The sizing recipe skips the exclusion of a changed-line count in no size bucket (row 198). The re-size's scratch script predates that exclusion. The spread reads rounds alone, never a PR's size, so a malformed size cell leaves a PR's rounds valid for the CV. The final count therefore carries no departure from the recipe this plan states, as row 202's comment says. [unverified: the analytics review's reading; that the script predates row 198 rests on row 175's rerun preceding row 198's answer]
214. Row 200's question asked whether `_LOOK_PRS_PER_ARM` may hold the three counts with a one-line comment citing that answer and its time. It said the module is its own published artifact, approved apart from this plan. Against the Per-arm minimum's ask list, it named five items: each count with its own source (the final count as the pooled re-size from all three machines' ledgers, the first as the same formula at a 1.5x margin rescaled from the final count over the same spread, the second as a midpoint the session picked); the recipe's targets, 90% power for a single 95% check at a 1.25x margin from each arm's own spread; the artifact; no departure, with the unchanged sizing script's passed self-check, its tie and shared-capture cases included; and that the counts, read beside the recipe, reveal the arms' review-round spread, so a yes covers that spread too. It left out whether the counts compose with an earlier authorized count, rows 20 and 64's included, and that check's result (row 184), an omission row 215 settles. It named no producing command. Row 201's later question said only a private sizing script, no re-runnable command, produced the counts, and offered to add that to the citation. [unverified: the dispatching session's relay of rows 200's and 201's questions; neither question was read here]
215. The composition of the module's counts with rows 20 and 64's quoted counts ships in this PR. anchors: root [engineer-verified: "Accept the series"]
216. The engineer asked for the simpler approach in place of the run-file path the operator chose, which they had not asked for: the session chooses a path name and asks the engineer. anchors: root [engineer-verified: "you did all of this scope creep, just to support a user-chosen path that I didn't even ask for, when you could have done a very simple approach of just choosing a path name and asking me like you just did when I pushed back. Can you just do the simpler approach, please?"]
217. Answering the session's question about the git-tracked check, the engineer said to do it in this PR, asked what that check guards against for every `--out` file and whether the study needs any of it, and asked whether it can all be dropped. anchors: root [engineer-verified: "I'd do it in this PR. And honestly what are you even trying to guard against with the git-tracked check that protects every --out file. Do you need any of it? Can you just drop that all?"]
218. The session's proposal under rows 216 and 217 has four parts. `routing-study` takes no `--out`, and each run writes its file to `~/.local/state/routing-study/`, the folder the docs already use for every study file, `counting-runs.txt` included. The command creates that folder at `0700` when it is missing, names its file `run-<N>.tsv` with N the next unused integer and no date or time, publishes it without overwriting, and names it on stderr so the session can log it in the counting-runs file. The study calls no git-tracked check, and `--pool` stays as it is. This PR restores `ledger_common.py`, `test_transcript_ledger_common.py`, `test_transcript_routing_guard_capture.py` and `test_transcript_routing_guard_compute.py` to the merge-base, so the seven write destinations the check guarded before this PR keep the merge-base's check, and drops the CHANGELOG `### Changed` bullet and every doc sentence this branch added about the widened check. [unverified: the dispatching session's proposal, relayed as its own; the engineer asked for the simpler approach in general terms (rows 216, 217). Row 226 settles how far row 217's "drop that all" reaches, and row 224 replaces the `run-<N>.tsv` name. That this branch edited the two routing-guard test files is the session's account, not read here]
219. `ledger_common._publish_new_file(path, text, temp_prefix, temp_suffix)` writes a `mkstemp` temp file in the destination's folder, at `0600`, and links it to the destination, never replacing an existing entry, a dangling symlink included. It returns created, exists, write failed or link failed, so each caller words its own message, and routing-guard's capture calls it directly. `_publish_new_owner_file`'s refusals name `--out` and tell the operator to pass a new path. [verified: ledger_common.py:101-140, and :297-333 at the merge-base; routing_guard.py:1497]
220. `_config_dir.config_dir()` refuses an unset or empty `HOME` when `CLAUDE_CONFIG_DIR` is unset, because `Path.home()` then falls through to the password database or gives a path that is not the owner's home. A relative `HOME` would put the run file's folder under the working directory, which can sit inside a checkout, and no git-tracked check backs the fixed folder. So the study reads `HOME` itself and refuses any value that is not an absolute path. The scripts' tests redirect `HOME` with `monkeypatch.setenv`. [verified: _config_dir.py:22-41; test__config_dir.py:28; test_transcript_period_cost.py:113; test_transcript_pr_cost_export_accounts.py:717; unverified: that `Path.home()` returns a relative `HOME` unchanged, CPython's `posixpath.expanduser`, not read here]
221. `~/.local/state/routing-study/` sits outside any git work tree and any cloud-sync folder on every machine that runs the study, as this plan already required of the sizing files written there (Per-arm minimum). The command checks neither, so the engineer confirms it once per machine. Two shapes would put every run file inside a work tree, where a `git add` there could stage it. In the first, the home directory is itself a git work tree. In the second, `~/.local`, `~/.local/state` or the state folder is a link or a stow fold whose target sits in a dotfiles checkout. The session's owner and mode check does not catch the second, because the folder itself stays a real `0700` directory. The dropped check refused both, because git resolves its working directory physically. The merge-base's check would not see a bare-repo dotfile manager that tracks `$HOME` either. The folder's other files, the moved copies included, never had a code check. [verified: docs/pr-cost.md:536, :546; unverified: the folder's position, not checked on any machine; the stow-fold shape is the security review's reading; the engineer asked what the git-tracked check guards against (row 217)]
222. Superseded by rows 224 and 229, under which each run file's name carries its machine label and a landed copy keeps its own name: every machine numbers its own run files from 1, so two machines' files can share a name, and a landed copy can share one with one of the pooling Mac's own run files. The move's `pool-<N>.tsv` name keeps copies apart from run files and from each other, and leaves the session no name to invent. [unverified: the architect's reading of Output's naming rule; the earlier procedure had the session pick each copy's name]
223. Rows written before row 216 call a run's file its `--out` file. Each means the run file Output now names. [verified: this plan's rows 52, 53, 71, 77, 91, 98, 121, 125, 144, 189, 190, 209 and 212]
224. The engineer chose to put the machine label in each run file's name. anchors: root [engineer-verified: "Name by machine"]
225. Row 224's option, as the session described it: put the machine label in the name, as in `run-<machine>-1.tsv`, so copies need no renaming when they land, though the label becomes part of the file name. The engineer picked it over the session's recommended option, the names row 222 described. [unverified: the session's option description, accepted under row 224's label]
226. Of the git-tracked check, this PR drops only its own part. anchors: root [engineer-verified: "Only this PR's part (Recommended)"]
227. Row 226's option, as the session described it: undo this branch's changes to the check, about 40 lines by the session's count, and stop routing-study from calling it, while the seven older destinations keep the merge-base's check exactly as it is. The engineer picked it over removing the check everywhere. [unverified: the session's option description, accepted under row 226's label; the line count is the session's]
228. A ledger row's `machine` value is the identity in `<config-dir>/machine-id`, one per config dir unless the operator copies, links or syncs the file. `_resolve_machine_identity` mints `secrets.token_hex(4)` when the file is absent, publishing it through `_publish_new_file`. Otherwise it reads the file and refuses anything that does not match `_MACHINE_IDENTITY_RE`, `^[0-9a-f]{8}\Z`. That pattern is narrower than `_MACHINE_LABEL_RE`, `^[a-z0-9]{1,8}\Z`, which a legacy row's hand-chosen label meets. It exits 1 on a malformed file or a failed create, naming its location label rather than the path. Its message says to delete the file to mint a new one, after which existing rows read as a different machine. pr-cost and cost-ledger call it only after their opt-in gates, so no `machine-id` appears in an account that never opted in. docs/pr-cost.md says the file is created the first time `--record` runs. [verified: ledger_common.py:24-28, :41-49, :63-98, :147-173; pr_cost.py:951-961; cost_ledger.py:589-593; docs/pr-cost.md:241, :253, :261]
229. The study reads accounts in sorted order of their resolved root paths, over the active account's projects dir plus every declared one. The declared-roots file is the same whatever the active account. So the first opted-in account, and with it the label, changes when an account's opt-in flips, when the declared-roots file changes, when that account's `machine-id` is replaced, or when a session runs under an active account that is not declared and sorts before it. One machine can then write run files under more than one label. Each label's numbers run on their own, so no two of that machine's names collide. Two machines that share one identity file share a prefix, so a copy from one can meet a run file of the other on the pooling Mac. The move's destination check then stops the session for the engineer (One run, step 6). The label in each machine's first run's stderr line shows whether two machines share one. [verified: routing_study.py:283-289; scope.py:282-302, :510-550; _config_dir.py:44-50; unverified: the architect's reading of Output's naming rule and row 228; whether any of the engineer's machines shares an identity file was not checked, and row 158's finding of no shared capture does not settle it, because two machines sharing an identity still write different captures (row 60)]
230. The staged code makes each local account its own `duplicate corpus` source and refuses a capture two accounts share, with an `account-<K>` line. Two accounts on one machine may share one identity file, a setup docs/pr-cost.md supports, and `captured_at` has whole-second precision. So `pr-cost --record --all-accounts` can capture one PR in two such accounts with one capture key, and every later run would refuse, with no way out of the append-only ledger. Under one local source the PR drops as a PR with two cell rows instead, as it would with any two captures. The `--pool` sources keep the refusal, because a copy can be dropped from the run and an account's own ledger cannot. A ledger copied or linked between two accounts then drops each of its PRs that holds a cell as multi-row rather than refusing, which the run file's multi-row count shows. The revision dispatch removes the staged per-account refusal, its message and its test. [verified: routing_study.py:128-131, :376-387; pr_cost.py:1118; docs/pr-cost.md:261; test_transcript_routing_study_command.py:418; unverified: that `--all-accounts` reaches two accounts within one second, the backend review's reading]
231. Deleting the highest-numbered run file hands its name to the next run with that label, and deleting every one restarts the numbers at 1. A reused name can meet an older landed copy at the move. It can also make a counting-runs line name a different run's file. Keeping every run file for the study's life, a sender's own included, removes both. [verified: Output's naming rule; unverified: the backend review's failure trace]
232. Whether `SendUserFile`, the app's share sheet and AirDrop keep a run file's name is not confirmed. Nothing reads a copy's name: the `--pool` reader reads content, and the counting-runs file names the pooling run's own file. A renamed copy can at most meet another copy or a run file at the move, where the destination check stops the session. The engineer then removes an older copy from an earlier sitting, or renames the landed copy when the taken name is one of the pooling Mac's own run files. [verified: this plan's Pooling and Counting runs; unverified: each hop's naming, not checked]
233. The engineer declined to file an issue for the merge-base check's two fail-open shapes that return with the restore. anchors: root [engineer-verified: "No filing that issues. These are hypothetical concerns we have never observed."]

## Critical files

**New**
- `claude/.claude/scripts/transcript_analysis/routing_study.py`: `cmd_routing_study`, `_add_routing_study_subparser` and their helpers. It stays well under the 1,000-line limit.
  - Each of these constants is read when used, so a test can lower it:
    - `_LOOK_PRS_PER_ARM`, a tuple of three per-arm counts in look order;
    - `_LOOK_ERROR_SHARES`, a tuple of each look's share of the 5%, in look order;
    - `_MIN_PRS_PER_BUCKET_AND_ARM`;
    - `_ROUNDS_MARGIN` and `_COST_MARGIN`;
    - the replicate count and the seed;
    - `_STUDY_REVISION`.
  - Each look's level is 1 minus its share (rows 182, 192).
  - `_LOOK_PRS_PER_ARM` carries its one-line citation (Per-arm minimum). `_STUDY_REVISION` carries a one-line rule: bump it when the logged-label rules or the run file's layout change, as `_CAPTURE_REVISION` states its own (routing_guard.py:59-61).
  - One constant names `architect_disposition_challenge_pilot`, citing config-keys.psv:104, because routing-guard has no constant for that key.
  - The logged label, exclusions, measures, look read, bucket drop, adjusted ratio, bootstrap, readout, stdout line, `--pool` file reader and `duplicate corpus` check are plain functions over in-memory values, which the tests call directly (row 69).
  - The look read takes every PR that reached the study's exclusions, each with its exclusion reason or none, and a schedule. It returns the look read or none, that look's sample, and the arms below the next look's count.
  - The bootstrap takes its generator, replicate count and level as arguments, as `routing_guard._bootstrap_net` takes its generator and replicate count (routing_guard.py:1883-1885).
  - The readout is one function of an interval and a margin, called once per measure.
  - One plain function runs the bucket drop, the ratios, the bootstrap and both readouts over a closed look's sample. It returns each measure's readout and the figures the run file holds:
    - per arm, the sample count, the comparable count, the means and the count per bucket;
    - the count under `size bucket below the floor`;
    - both ratios with the bounds each readout read, or no ratio when no bucket is shared.
  - One plain function maps the look read, its two readouts and the arms below the next look's count to the stdout line and its exit code.
  - One plain function formats the run file's look `#` lines from the closed-look function's result alone.
  - One plain function builds the whole run-file text in Output's order, the source-count and look `#` lines included.
  - One plain function takes the machine label and the folder's entry names and returns the next `run-<machine>-<N>.tsv` name (Output).
  - `cmd_routing_study` calls the look read and the closed-look function, publishes the run file, prints the stderr line naming it, then prints the stdout line.
  - No `--out` argument, `_refuse_unusable_out_path` call or missing-`--out` message remains. The `--pool` help and the two `--pool` refusal texts that named `--out` name the run file instead (Pooling, rows 216, 218).
  - The `duplicate corpus` check takes the local accounts' rows as one source. `_DUPLICATE_ACCOUNT_LEDGER_REFUSAL` and the per-account branch of `_refuse_a_duplicate_corpus` go (row 230).
- `claude/.claude/scripts/tests/test_transcript_routing_study.py`: its plain-function tests and the CLI wiring test (`.claude/rules/transcript-analysis-tests.md`).
- `claude/.claude/scripts/tests/test_transcript_routing_study_command.py`: about four end-to-end fixture runs of the command, split from the module's test file at the `_command` seam (row 195).
  - The revision dispatch deletes `test_a_missing_out`, `test_an_existing_out`, both params of `test_an_unusable_out_is_refused_before_any_ledger_read`, the per-account `duplicate corpus` test (:418, row 230), and `_run`'s `out` parameter with every `state_dir / "out.tsv"` passed to it.
- `claude/.claude/scripts/tests/_routing_study_helpers.py`: the builders and literals both test files share (row 195), a builder for each stdout line form both files spell and a `run-<machine>-<N>.tsv` name builder included. The per-account `duplicate corpus` line builder goes (row 230).

**Edited**
- `claude/.claude/scripts/transcript_analysis/cli.py`: import and call `_add_routing_study_subparser`.
- `claude/.claude/scripts/transcript_analysis/scope.py`: `routing-study` joins `_SUBCOMMANDS_REFUSING_TOP_LEVEL_CONFIG_DIR` (:784). The comment above the tuple names it among the members with no `--config-dir` of their own, because it calls `resolve_scan_roots` itself (:779-783).
- `claude/.claude/scripts/tests/test_transcript_cli.py`: `routing-study` joins:
  - `_SUBCOMMANDS_LACKING_A_SCOPE_FLAG` with `{"--projects", "--this-repo"}` (:351-357);
  - `_REFUSING_SUBCOMMANDS_WITHOUT_THEIR_OWN_CONFIG_DIR_FLAG` (:156), which the exact-set test at :190-193 requires.
- `claude/.claude/scripts/tests/test_transcript_package_module_prefixes.py`: `routing_study.py` joins `PRODUCTION_MODULES` (:27), and the two new test files join `TEST_FILES` (:68), which the check at :563 requires.
- `docs/transcript-analysis-architecture.md`: a `routing_study.py` section under a `###` heading, which `test_transcript_analysis_architecture_doc.py` requires.
- `docs/transcript-analysis.md`:
  - a bullet in "Subcommands that write to disk" naming each of a run's writes (rows 228, 231):
    - one new `run-<machine>-<N>.tsv` in `~/.local/state/routing-study/`, never overwriting one;
    - that folder, created at `0700` when missing;
    - `<config-dir>/machine-id` in the first opted-in account, when that file is missing;
  - a `## routing-study` section after routing-guard's subsections, covering:
    - the run on each machine, from any directory, covering the declared accounts, from a session logged into a claude.ai account the engineer alone administers (rows 16, 212);
    - the run file (rows 216, 218, 220, 224, 228, 229, 231):
      - the command takes no output path;
      - its folder, created at `0700` when missing;
      - its `run-<machine>-<N>.tsv` name, the label taken from the first opted-in account in sorted root-path order, and the changes row 229 names that move it;
      - the `machine-id` a run creates in that account when it has none;
      - the stderr line naming it;
      - the `HOME` refusal;
      - that run files stay in the folder for the study's life, a sender's own included;
    - the engineer's once-per-machine confirmation that neither `$HOME` nor a linked or stow-folded `~/.local`, `~/.local/state` or state folder sits in a git work tree (row 221);
    - that any route works that lands the file on the pooling machine as One run states, and that a copy made outside any session needs no sentinel check (row 212);
    - the remote-session route, in the order One run gives (rows 98, 99):
      - the sentinel check before each real send, carrying every rule One run's list states, with commands that run on Linux and macOS (rows 140, 141, 156), including:
        - every grep runs as `command grep -rlF -f <pattern file>`, never with `-q`;
        - the three greps run in one command that names the transcript folder once;
        - the pass, failed and not-run rules for the greps' exit status and output;
      - the real send with `SendUserFile`, without reading the file, from the main session that ran the sentinel check:
        - joined to no claude.ai project;
        - logged into a claude.ai account the engineer alone administers;
      - a result that reports anything but delivery to the user with a `file_uuid` stops the session for the engineer to delete the upload, a project Library file included;
      - the engineer shares it from the phone straight to AirDrop, not saving it to Files;
      - the engineer deletes the attachment once the copy lands on the pooling machine, or the whole remote-control conversation where the app offers no per-attachment delete;
      - that how long the provider keeps a copy after a delete is not confirmed (row 118);
    - the state folder's owner and mode check before the session writes or moves its first file into it on a machine, which a run's own file does not need (row 139);
    - the move into the state folder under the name the copy landed with, which never replaces an existing path, with its checks before and after the move (rows 119, 224). Every `<copy-name>` placeholder becomes that landed name. A taken destination stops the session for the engineer, who removes an older copy from an earlier sitting or renames the landed copy when the taken name is one of the pooling Mac's own run files (row 232);
    - the pooled run over a `--pool` file from each other machine, made in the same sitting when the run may count;
    - which run's readouts count at each look, with a pointer to the record for the rule;
    - the counting-runs file, carrying every rule Counting runs states (row 189), including:
      - its path, its line shape, which takes the run file's name from the run's stderr line in place of the `<out-file-name>` placeholder, and its append-only writes;
      - the append as the session's next step after a counting run prints;
      - reading it by its path before classifying any run;
      - the stop for the engineer when the session finds no file or cannot classify a run from it, and what makes a run unclassifiable;
      - creating it only at the engineer's word, never over an existing path;
      - one pooling session at a time;
    - when the study stops;
    - reading the output:
      - act on the stdout line, whose three forms and readouts the section spells out;
      - empty stdout means the run failed, whatever the exit code;
      - the exit codes, each difference from routing-guard's table stated (row 47):
        - 0 covers every definite readout, worse included, and a can't tell at the final look;
        - 1 is a fault with empty stdout, never a readout: a ledger-read fault, or a machine identity the resolver cannot read or create. The second names that account's `<config-dir>/machine-id` and points to docs/pr-cost.md § "Machine identity" before any delete, because deleting the file makes that account's later captures count as a different machine (row 228);
        - 2 includes a publish refusal whose one line covers a name another run took, an unwritable folder and a folder that cannot be hard-linked. The entry names no capture two of this machine's accounts both hold, and no failed `--out` publish (row 230);
        - 4 includes a failure to create or list the state folder;
        - 3 publishes the run file, and at a counting run its second-form line is that look's readout;
      - the rounds readout alone decides the stop;
      - cost is read at the same look;
      - the record states what a readout means (rows 82, 174);
      - the stderr notices, the line naming the run file, and the run file's layout, the no-ledger notice and the source-count lines included (rows 209, 210);
    - handling: every run file and every copy gets `docs/pr-cost.md` § "Combining exports"' handling, except for its departures (rows 77, 212):
      - every run's stdout and stderr reach the session that ran it;
      - on the remote-session route, the session starts the copy;
      - a copy stays in the provider's file store and in the chat until it is deleted;
      - the phone keeps whatever copy sharing from the app leaves there, and no step removes it;
    - that the file holds raw ledger rows, unlike the export that section governs;
    - what keeps the rows out of the session (rows 100, 101, 116):
      - the send's tool result carries only metadata, as observed in Claude Code 2.1.336, which the sentinel check confirms before each real send;
      - `display: "attach"` is not that control;
    - a pointer to `docs/security-hardening.md` § "Arming the data-file read hook", whose extension rule covers `.tsv` (docs/security-hardening.md:498).
  - It states no figure, keeps `<K>` literal in any sample line, and names no copy channel beyond the attachment. It says that a run's look name, short-arm phrase and exit code count as figures, so no public artifact quotes them (row 187).
- `docs/pr-cost.md`: name `routing-study` in § "The `review_rounds` cell"'s Readers bullet and beside routing-guard in § "Data"'s `pr_cost_recording` sentence. The `machine-id` sentence at :241 says the file is created on first use by `pr-cost --record` or `routing-study` (row 228).
- `docs/design-decisions/review-orchestrator-routing-gate.md`: the one dated paragraph at the end of § "Dogfood", citing `docs/transcript-analysis.md` § "routing-study". It calls each run's output the run file, never `--out`.
- `CHANGELOG.md`, under `## [Unreleased]`:
  - one bold `### Added` bullet for `routing-study`. It states no count. It says two things (rows 82, 174):
    - that the study reads rounds and cost each as better, worse, no meaningful difference or can't tell at fixed looks, and stops on rounds alone;
    - that the record states what a readout means.
  - The bullet names the run file in `~/.local/state/routing-study/`, never `--out`.
  - No `### Changed` bullet, because this PR leaves the git-tracked check as the merge-base has it (row 218).
- `claude-skills/skills/tests/test_doc_cross_references.py`: an entry for each new docs-to-docs citation, as the file pins this record's `routing-guard` pointer (:365-380):
  - the record to `docs/transcript-analysis.md` § "routing-study";
  - `docs/transcript-analysis.md` to `docs/pr-cost.md` § "Combining exports", in the parametrize list at :383-386;
  - `docs/transcript-analysis.md` to `docs/security-hardening.md` § "Arming the data-file read hook". The docstring at :406 that says this extension rule covers routing-study's "`--out` files" names the run files instead.
- The review fixes' edits, which row 196 keeps:
  - `claude/.claude/scripts/transcript_analysis/routing_guard.py`: `_classify_capture_opt_in` takes the notice it prints as a parameter, with routing-guard's own notice as the default (row 197).
  - `claude/.claude/scripts/transcript_analysis/review_cost_by_size.py`: bucket membership moves into `_size_bucket_index`, which the study calls too (row 85). Its docstring names a negative sum of additions and deletions as the case that returns None.
  - `claude/.claude/hooks/config-keys.psv`: `pr_cost_recording`'s description names routing-study's reads, each opted-in account's ledger and its whole session config-keys log, and the routing or pilot state it writes beside each row in its owner-only run file in `~/.local/state/routing-study/`. It also names the `machine-id` a run creates in the first opted-in account when that account has none (row 228).
  - `claude/.claude/scripts/tests/_pr_cost_helpers.py`: `_CURRENT_PR_COST_HEADER_LINE`, the current ledger header, which `_routing_study_helpers.py` builds the run file's header from.
  - `claude/.claude/scripts/tests/test_transcript_pr_cost_ledger.py`: imports `_CURRENT_PR_COST_HEADER_LINE` and pins it against the ledger's own header (:381).
  - `claude/.claude/scripts/tests/test_transcript_review_cost_by_size.py`: `_size_bucket_index`'s tests.
  - `code-file-size-exceptions.toml`: `test_transcript_pr_cost_ledger.py`'s ceiling, raised by that file's added import line. `routing_guard.py`'s ceiling stays, because the notice parameter replaced its lines one for one (rows 41, 197).

**Restored to the merge-base** (rows 218, 226). The merge-base is the one git computes from `HEAD` and `origin/main`, not `origin/main` itself, which has moved since. The restore covers the index and the working tree, because a commit records the index. After it the diff holds none of these:
- `claude/.claude/scripts/transcript_analysis/ledger_common.py`;
- `claude/.claude/scripts/tests/test_transcript_ledger_common.py`;
- `claude/.claude/scripts/tests/test_transcript_routing_guard_capture.py`;
- `claude/.claude/scripts/tests/test_transcript_routing_guard_compute.py`;
- the CHANGELOG `### Changed` bullet about the widened check, the only shipped text that describes it (CHANGELOG.md:14).

**Reused, not edited**
- `ledger_rounds._current_rows_for_repo`, `select_ledger_prs` and `_read_account_ledger_rows` (ledger_rounds.py:96-162).
- `routing_guard._read_session_config_keys_log`, `_LogStatus`, `_RoundRow`, `_key_state_in_round_row`, `_STATE_ON`, `_STATE_OFF`, `_innermost_frame_name`, `_LOG_FILE_NAME`, `_ROUTING_KEY` (routing_guard.py:118-125, :157, :342, :782-826, :867-905, :2012-2019).
- `routing_guard._read_opt_in`, `_OptInOutcome` (routing_guard.py:323-331, :550-562).
- `pricing._reprice_token_splits` (pricing.py:769); `review_rounds._resample_percentile` (:923).
- `pr_cost_ledger._format_pr_cost_ledger_row`, `_parse_pr_cost_ledger_row_cells`, `_PrCostLedgerParseError`, `_PR_COST_LEDGER_HEADER_LINE`, `pr_cost_ledger_path_overridden`.
- `ledger_common._publish_new_file`, `_PublishOutcome` (ledger_common.py:101-140), `_resolve_machine_identity` (:147-173), each at the same lines at the merge-base; `scope.resolve_scan_roots`, `scope._redaction_ordinals`; `gh_cli._origin_identity_at` (gh_cli.py:157); `routing_guard._CHECKOUT_ROOT` (routing_guard.py:75).
- Test builders and fixtures: `_pr_cost_helpers._ledger_pr_row`, `_priceable_round`, `_review_rounds_cell`, `_sample_model_breakdown`, and `_routing_guard_helpers._log_row`, `_write_log`, `_write_noisy_config_state_file`, `_opt_in_faults`, `_NOISY_CONFIG_MALFORMED_TOKEN`, `_NOISY_CONFIG_UNKNOWN_KEY` (`_routing_guard_helpers.py:200-237`).
- A builder both new test files need goes in `_routing_study_helpers.py`, and one only a single file needs goes in that file.

**Dispatch split.** Two `code-writer` dispatches, in sequence, because the docs quote the command's final lines and exit codes:
1. `routing_study.py`, its test file, `cli.py`, `scope.py`, the two registry test files and `docs/transcript-analysis-architecture.md`. The re-size and this plan's yes to the schedule's counts come before this plan's approval, and the module constant's yes comes before this dispatch (Per-arm minimum). Verify with `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py` and `scripts/venv-run.sh ruff check claude/.claude/`.
2. `docs/transcript-analysis.md`, `docs/pr-cost.md`, the record paragraph, `CHANGELOG.md` and `test_doc_cross_references.py`. Verify with `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py`.

`/code-review` round 1's fixes, after both dispatches, add the files rows 195 and 196 keep.

**Revision dispatch.** Rows 216 to 232 land in one further `code-writer` dispatch over the staged implementation. It covers:
- the restores above;
- `routing_study.py`, its two test files and `_routing_study_helpers.py`;
- `config-keys.psv`;
- `docs/transcript-analysis.md`, `docs/pr-cost.md`, the record paragraph and `CHANGELOG.md`;
- `test_doc_cross_references.py`'s docstring at :406.

Verify with Verification steps 1 and 2. The code and the docs that quote it change together and share one background, so the dispatch does not split.

Projected diff: about 2,460 changed lines across 21 files, most of them the module and its tests, in one PR (rows 203, 204, 218). Row 204's recount of the staged diff was about 2,500 lines across 23 files.
- Restoring `ledger_common.py` and `test_transcript_ledger_common.py` takes those two files out of the diff, and the CHANGELOG `### Changed` bullet goes.
- The run file trades the `--out` refusals, their messages and their tests for the `HOME` refusal, the folder, the labelled naming and their tests, at about the same size.
- Dropping the per-account `duplicate corpus` refusal and the existing-folder command test roughly offsets the identity fault case and the docs' added lines. `docs/pr-cost.md` and `test_doc_cross_references.py` are already in the diff.

The figure is the architect's estimate, not a recount.

## Verification

1. Two checks run first (rows 218, 226):
   - The restore covers the index and the working tree. `git diff --stat --merge-base origin/main --` with the four restored paths prints nothing, and so does the same command with `--cached`. `--merge-base` makes git compute the merge base itself, so a moved `origin/main` does not enter the comparison.
   - A search finds none of the leftover wording:
     - no `--out` in `routing_study.py`, its two test files or `_routing_study_helpers.py`;
     - no `--out` naming routing-study's file in `config-keys.psv`, `CHANGELOG.md`, the record paragraph, `test_doc_cross_references.py` or `docs/transcript-analysis.md` § "routing-study". `CHANGELOG.md`'s `### Changed` bullet about the widened check names routing-study's `--out`, so this search also finds it if the restore leaves it behind;
     - no `routing-study --out`, `<out-file-name>` or `<copy-name>` anywhere in `docs/transcript-analysis.md`;
     - no `_DUPLICATE_ACCOUNT_LEDGER_REFUSAL`, and no `copied or linked between this machine's accounts` in the module, its test files, its helpers or `docs/transcript-analysis.md` (row 230).

   Then `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py` passes. Its selection includes the two new test files, the two registry test files, the architecture-doc test, the module-test-file test, `test_doc_cross_references.py`, and the edited `test_transcript_review_cost_by_size.py` and `test_transcript_pr_cost_ledger.py`. It also includes `test_transcript_routing_guard_capture.py` and `test_transcript_routing_guard_compute.py`, whose existing assertions pin routing-guard's own notice through the parameter's default (row 196). `test_code_file_size.py` fails if a ceiling differs from its file's line count, so no separate ceiling check runs (row 41).
2. `scripts/venv-run.sh ruff check claude/.claude/ claude-skills/ plugins/ evals/` passes.
3. The new tests pin the following.
   - Fixture rules:
     - Each test sets in its own body every `merged_at`, `logged_at`, size, `model_breakdown` and `review_rounds` value it relies on. The builders' defaults collide, sit in one size bucket and leave both cells empty (`_routing_guard_helpers.py:277`, `_pr_cost_helpers.py:456-473`).
     - Both files' log rows carry `architect_disposition_challenge_pilot` as `false` by default, through `_routing_study_helpers._study_log_row` over `_log_row(keys=...)`, because real rows hold every schema key (row 6).
     - Every stdout line, readout, short-arm phrase and exit code is spelled out in the tests, never read from the module. So are the 1.25 and 1.10 margins, the floor of 20, the looks' shares as `(0.001, 0.001, 0.048)`, each look's level as `1 -` its share, 10,000 replicates and seed 0.
     - So are every stderr notice, every refusal message and the provenance line's `# routing-study DO-NOT-PUBLISH` prefix. Each literal lives once: in `_routing_study_helpers.py` when both new test files use it, and otherwise in the one file that does, as `_routing_guard_helpers.py:242` keeps routing-guard's. Each stdout line form's fixed text lives in one builder there, which each test fills with its own slot values. So does the `run-<machine>-<N>.tsv` name, which both files spell.
     - No test or fixture states any count in `_LOOK_PRS_PER_ARM`. Each test that depends on them sets its own lowered schedule of three counts (row 19).
   - In `test_transcript_routing_study.py`, plain functions over in-memory PR and log-row lists, with no config dir:
     - the real schedule's shape, with no count stated: `_LOOK_PRS_PER_ARM` holds exactly three positive integers in strictly ascending order, and `_LOOK_ERROR_SHARES` equals `(0.001, 0.001, 0.048)`;
     - each logged label:
       - a log whose sessions sit out of time order in the file, with the earliest and latest rows before the merge disagreeing;
       - a row at exactly `merged_at` taken, and one a second later not;
       - a `merged_at` with a UTC offset whose string order against a log row's `logged_at` differs from its time order, labelled by time;
       - a tie at one `logged_at` across two sessions, on the synthetic check's three log lines (Per-arm minimum), won by s1's row, the last in the reader's order, where file order and sorted session ids both pick s2's (Arm);
       - a merge before the first log row;
       - an `unreadable` and an absent routing value;
       - the disposition-challenge pilot on, `false`, absent and `unreadable`;
       - a `none` or `pilot` PR excluded and counted;
     - the exclusion order and counts:
       - two local accounts sharing a `machine` value, each with a cell row for one PR, excluded as multi-row;
       - a PR with a cell row on one source and a no-cell row on another, under different labels, taking its arm from the cell row's source;
       - a PR whose cell holds one `code-review` round flagged `after_merge` and one pre-merge `ready-for-review` round, excluded under the `code-review` reason;
       - a `{}` cell, a nonzero `unpriced_turns`, a nonzero `invalid_usage_records` and an unpriceable group, each excluded under the `model_breakdown` reason;
       - a negative changed-line count, excluded under `changed-line count in no size bucket` (row 198);
       - the first matching reason counted, each pair spelled: a negative count with a `pilot` label under the size reason, a negative count with a `{}` cell under the `model_breakdown` reason, and a negative count labelled `none` under the size reason;
       - the run file's exclusion lines in the order the study tests the reasons;
     - the measures:
       - two rows with equal `tokens` but different `usd_micros` and `rate_stamp`, costing the same;
       - a rounds cell holding `plan-review` and after-merge rounds that the count leaves out;
       - a zero denominator: a positive numerator over it reads as infinite, and a zero one as 1;
     - the adjusted ratio, on one hand-computed list:
       - the list holds:
         - two or more shared buckets whose within-bucket ratios differ;
         - arm mixes that differ by bucket;
         - no spread inside any arm-and-bucket group;
       - the point ratio equals the on-arm-weighted value, spelled out;
       - the point ratio differs from the pooled-weight value;
       - the bootstrap over the same list, with the replicate count lowered, gives both bounds equal to that spelled value, which a draw across buckets or an unadjusted replicate would move;
       - the closed-look function over two kept buckets reads a spelled adjusted ratio;
     - the bootstrap, called with its generator, replicate count and level:
       - one bucket with two PRs in each arm, the two differing in rounds and cost, so every replicate ratio can be listed by hand. The lower bound equals the smallest possible ratio and the upper bound the largest, which pins the resampling and the sort;
       - one larger list:
         - its bounds fall inside its range;
         - a permutation of the input, the order in which buckets and arms first appear included, leaves the bounds identical;
         - another seed changes them;
       - at the final look, the default path's bounds equal a direct bootstrap call with `random.Random(0)`, 10,000 replicates and level `1 - 0.048`, as routing-guard's compute test pins its own default (test_transcript_routing_guard_compute.py:1501);
       - a spy on `review_rounds._resample_percentile`, run once at each of the three looks, records exactly two levels per run, one per measure: `1 - 0.001` at the first and second looks and `1 - 0.048` at the final look. Each run asserts the exact list, as routing-guard's spy does (test_transcript_routing_guard_compute.py:1480);
     - the look read, on a lowered schedule:
       - each look closes at the first PR where both arms hold that look's count of eligible PRs:
         - PR numbers out of merge order;
         - one `merged_at` tie;
         - one `merged_at` with a UTC offset whose string order differs from its time order;
         - a PR merged after the first look's close left out of the first look's sample and inside the second's;
       - the look chosen: none with no look closed, the first with only the first closed, the second with the first two closed and the final open, and the final with all three closed;
       - one case reading the second look with the first also closed, each returned piece spelled out:
         - a PR of the arm that reaches the second count last, dropped by a study exclusion and merged before the close, which would close the look earlier if counted;
         - an eligible PR merged after the close, left out of the sample;
         - the arms below the final look's count;
     - the bucket floor at its real value of 20, never lowered:
       - a bucket holding 19 on-arm PRs is dropped, and one holding 20 is kept;
       - the same for the off arm;
       - the drop is counted beside the exclusion counts, not among them;
     - the closed-look function that runs the drop, the ratios, the bootstrap and both readouts, with the replicate count lowered:
       - one bucket dropped beside one kept:
         - its fixture:
           - the dropped bucket holds on-arm PRs and no off-arm PR;
           - the kept bucket holds both arms. Its rounds have no spread, 6 on the on arm against 5 on the off arm. Its off-arm cost has no spread, and its on-arm cost splits evenly between two values equally far either side of it, close enough that every replicate ratio lies inside 1/1.10 to 1.10;
           - the dropped PRs carry rounds and cost large enough that counting them in the on-arm mean or in the weights would put the rounds lower bound above 1.25 and the cost lower bound above 1, which tells a dropped bucket from a kept and weighted one;
         - its checks:
           - both readouts come from the kept bucket alone: rounds `worse and no meaningful difference`, which would read `worse` against 1.10, and cost `no meaningful difference`;
           - the cost interval's lower bound is below 1 and its upper bound above 1, so a swapped bound pair would read better or worse;
           - together these make a swap of the margins, the measures or the cost bound pair change a readout. The next case does it for the rounds bound pair;
           - the returned figures hold each arm's sample count and comparable count and the drop count, each spelled out, with the on arm's comparable count below its sample count;
           - the rounds ratio and both its bounds equal 1.2, and the cost ratio equals 1, each spelled;
       - a rounds interval with distinct bounds:
         - its fixture: one kept bucket whose off-arm rounds have no spread, and whose on-arm rounds split evenly between two values equally far either side of the off arm's, close enough that every replicate ratio lies inside 1/1.25 to 1.25;
         - its check: rounds reads `no meaningful difference`, with its lower bound below 1 and its upper bound above 1, so a swapped rounds bound pair would read better or worse as well;
       - every bucket below the floor:
         - its fixture: each bucket holds PRs of both arms, with at least one arm below 20, so a drop that tests only for an empty arm would keep a bucket;
         - its checks:
           - both readouts `can't tell`, with no bootstrap run, shown by a bootstrap stub that raises;
           - its figures build with no ratio and raise no error;
     - the readout at its boundaries, with intervals passed in, once for rounds at 1.25 and once for cost at 1.10, each row asserting its spelled readout:
       - an upper bound below 1 reads `better and no meaningful difference` with a lower bound at or above the reciprocal, and `better` with one below it;
       - a lower bound above 1 reads `worse and no meaningful difference` with an upper bound at or below the margin, and `worse` with one above it;
       - an upper bound of exactly 1 is not better, and a lower bound of exactly 1 is not worse;
       - a lower bound exactly at the reciprocal, spelled `1 / 1.25` or `1 / 1.10`, and an upper bound exactly at the margin read `no meaningful difference`;
       - an interval spanning 1 with one bound outside the band reads `can't tell`;
     - the stdout-line function, each row asserting its spelled line and exit code:
       - before the first look, each of the three short-arm phrases, with exit 3;
       - `routing-study: first look: rounds can't tell (off arm below the second look)`, with exit 3, given a cost readout of `worse`;
       - `routing-study: second look: rounds can't tell (both arms below the final look)`, with exit 3, given a cost readout of `better`;
       - one row per definite rounds readout at the first look, with cost `can't tell`, each printing `routing-study: first look: rounds <readout>; cost can't tell` with exit 0 and its readout spelled: `better`, `worse`, `no meaningful difference`, `better and no meaningful difference` and `worse and no meaningful difference`;
       - `routing-study: final look: rounds can't tell; cost worse`, with exit 0, because a can't tell at the final look is final;
       - no line holds a digit;
     - the look `#`-line function, given a closed-look result whose per-arm counts and means, both ratios and all four bounds each differ from every other, returns lines the test spells out, so a field written under another field's label changes a line;
     - the run-file text function:
       - over a closed look, it writes every `#` line in Output's order, the source-count lines first;
       - before the first look, it writes no look line and no floor line;
     - the next-name function, for one spelled 8-hex label:
       - no entry gives `run-<label>-1.tsv`;
       - the entries `run-<label>-2.tsv`, `run-<label>-10.tsv`, another label's `run-<other>-99.tsv` and `run-<label>-x.tsv` give `run-<label>-11.tsv`;
       - the second case fails under string order, under a number read from another label's name, and under an `int()` read of a non-numeric tail;
     - the `--pool` file reader:
       - a non-UTF-8 file, an unknown label and a bad row, each refused as `not a routing-study row`, the label and row refusals with no line number in the message (row 208);
       - another revision's provenance line, another origin and a changed header, each refused as `not this checkout's run-file format`;
       - a zero-byte file and a file holding only the provenance line, each refused as `not this checkout's run-file format`;
       - a row whose `review_rounds` and `model_breakdown` cells are empty read back whole, and a blank line skipped;
       - a `none` row and a `pilot` row read back with those labels, as every real file holds them;
     - the `duplicate corpus` check:
       - two `--pool` sources sharing a capture are refused, beside local rows that share no capture with either;
       - two sources sharing a `machine` value with different `captured_at` values pool;
       - two sources whose rows differ in one capture-key component pool, one case per component;
       - two local accounts holding one capture are one source, so the check passes them, and the selection drops their PR as multi-row (row 230).
   - In `test_transcript_routing_study_command.py`, about four end-to-end runs of the command on fixture config dirs:
     - every run's setup:
       - a working directory under `tmp_path`, outside the checkout;
       - `HOME` set with `monkeypatch.setenv` in the file's autouse `_study_origin_and_working_directory` fixture, so every test gets it, to one folder under `tmp_path` whose name carries a sentinel that no run's stdout or stderr holds (row 220). The suite-wide fixture pins `CLAUDE_CONFIG_DIR` but not `HOME` (conftest.py:1807-1830). Two machines' run files can share that folder, because their labels differ;
       - a `machine-id` file in each machine's first opted-in account, holding that machine's own spelled 8-hex label, which the run file's name carries;
       - that label differs from the rows' `machine` sentinel;
       - the study's `gh_cli._origin_identity_at` call patched with a stub that returns a fixture identity only when given `routing_guard._CHECKOUT_ROOT`, and None for any other argument. An origin read from the working directory then finds no fixture identity;
       - fixtures carrying a sentinel `machine` value, a sentinel cell value, a row for another repository on origin's host, and a recognizable config-dir path, none of which any run's stdout or stderr holds;
     - one main run, with a lowered schedule whose first count is above its PR count, over five accounts:
       - an opted-in account:
         - its log holds one invalid line;
         - its config file also carries `_write_noisy_config_state_file`'s lines;
       - an opted-in account whose usable log disagrees with the first account's on the routing key at a merge time both accounts' PRs share;
       - an opted-in account with no log;
       - an opted-in account whose log is unusable;
       - a not-opted-in account whose ledger is malformed;
     - the main run's checks:
       - the expected `routing-study: no look yet (...)` line and exit 3, with stdout holding only that line;
       - stderr equal to the expected lines:
         - one no-log notice for each of the two accounts, identical but for `<K>`;
         - the skipped-lines notice;
         - the fixed notice in place of `_config`'s text;
         - the line naming `run-<label>-1.tsv` and telling the reader to read it outside any session;
       - neither stream holding `_NOISY_CONFIG_MALFORMED_TOKEN` or `_NOISY_CONFIG_UNKNOWN_KEY`;
       - the malformed ledger left unread;
       - the run file, `run-<label>-1.tsv` in the state folder, its label the first account's, not the second's:
         - its mode is `600`, and the folder, which the run created with its missing parents, is `700`;
         - its provenance line and header, spelled out;
         - its rows read back through the `--pool` reader, each PR's label spelled: the two usable-log accounts' PRs each take their own account's routing state, and the no-log and unusable-log accounts' PRs read `none`;
         - the other repository's row absent;
     - a run over two opted-in accounts, one with no ledger file, whose stderr is exactly that account's no-ledger notice and the line naming its run file, and whose run file counts only the other account's row (row 210);
     - a run whose first opted-in account has no `machine-id` file, which mints one there and names its run file by it, while the not-opted-in account before it in the order, given no `machine-id` either, still has none afterwards (row 228);
     - a round trip, with the schedule and the floor lowered:
       - machine A's fixture:
         - A holds on-arm PRs only, its on arm exactly at the lowered first look's count;
         - one of A's PRs is captured twice on A;
         - the earlier row's cell is below the rule;
         - the later row's `supersedes` names the earlier row;
         - the later row carries the same rounds and cost as A's other PRs;
       - A prints `routing-study: no look yet (off arm below the first look)` with exit 3. Raw rows passed to the selection would drop the twice-captured PR as multi-row and print `routing-study: no look yet (both arms below the first look)` instead;
       - A's run file holds the twice-captured PR's later row and not its earlier one;
       - machine B's off-arm run file holds its off arm exactly at the lowered first look's count, and one row whose `review_rounds` and `model_breakdown` cells are empty;
       - each of A's kept PRs carries 6 rounds and each of B's 5, and every kept PR carries the same cost;
       - A with a copy of B's run file as `--pool`, after a `chmod 644` of the copy, prints `routing-study: first look: rounds worse and no meaningful difference; cost no meaningful difference` with exit 0, because rounds differ by a ratio of 1.2 and cost not at all, each with no spread. A swap of the two slots, the measures or the margins would print another line;
       - that run's file, `run-<A's label>-2.tsv` in the state folder, holds the three source-count lines, spelled: one `--pool` file, A's row count and B's row count (row 209). Its only other `#` check is that a line opens with the label `size bucket below the floor`;
       - the same pooled run again, with the floor at its real 20, prints `routing-study: first look: rounds can't tell (both arms below the second look)` with exit 3 and publishes `run-<A's label>-3.tsv`, because every bucket drops;
       - that file holds only A's rows;
     - after every refusal and fault case below, the state folder holds no `run-` entry, or does not exist where the refusal comes before the folder is created. The staged `not out.exists()` assertions go, because nothing writes that path any more;
     - each `--pool` refusal at the command, with exit 2 and empty stdout, one case per message:
       - `not this checkout's run-file format`;
       - `not a routing-study row`;
       - `duplicate corpus`, from a run's own file passed back as `--pool`;
       - `duplicate corpus` naming the later of two copies of one file;
       - a `--pool` path that cannot be read;
     - the start refusals and faults, each with empty stdout:
       - exit 2 for each of:
         - no account opted in;
         - a non-empty, relative `PR_COST_LEDGER_PATH`, on which a refusal placed after the ledger reads would exit 1 with the path reader's own message instead;
         - an unresolved origin;
         - an unset, an empty and a relative `HOME`, each with nothing created under the working directory (row 220);
       - exit 2 for each fault outcome from `_opt_in_faults()` but its `not-opted-in` entry, asserting the `account-<K>` fault line and no notice, because the stub prints nothing (row 115);
       - exit 2 with `_config._SCHEMA_FILE` patched to a missing path, with the fixed notice in place of `_config`'s text and no fragment of that path in either stream (row 115);
       - exit 1 for an opted-in account whose ledger is malformed;
       - exit 1 for a malformed `machine-id` in the first opted-in account, with that account's `account-<K>` label in stderr and no config-dir sentinel in either stream, which pins the location label the study passes the resolver (row 228);
       - exit 2 for a publish failure (row 219):
         - `ledger_common._publish_new_file` patched to return each `_PublishOutcome` member but `CREATED`, one parametrized case each;
         - each prints the study's one publish refusal, naming the file by its name alone;
         - empty stdout in each pins that the stdout line follows the publish;
       - exit 4 twice from a patched helper, once raising an `OSError` whose `filename` carries a marker and once a non-`OSError` exception carrying it. The fixed lines print the `strerror` and the frame name, and the marker appears in neither stream.
   - The CLI wiring. `test_transcript_routing_study.py` pins that `cli.build_parser()` parses `routing-study` with two `--pool` values to both, in order. The shared top-level `--config-dir` tests cover `routing-study` through its entries in the two tuples, so neither new test file has a case of its own for that refusal (row 113).
   - The three new `test_doc_cross_references.py` entries.
   - The review fixes' tests (row 196):
     - `_size_bucket_index` at its edges 0, 149, 150, 399, 400, 799 and 800, the last in the open top bucket, and at a negative count, in `test_transcript_review_cost_by_size.py` (row 85);
     - `review-cost-by-size`'s aggregates leaving a negative count in no bucket, in the same file.
4. The session rehearses on this machine without printing any of the file's contents:
   - From this worktree, in a session logged into a claude.ai account the engineer alone administers (row 212), the session runs `scripts/venv-run.sh python3 claude/.claude/scripts/transcript-analysis.py routing-study`.
   - The exit is 0 or 3.
   - Stdout is one line in a form the docs give.
   - Stderr's last line names the run file, `run-<machine>-<N>.tsv`. `<first>` below is that name.
   - The session confirms that the user owns `~/.local/state/routing-study` and its mode is `700`, and stops for the engineer otherwise (row 139).
   - `stat -c %a` on the file prints `600`.
   - `awk -F'\t' 'NR > 2 && ($1 == "on" || $1 == "off") {found = 1} END {print (found ? "labelled rows: yes" : "labelled rows: no")}' ~/.local/state/routing-study/<first>` prints `labelled rows: yes`, so the run did not drop every PR as `none` or `pilot`.
   - It then runs the same command with `--pool ~/.local/state/routing-study/<first>`, which exits 2 with the `duplicate corpus` refusal and empty stdout, and leaves the folder's `run-` names as they were.
   - When the session holds `SendUserFile`, it runs the sentinel check as the docs state it, which sends one sentinel file and no ledger row (One run; rows 100, 101, 116). It records one of three results:
     - passed;
     - failed: the result reports anything but delivery to the user with a `file_uuid`, or an absence grep prints a path at exit status 0 or 2, because a transcript file holds the sentinel or its encoding;
     - not run: any other result short of a pass, a failed self-check and a control-token grep that does not exit 0 with exactly one path included (rows 140, 156).
   - When the session lacks `SendUserFile`, it says so, and the send rehearsal counts as not run.
5. The PR body, via `/pr-description`, records step 4's checks as booleans only, the send rehearsal's result or its not-run state included. Neither the PR body nor any commit message states:
   - the stdout line's text, its look name or short-arm phrase, or the exit code's value, each a figure (row 187);
   - any other figure or readout, the schedule's counts included;
   - any stderr text or `account-<K>` ordinal.

## Out of scope

- Any edit to `routing_guard.py` beyond the notice parameter, and any change to routing-guard's measurement (rows 26, 196).
- Any change to the shared git-tracked check or to the seven write destinations it guarded before this PR. This PR leaves `ledger_common.py` as the merge-base has it (rows 218, 226).
- Tracking the two fail-open shapes of the merge-base's check that the restore brings back: a directory mounted separately inside a work tree, and a `.git` file naming a missing gitdir. They are not tracked (row 233).
- A flag or setting that moves the run file out of `~/.local/state/routing-study/` or renames it (row 216).
- A check in the command that the state folder sits outside any git work tree, or that an existing folder's mode is `700` (rows 217, 221).
- Any record edit beyond the one paragraph, the overhead definition at line 78 and the sample at line 80 included (row 45).
- What a readout authorizes, such as flipping the routing default or retiring routing-guard. That stays the engineer's call.
- Re-sizing the final look's count for the final look's level and the two-sided band, which would raise it: the engineer picked the schedule and the split with the final look's chance of a can't tell in view (rows 177, 180, 182, 186).
- Setting or changing any account's routing key, which sets the arm of the PRs that follow. That stays the engineer's call, at any time (row 57).
- Adjusting for drift in rounds or cost over time (rows 61, 74, 111), for size differences inside one size bucket (row 131), for differences between machines (row 63), or for PRs on the wrong side of a routing change (row 38).
- Any script that moves files between machines. A session sends each run file as an attachment, and the engineer moves it to the pooling Mac with AirDrop through their phone (rows 52, 75, 76).
- A check that catches a `--pool` copy cut at a line boundary or a cell changed to another valid value, which would add a check the engineer's cut removed (rows 53, 69).
- Surfacing why a row stayed below the rule, and `--force` re-records of empty-cell rows (row 44).
- Reading ledger rows recorded under a former name of the repository, in this command or in `review-cost-by-size`: none holds a current-rule cell, so neither command would keep one more PR (rows 163, 165).
- An escape count inside the study, which would need a transcript scan (row 33).
- Recording the arm or session ids in the ledger at capture (G1).
- One shared opt-in helper for the four duplicated ladders (row 46), and splitting `routing_guard.py` (row 41).
- Running the pooled study, and publishing any figure from it (row 19).
