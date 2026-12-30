# Run half of the routed-versus-generic reviewer study

## Context

Settle the design of the study in GitHub issue #1712 and the order of its remaining PRs, and build the part of its instrument that a smoke run needs.

Ask: "PR 2 of issue #1712. Start from the section "Where PR 2's plan starts" in .claude/plans/routed-vs-generic-reviewer-bench.md." Issue #1712 is "Compare routed specialist reviewers with generic reviewers on known defects".

Series: this plan is for PR 2 of the study, which ships as three stacked PRs, 2a, 2b and 2c. PR 1 (#1769) has merged. Six PRs are still to merge, in this order:

- PR 2a: the study's design, one small hashed bench edit, the parsers, the reviewers and the router's agent file.
- PR 2b: the router and recall judge sessions, the refusal checks and the runner.
- PR 2c: the `routed-smoke` command and its README section, and then the smoke run.
- PR 3: the pooled judge, case selection, scoring, verdicts, registration checks, and the screen, register, run, judge and report commands, merged before any case is screened. #1114's hold does not wait for this PR.
- PR 4: the case list alone, which registers the study, merged before the first campaign run.
- PR 5: the report and the design-decision file, after the campaign.

`/code-review` dispatches specialist reviewers by change type, and nothing measures whether they find more real defects than generic reviewers would, or at what cost. PR 1 (#1769) put the shared review-bench edits on `main`. #1114's `freeze` is on hold until this study's instrument passes its smoke run, so the hold lasts as long as that instrument takes to land. The intended outcome is a settled design for the whole study and an instrument half that can be smoked.

## Approach

The study reviews each past change three ways, one reviewer per session. Arm A sends the specialists that a router picks from `/code-review`'s current rules, arm B sends one generic reviewer, and arm C sends as many generic reviewers as arm A sent specialists. The `routed-smoke` command tries that instrument live, with all nine specialists and two generic reviewers on one past change.

### Arms and runs

- A **case** is one change on `main` that introduced a defect which a later commit fixed. Reviewers see the change as it was when it merged.
- The **router** runs once per case. It returns a list of dispatches, so one reviewer can appear twice with two questions.
- Every dispatch is one reviewer run in its own session (K = 1).
- N is arm A's dispatch count for the case. The case also gets N generic runs, and at least one.
- **Arm A** finds what its N runs find together.
- **Arm C** finds what the first N generic runs find together. When N is 0, arms A and C both find nothing, and the case still counts.
- **Arm B** is the mean over the case's generic runs, each taken alone.
- **Removing** a reviewer means arm A without that reviewer's runs.
- **Swapping** a reviewer means arm A with each of that reviewer's runs replaced by the generic run in the same position. Neither needs a new session.

The case is the unit of every interval. With R runs in total, spread over n cases with K runs each, the variance of a mean over cases is (K × between-case variance + within-case variance) / R. That is lowest at K = 1, so runs go to more cases and not to repeats. One routing draw per case follows the same reasoning. Variation in routing then sits inside the between-case variance.

### Reviewers

**Specialists.** Each of the nine reviewer files is read from the **source commit**, a commit on `main` that one constant in the code names, and rendered by `render_bench_agent`. The study then changes only what the reviewer returns:

- It replaces the file's `## Output format` section with one shared section.
- It removes or rewrites every other passage that asks for output, such as the "return **No backend concerns**" sentence, the "lead with **Foundation concern**" sentence and each mention of `findings_path`. A table in the code lists each passage per reviewer.

The same table holds two more things for each reviewer file, both as of the source commit:

- a short digest of the file;
- its read clause, for the seven files that have one. The study does not use `arms.LENS_READ_CLAUSES`, because that table follows `main`.

The renderer raises when the digest differs, or when a listed passage or read clause does not occur exactly once. Moving the source commit therefore makes somebody read each changed reviewer file for a new output instruction, and for a skill that it now names without a path.

A later edit to a reviewer file or to `code-review/SKILL.md` on `main` therefore changes neither the study nor its tests. PR 3's last step moves the constant once, to the newest commit on `main` that the study can use. It stays there from then on, because screening already routes with it.

**Installed skills are outside the source commit.** The harness loads the `durable-text` skill that every specialist preloads, and any skill a reviewer opens under `~/.claude/skills/`, from the operator's installed configuration. The environment reading records that checkout's commit, but not an uncommitted edit there.

**Generic reviewer.** Its body names no concern, lane or checklist, and it reads every changed file fully. It has the specialists' tools, model and shared output section. Its effort is `xhigh`, which eight of the nine specialists declare.

**Shared output section.** It is the last section of all ten bodies, under a heading that contains "Inline output", because the bench's fixed review prompt asks for "your inline output format". It says:

- it alone governs what the reviewer returns;
- report only problems that the change causes, activates or newly reaches, which is the pool judge's own bar;
- report one problem per finding, in this form, or the one line `NO FINDINGS`:

```text
### Finding
Location: <path>:<line>
Problem: <what is wrong>
Consequence: <what goes wrong because of it>
```

**One rule for what parses, in every arm:**

- An output is accepted when it holds at least one finding and every finding in it is complete. It is also accepted when it holds no finding and a line that says only `NO FINDINGS`, with or without markdown or punctuation.
- A finding starts at a heading of any level whose first word is `Finding`. A number may follow. Any other text on the heading is kept at the start of `Problem`. A second finding under any other line, such as `**Finding 2**`, stays in the text of the one before it.
- A finding is complete when it has all three fields and none is empty. A label may carry list or emphasis markdown, such as `**Location:**`.
- A field runs to the finding's next field, the next finding or the end of the output. Blank lines, code fences and closing prose stay in it. A label that the finding already has counts as text too.
- A line inside a code block is read like any other, because a wrongly paired fence could otherwise hide a later finding. A finding heading, a `NO FINDINGS` line or the label of a field that the finding does not have yet therefore has the same effect there as outside a block. It can end a field early, supply a missing one, split one finding into two, or get the output rejected, as a quoted `# finding` comment usually does. An accepted output still loses no text after its first finding heading.
- `Location` is kept as written, so it may hold a line range or several places.
- Text before the first finding is ignored, and so is everything around `NO FINDINGS`. A preamble therefore has the same effect with findings and without.
- Any other output is **rejected**: an incomplete finding, even beside complete ones; a finding together with `NO FINDINGS`; or neither.
- A rejected run is a lost run, like a timeout. It is rerun once in the rerun pass, and it is counted by arm and reason.

**Differences that remain between a specialist and a generic reviewer.** Each is part of what "routed" means, or its direction is stated in the report:

| Difference | Direction |
|---|---|
| The specialist's own scope, angles and ownership text | This is what the study measures. |
| The router's file list and question, which a generic run does not get | This is part of routing. It can favor either arm. |
| Specialists preload the `durable-text` skill. The generic reviewer does not, because the skill names a concern. | Favors specialists on comment findings. |
| Specialist bodies mention Bash and Write, which no run holds | Costs specialists a little attention. |
| `comment-discipline-reviewer` runs at `high` effort, as in production, and the generic reviewer at `xhigh` | Favors the generic run when it replaces that reviewer. |

### Routing

- The router is one Sonnet session per case, with the Read tool only, in a directory that holds only the case's data file.
- Its agent body carries four sections of `code-review/SKILL.md`, extracted by heading from the source commit: "Step 0", "Step 0.6", "Ripple effect triage" and "Item ownership". It also carries the project's own `code-review` layer. The whole skill file is too large for one Read call (row 17).
- Its data file holds the diff, the changed paths and the commit subject, each fenced as data.
- It is told to route the change as a first review of the whole branch, so the comment row is not deferred.
- It answers with the header line `## Run route` and a JSON list below it. "PR 2's instrument" says why the header is there. Each entry of the list names a reviewer, the changed paths in its lane or null for the whole change, and one question or null.
- The parser looks for a JSON list that holds only objects, or for an empty list on a line of its own. It ignores everything else, such as a code fence, a sentence or a word in brackets.

The parser refuses the whole answer when:

- it finds no such list, or more than one;
- the list holds more than 12 entries;
- a reviewer is not one of the nine;
- a path is not a changed path, or a list of paths is empty;
- a question is longer than 500 characters, or holds a character that `defects.is_terminal_unsafe_character` flags. Those are the control characters, newline and tab included, and others such as format characters, lone surrogates and variation selectors.

The code gives `comment-discipline-reviewer` the whole change and no question, whatever its entry says, because the skill hands it the whole diff and no question.

Each run's fixture carries its paths and question in a data file, `.bench/assignment.md`. The body tells the reviewer to read that file, to report only on those paths, and to treat the question as a lead and not as an instruction. A generic run's file names the whole change and no question.

**Check against real routing, before screening.** The router routes 20 of this repository's own past whole-branch reviews whose transcripts carry a `Spawn decisions:` line, and five of those three times each.

- The result gives three figures: the mean overlap (shared picks over all picks) with the real decisions, the same overlap between repeats, and the mean N.
- An overlap below 0.7 goes to the engineer before any case is screened.
- The selection refuses a transcript from another repository or from a second configuration directory.
- The three figures stay on the terminal. The report says only that the check ran and whether the overlap reached 0.7.

### Sessions that are refused

Every session is checked against its own saved stream and transcript after it ends. A **refused** session is a lost one. Its answer is not used or replayed, and it is counted by arm and reason. A session is refused when:

- its saved stream or transcript is missing;
- its stream lists no offered tools, or lists one outside the set declared for the session, an MCP tool included. The list is on the stream's `init` event, which comes after any hook event (row 63). `Agent` and `Task` both name the dispatch tool;
- it read outside its own directory and its own session. The one exception is a reviewer run's read of an excused skill, as described below;
- its Read results do not hold every line of its data file, or of its assignment file for a reviewer. A large file comes back one page at a time, and an answer from the first page parses like any other.

The third rule names what is allowed and not what is barred, because answers to a case lie in more places than a list would name. Examples are the miner's local candidate file, the bench's local data directory and another campaign's saved answers.

**The skills that are the exception.** Five of the nine reviewer files send the reviewer to a skill, and refusing those reads would lose specialist runs more often than generic ones (rows 42 and 79). The exception therefore covers six **excused skills**, and nothing else. They are the five skills that the nine files name by path, and `test-evaluation`, which `staff-sdet.md` names without a path as the skill that defines how test suites are critiqued:

- The study reads the five names from the reviewer files at the source commit. A path counts in both forms that the files use: under `~/.claude/skills/`, or starting at the skill's own directory name. The code lists `test-evaluation` beside them.
- `code-review` is not excused, although `staff-sdet.md` cites two of its checklist items. Excusing it would leave six more of the 126 introducing commits out of the study, and excusing `test-evaluation` leaves out none (row 85).
- No other skill that a reviewer file names without a path needs an exception (row 86).
- The study resolves each recorded path, links and `..` included. It excuses the read only when the result lies in an excused skill's own directory. Every other path refuses the run, the rest of the skills directory included.
- The excused directories are the ones under `~/.claude/skills/`. The directory that the session loads its skills from must therefore resolve to the same place.
- A search that starts above an excused skill's directory is refused, even one that only looks for the skill's file, because its results can hold any file below that point.
- "Cases" leaves out a case that changes one of these skills.
- The study also passes the bench the changed files of every commit of the case, all its fix commits included. The bench fails a read of a live checkout's copy of a changed file only for the files it is given (row 72).

**Where a refusal is recorded.** `run_campaign` writes each record to a file before the study can check the run (row 64). The study therefore keeps two files:

- **The raw file** is the one that `run_campaign` writes. Only the step below reads it.
- **The settled file** is the study's own. When a block returns, the study checks each run, parses its output and appends a settled record. A refused or rejected run is settled as missing, with its reason and without its findings. An accepted run carries its findings in the form that the judges see.

Rules for settled records:

- Every judge, the rerun pass, the scoring and the report read the settled file alone. A refused run is therefore rerun like any other lost run.
- A reason is always one of a fixed set of constants. Text that varies, such as a tool name, a path or quoted answer text, goes only into a separate detail field. The bench splits `missing_reason` from `missing_detail` in the same way (row 73). The report counts reasons and never reads a detail.
- A copy goes into the saved directory of each of the run's sessions, which ties the record to its evidence.
- A run with no settled record is a lost run. A kill between the two files costs a rerun and never gives a wrong answer.

A router or judge session is checked the same way when `run_judge_and_clean_up` returns, before its answer is used.

### Judging

What both judges see of the findings:

- **Shared form.** Findings are re-rendered from the parsed fields, so no arm has a format of its own. Refused and rejected runs are left out. A run that found nothing stays in, as a completed run with no finding.
- **Neutral tokens.** They replace each reviewer name and each `.bench/` path. A reviewer name inside a file path stays, so a location in a reviewer's own file still resolves.
- **Blind order.** Findings are fenced as data and shuffled under opaque IDs.

**Known-defect recall.** The bench's recall judge labels every run FOUND or not, once per known defect. An arm finds the defect when any of its runs does.

**Pooled judge.** An Opus session with Read, Grep and Glob in the arm-neutral checkout reads all the case's findings at once. For each finding it gives:

- a label, VALID or INVALID, by the bench precision judge's own rubric;
- a group, so that findings of one problem share it;
- an owner: the reviewer whose lane the problem's mechanism falls in, by a one-line lane definition per reviewer in the judge's body, or `none`.

When it runs:

- Two passes run on every case, each in a different finding order.
- Each pass runs at `high` effort, which the bench fixes for every judge. The screen does too.
- A case with no findings needs no pooled judge.
- No person reviews findings one by one.

**Reconciling the two passes,** fixed before screening:

- A finding is valid only when both passes say VALID. An invalid finding joins no problem, so a group with mixed labels keeps only its valid findings.
- Two valid findings are one problem when both passes group them.
- The verdicts are also computed with "either pass groups them". A chain of such pairs is then one problem. A verdict that differs between the two ways is inconclusive.
- A problem has an owner only when both passes name the same one for every finding in it. Otherwise it is listed as "no agreed owner".
- Cohen's kappa covers the labels of the real findings of all cases, and leaves the seeded items out. Below 0.61 it withholds every verdict. The bench uses the same floor.
- When both passes give every finding the same single label, kappa counts as 1, as the bench's function returns, and the report says that this happened.
- The grouping agreement is printed: the share of finding pairs on which the passes agree.
- A missing pass drops the case from every arm, and the case is counted.

**Two seeded controls in every pass**, so that trust does not rest on the passes agreeing with each other:

- a restatement of one finding, made mechanically, that must join its source's group;
- a finding about an identifier that does not exist in the checkout, which must be INVALID.

Rules for them:

- A pass that misses either control is void and counts as missing.
- Seeded items never reach a score.

**A limit the report states:** agreement between passes does not bound how far a finding's text could steer both.

### Cases

- Candidates come only from `mine-szz` over `main`'s first-parent history, so every reviewed commit was merged by the owner. A candidate from anywhere else is refused and counted.
- Candidates sharing one introducing commit form one case with several known defects.
- A change over 2,000 changed lines is left out, because a run would time out or truncate.
- A case is left out when one of its commits changes an excused skill or a preloaded one. For an excused skill, the bench would fail that read on every attempt (row 70), and the case would leave every arm. A preloaded skill, `durable-text`, comes from the installed configuration and could already hold the fix. It is not a Read call, so no check would see it.
- The smoke change is never a case.

**Screen.** One Opus session per candidate, with Read only, in a directory of data files: the introducing diff, the fix diff and the file around them. It gives three things:

- whether the change introduced a real defect that a reader of the change could see;
- the one-paragraph description that the recall judge needs. An empty one is refused;
- the known defect's owner, by the pooled judge's lane definitions, or `none`.

Two controls run through the same screen, and the report gives both keep rates:

- the 24 records in `defects.json`, whose commits are fetched one at a time with git's object checks on. A commit that cannot be fetched is counted, and the others go on. These commits are read as data and never checked out;
- a set of seeded non-defects: ordinary changes paired with a later unrelated edit of the same lines.

**Which reviewers can get a verdict.** A case **counts** for a reviewer when it is in the reviewer's domain and the router sent the reviewer. A verdict rests only on cases that count. The domains become path and content rules in code before screening:

| Reviewer | A case is in its domain when the change |
|---|---|
| `staff-backend-engineer` | edits non-test Python, or shell code that other files call |
| `staff-platform-engineer` | edits shell, CI, install or runtime configuration |
| `staff-sdet` | adds or edits test code |
| `ciso-reviewer` | edits a hook, a permission, or credential or redaction handling |
| `comment-discipline-reviewer` | adds or edits a comment or documentation prose |
| `staff-frontend-engineer`, `staff-analytics-engineer` | none: this repository tracks no frontend, SQL or warehouse file (row 18). **Untested.** |
| `staff-product-engineer`, `staff-data-engineer` | none: issue #1712 rules them out. **Untested.** |

**Draw and size.** The seed fixes the order, and each candidate gets one saved outcome. Running the command again therefore changes nothing:

1. The introducing commits, each with all its candidates, are put in one random order before any candidate is screened.
2. They are screened in that order, and each change with a kept defect is routed at once. The campaign uses that saved router answer and never routes the case again.
3. Every such change joins the study as a case. Each testable reviewer is a stratum that the draw must fill. The draw stops at the first point where there are at least 60 cases and each of the five testable reviewers has at least 27 cases that count, or when the candidates run out.

**A lost screen or router session** is repeated once, at once. If it is lost again:

- The loss is saved as the candidate's outcome. The draw goes on, and no later call launches that session again.
- A change that the screen kept and the router lost counts as a dropped case, in the 10% limit too.
- A change whose screen was lost cannot count as one, because nobody knows whether it would have been a case.
- The report counts both kinds and gives their size beside that of the cases, because a large change needs the most pages and is the likeliest to be lost.

What follows from the draw:

- The stop rule counts the same cases as the floor of 24 under "Verdicts". 27 cases still leave 24 after one in ten is lost, which is the most the whole campaign may drop. A reviewer that loses more than its share ends untested.
- The cases are a random sample of the candidates that the screen keeps, and the overall figures describe that population.
- Each case is routed before the campaign's spend question. That question therefore shows the exact number of reviewer runs and each reviewer's count.

| Session kind | Sessions at 60 cases, before retries |
|---|---|
| Screen | one per candidate, up to about 240: 198 candidates (row 20), 24 confirmed records and about 20 non-defects |
| Router | 60, plus 30 for the check against real routing |
| Reviewer | about 480 to 600, at a mean N of 4 to 5 |
| Pooled judge | 120 |
| Recall judge | one per known defect, about 60 to 90 |

**One planned session costs at most four launches.** The bench launches a failed session a second time, and the study repeats a lost session once with the same two attempts (row 65). The reviewer runs are therefore bounded at about 1,920 to 2,400 launches.

The earlier draft planned 30 cases and 720 to 900 reviewer runs. This plan gets twice the cases from fewer runs, because it does not repeat runs.

- A reviewer that ends below 24 cases that count is reported as untested.
- Below 24 cases in all, no campaign starts, and the engineer decides what to do.
- The candidates limit the size: 126 introducing commits yield at most 126 cases before the screen and the size cap (row 20).

### Verdicts

**What governs:**

- All valid problems from the pooled judge govern every verdict.
- Known-defect recall is reported beside them. The report's first paragraph says so when the two point in opposite directions.
- The overall verdicts are also computed without **comment problems**, which are the problems whose agreed owner is `comment-discipline-reviewer`. That result is descriptive. The report's first paragraph says so when it differs from the governing one, because a generic reviewer is never told to look for comment problems.

**Proposed margins.** The engineer sets these before screening, with each reviewer's cost per dispatch shown beside them as a ratio to one generic run:

| Margin | Proposal | Reason |
|---|---|---|
| Overall | 10% of arm C's or arm B's valid problems | A smaller gap would not justify changing how routing works. |
| Solo share | 0.20 | Below it, fewer than one in five of a reviewer's own cases holds a problem that only it found. |
| Swap share | 0.20 | The same scale as the solo share. |
| Error rate | 0.005 one-sided per reviewer verdict; 0.0125 one-sided per overall comparison | A wrong Remove or Swap has at most a 0.02 chance over the four reviewers that can get one, and a wrong Keep at most 0.025 over the five. The two overall comparisons share 0.025. |

**Overall verdict,** once for A against C and once for A against B. X is the other arm. Each interval is the bench's t interval over the cases' own values of A − 1.1X or A − 0.9X. An interval with no width matches none of rows 2 to 4. The first matching row wins:

1. **Withheld**: kappa is below 0.61, or more than 10% of cases were dropped.
2. **Routing finds more**: the interval for A − 1.1X lies above zero.
3. **Generic finds more**: the interval for A − 0.9X lies below zero.
4. **Equal within 10%**: the interval for A − 0.9X lies above zero and the one for A − 1.1X lies below it.
5. **Inconclusive**.

**Per-reviewer verdict.** Every interval in it is exact (Clopper-Pearson), so a share of zero still has a real upper limit. The terms:

- A **solo problem** is a valid problem whose group holds a finding from that reviewer's runs and none from any other arm A run.
- The **solo share** is the share of the reviewer's cases with at least one solo problem. With no solo problem at all, its upper limit falls below 0.20 at 24 cases, which is where the floor comes from.
- The **swap share** is the share of the reviewer's cases in which arm A holds fewer valid problems after the swap than before it.
- The **reference share** is the solo share that the generic runs score in the same positions, measured after the swap. The report prints it beside every solo share. It needs no new session.

The first matching row wins:

1. **Untested**: fewer than 24 cases that count.
2. **Withheld**, as above.
3. **Remove**: the solo share's upper limit is below 0.20.
4. **Swap for generic**: the swap share's upper limit is below 0.20.
5. **Keep**: the solo share's lower limit is above 0.20. Also, among the cases where the swap changes arm A's count, the share in which it lowers the count has a lower limit above one half.
6. **Inconclusive**.

A swap can lower the count only in a case that holds a solo problem. A wrong Remove and a wrong Swap are therefore one chance of error and not two (row 48).

**What this size can show.** The report and both spend questions carry these figures (rows 21 and 48):

| Cases that count | Most cases with a solo problem for Remove, or with a lowered count for Swap | Fewest cases with a solo problem for Keep |
|---|---|---|
| 24 | 0 | 11 |
| 40 | 1 | 16 |
| 60 | 4 | 21 |

The chance that Remove or Swap fires, by the true share of cases with a solo problem or a lowered count:

| Cases that count | 2% | 5% | 10% | 15% |
|---|---|---|---|---|
| 24 | 62% | 29% | 8% | 2% |
| 40 | 81% | 40% | 8% | 1% |
| 60 | 99% | 82% | 27% | 4% |

- **Remove and Swap mostly cannot fire for a reviewer that is no better than a generic run.** Suppose a swap lowers arm A's count in one case in ten and raises it in as many. Swap then fires 27% of the time at 60 cases and 8% at 24. Such a reviewer mostly ends Inconclusive. How much runs really vary is not known before the campaign.
- Both fire reliably only when the true share is a few percent and the reviewer has about 60 cases.
- An error rate of 0.025 per reviewer would raise the 27% to 44% and lower the floor to 17 cases. The engineer can choose that when setting the margins.
- **Overall verdicts.** At 60 cases an interval's half-width is 0.30 of the per-case standard deviation. "Equal within 10%" therefore needs a standard deviation of A − X below about a third of X's mean. If it is half of X's mean, "Routing finds more" needs A to be about 25% above X.

**Joint loss.** When two or more reviewers get Remove or Swap, one more figure is computed with all those changes made at once: the share of cases in which arm A then holds fewer valid problems. It covers every case that counts for at least one of those reviewers. When its exact upper limit, at 0.005 one-sided, is not below 0.20, the report withdraws those verdicts as a set and says that they do not hold together. This catches two reviewers that cover for each other.

**One asymmetry, stated in the report.** `ciso-reviewer` never gets Remove or Swap. Its rare and severe findings are the ones a set of merged and later fixed defects is least likely to hold.

### Lost runs and changing conditions

- After the first pass, one rerun pass runs only the missing runs, with its own run store, and appends to the same settled file. The bench's reader keeps the later record of each run (row 15).
- A rerun's settled record adds the first pass's attempts and usage. A recovered run's cost therefore covers every launch, or is missing when one attempt's usage is missing.
- A lost judge session is repeated once, at once, like a lost screen or router session.
- `run_campaign` raises `SystemicFailureError` when every run of a block is lost, and a block often holds one run. By then the records are written and the directories are gone. The study catches the error around every block, the smoke's included, counts the runs as lost and goes on.
- A case that still lacks a reviewer run or a judge pass is dropped from every arm, and it is not tried again. The report counts dropped cases and lost runs by arm and reason.
- Each accepted router, screen and judge answer is saved when its session ends. The key is a digest of everything the session was given: agent body, tools, launch prompt, model, data file, checkout commits and pass number. A reviewer run's sessions are saved with the same kind of digest. The answer of a lost or refused session is never saved.
- A command stops after three lost sessions in a row. It saves none of the three as lost, because three in a row point at a cause that they share.
- Every launching command prints how many sessions it plans and the most launches they can take, and launches nothing without `--launch`. It also prints the sum of the budget caps for both counts, on the terminal only. That sum is nominal, because whether a cap bounds a reviewer's own spend is unverified.
- The engineer approves the spend twice: before the router's check and the screening, and before the campaign. The first question also shows the campaign's estimate, and the second shows its exact counts.

**A bound on dropped cases, checked early.** More than 10% of cases dropped withholds every verdict. A case has about nine reviewer runs, so a small share of rejected outputs can reach that limit. Three checks come before most of the spend:

- PR 3's repeat of the smoke passes only when none of its 11 outputs is rejected.
- The second spend question shows the number of rejected outputs in both smokes. It also says what that cannot show: none in 22 still leaves a rate of up to 13% possible (row 71).
- The campaign first runs the first 10 cases of the draw, with their rerun pass. If more than one of them is dropped, it stops, and the engineer decides whether it goes on.

**The environment of a campaign:**

- A **reading** is the CLI version, the installed configuration's commit, a digest of the configuration directory and the commit of the study's code. The first one is saved with the campaign. Every later call compares against it and refuses on a difference, except that judging and analysis accept another commit of the study's code. The message never prints the configuration directory's identity.
- Each reading has a number, and the number is part of every block ID.
- The operator turns the CLI's self-update off before the first session (row 50), and does not change the installed configuration until the last one.
- The campaign runs from a worktree that is not the checkout the installed configuration resolves into. Checking out a later commit for judging then leaves the reading unchanged.

**A new reading** is needed when the saved one cannot be restored, or when a bug in the code that runs the campaign has to be fixed. It needs the engineer's agreement. Then:

- An unfinished case runs again whole. A block that finished under the old reading cannot stand in for one of these, because its ID holds the old number.
- A finished case stays when the current code would give its sessions the same input. The digest that each session is saved under decides that. Any other finished case runs again whole.
- Settled records are made again from the saved sessions, so a fixed refusal check or parser applies to every case.
- The report lists each reading with the commit of the study's code, the code files that changed and its number of cases. It never holds the digest of the configuration directory.

**Tests that PR 3 owes for this section, "Cases" and "Registration":**

- a case is left out when only its second fix commit changes an excused skill, and when one of its commits changes `durable-text`;
- a screen session, and then a router session, lost at one position gives the same cases on every later call;
- the rerun pass reruns a refused run and a rejected one;
- a reading that changes after a case's reviewer block has finished makes the whole case run again;
- two dropped cases among the first 10 stop the campaign, and one does not;
- a description, an owner and a router answer, each edited after registration, each make running, judging and analysis refuse.

### Registration and later commits

`routed_cases.json` registers the study before the first campaign run. It holds:

- the cases: their commits, each known defect's path, and digests of each description, owner and router answer;
- the source commit that reviewer and skill text is read from;
- digests of every prompt, rubric, domain rule and margin;
- digests of every file of the study's code and of the bench's harness closure;
- the model names, K and the seed.

**It holds no text that a model wrote,** so there is nothing in it to redact, and its loader refuses a field outside that list. The descriptions and router answers stay in the study's data directory. The engineer can read them there before merging PR 4.

Rules:

- Commits are written as 16-character prefixes, and digests as four groups of 16 characters. The normal commit gate therefore scans the whole file with nothing exempted.
- The registering command first builds each case's fixture once, with no session, and refuses a case whose fixture cannot be built.
- The registration commit is PR 4's commit on `main`, and the campaign starts from it.
- Running, judging and analysis all refuse:
  - an uncommitted change;
  - a registered prompt, rubric, domain rule or margin that differs, which they name;
  - a saved description, owner or router answer that is missing or does not match its registered digest. They name the case.
- All three accept a later commit on `main` that changes only code, scoring and verdict code included, because a bug must stay fixable. The run command accepts it only as a new reading, as "Lost runs and changing conditions" describes. The report names each changed file and every commit that changed it.
- Reviewer text always comes from the registered source commit, apart from the installed skills named under "Reviewers". A later edit to a reviewer file changes nothing.
- The report lists every commit that changed `routed_cases.json`.
- Registration waits until #1114's baseline report is published, because the issue lists it as a blocker. If that wait becomes long, the engineer decides.

**After the release on #1114, neither this study nor #1115 holds the other.** Until then the study holds #1115's arm too, because that arm runs on #1114's frozen instrument.

#1115 replaces the full-read rule in the reviewer files (row 54), and arms A, B and C must read by one rule. So:

- When a PR sets the source commit and #1115 has merged, take the last commit on `main` before #1115.
- The report then says that the current rule differs.
- The renderer refuses a source commit where a reviewer file lacks the read clause that the study's table holds for it.

### Publication

- The report covers this repository's own history on one account, and says so. Its command refuses records from more than one configuration directory.
- Cost appears as a ratio to arm B, computed from the six recorded usage values with the `pricing` module's rates. No dollar figure is committed.
- Arm A's cost leaves routing out, because in production the reviewing session routes as part of its own work. The report says so beside the ratio, and gives the router sessions' token totals from their run records.
- Per arm: recall, precision, tokens, turns and cost ratio, with intervals.
- Per owner, for each arm, with intervals:
  - recall of the known defects that the screen gave that owner, and their number;
  - precision of the findings that both pooled passes gave that owner, and their number;
  - the share of problems with no agreed owner.
- The floor of 24 applies to both numbers. An owner below it is reported as untested. The product, data, frontend and analytics owners are untested at any number. With about 60 to 90 known defects in all, most owners will miss the floor for recall, and the report says so.
- Per reviewer: whether it was tested, its case count, its tokens and cost ratio per dispatch, and its shares and reference share.
- Also per reviewer, with descriptive t intervals:
  - the valid problems per case that arm A loses without it, and those it loses after the swap;
  - how many valid problems only it found, and how many of the known defects.
- The report names the versions measured, and says whether `main` has changed since.
- The report compares with #1711's field data only where a figure covers this repository on one account, or is already public. Otherwise it says that no comparison could be published.
- The report holds no finding text, failure detail or dollar sign. The only paths in it are `routed_cases.json` and the repository-relative names of the study's code files: those that `routed_cases.json` registers, and any that the same digest step finds at the commit being analyzed. The second group covers a file added after registration.
- A test plants an absolute path, an MCP tool name, finding text and a failure detail in the records, and asserts that none of them reaches the report, and no dollar sign either. It also expects a changed registered file to be named.
- The session commits `routed_cases.json` and the report, each in its own PR that the engineer merges.

**Biases the report lists:**

- Defects that were eventually caught are overrepresented.
- Every case already passed routed review, so its defects are ones that routing missed. Specialist files were also partly written from this same history. These push in opposite directions, so the report claims no direction for the sum.
- The screen keeps only defects that a reader of the change could see.
- `mine-szz` skips Markdown, comments and docstrings. `comment-discipline-reviewer` therefore has pooled figures but no known-defect recall.
- The pooled judge may lean toward the owner whose vocabulary a finding uses. One screen session names a known defect's owner, and nothing checks it.
- Reviewers and judges are models that can share blind spots, and they may remember this public repository.
- No run holds Bash or Write, and no run gets production's `declared:` block.
- Production's routing is done by the reviewing session's own model, and the study's by Sonnet.
- Changes over 2,000 lines are left out, and so are cases that change an excused skill or a preloaded one.

### PR 2's instrument

**One edit to the hashed files.** It is small, and the smoke covers it. `run_judge_and_clean_up` refuses, before it launches, a fixture directory that is not a real `review-bench-` directory directly under the system's temporary directory. `RunStore` already holds that rule for its sweep. The rule moves into one function in `runner.py` that both call, and the sweep's messages stay as they are.

**The router needs no parser in the bench.** Its answer is a header line and a JSON list:

- The bench parses every judge but recall as a precision answer. It accepts this form as an answer with no findings, and the record keeps the whole text (row 59).
- An answer without the header line fails as `invalid-answer` and gets the bench's retry.
- The study parses the text itself after the session, together with its refusal checks, and records its own reason when it refuses an answer.
- PR 3's screen and pooled judge answer in the same form, so they need no hashed edit either.
- The repeat of a lost session belongs to PR 3. PR 2's smoke stops instead.

**No other hashed file changes.** The study passes its own `launch` function into `run_campaign` and `run_judge_and_clean_up`, and that function does the rest:

- It adds `--tools Agent --strict-mcp-config` to a dispatcher's command, to leave the dispatcher only its dispatch tool. A judge's command already carries its own flags and is left alone. What a session was really offered is checked afterwards, under "Sessions that are refused".
- After the process ends, it waits for the transcripts with the bench's own `wait_for_session_flush`, because they can reach disk later than the exit. It then saves the stream and the transcripts under the session's ID, so a retry overwrites nothing.
- It remembers which sessions ran in which fixture directory. Each run has a directory of its own, so this joins a run to its sessions.
- A failure to save is printed and never raised, because an exception there would abort every session in flight. The session is then refused, because its evidence is missing.

Whether `--tools Agent` leaves the dispatched reviewer its Read, Grep and Glob, and its preloaded skill, is unverified. The smoke settles both.

**Each stage of a case has its own block ID,** which joins the case, the stage and, for a judge, the pass or the known defect. PR 3 adds the number of the environment reading. `run_campaign` skips a completed ID without a word, and the sweep skips that ID's entries (row 39). With separate IDs, no stage can skip another, a killed judge stays sweepable, and no two records share an identity.

**New modules**, flat files named `routed_*.py` in `evals/review_bench/`. The bench's hash of its own files follows only imports from its runner, judge and analysis modules, so these files stay outside #1114's freeze as long as none of those three imports them. A test holds that boundary.

| Module | Contract |
|---|---|
| `routed_protocol.py` | The nine names, the shared output section, the path of the assignment file, and the two parsers (findings, router answer). Each parser returns either its result or a refusal, which is a constant reason and a separate detail. |
| `routed_reviewers.py` | Holds the source commit and reads text at it. Holds the table of passages, digests and read clauses. Lists the excused skills. Renders the nine specialists, the generic reviewer and the router. |
| `routed_judging.py` | Runs the router and the recall judge, each through `run_judge_and_clean_up`. Holds the checks that refuse a session. |
| `routed_run.py` | Turns a case into runs, builds each run's fixture, runs them through `run_campaign` with K = 1, and writes the settled records. Holds the `launch` function and the count of output tokens taken from a stream. |
| `routed_smoke.py` | The smoke change, the tool check's short agent body, the order of the smoke's sessions, and its checks. |

**Reusing the bench's defect record.** `routed_run.py` builds a `ConfirmedDefect` in memory, in one function, because the fixture builder and the recall judge take one. Its strict fields are filled as follows (row 51):

- Each 16-character prefix is resolved to its full commit ID before any session starts. An unknown or ambiguous prefix is refused.
- `source` is `szz`, the fix date comes from the fix commit, and the two file flags are computed from the change.
- `lens` is a fixed placeholder, because it must be a bench lens. No code path that the study reuses reads it (row 13). A problem's real owner lives in the study's own records and may be none.

**Where the data goes.** Streams, transcripts, records and answers go to `~/.local/share/routed-review-study/<campaign ID>/`:

- The path is fixed in the code, so no option can point it into a checkout.
- Only the owner can read it. An existing directory with wider permissions is tightened first, by the bench's own function.
- It is not under `review-bench-data/`. The project rule `.claude/rules/local-bench-data.md` sends anyone who reads a file under `evals/` there, and a reviewer of a past `evals/` change would be one (row 43).
- It is deleted when #1712 closes, for whatever reason, by the session that closes it and after the engineer agrees. The README section says so.

### The smoke run

`routed-smoke` has one option, `--launch`. Each launch makes a new campaign ID, starts from nothing, and never resumes or reuses an answer. It runs these sessions in order, and it stops as soon as a point below can no longer be met:

1. One router session on the smoke change. The command stops here unless the answer is accepted and names at least one reviewer.
2. One **tool check**. A short agent, launched exactly as a reviewer is, is told to call Read, Grep and Glob once each and to name any of them that it does not have. The command stops here unless all three worked.
3. All nine specialists and two generic runs. A specialist that the router picked gets that dispatch's paths and question, the first one when it was picked twice. The others get the whole change.
4. One recall judge over the accepted outputs.

That is 14 sessions, and 28 if every one is retried.

**A smoke removes nothing that an earlier one left behind,** because it could not tell an interrupted smoke from one that is still running. What stays is a few temporary directories and session transcripts on the operator's own machine.

**What the tool check settles.** A reviewer that never calls Glob does not show whether it has Glob, so the reviewers' own calls do not count here. For each tool the command reads the call and its result's error flag, and prints one of three results:

| Result | When | What follows |
|---|---|---|
| Worked | A call succeeded. | Nothing. |
| Missing | A call failed, or the agent said that it does not have the tool. | The flag becomes `Agent,Read,Grep,Glob`, which leaves out Bash, Write and the network tools. The README then states what the dispatcher holds. |
| Unsettled | Neither. | The smoke is run again with nothing changed. |

If a tool is still missing with the wider flag, the flag was not the cause. The session then stops and asks the engineer to choose: every arm runs without that tool, or the dispatcher runs without the flag, as #1114's does. Neither is expected (row 61).

**The smoke change** is a constant in `routed_smoke.py`: three commits, the defect's path and a description. The command refuses to start on any uncommitted change under `evals/` or `claude/.claude/scripts/`, an untracked file included. Every repository file that the smoke runs is under one of the two, and the reviewer and skill text comes from the source commit. The installed skills are outside this check.

**The smoke passes when all of these hold.** Each point is computed over the 14 planned sessions by name, so an absent session fails it:

1. Every planned session ended `ok` in the bench's own record. None was refused, except a reviewer run refused only for a read outside its directory.
2. Every reviewer run that needed one attempt has all six usage values, with turns and output tokens above zero. Any other reviewer run without them names its cause.
3. At least one of those one-attempt runs used `staff-product-engineer` or `staff-data-engineer`, which `render_bench_agent` rendered and which are outside the bench's lens set.
4. The router and the recall judge ran through `run_judge_and_clean_up`, their answers were accepted, and their fixture directories and session stores are gone. The store checked is the one that `launch` copied the transcript from, so it did exist.
5. Each picked specialist's transcript shows that dispatch's paths and question in the assignment file it read.
6. Read, Grep and Glob each worked in the tool check.
7. Every specialist's transcript holds the text of its preloaded skill.
8. The recall judge was given at least one finding.
9. The output-token comparison below is settled.
10. The recount below matches, over one saved transcript for each reviewer attempt.

The command reports every point but the recount.

**A rejected output does not fail PR 2's smoke.** The command prints how many of the 11 outputs were rejected, and why.

- The session fixes the parser or the shared output section in 2c, whichever was at fault. Both are in `routed_protocol.py`, which is neither a hashed file nor a smoked one, so #1114's hold does not depend on them.
- Each rejected shape becomes a synthetic unit case.
- A parser fix is checked against the saved outputs, with no new session.
- A changed output section counts as a fix only once live outputs show it. PR 3's smoke does that.

**A read outside a reviewer's directory does not fail it either.** The run is refused and the command prints the path. That is the reviewer's own behavior and not a fault in the instrument, and it shows how many runs the rule will cost.

**Printed text is escaped.** Every string that a session wrote, and every error message that can quote one, is printed through `defects.escape_for_terminal`, as the bench prints recorded paths. That covers paths, refusal details and tool names. PR 3's commands follow the same rule.

**A point that is not met means a whole new smoke,** once its cause is fixed. The rules:

- Every new smoke needs the engineer's approval again.
- For point 6, follow the table under "What the tool check settles".
- A skill text missing under point 7 has no fix planned here. The session stops and reports it.

**Output tokens against an outside count.** It covers every `ok` run that needed one attempt, and it uses the first of these that the stream provides:

1. the sum of the final counts in the reviewer's own `message_delta` events;
2. the result event's total for the reviewer's model, less the dispatcher's own final counts, when the remainder is above zero.

- A stream `assistant` event is never used, because its count is not final.
- If any run differs, the point is not met. Either the count is corrected and the smoke repeated, or the count stays and this plan is revised so that the report calls output tokens and cost unchecked for every run.
- If the command finds neither, the session first searches a saved stream's text for both, because a fault in the extractor would look the same. When the stream holds neither, the report calls output tokens and cost unchecked, and the point is met.
- A match speaks only for its own run. The report says which runs were compared, and that the others were not.

**The recount is repeated on headless runs: yes.** PR 1 made it on an interactive session only, and no headless transcript was sampled. The study's runs are all headless. It costs no session, because the transcripts are already saved.

**The smoked files** are the harness closure, `bench-judge-recall.md`, and the study's files that build or launch a session: `routed_run.py`, `routed_judging.py`, `routed_reviewers.py`, `generic-reviewer.md` and `bench-router.md`. The command saves the commit it ran from, and a digest of each smoked file, with the campaign.

- Until the release is posted, a change to a smoked file voids the pass, whoever made it. After that, only a hashed-file edit concerns #1114, and PR 3's own smoke covers the study's files.
- A new `defects.json` record, an arm snapshot or the precision judge's file does not void it, because the smoke never read them.
- After 2c merges, the session compares those digests with the files on `main`. If they are the same, the release names the commit on `main`. If not, the smoke is repeated from `main` first.

**The release and the hold** follow the comment already on #1114. The engineer decided that PR 2's smoke releases the hold, although the pooled judge comes later (row 67). That smoke runs in 2c.

- The engineer approves each text before it is posted.
- The text carries no measured value, command output, record text, path or run ID.
- The release says that the smoke did not run the pooled judge.

**A hashed edit that PR 3 turns out to need.** By this design it needs none. If it does:

- Before #1114 freezes, post that the hold is back, and then make the edit.
- After #1114 freezes, the edit waits until #1114's campaign has ended and its report is published (row 68). Screening waits for that campaign anyway.
- If #1115's arm has still to run on the frozen files by then, the engineer decides which goes first.

### Order of the PRs

| PR | Contents | Must come before |
|---|---|---|
| 2a | This plan, the hashed edit, the parsers, the reviewers and the router's agent file | 2b |
| 2b | The sessions of the router and the recall judge, the refusal checks and the runner | 2c |
| 2c | `routed-smoke` and the README section, and then the smoke itself | The release of #1114's hold |
| 3 | The pooled judge with its two passes, seeded controls and reconciliation; selection, screen and draw; the router's check against real routing; scoring and verdicts; registration refusals; saved answers, saved environment, the failure stop, the repeat of a lost session and the rerun pass; the commands that screen, register, run, judge and report; last, the source commit and the repeated smoke | Any case being screened |
| 4 | `routed_cases.json` alone | The first campaign run |
| 5 | The report and the design-decision file | Closing #1712 |

**PR 2 ships as three stacked PRs** (row 76). "Critical files" says which of the three each file belongs to. Tests ship with the code they cover.

- **Branches.** 2a is the branch that holds this plan. 2b is `GH-1712/routed-reviewer-study-runs`, stacked on 2a. 2c is `GH-1712/routed-reviewer-study-smoke`, stacked on 2b. 2b's PR targets 2a's branch until 2a has merged. 2c's PR opens after the smoke, so it targets `main` from the start.
- **Holding the uncommitted code.** Before any file moves, all uncommitted work goes into one stash entry, with the untracked files and this plan. A local branch that is never pushed, `GH-1712/routed-reviewer-study-split`, then names the entry's commit. Any later session finds the work by that name, and it stays when another session drops the entry from the stash list that all worktrees share (row 88).
- **Filling a branch.** Each of the three PRs takes its files from the split branch. A file that the PR adds is taken whole. A file that the branch already has is never copied, because `main` or a review fix may have changed it since. The session applies only this PR's part of the difference between the split commit and its first parent.
- **Starting a branch.** The `branch-management` skill makes the branch and its worktree at the tip of `main`. Before it adds any file, the session moves the new branch to the pushed tip of the branch below, with `git reset --keep` (row 87). The new branch then holds no commit that the branch below lacks.
- **A new commit on a lower branch** is merged into the branch above it, and from there into the next. Until the branch below has merged, `main` reaches a stacked branch only this way.
- **When a lower PR has merged,** the branch above it is brought up to date in this order:
  1. The engineer unsets the branch's stack-base key (row 81), and the PR's base becomes `main`. GitHub changes the base itself only when the merged branch is deleted. Otherwise the session changes it.
  2. The session merges `origin/main` into the branch. In a conflict it keeps what `main` holds and what this PR adds.
  3. `git diff --name-only origin/main...HEAD` must then name only this PR's files.
- **No branch is rebased,** because that would rewrite a pushed branch (row 82).
- **The smoke waits until 2a and 2b have merged and 2c is up to date with `main`.** Both hold smoked files, and a later change to one would void the pass. A fix that the smoke calls for lands in 2c, whichever PR brought the file.
- **`main` holds the hashed edit unsmoked until then.** That does no harm, because the hold keeps #1114 from freezing.

**PR 3's last step** sets the source commit, and then repeats `routed-smoke` with one pooled judge session added. That judge uses the path that the router tries here, with the precision judge's tools, so it is unlikely to need a hashed edit.

**Why the pooled judge is in PR 3.** The engineer decided it (row 57). Row 38 gives the size that led to the question. The router and the recall judge already try the hashed files live. The pooled judge then lands with the passes, controls and reconciliation that define it.

**While #1114's baseline campaign runs,** PR 3 can be built under three rules:

- Build it in the worktree that 2c's session makes before it posts the release. If that worktree does not exist when the campaign starts, PR 3 waits until the campaign has ended.
- Do not pull or check out anything in the checkout that the installed configuration resolves into.
- Do not screen a case before the campaign has ended.

The first two come from the bench's operating rule, which bars a new worktree and a changed configuration checkout during a campaign. The third costs no time, because registration waits for that campaign's report anyway.

The engineer chose to cut the run half first, and left the order of the PRs after PR 3 to this design (rows 1 and 31). Two rules fix that order:

- **The scoring, verdict and report code is on `main` before any case is screened.** Otherwise a rule could change once the cases are known. So PR 3 cannot hold the case list. If it did, it would also have to stay open until #1114's baseline is published.
- **The case list is on `main` before the first campaign run.** Otherwise the list could change once results are known. So PR 5 cannot hold it either.

The bench does not force the second rule, because a bench campaign may run from an unmerged commit (row 33). This study adds it for three reasons:

- Issue #1712 asks for the case set to be pre-registered, and for the pre-registered plan to be merged (row 35).
- PRs land on `main` as squash commits (row 34). A registration commit on the report's branch would never reach `main`, so a later reader could not check the report against it there.
- The merge puts the case list in front of the engineer before the largest spend.

**What the extra PRs cost.** PR 4 costs one more review and merge of a single data file, with no code, no smoke and no plan of its own. PR 5 adds nothing beyond that, because the report exists only after the campaign, and so after PR 4.

### Alternatives set aside

- **An `answer_parser` field on the hashed `JudgeRunContext`.** It would give a bad answer the bench's retry. The header line already carries the study's answers through the unchanged bench (row 59), and the study needs its own check after each session anyway, for refusals. The edit would also use the last lines that `adjudicate.py` has under its size limit.
- **Calling `execute_judge_run` directly.** It would copy the retry and clean-up that the smoke has to exercise.
- **Adding the dispatcher flags in `runner.py`.** It edits a hashed file for something the `launch` argument already allows.
- **Having `launch` alter the stream of a refused session,** so that the bench itself records the run as missing. The record would then give a false reason.
- **A Python package for the study.** The bench's file hash cannot follow a package import, so the boundary test would need an edit to `analysis.py`. Flat modules need none.
- **Three routing draws per case.** They cost three router sessions, need rules for differing questions and lanes, and add no case.
- **Pooling all runs and computing every subset of generic runs.** It lowers the noise of arm C but not of arm A, and it needs arithmetic for unequal counts that one-to-one pairing avoids.
- **Matching routing to a real dispatch by running `/code-review` itself.** It dispatches reviewers inside its own session, which the bench's one-dispatch rule refuses.
- **Routing by file type in code.** The skill says to route by what a change does and never by file type, so the code would measure a different router.
- **Using `defects.json` as the case set, or as one source of cases.** None of the changes that its 24 records name is on `main`'s first-parent history (row 66), which is the only place cases may come from. All 24 were also found by a later review round, after an earlier round had missed them. Those two facts push in opposite directions, so this plan claims no direction for the bias.
- **A t interval on the mean swap loss.** At 0.005 one-sided, a loss that is 0 or 1 per case and truly averages 0.20 would pass as below 0.20 in 3.3% of campaigns at 24 cases and 1.2% at 60 (row 49). It also has no width when every case has the same loss.
- **Resuming a smoke.** It would need a rule for which blocks survive a code change, and nothing else in PR 2 needs one.
- **Descriptions in the registered case list.** They would need a redaction check of their own. A digest fixes them just as well, because running, judging and analysis each compare it.
- **Putting the paths and question in the system prompt.** They come from a model that read untrusted text. A data file keeps them apart from instructions.
- **Moving only the recall judge out of PR 2.** It is about 150 lines, and the code is about 2,300 over the stop.
- **Making all three branches in 2a's worktree,** so that the uncommitted files never move. `/ready-for-review` refuses a tree with an uncommitted file (row 89), so 2a's PR could not open while 2b's and 2c's files were there. 2a's checks would also read those files.
- **Copying the uncommitted files to a directory outside the checkout.** The copy would need a comparison of its own and a recorded place. A commit gives both, and also the difference that "Filling a branch" applies.
- **Merging the branch below into a branch that starts at `main`'s tip.** Newer commits on `main` would then count as the stacked PR's own changes.
- **Rebasing a stacked branch after the PR below it merges,** with `git rebase --onto`. It gives the PR the same diff as a merge does, and it needs a force-push.
- **Smoking 2c before 2a and 2b merge.** A review fix to a smoked file in either one would void the pass, and the engineer would have to approve the spend again.
- **One PR for the case list and the report,** with the list's digest posted on #1712 before the campaign. It saves one merge. A digest shows that the list did not change, but nobody could read or question the list until the results were in.

### Items PR 1 left to this plan

| Item | Decision |
|---|---|
| Answer parser for a new judge kind | Not needed. A header line carries the router's and the pooled judge's answers through the bench, and the study parses them. |
| Wider or null `lens` | Not changed. The study keeps owners in its own records. |
| Tool restriction on the dispatcher | Added by the study's `launch` function. The bench's own runs keep their command. |
| Closure resolver for packages | Not needed with flat modules. |
| Rerun of a block that lost one reviewer | Done in PR 3 by the rerun pass. It needs no bench edit, because the study catches the error that a fully lost block raises. |
| Printed count of `ok` runs without usage | `routed-smoke` prints each such run and its cause. #1114's own output stays as it is. |
| Directory check in `run_judge_and_clean_up` | Added, because PR 2 brings its first new caller. |

### Answers to the earlier findings

No finding is declined, and all five of round 3's blocking findings are met. A PR number says where the answer lands, and 2 covers 2a, 2b and 2c. "Settled" means PR 1 (#1769) settled it, and this plan does not reopen it. Section names refer to this Approach.

**Round 3, `ciso-reviewer`:**

| Finding | Answer | PR |
|---|---|---|
| R1 (blocking) | "Registration": every command refuses unregistered inputs, saved descriptions, owners and router answers included. The report lists each commit that changed the case file or the study's code. Answers are keyed by everything the session was given. Deny tests cover a changed reviewer source and a changed margin, and a test changes verdict code after registration and expects the report to name it. | 3 |
| R2 | No text from a study session is committed. A top-level session that read outside its directory is refused. A test checks the report's contents. | 2, 3 |
| R3 | "Publication" names who commits each file. The short-hash rule keeps every commit scan running on both. No question or description is in either. | 3–5 |
| R4 | "Cases": first-parent history only, refusals counted, object checks kept. The dispatcher is launched with only its dispatch tool, or with that and three read tools if the smoke shows that it must. | 2, 3 |
| R5 | Every untrusted span is fenced. Two seeded controls do not depend on agreement. The report states the limit. | 2, 3, 5 |
| R6 | Tools, directory and output contract are set and tested per session kind, and each session's offered tools are checked. The router's parser bounds its list, names, paths and question. | 2, 3 |
| R7 | The smoke change is committed code, and the command refuses uncommitted edits. | 2 |
| R8 | Reviewer text comes from the source commit, so the registration commit still runs after a later edit. | 2, 3 |
| R9 | Settled. | – |
| R10 | Records from two configuration directories are refused without naming them. The report states its scope. | 3, 5 |

**Round 3, `staff-product-engineer`:**

| Finding | Answer | PR |
|---|---|---|
| R1 (blocking) | "Verdicts", joint loss: it covers removed and swapped reviewers together, and withdraws verdicts that do not hold together. A test uses two redundant reviewers. | 3 |
| R2 (blocking) | "Cases": verdicts use in-domain cases only, by rules fixed before screening. A domain this repository lacks is untested. | 3 |
| R3, R12, R14 | Settled. | – |
| R4 | "Publication", per owner and arm: recall, precision, owned count, floor and the share with no agreed owner. The screen names a known defect's owner, and the pooled judge names a finding's. Product and data are stated as untested owners. | 3, 5 |
| R5 | "Publication", per reviewer, tested or not. It includes what arm A loses without the reviewer and after the swap, and the problems only it found. Cost is a ratio, because the publication rules bar dollar figures. | 3, 5 |
| R6 | "Verdicts": each margin has a reason, the engineer sets it, and cost per dispatch is beside it. A per-reviewer interval always has a width, because it is exact. | 3 |
| R7 | "Verdicts": one governing problem set and first-match order, with an overlap test. One routing draw leaves one question. | 3 |
| R8 | "Judging": reconciliation rules and the kappa floor are fixed before screening. | 3 |
| R9 | "Routing": lanes are applied, and the router is checked against real decisions before screening. | 2, 3 |
| R10 | "Reviewers": the table of remaining differences and their direction. | 2 |
| R11 | "Registration" waits for the baseline or asks the engineer, and says how #1115 is handled. The report names versions. | 3–5 |
| R13 | "Publication": one account, stated. The #1711 comparison is included. | 5 |

**Round 3, `staff-sdet`:**

| Finding | Answer | PR |
|---|---|---|
| R1 (blocking) | A test over all nine real files asserts that no other output instruction is left. Rejected output has one meaning, and it is counted per arm. | 2, 3 |
| R2 (blocking) | "Judging": rules for groups, labels and owners, a printed grouping agreement and its consequence, and both seeded controls. | 3 |
| R3 | "Lost runs": a drop rule for each session kind and counts per arm. Tests cover fewer runs than N, no runs and one missing pass. | 3 |
| R4 | One routing draw gives one denominator: the cases that count for the reviewer. A test sits on each side of the margin. | 3 |
| R5 | The solo share's exact interval gives the floor of 24, tested at 23 and 24. The swap share uses the same exact interval, so neither can have no width. | 3 |
| R6 | No verdict has a one-sided veto except the stated `ciso-reviewer` asymmetry. "Solo problem" is defined. | 3 |
| R7 | First-match order and one governing set, with an overlap test. | 3 |
| R8 | "Biases" lists it. The claim that a result for arm A is conservative is withdrawn. | 5 |
| R9 | One dispatch is one run. A test covers a reviewer dispatched twice. | 2 |
| R10 | The screen's keep rates on confirmed records and on non-defects. Detectability is a listed bias. | 3, 5 |
| R11 | Registered digests cover every prompt input and all code, and a mismatch names the file. | 3 |
| R12, R16, R17 | Settled. | – |
| R13 | The parser contract is stated. The study's parsers run on a finished session, so one that raises aborts no session in flight. | 2 |
| R14 | The boundary test seeds a violation in each import form. | 2 |
| R15 | Reviewer names and `.bench/` paths never reach a judge, except a name inside a file path. A test covers the recall judge here and the pooled judge in PR 3. Owner tilt is a listed bias. | 2, 3, 5 |

**Round 3, `staff-backend-engineer`:**

| Finding | Answer | PR |
|---|---|---|
| R1 | The screen writes the description, and an empty one is refused. The smoke change carries its own. | 2, 3 |
| R2 | One rule for no findings and one for rejected output, in every arm. | 2 |
| R3 | The in-memory record's `lens` is a placeholder that no reused path reads. Real owners, null ones included, are kept apart. | 2 |
| R4, R5, R8 | Settled. | – |
| R6 | The first environment reading is saved and compared at every call. A mismatch refuses until the engineer agrees to a new reading. | 3 |
| R7 | "Judging": the unit is the finding, with rules for groups, owners and a missing pass. | 3 |
| R9 | "Biases" states what `mine-szz` skips and what follows. | 5 |
| R10 | Counts by arm and reason. | 3 |
| R11 | "Arms and runs" defines N = 0. | 3 |
| R12 | One routing draw, so there is one question. | 2 |
| R13 | A retried run's usage is the sum over its attempts, those of the rerun pass included, or missing. The report says so. | 3, 5 |

**Round 3, `staff-platform-engineer` and `comment-discipline-reviewer`:**

| Finding | Answer | PR |
|---|---|---|
| platform R1 | Running, judging and analysis accept a later commit that changes only code, and the report names each changed file. The run command treats it as a new reading. | 3 |
| platform R2 | The registered source commit names the routing that is measured. A skill edit during registration changes nothing. | 3, 4 |
| platform R3 | Streams, transcripts and records are saved outside the worktree. Accepted answers are saved too. A failed session is never an answer. Repeated failures stop the command. The rerun pass recovers a case. | 2 for the first, 3 for the rest |
| platform R4 | No launch without `--launch`, with a test that nothing is launched. Screening also prints the campaign estimate. | 2, 3 |
| platform R5 | The saved environment, distinct readings listed in the report, and the README's operating rules. | 3, 5 |
| platform R6 | Fetches run one commit at a time. Survivors are reported before the spend question. | 3 |
| platform R7 | Every prompt input is registered, and a refusal names one that differs. The report names each changed code file. | 3 |
| platform R8, R9, R11 | Settled. | – |
| platform R10 | Counts show retries, and recall sessions follow the number of defects. | 3 |
| comment-discipline R1–R10 | These concern the earlier draft's prose. This plan puts instructions first, keeps one fact per sentence and lists parallel items. | 2 |

**Round 4:**

| Finding | Answer | PR |
|---|---|---|
| ciso R1, R4 | Settled. | – |
| ciso R2 | Round 3's ciso R1, R2, R3, R5 and R6 are answered against their full text above. | 2–5 |
| ciso R3 | The directory check, with a deny test. | 2 |
| product R1 (labelled blocking there) | Joint loss covers swaps, problems counted are valid ones, and agreement has a floor. The owner figures, router check and versions are included, all fixed before screening. | 3, 5 |
| product R2 | Strata, one shared format, named biases, untested list, margins, intervals, cost per reviewer and two spend approvals. | 2–5 |
| product R3 | Nothing is declined, and the issue and publication rules are followed. | – |
| product R4, R5, R6, R8 | Settled. | – |
| product R7 | Cost is a ratio to arm B from the six recorded values, never from the stream's own cost field. | 5 |
| sdet R1–R7, R9 | Settled. | – |
| sdet R8 | Each test and clause it lists is under round 3's sdet rows above. | 2, 3, 5 |
| backend R1–R4, platform R1–R6 | Settled. | – |
| comment-discipline R1, R2 | One requirement per item, throughout. | 2 |

### Assumption ledger

**Root:** `/code-review` pays for a routed fan-out of specialists, nothing measures whether they find more real defects than generic reviewers would, and #1114 cannot freeze until the instrument that would measure it has passed a smoke run.

**Givens:**

- G1. Every session bills the owner's account, so cost scales with the number of sessions. Reason: the vendor owns billing.
- G2. Which events a headless stream carries, and what `--tools` does to a subagent, is set by the CLI. Reason: the vendor owns it.
- G3. No change merged after the reviewers existed is untouched by routed review. Reason: history cannot be rerun.
- G4. #1114's baseline must be published before the campaign. Reason: issue #1712 lists it as a blocker, and #1114 owns it.

**Rows.** In rows 1 to 75, "this PR" means PR 2 as a whole.

1. The earlier single PR is cut with the run half first. `[engineer-verified: "Run half first (Recommended)"]` anchors: root
2. The campaign's size is this design's to set. `[engineer-verified: "Let the architect decide"]` anchors: root
3. The run half is what a smoke run needs. The PR after it holds selection, scoring and verdict rules, and merges before any case is screened. This was the option's description, which the engineer did not write. `[unverified]` anchors: row1
4. Extending the bench is the default, arm A's routing is this design's choice, and no step may need the engineer to review findings one by one. `[verified: .claude/plans/routed-vs-generic-reviewer-bench.md rows 1, 2 and 3]` anchors: root
5. The pooled measure and its judge stay in the study. `[verified: .claude/plans/routed-vs-generic-reviewer-bench.md rows 23 and 32]` anchors: root
6. #1114's freeze waits for the study's smoke, on hashed files that are on `main`. The hold and its release are comments on #1114, and the hold comment is posted. `[verified: .claude/plans/routed-vs-generic-reviewer-bench.md rows 31, 40 and 59; gh issue view 1114 --comments]` anchors: root
7. The record this plan answers is the thirteen local files, all read for it. The output-token comparison is required. `[verified: .claude/plans/routed-vs-generic-reviewer-bench.md rows 39 and 76]` anchors: root
8. `launch` can be passed into `run_campaign`, and it receives the full command and the run's own fixture directory. The study's flags and saved streams therefore need no hashed edit. `[verified: evals/review_bench/runner.py:1674, 1930, 1962]` anchors: row6
9. Any judge other than recall is parsed as a precision answer today, so the pooled judge and the router need the parser edit. `[verified: evals/review_bench/adjudicate.py:664-671]` anchors: row5 — superseded by row59: that the two need the parser edit
10. `run_judge_and_clean_up` deletes its fixture directory with no check. The run store's sweep already refuses anything but a real `review-bench-` directory under the temporary directory. `[verified: evals/review_bench/adjudicate.py:705-713; evals/review_bench/runner.py:1521-1536]` anchors: row6
11. `adjudicate.py` has 994 lines and no row in the size table, so it can grow by six. `[verified: wc -l; code-file-size-exceptions.toml]` anchors: row9, row10
12. The closure walk starts from the runner, judge and analysis modules and resolves `review_bench.<name>` only to a flat file. A `routed_*.py` file is hashed only if one of those three reaches it. `[verified: evals/review_bench/analysis.py:964-1035]` anchors: row6
13. In `runner.py` only `preflight_defects` and `build_defect_fixture_spec` read a defect's lens, and the study calls neither. The fixture builder uses the three commits alone. `[verified: evals/review_bench/runner.py:2035, 2089, 2097; evals/review_bench/fixture_repo.py]` anchors: row4
14. All nine reviewer files ask for output outside `## Output format`. One of them, `comment-discipline-reviewer.md`, gained another such passage on `main` after this branch was cut. `[verified: grep over claude/.claude/agents; git diff 50579de2 origin/main]` anchors: root
15. `read_run_records` keeps the later record of one run, so a rerun can append to the same file. `[verified: evals/review_bench/runner.py:389-408]` anchors: row4
16. `run_campaign` marks a block complete even when some of its runs are missing, so a lost run is not retried by resuming. `[verified: evals/review_bench/runner.py:1967-1975]` anchors: row15
17. `code-review/SKILL.md` is over 100,000 bytes, so one Read call cannot return it whole. `[verified: wc -c; claude-skills/skills/code-review/REFERENCES.md § "Read-tool per-call token cap"]` anchors: row4
18. The repository tracks no `.tsx`, `.jsx`, `.ts`, `.js`, `.css`, `.html`, `.vue`, `.sql` or `.ipynb` file. `[verified: git ls-files]` anchors: root
19. All 24 records in `defects.json` have the source `review-round`. `[verified: grep of evals/review_bench/defects.json]` anchors: root
20. `mine-szz` gave 198 confident single-introducer candidates from 126 introducing commits. This planning run's session counted them, and this design did not recount them. So 60 cases need about half of them to pass the screen. `[unverified]` anchors: row2
21. With no solo problem in n cases, the exact one-sided upper limit at 0.005 is 1 − 0.005^(1/n). It first falls below 0.20 at n = 24. The table under "Verdicts" gives the same exact limits for 24, 40 and 60 cases. `[verified: binomial tail sums computed for this plan]` anchors: row2
22. The mean number of dispatches per case is 4 to 5. The check against real routing measures it before any spend question. `[unverified]` anchors: row2 — superseded by row56: that the measurement comes before any spend question
23. The margins, the 10% limit on dropped cases, the cap of 2,000 changed lines and the overlap floor of 0.7 are proposals. The engineer sets them before screening. The 500-character question limit and the stop after three failed sessions are this design's own choices, with no measurement behind them. `[unverified]` anchors: row2
24. `--tools Agent` on the dispatcher leaves the dispatched reviewer its own tools. `[unverified]` The smoke's second session settles it. anchors: row8 — superseded by row55: that one session settles it
25. A headless stream carries the reviewer's own final counts, or a total that includes them. `[unverified]` The captured dispatch stream in `evals/fixtures/` carries neither. The smoke settles it. anchors: row7
26. A run's fixture directory is its own when each dispatch is its own arm name, so each run can have its own data file. `[verified: evals/review_bench/runner.py:1766-1778, 1818]` anchors: row8
27. The commit gate refuses 32 or more hex characters in a row and accepts four groups of 16. `[verified: claude/.claude/hooks/_lib.sh:5183; docs/private-project-redaction.md:70, 517]` anchors: root
28. The environment check accepts a stored reading, so a saved first reading can be compared across calls with no bench edit. `[verified: evals/review_bench/runner.py:1379-1386]` anchors: row6
29. Registration and the report are PRs 4 and 5, in that order. The engineer has not decided this. `[unverified]` anchors: row1 — superseded by row31: that the choice still waits for the engineer
30. The fixed review prompt ends by asking for "your inline output format", so the shared section must carry those words. `[verified: evals/review_bench/runner.py:133-140]` anchors: row14
31. The order of the PRs after PR 3 is this design's to set. `[engineer-verified: "Ask the architect"]` anchors: root
32. This design keeps the order that row 29 gives, for the reasons under "Order of the PRs". The engineer has not named this order themselves. `[unverified]` anchors: row3, row31, row33, row34, row35
33. The bench's operating rule holds its checkout still from `freeze` through the last `judge` run, and does not ask for a commit on `main`. Running from `main` is therefore this design's own rule. `[verified: evals/README.md:1184-1193]` anchors: row31
34. PRs land on `main` as squash commits. Each of the 12 newest commits there has one parent and a PR number. `[verified: git log origin/main --first-parent]` anchors: row31
35. Issue #1712's method asks for the case set to be pre-registered, and its "Done when" list has the pre-registered plan merged. `[verified: round 3's staff-product-engineer file, § "Answers", which goes through the issue line by line]` This design did not open the issue itself. anchors: row31
36. This PR ships at about 1,700 changed lines, over the 400-line threshold. `[engineer-verified: "Ship at about 1,700 (Recommended)"]` anchors: row1 — superseded by row69: the figure of about 1,700
37. The stop at 2,000 changed lines was in that question's text and in the option's description. The engineer wrote neither. `[unverified]` anchors: row36 — superseded by row69: that only the session's own text sets the stop
38. The pooled judge, its agent file and its parser move to PR 3. With them here, this PR would reach about 2,100 changed lines, by the same estimate as the `Projected diff:` line. The engineer has not decided this. `[unverified]` anchors: row3, row9, row37 — superseded by row57: that the engineer has not decided this
39. `run_campaign` skips a block ID that its run store marks complete, and it marks one after any block with an `ok` run. The sweep drops the entries of a completed ID. A block with every run lost raises `SystemicFailureError` after its records are written and its directories removed. `[verified: evals/review_bench/runner.py:1503-1519, 1953-1975]` anchors: row8
40. `execute_run` calls `launch` before it waits for the transcripts, and `launch` is the study's only hook before the clean-up. An exception in a worker sets a process-wide abort flag that is never cleared. `[verified: evals/review_bench/runner.py:424-428, 1674-1690, 1828-1837; evals/measure_subagent_model_resolution.py:677-691]` anchors: row8
41. The live-checkout check covers the paths that the caller passes in `changed_relpaths` and `fix_commit_relpaths`, and any directory that holds one. Any other read outside the fixture is only recorded. `[verified: evals/review_bench/runner.py:897-909, 1219-1262; evals/README.md § "Out-of-session reads"]` anchors: row8 — superseded by row62: that any other read outside the fixture is only recorded
42. Four of the nine reviewer files tell the reviewer to read a skill under `~/.claude/skills/`: backend, frontend, sdet and product. `[verified: grep over claude/.claude/agents]` anchors: row41 — superseded by row79: that only four of the nine files send the reviewer to a skill
43. `.claude/rules/local-bench-data.md` loads when a session reads a file under `evals/`, and it sends the reader to `~/.local/share/review-bench-data/`. `[verified: that file; it loaded in this design's own session on such a read]` anchors: row41
44. A headless stream's first event lists the offered tools and the MCP servers. `[verified: evals/fixtures/no-trigger-typo.jsonl]` That the list is complete is `[unverified]`. anchors: row8 — superseded by row63: that the first event holds the lists
45. A subagent's transcript holds the text of the skills its file preloads. `[verified: grep over this planning session's own subagent transcripts]` That session was interactive, so a headless one is `[unverified]`, and the smoke settles it. anchors: row8
46. Eight of the nine reviewer files declare `effort: xhigh`, and `comment-discipline-reviewer.md` declares `high`. All nine preload `durable-text`. `[verified: grep over claude/.claude/agents]` anchors: root
47. CI checks out the full history, so a test there can read a reviewer file at the source commit. `[verified: .github/workflows/tests.yml:53]` anchors: row14
48. A swap can take away only a reviewer's solo problems, and what the generic run adds never lowers the count. The count can therefore fall only in a case with a solo problem. The chances under "What this size can show" are the binomial chances of staying at or under that table's limits. `[verified: binomial tail sums computed for this plan]` anchors: row21
49. For a swap loss of 0 or 1 per case with true mean 0.20, a one-sided 0.005 t interval falls wholly below 0.20 in 3.3% of samples at 24 cases, 2.9% at 40 and 1.2% at 60. The bench's t interval at 60 cases and 0.0125 one-sided has a half-width of 0.30 standard deviations. `[verified: binomial and t sums computed for this plan]` anchors: row21
50. The CLI's `DISABLE_AUTOUPDATER` environment variable stops its self-update. `[unverified]` PR 3 checks it against the vendor's documentation before the first spend question. anchors: G2
51. `ConfirmedDefect` refuses anything but 40-character commit IDs, a known `source`, an ISO fix date and a bench lens. `[verified: evals/review_bench/defects.py:45-51, 81-89, 184-210]` anchors: row13
52. The bench's precision parser takes a finding's label and quoted opening, and ignores the rest of the line. `[verified: evals/review_bench/adjudicate.py:453-455, 484-495]` anchors: row9
53. The limit of 12 dispatches in a router answer and the draw's 27 cases per reviewer are this design's own choices, with no measurement behind them. `[unverified]` anchors: row2
54. Issue #1115 is open and replaces the full-read rule in the nine reviewer files. This is review round 1's report, by the `staff-product-engineer` reviewer. This design did not open the issue. `[unverified]` anchors: root
55. The smoke settles row 24 over its 11 reviewer runs, by a successful call of each of the three tools. The second session alone may use only one of them. The bench counts a call whether or not it succeeded, so the smoke also reads each call's result. `[verified: evals/review_bench/runner.py:693-717]` anchors: row24 — superseded by row60: that the 11 reviewer runs settle row 24, and that the bench counts every call
56. The router's check needs the engineer's first spend approval, so it cannot come before every spend question. It gives the mean N before the second one, and the draw's saved router answers then give the exact count. This is this design's own order. `[unverified]` anchors: row22
57. The pooled judge moves from this PR to PR 3. `[engineer-verified: "Move to PR 3 (Recommended)"]` anchors: root
58. The question behind row 57 also told the engineer three things that the label does not name. This PR would be about 1,800 changed lines, about 850 of them tests, which is about 100 above row 36's figure. Remove and Swap will mostly not fire for a reviewer that is no better than a generic one. PRs 4 and 5 stay as the case list, then the report. The option's description gave PR 3 the pooled judge, the report command and a repeat of the smoke with one judge session. The engineer wrote none of this. `[unverified]` anchors: row57
59. An answer of one `## Run <id>` header line and JSON below it passes the bench's precision parser with no findings, and the record keeps the whole text. An answer without the header fails. `[verified: parse_precision_answer called for this plan on compact, indented, fenced, empty and pooled-shaped answers; evals/review_bench/adjudicate.py:464-531, 656-676]` anchors: row5, row9
60. The tool check settles row 24, because a reviewer that never needs a tool does not show whether it has it. The bench's own reader drops a Grep or Glob that names no path, and drops a result's error flag, so the study reads the calls itself. `[verified: evals/review_bench/runner.py:661-674, 693-743]` anchors: row55
61. A subagent that holds no Bash can have Grep. On CLI 2.1.358, `comment-discipline-reviewer`, which declares Grep and Glob but not Bash, called Grep successfully in this plan's second review round. The session that wrote this row declares Grep, Glob and Bash, and was offered neither Grep nor Glob. `[verified: that reviewer's transcript; the tools lines of both agent files]` That Bash is the cause, that Glob behaves like Grep and that a headless run behaves alike are `[unverified]`. anchors: row60
62. The bench also fails a run that reads under the configuration directory's `projects/`, or reads a directory that holds it. It records every other read outside the fixture and the run's own session. `[verified: evals/review_bench/runner.py:918-930, 1239-1248]` anchors: row41
63. The offered tools and MCP servers are on the stream's `system` event of subtype `init`, which follows the hook events. The captured stream names the dispatch tool `Task`, and the evals harness accepts `Agent` and `Task`. `[verified: evals/fixtures/no-trigger-typo.jsonl; evals/run_skill_evals.py:89-93]` anchors: row44
64. `run_campaign` appends each record before it returns, and a record names no session. A check that the study makes afterwards therefore needs a record of its own. `[verified: evals/review_bench/runner.py:245-288, 1959-1975]` anchors: row40
65. `run_campaign` launches a run up to twice and has no switch for that, and a rerun pass is a second call. One reviewer run can therefore launch four times. `[verified: evals/review_bench/runner.py:98, 1751-1759, 1926-1932]` anchors: row15, row16
66. The 24 records in `defects.json` name seven changes, and none of the seven is on `main`'s first-parent history. `[verified: the records' head_commit values against git log origin/main --first-parent]` anchors: row19
67. This PR's smoke releases #1114's hold, although it does not run the pooled judge. `[engineer-verified: "Release after PR 2 (Recommended)"]` anchors: root
68. The question behind row 67 quoted the comment on #1114, by which the hold ends when "the study's instrument, meaning the code that will run the study, passes its own smoke run". The option's description added two things. The release text says that the pooled judge is not covered, and a hashed edit that PR 3 turns out to need would wait until #1114's campaign ends. The engineer wrote none of this. That such an edit also waits for #1114's report, and the rule for #1115's arm, are this design's own. `[unverified]` anchors: row67
69. A projected size of about 1,800 changed lines, which the fixes from the second review round may raise, is accepted for this PR. The stop at 2,000 changed lines stays. `[engineer-verified: "Accept, keep 2,000 stop (Recommended)"]` anchors: row36, row57 — superseded by row76: the size of about 1,800, and that it ships as one PR
70. On a stowed install, a skill under `~/.claude/skills/` resolves into a checkout of this repository. The bench fails a run that reads a live checkout's copy of a file that the case's commits changed. `[verified: evals/review_bench/runner.py:884-908, 1239-1243, 1311-1324]` anchors: row42 — superseded by row72: that the bench covers every commit of the case without being given their files
71. With no rejected output among n, the one-sided 95% upper limit on the rate is 1 − 0.05^(1/n), which is 24% for 11 and 13% for 22. `[verified: computed for this plan]` That PR 3's smoke allows no rejected output, and that the campaign stops after 10 cases when more than one is dropped, are this design's own choices. `[unverified]` anchors: row23
72. The bench checks reads against the files that its caller passes in `changed_relpaths` and `fix_commit_relpaths`. Its own builder fills the second from one fix commit. The field is a tuple of paths, so the study can pass the files of several fix commits with no hashed edit. `[verified: evals/review_bench/runner.py:1230-1243, 1776-1778, 2077]` anchors: row70
73. Every failure reason that the bench records is a named constant, and text that varies goes into `missing_detail`. A reason that comes from the bench can therefore be published as it stands. `[verified: evals/review_bench/runner.py:213-241, 278-279, 960-1270, 1685-1689; evals/review_bench/adjudicate.py:572-586, 614-619, 673-675]` anchors: row64
74. The estimate of about 2,020 changed lines, about 20 over the stop, does not change this PR by itself. The real diff is measured before any smoke spend, and what to do about its size is decided then. `[engineer-verified: "Measure and decide then (Recommended)"]` anchors: row69
75. The option's description for row 74 added three things. This PR's contents and the stop of 2,000 stay as they are. A measured diff over the stop goes back to the engineer. The recall judge, about 150 lines, is then the first part to move. The engineer wrote none of this. `[unverified]` anchors: row74 — superseded by row76: that PR 2 stays one PR, and that the recall judge is the first part to move
76. PR 2 measured 4,317 changed lines against the stop of 2,000, and ships as three stacked PRs. `[engineer-verified: "Three stacked PRs (Recommended)"]` anchors: root
77. The option's description for row 76 gave the contents of the three, sizes of about 1,500, 1,700 and 1,150, and the smoke and #1114's release to the third. The engineer wrote none of this. The release still follows PR 2, as row 67 says, because 2c completes it. That each of the three has its own stop at 2,000, and that the smoke waits for 2a and 2b to merge, are this design's own. `[unverified]` anchors: row67, row69, row76
78. The uncommitted code holds 4,317 changed lines: 1,503 in 2a, 1,666 in 2b and 1,148 in 2c, by the split under "Critical files". `[verified: git diff --numstat and wc -l over the worktree]` anchors: row76
79. A fifth reviewer file, `comment-discipline-reviewer.md`, sends the reviewer to `ai-instruction-and-memory-files/SKILL.md`, a path that starts at the skill's own directory name. The nine files name five skills by path in all. `[verified: git grep for SKILL.md over the nine files at 2c5b4d384c458e54; claude/.claude/agents/comment-discipline-reviewer.md:55]` anchors: row42
80. A reviewer's read of that fifth skill is excused too. `[engineer-verified: "Add it (Recommended)"]` anchors: root
81. The key `branch.<branch>.gh-merge-base` names a branch's stack base. The size gate and the review scripts measure against that base as `origin` holds it, so the branch below is pushed first. `/ready-for-review` takes the value only from the engineer's words, and the scripts leave a stale key to the engineer. `[verified: claude/.claude/hooks/require-diff-size-prompt.sh:55-58; claude-skills/skills/ready-for-review/SKILL.md:52-55; claude/.claude/hooks/_lib.sh:1479]` anchors: row76
82. `git-feature-branch-sync/SKILL.md` § "Merge-required conditions" rules out a rebase while another branch is stacked on this one. `[verified: that section]` After a squash merge, `main` and the branch above hold the same text from the merged PR, so few conflicts are expected. `[unverified]` anchors: row34, row76
83. The option's description for row 80 added that a case which changes the fifth skill is left out. The engineer did not write that. It follows from the rule under "Cases". `[unverified]` anchors: row80
84. Which of the two skills that `staff-sdet.md` points to without a path are excused, `test-evaluation` and `code-review`, is this design's to set. `[engineer-verified: "Ask the architect"]` anchors: root
85. This design excuses `test-evaluation` alone. The rule under "Cases", with the five skills of row 79, leaves out 14 of the 126 introducing commits in row 20. Adding `test-evaluation` leaves out no more, and adding `code-review` would leave out six more. `[verified: the files that each candidate's commits changed, counted over the miner's saved list]` anchors: row20, row79, row84
86. The nine files name two more of the repository's skills without a path. All nine preload one, `durable-text`, so its text is already in the session. The other, `pr-description`, is named only as the owner of prose that is out of scope. `[verified: search of the nine files at 2c5b4d384c458e54 for each skill's name]` anchors: row79
87. `worktree-ensure.sh` makes a branch only at the fetched tip of `main`, and refuses a name that is already a local branch without a worktree. The lower tip can therefore be set only after the script has run. `git reset --keep` stops rather than lose a local change. `[verified: claude/.claude/scripts/worktree-ensure.sh:182-186, 203-214; git-reset(1)]` anchors: row76, row81
88. A stash entry is a commit whose first parent is the `HEAD` it was made on, and `--include-untracked` adds the untracked files. All worktrees share one stash list. The branch clean-up script leaves a branch alone when no merged PR has its name and `main` does not hold its commit. The worktree gate allows a git write inside a linked worktree. `[verified: git-stash(1); claude-skills/skills/branch-management/SKILL.md:156-158; claude/.claude/scripts/cleanup-merged-branches.sh:16; claude/.claude/hooks/require-worktree-for-git-writes.sh:28-38]` anchors: row78
89. `/ready-for-review` requires a tree with no uncommitted and no untracked file. `[verified: claude-skills/skills/ready-for-review/SKILL.md:43]` anchors: row76

## Critical files

None of these files is stowed onto a contributor's machine. Each heading or entry names its PR.

**Hashed files (2a):**

- `evals/review_bench/adjudicate.py`: the directory check in `run_judge_and_clean_up`. The file must stay at or under 1,000 lines. If it does not, stop and report. Do not trim comments or join lines to make it fit.
- `evals/review_bench/runner.py`: move the sweep's directory rule into one function that `RunStore` and `run_judge_and_clean_up` both call.

**New modules:**

- `evals/review_bench/routed_protocol.py` (2a)
- `evals/review_bench/routed_reviewers.py` (2a). `named_skill_names` still has to match a skill path that starts at the skill's own directory name, and to return `test-evaluation` too.
- `evals/review_bench/routed_judging.py` (2b)
- `evals/review_bench/routed_run.py` (2b)
- `evals/review_bench/routed_smoke.py` (2c)

**New agent files (2a),** each declaring only the tools its session holds:

- `evals/review_bench/routed_agents/generic-reviewer.md`: the generic body, without the shared output section, which the renderer appends to all ten.
- `evals/review_bench/routed_agents/bench-router.md`: the router's instructions and answer form. It tells the router to read its data file to the last line. The renderer appends the extracted skill sections.

**Command and docs (2c, and the size table in 2a too):**

- `evals/run_review_bench.py`: the `routed-smoke` subcommand, with `--launch` as its only option. It restricts the data directory to its owner with `_restrict_local_dir_to_owner`, then calls `routed_smoke.py`, which holds the body. Imports stay lazy as in the other subcommands.
- `evals/README.md`: a short section. It says:
  - what the study is and how to run `routed-smoke`;
  - where its data goes and when it is deleted;
  - what the dispatcher is offered, and that the check reads the offered tools from the session's own stream and can show no more than that stream lists;
  - in the section on frozen conditions, that `routed_*.py` files are outside the freeze and must not be imported by the bench's own modules.
- `code-file-size-exceptions.toml`: new ceilings for the files that grow past theirs. In 2a they are `runner.py`, `test_review_bench_adjudicate.py` and `test_review_bench_analysis.py`. In 2c they are `run_review_bench.py` and `test_review_bench_cli.py`.

**Tests:**

- `evals/test_routed_protocol.py` and `evals/test_routed_reviewers.py` (new, 2a), `evals/test_routed_judging.py` and `evals/test_routed_run.py` (new, 2b), and `evals/test_routed_smoke.py` (new, 2c).
- `evals/test_review_bench_adjudicate.py` (2a): cases for the directory check. An existing case whose fixture directory breaks the new rule moves to one that meets it.
- `evals/test_review_bench_analysis.py` (2a): the closure boundary.
- `evals/test_review_bench_cli.py` (2c): the new subcommand.
- `evals/review_bench_test_helpers.py`: any builder that two of the new test files share. 2a adds `ROUTED_REVIEWER_NAMES` alone. 2b adds the rest, the fake sessions' tool-check parts included, which only 2c's tests use.

**Reuse, not reimplement:**

- `arms.render_bench_agent` and `arms.ARM_TOOLS`.
- `runner.run_campaign`, `RunStore`, `EnvironmentReference`, `count_outcomes`, `wait_for_session_flush`, `session_store_dir_for` and `default_live_checkout_roots`.
- `runner.extract_tool_results`, for the text that a session's Read calls returned. The tool check and any check that needs a failed call read the transcript themselves (row 60).
- The run record's `out_of_session_paths`, for the check on reads outside a session's own directory.
- `runner.append_run_records` and `read_run_records`, for the settled file.
- `run_skill_evals.DISPATCH_TOOL_NAMES`, for the two names of the dispatch tool.
- `analysis.compute_harness_closure`, for the smoked files.
- `fixture_repo.build_defect_fixture`, `path_is_added`, and `fix_commit_paths`, called once for each fix commit of a case.
- `defects.escape_for_terminal`, for every printed string that a session wrote.
- `adjudicate.run_judge_and_clean_up`, `install_recall_judge_fixture`, `changed_relpaths_for` and the fence helpers.
- `msmr.subagent_dir_for_session`.
- `evals/fixtures/no-trigger-typo.jsonl`, whose stream holds real hook, `init` and `message_delta` events, for the tests of the stream reader.

**Dispatch split.** The code of all three PRs is written and uncommitted in 2a's worktree. One small `code-writer` dispatch is left for each PR, on that PR's branch once its files are in:

- 2a: the fifth skill and `test-evaluation`, in `routed_reviewers.py` and `test_routed_reviewers.py`.
- 2b: the case of an accepted skill read, in `test_routed_run.py`, and the skill that it reads, in `review_bench_test_helpers.py`.
- 2c: the case of two accepted skill reads in a whole smoke, in `test_routed_smoke.py`.

The check for each PR is below. 2c's runs the tests of all three, because a fix that the smoke calls for lands in 2c, whichever PR brought the file:

- 2a: `scripts/venv-run.sh pytest evals/test_routed_protocol.py evals/test_routed_reviewers.py evals/test_review_bench_adjudicate.py evals/test_review_bench_runner.py evals/test_review_bench_analysis.py claude/.claude/tests/test_code_file_size.py -n 2`.
- 2b: `scripts/venv-run.sh pytest evals/test_routed_judging.py evals/test_routed_run.py claude/.claude/tests/test_code_file_size.py -n 2`.
- 2c: `scripts/venv-run.sh pytest evals/test_routed_protocol.py evals/test_routed_reviewers.py evals/test_routed_judging.py evals/test_routed_run.py evals/test_routed_smoke.py evals/test_review_bench_adjudicate.py evals/test_review_bench_runner.py evals/test_review_bench_analysis.py evals/test_review_bench_cli.py claude/.claude/tests/test_code_file_size.py -n 2`.

Projected diff: about 4,350 changed lines in all: about 1,510 in 2a, 1,670 in 2b and 1,170 in 2c. These are measured on the written code (row 78), with a few lines added for the three dispatches above. Fixes from review can raise them. The stop at 2,000 changed lines holds for each PR, and session step 6 measures against it.

## Verification

**Automated:**

```bash
scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py
scripts/venv-run.sh ruff check claude/.claude/ claude-skills/ plugins/ evals/
```

No test launches `claude`. Each fake `launch` records the commands it was given. Each group names the PR that its cases ship with.

Hashed edit (2a):

- The existing recall, precision and sweep cases pass, changed only where a case's fixture directory breaks the new rule.
- `run_judge_and_clean_up` refuses each of these before any launch, and the directory is still there afterwards:
  - a directory outside the temporary directory;
  - a directory without the prefix;
  - a symlink with the prefix;
  - a directory with the prefix one level too deep.
- The harness closure holds no `routed_` module. In a synthetic tree, the same check fails when the runner holds `from review_bench import routed_x`, and again when it holds `import review_bench.routed_x`.

Protocol (2a):

- The finding parser accepts one finding and several, with each of these:
  - a preamble, closing prose or a code fence around them;
  - a heading of another level, with a number or with a title, whose text stays in `Problem`;
  - a decorated label such as `**Location:**`;
  - a `Location` with a range or two places.
- It keeps the whole text of a field that holds a blank line, two paragraphs, or a code block with a blank line and a `#` line.
- It returns both findings when the first has an unpaired code fence before its `Consequence` and the second has a code block before its own.
- In a code block inside `Problem`, a finding heading or a `NO FINDINGS` line gets the output rejected, and a `Consequence:` line ends `Problem` there.
- A section heading `Findings` starts no finding.
- It returns zero findings for `NO FINDINGS` with and without surrounding markdown, and after the same preamble.
- It rejects each of these: empty text, prose with neither a finding nor `NO FINDINGS`, a finding that lacks one of the three fields or leaves one empty, one complete finding beside an incomplete one, and `NO FINDINGS` beside a finding.
- Two findings, one with a blank line inside a field, come back the same when they are rendered and parsed again.
- The router parser accepts a reviewer listed twice, an empty list, null paths, 12 entries, a question of 500 characters, and a list inside a code fence.
- It accepts a list with a bracketed word in a sentence before it and another after it.
- It refuses 13 entries, an unknown name, a path outside the change, an empty path list, a question of 501 characters, and a question that holds a flagged character, whether a control character or another kind such as a variation selector. It also refuses two lists, and a list cut off after an entry with empty paths.
- The example answer cut from the shared section parses.
- The example answer cut from the router's file passes the bench's `parse_precision_answer` with no findings, and then the router parser. Without its header line, the bench refuses it.

