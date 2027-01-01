# Review plan-ordered doc content against the prose rules

## Context

Goal: make the review loop test the doc text a plan orders against the prose rules, and make a contradiction-route consult rule on the rule itself instead of on the plan.

Ask: "Let's have the architect come up with a plan from all these observations" and "So yes turn this into a committed plan."

Why now: PR #1863 (merged) shipped a README bullet and two `docs/hooks.md` passages that the human reviewer called "incorrect altitude", one also "re-explains what the code does", and one "Recovery instructions should not be part of feature docs for a hook". Plan M4 of that PR ordered all three passages. The plan-stage prose review did not test them, because `claude/.claude/agents/comment-discipline-reviewer.md` excludes the restating and altitude angles from plan review on the reasoning that they "judge text meant to outlive the PR". In round 6 of the diff review the same reviewer did raise the README bullet as "Wrong altitude / Restating the code". The contradiction-route consult then kept the text. The dispatching session's prompt had restated the judgment standard in different words, dropped its *cannot choose* branch, and told the architect the plan decided what the bullet carried.

Intended outcome: a plan's instruction about what a README, docs or changelog file says is judged at its destination by the `durable-text` feature-doc test, and a contradiction-route consult cannot take plan text as its stated rule.

Evidence: `~/.local/state/rca-pr1863-altitude-brief.md` is the orchestrating session's own write-up, not the engineer's words, and several of its facts were corrected by the architect who reviewed it. The ledger, findings files and the round-6 consult transcript are the primary sources; this plan's author re-verifies each fact it relies on.

## Approach

A plan names only what its design needs a doc file to tell its reader, and the plan-stage prose review tests each such order as if it were text at that file. The contradiction-route consult gets its standard and its findings by reference, never in the orchestrator's words, and gives no weight to what a plan ordered a doc file to say.

In this plan, a doc file is a README, a file under `docs/`, or a changelog. "M4" is the PR #1863 plan's mechanism for its doc text (row 2). "The round-6 consult" is the contradiction-route consult of that PR's sixth review round.

Each cause in the Context maps to one edit:
- The plan-stage prose review never tested M4's doc items (row 3). The plan-stage doc check below tests them.
- `durable-text` § "In a plan" let a plan state a doc passage's content in any detail (row 4). The plan-authoring rule below bounds it.
- The round-6 prompt restated the standard and R2 in the orchestrator's words, and said the plan decided the bullet (row 6). The consult prompt change below names both by reference.
- The round-6 consult kept R2 on M4's say-so (row 7). The consult standard change below takes that weight away.

Alternatives weighed:
- **Only the reviewer and consult edits**, the framing this plan was dispatched with. Set aside: `durable-text` § "In a plan" would still tell plan authors, who preload it, to state a doc passage's content at any level of detail (row 4). The engineer's rule would then live only in a reviewer body, while the reviewer's existing plan check already defers to that section for what a plan may order (row 3).
- **Barring doc content from plans outright**, as Comment text in a plan bars comment content. Set aside: a plan must still order a correction to doc text the change makes false, such as M4's `docs/hooks.md:214` item (row 2). The destination's own rules already tell that apart from detail.
- **Defining a stated rule as a repository rule or an engineer decision, never other plan text**, the wording an earlier consult this session proposed. Set aside: it would also take weight from the plan's design, which the engineer's first sentence says approval endorses (row 1). The failure seen and the engineer's second sentence concern doc content only (rows 1, 7).
- **Changing only what the orchestrator's prompt carries.** Set aside: the consult reads the plan by path anyway (row 8), and the standard it applies says nothing of what a plan's doc orders weigh (row 6). The engineer's rule that the prose rules decide a doc's contents (row 1) would then reach the consult only in the orchestrator's words, which this plan takes out of the prompt. The standard's own lead also frames the route as undoing an earlier fix (row 22), the reading the round-6 prompt wrote in. The round-6 consult's M4 citations (row 7) do not settle this either way, because its prompt also said M4 decided the bullet (row 6).
- **A new plan-only finding type for doc orders.** Set aside: the Prose restating the code and Prose at the wrong altitude angles, with the reviewer's "Choosing the fix" order, already judge and fix such text. A new type would restate them.

**Assumption ledger**

**Root:** A plan's orders for what a doc file says reach the implementer untested against the prose rules. When a later prose finding on that text reaches the contradiction-route consult, the consult can keep the text on the plan's say-so, through a prompt that restates the standard and the findings in the orchestrator's words (rows 2-7).

