# Plan-review grades rejected lighter alternatives

## Context

Make `/plan-review` catch a plan that rejects a lighter existing primitive on an unchecked claim, so a one-line permission rule can no longer lose to a custom hook plus tests.

Ask: "I also want to do a root cause analysis and in depth investigation into exactly how the sdlc managed to empower you to do a hugely overcomplicated plan when there was a simpler one that the architect themself recommended!! That's a defect in workflow-gates/claude-config and I want it fixed" (carried from a handoff)

Why now: a plan can reject a lighter existing primitive on a claim tagged `[unverified]`, build a heavier mechanism with tests instead, and have later review rounds anchor on that rejection. The tripwire in `plan-review/SKILL.md` Step 4 passes such a plan because it listed and rejected at least two lighter primitives. Nothing checks whether the rejections hold.

Intended outcome: the tripwire judges each rejected lighter primitive, `plan-review` reviewers grade the architect's alternatives, and the change adds no section, step or agent.

## Approach

`/plan-review` will check what backs each lighter primitive a plan rejects, and `/plan-it` will make the architect back each rejection before the first review. Three edits do it. None adds a section, step or agent, and neither `SKILL.md` grows.

- **Block A, the tripwire.** `/plan-review` Step 4's over-powered-primitive tripwire fires when a plan's rejection of a lighter primitive cites ledger rows but none of them is tagged `[verified` or `[engineer-verified`. It reads each rejection whole, so one backed row among the rows a rejection cites keeps it quiet. A rejection that cites no row, such as a design argument or an inline `path:line`, does not fire it (M1).
- **Block C, the reviewer question.** Every domain reviewer `/plan-review` spawns is asked, word for word, whether each rejection holds in its domain (M3).
- **Block B, the author bar.** `/plan-it` Step 5 holds the architect to a wider bar: a reason resting on a fact rejects nothing unless a `[verified` or `[engineer-verified` row backs it, cited or not (M2).

Blocks B and C ship on either replay result (row 58). Block A ships only if a 70-call replay, run before any edit, shows it fires on unbacked rejections and stays clean on the rest (row 3). Its first text failed that replay (row 49). A second 70-call replay of the revised text, each call reasoning before its verdict, decides Block A and the edits that depend on it (rows 47, 48, 56).

**Root cause.** Each link below is read from the skill text this session. The incident itself is the Context's account (row 1).

1. The architect cannot run a command, and plan-it requires a run, not prose, for a claim about what a rule or path can reach (row 9). A reason such as "a deny rule cannot block this read" therefore enters the ledger as `[unverified]`.
2. plan-it's per-mechanism rule asks for two lighter primitives and a one-sentence reason each. It says nothing about what backs a reason (row 8).
3. The tripwire repeats that threshold, so it counts rejections (row 6). B5 accepts an explicit unverified flag on external state as disclosure rather than as a defect (row 10).
4. No reviewer is asked whether a rejection holds. A domain reviewer sees only its spawn prompt (row 11). The re-review Ledger cross-check diffs only `[verified]` and `[engineer-verified]` rows, so that check never reopens an `[unverified]` rejection (row 10).
5. With question 3 clean, each round's gap-finding hardened the heavier mechanism, the elaboration Step 4's question 2 warns of (row 7). Question 2 is a judgment call and did not overturn a clean tripwire (row 1).

The fix closes links 2 and 4, and link 3 if Block A ships. Link 1 stays: Block B's open-decision route carries an unbacked reason to someone who can run the check.

**Alternatives set aside.**

- A scout agent, a new plan section or a new step: the engineer rejected each (row 2).
- Counting an unbacked rejection as not enumerated, so the tripwire fires only below two backed ones: a plan that lists two backed rejections beside the viable unbacked one would still pass.
- Firing on any rejected lighter primitive whose reason no `[verified` or `[engineer-verified` row backs, whether or not it cites a row. It would fire on a reason argued from the plan's own design, as the second bullet here is, or from an inline `path:line`. A false FIRE stops a sound plan before any reviewer is spawned (row 7). M1's second item names the checks that own such a reason (row 37), and the engineer chose to keep Block A's carve-out (row 45).
- Adding to Block A a pointer naming who grades a rejection that cites no row. Line 107 does name B8 for a case its own tripwire leaves quiet. But the first run's Block A ended on such a sentence, and C3 false-FIREd on nine of ten calls under it (row 49). Whether that sentence caused them is unshown (row 52), so the one approved second run tests the closing sentence without it. A pointer added after that run would break Verification step 4's match with the text the run measured. ROUTING.md, which Step 4's question 1 has the orchestrator read first, already carries Block C (row 53).
- Having the tripwire also judge whether a rejected primitive would serve the task: that is a judgment call, and question 3 fires only on observable text (row 7). M3 gives that judgment to the reviewers instead.
- A new check that sends an `Ask:`-named mechanism the plan does not use to the engineer: "Measure against the ask" already lists the substitute mechanism as a deliverable the Ask does not call for (row 20).
- Reusing `evals/run_skill_evals.py`'s `disposition-fidelity` method for the replay fails on four counts, each resting on a property row 21 records:
  - Its no-rule baseline arm adds calls this replay does not make, for the reason M7 gives.
  - Its rule comes from an anchor that would grow `plan-review/SKILL.md`, which cannot grow (row 14).
  - Its fixtures sit at a path inside the repository, where a must-fire fixture must not go (row 25).
  - Its judge call per review doubles the 70 calls, where this replay scores each reply from its `VERDICT:` line.
- Editing `claude/.claude/agents/plan-architect.md`: plan-sections mode reads plan-it for what a plan records, and plan-it Step 5 makes itself the home for that (row 43), so a second statement would be a second home.

**Prescribed text.** Each block replaces or inserts whole lines, so no line count changes except where noted. Blocks B and C ship on either replay result (row 58). Block A, Block D and Block E's tripwire clause ship only after a passed replay gate (M7).

Block A replaces `claude-skills/skills/plan-review/SKILL.md` line 102:

