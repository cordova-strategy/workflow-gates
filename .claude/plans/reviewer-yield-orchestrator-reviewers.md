# Count reviewers dispatched by review-orchestrator in reviewer-yield

## Context

Goal: `reviewer-yield` scores reviewers that a main-thread `review-orchestrator` dispatch runs at depth 2, in both the yield table and the cited-path edit-overlap table, so the per-reviewer figures stop describing only inline-reviewed rounds.

Ask: GitHub issue 1711, "reviewer-yield: count reviewers dispatched by review-orchestrator" (its Scope, Out of scope and Done-when sections), with the engineer's four answers under Step 4 of this session recorded below.

Problem: `compute_reviewer_yield_data` (`claude/.claude/scripts/transcript_analysis/reviewer_yield.py`) skips every `isSidechain` record in its dispatch loop, so a reviewer nested under `review-orchestrator` appears in neither table. A per-account config key decides whether a round runs through the orchestrator, so the excluded rounds are not a random subset: the figures describe only inline-reviewed rounds. #1257 deferred this follow-up; it asked that the spawn projection `author_outcome._orchestrator_spawns` move to a shared module once reviewer-yield became its second consumer. `routing_guard.py` already calls that projection.

Why now: #1257 shipped orchestrator-round counting in `author-outcome`, leaving reviewer-yield as the remaining reader that is blind to orchestrator rounds, and the review-bench miner (`evals/review_bench/mine_review_rounds.py`) skips every window an orchestrator spawn opened.

Engineer answers (Step 4), quoted:
- Miner in this change? "My adveresarial take is to include it here becuase I'd think it would leverage the same code. But maybe get the architect's take"
- Return-keyed completion? "I wuld think return-keyed completion now too. check with architect"
- Separate inline from orchestrator-run? "why wouldn't you add a column to indicate whether it was orchestrator run or run inline? ask the architect and the data engineer"
- Reviewers nested under other subagent types? "there wuldn'tbe reviewers nested under other subagent types dude."

The fourth answer settles that reviewers nested under non-orchestrator subagent types are out, with the exclusion documented. After the architect recommended against folding the miner in, the engineer selected "Separate issue (Recommended)", so the miner is out of this change (ledger row 22). After `/plan-review` round 1 the engineer selected "Separate PR after this one (Recommended)" for return-keyed completion (row 39). They also selected "Count column (Recommended)" for the column shape (row 40).

## Approach

`reviewer-yield` scores each reviewer dispatch recorded in the transcript of a main-thread `review-orchestrator` round-open, alongside every main-thread reviewer dispatch. It finds and reads those transcripts through a new shared module that `author-outcome` also uses. Every scored dispatch, nested or main-thread, keeps today's Active/Edited threshold, its paired `tool_result`. Moving that threshold to the reviewer's return goes to a separate PR after this one (row 39). The output gains:
- an `Orch` count column in table 1, with rows and rates pooled;
- a table-2 footer giving the orchestrated share of Active per bucket, printed only when some `Orch` count is non-zero;
- a coverage line counting orchestrator dispatches read, those with no readable transcript, and nested reviewers with no sidecar, printed only when one of those counts is non-zero.

`cost-ledger --record` and `reviewer-reads` follow through the shared accumulation, and `--record` prints the coverage and share lines to stderr under the same conditions. The review-bench miner's orchestrator rounds go to a separate issue (row 22).

**Shared find-and-read (dispatch 1).**
- New `claude/.claude/scripts/transcript_analysis/orchestrator_spawns.py` holds `SpawnTranscript(spawn_idx, tool_use_id, round_skill, records)` and `iter_spawn_transcripts(jsonl, records, round_open_indices, *, dispatch_index=None)`, moved from the loop at author_outcome.py:523-541.
  - For each index in `sorted(set(round_open_indices))` whose record is an assistant record, every block that `review_rounds.spawn_round_skill` maps yields one item, in block order.
  - `dispatch_index` is the caller's when passed. Otherwise it is built from `corpus._index_subagent_dispatches(jsonl)` at most once, and only when a spawn block exists.
  - `records` is `corpus._parse_jsonl_records` of the spawn's sidecar `.jsonl`, not deduped. It is None when no records can be obtained: the block's `id` is not a str, the id has no index entry, or its sidecar cannot be read or parses to no records. `tool_use_id` is the block's `id` when it is a str, else None.
  - It imports `corpus` and `review_rounds` only, unless reviewer-yield's named seam (Critical files, dispatch 2) moves a helper in and adds `pricing`.
  - `iter_spawn_transcripts` reads no free-text field (prompt, description, args) of the caller's records, itself or through `review_rounds.spawn_round_skill`. It reads no sidecar record's content beyond parsing it.
  - It parses a sidecar only when the caller asks for that item.
    - Retention: the generator keeps the last yielded item's records until one of four release points:
      - it has parsed the next item's sidecar;
      - a next block whose `id` is not a str or has no index entry rebinds the generator's local with no parse;
      - it finishes;
      - it closes.
    - A caller that keeps at most one item therefore has at most two parsed sidecars live at once, the peak during the next item's parse.
    - Parse before filter: it parses the sidecar of every spawn block that `review_rounds.spawn_round_skill` maps, before the caller filters on `round_skill`, so a caller that keeps one `round_skill` still pays for the other skills' parses.
  - Tests pin a second mapped skill in four test functions, five collected cases (rows 53-55):
    - `test_transcript_orchestrator_spawns.py`, one test: the generator yields that skill with its records;
    - `test_author_outcome.py`, three tests: author-outcome parses that skill's sidecar before it drops the item; with the sidecar absent or present, it adds no counter or marker fact for it; and a code-review spawn after that skill's spawn on one record is still collected.
- `author_outcome._orchestrator_spawns` keeps its signature, `_OrchestratorSpawn` and the `_DQ_ORCHESTRATOR_TRANSCRIPT_UNREADABLE` key. author-outcome and routing-guard output stay byte-identical. `routing_guard.py` is not edited. Over its code-review round-open indices, it:
  - iterates the generator;
  - skips an item whose `round_skill` is not `_CODE_REVIEW_SKILL`;
  - counts a None `records` under that key;
  - runs `pricing.dedup_turns_by_request_id` before its existing projection.

**reviewer-yield (dispatch 2).** In `compute_reviewer_yield_data`, per session:
- Orchestrator rounds. `main_records` is the session's records without `isSidechain`. Round-open indices come from `review_rounds.detect_round_windows(main_records)`. Its default computes hook-denied ids, so a record whose only round-opening blocks are denied opens no round. That record's spawns are never read. An index whose record's timestamp is at or after `until_ts` is dropped, because no nested dispatch inside the window can follow it. The generator runs over `main_records`, the list `detect_round_windows` indexed (row 35), with the remaining indices and the session's existing `dispatch_index` (reviewer_yield.py:532).
  - A denied spawn block on a record that an undenied block opens is still yielded, because the generator reads every mapped block on a passed record. A call that never ran has no sidecar, so it counts as an unreadable transcript, the never-run case the coverage line's docs name.
  - Every orchestrator spawn the generator yields is read, whichever skill opened its record's round and whichever `round_skill` the item carries, since dispatch 2 filters on neither. reviewer-yield scores reviewer dispatches, not rounds, as it scores a main-thread reviewer dispatch in any round. author-outcome keeps its own code-review filter.
  - reviewer-yield's nested population is therefore the reviewers of every agent type in `review_rounds._ROUND_OPEN_AGENT_SKILLS`, which holds `review-orchestrator` alone today (review_rounds.py:87). The architecture doc's reviewer_yield section names that coupling.
  - Dispatch 2 consumes the generator one item at a time and carries only ids and counts across items, never an item or its `records`. A pure helper, `_spawn_tool_use_ids(transcript_records)`, adds each readable transcript's spawn ids to the session's `orchestrated_tool_use_ids`. The variable bound to each item keeps the last one until the next item rebinds it or its function returns, so the two-sidecar bound above also holds across sessions.
  - The helper keeps the `id` of each tool_use block on an assistant record whose name is in `pricing._SPAWN_TOOL_NAMES`, the predicate the pre-pass and the loop use. It skips a record or `message` that is not a dict, a block that is not a dict, a `content` that is not a list, and an `id` that is not a non-empty str, so the helper itself never raises on those shapes.
  - The pre-pass (:185-204) and the loop keep today's decode policy, which this plan does not change. Under it, a non-dict record or `message`, or a reviewer-typed spawn block with a list or dict `id`, anywhere in a session's merged records raises today.
  - The read is otherwise not bounded by `--since`, like the pre-pass's (:162-183), since a round opened before the window can hold nested dispatches inside it.
  - `orchestrated_tool_use_ids`, the distinct-id sets behind the coverage counts and the unresolved ids are per session, rebuilt for each session as `dispatch_index` is. One session's orchestrator round never admits another session's sidechain block.
