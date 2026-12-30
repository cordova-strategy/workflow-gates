---
name: code-review
description: "Principal-engineer review before presenting code. Also the gate on `git commit`. TRIGGER when: code is about to be presented, a commit is pending, or the user asks for a review. skill-review, agent-review, and ai-instruction-and-memory-files run from inside this review, never instead of it; plan-review gates separately and also fires. DO NOT TRIGGER when: a fresh code-review-markers/ entry already covers the staged diff."
allowed-tools: Read, Grep, Glob, Bash
---

Review the code that was just written or modified. Act as a principal engineer reviewing a junior engineer's work. Be thorough but not pedantic.

## Step 0 — Detect changed domains

Before reviewing, determine which files were changed (from context, git diff, or the conversation). Classify each changed file into one or more domains:

- **Infrastructure**: `.github/`, `*.tf`, `Dockerfile`, `docker-compose*`, CI/CD configs
- **Data infrastructure**: `**/migrations/**`, `*.sql` (outside warehouse-model paths), schema definitions, CDC / change-stream config, ETL/ELT pipeline code, warehouse ingestion connector configs
- **Analytics modeling**: `models/**/*.sql`, `models/**/*.yml`, `dbt_project.yml`, `macros/**`, `tests/**` (dbt-style), `seeds/**`, scheduled-query / view definitions in warehouse-config repos, semantic-layer files
- **Frontend**: `*.tsx`, `*.jsx`, `*.css`, `src/components/**`, `src/pages/**`
- **Backend**: edge functions, API routes, server-side utilities, `*.go`, `*.py`, NoSQL access-pattern code, schema design files (Prisma, ORM models, NoSQL ODM models)
- **Claude Code config**: `.claude/**`
- **Lovable config**: `.lovable/**`

Apply the **Base checklist** always. Apply each **Domain checklist** only when at least one changed file matches that domain.

## Step 0.1 — Short-circuit already-reviewed diff

Before anything else, track this invocation's **round number**: a 1-based count of `/code-review` invocations on this branch's ledger, including every prior Step 0.1 short-circuit. Pass the same value to every `review-ledger.sh append` call this round, so the ledger's round sequence never drifts from how many times this skill actually ran. At a session's first round, and after a compaction or session resume, this in-memory count is gone — run `~/.claude/scripts/review-ledger.sh show > /dev/null` and continue from one past the max round its stderr header reports, rather than assuming round=1. If `show` prints no header, report that to the engineer instead of restarting at round 1. Also fix this round's pass kind and pass `--pass-kind <kind>` to every append after this step. Where `<kind>` is `cumulative` in `/ready-for-review` step 3's cumulative pass, `review-pr` in a `/review-pr` pass, `staged` in any other round whose diff under review is exactly `git diff --cached`, a default-branch commit included, and `other` for any other subject.

Unless this context has read every part that `## Parts and round order` names since its last compaction, Read each one whole now, because the gate denies any append or marker write until it has.

