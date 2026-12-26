# Declined an `omitClaudeMd` switch for the ten reviewer agents

*2026-12-25.*

The ten reviewer agents (`ciso-reviewer`, `comment-discipline-reviewer`, `skill-fidelity-reviewer` and the seven `staff-*` agents) keep loading the whole of `claude/.claude/CLAUDE.md`. A design that set `omitClaudeMd: true` on them and preloaded a new `agent-core` skill was planned, probed and declined before any build. `test_no_agent_omits_the_global_claude_md` in `claude/.claude/hooks/tests/test_agent_roster.py` stays as it is.

The goal was to stop loading the `# Main session` half of the file, which only the main session and forks follow, into subagents. That half is 11,684 of the file's 30,441 bytes (38%).

## What the design was

- Each of the ten agents sets `omitClaudeMd: true`, preloads an `agent-core` skill through `skills:`, and carries a startup section that tells it to read the project's instruction files.
- `agent-core` is a copy of everything above `# Main session`, kept identical by a test.
- A check run by `/ready-for-review` step 4 reports a reviewer transcript that holds no `agent-core` body.
- A pre-build estimate put the change at about 1,000 lines.
- The copy would have sat within a couple hundred characters of the 19,000-character skill cap (`claude/.claude/hooks/check-skill-length.sh`), so Agent Core could have grown very little before hitting that cap.

## What worked

Single probe runs, relayed and not kept in this repo, showed the mechanism is workable:

- A user-level agent with `omitClaudeMd` and a preloaded user-level skill received the skill and not the user-level `CLAUDE.md`.
- An `@` import in an agent body does nothing.
- A line in the agent body telling it to read the project's instruction files recovers the project, local and `.claude/CLAUDE.md` files. An imported file comes back only when the line names it, and a parent-directory file never does.

## Why it was declined

1. **The saving is small.**
   - The pricing module reads a cache hit at 0.05 of the input price for the Sonnet and Opus models this repo uses (`_CACHE_READ_MULTIPLIER_OVERRIDES` in `claude/.claude/scripts/transcript_analysis/pricing.py`).
   - Each subagent spawn also pays a cache write, so the half costs something once per spawn as well as on every later request.
   - Two independent estimates put the switch's saving small next to a branch's total cost. After the startup calls the switch itself adds, the net is smaller. The figures stay private (`docs/private-project-redaction.md` § "A wider corpus goes to the owner, never into a public artifact").
2. **It adds failure modes that give no signal.**
   - A relayed single run, kept outside this repo, found that a `skills:` entry naming a missing skill is skipped with no error. That covers the missing case only. A disabled skill, a project setting that turns the skill off, and an open session across a `git pull` were never verified.
   - One relayed probe, kept outside this repo, ran on Claude Code 2.1.330 with the auto-compaction threshold lowered to 10% of the window. In that probe, a subagent's own compaction dropped a skill preloaded through `skills:`, and nothing re-injected it. No run at the default threshold was made. An invoked skill is a different case. One unrepeated reading found that it can survive a compaction (`docs/skill-part-loading-behavior.md` § "Earlier measurements carried forward"). A scan of reviewer transcripts found compaction in at least one run.
   - The `ready-for-review` check catches a persistent loss, such as a missing skill, only at step 4, after the reviews it audits. It cannot catch a one-off compaction, because the body stays in the transcript after a compaction drops it from context.
3. **The machinery outweighs the saving.** Ten agent files, a new skill, a sync test, a change to the review bench's allowed frontmatter keys, a startup section in each agent and the step 4 check, all for a saving the engineer judged not worth it. In their words, "this now seems like it's not worth it at all".

## What was not pursued

- **Trimming the `# Main session` half in place.** It reaches the main session, forks and every agent that loads the file, so each byte cut saves more than the same byte dropped by the switch. It needs its own plan. `cost-levers-considered.md` already names the always-loaded baseline as unsolved.
- **A pre-compaction hook that re-reads Agent Core.** A subagent's own compaction does fire `PreCompact`, `PostCompact` and `SessionStart` with source `compact`, each carrying the subagent's `agent_id` (`docs/skill-part-loading-behavior.md` § "After a compaction"). Nobody tested whether a hook can put a preloaded skill back, and no such hook was built.
- **Reviewers that persist across rounds.** Closed on 2026-09-06 on the gap between rounds; see the `reviewer-instance-continuation.md` section of [`cost-levers-considered.md`](../cost-levers-considered.md). A new proposal needs a new gap measurement.
- **An adherence benefit from a shorter file.** Nobody measured it, in either direction.

## Reopen condition

A measured change: a Claude Code release that delivers a per-agent instruction include that survives a subagent's compaction and fails loudly when missing, or a measurement showing the half costs materially more than this one found. Neither is expected to arrive on its own.

## Sources

- [`global-claude-md-agent-core-and-main-session-groups.md`](global-claude-md-agent-core-and-main-session-groups.md) — the two-group file layout the switch relied on.
- [`declined-sessionstart-additionalcontext-injection.md`](declined-sessionstart-additionalcontext-injection.md) — an earlier decline of a locally scripted delivery of the same rules.
