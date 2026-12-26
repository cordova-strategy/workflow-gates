# Plan: `--pass second` and the model check for `correction-labels`

## Context

Goal: let a second `correction-labels` labeler pass, on another Claude model, run beside the first over the same candidate file, with `--pass second` on `plan` and a report of which model family labelled each pass.

Ask: "Isn't there a more sensible way to do this? Like have multiple classifiers from different model families and then show me the ones where they disagree?" (carried from a handoff, confirmed via label "Yes, still the goal")

Problem: today the script has one pass. A second labeling of the same file is filed under the same dispatch sentence, so its returns overwrite the first pass's labels. Why now: PR 1 has merged, the engineer has read its problem counts on a finished run, and the read pointed to building the second pass. Intended outcome: each pass has its own returns and retry, a stop in either pass stops both, and the engineer can see whether the two passes ran on different model families.

Series: the design of record is `.claude/plans/correction-labels-second-pass.md` (Approach, "Part 2" and "How it ships"), cited below as the design plan. PR 1 (problem counts) is merged. This plan is for PR 2 (`--pass` and the model check). Two PRs follow it: PR 3 (`compare --pass second`, its tests and docs), then PR 4 (the skill's new flow). Each gets its own plan.

## Approach

`correction-labels plan` takes `--pass second`. The pass is part of the dispatch sentence, so the second pass gets its own returns and its own retry from the code that exists today. A stop is matched to the candidate file instead of to a sentence, so a stop in either pass stops `plan` under both. With `--pass second`, `plan` also prints which model family labelled each pass, and warns when the two passes do not differ.

This is the design plan's Part 2. Every code citation below was read again on this branch. The plan adds to that design, or changes it, in these places:
- the order in which the two passes' sentences are looked up (row 23);
- a relative path in a prompt's sentence (row 24);
- the path a stop line prints (row 6);
- where `--pass` is registered (row 2);
- the exit-1 text in the doc and the skill (row 15);
- what the shared-family warning claims (**The model check**);
- a CHANGELOG entry (row 19).

**The pass.**
- `plan` alone takes `--pass`, with `second` as its one choice. Without it, `plan` acts on the first pass.
- The second pass's sentence is the first pass's followed by ` Pass second.`. The scan parses that suffix and the labeler reads it, so its wording is fixed.
- `plan` always builds both passes' batches from one file load, one `_plan_batches` call and one scan. It lists, counts and exits by the pass it acts on, unless either pass holds a stop.
- `report` and `sample` build and read the first pass alone.

**Which transcript counts.** The scan applies the first rule that fits:
1. Exactly one line of the prompt is the sentence of a batch of one pass. The transcript belongs to that batch, for its labels and its stops. The scan looks among the first pass's batches, as today, and among the second pass's only when that finds no match. A prompt that holds one sentence of each pass therefore belongs to the first pass's batch, in `plan`, `report` and `sample` alike (row 23).
2. In `plan` only: exactly one line of the prompt has the form of a dispatch sentence, its content key is that of a file on the command, and its path is absolute and names a file. The file on the command counts even when it has no batch. The transcript counts for stops and never for labels. The pass, the line range and the spelling of the path play no part in the match.
3. Otherwise it counts for nothing.

A transcript under rule 2 is scanned as a batch's is, and the file it may Read is the path in its own sentence (row 5). When it fails to parse, or carries no usable timestamp, `plan` exits 1, as for a batch's.

**A stop.**
- After a `barred_call` or `read_failed` under rule 1 or 2, in either pass, `plan` exits 4 and lists nothing, with or without `--pass`.
- Output order: the notice, the first pass's stop lines, a line that names the second pass, the second pass's stop lines, the unreadable-files line, the `models:` line and its warnings, the totals line. The naming line prints only when the second pass has a stop line. It therefore comes straight after the notice only when the first pass has none, which PR 4's skill text relies on.
- Stop lines are grouped by path and status within a pass, as today. For a stop found under rule 2:
  - its pass is the one that its sentence names;
  - the returns under one sentence that is no batch of the run count as one batch;
  - among those returns, a barred call outranks a Read error.
- The totals line counts the batches of the pass that `plan` acts on. For a stop outside those batches it reads `barred_call 0` and `read_failed 0` beside exit 4, and the stop lines give the cause.
- A stop, and an exit 1, end in either of two ways:
  - The path in the transcript's sentence names no file any more. For a stop, that is the path the stop line prints. When it is a copy or a link that is not on the command, renaming or removing it ends the stop and leaves the file on the command as it is.
  - No file on the command has the sentence's content key any more, because the bytes of the file on the command changed. New bytes at a path that is not on the command end nothing, and leaving the file off the command only hides the stop.
- A rename stays the one act the skill asks for. It is of the file at the path in the transcript's sentence, which can differ from every path on the command.
- A spent retry is not a stop. It leaves its batch `incomplete` in its own pass at exit 3. Any change to the batch's sentence gives that pass another try.

**The model check.** It prints under `--pass second` only, and never changes the exit status.
- Each batch takes the model families of the return that supplied its labels, read from `message.model` on that transcript's assistant records. A return with no readable model counts as `unknown`. A `missing` or stopped batch has no such return and is in no count.
- The `models:` line gives, for each pass, each family with its batch count, in alphabetical order, and `none` for a pass with no counted batch. A batch whose return names two families counts under both.
- A `WARNING` line gives the number of batches that have a family name other than `unknown` in common between the passes. It says that both passes read the same family name on those batches, so they do not show how two families differ. It does not say that one model labelled both, because the check sees only the family, and two unrecognized models both read `other`.
- A second `WARNING` line says that the difference is unconfirmed when either pass has an `unknown`.

**Alternatives set aside.** The design plan weighs the wider ones: telling passes apart by model, a copy or link of the file per pass, a free pass name, and refusing when the passes share a family. The ones this PR's code turns on are in rows 3, 5, 7 and 23.

**Publication.** The design plan's "What may be published" governs every text in this PR. Nothing here states a figure from a real run, or gives counts or an ordering as a reason.

**Root:** A second labeling of one candidate file has no identity of its own. Returns are filed by dispatch sentence, so a second set replaces the first. A stop is tied to that sentence too, so giving the second pass a sentence of its own would leave the first pass's stop behind.

**Givens:**
- The model a dispatch requests is not guaranteed (`docs/auto-mode.md` § "Subagent delegation under auto mode"). The harness vendor sets this.
- The first pass's returns can already exist, under sentences with no suffix. They record runs that came before this change.
- The harness deletes transcripts, labels and stops included, on its own schedule. The harness vendor sets this.

**Ledger:**

1. A suffix on the sentence separates returns and retries with no change to how either works. `_sentence_of_prompt` matches a whole prompt line by equality, and `_outcome_of` and `_is_dispatchable` see only the returns filed under a batch's sentence. [verified: `correction_labels.py:115-120`, `:437-449`, `:459-464`, `:557-559`; `correction_labels_returns.py:164-167`, `:262-268`] — anchors: root
2. `--pass` is an argparse `choices` flag with dest `pass_name`, registered inline on the `plan` parser, as `--page` and `--acts` are on theirs. `third`, an empty string, `Second` and `second` with a trailing line feed each exit 2 while arguments are parsed, before a file is read. `report --pass second` exits 2 as an unrecognized argument in either position. [verified: an argparse probe of a parser with this shape; `correction_labels.py:785-796`] PR 3 moves the registration to a function when `compare` becomes its second user. — anchors: row1
3. A stop is matched by content key and a path that still names a file. A lighter match misses a stop. Equality with both passes' sentences misses one after the path is typed with `//`, `/./` or `/sub/../`, or after the file list changes, since shared lines move a later file's batches. Refusing a path that is not in normalized form misses the changed file list too. The content key alone would keep a stop after the rename that is meant to end it. [verified: `correction_labels.py:115-120`, `:183-198`, `:295`, `:378-392`] — anchors: root
4. One place in `correction_labels_returns.py` builds the sentence and reads it back, because that module cannot import `correction_labels.py`, which imports it. A full match with the path taken greedily reads back a path that holds U+2028, `//` or text that looks like the rest of a sentence, with and without the suffix. It rejects any other trailing text. [verified: a regex probe over made-up paths; `correction_labels.py:31-37`] — anchors: row3
5. A rule 2 transcript is checked against the path in its own sentence. `_is_allowed_call` compares a Read's path with the batch's as literal text, so checking it against the path on the command would make a barred call out of the ordinary Read in a clean return under another spelling. [verified: `correction_labels_returns.py:121-133`] — anchors: row3
6. A stop line prints the path in the stopped transcript's sentence, not the path on the command. A path the command does not name prints through `_display_text`, uncut, because it came from a transcript. For a batch's own stop the two paths are the same, so those lines stay as they are. For a stop found through a copy or a link they differ, and renaming the file on the command would not end the stop. [unverified: a design choice] — anchors: row3
7. `os.path.isfile` decides whether the path still names a file. [verified: the source of `os.path.isfile`, which returns False on `OSError` and `ValueError`] Three cases follow, and the doc states them:
   - A new file put at the old path brings the stop back.
   - A rename that changes only letter case does not end the stop where the file system ignores case.
   - A path the account cannot stat reads as no file.

   Comparing the content at the old path would settle the first case, but it reads a file the command does not name, for a case that already errs toward the stop. That stop still ends by renaming the file at the path its line prints. — anchors: row3 — superseded by row25: that `os.path.isfile` is the check
8. The stop test, the exit status and the totals need separate values. One status list feeds all three today, and one `_stop_lines` call over both passes would merge two stops on one file into one line and drop a transcript path the engineer needs. [verified: `correction_labels.py:522-542`, `:564-571`, `:584-594`] — anchors: root
9. A command that plans no batch can still skip the scan. A line is over-long by its own length, and a duplicate needs an earlier file on the command that holds the same line. So when no line joins a batch, every line is over-long, and no command could have dispatched one. [verified: `correction_labels.py:378-392`, `:457-458`] — anchors: row3
10. `report` and `sample` pass the scan no content keys, so a second-pass stop, an unparsed second-pass transcript and a stop under another spelling leave their output as it is. They dispatch and compare nothing. [unverified: a design choice, from the design plan's rows 26 and 34] — anchors: root
11. The family read never raises and never prints a raw model string. Before it calls `render._fam`, it skips a value that is not a string, an empty string and `pricing._SYNTHETIC_MODEL_ID`. A value that is not a string would raise there, because `render._fam` calls `model.lower()`. `render._fam` maps an unrecognized string to `other`. The scan serves `report` and `sample` too, so a raise would leave a finished run unreadable. `pricing.py` imports only `corpus` from the package, so the import makes no cycle. [verified: `render.py:13-21`; `correction_labels_returns.py:182-201`; `pricing.py:16`, `:286`] — anchors: root
12. The shared-family warning goes batch by batch, since both passes come from one batch plan and pair up in order. A comparison of whole passes would miss a second pass that ran only partly on the first pass's family. Two batches that both read `other` count as shared, because nothing shows that they differ. [verified: `correction_labels.py:369-393`] — anchors: row11
13. After a second-pass stop, the rename may orphan the first pass's returns, so a comparison then needs both passes again. The PR adds no control that lets labels outlive a rename. [unverified: the handoff records "Yes, accept it (Recommended)" as the engineer's selected label for whether that cost is acceptable. The option's description was the agent's wording] — anchors: row3
14. After a stop in the second pass alone, the skill may still run `report` and the blind check over the first pass. PR 4 writes that text, and this PR gives it the sign to look for, which is the naming line straight after the notice. [unverified: the handoff records "Yes (Recommended)" as the engineer's selected label for that question. The option's description was the agent's wording] — anchors: row8
15. Exit 1 stays a full stop, since its traceback names no pass. [unverified: the handoff states it, and the design plan recommends it] The failing transcript can now sit under another spelling of the path, or under a copy's path. The doc's first exit-1 step looks for prompts that name the candidate files, so it must also find those that carry a file's content key. The skill's exit-1 text speaks only of renaming "a candidate file", so it changes too. [verified: `docs/transcript-analysis.md:1165-1170`; `correction-labels/SKILL.md:110`] — anchors: row3
16. The suffix does not change how a labeler labels. [unverified] Its sentence in `### Input` is the only edit under `## Labeler rules`. — anchors: row1
17. The first pass's labels exist only in its labelers' transcripts, so PRs 2 to 4 and the second pass have to finish before the harness deletes them. Otherwise the first pass is labelled again. The documented default is 30 days. [verified: `docs/cost-ledger.md:5-7`] Which value applies to the engineer's account is [unverified]. A deleted return shows as `missing` in `plan`, so the loss is visible and costs a relabel, not a wrong result. — anchors: root
18. The new test file drives only the command line, so it stays out of `TEST_FILES`. A listed file must read a package module by attribute, and only a file that imports the package must be listed. [verified: `test_transcript_package_module_prefixes.py:541-551`, `:592-603`] — anchors: root
19. This PR carries a CHANGELOG entry, which the design plan left to PR 4. `plan` changes for everyone who installs this repository on their next `git pull`, and it can exit 4 on a file where it listed batches before. [unverified: a design choice] — anchors: row3
20. Both capped files keep room. `correction_labels.py` has 796 lines against the 1,000-line limit, and the skill has 17,180 characters against 19,000. [verified: `wc -l`; `wc -m`; `docs/design-decisions/code-file-line-limit.md`; `limit_for` in `check-skill-length.sh`] — anchors: root
21. Matching a stop to the candidate file (rows 3 to 7) stays in this plan's scope. [engineer-verified: "Keep it"] — anchors: root
22. This plan goes ahead at its `Projected diff:` without a split. [engineer-verified: "Proceed anyway"] — anchors: root
23. The scan looks up a first-pass sentence first, and a second-pass one only when that finds no match. One lookup over both passes would find two matches in a prompt that holds a sentence of each. `plan` would then lose a stop that today's `plan` counts, while `report` still counted it. Each lookup is today's `_sentence_of_prompt`. [verified: `correction_labels_returns.py:164-167`, `:262-268`; `correction_labels.py:459-464`] — anchors: row1
24. A sentence with a relative path matches no file. The command refuses a relative path, so it never builds such a sentence, and testing one would make the exit status depend on the folder `plan` runs in. [verified: `correction_labels.py:185-186`] — anchors: row7
25. `Path(path).is_file()` decides whether the path still names a file, as it does for the paths on the command. It accepts a trailing `/` or `/.`, which `os.path.isfile` rejects. With `os.path.isfile`, a stop under such a spelling would go once the path is retyped without it. It too returns False on `OSError` and `ValueError`, so row 7's three cases stand. [verified: `correction_labels.py:187`; a probe of both checks over one file on Python 3.14.10; the source of `Path.is_file`] — anchors: row3

## Critical files

One phase and one `code-writer` dispatch. The two modules, their tests and the docs all turn on the same two match rules, which a split would have to restate in each prompt.

- `claude/.claude/scripts/transcript_analysis/correction_labels_returns.py`:
  - one function that builds a dispatch sentence from its parts and an optional pass name, and beside it the function that reads the parts back (row 4). The constant for the pass name `second` lives here. The builder takes any value for the line range and units, since the contract test passes placeholders.
  - `find_labeler_returns`:
    - takes one sentence mapping per pass, in pass order, and files a transcript under the first mapping that its prompt matches (row 23);
    - takes the content keys of the run's files as an optional keyword, empty by default;
    - tests a parsed path with the check that `_refuse_unusable_paths` uses (row 25).
  - `LabelerScan` gains the returns that rule 2 matched, filed by their parsed sentence.
  - `_sentence_of_prompt` stays as it is. Rule 1 calls it once per mapping.
  - `_scan_labeler_transcript` collects the model families in its assistant branch, and `LabelerReturn` carries them (row 11). Reuse `render._fam` and `pricing._SYNTHETIC_MODEL_ID`.
  - the module docstring's failure policy covers a transcript matched to a file.
- `claude/.claude/scripts/transcript_analysis/correction_labels.py`:
  - `_Batch` gains a last field `pass_name`, `None` by default, and `dispatch_sentence` calls the builder.
  - `_classify_batches` takes the passes to build. For `plan` it gives the scan the content key of every loaded file, not of the batches' files. A file whose every line repeats an earlier file's has no batch (`:378-392`), and a stop on it must still count.
  - `_Classification` holds the outcomes and the stops of each pass.
  - `_plan_batches` keeps planning the first pass. The second pass's batches are copies with the pass name set.
  - the loop at `:440-443` that picks a stop from a batch's returns becomes a function, so the returns under rule 2 use it too.
  - `_stop_lines` takes stops, each with its path, status and return, instead of outcomes. It puts a path the command does not name through `_display_text`, uncut (row 6). `report` and `sample` call it with the first pass's stops.
  - `_BatchOutcome` carries the families of the return that supplied its labels.
  - `_run_plan` keeps separate values for the stop test, the exit status and the totals (row 8). The naming line, the `models:` line and the warnings join `heading_lines`, so the output budget counts them.
  - `--pass` on the `plan` parser. Its help text says what it selects, and that no action prints the second pass's labels.
  - the module docstring covers the passes, and how a stop is matched to a file.
- `claude/.claude/scripts/tests/_correction_labels_helpers.py`:
  - an optional pass name on `dispatch_sentence` and `label_batch`, with the suffix spelled out as the rest of the sentence is;
  - `label_batch`'s default agent id also carries the last line and the pass. Without them, a second-pass transcript, or one for a range that starts on the same line, overwrites the first;
  - two model arguments on `write_labeler_transcript`: one for every assistant record, and one for the record that holds the return, which defaults to the first. Either can also leave the field off;
  - a parser of `plan` output that returns the heading lines, the totals line and the batch lines. `parse_plan` calls it and asserts that there is no heading line, so its callers check as much as they do now;
  - the starts of the naming line, the `models:` line and the warnings, spelled out and named in the module docstring's list.
- `claude/.claude/scripts/tests/test_transcript_correction_labels_passes.py` (new), command line only:
  - Passes:
    - a return with the suffix does not answer a batch without it, nor the reverse;
    - `plan --pass second` lists a batch whose first-pass retry is spent, and each `plan` form exits by its own pass when one is `incomplete` after a spent retry and the other is complete, both ways round;
    - allowed: with no stop in either pass, `plan --pass second` lists every batch the second pass has not labelled. One case asserts a whole listed batch line, with the suffixed sentence in `dispatch` spelled out.
  - A prompt that holds one sentence of each pass:
    - denied: a barred call in it makes `plan` exit 4, and an unparsed line in it raises, each with and without `--pass second`;
    - with a clean return, `plan` and `report` both count the batch `complete`, and `plan --pass second` lists it as `missing`.
  - A prompt that holds two sentences, at most one of them a batch's:
    - a batch's sentence beside one that is no batch's: the transcript belongs to the batch, for its labels and for a barred call;
    - two sentences that are no batch's, with a barred call: no stop. Either sentence alone, with the same call, stops.
  - Stops across passes:
    - denied: a `barred_call` and a `read_failed` in either pass each make `plan` exit 4 and list nothing, with and without `--pass second`;
    - after a second-pass stop alone, the naming line comes straight after the notice, and the totals line counts the acted pass's own batches with `listed 0 of 0`;
    - both passes stopped on one file with one status print one stop line each, each with its own transcript, with the naming line between them;
    - with those two stops, an unreadable subagent file, a shared family and an `unknown`, `plan --pass second` prints every line in the order the Approach gives;
    - a first-pass stop alone prints no naming line;
    - denied: an unparsed transcript of either pass raises, with and without `--pass second`.
  - Stops by file, denied:
    - a first-pass `barred_call`, a second-pass `read_failed` and an unparsed transcript each still hold when the command names the file with `//`, `/./` or `/sub/../`, through a linked folder, or as a copy while the first file stays. The stop line names the path in the stopped transcript's sentence;
    - a stop whose sentence gives the path with a trailing `/` holds when the command names the file without it;
    - the three stops also hold when a file that shares lines joins or leaves the command. One case has a path that holds a space and U+2028;
    - a stop on `b` holds for `plan a b` when `a` holds every line of `b`, so that `b` has no batch;
    - a stop found through a copy holds after the copy gets new bytes, while the file on the command keeps the old ones;
    - a new file put at the old path after a rename brings the stop back, and the stop line prints that path. Renaming the new file ends it.
  - Stops by file, how they print:
    - a second-pass stop that only rule 2 finds prints after the naming line, and a first-pass one prints with no naming line;
    - a stop on a batch and a stop on a line range that is no batch, for one path and status, print one line that counts 2 batches;
    - two returns under one sentence that is no batch, both with a barred call, print one line that counts 1 batch;
    - under one such sentence, a barred call in one return and a Read error in another print the `barred_call` line and no `read_failed` line.
  - Stops by file, allowed. Each case first asserts exit 4, or the raise, from the same fixture:
    - after a stop in either pass, and after an unparsed transcript, renaming the file lists every batch in both passes again;
    - new bytes in the stopped file, at the same path, end the stop;
    - removing the copy that the stop line names ends the stop, with the file on the command untouched;
    - a stop on a file that is still on disk and not on the command leaves `plan` over another file listing batches at exit 3.
  - Stops by file, no match:
    - a clean return under another spelling of the path is no stop and gives no label, so its batch lists as `missing` at exit 3. The same fixture with a barred call added makes `plan` exit 4;
    - a barred call under a sentence with a relative path is no stop, even when `plan` runs from the folder where that path names the file. The same call under the absolute path stops.
  - `report` and `sample`: a second-pass stop, an unparsed second-pass transcript and a stop under another spelling each leave their output and exit status unchanged, byte for byte. The same fixture makes `plan` exit 4, or raise.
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
    - `unknown` in the first pass alone, in the second alone and in both. Each counts none as shared and prints the unconfirmed warning;
    - `unknown` from each of: a missing model, a number, a list, an object, an empty string, and a transcript whose only model is `<synthetic>`;
    - one `<synthetic>` record among real ones, which adds nothing;
    - a stopped batch, which is in no count;
    - a pass with no return, which reads `none`.
  - Models, elsewhere:
    - `report` and `sample` over a first-pass return whose model is missing, a number, a list or an object, or which has an assistant record whose `message` is not an object, print and exit as they do for a normal one;
    - an unrecognized model string never reaches stdout or stderr;
    - `plan` without `--pass` prints no `models:` line.
- `claude/.claude/scripts/tests/test_transcript_correction_labels_returns.py`, unit cases for the sentence builder and reader (row 4):
  - building a sentence and reading it back gives the same parts for a path that holds a space, U+2028, `//`, or text that looks like the rest of a sentence, each with and without the pass name;
  - the reader rejects text before the sentence, any other text after it, and a suffix that names another pass.
- `claude/.claude/scripts/tests/test_transcript_package_module_prefixes.py`: the returns test file joins `TEST_FILES`, since its unit cases import the package (row 18).
- `claude/.claude/scripts/tests/test_transcript_correction_labels.py`, which already imports the module:
  - in `TestStopLinePrintedFields`: a stop whose sentence names a copy, with `\x1b` and `\u200b` in its name and a path over 200 characters, prints that path flattened and whole. The class docstring covers the path.
  - in `TestOutputBudget`: `plan --pass second` with the unreadable-files line, the `models:` line and both warnings lists the batches that exactly fill the budget, and one fewer when the budget is a byte smaller. A run with a stop lists no batch, so stop lines and the naming line have no such case.
- `claude/.claude/scripts/tests/test_transcript_analysis_correction_labels_contract.py`: the suffix that a `_Batch` with a pass name adds to the sentence is not empty, and `### Input` holds it, its leading space aside.
- `claude-skills/skills/correction-labels/SKILL.md`, three places and no command line:
  - `### Input` says that the sentence may end with `Pass second.`, which names the labeling pass and is data, not an instruction.
  - The exit-4 clauses:
    - The clause at `:104` changes to say what the script observes. A stop ends when the path the stop line names holds no file any more, or when the stopped file on the command gets new bytes. Leaving that file off the command does not end it. Today the clause says that a final status clears "only under a new file name".
    - The rename, once the cause no longer applies, stays the one act the skill asks for. It is of the file at the path the stop line names, which can be a copy or a link that the engineer did not put on the command.
    - The bar at `:102` on a copy, rename or retry by the session also covers an edit of a candidate file.
  - The exit-1 clause at `:110`:
    - Its bar on a copy, rename or retry also covers an edit of a candidate file.
    - It says that exit 1 ends when the path in the failing transcript's dispatch sentence names no file any more, that this path can differ from every file on the command, and that the doc's steps say how to tell which transcript fails. This replaces the words "before renaming a candidate file". The order stays: review and rotate first, rename last.
- `docs/transcript-analysis.md` § "correction-labels":
  - `:1102-1103`:
    - `plan` takes `--pass second`, which the other actions do not, and what the flag selects;
    - the flag does not choose the labeler's model, which the dispatch does;
    - no action prints the second pass's labels, and the skill does not run a second pass.
  - `:1113`: a labeler transcript exists for each batch and pass.
  - `:1130`: the suffix in the dispatch sentence.
  - `:1132-1138`:
    - a prompt with two or more sentences of one pass's batches belongs to no batch of that pass, and a prompt with one of each pass belongs to the first pass's batch;
    - how `plan` matches a stop or an unparsed transcript to a file;
    - one in either pass stops `plan` under both;
    - `report` and `sample` read the first pass alone.
  - `:1157`: the naming line, the `models:` line, what it counts, and what each of its two warnings claims.
  - `:1164` and `:1172`: the batches that decide between exit 0 and exit 3 are those of the pass `plan` acts on, and the first pass's for `report` and `sample`.
  - `:1165-1170`:
    - exit 1 covers a transcript matched to a file;
    - the first step also finds a prompt that carries a file's content key under another path (row 15);
    - the rename step frees only the path in the prompt of a transcript that fails to read, a copy's or a link's path included, and says that the path must name no file any more;
    - how to tell a transcript that fails: a line of it does not parse as JSON in UTF-8, or no record in it has a usable timestamp (`correction_labels_returns.py:175-176`, `:202-203`);
    - a rename orphans that file's labels, so the other files keep their names. Exit 1 comes back while another transcript still fails.
  - `:1173` and `:1175-1176`:
    - a stop in either pass or outside the listed batches exits 4;
    - stop lines are grouped by pass, path and final status, and a sentence that is no batch of the run counts as one in `batches <n>`;
    - the stop line's path is the one in the stopped transcript's sentence. A path the command does not name prints flattened. When it holds repeated spaces or a control or format character, the path to rename is the one in the transcript's prompt.
  - `:1185` becomes four parts, each with one item per fact:
    - What ends a stop: the two ways the Approach gives, with whose bytes count, and the removal of a copy or link that the stop line names. The engineer does any of these only once the stop's cause no longer applies. A rename, unlike a copy, leaves no second raw-text file.
    - What a spent retry is: not a stop. Any change to its batch's sentence gives another try.
    - Row 7's three cases.
    - What hides a stop, from the design plan's row 34. Row 34 also lists an edit of the file, which is the second way a stop ends.
      - A transcript the harness removed.
      - A prompt that neither match rule fits. A stop under a prompt with two dispatch sentences can show, then hide once the path is retyped or the file list changes.
      - An unreadable transcript.
      - Another account's config directory.
      - A command that leaves the stopped file out. A line that another file shares with it can then go to a labeler again.
- `docs/transcript-analysis-architecture.md`:
  - both modules' sections (`:780-807`): the sentence builder and reader, the lookup per pass, the match by file, the model families and the `pricing` import;
  - the test map (`:1269-1286`): the new test file, and the unit cases in the returns test file.
- `CHANGELOG.md`: one entry under `### Changed`.
  - It leads with the change to stops. `plan` now finds a stop on a file under another spelling of its path or another file list, so an earlier stop can show again. Once its cause no longer applies, renaming the file at the path the stop line prints ends it. A damaged transcript found the same way makes `plan` exit 1.
  - It then names `plan --pass second` and the model check, and says that no action prints the second pass's labels and the skill does not run a second pass.
  - It says that the change is live on `git pull`.

`code-file-size-exceptions.toml` needs no change (row 20).

Projected diff: about 900 changed lines, of which about 610 are tests. [unverified estimate]

## Verification

After the dispatch, from the worktree root:

```bash
scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py
scripts/venv-run.sh ruff check claude/.claude/scripts/transcript_analysis claude/.claude/scripts/tests
```

- Leave to CI any path `select-tests.py` prints as left to CI, and cite CI's `tests` check for the whole repo.
- The implementer makes each of these breaks once, on its own, and sees the named tests fail, so those tests are known to exercise the two match rules:
  - The scan gets no content keys: the tests that assert a stop or a raise under another spelling, a copy or a changed file list.
  - The content keys come from the batches: the test where `a` holds every line of `b`.
  - Rule 2 ignores the content key: the tests for new bytes in the stopped file and for a stopped file that is not on the command.
  - One lookup covers both passes' sentences: the tests for a prompt that holds one sentence of each pass.
- No existing correction-labels test changes its expected output. They cover `plan` without `--pass`, `report` and `sample` over one pass.
- `wc -m claude-skills/skills/correction-labels/SKILL.md` prints at most 19000, and `git diff main -- claude-skills/skills/correction-labels/SKILL.md` shows changes only in `### Input`, the exit-4 clauses at `:102` and `:104`, and the exit-1 clause.
- For everyone who installs this repository, `plan` gains a flag. Without the flag, `plan` prints and exits as before unless it finds a stop or an unparsed transcript that the old match missed: one in the second pass, or one on the same file under another spelling, a copy or another file list. `report` and `sample` print and exit as before.
- "What may be published" is checked by reading. Before the push, the session reads the branch name, `git diff main...HEAD` with this plan and the tests, and the commit messages. Before it submits the PR, it reads the title and body. It looks for any value from a real run, and any sentence that gives counts or an ordering as a reason.
- The tests use made-up candidate files and labeler transcripts in temporary folders. No check here dispatches a labeler, or opens a real candidate file or labeler transcript.
- Run the script by its path in this worktree until this branch merges and the linked checkout pulls. `~/.claude/scripts` and `~/.claude/skills` can link to another checkout, where the live command and skill do not change before then.

## Out of scope

- PR 3's `compare` and PR 4's skill flow, which includes the `--pass` command lines, the text for rows 13 and 14, `docs/skills.md` and the skill's frontmatter.
- `--pass` on `report` or `sample`. The design plan's row 26 gives the reason: it would show the second pass's problems and quotes before the blind answers.
- A way for finished labels to outlive a rename (row 13).
- A traceback that names the failing transcript. It would also change what `report` and `sample` print at exit 1, and the doc's exit-1 steps work without it.
- Any other change under `## Labeler rules`.
- What the blind set shows. The design's blind set and today's `sample` give the reply and the question text, but not the agent's preceding text that the labeler saw. PR 3's plan decides whether that matters.
- Edits to the design plan, which is an approved record.
- Dispatching any labeler. The engineer approves that spend separately, after PR 4.
