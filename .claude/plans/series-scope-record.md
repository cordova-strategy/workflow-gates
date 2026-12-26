# Record a multi-PR series' scope where a later session can find it

## Context

Make the scope of every unfinished PR in a multi-PR series survive a session handoff and be findable from a committed plan, so a session does not have to ask the engineer what the next PR covers.

Ask: "I woudl like to automate more of the manual steps that I do currently with my sdlc." Narrowed by session-drafted wording, "Should I start the plan for the scope-record PR now and hold the watcher-and-skill plan until the wake test finishes?" — accepted via typed answer "yes".

**Problem.** A design that splits into several PRs can define each PR's scope only in conversation. Two records are meant to carry that forward and neither is required to:

- A handoff file must name the phases that are prerequisites of the work it hands over. It need not name later PRs, and it may name any PR by label alone.
- A plan for one PR of a series need not say which series it belongs to, what the other PRs cover, or in what order they ship.

The observed failure, in generalized form: a series' per-PR scopes were set in a design consult, a handoff reduced them to labels, the first PR's committed plan described only some of the others, and after later merges the session could not say what the remaining PRs covered. The engineer had to direct it to search transcripts, committed plans and issues. A series whose plans cited a tracker issue holding the PR list showed no such loss.

**Why now.** This is one of two PRs that automate the step after a merge. The other adds a watcher that wakes the session when its PR merges and a skill that then reports what comes next. That report can only name the next PR when the series is recorded somewhere it can read.

**Outcome.** After this change, a handoff written mid-series and a plan written for one PR of a series each state the scope and order of every unfinished PR.

Series: this plan is the first of two PRs to be built, and the other is still unmerged. They share no files and may merge in either order. Issue #1763 is a reference copy of this list.

1. Series scope record (this plan). The handoff and plan-writing skills require the record described under Outcome.
2. Merge watcher and post-merge report. A background script started when a PR is opened exits when that PR merges, which wakes the session. A new skill then confirms the merge, finds the next PR of the series, recommends one next step or says the session is done, and waits. It only reads and offers no cleanup. It is planned next.

## Approach

The plan and the handoff each carry the series themselves. `/plan-it` Step 2 gains a rule that a plan for one PR of a series has a `Series:` line giving the scope and order of every PR still to merge. `/handoff` §2.5 gains the same requirement.

Either record may also cite an issue or a plan, but a link or a path never stands in for the list. So no later session has to take scope from text that others can change. Neither skill writes the series list to a tracker or asks the engineer about doing so.

The rules sit where the record is written because the observed loss had no rule to break: neither skill asked for later PRs. A missing requirement needs a requirement, not a check.

Each skill file is over its length cap, so deleting text that is stated elsewhere pays for each addition.

**M1 — `plan-it/SKILL.md` Step 2, new last paragraph.** An agent follows this text as instructions, so the plan gives its wording:

> **Series.** When one design ships in several PRs, or is split into them at any step, the Context carries a `Series:` line giving the scope and order of every PR still to merge, not just a link, path or label such as "PR 2". It says which PR this plan is for and whether others are still to merge. Update it whenever the split changes.

- "At any step" matters because Step 2 runs before the clarifying questions and the design, where most splits are decided. Only the session can add the line then, since `plan-architect` never edits above `## Approach`.
- Whether others are still to merge is stated outright because a position such as "PR 2 of 2" does not show it when PRs merge out of listed order. `/pr-description` needs that fact.

**M1, Step 5.** In the **Engineer answers.** limits, the bullet "Send every follow-on edit the answer needs to `plan-architect`" gains this ending before its period:

> , except Step 2's `Series:` line: write that yourself once it returns the new split

`/plan-review` sends the session to that paragraph to record its Step 4 answers, so the rule also reaches a session that runs `/plan-review` alone. Without the ending, the bullet sends the edit to `plan-architect`, which cannot make it.

The ending waits for `plan-architect`'s return because the revision makes the cut, so at the answer no PR has a scope yet. It names no particular answer, because `Split now` and an answer that moves an item to a later PR both change the split.

**M2 — `handoff/SKILL.md` §2.5, new first paragraph.** An agent follows this text as instructions too:

> When one design ships in several PRs, even before the first PR or between two, give the scope and order of every PR still to merge, not just a link, path or label such as "PR 2".

It names a path because the skill also says to reference files by path and not inline their contents. Without the word, an agent could cite the committed plan in place of the list.

The section already says that only phases are prerequisites, so a listed later PR is not one.

The section's closing line `If none: write "None."` becomes `If nothing above applies, write "None."`, so an agent with a series and no open phase does not write "None." beside the list or in its place.

The pre-write checklist's "§2.5 is populated" item keeps its text and gains this ending:

> ; when one design ships in several PRs, §2.5 gives the scope and order of every PR still to merge

**M3 — Deletions that pay for M1 and M2.** Each removes only text whose rule or reason is stated in the place named. Apart from the edits M1 and M2 name, no other text in either file is reworded. Use the reserve, H4, only if the staged handoff skill is still longer than its base.

- `handoff/SKILL.md`:
  - H1: the sentence starting "Recipes across this repo route through a dedicated script". It is a note to contributors, and global `CLAUDE.md` § "Working Style" states it with the same doc pointer.
  - H4, reserve: the last checklist item's reason, from the dash before "a `Read` of the handoff path consumes the file" to "`Edit` calls". The section on verifying the handoff file with Bash states it.
  - H5: the last sentence of the section on activating the bypass marker, "If the warrant check below finds a handoff is not warranted, …". The next section's closing sentence gives the same instruction with the command.
