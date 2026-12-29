# A state machine for `/ready-for-review`

## Context

Add a state machine that records where a `/ready-for-review` run is and allows only the listed transitions, as the first part of a deterministic state machine for the review gates.
Ask: "So I've been using hooks to \"hack\" a state machine (look at the code review and ready for review skills and related hooks for example), but if I can use a proper deterministic state machine that works with the harness that is MUCH better." (carried from a handoff)

Series: this plan is for #1810, which has merged. Six PRs are still to merge, in this order, and each of PRs 2 to 6 gets its own plan. The fourth is conditional. The list replaces two items under "Out of scope": "Enforcement, the named next PR" and "Push and PR behavior, for a follow-up PR (row 48)".

1. **Evaluate native implementations (#1814).** A design record on driving the run from a Claude Code mod and from Cursor's analog. Check row 5 before proposing a mod, and say in the record what work follows from it.
   - Before PR 2, run `start`, `report preconditions passed` and `next` inside Cursor, in Allowlist mode with the sandbox off. Do this even if the research stalls, and fix a script failure before PR 2.
   - The check after Phase 5a (row 45) is still owed.
   - Update the statements in `docs/cursor-adapter.md` and `docs/design-decisions/ready-for-review-state-machine.md` that nobody has run the script inside Cursor, keeping the sandboxed-mode check open.
2. **Write check.** `marker.sh write ready-for-review` refuses unless the run is readable, is at `record`, and is for the commit being marked. It still relies on what the agent reported.
   - The refusal names its cause and the next command.
   - `docs/hooks.md` § "Gate deadlock recovery" covers a script that cannot run.
   - Add the deferred test case for the exit-1 line, and a deny test for a commit made after `record`.
   - Its plan covers that any session in the checkout can move the run (row 32), and that a gate now reads the run file (row 33).
3. **Push after the record.** The agent makes a branch's first push, as row 38 records.
   - Settle where that push goes, what it publishes, whose commits it carries, and a never-pushed branch that already has an upstream.
   - Cover every push or push-dependent step before the record: step 1's sync force-push and step 6's push and CI watch.
   - A run that withholds the marker gets no completion marker and no release wider than today's push-only one. Settle what it does with unpushed commits.
   - Say which step 7 bars stay, including the one for a branch with no PR and no remote tracking, and whether step 8's halt changes. Any release this PR adds is push-only and ends with the run, with deny tests for push, ready and create after a withheld run.
   - Then remove the active bypass, `.run-started` and `resume`, keeping or replacing `deactivate`'s cleanup and the run's `closed` event.
4. **Stop-hook driver (conditional).** Build the driver that `docs/design-decisions/ready-for-review-native-drivers.md` § "The driver" specifies, only on the condition in its § "When the driver is built".
5. **PR state.** Read an open, closed, merged, missing and unanswered PR lookup the same way at each site that decides a gate, push, diff base or PR write.
   - Each site keeps its own action: the push gate still releases on no answer, and step 7 still withholds the marker. No lookup gets looser without the engineer's approval.
   - Settle whether a run on a closed or merged PR halts and how it ends, and `/respond-pr`'s use of `pr-description` after a merge.
6. **Port `/code-review`.** Weigh a workflow per harness for its reviewer fan-out.

The review detail behind PRs 3 and 5 is in git-ignored files in the `gate-state-machine` worktree (see "Out of scope"), so keep that worktree until both are planned.

Today the step order, re-entry rules and halt conditions of `/ready-for-review` live in skill prose, and next-step hints also appear in `marker.sh` refusals and hook deny messages. `SKILL.md` is 29,821 characters against a 19,000-character cap (`check-skill-length.sh`). Past that cap, its later steps can be lost when a session is compacted. The same hook denies a commit that makes the file longer. The outcome wanted is that code holds the run's current step and answers "what next", under Claude Code and Cursor, and that the skill text it replaces is deleted in the same change.

## Approach

Add a script, `ready-for-review-run.py`, that is an explicit state machine for one `/ready-for-review` run: named states, a closed list of events, one transition table, and the current state saved in a file. The agent reports what happened, the script refuses any event the table does not allow, and it prints the next step. It tracks step order and keeps no record of whether the branch has a PR, and step 7 of the skill keeps the rule on what counts as complete. The script advises only. No hook, gate or `marker.sh` code changes in this PR.

**Commands.**

- `start` opens a new run at `preconditions` and replaces any earlier run for this checkout and branch, an unreadable one included. When it discards a run that was past `preconditions` and not `done`, it also prints `REPLACED: <state>`. The agent relays that line to the engineer and continues, because the script cannot tell another session's run from this one's restart after a halt.
- `next` prints the current state.
- `report <state> <event>` applies one event, saves the new state, and prints it.

The skill text, the allow entries and the tests all give one literal form, `~/.claude/scripts/ready-for-review-run.py <arguments>`, with no `python3` in front.

All three commands print the same block, so a `report` needs no `next` after it:

```text
STATE: review
STEP: 3. Code review (halt on findings)
EVENT: clean: <what must be true to report it>
EVENT: cache-hit: <what must be true to report it>
```

- `STEP` is the text of a `SKILL.md` heading, so the agent can find and re-read that section.
- The `EVENT` lines are the only events the run accepts in that state. The skill therefore needs no per-step reporting text.
- `record` prints step 5's event as `OUTCOME: describe <event>`, because step 7's list puts a condition on that event (row 72).
- `done` prints one `OUTCOME: <state> <event>` line each for `verify`, `review`, `fidelity`, `describe` and `record`. The `record` line tells the agent whether step 7 wrote the completion marker. The skill's Completion section does not change (row 73).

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
| `record` | 7 | `written`, `withheld` | | `open-pr` when step 5's event was `drafted`, otherwise `finish` |
| `open-pr` | 8 | `created` | | `publish` |
| `open-pr` | 8 | `skipped` | | `finish` |
| `publish` | 8 | `published` | | `finish` |
| `finish` | 9 | `closed` | | `done` |
| `done` | Completion | none | | |

- **A new commit.** Leaving `preconditions` records HEAD as the run's commit. A run in `preconditions` holds no commit, so step 1's sync can move HEAD freely. In every other state, `next` and `report` first compare HEAD with the run's commit. When they differ, the script moves the run to `verify`, records the new HEAD, and saves both.
  - `next` then prints `verify`.
  - A `report` is refused with `new-commit`, because the script cannot tell which commit that step ran on.
- **The claimed state.** A `report` whose `<state>` is not the run's state is refused with `wrong-state`, even when the run's state accepts an event of that name. A re-sent `report review clean` therefore cannot pass `fidelity`.
- **Step 4 has run** when the run holds an event for `fidelity`. `start`, `conflict` and a new commit in `describe` or any later state remove that event.
- **A draft body and an open PR.** The run file holds no answer on whether a PR is open, so the script accepts `drafted` either way. Step 7's list in the skill decides whether a draft counts (rows 66 and 83).
  - `drafted` means that `pr-description` wrote a body that did not reach a PR. The run then goes on, with no new halt at step 5, in each of these cases:
    - the lookup found no PR
    - the lookup failed
    - the repository is not on GitHub
    - the lookup found a PR, and `gh pr edit` on it failed or was denied (row 76)
  - With a PR open and no `gh pr edit` tried, the printed meaning of `drafted` tells the agent to run `pr-description` again first. When the draft stands, the agent reports `drafted` and the run goes on.
  - With no PR open, step 7 counts no step 5 event without an existing, non-empty body file, as today (row 71).
- **Step 7 asks `gh` before it counts a draft** (rows 83 and 84). When step 5's event is `drafted`, the agent runs `gh pr view --json state` at step 7.
  - Step 7's text lies past the compaction cut (row 10), so three other things bring the check back after a compaction (row 89):
    - `record` prints step 5's event from the run file.
    - The printed meaning of `written` names the check.
    - The Overview's re-read bullet, which survives the cut, sends the agent back to step 7's text.
  - The draft counts only when `gh` answers that no PR is open. That answer is a `state` other than `OPEN`, or the error `no pull requests found`, which `gh` also reports with a nonzero exit.
  - Any other error is not an answer, and that includes one saying that the repository has no GitHub remote. The agent retries once and then withholds the marker.
  - No earlier lookup and no memory of the PR decides this. The check therefore closes all three routes that row 83 names. The third, where the lookups at step 1 and step 5 both fail, needs no compaction.
  - When the check shows an open PR, the agent tells the engineer that a PR is open and that step 5 did not update its body. It adds that running `/ready-for-review` again retries the update. It mentions a failed or denied edit only when step 5 tried one.
  - When the check gets no answer, the agent tells the engineer that no marker was written for that reason, and gives the error or the denial it got. It adds that running `/ready-for-review` again helps only once that cause is gone.
- **What stays open after that check:**
  - Nothing enforces it. An agent can skip it or misreport it, like every other rule in step 7 (row 25).
  - `edited` and `in-sync` count on the agent's report, with no check at step 7, as today.
  - The check does not see a PR that someone opens after `gh` has answered. The marker then covers a PR body that this run never checked, as today.
- **When step 7 withholds the marker** and the run goes on, the agent reports `withheld` in place of `written`. Both lead to the same next state (row 68).
- **Whether step 8 opens a PR.** `record` leads to `open-pr` only after `drafted`.
  - `edited` and `in-sync` mean that `pr-description` found the branch's PR, so `record` leads to `finish`. A run that opened its own PR takes one of them after a CI fix, and skips step 8, when the lookup finds that PR and any edit it needs lands.
  - When the lookup or the edit fails there instead, the event is `drafted` and `record` leads to `open-pr`. The agent then reports `skipped` for a PR that step 1 or step 7's check found. It reports `created` for one that this run opened and neither of them found.
  - At `open-pr`, `skipped` means that step 8's own skip applied, or that step 7's check showed an open PR.
  - Steps 1 and 5 look a PR up as they do today, so a closed or merged PR that either lookup returns counts as the branch's PR (row 51).
- **A branch with no known PR whose step 7 check gets no answer** gets no completion marker, so the PR gate denies `gh pr create` and the run halts at step 8. Today that run gets the marker. The halt is accepted (row 88), and the re-run begins at step 0.
  - The gate's denial names none of step 7's bars. It says to write the marker only after steps 1 to 6 ran to completion, and in this run they did.
  - The printed meaning of `created` therefore says that this denial is a stop, and never a reason to write the marker (row 89).
- **A branch with no PR and no remote tracking** gets no completion marker at step 7 and halts at step 8, both as today. The agent reports `withheld`, and the run then stays at `open-pr` (rows 49 and 55).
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
| Step 6 conflict | `preconditions`, then every step again, step 4 included, as today. Step 1's `start` opens a new run there and prints no `REPLACED` line |
| CI fix, from step 6 on | `verify`, then every later step, step 4 included, and no second sync, as today. With the PR found and any edit it needs landed, `describe` takes `edited` or `in-sync`, so `record` leads to `finish` |
| Step 8 halt, on a branch with no remote tracking or after a step 7 check that got no answer | `withheld` leads to `open-pr`, and the halt reports no event, so the run stays there. The re-run, after the push or once `gh` answers, begins at step 0, as today, and step 1's `start` replaces the halted run |

If the agent commits a step-4 fix before reporting `findings`, the script refuses the late report and step 4 runs once more. That costs one reviewer pass and skips nothing. The skill's fix-loop bullet states this condition, so the text and the script agree.

**Fit with the rest of the workflow.**

- **`/plan-it`, `/plan-review`, `/code-review`, `/pr-description` and `/respond-pr`:** no file of theirs changes, and no step heading they cite changes.
- **The push and PR gate:** it still reads only the active marker and the completion marker. A `/respond-pr` push never touches the run file.
- **Publishing a branch:** who pushes and when does not change. Step 7 still writes no completion marker for a branch with no PR and no remote tracking, so `gh pr create` still needs the re-run after the push (row 55). Step 8 keeps its halt there, because its text does not change.
- **`/handoff`:** a fresh session begins at step 0, and step 1's `start` resets the run, as today. The verification and review markers still save the finished work. Step 4 runs again, as it does today.
- **Linked worktrees:** the run is keyed by checkout path and branch, so each worktree has its own.
- **Autonomous shipping:** 24 exact `permissions.allow` entries cover every command of the script, so the script adds no permission prompt under Claude Code. Step 7's `gh pr view` has no allow entry, like the ones that steps 1, 5 and 6 already run. Where those ask for approval, a run that drafts asks once more (row 86).
- **Repositories without a remote:** step 1 already halts there, because the divergence script needs `origin`.
- **Repositories not on GitHub:** step 1 reports `passed`, step 5 drafts a body and `drafted` is true. Step 7's check gets no answer, so the agent reports `withheld`. The run stops at step 8, as today, because no GitHub PR can be opened there.
  - What stops it changes. Today `gh pr create` itself fails, and now the PR gate denies it first. The agent has already given the engineer the error that `gh` printed at step 7.
  - The marker that is no longer written there releases only PR commands and a push to a branch with an open PR, and such a repository has neither.
- **An installation that lacks the script:** step 1 halts at `start` with its existing `./install.sh` instruction. This happens only where `~/.claude/scripts` is a real directory with one link per file. It is normally one directory link, so the script and the skill text arrive in the same `git pull`.
- **Cursor:** the script needs no session id, only `python3`, `git` and a writable config directory.
  - The target run mode is Auto-Review with the sandbox (row 42). Until Phase 5a of the Cursor adapter ships its sandbox grant, `marker.sh activate` fails there at step 0, so a run stops before any review is spent. This PR adds the run directory to that grant.
  - Until then, the documented mode is Allowlist with the sandbox off, which asks for approval on every Shell call. A clean run there asks 10 more times when a PR is open and 13 when the run opens one, step 7's `gh pr view` included, and each fix loop adds more.
  - This PR ships before Phase 5a, and the check inside Cursor follows Phase 5a (rows 43 and 45). `docs/cursor-adapter.md` gains one item that tells the Phase 5a change to run it (row 52).

**What the skill loses,** all of it now held by the script or restated elsewhere in the same file:

- Overview: "return to step 2 and continue in order" with its reason. The sentences on a denied step-4 spawn and a re-plan verdict stay whole.
- Step 1: the end of the PR bullet, about what steps 5 and 8 do when no PR exists.
- Step 1: the end of the in-sync bullet, about re-running step 2 and the marker's SHA.
- Step 3: the end of the paragraph that runs `/code-review`, about the Overview's rule bringing the loop back through step 2. The disposition paragraph after it stays whole.
- Step 4: "return to step 2, and do not re-run this step on its own output".
- Step 6: the clean-tree bullet. The push bullet stays whole.
- Step 7, these removals:
  - the present wording of the closed list of complete outcomes
  - the present wording of the body-file sentence that ends the same bullet, whose condition stays in the shorter sentence below
  - the bullet on a deferred session
  - the words "You are not in a git repository, or" from the bullet on having nothing to gate, because `start` is refused outside a repository, so a run there halts at step 1
- Step 7 keeps these texts:
  - the sentence ahead of the closed list, "Any of steps 1–6 did not run, or ended in an outcome its own text does not define as complete."
  - the bullet on unresolved findings, with its rule that a DEFERred or SETTLED finding counts as resolved
  - the rest of the bullet on having nothing to gate, "the branch has no PR and no remote tracking (nothing to gate)", now with a capital first letter

**What it gains.** The three blocks below are the text itself, because an agent follows it as instructions.

The Overview's first paragraph ends with this lead-in and list. They stay ahead of the paragraph on halts, whose "the fix loop above" points back at them:

```markdown
`~/.claude/scripts/ready-for-review-run.py` tracks the run:
- After each step, run `report <state> <event>` with the printed `STATE` and the one true `EVENT`. If none is true, report nothing.
- Follow the section `STEP` names, and re-read it from this file after compaction.
- If the step is unclear, run `next`. `start` discards the run.
- On exit 3, act on the `REASON` line. On any other failure, stop and report.
- Fix loop: commit the fix, then run `next`. Step 4 re-runs on its own fix unless `findings` was reported first.
```

Step 1 gains one bullet directly after the anchor check, so a session that re-anchors and restarts the step runs it in the right checkout:

```markdown
- Run `~/.claude/scripts/ready-for-review-run.py start`. On a nonzero exit, halt with its `REASON` line, or the next bullet's `./install.sh` instruction when the script does not exist. Relay any `REPLACED` line to the engineer and continue.
```

Step 7's list of reasons not to write the marker gains the end of the first bullet here, and the whole of the second:

```markdown
- Any of steps 1–6 did not run, or ended in an outcome its own text does not define as complete. Short of full execution, only these are complete: `no-executable-code`, `no-commands`, `cache-hit`, `no-skills`, `in-sync`, and `drafted` if `gh pr view --json state`, run now, shows no open PR. On any error but `no pull requests found`, retry once, then withhold. With no PR open, step 5 also needs a reported `BODY_FILE:` path to an existing, non-empty file.
- After any `gh` check, directly before the write, `next` does not print `STATE: record`.
```

- The bullet's first sentence is what bars an incomplete outcome. The closed list names only the outcomes that count although the step did not run in full. `passed`, `clean`, `resolved` and `edited` count and are not in it (row 84).
- `next` runs after the `gh` check, so the check on the run's state stands closest to the write.
- The body-file sentence covers every step 5 event, as today (row 71).
- `next` compares HEAD with the run's commit, so neither bullet needs a condition about the current commit.

Steps 0 and 8 do not change. Step 0's exit-3 routing and its fixture block therefore still cover `marker.sh` alone.

These rules bind the text this change adds to `ready-for-review/SKILL.md`:

- The file ends below its committed 29,821 characters, because the length gate denies a commit that makes it longer.
- If the text does not fit, shorten the gains, but not step 7's closed list, its `gh` check or its body-file condition.
- Cut no text that the list of losses does not name.
- The script's full path appears in two places only, the Overview's lead-in and step 1's bullet. Every other gain writes the bare command name.

The staged file holds 29,785 characters by `wc -m`. Step 7's check adds 112 and the order in the `next` bullet adds 14, while shorter wording in the Overview's list removes 94. Those edits, applied to a copy in memory, give 29,817, which leaves 4 under the bound.

**Alternatives set aside.**

- **The earlier design, a read-only `next` that works the step out from git and the markers.** The records it needs do not exist for steps 4, 5 and parts of 6 and 8, so it named later steps over unfinished ones.
- **Only a line telling the agent to re-read the skill after a compaction.** It recovers the text but not the place in the run. The Overview bullet above includes it.
- **A mod.** It could advance the steps itself, but only under Claude Code (rows 3 and 5). It would still need this table, and can call the script later.
- **A state-machine library.** The table is about 20 rows. A dependency would have to be installed on every consumer's machine.
- **A record in the run file of whether the branch has a PR.** The script would then refuse `drafted` beside a known PR. It learns of a PR only from this run's reports, while the agent also learns of one from step 6, an earlier run or the engineer. That record is a second, narrower copy of step 7's rule, and it misses whatever the reports leave out (rows 64 and 67).
- **An event of its own, `edit-failed`, for a failed or denied edit of the PR's body.** It bars the marker only in the pass that sent the edit. A later pass that drafts overwrites it, and it leaves both routes that start with a failed lookup open (row 83).
- **`gh pr list --head <branch>` for step 7's check.** It exits 0 with an empty list, which is easier to tell from a failure. It matches on the branch name alone, so it misses a PR whose head branch has another name, and it can show another fork's PR. Steps 1 and 5 and the push gate all look the PR up with `gh pr view`.
- **Counting `gh`'s error in a repository with no GitHub remote as "no PR open".** The marker would release nothing there, and the run would still stop at step 8. The wording of that error is not confirmed (row 90), and the skill has 4 characters left for it.
- **The check inside the script, or inside `marker.sh write`.** In the script it would move the rule out of the skill's text, which row 66 keeps there. In `marker.sh` it would change a gate, which this PR does not do.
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
8. This PR carries the whole state machine at about 1,300 to 1,600 lines, with no split. The quote answers "Do you want me to have the plan rewritten to Fable's design, as one PR of about 1,300–1,600 lines, and run plan review on it again?" [engineer-verified: "sure, and this works with the SDLC I currently have in htis repo?"] anchors: root — superseded by row37: the 1,300 to 1,600 lines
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

    [verified: `claude/.claude/scripts/marker.sh:1067-1183`; `claude-skills/skills/ready-for-review/SKILL.md:61`, `:95-117`; `claude/.claude/hooks/check-skill-length.sh:143`] anchors: root, row7 — superseded by row54: the count of characters over the cap
13. The transition function is pure. It takes the saved run, the event, HEAD and the guard facts, and returns a new run or a refusal. A saved run that names an unknown state or an unknown version is unreadable, never repaired. [verified: design choice, pinned by the table tests] anchors: row7, row12 — superseded by row29: the list of inputs
14. Step 4 runs again after a sync and after a CI fix, and not after its own fix. [verified: `docs/design-decisions/ready-for-review-base-drift.md` § "Why a clean trial merge is reported, not synced"; `docs/design-decisions/ready-for-review-fix-loop-convergence.md:26`, `:34`] anchors: row12
15. The run file is `<config-dir>/ready-for-review-run-markers/<repo-hash>.<branch-hash>.json`, replaced atomically through a temporary file in the same directory. It holds the version, state, commit, step-4 flag, PR flag, body path and last event per state. The `-markers` suffix puts it under the existing ignore rule and the existing bar on direct writes by reviewer and `code-writer` agents. [verified: `.gitignore:120`; `claude/.claude/hooks/enforce-marker-script-shape.sh:417-424`] anchors: row12 — superseded by row31: the field list
16. The only facts the script reads are local git facts: the branch, HEAD, the tree's status and the remote-tracking refs. A remote's copy can be stale, so this check can only refuse `passed`. It never sends the agent to push. [verified: design choice; `git for-each-ref --points-at` listed the matching remote refs when run in this worktree] anchors: row12 — superseded by row28: the remote-tracking refs and the push check
17. The script reads no marker and makes no network call. Steps 2 and 3 keep their own cache checks, with their opt-in, age and content rules. [verified: `claude-skills/skills/ready-for-review/SKILL.md:61`, `:77`] anchors: row12
18. `no-pr` means `gh` reported that the branch has no pull request, or the repository is not on GitHub. Any other `gh` failure is a halt at step 1. After that, a failed lookup cannot lead to step 8, because the saved PR flag decides. [verified: follows from the table; `claude-skills/skills/ready-for-review/SKILL.md:51` gives no rule for a failed `gh` today] anchors: row12 — superseded by row30: the `no-pr` event and the saved PR flag — superseded by row50: the halt at step 1 on any other `gh` failure

Effects and limits:

19. The skill file must not grow, because the length gate denies a commit that grows a file already over its cap. Printing the events from the script is what makes the change fit. [verified: `claude/.claude/hooks/check-skill-length.sh:6-9`] anchors: row12
20. Step 7's closed list of complete outcomes becomes the event list, so tests of code pin it instead of tests of prose. Only the exception for `conflict` and an unresolved `findings` stays prose. Step 7 keeps its do-not-write lead-in, which a test requires ahead of the marker command. [verified: `claude-skills/skills/tests/test_ready_for_review_skill.py:878-937`; `claude/.claude/hooks/tests/test_hook_alignment.py:3399-3402`] anchors: row19 — superseded by row67: that the closed list becomes the event list, and that only the exception for `conflict` and an unresolved `findings` stays prose
21. A branch that was never pushed is pushed at step 6, where today step 8 halts and asks for the push. It is a plain push of the current branch. [verified: `claude-skills/skills/ready-for-review/SKILL.md:150`; `claude/.claude/CLAUDE.md` § "Shipping"] anchors: row12 — superseded by row28: the whole claim, since the first push stays where the skill puts it today — superseded by row38: row 28's reason here, since the agent now makes the first push — superseded by row49: row 38's change here, since step 8 keeps its halt
22. Two sessions on one checkout and branch share a run. A `start` in one resets the other, whose next report is then refused. [verified: follows from row 15] anchors: row15 — superseded by row32: that the other session's next report is refused
23. The script runs under the Cursor adapter's environment, which exports the config directory into every Shell call. No one has run it inside Cursor. The attended check under Verification covers that. [unverified] anchors: row3 — superseded by row45: when that check runs
24. Under Cursor's Auto-Review with sandbox, writes to the config directory fail until the adapter's sandbox grant ships, so `start` stops there. `marker.sh` writes fail there today. This PR adds the run directory to that grant. [verified: `docs/cursor-adapter.md:193-194`, `:408`; `claude/.claude/scripts/cursor-adapter/cursor_adapter/core.py:81-101`] anchors: row3, row15
25. Nothing stops an agent from ignoring the script or reporting an event that is not true. [verified: design choice, rows 6 and 8] anchors: row6, row8
26. `select-tests.py` needs no change. Its rules already map the script, its tests, the skill, its tests, the settings file, the adapter and `docs/`. [verified: `claude/.claude/scripts/select-tests.py:803-810`, `:1014`, `:1023`, `:1049`, `:1054`] anchors: row12 — superseded by row54: the reason and its citations
27. The goal quoted on the `Ask:` line still holds. [engineer-verified: "Yes, that's the goal (Recommended)"] anchors: root
28. The script does not check the push. The facts it reads are the branch, HEAD and the tree's status, with untracked files always listed whatever the user's git config says. A push check would refuse step 6 on an unpublished branch until someone pushed it, which presses the agent to publish work that may not be the engineer's. It would also rest on a remote-tracking ref, which can be missing or stale. [verified: `claude-skills/skills/ready-for-review/SKILL.md:124`, `:139`, `:150`; `claude/.claude/scripts/branch-divergence-status.sh:131`; `claude/.claude/scripts/import-peer-worktrees.sh:42` for the untracked listing] anchors: row12 — superseded by row38: that the first push waits for someone other than the agent — superseded by row49: row 38's change here, since step 8 keeps its halt
29. The transition function takes the saved run, the claimed state, the event, HEAD and whether the tree is clean. A report counts only in the run's own state and at the run's own commit. Three event names repeat across states (`passed`, `cache-hit` and `clean`), so the event name alone cannot show which step ran. [verified: design choice, pinned by the table tests] anchors: row7, row12
30. Step 5's event says whether a PR is open, because `pr-description` looks it up then and edits or drafts by the answer. A flag saved at step 1 goes stale when the run, or anyone else, opens the PR. An answer means `gh` replied, or the repository is not on GitHub. Any other `gh` failure is a halt, at step 1 and at step 5. [verified: `claude-skills/skills/pr-description/SKILL.md:18-24`; `claude-skills/skills/ready-for-review/SKILL.md:117`] anchors: row12 — superseded by row35: that today's lookup also settles a closed or merged PR — superseded by row41: the halt at step 1 — superseded by row50: the halt at step 5 — superseded by row56: that step 5's event alone says whether the branch has a PR — superseded by row64: that an answer saved at step 1 cannot be used at step 5 — superseded by row67: row 64's change here, since the run holds no PR state — superseded by row76: that `pr-description` edits or drafts by the lookup's answer alone — superseded by row81: row 76's change here, since a failed or denied edit has its own event — superseded by row83: row 81's change here, since such an edit is reported as `drafted` again
31. The run file holds the version, state, commit and last event per state, and nothing else.
    - It holds no body path. `pr-create-preflight.py create` already checks the path and the file before the PR opens. If a compaction drops the path, the agent runs `pr-description` again for a new file.
    - Every read holds each field to its closed shape: a state and events from the table, and a hex commit, absent only in `preconditions`. Anything else is `unreadable-run`, so no stored text reaches the output.
    - The temporary file comes from `tempfile.mkstemp`, which creates it exclusively under a random name.

    [verified: `claude/.claude/scripts/pr-create-preflight.py:43-51`, `:213-230`; `claude/.claude/scripts/transcript_analysis/cost_ledger.py:293-311` for the write] anchors: row15
32. Any session or subagent in the same checkout and branch can move or replace the run, and a report from one lands on the other's run when their states match. The script cannot tell callers apart. Step 7 therefore also keeps its own bars on unresolved findings and on steps that did not run, and `start` prints the state it replaced. [verified: follows from row 15; `claude/.claude/hooks/enforce-marker-script-shape.sh:928-930`, which bars only `marker.sh` calls] anchors: row15
33. The script needs no PreToolUse hook on its command shape. `marker.sh` has one because its writes release gates, and no gate reads the run file. The allow entries are exact strings, so any other form of the command still prompts. [verified: `claude/.claude/hooks/enforce-marker-script-shape.sh:4-18`; `claude/.claude/hooks/require-ready-for-review.sh:443-453`] anchors: row6, row12
34. `gh pr view` also returns a closed or merged PR, so step 1 reads `state`, and one that is not open halts for the engineer. If this is wrong, that halt never fires. [unverified] anchors: row30 — superseded by row48: that step 1 reads `state` and halts
35. `pr-description`'s lookup asks `gh` for `number,body,title` and no `state`, so it cannot tell a closed or merged PR from an open one. Row 30's evidence covers only an open PR and no PR at all. This PR adds `state` to that lookup. The fix belongs there and not in step 5's text, because `pr-description` chooses the mode and its standalone runs use the same lookup. [verified: `claude-skills/skills/pr-description/SKILL.md:18-24`] anchors: row30, row34 — superseded by row48: that this PR adds `state` to that lookup
36. The `pr-description` lookup change stays in this plan's scope. [engineer-verified: "Keep it (Recommended)"] anchors: root — superseded by row48: that the lookup change stays in scope
37. This plan goes ahead at its `Projected diff:` without a split. [engineer-verified: "Proceed anyway"] anchors: root
38. The agent makes the first push of a branch that was never pushed. The quote answers "During /ready-for-review on a new branch that was never pushed, who should make the first push?" [engineer-verified: "Agent pushes (Recommended)"] anchors: root — superseded by row48: that this PR has the agent make that push
39. That push is step 6's, as a plain push of the current branch.
    - The shipping rule already covers it, and the branches this repo's own tooling creates have no upstream until it happens.
    - No gate changes: this run's active marker releases a push.
    - The script still does not check it. Row 28's reason about a missing or stale remote-tracking ref stands.

    [verified: `claude/.claude/CLAUDE.md` § "Shipping"; `claude/.claude/scripts/worktree-ensure.sh:214`; `claude/.claude/hooks/require-ready-for-review.sh:386-388`] anchors: row28, row38 — superseded by row49: that step 6 makes the first push
40. The two cases where step 6 halts instead of making that push are this plan's own reading of unclear ownership, which row 38's quote does not name. The open-PR case rests on a premise no one has run: a fork's pull request checked out with `gh` has no remote-tracking branch. If that is wrong, step 6 treats such a checkout as it does today. [unverified] anchors: row38 — superseded by row49: the whole row, since step 6 makes no first push
41. Step 5 settles whether a PR is open, closed or merged, and only `drafted` leads to `gh pr create`.
    - Step 1 keeps its early halt on a closed or merged PR, because steps 2 to 4 are the costly ones.
    - Step 1 has no halt for a failed `gh` lookup. An outage there would end the run before any verification or review, and step 5 needs the answer anyway.
    - A check inside step 8 was set aside. It would repeat what `drafted` already requires, in a paragraph a test pins word for word.

    [verified: the transition table; `claude-skills/skills/ready-for-review/SKILL.md:51`, `:117`, `:150`; `claude-skills/skills/tests/test_ready_for_review_skill.py:360-390`] anchors: row30, row34, row35 — superseded by row48: every halt on a closed or merged PR — superseded by row50: what it says about a failed `gh` lookup — superseded by row51: that step 5 settles whether a PR is open, closed or merged — superseded by row56: that step 8 needs no check of its own
42. The run mode to support in Cursor is Auto-Review with the sandbox. [engineer-verified: "We need to use auto review with sandbox. That has the most parity with auto mode in Claude"] anchors: row3
43. This PR ships before Phase 5a of the Cursor adapter. The quote answers "Do you want the state machine built first (option 1), or Cursor Phase 5a first (option 2)?" [engineer-verified: "State machine first"] anchors: root
44. In the target mode the script adds no approval prompt once the sandbox grant ships. On Cursor, sandboxed writes to a granted directory landed with no prompt (`.claude/plans/cursor-adapter.md`, result C6). No run has tried a granted directory inside the config directory. [unverified] anchors: row24, row42
45. The check inside Cursor runs after Phase 5a, because a config-directory write fails in the target mode until then. Until it runs, nothing shows that this script works inside Cursor, and the design document says so. The new time for the check is this plan's own, which row 43's quote does not name. [verified: `docs/cursor-adapter.md:193-194`, `:267`, `:408`; `claude/.claude/scripts/cursor-adapter/parity-exceptions.json:25`] anchors: row23, row42, row43
46. `docs/cursor-adapter.md` needs no edit in this PR. It already says that every Shell call prompts in the documented mode, and that marker writes fail in the sandboxed one. The script adds more calls of that kind and no new kind of difference. [verified: `docs/cursor-adapter.md:183`, `:193-194`, `:408`] anchors: row24, row42 — superseded by row52: that the file needs no edit in this PR
47. The closed-or-merged-PR halt at step 5 with `pr-description`'s report of that PR, and the move of the failed-`gh` halt from step 1 to step 5, stay in this plan's scope. [engineer-verified: "Keep both (Recommended)"] anchors: root — superseded by row48: that the closed-or-merged-PR halt and `pr-description`'s report of that PR stay in scope — superseded by row53: that the move of the failed-`gh` halt stays in scope
48. The agent's first push inside `/ready-for-review` and the new handling of closed or merged PRs leave this plan's scope. [engineer-verified: "Cut both (Recommended)"] anchors: root
49. Step 8 keeps its halt on a branch with no remote tracking, and the script does not check the push. Two things in this plan let a run reach that halt. They are the architect's own choices, which row 48's quote does not name.
    - `passed` in `hygiene` accepts such a branch, because step 8 is where the skill stops it.
    - Step 7's bullet on having nothing to gate goes, so the completion marker is written before the halt. With that bullet, no event would be true at `record`, and the run would stop one step early with no text to say why. After the push, that marker releases `gh pr create` without a re-run, and only at the HEAD that passed steps 1 to 6.

    [verified: the transition table; `claude-skills/skills/ready-for-review/SKILL.md:139`, `:150`; `claude/.claude/hooks/require-ready-for-review.sh:436-453`] anchors: row28, row48 — superseded by row55: the second bullet, that step 7 writes the marker before the halt
50. Row 48's cut takes two more things with it: `pr-description`'s lookup change, and every halt on a failed `gh` lookup. That is the session's reading of the answer. The question named only a first push and closed or merged PRs, so the quote does not cover the failed lookup. If the reading is wrong, the halt at step 5 comes back. [unverified] anchors: row48 — superseded by row53: that cutting the failed-lookup halt is only the session's reading
51. A closed or merged PR behaves as it does today. The skill and `pr-description` look a PR up without its `state`, so when `gh` returns such a PR they treat it as the branch's PR. Step 5 then reports `edited` or `in-sync`, and the run skips step 8. A failed lookup has no rule today and gets none here. [verified: `claude-skills/skills/ready-for-review/SKILL.md:51`, `:117`, `:150`; `claude-skills/skills/pr-description/SKILL.md:18-24`] anchors: row30, row48 — superseded by row56: that a failed lookup gets no rule here — superseded by row76: that step 5 always reports `edited` or `in-sync` for a PR the lookup returns, since a failed or denied edit is reported as `drafted` — superseded by row81: row 76's reason here, since that edit is reported as `edit-failed` — superseded by row83: row 81's change here, since that edit is reported as `drafted` again
52. `docs/cursor-adapter.md` joins this PR for one item, the deferred in-Cursor check, in the list of what the Phase 5a change must re-check. [engineer-verified: "Add it (Recommended)"] anchors: root
53. The halt on a failed `gh` lookup leaves this plan's scope. [engineer-verified: "Cut it too (Recommended)"] anchors: root
54. The figures below come from the tree with `origin/main` at `0f4e319d` merged in.
    - `ready-for-review/SKILL.md` holds 29,821 characters by `wc -m`, about 10,800 over its cap.
    - `select-tests.py` needs no change. It selects by file name, import and override, and a new script finds its own test by name. It runs every changed test file, and the settings file's override adds `test_hook_alignment.py`.
    - It selects no test for a change to this skill or to a document, and `core.py`'s override leaves out the sandbox grant test. The commands in this plan therefore name four unselected test files that check what this diff edits. CI runs the rest.

    [verified: `claude/.claude/scripts/_named_tests.py:110-121`, `:147-150`, `:239-257`; `claude/.claude/scripts/select-tests.py:363-404`; `docs/design-decisions/local-test-selection-is-name-and-import-only.md` § "Accepted costs"] anchors: row12, row19 — superseded by row63: that this plan's commands name four unselected test files
55. Step 7 keeps its bar on a completion marker for a branch with no PR and no remote tracking. Without the bar, that marker would release `gh pr create` after the push with no re-run, which changes what the gate lets through. That this PR should leave that alone is the session's reading, which row 48's quote does not name.
    - `nothing-to-gate` is an event of its own, so the run reaches step 8's halt and `written` stays true to its name.
    - It shares `written`'s next-state rule, with no refusal when a PR exists. A false report there writes no marker, so it cannot open the gate.
    - A script check for remote tracking was set aside for row 28's reasons.

    [verified: `claude-skills/skills/ready-for-review/SKILL.md:139`, `:150`; `claude/.claude/hooks/require-ready-for-review.sh:436-453`] anchors: row28, row48 — superseded by row57: the reason in its third bullet — superseded by row68: the event `nothing-to-gate`, which `withheld` replaces
56. `drafted` says only that `pr-description` wrote a draft, and step 8 keeps its skip on step 1's answer, which the event `pr-found` reports. Together they keep today's behavior when step 5's lookup gets no answer.
    - A draft does not show that no PR exists. `pr-description` states no rule for a failed lookup, and step 7 today accepts the draft it writes then.
    - If `drafted` required an answered lookup, no event would be true after a failed one or in a repository not on GitHub. That stall is the halt row 53 cut.
    - If `drafted` always led to `gh pr create`, one failed lookup could open a second PR beside a closed one that step 1 found. The PR gate looks up no PR before a create.
    - Reporting `in-sync` for that case was set aside, because the Completion summary would then claim a check of the PR's body that never ran.

    [verified: `claude-skills/skills/pr-description/SKILL.md:18-24`; `claude-skills/skills/ready-for-review/SKILL.md:51`, `:135`, `:150`; `claude/.claude/hooks/require-ready-for-review.sh:429-434`] anchors: row30, row48, row53 — superseded by row61: that `drafted` says only that a draft was written, and that step 7 today accepts a draft after a failed lookup, which it does only when no PR is open — superseded by row64: that the event `pr-found` reports step 8's skip — superseded by row67: row 61's change to what `drafted` says, since the event again says only that a draft was written — superseded by row68: the event that reports step 8's skip, which is `skipped` — superseded by row84: that step 8's skip rests on step 1's answer alone, and that today's behavior is kept when step 5's lookup gets no answer
57. The script does not check remote tracking at `record`, for these reasons:
    - `report record written` comes after `marker.sh write`, so refusing it cannot stop the marker.
    - Hiding `written` from the output of `next` would only advise, and step 7's own bullet gives the same advice at that moment.
    - Only `marker.sh write` can stop the marker, and the enforcement PR changes that command.

    [verified: the transition table; `claude-skills/skills/ready-for-review/SKILL.md:130-146`] anchors: row28, row55
58. The tests compare each printed event meaning, and the `dirty-tree` and `new-commit` sentences, whole with text spelled out in the test. These strings take over conditions that right-bounded pins on the skill hold today. A check for a phrase would still pass after a later edit appends an exception. [verified: `claude-skills/skills/tests/test_ready_for_review_skill.py:878-937`] anchors: row20 — superseded by row70: that `dirty-tree` and `new-commit` are the only refusal sentences compared whole
59. The two test files share no copied string, and no shared module is added.
    - `test_ready_for_review_run.py` spells out what the script prints. It takes each `STEP` heading from `SKILL.md` by step number, because the script does not read that file.
    - `test_ready_for_review_skill.py` checks the skill text, so it takes the script's own words from the loaded script. A renamed event then fails until the skill text follows.
    - Constants in `helpers.py` were set aside. That file is at its exact size ceiling, so one more line there also needs an edit to its exception row.

    [verified: `claude-skills/skills/test-conventions/SKILL.md` § "6. Test data"; `code-file-size-exceptions.toml:481-484`; `pyproject.toml:18`; `claude/.claude/scripts/tests/test_pr_create_preflight.py:64-70`] anchors: row13, row20 — superseded by row74: its first sentence, since three test files held copies of the values row 74 names, and a shared module now holds them
60. The new item in `docs/cursor-adapter.md` goes in the "Marker-gated gates" list, under the entry that says a `marker.sh` write fails while the sandbox grant is dormant. The document has no list of what the Phase 5a change must re-check, only one such sentence, which sits in that same list among residuals of a signalling limit. The script signals no process, so it does not belong among those. Reading row 52's "list" as "Marker-gated gates" is this plan's own. [verified: `docs/cursor-adapter.md:406-413`] anchors: row24, row52
61. `drafted` is not true while the run knows of an open PR for the branch. A draft there therefore cannot lead to the completion marker, which releases a push and `gh pr ready`.
    - Today step 5's complete outcomes for an open PR are an applied edit and an already-in-sync report. Step 7 accepts a draft file only "With no PR open".
    - A run reaches `record` only through a step 5 event. Step 7's `next` bullet therefore withholds the marker here, with no new skill text.
    - A PR that this run opened counts too. After a CI fix, step 1's answer still says that there was none.
    - An exception in step 7's prose was set aside. The run would already be at `record`, with no way back to step 5 except a new `start`.
    - Saving step 1's answer, so that the script itself refuses `drafted`, was set aside. It needs a second step 1 event and a refusal code of its own. The printed meaning already carries the condition, as it does for every other outcome that the script cannot see.
    - When no lookup still in the agent's context shows a PR, nothing tells the run that one is open, as today.

    [verified: the transition table; `claude-skills/skills/ready-for-review/SKILL.md:117`, `:135`; `claude/.claude/hooks/require-ready-for-review.sh:443-453`] anchors: row30, row53, row56 — superseded by row64: that the agent's memory and the printed meaning hold the condition on `drafted`, and that saving step 1's answer was set aside — superseded by row67: that `drafted` is not true while a PR is open, that step 7's `next` bullet withholds the marker there, that an exception in step 7's prose was set aside, and row 64's changes here
62. Row 53's quote covers the halt that this plan had added, and not step 7's bar on the marker, which the skill has today. That is this plan's own reading of the answer. Under it, a failed lookup at step 5 stops a run only when the run knows of an open PR, and step 7 withholds the marker from that run today. The stop comes two steps earlier than today, and no run loses a marker that it gets today. If the reading is wrong, the run should go on instead, and its completion marker would cover an open PR whose body was never synced. [unverified] anchors: row53, row61 — superseded by row65: that no run loses a marker that it gets today — superseded by row67: that a draft beside a known PR stops the run at step 5, and row 65's change here — superseded by row83: that no run loses a marker that it gets today
63. This plan's commands name no test file for a path that `select-tests.py` leaves to CI, because the repository's instructions bar widening that run by hand. CI's `tests` check covers the skill's citations, its step 1 and step 8 commands, and the new design document. Dispatch 1 still runs the sandbox grant test directly. That test reads the list dispatch 1 edits, and `select-tests.py` does not leave `core.py` to CI. [verified: `CLAUDE.md` § "Commands"; `claude/.claude/scripts/select-tests.py:91`, `:388-389`; `claude/.claude/scripts/_named_tests.py:147-150`; `claude/.claude/scripts/tests/test_cursor_adapter_install_sandbox_grant.py:75`] anchors: row54
64. The run file, and not the agent's memory, decides whether `drafted` can be reported. Under row 61, a compaction that dropped step 1's answer and then a failed lookup at step 5 left `drafted` reading as true. Step 7 would then write the completion marker over an open PR whose body was never synced.
    - Step 1's `passed` splits into `pr-found` and `no-pr`, which saves the answer. The run file needs no new field, because it already keeps the last event of each state. The refusal needs no new code, because `wrong-event` fits it.
    - Only an event that shows a PR binds the run. A saved `no-pr` bars nothing, so it cannot go stale in the way row 30 describes.
    - `edited` and `in-sync` bind the run too. Step 5 can be the first to find the PR, after a failed lookup at step 1 or when someone else opened it. A CI fix then runs step 5 again, and a failed lookup there would open the same hole.
    - `pr-closed` at step 5 takes the place of `pr-found` at `open-pr`. Dropping that event with no replacement was set aside. A run whose PR is known to be closed or merged goes on today, and would then stop at step 5. That is new handling of a closed PR, which row 48 cut.
    - `pr-closed` rests on an answer that the agent holds, never on a missing one. A compaction can only make it unreportable.
    - `start` keeps a run that is at `preconditions`, because step 6's conflict returns to step 1, which runs `start` again.
    - A new run begins without this knowledge, and its own lookups supply it. When every one of them fails, nothing tells the run that a PR is open, as today.

    [verified: the transition table; `claude-skills/skills/ready-for-review/SKILL.md:51`, `:117`, `:126`, `:135`, `:148-150`, `:199`; `claude-skills/skills/pr-description/SKILL.md:18-24`] anchors: row31, row48, row53, row61 — superseded by row67: the whole row, since the run holds no PR state
65. Row 62's reading of row 53's quote also covers a run whose agent no longer remembers the PR. Today step 7 rests on that memory, so such a run gets its marker after a failed lookup at step 5. Here it stops at step 5 instead, and it is the only run that loses a marker it gets today. If the reading is wrong, that run should go on, with the unsynced body that row 62 names. [unverified] anchors: row62, row64 — superseded by row67: the whole row, since that run goes on as it does today
66. The rule on what counts as complete for the completion marker stays in the skill's text. [engineer-verified: "I think keep it in skill text, but get the architect's adversarial take and alternative idea"] anchors: root
67. The script tracks step order and no PR state, and step 7 of the skill keeps a closed list of complete outcomes, a draft body counting only with no PR open. One gap that exists today stays: when a compaction drops the fact that a PR is open and step 5's lookup also fails, the completion marker can cover a PR body that was never updated. [engineer-verified: "Take it, accept that gap (Recommended)"] anchors: root — superseded by row83: that the gap stays
68. The events below are this plan's own way to carry out row 67, whose quote does not name them.
    - `withheld` replaces `nothing-to-gate` and covers every step 7 bar after which the run goes on. Without it, a draft beside an open PR would leave no event true at `record`, and that stall is the halt row 53 cut.
    - `skipped` exists for the same reason. Step 1 can find a PR that step 5's lookup misses, and step 8 then skips.
    - `done` prints the outcome of `record`, so the Completion summary cannot imply a marker that step 7 withheld.
    - A subagent that leaves the marker to its caller reports nothing. Its `withheld` would move the run past `record`, and step 7's `next` bullet would then stop the caller's write.
    - `start` over a run at `preconditions` needs no rule of its own, because no later step reads anything that such a run holds.

    [verified: the transition table; `claude-skills/skills/ready-for-review/SKILL.md:132-139`, `:148-150`] anchors: row53, row55, row67 — superseded by row73: that the Completion summary cannot imply a marker that step 7 withheld
69. Step 7's list names events, not outcomes in prose. `conflict` and an unresolved `findings` then need no exception, because the list does not name them. The printed meanings of `written` and `drafted` point at the list and do not restate it. Today's check on the body file moves to the meaning of `drafted`, because it decides whether that event is true. [verified: `claude-skills/skills/ready-for-review/SKILL.md:135`] anchors: row20, row66, row67 — superseded by row71: that the check on the body file moves to the meaning of `drafted` — superseded by row84: that `conflict` and an unresolved `findings` need no exception because the list does not name them
70. The tests compare the `REASON` line whole for every reason code. The Overview tells the agent to act on that line, and a branch name from someone else's pull request is third-party text, so no code's sentence may gain one unseen. The exit-1 line drops the exception's message, because `config_dir()` puts the configured path in its own. No listed test reaches that line, and its case is deferred. [verified: `claude/.claude/scripts/_config_dir.py:37`; the Approach's Overview bullets] anchors: row58
71. Step 7's text keeps today's condition on the body file, and the printed meaning of `drafted` does not hold it. With no PR open, no step 5 event counts without a reported path to an existing, non-empty file.
    - `edited` and `in-sync` can be reported for a PR that is closed, or that closes later in the run. If only `drafted` carried the condition, step 7 would write a marker there that it withholds today, and that marker releases `gh pr create`.
    - A draft whose file is missing or empty is still reported as `drafted`. Step 7 then withholds the marker, and step 8's preflight command halts on the file, both as today.

    [verified: `claude-skills/skills/ready-for-review/SKILL.md:135`, `:150`; `claude/.claude/scripts/pr-create-preflight.py:213-230`; `claude/.claude/hooks/require-ready-for-review.sh:429-453`] anchors: row51, row66, row67
