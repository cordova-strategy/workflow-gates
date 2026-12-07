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
- C, plan files out of the diff-based comment-discipline arms. A plan file is the plan-review gate's set: a `.md` or `.txt` directly under the repository root's `.claude/plans/`, whatever its name (rows 39, 52).
  - A plan file under `.claude/plans/` no longer matches `/code-review`'s comment-discipline row.
  - A plan file gets its own row in `code-writer`'s self-review table, naming no reviewer, and step 5's read rules exempt it. The evaluator drops it from the whole path floor and from the R2 catch-all.
- D, descriptive PR title. `/ready-for-review` step 8 writes a one-line summary, and the preflight builds the PR title from it:
  - Step 8 passes the summary to `pr-create-preflight.py create` as an optional third word. It writes the summary single-quoted, with any embedded `'` written as `'\''`.
  - The script prepends the branch's `<TICKET-ID>: `, applies its existing 70-character cut to the whole title and holds the result to its existing sink rule.
  - The chained `gh pr create` call writes that title single-quoted.
  - When the preflight stops with `not-plain-word` on the title, step 8 rewrites the summary and runs the preflight again instead of halting.
  - When the redaction gate denies the chained call by listing tracker IDs or blocklist entries that all appear in the summary, step 8 rewrites the summary without any term such a denial in step 8 has listed, and runs the preflight again (row 69).
  - Step 8 halts on any other denial (row 69).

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

- `code-review/SKILL.md` line 298 changes in its Spawn/invoke cell only. After "Step 0.6 defers this row out of staged-diff commit-gate rounds.", add the sentence in the fence below. Its "plan file under `.claude/plans/`" follows the agent's own Scope wording rather than spelling out the gate's set, so it removes exactly the spawns that Scope already answers with "No findings" (row 15). A plan-only diff then matches no row for this agent, so the Spawn decisions line names none. When no other row matches either, line 242's "no Change-type rows matched" sentence applies. A diff with other matching prose still hands the agent the whole diff, as the cell already says.

```text
A plan file under `.claude/plans/` does not match this row, because the agent's own Scope puts a plan file in a diff outside its lane.
```

- The sentence's wording rules out three things:
  - It must not cite `/plan-review` having reviewed the plan, because `code-review/SKILL.md` line 307 makes "Prior reviewer covered this" an invalid skip rationale.
  - It must add no backticked lowercase `word:` token, so `plan_path:` is never backticked here.
  - It must contain none of the dispatch-contract test's forbidden phrases, "diff scope" included.
- `code-writer.md`:
  - Domain table: insert the row in the first fence below directly above the "Any other file" row. The prose row at line 182 stays as it is. The second cell reads None with no backticked token, so the table test reads no reviewer name from it (row 37). Why a plan file needs no reviewer is stated only in the design record below (row 49).
  - Step 5: lines 133-136 become the second fence below, with no added line. Line 134 and the other step 5 bullets stay as they are. Without this edit, step 5 still orders a read that the table row, the evaluator and the design record all waive. The writer follows step 5, so it would make that read.

```text
| A plan (`.md` or `.txt`) directly under the repository root's `.claude/plans/` | None |
```

```text
   - A change that edits a file the plan row does not cover gets at least one reviewer file read.
   - A change that adds or alters logic in a domain gets that domain's reviewer read.
   - Added or rewritten prose in a file the plan row does not cover always gets the read for the
     prose row, even on one line: in a one-paragraph-per-line file, one line is a whole paragraph.
```

- `evaluate-code-writer-self-review.py`:
  - Add `_is_plan_file(relative_path)`, true when the path's directory part is exactly `.claude/plans` and its name ends in `.md` or `.txt`, compared case-sensitively, with no name excepted. Every test is a string comparison, so no path, a one-segment one included, makes it raise (row 42).
    - For paths relative to one root, that is the plan-review gate's root-anchored set (rows 39, 52), so its docstring's "Mirrors" line stays true.
    - A parity test holds the two to one candidate list (rows 54, 58).
    - The docstring adds one sentence: the gate takes its root from the session cwd's toplevel, not from the evaluator's `.git` walk-up, so the two sets agree only where those roots match (row 56).
  - `path_floor_reviewers` returns no reviewer for a path `_is_plan_file` holds, before any other check. A plan named like a test file therefore gets no `staff-sdet` (row 48), and a plan named `CLAUDE.md` or `AGENTS.md` gets no placement reviewer (row 52).
    - `path_floor_reviewers`' `.md` branch keeps its merge-base form.
    - The `path_floor_reviewers` docstring adds that the plan-file exemption applies only to a repository-relative path, the only form `assess` passes (row 41).
  - In `assess`, let R2 (line 482) fire only when at least one changed path is not a plan file. Judge each changed path by its repository-relative path, computed once and shared with the floor loop at line 470. Update the docstring's R2 line to match.
- `docs/design-decisions/code-writer-self-review-send-back.md`:
  - § "The floor, the catch-all, and no skip" (lines 60-62):
    - The catch-all sentence and "every edited file has a named reviewer" exempt a plan file. For what a plan file is, cite the plan row of the domain table in `code-writer.md` § "Self-review pass — mandatory before returning" instead of restating it.
    - "every added or rewritten prose line gets the prose-row read" and "Reads at least one reviewer file" exempt it too, matching step 5.
    - State why a plan file needs no reviewer file, with each point below as its own sentence. Give no placement-read exception for any name.
      - The exemption covers every file in the plan-review gate's set, not only the plan `/plan-review` reviews.
      - The prose read it drops is `comment-discipline-reviewer`'s, whose own Scope puts a plan file in a diff outside its lane (row 15).
      - `/plan-review` reviews only the plan its Step 1 picks, before approval (row 57).
      - For a plan file named `CLAUDE.md` or `AGENTS.md`, the placement check that remains is `/code-review`'s instruction-file route at commit. Cite `code-review/SKILL.md` § "Domain: Claude Code config" for that route rather than restating it (row 57).
    - State the plan-review gate's real coverage: it gates no commit, and a committed plan no longer arms it, so a plan edit committed before the gate next fires gets no plan review (row 50). Cite `docs/hooks.md` § "Gate hooks" for the gate rather than restating it.
    - State that a plan file gets no path-floor reviewer at all, so a plan named like a test file gets no `staff-sdet` (row 48).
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
  - Keep the condition order and the reason codes unchanged.
  - In the docstring:
    - In the Sink rule paragraph, change only "double-quoted `--title` argument" to "single-quoted `--title` argument". That paragraph already judges the title as it would print, and the change matches step 8 (row 44).
    - A new Summary paragraph says the summary splits into words on the space character alone, that a given summary, the empty string included, replaces the slug, and that only the text the 70-character cut keeps reaches the sink rule, so a character past the cut is neither checked nor reported.
    - The Title paragraph names the summary.
    - The not-plain-word line covers "a slug or summary with no words".
    - A new paragraph after the conditions list says the two `not-plain-word` stops share their code, so only their sentences tell them apart. It also says `/ready-for-review` step 8 rewrites the summary after the stop whose sentence names the title and halts after the other.
