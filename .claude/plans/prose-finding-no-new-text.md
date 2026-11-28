# Cut the volume and copies of review-driven prose

## Context

Goal: cut how much comment and doc text the review loop produces, and how many copies of it, without skipping any finding.

Ask: "I didn’t say to exclude I said there was too much documentation and multiple copies" (typed, correcting the session's earlier draft of the goal); "I think both should go in this PR" (typed, answering a question that named changelog-only caveats and a prose-reviewer change); "This is the level of simplicity yes" (typed, answering a question about a smaller design whose shown description said it would add no new changelog-only rule)

Problem: the rules that govern shortening protect facts, and two `/code-review` instructions add text.
So when the trouble is too many facts or repeated ones, nothing in the review loop cuts them.
In the case that exposed this, PR #1650 (a small pricing bug fix), the engineer approved the PR but called it far too verbose, with the same information written in several places.

Why now: these are shared review rules, so they apply to every branch that runs `/code-review`.

Intended outcome: the prose reviewer asks to delete or shorten text that its location's reader doesn't need at that altitude, and to keep the copy at the correct altitude among redundant ones.
No finding is skipped to achieve this.
This is a partial improvement that accepts some bad suggestions.
Nothing reliably catches a bad cut: a cut of text the same PR added never shows in the final diff, so a needed fact could be lost unnoticed.
Text can still grow during review fixes before the prose reviewer runs, and cut text can come back.

## Approach

Reword `comment-discipline-reviewer`'s Comment verbosity angle and `/code-review`'s item 12a line to flag text no reader needs, and to keep the copy at the correct altitude among redundant ones. Delete ", never the fact" from the global `CLAUDE.md` and the two `/code-review` sentences that ask for added text. The whole design skips no finding and adds no guard layer.

Alternatives set aside:
- **The earlier design**, with a fix rule, a re-review rule, a list of protections, a replay test and a design record: the engineer chose this smaller design (row 1).
- **A keep clause** ("Keep anything another rule requires, and keep a fact when unsure"): both adversarial reviews recommended dropping it (row 24).
- **Limiting copy cuts to repeats the single-source-of-truth bullet bars:** that bullet's stand-alone-prose exception (`CLAUDE.md:25`), read with the Restated canonical rule angle's exemption (`comment-discipline-reviewer.md:180-183`), could protect repeated text in every instruction file (row 24).
- **Requiring the surviving copy to sit in a maintained doc or the code:** the engineer rejected it in favor of the copy at the correct altitude (row 21).
- **Leaving item 12a's index line as it is:** the orchestrator checks 12a from that line, which would then describe a narrower angle than the agent applies (row 13).
- **Quoting each fact that must survive, a fixed keep limit and a run-validity check in Verification:** the engineer called that strategy compounding defensive engineering (row 23).

**Assumption ledger**

**Root:** Nothing in the review loop asks to cut text no reader needs or a copy at the wrong altitude, and two instructions ask for more text:
- The rules that govern shortening keep every fact (`comment-discipline-reviewer.md:83`, `CLAUDE.md:117`).
- Comment verbosity names only narration (`comment-discipline-reviewer.md:77-79`).
- Only a record doc's restated rule draws a finding for a repeat (`comment-discipline-reviewer.md:177-189`).
- Two `/code-review` sentences ask for added text (`code-review/SKILL.md:402`, `:408`).

**Givens:**
- G1. Spawning `comment-discipline-reviewer` by name runs the installed body, which resolves into the main checkout rather than this worktree until the change merges and is pulled. Every subagent loads the installed global `CLAUDE.md` the same way. Reason: `./install.sh` stows `~/.claude/` from one checkout, so the harness, not this plan, decides which file a run reads (`docs/design-decisions/plan-prose-reviewed-inside-plan-review.md:28`).
- G2. Reading a file loads each project rule whose `paths:` glob matches it (`.claude/rules/review-pipeline-dispatch.md:26`). `claude/.claude/agents/*.md` matches two rules (`.claude/rules/skill-and-agent-self-review.md:6`, `.claude/rules/review-pipeline-dispatch.md:5`), and no rule glob in this repo matches `agent-reviews/`. Reason: the harness, not this plan, decides what a read loads.

**Mechanisms:**
- **M1.** In `claude/.claude/agents/comment-discipline-reviewer.md`, replace the Comment verbosity block (`:77-83`) with this, wrapped like its neighbors:

  > **Comment verbosity** — text its location's reader doesn't need at that altitude. The fix is deletion or shorter text. Of redundant copies, keep the one at the correct altitude. Text another reader needs is a Prose at the wrong altitude finding instead.

  anchors: root, row1, row5, row9, row10, row11, row12, row19, row21, row24
- **M2.** In `claude-skills/skills/code-review/SKILL.md:140`, change item 12a's index line to `   - Comment verbosity — text no reader needs, or a repeat of a copy that sits at the correct altitude` (this plan's wording). anchors: row1, row10, row13, row21, row24
- **M3.** In `claude/.claude/CLAUDE.md:117`, delete ", never the fact", so the bullet ends "trim narration.". anchors: row1, row7, row12
- **M4.** In `code-review/SKILL.md:402`, delete "; mark the boundary with an in-code comment so the future re-evaluation has a hook", so criterion 5 ends "operating scale.". In `:408`, delete "If the guidance has a durable home (header comment, migration note, runbook line in the file), ADDRESS it there.". anchors: root, row1, row17, row18
- **M5.** Add one bullet under `CHANGELOG.md`'s `[Unreleased]` › `### Changed` (this plan's wording):

  > **Code and plan review can now ask to cut text no reader needs, including repeated copies, and `/code-review` drops two instructions that added text.** The cuts come from `comment-discipline-reviewer`'s Comment verbosity angle and `/code-review`'s item 12a. DEFER criterion 5, an edge case below current scale, no longer asks for an in-code boundary comment. The invalid "General skill guidance, not PR scope" rationale no longer sends the guidance to a durable home the file already has. The global `CLAUDE.md`'s "One line, not a paragraph" bullet no longer says "never the fact". The change is live on `git pull`.

  anchors: row1, row24

