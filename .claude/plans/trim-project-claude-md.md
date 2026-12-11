# Trim the repo-root CLAUDE.md

## Context

Goal: cut the repo-root `CLAUDE.md` from 13.3 KB to roughly 8.6 KB, about a 35 percent cut, by deleting prose another loaded source already carries and relocating prose whose reader is a human contributor or an agent touching a specific file area.

Ask: "I need to trim the CLAUDE.md for this repo, the project-specific one. It is contributing way too much to CLAUDE.md size for all agents, and it hasn't gotten nearly enough scrutiny unlike the stowed CLAUDE.md. The project-level CLAUDE.md has prose that should belong in the README or CONTRIBUTING.md instead, as well as prose that belongs in rules that load on specific files, and redundant prose like worktree enforcement."

The file loads into every session in this repo, including every subagent, so each byte is paid repeatedly. Unlike the stowed `claude/.claude/CLAUDE.md`, it has had little review, and several sections now duplicate hooks, the README, `CONTRIBUTING.md`, or `docs/`. The session proposed a section-by-section trim. The engineer replied "I like this plan" and asked for an adversarial review. That review's findings revised the proposal. Several sections are cited by name or pinned verbatim by hooks, tests, skills, and docs, so every move or deletion must carry its citations with it.

## Approach

Root `CLAUDE.md` keeps only what a session in this repo needs before it touches any file. These rules decide where each section goes:

- Root keeps the test commands, a few repo-wide working rules, the merge stub, and a redaction core that names what to keep out and which of it no hook catches.
- Prose that matters only once a session touches hooks, plans or skills moves into path-scoped rules that load on those files.
- Prose the README, `CONTRIBUTING.md` or `docs/` already carries is deleted rather than moved, because those files already hold it.
- Every heading a hook's deny text or a live doc cites stays where it is.
- Every citation of moved text moves with it.

**The engineer's three questions (architect's recommendations).**

- *Hook threat model:* a hook-path rule, as the engineer leaned, plus one routing line in a new `.claude/plans/**` rule. The plan makes five changes:
  - The section moves verbatim into new `.claude/rules/hook-conventions.md`, scoped to `claude/.claude/hooks/**` and `plugins/*/hooks/**`, the two trees that hold every gate.
  - The plans rule's routing line cites the hooks rule's section and `docs/hooks.md` § "Threat-model tiers".
  - `docs/hooks.md` § "Threat-model tiers" gains the section's clause "A gate with no tier line at all is not yet classified and gets no waiver.", so both review layers meet it when they disposition a finding (rows 29 and 33).
  - plan-review-claude-config's per-vector-gap test takes the moved section's "is present but omits" wording (rows 29 and 30).
  - A unit test pins the rule's `paths:` list against representative hook paths (row 23).

  The waiver is applied when a finding is dispositioned, and both review layers already send that step to `docs/hooks.md` § "Threat-model tiers". So for most of its waiver text the rule only has to reach sessions that write or read hook code. A path-scoped rule reaches a session only after it Reads a matching file (G1), and compaction drops the rule again until the next such Read (G3). The rule alone leaves three gaps, and this plan closes the first:
  - `docs/hooks.md` lacks the clause "A gate with no tier line at all is not yet classified and gets no waiver." This plan adds it there, so the disposition step reads it whatever rules have loaded or compaction has dropped. The routing line's citation and the reworded per-vector-gap test also carry it to the plan stage (rows 29 and 30).
  - The section's closing sentence tells the guarded agent that a tier never licenses a shape the gate misses. A session here that never reads a hook file stops loading that sentence, and a session that compacts after reading one loses it until its next such Read. This plan accepts both losses (rows 28 and 32).
  - The engineer named a plan that adds a gate whose author never opens a hook file. The plans rule's line narrows that gap but does not close it. No mechanical or reviewer-instructed check compares a new gate's tier with the input the gate reads (row 4).
- *Redaction:* a core, as the engineer leaned. The core keeps the three coverage groups with every keep-out category, the fingerprint and provenance subsection in full, and the secrets subsection. Only the `### Enforcement` subsection, one dangling qualifier and the owner's commit-author clause leave. The coverage groups stay because they are the only statement of which categories no hook catches (row 9). The core is larger than the ~1.5 KB the session's option estimated. The blocklist ships empty, so for most categories the core is the only control on a contributor's machine.
- *Project-scoped plugins:* two pointers in path rules, and no `plugins/**` rule. One bullet goes into the existing `.claude/rules/skill-and-agent-self-review.md`, whose paths already match every `SKILL.md` in all three skill trees. One sentence goes into the new plans rule, which reaches plan-architect before it names a new skill's path. Both point at `README.md` § "Plugins (marketplace)", which already states the routing and the layout and gives each plugin's project-scope install command. A `plugins/**` rule loads only after a session touches `plugins/`, which is after it has chosen that location (row 14).

**Root `CLAUDE.md`, section by section.**

- Title and public-repo paragraph: unchanged.
- `## Commands`: the code block is unchanged. The four prose paragraphs become one short paragraph plus the two-item exception list. Keep each of these:
  - run `select-tests.py`, not the full suite, `/ready-for-review` included;
  - the reason (many agents in parallel on one machine);
  - CI runs the full suite on every push;
  - both numbered exceptions;
  - "Anything else — including a path `select-tests.py` cannot map — is a bug in its rule table, not a licence to widen the run by hand." verbatim;
  - the pointer to README.md's Tests section.
- `## Working in this repo`:
  - Keep the repo-layout bullet verbatim. Fold the stow paragraph into it as one sentence: a new entry directly under `claude/.claude/` needs `./install.sh`, citing `README.md` § "Updating after git pull", whose lines 96-100 state both halves.
  - Keep the no-other-repo-dependency bullet and the Terminology bullet verbatim.
  - `>>` footgun: merge the bold lead with the first body sentence into one sentence that keeps both scopes. The lead covers recommending a `>>` write through a stow symlink to a tracked file, and the body sentence covers making one under `~/.claude/`. Keep the reason that the append silently stages to the public repo, the PR remedy, and the gitignored exception with its `.handoff-nudge.log` example.
  - "Should this be a hook?": unchanged, except `claude-hook-review` becomes `claude-hook-review:claude-hook-review`.
  - Delete the "Two CLAUDE.md files" pointer, which README.md:66 carries.
  - Delete the worktree paragraph, which README's Worktree enforcement section and CONTRIBUTING.md:9-19 carry.
  - Repoint the worktree paragraph's one live citer, the docstring line `claude/.claude/hooks/tests/test_marker_script.py:2324`. "CLAUDE.md's worktree-enforcement section" becomes "README.md's Worktree enforcement section" on the same line, so the file keeps its line count (row 31).
  - Move "Hook defense-in-depth" and "Hook regexes: POSIX ERE only" to the hooks rule, and the `plugin:skill` names to `review-pipeline-dispatch.md`.
  - Delete "Project-scoped plugins". The two path-rule pointers described above replace it.
  - Split "Plans in this repo affect all stow users": the framing goes to the plans rule, the redaction half to the redaction core.
