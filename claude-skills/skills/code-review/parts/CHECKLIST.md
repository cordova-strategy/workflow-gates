## Step 1.5 — Judgment-activation pass

Load the `durable-text` skill if absent. Check the diff against it and CLAUDE.md §Engineering Judgment and §Working Style: loading is not applying. The tripwires below fire on **diff surface**, not on internal reasoning, so they catch judgment-class defects even when the author's reasoning reads as coherent:

- **Unverified external-state claim** — the diff or its commit message asserts state the author cannot observe (which env vars or secrets exist, CI/config contents, whether a migration was already applied, git blame or authorship, that a referenced file exists on `main`) without tool output or an explicit "unverified" flag. Default to flag — the model cannot observe external state by reading source files.
- **Out-of-scope file edits** — files changed that the stated task did not require, especially copy, comment, or cosmetic edits on unrelated files. Distinct from item 14 (don't *fix* unchanged code): this is having *edited* what was out of scope. When the plan named for this branch's slug exists under `.claude/plans/`, a changed file its Critical files section does not name as a path to create or modify is a blocking stop-and-ask to the human, even when the change needs the file, which overrides CLAUDE.md Axis 1's required-edit carve-out. A reuse citation is not a listing. A listed directory or glob covers what it contains. The plan itself and a file a merge from the default branch brings in are exempt. Record a yes per `plan-it/SKILL.md` § "Step 5 — Architecture design". A no unstages that file, which stays on disk. Ask the human how to handle what the file served. Do no rework of your own.
- **Preserved-record edits** — edits to already-applied migrations, changelog or incident records, or anchor fixtures.
- **Non-durable comment** — a new or modified comment that narrates PR/incident history, references "this diff," or re-litigates a rejected alternative at length, rather than stating a durable fact about the code. This check always runs inline, regardless of whether `comment-discipline-reviewer` (checklist item 12a) is spawned for exhaustive enumeration.
- **Stale claim in unchanged prose** — find a comment or durable-doc passage the diff leaves unchanged that still states the old contract of a name the diff changed: read the changed files' own comments, then `Grep` the repository for each such name's literal token.
  - Trigger: the diff renames or removes a name other code or docs refer to (an exported function or class, CLI flag, config key, environment variable, file path, script, hook or heading), or changes what one accepts, returns, prints, exits with, allows or defaults to.
  - Hit: counts only in prose that describes that name.
  - Never a hit: a record, meaning a class "Preserved-record edits" names, a plan under `.claude/plans/`, or a design-decision record with a dated provenance line.
  - A diff changing no such name searches nothing.
  - Classification: a hit the change makes false is a defect the change causes (Step 0.6's causal-reach rule), not an item 14 pre-existing issue. Its fix takes the new value from the changed code or deletes prose restating the code.
  - This check always runs inline, including rounds where Step 0.6 defers `comment-discipline-reviewer`.

## Base checklist

Evaluate the code against each item. Only flag items where there is a concrete issue — do not flag items just to show you checked them.

**Read every changed file fully, including generated ones.** Generated files (Supabase types, OpenAPI clients, GraphQL codegen) need the same scrutiny — runners like Vitest+esbuild strip types without validating, so npm warnings or build noise can leak into the file head undetected. Check `head -5` of generated files even when tests are green.

### Correctness

1. **API misuse** — Are libraries, frameworks, and language APIs used as designed? Flag any reliance on accidental or undocumented behavior (passing invalid arguments that happen to work, using internal methods, relying on side effects of unrelated calls).

2. **Error handling changes** — Are there catch blocks, fallback defaults, or error handlers that hide failures the caller would want to know about? Empty catches, catch-and-return-null, and catch-and-log-only are all suspects. If this change modifies error/fallback behavior, trace the error paths — most production incidents come from changed catch blocks and silent fallbacks, not happy-path logic. If the change touches error response shape, code namespace, or call-site mapping, invoke the `error-handling` skill for the standard.

3. **Race conditions** — Is shared mutable state accessed concurrently without synchronization? Check module-level variables, singletons, caches, and lazy-init patterns.

4. **Silent defaults for unexpected values** — Does the code silently substitute a default for an unexpected value (unknown enum variant, unrecognized config key)? In infrastructure and test code, prefer throwing over guessing.

5. **Feature flag coverage** — If the change adds or modifies feature flags or conditional rollout logic, are all flag states tested? Check for stale flags that are always-on/always-off and should be removed; verify the default-off state doesn't break existing behavior. For where the toggle should live in the first place, invoke the `feature-flags` skill.

### Hygiene

6. **Dead exports** — Are there exported types, functions, or constants not imported by any other file? Check with grep before flagging.

7. **Unnecessary wrappers** — Are there functions that simply delegate to another function without adding logic, type narrowing, or meaningful naming? The same principle applies at module level: if a file's entire post-refactor content is re-export statements from a single other module (and it no longer holds any unique declarations), suggest deleting the shim and updating importers directly. This is not a breaking change if all callers are in the same repo.

8. **Inline business logic where a library method exists** — Is there hand-rolled logic (regex parsing, string manipulation, date math, data structure ops) where the project's existing dependencies already provide a tested function for the same thing?

9. **Repeated in-house logic that should be extracted** — Is the same non-trivial logic block (≥~5 lines, or any block with semantic identity beyond formatting) repeated in three or more sites in this codebase, where a single shared helper would carry the same behavior? The default threshold is three instances, but it's a default, not a floor or ceiling: extraction can be right below it for a single domain concept, and wrong above it when the repetition is coincidental rather than semantic. Suggest the extraction site (`_shared/<helper>.ts`, `lib/<helper>.ts`, or the codebase's established shared-utility location) and name what the helper should encapsulate, not just "DRY this up." Carve-out: in test code, at two sites and whatever the size, flag a second test file's copy of a helper or of setup steps whose details its assertions do not depend on, and a value two test files must keep equal, such as fixed text or a fixed number the code under test emits or parses outside its process, even when each file spells it inline or only asserts it. A result each test works out from its own input, such as `"3 items"` from `render(3)`, is not such a value. Point to one shared definition, spelling out such fixed text or number there, or taking it from a source the code under test does not read, rather than deriving it from that code or from where that code gets it, per `test-conventions/SKILL.md` § "6. Test data". Outside those cases test code is DAMP, so do not flag repeated inline arrange/assert blocks unless they obscure the test's intent.

9a. **Repeated domain discriminants without a shared type** — Is the same string literal representing a domain concept (tier, role, status, event type) used as a discriminator at 3 or more sites without a shared named type? Flag and suggest the language's idiomatic named-type construct (TypeScript string-literal union, Java/Kotlin/C# enum, Python `Literal[...]` or `Enum`, Rust enum, Go typed-string constant set) declared at the canonical module for that domain, with call sites replaced by the named type. Neither count nor replace a test's use of a value the code under test emits or parses outside its process, since importing the type from that code would make the test pass whatever the value.

9b. **Unnamed semantic bounds in slicing/truncation** — Does the code pass a bare numeric literal as a length, prefix, or offset bound when slicing, truncating, or windowing a string or collection in non-test code? If the number represents a semantic bound (prefix length for redaction, maximum field width, ID segment length), it should be a named constant expressing the intent, not a bare number. Suggest a named constant at the shared-utility level if the bound is used across files, or at the top of the file in the language's idiomatic constant declaration if local.

9c. **Ungrounded numeric literal in network/timeout/retry context** — Does the diff introduce a bare numeric literal as a timeout, retry count, interval, or network parameter without a citation of the vendor or protocol documentation that specifies the value? Flag and require a primary-source citation or a named constant with a link in a comment.

9d. **Lint or type-check suppression without rationale** — Run a literal text search of the diff for suppression tokens (`eslint-disable`, `@ts-ignore`, `@ts-expect-error`, `# noqa`, `# type: ignore`, `//nolint`, `# pylint: disable`, `istanbul ignore`); do not rely on noticing directives during read-through. For each hit the diff adds: is there a one-line comment naming the alternative considered and why it does not apply? Flag — presence of a reason, not its quality, is the check.

9e. **New third-party dependency without provenance research** — Does the diff add a new runtime or dev dependency (any package.json, requirements.txt, go.mod, Cargo.toml addition) without evidence of vulnerability-history and maintenance-health research? Flag and require the source-of-choice rationale to be named (in the PR description, a comment, or a commit message note).

9f. **Brittle structural test assertion** — Does the diff add a test that asserts on specific field values in runtime/structured output (log lines, JSON, XML, generated config) by applying regex or string-matching to raw text rather than (a) parsing with a library and asserting on the resulting object, or (b) calling the production parse/validate function? The regex re-implements logic the code owns: the test passes when production parsing is broken and breaks on format changes. Does not apply when the assertion only checks the output's format envelope (e.g., that the output is valid JSON or matches a known line format) rather than asserting on specific field values — that is a legitimate format-contract test. See `test-conventions` §9.

9g. **Source-scanning test assertion** — Does the diff add a test that reads a source, DDL, or generated file as a string and regex-matches or substring-matches against its literal text rather than executing the code and asserting on observable behavior? Reading source proves the literal text exists, not that it runs, is reachable, or behaves correctly; the assertion passes on dead code and fails on cosmetic renames. See `test-conventions` §9.

9h. **Construct-substitution suppression** — Does the diff silence a warning via a language construct rather than a directive — `void` applied to a promise in an async/dispatch context, an empty catch, a broad type assertion, an unused-variable rename that hides a real value? Check whether the construct introduces its own defect class or is itself flagged by standard analyzers under stricter reliability configurations — either way it hides the signal without handling the condition, equivalent to a disable directive minus the rationale comment. Prefer explicit handling: an explicit catch, or an intentional, named fire-and-forget wrapper. For casts reaching mock state in test files, `test-conventions` §8 names the prescriptive fix (the framework's typed mock accessor) — prefer that over a rationale-commented cast.

### Clarity

10. **Undocumented limitations** — Can even a rare case in the code's typical use break an assumption or constraint invisible to future readers, such as handling only the first element?

11. **Misleading names** — Do function or variable names promise more or less than they deliver? A `validateUser` that only checks one field, an `allItems` that holds a filtered subset.

12. **Stripped WHY comments** — In modified files, were comments documenting a non-obvious constraint, subtle invariant, bug workaround, or surprising behavior deleted? Stripping these regresses documentation that the original author judged worth keeping. A preference for minimal comments governs whether to *add* one; it does not authorize bulk removal during unrelated edits. Apply the same WHY test to existing comments: keep if it meets the standard, remove only if it restates WHAT the code does. Check `git diff` for deleted comment lines in changed hunks.

12a. **Comment/prose discipline on added or modified text** — Does a new or modified comment or durable-doc paragraph violate `durable-text`, CLAUDE.md §Prose and Output Format's "Lead with the answer", "Shape follows content", and "One idea per sentence" bullets, §Engineering Judgment's single-source-of-truth and "Quantitative or causal claims in prose" bullets, or §Working Style's "Be precise" bullet?
   - Comment verbosity — a multi-paragraph rationale where one line suffices
   - Multi-fact comment structure — several independent facts chained into one run-on instead of split or listed
   - Paragraph readability — parallel rules stacked as sentences, or an instruction placed after its rationale or exception
   - Prose at the wrong altitude — for its reader
   - Prose restating the code — a comment, docstring, or doc passage stating what the code shows
   - PR-defined terminology
   - "Used to be X" framing
   - Survives-the-PR self-test on durable-doc content — a durable-doc paragraph that fails it
   - Restated canonical rule — a record-style doc paragraph restating a rule stated canonically elsewhere instead of citing it
   - False or unsourced claim — a claim its subject contradicts, or a number or causal claim naming no source

### Security

13. **Test adequacy for security controls** — Does each control that `test-conventions/SKILL.md` § "Security controls require both allow and deny paths" covers have one allow test and one deny test, however many arms or sites enforce it? This overrides the general "add tests" exclusion.

### Scope discipline

14. **Pre-existing issues in unchanged code** — If you notice issues in code NOT written or modified in this change, flag them in a separate "Pre-existing issues" section. Do NOT fix them — informational only, out of scope.

14a. **Config-file change without stated intent** — Does the diff change a project config file (build config, tooling config, dependency manifest, lockfiles — `package-lock.json` and equivalents, compiler/analyzer options, infrastructure-as-code such as Terraform or Kubernetes manifests) without its intent being evident — an inline comment where the format allows comments, or an explicit mention in the PR description or commit message? A config diff reads as structural; a reviewer cannot distinguish intentional cleanup from accidental deletion without stated rationale. Flag when neither exists. When the changed file also matches an Infrastructure-domain item (15–19) and the finding content overlaps (the same permission/trigger/idempotency delta), report once under the more specific item and note the missing rationale there — reserve 14a for config changes no domain item absorbs.
