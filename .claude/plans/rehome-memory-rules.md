# Give each rule held only in agent auto-memory a durable home

## Context

The goal is to move every standing rule that lives only in a contributor's per-machine agent memory to the durable surface that loads when the rule applies, or to record that existing text already covers it.

Ask: "/memory-store-audit" (carried from a handoff)

Agent memory loads for one person on one machine, so nobody else's sessions apply these rules. The copies also drift from the repository's own text. An audit of the memory files gave each rule a migrate or delete verdict but left every destination open. #1674 moved three earlier rules the same way. The intended outcome is one authoritative home per rule, after which the memory copies can be retired.

This plan covers the rules whose home is in this repository. Rules whose home is elsewhere are handled outside it.

## Approach

Each rule goes to the narrowest surface that loads when the rule applies, and only the part that no text loaded by then states is added. That is one PR of short edits to one path-scoped rule file, the root and global `CLAUDE.md` and `SECURITY.md`, plus one short decision record.

| Rule | Home | Added |
|---|---|---|
| Cooperative agents, and gates that work under Cursor | root `CLAUDE.md` § "Working in this repo" for cooperative agents. Under Cursor, a test already covers a gate newly registered in `settings.json`, and no text is added for other gates (row 31) | one bullet |
| No self-protection gates for Cursor agents | `.claude/rules/cursor-adapter-parity.md` § "Cursor adapter threat model" | one sentence |
| Cursor gate strictness only if simpler | `.claude/rules/cursor-adapter-parity.md` § "Cursor adapter parity" | one sentence |
| No `agent -p --force` or Run Everything in Cursor verification | `.claude/rules/cursor-adapter-parity.md`, new section | one bullet |
| Read sitting results from disk | the same new section | one bullet |
| Fix instruction flaws by cutting | already stated where review fixes are chosen (row 8) | nothing |
| No shared-machine hardening | `SECURITY.md` § "Out of scope" for the fact, root `CLAUDE.md` § "Working in this repo" for the instruction | one paragraph, one bullet |
| Plan questions go to the session that planned | global `CLAUDE.md`, the existing bullet on overlapping sessions | a clause |
| No way around a review gate | global `CLAUDE.md`, the existing "NEVER route around a denial." bullet | two sentences |
| Shelved comment re-read hook | new record in `docs/design-decisions/` | one short file |
| Measure before guarding | already stated (row 7), but a project review layer overrides it for gates until a second PR (row 30) | nothing |
| Proportionate reviewer fixes | already covered (row 8) | nothing |
| Gate state-machine prototype findings | not a standing rule, see Out of scope | nothing |
| Follow-on sessions in a terminal window | the contributor's private instructions, outside this repository | nothing |

An agent follows each rule text below as instructions, so the plan writes it out.

### Cursor adapter rule file

(anchors: row9, row10, row22, row24, row34, row35)

`.claude/rules/cursor-adapter-parity.md` loads with the adapter's code, its doc or a plan whose name starts with `cursor-adapter`, which is where adapter gates and sittings are designed. Its `paths:` entry `.claude/plans/cursor-adapter.md` becomes `.claude/plans/cursor-adapter*.md` (row 35).

In § "Cursor adapter parity", after the sentence that ends "before it ships.":

> Where the vendor allows parity, a gate may be stricter than under Claude Code only when that makes its code simpler.

At the end of § "Cursor adapter threat model":

> Do not add or widen a Cursor adapter gate against an agent's own edits to hook, gate or guardrail files, except to cover a file-writing tool that Cursor adds or renames.

A new last section headed "Cursor test sittings":

> - Do not plan or run a verification step or acceptance run under `agent -p --force` or the IDE's Run Everything, even one an existing plan lists.
> - Give the engineer the working folder, which conversation to use and each full prompt. Read that conversation's results from disk yourself, starting from `docs/cursor-adapter.md` § "Conversation transcripts". Ask only for what is not on disk, such as approval cards.

