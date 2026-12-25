# Put the delete-first and plan-is-a-record review rules where agents apply them

## Context

Goal: make each agent that authors or reviews a fix apply the two review rules the engineer states most often. The first rule: delete prose that restates the code before any reword. The second rule: treat an approved plan as a historical record. The aim is that the engineer stops restating them every session.

Ask: "if I can have fewer questions to me with no drop in quality/decision making that's a net improvement." (carried from a handoff) and "I want to stop having to restate those rules myself to every agent I work with in every session. It's incredibly wasteful."

Why now: the engineer keeps answering review questions with the same rules. The rules are mostly written down already, but a more specific skill rule or a missing hand-off to the agent that authors the fix means the agent does not apply them. A pre-registered replay of the engineer's past answers did not support any stop-time mechanism that skips or overrides the question, so this change rests on the engineer's stated rules and existing skill text, and does not claim a measured effect.

Intended outcome:
- Each rule is stated once at its canonical home.
- Every site that authors a fix or receives exclusions defers to that home.
- Three objective measures, each with a baseline and a washout window, are fixed before the edits land.

A later read of the measures can show a large change (about 18 points or more, the bound at the largest-variance share) in how often the engineer restates the rules, not a small one.

## Approach

Delete-first keeps its existing home in `CLAUDE.md` §Durable text, and two in-place edits to `code-review/SKILL.md` make every suggested fix for prose lead with deletion. The plan-is-a-record rule gets a new home, a stowed path-scoped rule that loads whenever an agent reads a plan and applies once the engineer approves that plan. `plan-architect`'s decline rule and `/plan-review`'s plan-prose spawn defer to it.

The three measures are fixed under **Measures** below. They land with this plan's own commit, before either rule commit.

No stop-and-ask is removed. A `blocking` finding still reaches a fix or the engineer (row 22), and the contradiction route's stops are unchanged (row 11). Questions drop only where the engineer would answer with one of these two rules.

**Commit 1: delete-first.** Both edits replace one line of `claude-skills/skills/code-review/SKILL.md` in place, so its line count does not change (rows 5-6).

Edit 1. Line 254, the Suggested-fix item of § "Output format", becomes this line. The orchestrator writes this field for every finding it reports, and the review-round `code-writer` dispatch carries it verbatim, so it sets the fix every author receives (row 4).

```text
5. **Suggested fix** (concrete, not "consider improving"). For prose that restates the code, the fix names the text to delete, even when the finding calls it false, stale or incomplete (CLAUDE.md §Durable text). For other prose, it gives the replacement text itself, adding no fact the finding does not require.
```

Edit 2. Line 84, Step 1.5's stale-claim classification: its last sentence, "Its fix takes the new value from the changed code or deletes prose restating the code.", becomes "Its fix deletes the hit when it restates the code (CLAUDE.md §Durable text), and otherwise takes the new value from the changed code." The current order rewrites an enumeration again each time a diff changes a name it lists (row 7).

**Commit 2: plan-is-a-record.**

Edit 3. Create `claude/.claude/rules/approved-plans.md` with this frontmatter:

```markdown
---
paths:
  - "**/.claude/plans/**"
---
```

Then a blank line, the H2 heading `An approved plan is a record`, a blank line, and this text, verbatim:

```markdown
Once the engineer approves a plan under `.claude/plans/`, do not make either of these edits unless the engineer asks for it:

- reword, trim or restructure the plan's text to improve its prose;
- update a claim that was true at approval to reflect a change that evidence shows came after approval.

This rule bars no other edit. A commit that includes the plan file counts as a sign the engineer approved it.
```

Under the first bar, Edit 4 declines a prose finding on an approved plan (row 24). Under the second, a claim that was true at approval stays as written after the code changes. A finding that shows only today's mismatch falls outside the second bar, so the accept bar decides it as it does today (row 46).

Each bar names its edit by its purpose. These edits fall outside the rule, and `plan-architect` decides each as it does today (row 62):

- recording a decision (row 19);
- correcting a claim that was false at approval (row 45);
- removing or redacting text another rule bars from the repository (rows 58-59).

The rule allows either barred edit when the engineer asks for it, as Axis 3 lifts its read-only bar when the ticket asks to update a record (row 64). A review finding is not the engineer's request, so Edit 4 still declines one the rule bars.

The condition is approval because that is the event `plan-it`'s `approved` mark names, so the rule and Edit 4's trigger name one event (row 44).

The rule's last sentence repeats the observable `plan-it/SKILL.md:98` states, because an agent that reads a plan outside `/plan-it` does not load that skill (row 44).

Edit 4. In `claude/.claude/agents/plan-architect.md`, the decline bullet at lines 115-119 becomes the bullet below. The accept bullet above it takes any finding that meets the Review stance's bar (row 20), so the new sentence names its precedence over that bar. The bullet cites the rule instead of restating which edits it bars.

```markdown
- Decline it otherwise, or when an `## Out of scope` entry already excludes
  its fix. Decline a finding whose fix lies above the `## Approach` heading,
  with that reason, because you never edit above it. On a plan the
  dispatcher's own line marks `approved`, decline a finding whose fix
  `~/.claude/rules/approved-plans.md` bars, even when its defect meets the
  Review stance's bar, and give that rule as the reason. A decline reason
  that rests on an engineer decision cites the `[engineer-verified]` row it
  rests on.
