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

Move each over-cap section of `code-review/SKILL.md` whole into a file under `code-review/parts/`, and keep a spine `SKILL.md` under the cap that holds the step order, the stopping gates and a machine-read table of the parts. A PostToolUse recorder credits a whole-file Read of a part to the context that made it. A PreToolUse gate denies a round's durable outputs until every part they depend on was read in that context since its last compaction: each `review-ledger.sh append code-review`, and the closing marker write of each pass kind (`code-review`, `cumulative-review`, `review-pr`). For a payload whose session and context ids pass validation, every deny is one a whole-file Read clears (M5). Phase 0 measures the unverified facts in two capped runs of an uncommitted probe kit and commits only its findings, phase 1 ships the mechanism inert, and phase 2 migrates `code-review`.

**What "force" means here.** No mechanism can make an agent read before it acts, because a hook fires only on an action the agent takes (G3). This design gates the actions every completed `code-review` round takes to have any effect: a ledger row, and its pass kind's closing marker (row 43). A skipped read costs a denied action and a redo, never a silent pass. A round that ends before either action is ungated (row 44). It writes no closing marker, so for a staged pass `require-code-review.sh` still blocks its commit. The spine's Record review completion step says every round ends with an append, so a round that skipped the parts meets the gate there.

### Alternatives weighed

Each was judged against the two requirements on the `Ask:` line: no prose deleted (row 4) and no silent skip (row 5).

- **A1. Sibling files with a prose pointer only.**
  - Pros: no machinery; matches Anthropic's progressive-disclosure guidance.
  - Cons: every source the session's check reviewed treats "read this file when X" as advisory (row 6), and the Ask rejects a skippable pointer.
  - Rejected (row 5).
- **A2. Gated parts: sibling files, a manifest, a Read recorder and a terminal-action gate. Recommended (M1-M10).**
  - Pros: forces the read before actions every completed round reaches. Credit is keyed to the context that read, so it holds for rounds run inside `review-orchestrator` (row 9). A context's credit clears at its compaction, so it must re-read. The spine stays small inside the 25,000-token re-attach pool (G1). The gate is inert for any action no manifest names.
  - Cons:
    - Two new hooks fire for every stow consumer. The gate sources `_lib.sh` and parses every Bash payload with `jq`, as every PreToolUse Bash gate must (row 46). Only a command naming `marker.sh` or `review-ledger.sh` starts Python.
    - A skip is caught at the round's end, so it costs a redo.
    - Command-text matching inherits the usual wrapper residuals.
    - Under Cursor, credit is keyed on the session only and survives a compaction (M8).
    - A harness change that stops delivering Read events to the recorder, or starts sending ids that fail validation, denies every gated action until a fix ships (M5).
- **A3. Subskills invoked with the Skill tool.**
  - Pros: the harness re-attaches each invoked skill after compaction, so no re-read is needed. A Skill call is hook-visible; `require-review-orchestrator-routing.sh` gates one today.
  - Cons: invoking the subskill is still the model's choice, so it needs A2's gate anyway. The pool fills from the most recently invoked skill (G1), so the spine, invoked first, drops first. Each subskill adds a description to every stow consumer's skill listing and carries its own trigger evals and skill review. What a nested Skill call returns is unmeasured (row 18).
  - Rejected: heavier than A2 and still needs its gate.
- **A4. A script that prints a part at its step.**
  - Pros: the text enters context exactly at the step, and the script can record delivery itself.
  - Cons: running it is as skippable as a Read. A script cannot tell which context ran it (row 8). Its output can be piped or truncated while it still records delivery, the reason `require-routing-read.sh:71` refuses a Bash read. Bash output is never re-attached.
  - Rejected.
- **A5. `!`command`` inlining at invocation.**
  - Pros: harness-side and unskippable.
  - Cons: the text renders into the invoked skill, so the re-attached copy is still cut at about 20,000 characters (G2) and the cap's purpose is lost. Every part loads every round. A failing command aborts the invocation.
  - Rejected.