Reviewers (2a), over the nine real files at the source commit:

- No rendered body holds an output instruction outside the shared section. The test spells the forbidden phrases itself and does not read them from the renderer's table.
- Every rendered body ends with the same shared section, whose heading holds "Inline output".
- The path that each of the ten bodies names for its assignment is the path that the fixture builder writes. The builder's half of this ships with 2b.
- The ten frontmatters declare the same model and exactly Read, Grep and Glob. The effort is `xhigh` in all but `comment-discipline-reviewer`.
- The renderer raises in each of these cases:
  - a listed passage or a read clause is absent;
  - a listed passage occurs twice;
  - the file's text differs from its pinned digest, although every listed passage and clause is still there.
- The generic body holds none of the nine names, and no title of an angle from any specialist file. The test first asserts that it found titles in each of the nine files.
- The router body:
  - holds the four named skill sections;
  - holds each one whole, up to its own last line and no further;
  - holds the project's own `code-review` layer.
- The excused skills are exactly `ai-instruction-and-memory-files`, `error-handling`, `feature-flags`, `sql-query-conventions`, `test-conventions` and `test-evaluation`, which the test spells out.
- The router's renderer raises when one of the four headings, or the project layer, is absent.
- Text is read from the source commit, not from an edited working file.

Runs and judges (2b):

