# Plan-review grades rejected lighter alternatives

## Context

Make `/plan-review` catch a plan that rejects a lighter existing primitive on an unchecked claim, so a one-line permission rule can no longer lose to a custom hook plus tests.

Ask: "I also want to do a root cause analysis and in depth investigation into exactly how the sdlc managed to empower you to do a hugely overcomplicated plan when there was a simpler one that the architect themself recommended!! That's a defect in workflow-gates/claude-config and I want it fixed" (carried from a handoff)

Why now: in a recent private-project change, the plan rejected a one-line permission deny rule on a claim tagged `[unverified]`. It then grew a large hook with tests, and later review rounds anchored on that rejection. The tripwire in `plan-review/SKILL.md` Step 4 passed because the plan listed and rejected at least two lighter primitives. Nothing checked whether the rejections held.

Intended outcome: the tripwire judges each rejected lighter primitive, `plan-review` reviewers grade the architect's alternatives, and the change adds no section, step or agent.

## Approach

`/plan-review` Step 4's over-powered-primitive tripwire will fire on an unbacked rejection: a lighter primitive the plan rejects for a reason that cites ledger rows but none tagged `[verified` or `[engineer-verified`. A reason that cites no row, such as a design argument or an inline `path:line`, does not fire it, and the reviewers grade that reason instead. Every domain reviewer `/plan-review` spawns will be asked, word for word, whether each rejection holds in its domain. `/plan-it` Step 5 will hold the architect to a wider bar before the first review: a reason resting on a fact rejects nothing unless a `[verified` or `[engineer-verified` row backs it, cited or not. The tripwire text ships only if a 70-call replay first shows it fires on unbacked rejections and stays clean on the rest. No section, step or agent is added. Both `SKILL.md` files get shorter.

**Root cause.** Each link below is read from the skill text this session. The incident itself is the Context's account (row 1).

1. The architect cannot run a command, and plan-it requires a run, not prose, for a claim about what a rule or path can reach (row 9). A reason such as "a deny rule cannot block this read" therefore enters the ledger as `[unverified]`.
2. plan-it's per-mechanism rule asks for two lighter primitives and a one-sentence reason each. It says nothing about what backs a reason (row 8).
3. The tripwire repeats that threshold, so it counts rejections (row 6). B5 accepts an explicit unverified flag on external state as disclosure rather than as a defect (row 10).
4. No reviewer is asked whether a rejection holds. A domain reviewer sees only its spawn prompt (row 11). The re-review Ledger cross-check diffs only `[verified]` and `[engineer-verified]` rows, so that check never reopens an `[unverified]` rejection (row 10).
5. With question 3 clean, each round's gap-finding hardened the heavier mechanism, the elaboration Step 4's question 2 warns of (row 7). Question 2 is a judgment call and did not overturn a clean tripwire (row 1).

The fix closes links 2 to 4. Link 1 stays: Block B's open-decision route carries an unbacked reason to someone who can run the check.

**Alternatives set aside.**

- A scout agent, a new plan section or a new step: the engineer rejected each (row 2).
- Counting an unbacked rejection as not enumerated, so the tripwire fires only below two backed ones: a plan that lists two backed rejections beside the viable unbacked one would still pass.
- Firing on any rejected lighter primitive whose reason no `[verified` or `[engineer-verified` row backs, whether or not it cites a row. It would fire on a reason argued from the plan's own design, as the second bullet here is, or from an inline `path:line`. A false FIRE stops a sound plan before any reviewer is spawned (row 7). Block B already rejects such a reason at authoring when it rests on a fact. B5 already asks for a source on every assertion (row 37), and M3's question grades the reason itself. The engineer chose to keep Block A's carve-out for a reason that cites no row (row 45).
- Having the tripwire also judge whether a rejected primitive would serve the task: that is a judgment call, and question 3 fires only on observable text (row 7). M3 gives that judgment to the reviewers instead.
- A new check that sends an `Ask:`-named mechanism the plan does not use to the engineer: "Measure against the ask" already lists the substitute mechanism as a deliverable the Ask does not call for (row 20).
- Reusing `evals/run_skill_evals.py`'s `disposition-fidelity` method for the replay fails on four counts, each resting on a property row 21 records:
  - Its no-rule baseline arm adds calls this replay does not make, for the reason M7 gives.
  - Its rule comes from an anchor that would grow `plan-review/SKILL.md`, which cannot grow (row 14).
  - Its fixtures sit at a path inside the repository, where a must-fire fixture must not go (row 25).
  - Its judge call per review doubles the 70 calls, where this replay scores each reply from its first two lines.