- `## Review pipeline`: delete. README's Workflow section and CONTRIBUTING.md:7 carry the order, and `review-pipeline-dispatch.md` loads itself on every file type it covers.
- `## Hook threat model`: move, heading and body unchanged, to the hooks rule.
- `## AI agents: don't merge your own PRs`: the heading stays, because `block-gh-pr-merge.sh:77`'s deny text quotes it. The body becomes the fact that the hook blocks `gh pr merge` plus the "handle"/"do the swap" sentence. Drop the `docs/hooks.md` pointer.
- `## Redact private-project-identifying content`: the heading stays, for the citations in row 11.
  - Lead: the existing first sentence, then one more, then "Three enforcement tiers apply:". The added sentence covers a plan file and the evidence it cites (command output, file listings), because a plan ships in the PR with its implementation. Illustrate with placeholder paths and names, not your own.
  - The "Always caught by hook" paragraph: unchanged. It keeps the `[A-Z]{2,}-\d+` shape, the OSS allowlist that the placeholder sentence's "both pass the allowlist" refers to, the five structural detectors and their pointer, and the `PROJ-<digits>`/`TICKET-<digits>` sentence.
  - The "Caught by hook when `~/.claude/private-projects.md` is populated" paragraph loses two pieces and keeps the rest verbatim, "Default: if in doubt, strip it." included:
    - the qualifier "on a TLD other than the always-on list above", since the file never gives that list;
    - the clause ", so the repo owner's own commit-author identity is covered only if deliberately added", which moves to the doc (row 10).
  - The "Reviewer discipline only" list: unchanged, the email bullet's three routing sub-bullets included.
  - `### Also redact structural fingerprints and provenance`: unchanged, all five paragraphs. The own-history sentence has no other home, and the export paragraph's "counts too" refers through it.
  - `### Secrets, tokens, credentials`: unchanged.
  - `### Enforcement`: delete. `README.md` § "Private-project redaction" carries its trigger list, and the two hook-tier paragraphs above already point to `docs/private-project-redaction.md`.

**Destinations.**

- New `.claude/rules/hook-conventions.md`, with `paths:` entries `"claude/.claude/hooks/**"` and `"plugins/*/hooks/**"`.
  - First, a `## Hook threat model` heading over the current section body, unchanged. Whitespace-normalized, the body must equal `_HOOK_THREAT_MODEL_SECTION`.
  - Then a `## Hook authoring` heading over the two moved bullets, bold labels included. Both are verbatim, except that the POSIX ERE body opens "In shell hooks," because the rule also loads on Python hook tests and `config-keys.psv`. Comments that cite a label then repoint by file name alone.
- New `.claude/rules/plan-files.md`, with one `paths:` entry, `".claude/plans/**"`.
  - A `## Plans in this repo affect all stow users` heading over the bullet's first three sentences, verbatim, ending "not the session owner alone."
  - Then one sentence: a plan that adds or changes a `hook-class: gate` hook applies `.claude/rules/hook-conventions.md` § "Hook threat model" and `docs/hooks.md` § "Threat-model tiers" when it sets that gate's tier line and when it judges a finding against it. Each citation stays on one line.
  - Then one sentence: a new skill that applies to one or a few projects, not broadly to every session, goes under `plugins/<name>/` as a marketplace plugin, per `README.md` § "Plugins (marketplace)".
- `.claude/rules/skill-and-agent-self-review.md`: add one bold-led bullet after the "Global skill bodies stay platform-agnostic" bullet. It says a skill that applies to one or a few projects, not broadly to every session, lives in this repo as a marketplace plugin under `plugins/<name>/`, not under `claude-skills/skills/`. It cites `README.md` § "Plugins (marketplace)" for the layout and the per-plugin install commands.
- `.claude/rules/review-pipeline-dispatch.md`: one sentence before its closing line. Invoke the three marketplace plugin skills by their `plugin:skill` names, with no directory or worktree path prepended: `skill-management:skill-review`, `plugin-semver:plugin-semver` and `claude-hook-review:claude-hook-review`.
- `.claude/skills/plan-review-claude-config/SKILL.md`, User-surface section:
  - Replace its first three sentences, which restate that `claude/` ships to every stow user, with one sentence. It names every stow user, not only the session owner, as the audience to evaluate with. It cites `.claude/rules/plan-files.md` § "Plans in this repo affect all stow users" for the framing, in citation grammar on one line, so `test_skill_citation_grammar.py` resolves it.
  - Keep "Weight finding severity accordingly." right after that sentence, which is its antecedent, and keep the wide-distribution sentence.
  - Repoint "root `CLAUDE.md`'s "Plans in this repo affect all stow users" bullet" to root `CLAUDE.md`'s "Redact private-project-identifying content" section. Use the prose form `code-review-claude-config/SKILL.md:11` uses.
  - In the "Gate threat-model tiers" section, the per-vector-gap sentence's "against a gate whose tier line omits `untrusted-input`" becomes "against a gate whose tier line is present but omits `untrusted-input`", the moved section's own wording (rows 29 and 30). The rest of that section is unchanged.
- `docs/hooks.md` § "Threat-model tiers", **Classification rule.** paragraph: add the sentence "A gate with no tier line at all is not yet classified and gets no waiver." right after the sentence that ends "quotes the single-line source sentence it rests on.", on the same line. Nothing else in the doc changes (rows 29 and 33).
- `docs/private-project-redaction.md` § "Why the blocklist can't be armed by default": add the one tier fact the doc lacks. With no default entries, the owner's own private projects and commit-author identity are covered only if the owner lists them.
- Tests and selection:
  - `test_hook_alignment.py` replaces `_CLAUDE_MD` with `_HOOK_CONVENTIONS_RULE = _REPO_ROOT / ".claude" / "rules" / "hook-conventions.md"`, which both threat-model tests read. That `/`-chain of string literals is the shape `TestCrossDomainReadCompleteness` resolves (row 18). Its docstrings and assert messages name the rule file, and the file keeps its line count (row 26).
  - `test_rules_frontmatter.py` gains a representative-path test and a pinned-list test for each new rule, modeled on the two `claude-md-conventions` tests at :322-363 (row 23). Parametrizing those two tests over a rule's file, candidate paths and expected list is in scope. Neither new test carries those tests' `skipif(not ....is_file())` guard (:322-326), so a missing rule file fails rather than skips. A parametrized form drops that guard from the two `claude-md-conventions` tests too.
    - `hook-conventions.md`: candidates `claude/.claude/hooks/deny-private-project-refs.sh`, `claude/.claude/hooks/_lib.sh`, `plugins/skill-management/hooks/require-skill-review.sh` and `plugins/skill-management/hooks/_lib.sh`; expected list `["claude/.claude/hooks/**", "plugins/*/hooks/**"]`.
    - `plan-files.md`: candidate `.claude/plans/example-plan.md`; expected list `[".claude/plans/**"]`.
  - `test_doc_cross_references.py` gets five edits:
    - Its threat-model parametrize swaps `"CLAUDE.md"` for `".claude/rules/hook-conventions.md"` and adds `".claude/rules/plan-files.md"`. Its docstring follows.
    - A new test checks, through `_assert_citation_resolves_to_heading`, that `plan-files.md`'s `.claude/rules/hook-conventions.md` § "Hook threat model" citation resolves.
    - The `plan-review-layer` entry of `_TIER_DISPOSITION_SECTIONS` gains the phrase "is present but omits `untrusted-input`" (row 30).
    - A new `_TIER_DISPOSITION_SECTIONS` entry, `id="hooks-doc-no-tier-line"`, pins the phrase "A gate with no tier line at all is not yet classified and gets no waiver." in `docs/hooks.md`'s `## Threat-model tiers` section (row 29). One comment line above the list names what it pins, as :111-112 do for the other two `docs/hooks.md` entries.
    - The docstring of `test_plan_files_rule_cites_hook_threat_model_section` (:95-97) drops its claim that `docs/hooks.md` lacks the no-tier-line clause, which this change makes false.
  - `select-tests.py` adds a `HOOK_ALIGNMENT_TEST_PATH` constant, with a one-line comment beside `CLAUDE_MD_EXCLUDES_TEST_PATH`, to the `ROOT_RULES_DIR` tuple.
  - `test_select_tests.py` adds it to the expected set at :1589-1593 and to `_FILE_TARGETS`.
  - `code-file-size-exceptions.toml`: write the ceiling the size check prints for `select-tests.py` and for `test_select_tests.py`, and for `test_hook_alignment.py` only if its line count changed (row 26).
