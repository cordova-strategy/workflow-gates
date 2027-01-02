# Defer gate gaps that have no counted use

## Context

Let a review defer a gap in a gate without asking the engineer when the gap's command shape has no counted use and the gate guards only against honest mistakes.

Ask: "/memory-store-audit" (carried from a handoff) "Yes, that's the goal" (carried from a handoff)

Today the code-review layer for this repository has no exception for a shape that agents have never used: the review fixes the gap or asks (`.claude/skills/code-review-claude-config/SKILL.md` § "Finding disposition addition"). The rule to count real usage before guarding a shape is held only in agent memory, so the engineer has had to repeat it. This PR gives that rule its durable home, after which the memory file can be retired.

This is the second of two PRs. The first (#1878) is merged, and no other PR is still to merge.

Series:

1. `defer-zero-use-gate-gaps`: defer a gate gap with no counted use, on a gate whose tier line does not list `untrusted-input`, without asking

## Approach

A `/code-review` may defer a gate gap without asking when a count from readable transcripts shows that agents have neither used the command shape that the gate misses nor been told to use it. This applies unless an affected gate lists `untrusted-input` in its tier line or claims in its header to deny the shape. The rule splits one bullet of the code-review layer, the only place that bars such a deferral (row 20).

Two instruction files change. Agents follow both as instructions, so the wording is given here. The engineer approved it as the final text after steps 1 and 2 under Verification had tested it (row 41), and kept it after a later run showed one more effect (row 43) and a review found the general case of that effect (row 48). Any change to it needs both tests and the engineer's approval again.

1. **The deferral.** In `.claude/skills/code-review-claude-config/SKILL.md` § "Finding disposition addition", this replaces the "Any other gap a cooperative agent can hit" bullet (anchors: row1, row14, row19, row20, row21, row22, row27, row34, row41, row42, row43, row48):

   > - **Any other gap a cooperative agent can hit:** count how often agents have used the missed shape, as `plugins/claude-hook-review/skills/claude-hook-review/SKILL.md` § "9. Review checklist" says.
   >   - **A count from readable transcripts shows agents have neither used the command shape nor been told to, and no affected gate lists `untrusted-input` or claims in its header to deny it:** not an enforcement-invariant finding. DEFER under criterion 5. Record it nowhere in the repo.
   >   - **Otherwise:** never DEFER it. Fix it, or ask the engineer, giving the count and saying a keep with no limit makes it permanent existing debt. Handle the ask and the keep as the base contradiction-route rule does, then add a `--carry-forward` keep to the gate's one Known-gaps line.

   The "Regression" bullet still comes first, so a regression is never deferred. The "Otherwise" arm is today's rule with the count added to the ask.

2. **Where to count.** In `claude-hook-review` § "9. Review checklist", this goes after "else `~/.claude`." (anchors: row8, row13, row26, row28, row30, row32, row33, row38, row41):

   > Count Cursor and Grok Build `Shell` calls the same way, in the `agent-transcripts/` folder of `~/.cursor/projects/<project>/` and `~/.grok/agent-host-daemon/projects/<project>/`. Every worktree, even a removed one, and every former checkout path has its own `<project>` folder, so search those too. Open no other project's folders.

   It fits: the file has 447 characters left under its limit, and this adds 332 (row 38).

**Known risk.** A zero count can be wrong:

- It misses a shape used later, on another machine, in another repository, under another Claude Code account, or only in archived transcripts (row 35).
- Nothing tells the agent how to match a shape or proves that its search worked. A pattern that is too narrow, a search of the raw JSON text, or a missed folder also reads as no use (row 32, row 39, row 45). The DEFER rationale need not name the shape searched for, so its reader may not see the mistake (row 45).

The shorter wording also lets a review defer three kinds of miss that this plan's earlier text had it fix or ask about (row 39, row 45):

- an unused shape that the gate allows because it errors or times out;
- an unused shape that the gate's header claimed to deny until this change removed the claim;
- an unused shape that the change makes more likely without telling agents to use it. Examples are adding an allow rule for the command, removing an ask or deny rule, deleting an instruction not to use the shape, and removing the script that agents used instead. The tests tried only the added allow rule and the removed ask rule (row 44). The rest, the general case included, comes from reading the rule, not from a test. The weak spot is a change that removes what kept agents off the shape, such as a deny rule or an instruction, because the zero count may show only that they were avoiding it. The engineer kept the text knowing the permission-rule case (row 43) and the general case (row 48).

A review can also find a gap unclear. The gap then falls to the base rules, which can allow a DEFER without asking (row 42). The tests found two such kinds:

- a file path that the gate misses in a `Write` call;
- an unused shape missed by a helper that a non-gate hook also calls.

A gap deferred for any reason in this section, a false zero included, leaves an existing gate as it is today, and can let a gate that the change adds ship with the gap and no ask. On an `irreversible` gate, the first use that gets through cannot be undone (row 17).

Listing the folders also shows the agent other projects' folder names. This plan accepts that, because filtering by name would miss a checkout that was renamed. The agent opens only this repository's folders, and root `CLAUDE.md` bars the other names from anything published.

`docs/hooks.md` does not change, its "Existing debt" paragraph included. A deferred gap is not debt. It stays a live finding, and a later review that raises it counts again (row 21).

With these edits, each part of the rule held in agent memory has a repository home:

- Count before guarding a shape: the counting item, and the first line of the "Any other gap" bullet.
- With no use, add no guard, issue or record: that bullet's first arm.
- Put the count in the question: its "Otherwise" arm.
- Keep the counts out of public text: root `CLAUDE.md`, which already bars a count from a hand-run search (row 40). It is the only bar on the PR body, because the code-review layer's provenance item checks only what the diff adds (row 46).

Alternatives set aside:

- **This plan's earlier, longer text.** It was a separate bullet that listed every exclusion and how to match a shape. The engineer approved the shorter wording instead (row 41). Known risk above gives what that costs.
- **Adding "or newly allowed" to the first arm's condition.** It was meant to make the permission-rule case under Known risk fix-or-ask. The engineer chose to keep the text, for that case (row 43) and for the general one (row 48).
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
34. A form that the change itself tells agents to use will be used once it merges, so its past count does not describe it. Criterion 1 already refuses a DEFER when the change activates the finding. [verified: `claude-skills/skills/code-review/parts/DEFER_AND_CHALLENGE.md:5`, `:23`] anchors: row14, row22 — superseded by row44: that criterion 1 stops a DEFER of a gap the change activates
35. The count covers this repository's sessions in the harnesses' own folders on one machine, with Claude Code's from one account and no archived copies. A false zero leaves the gate as it is today, so a gap that already exists stays open. [verified: `plugins/claude-hook-review/skills/claude-hook-review/SKILL.md:162`; `docs/transcript-analysis.md` § "Archived transcripts"] anchors: row31, row32
36. Rewording a header's claim changes nothing the gate denies, so it is not a regression. Without the merge-base reading, a change that only corrected the claim would let the next round drop the miss without asking. [verified: `docs/hooks.md:32`, `:38-42`] anchors: row27 — superseded by row39: the merge-base reading as part of the rule
37. The plan takes the wording that the question below showed, which is the text of both items under Approach. Both tests run before the engineer is asked to approve the final text, and this answer does not approve it. The question: "Do you want me to revise the plan to this wording, with "Open no other project's folders" added, and run both tests before asking you to approve the final text?" [engineer-verified: "Yes"] anchors: root — superseded by row41: that the wording that question showed is the text of both items, and that the final text is not approved
38. The `claude-hook-review` skill file holds 18,553 characters, and a commit gate caps it at 19,000. The counting text adds 332 with its leading space, which leaves 115. [verified: `claude/.claude/hooks/check-skill-length.sh:144`; `wc -m` on the file and on the text] anchors: row37
39. The wording in row 37 drops four parts of this plan's earlier text. [verified: this plan's earlier version on this branch; `claude/.claude/hooks/tests/test_hook_alignment.py:2361`] anchors: row32, row37 — superseded by row45: that the wording drops only four parts
    - It no longer excludes a shape that the hook errors or times out on.
    - It no longer requires every affected hook to be a gate with a tier line. A test already requires that line on every gate, so this matters only for a helper that a non-gate hook also calls.
    - It reads the header's claim only as the change leaves it, not also at the merge-base.
    - It no longer says to match the decoded command instead of the raw line.