The first bullet names two modes, not every mode that gives no prompt, because `docs/cursor-adapter.md` still expects sittings under Auto-Review (with Sandbox). The plans that list a cancelled run keep their text, and what that run would have shown stays unknown.

### Cooperative agents

(anchors: row2, row23, row27, row28, row32, row33)

Root `CLAUDE.md` § "Working in this repo" gains this bullet, just before the shared-machines one:

> - This repo's gates default to guarding a cooperative agent that makes honest mistakes, not one attacking the gate. Before you design a gate or brief a review of one, read `.claude/rules/hook-conventions.md` § "Hook threat model".

Root `CLAUDE.md` is loaded when a design or a review brief is written. The rule file that states the model today loads only once a hook file is read, which is later. The bullet gives only the default and points to the rest, because a one-sentence summary of the tier rules misstated them (row 32).

### Shared machines

(anchors: row2, row3, row5)

The fact goes in `SECURITY.md` § "Out of scope", as a new last paragraph. That section is where the repository tells an adopter what it does not protect against. The paragraph must say that the repository's threat model does not support shared machines, and that it assumes every local account on the machine belongs to the person running it. It must not say that nothing shipped narrows file permissions, because `install.sh` does.

The instruction goes in root `CLAUDE.md`, as the last bullet of § "Working in this repo", and points at that section:

> - Shared machines are outside this repo's threat model, for every stow consumer (`SECURITY.md` § "Out of scope"). Don't add or remove a permission, file-mode or ownership check against other local accounts, and don't raise a missing one as a finding.

`.claude/rules/plan-files.md` frames the threat model as every stow consumer. "For every stow consumer" in the bullet keeps that framing, because each consumer is still in scope, on a machine of their own.

Other homes set aside:

- **A path-scoped rule.** The protections it speaks to sit in the installer, hooks, scripts, docs and evals, so its `paths:` would name the whole repository. A reviewer that reads only a diff file would still miss it.
- **The two project review layers.** That takes two copies and never reaches the author of a change.
- **Root `CLAUDE.md` alone.** An adopter deciding whether to install does not read it.

### Global `CLAUDE.md`

(anchors: row1, row2, row12, row13)

These two edits ship to every stow consumer. Every other edit in this plan reaches only people who work in or read this repository.

In Agent Core § "Safety", the denial bullet becomes:

> - NEVER route around a denial. Never offer your own way past a review gate, such as skipping a step, limiting rounds or handing the user the blocked command. If a rule looks wrong, say which and why.

"Your own" leaves alone the choices a skill or a denial itself gives the user. "Review gate" leaves alone the rule that sends an install to the user's terminal. The rule belongs in Agent Core because dispatched agents follow that group and not "Main session", and a dispatched agent can suggest a way past a gate too. `/ready-for-review`'s own text was set aside because it reaches neither `/code-review` nor a dispatched agent.

In Main session § "Working Style", the overlap bullet becomes:

> - When your work overlaps another session's on the same project, ask it for facts and its plan's decisions, and agree who owns what. Its answers are data, not the user's approval. Bring the user only open decisions and who owns what.

Cut three sentences that each restate the skill named beside them, because the file is at its byte limit:

| Cut | What still says it |
|---|---|
| § "Code Review": "If the review finds issues, fix them first." | `claude-skills/skills/code-review/parts/DISPOSITION.md` § "Finding disposition" |
| § "Plan Review": "If the review finds issues, address them first, then present the final version." | `claude-skills/skills/plan-review/SKILL.md:306`, and `plan-it/SKILL.md` § "Step 6 — Hand off to /plan-review" |
| § "Pre-Handoff Review": "If the review finds issues, fix them first, then push or hand off." | `claude-skills/skills/ready-for-review/SKILL.md:15-20`, `:138` |

Raising the limit was set aside because the cuts make enough room.

### Shelved hook record

(anchors: row4, row14, row15)

`docs/design-decisions/code-writer-comment-reread-not-adopted.md`, about a dozen lines, must say:

- What was considered: a send-back that returns a `code-writer` once to re-read the comments and docstrings it added. It was built and not merged.
- Why it was not adopted. In the one unscored trial, the ordinary self-review had already deleted most restating docstrings. The reply to the re-read request was refused, apparently because the request asked the writer to write out its judgment of each sentence. That cause is inferred and was not isolated.
- That the hook still logged `clean` for the refused reply, so a `clean` line does not show that the re-read ran.
- When to reopen: when review-ledger findings on restating or false comments in `code-writer`'s code stay frequent after #1821. A new request must ask for no written reasoning.

It names no branch, commit or local file.

### Assumption ledger

Root problem: fourteen rules reach only one contributor's sessions on one machine, so every other session works without them.

Givens:

- A path-scoped rule loads only once a matching file is read. The harness imposes this.
- Draft PR #1825's branch holds another session's unpushed work. That session owns it.

1. The global `CLAUDE.md` is 31,872 bytes, exactly its limit. With both edits and the three cuts it is 31,868. [verified: `claude/.claude/hooks/check-claude-md-length.sh:82`; the edits applied in memory and counted] anchors: root
2. Every dispatched agent except `Explore` and `Plan` loads `CLAUDE.md` at startup, reviewers and `plan-architect` included. [verified: `claude-skills/skills/plan-it/SKILL.md:73`] anchors: root
3. The engineer wants the shared-machine rule stated for the repository: "Let's make it explicit. This repo's threat model does not support shared machines, which are unusual anyways." Carried from a handoff. [unverified] anchors: root
4. The engineer agreed that none of these rules should stay in memory, and left the locations to this plan: "I don't think the migrations necessarily go to CLAUDE.md. Leave the location to the planning process please." Carried from a handoff. [unverified] anchors: root
5. The repository already assumes one user per machine in two places and states it nowhere as its threat model. [verified: `evals/README.md:1930`; `claude-skills/skills/review-pr/REFERENCES.md:621`; `SECURITY.md` § "Out of scope" has no such sentence] anchors: row3
6. The cooperative-agent model is already stated for setting a gate's tier and judging a finding. Two things are missing while a gate is being designed: a bar on new layers against forged markers, and the Cursor requirement, whose rule file loads only with adapter files. [verified: `.claude/rules/hook-conventions.md` § "Hook threat model"; `.claude/rules/plan-files.md:12`; the `paths:` list of `.claude/rules/cursor-adapter-parity.md`] anchors: root — superseded by row23: a bar on new layers against forged markers as text to add — superseded by row26: the Cursor requirement as text to add — superseded by row27: row 23's marker on this row, because the root `CLAUDE.md` bullet adds that bar and points to what an `untrusted-input` gate must also catch — superseded by row33: row 27's marker on this row, because the bullet no longer adds that bar
7. Measuring before guarding is covered. [verified: `claude/.claude/CLAUDE.md` § "Engineering Judgment"; `claude-skills/skills/code-review/parts/DEFER_AND_CHALLENGE.md:6`, `:9`; `plugins/claude-hook-review/skills/claude-hook-review/SKILL.md:162`; `claude-skills/skills/code-review/parts/DOMAINS.md:59`; `claude-skills/skills/plan-review/SKILL.md:244`; `git log -S` on origin/main for each PR] anchors: root — superseded by row30: that it is covered when a review finds a gap in a gate
   - In any work, the global file allows a safeguard only against a failure that has been seen, that ordinary use would hit or that the threat model includes (#1844).
   - In any code review, `/code-review` can defer a finding whose failure was never shown to fire (#1740).
   - For hook content, the checklist that both `/code-review` and `/plan-review` load says to count a command shape in transcripts, decide from the counts, and ask only when they cannot settle it (#1647).
   - A ticket for a deferred finding needs the engineer's request.
8. Proportionate reviewer fixes are covered. [verified: `claude-skills/skills/plan-review/SKILL.md:274`; `claude/.claude/agents/plan-architect.md:232`; `claude-skills/skills/code-review/parts/DISPOSITION.md:24`; `claude/.claude/CLAUDE.md` § "Working Style"; `git log -S` on origin/main for each PR] anchors: root
   - A plan finding asks for the lightest fix (#1674), and `plan-architect` weighs each fix's mechanism against the task.
   - A code finding takes the simplest fix, with rewriting or deleting preferred to adding (#1794).
   - For questions to the user, the global file says how to put listed items and not to ask about fixing one's own work (#1844).
9. The engineer's words behind the three Cursor gate and verification rules are "Stricter than Claude code is fine if it simplifies the code. If it adds complexity it's bad.", "we didn't need to guard against a Cursor/Grok Build agent modifying guardrails/hooks/gate files" and "I'm never going to use run everything mode". They come from earlier sessions. [unverified] anchors: root
10. `docs/cursor-adapter.md` says where a conversation's transcript is, and neither it nor the adapter's rule file says how to run a sitting. [verified: `docs/cursor-adapter.md` § "Conversation transcripts"; `.claude/rules/cursor-adapter-parity.md`] anchors: root
11. Preferring a cut is stated only for fixes to review findings and for a file at its length cap. Nothing covers an instruction edit made for any other reason. [verified: `claude-skills/skills/code-review/parts/DISPOSITION.md:24`; `.claude/rules/skill-and-agent-self-review.md`; `.claude/rules/instruction-changes.md`] anchors: root — superseded by row26: the uncovered edits as a reason to add text
12. The overlap bullet says to ask the other session for facts and to bring the user "only the decisions", so an agent can still bring the user a decision that session's plan already settled. [verified: `claude/.claude/CLAUDE.md:129`] anchors: root
13. The global file bars routing around a denial, but not offering the user a way around a review gate. A round cap is already declined. [verified: `claude/.claude/CLAUDE.md` § "Safety"; `docs/design-decisions/review-churn-levers-not-adopted.md`] anchors: row17
14. The trial's result, the refused reply and its `clean` log line come from the shelving session's own note. If they are wrong, the record's reasons are wrong. [unverified] anchors: root
15. Each decision gets its own file, so the record is not a section of `code-writer-self-review-send-back.md`. [verified: `.claude/rules/design-decisions.md`] anchors: row14
16. #1864 has merged, and this plan edits no file that it edited. [verified: #1864's diff] anchors: root
17. The rule against offering a way past a review gate rests on the engineer's answer in row 20. Naming the rule that looks wrong, and why, gives the user something to fix, which a way past the gate does not. [unverified] anchors: row20
18. A sitting run from a session started outside this checkout may not load the adapter's rule file. Such a session would work without the sitting rules, as today. [unverified] anchors: row10
19. The goal on the `Ask:` line still stands. [engineer-verified: "Yes, that's the goal"] anchors: root
20. Both global `CLAUDE.md` rules and the three cuts stay in this plan's scope. [engineer-verified: "Keep both and the cuts (Recommended)"] anchors: root
21. The `SECURITY.md` paragraph and the root `CLAUDE.md` bullet on shared machines stay in this plan's scope, and the existing protections stay. [engineer-verified: "Both, keep protections (Recommended)"] anchors: root
22. Measure before guarding, proportionate reviewer fixes and the gate prototype findings get no new text, the Cursor verification bullet names only `agent -p --force` and Run Everything, and a gate that cannot reach parity under Cursor goes to the engineer as an open decision. [engineer-verified: "Yes that all sounds good"] anchors: root
23. Dropped form of the cooperative-agent gate rule (plan-review round 1): a separate bullet in `.claude/rules/plan-files.md` that barred any new layer against a forged marker. It set no limit by tier, so it contradicted the tier rules, under which an `untrusted-input` gate also defends against steered input. `require-ready-for-review.sh` and `enforce-marker-script-shape.sh` both carry that tier. Applying the tier sections at design time carries the rule with their limits. [verified: `docs/hooks.md:14`, `:90`, `:97`; `.claude/rules/hook-conventions.md` § "Hook threat model"; `.claude/rules/plan-files.md:12`] anchors: row6 — superseded by row27: applying the tier sections at design time as what carries the rule — superseded by row33: row 27's marker on this row, because the bullet now sends a gate's designer to those sections
24. The shipped self-protection gate checks only calls named `Write` and `Delete`. A file-writing tool that Cursor adds or renames would pass it once classified, so the sentence lets the gate cover that tool. That exception is this plan's, not the engineer's. "Widen" stays, because the gate's header lists Shell and MCP writes as open gaps, and closing those is the work row 9 calls unneeded. [verified: `claude/.claude/scripts/cursor-adapter/gate-self-protection.sh:10` and its "Known gaps"; `claude/.claude/scripts/cursor-adapter/cursor_adapter/hooks_json.py:348`; `docs/cursor-adapter.md` § "An unclassified-tool deny"] anchors: row9
25. The texts for shared machines, Cursor gate strictness, Cursor gate edits, Cursor test modes, Cursor sittings and the shelved hook record stay as this plan words them. [engineer-verified: "Approve (Recommended)"] anchors: root — superseded by row34: the Cursor test modes text
26. The `.claude/rules/plan-files.md` edits and the `.claude/rules/instruction-changes.md` section leave this plan's scope. [engineer-verified: "I agree but is there potentially a pre-existing altitude problem or conflicting prose?"] anchors: root
27. Root `CLAUDE.md` gains one bullet on cooperative agents, and a separate second PR lets a review defer a gap without asking when its counted use is zero and its gate guards only against honest mistakes. [engineer-verified: "Yes"] anchors: root
28. #1704 moved the cooperative-agent statement out of root `CLAUDE.md` into `.claude/rules/hook-conventions.md`, which loads only once a hook file is read. [verified: #1704's diff; the `paths:` list of `.claude/rules/hook-conventions.md`] anchors: row27
29. Parity under Cursor needs no new planning text. A gate registered in the harness's `settings.json` with neither a delivered arm nor a parity exception fails a test, and an exception that drops a gate already goes to the engineer. [verified: `claude/.claude/hooks/tests/test_cursor_adapter_gate_matrix_arms.py:449-452`; `docs/cursor-adapter.md:237`] anchors: row26 — superseded by row31: the test as the reason that no gate needs new planning text
30. For a gap in a gate that a cooperative agent can hit, the project layer of `/code-review` says "never DEFER it", which overrides the deferral in row 7 even when the counted use is zero. The second PR in row 27 narrows that. [verified: `.claude/skills/code-review-claude-config/SKILL.md:64`] anchors: row7
31. The test in row 29 reads only `claude/.claude/settings.json`, and checks only that each gate registered there has an arm or an exception. It covers neither a plugin's gate nor a later change to a gate that already has an arm. This plan adds no text for those two cases, because the planning text left its scope (row 26). [verified: `claude/.claude/hooks/tests/_cursor_payloads.py:73-80`; `claude/.claude/hooks/tests/test_cursor_adapter_gate_matrix_arms.py:441-452`] anchors: row26
32. Dropped form of the cooperative-agents bullet (code-review round 2): a sentence telling the reader to design and review a gate "to catch a step an agent forgets or skips, not evasion or a forged marker". It set no limit by tier, although `enforce-marker-script-shape.sh`, an `untrusted-input` gate, denies marker writes from agents that cannot have run the review. It also left out gates that stop a wrong action, such as an accidental read of a secret. [verified: `claude/.claude/hooks/enforce-marker-script-shape.sh:3-8`; `docs/hooks.md:80`, `:90`; `.claude/rules/hook-conventions.md` § "Hook threat model"] anchors: row27
33. The cooperative-agents bullet states the default and sends the reader to `.claude/rules/hook-conventions.md` § "Hook threat model". It does not name a forged marker, and those words come back if agents raise marker forging again. [engineer-verified: "Use the shorter text (Recommended)"] anchors: root
34. The Cursor test modes bullet also cancels the runs that existing plans already list under `agent -p --force` or the IDE's Run Everything, in the wording this plan now gives. [engineer-verified: "Cancel them all (Recommended)"] anchors: root
35. `.claude/plans/cursor-adapter-phase5a-4.md` lists one check under each cancelled mode, and a `paths:` entry for `.claude/plans/cursor-adapter.md` alone does not load the rule with it. The wider entry is this plan's choice, not the engineer's. [verified: `.claude/plans/cursor-adapter-phase5a-4.md:812`, `:816`] anchors: row34
36. The wider `paths:` entry in `.claude/rules/cursor-adapter-parity.md` stays in this plan's scope. [engineer-verified: "Keep the wider path (Recommended)"] anchors: root

One PR carries every edit in this plan. The edits are small, share one kind of review and depend on nothing unmerged.

## Critical files

One `code-writer` dispatch makes every edit. The verification command is the first one under Verification.

- `.claude/rules/cursor-adapter-parity.md`: two sentences, a new section and one wider `paths:` entry.
- `CLAUDE.md`: two bullets.
- `SECURITY.md`: one paragraph.
- `claude/.claude/CLAUDE.md`: two bullets reworded, three sentences cut. Keep the new sentences on the same line as "NEVER route around a denial." `claude/.claude/hooks/tests/test_global_claude_md_groups.py` pins that sentence to one Agent Core line, so the test then needs no edit.
- `docs/design-decisions/code-writer-comment-reread-not-adopted.md`: new, in the format `.claude/rules/design-decisions.md` sets.

Projected diff: about 40 changed lines.

## Verification

1. Run the tests picked for the changed files, with the output sent to a log file in a fresh temporary directory: `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py`. It exits 0. (anchors: row1, row15)
2. `wc -c claude/.claude/CLAUDE.md` prints 31,872 or less, and `grep -c "If the review finds issues" claude/.claude/CLAUDE.md` prints 0. (anchors: row1)
3. Each new citation resolves, so each command below prints one line (anchors: row5, row10, row33). This step is needed because the citation scan covers neither root `CLAUDE.md` nor `.claude/rules/`.
   - `grep -n '^## Out of scope$' SECURITY.md`
   - `grep -n '^## Hook threat model$' .claude/rules/hook-conventions.md`
   - `grep -n '^## Conversation transcripts$' docs/cursor-adapter.md`
4. Read the branch's whole diff for a home-directory path, a memory-store path, a session id or a private project name. There is none. (anchors: root)

## Out of scope

- **Existing protections against other local accounts.** The installer's permission narrowing and the hooks' and scripts' own checks stay as they are (row 21), and the new instruction bars removing one.
- **The shipped Cursor self-protection gate.** It stays. The new sentence bars widening it, except to cover a file-writing tool that Cursor adds or renames.
- **The prototype's API findings.** The plan they were meant to feed has merged in #1810 and #1816. #1825's draft record already carries the one that bears on its decision, that a mod's own process calls can skip `PreToolUse` hooks. Whether the rest belong there is for the session that owns that branch.
- **Deferring gate gaps with no counted use.** The second PR in row 27 makes that change.
- **Trimming the `code-review` skill.** That is a separate pass.
- **Retiring the memory copies.** Each one needs its own approval.
  - A copy whose rule this PR adds to the repository waits for the merge, the cooperative-agents copy included.
  - The copy for measure before guarding waits for the second PR (row 30).
  - The copy for cutting before adding is kept for now, because a finding on settled text still cannot get a simpler fix (`claude-skills/skills/code-review/parts/DISPOSITION.md:55-59`).
  - The copies for proportionate reviewer fixes and the gate prototype findings need not wait, because nothing in this PR changes what covers them.
