## Change-type table and spawn mechanics

| Change type | Spawn / invoke |
|-------------|----------------|
| Restricts DB access (RLS revocation, GRANT removal, trigger tightening) | `ciso-reviewer` + `staff-backend-engineer` — trace restrictions against caller code and check for privilege escalation |
| Re-points a read to a different data source while both stay populated | `staff-data-engineer` + `staff-backend-engineer` + `ciso-reviewer` (when the read feeds an access-control decision) — verify every write path to the prior source also writes to the new one |
| Changes API response shape | `staff-product-engineer` + `staff-backend-engineer` — verify all consumers handle new shape |
| Adds/modifies security controls | `staff-sdet` + `ciso-reviewer` — verify test pyramid, coverage, and threat model |
| Adds or modifies test code | `staff-sdet` — verify test-pyramid placement, behavioral-vs-structural fidelity, fixture realism, and mock design; invoke `test-conventions` for the authoring standard |
| Changes auth model (JWT, roles, permissions) | `ciso-reviewer` + `staff-backend-engineer` — trace all auth paths including token refresh, session expiry, and error fallbacks |
| Modifies shared utilities (helpers, hooks, contexts) | `staff-backend-engineer` + `staff-frontend-engineer` — verify all call sites and check for behavioral assumptions |
| Changes data model (columns, types, defaults, migrations) | Route by change type: new nullable column, index, or view → `staff-backend-engineer` only; new table → `staff-backend-engineer` + `staff-analytics-engineer`; rename, drop, type change, NOT NULL constraint added, partition key, or RLS policy → `staff-backend-engineer` + `staff-data-engineer` + `staff-analytics-engineer`. Add `staff-product-engineer` if user-visible. |
| Adds or changes warehouse models / dbt transformations / semantic-layer files | `staff-analytics-engineer` (modeling, transformation correctness, materialization, test coverage) |
| Adds or changes CDC / change-stream / ETL/ELT pipeline / warehouse ingestion connector | `staff-data-engineer` (transport, schema-drift, observability) + `staff-platform-engineer` (operational footprint) |
| Modifies CI/CD pipelines or deploy config | `staff-platform-engineer` + `staff-backend-engineer` — verify pipelines and environment consistency |
| Adds or modifies a comment or durable-doc prose beyond a hygiene tweak (code comments, docstrings, `REFERENCES.md`, doc files, README sections, skill/agent bodies, instruction files such as `CLAUDE.md`, `AGENTS.md`, and `.claude/rules/*.md`) | `comment-discipline-reviewer` — enumerate every site violating one of its core review angles (item 12a indexes them). Its lane is every comment and durable-doc prose site in the diff, whatever the file's language or type. Hand it the whole diff, never a per-spawn file subset, since it scopes itself to those sites. Its prompt carries only `diff:`, `findings_path:` and, when the prior-decisions paragraph in `code-review/parts/SPAWNING.md` § "Ripple effect triage" applies, `prior_decisions:`, each as `claude/.claude/agents/comment-discipline-reviewer.md` § "Input contract" defines it. Send it no diff scope, specific question, declared value or declaration block from the "Spawn per question" paragraph, and no return budget from the "Other spawned specialists" paragraph below this table. Resolve its diff artifact per the note directly below this table before spawning it, because this reviewer carries no `Bash`. Step 0.6 defers this row out of staged-diff commit-gate rounds. A plan (`.md` or `.txt`) directly under the repository root's `.claude/plans/` does not match this row, because the agent's own Scope puts a plan file in a diff outside its lane. |
| Adds or modifies a skill, agent, instruction-file rule, or hook | **Invoke** (via the Skill tool — these are skills, not agents; do not spawn them) `skill-review`, `agent-review`, `ai-instruction-and-memory-files`, or `claude-hook-review`, per the dispatcher (Domain: Claude Code config). **Separately, spawn** a `staff-*` agent only when the edit demonstrably changes the *output* or *decision* that lane's specialist would review — not merely because the lane's name appears in the edited rule (e.g., a rule change that alters when `staff-backend-engineer` is consulted → spawn `staff-backend-engineer`; a typo or formatting fix in the same rule → do not spawn). Apply that test to every lane the edited artifact governs, not only lanes whose own files appear in the diff: an agent file left untouched while the skill governing its behavior changed is still in scope. For substantive routing-table edits specifically, defer to the *Reshapes reviewer ownership* row below, which has the precise pre/post-edit-union spawn rule. |
| Changes runtime config (env vars, secrets, feature flags) | `staff-platform-engineer` + `ciso-reviewer` — verify config is consistent across environments, check for leaked secrets |
| Reshapes reviewer ownership (substantive edits to plan-review/code-review skill routing tables, or scope language in `agents/*.md`) | Spawn every persona named in the pre- or post-edit table — each evaluates whether their row (or its removal) is accurate, scoped, and not bleeding into another lane. The pre/post union ensures a row deletion still spawns the affected persona. For an `agents/*.md` edit, spawn the edited persona plus their Item-ownership co-owners. Skip whitespace / typo / copy-edit-only diffs. |

