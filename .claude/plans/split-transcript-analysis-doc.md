# Split the transcript-analysis reference by subcommand family

## Context

Split `docs/transcript-analysis.md` into a shared core and a small set of files grouped by subcommand family, so that using or reviewing one subcommand does not mean opening the whole reference.

Ask: "you know we're just gonna defer to CI at this point. proceed with sdlc" (carried from a handoff); "I wouldn't fold anything into your PR. It's already pretty big and almost fully reviewed." (carried from a handoff); "Ok 1631 is merged what's next" (carried from a handoff); "Yes and that sequence from the architect looks good and I'd tack on the side note about transcript analysis as well" (carried from a handoff); "Why don't you start another session with remote control activated to work on the gate fix and you continue with the architects sequence" (carried from a handoff); "1809 is merged" (carried from a handoff); "1819 is merged what's next" (carried from a handoff); "split docs/transcript-analysis.md as the last item of the architect's sequence, so one subcommand can be used or reviewed without opening the whole file" — accepted via label "Yes, that's the goal"

`docs/transcript-analysis.md` is 3,757 lines at `d7bd0ef1` (`wc -l`): 273 lines of shared front matter, then 43 subcommand sections. The split is the last item in the architect's sequence. The intended outcome is several smaller files that together say what the one file says today, with every citation and test that depends on the file still resolving.

