# transcript-analysis.py reference: cost over time

These subcommands measure spend over calendar periods: week by week, in a retained weekly ledger, and for a chosen date range.

[`transcript-analysis.md`](transcript-analysis.md) holds the index of which file has each subcommand, and the shared rules, which include scope and publication safety.

## cost-trend

**Purpose.** Per-ISO-week dollar spend, Opus-family share, and `>=200k` context-bucket share — the standing week-over-week view neither `cost` (a single-window snapshot) nor `audit-routing` provides on its own. Reuses `cost`'s `_price_turn` pricing and `spend-over-threshold`'s ISO-week bucketing rather than introducing a second date-bucketing convention.

**Flags.**
- `--projects GLOB` — project directory glob (default: `*`)
- `--this-repo` — scope to this repo's worktree project dirs, instead of a machine-wide glob (see `docs/transcript-analysis.md` § "Scoping to this repo: `--this-repo`")
- `--config-dir DIR` — additional Claude Code config directory to scan (repeatable), on top of the default corpus already described in `docs/transcript-analysis.md` § "Corpus scope: the declared-roots file". Each extra must contain its own `projects/` subdirectory or the run is rejected. Composes with `--this-repo` the same way `cost`'s own `--config-dir` does. Roots resolve via the same `_resolve_cost_roots` funnel `cost` uses (not the generic single-root resolver every other subcommand uses), so the same per-root scan-summary and zero-scope `WARNING` lines `cost` prints also print here. `--config-dir` sums every declared root into the same single weekly table, rather than producing a per-account-per-week matrix.

No `--redact` flag: like `spend-over-threshold`, this subcommand's output (week / $ / context-share % / Opus-share %) is aggregate-only and names no per-session or per-project field.

Its table is not a publication instrument at any scope (`docs/private-project-redaction.md` § "This repository, one account"), and a table that covers more than this repository on one account is not published at all (`docs/private-project-redaction.md` § "A wider corpus goes to the owner, never into a public artifact").

**Sample output.**
```
Week                              $  Context%   Opus%
-----------------------------------------------------
2026-W30                   1,695.42     49.0%   23.0%
2026-W31                   5,419.44     62.0%   14.7%
2026-W32 (partial)         2,385.73     61.0%   13.6%
```

The most recent bucket is very likely a partial week — it is labeled `(partial)` explicitly rather than presented as a complete week's total, so it doesn't misread as a real week-over-week drop once history is only a few weeks deep.

A turn whose model ID has no pricing-table entry is excluded from every week's totals and counted separately — a `(N unpriced turns / M tokens excluded from priced spend)` line appears under the table whenever the window contains one, mirroring `audit-routing`'s unpriced-turns convention.

**When to reach for it.** Answer "is spend climbing week over week, and is the composition (Opus share, long-context share) shifting" as a standing instrument, rather than re-running `cost --since 30d` by hand and eyeballing the delta against a stale snapshot.

---

## cost-ledger

**Purpose.** Read or append a local, per-account ledger file (`$CLAUDE_CONFIG_DIR/cost-ledger.md` by default, overridable via `COST_LEDGER_PATH`) of weekly cost/efficiency figures — the retention `cost-trend` can't provide on its own, since Claude Code deletes the transcripts `cost-trend` re-derives every week from. See `docs/cost-ledger.md` for the row schema and `.claude/plans/cost-trend-ledger.md` for the full design rationale.

**Flags.**
- `--projects GLOB` / `--this-repo` — project directory scope (see `docs/transcript-analysis.md` § "Scoping to this repo: `--this-repo`")
- `--record` — append the current ISO week's row instead of reading. Requires the `cost_ledger_recording` config key (`config-get.sh cost_ledger_recording` exits 0 — see [`docs/config-file.md`](config-file.md)).
- `--force` — with `--record`, overwrite an existing row for the same (week, machine) pair instead of refusing.
- `--note TEXT` — free-text note for `--record`'s row (what changed in the workflow this week). Must not contain `|` or a newline.

**Default (read) output.** Every row currently in the ledger file, followed by any ISO week present in the scanned transcripts, archived ones included (see `docs/transcript-analysis.md` § "Archived transcripts"), that no row (for any machine) has captured yet — the gap between "recorded" and "still recoverable."