72. `record` prints step 5's event, because step 7's list puts a condition on that event alone. A compaction, or a subagent's report that leaves out a draft, therefore does not hide the draft from the session that writes the marker. The event is already in the run file, so this adds no field and no PR state. [verified: the transition table; `claude-skills/skills/ready-for-review/SKILL.md:135-136`; row 31 for the run file] anchors: row31, row67
73. `done` prints the `record` outcome to the agent only. The skill's Completion section names no marker and gains no text, so its summary can still say "ready for review" after a withheld marker, as today. A run that halts at step 8 never reaches `done` and prints no `record` outcome. [verified: `claude-skills/skills/ready-for-review/SKILL.md:165-174`; the transition table] anchors: row19, row68
74. The values the three test files share move to one new test module, which joins this plan's Critical files. The quote answers a question asking whether to keep the copies of the run directory name, script path, command form and script loader, or add a module the plan did not list. [engineer-verified: "Add a shared module"] anchors: root
75. Two more edits join this plan's Critical files: a test helper moves from `test_import_peer_worktrees.py` into a new shared test module, and `ready-for-review-fix-loop-convergence.md` gets a partial-supersession note. The quote answers a question asking whether to add both, only the doc note, or neither. [engineer-verified: "Add both (Recommended)"] anchors: root
76. `drafted` also covers a PR that the lookup found and whose `gh pr edit` failed or was denied. Its instruction to run `pr-description` again applies only when no edit was tried.
    - `edited` needs an applied edit, and `in-sync` needs a body that is already right. A run that holds only a draft after a failed edit would otherwise have no true event at `describe` and would stop there.
    - Running `pr-description` again after a denied edit would send the denied command again.
    - Step 7's rule does not change. With the PR open, that draft does not count, so the agent reports `withheld`.
    - No state, event or next state changes. Only the printed meaning does.

    [verified: `claude/.claude/scripts/ready-for-review-run.py:181-182`, `:245-256`, `:294-302`; `claude/.claude/scripts/tests/test_ready_for_review_run.py:67-76`, `:411-422`] anchors: row67, row68 — superseded by row80: that `drafted` covers a failed or denied edit — superseded by row81: that no event or next state changes — superseded by row83: the changes that rows 80 and 81 make here, since `drafted` covers that edit again, and that step 7's rule does not change
