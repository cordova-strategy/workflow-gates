# Replay check for the labelled findings

## Context

Goal: add a loader and scoring check that asks a model, for each of the nine findings in `evals/fixtures/labelled-findings/records.json`, whether the finding should be fixed in its own PR, and compares each answer with the finding's hand label, so the review tooling can be regression-checked against the engineer's labels from any machine.

Ask: "Plan for the loader"

Why now: PR 1797 merged the fixture and its guard test. Nothing reads the fixture. `evals/test_labelled_findings_fixture.py` checks only the file's shape and bytes, not whether a label is right.

Series: this is the only PR. No later PR is planned for this work.

Evidence from exploration:

- `evals/run_review_marks.py` and `evals/score_review_marks.py` already ask a model "should this finding be fixed in its PR" and score the answers, but only over a private store (rows 3, 5 and 6).
- The architect's challenge step (`MODE=challenge`) judges rows that already carry a disposition and a rationale. The fixture has neither, and the repo defines no mapping from the three labels to ADDRESS or DEFER.
- Live-model evals are local-only scripts that CI never runs (row 9).
- The label vocabulary (`fix in this PR`, `non-blocking FYI`, `should not be raised`) and the digest pin live in the guard test module, not in importable code.

Constraints: the repository is public. The check uses only this fixture's own-repo records. No bench data directory is read or copied.

## Approach

Add one local-only script, `evals/run_labelled_findings.py`. It loads the nine records, asks a model the existing fix-or-not question about each, and prints, record by record, how the answers compare with the label. It borrows the question, the model call and the majority vote from the review marks eval. It touches no private store, writes no file, and sets no pass bar.

**The script.**

- **Loading.** It reads `evals/fixtures/labelled-findings/records.json`. The path is a module constant, so no flag names another file. The script does not check the content (row 35). A module-level mapping turns each label into the mark it expects: `fix in this PR` into `fix`, and the other two into `not`.
- **Prompt.** Each prompt holds the question, the rule text and the same four sections, in the same order, that `build_prompt` sends. The label, the `id` and the `defect_class` are never sent. The sections are:
  - the finding, from the record's `description`;
  - the cited location, marked as not recorded;
  - the record's `excerpt`;
  - the diff hunks, marked as not recorded.
- **Flags.** `--rule-file` and `--model` are required. `--reps` defaults to 1. The run is dry unless `--execute` is given. All four mean what they mean in `run_review_marks.py`. The `--model` help text asks for a full model ID, so that two runs name the same model. A dry run loads the rule file and the fixture, prints the planned call count, and needs no `claude`.
- **Preflight.** With `--execute`, the script first makes the checks that `run_review_marks.py` makes (row 22). It refuses:
  - a `PATH` with an empty or relative entry;
  - a `PATH` with no `claude`;
  - a CLI older than the replay bench's minimum version.
- **Launch.**
  - Every call uses the caller's own environment, so one run uses one account and needs no `direnv`.
  - The script drops git's local variables, `CLAUDECODE` and `CLAUDE_CODE_EFFORT_LEVEL`, and adds `ATTACHMENTS_OFF`.
  - Calls go rep by rep, one at a time, in an empty temporary directory, each under `DEFAULT_TIMEOUT_S`.
- **Output.** Per-call lines and the report go to stdout. Refusal and stop reasons go to stderr, as in `run_review_marks.py` (`:478`, `:511`).
  - An answered call prints its record ID, rep, status and full reply, so a mismatch can be read without a result store.
  - A failed or timed-out call prints only its record ID, rep, status and exit status.
  - Each per-call line is flushed, so a redirected run can be followed and an interrupted one keeps its replies.
  - A refusal or stop prints fixed text. A stop also names the record ID and rep.
  - One handler in `main()` catches an `OSError` from any step, and the `UnicodeDecodeError` that a rule file raises when it is not UTF-8. It prints only the error's class name, as `run_review_marks.py:591-592` does for its rule file, because an error's own text can hold a path.
  - The child's stderr, the CLI's own error text, a tool name and a hook's reason are never printed (row 21).
  - Apart from the replies and the `--model` value, nothing printed names a config dir, an account, an environment value or the rule file's path.
  - The report heading holds:
    - the requested `--model`, as typed;
    - how many distinct models the answered calls resolved to, without their names (row 34);
    - the number of reps;
    - the first 12 hex digits of the rule file's SHA-256, the form that `score_review_marks.py:186` prints.
  - The report then gives one row per record, each on one line: ID, label, expected mark, the count of each verdict, and whether the majority agrees, differs or is undecided. A rep with no parsed verdict adds to neither count. A record is undecided only on a tie or when no rep has a parsed verdict (row 6).
  - It ends there, with no count per label, no percentage and no overall total (row 40).
  - The rows are built as data, and a thin printer renders them. One function does the whole run and returns the exit status with the rows. That function calls the printer, so it owns the heading and the rows. `main()` calls the function, returns only the exit status, and prints nothing but the error handler's class name.