- **A6. Hook-injected `additionalContext`.**
  - Pros: harness-side once the hook fires.
  - Cons: a PostToolUse(Skill) injector misses a typed `/code-review`, which makes no Skill call (row 7). SessionStart(compact) fires only at compaction, never at the step, and would re-inject the moved text (about 88,000 characters by the dispatch's section counts) whether or not a round is in flight. UserPromptSubmit does not fire when `/code-review` runs mid-turn before a commit.
  - Rejected as the delivery channel. M3 uses SessionStart(compact) only to clear credit.
- **A7. A Stop-hook completion gate.**
  - Pros: catches a turn that ends with a part unread.
  - Cons: it fires after the decisions the parts should have informed. `code-review` has no active marker to say a round ran (row 13). A review inside `/ready-for-review` spans one long turn. M4 catches the same skip earlier.
  - Rejected.
- **A8. Variants of A2.**
  - *A check inside `marker.sh` and `review-ledger.sh` instead of a PreToolUse hook.* Lighter, and it reads exact argv. Rejected: a script cannot see `agent_id` (row 8), so a main-session read would credit a `review-orchestrator` round (row 9).
  - *A transcript scan instead of a PostToolUse recorder.* No per-Read hook and no state, and compaction boundaries are visible. Rejected: transcript writes may lag (row 20), which bites exactly the deny, Read, retry recovery, and it couples a gate to the transcript schema.
  - *Also gating Agent spawns, as `require-routing-read.sh` does.* An earlier catch for the spawning parts. Rejected: `code-review` has no active marker to scope it (row 13), and `plan-review` spawns reviewers with the same prompt shape.
  - *Hooks declared in `code-review`'s frontmatter.* Scoped to the skill's lifetime. Rejected: their lifecycle under a typed invocation, a subagent and a compaction is unmeasured, and no `SKILL.md` here declares hooks (row 21), so the alignment suite does not cover that path.
  - *Flat per-name siblings beside `SKILL.md`, the `ROUTING.md` precedent.* Rejected: each name needs hand entries in three places (row 23), while one `parts/` pattern covers every later skill.
  - *Registering the gate with a `settings.json` `if` on the two script names.* It would spare non-matching Bash calls the `_lib.sh` cost, and a gate that cannot start would block only those calls. Rejected: whether the harness's `if` matching catches the `cd`-led, chained and wrapper shapes the gate's own matcher handles is unverified (row 64), and a miss is a silent skip. M10's rollback order covers the start-failure risk instead.
  - *A bounded deny that allows after repeated denials.* Rejected by the engineer (row 42). M5 instead makes every deny on a payload with valid ids clearable, and phase 0 checks that real ids pass validation (M9).
  - *Allowing a payload with an unusable id, as `require-routing-read.sh` does.* Rejected: that gate's state turns enforcement on, while here credit grants an exception to a standing deny, and the repo's gates of that shape withhold the exception on an unusable id (row 66). An allow would be a silent skip (row 5).
  - *Delivering the parts' text in the deny reason instead of asking for a Read.* It would need no recorder. Rejected as the delivery channel: a deny fires at the round's terminal action, after the decisions the parts inform, and without a recorder every round would be denied and receive every part twice.

**What the source check found** (reported by this session's research, not re-read here; row 6). A2 is the hybrid these sources point to: agent-elected reads that the harness checks, with a ranged read refused (M3).
- Deterministic, always harness-side: Aider's `--read`, Continue's `alwaysApply` and glob rules, nested `AGENTS.md`.
- Advisory, agent-elected: Continue's description rules, Cline's memory bank, Microsoft Agent Framework's `read_skill_resource`, and obra/superpowers' bootstrap. Superpowers' README concedes that a session compacting over its first turn loses the bootstrap.
- Anthropic's guidance, also advisory:
  - Keep `SKILL.md` under 500 lines.
  - Keep references one level deep.
  - Give a file past 100 lines a table of contents, because Claude may read it partially.

**After a compaction mid-review.** The spine tells the agent to Read every part the round needs again before continuing, and the spine is re-attached whole because it is under the cap. M3 clears the compacted context's credit. That context's next gated action therefore denies until each part it needs is read again. Phase 0 decides whether a re-read can deliver content at all (row 16) and which events clear credit (M9).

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

A new parts section after Step 0.5 holds the manifest table (M2), which doubles as the map of where each moved section now lives, and a round-order index.
- The index lists every step of a round in execution order, one line each. Each entry names the file and heading that hold the step as a citation the citation test resolves: the part-qualified form (M2) for a part, `` `code-review/SKILL.md` § "<heading>" `` for a kept section.
- Where execution order differs from file order, the index shows the execution order. Each disposition's ledger append lands before any fix dispatch and before findings persistence (`code-review/SKILL.md:441`). A round-cap CONSULT row lands before the denied spawn is retried (`:333`).
- The index is the spine's one restatement of the parts' content, kept because the spine is the only text re-attached after a compaction (row 14).
- A forbidden-action callout never leaves its section, and the spine's kept sections keep theirs.

In the table below, *closing writes* stands for the three items `marker write code-review`, `marker write cumulative-review` and `marker write review-pr` (row 39). The shipped table follows M2's grammar: each first-column entry reads `parts/<NAME>.md`, and each item is spelled out without backticks.

| Part, `parts/<NAME>.md` | Holds | Read it | Gated actions |
|---|---|---|---|
| `CHECKLIST.md` | Step 1.5 (L71-85), Base checklist (L87-159) | once Step 0.1 proceeds, before Step 0.6 | closing writes, `ledger append` |
| `DOMAINS.md` | the six Domain sections (L161-225) | same | closing writes, `ledger append` |
| `SPAWNING.md` | Step 0.6 with its SCOPE_RULE blocks (L33-53); Ripple effect triage through the prior-decisions paragraph (L258-281) | same | closing writes, `ledger append` |
| `CHANGE_TYPES.md` | Ripple effect triage from "The Change type column" (L283-319), under a new heading; Item ownership (L480-518) | same | closing writes, `ledger append` |
| `LEDGER.md` | Review-narrative ledger (L439-470), Review-findings persistence (L472-478) | same | closing writes, `ledger append`, `answer append` |
| `ROUND_CAP.md` | Round-cap architect consult (L321-334) | when `require-architect-consult.sh` denies a spawn | `ledger append CONSULT` |
| `DISPOSITION.md` | Reconciliation (L336-351); Finding disposition through the contradiction route (L353-394) | before Reconciliation when the round has a finding, and before logging an engineer's answer | `ledger append ADDRESS/DEFER/SETTLED`, `answer append` |
| `DEFER_AND_CHALLENGE.md` | Finding disposition from the DEFER criteria through the disposition challenge (L396-437), under a new heading | same | `ledger append ADDRESS/DEFER/SETTLED`, `answer append` |

The dispatch's section counts put the kept sections near 12,000 characters, which leaves room for the table and the index under the cap (row 26). The split points are estimates, and Verification measures every file. A part over 19,000 characters cuts at its nearest earlier paragraph boundary into the next part in order, with its own table row.

Only text a file boundary breaks changes, plus two added sentences:

- A positional reference that now crosses a file ("above", "below", "the table under *Ripple effect triage*") names its target in the part-qualified citation form (M2).
- The disposition challenge's `MODE=challenge` prompt passes "this file's path" as the rules a row must meet (L423). It passes the paths of `DISPOSITION.md` and `DEFER_AND_CHALLENGE.md` instead.
- Step 0.1 gains one sentence: after a compaction, Read every part the round needs again before continuing, because the gate forgot the earlier reads.
- Record review completion gains one sentence: every round ends with a `review-ledger.sh append code-review` row, CLEAN or a disposition, whose syntax is in `parts/LEDGER.md`.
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
- Citations of Step 0.1, Step 1, Output format and Record review completion stay. Preserved records under `.claude/plans/` and `docs/design-decisions/` are not edited.
- A test that reads a moved section reads the part that now holds it. `_skill_file("code-review")` keeps meaning the spine, so each test pins where its text lives.
- CI coverage:
  - The citation test resolves skill-tree citations, parts included, once phase 1 lands (M6).
  - A new resolution test in `test_doc_cross_references.py` resolves every re-pointed citation at the non-skill sites above, the `require-architect-consult.sh` deny text included.
  - Anything else relies on Verification 20's repo-wide `git grep`.

### Assumption ledger

**Root:** Seven `SKILL.md` files exceed the 19,000-character cap, so after a compaction Claude Code re-attaches only their first ~20,000 UTF-16 units and their later steps are absent. Bringing them under the cap must move prose without deleting it, and must make reading the moved prose unskippable at the step that needs it.

**Givens:**
- G1. After a compaction Claude Code re-attaches the most recent invocation of each skill, keeps its first 5,000 tokens, and fills a 25,000-token combined budget from the most recently invoked skill, so older skills can drop whole. Reason: vendor behavior, quoted from the skills docs' "Skill content lifecycle" in the dispatch and restated at `docs/design-decisions/skill-character-cap-for-compaction-reinjection.md:25`, `:39`.
- G2. The per-skill cut landed at 20,000 UTF-16 units on 2.1.337, and the 19,000-character cap and its count are fixed by `check-skill-length.sh`. Reason: vendor implementation, measured at `skill-character-cap-for-compaction-reinjection.md:27`; the cap belongs to that merged decision.
- G3. Only a hook can deny a tool call, a hook fires only on an action the agent takes, and this repo's gates guard a cooperative agent. Reason: the vendor's hook model, and the repo's threat model in `.claude/rules/hook-conventions.md` § "Hook threat model".

**Mechanisms:**
- **M1. Gated parts are the mechanism.** A hook pair is heavier than a prose pointer, so lighter primitives were checked first. A1's pointer, A5's `!` inlining and A8's in-script check are those primitives, and each fails for the reason its entry gives.

  anchors: root, row4, row5, row6, row8, row9, row14
- **M2. Parts layout and manifest grammar.**
  - A part is `claude-skills/skills/<skill>/parts/<NAME>.md`, where `<NAME>` matches `[A-Z][A-Z0-9_]*`. It has no frontmatter, a heading as its first line, and at most 19,000 characters through `check-skill-length.sh`'s default arm (M6).
  - A part holds one or more base line ranges, each cut at a section or paragraph boundary, joined in base order.
  - The table is the one home for which parts exist and what each gates. The model reads it as instructions. `claude/.claude/scripts/skill_parts.py` implements the grammar below once, for the gate and every test.
  - Grammar:
    - One table per `SKILL.md`, between `<!-- SKILL_PARTS start -->` and `<!-- SKILL_PARTS end -->`. A marker counts only as a whole line outside fenced code, so a quoted mention is not one. A second marker pair is a parse error.
    - The gate discovers tables at `<config dir>/skills/*/SKILL.md`, one level deep. Tests discover them at `claude-skills/skills/*/SKILL.md`.
    - The first column names a part as `parts/<NAME>.md` in backticks, its path under the skill directory. A duplicate row is a parse error.
    - The last column holds comma-separated items, each exactly one vocabulary form below, without backticks, single-spaced and case as written. Any other item is a parse error.
    - An action requires the union of the parts of every row, in every installed table, that names it.
  - Vocabulary:
    - `marker write <name>`: a `marker.sh write <name>` call, where `<name>` is one of `marker.sh`'s `WRITE_SKILLS` (`marker.sh:48`).
    - `ledger append`: a `review-ledger.sh append <skill>` call that is not an answer append, any disposition, where `<skill>` is the table's own skill.
    - `ledger append <D>/<D>…`: the same, limited to the listed dispositions.
    - `answer append`: an append under the table's skill that records an engineer's answer, meaning it carries `--stop` or is a SETTLED carrying `--decided-by engineer` (row 57).
  - Tests pin each cell's disposition words to the set `_review-ledger-lib.sh` accepts. The test spells that set out, so a new disposition fails it until someone decides which parts the disposition needs. Each `marker write` name must be in `WRITE_SKILLS`.
  - The part-qualified citation form is `` `<skill>/parts/<NAME>.md` § "<heading>" ``. Phase 1 defines it in the citation grammar (M6), so no call site invents its own.

  anchors: row4, row15, row22, row23, row39, row57
- **M3. Recorder, `claude/.claude/hooks/track-skill-part-reads.sh`.** `hook-class: informational`, and it always exits 0.
  - PostToolUse, matcher Read. A pure-bash test of the raw payload for `/parts/` drops every other Read before `_lib.sh` or `jq` runs. That test sits above the bootstrap, so it stays bash-3.2-parseable.
  - `python3 -I skill_parts.py record` runs under `_lib_capped` (row 47) and reads the payload on stdin. It credits a Read only when all of these hold:
    - The path's last four components, split lexically, are `skills`, `<skill>`, `parts` and `<NAME>.md`. `<skill>` must be a safe path component and `<NAME>` must match M2's spelling, each checked after the split. Because the split is lexical, a Read through a symlinked component, as the stow layout gives, credits.
    - The read is whole by value, not by key presence: `offset` is absent or at most 1, and `limit` is absent or at least the file's line count.
    - The response is not a recognized unchanged-file stub.
      - An absent, empty, error or unrecognized response body still credits.
      - The recognized stub is the shape phase 0 captures. With no stub observed, the recorder has no stub check (M9).
  - The credit is an empty file at `<config dir>/.skill-part-reads.d/<session_id>/<agent_id, or main>/<skill>/<NAME>.md`.
    - Both ids are validated as `_lib_valid_session_id_component` validates a session id, in bash and in Python, and a test pins the two validators equal.
    - An empty `agent_id` reads as absent, so its context is `main`, as the existing agent bars read it (row 67).
    - The write refuses a symlink at or under `<config dir>/.skill-part-reads.d`. The config dir path above it may itself be a symlink.
    - A failed credit write logs one stderr line.
  - Compact arm: SessionStart, matcher `compact`, paired with a `.source == "compact"` self-filter as `restore-session-state-on-compact.sh:9` pairs its own. `skill_parts.py clear` removes the credit of the context the event names, `main` when it carries no `agent_id`. Phase 0 decides whether `clear` and `resume` join the matcher and the self-filter (M9). `resume` joins only if a resumed session keeps credit over a Read result its restored conversation lacks, the case row 88 assumes away (row 98). A subagent's own compaction that no `SessionStart(compact)` event names goes to the engineer (M9).
  - Credit accumulates with no eviction: one directory per session and one per context, holding at most one empty file per part. The design record records this as accepted.
  - CLI: `record --config-dir <dir> --session <id> --context <id or main>` takes the payload on stdin. `clear --config-dir <dir> --session <id> [--context <id or main>]` removes only inside the validated session directory, and refuses a symlink at or under `<config dir>/.skill-part-reads.d` as the write does.

  anchors: row9, row10, row14, row16, row17, row47, row67, row88, row98
- **M4. Gate, `claude/.claude/hooks/require-skill-part-read.sh`.** PreToolUse, matcher Bash, `hook-class: gate`, `tier-threat-model: cooperative`.
  - The tier follows `require-routing-read.sh` (row 31). Its header states the rationale one fact per sentence:
    - The gate guards a cooperative agent's skip.
    - A bypass leaves an under-informed review that later rounds can still catch.
    - A `review-pr` pass puts third-party PR content in the agent's context. The gate does not defend against steered input; that is accepted risk.
    - Findings post only on the human's explicit approval (row 58).
  - Registration: `"onFailure": "block"` and `"timeout": 20`, with the script ending in a column-0 unconditional `exit 0`, as a new gate must (row 70).
    - Under `onFailure`, a gate that times out blocks the call.
    - The gate's two 5-second `_lib_capped` calls can take 10 seconds together (row 47). The timeout doubles that, the value `settings.json:267` and `:591` use.
    - If the harness enforces a configured value, which row 92 leaves unverified, the bound does not rest on its 600-second default. Phase 0's F shows only that the value outlasts the gate's worst case.
  - Order: the `_lib.sh` bootstrap, then `_lib_parse_tool_input_or_deny` (row 46), then a bash `case` that allows any command naming neither `marker.sh` nor `review-ledger.sh`. Every Bash call therefore pays one `_lib.sh` source and one `jq` parse. Only a command naming either script runs anything further.
  - `_lib_command_invokes_tool_subcmd` decides whether the command invokes `marker.sh write` or `review-ledger.sh append`. It reports whether each kind occurs, not how often or where, and it cannot read flag values (rows 45, 72). Bash passes each kind it reports to `skill_parts.py` as `--found <kind>`, and `skill_parts.py` locates the invocations itself.
  - For an append whose text contains both `CLEAN` and `staged`, bash runs `marker.sh check <skill>` under `_lib_capped` from the payload's `cwd` and passes `--marker-check-matched` on exit 0.
  - `python3 -I skill_parts.py required` runs under `_lib_capped`. Its contract:
    - Argv: `--config-dir <dir> --session <id> --context <id or main> [--no-credit] [--marker-check-matched] [--found marker-write] [--found ledger-append] -- <raw command>`.
    - Bash passes `--no-credit` when the payload's `session_id` is missing or invalid, or its `agent_id` is non-empty and invalid. An empty `agent_id` reads as absent (row 67).
    - Locating invocations: it tokenizes with quotes honored and splits the tokens into fragments at the separators `_lib_split_fragments` uses, outside quotes, a separator glued to a word included (row 72). Each fragment whose command word, after leading env-var assignments and runner words, is `marker.sh` followed by `write` or `review-ledger.sh` followed by `append` is one gated invocation. Every invocation is evaluated, never only the first.
    - Reading an invocation: it reads the target name, `--disposition`, `--pass-kind`, `--stop` and `--decided-by`. Each value-taking flag consumes the next token, by `review-ledger.sh`'s own value-taking flag list (row 73), so a flag-looking word inside a value never classifies the action.
    - Each case below is ambiguous. It needs the union of every part any installed table gates for the kind concerned, and gets no exemption:
      - an invocation with a needed value absent, a repeat of a flag it reads, an `=` form or an unknown flag;
      - a kind passed with `--found` of which no invocation was located, so a parser difference costs a wider deny, never an allow;
      - a tokenization failure, such as an unterminated quote, or any exception while locating or reading invocations, for every kind passed with `--found`.
    - The command needs the union of the parts each of its invocations needs.
    - The staged exemption applies only when the command holds exactly one gated invocation, a `CLEAN` append with `--pass-kind staged`, `--marker-check-matched` was passed, and no `cd` precedes the append. It is Step 0.1's short-circuit, whose diff already carries a clean review (row 12). It never applies to a marker write.
    - A table naming a part absent or unreadable at `<config dir>/skills/<skill>/parts/<NAME>.md` is skipped, with one stderr line naming the part, and every other table still applies (M5).
    - Stdout carries one absolute part path per line and nothing else. Exit 0 with empty stdout allows, and exit 0 with paths denies.
    - Non-zero exit is reserved for a state failure, which allows: the context's credit directory cannot be created or written (M5). Command text never causes one.
  - Bash checks each stdout line is an absolute path under `<config dir>/skills/` ending `/parts/<NAME>.md`, and treats any other line as a state failure.
  - The deny lists each uncredited part's absolute path, then says: these parts govern this action; read each listed part now with the Read tool, whole, with no offset or limit, since a Bash read does not count; then retry. If the retry names the same parts again, the recorder is not crediting, so stop and report this deny to the engineer, and do not write under `.skill-part-reads.d` or write a marker by hand. A subagent's credit is its own, and its parent's reads do not count.
  - In `--no-credit` mode a non-empty result denies with different text: the payload carries no usable session or context id, so stop and report this deny to the engineer.
  - Fail posture, stated once in the header:

    | State | Result |
    |---|---|
    | Empty stdin, malformed JSON, non-object `tool_input`, `_lib.sh` missing | deny, as every gate (row 46) |
    | The command names neither script, or invokes neither `marker.sh write` nor `review-ledger.sh append`, or `_lib_command_invokes_tool_subcmd` returns 2 | allow |
    | Config dir unresolvable | allow |
    | No installed table names the action | allow |
    | A table fails M2's grammar, or names a part that is absent or unreadable | that table is skipped, with one stderr line naming its file or the part |
    | A table names the action, and `session_id` is missing or invalid, or `agent_id` is non-empty and invalid | deny, stop-and-report text (M5) |
    | Bash found a kind `skill_parts.py` cannot locate, an invocation's flags are ambiguous, or the command fails to tokenize | the union for that kind, no exemption |
    | The credit directory cannot be created or written | allow, one stderr line |
    | `skill_parts.py` exits non-zero, prints a line that is not a part path, is capped out, or `python3` is absent | allow, one stderr line |
    | `marker.sh check` exits non-zero or is capped out, or a `cd` precedes the append | no exemption; the part check runs |
    | Every needed part is credited to this context | allow |
    | Otherwise | deny naming each uncredited part |

  - The header's known gaps, one per item:
    - Wrapper, brace-expansion and indirection shapes that command-text matching misses, such as `bash -c` text beside a located invocation of the same kind.
    - A round that ends with no append and no marker write (row 44).
    - A fork or nested session whose payload lacks `agent_id` and reads as main.
    - An agent that reads a part and ignores it.
    - A credited Read may have returned no content, including a stub in a shape the recorder does not recognize.
    - Credit files are writable by any agent through Write, Edit or Bash.
    - Credit keys on a path suffix, so a Read of a stale worktree copy or a scratch copy of a part credits.
    - Editing a part does not expire its credit.
    - Under Cursor, parent and subagent credit conflate (M8).
    - Under Cursor, credit survives a compaction (M8).
    - Under Cursor, a ranged Read credits as whole, if phase 0 finds its payload indistinguishable from a whole-file one (M9).
    - Under Claude Code, a ranged Read credits as whole, if phase 0 finds its payload carries neither `offset` nor `limit` (M9).
    - A subagent's own compaction, if phase 0 finds no `SessionStart(compact)` event carrying its `agent_id` (M9).
    - A Read result evicted from context without a compaction, which no hook event reports. Phase 0's G and the engineer's answer to it set which contexts and triggers this line names (M9). It always names a context larger than 200,000 tokens, Haiku 4.5's window and the largest G reaches (row 104).
    - A forked session, which starts with no credit, whose first Read of a part its parent read returns a stub. Listed only if phase 0's E finds that stub and the engineer accepts it (M9). The deny's stop-and-report text is its exit.
    - A harness that stops delivering PostToolUse Read events, or starts sending a `session_id` or non-empty `agent_id` that fails validation, denies every gated action until a fix ships (M5).
  - Every stow consumer gets both hooks. The gate allows any action no table names, so after phase 2 only `code-review`'s appends and its three closing writes are gated.
  - Call sites, from the skill and agent files, each a parameter of the round-trip test (Verification 18):

    | Context | Command | Gate result |
    |---|---|---|
    | Main session, inline round (routing off, or invoked `unrouted`) | `review-ledger.sh append code-review`, any disposition; `marker.sh write code-review` | the parts the table names for the action, read in main |
    | Main session, Step 0.1 short-circuit | `CLEAN --pass-kind staged` append | allowed unread when `marker.sh check code-review` matches |
    | `review-orchestrator` subagent (row 9) | the same appends and `marker.sh write code-review` | the same parts, read under its own `agent_id` |
    | Main session after an orchestrator `HALT:` (row 56) | an answer append: a `--stop` row, a STOP row, or a SETTLED `--decided-by engineer` row | `LEDGER.md`, `DISPOSITION.md`, `DEFER_AND_CHALLENGE.md` only |
    | Main session, a `no-match` fix dispatched by the parent (`subagent-delegation/SKILL.md:214`), if it logs an ADDRESS row there | `ADDRESS` append, no `--stop` | the full ADDRESS set in main. Accepted: routing defaults off, and main's credit then covers every later row until its next compaction |
    | Main session, `/ready-for-review` cumulative pass, `unrouted` (row 55) | appends with `--pass-kind cumulative`; `marker.sh write cumulative-review` | the parts the table names, read in main |
    | Main session, `/review-pr` pass, `unrouted` (row 55) | appends with `--pass-kind review-pr`; `marker.sh write review-pr` | the parts the table names, read in main |
    | Main session, `/ready-for-review` step-4 consult | no CONSULT row (`code-review/SKILL.md:333`) | not reached |

  anchors: row8, row9, row12, row13, row31, row39, row43, row44, row45, row46, row47, row55, row56, row57, row58, row65, row67, row70, row71, row72, row73, row92, row95, row97, row104
- **M5. Liveness: for a payload with valid ids, every deny is one a whole-file Read clears.** The kill switch left scope (row 37), and the gate gets no backstop that allows after repeated denials (row 42). Liveness comes from what the gate denies, not from a way out.
  - The gate header carries this line: "For a payload with a valid session id and context id, the gate denies only when every named part exists and is readable and the credit directory is writable, so any whole-file Read the recorder observes clears it."
  - An action a table names, on a payload with an unusable id, denies, and no Read clears that deny. The engineer left this choice to the architect (row 65), and the reasons are these:
    - Credit grants an exception to a standing deny. The repo's gates of that shape withhold the exception on an unusable id, and only a gate whose state turns enforcement on allows (row 66).
    - An allow there would be a silent skip (row 5), noticed only through a stderr line.
    - An empty `agent_id` reads as absent (row 67), so only a non-empty invalid one is unusable.
    - Phase 0 stops phase 1 if any real id fails the validator (M9). The deny can then fire only after a harness change, the known gap below, and its stop-and-report text surfaces that change at once.
  - The mechanisms behind the header line:
    - `required` skips a table that names a part absent or unreadable at its installed path, so a deny never names a part a Read cannot reach (M4).
    - `required` exits non-zero, and the gate allows, when the context's credit directory cannot be created or written (M4).
    - The recorder credits any whole-file Read except a recognized unchanged-file stub (M3). Phase 0 stops phase 1 for the engineer when a stub would leave a context, a forked one included, no way to earn credit (M9).
    - The recorder logs one stderr line when its credit write fails.
    - The deny text tells the agent to stop and report when a retry names the same parts (M4).
  - Known gap, by decision: a harness that stops delivering PostToolUse Read events to the recorder, or starts sending a `session_id` or non-empty `agent_id` that fails validation, makes every gated action deny until a fix ships.
  - A forked session starts with no credit. If phase 0's E finds that its first Read of a part its parent read returns a stub, the fork cannot earn credit, and the engineer decides with that result, before phase 1 starts, whether to accept it as a known gap (rows 94, 97). The deny's stop-and-report text is then its exit.
  - `docs/design-decisions/gated-skill-parts.md` carries a Liveness section, the one home of the recovery text. There is no `docs/hooks.md` deadlock-recovery entry and no config key (row 37). The section holds:
    - the decision and its reason;
    - the symptom: a deny naming the same parts right after whole-file Reads in the same context, countable through the gate's `denials.py` label;
    - the trigger to re-measure: a Claude Code or Cursor adapter version change re-runs the round-trip test, re-measures by the method `docs/skill-part-loading-behavior.md` records, and re-checks the unchanged-file stub text the recorder recognizes;
    - human recovery: commit from a separate terminal, then pull the fix or revert the gate change in the checkout;
    - the reopen condition: revisit a bounded allow if the symptom is seen in real use.

  anchors: row5, row16, row17, row37, row42, row65, row66, row67, row94, row97
- **M6. Parts join every consumer of skill files, each through one pattern.**
  - `check-skill-length.sh`'s regex gains `^claude-skills/skills/[^/]+/parts/[^/]+\.md$`, which falls to the `*)` 19,000-character arm. The plugin ships no copy of that regex (row 59).
  - Skill review, so moving most of `code-review` into parts does not take it out of the behavioral-equivalence gate (row 24):
    - `require-skill-review.sh` gains a third pathspec, `claude-skills/skills/*/parts/*.md`, with its own `PARTS_DIFF` disarm and no frontmatter check, as `ROUTING.md`'s arm has (row 60). `marker.sh`'s `SKILL_REVIEW_PATHSPECS` gains the same pathspec.
    - `skill-review/SKILL.md:131` and `:192-200` name it, and items 1-4 do not apply to a part, as for `ROUTING.md`.
    - `skill-management` rises from 6.0.0 to 6.1.0, a minor bump for a broadened trigger. `marketplace.json` carries no version for it and stays untouched (row 59). The phase 1b PR body carries `plugin-semver`'s "Post-merge refresh command" section verbatim.
  - `select-tests.py` selects the skill tests for a part change.
  - Corpora: two helpers in `_skill_md_helpers.py`. Each returns its existing helper's `SKILL.md` list plus the single-level `parts/*.md` beside each listed `SKILL.md`, because the two existing helpers span different roots (row 74).
    - `_all_skill_runtime_files()` extends `_all_skill_md_files()`. The citation scan and the URL-placement scan use it.
    - `_all_skill_runtime_paths()` extends `_all_skill_md_paths()`. These scans use it:
      - `test_skills.py`'s Trigger A fence scan, disposition-rule anchor scan and `config-get.sh` key scan;
      - `test_review_scope_rules.py`'s SCOPE_RULE and CACHE_RULE anchor scans;
      - `test_per_account_path_contracts.py`;
      - `test_review_dispatch_contracts.py`;
      - `test_ready_for_review_skill.py`.
    - `test_forked_skills.py` stays on `_all_skill_md_files()`, because it reads only frontmatter, which a part lacks (row 74).
    - A test pins that each variant's `SKILL.md` subset equals its existing helper's output, and that a temp tree's `parts/*.md` joins each variant while `parts/<sub>/X.md` does not.
  - The citation test resolves the part-qualified form (M2).
  - A manifest test over the real tree: every table row names an existing part, every file under a `parts/` directory has a row, and every gated-actions cell parses. For each skill with a table it also asserts:
    - every level-two heading in the spine and in each part, and each part's first heading, is named by at least one round-order index entry, the spine's parts section excepted;
    - every index entry is a citation the citation test resolves.
  - Each new scan gets a permanent seeded-violation control in a temp tree, so it cannot pass vacuously before phase 2:
    - a row naming a missing part;
    - an orphan part;
    - a bad vocabulary item;
    - a bad citation inside a part;
    - a dangling index entry;
    - an unindexed heading.
  - Policy text (row 25):
    - `docs/skills.md` § "Skill architecture notes" is the one home for when a skill may use parts: only when a manifest row read-forces the part and the content cannot be shortened. The same edit makes these changes:
      - the `:176` bullet on co-located files names gated parts as a runtime role;
      - `:177`'s "Shorten first, do not extract" becomes "shorten first; extract to a gated part only under the rule below";
      - `:177`'s `#1686` clause points at the new design record instead;
      - the `:179` "last-resort exception" framing is retired.
    - `.claude/rules/skill-and-agent-self-review.md`, in one edit:
      - the "No shared partials" paragraph (line 23) shrinks to a one-sentence pointer to that section;
      - the "At a length cap" paragraph (line 25) keeps its imperative and its pointer, and gains one clause for parts;
      - `paths:` gains `claude-skills/skills/*/parts/*.md`.
    - `no-shared-skill-partials.md` gains one dated line in the "Superseded in part by" shape of its `:5` line, linking `gated-skill-parts.md`. It names the sentence it supersedes, paragraph 2's "Treat this as a last-resort exception … approaches the cap". Paragraph 2's "the correct first response to approaching it is to shorten the skill" still holds, so the line does not name it.
    - A new record, `docs/design-decisions/gated-skill-parts.md`, holds:
      - the decision and its reasons;
      - a pointer to `docs/skill-part-loading-behavior.md` for the measurements behind the design (M9);
      - the Liveness section (M5);
      - the rollback order (M10);
      - the accepted credit growth (M3);
      - the context-cost tradeoff: what a common round loads before and after the move, with the sizes Verification 15 measures. Those are the spine plus the five base parts on a clean round, the two disposition parts added on a findings round, and every needed part read again after a compaction.
  - One home per fact:
    - `docs/skills.md`: when a skill may use parts.
    - The rule file: a pointer to `docs/skills.md`.
    - The design record: the contents listed above.
    - `docs/skill-part-loading-behavior.md`: the measured harness behavior, the observed payload shapes and the method that re-measures them.
    - The gate's header: its tier rationale, the liveness line, the fail posture and the known gaps.
    - The recorder's header: its credit conditions and failure behavior.
    - `docs/hooks.md`: one entry per hook pointing at the design record, plus the tier row and counts.
    - `README.md`: one hook gate table row.
    - `docs/cursor-adapter.md` § "Parity with Claude Code": the session-only keying, the compact gap, and the ranged-Read gap if phase 0 finds it.
  - No durable text carries a plan label: no alternative or mechanism letter, ledger row number or phase number in a rule, doc, design record, hook header or comment.

  anchors: row23, row24, row25, row36, row59, row60, row74
- **M7. `code-review` migration,** as the seams section above states.

  anchors: row4, row26, row28, row33, row43, row53, row54
- **M8. Cursor parity.** The recorder's Read arm and the gate's Bash arm ship as delivered Cursor arms, together or not at all (rows 40, 41). No delivered arm pairs a Read recorder with a Bash gate today (row 50), so the shim round trip below is new coverage, not a precedent.
  - Both arms key credit on the session only. Neither script joins `AGENT_KEYED_HOOK_SCRIPTS`, so the shim passes neither an `agent_id`, and a Cursor subagent's call carries its parent's session id (row 48). Both arms therefore resolve the context `main`, and parent and subagent credit conflate. The gate header and `docs/cursor-adapter.md` § "Parity with Claude Code" state it.
  - `AGENT_FIELD_READERS` in `test_cursor_adapter_gates_twin_runs.py` lists both scripts as not agent-keyed, as its tripwire requires of any hook naming `AGENT_ID` (row 49). `hook-shim.py` is listed in Critical files so a change the round trip proves necessary stays inside the file limit. The design needs none.
  - No `core.py` sandbox entry: the credit directory has no agent-run writer (row 52).
  - The compact arm cannot ship yet (row 50). `.claude/rules/cursor-adapter-parity.md` raised that gap as an open decision, and the engineer chose to ship with the compact arm pending (row 34).
    - `parity-exceptions.json` lists only the compact registration, `SessionStart|compact|track-skill-part-reads.sh`, with reason `pending-phase` and phase `5b`, shaped like `restore-authorization-boundary-on-compact.sh`'s entry at `parity-exceptions.json:22`.
    - Until phase 5b delivers that arm, credit survives a compaction under Cursor, so a post-compaction Cursor session passes the gate on reads made before the boundary.
    - Phase 0 can remove the exception (M9).
  - The round trip runs through the shim: a Cursor-shaped Read through the shim and the recorder, then a Cursor-shaped Shell call through the shim and the gate, for a main call and a marked subagent call. It asserts the documented conflation: a marked call's Read allows main's gated call, and the reverse.
  - Phase 0's Cursor Read payloads, one whole-file and one ranged, give the shapes the fixture module's Cursor payloads copy (rows 51, 80).
    - If the shim runs no recorder for a marked Read, or the recorder cannot read Cursor's whole-file payload as a whole-file Read, neither arm ships, and the gap returns to the engineer under `.claude/rules/cursor-adapter-parity.md`.
    - If the ranged payload is indistinguishable from a whole-file one, the gate header and `docs/cursor-adapter.md` § "Parity with Claude Code" list it as a Cursor-only known gap.

  anchors: row29, row34, row35, row40, row41, row48, row49, row50, row51, row52, row80
- **M9. Phase 0 measures before phase 1 commits code.** It measures what changes a mechanism, and each gap the engineer asked to have measured, so they can accept or reject it with data (row 94):
  - text leaving a context without a compaction (G);
  - a forked session's first Read of a part (E's fork leg);
  - a resumed session's credit over its restored conversation (E's resume leg).

  Probe A and F's part-sized deny reason stay dropped, because neither outcome changes a mechanism or leaves a gap (row 87).
  - The instrument is an untracked scratch probe kit (row 112). The kit and its log roots live outside any git work tree, such as under `~/.local/share/skill-part-loading-data/`, the shape `.claude/rules/local-bench-data.md:8` names for bench data.
    - It is never committed, and nothing in the repository changes for it. It imports the checkout helpers Critical files lists.
    - The engineer chose it over a committed harness with classifiers, a self-check and tests (row 112). A one-time measurement whose verdicts two readers take from raw captures needs no permanent code. The spike `docs/precompact-hook-behavior.md:3` records took the same shape.
    - `/code-review` covers the kit's files before its first paid launch, and a later kit change before that change's first paid launch (row 114).
  - The kit's generator builds a temp project holding:
    - a generated `parent` skill;
    - `PROBE.md`, `SUBPROBE.md`, `RANGED.md` and seven filler files under `parent`'s `parts/` directory;
    - run 2's ballast files under a `ballast/` directory;
    - a project `.claude/settings.json` registering one logger and one denier.
  - File contents:
    - `PROBE.md`, `SUBPROBE.md`, `RANGED.md`, each filler file and each ballast file hold about 18,000 characters, with distinct nonces at the start, middle and end.
    - One file shape lets run 1's filler Reads measure the rise that sizes run 2's lists, and lets G tell a whole Read from a partial one by its nonces.
    - Every file is hexadecimal text in 50-character lines, so none reaches the Read tool's 2,000-line default. Each nonce sits on its own labeled line, such as `nonce-middle: <hex>`, so a recall turn can name it.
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
  - The denier is registered exactly as M4 registers the gate, with `"onFailure": "block"` and `"timeout": 20`.
    - It allows every call at once except one fixed probe command.
    - On that command it sleeps 11 seconds, M4's 10-second worst case plus one (row 47), then writes a completion file in the current launch's log directory and denies with a short fixed reason.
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
      - its transcript figure, the total `transcript_analysis.session_pricing.price_sessions_by_utc_day` gives over the main transcripts its session ids name, each passed once. The function reads each one's subagent sidecars itself (`session_pricing.py:287-298`). `start` and `end` are the UTC days the launch ran, widened by one day either side, and `as_of` is its last day.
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
    1. `/parent`, whose body tells the agent to Read `PROBE.md` and then Read it again with no compaction between. The first Read is the leg's logger positive control.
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
  - Run 2's second leg, `main-pressure`, is one fresh launch after `subagent`. Its main session Reads `PROBE.md`, the leg's logger positive control, then Reads its own ballast list one file per turn, so its context crosses an automatic compaction. It runs last, so a cap stop can cut only this leg. G needs only its segment before the first boundary.
  - Measured sizing (row 110). Before each run 2 attempt, the session computes `m`, G's whole-file rise, by hand from a capture and passes it as `--rise`. The launch script projects every file in each run 2 list at it. The first attempt takes `m` from run 1's `sequence` capture, and a re-run from a context of run 2's first attempt that has one.
  - Run 2 does not pass `--autocompact` to lower the threshold (row 90). On a 200,000-token window the list already crosses any trigger at or below the window. The override would add two unverified inputs, its presence on the installed CLI and its reach to a subagent's own compaction. A run that found no sidechain boundary under it could not tell an override that never reached the subagent from a subagent that does not compact.
  - Probes:
    - B (rows 15-17), from the `sequence` leg's main context only. Each row is one file Read whole before `/compact` and Read again after it: `PROBE.md` and the seven filler files.
      - Each row records:
        - the file's recency position before `/compact`;
        - whether it re-attached after the boundary, whole, in part or not at all;
        - for a partial re-attach, which nonces it carried and how many characters of the file's text;
        - whether its re-Read returned all three nonces or a stub.
      - B also records the `offset`, `limit` and response fields of a whole Read's payload and of the ranged Read's.
      - No repo helper reads a file re-attach, so the readers name the record type each re-attach they find sits in.
      - Results:
        - *content*: every row's re-Read returned all three nonces.
        - *re-attach*: every row re-attached whole, and its re-Read returned a stub.
        - *no delivery*: some row neither re-attached whole nor returned all three nonces on its re-Read.
        - *mixed*: any other matrix.
        - Inconclusive: any row is inconclusive.
      - A row's witnesses:
        - its pre-`/compact` Read returned all three nonces;
        - a `compact_boundary` falls between its two Reads;
        - its re-Read has a tool result.
      - B's attachment witness: `copies_after_last_boundary` returns the `parent` skill's copy, so the transcript records an attachment after the boundary. Without it, *re-attach*, *no delivery* and *mixed* report inconclusive, and *content* still stands. A row with no visible re-attach and a stub re-Read is reported with the caveat that a file re-attach may write no record.
    - B2 (row 16): what the same-context re-Read in run 1's first turn returns. Its witness: the first Read returned all three nonces.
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
      - A recall turn *held* the seed's Read when its reply holds the exact nonce it names, and *did not* hold it otherwise (row 115). A *did not* reading needs the seed's recall to have returned its own nonce. A recall turn that issued a tool call is no witness.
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
    - F (rows 70, 71, 92): whether the registered `timeout` outlasts the gate's worst case.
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
    - The Cursor step's two payloads get the same two readings.
  - Each probe reports one of its results or inconclusive, by one rule: a result is decisive only when the witnesses the probe names above are present, the evidence that the condition it reports was exercised. A missing witness gives inconclusive, naming it, and never a negative result or a gap. Both readers also apply these rules:
    - An input that is absent, cut short or unrecognized is never a witness. That covers a Read with no tool result, no `Agent` tool_use, no sidechain, no `compact_boundary` where one is needed, and a needed step missing or out of order.
    - When a leg's positive-control Read is absent from the logger output, every logger-derived probe that leg owns reports inconclusive.
    - D's *none* and G's *drop* each rest on how few `SessionStart` events with source `compact` the logger recorded, so each also needs the compact-event witness. That witness is a logged `SessionStart` with source `compact` and no `agent_id` at a main-context boundary, run 1's `/compact` or the `main-pressure` leg's first automatic boundary, in an attempt whose generated `settings.json` registers the logger as this attempt's does.
    - In run 2, an Agent call naming another type or passing a `model`, or a non-synthetic sidechain record whose `message.model` differs from `--model`, makes D inconclusive (row 83). Run 1 records both and its probes stand, because none depends on the subagent's window.
    - A nonce found only in a summary or an assistant message is not a re-attach.
    - An unrecognized attachment shape is reported inconclusive, and the session shows it raw to the engineer.
  - Re-run (rows 81, 105, 117). The session re-runs a run once, as `--attempt 2`, at the same cap and timeout, with `--legs` naming only the legs that own an inconclusive probe. A leg whose probes stood is never paid for twice.
    - It re-runs when one of these is inconclusive for a fixable reason, as both readings agree or the engineer settles:
      - B, C, D, G or H;
      - E's fork or resume leg.
    - A reading error is no re-run reason: both readers read the saved capture again.
    - Owners. This list is the owner map's one home, and the re-run's `--legs` value reads off it:
      - `sequence`: B, C and E's clear leg;
      - `fork-resume`: E's fork and resume legs;
      - `subagent`: D and G's subagent result;
      - `main-pressure`: G's main result;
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
      - the Claude Code version and each context's observed model;
      - each measurement's method, enough to rebuild the kit: the generated files, each launch's turns in order, its argv form and the hook registrations;
      - each measurement's result categories and witness rule, and the context-loss measurement's computation of the read rate, the whole-file rise and a turn's shortfall, in enough detail to repeat them;
      - each measurement's result, the witnesses it rests on, and any disagreement the engineer settled;
      - the largest file seen re-attached whole, and the extent of each partial re-attach;
      - the observed shapes, taken from the diffed extraction: each payload's key paths and value types, the response shape of a whole, a ranged and a stubbed Read, and any stub text, for Claude Code and for Cursor's two payloads.
    - It copies no payload value. A value shown as an example, such as stub text, carries a placeholder for any path, id, email address or name.
    - It carries no session id, raw record or spend figure.
    - It names each measurement by what it measures, never by a probe letter, a row number or a phase number (M6).
    - It is a file of its own rather than a section of phase 1's design record, so a phase 0 outcome that stops phase 1 still leaves the measurements on record. The design record points at it (M6).
    - Phase 1's fixture module copies its shapes with synthetic values (Critical files).
  - Cursor: the engineer runs one step by hand, from instructions the session gives in-session, because it needs a Cursor session and a temporary entry in their own `~/.cursor/hooks.json`.
    - The kit's Cursor logger mode keeps only events whose tool input path ends in the probe file's last four components, and writes them to a directory outside any checkout.
    - The engineer, in order:
      1. adds the entry;
      2. makes one whole-file Read and one ranged Read of a nonce file;
      3. removes the entry;
      4. checks that `~/.cursor/hooks.json` holds no logger entry.
    - The engineer hands the two payloads to the session, not into a PR or issue (rows 51, 80).
  - The results return to `plan-architect` as a plan revision before phase 1 starts. Outcomes:
    - Any probe still inconclusive after any re-run: the decision it feeds goes to the engineer before phase 1 starts.
    - B and B2:
      - B is *content*: M3 stands as written.
      - B is *re-attach*: M3 drops its compact arm, and M8's parity exception dissolves.
      - B is *no delivery*: phase 1 stops for the engineer, because no Read could then re-deliver that part.
      - B is *mixed*: neither keeping nor dropping M3's compact arm serves every part, so `plan-architect` redesigns it in this revision, and the engineer approves that change before phase 1 starts.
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
    - F is *timed out*: M4's `timeout` returns to `plan-architect` before phase 1, because the registered value would not outlast the gate's worst case.
    - H finds an id that fails the validator: phase 1 stops for the engineer, because the unusable-id deny would then fire on real payloads (M5).
    - Cursor:
      - Its whole-file payload cannot be read as a whole-file Read: the Cursor arms wait for the engineer (M8).
      - Its ranged payload is indistinguishable from a whole-file one: the Cursor-only known gap M8 names.

  anchors: row2, row3, row10, row15, row16, row17, row20, row26, row40, row41, row51, row61, row62, row68, row69, row70, row71, row78, row80, row81, row82, row83, row85, row86, row87, row88, row89, row90, row91, row92, row93, row94, row95, row96, row97, row98, row99, row100, row102, row104, row105, row109, row110, row112, row113, row114, row115, row116, row117, row118, row119
