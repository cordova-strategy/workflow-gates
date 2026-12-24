# A state machine for `/ready-for-review`

## Context

Add a state machine that records where a `/ready-for-review` run is and allows only the listed transitions, as the first part of a deterministic state machine for the review gates.
Ask: "So I've been using hooks to \"hack\" a state machine (look at the code review and ready for review skills and related hooks for example), but if I can use a proper deterministic state machine that works with the harness that is MUCH better." (carried from a handoff)

Today the step order, re-entry rules and halt conditions of `/ready-for-review` live in skill prose, and next-step hints also appear in `marker.sh` refusals and hook deny messages. `SKILL.md` is 29,866 characters against a 19,000-character cap (`check-skill-length.sh`). Past that cap, its later steps can be lost when a session is compacted. The same hook denies a commit that makes the file longer. The outcome wanted is that code holds the run's current step and answers "what next", under Claude Code and Cursor, and that the skill text it replaces is deleted in the same change.

## Approach

Add a script, `ready-for-review-run.py`, that is an explicit state machine for one `/ready-for-review` run: named states, a closed list of events, one transition table, and the current state saved in a file. The agent reports what happened, the script refuses any event the table does not allow, and it prints the next step. It advises only. No hook, gate or `marker.sh` code changes in this PR.

**Commands.**

- `start` opens a new run at `preconditions` and replaces any earlier run for this checkout and branch, an unreadable one included. When it discards a run that was past `preconditions` and not `done`, it also prints `REPLACED: <state>`.
- `next` prints the current state.
- `report <state> <event>` applies one event, saves the new state, and prints it.

The skill text, the allow entries and the tests all use one literal form, `~/.claude/scripts/ready-for-review-run.py <arguments>`, with no `python3` in front.

All three commands print the same block, so a `report` needs no `next` after it:

```text
STATE: review
STEP: 3. Code review (halt on findings)
EVENT: clean: <what must be true to report it>
EVENT: cache-hit: <what must be true to report it>
```

- `STEP` is the text of a `SKILL.md` heading, so the agent can find and re-read that section.
- The `EVENT` lines are the only events the state accepts. The skill therefore needs no per-step reporting text.
- `done` prints one `OUTCOME: <state> <event>` line each for `verify`, `review`, `fidelity` and `describe`, which the Completion summary needs.

**Transition table.**

| State | Skill step | Event | Accepted only when | Next state |
|---|---|---|---|---|
| `preconditions` | 1 | `passed` | the tree is clean | `verify` |
| `verify` | 2 | `passed`, `cache-hit`, `no-executable-code`, `no-commands` | | `review` |
| `review` | 3 | `clean`, `cache-hit` | | `fidelity`, or `describe` once step 4 has run |
| `fidelity` | 4 | `no-skills`, `clean` | | `describe` |
| `fidelity` | 4 | `findings` | | `fidelity-fix` |
| `fidelity-fix` | 4 | `resolved` | | `describe` |
| `describe` | 5 | `edited`, `in-sync`, `drafted` | | `hygiene` |
| `hygiene` | 6 | `passed` | the tree is clean | `record` |
| `hygiene` | 6 | `conflict` | | `preconditions` |
| `record` | 7 | `written` | | `open-pr` when step 5's event was `drafted`, otherwise `finish` |
| `open-pr` | 8 | `created` | | `publish` |
| `publish` | 8 | `published` | | `finish` |
| `finish` | 9 | `closed` | | `done` |
| `done` | Completion | none | | |

- **A new commit.** Leaving `preconditions` records HEAD as the run's commit. A run in `preconditions` holds no commit, so step 1's sync can move HEAD freely. In every other state, `next` and `report` first compare HEAD with the run's commit. When they differ, the script moves the run to `verify`, records the new HEAD, and saves both.
  - `next` then prints `verify`.
  - A `report` is refused with `new-commit`, because the script cannot tell which commit that step ran on.
