---
paths:
  - "claude/.claude/scripts/cursor-adapter/**"
  - "docs/cursor-adapter.md"
  - ".claude/plans/cursor-adapter*.md"
---

## Cursor adapter parity

Cursor behaves as Claude Code does wherever the vendor allows, and a gate or deny that cannot reach parity under Cursor is raised to the engineer as an open decision before it ships.
Where the vendor allows parity, a gate may be stricter than under Claude Code only when that makes its code simpler.
The goal and its documented differences live in `docs/cursor-adapter.md` § "Parity with Claude Code".

## Cursor adapter threat model

Reviews of adapter changes declare `agent=cooperative` and take `input` from the evidence, since the shim parses payload content that a steered agent can shape.
Do not add or widen a Cursor adapter gate against an agent's own edits to hook, gate or guardrail files, except to cover a file-writing tool that Cursor adds or renames.

## Cursor test sittings

- Do not plan or run a verification step or acceptance run under `agent -p --force` or the IDE's Run Everything, even one an existing plan lists.
- Give the engineer the working folder, which conversation to use and each full prompt. Read that conversation's results from disk yourself, starting from `docs/cursor-adapter.md` § "Conversation transcripts". Ask only for what is not on disk, such as approval cards.