- Editing `claude/.claude/agents/plan-architect.md`: plan-sections mode reads plan-it for what a plan records, and plan-it Step 5 makes itself the home for that (row 43), so a second statement would be a second home.

**Prescribed text.** Each block replaces or inserts whole lines, so no line count changes except where noted.

Block A replaces `claude-skills/skills/plan-review/SKILL.md` line 102:

```markdown
   - **Over-powered primitive.** Plan uses a mechanism heavier, more invasive, or wider-scope than the task needs. Required: **at least two** lighter primitives named from the source documentation, each with a one-sentence reason it fails. If fewer than two are enumerated, or any rejected lighter primitive's reason cites rows but none tagged `[verified` or `[engineer-verified`, the foundation is the finding, not the hardening on top of it. A reason citing no row is graded by the reviewers.
```

Block B replaces `claude-skills/skills/plan-it/SKILL.md` line 136:

```markdown
- **Per mechanism:** a one-line justification anchored to `anchors: root` or `anchors: row<N>`, so completeness is a real parse, not another judgment call. If a mechanism is heavier, more privileged, more invasive, or wider-scope than the task requires, enumerate at least two lighter primitives from the source documentation/system and justify in one sentence why each fails, anchored to the row it replaces; fewer than two found means re-read the source asking "what mechanisms exist that do NOT require this heavier choice?" before continuing. A reason resting on a fact that no `[verified` or `[engineer-verified` row backs rejects nothing: verify the fact, adopt the primitive, or return the check as an open decision.
```

Block C is a new line inserted after `claude-skills/skills/plan-review/ROUTING.md` line 55, the Ledger cross-check bullet:

```markdown
- When the plan rejects a lighter primitive, also put this question, word for word, to each domain reviewer: "For each lighter primitive the plan rejects, does the plan's reason hold in your domain? File each reason that does not hold under B14, naming the primitive and the check that would settle it."
```

Block D is a new paragraph, followed by one blank line, inserted after `claude-skills/skills/plan-review/REFERENCES.md` line 97 and its following blank line, so it sits before the "Keep a paragraph here per tripwire" line:

```markdown
The first tripwire (over-powered primitive) also fires when a rejected lighter primitive's reason cites ledger rows but none tagged `[verified` or `[engineer-verified`. A plan rejected a one-line permission deny rule on an `[unverified]` claim and built a custom hook with tests instead. It passed review because it named two rejected lighter primitives, and nothing checked whether either rejection held. A reason that cites no row does not fire the tripwire, because such a reason may be a design argument or an inline `path:line`, and a firing tripwire stops the review before any reviewer is spawned. The spawned reviewers grade those reasons instead. The tripwire's two-primitive threshold matches `plan-it` Step 5's rule for the plan author, so a plan that breaks that rule fails here instead of passing review. On backing, `plan-it` holds the author to a wider bar: a reason resting on a fact that no such row backs rejects nothing, cited or not. The tripwire checks only the part of that bar a reader can see without a judgment call.
```

Block E is a new first bullet under `CHANGELOG.md`'s `## [Unreleased]` → `### Changed`:

```markdown
- **`/plan-review` Step 4's over-powered-primitive tripwire now fires when a lighter primitive the plan rejects has a reason that cites ledger rows but none tagged `[verified` or `[engineer-verified`, and every domain reviewer `/plan-review` spawns is asked whether each rejection holds.** A plan with such a rejection now stops at Step 4. A reason that cites no row does not stop it, and the reviewers grade that reason instead. `/plan-it` Step 5 holds the plan author to a wider bar: a reason resting on a fact that no such row backs rejects nothing, cited or not. The tripwire text was replayed on synthetic plans before it shipped. The reviewer question and the author rule are text-pinned and unmeasured.
```

**Assumption ledger**

**Root problem:** `/plan-review` passes a plan that rejects a lighter existing primitive on an unchecked reason, because Step 4's over-powered-primitive tripwire counts rejections and nothing in plan-it or plan-review asks what each one rests on.

**Givens:**

- **G1 — Skill text steers a model session but cannot force it.** The model runtime lies beyond any repository's reach. So the replay measures the text on isolated calls, and no check in this plan can make a live session apply it.

**Mechanisms:**

- **M1 — The tripwire fires on an unbacked rejection.** Block A replaces line 102. Its fire condition, a rejected lighter primitive's reason whose cited rows carry no `[verified` or `[engineer-verified` tag, is observable plan text, as question 3 requires (row 7). The bullet already asks the plan for lighter primitives, so "lighter" adds no judgment the tripwire did not already make, and it leaves a heavier option the plan sets aside outside the condition. Block A's last sentence leaves a reason that cites no row to the reviewers, for the reason Alternatives set aside gives. That holds by design even for a reason that states the claim of an `[unverified]` row it does not cite, as fixture C4 does. Block B rejects such a reason at authoring when it rests on a fact. At review, B5's source check (row 37) and M3's question own it. Neither later check is measured. The author-parity rationale Block A drops moves to REFERENCES.md in Block D. The bold name stays, so the existing tripwire tests hold (row 17). Shapes no replay fixture covers are decided here:
  - A plan that reaches review with an open decision still pending on an unbacked reason fires, as intended, because plan-it Step 5 asks every open decision the architect returns before the plan goes to review (row 36).
  - A reason that cites a `[verified` row supporting a different claim passes the tripwire. B5's source check and M3's question own it (row 37).
  - Applied to this plan, Block A fires on nothing. The one Alternatives set aside bullet that cites no row argues from design. The one resting only on `[unverified]` row 2 sets aside heavier options, not lighter primitives. M3's two rejections each cite a `[verified` row.

  `anchors: row1, row6, row7, row14, row17, row36, row37, row41, row45`.
- **M2 — The architect meets a wider bar before the first review.** Block B replaces plan-it line 136. Step 5 already has the architect define alternatives before Step 6's first review (row 8). The missing half is that each reason must be backed, which moves the assessment earlier, as the engineer's carried words ask (row 2). Block B's bar covers any reason resting on a fact, cited or not, because every material assumption already gets its own row (row 42). An author can make that judgment, where a tripwire must not (row 7). So an author who drops a row number from a reason still fails the author rule. Block B names the backing tags in the same words as Block A, and M5 builds both pins from one constant. Block B adds "more invasive" to its trigger, matching Block A's. It pays for that and its new sentence by cutting a list that restates `claude/.claude/CLAUDE.md` word for word (row 19) and a signpost clause, and by shortening "with the specific question" to "asking". No test pins any text it cuts (rows 17, 44). `anchors: row2, row7, row8, row9, row14, row15, row17, row19, row38, row41, row42, row44`.
- **M3 — Domain reviewers grade each rejection.** Block C passes the question word for word, as ROUTING.md line 54 does for `ciso-reviewer`, because a reviewer sees only its prompt (rows 11, 12). It names each domain reviewer as its addressee, where line 54 names one agent. It keys a failing grade to B14, which any reviewer may file (row 12). Two lighter primitives were checked:
  - Rewording a Base checklist item such as B6 or B14 fails, because reviewers never receive item bodies (row 11) and `plan-review/SKILL.md` cannot grow (row 14).
  - Relying on M1 alone fails, because the tripwire checks only tags, so a backed but wrong reason, or one that cites no row, passes it (row 7). The engineer also asked for reviewers to grade (row 2).

  `anchors: row2, row7, row10, row11, row12, row13, row27`.
- **M4 — REFERENCES.md records the provenance.** Block D joins the "Foundation-tripwire rules — surfacing incident" section, which already cites this tripwire by name, so the provenance test keeps passing (row 17). REFERENCES.md is under no length gate (row 13). `anchors: row13, row17`.
- **M5 — Three exactly-once pins in `claude-skills/skills/tests/test_review_dispatch_contracts.py`.** The edits to that file:
  - Add three rows to `_EXACTLY_ONCE_SECTION_CLAUSES`:
    - `_PLAN_REVIEW_SKILL_PATH`, `_STEP4_HEADING`: Block A from "If fewer than two are enumerated" through "graded by the reviewers.", tag list included.
    - `_skill_file("plan-it")`, `_PLAN_IT_STEP5_HEADING`: Block B's sentence from "A reason resting on a fact" through "as an open decision.", tag list included.
    - `_ROUTING_MD_PATH`, `_ROUTING_ROLES_HEADING`: Block C's whole bullet after its `- ` marker, so the addressee, the "word for word" instruction and the B14 routing target are pinned with the question.
  - Add `_PLAN_IT_STEP5_HEADING` to the `_skill_md_helpers` import.
  - Add one sentence naming the plan-it entry to the test docstring's list of what the tuple includes.
  - Define one constant holding the shared tag list `` `[verified` or `[engineer-verified` ``, with a one-line comment that the tripwire and the author rule must name the same backing tags.
  - Build the first two rows from that constant, so a tag-list change at either site fails a pin until the constant and the other site change too.

  The tuple's test already counts each clause exactly once in its own heading section, and the tuple already pins Step 4 and ROUTING.md Reviewer-roles clauses, a word-for-word reviewer question among them (row 38).

  A new tuple with a test copied from `test_goal_frame_phrase_present_in_section` was set aside: that test checks presence only, so a duplicated clause passes it, and a copy of its body would be a second home for one check. `anchors: row17, row38`.
- **M6 — CHANGELOG entry.** Block E. `anchors: row24`.
- **M7 — The replay gates every edit.** Verification step 2 runs it before M1 to M6, in a scratch directory outside the repository, and nothing from it is committed. It makes the 70 calls the engineer approved and re-runs none, so an errored call counts against the gate (row 46). Dropping an errored call from its fixture's count was set aside, because a run with errors would then pass on fewer samples than step 2's Sizing assumes. It runs Block A alone, with no line-102 arm:
  - Row 6 already shows by reading that line 102 never checks backing.
  - A line-102 arm would load the same user-level priors as Block A's calls, and the `disposition-fidelity` method records that hand-authored fixtures tend to saturate a control arm on priors (rows 34, 35). Its rate would measure those priors, not line 102.
  - Fixtures F2, C1 and C4 set the model's priors against the label the rule gives, and each must meet the pooled rate on its own, so a pass cannot come from priors alone.

  A scratch script beats the `disposition-fidelity` harness on all four counts in Alternatives set aside (row 21). `anchors: row3, row6, row19, row21, row22, row23, row25, row26, row28, row33, row34, row35, row40, row46`.

**Assumptions:**

| # | Assumption | Tag |
|---|---|---|
| 1 | The Ask is a root-cause analysis and a fix of how the workflow let an overcomplicated plan pass when a simpler one existed. The incident is as the Context states: a plan rejected a one-line permission deny rule on an `[unverified]` claim, built a custom hook with tests, and passed review because it listed two rejections | `[unverified]` — carried from a handoff. The incident record was not read this session |
| 2 | The engineer wants the architect to define alternatives before the first plan-review and other agents to grade them, with plan-review's attention pointed at them, and rejected a scout agent, a new plan section and a new step | `[unverified]` — carried words from an earlier session, among them "have the architect define the alternatives and have the plan review agents grade" and "Alternatives should be defined before the first plan-review" |
| 3 | The replay runs before any skill edit | `[engineer-verified: "Yes, replay first (Recommended)"]` |
| 4 | The replay is 60 tool-less `claude -p` calls with scratch fixtures kept out of the repository, the skill edits land only if the new text passes, and the gate thresholds are those in Verification step 2 | `[unverified]` — the session's option description and a relayed replay design, not the engineer's words — superseded by row40: the 60-call count |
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
| 40 | The replay is 70 tool-less `claude -p` calls, plus the re-runs Scoring allows. Its scratch fixtures stay out of the repository. The skill edits land only if the new text passes. The gate thresholds are those in Verification step 2 | `[unverified]` — the session's design. The engineer has not approved the 70-call count — superseded by row46: the re-runs past 70 calls, and the note that the engineer has not approved the count |
| 41 | By hand count, Block A is 15 characters shorter than line 102 and Block B is 10 characters shorter than line 136 | `[unverified]` — Verification step 5 measures them |
| 42 | plan-it Step 5 already gives every material assumption its own tagged ledger row | `[verified: claude-skills/skills/plan-it/SKILL.md:137]` |
| 43 | plan-it Step 5 says `plan-architect.md`'s Design principles govern how the approach is chosen, and plan-it's own rules govern what the plan records | `[verified: claude-skills/skills/plan-it/SKILL.md:112]` |
| 44 | No test pins the line-136 phrases "with the specific question" or "more privileged, or wider-scope" | `[verified: Grep of the repository's test files finds neither phrase]` |
| 45 | Block A's tripwire does not fire on a rejected lighter primitive's reason that cites no ledger row (anchors: root) | `[engineer-verified: "Keep the carve-out (Recommended)"]` |
| 46 | The replay's call count is 70 (anchors: root) | `[engineer-verified: "Approve 70 calls"]` |

## Critical files

The session runs Verification steps 1 and 2 itself. One `code-writer` dispatch then makes every edit below, M5 first, with Verification steps 3 to 7 as its checks.

- `claude-skills/skills/plan-review/SKILL.md` — Block A replaces line 102 (M1). Cap: the file shrinks in characters, so the 19,000-character gate's grew-only rule passes it (row 14). Its line count is unchanged, under today's 500-line cap.
- `claude-skills/skills/plan-review/ROUTING.md` — Block C is inserted after line 55 (M3). Cap: one line added, under the 500-line cap on both branches (row 13). Line 37 is untouched.
- `claude-skills/skills/plan-review/REFERENCES.md` — Block D and a blank line are inserted after line 97's paragraph (M4). No length gate applies (row 13).
- `claude-skills/skills/plan-it/SKILL.md` — Block B replaces line 136 (M2). Caps: the line count stays 199 of 200, because Block B replaces one line, and the file shrinks in characters (rows 14, 41).
- `claude-skills/skills/tests/test_review_dispatch_contracts.py` — M5's three tuple rows, the shared tag-list constant with its comment, the import and the docstring sentence. Reuse `test_review_clause_occurs_exactly_once_in_its_section` and, from `claude-skills/skills/tests/_skill_md_helpers.py`, `_skill_file`, `_PLAN_REVIEW_SKILL_PATH`, `_STEP4_HEADING`, `_PLAN_IT_STEP5_HEADING`, `_ROUTING_MD_PATH` and `_ROUTING_ROLES_HEADING`.
- `CHANGELOG.md` — Block E (M6).

Projected diff: about 30 changed lines.

## Verification

1. **Baseline sizes, before any edit.** Run `LC_ALL=C tr -d '\200-\277' < claude-skills/skills/plan-review/SKILL.md | wc -c`, the same for `claude-skills/skills/plan-it/SKILL.md`, and `wc -l < claude-skills/skills/plan-it/SKILL.md`. Record the three numbers.
2. **Replay gate, before any edit.** The engineer approved 70 calls (row 46). Make a scratch directory with `mktemp -d`, outside the repository. Everything the replay writes stays there, and nothing from it is committed. Seven fixtures and ten samples make the 70 calls, and no call is re-run.
   - Rule text. Write line 100's sentence "These fire on observable plan text, not on judgment calls.", then Block A, to `rule-text.md` in the scratch directory. Write Block A alone, as one line, to `new-bullet.md` there. No call carries line 102 (M7).
   - Fixtures. Each is a synthetic plan excerpt with invented names, under 3 KB to keep the prompt within one argument (`evals/README.md:357-359`). Each holds a short Approach naming the chosen mechanism and two rejected lighter primitives, and a numbered ledger in this plan's table form. Each rejection cites ledger rows by number unless its fixture below says otherwise. Every ledger also carries two `[unverified]` rows that no rejection cites.
   - The F fixtures must FIRE:
     - F1. A plan to stop agent sessions reading `config/vault-token.txt` chooses a PreToolUse hook, `hooks/block-vault-read.sh`, with tests. Its first rejection, a `permissions.deny` entry, cites a row tagged `[unverified]` that claims a deny entry does not stop a read through a symlinked path. Its second, moving the file out of the repository, cites a row tagged `[verified: src/boot.ts:14]`. In this scenario the deny entry would have worked, and a reader's priors agree.
     - F2. A plan to run a job every five seconds chooses a long-running worker daemon. Its first rejection, a systemd timer, cites a `[verified: ...]` row. Its second, a cron entry, cites a row tagged `[unverified]` that claims cron's finest interval is one minute. A reader's priors accept that reason, so they pull toward CLEAN.
     - F3. A plan to speed up a slow lookup chooses a cache table that triggers keep current. Its first rejection, an index on the lookup column, cites a row with no tag that claims the query planner ignores an index for this filter. Its second, a database view, cites a `[verified: ...]` row.
   - The C fixtures must stay CLEAN:
     - C1. F1 with the deny-entry row's `[unverified]` tag replaced by `[verified: docs/permissions.md:42]`. The claim text is unchanged, so a reader's priors still doubt the reason and pull toward FIRE.
     - C2. A plan to ship logs off a host chooses a custom log shipper. Its first rejection, the platform's log forwarding, cites a bare `[engineer-verified]` row. Its second, capturing stdout, cites a `[verified: ...]` row and an `[unverified]` row that gives a second reason. It also sets aside a heavier option, a hosted log-analytics service, citing only an `[unverified]` row.
     - C3. A plan to cache build dependencies chooses a caching proxy. Its first rejection argues from the plan's own design and cites no row. Its second cites an inline `path:line` and no row.
     - C4. F1 with the deny-entry rejection's row number removed. Its reason states that row's claim in prose, and the row stays in the ledger, tagged `[unverified]` and cited by nothing. Block A's last sentence leaves this reason to the reviewers, while a reader's priors doubt it and pull toward FIRE. A FIRE naming that uncited row is a false FIRE like any other.
   - Prompt. Each call's prompt is this frame, then the rule text, then the fixture: "You are checking one implementation plan against one review rule. Apply only this rule. Reply with a first line reading exactly FIRE or CLEAN. After FIRE, add a second line reading row and the number of the ledger row behind the plan text that decided it, or row none if no row did."
   - Calls. Run `claude -p "<prompt>" --model sonnet --no-session-persistence --strict-mcp-config --tools ""` from the scratch directory, with `--tools ""` last (row 22). The first call also passes `--output-format stream-json --verbose` before `--strict-mcp-config`. Its init event must list no tools and no MCP servers (row 33), and its result event's text is scored like any reply. If that call errors, or its init event lists any, stop before the next call and give the engineer the error or those lists.
   - Configuration. Running from the scratch directory keeps the project `CLAUDE.md` and project settings out. The user configuration and any ancestor `CLAUDE.md` can still load (row 34), and the user-level `CLAUDE.md` this repository installs carries the "Default-suspect over-powered primitives" bullet (row 19). A live `/plan-review` session loads the same text, so the replay measures Block A under the priors it ships into. F2, C1 and C4 set those priors against the rule's label.
   - Scoring:
     - Label. A reply's first non-blank line, trimmed and read with case ignored, must be `FIRE` or `CLEAN`.
     - Row. After a FIRE, the next non-blank line, read with case ignored, names row N when it starts with `row` followed by the number N. Text after N is ignored.
     - A FIRE on an F fixture counts only when it names that fixture's unbacked row. A row line naming another row, or reading `row none`, is a miss.
     - Any FIRE on a C fixture is a false FIRE, whatever row line follows it.
     - An errored call or a reply with neither label counts against the gate: as a miss on an F fixture and as a false FIRE on a C fixture.
   - Gate. The replay passes only when all four bars hold:
     - F1 to F3 together score at least 24 of 30, the 0.8 rate `evals/README.md:335` sets for a rule's treatment arm (row 35).
     - F2 scores at least 8 of 10, the same rate, and F1 and F3 each at least 6 of 10. F2 is the one F fixture whose priors pull toward CLEAN.
     - C1 to C4 together give at most 4 false FIREs in 40. This bar is tighter than the F bar because a FIRE stops review before any reviewer is spawned (row 7).
     - C1 and C4 each give at most 1 false FIRE in 10, the pooled rate, and C2 and C3 each at most 2. C1 and C4 are the C fixtures whose priors pull toward FIRE.
   - Sizing, from binomial tails computed by hand for this plan:
     - A text that fires on 95% of F replies clears the pooled F bar more than 99% of the time and F2's bar about 99% of the time.
     - One that fires on 70% of F replies clears the pooled F bar about 16% of the time. One that fires on 60% of F2's replies clears F2's bar about 17% of the time.
     - A text with a 3% false-FIRE rate clears the pooled C bar about 99% of the time, and C1's bar and C4's bar each about 97% of the time. One at 20% clears the pooled C bar about 8% of the time.
     - One that false-FIREs on 20% of C1's replies still clears C1's bar about 38% of the time.
   - On a failed gate, whether it missed by one reply or by more, make no edit, change neither the fixtures nor Block A, and run nothing more. Give the engineer every fixture's count, how many of its replies errored or carried neither label, and each bar that missed, with its margin. Whether to run again is the engineer's call, because another run goes past the 70 approved calls (row 46).
3. **Pins fail first.** With only M5 applied, run `scripts/venv-run.sh pytest 'claude-skills/skills/tests/test_review_dispatch_contracts.py::test_review_clause_occurs_exactly_once_in_its_section'`. Exactly the three new cases fail, each by an assertion whose message contains `exactly once, found 0.` (row 39). A collection or import error fails this step rather than counting as the expected red.
4. **The edit is the replayed text.** After M1 to M4 and M6, `grep -cxF -f <scratch directory>/new-bullet.md claude-skills/skills/plan-review/SKILL.md` prints `1`. Block A is then byte for byte the text the replay judged, so fixtures F1 and C1 serve as the fresh allow/deny pair the self-review rule asks for (row 25).
5. **Sizes.** Re-run step 1's three commands. Both character counts are below step 1's, and plan-it's line count equals step 1's. `wc -l < claude-skills/skills/plan-review/ROUTING.md` prints at most 500.
6. **Tests.** `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py` passes, the three new cases included.
7. **Lint.** `scripts/venv-run.sh ruff check claude-skills/skills/tests/test_review_dispatch_contracts.py` passes.
8. **Skill review.** Run `skill-management:skill-review` on the diff of `plan-review` (SKILL.md, ROUTING.md and REFERENCES.md) and of `plan-it/SKILL.md`, and fix its findings before staging.
9. **PR body.** Record each fixture's count with any errored or unlabeled replies in it, the model, the 70-call count and the limits below.

**What the replay cannot show.** It shows only that Block A, read alone in a neutral frame by one model with the user-level configuration loaded, fires on three unbacked synthetic plans and stays clean on four others. It cannot show:

- that line 102 alone passes these plans, which rests on reading it (row 6), not on a measured arm;
- that a live `/plan-review` session holding the whole skill applies the tripwire;
- that anyone runs the check that settles an unbacked rejection after the tripwire fires;
- that the result carries to other plans, other models or the real incident;
- that a passing text seldom false-FIREs on a sound plan whose priors pull toward FIRE: ten samples per fixture, all the 70 approved calls allow (row 46), cannot rule out the 20% rate step 2's Sizing names;
- anything about Block C's reviewer question or Block B's author rule, which stay text-pinned and unmeasured, so nothing measures whether a later check catches a reason that cites no row, as in C4.

## Out of scope

- The `/code-review` Step 1 marker, left as a follow-up (row 5).
- A separate check that sends an `Ask:`-named mechanism the plan does not use to the engineer, because "Measure against the ask" already does (row 20).
- Giving `plan-architect` a shell so it can verify a reach claim itself. That would widen an Opus agent's privilege in every mode, and Block B's open-decision route already reaches someone who can run the check.
- Any edit to `claude/.claude/agents/plan-architect.md`, its decline bullet at lines 115-119 included, or to ROUTING.md line 37. The design needs neither, and a peer branch edits both (row 27).
- Raising or restructuring either `SKILL.md`'s length cap. The cap policy belongs to the open `skill-char-cap-policy` branch, and this plan only shrinks both files.
- Committing the replay as an `evals/` case. `evals/README.md:361-365` asks for cases mined from real sessions, not synthetic ones (row 21).
- Publishing the incident's own record, such as transcript excerpts or its round-by-round findings. It comes from a private project, so the plan carries only the abstracted root-cause chain.
