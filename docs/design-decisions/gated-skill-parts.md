# A `PreToolUse` gate makes an agent Read a skill's parts before it records a review round

*2026-12-25.*

`require-skill-part-read.sh` denies the commands that record a `code-review` round until the asking context has Read every file under `code-review/parts/`. `track-skill-part-reads.sh` records those Reads. While `code-review` has no part file, the gate allows every command. The gate's header holds its tier, its fail posture and its known gaps.

## Decision

Claude Code cuts or drops an invoked skill's text at compaction, which is why every `SKILL.md` has a length cap ([the cap's record](skill-character-cap-for-compaction-reinjection.md)). A skill can move text into `parts/` files that it Reads. A Read is the agent's choice, so a skipped part is silent. The gate turns that skip into a deny that names the unread files.

The other ways of delivering the text were set aside:

- **Subskills invoked with the Skill tool.** Invoking one is still the model's choice, so it needs the same gate. The text would also compete with other skills for the space compaction re-attaches, and the Cursor adapter records no Skill event.
- **A script that prints a part.** Running it is as skippable as a Read, and a script cannot tell which context ran it.
- **Command inlining at invocation.** The text renders into the skill body, so the re-attached copy is the whole skill again.
- **A check inside `marker.sh` and `review-ledger.sh`.** A script cannot see `agent_id`, so a main session's Reads would credit a subagent's round.

`.claude/plans/skill-decomposition.md` § "Approach" lists the other alternatives.

## Measurements

`docs/skill-part-loading-behavior.md` holds the measured harness behavior, the observed payload shapes and the method that re-measures them.

What it shows about a re-attached Read result has a limited size scope:

- A re-attach by path alone was seen on files of about 18,000 characters, in contexts whose median rise for one whole-file Read was about 11,650 to 12,740 tokens. That figure is per context, not a count for each file. A later compaction of real files returned smaller ones by path alone too (`skill-part-loading-behavior.md` § "One compaction of real skill parts").
- The vendor's page, quoted in `docs/handoff-nudge.md` § "Why each criterion", states the path-only outcome for a file over 5,000 tokens.
- No part's token size is known, so a part may come back after a compaction as a path or with its text. The gate asks for a re-Read either way.
- What a re-Read returns after a part came back with its text is unmeasured.

In a live run on Claude Code 2.1.358, in interactive sessions on 2026-12-30 (UTC), the installed gate denied a ledger append until every part was Read. After a manual `/compact` it denied again until every part was Read again.

Later on 2026-12-30 (UTC), the session that had driven that run reached an automatic compaction in its main context, on the same version with `claude-sonnet-5-6`:

- Before it, that context had Read all eight `code-review` parts whole, and ledger appends had passed.
- The transcript's compaction record listed those Reads and their results among the preserved messages. Whether their text reached the model after the compaction was not checked.
- The next marker write was denied, and the deny named all eight parts. The recorder removes a context's credit at a compaction, preserved Reads or not.
- The agent Read all eight again, and the retry passed.

The harness re-attached the `code-review/SKILL.md` body, so this compaction did not drop it. The agent had been working on the gate, so this does not show how an agent unfamiliar with the gate responds.

## Liveness

### Unusable ids deny

A gated command whose payload has a missing or invalid `session_id`, or a non-empty invalid `agent_id`, is denied, and no Read clears that deny. Credit grants an exception to a standing deny, so an id that cannot key it earns no exception. An allow would be a silent skip, noticed only through a stderr line.

Every id logged while measuring passed the validator. That sample is headless Claude Code sessions with one subagent type, and one Cursor conversation.

### Denies that no Read clears

Each of these surfaces through a stop-and-report instruction, in the gate's own text or the Cursor shim's:

- A harness change, or an unsampled kind of session or agent, sends an unusable id, or stops delivering Read events to the recorder.
- A Cursor host does not hand the adapter's entries their payloads. With no `preToolUse` payload, the shim denies every Shell call before the gate runs. With no `postToolUse` payload, the recorder never credits.
- The recorder cannot run because `python3` is missing.

The gate has no kill switch, no config key and no allow after repeated denies.

### Symptom

A deny names the same parts again right after whole-file Reads of them in the same context. `claude/.claude/scripts/transcript_analysis/denials.py` counts this gate's denies in Claude Code transcripts under the label `skill-part-read`, and does not count Cursor's. Under Cursor, a `payload-malformed` deny comes from the shim, not from this gate, and points at payload delivery.