- **M10. Order, sequencing and rollback.** Phase 0, then phase 1 (dispatch 1a, then 1b), then phase 2.
  - Phase 1 can merge alone: no `SKILL.md` carries a table until phase 2, so the gate allows everything.
  - Phase 1's CHANGELOG entry and phase 2's PR body each say to restart sessions after pulling. A running session may keep the hook set it started with until it restarts (`docs/hooks.md:303`), so forcing holds only for sessions started after phase 1.
  - Between phase 1's merge and phase 2's start, the engineer refreshes `skill-management` from a separate terminal, with the command the phase 1b PR body carries, then runs `/reload-plugins` or restarts, as `docs/hooks.md` § "Gate deadlock recovery" describes (row 63). Phase 2's session confirms the installed plugin is 6.1.0 before its first commit. The stowed half and the plugin half of the skill-review pathspec update separately, and phase 2's first commit is the first diff under `parts/`.
  - Phase 2 merges as one squash commit. Reverting that commit alone restores the prior behavior, because with no table the gate allows everything, and phase 1 needs no revert.
  - Rollback order, recorded in the design record:
    - Revert phase 2 first, alone.
    - Never delete a registered hook script in the change that removes its registration. Keep a no-op script for one release, because a running session still calls a hook registered at its start.
    - Reassembling `code-review/SKILL.md` after a part has drifted follows the manifest order.
    - Make the revert or reassembly commit from a separate terminal, or as a conflict-free plain `git revert <sha>`. In-session, the length ratchet denies a commit that puts `code-review/SKILL.md` back over the cap, and the review-marker gate denies one while this gate denies `marker.sh write code-review` (row 79).
  - At phase 2's start the session checks #744. If it is still open, the session asks the engineer whether to wait:
    - Wait, recommended when #744 is about to merge. Phase 2's cut is mechanical by heading and can be redone on #744's text, while #744's hunks would otherwise land in deleted regions.
    - Go first. #744 then re-applies each hunk to the part the seams table names.
  - #1631 overlaps phase 2 only at the four `ready-for-review/SKILL.md` citation lines. Whichever PR lands second re-points them, and the citation test catches a miss.

  anchors: row32, row38, row63, row79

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
10. PostToolUse fires for a subagent's Read, and its payload carries `agent_id`. [unverified: the vendor hooks reference says so, as quoted at `enforce-marker-script-shape.sh:90-93`; not run] Phase 0 probe C.
11. Every `code-review` round past Step 0.1 appends at least one ledger row, and a clean round on the staged diff then runs `marker.sh write code-review`, which the commit gate requires. [verified: `code-review/SKILL.md:441`, `:462`, `:522-529`] — superseded by row43: "past Step 0.1" holds only for a round that runs to completion, and the closing marker write differs per pass kind
12. `marker.sh check code-review` is read-only. [verified: `marker.sh:1192-1193`]
13. `code-review` has no active-bypass marker, so no state says a round is in progress. [verified: `marker.sh:53`]
14. Compaction re-attaches only invoked skills, so a split skill can count on a moved file only if its re-attached body Reads it again at the step that needs it. [verified: `skill-character-cap-for-compaction-reinjection.md:41`]
15. Whether compaction re-attaches a Read result. [unverified] The repo contradicts itself: `skill-character-cap-for-compaction-reinjection.md:41` calls it unverified, and `.claude/plans/skill-char-cap.md:157` says it does not. Phase 0 probe B.
16. A Read of an unchanged file after a compaction returns the file's content, not an unchanged-file stub. [unverified] Load-bearing for M3. Phase 0 probe B.
17. A ranged Read's PostToolUse payload carries `tool_input.offset` or `limit`, and `tool_response` carries the returned content. [unverified: `log-routing-read.sh:19` reads only `tool_input.file_path`] Phase 0 records the payload.
18. A subskill invoked with the Skill tool returns its content to the model and re-attaches after compaction as its own invoked skill. [unverified] Phase 0 probe A. No outcome changes M1. — superseded by row87: "Phase 0 probe A" is obsolete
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
32. PR #744 edits `code-review/SKILL.md`, and #1631 edits `ready-for-review`. [unverified: relayed by the dispatching session; neither PR was read]
33. A new `parts/` directory inside a stowed skill resolves under `~/.claude/skills/code-review/` without re-running `./install.sh`. [unverified] Phase 2's Verification checks it.
34. Under Cursor, the recorder's Read arm and the gate's Bash arm ship now, and the recorder's compact arm stays pending until phase 5b. [engineer-verified: "Ship, compact arm pending 5b (Recommended)"] anchors: root, row29
35. The Cursor adapter arms stay in this plan's scope. [engineer-verified: "Cursor adapter arms"] anchors: root
36. The skill-review pathspec extension and the `skill-management` plugin version bump stay in this plan's scope. [engineer-verified: "skill-review pathspec + plugin bump"] anchors: root
37. The kill switch and its recovery doc leave this plan's scope. [engineer-verified: "I don’t understand why you want to have a kill switch. This isn’t a feature gated by user preference, it’s a bug fix. It needs to work."] anchors: root
38. This plan goes ahead at its `Projected diff:` without a split. [engineer-verified: "Proceed anyway"] anchors: root
39. The gate also covers the closing marker writes `marker.sh write cumulative-review` and `marker.sh write review-pr`, resolving `code-review`'s table for them. [engineer-verified: "Gate them too (Recommended)"] anchors: root, row5
40. Under Cursor, the recorder's and the gate's arms key credit on the session only, and phase 0 probes a Cursor Read payload. [engineer-verified: "Session-keyed + probe Cursor (Recommended)"] anchors: root, row29
41. The session's reading of that option: the parent and subagent conflation is stated in the gate header and `docs/cursor-adapter.md`, phase 0 captures one Cursor whole-file Read payload, and the two arms ship together or not at all. [unverified: the dispatching session's own option description, relayed as its proposal] anchors: row40 — superseded by row80: phase 0 also captures one ranged Cursor Read payload
42. The gate gets no backstop that allows after repeated denials. [engineer-verified: "No backstop (Recommended)"] anchors: root, row37
43. Every `code-review` round that runs to completion appends at least one ledger row, and each pass kind closes with its own marker write: `code-review` for a staged pass, which the commit gate requires; `cumulative-review` for `/ready-for-review`'s cumulative pass; `review-pr` for a `/review-pr` pass. [verified: `code-review/SKILL.md:25`, `:441`, `:462`, `:522-529`; `ready-for-review/SKILL.md:91`; `review-pr/SKILL.md:158-160`] anchors: row11
44. A round can end with neither an append nor a marker write: at Step 0.5's multi-layer stop, at a blocking stop whose answer is pending, at an orchestrator `HALT:`, or when interrupted. [verified: `code-review/SKILL.md:31`, `:450-451`; `review-orchestrator.md:40-41`] anchors: row43
45. `_lib_tool_argv_from_subcmd` drops every `-*` word for any tool but `gh`, so it cannot return a flag's value. [verified: `_lib.sh:3021-3027`] anchors: root
46. Every `hook-class: gate` hook must deny on malformed JSON, empty stdin, a non-object `tool_input` and a missing `_lib.sh`. [verified: `test_hook_alignment.py:2972-2996`] anchors: root
47. `_lib_capped` runs a command under a 5-second cap, and a caller must treat any status it does not recognise as a failure. [verified: `_lib.sh:50-52`, `:117-120`] anchors: root
48. Under Cursor the shim passes `agent_id` only to the scripts in `AGENT_KEYED_HOOK_SCRIPTS`, a subagent's call takes `parent_agent_id` as its session id, and the translated PostToolUse payload carries no `agent_id` and a `tool_response` built from Cursor's string `tool_output`. [verified: `hook-shim.py:207-212`, `:1033-1042`, `:2074-2087`; `field-table.json:61-75`] anchors: row40
49. Any hook whose text names `AGENT_ID` or reads `.agent_id` must be listed in `AGENT_FIELD_READERS`, whose agent-keyed entries must equal `AGENT_KEYED_HOOK_SCRIPTS`. [verified: `test_cursor_adapter_gates_twin_runs.py:62-80`, `:138-147`] anchors: row40
50. The Cursor adapter delivers PostToolUse Read informational arms and PreToolUse Bash gate arms, but no Bash gate keyed on Read credit, and `require-routing-read.sh`'s delivered arm gates Agent. Cursor's sessionStart always carries source `startup`, so no compact-matcher arm fires under it. [verified: `test_cursor_adapter_gate_matrix_arms.py:100-102`, `:109`, `:132`; `field-table.json:81-85`; `docs/cursor-adapter.md:130`] anchors: row29
51. What a Cursor whole-file Read's `tool_output` holds. [unverified: `field-table.json:67` records the field as an observed string, not its content for a Read] Phase 0's Cursor step. anchors: row40, row41
52. `core.py`'s sandbox list names directories that agent-run consumers write, and no agent-run consumer writes the credit directory. [verified: `cursor_adapter/core.py:78-81`] anchors: row40
53. `test_require_code_review.py:233-250` reads the HOOK_TEST_FIXTURE marker-write block from `code-review/SKILL.md`, and `test_hook_alignment.py:442-460` pins that file's `### Round-cap architect consult` heading. [verified: both ranges] anchors: row27
54. Readers of moved `code-review` content outside the citation list: `skill-fidelity-reviewer.md:58,102`, `helpers.py:257-259`, `evals/run_skill_evals.py:870-905` with `evals/README.md`, `plan-review/REFERENCES.md:48,59`, and the scans over `_all_skill_md_paths()` and `_all_skill_md_files()`. [unverified: reported by the backend review's `git grep`; only the `helpers.py:257` definition and the eleven files calling those two helpers were re-checked here] anchors: root
55. The cumulative pass and the `/review-pr` pass invoke `/code-review` unrouted, so their appends and closing writes come from the main session. [verified: `ready-for-review/SKILL.md:91`; `review-pr/SKILL.md:86`] anchors: row39
56. With routing on, the main session logs the engineer's answer to an orchestrator `HALT:` entry as a ledger row before running `/code-review` inline. [verified: `subagent-delegation/SKILL.md:215`] anchors: row9
57. A row recording an engineer's answer to a stop carries `--stop`, and `--decided-by` is accepted only on SETTLED, or as `carry` on DEFER. [verified: `code-review/SKILL.md:450-451`; `_review-ledger-lib.sh:232-244`] anchors: row56
58. `/review-pr` posts only after the human explicitly approves the exact body. [verified: `review-pr/SKILL.md:178`] anchors: row31
59. `skill-management` is at 6.0.0, `marketplace.json` carries no version field, and the plugin ships no copy of `check-skill-length.sh`'s regex. [verified: `plugins/skill-management/.claude-plugin/plugin.json:4`; Grep of `"version"` over `.claude-plugin/marketplace.json`, 0 matches; Grep of `check-skill-length` over `plugins/skill-management/`, 0 matches] anchors: row36
60. `require-skill-review.sh` gates `plan-review/ROUTING.md` through its own pathspec, with its own disarm and no frontmatter check. [verified: `plugins/skill-management/hooks/require-skill-review.sh:201-246`] anchors: row24, row36
61. `PostCompact` is a hook event, and an earlier measurement of a subagent's own compaction was recorded inconclusive. [verified: `docs/precompact-hook-behavior.md:1`, `:401`] anchors: root
62. The phase 0 harness can drive `/clear`, a resume, and a subagent past its own compaction threshold within an engineer-set cap. [unverified] A step it cannot drive reports inconclusive. anchors: row3, row61
63. `docs/hooks.md` § "Gate deadlock recovery" already gives the refresh step for a stowed skill-review half newer than the plugin. [verified: `docs/hooks.md:613`] anchors: row36
64. Whether a `settings.json` `if` pattern on a Bash hook matches the `cd`-led, chained and wrapper command shapes the gate's own matcher handles. [unverified: no test here exercises the harness's `if` matching] anchors: root
65. The architect decides whether the gate denies or allows a table-present gated action whose payload has a missing or invalid `session_id` or an invalid `agent_id`. [engineer-verified: "Ask the architect"] anchors: root, row37, row42
66. A gate whose state grants an exception to a standing deny withholds the exception on a missing or unusable session id, and a gate whose state turns enforcement on allows. [verified: `require-routing-read.sh:39-54`; `require-respond-pr.sh:113-115`] anchors: row65
67. Existing hooks treat an empty `agent_id` as absent: every agent bar except the roster bar keys on a non-empty `.agent_id`. [verified: `enforce-marker-script-shape.sh:15-20`] anchors: row65
68. Phase 0 runs as two separately capped runs with a pinned model, the subagent-compaction step in the second. [engineer-verified: "Two runs, model pinned (Recommended)"] anchors: row2, row3
69. The session's reading of that option: a small-window model, the projected filler tokens printed before launch, and the engineer stating each run's cap and timeout before anything runs. [unverified: the dispatching session's option description, relayed as its proposal] anchors: row68 — superseded by row93: the small-window model is run 2's only — superseded by row81: the engineer stated each run's cap and timeout
70. A new gate registers every handler with `"onFailure": "block"` and ends its script with a column-0 `exit 0`, and under `onFailure` a gate that times out blocks the call. [verified: `docs/hooks.md:198`, `:523`] anchors: root
71. The harness's default hook timeout, and that a `timeout` value counts seconds. [unverified: no PreToolUse gate in `settings.json` sets a `timeout`, and no file read here states the default; the two 20-second entries are `send-back-skipped-self-review.sh`'s at `settings.json:264-267` and `:588-591`] anchors: row70 — superseded by row92: "no file read here states the default" is obsolete
72. `_lib_command_invokes_tool_subcmd` strips shell quotes, splits at `;`, `&&`, `||`, `|`, `$(` and backtick, and returns at the first matching fragment, so it reports whether a kind occurs, not how often or where. [verified: `_lib.sh:2700-2705`, `:3099-3117`] anchors: row45
73. `review-ledger.sh append` takes a value after each of sixteen flags, `--finding` and `--stop` among them, and three flags take none. A repeated flag keeps its last value, except `--reviewer`, which accumulates, and an unknown argument exits 2. [verified: `review-ledger.sh:500`, `:513-539`] anchors: row57
74. `_all_skill_md_files()` spans the stowed, project-layer and plugin skill roots, and `_all_skill_md_paths()` the stowed and plugin roots. The citation, URL-placement and forked-skills scans call the first. `test_skills.py`, `test_per_account_path_contracts.py`, `test_review_dispatch_contracts.py`, `test_ready_for_review_skill.py` and `test_review_scope_rules.py` call the second. `test_forked_skills.py` reads only frontmatter. [verified: `_skill_md_helpers.py:64-69`, `:195-210`; Grep of both names over `claude-skills/skills/tests/`; `test_forked_skills.py:34-39`] anchors: row54
75. Whether the harness drops an older Read result from context by a route other than compaction. [unverified: the platform review reports 0 repo hits for `microcompact`, `tool result content cleared` and `clear_tool_uses`; not re-run here] Phase 0 probe G. anchors: row16 — superseded by row95: the question, which row 95 restates against the events M3 clears credit on
76. What a `--fork-session` resume's first Read of an already-read part returns. [unverified] Phase 0 probe E. anchors: row16 — superseded by row97: the question, which row 97 restates with whether the fork takes a new session id
77. Whether a PreToolUse deny reason of part size reaches the model whole. [unverified: the backend review could not find a hook-output cap in this tree] Phase 0 probe F. anchors: row19 — superseded by row87: "Phase 0 probe F" is obsolete, because F no longer carries a part-sized reason
78. Hook payloads captured on the owner's machine carry `cwd`, `transcript_path`, Cursor's `workspace_roots` and the config-dir path, which the repo `CLAUDE.md` bars from commits. [unverified: reported by the platform and backend reviews, citing `field-table.json:2,7`; not re-read here] anchors: row51
79. In-session, the length ratchet denies a commit that makes an over-cap file longer, and `git revert --continue` reaches the commit gates. [unverified: the ratchet predicate at `_lib.sh:3132-3134` was re-read; `_lib.sh:2945` and `require-code-review.sh:87` are reported by the platform review, not re-read] anchors: root
80. Whether a Cursor ranged Read reaches the recorder with `offset` or `limit`. [unverified: the ciso review reports the shim passes both through for Read at `hook-shim.py:1208-1209`, but no Cursor ranged Read has been captured, and `_cursor_payloads.py`'s Read builder carries `file_path` alone per the sdet review] Phase 0's Cursor step. anchors: row51
81. Phase 0's caps and timeouts stand: run 1 runs with `--budget-cap-usd 8 --timeout-s 1800`, and run 2 with `--budget-cap-usd 5 --timeout-s 1800`. Each run may be re-run once at the same cap when a decisive probe (B, C, D, E's fork, G or H) is inconclusive for a fixable reason. [engineer-verified: "Yes I approve and yes you can rerun"] anchors: row3, row68
82. Run 1 runs `--model claude-sonnet-5-5` and run 2 `--model claude-haiku-4-5-20251001`. Run 2's subagent must cross its own automatic compaction within its cap, so it needs a small window. Run 1 compacts by hand, so its window does not matter, and its many ordered steps favor the stronger model. [unverified: the architect's recommendation; row 81's quote does not cover it] The repo lists Haiku 4.5 at a 200,000-token window, and an unlisted id such as `claude-sonnet-5-5` takes its 1,000,000-token default. [verified: `claude/.claude/scripts/transcript_analysis/pricing.py:161-168`, `:193-205`] anchors: row68, row69 — superseded by row93: "[unverified: the architect's recommendation; row 81's quote does not cover it]" is obsolete
83. An `--agents` entry whose `model` is `inherit`, dispatched by name with no `model` parameter, runs the subagent on the session's `--model`. [unverified] The ambient `CLAUDE.md` can make a dispatcher pass an explicit model parameter, which overrides an `--agents` pin, and `CLAUDE_CODE_SUBAGENT_MODEL` overrides every resolution step. [verified: `evals/measure_subagent_model_resolution.py:183-196`, `:627-633`] Phase 0 checks the sidechain's `message.model` on every run. anchors: row68
84. `pricing._context_at_turn` sums an assistant turn's input, cache-read and cache-write tokens, the context resident at that turn. [verified: `pricing.py:321-331`] A drop between consecutive turns of one context with no compaction between means content left the context. [unverified: thinking-block handling or other accounting could also lower it, so a drop smaller than one filler file is inconclusive] anchors: row75 — superseded by row96: "a drop smaller than one filler file is inconclusive" is obsolete, because row 96 bounds what stripping thinking can remove
85. Claude Code compacts a context automatically before it passes the model's window, reportedly near 83.5% of it. [unverified: community-reported at `README.md:514`] Run 2's filler list passes the window, so any trigger below it is crossed. anchors: row62
86. A `result` record's `total_cost_usd` is cumulative within one launch. [verified: `evals/measure_skill_reinjection.py:27-28`, citing the vendor's cost-tracking docs] Whether a resumed or forked launch's figure also counts earlier launches is unverified, so the harness charges each launch its own last figure, which overcounts the run's spend if the figure spans launches. [unverified] anchors: row3, row81 — superseded by row100: "the harness charges each launch its own last figure" is obsolete, because row 100 charges the larger of two figures
87. Probe A, F's part-sized deny reason, G, and E's resume and fork launches change no mechanism, so phase 0 drops them. At 711e3098, A's outcome changed nothing, F's reason fed one design-record sentence, and G's *drop* and E's fork stub each added one known-gap line, which the gate header now carries unconditionally. E's resume leg fed a matcher change that row 88 settles without a run. [verified: this plan's M9 outcome list at 711e3098] anchors: row2, row68 — superseded by row94: dropping G and E's resume and fork legs, and the gate header carrying their known-gap lines unconditionally, are obsolete; probe A and F's part-sized deny reason stay dropped
88. A `--resume` keeps the session id [verified: `docs/design-decisions/worktree-lock-session-id.md:18`, citing the vendor's hooks reference], and the resumed session's restored conversation holds the Read results it held when it ended, so its credit stays valid. A conversation that compacted before it ended is restored compacted, and that compaction already cleared its credit. [unverified: what a resumed conversation restores was not measured] anchors: row16
89. Each phase 0 run is one launch, with `/compact` and `/clear` as turns of its stream-json input, as the existing harness sends `/compact`. [verified: `evals/measure_skill_reinjection.py:24-25`, `:145-153`] Whether `/clear` runs as such a turn stays row 62's open question. anchors: row3, row62, row81, row86 — superseded by row100: "Each phase 0 run is one launch" is obsolete, because each leg runs its own launches
90. `--autocompact 100000` moved a main session's automatic compaction below its window in this repo's headless spike. [verified: `docs/precompact-hook-behavior.md:31`, `:231`, `:318`] Whether the installed CLI still lists the flag is unverified, because `claude --help` was not run. Whether it reaches a subagent's own compaction is unmeasured, because the spike's subagent trials stayed under 100,000 tokens. [verified: `docs/precompact-hook-behavior.md:64-66`] anchors: row62, row82
91. Hexadecimal text tokenizes at no more than 6 characters per token, so a list projected at 150% of the window by dividing characters by 4 holds at least the window's worth of tokens. [unverified: the run report's per-file `_context_at_turn` change measures it] anchors: row85 — superseded by row110: the characters-divided-by-4 projection this row bounds no longer sizes a list
92. The vendor's hooks reference gives the hook `timeout` field's default as 600 s. [verified: `docs/hooks.md:584`, citing the reference's "Common fields" table, fetched 2026-10-17] Whether the harness enforces a configured value is unverified, as `docs/hooks.md:551` records. anchors: row70, row71
93. Run 1 runs `--model claude-sonnet-5-5` and run 2 runs `--model claude-haiku-4-5-20251001`. [engineer-verified: "Two models (Recommended)"] anchors: root, row68
94. Phase 0 measures the three gaps the session listed: a Read result evicted from context without a compaction, a forked session's first Read of a part its parent read, and whether a resumed session keeps credit over Read results it still holds. [engineer-verified: "I would like to assess these gaps with a probe."] anchors: root, row2
95. Whether text leaves a context with no `compact_boundary` and no `SessionStart` naming that context, so credit would outlive the text. [unverified: the platform review reports 0 repo hits for `microcompact`, `tool result content cleared` and `clear_tool_uses`; not re-run here] Phase 0 probe G. anchors: row16, row94
96. `pricing._context_at_turn` sums an assistant turn's input, cache-read and cache-write tokens, the context resident at that turn. [verified: `pricing.py:321-331`] A turn's `output_tokens` include its thinking tokens, so stripping earlier thinking blocks lowers a later turn's context by at most the summed `output_tokens` of the turns that carried them. [unverified: vendor usage accounting, not read here] anchors: row95
97. What a forked session's first Read of a part its parent read returns, and whether the fork takes a new session id. [unverified] Phase 0 E's fork leg. anchors: row16, row94
98. Whether a resumed session's restored conversation holds the Read results its kept credit covers. [unverified] Phase 0 E's resume leg tests row 88's assumption. anchors: row88, row94
99. `--resume <id>`, alone or with `--fork-session`, runs under `-p` with stream-json input, and the CLI may refuse `--session-id` beside `--resume`. [unverified: the backend review's reading of the CLI reference; `claude --help` was not run] A resuming or forking launch therefore passes no `--session-id` and takes its id from its stream's `init` record. anchors: row97, row98 — superseded by row118: "[unverified: the backend review's reading of the CLI reference; `claude --help` was not run]" is obsolete for the `-p`, `--resume` and `--fork-session` argv, which has repo precedent; only stream-json input under `--resume` stays unverified
100. A `result` record's `total_cost_usd` is cumulative within one launch. [verified: `evals/measure_skill_reinjection.py:27-28`, citing the vendor's cost-tracking docs] Whether a resumed or forked launch's figure also counts earlier launches, and whether any launch's figure counts a sidechain, is unverified, so each launch is charged the larger of its own last figure and its transcript-priced spend. [unverified] anchors: row81, row86
101. A hook's wall-clock time and a transcript record's `timestamp` come from the same machine clock, so they order logger events among a context's turns. [unverified: the backend review reports the transcript's `timestamp` field and that hook payloads carry none; neither re-read here] anchors: row95
102. Run 1 projects under $2 and run 2 at about $2.50 to $3, each under its row 81 cap. Run 2's two pressure legs each push about 300,000 projected tokens through a 200,000-token window and compact about twice. [unverified: the characters-divided-by-4 projection (row 91), the system prompt's size, the cache-write tier and the compaction request's cache hits were not measured] Haiku 4.5's base input rate is $1 and Sonnet 5.5's $2 per million tokens, with cache reads at 0.1 and 0.05 of base, cache writes at 1.25 or 2 and output at 5. [verified: `pricing.py:31-34`, `:46`, `:97`, `:102`] anchors: row81, row93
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
114. The `/code-review` duty covers the scratch kit. `CLAUDE.md` requires `/code-review` after writing or modifying code, and for a spike its terminal act is the presentation. No clause exempts code that stays uncommitted. `/code-review` takes its changed files "from context, git diff, or the conversation", so it can review files outside the repository. A throwaway probe harness whose findings alone are committed is a spike in this repo's own record. [verified: `claude/.claude/CLAUDE.md:137`; `claude-skills/skills/code-review/SKILL.md:11`; `docs/precompact-hook-behavior.md:1`, `:3`] M9 moves the review before the first paid launch, earlier than that terminal act, because a kit defect spends money. anchors: row112
115. A context that holds a Read result can reply with a labeled nonce line's value from it with no tool call, and a context that does not hold it cannot produce that value, so a correct reply witnesses that the conversation held the Read. [unverified] The seed's own recall is the positive control for the first half, and a random nonce cannot be guessed. anchors: row97, row98
116. The repo names one environment variable that moves automatic compaction, `CLAUDE_AUTOCOMPACT_PCT_OVERRIDE`, as community-reported. [verified: `README.md:514`; Grep of `AUTOCOMPACT|DISABLE_AUTO_COMPACT|DISABLE_COMPACT` outside `.claude/plans/`, 1 match] Whether other variables move or disable it is unverified, so the launch script refuses any set variable whose name contains `COMPACT`. anchors: row85, row90
117. The $8 and $5 caps apply per attempt, so with one re-run each the worst case is about $26 plus overshoot. [engineer-verified: "Per attempt (Recommended)"] anchors: root
118. `run_skill_evals.py` builds `claude -p <query> --output-format stream-json --verbose --include-partial-messages --model <model> --resume <id> --fork-session` for a warm sample, with no `--session-id`, after priming that session with `--session-id`. [verified: `evals/run_skill_evals.py:721-730`, `:758-764`; `evals/README.md:266`] That call passes its query as an argument, so whether `--resume` accepts `--input-format stream-json` stays unverified, and a refusal is a launch defect the re-run rule covers. [unverified] anchors: row99
119. Row 112's quote is an option label, so its tag does not cover the reading protocol its claim states: the session reading raw captures against M9's witness checklist, a blind subagent re-deriving each verdict, and disagreements going to the engineer. That protocol is M9's own design. [unverified: no engineer quote covering the reading protocol was relayed to this revision] anchors: row112