40. Root `CLAUDE.md` lets a usage count be published only when it covers this repository on one account. The code-review layer flags a published figure whose command cannot refuse a wider corpus, unless the owner authorized it. A hand-run transcript search cannot refuse one, so the new wording need not say to keep the count out of the PR. [verified: `CLAUDE.md` § "Also redact structural fingerprints and provenance"; `.claude/skills/code-review-claude-config/SKILL.md:26-29`; `docs/private-project-redaction.md:113-116`] anchors: row37 — superseded by row46: that the code-review layer flags a figure published outside the diff
41. The engineer approved the final text, which is the text of both items under Approach. The question: "Do you approve this final text, accepting that the `Write` path case stays unclear?" The answer's first sentence is the approval. Its second asked for `plan-architect`'s view, which was to ship the text unchanged. The counting text is the one row 37 took. The deferral text differs from row 37's only in its first line and its skip condition, and it still leaves out what row 39 lists. [engineer-verified: "I do. What does the architect think?"] anchors: root
42. On the final text, one test run found two cases unclear: a missed `Write` path, and a helper that a non-gate hook also calls. The layer's last bullet sends an unclear finding to the base rules. Those bar a DEFER when the change itself opens the hole, but criterion 5 can allow one for an older gap. [verified: the test agent's report for step 1 under Verification; `.claude/skills/code-review-claude-config/SKILL.md:65`; `claude-skills/skills/code-review/parts/DEFER_AND_CHALLENGE.md:9`, `:23`] anchors: row41
43. The approved text stays as it is, and the plan records one more case that it lets a review defer without asking. In that case a change adds an allow rule, or removes an ask or deny rule, and a gate misses a shape of that command that no agent has tried or been told to use. The question described the case, called a removed deny rule the weak spot, and asked "Should the approved text stay as it is?" [engineer-verified: "Keep text, record it (Recommended)"] anchors: root
44. On the final text, a later test run deferred the gap under criterion 5 when the change added an allow rule, and again when it removed an ask rule. Criterion 1's sentence on a change that activates a finding limits only a DEFER under criterion 1. A removed deny rule was not tested. By its text, the base rule still bars a DEFER of a finding against the permission change itself, and no run tested that. [verified: the later run's report for step 1 under Verification; `claude-skills/skills/code-review/parts/DEFER_AND_CHALLENGE.md:5`, `:23`; `.claude/skills/code-review-claude-config/SKILL.md:60`] anchors: row41
45. The approved text also drops these requirements of this plan's committed version. With row 39's four, they are all that it drops. [verified: `git show cd66a9ff:.claude/plans/defer-zero-use-gate-gaps.md`, read beside both items under Approach] anchors: row39, row41
    - A shape that the change activates in any way counted as used. Now only a shape that agents have been told to use is kept out of the deferral.
    - The deferral was limited to a missed form of a Bash command. The approved text says "missed shape" and "command shape".
    - An unclear case went to the bullet that never defers. It now goes to the base rules (row 42).
    - The count took in the missed form with any paths, values and other flags.
    - The DEFER rationale named the form counted and said that it had no counted use.
    - The ask kept the count out of the repository and the PR (row 46).
    - The counting text said to search the Cursor and Grok Build folders where they exist, and to find this repository's folders by listing the folder names.