- A router answer with one reviewer twice gives two runs with two different data files.
- `comment-discipline-reviewer` gets the whole change and no question, whatever its entry says.
- Each run's fixture holds its own agent file and its own data file. Every fixture directory handed to `run_campaign` meets the shared directory rule.
- An empty router answer gives no specialist run and one generic run.
- A case whose only run is lost twice does not stop the next case.
- A dispatcher command gets the two flags. A judge command does not change.
- A stream and transcripts are saved whole when the transcript reaches disk after the process ends. Two attempts of one run are both kept. A save that fails raises nothing.
- The saved files are still there after the bench's clean-up.
- The recall judge's data file:
  - does not hold a reviewer name or `.bench/` path planted in a finding;
  - holds a location unchanged when a changed file's path contains a reviewer name;
  - does not hold the findings of a rejected or a refused run.
- Text planted in a diff, subject, path, question or finding cannot close its fence.
- A session is refused in each of these cases, each with hook events before its `init` event:
  - its `init` event offers one more built-in tool, or an MCP tool;
  - its stream has no `init` event, or its saved stream is missing;
  - a router or judge read outside its directory;
  - it read only the first page of its data file. The same session is accepted once it reads the rest;
  - a reviewer never read its assignment file, or read only part of it;
  - a reviewer read a file in this campaign's data directory, in another campaign's, or in a checkout's `evals/review_bench/.local/`;
  - a reviewer's Glob covered a directory above its own.