**`--record`'s row.** `usd`/`context_pct`/`opus_pct`/`ge200k_pct` reuse `cost.compute_cost_trend_data`, the per-week accumulation behind `cost-trend`'s own report. `context_pct` and `ge200k_pct` are two distinct metrics, not one under two names: `context_pct` is the context-class (cache read plus both cache-write tiers) dollar share of the week's spend, while `ge200k_pct` is the dollar share of turns whose context crossed the >=200k bucket — the same figure `cost-trend`'s own printed "Context%" column has always shown. `denials` and `reviewer_gap_pp` are windowed to the current ISO week's Monday-through-next-Monday UTC boundary via `review-trace --deny-summary`'s and `reviewer-yield`'s own accumulation, scoped to that one week rather than corpus lifetime. See `docs/cost-ledger.md`'s schema table for `reviewer_gap_pp`'s empty and `insufficient` cell values. `--record` also prints `reviewer-yield`'s share and coverage lines to stderr, and `docs/cost-ledger.md` says what an operator does with them.

**Error paths.** `--record` refuses (non-zero exit, writes nothing) on: an empty corpus or a current week with zero priced turns; a malformed ledger file (wrong column count, non-ISO week label, non-numeric cell, an embedded `|`, or an unresolved git merge-conflict marker); an unreadable or malformed `<config-dir>/machine-id` (see `docs/pr-cost.md`'s "Machine identity"); an existing row for the same (week, machine) without `--force`; and a clock-skew mismatch between the corpus's most recent activity and the week the machine's clock resolves as current. The final read-check-write step (re-read the ledger, check for an existing (week, machine) row, write) holds an exclusive lock on a sibling `.lock` file, so two racing `--record` invocations can't both pass the duplicate-row check; the corpus scan that computes the row's values runs unlocked beforehand. Every write goes through a temp-file-then-atomic-replace step with a parse-back verification.

**When to reach for it.** Check the ledger before a workflow change ships, to confirm the baseline week is actually recorded before its transcripts age out — and after, to score the change once enough weeks have accumulated.

---

## period-cost

**Purpose.** Per-PR and per-review Claude Code spend for an inclusive UTC date range, across every repository the active account worked in, grouped by repository and formatted as Slack mrkdwn on stdout. Engineer-facing detail goes to stderr. It calls `gh` and writes nothing to disk. The `period-cost-report` skill wraps it for delivery to a project owner.

**Fit.** The report fits an account whose repositories all belong to one project owner. Nothing removes a repository from the report, and there is no `--owner` filter, so an account that holds more than one owner's work shows all of it.

**Flags.**
- `--since DATE` and `--until DATE` — the inclusive first and last UTC days, each zero-padded `YYYY-MM-DD`. argparse does not require them. `cmd_period_cost` exits 2 when one is missing without `--sample`, when `--sample` is combined with either, when a date is unpadded (`2026-9-1`), when `--since` is after `--until`, and when `--since` is after today's UTC date. Each refusal `cmd_period_cost` raises names the flag and the date form and never echoes the value. argparse's own date check runs first and does echo the value it rejects.
- `--sample` — print the synthetic sample report below and nothing else. It reads no transcript, no config directory, and no environment variable, and it runs no `git`, no `gh`, and no subprocess.

**Fixed scope.** The only root is `<config-dir>/projects` of the active account, and that account's transcript archive is read with it (see `docs/transcript-analysis.md` § "Archived transcripts"). When the config directory is an existing directory, a `HOME` that is unset or not an absolute path exits 2 with the archive's refusal, even when `CLAUDE_CONFIG_DIR` is set. The declared-roots file is never read, and neither is any other account's directory. The subcommand registers no `--this-repo`, `--projects`, or `--config-dir`, so argparse rejects each, and the top-level `--config-dir` is refused with exit 2.
- Every project directory is read: those of removed worktrees, other clones, sessions started in a subdirectory, and sessions started outside any repository. A project directory's name plays no part in grouping, because Claude Code's lossy directory naming cannot identify a repository.
- A missing root, or a root that is not a directory, is an empty live scope. A root that cannot be listed exits 1 with `period-cost: could not list the active account's projects directory -- no report written`.
- Each transcript path is resolved once. A path that resolves outside the resolved root and the account's archive is dropped and counted with the read failures. A path whose resolved form was already read is skipped, so a symlinked transcript is priced once. A path that fails to resolve counts as a read failure. Subagent files are not checked this way.
- No output names the account.
  - The header says "One Claude Code account", stderr says "the active account", and no line prints the config-directory path or its basename.
  - `SCOPE` line 1 says only whether the account came from `CLAUDE_CONFIG_DIR` or the default config directory.
  - A relative `CLAUDE_CONFIG_DIR`, or an unset `HOME` with no `CLAUDE_CONFIG_DIR`, exits 2 with a fixed message that does not print the value.
  - That guarantee covers `period-cost` only. The shared config-directory resolver still names the value in its own error, which other `transcript-analysis.py` subcommands print.
  - One exception: a group name on a host other than github.com prints that host as this machine's `origin` recorded it.
  - For an SSH alias that host is a name from the engineer's own ssh config, so read it for another project's name before sending.

**Repository resolution.** Each record's repository comes from the `origin` of a directory the session recorded, never from a project-directory name or a branch name.
- **Anchor directories.** A main-thread record's anchor is its own `cwd`. A sidechain record's anchor is the `cwd` of the main-thread record at the timeline entry `branch_attribution._timeline_entry` resolves it to, never its own `cwd`, so a subagent dispatched into another repository groups under its dispatcher. When the pre-branch step credits a record's leading default-branch run to a successor branch, the record also gets a successor anchor: the `cwd` of the record where that branch was entered. A `cwd` that is not an absolute path string gives no anchor, and a record with no anchor goes to Repository not determined.
- **The lookup.** For each distinct anchor directory, one `git --no-pager -c safe.bareRepository=explicit -C <directory> remote get-url origin` call runs. A directory that no longer exists but lies at or under a `.claude/worktrees/<name>` segment is read through the main checkout, the path before the last such segment, when that exists. `gh_cli._origin_identity_at` makes the call and vets the answer. A directory in no repository, a directory with no `origin`, and a failed, timed-out, or `OSError`-raising call all give the same result: unresolved.
- **The vetting.** `gh_cli` returns an identity only for a URL of a plain form, with a host of ASCII letters, digits, and hyphens in labels that start and end with a letter or digit, and an owner and name of ASCII letters, digits, `.`, `_`, and `-` holding at least one letter or digit. A credentialed URL such as `https://user:pw@host/project.git`, a relative path, a port, and a transport helper all fail. A username-bearing https remote such as `https://user@host/owner/repo.git` resolves to no repository, so that directory's spend goes to Repository not determined.
- **The hardened call.**
  - `--no-pager` keeps a repository's pager setting unrun.
  - `safe.bareRepository=explicit` keeps a bare-repository layout committed inside an untrusted checkout from being read as a repository.
  - git ignores that setting before 2.38. Below 2.38 such a layout can be read as a repository, so that directory's spend can group under the layout's `origin`.
  - The child's environment drops git's repository-local variables and gh's four token variables.
  - The child puts `HOME` first in `GIT_CEILING_DIRECTORIES` when `HOME` is non-empty, colon-free, and absolute.
  - With that ceiling, a repository at the home directory claims only sessions recorded at the home directory itself. A session in a folder under it goes to Repository not determined.
- **Time and the filesystem.** Each git call has a 10-second limit, and none starts after the run deadline (see "gh behavior"). A directory the deadline cuts off is not checked, and its spend goes to Repository not determined. The existence check on each recorded directory is not time-bounded and assumes the directory sits on a filesystem that answers. A directory on an unreachable network mount can stall the run until the harness kills it, and a terminal run can be interrupted.
- **`git` must be on `PATH`.** Without it the run exits 1 with `period-cost: git is not installed or not on PATH, so no directory's repository can be read -- no report written` and reads no transcript.
- **Topology.** A fork checkout groups under the fork, and its PRs to the upstream repository are not in the fork's list, so that spend lands in the fork's Other row. A renamed repository whose checkouts carry the old and new URLs gives two groups. Resolution reads `origin` at report time, so a recorded path that now holds a different repository groups under its current occupant.

**Branch attribution and its limit.** Each turn's branch comes from the attribution `cost` and the PR-body cost blocks use: the recorded `gitBranch`, a subagent's dispatching session's branch, a session's leading default-branch run credited to its first real branch, and a `HEAD` turn placed by `docs/transcript-analysis-attribution.md` § "Detached-`HEAD` attribution". `period-cost` does not apply the listed-worktree test that the PR-body blocks add for a `HEAD` turn.
- Claude Code's recorded `gitBranch` can lag a move into a new worktree, while `cwd` follows at once. Spend in the new worktree before the recorded branch catches up counts toward the previous branch. That branch's PR row can include it and the new branch's row can miss it, as in their PR-body blocks.
- When one worktree's recorded branch never catches up and a later worktree's does, a leading default-branch run can be credited to the later worktree's branch.
- A stale branch carried into another repository's checkout can join that repository's PR of the same name, but spend never moves into another repository's group.
- Whether the recorded branch also lags after a checkout inside one directory is not known.
- No stdout note marks this spend, and nothing corrects it. This describes behavior that is possible, with no claim about where or how often it occurs.
- A pre-branch-credited record keeps its successor branch only when its own and successor anchors resolve to the same repository. Otherwise the record stays default-branch spend of its own repository, in that repository's Other row, or in Repository not determined when its own directory is unresolved.

**What an Other row holds.** Each class below has a part in the `OTHER BREAKDOWN` notice.
- A repository's Other row, labelled "Work not linked to a listed PR": default-branch, detached, and unbranched spend; leading default-branch spend from sessions whose successor directory did not resolve to this repository; branches with no same-repository PR in the listed PRs, and no-PR branch names; unidentified reviews whose window directory is in this repository; and the PR-candidate branches of a repository whose PR list is unavailable.
- The Repository not determined group's Other row, labelled "Work not linked to a repository": spend from unresolved directories, spend from directories the time limit left unchecked, and records with no recorded directory.

**What groups where.**
- A subagent dispatched into another repository groups under its dispatcher.
- A cross-repository PR never joins a branch, because its head lives in another repository.
- Hosts other than github.com need a stored gh login. An `origin` with an SSH host alias, such as `git@<alias>:owner/repo`, names the alias as its host. gh holds no login for it, so that repository's PR list is unavailable.
- Sessions outside any repository go to Repository not determined.
- An identified review always has its own repository's group, formed if it has no other spend.

**Counts and the period.**
- `SCOPE` and `NO ACTIVITY` report project directories, meaning distinct project-directory names that yielded at least one transcript, so a project directory read both live and from the archive counts once, and transcripts, meaning main session transcripts yielded. Subagent files count as part of their session, and an empty project directory adds to neither count.
- Read failures are reported as a floor, "at least N": the sum of the scan-gap counter's three tags (root, project directory, session file) plus the outside-root drops. A subagent-level read failure increments none of them, so the floor can understate.
- Both days are inclusive UTC days: a turn counts when `since_ts <= ts < until_epoch`, and the header says "(UTC)".
- The period is partial when `until` is today or later, and the header then appends `, partial: through <today>`.

**Stream assignment.** Each session's records are deduplicated by `requestId` (a split run is priced once, at its first member's position), and the branch context, anchor index, and review windows are built from the whole session before any period filter. Every assistant turn with usage then takes one place.
- A turn with no timestamp is counted undated and never priced into a stream.
- A main-thread turn inside a review window takes that window's key. A sidechain turn timestamped inside a window's span takes the key of the first such window.
- Any other turn takes `branch_attribution._attributed_branch`. A turn with no anchor, whatever its branch, goes to Repository not determined. A turn whose branch is `None`, a default branch, `HEAD`, or a `worktree-agent-*` name goes to its anchor's Other row. Any other branch is a PR candidate.
- A turn whose model has no price adds its tokens to that model's unpriced count and adds no dollars.

