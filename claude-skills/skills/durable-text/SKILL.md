---
name: durable-text
description: >
  Rules for code comments and durable in-repo docs.
  TRIGGER when: writing, editing or reviewing a code comment, docstring or
  durable in-repo doc (REFERENCES.md, doc files, README sections, skill and
  agent bodies, instruction files). On skill bodies, agent bodies and
  instruction files, use it alongside skill-review, agent-review or
  ai-instruction-and-memory-files, not instead of them.
  DO NOT TRIGGER when: drafting a PR body or commit message (use
  pr-description); writing a handoff note (use handoff); tightening drafted
  prose (use tighten-prose); deciding which memory or instruction file a
  rule belongs in (use ai-instruction-and-memory-files); the prose of a chat
  reply, ticket comment or plan file, apart from text a plan writes out for a
  file.
user-invocable: false
---

### Durable text

#### Where to put it

- **Place prose where its reader and altitude match.** Not a README deep-dive, an agent-spec FYI, or a skill-body doc back-reference — the fix is relocation, not deletion.

#### In a plan

A plan states what prose in a file must say and leaves the wording to whoever edits the file. This covers a description string and a doc passage.

- For an existing docs-page or README entry the change affects, a plan says only which entry in which file is rewritten, even where the design needs the entry to tell its reader something.
- A plan orders no comment or docstring content, except to correct, reword or remove existing text, or as the next bullet allows.
- The plan writes text out for a file only beside the name of what fixes its wording:
  - the engineer, in the words an `[engineer-verified: "<quote>"]` row quotes;
  - an existing tool or test that parses or pins the string;
  - an agent that follows the text as instructions, such as a skill or agent body, an instruction file or a hook message. This case never covers a comment or docstring.
- A quote of text the change replaces or removes is not text written out for a file.
- The plan's Verification compares file text with plan text only in the first two cases.
- A plan's order for what a doc file (a README, a file under `docs/`, or a changelog) says names only what the design needs that file to tell its reader. What it orders there meets this skill's rules as text at that file, "Where to put it" and "Don't restate the code" included.

#### When to write it and what to include

Code comments and durable in-repo documentation (REFERENCES.md, doc files, README sections) must be readable by a future contributor who has not read the PR description, commit message, or planning document. §Durable text governs comments and durable docs only — PR body and commit-message conciseness is `pr-description`'s concern. In particular:

- **No PR-defined terminology** (e.g., "Defense A", "Action 6", "Pattern C"). If a label is meaningful it must be defined in code or named explicitly — not in a comment or doc that depends on context outside the file.
- **Self-test:** if you can't write the content such that it survives the PR being merged and the description being lost, don't write it. For example, no "used to be X" / "was Y before" framing, no upgrade note for the change and no comparison with an earlier version. What changed, and any step it asks of users, belongs only in the commit message, PR body or plan file, or in a record the repo keeps for changes, such as a changelog, migration guide or decision record.
- **No auto-memory citations.** Auto-memory is per-user and per-machine, so a `feedback_*.md` reference resolves for no other reader. Cite the `CLAUDE.md` line, skill body, or doc that states the rule instead. If none does and the rule is general, put it there first.
- **Don't restate the code.** A comment or docstring states only what is non-obvious from the code: what its name, signature, branches, types and tests show is obvious. A feature doc owes its user only the choices they make and what each gets them in typical use. Delete a restatement: a shorter or corrected restatement still restates.
- **One line, not a paragraph.** State the non-obvious constraint in one sentence — a multi-paragraph rationale block means the comment is doing the PR description's job; trim narration.
- **Split multi-fact comments.** State each non-obvious fact as its own sentence rather than chaining several into one run-on via semicolons, dashes, and parentheticals — a reader shouldn't have to parse a whole sentence to find where one fact ends and the next begins. When the facts are genuinely parallel (a set of gaps, conditions, or exclusions of the same kind), use an explicit list, one item per fact, instead of nesting them as asides in unrelated prose. Tightly coupled facts (a cause and its effect, or a claim and its hedge) may share a sentence.