- A dispatcher whose `init` event names the dispatch tool `Task` is accepted, and so is one that names it `Agent`.
- With a skills directory that is a symlink into a live checkout:
  - a reviewer that read an unchanged excused skill is accepted. The case uses a name that is on the real list, and `durable-text` is not;
  - a reviewer that read an excused skill which only the case's second fix commit changed is lost as a live-checkout leak;
  - a reviewer is refused when it read a skill that is not excused, a file in the skills directory's `tests/`, or a path that starts in an excused skill and leads through `..` into the study's data directory.
- Settled records, each read back from disk:
  - a refused run and a rejected run that the raw file holds as `ok` are settled as missing, each with its reason and no findings;
  - for a run that was offered an MCP tool, and for a rejected answer, the reason is one of the constants. The tool's name and any quoted answer text are in the detail alone;
  - `count_outcomes` counts both under those reasons;
  - a run with `NO FINDINGS` stays `ok` and reaches the recall judge as a run with no finding;
  - when a run was settled as lost and then settled again after a rerun, the recall judge gets the later one only;
  - each saved session directory of a run holds its settled record, the first attempt's included.
- The router and the recall judge are each launched with Read alone.
- The stream count is taken from `message_delta` events when they exist, from the result total otherwise, and is absent when the remainder is zero. A stream `assistant` event is never counted.

