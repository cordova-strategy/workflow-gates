# Stop review rounds from re-raising the same findings

## Context

Goal: stop plan and code review rounds from spending a reviewer dispatch on a finding an earlier round already answered, on a review that by its own scope rule can only return nothing, or on a PR title the branch name happened to produce.

Ask: "C: plan-only spawn", "D: PR title via preflight", "A rebuilt: marker + dedupe" — labels the engineer selected in answer to "Which changes go in this workflow-gates PR?"

In a recent multi-round plan review on another repository, the same finding came back round after round. Three groups of causes are in scope here, one per selected label (A, C, D in order):

- A ledger row whose non-quote text a later row made obsolete was flagged as stale in every round. Nothing in the ledger grammar marks a row as superseded, so each reviewer had to re-judge it. Separately, one decision for the engineer was raised by several parallel reviewers at different plan sites, and `plan-review/ROUTING.md` § "Reconciliation" merges findings only on the same `file:line` and root cause.
- `/ready-for-review`'s cumulative `/code-review` pass on a diff holding only a plan spawned `comment-discipline-reviewer`. The `code-review` Change-type row matched, but the agent's own Scope puts a `.claude/plans/` file in a diff out of scope, so it returned "No findings" by contract.
- `/ready-for-review` step 8 opens the PR with the title `pr-create-preflight.py` derives from the branch name, and no step writes a descriptive one.

Intended outcome: a superseded ledger row carries an in-place marker reviewers honour, same-decision findings are relayed once, the comment-discipline spawn skips a diff whose only prose is a plan, and the PR title describes the change while still passing the preflight's sink rule.

## Approach

Three independent changes, one per selected label:

- A, ledger marker and same-decision entries:
  - A ledger row that a later row made obsolete ends with an in-place marker, ` — superseded by row<N>: <what is obsolete>`. Plan-review domain reviewers give the marked text no finding, in every round.
  - The session's snapshot of `[engineer-verified` rows counts a marker added to one, unless row N is a later row carrying an `[engineer-verified: "<quote>"]` tag.
  - `/plan-review` alone renders findings that ask the engineer one decision from different plan sites as one entry.
- C, plan files out of the diff-based comment-discipline arms:
  - A plan file under `.claude/plans/` no longer matches `/code-review`'s comment-discipline row.
  - A plan file directly under the repository root's `.claude/plans/` gets its own row in `code-writer`'s self-review table, naming no prose reviewer, and step 5's read rules exempt it. The evaluator drops it from both the prose floor and the R2 catch-all.
- D, descriptive PR title: `/ready-for-review` step 8 writes a one-line summary and passes it to `pr-create-preflight.py create` as an optional third word, single-quoted with any embedded `'` written as `'\''`. The script prepends the branch's `<TICKET-ID>: `, applies its existing 70-character cut to the whole title and holds the result to its existing sink rule.

**`/plan-review`'s own `comment-discipline-reviewer` spawn is untouched.** `plan-review/ROUTING.md` § "Reviewer roles" (lines 37-42) still spawns it with `plan_path:` on every round that reaches Step 5, and `comment-discipline-reviewer.md` lines 60-65 still review that plan as a whole before approval. C removes only the arms that judge a plan file inside a diff, where the agent's Scope (line 69) already puts a `.claude/plans/` file out of its lane. This plan edits neither ROUTING.md lines 37-42 nor the agent file.

**Apply the same-decision rule in `/plan-review` only.** The rule lives in `plan-review/SKILL.md` § "Output format", next to line 262, which already governs how folded entries render and count. Both § "Reconciliation" blocks stay byte-for-byte as they are, because `test_reconciliation_block_consistency.py` holds them identical. `/code-review` appends one review-ledger row per finding with one `--source` (`code-review/SKILL.md` lines 441-446) and routes a finding by its site's settled verdicts and site count (line 388). An entry folded from several sites has no single site, so it would collapse rows the site count reads. `/plan-review` writes no review-ledger rows, so a folded entry there costs nothing downstream. The engineer left this placement to the architect by selecting "Ask the architect" (row 8).

**Add no line to a file at its line cap.** `plan-it/SKILL.md` and `ready-for-review/SKILL.md` are at their 200-line caps, and `code-review/SKILL.md` is at its 550-line cap (row 7). Each addition fits as follows:

- Step 8's additions stay inside line 150's paragraph.
- The code-review addition stays inside line 298's table cell.
- The plan-it line 102 edit stays inside its line.
- plan-it's new bullet is one line, paid for by moving one pointer.

A — ledger marker and same-decision entries:

- `plan-it/SKILL.md` gets three edits and ends at 199 lines. Every other line, the **Engineer answers.** paragraph and its bullets included, stays byte-identical.
  - Move line 148's pointer into line 134's lead-in as a parenthetical, then delete line 148 and the blank line before it. Line 134 becomes the first fence below.
  - Add the **Superseded rows.** bullet, written as one line, as a new top-level bullet in the **Assumption ledger.** list after the tag bullets. Its text is the second fence below.
  - In line 102, replace the two sentences that start "Also keep each ledger row carrying" and "After the round's last return" with the third fence below. The rest of line 102 stays as it is.

```text
**Assumption ledger.** The Approach section carries a structured ledger — recording what was checked and what wasn't, so a later revision can be diffed against it instead of silently drifting from a fact the session already established (`plan-it/REFERENCES.md` has a worked example and the full grammar rationale):
```

