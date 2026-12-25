# Plan: a second labeler pass and a blind review set for `correction-labels`

## Context

Goal: let an engineer review a finished `correction-labels` run without reading every lead page by page, by adding per-problem counts, an optional second labeler pass on another Claude model, and a `compare` action that shows a small blind set drawn from where the two passes agree and disagree.

Ask: "Isn't there a more sensible way to do this? Like have multiple classifiers from different model families and then show me the ones where they disagree?"

Today `report` prints leads in pages and `sample` asks the engineer to type one act per sampled unit. Both scale with the size of the run, so on a large candidate file a human cannot do either. A second labeler pass gives a cheap way to sort labels by confidence, and a fixed-size yes/no review gives the engineer a bounded task. The three parts land in this order, because the first may remove the need for the rest:

1. `report` prints a count per problem name, which it does not do today. If one loose problem holds most leads, the fix is the labeler rule, not another pass.
2. A `--pass second` flag and a model check, so a second labeler pass can run beside the first (Approach, "Part 2").
3. A `compare --pass NAME` action that shows a small blind yes/no set drawn from where the two passes agree and disagree (Approach, "Part 3").

Constraints carried from the skill and from the repo's rules:

- The session never opens the candidate file or any labeler transcript. Only the script reads returns.
- A stop (`barred_call` or `read_failed`) in any pass keeps every action that dispatches or compares at exit 4 until the candidate file's path or bytes change. No pass name and no other spelling of its path clears a stop. Row 34 lists the limits that remain. Whether a second-pass stop may cost a relabel of the first pass is PR 2's plan to put to the engineer.
- The skill's `## Labeler rules` section stays as it is, except that the optional suffix is named as data, so a comparison never mixes a rule change with a model change.
- What may be published from a real run is stated once, in Approach under "What may be published".
- No Opus labeler pass is dispatched while planning or implementing. The engineer approves that spend separately.

## Approach

The pass becomes part of the dispatch sentence, which is already the key that ties a return to its batch, so each pass gets its own returns and its own retry from the code that exists today. A stop is the exception: it holds for the candidate file, whatever sentence it came in under, so a stop in either pass stops both. A new `compare` action, in its own module, joins the two passes, prints the group counts and a blind set, and prints labels only once the engineer's answers are on its command line.

The design is cut into four PRs, and this plan's diff is PR 1 alone, the problem counts. The rest of this section is the design of record for PRs 2 to 4. Each of those gets its own plan, which cites this one. Rows 32 and 33 say what PR 2's plan waits for.

**Part 1: problem counts.** `report` gains one `problems:` line after the `leads:` line, with a count for each name in `PROBLEMS`, in the form of the `acts:` line. It counts leads, so it answers which problem holds most leads. A lead naming two problems counts under both, so the counts can add up to more than the lead total. A problem whose quote was not found makes no lead and is in no count. `report --page 0`, which is refused today, prints the counts and no lead, so a look at the counts brings no raw reply into the session (row 36).

**Part 2: `--pass`.**
- It takes one name, `second`, through argparse `choices`, so any other value exits 2 before a file is read (row 35). `plan` and `compare` accept it. `plan` without it acts on the first pass. `report` and `sample` do not take it, and read the first pass alone (row 26).
- The second pass's sentence is today's sentence followed by ` Pass second.`.
- `plan`, with or without `--pass`, and `compare` read both passes' returns in one scan. `plan` without `--pass` prints what it prints today unless the scan finds a stop that today's match misses.
- A stop holds for the candidate file, not for one pass or one sentence (rows 34 and 40):
  - A labeler transcript counts toward a file's stops when its prompt holds one dispatch sentence, that sentence carries the file's content key, and the sentence's path still names a file. The pass, the line range and the spelling of the path play no part. Labels still come only through a batch's exact sentence.
  - After a `barred_call` or `read_failed` found that way, `plan` exits 4 and lists nothing, with or without `--pass`. `compare` exits 4 and shows no unit, group count or label.
  - A transcript found that way that fails to parse raises exit 1 in both actions, with or without `--pass`.
  - Stop lines are made for each pass on its own. The first pass's print as they do today. The second pass's follow under a line that names the pass, which prints only when there are any. A stop whose sentence is no batch of the run joins its pass's lines, and counts as one batch there.
  - The totals line counts the batches of the pass that `plan` acts on. Under a stop outside those batches it reads `barred_call 0` and `read_failed 0` beside exit 4, and the stop lines give the cause.
- What ends a final status:
  - `barred_call`, `read_failed` and exit 1 clear when the engineer renames the candidate file, as today. The script sees that the old path names no file any more. It cannot see who renamed the file or whether the cause is gone, so that part stays an instruction in the skill. Row 34 lists what else ends a stop or hides one.
  - A spent retry is not a stop. It leaves its batch `incomplete` in its own pass, at exit 3. The rename gives that pass another try at the batch, and so does any other change to the batch's sentence. The other pass still labels the batch, with its own retry.
- PR 2's plan puts two questions to the engineer. PR 1 depends on neither.
  - The rename also orphans the first pass's returns, so a comparison after a second-pass stop needs both passes again. Does the engineer accept that cost? The alternative is another control that the script observes, such as matching finished labels by content key and lines, so that labels outlive a rename and stops do not.
  - After a stop in the second pass alone, may the skill still run Step 3's `report` and Step 4's `sample` over the first pass? The script reads the first pass there until the rename. The skill does not get that far, because Step 1 goes to Step 3 only at exit 0 or 3. The recommendation is yes, once the session has given the exit-4 guidance, since neither action dispatches or compares. The session can tell the case from the output: the line that names the second pass comes straight after the notice only when the first pass has no stop line. Exit 1 names no pass, so it stays a full stop.
