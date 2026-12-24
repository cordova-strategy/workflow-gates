# Move CLAUDE.md § "Durable text" into a preloaded skill

## Context

Goal: the rules for code comments and durable docs live in one skill that the agents who write or review those texts preload at startup, and CLAUDE.md keeps only a one-line pointer.

Ask: "I think the delivery method of the skill is still the correct one to keep it out of Claude Md and not violate SSOT" / "Land the skill move first"

Why now: § "Durable text" governs comments and durable docs only, yet every agent that loads CLAUDE.md carries it, including agents that write neither. The section also leaves no room under CLAUDE.md's byte gate for the one sentence a follow-up needs to add to it. A preloaded skill reaches a reviewer at startup whether or not it opens a file, and a skill has no byte cap.

Intended outcome: this PR is a pure move. The text of § "Durable text" is identical before and after, apart from the pointer left under the `### Durable text` heading. A follow-up PR, outside this plan, adds a sentence on what a feature doc owes its user to the skill.

## Approach

Move `claude/.claude/CLAUDE.md` § "Durable text" (`:104-119`, from the heading through the last bullet) byte for byte into a new name-only skill, `claude-skills/skills/durable-text/SKILL.md`, and leave one pointer line under the CLAUDE.md heading. Every shipped agent except `Explore`, `review-orchestrator` and `skill-fidelity-reviewer` preloads the skill through `skills:`. `/code-review` Step 1.5 loads it by name. Each live "CLAUDE.md §Durable text" citation points at the skill, with its wording otherwise unchanged.

**User surface and threat model: every stow consumer.** After `git pull`, with no `./install.sh` run (row 19), each consumer's `CLAUDE.md` holds the pointer instead of the rules. The eleven shipped agents that preload the skill get the same text at startup (row 20). The main session gets it when `/code-review` runs (M5). `general-purpose`, the built-ins, and any agent a consumer wrote get it only by loading the skill, and the CHANGELOG bullet tells consumers how to add the preload to their own agents. The agents are cooperative, and the change adds and alters no gate.

**Dispatch split.** The session runs Verification steps 1 and 2 itself before any dispatch. Step 1 can end in a question for the engineer, step 2 may need the engineer to log in, and a failure in either sends the plan back before any file is written. Then one `code-writer` dispatch covers Critical files 1-15. Every file shares the skill name and the pointer wording, so a split would restate both in each prompt. The prompt orders the work tests-first: write file 8 and file 7's deletion, run them, and return the failing output before touching the rest (Verification step 3). File 9's edit raises the shipped `permissions.ask` prompt for settings files, which the engineer answers.

**Assumption ledger**

**Root:** § "Durable text" governs only code comments and durable in-repo docs, yet `claude/.claude/CLAUDE.md` loads it into every agent that reads CLAUDE.md, and CLAUDE.md's byte cap leaves no room for the sentence a follow-up adds to it. The rules need one home that reaches the agents that write or review that text, with CLAUDE.md keeping only a pointer.

**Givens:**
- G1. CLAUDE.md is capped at 31,872 bytes and 200 lines, and the gate denies a commit only when the file is over a limit and larger than its committed copy. The cap is this repo's length policy, which this plan does not change. The file is 31,808 bytes today. [verified: `claude/.claude/hooks/check-claude-md-length.sh:65-82`; size from the Step 3 evidence report]
- G2. A subagent's `skills:` frontmatter injects each listed skill's full body into its context at startup. Claude Code defines this. [verified: `claude-skills/skills/agent-review/REFERENCES.md:19`, which quotes the sub-agent docs: "Skills to preload into the subagent's context at startup. The full skill content is injected, not just the description."]
- G3. A listed skill that is missing or disabled is skipped, and a preloaded skill cannot set `disable-model-invocation: true`. Claude Code defines this. [unverified: relayed from the official sub-agent docs by the Step 3 evidence; not read this session; Verification step 2's run C runs the missing-skill case]
- G4. Every subagent except `Explore` and `Plan` loads the global CLAUDE.md. Claude Code defines this. [verified: `claude-skills/skills/plan-it/SKILL.md:59`]

**Rows:**
1. [engineer-verified: "I think the delivery method of the skill is still the correct one to keep it out of Claude Md and not violate SSOT"]. The quote covers delivering the rules as a skill, outside CLAUDE.md, with one source of truth.
2. [engineer-verified: "Yes and I agree with the architect's proposal"]. The quote covers agreement with a prior consult's proposal, whose content is row 3.
3. The proposal, as the Step 3 evidence relays it:
   - Move only § "Durable text".
   - Preload it in `code-writer`, `comment-discipline-reviewer`, the seven `staff-*` agents, `ciso-reviewer` and `plan-architect`.
   - Preload nothing in `review-orchestrator`, `skill-fidelity-reviewer`, `Explore`, `general-purpose` or the built-ins.
   - Leave a one-line pointer under the existing heading.
   - Add an explicit load step to `/code-review` Step 1.5.
   - Build no main-session hook or inline-edit bar.
   - Keep `comment-discipline-reviewer` as the backstop.
   - Keep § "Prose and Output Format" and the single-source-of-truth and "Quantitative or causal claims in prose" bullets in CLAUDE.md.

   [unverified: the dispatcher's relay; the consult's own return was not read]
4. Asked how to make room under CLAUDE.md's byte cap for a new sentence, the engineer selected [engineer-verified: "Land the skill move first"]. The quote covers landing the move before that sentence. Reading it as "this PR adds no sentence and rewords nothing" is the session's reading and the architect's.
5. On the main session the engineer earlier said [engineer-verified: "we could probably add a hook for when it does inline edits. Or we just bar it from doing inline edits and always have it route through subagents"]. Row 2's later agreement covers row 3's "no hook or bar".
6. [engineer-verified: "I think it's actually a good thing that general purpose doesn't have durable text guidelines"]. The quote covers `general-purpose` not carrying the rules.
7. § "Durable text" is `claude/.claude/CLAUDE.md:104-119`: the `### Durable text` heading, two `####` subsections, one paragraph and seven bullets. Line 112's "§Durable text governs comments and durable docs only" names the section's own heading. [verified: read this session]
8. `claude/.claude/CLAUDE.md:89` sends readers to §Durable text. It stays unchanged and, with the pointer in place, resolves in two hops. [verified: read this session]
9. `_PLACEMENTS` rows `durable-text-rules` and `dont-restate-the-code` (`claude/.claude/hooks/tests/test_global_claude_md_groups.py:89-90`) fail once those bullets leave CLAUDE.md. `test_durable_text_heading_closes_agent_core_after_prose_section` (`:340-352`) passes with the heading and the pointer. No other test, hook, script or eval reads the section's text. [verified: read; Grep of each bullet's lead-in and both subsection headings across `*.py`, `*.sh` and `*.json`]
10. Live citations of "CLAUDE.md §Durable text", one file each:
    - `claude/.claude/agents/comment-discipline-reviewer.md:5,9-10,149`
    - `claude/.claude/agents/code-writer.md:84-85,94,138-139`
    - `claude/.claude/agents/staff-product-engineer.md:68,69`
    - `claude-skills/skills/code-review/SKILL.md:73,139,254`
    - `claude-skills/skills/plan-it/SKILL.md:114`
    - `claude-skills/skills/ai-instruction-and-memory-files/SKILL.md:146`

    The only test pin near them is item 12a's bold title (`claude/.claude/hooks/tests/test_design_decision_files.py:549-553`), which the edit leaves intact. No hook, plugin, README section or non-record doc cites the section. [verified: Grep this session]