77. `pr-description` writes a draft when its edit of a found PR fails or is denied. If this is wrong, the case row 76 adds never arises, and such a run stops at step 5 with no event to report. [unverified] anchors: row76 — superseded by row81: the whole row, since `edit-failed` rests on the edit and not on a draft — superseded by row84: row 81's reason here, since `pr-description` writes its body file before it runs the edit
78. A failed or denied edit can leave the gap that row 67 describes. That needs a compaction between steps 5 and 7 that drops the PR, and a step 6 that does not find it again. Row 67's quote names only a failed lookup, so leaving this case open too is this plan's own reading. The skill's step 7 rule has the same gap today, and the script neither opens nor closes it. If the reading is wrong, step 7 needs a rule that shows whether a PR is open without relying on the agent's memory. [unverified] anchors: row67, row76 — superseded by row80: the whole row, since such an edit is no longer reported as `drafted` — superseded by row83: row 80's reason here, since such an edit is reported as `drafted` again and step 7's check closes this route
79. Every git call the script makes turns `core.fsmonitor` off. The allow entries run the script with no prompt, and a repository's own config can name a program there that `git status` would run. `import-peer-worktrees.sh` already turns it off, so the tests of both scripts need the same marker hook. [verified: `claude/.claude/scripts/ready-for-review-run.py:382-387`; `claude/.claude/scripts/import-peer-worktrees.sh:43`; `claude/.claude/scripts/tests/test_ready_for_review_run.py:553-566`] anchors: row12, row28
80. A failed or denied edit of an open PR's body gets its own step 5 outcome, `edit-failed`, which never counts as complete. The quote answers a question asking whether to close the completion-marker hole that a `drafted` report leaves after such an edit, or to accept the gap. The question did not name the event, which is this plan's mechanism. [engineer-verified: "Close it (Recommended)"] anchors: root — superseded by row83: that such an edit gets its own outcome, `edit-failed`
81. The details below are this plan's own way to carry out row 80, whose quote does not name them.
    - `edit-failed` is true when this pass of step 5 tried `gh pr edit` on the found PR, that edit failed or was denied, and neither `edited` nor `in-sync` has become true since. `drafted` is true only when the pass tried no `gh pr edit`. The two therefore never hold together, even when a later lookup fails and `pr-description` drafts.
    - It leads to `hygiene`, as every step 5 event does. Step 7 does not count step 5 among the halt-on-fail steps, so stopping the run there would be a new halt.
    - After it, `record` leads to `finish`, because only `drafted` leads to `open-pr`. The PR exists, so step 8 has nothing to open.
    - Step 7's closed list leaves it out, so it bars the marker with no change to the skill's text. The run file holds the event and `record` prints it, so the bar needs no memory of the PR. The gap that row 67 accepts then needs a failed lookup.
    - Its meaning carries the instruction to tell the engineer, because the skill may not grow. The Completion section's line on the PR description has no words for an edit that did not land.
    - Running `pr-description` again after every failed edit was set aside. It helps only when the failure was a passing one, and it sends a denied command again.
    - A sentence on failed edits in step 7 was set aside. After a compaction it would rest on the agent's memory, and the skill has no room for it.

    [verified: design choice; `claude/.claude/scripts/ready-for-review-run.py:181-182`, `:242-258`, `:276-290`, `:318-322`; `claude-skills/skills/ready-for-review/SKILL.md:123`, `:139-140`, `:155`, `:176`] anchors: row67, row69, row72, row80 — superseded by row83: the whole row, since the event is not added
