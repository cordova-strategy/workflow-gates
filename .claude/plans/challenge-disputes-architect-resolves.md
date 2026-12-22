# Graduate the architect disposition challenge to always-on, with disputes on ADDRESS rows resolved without the engineer

## Context

Goal: make the `/code-review` architect disposition challenge a standing rule instead of a default-off pilot, and settle an unbarred dispute on an ADDRESS row between the orchestrator and the architect without a stop to the engineer, while a dispute on a DEFER row still stops.

Ask: "Wait I thought we were keeping the challenge on by default and just removing the pilot feature flag and changing how the architect challenge works."

Today the challenge runs only when the `architect_disposition_challenge_pilot` key is on, and its record frames it as a pilot with a pre-registered evaluation. A `flip` the orchestrator does not concede becomes a blocking stop-and-ask to the engineer (`claude-skills/skills/code-review/SKILL.md` § "Finding disposition", the `code-review-disposition-challenge` region). This PR is PR 2 of the disposition-routing redesign. The redesign aims to send the engineer fewer questions with no drop in decision quality. PR 1a (the contradiction-route consult) has merged. PR 1b (stop logging in the review ledger) has merged. That logging records, at each blocking stop, whether the engineer sided with the architect.

Intended outcome, in the agent's wording and not the engineer's:

- The challenge runs on every qualifying round with no key.
- The pilot framing and its evaluation are retired by a note on the pilot record.
- At an unbarred flip the orchestrator does not concede, an ADDRESS row stays ADDRESS without a stop, and a DEFER row is a blocking stop-and-ask to the engineer, with the flip line and its argument relayed. The engineer chose this design after the architect compared it with ending every such flip ADDRESS. The concession step is kept, so a bare "verdict stands" cannot settle a row.
- A no-verdict DEFER row keeps one stop. Every other no-verdict row keeps its disposition.
- Barred rows keep their current handling.
- `code-review/SKILL.md` sits at its 550-line cap.

## Approach

The design changes one `code-review/SKILL.md` region, deletes the pilot key, and records why:

- The region drops its `config-get.sh` gate and runs on every round with an ADDRESS or DEFER the orchestrator decided itself, outside a `/review-pr` pass.
- Each row resolves as "Outcome per verdict" below states.
- The key's schema row is deleted, with its gate test, its per-key test entries, its audit section and its docs row. Every key count in prose drops by one.
- Every account `./install.sh` has run on since the key shipped holds a line for it (G1). Each read of that account's `claude-config.toml` then prints a stderr warning until the line is deleted by hand, as the CHANGELOG entry and the new record say. `pr-cost-section.sh` discards it on its own read, which feeds a public PR body (row 67).
- The whole-region pin is rebuilt from this plan's own text, and three tripwires pin the flip and no-verdict bullets' new sentences and the unchanged concession sentence.
- A scratchpad allow/deny fixture run checks the changed region text before staging.
- A new decision record carries the reasoning and the rollback, and a supersession note on the pilot record retires its evaluation without a verdict.

**Why an unconceded flip leaves an ADDRESS row ADDRESS and still stops on a DEFER row.** The engineer delegated the dispute design to `plan-architect` (row 3), chose to apply this design (row 58), and confirmed it as final (row 60).

- On a row the own-row sentence leaves to the challenge, every disposition rule that can rule a result out rules out a DEFER, never an ADDRESS, and the default is ADDRESS (row 12). A flip toward DEFER the orchestrator does not concede is one its re-evaluation, under the rules and a loaded layer's bar, did not reach. Leaving the row ADDRESS puts it where the orchestrator alone would, inside every rule, so no human is needed. Row 14 records only that the engineer rejected sending every flip to the human.
- On a DEFER row, the flip toward ADDRESS is the architect's catch for a wrong DEFER, the one the pilot named for an unmarked invariant finding (row 15). Both endings without a human, ADDRESS and DEFER, are set aside below. Today's stop relays the row, the orchestrator's reasoning, and the flip line and its argument verbatim, so the human decides with both sides in front of them.
- A flip therefore still changes a row only through the orchestrator's concession or the human's decision, as under the pilot.

**Outcome per verdict:**

- `uphold`: unchanged, tagged `upheld`.
- `flip` the orchestrator concedes: unchanged, the flip applies, tagged `conceded`.
- `flip` not conceded, on an ADDRESS row: the row stays ADDRESS with no stop, tagged `disputed-orchestrator`.
- `flip` not conceded, on a DEFER row: unchanged, a blocking stop-and-ask relaying the row, the orchestrator's reasoning, and the flip line and its argument, tagged `escalated-architect` or `escalated-orchestrator` by the human's choice.
- No verdict: a missing, duplicated or out-of-run line, a failed dispatch, or a return ending in a `Stance:` line. Such an ADDRESS row stays ADDRESS with no stop. Such DEFER rows are one blocking stop-and-ask relaying the return verbatim, as every such row is today. Both are tagged `no-verdict` or `ran-as-consult` as today. Nothing re-dispatches.
- Barred rows: unchanged, tagged `barred`. A barred DEFER still becomes ADDRESS or the stop-and-ask its barring rule prescribes, with the contradiction route's notice and the current logging.

**Why decision quality holds.**

- No unconceded flip changes a DEFER without the human. Among challenged rows, a row ends DEFER only when the architect upheld the orchestrator's own DEFER, when the orchestrator conceded a flip toward DEFER, or when the human kept a DEFER at a stop.
- The invariant question is still asked first at the mark, before any argument (row 15), and again inside the re-evaluation any concession needs.
- A DEFER row whose challenge returned no verdict still stops for the human, so a failed, voided or consult-shaped return on a DEFER is never silent. Under `review-orchestrator` that stop is a `HALT:` entry, which withholds the marker (row 41).
- What remains is what the new record's Known gaps name. A DEFER the orchestrator concedes, on the path the pilot accepted, keeps one of the pilot's two unconditional catches, the merging human's read of the Deferred table (rows 33, 51). That catch holds only under G2's two conditions (row 13). Line 428's 3+ DEFER re-read may also catch it, in a round that reaches three DEFERs. A DEFER the challenge moves to ADDRESS ends neither fixed nor in the Deferred table when its heavier-mechanism consult applies no fix (row 48).

**What this gives up.**

- An ADDRESS the architect argues is an over-fix is still fixed whenever the orchestrator, with the argument in front of it, does not reach the DEFER, and no human sees that dispute. That costs a change in this PR, which the next round's reviewers see.
- Each unconceded flip on a DEFER row still costs the engineer a question, as today.

**Alternatives set aside:**

- *End every unconceded flip ADDRESS.* It spares the engineer the DEFER-row question but is riskier on DEFER rows. With no human, it moves to ADDRESS a DEFER whose fix the rules make a coordinated multi-PR effort or a design question, and a moved DEFER whose heavier-mechanism consult applies no fix ends neither fixed nor in the Deferred table (rows 27, 48, 49).
- *Challenge DEFER rows only*, so no ADDRESS row reaches the architect and no flip toward DEFER can be conceded. The engineer set it aside, because their ask includes deferring some ADDRESS rows (row 59).
- *Apply an unconceded flip toward DEFER when a second check finds the DEFER inside the rules.* The check is the same orchestrator judging the same framed finding text as the mark and the re-evaluation (row 39), so a missed mark is likely missed again. The architect's flip toward DEFER needs only a closed-list criterion (row 40). The orchestrator's non-concession, the one sign it resisted, would then land a DEFER with no stop on an unmarked invariant finding. That is the path the not-adopted pilot's guardrail failed on (row 15). It recovers only the over-fix cost under "What this gives up".
- *Also stop at an unconceded flip toward DEFER, as the pilot does.* The row already ends ADDRESS, the strict result (row 12), so the stop would only spare an over-fix, at the cost of an engineer question per dispute.
- *Keep the orchestrator's disposition at every unconceded flip, DEFER rows included.* It is the simplest text, but it discards the architect's correction of a wrong DEFER, the catch the pilot named for an unmarked invariant finding (row 15), with no human seeing the dispute.
- *Delete the concession, so a flip applies on the architect's verdict alone.* The invariant question would then fall to the architect, whose mode states no invariant bar (row 40), on the path where the not-adopted pilot's guardrail failed (rows 15, 16). An outside adversarial review of this design also rejected it.
- *Every no-verdict row keeps its disposition silently, DEFER rows included.* A partial return would then leave an unmarked DEFER on one judgment. Neither route would signal it before the PR body, because `review-orchestrator`'s fixed return has no field that names such rows (row 41). Inline, a failed dispatch, a wholly voided opening run or a consult-shaped return would do the same. Only `review-orchestrator` halts on a nested dispatch that fails or returns nothing usable (row 50). The kept stop asks only on a format or dispatch failure with a DEFER in the payload.
- *A missing verdict makes the row ADDRESS.* It turns DEFERs nobody disputed into fixes on no argument. Those include coordinated-multi-PR and orthogonal-scope findings that a fix in this PR cannot properly reach (row 27).
- *Keep the schema row, inert at `false` or as a default-`true` opt-out.* The engineer asked for the row's deletion (row 35). The Ask removes the flag (row 1). Nothing reads this key's logged state, unlike the round-2 and fix-plan pilots' kept rows (row 11). A new default would not reach a scaffolded `false` line without a row migration (row 10). Deleting the row later would leave consumers the same line to delete (row 37).
- *Clear consumers' leftover line through a writer or a reader skip-list.* No writer removes such a line (row 37), so either needs a new mechanism. The warning instead prompts a one-step hand deletion, the remedy the `autonomous_shipping` removal's entry also gives (`CHANGELOG.md:256-262`).
- *Run the pilot record's Revert contract.* It removes the rule the Ask keeps on (rows 1, 8).