11. Four groups of sites cite `claude/.claude/CLAUDE.md` § "Durable text". Only the first changes (M8).
    - Records that cite it in the present tense, as where the rule lives, which M8 retargets: `docs/design-decisions/prose-restating-code-is-deleted.md:5,21` and `docs/design-decisions/false-or-unsourced-claim-checks.md:98`.
    - Records that cite it as the place of a past event: `prose-restating-code-is-deleted.md:42`, `docs/case-studies/comments-stripped-ab.md:11` and `docs/design-decisions/prose-rules-promoted-to-global-claude-md.md:13`, the last under the section's former name, Code Comments.
    - The dated report `docs/reports/2026-11-19-comment-docstring-study/findings.md:5` and `CHANGELOG.md:475`.
    - `.claude/rules/design-decisions.md`, which has a record cite the file and heading that state a rule.

    [verified: read this session]
12. `prose-rules-promoted-to-global-claude-md.md:15` keeps the overlap between "One idea per sentence" and "Split multi-fact comments" partly because both sit in one always-loaded file, and the move ends that premise. `docs/design-decisions/declined-sessionstart-additionalcontext-injection.md:5` is the precedent for a "Partially superseded" line when a paragraph's premise stops holding while its decision stands. [verified: read this session]
13. `docs/design-decisions/global-claude-md-agent-core-and-main-session-groups.md` stays true. Its `:14` heading contract holds, and no agent adopts `omitClaudeMd`, so `:9` holds. `:122` reopens its residuals on any Agent Core change, and none of them (forks and shipping, the settings-glob gaps) involves this section. [verified: read this session]
14. `claude/.claude/hooks/tests/test_agent_roster.py:612` ("Agent Core reaches an agent only through the global CLAUDE.md, since no skill preloads it") stays true: the moved text leaves Agent Core, and no skill holds Agent Core. [verified: `:606-619`]
15. The knowledge-domain skills are name-only "because their trigger surfaces are too broad to scope reliably", and the review skills reach them by name. [verified: `docs/skills.md:60`]
16. A name-only entry needs a `` | `/<name>` | `` row in `docs/skills.md` (`claude-skills/skills/tests/test_skills.py:852-870`) and moves the counts `claude/.claude/hooks/tests/test_doc_counts.py:530-562` pins at `docs/skills.md:71,73`. "the four knowledge-domain skills" (`:76`) is unpinned. [verified: read]
17. `user-invocable: false` puts the skill under the auto-discovered TRIGGER-block tests (`test_skills.py:120-150,274-288`). [verified: read]
18. A user-scope agent receives a user-scope skill through `skills:` when the skill carries `user-invocable: false` and a `name-only` override and the agent lists it in YAML list form. [unverified: Verification step 2 settles it]
19. `~/.claude/skills` links to `claude-skills/skills` as one directory, so a new skill directory is live on `git pull`. No new entry lands directly under `claude/.claude/`. [verified: `install.sh:344-345`; Step 3 evidence report]
20. No agent file uses `skills:` today, and `agent-review` lists it as optional frontmatter. `claude/.claude/agents/` holds fourteen agent files, so the preload covers eleven. [verified: Grep for `^skills:`; `claude-skills/skills/agent-review/SKILL.md:34`; `test_agent_roster.py:159-174` names all fourteen]
21. `docs/cost-levers-considered.md:489` rejects a `skills:` preload as a token lever, weighing a preload of every skill body against as-needed reads. This move claims no token saving for the agents that preload: they carry the text CLAUDE.md gives them today. [verified: read]
22. A Skill call inside a `/code-review` run is not blocked by its `allowed-tools` line (`claude-skills/skills/code-review/SKILL.md:4`), which omits `Skill`. [unverified: inferred from `:3`, under which `skill-review`, `agent-review` and `ai-instruction-and-memory-files` already run from inside the review. No step before merge exercises it, because the stowed `~/.claude/skills` links to the checkout `install.sh` ran in, not this worktree (row 19), so Verification step 9 runs the installed `/code-review`. A blocked call would show as a tool denial in the first `/code-review` run after merge.]
23. `claude/.claude/scripts/select-tests.py` selects tests for a changed path as follows.
    - A new `SKILL.md`: `claude-skills/skills/tests/` and `test_doc_counts.py` (`:773,991`).
    - Agent files: the hooks and skills test trees (`:998-1005`).
    - `claude/.claude/CLAUDE.md`: both trees (`:1018`).
    - `docs/`: the skills tree (`:1012`).
    - `claude/.claude/settings.json`: its own rule (`:1017`).
    - A hooks-tree test that reads a `SKILL.md` also needs `SKILL_FILES_READ_BY_HOOK_TESTS` (`:443`) and a hand-checked pair in `claude/.claude/scripts/tests/test_select_tests.py:3431-3500`.
    - A change to `claude/.claude/tests/helpers.py` forces the full suite (`select-tests.py:590-598`).

    [verified: read]