82. Every git call the script makes also passes `--no-optional-locks`, so no call writes the index. A plain `git status` rewrites the index when a file's saved timestamps are out of date, and git runs a `post-index-change` hook on each index write. The allow entries would run that hook with no prompt, as they would row 79's program. [verified: `claude/.claude/scripts/ready-for-review-run.py:382-387`; `claude/.claude/scripts/tests/test_ready_for_review_run.py:568-579`, whose control shows the rewrite; `git help githooks`, on `post-index-change`] anchors: row12, row28, row79
83. Step 7 counts a `drafted` description only when `gh`, asked at step 7, answers that no PR is open, and this replaces the `edit-failed` event. The quote answers a question that named three routes to a completion marker over a stale PR body: a failed edit followed by a compaction, a failed lookup followed by a compaction, and lookups failing twice. It offered that step 7 check or accepting all three routes. [engineer-verified: "Add the step 7 check (Recommended)"] anchors: root
84. The details below are this plan's own way to carry out row 83, whose quote does not name them.
    - The check is `gh pr view --json state`, the lookup that steps 1 and 5 and the push gate use. Step 7 and the gate therefore agree on which PR is the branch's.
    - `gh` exits nonzero both for a branch with no PR and for a failure, so the skill's text names the message `no pull requests found`. Without that name, an agent could read the ordinary answer on a new branch as a failure and withhold a marker the run has earned.
    - `drafted` keeps the meaning that is already staged. It covers a failed or denied edit, because `pr-description` writes its body file before it runs `gh pr edit`.
    - Only the printed meanings of `withheld`, `created` and `skipped` change. `withheld` tells the agent what to say to the engineer. The other two sort a PR that only step 7's check found under `skipped`.
    - The engineer is told to run `/ready-for-review` again, and not to apply the draft by hand. A draft written as for a new PR can drop action items that the open PR's body holds, which only the open-PR mode of `pr-description` preserves.
    - No halt is added at step 1 or step 5 (row 53). On a branch with no known PR, a check with no answer means no marker. The PR gate then denies `gh pr create`, and the run halts at step 8. That run gets its marker today, so this halt is new, and it follows from row 83.
    - An outcome is barred because its step's own text does not define it as complete, and not because the closed list leaves it out. `conflict` sends the run back to step 1, and `findings` needs `resolved` or a fix commit before the run goes on, so neither is still open at `record`.

    [verified: `claude-skills/skills/ready-for-review/SKILL.md:57`, `:123`, `:130`, `:139-144`, `:155`; `claude-skills/skills/pr-description/SKILL.md:18-25`, `:208-212`, `:235`; `claude/.claude/hooks/require-ready-for-review.sh:429-453`, `:460`; `claude/.claude/scripts/ready-for-review-run.py:249-256`, `:276-304`; the installed `gh` binary, which holds the text `no pull requests found for branch`] anchors: row53, row66, row68, row72, row76, row83 — superseded by row89: that only the meanings of `withheld`, `created` and `skipped` change, and the reason not to apply the draft by hand, which does not hold after a failed or denied edit