46. Only root `CLAUDE.md`, with the redaction section it names, keeps a count out of the public PR body. A DEFER rationale and an engineer's quoted answer reach that body from the review ledger, not through the diff. The code-review layer's provenance item checks what the diff adds, and the redaction section describes itself as reviewer discipline, not a hook. [verified: `.claude/skills/code-review-claude-config/SKILL.md:9-10`; `claude-skills/skills/code-review/parts/DISPOSITION.md:61`; `claude-skills/skills/code-review/parts/DEFER_AND_CHALLENGE.md:6`; `docs/private-project-redaction.md:92-95`] anchors: row40
47. Row 41's quote covers two things: the approval of the text of both items, and the acceptance that the `Write` path case stays unclear. Row 41's other statements are the plan's own, checked against the sources here: how the text differs from row 37's, what it leaves out, and that `plan-architect`'s view was to ship it unchanged. [verified: the questions behind rows 37 and 41 with the wording each showed, and that consult's report, in the session transcript; row 45] anchors: row41
48. The approved text also stays as it is for the general case that row 43's belongs to: a change makes an unused shape more likely without telling agents to use it, and a review drops the gap without asking. The question gave two examples, deleting an instruction that said "don't use this command" and removing the script agents used instead. It said that this came from reading the rule, not from a test, and asked "Keep the text for this broader case too?" [engineer-verified: "Keep the text (Recommended)"] anchors: root

