---
paths:
  - "**/.claude/plans/**"
---

## An approved plan is a record

Once the engineer approves a plan under `.claude/plans/`, do not make either of these edits unless the engineer asks for it:

- reword, trim or restructure the plan's text to improve its prose;
- update a claim that was true at approval to reflect a change that evidence shows came after approval.

This rule bars no other edit. A commit that includes the plan file counts as a sign the engineer approved it.

When the engineer decides to split an approved plan's design into several PRs, or to change that split or the PRs' order, the decision asks for every edit that makes the whole plan match it. Once the plan's own PR has merged, the decision asks for no edit to the plan.

Ask the engineer before you do either of these:

- split the design, or change the split or the PRs' order, yourself;
- commit a PR order they have not decided.

Make the edits in this order:

1. As `/plan-it` describes, `plan-architect` writes the edits from `## Approach` down.
2. The session writes the rest, including the `Series:` list in the format that `/plan-it` gives, and adds one if the plan has none.
3. Once `/plan-review` approves the edits, the session commits them so that the plan's own PR carries them.
