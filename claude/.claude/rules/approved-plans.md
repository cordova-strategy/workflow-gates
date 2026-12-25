---
paths:
  - "**/.claude/plans/**"
---

## An approved plan is a record

Once the engineer approves a plan under `.claude/plans/`, do not make either of these edits unless the engineer asks for it:

- reword, trim or restructure the plan's text to improve its prose;
- update a claim that was true at approval to reflect a change that evidence shows came after approval.

This rule bars no other edit. A commit that includes the plan file counts as a sign the engineer approved it.

When the engineer decides to split an approved plan's design into several PRs, or to change that split or the PRs' order, the decision asks for every edit that makes the whole plan match it. As `/plan-it` describes, `plan-architect` writes the edits from `## Approach` down. The session then writes the rest, including the `Series:` line and any PR list under it, and adds that line if the plan has none. Once `/plan-review` approves the edits, commit them so that the plan's own PR carries them. Once that PR has merged, the decision asks for no edit to the plan. Ask the engineer before splitting the design or changing the split or the order yourself, and before committing a PR order they have not decided.
