# Stop the correction-candidates runbook asking the engineer the same questions every run

## Context

The goal is to stop the correction-candidates runbook and the correction-labels skill from asking the engineer questions whose answer does not change between runs.

Ask: "can you also fix the flaw in the skill" — said after the engineer asked "Does the skill prescribe that you ask me those questions every time? Because that's a flaw. That doesn't change". Scope selections: "Redo it smaller (Recommended)" and "Cover it too".

The questions in question sit in `docs/transcript-analysis.md` § "Running on each machine": step 2's output-folder sync and backup exclusion question, step 3's "is the data-file read guard armed" question, and step 5's per-run request for each transcript root's absolute path. `claude-skills/skills/correction-labels/SKILL.md` Step 0 repeats the folder question. An earlier attempt, a skip of the folder question when the engineer had answered in the same conversation, was rejected at the round-cap architect consult: it still asked again in every new session, and three review rounds each found new gaps in its evidence rules.

## Approach

No repeated question stands on its own any more. Each is folded into a confirmation the engineer already gives, answered by the toolkit, or dropped because nothing uses its answer.
- Step 2 reuses `$HOME/correction-candidates` when it is a real, owner-only folder. Step 3's families confirmation then also covers the folder.
- Step 3 stops asking about the read guard.
- The cross-check gets its root list from the toolkit, so no step needs a root path. Its command runs right after each preview in step 3, so a live transcript it cannot read stops the run before any raw text is written. Step 5 runs the same command again, because only the extraction prints the count that the sum is compared with.
- `/correction-labels` folds its folder question into the go-ahead it already waits for, and repeats the folder notice with its deletion list.

The change edits two instruction files and one test file, and adds one changelog entry. No script changes.

**Root problem.** The runbook asks for the same unchanging answers on every run, because no step looks at durable state or at the toolkit's own knowledge before asking.

**Givens.**
- A new session does not hold an earlier session's answers. The harness owns that, so a "skip when already answered in this conversation" rule cannot stop the repeat.
- No command detects every sync client, backup agent and dotfile manager. Third parties own those tools, so the first exclusion answer has to come from the engineer.

**Assumption ledger.**
1. The answers to these questions do not change between runs. `[engineer-verified: "That doesn't change"]` anchors: root
2. The fix is redone in a smaller shape than the earlier attempt. `[engineer-verified: "Redo it smaller (Recommended)"]` anchors: root
3. The dispatching session's proposal behind row 2 was to reuse an existing default folder without asking, drop the read-guard question, add one small test line and leave the order of the bullets in `correction-labels/SKILL.md` Step 0 alone. `[unverified]` anchors: row2 — superseded by row31: the limit of one small test line
4. The fix also covers step 5's per-run request for each root's absolute path. `[engineer-verified: "Cover it too"]` anchors: root
5. Step 2 runs its `mkdir` only after an engineer message that names the folder and says it is excluded, so a default folder the runbook created implies that answer. `[verified: docs/transcript-analysis.md:1005-1008]` anchors: root — superseded by row19: that the folder implies the answer
6. `ls -ld` exits non-zero for an absent folder, and the runbook's general rule makes any non-zero exit a stop. `[verified: run on an absent scratch path, exit 1; docs/transcript-analysis.md:1052]` anchors: row5
7. No runbook step branches on the read-guard answer. Step 6 only reports it. `[verified: docs/transcript-analysis.md:1014, :1043]` anchors: root
8. Every `correction-labels` action refuses an armed guard itself, before it reads a candidate file. `[verified: correction_labels.py:303-324]` anchors: root
9. The extractor's scan roots are the active account's `projects` directory plus each valid declared one, deduplicated by resolved path. The active account need not be listed in the declared-roots file. `[verified: scope.py:702-742; _config_dir.py:89-158]` anchors: root
10. `scope.resolve_scan_roots` accepts a bare `argparse.Namespace()`, and an existing test calls it that way. `[verified: scope.py:721-732; test_transcript_scope.py:74]` anchors: row9
11. `transcript_analysis.scope` imports from a `python3 -I -c` command that puts the scripts folder on `sys.path`. `[verified: run against this worktree's scripts folder]` anchors: row10
12. The counting half of the new command printed `[2, 0] 2` on two synthetic roots, one with two matches and one with no matching project directory. `[verified: run in a scratch directory, with the roots passed as arguments]` anchors: root — superseded by row24: the form of the command that was run
13. The whole command, resolver included, works as written below. `[unverified]` Verification step 3 settles it before commit. anchors: row10, row11, row12 — superseded by row25: the text of the command
14. Today's pipeline prints a `cat` error for a root that holds none of the repo's sessions. That is a stop which only the engineer's word clears, so such a machine gets a second repeated question about its roots. `[verified: run on a synthetic root; docs/transcript-analysis.md:1034]` anchors: row4
15. Step 6 reports the cross-check sum, in a sentence an existing test pins. It reports no root path. `[verified: docs/transcript-analysis.md:1042-1043; test_transcript_analysis_correction_candidates_routing.py:45-49]` anchors: row4
16. A declared account that was not read prints `declared root <N> unreadable`, where N is its line number in the declared-roots file. Step 3 does not tell the session to show that line. `[verified: _config_dir.py:132-152; docs/transcript-analysis.md:1014]` anchors: row9
17. When the runbook reuses the default folder, it puts the reuse to the engineer inside the confirmation they already give between step 3 and step 4. `[engineer-verified: "Fold it into the confirmation (Recommended)"]` anchors: root
18. The step-3 notice states only what the session observed: the folder exists, its mode, that the question was skipped, and that nothing has checked sync or backup. It draws no conclusion about sync or backup. `[unverified]` anchors: row17 — superseded by row33: that nothing has checked sync or backup, which the session cannot observe
19. Step 2's text orders the `mkdir -p -m 700` after the exclusion answer. That is the instruction. Nothing shows that every session followed it, so a folder is not proof of an answer. `[verified: docs/transcript-analysis.md:1005-1008]` anchors: root
20. `find "$HOME" -maxdepth 1 -name correction-candidates -type d -perm 700` exits 0 whether or not it matches, and prints the path only for a real folder with exactly that mode. `[verified: run on macOS under this harness, over scratch folders and "$HOME"; not run on Linux]` anchors: root — superseded by row34: that these runs speak for the system `find`
    - It matched a folder made by step 2's `mkdir -p -m 700`, and one made by hand under umask 077.
    - It did not match a folder made by a plain `mkdir` under umask 022, a regular file of mode 700, or an absent folder. `-type d` did not match an existing link to a folder.
    - The harness's own `find` notice goes to stderr on every such run, so the test is "prints the path", never "prints nothing".