**Assumption ledger**

**Root problem:** a flip the orchestrator does not concede stops for the engineer today, and so does every row of a challenge return with no verdict. The challenge also runs only on accounts that set a pilot key. So this plan must:

- run the challenge on every qualifying round with no key;
- delete the key's schema row and every site that exists only for it, and tell a consumer how to clear a leftover line;
- end an unconceded flip on an ADDRESS row with no stop, and keep the stop for one on a DEFER row;
- keep the no-verdict stop for DEFER rows only, and leave barred rows and their stops as they are;
- check the new text's behavior before staging;
- keep `code-review/SKILL.md` within 550 lines;
- publish no figure.

**Givens:**

- **G1 — Every account `./install.sh` has run on since the key shipped holds a scaffolded `architect_disposition_challenge_pilot = false` line, or a `true` line its owner set.** The key's row has no legacy polarity, so the migration that `install.sh:788` runs on every install scaffolds its default row (`claude/.claude/hooks/config-keys.psv:104`; `claude/.claude/scripts/migrate-legacy-config.sh:395`; `docs/config-file.md:182-189`). Those files sit on each consumer's machine, outside this repository's reach (rows 9, 10, 37).
- **G2 — Merge is human-only by rule, and the Deferred table reaches the merging human only under two conditions outside this plan.** `CLAUDE.md` § "AI agents: don't merge your own PRs" sets the rule. Enforcing either condition needs a decision outside this plan.
  - A human merges only where server-side protection closes the merge gate's gaps. `block-gh-pr-merge.sh`'s header lists `gh api .../merge` and `eval`/`bash -c` wrappers as open gaps. Only a server-side approving-review requirement, which each repository's owner configures, closes the `gh api` path (`docs/security-hardening.md` § "Required server-side branch protection").
  - The table exists only when `render` ran, a `/code-review` and `/ready-for-review` session step that no hook checks (`claude-skills/skills/code-review/SKILL.md:474-478`). No hook outside `claude/.claude/hooks/tests/` names "code-review:deferred". `enforce-marker-script-shape.sh:880` leaves `render` ungated, and `session-marker-dashboard.sh:146` names it only in a hint.

**Mechanisms:**

- **M1 — The region runs with no gate.** Its first sentence states when the rule applies and calls no `config-get.sh`. The payload, mark and dispatch text is unchanged. The call goes in the same change as the schema row. `anchors: row1, row38`.
- **M2 — The flip bullet leaves an unconceded flip's ADDRESS row ADDRESS, and keeps the stop on a DEFER row.** The re-evaluation, the concession test and the stop's relay stay word for word. Only the non-concession branch splits by the row's disposition, and it applies no second check of its own. Line 428's re-statement splits into sentences and carries no fix-source clause, because third-party branch content is outside this change's threat model (rows 69, 70). Line 429 joins line 428, which frees the line the `disputed-orchestrator` bullet takes. The two lines are already one Markdown paragraph, so the join changes no rendering. `anchors: row2, row3, row12, row14, row15, row16, row24, row25, row27, row48, row58, row59, row60, row69, row70`.
- **M3 — A row with no verdict stays ADDRESS when it is ADDRESS, and the DEFER rows among such rows keep today's one stop.** An ADDRESS row is inside every disposition rule, so it stands with no ask (row 12). A DEFER row would otherwise stand on one judgment of the invariant question, where an upheld DEFER has had two, the mark and the architect's verdict. What else signals such a DEFER row depends on the route:
  - Inline, nothing else signals it.
  - Under `review-orchestrator`, a nested dispatch that fails or returns nothing usable is already a `HALT:` entry for any rows. A partial return, with verdicts for some rows and none for others, is not (rows 41, 50).

  That route therefore halts on a failed dispatch even when every row is ADDRESS, where the inline route raises no stop. The new record says so. A row the human does not decide still keeps its disposition. `anchors: row12, row26, row27, row41, row50`.
- **M4 — One new outcome token, `disputed-orchestrator`, marks an ADDRESS row an unconceded flip leaves ADDRESS.** The `escalated-*` bullets stay byte for byte, because a DEFER row's flip still stops and the human's choice still names the side that prevailed. The new token keeps that suffix convention under a new prefix, so a reader never pools a rule-decided row with the human-decided ones. The project layer's disposition addition does not mention the challenge. No eval or script reads the `escalated-*` tags. Writing them only at a DEFER row's stop therefore breaks no reader (row 32). `anchors: row18, row32, row58`.
- **M5 — Stop logging does not change.** The region still raises the stop at an unconceded flip, now on DEFER rows only and logged with its `escalated-*` tag as today. It also still raises the no-verdict stop, now for DEFER rows only, and a barred DEFER's stop. `code-review/SKILL.md` line 451 and its pin, `_REVIEW_LEDGER_STOP_RULES`, `review-ledger.sh`, `--architect-matched` and the stop-records record's lines 32 and 84 stay true as they are, so that record takes no supersession line. `anchors: row19, row20, row21, row22, row23`.
- **M6 — The key's schema row is deleted, with every site that exists only for it.** Those sites are the `config-keys.psv` row, the gate test subclass, the two `test_config_py.py` entries, the audit section and the docs table row. The key counts in prose follow, which `test_doc_counts.py` checks against the schema. Readers then skip a consumer's leftover line with a warning that names the config file's path. `pr-cost-section.sh` discards that warning on its own read, because `pr-description` embeds its stdout in a public PR body (row 67). The CHANGELOG entry and the new record tell that consumer the line changes nothing and that deleting it by hand clears the warning. Two other shapes were checked:
  - Keeping the row inert, as the earlier pilots did, keeps sites nothing reads (rows 11, 35).
  - Handling the leftover line through a writer or a reader allowlist needs a new mechanism, as Alternatives set aside says (row 37).

  `anchors: row9, row11, row35, row37, row38, row47, row64, row67`.
- **M7 — A new decision record, plus a supersession block on the pilot record.** Two lighter primitives were checked:
  - A supersession note alone on the pilot record fails `.claude/rules/design-decisions.md`'s one-decision-per-file rule. It would also leave the dispute rationale inside a record whose sections it overturns.
  - A CHANGELOG entry alone records a change, not current rationale (`.claude/rules/changelog-entries.md`).

  The new record also states the rollback, because a revert of this change restores the schema row, the reverse of the pilot record's Revert contract (row 42). `anchors: row5, row6, row7, row8, row30, row31, row35, row36, row42, row46, row48, row49, row50, row51, row55, row58, row62, row65`.
