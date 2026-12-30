# Decompose over-cap SKILL.md files without dropping prose

## Context

Goal: bring every `SKILL.md` that is over the 19,000-character cap under it by moving prose out of the file, never deleting it, with a mechanism that forces the extracted prose to be read when its step runs.

Ask: "Isn't it more important to actually figure out how we are going to trim skills over the limit without removing prose, some type of decomposition?" and "Silent skip is a huge problem. We need to force invocation of the prose we pull out of the skill. Perhaps decomposing into subskills makes sense, or maybe there's a way to leverage hooks or scripts. I really want the plan-it process to examine alternatives and pros and cons. And also do verify-sources to see what techniques and design patterns for this problem are being used by open source libraries and guides"

Why now: PR #1724 gates new growth at one 19,000-character cap, but seven files are already over it, counted as code points on `origin/main` at 4c213b58:

- `code-review` 101,253
- `plan-review` 35,695
- `review-pr` 32,814
- `ready-for-review` 29,869
- `plan-it` 28,153
- `handoff` 21,576
- `review-loop-cost-audit` 19,447

After compaction Claude Code re-attaches only the first ~20,000 UTF-16 units of each skill (measured on 2.1.337), so the text past that point is absent from a post-compaction session.

Intended outcome: a plan that inventories the seams and cross-references, weighs the candidate mechanisms (sibling files, subskills, hooks, scripts, and any pattern the source check finds) with pros and cons, and recommends one.

## Approach

Move each over-cap section of `code-review/SKILL.md` whole into a file under `code-review/parts/`, and keep a spine `SKILL.md` under the cap that holds the step order, the stopping gates and a prose map of the parts. A PostToolUse recorder credits a whole-file Read of a part to the context that made it. A bash-only PreToolUse gate denies a round's durable outputs until every file under `code-review/parts/` was read in that context since its last compaction: any `review-ledger.sh append`, and the closing marker write of each pass kind (`code-review`, `cumulative-review`, `review-pr`). For a payload the gate parses whose session and context ids pass validation, every deny is one a whole-file Read clears (M5). Phase 0 measured the unverified facts, among them that a re-Read after an automatic compaction returned the whole file, and committed only its findings (M9). Phase 1 ships the mechanism inert, and phase 2 migrates `code-review`.

**What "force" means here.** No mechanism can make an agent read before it acts, because a hook fires only on an action the agent takes (G3). This design gates the actions every completed `code-review` round takes to have any effect: a ledger row, and its pass kind's closing marker (row 43). A skipped read costs a denied action and a redo, never a silent pass. A round that ends before either action is ungated (row 44). It writes no closing marker, so for a staged pass `require-code-review.sh` still blocks its commit. The spine's Record review completion step says a round that reaches it ends with an append, so a round that skipped the parts meets the gate there.

### Alternatives weighed

Each was judged against the two requirements on the `Ask:` line: no prose deleted (row 4) and no silent skip (row 5).

- **A1. Sibling files with a prose pointer only.**
  - Pros: no machinery; matches Anthropic's progressive-disclosure guidance.
  - Cons: every source the session's check reviewed treats "read this file when X" as advisory (row 6), and the Ask rejects a skippable pointer.
  - Rejected (row 5).
- **A2. Gated parts: sibling files, a Read recorder and a terminal-action gate. Recommended (M1-M10).**
  - Pros:
    - It forces the read before actions every completed round reaches.
    - Credit is keyed to the context that read, so it holds for rounds run inside `review-orchestrator` (row 9).
    - A context's credit clears at its compaction, so it must re-read.
    - The parts never enter the skill re-attach pool, so they crowd out no other skill there, and the spine takes at most about 4,750 estimated tokens of it (G1).
    - The gate allows everything until a `code-review/parts/` directory exists.
  - Cons:
    - Two new hooks fire for every stow consumer. The gate sources `_lib.sh` and parses every Bash payload with `jq`, as every PreToolUse Bash gate must (row 46). Only a command naming `marker.sh` or `review-ledger.sh` runs anything further, all of it in bash.
    - Each context reads every part before its first gated action, and again after each compaction. "What the move costs in context" below compares that with today.
    - The spine can drop from the pool (G1), so the deny names it first (M4).
    - A skip is caught at the round's end, so it costs a redo.
    - Command-text matching inherits the usual wrapper residuals.
    - Under Cursor, credit is keyed on the session only and survives a compaction (M8).
    - A harness change that stops delivering Read events to the recorder, or starts sending ids that fail validation, denies every gated action until a fix ships (M5).
- **A3. Subskills invoked with the Skill tool.**
  - Pros:
    - The harness re-attaches each invoked skill after compaction, within the pool (G1). Re-invoking a part still in the pool adds only a short already-loaded note, and re-invoking a dropped one returns its full body (row 136). Row 136 measured calls from the main conversation only, not a part invoked from inside `code-review`.
    - A Skill call is hook-visible under Claude Code, a subagent's call carries `agent_id`, and `require-review-orchestrator-routing.sh` gates one today.
    - A Skill recorder would credit the harness's own load of a part, not a Read attempt, which could close the gate's known gaps for a credited Read that returned no content. That holds only if the PostToolUse(Skill) payload tells a full body from a note, which row 136 does not record.
  - Cons:
    - Invoking the subskill is still the model's choice, so A3 still needs A2's Bash gate, a Skill recorder, and a credit clear at each compaction, because a compaction can drop a part. Under Claude Code that matches A2's mechanism count, so the count decides nothing there.
    - The pool: the spine and parts together hold at least the 101,253 characters `code-review/SKILL.md` holds at this branch's base (row 166), about 25,300 estimated tokens, which is about the whole auto-compaction pool (G1). Under auto-compaction the round's own text therefore competes with every other invoked skill, and the oldest drop first: the spine, invoked before its parts, and any skill invoked before the spine, such as the calling `/ready-for-review` (row 137). A2's parts never enter the pool.
    - Cursor parity: the adapter records no Skill event under Cursor, so A3 would need A2's Read recorder there as well, a second recorder, or would drop the Cursor arms and reverse rows 34 and 40 (row 138).
    - Each subskill adds a description to every stow consumer's skill listing and carries its own trigger evals and skill review.
  - Rejected on the pool and Cursor parity (row 137).
- **A4. A script that prints a part at its step.**
  - Pros: the text enters context exactly at the step, and the script can record delivery itself.
  - Cons:
    - Running it is as skippable as a Read.
    - A script cannot tell which context ran it (row 8).
    - Its output can be piped or truncated while it still records delivery, the reason `require-routing-read.sh:71` refuses a Bash read.
    - Bash output is never re-attached.
  - Rejected.
- **A5. `!`command`` inlining at invocation.**
  - Pros: harness-side and unskippable.
  - Cons: the text renders into the invoked skill, so the re-attached copy is the whole skill again: cut where a per-skill cut applies (G2), or dropped whole from the pool (G1), and the cap's purpose is lost. A failing command aborts the invocation.
  - Rejected.
- **A6. Hook-injected `additionalContext`.**
  - Pros: harness-side once the hook fires.
  - Cons:
    - A PostToolUse(Skill) injector misses a typed `/code-review`, which makes no Skill call (row 7).
    - SessionStart(compact) fires only at compaction, never at the step.
    - A SessionStart(compact) injector would re-inject the moved text, about 88,000 characters by the dispatch's section counts, whether or not a round is in flight.
    - UserPromptSubmit does not fire when `/code-review` runs mid-turn before a commit.
  - Rejected as the delivery channel. M3's compact arm uses SessionStart(compact) only to clear credit.
  - A pointer-only variant, one notice line from M3's compact arm naming the spine and the parts directory, was weighed and dropped (row 163), because the repo's existing compact block already delivers a re-read instruction and the `SKILL.md` path to a main context ("After a compaction mid-review" below).
- **A7. A Stop-hook completion gate.**
  - Pros: catches a turn that ends with a part unread.
  - Cons: it fires after the decisions the parts should have informed. `code-review` has no active marker to say a round ran (row 13). A review inside `/ready-for-review` spans one long turn. M4 catches the same skip earlier.
  - Rejected.
- **A8. Variants of A2.**
  - *A check inside `marker.sh` and `review-ledger.sh` instead of a PreToolUse hook.* Lighter, and it reads exact argv. Rejected: a script cannot see `agent_id` (row 8), so a main-session read would credit a `review-orchestrator` round (row 9).
  - *A transcript scan instead of a PostToolUse recorder.* No per-Read hook and no state, so no credit directory, symlink rules or compact arm, and compaction boundaries are visible. Rejected on coupling: on every gated call the gate would parse the vendor's transcript records, find a subagent's Reads in its sidechain file and place each context's compaction boundaries, and the repo's transcript-reading context nudge already reports schema drift (row 151). Transcript lag is no ground, because row 20 is unverified.
  - *Also gating Agent spawns, as `require-routing-read.sh` does.* An earlier catch for the spawning parts. Rejected: `code-review` has no active marker to scope it (row 13), and `plan-review` spawns reviewers with the same prompt shape.
  - *Hooks declared in `code-review`'s frontmatter.* Scoped to the skill's lifetime, so no stow consumer's Bash calls pay for them outside a round. Rejected: a gated command can run in a context that never loaded the skill, where such a hook does not exist. With routing on, the main session's `Skill(code-review)` call is denied (row 9), and after an orchestrator `HALT:` the main session logs the engineer's answer as a ledger row before running `/code-review` inline (row 56). That append would pass ungated, a silent skip (row 5).
  - *Flat per-name siblings beside `SKILL.md`, the `ROUTING.md` precedent.* Rejected: each name needs hand entries in three places (row 23), while one `parts/` pattern covers every later skill.
  - *Registering the gate with a `settings.json` `if` on the two script names.* It would spare non-matching Bash calls the `_lib.sh` cost, and a gate that cannot start would block only those calls. Rejected: whether the harness's `if` matching catches the `cd`-led, chained and wrapper shapes the gate's own matcher handles is unverified (row 64), and a miss is a silent skip. M10's rollback order covers the start-failure risk instead.
  - *A bounded deny that allows after repeated denials.* Rejected by the engineer (row 42). M5 instead makes every deny on a payload with valid ids clearable, and every id phase 0 logged passed validation (rows 167, 168).
  - *Allowing a payload with an unusable id, as `require-routing-read.sh` does.* Rejected (M5).
  - *Delivering the parts' text in the deny reason instead of asking for a Read.* It would need no recorder. Rejected as the delivery channel: a deny fires at the round's terminal action (row 43), after the decisions the parts inform, so a round that skipped the Read would get the text only at its end (row 120).
  - *A per-action table in the spine, so each action requires only the parts that govern it.* Rejected by the engineer for the fixed gate (row 130).
- **A9. Cursor rules or Cursor's native skills.** Rejected: each serves the Cursor host alone, so Claude Code still needs A2 (row 138).