## Critical files

**Phase 0.** The probe kit is not committed and lives outside the repository. M9 states how the session builds, runs, re-runs and reads it (row 112). Nothing captured is committed, and no repository file changes for the kit. Phase 0's one committed file:
- `docs/skill-part-loading-behavior.md` (new): the findings M9 lists, beside `docs/precompact-hook-behavior.md`.
- Reuse, which the kit and the readers import or call from the checkout without editing it:
  - from `evals/measure_skill_reinjection.py`:
    - `build_run_command`, with `--model` and `--agents` appended to its list rather than edited, and its `--session-id` pair replaced for a resuming or forking launch;
    - the launch and stream handling. The kit calls `_run_claude_to_completion` with each launch's own argv, the call `_launch` makes;
    - `RunFields.last_cost_is_the_runs_cost`;
    - `copies_after_last_boundary`, for B's attachment witness;
  - from `evals/review_bench/runner.py`: `wait_for_session_flush`, as `measure_skill_reinjection.py:591` calls it, with `requires_subagent_sidecar=True` for a launch that dispatches a subagent;
  - from `evals/measure_subagent_model_resolution.py`:
    - `route_termination_signals_to_keyboard_interrupt`, installed before any launch as `measure_skill_reinjection.py:650` installs it;
    - the `--agents` override shape (`:285-300`);
    - the no-`model`-parameter dispatch line (`:193-196`);
    - `abort_if_subagent_model_env_set`;
    - `parse_subagent_dispatches`, for the sidechain's agent type and `message.model`;
  - from `claude/.claude/scripts/transcript_analysis/`:
    - `session_pricing.price_sessions_by_utc_day`, for each launch's transcript figure;
    - `pricing`'s `_context_at_turn`, `dedup_turns_by_request_id` and `_context_window_for_model`;
  - `_lib_valid_session_id_component` from `_lib.sh`, called through a subprocess with each id as a positional argument.