### When to re-measure

A Claude Code or Cursor adapter version change calls for two checks:

- re-measure by the method `docs/skill-part-loading-behavior.md` records;
- check again for an unchanged-file stub in place of a re-Read's text.

A Cursor adapter change also calls for a re-run of `claude/.claude/hooks/tests/test_skill_part_round_trip.py`. That test starts at the shim, so a Cursor change also needs a live check that both hooks' events arrive.

### Recovery

The human, not the agent, commits blocked work from a separate terminal, then either pulls the fix or follows the whole of "Rolling back" below.

### When to reopen

Revisit an allow after repeated denies if the symptom appears in real use.

## Rolling back

- Once `code-review` has parts, revert the change that added them first, alone. With no part file the gate allows everything, so the hooks can stay.
- Never delete a registered hook script in the change that removes its registration. Keep a no-op script for one release, because a running session may still call a hook it registered at its start.
- Reassembling `code-review/SKILL.md` after a part has changed since the split follows the parts section that the split adds to that file, which names each part's sections.
- Make the revert or reassembly commit from a separate terminal, or as a conflict-free plain `git revert <sha>`. In-session, the skill-length gate denies a commit that grows `code-review/SKILL.md` back over its cap. When no Read clears this gate's deny, the code-review commit gate also denies, because the marker write it needs is denied.

## Credit growth

Credit is one directory per session, one per context under it, one per skill under that, and at most one empty file per part. A compaction removes the compacted context's directory, and nothing else removes any of them. This growth is accepted.

## Context cost

The behavior marked as measured was observed on Claude Code 2.1.353, once, in `docs/skill-part-loading-behavior.md` § "Earlier measurements carried forward".

With `code-review` held in one `SKILL.md`:

- A context's first `/code-review` loads the whole file.
- A later invocation with unchanged content adds only a short already-loaded note (measured).
- An invocation with different arguments, as the cumulative and `/review-pr` passes make it, appends the whole content again (vendor docs alone, unmeasured).
- A compaction keeps the skill within the re-attach pool or drops it (measured). The vendor docs, quoted in [the cap's record](skill-character-cap-for-compaction-reinjection.md) § "Why a cap exists", also state that auto-compaction cuts each skill to its first 5,000 tokens. After a manual `/compact`, Claude Code 2.1.337 cut a skill at 20,000 UTF-16 units ([the cap's record](skill-character-cap-for-compaction-reinjection.md) § "Why 19,000"), while 2.1.353 kept a 39,983-character skill whole (`docs/skill-part-loading-behavior.md` § "Earlier measurements carried forward"). That disagreement is unresolved.
- Re-invoking a dropped skill loads the whole body again (measured).

With `code-review` split into a `SKILL.md` and parts:

- A context reads `SKILL.md` and every part before its first gated action.
- A later invocation adds the `SKILL.md` note, or `SKILL.md` again when its arguments differ. No part has to be read again until the next compaction, after which every part does.
- The split trims a context's load only in the different-arguments case. Otherwise it moves text out of the skill re-attach pool, and each compaction a round continues past costs a re-read of the parts.
- A compaction may also return up to five parts (the vendor's limit, quoted in `docs/handoff-nudge.md` § "Why each criterion") with their text, which the re-read then puts in context twice. This is possible and unmeasured. The compaction recorded in `skill-part-loading-behavior.md` § "One compaction of real skill parts" did not do it.

Sizes at the split, in characters as `LC_ALL=C tr -d '\200-\277' < <file> | wc -c` counts them:

- `SKILL.md` before the split: 101,625.
- `SKILL.md` after the split: 15,156.
- The eight parts: 92,502 together, from 4,297 (`ROUND_CAP.md`) to 18,060 (`DISPOSITION.md`).
- `SKILL.md` and the parts together: 107,658.

## What is not tested

The deny names `SKILL.md` first, for a context whose compaction dropped it. Tests check that line as text only. No test drives a compaction that drops `SKILL.md` and watches an agent follow the line.

The prompts of the live run recorded under "Measurements" told the agent when to skip the Reads and when to follow the deny, so that run did not show an unprompted agent's response. That run had no routed round, subagent or automatic compaction.