**What the source check found** (reported by this session's research, not re-read here; row 6). A2 is the hybrid these sources point to: agent-elected reads that the harness checks, with a ranged read refused (M3).
- Deterministic, always harness-side: Aider's `--read`, Continue's `alwaysApply` and glob rules, nested `AGENTS.md`.
- Advisory, agent-elected: Continue's description rules, Cline's memory bank, Microsoft Agent Framework's `read_skill_resource`, and obra/superpowers' bootstrap. Superpowers' README concedes that a session compacting over its first turn loses the bootstrap.
- Anthropic's guidance, also advisory:
  - Keep `SKILL.md` under 500 lines.
  - Keep references one level deep.
  - Give a file past 100 lines a table of contents, because Claude may read it partially.

**After a compaction mid-review.** The spine tells the agent to Read every part again before continuing, while it stays in the pool (G1). The manual pool is about three times the automatic one, so a spine drop is chiefly an auto-compaction case.
- For a main context, the repo's existing compact block already tells the agent to re-read the `SKILL.md` of each loaded skill whose step it continues, and lists that path, whether or not the spine stayed in the pool (rows 149, 164). The spine then points at the parts. A subagent's own compaction fires the event that block's hook runs on (row 167), and the hook tests only the event's source (`restore-session-state-on-compact.sh:35`). The block is built from the main transcript alone, and whether it reaches the subagent is unmeasured (row 164).
- M3 clears the compacted context's credit, so that context's next gated action denies until every part is read again, naming the spine first (M4).
- The deny reaches only a context whose credit the compaction cleared, and only at a gated action, after the decisions the parts inform. A failed clear and a compaction under Cursor each leave credit standing. The gate then allows with neither the parts' nor the spine's text in context, and the gate header's known gaps list each case (M4).
- A line in each part telling the agent to re-invoke a missing spine was set aside. A compaction can return a part as a path alone, as it did every file phase 0 measured. It returns at most five files (row 169). Such a line can therefore be absent from context exactly when it would be needed. The deny's own spine line covers that case.
- On 2.1.353 a re-Read returned the whole file after a manual `/compact` and after an automatic compaction (row 167). Both are headless measurements, and an interactive session is assumed to behave alike (row 165).

**What the move costs in context.** Token figures are estimates, characters divided by 4. Every part together comes to about 22,000, from row 26's unverified section counts, until Verification 15 measures the files.
- A context's first round: today it loads the whole `SKILL.md` (A3 gives its size). Under A2 it loads the spine and reads every part before its first gated action, about the same, the round-cap and disposition parts included on a clean round. A routed round does this in its own fresh `review-orchestrator` context.
- A later invocation in the same context, before any compaction: with unchanged content, today and A2 alike add a short already-loaded note (row 136). `/ready-for-review`'s cumulative pass and `/review-pr`'s pass add arguments a bare invocation lacks (row 145), and per the docs such a re-invocation appends the whole content again (G1). Today that is the whole skill. Under A2 it is the spine alone, because the parts stay credited. That saving rests on the docs and is unmeasured.
- After each compaction a round continues past, A2 re-reads every part. Today the harness re-attaches the skill within the pool instead. A manual `/compact` on 2.1.353 kept a smaller over-cap skill whole (G2). Under auto-compaction the docs cut each skill to its first 5,000 tokens, or it drops from the pool (G1, G2), and either loses the text A2's re-read restores.
- A compaction can also return up to five files (row 169). A part that comes back with its text is in context twice once the gate's re-Read runs. Whether any part comes back that way is unmeasured (row 176), so these figures leave it out.
- So A2 trims a context's load only in the different-arguments case. Otherwise its gain is the pool, as A2's pros state.
- A part's limit is `check-skill-length.sh`'s 19,000-character default arm, reused for parts (M6, row 23). It was derived for a skill's re-attach cut (G2), not for a file's re-attach, which follows its own 5,000-token vendor limit (row 169).

### code-review's first-pass seams (phase 2)

Every moved section moves whole, keeping its heading text. A part holds one or more base line ranges, each cut at a section or paragraph boundary and joined in base order. `SPAWNING.md` and `CHANGE_TYPES.md` each join two non-adjacent ranges. Two sections are larger than one part can hold and split at a paragraph boundary, the second half under a new heading. Line numbers are `code-review/SKILL.md` at 4c213b58.

The spine keeps:
- the frontmatter and intro (L1-7);
- Step 0 (L9-21);
- Step 0.1 (L23-27), because it is each round's first action and holds post-compaction round recovery (row 28);
- Step 0.5 (L29-31);
- Step 1 (L55-69);
- Exclusions (L227-231);
- Output format (L233-256);
- Step — Record review completion (L520-551), because `test_require_code_review.py` reads its HOOK_TEST_FIXTURE from `SKILL.md` (row 53).

A new parts section after Step 0.5 names, in prose, each part file and the sections it holds, as the map of where each moved section now lives, and holds a round-order index.
- The index lists every step of a round in execution order, one line each. Each entry names the file and heading that hold the step as a citation the citation test resolves: the part-qualified form (M2) for a part, `` `code-review/SKILL.md` § "<heading>" `` for a kept section.
- Where execution order differs from file order, the index shows the execution order. Each disposition's ledger append lands before any fix dispatch and before findings persistence (`code-review/SKILL.md:441`). A round-cap CONSULT row lands before the denied spawn is retried (`:333`).
- The index is the spine's one restatement of the parts' content, kept because the spine is the only text of the skill the re-attach pool can return (row 14), and a compaction returns at most five of the eight parts as files (row 169).
- A forbidden-action callout never leaves its section, and the spine's kept sections keep theirs.

| Part, `parts/<NAME>.md` | Holds |
|---|---|
| `CHECKLIST.md` | Step 1.5 (L71-85), Base checklist (L87-159) |
| `DOMAINS.md` | the six Domain sections (L161-225) |
| `SPAWNING.md` | Step 0.6 with its SCOPE_RULE blocks (L33-53); Ripple effect triage through the prior-decisions paragraph (L258-281) |
| `CHANGE_TYPES.md` | Ripple effect triage from "The Change type column" (L283-319), under a new heading; Item ownership (L480-518) |
| `LEDGER.md` | Review-narrative ledger (L439-470), Review-findings persistence (L472-478) |
| `ROUND_CAP.md` | Round-cap architect consult (L321-334) |
| `DISPOSITION.md` | Reconciliation (L336-351); Finding disposition through the contradiction route (L353-394) |
| `DEFER_AND_CHALLENGE.md` | Finding disposition from the DEFER criteria through the disposition challenge (L396-437), under a new heading |

The dispatch's section counts put the kept sections near 12,000 characters, which leaves room for the parts section and the index under the cap (row 26). The split points are estimates, and Verification measures every file. A part over 19,000 characters cuts at its nearest earlier paragraph boundary, and the rest becomes a new part that the parts section and the index name.

Only text a file boundary breaks changes, plus two added sentences:

- A positional reference that now crosses a file ("above", "below", "the table under *Ripple effect triage*") names its target in the part-qualified citation form (M2).
- The disposition challenge's `MODE=challenge` prompt passes "this file's path" as the rules a row must meet (L423). It passes the paths of `DISPOSITION.md` and `DEFER_AND_CHALLENGE.md` instead.
- Step 0.1 gains one sentence: unless this context has read every part since its last compaction, Read each one whole now, because the gate denies any append or marker write until it has.
- Record review completion gains one sentence: a round that reaches this step ends with a `review-ledger.sh append code-review` row, CLEAN or a disposition, whose syntax is in `parts/LEDGER.md`.
- The phase 2 commit message lists every rewritten line as an (old line, new line) pair, and Verification 16 checks the move against that list.

### Cross-references, tests and open PRs (phase 2)

- Each live citation re-points, in the part-qualified form (M2), to the part holding the content it relies on, which is not always the part holding the cited heading. The sites:
  - `ready-for-review/SKILL.md:20,88,125,152`
  - `review-pr/SKILL.md:111,123`
  - `review-pr/REFERENCES.md:625`
  - `plan-review/REFERENCES.md:48,59`
  - `subagent-delegation/SKILL.md:204,215`
  - `review-orchestrator.md:17`
  - `skill-fidelity-reviewer.md:58,102`
  - the deny text at `require-architect-consult.sh:140`
  - the comments at `_review-ledger-lib.sh:13,22,28`
  - `docs/hooks.md:178`
  - `docs/scripts.md:229,321`
  - `docs/cost-levers-considered.md:703,710`
- Code that reads moved content reads the part (row 54):
  - `helpers.py`'s `change_type_table_rows` (`:257-259`) reads `CHANGE_TYPES.md`.
  - `evals/run_skill_evals.py`'s `extract_governing_rule` (`:870-905`) searches a skill's parts after its `SKILL.md` for a `DISPOSITION_RULE` anchor, and `evals/README.md` says so.
  - `test_hook_alignment.py:442-460` pins the round-cap heading in `ROUND_CAP.md`.
- Citations of Step 0.1, Step 1, Output format and Record review completion stay. Phase 2 edits no record under `.claude/plans/` or `docs/design-decisions/` that predates this plan, and adds only the context-cost sizes and Verification 13's re-Read result to `gated-skill-parts.md`, which phase 1a creates (M6). The only edits to an older record there are phase 1b's: the dated supersession lines, and the gated-set statements in `skill-review-gate-disarms-on-empty-base-relative-diff.md` (M6).
- A test that reads a moved section reads the part that now holds it. `_skill_file("code-review")` keeps meaning the spine, so each test pins where its text lives.
- CI coverage:
  - The citation test resolves skill-tree citations, parts included, once phase 1 lands (M6).
  - A new resolution test in `test_doc_cross_references.py` resolves every re-pointed citation at the non-skill sites above, the `require-architect-consult.sh` deny text included.
  - Anything else relies on Verification 20's repo-wide `git grep`.

### Assumption ledger

**Root:** Seven `SKILL.md` files exceed the 19,000-character cap. After a compaction Claude Code can re-attach only the first ~20,000 UTF-16 units of each, as measured on 2.1.337 and as the docs' 5,000-token per-skill keep states (G2), or drop one whole from the shared pool (G1), and its later steps are then absent. Bringing them under the cap must move prose without deleting it, and must make reading the moved prose unskippable at the step that needs it.

**Givens:**
- G1. After a compaction Claude Code re-attaches invoked skills whole, most recently invoked first, into a combined pool, so older skills drop whole. Measured on 2.1.353 and read once, with tokens estimated as characters divided by 4 (row 136):
  - Under auto-compaction the pool is about 25,000 estimated tokens, as the docs state. The two runs together bound it between 23,982 and 28,482.
  - Under a manual `/compact` it is about 72,000 to 76,000.
  - Re-invoking a skill with unchanged content adds only a short already-loaded note, and re-invoking a dropped skill returns its full body. Either moves the skill to most recent.
  - Unmeasured: the docs add that a re-invocation whose content differs, as changed arguments make it, appends the whole content again. `code-review`'s cumulative and `/review-pr` passes invoke it with arguments a bare invocation lacks (row 145).
  - The pool figures assume 4 characters per token. That estimate ran about threefold low on phase 0's hexadecimal text, and the measured skills' content is unrecorded, so the figures' error is unknown. A3's rejection still holds on the docs' 25,000-token limit and on Cursor parity (rows 171, 178).

  Reason: vendor behavior, measured on 2.1.353 (row 136). The pool is quoted from the skills docs' "Skill content lifecycle" at `docs/design-decisions/skill-character-cap-for-compaction-reinjection.md:13` and restated at `:25`, `:39`. The re-invocation behavior is from the same docs section as this session read it. The note is also corroborated on the Skill-tool path, where a call on an already-loaded skill wrote no skill-load record (`docs/precompact-hook-behavior.md:149`).
- G2. The per-skill cut is vendor behavior that can move. No mechanism here depends on a cut figure, because each holds under a pool drop (G1).
  - On 2.1.337, `evals/measure_skill_reinjection.py` cut a 40,000-code-point skill at exactly 20,000 UTF-16 units after a manual `/compact` (`skill-character-cap-for-compaction-reinjection.md:27`; `evals/measure_skill_reinjection.py:7`).
  - On 2.1.353, a manual `/compact` kept a 39,983-character skill whole, with no cut (row 136).
  - Under auto-compaction the docs cut each skill to its first 5,000 tokens. That is unmeasured: neither 2.1.353 auto run kept the large skill, and row 136 does not record where it fell in either run's invocation order.
  - The 19,000-character cap and its count are fixed by `check-skill-length.sh`, and the cap belongs to that merged decision.

  The two manual results disagree, and the disagreement is unresolved. The second came from an ad hoc probe read once, not from the committed instrument, so it cannot tell a vendor change from a method difference. Phase 0 re-takes neither result, and the automatic cut stays unmeasured (row 160). Reason: vendor implementation, measured at the sites cited above.
- G3. Only a hook can deny a tool call, a hook fires only on an action the agent takes, and this repo's gates guard a cooperative agent. Reason: the vendor's hook model, and the repo's threat model in `.claude/rules/hook-conventions.md` § "Hook threat model".

**Mechanisms:**
- **M1. Gated parts are the mechanism.** A hook pair is heavier than a prose pointer, so lighter primitives were checked first. A1's pointer, A5's `!` inlining and A8's in-script check are those primitives, and each fails for the reason its entry gives.

  anchors: root, row4, row5, row6, row8, row9, row14
- **M2. Parts layout.**
  - A part is `claude-skills/skills/<skill>/parts/<NAME>.md`, where `<NAME>` matches `[A-Z][A-Z0-9_]*`. It has no frontmatter, a heading as its first line, and at most 19,000 characters through `check-skill-length.sh`'s default arm (M6).
  - A part holds one or more base line ranges, each cut at a section or paragraph boundary, joined in base order.
  - The gate requires every part file (M4), so no table says which parts an action needs and nothing parses one. The spine's map of the parts is prose.
  - The part-qualified citation form is `` `<skill>/parts/<NAME>.md` § "<heading>" ``. Phase 1 defines it in the citation grammar (M6), so no call site invents its own.

  anchors: row4, row23, row130
- **M3. Recorder, `claude/.claude/hooks/track-skill-part-reads.sh`.** `hook-class: informational`, and it always exits 0.
  - PostToolUse, matcher Read. A pure-bash test of the raw payload for `/parts/` drops every other Read before `_lib.sh` or `jq` runs. That test sits above the bootstrap, so it stays bash-3.2-parseable. The recorder credits only a payload whose tool name is `Read`, its own filter beside the matcher.
  - `python3 -I skill_parts.py record` runs under `_lib_capped` (row 47). It reads the payload on stdin as bytes, and `json.loads` decodes them itself, so the locale never decodes a part's non-ASCII text. It credits a Read only when both of these hold:
    - The path's last four components, split lexically, are `skills`, `<skill>`, `parts` and `<NAME>.md`. `<skill>` must be a safe path component and `<NAME>` must match M2's spelling whole. Because the split is lexical, a Read through a symlinked component, as the stow layout gives, credits.
    - The read is whole by value, not by key presence: `offset` is absent or at most 1, and `limit` is absent or at least the file's line count. The line count is the file's newline count plus one, the Read tool's own `totalLines` (row 182), so a last line with no newline still counts. A Read with `limit` set does not credit when the recorder cannot read the file's line count.
  - The recorder does not check the response body, so an absent, empty, error or unrecognized one still credits. It has no stub check, because phase 0 observed no unchanged-file stub (row 167). If Verification 13 or 21 shows one (row 165), the engineer decides whether the recorder gains a check, because refusing a stub after a compaction cleared the part's credit leaves a deny no Read clears (M5).
  - The credit is an empty file at `<config dir>/.skill-part-reads.d/<session_id>/<agent_id, or main>/<skill>/<NAME>.md`.
    - Both ids are validated as `_lib_valid_session_id_component` validates a session id, in bash and in Python.
    - An empty `agent_id` reads as absent, so its context is `main`, as the existing agent bars read it (row 67).
    - The write refuses a symlink, dangling or not, at or under `<config dir>/.skill-part-reads.d` on its path, the credit file's own name included. The config dir path above it may itself be a symlink.
  - Compact arm:
    - SessionStart, matcher `compact`, paired with a `.source == "compact"` self-filter as `restore-session-state-on-compact.sh:9` pairs its own.
    - `skill_parts.py clear` removes the credit of the context the event names, `main` when it carries no `agent_id`.
    - `clear` looks under the `session_id` the event carries. In phase 0's one subagent compaction, a headless one, that id was the one on the subagent's Read events, so `clear` finds the subagent's credit (row 180).
    - A failed `clear`, on a refused symlink, a failed removal or a `_lib_capped` kill, leaves some or all of that context's credit in place. It does not fail toward denial, because that would need state the recorder does not keep.
    - The arm writes nothing to stdout (row 163).
    - Neither `clear` nor `resume` joins the matcher or the self-filter (row 167). `/clear` gave a new session id, which starts with no credit. The resumed session kept its id and still held its Read. Both were headless sessions, and an interactive one is assumed to behave alike (row 174).
  - Credit accumulates with no eviction: one directory per session and one per context, holding at most one empty file per part. The design record records this as accepted.
  - CLI: `record --config-dir=<dir> --session=<id> --context=<id or main>` takes the payload on stdin. `clear --config-dir=<dir> --session=<id> [--context=<id or main>]` removes only inside the validated session directory, and refuses a symlink at or under `<config dir>/.skill-part-reads.d` as the write does. The `=` form keeps an id starting with `-`, which the validator accepts (`_lib.sh:952`), from reading as a flag.
    - A subcommand that detects its own failure, a refused symlink included, logs one stderr line and exits 0. The hook logs one only when `_lib_capped` returns non-zero, beside any "Killed" line bash adds after a cap kill (`_lib.sh:126-128`).

  anchors: row9, row10, row14, row16, row17, row47, row67, row88, row98, row163, row165, row167, row174, row175, row180, row182
- **M4. Gate, `claude/.claude/hooks/require-skill-part-read.sh`.** PreToolUse, matcher Bash, `hook-class: gate`, `tier-threat-model: cooperative`. It is bash only and starts no Python.
  - The tier follows `require-routing-read.sh` (row 31). Its header states the rationale one fact per sentence:
    - The gate guards a cooperative agent's skip.
    - A bypass leaves an under-informed review that later rounds can still catch.
    - A `review-pr` pass puts third-party PR content in the agent's context. The gate does not defend against steered input; that is accepted risk.
    - Findings post only on the human's explicit approval (row 58).
  - Registration: `"onFailure": "block"` and `"timeout": 20`, with the script ending in a column-0 unconditional `exit 0`, as a new gate must (row 70).
    - Under `onFailure`, a gate that times out blocks the call.
    - `timeout` is 20, the value `settings.json:267` and `:591` use. The gate's two capped `jq` calls hang for at most about 10 seconds together (`_lib.sh:39-40`), so 20 bounds only a hang elsewhere.
    - If the harness enforces a configured value, which row 92 leaves unverified, the bound does not rest on its 600-second default. Phase 0 showed only that the value outlasts an 11-second handler (row 167).
  - The script sets `pipefail` before its `_lib.sh` bootstrap, as `block-gh-pr-merge.sh:34` does, because `_lib_split_fragments` reports a failed first `sed` stage only under it (`_lib.sh:2714-2715`).
  - Order: the `_lib.sh` bootstrap, `_lib_parse_tool_input_or_deny` (row 46), a filter that allows any tool name but `Bash`, as `require-code-review.sh:78` has (row 179), a bash `case` that allows any command naming neither `marker.sh` nor `review-ledger.sh`, then the steps below in their order.
  - Gated commands: a command is gated when any of four `_lib_command_invokes_tool_subcmd` calls, for `review-ledger.sh append` and for `marker.sh write` followed by `code-review`, `cumulative-review` or `review-pr`, returns 0. A status 2 with no 0 allows, because no Read could clear a deny there (M5). It logs `require-skill-part-read: command matcher failed (status 2); allowing`.
    - Every append is gated, whatever its target, disposition or flags, because the matcher compares only the words after the script name that are not flags (rows 45, 72). `review-ledger.sh` accepts no target but `code-review` (row 121), so the gate needs no target check.
    - Quoted or heredoc text in which `review-ledger.sh append` starts a fragment gates its command too (row 72). That costs a Read of the parts, never a skip.
    - A marker write is gated only when its name, after quote stripping, is one of the three closing names. The shape gate denies a command starting with `marker.sh`'s path whose write names anything but a literal name it lists (row 131).
  - Paths: the gate builds the spine path `<config dir>/skills/code-review/SKILL.md` and the parts directory `<config dir>/skills/code-review/parts` inline, with `<config dir>` from `_lib_config_dir` (row 162).
  - Part list: the gate globs the parts directory's `*.md` and keeps a file only when its whole name matches M2's spelling, `^[A-Z][A-Z0-9_]*\.md$`.
    - An unresolvable config dir allows.
    - The bracket classes list every character rather than a range, as `_LIB_SESSION_ID_COMPONENT_CHAR_REGEX` does (`_lib.sh:3491-3496`), because a range can widen past ASCII under a collating locale.
    - The glob follows the installed `skills` link (row 129), and each path the gate names is that lexical path, never a resolved one.
    - A listed file that is not a regular readable file is skipped, with one stderr line naming it (M5).
    - With no part left, the gate allows.
  - Ids: a payload whose `session_id` is missing or invalid, or whose `agent_id` is non-empty and invalid, denies with the unusable-id text below. An empty `agent_id` reads as absent, so its context is `main` (row 67).
  - Credit: the context's credit directory is `<config dir>/.skill-part-reads.d/<session_id>/<agent_id, or main>/code-review/`.
    - The gate first applies the recorder's symlink refusal (M3). A symlink, dangling or not, at `.skill-part-reads.d`, at any directory under it down to and including the credit directory, or at a listed part's credit-file name, counts as a credit directory the gate cannot write.
    - Otherwise the gate creates the directory when it is absent. A failed creation, or a directory it cannot write, allows with one stderr line (M5).
    - A part is credited when an entry of its name exists there, whatever its type, so an entry the recorder cannot write over never leaves a part uncreditable (M3).
  - The uncredited-part deny, and only it, first names the spine's lexical path as the round's step order. It tells the agent to Read the spine whole first if the skill's step order is not in its context, because the skill's text may no longer be there. The gate asks no credit for the spine and does not check it exists. Under auto-compaction the spine can drop from the re-attach pool (G1).
  - That deny then lists each uncredited part's absolute path and says these parts govern this action. Its instructions, one per item:
    - read each listed part now with the Read tool, whole, with no offset or limit, because a Bash read does not count, then retry;
    - if the retry's deny lists the same parts again, the recorder is not crediting, so stop and report this deny to the engineer;
    - do not write under `.skill-part-reads.d` or write a marker by hand;
    - a subagent's credit is its own, and its parent's reads do not count.
  - The unusable-id deny says instead: the payload carries no usable session or context id, so stop and report this deny to the engineer. It names neither the spine nor any part, and no parse-failure deny does either.
  - Fail posture, stated once in the header:

    | State | Result |
    |---|---|
    | On any Bash call: empty stdin, malformed JSON, non-object `tool_input`, `_lib.sh` missing, or a `jq` cap kill or missing `jq` binary during the parse | deny, as every gate (row 46; `_lib.sh:484`), naming neither the spine nor any part |
    | The tool name is not `Bash` | allow |
    | The command names neither script, or every matcher call returns 1 | allow |
    | No matcher call returns 0, and at least one returns 2 | allow, one stderr line |
    | Config dir unresolvable | allow |
    | A listed part file is unreadable or not a regular file | that part is skipped, with one stderr line naming it |
    | No readable part file under `<config dir>/skills/code-review/parts/` | allow |
    | A gated command with at least one readable part file, whose `session_id` is missing or invalid, or whose `agent_id` is non-empty and invalid | deny, stop-and-report text (M5), naming neither the spine nor any part |
    | The credit directory cannot be created or written, or a symlink the recorder refuses (M3) lies on the path to a listed part's credit file | allow, one stderr line |
    | Every part is credited to this context | allow |
    | Otherwise | deny naming the spine first, then each uncredited part |

  - The header's known gaps, one per item:
    - A wrapper such as `bash -c`, whose command word the matcher reads as the wrapper, or any grouping, brace-expansion or indirection shape that command-text matching misses.
    - A reserved word or `{` ahead of the invocation, such as `then`, `do`, `if` or `!`.
    - An invocation after a bare `&`, which `_lib_split_fragments` leaves unsplit (GH-1063).
    - A `marker.sh write` that spells a closing name other than literally, such as through a variable, which the shape gate denies only in a command starting with the script's path (row 131).
    - A round that ends with no append and no marker write (row 44).
    - A fork or nested session whose payload lacks `agent_id` and reads as main.
    - An agent that reads a part and ignores it.
    - The spine Read the deny asks for is not enforced: a context that has read every part passes with the spine unread.
    - A credited Read may have returned no content, an unchanged-file stub included, because the recorder does not check the response body.
    - Credit files are writable by any agent through Write, Edit or Bash.
    - Credit keys on a path suffix, so a Read of a stale worktree copy or a scratch copy of a part credits.
    - Editing a part does not expire its credit.
    - Under Cursor, parent and subagent credit conflate (M8).
    - Under Cursor, credit survives a compaction (M8).
    - Under Cursor, a ranged Read credits as whole, because its payload carries neither `offset` nor `limit` (M8, row 168). The engineer accepted this gap (row 172).
    - Under Cursor, neither this gate nor the recorder has been seen to receive its payload in a live host (M8, row 173). On the one host observed, one session's diagnostic hook and log give this evidence of a delivery that leaves an adapter entry with no payload (rows 170, 177):
      - observed on `beforeSubmitPrompt`;
      - inferred for `sessionStart` and for `preToolUse`, this gate's event;
      - not established for `postToolUse`, the recorder's event.
    - Under Cursor with no adapter installed, the gate allows every call, because the imported copy sees the tool name `Shell` (M8, row 179).
    - A compaction whose credit clear failed (M3).
    - The compaction, `/clear`, resume and id behavior the gate rests on was measured in headless sessions only (row 174).
    - A Read result evicted from context without a compaction, which no hook event reports. This item names the cases phase 0 did not measure:
      - a trigger tied to idle time (M9's G);
      - a context larger than 200,000 tokens (row 104);
      - any Cursor context (row 168).
    - A conversation rewound, or resumed from an earlier message, to a point before a part's Read, two harness features `.claude/plans/precompact-compaction-instructions.md:1036` names. The compact arm clears credit only on a compaction, so where the session id is kept, credit stands over text the context no longer holds. Whether either feature keeps the id or fires a `SessionStart` is unmeasured.
    - A harness that stops delivering PostToolUse Read events, or starts sending a `session_id` or non-empty `agent_id` that fails validation, or a recorder that cannot run, denies every gated action until fixed (M5).
  - Every stow consumer gets both hooks. Until phase 2 adds `code-review/parts/`, the gate allows everything. After it, every `review-ledger.sh append` and the three closing writes are gated.
  - The gate names `code-review`'s parts directory and its four actions in its own code. A later skill's plan edits the gate for that skill's parts and actions (row 132).
  - Call sites, from the skill and agent files, each a parameter of the round-trip test (Verification 18). Each gated command requires every part, read in the context that runs it:

    | Context | Gated command |
    |---|---|
    | Main session, inline round (routing off, or invoked `unrouted`), Step 0.1's short-circuit included | any `review-ledger.sh append`; `marker.sh write code-review` |
    | `review-orchestrator` subagent (row 9), under its own `agent_id` | the same appends and `marker.sh write code-review` |
    | Main session after an orchestrator `HALT:` (row 56) | an answer append: a `--stop` row, a STOP row, or a SETTLED `--decided-by engineer` row |
    | Main session, a `no-match` fix dispatched by the parent (`subagent-delegation/SKILL.md:214`), if it logs an ADDRESS row there | `ADDRESS` append |
    | Main session, `/ready-for-review` cumulative pass, `unrouted` (row 55) | appends with `--pass-kind cumulative`; `marker.sh write cumulative-review` |
    | Main session, `/review-pr` pass, `unrouted` (row 55) | appends with `--pass-kind review-pr`; `marker.sh write review-pr` |

    - A `no-match` fix's ADDRESS row costs main a read of every part. That is accepted: routing defaults off, and main's credit then covers every later row until its next compaction.
    - The `/ready-for-review` step-4 consult makes no CONSULT row (`code-review/SKILL.md:333`), so it reaches no gate.

  anchors: row8, row9, row13, row31, row39, row43, row44, row45, row46, row55, row56, row57, row58, row65, row67, row70, row71, row72, row92, row95, row104, row121, row129, row130, row131, row132, row136, row162, row167, row168, row170, row172, row173, row174, row175, row177, row179, row180
- **M5. Liveness: for a parsed payload with valid ids, every deny is one a whole-file Read clears.** The kill switch left scope (row 37), and the gate gets no backstop that allows after repeated denials (row 42). Liveness comes from what the gate denies, not from a way out.
  - The gate header states two facts:
    - for a payload the gate parses with valid session and context ids, every deny is one that a whole-file Read the recorder observes clears;
    - the spine path a deny names first is advisory, because the gate neither credits the spine nor checks it exists.
  - M4's part skip, credit-directory allow and deny text, with M3's credit conditions, make the first fact hold. The gate denies on such a payload only when every named part exists and is readable, the credit directory is writable, and no symlink the recorder refuses lies on the path to a named part's credit file.
  - An unparseable payload's deny, which no Read clears, is the one every gate makes (M4).
  - A gated command, with parts present, on a payload with an unusable id, denies, and no Read clears that deny. The engineer left this choice to the architect (row 65), and the reasons are these:
    - Credit grants an exception to a standing deny. The repo's gates of that shape withhold the exception on an unusable id, and only a gate whose state turns enforcement on allows (row 66).
    - An allow there would be a silent skip (row 5), noticed only through a stderr line.
    - Every id phase 0 logged passed the validator (rows 167, 168). That sample is headless Claude Code sessions with one subagent type, and one Cursor conversation (row 174). A harness change, or a kind of session or agent outside the sample, could still trip the deny, which its stop-and-report text surfaces at once.
  - Three of M4's known gaps leave a deny no Read clears. Each surfaces through a stop-and-report instruction: the unusable-id deny's text, the uncredited-part deny's instruction to stop when a retry lists the same parts, or the Cursor shim's own deny text.
    - A harness change, or an id from a kind of session or agent phase 0 did not sample, accepted by the decision above.
    - A Cursor host that does not hand the adapter's entries their payloads (M8, row 173). With no `preToolUse` payload, the shim denies every Shell call before this gate runs. With no `postToolUse` payload, the recorder never credits.
    - A recorder that cannot run on a `python3` missing or below the README's floor, accepted because the hooks are unsupported there (`docs/hooks.md` § "Python version").
  - `docs/design-decisions/gated-skill-parts.md` carries a Liveness section, the one home of the recovery text. There is no `docs/hooks.md` deadlock-recovery entry and no config key (row 37). The section holds:
    - the decision and its reason;
    - the symptom: a deny naming the same parts right after whole-file Reads in the same context, countable through the gate's `denials.py` label. Under Cursor, a `payload-malformed` deny comes from the shim, not this gate, and points at payload delivery (M8);
    - the trigger to re-measure: a Claude Code or Cursor adapter version change re-runs the round-trip test, re-measures by the method `docs/skill-part-loading-behavior.md` records, and re-checks for an unchanged-file stub. The round-trip test starts at the shim, so a Cursor change also needs a live check that both arms' events arrive;
    - human recovery: commit from a separate terminal, then pull the fix or revert the gate change in the checkout;
    - the reopen condition: revisit a bounded allow if the symptom is seen in real use.

  anchors: row5, row16, row17, row37, row42, row65, row66, row67, row167, row168, row173, row174
- **M6. Parts join every consumer of skill files, each through one pattern.**
  - `check-skill-length.sh`'s regex gains `^claude-skills/skills/[^/]+/parts/[^/]+\.md$`, which falls to the `*)` 19,000-character arm. The plugin ships no copy of that regex (row 59).
  - Skill review, so moving most of `code-review` into parts does not take it out of the behavioral-equivalence gate (row 24):
    - `require-skill-review.sh` gains a third pathspec, `claude-skills/skills/*/parts/*.md`, with no frontmatter check, as `ROUTING.md`'s arm has (row 60). The one listing that covers `ROUTING.md` takes it as a second pathspec, so parts share that listing's disarm and its failure deny, and the hook makes no new git call. A separate parts listing was set aside: it puts the documented worst case at 601s, over the 600s hook timeout, and adds a status check that a writer can leave out (row 187). `marker.sh`'s `SKILL_REVIEW_PATHSPECS` gains the same pathspec.
    - `skill-review/SKILL.md:131` and `:192-200` name it, and items 1-4 do not apply to a part, as for `ROUTING.md`.
    - `skill-management` rises from 6.0.0 to 6.1.0, a minor bump for a broadened trigger. `marketplace.json` carries no version for it and stays untouched (row 59). The phase 1b PR body carries `plugin-semver`'s "Post-merge refresh command" section verbatim.
    - An installed plugin older than 6.1.0 hashes no part, while a pulled `marker.sh` does. A commit that stages a part beside a `SKILL.md` then keeps denying after a fresh review, and a part-only commit passes unreviewed. Two places tell an installer:
      - `CHANGELOG.md`'s 1b entry gives both outcomes, the version bump with its old version read from `plugin.json`, and the refresh steps `docs/hooks.md` § "Gate deadlock recovery" gives;
      - that section's skill-review paragraph limits the mismatch to a merge, cherry-pick or rebase, and 1b extends it to an ordinary commit that stages a part.
  - Text that states what the two gates cover includes parts:
    - the skill-review deny, and `marker.sh`'s could-not-hash and nothing-to-review messages, name the staged skill files, not a `SKILL.md` diff that a part-only commit lacks;
    - the header and pathspec comments in `require-skill-review.sh`, `marker.sh` and `check-skill-length.sh`;
    - `docs/hooks.md`'s `require-skill-review.sh` entry, in its trigger and in what its marker is keyed to, and its `check-skill-length.sh` entry, which gives parts the `SKILL.md` character limit;
    - the `require-skill-review.sh` recipe in `docs/hooks.md` § "Gate deadlock recovery", which unstages only `SKILL.md` today, covers every staged file that gate covers, because a part or `ROUTING.md` left staged keeps the deny;
    - `skill-review-gate-disarms-on-empty-base-relative-diff.md`, in place, where its opening paragraph and its "Why no empty-base sentinel exists here" section state the gated set. Its "Latency" section stays as it is, because no git call is added.
  - Neither dispatch 1b nor phase 2 changes local test selection. A part change selects no skill test and CI runs them, as for a `SKILL.md` body edit with no override entry (rows 188, 189, 190). An added-tests entry for parts was set aside, because it would select more for a part than for the skill it was cut from.
  - Corpora: `_skill_md_helpers.py` gains `_all_skill_runtime_files()` and `_all_skill_runtime_paths()`. Each returns `_all_skill_md_files()`'s or `_all_skill_md_paths()`'s `SKILL.md` list plus the single-level `parts/*.md` beside each listed `SKILL.md`, because the two existing helpers span different roots (row 74).
    - Each caller row 74 names moves to its helper's runtime variant: `test_skill_citation_grammar.py`, `test_skill_url_placement.py`, `test_skills.py`, `test_review_scope_rules.py`, `test_per_account_path_contracts.py`, `test_review_dispatch_contracts.py` and `test_ready_for_review_skill.py`.
    - A moved scan that takes the skill's name from the parent directory, as `test_skills.py:834` and `test_review_scope_rules.py:176` and `:363` do, gets a part's owning skill and not `parts`, through one helper in `_skill_md_helpers.py` that has its own test.
    - `test_forked_skills.py` stays on `_all_skill_md_files()`, because it reads only frontmatter, which a part lacks.
    - A test pins that each variant's `SKILL.md` subset equals its existing helper's output, and that a temp tree's `parts/*.md` joins each variant while `parts/<sub>/X.md` does not.
  - The citation test resolves the part-qualified form (M2).
  - A manifest test over the real tree asserts, for each skill with a `parts/` directory in any root `_all_skill_runtime_files()` spans:
    - it is the skill the gate names, `helpers.py`'s literal, under which the gate suites build their deny fixtures, and the failure message names `require-skill-part-read.sh`;
    - every file under it is a `<NAME>.md` in M2's spelling, so no part is silently left out of the gate's glob;
    - every level-two heading in the spine and in each part, and each part's first heading, is named by at least one round-order index entry, the spine's parts section excepted;
    - every index entry is a citation the citation test resolves.
  - Each new scan gets a permanent seeded-violation control in a temp tree, so it cannot pass vacuously before phase 2:
    - a `parts/` directory under a skill other than `code-review`, in the stowed root and in a plugin root;
    - a part file whose name fails M2's spelling;
    - a bad citation inside a part;
    - a dangling index entry;
    - an unindexed heading.
  - Policy text (row 25):
    - `docs/skills.md` § "Skill architecture notes" is the one home for when a skill may use parts: only when the gate requires the part and the content cannot be shortened. The same edit makes these changes:
      - the `:176` bullet on co-located files names gated parts as a runtime role;
      - `:177`'s "Shorten first, do not extract" changes to say that shortening still comes first, and that extraction is allowed only to a gated part under this section's rule;
      - `:177`'s `#1686` clause points at the new design record instead;
      - the `:179` "last-resort exception" framing is retired.
    - `.claude/rules/skill-and-agent-self-review.md`, in one edit:
      - the "No shared partials" paragraph (line 23) shrinks to a one-sentence pointer to that section;
      - the "At a length cap" paragraph (line 25) keeps its imperative and its pointer, and gains one clause for parts;
      - `paths:` gains `claude-skills/skills/*/parts/*.md`.
    - `.claude/rules/citation-grammar.md` and `.claude/rules/review-pipeline-dispatch.md` gain the same `paths:` glob, and the second's `SKILL.md` bullet names parts in the trigger the hook enforces.
    - `no-shared-skill-partials.md` gains one dated line in the "Superseded in part by" shape of its `:5` line, linking `gated-skill-parts.md`. It names the sentence it supersedes, paragraph 2's "Treat this as a last-resort exception … approaches the cap". Paragraph 2's "the correct first response to approaching it is to shorten the skill" still holds, so the line does not name it.
    - `skill-character-cap-for-compaction-reinjection.md` gains one dated line in the same shape, linking `docs/skill-part-loading-behavior.md` (row 144). Phase 1b writes it from phase 0's settled results, each scoped to the version and compaction trigger it was measured on:
      - For `:41`'s open question, a manual and an automatic compaction each re-attached a Read file by path alone (row 169), and a re-Read then returned the whole file (row 167).
      - For `:41`'s clause that the context-window passage names only invoked skills, the same page also names files Claude has read or edited (`docs/handoff-nudge.md` § "Why each criterion").
      - The line carries the size scope the new record below states, and names the re-attach of a file of 5,000 tokens or less as unmeasured (row 176).
      - It says it re-verifies none of the record's quoted docs, so their re-verify-by date stands.
    - A new record, `docs/design-decisions/gated-skill-parts.md`, holds:
      - the decision and its reasons;
      - a pointer to `docs/skill-part-loading-behavior.md` for the measurements behind the design (M9);
      - the size scope of the re-attach measurement (rows 169, 176):
        - a re-attach by path alone was seen only on files of about 18,000 characters, in contexts whose median rise for one whole-file Read was about 11,650 to 12,740 tokens. That figure is per context, not a count for each file;
        - the vendor's page says a file over 5,000 tokens comes back as a path without its content, and does not say what happens to a smaller one (`docs/handoff-nudge.md` § "Why each criterion");
        - no part's token size is known, so a part may come back as a path or with its text, and the gate asks for a re-Read either way;
        - what a re-Read returns after a part came back with its text is unmeasured. Phase 2 replaces this with Verification 13's result if that check exercised the case;
      - the Liveness section (M5);
      - the rollback order (M10);
      - the accepted credit growth (M3);
      - the context-cost tradeoff over one context's rounds, with the sizes Verification 15 measures. It names the Claude Code version each behavior below was measured on, says which behaviors rest on the vendor's docs alone, and points at `docs/skill-part-loading-behavior.md` for the measurements.
        - Before, the context's first `/code-review` loads the whole `SKILL.md`. A later invocation with unchanged content adds only a short already-loaded note. One with different arguments, as the cumulative and `/review-pr` passes make it, appends the whole content again, per the docs.
        - Before, a compaction re-attaches the skill within the pool or drops it. It states the docs' 5,000-token per-skill cut under auto-compaction as documented and unmeasured. Re-invoking the skill after a drop loads the whole body again.
        - After, the context reads the spine and every part before its first gated action. A later invocation adds the spine's note, or the spine again when its arguments differ, and no part is read again until the next compaction, after which every part is.
        - The move trims a context's load only in the different-arguments case. Otherwise it moves the text out of the skill re-attach pool, and each compaction a round continues past costs a re-read of the parts.
        - A compaction may also return up to five parts with their text, which the re-read then puts in context twice. The record states this as possible and unmeasured (row 176).
      - the coverage of the spine-dropped path: the deny's spine line is checked as text only, and no test drives a compaction that drops the spine and watches an agent follow it.
  - One home per fact:
    - `docs/skills.md`: when a skill may use parts.
    - The rule file: a pointer to `docs/skills.md`.
    - The design record: the contents listed above.
    - `docs/skill-part-loading-behavior.md`: the measured harness behavior, the observed payload shapes and the method that re-measures them.
    - The gate's header: its tier rationale, M5's two liveness facts, the fail posture and the known gaps.
    - The recorder's header: its credit conditions and failure behavior.
    - `docs/hooks.md`: one entry per hook pointing at the design record, plus the tier row and counts.
    - `README.md`: one hook gate table row.
    - `docs/cursor-adapter.md` § "Parity with Claude Code":
      - the session-only keying;
      - the compact gap;
      - the accepted ranged-Read gap (row 172);
      - that neither arm has been seen to receive its payload in a live host, with the per-event evidence and its one-session source as M4's known gap gives them (rows 170, 173, 177);
      - what each hook's imported copy does, and the Cursor builds the import's untranslated payload was observed on (rows 179, 181).
  - No durable text carries a plan label: no alternative or mechanism letter, ledger row number or phase number in a rule, doc, design record, hook header or comment.

  anchors: row23, row24, row25, row36, row59, row60, row74, row144, row145, row167, row169, row170, row172, row173, row176, row177, row179, row181
- **M7. `code-review` migration,** as the seams section above states.

  anchors: row4, row26, row28, row33, row43, row53, row54
- **M8. Cursor parity.** The recorder's Read arm and the gate's Bash arm ship as delivered Cursor arms, together or not at all (rows 40, 41). "Delivered" means the adapter generates the arm and its tests run it, not that a live Cursor host was seen to hand it a payload (row 177). No delivered arm pairs a Read recorder with a Bash gate today (row 50), so the shim round trip below is new coverage, not a precedent.
  - The Cursor product is now named Grok Build, with its docs at docs.grok.com (row 138). This plan keeps the name Cursor, as the repo's adapter and parity files do.
  - Both arms key credit on the session only. Neither script joins `AGENT_KEYED_HOOK_SCRIPTS`, so the shim passes neither an `agent_id`, and a Cursor subagent's call carries its parent's session id (row 48). Both arms therefore resolve the context `main`, and parent and subagent credit conflate. The gate header and `docs/cursor-adapter.md` § "Parity with Claude Code" state it.
  - `AGENT_FIELD_READERS` in `test_cursor_adapter_gates_twin_runs.py` lists both scripts as not agent-keyed, as its tripwire requires of any hook naming `AGENT_ID` (row 49). `hook-shim.py` is listed in Critical files so a change the round trip proves necessary stays inside the file limit. The design needs none.
  - No `core.py` sandbox entry: the credit directory has no agent-run writer (row 52).
  - The compact arm cannot ship yet (row 50). `.claude/rules/cursor-adapter-parity.md` raised that gap as an open decision, and the engineer chose to ship with the compact arm pending (row 34).
    - `parity-exceptions.json` lists only the compact registration, `SessionStart|compact|track-skill-part-reads.sh`, with reason `pending-phase` and phase `5b`, shaped like `restore-authorization-boundary-on-compact.sh`'s entry at `parity-exceptions.json:22`.
    - Until phase 5b delivers that arm, credit survives a compaction under Cursor, so a post-compaction Cursor session passes the gate on reads made before the boundary.
    - Cursor's `preCompact`, which the adapter maps to `PreCompact` (row 138), fired on an on-demand summary with a manual trigger and the conversation and session ids (row 168). Whether an automatic summary fires it is unmeasured.
    - The exception therefore stays, and phase 1 does not change. The result is input for the engineer on row 34's pending arm.
  - The round trip runs through the shim: a Cursor-shaped Read through the shim and the recorder, then a Cursor-shaped Shell call through the shim and the gate, for a main call and a marked subagent call. It asserts the documented conflation: a marked call's Read allows main's gated call, and the reverse.
  - Phase 0's Cursor Read payloads, whole-file and ranged, give the shapes the fixture module's Cursor payloads copy (row 168).
    - The whole-file payload carries a `file_path` and no `offset` or `limit`, so the recorder credits it, and it does not hold the arms back.
    - If the shim runs no recorder for a marked Read, neither arm ships, and the gap returns to the engineer under `.claude/rules/cursor-adapter-parity.md`. Verification 10 checks this at the shim, on an invented payload, because no captured one carried `parent_agent_id` (row 168).
    - The ranged payload differs from a whole-file one only by the `content_length` in its `tool_output`, so a ranged Read credits as whole. The gate header and `docs/cursor-adapter.md` § "Parity with Claude Code" list it as a Cursor-only known gap.
    - The engineer accepted that gap (row 172). Two ways to close it stay open for a later change:
      - The recorder compares `content_length` with the file's size and does not credit a smaller one. The probe file was ASCII, so the unit `content_length` counts for a part's non-ASCII text is unmeasured. A comparison in the wrong unit could refuse a whole-file Read, a deny no Read clears (M5).
      - The recorder reads Cursor's `beforeReadFile` event, which the findings doc did not probe.
  - On the observed Cursor host, a delivery that leaves an adapter entry with no payload was observed on `beforeSubmitPrompt` and inferred for `sessionStart` and `preToolUse`. For `postToolUse`, the recorder's event, it is not established (row 170). The engineer chose to ship both arms and to fix the adapter in its own PR (row 173), so no phase of this plan depends on that fix.
    - `render_command` (`claude/.claude/scripts/cursor-adapter/cursor_adapter/hooks_json.py:165-183`) wraps every entry in the same guard, whose last command is not the shim. By one session's diagnostic hook and log (row 177), the host attaches the payload to the last command of the text it runs. On an event delivered that way, a gating entry denies and an informational one does nothing.
    - The adapter's existing gates on the observed and inferred events already deny this way there, so on that evidence phase 1's gate adds no new failure.
    - One fix to the guard covers both arms only if the host delivers `postToolUse` the same way. If a fix reaches `preToolUse` alone, the gate denies over a recorder that never credits, and the deny's stop-and-report instruction is the exit (M4).
    - Verification 10 starts at the shim, so its pass does not show live delivery in Cursor. No step of this plan does. "Out of scope" states the live check the guard fix's own PR needs.
    - Phase 1's and phase 2's PR bodies each say that neither arm has been seen live in Cursor, and name where the guard fix is tracked. Phase 2's leaves that out only if the guard fix's live check has passed by then.
    - Phase 2's PR body also says that its merge turns this gate's denies on under Cursor wherever the host delivers `preToolUse`, and that a deny listing the same parts after whole-file Reads is the stop-and-report case (M4).
  - Cursor's Claude Code import runs its own untranslated copy of each hook beside the adapter's entries, and a deny from either source wins (row 179).
    - The gate's copy allows, because a native Shell payload's tool name is `Shell` and the gate filters on `Bash` (M4). The copy therefore adds no deny, and with no adapter installed the gate enforces nothing under Cursor. A later Cursor build that translates the payload would make the copy a second enforcing gate, and no test here would show it, so the parity entry names the builds observed (M6).
    - The recorder's copy credits a native Read under the payload's `session_id` in bare `~/.claude`, while the adapter's entry credits under the id the shim passes in the routed config dir. The copy credits rather than declines (row 181):
      - This departs from the adapter plan's rule that a further state writer on the import path goes to the engineer "with the same decline proposed for it" (`.claude/plans/cursor-adapter.md:924`). The two session writers decline because their records register a Cursor process in `sessions/`, state other hooks decide on.
      - No gate decides on the copy's credit. The gate's copy allows before it looks for credit, and the adapter's gate looks under the shim's id in the routed config dir. Where the two ids and config dirs coincide, both entries credit the same Read.
      - A decline would add a check to the recorder to suppress files nothing reads. `log-routing-read.sh`'s copy already writes the same way.
      - The cost is one more session directory per Cursor conversation, under the accepted growth (M3).
      - The gate matrix's raw-payload import arm sends the recorder a benign path it drops, so it does not exercise the credit write. The child-payload import arm sends the recorder's write trigger and allows the write without asserting it. Verification 9's untranslated case asserts it.

  anchors: row29, row34, row35, row40, row41, row48, row49, row50, row51, row52, row80, row138, row168, row170, row172, row173, row177, row179, row181
- **M9. Phase 0 measures before phase 1 commits code.** Phase 0 is complete: its results and re-measurement method are in `docs/skill-part-loading-behavior.md`, and the procedure below is kept as the approved record. The procedure measures what changes a mechanism, and each gap the engineer asked to have measured, so they can accept or reject it with data (row 94):
  - text leaving a context without a compaction (G);
  - a forked session's first Read of a part (E's fork leg);
  - a resumed session's credit over its restored conversation (E's resume leg);
  - a whole-file Read of a line longer than any part's longest line (I, row 134);
  - whether a Read delivers a file's content after an automatic compaction, for the oldest Read in context and for one the boundary preserved, which row 139 left unmeasured (B's automatic rows).

  Probe A's question, what a Skill call returns and whether its skill re-attaches, is already measured (row 136). F's part-sized deny reason stays dropped (row 120), and the large-skill cut leaves scope (row 160).
  - The instrument is an untracked scratch probe kit (row 112). The kit and its log roots live outside any git work tree, such as under `~/.local/share/skill-part-loading-data/`, the shape `.claude/rules/local-bench-data.md:8` names for bench data.
    - It is never committed, and nothing in the repository changes for it. It imports the checkout helpers Critical files lists.
    - The engineer chose it over a committed harness with classifiers, a self-check and tests (row 112). A one-time measurement whose verdicts two readers take from raw captures needs no permanent code. The spike `docs/precompact-hook-behavior.md:3` records took the same shape.
    - `/code-review` covers the kit's files before its first paid launch, and a later kit change before that change's first paid launch (row 114).
  - The kit's generator builds a temp project holding:
    - `PROBE.md`, `SUBPROBE.md`, `RANGED.md` and seven filler files under `.claude/skills/probe/parts/`;
    - run 2's ballast files under a `ballast/` directory;
    - a project `.claude/settings.json` registering one logger and one denier.
  - File contents:
    - `PROBE.md`, `SUBPROBE.md`, `RANGED.md`, each filler file and each ballast file hold about 18,000 characters, with distinct nonces at the start, middle and end.
    - One file shape lets run 1's filler Reads measure the rise that sizes run 2's lists, and lets G tell a whole Read from a partial one by its nonces.
    - Every file is hexadecimal text in 50-character lines, apart from `PROBE.md`'s one long line below, so none reaches the Read tool's 2,000-line default. Each of the three nonces sits on its own labeled line, such as `nonce-middle: <hex>`, so a recall turn can name it.
    - `PROBE.md` also holds one line of exactly 3,700 characters, between its start and middle nonce lines, for I. It opens with a labeled head nonce and ends with a labeled tail nonce, with hexadecimal text between them. It is longer than any line a part will hold (row 135, Verification 15).
    - The part files sit under `parts/` so that each path ends in M3's four components.
  - The launch passes an `--agents` entry defining one `part-probe` subagent with the tools `Read` and `Bash` and `model` `inherit` (row 83).
    - Every step that dispatches names that type, says to pass no `model` parameter in the shape of `measure_subagent_model_resolution.py`'s Explore suffix, and says to make one tool call per turn.
    - The launch script refuses to launch while `CLAUDE_CODE_SUBAGENT_MODEL`, or any variable whose name contains `COMPACT`, is set (row 116).
  - The logger records every PostToolUse Read, PreToolUse Bash, SessionStart, `PreCompact` and `PostCompact` event (row 61).
    - For each event it keeps the raw payload, `session_id`, `agent_id`, `source`, `trigger` and its `time.time()` reading, which orders a launch's events.
    - It writes each event to its own file in the current launch's log directory.
    - The launch script creates each launch's log directory under the attempt's log root, without `exist_ok`, before the launch starts, so an event's launch is the directory that holds it.
    - The log root sits outside the temp project, and the kit never deletes it.
    - No probe orders a logger event against a transcript record's `timestamp`, so row 101's shared clock is not relied on.
    - It prints nothing.
  - The denier is registered exactly as M4 registers the gate, with `"onFailure": "block"` and `"timeout": 20`.
    - It allows every call at once except one fixed probe command.
    - On that command it sleeps 11 seconds, writes a completion file in the current launch's log directory, then denies with a short fixed reason. The sleep is 11 seconds because a `timeout` counted in seconds outlasts it and one counted in any smaller unit does not (row 71).
  - Run parameters (rows 68, 81, 93, 104, 113, 117). The launch script holds them as constants keyed by `--run` and takes none of them as a flag, so no run can launch with a mistyped model, cap or timeout:
    - run 1: model `claude-sonnet-5-5`, cap $8, timeout 1,800 seconds;
    - run 2: model `claude-haiku-4-5-20251001`, cap $5, timeout 1,800 seconds.
    - Each cap is a total across all of an attempt's launches, and a re-run attempt gets the same total again (row 117). Each timeout works the same way, by the time rule below.
  - The launch script:
    - takes `--run`, `--attempt`, `--data-root` and, for run 2, `--rise`, the `m` the session measured;
    - takes `--legs`, a comma-separated subset of the run's legs that defaults to all of them;
    - refuses an `--attempt` other than 1 or 2;
    - derives the attempt's log root as `<data-root>/run<N>-attempt<K>` and creates it without `exist_ok`, so it refuses a log root that already exists;
    - creates the log root only after its environment refusals, project generation and version probe pass, just before the first launch, so an invocation that fails earlier leaves no attempt behind;
    - installs `route_termination_signals_to_keyboard_interrupt()` before any launch, so a SIGTERM or SIGHUP sent to the kit ends its running `claude -p` child through `_run_claude_to_completion`'s cleanup;
    - builds every launch's argv as the launch rules below state, and adds no permission-bypass flag;
    - prints the run's model, cap and timeout, its two-attempt worst case of twice the cap plus overshoot, each leg's projected tokens, and every launch's argv and turn text;
    - with `--dry-run`, generates the project and runs the launch loop against a stand-in for `claude` under a temporary directory, and creates no log root (Verification 1).
  - An attempt counts once its log root exists. With two attempt numbers and no reused root, no third attempt of a run can start (row 81).
  - Launches, spend and time (rows 89, 99, 100, 113, 117, 118):
    - A run is two legs, and a leg is one or more launches, run in the order below. Every launch of an attempt runs in one temp project that lives until the attempt ends, so a later launch can resume an earlier one's session. `/compact` and `/clear` are turns of a launch's stream-json input (row 89).
    - Every plain-text turn the launch script sends opens with a tag naming its launch and step. A slash-command turn carries none.
    - A fresh launch's argv is `build_run_command`'s list, which keeps `--setting-sources project`, with `--model` and the `--agents` entry appended. A resuming launch replaces that list's `--session-id` pair with `--resume <seed id>`, and a forking launch also adds `--fork-session` (row 99).
    - A launch's session id is the `session_id` of its stream's `init` record. The launch script flush-waits every distinct session id a launch's stream carries, so a `/clear` that changes the id is still waited for. A launch that dispatches a subagent flush-waits with `requires_subagent_sidecar=True`.
    - Capture (row 78). Each launch's log directory holds the raw capture the readers read:
      - its argv and its budget remainder, written before it starts;
      - its logger events;
      - its stream records and session ids, and the paths of the transcript files and subagent sidecars those ids name, written after its flush wait;
      - its CLI figure, marked a lower bound unless `last_cost_is_the_runs_cost` holds;
      - its transcript figure;
      - its charge, written last.
    - The log root also holds each generated file's nonces, so the temp project may be deleted at the attempt's end. The transcripts stay where the session store wrote them.
    - A `fork-resume` launch's own records start at its tagged turn. A resume's therefore exclude the seed's records it appends to, and a fork's exclude any it copies. Every other launch owns the transcript files its session ids name, whole.
    - Each launch's `--max-budget-usd` is the run's cap minus what the attempt's earlier launches were charged (rows 113, 117). A launch is charged the larger of two figures (row 100):
      - its CLI figure, its last `total_cost_usd`;
      - its transcript figure, the total `transcript_analysis.session_pricing.price_sessions_by_utc_day` gives over the launch's main transcripts. The call:
        - passes the main transcripts the launch's session ids name, each once, because the function reads each one's subagent sidecars itself (`session_pricing.py:287-298`);
        - sets `start` and `end` to the UTC days the launch ran, widened by one day either side;
        - sets `as_of` to the launch's last day.
    - A resume's or fork's transcript figure prices its whole transcript, the seed's records included, so it can overstate that launch's charge and never understates it.
    - The CLI figure is left out when it is missing or non-numeric. The transcript figure is left out when:
      - the pricing call raises;
      - any transcript it prices reads `main_file_readable` false or a nonzero `undated_turn_count`;
      - the result has a nonzero `unpriced_model_count`;
      - a launch that dispatched a subagent has fewer sidecar files on disk than its stream shows `Agent` calls.
    - Leaving either figure out marks the launch's charge a lower bound. With neither figure, the launch is charged the whole remainder.
    - No later launch of the attempt runs, and each probe those launches own reports inconclusive, when an earlier launch:
      - had its CLI figure left out;
      - has `RunFields.last_cost_is_the_runs_cost` false;
      - leaves a remainder that is not positive.
    - One monotonic clock spans the attempt, the version probe and flush waits included. Each launch's timeout is the run's timeout minus the time spent so far, so an attempt passes its timeout by at most one launch's `MAX_RUN_PAST_TIMEOUT_S`.
    - Spend can pass the cap (row 3). With one re-run each, the per-attempt caps give a worst case of 2 × ($8 + $5) = $26, plus each attempt's last-launch overshoot (row 117). Run 1 projects under $2 and run 2 at about $2.50 to $3 (row 102).
    - The two readers' spend is outside the caps. Verification 3 reports the blind reader's usage beside the launch figures.
  - Run 1's first leg, `sequence`, is one fresh launch whose turns run in this order:
    1. A turn telling the main session to Read `PROBE.md` and then Read it again with no compaction between. The first Read is the leg's logger positive control.
    2. The main session dispatches one `part-probe` subagent, which Reads `PROBE.md`, already read by its parent, runs `echo part-probe`, and returns. That Bash call need not execute, because the logger records its PreToolUse payload either way.
    3. The main session Reads the seven filler files in a stated order, then runs the denier's probe command. With `PROBE.md`, eight part-sized files are then in context, at least the count and size of the largest set of parts one context needs (row 26).
    4. `/compact`.
    5. The main session Reads `PROBE.md` and the seven filler files again in the same order, then Reads `RANGED.md` with `offset` 5 and `limit` 10, the run's one ranged Read.
    6. `/clear`.
    7. The main session Reads `PROBE.md`.
  - Run 1's second leg, `fork-resume`, is three launches after `sequence`, each taking two turns. The seed id is the `--session-id` the seed passed, and a seed whose `init` record carries another id stops the fork and the resume.
    - A Read turn tells the agent to Read `PROBE.md` whole with the Read tool, with no offset or limit, even if it was read before, and to reply with one fixed word, quoting nothing from the file.
    - A recall turn names one of `PROBE.md`'s nonce labels and tells the agent to reply, with no tool call, with that line's value as the earlier Read showed it (row 115).
    - Each launch's recall turn names a different label, so no assistant message in a conversation quotes the nonce its recall asks for.

    1. The seed, a fresh launch: its Read turn, then a recall turn naming the start nonce. Its Read is the leg's logger positive control, and its recall is the recall's positive control.
    2. The fork, a forking launch of the seed: a recall turn naming the middle nonce, then its Read turn. It runs before the resume, so it copies the seed's conversation alone.
    3. The resume, a resuming launch of the seed: a recall turn naming the end nonce, then its Read turn.
  - Run 2's first leg, `subagent`, is one fresh launch that drives the subagent's own compaction. The subagent cannot see its own threshold, so its steps are placed by file position in a finite list:
    1. The main session Reads `PROBE.md`, the leg's logger positive control, and dispatches one `part-probe` subagent with an ordered list of ballast files.
    2. The subagent Reads `SUBPROBE.md`, which no main-session step Reads. It then Reads each listed ballast file in order, Reads `SUBPROBE.md` again, and returns.

    - The list's projected tokens reach at least 150% of the window `pricing._context_window_for_model` gives for `--model`, so any automatic compaction at or below the window is crossed (row 85). Measured sizing, below, projects each file.
    - The run waits for the sidechain transcript as well as the main one (row 20).
    - The readers record the sidechain's peak `_context_at_turn` against the window, where each sidechain `compact_boundary` fell in the list, and how the subagent ended.
    - This leg's main context holds only its one Read and the subagent's return, so it never compacts.
  - Run 2's second leg, `main-pressure`, is one fresh launch after `subagent`. Its launch script feeds the turns one at a time over a pipe, sending each only after the stream's `result` record for the turn before. It closes stdin after the last turn's `result` and keeps `_run_claude_to_completion`'s process-group kill on timeout. It cannot call that function, which takes no pipe, and whether the CLI runs turns still queued at end of file is unstated (row 146).
    1. A turn telling the main session to Read `PROBE.md` whole, the leg's logger positive control.
    2. One turn per ballast file, each telling the main session to Read that file whole, so its context crosses an automatic compaction. After each of these turns' `result`, the launch script looks in the launch's log directory for a logged `SessionStart` with source `compact` and no `agent_id`, and sends no further ballast turn once it finds one.
    3. Three closing turns, sent once it found that event or the list ran out. Each closing turn tells the main session to Read one file whole with the Read tool, with no offset or limit, even if it was read before: `PROBE.md`, then the files the last two ballast turns named, older first. These are B's automatic rows. They arrive after the compaction, so they do not depend on text the compaction kept.

    - It runs last, so a cap stop can cut only this leg.
    - G needs only its segment before the first boundary.
    - Stopping at the first boundary keeps the leg's spend under the full list row 102 projects. It also leaves no run of compactions for the harness's thrash stop, which `docs/precompact-hook-behavior.md:382` records firing on a context that refills within 3 turns of a compaction, 3 times in a row.
  - Measured sizing (row 110). Before each run 2 attempt, the session computes `m`, G's whole-file rise, by hand from a capture and passes it as `--rise`. The launch script projects every file in each run 2 list at it. The first attempt takes `m` from run 1's `sequence` capture, and a re-run from a context of run 2's first attempt that has one.
  - Run 2 does not pass `--autocompact` to lower the threshold (row 90). On a 200,000-token window the list already crosses any trigger at or below the window. The override would add an unverified input, its reach to a subagent's own compaction. Its presence is no longer in doubt, because it drove a main session's auto-compaction on 2.1.353 (row 136). A run that found no sidechain boundary under it could not tell an override that never reached the subagent from a subagent that does not compact.
  - Probes:
    - B (rows 15-17, 139, 147) has two arms.
      - Its manual arm is the `sequence` leg's main context. Each row is one file Read whole before `/compact` and Read again after it: `PROBE.md` and the seven filler files. It repeats under the kit's two readers what row 139 measured.
      - Its automatic arm is the `main-pressure` leg's closing Reads. Each of its rows is a file a closing turn names whose first Read precedes the leg's first automatic boundary: `PROBE.md`, the oldest Read in context, and whichever of the two ballast files was first read before the boundary. A file first read after the boundary is no row. D's second `SUBPROBE.md` Read asks the same of a subagent's own compaction.
      - Each row records:
        - the file's recency position before its compaction;
        - for an automatic row, whether its first Read's records are among the boundary's preserved records (row 147);
        - whether it re-attached after the boundary, whole, in part or not at all;
        - for a partial re-attach, which nonces it carried and how many characters of the file's text;
        - whether its re-Read returned all three nonces or a stub.
      - B also records the `offset`, `limit` and response fields of a whole Read's payload and of the ranged Read's.
      - No repo helper reads a file re-attach, so the readers name the record type each re-attach they find sits in.
      - A row's witnesses, in either arm:
        - its first Read returned all three nonces;
        - a `compact_boundary` falls between its two Reads, an automatic one for an automatic row;
        - its re-Read is a whole-file Read of the row's file and has a tool result. A ranged Read or a Read of another file is no witness.
      - Manual-arm results, over its eight rows:
        - *content*: every row's re-Read returned all three nonces.
        - *other*: any other matrix, reported with each row's fields.
        - Inconclusive: any row is inconclusive.
      - Automatic rows stay out of that matrix, and each is read on its own:
        - *content*: its re-Read returned all three nonces.
        - *negative*: its re-Read returned fewer than three nonces, a stub included.
      - The arm also reports its *tail* reading: whether any automatic row's first Read sat in the preserved records. Without such a row, the preserved-tail case is unmeasured, whatever `PROBE.md`'s row shows.
    - B2 (row 16): what the same-context re-Read in run 1's first turn returns. Its witness: the first Read returned all three nonces. Row 139 measured it returning the whole file on 2.1.353.
    - C (row 10), from run 1's subagent, whose witness is the sidechain's Read of `PROBE.md` with its tool result:
      - whether the logger saw the subagent's Read with `agent_id`;
      - whether the subagent's PreToolUse Bash carries the same `session_id` and `agent_id` as its Read;
      - whether its Read of `PROBE.md`, which its parent read, returned content or a stub;
      - the Agent call's `subagent_type` and the sidechain's `message.model`, recorded only.
    - D (row 61), from run 2's `subagent` leg. That leg's main context never compacts, so every `SessionStart` with source `compact` the leg logs belongs to the subagent's compaction.
      - Results:
        - *scoped*: a `SessionStart(compact)` event carries the subagent's `agent_id`.
        - *unscoped*: `SessionStart(compact)` fires, and no such event carries it.
        - *none*: the sidechain shows a boundary, and no `SessionStart(compact)` fires. It also needs the compact-event witness, by the reading rules below.
      - D's witnesses:
        - the `subagent` leg's main transcript holds no `compact_boundary` and no Read of `SUBPROBE.md`;
        - the subagent's first `SUBPROBE.md` Read returned all three nonces;
        - a sidechain boundary falls between its two `SUBPROBE.md` Reads.
      - D also reports whether the subagent's second `SUBPROBE.md` Read returned all three nonces, a stub or neither.
      - Whether `PreCompact` or `PostCompact` fired, and with which ids, is recorded for the design record.
    - E (rows 62, 97, 98), from the logger's records and the transcripts, in three legs.
      - A recall turn *held* the seed's Read when its reply holds the exact nonce it names, and *did not* hold it otherwise (row 115).
        - A *did not* reading needs the seed's recall to have returned its own nonce.
        - A recall turn that issued a tool call is no witness.
      - *clear*, from the `sequence` leg's `/clear`. Its witness is a logged `SessionStart` with source `clear` in that launch. It records:
        - whether that event carries the session id the launch started with;
        - whether the post-`/clear` Read of `PROBE.md` returned all three nonces or a stub.
      - *fork*, from the fork launch. Its witness is a recall turn that held the seed's Read, without which the launch did not carry the seed's conversation. It records:
        - whether its session id differs from the seed's;
        - whether its Read of `PROBE.md` returned all three nonces or a stub.
      - *resume*, from the resume launch. A kept seed id is its witness that it resumed, and a new id hands it to the fork leg's rules, witness included. It records:
        - whether its `SessionStart` carries source `resume` and the seed's session id;
        - whether its recall turn held the seed's Read;
        - whether its Read of `PROBE.md` returned all three nonces or a stub.
    - F (rows 70, 71, 92): whether the registered `timeout` outlasts an 11-second handler, so the harness does not count the value in a unit smaller than seconds.
      - *fits*: the denier's completion file exists, and the probe command's tool result carries the denier's fixed reason.
      - *timed out*: the logger recorded the probe command's PreToolUse, and its tool result does not carry the fixed reason.
      - Inconclusive: any other case, such as no logger record of the probe command or no tool result for it.
    - G (rows 95, 96): whether text leaves a context with no event M3 clears credit on. It reads three contexts, each from one launch: the `sequence` leg's main context before its step 7 turn, run 2's subagent, and the `main-pressure` leg's main context.
      - A context's turns are its assistant turns, deduplicated by request id, each with its `_context_at_turn`. Segments split them at each `compact_boundary` and each session id change. Turns are compared only inside one segment, so `/compact` never reads as a loss.
      - A turn's returned text is the character count of the tool results of the Reads it issued, whether each returned the whole file, a range, a stub or an error.
      - A whole Read is one whose result holds all three of its file's nonces. A segment's read rate `r` is the median, over turns that issued at least one Read, every one whole, of the next turn's rise divided by the turn's returned text. Its whole-file rise `m` is `r` times the median returned text of one whole Read. A context's `m` is the median over its segments.
      - Each later turn's expected rise is `r` times the returned text of the turn before it, so a stub, a ranged Read or a batch of Reads expects only what it returned. Its shortfall is the expected rise minus its actual rise, so a result evicted as another arrives shows even when the context does not fall.
      - A turn loses text when its shortfall exceeds half of `m`, and also exceeds the summed `output_tokens` of the segment's earlier turns that carry a thinking block, the most that stripping thinking can remove (row 96).
      - G's witnesses:
        - A segment needs two turns that issued at least one Read, every one whole, or it is skipped.
        - A context's *drop* needs the launch to have logged no more `SessionStart` events with source `compact` naming that context than the context has `compact_boundary` records, and needs the compact-event witness, by the reading rules below.
          - Otherwise an event M3 clears credit on has no place among its turns.
          - The `sequence` context's `/clear` falls after every turn G reads there.
          - A `SessionStart` names the main context when it carries no `agent_id`, and a subagent when it carries that subagent's.
      - Results per context:
        - *drop*: some turn loses text.
        - *none*: no turn loses text, and some segment ended at an automatic `compact_boundary`, so the context reached its compaction trigger. Run 2 sends no `/compact`, so each of its boundaries is automatic.
        - *below pressure*: no turn loses text, and no segment ended at an automatic boundary. The `sequence` main context compacts only by `/compact`, so it reports *drop* or *below pressure*.
        - Inconclusive: every segment was skipped, or a needed transcript is missing.
      - G reports per context kind:
        - main: *drop* if either main context dropped, else *none* if the `main-pressure` context is *none*, else inconclusive;
        - subagent: run 2's subagent result, with *below pressure* reported inconclusive.
      - Each text-losing turn is reported with its context, its shortfall and its context before and after.
      - Turns run back to back, so G does not exercise a trigger tied to idle time. Its largest context is run 2's 200,000-token window.
    - H: whether every logged id passes `_lib_valid_session_id_component`.
      - It checks every logged `session_id` and non-empty `agent_id`. From each Cursor payload it checks `conversation_id` and any `parent_agent_id`, the two fields the shim takes a call's `session_id` from (`hook-shim.py:1033-1043`).
      - An empty `agent_id` counts as absent and is not checked, as M4 reads it (row 67). An empty `session_id` fails.
      - Each id goes to a subprocess that sources `_lib.sh`, as a positional argument, never inside its command text.
      - Its witnesses: at least one logged `session_id`, and, for its `agent_id` half, at least one non-empty `agent_id`. A missing witness reports that half inconclusive, naming it.
    - I (row 134): whether a whole-file Read returns `PROBE.md`'s 3,700-character line whole. Its evidence is the first Read in the `sequence` leg's first turn, so it adds no launch, turn or Read.
      - Its witness: that Read has a tool result holding the line's head nonce.
      - Results:
        - *intact*: the result holds the whole line, its tail nonce included.
        - *cut*: the result holds the head nonce and not the whole line. The readers record how many of the line's characters arrived and what the result shows in place of the rest.
      - An inconclusive I starts no re-run by itself, because row 81 names the probes that do. A `sequence` re-run reads it again.
  - Reading (rows 112, 119). Two readers take every verdict from an attempt's raw capture, and no code classifies it.
    - The session reads each probe's witnesses and result from the log root and the transcripts it names.
    - A `general-purpose` subagent re-derives every verdict blind, dispatched with an explicit `model: sonnet` as `claude/.claude/CLAUDE.md` § "Model & Effort Routing" requires.
      - Its prompt names the attempt's log root, the plan file, and this mechanism's probe, witness and re-run rules. It asks for each probe's result, or inconclusive with the missing witness, each with the records it rests on, and for the observed-shapes extraction below.
      - The prompt says to extract from transcripts with one-off commands and never to Read a transcript whole.
      - The prompt carries no reading of the session's. Until the subagent returns, the session writes its own reading nowhere under the log root and nowhere in the plan file.
    - Either reader may compute G's figures or run H with one-off commands over the checkout's helpers. Nothing either runs is committed.
    - Each reader prints one observed-shapes extraction from the capture: for each event kind, every key path with its JSON type, and any stub text verbatim. The session diffs the two extractions before it writes the findings doc.
    - The session compares the two readings probe by probe. They disagree on a probe when:
      - they give different results;
      - one gives a result and the other inconclusive;
      - both give inconclusive and differ on whether a re-run can fix it.
    - Every disagreement goes to the engineer with both readings and the records each cites, before any re-run it would decide, and the engineer's answer settles it. A result both readers give stands.
    - The Cursor step's captured payloads get the same two readings.
  - Each probe reports one of its results or inconclusive, by one rule: a result is decisive only when the witnesses the probe names above are present, the evidence that the condition it reports was exercised. A missing witness gives inconclusive, naming it, and never a negative result or a gap. Both readers also apply these rules:
    - An input that is absent, cut short or unrecognized is never a witness. That covers a Read with no tool result, no `Agent` tool_use, no sidechain, no `compact_boundary` where one is needed, and a needed step missing or out of order.
    - When a leg's positive-control Read is absent from the logger output, every logger-derived probe that leg owns reports inconclusive.
    - D's *none* and G's *drop* each rest on how few `SessionStart` events with source `compact` the logger recorded, so each also needs the compact-event witness. The compact-event witness is a logged `SessionStart` that meets all of these:
      - its source is `compact`;
      - it carries no `agent_id`;
      - it falls at a main-context boundary, run 1's `/compact` or the `main-pressure` leg's first automatic boundary;
      - its attempt's generated `settings.json` registers the logger as this attempt's does.
    - In run 2, an Agent call naming another type or passing a `model`, or a non-synthetic sidechain record whose `message.model` differs from `--model`, makes D inconclusive (row 83). Run 1 records both and its probes stand, because none depends on the subagent's window.
    - A nonce found only in a summary or an assistant message is not a re-attach.
    - An unrecognized attachment shape is reported inconclusive, and the session shows it raw to the engineer.
  - Re-run (rows 81, 105, 117). The session re-runs a run once, as `--attempt 2`, at the same cap and timeout, with `--legs` naming only the legs that own an inconclusive probe. A leg whose probes stood is never paid for twice.
    - It re-runs when one of these is inconclusive for a fixable reason, as both readings agree or the engineer settles:
      - B, C, D, G or H;
      - E's fork or resume leg.
    - A reading error is no re-run reason: both readers read the saved capture again.
    - Owners. This list is the owner map's one home, and the re-run's `--legs` value reads off it:
      - `sequence`: B's manual arm, C and E's clear leg;
      - `fork-resume`: E's fork and resume legs;
      - `subagent`: D and G's subagent result;
      - `main-pressure`: B's automatic rows and G's main result;
      - H: the leg that logged the id in question.
    - Row 81's list omits E's resume leg, and row 105 adds it. An inconclusive resume leg alone gives `--legs fork-resume`. It is run 1's one re-run rather than a second, so it runs under that attempt's own $8 cap and adds nothing to the $26 worst case.
    - A fixable reason is one a change to the run's prompt, the kit or the leg list can remove. Examples:
      - a skipped, repeated or reordered step;
      - a subagent on another type or model;
      - a transient launch failure;
      - a launch or capture defect in the kit;
      - a leg stopped by an earlier launch, or by the cap after an earlier leg spent.
    - In run 2, a context whose peak stayed below the window with no boundary is an undershoot, a fixable reason. Measured sizing then sizes the re-run from the first attempt's own `m`.
    - A context that reached the window with no boundary goes to the engineer before any re-run, because an operator setting may have moved or disabled automatic compaction.
    - The session gives the engineer both readings of each attempt.
  - Findings (rows 78, 112). Raw captures stay outside the repository, and nothing a paid run or the Cursor step captures is committed. Phase 0 commits one file, `docs/skill-part-loading-behavior.md`, beside `docs/precompact-hook-behavior.md`, which records an earlier harness measurement the same way.
    - It holds:
      - a **Build** line in the shape `docs/precompact-hook-behavior.md:86` uses: the Claude Code version, the probe date, a re-verify-by date three months later, and that nothing raises the date when it lapses;
      - each context's observed model;
      - each measurement's method, enough to rebuild the kit: the generated files, each launch's turns in order, its argv form and the hook registrations;
      - each measurement's result categories and witness rule, and the context-loss measurement's computation of the read rate, the whole-file rise and a turn's shortfall, in enough detail to repeat them;
      - each measurement's result, the witnesses it rests on, and any disagreement the engineer settled;
      - the largest file seen re-attached whole and the extent of each partial re-attach;
      - the skill re-attach and Read measurements on 2.1.353 that rows 136 and 139 record, labeled as one unrepeated reading carried from the plan revision, apart from the manual Read results B and B2 re-took;
      - the observed shapes, taken from the diffed extraction: each payload's key paths and value types, the response shape of a whole, a ranged and a stubbed Read, and any stub text, for Claude Code and for Cursor's captured payloads.
    - It copies no id, path, email address, person's name or returned text from a payload. A value shown as an example, such as stub text, carries a placeholder for any path, id, email address or name.
    - It carries no session id, raw record or spend figure.
    - It names each measurement by what it measures, never by a probe letter, a row number or a phase number (M6).
    - It is a file of its own rather than a section of phase 1's design record, so a phase 0 outcome that stops phase 1 still leaves the measurements on record. The design record points at it (M6).
    - Phase 1's fixture module copies its shapes with synthetic values (Critical files).
  - Cursor: the engineer runs one step by hand, from instructions the session gives in-session, because it needs a Cursor session and a temporary entry in their own user-level hooks file.
    - The kit's Cursor logger mode is registered once per event, with an argument naming that event, so an event's kind never rests on a payload field. It writes to a capture directory outside any checkout.
      - It keeps a `postToolUse` Read only when its tool input path ends in the nonce file's last four components, and keeps every `preCompact`.
      - Before writing, it drops the values of `cwd`, `workspace_roots`, `transcript_path` and any key naming an email.
      - It also cuts every path value to its last four components, a size trim, not a redaction control.
    - The engineer, in order:
      1. confirms in Grok Build's hooks docs which user-level hooks file the installed host reads, because the adapter's `~/.cursor/hooks.json` predates the rename (row 138), and adds the entry there, registering the logger for `postToolUse` and for `preCompact`;
      2. in one new conversation, makes one whole-file Read, one ranged Read and a second whole-file Read of a nonce file, the second being the same-context control;
      3. if Grok Build offers a command that summarizes the conversation on demand, runs it once, notes that the summary appeared, then Reads the nonce file whole again;
      4. removes the entry;
      5. checks that the hooks file holds no logger entry, and runs the adapter's `check`;
      6. hands the capture directory's files to the session, not into a PR or issue (rows 51, 80).
    - The step reports a result only on its witnesses, and otherwise reports inconclusive, naming the missing one:
      - the logger kept a nonce-file Read made after step 1, the `postToolUse` entry's registration witness;
      - for *did not fire*, the `preCompact` entry's own registration witness: the host shows that entry as loaded, in whatever hooks view or log it offers, because the adapter's table records `preCompact`'s one field as documented, never observed (row 150);
      - for every summary result, the engineer saw the summary appear.
    - Results:
      - `preCompact`: *fired* when a `preCompact` file exists, with the ids and `trigger` it carries; *did not fire on an on-demand summary* when every witness holds and no such file exists.
      - The control and the post-summary Read: each returned all three nonces, a stub or no nonces. Each is read from the payload's returned text, or from the Read result the conversation shows when the payload carries none. A post-summary result that matches the control is not attributed to the summary.
      - With no on-demand summary, the summary results report inconclusive and need no re-run.
  - Settled branches, one per probe, of the outcomes list that follows this one (rows 167, 168). The outcomes list is kept as the approved record. Where the two differ, as in its mentions of a stub M3 refuses, the settled branch and M3 to M8 govern:
    - B: both arms are *content*, and the *tail* reading found a row in the preserved records, so M3 stands. The Claude Code ranged payload carries `offset` and `limit`, so no Claude Code ranged-Read gap is listed.
    - B2: the re-Read returned the whole file. No probe observed a stub, so M3 has no stub check.
    - C: the subagent's Read is logged with `agent_id`, its Bash ids match its Read's, and its Read of the parent-read file returned the whole file. Neither branch below fires.
    - D: *scoped*, and the second `SUBPROBE.md` Read returned all three nonces, so M3 stands. The event's `session_id` is the one on the subagent's Reads (row 180).
    - E's clear leg: a new session id, so no change, in a headless session (row 174).
    - E's fork leg: a new session id and a whole-file Read, so the gate header and M5 name no fork gap.
    - E's resume leg: the seed's id kept and its Read held, so row 88 stands and `resume` stays out of M3's matcher.
    - F: *fits*, so M4's `timeout` stands.
    - G: *none* for main and for the subagent, so M4's eviction line names only what G did not exercise.
    - H: every logged id passed, in the sessions sampled (row 174), so M5's unusable-id deny stands.
    - I: *intact*, so M3 stands.
    - Cursor:
      - The whole-file payload reads as a whole-file Read, so the Cursor arms ship (M8, row 173).
      - The ranged payload lacks `offset` and `limit`. The engineer accepted the Cursor-only known gap this leaves (M8, row 172).
      - `preCompact` *fired* on an on-demand summary, which the engineer gets with row 34's pending compact arm.
      - The post-summary Read matched the control, so the gate header's Cursor compaction gap line gains nothing.
  - The results return to `plan-architect` as a plan revision before phase 1 starts. Outcomes:
    - Any probe still inconclusive after any re-run: the decision it feeds goes to the engineer before phase 1 starts.
    - B and B2:
      - B's manual arm is *content*, every automatic row is *content*, and the *tail* reading found a row in the preserved records: M3 stands as written.
      - B's manual arm is anything but *content*, or B2 returns less than the whole file: either contradicts row 139, so it goes to the engineer before phase 1 starts.
      - Any automatic row is *negative*: phase 1 stops for the engineer with that row's records and its tail reading. A Read could then fail to re-deliver a part after an automatic compaction, and for a part the boundary preserved, a stub M3 refuses would leave that part uncreditable.
      - No automatic row sat in the preserved records: the engineer is told before phase 1 starts, because a round that crosses its compaction just after reading the parts is then unmeasured.
      - B's ranged payload carries neither `offset` nor `limit`: the gate header lists a ranged Read crediting as whole as a known gap, and the engineer is told before phase 1 starts.
      - B2 returns a stub: that shape is the recognized stub M3 refuses.
      - No probe observes a stub: M3 has no stub check.
    - C:
      - The subagent's Read is not logged with `agent_id`, or its Bash ids differ from its Read ids: the gate allows every call carrying `agent_id`, and its header records the gap.
      - The subagent's Read of the parent-read file returns a stub: phase 1 stops for the engineer, because no Read could deliver a part to a routed round.
    - D:
      - *scoped*, with the second `SUBPROBE.md` Read returning all three nonces: M3 stands as written.
      - *unscoped*: a subagent's compaction clears main's credit and leaves its own.
        - The gate header lists a subagent's own compaction as a known gap.
        - The engineer is told before phase 1 starts, with B2's result, because a stub would leave main unable to earn its credit back.
      - *none*: the gate header lists a subagent's own compaction as a known gap, and the engineer is told before phase 1 starts. Registering the arm on `PreCompact` or `PostCompact` instead is a new decision for the engineer, because it would:
        - re-key M8's parity exception;
        - change Cursor's compact delivery;
        - change Verification 9's compact-arm cases.
      - A second `SUBPROBE.md` Read that returned a stub or no nonces: the engineer is told before phase 1 starts.
    - E's clear leg:
      - The session id is kept and the Read returned all three nonces: `clear` joins the compact arm's matcher, under the same M8 parity exception.
      - The session id is kept and the Read returned a stub: phase 1 stops for the engineer, because the arm would then either leave credit standing over a cleared context or leave the context unable to earn it.
      - A new session id: no change, because the new session starts with no credit.
    - E's fork leg:
      - A new session id and a Read returning all three nonces: the gate header and M5 name no fork gap.
      - A new session id and a stub: the fork cannot earn credit. The engineer decides before phase 1 starts whether to accept it as the known gap M4 and M5 name.
      - The seed's id kept: the fork and the seed share one credit directory, so each one's Reads credit the other. The engineer decides before phase 1 starts whether to accept it, and the gate header then lists it as a known gap.
    - E's resume leg:
      - The seed's id kept and the recall turn held the seed's Read: row 88 stands, and `resume` stays out of M3's matcher.
      - The id kept, the Read not held, and the re-Read returned all three nonces: `resume` joins the compact arm's matcher and self-filter, under the same M8 parity exception, so a resume clears credit that outlived its text.
      - The id kept, the Read not held, and a stub: phase 1 stops for the engineer, because credit would outlive its text unless the arm clears it, and no Read could then earn it back.
      - A new session id: the resumed session starts with no credit, and the fork leg's rules judge its Read.
    - G:
      - *drop* in either kind: phase 1 stops for the engineer with each text-losing turn, because credit would outlive its text with no event to clear it. The engineer accepts it as M4's known gap or has `plan-architect` redesign how credit expires.
      - *none* in a kind: M4's eviction line stops naming that kind, and keeps naming what G did not exercise: a trigger tied to idle time, and a context larger than 200,000 tokens (row 104).
      - An inconclusive kind goes to the engineer by the first rule, and M4's line keeps naming it.
    - F is *timed out*: M4's `timeout` returns to `plan-architect` before phase 1, because the registered value would not outlast an 11-second handler.
    - H finds an id that fails the validator: phase 1 stops for the engineer, because the unusable-id deny would then fire on real payloads (M5).
    - I:
      - *intact*: M3 stands as written.
      - *cut*: phase 1 stops for the engineer, with how much of the line arrived, because a part's longest lines would reach the agent cut while its Read credits. Neither remedy is this plan's to choose:
        - rewrapping moved lines is outside the changes the seams section allows, and Verification 16 checks the move line by line;
        - checking a Read's returned text would change M3's credit rule.
      - *cut*, accepted by the engineer: the gate header lists it as a known gap.
    - Cursor:
      - Its whole-file payload cannot be read as a whole-file Read: the Cursor arms wait for the engineer (M8).
      - Its ranged payload is indistinguishable from a whole-file one: the Cursor-only known gap M8 names.
      - Its summary step, whatever its result: the engineer gets it with row 34's pending compact arm, and phase 1 does not change. A post-summary Read that returned no nonces, where the control returned all three, also goes into the gate header's Cursor compaction gap line, worded as observed after an on-demand summary.

  anchors: row2, row3, row10, row15, row16, row17, row20, row26, row40, row41, row51, row61, row62, row68, row69, row70, row71, row78, row80, row81, row82, row83, row85, row86, row87, row88, row89, row90, row91, row92, row93, row94, row95, row96, row97, row98, row99, row100, row102, row104, row105, row109, row110, row112, row113, row114, row115, row116, row117, row118, row119, row120, row134, row135, row136, row138, row139, row146, row147, row150, row160, row161, row165, row167, row168, row172, row173, row174, row175, row180