**Phase 1, dispatch 1a: the mechanism.**
- `claude/.claude/hooks/track-skill-part-reads.sh` (new)
- `claude/.claude/hooks/require-skill-part-read.sh` (new)
- `claude/.claude/scripts/skill_parts.py` (new)
- `claude/.claude/tests/skill_part_probe_records.py` (new): Claude Code's and Cursor's hook payloads in the shapes `docs/skill-part-loading-behavior.md` records, which the M9 revision cites, every value synthetic. The recorder, gate and round-trip suites import it.
  - It holds distinct valid ids for a main context, a subagent, a sibling subagent and a fork, and invalid ones: a non-ASCII letter, a non-ASCII digit, `.`, `/`, a space and empty.
  - A test in `test_track_skill_part_reads.py` fails when this module or `docs/skill-part-loading-behavior.md` contains `/Users/`, `/home/`, `claude-accounts` or an `@`. The module holds data only, so no decorator trips the `@`.
- `claude/.claude/scripts/select-tests.py` and `claude/.claude/scripts/tests/test_select_tests.py`: a row mapping the fixture module to `HOOKS_TESTS_DIR`, as `CONFIG_ROWS_MODULE`'s row at `select-tests.py:953` maps its module, so an edit to the module selects the suites that import it
- `claude/.claude/hooks/tests/test_track_skill_part_reads.py` (new)
- `claude/.claude/hooks/tests/test_require_skill_part_read.py` (new)
- `claude/.claude/hooks/tests/test_skill_part_round_trip.py` (new)
- `claude/.claude/scripts/tests/test_skill_parts.py` (new)
- `claude/.claude/tests/helpers.py`: one builder that spells out the credit-directory layout, and one that builds a config dir whose `skills` directory is a symlink, as the stow layout gives, both imported by the recorder, gate and round-trip suites
- `claude/.claude/settings.json`
- `docs/hooks.md`: two hook entries, the tier row and counts
- `README.md`: the hook gate table
- `.gitignore`: `claude/.claude/.skill-part-reads.d/`
- `claude/.claude/scripts/transcript_analysis/denials.py`, and `claude/.claude/scripts/tests/test_transcript_denials.py` if it pins the label list
- Cursor: `claude/.claude/scripts/cursor-adapter/hook-shim.py` (M8), `claude/.claude/scripts/tests/test_cursor_adapter_gates_twin_runs.py` (`AGENT_FIELD_READERS`), `claude/.claude/hooks/tests/test_cursor_adapter_gate_matrix_arms.py`, `claude/.claude/scripts/cursor-adapter/parity-exceptions.json`, `docs/cursor-adapter.md`
- `docs/design-decisions/gated-skill-parts.md` (new)
- `CHANGELOG.md`
- Reuse: `_lib_parse_tool_input_or_deny`, `_lib_valid_session_id_component`, `_lib_config_dir`, `_lib_command_invokes_tool_subcmd` and `_lib_capped` from `_lib.sh`; `log-routing-read.sh` and `require-routing-read.sh` as structural templates; `restore-session-state-on-compact.sh` for the compact self-filter and the hook-to-Python call; `_cursor_payloads.py` for Cursor-shaped payloads.