85. When a branch has both an open PR and a closed or merged one, `gh pr view` returns the open one. If this is wrong, step 7's check can read the closed PR's state and count a draft while a PR is open. Steps 1 and 5 rest on the same lookup today. [unverified] anchors: row84
86. Step 7's `gh pr view --json state` is not pre-approved, and no hook denies it.
    - `settings.json` has no `gh` allow entry, and this PR adds none. The skill already runs `gh pr view` at steps 1, 5 and 6 on the same terms.
    - The ready-for-review gate acts only on a push, `gh pr ready` and `gh pr create`. The marker-shape hook exits on a command that does not name `marker.sh`. The other hooks that match `gh` commands match only writes, merges, comment or review calls, and `gh api`.
    - So the active marker is neither needed nor touched. This rests on reading the hooks, not on running the command under them.

    [verified: `claude/.claude/settings.json:3-60`; `claude/.claude/hooks/require-ready-for-review.sh:361-379`; `claude/.claude/hooks/enforce-marker-script-shape.sh:926-930`; `claude/.claude/hooks/require-respond-pr.sh:235-259`; `claude/.claude/hooks/deny-private-project-refs.sh:342-346`; `claude/.claude/hooks/block-gh-pr-merge.sh:67-74`] anchors: row84
87. Whether Claude Code asks for approval on that call depends on the session's permission mode, which no one has checked for this command. If it asks, a run that drafts costs one more approval, and a declined one withholds the marker. [unverified] anchors: row86
88. On a branch with no known PR, a step 7 `gh` check that gets no answer twice stops the run with no completion marker and no PR, and that halt is accepted. The quote answers a question that named the halt and offered keeping it or counting such a check as complete. [engineer-verified: "Keep the halt (Recommended)"] anchors: root
89. The details below are this plan's own and complete row 84. No engineer quote names them.
    - The PR gate's denial of `gh pr create` tells an agent in a live run to write the marker only after steps 1 to 6 ran to completion. After a check with no answer they did, so the denial reads as leave to write it. The meaning of `created` says that this denial is a stop. Step 8's text already halts on it.
    - The meaning of `written` names step 7's `gh` check, so `record` shows after a compaction that the check comes before the write. It does not say which answers count, because step 7's list holds that rule (row 69).
    - The engineer is told to run `/ready-for-review` again in every case, because `drafted` does not record which mode wrote the file. After a failed lookup, `pr-description` writes the draft as for a new PR, and applying it can drop action items from the open PR's body. After a failed or denied edit, the file was written from the open PR's body and carries no such risk. While an edit keeps failing, every re-run withholds the marker, as step 7's rule does today.
    - The two messages in `withheld` state only what the check showed. No edit was tried after a failed lookup, and `gh` was not down when a call was denied or the repository is not on GitHub.

    [verified: `claude/.claude/hooks/require-ready-for-review.sh:394-396`, `:429-434`, `:460-461`; `claude-skills/skills/ready-for-review/SKILL.md:155`; `claude-skills/skills/pr-description/SKILL.md:18-24`, `:226-247`; `claude/.claude/scripts/ready-for-review-run.py:249-256`, `:276-304`] anchors: row10, row69, row84, row88