- `plan-it/SKILL.md`:
  - P1: Step 7's "A fresh session is not free: …" sentence. The `handoff/SKILL.md` section cited in the next sentence opens with it. Keep "Continue in this one by default."
  - P2: Step 7's reason that delegation satisfies the decision-made test. Keep the default of dispatching `code-writer` per phase, and the pointer to `subagent-delegation`'s section and its two carve-outs, where the reason is stated.
  - P9: Step 5's sentence starting "This literal selects the plan-section grammar". `claude/.claude/agents/plan-architect.md` § "Mode selection" states how the first line picks the mode. Keep the instruction to put the literal on the prompt's first line, which a test pins.

**M4 — Pins.** Add four rows to `_GOAL_FRAME_PHRASE_PINS`, so a later trim at the length cap cannot drop a rule silently. Each pins one unbroken phrase of the text above:

| Section | From | To |
|---|---|---|
| handoff §2.5 | "When one design ships in several PRs" | "a link, path or label" |
| handoff §2.5 | "If nothing above applies" | `write "None."` |
| plan-it Step 2 | "When one design ships in several PRs" | "a link, path or label" |
| plan-it Step 2 | "says which PR this plan is for" | "whenever the split changes" |

Each row's trailing comment gives its reason:

- The first and third hold the trigger, the requirement and the limit on links, paths and labels together.
- The second keeps a tidy from restoring §2.6's shorter closing line, which invites "None." beside a series list.
- The fourth is the fact `/pr-description` reads.

The existing `engineer_answers_limit_bullets` pin quotes the Step 5 bullet in full. Update it to the new text, and it then covers the new ending with no new row.

**M5 — `approved-plans.md`, new last paragraph.** Added after approval, under row 49. The rule bars updating a claim in a committed plan to reflect a later change, while M1 tells the session to update the `Series:` line whenever the split changes. The rule yields, because the next session and the post-merge report both take the remaining PRs from that line. An agent follows this text as instructions:

> When the engineer decides to split an approved plan's design into several PRs, or to change that split or the PRs' order, the decision asks for every edit that makes the whole plan match it. As `/plan-it` describes, `plan-architect` writes the edits from `## Approach` down. The session then writes the rest, including the `Series:` line and any PR list under it, and adds that line if the plan has none. Once `/plan-review` approves the edits, commit them so that the plan's own PR carries them. Once that PR has merged, the decision asks for no edit to the plan. Ask the engineer before splitting the design or changing the split or the order yourself, and before committing a PR order they have not decided.

- The rule's opening sentence already allows an edit the engineer asks for, so its existing text does not change. Both of its bars still apply to every edit the engineer has not asked for.
- The trigger is the engineer's decision to split the design or change the split. A wider scope for a plan that ships in one PR is not such a decision, and neither is a PR merging.
- It is an instruction and not only a permission, so a session that opened the plan without loading `/plan-it` also keeps the plan current.
- It covers the whole plan, per row 63. If only the line changed, it could say an item moved to PR 2 while Approach and Critical files still have this PR build it.
- It asks only for edits that make the plan match the decision, so rewording text the decision does not affect stays barred.
- It names both writers, because `plan-architect` never edits above `## Approach`, where the line and its list sit. It defers to `/plan-it` for the steps, so the session still appends the row for an engineer's answer where Step 5 says it does.
- The commit waits for the `/plan-review` round that global `CLAUDE.md` § "Plan Review" already asks for after a plan is modified. That round asks the engineer only about what changed since the plan's last commit, so a commit made first would hide a cut the engineer did not spell out. The ledger row that `plan-it` Step 2 requires for the engineer's decision keeps the round from asking about the decision itself again.
- The commit also waits until the engineer has decided the PRs' order, because a split decision can leave the order out and the `Split now` label always does. The rule counts a commit as a sign of approval, so an order that `plan-architect` or the session chose would look approved. An order the approved plan already gives counts as decided. The clause sets only the latest point to ask. The session does better to ask before the `/plan-review` round, because a later answer that changes the order needs another round.
- An edited plan arms `require-plan-review.sh`, which then denies edits to other files until a `/plan-review` round covers the plan or it is committed. The gate needs no change.
- It names `/plan-it` and `/plan-review` without a section citation, because the citation-resolution test does not read rule files.
- In this plan, the line is the paragraph that starts "Series:" and the two numbered items under it.

Row 57 records the engineer's answer that the decision counts as asking, and that a session asks before a change of its own. Row 63 records the answer that the decision asks for the matching edits in the whole plan.

**M6 — Move the tripwire tests to their own file.** Added after approval, under row 50. M4's pins fit `test_plan_pipeline_skills.py` within the 1,000-line limit only because two docstring paragraphs were joined, which the size check's own text forbids. The tests for plan-review's tripwire provenance move to `test_plan_review_tripwire_provenance.py`:

- These move unchanged, and no copy stays behind: `_PLAN_REVIEW_REFERENCES_MD`, `_MAPPING_TABLE_HEADING`, `_FOUNDATION_RULES_HEADING`, `_TRIPWIRE_BULLET_RE`, `_MAPPING_ROW_RE`, `_EXPECTED_TRIPWIRE_COUNT` with its comment, `_step4_tripwire_names`, `_mapping_table_names`, `_foundation_rules_section_text`, `_has_provenance_citation` and `TestStep4TripwireProvenanceParity`.
- The new file imports `_STEP4_HEADING`, `_section_between` and `_skill_file` from `_skill_md_helpers`.
- The old file loses its `_section_between` import, which nothing left there uses.
- The old file's docstring no longer lists plan-review's tripwire provenance in its first line, and its sentence about the series-record rules is a separate paragraph again.

