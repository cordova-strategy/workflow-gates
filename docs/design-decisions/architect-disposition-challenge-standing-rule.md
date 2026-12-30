# The `/code-review` disposition challenge is a standing rule that stops only on a DEFER row

*2026-12-06.*

**Partially superseded by [One consult process re-arms every three reviewed states](round-cap-consult-rearm.md) (2026-12-29):** a dispatch led by `MODE=consult-before-asking` runs as a consult but does not restart the round-cap count.

`claude-skills/skills/code-review/SKILL.md`'s `DISPOSITION_RULE:code-review-disposition-challenge` region is canonical for the rule. This record does not restate it and states why the rule has this shape. It supersedes [the pilot record](architect-disposition-challenge-pilot.md) where that record's supersession block says so.

## Scope

The rule runs on every qualifying round for every stow consumer, with no key. The engineer's ask was: "Wait I thought we were keeping the challenge on by default and just removing the pilot feature flag and changing how the architect challenge works."

## The pilot's end

The pilot ends without evaluation. The engineer's reason: "It’s because my behavior when working with agents already did what the challenge was doing because the alternative was too much of a burden on me as the human operator". No window runs and no verdict is drawn. The pilot is neither adopted nor not adopted under its decision rule, and no figure publishes. This record is the one the pilot record requires before a default change for stow consumers.

## Why the key's schema row is deleted

The `architect_disposition_challenge_pilot` row is deleted, not kept inert as the round-2 and fix-plan pilots' rows were, and not turned into a default-`true` opt-out. The engineer asked for it: "Why wouldn't we delete the row too. It needs to be done regardless right?"

- Nothing reads this key's logged state. The routing guard reads the round-2 and fix-plan keys' logged state, which is why those rows stayed.
- No writer removes a consumer's line for a key with no schema row, so deleting the row later would cost consumers the same hand deletion.
- A new default would not reach a scaffolded `false` line without a row migration.

## A leftover line

Every account `./install.sh` has run on since the key shipped holds the key's line, `false` as scaffolded or `true` as its owner set it. Each read of that account's `claude-config.toml` then prints a stderr warning until the line is deleted by hand, as the CHANGELOG entry and `docs/config-file.md` § "Format" state. The `2>/dev/null` in `pr-cost-section.sh` covers only that script's own config read. The `config-get.sh pr_description_tighten_prose` read in `pr-description/SKILL.md` still prints the warning with the account-scoped path, so the CHANGELOG entry's instruction not to paste the warning into a PR body or issue still applies. This record accepts that warning rather than adding a mechanism to strip the line.

## How a dispute resolves

- An unconceded flip leaves an ADDRESS row ADDRESS with no stop. No disposition rule rules out ADDRESS on a row the challenge reaches, and the orchestrator's re-evaluation under the rules did not reach the flip's DEFER. The pilot record's quote of the engineer rejects only sending every DEFER-ward flip to the human.
- An unconceded flip on a DEFER row keeps the stop that relays both sides. That flip is the architect's catch for a wrong DEFER, an unmarked invariant finding included. [The not-adopted fix-plan record](architect-fix-plan-pilot-not-adopted.md) records the guardrail that failed on such a DEFER. The enforcement-invariant rule in `claude-skills/skills/code-review/SKILL.md` § "Finding disposition" covers informed consent for such a break.
- A flip therefore changes a row only through the concession or through the human's decision.
- What this gives up: an over-fix the architect argues is still fixed unless the orchestrator concedes, and no human sees that dispute. Each DEFER-row dispute still costs the engineer a question.

## A row without a verdict

An ADDRESS row stays ADDRESS, because no disposition rule rules it out. A DEFER row keeps one stop, because it would otherwise stand on the orchestrator's judgment alone, where an upheld DEFER also has the architect's verdict. Under `review-orchestrator`, a challenge dispatch that fails or returns nothing usable is a `HALT:` entry whatever its rows. That route therefore halts on a failed dispatch even when every row is ADDRESS, where the inline route raises no stop. A partial return is not a failed dispatch, so for it the kept stop is what reaches the human.

## The tags

The `challenge:` tag stays. `barred`, `upheld`, `conceded`, `ran-as-consult` and `no-verdict` keep their meaning. `escalated-architect` and `escalated-orchestrator` keep theirs, now written only at a DEFER row's flip stop. `disputed-orchestrator` is new and marks an ADDRESS row an unconceded flip leaves ADDRESS, so a reader never pools a rule-decided row with the human-decided ones.

## Stop records

No ledger record or figure backs this change, so the corroboration rule in `docs/scripts.md` has nothing to check.