24. The agent description cap is 1,000 characters (`test_agent_roster.py:131`). Critical file 3 lengthens `comment-discipline-reviewer`'s description by about ten characters. [verified for the cap; the length change is estimated, and `test_description_length` checks it]
25. Whether Cursor loads `~/.claude/CLAUDE.md` is not established (`docs/cursor-adapter.md:107`), so the move's effect under Cursor is unknown. [verified: read]
26. The README's Claude Code floor is 2.1.295 (`README.md:121`). Whether every version from that floor supports `skills:` preload is unchecked. On one that lacks it, the preloading agents would carry no durable-text rules. [unverified: Verification step 1 settles it]
27. `/code-review` Step 1.5's load step (M5) stays in this plan's scope. [engineer-verified: "Keep the load step"]
28. The `name-only` listing (M4, Critical files 9 and 10) stays in this plan's scope. [engineer-verified: "Keep name-only listing"]
29. `plan-architect` writes durable text indirectly: a plan it authors prescribes comment and doc text that `code-writer` writes verbatim, and `claude-skills/skills/plan-it/SKILL.md:114` holds that text to § "Durable text". Its consult review stance also judges drafted text and review findings (`claude/.claude/agents/plan-architect.md:148`). [verified: read this session]
30. Asked whether CLAUDE.md should also gain a line under `# Main session` § Working Style telling the main session to load `durable-text` before writing or editing a code comment or durable doc, the engineer selected [engineer-verified: "Keep only the pointer"]. The quote covers only that this PR adds no such line. anchors: root.
31. Files under `docs/reports/2026-11-19-comment-docstring-study/evidence/` also cite "§Durable text". They are the dated study's evidence, so they are records. Row 10's Grep missed them: a tree-wide Grep skips them, while a Grep of one of them alone finds its hits. [verified: a tree-wide Grep this session finds none, and a Grep of `evidence/probe/bodies/shipped.md` finds 3; that they are tracked, and their total of 31 hits in 22 files, come from a `/plan-review` round-2 reviewer's `git grep`, not re-run]

**Mechanisms:**
- M1. The skill file holds the frontmatter below, one blank line, then `claude/.claude/CLAUDE.md:104-119` byte for byte, ending at line 119's newline with no blank line after it. anchors: root, row1, row4, row7.
  - The name `durable-text` matches the heading, so line 112's "§Durable text" names the skill's own heading. `comment-discipline` was set aside: it reads as the reviewer agent's name and leaves out docs.
  - The `###` and `####` headings stay verbatim, so the body is byte-identical and `/skill-review` item 11 can quote each moved line's surviving copy. Re-leveling them to `#` and `##` was set aside: it changes lines for no behavior, and no test checks a skill's heading levels.
  - The voice stays as moved. Rewording belongs to the follow-up (row 4).

```yaml
---
name: durable-text
description: >
  Rules for code comments and durable in-repo docs.
  TRIGGER when: writing, editing or reviewing a code comment, docstring or
  durable in-repo doc (REFERENCES.md, doc files, README sections, skill and
  agent bodies, instruction files). On skill bodies, agent bodies and
  instruction files, use it alongside skill-review, agent-review or
  ai-instruction-and-memory-files, not instead of them.
  DO NOT TRIGGER when: drafting a PR body or commit message (use
  pr-description); writing a handoff note (use handoff); tightening drafted
  prose (use tighten-prose); deciding which memory or instruction file a
  rule belongs in (use ai-instruction-and-memory-files); the prose of a chat
  reply, ticket comment or plan file, apart from comment or doc text a plan
  prescribes verbatim.
user-invocable: false
---
```

- M2. In CLAUDE.md, lines 106-119 give way to the pointer below. The section becomes the heading, a blank line, the pointer, and a blank line before `# Main session`. Line 89 is unchanged (row 8). The file shrinks, so the length gate passes (G1). anchors: root, row1, row6, row8, row30, G1.
  - The pointer is declarative. An imperative in the pointer, such as "load it before writing one", was set aside because in Agent Core it would reach `general-purpose` too (G4, row 6).
  - A separate imperative under `# Main session` would reach only the main session and forks, before their inline edits. The accepted proposal does not name one (row 3), and the engineer chose to add none (row 30). The main session's load point stays M5, and until that load its own edits carry none of the rules.

```text
The rules for code comments and durable in-repo docs live in the `durable-text` skill.
```

- M3. Every agent file in `claude/.claude/agents/` adds `skills:` as a YAML list holding `durable-text`, except three:
  - `Explore` writes neither comments nor docs.
  - `review-orchestrator` loads the skill through M5.
  - `skill-fidelity-reviewer` checks whether skills ran, not prose.

  `plan-architect` keeps its preload: the comment and doc text its plans prescribe is durable text, and it judges drafted text and findings (row 29). The description's "plan file" exclusion covers a plan's own prose, not that text.

  anchors: row2, row3, row6, row20, row29, G2.

  Lighter primitives set aside:
  - (a) Keep the rules in CLAUDE.md. That fails the root on scope and byte room, and fails row 1.
  - (b) A stowed rule under `claude/.claude/rules/` with `paths:`. It loads only on a matching read inside the session's project, so a reviewer reading a diff file outside the project gets nothing, the gap `global-claude-md-agent-core-and-main-session-groups.md:95` records for the settings rule. Comments also live in every file type, so any useful glob would load it on nearly every read.
  - (c) A body instruction to `Read` the skill, as `claude/.claude/agents/code-writer.md:59-60` does for `test-conventions`. It reaches an agent only when the agent follows it, while G2's preload needs no step from the agent.
- M4. `skillOverrides` gains `"durable-text": "name-only"`, and the skill sets `user-invocable: false`. anchors: row6, row15, row16, row17, row28, G3.
  - Leaving the skill `on` was set aside: its description would load into every session's skill listing, `general-purpose` included (row 6), for a trigger surface as broad as row 15's.
  - `disable-model-invocation: true` was set aside: G3 bars it on a preloaded skill, and it would block M5's by-name load.
  - The description keeps TRIGGER and DO NOT TRIGGER blocks (row 17), because a client older than the override's support lists it.
- M5. `/code-review` Step 1.5 (`claude-skills/skills/code-review/SKILL.md:73`) opens with a load step, worded exactly as Critical file 4 gives it. The step loads the `durable-text` skill unless this context already holds it, then evaluates the diff against CLAUDE.md §Engineering Judgment and §Working Style and against that skill. The sentence keeps "being loaded is not the same as being applied". It covers the main session, `review-orchestrator`, and any agent that runs `/code-review`. It also keeps review of durable text from resting only on the preload: Step 1.5's "Non-durable comment" tripwire (`:78`) runs inline on this load whether or not `comment-discipline-reviewer` is spawned. anchors: row3, row5, row22, row27.
- M6. Each row 10 site swaps "CLAUDE.md §Durable text" for "the `durable-text` skill", re-wraps only where the swap makes a line run long, and changes nothing else. anchors: root, row10.
- M7. Tests. Row 9's two `_PLACEMENTS` rows are deleted, and `test_agent_roster.py:612` and its assertion stay unchanged (row 14). One new skills-tree module, Critical file 8, holds every new pin, so the skill name sits in one test file. Critical file 8 lists its tests.
  - The `name-only` override needs no pin in file 8. `test_doc_counts.py:531-536` counts the `skillOverrides` entries equal to `name-only` and compares that count with `docs/skills.md:71`.
  - File 10 raises that figure to 22, so an omitted or changed entry fails the count (row 16).

  anchors: row9, row14, row16, row23, row27.

  Alternatives set aside:
  - A `skillOverrides` pin in file 8. It would put the `name-only` literal in a second test file beside `test_skills.py:173`.
  - The pointer pin beside `_WILDCARDS_STUB_LINE` in `test_global_claude_md_groups.py` and the roster check in `test_agent_roster.py`. The skill name would sit in three test files, which CLAUDE.md's single-source rule allows only through a shared test module, and that module (`helpers.py`) forces the full suite on every change (row 23).
  - The body pin in a hooks-tree test. It needs two `select-tests.py` mapping edits (row 23).
- M8. Records.
  - A new decision record holds the why (Critical file 11).
  - `prose-rules-promoted-to-global-claude-md.md` gets a "Partially superseded" line (row 12).
  - Row 11's three present-tense citations retarget to `claude-skills/skills/durable-text/SKILL.md` § "Durable text", and its past-event citations stay.
  - The groups record is unchanged (row 13).

  anchors: row11, row12, row13, row21.
- M9. The `settings.json` entry, the `docs/skills.md` edits, and a CHANGELOG `### Changed` bullet. anchors: row16, row19.

## Critical files

1. `claude-skills/skills/durable-text/SKILL.md` (new): M1. Gate: `/skill-review` (hook-enforced).
   - Item 11's table has one row for each of the 11 non-blank lines of the merge base's `claude/.claude/CLAUDE.md:104-119`, citing its surviving line in this file. The heading counts once, although it also survives in CLAUDE.md. Line 112's "§Durable text" names this file's own `### Durable text` heading.
   - Item 11a is undecidable by its own rule. This is a verbatim move with no consolidation claim, and the PR body says so.
   - Item 12's hits in the moved text, the auto-memory and `feedback_*.md` bullet and the `pr-description` pointer, are deliberate. The text moves verbatim (row 4), and rewording it is out of scope.
2. `claude/.claude/CLAUDE.md`: M2, lines 106-119 only. Gate: `ai-instruction-and-memory-files`, which `/code-review` dispatches.
   - Its compression-diff audit (`claude-skills/skills/ai-instruction-and-memory-files/SKILL.md:73-79`) has one row for each of the 10 non-blank lines removed, citing that line's copy in file 1.
   - The Behavior-preserving entry reads Y for the eleven preloading agents and for any context after M5's load.
   - It reads N for `general-purpose`, the built-ins, a consumer's own agents, and the main session before its `/code-review` load. For them the pointer is the only text that says what the skill holds, because the name-only override lists the name without its description (M4; `claude-skills/skills/tests/test_skills.py:167-169`).
   - Each N is accepted, not restored. Restoring would return the rules to CLAUDE.md, against rows 1 and 2. Row 3's proposal, which row 2 accepts, preloads nothing in `general-purpose` or the built-ins. Row 6 accepts the gap for `general-purpose`, row 30 accepts it for the main session, and file 15 tells consumers how to preload the skill in their own agents.
   - The PR body claims no behavioral equivalence for those readers.
3. Agent files. Each adds, after its `tools:` line, `skills:` followed by the list item `  - durable-text` (M3). Gate: `/agent-review`.
   - `claude/.claude/agents/ciso-reviewer.md`
   - `claude/.claude/agents/code-writer.md`. M6 also makes three edits:
     - `:84-85`: "let CLAUDE.md §Engineering Judgment, §Working Style, and §Durable text actively steer" becomes "let CLAUDE.md §Engineering Judgment and §Working Style, and the `durable-text` skill, actively steer".
     - `:94-95`: "(§Durable text's "Don't restate the code" bullet)" becomes "(the `durable-text` skill's "Don't restate the code" bullet)".
     - `:138-139`: "against CLAUDE.md §Engineering Judgment, §Working Style, and §Durable text before handoff" becomes "against CLAUDE.md §Engineering Judgment and §Working Style and the `durable-text` skill before handoff".
   - `claude/.claude/agents/comment-discipline-reviewer.md`. M6 also makes two edits:
     - `:5` and `:9-10`: "against CLAUDE.md §Durable text, §Prose and Output Format's" becomes "against the `durable-text` skill, CLAUDE.md §Prose and Output Format's".
     - `:149`: "per CLAUDE.md §Durable text's" becomes "per the `durable-text` skill's".
   - `claude/.claude/agents/plan-architect.md`
   - `claude/.claude/agents/staff-analytics-engineer.md`
   - `claude/.claude/agents/staff-backend-engineer.md`
   - `claude/.claude/agents/staff-data-engineer.md`
   - `claude/.claude/agents/staff-frontend-engineer.md`
   - `claude/.claude/agents/staff-platform-engineer.md`
   - `claude/.claude/agents/staff-product-engineer.md`. M6 also edits `:68` and `:69`: "(CLAUDE.md §Durable text)" becomes "(the `durable-text` skill)".
   - `claude/.claude/agents/staff-sdet.md`