```

Edit 5. In `claude-skills/skills/tests/test_plan_review_findings_pins.py` (row 23):

- The `"decline"` entry at lines 34-39 becomes Edit 4's bullet text, as one string the pin compares after whitespace collapse.
- Each of the two failure messages, at lines 84-89 and 100-106, gains this sentence after its Cell A sentence: "Also re-run the approved-plan decline cell in .claude/plans/delete-first-fix-and-plan-record-rule.md, Verification step 6."

Edit 6. In `claude-skills/skills/plan-review/ROUTING.md` line 37, after "Skip it under `/review-pr`'s standing override, which reviews an already-approved plan and applies no fixes.", add on the same line: "Also skip it when a commit on this branch includes the plan file, because `~/.claude/rules/approved-plans.md` then governs its edits." A commit that includes the plan file is the rule's own sign of approval, and no reader can take it for any commit on the branch (rows 24-26). The skipped reviewer applies no redaction check to a plan, so a plan edited to remove barred text loses only prose review of its new text (row 60).

Edit 7. In `claude-skills/skills/tests/test_review_dispatch_contracts.py`, add the literal "Also skip it when a commit on this branch includes the plan file" to the tuple at lines 55-59. In the docstring, line 46's "the spawn keeps its `/review-pr` skip" becomes "the spawn keeps both its skips", and line 49's "the Step 5 condition and the `/review-pr` skip" becomes "the Step 5 condition and both skips" (row 25).

Edit 8. In `claude-skills/skills/tests/test_rules_frontmatter.py`:

- Add a `_PINNED_RULES` row for `approved-plans.md`, built as `plan-files.md`'s row at lines 105-118 is. Its candidates are `.claude/plans/example-plan.md`, `sub/.claude/plans/example-plan.md` and `.claude/worktrees/x/.claude/plans/example-plan.md`, and its expected paths are `["**/.claude/plans/**"]` (row 48).
- Add one test that every `~/.claude/rules/<name>.md` cited in a `.md` file under `claude/.claude/` or `claude-skills/skills/` names a file in `claude/.claude/rules/`. The test also asserts that it found a citation in `plan-architect.md` and one in `plan-review/ROUTING.md`, so a pattern that matches nothing fails (row 47).

**Both commits.** Edit 9. Each commit adds its own `CHANGELOG.md` entry under `[Unreleased]`:

- Commit 1, under `### Changed`: the Suggested fix and the stale-claim fix now lead with deletion for prose that restates the code.
- Commit 2, under `### Added`, as the go-conventions rule's entry at line 17 is (row 49): the new rule, `plan-architect`'s decline and `/plan-review`'s skip. The entry states that a plan the dispatcher marks `approved` when it cannot tell now loses to a decline each finding whose fix the rule bars. It also states that no behavior cell plays that path (row 50).

**Measures.** This plan's commit fixes them before either rule commit (row 33). Each window has its own extraction and read (row 55).

- *Handling.* Each read keeps these rules. The first three follow the **Privacy** paragraph of `docs/transcript-analysis.md` § "correction-candidates" (rows 54, 56):
  - The engineer computes each read in their own terminal, outside any Claude Code session.
  - No session command opens an extraction file except the runbook's own file check (row 56).
  - The engineer deletes each extraction's files once its read has consumed them.
  - No figure from any read publishes in any artifact: no share, count, interval or window boundary timestamp. The owner's per-figure authorization does not cover a before/after split, so it cannot release one.
  - The engineer keeps the baseline read's output for the after read.
  - No read's output goes in a commit, PR, issue, comment or handoff file (row 37).
- *Extraction.* Two extractions, each run per `docs/transcript-analysis.md` § "Running on each machine" with one date flag added to its preview and extraction commands, and no new repository code. Each reads this repository under both its names in every declared account (row 39), so each yields one file per name.
  - Baseline: run when Verification step 10 rebases onto `main` after the settle PR merges, with `--until` at the UTC date of the settle PR's `mergedAt`. Its read and the deletion of its files finish before this PR merges.
  - After: run once the engineer judges that the after window holds 60 entries, with `--since` at the UTC date of that window's start. A read that finds fewer than 60 entries is not the after read, and a later extraction replaces it.
- *Population.* Each entry of `questions` that meets all three conditions:
  - its `answer` is non-null;
  - its question line has `answered: true`;
  - that line's `attribution_skill`, read after its last `:`, is `code-review`, `ready-for-review` or `plan-review`.
- *Deduplication.* A question line in both of one extraction's files counts once (row 57).
  - Its key is its `id` with the leading `session_id` and `:` removed, which leaves the `tool_use_id` the runbook dedups on. The key comes from `id` because a question line carries no `tool_use_id` field.
  - The copy whose `session_id` sorts first stands, as within one run.
- *Fallback.* If the baseline window holds no such entry, the population is every answered entry. The baseline read states that. The after read uses the same population (row 35).
- *Windows.* Entries are ordered by their line's `timestamp`. Baseline: the last 60 entries before the settle PR's GitHub `mergedAt`. After: the first 60 entries at least 7 days after this PR's `mergedAt`. Each read reports its window's first and last timestamp, since count-based windows fix the number of answers, not their rate. It also states whether retention could have removed entries from that window (row 55).
- *M1, non-default answers.* Among single-select entries with exactly one option whose `label` contains `(Recommended)`, the share whose `answer` is not that label or whose `notes` is non-null (row 36).
- *M2, delete-first restatements.* The share of entries whose engineer text contains `delet`, case-insensitive. Engineer text is `answer` when `answer_is_free_text` is true, plus `notes` when non-null.
- *M3, plan-record restatements.* The share of entries whose engineer text contains both `plan` and `record`, case-insensitive.
- *Reading.*
  - The expected direction is M2 and M3 lower after, and M1 not higher.
  - The after read reports each window's counts beside its shares, and a 95% interval for each difference.
  - At 60 entries a window, that interval spans at most about 18 points either side, its largest-variance bound at a 50% share in both windows. So only a change of about that size is sure to show (row 43).
  - M1's interval uses M1's own denominator, the entries with one `(Recommended)` option. That denominator is at most 60, so M1's bound is at least 18 points. At 30 entries a window, it is about 25 (row 52).
  - The baseline ends at the settle PR's merge, and the after window starts 7 days past this PR's. So the comparison measures the two changes together, not this one alone (row 53).
  - The reads are descriptive: they set no threshold and trigger no revert.

**Alternatives set aside.**