- `plan --pass second` lists and counts its own pass's batches, and exits by them when neither pass holds a stop. It also prints a `models:` line that gives each pass's model families with a batch count for each. The line stands after any stop and unreadable-file lines and before the totals line.
- The model comes from `message.model` in the transcript that supplied a batch's labels, printed as a family name. A return with no readable model counts as `unknown`. A pass with no return reads `none`.
- When a batch has the same family in both passes, a `WARNING` line gives the number of such batches, and says that they show how repeatable one model is, not how two models differ. That covers a second pass with only a few batches on the first pass's family (row 43). When either pass has an `unknown`, a `WARNING` line says the difference is unconfirmed. Neither changes the exit status.

**Part 3: `compare --pass second`.** `--pass` is required, and names the pass to compare with the first.
- It prints, in order:
  1. any stop lines, in Part 2's form;
  2. one batches line per pass, the `models:` line and any warning;
  3. how many units it compared and how many it left out, by reason;
  4. the four group counts and the act agreement over the compared units;
  5. `blind set: showing S of D drawn units`, then the numbered units, each with its file, line, reply and any question text.
- A pass flags a unit when its label makes a lead, by `report`'s own test. The four groups split the compared units.
- A unit is left out under the first reason that applies:
  1. either pass left it unlabelled;
  2. either pass gave `cannot_judge`;
  3. either pass named a problem whose quote was not found.
- The set takes up to 8 units per group and does not fill a short group from another.
- `--answers 'y,n,?,...'` takes one answer per unit shown. A list of another length, or with another value, exits 2 and prints no label.
- With answers, the numbered units give way to three things: the y, n and ? tally per group, the digest, and a page of disputed units.
  - The digest covers units both passes flag. For each problem name both passes gave a unit, it prints the count and at most three quotes. Units flagged by both with no name in common get their own count.
  - The disputed units are every compared unit that one pass flags and the other does not. The ones from the blind set come first, with their number and answer. Each line gives both passes' act, problems and quote.
  - `--page K` turns the disputed pages, and exits 2 without `--answers`.
- Exit codes keep their meaning over the batches of both passes. Exit 3 also covers no unit to show, as in `sample`. At exit 4 only items 1 and 2 print, with or without `--answers`.

**Alternatives set aside.**
- Telling the passes apart by the model in the transcript, with a `--model` flag. The harness picks the model, so a second-pass labeler that resolved to the first pass's model would count as the first pass's retry, and `_outcome_of` would let it replace the first labels (row 2).
- A copy or rename of the candidate file per pass. A copy leaves a second raw-text file. A rename orphans the first pass's returns, and it is the act that clears a stop, so it cannot also be how a pass starts.
- A link to the same file under a second name, one name per pass. It keeps one copy of the text and the first pass's returns. But `plan` given one name cannot compare the two passes' models after the first dispatch, and every action refuses both names on one command (row 45). It also leaves the engineer a second name to make and delete.
- A pass name the user picks. It needs a grammar check, which one fixed name does not. Its uses were leaving a stopped pass behind, which row 34 bars, and a third pass, which this design leaves out. It would also let a pass start over when its first dispatch ran on the wrong model. Without it that one batch keeps its labels, and the shared-family warning counts it.
- Refusing a typed path that is not in its normalized or resolved form, and leaving a stop tied to the sentence. It is a smaller change than row 40's match, but it leaves a stop that a changed file list hides (row 41). It would also be the second check on a typed string that clears a stop, after the fixed pass name, with a third still to add.
- Keeping `compare` in `correction_labels.py`. That file would reach the 1,000-line limit, and a `compare` module that it imported would have to import it back (row 9).
- Splitting the batch plan and scan out of `correction_labels.py` first. It moves several hundred lines and their tests to gain a layering that row 9 gets from two lines in `cli.py`.
- Refusing when the passes share a family. The labels are already paid for by then, and the comparison still shows repeatability. The saving comes from the check after the first dispatch.

**Root:** A finished `correction-labels` run gives the engineer no bounded way to judge its labels. Reviewing leads and typing acts both grow with the run, and nothing shows which labels two separate readings agree on.

**Givens:**
- A labeler dispatch can request only a model the harness offers, and those are all Claude models. The harness vendor sets this.
- The model a dispatch requests is not guaranteed (`docs/auto-mode.md` § "Subagent delegation under auto mode"). The harness vendor sets this too.
- The first pass's returns can already exist, under sentences with no suffix. They record runs that came before this change.
- The Bash tool returns only the first 2,000 bytes of an output over 30,000 bytes. The harness owns that limit, and the module's 25,000-byte budget stays below it.

**Ledger:**

