# transcript-analysis.py reference: session activity

These subcommands measure what sessions did: turns and time per branch, delegation, skill use, test-run sequences, correction signals, PR mapping, and the shape of routing and tool calls.

[`transcript-analysis.md`](transcript-analysis.md) holds the index of subcommand sections by file, and the shared rules, which include scope and publication safety. Treat the output of a command in this file as unredacted and not for publication unless its section says otherwise.

## buckets

**Purpose.** Show assistant-turn counts bucketed by git branch × model family, with session count and date range.

**Flags.**
- `--projects GLOB` — project directory glob (default: `*`, all projects)
- `--this-repo` — scope to this repo's worktree project dirs, in every declared account unless a top-level `--config-dir` names one (see `docs/transcript-analysis.md` § "Scoping to this repo: `--this-repo`")
- `--all-accounts` — read every account `~/.claude/transcript-config-dirs` declares, not the active account's alone. The output is not for publication (see `docs/transcript-analysis.md` § "Corpus scope: the declared-roots file").
- `--branches B1,B2,...` — filter to specific branches (default: all). Attribution follows the "Subagent attribution", "Detached-`HEAD` attribution" and "Pre-branch default-branch attribution" blocks in `docs/transcript-analysis-attribution.md`. Only a sidechain record that sits inline in a main transcript file reaches `buckets`; the Sess and turn counts come from main-thread records.

**Sample output.**
```
BUCKETS SOURCES (this repo (N project dirs: L live, U unlisted); 1 root (no ~/.claude/transcript-config-dirs declared))
Branch                                   Proj  Sess   Total   Opus  Sonnet  Haiku  Other  Date range
-----------------------------------------------------------------------------------------------------------------
GH-333/audit-routing-samples-subcommand     1     2     237     78     159      0      0  2026-05-26..2026-05-28
GH-315/audit-routing-shape                  1     5     375     45     330      0      0  2026-05-26..2026-05-26
add-actionlint-pr-gate                      2     5     444      0     444      0      0  2026-05-25..2026-05-26
HEAD                                        6   401    3664   1261    2278    120      5  2026-04-23..2026-05-28
```

`Proj` is the count of distinct project directories contributing to that row.

- A repo's linked-worktree directories collapse into its main checkout's slug first, so a
  branch worked in both still shows `Proj == 1`.
- A session started in a repo subdirectory gets its own project-dir slug that does not
  collapse into the main repo's slug, so it counts as a second project even though it's the
  same repo.
- A pooled row (several repos sharing a branch name, `main` being the usual case) shows
  `Proj > 1`; scoping with `--this-repo` or a narrower `--projects` glob collapses it back to
  `1`. For a pooled row, the Total/Opus/Sonnet/Haiku/Other numbers sum across unrelated repos
  with no way to decompose them from the table, so only the `Proj` count is meaningful.

**When to reach for it.** Survey all branches and spot which ones used which models. Usually the first command to run on any transcript analysis session.

---

## fail-seq

**Purpose.** Emit the ordered sequence of test-failure counts per branch/model to distinguish convergent debugging (spike then zeros) from thrashing (sustained oscillation).

**Flags.**
- `--branches B1,B2,...` *(required)* — branches to analyze. Attribution follows the "Detached-`HEAD` attribution" and "Pre-branch default-branch attribution" blocks in `docs/transcript-analysis-attribution.md`. The pending test-run pairing still resets on a literal `gitBranch` change, so a test run issued on the last default-branch record is not paired with a result recorded after the switch.
- `--projects GLOB` — project directory glob (default: `*`)
- `--this-repo` — scope to this repo's worktree project dirs, instead of a machine-wide glob (see `docs/transcript-analysis.md` § "Scoping to this repo: `--this-repo`")

**Sample output.**
```
### my-feature-branch
Total runs: 12  Failing: 3 (25.0%)  Longest consecutive-failing streak: 2
  opus    : 8 runs, 2 failing (25.0%)
  sonnet  : 4 runs, 1 failing (25.0%)
Sequence: 0 0 5 0 0 0 3 0 0 0 0 0
```

- **Convergent** (expected): a spike followed by zeros — the root-cause fix lands and holds.
- **Thrashing** (flag for review): oscillation like `8 6 9 7 8` with no sustained run of zeros.
- The `longest consecutive-failing streak` is the load-bearing metric. A streak of 5+ warrants a closer look.

**When to reach for it.** After a branch completes: verify the debugging loop converged. Compare two branches side by side with a comma-separated `--branches` list.

**Limit.** Check the runs in the transcript before reading a sequence as convergence or a streak as thrashing. Checks whose output goes to a file skew the sequence. `claude/.claude/CLAUDE.md` § "Working Style" tells agents to send it there.

- A failing run whose output went to a file reads as 0.
- Each later Bash search of a log whose path names the test runner as a whole word, such as `pytest.log`, counts as its own run. One failing run searched twice can print `0 1 1`, a streak of 2.

---

## struggle

**Purpose.** Count correction and frustration signal phrases in user turns, split by model, to surface whether one model generated more rework prompts.