- `ready-for-review/SKILL.md` step 8 (line 150), with every addition inside that one line:
  - After "this step composes none of its own.", add the first fence below.
  - Both commands become `python3 ~/.claude/scripts/pr-create-preflight.py create '<path>' '<summary>'`. In the chained call, `--title "<title>"` becomes `--title '<title>'` (row 44). `gh pr create --title` stays the file's only occurrence of that text (row 35), and `<title>` is still the `TITLE` line's value.
  - Replace "writing step 5's reported path as one single-quoted literal word. It derives the title from the branch and checks the path and the file it names." with the second fence below.
  - After "as one Bash call", add ", with the same summary literal as the command that printed the title".
  - In "Write the `TITLE` line's value, the `--base` name when one is added, and the same path as **literal text**", add "the summary," after the `TITLE` line's value.
  - After the paragraph's last sentence, "A stop it prints halts as above.", add the third fence below (rows 69-74).
  - Every other sentence stays. The title rule lives in step 8, and `pr-description` keeps owning only the body.

```text
Compose a one-line summary of what the change does, leaving out the `<TICKET-ID>`, which the script prepends. Use only A-Z a-z 0-9 . _ : - and space, and keep the summary within 70 characters together with the `<TICKET-ID>: ` prefix when step 1 found one.
```

```text
writing step 5's reported path and the summary each as one single-quoted literal word, with any `'` in the summary written as `'\''` so the shell passes the summary to the script unchanged. It builds the title from the summary and checks the title, the path and the file it names. Rewrite the summary inside that character set and run this command again for a fresh `TITLE` line, instead of halting, when it stops with `not-plain-word` and a sentence that names the title.
```

```text
When the redaction gate denies the chained call by listing tracker IDs or blocklist entries that all appear in the summary, rewrite the summary without them and run the preflight command again for a fresh `TITLE` line. Keep each term that any such denial in this step listed out of every rewrite, rather than respelling it. Halt with any other denial of the preflight command or the chained call.
```