- **The claimed state.** A `report` whose `<state>` is not the run's state is refused with `wrong-state`, even when the run's state accepts an event of that name. A re-sent `report review clean` therefore cannot pass `fidelity`.
- **Step 4 has run** when the run holds an event for `fidelity`. `start`, `conflict` and a new commit in `describe` or any later state remove that event.
- **Whether a PR is open** comes from step 5's event. `edited` and `in-sync` mean one is open, and `drafted` means none is. A run that opened its own PR therefore takes `edited` after a CI fix and skips step 8.
- **A refusal** exits 3 with one `REASON: <code>: <sentence>` line and, apart from the move for a new commit, changes nothing. The codes are `no-run`, `unreadable-run`, `unwritable-run`, `not-on-branch`, `git-failed`, `new-commit`, `wrong-state`, `wrong-event` and `dirty-tree`. The `no-run` and `unreadable-run` sentences name `start`.
- **A stop for the engineer** reports no event. The run stays on its step, and `next` names that step again.

**Every fix loop, checked against the table.**

| Loop in the skill | Path |
|---|---|
| Step 2 failure, fix committed | stays at `verify` for the new commit |
| Step 3 finding, fix committed | `verify`, `review`, then `fidelity` if step 4 has not run |
| Step 4 finding, fix committed | `findings` is reported first, so the path is `verify`, `review`, `describe`, and step 4 does not re-run on its own output |
| Step 4 finding answered without a commit | `resolved`, then `describe` |
| Step 4 spawn denied, then a re-plan fix | nothing was reported, so step 4 is still owed and runs after `review` |
| Re-plan verdict that changes no code | no event; the run ends with the report to the engineer |
| Step 6 conflict | `preconditions`, then every step again, step 4 included, as today. Step 1's `start` is harmless there, because the run is already at `preconditions` |
| CI fix, from step 6 on | `verify`, then every later step, step 4 included, and no second sync, as today. `describe` takes `edited` or `in-sync`, so `written` leads to `finish` |

If the agent commits a step-4 fix before reporting `findings`, the script refuses the late report and step 4 runs once more. That costs one reviewer pass and skips nothing. The skill's fix-loop bullet states this condition, so the text and the script agree.

**Fit with the rest of the workflow.**

- **`/plan-it`, `/plan-review`, `/code-review` and `/respond-pr`:** no file of theirs changes, and no step heading they cite changes.
- **`/pr-description`:** its own PR lookup also reads `state`, and only an open PR takes its sync mode. Step 5 on a branch whose only PR is closed or merged therefore drafts a body, even when a compaction dropped step 1's result (row 35).
- **The push and PR gate:** it still reads only the active marker and the completion marker. A `/respond-pr` push never touches the run file.
- **Publishing a branch:** the agent gets no new push. The halt for a branch with no PR and no remote tracking moves from step 8 to step 6, the first step where it stops the run, and keeps its words. A pull request checked out from a fork has a PR, so this halt does not fire there and nothing new asks for a push.
- **`/handoff`:** a fresh session begins at step 0, and step 1's `start` resets the run, as today. The verification and review markers still save the finished work. Step 4 runs again, as it does today.
- **Linked worktrees:** the run is keyed by checkout path and branch, so each worktree has its own.
- **Autonomous shipping:** 22 exact `permissions.allow` entries cover every command, so a run adds no permission prompt under Claude Code.
- **Repositories without a remote:** step 1 already halts there, because the divergence script needs `origin`.
- **Repositories not on GitHub:** step 5 drafts a body there, so the run goes through step 7 and stops at step 8, as today.
- **An installation that lacks the script:** step 1 halts at `start` with its existing `./install.sh` instruction. This happens only where `~/.claude/scripts` is a real directory with one link per file. It is normally one directory link, so the script and the skill text arrive in the same `git pull`.
- **Cursor:** the script needs no session id, only `python3`, `git` and a writable config directory. In the sandboxed mode that write fails, as `marker.sh activate` already does there at step 0, so the run stops before any review is spent. The documented run mode asks for approval on every Shell call, so a clean run asks 10 more times when a PR is open and 12 when the run opens one, and each fix loop adds more.

**What the skill loses,** all of it now held by the script or restated elsewhere in the same file:

- Overview: "return to step 2 and continue in order" with its reason. The sentences on a denied step-4 spawn and a re-plan verdict stay whole.
- Step 1: the end of the in-sync bullet, about re-running step 2 and the marker's SHA.
- Step 3: the end of the disposition paragraph, about the loop back through step 2.
- Step 4: "return to step 2, and do not re-run this step on its own output".
- Step 6: the clean-tree bullet. The push bullet stays whole.
- Step 7: the closed list of complete outcomes with its body-file sentence, and the bullets on a deferred session and on having nothing to gate. Two texts stay word for word:
  - the sentence ahead of that list, "Any of steps 1–6 did not run, or ended in an outcome its own text does not define as complete."
  - the bullet on unresolved findings, with its rule that a DEFERred or SETTLED finding counts as resolved
- Step 8: "Skip if PR found in step 1", and the no-remote-tracking halt, which moves to step 6.

**What it gains:**

- Overview, one lead-in and these bullets:
  - After each step, report the one printed `EVENT` that is true, with the printed `STATE`. When none is true, as on a stop for the engineer, report nothing.
  - Follow the section the `STEP` line names, and re-read it from this file when its text is no longer in context, such as after a compaction.
  - When the step is unclear, run `next`. `start` would discard the run.
  - On exit 3, act on the `REASON` line. On any other nonzero exit, stop and report.
  - Fix loop: commit the fix, then run `next`. Step 4 does not re-run on its own output, provided its `findings` was reported before the fix was committed.
- Step 1, one bullet directly after the anchor check, so a session that re-anchors and restarts the step runs it in the right checkout:
  - Run `start`, and halt with its `REASON` line on a nonzero exit.
  - When the script file does not exist, give the next bullet's `./install.sh` instruction.
- Step 1: the PR lookup also reads `state`, because a closed or merged PR halts the run until the engineer says to open a new one.
- Step 6: the halt moved from step 8, for a branch with no PR and no remote tracking.
- Step 7, in the list of reasons not to write the marker:
  - In place of the closed list, after the sentence that stays: "An outcome an `EVENT` line names counts as complete, a skip or cache hit included, except `conflict` or an unresolved `findings`."
  - One new bullet: `next`, run immediately before the write, does not print `STATE: record`. `next` compares HEAD with the run's commit, so neither bullet needs a condition about the current commit.

Step 0 does not change. Its exit-3 routing and its fixture block therefore still cover `marker.sh` alone.

`ready-for-review/SKILL.md` must end below its committed 29,866 characters, because the length gate denies a commit that makes it longer. By a hand estimate the losses remove about 1,150 characters. A short draft of the gains measured about 1,050, and step 7's exception for the two halt outcomes adds 47, so their wording has to stay that short.

**Alternatives set aside.**

- **The earlier design, a read-only `next` that works the step out from git and the markers.** The records it needs do not exist for steps 4, 5 and parts of 6 and 8, so it named later steps over unfinished ones.
- **Only a line telling the agent to re-read the skill after a compaction.** It recovers the text but not the place in the run. The Overview bullet above includes it.
- **A mod.** It could advance the steps itself, but only under Claude Code (rows 3 and 5). It would still need this table, and can call the script later.
- **A state-machine library.** The table is about 20 rows. A dependency would have to be installed on every consumer's machine.
- **A `halted` state.** Nothing would read it. A run that ends early keeps its step until the next `start`.
- **Continuing an unfinished run at `start`.** An abandoned run could then skip steps for a session that never did them.

**Assumption ledger**

Root problem: only skill prose says where a `/ready-for-review` run is and which step may come next. The agent works that out by hand from text a compaction can cut away, and no code notices a step that was skipped or repeated.

Givens:

- `gh`, the network and the remote can fail or stall. GitHub and the user's machine own that.
- Claude Code re-attaches only the start of a long skill after a compaction. The vendor sets that cut.
- A script runs only when something calls it. The harness vendors own that.

Decisions:

1. The first PR is the `next` command, and `next` advises the agent for now. The quote answers "Should I plan that `next` command as the first PR, with `next` advising the agent for now rather than the harness advancing the steps itself?" [engineer-verified: "yes"] anchors: root — superseded by row8: the read-only `next` as the whole first PR
2. The message holding that question also described the PR as no enforcement, no hook, gate or `marker.sh` change, about 350 to 450 lines, and deleting the prose it replaces. That is the session's wording, which the quote does not cover. [unverified] anchors: row1 — superseded by row8: the 350 to 450 lines
3. Cursor parity binds this work. [engineer-verified: "Cursor parity is a hard rule but keep in mind we are still working on cursor parity"] anchors: root
4. The plan weighs the script against a mod. [engineer-verified: "I think we need the plan-it process to weigh the script vs mod as alternatives"] anchors: root
5. Cursor loads no Claude Code mod. If this is wrong, a mod could serve both harnesses as the driver, and `next` would still be the code it calls. [unverified] anchors: row3, row4
6. A forged marker is not a defect this design has to stop. [engineer-verified: "agents are cooperative. Forging markers is not a concern"] anchors: root