Series: the two `scope.py` PRs (#1809 and #1819) are merged. A third is not needed, because `scope.py` is under the line cap. This plan is the only PR still to merge.

## Approach

`docs/transcript-analysis.md` keeps its path and its shared rules, and gains an index. The 43 subcommand sections move into nine family files beside it. The branch-attribution rules, which six of the nine families and the shared rules cite, get a file of their own.

Each file is small enough for one default Read call. Moved text changes only where the pointer rules, M2 or **Critical files** say so.

All eleven files sit in `docs/`. Sections keep their present order inside each file. Line ranges are from `docs/transcript-analysis.md` at `d7bd0ef1`.

| File | Holds | Lines today | Tokens |
|---|---|---|---|
| `transcript-analysis.md` | opening lists, index, Terms, Scoping to this repo, Corpus scope, Archived transcripts | 1-273 | 18,752 before the index |
| `transcript-analysis-attribution.md` | subagent, detached-`HEAD` and pre-branch attribution, the list of commands that apply them, effects, limits | 1332-1433 | about 6,800 |
| `transcript-analysis-cost.md` | `cost`, `pr-cost`, `pr-cost-export`, `cost-counts` | 1285-1331, 1435-1559, 1851-1892, 3056-3104 | about 13,300 |
| `transcript-analysis-cost-over-time.md` | `cost-trend`, `cost-ledger`, `period-cost` | 1592-1619, 1831-1850, 3105-3316 | about 13,900 |
| `transcript-analysis-context.md` | `cache-efficiency`, `cache-rebuild`, `read-cost`, `skill-reinjection` | 1560-1591, 1620-1830, 2265-2351 | about 15,400 |
| `transcript-analysis-handoff.md` | `workstream-cost`, `spend-over-threshold`, `rearm-backtest`, `handoff-signal-response`, `plan-boundary` | 1893-1919, 3317-3563 | about 11,400 |
| `transcript-analysis-review-rounds.md` | `commit-gate`, `review-trace`, `judgment-pair`, `review-round-cost`, `review-cost-by-size` | 605-633, 678-824, 1920-2264 | about 21,700 |
| `transcript-analysis-reviewers.md` | `reviewer-yield`, `reviewer-reads`, `author-outcome` | 481-539, 2352-2643 | about 20,700 |
| `transcript-analysis-corrections.md` | `correction-candidates`, `correction-labels` | 825-1239 | about 19,900 |
| `transcript-analysis-routing-gate.md` | `routing-guard`, `routing-study` | 2644-3055 | about 15,300 |
| `transcript-analysis-activity.md` | `buckets`, `fail-seq`, `struggle`, `duration`, `subagents`, `subagent-mix`, `pr-link`, `skill-pair`, `skill-invocation`, `audit-routing`, `audit-routing-shape`, `audit-routing-samples`, `turn-shape`, `turn-shape-samples`, `turn-shape-holdout-samples` | 274-480, 540-604, 634-677, 1240-1284, 3564-3757 | about 15,700 |

**Pointer rules.** They apply inside the eleven files and everywhere else, printed strings included. A pointer is text that sends the reader elsewhere for something it does not say itself.

- A pointer to text that is now in another file names that file and loses its "above" or "below". The target can be a heading, a bold lead, a bullet, a table or a paragraph.
- A pointer that already has a path keeps its shape, and only the path changes. Tests and printed messages depend on several of these shapes.
- A pointer that has no path takes the form `.claude/rules/citation-grammar.md` gives, with the target's exact heading. When the target is not a heading, the form names the heading the target sits under, and the lead or item follows it as the old pointer named it. No lead becomes a heading except the five in M2.
- A pointer to an attribution block "under `cost`" names `docs/transcript-analysis-attribution.md` and drops "under `cost`".
- A subcommand's name alone is not a pointer, because the index gives its file. It is one when the text says to see it, places it above or below, or calls it a section.
- A pointer whose target is still in the same file does not change.
- A pointer that names only `docs/transcript-analysis.md` does not change, because the index sends the reader on. The exception is a passage that describes text that moved, or says that file is the per-subcommand reference. It names where the text is now.

**Root problem:** using or reviewing one subcommand means opening one 3,757-line, 172,899-token file, about seven times what one default Read call returns.

**Givens:**

- G1. A default Read call refuses a range over 25,000 tokens. The harness vendor sets that cap.
- G2. `CHANGELOG.md`, `docs/reports/` and `.claude/plans/` are records and keep the pointers they have. `CLAUDE.md` § "Working Style", Scope discipline Axis 3, owns that rule, and changing it is a decision outside this plan.

**Ledger:**

1. [engineer-verified: "By family (Recommended)"] The doc is divided by subcommand family. — anchors: root
2. [unverified] The option text behind that label, which the session wrote, says the old file keeps the shared rules and an index, that the sections move into about six topic files, and that most section citations are rewritten. — anchors: row1
3. [verified: `docs/design-decisions/code-file-line-limit.md`] The repo already requires each part of a split code file to come back from one default Read call, or the PR to say why not. That rule covers code. This plan uses the same test for the doc, because agents read it with the same tool. — anchors: root, G1
4. [verified: the token counts Read printed when it refused ranges of the doc] The whole file is 172,899 tokens, lines 1-273 are 18,752 and lines 1332-1433 are about 6,800. The subcommand text without the attribution blocks is about 147,350. The table's other figures are differences between such counts, prorated by characters where no count was taken at a section boundary. — anchors: G1, row3
5. [verified: grep of the doc for the three block names] The attribution blocks are cited from the shared rules and from sections in six families: activity, cost, cost-over-time, handoff, review-rounds and routing-gate. — anchors: root
6. [verified: grep of the doc for relative markdown links] Lines 142, 1562 and 1837 hold relative links, and all three would break from a subfolder. — anchors: root
7. [verified: reading the code] These tests read text that moves: `test_transcript_period_cost.py`, `test_transcript_review_cost_by_size.py`, `test_transcript_review_rounds.py`, `test_transcript_routing_guard_capture.py`, `test_transcript_routing_guard_compute.py`, `test_transcript_analysis_correction_candidates_routing.py`, `test_transcript_analysis_correction_labels_contract.py` and `test_doc_cross_references.py`. `test_transcript_analysis_archive_wiring.py` reads only text that stays. — anchors: root
8. [verified: `_named_tests.py:342-378`] `select-tests.py` runs every test file a change edits. All eight files in row 7 are edited here, so the ordinary local run covers them. A later change to these docs alone still selects nothing locally and is left to CI. — anchors: row7
9. [verified: `code-file-size-exceptions.toml`, `docs/design-decisions/code-file-line-limit.md`, `wc -l`] A `.py` file over 1,000 lines must match its recorded line count exactly. `test_transcript_review_cost_by_size.py` has 999 lines. — anchors: root
10. [verified: `git show fddc493f -- docs/case-studies`] When `docs/design-decisions.md` was split, the pointer to it in a case study was rewritten. — anchors: G2
11. [verified: `git show 11c627e5:docs/transcript-analysis.md`; the doc's line 939 today] The `path:line` citations of this doc in `opus-frontload-review-rounds.md` and `main-bucket-prompt-cache-ttl-5m.md` count lines in older versions of the doc, so they are already stale. — anchors: G2
12. [verified: reading lines 206, 406, 448, 1316, 1332 and 3437; grep for the constant] Six pointers in the doc are wrong today. **Critical files** lists them with their fixes. — anchors: root
13. [unverified] `main` does not change the doc while this branch is open. It changes often, so Verification step 2 compares against `origin/main` and exposes an edit that was not carried over. — anchors: root
14. [engineer-verified: "Keep it (Recommended)"] The correction of the six wrong pointers in the doc stays in this plan's scope. — anchors: root
15. [engineer-verified: "Keep it (Recommended)"] The new test that holds the index to the family files stays in this plan's scope. — anchors: root
16. [engineer-verified: "Proceed anyway"] This plan goes ahead at its `Projected diff:` without a split. — anchors: root
17. [engineer-verified: "Keep it (Recommended)"] The added publication sentence in the `cost-trend` section stays in this plan's scope. — anchors: root
18. [verified: `transcript_analysis/cost.py:1308-1349`, `docs/private-project-redaction.md:204-205`] `cost-trend` refuses no wider scope, so the redaction doc does not count it as a publication instrument at any scope. — anchors: root
19. [verified: ran the four patterns of Verification step 3 over the doc at `d7bd0ef1`] They print about 113,000 characters across the eleven files. They reach pointers that a search for exact headings misses, such as "Scoping to this repo" at lines 407 and 451 and "(see Terms)" at lines 790 and 3176. — anchors: root
20. [engineer-verified: "Add and fix (Recommended)"] `claude/.claude/scripts/transcript_analysis/cost.py` joins this plan's Critical files. — anchors: root
21. [engineer-verified: "Add and fix (Recommended)"] `claude/.claude/scripts/tests/_routing_guard_helpers.py` joins this plan's Critical files. — anchors: root

**Mechanisms:**

- M1. Nine family files. — anchors: row1, row3, row4
  - Six fail: 147,350 tokens would fill six files to 98% of the cap, and the next edit would push one over.
  - Seven or eight fail because the pairs left to merge are either unrelated or over the cap. `context` with `handoff` is about 26,800 tokens, and the two cost files together are about 27,200.
- M2. The attribution rules get their own file. Its five bold leads become headings, so that the citation grammar can name them. — anchors: row4, row5
  - "Subagent attribution", "Detached-`HEAD` attribution" and "Pre-branch default-branch attribution" become `##` headings.
  - "Effects" and "Limits" become `###` headings under the pre-branch one. They follow it today, so "this block" in them keeps its meaning.
  - Keeping them in the shared file fails: that file would be about 25,550 tokens before the index, over the cap.
  - Leaving them under `cost` fails because readers of five other families would open the cost file for a rule that is not about cost.
- M3. The files are siblings named `transcript-analysis-<family>.md`, as `transcript-analysis-architecture.md` already is. A `docs/transcript-analysis/` folder fails because of row 6. — anchors: row6
- M4. The shared file gains an index table with one row for each of the ten new files. A row links its file and names the `##` headings in it. One new test holds each row to its file. `.claude/rules/design-decisions.md` records that an unchecked hand-kept index went stale here before. — anchors: root, row2
  - Telling readers to grep for the heading fails for a person reading the docs on GitHub, who has no shell.
  - A stub heading for each subcommand in the shared file fails because a citation to it would pass every check and still leave the reader one hop short.
- M5. Sections move by line range with a shell command and are never retyped. Pointer edits come after. — anchors: root
- M6. Citations in case studies and design decisions follow the move, except the `path:line` ones of row 11. — anchors: G2, row10, row11

One PR carries all of it. About 6,970 of its changed lines are moved text that Verification step 2 checks by command. A PR per family would leave the index and the shared pointers half-converted between merges.

**Dispatch split:** two `code-writer` dispatches, in this order, because the second one's tests read the files the first one writes.

1. The eleven docs in the table. Its checks are Verification steps 1 to 3.
2. Every other file in **Critical files**. Its checks are Verification steps 4 to 6.

## Critical files

**Dispatch 1.** The ten new files in the table, and `docs/transcript-analysis.md`.

- Each family file opens with a title and one or two sentences saying what the family measures.
- The attribution file opens with a title and says which rules it holds and that commands in several families rely on them.
- All ten openings link to `docs/transcript-analysis.md` with a relative Markdown link. They say that it holds the index of which file has each subcommand, and the shared rules, which include scope and publication safety.
- `docs/transcript-analysis.md`:
  - The paragraph at line 32 says this page holds the shared rules and the index, no longer that it is the per-subcommand reference.
  - The index table goes after that paragraph and before Terms. Each row's file name is a relative Markdown link, so a reader on GitHub can click through.
  - Text beside the table covers a subcommand that is missing from it. That subcommand has no section of its own, its `--help` gives its flags, and the shared and attribution rules can still apply to it.
  - Pointers to moved text change at lines 21-25, 47, 96, 100, 133, 142, 153, 168-175, 177, 191, 195, 196, 198, 234 and 269. Line 100 points to each subcommand's own section, so it says that the index gives the file.
- Six pointers that are wrong today are corrected as they move (row 12):
  - lines 406 and 448 say "line 34 above"; the reason they mean is the last paragraph of the "Scoping to this repo" section;
  - line 1316 cites the pr-description skill under a path that does not exist; the real one is `claude-skills/skills/pr-description/SKILL.md`;
  - line 1332 says "the next block" for a list that is in the pre-branch block;
  - lines 206 and 3437 name `_SUBCOMMANDS_WITH_OWN_CONFIG_DIR`; the constant is `_SUBCOMMANDS_REFUSING_TOP_LEVEL_CONFIG_DIR`.
- The `cost-trend` section gains one sentence that states two limits, each with its own citation:
  - its table is not a publication instrument at any scope (row 18), citing `docs/private-project-redaction.md` § "This repository, one account";
  - a table that covers more than this repository on one account is not published at all, citing `docs/private-project-redaction.md` § "A wider corpus goes to the owner, never into a public artifact".

  Today only the `cost` section limits `cost-trend` (line 1317), and that section goes to another file.
- Give the sample outputs at lines 2088 and 2217 the new file name in this dispatch. They repeat printed strings that dispatch 2 changes.

**Dispatch 2.** In each file only pointers to moved text change, unless a line below says more. Edits to a file over 1,000 lines keep its line count (row 9), and `test_transcript_review_cost_by_size.py` does not grow.

Modules, in `claude/.claude/scripts/transcript_analysis/`:

- to `-reviewers`: `author_outcome.py` (7, 212, 309, 347, 377, 575, 724), `reviewer_reads.py` (939), `review_rounds.py` (254)
- to `-review-rounds`: `review_rounds.py` (536, 669, 690, 851, 1126, 1151, 1160, 1206, 1209, 1360), `review_cost_by_size.py` (43, 50, 283), `denials.py` (159)
- to `-attribution`: `branch_attribution.py` (4-5, 91, 197), `subagents.py` (46), `skill_invocation.py` (85, 89, 282, 298)
- to `-routing-gate`: `routing_guard.py` (4, 107, 232, 1333), `pricing.py` (139)
- to `-context`: `read_cost.py` (594), `skill_reinjection.py` (5, 323)
- to `-corrections`: `correction_candidates.py` (5-6, the record schema only), `correction_labels.py` (18)
- to `-cost`: `scope.py` (408), `subagent_mix.py` (513), `cost.py` (1431)
- to `-handoff`: `plan_boundary.py` (121)
- to `-activity`: `duration.py` (18)

Hook config: `claude/.claude/hooks/config-keys.psv` (90, the description column), to `-routing-gate`.

Tests, in `claude/.claude/scripts/tests/`:

- Doc path constants and the strings compared with printed output:
  - `test_transcript_period_cost.py` (2506, 2896), to `-cost-over-time`
  - `test_transcript_review_cost_by_size.py` (28, 40, 51) and `test_transcript_review_rounds.py` (52, 4050, 4503, 4702, 4736, 5240), to `-review-rounds`
  - `test_transcript_routing_guard_capture.py` (112, 1076, 2120, 5374) and `test_transcript_routing_guard_compute.py` (80), to `-routing-gate`
  - `claude/.claude/scripts/tests/_routing_guard_helpers.py`, which holds the routing-gate doc path both of those tests read
  - `test_transcript_analysis_correction_candidates_routing.py` (22, 38) and `test_transcript_analysis_correction_labels_contract.py` (87-90), to `-corrections`
- Two tests also hold a printed pointer to the path it prints, so a wrong family file fails them:
  - `test_each_message_cites_a_real_heading` in `test_transcript_review_cost_by_size.py` (928-941) reads the doc that the message itself names, instead of a doc fixed in its parameters.
  - The "Small-pool residual" assertion in `test_transcript_review_rounds.py` (4728) also requires the path of the doc that test reads.
- Comments and docstrings only:
  - to `-corrections`: `_correction_labels_helpers.py` (9), `test_transcript_correction_candidates.py` (445)
  - to `-attribution`: `test_transcript_analysis_branch_attribution.py` (141, 308, 533), `test_transcript_branch_attribution_detached_head.py` (2), `test_transcript_cost_counts.py` (590)
  - to `-cost`: `test_transcript_cost.py` (1938, 2689)
  - to `-review-rounds`: `test_transcript_denials_tool_use_ids.py` (234)
  - to `-activity`: `test_transcript_fail_seq.py` (135, 146)
  - to `-context`: `test_transcript_read_cost_accumulation.py` (211, 571), `test_transcript_read_cost_scan_window.py` (237)

`claude-skills/skills/tests/test_doc_cross_references.py`:

- The `--share-only` citation test covers two files: the cost file's citation, and both citations in the new `cost-trend` sentence in the cost-over-time file.
- The three tests of citations to `review-round-cost`, `routing-guard` and `routing-study` expect the new targets.
- The data-file read hook test checks both files that cite that heading, corrections and routing-gate.
- The `docs/pr-cost.md` headings test and the key-state headings test read the routing-gate file, which cites every heading they name.
- One new test holds the index to the new files (M4). It finds them by the glob `docs/transcript-analysis-*.md`, leaving out the architecture file, so a later family file cannot be missed. It fails when:
  - two sorted lists of (file, `##` headings) pairs differ, one built from the table's rows and one from the files. A missing row, a second row for a file and a wrong name each make them differ;
  - `docs/transcript-analysis.md` holds a `##` heading made only of lower-case letters, digits and hyphens. All 43 subcommand headings have that shape and no shared one does, so this catches a section added to the old file out of habit.

  Reuse `markdown_table_rows` from `helpers.py`. Reuse `_closed_fence_line_indices` from `_skill_md_helpers.py` too, because the samples contain `## ` lines.

Skills:

- `claude-skills/skills/transcript-analysis/SKILL.md`:
  - 100: the redaction clause also covers the family file that holds the subcommand's section
  - 101, to `-attribution`
  - 107, to `-review-rounds`
  - 110, to `-corrections`
- `claude-skills/skills/correction-labels/SKILL.md` (14, 110), to `-corrections`
- `claude-skills/skills/pr-description/SKILL.md` (120), to `-cost`
- `claude-skills/skills/review-loop-cost-audit/SKILL.md`:
  - 15: says that each command's own caveats are in the family file the index gives, and the branch rules in `-attribution`
  - 64, two citations, to `-review-rounds`
- `.claude/skills/code-review-claude-config/SKILL.md` (25), to `-review-rounds`

Docs:

- `README.md` (396), to `-cost`
- `docs/hooks.md` (446), to `-cost`
- `docs/scripts.md` (35): the per-subcommand reference is the family files that the index lists
- `docs/skills.md` (55 to `-cost-over-time`, 57 to `-corrections`)
- `docs/cost-ledger.md` (66, 75), to `-reviewers`
- `docs/cost-levers-considered.md` (116, 287, 606, 629), to `-context`
- `docs/pr-cost.md`:
  - 24, 386, 398, 475, 512, 526, 534, to `-attribution`
  - 110, to `-review-rounds`
  - 323, twice, to `-routing-gate`
  - 607, to `-cost`
- `docs/private-project-redaction.md`:
  - 194, 563, to `-context`
  - 219, to `-cost`
  - 232, 293, to `-attribution`
  - 447, 502, to `-review-rounds`
- `docs/transcript-analysis-architecture.md`:
  - 3: the CLI reference is the shared file and the family files it lists
  - 114, 118, to `-attribution`
  - 384, 403, 511, 531, to `-reviewers`
  - 594, 599, 602, 872, 1278, to `-cost-over-time`
  - 795, the record schema only, and 813, to `-corrections`
  - 1015, to `-routing-gate`
- `docs/design-decisions/`:
  - `branch-scoped-review-ledger.md` (205, 216) and `citation-genre-mismatch.md` (22), to `-reviewers`
  - `large-read-gate-declined.md` (15, 51), `main-bucket-prompt-cache-ttl-5m.md` (47), `main-bucket-prompt-cache-ttl-stays-unset.md` (5, 24) and `main-bucket-prompt-cache-ttl-unset.md` (25), to `-context`
  - `plan-prose-reviewed-inside-plan-review.md` (74), to `-review-rounds`
  - `review-orchestrator-routing-gate.md`:
    - 88, to `-activity`
    - 92, 94, to `-routing-gate`
    - 186, to `-attribution`
  - `tool-call-advisory-does-not-ship.md` (23), to `-activity`
- `docs/case-studies/`:
  - `handoff-signal-response.md` (34, 68, 123), to `-handoff`
  - `markdown-context-ingestion.md` (65) and `targeted-read-discipline.md` (90), to `-context`
  - `review-loop-cost-forensics.md` (68), to `-review-rounds`
  - `reviewer-read-field-baseline.md` (3, 177, 252, 254, 258), to `-reviewers`

Projected diff: about 7,400 changed lines. About 6,970 are the 3,484 moved lines, counted once leaving and once arriving.

## Verification

`<scratch>` is one `mktemp -d` directory, and all command output goes to files in it. Stage the new files before step 4, because it reads only tracked files.

Run steps 2 to 4 again after the last merge of `main`, which can edit the doc or add a citation of it while this branch is open.

1. **One Read call per file.** A default Read of each of the eleven files returns it whole, with no refusal and no `PARTIAL view` notice.
2. **No text was lost or misplaced.**
   - Save `git show origin/main:docs/transcript-analysis.md` as `<scratch>/old.md`.
   - A scratch script puts the eleven files back together in the old order as `<scratch>/new.md`. It takes each subcommand section only from the file that the Approach table gives it, and puts the attribution text back inside `cost`. It leaves out the ten new files' titles and openings.
   - Run `diff` on the two files, unsorted. Every difference is a pointer rule, one of M2's headings, the index, a blank line, a `---` separator, or a change that **Critical files** lists.
   - The differences include every change that **Critical files** lists for the old text: the shared file's lines, the six corrections, the `cost-trend` sentence and the two sample outputs.
   - After a merge of `main`, any other difference can also be an edit `main` made to the doc, which has to be carried into its new file.
   - Give the result in the PR body, because nobody can check the move by reading the diff.
3. **No pointer inside the eleven files is left behind.** For each file, a scratch script prints these, each with about 60 characters before it and 40 after:
   - every double-quoted phrase;
   - every "above" and "below";
   - every "see";
   - every name of a subcommand whose section is in another file.

   Read every hit. Each pointer among them names the file it points into or points inside its own file. The script does not decide which quoted phrases are headings, so a shortened heading prints like any other (row 19).

   A pointer with none of the four does not print, and this plan accepts that. A search of the lines that hold none of them, for words such as "section", "block" and "table", found no pointer into another file.
4. **Every pointer names the right file.** Three checks cover every tracked file outside `CHANGELOG.md`, `docs/reports/` and `.claude/plans/`:
   - **Citations in the `citation-grammar.md` form.** A scratch script gets them from `_extract_citations` in `_skill_md_helpers.py`. It reports each one that cites one of the eleven files for a heading that `heading_texts` and `normalize_heading` in `helpers.py` do not find there. Run it before dispatch 2 edits anything, when it must report the citations of moved headings. Run it again at the end, when it must report none.
   - **Every other shape outside the eleven files.** Read the diff of those files beside dispatch 2's list. Each listed line has changed, and its pointer names the family the list gives.
   - **Mentions of the old path.** Read each hit of `git grep -n 'transcript-analysis\.md'`. It is a pointer that the pointer rules let stand, or a `path:line` citation of row 11.
5. **The changed tests can fail.** Make each change below on its own, see the named test fail, and restore it.
   - The index test:
     - Drop a name from a row.
     - Delete a row.
     - Duplicate a row.
     - Add a `##` heading shaped like a subcommand to the shared file.
   - `test_each_message_cites_a_real_heading`: change the path in the printed string to another family file.
   - The "Small-pool residual" test: change the path to the same other family file in the printed string and in the doc's sample output. Changing only the string would fail an assertion the test already has.
6. **Project checks.** Run `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py` and `scripts/venv-run.sh ruff check claude/.claude/ claude-skills/ plugins/ evals/`. The selection covers every test that reads moved text (row 8), so nothing is added by hand.
7. **CI's `tests` check** covers what `select-tests.py` prints as left to CI. For this change that includes the sweep of citations in skill files, the archive-section test and the tests that sweep `docs/`.

## Out of scope

- **Sections for subcommands that have none today,** such as `user-input` and `friction-count`. The text beside the index says where their readers look.
- **Shortening the text.** The scope and account flag bullets repeat almost word for word across sections. Merging them would hide lost text inside a move of this size.
- **A standing check that each file stays under the Read cap.** Later edits can push a file over it, and this plan accepts that. The largest, `-review-rounds`, starts about 3,300 tokens under the cap.
- **A permanent test for every section citation in `docs/`.** Those citations are unchecked today apart from the named tests. Verification step 4 checks this change once.
- **A `select-tests.py` rule that maps these docs to their tests.** Row 8 shows this change does not need one, and `docs/design-decisions/local-test-selection-is-name-and-import-only.md` accepts that a document edit selects no test.
- **The `path:line` citations of row 11.** They were stale before this change, and fixing them means working out what each one meant.
- **Stale script names in code comments outside this doc,** such as the ones in `post-crash-sessions.py`. They do not concern this doc.
- **A `CHANGELOG.md` entry.** No command, flag or behavior changes, and #1819, the previous PR in this series, added none.