90. In a repository with no GitHub remote, `gh pr view` fails with an error other than `no pull requests found`. Its wording is not confirmed, and no text in this plan relies on it. If this is wrong, step 7 counts the draft there and writes a marker that releases nothing. [unverified] anchors: row84
91. `claude/.claude/scripts/tests/conftest.py` joins this plan's Critical files, for a shared constant naming the test submodule. The quote answers a question asking whether this PR may edit that file, which the plan had listed only for reuse. [engineer-verified: "Yes, edit conftest.py (Recommended)"] anchors: root
92. `code-file-size-exceptions.toml` joins this plan's Critical files, for the size limits of `conftest.py` and `test_ready_for_review_skill.py`. The quote answers a question asking whether to drop row 91's constant or raise the limit for `conftest.py`. The lower limit for the skill test is the value the size check prints. [engineer-verified: "Raise the limit"] anchors: root
93. `claude/.claude/scripts/tests/test_plan_push_preflight.py` joins this plan's Critical files, to replace its copy of the process-environment helper with `mock.patch.dict` and lower its size limit in `code-file-size-exceptions.toml`. The quote answers a question asking whether to do that instead of adding a shared helper. [engineer-verified: "Use patch.dict (Recommended)"] anchors: root

## Critical files

Added after approval, by rows 91 to 93: `claude/.claude/scripts/tests/conftest.py`, `code-file-size-exceptions.toml` and `claude/.claude/scripts/tests/test_plan_push_preflight.py`.

Follow, do not reinvent: the `REASON: <code>: <sentence>` line and the exit statuses 0, 1, 2 and 3 of `pr-create-preflight.py`, and `config_dir()` from `_config_dir.py`. In the tests, reuse `_clean_env` and `_INHERITED_GIT_VARIABLES` from the scripts tests' `conftest.py`, and follow `claude/.claude/hooks/tests/test_marker_worktree_keying.py` for the run key.

**Dispatch 1 (`code-writer`): the machine.**

- `claude/.claude/scripts/ready-for-review-run.py`: new. It must meet these requirements:
  - The file is executable.
  - The module docstring owns the output keys, reason codes, exit statuses and run-file fields.
  - The commands, output keys, states, events and the refusal's exit status are module-level names, because the skill's test takes them from the loaded script (row 59).
  - The table is data in the code, with each event's printed meaning beside it.
  - Each of the 22 state and event pairs has its own meaning.
  - No branch name, path or git error text reaches the output by any route. These rules are part of that:
    - Every `REASON` sentence is fixed text, one per code, because the Overview tells the agent to act on that line.
    - The exit-1 line adds only the exception's type name.
    - Git's stderr is captured and never relayed.
  - Every git call does both of these things, because the allow entries run the script with no prompt:
    - It turns `core.fsmonitor` off, so git runs no program that the repository's config names there (row 79).
    - It passes `--no-optional-locks`, so git neither writes the index nor runs a `post-index-change` hook (row 82).
- The facts those meanings must carry, in the same file:
  - `preconditions`:
    - `passed` means that every step 1 bullet holds. It is true whatever the PR lookup returned, a failed lookup included.
  - `verify`:
    - `passed` means that every selected command ran and passed on this commit.
    - `cache-hit` means that `marker.sh check verification` printed `match`.
    - `no-executable-code` means that step 2's scope exception covers the whole diff.
    - `no-commands` means that the repository defines no test, lint or typecheck command.
  - `review`:
    - `clean` means step 3's own definition of a clean pass.
    - `cache-hit` means that the `cumulative-review` line of `marker.sh status` read `live`.
  - `fidelity`:
    - `no-skills` means that `skill-fidelity-report.sh` succeeded and listed no skill. A failed report or a denied spawn is never `no-skills`.
    - `clean` means that a step-4 reviewer ran, returned, and raised nothing that step 4 halts on. A denied or failed spawn is never `clean`.
    - `findings` means that a step-4 reviewer ran and returned findings, and is reported before any fix is committed. A denied spawn is never `findings`, whatever its consult returns.
  - `fidelity-fix`:
    - `resolved` means that every finding has an answer step 4 accepts, and that none of them needs a commit.
  - `describe`:
    - `edited` means that `pr-description` found the branch's PR and applied its edit.
    - `in-sync` means that `pr-description` found the branch's PR and reported that nothing needed to change.
    - `drafted` means that `pr-description` wrote a draft. It is true whether the lookup found no PR, the lookup failed, the repository is not on GitHub, or `gh pr edit` on the found PR failed or was denied (row 76).
    - The `drafted` meaning also tells the agent, when a PR is open and no `gh pr edit` was tried, to run `pr-description` again first and to report `drafted` only if that drafts again.
    - It says that step 7's list decides whether the draft counts. It restates neither of that list's conditions on step 5 (rows 69 and 71).
  - `hygiene`:
    - `passed` covers every step 6 bullet, pushed commits included. With a PR open, the CI watch has been launched, and the event does not wait for its result. A branch with no PR and no remote tracking also passes, because step 8 halts on it.
    - `conflict` means that the divergence recipe printed `Trial merge: CONFLICT`. A failed recipe is never `conflict`.
  - `record`:
    - `written` means that step 7's list was read, that its `gh` check ran when step 5's event is `drafted`, that nothing on the list applies, and that `marker.sh write ready-for-review` exited 0. It does not say which answers count (row 89).
    - `withheld` means that something on step 7's list barred the marker, and that the run goes on without one. A run that stops there for the engineer reports nothing, and so does a subagent that leaves the marker to its caller.
    - The `withheld` meaning also tells the agent what to tell the engineer when step 7's `gh` check is what barred the marker, and to say it again in the Completion summary (row 84):
      - When the check showed an open PR: a PR is open, and step 5 did not update its body. Running `/ready-for-review` again retries the update. The agent adds what stopped an edit only when step 5 tried one.
      - When the check got no answer, because it failed twice or was denied: no marker was written for that reason, with the error or the denial quoted. Running `/ready-for-review` again helps only once that cause is gone.
  - `open-pr`:
    - `created` means that `gh` now shows an open PR for the branch, whichever attempt opened it, and that neither step 1 nor step 7's check had found one. When step 5's path is no longer in context, the agent first runs `pr-description` again for a new file.
    - The `created` meaning also says that when the ready-for-review gate denies `gh pr create`, the agent stops and reports it. That denial is never a reason to write the completion marker, whatever its text says (row 89).
    - `skipped` means that step 8's own skip applied, or that step 7's check showed an open PR, so this step opened no PR. A halt at step 8 is never `skipped`.
  - `publish`:
    - `published` covers the body re-fetch and the ledger block. The CI watch has been launched, and the event does not wait for its result.
  - `finish`:
    - `closed` means that `marker.sh deactivate ready-for-review` exited 0.