7. The design follows standard state-machine practice. [engineer-verified: "We should use the standard practice for a state machine here"] anchors: root
8. This PR carries the whole state machine at about 1,300 to 1,600 lines, with no split. The quote answers "Do you want me to have the plan rewritten to Fable's design, as one PR of about 1,300–1,600 lines, and run plan review on it again?" [engineer-verified: "sure, and this works with the SDLC I currently have in htis repo?"] anchors: root
9. This plan changes the consult's design in these places. They are the architect's own changes, which row 8's quote does not name. [unverified] anchors: row8
    - Step 4 has a `findings` event and a `fidelity-fix` state, because its fix is committed before anything else is reported.
    - `conflict` clears the flag that step 4 has run (row 14).
    - There is no `halted` state.
    - The push check accepts any remote's copy of the branch, not only `origin` (row 16).
    - The script prints the events, so the skill carries no per-step reporting text (row 19).

    — superseded by row28: the push check

Why it is worth doing:

10. The script bullets that apply at every step go in the Overview, which starts the file. After a compaction the agent keeps 20,000 characters of the skill, counted without the frontmatter. That cut falls at about step 7's heading, so the text of steps 7 to 9, Completion and the CI watch is lost. Step 7's own script bullet is lost with it, and the Overview's re-read bullet recovers it. [verified: `docs/design-decisions/skill-character-cap-for-compaction-reinjection.md` § "Why 19,000"; the heading offsets of `claude-skills/skills/ready-for-review/SKILL.md`, measured] anchors: root
11. Agents rarely skip a step today, by a rough match over private transcripts. The value claimed here is recovery and one tested home for the order, not skips caught. [unverified] anchors: root

Mechanism:

12. A stdlib Python script with a saved state and a transition table. Lighter primitives that fail:
    - `marker.sh status`: it names no step and holds nothing for steps 4 and 5.
    - A read-only command that works the step out from markers: steps 4 and 5 and a verification that ran no commands leave no marker.
    - Shortening the skill under its cap: the file is about 10,900 characters over. The order would also still be worked out by hand.

    [verified: `claude/.claude/scripts/marker.sh:1067-1183`; `claude-skills/skills/ready-for-review/SKILL.md:61`, `:95-117`; `claude/.claude/hooks/check-skill-length.sh:143`] anchors: root, row7
13. The transition function is pure. It takes the saved run, the event, HEAD and the guard facts, and returns a new run or a refusal. A saved run that names an unknown state or an unknown version is unreadable, never repaired. [verified: design choice, pinned by the table tests] anchors: row7, row12 — superseded by row29: the list of inputs
14. Step 4 runs again after a sync and after a CI fix, and not after its own fix. [verified: `docs/design-decisions/ready-for-review-base-drift.md` § "Why a clean trial merge is reported, not synced"; `docs/design-decisions/ready-for-review-fix-loop-convergence.md:26`, `:34`] anchors: row12
15. The run file is `<config-dir>/ready-for-review-run-markers/<repo-hash>.<branch-hash>.json`, replaced atomically through a temporary file in the same directory. It holds the version, state, commit, step-4 flag, PR flag, body path and last event per state. The `-markers` suffix puts it under the existing ignore rule and the existing bar on direct writes by reviewer and `code-writer` agents. [verified: `.gitignore:120`; `claude/.claude/hooks/enforce-marker-script-shape.sh:417-424`] anchors: row12 — superseded by row31: the field list
16. The only facts the script reads are local git facts: the branch, HEAD, the tree's status and the remote-tracking refs. A remote's copy can be stale, so this check can only refuse `passed`. It never sends the agent to push. [verified: design choice; `git for-each-ref --points-at` listed the matching remote refs when run in this worktree] anchors: row12 — superseded by row28: the remote-tracking refs and the push check
17. The script reads no marker and makes no network call. Steps 2 and 3 keep their own cache checks, with their opt-in, age and content rules. [verified: `claude-skills/skills/ready-for-review/SKILL.md:61`, `:77`] anchors: row12
18. `no-pr` means `gh` reported that the branch has no pull request, or the repository is not on GitHub. Any other `gh` failure is a halt at step 1. After that, a failed lookup cannot lead to step 8, because the saved PR flag decides. [verified: follows from the table; `claude-skills/skills/ready-for-review/SKILL.md:51` gives no rule for a failed `gh` today] anchors: row12 — superseded by row30: the `no-pr` event and the saved PR flag

