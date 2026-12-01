# Each blocking stop leaves a review-ledger record of the rule that raised it

*2026-12-01.*

## Decision

Every blocking stop-and-ask that `/code-review` sends to the engineer leaves a ledger record of the rule that raised it.
Later changes to which findings reach the engineer can then rest on recorded stops instead of on recollection.
`code-review/SKILL.md` § "Review-narrative ledger" states the rule, `review-ledger.sh --help` states the flags, and [the ledger's own decision record](branch-scoped-review-ledger.md) states why the ledger exists.

The record takes two shapes:

- The ADDRESS, DEFER or SETTLED row that logs the engineer's answer about a finding passes `--stop <rule id>`.
- A `STOP` row records a stop no such row records.

A third field, `--architect-matched yes|no|neither`, records at three stops which side the engineer took.

No record reaches the PR body, and none adds a stop.

## Why the answer's own row carries the id

The answer's row already holds the finding, the decider and the engineer's quote.
One more field on it keeps the stop joined to the finding it decided.
A finding row that supersedes a `plan-architect` decision shows the stop that decided it, and the quality stand-in below reads that join.

A STOP row appears only where no new row records the answer:

- A stop about a file or the round, such as the out-of-scope-file stop and the round-cap consult's stops, even in a round its answer ends.
- A no-in-repo-file stop whose finding the engineer drops.
- The heavier-mechanism disagreement stop, because its finding is ADDRESS from disposition time and the answer picks only the follow-up.
- A fix answer at a stop asked after its finding's ADDRESS row landed.
- The disposition challenge's no-verdict stop when the engineer decides no row.

A landed row is never appended again to carry `--stop`.
`stop` is part of the dedup key, so the copy would land as a second ADDRESS row.

Alternatives set aside:

- *A `stop:<id>:` prefix on `--rationale`.* It needs no script change, but `render` publishes a DEFER or SETTLED rationale in the PR body, and nothing could validate a prefix.
- *A STOP row for every stop.* It counts stops directly, but finding rows would carry no `--stop`, and a finding row that supersedes a `plan-architect` decision would no longer show the stop that decided it.
- *`--stop` on the round's CONSULT row.* That row is appended before the noise count reads the ledger, and its rationale must be a verdict word.

## Why a STOP rationale holds no engineer words

A STOP rationale is the offered option's label, or `other` and the orchestrator's one-line paraphrase, followed by the file or finding the stop is about.
Only an engineer SETTLED row's `--engineer-quote` records the engineer's own words.
Nothing treats a STOP rationale as the engineer's.
No test pins that rule, so a later wording change to the skill can drop it.

## Rule-level ids

The ids sit at the level of the skill's rule ids, so two stops of one rule share an id.
The closed list is `_REVIEW_LEDGER_STOP_RULES` in `_review-ledger-lib.sh`: the five `DISPOSITION_RULE` block names in `code-review/SKILL.md`, plus `code-review-out-of-scope-file-edits`, `code-review-review-narrative-ledger` and `code-review-project-layer`.
The skill names the id as the first of these that applies:

1. `code-review-defer-invariant`, for a stop about a finding the enforcement-invariant rule covers.
2. `code-review-project-layer`, for a stop a loaded project layer raises.
3. `code-review-out-of-scope-file-edits` for the out-of-scope-file stop, and `code-review-review-narrative-ledger` for the no-in-repo-file stop.
4. Otherwise, the name of the `DISPOSITION_RULE` block whose text raises the stop.

Reasons for the shape:

- The invariant class goes first because the enforcement-invariant rule keeps those stops with the engineer on every route, so one id groups the stops a later change must not move.
- The id is taken when unsure, as the contradiction route and the disposition challenge already count a finding as covered or barred when unsure.
- A project layer's rules differ by project, so the base list names them with one id.
- A contradiction-route finding takes that route's id even at the disagreement stop it borrows from the heavier-mechanism rule, because a reader groups `architect_matched` by id, and the heavier-mechanism question must not share an id with the route's per-finding verdict.
- A free-text `--stop` was set aside because one typo splits a count, and an id per stop sentence is finer than the skill's own rule granularity.
- A list each project layer extends was set aside because the script would have to load layers.

A wiring test asserts the library list equals the skill's `DISPOSITION_RULE` block names plus the ids its list of stop rule ids names, and a prose control pins that list in order.
A renamed, added or removed block fails the test until the library follows.
The writer rejects an id the list no longer holds, and a reader groups by the stored string, so a retired id in an old row stays readable.

## The architect-match field

`--architect-matched` is accepted only with `--stop`.
It is `yes` when the engineer chose the architect's position, `no` when they chose the orchestrator's, and `neither` for any other answer, such as a third round-cap verdict or free text that adopts neither.
The architect's position is the one stated in the return the stop relays, never the orchestrator's reading of the finding.

Three stops set it, because each sets an architect return's position against the orchestrator's:

- The round-cap consult's stop over a verdict the orchestrator disagrees with.
- The heavier-mechanism disagreement stop.
- The contradiction route's disagreement stop.

Two stops do not.
The enforcement-invariant stop after a plan revision follows a return that states no keep.
The apply at an engineer-settled site sets the consult's argument against the engineer's earlier keep, and shares an id with the disagreement stop, so no reader could keep the two measures apart.
A challenge flip does not set it either, because its `escalated-architect` or `escalated-orchestrator` outcome already records the side.

The field is narrow on purpose:

- It records only a position the stop already put before the engineer.
- It holds disagreements no other row records. After an override at the round-cap consult, the CONSULT row holds the verdict the round acts on, and the heavier-mechanism stop's answer appends no finding row.
- A JSON boolean was set aside because the field has four states counting absent, and every other field reads empty when unset. Two values were set aside because `no` would count a third option as the orchestrator's position.

There is no general recommended-option field and no rule that every stop states a recommendation.
Most stops name no recommended option, so the orchestrator would have to supply one after the fact, and a recommendation rule would lengthen every question.

## What the records gate, and how they are read

The records gate nothing: no hook denies and no review step stops on what they hold.
Their reading rules bind a later change only through that change's own plan and review, and through the corroboration sentence `docs/scripts.md` carries, the one reading rule a test pins.

Counting:

- One stop is one distinct (`session_id`, `round`, `stop`) across finding rows and STOP rows, retired rows included, because a retired row's stop was still asked. A finding row also counts one engineer-decided finding.
- The count runs low when two stops of one id fall in one round, when a STOP append fails or the orchestrator drops a rejected flag, and when the orchestrator does not log a stop.
- The count runs high only when a row carries a `--stop` the skill withholds, such as a gate-denial recovery logged in a later round.

No share or rate from these rows, `architect_matched` agreement included, may drive removing a stop until logging coverage is checked against the stops the same sessions' transcripts show the engineer was asked.
A failed record is reported only in chat, so the rows alone cannot tell a stop that never happened from a record that failed.

A later change that removes a stop corroborates each record it relies on against the engineer's answer in the transcript, or a keep's record against the quoted engineer SETTLED row that logs that keep, never against STOP counts or `architect_matched` alone.
The transcript covers every STOP row and every `--stop` or `architect_matched` on a finding row.
A quoted SETTLED row covers only the keep it records.
Transcripts age out under Claude Code's `cleanupPeriodDays` setting, 30 days by default, and the branch-records archive keeps none, so records read after that window can rank stops but cannot justify removing one.

The reason is who can write the records.
The append gate bars roster agents from every append and every subagent from `--engineer-quote`.
That bar is best-effort, and the header comment of `claude/.claude/hooks/enforce-marker-script-shape.sh` lists its residuals.
A non-roster subagent or the main session can therefore write `--stop`, `--architect-matched` and a STOP row, and only an engineer SETTLED row carries words the gate keeps from subagents.
On an ADDRESS or DEFER row, `stop` is the orchestrator's claim that an engineer answered, which the library cannot check.
The invariant id is advisory on rows with no flag to cross-check it.
The stops a later change must keep come from the enforcement-invariant rule and from engineer SETTLED rows carrying `--enforcement-invariant`, never from the id partition alone.

A figure drawn from ledgers spans every repository on the account, so it meets `docs/private-project-redaction.md` § "Publishing a tooling measurement".

## Reaching the architect

`show --out` copies STOP rows and `architect_matched` as it copies every row and field, and no filter keeps them out of the history files.

- STOP rows and `architect_matched` are written after the engineer answers, so they reach only later `plan-architect` dispatches on the same branch, through `announce-branch-review-history.sh`'s history file and the contradiction route's own `show --out` copy.
- A round-cap consult can grep them in the history file.
- A `MODE=challenge` dispatch ignores the history line.
- A later change treats agreement recorded after a branch's first `architect_matched` row as possibly anchored on an earlier record, and reports it apart or drops it.

Keeping the records out was set aside.
A `show --out` filter, a filter in the history hook, or a `show` flag both callers pass each costs more than it saves: a hook filter would miss the contradiction route's copy, and a flag that route passes would sit in a `DISPOSITION_RULE` block.
The cost of documenting instead is a smaller unanchored measure: only a branch's first `architect_matched` row is sure to come from a dispatch that could read no earlier one.

Selection bias limits the field further:

- The field exists only at the three stops that set an architect return's position against the orchestrator's.
- The orchestrator scores it while being the other party, possibly from a `HALT:` entry's account of the return.
- A reader groups it by stop id, never pools it, and never reads it as general architect accuracy.
- No stop is removed on it without corroboration from the transcript.

## Quality stand-in

A later change that moves stops off the engineer reads quality from two row shapes:

- An ADDRESS row with `--ref` and `--relog` against a `plan-architect` decision, which is a reopen.
- A `--carry-forward` withdrawal, which is an engineer SETTLED row with `--ref` and `--relog` and no `--carry-forward`.

A stop-answer row that supersedes such a decision shows its `stop`.
No field tells an engineer's reopen from a later consult's ADDRESS of a repeat, so the query over-counts overturns, which errs toward reporting a quality drop.

## No tally ships

No tally across branches or analysis tool ships with this change.
A later change reads the records by query from `review-ledger.sh show`, within the 30-day window a ledger file idle that long is swept after, or from the branch-records archive, whose records can rank stops but cannot justify removing one.

## Accepted residuals

- Two stops of one id in one round count as one.
- A ledger file idle 30 days is swept, and survives only in the archive when `agent_branch_records` is on.
- No per-stop baseline exists from before this change.
- A ref-less retry that straddles the schema-7 upgrade lands a second row, as one across schema 5 already does. A retry that names a `--ref` is rejected as no longer live, which is a blocking stop for a row that landed.
- The orchestrator scores `architect_matched` while holding the other side of the stop.
- Stops other skills raise, and stops that relay a script, gate or tool failure, are not recorded.