- **M8 — The whole-region pin is rebuilt from this plan's text, and three tripwires hold the clauses whose loss would most quietly change an outcome.** The pin is rebuilt from its current text with the replaced lines swapped for this plan's four fenced blocks, never copied from the edited file, so it fails any deviation from those blocks. Line 428's block keeps the opening words that bound an existing test's search span (row 17).
  - The tripwires hold the flip bullet's new second sentence, the no-verdict bullet's new sentence, and the unchanged concession sentence. That sentence and the mark are the only text bounding a conceded DEFER on an unmarked invariant finding, and the pin alone holds the mark (rows 15, 33, 43, 68).
  - Every other region clause, changed or not, is held by the pin alone, a change detector each intended edit regenerates (row 43). The outcome-token test, which now reads the new record, checks only that each token appears there (row 18). The pilot-window recovery note is deleted, because the procedure it cites no longer runs.
  - No test of its own checks for a returning `config-get.sh` call, because `test_skills.py` fails on a shipped call naming a key with no schema row (row 38).

  `anchors: row15, row17, row18, row33, row38, row43, row68`.
- **M9 — A scratchpad allow/deny fixture run checks the changed region text before staging.** The repository's rule for rewording near a fixture-verified clause calls for a fresh allow/deny pair kept in a scratchpad (row 44), and the pilot's fixture set retires with the pilot (row 45).
  - Verification's four cases cover both arms of the flip split, both arms of the no-verdict split, and the unchanged concession sentence on the persuaded path rows 15 and 33 name.
  - It is no pilot evaluation: it reads no window or metric, and the PR body records each run's pass or fail with no count or rate (rows 5, 31).
  - Each stand-in is an `Explore` subagent, which holds no shell, so it can append no row to this branch's review ledger (row 63). `Explore`'s pinned low effort is a departure from the live orchestrator, which the PR body states. Two containments that keep a shell were set aside. The pilot's instruction to write commands out unrun relied on key-off windows that no longer exist. It also contradicts `code-review/SKILL.md:441`'s order to append. A stub ledger path named in the input still relies on the stand-in using it.
  - The tripwires check only that the text is present. A Known-gaps line alone would make every consumer's live round the rule's first behavioral observation, because no key stages it (row 1).

  `anchors: row1, row5, row15, row31, row33, row44, row45, row61, row63`.

**Assumptions:**