**Review windows.** A review is a stream of its own, detected from transcripts.
- A window opens on a `Skill` tool_use whose `input.skill` normalizes to `review-pr`, or on a user record whose `<command-name>` tag normalizes to `review-pr`. `input.args` is never read. An invocation before the window has an identity or a finish call continues that window. Any other invocation closes the window and opens a new one.
- The identity comes from the first Bash segment in the window that calls `review-pr-acquire.sh` with an `owner/repo#N` argument: the text after the last `#` must be all ASCII digits, and the text before it a plain owner/repo.
- A finish is a Bash segment that is the bare `review-pr-finish.sh` path and nothing else; a trailing redirect is not detected, so that review is fallback-closed. After the first finish, the window closes at the next fresh user prompt (see `docs/transcript-analysis.md` § "Terms"), the next invocation, or session end.
- A task notification does not close a window, so a finished window can include main-thread and subagent work up to the next human prompt, the next invocation, or session end. A finished window raises no `?` marker or note 3.
- A window that closes without a finish is fallback-closed. Its rows carry the `?` marker and note 3, and the `REVIEW WINDOW FALLBACK` notice lists it.
- The window directory is the `cwd` of the first main-thread record in the window with a valid `cwd`. An identified review's repository is the acquire identity's owner/repo on the window directory's host when that directory resolved to the same owner/repo, and on github.com otherwise. An unidentified review goes to the Other row of its window directory's repository, or to Repository not determined when the window has no directory.
- **The review-pr dependency.** Detection depends on `claude-skills/skills/review-pr/SKILL.md`: its skill name, its acquire invocation, and its zero-argument finish invocation. A drift test in `tests/test_transcript_period_cost.py` reads that file, and `tests/test_review_pr_post.py` pins the finish invocation.