**Phase 1, dispatch 1b: parts as a skill-file class.** Runs after 1a, because its docs cite 1a's design record and hook names.
- `claude/.claude/hooks/check-skill-length.sh`, `claude/.claude/hooks/tests/test_check_skill_length.py`
- `plugins/skill-management/hooks/require-skill-review.sh`, `plugins/skill-management/skills/skill-review/SKILL.md`, `plugins/skill-management/.claude-plugin/plugin.json`
- `claude/.claude/scripts/marker.sh`, `claude/.claude/hooks/tests/test_require_skill_review.py`, `claude/.claude/hooks/tests/test_marker_script.py`
- `claude/.claude/scripts/select-tests.py`, `claude/.claude/scripts/tests/test_select_tests.py`
- `claude-skills/skills/tests/_skill_md_helpers.py` (`_all_skill_runtime_files()`, `_all_skill_runtime_paths()`), `claude-skills/skills/tests/test_skill_parts_manifest.py` (new)
- The scans that move onto them: `claude-skills/skills/tests/test_skill_citation_grammar.py`, `test_skill_url_placement.py`, `test_per_account_path_contracts.py`, `test_skills.py`, `test_review_dispatch_contracts.py`, `test_ready_for_review_skill.py`, `test_review_scope_rules.py`
- `docs/skills.md`, `.claude/rules/skill-and-agent-self-review.md`, `docs/design-decisions/no-shared-skill-partials.md`
- `docs/design-decisions/skill-character-cap-for-compaction-reinjection.md`, a supersession note only if phase 0 measured row 15