## Cost to every stow consumer

- Each qualifying round with an unbarred row, in every repository, makes one Opus `plan-architect` dispatch at `effort: xhigh`, which the round's fixes wait for.
- Each dispatch may write the branch's review history through its `SubagentStart` hook.
- A flip conceded toward ADDRESS adds a heavier-mechanism consult, with its own round-cap restart, when the row's fix trips that rule.

## Rollback

Revert the whole change as one unit, because the region and the schema row depend on each other. A revert of the region alone calls `config-get.sh` for a key with no row, which `claude-skills/skills/tests/test_skills.py` fails. The revert goes live for each consumer on `git pull`.

## Known gaps

The pilot record's Known gaps still apply where its supersession block leaves them standing.

- An unmarked invariant finding can still end DEFER with no stop through an upheld DEFER or a conceded flip toward DEFER, and the architect's mode states no invariant bar.
- No detective control replaces the pilot's safety guardrail or its end-of-window DEFER list. The Deferred table reaches the merging human only where `render` ran and server-side branch protection closes `block-gh-pr-merge.sh`'s header gaps, per `docs/security-hardening.md` § "Required server-side branch protection".
- A `disputed-orchestrator` or no-verdict ADDRESS row is settled with no human and shows only in the branch's ledger, not the PR body.
- A DEFER the challenge moves to ADDRESS ends neither fixed nor in the Deferred table when its heavier-mechanism consult applies no fix.
- A dispatch that keeps failing gives no verdict on every round. A transient error, such as a rate-limit refusal, gives no verdict on the round it hits, because nothing re-dispatches. No key opts out. Inline, a round with only ADDRESS rows then raises no stop, so only those rows' `challenge:no-verdict:` ledger tags show the challenge did not run. A round with a DEFER row repeats the no-verdict stop, and under `review-orchestrator` each round that dispatches it halts.
- The barred-row sentences, which mark a row barred and keep it unchallenged, have no tripwire and are held only by the whole-region pin.
- The contradiction route's notice, given once before the human answers a stop here, says patterns such as tracker IDs block the PR-body update that quotes the human's answer. Outside a repository opted in with `.claude/private-projects-optin` nothing scans that quote, so the notice overstates the protection, now at stops every consumer meets. The engineer waived for this change the pilot record's precondition that the notice be corrected first.
- A first line that is neither `MODE=challenge` nor `MODE=plan-sections` runs as a consult and restarts the branch's round-cap count, and nothing reads the `ran-as-consult` tag. A whitespace-only difference the agent misses runs the mode instead, so the count restarts with no consult and no `ran-as-consult` tag.
- `pr-cost-section.sh`'s discard also hides the warning for a `pr_cost_disclosure` line the reader skips as malformed. When the file has no other conforming line for the key, the legacy `pr-cost-disclosure` file then decides with no signal (`claude/.claude/hooks/_config.sh:369-399, :429-433, :683-713`). A legacy file reading `dollars` makes the script exit 0. `pr-description` embeds that output as pre-approved, with no per-PR check. So a malformed line meant to disable, such as `pr_cost_disclosure = "false"`, still publishes the Cost block. Any other legacy file, or none, withholds the block. The discard changes only the warning, not that outcome. A missing, unreadable or zero-row schema, or a missing or truncated `pr_cost_disclosure` row, also withholds the block with no warning. `config-get.sh pr_cost_disclosure` still prints each skipped-line warning (`claude/.claude/scripts/config-get.sh:70`).
- Nothing measures the live rule.

## Alternatives set aside

- *End every unconceded flip ADDRESS.* It spares the engineer the DEFER-row question but is riskier on DEFER rows. With no human, it moves to ADDRESS a DEFER whose fix the rules make a coordinated multi-PR effort or a design question, and a moved DEFER whose heavier-mechanism consult applies no fix ends neither fixed nor in the Deferred table.
- *Challenge DEFER rows only.* The engineer set it aside, because their ask includes deferring some ADDRESS rows.
- *Apply an unconceded flip toward DEFER when a second check finds the DEFER inside the rules.* The check is the same orchestrator judging the same framed finding text as the mark and the re-evaluation, so a missed mark is likely missed again.
- *Keep the orchestrator's disposition at every unconceded flip, DEFER rows included.* It discards the architect's correction of a wrong DEFER, with no human seeing the dispute.
- *Delete the concession, so a flip applies on the architect's verdict alone.* The invariant question would then fall to the architect, whose mode states no invariant bar.
- *Keep the schema row*, inert or as an opt-out, for the reasons under "Why the key's schema row is deleted".