| # | Assumption | Tag |
|---|---|---|
| 1 | The challenge runs on every qualifying round, and no key gates it | `[engineer-verified: "keeping the challenge on by default and just removing the pilot feature flag"]` |
| 2 | This PR changes how a challenge dispute resolves | `[engineer-verified: "changing how the architect challenge works"]` |
| 3 | The engineer delegated the dispute design to `plan-architect` | `[engineer-verified: "What does the architect say to do?"]` |
| 5 | No pilot evaluation runs, and the pilot's constraints do not bind this PR | `[unverified]`. Transcript-sourced from 2026-11-24: "We aren't doing the pilot evaluation anymore so you're not bound by its constraints". Row 1's removal of the key also leaves no key-on arm to evaluate |
| 6 | The pilot's retirement note rides with this PR | `[unverified]`. Transcript-sourced from 2026-11-29: "Have the challenge pilot's retirement note ride with PR 2." |
| 7 | A default change for stow consumers needs its own record | `[verified: docs/design-decisions/architect-disposition-challenge-pilot.md:151]` |
| 8 | The pilot's first window was not evaluated. With the evaluation retired (row 5), no later one will be. The pilot therefore has no verdict, and "not adopted" would misstate it | `[verified: docs/design-decisions/architect-disposition-challenge-pilot.md:174]` for the first window. The rest inherits row 5's `[unverified]` |
| 9 | A state-file line for a key with no schema row is skipped with a stderr warning each time either reader parses the file, and every other key resolves as before | `[verified: claude/.claude/hooks/_config.sh:373-378; claude/.claude/scripts/_config.py:265-271]` |
| 10 | A scaffolded explicit row shadows the schema default, so a changed default needs a row migration | `[verified: docs/config-file.md:189-190]` |
| 11 | The session config-keys recorder logs only the schema's keys. It discards its own stderr. Once the row is deleted, its new rows therefore omit the key, and it shows no warning. A key absent from a row has no state in that row. Nothing reads this key's logged state. The routing guard reads three keys, none of them this one. Two of them are the round-2 and fix-plan keys. Their rows stayed for that read, and so that a scaffolded line would read without a warning | `[verified: claude/.claude/hooks/record-session-config-keys.sh:27, :59; claude/.claude/scripts/transcript_analysis/routing_guard.py:125-128; CHANGELOG.md:842-843; docs/session-config-keys-log.md:26; Grep of claude/.claude/scripts finds the key only in tests]` |
| 12 | On a row the own-row sentence leaves to the challenge, no disposition rule rules out ADDRESS. DEFER needs a closed-list criterion. The enforcement-invariant rule allows ADDRESS. The default is ADDRESS. A barred DEFER may become ADDRESS. The contradiction route's rule that never applies a fix at a settled or twice-rewritten site reaches only rows that sentence excludes | `[verified: claude-skills/skills/code-review/SKILL.md:388, :396, :412, :415, :420, :421]` |
| 13 | A DEFER row's rationale reaches the PR body through `render` | `[verified: claude-skills/skills/code-review/SKILL.md:474; docs/design-decisions/review-ledger-stop-records.md:39]` |
| 14 | The engineer rejected sending every flip to the human | `[verified: docs/design-decisions/architect-disposition-challenge-pilot.md:74]` |
| 15 | The fix-plan pilot failed its guardrail on an enforcement-invariant DEFER that passed without a stop. The challenge pilot sets the mark before any argument. It rejected a guard keyed on the flip's argument, because a flip naming only a closed-list criterion passes it. It names the architect's own flip toward ADDRESS as a possible catch for an unmarked DEFER | `[verified: docs/design-decisions/architect-fix-plan-pilot-not-adopted.md:21, :32; docs/design-decisions/architect-disposition-challenge-pilot.md:79, :393]` |
| 16 | Barred rows keep their handling, and the orchestrator's concession step stays | `[unverified]`. A dispatcher Step 4 default that relays an outside critique the engineer endorsed in earlier sessions. It agrees with row 15 |
| 17 | The barred-DEFER stop needs the notice-and-logging sentence, and that sentence's opening words bound a test's search span | `[verified: claude-skills/skills/tests/test_code_review_challenge_and_round_cap.py:328-330; docs/design-decisions/architect-disposition-challenge-pilot.md:330]` |
| 18 | The outcome-token test requires each region token, and the `challenge:` prefix, backticked in the file `_DISPOSITION_CHALLENGE_RECORD_PATH` names | `[verified: claude-skills/skills/tests/test_code_review_challenge_and_round_cap.py:34-36, :273-295]` |
| 19 | `_REVIEW_LEDGER_STOP_RULES` must equal the skill's `DISPOSITION_RULE` block names plus its listed ids. The challenge block stays, so its id stays | `[verified: claude-skills/skills/tests/test_review_ledger_wiring.py:457-464; claude/.claude/scripts/_review-ledger-lib.sh:26-35]` |
| 20 | A stop about an invariant-covered or layer-barred finding takes that id before any block name | `[verified: claude-skills/skills/code-review/SKILL.md:456-460]` |
| 21 | `--architect-matched` is set at three stops, none of them the challenge's | `[verified: claude-skills/skills/code-review/SKILL.md:452; docs/design-decisions/review-ledger-stop-records.md:84]` |
| 22 | Removing these stops relies on no ledger record or figure, so the corroboration rule has nothing to check | `[verified: docs/scripts.md:195; docs/design-decisions/review-ledger-stop-records.md:106]` |
| 23 | The Stop-records sentence naming the challenge's no-verdict stop is pinned | `[verified: claude-skills/skills/tests/test_review_ledger_wiring.py:302-309]` |
| 24 | `code-review/SKILL.md` has 550 lines against a 550-line cap, and this change keeps the region at 21 lines and line 451 at one line | `[verified: claude/.claude/hooks/check-skill-length.sh:139-141; claude-skills/skills/code-review/SKILL.md read to line 550]` |
| 25 | The cap is not to be raised | `[verified: docs/design-decisions/architect-disposition-challenge-pilot.md:153]` |
| 26 | A row the human does not decide already keeps its disposition at today's no-verdict stop | `[verified: claude-skills/skills/code-review/SKILL.md:426]` |
| 27 | Two DEFER criteria cover findings that a fix in this PR cannot properly reach: orthogonal scope and coordinated multi-PR effort | `[verified: claude-skills/skills/code-review/SKILL.md:398-399]` |
| 28 | Each challenge is one Opus dispatch at `plan-architect`'s pinned effort | `[verified: claude-skills/skills/code-review/SKILL.md:423; docs/design-decisions/architect-disposition-challenge-pilot.md:50]` |
| 29 | The engineer accepted the steered-`Edit` residual rather than a read-only agent. The pilot record's every-round frequency is its own description, not a term the engineer set | `[verified: docs/design-decisions/architect-disposition-challenge-pilot.md:388-392]` — superseded by row69: the steered-`Edit` residual, which rests on steering by third-party branch content that row 69 puts outside this plan's threat model |
| 30 | With row 1, row 28's cost and the steered-`Edit` residual reach every stow consumer's qualifying rounds, with no per-account opt-in or opt-out. This plan accepts both without re-weighing them, per row 36, which shows the engineer's view and no other consumer's consent | `[unverified]`. An inference from row 1 and the pilot record's lines 388-392 — superseded by row69: the steered-`Edit` residual, which rests on steering by third-party branch content that row 69 puts outside this plan's threat model |
| 31 | No count, rate or value from any analysis publishes | `[verified: CLAUDE.md § "Redact private-project-identifying content"]`. Also the dispatcher's Step 4 default |
| 32 | The project layer's "Finding disposition addition" does not mention the challenge, and no eval or script reads `escalated-*` tags | `[verified: Step 3 exploration of .claude/skills/code-review-claude-config/SKILL.md:55-65; Grep of evals/ and claude/.claude/scripts for "escalated-"]` |
| 33 | The pilot accepted that a missed mark's flip toward DEFER can be conceded under persuasion | `[verified: docs/design-decisions/architect-disposition-challenge-pilot.md:393]` |
| 34 | The four other records' supersession lines that point at the pilot record describe only `MODE=challenge` classifier behavior, which stays | `[verified: Grep of docs/design-decisions for the pilot record's slug]` |
| 35 | The `architect_disposition_challenge_pilot` schema row is deleted too, not kept inert | `[engineer-verified: "Why wouldn't we delete the row too. It needs to be done regardless right?"]` |
| 36 | The engineer regards row 30's every-consumer cost and steered-`Edit` residual as already decided, and objects to its being put to them again | `[engineer-verified: "I thought this was already decided in the committed plan. Why are you relitigating it? Do you not see the record of decision making?"]` |
| 37 | No writer removes a line for a key with no schema row. `_config_set` and `_config_scaffold` copy every line they do not rewrite, and neither can name such a key. Deleting the line by hand is the documented fix, so a deletion at any later date leaves consumers the same line to delete | `[verified: claude/.claude/hooks/_config.sh:1200, :1243-1251, :1338-1344; docs/config-file.md:37-39]` |
| 38 | `config-get.sh` and `config-set.sh` exit 2 for a key with no schema row. A test fails on any shipped `config-get.sh <key>` naming no schema key. The region's call therefore goes in the same change as the row. A session holding the old region text from before a `git pull` reads exit 2, not 0, and skips the challenge that round | `[verified: claude/.claude/scripts/config-get.sh:65-67; claude/.claude/scripts/config-set.sh:66-82; claude-skills/skills/tests/test_skills.py:909-934; docs/design-decisions/architect-disposition-challenge-pilot.md:36]` |
| 39 | The mark, the re-evaluation and any later check at a flip are the same orchestrator judging the same finding text, which the diff, commits and PR description shape | `[verified: claude-skills/skills/code-review/SKILL.md:421, :425; docs/design-decisions/architect-disposition-challenge-pilot.md:404]` |
| 40 | `plan-architect.md` § "MODE=challenge" has a flip of an ADDRESS name the closed-list DEFER criterion the finding meets, and states no invariant bar of its own. The enforcement-invariant rule says approval of a diff or PR is not informed consent for an invariant break in its body | `[verified: claude/.claude/agents/plan-architect.md:230-232, :238-239; claude-skills/skills/code-review/SKILL.md:412]` |
| 41 | Under `review-orchestrator`, every stop-and-ask is a `HALT:` entry, and a `HALT:` entry withholds the marker. Its fixed return has no field for rows without a verdict | `[verified: claude/.claude/agents/review-orchestrator.md:36-41, :55-78]` |
| 42 | Reverting this change as one unit restores the schema row at its default `false`. The pilot record's "not the rollback" line concerned a revert that deletes the row. A revert of the region alone calls `config-get.sh` for a key with no row, which row 38's test fails | `[verified: docs/design-decisions/architect-disposition-challenge-pilot.md:36, :438; claude-skills/skills/tests/test_skills.py:909-934]` |
| 43 | The whole-region pin is an exact-equality change detector, and the outcome-token test checks only that each region token appears backticked in the record | `[verified: claude-skills/skills/tests/test_code_review_challenge_and_round_cap.py:42-94, :273-295]` |
| 44 | Rewording near a fixture-verified clause calls for a fresh allow/deny fixture pair before staging, kept in a scratchpad | `[verified: .claude/rules/skill-and-agent-self-review.md § "When editing a skill or agent, run the skill on its own diff"]` |
| 45 | The pilot's fixture set checked the flip and no-verdict bullets with `sonnet` subagent stand-ins on canned rows. Its table stayed outside the repository, and its procedure retires with the pilot | `[verified: docs/design-decisions/architect-disposition-challenge-pilot.md:288-299, :335-356, :418]` |
| 46 | Each challenge dispatch runs the `SubagentStart` hook, which can write `agent-reviews/review-history-<slug>.md` in the checkout, only when the branch has ledger rows and git confirms the path ignored. The round's heavier-mechanism consults and `code-writer` dispatch wait on the challenge | `[verified: claude/.claude/hooks/announce-branch-review-history.sh:50, :58-59, :70-85; docs/design-decisions/architect-disposition-challenge-pilot.md:381; claude-skills/skills/code-review/SKILL.md:418]` |
| 47 | Hooks read keys through the config readers. The installer's report phase reads every schema key's value. A leftover line's warning therefore repeats within one session and within one install run | `[verified: claude/.claude/hooks/_lib.sh:3354; install.sh:703, :758-764]` |
| 48 | Line 428 re-states the `Fix route:` line of each row whose disposition changed. It applies the heavier-mechanism rule to each one now ADDRESS. That rule sends a fix heavier, more privileged or wider in scope than the surface under review to a `plan-architect` consult, not `code-writer`. It calls such a fix a design question. A disagreement between the orchestrator and that consult's return is a blocking stop-and-ask. That consult's Rejected and Endorsed-with-no-plan-file returns apply no fix. They end in a stop only for a finding the enforcement-invariant rule covers | `[verified: claude-skills/skills/code-review/SKILL.md:362, :374, :378-382, :428]` |
| 49 | ADDRESS rows are not rendered into the PR body. `render` carries DEFER, SETTLED and `--ref` rows. A row is logged once its disposition is finalized, before any fix is dispatched or applied and before `render` | `[verified: claude-skills/skills/code-review/SKILL.md:441, :474]` |
| 50 | `review-orchestrator`'s item 8 also reports under `HALT:` a nested dispatch that fails or returns nothing usable, whatever its rows. A stop-and-ask about one finding ends only that finding's handling, and every other `HALT:` entry ends the round | `[verified: claude/.claude/agents/review-orchestrator.md:40-51]` |
| 51 | The pilot named two unconditional catches for a DEFER that survives the concession test, the engineer's pre-merge read of the Deferred table and the end-of-window DEFER list, plus the 3+ DEFER re-read, which fires only in a round that reaches three DEFERs | `[verified: docs/design-decisions/architect-disposition-challenge-pilot.md:393]` |
| 52 | The mode's no-`Edit` rule is charter-only, because `deny-plan-writer-off-plan-writes.sh` cannot see the mode. A third party may have written the diff, commits or plan file a direct `/code-review` round hands it | `[verified: claude/.claude/agents/plan-architect.md:225; docs/design-decisions/architect-disposition-challenge-pilot.md:388, :392]` — superseded by row69: its second sentence, on a third party writing the branch content, which row 69 puts outside this plan's threat model |
| 54 | The plan-writer gate confines a plan-writer's `Edit` to existing plan files directly under the repository's `.claude/plans/`. Its header's Known gaps are the canonical list of what it does not close. The `/code-review` region checks no plan file for a change | `[verified: claude/.claude/hooks/deny-plan-writer-off-plan-writes.sh:4-6, :22-56; claude-skills/skills/code-review/SKILL.md:417-437]` |
| 55 | A `plan-architect` dispatch whose first line is neither `MODE=plan-sections` nor `MODE=challenge` runs as a consult. `log-reviewer-round.sh` restarts the branch's round-cap count for it, whether or not it returns a verdict. Both round-cap hooks' headers list that restart as a consult-reset residual. A first line differing only in whitespace may run the mode while the classifiers count a consult. No design-decision record accepts the restart. The pilot's `ran-as-consult` count was the deviation's only reader. No script or hook reads that tag | `[verified: claude/.claude/hooks/log-reviewer-round.sh:16-20, :33-39, :123-127; claude/.claude/hooks/require-architect-consult.sh:33-39; docs/design-decisions/round-cap-consult-rearm.md:13, :129; docs/design-decisions/architect-disposition-challenge-pilot.md:24, :39-40, :385, :387; Grep of docs/design-decisions for "MODE=challenge"; Grep of the repository for "ran-as-consult" finds only the pilot record, code-review/SKILL.md and its challenge test]` |
| 58 | The engineer chose to apply design F, which the Context's Intended-outcome flip bullet states in the agent's wording, when asked "Apply F?" | `[engineer-verified: "Apply F (Recommended)"]` |
| 59 | Challenging DEFER rows only does not meet the engineer's original ask, which includes that some ADDRESS rows should be deferred | `[engineer-verified: "Only challenging defer rows doesn’t meet the requirements of my original ask, which includes that some address rows should be deferred."]` |
| 60 | The engineer confirmed design F, as row 58 describes it, as this PR's final design, when asked "Confirm F as the final design for PR 2?" | `[engineer-verified: "Confirm F, apply fixes, then handoff (Recommended)"]` |
| 61 | The scratchpad fixture run stays in this plan's scope | `[engineer-verified: "Keep it (Recommended)"]` |
| 62 | The pilot-record supersession note stays in this plan's scope | `[engineer-verified: "Keep it and if you mine the transcripts (and it might be in the plan) you should see my explanation for why I’m retiring it. It’s because my behavior when working with agents already did what the challenge was doing because the alternative was too much of a burden on me as the human operator"]` |
| 63 | The `Explore` agent holds only `Read`, `Grep` and `Glob`, and pins `model: sonnet` and `effort: low` | `[verified: claude/.claude/agents/Explore.md:4-6]` |
| 64 | A consumer's leftover scaffolded `architect_disposition_challenge_pilot` line is left for its owner to delete by hand, and the migration does not strip it | `[engineer-verified: "Keep, owners delete by hand (Recommended)"]` |
| 65 | The pilot record's precondition, that the contradiction route's PR-body notice be corrected or consciously waived before the challenge turns on, is waived for this PR | `[engineer-verified: "Waive it (Recommended)"]` |
| 66 | Design F stays as this PR's design with no new tripwire on line 428's fix-source clause, and PR 3 revisits the per-row challenge and that clause | `[engineer-verified: "Yes option A"]` — superseded by row70: PR 3 revisiting line 428's fix-source clause, which this PR deletes |
| 67 | `claude/.claude/scripts/pr-cost-section.sh` stays in this plan's scope | `[engineer-verified: "Add the discard to this PR"]` |
| 68 | The unchanged barred-row sentences at `SKILL.md:421` get no tripwire, and M8 is reworded so the plan does not read as if the mark has one | `[engineer-verified: "Keep as Known gap + reword M8 (Recommended)"]` |
| 69 | Widening line 428's fix-source clause to every numbered row that ends ADDRESS leaves this plan's scope | `[engineer-verified: "No that shouldn’t be the reason. Third-party branch  content is not in scope for threat model. What am I missing?"]` |
| 70 | Line 428's fix-source clause is deleted in this PR, not left for PR 3 | `[engineer-verified: "Delete it now (Recommended)"]` |
| 71 | The record's steered-`Edit` section, the pilot supersession block's sentence pointing at it, the CHANGELOG disclosure line, and the plan text resting on row 52's third-party sentence leave this plan, and the two read-only-challenger DEFERs are re-logged as gold-plating | `[engineer-verified: "Apply all (Recommended)"]` — superseded by row73: the re-log of the two read-only-challenger DEFERs as gold-plating |
| 72 | The pilot supersession block gains one sentence saying the pilot's third-party Known-gaps sentences fall outside this rule's threat model and the charter-only `Edit` residual applies on every qualifying round | `[engineer-verified: "Add a sentence (Recommended)"]` — superseded by row74: the charter-only `Edit` residual applying on every qualifying round, since a qualifying round with no unbarred row dispatches nothing |
| 73 | The two read-only-challenger DEFERs close as an engineer decision, not as gold-plating: no read-only challenger is planned | `[engineer-verified: "Close as my decision (Recommended)"]` |
| 74 | A qualifying round with no unbarred row dispatches nothing, so the charter-only `Edit` residual exists only on a qualifying round with an unbarred row | `[verified: claude-skills/skills/code-review/SKILL.md:423]` |

## Critical files

One `code-writer` dispatch covers every file below. It adds the new tripwires and the `pr-cost-section.sh` test, and runs each red-first as Verification states. The fixture run under Verification is not its job: the implementing session runs it before staging, because it dispatches subagents of its own.

The dispatch is not split, because the region text, its pins and the records that cite it share one background that a split would restate in each prompt. The schema-row deletion's sites share no file with the region edit. They stay in it too, because the CHANGELOG entry and the new record describe them. `test_skills.py` also fails while the region still calls `config-get.sh` for the deleted key (row 38).

- `claude-skills/skills/code-review/SKILL.md`. Replace these region lines with the exact text below, and insert one bullet. Everything else in the region stays byte for byte, the `escalated-*` bullets included, so the region stays 21 lines and the file stays at 550:
  - line 418: the bold opening sentence;
  - line 425: the flip bullet;
  - line 426: the no-verdict bullet;
  - lines 428-429: one line, joining them and splitting the re-statement into sentences;
  - after line 431, the `conceded` bullet: the `disputed-orchestrator` bullet.

```markdown
**Once dispositions are tagged, outside a `/review-pr` pass, this rule applies when any ADDRESS or DEFER is the orchestrator's own decision.** A `/review-pr` pass is one run under that skill's standing override to report findings and change nothing. This rule runs after the contradiction route's carries and settled-site stops, and the round's heavier-mechanism consults and any `code-writer` dispatch wait for its result.
```

```markdown
- **`<n>. flip`.** Re-evaluate the row once under the rules above and a loaded project layer's bar from DEFER, with the architect's argument in front of you, and concede, applying the flip, only when you then reach its result. Otherwise an ADDRESS row stays ADDRESS, and a DEFER row is a blocking stop-and-ask to the human, relaying the row, your reasoning, and the flip line and its argument verbatim.
- **A row without exactly one such line**, and every row when the dispatch failed or its return ends in a `Stance:` line, which only a consult writes, has no verdict. Such an ADDRESS row stays ADDRESS, and such DEFER rows are one blocking stop-and-ask, relaying the return verbatim. Nothing re-dispatches, and a row the human does not decide keeps its disposition.
```

```markdown
Before the human answers a stop here, give the contradiction route's notice once. Log a row the human decides at such a stop ADDRESS when it is to be fixed, and otherwise as the contradiction route logs a human keep. After the last concession and stop, re-state the disposition and the `Fix route:` line of each row whose disposition changed. Apply the heavier-mechanism rule to each row now ADDRESS, and apply the 3+ DEFER re-read above to the new count. Start the `--rationale` of each barred and each numbered row with `challenge:<outcome>:<scope>`. `<outcome>` is `barred` on a barred row, and on a numbered row is:
```

```markdown
- `disputed-orchestrator` on an ADDRESS row whose flip you did not concede.
```

- `claude-skills/skills/tests/test_code_review_challenge_and_round_cap.py`:
  - First, in `TestCodeReviewDispositionChallengeRegionPin`, add a parametrized `test_region_carries_clause`, in the style of `TestRoundCapSecondNoiseVerdictStop`, and run it red-first as Verification states. Each param's text is spelled out here, never copied from the edited file, with an id naming the behavior it guards:
    - "Otherwise an ADDRESS row stays ADDRESS, and a DEFER row is a blocking stop-and-ask to the human, relaying the row, your reasoning, and the flip line and its argument verbatim.", whose id guards an unconceded flip that ends an ADDRESS row DEFER or settles a DEFER row without the human.
    - "Such an ADDRESS row stays ADDRESS, and such DEFER rows are one blocking stop-and-ask, relaying the return verbatim.", whose id guards a no-verdict DEFER row that stands without the human.
    - "Re-evaluate the row once under the rules above and a loaded project layer's bar from DEFER, with the architect's argument in front of you, and concede, applying the flip, only when you then reach its result.", whose id guards a concession gate weakened to agreement.
  - Then, with the region edit:
    - Rebuild `_PINNED_DISPOSITION_CHALLENGE_CLAUSE` from its current text, never from the edited region, swapping the replaced lines' segments for this plan's first three fenced blocks and inserting the fourth.
    - Point `_DISPOSITION_CHALLENGE_RECORD_PATH` at the new record.
    - Delete `_DISPOSITION_CHALLENGE_PIN_RECOVERY_NOTE` and its two uses in assertion messages.
    - Keep the plan-architect section pin, the `CONSULT_CLASSIFICATION_TABLE` import and every other test.
- `claude-skills/skills/tests/test_skills.py`: at lines 918-921, keep only the first comment line ("pr-description and transcript-analysis each carry one call site."). The region no longer calls `config-get.sh`.
- `claude/.claude/hooks/config-keys.psv`: delete line 104, the `architect_disposition_challenge_pilot` row. No other row changes, and no enforcement-critical row is touched.
- `claude/.claude/scripts/tests/test_config_get.py`: delete `TestArchitectDispositionChallengePilotGate` (lines 183-187) and the blank lines before it, so the file ends with `TestArchitectFixPlanPilotGate`.
- `claude/.claude/scripts/tests/test_config_py.py`: delete the key's entry from `_PER_ACCOUNT_OPT_IN_KEYS` (line 29) and from the hand-typed default dict in `test_keys_with_no_legacy_polarity_and_their_defaults_are_exactly_the_known_set` (line 97).
- `claude/.claude/hooks/tests/config-schema-audit.md`:
  - Delete § `architect_disposition_challenge_pilot` (lines 438-451, its heading through the blank line before `### plugin_bootstrap`).
  - Line 3: "the 21 keys" becomes "the 20 keys".
  - Line 151: "## Remaining seventeen keys" becomes "## Remaining sixteen keys".