**PR join.** Only a repository with an in-period PR-candidate branch or an in-period review gets a `gh pr list` call; a repository with only Other spend gets none.
- Matching is exact on `headRefName`, among same-repository PRs only. With several matches, the highest number wins, so a branch name reused by a later PR joins the later PR. A default branch, a detached head, and a `worktree-agent-*` name never join. `trunk` is a PR candidate, and this tool does not know a repository's default branch beyond `main`, `master`, and `develop`.
- A candidate with no match goes to its repository's Other row.
- A review's number looks up its title and state in its repository's list, cross-repository PRs included. A number missing from a list that was read, or any review in a repository whose list is unavailable, keeps its `Rev` row titled "(title unavailable)" with a blank status.
- A list whose length reaches the 1000-entry limit fires `PR LIST LIMIT` and note 11: older PRs may be missing, their branches' spend is in that repository's Other row, and reviews of them keep their own rows without a title.
- The payload is validated before use. It must be a list of objects, each with a non-boolean integer `number`, a string `headRefName`, and a boolean `isCrossRepository`. Anything else marks the repository unavailable with the kind `unexpected payload`. A title that is not a string reads "(title unavailable)". A state is lowercased and shown only when it is `open`, `closed`, or `merged`.

**Report format** (stdout, written once after every stderr line).
- **Fixed lines.** The first line starts with `*Claude Code spend, ` and the last line is the list-price caveat in underscores. Line 2 reads `One Claude Code account, <N> repositories, generated <date> (UTC)`, where N counts displayed repository groups, not Repository not determined. With one displayed repository it reads `1 repository`, and with none it reads `no repository identified`.
- **Groups.** One group per resolved repository with a displayed row, ordered by display name (`owner/repo` on github.com, `host/owner/repo` elsewhere), with Repository not determined last. Each group has a bold name line, a code block with the header row and the rows, and an italic subtotal. A blank line precedes every name line and the Total, so a name line never reads as part of the previous group's subtotal. A repository whose PR list is unavailable has ` (PR list unavailable)` after the bold name. A group whose rows all round to $0.00 is omitted and not counted in N.
- **Rows and columns.** PR rows come first by number, then review rows (`Rev #N`) by number, then Other. Column widths come from each group's displayed rows. After the cost come two spaces and a two-character marker slot: `+` first for a PR or review row with priced spend dated outside the period, `?` second for a row a fallback-closed window fed. Other takes `?` but never `+`. Every line is right-stripped.
- **Rounding.** Each row converts through `Decimal(str(dollars))` and rounds half-up to the cent. A row that rounds to $0.00 is omitted, and note 10 says so. A group's subtotal is the sum of its displayed rows and the Total is the sum of the subtotals.
- **Titles.** A title is flattened, backticks become `'`, a review row gets the prefix "Review: ", and a cell over 32 code points becomes its first 31 plus `…`. Width is counted in code points, so wide characters can misalign.
- **Notes**, italic lines after the Total, in this order:
  1. `Each row counts only spend dated within this period.` Whenever a table is shown.
  2. `+ Also has spend outside this period, which is not counted here.` When a displayed row carries `+`.
  3. `? A review's end was not recorded, so a marked row may include later work that belongs to another row.` When a displayed row carries `?`.
  4. The account-scope note. Always.
  5. No live record before a date. When the earliest live record is more than a day after the period starts, or no live record is dated and an archived record falls in the period.
  6. Some session records could not be read. When the read-failure floor is non-zero.
  7. Some usage could not be priced or dated. When a model is unpriced in the period or a turn has no timestamp.
  8. List rates are past their re-verify date. When an in-period priced model's date has passed.
  9. A repository marked PR list unavailable. When a displayed group is unavailable.
  10. Items under half a cent are left out. When a table is shown and a row was omitted.
  11. A repository has more PRs than the report reads. When a displayed group's list reached the limit.
  12. A review row titled "(title unavailable)" is for a PR missing from the list. When such a row is in a group that is not unavailable.
  13. The run's time limit cut short the repository lookup. When a table is shown and a directory was not checked.
  14. The list-price caveat. Always last.