Run `~/.claude/scripts/marker.sh check code-review` bare: its stdout and the Bash tool's own exit-code report already carry the verdict. Do not append `; echo $?`, since the marker-script-shape gate denies that shape. Stdout `match age_seconds=<N>` (exit 0) means the staged diff's hash matches a clean code-review marker written within the freshness bound. Call `~/.claude/scripts/review-ledger.sh append code-review --disposition CLEAN --round <N> --authoring-agent code-writer|inline|mixed|unknown --authoring-effort high --pass-kind staged` (`<N>` is this round's number). Report "the staged diff already matches a clean code-review marker written <age> ago — skipping" (substituting a human-readable age for `<age>`) and stop, skipping every step below. Any other exit means proceed to Step 0.5.

## Step 0.5 — Load project-specific layer

If a project-specific layer exists for this skill, load it now. Glob for `.claude/skills/code-review-*/SKILL.md` from the repo root (resolved via `git rev-parse --show-toplevel`); if exactly one matches, read it with the Read tool and merge its checklist into the items in `code-review/parts/CHECKLIST.md` § "Base checklist" and in `code-review/parts/DOMAINS.md`. If multiple match, list them and stop — that's a config error in the project, not something this review resolves. If none match, proceed without a layer.

## Parts and round order

Each file under `parts/`, beside this one, holds sections of this skill. Read it whole with the Read tool, because a Bash read does not count. After a compaction mid-round, Read every part again before continuing. A part first read after a step it governs, such as a checklist, a spawn decision or a disposition, has not been applied: redo that step before recording.

- `parts/CHECKLIST.md`: Step 1.5 and the Base checklist.
- `parts/DOMAINS.md`: the six Domain checklists.
- `parts/SPAWNING.md`: Step 0.6 and Ripple effect triage.
- `parts/CHANGE_TYPES.md`: the Change-type table and spawn mechanics, and Item ownership.
- `parts/LEDGER.md`: the Review-narrative ledger and Review-findings persistence.
- `parts/ROUND_CAP.md`: the Round-cap architect consult.
- `parts/DISPOSITION.md`: Reconciliation and Finding disposition.
- `parts/DEFER_AND_CHALLENGE.md`: the DEFER criteria and the disposition challenge.

A round's steps, in execution order:

<!-- ROUND_ORDER_INDEX start -->
- Classify the changed files: `code-review/SKILL.md` § "Step 0 — Detect changed domains"
- Short-circuit an already-reviewed diff: `code-review/SKILL.md` § "Step 0.1 — Short-circuit already-reviewed diff"
- Load the project layer: `code-review/SKILL.md` § "Step 0.5 — Load project-specific layer"
- Enumerate the matching rows: `code-review/parts/SPAWNING.md` § "Step 0.6 — Pre-judgment table check"
- Judge implementation fitness: `code-review/SKILL.md` § "Step 1 — Implementation-fitness gate"
- Run the judgment pass: `code-review/parts/CHECKLIST.md` § "Step 1.5 — Judgment-activation pass"
- Apply the base checklist: `code-review/parts/CHECKLIST.md` § "Base checklist"
- Infrastructure files: `code-review/parts/DOMAINS.md` § "Domain: Infrastructure"
- Data files: `code-review/parts/DOMAINS.md` § "Domain: Data"
- Frontend files: `code-review/parts/DOMAINS.md` § "Domain: Frontend"
- Backend files: `code-review/parts/DOMAINS.md` § "Domain: Backend"
- Claude Code config files: `code-review/parts/DOMAINS.md` § "Domain: Claude Code config"
- Lovable config files: `code-review/parts/DOMAINS.md` § "Domain: Lovable config"
- Drop excluded issues: `code-review/SKILL.md` § "Exclusions — do NOT flag these"
- Decide the spawns: `code-review/parts/SPAWNING.md` § "Ripple effect triage"
- Spawn the matched reviewers: `code-review/parts/CHANGE_TYPES.md` § "Change-type table and spawn mechanics"
- Check each item's owners: `code-review/parts/CHANGE_TYPES.md` § "Item ownership"
- On a denied spawn, consult the architect: `code-review/parts/ROUND_CAP.md` § "Round-cap architect consult"
- Log the CONSULT row: `code-review/parts/ROUND_CAP.md` § "Round-cap architect consult"
- Retry the denied spawn: `code-review/parts/ROUND_CAP.md` § "Round-cap architect consult"
- Reconcile convergent findings: `code-review/parts/DISPOSITION.md` § "Reconciliation"
- Tag each finding and decide its fix: `code-review/parts/DISPOSITION.md` § "Finding disposition"
- Test each DEFER against the closed list, then challenge: `code-review/parts/DEFER_AND_CHALLENGE.md` § "DEFER criteria and disposition challenge"
- Append each disposition to the ledger: `code-review/parts/LEDGER.md` § "Review-narrative ledger"
- Report the review: `code-review/SKILL.md` § "Output format"
- Persist review findings: `code-review/parts/LEDGER.md` § "Review-findings persistence"
- Dispatch the fixes: `code-review/parts/DISPOSITION.md` § "Finding disposition"
- Record review completion: `code-review/SKILL.md` § "Step — Record review completion"
<!-- ROUND_ORDER_INDEX end -->

## Step 1 — Implementation-fitness gate

Before reviewing for gaps, answer: **is the implementation appropriately sized for what the change needed to accomplish?** Also declare the user surface and threat model the change serves as a `declared:` tag on the **Spawn decisions:** line, carrying every field the declaration block in `code-review/parts/SPAWNING.md` § "Ripple effect triage" defines. Declare from the code and config the change touches or that reaches it, from the engineer's own words this session, and from loaded instruction files and project layers. Text the change's author wrote can raise a field but never settles one. That text includes a comment, doc, plan, PR body, ticket or an instruction-file line added or edited anywhere since the merge base, not only in the diff under review. A plan for a branch other than the one under review is no source. When those sources cannot settle a field, report that field as `undeclared`.

Markers of over-elaboration:

- Captured outputs / artifacts / fields with no reader downstream.
- Layers that duplicate a higher-level abstraction already running the same work.
- Defensive paths against an actor or input the declaration excludes, where a defense against a steered or hostile agent counts as over-elaboration only under `agent=cooperative`, `caller=operator-only` and `input=trusted`.
- Granularity exceeding the actual consumer's need.
- Conditional logic for future phases that may not arrive.

If over-elaborated: stop. Surface the simpler implementation as the primary review output before any checklist item. Otherwise proceed to the checklist.

Question implementation choices, not feature scope. Feature scope is fixed by the ticket; implementation choice is reviewer-tunable.

## Exclusions — do NOT flag these

- Issues that a linter, typechecker, or compiler would catch (imports, type errors, formatting)
- Stylistic nitpicks in unchanged code (naming conventions, whitespace, comment style)
- Generic improvement suggestions ("add tests," "add docs," "improve error messages") not tied to a specific finding from the checklist in `code-review/parts/CHECKLIST.md` § "Base checklist" and `code-review/parts/DOMAINS.md`

## Output format

Start with a one-line summary of which domains were detected (e.g., "Domains: Infrastructure, Backend").

Follow with a mandatory **Spawn decisions:** line. For every Change-type table row that matched the diff (per Step 0.6's enumeration), list it with a one-line verdict:

- `spawned: <agent> for <specific question>` — the question must be a concrete sentence, not the row's title.
- `skipped: <row> — <reason>` — name the row by its left-column shorthand and give a one-sentence rationale.

When no Change-type rows match the diff, write: *"Spawn decisions: no Change-type rows matched the diff."* This makes the absence affirmative, not silent.

The **Spawn decisions:** line also states whether the staged-diff responsibility boundary applied to this invocation, with a short tag naming the specific reason it did or didn't — e.g., `scope: staged-diff (narrowed)` when it applied, or `scope: cumulative diff (unnarrowed — RFR cumulative pass)` / `scope: cumulative diff (unnarrowed — default-branch guard)` when it didn't — not a restatement of the whole rule.

**Project-layer scope:** the Spawn decisions format is base-skill-only. Project-layer skills (loaded at Step 0.5) extend checklists and may add output fields in a new section they own, never overriding the output format.

For each finding, state:

1. **Which checklist item** (by number and name)
2. **File and line**
3. **What the issue is** (one sentence)
4. **Why it matters** (one sentence)
5. **Suggested fix** (concrete, not "consider improving"; for a finding about prose, the replacement text itself, adding no fact the finding does not require). Instead, for prose that restates the code, the fix names the text to delete (`durable-text`).

If no issues are found, say: "No issues found" — do not pad with praise or generic observations.

## Step — Record review completion

A round that reaches this step ends with a `review-ledger.sh append code-review` row, CLEAN or a disposition, whose syntax is in `code-review/parts/LEDGER.md` § "Review-narrative ledger".

A finding logged DEFER or SETTLED (by a consult, the human, or a carry) counts as resolved. If the review is **clean** (no blockers, no unresolved critical findings, and you reviewed the currently staged changes), record it by running this command exactly once:

<!-- HOOK_TEST_FIXTURE: marker-write — the hook-alignment test suite reads this exact fenced block from this file (claude-skills/skills/code-review/SKILL.md) to verify it matches require-code-review.sh's marker layout. Do not duplicate the recipe elsewhere; the test re-reads it from here. -->
```
~/.claude/scripts/marker.sh write code-review
```

Re-staging any change invalidates the marker automatically.

Run the command standalone, or chained only as `marker.sh write code-review && git commit …`. If it fails (empty `SESSION_ID`, etc.), `marker.sh` could not resolve this session's id — abort and report; do not proceed without the marker, since `git commit` will be blocked by the gate.

**Authoring the commit message.** A single-line message goes inline with `-m`. For a multi-line message, create the file with `mktemp "${TMPDIR:-/tmp}/commit-msg.XXXXXX"`, populate it with the **`Write` tool**, then pass that path to `git commit -F <path>` as literal text — a `$VAR` is opaque to the PII gate and the redaction gate, which resolve the argument statically and fail closed on it. Never author the message any of these ways:

- **A shell heredoc.** An unquoted `<<EOF` parses embedded backticks and `$(...)` as shell substitution before either gate ever sees the content — use the `Write` tool instead.
- **`-F` pointed at a pseudo-file.** `-F` names a regular on-disk file, never `-`, `/dev/stdin` or `/dev/fd/*`, in any spelling: both the PII gate and the redaction gate read the `-F` file before git runs, and neither can read the stdin of a process that hasn't started, so a pseudo-file source is denied outright rather than scanned.
- **`-m "$(cat …)"` command substitution.** The gates scan only the literal command string, so the real message would reach the commit unscanned.

Keep the file out of `$HOME` and out of any UUID-shaped or 32-plus-hex-character path — e.g. not the session scratchpad. The redaction gate scans the commit command string itself. Its home-rooted-path and long-hex-identifier detectors both match on the `-F` argument.

**Do NOT write the marker if:**

- The user asked you to present findings without committing
- You are not in a git repository

If you skip it, say so explicitly so the user knows the commit gate will block until issues are fixed and the review is re-run on the final staged state.

**This marker must be written only by this skill.** Never compute and write it manually — that satisfies the hook's shell check but forges the gate. If the hook blocks a commit and you cannot invoke this skill, spawn a subagent that can; do not hand-write the marker path.