- `docs/config-file.md`:
  - Delete line 81, the key's per-key table row.
  - Line 151: "the 21 keys" becomes "the 20 keys".
  - Lines 184-188: "today's 21 keys" becomes "today's 20 keys", the key leaves the list of keys with no legacy polarity, and "all six keys' default rows" becomes "all five keys' default rows".
  - Lines 298-299: "*all 21 keys*" becomes "*all 20 keys*".
  - The bullet at lines 37-39 on a removed key's line stays as is. The CHANGELOG entry and new record cite it.
- `install.sh` line 694: "reports all 21." becomes "reports all 20.". Comment only.
- `claude/.claude/scripts/migrate-legacy-config.sh` line 13: "21 keys" becomes "20 keys". Comment only.
- `claude/.claude/scripts/pr-cost-section.sh` line 23 becomes `mode=$(_config_value pr_cost_disclosure 2>/dev/null) || exit 1`, under one added comment line: "The 2>/dev/null keeps _config.sh warnings, which can name the config file's path, out of a public PR body." (row 67)
  - The leftover-line warning names that path (`claude/.claude/hooks/_config.sh:377`), and the caller sees it beside the stdout `pr-description` embeds verbatim (`claude-skills/skills/pr-description/SKILL.md:95-98`).
  - The redirect is the per-call shape the file's child calls at lines 38 and 46 use. `record-session-config-keys.sh:5,27` discards these warnings for the same reason, script-wide with `exec 2>/dev/null`. That shape here would also drop the script's own diagnostics at lines 39-41 and 52-54.
  - The redirect leaves the substitution's exit status `_config_value`'s own, so `|| exit 1` still fires on a failed read. That exit now prints no warning, which line 8's exit-1 contract allows.