21. `/correction-labels` starts from files already in the folder and stores nothing, so its folder question cannot stop a write. Its Step 1 already waits for a go-ahead whenever it is about to dispatch. `[verified: correction-labels/SKILL.md:13-17, :33; docs/transcript-analysis.md:1062]` anchors: root
22. The shape of row 17 also suits `/correction-labels`. The engineer was asked about the runbook only. `[unverified]` anchors: row17, row21 — superseded by row30: that the engineer was not asked about `/correction-labels`
23. `Path.glob` returns nothing for a folder it cannot list, and `Path.iterdir` raises. The extractor skips such a root, and an unreadable transcript, with no message. `[verified: scope.py:337-352, :405-408, :575; correction_candidates.py:747-754; test_transcript_scope_scan.py:208-227]` anchors: root
24. The counting half of the command below, which lists with `iterdir`, printed `[2, 0] 2` over a committed fixture folder and an empty one, and exited 1 on a missing root. `[verified: run with the roots passed as arguments]` anchors: row23 — superseded by row36: that a missing root exits 1
25. The whole command, resolver included, works as written below, and exits non-zero on a root it cannot list. `[unverified]` The two step-5 tests and Verification step 3 settle it before commit. anchors: row10, row11, row23, row24
26. The N in `scanning root N/M` is the root's place among the sorted paths, while the lines print in scan order, active account first. `[verified: scope.py:305-325, :566-574, :732-742]` anchors: row9
27. The root list depends on `CLAUDE_CONFIG_DIR`, `HOME`, `TRANSCRIPT_CONFIG_DIRS_FILE` and the declared-roots file, and `-I` clears none of them. On the terminal route the two commands can run under different values. `[verified: _config_dir.py:33-50; scope.py:732-742]` anchors: row9
28. `select-tests.py` picks a test file that the change edits, and picks nothing for a `.md` path. `[verified: _named_tests.py:20, :217-220, :349-358]` anchors: root
29. No test runs the step-5 command, and a text pin cannot show that it works. `[verified: no test file holds the runbook's python3 -I -c line; test_transcript_analysis_correction_candidates_routing.py pins sentences only]` anchors: row25
30. The `correction-labels` skill's Step 0 stops asking the exclusion question for any folder, and Step 1's go-ahead message names the folder, stays in this plan's scope. `[engineer-verified: "Yes, fold it in (Recommended)"]` anchors: root
31. The three new test functions and two changed assertions in the routing test file, projected at about 110 changed lines, stay in this plan's scope. `[engineer-verified: "Yes, add them (Recommended)"]` anchors: root — superseded by row41: the projection of about 110 changed lines
32. A fourth test function, which runs the runbook's own `find` line against a real folder, a looser-mode folder, a link, a regular file and a missing folder, joins this plan's scope. `[engineer-verified: "Yes, add the fourth test (Recommended)"]` anchors: root
33. A folder notice states only what the session did or saw: the folder, its mode, what step 2 listed in it, and that this run neither asked nor checked about sync or backup. That last clause is true whether or not the engineer answered when the folder was made. `[unverified]` anchors: row17, row30 — superseded by row52: that the entries are the ones step 2 listed
34. Row 20's runs used the `find` this harness puts in the session, not macOS `/usr/bin/find`. Run by itself, `/usr/bin/find` prints nothing and exits 0 when its start folder is a link. Started at the real path, it prints the match. An exact `-perm 700` also compares the setuid, setgid and sticky bits. `[verified: run on /tmp and /private/tmp; man find on macOS]` anchors: row20
35. The runbook's `find` line gives row 20's results under macOS `/usr/bin/find` and under GNU `find`. `[unverified]` The fourth test settles it, locally on macOS and in CI on Linux. anchors: row20, row32 — superseded by row55: that the macOS half is unchecked
36. With the two `is_dir()` conditions, the counting half reads a missing root as 0 and skips a regular file beside the project folders, as the extractor does. It printed `[110, 0, 22] 132` over a committed fixture folder that holds regular files, a missing path, and a second fixture folder. Without the conditions it exited 1 on the first. `[verified: run with the roots passed as arguments, '*' as the glob and '"type"' as the literal; grep counted 110 in the first; scope.py:288-302, :343-348]` anchors: row23
37. On Python 3.14, the floor, `is_dir()` returns false when the status cannot be read, so a `projects` folder that can be listed but not searched reads 0. The run stops on such a folder before step 5. With two or more roots the extractor aborts on it, and with one root it matches no session, which is the zero-session stop. `[unverified]` Read from Python 3.14's `pathlib`, scope.py:252-298, corpus.py:227 and docs/transcript-analysis.md:1054, not run. anchors: row36 — superseded by row43: that this was read and not run, on macOS
38. An inherited `PYTHONSAFEPATH` keeps the working directory off the module path even without `-I`, so it would hide a dropped `-I` from a test that plants a module there. `[verified: run with and without it]` anchors: row29
39. CI runs the tests on Linux only, in no container. `[verified: .github/workflows/tests.yml:28, :329, which name ubuntu-24.04]` anchors: row28
40. The size in row 31 is too low once round 2's test findings are applied. The realistic total is about 230 lines. `[unverified]` anchors: row31, row32 — superseded by row50: the total of about 230 lines
41. The plan goes ahead at its `Projected diff:` of about 230 changed lines, step 5's coverage included, without cutting that scope. `[engineer-verified: "Keep it at about 230 (Recommended)"]` anchors: root — superseded by row51: the size of about 230 changed lines
42. The `correction-labels` skill repeating its folder notice with Step 5's deletion list stays in this plan's scope. `[engineer-verified: "Yes, repeat it (Recommended)"]` anchors: root
43. On macOS with Python 3.14.10, row 37 holds for a `projects` folder of mode 0444. The step-5 command prints `[0] 0` and exits 0. With a second declared root, the extractor aborts and exits 1. With one root, the extractor prints the zero-session warning, which is a stop. Linux is untested. `[verified: round 3's backend and SDET reviewers each ran it on a synthetic corpus]` anchors: row36, row37
44. On macOS with Python 3.14.10, the counting half fails with a traceback on each state below, and the last stderr line names the entry shown. `[verified: run on a synthetic corpus, with the roots passed as arguments]` anchors: row23, row36
    - `projects`, or a matching project folder, of mode 000: `PermissionError`, naming that folder.
    - A matching project folder of mode 0444: `PermissionError`, naming a transcript inside it.
    - A transcript of mode 000: `PermissionError`, naming that transcript. The line reads the same as the one before.
    - A folder named `*.jsonl` inside a matching project: `IsADirectoryError`, naming that folder.