- **Exit status.** Agreement never changes it.
  - 0: every call got a reply.
  - 1: a call failed or timed out. The report still prints.
  - 2: the run was refused or stopped, with a one-line reason and no report. The causes are:
    - a failed preflight check;
    - an `OSError` from any step, reading the rule file included;
    - a rule file that is not UTF-8;
    - a session that offers or uses a tool;
    - a hook that blocks the prompt.

**How it checks for a regression.** Run it on the rule text before a change and again after, and compare the per-record rows.

- Both runs go back to back from the same checkout and shell, with the same `--model` and `--reps`, so only the rule text differs.
- Only such a comparison is meaningful. One run's mismatch can mean that the rule and the label disagree (row 11), or that the fixture lacks evidence the rule asks about (row 17).
- A change in one record's row between two runs can come from sampling alone (G1). The check does not tell that apart from an effect of the rule.
- Verification steps 7 and 8 make one such comparison, against a rule that fixes nothing, to show that the check can detect a changed rule at all.

**How the missing evidence is marked.** `run_review_marks.py` is not edited. The new script imports its `FRAME`, lays out the four sections itself, and passes both to `build_disposition_prompt` (row 25).

- It cannot call `build_prompt`, which needs a line range and writes `(none)` for absent hunks (rows 3 and 17).
- `FRAME` still says that the scenario holds a cited location and nearby diff hunks. The two markers correct that. Each says that the information was not recorded apart from what the excerpt shows, because some excerpts name lines and one holds a hunk (row 26).
- The script repeats the four section headings. They sit inside `build_prompt`, so sharing them would need an edit to that file, and no code depends on the two copies matching.
- A comment where the script builds the prompt states why the question is not reworded here: the stored private arms depend on its bytes (row 4).

**Where the guard test's constants go.** The script and its tests need only the label vocabulary and the fixture's path from them.

- `PINNED_DIGEST`, `CARRIED_FIELDS` and `MAX_ID_LENGTH_EXCLUSIVE` stay in the guard test, which alone uses them.
- `LABELS` becomes a label-to-mark mapping in `evals/review_marks_test_helpers.py`, and the comment on what each label expects moves with it.
- `FIXTURE_DIR` and `RECORDS_FILE_NAME` move to the same helper module, under names that say which fixture they locate. They are spelled out there, not read from the script.
- The guard test and the new test file both import the mapping and the two path constants.
- The script keeps its own mapping and its own path constant. Two spellings of each are deliberate: one in the code, one for all tests (row 8).

**What CI runs.** `evals/test_run_labelled_findings.py` stubs `msmr._run_claude_to_completion`, the function that starts `claude` for a model call. The real argument building, stream reading and verdict parsing therefore still run. The live run stays local. The stub:

- returns the child's stdout lines and a timed-out flag, and sets `outcome.exit_status` and `outcome.stderr_tail`, as the real function does (`evals/measure_subagent_model_resolution.py:800-808`);
- makes a call fail through that exit status and time out through that flag, which `call_model` turns into the call's status (`evals/run_review_marks.py:365-368`);
- reads the prompt from `stdin` during the call, and records the command, environment and working directory;
- picks each answer from the record in the prompt and the number of calls that record has already had.

**Alternatives set aside.**

- *A mode of `run_review_marks.py`.* Its planning, environment, resume and conflict steps are all keyed on a private-store case (row 5), so each would need a second branch.
- *An export of the fixture into a private store.* The existing runner needs a `source` with line ranges, and the key needs a tier, stratum, cluster and logged disposition (rows 3 and 5). All of these would be invented. The store must also sit in the account's real config dir, beside private cases.
- *Question text that names only the evidence sent.* A `frame_for(evidence)` function in `run_review_marks.py` would supply it. The engineer took that edit out (row 24).
- *Optional `source` and `patch` on `Case`.* That puts branches in the private eval's prompt path for a case that only the new script has.
- *A separate loader module.* The loader is a path, a mapping and one JSON read, with one runtime consumer.

**Assumption ledger.**

**Root:** nothing compares the review rule's fix-or-not decisions with the nine public labels, so a change to the rule can move those decisions unnoticed.

**Givens:**

- **G1.** The same prompt can get different verdicts on different calls. Reason: the model vendor controls sampling.
- **G2.** The nine labels are right. Reason: they are the repository owner's judgments, and changing one is the owner's call.

**Rows:**