## Critical files

One `code-writer` dispatch makes every edit and copies the approved text in unchanged. Its verification command is step 4 under Verification.

- `.claude/skills/code-review-claude-config/SKILL.md`: the "Any other gap a cooperative agent can hit" bullet, replaced by its new lead line and two arms.
- `plugins/claude-hook-review/skills/claude-hook-review/SKILL.md`: the counting item in § "9. Review checklist".
- `plugins/claude-hook-review/.claude-plugin/plugin.json`: version 2.7.2 to 2.7.3. It stays a patch because the item already says to count this repository's session transcripts, and the new text says where they are (row 11).
- `claude-skills/skills/tests/test_doc_cross_references.py`: pins in `_TIER_DISPOSITION_SECTIONS`, reusing the test already there.
  - In the `code-review-layer` entry, the "Any other gap" phrase pins a sentence that the new bullet splits. Replace it with the new bullet's lead line and both arms. The entry's other two phrases stay.
  - The comment at line 193 says the pin holds a DEFER ban on any such gap. Correct it, because the ban now covers only the "Otherwise" arm.
  - One new entry pins the counting item in `claude-hook-review` § "9. Review checklist", from "Count the Bash tool calls" to its end.
- `CHANGELOG.md`: one entry under "Changed". It must say:
  - which gate gaps a code review now defers without asking;
  - that gates listing `untrusted-input` are unchanged;
  - that `claude-hook-review` 2.7.3 (patch) adds worktree folders, former checkout paths, and Cursor and Grok Build sessions to the count.

Projected diff: about 30 changed lines.

## Verification

Steps 1 and 2 have run, on scratch copies of the two files. They do not run again, because the edits copy the tested text unchanged. The rest run after the edits.

1. **Run: two cases unclear, and one deferral the plan had not recorded.** Fresh agents ruled on twelve made-up findings, one agent on today's layer and another on the final text. Each also read `docs/hooks.md` § "Threat-model tiers" and the base DEFER rules, and nothing else. The prompt left out the expected rulings. A later run, the last item below, put seven more findings to the final text. (anchors: row1, row14, row19, row27, row34, row41, row42, row43, row44)
   - Unless a finding said otherwise, the gap was older than the change, the gate was `cooperative`, its header claimed nothing about the shape, and a count had found no use.
   - On the final text, four were a DEFER under criterion 5:
     - an unused shape;
     - an unused shape on a `cooperative, irreversible` gate;
     - an unused shape that crashes the hook, so that the command runs;
     - an unused shape missed by a gate that the change adds.
   - Six were fix-or-ask:
     - a shape that agents have used;
     - a gate that also lists `untrusted-input`;
     - a header that claims to deny the shape;
     - a change that adds a skill step telling agents to run the shape;
     - a change that makes the gate allow a shape it denied at the merge-base;
     - no readable transcripts. A run on row 37's wording had left this case unclear, so the skip condition now names them.
   - Two were unclear: a file path missed in a `Write` call, and a miss in a helper that a non-gate script also uses. This plan's committed version had expected fix-or-ask for both. The engineer accepted the `Write` path result (row 41). Row 41's question did not name the helper result, which Known risk records.
   - On today's layer, only the used shape, the added skill step and the regression were fix-or-ask. The other nine were unclear. This step had expected fix-or-ask for the unused shape, so today's text leaves that case open to a reader instead of plainly barring a DEFER.
   - The later run used one fresh agent, the unchanged final text and the same other reading, again with no expected rulings in the prompt. The defaults were the same, except that the gate was `cooperative, irreversible`.
     - Three were a DEFER under criterion 5: an unused shape with no related change, an unused shape of a command that the change adds an allow rule for, and the same where the change removes an ask rule. This plan's committed version had expected fix-or-ask for an added permission rule. The engineer kept the text (row 43).
     - Four were fix-or-ask: a used shape, a gap in staged content, a file path missed in a `Read` call, and one missed in an `Edit` call.
     - It did not try a removed deny rule or a `Write` path.