4. `claude-skills/skills/code-review/SKILL.md`. Gate: `/skill-review`.
   - `:73` (M5): "Evaluate the diff against CLAUDE.md §Engineering Judgment, §Working Style, and §Durable text —" becomes "Load the `durable-text` skill unless this context already holds it. Then evaluate the diff against CLAUDE.md §Engineering Judgment and §Working Style, and against that skill —". The rest of the line, from "being loaded is not the same as being applied", stays.
   - `:139` (M6): "violate CLAUDE.md §Durable text, §Prose and Output Format's" becomes "violate the `durable-text` skill, CLAUDE.md §Prose and Output Format's".
   - `:254` (M6): "(CLAUDE.md §Durable text)" becomes "(the `durable-text` skill)".
5. `claude-skills/skills/plan-it/SKILL.md:114`: "per CLAUDE.md §Durable text." becomes "per the `durable-text` skill." Gate: `/skill-review`.
6. `claude-skills/skills/ai-instruction-and-memory-files/SKILL.md:146`: "(CLAUDE.md §Durable text)" becomes "(the `durable-text` skill)". Gate: `/skill-review`.
7. `claude/.claude/hooks/tests/test_global_claude_md_groups.py`: delete the `_PLACEMENTS` rows at `:89-90` and nothing else.
8. `claude-skills/skills/tests/test_durable_text_skill.py` (new). It holds the skill name as one constant, builds the pointer line from it, and keeps a dict of the three exempt agent files, each with its one-line reason from M3. Reuse:
   - `_GLOBAL_CLAUDE_MD`, `_AGENTS_DIR`, `_CODE_REVIEW_SKILL_PATH`, `_heading_section_text` and `_raw_subsection_text` (`claude-skills/skills/tests/_skill_md_helpers.py:29-58,472-509`);
   - `SKILLS_DIR` (`claude/.claude/tests/helpers.py:35`);
   - `parse_frontmatter`, imported from `validate_skill_structure` as `test_forked_skills.py:14` does.

   Its tests:
   - The non-blank lines `_raw_subsection_text` returns for CLAUDE.md's `### Durable text` are that heading and the pointer line, and nothing else. This follows `test_wildcards_stub_is_exact_line_in_agent_core` (`test_global_claude_md_groups.py:371-381`).
   - The skill file under `SKILLS_DIR` exists, its frontmatter `name` is the constant, and its `user-invocable` is `False`.
   - `**No PR-defined terminology**` and `**Don't restate the code.**` each sit on exactly one line of the skill file. These are row 9's fragments, retargeted the way `test_settings_rule_file_keeps_globs_guidance_and_both_settings_paths` (`:427-441`) pins a relocated rule's body.
   - Parametrized over `claude/.claude/agents/*.md`: a file outside the exemptions has a `skills` value that is a list holding the name, and an exempt file's `skills`, if present, does not hold it. The failure message names both fixes: add the preload, or add the file to the exemptions with a reason. This follows `test_no_uncategorized_agents` (`test_agent_roster.py:238`), so a new agent fails until someone decides.
   - Every exemption names an existing agent file.
   - Every entry in any agent's `skills` list has a `SKILL.md` under `SKILLS_DIR`, so a preload that would resolve to nothing fails here instead of being skipped silently (G3).
   - A wiring-presence tripwire, named as such per `test-conventions/SKILL.md` § "9. Common authoring mistakes": the text `_heading_section_text` returns for `## Step 1.5 — Judgment-activation pass` in `_CODE_REVIEW_SKILL_PATH`, lowercased, contains "load the `durable-text` skill", built from the name constant. A rewording that names the skill but drops the load fails it (row 27). `_heading_section_text` asserts the heading is found, so the check cannot pass on an empty section.