Smoke command (2c):

- Without `--launch` it prints 14 and 28, and launches nothing.
- With `--launch` and a fake `launch`, a passing smoke starts exactly the router, then the tool check, then the 11 reviewers by name, then the recall judge. It reports every point but the recount as met.
- Two launches in a row use two campaign IDs, and the second starts all 14 sessions. It leaves alone what an interrupted first one left.
- A specialist that the router picked twice gets the first dispatch's paths and question.
- The tool check, for each tool:
  - gives "worked" for a Grep and a Glob that name no path;
  - gives "missing" for a call whose result is an error, and for an answer that names the tool as absent;
  - gives "unsettled" when there is neither a call nor a word about it.
- The saved smoked-file set is exactly the computed harness closure, `bench-judge-recall.md`, and the study's five files that "The smoke run" names. The commit is saved with it.
- It refuses an uncommitted edit under `evals/`, an untracked file there, and an edit to `claude/.claude/scripts/_config_dir.py`. Every file of the harness closure is under one of the two watched directories.
- It stops after a refused or empty router answer, after a tool check in which one tool did not work, and after step 3 when a planned run is lost.
- When the tool check is lost on both attempts, the command still reports its points and raises nothing.
- A reviewer refused only for a read outside its directory, and a reviewer whose output is rejected, each leave point 1 met. A reviewer refused for any other reason does not.
- A recorded path and a refusal detail that each hold a newline and an escape byte are printed on one line, with both characters shown as backslash escapes.
- An existing data directory with wider permissions is tightened to its owner.
- The in-memory record is built from the real smoke constant. An unknown prefix is refused before any launch.
- In a whole smoke, a `comment-discipline-reviewer` run that reads `ai-instruction-and-memory-files` and a `staff-sdet` run that reads `test-evaluation` are each accepted and settled as `ok`. The command itself builds the list of excused skills from the real reviewer files.
- Each pass point is reported as not met by a set of records that breaks only that point, and by a set with one planned session absent.

