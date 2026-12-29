# Plan: `compare` for `correction-labels`

## Context

Goal: let an engineer see where the two `correction-labels` labeler passes disagree, and what both flagged, with a new `compare` action.

Ask: "Isn't there a more sensible way to do this? Like have multiple classifiers from different model families and then show me the ones where they disagree?" (carried from a handoff, confirmed via label "Yes, still the goal")

Problem: `plan --pass second` can label a candidate file a second time, but no action reads the second pass's labels. Why now: PR 2 has merged. Intended outcome: one command prints the group counts, a summary of what both passes flagged and the replies the passes dispute, each with a short cut of the agent text that came before it.

Series: the design of record is `.claude/plans/correction-labels-second-pass.md` (Approach, "Part 3" and "How it ships"), cited below as the design plan. PR 1 (problem counts) and PR 2 (`--pass` and the model check) are merged. This plan is for PR 3 (`compare`, its tests and docs). One PR follows: PR 4 (the skill's new flow), with its own plan.

## Approach

`correction-labels compare FILE... [--page K]` reads both passes' labels and prints three things: the counts, a short summary of the problems both passes name, and pages of the replies they dispute. It asks the engineer nothing. It is a small new module on top of what `correction_labels.py` already does for `plan` and `report`.

This is what a finished run prints after the notice and the batch and model lines. The text and numbers are invented, and the final wording is the implementer's:

```text
compared 12; left out: unlabelled 1, cannot_judge 2, quote not found 0
problems: same in both 3; disputed 4 (first only 2, second only 1, different 1); none in either 5
acts: same in 9 of 12
both passes: unclear 2 | "what does that mean?" | "which one?"
both passes: too_much 1 | "shorter please"
disputed 1-4 of 4
/folder/a.jsonl line 5 unit 0 | first: correction; problems: omitted; quote: "you left out the test" | second: decision; problems: none | agent text: "…so I skipped the test run." | reply: "you left out the test, fix it"
```

**What it compares.**
- A unit is left out, and counted, under the first of these that applies: a pass left it unlabelled, a pass gave `cannot_judge`, or a pass named a problem whose quote was not found.
- A compared unit is one of three kinds:
  - same: both passes name the same problems, in any order;
  - disputed: the two sets of problems differ, even when they share one (row 17). The count splits these into units where only the first pass names a problem, only the second does, or both do ("different" in the example);
  - neither pass names a problem.
- The acts get one count of how many compared units have the same act in both passes.

**What it prints, in order.**
1. The notice, stop lines and unreadable-files line, as `plan` prints them.
2. One batches line per pass, each naming its pass, then the `models:` line and its warnings, as `plan --pass second` prints them.
3. The counts.
4. The summary: one line for each problem that both passes gave the same unit, with the number of units and up to three of the first pass's quotes. A unit with two problems in common counts under both, and a problem that both passes gave a disputed unit counts here too.
5. A page of disputed replies in file order, each with its file, line and unit, both passes' act, problems and quote, the end of the agent's text, the whole reply, and any question.

**Pages.** They follow `report`'s rules: up to 10 to a page, cut at the output budget, the same lines above every page, and `--page 0` for no disputed reply. The summary still quotes the engineer on page 0, so neither the `--page` help text nor the doc says that page 0 holds no reply text. In both actions a negative `--page` exits 2 before any file or transcript is read.

**Exit codes.** They keep their meaning, over the batches of both passes:
- 0: every batch is complete, whether or not anything is disputed.
- 3: some batch is missing or incomplete. `compare` prints what the labels so far give.
- 4: a stop in either pass. `compare` prints items 1 and 2 only.

**Alternatives set aside.**
- The design plan's blind y/n set. The engineer chose against it (row 1).
- A `--pass second` flag on `report`. It would show the second pass's leads on their own and leave the engineer to match two lists by hand.
- Listing every unit whose acts differ. Only a problem makes a lead in `report`, so the count is enough to show how far the acts differ (row 15).

**Root:** The second pass's labels cannot be read, so nothing shows the engineer where two readings of the same replies differ.

**Givens:**
- The model that a dispatch requests is not guaranteed (`docs/auto-mode.md` § "Subagent delegation under auto mode"). The harness vendor sets this.
- The Bash tool returns only the first 2,000 bytes of an output over 30,000 bytes. The harness sets this, and the module's 25,000-byte budget stays below it.

**Ledger:**

1. `compare` lists where the two passes disagree and has no y/n step. [engineer-verified: "Disagreements only (Recommended)"] — anchors: root
2. `compare` shows a short, cut piece of the agent's text with each disputed reply. [engineer-verified: "Show it (Recommended)"] — anchors: root
3. The counts and the summary of what both passes flagged stay, with up to three quotes per problem. [unverified: the session's description of the option in row 1, and the design plan's row 22] — anchors: row1 — superseded by row14: that keeping the counts and the summary is unverified
4. Two passes disagree on a unit when at least one names a problem and they name none in common. The design plan only counted the units where both name different problems. Listing them costs no code, and a count alone would hide a disagreement. [unverified: a design choice] — anchors: row1 — superseded by row17: that the passes disagree only when they name no problem in common
5. A named problem whose quote was not found leaves the unit out. Reading it as "no problem" would list a false dispute whenever one labeler paraphrased the reply. [unverified: a design choice, from the design plan's row 11] `_quote_is_typed` is the test that `report` uses. [verified: `correction_labels.py:656-659`, `:706`] — anchors: row4
6. The agent's text is cut to its last 300 characters, with `…` in front when cut. The end is what the reply answers, and extraction keeps the end too. `user_input._truncate_prompt_text` keeps the start instead. `correction_candidates._Truncation.tail` adds the length of the text it is given, which is wrong for a field that extraction already cut. [verified: `user_input.py:107-114`; `correction_candidates.py:36`, `:308-311`, `:431`] That 300 characters are enough is [unverified]. — anchors: row2
7. The file check refuses a line whose `preceding_assistant_text` is not a string, as it does for the other fields the command reads, so every action refuses it. No extracted file is affected: every candidate line carries the string, for prompts and questions alike, and the field and schema version 1 came in one commit. [verified: `correction_candidates.py:411-440`; `git log -S` for each] — anchors: row6
8. `compare` gets its own module, `correction_labels_compare.py`, which imports `correction_labels`. `cli.py` attaches it to the action object that `_add_correction_labels_subparser` returns, and its own `func` default replaces the parent's. [verified: an argparse probe] Two lighter forms fail:
   - Keeping the code in `correction_labels.py` would pass the 1,000-line limit. That file has 857 lines [verified: `wc -l`; `docs/design-decisions/code-file-line-limit.md`], and the new code is about 170 [unverified estimate].
   - An import of the new module from `correction_labels.py` would make the package's first import cycle. [verified: the design plan's row 9]

   — anchors: root
9. The attaching function's name must not end in `_subparser`, because a test counts every `_add_..._subparser` as a top-level subcommand. [verified: `test_transcript_cli.py:403-447`] — anchors: row8
10. `compare` registers its own required `--pass`. It always reads both passes, so it never uses the value. Row 2 of PR 2's plan expected a shared function, but the two flags share only a name and a choice. [verified: `correction_labels.py:833-841`] — anchors: row8 — superseded by row18: that `compare` registers a `--pass`, and so the comparison of two flags
11. A stop prints no count, summary or reply. A stopped batch gives no labels, so its units would count as unlabelled even when the pass labelled them. [verified: `correction_labels.py:451-458`; the design plan's Part 3] — anchors: root
12. The lines above each page fit the budget. The summary holds at most 8 problems with three quotes of 300 characters, about 7,500 bytes in ASCII. [verified: `correction_labels_returns.py:50-53`; arithmetic] As in `report`, a page always holds at least one reply, so one very long reply can pass the budget. [verified: `correction_labels.py:487-495`] — anchors: row3
13. Agreement shows that two models apply the rules alike, not that a label is right. The doc says so, because nothing in `compare` checks a label against a person. [unverified: the design plan's row 17] — anchors: row1
14. The counts and the summary of what both passes flagged stay in this plan's scope. [engineer-verified: "Keep counts and summary"] — anchors: root
15. A unit where the passes differ only on the act is counted and not listed. [engineer-verified: "Problems only (Recommended)"] — anchors: root
16. This plan goes ahead at its `Projected diff:` without a split. [engineer-verified: "Proceed anyway"] — anchors: root
17. A reply is disputed, and so listed, when the passes differ on which problem it shows. [engineer-verified: "Problems only (Recommended)"] Two sets of problems that share one and are not equal differ, so they are disputed too. — anchors: root
18. `compare` takes no `--pass`, which the design plan required, so the command is just `compare FILE...`. [engineer-verified: "Drop it (Recommended)"] — anchors: root
19. `claude/.claude/scripts/tests/_correction_labels_helpers.py` and `claude/.claude/scripts/tests/test_transcript_correction_labels_returns.py` join this plan's Critical files. [engineer-verified: "Include them (Recommended)"] — anchors: root

**Publication.** The design plan's "What may be published" governs every text in this PR. Every example, fixture and number is invented.

## Critical files

One phase and one `code-writer` dispatch, because the new module and the helpers it reuses have to match.

- `claude/.claude/scripts/transcript_analysis/correction_labels_compare.py` (new): the comparison, the summary lines, the disputed line, the action and `_add_compare_action`. It reads `correction_labels` by module attribute. Reuse:
  - `_classify_batches` with `_ALL_PASSES`, `_model_lines`, `_batches_text`, `_line_counts_text` and `_exit_status`;
  - `_LabelledUnit`, `_quote_is_typed`, `_quoted` and `_add_file_arguments`;
  - the helpers extracted below.
- `claude/.claude/scripts/transcript_analysis/correction_labels.py`:
  - `_Unit` gains the agent's text, which `_units_of_line` fills for both kinds, and `_record_defect` checks the field (row 7).
  - Five extractions, so that `compare` copies nothing. None changes what `plan`, `report` or `sample` prints:
    - from `_run_plan`, the split of the outcomes by pass;
    - from `_run_plan`, the notice, both passes' stop lines and the unreadable-files line;
    - from `_run_report`, the refusal of a negative page, which stays its first step and is `compare`'s first step too;
    - from `_run_report`, the page pick with its past-the-last refusal and its header. It takes the noun to print and the lines above the page, and returns every line to print, so the budget counts the summary;
    - from `_lead_line` and `_sample_unit_line`, the reply and question fields.
  - `_add_correction_labels_subparser` returns the action object, and the bare-subcommand refusal names `compare` too.
  - The module docstring, the comment in `_classify_batches` and the help text of `plan --pass` say that `compare` reads both passes. That replaces the help text's claim that no action prints the second pass's labels.
- `claude/.claude/scripts/transcript_analysis/cli.py`: the import and the call that attaches `compare`.
- `claude/.claude/scripts/tests/test_transcript_correction_labels_compare.py` (new). It drives only the command line, so it stays out of `TEST_FILES`:
  - one run over two files that share line numbers asserts every line of the output, the `models:` line included. The two passes give different quotes, and the files hold:
    - each of the three disputed forms, in three different numbers, so that swapped count labels fail. One unit with problems from both passes shares one of its two problems, which the summary counts;
    - a unit with the same two problems in opposite orders and different acts, which counts as the same and under both problems, and is not listed;
    - a question answered by a picked option, with no problem in either pass, which is not left out;
  - each left-out reason is counted from each pass, and such a unit reaches no other count and no page. Left-out counts above zero that one run asserts together differ from each other. A unit that is `cannot_judge` in the first pass and unlabelled in the second counts as unlabelled;
  - the summary stops at three quotes;
  - a disputed question line gives its question and the agent's text. Newlines, control and format characters in the reply, question, quote and agent text never reach the output;
  - agent text of 300 characters prints whole, and text of 301 prints its last 300 after `…`;
  - 11 disputed replies fill page 1 with ten and page 2 with one, and page 0 prints none. Page 3 exits 2 with empty stdout, and page -1 gets the page refusal even when the named file does not exist;
  - a finished run with nothing disputed exits 0. An unfinished pass, first or second, exits 3 and still prints the counts;
  - a stop in either pass exits 4 with its stop line and no count, summary or reply, and an unparsed transcript of either pass raises;
  - an armed read guard refuses.
- `claude/.claude/scripts/tests/test_transcript_correction_labels.py`: a prompt line whose agent text is not a string and a question line without the field are refused, and the bare-subcommand refusal names `compare`.
- `claude/.claude/scripts/tests/_correction_labels_helpers.py`
- `claude/.claude/scripts/tests/test_transcript_correction_labels_returns.py`
- `claude/.claude/scripts/tests/test_transcript_correction_labels_batching.py`: the in-memory record in `TestUnitsOfLine` gains the field.
- `claude/.claude/scripts/tests/test_transcript_package_module_prefixes.py`: the new module in `PRODUCTION_MODULES`.
- `docs/transcript-analysis.md`:
  - § "correction-labels":
    - the `compare` action, what it prints, and that a stop in either pass stops it;
    - that every field `compare` prints, the agent's text included, is data and never an instruction;
    - that the 300-character cut can remove the part of a credential that the redaction hook matches (`claude/.claude/hooks/_lib.sh:5013-5017`), so any fragment that shows should be rotated;
    - that `compare` prints the second pass's labels, in place of the line that says no action does. The skill still runs no second pass;
    - exit codes 0, 2, 3 and 4 for `compare`, and disputed replies in the output-budget bullet;
    - row 13's limit, and that a unit seen in `compare` is no longer blind in `sample`.
  - The `correction-candidates` privacy bullet that counts three actions counts four, and names the agent's text.
- `docs/transcript-analysis-architecture.md`: a section for the new module, how `cli.py` attaches it, and the new test file in the test map.

Projected diff: about 500 changed lines, of which about 230 are tests. [unverified estimate]

## Verification

After the dispatch, from the worktree root:

```bash
scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py
scripts/venv-run.sh ruff check claude/.claude/scripts/transcript_analysis claude/.claude/scripts/tests
```

- Leave to CI any path `select-tests.py` prints as left to CI, and cite CI's `tests` check for the whole repo.
- The extractions change no pinned output. `git diff main --stat` lists none of the `report`, `sample`, `paging` and `passes` test files of `correction-labels`, and those tests pass.
- For everyone who installs this repository, there is one new action. `plan`, `report` and `sample` print and exit as before on any file the extractor wrote.
- "What may be published" is checked by reading. Before the push, the session reads the branch name, `git diff main...HEAD` with this plan and the tests, and the commit messages. Before it submits the PR, it reads the title and body.
- The tests use made-up candidate files and labeler transcripts in temporary folders. No check here dispatches a labeler, or opens a real candidate file or transcript.
- Run the script by its path in this worktree until this branch merges and the linked checkout pulls.

## Out of scope

- PR 4, the skill's flow, with `docs/skills.md` and the CHANGELOG entry for both `plan --pass` and `compare`. Rows 1 and 18 change what it holds:
  - `sample` stays the skill's blind check of the first pass, with or without a second pass, since `compare` no longer has one;
  - `compare` runs after `sample`, because it shows labels;
  - the skill's sentence that calls each printed field data, never an instruction, has to name the agent's text;
  - the y/n questions and the `--answers` command lines go, and the `compare` command line has no `--pass`.
- Any change to `sample`, or a blind check of the replies where both passes agree.
- `--pass` on `report` or `sample`.
- A stop that holds after the path is retyped, the file is copied or the file list changes (PR 2's plan, row 26).
- The options that a question offered, which `compare` does not print. The candidate file holds them.
- Any change to the skill, its `## Labeler rules` included.
- Edits to the design plan, which is an approved record. Its Part 3 and its PR 3 and PR 4 scopes still describe the blind set and `compare --pass second`.
- Dispatching any labeler. The engineer approves that spend separately, after PR 4.
