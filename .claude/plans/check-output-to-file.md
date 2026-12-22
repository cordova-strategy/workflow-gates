# Redirect check output to a file

## Context

Agents that run a test, lint or build command redirect its output to a file instead of putting it into their context.

Ask: "Hold on it should be redirected to a file right and not put into agent context"

Problem: agents pipe check commands through `tail` or `head`. The trimmed lines are discarded before the harness can save them, and the pipeline reports the exit status of `tail` rather than the check's. A failure in the middle of the output is then lost, and the agent has to run the whole check again to see it.

Why now: this happened on a run of this repo's own test selection, where the kept last lines said a pass had failed but the failing test's detail had been cut off.

Intended outcome: every agent, subagents included, follows one rule that sends check output to a file, reads the exit code, and searches the file for what it needs.

## Approach

One new Agent Core rule in the global `CLAUDE.md` has every agent that loads it run a check as `<check> > <file> 2>&1`, take the exit code from the tool result, and search the file for the failure. The run-inline section of `subagent-delegation` defers to that rule. In a permission mode that prompts, the redirected check needs an approval even where a rule allows the bare check, and the engineer accepted that cost (rows 21 and 22).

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
  anchors: root, row1, row2, row3, row4, row5, row6, row7, row8, row10, row21, row22, row23, row24, row25, row29
- **M2.** Rework the "Heavy command output — run inline" section of `subagent-delegation/SKILL.md` so it defers to M1. The heading and the "never delegate" rule stay.
  anchors: row2, row11, row12, row30
- **M3.** Add one sub-bullet to `code-writer.md` saying a check's redirect is not a file change under its Edit/Write rule, and one test that pins it.
  anchors: row13, row28
- **M4.** Add one `_PLACEMENTS` row that fails if the rule leaves Agent Core.
  anchors: row2, row14
- **M5.** State in three reading guides how redirected runs skew the failed count, point one more skill at that caveat, and pin the stated behavior with fixtures.
  anchors: row15, row16, row20, row26, row27
- **M6.** Add a CHANGELOG entry that states the permission cost.
  anchors: row17, row21, row22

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
10. The bullet fits both length limits. The file is 171 lines and 29,454 bytes, against 200 lines and 31,872 bytes. The bullet adds 3 lines and roughly 650 bytes. [verified: `wc` this session; `claude/.claude/hooks/check-claude-md-length.sh`:82, :146] [unverified: the 650 is a hand count; Verification step 2 measures it] anchors: row2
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
18. In a permission mode that prompts, the redirect or the `mktemp` call may prompt where a consumer's exact-match allow rule covered the bare check. The shipped `permissions.allow` list holds no check command, so nothing in this repo's settings regresses. [verified: `claude/.claude/settings.json`:3-36] [unverified: how the harness matches an allow rule against a redirected command] anchors: row1 — superseded by row22: "may prompt", and the unverified tag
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

    anchors: row8, row22