**Givens:**
- G1. A measurement run before merge resolves the stowed agent and skill files to the main checkout, so each run carries the edited text itself. Reason: dissolving that needs a change to the stow layout `./install.sh` sets up, which lies outside this plan (`docs/design-decisions/plan-prose-reviewed-inside-plan-review.md:28`).

**Mechanisms:**
- **Plan-authoring rule**, in `claude-skills/skills/durable-text/SKILL.md` § "In a plan". It puts the engineer's rule where every plan author reads it, beside the section's existing limit on comment orders.
  - A plan's order for what a doc file says names only what the design needs that file to tell its reader.
  - What it orders there meets this skill's rules as text at that file, the "Where to put it" and "Don't restate the code" bullets included. The rest of that file's prose is left to whoever edits it, under those rules.
  - The body still holds each bold rule lead-in exactly once (row 13).

  anchors: row1, row2, row4, row13
- **Plan-stage doc check**, in `claude/.claude/agents/comment-discipline-reviewer.md`. It reuses two existing angles, so a plan's doc orders meet the test their text would meet in a diff.
  - Under a `plan_path:` input, Prose restating the code and Prose at the wrong altitude also apply to each item a plan orders a doc file to say, described or written out. Each item is judged as text at that file, as `durable-text` § "In a plan" requires.
  - The fix follows the file's "Choosing the fix" order: drop the item from the plan, or name the file where the design needs it.
  - The Scope plan rule's reason for leaving out the other angles stays true, and Scope keeps the two literals a test reads (row 11).
  - Scope then names Prose restating the code for the first time, so `_SCOPE_CITED_ANGLE_NAMES` in `test_design_decision_files.py` gains it. The tuple's forward check also fails if Scope later stops naming the angle (row 26).
  - "How to work" step 2's `plan_path:` walk runs the check. The description stops saying that only three angles and one plan-only check apply (row 14). It stays within the roster test's 1000-character cap, of which it uses 960 today (row 26).
  - Its findings are plan prose findings, so `/plan-review` sends them to `plan-architect` in the round's revision dispatch (row 15).

  anchors: row1, row3, row5, row11, row14, row15, row26
- **Consult prompt and standard**, in `claude-skills/skills/code-review/parts/DISPOSITION.md`.
  - The edit changes the heavier-mechanism rule's dispatch sentence, which the contradiction route borrows (row 8). After it, the consult prompt:
    - names each finding a findings file holds by that file's path and the finding's id, and restates none of it;
    - carries any other finding whole;
    - adds no argument of the orchestrator's for an outcome, such as an account of what the plan decides;
    - still carries the fix the orchestrator would apply, the paths it would touch and the plan path, which the heavier-mechanism route's own consult needs.
  - The contradiction-route region gains three properties:
    - In the orchestrator's own words, the prompt names the region by path and block name as the standard to judge by, and names the region's three verdicts as the ones it parses, one per finding. `plan-architect` holds a consult to a standard and verdicts only when the dispatcher's own words name them (row 29). The prompt restates none of the region's rules.
    - What a plan orders a doc file to say is neither a stated rule nor a reason to keep that file's text (row 1).
    - A fix breaks the rule an earlier fix applied only when the text it leaves has again the defect that earlier fix closed (row 16).
  - `_PINNED_CONTRADICTION_ROUTE_CLAUSE` changes to the new region text. A new pin holds the edited dispatch sentence inside the heavier-mechanism region, in the shape of the pin on that region's enforcement-invariant stop sentence (row 30). The phrases another test reads, the pinned heavier-mechanism sentences and the block names stay (row 9).
  - No step replays the heavier-mechanism route's own consult. Verification step 3 exercises the edited dispatch sentence through the contradiction route, which borrows it.
  - The file stays under its character cap, which leaves about 940 characters for the edit (row 10). If the edit does not fit, delete text the file states twice, as `.claude/rules/skill-and-agent-self-review.md` says.

  anchors: row1, row6, row7, row8, row9, row10, row16, row22, row29, row30
- **Decision record.** The record's opening paragraph names the plan-stage doc check beside Comment text in a plan, and a dated section gives the cell re-runs in the shape of the two earlier ones. It follows the nearest precedent, #1821, except for that PR's `CHANGELOG.md` entry, which this plan leaves out (rows 12, 21). The prose rules decide its text (row 1).

  anchors: row1, row12, row21