1. `[engineer-verified: "Fix-or-not question (Recommended)"]` The engineer selected this label when asked which thing the loader should check. The check asks whether each finding should be fixed in its PR. anchors: root
2. `[verified: evals/test_labelled_findings_fixture.py:31-34; commit 8a574326's message]` `fix in this PR` expects a fix. `non-blocking FYI` and `should not be raised` both expect no fix in the PR. The option description that proposed this mapping was the session's text, so the mapping rests on these sources and not on row 1. anchors: row1
3. `[verified: evals/run_review_marks.py:120-134, :211-220; build_prompt run on a fixture record with an empty source]` `build_prompt` raises `ValueError` when a case has no `path:A-B` source. No fixture record has a `source` or hunks field. anchors: root
4. `[verified: evals/run_review_marks.py:55-62, :397-420]` `FRAME` names a cited location and diff hunks. The runner refuses an arm whose stored answers were given to other prompt text, so any byte change to `FRAME` strands existing private arms. anchors: row3
5. `[verified: evals/run_review_marks.py:382-468, :471-539; evals/score_review_marks.py:62-75]` The runner's planning, resume, conflict check, environment capture and result writing all take a `CaseRef` into a config dir's store. The scorer rejects a key without a tier, stratum, cluster and logged disposition. anchors: root
6. `[verified: evals/run_review_marks.py:306-321, :354-375; evals/score_review_marks.py:41-59; majority() run on agreeing, tied and empty verdict lists]` `build_model_command`, `call_model` and `ArmResults.majority` need no store. `majority` returns `None` for a tie or for no parsed verdict. anchors: root
7. `[verified: evals/run_review_marks.py:41-45, :285, :291; evals/measure_subagent_model_resolution.py:752-754; six sites in evals/run_skill_evals.py]` The evals that launch from the caller's environment drop `CLAUDECODE`. The review marks runner drops the effort variable, which would override `--effort`, and turns attachments off. `call_model` always passes an explicit environment, so the launcher's own clean-up does not apply. anchors: root
8. `[verified: claude-skills/skills/test-conventions/SKILL.md:108-110]` A test spells out a value the code parses from a file instead of importing it from that code. Two test files that need the same value share one plain helper module. anchors: root
9. `[verified: evals/README.md:24-37]` A live eval's output is a human-read report, not a gate, and never runs in CI. Its `evals/test_*.py` tests do run there, with the `claude` call substituted. anchors: root
10. `[verified: docs/private-project-redaction.md:94-111, :568-579]` A figure about this repo's tooling can be published when it comes from this repository's own corpus on one account, through a command that refuses a wider corpus. Each new figure also takes a check against figures already published. anchors: root — superseded by row20: the single-account basis, which governs transcript measurements and not this score
11. `[verified: claude-skills/skills/code-review/SKILL.md:408-414]` The current rule says "FYI" and "non-blocking" are not reasons to defer. A model that applies it well may answer `fix` on a `non-blocking FYI` record. anchors: root
12. `[unverified]` A model given the whole of `code-review/SKILL.md` as the rule still ends its reply with a verdict line. The live run under Verification settles it. If replies lack the line, the README's example names a file that holds only the `## Finding disposition` section. anchors: root — superseded by row23: the fallback, which named a file that nothing produces
13. `[engineer-verified: "Change the private marks eval's prompt source"]` The change to the private marks eval's prompt source (`evals/run_review_marks.py`, and moving `reply_events` out of `evals/test_run_review_marks.py`) stays in this plan's scope. anchors: root — superseded by row24: the edit to `evals/run_review_marks.py` only
14. `[engineer-verified: "Change the merged guard test and share the label list"]` The change to the merged guard test and the shared label list (`evals/test_labelled_findings_fixture.py`, `evals/review_marks_test_helpers.py`) stays in this plan's scope. anchors: root
15. `[engineer-verified: "Split now"]` This plan is cut to a `Projected diff:` below 400 changed lines. anchors: root — superseded by row16: the engineer's later words say they meant to proceed without a split
16. `[engineer-verified: "I meant to proceed not split"]` This plan goes ahead at its `Projected diff:` without a split. anchors: root
17. `[verified: claude-skills/skills/code-review/SKILL.md:398; evals/run_review_marks.py:193-198, :218; evals/test_labelled_findings_fixture.py:36]` The rule's first DEFER criterion turns on whether the change touches the finding's code. No fixture field states that. In the review marks prompt, `(none)` under the diff hunks tells the model that no hunk lies near the cited lines. anchors: root
18. `[verified: claude --help on CLI 2.1.358]` The CLI documents `--safe-mode` as turning off `CLAUDE.md` files, skills, plugins, hooks and MCP servers. Admin-managed settings and the hooks of managed plugins still apply. anchors: root
19. `[unverified]` With the flags `build_model_command` passes, the model sees none of the account's instruction text. With `ATTACHMENTS_OFF` set, an `@path` in the prompt attaches no file. Verification step 7 settles both before the live run. anchors: row7, row18 — superseded by row33: the test in step 7 and the need for one
20. `[verified: docs/private-project-redaction.md:498-519, :568-579]` A count whose scope holds only this repo's own history, review-finding counts included, is outside the bar on wider corpora. Each new figure still takes the check against figures already published. anchors: root
21. `[verified: evals/run_review_marks.py:70-72, :254-257, :324-326, :506-511; evals/run_skill_evals.py:104-107]` A failed result's text is the CLI's own error. A blocked-prompt exception carries the hook's reason. A tool name can identify a project. `run_review_marks.py` prints none of these. anchors: root
22. `[verified: evals/run_review_marks.py:294-303, :475-484; evals/replay_bench/account.py:26-27, :73-80]` `run_review_marks.py` refuses an unsafe `PATH`, a missing `claude` and a CLI older than 2.1.271 before any model call. None of these checks needs a store. anchors: root
23. `[verified: awk '/^## /{p=($0=="## Finding disposition")} p' run on code-review/SKILL.md]` That command cuts out the section with no skill edit: 21,498 of the file's 102,185 bytes. The section also refers to checklist items above it (`:355`), so the whole file stays the README's example unless row 12 proves false. anchors: row12 — superseded by row30: the two byte counts
24. `[engineer-verified: "Take it out (Recommended)"]` The edit to the question text in `evals/run_review_marks.py` (`frame_for`) leaves this plan's scope. The new script reuses `FRAME` unchanged and marks the location and hunk sections as not recorded. Moving `reply_events` out of `evals/test_run_review_marks.py` stays in scope. anchors: root
25. `[verified: evals/run_skill_evals.py:910-920; evals/run_review_marks.py:55-62, :211-220]` `build_disposition_prompt` takes the question and the scenario as separate arguments. `FRAME` is a module constant. Another script can therefore send `FRAME` with its own scenario, with no edit to `run_review_marks.py`. anchors: row3
26. `[verified: grep for line references and hunk headers in evals/fixtures/labelled-findings/records.json]` Some excerpts name a file and its line numbers, and one (`7f45fb349af0`) holds a diff hunk. A marker that said no location or hunk was recorded anywhere would be false for those records. anchors: row17
27. `[verified: row 24's quote read against the question it answered; evals/test_run_review_marks.py:93-95, :844]` Row 24's quote covers only that the question-text edit leaves this plan. Reusing `FRAME` with the two markers rests on rows 25 and 26. Three helpers leave `evals/test_run_review_marks.py`, not only the `reply_events` that rows 13 and 24 name. The new test file also needs `write_program` and the hook-blocked event, and row 8 bars a second copy of either. anchors: row8, row24, row25, row26
28. `[verified: evals/measure_main_session_rule_adherence.py:2714-2724]` A provider can name a model by an ARN that carries a cloud account ID. That module's `_REPORTABLE_MODEL` matches only a short alias or a `claude-` ID whose segments are too short to hold one. anchors: root — superseded by row34: the filter's use in this plan
29. `[engineer-verified: "Proceed anyway"]` This plan goes ahead at its `Projected diff:` of about 830 changed lines without a split. anchors: root — superseded by row32: the 830 figure
30. `[verified: git diff 8a574326 2c5b4d38 -- claude-skills/skills/code-review/SKILL.md; row 23's command run on the file at 2c5b4d38]` Rows 11, 12, 17 and 23 describe the example rule file at `8a574326`, this branch's base. `origin/main` has since changed that file. At `2c5b4d38`, the passages that rows 11 and 17 rest on read the same. At that commit, row 23's command prints 25,183 of the file's 102,126 bytes. By that commit, no passage that a row cites in another file had changed. anchors: row11, row12, row17, row23
31. `[verified: evals/run_review_marks.py:324, :343; evals/measure_main_session_rule_adherence.py:2716]` `read_reply` returns the init event's `model` unchecked, so an answered call can carry `None` or another JSON type. A compiled pattern's `fullmatch` raises `TypeError` on either, which would lose the report after every paid call. anchors: row28 — superseded by row34: the pattern match, which this plan no longer makes
32. `[engineer-verified: "Cut as recommended (Recommended)"]` The planner makes one cutting revision along the architect consult's lines, to about 570 changed lines with a README addition of about 20 lines, and the nine-call rule-change check replaces the instruction-file probe in step 7. anchors: root — superseded by row39: the 570 figure
33. `[verified: every "@" in evals/fixtures/labelled-findings/records.json and in code-review/SKILL.md, at 8a574326 and at 12b91744; row 18]` No step tests row 19's two claims. The instruction-file claim rests on the CLI's documentation of `--safe-mode`, not on a run. If it proved false, both runs of a comparison would carry the same account text, so the comparison would still isolate the rule. The attachment claim has nothing to act on. Each `@` in the nine records and in the example rule file belongs to a Python decorator, a diff hunk header, a commit citation or a TypeScript directive, and none names a file. anchors: row18, row19 — superseded by row37: the list of `@` kinds
34. `[verified: evals/run_review_marks.py:314, :343, :518]` The requested model comes only from `--model`, so the operator already sees what is printed. The resolved names come from the CLI's stream, and the script prints only how many differ. The marks eval adds the same unchecked value to a set, so this script takes no more care than it does. anchors: row21
35. `[verified: evals/test_labelled_findings_fixture.py:29, :45-71, :93-94]` In CI, the guard test fails when the fixture's bytes change, a field is missing or a label is unknown. The script reads no other file as its fixture, so a check of its own could fire only on an uncommitted edit. anchors: row9
36. `[verified: evals/test_run_review_marks.py:309-328; evals/test_score_review_marks.py:61-66, :79-88]` Existing tests pin the flags that `build_model_command` passes. They also pin that `majority` takes the most frequent verdict and gives none for a tie or for no parsed verdict. The new script calls both unchanged. anchors: row6
37. `[verified: every "@" in evals/fixtures/labelled-findings/records.json, read with the text around it; git grep for "@" in code-review/SKILL.md at 8a574326 and at 12b91744]` Each `@` in the nine records belongs to a Python decorator, a diff hunk header, a commit citation or a bash `[@]` array expansion. Each one in the example rule file belongs to a TypeScript directive. None names a file to attach. anchors: row33
38. `[verified: git diff 8a574326 12b91744 -- docs/private-project-redaction.md; git grep for the heading at both commits]` Rows 10 and 20 cite that document's lines at `8a574326`, this branch's base. On `origin/main` at `12b91744`, an edit near line 120 moves every later line down by six, so § "New figures against the grandfathered set" starts at `:574` instead of `:568`. The passages both rows rest on are unchanged. The README cites the heading, so the shift does not affect it. anchors: row10, row20
39. `[engineer-verified: "Ask the architect. Don’t overoptimize for length if the design is optimal"]` The plan's size question is left to the architect's judgment, and the engineer does not want length optimized over design. anchors: root
40. `[verified: grep for "label" in evals/fixtures/labelled-findings/records.json]` Six records are labelled `fix in this PR`, two `non-blocking FYI` and one `should not be raised`. Each record's row names its label, so a count per label would only restate nine rows that fit on one screen. Leaving those counts out is the architect's judgment, not the engineer's words. anchors: row39
41. `[unverified]` The architect's judgment, not the engineer's words: Verification step 9 stops the change at 650 changed lines. No engineer decision sets a limit, and row 32's quote carries no figure. The projection is about 590 lines and rests on a draft that was never run, so the limit leaves about 60 lines for the draft's error. A larger overrun means that the design grew, and it goes back to the engineer. anchors: row32, row39
42. `[verified: evals/README.md:15-23]` That file already says that `claude -p` accepts an `ANTHROPIC_API_KEY` and that such calls bill per token. The new script's dry run prints the planned call count. Leaving both out of the new README section is the architect's judgment, not the engineer's words. anchors: row39

