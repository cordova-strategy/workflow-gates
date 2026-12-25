# Redirect check output to a file

## Context

Agents that run a test, lint or build command redirect its output to a file instead of putting it into their context.

Ask: "Hold on it should be redirected to a file right and not put into agent context"

Problem: agents pipe check commands through `tail` or `head`. The trimmed lines are discarded before the harness can save them, and the pipeline reports the exit status of `tail` rather than the check's. A failure in the middle of the output is then lost, and the agent has to run the whole check again to see it.

Why now: this happened on a run of this repo's own test selection, where the kept last lines said a pass had failed but the failing test's detail had been cut off.

Intended outcome: every agent, subagents included, follows one rule that sends check output to a file, reads the exit code, and searches the file for what it needs.

## Approach

One new Agent Core rule in the global `CLAUDE.md` has every agent that loads it run a check as `<check> > <file> 2>&1`, take the exit code from the tool result, and search the file for the failure. The run-inline section of `subagent-delegation` defers to that rule. In a permission mode that prompts, the redirected check needs an approval even where a rule allows the bare check, and the engineer accepted that cost (rows 21 and 22). When the redirected check or `mktemp -d` is denied, the agent asks the engineer how to proceed. It does not retry the denied call or run the check, in any form, unless the answer allows it. Where it cannot ask, the check stays unrun (rows 33, 34, 43 and 46).

The run-inline section also has each command lead with its `cd` in the same call, joined with `&&`. A check run in that form cannot pass in a tree its path does not name (rows 52 to 54). The form binds only an agent that has loaded that skill. It does not reach a dispatched agent such as `code-writer`, which has no `Skill` tool. If such an agent runs a check with no leading `cd` into the changed tree, the check runs wherever that call starts and can still pass in the wrong tree (rows 56 to 58).

Two other sets of texts change:
- `code-writer`'s file-writing rule changes, because the new rule would contradict it.
- The guides for two transcript tools change, because the new rule would make them misleading. Those tools take the failed count from a check's tool result.

**Root problem.** An agent that pipes a check to `tail` or `head` loses the lines it did not keep and the check's exit code, and what it did keep still lands in its context.

**Givens:**
- G1. For a foreground command, the harness puts output into the agent's context up to a limit and saves only an overflow to a file. The vendor owns this behavior.
- G2. A pipeline reports the exit status of its last command unless the shell sets `pipefail`. The shell imposes this.
- G3. The built-in `Explore` and `Plan` agents do not load the global `CLAUDE.md`. The vendor owns this behavior.

**Mechanisms:**
- **M1.** Add the rule bullet to `claude/.claude/CLAUDE.md`, Agent Core § Working Style. It is the only full statement of the rule.
  anchors: root, row1, row2, row3, row4, row5, row6, row7, row8, row10, row21, row22, row23, row24, row25, row29, row33, row34, row35, row38, row42, row43, row46, row47, row48
- **M2.** Rework the "Heavy command output — run inline" section of `subagent-delegation/SKILL.md` so it defers to M1 and gives a command and its `cd` one call. The heading and the "never delegate" rule stay.
  anchors: row2, row11, row12, row30, row49, row50, row52, row53, row54, row55, row56, row57, row58
- **M3.** Add one sub-bullet to `code-writer.md` saying a check's redirect is not a file change under its Edit/Write rule, and one test that pins it.
  anchors: row13, row28
- **M4.** Add one `_PLACEMENTS` row that fails if the rule leaves Agent Core.
  anchors: row2, row14
- **M5.** State in three reading guides how redirected runs skew the failed count, point one more skill at that caveat, and pin the stated behavior with fixtures.
  anchors: row15, row16, row20, row26, row27, row39, row50, row55
- **M6.** Add a CHANGELOG entry that states the permission cost and what a denial leads to.
  anchors: row17, row21, row22, row32, row33, row34, row36, row43, row46

**Rows:**
1. A check's output goes to a file and not into the agent's context. [engineer-verified: "Hold on it should be redirected to a file right and not put into agent context"] anchors: root
2. The rule lives in the global `CLAUDE.md`. [engineer-verified: "Global CLAUDE.md (Recommended)"] anchors: root
3. This change ships prose and no hook. [engineer-verified: "Prose first (Recommended)"] anchors: root
4. The rule covers test, lint, typecheck and build commands, not every long command. [unverified: the session's default; the engineer's typed answer did not address scope] anchors: root
5. A plain redirect keeps the exit code with no extra syntax. A command that failed with status 3 under `> <file> 2>&1` returned only `Exit code 3`. The same command piped to `tail -n 1` returned its last line and no error. [verified: both commands run this session on Claude Code] anchors: row1, G2
6. The lighter ways to keep a piped check honest each fail row 1:
   - `pipefail` with `| tail` keeps the exit code but still drops lines and puts the rest in context.
   - `| tee <file> | tail` keeps the lines but still puts output in context and reports the status of `tail`.
   - Relying on the harness's own saved file covers only output over its limit, 30,000 bytes when last bisected. Smaller output enters context whole.

   [verified: G2; `claude-skills/skills/subagent-delegation/REFERENCES.md`:10-15] anchors: row1, G1 — superseded by row25: the 30,000-byte limit read as fixed