Alternatives set aside:

- **Letting a link stand in for the list.** An issue's text can change after the engineer approves the plan, and an earlier plan's list is not updated once its PR merges. The next session would take that text as the scope. Admitting links would need rules on whose edits count and whether the target is current. Stating the list needs neither.
- **Writing the list to the tracker.** Row 25 drops it. The plan and the handoff meet the Outcome without it. It also needed separate limits on where the write goes, what it publishes and whose later edits a session trusts. Separately, the stowed comment gate denies `gh issue comment` (`claude/.claude/hooks/require-respond-pr.sh:238`).
- **One skill only.** A handoff can come before any plan, as in the observed failure, and a PR can be planned with no handoff. Each skill covers a case the other misses.
- **A check in `check-handoff.py`.** The script reads only the draft, so it cannot tell that the work is part of a series.
- **An edit to `/plan-review`.** A clause at its `Split now` text would sit in a third over-cap file and need its own deletions. The Step 5 ending reaches the same session through the paragraph `/plan-review` already cites.
- **Changing the `plan-it` sentence instead of the rule.** A committed plan's list would go stale at the first change to the split. Row 49 records the engineer's choice.
- **An exception in the rule for "when the split changes".** It names a state and not a decision, so a session could rewrite the approved list for a split it chose itself. It also only permits the edit, so a session without `/plan-it` would not know to make it.
- **Naming the series edit as the only one the decision asks for.** It would bar the cut to Approach and Critical files that `Split now` needs. One plan would then give two answers on which PR builds an item. Row 63 records the engineer's choice.
- **Moving the pin table instead of the tripwire tests.** The table shares a heading constant with `TestGoalFrameStructure`. The tripwire tests use nothing else that file defines. Row 50 records the engineer's choice.

**Assumption ledger**

Root: a PR's scope that was settled in conversation is lost when neither the handoff nor the committed plan is required to carry it.

Givens:

- An over-cap `SKILL.md` may not grow. Beyond reach: the cap comes from where the harness cuts a re-attached skill after compaction (`docs/design-decisions/skill-character-cap-for-compaction-reinjection.md`).

Rows:

1. [mechanism] M1, the `Series:` rule in plan-it Step 2 — anchors: root — Step 2 writes Context before the first design dispatch, and Context is the part of the plan the session itself edits when the split changes.
2. [mechanism] M2, the series rule in handoff §2.5 and its checklist item — anchors: root — §2.5 already holds the plan's phases, and it covers a series whose scopes exist only in conversation.
3. [mechanism] M3, the deletions — anchors: row1, row2 — without them the commit gate denies both files.
4. [mechanism] M4, the pins — anchors: row1, row2 — both files are trimmed at their cap, and an unpinned rule can be cut unnoticed.
5. [assumption] When a multi-PR series has no tracker issue, the agent asks and then opens one. [engineer-verified: "Ask, then open an issue (Recommended)"] — anchors: root — superseded by row15: asking the engineer before the agent writes — superseded by row25: opening an issue
6. [assumption] The session proposed these details, and the engineer did not state them: skipping the question once a decline is recorded, using the work's existing ticket, listing the PRs in the Context after a decline, and deferring a handoff's question to §6. [unverified] — anchors: row1, row2 — superseded by row15: skipping the question and listing the PRs in the Context after a decline, since the agent no longer asks — superseded by row16: that the engineer did not state using the work's existing ticket — superseded by row17: that the engineer did not state the deferral to §6 — superseded by row25: using the work's existing ticket for the list, and the question deferred to §6
7. [assumption] handoff §2.5 requires only prerequisite phases and mid-flight work, and plan-it Step 2 says nothing about a series. [verified: `claude-skills/skills/handoff/SKILL.md:95`, `claude-skills/skills/plan-it/SKILL.md:27-31`] — anchors: root
8. [assumption] The gate denies a staged file only when it is over the limit and longer than its base. The bases are 21,576 characters for handoff and 28,063 for plan-it. [verified: `claude/.claude/hooks/_lib.sh:3262-3323`; `wc -m` on both files] — anchors: row3
9. [assumption] The deletions other than H3 and P8 cover the additions. By hand count, handoff adds about 360 characters and removes about 440, and plan-it adds about 615 and removes about 630. [unverified: the exact in-memory count was denied by a hook, so the implementer measures it with `wc -m`] — anchors: row3 — superseded by row23: the counts, H3 as a reserve, and the reason the counts are unverified — superseded by row27: which deletions cover the additions
10. [assumption] No test, hook or doc pins the deleted text. [verified: `grep` for a fragment of each deletion across `claude-skills/`, `claude/` and `docs/` matched only the two skills and unrelated prose] — anchors: row3
11. [assumption] `check-handoff.py` prints every failure and warning with its reason, so H2 hides nothing from the writer. [verified: `claude/.claude/scripts/check-handoff.py`, `main`] — anchors: row3 — superseded by row27: H2, which the plan no longer makes
12. [assumption] The new paragraphs leave the pinned §2.5 and Step 2 phrases intact, because each is inserted between existing paragraphs. [verified: `claude-skills/skills/tests/test_handoff_and_resume_skills.py:211-228`, `claude-skills/skills/tests/test_plan_pipeline_skills.py:832-869`] — anchors: row1, row2 — superseded by row28: that M2 sits between existing paragraphs
13. [assumption] `/pr-description` needs no edit. It already writes `Part of <TICKET-ID>` when the plan says a later PR finishes the ticket, and the `Series:` line says so. [verified: `claude-skills/skills/pr-description/SKILL.md:80`] — anchors: row1 — superseded by row26: what the `Series:` line says
14. [assumption] `/plan-review`'s `Split now` answer turns one plan into a series after Step 2 has run, so M1 names it. [verified: `claude-skills/skills/plan-review/SKILL.md:96`] — anchors: row1 — superseded by row33: that Step 2's paragraph names the answer
15. [assumption] The agent records a series' list in the tracker without asking the engineer first, and reports the link. [engineer-verified: "Don't ask, write it, report link (Recommended)"] — anchors: root — superseded by row25: recording the list in the tracker and reporting the link
16. [assumption] Using the work's existing ticket for the series list, before opening a new issue, stays in this plan's scope. [engineer-verified: "Existing ticket first (Recommended)"] — anchors: root — superseded by row25: recording the list in a ticket or a new issue
17. [assumption] A handoff listing the PRs itself and deferring to its §6, without stopping before it is written, stays in this plan's scope. [engineer-verified: "Defer to section 6 (Recommended)"] — anchors: root — superseded by row25: the deferral to §6, which held only the question of opening an issue
18. [assumption] A tracker issue for this plan's own series stays in this plan's scope. [engineer-verified: "Yes, open an issue"] — anchors: root
19. [assumption] Row 15's answer governs a handoff too. Its question named any multi-PR series without an issue, and the dispatching session reports that the engineer answered it after row 17's question. So a handoff records the list instead of asking, still never stops before it is written, and uses its §6 only for a write that failed or was denied. [unverified: the engineer's answer does not name handoffs] — anchors: row2, row15, row17 — superseded by row25: a handoff's tracker write and its use of §6 for a failed one
20. [assumption] The session proposed these limits on the unasked write, and the engineer did not state them: a comment rather than an edit to the ticket, only the project's own tracker, never a fork's upstream, only what the tracker's readers may see, and the list in the plan or handoff when no write is possible. [unverified] — anchors: row1, row15 — superseded by row25: every limit, since the skills write nothing to a tracker
21. [assumption] The redaction hook does not cover this write for most stow users. It scans `gh issue create`, `comment` and `edit` content only in a repository that has opted in, and it does not catch internal tool names or structural fingerprints. M1 therefore states the limit in words. [verified: `claude/.claude/hooks/deny-private-project-refs.sh:26-50`] — anchors: row1, row20 — superseded by row25: the tracker write and the limit M1 stated on it
22. [assumption] The handoff rule that sends GitHub comments to §3.5 governs steps handed to the resumed session, not a write made while drafting, so M2 does not contradict it. [verified: `claude-skills/skills/handoff/SKILL.md:113-126`] — anchors: row2 — superseded by row25: a tracker write made while drafting a handoff
23. [assumption] The deletions other than the reserves H4 and P8 cover the additions. Handoff gains 615 characters and loses 639, counting H3 as a net 40. Plan-it gains 814 and loses 881. Each figure counts a replaced passage's new text as a gain and its old text as a loss. [verified: `wc -m` on each removed fragment, on M1, M2 and the checklist item as worded here, and on drafts of the H2, H3 and P3 replacements, whose final wording the implementer picks and measures in the edited files] — anchors: row3 — superseded by row27: every figure, the reserves, and which deletions are made
24. [assumption] No test, hook or doc pins the text that H4 and P9 delete. `claude-skills/skills/brief/SKILL.md:139` carries its own copy of H4's reason. `claude-skills/skills/tests/test_plan_pipeline_skills.py:158` pins only the words P9 keeps. [verified: `grep` for a fragment of each across `claude-skills/`, `claude/` and `docs/`] — anchors: row3
25. [assumption] The skills make no tracker write. The plan and the handoff carry the list, and cite a tracker issue only when one already holds it. The engineer answered the question "Should I drop the tracker write and revise the scope-record plan to the plan-and-handoff version?" [engineer-verified: "I think so"] — anchors: root
26. [assumption] `/pr-description` needs no edit. It writes `Part of <TICKET-ID>` when the plan says a later PR will finish the ticket. M1's line says which PR this is, such as "PR 1 of 3", so the plan shows that later PRs remain even when it cites an issue for the list. [verified: `claude-skills/skills/pr-description/SKILL.md:80`] — anchors: row1 — superseded by row34: what the line says, and citing an issue for the list
27. [assumption] H1, H4, H5, P1, P2 and P9 cover the additions with no reserve. Handoff gains 343 characters and loses 388. Plan-it gains 414 and loses 445. H2, H3, P3 to P6 and P8 are not made. [verified: `wc -m` on M1, M2 and the checklist ending as worded here, and on each removed fragment as extracted from its file] — anchors: row3 — superseded by row35: every figure, and which deletions cover the additions
28. [assumption] M2 as the first paragraph of §2.5 leaves that section's pinned phrases intact, and no test checks what follows its heading. [verified: `claude-skills/skills/tests/test_handoff_and_resume_skills.py:211-239`, `claude-skills/skills/tests/test_plan_pipeline_skills.py:732-844`] — anchors: row2
29. [assumption] No test, hook or doc pins the sentence H5 deletes, and `claude-skills/skills/handoff/SKILL.md:28` gives the same instruction. [verified: `grep` for two fragments of it across `claude-skills/`, `claude/`, `docs/`, `plugins/` and `evals/` matched only the handoff skill] — anchors: row3
30. [assumption] M2 must not cite plan-it Step 2. One test guards §1.5's citation of the goal-change rule by checking that the handoff skill cites that section anywhere, so a second citation would keep it green after §1.5 lost its own. [verified: `claude-skills/skills/tests/test_plan_pipeline_skills.py:780-795`, `claude-skills/skills/handoff/SKILL.md:87`] — anchors: row2
31. [mechanism] The Step 5 ending that has the session add the `Series:` line after `Split now` — anchors: row1 — the bullet as it stands sends that edit to `plan-architect`, which never edits Context. — superseded by row41: that the write follows the answer, and that only `Split now` triggers it
32. [mechanism] The withheld wording in M1 — anchors: row1 — without it, M1 makes a committed plan publish a later PR's scope before that PR ships. — superseded by row45: the withheld wording, which M1 no longer has
33. [assumption] `/plan-review` run alone can turn one plan into a series. It cites plan-it Step 5's **Engineer answers.** paragraph for recording Step 4 answers, and Step 2 only for the goal-change rule. So Step 5 names `Split now`. [verified: `claude-skills/skills/plan-review/SKILL.md:96-98`, `claude-skills/skills/plan-it/SKILL.md:107-110`] — anchors: row1, row31 — superseded by row41: that Step 5 names `Split now`
34. [assumption] `/pr-description` needs no edit. It writes `Part of <TICKET-ID>` when the plan says a later PR will finish the ticket, and M1's line says whether other PRs are still to merge. If two plans of a series are written while both PRs are unmerged, both say so, and the ticket stays open until someone closes it instead of closing early. [verified: `claude-skills/skills/pr-description/SKILL.md:80`] — anchors: row1
35. [assumption] H1, H5, P1, P2, P9, P10 and P11 cover the additions, with H4 and P7 in reserve. Handoff gains 290 characters and loses 297, ending at 21,569. Plan-it gains 579 and loses 606, ending at 28,036. H2, H3, P3 to P6 and P8 are not made. [verified: `wc -m` on each addition as worded here, and on each file with its deletions applied by `sed` and nothing written] — anchors: row3 — superseded by row42: every figure, and P7 as a reserve — superseded by row46: P10 and P11 as deletions
36. [assumption] No test, hook or doc pins the text P10 and P11 delete, or handoff §2.5's `If none: write "None."` line. [verified: `grep` for a fragment of each across `claude-skills/`, `claude/`, `docs/`, `plugins/` and `evals/`] — anchors: row2, row3 — superseded by row46: P10 and P11, which the plan no longer makes
37. [assumption] One test pins the Step 5 bullet that M1 extends, quoting it in full, so that pin changes in the same commit. [verified: `claude-skills/skills/tests/test_plan_pipeline_skills.py:297-302`] — anchors: row4, row31
38. [assumption] A handoff file is not published by this repository, so M2 can require a scope that a plan withholds. [verified: `.gitignore:195`, `claude-skills/skills/handoff/SKILL.md:6-7`] — anchors: row2, row32 — superseded by row45: that a plan withholds a scope
39. [mechanism] M1's limit covers the whole plan and its PR body, not only the `Series:` line — anchors: row1, row32 — a limit on the line alone leaves two published places open: the sections `plan-architect` writes, and the PR body. — superseded by row45: the limit, which M1 no longer has
40. [assumption] `/pr-description` needs no edit for a withheld scope. It names what a later PR covers as the caller, the engineer or the plan states it, and the plan's words for that PR say the scope is not public. [verified: `claude-skills/skills/pr-description/SKILL.md:80` for the text that skill follows; no test shows an agent obeying the plan's words] — anchors: row34, row39 — superseded by row45: the withheld scope, and the plan's words for it
41. [assumption] A Step 4 answer that changes the split sets no PR's scope by itself. The cut comes back from the revision re-dispatch that `/plan-review` sends afterwards, so the Step 5 ending waits for that return and names no particular answer. [verified: `claude-skills/skills/plan-review/SKILL.md:96`, `claude-skills/skills/plan-review/SKILL.md:304`] — anchors: row31, row33
42. [assumption] H1, H5, P1, P2, P7, P9, P10 and P11 cover the additions, with H4 in reserve. Handoff gains 294 characters and loses 297, ending at 21,573. Plan-it gains 625 and loses 635, ending at 28,053. H2, H3, P3 to P6 and P8 are not made. [verified: `wc -m` on each addition as worded here, and on each file with its deletions applied by `sed` and nothing written] — anchors: row3 — superseded by row46: every figure, and P7, P10 and P11 as deletions
43. [assumption] No test, hook or doc pins the text P7 deletes. [verified: `grep` for it across `claude-skills/`, `claude/`, `docs/`, `plugins/` and `evals/` matched only the plan-it skill] — anchors: row3 — superseded by row46: P7, which the plan no longer makes
44. [assumption] The handoff skill tells the agent to reference files by path and not inline their contents, so M2 has to rule out a path as well as a link and a label. [verified: `claude-skills/skills/handoff/SKILL.md:159`] — anchors: row2
45. [assumption] The clause about another PR whose scope must stay private leaves this plan. [engineer-verified: "Drop the clause (Recommended)"] — anchors: root
46. [assumption] H1 and H5 cover the handoff additions, with H4 in reserve, and P1, P2 and P9 cover the plan-it additions. Handoff gains 294 characters and loses 297, ending at 21,573. Plan-it gains 419 and loses 445, ending at 28,037. H2, H3, P3 to P8, P10 and P11 are not made. [verified: a read-only script counted the characters of each addition as worded here and of each removed fragment as extracted from its file] — anchors: row3
47. [assumption] The narrative in Context's **Problem.** part stays, and so do the lines that rest on it. [engineer-verified: "None of that prose is identifying information. Keep the narrative!!"] — anchors: root
48. [assumption] The tracker write that row 25 rules out is the write of the series list, which is what its question named. `/plan-it` Step 7 still routes the narrative of a plan that names no repository file to the project's tracker or documentation tool, and this change leaves that alone. [verified: `claude-skills/skills/plan-it/SKILL.md:174-179`] — anchors: row25
49. [assumption] `claude/.claude/rules/approved-plans.md` joins this plan's Critical files. [engineer-verified: "Exempt it in the rule (Recommended)"] — anchors: root
50. [assumption] `claude-skills/skills/tests/test_plan_review_tripwire_provenance.py` joins this plan's Critical files. [engineer-verified: "Tripwire tests (Recommended)"] — anchors: root
51. [mechanism] M5, the paragraph in the approved-plans rule — anchors: row1, row49 — without it, M1 says to update a committed plan's `Series:` line and the rule says not to.
52. [mechanism] M6, the move of the tripwire tests — anchors: row4, row50 — without it, M4's pins keep the file within the size limit only through the joined docstring.
53. [assumption] The session and the architect proposed two points of M5, and the engineer did not state them. One is that only the engineer's decision to change the split triggers the edit. The other is that the rule tells a session to make the edit instead of only allowing it. [unverified] — anchors: row49, row51 — superseded by row57: that the engineer did not state either point
54. [assumption] M5 needs no change to the rule's existing text or to its CHANGELOG entry, because both already allow an edit the engineer asks for. The `/plan-review` skip that cites the rule rests on the bar on rewording, which M5 leaves alone. [verified: `claude/.claude/rules/approved-plans.md:8-13`, `CHANGELOG.md:23`, `claude-skills/skills/plan-review/ROUTING.md:37`] — anchors: row51
55. [assumption] No test pins the rule's body. The tests that name the rule check its `paths` list and the citation in `ROUTING.md`, so Verification reads M5 against cases instead. [verified: `claude-skills/skills/tests/test_rules_frontmatter.py:136`, `claude-skills/skills/tests/test_rules_frontmatter.py:441-469`] — anchors: row51
56. [assumption] The moved tests need only `re` and the three shared names M6 lists, and nothing left in the old file uses a moved name. [verified: `git grep` for each name in `claude-skills/skills/tests/test_plan_pipeline_skills.py`, and a read of its lines 40-51 and 479-585] — anchors: row52
57. [assumption] The engineer's decision to change which PRs a design ships in counts as asking the session to update the approved plan's series list. A change the session wants to make itself still needs the engineer's answer first. [engineer-verified: "Yes, count it (Recommended)"] — anchors: root
58. [assumption] The architect proposed these points of M5, and the engineer did not state them: a change of order, or of which PR an item ships in, counts as a change to the split; the session adds a missing line; the update is committed so that the plan's PR carries it; and a merged plan gets no edit. The first follows from row 49, because the line it exempts gives both scope and order. The others lift no bar: the rule does not bar adding a line, and the last two only say how the update lands and limit it. [unverified] — anchors: row49, row51, row57
59. [assumption] `Split now` and a declined item each record the engineer asking for a cut, so the rule's opening sentence allows the follow-on edits that `plan-it` Step 5 sends to `plan-architect`. [verified: `claude-skills/skills/plan-review/SKILL.md:96`, `claude-skills/skills/plan-it/SKILL.md:109-111`, `claude/.claude/rules/approved-plans.md:8`] — anchors: row51 — superseded by row63: the rule's opening sentence as the ground for those edits
60. [assumption] An edit to a committed plan arms `require-plan-review.sh`, and committing the plan disarms it. The hook does not gate the commit itself. A `/plan-review` round leaves a changed deliverable off its list when an engineer-verified row covers it, and `plan-it` Step 2 has the engineer's decision recorded as such a row. [verified: `claude/.claude/hooks/require-plan-review.sh:93-96`, `claude/.claude/hooks/require-plan-review.sh:229-235`, `claude-skills/skills/plan-review/SKILL.md:96`, `claude-skills/skills/plan-it/SKILL.md:31`] — anchors: row51
61. [assumption] The citation-resolution test reads only `SKILL.md` files and their auxiliary siblings, and rule files are checked only for a citation's shape. [verified: `claude-skills/skills/tests/test_skill_citation_grammar.py:90`, `claude-skills/skills/tests/test_skill_citation_grammar.py:153-156`] — anchors: row51
62. [assumption] `_move_fidelity.py nodes` reports `node-duplicate` when a listed name is defined in two `--after` files. It does not compare a comment that sits above a constant, so Verification also reads the `git diff`. [verified: `claude/.claude/scripts/tests/_move_fidelity.py:142-176`, `claude/.claude/scripts/tests/_move_fidelity.py:264-303`] — anchors: row52
63. [assumption] When the engineer changes how an approved plan's design is split into PRs, that decision also asks for the matching edits in the rest of the plan (Approach, Critical files, Verification, the `Projected diff:` line), not only in the `Series:` line and its PR list. [engineer-verified: "The whole plan (Recommended)"] — anchors: root
64. [assumption] The architect proposed these points of M5, and the engineer did not state them: a change to only the PRs' order also asks for the matching edits; those edits include any Context sentence that says which PR builds an item; and a split decided outside a review round has the same two writers as one decided in it. The first follows from row 58, which counts a change of order as a change to the split. [unverified] — anchors: row51, row58, row63
65. [assumption] The writers M5 names are the ones the plan workflow already sets. `plan-architect` never edits above `## Approach`. Step 5 sends an answer's follow-on edits to it, and has the session append the answer's row and write the `Series:` line. [verified: `claude/.claude/agents/plan-architect.md:112`, `claude-skills/skills/plan-it/SKILL.md:109-111`] — anchors: row51
66. [assumption] The engineer did not state that M5's commit waits for a `/plan-review` round, but the loaded texts already set that order. Global `CLAUDE.md` asks for a round after a plan is modified, and `plan-it` Step 7 commits the reviewed plan. The round lists only what changed since the plan's last commit, and the rule counts a commit as a sign of approval. [verified: `claude/.claude/CLAUDE.md:128`, `claude-skills/skills/plan-it/SKILL.md:171-172`, `claude-skills/skills/plan-review/SKILL.md:96`, `claude/.claude/rules/approved-plans.md:13`] — anchors: row51, row60
67. [assumption] The architect proposed that the session asks for a PR order the engineer has not decided before it commits one, and the engineer did not state it. Row 57's answer covers a change the session wants to make itself. This applies the same limit to an order that the engineer's own split decision leaves out. It lifts neither of the rule's bars, and only adds a question before a commit. [unverified] — anchors: row51, row57