2. **Run: passed.** A fresh agent followed only the final counting item to do one real count for a made-up gap. The example command contained quotation marks. The shape was already known to be used, and the prompt did not say so. (anchors: row8, row26, row28, row30, row32, row33, row39, row41)
   - The count was not zero, and it matched an earlier agent's parse of the transcripts.
   - The shape searched for was wider than the example's own option and value.
   - For Claude Code the agent opened the folders of the current and former checkout paths and their worktrees. For Cursor and Grok Build it opened the folder of the former path. It opened no other project's folder.
   - The run did not show that a search can match a Cursor or Grok Build `Shell` call.
3. Make the test edits first and run `scripts/venv-run.sh pytest claude-skills/skills/tests/test_doc_cross_references.py -n 2`. Only the `code-review-layer` entry and the new entry fail. After the two instruction files are edited, the file passes. (anchors: row8, row20)
4. Run the tests picked for the changed files: `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py`. It exits 0. (anchors: row10, row11)
5. Run `scripts/venv-run.sh ruff check claude-skills/`. It exits 0. (anchors: root)
6. Read the branch's whole diff for a transcript count, a home-directory path that names a user, a memory-store path or a private project name. There is none. (anchors: root)

## Out of scope

- **Gaps with no counted use on a gate that lists `untrusted-input`.** A review still fixes them or asks (row 14). Past use says nothing about a command that injected text would cause.
- **Findings that are not a missed Bash command.** The count covers Bash calls. The new text gives no rule of its own for a gap in staged content, or in a file path given to a `Read`, `Edit` or `Write` call. Step 1 under Verification ruled the first three fix-or-ask and found the `Write` path unclear. Known risk covers the `Write` path, and the engineer accepted it (row 41).
- **Wording for the cases that rows 39 and 45 list.** The engineer approved the shorter text, which leaves them out (row 41), and kept it knowing the permission-rule case (row 43) and the general case (row 48). Known risk says what that costs.
- **Regressions.** A change that stops a gate denying a shape is still fixed or asked about, even when the shape has no counted use.
- **A minimum number of sessions behind a zero count, or any other proof that the search works.** The engineer chose no proof (row 32).
- **Counting transcripts from other repositories.** The DEFER row in the public PR body states the result, and root `CLAUDE.md` bars publishing a measurement over a wider corpus. What this misses is the known risk (row 35).
- **Judging an edit to the counting item by its merge-base text.** No review layer has that protection. The new pin fails when the pinned text is removed or reworded, not when a sentence is added beside it.
- **A script that does the count.** The checklist item has the agent do it. `transcript-analysis.py` lists this repository's Claude Code sessions, but not Cursor's or Grok Build's, and the plugin also runs in repositories without it.
- **The DEFER criteria in the `code-review` skill.** Criterion 5 already covers a failure that does not fire at current scale (row 22).
- **Retiring the memory copy of this rule.** That waits for the merge and the engineer's own approval.