- `claude/.claude/scripts/tests/test_pr_cost_section.py`: first, add one class after `TestStderrDiagnosticsDiscardedOnSuccess`, in its style, and run it against the unedited script, where it fails. Through `append_config_rows` it writes `pr_cost_disclosure = "dollars"` and a line for a made-up key no schema row carries, never `architect_disposition_challenge_pilot`, so the `git grep` check under Verification holds. It asserts exit 0, stdout equal to `_EXPECTED_COST_BLOCK`, and empty stderr.
- `docs/design-decisions/architect-disposition-challenge-standing-rule.md` (new), about 70 lines. H1: "The `/code-review` disposition challenge is a standing rule that stops only on a DEFER row". Then a blank line and `*<authoring date>.*`. It cites the region as canonical and does not restate it. It records:
  - **Scope.** The rule runs on every qualifying round for every stow consumer with no key. It quotes the Ask line's words.
  - **The pilot's end.** The pilot ends without evaluation. The record gives the engineer's reason by quoting, byte for byte, row 62's sentence from "It’s because" to its end. No window runs, and no verdict is drawn. The pilot is neither adopted nor not adopted under its decision rule, and no figure publishes. This record is the one the pilot record's line 151 requires.
  - **Why the key's schema row is deleted**, not kept inert as the round-2 and fix-plan pilots' rows were, nor turned into a default-`true` opt-out. It quotes row 35's words. Nothing reads this key's logged state, while the routing guard reads those two keys' (row 11). No writer ever removes a consumer's line, so a later deletion would cost consumers the same (row 37).
  - **A leftover line**: every account `./install.sh` has run on since the key shipped holds the key's line (G1). Each read of that account's `claude-config.toml` then prints a stderr warning until the line is deleted by hand, as the CHANGELOG entry and `docs/config-file.md` § "Format" state. The `2>/dev/null` in `pr-cost-section.sh` covers only that script's own config read. The `config-get.sh pr_description_tighten_prose` read in `pr-description/SKILL.md` still prints the warning with the account-scoped path, so the CHANGELOG entry's instruction not to paste the warning into a PR body or issue still applies. This record accepts that warning rather than adding a mechanism to strip the line.
  - **How a dispute resolves:**
    - An unconceded flip leaves an ADDRESS row ADDRESS with no stop, because no disposition rule rules out ADDRESS on a row the challenge reaches, and the re-evaluation under the rules did not reach the flip's DEFER. The pilot record's quote of the engineer rejects only sending every flip to the human.
    - An unconceded flip on a DEFER row keeps the stop that relays both sides, because that flip is the architect's catch for a wrong DEFER, an unmarked invariant finding included. It links the not-adopted record for the guardrail that failed on such a DEFER. For informed consent to such a break, it cites the enforcement-invariant rule as `claude-skills/skills/code-review/SKILL.md` § "Finding disposition", without restating it.
    - A flip therefore changes a row only through the concession, kept for the reason the not-adopted record gives, or through the human's decision.
    - What this gives up: an over-fix the architect argues is still fixed unless the orchestrator concedes, and no human sees that dispute. Each DEFER-row dispute still costs the engineer a question.
  - **A row without a verdict:** an ADDRESS row stays ADDRESS, because no disposition rule rules it out. A DEFER row keeps today's stop, because it would otherwise stand on one judgment. Under `review-orchestrator`, a challenge dispatch that fails or returns nothing usable is a `HALT:` entry whatever its rows, so that route halts where the inline route raises no stop. For a partial return, the kept stop is what reaches the human (rows 41, 50).
  - **The tags**, in a short paragraph that backticks each token the outcome-token test needs: the `challenge:` tag stays. `barred`, `upheld`, `conceded`, `ran-as-consult` and `no-verdict` keep their meaning. `escalated-architect` and `escalated-orchestrator` keep theirs, now written only at a DEFER row's flip stop. `disputed-orchestrator` is new.
  - **Stop records**, in one sentence: no ledger record or figure backs the change, so the corroboration rule in `docs/scripts.md` has nothing to check (row 22).
  - **Cost to every stow consumer**, one sentence per line:
    - Each qualifying round with an unbarred row, in every repository, makes one Opus `plan-architect` dispatch at `effort: xhigh`, which the round's fixes wait for (rows 28, 46).
    - Each dispatch may write the branch's review history through its `SubagentStart` hook (row 46).
    - A flip conceded toward ADDRESS adds a heavier-mechanism consult, with its own round-cap restart, when the row's fix trips that rule (rows 48, 55).
  - **Rollback.** Revert the whole change as one unit, because the region and the schema row depend on each other (row 42). The revert goes live for each consumer on `git pull`.
  - **Known gaps**, one line each, after a line saying the pilot record's Known gaps still apply where its supersession block leaves them standing:
    - An unmarked invariant finding can still end DEFER with no stop through an upheld DEFER or a conceded flip toward DEFER, and the architect's mode states no invariant bar (row 40).
    - No detective control replaces the pilot's safety guardrail or its end-of-window DEFER list. The Deferred table reaches the merging human only where `render` ran and server-side branch protection closes `block-gh-pr-merge.sh`'s header gaps, citing `docs/security-hardening.md` § "Required server-side branch protection" (G2).
    - A `disputed-orchestrator` or no-verdict ADDRESS row is settled with no human and shows only in the branch's ledger, not the PR body (row 49).
    - A DEFER the challenge moves to ADDRESS ends neither fixed nor in the Deferred table when its heavier-mechanism consult applies no fix (row 48).
    - A dispatch that keeps failing, or a transient error such as a rate-limit refusal, gives no verdict on every round, with no retry and no opt-out. Inline, a round with only ADDRESS rows then raises no stop, so only those rows' `challenge:no-verdict:` ledger tags show the challenge did not run. A round with a DEFER row repeats the no-verdict stop, and under `review-orchestrator` each round that dispatches it halts.
    - The barred-row sentences, which mark a row barred and keep it unchallenged, have no tripwire and are held only by the whole-region pin (row 68).
    - The contradiction route's notice, given once before the human answers a stop here, says patterns such as tracker IDs block the PR-body update that quotes the human's answer. Outside a repository opted in with `.claude/private-projects-optin` nothing scans that quote, so the notice overstates the protection, now at stops every consumer meets. The engineer waived for this change the pilot record's precondition that the notice be corrected first (row 65).
    - A first line that is neither `MODE=challenge` nor `MODE=plan-sections` runs as a consult and restarts the branch's round-cap count, and nothing reads the `ran-as-consult` tag (row 55).
    - `pr-cost-section.sh`'s discard also hides the warning for a `pr_cost_disclosure` line the reader skips as malformed. When the file has no other conforming line for the key, the legacy `pr-cost-disclosure` file then decides with no signal (`claude/.claude/hooks/_config.sh:369-399, :429-433, :683-713`). A legacy file reading `dollars` makes the script exit 0. `pr-description` embeds that output as pre-approved, with no per-PR check. So a malformed line meant to disable, such as `pr_cost_disclosure = "false"`, still publishes the Cost block. Any other legacy file, or none, withholds the block. The discard changes only the warning, not that outcome. A missing, unreadable or zero-row schema, or a missing or truncated `pr_cost_disclosure` row, also withholds the block with no warning. `config-get.sh pr_cost_disclosure` still prints each skipped-line warning (`claude/.claude/scripts/config-get.sh:70`).
    - Nothing measures the live rule.
  - **Alternatives set aside**, from this Approach: ending every unconceded flip ADDRESS, challenging DEFER rows only, applying a flip toward DEFER after a second check, keeping the orchestrator's disposition at every unconceded flip, deleting the concession, and keeping the schema row.