- The dirty-tree `REASON` sentence, in the same file, must say three things:
  - Commit only this run's own changes, through the code-review gate.
  - Leave every other change in place and report it to the engineer.
  - Never discard or stash.
- The `new-commit` `REASON` sentence must say that the run is back at step 2, and that step 2 must run on this commit before it is reported.
- `claude/.claude/tests/ready_for_review_run_helpers.py`: new (row 74). It is a plain module beside `helpers.py`, which is at its size ceiling (row 59).
  - It defines once the run directory name, the script's file name and path, the command form, and the loader that imports the script by path.
  - It spells the names out and does not read them from the script, so renaming the script or its run directory fails a test.
  - `test_ready_for_review_run.py`, `test_cursor_adapter_install_sandbox_dirs.py` and `test_ready_for_review_skill.py` import what they need of these and keep no copy.
- `claude/.claude/scripts/tests/_fsmonitor_hook_helpers.py`: new (row 75). It holds the setup of an fsmonitor hook that leaves a marker file whenever git runs it. `test_ready_for_review_run.py` and `test_import_peer_worktrees.py` import it and keep no copy. It sits beside that directory's other `_*_helpers.py` modules, because `ready_for_review_run_helpers.py` holds only what is specific to the new script.
- `claude/.claude/scripts/tests/test_import_peer_worktrees.py`: drops its own copy of that setup and imports the shared one. No case in it changes.
- `claude/.claude/scripts/tests/test_ready_for_review_run.py`: new. It holds every Verification case except these:
  - The Cursor sandbox-list case is in `test_cursor_adapter_install_sandbox_dirs.py`.
  - The full-clause pins on skill text, the place of step 1's `start` command and the place of the Overview's list are in `test_ready_for_review_skill.py`.
  - The check that the allow entries' prefix is the path `SKILL.md` gives needs dispatch 2's text, so dispatch 2 adds it.
- That new test file's size limits:
  - It must stay at or under 1,000 lines. Dispatch 1 ends at or under 960, because dispatch 2 adds one case. Dispatch 1's `wc` command checks that bound, because `test_code_file_size.py` counts only files git tracks and cannot see an unstaged new one.
  - If the cases do not fit, drop none of them and stop for the engineer's answer. A second test file is not on this list. Its seam would be between the in-process cases, which call the transition function, and the cases that run the command.
- `claude/.claude/settings.json`: 24 exact allow entries in the one literal form, for `start`, `next` and the 22 `report` commands
- `claude/.claude/scripts/cursor-adapter/cursor_adapter/core.py`: the run directory in `SANDBOX_WRITABLE_DIRECTORIES`. The comment above that list names the writers, so it gains the script's name. It calls all of them identity consumers today, and must say that this script reads no session identity.
- `claude/.claude/scripts/tests/test_cursor_adapter_install_sandbox_dirs.py`:
  - the run directory in the file's table of driven directories, which its completeness test requires
  - a case that runs `start` in the restricted config directory, and its control
  - in that control, the two checks the file's existing control makes: a nonzero exit, and the removed directory still absent. It names no reason code, so only `test_ready_for_review_run.py` spells `unwritable-run`.
  - the module docstring, the section comment and the class docstring that say every listed directory is written by an identity consumer, which must no longer claim that of the run directory

```bash
scripts/venv-run.sh pytest claude/.claude/scripts/tests/test_ready_for_review_run.py claude/.claude/scripts/tests/test_import_peer_worktrees.py claude/.claude/scripts/tests/test_cursor_adapter_install_sandbox_dirs.py claude/.claude/scripts/tests/test_cursor_adapter_install_sandbox_grant.py claude/.claude/hooks/tests/test_hook_alignment.py claude/.claude/tests/test_code_file_size.py -n 2
wc -l claude/.claude/scripts/tests/test_ready_for_review_run.py
```

**Dispatch 2 (`code-writer`), after dispatch 1: the skill and the docs.** Its verification is the command block under Verification.

- `claude-skills/skills/ready-for-review/SKILL.md`: the losses and gains listed under Approach
- `claude-skills/skills/tests/test_ready_for_review_skill.py`. This file is the home for every full-clause pin on skill text, the text about the script included. Each such pin goes through this tree's `_assert_pinned_clause_right_bounded`, which fails when text is appended after the clause. The changes are:
  - Load the script once, at module level, with the shared module's loader (row 74). A fixture cannot feed this file's module-level pins and `parametrize` lists.
  - Build the new pins with the script's own names for its commands, output keys, states, events and refusal exit status, and with the shared module's command form, so this file spells none of them (rows 59 and 74).
  - Shorten the pin on step 1's in-sync bullet.
  - Remove the pin on step 3's loop-back sentence, and stop parametrizing its test, because only one pin is left there.
  - Replace the Overview's fix-loop pin with one pin over the whole new bullet list, using the helper's `closes_bullet_run`.
  - Keep the order check in `test_overview_names_halt_steps_and_deferral_routing`, which reads the fix-loop pin. It must assert that the new list comes before the paragraph on halts.
  - Replace the two step 7 pins on complete outcomes and on the missing body file with one pin over the whole bullet, its closed list, its `gh` check and its body-file sentence included.
  - Add one step 7 pin on the new `next` bullet, and one on the bullet on having nothing to gate, which this file's step 7 pins leave out today. Both go in the existing parametrized list.
  - Add one pin on step 1's `start` bullet, with its `REPLACED` relay, to the existing table of step 1 and step 8 clauses.
  - Add one case for that bullet's place, between the anchor check and the bullet that the ticket pin holds.
  - Leave these pins alone, because their text does not change: the Overview's denied-spawn and re-plan sentences, step 0's exit-3 routing, step 6's divergence bullet and its no-sync check, step 7's unresolved-findings bullet, and step 8's paragraph.
  - The file must stay at or under 1,000 lines. If the changes do not fit, drop none of them and stop for the engineer's answer. A second test file is not on this list. Its seam would be the pins on the text about the script, together with the script load. The section headings that both files would then need would move to `_skill_md_helpers.py`.
  - The committed file is at 992 lines, and the staged one at 986. Dispatch 3 rewords three pins there and adds no case.
- `claude/.claude/scripts/tests/test_ready_for_review_run.py`: add one case, that the command prefix in the skill text is the one the allow entries use. It belongs to this dispatch, because the skill text it reads does not exist before. This file pins no full clause.
- `docs/scripts.md`: an entry for the script
- `docs/cursor-adapter.md`, § "Limitations", in the "Marker-gated gates" list: one item, nested under the entry that says an agent's `marker.sh` write fails while the sandbox grant is dormant. The script's run file waits on the same grant, so that entry is true of it. The change that ships the grant has to edit that entry, so it meets the item there. No count in the document changes. The item must say these things, and call that change "the change that writes the sandbox grant", as the document already does, because it never names Phase 5a:
  - The script's run file needs the same grant, and no one has run `ready-for-review-run.py` inside Cursor.
  - That change must run it there, under Auto-Review with the sandbox and after a fresh `install`, in a clean scratch repository.
  - The commands are `start`, `report preconditions passed` and `next`. No call should prompt, and the last should print `STATE: verify`.
- `docs/design-decisions/ready-for-review-state-machine.md`: new. It records:
  - the alternatives and the fix-loop table
  - why the machine advises for now
  - why the script holds no PR state and step 7 keeps the rule on complete outcomes, its body-file condition included
  - that step 7 asks `gh` whether a PR is open before it counts a draft, and that a lookup which fails twice withholds the marker (row 83)
  - the three routes to a marker over a PR body nobody updated that this closes, each with its real conditions:
    - an edit that failed or was denied, and then a compaction that drops the PR
    - a failed lookup at step 5, and a compaction that drops the PR
    - failed lookups at both step 1 and step 5, with no compaction
  - the three things that bring the check back after a compaction, as Approach lists them
  - that after a check with no answer, a branch with no PR cannot open one from that run. The PR gate's denial names none of step 7's bars, so the printed meaning of `created` says that it is a stop
  - what stays open after the check, in the three points that Approach lists
  - why a failed or denied edit has no event of its own, and why the check uses `gh pr view` and not `gh pr list --head`
  - that no one has yet run it inside Cursor, with a pointer to the item in `docs/cursor-adapter.md`
- `docs/design-decisions/ready-for-review-base-drift.md`: a partial supersession note. It covers the one claim there that the skill edit makes false, and says where the fact now lives. "Why a conflict returns to step 1" says that step 1 is the home of the post-resync marker rule. The script now compares HEAD with the run's commit, and step 7's `next` bullet relies on that. The two mentions of step 7's closed list, under "Why a failed check at step 6 halts and is re-run in place" and "Rejected alternatives", stay true and get no note.
- `docs/design-decisions/ready-for-review-fix-loop-convergence.md`: a partial supersession note (row 75). It covers the one clause there that now has a condition, that the fix for a step 4 finding starts no second step 4 pass. The note must say that this holds only when `findings` was reported to the script before the fix commit.
- `CHANGELOG.md`: one entry, which covers each change that a user of the skill can observe:
  - The agent reports every step to the new script, which refuses a report made out of order and names the current step after a compaction. No hook or gate reads it.
  - Any new commit after step 1 sends the run back to step 2.
  - Step 1 halts when the script refuses `start`, and where the script is not linked yet, until `./install.sh` runs. A script error at any step also stops the run.
  - Step 7 writes the completion marker only when the script says the run is at that step. A run that another session on the same checkout and branch has reset gets no marker. Neither does one that step 6 refused over an uncommitted or untracked file.
  - A re-run after a run that stopped early tells the engineer which step the earlier run had reached.
  - When step 5 ends with a drafted PR description, step 7 asks `gh` whether a PR is open before it writes the completion marker. If one is open, or `gh` gives no answer twice, the run gets no marker, and the agent tells the engineer why and what to run. After a check with no answer, a branch with no PR cannot open one from that run, because the PR gate denies `gh pr create` without the marker.
  - Cursor's documented run mode asks for the extra approvals that Approach counts.

**Dispatch 3 (`code-writer`), after dispatches 1 and 2: step 7's check.** Dispatches 1 and 2 are staged, and nothing in them holds `edit-failed`. This dispatch makes only the edits below. No state, event, next state, allow entry or reason code changes, so `settings.json` stays as staged. Its verification is the command block under Verification.