```text
- **Superseded rows.** When a later row N makes part of an earlier row's text obsolete, mark the earlier row instead of rewriting or deleting it: leave its text, tag and `anchors:` list as they stand, and end the row with ` — superseded by row<N>: <what is obsolete>`. Name an `[engineer-verified: "<quote>"]` row's quoted content, or any part of a bare `[engineer-verified]` row's claim, as obsolete only when row N carries its own `[engineer-verified: "<quote>"]` covering the change. Otherwise the contradiction pauses and asks, as the tag rules above say.
```

```text
Also keep each ledger row carrying `[engineer-verified`, from its number through its `anchors:` list and any **Superseded rows.** marker after it, as it stood before the round's first review-findings dispatch. After the round's last return, ask the engineer about any such row removed or changed since then that no answer-block line settles, unless its only change is an added marker whose row N is numbered higher than that row and carries an `[engineer-verified: "<quote>"]` tag, and about any added `[engineer-verified` tag with no quote to check.
```

- `plan-it/REFERENCES.md` § "Grammar" gains the fence line below in its grammar block, and two sentences after the block:
  - The marker trails the `anchors:` list, so the row's claim, tag and anchors stay byte-identical and a later diff shows only the appended marker.
  - Step 5's snapshot of an `[engineer-verified` row still covers the marker, because that text comparison does not rest on a reviewer's judgment.

```text
Row 5 [assumption]: <claim> [verified: <source>] — anchors: row1 — superseded by row<N>: <what is obsolete>
```

- `plan-review/ROUTING.md` § "Ledger cross-check" gains the paragraph below, after line 81. Line 81 and the rest of the file stay unchanged. Line 55 already copies the Ledger cross-check wording into each domain reviewer's prompt, and the paragraph also carries its own every-round copy instruction (row 30).

```text
In every round, a first review included, when a ledger row ends in ` — superseded by row<N>: <what is obsolete>`, also copy this paragraph into every spawned domain reviewer's prompt as literal text. Give no finding on a marked row for the text its marker names. For the marked text, check only that row N is a later row that supports the marker, and treat a marker row N does not support as an ordinary B5 finding. Flag to the human, and do not resolve, a marker that names an `[engineer-verified: "<quote>"]` row's quoted content, or any part of a bare `[engineer-verified]` row's claim, while row N carries no `[engineer-verified: "<quote>"]` covering the change.
```

- `plan-review/SKILL.md` § "Output format":
  - In line 262, replace the sentence that starts "A finding folded into another" with the first fence below.
  - After line 262, add the **Same-decision findings.** paragraph and its bullets, as in the second fence below.

```text
A finding folded into another under Reconciliation's dedup rule (ROUTING.md) or the **Same-decision findings.** rule below counts as present only if every reviewer whose finding the entry folds in is attributed there.
```

```text
**Same-decision findings.** Render findings at different plan sites as one entry when the only thing that resolves each is the engineer's answer to one question. Merge on the question asked, never on a shared site or wording alone.
- The entry states the question once.
- It names every checklist item and plan site the folded findings name, and attributes every reviewer.
- A finding that also needs a fix of its own stays a separate entry.
```

- `plan-review/REFERENCES.md` § "Finding-enumeration requirement" gains one sentence. It says the same-decision rule sits in `plan-review/SKILL.md` § "Output format", not in the Reconciliation block shared with `code-review/SKILL.md`, because code-review logs one ledger row per finding against one site and an entry folded across sites would collapse those rows.

C — plan files out of the diff-based comment-discipline arms:

- `code-review/SKILL.md` line 298 changes in its Spawn/invoke cell only. After "Step 0.6 defers this row out of staged-diff commit-gate rounds.", add the sentence in the fence below. Its "plan file under `.claude/plans/`" follows the agent's own Scope wording. A plan-only diff then matches no row for this agent, so the Spawn decisions line names none. When no other row matches either, line 242's "no Change-type rows matched" sentence applies. A diff with other matching prose still hands the agent the whole diff, as the cell already says.

```text
A plan file under `.claude/plans/` does not match this row, because the agent's own Scope puts a plan file in a diff outside its lane.
```

- The sentence's wording rules out three things:
  - It must not cite `/plan-review` having reviewed the plan, because `code-review/SKILL.md` line 307 makes "Prior reviewer covered this" an invalid skip rationale.
  - It must add no backticked lowercase `word:` token, so `plan_path:` is never backticked here.
  - It must contain none of the dispatch-contract test's forbidden phrases, "diff scope" included.
- `code-writer.md`:
  - Domain table: insert the row in the first fence below directly above the "Any other file" row. The prose row at line 182 stays as it is. The second cell's only backticked tokens are the reviewer name and two `.md` file names, which the table test skips (row 37).
  - Step 5: lines 133-136 become the second fence below, with no added line. Line 134 and the other step 5 bullets stay as they are. Without this edit, step 5 still orders the read the table row, the evaluator and the design record waive, and the writer follows step 5.

```text
| A plan (`.md` or `.txt`) directly under the repository root's `.claude/plans/` | None, since plan review covers a plan's prose; for a `CLAUDE.md` or `AGENTS.md` there, `ai-instruction-and-memory-files` for placement |
```

```text
   - A change that edits a file the plan row does not cover gets at least one reviewer file read.
   - A change that adds or alters logic in a domain gets that domain's reviewer read.
   - Added or rewritten prose in a file the plan row does not cover always gets the read for the
     prose row, even on one line: in a one-paragraph-per-line file, one line is a whole paragraph.
```

- `evaluate-code-writer-self-review.py`:
  - Add `_is_plan_file(relative_path)`, true when the path's directory part is exactly `.claude/plans` and its name ends in `.md` or `.txt`. That is the plan-review gate's root-anchored set (row 39). Both tests are string comparisons, so no path, a one-segment one included, makes it raise (row 42).
  - In `path_floor_reviewers`' `.md` branch (line 131), skip only the `comment-discipline-reviewer` entry when `_is_plan_file(path)` holds. The `CLAUDE.md`, `AGENTS.md` and `.claude/rules` check on line 133 still runs. The docstring adds that the plan-file exemption applies only to a repository-relative path, the only form `assess` passes (row 41).
  - In `assess`, let R2 (line 482) fire only when at least one changed path is not a plan file. Judge each changed path by its repository-relative path, computed once and shared with the floor loop at line 470. Update the docstring's R2 line to match.
- The evaluator's plan set is narrower than `/code-review`'s on purpose:
  - `/code-review`'s row follows the agent's Scope, which puts a plan file at any depth out of its lane, so a spawn on one returns nothing either way.
  - The evaluator's exemption follows the plan-review gate's set, because only a file `/plan-review` reviews can skip the reviewer read.
- `docs/design-decisions/code-writer-self-review-send-back.md`:
  - § "The floor, the catch-all, and no skip" (lines 60-62):
    - The catch-all sentence and "every edited file has a named reviewer" exempt a plan file directly under the repository root's `.claude/plans/`.
    - "every added or rewritten prose line gets the prose-row read" and "Reads at least one reviewer file" exempt it too, matching step 5.
    - Add one sentence: a plan file needs no reviewer file, because `/plan-review` reviews its prose before the plan is committed.
  - § "Log verdicts", the `clean` row's Meaning cell (line 92): add one sentence saying that `changed` above 0 with `reads=0` means every changed path was a plan file directly under the repository root's `.claude/plans/`.

D — descriptive PR title:

- `pr-create-preflight.py`:
  - Usage becomes `create <body path> [<summary>]`. `_arguments_are_valid` accepts `create` followed by one or two words, and `_USAGE_SENTENCE` and the docstring's Usage lines say so.
  - A new `_summary_words(summary)` splits on the space character only and drops empty pieces. A tab or newline therefore stays inside a word, where the sink rule refuses it rather than silently dropping it.
  - `_create_lines(body_path, summary)` takes `summary: str | None`.
    - A third argv word of any value, the empty string included, is a given summary and supplies the words.
    - With no third word, the slug supplies them.
    - A summary with no words gives an empty title, which stops `not-plain-word`.
    - Either way `_derive_title` runs unchanged, so the prefix rule and the 70-character cut apply to the whole title.
  - Keep the condition order, the reason codes and the docstring's Sink rule paragraph unchanged, because that paragraph already judges the title as it would print. In the docstring, the Title paragraph names the summary, and the not-plain-word line covers "a slug or summary with no words".
- `ready-for-review/SKILL.md` step 8 (line 150), with every addition inside that one line:
  - After "this step composes none of its own.", add the first fence below.
  - Both commands become `python3 ~/.claude/scripts/pr-create-preflight.py create '<path>' '<summary>'`. The chained call keeps `gh pr create --title "<title>"` as the file's only occurrence of that text (row 35), and `<title>` is still the `TITLE` line's value.
  - Replace "writing step 5's reported path as one single-quoted literal word. It derives the title from the branch and checks the path and the file it names." with the second fence below.
  - After "as one Bash call", add ", with the same summary literal as the command that printed the title".
  - In "Write the `TITLE` line's value, the `--base` name when one is added, and the same path as **literal text**", add "the summary," after the `TITLE` line's value.
  - Every other sentence stays. The title rule lives in step 8, and `pr-description` keeps owning only the body.

```text
Compose a one-line summary of what the change does, leaving out the `<TICKET-ID>`, which the script prepends. Use only A-Z a-z 0-9 . _ : - and space, and keep the summary within 70 characters together with the `<TICKET-ID>: ` prefix when step 1 found one.
```

```text
writing step 5's reported path and the summary each as one single-quoted literal word, with any `'` in the summary written as `'\''` so the shell passes every character to the script's check. It builds the title from the summary and checks the title, the path and the file it names. Rewrite the summary inside that character set and run this command again for a fresh `TITLE` line, instead of halting, when it stops with `not-plain-word` and a sentence that names the title.
```

Alternatives set aside are in rows 1, 9, 14, 21, 28, 30, 32 and 36 below.

Assumption ledger:

Root: Plan and code review rounds spend reviewer dispatches and engineer questions in three ways: on an obsolete ledger row re-flagged every round, on one engineer decision relayed once per reviewer, and on a `comment-discipline-reviewer` spawn whose own Scope can return only "No findings". Separately, `/ready-for-review` opens PRs under a title copied from the branch name.

Givens:
- Each reviewer spawn sees only its prompt and the files it reads — beyond reach: Claude Code's subagent context model, so a reviewer cannot recall how an earlier round judged a row.
- `gh pr create --title` takes the title as a shell word the session writes into a Bash command — beyond reach: the GitHub CLI and Claude Code's Bash tool fix that interface.

Row 1 [mechanism]: a trailing supersession marker on a ledger row — anchors: root — it turns "this row's text is obsolete" into a parse the reviewer reads, rather than a judgment it makes again every round. Two lighter primitives were checked. Rewriting the obsolete row in place fails because the rewrite erases the earlier fact the ledger exists to diff against. Relying on the declined-findings context that ROUTING.md line 56 already passes fails because the cross-check instruction itself makes the contradiction a finding (row 2). That context would argue against the reviewer's own instruction every round.
Row 2 [assumption]: The Ledger cross-check makes a contradiction of a row's non-quote claim an ordinary B5 finding, with no exemption for a row a later row replaced [verified: claude-skills/skills/plan-review/ROUTING.md:81] — anchors: row1
Row 3 [assumption]: The session's snapshot covers an `[engineer-verified` row from its number through its `anchors:` list and compares that text rather than judging it. A marker after the list is invisible to it unless the range grows [verified: claude-skills/skills/plan-it/SKILL.md:102] — anchors: row1
Row 4 [assumption]: ROUTING.md line 55 copies the Ledger cross-check instruction's own wording into each domain reviewer's spawn prompt as literal text [verified: claude-skills/skills/plan-review/ROUTING.md:55; claude-skills/skills/tests/test_review_dispatch_contracts.py:403-421] — anchors: row1
Row 5 [assumption]: No script or hook parses ledger rows, so a trailing marker breaks no parser [verified: grep for `anchors:` and `engineer-verified` under claude/.claude/ outside tests matches only two agent files and the context string in nudge-answer-provenance.sh] — anchors: row1
Row 6 [assumption]: `plan-architect` reads plan-it/SKILL.md for the ledger grammar on every plan-sections dispatch, so the marker needs no edit to plan-architect.md. Its existing `open` rule for a fix that overrides an engineer-verified claim already covers a marker that row N cannot support [verified: claude/.claude/agents/plan-architect.md:73-77, :120-125] — anchors: row1
Row 7 [assumption]: plan-it/SKILL.md and ready-for-review/SKILL.md are 200 lines long against a 200-line cap, and code-review/SKILL.md is 550 lines long against a 550-line cap. check-skill-length.sh counts lines and denies a commit that leaves a file over its cap and longer than before [verified: claude/.claude/hooks/check-skill-length.sh:6-9, :137-155; line counts of the three files read this session] — anchors: root
Row 8 [assumption]: Where the wider same-decision merge applies is the architect's call [engineer-verified: "Ask the architect"] — anchors: root
Row 9 [mechanism]: the same-decision rule goes in plan-review/SKILL.md § "Output format", not in the Reconciliation block — anchors: row8 — plan-review writes no per-finding ledger row (row 10). Two placements were set aside. Widening both Reconciliation blocks fails because code-review logs one row per finding against one site (row 11). Extending `_TOKEN_MAP` to blank out a sentence only ROUTING.md carries fails because the map renames per-file tokens (row 12). Blanking a rule would also let the consistency test pass on two blocks that carry different rules.
Row 10 [assumption]: plan-review records no review-ledger rows [verified: no `review-ledger` match under claude-skills/skills/plan-review/] — anchors: row9
Row 11 [assumption]: code-review logs each finding once with one `--source`, and routes a finding by its site's earlier verdicts and site count [verified: claude-skills/skills/code-review/SKILL.md:388, :441-446] — anchors: row9
Row 12 [assumption]: code-review's § "Reconciliation" must stay identical to ROUTING.md's apart from the `_TOKEN_MAP` tokens [verified: claude/.claude/hooks/tests/test_reconciliation_block_consistency.py:59-70, :141-154] — anchors: row9
Row 13 [assumption]: A folded entry reaches `plan-architect` as one numbered finding, because plan-it numbers findings "each as the review rendered it" [verified: claude-skills/skills/plan-it/SKILL.md:96] — anchors: row9
Row 14 [mechanism]: the plan-file exclusion goes in the comment-discipline row's Spawn/invoke cell, as a non-match qualifier — anchors: root — the agent's Scope puts a `.claude/plans/` file in a diff out of its lane, so a spawn on a plan-only diff returns nothing by contract (row 15). Two placements were set aside. Editing the Change-type cell instead needs two lockstep edits, because SCOPE_EXEMPT_ROW at code-review/SKILL.md:52 duplicates that cell and test_review_scope_rules.py:467-478 requires an exact match. Skipping `/ready-for-review` step 3 for plan-only diffs would drop every other row a plan-only diff can match.
Row 15 [assumption]: comment-discipline-reviewer treats a `.claude/plans/` file in a diff as out of scope, and reviews a plan only when `/plan-review` hands it over as `plan_path:` [verified: claude/.claude/agents/comment-discipline-reviewer.md:60-70] — anchors: row14
Row 16 [assumption]: `/plan-review` keeps spawning comment-discipline-reviewer with `plan_path:` on every round that reaches its Step 5, and this plan edits neither that rule nor the agent's Scope [verified: claude-skills/skills/plan-review/ROUTING.md:37-42] — anchors: row14
Row 17 [assumption]: The plan-review spawn keeps reviewing the plan before it is committed [engineer-verified: "to still run during plan-review before initial committing of the plan"] — anchors: row14
Row 18 [assumption]: The exclusion also lands in code-writer.md's domain table and in the evaluator's `.md` path floor [engineer-verified: "Yes, all three"] — anchors: row14
Row 19 [assumption]: skill-fidelity-reviewer judges which Change-type rows a diff matches by applying the table's own qualifiers, so a "does not match" qualifier in the row is honoured as non-match, not as a skipped spawn [verified: claude/.claude/agents/skill-fidelity-reviewer.md:102-111] — anchors: row14
Row 20 [assumption]: The row's text may gain no backticked lowercase `word:` token and none of the phrases the dispatch-contract test forbids [verified: claude/.claude/tests/helpers.py:277; claude-skills/skills/tests/test_review_dispatch_contracts.py:176-183, :225-251] — anchors: row14
Row 21 [mechanism]: an optional `<summary>` word on `pr-create-preflight.py create` — anchors: root — step 8 writes the words, and the script keeps the prefix, the cut and the sink rule in one tested place. Three alternatives were set aside. Having step 8 write `--title` with no script check drops the sink rule that keeps the double-quoted `--title` word from ending or expanding (pr-create-preflight.py:29-33). Running `gh pr edit --title` after creation needs the same check plus a second remote write, and the branch title stays up in between. Requiring the summary would delete the branch-derived path and rewrite its tests, with no change for the one caller.
Row 22 [assumption]: The script prepends the branch-derived `<TICKET-ID>: ` to the supplied title [engineer-verified: "Prepend it (Recommended)"] — anchors: row21
Row 23 [assumption]: `_derive_title` already counts the `<TICKET-ID>: ` prefix against the 70-character cap, so reusing it unchanged applies the cap to the whole title [verified: claude/.claude/scripts/pr-create-preflight.py:169-184] — anchors: row21
Row 24 [assumption]: ready-for-review step 8 is the only caller of `create` [verified: grep for `pr-create-preflight` outside tests: ready-for-review/SKILL.md:42 runs `ticket` and :150 runs `create`, while docs/scripts.md:386 and CHANGELOG.md:438 only describe it] — anchors: row21
Row 25 [assumption]: The redaction gate scans the whole `gh pr create` command string, so the summary in the chained preflight call and the title in `--title` are both scanned [verified: claude/.claude/hooks/deny-private-project-refs.sh:679-683] — anchors: row21
Row 26 [assumption]: The title pattern excludes `'`, tab and newline. Splitting on the space character alone therefore leaves a tab or newline inside a word for the pattern to refuse [verified: claude/.claude/scripts/pr-create-preflight.py:85, :114-116] — anchors: row21
Row 27 [assumption]: Four existing test sites change. The usage case `["create", "/a", "/b"]` becomes a valid call. The usage-line test builds its expected line from `_USAGE_SENTENCE`. The step 8 paragraph pin quotes the old text, and `TestSkillContract`'s step 8 test repeats that pin's command text [verified: claude/.claude/scripts/tests/test_pr_create_preflight.py:537-554, :829-837; claude-skills/skills/tests/test_ready_for_review_skill.py:351-367] — anchors: row21
Row 28 [mechanism]: plan-it/SKILL.md:102's snapshot also covers a supersession marker on an `[engineer-verified` row, except a marker whose row N is numbered higher than the marked row and carries an `[engineer-verified: "<quote>"]` tag — anchors: row1 — without it, a marker could retire a protected claim while only judgment-based checks look at it (row 3). Two narrower rules were set aside. Counting only a marker that names protected text would turn the snapshot's text comparison into a judgment about what the marker names. Leaving the snapshot as it was would rest the protected claim on reviewers and on `plan-architect`'s own `open` rule (row 6). Both of the exception's conditions are text comparisons. Whether row N's quote covers the change is a judgment, so it stays with the reviewer flag in row 30's paragraph. The cost is one engineer question for a marker on a protected row whose row N is not a later engineer-verified row.
Row 29 [assumption]: The two line 102 sentences this plan replaces are pinned verbatim by the `review_findings_return_bullets` entry [verified: claude-skills/skills/tests/test_plan_pipeline_skills.py:272-285] — anchors: row28
Row 30 [mechanism]: the reviewer-side marker rule is its own paragraph in ROUTING.md § "Ledger cross-check", with an every-round trigger — anchors: row1 — line 81's paragraph binds only re-reviews (row 31), and a first-round reviewer must also leave a marked row alone and flag a marker that retires a protected claim. Dropping line 81's re-review condition was set aside, because it would widen the whole cross-check to first rounds.
Row 31 [assumption]: ROUTING.md:81's paragraph applies only when "this is a re-review of a prior round". The plan-review comment-discipline spawn gets no Ledger cross-check instruction, so "every spawned domain reviewer" excludes it [verified: claude-skills/skills/plan-review/ROUTING.md:81; claude-skills/skills/tests/test_review_dispatch_contracts.py:185-198] — anchors: row30
Row 32 [mechanism]: the summary is a single-quoted shell word with any embedded `'` written as `'\''` — anchors: row21 — bash parses the word before the script's sink rule runs (row 33), and this is the repo's rule for free text in a single-quoted word (row 34). Passing the summary through a file written with the Write tool was set aside. It removes the shell parse, but adds a second path argument, that path's sink check, a read and an unreadable-file stop for a one-line value. The sink rule still refuses the same characters afterwards. The shell word's accepted cost is a forgotten `'\''` escape on a `'` the compose sentence's character set already excludes (row 33). One unescaped `'` halts step 8 on a bash error with no `REASON` line. Two leave the text between them unquoted, so a command substitution there runs before the script starts. Only the file route removes that cost. A step 8 retry on a shell error was set aside, because it would still miss the two-`'` case, where the substitution has already run.
Row 33 [assumption]: In bash, an unescaped `'` ends a single-quoted word, so a lone one is a syntax error and a pair leaves the text between them unquoted. Written as `'\''`, a `'` reaches the script as a literal character, and a `$(...)` between two escaped `'` reaches it unexpanded. The `TestProcessBoundary` chain cases in Critical files check the escaped form [verified: bash probe this session printed `[It's done]` and `[a'$(echo X)'b]` for the escaped forms; agent-reviews/staff-platform-engineer-1796420064-review-repeat-findin.md:17-19 records this session's `bash -c` runs of the unescaped forms] — anchors: row32
Row 34 [assumption]: code-review/SKILL.md:441 is the only skill text that writes an embedded `'` as `'\''`, and it governs free-text values passed in single quotes [verified: grep for `'\''` under claude-skills/skills/ matches only code-review/SKILL.md outside tests] — anchors: row32
Row 35 [assumption]: The step 8 paragraph is the single line 150. ready-for-review/SKILL.md must carry `gh pr create --title` exactly once [verified: claude-skills/skills/ready-for-review/SKILL.md:150; claude/.claude/hooks/tests/test_hook_alignment.py:3369-3374; claude/.claude/hooks/tests/test_require_ready_for_review.py:132-137] — anchors: row21
Row 36 [mechanism]: a plan (`.md` or `.txt`) directly under the repository root's `.claude/plans/` gets its own `code-writer` domain-table row naming no prose reviewer, step 5's read rules exempt it, and the evaluator exempts it from both the prose floor and R2 — anchors: row14 — appending the exclusion to the prose row would drop a plan file to the catch-all row's `staff-backend-engineer` (row 37), and R2 would still send back a plan-only edit whose ledger names no reviewer (row 38). Three alternatives were set aside. Naming `comment-discipline-reviewer` for a plan file keeps the read row 18 removes. Naming the catch-all's reviewer applies a backend lens to plan prose. Exempting a `.claude/plans/` file at any depth or with any extension, as the agent's Scope reads, would skip the read for files `/plan-review` never reviews (row 39).
Row 37 [assumption]: The domain table's last row maps every file the rows above do not cover to `staff-backend-engineer`. The table test reads every backticked token in a row's second cell, other than a `.md` name, as a reviewer name, and requires the "Any other file" row last [verified: claude/.claude/agents/code-writer.md:183; claude/.claude/hooks/tests/test_send_back_skipped_self_review.py:630-645, :705-721] — anchors: row36
Row 38 [assumption]: R2 sends back a dispatch that changed any path when no ledger name has a Read [verified: claude/.claude/hooks/evaluate-code-writer-self-review.py:482-484; claude/.claude/hooks/tests/test_send_back_skipped_self_review.py:1171-1178] — anchors: row36
Row 39 [assumption]: The plan-review gate's plan set is the `.md` and `.txt` files directly under the repository root's `.claude/plans/`, matched by `:(glob)` pathspecs that `git -C "$repo_root"` runs [verified: claude/.claude/hooks/_lib.sh:1060-1068] — anchors: row36
Row 40 [assumption]: The evaluator's added-comment-line check never fires on a `.md` file, so the path floor alone decides whether a plan edit needs the prose reviewer [verified: claude/.claude/hooks/evaluate-code-writer-self-review.py:150-163, :473-478] — anchors: row36
Row 41 [assumption]: `assess` judges each changed path by `os.path.relpath` against the root a `.git` walk-up finds, and that walk-up stops at a linked worktree's `.git` file, so a worktree's plan arrives as `.claude/plans/<name>` [verified: claude/.claude/hooks/evaluate-code-writer-self-review.py:446-452, :469-471; docs/design-decisions/code-writer-self-review-send-back.md:66] — anchors: row36
Row 42 [assumption]: An exception the evaluator raises is logged as `allowed-evaluator-error=<class>` and degrades the check for that dispatch, so `_is_plan_file` must not raise on any changed path, now that R2 calls it on every one [verified: docs/design-decisions/code-writer-self-review-send-back.md:108] — anchors: row36

## Critical files

Three `code-writer` dispatches, one per change, run in sequence. The file sets are disjoint apart from `CHANGELOG.md`, to which each dispatch adds its own bullet under `## [Unreleased]` → `### Changed`. Each dispatch's verification command is `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py`.

Dispatch 1 — A, ledger marker and same-decision entries:
- `claude-skills/skills/plan-it/SKILL.md` — the line 134 lead-in, the one-line **Superseded rows.** bullet, the two line 102 sentences, and the deletion of line 148 with the blank line before it. The file ends at 199 lines.
- `claude-skills/skills/plan-it/REFERENCES.md` — one grammar fence line and two sentences.
- `claude-skills/skills/plan-review/ROUTING.md` — one paragraph added after line 81. Line 81, § "Reconciliation" and lines 37-42 stay unchanged.
- `claude-skills/skills/plan-review/SKILL.md` — line 262's last sentence, plus the **Same-decision findings.** paragraph and its bullets.
- `claude-skills/skills/plan-review/REFERENCES.md` — one sentence in § "Finding-enumeration requirement".
- `claude-skills/skills/tests/test_plan_pipeline_skills.py` — re-pin the `review_findings_return_bullets` entry (lines 272-285) to the new line 102 sentences (row 29).
- `claude-skills/skills/tests/test_review_dispatch_contracts.py` — add two wiring tripwires to `_DECLARATION_WIRING_CLAUSES` (line 511), which pins each clause exactly once in its section:
  - ROUTING.md § "Ledger cross-check": the new paragraph's first two sentences, from "In every round" through "the text its marker names.";
  - plan-review/SKILL.md § "Output format" (`_PLAN_REVIEW_OUTPUT_HEADING`): the **Same-decision findings.** lead and its two sentences.
  - Hoist line 421's local `"## Ledger cross-check"` into a module constant both sites use. Add one sentence to `test_declaration_wiring_present_in_review_skills`' docstring naming the two pins.
- `CHANGELOG.md`

Dispatch 2 — C, plan files out of the diff-based comment-discipline arms:
- `claude-skills/skills/code-review/SKILL.md` — the line 298 Spawn/invoke cell only.
- `claude-skills/skills/tests/test_review_scope_rules.py` — beside `test_comment_discipline_row_points_to_its_deferral` (line 579), add a tripwire asserting the row text carries the new sentence verbatim. Reuse `_skill_file` and `_scope_exempt_change_type_row_text`.
- `claude/.claude/agents/code-writer.md` — the new domain-table row above "Any other file", and step 5's lines 133-136 reworded in place with no added line.
- `claude/.claude/hooks/evaluate-code-writer-self-review.py` — `_is_plan_file`, the `.md` branch of `path_floor_reviewers` and its docstring, R2 in `assess`, and the docstring's R2 line.
- `claude/.claude/hooks/tests/test_send_back_skipped_self_review.py`:
  - Add rows to the `test_path_floor_reviewers_table` parametrize list (lines 69-103):
    - `.claude/plans/a.md` → no reviewer
    - `.claude/plans/CLAUDE.md` → `ai-instruction-and-memory-files`
    - `.claude/plans/sub/a.md` → `comment-discipline-reviewer`
    - `pkg/.claude/plans/a.md` → `comment-discipline-reviewer`
    - `docs/plans/a.md` → `comment-discipline-reviewer`
    - `.claude/plans-old/a.md` → `comment-discipline-reviewer`
    - `/repo/.claude/worktrees/b/.claude/plans/a.md` → `comment-discipline-reviewer`, because the exemption takes only the repository-relative form
  - Beside `test_catch_all_requires_a_read_backed_ledger_line_when_a_path_changed` (line 1171), add `assess`-level cases, each with a re-read after the last edit:
    - An edit only to `.claude/plans/a.md`, and one only to `.claude/plans/a.txt`, each with the report `done`, is clean.
    - The `.md` edit plus one to `src/a.py` still fails R2.
    - An edit only to `.claude/plans/a.py` still fails R2.
    - An edit only to `pkg/.claude/plans/a.md` still fails R2.
    - An edit only to a one-segment `a.py` at the repository root still fails R2 and raises nothing.
  - In `test_domain_table_maps_code_writer_floor_rows_to_the_evaluator_reviewers` (line 705), pin the plan row's names to `["ai-instruction-and-memory-files"]`.
  - Reuse `workspace.make_file`, `workspace.evaluate`, `_edit_call`, `_read_call` and `_assess`.
- `docs/design-decisions/code-writer-self-review-send-back.md` — § "The floor, the catch-all, and no skip", lines 60-62, and the `clean` row of § "Log verdicts", line 92.
- `CHANGELOG.md`

Dispatch 3 — D, descriptive PR title:
- `claude/.claude/scripts/pr-create-preflight.py` — reuse `_derive_title`, `_require_plain_title` and the existing condition order unchanged.
- `claude/.claude/tests/helpers.py` — add `PR_TITLE_MAX_CHARACTERS = 70` and `PR_TITLE_CHARACTER_LIST = "A-Z a-z 0-9 . _ : - and space"`. They are the one definition of step 8's title cap and character set that both test files below use.
- `claude/.claude/scripts/tests/test_pr_create_preflight.py`:
  - Usage: replace the `create-two-paths` usage case with a four-word `create` call. In `test_the_usage_line_is_the_fixed_sentence_and_echoes_no_argument`, use that call and spell the expected line out as `REASON: usage: pr-create-preflight.py ticket | pr-create-preflight.py create <body path> [<summary>]`.
  - Summary cases that spell the expected `TITLE` literals out, as `TestTitle`'s table does:
    - a ticket branch prepends the prefix;
    - a branch with no ticket ID gives the summary alone;
    - repeated, leading and trailing spaces collapse;
    - on a `TICKET-1/x` branch, whose prefix is 10 characters:
      - a 60-character summary prints its 70-character title whole;
      - a 61-character summary prints the title cut at its last whole word. Cutting the summary alone and then prepending would print 71 characters, so this case tells the two orders apart;
    - a summary replaces a slug the sink rule would refuse.
  - Summary stops, each asserting the whole line `REASON: not-plain-word: the title is empty or holds a character outside A-Z a-z 0-9 . _ : - and space.` That line is spelled out once as a module constant whose character list comes from `helpers.PR_TITLE_CHARACTER_LIST`:
    - an empty third word, `["create", <body>, ""]`;
    - a summary of spaces only;
    - a summary holding a tab, a newline, `'`, `"`, `$` or a backtick.
  - Add a summary stop to the stop-scenario list.
  - `TestProcessBoundary`:
    - One case passes a summary through argv.
    - Two `bash -c` cases run step 8's chain shape, `create '<body>' '<summary>' && echo reached`, with the summary spelled out as written by the `'\''` rule. One summary holds one `'`. The other holds two, with `$(touch <marker path>)` between them.
    - Each asserts exit status 3, the title's `not-plain-word` line spelled out, and no `reached`. The second also asserts that the marker file does not exist.
    - Model them on `test_a_stop_ends_an_and_chain_before_the_next_command_runs`, with no `shlex.quote` on the summary.
  - `TestSkillContract`'s step 8 test: drop its command-text assertions, which `test_ready_for_review_skill.py` owns. Replace its `create`-mode check with one asserting that step 8 holds `f"{_SCRIPT_PATH.name} {preflight._MODE_CREATE} '"`, which binds step 8 to the script's real file name and mode. Keep its `TITLE` and `REASON` key checks.
  - Add one test asserting that `_TITLE_MAX_CHARACTERS` equals `helpers.PR_TITLE_MAX_CHARACTERS` and that `_SENTENCE_TITLE_NOT_PLAIN` carries `helpers.PR_TITLE_CHARACTER_LIST`. `test_ready_for_review_skill.py` pins step 8's text against the same two values.
  - Reuse `_run_main`, `_run_script`, `_child_env`, `_write_body`, `plain_tmp_path` and the `repo` fixture.
- `claude-skills/skills/ready-for-review/SKILL.md` — the step 8 paragraph (line 150) only, kept on one line.
- `claude-skills/skills/tests/test_ready_for_review_skill.py` — re-pin `step8_runs_create_mode_then_chains_it_ahead_of_pr_creation` (lines 351-367) to the new paragraph. Build the compose sentence's cap and character list from `helpers.PR_TITLE_MAX_CHARACTERS` and `helpers.PR_TITLE_CHARACTER_LIST`. This module owns the step 8 command text.
- `docs/scripts.md` — the line 386 usage and the `create` clause.
- `claude-skills/skills/pr-description/REFERENCES.md` — lines 199-203 should say the title grammar is `<TICKET-ID>: <summary>`, set in `/ready-for-review` step 8.
- `CHANGELOG.md`

Projected diff: about 345 changed lines. Roughly 240 are test lines, about 45 are in the two scripts, and the prose edits across A, C and D come to about 60.

## Verification

- Run `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py` after each dispatch and at the end. It must select and pass:
  - `test_reconciliation_block_consistency.py`, unchanged and still passing, which proves both Reconciliation blocks are untouched;
  - `test_review_dispatch_contracts.py`, whose plan-review site case proves the `plan_path:` spawn text is intact, and whose code-review site case proves the row 298 cell gained no field token or forbidden phrase;
  - `test_plan_pipeline_skills.py`, `test_review_scope_rules.py`, `test_skill_citation_grammar.py`, `test_send_back_skipped_self_review.py`, `test_pr_create_preflight.py` and `test_ready_for_review_skill.py`;
  - `test_hook_alignment.py` and `test_require_ready_for_review.py`, which each count `gh pr create --title` in ready-for-review/SKILL.md. A selection that misses either is a `select-tests.py` rule-table gap: report it, and run the missed file with `scripts/venv-run.sh pytest <path>`.
- `scripts/venv-run.sh ruff check claude/.claude/scripts/pr-create-preflight.py claude/.claude/hooks/evaluate-code-writer-self-review.py claude/.claude/scripts/tests/test_pr_create_preflight.py claude/.claude/hooks/tests/test_send_back_skipped_self_review.py claude-skills/skills/tests/test_ready_for_review_skill.py claude-skills/skills/tests/test_review_scope_rules.py claude-skills/skills/tests/test_plan_pipeline_skills.py claude-skills/skills/tests/test_review_dispatch_contracts.py claude/.claude/tests/helpers.py`
- `wc -l claude-skills/skills/plan-it/SKILL.md claude-skills/skills/ready-for-review/SKILL.md claude-skills/skills/code-review/SKILL.md` prints 199, 200 and 550.
- `git diff -- claude-skills/skills/plan-review/ROUTING.md` shows one added paragraph in § "Ledger cross-check" and no other change.
- From the worktree root, write a scratch body file outside the repo, then run the worktree's script directly, since the stowed `~/.claude` copy resolves to the main checkout until merge. On this branch, which has no TICKET-ID:
  - `python3 claude/.claude/scripts/pr-create-preflight.py create '<scratch>/body.md' 'Stop review rounds re-raising settled findings'` prints `TITLE: Stop review rounds re-raising settled findings` and exits 0.
  - The same call with no summary prints `TITLE: review repeat findings`.
  - The same call with the summary written as `'It'\''s done'` prints the title's `not-plain-word` REASON line and exits 3.
- One-shot sanity set for A, not a measurement. In a scratch directory outside the repo, write four copies of a short plan with a ledger, plus a prior-round findings file that flagged a stale row, so each spawn is a re-review. Spawn one `staff-backend-engineer` (`model: sonnet`) per copy. Pass it ROUTING.md's line 81 paragraph and the new marker paragraph copied verbatim, the prior findings path, and a `findings_path:` built as ROUTING.md line 73 says. Write each expected result down before its run:
  - row N supports the marker: no finding on the marked text;
  - the same stale row with no marker: a B5 finding on it;
  - row N does not support the marker: a B5 finding naming the marker;
  - the marker names an `[engineer-verified: "<quote>"]` row's quoted content while row N is `[verified]`: a flag to the human.
- One-shot rendering check for the same-decision rule. Spawn one `general-purpose` agent (`model: sonnet`) with `plan-review/SKILL.md` § "Output format" copied verbatim and three synthetic findings from different reviewers. Two sit at different plan sites, and only the engineer's answer to one question resolves them. The third asks that question but also needs its own fix. Before the run, write the expected result down: two entries. The first folds the first two findings, names both plan sites and both checklist items, and attributes both reviewers. The second is the third finding on its own.
- At `/code-review`, the review pipeline also runs:
  - `/skill-review`, hook-enforced, for each SKILL.md and ROUTING.md;
  - `/agent-review` for `code-writer.md`;
  - `claude-hook-review:claude-hook-review` for `evaluate-code-writer-self-review.py`.

## Out of scope

- "B: plan revision diff". The engineer did not select it.
- Widening `code-review/SKILL.md` § "Reconciliation" to the same-decision key. Its per-finding, per-site ledger rows would collapse (row 11).
- Raising any skill's line cap. Every addition to a file at its cap fits inside an existing line or is paid for by moving one pointer (row 7).
- Dropping ROUTING.md line 81's re-review condition. The marker paragraph carries its own every-round trigger (row 30).
- Editing `comment-discipline-reviewer.md`'s Scope. Its plan rules carry hand-run measurements that `docs/design-decisions/plan-prose-reviewed-inside-plan-review.md` says any edit to them must re-run.
- Skipping `/ready-for-review` step 3 for a plan-only diff. Every other row a plan-only diff matches must still spawn.
- Removing the branch-derived title. It stays the fallback when `create` gets no summary.
- Retitling a PR that already exists. Step 8 skips when step 1 found one.