## Critical files

One `code-writer` dispatch covers all four files, because the pins quote the skill text.

- `claude-skills/skills/plan-it/SKILL.md` — M1 in Steps 2 and 5, P1, P2 and P9.
- `claude-skills/skills/handoff/SKILL.md` — M2, H1 and H5, with H4 in reserve. Leave the §2.5 heading and the mid-flight sentence unchanged, because tests pin both.
- `claude-skills/skills/tests/test_plan_pipeline_skills.py` — M4. Reuse `_GOAL_FRAME_PHRASE_PINS`, `_HANDOFF_SECTION_2_5_HEADING` and `_PLAN_IT_STEP2_HEADING`, and update `engineer_answers_limit_bullets`. No new test function is needed.
- `CHANGELOG.md` — one entry under Unreleased, Changed. It must say:
  - what each skill now records for a series, and that a link to an issue or a plan does not replace it;
  - that neither skill writes the series list to a tracker;
  - that pulling the change rewrites no existing plan or handoff, and that when the engineer changes the split of an approved plan whose PR is unmerged, the rule still asks for that plan to be updated to match, with a `Series:` line added if it has none;
  - that the change is live on `git pull`;
  - that the approved-plans rule now asks for matching edits to the whole plan when the engineer changes the split, that a session asks before changing the split itself or committing a PR order the engineer has not decided, that the rule has the session commit the edits once `/plan-review` approves them, and that the rule still bars every other update it barred before.