- **No-table variants.** With no displayed row the report keeps its two header lines, then one sentence in place of the groups and Total, then notes 4 to 8 by their triggers, then the caveat. When no usage-bearing turn, priced or not, is dated in the period, the sentence is `No Claude Code usage was found in this period in the sessions this report covers.` When usage is dated in the period but no row reaches a cent, it is `Claude Code usage was found in this period, but no row's priced spend reaches $0.01.`
- **Size.** A row, newline included, is 164 bytes or less when the PR number has at most five digits, the cost is at most `$9,999.99`, and the title is at the title cell cap in 4-byte characters. Nothing bounds a PR number's digits or a repository name's length. Structural overhead for each group is a preceding blank line, a name line, two fences, a header row, and a subtotal line. The Total line also has its own preceding blank line. The harness's Bash tool cuts output above 30,000 bytes to its first 2,000 bytes (see `claude-skills/skills/subagent-delegation/REFERENCES.md`, section "Heavy command output — harness truncation and check-suite sizes"), so an account with many repositories or non-ASCII titles can exceed the cut on stdout alone. Stderr has no fixed bound because notice strings have no length cap, and it adds to the total. A cut result has no caveat line, and the skill then presents nothing.
- **Underscores.** The failure to watch for is a repository name with a leading or trailing underscore in a segment rendering italic and losing its underscores. This is not verified in Slack, and the sample contains no such name, so the first-use check does not exercise it.