**Session steps, in order.** Each names its PR.

1. **2a, done.** Merge `origin/main` into the branch before any code is written, because a reviewer file and `code-review/SKILL.md` have changed there since. The source commit is the tip of `origin/main` at that merge, `2c5b4d384c458e54`.
2. **2a, and 2c again before its smoke.** Confirm that `git ls-tree origin/main evals/review_bench/conditions.json` prints nothing, and read the comments on #1114. If #1114 has frozen or the hold has changed, stop and report.
3. **2c, done.** Choose the smoke change. Run `mine-szz` and take the first candidate, in its own order, that meets all of these:
   - the introducing commit is on `main`'s first-parent history;
   - it changes 100 to 500 lines, in at least one source file and one test file;
   - it is not mainly moved code;
   - none of its commits changes an excused skill or a preloaded one;
   - the later fix shows a real defect that a reader of the change could see.

   Write its commits as 16-character prefixes, and write a description from the two public diffs.

   The choice is base `289ccb8386bfac83`, head `939fdc079b0fa3ee` and fix `0cea9b39b62b3adc`, with the defect in `claude/.claude/hooks/require-memory-skill.sh`. None of its commits changes one of the six excused skills or `durable-text`.
4. **2a.** Put the uncommitted work on the split branch, as "Order of the PRs" says. First list the paths that `git status --porcelain --untracked-files=all` prints. Check that the stash entry holds each of them before anything else changes. Then fill 2a's branch, this plan included. Keep the split branch until 2c has merged.
5. **Each PR,** once its files are in. Make its change under "Dispatch split".
6. **Each PR.** Run its check and `/code-review`, and fix what they find. After the last fix, run its check again, make both size checks, and then commit:
   - set each ceiling to its file's length and run `claude/.claude/tests/test_code_file_size.py`;
   - measure the diff against the merge base with the branch below, or with `main` when there is none or it has merged. Leave out `.claude/plans/`. Above 2,000 changed lines, stop and ask the engineer.

   After any later change on that branch, a merge into it included, run its check and make both size checks again.