- Admission. A sidechain assistant record is counted, then scored only through spawn blocks an orchestrator transcript holds:
  - it always adds to `sidechain_turns` (:553-554);
  - a spawn block on it is scored only when it passes the loop's existing filters in their order (:565-572): tool_use type, spawn name and reviewer type, str `id`, then membership in `orchestrated_tool_use_ids`. That order skips a non-reviewer block with an unhashable `id` on any subagent transcript before any membership test;
  - every other sidechain block stays skipped, which in a session with no orchestrated ids means all of them, as today;
  - main-thread blocks score as today.
  - The window check at :556-563 becomes `_in_dispatch_window(rec, since_ts, until_ts)`, which the coverage counts also call.
  - A scored nested block adds one to its `agg` row's new `orchestrated` count. Once cited, it also adds to its `agg2` value's new `orchestrated_cited`, `orchestrated_active` and `orchestrated_edited`, beside `cited`, `active` and `edited` (row 32).
  - A nested reviewer block in `orchestrated_tool_use_ids` with no `dispatch_index` entry is not scored, and its id joins the session's unresolved ids. :574-576 skips such a block today with no count.
  - The comment at :577-580 gains one fact: the pre-pass walks the same merged records, so a nested block the loop reaches always has a scan.
- Threshold. A nested dispatch's Active/Edited threshold is its paired `tool_result`, which the orchestrator transcript holds and the tool-result map already indexes (row 3). Main-thread dispatches use the same rule (:607), so `_ReviewerTranscriptScan` and the threshold code are not edited, and pooled rates keep one definition.
  - A `code-writer` the orchestrator dispatches after a nested reviewer's paired result counts toward Active, and toward Edited on a cited path, as a main-thread fix after an inline round does.
  - Known bias, for nested and main-thread dispatches alike: a background-run reviewer's paired result can be its launch acknowledgement (G3, row 26), so an edit made while that reviewer still runs can count as after it. How often that happens is not measured (row 16).
  - The follow-up issue Verification step 10 files carries the fix (rows 39, 42).
- Coverage counts. The returned dict gains three, each counting distinct ids within a session and summed across sessions:
  - `orchestrator_transcripts_read`: generator items with records whose spawn record passes `_in_dispatch_window`, one per distinct `tool_use_id`;
  - `orchestrator_transcript_read_errors`: the same for items with None `records`, where an item with a None id counts once each;
  - `orchestrator_reviewer_dispatches_unresolved`: the distinct unresolved ids.
- The cost comment at :541-544 loses its timing figure. It states that the pre-pass and the orchestrator read each re-parse files the merge already read.

`cmd_reviewer_yield` output:
- Table 1 gains `Orch` after `Dispatches`: of the row's dispatches, the ones a main-thread `review-orchestrator` dispatch ran. It is counted beside `dispatches`, so unclassified and uncited nested dispatches count.
- Under table 1, in both the no-dispatches branch (:711-715) and the normal one (:734-735), `_orchestrator_coverage_line(data)` gives a line when any coverage count is non-zero: `(review-orchestrator dispatches: K read, U had no readable transcript; R reviewer dispatches on a read transcript had no sidecar and are not counted)`. With `Orch`, it tells a window with no orchestrator round apart from rounds whose reviewers did not resolve.
- Table 2 keeps its columns. `_orchestrated_active_share_line(data)` gives its footer, summed across agent types, when some `orchestrated` count is non-zero, and None otherwise: `(Rates pool main-thread and review-orchestrator dispatches. Active from review-orchestrator dispatches: findings-found a of b, zero-finding c of d.)`.
- The module docstring's import list (:5) and the docstrings of `compute_reviewer_yield_data` and `cmd_reviewer_yield` state the widened population and the coverage counts.

**Consumers.**
- `cost-ledger --record`: after the accumulation (cost_ledger.py:654-658), `--record` prints to stderr, prefixed `cost-ledger: `, the share line and the coverage line, each when its builder returns one, so an operator can carry the row's population into `--note`. Two things stay unchanged:
  - `_reviewer_gap_pp` is not edited. It pools `agg2` across agent types by named keys (:318-348), so the column moves with the report and ignores the new keys.
  - A row already recorded is never recomputed (row 11), and `docs/cost-ledger.md` marks the population change.
- `reviewer-reads`:
  - its yield heading (reviewer_reads.py:780) reads `## Reviewer-yield: main-thread and review-orchestrator reviewer dispatches in the window`, with the withheld-row parenthetical unchanged;
  - `_YieldPass` gains three defaulted `int = 0` fields, `orchestrator_transcripts_read`, `orchestrator_transcript_read_errors` and `orchestrator_reviewer_dispatches_unresolved`;
  - the pass line prints all three after `reviewer_transcript_read_errors`;
  - the new `agg` and `agg2` keys reach its row Counters (:764-769) and are not printed.
- The review-bench miner imports reviewer_yield's helpers and is not edited. Its import closure gains `orchestrator_spawns.py`, which therefore joins `_REVIEW_BENCH_SCRIPTS_DEPENDENCIES` (row 13).

**Population boundary.** A reviewer nested under any subagent type other than `review-orchestrator`, or dispatched at depth 3 by a nested agent, is not on an orchestrator transcript's spawn blocks and stays out (rows 18, 38). The docs state that exclusion without saying such nesting never occurs, and a test pins it with a `general-purpose` parent in the same session as a counted orchestrator round.

**The issue's questions, answered.**
- Shared code: the find-and-read moves to `orchestrator_spawns.py`, and author-outcome keeps its own projection, for M1's reasons. reviewer-yield's spawn-id projection, `_spawn_tool_use_ids`, stays in reviewer_yield.py unless its named seam (Critical files) moves it to the shared module. #1257 named the projection itself (Context), so this shares less than that wording. Whether issue 1711's Scope asks for more is row 31's, which is unverified.
- Nested Active threshold and fixes inside the round: the Threshold bullets above.
- Return-keyed completion: a separate PR after this one (row 39), as Out of scope states.
- Edit attribution: the orchestrator's `code-writer` edits already reach the edit index (row 4), and a nested reviewer's writes already sit in the exclusion set (row 2). The orchestrator's tool grant is already pinned by equality (row 10), so no new test pins it.
- cost-ledger: in step through the shared accumulation, with stderr population lines at `--record`, recorded rows not recomputed, and a `docs/cost-ledger.md` paragraph naming the population change and when to note it.
- Unreadable orchestrator transcript: the coverage line in reviewer-yield, the stderr line in cost-ledger, and the pass-line fields in reviewer-reads.
- Inline versus orchestrator-run: the `Orch` count column, pooled rows and rates, and the table-2 share footer (rows 32, 40). No table row carries a per-row inline-or-orchestrator indicator, because each row pools both paths.
- Miner: a separate issue (row 22), filed before the PR opens (Verification step 9), for the reasons in row 19.
- Other subagent types: out, and documented (rows 18, 38).
- Done-when "Main-thread-only sessions produce unchanged output": met. No threshold moves, so a main-thread-only corpus's existing table cells and rates are unchanged. The `Orch` column is the one additive change. The table-2 footer and the stderr share line print only when some `Orch` count is non-zero, and the coverage line only when a coverage count is non-zero. The PR body states the bullet this way.

**Assumption ledger**

Root: reviewer-yield's scoring loop skips every `isSidechain` record (reviewer_yield.py:553-555), so a reviewer that a main-thread `review-orchestrator` dispatch runs appears in neither table.

Givens:
- G1: Claude Code's transcript layout. Every subagent `.jsonl` and `.meta.json`, nested or not, sits in the session's flat `subagents/` directory, joined to its dispatch by `toolUseId`, with `isSidechain` on subagent records. Claude Code owns it, and this repo only reads it.
- G2: `review-orchestrator` runs its round in its own transcript and dispatches reviewers and `code-writer` from there, holding no `Edit` or `Write` grant. Changing its routing or grant needs a decision outside this plan: the issue's Out of scope bars reviewer-routing changes, and `docs/design-decisions/review-orchestrator-gate-release-decoupling.md` governs the grant.
- G3: Whether an `Agent` dispatch returns synchronously, or answers with a launch acknowledgement and returns later, is harness behavior that Claude Code owns.

