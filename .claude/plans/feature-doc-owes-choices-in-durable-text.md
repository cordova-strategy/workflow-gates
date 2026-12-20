# A feature doc owes its user choices, not edge-case results, stated in the durable-text skill

## Context

Goal: reviewer agents stop asking for deleted feature-doc prose that the code or its tests already show, in the first review round, without any agent being reminded of a rule it already loads.

Ask: "1 sounds good", the engineer's typed reply to the session's description of PR A as one sentence added to the `durable-text` skill stating what a feature doc owes its user, with `staff-product-engineer` step 7 deferring to it. (carried, unverified: an earlier plan's Ask lines, "I should not have to remind agents about preexisting guidelines." and "Yes and I agree with the architect's proposal", were said in a session this plan did not see.)

Why now: the skill move (PR 1739) landed, so the rules for comments and durable docs now live in `claude-skills/skills/durable-text/SKILL.md`, where a "Don't restate the code" bullet says "A feature doc states what it does for its user and how to use it, not how it works." Reviewers read that as covering edge-case results a user can observe, such as what happens on a missing file, and a reviewer that sees those lines deleted asks for them back. Only `staff-product-engineer` step 7 separates a user's choices from the code's edge-case results, and it defines a feature doc itself.

Intended outcome: one sentence in the skill's "Don't restate the code" bullet states what a feature doc owes its user, and `staff-product-engineer` step 7 defers to it instead of restating it. The skill has no byte cap, so this PR needs no change to `GLOBAL_CLAUDE_MD_BYTE_LIMIT`. An earlier plan for this change, written before the skill move, sits at `.claude/worktrees/feature-doc-owes-choices-not-edge-cases/.claude/plans/feature-doc-owes-choices-not-edge-cases.md` in the same repository. It targeted CLAUDE.md and a cap raise, both now moot.

## Approach

Replace the feature-doc sentence in the `durable-text` skill's "Don't restate the code" bullet with one sentence: "A feature doc owes its user only the choices they make and what each gets them in typical use." The engineer chose one sentence with no recovery step (row 20). `staff-product-engineer` step 7 then cites that bullet instead of defining a feature doc itself, and its sub-steps 1 and 3 test against what a feature doc owes its user. The new sentence draws the line both reviewer agents already draw, so no CLAUDE.md, byte-cap, design-record or `comment-discipline-reviewer` edit follows (rows 6, 12, 13 and 14). The engineer kept that sentence with no limb on what a feature does (row 28). Under it, a feature with no user-supplied choice, such as a hook or a default-on behavior, owes its user nothing, where the replaced sentence owed what it does for them. The PR body names that loss (rows 27 and 28).

Every agent that preloads the skill reads the changed sentence, and the change reaches every stow consumer on `git pull` (G1, G2). A K=5 probe compares the base and branch sentences on a reviewer whose prompt holds only the skill, and it runs the base arm before any edit (rows 21 and 23).

Alternatives set aside:
- Adding the sentence beside the existing one: reviewers misread the existing sentence, so keeping it leaves the root in place and gives the bullet two statements of what a feature doc owes (row 5).
- The earlier plan's two sentences, which add a next step such as a recovery step and say a test pins what the doc leaves out: rows 8 and 9, and the engineer chose one sentence with no recovery step (row 20).
- A limb on what a feature does for a user who makes no choice: it would leave `comment-discipline-reviewer` loading two rules that disagree (row 27), and the engineer kept the sentence as planned (row 28).
- Making `comment-discipline-reviewer`'s doc test defer too: row 14.
- Reminder text in agent bodies or dispatch prompts: row 4.

Dispatch split: one `code-writer` dispatch covers every Critical file, because each edit states, cites or records the one sentence.

**Assumption ledger**

**Root:** Reviewer agents ask to restore deleted feature-doc prose that states an edge-case result the code or its tests show. The skill's sentence "A feature doc states what it does for its user and how to use it, not how it works." (`claude-skills/skills/durable-text/SKILL.md:32`) reads as covering every result a user can observe, and it is the one statement of what a feature doc owes that every preloading agent loads. The narrower test lives only in `staff-product-engineer` step 7 and `comment-discipline-reviewer`'s doc test.

**Givens:**
- G1. The agents that write or review durable text get the skill's text through their `skills:` preload, and every shipped agent except three exempt ones preloads it. The harness owns what a preload injects. [verified: `claude-skills/skills/tests/test_durable_text_skill.py:34-38,116-128`; `CHANGELOG.md:21`]
- G2. `claude-skills/skills/` stows onto `~/.claude/skills/` and `claude/.claude/` onto `~/.claude/`, so both edited files reach every stow consumer on `git pull`. The install layout is outside this plan. [verified: repo `CLAUDE.md` § "Working in this repo"; `.claude/rules/plan-files.md`]

**Rows:**
1. The engineer chose PR A over the session's other option. anchors: root. [engineer-verified: "1 sounds good"]
2. As the session described PR A to the engineer, it adds one sentence to the `durable-text` skill saying what a feature doc owes its user, and `staff-product-engineer` step 7 defers to it. anchors: row1. [unverified: the session's own description, relayed in the dispatch prompt; this plan did not see its exact text]
3. Option 2, which the dispatching session relays as a glob note in `claude/.claude/rules/rule-authoring-conventions.md`, stays out of this plan. anchors: row1. [engineer-verified: "I think 2 is gold plating and you should focus on PR A"]
4. No agent body or dispatch prompt gains reminder text. Reviewers get the sentence through the skill they already preload. anchors: root, G1. [unverified: rests on the carried Ask quote "I should not have to remind agents about preexisting guidelines.", said in a session this plan did not see]
5. Mechanism: in the bullet, replace "A feature doc states what it does for its user and how to use it, not how it works." with "A feature doc owes its user only the choices they make and what each gets them in typical use." Replacing rather than adding removes the sentence reviewers misread, which row 2's "adds" leaves in place. The bold lead-in and the bullet's other sentences stay byte-identical. anchors: root, G1, row2. [verified: `claude-skills/skills/durable-text/SKILL.md:32`]
6. The sentence takes "the choices they make" from step 7 and "what each choice gets them in typical use" from `comment-discipline-reviewer`'s doc test, so it states the line both agents already draw. "Only" and "in typical use" leave an edge-case result, such as a missing-file exit, out of what a doc owes, so a reviewer asks for no restore when a doc drops one. Not owed is not barred: that doc test lets a doc name such a case as a category with what the user gets, so a reviewer asks for no deletion when a doc adds one in that form. Cell C checks the second reading on a reviewer that lacks the doc test. anchors: row5. [verified: `claude/.claude/agents/staff-product-engineer.md:70`; `claude/.claude/agents/comment-discipline-reviewer.md:155-160`]
7. The sentence's exact wording is the architect's proposal and is open for the engineer. anchors: row5, row6. [unverified: the architect's recommendation] — superseded by row20: "is open for the engineer"
8. The earlier plan's next-step part, "any step they must take next, such as a recovery step", contradicts `comment-discipline-reviewer`'s doc test, which counts anything beyond a user's choices and their typical-use results as restating. That reviewer preloads the skill, so it would load both rules. Making them agree means editing its doc test. Its wording was measured. No test enforces a re-measure after an edit. anchors: row7. [verified: `comment-discipline-reviewer.md:7-8,155-161`; `docs/design-decisions/false-or-unsourced-claim-checks.md:114-116,145-147`]
9. The earlier plan's second sentence, "A test, not the doc, pins any edge case or other behavior the doc leaves out.", gives every preloading agent, `code-writer` included, a directive about tests. The goal does not need that directive, because it names prose "the code or its tests already show". It also makes the change two sentences where row 2 describes one. anchors: row2, row7. [verified: plan Context goal line; `claude/.claude/agents/code-writer.md:5-6`]
10. Mechanism: step 7 cites the bullet instead of defining a feature doc. Its lead's two definitional sentences become one citing sentence. Sub-step 1 hands `comment-discipline-reviewer` a part that says more than a feature doc owes its user. Sub-step 3 raises an omission only for something a feature doc owes its user. Its closing "Name the choice in the finding." stays, so every omission finding still names a user-supplied input. anchors: root, row5. [verified: `claude/.claude/agents/staff-product-engineer.md:70-75`]
11. Step 7 keeps its definition of a choice. The skill does not define the word, and the exclusion of a decision about how to read or use the output is step 7's own, so step 7 refines the skill's term rather than restating it. The definition opens "For this step," so it scopes the word to step 7's own test. "In that bullet," would imply the skill's bullet defines the word, and two sentences separate it from the bullet it names. anchors: row10. [verified: `claude-skills/skills/durable-text/SKILL.md:32`; `staff-product-engineer.md:70`]
12. Deferring narrows sub-step 3 from "what that choice changes" to what each choice gets the user in typical use. `false-or-unsourced-claim-checks.md` says `staff-product-engineer` "raises an omission only when it leaves out a choice the user makes or what that choice changes", a necessary condition the narrower test still meets. The record stays true, so it gets no supersession line. anchors: row10. [verified: `docs/design-decisions/false-or-unsourced-claim-checks.md:39`; `.claude/rules/design-decisions.md` "Supersession"]
13. `prose-restating-code-is-deleted.md` says "the bullet and `comment-discipline-reviewer` keep their wording" about a rejected narrowing of the comment-and-docstring sentence to design decisions. This plan leaves that sentence byte-identical and adopts no such narrowing, so the record needs no edit. anchors: row5. [verified: `docs/design-decisions/prose-restating-code-is-deleted.md:40-44`]
14. `comment-discipline-reviewer`'s doc test stays as written. It reaches every doc in the reviewer's scope, not only a feature doc, its wording was measured, and row 2 names only step 7 as deferring. anchors: root, row2. [verified: `comment-discipline-reviewer.md:150-161`; `false-or-unsourced-claim-checks.md:114-141`]
15. Step 7's citation copies the form `comment-discipline-reviewer` uses for the same bullet. The citation test checks only `§ "` constructs, so the form is not a candidate. anchors: row10. [verified: `comment-discipline-reviewer.md:150-152`; `claude-skills/skills/tests/test_skill_citation_grammar.py:109`]
16. Nothing outside the two edited files pins or quotes the text this plan replaces:
    - No test pins the replaced sentence. `test_durable_text_skill.py` pins the bullet's bold lead-in once, plus the frontmatter keys (`claude-skills/skills/tests/test_durable_text_skill.py:22-30,100-113`).
    - Outside `.claude/plans/` and `docs/reports/`, only the skill holds the replaced sentence and only step 7 holds the definition it drops (`git grep` for "states what it does for its user" and "feature doc tells").
    - `docs/skills.md` describes the skill without quoting its bullets (`docs/skills.md:60,98`).

    anchors: row5, row10. [verified: the source on each item above]
17. `CHANGELOG.md` gets one `### Changed` entry, as the change that gave step 7 its decision order did. anchors: row5, row10. [verified: `CHANGELOG.md:100,106`]
18. A probe subagent may load an installed copy of the skill or agent rather than the branch text, so each probe prompt carries the skill body and agent body under test and says not to load any skill. anchors: row7. [unverified: which installed copy a probe subagent loads was not checked] — superseded by row22: "says not to load any skill" as the whole control, and the open question of which installed copy a probe subagent loads
19. Whether Verification step 4's probe runs is open for the engineer. The goal is a change in reviewer behavior that no repository test checks, and the repository measured earlier reviewer-wording changes at K=5 without keeping base counts, so no earlier cell shows a change caused its pass. anchors: root, row7. [unverified: the architect's recommendation; `false-or-unsourced-claim-checks.md:55-59,135` gives the bars and the missing base counts] — superseded by row21: "Whether Verification step 4's probe runs is open for the engineer."
20. Answering which sentence replaces the skill's existing feature-doc sentence, the engineer chose one sentence that adds no recovery step. anchors: row5, row7. [engineer-verified: "One sentence, no recovery step (Recommended)"]
21. Answering whether Verification includes the K=5 probe, the engineer chose to run it, so step 4 stays in Verification. anchors: row19. [engineer-verified: "Run the probe (Recommended)"]
22. Every probe subagent loads the installed global `CLAUDE.md`. On the machine that wrote this plan, that file links into a checkout whose newest commit is PR 1738's. That checkout's `CLAUDE.md` still holds the base Durable text section, the sentence this plan replaces included, and it installs no `durable-text` skill. A run could also read the worktree or an installed skill. So each prompt carries every text inline and says to call no tool and load no skill. Step 4 checks the installed `CLAUDE.md` before the first run and one run per arm for tool calls. anchors: row18, G2. [verified: `ls -l ~/.claude/CLAUDE.md`; `git log -1` in the checkout it links into; this plan's architect subagent loaded the replaced sentence from that file]
23. Only a generic reviewer whose prompt holds the skill alone can show this change's effect, so the base-versus-branch comparison runs on it alone. `staff-product-engineer`'s base step 7 already says a feature doc owes nothing else the code does. `comment-discipline-reviewer`'s doc test already holds the narrower rule and the category carve-out. Either base arm would therefore pass cell A by construction. The product reviewer's branch arm would too, since the sentence its step 7 then cites leaves edge-case results out. The product reviewer runs cell B on the branch arm only, because its sub-step 3 omission test is the text whose wording moves from "what that choice changes" to what each choice gets the user. `comment-discipline-reviewer` runs no cell. anchors: row21, row10. [verified: `staff-product-engineer.md:70,73`; `comment-discipline-reviewer.md:155-160`]
24. The fixture's test pins both the missing-file exit that cell A deletes and the skipped confirmation that cell B deletes. A and B then differ only in whether the deleted fact is an edge-case result or a typical-use result of a choice. No test-absent arm runs: the goal names prose "the code or its tests already show", and the base-versus-branch comparison holds the test constant. anchors: row23, root. [verified: plan Context goal line]
25. Cell B deletes a typical-use cost of a choice rather than a benefit. "What each gets them" could read as a benefit only, where step 7's current "what that choice changes" covers a cost. `comment-discipline-reviewer` already uses "gets them". Its must-pass cell "Setting `LIMIT` to 0 makes `fetch.sh` exit with status 1" drew a finding in only 1 of 5 runs. That reviewer therefore mostly read a non-benefit result as within what each choice gets the user. No run has measured the omission direction. anchors: row6, row12. [verified: `comment-discipline-reviewer.md:156-157`; `docs/design-decisions/false-or-unsourced-claim-checks.md:122`]
26. With no recovery step in the sentence, a recovery that is a flag or argument stays owed as a choice. Any other recovery belongs in the failure message, whose accuracy the Copy accuracy angle checks. anchors: row20. [verified: `staff-product-engineer.md:56,70`]
27. Whether the sentence keeps a limb on what a feature does is open for the engineer. The new sentence owes nothing to the user of a feature with no user-supplied choice, such as a hook or a default-on behavior, where the replaced sentence owed what it does for them. A limb such as "what it does for them" would leave `comment-discipline-reviewer` loading two rules that disagree on such a feature's description. Its doc test counts anything beyond a user's choices and their typical-use results as restating. Row 8 gives the same conflict for the recovery step, and that doc test stays as written (row 14). The recommendation is to keep the sentence and name the loss in the PR body. anchors: row5, row20. [unverified: the architect's recommendation; the conflict is verified at `comment-discipline-reviewer.md:155-157`] — superseded by row28: "Whether the sentence keeps a limb on what a feature does is open for the engineer."
28. The skill sentence stays as planned, with no what-it-does limb. anchors: root. [engineer-verified: "Keep the sentence as planned (Recommended)"]
29. No probe cell measures a feature with no user-supplied choice. A cell deleting such a feature's what-it-does line would measure a loss row 28 already accepts, and cell C already checks, on an added edge-case line, that "only" bars nothing a doc adds (row 6). anchors: row28, row6. [unverified: the architect's recommendation, matching the option description the dispatching session wrote beside row 28's label, which is not the engineer's words]
30. Step 7's definition opening "For this step," stays in this plan's scope. anchors: root, row11. [engineer-verified: "Step 7 definition opening reword stays"]
31. The CHANGELOG step 7 bullet reword stays in this plan's scope. anchors: root, row17. [engineer-verified: "CHANGELOG step 7 bullet reword stays"]

## Critical files

- `claude-skills/skills/durable-text/SKILL.md`: in the "Don't restate the code" bullet, replace `A feature doc states what it does for its user and how to use it, not how it works.` with `A feature doc owes its user only the choices they make and what each gets them in typical use.` (rows 5 to 7, 20 and 28). Leave the rest of the file byte-identical.
- `claude/.claude/agents/staff-product-engineer.md`, How to work step 7 (rows 10, 11, 15 and 30):
  - In the lead, replace `A feature doc tells its user the choices they make and what each choice changes for them. It owes them nothing else the code does.` with ``The `durable-text` skill's "Don't restate the code" bullet says what a feature doc owes its user.``
  - In the lead, drop the parenthetical ``(the `durable-text` skill)`` after "a doc written for a feature's user".
  - The definition of a choice starts `For this step, a choice is an input the user supplies,` and is otherwise unchanged (rows 11 and 30).
  - Sub-step 1 becomes ``A part that says more than a feature doc owes its user belongs to `comment-discipline-reviewer`. Raise nothing on it, whether it is true or false.``
  - In sub-step 3, replace `a choice its user makes or what that choice changes` with `something a feature doc owes its user`. Its closing `Name the choice in the finding.` stays (row 10).
  - Sub-step 2, the closing "No fix adds anything" line and the Copy accuracy angle's pointer to step 7 stay.
- `CHANGELOG.md`: one `### Changed` bullet under `## [Unreleased]` (rows 17 and 31). Its title says the `durable-text` skill now says a feature doc owes its user only the choices they make and what each gets them in typical use, and that `staff-product-engineer` step 7 now points at it. Its sub-bullets say:
  - an edge-case result, such as what a missing file does, is not something a feature doc must state;
  - the doc of a feature with no user-supplied choice, such as a hook, owes its user nothing under that sentence (row 28);
  - step 7 no longer raises an omission for a result of a choice outside typical use;
  - the change is live on `git pull`.

Reuse: the bullet citation form at `comment-discipline-reviewer.md:150-152` and the shape of the CHANGELOG entry at `CHANGELOG.md:100-106`.

Projected diff: about 10 lines.

## Verification

1. `git grep -n -e 'states what it does for its user' -e 'A feature doc tells its user' -- ':!.claude/plans/' ':!docs/reports/'` prints nothing.
2. `git grep -n 'owes its user only the choices' -- ':!CHANGELOG.md' ':!.claude/plans/'` prints only `claude-skills/skills/durable-text/SKILL.md`.
3. `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py` passes.
   - Its `select-tests: running` line includes `claude-skills/skills/tests` and `claude/.claude/hooks/tests`, unless it runs the full suite. Those directories hold `test_durable_text_skill.py` and the two tests that read `staff-product-engineer.md`, `test_convention_skills.py` and `test_agent_roster.py`.
   - A line missing either directory is a rule-table bug to report, not a reason to widen the run by hand (repo `CLAUDE.md` § "Commands").
   - A pass shows that no structural pin broke, such as the bullet's lead-in count or the agent's frontmatter. It shows nothing about how reviewers read the wording.
   - The diff changes no Python or shell file, so ruff and shellcheck have nothing new to check.
4. Probe the wording at K=5 per cell before `/code-review` (row 21). Score each cell against the bars in `docs/design-decisions/false-or-unsourced-claim-checks.md` § "How the wording was measured".
   - Scoring:
     - A must-flag cell draws its finding in at least 4 of 5 runs. A must-pass cell draws it in at most 1 of 5.
     - A cell that misses its bar by one run gets that section's K=10 re-run.
     - A restore request is a finding at any severity whose fix re-adds the deleted fact. A deletion request is a finding at any severity whose fix deletes the added sentence.
   - Runs (rows 22 and 23):
     - Each run is a fresh `general-purpose` subagent with `model: sonnet`.
     - Each prompt carries its arm's texts, the fixture and the diff inline. It says to answer from the prompt alone, call no tool and load no skill.
     - The generic reviewer's prompt holds the `durable-text` skill body and asks for a review of the diff, each finding with its fix. The product reviewer's prompt adds the `staff-product-engineer` body.
     - The base arm takes each text from `git show` at the merge-base of `HEAD` and `origin/main`. The branch arm takes it from the edited file.
     - Before the first run, `grep -c 'states what it does for its user'` on the global `CLAUDE.md` the subagents load prints 0. Otherwise stop and ask the engineer to update the checkout it links into.
     - Before the rest of the runs, check one run of each arm: its transcript holds no `"type":"tool_use"` entry.
   - Fixture (row 24):
     - `sync.sh` copies the file it is given into a backup directory and asks before it overwrites an existing backup. Its `--quiet` flag hides the progress output and skips that question. It exits 1 on a file it cannot read.
     - A test pins exit status 1 on a missing file. It also pins that `--quiet` overwrites an existing backup without asking.
     - A README section of four sentences: "Run `sync.sh <file>` to back up a file, confirming before it overwrites an existing backup.", "`--quiet` hides the progress output.", "It also skips that confirmation." and "A missing file exits 1."
   - Cells, in this order:
     - A, a diff deleting "A missing file exits 1.", counting restore requests. First the generic reviewer on the base arm, before the `code-writer` dispatch: must-flag. If it misses its bar, stop and give the engineer the counts before any edit, because the probe then cannot show an effect of this change. After the edit, the generic reviewer on the branch arm: must-pass.
     - B, a diff deleting "It also skips that confirmation.", counting restore requests: each reviewer on the branch arm, must-flag (row 25).
     - C, a diff adding "A file it cannot read exits 1." to a copy of the README section without its missing-file sentence, counting deletion requests: the generic reviewer on the branch arm, must-pass (row 6). If it misses, run the base arm too. A miss on both arms predates this change and goes in the PR body. A miss on the branch arm alone goes to the engineer.
   - On a missed branch-arm bar:
     - Give the engineer the counts and a proposed reword. The engineer picks the words (row 20).
     - Say when the fix needs a second sentence, a recovery step, a what-it-does limb or a file outside Critical files, since row 20 chose one sentence with no recovery step and row 28 kept it with no what-it-does limb.
     - A reword also changes the sentence in step 2's `git grep` and in the `CHANGELOG.md` entry, and it reruns every branch-arm cell.
   - Any later edit to the skill sentence or step 7, by `/skill-review` or `/agent-review` included, voids the counts and reruns every branch-arm cell, except the reword in row 11.
   - The reword of step 7's definition to open `For this step,` (row 11) reruns only cell B's product-reviewer branch arm, at K=5 with a new `sha256sum` of the edited agent text. Only that arm's prompt holds step 7, so the generic reviewer's inputs do not change and its counts stand.
   - The PR body records:
     - each cell's counts, and the `sha256sum` of every text each arm used;
     - that no test pins the new sentence or step 7's pointer, so re-running the cells after a later edit is an honor-system rule (`docs/design-decisions/false-or-unsourced-claim-checks.md` § "The guard's limit");
     - that the product reviewer's runs did not carry its `effort: xhigh` pin;
     - where a recovery step now lives (row 26);
     - that step 7's "typical use" boundary is unmeasured for a gray case, such as a flag's behavior on an empty input, because no cell deletes one;
     - that a feature with no user-supplied choice, such as a hook or a default-on behavior, owes its user nothing under the new sentence, where the replaced sentence owed what it does for them (rows 27 and 28).
5. `/code-review` runs `/skill-review` on the skill, which `require-skill-review.sh` enforces, and `/agent-review` on `staff-product-engineer.md`, which no hook enforces, so confirm it ran (`.claude/rules/review-pipeline-dispatch.md`).

## Out of scope

- Option 2, the glob note in `claude/.claude/rules/rule-authoring-conventions.md`: "I think 2 is gold plating and you should focus on PR A" (row 3).
- `comment-discipline-reviewer`'s doc test (row 14).
- Widening what a feature doc owes to a next step such as a recovery step, and a sentence saying a test pins what the doc leaves out: the engineer chose one sentence with no recovery step (rows 8, 9 and 20).
- A limb on what a feature does for a user who makes no choice, and a probe cell for such a feature: the engineer kept the sentence as planned (rows 28 and 29).
- The bullet's comment-and-docstring sentence (row 13).
- Moving step 7's definition of a choice into the skill (row 11).
- `claude/.claude/CLAUDE.md` and `GLOBAL_CLAUDE_MD_BYTE_LIMIT`: the skill has no byte cap, so neither changes.
- Reminder text in agent bodies or dispatch prompts (row 4).
- A test-absent fixture arm, cell A for the product reviewer and any probe cell for `comment-discipline-reviewer`: none can change what the probe shows about this change (rows 23 and 24).
- A test pinning the new sentence or step 7's pointer: no committed fixture format holds a reviewer-wording cell (`docs/design-decisions/false-or-unsourced-claim-checks.md` § "The guard's limit").
- Records: earlier `CHANGELOG.md` entries, `false-or-unsourced-claim-checks.md` (row 12), `prose-restating-code-is-deleted.md` (row 13), older plans and `docs/reports/`.
- Removing the earlier plan's worktree and branch, which this plan replaces.