**Mechanisms:**

- **M1. A new script that calls the existing helpers.** It gives the fixture a reader without touching the private store's code path. The first two entries under "Alternatives set aside" are the lighter primitives checked. anchors: row1, row6
- **M2. Unchanged `FRAME`, with the location and hunk sections marked as not recorded.** One question text serves both evals, and the stored private arms stay valid. The model is told what is missing instead of being told that nothing was there. anchors: row4, row17, row24, row25, row26. Other routes checked:
  - *`build_prompt` with a stand-in source and an empty patch.* The stand-in must be a line range, which would be a false location. The hunk section would read `(none)`, and the rule's first DEFER criterion turns on that (rows 3 and 17).
  - *Leaving both sections out.* `FRAME` would then promise evidence that never appears, with nothing to say why (row 4).
  - *A second copy of the question text.* It can drift from the verdict line that `parse_verdict` reads.
- **M3. Launch from the caller's environment, after the existing preflight checks.** The fixture belongs to no account, so there is no store to match an account to. `run_review_marks.py` clears the runner's shell because each case brings its own repo's settings. Here no case has a repo, so a route or proxy the account needs comes from the caller's shell. anchors: row7, row22
- **M4. One row per record, with no totals and no threshold.** No source gives a pass bar for nine records, and one changed answer would move a total over so few by a large share. The rows of the three records that expect `not` expose a model that answers `fix` every time. anchors: row9, row11, row40, G1
- **M5. Printed rows, and no score committed.** A score is any count of matches that a reader takes from the rows. The rows come only from the committed fixture, which is this repo's own history. The script reads no transcript and no private store. This PR puts no score in a file, a commit message or its body. anchors: row20
- **M6. One label mapping and one fixture path for all tests.** anchors: row2, row8
- **M7. Fixed text for every failed call and stop.** The caller's shell can hold an account tied to private work, and run output can end up in a PR. The operator can see the hidden error by running `claude -p` by hand in the same shell. anchors: row21