**Titles and branch names (documented limitation).** Third-party PR titles on stdout, and branch names on stderr, share the agent's context with the real figures. The code caps the title cell (see the Titles bullet above). It collapses whitespace and deletes control and format characters in titles and in notice strings, and notice strings have no length cap. A branch name in `OTHER BREAKDOWN` is therefore a display form that can differ from the git ref. The skill's prose is the only control on whether the agent acts on that text.

**Notices (stderr).** Each notice line reads `period-cost: <TAG>: <text>` and names no filesystem path. Three kinds of untagged helper line can precede the tagged notices. Printing them does not itself change the report's figures.
- A line starting `period-cost: pr list ... failed (<kind>)` from a failed gh list call. None is printed for `unparseable` or `unexpected payload`. The line usually repeats a `GH UNAVAILABLE` entry, and may have none, because those entries cover only displayed repositories and are capped at 10.
- A `WARNING:` line from a pricing drift check, for usage that disagrees within one request or for subagent spawns with no subagent turns read. It is the signal behind `PRICING INTEGRITY`. The usage-disagreement check interpolates a transcript `requestId` through `repr`, which escapes control characters but does not cap length.
- A `NOTICE: non-contiguous requestId run ...` line from `pricing.dedup_turns_by_request_id`. It records a decision on how records merge into priced turns. It is printed at most once per decision kind per run. It also interpolates a `repr`-escaped `requestId`.

The tags, with the skill's action for each:
- `SCOPE` — always, up to four lines: the account source; the counts and the read-failure floor; the resolved repositories with the unresolved, not-checked, and no-directory counts; and, when a table is shown, `Unlinked: $X of $Total (P%) is in Other rows or Repository not determined.`
- `SHARING` — always. The report names the account's repositories, PRs, titles, and spend; share it privately, only with the owner of those repositories.
- `COVERAGE WARNING` — the earliest live record is more than a day after the period starts, or no live record is dated and an archived record falls in the period, which dates it the day after `--until` for any window length. Any archived spend before its date is counted. Retention may have deleted older transcripts, or the account was quiet.
- `NO ACTIVITY` — only with the first no-table variant. It tells zero transcripts apart from transcripts with no dated in-period usage and repeats the counts. The skill holds before any fence.
- `EXCLUDED SPEND` — an in-period model with no price (named with its token count; an empty model id reads `(no model field)`) or turns with no timestamp (counted).
- `STALE PRICING` — in-period priced models whose re-verify date has passed. Note 8 gives the earliest.
- `PRICING INTEGRITY` — a transcript-format canary fired. The skill holds before any fence.
- `REVIEW WINDOW FALLBACK` — one line per fallback-closed window with in-period dollars (start date, close kind, group, row label, dollars), capped at 10.
- `GH UNAVAILABLE` — one line per displayed unavailable repository (name, kind, action), capped at 10. The verbatim action text for each kind is in `_GH_UNAVAILABLE_ACTIONS` in `period_cost.py`. The kinds:
  - `auth` — gh refused the host's login. The action covers logging in again and the token-variable caveats described under "Stored logins".
  - `no working login` — gh reports no working login for a host named by a directory's `origin` remote, or the host was unreachable. A real host needs a login. For an SSH alias no login helps, and its PR spend stays under Other.
  - `gh missing` — gh is not installed or not on `PATH`.
  - `rate_limit` — gh reported a rate limit, an HTTP 429, or an HTTP 403. A 403 can also be a permission refusal. A re-run helps only after a rate limit resets.
  - `network` — gh's login check or list call failed in a way this tool does not classify further, such as a timeout or a missing or unreachable repository. A re-run helps only after a transient failure.
  - `time budget` — the run's time budget ended first, so a re-run will likely repeat the same scan.
  - `host_mismatch` — gh's `GH_HOST` setting conflicts with the host. Re-run with `GH_HOST` unset.
  - `unparseable` (empty output included) and `unexpected payload` — report it.
  - A marked report is sendable for `rate_limit`, `network`, and `time budget`.