7. **2a, then 2b.** Open the PR with `/ready-for-review`.
8. **2b, then 2c.** Once the PR below is open, start the branch as "Order of the PRs" says. Ask the engineer to confirm the name of the branch below, and set the stack-base key to it (row 81). Fill the branch from the split branch. Then do steps 5 and 6.
9. **2b, then 2c.** When the PR below has merged into `main`, bring the branch up to date as "Order of the PRs" says. A merge into any other branch does not count, here or in step 10.
10. **2c.** Once 2a and 2b have merged and step 9 is done, repeat step 2. Run 2c's check on the exact commit that will be launched, and go no further while a test fails. Run `routed-smoke` without `--launch`, show the engineer the counts and the budget-cap sum, and ask for the spend. Launch only after they agree. Every later launch comes back to this step.
11. **2c.** Do the recount over every saved reviewer transcript, with `jq`:
    - turns equal the number of distinct `requestId` values;
    - each of the five token totals equals the sum over the last record of each `requestId`.
12. **2c.** Judge the result against the ten points of "The smoke run", and fix any rejected output as that section says. For a point that is not met, fix the cause, go back to step 6, and then ask again at step 10.
13. **2c.** If a later change on this branch touches a smoked file, repeat step 6 and steps 10 to 12 before the PR is marked ready. Once the smoke has passed, open the PR with `/ready-for-review`.
14. **Each PR.** State in its description:
    - in 2a and 2b, that the smoke has not run. In 2c, which points passed and what stays unchecked, with no measured value;
    - in 2b, that it must not merge until its base is `main`, because it would land on 2a's branch;
    - that merging does not release #1114's hold by itself;
    - a link to #1712 without a closing keyword.
