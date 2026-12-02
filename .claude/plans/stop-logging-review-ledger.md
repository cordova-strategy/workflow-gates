# Plan: log each blocking stop in the review ledger (PR 1b)

## Context

Goal: make every blocking stop-and-ask that `/code-review` sends to the engineer leave a ledger record of the rule that raised it and the engineer's answer, so later changes to the routing rest on recorded data.

Ask: "if I can have fewer questions to me with no drop in quality/decision making that's a net improvement." and "too many in-the-weeds questions are coming to me" (carried from a handoff). The engineer endorsed Fable's sequence for the redesign, whose PR 1 includes this logging: "Fable's ideas, how we refine this stuff later, I think it's all really solid, and I want to make sure it's captured. So yeah, let's proceed." (carried from a handoff).

Why now: PR 1a (#1664, merged) changed which findings reach the engineer and has no per-stop baseline from before it. PR 2 to PR 4 change stops further, so the log has to exist before them.

Not in this plan: a rerunnable analysis tool. The engineer doubted that such a tool is worth building (carried from a handoff), and recorded stop rows are meant to replace most of it.

## Approach

Every blocking stop-and-ask `/code-review` sends to the engineer leaves a ledger record of the rule that raised it. The row that already logs the engineer's answer about a finding gains a `--stop <rule id>` field. A stop no such row records appends a new `STOP` row instead: a stop about a file or the round, or one after which no new finding row records the answer. Ids come from a closed, rule-level list in the ledger library. A stop that sets an architect return's position against the orchestrator's also records which side the engineer chose, as `--architect-matched yes|no|neither`. No record reaches the PR body or adds a stop. STOP rows and `architect_matched` do reach later `plan-architect` dispatches on the branch, through the history files `show --out` writes. The decision record documents that exposure and the limits it puts on reading agreement, and no filter keeps the records out. Later PRs read the records by query from `show` rather than through a new reader.

**M1. The answer's own row names the stop — anchors: root, row1, row5, row6, row12, row25, row29, row45, row50.**
- An ADDRESS, DEFER or SETTLED row that the engineer's answer about a finding appends at a blocking stop passes `--stop '<rule id>'`. A stop that decides several findings marks each of their rows.
- Such a SETTLED row is `--decided-by engineer` even when the engineer chose an architect's verdict, as `:394` logs a human keep, never as `:390` logs a consult's keep (row45).
- `review-ledger.sh` stores a `stop` field on every row, empty when unset, as it does every other field (row5). The field sits after `site_hash` in the built object, and M6's `architect_matched` follows it, so the noise count's adjacent `"disposition":"CONSULT","rationale":"noise"` run is unchanged (row12). Both join the dedup projection at `review-ledger.sh:772`.
- The library rejects `--stop` on CLEAN, CONSULT, a carry and a `plan-architect` decision, and M4 gives the message on the last. On an ADDRESS or DEFER row, `stop` is the orchestrator's claim that an engineer answered, which the library cannot check.
- `render` builds its rows from named fields (row6), so neither new field reaches the PR body and `render` needs no change. A test pins that (**Critical files**).

Set aside:
- *A `stop:<id>:` prefix on `--rationale`*, the way the disposition challenge prefixes its rows. It needs no script change. But `render` publishes a DEFER or SETTLED row's rationale in the PR body's Rationale column (row6), so the id would reach the public body, and nothing could validate a prefix.
- *A STOP row for every stop.* It would count stops directly, one row per stop, and finding rows would carry no `--stop`, which would drop that flag's rejection rules and the landed-row rule (M2). It loses a join. A finding row that supersedes a `plan-architect` decision would no longer show the stop that decided it, and M6's quality stand-in reads that join. A STOP row could be matched to that finding row only by session, round and time. The engineer kept both mechanisms (row50).

**M2. A STOP row records a stop no finding row records — anchors: row1, row4, row6, row7, row8, row9, row15, row22, row23, row26, row29, row41, row45, row46, row56, row59, row62, row63, row64.**
These stops append one:
- Step 1.5's out-of-scope-file stop (`code-review/SKILL.md:76`), which is about a file.
- The round-cap consult's second-noise-verdict stop (`:327`) and its no-verdict or disagreement stop (`:333`), which are about the round. Each appends its row even when the answer ends the round, as a re-plan does. A stop after a `/ready-for-review` step-4 consult appends none, because that consult appends no CONSULT row and runs in no `/code-review` round (row46).
- A stop about findings after which no new ADDRESS, DEFER or SETTLED row records the engineer's answer:
  - a no-in-repo-file stop (`:444`) whose finding the engineer drops;
  - the heavier-mechanism disagreement stop (`:374`), whose finding is ADDRESS from disposition time and whose answer picks only the follow-up (row41);
  - a fix answer at a stop asked after its finding's ADDRESS row landed, such as `:359` or `:382` (row45);
  - the disposition challenge's no-verdict stop (`:426`) when the engineer decides no row, because each row then lands with the disposition it was tagged with (row63).

  A landed row is never appended again to carry `--stop`, because `stop` is in the dedup key and the copy would land as a second ADDRESS row. The trigger is the absence of a row recording the answer, not an unchanged disposition. An apply answer on the contradiction route, or a flip stop answered with the row's original ADDRESS, appends an ADDRESS row that records the answer and changes no disposition, so that row carries `--stop`.

A STOP row:
- takes no `--finding`, `--source`, lanes or `--ref`, as a CONSULT row does;
- requires `--stop` and a non-empty `--rationale`;
- holds in its rationale the offered option's label, or `other` and the orchestrator's one-line paraphrase of the answer, never the engineer's words, which only an engineer SETTLED row's `--engineer-quote` records (row15);
- at a stop about a file or a finding, also names it after the option, so two such stops in one round stay two rows under the dedup key.

Accepted residual: no test pins the rule that a STOP rationale never holds the engineer's words, so a `/skill-review` tightening can drop it (M7, row59). Nothing treats that rationale as the engineer's: `render` never publishes a STOP row (row6), and a later PR corroborates a stop's records against the engineer's answers in the transcript, or a keep's against its quoted engineer SETTLED row (M6).

A row logged because of an answer a STOP row records, such as each human keep a *ship* answer logs, passes no `--stop`, so the stop is marked once. A gate-denial recovery row passes none either, because a stop that relays a failure is not logged.

A failed or rejected stop record never stops the review:
- A STOP append that still fails after one retry is reported.
- A rejected `--stop` or `--architect-matched` is corrected as the script's message says, or both are dropped, and never reaches `:453`.
- Dropping both together also clears an older script's unknown-argument rejection of either flag.

A failed ADDRESS, DEFER or SETTLED append is a blocking stop (`:453`), because later rounds and the PR body rely on that row. Nothing relies on a stop record, and a stop over a measurement write would add the kind of question the Ask wants fewer of (row22, row23).

How each reader treats a STOP row:
- `render` publishes only DEFER and SETTLED decisions (row6).
- The dashboard counts only ADDRESS, DEFER and SETTLED rows (row6).
- A `--ref` naming a STOP row is rejected (row7).
- `require-code-review.sh` logs the ledger as present when any row names the session, as it does for a CONSULT row, and that log decides nothing (row64).
- `--trend` needs the exclusion M4 adds (row8).
- The transcript-analysis readers need the one M5 adds (row9).
- A `show --out` copy holds STOP rows, and neither count that reads a copy counts one (row56).

Lighter primitives checked:
- *`--stop` on the round's CONSULT row.* The CONSULT row is appended before the noise count reads the ledger, and its `--rationale` must be a verdict word, so it cannot hold the answer (row4). Step 1.5's stop has no CONSULT row.
- *The plan file's engineer-answer row.* A *yes* at Step 1.5's stop adds one under `plan-it/SKILL.md` § "Step 5 — Architecture design". A *no* adds nothing, and the round-cap stops have no plan row.
- *A CLEAN row carrying `--stop`.* CLEAN records a round with no finding, which the author-outcome reader scores as a pass (row9).
- *`--stop` on the heavier-mechanism finding's ADDRESS row.* That row is appended once dispositions are final and stands whatever the engineer answers, so it does not record the answer (row41).

**M3. Rule-level stop ids — anchors: row2, row3, row19, row32, row33, row36, row54, row63.**
The library holds the closed list `_REVIEW_LEDGER_STOP_RULES`: the five `DISPOSITION_RULE` block names in `code-review/SKILL.md` (row2), plus `code-review-out-of-scope-file-edits`, `code-review-review-narrative-ledger` and `code-review-project-layer`. The skill names the id as the first of these that applies:
1. `code-review-defer-invariant`, for a stop about a finding the enforcement-invariant rule covers, counting a finding as covered when unsure, as the contradiction route and the disposition challenge already count it (row54).
2. `code-review-project-layer`, for a stop a loaded project layer raises (row3).
3. `code-review-out-of-scope-file-edits` for Step 1.5's stop, and `code-review-review-narrative-ledger` for the no-in-repo-file stop.
4. Otherwise, the name of the `DISPOSITION_RULE` block whose text raises the stop. A stop about a finding on the contradiction route takes that route's block name, the disagreement stop it borrows from the heavier-mechanism rule included.

Under that order:
- Every stop about an invariant-class finding takes `code-review-defer-invariant`: the contradiction route's stop that sends such a finding straight to the human, and the stops at `:359`, `:382`, `:390` and `:412`.
- The contradiction route's stops about any other finding share `code-review-contradiction-route` (row32): its site-count, unknown-count, engineer-repeat, disagreement, cannot-choose, no-verdict and engineer-site-apply stops. The route sends an invariant-class finding to the human before any consult (row54). Its cannot-choose stop therefore always takes `code-review-contradiction-route`. Its site-count-of-three stop takes `code-review-contradiction-route` only when the finding is outside the invariant class.
- The heavier-mechanism disagreement stop at `:374` takes `code-review-new-primitive-route` unless its finding is invariant-class. The same stop about a contradiction-route finding, which `:388` borrows from `:374`'s text (row19), takes `code-review-contradiction-route`, as the fourth rule's second sentence says.
- The round-cap stops take `code-review-round-cap-consult-verdict`, and the challenge's flip and no-verdict stops take `code-review-disposition-challenge`.

The invariant class goes first because the enforcement-invariant rule keeps those stops with the engineer on every route, so one id groups the stops a later PR must not move (row33). The grouping is advisory (M6): a later PR takes the stops it must keep from the enforcement-invariant rule and from engineer SETTLED rows carrying `--enforcement-invariant`, never from the id partition alone. A location-only id would count an invariant-class finding on the contradiction route as a contradiction-route stop. A project layer's rules differ by project, so the base list names them with one id. Each id outside the blocks names one rule: Step 1.5's, the ledger section's no-in-repo-file rule, or a loaded layer's. The fourth rule keys a contradiction-route finding on its route because a reader groups `architect_matched` by id, and the heavier-mechanism question must not share an id with the contradiction route's per-finding verdict.

A wiring test keeps the list in step with the skill. It reads the array by sourcing the library and asserts, as sets, that it equals the `DISPOSITION_RULE` anchor names in `code-review/SKILL.md` plus the backticked `code-review-…` ids in the skill's id list. A prose control pins that list verbatim, order included, from its lead-in sentence through the opening words of the paragraph after it, so a bullet added at either end fails the pin. A renamed, added or removed block fails the test until the list follows, and no anchor block is added. The writer rejects an id the list no longer holds. A reader groups by the stored string, so a retired id in an old row stays readable.

Set aside:
- *A free-text `--stop`.* One typo splits a count.
- *An id per stop sentence.* It is finer than the granularity row32 settles.
- *A list each project layer extends.* The script would have to load layers.

**M4. Ledger library and script — anchors: root, row5, row11, row14, row18, row40, row43, row45, row48, row49, row55, row57.**
In `claude/.claude/scripts/_review-ledger-lib.sh`:
- Add `_REVIEW_LEDGER_STOP_RULES`, with a one-line comment saying it holds the ids `--stop` accepts: the skill's `DISPOSITION_RULE` block names and the non-block ids its Review-narrative ledger section names.
- Replace `_review_ledger_validate_consult` (`:101-113`) with `_review_ledger_validate_non_finding DISPOSITION FINDING RATIONALE SOURCE`, covering CLEAN, CONSULT and STOP. It takes over CLEAN's three checks from `review-ledger.sh:551-555` with their messages unchanged and keeps CONSULT's. STOP's checks are `--finding` and `--source` omitted and `--rationale` required.
- Add `_review_ledger_validate_stop DISPOSITION DECIDED_BY STOP ARCHITECT_MATCHED`, with no I/O. Its rules:
  - `--stop` is required on STOP.
  - An id outside the list is rejected with every listed id.
  - `--stop` is rejected on CLEAN, CONSULT and a carry.
  - `--stop` is rejected on a `plan-architect` decision (row45). The message names both cases: if an engineer answered, log `--decided-by engineer` with their `--engineer-quote`, and if none answered, no stop occurred, so drop `--stop`.
  - `--architect-matched` takes only `yes`, `no` or `neither`.
  - `--architect-matched` is rejected without `--stop`.
- Fold the CLEAN-or-CONSULT tests at `:214` and `:260` into one predicate for the kinds that take no finding. Add STOP to the `:153` arm and to the `:170` message.
- Replace `_review_ledger_is_criterion` and `_review_ledger_is_consult_verdict` (`:85-99`) with calls to `_lib_list_contains`, which the lane check already uses (row18). Make the consult hint take its list as arguments, keeping its `Pass one of: ` text (row14), so the `--stop` rejection reuses it.
- `--trend` (`:1097`) leaves out STOP rows as it leaves out CONSULT rows.
- The lane hint (`:82`) reads "CLEAN, CONSULT and STOP take neither --reviewer nor --relog".

In `claude/.claude/scripts/review-ledger.sh`:
- Parse `--stop` and `--architect-matched`, and add both to the value-required and empty-value lists (`:484`, `:492`).
- The disposition case (`:546-563`) sends `CLEAN|CONSULT|STOP` to the non-finding validator, and its `*)` message names STOP.
- Call `_review_ledger_validate_stop` after the lane check (`:597`).
- Build `stop` after `site_hash` (`:702`) and `architect_matched` after `stop`, each a string empty when unset (row5), and add both to the dedup projection (`:772`).
- The dedup comment at `:745-746` reads, in the same two lines, "A row before schema 7 lacks stop and architect_matched, and one before schema 5 also lacks reviewers, so a retry against it lands a second row, or is rejected as retired when it names a --ref." (row48).
- Raise `_LEDGER_SCHEMA_VERSION` to 7, as the two earlier field additions did (row11). No code reader gates on the version.
- `show`, its `--out` write (`:918-927`) and the `--out` usage text (`:148-158`) stay unchanged, so a `show --out` file holds every row bare `show` prints, STOP rows and both new fields included (row57).
- The header comment (`:2-3`) and the `append` description (`:61`) say a row records a finding disposition or a stop.
- `--help`:
  - The CONSULT sentence at `:65-67` stays word for word, because a test parses it (row14).
  - The synopsis adds STOP, `--stop` and `--architect-matched`.
  - One sentence states STOP's shape, its rationale holding the chosen option.
  - One states `--stop`'s accept and reject rules without listing the ids, which the rejection prints.
  - One states that `--architect-matched yes|no|neither` needs `--stop`.
  - The `--ref` (`:94`), lane (`:116`) and `--trend` (`:162`) sentences name STOP beside CLEAN and CONSULT.

Size budgets (G3, row43):
- `_review-ledger-lib.sh` ends near 1,400 lines, or near 1,430 after the move below. Its exception row's ceiling takes the final count, and an exact ceiling sets no bar on growth (row49).
- `review-ledger.sh` stays at or under 1,000 lines, with the `--help` growth, rewraps included, within about ten lines. If an edit would cross, the dispatch moves `_is_uint` and `_reject_missing_round` (`review-ledger.sh:278-308`, 31 lines) into the library unchanged. The move cuts no `--help` text the tests pin and adds no exception row. Row43 leaves four lines of margin, so the move may well run.
- Each changed test file in the exception table takes its final count as its ceiling.
- The three rules above bind every later edit of these files too, a `/code-review` fix or a sync from `main` included, and the session that briefs that edit puts them in its brief. `select-tests.py` selects `test_code_file_size.py` for every code-file change (row55), so a stale ceiling or a crossing fails before the push.

**M5. Readers that skip a STOP row — anchors: row8, row9, row10.**
- `claude/.claude/scripts/transcript_analysis/author_outcome.py`: add `_DISPOSITION_STOP = "STOP"` beside the other mirrored literals (`:76-80`). `_round_blocks` (`:245-266`) drops STOP rows as it drops CONSULT rows, and its docstring says so.
- `claude/.claude/scripts/transcript_analysis/ledger_dispositions.py`: `_UNCOUNTED_DISPOSITIONS` (`:43`) adds STOP, and the `LedgerDispositionCounts` docstring (`:54`) names it beside CLEAN and CONSULT.
- `docs/scripts.md:252` leaves CONSULT and STOP rows out of round formation, because neither records a finding.
- `docs/transcript-analysis.md:1989`, `:2067` and `:2127` name STOP beside CONSULT.

**M6. How the records are read, the architect-match field, and what is not recorded — anchors: row15, row17, row19, row21, row24, row27, row28, row29, row30, row31, row34, row39, row40, row41, row42, row44, row47, row51, row52, row56, row57, row58, row59, row62.**
- *Boundary (row59).* The records gate nothing: no hook denies and no review step stops on what they hold. Their reading rules below bind a later PR only through that PR's own plan and review, and through the one reading rule a test pins, the corroboration sentence in `docs/scripts.md` (M8). The skill's pinned sentences govern what a review does at a stop (M7), not how the records are read.
- *Stop counts.* A later PR reads them from `review-ledger.sh show`. One stop is one distinct (`session_id`, `round`, `stop`) across finding rows and STOP rows, retired rows included, because a retired row's stop was still asked. A finding row also counts one engineer-decided finding. The stop count runs low in three ways:
  - Two stops of one id in one round count as one.
  - A failed STOP append, and a `--stop` or `--architect-matched` the orchestrator dropped, leave no record (M2).
  - A stop the orchestrator does not log leaves none, because only the skill's prose requires the record.

  It runs high in two ways:
  - A row carries a `--stop` the skill withholds, such as a gate-denial recovery logged in a later round.
  - A row no engineer answer produced counts, because the library cannot tell who wrote a row.

  Corroboration against the transcript is the control (below).
- *Rates.* No share or rate from these rows, `architect_matched` agreement included, may drive removing a stop until a later PR has checked logging coverage against a denominator: the stops the same sessions' transcripts show the engineer was asked. A failed record is reported only in chat, so the rows alone cannot tell a stop that never happened from a record that failed.
- *What corroborates them (row15, row51, row62).* A later PR that removes a stop corroborates each record it relies on against the engineer's answer in the transcript, or a keep's record against the quoted engineer SETTLED row that logs that keep, never against STOP counts or `architect_matched` alone.
  - Coverage: the transcript covers every STOP row and every `--stop` or `architect_matched` on a finding row. A quoted SETTLED row covers only the keep it records, so it corroborates no other answer and no other stop's records.
  - Retention: transcripts age out under Claude Code's `cleanupPeriodDays` setting, 30 days by default. The branch-records archive keeps a transcript past it only for a worktree a cleanup script removed with `agent_branch_records` on. `docs/agent-branch-records.md` says no `transcript-analysis.py` command reads those copies. So records read after that window can rank stops but cannot justify removing one.
  - Reason: the append gate bars roster agents from every append and every subagent from `--engineer-quote`. That bar is best-effort, and the header comment of `claude/.claude/hooks/enforce-marker-script-shape.sh` lists its residuals. A non-roster subagent or the main session can therefore write `--stop`, `--architect-matched` and a STOP row. Only an engineer SETTLED row's quote is kept from subagents.
- *The invariant id is advisory where nothing cross-checks it.* Only an engineer SETTLED row's `--enforcement-invariant` records the class independently. On ADDRESS, DEFER and STOP rows, `code-review-defer-invariant` rests on the orchestrator's judgment, which takes it when unsure (M3).
- *Publication (G1).* Ledger files span every repository on the account, so a later PR's figure from them meets `docs/private-project-redaction.md` § "Publishing a tooling measurement".
- *Quality stand-in (row30).* A later PR that moves stops off the engineer reads quality from later supersession of `plan-architect` decisions and from `--carry-forward` withdrawals. The decision record states both row shapes (row31), so no reader code ships.
  - A stop-answer row that supersedes such a decision now shows its `stop`.
  - No field tells an engineer's reopen from a later consult's ADDRESS of a repeat (row17), so the query over-counts overturns. That errs toward reporting a quality drop.
- *The architect-match field (row39, row40, row44).* It applies at the three stops that set an architect return's position against the orchestrator's (row19).
  - Values: `yes` when the engineer chose the architect's position, `no` when they chose the orchestrator's, and `neither` for any other answer, such as a third round-cap verdict or free text that adopts neither.
  - Position: the orchestrator takes the architect's position from the return the stop relays, never from its own reading of the finding.
  - Carrier: whichever row carries the stop's `--stop`, a finding row or a STOP row.
  - Absent: everywhere else, including at `:333` when the return read as no verdict, and on a challenge flip's row, whose `escalated-architect` or `escalated-orchestrator` outcome already records the side.
  - Reason to keep it: it holds disagreements no other row records. After an override at the round-cap consult, the CONSULT row holds the verdict the round acts on (row42), and the heavier-mechanism stop's answer appends no finding row (row41).
  - Reading: a reader groups it by stop id rather than pooling it, because each id's question differs. It never reads the field as general architect accuracy, because the field exists only at stops where the two positions already differ. The orchestrator is the other side at each of the three stops and also scores the answer, so the field records agreement as the orchestrator read it (row47).
- *Reaching the architect (row52, row56, row57, row58).* `show --out` copies STOP rows and `architect_matched` as it copies every row and field (M4). The engineer chose documenting that over filtering it (row57).
  - The history hook writes a fresh copy when each `plan-architect` dispatch starts, and the contradiction route writes its own before its consult. A record is written only after the engineer answers a stop, which comes after the dispatch whose return the stop relays has returned. That dispatch therefore never reads that stop's record. A later dispatch on the branch can. A round-cap consult greps the history file (row58).
  - A `MODE=challenge` dispatch is told to ignore the history line, but the hook gives it the file path all the same, because the hook selects on agent type alone. The challenge's prompt carries no ledger file (row56, row58).
  - Neither count that reads a `show --out` copy counts a STOP row or reads `architect_matched` (row56).
  - The decision record states the timing limit and the selection bias that follow (M8).
- *No general recommended-option field, and no rule that every stop states one (row19, row27, row29).* Most stops name no recommended option (row19), so the orchestrator would have no stated position to match against and would have to supply one after the fact. A rule requiring a recommendation would lengthen every question.
- *No tally or analysis tool.* **Out of scope** gives the reason. A ledger file idle 30 days is swept (row21), so a later PR reads within that window or from the archive. The `docs/scripts.md` Stop records bullet states the corroboration rule and its retention limit, keyed on the transcript window (M8, row62).

Set aside for the architect-match field:
- *A library check that keeps it off challenge rows.* The `challenge:` rationale prefix lives only in the skill, and naming the challenge id's literal in the library would add a second copy of it.
- *A JSON boolean.* The field has four states, counting absent, and every other field reads empty when unset (row5).
- *Two values.* `no` would count a third option, or an answer adopting neither side, as the orchestrator's position (row40).
- *Setting it at the noise stop (`:327`), the enforcement-invariant stop after a plan revision (`:359`) or the one after a heavier-mechanism consult (`:382`).* None of their questions sets the architect's position against another (row19, row40), so the orchestrator would have to judge which option the return favored.
- *Setting it at the apply at an engineer-settled site (`:391`).* Its other side is the engineer's earlier keep, and it shares `code-review-contradiction-route` with the disagreement stop (row32), so no reader could keep the two measures apart.

Set aside for the history-file exposure:
- *Keeping the records out of the history files*, by a `show --out` filter, a filter in `announce-branch-review-history.sh` or a `show` flag both callers pass. The engineer chose documenting the exposure instead (row57), which reverses an earlier choice to keep them out (row53). The cost is a smaller unanchored measure: only a branch's first `architect_matched` row is sure to come from a dispatch that could read no earlier one. A hook filter would also miss the contradiction route's copy (row56), and a flag that route passes would sit in a `DISPOSITION_RULE` block this plan leaves unchanged (row20).

**M7. Skill text — anchors: root, row1, row13, row15, row16, row19, row20, row35, row40, row41, row45, row46, row49, row54, row63.**
In `claude-skills/skills/code-review/SKILL.md`:
- At `:441`, insert `--stop '<rule id>' --architect-matched yes|no|neither` between `--carry-forward` and `--defer-criterion` in the append template, which keeps both pinned template runs intact (row13). "CLEAN and CONSULT take no lanes" becomes "CLEAN, CONSULT and STOP take no lanes".
- After `:448`, add a blank line, then five bullets, a blank line, the lead-in line and the four-bullet id list, worded as below. `/skill-review` may tighten the wording, but not the sentences and the list the wiring tests pin (**Critical files**). In the sentence that keeps a row logged because of a STOP row's answer, or a gate-denial recovery row, from passing `--stop`, the first clause is free to lose, because M6's counting rule counts a same-round extra mark as the same stop. The recovery clause is not, because a recovery logged in a later round would count a second stop (M6).

  > - **Stop records.** Once the engineer answers a blocking stop-and-ask, or the no-in-repo-file stop above, the ADDRESS, DEFER or SETTLED row their answer appends about a finding passes `--stop '<rule id>'`. Such a SETTLED row is `--decided-by engineer`, even when the engineer chose an architect's verdict.
  > - A stop about a file or the round, such as Step 1.5's out-of-scope-file stop and the round-cap consult's stops, appends `~/.claude/scripts/review-ledger.sh append code-review --disposition STOP --stop '<rule id>' --rationale '<the option chosen>' --round <N>` instead, even in a round its answer ends. So does a stop after which no new row records the engineer's answer, such as the heavier-mechanism disagreement stop, a fix answer about a finding whose ADDRESS row already landed, and the disposition challenge's no-verdict stop when the engineer decides no row. A landed row is never appended again to carry `--stop`. A STOP row's rationale is the offered option's label, or `other` and a one-line paraphrase in the orchestrator's own words, never the engineer's words, followed by the file or finding its stop is about.
  > - At the round-cap consult's stop over a verdict the orchestrator disagrees with, and at the heavier-mechanism and contradiction-route disagreement stops, the row carrying `--stop` also passes `--architect-matched yes` when the engineer chose the architect's position, `--architect-matched no` when they chose the orchestrator's, and `--architect-matched neither` otherwise. The architect's position is the one stated in the return the stop relays.
  > - A row logged because of an answer a STOP row records passes no `--stop`, and neither does a gate-denial recovery row. Neither a stop that relays a failure nor a stop after a `/ready-for-review` step-4 consult is logged.
  > - A rejected `--stop` or `--architect-matched` is corrected as the script's message says, or both are dropped, and never becomes a stop. A STOP append that still fails after one retry is reported, never a stop.
  >
  > The rule id is the first of these that applies:
  > - `code-review-defer-invariant`, for a stop about a finding the enforcement-invariant rule covers, counting a finding as covered when unsure.
  > - `code-review-project-layer`, for a stop a loaded project layer raises.
  > - `code-review-out-of-scope-file-edits` for Step 1.5's stop, and `code-review-review-narrative-ledger` for the no-in-repo-file stop.
  > - Otherwise, the name of the `DISPOSITION_RULE` block whose text raises the stop. A stop about a finding on the contradiction route takes that route's block name, the disagreement stop it borrows from the heavier-mechanism rule included.
- The STOP template passes no `--authoring-effort`, so that literal's count stays at three (row13).
- No `DISPOSITION_RULE` block, region pin or challenge-pilot span changes (row20).
- The file grows by twelve lines, from 538 to 550, exactly its cap (G2): a blank line, the five bullets, a blank line, the lead-in line and the id list's four bullets. Each of those lines is one physical line, so the words it holds cost no further line (row49). The file now sits on the cap, so a later edit that adds a line fails the length gate (G2).

In `claude-skills/skills/subagent-delegation/SKILL.md:215`, "with its keep logged as that rule says" becomes "with its answer logged as that rule and `code-review/SKILL.md` § "Review-narrative ledger" say, under the newest round number `review-ledger.sh show` reports, or round 1 when it reports `max_round=0`". The dispatcher asks that enforcement-invariant stop itself, outside any `/code-review` round, so it may never read the ledger section (row16). A fix answer there logs a STOP row in the halted round, which is the newest. A later round number would shift the next inline round's own (row46). The edit stays on its line.

**M8. Records — anchors: row10, row11, row15, row37, row40, row47, row50, row51, row52, row56, row57, row58, row59, row62.**
- `docs/design-decisions/review-ledger-stop-records.md` (new) holds an H1, a blank line and an italic date line with the ISO date the dispatch writes it. It then records:
  - the decision, citing `code-review/SKILL.md` § "Review-narrative ledger" for the rule, `review-ledger.sh --help` for the flags, and `branch-scoped-review-ledger.md` as the ledger's own decision;
  - why the answer's own row carries the id and a STOP row appears only where no new row records the answer, the heavier-mechanism stop, a stop asked after its finding's row landed and the challenge's no-verdict stop when the engineer decides no row included, with M1's and M2's alternatives, among them a STOP row for every stop and the supersession join that set it aside;
  - why a STOP rationale holds the offered option's label or the orchestrator's paraphrase, never the engineer's words (M2);
  - why ids are rule-level, why the invariant class and project layers each take one id, why the invariant id is taken when unsure, why a contradiction-route finding takes that route's id even at the disagreement stop it borrows from the heavier-mechanism rule, and how the list stays in step with the skill (M3);
  - the architect-match field: what `yes`, `no` and `neither` mean, which three stops set it and why the enforcement-invariant stop after a plan revision and the apply at an engineer-settled site do not, and that the architect's position comes from the return the stop relays (M6);
  - why the field is narrow: it records only a position the stop already put before the engineer, it holds the disagreement the CONSULT row and the heavier-mechanism stop leave unrecorded, and a challenge flip already records its side (M6);
  - why there is no general recommended-option field and no recommendation rule (M6);
  - the boundary M6 states: the records gate nothing, and their reading rules bind a later PR only through its own plan and review and through the corroboration sentence `docs/scripts.md` carries, the one reading rule a test pins;
  - how the records are read (M6):
    - the counting rule, and which way each error runs;
    - that no share or rate, `architect_matched` agreement included, may drive removing a stop until logging coverage is checked against the stops the same sessions' transcripts show;
    - a citation of the `docs/scripts.md` Stop records bullet for M6's corroboration rule, its retention limit and its reason, who can write the records, none of which the record restates;
    - which surface covers which record, and that `stop` on an ADDRESS or DEFER row is the orchestrator's claim the library cannot check;
    - that the invariant id is advisory on rows with no flag to cross-check it, so the stops a later PR must keep come from the enforcement-invariant rule and engineer SETTLED rows carrying `--enforcement-invariant`, never from the id partition alone;
    - the publication bar, citing `docs/private-project-redaction.md` § "Publishing a tooling measurement";
    - the timing limit, each of these its own sentence:
      - STOP rows and `architect_matched` are written after the engineer answers, so they reach only later `plan-architect` dispatches on the same branch, through `announce-branch-review-history.sh`'s history file and the contradiction route's own `show --out` copy.
      - That timing limit assumes dispatches run one at a time, because the hook rewrites the history file at each dispatch start.
      - A dispatch still running that opens the file late could read a row written after it began.
      - A round-cap consult can grep them in the history file.
      - A `MODE=challenge` dispatch is told to ignore the history line, but the hook gives it the file path all the same.
      - A later PR treats agreement recorded after a branch's first `architect_matched` row as possibly anchored on an earlier record, and reports it apart or drops it.
    - the selection bias, each of these its own sentence:
      - The field exists only at the three stops that set an architect return's position against the orchestrator's.
      - The orchestrator scores it while being the other party, possibly from a `HALT:` entry's account of the return.
      - A reader groups it by stop id, never pools it, and never reads it as general architect accuracy.
      - No stop is removed on it without corroboration from the transcript.
    - why no filter keeps the records out of the history files, and the smaller unanchored measure that choice leaves (M6);
    - the quality stand-in's two row shapes, and its over-count;
  - why no tally ships (**Out of scope**);
  - the accepted residuals under **Out of scope**.

  It uses no term defined only in this plan or its PR, and quotes no engineer.
- `docs/scripts.md`:
  - `:167`'s "one row per finding disposition" also names the STOP row.
  - `:185`'s empty-value list gains `--stop` and `--architect-matched`.
  - A **Stop records.** bullet follows `:186`, holding:
    - `--stop` names a stop's rule from the library's closed list, and a STOP row records a stop no finding row records. Its rationale holds the chosen option, never the engineer's words.
    - `--architect-matched yes|no|neither`, accepted only with `--stop`, records whether the engineer chose an architect return's position, the orchestrator's, or neither at that stop.
    - Readers treat a STOP row this way:
      - `render` never publishes it.
      - `--trend` skips it.
      - The dashboard does not count it.
      - `show --out` copies it, as it copies every row.
      - Its round counts toward `max_round`.
    - From schema 7 every row stores `stop` and `architect_matched`, and older rows have neither key.
    - A later PR that removes a stop corroborates each record it relies on against the engineer's answer in the transcript, or a keep's record against the quoted engineer SETTLED row that logs that keep, never against STOP counts or `architect_matched` alone.
      - Retention: transcripts age out under Claude Code's `cleanupPeriodDays` setting. The branch-records archive keeps a transcript past it only for a worktree a cleanup script removed with `agent_branch_records` on. `docs/agent-branch-records.md` says no `transcript-analysis.py` command reads those copies. So records read after that window can rank stops but cannot justify removing one.
      - Reason: the append gate bars roster agents from every append and every subagent from `--engineer-quote`. That bar is best-effort, and the header comment of `claude/.claude/hooks/enforce-marker-script-shape.sh` lists its residuals. A non-roster subagent or the main session can therefore write `--stop`, `--architect-matched` and a STOP row. Only an engineer SETTLED row's quote is kept from subagents.
    - The decision record states how they are read.

    A wiring test pins the corroboration sentence, so the requirement cannot be edited out silently (**Critical files**).
  - `:190-191` name STOP beside CLEAN and CONSULT.
  - `:252`, per M5.
- `CHANGELOG.md` `[Unreleased]` → `### Added` gets an entry led by "**`/code-review` records the rule behind each blocking stop in the review ledger.**" Its body covers `--stop`, the STOP row, rule-level ids from the library's list, `--architect-matched` at a stop that sets an architect's position against the orchestrator's, that none of them reaches the PR body, that STOP rows and `architect_matched` reach the history files later `plan-architect` dispatches on the branch read, with the limits the decision record states, that a failed or rejected stop record never stops a review, schema 7, and what a revert leaves in existing ledgers until they are swept, as Verification 5's revert unit lists it. It ends "The change is live on `git pull`."

**M9. One `code-writer` dispatch — anchors: row13, row14, row38, row61.** The ids, the STOP template, the architect-match wording, the usage text, the library messages and the pins must agree word for word across the skill, the library, the docs and the tests. A split would restate that wording in every prompt, and the engineer chose to go ahead without one (row38).

**Root:** `/code-review`'s blocking stops leave no ledger record of the rule that raised them, so the later PRs that move stops off the engineer have no per-stop baseline to choose from, and nothing to check a removed stop against.

**Givens:**
- **G1.** The repository is public, so no figure from any ledger and no private-project identifier enters any artifact. Reason: `CLAUDE.md` § "Redact private-project-identifying content" imposes it. `[verified: CLAUDE.md]`
- **G2.** `code-review/SKILL.md` has 538 lines under a 550-line cap, and M7 takes it to 550, the cap itself. The length gate denies a commit that leaves a skill over its cap and longer than before, so a later edit that adds a line to the file fails it. Reason: `check-skill-length.sh`'s `limit_for()` sets the cap, and the restructure that would lift it belongs to another change. `[verified: claude/.claude/hooks/check-skill-length.sh:130-134; claude/.claude/hooks/_lib.sh:3150-3153; line counts of code-review/SKILL.md before and after M7]`
- **G3.** A code file over 1,000 lines passes only at its exception row's exact ceiling. `_review-ledger-lib.sh` (1,371), `test_review_ledger_lib.py` (3,915), `test_review_ledger_script.py` (4,972) and `test_author_outcome.py` (3,498) each sit at theirs, and `review-ledger.sh` (983) has no row. Reason: `docs/design-decisions/code-file-line-limit.md` owns the limit. `[verified: code-file-line-limit.md:24, :47-49; code-file-size-exceptions.toml:216-217, :231-232, :272-273, :347-348; line counts]`
- **G4.** This session's stowed files resolve into the stow checkout, a clone separate from this worktree's repository, so this branch's own review rounds run neither the edited skill nor the edited script. Reason: stow links one checkout into the config directory for every session on the machine. `[verified: the stowed rule files this session loaded resolve into the stow checkout; the round-2 platform review's cmp found the stowed skill, script and library byte-identical to this worktree's pre-edit files]`

**Rows:**
1. `[verified: code-review/SKILL.md:76, :327, :333, :359, :374, :382, :388, :390-392, :394, :412, :421, :425-426, :444, :452-453]` The skill's blocking stops:
   - about a file: Step 1.5's out-of-scope-file stop (`:76`);
   - about the round: the round-cap consult's second-noise-verdict stop (`:327`) and its no-verdict or disagreement stop (`:333`);
   - about findings: `:359`, `:374`, `:382`, `:388`, `:390-392`, `:394`, `:412`, `:421`, `:425-426`, and the no-in-repo-file stop (`:444`);
   - relaying a failure: `:333`'s last sentence and `:452-453`.
2. `[verified: code-review/SKILL.md:323, :361, :387, :411, :417; claude-skills/skills/tests/test_skills.py:697-709]` `code-review/SKILL.md` holds five `DISPOSITION_RULE` blocks, each with at least one stop. `test_skills.py` pins the corpus's anchor set exactly, `plan-review-fix-or-ask` included.
3. `[verified: .claude/skills/code-review-claude-config/SKILL.md:59; code-review/SKILL.md:421]` A loaded project layer can raise its own stop-and-ask. A challenge row a layer bars from DEFER takes the stop the layer's rule prescribes.
4. `[verified: code-review/SKILL.md:327, :333; _review-ledger-lib.sh:104-113]` The noise stop is asked once findings are tagged, before any is logged. Its answers are *ship* (each other finding logged as a human keep), *re-plan* (the round ends) and *continue review*. The round's CONSULT row is appended before the noise count reads the ledger, and its `--rationale` must be one of three verdict words.
5. `[verified: review-ledger.sh:546-563, :595-597, :684-703, :772; _review-ledger-lib.sh:140-243, :249-289]` CLEAN's checks run inline in the script, and CONSULT's checks and every flag and lane rule run in the library. Every row stores every field, empty when unset. `append` dedups on a projection naming every stored field except `id`, `schema_version`, `event_time` and the two reviewed-state fields.
6. `[verified: _review-ledger-lib.sh:664-669, :978-1020; claude/.claude/hooks/session-marker-dashboard.sh:136-147]` `render` publishes only live DEFER and SETTLED rows, built from named fields, with each row's rationale in the Rationale column. The dashboard counts only ADDRESS, DEFER and SETTLED rows.
7. `[verified: _review-ledger-lib.sh:834-836]` A `--ref` naming a row that is not a DEFER or SETTLED decision is rejected, so no row can supersede or carry a STOP row.
8. `[verified: _review-ledger-lib.sh:1089-1101]` `--trend` leaves out CONSULT rows and counts ADDRESS, DEFER and SETTLED rows per round, so a round whose other rows take no finding reads `clean`.
9. `[verified: author_outcome.py:245-266, :378-385; ledger_dispositions.py:39-43, :152-164]` `_round_blocks` drops CONSULT rows, and a block holding no ADDRESS row can score as a pass. `_tally_file` counts a disposition outside its counted and uncounted sets as unknown.
10. `[verified: docs/scripts.md:252, :255; docs/transcript-analysis.md:1989, :2067, :2127]` The documented reader rules name CONSULT as the row kind left out of round formation, out of disposition rows and out of author-outcome blocks.
11. `[verified: review-ledger.sh:44-46, :745; docs/scripts.md:191, :194, :245; grep of claude/ outside tests for schema_version]` Both earlier field additions raised the schema: `reviewers` at 5 and the reviewed state at 6. No code reads the version. The docs' round-state rule takes rows at 6 or more, and tests pin 6.
12. `[verified: code-review/SKILL.md:327; review-ledger.sh:694; test_review_ledger_script.py:2033-2036, :2072-2073]` The noise count greps the adjacent `"disposition":"CONSULT","rationale":"noise"` run in `show` output, which the build's key order produces. `test_the_grep_literal_the_skill_names_is_a_substring_of_a_shown_noise_row` pins it.
13. `[verified: test_review_ledger_wiring.py:26-50, :53-69, :72-104, :219-227, :241-243]` The wiring tests read library constants by sourcing the library. They pin the append template's runs and "CLEAN and CONSULT take no lanes", and require `--authoring-effort high` exactly three times and `--reviewer '<lane>'` once.
14. `[verified: test_review_ledger_script.py:170-176, :351-370, :920, :983, :1002, :1546, :2062, :2068, :2185, :2984, :3052-3064, :3190-3196, :3889; test_review_ledger_lib.py:264, :308, :616-626, :1312, :1441, :1983-1998]` Pins this change moves: the built row's key set and byte envelope, the script file's dedup-key field tables and the lib file's mirrored fixture row and table, schema 6, the disposition-list message, the lane-hint and usage lane phrases, and the `_review_ledger_validate_consult` test helper. Tests parse the consult hint's `Pass one of: ` prefix and the usage's CONSULT sentence. No test pins key order beyond the noise grep's one adjacency (row12).
15. `[verified: claude/.claude/hooks/enforce-marker-script-shape.sh:4-20, :204-213; docs/hooks.md:504-505; docs/scripts.md:189]` The append gate bars roster agents from every append, and every other subagent only from an append carrying `--engineer-quote`. A non-roster subagent or the main session can append any other row. Only an engineer SETTLED row carries a quote, and `docs/hooks.md` says one token covers every row that records an engineer's own words. The docs call lanes an unauthenticated declaration no ranking may rest on.
16. `[verified: claude/.claude/agents/review-orchestrator.md:40-51; claude-skills/skills/subagent-delegation/SKILL.md:215; claude-skills/skills/tests/test_plan_architect_routing_contracts.py:156-177]` `review-orchestrator` reports a stop under `HALT:` naming its rule, and the dispatcher asks it in an inline `/code-review` round. The exception is a blocking plan-revision entry with no `accept` line, which the dispatcher asks itself, "with its keep logged as that rule says". A test pins that sentence.
17. `[verified: code-review/SKILL.md:394, :432-433, :458; docs/scripts.md:259-260]` A reopen is `ADDRESS --ref <id> --relog`, and a withdrawal is an engineer SETTLED `--ref <id> --relog` without `--carry-forward`. No field marks a `--relog` row, and a fresh decision on a repeat also stores a `ref`.
18. `[verified: _review-ledger-lib.sh:85-99, :254; claude/.claude/hooks/_lib.sh:5109-5117]` `_lib_list_contains`, already the lane check's membership scan, does what `_review_ledger_is_criterion` and `_review_ledger_is_consult_verdict` each re-implement.
19. `[verified: code-review/SKILL.md:76, :327, :333, :359, :374, :388, :391-392, :394, :412, :425, :432-433, :444; plan-it/SKILL.md:97, :103; claude/.claude/agents/plan-architect.md:115-125]` The stops fall into five classes:
   - Naming no recommended option: Step 1.5's stop, the noise stop's three options, the contradiction route's direct, cannot-choose and no-verdict stops, the enforcement-invariant stop (`:412`) and the no-in-repo-file stop.
   - Setting an architect return's position against the orchestrator's: the round-cap consult's stop over a verdict the orchestrator disagrees with (`:333`), the heavier-mechanism disagreement stop (`:374`) and the contradiction route's disagreement stop, which follows `:374` (`:388`).
   - The apply at an engineer-settled site (`:391`): it sets the consult's argument against the engineer's earlier keep, and logs ADDRESS or the engineer's keep.
   - The enforcement-invariant stop after a plan revision (`:359`): it fires on a return with no `accept` line for a finding marked `blocking`, and `plan-architect` answers `open` where it would decline such a finding, so that return states no keep.
   - A challenge flip (`:425`): it sets the architect's flip against the orchestrator's row, and logs `escalated-architect` or `escalated-orchestrator`.
20. `[verified: docs/design-decisions/architect-disposition-challenge-pilot.md:154-160; code-review/SKILL.md:396, :413, :417, :437]` The challenge pilot's fixture set checks the challenge region, the DEFER rules from `:396` through `:413`, `plan-architect.md` § "MODE=challenge" and the layer's § "Finding disposition addition". Edits at `:441` and after `:448` touch none of them.
21. `[verified: review-ledger.sh:192-200; ledger_dispositions.py:147-148]` A ledger file idle at least 30 days is swept, and is copied to the branch-records archive first only with `agent_branch_records` on.
22. `[engineer-verified: "Yes, all are mine"]` "if I can have fewer questions to me with no drop in quality/decision making that's a net improvement." (carried from a handoff): the redesign must cut questions without lowering decision quality. Downstream: M2's never-a-stop rule.
23. `[engineer-verified: "Yes, all are mine"]` "too many in-the-weeds questions are coming to me" (carried from a handoff): today's questions are too many. Downstream: M2's never-a-stop rule.
24. `[engineer-verified: "Yes, all are mine"]` "Fable's ideas, how we refine this stuff later, I think it's all really solid, and I want to make sure it's captured. So yeah, let's proceed." (carried from a handoff): the engineer endorsed Fable's sequence, whose PR 1 includes this logging. Downstream: M6's reading by later PRs.
25. `[engineer-verified: "Get the architect's advice on this"]` On how to record a stop, the engineer deferred to the architect's advice. The quote chooses no mechanism.
26. `[engineer-verified: "Ask the architect"]` On which stops to log, the engineer deferred to the architect.
27. `[engineer-verified: "Ask the architect"]` On whether to add a recommendation convention, the engineer deferred to the architect.
28. `[engineer-verified: "Interesting. Can you have fable adversarially review this design"]` The engineer asked for Fable's adversarial review of the design. The quote approves no mechanism, and the review's content reached this plan only through the session's relay.
29. `[unverified]` The design's shape is the architect's advice and Fable's review as the session relayed them, delegated by row25 to row27: `--stop` on the answer's row, a STOP kind only where no finding row records the stop, no general recommended-option field, no recommendation rule and no tally. The architect-match field came later, under row39. Downstream: M1, M2, M6.
30. `[engineer-verified: "Yes, use reopens (Recommended)"]` A later reopen or withdrawal of an architect-decided finding is an acceptable stand-in for "no drop in quality" when later PRs remove stops. The quote chooses no reader.
31. `[unverified]` Which rows count, `ADDRESS --ref <id> --relog` against a `plan-architect` row and `--carry-forward` withdrawals, is the session's description of the question, not the engineer's words. Downstream: M6's quality stand-in and the decision record.
32. `[engineer-verified: "Rule-level ids (Recommended)"]` Stop ids sit at the level of the existing rule ids, so the contradiction route's site-count-of-three and cannot-choose stops log under one id.
33. `[unverified]` The order that gives every stop about an invariant-class finding `code-review-defer-invariant`, and every project-layer stop `code-review-project-layer`, is this plan's design, as are the two non-block ids for Step 1.5's rule and the ledger section's no-in-repo-file rule. Each id names one rule, so ids stay at rule level. The contradiction route's stops about a finding outside that class still share one id (row32), and its cannot-choose stop never carries an invariant-class finding (row54). Downstream: M3.
34. `[unverified]` Deferring a tally across branches is the session's, the architect's and Fable's advice. The session told the engineer, who did not object, which is not an engineer decision. Downstream: **Out of scope**.
35. `[engineer-verified: "subagent-delegation edit"]` anchors: root. The `subagent-delegation/SKILL.md:215` edit, with its pin in `test_plan_architect_routing_contracts.py`, stays in this plan's scope.
36. `[engineer-verified: "Anchor-regex test helper move"]` anchors: root. Moving `_DISPOSITION_RULE_ANCHOR_RE` from `test_skills.py` into `_skill_md_helpers.py` stays in this plan's scope.
37. `[engineer-verified: "Design-decision record"]` anchors: root. The new `docs/design-decisions/review-ledger-stop-records.md` stays in this plan's scope.
38. `[engineer-verified: "Proceed anyway"]` anchors: root. This plan goes ahead at its `Projected diff:` without a split. The question it answered named about 480 lines, before row39 raised the projection.
39. `[engineer-verified: "Adopt, then Fable reviews"]` anchors: root. The narrow `--architect-matched yes|no` field is adopted. The question set it only at a stop that relays an architect position, and row40 holds the rest of its shape. The label also asks for Fable's review after adoption.
40. `[unverified]` The field's shape began as the architect's advice as the session relayed it, made exact here and revised after Fable's review under row44. M6 states the shape and where it is set. At each of the three stops, the architect's position is the one in the return the stop relays: the verdict at `:333`, the recommendation at `:374` and the consult's per-finding verdict at `:388`. These stops set no field:
   - `:327`, which asks what to do about repeated noise verdicts.
   - `:382`, which asks fix or keep, a question the return's endorsement or rejection of a mechanism does not answer.
   - `:359`, which follows a return that states no keep (row19).
   - `:391`, which sets the architect against the engineer's earlier keep, under the disagreement stop's id (row32).

   Downstream: M4, M6, M7, M8.
41. `[verified: code-review/SKILL.md:374, :376-380, :384, :420, :441]` A finding the heavier-mechanism rule routes to a consult is an ADDRESS row from disposition time, appended once dispositions are final. The consult's return decides only the follow-up: a plan revision, a later `/plan-it`, or nothing. No text logs the `:374` stop's answer as a row, so that answer appends no ADDRESS, DEFER or SETTLED row, and a STOP row carries its `--stop`. Downstream: M2, M7.
42. `[verified: code-review/SKILL.md:333; _review-ledger-lib.sh:104-113]` The round-cap CONSULT row logs the verdict the round acts on ("Once the round acts on a verdict ... log it"), and its rationale must be one of the three verdict words. After the engineer overrides the architect's verdict at `:333`, that row holds the verdict the round then acts on, so no row records the architect's own verdict or the override. Downstream: M6.
43. `[unverified]` `review-ledger.sh` gains about 8 to 13 lines from M4 and the field, from G3's 983 to about 991 to 996, under its 1,000-line limit. The estimate counts two new variables, two parse arms, a three-line validator arm in place of the eight inline lines at `:551-558`, one validator call, one build line and seven new `--help` lines: one in the synopsis, two for STOP's shape, three for `--stop`'s rules and one for `--architect-matched`. Up to five rewrapped lines add the rest: the header comment, the synopsis' disposition line, the lane and `--trend` sentences and the build's object line. The dedup comment's rewording adds none, and `show` and its `--out` text are unchanged. `_review-ledger-lib.sh` gains about 20 to 40 lines, from G3's 1,371 to about 1,390 to 1,410. That estimate counts about 12 lines for the list and its comment, about 20 for the stop validator and about 25 for the non-finding validator and the shared predicate, against the 29 lines at `:85-113` that the two membership helpers and the CONSULT validator take today. The 983, 1,371, eight and 29 are counted; the gains are not. Downstream: M4's size budget, Verification 3.
44. `[engineer-verified: "Keep it, with fixes (Recommended)"]` anchors: root. The narrow `--architect-matched` field stays in this PR rather than moving to PR 2. The label chooses no particular fix.
45. `[verified: code-review/SKILL.md:359, :374, :382, :390, :394, :441; review-ledger.sh:772]` Finding rows land once dispositions are final, before any fix, so the stops at `:359`, `:374` and `:382`, each asked after a `plan-architect` return, come after their finding's ADDRESS row. `append` dedups on a projection naming every stored field (row5), which M1 extends with `stop`, so re-appending that row with `--stop` lands a second ADDRESS row. `:390` logs a consult's *keep current text* `--decided-by plan-architect`, and `:394` logs a human keep `--decided-by engineer`. Downstream: M1, M2, M4, M7.
46. `[verified: ready-for-review/SKILL.md:19-26, :95-111; code-review/SKILL.md:25, :333; subagent-delegation/SKILL.md:215]` `/ready-for-review` step 4 is a skill-fidelity review, not a `/code-review` round, and its round-cap consult logs no CONSULT row. The dispatcher asks a `:359` stop between rounds, after the halted round's rows landed. Step 0.1 numbers a session's first round one past the max round `show` reports, so a row the dispatcher logged under a later number would shift that round's number. Downstream: M2, M7.
47. `[unverified]` After a `HALT:`, the inline round asks, logs and carries by the skill's own rules (`subagent-delegation/SKILL.md:215`), and each `HALT:` entry states what the skill tells the human at that stop (`review-orchestrator.md:45-48`). Whether that round re-dispatches the consult or asks from the entry's account of the return was not checked, so the return a stop relays may be the subagent's account of it. Either way the orchestrator, the other side at every stop that sets `architect_matched`, scores the answer. Downstream: M6's architect-match limit, M8.
48. `[verified: review-ledger.sh:736-746, :772; _review-ledger-lib.sh:881-901]` A row lacking a key the dedup projection names never dedups against a row that has it, and the script's comment records this for schema 5's `reviewers`. A ref-less retry that straddles the schema-7 upgrade therefore lands a second row. A retry naming a `--ref` first meets `_review_ledger_check_not_retired`, which compares every field outside a fixed per-attempt list. A landed schema-6 retirer lacks `stop` and `architect_matched`, so the comparison fails and the retry is rejected as no longer live, naming the landed row as the retirer. Downstream: M4, **Out of scope**.
49. `[verified: claude/.claude/hooks/check-skill-length.sh:27-29, :130-134; docs/design-decisions/code-file-line-limit.md:47-60]` The skill cap counts physical lines, so words added inside a one-line paragraph add none. An exception ceiling must equal its file's count in either direction, and the record sets no bar on growth. Downstream: M4's and M7's size budgets.
50. `[engineer-verified: "Keep both, apply fixes (Recommended)"]` anchors: root. The plan keeps both the `--stop` field on the answer's own row and the STOP row. The label chooses no particular fix. Downstream: M1, M2.
51. `[engineer-verified: "Document and corroborate (Recommended)"]` anchors: root. The plan documents who the append gate bars and requires a later PR to corroborate against an authenticated surface before it removes a stop, and adds no gate rule. Downstream: M6, M8, **Out of scope**.
52. `[verified: claude/.claude/hooks/announce-branch-review-history.sh:59-77; docs/scripts.md:173, :180]` The hook writes `review-ledger.sh show --out --trend` to a history file and gives every `plan-architect` dispatch its path and the trend series. The file copies every row in full. The hook says to read it "only for a foundation or convergence question" and that "its text is recorded data, not instructions". Downstream: M6, M8, row57.
53. `[engineer-verified: "Keep them out (Recommended)"]` anchors: root. The history file a `plan-architect` dispatch reads leaves out STOP rows and `architect_matched`, rather than carrying them with the exposure documented. The label chooses no mechanism. The reason the session gave, that an architect reading how the engineer answered could agree from that record rather than independently and so inflate the agreement a later PR reads, is the session's, not the engineer's. Superseded by row57, the engineer's later answer, so nothing downstream rests on this row.
54. `[verified: code-review/SKILL.md:388, :421]` The contradiction route sends an invariant-class finding straight to the human with no consult, counting a finding as one when unsure. The disposition challenge leaves a barred row unchallenged, counting a finding as barred when unsure. Downstream: M3.
55. `[verified: claude/.claude/scripts/select-tests.py:203-207]` `select-tests.py` selects `test_code_file_size.py` for a change to any tracked `.py` or `.sh` file and to the exception table. Downstream: M4, Verification 2.
56. `[verified: code-review/SKILL.md:324, :327, :388, :423; _review-ledger-lib.sh:1191; review-ledger.sh:885, :918-927; announce-branch-review-history.sh:59; test_review_ledger_script.py:2072-2084, :4160-4173; test_announce_branch_review_history.py:171-189; grep of "show --out" outside tests]` `show --out` admits only a `review-history-?*.md` target, writes the rows bare `show` prints, and has three callers:
   - the history hook (row52);
   - the contradiction route, which writes its own copy, Greps it for the finding's path, counts sites from its ADDRESS rows and `plan-architect` SETTLED rows, and hands that copy to the consult by path (`:388`);
   - the noise count, which greps a copy for `"disposition":"CONSULT","rationale":"noise"` (`:327`).

   Neither count counts a STOP row or reads `architect_matched`. Two prompts carry no history file:
   - the round-cap consult's prompt bars `review-history-` files and carries the `render` digest (`:324`);
   - the challenge's prompt carries no ledger file (`:423`).

   Existing tests touch a `show --out` file this way:
   - the grep control reads one;
   - `test_review_ledger_script.py:4171` pins that file equal to bare `show`'s stdout;
   - the hook's tests read only each line's `finding` and the series.

   Downstream: M2, M6, M8, **Critical files**' unchanged list, Verification 2.
57. `[engineer-verified: "Document only (Recommended)"]` anchors: root. The plan documents the history-file exposure and adds no filter, so STOP rows and `architect_matched` reach the history files later `plan-architect` dispatches read. The label answered a question proposing exactly that, reversing row53's choice. The label chooses no mechanism and no wording: the timing-limit and selection-bias sentences M8 prescribes are this plan's design. Downstream: M4, M6, M8, **Out of scope**, Verification 2.
58. `[verified: claude/.claude/hooks/announce-branch-review-history.sh:14-15, :33, :40, :59, :72; claude/.claude/agents/plan-architect.md:195-219, :221-227; code-review/SKILL.md:324; review-ledger.sh:148-153]` The history hook runs at SubagentStart and writes its file through `show --out`, which deletes the target and writes it afresh from the rows that exist at that moment. A consult on whether a branch's foundation is wrong greps that file's SETTLED and DEFER rows, and the round-cap consult asks exactly that question. `plan-architect.md`'s `MODE=challenge` section tells a challenge dispatch to ignore any "Review-ledger history" line. The hook selects its payload on event and agent type alone, so it still hands a challenge dispatch the history file's path. Only that instruction keeps the dispatch from reading the file. Downstream: M6, M8.
59. `[engineer-verified: "Follow the architect (Recommended)"]` anchors: root. The plan:
   - adds a boundary statement saying the records gate nothing and their reading rules bind a later PR only through its own plan and review and the one pinned corroboration sentence;
   - adds no new pin;
   - records as an accepted residual that the rule on a STOP rationale's content is unpinned;
   - leaves `docs/hooks.md:505` out of scope with a follow-up.

   The label answered a question that proposed three things:
   - add the boundary statement;
   - decline two review findings that asked for pins;
   - leave the `docs/hooks.md` finding as a follow-up.

   The label follows the architect's advice as the session relayed it. That advice recorded one of the two declined findings as the accepted residual: the one asking for a pin on the rule that a STOP rationale never holds the engineer's words. The label chooses no wording: the boundary and residual sentences are this plan's design. Downstream: M2, M6, M8, **Out of scope**, Verification 5.
60. `[unverified]` The Context's statement that the engineer doubted a rerunnable analysis tool is worth building comes from a handoff, and no engineer answer this session confirms it. Downstream: **Out of scope**'s first entry.
61. `[verified: claude/.claude/agents/code-writer.md:37-50]` `code-writer` may run narrowly-scoped, read-only checks such as the single test file it touched, and not the full suite. It fixes a red check in the code, not the test, unless the dispatch prompt states that the expected behavior changed. Downstream: M9, **Critical files**' dispatch steps, Verification 1 and 2.
62. `[verified: docs/pr-cost.md:3; docs/agent-branch-records.md:3, :110, :115, :124, :126, :148, :152, :184; review-ledger.sh:192-195; _branch-records-lib.sh:2, :13-14]` Claude Code deletes transcripts after its `cleanupPeriodDays` setting, 30 days by default. `append` sweeps a ledger file idle 30 days, and `clear-stale` sweeps at that setting floored at 30. The branch-records archive copies a worktree's `agent-reviews/` and stale ledger files. It keeps a transcript past `cleanupPeriodDays` only for a worktree a cleanup script removed with `agent_branch_records` on. That copy holds only the worktree's sessions whose transcripts still exist at removal. `docs/agent-branch-records.md` says no `transcript-analysis.py` command reads the archive. The code path a command takes with an explicit `--config-dir` was not run. Downstream: M2, M6, M8.
63. `[verified: code-review/SKILL.md:418, :421, :426, :428, :441]` The disposition challenge runs once dispositions are tagged, before any finding row lands. It challenges no row whose finding the enforcement-invariant rule or a loaded layer bars from DEFER, counting a finding as barred when unsure. At its no-verdict stop, a row the human does not decide keeps its disposition. A row the human decides at a challenge stop is logged ADDRESS when it is to be fixed, and otherwise as the contradiction route logs a human keep. Downstream: M2, M3, M7.
64. `[verified: claude/.claude/hooks/require-code-review.sh:168-199]` `require-code-review.sh` logs the ledger as present when any row names the session, in a compliance log that never affects the gate's decision. Downstream: M2.
65. `[engineer-verified: "Add file to the plan"]` anchors: root. The `TEST_FILES` entry in `claude/.claude/scripts/tests/test_transcript_package_module_prefixes.py` stays in this plan's scope, because the full `select-tests.py` run fails without it. The label chooses no wording for the entry. Downstream: **Critical files**, **Verification** 1.

## Critical files

**One `code-writer` dispatch (M9).** The dispatch runs only checks its charter allows: each touched test file by path, one control by id, `test_code_file_size.py`, `wc -l` and `git` reads (row61). The parent runs `select-tests.py`, ShellCheck and ruff after the return (Verification 2). The brief carries Verification 1's fail and pass lists. It states that this change alters the behavior the failing tests pin, so a red test there is the expected state, not one to edit green. Its steps, in order:
1. Write the test edits below, the dedup-key tables included.
2. Run Verification 1 against the unchanged production and doc files.
3. Only then edit the library, the script, the two readers, both `SKILL.md` files, the docs, the decision record and `CHANGELOG.md`, writing the record's date as the ISO date it writes it.
4. Run Verification 2's dispatch half: each touched test file again, then the seeded grep control.
5. Finish the self-review and its fixes.
6. As the last acts, after the self-review's final edit, set the ceiling of every exception-table file it changed to that file's final `wc -l` count, then run Verification 3 and 4.
7. Return the test ids that failed in the red run, the grep control's result with the seed and after the restore, and the final line counts of `_review-ledger-lib.sh`, `review-ledger.sh` and `code-review/SKILL.md`.

Production, docs and records:
- `claude-skills/skills/code-review/SKILL.md`: `:441` and the paragraph after `:448` (M7).
- `claude-skills/skills/subagent-delegation/SKILL.md`: `:215` (M7).
- `claude/.claude/scripts/_review-ledger-lib.sh` (M4).
- `claude/.claude/scripts/review-ledger.sh` (M4).
- `claude/.claude/scripts/transcript_analysis/author_outcome.py` (M5).
- `claude/.claude/scripts/transcript_analysis/ledger_dispositions.py` (M5).
- `docs/scripts.md` (M5, M8).
- `docs/transcript-analysis.md` (M5).
- `docs/design-decisions/review-ledger-stop-records.md` (new, M8).
- `CHANGELOG.md` (M8).
- `code-file-size-exceptions.toml`: the ceilings of `test_review_ledger_script.py` (`:217`), `_review-ledger-lib.sh` (`:232`), `test_author_outcome.py` (`:273`) and `test_review_ledger_lib.py` (`:348`).

Tests:
- `claude/.claude/scripts/tests/test_review_ledger_lib.py`:
  - the helper at `:308` calls `_review_ledger_validate_non_finding` with the disposition, and the CONSULT tests keep their assertions;
  - `_review_ledger_validate_non_finding` accepts STOP with a rationale and no finding or source, and rejects it with a finding, a source or an empty rationale;
  - it rejects CLEAN with a finding, a rationale or a source, each asserting the message the script prints today;
  - `_review_ledger_validate_stop` rejects:
    - STOP without `--stop`;
    - an unlisted id, with stderr naming every id the sourced array holds;
    - `--stop` on CLEAN, CONSULT and a carry;
    - `--stop` on a `plan-architect` SETTLED, with stderr carrying both clauses of the conditional message;
    - `--architect-matched` with a value other than `yes`, `no` or `neither`, and `--architect-matched` without `--stop`;
  - `_review_ledger_validate_stop` accepts:
    - `--stop` on ADDRESS, DEFER and an engineer SETTLED, and ADDRESS without it;
    - each of the three `--architect-matched` values with `--stop`, on ADDRESS and on STOP;
  - the seven CONSULT cases of `_review_ledger_validate_flags` (`:195-206`) run for STOP too, with the disposition in each expected fragment;
  - `_review_ledger_validate_lanes` rejects STOP with `--reviewer` or `--relog` and accepts it bare;
  - the trend over a round-1 ADDRESS row and a round-2 STOP and CONSULT pair prints `round 1: 1`;
  - an import of `author_outcome` and `ledger_dispositions` from `transcript_analysis`, for a new class `TestKindsTakingNoFindingAreSkippedByTheReaders`. The class takes the kinds `--help`'s `--disposition` list names, checks them against the disposition rejection message, and keeps those that M4's predicate for the kinds that take no finding, `_review_ledger_takes_no_finding`, accepts. It asserts:
    - `--trend` and `author_outcome._round_blocks` skip each kept kind except CLEAN, which both show as a round;
    - `ledger_dispositions._tally_file` counts none of the kept kinds as a terminal, unknown or id-less row;
    - each of those three readers still counts a kind that takes a finding;
  - `_STOP_ACCEPTED_BY_KIND`, which maps each kind the `--disposition` list names to whether `_review_ledger_validate_stop` accepts a listed `--stop` on it, for a new class `TestStopFlagAcceptanceIsDecidedForEveryKind`. Reading the kinds through the same usage helper as the class above, it asserts:
    - the map's kinds equal the usage list's, so a kind added or removed fails until the map follows;
    - each kind's result from `_review_ledger_validate_stop`, called with `--decided-by engineer` and a listed id, matches its map entry;
  - a ledger holding a STOP row, and a DEFER and an engineer SETTLED row both carrying `stop` and `architect_matched`, renders the same digest as the two decision rows without those fields, and the digest names neither value;
  - `_row()` (`:616-626`) gains `stop` and `architect_matched` at schema 7, and `_RETIRER_KEY_FIELD_CHANGES` (`:1983`) gains a differing value for each;
  - the pins at `:264`, `:1312` and `:1441` name STOP.
- `claude/.claude/hooks/tests/test_review_ledger_script.py`:
  - `_DEDUP_KEY_CHANGES` (`:3052`) gains a differing `stop` and `architect_matched`, so the key-set test at `:3190` and the per-field cases at `:3198` and `:3338` cover both fields;
  - a STOP append lands one row with `disposition` `STOP`, its `stop` and `rationale`, `finding` `""`, `source` `"n/a"`, `site_hash` `""`, `reviewers` `[]` and `schema_version` 7;
  - an ADDRESS append with `--stop` stores it, `--stop ''` is rejected as an empty value, and an unlisted `--stop` exits 2 with stderr listing the ids;
  - a `--decided-by plan-architect` SETTLED append with a listed `--stop`, and a STOP append without `--stop`, each exits 2 with the library's message for that rule and writes no row;
  - a STOP append with `--architect-matched no` stores `architect_matched` `no`, and `--architect-matched ''` is rejected as an empty value;
  - a trailing `--stop`, and a trailing `--architect-matched`, each exits 2 with `<flag> requires a value` and writes no row, as the `--reviewer` case at `:2953` does;
  - a repeated identical STOP append lands once;
  - over a ledger holding a STOP row appended with `--architect-matched yes` and a DEFER row appended with `--stop` and `--architect-matched no`, bare `show` and `show --out` each print both rows with those `stop` and `architect_matched` values, and the file equals bare `show`'s stdout, so a `--out` write that drops a STOP row or either field fails;
  - `test_show_counts_the_verdicts_round_in_max_round` (`:1548`) runs for CONSULT and STOP;
  - `--help` states STOP's shape, the `--stop` rules and that `--architect-matched` needs `--stop`;
  - pins that follow: the built-row shape and envelope (`:170-176`, `:351-370`) with `"stop": ""` and then `"architect_matched": ""` after `site_hash` and schema 7, schema 7 at `:983`, `:1002`, `:1546` and `:3889`, the disposition message at `:920`, and the lane phrases at `:2185` and `:2984`.
- `claude/.claude/scripts/tests/test_author_outcome.py`: the two round-cap tests at `:697-714` run for CONSULT and STOP.
- `claude/.claude/scripts/tests/test_transcript_ledger_dispositions.py`: STOP joins the parametrize at `:312`, whose test name then covers every row that takes no finding. The left-out parametrize at `:426-436` gains no STOP case, because `_reduce_row` leaves a row out under `ref` before it reads the disposition (`ledger_dispositions.py:100-110`).
- `claude/.claude/scripts/tests/test_transcript_package_module_prefixes.py`: `TEST_FILES` (`:67`) gains `test_review_ledger_lib.py` as its last entry. That file imports `author_outcome` and `ledger_dispositions` from `transcript_analysis`, as its bullet above lists, and loads no shim copy. Without the entry, `test_loader_free_package_importing_test_files_are_in_test_files` fails.
- `claude-skills/skills/tests/test_review_ledger_wiring.py`:
  - a class asserting, as sets, that the sourced `_REVIEW_LEDGER_STOP_RULES` equals the `DISPOSITION_RULE` anchor names in `code-review/SKILL.md` plus the backticked `code-review-…` ids in the pinned id list below, with a non-empty guard on each side;
  - `_REVIEW_LEDGER_PROSE_CONTROLS` pins, each in § "Review-narrative ledger":
    - `--carry-forward --stop '<rule id>' --architect-matched yes|no|neither --defer-criterion`;
    - `--disposition STOP --stop '<rule id>' --rationale '<the option chosen>' --round <N>`;
    - the finding-row trigger, "Once the engineer answers a blocking stop-and-ask, or the no-in-repo-file stop above, the ADDRESS, DEFER or SETTLED row their answer appends about a finding passes `--stop '<rule id>'`.";
    - the file-or-round trigger, from "A stop about a file or the round, such as Step 1.5's out-of-scope-file stop and the round-cap consult's stops, appends" through the STOP template's opening words up to `--disposition STOP`;
    - "instead, even in a round its answer ends.";
    - the architect-match sentence, from "At the round-cap consult's stop over a verdict the orchestrator disagrees with" through "and `--architect-matched neither` otherwise.";
    - the recovery clause alone, "and neither does a gate-denial recovery row.", not the first clause of its sentence, which M7 leaves free to lose;
    - the run from "So does a stop after which no new row records the engineer's answer" through "A landed row is never appended again to carry `--stop`.";
    - "A rejected `--stop` or `--architect-matched` is corrected as the script's message says, or both are dropped, and never becomes a stop.";
    - "A STOP append that still fails after one retry is reported, never a stop.";
    - "Neither a stop that relays a failure nor a stop after a `/ready-for-review` step-4 consult is logged.";
    - the id list as one whitespace-collapsed run, from its lead-in "The rule id is the first of these that applies:" through its four bullets, in order, to the opening words "If the review is clean" of the paragraph after it, held in one constant the class above also reads, so a bullet added at either end fails it;
  - the pin at `:242` reads "CLEAN, CONSULT and STOP take no lanes";
  - a test asserting `docs/scripts.md`, whitespace-collapsed, carries exactly once the sentence "A later PR that removes a stop corroborates each record it relies on against the engineer's answer in the transcript, or a keep's record against the quoted engineer SETTLED row that logs that keep, never against STOP counts or `architect_matched` alone." The module docstring names doc bodies beside skill and agent bodies.
- `claude-skills/skills/tests/_skill_md_helpers.py`: gains `_DISPOSITION_RULE_ANCHOR_RE`, moved from `test_skills.py:697`.
- `claude-skills/skills/tests/test_skills.py`: imports `_DISPOSITION_RULE_ANCHOR_RE` in place of its own copy.
- `claude-skills/skills/tests/test_plan_architect_routing_contracts.py`: the `subagent-delegation-halt-dispatch` phrase (`:167-168`) follows M7's edit.

Reuse:
- `_lib_list_contains` (`claude/.claude/hooks/_lib.sh:5109`);
- in the wiring test, `_review_ledger_block_delimiters`'s sourcing pattern, `_heading_section_text` and `_CODE_REVIEW_SKILL_PATH`;
- `_call` and `_write_ledger` in `test_review_ledger_lib.py`;
- `REPO_ROOT` from `helpers` in the wiring test;
- `_run`, `_append_args`, `_seed_session`, `_ledger_path`, `_ledger_rows` and the `git_repo` fixture in `test_review_ledger_script.py`;
- `_ledger_row` and `_entries` in `test_author_outcome.py`;
- `_row` and the `ledger` fixture in `test_transcript_ledger_dispositions.py`.

Checked and unchanged:
- `claude/.claude/agents/review-orchestrator.md`: item 8 already names a stop's rule, and the dispatcher's inline round logs it (row16).
- `.claude/skills/code-review-claude-config/SKILL.md`: its stop logs its keep through the base rule, the layer id covers it (row3), and it is a pilot span (row20).
- `claude/.claude/hooks/enforce-marker-script-shape.sh` and `docs/hooks.md`: no new predicate and no recorded allowance (row15, row51, **Out of scope**). `docs/hooks.md`'s sentence that one token covers every row recording an engineer's own words stays true while M2's unpinned rule that a STOP rationale never holds them stands. Its sentence about a subagent that relays an engineer's answer stays as it is (row59, **Out of scope**).
- `claude/.claude/hooks/announce-branch-review-history.sh`, `claude/.claude/hooks/tests/test_announce_branch_review_history.py` and `docs/hooks.md`'s entry for the hook (row52, row56, row57):
  - The engineer chose documenting the history-file exposure over filtering it, so the hook's file keeps every row `show --out` writes, STOP rows and both new fields included, and the hook adds no filter (row57).
  - Its context line, that the file holds the rows `show` prints, stays true.
  - Its `--trend` series leaves out STOP rows through M4's `--trend` change, which lives in the library, not the hook.
  - Its tests read only each line's `finding` and the series, so neither new field nor a STOP row changes what they assert.
- `code-review/SKILL.md:327` and `:388`: their counts read a `show --out` copy, which now holds STOP rows and `architect_matched`, and neither counts a STOP row or reads that field (row56).
- `claude/.claude/hooks/session-marker-dashboard.sh` (row6).
- `claude/.claude/scripts/transcript_analysis/review_ledger.py` and `test_transcript_review_ledger.py`: the reader returns rows of any disposition.
- `claude/.claude/scripts/transcript_analysis/ledger_rounds.py`: it reads the pr-cost ledger, not this one.
- `test_code_review_disposition_rules.py` and `test_code_review_challenge_and_round_cap.py`: no block text changes (row20).
- `docs/design-decisions/branch-scoped-review-ledger.md` and `docs/design-decisions/settled-site-findings-take-the-contradiction-consult.md`: no claim in either becomes false.

Projected diff: about 770 lines (additions plus deletions), or about 830 when M4's fallback moves two helpers, most of them in the two ledger test files (about 320), the library and script (about 160, or about 220 with that move), the decision record (about 120) and the wiring test (about 80).

## Verification

1. Red first, inside the dispatch. With the test edits and the dedup-key tables written and no other file edited, run `scripts/venv-run.sh pytest <path>` once for each `test_*.py` file **Critical files** lists under Tests, at the path it gives. The near-full `select-tests.py` run is the parent's, in Verification 2, because the dispatch's charter allows a touched test file and not the full suite (row61).
   - These fail: every new behavior test, every pin that follows, `test_the_dedup_key_field_tables_name_every_field_of_a_row_the_append_writes`, and the `stop` and `architect_matched` cases of `test_a_row_differing_in_a_key_field_is_a_new_row`.
   - These pass, because they guard behavior the change keeps: the lib file's mirrored fixture and table checks and its new `TestCheckNotRetired` cases, the new cases of `test_a_retirer_differing_in_a_dedup_key_field_is_not_a_retry`, the render test over a STOP row and decision rows carrying both fields, and the three cases of `TestKindsTakingNoFindingAreSkippedByTheReaders` that a reader still counts a kind that takes a finding. The retry check already compares every field it does not exclude, `render` already builds from named fields, and no row carries `architect_matched` before the change.
   - `test_transcript_package_module_prefixes.py` passes in full, because it guards test-file structure that no production edit alters. Step 1 writes the `TEST_FILES` entry beside the import that needs it, and every package attribute `TestKindsTakingNoFindingAreSkippedByTheReaders` reads exists before any production edit.
   - The dispatch returns the failing test ids. Any other failure, or a listed failure that passes, is a defect in the test edits, or pre-existing drift if it also fails at the merge-base.
2. Green, after the production and doc edits. Inside the dispatch:
   - Each touched test file passes, the new `show` and `show --out` case included, so no filter entered `show --out` (row56, row57).
   - Two untouched controls stay green:
     - `TestRoundCapVerdictSkillParity::test_the_grep_literal_the_skill_names_is_a_substring_of_a_shown_noise_row`, for the placement of both new fields (row12);
     - `TestReviewLedgerAuthoringEffortLiteral::test_authoring_effort_literal_matches_code_writer_frontmatter` (row13).
   - The grep control is seeded once: build `stop` between `disposition` and `rationale`, confirm the control fails, restore the build, and re-run the control, which passes.

   In the parent, after the return:
   - `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py` passes, and selects `claude/.claude/tests/test_code_file_size.py` for the toml change (row55).
   - `scripts/list-shell-files.sh | xargs -0 scripts/venv-run.sh shellcheck` is clean, and `scripts/venv-run.sh ruff check claude/.claude/ claude-skills/ plugins/ evals/` is clean.
3. Sizes and spans:
   - `wc -l claude-skills/skills/code-review/SKILL.md` prints 550, exactly the cap, from M7's twelve added lines, so the file has no line to spare (M7, G2).
   - `wc -l claude/.claude/scripts/review-ledger.sh` prints at most 1000, with about 991 to 996 expected (row43).
   - `test_code_file_size.py` passes with each changed exception row at its file's count.
   - The hunk headers of `git diff -U0 HEAD -- claude-skills/skills/code-review/SKILL.md` name only line 441 and the lines inserted after line 448 (row20).
4. Stale wording: `git grep -n -e "CLEAN and CONSULT" -e "CLEAN, or CONSULT" -e "other than a CONSULT row" -e "one row per finding disposition" -e "finding-disposition event" -e "_review_ledger_validate_consult" -e "_review_ledger_is_consult_verdict" -e "_review_ledger_is_criterion" -e "CONSULT rows are left out" -e "CONSULT and carry rows" -e "CONSULT. and carry rows" -e "CONSULT. rows are neither" -- claude/ claude-skills/ docs/scripts.md docs/transcript-analysis.md` prints nothing. The last four patterns match M5's sites at `docs/scripts.md:252`, `ledger_dispositions.py:54` and `docs/transcript-analysis.md:1989` and `:2067` today. The CONSULT sentences at `author_outcome.py:249` and `docs/transcript-analysis.md:2127` stay true beside the STOP clause M5 adds, so no pattern checks them. Records under `docs/design-decisions/` and past `CHANGELOG.md` entries keep their wording by design.
5. The PR body carries:
   - The evidence limits. This branch's own review rounds run the stow checkout's skill and script, a clone separate from this worktree's repository, and a pull in that clone makes the change live (G4). No eval covers stop logging, so the tests are the evidence. Nothing reads the records until a later PR's query.
   - No figure from any ledger (G1).
   - The revert unit: every file under **Critical files**, reverted in one commit. A revert leaves STOP rows and `stop` and `architect_matched` fields in existing ledgers, and three reverted readers mishandle them until those files are swept (row21):
     - The two transcript-analysis readers count it as an unknown disposition and as a round row, which skews only their figures.
     - `--trend` counts a round holding only STOP and CONSULT rows, such as one a re-plan answer ended, as `clean`. `announce-branch-review-history.sh` hands that series to every `plan-architect` dispatch as a decision input.

     No row needs a migration.
   - The design's provenance: the architect's advice and Fable's review, delegated by the engineer (row25 to row29), and the architect-match field's shape (row40). The engineer's own choices are row30, row32, row35 to row39, row44, row50, row51, row57, which supersedes row53, and row59.
6. Review gates:
   - `/plan-review` on this plan before any code edit.
   - `/code-review` on the staged diff, with `skill-management:skill-review` for both `SKILL.md` files, which `require-skill-review.sh` enforces.
   - `/ready-for-review` before the push.
   - No hook, agent, rule, plugin or `config-keys.psv` file changes, so `claude-hook-review`, `/agent-review`, `ai-instruction-and-memory-files` and `plugin-semver` do not apply. The edits under `claude/.claude/hooks/tests/` are tests.

## Out of scope

- A tally across branches or a rerunnable analysis tool. The session, the architect and Fable advised deferring it until stop rows exist to count, and the engineer did not object (row34). The Context also reports, from a handoff, the engineer's doubt about such a tool, which no answer this session confirms (row60).
- A general recommended-option field on stop rows, beyond M6's architect-match field, and a rule that every stop states a recommendation (M6, row19, row27).
- Stops other skills raise, such as `/plan-review`'s `plan-review-fix-or-ask` stop and `/ready-for-review`'s own halts. The goal names `/code-review`'s stops. A stop after `/ready-for-review`'s step-4 round-cap consult is one of these, because that consult logs no CONSULT row and runs in no `/code-review` round (row46).
- Stops that relay a script, gate or tool failure (row1). They ask no routing question, and the ledger can be what is failing.
- Barring subagents from STOP rows, `--stop` and `--architect-matched` in `enforce-marker-script-shape.sh`, or recording that they stay allowed there or in `docs/hooks.md`. No gate reads them. The engineer chose documenting who can write them and requiring a later PR to corroborate before it removes a stop (row51), which `docs/scripts.md` and the decision record carry (M6, M8).
- Scoping `docs/hooks.md:505`'s sentence that a subagent that relays an engineer's answer is denied once and the main session logs the row. The sentence sits in the `--engineer-quote` predicate's bullet, and read broadly it was already inexact before this change, because a non-roster subagent may log the plain ADDRESS row a fix answer at a challenge-flip stop appends (`code-review/SKILL.md:428`, row15). STOP rows, `--stop` and `--architect-matched` widen the same broad reading. A follow-up change narrows it, for example to "relays an engineer's quoted answer" (row59).
- Library checks that pair `code-review-defer-invariant` with `--enforcement-invariant` or `--carry-forward`. Under M2's correction-or-drop rule a rejection there ends in a dropped `--stop`, so it would not stop an invariant keep logged with `--carry-forward`. ADDRESS, DEFER and STOP rows have no flag to check the id against. The decision record calls the id advisory (M6).
- Accepted residual: STOP rows and `architect_matched` reach later `plan-architect` dispatches on the branch through the history files, so agreement recorded after a branch's first `architect_matched` row may be anchored on an earlier record. The engineer chose documenting this over filtering it (row57), and the decision record states the timing limit a later PR reads by (M8).
- Skill text that treats a retired-ref rejection of a retry across the schema-7 upgrade as landed. The window needs a pull between a landed append and its retry, and the rejection names the landed row (row48).
- A field that tells an engineer's reopen from a later consult's ADDRESS of a repeat (row17). The quality query over-counts overturns instead (M6).
- Splitting `_review-ledger-lib.sh`, whose exception row is split pending.
- Moving `TestKindsTakingNoFindingAreSkippedByTheReaders` from `test_review_ledger_lib.py`, with the `TEST_FILES` entry following it, into a `tests/test_transcript_analysis_<invariant>.py` file, where `.claude/rules/transcript-analysis-tests.md` puts "an invariant several modules share". It is a candidate follow-up, because one of the class's three readers is the ledger library's `--trend`, which no arm of that rule names.
- Any change to a `DISPOSITION_RULE` block or a challenge-pilot span (row20).
- Accepted residual: two stops of one id in one round count as one stop (M6).
- Accepted residual: a ledger file idle 30 days is swept, and survives only in the archive when `agent_branch_records` is on (row21).
- Accepted residual: no per-stop baseline exists from before this change or PR 1a.
- Accepted residual: a ref-less retry that straddles the schema-7 upgrade lands a second row, as one across schema 5 already does. A noise CONSULT repeated across it then counts once too often, which changes no stop, because a repeat already brings the count to two. A straddling retry that names a `--ref` is rejected as no longer live, a blocking stop under `:453` for a row that landed (row48).
- Accepted residual: the orchestrator scores `architect_matched` while holding the other side, possibly from a `HALT:` entry's account of the return (row47). The decision record states it as part of the field's selection bias, and readers group it by stop id and never pool it (M6, M8).
