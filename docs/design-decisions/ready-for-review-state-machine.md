# `/ready-for-review`: a state machine for the run

*2026-12-24.*

`claude/.claude/scripts/ready-for-review-run.py` holds the current step of one `/ready-for-review` run and accepts only the events its `TABLE` lists for each state. Skill prose alone leaves the agent to work out its place by hand, from text that a compaction can cut away ([skill-character-cap-for-compaction-reinjection.md](skill-character-cap-for-compaction-reinjection.md)).

## Why it advises for now

No hook, gate or `marker.sh` command reads the run file. Enforcing the table, such as by having `marker.sh write ready-for-review` refuse unless the run is at `record`, changes what a gate lets through, so it needs its own change.

What advising leaves open:

- An agent can ignore the script, or report an event that is not true.
- Any session or subagent in the same checkout and branch can move or replace the run, because the script cannot tell callers apart. A report from one lands on the other's run when their states match.
- Step 7's `next` check holds the completion marker back from a run that another session has reset only while the replacing run is not itself at `record`.

## Why the script holds no PR state

The script tracks step order, so it accepts `drafted` whether or not a PR is open. A PR record in the run file could learn of a PR only from this run's reports, while the agent can also learn of one from step 6, an earlier run or the engineer. The record would be a second, narrower copy of the rule on what counts as complete, and would miss whatever the reports leave out.

That rule stays in `ready-for-review/SKILL.md` § "7. Record gate completion", as a closed list of events. Its body-file condition covers every step 5 event, not `drafted` alone, because `edited` and `in-sync` can be reported for a PR that is closed, or that closes later in the run. A condition tied to `drafted` would let a completion marker through with no body file, and that marker releases `gh pr create`.

## Step 7 asks `gh` before it counts a draft

A `drafted` event does not show that no PR is open. Step 7 therefore counts it only when `gh pr view --json state`, run at that step, shows no open PR. A lookup that gets no answer twice withholds the marker.

The completion marker releases a push and `gh pr ready`. The check closes three routes to a marker over a PR body that nobody updated:

- An edit of the body fails or is denied, and then a compaction drops the fact that a PR is open.
- The lookup at step 5 fails, and a compaction drops that fact.
- The lookups at both step 1 and step 5 fail. This route needs no compaction.

A Claude Code compaction cuts the skill before step 7's text ([skill-character-cap-for-compaction-reinjection.md](skill-character-cap-for-compaction-reinjection.md)). Three things bring the check back:

- `record` prints step 5's event from the run file.
- The printed meaning of `written` names the check.
- The Overview's re-read bullet, which survives the cut, sends the agent back to step 7's text.

After a check with no answer, a branch with no PR cannot open one from that run, because the PR gate denies `gh pr create` without the marker. The denial does not mention step 7's `gh` check. It tells an agent in a live run to write the marker only after steps 1–6 ran to completion, which in this run they did. The printed meaning of `created` therefore says that the denial is a stop.

What stays open after the check:

- Nothing enforces it. An agent can skip or misreport it, like every other rule in step 7.
- `edited` and `in-sync` count on the agent's report, with no `gh` check at step 7.
- The check does not see a PR that someone opens after `gh` has answered. The marker then covers a PR body that the run never checked.

## Fix loops

| Loop in the skill | Path |
|---|---|
| Step 2 failure, fix committed | stays at `verify` for the new commit |
| Step 3 finding, fix committed | `verify`, `review`, then `fidelity` if step 4 has not run |
| Step 4 finding, fix committed | `findings` is reported first, so the path is `verify`, `review`, `describe`, and step 4 does not re-run on its own output |
| Step 4 finding answered without a commit | `resolved`, then `describe` |
| Step 4 spawn denied, then a re-plan fix | nothing was reported, so step 4 is still owed and runs after `review` |
| Re-plan verdict that changes no code | no event; the run ends with the report to the engineer |
| Step 6 conflict | `preconditions`, then every step again, step 4 included. Step 1's `start` opens a new run there and prints no `REPLACED` line |
| CI fix, from step 6 on | `verify`, `review`, `fidelity`, `describe`, `hygiene` and `record`, with no second sync. With the PR found and any needed edit landed, `describe` takes `edited` or `in-sync`, so `record` leads to `finish` |
| Step 8 halt, on a branch with no remote tracking or after a step 7 check that got no answer | `withheld` leads to `open-pr`, and the halt reports no event, so the run stays there. The re-run, after the push or once `gh` answers, begins at step 0, and step 1's `start` replaces the halted run |

A step 4 fix committed before `findings` is reported has its late report refused, and step 4 runs once more. That costs one reviewer pass and skips nothing.

Any commit moves a run at `fidelity-fix` to `verify` and keeps `fidelity: findings`, so step 4 does not run again. A step-4 batch can mix a code fix with a finding answered without code. No report then covers the second finding, and only step 7's bar on an unresolved finding holds the completion marker back. This residual is accepted.

## Alternatives set aside

- **A read-only `next` that works the step out from git and the markers.** The records it needs do not exist for steps 4 and 5 and for parts of steps 6 and 8, so it would name later steps over unfinished ones.
- **Only a line telling the agent to re-read the skill after a compaction.** It recovers the text but not the place in the run.
- **A native state machine per harness.** See [ready-for-review-native-drivers.md](ready-for-review-native-drivers.md).
- **A state-machine library.** The table is small, and a dependency would have to be installed on every consumer's machine.
- **A record in the run file of whether the branch has a PR.** See "Why the script holds no PR state".
- **A `halted` state.** Nothing would read it. A run that ends early keeps its step until the next `start`.
- **Continuing an unfinished run at `start`.** An abandoned run could then skip steps for a session that never did them.
- **An event of its own, `edit-failed`, for a failed or denied edit of the PR's body.** It would bar the marker only in the pass that sent the edit, because a later pass that drafts overwrites it. It would also leave open both routes that start with a failed lookup.
- **`gh pr list --head <branch>` for step 7's check.** An empty list is easier to tell from a failure. But it matches on the branch name alone: `gh pr list --help` describes `--head` as `Filter by head branch ("<owner>:<branch>" syntax not supported)`. So it misses a PR whose head branch has another name, and it can show another fork's PR. Steps 1 and 5 and the push gate all look the PR up with `gh pr view`.
- **Counting `gh`'s error in a repository with no GitHub remote as "no PR open".** The marker would be of no use there, because it releases only PR commands and a push to a branch with an open PR, and such a repository has no PR. The run would still stop at step 8, and the error's wording is not confirmed.
- **The check inside the script, or inside `marker.sh write`.** In the script it would move the rule on complete outcomes out of the skill's text. In `marker.sh` it would change a gate.

## Cursor

The script has run inside Cursor with the sandbox off, as `ready-for-review-native-drivers.md` § "What was run" records. No one has yet run it under a sandboxed mode. `docs/cursor-adapter.md` § "Limitations" holds the item that carries that check to the change that writes the sandbox grant.