Rows:
1. [verified: reviewer_yield.py:550-555, :705; cost_ledger.py:658; reviewer_reads.py:762] The loop counts every skipped sidechain assistant record in `sidechain_turns`, which all three callers pass to `pricing._warn_if_subagent_format_drift`, so admission must keep that count. anchors: root
2. [verified: reviewer_yield.py:162-205, :545-546; test_transcript_reviewer_yield.py:1070-1108] The pre-pass scans every reviewer dispatch in the merged records whatever its `isSidechain`, so a nested reviewer's verdict scan and its write ids, the edit-index exclusion, already exist, and a test pins the exclusion. anchors: root
3. [verified: reviewer_yield.py:362-389, :536] `_build_tool_result_ts_map` has no `isSidechain` filter and runs over the merged records, so a nested dispatch's paired result in the orchestrator transcript is already indexed. anchors: root
4. [verified: reviewer_yield.py:392-441, :547-548] The edit index is session-wide over the merged records and skips only reviewer-transcript write ids, so the orchestrator's `code-writer` edits already count. anchors: root
5. [verified: corpus.py:21-35, :123-175] The merge keeps no per-file boundary, and `_index_subagent_dispatches` resolves nested dispatches through the flat directory. Telling an orchestrator's records from another subagent's therefore needs a read of the orchestrator transcript by its own path. anchors: root
6. [unverified: carried from .claude/plans/count-review-orchestrator-rounds.md rows 1-2, checked there on one depth-1/depth-2 pair] A depth-2 `.meta.json`'s `toolUseId` equals the `Agent` tool_use id on its parent's transcript, and nested reviewer dispatches sit on the orchestrator transcript's assistant records with their paired results. Verification's local probe checks it. anchors: root
7. [verified: author_outcome.py:501-550, before dispatch 1; routing_guard.py:1089-1092] `_orchestrator_spawns` admits code-review spawn blocks on round-open records, builds the dispatch index lazily, parses the transcript, counts a missing or empty one, dedups, and projects marker facts and nested `--agent` dispatches. routing_guard calls it with its own round spans. anchors: root
8. [verified: code-file-size-exceptions.toml:261-263, :433-435, :473-476; claude/.claude/tests/test_code_file_size.py:413-420; .claude/rules/transcript-analysis-tests.md] `select-tests.py` (1492), `test_transcript_reviewer_yield.py` (2289) and `review_rounds.py` (1614) carry exact ceilings. The size check's first remedy is a new module or test file, and an over-limit test file splits into a seam-named file. anchors: root
9. [verified: review_rounds.py:211-242; denials.py:155-167; review_trace.py:585-591; mine_review_rounds.py:187-200] `detect_round_windows` drops hook-denied spawn and `Skill` calls when its denied-id argument is None, and review-trace already runs it on main-thread records and the miner on undeduped ones. anchors: root
10. [verified: claude/.claude/hooks/tests/test_agent_roster.py:953-970; claude/.claude/agents/review-orchestrator.md:4] The orchestrator's tool grant is pinned by equality to `Skill, Agent, Read, Grep, Glob, Bash`. anchors: root
11. [verified: cost_ledger.py:257-275, :600-604, :654-657] `--record` computes only the current ISO week, refuses an existing (week, machine) row without `--force`, and reads `agg2` from the same accumulation. anchors: root
12. [verified: reviewer_reads.py:735-770, :778-797; test_transcript_reviewer_reads_report.py:206, :210, :570] reviewer-reads' yield section calls the same accumulation, says "main-thread reviewer dispatches" in its heading, and prints the two read-error counters on its pass line. anchors: root
13. [verified: select-tests.py:145-164; test_select_tests.py:1980-2042] `_REVIEW_BENCH_SCRIPTS_DEPENDENCIES` is ground-truthed against the miner's transitive imports, so a module reviewer_yield newly imports must join it, and test_select_tests.py needs no edit. anchors: root
14. [verified: reviewer_yield.py:128; test_transcript_reviewer_yield.py:1910] The only positional `_ReviewerTranscriptScan` constructions pass six fields, so a defaulted seventh field keeps them valid. anchors: root — superseded by row39: the seventh field, which this plan no longer adds
15. [verified: claude/.claude/tests/helpers.py:40-46; claude/.claude/scripts/tests/conftest.py:902-904; a Grep of transcript_analysis/ found no `<tool-use-id>` reader] A task-notification envelope carries a `<tool-use-id>` element, no package reader parses it, and the fixture's value is a placeholder. That it names the `Agent` tool_use id for an agent's return is unverified. anchors: root
16. [unverified] How often a reviewer dispatch's paired result is a launch acknowledgement, at depth 1 or 2, is not measured. The threshold change moves only those dispatches. anchors: root — superseded by row39: "The threshold change moves only those dispatches."
17. [unverified] The added cost, one round-window pass over each session's main-thread records plus one parse per orchestrator spawn, is not measured. anchors: root
18. [engineer-verified: "there wuldn'tbe reviewers nested under other subagent types dude."] No reviewer is expected nested under a subagent type other than `review-orchestrator`. The tag covers that expectation only. Leaving such a reviewer out, saying so in the docs and pinning it with a test are this plan's. anchors: root
19. [unverified: the architect's recommendation, against the engineer's lean in Context's first Step 4 answer; open for the engineer] The miner learns orchestrator rounds in its own issue. The shared generator would cover only its find-and-read. For an orchestrator round the miner also needs nested reviewers' Reads for `_round_scope` (mine_review_rounds.py:128-138), and nested reviewer scans for `_later_round_citations` (:147-167), which its main-thread-only records cannot supply. It needs an edited-between rule too, because `_main_thread_edited_between` (:210-241) cannot see the orchestrator's `code-writer` fix and would read code that fix wrote as missed. It needs its own evals tests, and it changes the candidate set the bench's labels sit downstream of. None of that serves the issue's yield and overlap tables. anchors: root — superseded by row22: the tag's "open for the engineer"
20. [unverified: the architect's recommendation on Context's third Step 4 answer; the data engineer's view is not in hand, so `/plan-review`'s staff-data-engineer round should test it] Table 1 gets one `Orch` count column, with rows and rates pooled, rather than rows split by path. Splitting divides each cell's Active count against the floor of 10 (reviewer_yield.py:48, :759-763). The goal sentence asks the figures to stop describing only inline rounds, which pooled rows do, and the count shows each agent type's mix, so a reader sees when two types or two runs differ in composition. Per-path rates can be a later flag. The engineer's wording also reads as split rows, so the shape is open for the engineer. anchors: root — superseded by row32: the tag's "the data engineer's view is not in hand" — superseded by row40: "so the shape is open for the engineer"
21. [unverified: adopts the engineer's lean in Context's second Step 4 answer, which asked the architect to check] Return-keyed completion lands in this change, for reviewer-yield's threshold, inline and nested alike, so the pooled rate keeps one definition. anchors: root, row16 — superseded by row39: return-keyed completion landing in this change
22. [engineer-verified: "Separate issue (Recommended)"] The review-bench miner's orchestrator-round work goes to a separate issue, not this change. The tag covers that placement only. The reasons are row 19's and stay unverified. anchors: root
23. [engineer-verified: "Stays in scope"] Return-keyed completion for reviewer-yield's threshold stays in this plan's scope. anchors: root — superseded by row39: return-keyed completion staying in this plan's scope
24. [engineer-verified: "Stays in scope"] The reviewer-reads yield heading and pass-line change stays in this plan's scope. anchors: root
25. [engineer-verified: "Proceed anyway"] This plan goes ahead at its `Projected diff:` without a split. anchors: root
26. [unverified: a `/plan-review` round-1 reviewer's read-only look at a local orchestrator round on one harness version, unpublished] In that round, row 6's join held, and every assistant and user record in the orchestrator file carried `isSidechain` (G1). The nested dispatch's paired result was a launch acknowledgement (G3). The reviewer's return arrived as an `attachment` record carrying the task notification and its `Agent` tool_use id, not as the `user` record conftest.py:902-904 builds. Verification step 3 checks row 6 before dispatch 2. anchors: row6, row15
27. [unverified: a `/plan-review` round-1 reviewer's local, unpublished look] A reviewer-typed subagent `.meta.json` can record a background request shape. If that shape is common, many reviewer dispatches' paired results are launch acknowledgements, so the threshold change moves many dispatches' Active and Edited, inline ones included. Verification step 8 checks the size qualitatively. anchors: row16, row21 — superseded by row39: the threshold change it sizes and Verification step 8's check of that size
28. [unverified] A reviewer's own `.jsonl` ends at its return: no resume appends later assistant records to it, so its last assistant record stands for the return. A reviewer found no resume path in the code-review skill or the orchestrator contract, which this revision did not re-check. A cheap check: whether any reviewer sidecar holds an assistant record later than the task notification for its id in the parent's transcript. anchors: row21
29. [verified: a Grep of claude/.claude for `parentAgentId` found none; read_cost.py:556] No package module reads a `.meta.json`'s `parentAgentId`, and read_cost.py reads its `agentType`. anchors: root
30. [unverified: a `/plan-review` round-1 reviewer's local look on one harness version; .claude/plans/pin-explore-to-sonnet.md:185-186 records the key on a minority of the metas it counted, and `spawnDepth` absent from some] A depth-2 `.meta.json` carries a `parentAgentId` naming a sibling `agent-<id>.meta.json`, whose `agentType` names the parent's type. Which harness versions write the key is not known. anchors: root
31. [unverified: the dispatching session's relay of issue 1711's Scope in `/plan-review` round 1; this revision did not read the issue] Issue 1711's Scope asks reviewer-yield to reuse `_orchestrator_spawns`' logic through a shared module. anchors: root
32. [unverified: staff-data-engineer's `/plan-review` round-1 view on Context's third Step 4 answer; the engineer has not confirmed the shape] Rows and rates stay pooled, and table 1 keeps one `Orch` column. Each `agg2` value also carries its orchestrated `cited`, `active` and `edited`, and a table-2 footer gives the orchestrated share of Active per bucket. A path key in `agg` or `agg2` would break `_reviewer_gap_pp`'s `(agent type, bucket)` unpacking (cost_ledger.py:329-340) and reviewer-reads' loops (reviewer_reads.py:764-769). Split rows would also divide each cell's Active against the floor of 10 (reviewer_yield.py:48). `Orch` also tracks round type, because `review-orchestrator` opens `code-review` rounds only (review_rounds.py:87). anchors: root, row20 — superseded by row40: the tag's "the engineer has not confirmed the shape"
33. [verified: test_transcript_reviewer_reads_report.py:528-543; reviewer_reads.py:752-770] The one stub of `compute_reviewer_yield_data` returns a hand-built dict, and `_yield_pass` indexes that dict outside its `try`, whose except tuple holds no `KeyError`. anchors: root
34. [verified: test_transcript_package_module_prefixes.py:1-13, :27-68, :556] A `test_*.py` under scripts/tests that imports `transcript_analysis` and loads no shim fails unless `TEST_FILES` lists it, and each listed file's `<module>.<name>` reads must name real bindings. `PRODUCTION_MODULES` pins the by-module import discipline for each module it lists. anchors: root
35. [verified: review_rounds.py:211-259; author_outcome.py:526-527, before dispatch 1; orchestrator_spawns.py:62, :70, after it] `detect_round_windows` returns indices into the list it is given, and the generator indexes the list it is given, so both take `main_records`. anchors: root
36. [verified: cost_ledger.py:210, :654-658; docs/cost-ledger.md:35-38, :80-82; docs/config-file.md:80] The ledger parser matches the header line exactly. `--record` prints none of reviewer-yield's counters and unions every declared account into one row. `review_orchestrator_routing` is per config dir and defaults to false. anchors: root
37. [verified: line counts from a Grep of each file; code-file-size-exceptions.toml:272-274] reviewer_reads.py has 974 lines, reviewer_yield.py 801, cost_ledger.py 733, test_transcript_cost_ledger.py 832, test_transcript_reviewer_reads_report.py 609 and test_transcript_reviewer_yield_redaction.py 249. Before dispatch 1, test_author_outcome.py sat at its exact ceiling of 3500. anchors: row8
38. [engineer-verified: "Keep exclusion (Recommended)"] The exclusion of reviewers nested under other subagent types stays. anchors: root
39. [engineer-verified: "Separate PR after this one (Recommended)"] The return-keyed completion change to reviewer-yield's Active/Edited threshold leaves this plan's scope for a separate PR after this one. anchors: root
40. [engineer-verified: "Count column (Recommended)"] Table 1's `Orch` count column, with rows and rates pooled, is the shape built. anchors: root
41. [engineer-verified: "Proceed anyway (Recommended)"] This plan goes ahead at its current `Projected diff:` without a split. anchors: root
42. [unverified] Which record marks a reviewer's return is open, for the follow-up issue Verification step 10 files. One candidate is the reviewer's own last assistant record, a stand-in that holds only while no resume appends to its file (row 28). The other is the parent transcript's task-notification record naming the `Agent` tool_use id, whose shape no doc states and which only one local look has seen (rows 15, 26). anchors: row15, row26, row28, row39
43. [engineer-verified: "cost-ledger stderr lines"] The cost-ledger stderr lines stay in this plan's scope. anchors: root
44. [engineer-verified: "Table-2 share footer"] The table-2 share footer stays in this plan's scope. anchors: root
45. [engineer-verified: "Unresolved-reviewer count"] The unresolved-reviewer count stays in this plan's scope. anchors: root
46. [engineer-verified: "Spy move in test_author_outcome.py"] The spy move in test_author_outcome.py stays in this plan's scope. anchors: root
47. [verified: a Grep of claude/.claude outside its test directories for `agentId` found none] No package module or hook reads a record's `agentId`. Whether its value matches a sidecar's file name is unverified. anchors: root
48. [verified: claude/.claude/agents/review-orchestrator.md:3; docs/design-decisions/review-orchestrator-routing-gate.md:30] The routing gate lets through every call from an account whose `review_orchestrator_routing` is off, and the agent triggers on an explicit request to run `/code-review` through it. Any account can therefore hold a `review-orchestrator` round, and the key only makes such rounds routine. anchors: root
49. [engineer-verified: "Proceed anyway (Recommended)"] This plan goes ahead at its current `Projected diff:` of about 1,800 lines without a split. anchors: root
50. [engineer-verified: "Stays in scope (Recommended)"] `claude/.claude/scripts/tests/test_transcript_reviewer_yield_orchestrator_coverage.py` joins this plan's Critical files. anchors: root
51. [engineer-verified: "Stays in scope (Recommended)"] The move of `_write_orchestrator_transcript` out of test_author_outcome.py into `_review_round_corpus_helpers.py` stays in this plan's scope. anchors: root
52. [engineer-verified: "Stays in scope (Recommended)"] test_author_outcome.py's deletion of its local `_ORCHESTRATOR_AGENT_TYPE`, in favour of the constant `_review_round_corpus_helpers.py` already defines, stays in this plan's scope. anchors: root
53. [engineer-verified: "Stays in scope (Recommended)"] The second mapped-skill tests in test_transcript_orchestrator_spawns.py and test_author_outcome.py, the two shared helpers they use in `_review_round_corpus_helpers.py`, and test_author_outcome.py's size ceiling raised to 3527 stay in this plan's scope. anchors: root — superseded by row55: the 3527 ceiling
54. [engineer-verified: "Keep the test"] The consumer-level parse-spy test, test_author_outcome.py's `test_other_skills_spawn_sidecar_is_parsed_before_the_caller_drops_it`, stays in this plan's scope. anchors: root
55. [engineer-verified: "Stays in scope (Recommended)"] The test `test_orchestrator_spawn_after_another_skills_spawn_on_one_record_is_still_collected` and the raise of test_author_outcome.py's size ceiling from 3527 to 3551 stay in this plan's scope. The 3551 is read at code-file-size-exceptions.toml:273. anchors: row53

Mechanisms:
- M1: the find-and-read moves into the new `orchestrator_spawns.py`, and author_outcome keeps the projection. This is heavier than editing in place, since it adds a module, its test file and an architecture-doc section. Lighter options checked:
  - Add the generator to `review_rounds.py` beside `spawn_round_skill`. The file is over the limit at an exact ceiling, and the size check's first remedy is a new module (row 8).
  - Call `author_outcome._orchestrator_spawns` from reviewer_yield. Set aside for three reasons:
    - Its nested projection keeps one `--agent` type, not the reviewer set.
    - Its gate needs author-outcome's `_code_review_rounds`.
    - Importing author_outcome would pull `review_ledger` into the miner's import closure (row 13).
  - Put it in `corpus.py`. corpus imports only the standard library (corpus.py:1-2), and the reader needs `review_rounds.spawn_round_skill`.

  anchors: row7, row8, row13, row31
- M2: reviewer-yield admits a sidechain spawn block when its `id` is among the orchestrator transcripts' spawn ids, inside its one existing loop over the merged records. This adds no harness dependency beyond what the package already reads. The depth-1 `toolUseId` join and the orchestrator transcript's nested `Agent` blocks are author-outcome's (row 7). The depth-2 `toolUseId` join (row 6) is one every option needs for the reviewer's own scan. Options set aside:
  - A depth-2 `.meta.json`'s `parentAgentId`, joined to the parent sidecar's `agentType`. It would remove the second parse, but:
    - It adds two harness conventions no package module reads (row 29): the key, and its value naming the parent's sidecar file.
    - Which harness versions write the key is not known, and the meta key set varies across files (row 30).
    - The census row 30 cites finds the key on a minority of metas, a count that cannot tell a key written only on nested dispatches from an unstable one.
    - On a version without the key, every nested reviewer drops out with no count saying so.
    - It reads the parent link from the nested reviewer's own sidecar, so a nested reviewer with no sidecar cannot be attributed to an orchestrator round. The unresolved count then cannot exist.
    - It removes only the parse. The unreadable count still needs `detect_round_windows`' denial-filtered round-opens and their sidecar lookup, which is the shared module's find step.
    - With the sidecar link, reviewer-yield would share none of `_orchestrator_spawns`' find-and-read, and author-outcome would stay its only caller, against the shared module #1257 deferred to reviewer-yield (Context; row 31).
  - A record's `agentId`: the same exposure as `parentAgentId`. No package module reads it, and whether its value matches a sidecar's file name is unverified (row 47).
  - A second scoring loop over the separately parsed transcript: a nested id missing from the pre-pass's scans would raise `KeyError` at the hard index (reviewer_yield.py:581), which reviewer-reads' except tuple (reviewer_reads.py:756) does not catch. One loop over the same merged records keeps the pre-pass a superset by construction.

  anchors: row2, row3, row5, row6, row7, row9, row29, row30, row31, row35, row47
- M3: a nested dispatch keeps the paired-result threshold main-thread dispatches use, read from the tool-result map that already indexes it, so no threshold code changes. Options set aside:
  - Return-key nested dispatches only: pooled rows and rates would mix two definitions of Active.
  - Return-key every dispatch here: that change goes to a separate PR after this one (row 39), whose open finish-signal question row 42 records.

  The residual is the known bias the Threshold bullets name, which the docs state with no figure (row 16). anchors: row3, row16, row26, row39, row42
- M4: output and consumers: the `Orch` column, the table-2 share footer, the coverage line, reviewer-reads' heading and pass-line fields, and cost-ledger's stderr lines. Options set aside for cost-ledger:
  - No `cost_ledger.py` change: `--record` writes its row once (row 11), so an orchestrator read failure would record an inline-only gap with no trace.
  - A ledger column for the population: the parser matches the header line exactly (row 36), so every stow user's ledger file would need migrating.

  anchors: row11, row12, row20, row32, row33, row36, row40, row48
- M5: tests go in two new reviewer-yield seam files, the existing reviewer-yield redaction seam file and the new module's own new test file. The two new seam files split at the coverage counts and the window, so neither nears the line limit. The new tests share one orchestrator-round builder and one leak corpus. anchors: row8, row34, row37

## Critical files

Two `code-writer` dispatches run in sequence, never in parallel. Dispatch 2 imports dispatch 1's module. Both dispatches edit these files:
- `orchestrator_spawns.py` and the `review_rounds.py` docstrings;
- `_review_round_corpus_helpers.py` and `test_transcript_package_module_prefixes.py`;
- `docs/transcript-analysis-architecture.md` and `code-file-size-exceptions.toml`.

Commit dispatch 1 on its own after its `/code-review`, since it changes no output. Verification step 3 runs next and decides whether dispatch 2 starts. A revert takes dispatch 2 first, because it imports dispatch 1's module. In both dispatches:
- No row number, M-number, dispatch label or plan heading appears in code, tests or docs. Each docstring, comment and test name states its own fact in one line.
- Each behavior-change test is shown failing on the tree before its dispatch's code change. Characterization tests are marked as such and are not counted as fail-first.
- A pass-before guard passes on the tree before the change and guards the new code against a defect that tree cannot show. It is marked as such with a named mutation of the new code, and it is shown failing under that mutation.
- Fixture paths and `cwd` values are placeholders such as `/repo/...`, never a real machine path. Agent types are names this repo's `agents/` directory tracks, except values built on `_LEAK_SENTINEL_PREFIX` and `_OTHER_ROUND_AGENT_TYPE`, a type that maps to a round skill only under `_map_another_agent_type_to_another_round_skill`'s monkeypatch.
- A new test file binds package modules as unaliased `from transcript_analysis import <module>` and joins `TEST_FILES` (row 34).
- Run from the worktree root: `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py` and `scripts/venv-run.sh ruff check claude/.claude/ claude-skills/ plugins/ evals/`. Return the selection line it printed.
- File size, each rule with its trigger:
  - when an over-limit file's line count changes, write the count the size check prints into its row in `code-file-size-exceptions.toml`;
  - when an edit would take a file under 1,000 lines past that limit, the dispatch stops and returns instead of adding a row;
  - before that stop, `reviewer_yield.py` takes the named seam Dispatch 2's `reviewer_yield.py` bullet gives.
- A gate denial goes back to the caller verbatim and is not retried in another form.

**Dispatch 1: shared find-and-read, no output change**
- `claude/.claude/scripts/transcript_analysis/orchestrator_spawns.py` (new): `SpawnTranscript` and `iter_spawn_transcripts` as Approach states. Its module docstring states:
  - its caller, `author_outcome.py`;
  - that `iter_spawn_transcripts` reads no free-text field of the caller's records and no sidecar record's content beyond parsing it. Both sentences name that function, not the module, so a second function in the module leaves them true;
  - the retention Approach states, naming the generator's reference and the caller's.
- `claude/.claude/scripts/transcript_analysis/author_outcome.py`:
  - `_orchestrator_spawns` (:501-550) runs over the generator;
  - the module docstring (:10, :19-24) and import line (:65) name `orchestrator_spawns`;
  - `_round_has_marker_write`'s `orchestrator_spawns` parameter and `compute_author_outcomes`' matching local become `spawns`, so neither shadows the module import. No caller passes that argument by keyword (a Grep of the worktree for `orchestrator_spawns=` finds none), so routing_guard.py stays unedited.
- `claude/.claude/scripts/transcript_analysis/review_rounds.py`: in `spawn_round_skill`'s docstring (:99), the named consumer becomes `orchestrator_spawns.py`.
- `claude/.claude/scripts/tests/_review_round_corpus_helpers.py`:
  - two helpers move here from test_author_outcome.py as module-level functions, each because a second test file now uses it (rows 46, 51):
    - `_spy_on_dispatch_index_builds(monkeypatch)`, from `TestOrchestratorDispatchIndexBuiltOncePerSession`'s static method;
    - `_write_orchestrator_transcript`, which gains an `agent_type` parameter defaulting to `_ORCHESTRATOR_AGENT_TYPE`;
  - the second mapped-skill tests' shared helpers are added (row 53):
    - `_spy_on_sidecar_parses(monkeypatch)`, which wraps `corpus._parse_jsonl_records` and returns the list of paths it parsed;
    - `_map_another_agent_type_to_another_round_skill(monkeypatch)`, which maps `_OTHER_ROUND_AGENT_TYPE` to `_OTHER_ROUND_SKILL` in `review_rounds._ROUND_OPEN_AGENT_SKILLS`;
    - the constants `_OTHER_ROUND_AGENT_TYPE` and `_OTHER_ROUND_SKILL`.
- `claude/.claude/scripts/tests/test_author_outcome.py`: changes by those two moves, one constant swap and the second mapped-skill tests only (rows 46, 51-55):
  - both definitions leave, the file imports both from `_review_round_corpus_helpers.py`, and `TestOrchestratorDispatchIndexBuiltOncePerSession`'s tests call the shared spy in place of the static method;
  - its local `_ORCHESTRATOR_AGENT_TYPE` leaves, and it imports the constant `_review_round_corpus_helpers.py` already defines;
  - `TestOrchestratorTranscriptProjection` gains a static builder of a session whose `Skill` code-review round-open record also holds a spawn block of `_OTHER_ROUND_AGENT_TYPE`, with that spawn's sidecar optional. Three tests run under `_map_another_agent_type_to_another_round_skill`, the first two over that builder:
    - one, parametrized over the sidecar absent and present, collects no spawn and adds no unreadable count or marker fact (pass-before guard; mutation: drop the caller's `round_skill` filter);
    - one shows, with `_spy_on_sidecar_parses`, that the other skill's sidecar is parsed before author-outcome drops the item (row 54). It is fail-first, because before dispatch 1 author-outcome skips another skill's block before it parses (author_outcome.py:531, :537, before dispatch 1). Its mutation, parsing only a code-review spawn's sidecar, restores that order;
    - one writes its own record holding that skill's spawn first and a `review-orchestrator` spawn second, each with a non-empty sidecar, and collects the orchestrator spawn alone with no unreadable count (row 55). Only the orchestrator's sidecar holds a clean marker write, so the asserted `(spawn_idx, has_clean_marker_write)` list `[(0, True)]` shows which spawn survived. It is a pass-before guard; mutation: `break` in place of the `continue` that skips the other skill's item.
  - These marks live in this plan and Verification step 2, because each test's docstring already names the defect it guards. The row-55 test's sidecar change keeps test_author_outcome.py at the 3551 lines row 55 records. If it cannot, the dispatch stops and returns before the ceiling moves.
- `claude/.claude/scripts/tests/test_transcript_orchestrator_spawns.py` (new), reusing `_orchestrator_spawn_record`, `_orchestrator_return_record`, `_write_orchestrator_transcript`, both spies, `_map_another_agent_type_to_another_round_skill` and the shared agent-type and skill constants:
  - Items yielded:
    - a readable spawn yields its index, id, `code-review` and its parsed records, not deduped: two records sharing a `requestId` both come back;
    - a spawn block of `_OTHER_ROUND_AGENT_TYPE`, under `_map_another_agent_type_to_another_round_skill`, yields `_OTHER_ROUND_SKILL` and its records, which guards against a literal skill in place of the mapped one (row 53);
    - a missing sidecar, an empty `.jsonl` and a non-str `id` each yield None records;
    - a spawn on an index not passed yields nothing;
    - a non-assistant record at a passed index yields nothing and builds no index;
    - an assistant record whose `message` or `content` is None yields nothing;
    - two spawn blocks in one record yield two items sharing `spawn_idx`, in block order;
    - repeated and unsorted indices yield each spawn once, in ascending order;
    - a non-orchestrator `Agent` block is not yielded.
  - Dispatch index, counted with the shared spy:
    - with no spawn block the index is never built;
    - with two spawn blocks it is built once;
    - a passed index is used with no build;
    - a passed index's entry whose file is missing yields None records, with no build.
  - Lazy parse, counted with `_spy_on_sidecar_parses`: taking one item of two spawns parses one sidecar. It is the only test of the lazy parse Approach states. The mutation it catches is building the item list before the first yield.
- `claude/.claude/scripts/tests/test_transcript_package_module_prefixes.py`: `orchestrator_spawns.py` joins `PRODUCTION_MODULES` (:27-67), and `test_transcript_orchestrator_spawns.py` joins `TEST_FILES` (:68-175).
- `docs/transcript-analysis-architecture.md`:
  - a new module section for `orchestrator_spawns.py` stating the find-and-read, its caller `author_outcome.py` and its test file, in its siblings' heading form. The doc test requires one section per module;
  - `author_outcome.py`'s section (:316-321) says its projection reads through it;
  - `review_rounds.py`'s section (:276-277) names `orchestrator_spawns.py` as `spawn_round_skill`'s consumer.
- `code-file-size-exceptions.toml`: test_author_outcome.py's ceiling (:272-274) takes its new count, 3551 (row 55), and `review_rounds.py`'s takes its own if its count changes.

**Dispatch 2: reviewer-yield**
- `claude/.claude/scripts/transcript_analysis/reviewer_yield.py`: as Approach states. Itemized with docstrings, the additions come to about 170 lines, for about 970 (row 37).
  - Its named seam: if the size check puts it past 1,000 lines, `_spawn_tool_use_ids` moves to `orchestrator_spawns.py` as `spawn_tool_use_ids`, and its unit tests move to `test_transcript_orchestrator_spawns.py`.
    - The move deliberately widens `orchestrator_spawns.py`'s charter from find-and-read to find-and-read plus reviewer-yield's spawn-id projection of a read transcript. Each other home is worse: `review_rounds.py` sits at an exact ceiling (row 8), `pricing.py`'s charter is rates, token counts and dedup (pricing.py:1-3), and a new module needs its own test file, architecture-doc section and module-list rows.
    - `orchestrator_spawns.py` then also imports `pricing`. reviewer_yield already brings `pricing` into the miner's import closure.
    - The move rewrites these sentences, so each stays true:
      - the module docstring's summary line (orchestrator_spawns.py:1) names the spawn-id projection beside the find-and-read;
      - the docstring's projection sentence (:5-6) and the architecture doc's (:312) say `author_outcome.py` keeps its own projection and the module holds reviewer-yield's, `spawn_tool_use_ids`;
      - the docstring's import sentence (:10-11) and the architecture doc's (:312-313) add `pricing`;
      - one new docstring sentence says `spawn_tool_use_ids` reads each tool_use block's `type`, `name` and `id` on an assistant record, and no free-text field.
    - The docstring's two read sentences need no rewrite, because they name `iter_spawn_transcripts` (dispatch 1's `orchestrator_spawns.py` bullet).
  - The dispatch stops only if the file is still past 1,000 after that move.
- `claude/.claude/scripts/transcript_analysis/orchestrator_spawns.py`: its module docstring adds `reviewer_yield.py` as a caller. Under `reviewer_yield.py`'s named seam it also takes that seam's rewrites.
- `claude/.claude/scripts/transcript_analysis/review_rounds.py`: `detect_round_windows`' consumer list (:230-233) adds `reviewer_yield.py`.
- `claude/.claude/scripts/transcript_analysis/reviewer_reads.py`: the heading (:780), `_YieldPass` (:735-741), `_yield_pass`'s return (:770) and the pass line (:793-797). Its edits net under 26 lines, for about 985 (row 37).
- `claude/.claude/scripts/transcript_analysis/cost_ledger.py`: after :658, the two stderr lines, built by reviewer_yield's `_orchestrated_active_share_line` and `_orchestrator_coverage_line`. Expected about 740 lines.
- `claude/.claude/scripts/select-tests.py`: `claude/.claude/scripts/transcript_analysis/orchestrator_spawns.py` joins `_REVIEW_BENCH_SCRIPTS_DEPENDENCIES` (:150-164).
- `code-file-size-exceptions.toml`: `select-tests.py`'s ceiling, and `review_rounds.py`'s if its count changes.
- `claude/.claude/scripts/tests/test_transcript_package_module_prefixes.py`: the two new seam files join `TEST_FILES`.
- `claude/.claude/scripts/tests/_review_round_corpus_helpers.py`: two builders, reusing `_orchestrator_spawn_record`, `_orchestrator_return_record`, `_as_sidechain`, `_write_orchestrator_transcript` and `_write_subagent_dispatch`.
  - `_orchestrator_reviewer_round`:
    - it writes an orchestrator transcript through `_write_orchestrator_transcript`, holding the given nested reviewer dispatches, each with its own dispatch and paired-result timestamps, verdict text and optional findings-file write;
    - by default each reviewer's records fall between its dispatch and its paired result;
    - a per-reviewer option places them, findings write included, after the paired result, the shape a background-run reviewer leaves;
    - it writes optional nested `code-writer` dispatches, each with an edit timestamp and path, and every nested sidecar at `spawn_depth=2`;
    - no task-notification record is written;
    - it returns the main-thread spawn and return records for the caller's session file;
    - its callers are the two new reviewer-yield seam files and the cost-ledger test.
  - `_write_orchestrator_reviewer_leak_corpus` builds the sentinel corpus the three leak tests below share.
- `claude/.claude/scripts/tests/test_transcript_reviewer_yield_orchestrator.py` (new seam file, expected about 550 lines):
  - Population:
    - one nested `staff-sdet` counts exactly once: table 1 `Dispatches` 1 and `Orch` 1, and `agg["staff-sdet"]["dispatches"] == 1` (fail-first);
    - a nested `staff-sdet` whose own records and findings write follow its paired result, built with the builder's after-result option, counts once and, with no other edit, stays at `Cited` 1 and `Active` 0 (fail-first);
    - a mixed session (fail-first): an inline and a nested findings-found `staff-sdet`, both Active, plus a nested unclassified verdict and a nested zero-finding verdict citing no path. It asserts table 1 `Dispatches` 4 and `Orch` 3, table 2's pooled findings-found `Active` 2, `orchestrated_active` 1 against `active` 2, and the footer's literal text with `findings-found 1 of 2`;
    - a reviewer nested under a main-thread `general-purpose` dispatch, in the same session as a counted orchestrator round, stays out: `Dispatches` and `Orch` count only the orchestrator's reviewer (pass-before guard; mutation: admit every sidechain reviewer block);
    - two sessions that reuse ids, each case fail-first:
      - one session's orchestrator round holds a nested reviewer, and a session with no orchestrator round holds a sidechain reviewer block under that reviewer's id, with its own sidecar. That block stays unscored, so `Dispatches` and `Orch` count only the orchestrator round's reviewer;
      - an unreadable spawn under a spawn id both sessions use counts once in each session, two in all;
    - in an orchestrator-round corpus, `sidechain_turns` equals the corpus's sidechain assistant records (pass-before guard; mutation: move the increment past the admission branch);
    - with a main-file sidechain record before the spawn, the spawn's own transcript is the one read (fail-first);
    - a `review-orchestrator` spawn on a record whose `Skill` block opened a `plan-review` round is read, and its nested reviewer is scored, because reviewer-yield scores reviewer dispatches whatever round they sit in (fail-first);
    - with the shared spy, a session holding an orchestrator round builds its dispatch index once (pass-before guard; mutation: call the generator without `dispatch_index=`).
  - Main-thread-only sessions:
    - a main-thread-only session gives `orchestrated` 0, `Orch` 0 and three zero coverage counts. It is fail-first only because the keys are new, and its docstring says it proves key presence only;
    - over one main-thread fixture, table 1's existing cells and table 2's existing lines equal fixed expected values, and neither the coverage line nor the footer prints (characterization).
  - Share footer:
    - `_orchestrated_active_share_line` over a hand-built `data` with two agent types in each bucket returns the literal line with each bucket's cross-type sums, and returns None when every `orchestrated` count is zero (fail-first).
  - Edits:
    - a nested `code-writer` edit of a cited path after the nested reviewer's paired result gives `Active` 1 and `Edited` 1, and the same edit between the nested dispatch and its paired result gives `Cited` 1 and `Active` 0 (both fail-first);
    - a control pair on one fixture: a sibling nested `staff-sdet`'s findings write after the first reviewer's paired result, with no other edit, leaves the first reviewer at `Cited` 1 and `Active` 0, and the identical write by a nested `code-writer` gives `Active` 1. The write follows the first reviewer's paired result and targets an absolute `/repo/...` path. The sibling's verdict cites no path other than its own findings file, so the row's cells are the first reviewer's.
    - The control pair's first case is shown failing with `_reviewer_write_tool_use_ids` patched to return an empty set. Its docstring says the sibling's write tests the exclusion because, in the default shape, a reviewer's own write precedes its own paired result.
  - Malformed input, each case naming its block's tool and subagent type:
    - `_spawn_tool_use_ids` over two groups of malformed input, beside one valid `staff-sdet` `Agent` block, returns only that block's id (fail-first):
      - a non-dict record, a non-dict `message`, a non-dict block, and a `content` that is a str or a dict;
      - `Agent` blocks typed `code-writer` with an int, list, dict and empty-str `id`;
    - an orchestrator transcript holding a non-dict block, a str and a dict `content`, and those four `code-writer`-typed `Agent` blocks, beside one valid nested `staff-sdet`, lets the run complete and scores that reviewer (fail-first);
    - a `code-writer`-typed `Agent` block with a list `id` on a `general-purpose` sidecar, in a session holding an orchestrator round, leaves the report complete with counts equal to the same fixture without that block (pass-before guard; mutation: test membership before the reviewer-type filter).
    - No case puts an unhashable `id` on a reviewer-typed spawn block or a non-dict record or `message` in a run-level fixture, since the unchanged pre-pass raises on those.
- `claude/.claude/scripts/tests/test_transcript_reviewer_yield_orchestrator_coverage.py` (new seam file for the coverage counts and the window, expected about 400 lines):
  - Coverage counts, each printed line asserted as its literal text with every zero field:
    - the print gate through `cmd_reviewer_yield`, where each of three corpora prints the line (fail-first):
      - one with only reads;
      - one with reads and an unresolved nested reviewer but no unreadable spawn;
      - one with only an unreadable spawn;
    - an orchestrator spawn with no sidecar prints the line alone in the no-dispatches branch, and beside an inline reviewer (fail-first);
    - a spawn record that appears twice counts once;
    - two distinct unreadable spawns count two;
    - two spawn blocks with non-str ids count two;
    - a readable round and an unreadable one in one session score the readable round's reviewers and print `1 read, 1 had no readable transcript`;
    - a nested reviewer block on a readable transcript with no sidecar is not scored and counts once in `orchestrator_reviewer_dispatches_unresolved`;
    - a hook-denied orchestrator spawn, built with `_routing_deny_record` (_routing_guard_helpers.py:40-48), adds nothing (pass-before guard; mutation: skip the denial filter), and the same fixture with no denial prints the line (fail-first).
  - Window:
    - a nested dispatch at exactly `until_ts` is excluded (pass-before guard; mutation: drop the `until_ts` check from the nested path), and one at exactly `since_ts` is included (fail-first);
    - a round whose spawn is in the window but whose nested dispatches straddle `until_ts` scores only the in-window ones (fail-first);
    - a round whose spawn precedes `since_ts` and whose nested reviewer dispatch follows it scores that reviewer, `Orch` 1, with `orchestrator_transcripts_read` 0 (fail-first);
    - a nested dispatch before `--since` is not counted (pass-before guard; mutation: drop the `since_ts` check from the nested path), and an unreadable spawn before it is not counted (fail-first).
- `claude/.claude/scripts/tests/test_transcript_reviewer_yield_redaction.py`: one leak test over `_write_orchestrator_reviewer_leak_corpus`, run with `--redact`. Expected about 320 lines (row 37).
  - The corpus holds a nested `staff-` reviewer type built on `_LEAK_SENTINEL_PREFIX`, whose last text is a classified verdict citing a sentinel-named `/repo/...` path, with a sentinel Write blob, Write target and `cwd`.
  - Its orchestrator, nested and unreadable spawn ids are sentinels too, and a nested `code-writer` edits the cited path.
  - No sentinel reaches stdout, stderr, `caplog` or `recwarn`.
  - Each input channel has a positive control, a printed count that channel moved, as test_transcript_reviewer_reads_command.py:318-344 does.
- `claude/.claude/scripts/tests/test_transcript_reviewer_reads_report.py`, expected about 700 lines (row 37):
  - the heading (:206) and pass-line (:210, :570) expectations;
  - `fake_yield_data` (:528-541) gains the three coverage keys, the `orchestrated` row key and the `agg2` orchestrated keys, so the stub matches the real return (row 33). The three coverage counters and `reviewer_transcript_read_errors` take pairwise distinct values, and the orchestrated keys take non-zero ones;
  - over the stub, the pass line and the yield rows are compared whole with `==` through `_printed_line`, so a swapped counter or a printed orchestrated key fails;
  - through the real `_yield_pass`, a fixture modelled on the no-meta-sidecar case at :573-582 gives the four counters pairwise distinct values: one unreadable reviewer transcript, unreadable orchestrator spawns with no sidecar, readable orchestrator transcripts, and nested reviewers with no sidecar on them;
  - the same fixture's pass line is compared whole with `==`;
  - over the leak corpus, the yield section prints no sentinel.
- `claude/.claude/scripts/tests/test_transcript_cost_ledger.py`, expected about 960 lines (row 37):
  - `TestCostLedgerRecordParity`: one test whose in-week reviewers are ten findings-found and ten zero-finding dispatches nested in one orchestrator round, with a nested `code-writer` editing each findings-found citation and one later unrelated edit.
  - The round's spawn and one more zero-finding nested dispatch fall just before the week's start. That dispatch's paired result and an edit of its cited path fall inside the week, so a window leak would make zero-finding `Active` 11 and `Edited` 1 and lower the gap.
  - It asserts the recorded `reviewer_gap_pp` equals the literal 100.0, and equals `_reviewer_gap_pp` over a direct `compute_reviewer_yield_data(..., since_ts=week_start, until_ts=week_end)` call, as :470-473 does. Fail-first: the column is empty before the change.
  - `--record` over the parity corpus plus one unreadable in-week orchestrator spawn prints the share line and the coverage line on stderr, each spelled out as literal text (fail-first).
  - `--record` over the leak corpus sends no sentinel to stdout, stderr, `caplog` or `recwarn`.
- `docs/transcript-analysis.md`, every changed sentence stating present behavior with no "now", "used to" or "this change" wording:
  - :370: the purpose names main-thread and `review-orchestrator`-run dispatches. The omission sentence gives way to two: a reviewer that a main-thread `review-orchestrator` dispatch runs is counted, read from the orchestrator's own transcript, and one nested under any other subagent type is not counted. Neither says such nesting never occurs.
  - :370 also ends with one sentence saying the subcommand is not a publication instrument and pointing to `docs/private-project-redaction.md` § "Publishing a tooling measurement", as :788 does.
  - :386-403: the sample is re-rendered with made-up cells, never ones read from any corpus, that agree with each other and show the coverage line and the table-2 footer:
    - `Orch` is at most `Dispatches`;
    - each table-2 `Dispatches` cell equals its table-1 bucket count;
    - `Edited` <= `Active` <= `Cited` <= `Dispatches`.
  - :405: the coverage line's three counts, each counting distinct ids per session.
    - A non-zero `had no readable transcript` or unresolved count can include a dispatch that never ran, as author-outcome's Unreadable transcripts bullet (:2211) says of its own count, so neither shows a failed join by itself.
    - A failed join on a depth-2 meta with no usable `toolUseId` also raises the meta-read-error count.
    - A round straddling a window edge can score nested dispatches whose spawn falls outside the window.
    - An unreadable orchestrator transcript whose spawn precedes the window is counted nowhere, and its in-window nested reviewers are lost, so the line undercounts at the window's leading edge.
  - :407: `Orch`'s and the footer's definitions, `Active` and `Edited` measured from each dispatch's paired result on both paths, and rates pooled across both paths.
  - :407 also gains one sentence stating the known bias with no figure: a background-run reviewer's paired result can be its launch acknowledgement, so an edit made while that reviewer still runs can count as after it, for nested and main-thread dispatches alike.
  - :407's timing sentence and its figure give way to one sentence naming both re-reads, of reviewer transcripts for the write exclusion and of orchestrator transcripts for the nested population, with no figure.
  - :1508: one clause saying `--record` also prints reviewer-yield's share and coverage lines to stderr, pointing to `docs/cost-ledger.md` for what an operator does with them.
  - :2094: the yield figures hold main-thread and `review-orchestrator`-run dispatches, and a reviewer nested under any other subagent appears in the read figures only.
- `docs/cost-ledger.md`: after :35-38, one paragraph on `reviewer_gap_pp`. It names no date: every sentence is keyed to the checkout that recorded a row, and the CHANGELOG entry marks which checkouts count `review-orchestrator`-run reviewers.
  - Population: a row recorded by a checkout whose `reviewer-yield` counts reviewers a main-thread `review-orchestrator` dispatch ran holds them in any week with such a dispatch. `review_orchestrator_routing` makes those rounds routine on an account that turns it on, and an explicit request can start one on any account (rows 36, 48). One row can mix accounts (row 36).
  - Older rows: for an account with `review_orchestrator_routing` on, a row recorded by a checkout without that counting left out every reviewer its orchestrator-routed `/code-review` rounds ran.
  - Rows recorded by either kind of checkout measure Active and Edited from each dispatch's paired result, so the threshold does not differ between them.
  - Comparability: a row recorded by a checkout that counts them and one recorded by a checkout that does not are not comparable on this column alone, whatever their dates.
  - Recorded rows are never recomputed and transcripts expire, so the series cannot be backfilled across the boundary.
  - `--note`: when `--record` prints its share line or its coverage line to stderr, the row holds `review-orchestrator`-run reviewers or missed orchestrator transcripts, and the operator carries those lines' counts into `--note`.
  - Common causes of a population change the note records: turning `review_orchestrator_routing` on or off, or changing the declared accounts. A key flip moves dispatches between the inline and orchestrator paths without changing whether they count, so its note records the share and coverage, not a dispatch-count change.
  - The stderr lines are local counts for the operator's `--note`, not figures for a PR, issue or other public artifact.
  - A non-zero `had no readable transcript` or unresolved count can come from a transient read failure, which `--record --force --note` re-records while the week's transcripts survive. A persistent one can only be noted.
  - The paragraph describes recorded rows, not code, so it stays true under either kind of checkout. The PR body's rollback note says a revert keeps it.
- `docs/transcript-analysis-architecture.md`:
  - `reviewer_yield.py`'s section (:249-259) names the nested population, the reviewers of every agent type in `review_rounds._ROUND_OPEN_AGENT_SKILLS`, and its imports of `orchestrator_spawns` and `review_rounds`;
  - `orchestrator_spawns.py`'s section adds `reviewer_yield.py` as a caller, and under `reviewer_yield.py`'s named seam it takes that seam's rewrites;
  - `review_rounds.py`'s section (:291-293) adds reviewer_yield as a `detect_round_windows` consumer;
  - the Tests section's reviewer_yield sentence (:949-951 after dispatch 1) names the two new seam files.
- `CHANGELOG.md`, `[Unreleased]` under `### Changed`: one entry, qualitative with no figure.
  - reviewer-yield counts reviewers that a main-thread `review-orchestrator` dispatch runs, and adds table 1's `Orch` column, a table-2 share footer and a coverage line.
  - Every dispatch keeps its paired-result Active/Edited threshold, so a main-thread-only corpus's existing cells and rates are unchanged.
  - `cost-ledger --record`'s `reviewer_gap_pp` and reviewer-reads' yield section follow, and `--record` prints the coverage and share lines to stderr. `docs/cost-ledger.md` says when an operator notes a recorded row's population.
  - Figures are recomputed from surviving transcripts, so a re-run differs from an earlier published figure for any window holding a `review-orchestrator` round. Recorded cost-ledger rows are not recomputed.

Reuse:
- `review_rounds.detect_round_windows` and `spawn_round_skill`
- `corpus._index_subagent_dispatches` and `_parse_jsonl_records`
- `pricing.dedup_turns_by_request_id`, in author_outcome only
- reviewer-yield's pre-pass, edit index and tool-result map, unchanged
- `_routing_deny_record`
- the shared dispatch-index and sidecar-parse spies, and the test builders named above

Projected diff: ~2,150 lines, about 645 in dispatch 1 (535 insertions and 86 deletions as staged, plus the 24-line consumer test) and 1,500 in dispatch 2, roughly two-thirds of it tests.

## Verification

1. Each dispatch runs the two commands under Critical files from the worktree root and returns the selection line.
2. Dispatch 1 changes no output: test_author_outcome.py and every `test_transcript_routing_guard_*.py` pass. `git diff --stat` shows no routing-guard test file. test_author_outcome.py's diff is only what its Critical files bullet names: the two helper moves, the `_ORCHESTRATOR_AGENT_TYPE` swap and the second mapped-skill tests with their static builder.
   - Each dispatch-1 test that names a mutation under Critical files fails under that mutation of dispatch 1's code, which is then restored. These are the three second mapped-skill tests in test_author_outcome.py, and the mapped-skill and lazy-parse tests in test_transcript_orchestrator_spawns.py.
3. After dispatch 1's commit, the main session runs a read-only probe from a scratch script. It checks row 6 and decides whether dispatch 2 starts.
   - Scratch handling, for this step and step 8: one owner-only directory made with `mktemp -d` outside the repository holds the script, every report and the recorded time. The script sends both output streams of every command it runs, and its own exception text, to files there, and prints only the words and counts named here. The directory is deleted once step 8's words are derived.
   - Scope: only this repository's own session files on the active account, the set `--this-repo` with a single top-level `--config-dir` resolves.
   - Rule, fixed before the run: on each `review-orchestrator` sidecar, a reviewer-typed `Agent` tool_use block is eligible when its paired tool_result exists and does not carry `is_error`, which excludes hook-denied calls (denials.py:27) and errored ones. An eligible block matches when some `.meta.json` in the session's flat `subagents/` directory carries its id as `toolUseId`. No `spawnDepth` key selects the metas.
   - It prints one word, which decides whether dispatch 2 starts:
     - `holds`, when every eligible block matches: dispatch 2 starts;
     - `partial`, when some but not every eligible block matches: the run stops before dispatch 2 starts and goes to the engineer, who decides whether it starts;
     - `fails`, when no eligible block matches: the run stops and goes to the engineer, as after `partial`;
     - `none`, when no block is eligible: the run stops and goes to the engineer, as after `partial`, and row 6 stays unverified;
     - `error`, when the probe raises: the run stops and goes to the engineer, as after `partial`.
   - Beside the word it prints three counts, of eligible, matched and excluded blocks, with no id or path.
   - The same step times step 8's report command on dispatch 1's commit, for step 8's comparison. It runs in the Bash tool's background mode, and dispatch 2 starts only after its completion notification. The recorded time is the lower of two runs, taken with no dispatch, test run or review round running alongside.
4. Dispatch 2's fail-first tests fail on dispatch 1's commit, and its characterization tests and pass-before guards pass there. Each pass-before guard fails under its named mutation of dispatch 2's code, which is then restored.
5. test_transcript_reviewer_yield.py passes with no edit, and test_transcript_reviewer_yield_redaction.py's existing tests pass unedited, which is the main-thread-only regression check. The evals tests that `select-tests.py` selects through `_REVIEW_BENCH_SCRIPTS_DEPENDENCIES` pass.
6. `claude/.claude/tests/test_code_file_size.py`, test_select_tests.py's dependency ground truth and `test_transcript_package_module_prefixes.py` pass, and each file's line count sits near its expected count under Critical files. Run them by name if the selection line does not list them.
7. With the Grep tool: `main-thread reviewer dispatches` no longer appears in reviewer_reads.py, "never appears here" no longer appears in docs/transcript-analysis.md, and `parent-only vs` appears in neither docs/transcript-analysis.md nor reviewer_yield.py.
8. After dispatch 2, the main session runs local, read-only probes from step 3's scratch directory, under its scratch handling and over its scope. Each runs in the Bash tool's background mode so the default timeout cannot cut it short, and each prints only the words named here, or `error` when its command fails.
   - The report command is `reviewer-yield --this-repo --since 30d --redact`, run through `scripts/venv-run.sh python3 claude/.claude/scripts/transcript-analysis.py` with a single top-level `--config-dir` naming the active account. Its words:
     - `orch: nonzero`, when some `Orch` cell is non-zero;
     - `orch: zero`: stop the run before the PR opens and go to the engineer. Every `Orch` cell is zero and the coverage line prints, so orchestrator rounds were seen and no reviewer was scored.
     - `orch: none`: tell the engineer, and claim no exercise of admission on real data in the PR body. Every `Orch` cell is zero and no coverage line prints, so admission was not exercised on real data.
   - Wall-clock: the report command on dispatch 2's tree against step 3's recorded time on dispatch 1's commit, on the same day with the same window and scope, timed as step 3's was. The bound, stated before either run, is at most 1.25 times the step-3 time. It prints `within bound` or `over bound`, and `over bound` goes to the engineer before the PR opens.
   - Every word and count from steps 3 and 8 goes to the engineer in the session. None reaches a commit, PR body or issue, and neither does any table, header line, figure or timing (CLAUDE.md § "Redact private-project-identifying content"). A word reaches the PR body only when the owner authorizes it case by case under `docs/private-project-redaction.md` § "The owner can authorize one figure, case by case", cited beside it with the command that produced it.
   - Before the PR opens, the session checks that the PR body carries three items:
     - row 6's status, "verified" or "unverified", which is the decision step 3's gate took;
     - the Done-when statement naming the `Orch` column as the one additive change to a main-thread-only run;
     - the rollback note: a revert keeps the `docs/cost-ledger.md` paragraph, which describes rows already recorded and stays true under either kind of checkout.
9. Before the PR opens, file the review-bench miner's issue with `gh issue create`. Its body carries row 19's needs, the predicate fold that Out of scope defers, and the candidate-set change. The PR body and its Out of scope note cite the issue's number.
10. Before the PR opens, file the return-keyed completion issue with `gh issue create`, under a title naming reviewer-yield's Active/Edited threshold. The PR body and its Out of scope note cite the issue's number. Its body carries:
    - the change: measure each reviewer dispatch's Active/Edited threshold, main-thread and nested alike, from the reviewer's return instead of its paired result, which can be a launch acknowledgement;
    - the open question: whether the finish signal is the reviewer's own last assistant record or the parent transcript's task-notification record naming the `Agent` tool_use id (row 42);
    - the facts held: the notification's shape is undocumented and unverified, and the last record is a stand-in that holds only while no resume appends to a reviewer's file (rows 15, 28);
    - that the change moves main-thread figures, so it needs its own `docs/cost-ledger.md` boundary note;
    - the follow-up's other consumers: author-outcome's and routing-guard's completion keep the same launch-position limitation, and return-keying them is a separate design because they order a completion index against round-open indices.

    Both issues' titles and bodies draw only on this plan's prose and public code references. They quote no probe word, no record shape seen only in a local transcript, and no figure, timing or private identifier. The session reads each title and body against CLAUDE.md § "Redact private-project-identifying content" before running `gh issue create`.

## Out of scope

- The review-bench miner learning orchestrator rounds, which goes to a separate issue (row 22), filed before the PR opens (Verification step 9). The shared find-and-read would give it only its first step: an orchestrator round also needs nested reviewers' Reads, nested reviewer scans and a between-rounds edit rule, and it changes the candidate set behind the bench's labels (row 19).
- Folding the miner's local `_reviewer_dispatch_tool_use_ids` (mine_review_rounds.py:94-110), which restates reviewer-yield's spawn predicate, into reviewer-yield. This change edits no miner file, so that cleanup belongs with the separate issue's miner edits, and the issue's body names it.
- Return-keyed completion for author-outcome and routing-guard. They order a dispatch's completion index against round-open indices (author_outcome.py:428-458, :480-498), not timestamps. Return-keying them is a separate design. Issue 1711 scopes reviewer-yield. Verification step 10's issue carries them.
- Per-path rates, or rows split by path, in reviewer-yield, and an `Orch` breakdown in reviewer-reads' yield section (rows 20, 32, 40). A per-path filter flag on reviewer-yield is later work, which the `agg2` orchestrated keys keep cheap.
- Return-keyed completion for reviewer-yield's Active/Edited threshold, which goes to a separate PR after this one (row 39). Its home is the issue Verification step 10 files. Its items:
  - a `completion_ts` field on `_ReviewerTranscriptScan` and a `_dispatch_threshold` helper taking the `max()` of it and the paired result;
  - the choice of finish signal, the reviewer's last assistant record or a parsed task-notification record (row 42);
  - acknowledged-dispatch fixtures, a builder that defaults to them, and the tests that pin the moved threshold;
  - a private old-versus-new threshold comparison run;
  - the threshold's docs, CHANGELOG and `docs/cost-ledger.md` boundary text.
- Recomputing recorded cost-ledger rows. The ledger refuses to rewrite a recorded week without `--force` and computes only the current week (row 11), and `docs/cost-ledger.md` marks the change.
- A cost-ledger column marking the definition. The parser matches the header line exactly (row 36), so a column would need every stow user's ledger file migrated.
- cost-ledger printing reviewer-yield's existing `meta_read_errors` and `transcript_read_errors`, which it does not print today. Only the coverage and share lines reach its stderr.
- A reader of a `.meta.json`'s `parentAgentId` or a record's `agentId` (M2).
- Any change to reviewer routing or to any reviewer agent, and #1413's per-lane disposition mix, which the issue excludes.
- Editing test_transcript_reviewer_yield.py. Its nested-write test (:1070-1108) still holds, because its sidechain dispatch sits on no orchestrator transcript. This plan's new reviewer-yield tests go to seam files (row 8).
- `docs/case-studies/reviewer-read-field-baseline.md`, which quotes the old reviewer-reads heading, because it is a preserved record.