## Critical files

One `code-writer` dispatch covers every file, because the script, its tests and the shared helper depend on the same facts.

- `evals/run_labelled_findings.py` (new). The loader, prompt, preflight, launch loop, report and command line.
  - Reuse from `run_review_marks`, which is not edited: `FRAME`, `SYSTEM_PROMPT`, `ARGV_PROMPT`, `build_model_command`, `call_model`, `_check_cli_version`, `_LaunchRefusedError`, `ToolAccessError`, `ATTACHMENTS_OFF`, `EFFORT_LEVEL_VARIABLE`, `DEFAULT_TIMEOUT_S` and `_positive_int`. The evals already use each other's underscore names this way (`evals/run_review_marks.py:296`, `:360`).
  - Reuse from `replay_bench.account` and `review_bench.runner`: `refuse_unsafe_path` and its `HarnessInvalidatedError`.
  - Reuse from `review_marks_store`: the marks and the statuses.
  - Reuse from elsewhere: `run_skill_evals.build_disposition_prompt` and `BlockedPromptError`, `measure_subagent_model_resolution.environment_without_git_local_vars`, and `score_review_marks.ArmResults.majority`.
  - The module docstring is also the `--help` text, as in `run_review_marks.py:563`. It points to the README section and states:
    - that the run is dry without `--execute`;
    - what each exit status means, and that the reason for a 2 goes to stderr;
    - when a record is undecided;
    - that a resolved-model count above 1 means the run mixed models, so a comparison that uses it is not valid;
    - that a failed call prints no CLI text, and that running `claude -p` by hand in the same shell shows the error.