- `PR LIST LIMIT` — each repository whose list reached the limit.
- `OTHER BREAKDOWN` — per repository: each unlinked branch by its flattened name with its dollars (capped at 10), the default-branch figure, the moved-on figure, the unidentified-review start dates, and an unavailable repository's unjoined candidate spend. For Repository not determined: the unresolved-directory, not-checked-directory, and no-directory counts with their dollars.

The skill puts every re-run-or-continue notice to the engineer before any fence, and relays the remaining notices, all sendable as is.

**Presentation and `--sample`.** The skill shows the report inside a four-backtick fence so the report's own triple-backtick blocks survive, and the engineer copies it from the chat into Slack. `--sample` prints the same text as the sample at the end of this section, so the skill's first-use check goes through the same Bash result, chat fence, and copy path as a real report.

**gh behavior.**
- **One attempt, no preflight.** Each list call makes one attempt: a re-run costs one local scan. github.com repositories are listed directly, with no auth preflight, and every call passes a host-qualified `--repo`.
- **Stored logins.**
  - `gh help environment` says `GH_TOKEN` and `GITHUB_TOKEN` apply to github.com and subdomains of `ghe.com` and take precedence over stored credentials. It says `GH_ENTERPRISE_TOKEN` and `GITHUB_ENTERPRISE_TOKEN` apply to GitHub Enterprise Server hosts, and it states precedence over stored credentials only for `GH_TOKEN` and `GITHUB_TOKEN`.
  - For a host other than github.com, `gh auth status --hostname <host>` runs once with those four variables removed from its environment, so it sees stored logins only. An ambient token never makes a host with no stored login pass, and a failing check makes no list call.
  - For a host other than github.com, the list call runs without the four token variables, so an ambient token never reaches that host. gh uses the stored login it selects for that host. The tool neither names nor verifies that account, and it may be a different or broader account than an ambient token.
  - For github.com, the list call keeps the four variables, so a set `GH_TOKEN` or `GITHUB_TOKEN` goes to github.com whatever host issued it.
  - A non-zero exit marks that host's repositories `no working login`: a host gh holds no login for, a stored login gh reports as failing, and an SSH alias no login can serve. A timeout or `OSError` marks them `network`. Neither makes a list call.
  - No other check gates a host, so `localhost` and a bare IP address are listed exactly when this check passes.
- **Failures.**
  - A failure marks only its repository unavailable, and the run still exits 0.
  - The kinds come from one table: `auth`, `host_mismatch`, `rate_limit`, `network`, `unparseable`, plus `unexpected payload`, `no working login`, `gh missing`, and `time budget`.
  - gh's raw stderr is never echoed.
  - `_classify_gh_error` pattern-matches gh's stderr, so it labels a not-found repository as `network` and any `http 403` as `rate_limit`.
  - An older gh that rejects an unknown `--json` field is also `network`, and with one attempt that marks the repository unavailable on every run.
- **The run deadline.** `_RUN_DEADLINE_S` is 480 seconds from the start of the command: the 600-second foreground ceiling, less one in-flight bulk list call (90 seconds) and 30 seconds for assembly, rendering, and interpreter start. No git or gh call starts after it. Past it, remaining directories are not checked and remaining repositories are `time budget`.
- **Wall time.** The run's time has three parts. The transcript scan is not time-bounded: its time grows with the account's transcript volume and has not been measured. The git calls take up to 10 seconds per distinct directory, and the gh calls up to 30 seconds per host other than github.com and up to 90 seconds per listed repository. The deadline cuts off the git and gh calls only. A scan that alone outlasts the ceiling is killed with nothing written, and so is a run whose existence check blocks on a recorded directory.
- **Field compatibility.** The `--json` fields (`number`, `title`, `state`, `headRefName`, `isCrossRepository`) were checked against the field list of gh 2.101.0.