15. **After 2c merges,** compare the smoked files with `origin/main` as "The smoke run" says. A repeat from `main` goes through step 10.
16. **After 2c merges,** make PR 3's branch and worktree from `origin/main`, with the `branch-management` skill. Do this before the release, because the release lets #1114 freeze, and no worktree may be added while its campaign runs.
17. **After 2c merges,** write the release for #1114, which says that the smoke did not run the pooled judge. Show the engineer its exact text, and post it once they approve.

Smoke output, the recount and the token comparison stay in the terminal and in the local data directory.

## Out of scope

- Changing routing, or editing or removing a reviewer. A separate issue decides that from the report.
- Everything the order table gives to PRs 3, 4 and 5. This plan settles their design and builds none of it. PR 3 gets its own `/plan-it` run, which starts from this plan. PRs 4 and 5 hold only the study's output, so they need no plan of their own.
- Screening any case, or running the router's check against real decisions. Both wait for PR 3.
- Editing `defects.json`, its schema, the bench's lens set, its `smoke`, `run`, `judge` or `freeze` commands, or its dispatcher's command.
- Drawing cases from other repositories, private or public. Issue #1712 rules it out.
- A human spot check of the pooled judge. The engineer ruled out reviewing findings one by one, and the seeded controls take its place.
- Splitting `runner.py` or `run_review_bench.py`. Both are on the size table's backlog already.