7. A wrapper script that picks the file and prints the exit code is heavier than the task needs. It adds a script and its tests, and row 5's one-line redirect already does the work. The re-count in Out of scope is the point to revisit it. [verified: row 5's run] anchors: row3, row5
8. One directory per agent from `mktemp -d`, then a new file name for each run, keeps parallel agents and repeat runs apart.
   - Writing the printed path out literally avoids a `$(...)` assignment, a shape the worktree guard has refused. [verified: `docs/worktree-bash-guard.md`:23]
   - The `"${TMPDIR:-/tmp}/<prefix>.XXXXXX"` template is the form two skills already use for scratch files. [verified: `claude-skills/skills/code-review/SKILL.md`:537; `claude-skills/skills/pr-description/SKILL.md`:209]
   - A Linux probe of the Claude Code sandbox could write to `$TMPDIR` and not to a literal `/tmp` path, so a hardcoded `/tmp` is the weaker choice. [verified: `docs/case-studies/claude-code-sandbox-write-boundary.md`:364-365]
   - The recipe needs no git repository.

   anchors: row1 — superseded by row23: the `"${TMPDIR:-/tmp}/<prefix>.XXXXXX"` template as the form to use
9. Eight reviewer agent files name their own `/tmp/<name>.XXXXXX` directory, and a hook denies those agents a redirect to a target outside `/tmp`. The bullet's "or use the one your agent file names" keeps them on it. [verified: `claude/.claude/agents/staff-sdet.md`:72; `claude/.claude/hooks/deny-reviewer-tree-mutation.sh`:691-693; the case study in row 8, :159-166] anchors: row8 — superseded by row24: the wording "or use the one your agent file names"
10. The bullet fits both length limits. The file is 171 lines and 29,454 bytes, against 200 lines and 31,872 bytes. The bullet adds 3 lines and roughly 650 bytes. [verified: `wc` this session; `claude/.claude/hooks/check-claude-md-length.sh`:82, :146] [unverified: the 650 is a hand count; Verification step 2 measures it] anchors: row2 — superseded by row38: the count of 3 added lines, the 650-byte estimate and its unverified tag
11. The run-inline section is reconciled, not replaced.
    - Its overflow bullet stays for commands the rule does not cover, such as setup commands. [verified: `subagent-delegation/SKILL.md`:92-99]
    - Its chained-command option stays only as an `&&` chain with one redirect per check, because a single trailing redirect captures only the last command. [verified: `subagent-delegation/SKILL.md`:87-89]
    - The file is 17,481 characters against a cap of 19,000. [verified: `wc -m` this session; `claude/.claude/hooks/check-skill-length.sh`:143]

    anchors: row2
12. `ready-for-review/SKILL.md`:66 cites the run-inline heading and inherits the rule, so it needs no edit. `measure-check-output/SKILL.md`:56 already prescribes the same redirect. [verified: both lines read this session] anchors: row11
13. `code-writer` runs checks, and its charter says to change files "never through Bash" and to "Create a new file with Write". Read literally, that bars the redirect. Its self-review hook counts only Edit and Write calls, so a log file does not disturb that check. [verified: `claude/.claude/agents/code-writer.md`:25-41; `claude/.claude/hooks/evaluate-code-writer-self-review.py`:452-454] anchors: row2
14. The groups record sends a prose-only rule whose trigger can arise in a subagent to Agent Core, and recent rule additions pinned their placement with a row. The record also says any Agent Core change reopens its residuals section, so Verification step 8 checks that section. [verified: `docs/design-decisions/global-claude-md-agent-core-and-main-session-groups.md`:20, :102-122; `claude/.claude/hooks/tests/test_global_claude_md_groups.py`:98-101] anchors: row2
15. `fail-seq` and `friction-count` take the failed count from the test command's own tool result and use 0 when it holds none. A redirected failing run's result is the text `Exit code <n>` alone, so both can read it as passing. [verified: `claude/.claude/scripts/transcript_analysis/fail_seq.py`:93-95; `claude/.claude/scripts/transcript_analysis/friction_count.py`:103-106; this session's transcript record of row 5's run] anchors: row1
16. Documenting that limit is enough for this change, and a parser fix waits for the re-count.
    - Neither reader gates anything. `fail-seq` is a report, and the nudge that reads `friction-count` is off by default. [verified: `docs/error-mode-nudge.md`:9-23]
    - A parser fix has to recognize the command shapes agents write under this rule, and none have been observed yet. The agent's later search of a file named `pytest.log` would also match the test-runner pattern and count as a second run. [verified: `fail_seq.py`:17-19]

    anchors: row3, row15