**Run-time reads.** Transcripts under `<config-dir>/projects`, and the account's archived transcripts (see `docs/transcript-analysis.md` § "Archived transcripts"); `git remote get-url origin` in each recorded directory; `gh auth status` per host other than github.com; and `gh pr list` per repository. The command reads `CLAUDE_CONFIG_DIR`, `HOME`, and `GIT_CEILING_DIRECTORIES`, and the clock. It writes nothing to disk.

**How a PR's row differs from its PR-body block.** A PR's row matches its `pr-cost-section.sh` block when one period covers the whole PR, apart from these differences. The block has no date window and no review carve-out, while a review's spend here goes to its own `Rev` row rather than to a branch. The block reads the directories `--this-repo` admits (see `docs/transcript-analysis.md` § "Scoping to this repo: `--this-repo`" for the rule and its over-inclusions), while this report reads every recorded directory. The two differ for removed worktrees outside `<main>/.claude/worktrees/`, for sessions started in a subdirectory the block does not admit, and for a foreign clone or prefix lookalike that the block's scope admits. And a session's leading default-branch spend whose successor directory did not resolve to the same repository stays in the first repository's Other row here. In a session filed above the repository, the block drops each record whose `cwd` is outside the repository's worktrees before it attributes branches, while this report keeps every record and groups a subagent by its dispatcher's `cwd`. The block also credits a `HEAD` turn only when it ran at or under a listed worktree, and in a session filed above the repository it matches subagent records against in-repository main-thread records only (see `docs/transcript-analysis-attribution.md` § "Detached-`HEAD` attribution").

**Retention and cadence.** Claude Code deletes transcripts after `cleanupPeriodDays` (default 30 days), and spend in a deleted transcript that the branch-records archive does not hold cannot be recovered (see `docs/transcript-analysis.md` § "Archived transcripts"; `period-cost` reads every archived project directory). If retention counts days from a transcript's last activity, the first day of a 31-day month can be gone by that month's last day at the default. For a complete monthly report, raise `cleanupPeriodDays` before the month starts, so it covers the period plus the days until the run. Raising it keeps every session transcript of the account on disk for longer, not only what this report reads. Two alternatives add no retention. One is to run on the period's final day, and the header then says partial. The other is to run per week and keep the figures in the engineer's own terminal. A single surviving live record from before the period silences COVERAGE WARNING, so no warning is not proof of complete coverage. Only the engineer changes the setting, never the agent.

**Sharing boundary (documented limitation).** Running the report through the skill puts the real figures in the agent's context and the account's transcript, and the skill's prose is the only control that applies to every later action in that session. `deny-private-project-refs.sh` guards only the text of commits, PRs, issues, and mutating `gh api` calls. Its opt-in blocklist matches only names the engineer has listed, and its always-on scans match only the shapes `docs/private-project-redaction.md` § "The three scans" names. It covers no other route, such as a file write or a post through another tool, and none of its scans looks for dollar figures. Running `period-cost` in a terminal keeps the figures out of the session.

**Sample.** This synthetic report is also the golden output of `--sample`, and a test compares the two byte for byte:

````
*Claude Code spend, 2026-09-01 to 2026-09-30 (UTC)*
One Claude Code account, 2 repositories, generated 2026-10-02 (UTC)

*acme/billing-api*
```
PR       Title                            Status    Cost
#57      Retry failed webhook deliveries  open    $12.40
Rev #61  Review: Ledger export            merged   $3.05
Other    Work not linked to a listed PR            $1.10
```
_Subtotal: $16.55_

*acme/widgets*
```
PR        Title                           Status    Cost
#142      Add invoice export              merged  $38.20  +
#151      Rate-limit @channel alerts      open    $21.70
Rev #139  Review: Onboarding flow         merged   $4.10
Other     Work not linked to a listed PR           $0.85
```
_Subtotal: $64.85_

*Repository not determined*
```
PR     Title                            Status   Cost
Other  Work not linked to a repository          $0.40
```
_Subtotal: $0.40_

*Total: $81.80*
_Each row counts only spend dated within this period._
_+ Also has spend outside this period, which is not counted here._
_Counts one Claude Code account's spend across every repository its sessions worked in. Other accounts and other people's work are not included._
_Computed locally at API list price — this is a compute estimate, not an invoice, and may not match what your plan or contract actually bills._
````

**When to reach for it.** To send a project owner a per-period account of Claude Code spend by repository, PR, and review. For per-PR dollars of one repository's merged PRs use `pr-cost`; for one branch's dollars use `cost --branches`.