**Phase 2**, one `code-writer` dispatch, because the move, the re-points and the tests share one section-to-part map.
- `claude-skills/skills/code-review/SKILL.md`
- `claude-skills/skills/code-review/parts/CHECKLIST.md`, `DOMAINS.md`, `SPAWNING.md`, `CHANGE_TYPES.md`, `LEDGER.md`, `ROUND_CAP.md`, `DISPOSITION.md`, `DEFER_AND_CHALLENGE.md` (all new)
- Citations: `claude-skills/skills/ready-for-review/SKILL.md`, `claude-skills/skills/review-pr/SKILL.md`, `claude-skills/skills/review-pr/REFERENCES.md`, `claude-skills/skills/plan-review/REFERENCES.md`, `claude-skills/skills/subagent-delegation/SKILL.md`, `claude/.claude/agents/review-orchestrator.md`, `claude/.claude/agents/skill-fidelity-reviewer.md`, `claude/.claude/hooks/require-architect-consult.sh`, `claude/.claude/scripts/_review-ledger-lib.sh`, `docs/hooks.md`, `docs/scripts.md`, `docs/cost-levers-considered.md`
- Readers of moved content: `claude/.claude/tests/helpers.py` (`change_type_table_rows`), `evals/run_skill_evals.py` (`extract_governing_rule`), `evals/README.md`
- `claude/.claude/tests/helpers.py` also gains the one definition of `code-review`'s expected part set per action and call site, as literals written from the seams table, imported by the manifest test and the round-trip test
- Skill-tree tests: `claude-skills/skills/tests/_skill_md_helpers.py`, `test_code_review_challenge_and_round_cap.py`, `test_code_review_disposition_rules.py`, `test_plan_architect_routing_contracts.py`, `test_review_dispatch_contracts.py`, `test_review_ledger_wiring.py`, `test_review_orchestrator_and_review_pr.py`, `test_review_scope_rules.py`, `test_convention_skills.py`, `test_doc_cross_references.py` (the non-skill resolution test), `test_skill_parts_manifest.py` (the eight-row assertion), and `test_skills.py` and `test_trigger_detector.py` where they read a moved block
- Hook and script tests: `claude/.claude/hooks/tests/_review_ledger_helpers.py`, `test_agent_roster.py`, `test_design_decision_files.py`, `test_hook_alignment.py`, `test_reconciliation_block_consistency.py`, `test_require_code_review.py`, `test_review_ledger_script.py`, `test_skill_part_round_trip.py` (the real-tree case), `test_require_architect_consult.py` if it pins the deny text, and `claude/.claude/scripts/tests/test_findings_path_suffix.py`
- `claude/.claude/scripts/select-tests.py` and `claude/.claude/scripts/tests/test_select_tests.py`, for the part paths hook and script tests now read
- Reuse: `_skill_file` and `_heading_section_text` in `_skill_md_helpers.py`, with one added helper that returns a skill's part path; `_assert_citation_resolves_to_heading` for the non-skill resolution test.

Projected diff: about 4,900 lines: phase 0 about 150, the findings doc; phase 1 about 3,250; phase 2 about 1,500, about 920 of which is text moving between `SKILL.md` and its parts. The probe kit is not committed and is not counted.

## Verification

Phase 0:
1. Before each paid run, a no-spend check that the session inspects. It is not a test suite, and nothing in it is committed.
   - The session runs the run's command from Verification 2 with `--dry-run`, which generates the temp project and runs the launch loop against a stand-in for `claude`, creating no log root under `<data>`. It checks the printout against M9:
     - each probe, filler and ballast file: its size, its three distinct labeled nonce lines, its 50-character lines and a line count under 2,000;
     - for run 2, each list projected at 150% of the window or more at the `--rise` the session passed;
     - the project's `settings.json`: the logger registered for every event M9 names, and the denier with `"onFailure": "block"` and `"timeout": 20`;
     - the `--agents` entry, each dispatch line's no-`model`-parameter and one-call-per-turn text, and the `main-pressure` step's one-Read-per-turn text;
     - the `fork-resume` turns: each Read turn's fixed-word reply text, and each recall turn's no-tool-call text and nonce label, no two launches naming the same label;
     - the run's model, cap and timeout as rows 81 and 93 set them, and each launch's argv by M9's launch rules, with no permission-bypass flag.
   - The spend rules, from two dry runs of run 1's command whose stand-in writes an `init` and a `result` record and exits 0. They run again after any kit change to the launch loop.
     - With the stand-in charging 60% of the cap per launch, the first launch's `--max-budget-usd` is the cap, the second's is 40% of it, and no third launch starts.
     - With the stand-in writing no `total_cost_usd`, no launch after the first starts.
   - The refusals, each before any launch: `CLAUDE_CODE_SUBAGENT_MODEL` set, a variable whose name contains `COMPACT` set, an `--attempt` other than 1 or 2, and a log root that already exists.
   - It pipes synthetic payloads, never captured ones, into the hooks:
     - the denier, on its probe command, takes 11 seconds, writes its completion file and denies, and it allows any other command at once;
     - the logger writes one event file into the current launch's log directory;
     - the Cursor logger mode, given three `postToolUse` Read payloads, one whose path ends in the probe file's last four components, one whose path does not and one malformed, writes one file, for the first, and exits 0 with empty stdout on all three.
   - Before run 1's first paid launch, `/code-review` covers the kit's files, and a later kit change is reviewed before that change's first paid launch (row 114).
2. Run 1, then run 2, each with the parameters the kit holds (rows 81, 93, 117). `<kit>` is the kit's directory and `<data>` the directory holding its log roots, both outside the repository. The session runs each command with the Bash tool in the background and waits for its completion notice, because a foreground call ends at 600 seconds (row 109).
   - `scripts/venv-run.sh python3 <kit>/run_probes.py --run 1 --attempt 1 --data-root <data>`
   - `scripts/venv-run.sh python3 <kit>/run_probes.py --run 2 --attempt 1 --rise <m> --data-root <data>`

   If a run ends other than by its completion notice, the session looks for any `claude -p` process whose argv carries one of the attempt's session ids, read from its launches' argv files, and ends each one it finds with SIGTERM.

   After each attempt, both of M9's readings run, the blind subagent's under the conditions M9 states. The session compares them probe by probe, and every disagreement goes to the engineer before any re-run it would decide.

   A re-run follows M9's re-run rule, with `--attempt 2` and `--legs`, such as `--legs fork-resume` for an inconclusive E fork or resume leg.