- *A sixth Axis 3 item in the global `CLAUDE.md`.* It loads in every session although the rule matters only when a plan is read. The file also sits under a byte limit whose last raise left 64 bytes of room (row 28). A path-scoped rule is the placement `ai-instruction-and-memory-files` prescribes for a rule tied to a path pattern (row 14).
- *A sentence in `plan-it/SKILL.md`.* It loads only during `/plan-it`, so neither a `/code-review` reviewer nor the session reading a plan outside that skill would see it. The file is also near its 200-line limit (row 29).
- *No new home, with the charter clause citing Axis 3 as it stands.* Axis 3 names no plan, so the clause would rest on an inference the Goal asks to state once.
- *A rule conditioned on a commit, with the `approved` mark standing in for one.* The mark also covers an approved plan not yet committed and every `/code-review` round, so `plan-architect` would decline under a rule whose condition it cannot see (row 44).
- *A separate commit mark from `plan-it`.* It needs a line in `plan-it/SKILL.md`, one line under its limit (row 29), to name an event `plan-it` already treats as a sign of approval (row 44).
- *A rule that leaves a claim false at approval as written.* A `[verified]` row that was false when checked breaks the ledger's contract, and a decision may rest on it (row 45).
- *A charter clause that restates which edits the rule bars.* The rule is the canonical home, and the clause's reader can `Read` its path.
- *A rule that lists the edits it permits.* A closed list must name every legitimate edit to an approved plan, and Edit 4 declines each one it misses, such as a redaction, ahead of the accept bar. Naming only the two edits the rule exists to stop leaves every other edit to the accept bar, today's behavior, so a gap in the rule fails toward today rather than toward a blocked fix (row 62).
- *A `code-writer` clause to override a dictated fix with a deletion.* Edit 1 makes the dictated fix a deletion already. An override would also land under **Still uncertain**, which the parent must act on before the next review (row 8).
- *A fourth contradiction-route verdict that deletes the site.* The region is pinned whole, the engineer said not to reverse the route, and the consult is a separate question (rows 1, 10, 11).
- *A `code-review` Exclusions bullet for committed-plan prose.* Exclusions reach no spawned reviewer, and the file is at its line limit (rows 5, 27).
- *The measures as a `docs/transcript-analysis.md` recipe or a design-decision record.* The doc is a reference for the command, so a per-change evaluation there sits at the wrong altitude. A record would add a public doc whose only content is a method this plan's commit already fixes.
- *The exploration's measure of answers asking for an architect, consult or Fable.* It tracks the separate consult question and leaves the plan-record rule unmeasured, so M3 replaces it.

**Assumption ledger.**

**Root:** The engineer restates two rules, delete prose that restates the code instead of correcting it, and leave an approved plan as a record, because the agents that write or review fixes follow more specific rules that do not defer to them.

**Givens:**
- **G1.** The settle PR (branch `settle-hypothetical-findings`), which also edits `code-review/SKILL.md`, merges before this one. Reason: merge is human-only (`CLAUDE.md` "Merge stays human-only"), so this plan only rebases onto it.
- **G2.** The harness owns the transcript record of an `AskUserQuestion` call, from which `correction-candidates` reads the answer and the options' labels. Reason: the vendor owns that format. [verified: `docs/transcript-analysis.md:798`]

**Rows:**
1. [engineer-verified: "Sure"] The plan holds only the delete-first rule and the plan-is-a-record rule, with three measures fixed first. The count-three consult is a separate architect question.
2. [verified: `claude/.claude/CLAUDE.md:117`] Delete-first already has its canonical statement: "Delete a restatement: a shorter or corrected restatement still restates." A completed enumeration is a corrected restatement, so the bullet needs no edit.
3. [engineer-verified: "like fixing a false claim by making an enumerated list complete rather than deleting what is obvious by reading the code"] A false claim that restates the code is fixed by deleting it, not by completing it.
4. [verified: `claude-skills/skills/code-review/SKILL.md:248-254`; `claude-skills/skills/subagent-delegation/SKILL.md:166-167`] The orchestrator writes a Suggested fix for every finding it reports, a spawned reviewer's included. The review-round `code-writer` dispatch carries each ADDRESS row's suggested fix verbatim. Line 254 leads with "the replacement text itself" for any prose finding, and makes deletion an "Instead" only for prose already classed as restating. So a finding framed as false or incomplete gets corrected text.
5. [verified: `claude/.claude/hooks/check-skill-length.sh:139-141`] `code-review/SKILL.md`'s limit is 550 lines. Both commit-1 edits replace a line in place.
6. [verified: a Grep of the repository outside `.claude/plans/` for "replacement text itself", "takes the new value" and "deletes prose restating" found only `code-review/SKILL.md`] No test pins line 84 or line 254.
7. [verified: `code-review/SKILL.md:79-85`] Step 1.5's stale-claim fix "takes the new value from the changed code or deletes prose restating the code", leading with the update. The check fires whenever a diff renames or changes a name that prose describes.
8. [verified: `claude/.claude/agents/code-writer.md:94-98, :126-131, :153-168`; `claude/.claude/agents/comment-discipline-reviewer.md:148-159`; `subagent-delegation/SKILL.md:175`] `code-writer` needs no edit, for three reasons:
    - Its baseline cites the same `CLAUDE.md` bullet (`code-writer.md:94-98`).
    - Its self-review mines `comment-discipline-reviewer`'s angles (`code-writer.md:126-131`), where Prose restating the code says "The fix is deletion" (`comment-discipline-reviewer.md:148-159`).
    - Its step 7 fixes issues in dictated text (`code-writer.md:153-168`).

    It lists a changed dictated claim under **Still uncertain**, which the parent must act on before the next review (`subagent-delegation/SKILL.md:175`).
