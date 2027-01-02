# Correct the statements PR #1880 left wrong about the weekly cost ledger

## Context

The goal of this PR is that every doc, help text, warning and test docstring named in PR #1880's body says what the code does.

Ask: "Please do what that other session said" (carried from a handoff); "There shouldn't be anything with this repo that require a periodic manual action. Thats a defect" (carried from a handoff); "Yes, same hook (Recommended)" (carried from a handoff); "We can't have any silent failures and also we should be able to fix issues that cause these failures here." (carried from a handoff); "I never run this command by hand. If it’s supposed to be run on a regular cadence it needs to be automated" (carried from a handoff)
Why now: PR #1880 merged with statements its reviews found wrong, and listed them to be corrected in the next PR. The failure notice was that next PR. The corrections now ship first, on their own, because they concern `cost-ledger` and the notice is a hook and runner change. The intended outcome: a reader of the docs or help text is not told that `cost-ledger` records, refuses or overrides something it does not.

This is the first of five PRs still to merge.

Series:

1. `cost-ledger-doc-corrections`: corrects what PR #1880 left wrong
2. `pr-cost-failure-notice`: a notice when an unattended run fails
3. `pr-cost-session-start-hook`: the session-start hook that starts the runner
4. `cost-ledger-runner`: the weekly ledger joins the runner and the hook
5. `routing-guard-auto-capture`: `routing-guard --capture` runs automatically

## Approach

A wrong sentence in `docs/cost-ledger.md` gains the condition it lacks, because that doc states the `--record` and `--force` rules in full. A wrong copy anywhere else is cut, as the next paragraph says. The only output that changes is one warning and two help strings.

**Outside `docs/cost-ledger.md`: cut, don't qualify.** Each wrong copy keeps only what is always true and points at the section that owns the rest (row 5). No copy then says or implies that every closed week without a row gets one (row 3), or that `--force` always writes a row (row 4). Both rules have several conditions, and each wrong copy came from restating some of them.

- *Adding the missing conditions to each copy* was set aside. It makes every copy longer, and each one must then change with the code.
- *Deleting the copies* was set aside. Help text has to say what a flag does, and the README paragraph is how a new user finds the feature.

**The warning.** The text of `_warn_machine_identity_absent_from_ledger` must hold for a repeated PR row and a repeated week row, because it prints for both ledgers (row 7). It must say:

- this machine ID has no row yet, and N rows carry another one;
- this run can add a second row for a PR or week that already has one;
- count only the row under the new ID, never both, where the other ID was this config directory's own.

It does not say when other rows can be added together, because another ID can belong to another account that shares the file (row 18). It keeps the `docs/pr-cost.md` pointer and the check for a synced or dotfile-tracked config directory. Cutting it to a bare pointer was set aside, because `docs/pr-cost.md` states the rule for PR rows only (row 7).

**The warning's tests.** One constant in the test file spells out a phrase of the new advice. The two presence assertions and the three absence assertions all check that constant (row 8). A later rewording then fails the presence assertions, instead of leaving the absence ones to pass whatever the code does.

**The two ways to a short row.** Both are real (rows 12 and 13), and both go into `docs/cost-ledger.md` § "What a run does not catch". The code stays as it is (row 14).

**The changelog.** The closed-weeks entry is corrected in place, because PR #1880 names it. The older entry that calls repeated rows safe to sum stays as a record, because PR #1880 does not name it. This PR's new entry says the older one is wrong (row 15).

**Assumption ledger**

Root: PR #1880 left sentences in docs, help text, a warning, test docstrings and a changelog entry that disagree with the code.

Givens: none. Leaving the merged behavior alone is this plan's choice, and "Out of scope" gives the reason.

Rows:

1. PR #1880's body lists the wrong statements, the two unlisted ways to a short row and the unclear test docstring. A search of the repository outside `.claude/plans/` for each claim's wording found one copy that the body does not name, the older changelog entry in row 15. `[verified: PR #1880 body, "Statements this PR leaves wrong", "Two ways to a short row" and "Also left for later"; git grep for each claim]` anchors: root
2. These corrections ship in their own PR, merged before the failure notice. `[engineer-verified: "Separate PR first (Recommended)"]` anchors: root
3. `--record` writes a row only for a target week that has priced turns and no shortfall it can see. A week with no priced turn and nothing missing is quiet and gets none, even if it holds zero-token turns on an unpriced model. `[verified: cost_ledger.py _record_closed_weeks, _cost_shortfall_reasons; test_quiet_week_gets_no_row_and_is_not_an_error]` anchors: row1
4. `--force WEEK` refuses a week that is open, outside the window, malformed or without a priced turn, whatever else is missing. A run on synthetic transcripts refused a week whose only turn had malformed usage. `[verified: cost_ledger.py _exit_unless_recordable_week, _rerecord_week; test_refuses_and_leaves_the_ledger_as_it_was; test_week_whose_only_transcript_is_unread_is_refused_as_unread_not_as_quiet; probe run this session]` anchors: row1
5. Each fact has one home, and other places point to it. `docs/cost-ledger.md` already holds both rule sets, in § "What a run records", § "What keeps a week from getting a row" and § "Re-recording a week". `[verified: claude/.claude/CLAUDE.md § "Engineering Judgment", "Single source of truth"; docs/cost-ledger.md]` anchors: row3, row4
6. A week is reported lost only when it has priced turns, tokens on an unpriced model or malformed usage. That is every week the doc does not call quiet, so the doc can define "lost" with its own word. `[verified: cost_ledger.py _record_closed_weeks turn_weeks; test_too_old_week_newer_than_this_machines_newest_row_fails_the_run_once, where a zero-token week is not lost]` anchors: row1, row3
7. Two machine IDs for one PR in one account's ledger are two captures of the same transcripts and are never summed, while rows from two physical machines are. A run under a new ID finds no row of its own, so it writes every recordable week again, up to four. `[verified: docs/pr-cost.md § "Machine identity" and § "Redacted cross-account export"; cost_ledger.py _record_closed_weeks; pr_cost.py calls the same warning]` anchors: row1
8. `test_transcript_ledger_common.py` asserts "safe to sum" in two places where the warning prints and its absence in three where it must not. `[verified: test_transcript_ledger_common.py]` anchors: row7
9. Only vendor-published model IDs may be added to the price table, because its keys persist in `pr-cost` ledger rows and exports. `docs/cost-ledger.md` is the only doc that offers adding one by hand. `[verified: pricing.py comment above _MODEL_BASE_INPUT_RATES; git grep]` anchors: row1
10. The record-gates file covers the refusals about the opt-in and its schema, the machine ID, a git-tracked ledger path and the transcript archive. Other refusals are tested in `test_transcript_cost_ledger_closed_weeks.py`. `[verified: the test names in both files]` anchors: row1
11. "The identical runtime check" is `scope._single_level_projects_glob`. `_resolve_project_scope` and `cmd_skill_invocation` each call it. `[verified: scope.py; skill_invocation.py]` anchors: row1
12. A reviewer dispatched in one week, whose unreadable transcript also holds turns from the next, holds back only the first week. In a run on synthetic transcripts the next week's row was $8.00 with the transcript readable and $2.00 without, and no message named that week. `[verified: probe run of _record_closed_weeks this session, Python 3.14]` anchors: row1
13. With several accounts, the active account is left out with no warning in two cases. One is a `projects/` that is missing or a broken link. The other is a `projects/` that cannot be checked, under `--this-repo` only, since an all-projects run refuses there. In the same kind of run the row was $2.00 instead of $12.00, and the run exited 0. A declared account in either state fails its own check and prints `declared root <N> unreadable`. `[verified: probe run this session, Python 3.14; session_scan.py _iter_admitted_sessions, _list_dir_recording_gaps; _config_dir.py declared_roots_matching]` anchors: row1 — superseded by row17: "no warning" for an active account that the declared-roots file also lists, and the all-projects refusal when `--force` is given
14. The engineer kept the code behind rows 12 and 13 as it is and had both noted for the next PR. `[verified: PR #1880 body, "Enforcement-invariant decisions", label "Keep, note for next PR (Recommended)"]` anchors: row12, row13
15. A changelog entry is a record and stays as written unless the work asks for a change to it. The older entry, on `--record` no longer taking a machine label, says repeated rows are "safe to sum". `[verified: claude/.claude/CLAUDE.md § "Working Style", "Preserved-content exception"; .claude/rules/changelog-entries.md; CHANGELOG.md]` anchors: row7
16. The two ways in rows 12 and 13 are documented, and no later PR is planned to close them in code. `[engineer-verified: "Document only. These concerns are very clearly gold plating. Do you not see it that way?"]` anchors: root
17. The active account in row 13 is dropped without a message only when the declared-roots file does not also list it. Each line of that file is checked before duplicates are removed, so a listed one prints `declared root <N> unreadable`. An all-projects run with `--force` writes its row and names the unread `projects/` directory. `[verified: _config_dir.py declared_roots_matching; scope.py resolve_scan_roots; cost_ledger.py _rerecord_week]` anchors: row13
18. A machine ID belongs to one config directory, not to a physical machine, and several accounts can write to one file through `COST_LEDGER_PATH` or `PR_COST_LEDGER_PATH`. Rows under another ID can therefore hold another account's spend, and only this config directory's own earlier ID is known to repeat the same transcripts. `[verified: ledger_common.py _machine_identity_path; docs/cost-ledger.md § "Data"; docs/pr-cost.md § "Machine identity", "Keep only the latest and never sum them"]` anchors: row7