- `evals/review_marks_test_helpers.py`. Add the label-to-mark mapping with its comment, and the constants for the fixture's directory and file name. The module docstring covers the new contents. Move these here from `evals/test_run_review_marks.py`:
  - `reply_events`, unchanged. A test that needs another resolved model sets it on the init event, as `:372` does;
  - `write_program`, which makes an executable file and brings its `import sys`;
  - the hook-blocked stream event, an inline value at `:844` today, as a function that takes the hook's reason.
- `evals/test_run_review_marks.py`:
  - Import those three from the helper module.
  - Drop `import sys`, which nothing else in the file uses.
  - Add no test, and change no assertion.
  - Keep the init event with no tool list in this file, because no other file uses it.
- `evals/test_labelled_findings_fixture.py`. Check labels against the shared mapping in place of `LABELS`, and import the two path constants in place of its own. `records.json` and `PINNED_DIGEST` do not change.
- `evals/test_run_labelled_findings.py` (new). It holds 12 test functions, one per item below, and all run on the committed fixture.
  - **Shared by all of them:**
    - `PATH` names one test directory, which holds an executable placeholder `claude` that prints a version.
    - Expected records come from the fixture at the helper module's path constants, not from the script's.
    - `CLAUDE_CONFIG_DIR` holds a distinctive value, and the rule file sits in a directory with a distinctive name.
    - One helper starts every run, through the run function or `main()`. It asserts that none of these is on stdout or stderr:
      - the `CLAUDE_CONFIG_DIR` value;
      - the rule file's directory name;
      - either resolved-model name the stub gives: the init event's `model`, and the second name that test 7 sets. Both differ from the requested `--model`.
    - That assertion covers the dry run and every failure, stop and refusal. It also covers the heading and rows of every run that reports, tests 7 and 9 included, because the run function prints them.
    - Results are asserted on the rows that the run function returns.
    - Printed text gets presence and absence checks only.
  1. **Dry run.** With no `claude` in the `PATH` directory, it exits 0, prints the planned call count and never reaches the stub.
  2. **Label mapping.** With a model that always answers `fix`, each record's row agrees exactly when the shared mapping says `fix`. With one that always answers `not`, the reverse holds.
  3. **Votes filed under the right record.** With `--reps 3`, the run exits 0 and each record's row shows its own counts and result. The test varies three of the `fix in this PR` records:
     - one gets 2 `fix` and 1 `not`;
     - one gets 1 `fix` and 2 `not`;
     - one gets three replies with no verdict line, and is undecided on 0 and 0.

     Every other record gets three `fix` replies, and its row counts 3 and 0. The test also checks the printed report from the heading on, because the per-call lines above it already print every record ID. There, each of the nine records has its ID and its label on the same line.
  4. **Prompt.** Each prompt holds the rule text and exactly one record's description and excerpt. None holds a label, a record ID or a lens name. The text before `<scenario>` holds `Verdict: fix` and `Verdict: not`, both spelled out in the test, so a later `FRAME` that asks for a reply `parse_verdict` cannot read fails here.
  5. **Missing evidence.** The cited-location section and the diff-hunk section each hold the words `not recorded`. The test reads each section alone, because two records' own excerpts use those words. It cuts the scenario at the four headings, spelled out in the test, and ends the last section at `</scenario>`. No prompt holds `(none)`.
  6. **Command.** Every launched command holds the requested `--model` and `--safe-mode`. The other flags are pinned already (row 36).
  7. **Printed output.** A reply is printed. The heading holds the requested model, the reps and the first 12 hex digits of the SHA-256 that the test computes from its own rule file. The reps and the resolved-model count are each matched in a phrase the test spells out, because a bare digit could match the digest. The resolved-model count reads 2 when calls resolve to two models, and 1 when they resolve to one.
  8. **Launch environment.** The child keeps the caller's `CLAUDE_CONFIG_DIR` and gets `CLAUDE_CODE_DISABLE_ATTACHMENTS` as `"1"`, spelled out in the test. It lacks `CLAUDECODE`, `CLAUDE_CODE_EFFORT_LEVEL` and `GIT_DIR`, each of which the test sets in the caller's environment. Its working directory is empty.
  9. **Failures.** With `--reps 3`, a run with one failed call and a run with one timed-out call each exit 1, print that call's status and still give the report. The affected record's row keeps the verdicts of its other two reps. Neither stream holds the child's stderr text or the CLI's error text.
  10. **Stops.** An offered tool and a hook-blocked prompt each exit 2 after one call, with the reason on stderr and no report. Neither stream holds the tool name or the hook's reason.
  11. **Preflight refusals.** A missing `claude`, a `PATH` with a relative entry and a CLI below the minimum version each exit 2 before any model call, with the reason on stderr.
  12. **Unreadable rule file.** Through `main()`, a directory passed as the rule file and a rule file that is not UTF-8 each exit 2 before any model call, with the exception's class name on stderr. Reading a directory fails for every user, root included.