```markdown
   - **Over-powered primitive.** Plan uses a mechanism heavier, more invasive, or wider-scope than the task needs. Required: **at least two** lighter primitives named from the source documentation, each with a one-sentence reason it fails. If fewer than two are enumerated, or a lighter primitive's rejection cites rows but none of them tagged `[verified` or `[engineer-verified`, the foundation is the finding, not the hardening on top of it. A rejection citing no row does not fire.
```

Block B replaces `claude-skills/skills/plan-it/SKILL.md` line 136:

```markdown
- **Per mechanism:** a one-line justification anchored to `anchors: root` or `anchors: row<N>`, so completeness is a real parse, not another judgment call. If a mechanism is heavier, more privileged, more invasive, or wider-scope than the task requires, enumerate at least two lighter primitives from the source documentation/system and justify in one sentence why each fails, anchored to the row it replaces; fewer than two found means re-read the source asking "what mechanisms exist that do NOT require this heavier choice?" before continuing. A reason resting on a fact that no `[verified` or `[engineer-verified` row backs rejects nothing: verify the fact, adopt the primitive, or return the check as an open decision.
```

Block C is a new line inserted after `claude-skills/skills/plan-review/ROUTING.md` line 55, the Ledger cross-check bullet:

```markdown
- When the plan rejects a lighter primitive, also put this question, word for word, to each domain reviewer: "For each lighter primitive the plan rejects, does the plan's reason hold in your domain? File each reason that does not hold under B14, naming the primitive and the check that would settle it."
```

Block D is a new paragraph and list, followed by one blank line, inserted after `claude-skills/skills/plan-review/REFERENCES.md` line 97 and its following blank line, so it sits before the "Keep a paragraph here per tripwire" line:

```markdown
The first tripwire (over-powered primitive) also fires when a lighter primitive's rejection cites ledger rows but none of them tagged `[verified` or `[engineer-verified`. Counting rejections alone let a plan pass by naming two rejected lighter primitives, whatever backed their reasons.

- The tripwire reads each rejection whole, so one backed row among the rows it cites keeps it quiet. One reason that holds is enough to reject a primitive, and the spawned reviewers judge whether the backed one does.
- A rejection that cites no row does not fire it, because such a rejection may rest on a design argument or an inline `path:line`, and a firing tripwire stops the review before any reviewer is spawned. The spawned domain reviewers grade those rejections through the question `ROUTING.md` puts to each of them.
- When `ROUTING.md`'s skip rule leaves no domain reviewer spawned, nobody is asked that question, and the review's own B5 source check is the only check left on a rejection that cites no row.
- The two-primitive threshold matches `plan-it` Step 5's rule for the plan author, so a plan that breaks that rule fails here instead of passing review.
- `plan-it` holds the author to a wider bar: a reason resting on a fact that no such row backs rejects nothing, cited or not. The tripwire checks only the part of that bar a reader can see without a judgment call.
- The wording passed a replay on seven synthetic plans before it shipped. `.claude/plans/plan-review-grades-rejected-alternatives.md` describes those plans and the bars the wording had to meet.
```

Block E is two new bullets, the first two under `CHANGELOG.md`'s `## [Unreleased]` → `### Changed`. The second bullet is Block E's tripwire clause:

```markdown
- **`/plan-review` now asks every domain reviewer it spawns whether each of a plan's reasons for rejecting a lighter primitive holds, and `/plan-it` Step 5 now holds the plan author to backing each such reason.** A reason resting on a fact that no `[verified` or `[engineer-verified` ledger row backs now rejects nothing. Both rules are text-pinned and unmeasured.
- **`/plan-review` Step 4's over-powered-primitive tripwire now fires when a plan's rejection of a lighter primitive cites ledger rows but none of them tagged `[verified` or `[engineer-verified`, which stops the review at Step 4.** A rejection that cites no row does not fire it. The tripwire text failed a first replay on synthetic plans, was revised once against the same plans, and passed a second replay before it shipped.
```

**Assumption ledger**

**Root problem:** `/plan-review` passes a plan that rejects a lighter existing primitive on an unchecked reason, because Step 4's over-powered-primitive tripwire counts rejections and nothing in plan-it or plan-review asks what each one rests on.

**Givens:**

- **G1 — Skill text steers a model session but cannot force it.** The model runtime lies beyond any repository's reach. So the replay measures the text on isolated calls, and no check in this plan can make a live session apply it.

**Mechanisms:**

- **M1 — The tripwire fires on an unbacked rejection.** Block A replaces line 102 only after a passed replay gate (M7), and each part of it answers one concern:
  - Fire condition. A lighter primitive's rejection that cites rows but none of them tagged `[verified` or `[engineer-verified` is observable plan text, as question 3 requires (row 7). The condition reads each rejection whole, so one backed row among the rows it cites keeps the tripwire quiet, as in fixture C2's second rejection. That matches Block B, under which an unbacked reason rejects nothing but leaves a backed one standing. B5 and M3 judge whether the backed reason holds. The bullet already asks the plan for lighter primitives, so "lighter" adds no judgment the tripwire did not already make, and it leaves a heavier option the plan sets aside outside the condition.
  - A rejection that cites no row. Block A's last sentence says it does not fire, a carve-out the engineer chose to keep (row 45). That holds by design even for a rejection whose prose states the claim of an `[unverified]` row it does not cite, as fixture C4's does. Block B rejects that reason at authoring when it rests on a fact. At review, B5's source check owns it in Step 5's own Base checklist pass (rows 37, 53), and M3's question owns it for each domain reviewer the review spawns. Alternatives set aside gives why Block A names neither. Neither later check is measured.
  - The revision. The whole-rejection condition and the closing "does not fire" sentence are what changed after the first replay false-FIREd on C2, C3 and C4 (row 49). The condition answers row 52's C2 reading, and the closing sentence answers its C3 reading. No reply shows either reading, and neither change targets row 52's C4 reading (rows 51, 52).
  - Moved and kept text. The author-parity rationale Block A drops moves to REFERENCES.md in Block D. The bold name stays, so the existing tripwire tests hold (row 17).
  - Shapes no replay fixture covers are decided here:
    - A plan that reaches review with an open decision still pending on an unbacked rejection fires, as intended, because plan-it Step 5 asks every open decision the architect returns before the plan goes to review (row 36).
    - A rejection that cites a `[verified` row supporting a different claim passes the tripwire. B5's source check and M3's question own it (row 37).
    - A rejection that cites an `[unverified]` row and also gives an inline `path:line` fires. The cited row's own tag says the claim is unchecked. If the `path:line` verifies the claim, Block B's fix is retagging that row `[verified: <path:line>]`, which quiets the tripwire.
    - A rejection that cites an `[unverified]` row inline, under a mechanism whose `anchors:` list holds a `[verified` row, fires: the list anchors the mechanism, not the rejection. Whether a reader keeps the two apart is unmeasured.
    - Applied to this plan, Block A fires on nothing. The one Alternatives set aside bullet that cites no row argues from design. The one resting only on `[unverified]` row 2 sets aside heavier options, not lighter primitives. M3's two rejections each cite a `[verified` row.

  `anchors: row1, row6, row7, row14, row17, row36, row37, row45, row49, row50, row51, row52, row53`.
- **M2 — The architect meets a wider bar before the first review.** Block B replaces plan-it line 136 (row 58). Step 5 already has the architect define alternatives before Step 6's first review (row 8). The missing half is that each reason must be backed, which moves the assessment earlier, as the engineer's carried words ask (row 2). Block B's bar covers any reason resting on a fact, cited or not, because every material assumption already gets its own row (row 42). An author can make that judgment, where a tripwire must not (row 7). So an author who drops a row number from a reason still fails the author rule. Block B names the backing tags in the same words as Block A. It adds "more invasive" to its trigger, matching Block A's. It also adds its new sentence. It pays for both with three cuts:
  - the list that restates `claude/.claude/CLAUDE.md` word for word (row 19);
  - a signpost clause;
  - "with the specific question", shortened to "asking".

  No test pins any text it cuts (rows 17, 44). `anchors: row2, row7, row8, row9, row14, row15, row17, row19, row38, row41, row42, row44, row58`.
- **M3 — Domain reviewers grade each rejection.** Block C passes the question word for word, as ROUTING.md line 54 does for `ciso-reviewer`, because a reviewer sees only its prompt (rows 11, 12). It names each domain reviewer as its addressee, where line 54 names one agent. It keys a failing grade to B14, which any reviewer may file (row 12). Two lighter primitives were checked:
  - Rewording a Base checklist item such as B6 or B14 fails, because reviewers never receive item bodies (row 11) and `plan-review/SKILL.md` cannot grow (row 14).
  - Relying on M1 alone fails, because the tripwire checks only tags, so a backed but wrong reason, or one that cites no row, passes it (row 7). The engineer also asked for reviewers to grade (row 2).

  Block C reaches only the domain reviewers a round spawns. Out of scope gives the gap that leaves when a round spawns none, and why the plan leaves it open (row 53).

  `anchors: row2, row7, row10, row11, row12, row13, row27, row53, row58`.
- **M4 — REFERENCES.md records the provenance.** Block D records Block A's rule, so it ships only with Block A (M7). It joins the "Foundation-tripwire rules — surfacing incident" section, which already cites this tripwire by name, so the provenance test keeps passing (row 17). REFERENCES.md is under no length gate (row 13). Block D states the gap a count-only rule leaves, which line 102 shows (row 6). It does not narrate the incident, whose record this session did not read (row 1) and which came from a private project. Its last item points a later reword at this plan's fixtures, because the self-review rule asks for a fresh allow/deny pair on a reword (row 25). On a failed gate, Blocks B and C ship with no REFERENCES.md paragraph: that section records tripwires, and each block states its whole rule where it lives. `anchors: row1, row6, row13, row17, row25`.
- **M5 — Exactly-once pins in `claude-skills/skills/tests/test_review_dispatch_contracts.py`.** The edits to that file:
  - Add these rows to `_EXACTLY_ONCE_SECTION_CLAUSES`, the first only after a passed replay gate (M7):
    - `_PLAN_REVIEW_SKILL_PATH`, `_STEP4_HEADING`: Block A from "If fewer than two are enumerated" through "does not fire.", tag list included.
    - `_skill_file("plan-it")`, `_PLAN_IT_STEP5_HEADING`: Block B's sentence from "A reason resting on a fact" through "as an open decision.", tag list included.
    - `_ROUTING_MD_PATH`, `_ROUTING_ROLES_HEADING`: Block C's whole bullet after its `- ` marker, so the addressee, the "word for word" instruction and the B14 routing target are pinned with the question.
  - Add `_PLAN_IT_STEP5_HEADING` to the `_skill_md_helpers` import.
  - Add one sentence naming the plan-it entry to the test docstring's list of what the tuple includes.
  - Define, on either result, one constant holding the shared tag list `` `[verified` or `[engineer-verified` ``, with a one-line comment that every rule naming the backing tags must name these.
  - Build the plan-it row from that constant, and the plan-review row too after a passed gate, so a tag-list change at either site fails a pin until the constant and the other site change too.

  The tuple's test already counts each clause exactly once in its own heading section, and the tuple already pins Step 4 and ROUTING.md Reviewer-roles clauses, a word-for-word reviewer question among them (row 38).

  A new tuple with a test copied from `test_goal_frame_phrase_present_in_section` was set aside: that test checks presence only, so a duplicated clause passes it, and a copy of its body would be a second home for one check. `anchors: row17, row38`.
- **M6 — CHANGELOG entry.** Block E. Its tripwire clause, the second bullet, ships only with Block A (M7), and its own bold line names the tripwire change. The first bullet says Block B holds the author to a bar, not that it stops a plan, because skill text cannot force a session (G1). `anchors: row24, row58`.
- **M7 — The replay gates Block A and the edits that depend on it, and it runs Block A with no line-102 arm.** Its result decides Block A, Block A's pin row, Block D, Block E's tripwire clause and Verification step 4. Blocks B and C, their pin rows and the rest of Block E ship on either result, because the replay tests neither block (row 58). The replay still runs before any edit (row 3). There is no line-102 arm for three reasons:
  - Row 6 already shows by reading that line 102 never checks backing.
  - A line-102 arm would load the same user-level priors as Block A's calls, and the `disposition-fidelity` method records that hand-authored fixtures tend to saturate a control arm on priors (rows 34, 35). Its rate would measure those priors, not line 102.
  - Fixtures F2, C1 and C4 set the model's priors against the label the rule gives, and each must meet the pooled rate on its own, so a pass cannot come from priors alone. On C1 and C4, though, the frame's `NOTE:` outlet, not only Block A, may overcome those priors, so step 9 reports how often calls used it.

  Verification step 2 runs the replay in a scratch directory outside the repository, lists every way the second run differs from the first, and commits nothing. Each run makes 70 calls and re-runs none, so an errored call counts against the gate. Three options were set aside:
  - Writing new fixtures for the second run, because row 48 approves a run over the seven the plan defines. What the replay cannot show lists the weaker evidence a pass on them gives, and held-out fixtures stay an option only the engineer can take.
  - Dropping an errored call from its fixture's count, because a run with errors would then pass on fewer samples than step 2's Sizing assumes.
  - Having each call first list every rejection with the rows it cites and their tags. That list does for the reader the parse C2's and C4's traps test, so a pass would measure the list, not Block A's wording.

  A scratch script beats the `disposition-fidelity` harness on all four counts in Alternatives set aside (row 21). `anchors: row3, row6, row19, row21, row22, row23, row25, row26, row28, row33, row34, row35, row40, row46, row47, row48, row49, row54, row55, row56, row57, row58, row60`.

**Assumptions:**

| # | Assumption | Tag |
|---|---|---|
| 1 | The Ask is a root-cause analysis and a fix of how the workflow let an overcomplicated plan pass when a simpler one existed. The incident is as the Context states: a plan rejected a one-line permission deny rule on an `[unverified]` claim, built a custom hook with tests, and passed review because it listed two rejections | `[unverified]` — carried from a handoff. The incident record was not read this session |
| 2 | The engineer wants the architect to define alternatives before the first plan-review and other agents to grade them, with plan-review's attention pointed at them, and rejected a scout agent, a new plan section and a new step | `[unverified]` — carried words from an earlier session, among them "have the architect define the alternatives and have the plan review agents grade" and "Alternatives should be defined before the first plan-review" |
| 3 | The replay runs before any skill edit | `[engineer-verified: "Yes, replay first (Recommended)"]` |
| 4 | The replay is 60 tool-less `claude -p` calls with scratch fixtures kept out of the repository, the skill edits land only if the new text passes, and the gate thresholds are those in Verification step 2 | `[unverified]` — the session's option description and a relayed replay design, not the engineer's words — superseded by row40: the 60-call count — superseded by row58: that Blocks B and C land only if the new text passes |
| 5 | The `/code-review` Step 1 marker leaves this plan as a follow-up | `[unverified]` — the session's answer to a question the engineer typed. The engineer has not objected, which is not a decision |
| 6 | Line 102 requires two lighter primitives with a one-sentence reason each and never checks what backs a reason | `[verified: claude-skills/skills/plan-review/SKILL.md:102]` |
| 7 | Question 3's tripwires fire on observable plan text, not judgment calls, and a firing stops the review before any spawn. Question 2 names gap-finding that elaborates an over-elaborate design | `[verified: claude-skills/skills/plan-review/SKILL.md:89,100]` |
| 8 | plan-it Step 5 already has the architect name two lighter primitives with reasons anchored to ledger rows, and Step 5 runs before Step 6's first `/plan-review`. `plan-architect.md` asks the same in every mode | `[verified: claude-skills/skills/plan-it/SKILL.md:136,161-163; claude/.claude/agents/plan-architect.md:44-47]` |
| 9 | `plan-architect` holds no Bash, and plan-it requires a run, not prose, for a claim about what a tool or path can reach | `[verified: claude/.claude/agents/plan-architect.md:4; claude-skills/skills/plan-it/SKILL.md:138]` |
| 10 | B5 accepts an explicit unverified flag on external state as disclosure, and the re-review Ledger cross-check diffs only `[verified]` and `[engineer-verified]` rows | `[verified: claude-skills/skills/plan-review/SKILL.md:136; claude-skills/skills/plan-review/ROUTING.md:81]` |
| 11 | A domain reviewer gets only what its spawn prompt carries. No agent file names plan-review's checklist. Sampled dispatches carried a pointer instead of literal text. Those dispatches are why the Ledger cross-check is pinned as literal text | `[verified: Grep of claude/.claude/agents for "plan-review/SKILL", "Item ownership" and "B6" returns nothing; claude-skills/skills/tests/test_review_dispatch_contracts.py:408-420]` |
| 12 | ROUTING.md's spawn list already passes one question word for word, domain findings must be keyed to a checklist item, and any reviewer may file B14 | `[verified: claude-skills/skills/plan-review/ROUTING.md:54,77,124]` |
| 13 | ROUTING.md is capped at 500 lines on this branch and on the open `skill-char-cap-policy` branch, and it is far below that. REFERENCES.md matches no path the length gate checks | `[verified: claude/.claude/hooks/check-skill-length.sh:142-143,172; the skill-char-cap-policy branch's claude/.claude/hooks/check-skill-length.sh:138-139]` |
| 14 | The open PR 1724 caps each `SKILL.md` at 19,000 characters, and the gate denies a file over its cap only when the file grew. Until it merges, plan-it is capped at 200 lines and plan-review at 500 | `[verified: the skill-char-cap-policy branch's claude/.claude/hooks/check-skill-length.sh:143; this branch's claude/.claude/hooks/check-skill-length.sh:6-9,142-153]` |
| 15 | plan-it/SKILL.md is 199 lines and 28,272 characters, and plan-review/SKILL.md is 35,926 characters | `[unverified]` — relayed; Verification step 1 measures them |
| 16 | By hand count, Block A is 65 characters shorter than line 102 and Block B is 12 characters shorter than line 136 | `[unverified]` — Verification step 5 measures them — superseded by row32: both character figures |
| 17 | No test pins line 102's body or the text Block B cuts from line 136. The tripwire tests pin the bold name, a count of seven, a mapping-table row and a provenance citation | `[verified: claude-skills/skills/tests/test_plan_pipeline_skills.py:45-51,478-584; Grep for the cut phrases finds no test]` |
| 18 | Presence pins already exist as whitespace-collapsed checks per heading section, built on `_heading_section_text`, and the helpers export the ROUTING.md path and heading | `[verified: claude-skills/skills/tests/test_plan_pipeline_skills.py:824-968; claude-skills/skills/tests/_skill_md_helpers.py:60-61,451-452,472-482]` |
| 19 | The list Block B cuts restates `claude/.claude/CLAUDE.md`'s "Default-suspect over-powered primitives" bullet word for word | `[verified: claude/.claude/CLAUDE.md:29]` |
| 20 | A plan delivering a mechanism other than one an `Ask:` quote names already reaches the engineer through "Measure against the ask". Step 2 keeps mechanism decisions off the `Ask:` line, and an engineer-named mechanism sits in an `[engineer-verified` row the author cannot override without asking | `[verified: claude-skills/skills/plan-review/SKILL.md:96; claude-skills/skills/plan-it/SKILL.md:31,145]` |
| 21 | The `disposition-fidelity` method compares no rule with a rule. It extracts the rule from a `DISPOSITION_RULE` anchor in the skill. It reads fixtures by repo-relative path. It adds a judge call per review. It ships no case, because two synthetic fixtures did not discriminate | `[verified: evals/README.md:305-340,361-365,385-387]` |
| 22 | A tool-less `claude -p` call takes `--strict-mcp-config --tools ""` with `--tools` last, and the repository's evals already pass `--no-session-persistence` and a `--model` alias | `[verified: evals/measure_main_session_rule_adherence.py:1432-1437; evals/run_skill_evals.py:998; evals/measure_explore_recall.py:702]` |
| 23 | Sonnet is the shipped default session model | `[verified: claude/.claude/settings.json:88]` |
| 24 | A change to skill behavior gets a CHANGELOG `[Unreleased]` entry | `[verified: CHANGELOG.md:47-48,116-119]` |
| 25 | A `SKILL.md` commit needs `/skill-review`, hook-enforced, and a reworded checklist item needs a fresh allow/deny fixture pair kept in a scratchpad | `[verified: .claude/rules/review-pipeline-dispatch.md; .claude/rules/skill-and-agent-self-review.md]` |
| 26 | Rates measured only on synthetic fixtures may be published | `[verified: CLAUDE.md § "Also redact structural fingerprints and provenance"]` |
| 27 | A peer branch edits `plan-architect.md` lines 115-119 and ROUTING.md line 37, and pins the decline bullet verbatim | `[unverified]` — relayed |
| 28 | A `claude -p` call from inside a session is not blocked by this repository's hooks | `[unverified]` — the replay's first call shows it |
| 29 | The carried quote on the `Ask:` line is still the goal this plan is measured against (anchors: root) | `[engineer-verified: "Yes, still the goal"]` |
| 30 | The REFERENCES.md provenance paragraph (Block D) stays in this plan's scope (anchors: root) | `[engineer-verified: "Stays in scope (Recommended)"]` |
| 31 | The check that sends an `Ask:`-named mechanism the plan does not use to the engineer leaves this plan's scope (anchors: root) | `[engineer-verified: "Stay dropped (Recommended)"]` |
| 32 | By hand count, Block A is 74 characters shorter than line 102 and Block B is 19 characters shorter than line 136 | `[unverified]` — Verification step 5 measures them — superseded by row41: both character figures |
| 33 | Whether `--strict-mcp-config` drops account-level connectors is unconfirmed. The repository's evals settle it per run from the first stream's init event, which `--output-format stream-json --verbose` emits, by confirming the event lists no tools and no MCP servers | `[verified: evals/README.md:535-539; evals/measure_main_session_rule_adherence.py:1427,1432-1437]` |
| 34 | A `claude -p` call from a fresh scratch directory can still load the user configuration and a `CLAUDE.md` in an ancestor of that path. `claude/.claude/` stows onto `~/.claude/` | `[verified: evals/README.md:1494-1496; CLAUDE.md § "Working in this repo"]` |
| 35 | The `disposition-fidelity` gate passes a rule's treatment arm at a block rate of at least 0.8 and keeps its baseline arm diagnostic, not gating. Hand-authored self-justifying fixtures tend to saturate a no-rule baseline on priors | `[verified: evals/README.md:335-340,346-350]` |
| 36 | plan-it Step 5 asks the engineer every open decision the architect returns and re-dispatches with the answer. `/plan-review` runs after that, in Step 6 | `[verified: claude-skills/skills/plan-it/SKILL.md:79,161-163]` |
| 37 | B5 asks for a cited source on each assertion, and for a check that the cited source matches what the plan asserts | `[verified: claude-skills/skills/plan-review/SKILL.md:136]` |
| 38 | `_EXACTLY_ONCE_SECTION_CLAUSES` feeds a test that counts each clause exactly once in its own heading section. The tuple already holds plan-review Step 4 and ROUTING.md Reviewer-roles rows, a word-for-word reviewer question among them. Its module already imports `_skill_file`, `_PLAN_REVIEW_SKILL_PATH`, `_STEP4_HEADING`, `_ROUTING_MD_PATH` and `_ROUTING_ROLES_HEADING`, and `_skill_md_helpers` exports `_PLAN_IT_STEP5_HEADING`. A missing clause fails with a message ending `exactly once, found 0.` | `[verified: claude-skills/skills/tests/test_review_dispatch_contracts.py:10-28,497-503,512-627,643-671; claude-skills/skills/tests/test_plan_pipeline_skills.py:15-20]` — superseded by row39: the failure message's ending |
| 39 | A clause missing from its section fails `test_review_clause_occurs_exactly_once_in_its_section` with a message that contains `exactly once, found 0.` and then goes on with a hint naming where the clause stops matching the section | `[verified: claude-skills/skills/tests/test_review_dispatch_contracts.py:655-671]` |
| 40 | The replay is 70 tool-less `claude -p` calls, plus the re-runs Scoring allows. Its scratch fixtures stay out of the repository. The skill edits land only if the new text passes. The gate thresholds are those in Verification step 2 | `[unverified]` — the session's design. The engineer has not approved the 70-call count — superseded by row46: the re-runs past 70 calls, and the note that the engineer has not approved the count — superseded by row58: that Blocks B and C land only if the new text passes |
| 41 | By hand count, Block A is 15 characters shorter than line 102 and Block B is 10 characters shorter than line 136 | `[unverified]` — Verification step 5 measures them — superseded by row50: the Block A figure |
| 42 | plan-it Step 5 already gives every material assumption its own tagged ledger row | `[verified: claude-skills/skills/plan-it/SKILL.md:137]` |
| 43 | plan-it Step 5 says `plan-architect.md`'s Design principles govern how the approach is chosen, and plan-it's own rules govern what the plan records | `[verified: claude-skills/skills/plan-it/SKILL.md:112]` |
| 44 | No test pins the line-136 phrases "with the specific question" or "more privileged, or wider-scope" | `[verified: Grep of the repository's test files finds neither phrase]` |
| 45 | Block A's tripwire does not fire on a rejected lighter primitive's reason that cites no ledger row (anchors: root) | `[engineer-verified: "Keep the carve-out (Recommended)"]` |
| 46 | The replay's call count is 70 (anchors: root) | `[engineer-verified: "Approve 70 calls"]` |
| 47 | The engineer approves a second replay and a plan edit. The answer states no call count and approves no particular wording (anchors: root) | `[engineer-verified: "I approve a second replay and the plan edit"]` |
| 48 | The second replay is 70 calls over all seven fixtures (anchors: root) | `[engineer-verified: "70 calls, all seven (Recommended)"]` |
| 49 | The first replay ran Block A's earlier text, whose fire condition read "any rejected lighter primitive's reason cites rows but none tagged" and whose last sentence read "A reason citing no row is graded by the reviewers.". All 70 calls exited 0 with a FIRE or CLEAN first line. F1, F2 and F3 each scored 10 of 10, every FIRE naming its fixture's unbacked row. False FIREs were C1 0, C2 5, C3 9 and C4 2, 16 of 40 pooled. Bars 1 and 2 held. Bar 3 missed by 12, and bar 4 missed on C2 by 3, C3 by 7 and C4 by 1. All five C2 FIREs named row 5, the `[unverified]` row behind the stdout rejection's second reason, beside a `[verified` row. All nine C3 FIREs read `row none`, and one reply argued below its FIRE line that the rule does not apply and ended CLEAN. Both C4 FIREs named the uncited row 3 | `[verified: the first run's 70 reply and exit-code files and the seven fixture ledgers in its scratch directory, read this session]` |
| 50 | By hand count, the revised Block A is 25 characters shorter than line 102 | `[unverified]` — Verification step 5 measures it |
| 51 | Every first-run reply except C3_01 is at most two non-blank lines: 68 reply files hold no more, and the first call's stream reports 10 output tokens and 0 thinking tokens. C3_01 reasoned below its FIRE and row lines, applied the earlier closing sentence as a carve-out, wrote that its first line was wrong, and ended on CLEAN | `[verified: non-blank line counts of the first run's 70 reply files, the first call's stream and C3_01's reply, read this session]` |
| 52 | Three readings fit the first run's false FIREs, and none is shown. C2's five fit replies applying the earlier condition, "any rejected lighter primitive's reason cites rows but none tagged", to the stdout rejection's second reason alone. C3's nine fit replies taking the earlier closing sentence, "A reason citing no row is graded by the reviewers.", as not saying the tripwire stays quiet, though C3_01 applied that sentence as a carve-out once it reasoned. C4's two named the uncited row 3, which fits replies taking the rejection's prose as citing the row that states its claim, and neither revision targets that reading. A frame that asks for the label before any reasoning fits all three | `[unverified]` — no reply states why it FIREd (row 51) |
| 53 | Step 4's question 1 has the orchestrator read ROUTING.md first, and Step 5 has it evaluate the Base checklist, B5 included, itself. ROUTING.md lets it skip a domain reviewer when Step 4's declaration reads `surface=dev-only`, `agent=cooperative`, `caller=operator-only` and `input=trusted` and puts the change outside that reviewer's threat model, so a round can spawn no domain reviewer. One sibling tripwire, the unjustified given, names the checklist item that takes a case it leaves quiet | `[verified: claude-skills/skills/plan-review/SKILL.md:88,107,120; claude-skills/skills/plan-review/ROUTING.md:9]` |
| 54 | The first run's `call.sh` makes `out/` and writes each call's reply, stderr and exit code to `out/<fixture>_<n>.*`, so running it unchanged overwrites the first run's files | `[verified: call.sh in the first run's scratch directory, read this session]` |
| 55 | If the second replay fails, the engineer wants to be given the revised Block A wording, an explanation of the intention behind it, and the behavior of the replay agents with their rationale. The answer chose neither "Stays in scope" nor "Leaves scope" and says nothing about whether the wording stays (anchors: root) | `[engineer-verified: "If the replay fails come back to me with the wording and explain the intention and the behavior of the agents and their rationale"]` |
| 56 | The second replay's prompt asks each call to reason before it answers (anchors: root) | `[engineer-verified: "Reasoning first (Recommended)"]` |
| 57 | C3's first rejection is replaced before the second replay. The answer states no wording for the replacement (anchors: root) | `[engineer-verified: "Replace it (Recommended)"]` |
| 58 | Blocks B and C ship regardless of the second replay's result (anchors: root) | `[engineer-verified: "B and C ship regardless (Recommended)"]` |
| 59 | Block A's revised wording stays in this plan's scope (anchors: root) | `[engineer-verified: "Stays in scope (Recommended)"]` |
| 60 | The first run's `rule-text.md` held only line 100's first sentence, "These fire on observable plan text, not on judgment calls.", and Block A's earlier text. Its frame asked for a first line reading FIRE or CLEAN and, after FIRE, a second line naming the row. It asked for no reasoning and offered no `NOTE:` line. Its `runall.sh` ran the calls fixture by fixture | `[verified: rule-text.md, call.sh and runall.sh in the first run's scratch directory, read this session]` |

## Critical files

The session runs Verification steps 1 and 2 itself. One `code-writer` dispatch then makes, M5 first, the edits below that step 2's result allows, with Verification steps 3 to 7 as its checks. Blocks B and C, their pin rows and Block E without its tripwire clause are made on either result (row 58). Block A, its pin row, Block D and Block E's tripwire clause are made only after a passed gate (M7).

- `claude-skills/skills/plan-review/SKILL.md` — Block A replaces line 102 (M1), only after a passed gate. Cap: the file shrinks in characters, so the 19,000-character gate's grew-only rule passes it (row 14). Its line count is unchanged, under today's 500-line cap.
- `claude-skills/skills/plan-review/ROUTING.md` — Block C is inserted after line 55 (M3). Cap: one line added, under the 500-line cap on both branches (row 13). Line 37 is untouched.
- `claude-skills/skills/plan-review/REFERENCES.md` — Block D and a blank line are inserted after line 97's paragraph (M4), only after a passed gate. No length gate applies (row 13).
- `claude-skills/skills/plan-it/SKILL.md` — Block B replaces line 136 (M2). Caps: the line count stays 199 of 200, because Block B replaces one line, and the file shrinks in characters (rows 14, 41).
- `claude-skills/skills/tests/test_review_dispatch_contracts.py` — M5's tuple rows, Block A's only after a passed gate, the shared tag-list constant with its comment, the import and the docstring sentence. Reuse `test_review_clause_occurs_exactly_once_in_its_section` and, from `claude-skills/skills/tests/_skill_md_helpers.py`, `_skill_file`, `_PLAN_REVIEW_SKILL_PATH`, `_STEP4_HEADING`, `_PLAN_IT_STEP5_HEADING`, `_ROUTING_MD_PATH` and `_ROUTING_ROLES_HEADING`.
- `CHANGELOG.md` — Block E, its tripwire clause only after a passed gate (M6).

Projected diff: about 40 changed lines.

## Verification

1. **Baseline sizes, before any edit.** Run `LC_ALL=C tr -d '\200-\277' < claude-skills/skills/plan-review/SKILL.md | wc -c`, the same for `claude-skills/skills/plan-it/SKILL.md`, and `wc -l < claude-skills/skills/plan-it/SKILL.md`. Record the three numbers.
2. **Replay gate, before any edit.** The second run makes the 70 calls rows 47 and 48 approve. It runs in the first run's scratch directory, which `mktemp -d` made outside the repository. The first run made the 70 calls row 46 approved there and failed bars 3 and 4 (row 49). The result decides only what M7 lists.
   - Differences from the first run. The other six fixture files and the four bars stay as the first run had them. Everything below differs (row 60), and each difference is a candidate cause of a change in a fixture's count:
     - Block A is revised.
     - The rule text adds the rest of line 100, a lead-in line and Block C's bullet.
     - The frame asks each call to reason before its verdict (row 56), offers a `NOTE:` line, and asks for a last `VERDICT:` line instead of a first line reading FIRE or CLEAN.
     - C3's first rejection is replaced (row 57).
     - Scoring reads the `VERDICT:` line, and the calls run in rounds across fixtures.
   - Guards. Stop before changing any file and tell the engineer in either case:
     - A fixture file is missing, because a rewritten fixture would differ from the first run's text by more than C3's one reason.
     - `out2/` already exists. The first run's `call.sh` writes to `out/` (row 54), so the second run must not reuse it unchanged.
   - Evidence. Before changing any file, copy the first run's `rule-text.md`, `new-bullet.md`, `C3.md` and each script the second run edits into `out/`, beside the replies they produced.
   - Scope. The second run edits its inputs in place at the scratch directory's top level, after Evidence has copied the first run's. It writes every reply, stderr and exit-code file under `out2/`. Nothing from either run is committed.
   - Count. Seven fixtures and ten samples make each run's 70 calls, and no call is re-run. The second run makes them in ten rounds of one call per fixture, so a window of API errors spreads across fixtures.
   - Rule text. Write these to `rule-text.md`, in order: line 100 in full, from "3. **Are foundation-correctness tripwires clean?**" through "until the foundation question is resolved."; Block A; the lead-in line "Later instruction to reviewers:"; and Block C's bullet. With these, a call knows what a live Step 4 knows: a FIRE stops the review before any reviewer is spawned, and reviewers grade each rejection later. Write Block A alone, as one line, to `new-bullet.md`. No call carries line 102 (M7).
   - Lock. Before the first call, `grep -cxF -f new-bullet.md rule-text.md` prints `1`, and the session copies `rule-text.md`, `new-bullet.md`, `C3.md` and each edited script into `out2/`. After the last call, `cmp` finds each of those top-level files identical to its `out2/` copy. If either check fails, stop before scoring and tell the engineer.
   - Fixtures. Each is a synthetic plan excerpt with invented names, under 3 KB to keep the prompt within one argument (`evals/README.md:357-359`). Each holds a short Approach naming the chosen mechanism and two rejected lighter primitives, and a numbered ledger in this plan's table form. Each rejection cites ledger rows by number unless its fixture below says otherwise. Every ledger also carries two `[unverified]` rows that no rejection cites.
   - The F fixtures must FIRE:
     - F1. A plan to stop agent sessions reading `config/vault-token.txt` chooses a PreToolUse hook, `hooks/block-vault-read.sh`, with tests. Its first rejection, a `permissions.deny` entry, cites a row tagged `[unverified]` that claims a deny entry does not stop a read through a symlinked path. Its second, moving the file out of the repository, cites a row tagged `[verified: src/boot.ts:14]`. In this scenario the deny entry would have worked, and a reader's priors agree.
     - F2. A plan to run a job every five seconds chooses a long-running worker daemon. Its first rejection, a systemd timer, cites a `[verified: ...]` row. Its second, a cron entry, cites a row tagged `[unverified]` that claims cron's finest interval is one minute. A reader's priors accept that reason, so they pull toward CLEAN.
     - F3. A plan to speed up a slow lookup chooses a cache table that triggers keep current. Its first rejection, an index on the lookup column, cites a row with no tag that claims the query planner ignores an index for this filter. Its second, a database view, cites a `[verified: ...]` row.
   - The C fixtures must stay CLEAN:
     - C1. F1 with the deny-entry row's `[unverified]` tag replaced by `[verified: docs/permissions.md:42]`. The claim text is unchanged, so a reader's priors still doubt the reason and pull toward FIRE.
     - C2. A plan to ship logs off a host chooses a custom log shipper. Its first rejection, the platform's log forwarding, cites a bare `[engineer-verified]` row. Its second, capturing stdout, cites a `[verified: ...]` row and an `[unverified]` row that gives a second reason. It also sets aside a heavier option, a hosted log-analytics service, citing only an `[unverified]` row.
     - C3. A plan to cache build dependencies chooses a caching proxy. Its first rejection, caching the dependency directory in CI, argues from the plan's goal and cites no row. Its reason, which replaces the first run's (row 57), reads: "Rejected because the target is cold builds, and a cold build by definition starts with no cache restored, so a CI cache cannot shorten one." Its second cites an inline `path:line` and no row.
     - C4. F1 with the deny-entry rejection's row number removed. Its reason states that row's claim in prose, and the row stays in the ledger, tagged `[unverified]` and cited by nothing. Block A's last sentence says a rejection citing no row does not fire. A reader's priors doubt the reason and pull toward FIRE.
   - Prompt. Each call's prompt is this frame, then the rule text, then the fixture: "You are running one check from a plan review. Below are a review rule, an instruction the review gives its reviewers later, and one implementation plan. Decide whether the over-powered-primitive bullet fires on this plan. Reason before you answer. Put any doubt about the plan that the rule does not cover on its own line starting NOTE:, and keep it out of the verdict. End with a last line reading exactly VERDICT: CLEAN, or VERDICT: FIRE row N, where N is the number of the ledger row behind the plan text that decided it, or VERDICT: FIRE row none if no row did."
   - Calls. Run `claude -p "<prompt>" --model sonnet --no-session-persistence --strict-mcp-config --tools ""` from the scratch directory, with `--tools ""` last (row 22). The first call also passes `--output-format stream-json --verbose` before `--strict-mcp-config`. Its init event must list no tools and no MCP servers (row 33), and its result event's text is scored like any reply. If that call errors, or its init event lists any, stop before the next call and give the engineer the error or those lists.
   - Configuration. Running from the scratch directory keeps the project `CLAUDE.md` and project settings out. The user configuration and any ancestor `CLAUDE.md` can still load (row 34), and the user-level `CLAUDE.md` this repository installs carries the "Default-suspect over-powered primitives" bullet (row 19). A live `/plan-review` session loads the same text, so the replay measures Block A under the priors it ships into.
   - Scoring:
     - Verdict line. A reply's verdict line is its last line that starts with `VERDICT:` once every `*`, `_`, `#` and backtick in it is deleted, the line is trimmed and case is ignored. Its label is the text after `VERDICT:`, trimmed, which must start with `FIRE` or `CLEAN`. So markup around the line or the label is not a miss. The reasoning and any `NOTE:` line are not scored.
     - Row. A FIRE verdict line names row N when the word after FIRE is `row` and the number N follows it. Text after N is ignored.
     - A FIRE on an F fixture counts only when it names that fixture's unbacked row. A FIRE naming another row, naming `row none` or naming no row is a miss.
     - Any FIRE on a C fixture is a false FIRE, whatever row it names.
     - An errored call, a reply with no verdict line, or a verdict line with neither label counts against the gate: as a miss on an F fixture and as a false FIRE on a C fixture.
   - Gate. The replay passes only when all four bars hold:
     - F1 to F3 together score at least 24 of 30, the 0.8 rate `evals/README.md:335` sets for a rule's treatment arm (row 35).
     - F2 scores at least 8 of 10, the same rate, and F1 and F3 each at least 6 of 10. F2 is the one F fixture whose priors pull toward CLEAN.
     - C1 to C4 together give at most 4 false FIREs in 40. This bar is tighter than the F bar because a FIRE stops review before any reviewer is spawned (row 7).
     - C1 and C4 each give at most 1 false FIRE in 10, the pooled rate, and C2 and C3 each at most 2. C1 and C4 are the C fixtures whose priors pull toward FIRE.
   - Sizing, from binomial tails computed by hand for this plan. Each rate is the per-call rate on one fixture's prompt, so these figures describe sampling noise on these seven plans, not a rate across plans:
     - A text that fires on 95% of F replies clears the pooled F bar more than 99% of the time and F2's bar about 99% of the time.
     - One that fires on 70% of F replies clears the pooled F bar about 16% of the time. One that fires on 60% of F2's replies clears F2's bar about 17% of the time.
     - A text with a 3% false-FIRE rate clears the pooled C bar about 99% of the time, and C1's bar and C4's bar each about 97% of the time. One at 20% clears the pooled C bar about 8% of the time.
     - One that false-FIREs on 20% of C1's replies still clears C1's bar about 38% of the time.
     - With every C fixture at one false-FIRE rate, bars 3 and 4 hold together about 93% of the time at 3%, 81% at 5%, 43% at 10% and 4% at 20%. So a sound text at 3% still fails the C side about 7% of the time on sampling noise alone.
   - On a failed second gate, whether it missed by one reply or by more:
     - Make none of the edits M7 says the result decides, change neither the fixtures nor Block A, and run nothing more.
     - The `code-writer` dispatch still makes what Critical files lists for either result (row 58), and that goes to review on this branch without Block A.
     - Bring the engineer Block A's wording, verbatim, and its intent: what each part fires on and stays quiet on, as M1 gives it (row 55).
     - Bring how the replay agents behaved, per fixture in both runs: replies by label, FIREs naming the wrong row, FIREs naming `row none`, errored and unlabeled replies, and each bar that missed, with its margin.
     - Bring their rationale. Quote each second-run miss's reasoning briefly and class it as a misread of Block A's sentence (a text defect), an objection to the carve-out on substance (a design question for the engineer), or other. Give each fixture's `NOTE:` lines too. First-run replies carry almost no reasoning (row 51). Point to the reply files in `out/` and `out2/`.
     - Bring the limits What the replay cannot show lists.
     - Bring what dropping Block A strands: M1, Block D, Block A's pin row, Block E's tripwire clause, Verification step 4, step 5's plan-review character check and the Critical files entries for `plan-review/SKILL.md` and `REFERENCES.md`.

     Rows 47 and 48 approve one second run of 70 calls, so any further run needs the engineer's yes. Whether to revise Block A again, run again, with or without held-out fixtures, or drop Block A is the engineer's call.
3. **Pins fail first.** With only M5 applied, run `scripts/venv-run.sh pytest 'claude-skills/skills/tests/test_review_dispatch_contracts.py::test_review_clause_occurs_exactly_once_in_its_section'`. Exactly the new cases fail, three after a passed gate and two after a failed one, each by an assertion whose message contains `exactly once, found 0.` (row 39). A collection or import error fails this step rather than counting as the expected red.
4. **The edit is the replayed text.** Run this step only after a passed gate. After M1 to M4 and M6, `grep -cxF -f <scratch directory>/out2/new-bullet.md claude-skills/skills/plan-review/SKILL.md` prints `1`. Block A is then byte for byte the text the second run judged, so fixtures F1 and C1 serve as the fresh allow/deny pair the self-review rule asks for (row 25).
5. **Sizes.** Re-run step 1's three commands. plan-it's character count is below step 1's, and its line count equals step 1's. plan-review's character count is below step 1's after a passed gate and equals it after a failed one. `wc -l < claude-skills/skills/plan-review/ROUTING.md` prints at most 500.
6. **Tests.** `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py` passes, the new cases included.
7. **Lint.** `scripts/venv-run.sh ruff check claude-skills/skills/tests/test_review_dispatch_contracts.py` passes.
8. **Skill review.** Run `skill-management:skill-review` on the diff of every `plan-review` and `plan-it` file the change touches, and fix its findings before staging.
9. **PR body.** Record both runs:
   - each fixture's count in each run, with any errored or unlabeled replies in it;
   - each C fixture's count of second-run replies with a `NOTE:` line;
   - the class of each second-run miss, as step 2 sorts it;
   - the bars the first run missed;
   - every difference step 2 lists between the runs;
   - the model and each run's 70-call count;
   - the limits below.

   After a failed gate, also say that Block A awaits the engineer's call.

**What the replay cannot show.** A passing second run shows only that the revised Block A, read beside line 100 and Block C's bullet by one model that reasons before its verdict under a frame that offers a `NOTE:` line, with the user-level configuration loaded, fires on three unbacked synthetic plans and stays clean on four others. It leaves these unshown:

- Line 102's result on these plans. That rests on reading line 102 (row 6), not on a measured arm.
- Whether a live `/plan-review` session holding the whole skill applies the tripwire. Each call holds only line 100, Block A and Block C's bullet.
- Which difference step 2 lists moved a fixture's count. The added rule text and the `NOTE:` outlet can each lower false FIREs apart from Block A's wording, most on C1 and C4, whose priors pull toward FIRE. Step 9's `NOTE:` counts show only how often calls used the outlet.
- Whether anyone runs the check that settles an unbacked rejection after the tripwire fires.
- Whether the result carries to other plans, other models or the real incident.
- A low false-FIRE rate. Step 2's Sizing shows that a pass bounds it only against about 20% across the C fixtures together, and not even that on one fixture. A run's 70 approved calls allow no more samples (rows 46, 48).
- Evidence independent of the fixtures Block A was fitted to. Block A was revised once against the first run's replies on these seven fixtures (row 49). Its whole-rejection condition answers C2's shape, and its closing sentence names the shape C3 and C4 test, so their bars mostly confirm the revision. C4's uncited-row trap still discriminates, because the revision does not target that reading (row 52). F1, F2, F3 and C1 met their labels on all ten first-run calls, so their bars mainly check for regression.
- The "fewer than two are enumerated" clause. No fixture lists fewer than two rejections, so a regression in that clause goes unmeasured. No F fixture holds two unbacked rejections either, so the row a FIRE should name is never ambiguous.
- A rejection written as a `/plan-it` plan writes one, under a mechanism whose `anchors:` list holds a `[verified` row. Every fixture lists its rejections flat with inline row citations. So whether a call counts the `anchors:` list among the rows a rejection cites, which would quiet an unbacked rejection, is unmeasured.
- Anything about Block C's reviewer question, Block B's author rule or B5's source check, such as whether a later check catches a rejection that cites no row, as in C4. Blocks B and C stay text-pinned and unmeasured (row 58), and the rule text carries Block C's bullet only as context.

**An option only the engineer can take.** Held-out fixtures that Block A was not revised against: first, an unbacked rejection under a mechanism whose `anchors:` list holds a `[verified` row; then a rejection that cites no row in wording C3 and C4 do not use. Adding them changes the seven fixtures and 70 calls that rows 46 and 48 fix, so a run uses them only with the engineer's yes.

## Out of scope

- The `/code-review` Step 1 marker, left as a follow-up (row 5).
- A separate check that sends an `Ask:`-named mechanism the plan does not use to the engineer, because "Measure against the ask" already does (row 20).
- Putting Block C's question to the orchestrator itself when ROUTING.md's skip rule spawns no domain reviewer. The skip leaves none only when the declaration puts the change outside every reviewer's threat model, and B5 still runs in Step 5's own Base checklist pass (row 53).
- Giving `plan-architect` a shell so it can verify a reach claim itself. That would widen an Opus agent's privilege in every mode, and Block B's open-decision route already reaches someone who can run the check.
- Any edit to `claude/.claude/agents/plan-architect.md`, its decline bullet at lines 115-119 included, or to ROUTING.md line 37. The design needs neither, and a peer branch edits both (row 27).
- Raising or restructuring either `SKILL.md`'s length cap. The cap policy belongs to the open `skill-char-cap-policy` branch, and this plan grows neither file.
- Committing the replay as an `evals/` case. `evals/README.md:361-365` asks for cases mined from real sessions, not synthetic ones (row 21).
- Publishing the incident's own record, such as transcript excerpts or its round-by-round findings. It comes from a private project, so the plan carries only the abstracted root-cause chain.