- `claude/.claude/rules/approved-plans.md` — M5. Its existing text stays as it is.
- `claude-skills/skills/tests/test_plan_review_tripwire_provenance.py` — M6. A new file that holds only the tests moved out of `test_plan_pipeline_skills.py`, with their imports.

M5 and M6 go to one further `code-writer` dispatch after the four files above are done. It makes the edits to the two added files, M6's edits to `test_plan_pipeline_skills.py`, and the CHANGELOG items on existing plans and on the rule. These add about 270 changed lines to the 73 the branch already changes outside this plan, because each moved line counts once as removed and once as added.

Projected diff: about 340 changed lines.

## Verification

- `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py` passes. It runs the edited pin file. CI's `tests` check covers any path it prints as left to CI, which may include both skill files.
- `scripts/venv-run.sh ruff check claude/.claude/ claude-skills/ plugins/ evals/` passes.
- `wc -m` reports at most 28,063 for `plan-it/SKILL.md` and at most 21,576 for `handoff/SKILL.md`.
- Each new pin, and the updated Step 5 pin, fails when its phrase is removed from the skill, checked once per pin and then restored.
- `/skill-review` passes on both skill files. It confirms that each deletion leaves its rule stated where M3 says.
- No text this change adds tells the agent to write to a tracker or to ask the engineer about one.
- Read both skills against these cases:
  - Work that is one PR for one design, with or without a handoff: the plan has no `Series:` line, and §2.5 gains nothing.
  - A series, with or without an issue that gives the list: the `Series:` line gives the scope and order of each PR still to merge, and says which PR the plan is for.
  - An issue the line cites is edited by someone else after the engineer approves the plan: the line still gives the approved scopes.
  - A split first decided by a clarifying answer or by the design: the session adds the line then.
  - `Split now`, or an answer that moves an item to a later PR, given in `/plan-review`, run from `/plan-it` or alone: the Step 5 paragraph that `/plan-review` cites has the session write or update the line itself, after `plan-architect` returns the new split.
  - A split that changes after the line is written: the session updates the line.
  - One ticket for the whole series, with PRs merging in any order: a plan written while another PR is still to merge gives `/pr-description` what it needs to write `Part of`. A plan written after every other PR merged gives it what it needs to write `Fixes`. When no plan was written that late, the ticket stays open, as row 34 accepts.
  - A handoff written before the first PR, or between two PRs: §2.5 gives the list itself. That holds when a committed plan or an issue also gives it, gives only some PRs or labels, or predates a change to the split.
  - The same handoff with no incomplete phase and nothing mid-flight: §2.5 gives the list and does not say "None."