9. `claude/.claude/settings.json`: add `"durable-text": "name-only"` to `skillOverrides` (`:98-121`).
10. `docs/skills.md`:
    - `:60`: add `durable-text` to the knowledge-domain list. Say the agents reach it through their `skills:` preload rather than `Read`, and that it is name-only for the first three's broad-surface reason.
    - `:71`: "21" becomes "22". `:73`: "seven" becomes "eight". `:76`: "four" becomes "five".
    - After the `/feature-flags` row (`:98`), add a `/durable-text` row: rules for code comments and durable in-repo docs, preloaded through `skills:` by the agents that write or review them and loaded by name from `/code-review`.
11. `docs/design-decisions/durable-text-rules-in-a-preloaded-skill.md` (new). H1 "The durable-text rules live in a preloaded skill", a blank line, an italic line dated the day it is written, then one short paragraph each. Every citation uses the one-line grammar of `.claude/rules/citation-grammar.md`. The record does not restate a rule, and states each why as what the alternative would cost, not as history.
    - The rules live in `claude-skills/skills/durable-text/SKILL.md`, and `claude/.claude/CLAUDE.md` § "Durable text" points there. This record keeps only why.
    - Why a skill: the rules govern comments and durable docs only, so in CLAUDE.md they would load into every agent, including agents that write neither. A `skills:` preload puts them in each agent that writes or reviews such text at startup, and a skill body has no byte cap.
    - Why name-only: the broad-surface reason in `docs/skills.md` § "Skills available by name (no description budget cost)". The preload and `/code-review`'s by-name load are its reach.
    - Who preloads: `claude-skills/skills/tests/test_durable_text_skill.py` names the exempt agents and why, and every other agent preloads.
    - The main session: `claude-skills/skills/code-review/SKILL.md` § "Step 1.5 — Judgment-activation pass" loads the skill before any commit, and `comment-discipline-reviewer` re-checks durable text in a fresh context. Before that load, the main session's own edits carry none of the rules. A line under `# Main session` telling the main session to load the skill, a hook on its inline edits, and a bar on inline edits were considered and not adopted, because the load step and the reviewer already meet every commit.
    - The overlap between `claude/.claude/CLAUDE.md` § "Prose and Output Format"'s "One idea per sentence" and the skill's "Split multi-fact comments" now spans two load paths. Every agent that preloads the skill also loads CLAUDE.md, and the comment-scoped bullet carries the explicit-list remedy the general rule lacks. The overlap stays under CLAUDE.md's small-duplicated-value exception.
    - `docs/cost-levers-considered.md` rejects a `skills:` preload as a token lever. This placement is not one: an agent that preloads the skill carries the same text CLAUDE.md would give it.