## Critical files

One `code-writer` dispatch makes all the edits. They share one set of facts, so splitting them would repeat it in every prompt.

Code and tests:

- `claude/.claude/scripts/transcript_analysis/ledger_common.py`: the warning text in `_warn_machine_identity_absent_from_ledger` (rows 7 and 18).
- `claude/.claude/scripts/tests/test_transcript_ledger_common.py` (row 8):
  - The five "safe to sum" assertions check one shared constant instead.
  - The empty-ledger test also checks that its run wrote a row.
- `claude/.claude/scripts/transcript_analysis/cost_ledger.py`: two help strings.
  - `--record` says it writes rows for closed weeks. It loses "each" along with "can still be recorded whole", and points at `docs/cost-ledger.md` for which weeks get a row (row 3).
  - `--force` says it can write a row with data missing, in place of "Writes the row even when data is missing". It points there for what it refuses (row 4).
- `claude/.claude/scripts/tests/test_transcript_cost_ledger_record_gates.py`: the module docstring.
  - "every path" gives way to the refusals the file covers (row 10).
  - The sentence that sends the reader to one file for "the rest" goes, because two files hold the rest.
- `claude/.claude/scripts/tests/test_transcript_scope.py`: the docstring of `test_skill_invocation_multi_root_rejects_a_multi_segment_projects_value_at_runtime` names the check (row 11).

Docs:

- `docs/cost-ledger.md`:
  - § "What keeps a week from getting a row": the sentence that says the run writes nothing when a `projects/` directory cannot be read points at § "What a run does not catch" for its exceptions (row 13).
  - § "Exit status": a lost week is one that is not quiet, in place of one that "has turns" (row 6).
  - § "Fixing what holds a week back", on a model with no price: adding a price by hand is for vendor-published model IDs only (row 9).
  - The same section, on a cause that cannot be fixed: `--force` works only when the week also has a priced turn, and without one the week cannot be recorded (row 4).
  - § "What a run does not catch": the two ways in rows 12 and 13.
    - Row 12 extends the existing bullet on an unreadable subagent transcript. It says that no message names the later week, and does not promise a message about the earlier one.
    - Row 13 is one new bullet that covers both of its cases. It says nothing is printed only for an active account that the declared-roots file does not also list (row 17).
