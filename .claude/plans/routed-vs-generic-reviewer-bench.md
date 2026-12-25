# Compare routed specialist reviewers with generic reviewers on known defects

## Context

Make the shared review-bench edits that a comparison of `/code-review`'s routed specialist reviewers with generic reviewers needs, as the first PR of that study.

Ask: GitHub issue #1712, "Compare routed specialist reviewers with generic reviewers on known defects".

`/code-review` dispatches specialist reviewers by change type, and no existing measurement compares them with a generic reviewer. `reviewer-yield` has no generic arm. It also credits any later edit to a cited file, so it cannot separate a real defect from the default ADDRESS disposition. The issue asks whether the routed fan-out finds more real defects than generic reviewers given the same diff, and at what cost, across three arms:

- A: current routing.
- B: one generic reviewer whose prompt names no concern.
- C: N generic reviewers, with N matched to arm A's dispatch count on that case. This separates the value of specialization from the value of more independent samples.

Why now: #1114's review bench (`evals/review_bench/`) supplies a known-defect set, per-arm recall, blind adjudicated precision and same-model runs. It is not frozen yet, so edits to the files its freeze will hash are still cheap. A separate issue will decide routing changes from the study's result, and it cannot start without the measurement.

Intended outcome: the bench can render a reviewer outside its lens set, record a reviewer's own turns and tokens, and run a judge through one shared helper. The plan also names the record that PR 2's plan starts from. The instrument, its pre-registration, the runs and the report are later PRs. Changing routing, or editing or removing any reviewer agent, is outside this work.

## Approach

Extend the review bench instead of building a second instrument, and ship the bench's share of that work first. PR 1 is this plan plus three small edits to the bench:

- a renderer that accepts reviewers outside the bench's lens set;
- a record of what each reviewer run spent, or of why that is not known;
- one helper that runs a judge and cleans up after it.

PR 2's plan settles the study's own design and the review findings on it (row 32). "Where PR 2's plan starts" names the record that plan reads.

### Why extend the bench

The study can run one reviewer per session, as the bench does today, and assemble its arms from those runs (row 6). It then reuses the bench's fixtures, runner, run store, validity checks, recall judge, blind ordering and interval code.

Alternatives set aside:

- **A separate instrument.** It would copy the fixture builder, the runner's validity checks, interruption recovery, the judges' launch path and the intervals. That is the overlap the engineer named (row 1).
- **A runner that dispatches several reviewers per session.** It would change the bench's one-dispatch validity rule for no gain, because production reviewers do not see each other's output (row 7).
- **Making the study's reviewers bench lenses, and its arms bench arms.** This plan could do that and declines (row 22):
  - A baseline run dispatches only the reviewer that owns the defect, and a later arm is a read-rule edit of a frozen snapshot. Neither combines several reviewers' findings on one change, so the study would still need its own routing, judge and arithmetic.
  - Both studies would share one freeze. After it, an edit to a frozen file for either study would force both to rerun.

### Why these three edits

| Edit | Why the study needs it |
|---|---|
| `render_bench_agent` | `render_arm_agent` refuses an agent with no read clause. That excludes a generic reviewer, `staff-product-engineer` and `staff-data-engineer`. |
| Reviewer usage on `RunRecord` | The issue asks for tokens, cost and turns per arm. The bench records only the stream's result event, which may leave out the subagent (row 16), and it deletes the transcript when the block ends (row 30). |
| `run_judge_and_clean_up` | The pooled measure needs a judge of its own (row 23). `run_judge_with_retry` already launches and retries a judge. The sequence of calling it and then deleting the session store and fixture directory exists only as two copies inside `run_defect_judges`, so a new judge would need a third. |

**Order.** PR 1 merges before PR 2 because PR 2 imports these edits. It no longer races #1114's freeze, which waits for this study's smoke run (row 31). Below, a "hashed file" is one that the freeze hashes. Two things follow from the hold:

- A later PR of this study may still edit a hashed file. An edit whose shape depends on the unsettled design therefore stays out of PR 1, and "Out of scope" lists each one.
- The study's smoke is the first time these edits run against a live `claude` session. A defect it finds costs a fix and not a repeated baseline.

**Folding the edits into PR 2** is the alternative set aside. The hold makes it workable, but it would add about 820 lines to a PR already estimated at about 2,400, after the engineer chose to split (row 24).

### The hold on #1114's freeze

#1114's freeze waits until this study's instrument has passed its smoke run (row 31). The hold reaches #1114 as a comment on that issue (row 40), which PR 1's session has posted (row 79). The comment links #1712 and says what "the study" and any other term of this plan mean, because a reader of #1114 has not seen this plan. It lists no pass criteria, because PR 2's plan designs the smoke and defines its pass (rows 59 and 60). It states:

- **The hold and its reason.** Nobody runs `freeze` for #1114 until the release is posted there, because the study in #1712 may still edit hashed files. After an earlier freeze, each such edit would mean rerunning every arm.
- **What ends it.** The study's instrument passes its smoke, as the study's next plan defines a pass, on hashed files that are on `main`. A pass of #1114's own `smoke` command does not end it.
- **Who releases it.** The study's session posts the release on #1114 after the engineer approves its text. The release names a commit on `main` that holds the tested files, and #1114 freezes from a checkout that contains that commit. If the study stalls or is dropped, only the engineer ends the hold.
- **How it can return.** The study may have to edit a hashed file after the release and before #1114 freezes. Before it makes that edit, its session posts on #1114 that the hold is back, after the engineer approves that text. The hold then ends the same way as before.
- **What it means for #1114.** Only `freeze` is held. A #1114 smoke run before the release may have to be repeated, because `freeze` refuses a smoke of different harness files (row 50). The hold also delays #1114's baseline, #1115's arm on the same bench, and the study's own campaign, which waits for that baseline. #1712 lists the baseline as a blocker, but only the campaign waits for it. The study's smoke run does not (row 79).

The release, and any post that the hold is back, carries no measured value, command output, record text, path or run ID. The comment is posted, so only the engineer can change what ends the hold.

### Design of the edits

**Renderer.** `render_bench_agent(agent_name, production_text)` returns the bench copy of any agent file, with the name `bench-<agent_name>`, `model: inherit` and `tools: Read, Grep, Glob`. It has no hook for editing the body. Every refusal concerns the frontmatter or its closing line, so a caller may change the body before or after rendering. It refuses:

- text whose frontmatter cannot be split from the body or loaded as a YAML mapping;
- text whose declared tools lack Read, Grep or Glob;
- text whose closing `---` is not alone on its line;
- a result whose frontmatter does not read back as the bench's name, model and tools;
- a result whose frontmatter holds a key that is not a scalar tagged as a plain string (row 75). A key tagged `!!merge` pulls its value into the top level on load, whatever the key's text. A mapping used as a key can load as a plain key such as `hooks` when it is tagged `!!str` (row 80);
- a result whose frontmatter repeats a key, or holds a key other than `name`, `description`, `model`, `effort`, `tools` and `skills` (row 43).