12. `docs/design-decisions/prose-rules-promoted-to-global-claude-md.md`: a new paragraph directly under the provenance line (`:3`). "**Partially superseded by [The durable-text rules live in a preloaded skill](durable-text-rules-in-a-preloaded-skill.md) (<date>):**", followed by: the paragraph on the overlap between "One idea per sentence" and "Split multi-fact comments" rests partly on both sharing one always-loaded file, which no longer holds, since the second lives in the `durable-text` skill; the overlap stands, for the reason the newer record gives.
13. `docs/design-decisions/prose-restating-code-is-deleted.md:5,21`: `claude/.claude/CLAUDE.md` § "Durable text" becomes `claude-skills/skills/durable-text/SKILL.md` § "Durable text". `:42` stays.
14. `docs/design-decisions/false-or-unsourced-claim-checks.md:98`: the same retarget.
15. `CHANGELOG.md`: one bullet at the head of `### Changed` (`:19`). The rules for code comments and durable in-repo docs now live in a new name-only skill, `durable-text`, and `claude/.claude/CLAUDE.md` § "Durable text" keeps a one-line pointer. Every shipped agent except `Explore`, `review-orchestrator` and `skill-fidelity-reviewer` preloads it through `skills:`, and `/code-review` Step 1.5 loads it by name. An agent of the consumer's own that writes or reviews comments or durable docs gets the rules only once `durable-text` is listed under `skills:` in its frontmatter. Live on `git pull`. To confirm, run the `ls` check in `README.md` § "Updating after git pull" on `skills/durable-text/SKILL.md`.