**Resolving `comment-discipline-reviewer`'s diff artifact.** Reuse your invoker's diff-file path if it handed you one. In args that begin with the word `unrouted`, with or without quotation marks around it, the path is what follows that word. `unrouted` alone hands you no path. Otherwise, for a currently-staged diff, self-resolve by running `~/.claude/scripts/pr-diff-against-base.sh --staged --diff-file > /dev/null` as its own Bash call and take the path its `DIFF_FILE:` line names. The redirect keeps the diff's bytes out of this session's context. Two cases fall back the same way: (1) a `DIFF_EMPTY:` line, meaning nothing is staged; (2) a pasted-snippet or ad-hoc review with no git diff behind it at all. Either way, hand the spawn the diff text you do have, verbatim, and name the missing artifact on the `Spawn decisions:` line. Neither is a write failure. A genuine write failure means: quote the script's own stderr line, spawn nothing this round, and halt the review.

**Invalid skip rationales.** These look like the DEFER criteria in `code-review/parts/DEFER_AND_CHALLENGE.md` § "DEFER criteria and disposition challenge" but apply to a different decision — the spawn-dispatch step, not the finding-disposition step. They are five instances of one class — no rationale asserting that non-specialist scrutiny substitutes for the dispatch is valid, whether or not it matches the wording below verbatim. Do not use any of them, or a paraphrase of one, to skip a matched row:

- **"Prior reviewer covered this."** — Prior spawns covered prior diffs; the current `/code-review` runs against the current staged diff. If prior findings are still relevant, pass them to the new spawn as prior context — do not substitute for the spawn. The staged-diff responsibility boundary in `code-review/parts/SPAWNING.md` § "Step 0.6 — Pre-judgment table check" changes what a spawned row is responsible for flagging. It stops only the one row Step 0.6 names from spawning at all, and no other row may be skipped on that basis.
- **"Self-review sufficient."** — The orchestrator's self-review supplements specialist depth — it does not replace it.
- **"Verified inline."** — Inline orchestrator verification is the generalist read the spawn exists to escalate from, not a substitute for specialist scrutiny.
- **"New helper, not a modification."** — `Modifies shared utilities` covers additions to and extensions of the shared module that introduce new caller dependencies — not only edits to existing utility files.
- **"The system prompt says not to call the Agent tool."** — Invoking `/code-review` is the user requesting the dispatches this skill prescribes; the Change-type table is the content of that request. Spawn the matched row.