**Flags.**
- `--branches B1,B2,...` — filter to specific branches (default: all). Attribution follows the "Detached-`HEAD` attribution" and "Pre-branch default-branch attribution" blocks in `docs/transcript-analysis-attribution.md`.
- `--projects GLOB` — project directory glob (default: `*`)
- `--this-repo` — scope to this repo's worktree project dirs, in every declared account unless a top-level `--config-dir` names one (see `docs/transcript-analysis.md` § "Scoping to this repo: `--this-repo`")
- `--all-accounts` — read every account `~/.claude/transcript-config-dirs` declares, not the active account's alone. The output is not for publication (see `docs/transcript-analysis.md` § "Corpus scope: the declared-roots file").

**Sample output.**
```
Branch                          Opus  Sonnet  Haiku  Other  Unknown
---------------------------------------------------------------------
some-feature-branch                1       3      0      0        0
another-branch                     0       2      0      0        0
```

Each cell is the count of signal phrases ("no, that's wrong", "stop doing", "you misunderstood", etc.) in user turns that follow an assistant turn from that model family.

Text inside a `<task-notification>` envelope is excluded from matching, because it's the harness's forwarded summary of a finished background task or subagent, not user input.

**When to reach for it.** A/B model comparison: run on two branches worked with different models to see if one generated more correction prompts. One or two branches per model is directional, not controlled.

---

## duration

**Purpose.** Decompose branch time into active work spans versus idle gaps.

**Flags.**
- `--branches B1,B2,...` — filter to specific branches (default: all). Attribution follows the "Subagent attribution", "Detached-`HEAD` attribution" and "Pre-branch default-branch attribution" blocks in `docs/transcript-analysis-attribution.md`. Span and Active include a session's leading default-branch records once they count toward the branch it enters.
- `--projects GLOB` — project directory glob (default: `*`)
- `--this-repo` — scope to this repo's worktree project dirs, in every declared account unless a top-level `--config-dir` names one (see `docs/transcript-analysis.md` § "Scoping to this repo: `--this-repo`")
- `--all-accounts` — read every account `~/.claude/transcript-config-dirs` declares, not the active account's alone. The output is not for publication (see `docs/transcript-analysis.md` § "Corpus scope: the declared-roots file").
- `--gap-minutes N` — threshold (in minutes) for classifying an inter-turn gap as idle (default: 30)

**Sample output.**
```
Branch                                    Span(min) Active(min)  Idle(min)    Bursts  GapMin
-----------------------------------------------------------------------------------------------
GH-333/audit-routing-samples-subcommand        1553         112       1442         5      30
```