- `claude/.claude/scripts/ready-for-review-run.py`: the printed meanings of `written`, `withheld`, `created` and `skipped`, with the facts listed above. The meaning of `drafted` stays as staged.
- `claude/.claude/scripts/tests/test_ready_for_review_run.py`: the same four meanings, spelled out in its expected table. Its case for a step 8 halt without remote tracking also covers the halt after a check with no answer, because both report `withheld` after `drafted`. It needs no new case.
- `claude-skills/skills/ready-for-review/SKILL.md`: the two step 7 bullets and all five bullets of the Overview's list, as the blocks under Approach give them
- `claude-skills/skills/tests/test_ready_for_review_skill.py`: the pins on those two step 7 bullets and on the Overview's list
- `docs/design-decisions/ready-for-review-state-machine.md`:
  - The paragraph that says one gap is accepted is replaced by the facts listed above for that file.
  - The last row of its fix-loop table also covers the halt after a check with no answer.
  - The list of alternatives gains the four that Approach adds with step 7's check: the event, `gh pr list --head`, the error in a repository with no GitHub remote, and the check inside the script or `marker.sh`.
- `CHANGELOG.md`: the point on step 7's check, and 13 in place of 12 in the count of Cursor approvals

Projected diff: about 1,820 changed lines, more than half of them tests. The commit-time size prompt will ask about it.

## Verification

```bash
scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py
scripts/venv-run.sh ruff check claude/.claude/ claude-skills/ plugins/ evals/
wc -l claude/.claude/scripts/tests/test_ready_for_review_run.py claude-skills/skills/tests/test_ready_for_review_skill.py
```

Each `wc` count must be at most 1,000. `select-tests.py` prints the changed paths that it leaves to CI, and CI's `tests` check covers those (row 63).

Tests must show:

- **Every refusal,** one case per reason code:
  - It exits 3 with its own reason code, spelled out in the test.
  - Both output streams are compared whole. They hold that code's one `REASON` line and nothing else.
  - It leaves the run file byte for byte unchanged, except under `new-commit`.
  - A control that changes only the refused condition is accepted.
- **A wrong argument list** exits 2.
- **The table is total:**
  - Every state and event pair either gives the next state in the table above or is refused with `wrong-event`.
  - Every accepted pair except `preconditions passed` and `hygiene passed` is also accepted when the tree is reported dirty.
  - In each state, the printed `EVENT` lines name exactly the events that the run accepts.
  - The expected table is written out in the test, not read from the script. It carries each state's step number, its events and each event's full meaning.
  - The printed `STEP` equals the heading that `SKILL.md` gives that step number. For `done` it equals the heading after step 9's.
  - These cases call the transition function in-process.
- **The claimed state counts.** For `passed`, `cache-hit` and `clean`, a report that names another state is refused with `wrong-state`, although the run's own state accepts that event.
- **A new commit,** one case per state from `verify` to `done`:
  - The first `report` is refused with `new-commit`, and the saved run is at `verify` for the new commit.
  - The next two reports, `verify passed` and `review clean`, are accepted.
  - `next` makes the same move, and a second `next` writes nothing.
  - Step 4's event is removed in `describe` and every later state, and kept in every earlier one.
- **A HEAD move in `preconditions`,** reached by `start` and by `conflict`, leaves the run there, and `passed` is then accepted.
- **Step 4 is owed again** after `start` over a finished run and after `conflict`: the next pass of `review` leads to `fidelity`.
- **`written` and `withheld` follow step 5's event.** Each leads to `open-pr` after `drafted`, and to `finish` after `edited` and `in-sync`.
- **`record` prints step 5's event,** as `OUTCOME: describe <event>`, for each of the three events that step 5 accepts. After `drafted`, that line shows that the condition named in `written` applies, so step 7's `gh` check is owed.
- **`done` prints a withheld marker.** After `drafted`, step 6's `passed`, `withheld`, `skipped` and `closed`, the run is at `done`, never printed `publish`, and prints `OUTCOME: record withheld`.
- **Every row of the fix-loop table,** as a sequence of events ending at the stated state.
- **The clean-tree guard,** with real git, at `preconditions` and at `hygiene`:
  - `dirty-tree` for a modified file, a staged-only change, an untracked file, and an untracked file under `status.showUntrackedFiles=no`
  - accepted with only an ignored file
  - `git-failed` when `git status` fails and writes to stderr
  - at `preconditions` only, a `core.fsmonitor` program named in the repository's config does not run, while a control shows that a plain `git status` runs it
  - at `preconditions` only, `passed` leaves the index file byte for byte unchanged when a tracked file's timestamp is out of date, while a control shows that a plain `git status` rewrites it
- **Run-file and branch faults,** each compared on both streams as every refusal is, so no traceback, stored text or git text can pass:
  - no run
  - invalid JSON, a missing or wrong-typed field, an unknown state, version or event, and an event holding a newline
  - a commit string that is not hexadecimal
  - no commit in a state after `preconditions`
  - an unwritable directory
  - a write that fails before the replace, which leaves the old run readable
  - a detached HEAD
  - `start` in a directory outside any git repository
- **`start` over an existing run:**
  - It replaces an unreadable run file.
  - It prints `REPLACED` with the state for each state from `verify` to `finish`.
  - It prints no `REPLACED` line over a run at `done`, or over one at `preconditions`, whether `start` or `conflict` put it there.
- **The run key.** With a linked worktree and a second branch whose name holds `/`, commands in one leave the others' run files unchanged.
- **The printed text,** compared whole, so that text added to it, changed or dropped fails:
  - Each printed `EVENT` line equals the line the test spells out for that state and event. That line must carry every fact Critical files lists for it. So dropping the `gh` check from `written`, or the stop on a gate denial from `created`, fails.
  - An event the test spells no line for fails, so a new event cannot arrive undefined.
  - For every reason code, the `REASON` line equals the line the test spells out. That line carries the facts Critical files lists for `dirty-tree` and `new-commit`, and names `start` for `no-run` and `unreadable-run`.
- **One walk with real git,** in a scratch repository:
  1. `start` and step 1's `passed`, through `drafted`, step 6's `passed` and `written`, reach `open-pr`.
  2. `created`, `published` and `closed` reach `done`, which prints the five outcomes, `OUTCOME: record written` among them.
  3. After a new commit, `next` prints `verify`.
  4. The run reaches `done` again through `fidelity` and `edited`, and never prints `open-pr`.
  5. The config directory was empty before the walk. After every `start`, `report` and `next` in it, the run file is the only file there.
- **Cursor's sandbox list.** `start` writes one file in its listed directory and nothing elsewhere. The control removes that directory, and `start` then exits nonzero and writes nothing. This checks the list only, and is not evidence of a run inside Cursor.
- **Script, settings and skill agree:**
  - The script is executable, because the literal form runs it directly.
  - The allow entries equal the script's 24 commands. Their prefix is the path that the Overview's lead-in and step 1's bullet give, read from `SKILL.md`.
- **The skill text about the script.** Each clause that Critical files pins fails when text is appended after it. Its script words come from the loaded script, so a renamed event or output key fails until the skill text follows.
- **The Overview's list** comes before the paragraph on halts, which refers to "the fix loop above".
- **Step 1's `start` command** comes after the anchor check and before the ticket command.
- **Step 7 keeps its closed list, its `gh` check and its body-file condition.** The pin holds the whole bullet, so each of these fails: naming another event, dropping the check after `drafted`, dropping or changing the sentence on errors, and dropping or changing the body-file sentence. A second pin holds the `next` bullet whole, with its place after the check and directly before the write. No test can show that the agent runs the check.
- **Step 7 still bars the marker on a branch with no PR and no remote tracking.** The new pin holds that bullet.
- **Step 8 keeps its text.** Its existing pin, unchanged, holds both the skip when step 1 found a PR and the halt on a branch with no remote tracking.

Also check:

- Before the commit, measure `ready-for-review/SKILL.md` with `wc -m` under a UTF-8 locale. It must hold fewer than 29,821 characters.
  - `wc -m` counts bytes under the C locale.
  - Approach expects 29,817, a margin of only 4 characters.
  - If `main` changes the file before the merge, the bound is the count on the merged base.
- `/skill-review` passes on the skill change.

Attended check before merge, in Claude Code: this branch goes through its own gate by following this worktree's `SKILL.md`, read by path. Run this worktree's script by path too, because the installed path is the main checkout's copy. Each printed `STEP` should match the step being done. When step 5 reports `drafted`, step 7's `gh` check runs for real. Note whether the session asked for approval, and whether the answer on a branch with no PR reads `no pull requests found` (rows 84 and 87).

Write the completion marker on that walk only when both of these hold:

- No printed `STEP` was wrong at any step up to 7. A mismatch ends the walk there, with no marker written.
- Step 7 of the merged `SKILL.md`, the copy on `origin/main`, also allows the write, because the marker records only HEAD and not which text allowed it.

That walk does not cover the installed path or the allow entries, which first run after the merge. Until then only the agreement test covers them.

Attended check after Phase 5a ships the sandbox grant, driven by the engineer in Cursor under Auto-Review with the sandbox: re-run the adapter's `install`, then run `start`, `report preconditions passed` and `next` in a clean scratch repository. No call should prompt, and the last should print `STATE: verify`. This check does not hold up this PR. The new item in `docs/cursor-adapter.md` carries it to that work.

Reverting the PR restores the old skill text. Leftover run files are then inert.

## Out of scope

- **Enforcement, the named next PR.** `marker.sh write ready-for-review` would refuse unless the run is at `record`, and the push would move after the record. The active bypass and its `.run-started` record could then go, which also simplifies the Cursor adapter. That changes a gate, so it gets its own plan.
- **Driving the steps without the agent.** A mod or a Stop hook could call the script later. That plan should check row 5 first.
- **Porting `/code-review`.** It fans out many reviewers and gets its own plan.
- **Push and PR behavior, for a follow-up PR (row 48).** Each item below behaves as it does today until then. The round-2 findings files hold the detail: `agent-reviews/*-1798144449-gate-state-machine.md`, which git ignores.
  - A branch's first push: who makes it, where it goes, what it publishes, whose commits it carries, and a never-pushed branch that already has an upstream.
  - A closed or merged PR: whether the run halts and how it ends, `pr-description`'s lookup and report, and `/respond-pr`'s use of that skill after a merge.
  - A closed or merged PR in two places that take it as open: step 3's diff base in `pr-diff-against-base.sh`, and `code-review/SKILL.md` § "Review-findings persistence".
  - A failed `gh` lookup at step 1 or step 5 (row 53). Step 7's check stops such a failure from leading to a completion marker (row 83), but the run learns of an open PR only there.
- **The third copy of the fsmonitor hook setup,** inline at `claude/.claude/hooks/tests/test_bootstrap_project_plugins.py:814-817`. It stays there. This change edits nothing that test covers, and row 75's quote covers only the copy in `test_import_peer_worktrees.py`. Sharing the setup with that test would add its file to this plan, and the setup would have to serve two test trees.
- **A test case for the exit-1 line.** `/code-review` raised it and it is deferred. The requirement on what that line may print stays under Critical files (row 70).
- **Cursor's Phase 5a, which ships the sandbox grant.** Another session is working on it. `docs/cursor-adapter.md` can name Auto-Review with the sandbox as the run mode only once that grant ships, so that edit belongs there. This PR's only edit to that file is the re-check item (row 52).
- **Getting the skill under its 19,000-character cap.** Issues #1384 and #1686 track that work, and this PR removes only a small part of the excess.
- **Cleaning up old run files.** There is one small file per checkout and branch, and the other `*-markers` directories are not swept either.
- **The context-budget rule in step 1 and the Overview.** It stays in prose, because it depends on the session and not on the run.