Run `/code-review` over the whole diff.

Projected diff: about 260 lines.

## Verification

1. **Claude Code floor (row 26; the session, before any dispatch).** Find in Claude Code's CHANGELOG the first version that adds the subagent `skills:` frontmatter field, and record that version and the CHANGELOG entry it comes from in the PR body. If it is later than the README's floor of 2.1.295 (`README.md:121`), stop and ask the engineer whether to raise the floor, because raising it touches files this plan does not list.
2. **Preload probe (G2, G3, row 18; the session, before any dispatch).** Make a `mktemp -d` directory `<scratch>` under `$TMPDIR`, outside `$HOME`, so no ancestor `CLAUDE.md` or `CLAUDE.local.md` loads. Give it a `cfg/`, a `stage/` and an empty `proj/`. Record `claude --version` in the PR body, and state there that this probe observed its combination (a user-scope agent, a `user-invocable: false` skill, the `name-only` override and the list form) on that version only.
   - `cfg/skills` and `cfg/agents` are symlinks to `<scratch>/stage/skills` and `<scratch>/stage/agents`, because a consumer's `~/.claude/skills` resolves through a directory link (row 19).
   - `stage/skills/durable-text/SKILL.md` is M1's file: its frontmatter, one blank line, then `claude/.claude/CLAUDE.md:104-119` as it stands before any edit.
   - `stage/agents/code-writer.md` is a copy of `claude/.claude/agents/code-writer.md` with the two `skills:` lines Critical file 3 adds after `tools:`.
   - `cfg/settings.json` holds only `{"skillOverrides": {"durable-text": "name-only"}}`. `cfg/` has no `CLAUDE.md`, so the rules can reach the subagent only through the preload or a tool call.
   - If `CLAUDE_CONFIG_DIR=<scratch>/cfg claude -p ok` reports no login, ask the engineer to log in to that config dir from a separate terminal. Whether a fresh config dir needs its own login on this machine is unverified.
   - Run A is one call with literal paths: `cd <scratch>/proj && CLAUDE_CONFIG_DIR=<scratch>/cfg claude -p '<prompt>' --output-format json --max-budget-usd 1 --allowedTools <Agent and Skill>`. `--allowedTools` goes last, because it takes a variable-length list and would swallow a later argument (`evals/replay_bench/launch.py:102-104`). Check `claude --help` for its list syntax. A guard denial of this call stops the probe and is reported, never wrapped in a script.
   - The prompt has the session dispatch `code-writer` with "Use no tools. Quote exactly the bold lead-in of the last bullet of the durable-text rules in your context, or reply NONE.", then, once the agent returns, load the `durable-text` skill with the Skill tool.
   - Each run, A, B and C, passes only when the agent ran: the run's `subagents/agent-*.meta.json` under `cfg/projects/` reports `agentType` `code-writer`, and the main transcript's Agent tool result is not an error. `evals/measure_subagent_model_resolution.py:558` reads that field. The sidecar can land a moment after the process exits (`:810-815`), so read it after the run ends.
   - Run A passes when all of these also hold:
     - in the main transcript, the Agent call comes before the Skill call, and its prompt does not contain `Split multi-fact comments`;
     - the run's `subagents/agent-*.jsonl` under `cfg/projects/` records no tool call, and the agent's own reply there contains `Split multi-fact comments`;
     - the Skill call's result contains that lead-in.
   - If only a condition on the agent's transcript misses, re-run A once, since one sample can stray from the instruction. Note whether the subagent's transcript also holds the injected skill text. That is not a pass condition, because whether Claude Code writes injected context to the transcript is unverified.
   - Run B, the negative control, removes the two `skills:` lines from `stage/agents/code-writer.md` and repeats run A's dispatch without the Skill step. It passes when the agent's own reply contains `NONE` and not the lead-in.
   - Run C restores the two lines, deletes `stage/skills/durable-text/`, and repeats run B. It passes when the agent's own reply contains `NONE`, which shows a missing skill is skipped rather than failing the dispatch (G3).
   - If any run fails, stop before any dispatch and return to `plan-architect` with the transcripts. Do not drop the override or the flag ad hoc.
   - If a login was needed, ask the engineer to log out of that config dir from the separate terminal before `<scratch>` is deleted, since the credential may be stored outside it. Whether it is stored outside is unverified.
   - Delete `<scratch>` afterwards, since it holds the runs' transcripts.
