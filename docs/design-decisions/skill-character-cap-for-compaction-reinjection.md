# Every `SKILL.md` has a 19,000-character cap, set by Claude Code's post-compaction re-injection cut

*2026-12-12.*

**Superseded in part by [skill-part-loading-behavior.md](../skill-part-loading-behavior.md) (2026-12-27):** "Whether compaction ever re-attaches a Read result is unverified" no longer holds for files of about 18,000 characters. On Claude Code 2.1.353, a manual and an automatic compaction each re-attached such a file by path alone, and a re-Read then returned the whole file. In those contexts the median rise for one whole-file Read was about 11,650 to 12,740 tokens, a figure per context and not per file. The context-window page this record quotes also names files Claude has read or edited (`docs/handoff-nudge.md` § "Why each criterion"), so the statement under "What the cap does not cover" that it names only invoked skills no longer holds. A later manual compaction, on 2.1.358, returned a file under 5,000 tokens by path alone (`skill-part-loading-behavior.md` § "One compaction of real skill parts"). `check-skill-length.sh` caps a skill part at this number too, although a part is a file a skill Reads. The number is reused there, not derived from how a compaction treats a Read file. This line re-verifies none of the record's quoted docs, so their re-verify-by dates stand.

`check-skill-length.sh` caps every gated `SKILL.md` at one character count, counted over the whole file with its frontmatter. `limit_for` in that hook holds the number, and this file is the one home for why the cap exists and why it has that value. `plan-review/ROUTING.md` and `pr-description/DEFAULT_TEMPLATE.md` keep line caps, because their skills Read them at runtime and the documented cut names invoked skills only. `ROUTING.md` is over 19,000 characters and far under its 500-line cap, so a character cap would freeze it for a reason that does not apply to it.

## Why a cap exists

When Claude Code compacts a session, it re-attaches each invoked skill and cuts the copy to a fixed length. A skill past that length loses its later steps after a compaction, while a line cap says nothing about its length in characters. The skill-length gate therefore counts characters and sets its cap a margin below the cut.

Skills page, https://code.claude.com/docs/en/skills, fetched 2026-12-11, re-verify by 2027-03-11:

> [Auto-compaction](https://code.claude.com/docs/en/how-claude-code-works.md#when-context-fills-up) carries invoked skills forward within a token budget. When the conversation is summarized to free context, Claude Code re-attaches the most recent invocation of each skill after the summary, keeping the first 5,000 tokens of each. Re-attached skills share a combined budget of 25,000 tokens. Claude Code fills this budget starting from the most recently invoked skill, so older skills can be dropped entirely after compaction if you have invoked many in one session.

Context-window page, https://code.claude.com/docs/en/context-window, section "What survives compaction", fetched 2026-12-11, re-verify by 2027-03-11:

> Skill bodies are added back after compaction, but large skills are truncated to fit the per-skill cap, and the oldest invoked skills are dropped once the total budget is exceeded. Truncation keeps the start of the file, so put the most important instructions near the top of `SKILL.md`.

An earlier fetch of the same section, 2026-10-18, read "Skill bodies are re-injected after compaction" in place of "Skill bodies are added back after compaction". The rest of the passage matched.

The two quoted passages state no character figure and no truncation-marker text.

## Why 19,000

- **The vendor's token limit becomes about 20,000 characters.** In the Claude Code 2.1.330 bundle, the compaction path defines a 5,000-token per-skill limit and a 25,000-token total budget. Its token estimate is `round(chars/4)`, so 5,000 tokens is 20,000 characters. A first load of a skill is never cut.
- **The cap counts what that estimate counts.** A shell gate has no tokenizer, and characters are what the estimate divides.
- **A measured cut confirms the conversion.** On Claude Code 2.1.337 with `claude-sonnet-5-5`, `evals/measure_skill_reinjection.py` re-attached a 40,000-code-point skill and the copy came back cut at exactly 20,000 UTF-16 units, which is 19,961 code points and 20,868 UTF-8 bytes. A copy 19,000 characters long stayed whole. The run's counter read `compactions=1 with_attachment=1 reattached=2 truncated=1`. The cut counts UTF-16 units, not UTF-8 bytes.
- **The margin is 1,000 characters.** The re-attached text drops the frontmatter and prepends `Base directory for this skill: <abs dir>` and a blank line, and a probe on 2.1.330 found that prefix counts toward the 20,000. The gate counts the whole file, frontmatter included, so a file at the cap leaves room for the prefix. The same room has to hold any text an invocation adds, such as its arguments. Whether arguments count toward the cut is unverified, and the eval prints the text around the at-cap copy's body so a re-run can check.

## Counting unit

The gate counts UTF-8 code points with `LC_ALL=C tr -d '\200-\277' | wc -c`, which deletes continuation bytes and needs no UTF-8 locale. `wc -m` under a UTF-8 locale gives the same count. The count differs from the cut's unit in two cases, and both undercount:

- **An astral-plane character is one code point and two UTF-16 units.** Each one costs a character of margin. Skill text rarely holds one, so the difference is far below the margin.
- **A stray UTF-8 continuation byte counts as zero.** A decoder would likely show one replacement character for it.

## What the cap does not cover

- **A total-budget drop.** Claude Code fills the 25,000-token combined budget from the most recently invoked skill, so it can drop any skill whole, a skill under the cap included. No per-file cap can prevent that.
- **Text an invocation adds.** The gate cannot see an invocation's arguments, so a skill at the cap can still be cut if long arguments count toward the cut.
- **A file a skill Reads.** Moving text to a co-located file shortens the `SKILL.md`, but the context-window passage names only invoked skills as re-attached after a compaction. Whether compaction ever re-attaches a Read result is unverified, so a split skill can count on the file only if its re-attached body Reads it again at the step that needs it.
- **An over-cap file that is not growing.** The gate denies only a file that is over its cap and grew past its base, so a file over the cap may shrink or hold and can still be cut. Issue #1686 is the plan for those files.

## Re-measuring the cut

The cut is vendor behavior with no documented figure, so a Claude Code release can move it. Re-run the measurement by hand, never in CI. The run is one paid `claude -p` session, and the operator sets its caps:

```bash
scripts/venv-run.sh python3 evals/measure_skill_reinjection.py \
  --budget-cap-usd <usd> --timeout-s <seconds> --json <path outside the repository>
```

A confirming run meets three checks:

- The `over` copy is exactly 20,000 code points or exactly 20,000 UTF-16 units and ends in the truncation marker. More than 20,000 UTF-8 bytes shows the cut counts characters and not bytes.
- The `at-cap` copy holds its generated body whole.
- The counter reads 2 re-attached and 1 truncated, with no scan gap.

A byte cut would make the gate's character unit the wrong unit. Any run that fails a check, times out, exits non-zero or finds no transcript goes to the engineer, and its output is not posted publicly.

The session working issue #1686 re-runs the eval when `claude --version` differs from the last version a run confirmed on it. No one owns the re-run once the issue closes.

`transcript-analysis.py skill-reinjection --this-repo` prints the shortest and longest cut copy of a tracked skill in code points, UTF-16 units and UTF-8 bytes, and it serves as a canary:

- A range other than 20,000 in the cut's unit means the cut moved.
- A range of exactly 20,000, or `none`, proves nothing. A reworded truncation marker blinds the canary, so only a re-run of the eval confirms the cut.

## Related records

`docs/precompact-hook-behavior.md` § "What the default summary keeps" records an earlier observation of the same 20,000-character cut. It stays that investigation's record.

For the route to take when a skill nears its cap, see `docs/skills.md` § "Skill architecture notes".

## When to reopen

A Claude Code release that moves the cut reopens this decision.