Effects and limits:

19. The skill file must not grow, because the length gate denies a commit that grows a file already over its cap. Printing the events from the script is what makes the change fit. [verified: `claude/.claude/hooks/check-skill-length.sh:6-9`] anchors: row12
20. Step 7's closed list of complete outcomes becomes the event list, so tests of code pin it instead of tests of prose. Only the exception for `conflict` and an unresolved `findings` stays prose. Step 7 keeps its do-not-write lead-in, which a test requires ahead of the marker command. [verified: `claude-skills/skills/tests/test_ready_for_review_skill.py:878-937`; `claude/.claude/hooks/tests/test_hook_alignment.py:3398-3401`] anchors: row19
21. A branch that was never pushed is pushed at step 6, where today step 8 halts and asks for the push. It is a plain push of the current branch. [verified: `claude-skills/skills/ready-for-review/SKILL.md:150`; `claude/.claude/CLAUDE.md` § "Shipping"] anchors: row12 — superseded by row28: the whole claim, since the first push stays where the skill puts it today
22. Two sessions on one checkout and branch share a run. A `start` in one resets the other, whose next report is then refused. [verified: follows from row 15] anchors: row15 — superseded by row32: that the other session's next report is refused
23. The script runs under the Cursor adapter's environment, which exports the config directory into every Shell call. No one has run it inside Cursor. The attended check under Verification covers that. [unverified] anchors: row3
24. Under Cursor's Auto-Review with sandbox, writes to the config directory fail until the adapter's sandbox grant ships, so `start` stops there. `marker.sh` writes fail there today. This PR adds the run directory to that grant. [verified: `docs/cursor-adapter.md:193-194`, `:408`; `claude/.claude/scripts/cursor-adapter/cursor_adapter/core.py:81-101`] anchors: row3, row15
25. Nothing stops an agent from ignoring the script or reporting an event that is not true. [verified: design choice, rows 6 and 8] anchors: row6, row8
26. `select-tests.py` needs no change. Its rules already map the script, its tests, the skill, its tests, the settings file, the adapter and `docs/`. [verified: `claude/.claude/scripts/select-tests.py:803-810`, `:1014`, `:1023`, `:1049`, `:1054`] anchors: row12
27. The goal quoted on the `Ask:` line still holds. [engineer-verified: "Yes, that's the goal (Recommended)"] anchors: root
28. The script does not check the push. The facts it reads are the branch, HEAD and the tree's status, with untracked files always listed whatever the user's git config says. A push check would refuse step 6 on an unpublished branch until someone pushed it, which presses the agent to publish work that may not be the engineer's. It would also rest on a remote-tracking ref, which can be missing or stale. [verified: `claude-skills/skills/ready-for-review/SKILL.md:124`, `:139`, `:150`; `claude/.claude/scripts/branch-divergence-status.sh:131`; `claude/.claude/scripts/import-peer-worktrees.sh:42` for the untracked listing] anchors: row12
29. The transition function takes the saved run, the claimed state, the event, HEAD and whether the tree is clean. A report counts only in the run's own state and at the run's own commit. Three event names repeat across states (`passed`, `cache-hit` and `clean`), so the event name alone cannot show which step ran. [verified: design choice, pinned by the table tests] anchors: row7, row12
30. Step 5's event says whether a PR is open, because `pr-description` looks it up then and edits or drafts by the answer. A flag saved at step 1 goes stale when the run, or anyone else, opens the PR. An answer means `gh` replied, or the repository is not on GitHub. Any other `gh` failure is a halt, at step 1 and at step 5. [verified: `claude-skills/skills/pr-description/SKILL.md:18-24`; `claude-skills/skills/ready-for-review/SKILL.md:117`] anchors: row12 — superseded by row35: that today's lookup also settles a closed or merged PR
31. The run file holds the version, state, commit and last event per state, and nothing else.
    - It holds no body path. `pr-create-preflight.py create` already checks the path and the file before the PR opens. If a compaction drops the path, the agent runs `pr-description` again for a new file.
    - Every read holds each field to its closed shape: a state and events from the table, and a hex commit, absent only in `preconditions`. Anything else is `unreadable-run`, so no stored text reaches the output.
    - The temporary file comes from `tempfile.mkstemp`, which creates it exclusively under a random name.

    [verified: `claude/.claude/scripts/pr-create-preflight.py:43-51`, `:213-230`; `claude/.claude/scripts/transcript_analysis/cost_ledger.py:293-311` for the write] anchors: row15