- Seven hook comments name root CLAUDE.md as the home of "Hook defense-in-depth". Each repoints to `.claude/rules/hook-conventions.md` and keeps its line count:
  - `check-python-floor.sh:24`
  - `deny-private-project-refs.sh:316`
  - `record-session-config-keys.sh:46`
  - `restore-authorization-boundary-on-compact.sh:17`
  - `set-session-title-from-branch.sh:68`
  - `steer-compaction-summary.sh:6`
  - `track-permission-prompts.sh:47`

**Alternatives set aside.**

- Moving defense-in-depth into the claude-hook-review plugin's `SKILL.md`, as the session proposed. Three reasons set it aside:
  - That plugin installs into every consuming repo, so the move would change its behavior outside this repo (README.md:248).
  - It would need a plugin-semver bump and a skill-review.
  - It would load only when the skill runs, not whenever a hook is edited.
- Deleting the POSIX ERE line because `test_hook_alignment.py` enforces it. The test catches it only after the write. The hooks rule states it before any write that follows a Read of a matching file, which covers every Edit-tool edit of an existing hook. By G1, the rule reaches neither a new hook written before any such Read (row 16) nor an edit made through Bash. The rule adds nothing to always-loaded text.
- Deleting the `plugin:skill` bullet, as the session proposed. That rests on the harness skill listing showing plugin skills only in qualified form, which this session did not verify. `_lib.sh:571-574` records that directory-qualified and plugin-qualified names both occur.
- Moving the redaction half of the stow-users bullet into `plan-review-claude-config`, as the session proposed. That reaches only the reviewer, after the plan is written.
- A `plan-it-claude-config` project layer for the stow framing. `plan-it/SKILL.md:35` loads it only in the plan-it session, not in plan-architect, which writes the Approach.
- Replacing the redaction tier paragraphs with a flat keep-out list and one coverage sentence, as this plan's first draft did. A sentence that still names the categories no hook catches costs about as many bytes as the paragraphs it replaces. Adding a category-to-coverage map to `docs/private-project-redaction.md` instead would take the one fact a writer needs while writing out of always-loaded text.
- A root `CLAUDE.md` pointer for plugin routing. It adds always-loaded bytes for a choice made at plan time, and row 13's engineer lean moves the routing out of root.
- A new test pinning the three cited headings in root `CLAUDE.md`. Two of them already sit as literals in two test files, so a third copy would first need a shared-constant refactor of both (row 25).
- Giving `code-review-claude-config/SKILL.md:59` the plan-review layer's "is present but omits" wording. With the clause in `docs/hooks.md`, that layer's waiver step at :63 covers only a finding the doc waives or routes, and :65 keeps every other finding under the base rules. A gate with no tier line therefore already gets no waiver there. The edit would add another restatement of the condition, which the follow-up consolidation would then replace (rows 29 and 33).
- Moving the guard sentence into `docs/hooks.md` now. Only the review layers read that doc, at disposition, so it would not carry the sentence back to the guarded agent after compaction. Where the sentence lives after the follow-up consolidation is a decision that follow-up puts to the engineer (Out of scope; rows 32 and 33).

**Assumption ledger**

Root: root `CLAUDE.md` loads into every session and subagent in this repo and sits at the 200-line cap `check-claude-md-length.sh` enforces. Much of it serves only sessions that touch hooks, plans, skills or plugins, or repeats the README, `CONTRIBUTING.md` or `docs/`. [verified: CLAUDE.md read in full, 200 lines; check-claude-md-length.sh:4, :16]

Givens:

