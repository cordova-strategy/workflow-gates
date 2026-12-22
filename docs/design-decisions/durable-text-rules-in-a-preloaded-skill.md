# The durable-text rules live in a preloaded skill

*2026-12-19.*

The rules for code comments and durable in-repo docs live in `claude-skills/skills/durable-text/SKILL.md`, and `claude/.claude/CLAUDE.md` § "Durable text" points there. This record keeps only why.

**Why a skill.** The rules govern comments and durable docs only. In CLAUDE.md they would load into every agent that reads it, including agents that write neither. A `skills:` preload puts them in each agent that writes or reviews such text at startup. CLAUDE.md's byte cap (`GLOBAL_CLAUDE_MD_BYTE_LIMIT` in `claude/.claude/hooks/check-claude-md-length.sh`) left 64 bytes when this move was made. A skill body answers instead to `plugins/skill-management/skills/skill-review/SKILL.md` § "4. Length and the behavior test".

**Why name-only.** The skill's trigger surface is as broad as `error-handling`'s, `test-conventions`'s and `sql-query-conventions`'s, which `docs/skills.md` § "Skills (slash commands)" gives as the reason they are name-only. Leaving it `on` would put its description in every session's skill listing, `general-purpose` included. The preload and `/code-review`'s by-name load are its reach.

**Who preloads.** `claude-skills/skills/tests/test_durable_text_skill.py` names the exempt agents and why, and every other agent preloads. A new agent file fails that test until someone decides which it is.

**The main session.** `claude-skills/skills/code-review/SKILL.md` § "Step 1.5 — Judgment-activation pass" loads the skill before any commit, and `comment-discipline-reviewer` re-checks durable text in a fresh context. Before that load, the main session's own edits carry none of the rules. A line under `# Main session` telling the main session to load the skill, a hook on its inline edits, and a bar on inline edits were considered and not adopted, because the load step and the reviewer already meet every commit.

**The overlap with the prose rules.** `claude/.claude/CLAUDE.md` § "Prose and Output Format"'s "One idea per sentence" and the skill's "Split multi-fact comments" now span two load paths. Every agent that preloads the skill also loads CLAUDE.md, and the comment-scoped bullet carries the explicit-list remedy the general rule lacks. The overlap stays under CLAUDE.md's small-duplicated-value exception.

**Token cost.** `docs/cost-levers-considered.md` rejects a `skills:` preload as a token lever. This placement is not one: an agent that preloads the skill carries the same text CLAUDE.md would give it.