32. Any session or subagent in the same checkout and branch can move or replace the run, and a report from one lands on the other's run when their states match. The script cannot tell callers apart. Step 7 therefore also keeps its own bars on unresolved findings and on steps that did not run, and `start` prints the state it replaced. [verified: follows from row 15; `claude/.claude/hooks/enforce-marker-script-shape.sh:928-930`, which bars only `marker.sh` calls] anchors: row15
33. The script needs no PreToolUse hook on its command shape. `marker.sh` has one because its writes release gates, and no gate reads the run file. The allow entries are exact strings, so any other form of the command still prompts. [verified: `claude/.claude/hooks/enforce-marker-script-shape.sh:4-18`; `claude/.claude/hooks/require-ready-for-review.sh:443-453`] anchors: row6, row12
34. `gh pr view` also returns a closed or merged PR, so step 1 reads `state`, and one that is not open halts for the engineer. If this is wrong, that halt never fires. [unverified] anchors: row30
35. `pr-description`'s lookup asks `gh` for `number,body,title` and no `state`, so it cannot tell a closed or merged PR from an open one. Row 30's evidence covers only an open PR and no PR at all. This PR adds `state` to that lookup. The fix belongs there and not in step 5's text, because `pr-description` chooses the mode and its standalone runs use the same lookup. [verified: `claude-skills/skills/pr-description/SKILL.md:18-24`] anchors: row30, row34

## Critical files

Follow, do not reinvent: the `REASON: <code>: <sentence>` line and the exit statuses 0, 1, 2 and 3 of `pr-create-preflight.py`, and `config_dir()` from `_config_dir.py`. In the tests, reuse `_clean_env` and `_INHERITED_GIT_VARIABLES` from the scripts tests' `conftest.py`, and follow `claude/.claude/hooks/tests/test_marker_worktree_keying.py` for the run key.

**Dispatch 1 (`code-writer`): the machine.**

- `claude/.claude/scripts/ready-for-review-run.py`: new and executable. The module docstring owns the output keys, reason codes, exit statuses and run-file fields. The table is data in the code, with each event's printed meaning beside it. Those meanings must carry these facts:
  - `passed` in `preconditions`:
    - It covers every step 1 bullet.
    - It needs `gh` to have shown an open PR or none, or a repository that is not on GitHub.
    - A closed or merged PR is a halt until the engineer says to open a new one, and then counts as none.
    - Any other `gh` failure is a halt.
  - `findings` means that a step-4 reviewer ran and returned findings, and is reported before any fix is committed. A denied spawn is never `findings`, whatever its consult returns.
  - `clean` in `review` means step 3's own definition of a clean pass.
  - `edited` and `in-sync` mean that a PR is open.
  - `drafted` means that no PR is open, by the same `gh` rule as step 1, and that the reported `BODY_FILE:` path names an existing, non-empty file.
  - `passed` in `hygiene` covers every step 6 bullet, pushed commits included, and the CI watch when a PR is open.
  - `created` means that `gh` shows an open PR, whichever attempt opened it. When step 5's path is no longer in context, the agent first runs `pr-description` again for a new file.
  - `published` covers the body re-fetch, the ledger block and the CI watch.
- The dirty-tree `REASON` sentence, in the same file, must say three things:
  - Commit only this run's own changes, through the code-review gate.
  - Leave every other change in place and report it to the engineer.
  - Never discard or stash.