**Rows:**
1. [engineer-verified: "This is the level of simplicity yes"] Asked whether the session's small design was the level of simplicity they had in mind, the engineer said yes. In the session's wording, that design rewords the prose reviewer's wordiness rule, deletes ", never the fact" from the global instructions, deletes the two `/code-review` instructions that add text, and compares the old and new reviewer on a few real passages. It adds no fix rule, re-review rule, list of protections, replay test, changelog-only rule or design document. The session's message named what it gives up:
   - some bad cuts, with the engineer's PR review as the final check;
   - text that still grows during fixes;
   - unchanged text left alone, and plan wordiness perhaps not covered;
   - a few examples that cannot prove safety.
2. [engineer-verified: "This is the level of simplicity yes"] Row 1 supersedes the engineer's earlier answers about the earlier design: "Let's run plan-it yes", "Limit to facts (Recommended)", "Finding's file (Recommended)", "Fix lines only (Recommended)", "Pointer if needed (Recommended)" and "Keep it, short (Recommended)". The last kept a design record, which row 1's shown text dropped. Row 6 had already superseded "Leave it alone (Recommended)".
3. [engineer-verified: "Be wary of compounding defensive engineering though"] The design adds no guard layer, and nothing pins or re-tests M1's wording in CI.
4. [engineer-verified: "Agent is cooperative not undeclared"] In the declaration reviewers judge this plan against, `agent` is `cooperative`, not `undeclared`.
5. [engineer-verified: "I didn’t say to exclude I said there was too much documentation and multiple copies"] Every finding is still resolved, and the design cuts volume and copies.
6. [engineer-verified: "I think both should go in this PR. I'm also okay with these changes."] The answer put a prose-reviewer change and changelog-only warnings in this PR. M1 is the prose-reviewer change. Row 1 supersedes the changelog-only half, because its shown text said the small design adds no new changelog-only rule.
7. [engineer-verified: "I accept"] Two of the recommendations the engineer accepted still apply. The global instructions lose only ", never the fact" (M3), and the reviewer removes no existing rule copy (rows 10, 11). Row 1 supersedes the accepted fix rule and changelog sentence.
8. [engineer-verified: "it needs to be tested against many other examples"] Row 24's accepted comparison sets the scale of that testing: five PRs, disclosed as unable to show the rule is safe across all documentation.
9. [verified: `comment-discipline-reviewer.md:77-83`, `:120`, `:125`] Two parts of the current block contradict the new rule: "Separate sentences that each carry a distinct fact are not verbosity" (`:80-81`) and "keeping every fact" (`:83`). So M1 replaces the whole block. `:120`'s "keeping every fact" binds only Paragraph readability's reorder fix, and `:125` already sends rationale the reader does not act on to Comment verbosity.
10. [verified: `comment-discipline-reviewer.md:142-146`, `:177-189`, `:241-243`; `CLAUDE.md:107`; `.claude/rules/skill-and-agent-self-review.md:23`; `ai-instruction-and-memory-files/SKILL.md:93-101`; `agent-review/SKILL.md:100-110`; `plugins/skill-management/skills/skill-review/SKILL.md:112-127`] M1 sends text another reader needs to Prose at the wrong altitude, whose fix is relocation.
    - A redundant copy at the wrong altitude is deleted, not moved. Moving it beside the copy at the correct altitude would create the repeat M1 flags, and the cross-angle check (`:241-243`) rejects a fix that trades one angle's violation for another's.
    - An added repeat in an instruction file can now draw Comment verbosity, although Restated canonical rule exempts instruction files (`:180-183`). That includes a repeat a loaded rule asks for or allows. `skill-and-agent-self-review.md:23` says to duplicate shared rule text into each skill, and `ai-instruction-and-memory-files`, `agent-review` and `skill-review` allow a duplicate under stated conditions. Row 24's intentional-repeat risk covers these, and this plan adds no exception.
    - A record doc restating a rule can draw both angles, and the cross-angle check keeps their fixes consistent.