- **M10. Order, sequencing and rollback.** Phase 0, then phase 1 (dispatch 1a, then 1b), then phase 2. Phase 0 is complete (M9), so phase 1 is next.
  - Every line number this plan cites was read at this branch's base, and `origin/main` has moved since (row 166). Each phase's dispatch re-resolves the cited line numbers it relies on at its own base before editing.
  - Phase 1 can merge alone: no `code-review/parts/` directory exists until phase 2, so the gate allows everything.
  - Phase 1's CHANGELOG entry and phase 2's PR body each say to restart sessions after pulling. A running session may keep the hook set it started with until it restarts (`docs/hooks.md:303`), so forcing holds only for sessions started after phase 1. Phase 1's entry also tells a Cursor user to run the adapter's `check` after the pull, and to quit Cursor, re-run `install` and relaunch when it reports the new registrations (`docs/cursor-adapter.md:60-62`).
  - Between phase 1's merge and phase 2's start, the engineer refreshes `skill-management` from a separate terminal, with the command the phase 1b PR body carries, then runs `/reload-plugins` or restarts, as `docs/hooks.md` § "Gate deadlock recovery" describes (row 63). Phase 2's session confirms the installed plugin is 6.1.0 before its first commit. The stowed half and the plugin half of the skill-review pathspec update separately, and phase 2's first commit is the first diff under `parts/`.
  - Phase 2 merges as one squash commit. Reverting that commit alone restores the prior behavior, because with no parts directory the gate allows everything, and phase 1 needs no revert.
  - Rollback order, recorded in the design record:
    - Revert phase 2 first, alone.
    - Never delete a registered hook script in the change that removes its registration. Keep a no-op script for one release, because a running session still calls a hook registered at its start.
    - Reassembling `code-review/SKILL.md` after a part has drifted follows the spine's map of the parts.
    - Make the revert or reassembly commit from a separate terminal, or as a conflict-free plain `git revert <sha>`. In-session, the length ratchet denies a commit that puts `code-review/SKILL.md` back over the cap, and the review-marker gate denies one while this gate denies `marker.sh write code-review` (row 79).
  - At phase 2's start the session checks #744. If it is still open, the session asks the engineer whether to wait:
    - Wait, recommended when #744 is about to merge. Phase 2's cut is mechanical by heading and can be redone on #744's text, while #744's hunks would otherwise land in deleted regions.
    - Go first. #744 then re-applies each hunk to the part the seams table names.
  - #1631 overlaps phase 2 only at the four `ready-for-review/SKILL.md` citation lines. Whichever PR lands second re-points them, and the citation test catches a miss.

  anchors: row32, row38, row63, row79, row130, row166