- `evals/README.md`:
  - Add a section of about 20 lines after "Review marks eval". It leaves out what that section and the script's `--help` already say.
  - Add one bullet under "A prompt blocked by a hook", directly after the review marks bullet, so that the "(last bullet)" pointer there stays right.
  - Keep each `§` citation on one line, and name no per-account state path. CI checks both, and `select-tests.py` leaves this file to CI.
  - The new section states only:
    - what the check asks, and that `fix in this PR` expects `fix` and the other two labels expect `not`;
    - the dry-run and `--execute` commands, with `claude-skills/skills/code-review/SKILL.md` as the example rule file and 3 reps;
    - that a run sends the whole rule file on each call;
    - that a run uses the shell's account and environment;
    - how to compare a rule before and after a change:
      - write the earlier text to a scratch file with `git show <base>:<path>`;
      - run both back to back from the same checkout and shell, with the same `--model` and `--reps`;
      - save each run's output outside the repository;
    - that only the comparison means anything, and that there is no pass bar;
    - in the same README bullet, that one record's change can be sampling alone, which the check does not tell apart from the rule's effect;
    - that the script's `--help` defines the exit statuses, when a record is undecided and what the resolved-model count means;
    - that replies print in full, so only public rule text belongs in `--rule-file`;
    - that a score quoted publicly first takes the check in `docs/private-project-redaction.md` § "New figures against the grandfathered set".

Projected diff: about 590 changed lines (script 203, its tests 288, README 21, shared test helpers 41, marks eval tests 23, guard test 14). The script and test figures rest on a scratch draft of both files that was never run, so the real files can come out longer. Without the per-label counts, that draft comes to 202 and about 286 lines. Verification step 9 stops the change at 650 (row 41).

## Verification

Before any code is written, sync the branch to current `origin/main` and check rows 11, 17 and 23 again on that tree (row 30). Find each passage by its text, not by the line a row cites, because `origin/main` has moved the lines. If a passage they rest on reads differently there, stop and report it.

Send each check's output to a scratch file outside the repository.

1. `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py` passes.
2. `scripts/venv-run.sh ruff check claude/.claude/ claude-skills/ plugins/ evals/` passes.
3. `git diff --merge-base origin/main --stat -- evals/run_review_marks.py` prints nothing, so this branch leaves the private eval's question text and code untouched. The merge-base keeps another PR's edits out of the result, and the command covers uncommitted edits too.
4. `git grep --untracked -l '"should not be raised"' -- 'evals/*.py'` lists exactly `evals/run_labelled_findings.py` and `evals/review_marks_test_helpers.py`.
5. `git diff --merge-base origin/main --stat -- evals/fixtures/` prints nothing.
6. A dry run reports 27 planned calls, and starts no `claude` process:

   ```bash
   scripts/venv-run.sh python3 evals/run_labelled_findings.py --rule-file claude-skills/skills/code-review/SKILL.md --model <model> --reps 3
   ```