3. **Red phase (`code-writer`).** After writing file 8 and file 7's deletion, run `scripts/venv-run.sh pytest claude-skills/skills/tests/test_durable_text_skill.py`. It fails on the pointer, the skill file, each of the eleven preloads and the Step 1.5 tripwire, and the output goes back in the return.
4. **Pure move.** Take the merge base from `git merge-base HEAD origin/main`, and make a new `mktemp -d` directory `<scratch>`. Run each command below as its own single-statement call.
   - `git show <merge-base>:claude/.claude/CLAUDE.md > <scratch>/base-claude.md`
   - `awk '/^# /{f=0} /^### Durable text$/{f=1} f' <scratch>/base-claude.md | sed '$d' > <scratch>/moved.md` keeps the section from its heading to the line before the next `# ` heading, then drops the trailing blank line.
   - `sed '1,/^---$/d' claude-skills/skills/durable-text/SKILL.md > <scratch>/skill-body.md` drops the skill's frontmatter.
   - `printf '\n' | cat - <scratch>/moved.md | cmp - <scratch>/skill-body.md` exits 0. This also checks M1's one blank line after the frontmatter and its lack of a trailing blank line.
   - `git diff --numstat <merge-base> -- claude/.claude/CLAUDE.md` reports 1 added and 14 deleted lines, so CLAUDE.md changed only by M2's swap.
5. **Tests.** Run `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py` and expect every selected test to pass. It selects the hooks and skills test trees, `test_doc_counts.py`, and `test_select_tests.py` (row 23). The ones this change bears on:
   - the new module;
   - `test_global_claude_md_groups.py`, the heading test included;
   - `test_agent_roster.py`: strict YAML, the description cap and the unchanged `:612` test;
   - `test_skills.py`: the specialist TRIGGER-block tests, the name-only contracts and the `skillOverrides` rows;
   - `test_doc_counts.py`, `test_skill_citation_grammar.py` and `test_design_decision_files.py`.
6. **Lint.** Run `scripts/venv-run.sh ruff check claude/.claude/ claude-skills/ plugins/ evals/`.
7. **Length.** `wc -c claude/.claude/CLAUDE.md` is below 31,808, and `wc -l` is below 200 (G1).
8. **Citation sweep.** The expected hits below come from searches of the tree before any edit (rows 11 and 31). Both commands exclude `.claude/plans/`.
   - `git grep -n "§Durable text" -- . ':!.claude/plans' ':!docs/reports/2026-11-19-comment-docstring-study/evidence'` hits only these. The second exclusion drops the dated study's evidence files, records whose many hits would hide a live citation (row 31).
     - `claude/.claude/CLAUDE.md:89`
     - the skill's copy of CLAUDE.md's line 112
     - the `CHANGELOG.md` history entry at `:766`, before file 15's bullet shifts it
   - ``git grep -n 'CLAUDE.md` § "Durable text"' -- . ':!.claude/plans'`` hits only these:
     - file 15's `CHANGELOG.md` bullet
     - the `CHANGELOG.md` history entry at `:475`, before file 15's bullet shifts it
     - `docs/case-studies/comments-stripped-ab.md:11`
     - `docs/design-decisions/prose-restating-code-is-deleted.md:42`
     - `docs/reports/2026-11-19-comment-docstring-study/findings.md:5`
     - file 11's opening sentence
9. **Reviews.** Run `/code-review` over the whole diff. It dispatches `/skill-review` for files 1, 4, 5 and 6 (hook-enforced), `/agent-review` for file 3, and `ai-instruction-and-memory-files` for file 2. It runs the installed `/code-review`, not this branch's, so it does not exercise M5 (row 22). After the last round's fixes, re-run steps 4, 7 and 8, because a fix round can reword the moved text and nothing else re-checks it.

## Out of scope

- The sentence on what a feature doc owes its user, which the follow-up PR adds to the skill (row 4).
- Rewording the moved text, re-leveling its headings, shortening line 89's two-hop pointer, and trimming the "One idea per sentence" / "Split multi-fact comments" overlap. The move stays pure (row 4), and the overlap stands (row 12).
- A hook on the main session's inline edits, or a bar on inline edits (rows 2, 3, 5).
- A line under CLAUDE.md `# Main session` telling the main session to load `durable-text` before it writes or edits a code comment or durable doc (row 30). The main session's load point stays `/code-review` Step 1.5 (M5).
- A preload in `general-purpose`, the built-ins, `Explore`, `review-orchestrator` or `skill-fidelity-reviewer` (rows 3, 6), and `omitClaudeMd` for any agent (row 13).
- Load steps in other main-session skills that write durable text, such as `tighten-prose` on a named durable doc or an `ai-instruction-and-memory-files` edit. Their output reaches `/code-review`, whose Step 1.5 loads the skill before a commit (M5).
- Plugin agents: none exists, so the roster test reads `claude/.claude/agents/` only.
- Behavior under Cursor (row 25).
- Records that cite CLAUDE.md § "Durable text" as the place of a past event (row 11), plans, reports and CHANGELOG history. These are read-only preserved records.
- Semantic TRIGGER rows for the skill in `test_skills.py` (`:290-330`). The structural tests cover it (row 17), and the name-only override keeps its description out of routing on supported clients. The rows would also put the skill name in a second test file.