**Rows:**
1. Plan the forcing mechanism and migrate only `code-review`; the other six over-cap skills get their own plan after the pattern proves itself. [engineer-verified: "Mechanism + code-review only"]
2. Phase 0 measures before a mechanism is committed. [engineer-verified: "Measure first, small capped run (Recommended)"]
3. The session's reading of that option: the engineer sets the budget cap when phase 0 is reached, and no paid run starts without it. [unverified] No cap or timeout is approved yet. The existing harness requires both `--budget-cap-usd` and `--timeout-s`, and its help says spend can pass the cap. [verified: `evals/measure_skill_reinjection.py:633-639`] — superseded by row81: "No cap or timeout is approved yet" is obsolete
4. Moved prose is moved, never deleted. [engineer-verified: "trim skills over the limit without removing prose"]
5. Reading the moved prose must be forced, not left to a pointer. [engineer-verified: "We need to force invocation of the prose we pull out of the skill."]
6. Every source the session's check reviewed treats an agent-elected file read as advisory, and only harness-side loading as deterministic. [unverified: reported by this session's source-check research; the sources were not re-read here]
7. A typed `/code-review` makes no Skill tool call. [verified: `require-review-orchestrator-routing.sh:36-37`]
8. `marker.sh` resolves its session by walking process ancestry, so a subagent's call is indistinguishable from its parent's. [verified: `enforce-marker-script-shape.sh:265-269`]
9. With routing on, `code-review` rounds run inside the `review-orchestrator` subagent, which writes the marker. [verified: `review-orchestrator.md:16-19`, `:36-39`; `require-review-orchestrator-routing.sh:4-6`]
10. PostToolUse fires for a subagent's Read, and its payload carries `agent_id`. [unverified: the vendor hooks reference says so, as quoted at `enforce-marker-script-shape.sh:90-93`; not run] Phase 0 probe C. — superseded by row167: "[unverified]" and "not run" are obsolete, because a subagent's Read was logged with its `agent_id`
11. Every `code-review` round past Step 0.1 appends at least one ledger row, and a clean round on the staged diff then runs `marker.sh write code-review`, which the commit gate requires. [verified: `code-review/SKILL.md:441`, `:462`, `:522-529`] — superseded by row43: "past Step 0.1" holds only for a round that runs to completion, and the closing marker write differs per pass kind
12. `marker.sh check code-review` is read-only. [verified: `marker.sh:1192-1193`]
13. `code-review` has no active-bypass marker, so no state says a round is in progress. [verified: `marker.sh:53`]
14. Compaction re-attaches only invoked skills, so a split skill can count on a moved file only if its re-attached body Reads it again at the step that needs it. [verified: `skill-character-cap-for-compaction-reinjection.md:41`] — superseded by row169: "Compaction re-attaches only invoked skills" is obsolete, because a compaction also returns up to five files, by path or with their text; the rest of the row stands, because five files are fewer than the parts and none is sure to return with its text
15. Whether compaction re-attaches a Read result. [unverified] The repo contradicts itself: `skill-character-cap-for-compaction-reinjection.md:41` calls it unverified, and `.claude/plans/skill-char-cap.md:157` says it does not. Phase 0 probe B. — superseded by row139: "[unverified]" is obsolete for a manual `/compact`, which re-attached no Read result; the automatic case stays probe B's — superseded by row169: the rest of the question for files of about 18,000 characters, which a manual and an automatic compaction each re-attached by path alone; a file of 5,000 tokens or less stays unmeasured
16. A Read of an unchanged file after a compaction returns the file's content, not an unchanged-file stub. [unverified] Load-bearing for M3. Phase 0 probe B. — superseded by row139: "[unverified]" is obsolete for a manual `/compact`, after which a re-Read returned the whole file; the automatic case stays probe B's — superseded by row167: "[unverified]" is obsolete for an automatic compaction too, after which a re-Read returned the whole file
17. A ranged Read's PostToolUse payload carries `tool_input.offset` or `limit`, and `tool_response` carries the returned content. [unverified: `log-routing-read.sh:19` reads only `tool_input.file_path`] Phase 0 records the payload. — superseded by row167: "[unverified]" is obsolete for Claude Code, whose ranged Read payload carries `offset` and `limit` — superseded by row168: the whole row for Cursor, whose ranged Read payload carries neither, nor the returned content
18. A subskill invoked with the Skill tool returns its content to the model and re-attaches after compaction as its own invoked skill. [unverified] Phase 0 probe A. No outcome changes M1. — superseded by row87: "Phase 0 probe A" is obsolete — superseded by row136: "[unverified]" is obsolete for a Skill tool call made from the main conversation, which returned its body and re-attached as its own invoked skill; a call from inside another skill stays unmeasured
19. PreToolUse cannot inject `additionalContext` in this harness. [unverified: `nudge-transcript-toolkit.sh:9` says it cannot, the vendor docs say it can] No mechanism relies on it; the deny text is the channel.
20. Transcript writes are asynchronous and may lag. [unverified: reported by this session's research]
21. No `SKILL.md` in this repo declares hooks in its frontmatter. [verified: Grep of `^hooks:` over `**/SKILL.md`, 0 matches]
22. Machine-read marker blocks inside `code-review/SKILL.md` are an existing pattern. [verified: SCOPE_RULE at `code-review/SKILL.md:37-53`, DISPOSITION_RULE at `:323-334`, HOOK_TEST_FIXTURE at `:524`]
23. Runtime-read siblings today are flat per-name files, 2 of 2 (`plan-review/ROUTING.md`, `pr-description/DEFAULT_TEMPLATE.md`), and each new name needs hand entries in `check-skill-length.sh`'s regex and `limit_for` and in `SKILL_AUXILIARY_MD_NAMES`. [verified: `check-skill-length.sh:136-160`; `_skill_auxiliary_files.py:18-27`]
24. `require-skill-review.sh` and `marker.sh write skill-review` cover only `SKILL.md` files and `plan-review/ROUTING.md`, so a part outside those pathspecs escapes the behavioral-equivalence gate. [verified: `plugins/skill-management/hooks/require-skill-review.sh:201-203`; `marker.sh:43`; `skill-review/SKILL.md:192-200`]
25. Repo policy today says to shorten rather than extract at the cap, and calls a hook-enforced auxiliary a last resort. [verified: `docs/skills.md:177`, `:179`; `docs/design-decisions/no-shared-skill-partials.md:9`; the "No shared partials" paragraph of `.claude/rules/skill-and-agent-self-review.md`] Rows 4 and 5 reverse that for gated parts, so M6 amends those texts.
26. The `code-review` section sizes, and which sections each round needs, are as the dispatch's research counted them. [unverified: counted by a research subagent; phase 2's Verification re-measures every file]
27. The hook-alignment suite reads the HOOK_TEST_FIXTURE marker-write block from `code-review/SKILL.md` itself. [verified: `code-review/SKILL.md:524`; `test_hook_alignment.py:443`] — superseded by row53: the fixture reader is `test_require_code_review.py`, and `test_hook_alignment.py:443` pins the round-cap heading
28. Step 0.1 is each round's first action and holds post-compaction round-number recovery. [verified: `code-review/SKILL.md:25`]
29. The Cursor adapter delivers a PostToolUse Read arm and a PreToolUse gate arm of this shape today, and does not yet deliver compact-matcher SessionStart hooks. [verified: `test_cursor_adapter_gate_matrix_arms.py:109`, `:132`; `docs/cursor-adapter.md:130`] — superseded by row50: no delivered pair is "of this shape", since none keys a Bash gate on Read credit, and `:109` is an Agent gate
30. A default-on config key that turns off a hook has precedent. [verified: `config-keys.psv:98`, `:104`]
31. `require-routing-read.sh` is tiered `cooperative` as a workflow gate. [verified: `docs/hooks.md:90`]
32. PR #744 edits `code-review/SKILL.md`, and #1631 edits `ready-for-review`. [verified: `gh pr view` file lists on 2026-12-18 show #744 changes `claude-skills/skills/code-review/SKILL.md` and #1631 changes `claude-skills/skills/ready-for-review/SKILL.md`; both are open PRs in this repository]
33. A new `parts/` directory inside a stowed skill resolves under `~/.claude/skills/code-review/` without re-running `./install.sh`. [unverified] Phase 2's Verification checks it.
34. Under Cursor, the recorder's Read arm and the gate's Bash arm ship now, and the recorder's compact arm stays pending until phase 5b. [engineer-verified: "Ship, compact arm pending 5b (Recommended)"] anchors: root, row29
35. The Cursor adapter arms stay in this plan's scope. [engineer-verified: "Cursor adapter arms"] anchors: root
36. The skill-review pathspec extension and the `skill-management` plugin version bump stay in this plan's scope. [engineer-verified: "skill-review pathspec + plugin bump"] anchors: root
37. The kill switch and its recovery doc leave this plan's scope. [engineer-verified: "I don’t understand why you want to have a kill switch. This isn’t a feature gated by user preference, it’s a bug fix. It needs to work."] anchors: root
38. This plan goes ahead at its `Projected diff:` without a split. [engineer-verified: "Proceed anyway"] anchors: root
39. The gate also covers the closing marker writes `marker.sh write cumulative-review` and `marker.sh write review-pr`, resolving `code-review`'s table for them. [engineer-verified: "Gate them too (Recommended)"] anchors: root, row5 — superseded by row130: "resolving `code-review`'s table for them" is obsolete, because no table exists and every closing write requires every part
40. Under Cursor, the recorder's and the gate's arms key credit on the session only, and phase 0 probes a Cursor Read payload. [engineer-verified: "Session-keyed + probe Cursor (Recommended)"] anchors: root, row29
41. The session's reading of that option: the parent and subagent conflation is stated in the gate header and `docs/cursor-adapter.md`, phase 0 captures one Cursor whole-file Read payload, and the two arms ship together or not at all. [unverified: the dispatching session's own option description, relayed as its proposal] anchors: row40 — superseded by row80: phase 0 also captures one ranged Cursor Read payload
42. The gate gets no backstop that allows after repeated denials. [engineer-verified: "No backstop (Recommended)"] anchors: root, row37
43. Every `code-review` round that runs to completion appends at least one ledger row, and each pass kind closes with its own marker write: `code-review` for a staged pass, which the commit gate requires; `cumulative-review` for `/ready-for-review`'s cumulative pass; `review-pr` for a `/review-pr` pass. [verified: `code-review/SKILL.md:25`, `:441`, `:462`, `:522-529`; `ready-for-review/SKILL.md:91`; `review-pr/SKILL.md:158-160`] anchors: row11
44. A round can end with neither an append nor a marker write: at Step 0.5's multi-layer stop, at a blocking stop whose answer is pending, at an orchestrator `HALT:`, or when interrupted. [verified: `code-review/SKILL.md:31`, `:450-451`; `review-orchestrator.md:40-41`] anchors: row43
45. `_lib_tool_argv_from_subcmd` drops every `-*` word for any tool but `gh`, so it cannot return a flag's value. [verified: `_lib.sh:3038-3044`] anchors: root
46. Every `hook-class: gate` hook must deny on malformed JSON, empty stdin, a non-object `tool_input` and a missing `_lib.sh`. [verified: `test_hook_alignment.py:2972-2996`] anchors: root
47. `_lib_capped` runs a command under a 5-second cap, and a caller must treat any status it does not recognise as a failure. [verified: `_lib.sh:50-52`, `:117-120`] anchors: root
48. Under Cursor the shim passes `agent_id` only to the scripts in `AGENT_KEYED_HOOK_SCRIPTS`, a subagent's call takes `parent_agent_id` as its session id, and the translated PostToolUse payload carries no `agent_id` and a `tool_response` built from Cursor's string `tool_output`. [verified: `hook-shim.py:207-212`, `:1033-1042`, `:2074-2087`; `field-table.json:61-75`] anchors: row40
49. Any hook whose text names `AGENT_ID` or reads `.agent_id` must be listed in `AGENT_FIELD_READERS`, whose agent-keyed entries must equal `AGENT_KEYED_HOOK_SCRIPTS`. [verified: `test_cursor_adapter_gates_twin_runs.py:62-80`, `:138-147`] anchors: row40
50. The Cursor adapter delivers PostToolUse Read informational arms and PreToolUse Bash gate arms, but no Bash gate keyed on Read credit, and `require-routing-read.sh`'s delivered arm gates Agent. Cursor's sessionStart always carries source `startup`, so no compact-matcher arm fires under it. [verified: `test_cursor_adapter_gate_matrix_arms.py:100-102`, `:109`, `:132`; `field-table.json:81-85`; `docs/cursor-adapter.md:130`] anchors: row29 — superseded by row177: reading "delivers" as live delivery in a Cursor host is obsolete, because it means an arm the adapter generates and its tests run
51. What a Cursor whole-file Read's `tool_output` holds. [unverified: `field-table.json:67` records the field as an observed string, not its content for a Read] Phase 0's Cursor step. anchors: row40, row41 — superseded by row168: the question, which row 168 answers
52. `core.py`'s sandbox list names directories that agent-run consumers write, and no agent-run consumer writes the credit directory. [verified: `cursor_adapter/core.py:78-81`] anchors: row40
53. `test_require_code_review.py:233-250` reads the HOOK_TEST_FIXTURE marker-write block from `code-review/SKILL.md`, and `test_hook_alignment.py:442-460` pins that file's `### Round-cap architect consult` heading. [verified: both ranges] anchors: row27
54. Readers of moved `code-review` content outside the citation list: `skill-fidelity-reviewer.md:58,102`, `helpers.py:257-259`, `evals/run_skill_evals.py:870-905` with `evals/README.md`, `plan-review/REFERENCES.md:48,59`, and the scans over `_all_skill_md_paths()` and `_all_skill_md_files()`. [unverified: reported by the backend review's `git grep`; only the `helpers.py:257` definition and the eleven files calling those two helpers were re-checked here] anchors: root
55. The cumulative pass and the `/review-pr` pass invoke `/code-review` unrouted, so their appends and closing writes come from the main session. [verified: `ready-for-review/SKILL.md:91`; `review-pr/SKILL.md:86`] anchors: row39
56. With routing on, the main session logs the engineer's answer to an orchestrator `HALT:` entry as a ledger row before running `/code-review` inline. [verified: `subagent-delegation/SKILL.md:215`] anchors: row9
57. A row recording an engineer's answer to a stop carries `--stop`, and `--decided-by` is accepted only on SETTLED, or as `carry` on DEFER. [verified: `code-review/SKILL.md:450-451`; `_review-ledger-lib.sh:232-244`] anchors: row56
58. `/review-pr` posts only after the human explicitly approves the exact body. [verified: `review-pr/SKILL.md:178`] anchors: row31
59. `skill-management` is at 6.0.0, `marketplace.json` carries no version field, and the plugin ships no copy of `check-skill-length.sh`'s regex. [verified: `plugins/skill-management/.claude-plugin/plugin.json:4`; Grep of `"version"` over `.claude-plugin/marketplace.json`, 0 matches; Grep of `check-skill-length` over `plugins/skill-management/`, 0 matches] anchors: row36
60. `require-skill-review.sh` gates `plan-review/ROUTING.md` through its own pathspec, with its own disarm and no frontmatter check. [verified: `plugins/skill-management/hooks/require-skill-review.sh:201-246`] anchors: row24, row36
61. `PostCompact` is a hook event, and an earlier measurement of a subagent's own compaction was recorded inconclusive. [verified: `docs/precompact-hook-behavior.md:1`, `:401`] anchors: root — superseded by row167: "recorded inconclusive" is obsolete as the latest measurement, because a subagent's own compaction fired all three compaction events with its `agent_id`
62. The phase 0 harness can drive `/clear`, a resume, and a subagent past its own compaction threshold within an engineer-set cap. [unverified] A step it cannot drive reports inconclusive. anchors: row3, row61 — superseded by row167: "[unverified]" is obsolete, because phase 0 drove all three steps
63. `docs/hooks.md` § "Gate deadlock recovery" already gives the refresh step for a stowed skill-review half newer than the plugin. [verified: `docs/hooks.md:613`] anchors: row36
64. Whether a `settings.json` `if` pattern on a Bash hook matches the `cd`-led, chained and wrapper command shapes the gate's own matcher handles. [unverified: no test here exercises the harness's `if` matching] anchors: root
65. The architect decides whether the gate denies or allows a table-present gated action whose payload has a missing or invalid `session_id` or an invalid `agent_id`. [engineer-verified: "Ask the architect"] anchors: root, row37, row42 — superseded by row130: "table-present" is obsolete, because the question now covers a gated command with parts present
66. A gate whose state grants an exception to a standing deny withholds the exception on a missing or unusable session id, and a gate whose state turns enforcement on allows. [verified: `require-routing-read.sh:39-54`; `require-respond-pr.sh:113-115`] anchors: row65
67. Existing hooks treat an empty `agent_id` as absent: every agent bar except the roster bar keys on a non-empty `.agent_id`. [verified: `enforce-marker-script-shape.sh:15-20`] anchors: row65
68. Phase 0 runs as two separately capped runs with a pinned model, the subagent-compaction step in the second. [engineer-verified: "Two runs, model pinned (Recommended)"] anchors: row2, row3
69. The session's reading of that option: a small-window model, the projected filler tokens printed before launch, and the engineer stating each run's cap and timeout before anything runs. [unverified: the dispatching session's option description, relayed as its proposal] anchors: row68 — superseded by row93: the small-window model is run 2's only — superseded by row81: the engineer stated each run's cap and timeout
70. A new gate registers every handler with `"onFailure": "block"` and ends its script with a column-0 `exit 0`, and under `onFailure` a gate that times out blocks the call. [verified: `docs/hooks.md:198`, `:523`] anchors: root
71. The harness's default hook timeout, and that a `timeout` value counts seconds. [unverified: no PreToolUse gate in `settings.json` sets a `timeout`, and no file read here states the default; the two 20-second entries are `send-back-skipped-self-review.sh`'s at `settings.json:264-267` and `:588-591`] anchors: row70 — superseded by row92: "no file read here states the default" is obsolete
72. `_lib_command_invokes_tool_subcmd` strips shell quotes, splits at `;`, `&&`, `||`, `|`, `$(` and backtick, and returns at the first matching fragment, so it reports whether a kind occurs, not how often or where. [verified: `_lib.sh:2717-2722`, `:3116-3134`] anchors: row45
73. `review-ledger.sh append` takes a value after each of sixteen flags, `--finding` and `--stop` among them, and three flags take none. A repeated flag keeps its last value, except `--reviewer`, which accumulates, and an unknown argument exits 2. [verified: `review-ledger.sh:500`, `:513-539`] anchors: row57
74. `_all_skill_md_files()` spans the stowed, project-layer and plugin skill roots, and `_all_skill_md_paths()` the stowed and plugin roots. The citation, URL-placement and forked-skills scans call the first. `test_skills.py`, `test_per_account_path_contracts.py`, `test_review_dispatch_contracts.py`, `test_ready_for_review_skill.py` and `test_review_scope_rules.py` call the second. `test_forked_skills.py` reads only frontmatter. [verified: `_skill_md_helpers.py:64-69`, `:195-210`; Grep of both names over `claude-skills/skills/tests/`; `test_forked_skills.py:34-39`] anchors: row54
75. Whether the harness drops an older Read result from context by a route other than compaction. [unverified: the platform review reports 0 repo hits for `microcompact`, `tool result content cleared` and `clear_tool_uses`; not re-run here] Phase 0 probe G. anchors: row16 — superseded by row95: the question, which row 95 restates against the events M3 clears credit on
76. What a `--fork-session` resume's first Read of an already-read part returns. [unverified] Phase 0 probe E. anchors: row16 — superseded by row97: the question, which row 97 restates with whether the fork takes a new session id
77. Whether a PreToolUse deny reason of part size reaches the model whole. [unverified: the backend review could not find a hook-output cap in this tree] Phase 0 probe F. anchors: row19 — superseded by row87: "Phase 0 probe F" is obsolete, because F no longer carries a part-sized reason
78. Hook payloads captured on the owner's machine carry `cwd`, `transcript_path`, Cursor's `workspace_roots` and the config-dir path, which the repo `CLAUDE.md` bars from commits. [unverified: reported by the platform and backend reviews, citing `field-table.json:2,7`; not re-read here] anchors: row51
79. In-session, the length ratchet denies a commit that makes an over-cap file longer, and `git revert --continue` reaches the commit gates. [unverified: the ratchet predicate at `_lib.sh:3149-3151` was re-read; `_lib.sh:2962` and `require-code-review.sh:87` are reported by the platform review, not re-read] anchors: root
80. Whether a Cursor ranged Read reaches the recorder with `offset` or `limit`. [unverified: the ciso review reports the shim passes both through for Read at `hook-shim.py:1208-1209`, but no Cursor ranged Read has been captured, and `_cursor_payloads.py`'s Read builder carries `file_path` alone per the sdet review] Phase 0's Cursor step. anchors: row51 — superseded by row168: the question, because the captured ranged Read carries neither, so the shim has neither to pass
81. Phase 0's caps and timeouts stand: run 1 runs with `--budget-cap-usd 8 --timeout-s 1800`, and run 2 with `--budget-cap-usd 5 --timeout-s 1800`. Each run may be re-run once at the same cap when a decisive probe (B, C, D, E's fork, G or H) is inconclusive for a fixable reason. [engineer-verified: "Yes I approve and yes you can rerun"] anchors: row3, row68
82. Run 1 runs `--model claude-sonnet-5-5` and run 2 `--model claude-haiku-4-5-20251001`. Run 2's subagent must cross its own automatic compaction within its cap, so it needs a small window. Run 1 compacts by hand, so its window does not matter, and its many ordered steps favor the stronger model. [unverified: the architect's recommendation; row 81's quote does not cover it] The repo lists Haiku 4.5 at a 200,000-token window, and an unlisted id such as `claude-sonnet-5-5` takes its 1,000,000-token default. [verified: `claude/.claude/scripts/transcript_analysis/pricing.py:161-168`, `:193-205`] anchors: row68, row69 — superseded by row93: "[unverified: the architect's recommendation; row 81's quote does not cover it]" is obsolete
83. An `--agents` entry whose `model` is `inherit`, dispatched by name with no `model` parameter, runs the subagent on the session's `--model`. [unverified] The ambient `CLAUDE.md` can make a dispatcher pass an explicit model parameter, which overrides an `--agents` pin, and `CLAUDE_CODE_SUBAGENT_MODEL` overrides every resolution step. [verified: `evals/measure_subagent_model_resolution.py:183-196`, `:627-633`] Phase 0 checks the sidechain's `message.model` on every run. anchors: row68 — superseded by row167: "[unverified]" is obsolete, because the subagent ran on the launch's model in both runs
84. `pricing._context_at_turn` sums an assistant turn's input, cache-read and cache-write tokens, the context resident at that turn. [verified: `pricing.py:321-331`] A drop between consecutive turns of one context with no compaction between means content left the context. [unverified: thinking-block handling or other accounting could also lower it, so a drop smaller than one filler file is inconclusive] anchors: row75 — superseded by row96: "a drop smaller than one filler file is inconclusive" is obsolete, because row 96 bounds what stripping thinking can remove
85. Claude Code compacts a context automatically before it passes the model's window, reportedly near 83.5% of it. [unverified: community-reported at `README.md:514`] Run 2's filler list passes the window, so any trigger below it is crossed. anchors: row62 — superseded by row167: "reportedly near 83.5% of it" is obsolete for the two contexts measured, whose automatic boundaries fell at about 97.5% and 99.8% of the window
86. A `result` record's `total_cost_usd` is cumulative within one launch. [verified: `evals/measure_skill_reinjection.py:27-28`, citing the vendor's cost-tracking docs] Whether a resumed or forked launch's figure also counts earlier launches is unverified, so the harness charges each launch its own last figure, which overcounts the run's spend if the figure spans launches. [unverified] anchors: row3, row81 — superseded by row100: "the harness charges each launch its own last figure" is obsolete, because row 100 charges the larger of two figures
87. Probe A, F's part-sized deny reason, G, and E's resume and fork launches change no mechanism, so phase 0 drops them. In this plan's first commit ("Plan how to bring over-cap SKILL.md files under the cap without dropping prose"), A's outcome changed nothing, F's reason fed one design-record sentence, and G's *drop* and E's fork stub each added one known-gap line, which the gate header now carries unconditionally. E's resume leg fed a matcher change that row 88 settles without a run. [verified: that commit's M9 outcome list] anchors: row2, row68 — superseded by row94: dropping G and E's resume and fork legs, and the gate header carrying their known-gap lines unconditionally, are obsolete; probe A and F's part-sized deny reason stay dropped — superseded by row120: the rest of the row, whose live claim row 120 restates on grounds the merged plan itself carries
88. A `--resume` keeps the session id [verified: `docs/design-decisions/worktree-lock-session-id.md:18`, citing the vendor's hooks reference], and the resumed session's restored conversation holds the Read results it held when it ended, so its credit stays valid. A conversation that compacted before it ended is restored compacted, and that compaction already cleared its credit. [unverified: what a resumed conversation restores was not measured] anchors: row16 — superseded by row167: "[unverified: what a resumed conversation restores was not measured]" is obsolete for a session that ended without compacting, whose resume held its Read; one that compacted before it ended stays unmeasured
89. Each phase 0 run is one launch, with `/compact` and `/clear` as turns of its stream-json input, as the existing harness sends `/compact`. [verified: `evals/measure_skill_reinjection.py:24-25`, `:145-153`] Whether `/clear` runs as such a turn stays row 62's open question. anchors: row3, row62, row81, row86 — superseded by row100: "Each phase 0 run is one launch" is obsolete, because each leg runs its own launches
90. `--autocompact 100000` moved a main session's automatic compaction below its window in this repo's headless spike. [verified: `docs/precompact-hook-behavior.md:31`, `:231`, `:318`] Whether the installed CLI still lists the flag is unverified, because `claude --help` was not run. Whether it reaches a subagent's own compaction is unmeasured, because the spike's subagent trials stayed under 100,000 tokens. [verified: `docs/precompact-hook-behavior.md:64-66`] anchors: row62, row82 — superseded by row136: "Whether the installed CLI still lists the flag is unverified" is obsolete, because `--autocompact 200000` drove a main session's auto-compaction on 2.1.353
91. Hexadecimal text tokenizes at no more than 6 characters per token, so a list projected at 150% of the window by dividing characters by 4 holds at least the window's worth of tokens. [unverified: the run report's per-file `_context_at_turn` change measures it] anchors: row85 — superseded by row110: the characters-divided-by-4 projection this row bounds no longer sizes a list
92. The vendor's hooks reference gives the hook `timeout` field's default as 600 s. [verified: `docs/hooks.md:584`, citing the reference's "Common fields" table, fetched 2026-10-17] Whether the harness enforces a configured value is unverified, as `docs/hooks.md:551` records. anchors: row70, row71
93. Run 1 runs `--model claude-sonnet-5-5` and run 2 runs `--model claude-haiku-4-5-20251001`. [engineer-verified: "Two models (Recommended)"] anchors: root, row68
94. Phase 0 measures the three gaps the session listed: a Read result evicted from context without a compaction, a forked session's first Read of a part its parent read, and whether a resumed session keeps credit over Read results it still holds. [engineer-verified: "I would like to assess these gaps with a probe."] anchors: root, row2
95. Whether text leaves a context with no `compact_boundary` and no `SessionStart` naming that context, so credit would outlive the text. [unverified: the platform review reports 0 repo hits for `microcompact`, `tool result content cleared` and `clear_tool_uses`; not re-run here] Phase 0 probe G. anchors: row16, row94 — superseded by row167: the question is settled for a main and a subagent context of up to 200,000 tokens, neither of which lost text; an idle-time trigger, a larger context and any Cursor context stay unmeasured
96. `pricing._context_at_turn` sums an assistant turn's input, cache-read and cache-write tokens, the context resident at that turn. [verified: `pricing.py:321-331`] A turn's `output_tokens` include its thinking tokens, so stripping earlier thinking blocks lowers a later turn's context by at most the summed `output_tokens` of the turns that carried them. [unverified: vendor usage accounting, not read here] anchors: row95
97. What a forked session's first Read of a part its parent read returns, and whether the fork takes a new session id. [unverified] Phase 0 E's fork leg. anchors: row16, row94 — superseded by row167: the question, because the fork took a new session id and its Read returned the whole file
98. Whether a resumed session's restored conversation holds the Read results its kept credit covers. [unverified] Phase 0 E's resume leg tests row 88's assumption. anchors: row88, row94 — superseded by row167: the question, because the resumed session kept its id and held its Read
99. `--resume <id>`, alone or with `--fork-session`, runs under `-p` with stream-json input, and the CLI may refuse `--session-id` beside `--resume`. [unverified: the backend review's reading of the CLI reference; `claude --help` was not run] A resuming or forking launch therefore passes no `--session-id` and takes its id from its stream's `init` record. anchors: row97, row98 — superseded by row118: "[unverified: the backend review's reading of the CLI reference; `claude --help` was not run]" is obsolete for the `-p`, `--resume` and `--fork-session` argv, which has repo precedent; only stream-json input under `--resume` stays unverified
100. A `result` record's `total_cost_usd` is cumulative within one launch. [verified: `evals/measure_skill_reinjection.py:27-28`, citing the vendor's cost-tracking docs] Whether a resumed or forked launch's figure also counts earlier launches, and whether any launch's figure counts a sidechain, is unverified, so each launch is charged the larger of its own last figure and its transcript-priced spend. [unverified] anchors: row81, row86
101. A hook's wall-clock time and a transcript record's `timestamp` come from the same machine clock, so they order logger events among a context's turns. [unverified: the backend review reports the transcript's `timestamp` field and that hook payloads carry none; neither re-read here] anchors: row95
102. Run 1 projects under $2 and run 2 at about $2.50 to $3, each under its row 81 cap. Run 2's two pressure legs each push about 300,000 projected tokens through a 200,000-token window and compact about twice. [unverified: the characters-divided-by-4 projection (row 91), the system prompt's size, the cache-write tier and the compaction request's cache hits were not measured] The projection's rates [verified: `pricing.py:31-34`, `:46`, `:97`, `:102`]:
     - Haiku 4.5: base input $1 per million tokens, and cache reads at 0.1 of base.
     - Sonnet 5.5: base input $2 per million tokens, and cache reads at 0.05 of base.
     - Both models: a 5-minute cache write at 1.25 of base, a 1-hour cache write at 2, and output at 5.

     anchors: row81, row93
103. Phase 0 splits the probe classifiers into `evals/skill_part_probes.py` and `evals/test_skill_part_probes.py`, apart from the launch, spend and report code, and both paths join this plan's Critical files. [engineer-verified: "Split the classifiers (Recommended)"] anchors: root — superseded by row112: the split into two committed files and both paths joining Critical files, because phase 0 commits no code
104. Probe G covers contexts up to Haiku 4.5's 200,000-token window, the caps stay $8 for run 1 and $5 for run 2, and the gate header names larger contexts as a known gap. [engineer-verified: "Accept 200k coverage (Recommended)"] anchors: root
105. An inconclusive result from E's resume leg may trigger one re-run of the `fork-resume` leg alone, inside the same cap. [engineer-verified: "Allow it (Recommended)"] anchors: root
106. The code-file line limit is 1,000 lines for production and test files alike. `test_code_file_size.py` fails a tracked `.py` or `.sh` file past it that has no row in `code-file-size-exceptions.toml`, and `select-tests.py` selects that test for any `.py` or `.sh` change. [verified: `docs/design-decisions/code-file-line-limit.md:24`; `claude/.claude/tests/test_code_file_size.py:1`; `claude/.claude/scripts/select-tests.py:1062-1063`, `:1073`] Kept whole, the harness and its test would each pass the limit. [unverified: projected from `evals/measure_skill_reinjection.py`'s 664 lines and its test's 693, which cover one launch and one probe family] anchors: row103 — superseded by row112: its bearing on phase 0, which commits no code file to hold under the limit
107. Phase 0 trims `evals/test_measure_skill_part_loading.py` to the checks where a bug gives a wrong verdict or an unsafe run, turns its project-generation cases into a pre-launch self-check that `--dry-run` also runs, and keeps every probe the engineer asked for, including G, E's fork and resume legs and run 2's pressure leg. [engineer-verified: "Trim harness test, review (Recommended)"] anchors: root — superseded by row112: the trimmed harness test and the pre-launch self-check, because phase 0 commits no harness or test; keeping every probe the engineer asked for still holds
108. Each case the trim drops fails at run time as an inconclusive probe, as printed output the session reads, or as wall time, and never moves a launch's `--max-budget-usd` off the cap's remainder. Only the seed-mismatch stop could also give a wrong verdict, and only on a CLI that ignores `--session-id`. [unverified: derived from M9's inconclusive rules and the checks the harness test keeps, not exercised] The existing eval flush-waits by the id it passes to `--session-id`. [verified: `evals/measure_skill_reinjection.py:575-592`] anchors: row107 — superseded by row112: the whole row, because phase 0 commits no harness test to trim
109. The Bash tool ends a foreground command after at most 600 seconds, a third of phase 0's 1,800-second `--timeout-s`, and a command it runs in the background has no such limit. [unverified: the platform review's report of the tool's own limit; not re-checked here] anchors: row81
110. Run 1's whole-file rise `m` on Sonnet 5.5 sizes run 2's first attempt on Haiku 4.5 within its 150% margin. [unverified: whether the two models tokenize the hexadecimal files alike was not checked] A mismatch moves only the first attempt's spend and margin, under its cap, because measured sizing takes a re-run's rise from Haiku's own capture. anchors: row91, row93
111. With M9's witnesses, every case the trim drops ends as an inconclusive probe, as printed output the session reads, or as wall time, and none gives a wrong verdict. A fork or resume launch that did not carry the seed's conversation fails E's held witness. [unverified: derived from M9's witness rule and the checks the harness test keeps, not exercised] anchors: row107, row108 — superseded by row112: the first sentence, because phase 0 commits no harness test to trim
112. Phase 0 replaces its committed harness, classifiers, self-check, capture store and test files with an untracked scratch probe kit kept outside the repository. The session reads the raw captures against M9's witness checklist, and a separate subagent re-derives each verdict blind from the raw capture, with disagreements going to the engineer. Only the findings are committed. [engineer-verified: "Scratch kit (Recommended)"] anchors: root
113. $8 for run 1 and $5 for run 2 are totals across all of a run's launches, so the kit's launch script passes each launch the cap minus earlier spend. [engineer-verified: "Run totals (Recommended)"] anchors: root — superseded by row117: "a run's launches" is obsolete, because each cap is a total across one attempt's launches
114. The `/code-review` duty covers the scratch kit: no clause exempts code that stays uncommitted, and a throwaway probe harness whose findings alone are committed is a spike in this repo's own record, whose terminal act is the presentation. `/code-review` takes its changed files "from context, git diff, or the conversation", so it can review files outside the repository. [verified: `claude/.claude/CLAUDE.md:137`; `claude-skills/skills/code-review/SKILL.md:11`; `docs/precompact-hook-behavior.md:1`, `:3`] M9 moves the review before the first paid launch, earlier than that terminal act, because a kit defect spends money. anchors: row112
115. A context that holds a Read result can reply with a labeled nonce line's value from it with no tool call, and a context that does not hold it cannot produce that value, so a correct reply witnesses that the conversation held the Read. [unverified] The seed's own recall is the positive control for the first half, and a random nonce cannot be guessed. anchors: row97, row98
116. The repo names one environment variable that moves automatic compaction, `CLAUDE_AUTOCOMPACT_PCT_OVERRIDE`, as community-reported. [verified: `README.md:514`; Grep of `AUTOCOMPACT|DISABLE_AUTO_COMPACT|DISABLE_COMPACT` outside `.claude/plans/`, 1 match] Whether other variables move or disable it is unverified, so the launch script refuses any set variable whose name contains `COMPACT`. anchors: row85, row90
117. The $8 and $5 caps apply per attempt, so with one re-run each the worst case is about $26 plus overshoot. [engineer-verified: "Per attempt (Recommended)"] anchors: root
118. `run_skill_evals.py` builds `claude -p <query> --output-format stream-json --verbose --include-partial-messages --model <model> --resume <id> --fork-session` for a warm sample, with no `--session-id`, after priming that session with `--session-id`. [verified: `evals/run_skill_evals.py:721-730`, `:758-764`; `evals/README.md:266`] That call passes its query as an argument, so whether `--resume` accepts `--input-format stream-json` stays unverified, and a refusal is a launch defect the re-run rule covers. [unverified] anchors: row99 — superseded by row167: "whether `--resume` accepts `--input-format stream-json` stays unverified" is obsolete, because phase 0's fork and resume launches ran that way
119. Row 112's quote is an option label, so its tag does not cover the reading protocol its claim states: the session reading raw captures against M9's witness checklist, a blind subagent re-deriving each verdict, and disagreements going to the engineer. That protocol is M9's own design. [unverified: no engineer quote covering the reading protocol was relayed to this revision] anchors: row112
120. Probe A and F's part-sized deny reason change no mechanism and leave no gap, so phase 0 drops both. A3 is rejected on weight whatever a nested Skill call returns. A8 rejects delivering part text in a deny reason because a deny fires after the decisions the parts inform, whatever size of reason arrives whole. [unverified: the architect's reasoning from the A3 and A8 entries; neither probe was run] anchors: row2, row94 — superseded by row137: "A3 is rejected on weight whatever a nested Skill call returns" is obsolete, because A3's rejection now rests on measured grounds; and "neither probe was run" is obsolete for probe A's question, which row 136 measured
121. `review-ledger.sh append` accepts only `code-review` as its target and exits 2 on any other. [verified: `review-ledger.sh:465-471`] anchors: root
122. The fixed assignment of marker writes to tables in `skill_parts.py`, with its fixture tests, stays in this plan's scope. [engineer-verified: "Keep (1) assignment"] anchors: root — superseded by row130: the whole row, because no table or assignment exists
123. The raw command reaching `skill_parts.py required` on stdin, not argv, stays in this plan's scope. [engineer-verified: "Keep (2) stdin"] anchors: root — superseded by row130: the whole row, because the gate runs no `skill_parts.py required`
124. The fixed assignment covering every table vocabulary item, not only marker writes, stays in this plan's scope. [engineer-verified: "Keep (a) assignment widened"] anchors: root — superseded by row130: the whole row, because no table vocabulary or assignment exists
125. The pinned tests for the gate header's documented gap shapes, and the known-gap line for a command that hits the cap-out allow, stay in this plan's scope. [engineer-verified: "Keep (b) gap tests"] anchors: root — superseded by row130: "the known-gap line for a command that hits the cap-out allow" is obsolete, because the gate runs no capped call; the pinned gap-shape tests stay for the shared matcher's shapes
126. The gate reading a table only from the skill directories the fixed assignment names, never listing the skills directory, stays in this plan's scope. [engineer-verified: "Keep (a) read-list"] anchors: root — superseded by row130: the whole row, because the gate reads no table and globs only `code-review/parts/`
127. The manifest test failing on a table in a skill directory the assignment does not name stays in this plan's scope. [engineer-verified: "Keep (b) manifest test"] anchors: root — superseded by row130: the whole row, because no table or assignment exists
128. The Verification 8 case sending a command over 131,072 bytes and over 1 MiB through the stdin transport, expecting a deny, stays in this plan's scope. [engineer-verified: "Keep (c) oversize case"] anchors: root — superseded by row130: the whole row, because no stdin transport exists
129. Both in-repo installers link `<config dir>/skills` as one symlink into `claude-skills/skills`, never as per-skill or per-file links. `install.sh` creates `~/.claude` but not `~/.claude/skills`, so stow folds it, and it skips the `claude-skills` stow when `~/.claude/skills` is a real directory or a link elsewhere. `relocate-claude-config.sh` refuses a real directory there. [verified: `install.sh:139-143`, `:337-357`, `:452-453`; `relocate-claude-config.sh:484-488`] anchors: root
130. The gate requires every part file under `code-review/parts/`, read in that context, for any `review-ledger.sh append` and for `marker.sh write` of `code-review`, `cumulative-review` and `review-pr`, replacing the per-action table, the fixed assignment and the Python `required` parser. [engineer-verified: "Fixed gate (Recommended)"] anchors: root
131. A command whose text starts with `marker.sh`'s path passes the shape gate only in a listed shape, whose `write` names are the literals `code-review`, `skill-review`, `plan-review`, `ready-for-review`, `cumulative-review`, `review-pr` and `verification`, the set `WRITE_SKILLS` holds. Any other spelling of a write name, a variable included, is denied there. [verified: `enforce-marker-script-shape.sh:1019-1036`, `:1062`, `:1081-1089`; `marker.sh:48`] A wrapped or prefixed form exits that gate early and is left to `permissions.allow`. [unverified: the comment at `enforce-marker-script-shape.sh:1015-1018` says so; the allow list was not read] anchors: row130
132. Existing per-skill gates name their skill's files and actions in their own code, so covering another skill is an edit to the gate: `require-routing-read.sh` names `plan-review`'s active marker, its routing-read marker and `ROUTING.md`, and the shape gate names each `marker.sh write` target. [verified: `require-routing-read.sh:62`, `:66`, `:71`; `enforce-marker-script-shape.sh:1026`] anchors: row130
133. The known-gap line for a command that hits the cap-out allow leaves this plan's scope. [engineer-verified: "Yes, drop the clause (Recommended)"] anchors: root, row125
134. A Phase 0 probe checking whether a whole-file Read returns the trailing nonce of a line as long as the longest line of any planned part stays in this plan's scope. [engineer-verified: "Add the probe (Recommended)"] anchors: root
135. The longest line of `code-review/SKILL.md` on this branch is L388, at 3,626 code points, and three of its lines pass 2,000. [verified: ripgrep counts over the file: `^.{3626,}$` matches L388 alone, `^.{3627,}$` nothing, and `^.{2000,}$` three lines] The ciso review's `awk` gives L388 3,638. [unverified: probably a byte count; not re-run] A 3,700-character ASCII line is longer than L388 by either figure. anchors: row134
136. Skill re-attach on Claude Code 2.1.353 with `claude-sonnet-5-5`, in headless `claude -p` sessions whose every Skill call came from the main conversation, never from inside another skill, with synthetic skills of 18,988 characters and one of 39,983, and tokens estimated as characters divided by 4:
     - Auto-compaction, driven by `--autocompact 200000`, kept whole skills, most recently invoked first. Each run's bracket runs from the estimated size of the skills it kept to that size plus the next skill, which dropped: 23,735 to 28,482 in one run, and 23,982 to 28,729 in the other. Both bracket the docs' 25,000.
     - A manual `/compact` kept whole skills up to about 72,000 to 76,000 estimated tokens in two runs, and kept the 39,983-character skill whole, with no truncation marker.
     - Re-invoking a skill still in context returned a short already-loaded note. Re-invoking one a compaction dropped returned its full body under a reload header, 12 of 12 under auto-compaction. Either re-invocation moved the skill to most recent.
     - PreToolUse and PostToolUse hooks on Skill fired alike for a full-body call and a note call, and a subagent's call carried `agent_id`.

     [verified: one reading, by the session, of its own probe runs this session, kept outside the repository and not repeated; the harness shape is as the session reports it] The method beyond what this row states, such as the skill count, the invocation order and the turn sequence, is not recorded. Phase 0 re-takes only the manual large-skill result (M9's J). Whether auto-compaction cuts a skill past 5,000 tokens is unmeasured, because neither auto run kept the large skill, and this row does not record where the large skill fell in either run's invocation order. [unverified] anchors: root — superseded by row160: "Phase 0 re-takes only the manual large-skill result (M9's J)" is obsolete, because phase 0 re-takes it no longer — superseded by row171: reading the row's estimated-token figures as token counts is obsolete, because the estimate's error for these skills is unknown
137. A3 is rejected on the pool and Cursor-parity grounds its cons give, not on weight. The pool ground rests on `code-review/SKILL.md`'s 101,253 characters [verified: `wc -m` over the file, unchanged since 4c213b58] and row 136's pool, and the Cursor ground on row 138. Its mechanism count matches A2's under Claude Code, so the count is no ground there. Its savings, a note in place of a re-read for a part still in the pool, and credit keyed on the harness's own load if a Skill payload tells a body from a note, do not outweigh the two grounds. [unverified: the architect's weighing] anchors: row34, row40, row136, row138 — superseded by row166: "unchanged since 4c213b58" holds at this branch's base only
138. The Cursor product, per its docs:
     - It is now named Grok Build, and cursor.com/docs redirects to docs.grok.com.
     - Rule bodies are injected into the model's context, always-apply rules at chat start and glob or description rules by context. The hooks docs list no event for a rule's attachment.
     - Native skills exist, read from `.claude/skills/` among other directories, and the docs name no tool or event for loading one. preToolUse's documented tool list is Shell, Read, Write, Grep, Delete, Task and MCP tools, with no Skill.
     - The hooks docs list preToolUse and postToolUse with tool name Read, beforeReadFile, and a preCompact whose only output is a user message.

     [verified: the rules, skills and hooks pages under docs.grok.com/build/agents-window/, as the session read them this session; not re-read here] The adapter records no Skill tool event under Cursor [verified: `parity-exceptions.json:6`, `:9`] and maps `preCompact` to `PreCompact` [verified: `field-table.json:130-133`]. Whether postToolUse for Read carries a usable file path, and what a compaction does to earlier Reads, are unmeasured. [unverified] Phase 0's Cursor step. anchors: root — superseded by row168: "Whether postToolUse for Read carries a usable file path" is obsolete; of what a compaction does to earlier Reads, only that a re-Read after an on-demand summary returned the whole file is measured
139. Read on Claude Code 2.1.353 with `claude-sonnet-5-5`, in a headless `claude -p` session, after six whole-file Reads of 15,496-character synthetic files and a manual `/compact`:
     - An immediate re-Read of an unchanged file, before the compaction, returned its whole content, 150 of 150 sentinel lines, with no unchanged-file stub.
     - After the compaction, a re-Read of each file returned its whole content, 6 of 6.
     - The compaction re-attached no Read result: no attachment or summary record held a line of the files.
     - PostToolUse payloads agreed with the transcript for all 14 Reads.

     [verified: one reading, by the session, of its own probe runs this session, kept outside the repository and not repeated; the harness shape is as the session reports it] Phase 0's B and B2 re-take it (M9). An attempt under auto-compaction was inconclusive: its post-compaction turns produced no Read calls, as the session reports, and why is unknown. Candidate causes are turns still queued when stdin reached end of file (row 146), an instruction lost in the summary, and a stop at the boundary such as the thrash stop `docs/precompact-hook-behavior.md:382` records. Whether a Read delivers content after an automatic compaction is therefore unmeasured. [unverified] Phase 0's `main-pressure` leg is built against each cause, and B's automatic rows measure it. anchors: row15, row16 — superseded by row167: "Whether a Read delivers content after an automatic compaction is therefore unmeasured" is obsolete — superseded by row169: "The compaction re-attached no Read result" is obsolete as a general rule, because a compaction also returns files by path or with their text
140. This plan revision starts from A2, the engineer's answer to whether to start it there. [engineer-verified: "Yeah I guess so"] anchors: root
141. The spine-first deny stays in this plan's scope. [engineer-verified: "Deny names the spine first"] anchors: root
142. Probe B's automatic row stays in this plan's scope. [engineer-verified: "Probe B automatic row"] anchors: root
143. The Cursor step's `preCompact` logging and on-demand summarize stay in this plan's scope. [engineer-verified: "Cursor step: preCompact + summarize"] anchors: root
144. The definite design-record supersession note stays in this plan's scope. [engineer-verified: "Definite design-record note"] anchors: root
145. `/ready-for-review`'s cumulative pass and `/review-pr`'s pass invoke `/code-review` with the arguments `unrouted <path>`, which a bare staged-diff invocation lacks. [verified: `ready-for-review/SKILL.md:91`; `review-pr/SKILL.md:86`] Whether that makes a later invocation in the same context append the whole skill again, as G1's reading of the docs says, is unmeasured. [unverified] anchors: row136
146. `_run_claude_to_completion` takes only `DEVNULL` or a readable file as stdin and writes no pipe, and the existing eval writes every turn to a file before launch. Whether the CLI runs turns still queued when stdin reaches end of file is unstated, and streaming input writes one `result` record per turn. [verified: `evals/measure_subagent_model_resolution.py:746-748`; `evals/measure_skill_reinjection.py:22-23`, `:27`, `:269-274`] anchors: row139
147. An automatic boundary's `compactMetadata.preservedMessages` named 6 records on one build, the last user turn included, and no preserved record is written again after the boundary. Whether the model sees them again is not determinable from the files. [verified: `docs/precompact-hook-behavior.md:121`] anchors: row139
148. Grok Build's skills page says a skill typed with `/` attaches to one message. [unverified: the backend review's reading of docs.grok.com/build/agents-window/skills; not read here] anchors: row138
149. The repo's `SessionStart(compact)` hook delivered its `additionalContext` block into a main context after a manual compaction, and fired at each automatic one, interactive and headless, where the resumed agent quoted from the block, on 2.1.323. [verified: `docs/precompact-hook-behavior.md:230-234`] anchors: root
150. Every Cursor payload the adapter reads carries `conversation_id`, and the adapter's table records `preCompact`'s one field, `trigger`, as documented but never observed. [verified: `claude/.claude/scripts/cursor-adapter/field-table.json:10-12`, `:130-133`] anchors: row138 — superseded by row161: the `conversation_id` half's bearing on the Cursor capture, which no longer filters by conversation
151. The repo's transcript-reading context nudge reports schema drift for an estimate it cannot read. [verified: `nudge-handoff-near-context-cap.sh:76`] anchors: root
152. M3's compact arm also emits the pointer line "if a `code-review` round is in progress, Read the spine and every file under `code-review/parts/` whole before continuing." [engineer-verified: "Adopt the line (Recommended)"] anchors: root — superseded by row153: the quoted line's wording is obsolete — superseded by row163: the whole row, because the compact arm emits no pointer line
153. M3's compact arm emits the pointer line "If a `code-review` round is in progress, Read `<config dir>/skills/code-review/SKILL.md` whole if its steps are no longer in your context, then Read every `.md` file under `<config dir>/skills/code-review/parts/` whole before continuing." in place of row 152's wording. [engineer-verified: "Use the architect's wording (Recommended)"] anchors: root — superseded by row163: the whole row, because the compact arm emits no pointer line
154. `claude/.claude/hooks/_lib.sh` and its helper test join this plan's Critical files. [engineer-verified: "Add both files (Recommended)"] anchors: root — superseded by row155: the `claude/.claude/hooks/_lib.sh` naming, as the helper's home — superseded by row162: the helper test joining this plan's Critical files, because no shared helper exists
155. The path helper lives in a new `claude/.claude/hooks/_skill-parts-lib.sh`, not in `_lib.sh`; `claude/.claude/hooks/_lib.sh` and `code-file-size-exceptions.toml` leave this plan's Critical files. [engineer-verified: "New _skill-parts-lib.sh (Recommended)"] anchors: root — superseded by row162: "The path helper lives in a new `claude/.claude/hooks/_skill-parts-lib.sh`" is obsolete, because each hook builds the paths inline — superseded by row183: `code-file-size-exceptions.toml` leaving this plan's Critical files, because row183 adds it back
156. A `_`-prefixed `.sh` file in `claude/.claude/hooks/` is a helper library by its name alone, so `_all_hook_files()` leaves it out of `ALL_HOOKS`, and with it out of the `docs/hooks.md` entry check and the `hook-class` header checks: it needs neither an entry nor a header. These checks still bind it:
     - `test_helper_library_sourcing.py` fails it unless a tracked shell file sources it in an accepted shape, `. "${0%/*}/<name>"` among them;
     - `test_hook_alignment.py` fails a `settings.json` handler that names it;
     - the `\s` and early-exit-grep scans run over it;
     - `test_shell_lib_function_liveness.py` sources `_lib.sh` before it and fails a column-0 function that no other tracked shell or Python file names.

     `build_isolated_hook` and `symlink_hooks_lib_chain` link every helper library by that name rule. The generic gate checks run a gate in place, or copy it alone so it denies at its `_lib.sh` bootstrap before any later source, and the Cursor matrix tests use the shared builder or copy the whole hooks directory. [verified: `claude/.claude/tests/helpers.py:406-408`, `:1351-1352`, `:2854-2855`; `test_hook_alignment.py:110-127`, `:153`, `:160`, `:176-177`, `:1269-1273`, `:1393-1397`, `:1860-1862`, `:3018-3026`, `:3567-3572`; `test_helper_library_sourcing.py:35-38`, `:83-84`; `test_shell_lib_function_liveness.py:157`, `:196`; `test_cursor_adapter_gate_matrix_arms.py:205`, `:833`] anchors: root — superseded by row162: the whole row, because no helper library exists
157. Probe J (the large-skill cut) stays in this plan's scope. [engineer-verified: "Probe J (large-skill cut)"] anchors: root — superseded by row160: the whole row
158. The kit feed loop for main-pressure stays in this plan's scope. [engineer-verified: "Kit feed loop for main-pressure"] anchors: root
159. The Cursor capture limits stay in this plan's scope. [engineer-verified: "Cursor capture limits"] anchors: root — superseded by row161: every capture limit beyond the identity-field scrub, namely the same-conversation `preCompact` filter and the types-only record of a `preCompact` with no `conversation_id`
160. Probe J leaves this plan's scope. [engineer-verified: "Cut Probe J (Recommended)"] anchors: root
161. The Cursor capture limits reduce to the identity-field scrub. [engineer-verified: "Reduce to scrub only (Recommended)"] anchors: root
162. The two paths are computed inline in each hook, with no shared library; `claude/.claude/hooks/_skill-parts-lib.sh` and its test leave this plan's Critical files. [engineer-verified: "Inline, drop the library (Recommended)"] anchors: root — superseded by row163: "in each hook" is obsolete, because only the gate builds the two paths
163. M3's compact arm emits no pointer line; the existing compact block plus the spine's parts section plus the deny cover a main context. [engineer-verified: "Drop the pointer line (Recommended)"] anchors: root
164. `restore-session-state-on-compact.sh`'s block is built from the main transcript alone. After each compaction it tells the agent to re-read the `SKILL.md` of any skill whose step it continues, and lists the `SKILL.md` path of each skill loaded on the main thread, most recent first. It reads no subagent file. [verified: `claude/.claude/scripts/compaction-context.py:42-46`, `:124-132`, `:268-271`, `:280-285`; `docs/precompact-hook-behavior.md:230-231`] Whether any block reaches a subagent's own compaction is unmeasured. [unverified] anchors: row149
165. Rows 136 and 139 and phase 0's B and B2 measure headless `claude -p` sessions only. An interactive session's skill re-attach and post-compaction Read are assumed to behave alike. [unverified: the repo's spike recorded a different transcript echo for an interactive and a headless compaction, and left the interactive automatic case unrun (`docs/precompact-hook-behavior.md:384-387`)] Verification 13 checks an interactive re-Read after a manual `/compact`, and Verification 21 repeats it on a real part. The interactive automatic case stays assumed. anchors: row136, row139
166. `claude-skills/skills/code-review/SKILL.md` holds 101,253 characters at this branch's base, 6d39e03a, unchanged there since 4c213b58. `origin/main`'s later tip rewords three of its lines in place, L73, L139 and L254, so no line number this plan cites from it moves. [verified: `wc -m` over the file; `git diff --stat 4c213b58 6d39e03a` and `git diff -U0 6d39e03a origin/main` over the file] The backend review reports 101,251 characters at the tip. [unverified: not re-counted here] anchors: row137
167. Phase 0's Claude Code results, on 2.1.353 in headless sessions, each on the model the findings doc names for its run:
     - After a manual `/compact` (8 of 8) and after an automatic compaction (3 of 3), a whole re-Read of a file read before it returned the whole file. One of the automatic three had its first Read in the records the compaction preserved.
     - A second Read in the same context, and a subagent's Read of a file its parent had read, returned the whole file. No Read returned an unchanged-file stub.
     - A subagent's Read and its Bash call carried the same `agent_id` and the main context's session id. A subagent's own compaction fired `PreCompact`, `PostCompact` and `SessionStart` with source `compact`, each with its `agent_id`, and its re-Read after the compaction returned the whole file.
     - `/clear` and a fork each gave a new session id, and a resume kept its own. The fork and the resume each held the seed's Read, and the next Read after each of the three events returned the whole file.
     - Every logged session id and non-empty `agent_id` passed the validator.
     - A ranged Read's payload carried `offset` and `limit`, and its response held the returned text.
     - No text left a context without a compaction, in one main and one subagent context that each reached an automatic compaction on a 200,000-token window. A main context on a 1,000,000-token window lost none either, but reached only a manual compaction. The two automatic boundaries fell at 195,002 and 199,620 tokens.
     - A hook `timeout` of 20 outlasted an 11-second handler, and a 3,700-character line came back whole.
     - A subagent whose definition sets `model` `inherit`, dispatched by name, ran on the launch's model in both runs, and `--resume`, with and without `--fork-session`, ran with stream-json input.

     [verified: `docs/skill-part-loading-behavior.md`] anchors: row94, row136, row139
168. Phase 0's Cursor results, on Grok Build 3.36.4, from one conversation:
     - The `postToolUse` payloads of the whole-file and ranged Reads alike carried a `tool_input` of `file_path` alone. Their `tool_output` was a JSON string holding an absolute `file_path` and a `content_length`, and no returned text. A ranged Read differed from a whole one only by `content_length`.
     - `preCompact` fired on an on-demand summary, with a manual trigger and the conversation and session ids. An automatic summary was not measured.
     - A whole-file Read after the summary returned the whole file, as the control Read before it did.
     - The conversation id and the session id both passed the validator. No payload carried a `parent_agent_id`.
     - Whether text leaves a Cursor context without a compaction was not measured.

     [verified: `docs/skill-part-loading-behavior.md`; what each Read returned rests on one session's report of its conversation, because no payload holds the text] anchors: row40, row138
169. A compaction returns files as well as invoked skills, and phase 0's result covers large files only:
     - Each boundary phase 0 observed re-attached five files by path alone, with no text. Every one held about 18,000 characters, about 11,650 to 12,740 tokens. [verified: `docs/skill-part-loading-behavior.md`]
     - The vendor's page says a compaction re-reads up to five files, "choosing the ones modified most recently", and "A file over 5,000 tokens comes back as a path reference without its content". [verified: `docs/handoff-nudge.md:79`, which quotes the page; the page was not re-fetched here]
     - A 19,000-character prose part is about 4,750 estimated tokens, so up to five parts may come back with their text. No file known to be within the vendor's limit was measured. Row 139's 15,496-character files came back without text, but their token size is not recorded. What a re-Read returns after a file came back with its text is unmeasured. [unverified]

     anchors: row139, row167 — superseded by row176: "about 11,650 to 12,740 tokens" as a count for each file, and a part's estimated size with "so up to five parts may come back with their text", are obsolete
170. The observed Cursor host appends a hook's payload to its command text as a here-document, which feeds only the last command. The adapter wraps every entry in one guard whose last command is not the shim, so the shim read zero bytes. Each entry that gates a call then denied it with `payload-malformed`, and each informational one did nothing. [verified: `docs/skill-part-loading-behavior.md` § "How the host delivers a hook's payload"; `claude/.claude/scripts/cursor-adapter/cursor_adapter/hooks_json.py:165-183`, which all five entry-building calls in that file use] The delivery was observed on `beforeSubmitPrompt` and inferred for `sessionStart` and `preToolUse`. For every other event, `postToolUse` included, it is not established. [unverified] anchors: row50, row168 — superseded by row177: "[verified" on the delivery account is obsolete as more than one session's log
171. The characters-divided-by-4 estimate ran about threefold low on phase 0's hexadecimal text, and the content of the skills row 136 measured is not recorded, so the estimate's error for G1's pool figures is unknown. [verified: `docs/skill-part-loading-behavior.md`] A3's rejection does not need those figures: the docs state the 25,000-token pool, an estimate that runs low makes `code-review`'s text larger against it, and the Cursor-parity ground uses no estimate. [unverified: the architect's weighing] anchors: row136, row137 — superseded by row178: weighing only an estimate that runs low is obsolete
172. Under Cursor, a ranged Read that credits as a whole one is an accepted gap, and the plan records it. [engineer-verified: "Accept the gap, record it (Recommended)"] anchors: root
173. Phase 1 ships the Cursor arms, and the adapter guard fix is its own PR. [engineer-verified: "Ship, adapter fix as its own PR (Recommended)"] anchors: root
174. Row 167's results on `/clear`, a resume, a subagent's own compaction and the logged ids come from headless `claude -p` sessions with one subagent type. `/clear`, the resume and the subagent's compaction were each seen once. [verified: `docs/skill-part-loading-behavior.md` § "Launches"; `docs/skill-part-loading-behavior.md` § "Session events"] Row 168's ids come from one Cursor conversation. An interactive session, and another kind of session or agent, are assumed to behave alike. [unverified] Verification 13 exercises an interactive `/clear`. It also exercises an interactive session's ids and one subagent's, because an id that fails validation writes no credit. An interactive resume and a subagent's own interactive compaction stay assumed. anchors: row165, row167, row168
175. A subagent's own compaction event carries the same `session_id` as that subagent's Read events, so M3's `clear` finds its credit. [unverified: `docs/skill-part-loading-behavior.md` lists `session_id` among the compact event's keys, but relates a value only for the subagent's Read and Bash events, which carry the main context's id] The capture check that opens Verification's phase 1 list reads phase 0's saved captures for it. anchors: row167 — superseded by row180: "[unverified" and the pending capture check are obsolete, because the saved captures show the match
176. What is known of a file's re-attach by size, in place of the row 169 text its marker names:
     - The vendor's page states only that a file over 5,000 tokens comes back as a path without its content. That a smaller file comes back with its content is an inference from it. [verified: `docs/handoff-nudge.md:79`, which quotes the page]
     - "About 11,650 to 12,740 tokens" is each context's median rise for one whole-file Read, over three contexts, not a count for each re-attached file. [verified: `docs/skill-part-loading-behavior.md` § "Whether text left a context without an event"]
     - No part's token size is known, because the characters-divided-by-4 estimate's error for prose is unknown (row 171). A part may come back as a path or with its text.
     - What a re-Read returns after a file came back with its text is unmeasured. Verification 13 and 21 look for the case after a manual `/compact`, and nothing covers it after an automatic compaction. [unverified]

     anchors: row169, row171
177. Row 50's "delivers" and M8's "delivered" mean an arm the adapter generates and its tests run. [verified: `test_cursor_adapter_gate_matrix_arms.py:79-81`, `:118`, `:428-436`] Row 170's account of how the observed host delivers a payload rests on one session's diagnostic hook and log, not on the captures. [verified: `docs/skill-part-loading-behavior.md:10-13`] anchors: row50, row170
178. The characters-divided-by-4 estimate's error for prose can run either way. If it runs high, `code-review`'s 101,253 characters still take more than half the docs' 25,000-token pool unless they average over about 8.1 characters per token, which is 101,253 divided by 12,500. A3's rejection therefore holds in both directions. [unverified: the architect's weighing] anchors: row137, row171
179. Cursor's Claude Code import runs untranslated copies of the hooks beside the adapter's entries, and a deny from either source wins. [verified: `docs/cursor-adapter.md:73`] The import maps a hook's matcher but not its payload, so a `Bash` matcher selects Cursor's Shell tool and the copy receives the tool name `Shell`. [verified: observation O16, `.claude/plans/cursor-adapter.md:54-57`, made on Cursor IDE 3.27.22 (`:34`), with the live code-review gate also not blocking under one Cursor CLI build (`:163`, `:171`)] The payload an imported gate receives was not checked on the 3.36.4 build phase 0 observed. A gate that filters on `Bash` after its parse allows that call. [verified: `require-code-review.sh:75-80`] A native `postToolUse` Read carries `session_id` and `tool_input.file_path`, so the recorder's copy credits under that `session_id`. [verified: `docs/skill-part-loading-behavior.md` § "Observed shapes"] anchors: row48, row50
180. In run 2's `subagent` leg, the one `SessionStart` event with source `compact` carries the subagent's `agent_id`. Its `session_id` is the one on all 26 of that subagent's Read events, 17 before the compaction and 9 after, and on the main context's one Read. M3's `clear` therefore finds the subagent's credit. [verified: one reader's reading of phase 0's saved captures, kept outside the repository] The reading covers one headless compaction. An interactive one stays assumed (row 174). anchors: row167, row175
181. What the recorder's import copy may write, and what already writes that way:
     - `log-routing-read.sh`, the recorder's template, tests only the tool name, the path and `session_id`, so its import copy writes a per-session file on an untranslated Cursor Read. [verified: `log-routing-read.sh:16-44`]
     - The gate matrix's raw-payload import arm sends an informational hook a benign payload. Its child-payload import arm sends the hook's write trigger and allows writes under the default config dir. [verified: `test_cursor_adapter_gate_matrix_arms.py:494-506`, `:676-688`, `:720-736`]
     - The two session writers decline because their copies register a Cursor process in `sessions/`, and a copy reads bare `~/.claude`. [verified: `.claude/plans/cursor-adapter.md:921`, `:929`]
     - The recorder's copy credits rather than declines. [unverified: the architect's weighing]

     anchors: row179
182. The Read tool's `totalLines` is the file's newline count plus one: 353 on every Read of a 352-line file and 282 on every Read of the 281-line `PROBE.md`, each line of both ending in a newline. [verified: one reader's count over the 68 Read events in phase 0's saved captures, kept outside the repository; `docs/skill-part-loading-behavior.md` § "Generated files" for the two line counts] anchors: row17, row167
183. `claude/.claude/hooks/tests/_skill_part_helpers.py`, `claude/.claude/hooks/tests/test_enforce_marker_script_shape.py`, `claude/.claude/hooks/tests/test_hook_alignment.py`, `claude/.claude/hooks/tests/_cursor_gate_matrix_helpers.py` and `code-file-size-exceptions.toml` join this plan's Critical files. [engineer-verified: "Keep all six (Recommended)"] anchors: root
184. `claude/.claude/scripts/tests/test_cursor_adapter_install_sandbox_dirs.py` joins this plan's Critical files. [engineer-verified: "Include it (Recommended)"] anchors: root
185. `claude/.claude/hooks/require-skill-part-read.sh`, `claude/.claude/hooks/track-skill-part-reads.sh`, `claude/.claude/scripts/skill_parts.py`, `docs/design-decisions/gated-skill-parts.md`, `docs/cursor-adapter.md`, `docs/hooks.md`, `claude/.claude/scripts/tests/test_skill_parts.py`, `claude/.claude/hooks/tests/test_skill_part_round_trip.py`, `claude/.claude/hooks/tests/test_require_skill_part_read.py`, `claude/.claude/hooks/tests/test_track_skill_part_reads.py`, `claude/.claude/hooks/tests/_skill_part_helpers.py`, `claude/.claude/hooks/tests/_cursor_gate_matrix_helpers.py`, `claude/.claude/tests/helpers.py` and `claude/.claude/tests/skill_part_probe_records.py` join this plan's Critical files, in dispatch 1b. [engineer-verified: "Add them to the plan (Recommended)"] anchors: root
186. `code-file-size-exceptions.toml`, `CHANGELOG.md`, `docs/design-decisions/skill-review-gate-disarms-on-empty-base-relative-diff.md`, `claude/.claude/hooks/tests/test_cursor_adapter_gate_matrix_arms.py`, `.claude/rules/citation-grammar.md` and `.claude/rules/review-pipeline-dispatch.md` join this plan's Critical files, in dispatch 1b. [engineer-verified: "Add all six (Recommended)"] anchors: root
187. `require-skill-review.sh`'s `gated_paths_at_base` passes every pathspec it is given to one `git diff`, so the listing that covers `ROUTING.md` can cover parts too. The hook's documented worst case is 146s, and 594s at the record's bound of 64 staged `SKILL.md` files, which a test holds under the 600s default hook timeout. One more capped listing adds 7s, which makes 601s. [verified: `plugins/skill-management/hooks/require-skill-review.sh:188-196`, `:243`; `test_require_skill_review.py:5355-5373`; `docs/design-decisions/skill-review-gate-disarms-on-empty-base-relative-diff.md:141-145`] anchors: row24, row60
188. The architect decides what dispatch 1b does about local test selection for a part change. [engineer-verified: "Ask the architect"] anchors: root
189. `select-tests.py` takes its path-to-test rows from `_named_tests.py`, where a `.md` path selects a test only through an override or added-tests entry, and no entry matches a part. The selection record accepts that a skill body edit without an override entry selects no test, because CI runs the suite. [verified: `claude/.claude/scripts/select-tests.py:87`; `claude/.claude/scripts/_named_tests.py:20`, `:76-226`; `docs/design-decisions/local-test-selection-is-name-and-import-only.md:24`, `:29`] anchors: row188
190. `claude/.claude/scripts/select-tests.py` and `claude/.claude/scripts/tests/test_select_tests.py` leave phase 2's Critical files, and phase 2 leaves local test selection unchanged. [engineer-verified: "Drop it (Recommended)"] anchors: row189
191. `CONTRIBUTING.md` joins this plan's Critical files, in dispatch 1b. [engineer-verified: "Edit it and add to plan (Recommended)"] anchors: root
192. `claude-skills/skills/tests/test_code_review_round_cap_second_noise_stop.py`, `claude-skills/skills/tests/test_durable_text_skill.py`, `claude-skills/skills/tests/test_extract_governing_rule.py` and `evals/review_bench/defects.py` join this plan's Critical files, in phase 2. [engineer-verified: "Keep, add to plan (Recommended)"] anchors: root

## Critical files

**Phase 0, complete.** This entry is kept as the record. M9 states how the session builds, runs, re-runs and reads the probe kit (row 112). Phase 0's one committed file:
- `docs/skill-part-loading-behavior.md` (new): the findings M9 lists, beside `docs/precompact-hook-behavior.md`.
- Reuse, which the kit and the readers import or call from the checkout without editing it:
  - `evals/measure_skill_reinjection.py`: `build_run_command`, `_run_claude_to_completion` for every launch but `main-pressure`, which feeds its turns through the kit's own loop (row 146), `RunFields.last_cost_is_the_runs_cost`;
  - `evals/review_bench/runner.py`: `wait_for_session_flush`;
  - `evals/measure_subagent_model_resolution.py`: `route_termination_signals_to_keyboard_interrupt`, `abort_if_subagent_model_env_set`, `parse_subagent_dispatches`, the `--agents` override shape (`:285-300`), the no-`model`-parameter dispatch line (`:193-196`);
  - `claude/.claude/scripts/transcript_analysis/`: `session_pricing.price_sessions_by_utc_day`, and `pricing`'s `_context_at_turn`, `dedup_turns_by_request_id` and `_context_window_for_model`;
  - `_lib.sh`: `_lib_valid_session_id_component`.

**Phase 1, dispatch 1a: the mechanism.**
- `claude/.claude/hooks/track-skill-part-reads.sh` (new)
- `claude/.claude/hooks/require-skill-part-read.sh` (new)
- `claude/.claude/scripts/skill_parts.py` (new)
- `claude/.claude/tests/skill_part_probe_records.py` (new): Claude Code's and Cursor's hook payloads in the shapes `docs/skill-part-loading-behavior.md` records, every value synthetic. The recorder, gate and round-trip suites import it.
  - It holds distinct valid ids for a main context, a subagent, a sibling subagent and a fork, and invalid ones: a non-ASCII letter, a non-ASCII digit, `.`, `/`, a space and empty.
  - It is the one definition of the Cursor `postToolUse` Read payload, in the shape row 168 records:
    - a `conversation_id` and a `session_id` with different values;
    - a `tool_input` of `file_path` alone, for the whole-file and the ranged payload alike;
    - a `tool_output` JSON string with an absolute `file_path` and a `content_length`, the ranged payload's `content_length` being the only difference between the two;
    - each field the capture dropped or cut, namely `workspace_roots`, `user_email`, `transcript_path` and the original form of `tool_input.file_path`, labelled invented there;
    - two more payloads labelled as never observed: a marked call's, with `parent_agent_id`, and one whose `tool_input` holds `offset` and `limit`.
  - Its `SessionStart` payloads cover each source the findings doc records, `startup`, `resume`, `clear`, `fork` and `compact`, the last for a main context and for a subagent. The subagent one carries the main context's `session_id` (row 180).
  - Every absolute path in it starts with one fixed placeholder root, `/placeholder/`, and no email value holds an `@`.
  - It holds the part names both hooks must refuse, among them `notes_A.md`, which M2's spelling matches only inside the name, and the lowercase `checklist.md`.
  - A test in `test_track_skill_part_reads.py` fails when an absolute path in this module does not start with the placeholder root. It also fails when this module or `docs/skill-part-loading-behavior.md` contains `/Users/`, `/home/`, `/root/`, `/private/`, `/Volumes/`, `\Users\`, `claude-accounts` or an `@`. The module holds data only, so no decorator trips the `@`.
- `docs/skill-part-loading-behavior.md`, two edits that carry no id (row 180):
  - one sentence saying the subagent's `SessionStart` `compact` event carried the same `session_id` as that subagent's Reads and the main context's;
  - a fourth exception, last in the "How each result was read" list, saying one reader took that result, with the list's count changed from three to four.
- `claude/.claude/scripts/select-tests.py` and `claude/.claude/scripts/tests/test_select_tests.py`: a row mapping the fixture module to `HOOKS_TESTS_DIR`, as `CONFIG_ROWS_MODULE`'s row at `select-tests.py:953` maps its module
- `claude/.claude/hooks/tests/test_track_skill_part_reads.py` (new)
- `claude/.claude/hooks/tests/test_require_skill_part_read.py` (new)
- `claude/.claude/hooks/tests/test_skill_part_round_trip.py` (new)
- `claude/.claude/scripts/tests/test_skill_parts.py` (new)
- `claude/.claude/tests/helpers.py`, shared by the recorder, gate and round-trip suites:
  - a builder that spells out the credit-directory layout;
  - a builder for a config dir whose `skills` directory is a symlink, as the stow layout gives;
  - the layouts the recorder refuses: a symlink at `.skill-part-reads.d` itself, at a session, context and skill directory under it, and at a part's credit-file name, both dangling and pointing at a file;
  - one layout it accepts: the config dir itself a symlink, every other component real;
  - the gated skill's name, `code-review`, which phase 1b's manifest test also imports.
- `claude/.claude/settings.json`
- `docs/hooks.md`: two hook entries, the tier row and counts
- `README.md`: the hook gate table
- `.gitignore`: `claude/.claude/.skill-part-reads.d/`
- `claude/.claude/scripts/transcript_analysis/denials.py`, and `claude/.claude/scripts/tests/test_transcript_denials.py` if it pins the label list
- Cursor: `claude/.claude/scripts/cursor-adapter/hook-shim.py` (M8), `claude/.claude/scripts/tests/test_cursor_adapter_gates_twin_runs.py` (`AGENT_FIELD_READERS`), `claude/.claude/hooks/tests/test_cursor_adapter_gate_matrix_arms.py` (both delivered arms, and the recorder's row in `INFORMATIONAL_WRITE_TRIGGERS`), `claude/.claude/scripts/cursor-adapter/parity-exceptions.json`, `docs/cursor-adapter.md`
- `docs/design-decisions/gated-skill-parts.md` (new)
- `CHANGELOG.md`
- Added after approval (rows 183, 184; the sixth file row 183's quote counts is `claude/.claude/hooks/tests/conftest.py`, which this branch leaves unchanged, so it is not listed): `claude/.claude/hooks/tests/_skill_part_helpers.py`, `claude/.claude/hooks/tests/test_enforce_marker_script_shape.py`, `claude/.claude/hooks/tests/test_hook_alignment.py`, `claude/.claude/hooks/tests/_cursor_gate_matrix_helpers.py`, `claude/.claude/scripts/tests/test_cursor_adapter_install_sandbox_dirs.py`, `code-file-size-exceptions.toml`
- Reuse: `_lib_parse_tool_input_or_deny`, `_lib_valid_session_id_component`, `_lib_config_dir`, `_lib_command_invokes_tool_subcmd` and `_lib_capped` from `_lib.sh`; `log-routing-read.sh` and `require-routing-read.sh` as structural templates; `restore-session-state-on-compact.sh` for the compact self-filter and the hook-to-Python call; `_cursor_payloads.py` for the shim harness and Cursor's Shell payloads. No new suite uses its `read_post` builder, whose plain-text `tool_output` is not the shape the observed host sent.

**Phase 1, dispatch 1b: parts as a skill-file class.** Runs after 1a, because its docs cite 1a's design record and hook names.
- `claude/.claude/hooks/check-skill-length.sh`, `claude/.claude/hooks/tests/test_check_skill_length.py`
- `plugins/skill-management/hooks/require-skill-review.sh`, `plugins/skill-management/skills/skill-review/SKILL.md`, `plugins/skill-management/.claude-plugin/plugin.json`
- `claude/.claude/scripts/marker.sh`, `claude/.claude/hooks/tests/test_require_skill_review.py`, `claude/.claude/hooks/tests/test_marker_script.py`
- `claude-skills/skills/tests/_skill_md_helpers.py` (`_all_skill_runtime_files()`, `_all_skill_runtime_paths()`), `claude-skills/skills/tests/test_skill_parts_manifest.py` (new)
- The scans that move onto them: `claude-skills/skills/tests/test_skill_citation_grammar.py`, `test_skill_url_placement.py`, `test_per_account_path_contracts.py`, `test_skills.py`, `test_review_dispatch_contracts.py`, `test_ready_for_review_skill.py`, `test_review_scope_rules.py`
- `docs/skills.md`, `.claude/rules/skill-and-agent-self-review.md`, `docs/design-decisions/no-shared-skill-partials.md`
- `docs/design-decisions/skill-character-cap-for-compaction-reinjection.md`: the dated supersession line M6 states, pointing at `docs/skill-part-loading-behavior.md` (row 144)
- Added after approval (row 185), for the review fixes deferred from PR #1808: `claude/.claude/hooks/require-skill-part-read.sh`, `claude/.claude/hooks/track-skill-part-reads.sh`, `claude/.claude/scripts/skill_parts.py`, `docs/design-decisions/gated-skill-parts.md`, `docs/cursor-adapter.md`, `docs/hooks.md`, `claude/.claude/scripts/tests/test_skill_parts.py`, `claude/.claude/hooks/tests/test_skill_part_round_trip.py`, `claude/.claude/hooks/tests/test_require_skill_part_read.py`, `claude/.claude/hooks/tests/test_track_skill_part_reads.py`, `claude/.claude/hooks/tests/_skill_part_helpers.py`, `claude/.claude/hooks/tests/_cursor_gate_matrix_helpers.py`, `claude/.claude/tests/helpers.py`, `claude/.claude/tests/skill_part_probe_records.py`
  - The dispatch is handed the fixes as a numbered list, `agent-reviews/dispatch-1b-deferred-fixes.md`, which is untracked. PR #1808's review-findings tables hold each decision.
- Added after approval (row 186): `code-file-size-exceptions.toml`, `CHANGELOG.md`, `docs/design-decisions/skill-review-gate-disarms-on-empty-base-relative-diff.md`, `claude/.claude/hooks/tests/test_cursor_adapter_gate_matrix_arms.py`, `.claude/rules/citation-grammar.md`, `.claude/rules/review-pipeline-dispatch.md`
  - In `test_cursor_adapter_gate_matrix_arms.py`, `LISTED_WRITES` allows the credit directory that `require-skill-part-read.sh` creates before it denies. The deny trigger's setup does not create that directory first, which would hide the write.
- Added after approval (row 191): `CONTRIBUTING.md`, whose sentence on when to run `/skill-review` names a skill part beside `SKILL.md`

**Phase 2**, one `code-writer` dispatch, because the move, the re-points and the tests share one section-to-part map.
- `claude-skills/skills/code-review/SKILL.md`
- `claude-skills/skills/code-review/parts/CHECKLIST.md`, `DOMAINS.md`, `SPAWNING.md`, `CHANGE_TYPES.md`, `LEDGER.md`, `ROUND_CAP.md`, `DISPOSITION.md`, `DEFER_AND_CHALLENGE.md` (all new)
- Citations: `claude-skills/skills/ready-for-review/SKILL.md`, `claude-skills/skills/review-pr/SKILL.md`, `claude-skills/skills/review-pr/REFERENCES.md`, `claude-skills/skills/plan-review/REFERENCES.md`, `claude-skills/skills/subagent-delegation/SKILL.md`, `claude/.claude/agents/review-orchestrator.md`, `claude/.claude/agents/skill-fidelity-reviewer.md`, `claude/.claude/hooks/require-architect-consult.sh`, `claude/.claude/scripts/_review-ledger-lib.sh`, `docs/hooks.md`, `docs/scripts.md`, `docs/cost-levers-considered.md`
- Readers of moved content: `claude/.claude/tests/helpers.py` (`change_type_table_rows`), `evals/run_skill_evals.py` (`extract_governing_rule`), `evals/README.md`, `evals/review_bench/defects.py`
- `claude/.claude/tests/helpers.py` also gains the one definition of `code-review`'s eight part names, as literals written from the seams table, imported by the manifest test and the round-trip test
- Skill-tree tests: `claude-skills/skills/tests/_skill_md_helpers.py`, `test_code_review_challenge_and_round_cap.py`, `test_code_review_disposition_rules.py`, `test_plan_architect_routing_contracts.py`, `test_review_dispatch_contracts.py`, `test_review_ledger_wiring.py`, `test_review_orchestrator_and_review_pr.py`, `test_review_scope_rules.py`, `test_convention_skills.py`, `test_doc_cross_references.py` (the non-skill resolution test), `test_skill_parts_manifest.py` (the eight-part assertion), and `test_skills.py` and `test_trigger_detector.py` where they read a moved block, `test_code_review_round_cap_second_noise_stop.py`, `test_durable_text_skill.py`, `test_extract_governing_rule.py` (new)
- Hook and script tests: `claude/.claude/hooks/tests/_review_ledger_helpers.py`, `test_agent_roster.py`, `test_design_decision_files.py`, `test_hook_alignment.py`, `test_reconciliation_block_consistency.py`, `test_require_code_review.py`, `test_review_ledger_script.py`, `test_skill_part_round_trip.py` (the real-tree case), `test_require_architect_consult.py` if it pins the deny text, and `claude/.claude/scripts/tests/test_findings_path_suffix.py`
- `docs/design-decisions/gated-skill-parts.md`: the context-cost sizes Verification 15 measures, and Verification 13's re-Read result (M6)
- Reuse: `_skill_file` and `_heading_section_text` in `_skill_md_helpers.py`, with one added helper that returns a skill's part path; `_assert_citation_resolves_to_heading` for the non-skill resolution test.

Projected diff: about 3,870 lines: phase 0 about 140, the findings doc; phase 1 about 2,230; phase 2 about 1,500, about 920 of which is text moving between `SKILL.md` and its parts. The probe kit is not counted.

## Verification

Phase 0, complete. Steps 1 to 3 are kept as the approved record, and no later phase runs them again:
1. Before each paid run, a no-spend check that the session inspects. It is not a test suite, and nothing in it is committed.
   - The session runs the run's command from Verification 2 with `--dry-run`, which generates the temp project and runs the launch loop against a stand-in for `claude`, creating no log root under `<data>`. It checks the printout against M9:
     - each probe, filler and ballast file: its size, its three distinct labeled nonce lines, its 50-character lines and a line count under 2,000;
     - `PROBE.md`'s one long line: exactly 3,700 characters, opening with its labeled head nonce and ending with its labeled tail nonce;
     - for run 2, each list projected at 150% of the window or more at the `--rise` the session passed;
     - the project's `settings.json`: the logger registered for every event M9 names, and the denier with `"onFailure": "block"` and `"timeout": 20`;
     - the `--agents` entry, each dispatch line's no-`model`-parameter and one-call-per-turn text, and the `main-pressure` leg's first Read turn, its one-Read-per-turn ballast text and its three closing Read turns;
     - the `fork-resume` turns: each Read turn's fixed-word reply text, and each recall turn's no-tool-call text and nonce label, no two launches naming the same label;
     - the run's model, cap and timeout as rows 81 and 93 set them, and each launch's argv by M9's launch rules, with no permission-bypass flag.
   - The spend rules, from two dry runs of run 1's command whose stand-in writes an `init` and a `result` record and exits 0. They run again after any kit change to the launch loop.
     - With the stand-in charging 60% of the cap per launch, the first launch's `--max-budget-usd` is the cap, the second's is 40% of it, and no third launch starts.
     - With the stand-in writing no `total_cost_usd`, no launch after the first starts.
   - The `main-pressure` feed, from one dry run of run 2's command with `--legs main-pressure`, whose stand-in answers each turn it reads with a `result` record and, after a set ballast turn, runs the kit's real logger on a synthetic `SessionStart` payload with source `compact`, so the loop reads the file the logger writes:
     - no ballast turn follows that one;
     - the three closing turns follow, naming `PROBE.md` and then the last two ballast files sent;
     - no turn is sent before the `result` of the turn before it;
     - stdin closes after the last closing turn's `result`.
   - The refusals, each before any launch: `CLAUDE_CODE_SUBAGENT_MODEL` set, a variable whose name contains `COMPACT` set, an `--attempt` other than 1 or 2, and a log root that already exists.
   - It pipes synthetic payloads, never captured ones, into the hooks:
     - the denier, on its probe command, takes 11 seconds, writes its completion file and denies, and it allows any other command at once;
     - the logger writes one event file into the current launch's log directory and prints nothing;
     - the Cursor logger mode, run under each event argument it is registered with:
       - given three `postToolUse` Read payloads, one whose path ends in the nonce file's last four components, one whose path does not and one malformed, it writes one file, for the first;
       - given one `preCompact` payload in the shape `field-table.json` documents, plus one key naming an email, it writes one file, which does not hold that key's value;
       - no file it writes holds a `cwd`, `workspace_roots` or `transcript_path` value, or a path value longer than its last four components;
       - it exits 0 with empty stdout on all four.
   - Before run 1's first paid launch, `/code-review` covers the kit's files, and a later kit change is reviewed before that change's first paid launch (row 114).
2. Run 1, then run 2, each with the parameters the kit holds (rows 81, 93, 117). `<kit>` is the kit's directory and `<data>` the directory holding its log roots, both outside the repository. The session runs each command with the Bash tool in the background and waits for its completion notice, because a foreground call ends at 600 seconds (row 109).
   - `scripts/venv-run.sh python3 <kit>/run_probes.py --run 1 --attempt 1 --data-root <data>`
   - `scripts/venv-run.sh python3 <kit>/run_probes.py --run 2 --attempt 1 --rise <m> --data-root <data>`

   If a run ends other than by its completion notice, the session looks for any `claude -p` process whose argv carries one of the attempt's session ids, read from its launches' argv files, and ends each one it finds with SIGTERM.

   After each attempt, both of M9's readings run, the blind subagent's under the conditions M9 states. The session compares them probe by probe, and every disagreement goes to the engineer before any re-run it would decide.

   A re-run follows M9's re-run rule, with `--attempt 2` and `--legs`, such as `--legs fork-resume` for an inconclusive E fork or resume leg.
3. The engineer runs M9's Cursor step by hand from instructions the session gives, and hands the session its captured payloads, which both readers read. After the runs and the Cursor step, the session:
   - reports every probe's two readings and its settled result to the engineer, with the Claude Code version, each context's observed model, each launch's two spend figures and charge, and each blind reader dispatch's reported usage;
   - writes `docs/skill-part-loading-behavior.md` as M9 states;
   - checks each figure that file carries from rows 136 and 139 against those rows;
   - runs a one-off `grep` for `/Users/`, `/home/`, `claude-accounts` and `@` over that file and over the results it will return to `plan-architect`, and resolves every hit before the commit;
   - commits the file under Verification 4 to 6;
   - gives the engineer the paths the runs left outside the repository, to remove once the findings are committed:
     - the kit;
     - the log roots;
     - the Cursor step's capture directory;
     - any temp project;
     - the session-store transcripts;
   - deletes none of them itself;
   - returns the results to `plan-architect` before phase 1 starts, without any spend figure, charge or reported usage, so no plan revision carries one.

Every phase, before each commit:
4. `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py`.
5. `scripts/venv-run.sh ruff check claude/.claude/ claude-skills/ plugins/ evals/` and `scripts/list-shell-files.sh | xargs -0 scripts/venv-run.sh shellcheck`.
6. `/code-review` on each commit. It dispatches `skill-review` for `SKILL.md` and part edits, `claude-hook-review` for the new hooks, `plugin-semver` for `skill-management`, and `ai-instruction-and-memory-files` for the rule edit.

Phase 1:
7. The gate's tests include the inert case: with no `code-review/parts/` directory in the config dir, and with one holding no file in M2's spelling, every documented command shape of `marker.sh write` and `review-ledger.sh append` passes, on a payload with valid ids and on one whose `session_id` is missing.
8. The gate's tests cover the cases below. Only the uncredited-part deny names the spine: its first named path is the fixture spine's, and exactly the uncredited parts follow.
   - a deny naming the spine and then exactly the fixture's parts, a partial-credit deny naming the spine and then exactly the uncredited parts, and a pass after credit;
   - with every part credited, the spine never read and the fixture's `SKILL.md` deleted, an allow, because the gate neither enforces the spine Read nor checks the spine exists (M4, M5);
   - the uncredited-part deny's spine-line condition and each of its four instructions M4 lists, asserted present. The stop-and-report instruction is worded to compare the part list alone, never the spine line;
   - a file under `parts/` named for each part name the fixture module lists as refused, and a part under another skill's `parts/` directory, each never named;
   - a subagent denied on its parent's credit, the parent denied on a subagent's credit, and two sibling `agent_id`s kept apart;
   - the gated commands, each denying: an append of each disposition, an answer append, an append whose target is a variable, and `marker.sh write` of `code-review`, `cumulative-review` and `review-pr`.
     - The test spells out those three names.
     - It checks each is in `marker.sh`'s `WRITE_SKILLS` (`marker.sh:48`).
     - It checks that a write of each other `WRITE_SKILLS` name allows.
   - command shapes, each denying:
     - `marker.sh write skill-review && marker.sh write code-review && git commit …`, and the same with the two writes swapped;
     - two appends in one command;
     - a glued `x;marker.sh write code-review` and a glued `&&`;
     - `$(marker.sh write code-review)`, bare and inside double quotes;
     - an env-var prefix and a `sudo` prefix;
     - the tilde path, the `&& git commit` chain, and `--pass-kind` in any position;
   - each known gap in the gate header that gives an example command shape, one case per gap, labelled as that documented gap, expecting the allow, as `test_deny_default_branch_push.py:935-944` pins its own header's gaps;
   - an empty `agent_id` resolving to main, and a missing `session_id`, an invalid one and a non-empty invalid `agent_id` each denying with the stop-and-report text and naming neither the spine nor any part;
   - each layout `helpers.py` lists as refused allowing with one stderr line, and its accepted layout denying until the parts are credited;
   - every row of M4's fail-posture table, each allow-on-failure row paired with a control that denies the same payload under valid state. The shared suites already cover the first row (row 46). The status-2 case uses `conftest.py`'s `sed_split_stage_shim` and asserts M4's stderr line. The tool-name row's case is an untranslated Cursor Shell payload carrying a gated command, the import copy's input (M8), and its control sends the same command as a Bash call.
9. The recorder's tests cover:
   - one payload whose path, `offset` and `limit` pass, crediting alike whatever its response body: each host's shape from the fixture module, an absent, empty, error or unrecognized body, and an invented stub-like text. A comment at the test gives the reason, that refusing a stub would leave a deny no Read clears (M5);
   - a payload that would credit as a `Read`, sent once each with the tool name `Write`, `Edit` and `Bash`, writing no credit and no stderr line, with a control that sends it as a `Read` and credits;
   - M3's by-value rule on real temp part files, with every threshold written as a literal, not taken from the recorder's own count:
     - `offset` 0 and 1 credit, and `offset` 2 does not;
     - `limit` equal to M3's line count credits, and one less does not, on a file that ends in a newline and on one that does not;
     - a `limit` Read of a file gone at record time does not credit;
   - Cursor Read payloads from the fixture module, run through the real shim, so the recorder sees the parsed `tool_output` object:
     - the whole-file and the ranged one each credit under `conversation_id` and not under `session_id`. The ranged case is labelled as the accepted gap, and names the gate header line and the `docs/cursor-adapter.md` entry that document it (M8);
     - the one carrying `offset` and `limit` does not credit, because the shim passes both through (`hook-shim.py:1214-1217`);
   - the whole-file Cursor payload fed to the recorder untranslated, the import copy's input, crediting under its `session_id` (M8);
   - the redaction scan over the fixture module and `docs/skill-part-loading-behavior.md`;
   - path validation, each refused:
     - a wrong skill;
     - `..` in either name;
     - an embedded `/`;
     - a newline;
     - a NUL;
     - a trailing slash;
     - a non-`.md` name;
     - each part name the fixture module lists as refused;
     - a path one level deeper under `parts/`;
     - a whole Read of the spine, `skills/code-review/SKILL.md`, which writes no credit and no stderr line;
   - symlink cases with opposite outcomes, built with `helpers.py`'s builders:
     - a Read through a symlinked `skills` directory, and one under the accepted layout, each credited;
     - each refused layout writing no credit;
   - an empty `agent_id` crediting under `main`;
   - exit 0 on every failure path, one stderr line on a failed write or a failed clear, and no credit written outside the session's directory;
   - several parts credited by parallel Reads in one message;
   - the compact arm, each case exiting 0 with empty stdout:
     - `source` `compact` clears only the named context, for the fixture module's main payload and for its subagent payload;
     - `startup`, `resume`, `clear`, `fork` and a missing `source` clear nothing;
     - another session's directory stays intact.
10. `test_skill_part_round_trip.py` runs the real gate and recorder on a fixture `code-review` parts directory, under a plain config dir and under one whose `skills` directory is a symlink, and:
    - asserts a deny whose first named path equals the spine path spelled literally from the fixture's config dir, and that this path opens to the fixture's `SKILL.md`;
    - finds each part path in the deny text by the recorder's four-component suffix grammar, not by a pattern over the deny's prose;
    - feeds that exact path to the real recorder as a PostToolUse Read payload, re-runs the gate and asserts an allow.

    Each leg names its host:
    - Claude Code: a main and a subagent identity, using the fixture module's distinct synthetic ids, and a second identity's reads do not satisfy the first.
    - Cursor, through the shim: a main and a marked call. Before any Read is credited, each one's gated Shell call is denied, naming the spine and then the parts, because only the shim's `Shell` to `Bash` translation brings the call past the gate's tool-name filter (M4). Then each one's Read satisfies the other's gated call, the session-keyed behavior M8 documents. The marked Read payload is labelled as never observed. If a real subagent's Read lacks `parent_agent_id`, its credit lands under another id, which only a live check can show ("Out of scope").
11. Unit tests:
    - `test_skill_parts.py` covers:
      - `clear`'s confinement;
      - a `clear` that a refused layout from `helpers.py` makes fail: exit 0, exactly one stderr line, and the credit left in place;
      - the bash and Python id validators pinned equal.
12. Each new phase 1b scan passes over the real tree and fails on its seeded-violation control. The two corpus helpers pass the subset test M6 states.
    - Each dated supersession line phase 1b adds resolves its link. The one in `skill-character-cap-for-compaction-reinjection.md` names the version and trigger of each result it reports, states each as `docs/skill-part-loading-behavior.md` does, and says it re-verifies none of the record's quoted docs.
    - A reader checks, not a test over the text, that the same line covers `:41`'s "names only invoked skills" clause, and that the line and `gated-skill-parts.md` each carry M6's size scope and name a smaller file's re-attach as unmeasured.
    - The gates' part cases. The dispatch shows each deny failing once with the clause it tests removed, and reports that:
      - with only a part staged and no marker, an edit and a deletion each deny with the skill-review gate's missing-review reason, not the structural validator's;
      - a marker that `marker.sh write skill-review` writes for a part-only diff allows the commit. A later staged edit to that part denies, alone and beside an unchanged reviewed `SKILL.md`;
      - with only a part staged, a failure of the one listing that covers `ROUTING.md` and parts denies with the listing-failure reason. The case picks the call to fail by the parts pathspec together with `ROUTING.md`, and its removal run takes the parts pathspec out of that listing;
      - mid-merge, a staged part that still holds conflict-marker lines and equals the base's blob denies;
      - `marker.sh write skill-review` refuses while a part's change is unstaged and no gated change is staged, as it does for `ROUTING.md`;
      - `check-skill-length.sh` denies a part that grows to 19,001 characters and allows one that grows to 19,000.
    - The fixes deferred from PR #1808 (row 185). The session checks the dispatch's return against the list item by item. Two of them are shown to fail:
      - the string-`limit` case in `test_skill_parts.py`, once, with the recorder's type check removed;
      - `marker_sh_array`, in a kept control that names an array `marker.sh` does not declare.
13. After phase 1 merges, in one new interactive Claude Code session, because a headless run would leave rows 165 and 174's interactive cases unexercised:
    - an ordinary Bash call, a Read of any file, `marker.sh check code-review` and a `/compact` all run with no hook error;
    - a whole Read of a throwaway file whose path ends `skills/<name>/parts/PROBE.md`, under a temp directory, creates a credit file under `<config dir>/.skill-part-reads.d/<session>/main/`. The file holds about 10,000 characters of ordinary prose, a size phase 0 did not measure (row 176);
    - a whole Read of a second such file, ending `parts/PROBE_LARGE.md` and holding about 19,000 characters of prose, a full part's size, credits the same way. Both files are written just before their Reads, because the vendor returns the files modified most recently (row 169);
    - a Read with `offset` and `limit` of a third such file, ending `parts/RANGED.md`, creates no credit file;
    - a dispatched subagent's whole Read of a fourth, ending `parts/SUBPROBE.md`, creates a credit file under that subagent's own context directory and none under `main/`;
    - after `/compact`, main's credit files are gone and the subagent's stays;
    - after that `/compact`, a whole re-Read of `PROBE.md` and of `PROBE_LARGE.md` returns each file's text, not an unchanged-file stub (row 165):
      - for each file, stub or not, the session records from the transcript's attachment records whether the compaction returned it with its text, by path alone or not at all;
      - a re-Read counts as evidence on row 176's open case only for a file that came back with its text. If neither did, the case stays unmeasured, which is a result and not a failure;
      - any stub goes to the engineer before phase 2 starts, with its text and that record, for the decision M3 states;
    - after `/clear`, a whole Read of `PROBE.md` creates its credit under a different session directory (row 174).

    A failure here blocks phase 2's start until it is fixed.

Phase 2:
14. Before phase 2's first commit, the installed `skill-management` reads 6.1.0 (M10).
15. `LC_ALL=C tr -d '\200-\277' < <file> | wc -c` prints at most 19,000 for `SKILL.md` and for each part. The design record's context-cost figures come from this run, and its before figure from the same count over `git show <base>:claude-skills/skills/code-review/SKILL.md`, with `<base>` as Verification 16 resolves it.
    - `LC_ALL=C awk 'length($0) > 3700' <file>` prints nothing for each, so no shipped line, counted in bytes, is longer than phase 0's 3,700-character test line. A longer line goes to the engineer before the commit.
16. Prose preserved, driven by the seams table, with `<base>` the merge-base SHA resolved in one Bash call. The commit message's list gives each rewritten line as an (old line, new line) pair, and each pure insertion as (none, new line).
    - For each seams row and each base range it holds, take `git show <base>:claude-skills/skills/code-review/SKILL.md | sed -n '<a>,<b>p'`, apply the list's pairs to it, and check it appears in the named part as one contiguous block, the part's ranges in base order.
    - With `LC_ALL=C` set for `sort` and `comm`, and blank lines stripped on both sides, compare the sorted base file with the sorted spine and parts, both without `-u`:
      - `comm -23` prints only old lines on the list;
      - `comm -13` prints only the list's new lines, the parts section's prose, the round-order index and the new headings.
    - `ls claude-skills/skills/code-review/parts/` lists exactly the seams table's eight files.
17. `skill-review`'s behavioral-equivalence audit (item 11) covers `SKILL.md` and all eight parts. Its evidence is a byte-exact reassembly: the spine's kept ranges and the parts' ranges placed at their base line numbers, each named rewrite reverted, compared with `cmp` against the base file. Item 12's enumeration runs over the `comm -13` output from Verification 16, and hits on byte-identical moved lines are batched as one note for the PR reviewer.
18. Before merge, `test_skill_part_round_trip.py`'s real-tree case runs the gate and recorder over the branch's real spine and parts:
    - in a temp config dir whose `skills` directory is a symlink, as the stow layout gives;
    - parametrized over M4's call-site table, including a routed round whose parent logs an answer append after a `HALT:`;
    - asserting each deny names first the spine path spelled literally from the temp config dir, which opens to the branch's spine, and then exactly `helpers.py`'s eight literal part names, not a set read from the shipped directory;
    - feeding the recorder each real part's own content in each host's response shape from the fixture module, so every shipped part is shown to credit.
19. The manifest test asserts:
    - `code-review/parts/` holds exactly `helpers.py`'s eight literal part names;
    - `_all_skill_runtime_paths()` and `_all_skill_runtime_files()` each return the eight parts;
    - the round-order index keeps the order the seams section states: the ledger-append entry before the fix-dispatch and findings-persistence entries, and the CONSULT-row entry before the spawn-retry entry;
    - the gate, run against the real tree, denies a bare `marker.sh write code-review`.
20. A repo-wide `git grep` for every moved heading, every moved anchor name and `code-review/SKILL.md`, outside `.claude/plans/`, `docs/design-decisions/` and `CHANGELOG.md`. Each hit is re-pointed, cites a kept section, or is listed in the PR body.
21. After merge, the plugin refresh, and README § "Updating after git pull", in an interactive Claude Code session started after both phases: `ls ~/.claude/skills/code-review/parts/` lists the eight parts (row 33). Then, with a small staged change, run `/code-review` and confirm:
    - an append made before the parts are read is denied, naming first `~/.claude/skills/code-review/SKILL.md`, which reads, then every missing part;
    - whole-file Reads let it pass;
    - after `/compact`, the next gated call is denied again, and a whole re-Read of each part returns its text, not a stub. The session records what the compaction returned for each part, as Verification 13 does, and the same rule says which re-Reads count for row 176's open case. A stub here goes to the engineer as Verification 13's does (row 165);
    - in a new session, a Step 0.1 short-circuit's append is denied until every part is read;
    - with `review_orchestrator_routing` on, one routed round passes.

    A small staged change raises no `HALT:`, so the parent's answer append after one is not exercised live, and Verification 18 is its only coverage.

    This check covers Claude Code only. No step of this plan checks either arm live in Cursor (M8).

## Out of scope

- The other six over-cap skills: `plan-review`, `review-pr`, `ready-for-review`, `plan-it`, `handoff` and `review-loop-cost-audit`. Each gets its own plan after this pattern proves itself on `code-review` (row 1).
- Moving `plan-review/ROUTING.md`'s hard-coded gate into this one. That belongs to `plan-review`'s own plan (row 132).
- Gated-action kinds beyond marker writes and ledger appends, such as Agent spawns or plan-file writes. `plan-it`, `handoff` and `review-loop-cost-audit` have neither action, so their plans add the kind each needs.
- Parts for plugin skills under `plugins/*/skills/` and for project-layer skills. No consumer needs them yet.
- Shortening or rewording `code-review`'s prose beyond what a file boundary breaks and the two added sentences (row 4).
- Forcing the agent to apply what it read. No hook can observe that; review rounds and `skill-review` cover it.
- A kill switch and a `docs/hooks.md` deadlock-recovery entry for the gate (row 37). The design record's Liveness section holds the recovery text (M5).
- Evicting credit directories. Growth is bounded by one empty file per part per context, and the design record records it as accepted (M3).
- Measuring whether a part-sized deny reason arrives whole (row 120). What a Skill call returns is already measured (row 136).
- Measuring whether a skill typed with `/` outlives its message under Cursor (row 148). If the docs' statement holds, the whole `code-review` skill leaves a Cursor context after that message today too, so this plan neither causes it nor depends on it. The deny's spine line reaches such a session only at a gated action that finds a part uncredited, because under Cursor credit survives a compaction (M4's known gaps).
- Measuring what a compaction keeps of a large skill. Phase 0 leaves it out (row 160), and re-running `evals/measure_skill_reinjection.py` to tell a vendor change from a method difference in G2's disagreement is a paid run the engineer has not set. No mechanism here depends on a cut figure (G2).
- A same-conversation filter on the Cursor step's `preCompact` capture, and a types-only record of one with no `conversation_id` (row 161). The identity-field scrub stays.
- Updating the repo's Cursor adapter docs and files for the product's rename to Grok Build, or for hook events its docs list that the adapter does not record. Neither bears on this plan's arms (row 138).
- Fixing the Cursor adapter's guard so an entry receives a payload the host delivers as a here-document (row 170). It affects every adapter entry, not this plan's two, and the engineer made it its own PR (row 173, M8). Before either of this plan's arms is called live under Cursor, that PR needs:
  - a test that runs a rendered entry's command text with a payload appended as a here-document, under `bash -c`, and shows the payload's bytes reach the shim;
  - a test for a payload line equal to the host's here-document delimiter, which that PR designs. The appended text holds the line raw, because JSON-escaped newlines leave no such line and the test could not fail. A control shows that the test's observer sees a marker command when one runs. Whether a host's payload can contain such a line is not established (`docs/skill-part-loading-behavior.md` § "How the host delivers a hook's payload");
  - a live Cursor check that the `preToolUse` gate and the `postToolUse` recorder each receive their payloads, a subagent's Read included.
- Closing the Cursor ranged-Read gap, by a size comparison or through `beforeReadFile`. The engineer accepted the gap for this plan (row 172), and M8 says what each way still needs.
- Driving a main context on a 1,000,000-token window to its compaction for G. It would push run 1 past its $8 cap, so G's largest context is run 2's 200,000-token window, and M4's eviction line keeps naming larger contexts (row 104).
- Committing the probe kit, tests for it, or a `select-tests.py` or `evals/README.md` entry for it (row 112). The findings doc records the method, so a later re-measurement rebuilds the kit from it.
- Committing captured hook payloads or transcript records. Phase 1's fixtures copy their shapes with synthetic values (M9).
- A committed record of the probe runs' spend. Each launch's figures go to the engineer with the results, and the findings doc carries none.
- A projected-dollar figure in the `--dry-run` printout. Lists are sized from a measured rise, so the printed token projection is measured, and each launch's `--max-budget-usd` bounds spend whatever a projection says (M9).
- A probe of whether the harness enforces a hook's `timeout`, beyond F's 11-second check. Its result would change no choice, because no other bound exists to fall back to (row 92).
- A pinned content hash per part to catch a later silent deletion. A later edit to a part passes through `skill-review`'s item 11 once phase 1b's pathspec covers parts, so the hash would duplicate that gate.
- Closing or re-scoping issue #1686. M6 retargets `docs/skills.md:177`'s clause naming it to the new design record. The issue was not read, so whether this plan supersedes it is the engineer's call when the PR is described.