- The `new-commit` `REASON` sentence must say that the run is back at step 2, and that step 2 must run on this commit before it is reported.
- `claude/.claude/scripts/tests/test_ready_for_review_run.py`: new
- `claude/.claude/settings.json`: 22 exact allow entries in the one literal form, for `start`, `next` and the 20 `report` commands
- `claude/.claude/scripts/cursor-adapter/cursor_adapter/core.py`: the run directory in `SANDBOX_WRITABLE_DIRECTORIES`, and the script's name in the comment that lists the writers
- `claude/.claude/scripts/tests/test_cursor_adapter_install_sandbox_dirs.py`: the run directory in the file's table of driven directories, which its completeness test requires, with a case that runs `start` in the restricted config directory and its control

```bash
scripts/venv-run.sh pytest claude/.claude/scripts/tests/test_ready_for_review_run.py claude/.claude/scripts/tests/test_cursor_adapter_install_sandbox_dirs.py claude/.claude/scripts/tests/test_cursor_adapter_install_sandbox_grant.py claude/.claude/hooks/tests/test_hook_alignment.py
```

**Dispatch 2 (`code-writer`), after dispatch 1: the skill and the docs.** Its verification is the `select-tests.py` run below.

- `claude-skills/skills/ready-for-review/SKILL.md`: the losses and gains listed under Approach
- `claude-skills/skills/tests/test_ready_for_review_skill.py`, which is at 992 lines and must stay at or under 1,000:
  - Shorten the pins on the Overview's fix loop, step 1's in-sync bullet, step 7's complete outcomes, and step 8's paragraph.
  - Remove the pins on step 3's loop-back sentence and on step 7's missing body file.
  - Pin the new Overview bullets, step 1's `start` bullet between the anchor check and the ticket bullet, step 6's no-remote-tracking halt, and step 7's new bullet.
  - Leave these pins alone, because their text does not change: the Overview's denied-spawn and re-plan sentences, step 0's exit-3 routing, step 6's divergence bullet and its no-sync check, and step 7's unresolved-findings bullet.
- `claude-skills/skills/pr-description/SKILL.md`: the PR lookup also reads `state`, and a closed or merged PR counts as no open PR, so it takes author mode. The two mode bullets keep their headings, which a test pins.
- `claude-skills/skills/tests/test_pr_lifecycle_skills.py`: pin both facts
- `claude/.claude/scripts/tests/test_ready_for_review_run.py`: the case that takes the command prefix from the skill text, since that text does not exist before this dispatch
- `docs/scripts.md`: an entry for the script
- `docs/design-decisions/ready-for-review-state-machine.md`: new. It records the alternatives, the fix-loop table, and why the machine advises for now.
- `docs/design-decisions/ready-for-review-base-drift.md`: a partial supersession note, because it cites step 7's closed list twice
- `CHANGELOG.md`: one entry

Projected diff: about 1,350 changed lines, about half of them tests. The commit-time size prompt will ask about it.

## Verification

```bash
scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py
scripts/venv-run.sh ruff check claude/.claude/ claude-skills/ plugins/ evals/
```

Tests must show:

- **Every refusal,** one case per reason code:
  - It exits 3 with its own reason code, spelled out in the test.
  - It leaves the run file byte for byte unchanged, except under `new-commit`.
  - A control that changes only the refused condition is accepted.
- **A wrong argument list** exits 2.
- **The table is total:**
  - Every state and event pair either gives the next state in the table above or is refused with `wrong-event`.
  - The expected table is written out in the test, not read from the script.
  - The expected table carries each state's `STEP` heading and events, and the printed block must match it.
  - These cases call the transition function in-process.
- **The claimed state counts.** For `passed`, `cache-hit` and `clean`, a report that names another state is refused with `wrong-state`, although the run's own state accepts that event.
- **A new commit,** one case per state from `verify` to `done`:
  - The first `report` is refused with `new-commit`, and the saved run is at `verify` for the new commit.
  - The next two reports, `verify passed` and `review clean`, are accepted.
  - `next` makes the same move, and a second `next` writes nothing.
  - Step 4's event is removed in `describe` and every later state, and kept in every earlier one.