- `scripts/venv-run.sh pytest claude-skills/skills/tests/test_plan_review_tripwire_provenance.py claude-skills/skills/tests/test_plan_pipeline_skills.py --collect-only -q -n 0` lists the three `TestStep4TripwireProvenanceParity` tests under the new file and none under the old one.
- `scripts/venv-run.sh python3 claude/.claude/scripts/tests/_move_fidelity.py nodes --before <old copy> --after <new file> --after <old file> --moved <names> --verbatim <names>` exits 0. `<old copy>` is a scratch copy of `test_plan_pipeline_skills.py` from the commit before the move, and `<names>` is every name M6 lists.
- `git grep -w` for each name M6 lists finds nothing in `test_plan_pipeline_skills.py`, whether or not the new file defines that name.
- In `git diff HEAD` for `test_plan_pipeline_skills.py`, every removed line other than the import and docstring lines appears unchanged in the new file. The comment above `_EXPECTED_TRIPWIRE_COUNT` is among them.
- `wc -l` reports at most 1,000 for `test_plan_pipeline_skills.py`. Its docstring keeps the series-record sentence in its own paragraph and does not mention tripwire provenance.
- Read `approved-plans.md` together with `plan-it/SKILL.md` Steps 2 and 5 against these cases, each starting from a committed plan whose PR is unmerged unless it says otherwise:
  - The engineer moves an item to a later PR, with no review round running: `plan-architect` cuts Approach, Critical files, Verification and the `Projected diff:` line to match. The session then updates the `Series:` line and the PR list under it, and commits the edits once `/plan-review` approves them, so that the plan's PR carries them. A reader gets one answer about which PR builds each item. The rule alone is enough to say that the whole plan changes and who writes each part.
  - The engineer swaps the order of two remaining PRs: the `Series:` line and its list change, and so does any other sentence that states the order. The ledger gains the row that records the decision. Nothing else changes.
  - The engineer splits a plan that covered one PR and has no `Series:` line: `plan-architect` cuts its sections to this PR's part, and the session adds the line. Both are committed the same way. When the decision does not give the PRs' order, the session asks the engineer for it before that commit. The rule alone is enough to say that the missing line is added and that the order is asked for.
  - The engineer adds a file or a deliverable to a plan that ships in one PR and does not split it: the plan gains no `Series:` line.
  - The engineer answers `Split now`, or declines an item so that a later PR takes it, in a `/plan-review` round: the session appends the answer's row, and the edits and their writers are then the same as when an item moves outside a round. After `Split now`, the session asks for the PRs' order, which that label does not give, the next round asks the engineer about each item `plan-architect` moved, and only then is the plan committed. This case fails if the commit comes before either question.
  - A split decision leaves some text of the plan accurate: rewording that text stays barred.
  - The session wants to split the plan, move an item to a later PR or reorder the PRs, and the engineer has not decided it: the rule tells the session to ask first. Until the engineer answers, no part of the plan changes to reflect the idea, and the plan gains no `Series:` line.
  - Another PR of the series merges and nothing else changes: the line stays as written.
  - The engineer changes the split after the plan's own PR has merged: the merged plan stays as written. This case fails if the sentence about a merged PR is missing from the rule.