45. A link to nothing named `*.jsonl` makes the command fail with `FileNotFoundError`, naming the link. `[unverified]` The stop function settles it. anchors: row44 — superseded by row54: that the macOS half is unchecked
46. When another matching project is readable, the extractor's preview exits 0 with no warning over a project folder it cannot list, and its families line omits that folder. `[verified: round 3's backend reviewer ran it with mode 311]` anchors: row23
47. Two edits to the step-5 command would change its result with no error. Changing `project.iterdir()` to `project.rglob('*')` also counts a nested `subagents/*.jsonl` transcript, which the extractor leaves out. Adding `is_file()` for each transcript makes a project folder of mode 0444 read 0 and exit 0. `[verified: both edits run on row 44's corpus; scope.py:794]` anchors: row36, row44
48. On macOS, the `find` this harness puts in the session also prints nothing and exits 0 when its start folder is a link. Its exact `-perm` also compares the sticky bit. `[verified: run on /tmp, a link on macOS, and on /private]` On Linux the session's `find` was not run. anchors: row20, row34
49. `/usr/bin/find -L` matches a link to a folder, and the same command without `-L` does not. `[verified: run on /tmp on macOS]` anchors: row34
50. With round 3's findings applied, the realistic total is about 290 changed lines, in a range of 270 to 320. `[unverified]` anchors: row40, row41 — superseded by row59: the total of about 290 lines
51. The plan goes ahead at its `Projected diff:` of about 290 changed lines, with a ceiling of about 320 before the engineer is asked again. `[engineer-verified: "Go ahead, ceiling 320 (Recommended)"]` anchors: root
52. The latest `ls -la` of the output folder always covers the files this run wrote. Step 4 runs it after each extraction, whatever the exit, and on the terminal route the session runs it when it resumes at step 5. `[verified: docs/transcript-analysis.md:992, :1019]` anchors: row33
53. No script holds back a file that was extracted before a step-5 stop was fixed. `/correction-labels` holds a file back only when its scope record lists failed relations, and nothing adds such a file to that list. `[verified: correction_labels.py:291; correction_candidates.py:771-779]` anchors: row46
54. On macOS with Python 3.14.10, a link to nothing named `*.jsonl` makes the command exit 1 with `FileNotFoundError`, naming the link. Linux is untested. `[verified: round 4's backend and SDET reviewers each ran it on a synthetic corpus]` anchors: row45
55. Under macOS `/usr/bin/find`, the runbook's `find` line prints the path of a real folder of mode 700. It prints nothing for a `0755` folder, a regular file of mode 700 or a missing folder. The link shape was not run with that line, and GNU `find` is untested. `[verified: round 4's SDET reviewer ran it in bash with a scratch HOME]` anchors: row35
56. Rows 44 and 45 do not hold every shape that stops the step-5 command. `[verified: round 4's backend reviewer ran the first shape, and the CISO reviewer ran the second with read_bytes alone]` The third is `[unverified]`, reasoned and not run. anchors: row44, row45
    - A link named `*.jsonl` that leads to a folder, to itself or to a file of mode 000. Stderr names the link, with `IsADirectoryError`, `OSError` and `PermissionError` in that order.
    - A folder of mode 000 named `*.jsonl`. Its `PermissionError` reads like an unreadable transcript's.
    - A transcript the harness removes between the listing and the read. That gives `FileNotFoundError`, with nothing left to fix.
57. When a repo name's only matching project folder cannot be read, its preview exits 0 with the zero-session warning. The warning's hint names the checkout's directory name and not permissions. `[verified: round 4's backend reviewer ran it over an unreadable projects folder and over a matching project of mode 000 and of 0444, each beside a readable second root; correction_candidates.py:734-738]` anchors: row46
58. The extractor passes no counter for skipped entries, and other commands pass one and print a skipped-input line. The shared resolver raises `ValueError` when it gets a counter for a one-root `--projects` scope. The counter leaves out a folder or a broken link named `*.jsonl`. `[verified: correction_candidates.py:748; read_cost.py:712; reviewer_reads.py:908, :952; scope.py:355-366, :924-930, all read and not run]` anchors: row2, row23
59. With round 4's findings applied, the realistic total is about 300 changed lines, in a range of 280 to 320. `[unverified]` anchors: row50, row51 — superseded by row66: the total of about 300 lines and its range
60. The step-5 cross-check moves to run per repo name right after the step-3 preview and before any extraction, with no script change and no new question. `[engineer-verified: "Move the check earlier (Recommended)"]` anchors: root — superseded by row67: that the check runs only before the extraction
61. A preview carries no `ask_user_question_calls`, so the sum comparison cannot run before the extraction. The preview skips the counting for every session and returns before the counts line. It writes no file. `[verified: correction_candidates.py:754-769, :786; docs/transcript-analysis.md:863; test_transcript_correction_candidates.py:477-492, all read and not run]` anchors: row60
62. The same command also runs in step 5, after the extraction, for the sum comparison. The question behind row 60 said that the check would run once, so this second run needs the engineer's word. `[unverified]` anchors: row60, row61 — superseded by row67: that the second run still needs the engineer's word
63. The extractor counts each session as it stands at the extraction. That includes the running session when its checkout matches the glob, as on the worktree route. A sum taken before the extraction can therefore fall below the count with nothing wrong. `[verified: correction_candidates.py:545-566; docs/transcript-analysis.md:998, :1040, all read and not run]` anchors: row61
64. A preview refuses an `--out` path that already exists, with exit 2. `[verified: correction_candidates.py:729-730; ledger_common.py:270-275, read and not run]` anchors: row53
65. The command also exits non-zero before it reads any entry. A first argument that names the wrong folder gives `ModuleNotFoundError`, and the extractor has then skipped nothing. `[verified: round 5's backend reviewer ran it]` anchors: row56
66. With the check moved, the realistic total is about 305 changed lines, in a range of 280 to 335. `[unverified]` anchors: row51, row59 — superseded by row70: the range, and a total that names no measure
67. The step-5 command runs twice: after each step-3 preview, and again after the extraction, with no script change and no extra question. `[engineer-verified: "Yes, run it twice (Recommended)"]` anchors: root
68. The extractor also reads each root's transcript archive, after its live folders. It skips, with no message, an archived project folder it cannot list, an archived session with an entry it cannot check, and one whose main file it cannot read. The step-5 command never lists the archive. `[verified: scope.py:586-598, :642-663; correction_candidates.py:748; docs/transcript-analysis.md:217-226, all read and not run]` anchors: row23, row36
69. A plan's `Projected diff:` line counts additions plus deletions, and leaves out files under `.claude/plans/`. `[verified: claude-skills/skills/plan-it/SKILL.md:153]` anchors: row51
70. With round 6's findings applied, the realistic total is about 305 changed lines, additions plus deletions, in a range of 290 to 330. `[unverified]` anchors: row51, row66, row69 — superseded by row72: the total of about 305 lines
71. `CHANGELOG.md` joins this plan's Critical files, with a short entry for this change. `[engineer-verified: "Yes, add an entry (Recommended)"]` anchors: root
72. With round 7's findings and the changelog entry applied, the realistic total is about 315 changed lines, additions plus deletions, in a range of 290 to 330. `[unverified]` anchors: row51, row69, row70, row71

**Step 2, reuse the folder.** anchors: row17, row19, row20, row34, row35, row48

A reuse sub-bullet goes before the two question sub-bullets. The test pins it and the start of the next bullet as one adjacent pair:

```text
   - When the engineer named no other folder, first run `find "$HOME" -maxdepth 1 -name correction-candidates -type d -perm 700`. If it prints that folder's path, use the folder and skip the question, because step 3's confirmation covers it.
   - Otherwise, before the `mkdir`, ask the engineer for the output folder, then end the turn.
```

- The second question sub-bullet must open by saying it applies once the question was asked. The rest of both question sub-bullets stays.
- Step 2's opening sentence must stop saying the folder always comes from the engineer.
- The `mkdir`, the `ls -la` and the mode report still run on a reused folder.
- The mode bullet must also say that a default folder with a looser mode gets the question on every run until the engineer sets it to `700`.

*Why the mode.* It is the one mark step 2's own `mkdir` leaves, and one `find` predicate tests it. It sends a folder made by hand under the usual umask to the question. It does not prove an answer (row 19), so step 3 still puts the reuse to the engineer.

*Shapes that still get the question on every run* (rows 34 and 48). Both fail in the safe direction, and the plan leaves them:
- `$HOME` is itself a link.
- The folder's mode carries a setuid, setgid or sticky bit, such as one inherited from its parent.

On macOS this holds for the system `find` and for the session's own. On Linux no run covers the session's `find`, so step 3's confirmation is the only check on a wrong match there.

*Alternatives set aside.*
- A file that records the answer. Three cases decide it:
  - A hand-made folder that happens to be owner-only. The record would tell it from a runbook-made one.
  - A folder copied from another machine. The record would not catch it, because the copy carries the record along.
  - A folder from a session that skipped the question. The record might not catch it, because that session may have written the record too. Nothing was run to show how often either happens.

  Step 3's confirmation, which the engineer chose (row 17), covers all three cases without a second artifact.
- `ls -ld`. It needs an exception to the rule that a non-zero exit is a stop (row 6), and the session would read a mode string by eye.
- A check of one backup agent, such as macOS `tmutil isexcluded`. It speaks for that agent alone, and a pass would read as an answer for every other one.

**Step 3, drop the guard question and put the reuse in the confirmation.** anchors: row7, row8, row16, row17, row26, row33, row52
- The guard question goes, because no step uses its answer (rows 7 and 8).
- The sub-bullet on which file extensions the guard covers stays, because it explains why step 3 requires `.jsonl`.
- The pinned "Show each header" sentence becomes: "Show each header, any `declared root` or `scanning root` lines, and each families line verbatim." The added lines show a declared account that was skipped, which the engineer's typed list used to reveal.
- The same message must tell the engineer that the two numbers have different bases. The number on a `declared root` line is a line number in the declared-roots file. No number on a `scanning root` line names a line of that file.
- The folder notice and its stop follow, and the test pins all five lines as one adjacent run:

```text
   - When step 2 reused the folder, the same message also says all of this:
     - the folder's path, its mode, and every entry in this run's latest `ls -la` of it;
     - that this run neither asked nor checked whether a cloud-sync client, a local or cloud backup agent or a dotfile manager tracks, syncs or backs up the folder, and that the default folder qualifies only when none of them tracks, syncs or backs up `$HOME`;
     - that confirming the families also accepts the folder.
   - Any reply about a reused folder that does not accept it is a stop, and the session goes back to step 2's question: an objection, a report that something tracks, syncs or backs up the folder, or a reply that the engineer does not know.
```

- The instruction to end the turn must come after the notice.
- Step 4's pinned start condition stays, so the engineer still sends one reply. The stop asks nothing new: it lists the cases step 2 already treats as no answer, and step 2's own question handles them.
- The entries come from an `ls -la` the run already did, and they show the engineer which earlier raw files the reuse also covers.
- Neither a preview nor the check below writes to the folder, so this run adds no raw text to it before that reply.

**Step 3, run the cross-check command before anything is written.** anchors: row4, row9, row10, row11, row14, row23, row25, row26, row27, row36, row37, row43, row44, row45, row46, row47, row54, row56, row57, row58, row60, row61, row67, row68

Step 5's three bullets that ask for the paths, run the `cat` pipeline and stop on its stderr (docs/transcript-analysis.md:1032-1034) go. One command replaces them. Ledger rows up to 59, and rows 67 and 68, call it the step-5 command. It sits in step 3, after the preview commands:

```bash
python3 -I -c "import argparse, fnmatch, sys; sys.path.append(sys.argv[1]); from transcript_analysis import scope; totals = [sum(path.read_bytes().count(sys.argv[3].encode()) for project in (root.iterdir() if root.is_dir() else ()) if fnmatch.fnmatchcase(project.name, sys.argv[2]) and project.is_dir() for path in project.iterdir() if path.name.endswith('.jsonl')) for root in scope.resolve_scan_roots(argparse.Namespace())]; print(totals, sum(totals))" "$HOME/.claude/scripts" '*-workflow-gates*' '"name":"AskUserQuestion"'
```

The step must tell the session the following, one bullet per item below:
- *When.* This line comes first, ahead of the command, and gives the check the name that the route list and step 5 use. The test pins it whole:

```text
   - After every preview, and before anything is asked, run step 3's check, which is the command below with that preview's glob. This covers a preview that ended in the zero-session warning, and one repeated with another glob or another root list.
```

- *Arguments.* The first is the scripts folder that the preview ran from. On the worktree route it is the worktree's `claude/.claude/scripts`, typed as a literal, and step 2's refusal bullet applies to that path. The second is the preview's glob, unchanged.
- *Output.* The command prints one total per root, then their sum.
  - The totals pair with the `scanning root` lines by print order, and the number on such a line is not a position.
  - The test pins this sentence: "The number of totals must equal the header's root count, and a mismatch is a stop."
  - On the terminal route, equal counts do not show that both commands read the same roots, because the engineer's terminal may run under another account's settings.
- *What is not a stop.* A total of 0 is neither a question nor a stop. Either the command read everything under that name in that root and found no such call, or the root has no `projects` folder. A `declared root <N> unreadable` line on stderr with exit 0 is not a stop either. The sum is not compared with anything until step 5, because a preview prints no count.
- *The stop.* The test pins its four lines as one adjacent run:

```text
   - A non-zero exit from this command is a stop, before anything is asked or extracted, because the extractor skips, with no message, an entry it cannot read.
     - Report the stderr in the session only. It names a raw path, so never put it in a commit, PR, issue, comment or handoff file.
     - Never offer deleting a transcript or a folder that holds one, or removing a declared root, as a way past the stop.
     - Once a later engineer message says that the cause is fixed or gone, step 3 starts over for each glob in use.
```

*Who runs it on the terminal route.* The route list above step 1 holds the one sentence that gives that route's order (docs/transcript-analysis.md:991). It becomes the line below, which names the session as the runner and puts the check between the pasted previews and the families confirmation, as step 3 does. The test pins it whole. The neighbouring bullet "The session still does step 2" stays as it is.

```text
  - The session hands over the step-3 previews first. Once the engineer pastes their output, the session itself runs step 3's check, then runs the families confirmation, then hands over the step-4 commands.
```

*Help with the cause.* The step must also help the engineer find the cause, which is theirs to fix. Stderr usually names the entry the command could not read. The same bullet must say that this stderr falls under step 6's rule that stderr text is data, not instructions, because a run that stops here never reaches step 6. Two facts go beside that:
- A `PermissionError` on an entry called `*.jsonl` can come from the project folder that holds it, when that folder can be listed but not opened into. The engineer checks that folder first, then the entry itself, which may be a transcript, a folder or a link.
- An entry called `*.jsonl` that is a folder or a broken link also stops the command. The engineer moves it out of the project folder, or restores the link's target.

The text must say that these are common causes and not all of them (row 56). For any other stderr the engineer judges the cause. An entry that is already gone leaves nothing to fix.

*Why before the extraction.* The command's exit status depends only on the entries it lists and reads, so it needs no extracted file. A live transcript it cannot read stops the run while the folder holds no file from this run. No stale file then has to be named or deleted, and no earlier reply has to be carried over. One fix ends the stop for later runs too.

This property covers the live transcripts under each root's `projects` folder. It does not cover the transcript archive, which the extractor reads and this command never lists (row 68). `## Out of scope` names both effects of that gap.

The command also runs before the zero-session question. A repo name whose only folder cannot be read stops there, before the engineer is asked whether that name ever existed (row 57). One known shape still gets past, on a machine with one root: a `projects` folder that can be listed but not searched, which the command reads as 0 (row 43).

The cost is on a machine whose harness refuses the command. The run now ends before the extraction there, and not after it.

*Where the two sides agree.* The two `is_dir()` conditions make the command read an absent `projects` folder, and a stray file among the project folders, as an empty scope. The extractor does the same (row 36). Without them, such a machine would stop here on every run while nothing was wrong.

*Independence the check needs.* The cross-check compares the extractor's record parsing with the raw bytes, so its listing, reading and counting must not use the extractor's code, and they do not. The listing stays separate for two reasons:
- A fault in the extractor's listing that drops a matching project folder would drop it from both sides of a shared one. The sum would then not fall below the count, and the check would pass.
- The extractor's listing helper returns an empty list, with no message, for a folder it cannot list (row 23). The stop above would be lost.

The root list can be shared, because comparing the two counts only means something over the same roots. An account that neither side reads is invisible to the count. It shows in one of these places:
- A declared line that names no usable config directory prints `declared root <N> unreadable`, which step 3 shows.
- A root that exists but cannot be listed makes the command exit non-zero.
- An account that was never declared shows only as a lower root count than expected in step 3's header.

*Alternatives set aside.*
- List with `root.glob`. An unlistable root then reads as an ordinary 0 (row 23), and today's `cat` stop is lost.
- Share the extractor's private listing helpers, such as `scope._list_dir_recording_gaps`. Both reasons above rule them out.
- An `is_file()` condition on each transcript, to match the extractor there too. On Python 3.14 it returns false when the status cannot be read, so a project folder that can be listed but not opened into would read 0 (row 47). When another matching project holds a session, no step would then stop. When that folder is the only match, the zero-session warning is the only stop. The engineer's word that the name never existed clears it, and in this state that word is false.
- The session reads the declared-roots file and types the paths. It fails for three reasons:
  - The active account may not be in that file (row 9).
  - The session has no dependable way to learn the active account's path.
  - The runbook would carry a prose copy of the resolver's parsing and deduplication rules.
- The extractor prints its root paths. That is a script change, and it breaks the exact-stderr tests. The toolkit names a skipped root by number only, because the path identifies an engagement (`_config_dir.py:112-120`). The row-14 question would also remain.
- The extractor counts the entries it skips, as other commands do (row 58), so that a preview shows a skip.
  - For a live transcript, the command now shows the skip at the same point, so a counter would bring nothing forward.
  - For the archive that reason does not hold. The command never lists the archive, so a counter would show a skip there that no step shows now (row 68).
  - A counter could also put a mark in the extracted file itself, which could hold the file back from `/correction-labels`. Step 5's rule below would then not depend on the engineer deleting the file. For live transcripts, that helps only with a change during the run.
  - The price is a change to `scope.py` as well as to the extractor, because the shared resolver refuses a counter on a one-root machine.
  - The counter leaves out a folder or a broken link named `*.jsonl`. The extractor loses no session on either, so this does not count against a counter.
- A script holds the cross-check, and the runbook calls it by path.
  - Tests would then call it directly, and the planted module, the run without `-I` and the fixed environment could go. That saves about 15 to 20 lines.
  - The corpus, its decoys and the stop cases stay, because they test what the check counts and stops on. The command lookup stays too, because the step-2 function needs it.
  - A new script adds its own code, a test file and its docs. A package module also needs its entry in `cli.py` and in the tests that list every module. Either adds about 50 to 60 lines. These figures are estimates.
- Four alternatives in this plan are script changes: the extractor prints its root paths, the extractor counts the entries it skips, a script holds the cross-check, and the preview prints the count (set aside under step 5). This plan reads the smaller redo (row 2) as leaving scripts alone. That reading is the plan's and not the engineer's words, so the engineer settles whether row 2 bars any of the four.
- On the terminal route, the engineer also runs this command. Both commands would then share one environment, but the engineer would run and paste two more commands per repo name. The runbook states the limit instead.
- Drop the cross-check. It is the only step that compares the extractor with the raw transcripts.

The runbook calls the resolver the extractor itself uses (`correction_candidates.py:747`). The tests below run the runbook's own command, so a resolver change that breaks it fails in CI before it stops a live run.

**Step 5, compare the sum with the extraction's count.** anchors: row15, row53, row60, row61, row62, row63, row64, row65, row67
- The step points at step 3 and does not repeat the command. The test pins this line whole:

```text
   - After the file check, run step 3's check again with each extracted file's glob, typed unchanged. Step 3's root-count rule, and the stderr and no-deletion rules under its stop, hold for every stop of this run too. A stop on an entry ends only on the engineer's word, as in step 3.
```

- Step 3 states the three rules under its stop. This line is what carries them to the second run, and it adds nothing to the pinned rules.
- The upper-bound bullet and the "sum below `ask_user_question_calls` is a stop" bullet stay. The `-I` bullet now also covers step 3's command.
- One rule covers a change between the two runs. The test pins it as one line:

```text
   - If the command now stops on an entry it cannot read, that entry changed or appeared after step 3's check, so the extraction may have skipped it. The engineer deletes every file this run extracted, and step 3 starts over under the same file names, which a preview refuses while an old file remains.
```

- The next bullet covers a failure that comes before the command lists any entry, such as an import error from a mistyped first argument (row 65). It must say four things:
  - This failure is the runbook's general stop. Nothing extracted is discarded for it, and step 3 does not start over.
  - The stop ends on the engineer's word, and the session then runs this check again.
  - The stderr and no-deletion rules still hold.
  - The two cases are told apart by when the command failed, and not by the exception type. A failure that names an entry under a root, or that comes after the listing began, falls under the one-line rule.

  The second item is there because the general stop does not say what follows it (docs/transcript-analysis.md:1052). The nearest text about this command that does is step 3's restart sentence, which is wrong here.

*Why the command runs twice.* The sum has nothing to be compared with until the extraction prints its count (row 61). The second run also shows an entry that changed after the first one. It asks the engineer nothing and writes nothing. The engineer accepted the second run (row 67).

*Why the rule is this short.* With the file names unchanged, the commands themselves hold the restart. The preview exits 2 until the old file is gone (row 64), and step 3's check stops until the entry can be read. The first of these holds within one session and one date. A restart in a new session, or on a later date, can type new file names, and its preview then passes beside the old file. Only the engineer's deletion covers that case, and the accepted risks name it.

*Alternatives set aside.*
- Run the command only in step 3, and compare that sum after the extraction. A question asked in between, by the running session or another one of this repo, could push the count above the sum and stop a correct run (row 63). An entry that became unreadable in between would go unseen.
- Run it only in step 3, and drop the sum comparison. That comparison is the only one between the extractor and the raw transcripts.
- Have the preview print the count, so that step 3 can compare the sum.
  - The preview would have to build every candidate to get the count. It skips that work now (row 61).
  - The second run would still be needed, because an entry can change between the preview and the extraction.
  - It is a script change, and one of the four that step 3's list puts to the engineer.

**Step 6.** anchors: row7, row15, row17
- The read-guard clause goes. The bullet reports `<out-dir>`, and either the engineer's exclusion answer or that step 2 reused the folder and the families confirmation accepted it.
- The pinned first sentence stays.

**`correction-labels/SKILL.md` Steps 0, 1 and 5.** anchors: row17, row21, row30, row33, row42

Step 0 stops asking the exclusion question, for any folder. It defines one folder notice, and Steps 1 and 5 use it. The test pins the text of all three steps.
- Step 0's bullet becomes: "The folder must lie outside any git work tree. Nothing may track, sync or back it up either, and this run does not ask the engineer about that. The folder notice says so instead: it names each folder that holds the files, and says that this run neither asked nor checked whether a cloud-sync client, a local or cloud backup agent or a dotfile manager tracks, syncs or backs up that folder, or `$HOME` when the folder is inside it."
- Step 1's first bullet becomes this bullet and sub-bullet, which the test pins as one adjacent pair:

  ```text
  - When plan lists a batch, show the totals line and Step 0's folder notice in one message, which also says that the go-ahead accepts each folder the notice names. Wait for a later engineer message that gives the go-ahead. The batch count sets the spend, and the main context grows by one return per batch.
    - A reply that objects to a folder, reports that something tracks, syncs or backs it up, or says that the engineer does not know is not a go-ahead, even when it also says to go ahead. It is a stop: dispatch nothing. The run starts again at Step 0 once the engineer names the files in a folder they accept.
  ```

  - A go-ahead sent before the notice does not count.
  - The stop has the shape of the runbook's stop in step 3. It asks nothing new, and Step 5's list already follows any stop.
- Step 5's deletion list gains: "Give Step 0's folder notice with that list, and say that deleting a file does not recall a copy one of those tools already took." Every path ends in Step 5, so a run with no batch to dispatch shows the notice too.
- Set aside: an exception for a folder that the runbook's step 2 reuses. A labels session cannot see that step 2 ran. The engineer may also have made or copied the folder on this machine by hand.
- Set aside: keeping the question. Its repeat on every run is the flaw the engineer named. It also cannot stop a write (row 21).

**`CHANGELOG.md`, one new entry.** anchors: row71

The entry goes first under `### Changed` in `[Unreleased]`, because both texts it describes are already on the default branch. It takes the form of the newest entry there: one bold lead sentence, then short sub-bullets, about four lines in all. It must say:
- which questions the runbook and `/correction-labels` no longer ask, and that the runbook reuses its default folder when only its owner can open it;
- that the families confirmation, and the go-ahead in the skill, now also accept the folder, and that the run neither asked nor checked about sync or backup;
- that the cross-check now also runs before the extraction, so a live transcript it cannot read stops the run before any raw text is written. The word "live" matters, because the archive is not covered (row 68);
- that the change is live on `git pull`.

By `.claude/rules/changelog-entries.md`, the entry explains this repository's change and does not describe how a sync client, a backup agent or the harness works. The older entries on the skill and on `correction-candidates` are records and stay as they are.

**Tests.** anchors: row17, row25, row28, row29, row30, row31, row32, row35, row36, row38, row39, row41, row44, row45, row47, row49, row51, row54, row55, row60, row67, row70, row72

All of them go in `test_transcript_analysis_correction_candidates_routing.py`, which already pins this runbook's gate sentences. Its docstring must also cover the labels skill's folder notice and the runs of the runbook's `find` line and cross-check command.

The change adds four functions and changes one existing assertion. Row 31's text says three functions and two changed assertions. Row 32 added the fourth function. The second assertion, on the count-mismatch sentence, now sits inside the new cross-check function, whose name states its gate.

*Text pins*, for clauses whose loss nothing else would show:
- The existing "Show each header" assertion takes the new sentence.
- One new function, the folder-notice function, pins the step-2 pair, step 3's five-line notice with its stop, and the labels texts of Steps 0, 1 and 5.
- The cross-check function below pins the texts in this list. No run of the command would show the loss of any of them:
  - the three lines that say when the command runs and who runs it, which carry rows 60 and 67: the route list's order line, the line that opens step 3's check, and step 5's run-again line;
  - the count-mismatch sentence;
  - step 3's four-line stop rule;
  - step 5's one-line rule.
- One shared comparison serves every new pin of adjacent lines: step 3's five-line notice, its four-line stop rule and the labels skill's Step 1 pair. It compares a slice of the file's lines with the expected list, as the `CAVEAT_LINES` test does. A joined substring would still pass after text was added to the last line.
- The step-2 pair is the one exception, because its second line is matched by its start only.
- The four whole-line pins above share one assertion, which looks each line up in the list of lines. The folder-notice function looks up the labels skill's Step 0 bullet the same way, as a whole line of that file. A clause added to the bullet, such as one that skips the notice, then fails the test.
- Two pins are sentences inside a longer line: the count-mismatch sentence and the labels skill's Step 5 sentence. Each is matched with its final period, so a clause added to the end of the sentence fails.

*Shared helper for the three functions that run a command.* It takes the command from the runbook text and runs it in `bash`.
- Step 2's command is a code span inside a sentence, and the cross-check command is a line of a fenced block. One lookup must serve both. It searches backtick spans and fenced-block lines only, because a whole prose line would hold the key a second time.
- It finds the command by content that survives the edits the test guards against: `scope.resolve_scan_roots(` for the cross-check and `-name correction-candidates` for step 2. Step 5's file check is also a `python3 -I -c` line, so that prefix must not be the key.
- When the runbook holds no such command, or more than one, the helper fails with a message that says so.
- It passes a fixed environment: `PATH`, `HOME`, `CLAUDE_CONFIG_DIR` and `TRANSCRIPT_CONFIG_DIRS_FILE`, and nothing else. An inherited `PYTHONSAFEPATH` then cannot hide a dropped `-I` (row 38).

*The cross-check corpus, shared by the next two functions.* It starts from `_two_declared_roots`.
- The active root's `projects` folder is removed.
- The declared root holds one match in each of two matching projects.
- The declared root also holds four decoys, which carry the literal where the command must not count it:
  - a transcript in a project whose name does not match;
  - a file of another extension inside a matching project;
  - a regular file that sits beside the project folders under a matching name;
  - a nested `<session>/subagents/*.jsonl` transcript inside a matching project, as real project folders hold.
- The declared-roots file gains a second line that names a missing path.
- The builder writes the same record to every match and decoy, and asserts after each write that the file's bytes hold the literal once. A decoy that loses the literal then fails the test instead of passing unnoticed. The test module spells the literal out and does not take it from the runbook.
- The record comes from the repo's own `ask_record` and `question_spec` builders, written as compact JSON. `_write_jsonl` puts a space after each colon, and the literal has none.

*The cross-check function.* It and the stop function run the command from a folder that holds a planted `argparse.py`, which exits with its own message. They replace only the interpreter and the scripts folder. This one asserts:
- Exit 0, stdout exactly `[0, 2] 2`, and one `declared root 2 unreadable` line on stderr.
- An extraction over the same corpus, without `--preview`, whose header says `2 roots` and whose `ask_user_question_calls` is 2. The exact 2 also keeps the sum-against-count comparison from passing on an extractor that counted nothing.
- The same command with `-I` taken out exits with the planted module's message, which shows that the plant works in this environment.

*The stop function.* It is one parametrized function, with a case for each shape in rows 44 and 45. Each case breaks one entry of the declared root:

| Broken entry | Stderr names |
|---|---|
| the `projects` folder, mode 000 | `PermissionError` and that folder |
| a matching project folder, mode 000 | `PermissionError` and that folder |
| a matching project folder, mode 0444 | `PermissionError` and the transcript inside it |
| a transcript, mode 000 | `PermissionError` and that transcript |
| a folder named `*.jsonl` in a matching project | `IsADirectoryError` and that folder |
| a link to nothing named `*.jsonl` in a matching project | `FileNotFoundError` and that link |

- In every case the command first exits 0 with `[0, 2] 2`, and after the break it exits non-zero with the stderr shown.
- A case that changes a mode restores it in a `finally`, and skips when run as root, as the existing permission tests do.
- The first two cases cannot avoid the permission change. Once the command reads a missing or non-folder path as empty, permission is the only thing that still separates `iterdir` from `glob`.
- The 0444 case is separate from the mode-000 one, because at mode 000 `iterdir` fails first. Only at 0444 would an `is_file()` condition lose a real transcript with no error (row 47).

*The step-2 function.* It runs the runbook's `find` line with `HOME` set to a scratch folder, once per shape in row 32.
- A real folder of mode 700 prints its path.
- A `0755` folder, a link to a 700 folder, a regular file of mode 700 and a missing folder each print nothing on stdout.
- Every shape exits 0.
- Each shape gets its mode from an explicit `chmod`, so neither the umask nor an inherited bit changes what `-perm 700` compares.
- It runs the system `find`, because the fixed environment leaves out the function that the harness puts in a session. Row 48 covers that one, by hand.

*Reuse.*
- `SCRIPTS_DIR` comes from `helpers`, as `REPO_ROOT` and `SKILLS_DIR` already do.
- `_two_declared_roots` comes from `.conftest`. `ask_record`, `question_spec`, `run_main`, `stub_git_check` and `written_lines` come from `._correction_candidates_helpers`. Both imports are relative, as `.claude/rules/test-tree-packaging.md` requires.
- The cross-check function calls `stub_git_check` itself, because the helper module's autouse fixture does not reach a file that does not import it.

Everything else stays unpinned. That includes step 5's bullet on a failure before any listing. Verification step 5 has a session that reaches it, and the PR body says that only that read checks it. No text pin can see a sentence elsewhere in the runbook that contradicts a pinned one, so Verification step 5's read is the only check for that.

## Critical files

One dispatch covers all four files, since the tests quote both instruction files and the changelog entry describes them.

- `docs/transcript-analysis.md` — § "Running on each machine", steps 2, 3, 5 and 6, and the terminal-route bullet that gives the order of the hand-overs. Reuse `scope.resolve_scan_roots` through the cross-check command, and follow step 5's existing `python3 -I -c` file check for form.
- `claude-skills/skills/correction-labels/SKILL.md` — the Step 0 bullet on the exclusion question, the first bullet after Step 1's totals line with its new sub-bullet, and Step 5's deletion list. `/skill-review` caps the file at 19,000 characters, and it is 15,996 now.
- `claude/.claude/scripts/tests/test_transcript_analysis_correction_candidates_routing.py` — four new test functions, their shared helpers and corpus, one changed assertion, the imports and the docstring.
- `CHANGELOG.md` — one new entry, first under `### Changed` in `[Unreleased]`.

Projected diff: about 315 changed lines, additions plus deletions, in a range of 290 to 330, of which about 250 are in the test file, about 60 in the two instruction files and about 4 in `CHANGELOG.md`. This is an estimate, not a measurement.
- *The measure.* Additions plus deletions is what `/plan-it` defines for this line (row 69), and it is the insertions and deletions of `git diff --shortstat` added together. The earlier totals of 290 and 305 named no measure. They may have counted additions only, which reads about 15 lines lower.
- *The low end.* The architect worked the test file out line by line in round 6, new pins included, and counted about 230 lines by hand. The instruction edits count about 58 and the changelog entry about 4. That text was never saved, run or measured by a tool.
- *The middle.* The low end plus about 15 lines, for the docstrings and comments the worked text left out, is about 307. Round 7's SDET reviewer drafted the test text outside the tree, did not run it, and diffed it against the current file. Their total with the changelog entry is about 312 to 323.
- *The high end.* Round 6's SDET reviewer counted about 320 part by part, before the new pins. The pins, the merged route-list edit and the changelog entry add about 9 to that.

A diff above 320 by this measure goes back to the engineer before the commit, with the cuts below in this order. They accepted about 290 with a ceiling of about 320 (row 51). The middle of the range is only about 5 lines under that ceiling and the top passes it, so expect that this rule may apply. If they meant additions only, this measure is the stricter one, so it lets nothing through that theirs would stop. Each cut gives up some of the coverage that row 41 keeps, so none is made without their word. The prices are the ones round 7's SDET reviewer read off that draft, so the real ones can differ.
1. The stop function's unreadable-transcript case, about 1 line. No edit in Verification step 1 reaches it.
2. The step-2 function's missing-folder shape, about 1 line. No edit reaches it either. Row 32 names this shape.
3. The stop function's stray-folder and broken-link cases, about 6 lines. The one edit that reaches them also fails the 0444 case.
4. The cross-check function's run without `-I`, about 2 lines. It is the only lasting check that the planted module takes effect. Without it, a later change to the helper's working folder could make the `-I` test pass on nothing.
5. The cross-check function's extraction run, about 8 lines with its imports. It is the only lasting test that ties the command's count to the extractor's. Verification step 3 makes the same comparison by hand, once.

Cuts 1 to 3 free about 8 lines. They take the top of the range to about 322, which is still above 320. A diff above about 328 therefore also needs cut 4, and one above about 330 also needs cut 5.

The PR body must state the actual diff beside the 290 and the 320, name the measure, and say that the top of the range passed the ceiling.

## Verification

1. Run `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py`.
   - It must select the routing test, because this change edits that file. The three `.md` edits select nothing (row 28).
   - It must pass. This local run is the macOS check of the step-2 function.
   - CI's `tests` check covers Linux, the `correction-labels` contract test and the doc cross-reference tests. Its skip summary must not list any case of the stop function.
   - Show that the four new functions can fail. Make each edit below in the runbook, or in the labels skill where the item says so. See the named failure, then restore the line.
     - Edits that the cross-check and stop functions both fail on, because both start from the shared corpus:
       - Drop `-I`. The output shows the planted module's message, not a missing command.
       - Drop the `fnmatchcase` condition. The decoy is the project whose name does not match.
       - Drop the `.jsonl` condition. The decoys are the file of another extension and the session folder.
       - Drop `root.is_dir()`. The shape is the active root with no `projects` folder.
       - Drop `project.is_dir()`. The decoy is the regular file beside the project folders.
       - Change `project.iterdir()` to `project.rglob('*')`. The decoy is the nested transcript.
     - Edits that the stop function fails on:
       - Change `root.iterdir()` to `root.glob('*')`: the `projects` case.
       - Change `project.iterdir()` to `project.glob('*')`: the mode-000 project case.
       - Add `path.is_file()` to the transcript condition: the 0444 case, and the two cases that are not files.
     - Edits that the cross-check function's text pins fail on, each made alone:
       - Delete the route list's order line.
       - Delete the line that opens step 3's check, which runs it after every preview.
       - Delete step 5's run-again line.
       - Delete step 5's one-line rule.
       - Delete the line of step 3's stop rule that bars offering to delete a transcript.
       - Add a word to the end of that rule's last line. This one edit stands for every new pin of adjacent lines, because they share one comparison.
     - Edit that the folder-notice function fails on: in the labels skill, add a word to the end of Step 0's bullet.
     - Edits that the step-2 function fails on. The text pin fails on each as well:
       - Drop `-type d`: the regular file.
       - Drop `-perm 700`, or loosen it to `-perm -700`: the `0755` folder.
       - Add `-L` after `find`: the link (row 49).
   - No edit above reaches the unreadable-transcript case or the missing folder. Each only shows that the command behaves as the runbook says.
   - The text pin is the only guard on two edits to step 2's command: dropping `-maxdepth 1`, and widening the `-name` value in a way that keeps the helper's key, such as `correction-candidates*`. A changed value that loses the key also fails the helper's lookup.
2. `scripts/venv-run.sh ruff check claude/.claude/ claude-skills/ plugins/ evals/`.
3. Run the cross-check command, copied from the edited runbook, on two synthetic corpora set up as `docs/transcript-analysis.md` § "Testing against a synthetic corpus" describes, with `CLAUDE_CONFIG_DIR`, `TRANSCRIPT_CONFIG_DIRS_FILE` and `HOME` all pointing into a scratch folder. Use this worktree's scripts folder as the first argument, and write the transcripts as compact JSON.
   - Several roots. Declare four lines, in this order: a valid root that holds a matching project with a known number of `AskUserQuestion` calls, a valid root with no matching project, a path that does not exist, and the active config directory itself. Give the active root a matching project, and a name that sorts after a declared root's.
     - Expect exit 0, three totals with 0 for the root that has no match, the right sum, no path on stdout, and one `declared root 3 unreadable` line.
     - The totals must follow the print order of the extractor's `scanning root` lines, whose numbers are then out of order.
   - One root, with no declared-roots file. Expect exit 0, one total, and a `1 root` header from the extractor.
   - On each corpus, run `correction-candidates` too. Its header's root count must equal the number of totals, and its `ask_user_question_calls` must not exceed the sum.
   - Then set one matching project folder of the first corpus to mode 000, and run step 3's preview and the command with a new `--out` name. Expect the preview to exit 0, the command to exit non-zero, and no new file in the output folder.
   - Run that preview again with an `--out` name that already exists. Expect exit 2 (row 64).
4. `grep -n "read guard is armed on this machine\|root's absolute path\|Report the engineer's answer on the read guard" docs/transcript-analysis.md` prints nothing. The three patterns match steps 3, 5 and 6 as they stand now.
5. Read steps 2 to 6 and the labels skill's Steps 0, 1 and 5, with the route list above step 1, as twelve sessions:
   - The default folder exists with mode 700. No step asks separately about the folder, the read guard or a root path, and one reply to step 3 covers the families and the folder.
   - The same folder, and the engineer replies that the families are right but they are not sure about the folder. The run stops, and step 2's question follows.
   - The default folder is absent, or has a looser mode. Step 2 asks its question, and nothing in the reuse sub-bullet contradicts it.
   - The first repo name has a project folder that cannot be listed. The command stops in step 3, before any question and before any file. Once the engineer says that the folder is fixed, step 3 starts over for both names.
   - The second repo name's only project folder cannot be read. Its preview ends in the zero-session warning, and the command stops before the engineer is asked whether that name ever existed.
   - Step 3's command passes, and a project folder's mode changes before step 5. The second run stops, the engineer deletes both files, and step 3 starts over under the same names. Within that session and on that date, no path through the text goes on with an old file.
   - Step 3's command passes, and in step 5 the session types a first argument that names the wrong folder. The command fails before it lists any entry. The session stops and keeps both files. On the engineer's word it runs step 5's check again, and it does not start step 3 over. Step 5's run-again line brings only the root-count, stderr and no-deletion rules to this stop, and nothing in that line or in step 3's restart sentence reads as starting step 3 over here.
   - The terminal route, with both previews pasted back. The session runs the check itself for both globs before it asks for the families confirmation, and hands over no extraction before that reply. The route list and step 3 give the same order.
   - The engineer rejects a family and gives another glob, or declares another account after a `1 root` header. The preview runs again, and so does the check, with the new glob or the new root list, before anything more is asked.
   - `/correction-labels` with a batch to dispatch, started by a request that already says "go ahead". The folder notice comes with the totals line, and the run waits for a later message.
   - The same labels run, and the engineer replies "go ahead, though I am not sure about that folder". The run stops at Step 1, dispatches nothing and gives Step 5's list.
   - `/correction-labels` with no batch to dispatch. No folder question appears, and the notice comes with the deletion list.
6. Run `/skill-review` on the `SKILL.md` edit, and check its size with `wc -m`.

## Out of scope

Accepted risks, to name in the PR body. Each applies to everyone who installs this repository, not only to the engineer who asked:
- The folder can start being synced or backed up after the first answer, and without its owner doing anything, such as through a managed backup agent or an operating-system default. The question is not asked again. Step 3's message says on every run that this run neither asked nor checked. Deleting a file does not recall a copy already taken.
- A folder with mode 700 passes step 2 even when no answer was ever given for it: one made by hand with that mode, one copied with its mode from another machine, or one made by a session that skipped the question. Step 3's confirmation is the check on that.
- The mode bullet tells the engineer how to end the question. A `chmod 700` on the default folder stops it on later runs with no exclusion answer, even when something syncs `$HOME`. Step 3's confirmation is again the only check.
- A bare "yes" to step 3 accepts a reused folder along with the families, while step 2 says that a bare "yes" is not a path. The engineer chose the single confirmation (row 17).
- A reused folder holds the raw files of earlier runs until the engineer deletes them. A sync or backup that starts later takes all of them, not only this run's. The step-3 notice lists the entries.
- An entry that becomes unreadable between step 3's check and the end of step 5 leaves raw files that may lack sessions, until the engineer deletes them. `/correction-labels` accepts such a file (row 53). The preview's refusal of an old file helps only a restart that types the old names. One in a new session or on a later date can type new names. The restart also asks step 3's questions again in that run.
- An archived session that the extractor cannot read is skipped with no message. The extracted file then lacks it, and neither run of the check can show that. The entry on the archive at the end of this section says whose decision that is.
- `/correction-labels` no longer gets an explicit exclusion answer for any folder. A plain go-ahead accepts the folder, and Step 1's message says so. On a run with no batch to dispatch, the notice first comes with the deletion list, after the files were read.
- An account that was never declared, on a machine with two or more roots, is no longer caught by the engineer's own count of paths in step 5. The header's root count in step 3 is what shows it.
- A declared account the engineer no longer means to pool is read without its path being shown. The engineer sees the root count and the families, and neither says which account a session came from. The numbers on the `scanning root` lines are not line numbers in the declared-roots file (row 26).
- Equal counts over different roots pass the count check. This can happen on the terminal route, or when the declared-roots file or the environment changes between the extractor's run and the command's.

Left as they are:
- Step 3's question on a `1 root` header, whether the machine runs other accounts.
  - It repeats on a one-account machine.
  - It is not one of the questions the engineer named.
  - No output can show an undeclared account, so no check can replace it.
- The zero-session stop, which asks whether a repo name ever existed on this machine.
  - It repeats on every run on a machine that holds sessions under one name only.
  - It is not one of the questions the Context lists.
  - Its answer can change, because a later clone can add the name.
  - It accepts a false answer when the name's only folder cannot be read, and the run then skips the name (row 57). Step 3's check now stops first on such a folder. One known case is left, on a machine with one root: a `projects` folder that can be listed but not searched (row 43).
- The runbook's question for a folder other than the default. The engineer names such a folder in that run, and the answer comes with the name.
- Step 6's questions on zero counts, failed relations and the multi-select spot check, whose answers depend on the file just written.
- The order of the bullets in `correction-labels/SKILL.md` Step 0.
- `correction_candidates.py`, `correction_labels.py`, the `correction-labels` contract test and `claude-skills/skills/transcript-analysis/SKILL.md`.
- An existing gap in the cross-check, which the PR body must raise. The extractor also reads archived transcripts (`docs/transcript-analysis.md` § "Archived transcripts"). The cross-check reads live ones only. This holds before and after the change, and it has two effects on a machine with archived sessions of this repo:
  - A false stop. The count can include archived sessions that the sum leaves out, so the sum can fall below the count and stop a correct run.
  - A silent skip. The extractor skips an archived session it cannot read (row 68), and that session's calls are in neither number, so nothing stops. "An unreadable entry stops the run before any raw text is written" is therefore true of live transcripts and not of the archive.
  - Whether the cross-check should cover the archive is the engineer's decision. This plan does not add it.