11. [verified: `comment-discipline-reviewer.md:69`, `:247-252`] Two separate rules limit where a Comment verbosity finding lands with a diff:
    - It lands only on an added or modified line (`:247-252`), so text outside the diff is never flagged, preserved records and existing rule copies included. A fix therefore edits a file the diff already touches.
    - A plan file under `.claude/plans/` that appears in a diff is out of scope (`:69`).
12. [verified: `CLAUDE.md:98-99`, `:117`] `:99` bars dropping a fact to shorten a sentence, and `:98` keeps a non-obvious why. Both lines stay (row 7). M1's "shorter text" could be read as conflicting with `:99`, and this plan adds no exception for that (row 24).
13. [verified: `code-review/SKILL.md:87-89`, `:140`, `:143`; `claude/.claude/hooks/tests/test_design_decision_files.py:607-614`] The orchestrator checks the base checklist itself, item 12a included, so M2's line carries M1's verdict: text no reader needs, and a repeat only where a copy sits at the correct altitude. Text another reader needs stays with the Prose at the wrong altitude line (`:143`). The lockstep test compares only the name before " — ", which stays "Comment verbosity".
14. [verified: Grep for each replaced phrase; `test_design_decision_files.py:638-645`, `:804-841`] No test pins the replaced block, `SKILL.md:140`'s description, `:402`, `:408` or `CLAUDE.md:117`. The Scope-cited angle names and the Paragraph readability hash cover only text this plan leaves alone. No test changes.
15. [verified: `.claude/rules/skill-and-agent-self-review.md:16-19`; `docs/design-decisions/plan-prose-reviewed-inside-plan-review.md:43`; `.gitignore:41`] The rule file asks for a fresh allow/deny pair before staging, kept in a scratchpad. Verification's comparison is that pair, kept under the gitignored `agent-reviews/`. The plan-prose cells' by-hand re-run covers edits to the Scope plan rule and the Plan prose paragraph, which this plan leaves alone.
16. [verified: `code-review/SKILL.md:137`, `:388`] A cut can take the contradiction route in two ways, and each can cost a consult or a blocking stop for the engineer. This plan adds no rule for either (row 3) and does not measure the cost.
    - A cut of text that an earlier round's fix added undoes that fix. There, a consult keeps the current text unless the finding names a defect under a stated rule, and a block two earlier rounds rewrote goes to a blocking stop. M1 is such a rule, so a consult can let the cut stand.
    - Item 12 (`:137`) keeps an existing comment unless it restates what the code does, and checks `git diff` for deleted comment lines. So when a 12a cut removes a comment line the base holds, item 12 can ask for it back. Restoring it undoes that round's fix, which takes the same route. Item 12 stays as it is (row 26).