- **A HEAD move in `preconditions`,** reached by `start` and by `conflict`, leaves the run there, and `passed` is then accepted.
- **Step 4 is owed again** after `start` over a finished run and after `conflict`: the next pass of `review` leads to `fidelity`.
- **Every row of the fix-loop table,** as a sequence of events ending at the stated state.
- **The clean-tree guard,** with real git, at `preconditions` and at `hygiene`:
  - `dirty-tree` for a modified file, a staged-only change, an untracked file, and an untracked file under `status.showUntrackedFiles=no`
  - accepted with only an ignored file
  - `git-failed` when `git status` fails
- **Run-file and branch faults,** with no traceback and no stored text in the output:
  - no run
  - invalid JSON, a missing or wrong-typed field, an unknown state, version or event, and an event holding a newline
  - an unwritable directory
  - a write that fails before the replace, which leaves the old run readable
  - a detached HEAD
- **`start` replaces** an unreadable run file, and prints `REPLACED` only for an unfinished run.
- **The run key.** With a linked worktree and a second branch whose name holds `/`, commands in one leave the others' run files unchanged.
- **The printed text.** Each fact listed for an event under Critical files is asserted against that event, and the dirty-tree and `new-commit` facts against their `REASON` sentences. The `no-run` and `unreadable-run` sentences name `start`.
- **One walk with real git,** in a scratch repository:
  1. `start` through `drafted`, `passed` and `written` reach `open-pr`.
  2. `created`, `published` and `closed` reach `done`, which prints the outcomes.
  3. After a new commit, `next` prints `verify`.
  4. The run reaches `done` again through `fidelity` and `edited`, and never prints `open-pr`.
- **Cursor's sandbox list.** `start` writes one file in its listed directory and nothing elsewhere. The control removes that directory, and `start` is refused with `unwritable-run`. This checks the list only, and is not evidence of a run inside Cursor.
- **Script, settings and skill agree:**
  - The script is executable, because the literal form runs it directly.
  - Every `STEP` value is a heading in `SKILL.md`.
  - The allow entries equal the script's 22 commands. Their prefix is the one the skill text uses for `start`, `next` and `report`, read from `SKILL.md`.
- **A closed or merged PR is not open to `pr-description`.** The skill's lookup asks for `state`, and its text sends a closed or merged PR to author mode.

Also check:

- `ready-for-review/SKILL.md` holds fewer than 29,866 characters, counted as characters and not bytes.
- `/skill-review` passes on both skill changes.

Attended checks before merge, using this worktree's script by path, because the installed path is the main checkout's copy:

- **Claude Code:** this branch goes through its own gate by following this worktree's `SKILL.md`, read by path, with the worktree's script in place of the installed one. Each printed `STEP` should match the step being done, and a mismatch at any step up to 7 ends the walk with no completion marker written. Write that marker only when step 7 of the merged `SKILL.md`, the copy on `origin/main`, also allows it, because the marker records only HEAD and not which text allowed the write. The installed path and the allow entries first run after the merge. Until then only the agreement test covers them.
- **Cursor, driven by the engineer:** in Allowlist mode with the sandbox off, `start`, `report preconditions passed` and `next` in a clean scratch repository. The last call should print `STATE: verify`.

Reverting the PR restores the old skill text. Leftover run files are then inert.

## Out of scope

- **Enforcement, the named next PR.** `marker.sh write ready-for-review` would refuse unless the run is at `record`, and the push would move after the record. The active bypass and its `.run-started` record could then go, which also simplifies the Cursor adapter. That changes a gate, so it gets its own plan.
- **Driving the steps without the agent.** A mod or a Stop hook could call the script later. That plan should check row 5 first.
- **Porting `/code-review`.** It fans out many reviewers and gets its own plan.
- **`/code-review`'s own open-PR test.** `code-review/SKILL.md` § "Review-findings persistence" takes any PR that `gh pr view` returns as open, so by row 34 it can write the findings block to a closed PR. That does not change this run's path, and step 8 still writes the block to the new PR.
- **Getting the skill under its 19,000-character cap.** Issues #1384 and #1686 track that work, and this PR removes only a small part of the excess.
- **Cleaning up old run files.** There is one small file per checkout and branch, and the other `*-markers` directories are not swept either.
- **The context-budget rule in step 1 and the Overview.** It stays in prose, because it depends on the session and not on the run.