24. An agent file's own scratch directory takes precedence over the default. A hook denies the eight reviewer agents and `plan-architect` a redirect outside `/tmp`, and a bare `mktemp -d` on macOS lands outside it. All nine files name a `/tmp` directory. [verified: `claude/.claude/hooks/deny-reviewer-tree-mutation.sh`:683-694; `claude/.claude/agents/plan-architect.md`:46; row 9's files] anchors: row9, row23
25. Two harness facilities also move output out of context, and neither replaces the rule.
    - The `bashOutputMaxChars` setting can lower the inline limit to 4,000 characters and no further. Most check output measured for this repo is smaller than that. The setting is described for successful commands only, applies to every Bash command, and does not stop a pipe to `tail`.
    - A background run sends all output to a harness file and reports the exit code in a later notification. It costs a turn, names a harness-specific parameter that row 19 avoids, and does not stop a pipe to `tail`.

    [verified: the setting's description in the Claude Code 2.1.354 binary; `claude-skills/skills/subagent-delegation/REFERENCES.md`:29-32; a background probe in `/plan-review` round 1] anchors: row1, G1
26. Redirected runs can also raise the failed count. Both readers match the runner's name anywhere in a Bash command, so each search of a log such as `pytest.log` counts as its own run and takes the "N failed" its result shows. One failing run searched twice reads as `0 1 1`. A log whose path does not name the runner is not counted. [verified: `fail_seq.py`:17-20, :79-95; `friction_count.py`:90-106; both patterns run on these commands] anchors: row15
27. Three more skills run `fail-seq`, and one of them needs an edit.
    - `transcript-narrative` restates the reading rule, so it gains a pointer to the caveat. [verified: `claude-skills/skills/transcript-narrative/SKILL.md`:80]
    - `review-loop-cost-audit` stays as it is. It sends its reader to `transcript-analysis/SKILL.md` § "Caveats", where the warning goes, and its report must name each caveat that applied. It is over the length cap, so it cannot grow. [verified: `claude-skills/skills/review-loop-cost-audit/SKILL.md`:15, :159; `wc -m`]
    - `error-mode-analysis` stays as it is, because it states no reading rule. [verified: `claude-skills/skills/error-mode-analysis/SKILL.md`:27-41]

    anchors: row15, row20
28. The `code-writer` sub-bullet needs its own pin. No existing test fails if a later trim drops it or its "outside the repository" limit, and an in-repository redirect would escape the self-review hook. [verified: `claude-skills/skills/tests/test_agent_body_pins.py`:65-118; row 13's hook lines] anchors: row13
29. Check logs stay on disk until the operating system clears its temp directory, and no step deletes them. `mktemp -d` creates the directory with mode 0700, so other local users cannot read them. The harness already leaves overflowing output on disk. [verified: `claude-skills/skills/transcript-narrative/SKILL.md`:99; G1] anchors: row8
30. A `cd` and a redirect belong in separate calls. The harness carries the message "Commands that change directories and write via output redirection require explicit approval". The combined form was denied in row 22's probe, but so was the redirect alone, so the `cd`'s own effect is not isolated. A subagent whose `cd` does not carry over still has to combine them when it works outside its starting directory, and row 21 accepts that prompt. [verified: the Claude Code 2.1.354 binary; row 22] anchors: row11, row22
31. Whether agents follow the rule is left to the later re-count by choice. A headless trial could load an unmerged `CLAUDE.md`, as `evals/measure_main_session_rule_adherence.py` does. That harness scores Main session rules, so this rule would need its own prompt, scorer and baseline. [verified: `evals/measure_main_session_rule_adherence.py`:1-4, :1358-1377, :2977] anchors: row3

**Alternatives set aside.**
- **The full rule in the skill.** Agents that never load the skill would miss it, and row 2 settles the question.
- **A `.claude/rules/` file.** A path-scoped rule loads when a matching file is read, not when a check runs. A rule with no `paths:` key loads at launch, so it gains nothing over the global `CLAUDE.md` that row 2 chose. [verified: `docs/rules-references.md`:697-698]
- **Logs inside the working directory.** Row 22 shows this avoids the prompt only in acceptEdits mode. It would also leave untracked files in every consumer's repository, and row 24's hook denies it to reviewer agents.

## Critical files

Line numbers cite each file before the change. One `code-writer` dispatch covers every file, because they share the rule's wording. It lands the `_PLACEMENTS` row and the `code-writer` pin before the text they pin (Verification step 1).

- `claude/.claude/hooks/tests/test_global_claude_md_groups.py`: add this row after line 98. It reuses the parametrized `test_pinned_bullet_sits_in_its_group`, so no test function is added.

```python
    ("check-output-to-file", "**Send check output to a file, not into your context.**", "core"),
```

- `claude/.claude/CLAUDE.md`: insert this bullet after line 82, the "Script-first" bullet.

```markdown
- **Send check output to a file, not into your context.** Run every test, lint, typecheck or build command as `<check> > <file> 2>&1`. Put no pipe or `;` after it, so the tool result reports the check's own exit code. A pipe to `tail` or `head` also throws away lines a failure needs.
  - **File:** if your agent file names a scratch directory, use only that one. Otherwise make one with `mktemp -d`. Write its printed path out literally, and give each run a new file name in it.
  - **Reading:** search the file for the failures or the runner's summary line. Do not read it whole, and do not re-run a check for output its file already holds.
```

- `claude-skills/skills/subagent-delegation/SKILL.md`, section "Heavy command output — run inline". Leave the setup-commands bullet and the final "Never re-run" bullet as they are, and make four edits:
  - Replace the opening paragraph (lines 82-85) with the first block below.
  - Replace the "Enumerate check commands" bullet (lines 87-89) with the second block.
  - Replace the "Set an explicit working directory" bullet (lines 90-91) with the third block.
  - Replace the "On overflow" bullet (lines 95-97) with the fourth block, which now carries the `REFERENCES.md` citation on one line.

```markdown
Run checks (tests, lint, typecheck, build), including runs scoped to a single test file or test name while debugging, via the parent's Bash tool — never delegate. Send each check's output to a file, per CLAUDE.md §Working Style's "Send check output to a file, not into your context" bullet.
```

```markdown
- **Enumerate check commands and run them one at a time** (test, then lint,
  then typecheck), or chain them with `&&` when they share a working
  directory. Give each check in a chain its own redirect and its own file.
```

```markdown
- **Set an explicit working directory** before running — always run from an
  absolute path you've anchored with `cd`. Make that `cd` its own Bash call
  when the check is redirected, because a permission mode that prompts can
  hold a call that combines the two. A command with no redirect may use
  `Bash(cd ... && ...)`.
```

```markdown
- When a command you did not redirect overflows, the harness persists full
  output to a `tool-results/` file and returns only a ~2 KB preview (the
  *first* 2 KB, usually the startup banner) — grep/sed the persisted file for
  what you need. The threshold and sizes are in
  `subagent-delegation/REFERENCES.md` § "Heavy command output — harness truncation and check-suite sizes".
```

- `claude/.claude/agents/code-writer.md`: add this sub-bullet after line 36, the end of the "one exception" sub-bullet. Leave the existing sub-bullets' text alone, because `test_agent_body_pins.py` pins them.

```markdown
  - Redirecting a check's output to a scratch file outside the repository is
    not a file change under this rule. CLAUDE.md §Working Style's "Send check
    output to a file, not into your context" bullet requires that redirect.
```

- `claude-skills/skills/tests/test_agent_body_pins.py`: add this test to `TestCodeWriterEditMethodRule`, after `test_names_the_bash_exception_cross_file_scope`. It reuses `_charter()`, which joins wrapped lines.

```python
    def test_check_redirect_allowance_keeps_its_outside_the_repository_limit(self):
        """A check may redirect only outside the repository, since the self-review hook misses files Bash writes."""
        assert (
            "Redirecting a check's output to a scratch file outside the repository"
            " is not a file change under this rule."
            in self._charter()
        )
```

- `claude/.claude/scripts/tests/test_transcript_fail_seq.py`: add two tests to `TestFailSeqEndToEnd`, reusing `_bash_use`, `_tool_result` and `_run_fail_seq`. Each docstring is one line that names `docs/transcript-analysis.md` § "fail-seq" as the text that states this limit.
  - A `pytest` run redirected to a file, whose result is `Exit code 1` alone, prints `Sequence: 0` and `Failing: 0`.
  - The same run followed by two `grep` calls on `/tmp/checks/pytest.log`, each returning `1 failed, 19 passed`, prints `Sequence: 0 1 1` and a longest streak of 2.
- `claude/.claude/scripts/tests/test_transcript_friction_count.py`: add two tests to `TestFrictionCount` on the same two shapes. Each docstring is one line that names `docs/error-mode-nudge.md` § "Known limitations".
  - The redirected failing run alone gives `failed_test_runs` 0.
  - The run and its two searches give `failed_test_runs` 2.
- `claude-skills/skills/transcript-analysis/SKILL.md`: make two edits. The file is 18,972 characters against a cap of 19,000. By hand count the deletion frees 133 and the insertion adds 136.
  - Under "Example usage", delete the "Check if a branch's debugging loop converged" comment, its command and the blank line after them (lines 142-144). The "Which subcommand to use" table already gives that question and command, and the next example still shows the full form.
  - Under "Caveats", insert the text below into the `N failed` bullet (line 102), after "intentional baseline runs."

```markdown
A failing run whose output went to a file reads as 0. Each Bash search of a log whose path names the test runner counts as its own run.
```

- `claude-skills/skills/transcript-narrative/SKILL.md`, line 80: replace "See `transcript-analysis` for the full reading guide." with this text.

```markdown
Runs whose output went to a file skew these counts, so read `transcript-analysis/SKILL.md` § "Caveats" before calling a branch convergent or thrashing. See that skill for the full reading guide.
```

- `docs/transcript-analysis.md`, section "fail-seq": add this block after "When to reach for it".

```markdown
**Limit.** Each count comes from one Bash command's own tool result, so checks whose output goes to a file skew the sequence. `claude/.claude/CLAUDE.md` § "Working Style" tells agents to send it there.

- A failing run whose output went to a file reads as 0.
- Each later Bash search of a log whose path names the test runner, such as `pytest.log`, counts as its own run. One failing run searched twice can print `0 1 1`, a streak of 2.

Check the runs in the transcript before reading a sequence as convergence or a streak as thrashing.
```

- `docs/error-mode-nudge.md`, "Known limitations": add this bullet at the end of the list.

```markdown
- **Checks whose output goes to a file skew the failed-run count.** `friction-count` reads a failed count from each test command's own tool result. A failing run whose output went to a file adds nothing. Each later Bash search of a log whose path names the test runner adds one when its result shows a failed count. The composite can therefore run low or high.
```

- `CHANGELOG.md`: add this entry as the first bullet under `## [Unreleased]` → `### Changed`.

```markdown
- **A new Agent Core rule in the global `CLAUDE.md` has agents send a test, lint, typecheck or build command's output to a file, read the exit code from the tool result, and search the file for detail.** A check piped to `tail` or `head` lost the rest of its output and its exit code.
  - **Cost in a permission mode that prompts:** the redirected command needs an approval even where an allow rule covers the bare check, and a headless session denies it. Measured on Claude Code 2.1.354 in default mode, and in acceptEdits mode for a file outside the working directory.
  - `subagent-delegation/SKILL.md` defers to the rule, and `code-writer` is told the redirect is not a file change under its Edit and Write rule.
  - `transcript-analysis.py fail-seq` and the opt-in error-mode nudge can count failed runs too low or too high when check output goes to a file. See `docs/transcript-analysis.md` § "fail-seq" and `docs/error-mode-nudge.md` § "Known limitations".
  - The change is live on `git pull`.
```

Projected diff: about 130 lines.

## Verification

Run each command below the way the new rule says: output to a file, exit code from the tool result.

1. Add each pin before the text it pins, and see it fail first:
   - `scripts/venv-run.sh pytest 'claude/.claude/hooks/tests/test_global_claude_md_groups.py::test_pinned_bullet_sits_in_its_group[check-output-to-file]'` fails with "not found on any line", then passes once the bullet lands.
   - `scripts/venv-run.sh pytest claude-skills/skills/tests/test_agent_body_pins.py -k check_redirect_allowance` fails, then passes once the `code-writer` sub-bullet lands.
2. `wc -l -c claude/.claude/CLAUDE.md` reports 174 lines and at most 31,872 bytes. `wc -m` reports at most 19,000 for `subagent-delegation/SKILL.md` and for `transcript-analysis/SKILL.md`. If any is over, shorten the new text and trim nothing else.
3. `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py` passes. It covers the citation-grammar tests, the `code-writer` body pins, the four counter fixtures and the doc checks. The fixtures pass without a code change, because they pin what the counters already do.
4. `scripts/venv-run.sh ruff check` passes on the four changed test files.
5. Try the recipe live from the worktree session, as separate Bash calls:
   - `mktemp -d` prints a path and is not refused.
   - A passing check redirected into that directory puts none of its output in the tool result and reports no error.
   - A scratch test file in that directory holds one failing assertion between passing tests. A `pytest -v` run of it, redirected the same way, reports exit code 1 and none of its output.
   - A `grep` of that run's file returns the failing test's name and its assertion.
6. Repeat row 22's headless probe for a bare `mktemp -d`, in default and acceptEdits mode, with and without the allow rule `Bash(mktemp -d)`. Record the result in the PR body. If a mode denies it, name `mktemp -d` in the CHANGELOG cost bullet too. Either result keeps the form, because row 21 accepts the prompts.
7. During `/code-review`, read the final bullet against these cases and record each verdict in the PR body:
   - Covered: a single-test re-run while debugging.
   - Covered for its last stage only: `scripts/list-shell-files.sh | xargs -0 scripts/venv-run.sh shellcheck`. The redirect and the exit code belong to `shellcheck`, so a failure of the file lister shows only as its error text in the tool result.
   - Not covered: `git diff | head`, or fetching a finished CI run's log.
   - A `staff-*` reviewer, `ciso-reviewer` and `plan-architect` each use only the directory their own agent file names.
8. Confirm that no entry in `docs/design-decisions/global-claude-md-agent-core-and-main-session-groups.md` § "Open residuals and re-review triggers" concerns check commands or scratch files, and note the result in the PR body.
9. `/skill-review` runs on the three changed `SKILL.md` files and `/agent-review` on `code-writer.md`, as `.claude/rules/review-pipeline-dispatch.md` requires.

These steps check the text, the recipe and the counters. They do not check whether agents follow the rule, which row 31 leaves to the re-count.

## Out of scope

- **A hook that blocks `| tail` or `| head` on check commands.** The engineer chose "Prose first (Recommended)". A later re-count of this repo's own sessions, reported to the engineer privately, decides whether to build one.
- **Teaching `fail-seq` and `friction-count` to read a redirected run's exit code.** Row 16 gives the reason. The PR body names this as a follow-up for the same re-count, which will show the command shapes the parser has to match.
- **A headless trial of whether agents follow the rule.** Row 31 gives the reason, and the same re-count covers it.
- **Deleting check logs.** Row 29 leaves cleanup to the operating system.
- **The `mktemp` portability note in `claude/.claude/rules/shell-script-conventions.md`:33.** Row 23 found it out of step with the current macOS manual. It governs shell scripts, not this rule, so the PR body names it for a separate fix.
- **CI log reads in `review-pr/SKILL.md`:120** (`gh run view ... --log-failed | tail -c 20000`). That fetches the log of a run that already finished. It hides no local check's exit code, and the skill already treats empty output as a failed read.
- **Other long commands**, such as `git diff`, database resets and package installs. Row 4 limits the rule to checks, and the skill's overflow bullet still covers the rest.
- **`docs/case-studies/check-runner.md` and `docs/design-decisions/check-runner-charter-scoping.md`.** Both describe earlier check-output handling as dated records, so they stay as written.
- **The truncation figures in `subagent-delegation/REFERENCES.md`.** This change does not depend on the exact threshold, and this session did not bisect it again.