Alternatives set aside are in rows 1, 9, 14, 21, 28, 30, 32, 36, 44, 46, 49, 54, 58, 60, 69 and 74 below.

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
Row 21 [mechanism]: an optional `<summary>` word on `pr-create-preflight.py create` — anchors: root — step 8 writes the words, and the script keeps the prefix, the cut and the sink rule in one tested place. Three alternatives were set aside. Having step 8 write `--title` with no script check drops the sink rule that keeps the double-quoted `--title` word from ending or expanding (pr-create-preflight.py:29-33). Running `gh pr edit --title` after creation needs the same check plus a second remote write, and the branch title stays up in between. Requiring the summary would delete the branch-derived path and rewrite its tests, with no change for the one caller. — superseded by row44: "the double-quoted `--title` word"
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
Row 36 [mechanism]: a plan (`.md` or `.txt`) directly under the repository root's `.claude/plans/` gets its own `code-writer` domain-table row naming no prose reviewer, step 5's read rules exempt it, and the evaluator exempts it from both the prose floor and R2 — anchors: row14 — appending the exclusion to the prose row would drop a plan file to the catch-all row's `staff-backend-engineer` (row 37), and R2 would still send back a plan-only edit whose ledger names no reviewer (row 38). Three alternatives were set aside. Naming `comment-discipline-reviewer` for a plan file keeps the read row 18 removes. Naming the catch-all's reviewer applies a backend lens to plan prose. Exempting a `.claude/plans/` file at any depth or with any extension, as the agent's Scope reads, would skip the read for files `/plan-review` never reviews (row 39). — superseded by row46: "the prose floor" as the only floor the evaluator exempts
Row 37 [assumption]: The domain table's last row maps every file the rows above do not cover to `staff-backend-engineer`. The table test reads every backticked token in a row's second cell, other than a `.md` name, as a reviewer name, and requires the "Any other file" row last [verified: claude/.claude/agents/code-writer.md:183; claude/.claude/hooks/tests/test_send_back_skipped_self_review.py:630-645, :705-721] — anchors: row36
Row 38 [assumption]: R2 sends back a dispatch that changed any path when no ledger name has a Read [verified: claude/.claude/hooks/evaluate-code-writer-self-review.py:482-484; claude/.claude/hooks/tests/test_send_back_skipped_self_review.py:1171-1178] — anchors: row36
Row 39 [assumption]: The plan-review gate's plan set is the `.md` and `.txt` files directly under the repository root's `.claude/plans/`, matched by `:(glob)` pathspecs that `git -C "$repo_root"` runs [verified: claude/.claude/hooks/_lib.sh:1060-1068] — anchors: row36
Row 40 [assumption]: The evaluator's added-comment-line check never fires on a `.md` file, so the path floor alone decides whether a plan edit needs the prose reviewer [verified: claude/.claude/hooks/evaluate-code-writer-self-review.py:150-163, :473-478] — anchors: row36
Row 41 [assumption]: `assess` judges each changed path by `os.path.relpath` against the root a `.git` walk-up finds, and that walk-up stops at a linked worktree's `.git` file, so a worktree's plan arrives as `.claude/plans/<name>` [verified: claude/.claude/hooks/evaluate-code-writer-self-review.py:446-452, :469-471; docs/design-decisions/code-writer-self-review-send-back.md:66] — anchors: row36
Row 42 [assumption]: An exception the evaluator raises is logged as `allowed-evaluator-error=<class>` and degrades the check for that dispatch, so `_is_plan_file` must not raise on any changed path, now that R2 calls it on every one [verified: docs/design-decisions/code-writer-self-review-send-back.md:108] — anchors: row36
Row 43 [assumption]: `code-file-size-exceptions.toml` joins this plan's Critical files [engineer-verified: "Keep it (Recommended)"] — anchors: root
Row 44 [mechanism]: the chained call writes the title single-quoted, as `--title '<title>'` — anchors: row21 — a copied `TITLE` value passes unchanged inside single quotes, and a title the session wrote in its own words has any `$`, backtick or `;` passed to `gh` as text instead of run (row 45). Two alternatives were set aside. A hook that holds `gh pr create`'s `--title` value to the sink rule before the call runs is a new gate with its own command parsing, to catch a copy slip that single quotes already keep from running anything unless the slip adds a `'`. Keeping the double quotes lets `$(...)` or a backtick in a title that differs from the `TITLE` line run before any check. The accepted cost matches row 32's: a `'` in a title the session did not copy ends the word.
Row 45 [assumption]: The title pattern holds no `'`, and bash expands nothing inside single quotes, so a `TITLE` value copied into `'<title>'` reaches `gh` unchanged [verified: claude/.claude/scripts/pr-create-preflight.py:34-38; row 33's bash probe, where `$(echo X)` inside single quotes reached the script unexpanded] — anchors: row44
Row 46 [mechanism]: a `CLAUDE.md` or `AGENTS.md` directly under `.claude/plans/` is not a plan file for the evaluator, the `code-writer` plan row or the code-review line 298 sentences, and `path_floor_reviewers` returns no reviewer for a plan file before any other check — anchors: row36 — `/plan-review` never hands either file to a reviewer as a plan (row 47), so exempting it left its prose reviewed by no arm, while the evaluator's floor and the prose row already treat both names as instruction files. A plan named like a test file met the test-code floor, against the plan row's None (row 48). Two alternatives were set aside. Keeping the two names in the plan set with only the placement read leaves their prose unreviewed. Gating only the `.md` branch's prose entry on the plan check leaves `staff-sdet` on a plan named `test_*.md`. — superseded by row52: the `CLAUDE.md` and `AGENTS.md` exclusion from the plan set, with the reasons and the first alternative given for it
Row 47 [assumption]: `/plan-review` hands `comment-discipline-reviewer` one `plan_path:`, the plan file from its Step 1. The evaluator's floor and `code-writer`'s prose row name the placement reviewer for any `CLAUDE.md` or `AGENTS.md` [verified: claude-skills/skills/plan-review/ROUTING.md:37-38; claude/.claude/hooks/evaluate-code-writer-self-review.py:144-145; claude/.claude/agents/code-writer.md:182] — anchors: row46 — superseded by row52: "for any `CLAUDE.md` or `AGENTS.md`", since a plan file of either name gets no floor reviewer
Row 48 [assumption]: `_is_test_code` matches a basename starting `test_` whatever its extension, and `path_floor_reviewers` runs it before the `.md` branch, so a plan named `test_*.md` got `staff-sdet` [verified: claude/.claude/hooks/evaluate-code-writer-self-review.py:102-104, :130-131] — anchors: row46
Row 49 [mechanism]: the design record states the plan-file exemption's real reason and the plan-review gate's real coverage, and the `code-writer` plan row says only None — anchors: row36 — the read the exemption drops is `comment-discipline-reviewer`'s, whose Scope already puts a plan file in a diff outside its lane (row 15), so the exemption drops no reviewer whose lane covers a plan in a diff. The earlier wording, that `/plan-review` reviews a plan's prose before it is committed, fails for a plan edit made after approval and committed before the gate next fires (row 50). Row 17's spawn during `/plan-review`, before the plan's first commit, is unchanged. Two alternatives were set aside. A commit-time arm that refuses a commit staging an unreviewed plan closes a gap that predates this plan and that the exemption does not widen, so it is a change of its own. Stating the gate's coverage in the row as well would restate the design record in an agent spec whose reader acts only on None. — superseded by row52: "the read the exemption drops is `comment-discipline-reviewer`'s", which leaves out the placement read it also drops for a plan file named `CLAUDE.md` or `AGENTS.md`
Row 50 [assumption]: `require-plan-review.sh` gates only Write, Edit, MultiEdit and ExitPlanMode, exempts a write whose target is a plan file, and counts a plan only while it is untracked or differs from HEAD, so a plan edit committed through Bash before the session's next gated call never meets it [verified: claude/.claude/hooks/require-plan-review.sh:79-82, :201-206; claude/.claude/hooks/_lib.sh:1032, :1065-1077] — anchors: row49
Row 51 [assumption]: The single-quoted `--title '<title>'` in step 8's chained call stays in this plan's scope [engineer-verified: "Keep it (Recommended)"] — anchors: root
Row 52 [assumption]: A plan file is exactly the plan-review gate's set, a `.md` or `.txt` directly under the repository root's `.claude/plans/`, with no `CLAUDE.md` or `AGENTS.md` exception [engineer-verified: "Gate's set (Recommended)"] — anchors: root
Row 53 [assumption]: The design record's corrected statement of the plan-review gate's coverage stays in this plan's scope, and a commit-time plan-review check leaves it [engineer-verified: "Keep it (Recommended)"] — anchors: root
Row 54 [mechanism]: a parity test runs one candidate path list through `_is_plan_file` and through `_lib_active_plan_files` — anchors: row52 — `_is_plan_file`'s docstring says it mirrors the gate's pathspecs, and no test yet ties the two (row 55). Copying `_active_plan_files` into the evaluator's test file was set aside, because CLAUDE.md's single-source-of-truth rule excludes a second test file's copy of a helper. The test imports it from `.test_marker_lib`, as the file already imports `_declared_tool_names` from `.test_agent_roster`. — superseded by row58: "The test imports it from `.test_marker_lib`, as the file already imports `_declared_tool_names` from `.test_agent_roster`."
Row 55 [assumption]: `test_marker_lib.py`'s `_active_plan_files` shells out to the real `_lib_active_plan_files` and returns the CompletedProcess, and `TestLibIsRepoPlanFile` already checks a `_lib.sh` plan predicate against the gate's set on one candidate list. No test in `test_send_back_skipped_self_review.py` names `_is_plan_file` or `_active_plan_files` [verified: claude/.claude/hooks/tests/test_marker_lib.py:109-121, :1903-1937; claude/.claude/hooks/tests/test_send_back_skipped_self_review.py:32; grep for `_is_plan_file` and `_active_plan_files` in test_send_back_skipped_self_review.py matched nothing] — anchors: row54
Row 56 [assumption]: The evaluator takes the repository root from the nearest ancestor holding a `.git` entry, while the plan-review gate takes it from `git -C "$CWD" rev-parse --show-toplevel`. The parity test passes one repository to both, so it ties the path shape and not the root [verified: claude/.claude/hooks/evaluate-code-writer-self-review.py:365-389; claude/.claude/hooks/require-plan-review.sh:95; docs/design-decisions/code-writer-self-review-send-back.md:66] — anchors: row54
Row 57 [assumption]: `/plan-review` reviews the one plan its Step 1 picks. `/code-review` puts every changed `.claude/**` file in its Claude Code config domain and routes any `CLAUDE.md` or `AGENTS.md` to `ai-instruction-and-memory-files`, and `require-code-review.sh` exempts no `.claude/plans/` path [verified: claude-skills/skills/plan-review/SKILL.md:47-52; claude-skills/skills/code-review/SKILL.md:18, :211-215; grep for `plans` in claude/.claude/hooks/require-code-review.sh matched nothing] — anchors: row49
Row 58 [mechanism]: the parity test runs `_lib_active_plan_files` through `_run_lib_call` from `_lib_sh_helpers.py` — anchors: row54 — that module is the hooks tree's plain shared helper for `_lib.sh` tests and adds no `_config` import edge (row 59). Three alternatives were set aside. Importing `_active_plan_files` from `.test_marker_lib` pulls in `test_config_lib`, an importer of `_config` that `select-tests.py` does not declare for this test file. Moving `_active_plan_files` into `_lib_sh_helpers.py`, or declaring the edge in `select-tests.py`, adds a file to this approved plan's Critical files. Copying `_active_plan_files` is the second test file's copy that row 54 already set aside.
Row 59 [assumption]: `_lib_sh_helpers.py`'s `_run_lib_call` sources `_lib.sh` and runs one statement, and the module imports only the standard library, pytest and `helpers`, which `test_send_back_skipped_self_review.py` already imports. `test_marker_lib.py` imports `test_config_lib`, which `HOOKS_TESTS_IMPORTING_CONFIG` lists as a `_config` importer, and that list does not name `test_send_back_skipped_self_review.py` [verified: claude/.claude/hooks/tests/_lib_sh_helpers.py:1-38; claude/.claude/hooks/tests/test_send_back_skipped_self_review.py:20; claude/.claude/hooks/tests/test_marker_lib.py:34; claude/.claude/scripts/select-tests.py:337-342; claude/.claude/hooks/tests/test_lib_diff_size.py:86 passes its paths as environment variables] — anchors: row58
Row 60 [mechanism]: an upper-case-extension candidate, `.claude/plans/h.MD`, in the floor table and the parity list — anchors: row54 — no lower-case candidate fails if `_is_plan_file` starts folding case, which would exempt a file the gate never counts (row 61). The floor row pins `_is_plan_file`'s case sensitivity in-process on every platform, and the parity candidate pins the gate's agreement. Recording the residual with no candidate was set aside, because it leaves that drift untested.
Row 61 [assumption]: `path_floor_reviewers` lowercases the extension before its `.md` branch, while `_is_plan_file` compares the name case-sensitively, so `.claude/plans/h.MD` keeps the prose reviewer [verified: claude/.claude/hooks/evaluate-code-writer-self-review.py:113-116, :128, :141-143] — anchors: row60
Row 62 [assumption]: git matches the gate's `:(glob)` pathspecs case-sensitively on macOS with `core.ignorecase=true`, as on Linux, so `.claude/plans/h.MD` is in neither set on either platform [unverified] — anchors: row60
Row 63 [assumption]: `branch-divergence-status.sh` prints `Base branch: <name>` only for a name `_lib_stack_base_name_shape` accepts, whether the name comes from a configured `gh-merge-base` key or from an open PR's base. That check accepts only A-Z, a-z, 0-9, `.`, `_`, `/` and `-`, with no leading `-`. Step 6 runs that script through `git-feature-branch-sync`'s detection recipe [verified: claude/.claude/hooks/_lib.sh:1528-1560, :1568-1575; claude/.claude/scripts/branch-divergence-status.sh:74-81, :119-131, :158-159; claude-skills/skills/ready-for-review/SKILL.md:126; claude-skills/skills/git-feature-branch-sync/SKILL.md:40] — anchors: row44
Row 64 [assumption]: `claude-skills/skills/tests/_skill_md_helpers.py` joins this plan's Critical files [engineer-verified: "Keep it (Recommended)"] — anchors: root
Row 65 [assumption]: This plan goes ahead at its `Projected diff:` without a split [engineer-verified: "Proceed anyway"] — anchors: root
Row 66 [mechanism]: when a gate denies step 8's preflight command or chained call because of words in the summary, step 8 rewrites the summary without them and runs the preflight command again for a fresh `TITLE` line, instead of halting — anchors: row21 — the summary is the only text in either call that step 8 writes in its own words (row 21), so a denial over it has a remedy inside step 8, and the redaction gate's own deny text prescribes a rewrite before retrying (row 67). Its bound has three parts. The rewrite changes only the summary. The chained call, the only one that sends the title to GitHub, is a new Bash call on every retry, and the redaction gate scans its whole command string again, summary and `--title` value included (row 25). A denial over anything other than summary words is outside the clause. Two alternatives were set aside. Halting hands the engineer a rewording the session can write itself, while the gate's opt-in note sends content to the human only when it "cannot be reworded" (row 67). Rewording only the `--title` value would send `gh` a title the preflight never checked, because step 8 writes the `TITLE` line's value there. — superseded by row69: the whole row, its trigger "a gate denies step 8's preflight command or chained call because of words in the summary" and its three-part bound included
Row 67 [assumption]: In a repository whose working tree holds `.claude/private-projects-optin`, the redaction gate scans step 8's chained call, and scans the standalone preflight command only when the summary itself spells a command the gate guards. Without the marker it scans neither call. The gate strips quotes first, so the summary's words count even though step 8 single-quotes it. The functions cited below decide which spellings count, and this row does not restate their word rules. Three named examples are `gh pr create`, `gh api` with a request-body flag such as `-X POST`, and `git commit` while the index differs from HEAD. Its tracker-ID deny names the remedy, "Rewrite the commit message / staged content / PR body / issue body / gh api body without the tracker ID before retrying", and appends the opt-in note, which says "Reword the content; if it cannot be reworded, stop and ask the human." [verified: claude/.claude/hooks/deny-private-project-refs.sh:325 (quote strip), :376-403 (`fragment_gh_gated_surface`), :422-455 (fragment loop, with the `gh api` body-flag check at :435-452), :462-471 (commit-conclusion check), :473-475 (exit with no gated command), :486 (opt-in exit), :624-631 (whole-index guard), :683 and :763 (command added to the scan), :487 and :865 (deny text); claude/.claude/hooks/_lib.sh:1977-1990 (`_lib_fragment_invokes_git`), :2041-2072 (`_lib_git_argv_from_subcmd`), :2077-2082 (`_lib_extract_git_subcmd`), :2463-2472 (`_lib_gh_api_call_is_mutating`), :2838-2858 (`_lib_fragment_concludes_commit_shape`), :2870-2921 (`_lib_command_concludes_commit_shape`), :2933-2936 (`_lib_command_concludes_commit`), :2993-3030 (`_lib_tool_argv_from_subcmd`)] — anchors: row66
Row 68 [assumption]: Step 8's rewrite of the summary after a gate denial (row 66) stays in this plan's scope [engineer-verified: "Keep it (Recommended)"] — anchors: root
Row 69 [mechanism]: step 8's summary rewrite after a redaction-gate denial of the chained call — anchors: row21 — step 8 rewrites the summary only when the redaction gate denies the chained call by listing tracker IDs or blocklist entries that all appear in the summary. Each rewrite keeps out every term that any such denial in step 8 listed, rather than respelling it. Step 8 then runs the preflight command again for a fresh `TITLE` line. It halts with any other denial of the preflight command or the chained call. The summary is the only text in either call that step 8 writes in its own words (row 21), so a denial over it has a remedy inside step 8. This row carries row 68's scope decision forward from superseded row 66: step 8 still rewrites the summary after a gate denial, now only after the redaction-gate denials named here. Step 8 composes none of the PR body, so a denial over body content has no remedy there (row 72). The redaction gate's tracker-ID and blocklist denials list the terms they matched, while its structural denial lists none and does not say which surface matched (row 70). The trigger is therefore decided from the deny text alone. A denial that lists a term the summary does not hold, such as the branch's `<TICKET-ID>` in the `--title` value or a term only in the body, halts. A respelled term still identifies what the gate denied, and the gate's patterns miss it (row 70). The chained call is the only one that sends the title to GitHub. Every retry runs it as a new Bash call, whose whole command string the redaction gate scans again, summary and `--title` value included (row 25). The bound is that each firing removes from the summary at least one term no earlier denial listed. The trigger needs every listed term in the summary, and no rewrite may hold a term an earlier denial in step 8 listed, so every term a firing lists is new. Step 8 therefore rewrites at most once per distinct term the denials list, and its summaries cannot cycle. Row 73 holds the cases where a rewrite ends in another denial, and row 74 holds why the trigger names only the chained call. Six alternatives were set aside. (1) Halting on every denial hands the engineer a rewording the session can write itself, while the gate's opt-in note sends content to the human only when it "cannot be reworded" (row 67). (2) Rewriting after any gate's denial over summary words applies a remedy only the redaction gate prescribes, and `deny-credential-bash-reads.sh` tells the session to ask the user instead (row 71). (3) Leaving out only the current denial's terms lets a rewrite bring back a term an earlier denial listed, so two rewrites can swap terms without end. (4) Capping the number of rewrites adds a second stop, with a count no source fixes, to a loop the bound above already ends. A cap of one would also halt on a summary step 8 can fix, such as one holding both a tracker ID and a blocklist entry. (5) Rewriting only when no listed term also appears in the body or the `--title` prefix would make step 8 repeat the gate's case-insensitive whole-word match against the body file, to save one rewrite that lets no term through. (6) Rewording only the `--title` value would send `gh` a title the preflight never checked, because step 8 writes the `TITLE` line's value there.
Row 70 [assumption]: The redaction gate's deny reason opens with "Blocked by redaction gate: ". Only the fallback for a jq encode failure or timeout prints a line of its own ahead of that reason. The gate runs its tracker-ID scan, then its structural detectors, then its blocklist, and the first that matches denies and exits, so one denial never lists a later tier's terms. Its tracker-ID denial lists only the first five matched tokens in sort order, with no sign of any more, and its blocklist denial lists each matched entry with up to three matching lines. Its structural denial names only the detector and every surface the gate scans, and says "The matched text is not shown here". The tracker-ID pattern `\b[A-Z]{2,}-[0-9]+\b` misses a respelled ID such as `PROJ 123` or `PROJ_123`, and the blocklist's whole-word match misses a split or shortened entry [verified: claude/.claude/hooks/_lib.sh:426, :439; claude/.claude/hooks/deny-private-project-refs.sh:288, :294-295, :310, :856-866, :918-934, :966-983] — anchors: row69
Row 71 [assumption]: `deny-credential-bash-reads.sh` matches a credential-shaped name such as `.env` or one of the four default SSH private-key file names its pattern lists, anywhere in a Bash command's quote-stripped text, so a summary holding one denies either step 8 call. Its deny text tells the session to ask the user to run the command in a separate terminal, not to reword it [verified: claude/.claude/hooks/deny-credential-bash-reads.sh:68, :76, :84-86; claude/.claude/hooks/_lib.sh:4743] — anchors: row69
Row 72 [assumption]: Step 8 composes none of the PR body. Its paragraph says "The body is step 5's file; this step composes none of its own." [verified: claude-skills/skills/ready-for-review/SKILL.md:150] — anchors: row69
Row 73 [assumption]: Three cases make a step 8 rewrite end in another redaction-gate denial. (1) A sixth tracker ID shows only on the next denial, because of the tracker-ID denial's five-token cap (row 70). Step 8 rewrites again only if every term that denial lists is in the summary (row 69), so it halts if the sixth ID is not. (2) A summary holding both a tracker ID and a blocklist entry takes two rewrites, because each denial lists only one tier's terms (row 70). (3) A listed term the summary shares with the body or the `--title` prefix meets the trigger and costs one rewrite. The gate reads the `--body-file` contents into the same scan as the command string, so the next denial lists that term again and step 8 halts. None of the three lets a term through, because every retry meets the rescan row 69 states [verified: claude/.claude/hooks/deny-private-project-refs.sh:689-712] — anchors: row69
Row 74 [mechanism]: step 8's rewrite trigger names only the chained call — anchors: row69 — the redaction gate scans the standalone preflight command only when the summary itself spells a command shape the gate guards, such as `gh pr create` (row 67), and a denial there halts. That halt lets no term through. It costs an engineer round-trip that a rewrite could have saved only on a summary holding both such a phrase and a term the gate denies. Any other standalone denial, such as one over a staged-diff term when the summary spells a commit phrase, costs a round-trip whether or not the trigger covers that command. One alternative was set aside. Extending the trigger to a redaction-gate denial of the standalone preflight command adds a second trigger to step 8's sentence only to save that round-trip.

## Critical files

Three `code-writer` dispatches, one per change, run in sequence. The file sets are disjoint apart from two shared files:

- `CHANGELOG.md`, to which each dispatch adds its own bullet under `## [Unreleased]` → `### Changed`;
- `code-file-size-exceptions.toml`, where Dispatch 2 edits only the `test_send_back_skipped_self_review.py` row and Dispatch 3 only the `claude/.claude/tests/helpers.py` row.

Each dispatch's verification command is `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py`.

Dispatch 1 — A, ledger marker and same-decision entries:
- `claude-skills/skills/plan-it/SKILL.md` — the line 134 lead-in, the one-line **Superseded rows.** bullet, the two line 102 sentences, and the deletion of line 148 with the blank line before it. The file ends at 199 lines.
- `claude-skills/skills/plan-it/REFERENCES.md` — one grammar fence line and two sentences.
- `claude-skills/skills/plan-review/ROUTING.md` — one paragraph added after line 81. Line 81, § "Reconciliation" and lines 37-42 stay unchanged.
- `claude-skills/skills/plan-review/SKILL.md` — line 262's last sentence, plus the **Same-decision findings.** paragraph and its bullets.
- `claude-skills/skills/plan-review/REFERENCES.md` — one sentence in § "Finding-enumeration requirement".
- `claude-skills/skills/tests/_skill_md_helpers.py` — add one constant, `_SUPERSEDED_ROW_MARKER = " — superseded by row<N>: "`, the row ending plan-it tells a plan author to write and ROUTING.md's marker paragraph triggers on. `test_plan_pipeline_skills.py` imports it for the producer pin on plan-it, and `test_review_dispatch_contracts.py` imports it for the consumer pin on ROUTING.md, so the two sides stay equal. A value two test files must keep equal is defined once in a shared test module (`test-conventions/SKILL.md` § "6. Test data").
- `claude-skills/skills/tests/test_plan_pipeline_skills.py`:
  - Re-pin the `review_findings_return_bullets` entry (lines 272-285) to the new line 102 sentences (row 29).
  - Add a `superseded_rows_bullet` entry to `_PINNED_PLAN_IT_STEP5_SCRIPT_CLAUSES`. It pins plan-it's whole **Superseded rows.** bullet inside Step 5's section, with `_SUPERSEDED_ROW_MARKER` interpolated, and the map's test bounds it on the right, so text appended to the bullet fails the pin.
- `claude-skills/skills/tests/test_review_dispatch_contracts.py`:
  - Rename `_DECLARATION_WIRING_CLAUSES` (line 511) to `_EXACTLY_ONCE_SECTION_CLAUSES`, its case-id helper `_declaration_wiring_case_id` to `_exactly_once_clause_case_id`, and `test_declaration_wiring_present_in_review_skills` to `test_review_clause_occurs_exactly_once_in_its_section`. The tuple now pins clauses that are not declaration wiring, and the test still pins each clause exactly once in its section.
  - Add two pins to `_EXACTLY_ONCE_SECTION_CLAUSES`:
    - ROUTING.md § "Ledger cross-check": the whole marker paragraph, with `_SUPERSEDED_ROW_MARKER` interpolated, so the B5 sentence and the flag-to-human sentence are pinned along with the no-finding sentence;
    - plan-review/SKILL.md § "Output format" (`_PLAN_REVIEW_OUTPUT_HEADING`): the whole **Same-decision findings.** paragraph, its three bullets included.
  - Hoist line 421's local `"## Ledger cross-check"` into the module constant `_ROUTING_LEDGER_CROSS_CHECK_HEADING`, which both sites use.
  - Reword the test docstring's first line to match the new name, and add one sentence naming the two pins.
- `CHANGELOG.md`

Dispatch 2 — C, plan files out of the diff-based comment-discipline arms:
- `claude-skills/skills/code-review/SKILL.md` — the line 298 Spawn/invoke cell only.
- `claude-skills/skills/tests/test_review_scope_rules.py` — beside `test_comment_discipline_row_points_to_its_deferral` (line 579), add a tripwire asserting the row text carries the new sentence verbatim. Reuse `_skill_file` and `_scope_exempt_change_type_row_text`.
- `claude/.claude/agents/code-writer.md` — the new domain-table row above "Any other file", and step 5's lines 133-136 reworded in place with no added line.
- `claude/.claude/hooks/evaluate-code-writer-self-review.py` — `_is_plan_file` with its docstring's root sentence, the early return in `path_floor_reviewers` and its docstring, R2 in `assess`, and the docstring's R2 line. The `.md` branch ends with no change from the merge base.
- `claude/.claude/hooks/tests/test_send_back_skipped_self_review.py`:
  - Add rows to the `test_path_floor_reviewers_table` parametrize list (lines 69-103):
    - `.claude/plans/a.md`, `.claude/plans/CLAUDE.md`, `.claude/plans/test_a.md` and `.claude/plans/test_a.txt` → no reviewer
    - `.claude/plans/test_a.py` → `staff-sdet`
    - `.claude/plans/h.MD` → `comment-discipline-reviewer` (rows 60, 61)
    - `.claude/plans/sub/a.md` → `comment-discipline-reviewer`
    - `pkg/.claude/plans/a.md` → `comment-discipline-reviewer`
    - `docs/plans/a.md` → `comment-discipline-reviewer`
    - `.claude/plans-old/a.md` → `comment-discipline-reviewer`
    - `/repo/.claude/worktrees/b/.claude/plans/a.md` → `comment-discipline-reviewer`, because the exemption takes only the repository-relative form
  - Beside `test_path_floor_reviewers_table`, add a parity test modeled on `TestLibIsRepoPlanFile` (row 55):
    - In a repository from `init_git_repo_with_commit`, write one untracked file at each candidate path: `.claude/plans/a.md`, `.claude/plans/b.txt`, `.claude/plans/c.rst`, `.claude/plans/a.py`, `.claude/plans/CLAUDE.md`, `.claude/plans/test_a.md`, `.claude/plans/h.MD`, `.claude/plans/sub/d.md`, `pkg/.claude/plans/e.md`, `docs/plans/f.md` and `.claude/plans-old/g.md`. No two candidates match under `casefold()`.
    - Run `_run_lib_call('_lib_active_plan_files "$TEST_REPO_ROOT" ""', env=...)`, with `TEST_REPO_ROOT` set to the repository in a copy of `os.environ`, as `test_lib_diff_size.py:86` passes its paths. Import `_run_lib_call` from `._lib_sh_helpers` (row 58).
    - Assert that the call exits 0 and that its output lines, as a set, equal the candidates `_is_plan_file` holds. `.claude/plans/h.MD` is expected in neither set (row 62).
    - The implementation's local `select-tests.py` run on macOS settles row 62 there, and CI settles it on Linux. A failure on `.claude/plans/h.MD` on macOS alone means git folds case there, so the gate counts a file the evaluator does not exempt, which is the strict direction. Keep `_is_plan_file` case-sensitive and report the failure: it changes the test's expectation, not the evaluator.
  - Beside `test_catch_all_requires_a_read_backed_ledger_line_when_a_path_changed` (line 1171), add `assess`-level cases, each with a re-read after the last edit:
    - An edit only to `.claude/plans/a.md`, and one only to `.claude/plans/a.txt`, each with the report `done`, is clean.
    - The `.md` edit plus one to `src/a.py` still fails R2.
    - An edit only to `.claude/plans/a.py` still fails R2.
    - An edit only to `pkg/.claude/plans/a.md` fails R2 and R4, so the expected `failed` field is `R2,R4`. Its floor reviewer, `comment-discipline-reviewer`, has no ledger line or Read.
    - An edit only to a one-segment `a.py` at the repository root still fails R2 and raises nothing.
  - Add two unit-level negative controls for the invariant that a plan-only edit is exempt only from the path floor and R2. Without them, an evaluator that returned early on every plan-only diff would pass every case above:
    - `test_plan_only_edit_with_no_trailing_reread_fails_r5`: an edit only to `.claude/plans/a.md`, with the report `done` and no re-read after the edit, fails R5.
    - `test_plan_only_edit_whose_ledger_names_an_unread_reviewer_fails_r3`: an edit only to `.claude/plans/a.md`, re-read after the edit, whose ledger names `staff-backend-engineer` with no Read of that reviewer's file, fails R3.
  - In `test_domain_table_maps_code_writer_floor_rows_to_the_evaluator_reviewers` (line 705), pin the plan row's names to `[]`.
  - Reuse `workspace.make_file`, `workspace.evaluate`, `_edit_call`, `_read_call`, `_assess` and `init_git_repo_with_commit`.
- `docs/design-decisions/code-writer-self-review-send-back.md` — § "The floor, the catch-all, and no skip", lines 60-62, and the `clean` row of § "Log verdicts", line 92.
- `code-file-size-exceptions.toml` — the `test_send_back_skipped_self_review.py` row's ceiling only.
- `CHANGELOG.md` — the C bullet names no `CLAUDE.md` or `AGENTS.md` exception and claims no `/plan-review` check before commit.

Dispatch 3 — D, descriptive PR title:
- `claude/.claude/scripts/pr-create-preflight.py` — reuse `_derive_title`, `_require_plain_title` and the existing condition order unchanged. The docstring's Sink rule paragraph changes one word, "double-quoted" to "single-quoted". The docstring also gains the paragraph after the conditions list on the two `not-plain-word` stops, and the other docstring edits § Approach lists.
- `claude/.claude/tests/helpers.py` — add four constants, each the one definition of a step 8 value that both test files below use:
  - `PR_TITLE_MAX_CHARACTERS = 70`, the title cap;
  - `PR_TITLE_CHARACTER_LIST = "A-Z a-z 0-9 . _ : - and space"`, the title character set;
  - `PR_TITLE_STOP_REASON_CODE = "not-plain-word"`, the code of the title stop step 8 rewrites the summary on;
  - `SINGLE_QUOTED_WORD_APOSTROPHE_ESCAPE = "'\\''"`, what step 8 writes for each `'` inside its single-quoted summary word.
- `code-file-size-exceptions.toml` — the `claude/.claude/tests/helpers.py` row's ceiling only.
- `claude/.claude/scripts/tests/test_pr_create_preflight.py`:
  - Usage: replace the `create-two-paths` usage case with a four-word `create` call. In `test_the_usage_line_is_the_fixed_sentence_and_echoes_no_argument`, use that call and spell the expected line out as `REASON: usage: pr-create-preflight.py ticket | pr-create-preflight.py create <body path> [<summary>]`.
  - Summary cases that spell the expected `TITLE` literals out, as `TestTitle`'s table does:
    - a ticket branch prepends the prefix;
    - a branch with no ticket ID gives the summary alone;
    - repeated, leading and trailing spaces collapse;
    - on a `TICKET-1/x` branch, whose prefix is 10 characters:
      - a 60-character summary prints its 70-character title whole;
      - a 61-character summary prints the title cut at its last whole word. Cutting the summary alone and then prepending would print 71 characters, so this case tells the two orders apart;
      - `test_the_summary_literals_have_the_lengths_the_rows_name` asserts that the 60- and 61-character summary literals and the 70-character title literal have those lengths;
    - a summary replaces a slug the sink rule would refuse.
  - Summary stops, each asserting the whole line `REASON: not-plain-word: the title is empty or holds a character outside A-Z a-z 0-9 . _ : - and space.` That line is spelled out once as a module constant whose reason code and character list come from `helpers.PR_TITLE_STOP_REASON_CODE` and `helpers.PR_TITLE_CHARACTER_LIST`:
    - an empty third word, `["create", <body>, ""]`;
    - a summary of spaces only;
    - a summary holding a tab, a newline, `'`, `"`, `$` or a backtick.
  - Add a summary stop to the stop-scenario list.
  - Add `test_the_path_stop_line_does_not_name_the_title`, a unit-level negative control for step 8's title-versus-path test. On a relative body path it asserts exit status 3, the path stop's sentence, and that the whole line does not contain "title". Without it, a path sentence that came to name the title would make step 8 rewrite the summary on every bad body path instead of halting.
  - `TestProcessBoundary`:
    - Extract `_run_create_chain`, which runs `<script> create <shell words> && echo reached` through `bash -c`. Move `test_a_stop_ends_an_and_chain_before_the_next_command_runs` onto it, and run the chain cases below through it.
    - One case passes a summary through argv.
    - Two `bash -c` cases run step 8's chain shape, `create '<body>' '<summary>' && echo reached`. One helper builds the single-quoted summary word, writing each `'` as `helpers.SINGLE_QUOTED_WORD_APOSTROPHE_ESCAPE`. One summary holds one `'`. The other holds two, with `$(touch <marker path>)` between them.
    - Each asserts exit status 3, the title's whole `not-plain-word` line, and no `reached`. The second also asserts that the marker file does not exist.
    - A positive control builds the two-`'` word with a bare `'` in place of the escape and asserts that the marker file exists, so the second case's marker assertion can fail.
    - Model them on `test_a_stop_ends_an_and_chain_before_the_next_command_runs`, with no `shlex.quote` on the summary.
  - `TestSkillContract`'s step 8 test: drop its command-text assertions, which `test_ready_for_review_skill.py` owns. Replace its `create`-mode check with one asserting that step 8 holds `f"{_SCRIPT_PATH.name} {preflight._MODE_CREATE} '"`, which binds step 8 to the script's real file name and mode. Keep its `TITLE` and `REASON` key checks.
  - Tie the four `helpers` constants to the script's behaviour:
    - `TestSinkRule` expands `PR_TITLE_CHARACTER_LIST` into a character set and asserts it equals `_TITLE_ALLOWED_CHARACTERS`, the set its code-point sweep holds `_require_plain_title` to.
    - A `TestSummary` case builds a title exactly `PR_TITLE_MAX_CHARACTERS` long and one a character longer, and asserts the first prints whole and the second is cut. `TestTitle`'s length checks also use `PR_TITLE_MAX_CHARACTERS`.
    - `test_title_rule_refuses_a_hazard_inside_an_accepted_value` and the stop-scenario list's title rows use `PR_TITLE_STOP_REASON_CODE`.
    - `test_ready_for_review_skill.py` pins step 8's text against all four values.
  - Reuse `_run_main`, `_run_script`, `_child_env`, `_write_body`, `plain_tmp_path` and the `repo` fixture.
- `claude-skills/skills/ready-for-review/SKILL.md` — the step 8 paragraph (line 150) only, kept on one line. Replace the staged paragraph's last sentence, which starts "When a gate denies the preflight command", with the third fence in § Approach, word for word.
- `claude-skills/skills/tests/test_ready_for_review_skill.py` — re-pin `step8_runs_create_mode_then_chains_it_ahead_of_pr_creation` (lines 351-367) to the new paragraph. Build the compose sentence's cap and character list, the `'\''` escape and the `not-plain-word` code from the four `helpers` constants above. The pin ends with the third fence's three sentences, word for word, in place of the staged pin's "When a gate denies the preflight command" sentence. This module owns the step 8 command text.
- `docs/scripts.md` — the line 386 usage and the `create` clause.
- `claude-skills/skills/pr-description/REFERENCES.md` — lines 199-203 should say the title grammar is `<TICKET-ID>: <summary>`, set in `/ready-for-review` step 8.
- `CHANGELOG.md` — the D bullet's sub-bullet that starts "When the sink rule refuses the title" reads: "When the sink rule refuses the title, or the redaction gate denies the PR-creation call over tracker IDs or blocklist entries that all appear in the summary, step 8 rewrites the summary and re-runs the command instead of halting. Step 8 halts on any other denial."

Projected diff: about 547 changed lines (465 added, 82 deleted), measured with `git diff --cached --numstat -- . ':(exclude).claude/plans'`.

## Verification

- Run `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py` after each dispatch and at the end. It must select and pass:
  - `test_reconciliation_block_consistency.py`, unchanged and still passing, which proves both Reconciliation blocks are untouched;
  - `test_review_dispatch_contracts.py`, whose plan-review site case proves the `plan_path:` spawn text is intact, and whose code-review site case proves the row 298 cell gained no field token or forbidden phrase;
  - `test_plan_pipeline_skills.py`, `test_review_scope_rules.py`, `test_skill_citation_grammar.py`, `test_send_back_skipped_self_review.py`, `test_pr_create_preflight.py` and `test_ready_for_review_skill.py`;
  - `test_hook_alignment.py` and `test_require_ready_for_review.py`, which each count `gh pr create --title` in ready-for-review/SKILL.md. A selection that misses either is a `select-tests.py` rule-table gap: report it, and run the missed file with `scripts/venv-run.sh pytest <path>`.
- `scripts/venv-run.sh ruff check claude/.claude/scripts/pr-create-preflight.py claude/.claude/hooks/evaluate-code-writer-self-review.py claude/.claude/scripts/tests/test_pr_create_preflight.py claude/.claude/hooks/tests/test_send_back_skipped_self_review.py claude-skills/skills/tests/test_ready_for_review_skill.py claude-skills/skills/tests/test_review_scope_rules.py claude-skills/skills/tests/test_plan_pipeline_skills.py claude-skills/skills/tests/test_review_dispatch_contracts.py claude-skills/skills/tests/_skill_md_helpers.py claude/.claude/tests/helpers.py`
- `wc -l claude-skills/skills/plan-it/SKILL.md claude-skills/skills/ready-for-review/SKILL.md claude-skills/skills/code-review/SKILL.md` prints 199, 200 and 550.
- `git diff -- claude-skills/skills/plan-review/ROUTING.md` shows one added paragraph in § "Ledger cross-check" and no other change.
- `git grep -n -e 'reviews its prose before' -e 'plan review covers' -e 'double-quoted' -- claude/.claude/scripts/pr-create-preflight.py claude/.claude/agents/code-writer.md docs/design-decisions/code-writer-self-review-send-back.md` prints nothing.
- `git grep -n 'placement read for a' -- CHANGELOG.md claude/.claude/agents/code-writer.md docs/design-decisions/code-writer-self-review-send-back.md` prints nothing.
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
- Rewording the PR body inside step 8 after a denial over body content. The body is step 5's file, so step 8 halts on that denial (rows 69, 72).
- A commit-time check that a committed plan edit had `/plan-review`. That gap predates this plan, and the `code-writer` plan-file exemption does not widen it (row 49).
- Re-quoting step 8's `--base "<name>"`. Its value is the name on step 6's `Base branch:` line, not words the session composes. `_lib_stack_base_name_shape` is the control: `branch-divergence-status.sh` prints that line only for a name the check accepts, A-Z, a-z, 0-9, `.`, `_`, `/` and `-` with no leading `-` (row 63). Step 1's rule (ready-for-review/SKILL.md:54) covers only the key step 1 sets. Row 44's case, a session writing its own words into the title, does not arise there.
- Matching the evaluator's repository root to the plan-review gate's. The design record's § "Repository membership by `.git` walk-up" keeps the walk-up, and the `_is_plan_file` docstring records that the two sets agree only where the roots match (row 56).