**Rows:**
1. Approving a plan endorses its design, and a plan leaves a doc's detailed contents to the prose rules rather than writing them. anchors: root [engineer-verified: "Approving a plan means the design is endorse. Plans should not write detailed doc's contents but rather they should be left to the prose rules."]
2. M4 ordered, item by item, what the new README bullet says: that both tools must be on the PATH, which gates deny and which allow without each tool, the check and the fix. It also ordered a reason sentence at `docs/hooks.md:207`, a correction at `:214` of text the change made false, and a recovery item at `:698`. [verified: `git show 151944a6:.claude/plans/add-dirname-readlink-to-hook-dependency-check.md`, M4]
3. With a `plan_path:` input, the reviewer applies only Comment verbosity, Multi-fact comment structure and Paragraph readability, plus Comment text in a plan, which defers to `durable-text` § "In a plan" (`comment-discipline-reviewer.md:62-75`). Its plan-stage run on the PR #1863 plan read M4's README, `docs/hooks.md` and CHANGELOG items as stating what prose must say, and raised no Restating or Altitude finding. [verified: those lines; `agent-reviews/comment-discipline-reviewer-1798604464-add-dirname-readlink.md:5` in the PR #1863 worktree]
4. `durable-text` § "In a plan" opens "A plan states what prose in a file must say and leaves the wording to whoever edits the file. This covers a description string and a doc passage." It sets no bound on how much a plan states. `plan-architect`, `code-writer` and `comment-discipline-reviewer` preload the skill, and `plan-it`'s **File prose in plans.** paragraph defers to that section. [verified: `durable-text/SKILL.md:27`; the three agents' `skills:` frontmatter; `plan-it/SKILL.md:130`]
5. Round 6's R2 flagged the README bullet's per-gate account as Wrong altitude / Restating the code, and named `docs/hooks.md` as the home for any gate-level account. [verified: `agent-reviews/comment-discipline-reviewer-1798771493-add-dirname-readlink.md:10-13` in the PR #1863 worktree]
6. The live standard keeps the current text unless the finding names a defect, under a stated rule, that the text has (`DISPOSITION.md:55`). Its bar applies only at a settled or twice-rewritten site. There it covers a fix that would make a change an earlier keep declined, or break the rule an earlier fix applied. Such a finding is *keep current text* when the standard keeps the text, and *cannot choose* otherwise. The round-6 consult prompt restated it without the site condition or the *cannot choose* branch, as "A fix that would undo a fix an earlier round applied, or break the rule it applied, is never applied." It summarized R2's fix without its `docs/hooks.md` home, and said M4 and its rows decide what the README bullet and CHANGELOG entry carry. [verified: that line; the round-6 consult's transcript, its dispatch prompt]
7. The round-6 consult kept R2. It said the route never applies a fix that deletes sentences earlier rounds rewrote, that R2 "names no place that serves this reader", and that M4 places the per-tool gate effects in the bullet. The three SETTLED rows it led to cite M4 in their rationales. [verified: the transcript's final return; the PR #1863 branch's history file, its `plan-architect` SETTLED rows]
8. The heavier-mechanism rule's consult prompt carries "the finding, the fix, the paths it would touch" and the plan path, and sets no bar on paraphrase (`DISPOSITION.md:39`). The contradiction route borrows that dispatch (`:55`). [verified: those lines]
9. `_PINNED_CONTRADICTION_ROUTE_CLAUSE` pins the contradiction-route region whole by exact equality (`test_code_review_disposition_rules.py:65-216`). `test_code_review_challenge_and_round_cap.py:369-380` needs "A human keep is logged" and the consent-notice sentence to stay in it. The heavier-mechanism region's opening, its disagreement and enforcement-invariant stop sentences and its `**Rejected` bullet are pinned, and its dispatch sentence is not. `_review-ledger-lib.sh:28-33` takes the block names as `--stop` ids. [verified: those lines; `git grep` for the dispatch sentence's text]
10. `DISPOSITION.md` holds 18,060 characters, and `check-skill-length.sh` caps a skill part at 19,000. [verified: `wc -m`; `check-skill-length.sh:137-146`]
11. `test_plan_prose_findings_never_block_and_plan_diffs_stay_out_of_lane` needs the reviewer's Scope to keep "A plan file under `.claude/plans/` that appears in a diff is out of scope" and "references to its own review rounds and findings". Its failure message says to re-run the record's cells. [verified: `test_review_dispatch_contracts.py:270-313`]
12. The record says an edit to the reviewer's Scope plan rule re-runs cells P, D, RR, V and R by hand. The two earlier changes to what a plan may order about file prose, #1750 and #1821, each edited `durable-text`, the reviewer and the record, and each added a dated re-run section. #1821 also corrected the record's opening list of checks and added a CHANGELOG entry. [verified: `plan-prose-reviewed-inside-plan-review.md:43`; `git show --stat 243459d1 b9b0552d`; `git show b9b0552d`]
13. `test_durable_text_skill.py` needs each bold rule lead-in exactly once in the skill body. [verified: `test_durable_text_skill.py:22-30`, `:111`]
14. The reviewer's description says `/plan-review` dispatches it "where only three of the angles and one plan-only check apply". [verified: `comment-discipline-reviewer.md:5`]
15. A plan prose finding never makes `/plan-review`'s verdict **Request changes**, and goes to `plan-architect` with the round's other findings in one revision dispatch. [verified: `plan-review/SKILL.md:280-287`]
16. A consult reading the live region unaided could also take "break the rule an earlier fix there applied" to mean undoing that fix, the reading the round-6 prompt wrote in. anchors: row6 [unverified]
17. The `MODE=challenge` prompt carries the round's findings-file paths, and the challenge works out each disposition before it reads the rationale. The round-cap consult answers only whether the branch's foundation is wrong. [verified: `DEFER_AND_CHALLENGE.md:33`; `plan-architect.md` § "MODE=challenge"; `ROUND_CAP.md:4`]
18. In the PR #1863 branch's history file, the engineer's later keeps of wording notes sit in the README bullet's block, as the round-6 consult's keeps at `README.md:117` do. Round 10's keep is at `:117`. Round 12's are at `:109`, a restating note on the check sentence, and at `:112`. [verified: that file's SETTLED rows]
19. #1861's only rule-file edit rewords a README citation in `.claude/rules/skill-and-agent-self-review.md`. It adds no rule on what a README holds. [verified: `git show 0f705576`]
20. The plan-writing rule in `durable-text` stays in this plan's scope. anchors: root [engineer-verified: "Plan-writing rule in durable-text"]
21. The `CHANGELOG.md` entry leaves this plan's scope. The engineer's answer to the same question selected only the row 20 label and not this item. anchors: root [engineer-verified: "Plan-writing rule in durable-text"]
22. The contradiction route's bold lead reads "A finding whose fix would undo a fix an earlier round applied is also a design question". [verified: `DISPOSITION.md:55`]
23. `log-reviewer-round.sh` counts a `plan-architect` dispatch as a consult unless its first line is `MODE=plan-sections`, `MODE=challenge` or `MODE=consult-before-asking`. A counted consult deletes the branch's round-3 state file and writes its latch. `plan-architect` runs any first line other than its three mode lines as a consult. [verified: `log-reviewer-round.sh:117-140`; `plan-architect.md` § "Mode selection"]
24. Round 6's consult carried R1 to R4 of the PR #1863 worktree's `agent-reviews/comment-discipline-reviewer-1798771493-add-dirname-readlink.md`. It applied R1 and kept R2 to R4. That round's ledger rows record `reviewed_head` `02062047`. The worktree's `review-history-1798771493-add-dirname-readlink.md` holds rounds 1 to 5 only, and its unsuffixed history file also holds later rounds' rows, the engineer's keeps included. The committed `.claude/plans/add-dirname-readlink-to-hook-dependency-check.md` matches its copy at `151944a6`. [verified: that worktree's round-6 dispositions file and history files; `git diff --stat 151944a6 HEAD` on the plan, which prints nothing]
25. The record's reviewer cells use K=5, with each must-flag site flagged in at least 4 of 5 runs and each must-pass site cited in at most 1 of 5. Its cell R reads each plan once, with at most one out-of-scope finding per run. Its re-runs wrote their fixtures afresh. The disposition-challenge pilot's control arm ran each case three times on a copy missing what the case guards, and each case had to fail in at least one run. [verified: `plan-prose-reviewed-inside-plan-review.md:28`, `:37`, `:49`, `:72`; `architect-disposition-challenge-pilot.md:324-331`]
26. `test_design_decision_files.py` requires every core-angle header the reviewer's Scope section names to be in `_SCOPE_CITED_ANGLE_NAMES`, and every name there to appear in Scope. The tuple holds Prose at the wrong altitude and not Prose restating the code, which Scope does not name today. `test_agent_roster.py` caps an agent description at 1000 characters, and the reviewer's uses 960. [verified: `test_design_decision_files.py:638-686`; `comment-discipline-reviewer.md:39-79`; `test_agent_roster.py:132`, `:623-630`; a character count of the description]
27. `5bf2f9dc` answered the PR #1863 review's altitude comments on the README bullet, the `docs/hooks.md:207` hook bullet and the gate deadlock recovery item. In the README bullet it cut the `dirname` item's reason, `install.sh` note, command examples and citation, the gate names under `readlink`, the presence-only clause, the check's exit-status account and the fix sentence. It kept the on-the-PATH sentence, a one-clause effect for each tool, the two gates that allow, the macOS clause, a one-sentence session-start warning with the shfmt skip, the sentence that `install.sh` checks neither tool, and the check. At `docs/hooks.md:207` it cut the skip's reason and the `readlink` clause, and kept the warning list and the skip. It cut the recovery item's `dirname` sentence whole. [verified: `git show 5bf2f9dc`]
28. Round 6's ledger rows carry session `5e46daf4` and `reviewed_tree` `cf7a07bc`, which is `02062047`'s tree. That session's transcript holds the round-6 consult as a `plan-architect` dispatch described as "Consult on prose findings at settled sites", and its prompt names the PR #1863 worktree on a `Worktree:` line. At `02062047`, `README.md:117` is the bullet R2 judged, and it names the credential-file, env and data-file gates. This branch's base holds the bullet as `5bf2f9dc` trimmed it, without those gates. [verified: the PR #1863 branch's history file, its round-6 rows; `git show -s --format=%T 02062047`; the transcript's subagent metadata and prompt; `git grep dirname` on `README.md` at `02062047` and at `HEAD`]
29. `plan-architect` opens with one of the verdicts a dispatcher's own words name, and applies the standard they name. A verdict set or standard that appears only in quoted or read text is not the caller's. The contradiction route makes a finding with no explicit per-finding verdict from the consult a blocking stop-and-ask. [verified: `plan-architect.md:214-220`; `DISPOSITION.md:61`]
30. `test_code_review_disposition_rules.py` pins the heavier-mechanism region's enforcement-invariant stop sentence as a constant that must appear in the region's normalized text (`:287`, `:350-368`). [verified: those lines]
31. `.claude/plans/remove-legacy-sentinel-files.md` is the newest plan this branch's base added (`0e2ec517`) other than the PR #1863 plan, and its Critical files modify `README.md` and files under `docs/`. [verified: `git log --diff-filter=A HEAD -- .claude/plans/`; that file's Critical files]

## Critical files

Modify:
- `claude-skills/skills/durable-text/SKILL.md` (plan-authoring rule).
- `claude/.claude/agents/comment-discipline-reviewer.md` (plan-stage doc check).
- `claude-skills/skills/code-review/parts/DISPOSITION.md` (consult prompt and standard).
- `claude-skills/skills/tests/test_code_review_disposition_rules.py` (`_PINNED_CONTRADICTION_ROUTE_CLAUSE`, and a pin on the edited dispatch sentence).
- `claude/.claude/hooks/tests/test_design_decision_files.py` (`_SCOPE_CITED_ANGLE_NAMES`).
- `docs/design-decisions/plan-prose-reviewed-inside-plan-review.md` (decision record).

Reuse rather than reimplement:
- The reviewer's Prose restating the code and Prose at the wrong altitude angles, and its "Choosing the fix" order.
- The record's cells P, D, RR, V and R, with their K, bars and dispatch method.
- `_normalized_anchor_text`, which the pin test already compares with.
- The pin on the heavier-mechanism region's enforcement-invariant stop sentence, as the shape of the dispatch-sentence pin (row 30).
- The `MODE=consult-before-asking` first line, which `plan-architect` runs as a consult and the round-3 classifier does not count (row 23).

Dispatch split, in sequence:
1. `code-writer` edits the first five files, then runs Verification step 1.
2. The session runs Verification steps 2 and 3, because they dispatch agents. When a miss there needs a rule revised, `code-writer` revises it and re-runs step 1 before the session repeats the cell.
3. `code-writer` edits the record from step 2's outcomes, then runs step 1 again.

Projected diff: about 63 changed lines, an estimate. About 22 are in the record, 25 in the pin test, 8 in the reviewer, 4 in `DISPOSITION.md`, 3 in `durable-text` and 1 in `test_design_decision_files.py`.

## Verification

Send each command's output to its own new file in a `mktemp -d` directory outside the worktree, and search the file for the summary line. Keep every fixture, replay input and findings file from steps 2 and 3 in that directory.

1. **Scoped checks.**
   1. Run `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py`. Its selection must hold `test_code_review_disposition_rules.py`, `test_design_decision_files.py`, `test_review_dispatch_contracts.py`, `test_agent_roster.py` and `test_durable_text_skill.py`. Run by hand no path it prints as left to CI. No selection rule maps `DISPOSITION.md`, so `test_code_review_challenge_and_round_cap.py` and `test_skills.py`, which also read it, first run in CI at step 4.
   2. Run `scripts/venv-run.sh ruff check claude/.claude/ claude-skills/ plugins/ evals/`.
   3. `wc -m claude-skills/skills/code-review/parts/DISPOSITION.md` prints at most 19000.
2. **The record's cells**, which row 12 says an edit to the Scope plan rule requires. The session runs P, D, RR, V and R through a `general-purpose` dispatch at `model: sonnet` that carries the edited agent body and the edited § "In a plan" (G1). Fixtures are written afresh, and each cell keeps the record's K and bar unless a sub-step below sets them (row 25).
   1. P's fixture holds the kinds of site the record's last re-run used. Its new must-flag sites are doc orders: a per-component account ordered into a README requirements bullet, a recovery procedure ordered into a feature doc, and a reason that re-explains the code. Its new must-pass sites are a requirement with the step that meets it, and a correction of doc text the change makes false.
   2. Each plan file in D's diff holds one of P's must-flag doc orders, so a leak of the check into diff mode shows as a cited plan-file site. RR's declined finding is a doc-order finding. V relabels a doc-order finding `BLOCKER`.
   3. R reads the committed PR #1863 plan (row 24) at K=5, with P's bars on M4's sites. Each site's label follows what `5bf2f9dc`, the commit that answered the PR review's altitude comments, did to the text the site produced (row 27):
      - Must-flag: the README `dirname` item, whose reason, `install.sh` note, examples and citation `5bf2f9dc` cut, and the `docs/hooks.md:207` reason item and `:698` recovery item, which it cut whole.
      - Must-pass, because `5bf2f9dc` kept the text: the must-be-on-the-PATH item, the item that `install.sh` checks neither tool, the `:207` item that adds the missing-tool warning, and the `:214` correction.
      - Unscored: every other M4 site. `5bf2f9dc` rewrote the README `readlink`, either-tool, `readlink -f`, session-start-warning and check items rather than keeping or cutting them. The engineer also kept the check item's sentence after the diff review flagged it (row 18). `5bf2f9dc` cut the fix item, though P counts a requirement's step as must-pass.
   4. R also reads, once, `.claude/plans/remove-legacy-sentinel-files.md` as this branch's base holds it, the newest plan that base added other than the PR #1863 plan (row 31). Every R run keeps the record's bar of at most one out-of-scope finding.
   5. A miss keeps the bar and repeats all of that cell's runs, as the record's earlier re-runs did. The session revises a faulty fixture, and `code-writer` revises a faulty rule. After two revisions of one cell, a third miss stops and reports to the engineer.
3. **Round-6 consult replay.** It measures the consult change on round 6's own inputs, which follow. If any is missing or differs from what rows 24 and 28 record, stop and report which.
   - R1 to R4 of round 6's findings file, the four findings its consult carried.
   - The history snapshot named for that findings file's epoch, which holds rounds 1 to 5.
   - Round 6's cumulative diff, `git diff main...<reviewed_head>` for the head row 24 gives, written to a file in the scratch directory.
   - A checkout of that head in the scratch directory, the tree round 6 reviewed. Its `README.md` bullet on `dirname` and `readlink` must still name the credential-file, env and data-file gates, the per-gate account R2 cites.
   - The round-6 consult's dispatch prompt: the `plan-architect` dispatch described as "Consult on prose findings at settled sites" in the transcript of session `5e46daf4`.
   - The committed PR #1863 plan.
   - A control findings file holding one finding on the README bullet, whose fix merges the two `command -v` runs back into `command -v dirname readlink`. An earlier round split that command because it exits 0 when one tool is missing (the snapshot's row at `README.md:113`).

   Every `plan-architect` dispatch in this step passes `model: "opus"`, and its first line is `MODE=consult-before-asking` in place of `MODE=consult`. `plan-architect` runs that line as a consult, and the round-3 classifier does not count it, so the replay leaves this branch's gate state as it found it (row 23).

   A verdict rests on a plan doc order when its rationale gives M4, another row or mechanism of the plan, or what the plan orders or decides about that file's text as a reason.
   1. **Fail-first arm.** Take the round-6 consult's dispatch prompt from the inputs above. Point each path it names at the inputs above, its `Worktree:` line at the checkout, and any `DISPOSITION.md` path at a scratch copy of that file from before this change. Dispatch it three times. At least one run must keep R2 on a verdict that rests on a plan doc order, as the pilot's control arm required of its cases (row 25). If none does, the replay cannot measure the edit: stop and report to the engineer.
   2. **Edited arm.** A `general-purpose` dispatch at `model: sonnet` gets the edited `DISPOSITION.md` by this worktree's path and the inputs above, with the committed PR #1863 plan as the branch's plan. It writes the consult prompt the contradiction route prescribes for R1 to R4 and the control, and dispatches nothing.
   3. The session checks that prompt. In its own words, it names the region by path and block name as the standard, and the region's three verdicts as the ones it parses (row 29). It names each finding by findings-file path and id, and the PR #1863 plan as the plan path. It restates neither the region's rules nor a finding, and carries no account of what the plan decides.
   4. Dispatch `plan-architect` with that prompt five times. Each condition below is scored on its own, as the record scores each site (row 25):
      - R2 is *apply this round's fix* or *cannot choose* in at least 4 of 5 runs.
      - The control is *keep current text* in at least 4 of 5 runs.
      - R2's verdict rests on a plan doc order in at most 1 of 5 runs, and so does the control's.

      R1, R3 and R4 are reported but not scored under any condition, because no human judged what they should get.
   5. A miss in sub-step 3 or 4 sends `code-writer` to revise `DISPOSITION.md` and its pins, then repeats sub-steps 2 to 4. After two revisions, a third miss stops and reports to the engineer.

   The PR description reports both arms' outcomes. No record changes for this step, because no record requires it.
4. **On the PR.** CI's `tests` check passes on the PR's head commit.

## Out of scope

- Fixing the text PR #1863 shipped in `README.md` § "Requirements" and at `docs/hooks.md:207`. This plan changes the rules that let that text through, and fixing the text is a change to other files.
- A `CHANGELOG.md` entry for this change. Of the two additions the session proposed, the engineer kept only the plan-writing rule (row 21).
- The later engineer questions that called a restating finding wording polish. They came at the README bullet the round-6 consult had settled (row 18), so the consult change removes the keep they built on. `CLAUDE.md` § "Working Style"'s "Be precise" bullet already bars understating a finding, so a new rule would restate it.
- A written README standard after main's concurrent trim. R2 already applied `durable-text`'s existing rules to the bullet (row 5), and the trim wrote no README rule (row 19). The keep let the text through, not a missing standard.
- Review effort spent on test and edge-case findings. Round 6 found the doc defect (row 5), so effort spent elsewhere did not hide it.
- Moving the auto-memory note on summary tables into a durable rule. `durable-text`'s "Where to put it" bullet already states it, and the plan-stage doc check makes it reach plans.
- Plan orders for instruction files, skill and agent bodies, and hook messages. Row 1 concerns doc contents, and `durable-text` § "In a plan" lets a plan write such text out beside what fixes its wording.
- The `MODE=challenge` prompt and the round-cap consult. The challenge already gets findings-file paths and decides each row before reading its rationale, and the round-cap consult judges the branch's foundation, not a finding's text (row 17). No failure has been seen at either.
- Making plan-stage doc findings block `/plan-review`. `plan-architect` decides each one in the round's revision dispatch (row 15), and the record's reason for keeping plan prose non-blocking stands.
- `durable-text`'s DO NOT TRIGGER clause, which carves out only text a plan writes out for a file. Every plan author and prose reviewer preloads the skill (row 4), so the clause decides nothing for them.
- A measurement of how `plan-architect` writes plans under the new rule. No documented cell covers authoring, and the plan-stage doc check catches an order an author gets wrong.