**What `Bursts` counts.** It is `len(idle_gaps) + 1` — the number of contiguous activity bursts separated by an idle gap longer than `--gap-minutes`:
- One burst can span several session files (a continuation with no idle gap between consecutive files' timestamps).
- One session file can itself span several bursts (a long idle pause mid-session).

**When to reach for it.** Estimate how many hours were actually spent on a branch, stripping calendar time. Use `Active(min)`, not `Span(min)` — the span is wall-clock dominated by idle gaps.

---

## subagents

**Purpose.** Show `isSidechain` (subagent) versus main-thread turn counts per branch, split by model family, plus total tool-result bytes per thread — and a second table breaking those same bytes down by the tool name that produced them.

**Flags.**
- `--branches B1,B2,...` — filter to specific branches (default: all). Attribution follows the "Subagent attribution", "Detached-`HEAD` attribution" and "Pre-branch default-branch attribution" blocks in `docs/transcript-analysis-attribution.md`.
- `--projects GLOB` — project directory glob (default: `*`)
- `--this-repo` — scope to this repo's worktree project dirs, instead of a machine-wide glob (see `docs/transcript-analysis.md` § "Scoping to this repo: `--this-repo`")
- `--since Nd` — limit both tables to records with timestamp in the last N days (e.g. `35d`). Never narrows the corpus-wide spawn/sidechain-turn counters that feed the format-drift warning — a narrow window can't manufacture a false warning.
- `--config-dir DIR` — additional Claude Code config directory to scan (repeatable), same contract as `cost`'s own `--config-dir` (see `docs/transcript-analysis-cost.md` § "cost"):
  - The default resolved config dir is always scanned first; each extra directory must contain its own `projects/` subdirectory.
  - Unlike `cost`, there is no `--no-redact` escape hatch here — under more than one root, branch names are always redacted (`account-<K>/branch-<N>`, stable only within one run), and `DO NOT PUBLISH` prints on stdout and stderr.
  - **Except** under `--this-repo` (see `docs/transcript-analysis.md` § "Scoping to this repo: `--this-repo`", its last paragraph, for why it isn't refused together with `--config-dir`), a branch prints raw as `account-<K>/<branch>` when a main-thread `assistant` or `user` record carried that same (root, branch) pair anywhere in the corpus (not narrowed by `--since`); any other branch, such as one only a main-thread record of another type carried, stays opaque. The printed branch is the attributed branch, so a subagent's turns print under its dispatching main-thread branch, and, provided its records carry the `isSidechain` flag, every printed branch was recorded by a main-thread record.
  - `--this-repo`'s raw disclosure applies to every directory `--this-repo` admits for the invoking CWD, not specifically to this repo's own worktrees (see `docs/transcript-analysis.md` § "Scoping to this repo: `--this-repo`" for the rule and its over-inclusions).
  - Every `mcp__<server>__<tool>` tool name in the byte-by-tool table collapses into one `mcp__*` row regardless of root count — an MCP server name is a per-account integration identifier, not just a multi-root concern.

The top-level `--config-dir PATH` flag (placed before the subcommand name) is refused for `subagents`, the same way it already was for `cost` and `context-distribution` — use the subcommand's own repeatable `--config-dir DIR` instead. This is a breaking change for any prior invocation of the form `transcript-analysis.py --config-dir PATH subagents ...`.

**Sample output.**
```
Branch                                   Thread       Opus  Sonnet  Haiku  Other              Bytes
---------------------------------------------------------------------------------------------------
GH-333/audit-routing-samples-subcommand  main           78     159      0      0            412,880
GH-333/audit-routing-samples-subcommand  sidechain       0      78      0      0            896,120

Branch                                   Side       Tool                             Bytes
--------------------------------------------------------------------------------------------
GH-333/audit-routing-samples-subcommand  main       Read                            301,220
                                          sidechain  Bash                            640,004
                                          sidechain  mcp__*                          120,050
```

Byte totals are aggregate-only: no tool-result content, file paths, session IDs, or cwd are ever printed. There is no per-byte dollar model — this is an un-dollar-weighted signal for where verbose tool output accumulates, not a cost figure.

**Turn counts here and in `cost` use different denominators.** `subagents` counts every dedup-surviving assistant record, while `cost` additionally requires a `usage` block, so `subagents`'s total can legitimately exceed `cost`'s for the same scope without either being a bug.

**When to reach for it.** Understand how much work was delegated versus inline. Compare against `subagent-mix` for a breakdown of what *kind* of subagents were spawned.

---

## subagent-mix

**Purpose.** Show per-branch subagent spawn type counts and code/plan/ready-for-review review-skill spawn counts, plus a second table breaking each `agentType`'s dispatches down by declared, requested, and observed model.

**Flags.**
- `--branches B1,B2,...` — filter to specific branches (default: all). Attribution follows the "Detached-`HEAD` attribution" and "Pre-branch default-branch attribution" blocks in `docs/transcript-analysis-attribution.md`.
- `--projects GLOB` — project directory glob (default: `*`)
- `--this-repo` — scope to this repo's worktree project dirs, instead of a machine-wide glob (see `docs/transcript-analysis.md` § "Scoping to this repo: `--this-repo`")
- `--per-session` — break out by individual session instead of aggregating per branch. Refused when `--config-dir` puts more than one root in scope — a per-session row would join a foreign account's own session-id prefix to its branch name.
- `--since Nd` — limit both tables to records with timestamp in the last N days (e.g. `35d`)
- `--since-date YYYY-MM-DD` / `--until-date YYYY-MM-DD` — closed date range bounding the model-mix table's `Actual$`/`Counterfactual$` columns only, inclusive start / exclusive end (`[since, until)`, UTC day boundaries). Unlike `--since Nd`, this filters at the *sidechain assistant record* level, not the dispatch level: a dispatch whose sidechain straddles the window edge has only its in-window records priced into `Actual$`, never the whole dispatch's dollars just because it started inside the window. Every other column in this table (`Runs`, `Dangling`, `Declared`, `Requested`, `Observed`) keeps `--since Nd`'s existing dispatch-level scope, unaffected by `--since-date`/`--until-date`.
- `--reprice-as MODEL_ID` — re-price that same in-window usage at an alternate model ID via `_price_turn`, adding `Counterfactual$` and `Delta` (`Actual$ − Counterfactual$`, negative when the counterfactual model is pricier) columns. `MODEL_ID` must be one of `_MODEL_BASE_INPUT_RATES`'s keys; an unrecognized value is rejected, listing the valid IDs. A target model priced by prompt length is re-priced per turn, at the tier that turn's own prompt selects.

`Actual$`/`Counterfactual$` follow `cost`'s own conventions for the two failure modes a dollar figure can hide: a turn on a model absent from `_MODEL_BASE_INPUT_RATES` is excluded and surfaced via a `(N unpriced turns / M tokens excluded from priced spend)` footer rather than silently reading as zero-cost, and a priced model past its `_MODEL_RATE_EXPIRES` re-verify-by date prints a `STALE PRICING` banner before the table.
- `--config-dir DIR` — additional Claude Code config directory to scan (repeatable), same contract as `subagents`' own `--config-dir` above: refused together with `--per-session` (see `docs/transcript-analysis.md` § "Scoping to this repo: `--this-repo`", its last paragraph, for why `--this-repo` isn't refused).
  - Branch names **and** `subagent_type` values are always redacted under more than one root (a custom `subagent_type` can name a project-scoped agent definition, the same disclosure risk a branch name carries), and `DO NOT PUBLISH` prints on stdout and stderr.
  - **Except** under `--this-repo`, every branch prints raw as `account-<K>/<branch>` (this table already excludes sidechain records, so no attestation gate is needed the way `subagents` needs one) and a `subagent_type` prints raw as `account-<K>/<type>` only when it is tracked in this repo's own `agents/` tree or is a Claude Code built-in (`general-purpose`, `claude-code-guide`, `Plan`); every other `subagent_type` stays opaque. A copy of the scripts outside the checkout layout (`<root>/claude/.claude/scripts/transcript_analysis/`) allowlists the built-in types alone, as does a failed or timed-out `git` call. `read-cost`, `reviewer-reads`, `cost-counts` and `reviewer-yield --redact` share this allowlist and this fallback.
  - `--this-repo`'s raw disclosure applies to every directory `--this-repo` admits for the invoking CWD, not specifically to this repo's own worktrees (see `docs/transcript-analysis.md` § "Scoping to this repo: `--this-repo`" for the rule and its over-inclusions).
  - The model-mix table's `Declared` column is also resolved from each dispatch's own root — not always this process's own config dir — and both tables aggregate on the raw `(root, branch)` / `(root, subagent_type)` pair, with the redacted or disclosed label computed only at print time, so two accounts' same-named `agentType` never merge into one row.

The top-level `--config-dir PATH` flag (placed before the subcommand name) is refused for `subagent-mix`, the same way it already was for `cost` and `context-distribution` — use the subcommand's own repeatable `--config-dir DIR` instead. This is a breaking change for any prior invocation of the form `transcript-analysis.py --config-dir PATH subagent-mix ...`.

**Sample output.**
```
Branch                                         Sess  Spawns  CR  PR  RR  Top subagent types
------------------------------------------------------------------------------------------------------------------------
GH-333/audit-routing-samples-subcommand           2      11   2   1   2  staff-sdet(4), code-writer(3), check-runner(2), staff-backend-engineer(2)

AgentType                    Runs  Dangling  Declared        Actual$ Requested                      Observed
-----------------------------------------------------------------------------------------------------------
staff-sdet                      4         0  sonnet          $12.40 (none)(4)                      opus(1), sonnet(3)
code-writer                     3         0  sonnet           $2.85 sonnet(3)                      sonnet(3)
```

With `--reprice-as claude-haiku-4-5-20251001` added, each row also carries `Counterfactual$` and `Delta`:
```
AgentType                    Runs  Dangling  Declared        Actual$    Counterfactual$        Delta Requested                      Observed
------------------------------------------------------------------------------------------------------------------------------------------
staff-sdet                      4         0  sonnet          $12.40              $4.13        $8.27 (none)(4)                      opus(1), sonnet(3)
```

Columns: `CR` = `/code-review` spawns, `PR` = `/plan-review` spawns, `RR` = `/ready-for-review` spawns. In the model-mix table, `Runs` counts dispatches with a readable `subagents/*.meta.json` **and** a readable sibling `.jsonl` — a dangling pair (meta.json present, `.jsonl` missing or unreadable) is excluded from `Runs` and counted under `Dangling` instead. `Declared` is the frontmatter `model:` pin from `config_dir()/agents/<agentType>.md`, or `built-in` when no on-disk agent file exists (e.g. `general-purpose`, `claude-code-guide`, `Plan`). `Requested` is `meta.json`'s own `model` key, bucketed under `(none)` when absent. `Observed` is the modal real model ID across the dispatch's own sidechain — two distinct real model IDs report the literal `mixed` bucket rather than collapsing to one family, and a sidechain whose only recorded model is `<synthetic>` resolves to `other`, never counted as a pin violation. `Actual$` sums `_price_turn`'s own per-class dollars over each matched dispatch's sidechain, scoped to `--since-date`/`--until-date` when given (unbounded otherwise) — a dispatch with no priced usage in scope (a synthetic-only sidechain, or a fully out-of-window one) renders `$0.00`, never a crash or a blank cell.

**When to reach for it.** Audit which reviewer agents fired on a branch, or compare how delegation patterns differ across branches. The tool recognizes `check-runner` in historical session data — the agent is retired (2026-06-23) but historical transcript entries remain valid corpus inputs. Use the model-mix table to spot a pinned agent (e.g. `Explore`) whose `Observed` column still shows Opus despite a `sonnet` `Declared` pin — then reach for `--since-date`/`--until-date --reprice-as` to put an actual dollar figure on what that Opus-vs-declared-pin gap cost over a specific window, and what it would have cost at the declared pin instead.

---

## pr-link

**Purpose.** Map branches to GitHub PRs and pull per-PR comment counts. Requires `gh` and network access.

**Flags.**
- `--repo OWNER/REPO` — GitHub repository. Default: parsed from this checkout's `origin` remote, with a GitHub Enterprise origin host-qualified so `gh` reaches the right host. With no usable `origin` and no `--repo`, the command exits 1 with a one-line error naming `--repo`. Supplying `--repo` explicitly does not host-qualify the `gh api` comment-count calls the way the auto-derived path does
- `--branches B1,B2,...` *(required)* — branches to look up. Attribution follows the "Detached-`HEAD` attribution" and "Pre-branch default-branch attribution" blocks in `docs/transcript-analysis-attribution.md`.
- `--author LOGIN` — filter comment counts to one GitHub login
- `--projects GLOB` — project directory glob (default: `*`)
- `--this-repo` — scope to this repo's worktree project dirs, instead of a machine-wide glob (see `docs/transcript-analysis.md` § "Scoping to this repo: `--this-repo`")

**Sample output.**
```
Branch                                 PR   Opus  Sonnet  IssueCmt  ReviewCmt
--------------------------------------------------------------------------------
feat-TICKET-101                        42     18       0         3          2
feat-TICKET-202                      none      0       5         —          —
```

**Failure diagnostics.** A failed `gh` call keeps the table cell as `gh-err` (`PR` lookup) or `-1` (comment counts) and prints one `pr-link:` line per failure on stderr naming the branch and one of these failure kinds:

- `auth`
- `host_mismatch`
- `rate_limit`
- `timeout`
- `gh not found`
- `unparseable gh output` (empty `gh pr list` output included)
- `network or unrecognized` (the catch-all, which includes a wrong repo slug)

Each label is this module's own classification of `gh`'s stderr, not `gh`'s own vocabulary. The raw stderr is never echoed, because it can repeat the queried repo verbatim. `pr-link` does not retry a failed call.

**When to reach for it.** After a set of branches lands: measure review engagement per branch or filter to one author's comments to count their review activity.

---

## skill-pair

**Purpose.** Measure the pairing rate between two skills — how often the follower fires in the same session as the leader — bucketed by ISO week.

**Positional args.**
- `LEADER` — leading skill name (exact match on `input.skill`)
- `FOLLOWER` — following skill name (exact match on `input.skill`)

**Flags.**
- `--projects GLOB` — project directory glob (default: `*`)
- `--this-repo` — scope to this repo's worktree project dirs, instead of a machine-wide glob (see `docs/transcript-analysis.md` § "Scoping to this repo: `--this-repo`")
- `--exclude-projects GLOB` — skip project dirs matching this glob
- `--branches B1,B2,...` — filter to specific branches. Attribution follows the "Subagent attribution", "Detached-`HEAD` attribution" and "Pre-branch default-branch attribution" blocks in `docs/transcript-analysis-attribution.md`.

**Sample output.**
```
Bin         Lead  Main  Side   Pair%
-------     ----  ----  ----   -----
2026-W18      39    18     0   46.2%
2026-W19     108    56     0   51.9%
2026-W20     149    95     0   63.8%
2026-W21     161   113     0   70.2%
```

`Lead` = sessions where the leader fired. `Main` = of those, sessions where the follower also fired on the main thread. `Pair%` = `Main / Lead`.

**When to reach for it.** Track whether a skill pairing (e.g. `code-review` → `ready-for-review`) is gaining compliance over time, or measure the effect of a new convention.

---

## skill-invocation

**Purpose.** Per-skill invocation-source tally for a scoped set of projects (this repo by default), split into three buckets: `top-level` (description-triggered Skill tool_use on a main-thread turn with no parent skill active), `routed` (Skill tool_use fired while another skill's body was active — `attributionSkill` is non-empty), and `user-slash` (user record containing `<command-name>/skillname</command-name>`, the `/slash` invocation path). The classification summary at the bottom identifies routed-only candidates (name-only eligible) and slash-only candidates (disable-model-invocation eligible) for skill-description budget analysis.

**Scope defaults to this repo.** With `--projects` unset, the read takes the `--this-repo` scope (see `docs/transcript-analysis.md` § "Scoping to this repo: `--this-repo`" for what it admits and what its over-inclusions add to output), derived from `git worktree list`. This is a minimization control: it keeps other projects' sessions out of the read, and skill names on the machine can themselves be private-project identifiers. A default run still pools every declared account unless a top-level `--config-dir` names one. No run of this command is a publication instrument (see `docs/transcript-analysis-attribution.md` § "Limits"). `--include-subagents` weakens this bound; see its flag bullet below. It fails closed (error, no output) rather than falling back to a machine-wide read if the repo scope cannot be derived. Passing an explicit `--projects` glob is an escape hatch for corpus analysis — the output is then no longer scoped to this repo. The header labels that state as `explicit --projects (not repo-scoped)` rather than interpolating the glob, so the glob itself never reaches stdout; `review-trace`, whose scope label is the glob, differs here.

**Flags.**
- `--projects GLOB` — project directory glob. Default: the `--this-repo` scope (see `docs/transcript-analysis.md` § "Scoping to this repo: `--this-repo`" for what it admits, and the `--include-subagents` bullet below for that flag), read across every declared account unless a top-level `--config-dir` names one. An explicit glob is the escape hatch (not repo-scoped) and reads one account unless `--all-accounts` is passed.
- `--this-repo` — explicit no-op: `skill-invocation` already defaults to the `--this-repo` scope. Kept so the flag is uniform across every `--projects` subcommand; mutually exclusive with `--projects` like everywhere else.
- `--all-accounts` — read every account `~/.claude/transcript-config-dirs` declares, not the active account's alone. The output is not for publication (see `docs/transcript-analysis.md` § "Corpus scope: the declared-roots file"). Without `--projects`, the default repo-scoped mode already pools this repo's worktrees from every declared account, so the flag changes nothing there.
- `--branches B1,B2,...` — restrict to the named branches (default: all branches in scope). Attribution follows the "Detached-`HEAD` attribution" and "Pre-branch default-branch attribution" blocks in `docs/transcript-analysis-attribution.md`, and with `--include-subagents` the "Subagent attribution" block there too. Under `--this-repo` it also skips non-matching sessions unparsed, unless the filter lists `?`, as `docs/transcript-analysis-cost.md` § "cost" describes in its `--branches` skip paragraphs.
- `--include-subagents` — also count invocations inside spawned subagents, adding a `thread` column (`main` vs `sidechain`). Off by default so budget analysis stays main-thread-only; the fidelity consumer opts in. Its output can carry another project's skill names, because a subagent file under an in-repo session is read whatever repo the subagent worked in (see also `docs/transcript-analysis-attribution.md` § "Limits").

**Sample output** (default scope — this repo, main thread):
```
SKILL INVOCATION SOURCES (this repo; main thread; 1 root (no ~/.claude/transcript-config-dirs declared))
skill                                    top-level  routed  user-slash    total
--------------------------------------------------------------------------------
code-review                                    207       8           2      217
plan-review                                     91       4           5      100
subagent-delegation                             44       0           0       44
skill-review                                     0      38           1       39
ready-for-review                                 0       3          31       34

ROUTED PAIRS (parent -> child : count)
  code-review -> skill-review : 38

CLASSIFICATION SUMMARY
  Load-bearing (any top-level or slash invocations):
    code-review (207 top, 2 slash)
    plan-review (91 top, 5 slash)
    subagent-delegation (44 top, 0 slash)
    ready-for-review (0 top, 31 slash)
    skill-review (0 top, 1 slash)
  Routed-only candidates (zero top-level and zero slash — name-only eligible):
    (none)
  Slash-only candidates (zero top, zero routed — disable-model-invocation eligible):
    (none)
```

**When to reach for it.** Two consumers. (1) Auditing which skills reach users via description-matching versus only via explicit `/slash` invocation or routing from a parent skill — the classification summary surfaces routed-only candidates (their description never independently fires — name-only conversion saves description-budget tokens) and slash-only candidates (only reach users via explicit command — disable-model-invocation conversion is safe). (2) The `skill-fidelity-reviewer` at `/ready-for-review`, which runs `--branches <branch> --include-subagents` to list every procedure a branch's work committed to, then checks each was executed rather than silently abbreviated.

---

## audit-routing

**Purpose.** Per-turn Opus token breakdown by routing class (`orchestration`, `judgment`, `code-write`, `code-read`, `pure-thinking`, `other`), aggregated across sessions with a price-weighted Sonnet-tier estimate — the dollar-weighted headline, priced via the same `_price_turn` primitive `cost` uses, prints first; the output-token estimate prints below it as a secondary diagnostic.

**Flags.**
- `--projects GLOB` — project directory glob (default: `*`)
- `--this-repo` — scope to this repo's worktree project dirs, in every declared account unless a top-level `--config-dir` names one (see `docs/transcript-analysis.md` § "Scoping to this repo: `--this-repo`")
- `--all-accounts` — read every account `~/.claude/transcript-config-dirs` declares, not the active account's alone. The output is not for publication (see `docs/transcript-analysis.md` § "Corpus scope: the declared-roots file").
- `--since Nd` — limit to the last N days (e.g. `35d`)
- `--top N` — maximum per-session rows to emit (default: 20)
- `--redact` — replace project dir names with anonymized labels (`private-project-1`, `private-project-2`, …); `claude-config` is preserved. Session IDs become `session-N`. The scope header (root count, raw `--projects` value) and all figures are not redacted, so this makes labels safe, not figures; `docs/private-project-redaction.md` § "Publishing a tooling measurement" governs which figures reach a public issue.

**Sample output.**
```
## Opus turn-class breakdown (last 30d)

Session          Proj                     orch  judgment  code-write  code-read  thinking   other   total_out   cache_rd
────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
session-119      private-project-15     23,054       107      31,598     39,045    65,658  60,805     220,267 15,789,467
session-223      private-project-20     23,059         0      36,663     34,271    60,155  62,058     216,206 11,555,870

## Corpus aggregate

Class              Output tokens  Cache read tokens
orchestration          1,935,893         48,688,324
judgment                  10,499          6,247,896
code-write             1,214,689         59,676,399
code-read              1,531,175        165,397,638
pure-thinking          3,226,641        196,674,409
other                  3,505,919        206,850,948
───────────────────────────────────────────────────
total                 11,424,816        683,535,614

Sonnet-tier estimate: 30% of priced Opus spend in this window

Sonnet-tier estimate: 2,745,864 output tokens (secondary diagnostic)
  = 24% of Opus output in this window
```

An Opus turn whose model ID has no pricing-table entry is excluded from the dollar figure and counted separately — a `(N unpriced turns / M tokens excluded from priced spend)` line appears under the dollar headline whenever the window contains one, so a corpus with unpriced Opus turns doesn't silently under-report.

**When to reach for it.** Answer "is Opus spend doing Sonnet-tier code-read/write in parent sessions?" — the dollar-weighted `Sonnet-tier estimate` headline is the number to cite; the token-based line below it is a secondary diagnostic only, since output tokens alone can understate a routing class's true spend share by tens of percentage points relative to its dollar share (cache-read and cache-write dominate real billing). `--redact` makes labels safe, not figures; `docs/private-project-redaction.md` § "Publishing a tooling measurement" governs which figures reach a public artifact.

---

## audit-routing-shape

**Purpose.** Turn-shape distributions for Opus code-read turns across three dimensions: files-Read per turn (D1), code-read streak lengths (D2), and read-then-edit ratio (D3).

**Flags.**
- `--projects GLOB` — project directory glob (default: `*`)
- `--this-repo` — scope to this repo's worktree project dirs, instead of a machine-wide glob (see `docs/transcript-analysis.md` § "Scoping to this repo: `--this-repo`")
- `--since Nd` — limit to the last N days (e.g. `35d`)

**Sample output.**
```
## Opus code-read turn-shape distributions (last 7d)

### D1 — Files Read per turn (code-read turns, outside judgment spans)

Bucket      Turns   Output tokens
─────────────────────────────────
0           1,958       1,750,876
1             549         366,426
2-3             0               0
4-7             1           1,694

### D2 — Code-read streak length

Bucket    Streaks   Output tokens
─────────────────────────────────
1           2,407       2,007,741
2              49         106,950
3-5             1           4,305

### D3 — Read-then-edit ratio (lookahead up to 3 Opus turns)

Case              Turns   Output tokens
───────────────────────────────────────
inline-edit         280         293,110
dispatched           61          62,899
neither           2,167       1,762,987
```

**When to reach for it.** Calibrate delegation-rule strength: D1 shows how many files are read per turn (higher = stronger delegation candidate), D2 shows streak length (longer streaks = more exploration than necessary inline), D3 shows what fraction of code-read turns are immediately followed by an edit (inline-edit) versus dispatched.

---

## audit-routing-samples

**Purpose.** Emit a random sample of Opus code-read turns with prior-user context, recent agent narration, a tool trail, and a next-turn lookahead classification for manual delegation curation.

**Flags.**
- `--projects GLOB` — project directory glob (default: `*`)
- `--this-repo` — scope to this repo's worktree project dirs, in every declared account unless a top-level `--config-dir` names one (see `docs/transcript-analysis.md` § "Scoping to this repo: `--this-repo`")
- `--all-accounts` — read every account `~/.claude/transcript-config-dirs` declares, not the active account's alone. The output is not for publication (see `docs/transcript-analysis.md` § "Corpus scope: the declared-roots file").
- `--since Nd` — limit to the last N days (e.g. `35d`)
- `--sample N` — maximum turns to emit (default: 30)
- `--seed N` — random seed for reproducible sampling
- `--format json|md` — output format: `json` (default, machine-readable array) or `md` (human-readable curation cards with verdict checkboxes)

**Sample output (`--format md`).**
```markdown
## 1/2 — session `abc123` turn 45

**User:**
> Implement the new auth middleware

**Recent agent narration:**
> Reading the existing middleware to understand the shape before writing...

**Recent tool trail:**
- Read: `src/middleware/auth.ts`
- Read: `src/middleware/rate-limit.ts`

**Next:** `code-write`
> (writes new middleware file)

**Verdict** (check one):
- [ ] true (delegate)
- [ ] false (inline correct)
- [ ] skip
```

Verdict meanings: `true (delegate)` — the reads sat in context with no immediate consumer, delegation would have saved tokens; `false (inline correct)` — the reads fed an immediate edit or comprehension-driven response; `skip` — ambiguous or noise.

**When to reach for it.** Build a labeled training set for delegation-rule calibration. Use `--seed` for reproducible samples across sessions; use `--format md` for human curation review; use `--format json` to feed a downstream scoring script. Its scope against `audit-routing-shape` is set under `docs/transcript-analysis.md` § "Corpus scope: the declared-roots file".

---

## turn-shape

**Purpose.** Retrospective measurement for the tool-call batching and delegation-discipline rules: per-turn tool-call-count distribution, plus streak-length distributions for consecutive single-call turns (the batching rule's signal) and consecutive Bash-only single-call turns excluding mutating-git commands (the delegation rule's signal), each dollar-weighted. Independent of `audit-routing-shape`: population is every assistant turn with usage, across every model, not only Opus code-read turns outside judgment spans.

isSidechain turns are excluded. A streak resets on a mid-session `gitBranch` change or on any turn that doesn't qualify for that streak's population. The mutating-git exclusion — `commit`, `push`, `merge`, `rebase`, `cherry-pick`, `reset`, `revert`, `stash`, `tag`, `checkout`, `switch`, `restore`, `add`, `rm`, `mv`, `branch`, `clean`, `remote`, `fetch`, `reflog`, `symbolic-ref`, `fsck`, `worktree` — applies only to the delegation streak; a single `git commit` still extends the batching streak (any single-call turn does).

**Flags.**
- `--projects GLOB` — project directory glob (default: `*`)
- `--this-repo` — scope to this repo's worktree project dirs, instead of a machine-wide glob (see `docs/transcript-analysis.md` § "Scoping to this repo: `--this-repo`")
- `--since Nd` — limit to the last N days (e.g. `35d`)

**Sample output.**
```
## Turn shape (last 7d)

### Tool calls per turn

Bucket      Turns    Share of $
────────────────────────────────
0            1,958         64.7%
1            2,407         30.5%
2-3             49          4.7%
4-7              1          0.1%
8+               0          0.0%

### Single-call streak length (batching rule)

Bucket    Streaks    Share of $
────────────────────────────────
1           2,205         92.9%
2              49          6.6%
3-5             1          0.5%

### Bash-only single-call streak length, excluding mutating git (delegation rule)

Bucket    Streaks    Share of $
────────────────────────────────
1             980         91.6%
2              22          8.4%
```

**When to reach for it.** Establish a re-derivable, dollar-weighted baseline for how often sessions violate the batching and delegation rules, before setting any nudge threshold — see `.claude/plans/tool-call-compliance-enforcement.md`.

---

## turn-shape-samples

**Purpose.** Emit a random sample of flagged turn-shape streaks (length >= 2) as plain text, for manual precision/recall calibration of the batching and delegation rules against `turn-shape`'s aggregate. Its scope against `turn-shape` is set under `docs/transcript-analysis.md` § "Corpus scope: the declared-roots file".

Plain text, not JSON — unlike `audit-routing-samples`, this output is stamped with the `DO NOT PUBLISH` banner, and prepending a banner line would corrupt a JSON stream. (`audit-routing-samples` prints the banner on stderr only, above one root, so its stdout, JSON or markdown, carries no banner line.)

**Flags.**
- `--projects GLOB` — project directory glob (default: `*`)
- `--this-repo` — scope to this repo's worktree project dirs, in every declared account unless a top-level `--config-dir` names one (see `docs/transcript-analysis.md` § "Scoping to this repo: `--this-repo`")
- `--all-accounts` — read every account `~/.claude/transcript-config-dirs` declares, not the active account's alone. The output is not for publication (see `docs/transcript-analysis.md` § "Corpus scope: the declared-roots file").
- `--since Nd` — limit to the last N days (e.g. `35d`)
- `--sample N` — maximum streaks to emit (default: 30)
- `--seed N` — random seed for reproducible sampling

**Sample output.**
```
DO NOT PUBLISH — this output contains real project names and session IDs.

--- delegation streak, length=3, $0.0456, session=abc12345-test ---
  1. Bash: git log
  2. Bash: git diff HEAD~1
  3. Bash: git show HEAD

--- batching streak, length=2, $0.1230, session=def67890-test ---
  1. Bash: pytest claude/.claude/
  2. Read: (no command)
```

**When to reach for it.** Classify a flagged sample as genuine violation or legitimate sequential work, then compare the resulting precision/recall against the pre-registered floors before deciding whether either rule's detector ships. Raters must recognize a same-tool batch issued together for an unrelated reason (`pytest`, `ruff check`, `shellcheck` in one batch) as a legitimate true-negative, not a violation.

---

## turn-shape-holdout-samples

**Purpose.** Emit a random sample of unflagged turn-shape streaks (length == 1) as plain text, for manual recall calibration of the batching and delegation rules — the complement of `turn-shape-samples`'s flagged (length >= 2) population, needed to measure how many genuine violations the streak-length threshold misses.

**Flags.**
- `--projects GLOB` — project directory glob (default: `*`)
- `--this-repo` — scope to this repo's worktree project dirs, in every declared account unless a top-level `--config-dir` names one (see `docs/transcript-analysis.md` § "Scoping to this repo: `--this-repo`")
- `--all-accounts` — read every account `~/.claude/transcript-config-dirs` declares, not the active account's alone. The output is not for publication (see `docs/transcript-analysis.md` § "Corpus scope: the declared-roots file").
- `--since Nd` — limit to the last N days (e.g. `35d`)
- `--sample N` — maximum candidates to emit (default: 30)
- `--seed N` — random seed (default: `0`, fixed rather than OS entropy, so repeated invocations shuffle the same population identically — required for `--offset` to page without overlap or gaps)
- `--offset N` — skip the first N candidates of the shuffled population (default: 0)

**Sample output.**
```
DO NOT PUBLISH — this output contains real project names and session IDs.

--- batching streak, length=1, $0.0021, session=abc12345-test ---
  1. Bash: git log

--- delegation streak, length=1, $0.0021, session=abc12345-test ---
  1. Bash: git log
```

A single isolated, non-mutating-git Bash turn qualifies as a length-1 streak under *both* the batching and delegation rules, so it renders as two candidates — one `batching`, one `delegation` — for the same session and turn, as in the example above (the same `git log` call). Recognize this as one repeated run when rating, not two independent candidates toward the sizing tally.

**When to reach for it.** Page through the unflagged population to count how many genuine violations the streak-length threshold lets through — the recall half of the batching/delegation calibration `turn-shape-samples` alone can't produce. Its scope against `turn-shape` is set under `docs/transcript-analysis.md` § "Corpus scope: the declared-roots file".

- **Paging protocol:** run, rate the page, note how many pages have been seen, then re-invoke with `--offset` advanced by the prior `--sample` size (the fixed default `--seed` guarantees the same shuffle each time) — no tool-side bookkeeping needed.
- **Inter-rater agreement:** two raters sharing one `--seed` and paging the same `--offset`/`--sample` sequence land on identical runs at each step.
- **No persisted state:** the rater's own running tally of true violations and total runs reviewed lives only in their notes across invocations — this subcommand writes no file.
- **Stable population:** keep one rating pass's invocations within a single `--since` window so the candidate population doesn't shift mid-pass as new sessions land. Keep its `--projects`, `--this-repo` and `--all-accounts` flags identical across invocations too, since they set the population `--offset` pages through. A pass over every declared account passes `--all-accounts` on every page, since the default reads the active account alone.