The key check reads the YAML node tree (`yaml.compose`), because a loaded mapping hides a repeated key. `tools :` and `"tools":` therefore both count as `tools`. It runs after the read-back check, so the existing error messages do not change.

`render_arm_agent` reads the production file, calls the renderer, and then substitutes the function-context clause in the rendered body. The closing-line and key refusals are new for it. None of the nine reviewer files trips them.

**Reviewer usage.** Each run records its reviewer's turns and the five token classes that `pricing` counts: input, output, cache read, 5-minute cache write and 1-hour cache write. It records no dollar figure, because rates can be applied later and the counts cannot be recovered (row 37).

Six new `RunRecord` fields hold the values: `reviewer_turns`, `reviewer_input_tokens`, `reviewer_output_tokens`, `reviewer_cache_read_tokens`, `reviewer_cache_write_5m_tokens` and `reviewer_cache_write_1h_tokens`. A seventh, `reviewer_usage_missing_cause`, says why they are None (row 63). The four existing token fields keep their names, their source (the stream's result event) and their combine rule.

The rules:

- Every transcript in the run's `subagents/` directory counts, because a run that dispatched twice paid for both. The dispatcher's own transcript does not count.
- `pricing.dedup_turns_by_request_id` merges the records of one API call. It gets the whole record list, because it treats split records differently from adjacent ones (row 41):
  - adjacent records count once, with the last record's output tokens;
  - records split by a tool result count once only when their usage is identical.
- An output count is summed as the transcript gives it. PR 1 does not check that it is the call's final count (row 72).
- A record synthesized for an API error is not a turn. Either mark shows one: a true `isApiErrorMessage`, or the synthetic model ID. One predicate in the new module holds that rule, and the runner's two existing checks call it. The reader drops these records after the merge and before it checks that a turn is usable, because real transcripts hold some with no `requestId` (row 62).
- A torn last line is skipped, even one cut inside a character. A timeout can kill a run mid-write, and the spend before that still counts.
- A turn is usable only when its usage holds all five counts. A missing count is never read as zero (row 46). The two cache-write counts come only from the nested `cache_creation` block, because the flat total cannot be split by lifetime.
- A turn with no `requestId` is not usable, because the dedup would count each record of that call as its own turn (row 53).
- All six values are None when any of the run's transcripts cannot be trusted: no transcript, an unreadable file, any other line that is not a JSON object, or an unusable turn. They are also None when no turn was recorded.
- A bad transcript never raises, because an exception in a worker aborts the block. One guard covers the read, the merge and the sum.
- A retried run carries the sum over its attempts, or None in all six when any attempt has None (row 42). A killed attempt that has counts adds only what reached its transcript, so that sum can be low. `attempts` above 1 marks every retried run.

A reviewer run whose six values are None records one cause, and a run that has the values records None as its cause. The causes are:

| `reviewer_usage_missing_cause` | When |
|---|---|
| `no-session-transcript` | The run left no session transcript to start from, for example because its prompt was blocked. |
| `no-reviewer-transcript` | The run's `subagents/` directory is absent or holds no transcript. |
| `malformed-line` | A line other than a torn last one is not a JSON object. |
| `missing-request-id` | A turn has no `requestId`. |
| `incomplete-usage` | A turn's usage is not an object, or lacks one of the five counts. |
| `no-turns` | The transcripts hold no turn. |
| an exception's type name, such as `PermissionError` | The guard caught that exception. An unreadable file ends here. |

The rules for the cause (row 67):

- It never holds an exception's message, a file name or any other text from the run, because a message can hold a path and run records may be quoted.
- When several causes apply, the record keeps the first one found, reading the transcripts in name order.
- A retried run keeps the first cause in attempt order. That is the second attempt's cause when only the second attempt lacks usage.
- A judge's record leaves all seven fields None, because a judge run has no reviewer.

**Judge helper.** `run_judge_and_clean_up(ctx, *, launch, run_store)` runs a judge with its retry, deletes its session store and fixture directory, and returns the record. Its docstring says that `ctx.fixture_dir` must be a directory the caller made for this judge run. `run_defect_judges` calls it in place of each of its two copies.

### Where PR 2's plan starts

PR 2 gets its own `/plan-it` run and plan file. That plan settles the study design, and the contents and order of every later PR. A comment on #1712 sends its reader to this section by its heading (row 65), so the heading keeps its name.

Its record is thirteen local files, which this plan points at and does not restate. Row 39 names the saved draft and round 3's findings. This plan adds round 4's findings (row 51).

PR 1's session copies the files to `~/.local/share/review-bench-data/routed-study-design/` on the same machine (row 52), because routine cleanup can delete the worktree that holds the originals once PR 1 merges. The originals are gitignored, in `agent-reviews/` of the worktree for branch `GH-1712/routed-vs-generic-reviewer-bench`. The copy stays until PR 2's plan has merged. PR 2's plan run reads all thirteen there before it designs anything:

| Files | What they hold |
|---|---|
| `plan-before-narrowing-GH-1712.md` | The full earlier draft of the study design |
| `<reviewer>-1798098168-GH-1712-routed-vs-ge.md`, six files | Round 3's findings on that draft |
| `<reviewer>-1798100368-GH-1712-routed-vs-ge.md`, six files | Round 4's findings, which name what a summary of round 3 lost |

`<reviewer>` is `staff-backend-engineer`, `staff-sdet`, `staff-platform-engineer`, `staff-product-engineer`, `ciso-reviewer` or `comment-discipline-reviewer`.

Rules for PR 2's plan:

- **The whole issue binds it**, every section of #1712. The publication rules in `docs/private-project-redaction.md` bind it too. It can decline neither. The issue lists #1114's baseline report as a blocker, and that blocks only the study's campaign. The smoke run comes before the baseline, because #1114's `freeze` waits for it (row 79).
- **The engineer's answers bind it.** They are rows 1 to 3, 23, 31, 39, 40, 59 and 76.
- **What this plan hands over binds it.**
  - It defines a pass of the study's smoke, because the hold on #1114's freeze ends on that pass (row 60). The pass covers every edit the study makes to a hashed file. For PR 1's edits it needs at least these:
    - every `ok` reviewer run that needed one attempt has all six usage values set, with turns and output tokens above zero. A retried `ok` run may have none (row 54);
    - every reviewer run without the six values names its cause in `reviewer_usage_missing_cause`. That cause is where to start when a run fails the point above, because the transcript is gone by then;
    - at least one of those one-attempt runs used a reviewer from outside the lens set, rendered by `render_bench_agent`;
    - at least one judge ran through `run_judge_and_clean_up`, its answer was accepted, and its fixture directory and session store are gone;
    - the reviewer's output tokens are compared with a count that does not come from the transcripts, and the study's report calls them unchecked where the rules below say so (row 76). "Above zero" in the first point does not cover this, because a placeholder count passes it (row 72). The rules for the comparison are (row 78):
      - It covers every `ok` reviewer run of the smoke that needed one attempt.
      - The outside count is a final count, so the smoke saves each run's stream. The reviewer's `message_delta` events come first, if the stream carries them. Next is the result event's total for the reviewer's model, less the dispatcher's own final counts, if that total includes the reviewer. A stream `assistant` event is not a final count.
      - If any compared run differs, this point is not met, however many runs match, until the study does one of two things. It corrects the count and repeats the smoke, or it keeps the count and its plan has the report call output tokens, and any cost computed from them, unchecked for every run.
      - If no outside count covers the reviewer, the smoke shows that, and the report calls the same figures unchecked for every run. That meets this point.
      - A match speaks only for its own run. The report says which runs were compared, and that the others were not.
  - It decides two more things about that smoke, each with a reason:
    - whether to repeat session step 3's recount on a headless run. That recount sums the same records as the reader, but it counts one turn per `requestId`. It therefore tests the reader's merge of split records (row 41) and its arithmetic, and not the output counts in the records. Of the points above, only the output comparison could show a call counted twice, and only when an outside count covers the reviewer. Step 3 makes the recount only on an interactive session, and no headless transcript was sampled (rows 46 and 53);
    - whether an edit to a hashed file that the study did not make, such as a new `defects.json` record, voids a pass.
  - Its sessions keep to the comment posted on #1114, for the release, for a hold that returns, and for what waits for #1114's baseline.
  - It decides each item that "Out of scope" leaves to it, with a reason.
- **It answers every finding on the study design**, from both rounds:
  - it cites each one by round, reviewer and number, because numbers repeat across rounds;
  - it judges each one against the finding's own "Required property" text;
  - it gives a reason for every decline.
- **Round 3's five blocking findings** are ciso R1, product R1 and R2, and sdet R1 and R2. Only the engineer can decline one.
- **The findings files govern** where they and the draft disagree. The draft is an unedited record, so it still says "A result in arm A's favor is therefore conservative". Round 3's sdet R8 shows that this does not hold.
- **If a file is missing from the copy**, the run looks in the worktree, then for an archived copy, as `docs/agent-branch-records.md` § "Snapshots" describes. If there is none, it stops and asks the engineer. It does not rebuild the design from this section.

Rows 8 to 15, 17 to 21, 27, 29, 33 and 35 hold evidence for the study design, and nothing in PR 1 rests on them.

### Assumption ledger

**Root:** `/code-review` pays for a routed fan-out of specialists, and nothing measures whether they find more real defects than generic reviewers would, or at what cost.

**Givens:**

- G1. Every session bills the owner's account, so cost scales with the number of runs. Reason: the vendor owns billing.
- G2. Whether a commit from a merged PR branch can still be fetched depends on GitHub. Reason: the provider owns ref retention.
- G3. No change merged after the reviewer agents existed is untouched by routed review. Reason: history cannot be rerun.

**Rows:**

1. The engineer doubts a second instrument, so extending the bench has to be the default. `[engineer-verified: "I am very skeptical about building another instrument."]` anchors: root
2. The engineer left arm A's routing method to this design. `[engineer-verified: "Ask the architect. Again these alternatives should be weighed by the plan-it process"]` anchors: root
3. No step may depend on the engineer reviewing findings one by one. `[engineer-verified: "having me manually review findings is going to grind this process to a halt"]` anchors: root
4. This PR carries the plan, the instrument and the pre-registration, and the runs come later. `[engineer-verified: "Plan, instrument, pre-registration (Recommended)"]` anchors: root — superseded by row24: that this PR carries the instrument and the pre-registration
5. The bench is not frozen: `origin/main` holds no `conditions.json`, `arms/` or `results/` under `evals/review_bench/`. `[verified: git ls-tree -r origin/main -- evals/review_bench]` Whether a smoke campaign has already run is `[unverified]`; if one has, #1114 repeats it. anchors: row1
6. `run_campaign` takes any arm names, and each arm carries its own agent name and fixture directory, with one shared tool set. `[verified: evals/review_bench/runner.py:1743-1755, 1769-1823, 1903-1955]` anchors: row1
7. Production reviewers do not see each other's findings: "spawn on the CODE, not on this review's output (each subagent reads the diff fresh)". Separate runs can therefore stand in for one fan-out. `[verified: claude-skills/skills/code-review/SKILL.md:276]` anchors: row6
8. Of the 27 distinct commits `defects.json` names, one resolves in this clone and four in a sibling clone. `[verified: git cat-file --batch-check in both]` Whether `git fetch origin <sha>` recovers the rest is `[unverified]`, so the design works with none of them. anchors: G2
9. `mine-szz` supplies enough cases. It reads first-parent `main` commits with fix, bug or regression in the subject. `[verified: evals/review_bench/mine_szz.py:28, 337-346]` 785 such commits mention those words anywhere in their message, an upper bound. `[verified: git log --first-parent --grep]` The yield after blame, the size limit and the screen is `[unverified]`; if it is short, more reviewers are reported untested. anchors: row3
10. The ledger cannot serve as the benchmark. Its row has no repository, base-commit or fix-commit field. `[verified: claude/.claude/scripts/review-ledger.sh:700-723]` anchors: row3 — superseded by row33: that a ledger row has no base-commit field
11. Routing is judgment over prose, so it has to be replayed by a model: the table is "reference, not roster". `[verified: claude-skills/skills/code-review/SKILL.md:276-301]` A router session's choices matching a full `/code-review` run's is `[unverified]`. anchors: row2
12. Two models agreeing stands in for `confirm`. The engineer said in the bench plan's session, "I should only be approving where the models disagree." `[verified: .claude/plans/measure-review-quality.md row 70]` Dropping disagreements instead of asking is this plan's choice. `[unverified]` anchors: row3
13. All nine reviewer files have one `## Output format` section, and it is the last one, so it can be replaced mechanically. `[verified: grep of "^## " over the nine files in claude/.claude/agents/]` anchors: row7
14. With independent runs, each arm formula is an unbiased estimate, however many runs each reviewer has. A problem nobody found adds zero to every arm. `[verified: hypergeometric identity, re-derived; a test checks it against full enumeration]` anchors: row7 — superseded by row35: that a test checks it
15. The two-sided sign-test p-value with one dissent is 0.039 at nine cases and 0.070 at eight. `[verified: 2 × 10/2^9 and 2 × 9/2^8]` anchors: root
16. Whether a run's recorded cost and tokens include the subagent "is not established". `[verified: evals/review_bench/runner.py:565-569]` Turns and reviewer tokens are therefore read from the subagent transcript, and the smoke run settles cost. If cost excludes the subagent, the report compares arms on tokens. anchors: root — superseded by row37: that only tokens are left to compare when cost excludes the subagent
17. A subagent's `effort:` frontmatter takes effect under the bench's launch. `[unverified]` If it does not, all arms are affected alike, except that `comment-discipline-reviewer` would no longer run at a lower effort than the rest. anchors: row7
18. The reviewer agents entered in commit 863452ff on 2026-04-27, after 63 first-parent commits, so the early stratum is small. `[verified: git log --diff-filter=A; git rev-list --count --first-parent 863452ff^]` anchors: G3
19. Dollar totals stay out of commits. `[verified: .claude/plans/measure-review-quality.md row 50; evals/README.md, the review bench's "Runtime cost" section]` anchors: G1
20. K = 3, 30 cases, the 10% and 0.1-problem margins and the 12-case quota are this plan's proposals. `[unverified]` Cases are favored over repeat runs because intervals are computed across cases. The engineer accepts or changes them before PR 2 merges, because cases are screened after that. anchors: root — superseded by row32: that this plan proposes these values, which are now PR 2's plan's to propose
21. The pool judge is one extra judge prompt, justified by the two lighter options rejected under "Judging and blinding". Showing it the ownership table may tilt it toward owned concerns, equally for every arm. `[unverified]` anchors: row14 — superseded by row32: the section it cites, which left this plan, and the judge's design, which PR 2's plan settles
22. Changing the bench's lens set, baseline or later arms would not replace the routing package. The bench's rendering changes only the name, model and tool fields and, in one arm, the read clause, so every body keeps production's output section. A baseline run dispatches only the defect's own lens. A later arm is a read-rule change to `arms/current-rule/`, and any changed frozen hash means rerunning all arms. `[verified: evals/review_bench/arms.py:32-45, 117-125, 159-172; evals/review_bench/runner.py:2039-2077; evals/README.md, "Frozen conditions and invalidation" and "Building a later arm"]` anchors: row1
23. The pooled "distinct valid problems per review" measure and its pool judge stays in this plan's scope. `[engineer-verified: "Keep the pooled measure"]` anchors: root — superseded by row32: that the measure and its judge sit in this plan's scope, which is now PR 2's plan's
24. This plan is cut to a `Projected diff:` below 400 changed lines. `[engineer-verified: "Split now"]` anchors: root — superseded by row48: the 400-line limit, for PR 1
25. The cut into three PRs, and their order, is this plan's proposal. The engineer saw it before answering "Split now", but the label does not name it. `[unverified]` anchors: row24 — superseded by row32: the contents and order of the PRs after this one, which PR 2's plan settles
26. An approved plan's Critical files list is its diff's file limit: "Name every file the diff will touch, tests and docs included: once approved, this list is the change's file limit." `[verified: claude-skills/skills/plan-it/SKILL.md:153]` anchors: row24
27. `code-review/SKILL.md` changed in 12 first-parent commits on `main` from 2026-11-24 to 2026-12-23. `[verified: git log origin/main --first-parent --since=2026-11-24 -- claude-skills/skills/code-review/SKILL.md]` anchors: row11
28. The shared edits also change the file-size table. A `.py` file over 1,000 lines must match its recorded ceiling exactly, `runner.py` and the three test files that grow have such rows, and `adjudicate.py` is at 998 lines with none. `[verified: code-file-size-exceptions.toml:506-509, 561-564, 576-579, 586-589; wc -l]` anchors: row24 — superseded by row36: that three test files grow
29. No fixture edit is needed. `build_defect_fixture` and `install_recall_judge_fixture` take a `ConfirmedDefect`, the fixture builder reads only its two commits, and every case has at least one known defect that carries the case's commits. `[verified: evals/review_bench/fixture_repo.py:277-295, 474-481; evals/review_bench/adjudicate.py:294-307]` anchors: row6
30. `cleanup_defect_block` deletes a run's session store, so turns and reviewer tokens must be read inside the run. `pricing.dedup_turns_by_request_id` already merges the several records of one API call. It sits outside the freeze's hash, which is acceptable because no verdict reads these counts. `[verified: evals/review_bench/runner.py:1826-1839; claude/.claude/scripts/transcript_analysis/pricing.py:343-368; evals/review_bench/analysis.py:964-992]` anchors: row16 — superseded by row41: that the dedup merges the records of every API call
31. #1114's freeze waits until this study's instrument has passed its smoke run. `[engineer-verified: "Hold #1114's freeze (Recommended)"]` anchors: root
32. The study design for PRs 2 to 4, and the review findings on it, are settled in PR 2's plan and not in this one. `[engineer-verified: "Move design to PR 2's plan (Recommended)"]` anchors: root
33. A ledger row does name a commit and a tree. From schema 6 it stores `reviewed_head` and `reviewed_tree`, and it pins the tree under a local ref. `[verified: claude/.claude/scripts/review-ledger.sh:669-674, 707, 720; docs/scripts.md:220-243]` The ledger still cannot be the benchmark. A row records only a finding that review raised, so no miss appears. Its disposition does not say whether the finding was real, and it names no fix commit. No other clone holds the pins, so none can replay a row. `[verified: same lines]` How many of this repository's rows still resolve was not counted. anchors: row3
34. The three edits fit any study design that keeps routed specialists, per-arm spend and a pooled judge. `[unverified]` PR 2's plan could still want a different shape, and row 31 keeps that change cheap. anchors: row32
35. No test checks row 14's identity yet, so its tag covers the re-derivation only. `[verified: git ls-tree -r origin/main -- evals/review_bench lists no routing module]` anchors: row14
36. Four test files grow, not three. Adding `reviewer_usage` to the closure test's module list passes the 130-character lint limit, so `evals/test_review_bench_analysis.py` gains a line against an exact ceiling of 1,621. `[verified: evals/test_review_bench_analysis.py:403; code-file-size-exceptions.toml:566-567; pyproject.toml:2]` `adjudicate.py` should end near 996 lines, since the helper is shorter than what it replaces. `[unverified]` anchors: row28 — superseded by row44: that `adjudicate.py` shrinks
37. Turns and the five token classes are enough to price a run later. `pricing` prices 5-minute and 1-hour cache writes apart, so one cache-write count would not do. The reviewer model has no long-prompt tier, so summed counts price the same as per-turn counts. `[verified: claude/.claude/scripts/transcript_analysis/pricing.py:25-34, 140-143, 748-761; evals/review_bench/runner.py:64]` The `fast` and `us` rate variants are not recorded, and no bench run is expected to use them. `[unverified]` anchors: row16 — superseded by row72: that the counts are enough to price a run, which holds only when the output count is final
38. Real subagent transcripts carry `requestId` and `usage.cache_creation` on every assistant record sampled, and tool results often sit between two records of one API call. `dedup_turns_by_request_id` gave one turn per distinct `requestId`. `[verified: a read-only probe of a sample of this session's own subagent transcripts]` No review-bench test scenario carries those fields, so the tests alone cannot show that the reader matches real data. anchors: row30
39. The record PR 2's plan starts from is the local round 3 findings files and the saved earlier draft, which this plan points at and does not restate. `[engineer-verified: "Point at the local files (Recommended)"]` anchors: root
40. The hold on #1114's freeze reaches #1114 as a comment on that issue. `[engineer-verified: "Comment on #1114 (Recommended)"]` anchors: root
41. `dedup_turns_by_request_id` merges adjacent records of one API call. It merges separated ones only when their input, output and cache counts are identical. `[verified: claude/.claude/scripts/transcript_analysis/pricing.py:388-394, 505, 549-569; claude/.claude/scripts/tests/test_transcript_pricing.py:383-396]` A separated pair with different counts would count twice. Round 4's backend reviewer found no such pair in this repository's local subagent transcripts, and that check was not repeated. `[unverified]` anchors: row30
42. A retried run's usage is None when any attempt's is, because `_sum_optional` drops a None and would record a partial total as a whole one. `[verified: evals/review_bench/runner.py:589-607]` An attempt that dispatched no reviewer also gives None, so its run loses a total it could have had. That failure is the dispatcher's, so it should not favor an arm. `[unverified]` anchors: row30 — superseded by row74: the cited lines, which PR 1's edits move
43. The renderer admits the six frontmatter keys that the nine reviewer files use. `[verified: grep of the frontmatter keys in the nine files in claude/.claude/agents/]` A `tools:` allowlist does not bound `hooks`, `mcpServers` or `permissionMode`, and the provider's docs say only plugin subagents ignore those. `[verified: claude-skills/skills/agent-review/REFERENCES.md:16-18, 27]` Which of two `tools` keys Claude Code keeps is `[unverified]`, so a repeated key is refused. anchors: row22
44. `adjudicate.py` should end near 999 lines. The edit removes 17 lines, and the helper and its two calls add about 18. `[unverified]` anchors: row28
45. The smoke run's pass condition, under "The hold on #1114's freeze", is this plan's proposal, because row 31's quote does not define it. The engineer sees it in the comment's text before the comment is posted. `[unverified]` anchors: row31 — superseded by row60: that the pass condition sits under that section and in the comment, since PR 2's plan now defines it
46. Every assistant record in a sample of local subagent transcripts carries all five counts, both cache-write lifetimes included, so refusing a missing count does not blank real runs. `[verified: a read-only jq count over this session's own subagent transcripts]` No headless bench transcript was sampled. `[unverified]` anchors: row38
47. With the tests that review round 4 requires, PR 1 is about 480 changed lines, over row 24's limit. `[unverified]` Whether it may ship at that size is the engineer's open decision. anchors: row24 — superseded by row48: that the decision is open
48. PR 1 ships at about 480 changed lines, over the 400-line limit. `[engineer-verified: "Ship at about 480 (Recommended)"]` anchors: root — superseded by row57: the "about 480" figure
49. The 550-line stop in session step 5 is this plan's proposal, about 15% above the estimate. The engineer saw it in the option's description, but the label does not name it. `[unverified]` anchors: row48 — superseded by row56: that the stop sits above the estimate — superseded by row58: the 550-line figure
50. `freeze` hashes the files of the checkout it runs in and compares them with the hash that #1114's own smoke printed, so it cannot see a study edit that is still unmerged. `[verified: evals/run_review_bench.py:2015-2055; evals/review_bench/analysis.py:1013-1035, 1279-1282]` The release therefore also needs every planned edit to a hashed file on `main`. That is this plan's proposal, and it holds #1114 longer than a smoke run from a branch would. The engineer sees it in the comment's text before the comment is posted. `[unverified]` anchors: row31, row45
51. Round 4's six findings files join the record that row 39 names, because they say what a summary of round 3 lost. Adding them is this plan's choice, and row 39's quote does not name them. `[unverified]` anchors: row39
52. The thirteen files need a copy outside the worktree. `cleanup-merged-branches.sh` removes a merged branch's idle worktree, and unlocks it first when the lock names a dead process. `[verified: claude/.claude/scripts/cleanup-merged-branches.sh:1110-1164; claude/.claude/scripts/_worktree-lib.sh:402-409]` The lighter options fail:
    - A lock that names no process stops that script, but the worktree guard then denies every write in the worktree, PR 1's own review fixes included. `[verified: claude/.claude/hooks/_lib.sh:4039-4071, 4504-4506]`
    - The archive those scripts can write is off by default, and turning it on is the engineer's act. `[verified: docs/agent-branch-records.md:3, 11]`

    `.claude/rules/local-bench-data.md` already names `~/.local/share/review-bench-data/` for bench data kept outside the repository, and it loads for a session that reads `evals/`. `[verified: .claude/rules/local-bench-data.md:1-13]` anchors: row39
53. `dedup_turns_by_request_id` passes a record with no `requestId` through as its own turn. `[verified: claude/.claude/scripts/transcript_analysis/pricing.py:378-380, 399-406]` Row 38's sample found the field on every record, so refusing such a turn should not blank real runs. No headless bench transcript was sampled. `[unverified]` anchors: row41
54. An `ok` run with one attempt dispatched a reviewer, so its usage must be set. A retried `ok` run takes its status from the last attempt, and row 42 gives it None when a discarded attempt dispatched no reviewer. Its record does not say which attempt lacked usage. `[verified: evals/review_bench/runner.py:594-607, 1012, 1025, 1707-1736]` anchors: row42, row45
55. GitHub shows a pull request that links an issue on that issue's timeline, so PR 1's description gives #1712 a pointer to the record with no new public comment. `[unverified]` anchors: row39 — superseded by row65: that the pointer needs no new public comment
56. With the tests that review round 5 requires, PR 1 is about 560 changed lines, over row 48's "about 480" and over row 49's stop. The new module and the test files were drafted and counted by hand, and the other files are estimates. `[unverified]` Whether PR 1 may ship at that size is the engineer's open decision. anchors: row48 — superseded by row57: that the decision is open
57. PR 1 ships at about 560 changed lines, and the judge helper stays in it. `[engineer-verified: "Ship at about 560 (Recommended)"]` anchors: root — superseded by row66: the clause "and the judge helper stays in it", which this row's quote does not cover and row 66's does — superseded by row70: the "about 560" figure
58. The 650-line stop in session step 5 is this plan's proposal, about 16% above the estimate. The engineer saw it in the option's description, but the label does not name it. `[unverified]` anchors: row57 — superseded by row69: that the stop sits about 16% above the estimate — superseded by row71: the 650-line figure
59. The release condition for the hold on #1114's freeze is simplified. `[engineer-verified: "Simplify the condition (Recommended)"]` anchors: root
60. The simplified form is this plan's proposal: the comment states the hold, its reason, what ends it and who releases it, and PR 2's plan defines a pass of the smoke. The engineer saw that split in the option's description, but the label does not name it. The comment's points on a returning hold and on #1114's own smoke were not in that description. The engineer sees them in the comment's text before the comment is posted. `[unverified]` anchors: row59
61. The judge helper stays in PR 1 by this plan's choice. Row 23 keeps a pooled measure with its own judge, so the study needs the helper whatever the rest of its design. `[unverified]` anchors: row57 — superseded by row66: that the helper stays by this plan's choice
62. Real transcripts hold synthesized API-error records with no `requestId`, as the dedup's docstring says. `[verified: claude/.claude/scripts/transcript_analysis/pricing.py:354-357]` The samples in rows 38, 46 and 53 found the field on every record, so they held no such record. A reader that applied row 53's refusal to one would blank a real run. anchors: row53
63. PR 1 adds a seventh new `RunRecord` field, `reviewer_usage_missing_cause`, which holds a fixed path-free cause name when a bench run's six reviewer-usage values are None. `[engineer-verified: "Add the field (Recommended)"]` anchors: root
64. `evals/review_bench_test_helpers.py` joins this plan's Critical files. `[engineer-verified: "Add the helper module (Recommended)"]` anchors: root
65. PR 1's session posts a comment on #1712 once the PR has a number, in the words that session step 8 gives. `[engineer-verified: "Post that comment (Recommended)"]` anchors: root
66. The judge helper, `run_judge_and_clean_up`, stays in PR 1. `[engineer-verified: "Keep it in PR 1 (Recommended)"]` anchors: root
67. The cause names, and the rules for the cause under "Design of the edits", are this plan's proposal. The question behind row 63 did not show them, the use of an exception's type name included. A type name is fixed in code, so it holds no path. `[unverified]` The cause outlives the transcript, because `run_campaign` appends a block's records before it deletes the block's session stores. `[verified: evals/review_bench/runner.py:1941-1945]` anchors: row63
68. The helper module holds the usage-record builder and `API_ERROR_RECORD_FIELDS`, by this plan's choice. `[unverified]` It needs no entry in any list. `select-tests.py` counts a `*_test_helpers.py` file as test support and runs the test files that import it. The harness closure holds only `runner.py`, `adjudicate.py`, `analysis.py` and what they import, directly or through each other, and no bench module imports a test helper. `[verified: claude/.claude/scripts/_named_tests.py:228-236, 317-333, 360-371; claude/.claude/scripts/_timing_split.py:16; evals/review_bench/analysis.py:964, 1013-1035]` anchors: row64 — superseded by row73: the list of what the module holds
69. With the cause field and the helper module, PR 1 is about 620 changed lines, about 30 under the stop in session step 5. That is about 60 over row 57's figure. The two additions account for about 50 of those lines, and their questions gave about 35 and about 15 to 20. The rest is review round 6's test changes. The added lines were estimated and not drafted. `[unverified]` anchors: row57, row63, row64 — superseded by row71: the "about 620" figure and its distance from the stop
70. PR 1 ships at about 758 changed lines. `[engineer-verified: "Ship at about 758 (Recommended)"]` anchors: root — superseded by row77: the "about 758" figure
71. The staged change measures 820 changed lines, 490 of them in tests. `[verified: git diff --cached --numstat, leaving out .claude/plans/]` That is 62 over row 70's figure. The stop in session step 5 moves to 870, about 15% above row 70's figure, which is about the margin that rows 49 and 58 used. The new stop, and reading row 70 as covering 820, are this plan's proposals. Row 70's quote names neither number, so session step 5 gives the engineer both. `[unverified]` anchors: row70 — superseded by row77: that the 820-line size and the 870 stop are only this plan's proposals, and that session step 5 gives the engineer both
72. A transcript's output count can be a placeholder, and the reader sums it as the final count. In a captured headless stream, both `assistant` events of one API call carry the output count from `message_start`. The final count appears in `message_delta` and in the result event's totals. `[verified: evals/fixtures/no-trigger-typo.jsonl]` Those are stream events, so they do not show what a headless subagent transcript holds. Round 4 of this branch's code review reported isolated low counts in this repository's interactive transcripts, each the same on every record of its call, and that check was not repeated. Records that agree therefore do not show that their count is final, and no recount of the transcripts can. The run's own stream is an outside source, but whether it covers the reviewer is not established (row 16). The dispatcher and the reviewer run the same model, so a total per model would mix them. A run record keeps only the result event's totals, so a check against `message_delta` needs a run that saves its stream. `[verified: evals/review_bench/arms.py:26-31; evals/review_bench/runner.py:577-598, 1677-1724]` The smoke point on output tokens under "Where PR 2's plan starts" is this plan's proposal. Only calling output unchecked was set aside, because the price of a run rests on that count (row 37) and the stream may supply it without another run. `[unverified]` anchors: row16, row37 — superseded by row76: that the smoke point's requirement is only this plan's proposal — superseded by row78: that a total per model would mix the dispatcher and the reviewer
73. The helper module holds one constant, `API_ERROR_RECORD_FIELDS`, and four functions: `token_usage`, `usage_record`, `expected_usage_fields` and `usage_fields`. The reviewer-usage, runner and adjudicate test files import from it. `[verified: evals/review_bench_test_helpers.py:8-55; evals/test_review_bench_reviewer_usage.py:10; evals/test_review_bench_runner.py:32; evals/test_review_bench_adjudicate.py:23]` Keeping all of them there is this plan's choice. `[unverified]` anchors: row64 — superseded by row81: that the module holds four functions
74. The `runner.py` and `arms.py` lines that rows 6, 16, 22, 30, 37, 42, 54 and 67 cite are those of the merge base, df88871a, and PR 1's edits move them. `[verified: the start of each cited function or constant at that commit]` Rows 71 to 74 cite the staged change. There, `_sum_optional` and row 42's rule, in `_combine_reviewer_usage`, are at lines 601 to 616. `[verified: evals/review_bench/runner.py:601-616]` The rule stops a None from hiding in a partial sum. It does not mark a killed attempt that has counts. anchors: row42
75. The renderer's refusal of a frontmatter key that is not a plain string scalar stays in this plan's scope. `[engineer-verified: "Keep it (Recommended)"]` anchors: root
76. The requirement that PR 2's smoke compare a reviewer's output tokens with a count that does not come from transcripts, or that the study's report call them unchecked, stays in this plan's scope. `[engineer-verified: "Keep it (Recommended)"]` anchors: root
77. PR 1 at about 820 changed lines, with the stop in session step 5 at 870, stays in this plan's scope. `[engineer-verified: "Ship at about 820, stop at 870 (Recommended)"]` anchors: root
78. The result event's total for the reviewer's model can serve as an outside count, although the dispatcher runs the same model. The dispatcher's own final counts are in the same stream, so they can be subtracted. In the captured stream, which dispatched no reviewer, the `message_delta` counts of 88 and 37 add up to the 125 that the result event gives for the model. `[verified: evals/fixtures/no-trigger-typo.jsonl]` Whether the total includes a dispatched reviewer is open (row 16). A remainder near zero on a run that dispatched one would show that it does not. Saving a stream needs no edit to a hashed file, because `execute_run` and `run_campaign` take the launcher as an argument. `[verified: evals/review_bench/runner.py:1661, 1677, 1933, in the staged change]` The rules for the comparison under "Where PR 2's plan starts" are this plan's proposal, and row 76's quote does not name them. `[unverified]` anchors: row72, row76
79. The hold comment is posted on #1114. It says that #1712 lists #1114's baseline as a blocker, that only the study's campaign waits for it, and that the smoke run does not. `[verified: gh issue view 1114, as review round 7's product reviewer read it]` That the engineer approved its text before it was posted is the posting session's report. `[unverified]` anchors: row40
80. A mapping used as a key gets past a check of the key's tag alone. `!!str {=: hooks}` has the plain-string tag, and PyYAML loads it as the top-level key `hooks`. An untagged mapping key fails to load at all, so the unreadable-frontmatter refusal stops it first. `[verified: yaml.compose and yaml.safe_load run on both shapes]` anchors: row75
81. The helper module holds a fifth function, `subagent_transcript_path`, which the reviewer-usage and runner test files import. It keeps the `subagents/` layout that this PR's new test code relies on in one place. A code-review fix decided after row 73's check adds it, so this row was written before the function existed. `[unverified]` anchors: row64, row73
82. Dropping the requirement that the `from_dict` comment listing the optional keys cover the cause field stays in this plan's scope. `[engineer-verified: "Keep the deletion (Recommended)"]` anchors: root
83. Narrowing the `evals/README.md` sentence to a run's recorded reviewer turns and reviewer tokens stays in this plan's scope. `[engineer-verified: "Keep the narrower claim (Recommended)"]` anchors: root

## Critical files

These are PR 1's files. None is stowed onto a contributor's machine. One `code-writer` dispatch makes all the edits, because the ceilings in the file-size table depend on every other file's final length. "Design of the edits" gives each contract. Existing callers keep their current behavior, except in `render_arm_agent`. It gains two refusals, and a function-context file that fails both the read-back check and the read-clause check now raises the read-back error.

**The three shared edits:**

- `evals/review_bench/arms.py`: extract `render_bench_agent` from `render_arm_agent`, which then calls it, and add the closing-line and key refusals.
- `evals/review_bench/reviewer_usage.py` (new):
  - `extract_reviewer_usage(session_jsonl)` returns the six values and the cause in a frozen dataclass whose field names equal the seven new `RunRecord` fields. It accepts None for a run with no session transcript.
  - The fixed cause names are constants here.
  - `is_synthesized_record(record)` holds the synthesized-record rule.
- `evals/review_bench/runner.py`:
  - `RunRecord` gains the seven fields, each defaulting to None. A comment on the cause field says when it is None: the values are set, the record is a judge's, or it was written before the field existed.
  - `execute_run` fills them whether or not the run passes its validity checks.
  - `combine_attempt_records` combines them over the dataclass's own field list, so none can be left out. It sums the six counts and keeps the first cause.
  - `extract_final_text` and `extract_assistant_efforts` call `is_synthesized_record` in place of their own checks.
- `evals/review_bench/adjudicate.py`: extract `run_judge_and_clean_up` from the two copies in `run_defect_judges`.
- `evals/README.md`: in the review bench's "Frozen conditions and invalidation" section, say that edits to `transcript_analysis/pricing.py` after a freeze also go undetected, although they can change a run's recorded reviewer turns and reviewer tokens.

**Tests and the file-size table:**

- `evals/review_bench_test_helpers.py` (new, row 64): the one home of the reviewer-usage test helpers, one constant and five functions (rows 73 and 81). `evals/test_review_bench_reviewer_usage.py`, `evals/test_review_bench_runner.py` and `evals/test_review_bench_adjudicate.py` import from it. It is a plain module like `evals/process_test_helpers.py`, and it imports no test file.
  - `token_usage` builds a record's usage block. `usage_record` wraps one in an assistant record, and only the reviewer-usage test file imports it.
  - `expected_usage_fields` gives the seven fields a case expects, and `usage_fields` reads them from a run record.
  - `subagent_transcript_path` gives the path of a subagent's transcript, in the `subagents/` directory that belongs to a session transcript. The reviewer-usage and runner test files import it for the cases this PR adds. The runner test file's older cases keep their own paths.
  - `API_ERROR_RECORD_FIELDS`, the one list of synthesized-record shapes, moved out of the runner test file. It now spells the synthetic model ID as the literal `<synthetic>`. The predicate parses that value from transcripts, so a list that read it from `msmr` would pass with a wrong constant (`test-conventions/SKILL.md` § "6. Test data").
- `evals/test_review_bench_reviewer_usage.py` (new): the reader's cases.
- `evals/test_review_bench_fixtures.py`, `evals/test_review_bench_runner.py`, `evals/test_review_bench_adjudicate.py`: cases for the edits above, kept here because they use these files' own helpers.
- `evals/test_review_bench_analysis.py`: add `reviewer_usage` to the modules the harness-closure test names. The helper module is outside that closure (row 68).
- `code-file-size-exceptions.toml`: new ceilings for `runner.py` and the four test files that grow. The runner test file still grows after `API_ERROR_RECORD_FIELDS` leaves it. The three new files are far under 1,000 lines and get no row. `adjudicate.py` stays at or under 1,000 lines and gets no row. If it lands over 1,000, stop and report. Do not trim comments or join lines to make it fit.

**Reuse, not reimplement:**

- `pricing.dedup_turns_by_request_id` merges the records of one API call.
- `msmr.subagent_dir_for_session` finds the transcripts, and `msmr.SYNTHETIC_MODEL_ID` marks a synthesized record.

**Looked at and not reused:**

- `pricing._token_counts` and the `pricing._cache_write_split` it calls read a missing count as zero. The second also reports a flat cache-write total as all 5-minute writes.
- `runner._sum_optional` drops an attempt whose value is None.
- `msmr._iter_assistant_records` skips a bad line silently, and drops the records the dedup's guard needs.

Projected diff: about 820 changed lines, of which tests are about 490, the helper module included. The rest, file by file, is `arms.py` 114, `reviewer_usage.py` 129, `runner.py` 42, `adjudicate.py` 31, `evals/README.md` 4 and the file-size table 10. This is measured on the staged change (row 71). Three code-review fixes decided after that measurement add a few lines: the wider key refusal, `subagent_transcript_path` and the bystander directory in the judge clean-up test. The engineer accepted about 820 lines, with the stop in session step 5 at 870 (row 77).

## Verification

This section covers PR 1.

**Automated:**

```bash
scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py
scripts/venv-run.sh ruff check claude/.claude/ claude-skills/ plugins/ evals/
```

No test launches `claude`. In `evals/test_review_bench_fixtures.py` and `evals/test_review_bench_adjudicate.py` the diff only adds lines, and every existing case still passes.

Renderer cases, each calling `render_bench_agent` itself:

- the real `staff-product-engineer.md` and `staff-data-engineer.md`, which declare Bash and Write, render with `Read, Grep, Glob` only and an unchanged body;
- it refuses each of these, and each case matches its own refusal's message:
  - tools that lack Grep;
  - two `tools:` lines, the second already reading `Read, Grep, Glob`, so the read-back check passes and only the key check can refuse;
  - a `tools :` line that also lists Bash, ahead of the `tools:` line, for the same reason;
  - two `effort:` lines, which the read-back check does not compare, so a key check that counts only `tools` fails this case;
  - a `hooks:` key;
  - an invented key that no list of dangerous keys would name;
  - an allowed key tagged `!!merge` whose value holds `hooks`, so a check of the key's text alone fails this case;
  - a mapping used as a key and tagged as a plain string, `!!str {=: hooks}`, so a check of the key's tag alone fails this case. An untagged mapping key would not reach the key check (row 80);
  - a closing `---` followed by text on its own line.

Reader cases, each asserting the six returned values and the cause. The cause is None in every case that returns values:

- the totals over two API calls are six different numbers, so a swapped field fails, and the dispatcher transcript's own usage is not in them;
- two adjacent records of one call with rising output tokens count once, with the later value;
- two records of one call split by a tool result count once when their usage is identical, and twice when it differs. The second case fails if the reader filters records before the merge;
- two transcripts in one run are summed;
- a synthesized API-error record beside real turns leaves all six values equal to the real turns' totals. The record carries no `requestId` and no `usage`, so a reader that checks for a usable turn first returns None and fails. The case runs in each of the three shapes `API_ERROR_RECORD_FIELDS` lists: flagged only, synthetic model only, and both;
- a torn last line keeps the counts before it, and so does one cut inside a multibyte character;
- each of these gives None for all six values, raises nothing and returns the cause shown. The test spells each cause as a literal, because the record file carries it out of the process:
  - `no-reviewer-transcript`: a `subagents/` directory with no transcript;
  - `malformed-line`: a bad line before the last, and a `[]` line before the last;
  - `missing-request-id`: a turn with no `requestId`;
  - `incomplete-usage`:
    - a turn with no `usage`, and one with a null count;
    - a turn that lacks one count, once for each of the five, both cache-write lifetimes included;
    - a turn with no nested `cache_creation` block whose flat `cache_creation_input_tokens` is present;
    - a `usage` that is not an object, on a one-record call;
  - `no-turns`: a transcript with no turn, and one whose only assistant record is synthesized;
  - the exception's type name, and nothing else:
    - an unreadable file. The exception's message holds the file's path, so a reader that records the message fails;
    - `AttributeError`, for a `usage` that is not an object on a two-record call. The merge raises it, so this case shows that the guard covers the merge;
  - the bad transcript's own cause: one good transcript beside one bad one.

Runner cases, each asserting all seven fields:

- an `ok` run and a timed-out run both carry their reviewer's values, and no cause;
- a run whose prompt was blocked has none of the values, and the cause `no-session-transcript`;
- a retried run carries the sum of both attempts, and no cause;
- a retried run in which one attempt has no values has None in all six and that attempt's cause, once with the first attempt lacking them and once with the second;
- a retried run in which both attempts lack the values, for different causes, keeps the first attempt's cause;
- a record written before the seven fields existed still loads, with None in each.

Judge helper and closure:

- one `run_defect_judges` call with a fake `launch` and a real run store shows all of these for both judges:
  - the judge ran through the caller's `launch`;
  - its session ID was in the run store before that launch;
  - its fixture directory and session store are gone afterwards. The stubbed store lookup answers only for each judge's own session ID;
  - a bystander directory beside the judges' session stores is still there afterwards. In real use the stores' parent holds every session transcript, so a clean-up that deletes the parent fails this case;
- the harness closure contains `reviewer_usage.py`.

**Session steps, in order. All of them finish before the PR is marked ready:**

1. Fetch `origin/main` and confirm that `git ls-tree origin/main evals/review_bench/conditions.json` prints nothing. If it prints a file, stop and report, because #1114 has already frozen. This check cannot see a freeze that has not merged.
2. Read the comments on #1114. The hold comment that "The hold on #1114's freeze" specifies is already posted (row 79), so post nothing. Only if it is missing, write it, show the engineer its exact text, and post it once they approve. It names nothing outside this repository.
3. Run `extract_reviewer_usage` on one of the session's own transcripts whose subagent made at least one API call with several records, and check both of these over every transcript in that session's `subagents/` directory:
   - Turns equal the number of distinct `requestId` values.
   - Each of the five token totals equals a separate `jq` sum over the last record of each `requestId`.

   A mismatch in either check stops the PR. Print the numbers to the terminal only. Both checks read the same records as the reader, so a match does not show that an output count is final (row 72).
4. After the last merge of `origin/main` into the branch, set each ceiling to its file's length and run `claude/.claude/tests/test_code_file_size.py`.
5. Measure the diff against the merge base, leaving out `.claude/plans/`. Above 870 changed lines, stop and ask the engineer, because they accepted about 820 with the stop at 870 (row 77). At or below it, go on.
6. State three things in the PR description:
   - #1114's freeze waits until this study's instrument passes its smoke, and merging this PR does not release it. Link the hold comment posted on #1114, which step 2 finds.
   - This PR can be reverted alone only until PR 2 merges or #1114 freezes. PR 2 imports its edits. The reverted code cannot load a run record written with the new fields. A #1114 smoke run made after this PR would have to run again.
   - PR 2's plan starts from this plan file's "Where PR 2's plan starts" section. Link #1712 without a closing keyword, because its "Done when" list is not met (row 55).
7. Copy the thirteen files that "Where PR 2's plan starts" names to `~/.local/share/review-bench-data/routed-study-design/`, and compare each copy with its original byte for byte. Give that directory's parent a `README.txt`, or add to the one it has, that says:
   - what the subdirectory holds, and which section of this plan reads it;
   - that the files stay on this machine, out of commits and public posts;
   - that they can be deleted once PR 2's plan has merged.
8. Once the PR has a number, read the comments on #1712, and post the comment below only if it is not there yet. The engineer approved these words (row 65), so fill in only the PR number and change nothing else: `The first PR of this study is #<PR number>. The plan for the next PR starts from the section "Where PR 2's plan starts" in .claude/plans/routed-vs-generic-reviewer-bench.md.`

## Out of scope

- Changing routing, or editing or removing a reviewer agent. A separate issue decides that from the result.
- The study itself: its design, instrument, case set, campaign, report and design-decision file. PR 2's plan settles them (row 32).
- Bench edits the study may need, but whose shape depends on that design. The hold in row 31 lets PR 2 make them:
  - an answer parser for a new judge kind (today any judge other than recall is parsed as a precision answer);
  - a wider or null `lens` on `ConfirmedDefect`;
  - a tool restriction on the dispatcher, whose effect on the subagent's own tools only a live run can show;
  - a closure resolver that sees a package import;
  - a way to rerun a block that lost one reviewer;
  - a printed count of `ok` runs that carry no reviewer usage, or of their causes. Until then, only the run record holds a cause. The smoke's pass catches such a run when it needed one attempt, because "Where PR 2's plan starts" makes that part of the pass.
- A check on the directory that `run_judge_and_clean_up` deletes. PR 2's plan decides this, because PR 2 adds the next caller. Both callers in PR 1 pass a directory that `mkdtemp` just made, and `cleanup_defect_block` deletes the same kind of target with no check. The resume sweep does check, because its targets come from a log file.
- Refusing frontmatter that holds U+0085, U+2028 or U+2029, which PyYAML reads as line ends. A stricter YAML reader could see a key there that the renderer's check does not. The check guards against an ordinary later edit to an agent file. Hiding a key this way takes a crafted file, and its author could as well add a plain `hooks:` line to the production agent, which the renderer does not protect.
- Changing the bench's lens set, baseline or later arms. This plan could, and declines, for the reasons under "Why extend the bench" (row 22).
- Adding records to `defects.json`, or changing the bench's `confirm` step, gates or freeze checks. PR 1 needs none of these.