1. The second pass gets built, starting with the per-problem counts. [engineer-verified: "Let's go with your recommendations"] The tag covers accepting the dispatching session's recommendation, which that session relayed here. — anchors: root
2. The sentence is the scan key. `_sentence_of_prompt` matches one whole prompt line by equality, and `_outcome_of`, `_is_dispatchable` and `_exit_status` see only the returns filed under a batch's sentence. A suffix therefore separates returns, retries and stops with no change to those three. `_outcome_of` lets the latest return supply the labels, so returns that shared a sentence would overwrite each other. [verified: `correction_labels.py:115-120`, `:437-449`, `:483-487`, `:557-559`; `correction_labels_returns.py:164-167`, `:244-269`] — anchors: root — superseded by row34: that a suffix separates stops
3. Pass names match `[a-z0-9]{1,16}` in full, checked by the argparse `type` that every action shares, so a bad name exits 2 before any file is read. The grammar keeps a space, a line feed and any instruction out of the sentence. [unverified: the session's proposal] — anchors: row2 — superseded by row26: that every action shares the check — superseded by row35: the name grammar and the `type` that checks it
4. A stop or a spent retry in a named pass clears under a new pass name, since that changes every sentence of the pass and none of the first pass's. The skill says so, and says that a new name is no way past a denial. [verified: row 2's code] — anchors: row2 — superseded by row34: the whole claim
5. One scan serves both passes. `_batch_outcomes` takes any batch list and builds one sentence mapping, so `plan --pass` and `compare` hand it both passes' batches at once. A transcript of either pass that fails to parse therefore raises exit 1 in both actions, while the first pass's own `report` never reads a named pass. [verified: `correction_labels.py:452-465`] — anchors: row2 — superseded by row34: that `plan` reads both passes only with `--pass`
6. Labeler transcripts carry `message.model`, and `subagent_mix.py:631-682` already reads it from a dispatch's own transcript, skipping `<synthetic>`. `LabelerReturn` gains the set of families over its assistant records through `render._fam`, with `pricing._SYNTHETIC_MODEL_ID` skipped. `pricing.py` imports only `corpus` from the package, so the import makes no cycle. [verified: those files] — anchors: root
7. No raw model string is printed or put in an error, because one can carry an account-identifying codename (`cost.py:457-460`). `render._fam` maps an unknown model to `other`, so two passes that both read `other` get the shared-family warning. [verified: `render.py:13-21`] — anchors: row6
8. A dispatch's `model` parameter comes before the agent file's `model:` in the requested order, so `model: opus` on an `Explore` dispatch is a valid request. [verified: `docs/auto-mode.md` § "Subagent delegation under auto mode"] That it resolves to Opus in the engineer's session is [unverified], and the check after the lone first dispatch is what tests it. — anchors: row6
9. `compare` lives in `correction_labels_compare.py`, which imports `correction_labels`. `cli.py` attaches it to the nested action object that `_add_correction_labels_subparser` returns, and its own `set_defaults(func=...)` overrides the parent's. The package has no import cycle, and this keeps it so. [verified: an argparse probe of the override; `docs/transcript-analysis-architecture.md:12-13`; `correction_labels.py` is 791 lines against the 1,000-line limit in `docs/design-decisions/code-file-line-limit.md`] — anchors: root
10. The function that attaches it must not be named `_add_..._subparser`, because `test_every_subcommand_binds_its_own_modules_cmd_handler` counts every such name as a top-level subcommand. [verified: `test_transcript_cli.py`, that test] — anchors: row9
11. "Flags a problem" means "makes a lead", so the groups and `report` count one thing and every quote in the digest is the engineer's typed text. A problem whose quote was not found is neither a yes nor a no, so its unit is left out and counted. [unverified: a design choice] — anchors: root
12. The set is drawn by `_draw_key`, lowest first in each group, and shown in the order of a second hash of that key. Showing it in `_draw_key` order would give the groups away: a large group's 8 lowest keys are the smallest of all, so they print first. In a probe with four made-up groups of unequal size, `_draw_key` order printed the largest group's 8 units first, and the second hash mixed them. [verified: the probe] — anchors: root
13. The reply is cut at 350 characters and the question at 120 with `user_input._truncate_prompt_text`, which states the full length. One whole reply can be 24,000 characters, which would end the set after a unit or two. At these limits 32 ASCII units with 100-character paths take about 23,000 bytes, under the 25,000-byte budget. `_count_fitting` still cuts a set that runs past it, and the header then shows S below D. [verified: arithmetic over the line format, `correction_labels.py:54`, `:62`] That 350 characters are enough to answer from is [unverified], and `?` is the answer when they are not. — anchors: row12
14. The disputed pages cover the whole run, not only the blind set, because the `Ask:` quote says "show me the ones where they disagree". They reuse `_lead_pages`, so each page stays bounded, and they wait for the answers so the set stays blind. [verified: `correction_labels.py:629-640`] — anchors: root
15. The answers are quoted on the command line. Unquoted, `y,n,?` fails in zsh with "no matches found". [verified: a zsh probe] — anchors: row12
16. The skill shows no lead until the answers are in, since a lead names its problems. The tool output that `report` returns still holds the first page of leads, so this rests on instruction. [verified: `correction_labels.py:658-673` prints a page with the counts] — anchors: row12 — superseded by row36: that `report` always returns a page of leads with the counts
17. Agreement shows that two models apply the rules alike, not that the rules or labels are right. The engineer's tally is the only check against a person, and it holds per group, never pooled, because the groups are drawn at different rates. The skill and the doc say both. [unverified: the consults' reading and mine] — anchors: root
18. The skill file is 16,784 characters against a 19,000 cap, so Steps 3 and 4 and the exit-code additions fit only if text the output or the doc already carries is cut. [verified: `wc -m`; `limit_for` in `check-skill-length.sh`] — anchors: root
19. The added suffix sentence in `### Input` does not change how a labeler labels. [unverified] It is the only edit under `## Labeler rules`. — anchors: row2
20. The engineer knows the second pass is another Claude model and not another vendor's, and accepts that as what "different model families" asks for. [unverified: the wording of the recommendation behind row 1 was not relayed here] — anchors: row1 — superseded by row23: the unverified tag, since the engineer's answer settles the claim
21. The counts decide whether a run gets a second pass, not whether parts 2 and 3 get built. The three parts ship as three commits in one PR. [unverified: the session's proposal] — anchors: row1 — superseded by row25: three commits in one PR — superseded by row32: that the counts have no bearing on building parts 2 and 3
22. The digest stays in this plan's scope. [engineer-verified: "Digest stays"] — anchors: root
23. A second Claude model (Opus after Sonnet) is what the Ask's "different model families" is taken to mean. [engineer-verified: "Second Claude model is enough"] — anchors: root
24. This plan is cut to a `Projected diff:` below 400 changed lines. [engineer-verified: "Split now"] — anchors: root
25. The design ships as the four PRs under "How it ships", in that order, and each later PR gets its own plan. [unverified: the architect consult's recommendation, which the question behind row 24 showed. The engineer's answer chose the split and did not name the four boundaries] — anchors: row24
26. Only `plan` and `compare` take `--pass`. No step of the skill's flow runs `report` or `sample` with it, and `report --pass second` would print the second pass's problems and quotes before the blind answers. `compare` already prints each pass's batches line, and both passes' labels on the units they dispute. [unverified: a design choice] — anchors: row2
27. The `problems:` line fails an existing test unless its start joins that test's list. `test_invisible_characters_and_newlines_never_reach_the_output` accepts only known line starts in `report`'s output, and imports them from the shared helper module. No other test needs a change: the paging test measures the fixed lines from real output, and `lead_lines` matches ` | problems: `, which the new line does not contain. [verified: `test_transcript_correction_labels_report.py:253-254`, `_correction_labels_helpers.py:41-47`, `:308-309`, `test_transcript_correction_labels_paging.py:94`] — anchors: root
28. A new package module and its `### <module>.py` heading in `docs/transcript-analysis-architecture.md` land in one PR. `test_architecture_doc_documents_every_package_module` fails on a module with no heading and on a heading with no module. [verified: `test_transcript_analysis_architecture_doc.py:35-49`] — anchors: row9
29. A test file belongs in `TEST_FILES` exactly when it imports a `transcript_analysis` module. A listed file with no module attribute read fails one test, and an unlisted file that imports the package fails another. The `report` and returns test files drive only the command line, and neither is listed. [verified: `test_transcript_package_module_prefixes.py:540-550`, `:591-602`, `:121-126`] — anchors: row9
30. The skill's `compare` command lines land after the action exists, because a test runs every command line in the SKILL.md through the real parser. [verified: `test_transcript_analysis_correction_labels_contract.py:137-143`] — anchors: row25
31. The `compare` tests leave out two cases. `_batch_outcomes`, which `compare` calls, makes the refusal for a folder that cannot be listed, and a test already covers that refusal for the other three actions. `compare` has no code that writes a file, so a test that nothing is written would guard no planned code. The read-guard case stays, because a `compare` that loaded files some other way would print raw text on a guarded machine. [verified: `correction_labels.py:452-465`, `test_transcript_correction_labels_returns.py:406-407`] — anchors: row9
32. PR 2's plan is written after the engineer has seen PR 1's `problems:` line on their finished run. [engineer-verified: "Look at the counts first (Recommended)"] — anchors: root
33. If one problem holds most leads, the fix to its labeler rule comes before PR 2, because labels made under the old rule and the fixed one are not comparable. Otherwise PR 2's plan comes next. The counts alone do not drop PRs 2 to 4: that would undo row 1 and the `Ask:` line, so it takes the engineer's own words. [unverified: a design choice, which the answer behind row 32 does not state] — anchors: row32
34. A stop belongs to the candidate files, as the Context's stop constraint requires. `plan` and `compare` build both passes' batches on every run, take exit 4 from the statuses of both, and then list nothing. `_run_plan` already empties its list when its exit status is 4, so only the statuses it computes that from change. A rename changes the path in every sentence of both passes, so no stopped or unparsed transcript matches any more. These limits remain. An edit of the file ends a stop, through the content key. A stop also ends when the harness removes the transcript that holds it. [verified: `correction_labels.py:115-120`, `:295`, `:566-571`; `correction_labels_returns.py:257-268`] A labeler prompt that does not hold exactly one dispatch sentence belongs to no batch, so a stop in its transcript is never seen. A transcript whose `.meta.json` or prompt cannot be read is counted and matches nothing. `CLAUDE_CONFIG_DIR` picks the account whose transcripts are scanned. A command that leaves the stopped file out of its list does not see that file's stop. [verified: `correction_labels_returns.py:164-167`, `:234-241`, `:259-268`; `_config_dir.py:33-41`; `correction_labels.py:459-464`] That `report` and `sample` read the first pass alone is a design choice [unverified]: they dispatch and compare nothing, and an unparsed second-pass transcript would otherwise leave the first pass's labels unreadable. — anchors: row2 — superseded by row40: that a stop is found, and a rename clears it, through a batch's whole sentence — superseded by row44: that only the statuses behind the exit status change
35. `--pass` takes `second` and no other name. With two fixed sentences per batch the scan stays on equality, and every pass the script can plan is one it also reads for stops. [verified: `correction_labels_returns.py:164-167`] That nothing in the design needs another name is [unverified], a design choice whose reasons are under "Alternatives set aside". — anchors: row34 — superseded by row40: that equality is what finds a stop
36. `report --page 0` prints the counts and a `leads 0 of T` header, with no lead. The header form and the empty page exist, so it takes a change to the page check, one conditional and the help text. A separate counts-only flag would also need a refusal beside `--page`. `--page 0` exits 2 today, so the `"0"` case leaves the page-refusal test. The contract test parses the skill's `--page 0` line with no change. [verified: `correction_labels.py:623-626`, `:643-645`, `:670-673`, `:782`; `test_transcript_correction_labels_report.py:197-204`; `test_transcript_analysis_correction_labels_contract.py:137-152`] Nothing stops a session from printing page 1 before the answers, or from passing made-up answers, so the order still rests on instruction. — anchors: root — superseded by row42: the list of what has to change
37. A link to a candidate file under a second name gets its own dispatch sentences and the same content key, since the sentence carries the path as typed and the key hashes the bytes. Returns are filed by sentence, so `plan` over one name never sees a stop under the other. [verified: `correction_labels.py:115-120`, `:274`, `:293-295`, `:464`] Whether the harness's Read follows such a link is [unverified], and the rejection does not rest on it. — anchors: row34 — superseded by row40: that a stop under one name does not hold under the other — superseded by row45: the reason for the rejection
38. The labeler's output depends only on `## Labeler rules`. [unverified] The prompt names the whole file, and the script allows a Read of any range of it, so the labeler can have the other steps in its context too. [verified: SKILL.md Step 2's prompt template; `correction_labels_returns.py:121-133`] PRs 1 and 4 edit those steps, and PR 4 rewrites two of them. The assumption therefore bears on a run whose two passes read different versions of the file, such as the engineer's finished run. — anchors: row19
39. `report --page 0` stays in this plan's scope. [engineer-verified: "Page 0 stays"] — anchors: root
40. PR 2 matches a stop by file, not by a batch's sentence. Three things typed on the command change that sentence while the file stays as it is: a pass name, another spelling of the path, and the file list. A path with `//`, `/./` or `/sub/../` passes `_refuse_unusable_paths` and keeps the content key. Dropping a file that shares lines with a later one moves the later file's batches. [verified: `correction_labels.py:115-120`, `:183-198`, `:274`, `:293-295`, `:369-393`; a probe of `_plan_batches` over two made-up files, where the second file's sentence went from lines 4-6 to lines 2-6 when the first left the command] A match on the content key and a path that still names a file covers all three. It also covers a link, a hard link and a copy under another name while the old name is there. Only a new path or new bytes on the file itself then ends a stop, apart from row 34's limits. A rename that changes only letter case does not clear one where the file system ignores case, which errs toward the stop. [unverified: the design, which PR 2's tests check] — anchors: row34
41. A check on the spelling of the path is lighter than row 40 and does not meet the Context's stop constraint. `os.path.normpath` keeps a leading `//`. It also passes a path through a linked folder, such as `/tmp` on macOS, and one in another letter case that opens the same folder. A comparison with the resolved path catches the linked folder, but it would make `plan` refuse a finished run whose path was typed through one. Neither sees a changed file list. [verified: a path probe on macOS; row 40's probe] — anchors: row40
42. Page 0 needs a change at three places in `_run_report`: the check, its message, and the line that picks the page. No entry of `pages` is page 0 when there are leads. `pages[args.page - 1]` reads the last page for 0, so a change to the check alone prints the last leads under `--page 0`. A file with no lead hides that, because its one page is empty. [verified: `correction_labels.py:629-640`, `:644-645`, `:672`] — anchors: row36
43. The family read must not raise, and the shared-family warning goes batch by batch. `render._fam` calls `model.lower()`, so a model that is not a string would raise. `_scan_labeler_transcript` serves `report` and `sample` too, so that raise would leave a finished run unreadable. [verified: `render.py:13-14`; `correction_labels_returns.py:170-210`, `:267`] Both passes cut the same batches, so one batch's two families can be compared. [verified: `correction_labels.py:369-393`] A warning only when each pass names one family in all would miss a second pass that is part one model and part another, and its same-model batches would count as agreement between models. That a warning is worth more there than the `models:` line alone is [unverified], a design choice. — anchors: row6
44. The stop test, the exit status and the totals need separate values once `plan` reads two passes. Today one status list feeds all three. `_stop_lines` groups by file and status and names the earliest transcript, so one call over both passes would merge two stops into one line and drop a transcript path that the engineer needs. [verified: `correction_labels.py:522-542`, `:564-571`, `:584-594`] — anchors: row34
45. A link per pass is set aside because no command could read both passes, not because of stops. `_refuse_unusable_paths` refuses a link given with its target, since both resolve to one path. [verified: `correction_labels.py:190-195`] — anchors: row37

**How it ships.** Paths under `scripts/` mean `claude/.claude/scripts/`. PR 1 goes first because its counts can redirect the rest. PR 3 needs PR 2's passes, and PR 4 needs PR 3's action. The scopes for PRs 2 to 4 are where their own plans start, and are not part of this plan's Critical files.

**Between PR 1 and PR 2.** The engineer's look at the counts comes here (rows 32 and 33).
- It takes one `report --page 0` run over labels that already exist. That prints no lead and dispatches no labeler.
- A unit the engineer has seen in a lead page of that run, before this look or after it, is not blind in a later set. PR 3's plan states that limit.
- It is not a check of PR 1, so PR 1 does not wait for it.

**What may be published.** The candidate files come from several machines, so every figure the actions print falls under `docs/private-project-redaction.md` § "A wider corpus goes to the owner, never into a public artifact".
- The bar covers any text that ships in this repository or shows on its hosting page:
  - what that section lists: a commit message, a PR body, an issue, a decision record, a case study and an illustrative example;
  - a branch name, and a PR's title and comments;
  - this plan and every later one, a doc, a skill and a CHANGELOG entry;
  - a docstring, a help string, a code comment, a test name and a test fixture.
- Nothing computed from a real run goes into such text: no total, rate, share, count or bounded range, and no statement of which problem leads.
- Such text may record that the read happened, which change was adopted or declined, and whether the reading pointed for or against it. It may name the labeler rule that a change touches. No sentence gives counts or an ordering as the reason, so a fix under row 33 argues from the rule's own text.

**PR 1: problem counts.** Part 1, its tests, its doc lines, its lines in the skill and a CHANGELOG entry. `## Critical files` lists it.

**PR 2: `--pass` and the model check.**
- `scripts/transcript_analysis/correction_labels.py`:
  - `_Batch` gains a last field `pass_name`, `None` by default, so the contract test's positional call still works.
  - `_classify_batches` generalizes to a list of passes over one file load, one `_plan_batches` call and one scan. `plan` always hands it both passes, and `report` and `sample` the first.
  - `_run_plan` keeps separate values for the stop test, which reads both passes, and for the exit status and totals, which read the pass it acts on. It calls `_stop_lines` once per pass (row 44).
  - `_BatchOutcome` carries the families of the return that supplied its labels.
  - One function registers `--pass` with dest `pass_name` and `second` as its one choice: optional for `plan` here, and required for `compare` in PR 3. It is not part of `_add_file_arguments`, which `report` and `sample` share.
  - The module docstring covers passes.
- `scripts/transcript_analysis/correction_labels_returns.py`:
  - The scan takes the content keys of the run's files as well, from `plan` and `compare` only, and returns the stops it matches by file (row 40). One place both builds a dispatch sentence and reads its parts back.
  - `LabelerReturn` gains the family set, read in the assistant branch of `_scan_labeler_transcript`. Reading `message.model` never raises on a record that `json.loads` accepted (row 43).
- `scripts/tests/_correction_labels_helpers.py`: an optional pass name on `dispatch_sentence` and `label_batch`, spelled out as the rest of the sentence is, and a model argument on `write_labeler_transcript`.
- `scripts/tests/test_transcript_correction_labels_passes.py` (new):
  - a return with a suffix does not answer a batch without one, nor the reverse;
  - each pass has its own retry, and `plan --pass second` lists a batch whose first-pass retry is spent;
  - with the first pass `incomplete` after a spent retry and the second pass complete, and with the two swapped, each `plan` form exits by its own pass;
  - allowed: with no stop in either pass, `plan --pass second` lists every batch the second pass has not labelled;
  - denied: a first-pass `barred_call` or `read_failed` makes `plan --pass second` exit 4 and list nothing;
  - denied: a second-pass `barred_call` or `read_failed` makes `plan` exit 4 and list nothing, with and without `--pass second`, and prints its stop line both times. The naming line comes straight after the notice, and the totals line counts the acted pass's own batches with `listed 0 of 0`;
  - both passes stopped on one file with one status print one stop line each, each with its own transcript, and the naming line between them;
  - a stop in the first pass alone prints the lines it prints today and no naming line;
  - denied: an unparsed transcript of either pass raises in `plan`, with and without `--pass second`;
  - denied: a first-pass `barred_call`, a second-pass `read_failed` and an unparsed transcript each still hold when the command names the same file with `//`, `/./` or `/sub/../`, through a linked folder, or as a copy while the first file stays. They also hold when a file that shares lines joins or leaves the command;
  - allowed: a renamed file lists every batch in both passes again, after a stop in either pass and after an unparsed transcript;
  - a second-pass stop, and an unparsed second-pass transcript, leave the output and exit status of `report` and `sample` unchanged, byte for byte;
  - `--pass` with `third`, an empty string, `Second`, or `second` and a trailing line feed exits 2 with empty stdout, even when the file named does not exist, and stderr names the option and not the file;
  - `report --pass second` and `sample --pass second` exit 2 with empty stdout;
  - the `models:` line for two families, one shared family, a second pass with one batch on the first pass's family and the rest on another, a missing or non-string model, a `<synthetic>` record and no return, with the warning each one gives;
  - `report` and `sample` over a first-pass return whose model is missing, a number, a list or an object print and exit as they do for a normal one;
  - an unrecognized model string never reaches stdout or stderr;
  - `plan` without `--pass` prints no `models:` line.
- This test file drives only the command line, so it stays out of `TEST_FILES` in `test_transcript_package_module_prefixes.py` (row 29).
- `claude-skills/skills/correction-labels/SKILL.md`:
  - `### Input` names the optional ` Pass second.` suffix as data and not an instruction. Nothing else under `## Labeler rules` changes, in this PR or a later one.
  - The exit-4 clause that a final status clears "only under a new file name" says what the script observes instead: the old path names no file any more, or the file's bytes changed. The rename stays the one act the skill asks for.
- `scripts/tests/test_transcript_analysis_correction_labels_contract.py`: the suffix form in `### Input`, taken from a `_Batch` with a pass name.
- `docs/transcript-analysis.md` § "correction-labels":
  - the flag, the suffix, the `models:` line and its warnings;
  - how a stop or an unparsed transcript is matched to a file, and that one in either pass stops `plan` under both;
  - the "clears only under a new file name" bullet and the exit-1 step on the rename say what the script observes, with row 34's limits. The bullet treats a spent retry apart from the stops;
  - the line that says every action takes the same flags, and the bullet on what outlives the candidate files, which counts a labeler transcript per batch and pass.
- `docs/transcript-analysis-architecture.md`: the model families in `correction_labels_returns.py`, and the new test file in the test map.

**PR 3: `compare`, its tests and its docs.** About 750 changed lines [unverified estimate], so its plan puts the size question to the engineer again.
- `scripts/transcript_analysis/correction_labels_compare.py` (new): the grouping, the draw, the answer check, the tally, the digest, the disputed pages, the handler and the function that attaches the action. Reuse from `correction_labels`: `_draw_key`, `_quote_is_typed`, `_labelled_units`, `_quoted`, `_count_fitting`, `_lead_pages`, `_stop_lines`, `_unreadable_file_lines`, `_batches_text`, `_exit_status` and `_refuse`. Reuse `user_input._truncate_prompt_text`.
- `scripts/transcript_analysis/correction_labels.py`: `_add_correction_labels_subparser` returns the nested action object, the bare-subcommand refusal names `compare` too, and `_page_header` takes the noun it prints.
- `scripts/transcript_analysis/cli.py`: the import and the call that attaches `compare`.
- `scripts/tests/test_transcript_correction_labels_compare.py` (new):
  - the four groups and the three left-out reasons, with a unit that meets two reasons;
  - at most 8 per group, and a short group not filled from another;
  - over in-memory units with a fixed content key, one large group and three small ones do not print in `_draw_key` order;
  - before the answers, no unit line carries an act, a problem, a labeler quote, a group or a model;
  - a long reply and a long question print cut, with their full length;
  - `compare` with no `--pass` exits 2 with empty stdout;
  - answers of the wrong length or value exit 2 with empty stdout, and so does `--page` without `--answers`, below 1 or past the last page;
  - the tally follows the printed order, and reversed answers give another tally;
  - the digest's counts, its three-quote cap and the count with no name in common;
  - disputed pages reach every disputed unit under a small budget;
  - exits 0 and 3, and an unfinished second pass still prints the groups from its finished batches;
  - a stop in either pass exits 4 and prints no unit, group count or label, with and without `--answers`, and an unparsed transcript of either pass raises;
  - the armed read guard refuses, and the unreadable-file line prints (row 31).
- The shared `ACTIONS` tuple in `scripts/tests/_correction_labels_helpers.py` stays as it is, because its tests label one pass and expect exit 0.
- `scripts/tests/test_transcript_package_module_prefixes.py`: the new module in `PRODUCTION_MODULES`, and its test file in `TEST_FILES`, since its in-memory tests import the module (row 29).
- `docs/transcript-analysis-architecture.md`: the new module's section (row 28), how `cli.py` attaches it, and the new test file in the test map.
- `docs/transcript-analysis.md` § "correction-labels": the `compare` action, its output and exit codes, and row 17's two limits. The privacy bullet of the `correction-candidates` section, which says "the three `correction-labels` actions", also changes.
- `scripts/tests/test_transcript_analysis_correction_labels_contract.py`: the per-group, reply, question and digest limits in that doc section.
- `code-file-size-exceptions.toml` needs no row, since no touched code file has one or reaches 1,000 lines.

**PR 4: the skill's flow.** It takes the flags, formats and constants from PR 3's code. The first real second pass comes after it and is the test of rows 8 and 19. The engineer approves that spend. PR 4's plan says what tests row 38. Labeling one made-up candidate file twice on one model, once with the old skill file and once with the new one, would test it without any real text. Otherwise PR 4's plan states row 38 as a limit on a run whose passes read different versions.
- `claude-skills/skills/correction-labels/SKILL.md`, at most 19,000 characters:
  - Step 3 runs `report --page 0`, shows the counts and holds the leads until Step 4 ends.
  - Step 4 offers the second pass when no single problem holds most leads, and otherwise says the labeler rule is the thing to fix. A run without a second pass keeps `sample`. The second pass:
    - needs the engineer's go-ahead in a later message, after the session names the batch count and the model, and says that a second set of labeler transcripts with the raw text will stay on the account like the first;
    - may run in a new session, since the context grows by one return per batch;
    - follows Step 2 with `--pass second` on every plan run and `model: opus` on every dispatch;
    - stops at the first `WARNING` that a plan run prints, which can be the run after the lone first dispatch or a later one, shows it and asks once whether to go on.
  - `compare` runs once `plan --pass second` lists no batch and neither pass holds a stop. The session shows the units with no label or hint, asks "do your words here show a problem with the agent's message?", and takes y, n or ? for each. It dispatches nothing between the two `compare` runs, since a new return can change the set. After the second run it shows the labels, then the leads.
  - Its command lines are ones the contract test can parse: `plan <file>... --pass second`, `compare <file>... --pass second`, the same with `--answers '<answer>,<answer>,...'`, and that with `--page <K>`.
  - Exit 4 and exit 1 say that a stop in either pass stops both, and that neither `--pass`, another spelling of the path nor another file list is a way past it. What ends a stop keeps PR 2's wording. They also say that the rename orphans the returns of both passes, in the terms the engineer's answer to PR 2's plan sets. The credential steps cover the transcripts of both passes.
  - Exit 4 says whether the session may go on to Step 3 and Step 4's `sample` when only the second pass stopped, by the engineer's answer to PR 2's plan. If it may, the text gives the sign to look for, which is the pass-naming line straight after the notice, and "Branch on the code alone" names the exception.
  - Step 5 counts the labelers' transcripts of each pass among what outlives the files.
  - The frontmatter description names the optional second pass, and says "run" where it now says "one pass".
  - Cut first: Step 3's list of output parts, Step 4's restatement of the `sample` header, and the exit-4 line format. Keep the words the stop-line test and `test_transcript_analysis_correction_candidates_routing.py` pin in Steps 0, 1 and 5.
- `scripts/tests/test_transcript_analysis_correction_labels_contract.py`: the `compare` action, `--pass`, `--answers` and `compare --page` among the command lines.
- `docs/skills.md`: the `/correction-labels` entry and its table row.
- `CHANGELOG.md`: one entry under `### Added`, which says the skill and script change on `git pull`.

**What the whole design leaves out.**
- A third pass, or a vote among passes. The first pass is always the one with no suffix.
- A labeler from another vendor. It would send raw message text, which may hold credentials, to a second company, and it needs a tool and credentials this repository does not have.
- Merging the passes into one set of labels. `report` and `sample` always read the first pass, so a second pass never replaces it.
- Tying `--answers` to the set shown with a key. `sample` has the same limit, and the skill dispatches nothing between the two runs. Each disputed line repeats its number, reply and answer, so a changed set shows there. It would not show in the two groups where the passes agree.

## Critical files

One phase and one `code-writer` dispatch, since the six files carry one small change.

- `claude/.claude/scripts/transcript_analysis/correction_labels.py`:
  - the `problems:` line in `_run_report`, inside `fixed_lines` after the `leads:` line. Reuse the `leads` list and `correction_labels_returns.PROBLEMS`, as the `acts:` line uses `ACTS`.
  - `--page 0` in `_run_report`, at three places (row 42):
    - the page check at `:644` refuses only a page below 0;
    - its message at `:645`, which says `--page must be 1 or more`, names 0 as the lowest page;
    - the page pick at `:672` takes an empty range for page 0 by an explicit case. It must not reach `pages[args.page - 1]`, which is the last page of leads for 0. `_page_header` prints an empty range as `leads 0 of T`.
  - the module docstring and the `report` help string name the problem counts, and the `--page` help string names page 0.
- `claude/.claude/scripts/tests/_correction_labels_helpers.py`:
  - a constant for the start of the line, beside `ACTS_PREFIX` and `LEADS_PREFIX`, and that line in the module docstring's list of line starts;
  - the `page_header` docstring, which says a span of `0` means there is no lead, covers page 0 of a file that has leads.
- `claude/.claude/scripts/tests/test_transcript_correction_labels_report.py`:
  - the constant joins `known_starts` in `test_invisible_characters_and_newlines_never_reach_the_output` (row 27);
  - one new test runs `report` over three labelled units: a lead naming `too_much` and `no_rationale`, a lead naming `no_rationale`, and a unit naming `omitted` whose quote was not found. It asserts that the output has this line, spelled out in the test: `problems: unclear 0, too_much 1, omitted 0, no_rationale 2, already_decided 0, wrong 0, options_did_not_fit 0, other 0`. The counts are invented. An order by count or by name would print another line.
  - `test_a_report_without_leads_has_one_empty_page` gains one assertion that the output has the same line with every name at 0, spelled out;
  - one new test runs `--page 0` over a file of 12 leads: it exits 0 and prints page 1's lines up to the page header, then `leads 0 of 12`, and nothing after it. It asserts that `lead_lines` finds no lead. The file needs leads, since a file without any passes even when page 0 reads the last page.
  - `test_a_page_past_the_last_or_below_the_first_exits_2` loses its `"0"` case and gets a name that says below page 0. Its `"-1"` case also asserts the refusal on stderr, spelled out in the test after `REFUSAL_PREFIX`, with `--page` and 0 as the lowest page.
- `docs/transcript-analysis.md` § "correction-labels":
  - the `report` action bullet names the problem counts and page 0.
  - the `report` output bullet, which now says no problem is counted, gives the new line, its place and what it counts, as Part 1 states, and what page 0 prints. It keeps the words "up to 10 leads", which `test_the_docs_state_the_modules_batch_page_sample_and_quote_numbers` pins and which stand nowhere else in the section.
  - the exit-2 bullet says a `--page` below 0.
  - one new sentence says that the command is no publication instrument for the figures it prints, and cites `docs/private-project-redaction.md` § "Publishing a tooling measurement", as the `correction-candidates` privacy bullet does.
- `claude-skills/skills/correction-labels/SKILL.md`:
  - Step 0's sentence on publishing covers every figure the actions print, where it now names two.
  - Step 3's first command line is `report <file>... --page 0`, in place of the one with no `--page`. Its text shows the counts from that run first, and then the leads as the engineer asks. It says that a lead names its unit's problems, so a unit the engineer has seen as a lead is no longer blind in a later check.
  - Step 3's list of output parts names the `problems:` line and says that it counts leads, and that a lead naming two problems counts under both.
- `CHANGELOG.md`: one entry under `### Changed`, which says `report` counts the leads per problem name, that `--page 0` prints the counts alone, and that the change is live on `git pull`.

Projected diff: about 100 changed lines. [unverified estimate]

## Verification

After the dispatch, from the worktree root:

```bash
scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py
scripts/venv-run.sh ruff check claude/.claude/scripts/transcript_analysis claude/.claude/scripts/tests
```

- Leave to CI any path `select-tests.py` prints as left to CI, and cite CI's `tests` check for the whole repo.
- `wc -m claude-skills/skills/correction-labels/SKILL.md` prints at most 19000. The skill-length hook checks the same cap at commit.
- `git diff main -- claude-skills/skills/correction-labels/SKILL.md` shows changes in Step 0's sentence on publishing and in Step 3 only.
- No hook or test sees a figure, so "What may be published" in Approach is checked by reading, not by a command that passes or fails:
  - Before the push, the session reads the branch name, the whole `git diff main...HEAD`, this plan and the tests included, and the commit messages from `git log main..HEAD --format=%B`.
  - Before it submits the PR, the session reads the title and body.
  - It looks for any value from a real run, and any sentence that gives counts or an ordering as a reason. Every example carries placeholders or invented values.
  - A person reads the same texts at the human-only merge gate, which the redaction doc names as the backstop.
- For everyone who installs this repository, the change adds one line to `report`'s output, `--page 0` prints the counts where it exited 2, and the refusal of a lower page names the new floor. No other flag, exit code or line changes.
- The tests run the action through the real parser over made-up candidate files and labeler transcripts in temporary folders. No check here dispatches a labeler or reads a real candidate file.
- `~/.claude/scripts` and `~/.claude/skills` can link to another checkout of this repository. There, the live `correction-labels` command and skill change only after this branch merges and that checkout pulls. Before then, run the script by its path in this worktree.

## Out of scope

- PRs 2 to 4: `--pass` and the model check, `compare` with its blind set and digest, and the skill's new flow. Approach holds their design.
- Any change to `## Labeler rules`, a fix under row 33 included.
- Dispatching any labeler.
- The doc and skill clauses on what clears a stop, two of which say "only under a new file name". PR 1 edits none of them, and PR 2 rewords them with the code that changes the match.