## Out of scope

- **The merge watcher and post-merge report.** It is the other PR of this series, described in Context. Its plan must take three things from this one:
  - The report takes each PR's scope and order from the `Series:` line of the merged PR's committed plan.
  - It never takes scope or order from a tracker issue, because other people can change one. It passes on a link the line cites without looking it up.
  - When that line is missing, it says that no series is recorded. It does not conclude that no PR remains, because a plan written before this change and a series recorded only in a handoff both lack the line.
- **Enforcing the record.** No hook or reviewer checks that a series plan or handoff carries it. Revisit if a plan or handoff written after this change omits it. Nothing checks that an update M5 asks for is pushed before the plan's PR merges, so a merge that comes first leaves the old split in the merged plan.
- **A session that writes neither record.** A series scoped only in conversation is still lost when the session ends with no plan and no handoff. A rule in either skill cannot reach that session.
- **A later PR started before the plan merges, with no handoff.** A session on the default branch does not have the plan in its tree until the plan's PR merges. The list is still committed on that PR's branch. The observed loss came after merges, which this change covers.
- **`Split now` at the commit-size prompt.** `require-diff-size-prompt.sh` offers the same answer at commit time, and its message does not name the `Series:` line. A session that ran `/plan-it` has the rule, and a new plan or handoff for the part that moves falls under M1 or M2. Changing a gate's message for the remaining case is not worth it until a series is lost there. A new plan or handoff does not correct the `Series:` line already committed. M5 has a session that opened the committed plan bring it in line with the split after `Split now`. In a session that never opened it, the plan can stay stale, and the same cost judgment applies.
- **A second unmerged plan of the same series.** A plan committed on another branch is not in the session's tree, so M5 reaches only the plan the session has. The other plan's list can stay stale until a session on that branch learns of the change. Revisit if a wrong PR is started because of it.
- **A later PR's scope that must stay private.** M1 and M2 make no exception for it, so the plan and the handoff state it like any other scope. Only a project's own publication rules limit what a plan or a PR body may say. In a public repository with no such rule, the committed plan publishes the scope, and `/pr-description` may repeat it in the PR body. An unshipped security fix is the case most exposed. A rule here would have to cover every place a session publishes text, which is that project's policy and not part of recording a series.
- **Existing plans and handoffs.** They are records, and this change rewrites none of them. After it, M5 has an approved plan whose PR is unmerged updated to match, with a `Series:` line added if it has none, and only when the engineer changes its split.
- **`/brief`.** It hands over one settled piece of work that the current session will not do, not a series in progress.
- **Compaction summaries.** The Outcome covers handoffs and plans. `steer-compaction-summary.sh` reuses some handoff headings but not §2.5, so a compacted session relies on the plan's `Series:` line. Before the first plan or handoff exists, compaction can still drop the scopes. Revisit if that loss is seen.