17. [verified: `code-review/SKILL.md:133`, `:402`, `:408`, `:462`] M4's two sentences ask for added text whether or not a reader needs it. Item 10 still flags a limitation invisible to a future reader, an edge case ignored by design included, and its fix is then an ADDRESS judged on its own terms. A criterion-5 DEFER still reaches the PR body's Deferred table through `render` (`:462`).
18. [verified: the dispatching session's run of `~/.claude/scripts/config-get.sh architect_disposition_challenge_pilot`, which printed `false`; `docs/design-decisions/architect-disposition-challenge-pilot.md:154-165`] M4 edits the DEFER span that the pilot's fixture set checks. The record treats such a PR as a recorded disable only while the key is on, and the key is off.
19. [verified: this repo's public review comments on PRs #376, #731, #813, #1313 and #1650] The engineer's reviews across PRs ask for less text or one copy at the right place, so the rule does not rest on #1650 alone:
    - #376: "You can omit this. This is not durable documentation but rather an artifact of the revision this PR submits."
    - #731: "This is useless in CLAUDE.md. Why do you need to restate what plan-it does in CLAUDE.md?"
    - #813: "This is general skills documentation (belongs in docs) that you've added into an individual skill that has nothing to do with code-review. Put this in the right place." The reply records deleting the sentence rather than moving it, because `docs/design-decisions.md` §42 already held the fact.
    - #1313: "This README addition is EXTREMELY long. Take a look at what's around it. The README is intended for human audience, not agents."
    - #1650: "Approved but way too verbose, and the same type of info is written in multiple places".
20. [engineer-verified: "I'm not going to carefully review every cut in either the session or the final PR. That's not realistic."] The engineer's review is not a check on cuts. This supersedes row 1's "with the engineer's PR review as the final check", and row 24 accepts that a needed fact could be cut unnoticed.
21. [engineer-verified: "You keep the copy that exists at the correct altitude."] Rejecting the session's proposal that a surviving copy sit in a maintained doc or the code, the engineer said which copy survives. M1 says so.
22. [engineer-verified: "base your heuristic on guidance from multiple PRs so that we don't overfit to the first sample I gave you"] Row 19 grounds the rule in review comments across PRs, and Verification compares the two versions on five PRs.
23. [engineer-verified: "strategy reeks of compounding defensive engineering"] The strategy was the session's three recommended additions to Verification: quoting each fact that must survive, a fixed keep limit, and a run-validity check. Verification adds none of them.
24. [engineer-verified: "Sure"] Asked whether the architect should update the plan with the adversarial review's wording and the shown test changes, item 12a's line and the changelog included, the engineer said yes. In the session's wording, the shown text held:
    - M1's wording, without the keep sentence or the limit of copy cuts to repeats the single-source-of-truth bullet bars.
    - Verification step 3's comparison and its disclosures.
    - These risks and limits:
      - The reviewer may treat an intentional repeat as redundant. PR #1608's input tests this on one case.
      - A needed fact could be cut unnoticed, and no other check should be counted on to catch it.
      - The change won't stop all extra writing, and cut text may be added again.
      - It may do little for unreadable text.
      - `CLAUDE.md:99` could be read as conflicting with "deletion or shorter text", and no other exception is added.
      - The reviewer may add unneeded "see this other file" pointers.
25. [verified: `comment-discipline-reviewer.md:63-64`] With a `plan_path:` input, M1 cuts a plan's description of current code only when the plan's reader doesn't need it. `:64` still protects design rationale and set-aside alternatives. Prose at the wrong altitude does not apply to a plan (`:63`), so plan text another reader needs draws no finding. This plan adds no further protection, and the comparison has no plan input (row 24).
26. [engineer-verified: "Sure I accept them"] Asked whether they approved two recommendations, the engineer said yes. In the session's wording, those were:
    - Add one test condition to the step 3 that row 24 records: both versions read repository files as they stood in the PR version being tested. It changes only how the test runs, not the reviewer, and adds no run or pass/fail threshold.
    - Leave `code-review/SKILL.md` item 12 as it is, because it helps catch lost comments, and disclose the conflict. A disagreement could cost an extra consult or a stop for the engineer's decision. Removing item 12's limit could also let unrelated comments be removed, which would go beyond the approved changes.

## Critical files

- `claude/.claude/agents/comment-discipline-reviewer.md`: M1.
- `claude-skills/skills/code-review/SKILL.md`: M2 (`:140`) and M4 (`:402`, `:408`).
- `claude/.claude/CLAUDE.md`: M3.
- `CHANGELOG.md`: M5.

Reuse as they stand: the reviewer's diff-only scope (`comment-discipline-reviewer.md:247-252`), its cross-angle check (`:241-243`), its Prose at the wrong altitude angle (`:142-146`), and the contradiction route (`code-review/SKILL.md:388`).

One `code-writer` dispatch makes all four edits.

Projected diff: about 25 lines.

## Verification

1. `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py` passes with no test file edited (row 14).
2. `/skill-review` passes on the `code-review/SKILL.md` diff (hook-enforced), `/agent-review` on the agent diff, and `ai-instruction-and-memory-files` on the `CLAUDE.md` diff.
3. **Old-versus-new comparison** (row 24), the fresh allow/deny pair row 15 names. Run it on M1's final wording before staging, and again if a review rewords the block.
   - **Versions:**
     - Each run dispatches `general-purpose` at `model: sonnet`, told to follow an agent body it reads from `agent-reviews/prose-compare/` (G1, G2).
     - The old body is `git show ee776d5d:claude/.claude/agents/comment-discipline-reviewer.md`. The new body is a plain copy of the same path in this worktree.
     - Both versions read and search repository files only at the last commit of the input's range, never in the working tree (row 26). They use `git show <rev>:<path>` and `git grep <pattern> <rev>` in place of the body's own reads and searches. The agent body and the diff are the exception.
     - Each version runs twice on each input.
   - **Inputs**, each a diff passed as `diff:` and saved under the gitignored `agent-reviews/prose-compare/`, with nothing committed:
     - PR #722: `git diff bc8c4b9f 3649d90a`. Its review complained about comments in `install.sh` and `pyproject.toml`.
     - PR #963: `git diff c2f00625 db71970b`. Its review complained about `docs/private-project-redaction.md`.
     - PR #1608: `git diff 04d3d13d 7f179cb4`. Its review called the test-code carve-out prose in `claude/.claude/CLAUDE.md`'s single-source-of-truth bullet a little too much but partly needed.
     - PR #1495, the must-keep case: `git diff 06495e11^ 06495e11`. Its review asked for the findings to be included in `docs/design-decisions/defect-class-exit-rule.md`.
     - PR #1650: `agent-reviews/pr1650-full.diff`, the range `0dc44c8c..e351901b`.
   - **Judging**, fixed before the first run:
     - The session writes a private key of passages and judging basis for each input in its scratchpad, outside every folder a run is handed a path into.
     - Where a complaint covers a whole PR, the session or an agent picks its passages.
     - Judge by the engineer's own review comments, never by a later commit such as `e9682e07` for #1650 or `545ecfc8` for #963.
     - A cut or move is its site plus the facts or copy it removes or relocates, whatever its wording.
     - Claim an improvement only when both runs of one version show a difference and neither run of the other does.
   - **Report** to the engineer, per input and side by side:
     - every cut and move each version proposed, with its fix text, and where the versions differ;
     - whether each addresses the engineer's complaint on that PR, and whether anything needed was lost;
     - any cut to text the engineer wanted kept, even when only one new-version run makes it;
     - how many "see this other file" pointers each version proposes.

     The report also states:
     - Both versions load the installed global `CLAUDE.md`, which says "never the fact" until this change merges and is installed. So the comparison does not measure M3 and may show fewer cuts than the merged change makes.
     - The #722 and #963 complaints are mainly about readability, so they test this rule weakly.
     - The test is not blind, because the session has read the feedback on these PRs. For each whole-PR complaint, the report names who picked its passages.
     - No input is a plan file, so the effect on plans is untested.
     - The comparison cannot show the rule is safe across all documentation.

## Out of scope

- A rule on what `/code-review` fixes add, so text can still grow during fixes (row 1).
- Text outside a diff, including existing rule copies and PR #1650's merged text (rows 7, 11).
- `CLAUDE.md:98-99`, the Paragraph readability and Prose at the wrong altitude blocks, the Scope plan rule, `code-writer.md` and `tighten-prose/SKILL.md` (rows 9, 10, 12, 15, 25).
- Item 10, item 12 and the DEFER list beyond M4 (rows 16, 17, 26).
- A committed fixture, hash pin or design record for M1 (rows 2, 3).
- A plan-file input to the comparison (row 24).