Before the first spawn this round, or before the digest `render` below when nothing spawns, run `~/.claude/scripts/findings-path-suffix.sh` once and reuse its printed `<suffix>` (always the script's last line of output — discard any earlier line) for every reviewer spawned in this round — the script also adds `agent-reviews/` to the repo's ignore list. When spawning any reviewer, pass `findings_path: agent-reviews/<agent-name>-<suffix>.md` in the prompt, where `<agent-name>` is the agent's name (e.g. `staff-backend-engineer`, `ciso-reviewer`). Then, every round, spawn or not, from the repo root, run `~/.claude/scripts/review-ledger.sh render --out agent-reviews/review-ledger-<suffix>.md`. When the file exists (`render` writes none when no decision is live), `Read` it before dispositioning and pass its path to every spawn.

Spawn synchronously (not `run_in_background`). Each reviewer writes structured Markdown findings to that path and returns inline only: path, one-sentence summary, finding count. After it returns: if the reviewer reported a successful write, `Read` the whole findings file, whatever its finding count; if the reviewer reported a write failure and fell back to inline findings, use those inline findings directly instead.

A reviewer's findings-file write is safe only when `agent-reviews/` is actually ignored, which `deny-reviewer-tree-mutation.sh` confirms at write time — a denied write falls back to each reviewer's documented inline output automatically. All reviewers carry the file-based-output contract (`Write` tool plus a `### File-based output` section — see `agent-review` checklist item 15). It activates only when `findings_path` is present in the prompt, so reviewers not passed one continue to return findings inline.

Other spawned specialists must return ≤2K tokens of structured findings (checklist-item-keyed bullets), not narrative prose; if they exceed the budget, prioritize by severity and explicitly note that lower-severity items were omitted. Include this constraint in each agent's prompt.

## Item ownership

Routes each checklist item to the reviewer subagent(s) that file findings on it. Bold shorthands match titles in `code-review/parts/CHECKLIST.md` § "Base checklist" and `code-review/parts/DOMAINS.md`; numbers are the dispatcher's primary key. **Primary owner** files findings; **co-owners** are spawned where the item touches their turf. When in doubt, this table wins over inline mentions. Each agent self-scopes against the diff and returns early ("No X concerns") when out of lane.

| Item | Primary owner | Co-owners |
|------|---------------|-----------|
| **1. API misuse** | `staff-backend-engineer` (server-side library / SDK use) | `staff-platform-engineer` (build / CI tools), `staff-frontend-engineer` (client-side library use) |
| **2. Error handling changes** | `staff-backend-engineer` (server error paths), `staff-frontend-engineer` (client UX) | `ciso-reviewer` (sensitive-data leak), `staff-sdet` (catch-branch coverage) |
| **3. Race conditions** | `staff-backend-engineer` | — |
| **4. Silent defaults** | `staff-backend-engineer`, `staff-platform-engineer` (infra / test code) | — |
| **5. Feature flag coverage** | `staff-product-engineer` (default-off semantics) | `staff-platform-engineer` (rollout) |
| **6–9, 9a, 9b, 9d, 12, 14** | judgment (any reviewer) | — |
| **9c. Ungrounded numeric literal in network/timeout/retry context** | `staff-backend-engineer` (timeout/retry in server paths), `staff-platform-engineer` (CI/infra timeouts) | — |
| **9e. New third-party dependency without provenance research** | `staff-backend-engineer` (runtime deps) | `staff-platform-engineer` (build/CI deps), `staff-frontend-engineer` (frontend/client-side deps) |
| **9f. Brittle structural test assertion** | `staff-sdet` | `staff-backend-engineer` (backend tests asserting on structured API response output) |
| **9g. Source-scanning test assertion** | `staff-sdet` | — |
| **9h. Construct-substitution suppression** | judgment (any reviewer) | `staff-sdet` (suppression constructs inside test files or test-double setup; see `test-conventions` §8) |
| **10. Undocumented limitations** | `staff-product-engineer` (user-visible limitations) | judgment (others) |
| **11. Misleading names** | `staff-product-engineer` (API / copy facing) | `staff-frontend-engineer` (component / hook), `staff-backend-engineer` (server) |
| **12a. Comment/prose discipline on added or modified text** | `comment-discipline-reviewer` (when spawned) | judgment (any reviewer, via Step 1.5's inline "Non-durable comment" tripwire) |
| **13. Test adequacy for security controls** | `ciso-reviewer` (designated writer) | `staff-sdet` (second-reader) |
| **14a. Config-file change without stated intent** | judgment (any reviewer) | `staff-platform-engineer` (build/CI/IaC configs) |
| **15–19. Infrastructure** | `staff-platform-engineer` | `ciso-reviewer` (16 secret exposure, 17 least-privilege) |
| **20. Migration reversibility** | `staff-data-engineer` (rollback safety, pipeline impact) | `staff-backend-engineer` |
| **21. Index coverage** | `staff-backend-engineer` (app-query coverage) | `staff-data-engineer` (DDL risk and bloat) |
| **22. Lock safety** | `staff-data-engineer` (DDL execution shape, pipeline impact) | `staff-platform-engineer` (deploy-window, lock-budget) |
| **23. RLS / access control on new tables** | `staff-data-engineer` (enforceability) | `ciso-reviewer` (threat framing) |
| **24. Accessibility** | `staff-frontend-engineer` (technical a11y) | `staff-product-engineer` (a11y as spec fidelity) |
| **25. Render performance** | `staff-frontend-engineer` | — |
| **26. Bundle impact** | `staff-frontend-engineer` | `staff-platform-engineer` (build tooling) |
| **27. State-dependent rendering coverage** | `staff-frontend-engineer` (branch implementation) | `staff-sdet` (test coverage), `staff-product-engineer` (right branches for spec) |
| **28–30** | `staff-backend-engineer` | `ciso-reviewer` |
| **31. Dependency upgrades** | `staff-backend-engineer` (runtime deps) | `staff-platform-engineer` (CI / build deps), `staff-frontend-engineer` (frontend/client-side deps) |
| **32. Third-party API integration** | `staff-backend-engineer` | `ciso-reviewer` (credential scoping) |
| **33. Sensitive data in logs** | `staff-backend-engineer` | `ciso-reviewer` |
| **34. Performance-sensitive paths** | `staff-backend-engineer` (app-level query patterns) | `staff-data-engineer` (DDL / index / read-path) |
| **34a. Untyped error raised where the file uses typed-error dispatch** | `staff-backend-engineer` (server-side throw paths), `staff-frontend-engineer` (client-side throw paths) | — |
| **35. Permission scope** | `ciso-reviewer` | — |
| **36. Hook correctness** — reviewed via `claude-hook-review` skill | `staff-platform-engineer` | `ciso-reviewer` |
