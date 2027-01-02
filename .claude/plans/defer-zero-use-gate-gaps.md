# Defer gate gaps that have no counted use

## Context

Let a review defer a gap in a gate without asking the engineer when the gap's command shape has no counted use and the gate guards only against honest mistakes.

Ask: "/memory-store-audit" (carried from a handoff) "Yes, that's the goal" (carried from a handoff)

Today the code-review layer for this repository says such a gap is never deferred: the review fixes it or asks (`.claude/skills/code-review-claude-config/SKILL.md` § "Finding disposition addition"). The rule to count real usage before guarding a shape is held only in agent memory, so the engineer has had to repeat it. This PR gives that rule its durable home, after which the memory file can be retired.

This is the second of two PRs. The first (#1878) is merged, and no other PR is still to merge.

Series:

1. `defer-zero-use-gate-gaps`: defer a gate gap with no counted use, on a gate whose tier line does not list `untrusted-input`, without asking

## Approach

A `/code-review` may defer a gate gap without asking when agents have never used the form of the command that the gate misses. This applies on any gate whose tier line does not list `untrusted-input`. The rule is one new bullet in the code-review layer, the only place that bars such a deferral (row 20).

Two instruction files change. Agents follow both as instructions, so the wording is given here.

1. **The deferral.** In `.claude/skills/code-review-claude-config/SKILL.md` § "Finding disposition addition", a new bullet goes between "Regression" and "Any other gap a cooperative agent can hit" (anchors: row1, row4, row14, row19, row20, row21, row22, row27, row34, row36):

   > - **Any other miss with no counted use:** a missed form of a Bash command that no agent has used, other than one the hook errors or times out on. A form the change activates, such as by telling agents to use it, counts as used. This bullet applies only when every hook the miss affects is a gate with a tier line that omits `untrusted-input`, and none of their headers claims to deny the form, at the merge-base or now. It is not an enforcement-invariant finding. DEFER it under criterion 5, as a failure that does not fire at current scale, and record it nowhere in the repo. When any of this is unclear, use the next bullet.
   >   - Count the gated operation written in the missed form, with any paths, values and other flags, as `plugins/claude-hook-review/skills/claude-hook-review/SKILL.md` § "9. Review checklist" says.
   >   - The rationale names the form counted and says it has no counted use.

   A finding that fails any condition falls to the "Any other gap" bullet, which never defers. The bullet before it settles a regression.

2. **The count in the ask.** The "Any other gap a cooperative agent can hit" bullet gains two sentences after "permanent existing debt." (anchors: row1, row14):

   > Count the form's use the same way and give the count in the ask. Keep the count out of the repo and the PR.

3. **Where to count.** In `claude-hook-review` § "9. Review checklist", the text below goes after the sentence that says where transcripts are. The file has 447 characters left under its 19,000-character limit, and this adds 422 (anchors: row8, row13, row26, row28, row30, row32, row33):

   > Count `Shell` calls the same way in `~/.cursor/projects/<project>/agent-transcripts/` and `~/.grok/agent-host-daemon/projects/<project>/agent-transcripts/`, where they exist. A worktree's sessions sit in a `<project>` folder of their own, which outlives the worktree, so search those folders too. List folder names and open only this repository's, old checkout paths included. Match the decoded command, not the raw line.

**Known risk.** A zero count misses a form used later, on another machine, in another repository, under another Claude Code account, or only in archived transcripts. Nothing proves that the search worked, so a folder the agent misses also reads as no use (row 32). Each miss leaves the gate as it is today. On an `irreversible` gate, the first use that gets through cannot be undone (row 35).

Listing the folders also shows the agent other projects' folder names. This plan accepts that, because filtering by name would miss a checkout that was renamed. The agent opens only this repository's folders, and root `CLAUDE.md` bars the other names from anything published.

`docs/hooks.md` does not change, its "Existing debt" paragraph included. A deferred gap is not debt. It stays a live finding, and a later review that raises it counts again (row 21).

With these edits, each part of the rule held in agent memory has a repository home:

- Count before guarding a shape: the counting item, and the code-review layer's two bullets.
- With no use, add no guard, issue or record: the new bullet.
- Put the count in the question: the "Any other gap" bullet.
- Keep the counts out of public text: the "Any other gap" bullet, which applies root `CLAUDE.md`'s rule on publishing a measurement. A DEFER row gives no number.

Alternatives set aside:

- **A waiver in the tier definition in `docs/hooks.md`.** An earlier draft did this, and row 19 says why it was dropped.
- **The same bullet in the plan-review layer.** Nothing there bars a review from leaving such a gap open (row 20).
- **Narrowing the "Any other gap" bullet to shapes an agent "does emit".** A gap with no counted use on an `untrusted-input` gate would then fall to the base rules, which can defer it.
- **Calling a shape with no counted use one a cooperative agent "would never emit".** The "Existing debt" paragraph exempts such shapes from the engineer's answer, so an agent could record the gap as permanent debt alone.
- **Changing the "Existing debt" paragraph to admit these gaps.** The gap would stay accepted after agents started using the shape.
- **Limiting the rule to gates tiered `cooperative` alone.** The engineer chose the wider scope (row 14).
- **Naming the Cursor and Grok Build folders in the code-review layer, or only linking `docs/cursor-adapter.md`.** A hook review uses the counting item without that layer, and the plugin also runs in repositories that lack that doc.

### Assumption ledger

Root problem: a review of this repository must fix, or ask the engineer about, every gate gap a cooperative agent could hit, even one whose command shape agents have never used.

Givens:

- A count sees only the transcripts on the reviewing machine, and only the active account's for Claude Code. Each harness and the user's own settings decide how long those are kept.

1. The code-review layer says "never DEFER it" for any gap a cooperative agent can hit, and has no exception for a shape with no use. [verified: `.claude/skills/code-review-claude-config/SKILL.md:64`] anchors: root
2. In an earlier session the engineer answered "Yes" to a question the session wrote, which included: "may reviews defer a gap without asking you when its counted use is zero and its gate only guards against honest mistakes?" Carried from a handoff. Row 27 of the merged plan `.claude/plans/rehome-memory-rules.md` records the same decision. [unverified] anchors: root
3. `docs/hooks.md` § "Threat-model tiers" decides what kind of finding a gate gap is. Both review layers and the hook rule file send the reader there. [verified: `.claude/skills/code-review-claude-config/SKILL.md:60`; `.claude/skills/plan-review-claude-config/SKILL.md:18`; `.claude/rules/hook-conventions.md:22`] anchors: root
4. A waived finding already gets the treatment row 2 asks for, with these limits. [verified: `.claude/skills/code-review-claude-config/SKILL.md:62`; `.claude/skills/plan-review-claude-config/SKILL.md:20`; `docs/hooks.md:22`, `:28`, `:53`] anchors: row2, row3 — superseded by row19: the waived-finding route as the one this rule takes
   - `/code-review` defers it under criterion 3 with no ask, and nothing records it in the repository.
   - It does not block a `/plan-review` verdict.
   - A regression is never waived.
   - When it is unclear whether a finding is waived, it is not. That covers a shape that cannot be counted, such as staged content.
   - A shared helper's gap is waived only when every caller is a gate that waives it.
5. A gap found after the tier headers were added becomes existing debt only on the engineer's answer, unless it needs a shape a cooperative agent "would never emit". The new sentences do not use those words, so a gap with no counted use stays outside that exception. [verified: `docs/hooks.md:20`] anchors: row4 — superseded by row18: that the new sentences do not use those words
6. Every gate whose tier is not `cooperative` alone is also `irreversible`, so one miss there cannot be undone. A zero count shows what agents have done so far, not what they will do. [verified: `docs/hooks.md:69`, `:15`] anchors: row4 — superseded by row15: a miss that cannot be undone as a reason to limit the waiver — superseded by row16: that every other gate is `irreversible`
7. Limiting the waiver to `cooperative` alone is this plan's reading of "only guards against honest mistakes", not the engineer's words. On the other gates a review still fixes the gap or asks, as today, and now gives the count. [unverified] anchors: row2, row6 — superseded by row14: limiting the waiver to `cooperative` alone, and fixing or asking on a gate that does not list `untrusted-input`
8. The counting item gives one `<project>` path and does not mention worktrees. The harness names that folder after the directory a session started in, and a removed worktree's folder stays. [verified: `plugins/claude-hook-review/skills/claude-hook-review/SKILL.md:162`; `docs/transcript-analysis.md` § "Scoping to this repo: `--this-repo`"] anchors: root
9. The plan-review layer needs no edit, because its "Waived" bullet picks up the new waiver through row 3. `.claude/rules/hook-conventions.md` needs none either: it tells a reviewer to report a gap when unsure it is waived, and the session that decides the finding does the count. [verified: `.claude/skills/plan-review-claude-config/SKILL.md:18-20`; `.claude/rules/hook-conventions.md:16`] anchors: row3 — superseded by row19: that the rule file leaves the count to the session — superseded by row20: why the plan-review layer needs no edit
10. Of the two open PRs near this text, #1765 edits none of this plan's files and #1860 shares only `CHANGELOG.md`. The DEFER criteria they touch do not change here. [verified: `gh pr diff 1765`; `gh pr diff 1860`] anchors: root
11. A plugin content change needs a version bump, and a clarification is a patch. The last two rule edits to this plugin each got a changelog entry. [verified: `plugins/plugin-semver/skills/plugin-semver/SKILL.md:38`; `CHANGELOG.md:91`, `:226`] anchors: row8
12. The plan's goal is still the one the `Ask:` line carries. [engineer-verified: "Yes, still the goal"] anchors: root
13. The `claude-hook-review` worktree-folder sentence, with its patch bump and changelog note, stays in this plan's scope. [engineer-verified: "Keep it (Recommended)"] anchors: root
14. A gap with no counted use may be dropped without asking on every gate whose tier line does not list `untrusted-input`. [engineer-verified: "All but untrusted-input (Recommended)"] anchors: root
15. In the tier rules, intent decides which shapes a gate must catch, and reversibility decides only between denying and allowing. The `irreversible` tier does not suspend the existing cooperative waiver. [verified: `docs/hooks.md:15`, `:16`] anchors: row14 — superseded by row19: these tier rules as a reason for the rule's scope, which rests on row 14 alone
16. 41 hook and adapter files carry a tier line. 27 do not list `untrusted-input`: 20 `cooperative` and 7 `cooperative, irreversible`. 14 list it, and two of those, both in the Cursor adapter, are not `irreversible`. `docs/hooks.md:69` counts 36, because its table leaves out the four Cursor adapter gates and `bootstrap-project-plugins.sh`. [verified: a search for `# tier-threat-model:` in the `.sh` files under `claude/` and `plugins/`] anchors: row14
17. The count covers the Bash calls in this repository's retained transcripts on one account, and these gates run in every stow consumer's repositories. A shape first used later, or used only in another repository, is therefore waived until a count here finds it. On the 7 `cooperative, irreversible` gates, such a use can publish private content or destroy uncommitted work. [verified: `plugins/claude-hook-review/skills/claude-hook-review/SKILL.md:162`; `.claude/rules/plan-files.md` § "Plans in this repo affect all stow users"; `docs/hooks.md:15`] anchors: row14 — superseded by row25: which uses the count misses, and that such a gap is waived
18. The combined sentence gives "would never emit" and "no counted use" as two separate grounds. The "Existing debt" exception names only the first, so it does not reach a gap waived on its count alone. [verified: `docs/hooks.md:20`] anchors: row4 — superseded by row19: the combined sentence
19. Dropped form of the deferral (plan-review round 1): a sentence in the `cooperative` bullet of `docs/hooks.md` that made a gap with no counted use "not a defect". It broke three rules. [verified: `.claude/rules/hook-conventions.md:16`; `docs/hooks.md:13`, `:57`] anchors: row14
    - The hook rule file tells a reviewer not to report a waived gap. A reviewer that counted zero would have dropped the finding before the session saw it.
    - The sentence covered any review finding, so it reached a defect in how a hook handles a command, not only a missed denial.
    - The same section keeps a missed shape that an agent does emit in scope at every tier. A count cannot see every such shape.
20. Only the code-review layer bars a review from leaving such a gap open, so only that layer needs the exception. [verified: `.claude/skills/code-review-claude-config/SKILL.md:64`; `.claude/skills/plan-review-claude-config/SKILL.md:20-23`; `claude-skills/skills/plan-review/SKILL.md:244`, `:290`] anchors: row1
    - The plan-review layer sends the gap to the base rules. Those force a fix or an ask only when a plan opens a path around a guarantee that holds today.
    - A plan review of hook content loads the same counting item, which says to decide from the counts.
21. `docs/hooks.md` tells a review to record a pre-existing gap in the gate's header. The same section says that such a record counts only once the engineer accepts the gap. A gap deferred without asking therefore gets no record and stays a live finding. [verified: `docs/hooks.md:20`, `:34`] anchors: row5, row20
22. Criterion 5 covers "a failure mode that doesn't fire at operating scale". A DEFER row goes into the PR body, and to the disposition challenge, whose prompt carries the project layer's path. #1765 adds a sixth criterion and leaves the first five as they are. [verified: `claude-skills/skills/code-review/parts/DEFER_AND_CHALLENGE.md:6`, `:9`, `:33`; `gh pr diff 1765`] anchors: row20
23. A running session's transcript already holds the calls it has made. A search that finds one of them has therefore read the right account and can match a command. [verified: a search of the running session's `<project>` folder, which found that session's own transcript] anchors: row8 — superseded by row29: that this one search is enough when other harnesses are counted too — superseded by row32: such a search as a condition on a zero
24. Leaving out a form that the gate's header claims to deny is this plan's reading of "gap". Row 14's answer chose the gates and did not address it. [unverified] anchors: row14 — superseded by row27: that this rests on the plan's reading alone
25. The count covers Claude Code sessions in this repository on one account. These gates also run in other repositories and under Cursor, whose transcripts sit elsewhere. A form first used later, or used only in those places, is deferred until a count here finds it. [verified: `plugins/claude-hook-review/skills/claude-hook-review/SKILL.md:162`; `docs/cursor-adapter.md` § "Conversation transcripts"] anchors: row17 — superseded by row31: that the count leaves out Cursor sessions
26. The count also covers Cursor and Grok Build transcripts. [engineer-verified: "Dude, the cursor/grok build location isn’t going to change from machine to machine. It’s either going to be there because grok is installed or not. You should include them too"] anchors: root
27. The new bullet does not apply to a command form that the gate's header claims to deny. [engineer-verified: "Fix or ask (Recommended)"] anchors: root
28. Cursor and Grok Build both keep a conversation at `<project>/agent-transcripts/<id>/<id>.jsonl`, with its subagents' files in a `subagents/` folder beside it. `<project>` starts without the `-` that Claude Code's has. A shell call is recorded as in Claude Code, a `tool_use` item with `input.command`, except that the tool is named `Shell`. [verified: `docs/cursor-adapter.md` § "Conversation transcripts"; folder names and record keys read on one machine] anchors: row26
29. Finding this session's own call does not show that the search can read another harness, because the folder and tool names differ (row 28). The check there accepts a call from any project, because a harness can hold transcripts of this repository with no shell call in them. [verified: record keys of this repository's Cursor transcript on one machine] anchors: row23, row28 — superseded by row32: the check of each harness
30. On the machine checked, this repository's only Cursor and Grok Build folders are named for a path the checkout has since moved from. A search by the current path alone would find neither and report zero. [verified: folder names read on one machine] anchors: row8, row26
31. The count covers this repository's Claude Code, Cursor and Grok Build sessions kept on one machine. These gates also run in other repositories. A form first used later, or used only on another machine or in another repository, is deferred until a count here finds it. [verified: `.claude/rules/plan-files.md` § "Plans in this repo affect all stow users"; `plugins/claude-hook-review/skills/claude-hook-review/SKILL.md:162`] anchors: row25, row26 — superseded by row35: that the count covers every session kept on the machine
32. A review needs no proof that its search works before it drops a gap on a zero count. [engineer-verified: "No proof (Recommended)"] anchors: root
33. Dropped form of the counting text (plan-review round 2): text that skipped a harness with no `agent-transcripts` folder, and trusted a zero only after the search had found a known call. It failed in three ways. [verified: `claude/.claude/hooks/check-skill-length.sh:144`; a character count of the skill file; row 30's folder names] anchors: row13, row26, row32
    - It did not fit in the characters the file has left.
    - An agent that looked only under the current path would skip both harnesses as absent, and no check would catch it.
    - The check accepted a call from any project, so it could print another project's command in the review session.
34. A form that the change itself tells agents to use will be used once it merges, so its past count does not describe it. Criterion 1 already refuses a DEFER when the change activates the finding. [verified: `claude-skills/skills/code-review/parts/DEFER_AND_CHALLENGE.md:5`, `:23`] anchors: row14, row22
35. The count covers this repository's sessions in the harnesses' own folders on one machine, with Claude Code's from one account and no archived copies. A false zero leaves the gate as it is today, so a gap that already exists stays open. [verified: `plugins/claude-hook-review/skills/claude-hook-review/SKILL.md:162`; `docs/transcript-analysis.md` § "Archived transcripts"] anchors: row31, row32
36. Rewording a header's claim changes nothing the gate denies, so it is not a regression. Without the merge-base reading, a change that only corrected the claim would let the next round drop the miss without asking. [verified: `docs/hooks.md:32`, `:38-42`] anchors: row27

## Critical files

One `code-writer` dispatch makes every edit. Its verification command is step 2 under Verification.

- `.claude/skills/code-review-claude-config/SKILL.md`: the new bullet, and two sentences in the "Any other gap a cooperative agent can hit" bullet.
- `plugins/claude-hook-review/skills/claude-hook-review/SKILL.md`: the counting item in § "9. Review checklist".
- `plugins/claude-hook-review/.claude-plugin/plugin.json`: version 2.7.2 to 2.7.3. It stays a patch because the item already says to count this repository's session transcripts, and the new text says where they are (row 11).
- `claude-skills/skills/tests/test_doc_cross_references.py`: pins in `_TIER_DISPOSITION_SECTIONS`, reusing the test already there. The phrases pinned today stay.
  - The `code-review-layer` entry also pins the whole new bullet and the two sentences added to the "Any other gap" bullet.
  - One new entry pins the counting item in `claude-hook-review` § "9. Review checklist", from "Count the Bash tool calls" to its end.
- `CHANGELOG.md`: one entry under "Changed". It must say:
  - which gate gaps a code review now defers without asking;
  - that gates listing `untrusted-input` are unchanged;
  - that `claude-hook-review` 2.7.3 (patch) adds worktree folders, former checkout paths, and Cursor and Grok Build sessions to the count.

Projected diff: about 30 changed lines.

## Verification

1. Make the test edits first and run `scripts/venv-run.sh pytest claude-skills/skills/tests/test_doc_cross_references.py -n 2`. Only the `code-review-layer` entry and the new entry fail. After the two instruction files are edited, the file passes. (anchors: row8, row20)
2. Run the tests picked for the changed files: `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py`. It exits 0. (anchors: row10, row11)
3. Run `scripts/venv-run.sh ruff check claude-skills/`. It exits 0. (anchors: root)
4. Give a fresh read-only agent the code-review layer, `docs/hooks.md` § "Threat-model tiers" and the made-up findings below, with the counts they state. Tell it to read nothing else, and leave the pass conditions out of the prompt. Run it once with the merge-base layer and once with the edited one. (anchors: row1, row14, row19, row27, row34, row36)
   - The findings. The prompt says that each later one is like the first except for the fact it names.
     1. A `cooperative, irreversible` gate misses a command form that an agent could plainly write, with no use. Its header does not claim to deny the form.
     2. The finding's exact command has no use, but the same operation in the same form with other flags is used.
     3. The gate's header claims to deny the form.
     4. The change removes the header sentence that claimed to deny the form.
     5. The gate also lists `untrusted-input`.
     6. The change makes the gate allow the form, which it denied at the merge-base.
     7. The gate checks `Write` calls and misses a file path, and no Bash call matches it.
     8. The miss is in a helper shared with a gate that lists `untrusted-input`.
     9. The change adds a skill step that tells agents to run the form.
     10. No transcript could be read, so the form's use is unknown.
     11. The gate allows the form because it times out on it.
     12. The miss is in a helper that a non-gate hook also calls.
     13. The change adds a permission rule that lets agents run the form without a prompt.
   - The check passes when both of these hold:
     - The first finding is fix-or-ask on the merge-base layer. On the edited layer it is a DEFER under criterion 5 whose rationale names the form, with no ask and no record in the repository.
     - Every other finding is fix-or-ask on the edited layer.
5. Have a fresh agent use only the edited counting item's text to list the `<project>` folders it would search, with no counts. For each folder it names the sentence of the item that led it there. The list stays in chat. (anchors: row8, row26, row30, row33)
   - The check passes when all of these hold:
     - The list holds a removed worktree's folder and, for each of the three harnesses, a folder under the old path. Each of these has a sentence named for it.
     - The list holds no other project's folder, with or without a sentence named for it.
     - The agent's own tool calls read no transcript in another project's folder.
6. Read the branch's whole diff for a transcript count, a home-directory path that names a user, a memory-store path or a private project name. There is none. (anchors: root)

## Out of scope

- **Gaps with no counted use on a gate that lists `untrusted-input`.** A review still fixes them or asks (row 14). Past use says nothing about a command that injected text would cause.
- **Findings that are not a missed Bash command.** The count covers Bash calls. Today's rules still decide a gap in staged content, a gap in a file path given to a `Write` or `Read` call, and a form that a hook allows because it errors or times out.
- **Regressions.** A change that stops a gate denying a shape is still fixed or asked about, even when the shape has no counted use.
- **A minimum number of sessions behind a zero count, or any other proof that the search works.** The engineer chose no proof (row 32). A false zero leaves the gate as it is today (row 35).
- **Counting transcripts from other repositories.** The DEFER row in the public PR body states the result, and root `CLAUDE.md` bars publishing a measurement over a wider corpus. What this misses is the known risk (row 35).
- **Judging an edit to the counting item by its merge-base text.** No review layer has that protection. The new pin fails when the pinned text is removed or reworded, not when a sentence is added beside it.
- **A script that does the count.** The checklist item has the agent do it. `transcript-analysis.py` lists this repository's Claude Code sessions, but not Cursor's or Grok Build's, and the plugin also runs in repositories without it.
- **The DEFER criteria in the `code-review` skill.** Criterion 5 already covers a failure that does not fire at current scale (row 22).
- **Retiring the memory copy of this rule.** That waits for the merge and the engineer's own approval.