17. A change to a global `CLAUDE.md` rule gets a CHANGELOG entry. [verified: `git show --stat` of the two latest rule additions, #1592 and #1614] anchors: row2
18. In a permission mode that prompts, the redirect or the `mktemp` call may prompt where a consumer's exact-match allow rule covered the bare check. The shipped `permissions.allow` list holds no check command, so nothing in this repo's settings regresses. [verified: `claude/.claude/settings.json`:3-36] [unverified: how the harness matches an allow rule against a redirected command] anchors: row1 — superseded by row22: "may prompt", and the unverified tag — superseded by row32: "so nothing in this repo's settings regresses"
19. The wording names no Claude Code setting or tool, so it holds under other harnesses. Whether Cursor loads the global `CLAUDE.md` is not established. [verified: `docs/cursor-adapter.md`:170] anchors: row2
20. The redirected-run warnings in the three reading guides stays in this plan's scope. [engineer-verified: "Keep the warnings"] anchors: root
21. The approval prompts this rule causes are accepted. [engineer-verified: "Accept the prompts (Recommended)"] anchors: root
22. An allow rule for the bare check does not cover its redirected form. With `Bash(./check.sh)` as the only allow rule, headless sessions behaved as follows:
    - Default mode ran `./check.sh`. It denied `./check.sh` redirected to a temp directory, to the working directory, and after a `cd`. It also denied `mktemp -d "${TMPDIR:-/tmp}/checks.XXXXXX"`, because it cannot check a variable in braces.
    - acceptEdits mode denied the same calls, except the redirect into the working directory, which ran.

    [verified: the session's `claude -p` probe on Claude Code 2.1.354] [unverified: auto mode, which was not probed this way] anchors: row21
23. The default directory comes from a bare `mktemp -d`.
    - It holds no variable for the brace check to refuse. Its text never changes, so one exact allow rule can name it. [unverified: whether a prompting mode still holds it; Verification step 6 records that]
    - Three skills already use the bare form. [verified: `claude-skills/skills/transcript-narrative/SKILL.md`:97; `claude-skills/skills/error-mode-analysis/SKILL.md`:97; `claude-skills/skills/review-loop-cost-audit/SKILL.md`:108]
    - macOS accepts it without a template, although `claude/.claude/rules/shell-script-conventions.md`:33 says BSD `mktemp` needs one. [verified: macOS `man mktemp`, "if only the -d flag is passed mktemp behaves as if -t tmp was supplied"]
    - macOS picks the per-user temp directory before `$TMPDIR`, so a sandbox that allows only `$TMPDIR` could refuse it. That failure is visible when it happens. [verified: the same manual page] [unverified: no macOS sandbox was probed]

    anchors: row8, row22 — superseded by row36: the unverified tag on whether a prompting mode still holds it
24. An agent file's own scratch directory takes precedence over the default. A hook denies the eight reviewer agents and `plan-architect` a redirect outside `/tmp`, and a bare `mktemp -d` on macOS lands outside it. All nine files name a `/tmp` directory. [verified: `claude/.claude/hooks/deny-reviewer-tree-mutation.sh`:683-694; `claude/.claude/agents/plan-architect.md`:46; row 9's files] anchors: row9, row23
25. Two harness facilities also move output out of context, and neither replaces the rule.
    - The `bashOutputMaxChars` setting can lower the inline limit to 4,000 characters and no further. Most check output measured for this repo is smaller than that. The setting is described for successful commands only, applies to every Bash command, and does not stop a pipe to `tail`.
    - A background run sends all output to a harness file and reports the exit code in a later notification. It costs a turn, names a harness-specific parameter that row 19 avoids, and does not stop a pipe to `tail`.

    [verified: the setting's description in the Claude Code 2.1.354 binary; `claude-skills/skills/subagent-delegation/REFERENCES.md`:29-32; a background probe in `/plan-review` round 1] anchors: row1, G1
26. Redirected runs can also raise the failed count. Both readers match the runner's name anywhere in a Bash command, so each search of a log such as `pytest.log` counts as its own run and takes the "N failed" its result shows. One failing run searched twice reads as `0 1 1`. A log whose path does not name the runner is not counted. [verified: `fail_seq.py`:17-20, :79-95; `friction_count.py`:90-106; both patterns run on these commands] anchors: row15 — superseded by row39: "match the runner's name anywhere in a Bash command"
27. Three more skills run `fail-seq`, and one of them needs an edit.
    - `transcript-narrative` restates the reading rule, so it gains a pointer to the caveat. [verified: `claude-skills/skills/transcript-narrative/SKILL.md`:80]
    - `review-loop-cost-audit` stays as it is. It sends its reader to `transcript-analysis/SKILL.md` § "Caveats", where the warning goes, and its report must name each caveat that applied. It is over the length cap, so it cannot grow. [verified: `claude-skills/skills/review-loop-cost-audit/SKILL.md`:15, :159; `wc -m`]
    - `error-mode-analysis` stays as it is, because it states no reading rule. [verified: `claude-skills/skills/error-mode-analysis/SKILL.md`:27-41]

    anchors: row15, row20
28. The `code-writer` sub-bullet needs its own pin. No existing test fails if a later trim drops it or its "outside the repository" limit, and an in-repository redirect would escape the self-review hook. [verified: `claude-skills/skills/tests/test_agent_body_pins.py`:65-118; row 13's hook lines] anchors: row13
29. Check logs stay on disk until the operating system clears its temp directory, and no step deletes them. `mktemp -d` creates the directory with mode 0700, so other local users cannot read them. The harness already leaves overflowing output on disk. [verified: `claude-skills/skills/transcript-narrative/SKILL.md`:99; G1] anchors: row8
30. A `cd` and a redirect belong in separate calls. The harness carries the message "Commands that change directories and write via output redirection require explicit approval". The combined form was denied in row 22's probe, but so was the redirect alone, so the `cd`'s own effect is not isolated. A subagent whose `cd` does not carry over still has to combine them when it works outside its starting directory, and row 21 accepts that prompt. [verified: the Claude Code 2.1.354 binary; row 22] anchors: row11, row22 — superseded by row49: a subagent as the only case that combines them — superseded by row52: the separate call
31. Whether agents follow the rule is left to the later re-count by choice. A headless trial could load an unmerged `CLAUDE.md`, as `evals/measure_main_session_rule_adherence.py` does. That harness scores Main session rules, so this rule would need its own prompt, scorer and baseline. [verified: `evals/measure_main_session_rule_adherence.py`:1-4, :1358-1377, :2977] anchors: row3
32. This repository's own settings do lose coverage. Its project settings allow three bare checks by exact match, and none of those rules covers the redirected form. The CHANGELOG entry says so, and no allow rule changes. [verified: `.claude/settings.json`:9-13; row 22, whose probed rule has the same exact-match form] [unverified: the three rules were not probed themselves] anchors: row21, row22
33. The design is the redirect, and an agent whose call is denied asks. [engineer-verified: "Yes go ahead with redirect plus asking when denied"] anchors: root
34. The denial text says more than row 33's quote states, and row 43 keeps those additions in scope:
    - It covers a denied `mktemp -d` as well as a denied redirected check.
    - Until the engineer answers, it bars the denied call and the check in any form. That rules out sending the identical call again, a plain run and a background run. After a denied `mktemp -d`, it rules out making a directory another way and running the check at all.
    - A dispatched agent reports the denial to the agent that dispatched it. Agent Core already gives "ask" that meaning for a dispatched agent, so the bullet does not repeat it. [verified: `claude/.claude/CLAUDE.md`:3]
    - The main session asks about a denial that a dispatched agent reports. Agent Core does not say so, and it makes a report data and not an instruction. The bullet therefore names the case with "for you or an agent you dispatched". [verified: `claude/.claude/CLAUDE.md`:3, :10]
    - An agent that cannot ask, as in an unattended session, reports the denial and leaves the check unrun. That holds even where an allow rule covers the plain check, so for such a session the cost is a skipped check and not only a prompt. No setting that restores the check has been verified.

    [unverified: the bar on sending the identical call again is this plan's addition, because the question behind row 43 named only other forms of the check] anchors: row22, row33, row43 — superseded by row46: "Until the engineer answers", and the unverified tag
35. No check log goes inside a repository working tree. Row 22 shows acceptEdits mode runs that redirect with no prompt, so without this limit an agent could drift to it. The log would then sit as an untracked file in a consumer's repository. [verified: row 22's probe] anchors: row8, row22
36. In default and acceptEdits mode, a bare `mktemp -d` needs its own approval unless an allow rule covers `Bash(mktemp -d)`. Headless sessions denied it in both modes with no allow rule, and denied it in neither with that rule. [verified: the session's `claude -p` probe on Claude Code 2.1.354, one run for each mode with and without the rule, its command and result read back from the session transcript] anchors: row21, row23
37. Exact `ask` and `deny` rules for a check do match its redirected form, unlike an allow rule. In the probed mode, the redirect therefore skips no such restriction. [verified: the `/code-review` probe on Claude Code 2.1.358 in acceptEdits mode, as that round's dispositions record it] anchors: row22
38. The changed files fit their limits.
    - The global `CLAUDE.md` is 175 lines and 30,301 bytes, against 200 and 31,872. Row 34's text adds 128 bytes and no line.
    - `subagent-delegation/SKILL.md` is 17,789 characters and `transcript-analysis/SKILL.md` is 18,993, each against 19,000.

    [verified: `wc` on the committed files, and on the old and new denial lines] anchors: row2, row34 — superseded by row48: the 128 bytes that row 34's text adds — superseded by row50: the character counts of the two skills
39. Both readers match the runner's name only as a whole word. A log named `pytest.log` counts as a run, and one named `pytest_run.log` does not. The committed docs say "as a whole word", and a regex test covers both sides of the name. [verified: `fail_seq.py`:17-19; `claude/.claude/scripts/tests/test_transcript_fail_seq.py`:54-56] anchors: row15
40. `select-tests.py` runs only part of the evidence for this diff.
    - It picks the four changed test files, `test_agent_roster.py`, `test_review_dispatch_contracts.py` and its two repository checks.
    - It leaves the citation-grammar tests and the doc checks to CI, because no changed `SKILL.md`, `CLAUDE.md` or `docs/` path leads to a test.

    [verified: read, not run: `claude/.claude/scripts/select-tests.py`:80-92; `claude/.claude/scripts/_named_tests.py`:57-60, :90, :239-247, :336-372] anchors: row14, row28
41. Two outcomes of the recipe stay open, and the denial text does not settle either.
    - The log sits outside the working directory, so in a mode that prompts, searching it may need its own approval. The denial text does not name the search. An unattended agent denied that search has the exit code and no failure detail.
    - Row 23's macOS sandbox may refuse the bare `mktemp -d`. An agent may read that write error as an ordinary failure and not as a denial, and then not ask.

    The text is not widened to cover them, because row 43 lists what it covers and no run has shown either outcome. [unverified: no probe covered either] anchors: row22, row23, row43
42. No check log goes inside a repository working tree stays in this plan's scope. [engineer-verified: "Keep both (Recommended)"] anchors: root
43. The denial handling beyond row 33's quote (a denied `mktemp -d`, no other form of the check, a subagent reporting to the main session, an unattended check staying unrun) stays in this plan's scope. [engineer-verified: "Keep both (Recommended)"] anchors: root
44. The recipe works from a dispatched agent. Two `code-writer` dispatches used it in this worktree, from a session in auto mode.
    - `mktemp -d` printed a path both times.
    - A failing `pytest` run redirected there returned only `Exit code 1`, and a passing one returned no output.
    - Searches of those logs, outside the working directory, returned their matches.
    - A redirected run still going after 180 seconds moved to the background. Its completion notice gave the exit code.

    None of these calls was denied, so the runs show nothing about a mode that prompts. [verified: the two dispatches' transcripts, on Claude Code 2.1.354 and 2.1.358] anchors: row5, row23
45. No run has observed what an agent does after a denial.
    - One headless run for each denial case could catch wording that fails outright. It could not show that agents follow the rule, so it stays out of scope with row 31's trial.
    - The CHANGELOG therefore says what the rule tells an agent to do, and the PR body lists the behavior as not probed.

    [unverified: agent behavior after a denial] anchors: row31, row34
46. After a denial, the agent does not retry the denied call or run the check, in any form, unless the engineer's answer allows it. [engineer-verified: "Fix it (Recommended)"] anchors: root
47. Under row 46, an answer frees only the call or form it allows. A refusal, a question back or an unrelated reply allows nothing, so the hold stays. [verified: `claude/.claude/CLAUDE.md`:85, "in any form, unless their answer allows it"] anchors: row34, row46
48. With row 46's wording, the global `CLAUDE.md` is 175 lines and 30,441 bytes. That is 140 bytes more than row 38's committed count, and no more lines. [verified: `wc -l -c` on the edited file; `git cat-file -s` on the committed one] anchors: row38, row46
49. Row 30's split applies only where a `cd` carries over to the next call. Where it does not, the `cd` and the redirected check share one call, and row 21 accepts the prompt that form can cause. A split there would run the check in the starting directory, where a pass says nothing about the changed tree. Three cases lose the `cd`:
    - A dispatched agent in Claude Code. [verified: a `cd` into a subdirectory and then `pwd`, as separate calls from a dispatched agent, printed the starting directory]
    - A Claude Code main session whose `cd` leaves its working directories. [verified: the Claude Code Bash tool's description, "Outside them the shell returns to the start folder"; read, not run]
    - Any agent under the Cursor adapter. [verified: `docs/cursor-adapter.md`:67; read, not run]

    anchors: row11, row21, row30 — superseded by row52: the split where a `cd` carries over, and the shared call as an exception to it
50. With row 49's exception, `subagent-delegation/SKILL.md` is 17,907 characters. `transcript-analysis/SKILL.md` is now 19,000, exactly at the cap, so it has no room to grow. The length hook denies only a file over the cap. [verified: `wc -m` on the committed files; `claude/.claude/hooks/check-skill-length.sh`:6, :143] anchors: row38, row49 — superseded by row55: 17,907 as the final count of `subagent-delegation/SKILL.md`, and `wc -m` as the way to count
51. The working-directory exception in `subagent-delegation/SKILL.md` stays in this plan's scope. [engineer-verified: "Keep it (Recommended)"] anchors: root — superseded by row52: the exception, which the one-call form replaces
52. A redirected check and its `cd` always share one call, `cd <path> && <check> > <file> 2>&1`. [engineer-verified: "Always one call (Recommended)"] anchors: root
53. Row 52's form cannot pass in a tree its path does not name.
    - It works whether or not a `cd` carries over, so the agent does not have to know which case it is in.
    - A failed `cd` stops the check. A redirected command led by a `cd` into a missing directory did not run and created no log. The tool result showed the `cd` error and `Exit code 1`. [verified: run this session from a dispatched agent]
    - A `;` or a newline in place of `&&` would run the check after a failed `cd`, so the skill allows only `&&`.
    - Row 22's two modes denied the redirect to a temp directory even without a `cd`, so sharing the call adds no denial there. Whether the `cd` can need an approval of its own is still not isolated (row 30).

    anchors: row21, row22, row49, row52
54. The section's commands with no redirect, such as setup commands, lead with their `cd` the same way, because a separate `cd` is lost for them too. The skill's text on `main` already offers `Bash(cd ... && ...)` for any command, so this drops the separate call and permits nothing new. This extension is the plan's own, since row 52's answer covers only redirected checks. [verified: `git show origin/main:claude-skills/skills/subagent-delegation/SKILL.md`, lines 90-91] anchors: row49, row52
55. Row 52's edit changes the length of `subagent-delegation/SKILL.md`, which had 1,093 characters of room before it. Verification step 1 counts the result as the length hook does, because `wc -m` counts bytes when the locale is not UTF-8. The hook's method also gives row 50's two numbers. [verified: that method run on both committed files; `claude/.claude/hooks/_lib.sh`:3163-3164] anchors: row50, row52
56. This plan says that the one-call `cd` rule does not reach dispatched agents. The global `CLAUDE.md`, `subagent-delegation/SKILL.md`, `code-writer.md` and the CHANGELOG stay as they are for that gap. [engineer-verified: "Yes, plan fix only (Recommended)"] anchors: root
57. Row 52's "always" binds only an agent that has loaded `subagent-delegation`.
    - Only the run-inline section gives the redirected form with its `cd`, and that section addresses the parent session. The `CLAUDE.md` bullet gives the redirect and says nothing about a `cd`. [verified: `claude-skills/skills/subagent-delegation/SKILL.md`:82, :87-92; `claude/.claude/CLAUDE.md`:83-86; a search of the skills, agent files, rules and docs for a leading `cd`]
    - `code-writer` has no `Skill` tool, preloads only `durable-text`, and may run checks on what it changed. No other agent file without the `Skill` tool tells its agent to run a project's checks. [verified: `claude/.claude/agents/code-writer.md`:4-6, :42-44; a search of the files in `claude/.claude/agents/`]
    - A main session, or a dispatched agent that has the `Skill` tool, also misses the form until it loads the skill.

    anchors: row49, row52, row56
58. For an agent the form does not reach, a check with no leading `cd` into the changed tree runs wherever its call starts, and it can pass there. What makes that less likely depends on the agent and the harness, and nothing below rules it out.
    - Claude Code tells a dispatched agent that its working directory resets between Bash calls, and its Bash tool description says a `cd` carries over only in the main session. [verified: both texts, as the dispatched agent that wrote this row received them] [unverified: that an agent acts on them]
    - In Claude Code, a dispatched agent starts in its dispatcher's directory unless it was dispatched with `isolation: "worktree"`. For PR-bound implementation work, the dispatcher is told to anchor in the change's worktree and to dispatch without that option. A check on that tree then needs no `cd`. [verified: `claude/.claude/CLAUDE.md`:88, :148-149]
    - In a Claude Code main session, a `cd` that stays inside the working directories carries over. Row 49 covers one that leaves them. [verified: the Claude Code Bash tool's description; read, not run]
    - None of these three is established under the Cursor adapter. It starts a command with no leading `cd` in the first workspace root. When the changed tree is not that root, a check with no `cd` at all runs in the wrong tree. [verified: `docs/cursor-adapter.md`:66-67; `claude/.claude/scripts/cursor-adapter/hook-shim.py`:805-821; both read, not run] [unverified: whether this reaches a Cursor CLI subagent's calls, which `docs/cursor-adapter.md`:435 leaves open, and whether Cursor tells a dispatched agent that a `cd` is lost]

    This plan records no check that passed in the wrong tree. [unverified: whether one has]

    anchors: row49, row57
59. Giving the one-call form to every command in the run-inline section, setup commands with no redirect included (row 54), stays in this plan's scope. [engineer-verified: "Keep it (Recommended)"] anchors: root

**Alternatives set aside.**
- **A background run, as the method or as a fallback after a denial.** Row 33 settles on the redirect plus asking.
  - As the method, it costs a turn and names a harness-specific parameter (row 25). Row 25's third reason, that it does not stop a pipe to `tail`, does not separate the two, because the redirect does not stop one either.
  - As a fallback, it would retry the denied check another way, which row 46 rules out unless the engineer's answer allows it.
  - It leaves the command text unchanged, so an allow rule for the plain check might still cover it. [unverified: this plan records no result for that]
- **A separate `cd` call, with a one-call exception where the `cd` is lost.** The exception helps only an agent that knows its `cd` is lost. Any other agent can get a pass from the wrong tree (row 49). Row 52 settles the question.
- **The one-call `cd` form in the global `CLAUDE.md` or in `code-writer.md`, to close row 57's gap.** Row 56 settles the question.
  - A `CLAUDE.md` line would load in every session, and each such line has to change behavior on some realistic input. This one has not been shown to. Claude Code already tells a dispatched agent that a `cd` does not carry over. No such notice is established for Cursor (row 58), so there only row 56 settles the question. [verified: `claude-skills/skills/ai-instruction-and-memory-files/SKILL.md`:65-71]
  - A `code-writer.md` line would reach only the agent that needs it, but the same evidence is missing. Out of scope names what would reopen it.
- **The full rule in the skill.** Agents that never load the skill would miss it, and row 2 settles the question.
- **A `.claude/rules/` file.** A path-scoped rule loads when a matching file is read, not when a check runs. A rule with no `paths:` key loads at launch, so it gains nothing over the global `CLAUDE.md` that row 2 chose. [verified: `docs/rules-references.md`:697-698]
- **Logs inside the working directory.** Row 22 shows this avoids the prompt only in acceptEdits mode. It would also leave untracked files in every consumer's repository, and row 24's hook denies it to reviewer agents.

## Critical files

Two edits carry the denial behavior, for rows 33, 34, 43 and 46. The files are the authority for their own wording, so this section gives each one's site and content without a copy of its text.

**The denial edits.** One `code-writer` dispatch covers both files, because they state the same behavior.

- `claude/.claude/CLAUDE.md`:85, the **Denial:** sub-bullet of the "Send check output to a file" bullet. The headline and the other two sub-bullets stay as committed. The sub-bullet states:
  - It applies when `mktemp -d` or the redirected check is denied, for the agent or for one it dispatched.
  - The agent asks the engineer how to proceed.
  - It does not retry the denied call or run the check, in any form, unless the answer allows it.
  - An agent that cannot ask reports the denial and leaves the check unrun.
- `CHANGELOG.md`: in this change's entry, the first under `## [Unreleased]` → `### Changed`, one sub-bullet after the cost sub-bullet. The rest of the entry stays as committed. The sub-bullet states three facts, the first two as what the rule tells an agent to do (row 45):
  - An agent whose redirected check or `mktemp -d` is denied asks how to proceed. It does not retry the denied call or run the check, in any form, unless the answer allows it.
  - Where it cannot ask, as in an unattended session, it reports the denial and leaves the check unrun, even where an allow rule covers the plain check.
  - No setting that restores the check in such a session has been verified.

No other file needs an edit for this behavior:
- `subagent-delegation/SKILL.md` and `code-writer.md` cite the rule by its headline.
- The eight reviewer agent files treat a hook denial as final. They exempt a call denied over an unresolved variable in a `/tmp` path, which the agent may send again with the path spelled out (`claude/.claude/agents/staff-sdet.md`:71). For a denied check, the sub-bullet is stricter than that exemption, so the difference loosens nothing.

**The other edits.** Line numbers cite the committed file.

- `claude/.claude/CLAUDE.md`:83-86: the rule bullet, after the "Script-first" bullet. Its **File:** sub-bullet carries row 35's limit.
- `claude/.claude/hooks/tests/test_global_claude_md_groups.py`:99: the `_PLACEMENTS` row that keeps the bullet's headline in Agent Core. It reuses the parametrized `test_pinned_bullet_sits_in_its_group`.
- `claude-skills/skills/subagent-delegation/SKILL.md`:80-103, section "Heavy command output — run inline":
  - The opening paragraph defers to the rule.
  - Each check in a chain gets its own redirect and its own file.
  - The working-directory bullet gives one form, which replaces the committed text's separate `cd` call and its exception. This edit is still to be made. The bullet states:
    - Every command leads with `cd <absolute path> &&` in the same call (rows 52 and 54). A redirected check is `cd <absolute path> && <check> > <file> 2>&1`.
    - The `cd` never gets a call of its own, because where it does not carry over, the check runs in another tree and can pass there.
    - The join is `&&`, never `;` or a newline, so a failed `cd` stops the check (row 53).

    No other shipped file gains this form (row 56).
  - The overflow bullet covers only commands the agent did not redirect. It carries the `REFERENCES.md` citation.
- `claude/.claude/agents/code-writer.md`:37-39: the sub-bullet saying a check's redirect to a scratch file outside the repository is not a file change.
- `claude-skills/skills/tests/test_agent_body_pins.py`: the pin on that sub-bullet and its limit, in `TestCodeWriterEditMethodRule`. It reuses `_charter()`.
- `claude/.claude/scripts/tests/test_transcript_fail_seq.py`: two end-to-end tests for a redirected failing run, alone and with two searches of its log, and one regex test for row 39's whole-word limit. They reuse `_bash_use`, `_tool_result` and `_run_fail_seq`.
- `claude/.claude/scripts/tests/test_transcript_friction_count.py`: two tests on the same two run shapes.
- `claude-skills/skills/transcript-analysis/SKILL.md`: the skewed count in the `N failed` caveat (line 102). One example command that the subcommand table already gives was deleted to make room.
- `claude-skills/skills/transcript-narrative/SKILL.md`:80: the pointer to that caveat.
- `docs/transcript-analysis.md`, section "fail-seq": the **Limit.** block.
- `docs/error-mode-nudge.md`, "Known limitations": the last bullet.
- `CHANGELOG.md`: the rest of that entry, with the redirect's approval cost, the `mktemp -d` approval (row 36) and this repository's three allow rules (row 32).

Projected diff: about 120 lines.

## Verification

With the denial edits and the one-call `cd` form in place, run the checks in steps 2 to 4 the way the new rule says: output to a file, exit code from the tool result.

1. Measure the three files that have a length limit. Repeat this after every sync with `main`, so the counts hold on the tree the PR offers for merge.
   - `wc -l -c claude/.claude/CLAUDE.md` reports at most 200 lines and 31,872 bytes. Row 48 measured 175 and 30,441.
   - `LC_ALL=C tr -d '\200-\277' < <file> | wc -c` reports at most 19,000 for `claude-skills/skills/subagent-delegation/SKILL.md` and for `claude-skills/skills/transcript-analysis/SKILL.md`. This is the length hook's count in any locale (row 55).
   - If a file is over, delete text that the same file states elsewhere. If that is not enough, ask the engineer what to cut.
   - Never cut the text an engineer decision keeps and no test pins: the **Denial:** sub-bullet (rows 43 and 46), the working-tree limit (row 42), the redirected-run warnings (row 20) and the one-call `cd` form (row 52).
   - The PR body says that `transcript-analysis/SKILL.md` is at its cap, so a merge after another PR adds to that file needs a recount.
2. `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py` passes. It covers the bullet's placement pin, the `code-writer` pin, the four counter fixtures and the whole-word regex test. The fixtures pass without a code change, because they pin what the counters already do. It does not run the citation-grammar tests or the doc checks (row 40), so the PR body cites CI's `tests` check for those.
3. `scripts/venv-run.sh ruff check` passes on the four changed test files.
4. Try the recipe live from the worktree session, as separate Bash calls:
   - `mktemp -d` prints a path and is not refused.
   - Each check below leads with `cd <worktree path> &&` in its own call and is not refused.
   - A passing check redirected into that directory puts none of its output in the tool result and reports no error.
   - A scratch test file in that directory holds one failing assertion between passing tests. A run of `scripts/venv-run.sh pytest <file> -v -n 2`, redirected the same way, reports exit code 1 and none of its output.
   - A `grep` of that run's file returns the failing test's name and its assertion.
   - The passing check, led by a `cd` into a directory that does not exist and given a new file name, does not run. The tool result shows the `cd` error, and no log file appears.
5. During `/code-review`, read the final `CLAUDE.md` bullet against these cases and record each verdict in the PR body:
   - Covered: a single-test re-run while debugging.
   - Covered for its last stage only: `scripts/list-shell-files.sh | xargs -0 scripts/venv-run.sh shellcheck`. The redirect and the exit code belong to `shellcheck`, so a failure of the file lister shows only as its error text in the tool result.
   - Not covered: `git diff | head`, or fetching a finished CI run's log.
   - A `staff-*` reviewer, `ciso-reviewer` and `plan-architect` each use only the directory their own agent file names.
   - A log path inside the repository: the rule refuses it.
   - A redirected check denied in the main session: the agent asks. Unless the engineer's answer allows it, the agent does not send the same call again, and it does not run the check plain, in the background or in any other form.
   - A denied `mktemp -d` in the main session: the agent asks. Unless the engineer's answer allows it, the agent does not send the same call again or make a directory another way, and it does not run the check in any form.
   - Either denial in a dispatched agent: that agent reports it and does none of those things. The main session asks, and it runs the check itself only if the answer allows it.
   - Either denial in an unattended session: the agent reports it and the check stays unrun, even where an allow rule covers the plain check.
   - The engineer's reply allows nothing, whether it refuses, asks "why was it denied?" or gives an unrelated instruction: the hold stays. The agent does not retry the denied call or run the check in any form.
   - The engineer answers that the plain check may run: the agent may then run it plain. That answer does not allow a retry of the denied call.

   Also read the final working-directory bullet in `subagent-delegation/SKILL.md` against these cases, and record each verdict in the PR body. A missing bullet, or one that allows a separate `cd` call, fails them.
   - A check where a separate `cd` would carry over, as in a main session inside its working directories: the `cd` and the check share one call.
   - A check where a separate `cd` would be lost, as under Cursor or in a dispatched agent, when the agent has loaded the skill: the form is the same, and the bullet does not ask the agent to know which case it is in.
   - A check in a dispatched agent that has not loaded the skill, such as `code-writer`: the bullet does not reach it. Record a known gap, which neither passes nor fails this step (rows 56 to 58).
   - The `cd` fails: the check does not run, so nothing passes.
   - Two chained checks: one `cd` leads the chain, and each check keeps its own redirect and file.
   - A setup command with no redirect: it leads with its `cd` the same way (row 54).
6. Read the CHANGELOG entry and confirm that it states the three facts Critical files lists and repeats none of the cost sub-bullet.
7. Before the PR opens, confirm that `/skill-review` ran on the three changed `SKILL.md` files and `/agent-review` on `code-writer.md`, as `.claude/rules/review-pipeline-dispatch.md` requires. Confirm that the `/skill-review` of `subagent-delegation/SKILL.md` covered the one-call `cd` form. The denial edits change none of the four files, and the one-call form changes only that one.
8. Confirm that no entry in `docs/design-decisions/global-claude-md-agent-core-and-main-session-groups.md` § "Open residuals and re-review triggers" concerns check commands or scratch files, and note the result in the PR body. A read for this revision found none.
9. The PR body also records what was and was not probed:
   - Probed: the `ask` and `deny` result (row 37), the `mktemp -d` result (row 36), the lost `cd` in a dispatched agent (row 49), and a failed `cd` in front of a redirected command (row 53).
   - Observed, not probed: the recipe in a dispatched agent, from a session in auto mode (row 44).
   - Inferred and not probed: that this repository's three allow rules do not cover the redirected form (row 32).
   - Not probed:
     - how auto mode treats an allow rule for the bare check (row 22);
     - the recipe in a dispatched agent in a mode that prompts (row 44);
     - the log search in a mode that prompts, and the macOS sandbox (row 41);
     - what an agent does after a denial (row 45);
     - the lost `cd` in a main session outside its working directories, and under Cursor (row 49);
     - a check with no leading `cd` into the changed tree, from an agent that has not loaded the skill, which the one-call form does not prevent (rows 57 and 58). It can pass in the wrong tree after a dispatched agent gives its `cd` a call of its own. Under the Cursor adapter, it can do so with no `cd` at all when the changed tree is not the first workspace root;
     - how an `ask` or `deny` rule treats a redirected check led by a `cd`, this repository's two `ask` rules included (row 37 covers only the redirect alone);
     - whether a `cd` in front of a redirect needs an approval of its own (row 30);
     - any setting that restores an unattended check (row 34).

These steps check the text, the recipe and the counters. They do not check whether agents follow the rule, which row 31 leaves to the re-count.

## Out of scope

- **A hook that blocks `| tail` or `| head` on check commands.** The engineer chose "Prose first (Recommended)". A later re-count of this repo's own sessions, reported to the engineer privately, decides whether to build one.
- **Teaching `fail-seq` and `friction-count` to read a redirected run's exit code.** Row 16 gives the reason. The PR body names this as a follow-up for the same re-count, which will show the command shapes the parser has to match.
- **A headless trial of whether agents follow the rule.** Row 31 gives the reason, and the same re-count covers it. Row 45 leaves out a single run of each denial case too.
- **A setting that restores unattended checks.** Row 34 leaves such a check unrun, and the CHANGELOG tells consumers that no setting to restore it is verified.
- **Carrying the one-call `cd` form to agents that have not loaded the skill.** Row 56 leaves that gap recorded and unfixed. A pass in the wrong tree looks like any other pass, so the signal to reopen this is a command shape that a transcript shows. The same re-count looks for it: a dispatched agent's call that holds only a `cd`, then a check in a later call with no leading `cd`. If the re-count finds that shape, `code-writer.md` is the first home to weigh, for row 57's reason. That shape misses row 58's Cursor case, which needs no `cd` at all. A dispatched agent's bare `pwd`, in a Cursor workspace whose first root is not the changed tree, would show whether that case occurs.
- **Test pins for the denial sub-bullet and the working-tree limit.** `/code-review` deferred a pin on the rule's added clauses, because only a later edit to the rule could drop them. Verification step 1 keeps this change from doing so.
- **Deleting check logs.** Row 29 leaves cleanup to the operating system.
- **The `mktemp` portability note in `claude/.claude/rules/shell-script-conventions.md`:33.** Row 23 found it out of step with the current macOS manual. It governs shell scripts, not this rule, so the PR body names it for a separate fix.
- **CI log reads in `review-pr/SKILL.md`:120** (`gh run view ... --log-failed | tail -c 20000`). That fetches the log of a run that already finished. It hides no local check's exit code, and the skill already treats empty output as a failed read.
- **Other long commands**, such as `git diff`, database resets and package installs. Row 4 limits the rule to checks, and the skill's overflow bullet still covers the rest.
- **`docs/case-studies/check-runner.md` and `docs/design-decisions/check-runner-charter-scoping.md`.** Both describe earlier check-output handling as dated records, so they stay as written.
- **The truncation figures in `subagent-delegation/REFERENCES.md`.** This change does not depend on the exact threshold, and this session did not bisect it again.