7. A run under a rule that fixes nothing gives step 8 something to compare with. A one-line scratch rule file outside the repository says that every finding is deferred and none is fixed in its PR. The command in step 6, with that file and `--reps 1 --execute`, makes nine model calls and exits 0.
8. One local live run, the command in step 6 with `--reps 1 --execute`, makes nine more model calls. It follows step 7 back to back, with the same shell, checkout and `--model`. Both run on a tree synced to current `origin/main`, so this one tests the example rule text that is on the default branch.
   - It passes when it exits 0 and every record's reply has a parsed verdict, which also settles row 12.
   - At least one record must answer `fix` here and `not` in step 7. This shows that the check can detect a changed rule. If none does, stop and tell the engineer.
   - If exactly one reply lacks the verdict line, run this step once more, because one slip can be sampling noise (G1). The step passes if every reply in the repeat has the line.
   - If more than one reply lacks the line, or any reply in the repeat does, row 12 is false. The README's example then changes to a scratch file that row 23's command writes, and this step runs again with that file. The change adds about 3 lines to the README section: the command, and a sentence that says to run it on both versions of the rule.
   - How many answers agree with the labels is not a pass condition.
9. The change's size is measured before step 7's paid calls, and again if step 8 changes the README. With the task's files staged, so that the new files count, this command prints the insertions and deletions of each file:

   ```bash
   git diff --cached --merge-base origin/main --numstat -- . ':(exclude).claude/plans'
   ```

   If the two columns add up to more than 650 (row 41), stop and give the engineer the per-file figures. Do not ship the change or trim tests to fit.

The PR body:

- names all three helpers that leave `evals/test_run_review_marks.py`, because rows 13 and 24 name only `reply_events` (row 27);
- says that steps 7 and 8 completed and that at least one answer changed;
- gives no score and quotes no output.

## Out of scope

- **Replaying the architect's challenge step.** The engineer chose the fix-or-not question. The records carry no disposition or rationale to challenge.
- **A pass threshold, or an exit status that depends on agreement** (M4).
- **Committing or publishing a score** (M5).
- **A `--timeout-s` flag.** In `run_review_marks.py` it bounds one call, not the run, so it would not add an overall limit.
- **Refusing a rule file that holds an `@path`.** The example rule names no file that way (row 37), the script turns attachments off, and the README limits rule files to public text.
- **Refusing a temporary directory under `$HOME`.** What such a directory adds is an ancestor's `CLAUDE.md`, which `--safe-mode` is documented to turn off (row 18). `run_review_marks.py` has no such refusal either.
- **Stored results, resume, and a paired comparison of two runs.** A full rerun is nine calls per rep, and two saved outputs can be compared by hand.
- **Adding a location or diff hunks to the fixture.** That would change the pinned bytes the owner approved labels against.
- **Sending `defect_class` to the model.** The existing question does not send a reviewer lens either, and one question should serve both evals.
- **A skill edit that gives the disposition criteria their own anchored block.** `--rule-file` accepts any file, and row 23's command cuts the section out when a narrower rule is needed.
- **The review marks eval's question text, code and private stores** (row 24). Only helpers in its test file move.
- **Findings from the first three review rounds that the cut declines** (row 32). Each reason is the plan author's:
  - *Checking the fixture for an unreadable file, bad JSON, a missing or non-string field or an unknown label, and testing each check.* CI pins the file's bytes, and the path is a constant (row 35).
  - *Probing with paid calls for account instruction text, and running the attachments canary first.* Neither result would change how a comparison reads (row 33).
  - *Printing and testing a digest of the prompt apart from the rule.* Both runs of a comparison use one checkout, so only the rule can differ.
  - *Hiding a model name that could hold an account ID, and handling a resolved model that is absent or not a string.* The script prints no resolved name (row 34).
  - *Testing that each line is flushed.* A lost flush delays the output but changes no result.
  - *Pinning the 600-second limit.* The script imports the marks eval's constant, and the README no longer states a figure.
  - *Testing an `OSError` from each step.* One handler catches them all and prints only the class name.
  - *Spelling out every command flag, and testing more vote splits.* Existing tests pin both (row 36). A run also stops if the session offers any tool but the harmless one that the marks eval allows (case 10).
  - *Comparing the section headings with those of `build_prompt`.* No code depends on the two copies matching.
  - *Testing `--reps 0` and a missing required flag.* `argparse` and the reused `_positive_int` handle both.
  - *README text on the CLI minimum, time limits, headings, model names, the attachments setting, the list of variables a call inherits, and what two matching tables fail to show.* The first three are visible in the script or its refusal message. The rest changes nothing a user does, or is in the "Review marks eval" section.