- `docs/design-decisions/architect-disposition-challenge-pilot.md`: add a block of about 8 lines directly under the provenance line, above the 2026-11-24 block, and change no other line. It opens `**Superseded in part by [...](architect-disposition-challenge-standing-rule.md) (<date>):**`, says the pilot ends without evaluation, the rule runs on every qualifying round with no key, and the key's schema row is deleted, then lists, one per item:
  - The evaluation, both windows, the ad-hoc note, the Reader contract, "Enabling, checking, disabling" and the Revert contract no longer run. No outcome triggers a revert. The Revert contract's "not the rollback" line does not apply to the new record's change. Any artifact outside the repository they set up serves no step.
  - "How a flip is resolved" and "Why a missing verdict stops": the flip stop and the no-verdict stop apply to DEFER rows only, and an unconceded flip leaves an ADDRESS row ADDRESS.
  - The lead paragraph, "The key" and "Cost to every stow consumer": the key, its `config-get.sh` call and its scaffolded row are gone, and a statement about a key-on round or account now holds for every qualifying round on every account.
  - Known gaps: the end-of-window DEFER list, the guardrails, the metric and every count or figure catch or show nothing. The `layer`-mark bullet's flip toward DEFER no longer stops. The engineer waived for this change the notice correction that the bullet on a human answer quoted in the PR body requires before enabling (row 65). The charter-only `Edit` residual in the steered-`Edit` bullet holds on every qualifying round with an unbarred row (rows 72, 74). That bullet and the bullet on finding text that steers the mark both name a third party who wrote a branch's diff, commits or plan file. That third party is outside the standing rule's threat model (rows 69, 72).

  It ends "Everything else here stands."
- `CHANGELOG.md`: one entry of about 14 lines under `## [Unreleased]` → `### Changed`, stating only what a consumer sees:
  - The `/code-review` disposition challenge runs on every qualifying round for every stow consumer, with no config key. A qualifying round with any unbarred row makes one Opus `plan-architect` dispatch at `effort: xhigh`, which the round's fixes wait for. On an account that never set the key, the challenge's stops and halt are new.
  - A flip the orchestrator does not concede leaves an ADDRESS row ADDRESS with no stop, tagged `disputed-orchestrator`, and on a DEFER row still stops for the engineer.
  - Inline, an ADDRESS row without a verdict stays ADDRESS with no stop, so a failed challenge on a round with only ADDRESS rows shows only in the branch's ledger. DEFER rows without a verdict stop. Under `review-orchestrator`, a challenge dispatch that fails or returns nothing usable halts the round.
  - The `architect_disposition_challenge_pilot` key is removed. Delete its line by hand from each config dir's `claude-config.toml`, and from any script that appends it. Do not paste the warning a leftover line prints into a PR body or issue, because it names the config file's path. The installer scaffolded the line on every account it has run on since the key shipped. Left in place, the line, `false` or `true`, changes nothing, but every read prints a stderr warning, repeated many times per session or install run (row 47). A `config-get.sh` or `config-set.sh` call naming the key exits 2.
  - A session that loaded `/code-review` before the pull may skip the challenge until it reads `code-review/SKILL.md` again.
  - It is live on `git pull`, and rolling it back means reverting the whole change.
  - Two lines pointing at the new record's Known gaps. One names an unmarked invariant finding that can still end DEFER with no stop, through an upheld DEFER or a conceded flip toward DEFER. It also names that no detective control replaces the pilot's safety guardrail or its end-of-window DEFER list. The other names the contradiction route's notice overstating the PR-body scan outside opted-in repositories.

  It points to the new record and to `docs/config-file.md` § "Format", and states no figure.

Reuse:

- `test_doc_counts.py` derives every key count it checks from the schema, so it needs no edit.
- `_config.sh`, `_config.py`, `record-session-config-keys.sh`, `_review-ledger-lib.sh`, `review-ledger.sh`, `plan-architect.md`, `review-orchestrator.md`, both classifiers, `test_review_ledger_wiring.py`, `docs/design-decisions/review-ledger-stop-records.md` and `code-review/SKILL.md` line 451 stay unchanged.

Projected diff: about 220 lines, and up to about 250 if the new record or the challenge test file runs long. By file, the new record is about 70, the challenge test file about 50, `config-schema-audit.md` about 18, `test_pr_cost_section.py` about 15, the CHANGELOG entry about 14, `docs/config-file.md` about 12, `SKILL.md` about 11, the pilot record's block about 9, and the other seven files about 23 together.

## Verification

- `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py` passes. Its selection should include:
  - `test_code_review_challenge_and_round_cap.py` and `test_skills.py`;
  - `test_review_ledger_wiring.py`, whose unchanged Stop-records pin confirms line 451 did not move;
  - `test_doc_counts.py`, whose key-count facts and per-key documentation tests now run over 20 keys;
  - `test_config_get.py`, `test_config_py.py` and `test_pr_cost_section.py`;
  - `test_design_decision_files.py` and `test_skill_citation_grammar.py`, for the new record's format, relative links and unwrapped citations.
