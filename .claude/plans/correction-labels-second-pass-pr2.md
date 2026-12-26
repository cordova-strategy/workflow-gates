# Plan: `--pass second` and the model check for `correction-labels`

## Context

Goal: let a second `correction-labels` labeler pass, on another Claude model, run beside the first over the same candidate file, with `--pass second` on `plan` and a report of which model family labelled each pass.

Ask: "Isn't there a more sensible way to do this? Like have multiple classifiers from different model families and then show me the ones where they disagree?" (carried from a handoff, confirmed via label "Yes, still the goal")

Problem: today the script has one pass. A second labeling of the same file is filed under the same dispatch sentence, so its returns overwrite the first pass's labels. Why now: PR 1 has merged, the engineer has read its problem counts on a finished run, and the read pointed to building the second pass. Intended outcome: each pass has its own returns and retry, a stop in either pass stops both, and the engineer can see whether the two passes ran on different model families.

Series: the design of record is `.claude/plans/correction-labels-second-pass.md` (Approach, "Part 2" and "How it ships"), cited below as the design plan. PR 1 (problem counts) is merged. This plan is for PR 2 (`--pass` and the model check). Two PRs follow it: PR 3 (`compare --pass second`, its tests and docs), then PR 4 (the skill's new flow). Each gets its own plan.

## Approach

`correction-labels plan` takes `--pass second`. The pass is part of the dispatch sentence, so the second pass gets its own returns and its own retry from the code that exists today. `plan` reads both passes on every run, so a stop in either pass stops it under both. With `--pass second`, `plan` also prints which model family labelled each pass, and warns when the two passes do not differ.

This is the design plan's Part 2 with three changes:
- a stop is found through a batch's dispatch sentence, as today, and not matched to the candidate file (row 26);
- `--pass` is registered inline on the `plan` parser (row 2);
- the shared-family warning claims less (**The model check**).

**The pass.**
- `plan` alone takes `--pass`, with `second` as its one choice. Without it, `plan` acts on the first pass.
- The second pass's sentence is the first pass's followed by ` Pass second.`. The scan parses that suffix and the labeler reads it, so its wording is fixed.
- `plan` always builds both passes' batches from one file load, one `_plan_batches` call and one scan. It lists, counts and exits by the pass it acts on, unless either pass holds a stop.
- `report` and `sample` build and read the first pass alone.
- A transcript is matched to a batch as today, by the one dispatch sentence in its prompt. Under `plan`, the scan looks among both passes' sentences at once (row 27).

**A stop.**
- After a `barred_call` or `read_failed` in either pass, `plan` exits 4 and lists nothing, with or without `--pass`. An unparsed transcript of either pass makes it exit 1 in the same way.
- Output order: the notice, the first pass's stop lines, a line that names the second pass, the second pass's stop lines, the unreadable-files line, the `models:` line and its warnings, the totals line. The naming line prints only when the second pass has a stop line. It therefore comes straight after the notice only when the first pass has none, which PR 4's skill text relies on.
- The totals line counts the batches of the pass that `plan` acts on. For a stop in the other pass it reads `barred_call 0` and `read_failed 0` beside exit 4, and the stop lines give the cause.
- A rename clears a stop in either pass, as today, because the path is in both passes' sentences. What the skill and the doc tell the engineer to do at exit 4 and exit 1 therefore still holds, and stays as it is. The doc's account of the lines that `plan` prints at exit 4 does change, since each pass prints its own.
- The rename also drops the file's finished labels in both passes. The doc says so in this PR, where it gives the rename. The skill says so in PR 4, because it runs no second pass before then.

**The model check.** It prints under `--pass second` only, and never changes the exit status.
- Each batch takes the model families of the return that supplied its labels, read from `message.model` on that transcript's assistant records. A return with no readable model counts as `unknown`. A `missing` or stopped batch has no such return and is in no count.
- The `models:` line gives, for each pass, each family with its batch count, in alphabetical order, and `none` for a pass with no counted batch. A batch whose return names two families counts under both.
- A `WARNING` line gives the number of batches that have a family name other than `unknown` in common between the passes. It says that both passes read the same family name on those batches, so they do not show how two families differ. It does not say that one model labelled both, because the check sees only the family, and two unrecognized models both read `other`.
- A second `WARNING` line says that the difference is unconfirmed when either pass has an `unknown`.

**Alternatives set aside.** The design plan weighs the wider ones: telling passes apart by model, a copy or link of the file per pass, a free pass name, and refusing when the passes share a family. A lookup or a scan for each pass is in row 27.

**Publication.** The design plan's "What may be published" governs every text in this PR. Nothing here states a figure from a real run, or gives counts or an ordering as a reason.

**Root:** A second labeling of one candidate file has no identity of its own. Returns are filed by dispatch sentence, so a second set replaces the first. A stop is tied to that sentence too, so giving the second pass a sentence of its own would leave the first pass's stop behind.

**Givens:**
- The model a dispatch requests is not guaranteed (`docs/auto-mode.md` § "Subagent delegation under auto mode"). The harness vendor sets this.
- The first pass's returns can already exist, under sentences with no suffix. They record runs that came before this change.
- The harness deletes transcripts, labels and stops included, on its own schedule. The harness vendor sets this.

**Ledger:**

1. A suffix on the sentence separates returns and retries with no change to how either works. `_sentence_of_prompt` matches a whole prompt line by equality, and `_outcome_of` and `_is_dispatchable` see only the returns filed under a batch's sentence. [verified: `correction_labels.py:115-120`, `:437-449`, `:459-464`, `:557-559`; `correction_labels_returns.py:164-167`, `:262-268`] — anchors: root
2. `--pass` is an argparse `choices` flag with dest `pass_name`, registered inline on the `plan` parser, as `--page` and `--acts` are on theirs. `third`, an empty string, `Second` and `second` with a trailing line feed each exit 2 while arguments are parsed, before a file is read. `report --pass second` exits 2 as an unrecognized argument in either position. [verified: an argparse probe of a parser with this shape; `correction_labels.py:785-796`] PR 3 moves the registration to a function when `compare` becomes its second user. — anchors: row1
3. A stop is matched by content key and a path that still names a file. A lighter match misses a stop. Equality with both passes' sentences misses one after the path is typed with `//`, `/./` or `/sub/../`, or after the file list changes, since shared lines move a later file's batches. Refusing a path that is not in normalized form misses the changed file list too. The content key alone would keep a stop after the rename that is meant to end it. [verified: `correction_labels.py:115-120`, `:183-198`, `:295`, `:378-392`] — anchors: root — superseded by row26: the whole row
4. One place in `correction_labels_returns.py` builds the sentence and reads it back, because that module cannot import `correction_labels.py`, which imports it. A full match with the path taken greedily reads back a path that holds U+2028, `//` or text that looks like the rest of a sentence, with and without the suffix. It rejects any other trailing text. [verified: a regex probe over made-up paths; `correction_labels.py:31-37`] — anchors: row3 — superseded by row26: the whole row
5. A rule 2 transcript is checked against the path in its own sentence. `_is_allowed_call` compares a Read's path with the batch's as literal text, so checking it against the path on the command would make a barred call out of the ordinary Read in a clean return under another spelling. [verified: `correction_labels_returns.py:121-133`] — anchors: row3 — superseded by row26: the whole row
6. A stop line prints the path in the stopped transcript's sentence, not the path on the command. A path the command does not name prints through `_display_text`, uncut, because it came from a transcript. For a batch's own stop the two paths are the same, so those lines stay as they are. For a stop found through a copy or a link they differ, and renaming the file on the command would not end the stop. [unverified: a design choice] — anchors: row3 — superseded by row26: the whole row
7. `os.path.isfile` decides whether the path still names a file. [verified: the source of `os.path.isfile`, which returns False on `OSError` and `ValueError`] Three cases follow, and the doc states them:
   - A new file put at the old path brings the stop back.
   - A rename that changes only letter case does not end the stop where the file system ignores case.
   - A path the account cannot stat reads as no file.

   Comparing the content at the old path would settle the first case, but it reads a file the command does not name, for a case that already errs toward the stop. That stop still ends by renaming the file at the path its line prints. — anchors: row3 — superseded by row25: that `os.path.isfile` is the check — superseded by row26: the whole row
8. The stop test, the exit status and the totals need separate values. One status list feeds all three today, and one `_stop_lines` call over both passes would merge two stops on one file into one line and drop a transcript path the engineer needs. [verified: `correction_labels.py:522-542`, `:564-571`, `:584-594`] — anchors: root
9. A command that plans no batch can still skip the scan. A line is over-long by its own length, and a duplicate needs an earlier file on the command that holds the same line. So when no line joins a batch, every line is over-long, and no command could have dispatched one. [verified: `correction_labels.py:378-392`, `:457-458`] — anchors: row3 — superseded by row26: the whole row, since the scan again matches batches alone
10. `report` and `sample` pass the scan no content keys, so a second-pass stop, an unparsed second-pass transcript and a stop under another spelling leave their output as it is. They dispatch and compare nothing. [unverified: a design choice, from the design plan's rows 26 and 34] — anchors: root — superseded by row26: the content keys, and the stop under another spelling
11. The family read never raises and never prints a raw model string. Before it calls `render._fam`, it skips a value that is not a string, an empty string and `pricing._SYNTHETIC_MODEL_ID`. A value that is not a string would raise there, because `render._fam` calls `model.lower()`. `render._fam` maps an unrecognized string to `other`. The scan serves `report` and `sample` too, so a raise would leave a finished run unreadable. `pricing.py` imports only `corpus` from the package, so the import makes no cycle. [verified: `render.py:13-21`; `correction_labels_returns.py:182-201`; `pricing.py:16`, `:286`] — anchors: root
12. The shared-family warning goes batch by batch, since both passes come from one batch plan and pair up in order. A comparison of whole passes would miss a second pass that ran only partly on the first pass's family. Two batches that both read `other` count as shared, because nothing shows that they differ. [verified: `correction_labels.py:369-393`] — anchors: row11
13. After a second-pass stop, the rename may orphan the first pass's returns, so a comparison then needs both passes again. The PR adds no control that lets labels outlive a rename. [unverified: the handoff records "Yes, accept it (Recommended)" as the engineer's selected label for whether that cost is acceptable. The option's description was the agent's wording] — anchors: row3
14. After a stop in the second pass alone, the skill may still run `report` and the blind check over the first pass. PR 4 writes that text, and this PR gives it the sign to look for, which is the naming line straight after the notice. [unverified: the handoff records "Yes (Recommended)" as the engineer's selected label for that question. The option's description was the agent's wording] — anchors: row8
15. Exit 1 stays a full stop, since its traceback names no pass. [unverified: the handoff states it, and the design plan recommends it] The failing transcript can now sit under another spelling of the path, or under a copy's path. The doc's first exit-1 step looks for prompts that name the candidate files, so it must also find those that carry a file's content key. The skill's exit-1 text speaks only of renaming "a candidate file", so it changes too. [verified: `docs/transcript-analysis.md:1165-1170`; `correction-labels/SKILL.md:110`] — anchors: row3 — superseded by row26: every change to the exit-1 text of the doc and the skill
16. The suffix does not change how a labeler labels. [unverified] Its sentence in `### Input` is the only edit under `## Labeler rules`. — anchors: row1
17. The first pass's labels exist only in its labelers' transcripts, so PRs 2 to 4 and the second pass have to finish before the harness deletes them. Otherwise the first pass is labelled again. The documented default is 30 days. [verified: `docs/cost-ledger.md:5-7`] Which value applies to the engineer's account is [unverified]. A deleted return shows as `missing` in `plan`, so the loss is visible and costs a relabel, not a wrong result. — anchors: root
18. The new test file drives only the command line, so it stays out of `TEST_FILES`. A listed file must read a package module by attribute, and only a file that imports the package must be listed. [verified: `test_transcript_package_module_prefixes.py:541-551`, `:592-603`] — anchors: root
19. This PR carries a CHANGELOG entry, which the design plan left to PR 4. `plan` changes for everyone who installs this repository on their next `git pull`, and it can exit 4 on a file where it listed batches before. [unverified: a design choice] — anchors: row3 — superseded by row26: the whole row, since the match was its reason
20. Both capped files keep room. `correction_labels.py` has 796 lines against the 1,000-line limit, and the skill has 17,180 characters against 19,000. [verified: `wc -l`; `wc -m`; `docs/design-decisions/code-file-line-limit.md`; `limit_for` in `check-skill-length.sh`] — anchors: root
21. Matching a stop to the candidate file (rows 3 to 7) stays in this plan's scope. [engineer-verified: "Keep it"] — anchors: root — superseded by row26: the whole row
22. This plan goes ahead at its `Projected diff:` without a split. [engineer-verified: "Proceed anyway"] — anchors: root
23. The scan looks up a first-pass sentence first, and a second-pass one only when that finds no match. One lookup over both passes would find two matches in a prompt that holds a sentence of each. `plan` would then lose a stop that today's `plan` counts, while `report` still counted it. Each lookup is today's `_sentence_of_prompt`. [verified: `correction_labels_returns.py:164-167`, `:262-268`; `correction_labels.py:459-464`] — anchors: row1 — superseded by row27: the whole row
24. A sentence with a relative path matches no file. The command refuses a relative path, so it never builds such a sentence, and testing one would make the exit status depend on the folder `plan` runs in. [verified: `correction_labels.py:185-186`] — anchors: row7 — superseded by row26: the whole row
25. `Path(path).is_file()` decides whether the path still names a file, as it does for the paths on the command. It accepts a trailing `/` or `/.`, which `os.path.isfile` rejects. With `os.path.isfile`, a stop under such a spelling would go once the path is retyped without it. It too returns False on `OSError` and `ValueError`, so row 7's three cases stand. [verified: `correction_labels.py:187`; a probe of both checks over one file on Python 3.14.10; the source of `Path.is_file`] — anchors: row3 — superseded by row26: the whole row
26. Matching a stop to the candidate file (rows 3 to 7) leaves this plan's scope. [engineer-verified: "I'm not retyping the file path or copying the file or changing the file list dude. An agent is running the pass full stop and I'm not manually changing anything about the files"] — anchors: root
27. One sentence mapping covers both passes, through `_batch_outcomes` and `find_labeler_returns` as they are today. Under `plan`, a prompt that holds a sentence of each pass then belongs to no batch, which is today's rule for any two batches' sentences. `report` and `sample` map the first pass alone, so they give such a prompt to the first pass's batch. The plan accepts that difference, because the skill's prompt template holds one sentence. No prompt from before this change holds the suffix, so `plan` loses no stop that it finds today. A lookup in the first pass and then the second would give such a prompt to the first pass, and a scan for each pass would give it to both. Neither changes anything for a prompt that the template produces. [verified: `correction_labels.py:452-465`; `correction_labels_returns.py:164-167`, `:262-268`; `correction-labels/SKILL.md:44-48`] — anchors: row1
28. `plan` builds both passes' batches with and without `--pass`. The scan matches only the sentences it is given, so a run that built one pass would list batches after a stop in the other. [verified: `correction_labels.py:459-464`] — anchors: root

## Critical files

One phase and one `code-writer` dispatch, because the modules, tests and docs share the same facts about the two passes.

An implementation that matches stops to the file is staged and not committed. The dispatch removes from it. Below, "Stays" and "Comes out" speak of that staged diff, and text that comes out goes back to what `git show HEAD:<path>` prints.

- `claude/.claude/scripts/transcript_analysis/correction_labels_returns.py`:
  - Stays: the model families alone. `_readable_family` reads one with `render._fam` and `pricing._SYNTHETIC_MODEL_ID` (row 11), `_scan_labeler_transcript` collects them, and `LabelerReturn` carries them.
  - Comes out: everything else. `find_labeler_returns`, `LabelerScan`, `_is_allowed_call` and the module docstring end with no diff. The sentence builder, its reader, `SentenceParts` and `_file_matched_sentence` go.
- `claude/.claude/scripts/transcript_analysis/correction_labels.py`:
  - Stays:
    - `_Batch.pass_name`, a last field that is `None` by default;
    - `_BatchOutcome.model_families`, `_families_text` and `_model_lines`;
    - the naming line, the `models:` line and the warnings in `heading_lines`, so the output budget counts them;
    - `--pass` on the `plan` parser. Its help text says what it selects, and that no action prints the second pass's labels.
  - Changes:
    - `dispatch_sentence` builds the sentence itself again, and adds the suffix for a named pass. The constant for the name `second` moves here.
    - `_classify_batches` takes the passes to build, the first alone by default. It gives `_batch_outcomes` the batches of every pass in one list (row 27). The second pass's batches are copies with the pass name set.
    - `_run_plan` splits the outcomes by their batch's pass, and calls `_stop_lines` once per pass. It keeps separate values for the stop test, the exit status and the totals (row 8).
    - the module docstring says that `plan` reads both passes, that a stop in either ends it, and that `report` and `sample` read the first pass alone.
  - Comes out: `_Stop`, `_PassClassification`, `_stop_of_returns`, `_scan_returns`, `_classify_pass`, the content keys, and the command's paths as an argument of `_stop_lines`. `_batch_outcomes`, `_stop_lines`, `_Classification`, `_run_report` and `_run_sample` end with no diff, and `_outcome_of` differs only by the families.
- `claude/.claude/scripts/tests/_correction_labels_helpers.py`:
  - Stays: the pass name on `dispatch_sentence` and `label_batch`, the agent id that carries the last line and the pass, the model arguments of `write_labeler_transcript`, the new line prefixes, `GREP_CALL`, `READ_ERROR`, `labels_for`, `full_batch`, `add_unparsed_line`, and `parse_plan_output` with `parse_plan` over it.
  - Changes: `label_under` takes the candidate file, not a path spelling and a key, and calls `label_batch`. Its name and docstring no longer speak of a path as typed. `parse_plan_output` splits lines as `parse_plan` does at `HEAD`.
- `claude/.claude/scripts/tests/test_transcript_correction_labels_passes.py` (new), command line only.
  - Comes out: `TestOneSentenceOfEachPass`, whose prompt the skill's template does not produce (row 27), `TestTwoSentencesAtMostOneOfABatch`, `TestStopsMatchedToTheFile`, `TestFileMatchedStopLines`, `TestNoFileMatch`, every case of `TestStopsEnd` but the rename, the other-spelling case of `report` and `sample`, and the helpers and docstring text that only these use.
  - Stays, as listed from here to the end of this file's entry.
  - Passes:
    - a return with the suffix does not answer a batch without it, nor the reverse;
    - `plan --pass second` lists a batch whose first-pass retry is spent, and each `plan` form exits by its own pass when one is `incomplete` after a spent retry and the other is complete, both ways round;
    - allowed: with no stop in either pass, `plan --pass second` lists every batch the second pass has not labelled. One case asserts a whole listed batch line, with the suffixed sentence in `dispatch` spelled out.
  - Stops across passes:
    - denied: a `barred_call` and a `read_failed` in either pass each make `plan` exit 4 and list nothing, with and without `--pass second`;
    - after a second-pass stop alone, the naming line comes straight after the notice, and the totals line counts the acted pass's own batches with `listed 0 of 0`;
    - both passes stopped on one file with one status print one stop line each, each with its own transcript, with the naming line between them;
    - with those two stops, an unreadable subagent file, a shared family and an `unknown`, `plan --pass second` prints every line in the order the Approach gives;
    - a first-pass stop alone prints no naming line;
    - denied: an unparsed transcript of either pass raises, with and without `--pass second`;
    - allowed: after a stop in either pass, and after an unparsed transcript, renaming the file lists every batch in both passes again. Each case first asserts exit 4, or the raise, from the same fixture.
  - `report` and `sample`: a second-pass stop and an unparsed second-pass transcript each leave their output and exit status unchanged, byte for byte. The same fixture makes `plan` exit 4, or raise.
  - The flag:
    - `--pass` with `third`, an empty string, `Second`, or `second` and a trailing line feed exits 2 with empty stdout, even when the file named does not exist, and stderr names the option and not the file;
    - `report --pass second` and `sample --pass second`, over a file that exists, exit 2 with empty stdout, and stderr calls `--pass` unrecognized.
  - Models. Each case asserts the whole `models:` line, which warnings print, and the exit status that the pass's batches give:
    - two families, with more labelled batches in one pass than in the other;
    - one family in both passes over two batches, which counts 2 batches as shared;
    - a second pass with one batch on the first pass's family and the rest on another, which counts 1 batch as shared;
    - two batches on two families, swapped between the passes, which counts none as shared;
    - a return that names two families, which counts under both;
    - two returns under one sentence on different families, where only the latest counts;
    - an unrecognized model in both passes, which counts as shared;
    - an `incomplete` batch in either pass, which is counted and can share a family;
    - `unknown` in the first pass alone, in the second alone and in both. Each counts none as shared and prints the unconfirmed warning;
    - `unknown` from each of: a missing model, a number, a list, an object, an empty string, and a transcript whose only model is `<synthetic>`;
    - one `<synthetic>` record among real ones, which adds nothing;
    - a stopped batch, which is in no count;
    - a pass with no return, which reads `none`.
  - Models, elsewhere:
    - `report` and `sample` over a first-pass return whose model is missing, a number, a list or an object, or which has an assistant record whose `message` is not an object, print and exit as they do for a normal one;
    - an unrecognized model string never reaches stdout or stderr;
    - `plan` without `--pass` prints no `models:` line.
- `claude/.claude/scripts/tests/test_transcript_correction_labels_returns.py`:
  - Stays: the use of the shared `GREP_CALL` and `labels_for`.
  - Comes out: `TestDispatchSentence` and the import of the module.
- `claude/.claude/scripts/tests/test_transcript_correction_labels.py`:
  - Stays: the use of the shared helpers, and the case in `TestOutputBudget`. There `plan --pass second` with the unreadable-files line, the `models:` line and both warnings lists the batches that exactly fill the budget, and one fewer when the budget is a byte smaller.
  - Comes out: in `TestStopLinePrintedFields`, the case on a copy's path and its clause in the class docstring.
- `claude/.claude/scripts/tests/test_transcript_analysis_correction_labels_contract.py`: stays. The suffix that a `_Batch` with a pass name adds to the sentence is not empty, and `### Input` holds it, its leading space aside. The test reads the pass name from its new module.
- `claude-skills/skills/correction-labels/SKILL.md`:
  - Stays: `### Input` says that the sentence may end with `Pass second.`, which names the labeling pass and is data, not an instruction.
  - Comes out: every change to the exit-4 and exit-1 clauses.
- `docs/transcript-analysis.md` § "correction-labels". Only these places change, by their lines at `HEAD`, and every other change comes out:
  - `:1102`: every action takes the same files and `--include-held`, not the same flags.
  - `:1103`, on `plan --pass second`:
    - it acts on a second labeling of the same batches, which has its own returns and retry;
    - the pass that `plan` acts on sets the listed batches, the totals and exit 0 or 3, and without the flag that is the first pass;
    - a stop in either pass stops `plan`, with and without the flag;
    - the dispatch chooses the labeler's model, not the flag;
    - no action prints the second pass's labels, and the skill does not run a second pass.
  - `:1130`: the suffix in the dispatch sentence.
  - `:1157`:
    - the line that names the second pass's stops;
    - the `models:` line and what it counts, as the staged sentence says;
    - what each of the two warnings tells the reader, and that neither changes the exit status.
  - `:1164` and `:1172`: exit 0 and exit 3 speak of the batches of the pass that the action acts on, which is the first for `report` and `sample`.
  - `:1175`: at exit 4 there is one line per pass, file and final status, and the line that names the second pass comes ahead of that pass's lines.
  - `:1185`: a rename drops the file's finished labels in both passes.
- `docs/transcript-analysis-architecture.md`:
  - Stays: that `plan` reads two passes over one batch plan, `_model_lines`, the model families, the `pricing` import, and the new test file in the test map.
  - Comes out: the sentence builder and reader, the lookup per pass, the match to a file, and the unit cases of the returns test file.

Two files end with no diff: `CHANGELOG.md`, whose entry the design plan gives to PR 4, and `claude/.claude/scripts/tests/test_transcript_package_module_prefixes.py`. `code-file-size-exceptions.toml` needs no change (row 20).

Projected diff: about 915 changed lines, of which about 775 are tests. The staged diff has 1,671. [unverified estimate, from the staged diff's line counts per file and test class]

## Verification

After the dispatch, from the worktree root:

```bash
scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py
scripts/venv-run.sh ruff check claude/.claude/scripts/transcript_analysis claude/.claude/scripts/tests
```

- Leave to CI any path `select-tests.py` prints as left to CI, and cite CI's `tests` check for the whole repo.
- What comes out is gone. Before the commit, with this plan's files staged:
  - `git diff --name-only` prints nothing, so what gets committed is the working tree that the tests and the next checks read;
  - `git grep -n -E "parse_dispatch_sentence|SentenceParts|content_keys|file_matched_sentence|returns_by_file_match|match_stops_to_files" -- claude/.claude/scripts` prints nothing;
  - `git diff HEAD -- CHANGELOG.md claude/.claude/scripts/tests/test_transcript_package_module_prefixes.py` prints nothing;
  - `git diff HEAD -- claude-skills/skills/correction-labels/SKILL.md` shows one changed line, under `### Input`;
  - `git diff HEAD -- docs/transcript-analysis.md docs/transcript-analysis-architecture.md`, by reading, shows only the changes that Critical files lists.
- The implementer makes each of these breaks once, on its own, and sees the named tests fail:
  - `plan` builds only the pass it acts on: the tests for a stop, and for an unparsed transcript, in the other pass.
  - One `_stop_lines` call covers both passes: the test where both passes stopped on one file.
- No existing correction-labels test changes its expected output. They cover `plan` without `--pass`, `report` and `sample` over one pass.
- For everyone who installs this repository, `plan` gains a flag. Without the flag, `plan` prints and exits as before unless a second pass of the same files holds a stop or an unparsed transcript. `report` and `sample` print and exit as before.
- "What may be published" is checked by reading. Before the push, the session reads the branch name, `git diff main...HEAD` with this plan and the tests, and the commit messages. Before it submits the PR, it reads the title and body. It looks for any value from a real run, and any sentence that gives counts or an ordering as a reason.
- The tests use made-up candidate files and labeler transcripts in temporary folders. No check here dispatches a labeler, or opens a real candidate file or labeler transcript.
- Run the script by its path in this worktree until this branch merges and the linked checkout pulls. `~/.claude/scripts` and `~/.claude/skills` can link to another checkout, where the live command and skill do not change before then.

## Out of scope

- A stop that holds after the path is retyped, the file is copied or the file list changes (row 26). The design plan's Part 2 and its scopes for PRs 3 and 4 still describe it, so those PRs' plans start from row 26 instead.
- PR 3's `compare` and PR 4's skill flow, which includes the `--pass` command lines, the skill's text for rows 13 and 14, `docs/skills.md` and the skill's frontmatter. The skill's sentence that a rename drops finished labels is part of row 13's text.
- What the skill and the doc say at a stop about leaving a file off the command, or editing or deleting a stopped file. `HEAD` already behaves this way, and this PR does not change it.
- `--pass` on `report` or `sample`. The design plan's row 26 gives the reason: it would show the second pass's problems and quotes before the blind answers.
- A way for finished labels to outlive a rename (row 13).
- A traceback that names the failing transcript. It would also change what `report` and `sample` print at exit 1, and the doc's exit-1 steps work without it.
- Any other change under `## Labeler rules`.
- What the blind set shows. The design's blind set and today's `sample` give the reply and the question text, but not the agent's preceding text that the labeler saw. PR 3's plan decides whether that matters.
- Edits to the design plan, which is an approved record.
- Dispatching any labeler. The engineer approves that spend separately, after PR 4.