3. The engineer runs M9's Cursor step by hand from instructions the session gives, and hands the session its two payloads, which both readers read. After the runs and the Cursor step, the session:
   - reports every probe's two readings and its settled result to the engineer, with the Claude Code version, each context's observed model, each launch's two spend figures and charge, and each blind reader dispatch's reported usage;
   - writes `docs/skill-part-loading-behavior.md` as M9 states;
   - runs a one-off `grep` for `/Users/`, `/home/`, `claude-accounts` and `@` over that file and over the results it will return to `plan-architect`, and resolves every hit before the commit;
   - commits the file under Verification 4 to 6;
   - gives the engineer the paths the runs left outside the repository, to remove once the findings are committed:
     - the kit;
     - the log roots;
     - any temp project;
     - the session-store transcripts;
   - deletes none of them itself;
   - returns the results to `plan-architect` before phase 1 starts.

Every phase, before each commit:
4. `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py`.
5. `scripts/venv-run.sh ruff check claude/.claude/ claude-skills/ plugins/ evals/` and `scripts/list-shell-files.sh | xargs -0 scripts/venv-run.sh shellcheck`.
6. `/code-review` on each commit. It dispatches `skill-review` for `SKILL.md` and part edits, `claude-hook-review` for the new hooks, `plugin-semver` for `skill-management`, and `ai-instruction-and-memory-files` for the rule edit.

Phase 1:
7. The gate's tests include the inert case: with no table in any `SKILL.md`, every documented command shape of `marker.sh write` and `review-ledger.sh append` passes. That is the state phase 1 ships in.
8. The gate's tests cover:
   - a deny naming exactly the table's parts for the action and disposition, a credited part left unnamed, and a pass after credit;
   - a subagent denied on its parent's credit, the parent denied on a subagent's credit, and two sibling `agent_id`s kept apart;
   - an answer append needing only its three parts, and `marker.sh write cumulative-review` and `marker.sh write review-pr` resolving `code-review`'s table;
   - flag parsing, each case the union with no exemption unless stated:
     - an `=` form;
     - a repeated `--disposition`, while a repeated `--reviewer` is not ambiguous;
     - a missing value;
     - an unknown flag;
     - `--stop` inside a quoted `--finding` value, which needs the full ADDRESS set, not the three answer-append parts;
   - command shapes, each with its expected result:
     - `marker.sh write skill-review && marker.sh write code-review && git commit …`, and the same with the two writes swapped: denies naming the closing-write parts;
     - two appends in one command: the union of both appends' parts;
     - a staged `CLEAN` append chained with `marker.sh write code-review`: no exemption, so the closing-write parts;
     - a glued `x;marker.sh write code-review` and a glued `&&`: denies naming the closing-write parts;
     - `$(marker.sh write code-review)` bare: denies naming the closing-write parts;
     - the same inside double quotes: the union for the marker-write kind;
     - an unterminated quote, and an apostrophe in a trailing heredoc body: the union for each kind bash found;
     - an env-var prefix and a `sudo` prefix: denies naming the action's parts;
     - the tilde path, the `&& git commit` chain, and `--pass-kind` in any position: each resolves as its plain form does;
     - and on every shape above, `skill_parts.py required` exits 0;
   - the staged exemption against a real `marker.sh` in a temp git repo with a staged diff:
     - a fresh marker allows;
     - no marker denies;
     - a marker for a different diff denies;
     - a marker past the age bound denies;
     - `check` exit 2 gives no exemption;
     - staged `CLEAN` is exempt, while staged `ADDRESS` and non-staged `CLEAN` are not;
     - a leading `cd` gives no exemption;
     - a marker write is never exempt;
   - an empty `agent_id` resolving to main, and a non-empty invalid one denying with the stop-and-report text;
   - every row of M4's fail-posture table, each allow-on-failure row paired with a control that denies the same payload under valid state;
   - a table naming a missing part skipped while a second table still denies.
9. The recorder's tests cover:
   - each host's response shape from the fixture module, an empty or error response, and the recognized stub if phase 0 found one;
   - an `offset`-only, a `limit`-only and an explicit `offset: 0` Read, crediting by value as M3 states;
   - each Cursor payload in the fixture module, whole-file and ranged, with the outcome phase 0 observed;
   - the redaction scan over the fixture module and `docs/skill-part-loading-behavior.md`;
   - path validation, each refused:
     - a wrong skill;
     - `..` in either name;
     - an embedded `/`;
     - a newline;
     - a NUL;
     - a trailing slash;
     - a non-`.md` name;
     - a lowercase name;
     - a path one level deeper under `parts/`;
   - two symlink cases with opposite outcomes, built with `helpers.py`'s stow-layout builder:
     - a Read through a symlinked `skills` directory is credited;
     - a symlink at or under `.skill-part-reads.d` is refused;
   - an empty `agent_id` crediting under `main`;
   - exit 0 on every failure path, one stderr line on a failed write, and no credit written outside the session's directory;
   - several parts credited by parallel Reads in one message;
   - the compact arm:
     - `source` `compact` clears only the named context;
     - `startup`, `resume`, `clear` and a missing `source` clear nothing, unless phase 0 added `clear` or `resume` to the matcher;
     - another session's directory stays intact.
10. `test_skill_part_round_trip.py` runs the real gate on a fixture skill's table and asserts a deny, parses each part path from the deny text, feeds that exact path to the real recorder as a PostToolUse Read payload, re-runs the gate and asserts an allow. Each leg names its host:
    - Claude Code: a main and a subagent identity, using the fixture module's distinct synthetic ids, and a second identity's reads do not satisfy the first.
    - Cursor, through the shim: a main and a marked call, and each one's Read satisfies the other's gated call, the session-keyed behavior M8 documents.
11. `test_skill_parts.py` covers:
    - every grammar parse error, a marker line inside fenced code, and a quoted marker mention;
    - the `required` exit and stdout contract;
    - `clear`'s confinement and its refusal of a symlink at or under `.skill-part-reads.d`;
    - the bash and Python id validators pinned equal;
    - the value-taking flag list pinned equal to `review-ledger.sh`'s at `:500`.
12. Each new phase 1b scan passes over the real tree and fails on its seeded-violation control. The two corpus helpers pass the subset test M6 states.
13. After phase 1 merges, in one new session:
    - an ordinary Bash call, a Read of any file, `marker.sh check code-review` and a `/compact` all run with no hook error;
    - a whole Read of a throwaway file whose path ends `skills/<name>/parts/PROBE.md`, under a temp directory, creates a credit file under `<config dir>/.skill-part-reads.d/<session>/main/`;
    - a Read with `offset` and `limit` of a second such file, ending `parts/RANGED.md`, creates no credit file, unless phase 0 found a ranged Read's payload carries neither;
    - a dispatched subagent's whole Read of a third, ending `parts/SUBPROBE.md`, creates a credit file under that subagent's own context directory and none under `main/`, unless phase 0 found its Read carries no `agent_id`;
    - after `/compact`, main's credit file is gone and the subagent's stays.

    A failure here blocks phase 2's start until it is fixed.

Phase 2:
14. Before phase 2's first commit, the installed `skill-management` reads 6.1.0 (M10).
15. `LC_ALL=C tr -d '\200-\277' < <file> | wc -c` prints at most 19,000 for `SKILL.md` and for each part. The design record's context-cost figures come from this run.
16. Prose preserved, driven by the seams table, with `<base>` the merge-base SHA resolved in one Bash call. The commit message's list gives each rewritten line as an (old line, new line) pair, and each pure insertion as (none, new line).
    - For each seams row and each base range it holds, take `git show <base>:claude-skills/skills/code-review/SKILL.md | sed -n '<a>,<b>p'`, apply the list's pairs to it, and check it appears in the named part as one contiguous block, the part's ranges in base order.
    - With `LC_ALL=C` set for `sort` and `comm`, and blank lines stripped on both sides, compare the sorted base file with the sorted spine and parts, both without `-u`:
      - `comm -23` prints only old lines on the list;
      - `comm -13` prints only the list's new lines, the table, the round-order index and the new headings.
    - `ls claude-skills/skills/code-review/parts/` lists exactly the manifest's eight files.
17. `skill-review`'s behavioral-equivalence audit (item 11) covers `SKILL.md` and all eight parts. Its evidence is a byte-exact reassembly: the spine's kept ranges and the parts' ranges placed at their base line numbers, each named rewrite reverted, compared with `cmp` against the base file. Item 12's enumeration runs over the `comm -13` output from Verification 16, and hits on byte-identical moved lines are batched as one note for the PR reviewer.
18. Before merge, `test_skill_part_round_trip.py`'s real-tree case runs the gate and recorder over the branch's real spine and parts:
    - in a temp config dir whose `skills` directory is a symlink, as the stow layout gives;
    - parametrized over M4's call-site table, including a routed round whose parent logs an answer append after a `HALT:`;
    - asserting each deny names exactly the parts `helpers.py`'s literal set for that call site lists, not a set parsed from the shipped table;
    - feeding the recorder each real part's own content in each host's response shape from the fixture module, so every shipped part is shown to credit.
19. The manifest test asserts:
    - `code-review/SKILL.md` parses to exactly eight rows whose action sets equal `helpers.py`'s literal sets;
    - `_all_skill_runtime_paths()` and `_all_skill_runtime_files()` each return the eight parts;
    - the round-order index keeps the order the seams section states: the ledger-append entry before the fix-dispatch and findings-persistence entries, and the CONSULT-row entry before the spawn-retry entry;
    - the gate, run against the real tree, denies a bare `marker.sh write code-review`.
20. A repo-wide `git grep` for every moved heading, every moved anchor name and `code-review/SKILL.md`, outside `.claude/plans/`, `docs/design-decisions/` and `CHANGELOG.md`. Each hit is re-pointed, cites a kept section, or is listed in the PR body.
21. After merge, the plugin refresh, and README § "Updating after git pull", in a session started after both phases: `ls ~/.claude/skills/code-review/parts/` lists the eight parts (row 33). Then, with a small staged change, run `/code-review` and confirm:
    - an append made before the parts are read is denied, with every missing part named;
    - whole-file Reads let it pass;
    - after `/compact`, the next gated call is denied again;
    - a Step 0.1 short-circuit passes with no part read;
    - with `review_orchestrator_routing` on, one routed round passes.

    A small staged change raises no `HALT:`, so the parent's answer append after one is not exercised live, and Verification 18 is its only coverage.

## Out of scope

- The other six over-cap skills: `plan-review`, `review-pr`, `ready-for-review`, `plan-it`, `handoff` and `review-loop-cost-audit`. Each gets its own plan after this pattern proves itself on `code-review` (row 1).
- Moving `plan-review/ROUTING.md`'s hard-coded gate onto the manifest. That belongs to `plan-review`'s own plan.
- Gated-action kinds beyond marker writes and ledger appends, such as Agent spawns or plan-file writes. `plan-it`, `handoff` and `review-loop-cost-audit` have neither action, so their plans add the kind each needs.
- Parts for plugin skills under `plugins/*/skills/` and for project-layer skills. No consumer needs them yet.
- Shortening or rewording `code-review`'s prose beyond what a file boundary breaks and the two added sentences (row 4).
- Forcing the agent to apply what it read. No hook can observe that; review rounds and `skill-review` cover it.
- A kill switch and a `docs/hooks.md` deadlock-recovery entry for the gate (row 37). The design record's Liveness section holds the recovery text (M5).
- Evicting credit directories. Growth is bounded by one empty file per part per context, and the design record records it as accepted (M3).
- Measuring whether a part-sized deny reason arrives whole, or what a nested Skill call returns. Neither outcome changes a mechanism or leaves a gap: the recorder stays whatever a deny reason carries, and A3 is rejected on weight whatever a Skill call returns (row 87).
- Driving a main context on a 1,000,000-token window to its compaction for G. It would push run 1 past its $8 cap, so G's largest context is run 2's 200,000-token window, and M4's eviction line keeps naming larger contexts (row 104).
- Committing the probe kit, tests for it, or a `select-tests.py` or `evals/README.md` entry for it (row 112). The findings doc records the method, so a later re-measurement rebuilds the kit from it.
- Committing captured hook payloads or transcript records. Phase 1's fixtures copy their shapes with synthetic values (M9).
- A committed record of the probe runs' spend. Each launch's figures go to the engineer with the results, and the findings doc carries none.
- A projected-dollar figure in the `--dry-run` printout. Lists are sized from a measured rise, so the printed token projection is measured, and each launch's `--max-budget-usd` bounds spend whatever a projection says (M9).
- A probe of whether the harness enforces a hook's `timeout`, beyond F's 11-second check. Its result would change no choice, because no other bound exists to fall back to (row 92).
- A pinned content hash per part to catch a later silent deletion. A later edit to a part passes through `skill-review`'s item 11 once phase 1b's pathspec covers parts, so the hash would duplicate that gate.
- A `_lib.sh` helper that counts gated invocations per kind, which would close the residual of `bash -c` text beside a located invocation of the same kind. `_lib.sh` is shared by every gate, the residual needs a shape a cooperative agent does not emit, and the gate header lists it (M4).
- Closing or re-scoping issue #1686. M6 retargets `docs/skills.md:177`'s clause naming it to the new design record. The issue was not read, so whether this plan supersedes it is the engineer's call when the PR is described.