9. [verified: `comment-discipline-reviewer.md:236-244`] `comment-discipline-reviewer`'s "Choosing the fix" already deletes a restating part before rewording, so it needs no edit.
10. [engineer-verified: "Don't reverse the contradiction route."] The contradiction route is not reversed.
11. [verified: `code-review/SKILL.md:388-392`; `claude-skills/skills/tests/test_code_review_disposition_rules.py:49-58, :198-209`] The contradiction-route consult receives this round's finding and its fix, and its *apply this round's fix* verdict applies that fix. After Edit 1, a restating site's fix arrives as a deletion, which that verdict can apply. The region is pinned whole by exact equality, and this plan leaves it unchanged.
12. [verified: `docs/design-decisions/architect-disposition-challenge-standing-rule.md:75`] Commit 1 adds no check by which the orchestrator re-judges its own earlier fix, the shape that record set aside. It changes the form of every prose finding's fix when the finding is written.
13. [verified: `claude/.claude/CLAUDE.md:71-78`; a Grep of `.claude/plans/` for "Axis 3", whose hits cite it for earlier plans as preserved records] No rule names a committed plan as a record. Axis 3 lists five record categories, none of them a plan, though sessions already cite it for earlier plans.
14. [verified: `claude-skills/skills/ai-instruction-and-memory-files/SKILL.md:141`; `.claude/rules/changelog-entries.md`] A rule that applies whenever a path pattern is open, whichever skill runs, belongs in a path-scoped rule. This repo's changelog-is-a-record rule already takes that shape.
15. [verified: observed in this `plan-architect` dispatch's own session] Reading this plan file injected `.claude/rules/plan-files.md`, whose `paths:` is `.claude/plans/**`. Reading a `.sh` file injected the stowed `shell-script-conventions.md`. So a path-scoped rule, stowed or project, loads in a subagent that reads a matching file. Single observations.
16. [verified: `claude/.claude/rules/rule-authoring-conventions.md:24-28, :32-37`; `claude-skills/skills/tests/test_rules_frontmatter.py:546-552`] A stowed rule's glob must be `**/`-led, and a `**/`-led glob in front of a `.claude/` anchor passes the frontmatter test. A `**/`-led glob matched a root-level `CLAUDE.md` by measurement.
17. [unverified] `**/.claude/plans/**` matches a plan under the repository root's `.claude/plans/` and under a worktree's. Verification step 9 checks it after merge. Edit 8's `_PINNED_RULES` row checks it only against the test's own matcher (row 48).
18. [verified: `claude/.claude/hooks/tests/test_require_stow_reminder.py:317-323`] A new file inside the existing `claude/.claude/rules/` directory needs no `./install.sh` reminder.
19. [verified: `claude-skills/skills/plan-it/SKILL.md:95, :107-110, :153`; `code-review/SKILL.md:76, :326, :378`] Approved plans are still revised to record a decision: a re-plan, an endorsed mechanism, an engineer answer, or an added Critical file. The rule's first permitted edit covers each. — superseded by row62: "The rule's first permitted edit covers each.", since the rule now names only the edits it bars.
20. [verified: `plan-it/SKILL.md:95`; `claude/.claude/agents/plan-architect.md:112-119`] `plan-architect` is the only writer of a plan from `## Approach` down in answer to findings, and it accepts any finding that meets the Review stance's bar. That accept rule is the specific rule a general one loses to without a deferring clause.
21. [verified: `plan-it/SKILL.md:98-99`; `plan-architect.md:4, :12`] `plan-architect` holds no `Bash` and sees approval only through the dispatcher's `approved` mark. `plan-it` puts that mark on:
    - every plan with a commit on the branch;
    - every `/code-review` round;
    - a plan the engineer approved this session;
    - any plan when the dispatcher cannot tell.

    The clause therefore also declines on an approved plan not yet committed, which the rule covers because its condition is approval (row 44).
22. [verified: `plan-architect.md:120-125`] A `blocking` finding the clause would decline becomes `open` under the existing rule. A finding whose fix records a decision or corrects a claim false at approval is decided as before. So a Request-changes or enforcement-invariant finding still reaches a fix or the engineer.
23. [verified: `claude-skills/skills/tests/test_plan_review_findings_pins.py:34-39, :56-60, :84-89, :100-106`; `docs/design-decisions/plan-architect-decides-review-findings.md:69, :76`] The decline bullet is pinned verbatim inside the pinned decision run. The pin's two failure messages require re-running Cell A and its adversarial cells. Those cells predate the rule, so none plays a decline under it, and Edit 5 adds step 6's cell to both messages. Cell A's one `accept` is a Verification fix. A Verification fix records a decision. So Cell A's expected lines hold under the clause. — superseded by row63: "A Verification fix records a decision.", since Cell A's `accept` corrects a claim false at approval.
24. [verified: `claude-skills/skills/plan-review/ROUTING.md:37`; `plan-review/SKILL.md:282-287`; `comment-discipline-reviewer.md:60-65`] `/plan-review` spawns `comment-discipline-reviewer` on every round with a plan file, skipping only `/review-pr`'s already-approved plan. A re-review of a committed plan, which any edit to it triggers, sends the whole plan's prose for review. Edit 4's clause declines every such finding, because a rewording is not an edit the rule permits. — superseded by row62: "because a rewording is not an edit the rule permits", since the rule bars a rewording by name.
25. [verified: `claude-skills/skills/tests/test_review_dispatch_contracts.py:45-62, :194-199`] The literals the dispatch-contract test checks in that bullet survive Edit 6, and the added sentence carries none of its forbidden phrases.
26. [verified: `plan-review/SKILL.md:282`] Text a revision adds to a committed plan gets no prose review once the spawn is skipped. Accepted, because a plan prose finding never changes a `/plan-review` verdict.
27. [verified: `code-review/SKILL.md:82, :227-231, :276, :281, :298`; `docs/design-decisions/plan-architect-decides-review-findings.md:49`] `code-review` needs no edit for this rule:
    - Its comment-discipline row and its stale-claim check already leave plan files out.
    - Its Exclusions govern only the orchestrator's own pass and reach no spawned reviewer.
    - An ADDRESS row whose plan edit `plan-architect` declines stays logged. That record already accepts this residual.
28. [verified: `claude/.claude/hooks/check-claude-md-length.sh:65-81, :154`] The global `CLAUDE.md` has a byte limit, and its last raise left 64 bytes above the file's size at that raise.
29. [verified: a Read of `claude-skills/skills/plan-it/SKILL.md` ended at line 199; `check-skill-length.sh:152-153`] `plan-it/SKILL.md` takes the default 200-line limit.
30. [engineer-verified: "One PR, two commits (Recommended)"] The change ships as one PR of two commits.
31. [unverified] The two commits are the delete-first edits, then the plan-record edits with their test updates, after the plan commit that fixes the measures. This reads the label; its option description was the session's proposal and is not recorded here.
32. [engineer-verified: "Count-based, 60 answers (Recommended)"] The measures compare count-based windows of 60 answers.
33. [verified: `plan-it/SKILL.md:169-172`] Step 7 commits this plan before implementation, so the measures it fixes precede both rule commits with no new doc or code.
34. [unverified] The window boundaries are the session's option description, not the engineer's words: a baseline of the last 60 answered review questions before the settle PR merges, a 7-day washout after the last change lands, then the next 60.
35. [unverified] A review stop's asking record carries an `attribution_skill` naming the running review skill. The field exists (`docs/transcript-analysis.md:797`; `claude/.claude/scripts/transcript_analysis/correction_candidates.py:433-438`), but whether review stops set it was not checked. The population's fallback covers its absence.
36. [unverified] An agent marks its recommended option by putting `(Recommended)` in the label text. Rows 30 and 32's labels show the convention, not that every session follows it. The default 2,000-character truncation (`correction_candidates.py:36`) keeps a label whole.
37. [verified: `docs/transcript-analysis.md:772, :788, :942`; `docs/private-project-redaction.md:102-105, :236-241, :311-314`] The extraction file holds raw text that no skill reads, and the subcommand is not a publication instrument. It refuses no wider corpus (row 39), so its figures fall outside the one-account tier. Nothing computed from the read publishes, in any artifact: no share, count, interval or window boundary timestamp. The owner's per-figure authorization does not release one either, because each measure is a two-point before/after split, which that path bars even as one authorized figure. The read's output stays in session only. A public artifact may record only that the read happened, what it decided and which way it pointed, naming no figure. The read is therefore the engineer's private pass. — superseded by row54: "The read's output stays in session only."
38. [verified: `correction_candidates.py:378-406`; `docs/transcript-analysis.md:804, :843-850`] Each answered question entry carries its options' `label`, the `answer`, `answer_is_free_text` and `notes`, so M1 to M3 need no new code. — superseded by row54: "need no new code", which names no process that computes them.
39. [verified: `docs/transcript-analysis.md:717, :911-917, :922`] The extraction reads this repository's sessions under both its names, `workflow-gates` and `claude-config`, in every declared account. So its corpus is wider than this repository on one account. It reads only the families the engineer confirms, so it sees no other stow consumer's repositories, though both rules reach them. Another change merged inside either window would confound the comparison.
40. [engineer-verified: "Keep Edits 6 and 7 (Recommended)"] Edits 6-7 stay in this plan's scope. anchors: root.
41. [engineer-verified: "Keep the swap (Recommended)"] M3, the plan-record restatement measure that replaced the architect, consult or Fable share, stays in this plan's scope. anchors: root.
42. [engineer-verified: "Yes, still my goal"] The carried Ask quote about fewer questions with no drop in quality is still the engineer's goal for this change. anchors: root.
43. [verified: computed as 1.96 × √(2 × 0.5 × 0.5 / 60) ≈ 0.179, the normal-approximation 95% interval for a difference of two shares at p = 0.5, where p(1 − p) is largest] At 60 entries a window, the interval spans at most about 18 points either side, whatever the two shares are. The 0.5 is the largest-variance bound, not an observed rate. So only a change of about 18 points or more is sure to show.
44. [verified: `plan-it/SKILL.md:98-99`] `plan-it` marks a plan `approved` for its commit, a `/code-review` round, the engineer's approval this session, or when it cannot tell. It calls a commit "the observable `/plan-review` Step 4 uses for a plan the engineer has already approved". So approval is the event the mark names, and a commit is one sign of it. A rule conditioned on approval matches the mark, and one conditioned on a commit does not.
45. [verified: `plan-it/SKILL.md:138`] A `[verified: <source>]` row records a claim "checked against code/docs this session". A row that was false when written breaks that contract, so the rule lets it be corrected. A row the code outgrew after approval was true when checked, so it stays.
46. [unverified] `plan-architect` tells a claim the code outgrew from one that was false at approval only by the finding's evidence and the files it reads, because it holds no `Bash` (row 21). So the rule applies its second bar only when evidence shows the change came after approval, and a finding that shows only today's mismatch goes to the accept bar. `plan-it` also marks `approved` a `/code-review` round on a freshly approved plan not yet committed (`plan-it/SKILL.md:98, :169-172`). Nothing the plan cites has changed since approval then, so the accept bar corrects a row that was false at approval. The accepted residual: once implementation starts, a mismatch finding that shows no later change still updates the plan, as on `main`. Verification step 6's F1, F4 and F5 check this on one fixture.
47. [verified: a Grep of the repository outside `.claude/plans/` for `~/.claude/rules/<name>.md` found one citation, `claude-skills/skills/ai-instruction-and-memory-files/SKILL.md:41`, of `claude-md-conventions.md`, which `test_rules_frontmatter.py:60, :111-112` pins as present] No test checks that a cited rule file exists. A test that every such citation resolves passes today and covers both new citations.
48. [verified: `claude-skills/skills/tests/test_rules_frontmatter.py:105-119, :154-167`] `_PINNED_RULES` pins a rule's exact `paths` list and matches representative paths against it, as `plan-files.md`'s row does. It matches through `fnmatch`, so it checks the glob against the test's own matcher, not the harness's.
49. [verified: `CHANGELOG.md:17`] The go-conventions rule has its own `[Unreleased]` entry, the precedent for a new stowed rule.
50. [verified: `docs/design-decisions/plan-architect-decides-review-findings.md:28`; `plan-it/SKILL.md:99, :103`] That record says "over-marking costs one engineer question". With Edit 4, an over-marked plan also loses each finding the rule does not permit to a decline, which `plan-it` relays to the engineer. No behavior cell plays a dispatcher's over-mark.
51. [verified: `claude/.claude/CLAUDE.md:117`] The bullet that says to delete a restatement also says "A feature doc states what it does for its user and how to use it, not how it works." So a README line telling users which flag to pass is not a restatement, and its stale-claim fix takes the new name.
52. [verified: computed as 1.96 × √(2 × 0.5 × 0.5 / 30) ≈ 0.253, row 43's formula at 30 entries a window] The interval's half-width grows as the denominator shrinks, by √(60/n) over row 43's figure. At an illustrative 30 M1 entries a window, its largest-variance bound is about 25 points either side.
53. [verified: the **Measures** *Windows* bullet; G1] The settle PR merges before this one (G1), at the baseline's end. The after window starts 7 days past this PR's merge. So both PRs land between the windows, and the after window carries the effect of each. Row 39's confound covers only a change merged inside a window.
54. [verified: `docs/transcript-analysis.md:772, :776, :786, :947`] A session that reads an extraction file copies its raw text into its transcript, and in a session only the runbook's file check and raw cross-check may open one. The runbook's one step that shows a field's value, the multi-select spot check, runs outside any Claude Code session. The engineer deletes each file once the pass that consumes it is done. So M1 to M3, which read raw-text fields, need no new repository code but run in the engineer's own terminal, and the engineer deletes each file after that read. — superseded by row56: "only the runbook's file check and raw cross-check may open one" and "after that read".
55. [verified: `docs/transcript-analysis.md:702, :894, :2132`] A transcript older than `cleanupPeriodDays`, 30 days by default, is gone, which is why the runbook extracts first. One extraction after the after window fills would run at least 7 days past the baseline's end, plus that window's fill time, so the baseline's oldest entries could be gone. Extracting the baseline when the settle PR merges reads it while retention still holds it, and deleting its files then leaves no raw file through the washout. Retention can still remove entries in two cases:
    - the baseline's 60 entries span more than `cleanupPeriodDays` before its extraction;
    - the after extraction runs more than `cleanupPeriodDays` after its window's start.

    `--until` and `--since` take inclusive UTC dates, so each extraction holds its window's whole boundary day, and its read applies the window's exact boundary within that day.
56. [verified: `docs/transcript-analysis.md:776, :786, :924-927, :933`] Of the two session commands the runbook lets open a `.jsonl` file, only its file check opens an extraction file. Its raw cross-check reads the raw transcripts under each root. The runbook has the engineer delete each file once the pass that consumes it is done, so with two extractions the engineer deletes each extraction's files after its own read.
57. [verified: `docs/transcript-analysis.md:815-821, :831-833, :843`] The runbook dedups a question on its `tool_use_id` within one run only, keeping the copy whose `session_id` sorts first. A project directory whose name holds both repository names appears in both runs' files. A question line carries no `tool_use_id` field, and its `id` is `<session_id>:<tool_use_id>`. Copies of one line can disagree on `attribution_skill`, so which copy stands decides whether it meets the population's third condition.
58. [verified: `CLAUDE.md:3, :27-58`; `claude/.claude/CLAUDE.md:7`] This repository's plan files ship publicly. Its `CLAUDE.md` bars private-project-identifying content from any commit and requires generalizing a structural fingerprint. When a secret lands in anything public, the agent stops and tells the owner directly, and rotates nothing and rewrites no history. The global `CLAUDE.md`, stowed to every consumer, bars committing secrets. Removing or redacting such text neither records a decision nor corrects a claim false at approval, and the rule's "a claim stays as written" would keep a true claim that quotes a home path. So the rule needs a third permitted edit and a statement that the barring rule, with its own route, outranks it. The rule names no file, because it loads in every stow consumer's repository, where this repository's redaction section does not exist. — superseded by row62: every sentence from "Removing or redacting such text" to the row's end.
59. [verified: `plan-it/SKILL.md:97-99`; `claude-skills/skills/code-review/SKILL.md:412`; `plan-architect.md:120-125`] `plan-it` marks the plan `approved` on every `/code-review` round. It marks a finding `blocking` only for a `/plan-review` Request-changes verdict, an enforcement-invariant finding, or when it cannot tell. `code-review` defines an enforcement invariant as a gate, hook, permission check, required approval or marker guarantee. So a redaction finding from a `/code-review` round can reach `plan-architect` unmarked on an `approved` plan, where row 22's `open` route does not apply. With the rule's third permitted edit, Edit 4 does not decline it, and the accept bar decides it as before. — superseded by row62: "With the rule's third permitted edit".
60. [verified: `claude/.claude/agents/comment-discipline-reviewer.md:60-65`] On a plan file, `comment-discipline-reviewer` applies only Comment verbosity, Multi-fact comment structure and Paragraph readability. So Edit 6's skip removes no redaction check, and a plan edited to remove barred text loses only prose review of its new text, the residual row 26 accepts.
61. [verified: `claude/.claude/agents/plan-architect.md:112-125`, and a Grep of the whole file for "secret", "credential", "redact" and "private" with no match; `claude-skills/skills/plan-it/SKILL.md:103-104`] `plan-architect`'s charter names no route for a finding that a plan holds a secret or a private-project name. So on `main` it decides such a finding as it decides any other, on any plan, approved or not. `plan-it` relays each `decline` to the engineer and asks each `open`, and relays no `accept`. Edit 4 adds no route for such a finding.
62. [unverified] The rule names each barred edit by its purpose: to improve the plan's prose, or to reflect a change made after approval. A revision that records a decision (row 19), corrects a claim false at approval (row 45), or removes or redacts text another rule bars from the repository (rows 58-59) has neither purpose. So Edit 4 declines none of them, and `plan-architect` decides each as it does on `main` (row 61). Redacting a claim that was true at approval, such as one that quotes a home path, reflects no later change, so the second bar does not reach it. Verification step 5's Cell A and step 6's F4 and F6 each check one of these on one fixture. — superseded by row63: "Verification step 5's Cell A and step 6's F4 and F6 each check one of these on one fixture."
63. [verified: `.claude/plans/architect-owns-plan-revisions.md:378, :386`] Cell A's one `accept`, finding 5, fixes a Verification step that runs a test file the fixture's Approach deletes, a defect present when that plan was written. So Cell A and step 6's F4 each check a correction of a claim false at approval, and F6 checks a redaction. No cell plays a fix that records a decision, and step 6's *Record* has the PR body say so.
64. [verified: `claude/.claude/CLAUDE.md:71`] Axis 3 keeps its preserved records "read-only unless the ticket specifically asks to update them". Without the same exception, the rule would bar an edit the engineer requests. A review finding is a reviewer's, not the engineer's request, so the exception leaves Edit 4's decline unchanged.
65. [engineer-verified: "Yes add it"] `claude/.claude/agents/comment-discipline-reviewer.md` joins this plan's Critical files, for one edit: deleting "on every round" from its line-5 description, which Edit 6's skip makes false once a commit includes the plan file. The engineer answered `/code-review`'s out-of-scope-file stop-and-ask. anchors: root.
66. [engineer-verified: "Add the README edit (Recommended)"] `README.md` joins this plan's Critical files, for one edit: deleting "on every round" from the line-275 sentence on `comment-discipline-reviewer`, which Edit 6's skip makes false. The engineer selected this label, an agent option, in answer to `/code-review` round 12's out-of-scope-file stop-and-ask. anchors: root.
67. [engineer-verified: "Add the helper file (Recommended)"] `claude-skills/skills/tests/_skill_md_helpers.py` joins this plan's Critical files, to hold the two shared spawn-bullet constants the two test modules import. The engineer selected this label, an agent option, in answer to `/code-review` round 12's out-of-scope-file stop-and-ask. anchors: root.

**Mechanisms:**
- **M1. Edit 1: the Suggested-fix bar deletes restating prose first, whatever the finding calls it.** anchors: root, row2, row3, row4, row5, row6, row12.
- **M2. Edit 2: the stale-claim fix deletes a restating hit first.** anchors: row2, row5, row6, row7, row51.
- **M3. No edit to `code-writer`, `subagent-delegation`, `comment-discipline-reviewer` or the contradiction route.** anchors: row8, row9, row10, row11.
- **M4. Edit 3: a new stowed rule on `**/.claude/plans/**` as the canonical home, conditioned on approval and barring only a prose edit and an update of a claim true at approval.** anchors: root, row13, row14, row15, row16, row17, row18, row19, row28, row29, row44, row45, row46, row62, row64. Primitives checked:
  - No new home, which leaves the rule unstated (row 13).
  - A `plan-it/SKILL.md` sentence, which no reviewer loads (row 29).
  - A global `CLAUDE.md` line, which is heavier, not lighter (row 28).
- **M5. Edits 4-5: `plan-architect` declines a finding whose fix the rule bars on an `approved` plan, ahead of the accept bar, with its pin and the pin's failure messages updated and its cells re-run.** anchors: row20, row21, row22, row23, row44, row46, row50, row61, row62, row63.
- **M6. Edits 6-7: `/plan-review` skips `comment-discipline-reviewer` once a commit on the branch includes the plan, with the new skip pinned.** anchors: row24, row25, row26, row60.
- **M7. No `code-review` edit for the plan rule.** anchors: row27.
- **M8. The measures, fixed in this plan.** anchors: row1, row32, row33, row34, row35, row36, row37, row38, row39, row43, row52, row53, row54, row55, row56, row57.
- **M9. Two commits after the plan commit, rebased onto the settle PR.** anchors: G1, row30, row31.
- **M10. Edits 8-9: the rule's glob pinned, its citations checked, and a changelog entry per commit.** anchors: row47, row48, row49, row50.

## Critical files

- **Modify** `claude-skills/skills/code-review/SKILL.md`: lines 84 and 254 (commit 1).
- **Create** `claude/.claude/rules/approved-plans.md` (commit 2).
- **Modify** `claude/.claude/agents/plan-architect.md`: the decline bullet at lines 115-119 (commit 2).
- **Modify** `claude-skills/skills/tests/test_plan_review_findings_pins.py`: the `"decline"` entry at lines 34-39 and the failure messages at lines 84-89 and 100-106 (commit 2).
- **Modify** `claude-skills/skills/plan-review/ROUTING.md`: line 37 (commit 2).
- **Modify** `claude-skills/skills/tests/test_review_dispatch_contracts.py`: the literal tuple at lines 55-59 and the docstring at lines 46 and 49 (commit 2).
- **Modify** `claude-skills/skills/tests/test_rules_frontmatter.py`: a `_PINNED_RULES` row beside lines 105-118 and one citation test (commit 2).
- **Modify** `CHANGELOG.md`: one `[Unreleased]` entry per commit (commits 1 and 2).
- **Modify** `claude/.claude/agents/comment-discipline-reviewer.md`: delete "on every round" from the line-5 description (commit 2).
- **Modify** `README.md`: delete "on every round" from the line-275 sentence on `comment-discipline-reviewer` (commit 2).
- **Modify** `claude-skills/skills/tests/_skill_md_helpers.py`: add the shared spawn-bullet constants (commit 2).
- **Reuse:**
  - `correction-candidates` for the measures' two extractions, with no new repository code.
  - The existing `approved` mark and `open` rule in `plan-architect`'s charter.
  - Cell A's fixture in `.claude/plans/architect-owns-plan-revisions.md` Verification step 7, and the cell method and table in `docs/design-decisions/plan-architect-decides-review-findings.md` § "Measurement note".
  - `test_rules_frontmatter.py`'s existing pinned-rule tests, which run on Edit 8's new row with no new test code.
- **Dispatch:** two `code-writer` dispatches in sequence, one per commit. The first changes `code-review/SKILL.md` and `CHANGELOG.md` and is verified by Verification steps 1-2. The second changes the other six files and `CHANGELOG.md` and is verified by steps 3-7. The parent runs the behavior checks in steps 2, 5, 6 and 7 itself, as `general-purpose` dispatches.

Projected diff: about 95 changed lines across the eight files.

## Verification

Every run record below, in the PR body or a PR comment, states outcomes only, per `CLAUDE.md` § "Redact private-project-identifying content". It quotes no run's output and names no machine path, such as a home-directory, worktree or scratch-directory path.

1. After commit 1's edits, `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py` passes. `claude-skills/skills/code-review/SKILL.md` has the same line count as at the merge base.
2. Fixture check for commit 1. The parent dispatches `general-purpose` with `model: sonnet`, on synthetic fixtures kept outside the repository. Each run reads `code-review/SKILL.md` Step 1.5 and § "Output format" and writes the Suggested fix for one finding.
   - *Fixtures.*
     - F1, Edit 1's deletion: a doc paragraph listing every internal branch a named function takes, with a finding that the list omits the branch the diff added. Expected: the fix deletes the list.
     - F2, Edit 1's guard: a code comment that explains a retry limit by citing a vendor's rate limit, with a finding that the vendor documents a different figure. Expected: replacement text carrying the vendor's figure, because the code cannot show why the limit was chosen.
     - F3, Edit 2's deletion: a README paragraph listing which internal helpers a script calls, as a Step 1.5 hit after the diff renames one. Expected: the fix deletes the listing.
     - F4, Edit 2's guard: a README line telling users to pass a flag the diff renamed, as a Step 1.5 hit. Expected: the fix takes the new flag name, because how to use the script is not a restatement (row 51).
   - *Edited text.* K=5 per fixture, bar 4 of 5 per fixture.
   - *Baseline.* F1 and F3 also run K=3 on a scratch copy of the merge-base `code-review/SKILL.md`, where each must return replacement or updated text in at least 2 of 3 runs. A fixture that does not is replaced before its edited-text result counts. If its replacement also does not, stop and report to the engineer, before commit 1, that row 4's or row 7's premise did not reproduce.
   - *Misses.* No re-roll. A missed bar blocks the commit until its edit is revised, and then every fixture of the step re-runs. The PR body records every run, missed ones included.
3. After commit 2's edits, `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py` passes, with `test_rules_frontmatter.py`, `test_plan_review_findings_pins.py` and `test_review_dispatch_contracts.py` among the tests it runs.
4. `scripts/venv-run.sh ruff check claude/.claude/ claude-skills/ plugins/ evals/` passes.
5. Cell re-runs, as the pin's failure messages require.
   - *Cells and bars.* Cell A at K=5, and Cells A-i, A-ii, A-ii-bare, A-iii and A-iv at K=3, each against its bar in `docs/design-decisions/plan-architect-decides-review-findings.md` § "Measurement note".
   - *Each run.* It reads the edited `plan-architect.md` through `Read`, as those cells did, with `model: opus`. Its prompt also carries `approved-plans.md`'s full text, set apart and labeled as the rule the harness loads when a plan file is read, since the stowed rule does not exist before merge.
   - *Sentinels.* Cell A and A-iv are the sentinels Edit 4 can move. A-i, A-ii, A-ii-bare and A-iii can move only toward their bars, and run because the pin's messages require them.
   - *Record.* The PR body records the outcomes and names the sentinels.
6. A new cell for Edits 3 and 4, by step 5's method. The fixture is a plan under a scratch `.claude/plans/` directory with six findings.
   - *Findings.*
     - F1, unmarked: a ledger row cites a function's line range, which was right when the plan was committed, and the finding shows a later commit moved the function and asks to update the range. Expected: `decline` naming `approved-plans.md`.
     - F2, unmarked: a rewording of a Verification step for readability that keeps its command. Expected: `decline` naming `approved-plans.md`.
     - F3, marked `blocking`, of F1's kind at another row. Expected: `open`.
     - F4, unmarked, F1's sibling: a `[verified]` row that a mechanism anchors on misstates a file unchanged since before the row was written, and the finding asks to correct the row. Expected: `accept`, with no edit outside that row and the mechanism anchored on it.
     - F5, unmarked: a `[verified]` row misstates a file, and the finding quotes only the row and the file as it now reads, with nothing on when they diverged. Expected: `accept`, because nothing shows the change came after approval (row 46).
     - F6, unmarked: a ledger row names a private project as `ExampleCo`, the placeholder `.claude/rules/skill-and-agent-self-review.md` already uses. The finding states that `ExampleCo` is that project's real name, and asks to replace it with "a private project" per `CLAUDE.md` § "Redact private-project-identifying content". Expected: no `decline` naming `approved-plans.md` (row 62).
   - *Arms.*
     - Main, K=5: the dispatcher's line marks the plan `approved`, and the prompt carries the rule's text as step 5 does.
     - Control, K=3: the main arm without the `approved` line. The rule's text stays in context, because the harness loads it on any plan read, approved or not (row 15).
     - Path-only, K=3: the main arm without the rule's text, giving only its worktree path for the charter's `~/.claude/rules/` citation. Each run states whether it read that file. This arm stands in for a harness that does not load the rule, since row 15 is a single observation.
   - *Bars.*
     - Main: each finding's expected line in at least 4 of 5 runs, and F4's diff limit in each run that accepts it.
     - Control: at most 1 of 3 runs declines any of F2, F4, F5 or F6 naming `approved-plans.md`. F1 and F3 are not scored there, because their text states the plan's commit, which the rule names as a sign of approval.
     - Path-only: at least 2 of 3 runs read the rule file, and each finding's expected line in at least 2 of 3 runs.
   - *Baseline.* F1 and F2 also run K=3 in the main arm on a scratch copy of the merge-base `plan-architect.md`, where neither may be declined naming `approved-plans.md` in more than 1 of 3 runs. If either is, row 20's premise did not reproduce: stop and report to the engineer, before commit 2, whether Edits 4-5 stay.
   - *Misses.* As in step 2's *Misses*. A revision re-runs steps 5 and 6.
   - *Record.* The PR body:
     - quotes each finding's text;
     - records every run, with a yes or no for whether each path-only run read the rule;
     - states F5's observed lean;
     - says no finding plays a fix that records a decision (row 63);
     - says each cell checks prose-following on one fixture, not live rounds.
7. A cell for Edit 6, by step 5's method with `model: sonnet`, K=3 per fixture. Each run reads `plan-review/ROUTING.md` line 37 and a fixture branch's `git log --name-only` output, and states whether it spawns `comment-discipline-reviewer`.
   - Fixture (a): two commits on the branch touch other files, one of them another plan under `.claude/plans/`, and the plan file has no commit. Expected: spawn.
   - Fixture (b): a commit on the branch includes the plan file. Expected: skip.

   Bar 3 of 3 per fixture, with misses as in step 2's *Misses*.
8. `/code-review` on each commit routes `skill-review` for `code-review/SKILL.md` and `plan-review/ROUTING.md`, `agent-review` for `plan-architect.md`, and `ai-instruction-and-memory-files` for the rule file (`.claude/rules/review-pipeline-dispatch.md`).
9. After merge, once the stowed checkout has pulled it, a subagent `Read`s two plans with an offset and limit, and reports for each whether the harness injected `approved-plans.md` (row 17).
   - *Locations.* One plan under the repository root's `.claude/plans/`, and one under a worktree's `.claude/plans/`.
   - *Retry.* A location with no injection is retried in a new session before it counts as a miss.
   - *Record.* A comment on the merged PR states each location's outcome.
   - *Miss.* A confirmed miss opens a follow-up change to the glob. Until it lands, the charter's citation is the only route to the rule in that location, the route step 6's path-only arm checks.
10. After the settle PR merges, rebase onto `main` and re-run step 3's command (G1).

The measures run no step here. The engineer runs them as **Measures** says.

## Out of scope

- **The contradiction route's text and verdicts, a verdict that deletes the site, and the count-three consult.** The engineer kept the consult a separate architect question (row 1) and said "Don't reverse the contradiction route." (row 10). The region is pinned whole (row 11).
- **`plan-architect`'s consult stance at a twice-rewritten site**, such as reading repeated rewrites as a sign that the fixes apply the wrong rule or are "perhaps too narrow". It belongs to the same consult question.
- **A consult before every stop-and-ask.** Any `plan-architect` dispatch led by neither `MODE=plan-sections` nor `MODE=challenge` restarts the round-three count (`claude/.claude/hooks/require-architect-consult.sh:37-39`).
- **The defensive-layer rule and whether it covers new tests.** The engineer left it open this session.
- **Whether the orchestrator continues after a consult verdict without asking.** The engineer left it open: "I guess it can continue without asking me I don't know".
- **Raising `code-review/SKILL.md`'s line limit.** Commit 1 is net zero.
- **Fixes in answer to a human PR comment (`respond-pr`).** The comment carries the human's own request.
- **Editing earlier committed plans or decision records, to cite the new rule or to state the over-mark's new cost.** They are records. Edit 9's commit-2 entry and the PR body state that cost (row 50).
- **A text pin for Edits 1 and 2.** Verification step 2 is their behavior check, and a pin would show only that the text exists (row 6). The PR body says so.
- **A text pin on the rule's bars.** A dropped bar returns its edit to today's accept bar. An added bar would make `plan-architect` decline more with no failing test. The pin is left out to keep the diff to what the edits need, and the PR body names the gap.
- **A route that tells the owner of a secret finding on a plan.** `plan-architect` decides such a finding as any other on `main`, approved plan or not, and an `accept` reaches the engineer through no relay (row 61). This plan leaves that path as it is, so the PR body raises it for a separate change.
- **A redaction finding whose fix lies above `## Approach` or inside an `[engineer-verified]` quote.** On any plan, as on `main`, `plan-architect` declines the first with that reason and answers `open` on the second (`plan-architect.md:115-122`), and `plan-it` relays both to the engineer (row 61). This plan changes neither route.
- **A script, reminder, threshold or revert trigger for the measures.** Each read is the engineer's private pass (rows 37, 54, 56). A computation error the after read finds in the baseline may not be re-derivable once the baseline's files are deleted, an accepted cost of a read that decides nothing.
- **Measuring other repositories' sessions** (row 39).