- G1. A path-scoped rule loads after a Read of a matching file, so its text arrives after the triggering call. Claude Code imposes this. [verified: observed in two plan-architect subagents. `.claude/rules/test-tree-packaging.md` arrived only after a Read of `claude/.claude/hooks/tests/test_hook_alignment.py`. `skill-and-agent-self-review.md`, `review-pipeline-dispatch.md` and `citation-grammar.md` arrived only after a Read of `claude-skills/skills/plan-it/SKILL.md`.] An Edit of a matching file comes after such a Read. [verified: the Edit tool's contract, "You must Read the file in this conversation before editing"] This plan treats a Write of a new file and an edit made through Bash as non-delivery paths. [unverified: whether either loads a rule; the docs sentence quoted in the first dispatch was relayed, not re-fetched]
- G2. Preserved records (`docs/design-decisions/**`, `docs/case-studies/**`, `docs/reports/**`, `CHANGELOG.md`, historical plans) are not repointed. CLAUDE.md Scope discipline Axis 3 owns that rule. [verified: CLAUDE.md § Working Style, Axis 3]
- G3. Compaction drops a path-scoped rule that loaded earlier in a session until a matching file is Read again, while root `CLAUDE.md` reloads from disk. Claude Code imposes this. [unverified: recorded at `.claude/plans/precompact-review-snapshot.md:18` from the harness docs' "What survives compaction" table, which was not re-fetched here]

1. [engineer-verified: "I actually think a hook path rule is correct although I could see plans not use the right threat model. That said maybe that’s fixable with a plan rule. I think Claude.md is the wrong place. What does the architect think?"] The engineer judges root CLAUDE.md the wrong home for the Hook threat model section and leans toward a hook-path rule. They suggest a plan rule may fix the plan case, and they asked for the architect's view. anchors: root
2. Architect's decision: the section moves verbatim into `.claude/rules/hook-conventions.md`, scoped to `claude/.claude/hooks/**` and `plugins/*/hooks/**`. Every gate lives under one of those two trees. [verified: grep for `tier-threat-model:` finds gate hooks only under `claude/.claude/hooks/` and `plugins/*/hooks/`; docs/hooks.md:3 names the 4 plugin gates] One library a deny-emitting plugin hook sources lies outside both, `plugins/lovable-cloud/lib/token-path.sh`, and only row 3's review layers reach it. [verified: plugins/lovable-cloud/hooks/validate-migration-filename.sh:43-45] anchors: row1
3. Waivers are applied when a finding is dispositioned. Both review layers send that step to `docs/hooks.md` § "Threat-model tiers" whether or not the rule has loaded, and the claude-hook-review skill cites the same section. [verified: .claude/skills/code-review-claude-config/SKILL.md:57; .claude/skills/plan-review-claude-config/SKILL.md:21; test_doc_cross_references.py:65-72 pins all three citations] At the base that section does not carry every clause of the moved section. It has no counterpart to the no-tier-line clause, which this plan adds (row 29), or to the guard sentence (row 28). Each layer applies the tier the gate's header states and does not judge whether that tier fits the input the gate reads (row 4). A specialist reviewer subagent that never Reads a hook file does not load the rule. It may then raise a finding the tier would waive, which errs strict, and the disposition step still applies the waiver. [unverified: which reviewer dispatches Read a hook file] anchors: row2
4. Architect's decision: one line in the plans rule sends a gate-changing plan to `docs/hooks.md` § "Threat-model tiers". It narrows the case row 1 names but does not close it. By G1 an author who never opens a hook file never loads the hooks rule, and the plans rule loads only once the plan file is Read, which can come after the Write that sets a gate's tier. Nothing mechanical or reviewer-instructed checks a new gate's tier against the input it reads, so no existing check catches a lax tier on a new gate:
    - The tier-table tests fail on a gate with no `docs/hooks.md` row, on an extra or duplicated row, and on a header tier that differs from its row. `docs/hooks.md:51` says they do not check the tier against the hook's behavior.
    - plan-review-claude-config's "Gate threat-model tiers" section applies the stated tier when it dispositions a finding. It does not judge whether that tier fits the gate's input.
    - The claude-hook-review checklist compares the tier line with the same author's header, not with the input the gate reads.
    - `/code-review` prescribes that skill for `claude/.claude/hooks/*.sh`, not for `plugins/*/hooks/*.sh`.

    That gap predates this change, which adds only the delivery loss above. [verified: test_hook_alignment.py:2179-2209; docs/hooks.md:18, :51; plan-review-claude-config/SKILL.md:21-28; plugins/claude-hook-review/skills/claude-hook-review/SKILL.md:118; claude-skills/skills/code-review/SKILL.md:219]

    anchors: row1, row2
5. `.claude/rules/plan-files.md` carries the stow-users framing. plan-architect Reads the plan file before it writes, so by G1 the rule reaches every Approach author, and the plan-it session Reads the plan after each dispatch. [verified: claude/.claude/agents/plan-architect.md:81; plan-it/SKILL.md:75; G1] Lighter primitives: plan-review-claude-config reaches only the reviewer, and a `plan-it-claude-config` layer loads only in the plan-it session. [verified: plan-it/SKILL.md:35; Glob found no `.claude/skills/plan-it-*`] [unverified: that plan-review's reviewers and code-writer load the plan with the Read tool rather than through Bash; row 7's audience sentence covers the reviewer side either way] anchors: root
6. The redaction half of the stow-users bullet becomes one sentence in the always-loaded redaction core, not a rule line. Redaction applies from the first write of a plan file, and by G1 a rule loads only on a Read, which can come after that write. [verified: G1] anchors: row5
7. plan-review-claude-config's User-surface section keeps one sentence naming every stow user as the audience, which "Weight finding severity accordingly." needs as its antecedent. It cites `plan-files.md`'s section for the framing in citation grammar, so an existing test fails if the rule file or its heading is renamed. Its pointer to the removed bullet repoints to the redaction section. Single source of truth needs one home for the stow framing, and the plans rule is the one that also reaches the author. [verified: plan-review-claude-config/SKILL.md:9-17; test_skill_citation_grammar.py:76-82 scans every SKILL.md, and claude-skills/skills/tests/_skill_md_helpers.py:207 includes `.claude/skills/*/SKILL.md`] anchors: row5, row6
8. [engineer-verified: "I think core but also check with the architect"] The engineer leans toward keeping only a redaction core in root CLAUDE.md. anchors: root
9. The core keeps the three coverage groups with every keep-out category, the placeholder sentence with its allowlist referent, and all of the fingerprint, provenance, own-history, export, dimension and secrets text. The groups stay because they are the only statement that no hook catches internal tool names, private SHAs and PR numbers, or the owner's email. [verified: CLAUDE.md:114-147] `docs/private-project-redaction.md` § "The three scans" maps mechanisms, not categories, and names none of those three. [verified: docs/private-project-redaction.md:38-55; a case-insensitive grep there for "tool name", "PR number" and "email" finds none] README.md's tier list names only fingerprints and provenance as reviewer discipline. [verified: README.md:520] The own-history sentence has no other home, and the export paragraph's "counts too" refers through it. [verified: CLAUDE.md:176-182; docs/private-project-redaction.md:322-343 exempts own-history counts only] README.md:522 and docs/private-project-redaction.md:5 both name this section as the one that defines what to keep out. [verified: README.md:522; docs/private-project-redaction.md:5] The "~1.5 KB" was the session's own option estimate, not the engineer's words. anchors: row8
10. `docs/private-project-redaction.md` and `README.md` § "Private-project redaction" already hold what `### Enforcement` points to. [verified: README.md:514-522; docs/private-project-redaction.md:10-55, :460] The doc gains the one fact the populated-blocklist paragraph drops: the owner's own private projects and commit-author identity are covered only if the owner lists them. [verified: a grep of docs/private-project-redaction.md for "default entries" and "commit-author" finds neither] anchors: row9
11. Headings cited by runtime strings or live docs stay in root CLAUDE.md, so no deny text changes. "AI agents: don't merge your own PRs" stays. [verified: block-gh-pr-merge.sh:77; docs/hooks.md:146] "Redact private-project-identifying content" stays. [verified: deny-private-project-refs.sh:10, :507; its deny texts from :620 to :981] "Also redact structural fingerprints and provenance" stays. [verified: code-review-claude-config/SKILL.md:11; docs/pr-cost.md:466; docs/private-project-redaction.md:91] anchors: root
12. Phrases other files quote from the redaction section stay verbatim. "per-project, per-account, or per-engagement dimension" stays. [verified: claude/.claude/scripts/transcript_analysis/cost.py:610-612; docs/transcript-analysis.md:1020] "this repository's own corpus on a single account" stays. [verified: docs/pr-cost.md:469] The `docs/private-project-redaction.md` § "Publishing a tooling measurement" citation stays on its one line. [verified: test_doc_cross_references.py:35-62] The `PROJ-<digits>`/`TICKET-<digits>` sentence stays, with the allowlist it refers to. [verified: deny-private-project-refs.sh:506-510; claude-skills/skills/agent-review/SKILL.md:157; plugins/skill-management/skills/skill-review/SKILL.md:154-157] anchors: row9, row11
13. [engineer-verified: "I think routing from Claude.md to a plugins rule makes sense but also we could handle this by having a plan rule and a plugin rule. Not sure. Check with the architect"] The engineer favors moving plugin routing from root CLAUDE.md into a path rule and is unsure which rule should carry it. anchors: root
14. Architect's decision: plugin routing goes into two path rules, each a pointer to `README.md` § "Plugins (marketplace)". `skill-and-agent-self-review.md` matches every SKILL.md under `claude-skills/skills/`, `.claude/skills/` and `plugins/**/skills/`, so it reaches a session that Reads a skill and the skill-review of a new one. `plan-files.md` reaches plan-architect when it Reads the plan, before it names a new skill's path in Critical files. That covers a session that writes a new SKILL.md without first Reading one, which by G1 the skill rule reaches only at review. [verified: Grep of `.claude/rules` paths; row 5] Set aside: by G1 a `plugins/**` rule loads only after the location is chosen, and `review-pipeline-dispatch.md` already matches `plugins/**/*`. A root pointer would add always-loaded bytes, and row 13's lean moves the routing out of root. anchors: row13
15. The plugin layout and install text leaves root CLAUDE.md with no replacement, because `README.md` § "Plugins (marketplace)" already states the routing and the layout and gives each plugin's project-scope install command. [verified: README.md:231-233 for the routing and layout; README.md:237 and :243-251 for the per-plugin `claude plugin install <plugin>@claude-config --scope project` commands] anchors: row14
16. The defense-in-depth and POSIX-ERE bullets move with their labels intact, so seven hook comments repoint by file name alone. The POSIX-ERE body gains "In shell hooks," because the rule's glob also matches Python tests and `config-keys.psv` under `claude/.claude/hooks/`. Two comments cite "the repo's hook defense-in-depth" rule without naming a file and stay valid: log-reviewer-round.sh:8 and nudge-memory-store-audit.sh:13. [verified: grep of `claude/.claude/hooks` for defense-in-depth comments naming CLAUDE.md] By G1, a new hook created by a Write with no earlier Read of a matching file meets neither bullet as it is written, where root `CLAUDE.md` delivered both. `test_hook_alignment.py` catches a POSIX-ERE miss after the write. A missing tool-name filter is left to review. For a main-tree hook that is the claude-hook-review checklist's internal-filter items, which `/code-review` prescribes for `claude/.claude/hooks/*.sh` only. For a plugin hook it is only a reviewer that Reads the file (rows 3 and 4). [verified: plugins/claude-hook-review/skills/claude-hook-review/SKILL.md:19, :161; claude-skills/skills/code-review/SKILL.md:219] [unverified: that no test checks each hook's own tool-name filter] anchors: row2
17. The `plugin:skill` names move to `review-pipeline-dispatch.md`, which loads on SKILL.md, plugin and rule files, where skill-review and plugin-semver run. "Should this be a hook?" keeps the hook-review case in always-loaded text by naming `claude-hook-review:claude-hook-review`. [verified: review-pipeline-dispatch.md paths; code-review/SKILL.md:213-221 invokes all three by bare name] [unverified: that the harness skill listing shows plugin skills only in qualified form, which deleting the bullet outright would rest on] anchors: root
18. A module-level rule-path constant in `test_hook_alignment.py` makes `TestCrossDomainReadCompleteness` require that a `.claude/rules/**` change select that test file. Today the `ROOT_RULES_DIR` tuple selects only skills-tests and two named hooks tests. [verified: select-tests.py:535-545, :1113-1118; test_select_tests.py:396-426, :1586-1593, :2630-2636] The constant must be a `_REPO_ROOT /` chain of string literals, the only shape that audit resolves. [unverified here: relayed from staff-sdet's round-1 read of test_select_tests.py:81-126] Adding it to the whole tuple, not a predicate on the one file, follows `DESIGN_DECISION_FILES_TEST_PATH`, which also reads a single rule file. [verified: select-tests.py:544-545, :1116] anchors: row2
19. Both new rule files pass `test_rules_frontmatter.py`. Each literal prefix resolves to an existing directory, and neither full `paths` set equals another rule's. [verified: test_rules_frontmatter.py:7, :284; `.claude/rules` paths grep; `.claude/plans/` and `plugins/` exist] The literal-prefix check stops at the first wildcard, so it cannot catch a typo such as `plugins/*/hook/**`. Row 23's tests cover that. [verified: test_rules_frontmatter.py:15-19, :98-111] anchors: row2, row5
20. The Commands prose keeps both exceptions and the rule-table-bug sentence verbatim because a preserved record cites them (G2). [unverified: the citation at docs/design-decisions/full-suite-pytest-drift-traced-to.md:20 was relayed by a Step 3 subagent, not read here] anchors: root
21. Root CLAUDE.md only shrinks, so `check-claude-md-length.sh` passes: it blocks a commit only when the file grows past its limit. [verified: check-claude-md-length.sh:4] anchors: root
22. [engineer-verified: "Keep the rewrite"] The rewrite of `.claude/skills/plan-review-claude-config/SKILL.md`'s User-surface section stays in this plan's scope. anchors: root
23. Architect's decision: `test_rules_frontmatter.py` pins each new rule's `paths:` list and checks it against representative paths, as its two `claude-md-conventions` tests do at :322-363. The hooks rule's candidates are a main gate, the main `_lib.sh`, a plugin gate and a plugin `_lib.sh`, because the moved section also restrains shared helpers. A glob typo or a dropped glob then fails CI. A deleted rule file fails CI too, because neither new test skips on a missing file. `_matches_paths_glob` uses `fnmatch`, whose `*` also matches `/`, so the representative-path test shows a match under that approximation, not under the harness's matcher. The pinned-list test catches an edited glob either way, and only Verification step 7 observes the harness. [verified: test_rules_frontmatter.py:114-127, :322-363] Set aside: enumerating `GATE_HOOKS` in `test_hook_alignment.py` checks no more, because that enumeration covers the same two trees. It would also grow a split-pending file past its ceiling and need `_matches_paths_glob` moved into `helpers.py`. [verified: test_hook_alignment.py:101-121; code-file-size-exceptions.toml:134-138] Verification step 7's probe runs once and guards no later edit. anchors: row2, row5, row19
24. This diff selects the full suite. It edits `select-tests.py`, a `GLOBAL_TRIGGER_PATHS` member, and `select_pytest_targets` returns the full suite before any domain match. [verified: select-tests.py:610-614, :1188] A list of tests the run must include would therefore check nothing. The selection-layer check is `TestCrossDomainReadCompleteness`, which resolves `_HOOK_CONVENTIONS_RULE` and requires a change to `.claude/rules/hook-conventions.md` to select `test_hook_alignment.py` (row 18). A hand-written assertion for that path would restate the audit and grow `test_select_tests.py` past its ceiling. [verified: code-file-size-exceptions.toml:377-381] anchors: row18
25. Root `CLAUDE.md`'s verbatim keeps, row 11's three headings and row 12's phrases among them, get a one-time whitespace-normalized check in Verification step 6, not a new test. Two of the headings already sit as literals in `test_block_gh_pr_merge.py:154` and `test_deny_private_project_refs.py:1665`, the tests of the two deny texts that quote them. A new test holding them would be a second test-side copy, which CLAUDE.md's single-source-of-truth rule makes a defect unless both files first move to a shared constant. The third heading and row 12's phrases sit in no test file, so a pin for them would be their first test-side copy, and that argument does not apply to them. They stay unpinned on drift cost. Their citers are skill and doc prose, a hook comment and `cost.py`'s `--share-only` refusal message, so a later edit that breaks one leaves a stale citation and changes no gate's behavior. [verified: grep of `*.py` for the three headings; the citers rows 11 and 12 list; claude/.claude/scripts/transcript_analysis/cost.py:609-613; deny-private-project-refs.sh:506-509 is a comment] anchors: row11, row12
26. `test_code_file_size.py` fails when a file over 1,000 lines differs from its row's ceiling in `code-file-size-exceptions.toml`. [verified: claude/.claude/tests/test_code_file_size.py:1] `select-tests.py` and `test_select_tests.py` have rows and grow by a few lines, so their ceilings change to the counts the check prints. A constant and set entries belong in the files they extend, so the check's first two remedies, moving new code to a new file or splitting, do not fit. [verified: code-file-size-exceptions.toml:261-262, :377-378; claude/.claude/tests/code_file_size.py:415-418] `test_hook_alignment.py` has a row too and keeps its line count, because its edits only rename a constant and reword text. [verified: code-file-size-exceptions.toml:134-135] anchors: root
27. Root `CLAUDE.md` lands at about 8.6 KB, about 35 percent below its current size. The line ranges ciso-reviewer measured with `wc -c` in round 1 hold 5,889 bytes of kept text. The kept tier paragraphs, the own-history and export paragraphs, and the new or compressed text add about 2.7 KB. [unverified: the 2.7 KB is estimated from line lengths, not measured] Verification step 4 sets a 9,200-byte ceiling, and neither the redaction core nor any verbatim keep is a source of cuts to meet it. anchors: root
28. The moved section's closing sentence has a second reader. "A tier scopes what a reviewer treats as a defect in *this* gate; it never licenses the agent this repo guards to use a shape the gate happens to miss" instructs the guarded agent, not only a reviewer. Outside preserved records, only root `CLAUDE.md` and the test that pins the section carry it. The stowed "NEVER route around a denial" covers a denied call, not a shape a gate allows. [verified: a Grep for "happens to miss", excluding preserved records, plans and agent-reviews, finds only CLAUDE.md:105 and test_hook_alignment.py:2454; claude/.claude/CLAUDE.md:9] After the move, a session in this repo that never Reads a hook file no longer loads the sentence. By G3, a session that compacts after Reading one loses it until its next such Read, a wider loss row 32 accepts. This plan accepts both losses for four reasons:
    - Row 1 judges root `CLAUDE.md` the wrong home for the section, and a root copy of the sentence would restate pinned section text.
    - The hooks stow into every project, and a session outside this repo never loaded root `CLAUDE.md`, so the sentence never reached the guarded agent there.
    - The merge hook's listed gaps, the `bash -c` wrapper and the REST merge endpoint, still meet always-loaded rules that forbid the merge itself: the root merge heading and the stowed "Merge stays human-only" line. [verified: docs/hooks.md:63; claude/.claude/CLAUDE.md:85]
    - The redaction core likewise forbids publishing private content whatever shape a commit takes.

    anchors: row1, row2
29. The moved section's clause "A gate with no tier line at all is not yet classified and gets no waiver." has no counterpart in `docs/hooks.md` at the base. That doc speaks of an absent tier line only for a non-gate hook, and it reads a gate's silence as no `untrusted-input`. [verified: docs/hooks.md:7, :18] This plan adds the clause to that doc's **Classification rule.** paragraph, right after the sentence "Silence in both the header and the docs entry means no `untrusted-input`; an elevated row's Why cell quotes the single-line source sentence it rests on." A reader could otherwise take that silence reading to cover a gate with no tier line at all, and the clause bounds it.
    - Where it applies: only to a new gate, because `test_tier_threat_model_header_present_and_well_formed` fails any `hook-class: gate` hook without a tier line. [verified: test_hook_alignment.py:2138-2151]
    - The disposition step: both review layers read `docs/hooks.md` § "Threat-model tiers" before they disposition a gate finding, whatever rules have loaded and after compaction (G3). Each layer's waiver step covers only a finding that section waives or routes, and each keeps any other finding under the base rules. With the clause in the doc, that section waives no finding against a gate with no tier line. [verified: .claude/skills/code-review-claude-config/SKILL.md:57, :63, :65; .claude/skills/plan-review-claude-config/SKILL.md:18, :23, :25 as staged]
    - A residual the clause leaves: the section still routes some gaps without reference to a tier. A gap the gate's header names is accepted existing debt (`docs/hooks.md:26`). A later-found gap that needs a shape a cooperative agent would never emit counts as recorded without a human's answer (:20). Against both, :28 says a gate the change adds is judged by its tier, and a gate with no tier line has none. The clause does not say which reading wins, and no test pins either. That routing predates this change and applies at every tier. [verified: docs/hooks.md:20, :26, :28]
    - The code-review layer stays unchanged. Its per-vector-gap test at `code-review-claude-config/SKILL.md:59` still reads "a gate whose tier line omits `untrusted-input`", but that test only classifies a finding and grants no waiver, so the doc's clause decides (row 33). [verified: .claude/skills/code-review-claude-config/SKILL.md:59]
    - The plan stage also meets the clause before disposition, through two edits. The plans rule's routing line cites `.claude/rules/hook-conventions.md` § "Hook threat model", which reaches the plan author by row 5. The plan-review layer's per-vector-gap test takes the moved section's "is present but omits" wording (row 30).
    - The pins: the doc's clause gets the new `hooks-doc-no-tier-line` entry in `_TIER_DISPOSITION_SECTIONS`. The plans rule's citation and the plan-review wording keep the pins they already have. [verified: test_doc_cross_references.py:94-107, :118-157; `_resolve_citation_target` resolves a repo-root-relative target first, at claude-skills/skills/tests/_skill_md_helpers.py:320-322]
    - Two homes until the follow-up: the clause sits in both `hook-conventions.md`, pinned by `_HOOK_THREAT_MODEL_SECTION`, and `docs/hooks.md`. The two pins hold two files' copies, and nothing requires them to stay equal. The follow-up consolidation in Out of scope replaces the rule's copy of the clause with a pointer (row 33). [verified: test_hook_alignment.py:2437-2457]
    - A side effect: every finding this diff draws against an existing gate is a regression, which is ADDRESS or stop-and-ask and never deferred. The commit message states the rationale for the edit. The reason: for any gate the change does not strictly add, `docs/hooks.md:28-32` treats a finding as a regression when the change edits "this section's rules above its per-hook classification table", and this edit is such a change. That errs strict. [verified: docs/hooks.md:26, :28-32]

    anchors: row1, row3, row4
30. Architect's decision: the per-vector-gap rewording in plan-review-claude-config's "Gate threat-model tiers" section stays in this plan. Row 22's quote covers only the User-surface rewrite, so this row is the edit's only basis. Three reasons keep it:
    - It withholds the waiver at the plan stage until the plan states the new gate's tier line, which pushes the plan to set that tier. That serves the concern in row 1's quote that plans may "not use the right threat model", though it does not check the stated tier against the gate's input (row 4).
    - The plan stage is the one stage no mechanical check backs. The gate-header test needs the gate's file to exist, and it never revisits a waived shape a review recorded in Known-gaps (row 29). With `docs/hooks.md` now carrying the clause, the rewording is no longer its only carrier at that stage, but it puts the condition in the question the plan reviewer asks first.
    - The edit changes a few words in a file this plan already edits under row 22, whose rewrite already requires that file's skill-review. Beyond the words, the edit adds only its one phrase pin in `test_doc_cross_references.py`.

    The follow-up consolidation in Out of scope replaces this wording, and the code-review layer's, with a pointer to the doc's definition (row 33). [verified: .claude/skills/plan-review-claude-config/SKILL.md:20, :23 as staged; test_hook_alignment.py:2138-2151]

    anchors: row1, row22, row29
31. [engineer-verified: "Add and fix (Recommended)"] `claude/.claude/hooks/tests/test_marker_script.py` joins this plan's Critical files. Its docstring at :2324 cites "CLAUDE.md's worktree-enforcement section", which this plan deletes, so the citation repoints to README.md's Worktree enforcement section. The engineer answered the session's question whether to add the file and repoint that docstring. No other live line cites the deleted paragraph. [verified: test_marker_script.py:2324; README.md:294; a case-insensitive Grep outside the G2 paths, plans and agent-reviews for CLAUDE.md near "worktree enforcement" finds only that line, the case-study title at docs/case-studies.md:7 and the stowed CLAUDE.md's Shipping bullet at docs/hooks.md:270] Its `code-file-size-exceptions.toml` row pins a 7550-line ceiling, so the edit keeps its line count. [verified: code-file-size-exceptions.toml:160-161] anchors: root
32. [engineer-verified: "Accept the wider loss (Recommended)"] The engineer accepts the wider loss code-review round 6 found. By G3, a session that Reads a hook file and then compacts loses the moved section, the guard sentence included, until its next Read of a matching file. Row 28's acceptance covered only a session that never Reads a hook file. The no-tier-line clause still reaches the disposition step through `docs/hooks.md` (row 29). The guard sentence has no other home the guarded agent loads. The engineer answered the question "Accept the wider loss? Your answer is quoted in the public PR body." anchors: root
33. [engineer-verified: "This PR + follow-up (Recommended)"] The engineer chose the architect's split. `docs/hooks.md` joins this plan's Critical files, and this PR adds the no-tier-line clause there (row 29). `.claude/skills/code-review-claude-config/SKILL.md` stays unchanged. A follow-up PR with its own plan consolidates the tier-waiver text, with pointers replacing the copies (Out of scope). The engineer answered the session's question whether to take that split, after asking "Why do we have duplicates in code review and plan review and the rules?" anchors: root

## Critical files

Create:

- `.claude/rules/hook-conventions.md`
- `.claude/rules/plan-files.md`

Modify:

- `CLAUDE.md`
- `.claude/rules/skill-and-agent-self-review.md`
- `.claude/rules/review-pipeline-dispatch.md`
- `.claude/skills/plan-review-claude-config/SKILL.md`
- `docs/private-project-redaction.md`
- `docs/hooks.md`: one sentence in § "Threat-model tiers" (rows 29 and 33).
- `claude/.claude/hooks/tests/test_hook_alignment.py`: reuse `_markdown_section_text` (:2041-2054) unchanged on the rule file.
- `claude/.claude/hooks/tests/test_marker_script.py`: the docstring line at :2324 only, keeping the file's line count (row 31).
- `claude-skills/skills/tests/test_rules_frontmatter.py`: reuse `_matches_paths_glob` (:114-127) and `parse_frontmatter`.
- `claude-skills/skills/tests/test_doc_cross_references.py`: reuse `_assert_citation_resolves_to_heading` unchanged, and `test_gate_tier_disposition_sections_keep_invariant_clauses` unchanged for the new entry.
- `claude/.claude/scripts/select-tests.py`
- `claude/.claude/scripts/tests/test_select_tests.py`
- `code-file-size-exceptions.toml`: ceilings only, as the size check prints them.
- Comment-only changes to seven hooks under `claude/.claude/hooks/`:
  - `check-python-floor.sh`
  - `deny-private-project-refs.sh`
  - `record-session-config-keys.sh`
  - `restore-authorization-boundary-on-compact.sh`
  - `set-session-title-from-branch.sh`
  - `steer-compaction-summary.sh`
  - `track-permission-prompts.sh`

Dispatch split: one `code-writer` dispatch covers every file. Every edit depends on the same map of which section goes where. The repointed comments, tests and selection entries must match the new file names and labels exactly. Splitting would restate that map in every prompt and let two agents resolve a label differently. Its verification is the Verification section below.

Projected diff: about 310 changed lines.

## Verification

1. `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py` passes. For this diff it selects the full suite, because the diff edits `select-tests.py` itself (row 24). That is `CLAUDE.md` Commands case 1, so no hand-run is needed. Inside that run, four checks each prove one property of this change:
   - `TestCrossDomainReadCompleteness`: a `.claude/rules/hook-conventions.md` change selects `test_hook_alignment.py`.
   - Row 23's tests: both rules' globs.
   - The `hooks-doc-no-tier-line` entry: `docs/hooks.md` keeps the clause.
   - `test_code_file_size.py`: `test_marker_script.py` keeps its line count.
2. `scripts/venv-run.sh ruff check` on the six changed Python files passes.
3. `scripts/venv-run.sh shellcheck` on the seven changed hooks passes.
4. `wc -l CLAUDE.md` prints less than 200, and `wc -c CLAUDE.md` prints at most 9200 (row 27). If the byte count is higher, report it with each section's byte count. Never cut redaction text, or any text this plan keeps verbatim, to meet the number.
5. Three searches, each excluding `CHANGELOG.md`, `docs/design-decisions/`, `docs/case-studies/`, `docs/reports/`, `.claude/plans/` and `agent-reviews/` (G2):
   - A case-insensitive search for lines matching `CLAUDE\.md.*(defense-in-depth|threat model|stow users|worktree.enforcement)|(defense-in-depth|threat model|stow users|worktree.enforcement).*CLAUDE\.md` finds no line that names root `CLAUDE.md` as the home of moved or deleted text. It is case-insensitive because `restore-authorization-boundary-on-compact.sh:17` spells the label "hook defense-in-depth rule". Two hits are expected, and neither cites a root `CLAUDE.md` section: the case-study title at `docs/case-studies.md:7` and the stowed `CLAUDE.md`'s Shipping bullet at `docs/hooks.md:270` (row 31).
   - A case-sensitive search for `^## Hook threat model$` finds only `.claude/rules/hook-conventions.md`. Only the anchored form is a check, because the reworded test docstrings and assert messages still quote the section's name.
   - A case-sensitive search for `not yet classified` finds exactly four files: `.claude/rules/hook-conventions.md`, `docs/hooks.md`, `test_hook_alignment.py` and `test_doc_cross_references.py` (row 29).
6. A one-time script checks every verbatim keep, row 11's headings and row 12's phrases included (row 25). It splits `git show HEAD:CLAUDE.md` into blocks, one per heading, paragraph, code block or list item, and collapses every whitespace run to one space. Each block must appear, normalized the same way, in root `CLAUDE.md`, `.claude/rules/hook-conventions.md` or `.claude/rules/plan-files.md`. A block that fails must belong to an edit this Approach names:
   - the Commands prose, except the two numbered exceptions and the "Anything else" paragraph;
   - the stow, `>>` footgun, "Should this be a hook?", POSIX ERE, `plugin:skill` (with its three items) and "Plans in this repo affect all stow users" paragraphs;
   - the deleted "Two CLAUDE.md files", worktree and "Project-scoped plugins" paragraphs;
   - the `## Review pipeline` and `### Enforcement` headings and their bodies;
   - the merge section's body, the redaction lead and the populated-blocklist paragraph.

   Inside those blocks, these must still appear, normalized the same way:
   - in root `CLAUDE.md`: the populated-blocklist paragraph with only its two named pieces removed, so "Default: if in doubt, strip it." survives;
   - in root `CLAUDE.md`: the "Should this be a hook?" paragraph with only its rename applied;
   - in root `CLAUDE.md`: the footgun's "Exception: verify a file is actually gitignored" sentence, and "never recommend" matched case-insensitively;
   - in root `CLAUDE.md`: the merge body's "handle"/"do the swap" sentence, and the redaction lead's first sentence and "Three enforcement tiers apply:";
   - in `plan-files.md`: the stow-users bullet's first three sentences;
   - in `hook-conventions.md`: the POSIX ERE bullet's text from its first `[[:space:]]` to its end.

   Any other failing block is a defect to fix before commit, not to report.

   Separately, `git diff HEAD -- docs/hooks.md claude/.claude/hooks/tests/test_marker_script.py` shows exactly one removed and one added line in each file. In `docs/hooks.md` the added line differs from the removed one only by the new sentence. In `test_marker_script.py` it differs only by the citation's file and section name.
7. Best-effort and non-gating: observe rule delivery in two fresh `claude -p` processes, not subagents of this session.
   - Launch each from this worktree's root, so `.claude/rules` resolves to this branch's files.
   - Run each in the default permission mode, with no `--permission-mode` or `--dangerously-skip-permissions` flag.
   - Pass each `--settings` carrying one `InstructionsLoaded` command hook that logs each whole payload, built as `evals/replay_bench/launch.py:55-61` builds it. The log files sit in a fresh `mktemp -d` directory outside the repository, so the probe leaves no untracked file in the tree.
   - Prompt the first to Read `claude/.claude/hooks/block-gh-pr-merge.sh`, then this plan file. Prompt the second to Read only `plugins/skill-management/hooks/require-skill-review.sh`, so no earlier load can mask the plugin glob.
   - Each prompt forbids Reading anything under `.claude/rules/`, because Reading the rule under test suppresses its later load (`docs/case-studies/claude-md-glob-zero-segment.md:119-123`).
   - A pass for each expected load is a payload with `load_reason` `path_glob_match`, a `file_path` ending in the rule's name and a `trigger_file_path` equal to that Read's target, the shape `docs/case-studies/claude-md-glob-zero-segment.md:132-133` records. The first process expects `hook-conventions.md` triggered by the hook and `plan-files.md` triggered by the plan file. The second expects `hook-conventions.md` triggered by its one Read.
   - Any other load reason for either new rule is a finding, not a pass. A missing load is inconclusive, not a failure: report it with its log. Row 23's tests pin each glob's text, and only this probe observes how the harness matches it. This observes the Read trigger only (G1).
8. `/code-review` dispatches these reviews:
   - `ai-instruction-and-memory-files` for root `CLAUDE.md` and the four rule files.
   - `skill-management:skill-review` for `plan-review-claude-config/SKILL.md`. It is hook-enforced.
   - `claude-hook-review:claude-hook-review` for the seven hook edits.

   `plugin-semver` does not apply, because no file under a plugin directory changes.

## Out of scope

- Preserved records left citing moved or deleted text (G2). These citations were relayed by Step 3 and not re-read here:
  - `docs/design-decisions/code-file-line-limit.md:11, :145` cite the stow-users bullet, which now lives in `.claude/rules/plan-files.md`.
  - `docs/design-decisions/full-suite-pytest-drift-traced-to.md:20`, `docs/design-decisions/three-tier-redaction-system.md` and `docs/case-studies/review-loop-cost-forensics.md:21, :91` cite text that stays.
  - `CHANGELOG.md` and historical `.claude/plans/` files.
- Two citations were stale before this change. Both cite a "no shared partials" rule no longer in root CLAUDE.md:
  - `claude/.claude/hooks/tests/test_reconciliation_block_consistency.py:4` is a test docstring, left for its own change under Scope discipline Axis 1.
  - `docs/reports/2026-08-10-repo-quality-audit/findings.md:342` is a record.
- Consolidating the tier-waiver text on `docs/hooks.md` § "Threat-model tiers". It goes to a follow-up PR with its own plan (row 33), which would:
  - move the shared-helper clause into that section's waiver paragraph;
  - replace the waiver text in `.claude/rules/hook-conventions.md`'s `## Hook threat model` section with a pointer to it;
  - reword both review layers' restated per-vector-gap conditions, at `code-review-claude-config/SKILL.md:59` and `plan-review-claude-config/SKILL.md:20`, to "as that section defines it";
  - reword plan-review-claude-config's S1/S2 enumeration scope at `plan-review-claude-config/SKILL.md:24` to defer to that section, because its "its tier" has no referent for a gate with no tier line;
  - re-point the pins, `_HOOK_THREAT_MODEL_SECTION` in `test_hook_alignment.py` and the affected `_TIER_DISPOSITION_SECTIONS` entries.

  That change rewrites pinned waiver-scope text, which `test_hook_alignment.py:2465-2467` requires a stated rationale for, and it edits two skill files that each need a skill-review.

  This plan does not decide where the guard sentence goes. That follow-up must put the choice to the engineer. Only the review layers read `docs/hooks.md`, at disposition (Alternatives set aside). So moving the sentence there and reducing the rule's section to a pointer would remove it from every text the guarded agent loads. That would extend row 32's accepted loss from "after compaction" to "never", a consequence row 33's quote does not cover. Keeping the sentence in a path-scoped text, such as `hook-conventions.md`, avoids that loss.
- `CONTRIBUTING.md:25-27` restates the merge rule, and `CONTRIBUTING.md:31` cites the redaction heading. Both stay accurate and are unchanged.
- The deny texts in `block-gh-pr-merge.sh` and `deny-private-project-refs.sh` keep citing root CLAUDE.md, because the headings they cite stay there.
- `select-tests.py` keeps mapping root CLAUDE.md to hooks-tests, because `test_claude_md_excludes.py:74-77` still reads the file.
- The claude-hook-review plugin is unchanged, and no `plugins/**` rule is created.
- A durable test pinning the three cited headings and row 12's phrases. Two of the headings need their literals in `test_block_gh_pr_merge.py` and `test_deny_private_project_refs.py` moved to a shared constant first. The rest carry a drift cost of a stale citation only (row 25).
- `plugins/lovable-cloud/lib/token-path.sh` stays outside the hooks rule's paths (row 2).
- Resolution tests for the new `README.md` citations in `plan-files.md` and `skill-and-agent-self-review.md`. Only the plans rule's two threat-model citations, which rows 4 and 29 depend on, join a test.
- An always-loaded pointer saying path-specific contributor instructions belong in `.claude/rules/`. Every root `CLAUDE.md` change already gets an `ai-instruction-and-memory-files` review, which owns placement (`claude-skills/skills/code-review/SKILL.md:215`).
- A check that compares a gate's tier with the input the gate reads, and extending `/code-review`'s claude-hook-review prescription from `claude/.claude/hooks/*.sh` to `plugins/*/hooks/*.sh`. Both gaps predate this change, and each needs a file outside this plan's list (row 4).
- Widening the stowed `claude/.claude/CLAUDE.md` rule "NEVER route around a denial" to cover a shape a gate misses. That file reaches the guarded agent in every project, but changing it changes text every stow user loads (row 28).