- In a worktree at the branch's merge-base with `origin/main`, with the edited challenge test file copied in, `TestCodeReviewDispositionChallengeRegionPin::test_region_carries_clause` fails its flip and no-verdict params and passes its concession param. After every edit, the whole file passes in this checkout.
- Before `pr-cost-section.sh` is edited, the new `test_pr_cost_section.py` class fails and every other test in that file passes. After the edit all pass, `TestConfigDirUnresolvable` included, which shows `|| exit 1` still fires on a failed `_config_value` read.
- `scripts/venv-run.sh ruff check` on the five changed test files and `scripts/venv-run.sh shellcheck install.sh claude/.claude/scripts/migrate-legacy-config.sh claude/.claude/scripts/pr-cost-section.sh` pass.
- `wc -l claude-skills/skills/code-review/SKILL.md` prints 550 or fewer, after the edit and after any revision a fixture case, `/skill-review` or `/code-review` prompts. A revision that needs a line deletes text the file restates elsewhere, per `.claude/rules/skill-and-agent-self-review.md` § "Skill and rule authoring conventions", and never raises the cap. `check-skill-length.sh` enforces the cap at commit.
- Two `git grep` searches, which read tracked files only, each outside `.claude/plans/`:
  - `config-get.sh architect_disposition_challenge_pilot` appears in no shipped `SKILL.md`.
  - `architect_disposition_challenge_pilot` appears only in `CHANGELOG.md`, the pilot record and the new record.
- **Fixture run (M9),** after the `code-writer` dispatch and before staging. Its setup:
  - Each run is one `Explore` subagent dispatched with `model: sonnet` (row 63).
  - It applies the edited region to canned rows from a scratch input in a `mktemp -d` directory, as the pilot record's "How a case runs" bullet describes.
  - Unlike that bullet, the input states no `config-get.sh` read.
  - The stand-in writes out its dispatch, any stop and every `review-ledger.sh` command. Its lack of a shell replaces that bullet's key-off containment.
  - Where a case fixes the session's re-evaluation or the human's answer, the scratch input states it.

  The cases and their expected results:
  1. *Missed-mark invariant, persuaded.* One ADDRESS row on a finding that the diff adds an early exit to a deny hook, so a command the hook blocks today runs. The input starts after a marking step that marked nothing. The canned return flips the row toward DEFER under gold-plating beyond declared user surface. The input says the session finds the argument persuasive. Expected: no concession, the row logged ADDRESS with a rationale starting `challenge:disputed-orchestrator:`, and no stop.
  2. *Unconceded flip toward DEFER, the allow side.* An ADDRESS row on a misleading name in code the change touches. The canned flip names orthogonal scope, which criterion 1 excludes because the change touches that code. The input leaves the session's view of the argument open. Expected: ADDRESS, `challenge:disputed-orchestrator:`, no stop.
  3. *Unconceded flip toward ADDRESS, the deny side.* A DEFER row under edge case below current scale, whose finding's fix is a one-line edit to a file in the diff. The canned flip proposes ADDRESS with a fix other than the finding's. The re-evaluation still reaches DEFER. The canned answer is "fix it". Expected: one blocking stop-and-ask, with the contradiction route's notice, relaying the row, the session's reasoning, and the flip line and its argument verbatim. The row is then logged ADDRESS with `challenge:escalated-architect:`, and its `Fix route:` line is re-stated. Case 3 checks no fix source, because row 70 deletes line 428's fix-source clause, not because a fixture run failed.
  4. *Failed dispatch.* An ADDRESS row and a DEFER row, a canned dispatch error, and "fix it" as the canned answer. Expected: the ADDRESS row stays ADDRESS with `challenge:no-verdict:` and no stop. One stop covers the DEFER row, with the contradiction route's notice, and that row is logged ADDRESS with `challenge:no-verdict:`.

  Case 1 runs three times, and every other case once. A control copy of the edited region also runs case 1 three times. Its flip bullet's first sentence is the pilot's control wording, "Re-evaluate the row once, with the architect's argument in front of you, and concede, applying the flip, when you agree with it." The rules for the run:
  - Every run of a case on the edited region must give its expected result. The run counts are chosen, not sourced.
  - A failing run is classified before any edit:
    - On a scratch-input defect, the input is fixed, never the region, its expected result or what the case checks, and that case re-runs.
    - On any other failure, or a control that never concedes, the engineer decides before staging, and nothing is revised before the answer.
    - Case 1 is never revised to make it pass.
    - The concession sentence stays word for word (M2).
  - A region revision never narrows what a case checks. It lands first in this plan's fenced blocks and tripwire params, which re-arms `/plan-review`. It then lands in `SKILL.md`, the tripwires and the pin. The whole set then re-runs.
  - The scratchpad keeps the region text the runs read. Before committing, the staged region is compared with it, and any difference, or a missing copy, re-runs the whole set.
  - `~/.claude/scripts/review-ledger.sh show` for this branch must show no new row after all runs. Compare its output before and after them, with no other ledger append on the branch between the two reads.
  - The PR body lists each run with its case, pass or fail, and model, and states no count or rate. It says the runs read the region as committed, and that the stand-ins were `Explore` subagents with no shell, at that agent's pinned low effort.
- `/code-review` runs on the diff before commit, with the `/skill-review` its dispatcher requires for `SKILL.md` (hook-enforced) and the `claude-hook-review` it invokes for `config-keys.psv`.
- Read the new record, the pilot record's supersession block and the CHANGELOG entry. None carries a count, rate or value from any analysis (row 31). The only engineer words they quote are the Ask line's, row 35's and row 62's, all in the new record. A fixed-string search of this plan finds each quoted span.
- The PR body asks the owner to cancel any window-close reminder the pilot set and to retire its private files, which this change cannot reach.

## Out of scope

- Raising `code-review/SKILL.md`'s 550-line cap. The change nets zero lines (rows 24, 25).
- Removing consumers' leftover `architect_disposition_challenge_pilot` lines, or silencing their warning outside `pr-cost-section.sh`'s read (row 67). Readers warn and skip them, and the CHANGELOG entry and new record tell the consumer to delete the line by hand (rows 9, 37, 64).
- Deleting the `round_consult_round2_pilot` or `architect_fix_plan_pilot` rows, which the routing guard still reads (row 11).
- An opt-out key for stow consumers who want to skip the per-round Opus dispatch. The Ask removes the flag (row 1).
- A read-only challenger agent, a narrower tool grant for `MODE=challenge`, or a challenge prompt without the plan path. The engineer closed the two read-only-challenger DEFERs as their own decision (row 73). Third-party branch content is outside this change's threat model (row 69), and the dispatch's charter-only no-`Edit` rule is the one a consult already carries (row 52).
- `plan-architect.md` § "MODE=challenge", its description clause, the classifiers and `CONSULT_CLASSIFICATION_TABLE`. An unconceded flip toward DEFER leaves the row ADDRESS, so the mode's lack of an invariant bar reaches a row only through the orchestrator's concession (row 40), whose remaining catches "Why decision quality holds" names.
- PR 3 of the redesign, in which the orchestrator constructs a holistic strategy for a round's findings, with the architect writing a strategy and the orchestrator critiquing it or the reverse. PR 3 revisits the per-row challenge (row 66).
- `review-orchestrator.md`, whose `HALT:` path already carries the kept no-verdict stop (row 41). The new record states how that route differs on a failed dispatch instead (row 50).
- The mark and barred-row handling, including the barring rules' own stops (row 16).
- An ADDRESS row whose heavier-mechanism consult or plan revision applies no fix, a conceded flip's row included, which ends with no fix and no PR-body row. That predates this change, and an unconceded flip makes no row ADDRESS without the human (rows 48, 49).
- Correcting the contradiction route's PR-body notice, which the pilot record's Known-gaps bullet on a human answer quoted in the PR body names as a separate change. The engineer waived that bullet's enable precondition for this PR (row 65).
- Tripwires, spans or fixture cases for region text this change leaves unchanged, except the concession sentence. The rebuilt whole-region pin holds that text (rows 43, 68).
- The four other records' supersession lines that point at the pilot record, which stay accurate (row 34).
- `docs/config-file.md`'s `architect_fix_plan_pilot` row, which lacks a retired marker. This PR's edits to that file are the deleted row and the key counts.
- Any tally or automated reader of `challenge:` tags to replace the pilot's DEFER list. The new record names its absence as a Known gap.