- `docs/transcript-analysis.md`:
  - § "Terms", on a project directory that fails to resolve: the clause on what `--force WEEK` writes gives way to a pointer to `docs/cost-ledger.md` § "Re-recording a week" (row 4).
  - § "Archived transcripts", "Weekly outputs": read mode lists such a week until it has a row, in place of "keeps listing".
- `docs/transcript-analysis-cost-over-time.md`: the `--record` flag line, cut as the help text is (row 3).
- `docs/transcript-analysis-architecture.md`:
  - § "`cost_ledger.py`": the phrase "each closed week that can be recorded whole", cut the same way (row 3).
  - The paragraph on how the cost-ledger tests are split: "every path where `--record` must refuse" (row 10).
- `README.md` § "Cost ledger recording": the sentence that promises a row for each recent closed week without one (row 3).
- `CHANGELOG.md`, both under `[Unreleased]`:
  - The closed-weeks entry's bullet on a too-old week that "has turns" points to the doc's definition of a lost week (row 6).
  - A new entry under "Fixed" covers the warning. It gives the warning's advice on which row to count, with the same condition (row 18). It also says that the earlier entry calling such rows safe to sum is wrong (row 15).

Reuse: no new helper or test. The behavior that the corrected sentences describe already has tests (rows 3, 4 and 6).

Projected diff: about 110 changed lines.

## Verification

1. Before the warning text changes, the new assertions in `test_transcript_ledger_common.py` run against the old text. The two tests that need the warning present fail (row 8).
2. `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py` passes on the finished diff, with its output sent to a file.
3. `scripts/venv-run.sh ruff check claude/.claude/ claude-skills/ plugins/ evals/` exits 0. No shell file changes, so `shellcheck` is not run.
4. `scripts/venv-run.sh python3 claude/.claude/scripts/transcript-analysis.py cost-ledger --help` prints both new help strings, and each names `docs/cost-ledger.md` (rows 3 and 4).
5. Two searches over tracked files outside `.claude/plans/` (rows 1 and 15):
   - `git grep -n "safe to sum" -- ":(exclude).claude/plans"` matches only `CHANGELOG.md`.
   - `git grep -nE "recorded whole|Writes the row even when|keeps listing|writes its one row" -- ":(exclude).claude/plans"` matches nothing.
6. Someone other than the writer works from PR #1880's body (row 1) and "Critical files", not from the diff.
   - Each wrong statement, each way to a short row and the unclear docstring that the body lists must have a change in the diff. So must each change that "Critical files" describes, in every file it names.
   - Every changed sentence is then read against the code its row cites.
   - No test pins the two bullets in § "What a run does not catch". They are read against `compute_reviewer_yield_data` in `reviewer_yield.py`, and against `_iter_admitted_sessions` in `session_scan.py` with `declared_roots_matching` in `_config_dir.py`.

## Out of scope

- **Closing the two ways to a short row in code.** The engineer kept the code as it is (row 14). Both fixes also reach past `cost-ledger`: one changes the scan that every `--this-repo` command shares, and the other changes `reviewer-yield`'s counts.
- **The dates in run messages.** A held-back week's message says it "can be recorded until" a date, even when its only turns have malformed usage and it can never be recorded. PR #1880 does not name the message. The date is right as the last day of the week's window. The doc that the message points to will state the exception.
- **More advice in `docs/cost-ledger.md`.** It will not repeat beside the two short-row bullets how to redo a row, which § "Re-recording a week" covers. Nor will it say which of two repeated week rows to count, which the warning says. No sentence there is wrong without them.
- **Read mode's own description.** It says every scanned week without a row is listed, but a week with no priced turn is not. PR #1880 does not name this.
- **The older changelog entry's text** (row 15), and plans under `.claude/plans/` that repeat a corrected claim. Both are records.
- **Moving four shared test names out of `conftest.py`.** PR #1880 gives that to a separate test-only PR.
