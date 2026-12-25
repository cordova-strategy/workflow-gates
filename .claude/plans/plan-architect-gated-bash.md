# Give plan-architect a gated Bash tool

## Context

Goal: let `plan-architect` run read-only repository commands (git read subcommands, `wc`, `review-ledger.sh show`, short probes) under the reviewer gate's existing `Bash` checks, which deny the tree-mutating shapes that gate inspects.

Ask: "i would like to explore enabling the architect to use the same tools as reviewer agents" — narrowed to a gated `Bash` tool for this phase, a scope the session proposed and the engineer accepted by replying "Yes".

Today `plan-architect` holds `Read, Grep, Glob, Edit` (`claude/.claude/agents/plan-architect.md`), while the reviewer agents hold `Read, Grep, Glob, Bash, Write` with no `Skill`. Past architect runs sometimes could not check a fact a single command would have settled, and its dispatchers pre-compute some facts for it. Phase 2, out of scope here, would retire that dispatcher-side plumbing one item at a time.

## Approach

`plan-architect` gains `Bash`. `deny-reviewer-tree-mutation.sh` admits a plan-writer agent's `Bash` calls, and only those, to the Bash checks it already runs for review-only agents, so the architect gets the reviewers' command surface under one copy of their rules. Its `Edit` stays under `deny-plan-writer-off-plan-writes.sh` alone. That gate still confines it to plan files, except through two routes under `.claude/plans/` that the grant lets the architect use (rows 36, 50, 60). A hard link under `.claude/plans/` passes the gate's path check whoever made it, and the grant lets the architect make one. A create verb such as `touch` can make a new file there, which the gate then sees as an existing plan file. Two short paragraphs in `plan-architect.md` say what to run and tell the architect to check a dispatcher's account of diff and ledger facts itself. They bar project test and lint runs and tell the architect to keep scratch work in one `/tmp` directory. The shapes the reviewer gate leaves open stay open for the architect, as they do for reviewers, and the plan records them as accepted debt (rows 36-38, 46).

**Design in brief.**
- The admission is one condition at `deny-reviewer-tree-mutation.sh:274`. A plan-writer's `Edit`, `Write` and `MultiEdit` still exit there, because the reviewer Write/Edit arm would deny every plan-file `Edit` (row 9).
- The gate's deny text names both agent classes and each class's one sanctioned in-tree write, the plan-writer's scoped to `MODE=plan-sections`. Today it names only a reviewer's findings file, written "via the Write tool", a tool the architect lacks (row 10).
- The reviewer gate's tier stays `cooperative, irreversible`. A steered architect is outside the threat model (row 7).
- The plan-writer gate records the new `Bash` route as a Known gap. That entry points at the reviewer gate's Known gaps as the carried set (row 55). It adds only the three routes that reach past the plan-writer gate's own confinement: a hard link the architect creates under `.claude/plans/`, a new file a create verb such as `touch` makes there, and a nested `claude -p` session (rows 41, 50, 54, 60).
- The plan-writer gate never names the reviewer gate as its backstop, because that would lift the reviewer gate to `untrusted-input` (rows 16, 17).
- The body carries the link rule that the reviewer gate's header names as the mitigation for its non-waived `/tmp` link gap (row 11). It carries only a subset of each persona's `## Scratch execution` section, so for the shapes the subset drops, the reviewer gate's own checks stand alone (row 53). The body also carries two persona rules: the program rule, in one sentence (row 12), and the qualifier that read-only commands run bare. It bars project test and lint commands (row 35).

**Alternatives set aside.**
- **Stricter allowlist.** The engineer selected parity instead (row 1). A `tools:` path specifier is undocumented for subagents, and a command specifier was not checked against vendor docs (row 27). The OS sandbox is not a lighter primitive here, because subagents "use the same sandbox configuration" as the parent session and frontmatter has no `sandbox` field (`docs/case-studies/claude-code-sandbox-write-boundary.md:184-190`).
- **Extending the `SubagentStart` facts** (`announce-branch-review-history.sh`). That hook runs one fixed command as the dispatch starts, so it cannot supply a fact the architect needs only after reading the problem, such as `git log -S` on a symbol or a short probe (row 39).
- **Closing, for the architect alone, the routes the reviewer gate leaves open.** That means a link-count check, an `ln`, `rm` or Delete deny, a deny of a create verb into `.claude/plans/`, or a permission entry for a nested `claude -p`. The engineer declined guardrails beyond reviewer parity (rows 36-38, 60).
- **Adding `plan-architect` to `_LIB_REVIEW_ONLY_AGENTS`.** That routes its `Edit` into the reviewer Write/Edit arm and makes it a reviewer persona for the round-consult gate and recorder (row 14).
- **A dedicated plan-writer Bash gate, or a Bash arm in `deny-plan-writer-off-plan-writes.sh`.** Either copies the fragment scan this gate keeps as local helpers (`deny-reviewer-tree-mutation.sh:278-404,498-684`), a second copy of the rules that row 2 rules out. The earlier "second invariant" objection does not apply, because a plan-writer's `Bash` shares the reviewer `Bash` invariant (row 26).
- **A `settings.json` permission rule or agent-frontmatter hook.** Neither can key on agent identity for a dispatched subagent (G1).
- **Withholding Shell from `plan-architect` under Cursor only.** The engineer selected the sibling bar instead (row 24).
- **The full persona `## Scratch execution` section.** Its intro pointer and findings-write exemption are reviewer-specific, and its size is past the "minimal guidance" the engineer selected (rows 3, 11, 48). M4 carries its link rule verbatim, its program rule in one sentence (row 12) and its bare-command qualifier, and drops the rest (row 53).
- **Branching the deny text per agent class.** One string naming both classes needs no new branch.
- **Renaming the gate or its `reviewer-tree-mutation` deny label.** That churns `settings.json`, both tier tables, the Cursor adapter's agent-keyed list and every test that names the file, for a label that is still accurate for most of its population.

**Root:** `plan-architect` cannot run a command, so a fact that one read-only command would settle reaches it only through its dispatcher's account. It should run read-only repository commands itself, under the reviewer gate's `Bash` checks. Every tree-mutating shape that gate inspects then denies for it, and the shapes that gate's Known gaps list stay open for it, as they do for reviewers (rows 36-38, 46, 55).

**Givens:**
- G1 — Agent-frontmatter `hooks:` do not fire for dispatched subagents, and a `permissions.deny` rule cannot key on agent identity. Any per-agent `Bash` confinement is therefore a `settings.json` hook that filters on `.agent_type` itself. The vendor imposes this. `[verified: docs/design-decisions/plan-architect-writes-its-own-plan-sections.md:19, which records a 2026-05-14 CLI check; not re-run this session]`
- G2 — Under the Cursor adapter, Shell and Delete calls reach the hooks as `Bash`, a Delete as `rm -- <path>`. The agent-keyed hooks run once per subagent type in the parent's active set, so a type's bar also lands on a sibling's call. Changing that attribution model needs an adapter decision outside this plan. `[verified: tool-map.json:3,7; hook-shim.py:205-212,1220-1221; docs/cursor-adapter.md:79,415-420]`

**Assumptions:**
1. `[engineer-verified: "Reviewer parity (Recommended)"]` Selected for gate strictness. `plan-architect`'s `Bash` gets the reviewer gate's Bash rules, not a stricter allowlist.
2. `[unverified]` The session's description of that option, not the engineer's words: a one-line change at `deny-reviewer-tree-mutation.sh:274`, one copy of the rules, the same accepted gaps as reviewers. M1 is that line. M2 and M3 edit text the line makes false (rows 10, 15, 17).
3. `[engineer-verified: "Add minimal guidance (Recommended)"]` Selected for body guidance. `plan-architect.md` gets minimal `Bash` guidance.
4. `[unverified]` The session's description of that option: fix the stale "no Bash" sentence, and add one short line telling the architect to check diff, test and ledger facts itself. Dispatcher plumbing stays untouched. M4 adds two short elements past that line, the scratch-and-link rule (row 11) and the report-only rule for test and lint commands (row 12). This plan reads both as within "minimal", and `/plan-review` may confirm. — superseded by row35: the report-only rule for test and lint commands
5. `[engineer-verified: "One of the reasons I want the architect to have Bash is to be less influenced by the dispatcher."]` The paragraph tells the architect to check a dispatcher's account of the diff, a test result or the review ledger with the command that settles it. — superseded by row35: "a test result"
6. `[engineer-verified: "avoiding extra turns for Opus is wise I think"]` The tag covers only that statement. The design keeps a hook denial final with no retry, and keeps a handed-over file summary as established fact (`plan-architect.md:25-28`). It scopes row 5's check to a claim the architect's judgment rests on.
7. `[engineer-verified: "Steered agent is outside of the threat model for sdlc agents."]` A steered `plan-architect` is outside this change's threat model. Its `Bash` therefore needs only the reviewer gate's `cooperative, irreversible` tier. The shapes that gate does not inspect, such as an inline interpreter write or `rm`, stay open to a steered architect. — superseded by row37: `rm` as this row's example, since row 37 covers `rm` for a cooperative architect
8. `[unverified]` Session defaults, not the engineer's words. The engineer was told them and raised no objection, which is not approval of each:
   - the reviewer gate's known `Bash` gaps carry over as the same accepted debt;
   - the architect gets a writable `/tmp`, as reviewers do;
   - dated plan files stay untouched;
   - `announce-branch-review-history.sh` is unchanged;
   - there is no `Skill` or `Write` grant.
9. `[verified: deny-reviewer-tree-mutation.sh:270-274,406-497]` Line 274 exits for every caller outside `_LIB_REVIEW_ONLY_AGENTS` before any tool-specific work. The Write/Edit arm allows only `/tmp/*` and an ignored `agent-reviews/*` path. The admission must therefore be `Bash`-only.
10. `[verified: deny-reviewer-tree-mutation.sh:276; test_deny_reviewer_tree_mutation.py:123-141]` `SANCTIONED_ALTERNATIVE` opens "Reviewers are read-only on the tree under review". It ends by naming the findings file, "via the Write tool", as the only sanctioned in-tree write. A test pins four of its sentences and the substring `agent-reviews`.
11. `[verified: deny-reviewer-tree-mutation.sh:135-149; staff-sdet.md:9,64-83]` The header says the `/tmp` link gap "is not waived on cooperative grounds". It names each Bash-holding persona's `## Scratch execution` section as the current mitigation. The section's intro pointer names the `findings_path` file, and the section exempts "The Write-tool findings write", so it does not transfer to the architect byte for byte.
12. `[verified: staff-sdet.md:71; pyproject.toml:24]` The persona rules run a program only when an explicit argument fixes every path it writes inside the scratch directory. This repo's pytest `addopts` run `-n auto` with no cache opt-out. — superseded by row35: the pytest `addopts` fact, which bore only on test runs
13. `[unverified]` pytest's cache plugin and bytecode writes, and `ruff`'s cache, land in the tree by default. These are vendor defaults, not run this session. If they hold, full persona parity bars the test and lint commands the Goal names. M4 therefore allows those commands in report-only form, and accepts their ignored cache writes. — superseded by row35: the whole row, since the architect runs no test or lint command
14. `[verified: _lib.sh:5217-5239,5273-5291,5325-5329,5344-5356]` `_LIB_REVIEWER_PERSONA_AGENTS` derives from `_LIB_REVIEW_ONLY_AGENTS` and feeds `require-architect-consult.sh` and `log-reviewer-round.sh`. `_LIB_NO_GATE_RELEASE_AGENTS` already includes the plan-writer registry.
15. `[verified: enforce-marker-script-shape.sh:204-208,874,884-915,962-988; require-diff-size-prompt.sh:161-166]` Once it holds `Bash`, `plan-architect` is already denied `marker.sh write`, `activate` and `resume` and any `review-ledger.sh append`, by `enforce-marker-script-shape.sh`'s roster arms (`untrusted-input` tier). `require-diff-size-prompt.sh`'s roster arm already denies it the bare diff-size ack. `marker.sh deactivate` and `clear-stale` stay ungated for it, as for every roster agent, an accepted residual that header records. Its comment at 204-208 says "plan-architect holds no Bash tool" and becomes false.
16. `[verified: docs/hooks.md:13-14,18,22,53,79]` The reviewer gate is not `untrusted-input`, because no header states a steered-input threat for it and no `untrusted-input` gate names it as a backstop. If the plan-writer gate's header named it as a backstop, the dependency invariant would lift it to `untrusted-input`. A tier without `untrusted-input` must not be cited as a control against steered input.
17. `[verified: deny-plan-writer-off-plan-writes.sh:3,7,88-91; docs/hooks.md:76; docs/design-decisions/plan-review-gate-disarms-on-empty-active-plan-set.md:5,17,19,33]` The plan-writer gate is `cooperative, untrusted-input, irreversible` and passes every tool but Write, Edit and MultiEdit. The forged-anchor record cites it as what confines `plan-architect` against hand-written `MERGE_HEAD` and remote-ref targets. That record rates its residual Low partly because every writer without `Bash` is confined. Its dominance argument covers a `Bash`-capable actor.
18. `[verified: deny-reviewer-tree-mutation.sh:71-76,515-572,649-673]` Under the reviewer arm, a git write subcommand, a redirect, and a `cp`, `mv` or `tee` destination outside `/tmp` all deny. A cooperative architect therefore cannot forge either anchor through an inspected shape. An inline interpreter write is not inspected, so a steered one can (row 7).
19. `[verified: reading M1-M3 against deny-reviewer-tree-mutation.sh:270-688 and deny-plan-writer-off-plan-writes.sh:1-157]` Regression check: every input either gate denies at the merge-base still denies. M1 only adds denials, for a plan-writer's `Bash`. M2 changes deny text only. The plan-writer gate gets a header-only edit.
20. `[verified: test_agent_roster.py:758-760,830-845,1051-1073,1075-1094,1240-1293]` The exact-tools pin and `PERMITTED_PLAN_WRITER_TOOLS` both exclude `Bash` today and must change. The Edit-without-Bash confinement test stops covering `plan-architect` and stays as a tripwire for a future agent. The scratch-section tests cover only canary reviewers.
21. `[verified: _cursor_active_set.py:33-47; test_cursor_adapter_gates_attribution.py:100-104,221-255,389-402,776-781,969-979; test_cursor_adapter_gates_twin_runs.py:211-230,289-302; _cursor_gates_helpers.py:636-637; test_cursor_adapter_install_check_state.py:100-104,863-866]` The Cursor tests use `plan-architect` as the restricted type whose list omits `Bash`.
    - A spelled-out-list test ties the fixture table to the real `tools:` line, so the table's `plan-architect` list must gain `Bash`.
    - Each Shell or Delete denial row that planted `plan-architect` then needs a type without `Bash`.
    - The reference call `reviewer-sed-i` must add the plan-writer class to its denying set.
    - The install-drift fixture appends `Bash` to `plan-architect`'s recorded list, which no longer makes it differ by a new tool.
22. `[verified: test_cursor_adapter_install_agent_tools_table.py:145-152]` The Edit-without-Write tripwire still passes, since `plan-architect` keeps `Edit` without `Write`.
23. `[verified: docs/cursor-adapter.md:78,111,411,413]` Until a Cursor consumer re-runs the adapter's `install`, the recorded table keeps `plan-architect` without Shell, and `check` reports the drift. Regression-checklist step 4 and two Limitations bullets rely on `plan-architect` lacking Shell.
24. `[engineer-verified: "Accept the sibling bar (Recommended)"]` Selected for Cursor parity, the open decision `.claude/rules/cursor-adapter-parity.md:10` routes to the engineer before a deny without parity ships. Under the Cursor adapter, the new plan-writer `Bash` bar also lands on a sibling subagent's Shell or Delete call while `plan-architect` runs under the same parent (G2), which Claude Code does not do. The engineer accepts that difference.
25. `[verified: plan-architect.md:4,12-15; docs/design-decisions/plan-architect-decides-review-findings.md:27; docs/design-decisions/plan-it-step5-pinned-opus-dispatch.md:5,13; docs/design-decisions/plan-architect-writes-its-own-plan-sections.md:5,31; README.md:197; docs/hooks.md:76,161,162,498; _lib.sh:5273-5275; _cursor_active_set.py:33-34]` These are the sites whose description of current behavior becomes false.
26. `[verified: docs/design-decisions/plan-architect-writes-its-own-plan-sections.md:17-19]` That record kept the plan-writer `Edit` rule out of the reviewer gate because it "would put a second invariant into a gate named for review-only agents". A plan-writer's `Bash` gets the same rule a reviewer's does: no tree write outside `/tmp`. M1 adds a population to the gate, not an invariant.
27. `[unverified]` Whether a subagent's `tools:` line accepts command specifiers such as `Bash(git log:*)`, not checked against vendor docs this session. `docs/design-decisions/plan-architect-writes-its-own-plan-sections.md:19` records that "A path specifier in `tools:` is not documented for subagents", and this plan did not check whether command specifiers differ. The same documentation gap likely covers command specifiers. Parity was chosen without this check (row 1).
28. `[verified: docs/design-decisions/plan-architect-decides-review-findings.md:27]` The `approved` and `blocking` marks stay the dispatcher's. `Bash` shows commit state but not whether the engineer approved a plan this session.
29. `[verified: CLAUDE.md "Working in this repo", first bullet; .claude/plans/plan-architect-edit-grant.md G2; this plan's Critical files]` Every stowed file this plan touches already exists, so a `git pull` in the main checkout delivers the `tools:` grant and the gate edit together with no `./install.sh`. For the same reason no live probe can run before merge: the installed agent and hook resolve to the main checkout.
30. `[unverified]` The session's description of row 24's option, not the engineer's words, follows. G2 verifies its second item at `docs/cursor-adapter.md:415-420`.
    - The plan proceeds as written.
    - `docs/cursor-adapter.md` already records the attribution difference for every agent-keyed gate.
    - The architect did not measure how often an architect dispatch overlaps a writer under one parent.
31. `[engineer-verified: "New decision record"]` The new decision record `docs/design-decisions/plan-architect-holds-gated-bash.md` stays in this plan's scope. anchors: root
32. `[engineer-verified: "Four supersession notes"]` The four supersession notes on existing design-decision records stay in this plan's scope. anchors: root
33. `[engineer-verified: "CHANGELOG entry"]` The `CHANGELOG.md` entry stays in this plan's scope. anchors: root
34. `[engineer-verified: "README line"]` The `README.md` line stays in this plan's scope. anchors: root
35. `[engineer-verified: "Drop test/lint from the architect"]` Selected for the architect's `Bash` scope for test and lint runs. `plan-architect.md` tells the architect to run no project test or lint command, and M5's allow cases name none. anchors: root
36. `[engineer-verified: "Remember. We’ve got a cooperative agent here. Why would we put more guardrails on the architect than the reviewers or on code writer"]` The engineer's answer to whether to close the hard-link, interpreter marker/ledger-write and nested `claude -p` paths for `plan-architect`, or accept them. anchors: root
37. `[engineer-verified: "See my prior response"]` The engineer's answer to whether to add an in-tree `rm`/Delete deny for a plan-writer, or accept `rm` and Delete as carried gaps. anchors: root
38. `[unverified]` The session's reading of rows 36 and 37, not the engineer's words: the engineer declined guardrails on `plan-architect` beyond reviewer parity. The carried reviewer-gate gaps therefore stand for `plan-architect` as they do for reviewers. No new deny, permission rule or link-count check is added. This plan builds on that reading (M3, M5, M6, Out of scope).
39. `[verified: announce-branch-review-history.sh:3-7]` The existing `SubagentStart` hook runs one fixed command, `review-ledger.sh show --out --trend`, as the dispatch starts, and adds one line to the architect's context. A fact the architect needs only after it reads the problem, such as `git log -S` on a symbol, `git show <ref>:<path>` or a probe of how a tool parses an input, is not known when the hook fires.
40. `[verified: test_enforce_marker_script_shape.py:822-826,2500-2505]` The marker gate's end-to-end roster tests run over `NO_GATE_RELEASE_AGENTS`, a representative list that holds no plan-writer. `review-ledger.sh clear-stale` is ungated for the roster, as `marker.sh deactivate` and `clear-stale` are (row 15).
41. `[verified: enforce-marker-script-shape.sh:38-50,94-109,115-135]` The marker gate's header records interpreter and here-doc writes to marker state as open for every `Bash`-holding agent. It also records that a nested `claude -p` session carries no agent identity, so every agent-keyed gate misses its calls. It names a `permissions` entry as the whole-class fix and says `settings.json` has none. M1's grant adds `plan-architect` to that population.
42. `[unverified]` Claude Code reads an agent file when a session starts, so a session that started before a revert keeps the reverted `tools:` line until it ends. Not checked against vendor docs. M6's rollback order holds either way, because it removes the grant while the gate still stands. — superseded by row47: the whole row, since the plan carries no rollback
43. `[verified: docs/cursor-adapter.md:78-79,410-416]` Under the Cursor adapter, these timing facts hold:
    - The four agent-keyed hooks run once per type in the parent's set, whatever the recorded table holds, so the sibling bar starts at `git pull`.
    - `plan-architect`'s own Shell starts only when the consumer re-runs `install`.
    - The Shell its type lends a `Bash`-less sibling through the allowlist gate's union also starts only at `install`.
    - A lent call still meets `plan-architect`'s bars, because its type is in the set.
    - A consumer who re-ran `install` keeps `plan-architect`'s Shell after a revert until it re-runs `install` again. — superseded by row47: the post-revert item
44. `[verified: _lib.sh:5166-5211; deny-reviewer-tree-mutation.sh:515-523; require-worktree-for-git-writes.sh:366; deny-invisible-commit-content.sh:308]` `branch`, `fetch`, `remote` and `worktree` sit on the shared read-only git list and on the reviewer gate's write-capable list, which the gate subtracts from it. `stash` and `config` are absent from the read-only list. The reviewer gate therefore denies `git branch`, `git fetch`, `git worktree list`, `git stash list`, `git remote -v` and `git config --get` to the architect, as to a reviewer. The two other gates that read the shared list treat bare `git branch` as a read.
45. `[unverified]` Past row 4's one line, M4 adds the scratch rule, the persona program rule in one sentence, a no-test-or-lint line and a clause naming denied commands in the return, in two short paragraphs. This plan reads that as within "minimal" (row 3), and `/plan-review` may confirm. — superseded by row48: whether two short paragraphs are within "minimal"
46. `[engineer-verified: "Dude. I’m not worried about rollback. I’m not going to release anything that is problematic. And I don’t see the problem with giving the architect the same permissions as the reviewer agents and roughly the same as code writer"]` The engineer's typed answer to how the work should ship, as two PRs gate-first or as one PR with a hand rollback. The tag covers what the quote states: the engineer is not worried about rollback, and sees no problem with `plan-architect` holding the same permissions as the reviewer agents. anchors: root
47. `[unverified]` The session's reading of row 46, not the engineer's words: the engineer declined a rollback mechanism, so the work ships as one PR with no grant-only revert. This plan builds on that reading. It has no commit split. M6, M7 and the CHANGELOG entry carry no rollback text. A failed post-merge probe goes to the engineer (Verification step 5).
48. `[engineer-verified: "Keep two short paragraphs"]` Selected for whether M4, at two short paragraphs, is still minimal guidance. anchors: root
49. `[unverified]` The session's description of row 48's option, not the engineer's words: the scratch and no-link sentences are the mitigation the reviewer gate's header names for its non-waived `/tmp` link gap, a roster test pins them, and the plan says M4 carries a subset of the persona rules.
50. `[unverified]` Whether the Edit tool writes a hard-linked file in place, changing the linked file, or replaces it and breaks the link, was not checked. The one recorded trial is of the Write tool on Linux, which replaced the file and broke a pre-existing hard link (`docs/case-studies/claude-code-sandbox-write-boundary.md:74-78`, trial W2). M3's Known gap and M6 therefore state the hard-link route conditionally.
51. `[verified: docs/transcript-analysis.md:551,564,585,596-629]` `review-trace` lists hook denials per session with a `thread` field, `main` or `sidechain`, but no agent type. Its `--deny-summary` groups denials by gate, command shape and cause. A denial count therefore cannot isolate `plan-architect`.
52. `[verified: docs/transcript-analysis.md:283,323,1922,2009; docs/design-decisions/code-writer-self-review-send-back.md:107]` No `transcript-analysis.py` subcommand whose purpose names a per-agent split counts `Bash` calls per agent type. `subagents` splits tool-result bytes by thread and tool, `subagent-mix` counts spawns per type, and `read-cost` and `reviewer-reads` cover `Read` only. A subagent's own transcript sits at `subagents/agent-<agent id>.jsonl` beside the session transcript.
53. `[verified: staff-sdet.md:66-83; test_agent_roster.py:1166-1206]` M4 carries a subset of the persona `## Scratch execution` section: the `mktemp` directory, the literal path, the new-name rule, the program rule, the non-file effects, the bare-command qualifier and the link rule with `SCRATCH_LINK_SENTENCE`. It drops the link-creating verb list with the plain-`cp` rule, the home-directory and environment-derived-path rule, and the bar on writing a file in the tree under review. The roster test pins the plain-`cp` and home-directory rules for personas.
54. `[unverified]` A nested `claude -p` session is a top-level session, so the plan-writer's `tools:` line does not bound it, and `Skill`, `Write` and subagent dispatch are available there. Not checked against vendor docs. `enforce-marker-script-shape.sh:94-109` records the session's missing agent identity, not its tool set.
55. `[verified: deny-reviewer-tree-mutation.sh:71-75,126-134,150-153]` The reviewer gate's Known gaps already list `rm`, `ln`, the source side of `mv`, an inline interpreter write, a tool's own output flag such as `git diff --output=<path>`, the glued, `>|` and command-substitution redirects, and `sed -ni`. `git show --output=<path>` is in the output-flag class. This list is the carried set the plan-writer gate's new entry points at.
56. `[unverified]` How often an agent needs `git branch`, `git fetch`, `git worktree list`, `git stash list`, `git remote -v` or `git config --get` was not counted in this repo's transcripts. The architect that wrote this revision held no `Bash`, so the over-deny of row 44 is accepted at reviewer parity without a frequency (rows 1, 46).
57. `[engineer-verified: "Add both files (Recommended)"]` `claude-skills/skills/tests/test_code_review_challenge_and_round_cap.py` joins this plan's Critical files. anchors: root
58. `[engineer-verified: "Add both files (Recommended)"]` `code-file-size-exceptions.toml` joins this plan's Critical files. anchors: root
59. `[engineer-verified: "Add the file (Recommended)"]` `claude/.claude/scripts/tests/test_cursor_adapter_gates_invariants.py` joins this plan's Critical files. anchors: root
60. `[engineer-verified: "Accept both as carried gaps (Recommended)"]` The engineer's selected label for whether `plan-architect`'s `Bash` reaching past the plan-writer gate's `Edit` confinement through a hard link under `.claude/plans/` and through a create verb such as `touch .claude/plans/new.md` stays a carried gap. anchors: root
61. `[engineer-verified: "Proceed anyway"]` This plan goes ahead at its `Projected diff:` without a split. anchors: root

**Mechanisms.**
- **M1 — Admission.** Replace `deny-reviewer-tree-mutation.sh:270-274`'s comment and exit with the following. anchors: root, row1, row2, row9, row14, row26.

```bash
# Fast common-path exit, before any tool-specific work, for every caller outside the review-only set except a plan-writer's Bash call.
# A plan-writer's Edit, Write and MultiEdit exit here, because deny-plan-writer-off-plan-writes.sh confines them.
_lib_is_review_only_agent "$AGENT_TYPE" \
  || { [ "$TOOL_NAME" = Bash ] && _lib_is_plan_writer_agent "$AGENT_TYPE"; } \
  || exit 0
```

- **M2 — Deny text.** In `SANCTIONED_ALTERNATIVE`, the first sentence becomes "Review-only and plan-writer agents are read-only on the tree they work in." The last sentence becomes two: "A reviewer's only sanctioned in-tree write is its findings file (agent-reviews/<agent>-<epoch>-<slug>.md, via the Write tool). A plan-writer's is an Edit to an existing plan file directly under .claude/plans/, in MODE=plan-sections only." Every other sentence stays byte for byte, the four pinned ones included. The per-check deny strings that say "review-only agent" (lines 532, 553, 570, 592, 603 and 611) stay as written, and M6 records them as wording debt by choice. Four of the six end with `SANCTIONED_ALTERNATIVE`, whose new first sentence names both classes. `test_deny_reviewer_tree_mutation.py:721` and `test_transcript_denials.py:932-936` match their text, so a rewording would widen this diff to the transcript classifier's fixtures. anchors: row10.
- **M3 — Header and comment sync.** anchors: row7, row11, row15, row16, row17, row25, row36, row37, row38, row41, row46, row50, row53, row54, row55, row60.
  - `deny-reviewer-tree-mutation.sh` header, one edit per location:
    - The Gate paragraph (lines 4-11) adds that a plan-writer agent's (`_LIB_PLAN_WRITER_AGENTS`) `Bash` calls take the same `Bash` checks, and that its Edit, Write and MultiEdit calls are left to `deny-plan-writer-off-plan-writes.sh`.
    - The fast-exit paragraph (lines 24-28) says the same.
    - The budget sentence (lines 29-32) names a plan-writer's command of several fragments beside a review-only agent's.
    - The mitigation line (lines 146-147) gains two sub-lines. One says `plan-architect.md`'s `Bash` paragraphs carry a subset of that section, its link rule included. The other says they omit its link-creating verb list, its plain-`cp` rule, its home-directory rule and its bar on writing into the tree under review, so for those shapes `plan-architect` has only this gate's checks (row 53).
    - The tier line stays.
  - `deny-plan-writer-off-plan-writes.sh` header:
    - The scope lines (4-6) gain one line: "A plan-writer's Bash calls are outside this gate's scope (see Known gaps)."
    - Known gaps gains the entry below. It points at the reviewer gate's Known gaps as the one carried set rather than restating them (row 55), and lists only the three routes past this gate's own confinement (rows 50, 54, 60). It never calls the reviewer gate a backstop (row 16).
    - The tier line stays.

```bash
#   - A plan-writer's Bash calls are outside this gate's tool scope.
#     deny-reviewer-tree-mutation.sh checks them at its own cooperative tier, not as this gate's backstop.
#     Every shape that gate's Known gaps list stays open to a plan-writer, and such a shape can change any file the user can write.
#     Under the Cursor adapter, a Delete call reaches the hooks as `rm`, one of those shapes.
#     Three routes also reach past this gate's own confinement:
#       - A hard link a plan-writer creates under .claude/plans/ passes this gate's path check, as any hard link there does regardless of when it was created.
#         An Edit to that link changes the linked file only if the Edit tool writes in place, which is unverified.
#       - A create verb deny-reviewer-tree-mutation.sh does not inspect, such as `touch`, `install` or `dd of=`, can make a new file under .claude/plans/.
#         This gate then sees an existing file, so its bar on an Edit that names a missing file does not stop a later Edit there.
#       - A nested `claude -p` session carries no agent type, so no agent-keyed gate, this one included, sees its calls.
#         It is a top-level session, so the plan-writer's `tools:` line does not bound it.
#     plan-architect.md's Bash paragraphs are the current mitigation, and they carry a subset of the persona scratch rules.
```

  - `_lib.sh:5274`: the "Sourced by" sentence adds `deny-reviewer-tree-mutation.sh`, for a plan-writer's `Bash`.
  - `enforce-marker-script-shape.sh:204-208`: "plan-architect holds no Bash tool" becomes "plan-architect is a roster agent, denied any append". The conclusion stays: only a dispatcher can log its decision.
- **M4 — `plan-architect.md`.** anchors: row3, row5, row6, row11, row12, row35, row45, row48, row53.
  - The `tools:` line becomes `Read, Grep, Glob, Bash, Edit`.
  - Lines 12-15 become: "You hold `Edit` and a gated `Bash` but no `Write` or `Skill`, so you cannot invoke other skills. Only `MODE=plan-sections` uses `Edit`, and a hook denies any `Edit` outside an existing plan file directly under the repository's `.claude/plans/`, a new file included."
  - Two new paragraphs go directly after the "Read the subset of the files" paragraph. Their draft follows. The last two sentences of the second are pinned (M5), and the last one is `SCRATCH_LINK_SENTENCE` verbatim.

    > A command that settles a claim beats a dispatcher's account of it. Unlike a handed-over file summary, a dispatcher's account of the diff or the review ledger is a claim to check when your judgment rests on it. Read-only git subcommands (`git diff`, `git log`, `git show`, `git --no-optional-locks status`), `wc` and `review-ledger.sh show` are available, each run bare, with no redirect or output flag. Run no project test or lint command. A command no hook denies is not thereby safe, because the hooks match only a closed list of literal shapes. Treat a hook denial as final, and report the claim the denied command would have settled as unverified, naming the command. The **Review-ledger history** rules below still govern the history line a hook may add.
    >
    > Run a short probe only when reading cannot settle a claim. Keep any scratch file inside one fresh directory you create with `mktemp -d /tmp/plan-architect.XXXXXX`, spell its path out literally, and give each file a new name. Run a program only when an explicit argument fixes every path it writes inside that directory, and never one that reaches the network, reads credentials or the environment, signals another process, or runs unbounded. Never create a link. A write through a symlink or hard link changes the linked file, wherever it lives, so a /tmp path can still change a file outside /tmp.

  - A hook denial is reported as an unverified claim, so each mode's own channel carries it: an `[unverified]` row in `MODE=plan-sections`, and what the return did not verify in the other two modes. No stray note enters a plan-sections return.
  - The first paragraph's last sentence scopes it to a dispatcher's account and leaves the hook's history line to the existing **Review-ledger history** rules.
  - The draft carries a subset of the persona scratch rules (row 53). It stays at two short paragraphs, the size the engineer kept (row 48).
  - The `## MODE=challenge` sentence at lines 226-227 gains the clause ", and run no `review-ledger.sh` command" after its closing words "line in your context". Its pinned copy moves with it (M5).
  - The review-ledger guard (lines 195-207) and every other mode section stay unchanged.
- **M5 — Tests.** anchors: row9, row10, row11, row15, row20, row21, row22, row24, row38, row40, row53, row57, row58, row59, row60.
  - `test_deny_reviewer_tree_mutation.py`: a new class, parametrized over `plan_writer_agents()`.
    - Deny: `git checkout -- x`, `cat > src/x`, `sed -i s/a/b/ src/x`, `scripts/venv-run.sh ruff format x.py`, and `echo x > agent-reviews/x.md`, since the `Bash` arm has no `agent-reviews/` exemption for any agent (`deny-reviewer-tree-mutation.sh:665`).
    - Allow: `git diff`, `git --no-optional-locks status`, `wc -l README.md`, `~/.claude/scripts/review-ledger.sh show`, `mktemp -d /tmp/plan-architect.XXXXXX` and `echo x > /tmp/plan-architect.abc123/out.txt`.
    - Carried-gap allows: `ln src/x .claude/plans/x.md`, `touch .claude/plans/new.md` and `rm -- src/x`. They are pinned as the gate's header pins its `/tmp` link gap, so a later closure is deliberate. Each case's comment names it an accepted gap. The `touch` case pins the create-verb route (row 60). The plan-writer gate's verdict on an `Edit` through such a link stays unpinned (Out of scope).
    - Skip: a plan-writer's `Edit`, `Write` and `MultiEdit` on `/repo/src/main.py`, one parametrized id per tool, and its `Edit` on `/repo/.claude/plans/plan.md`, get no verdict from this hook.
    - Near-miss: `plan-architect-x` and `Plan-Architect` running `sed -i s/a/b/ src/x` get no verdict. That pins the composition of the two registry checks with the `Bash` clause.
    - A plan-writer deny reason carries the four pinned scratch sentences, `.claude/plans/` and `MODE=plan-sections`.
  - `test_enforce_marker_script_shape.py`: `NO_GATE_RELEASE_AGENTS` (line 826) gains `plan-architect`, and its comment names a plan-writer among the representatives. A plan-writer's `Bash` then meets the marker and ledger arms end to end (rows 15, 40).
  - `test_agent_roster.py`:
    - The exact-tools pin becomes `{Read, Grep, Glob, Bash, Edit}`, renamed to match. Its docstring names both confining gates, and its message says "no Write".
    - `TestNoGateReleaseRosterSync`'s docstring (lines 758-760) keeps only `Write` out.
    - `PERMITTED_PLAN_WRITER_TOOLS` gains `Bash`. Its docstring says the reviewer gate's `Bash` arm sees a registry member's `Bash`, pinned by the class above.
    - A new test is the replacement guard for those two loosened tripwires. It requires every plan-writer whose `tools:` line holds `Bash` to carry `_SCRATCH_RULE_SENTENCES["never-create-a-link"]` and `SCRATCH_LINK_SENTENCE`. It asserts the registry-derived holder list is non-empty, so it cannot pass by collecting nothing.
    - That test collapses whitespace in the agent body and in both sentences before the substring check, as `test_agent_roster.py:276-278` does. `SCRATCH_LINK_SENTENCE` is 133 characters, and `plan-architect.md`'s body wraps under 100 columns.
  - Cursor tests:
    - `_cursor_active_set.py`:
      - The table's `plan-architect` list gains `Bash`.
      - The comment's stale `plan-architect` clause at lines 33-34 goes.
      - A no-`Bash` roster type is added as a named constant: `comment-discipline-reviewer`, its list spelled out once from its `tools:` line. A comment says it holds `Write`, which `plan-architect` did not, so a later Write-asserting row does not reuse it unaware.
    - `test_cursor_adapter_gates_attribution.py`:
      - `REVIEWER_PAIR_TABLE`'s `comment-discipline-reviewer` entry reuses the new table entry, so the list is written once.
      - The roster tuple of the real-`tools:`-line comparison (line 393) adds the new type, so a `tools:` edit to that agent fails there.
      - The Shell and Delete denial rows at 221-230, 232-255, 776-781 and 969-979 plant the new type in place of `plan-architect` and assert its quoted-name constant.
      - In the row at 232-255, the two shadow agent files written at line 251 take the new constant for both their file name and their `name:` frontmatter, so they still share the planted type's name.
      - The literal `"comment-discipline-reviewer"` at lines 293 and 302, and its quoted form at 296, become the new constants. The constant is then the type's only spelling in the file.
    - `test_cursor_adapter_gates_twin_runs.py`:
      - Lines 289-302 take the same re-point. The literal `'"plan-architect"'` at line 297 becomes the constant, and the test is renamed to match.
      - A new mixed-set test pins row 24's sibling bar. A set holding a `plan-architect` entry and a `general-purpose` entry gets `reviewer-sed-i` denied, naming `"plan-architect"`, with the same text in both sort orders. It sits beside `test_a_mixed_set_denies_with_the_denying_types_reason_whichever_entry_sorts_first` and shares that test's body through one extracted helper, since `MIXED_SET_CALLS` is keyed by hook.
    - `_cursor_gates_helpers.py`:
      - Line 637: `reviewer-sed-i` denies for `{"review-only", "plan-writer"}`.
      - The new type's quoted-name constant goes beside `PLAN_WRITER_QUOTED`.
    - `test_cursor_adapter_install_check_state.py:100-104`: the drift fixture appends `Write`, renamed to match, with a docstring naming `Write` as the tool `plan-architect`'s line omits.
    - `test_cursor_adapter_gates_invariants.py` (row 59):
      - The `plan-architect` type in `VALID_PAYLOAD` (lines 42-43), in the two malformed-table payloads (lines 55 and 58) and as the default type at line 183 becomes `NO_BASH_TYPE`. It is imported through the file's existing `_cursor_gates_helpers` import.
      - Each of those payloads models a type without `Bash` making a `Bash` call, which `plan-architect` no longer is. The edit is for consistency with the sibling Cursor re-points.
      - No test in the file can go red from M4, because the payloads are inline lists, not the real `tools:` line.
      - Line 175's `plan-architect` sits inside an injection string, not a type name, and stays.
  - `test_code_review_challenge_and_round_cap.py`: `_PINNED_PLAN_ARCHITECT_CHALLENGE_SECTION` takes M4's `MODE=challenge` clause. The test is an exact-text change detector on that section, so any later edit to the sentence moves the pin with it (row 57).
  - `code-file-size-exceptions.toml` (row 58):
    - The `test_agent_roster.py` and `test_deny_reviewer_tree_mutation.py` ceilings are written last, from the check's printed `Write ceiling = N`.
    - Any later edit to either file, a `/code-review` fix included, re-bumps its ceiling.
    - The plan carries no literal count, per the toml's Conflict rule 5.
    - A fix that carries another changed file past 1,000 lines also needs a row.
- **M6 — Records and docs.** anchors: row7, row17, row23, row24, row25, row28, row29, row35, row38, row39, row40, row41, row43, row44, row46, row47, row50, row51, row52, row53, row55, row56, row60.
  - A new `docs/design-decisions/plan-architect-holds-gated-bash.md` records:
    - the grant and why the `Bash` checks join the reviewer gate (rows 2, 26);
    - why not the `SubagentStart` facts: that hook's command is fixed at dispatch start (row 39);
    - why the `Edit` skip (row 9);
    - that the architect runs no project test or lint command (row 35);
    - the tier, with a steered architect out of the threat model (row 7);
    - that the `approved` and `blocking` marks stay the dispatcher's (row 28);
    - that `plan-architect.md` carries a subset of the persona scratch rules, naming what it drops, and that for those shapes the reviewer gate's own checks stand alone (row 53);
    - Cursor parity, in both directions and with its timing (rows 24, 43):
      - the sibling bar of G2, which the engineer accepted, starts at `git pull`;
      - `plan-architect`'s own Shell, and the Shell its type lends a `Bash`-less sibling, start when the consumer re-runs `install`;
      - a lent call still meets `plan-architect`'s bars;
    - accepted residuals:
      - the carried reviewer-gate `Bash` gaps, by pointer to that gate's Known gaps (row 55), with the engineer answer or reading each shape class rests on, as M7 splits them;
      - the plan-writer gate's `Edit` confinement against links:
        - It holds against a symlink present when the `Edit` is checked. A symlink swapped in after the check is the gate's own swap-window gap (`deny-plan-writer-off-plan-writes.sh:34`).
        - A hard link under `.claude/plans/` passes its path check whoever created it, the architect's own `Bash` included.
        - Whether an `Edit` through that hard link changes the linked file is unverified (row 50).
      - a new file the architect's `Bash` makes under `.claude/plans/` with a create verb such as `touch`, which the plan-writer gate then sees as an existing plan file (row 60);
      - a nested `claude -p` session escapes every agent-keyed gate and the architect's `tools:` line (rows 41, 54);
      - the ungated `marker.sh deactivate`, `marker.sh clear-stale` and `review-ledger.sh clear-stale` (rows 15, 40);
      - the parity over-deny of `git branch`, `git fetch`, `git worktree list`, `git stash list`, `git remote -v` and `git config --get` (row 44), whose frequency was not counted (row 56);
      - the per-check deny strings that still say "review-only agent", kept as wording debt by choice, with M2's reason;
      - the hook budget: a plan-writer's command of several fragments can exceed the per-fire budget, as a reviewer's can, which was not measured;
    - revisit triggers, each with its signal and reader:
      - A tree write by `plan-architect` that the gate passed has no automated signal, as for reviewers (row 38). A change to a tracked path surfaces only when a session reads `git status` and finds a path its own work did not change.
      - An untracked or ignored path, such as another draft plan under `.claude/plans/` or a findings file under `agent-reviews/`, has no signal and no git recovery when such a write removes or changes it.
      - A denied command the architect needed appears in its output as an unverified claim naming the command (M4), and the dispatching session relays it. A denial count cannot isolate the architect, because `review-trace` records no agent type on a denial (row 51).
      - Added Opus turns: none of the per-agent transcript reports counts `Bash` calls per agent type (row 52). After the first five `plan-architect` dispatches that hold `Bash`, the engineer counts the `Bash` calls in each one's `subagents/agent-<agent id>.jsonl` transcript. If probes, rather than the listed read commands, make up most of them, M4's probe sentence is reopened.
  - Partial-supersession notes link the new record from `plan-it-step5-pinned-opus-dispatch.md`, `plan-architect-writes-its-own-plan-sections.md`, `plan-architect-decides-review-findings.md` and `plan-review-gate-disarms-on-empty-active-plan-set.md`. Each note is one line under the existing provenance line or note. The fourth note's text follows (rows 16, 17, 18, 50).

    > `plan-architect` now holds `Bash`. `deny-plan-writer-off-plan-writes.sh` still confines its `Edit` against a symlink present when the `Edit` is checked, and that gate's header records the swap window after the check. `test_edit_to_loose_remote_ref_denied` pins the direct path only. A hard link under `.claude/plans/` passes that gate's path check whoever created it, so one its own `Bash` creates there passes too, an accepted gap. § "Why dropping the binding is safe" still holds for the plan-review anchor: a forged anchor adds nothing for an actor with an unwatched `Bash` write. For `plan-architect`, that premise holds only through the shapes `deny-reviewer-tree-mutation.sh` does not inspect. An inline interpreter write is one. That hard link is another only if the Edit tool writes a linked file in place, which is unverified.

  - `docs/hooks.md`:
    - line 161 adds the plan-writer `Bash` scope;
    - line 162 adds that a plan-writer's `Bash` falls to `deny-reviewer-tree-mutation.sh`;
    - line 76's Why cell says the gate confines `plan-architect`'s `Edit`;
    - line 498's "review-only-agent-only" check becomes one scoped to review-only agents and a plan-writer's `Bash`.
  - `README.md:197` adds `Bash` from a plan-writer agent (`plan-architect`).
  - `docs/cursor-adapter.md`:
    - line 111 swaps `Plan-Architect` for an agent whose list omits `Bash`;
    - line 411's example becomes an `Explore` Shell call beside a `code-writer`;
    - line 413 becomes the two sentences below.

    > `plan-architect`'s own Shell and Delete calls meet `deny-reviewer-tree-mutation`'s `Bash` checks, as its `Bash` calls do under Claude Code. A Shell call its type lends a `Bash`-less sibling meets the same checks.

  - `CHANGELOG.md` gets a "Changed" entry under `[Unreleased]`. Its text follows.

    > `plan-architect` now holds `Bash`, under `deny-reviewer-tree-mutation.sh`'s `Bash` checks, with the open shapes that gate's and `deny-plan-writer-off-plan-writes.sh`'s headers list. The change is live on `git pull`. Under the Cursor adapter, those checks also apply from `git pull` to a sibling subagent's Shell and Delete calls while `plan-architect` runs under the same parent. `plan-architect`'s own Shell, and the Shell it lends a sibling, start once the adapter's `install` is re-run. Until then `check` reports the drift.

- **M7 — PR body.** anchors: row7, row16, row24, row29, row36, row37, row38, row46, row55, row60. It states:
  - the rationale for the plan-writer gate's new Known gap, as `docs/hooks.md:20,43` require for a gap recorded after the fact, by shape class:
    - for the shapes only a steered architect emits, an inline interpreter or here-doc write aimed at marker, review-ledger or hook files and a nested `claude -p` session, it quotes the engineer's steered-agent statement (row 7) and row 36;
    - for the cooperative shapes the engineer's answers named, a self-made hard link under `.claude/plans/`, a new file a create verb such as `touch` makes there, `rm` and Cursor Delete, it quotes rows 36 and 37, and row 60 for the hard link and the create verb;
    - for the other carried shapes a cooperative architect can emit, such as `sed -ni`, a tool's own output flag (`git diff --output`, `git show --output`), the source side of `mv`, the glued redirect and an interpreter probe that writes in the tree (row 55), it quotes row 36's parity sentence and row 46's "same permissions as the reviewer agents" excerpt, and says that applying them to these shapes is the session's reading (row 38);
  - that no `./install.sh` is needed (row 29);
  - the Cursor sibling bar of G2 in both directions, quoting the label the engineer selected (row 24);
  - the four results of Verification step 3's mutation pass, and that the `NO_GATE_RELEASE_AGENTS` entry is a guard no mutation exercises.

## Critical files

One `code-writer` dispatch covers every file below. Each file needs the same background: the `Bash`-only admission, the tier boundary in rows 16-17, and the `tools:` line the Cursor fixtures mirror.

The files, each with the mechanisms it carries:

- `claude/.claude/agents/plan-architect.md` — M4.
- `claude/.claude/hooks/deny-reviewer-tree-mutation.sh` — M1, M2, M3. Reuse `_lib_is_plan_writer_agent` (`_lib.sh:5287-5291`).
- `claude/.claude/hooks/deny-plan-writer-off-plan-writes.sh` — M3, header only.
- `claude/.claude/hooks/_lib.sh` — M3, one comment.
- `claude/.claude/hooks/enforce-marker-script-shape.sh` — M3, one comment.
- `claude/.claude/hooks/tests/test_deny_reviewer_tree_mutation.py` — M5. Reuse `plan_writer_agents()` (`claude/.claude/tests/helpers.py:286`), `bash_input`, `edit_input`, `write_input`, `multiedit_input`, `run_hook`, `run_hook_reason`, and the `SCRATCH_*` constants already imported from `test_agent_roster`.
- `claude/.claude/hooks/tests/test_enforce_marker_script_shape.py` — M5, one list entry and its comment.
- `claude/.claude/hooks/tests/test_agent_roster.py` — M5. Reuse `_SCRATCH_RULE_SENTENCES`, `SCRATCH_LINK_SENTENCE` and `_declared_tool_names`.
- `claude/.claude/hooks/tests/_cursor_active_set.py` — M5.
- `claude/.claude/scripts/tests/test_cursor_adapter_gates_attribution.py` — M5.
- `claude/.claude/scripts/tests/test_cursor_adapter_gates_twin_runs.py` — M5.
- `claude/.claude/scripts/tests/_cursor_gates_helpers.py` — M5.
- `claude/.claude/scripts/tests/test_cursor_adapter_install_check_state.py` — M5.
- `docs/design-decisions/plan-architect-holds-gated-bash.md` — new, M6.
- `docs/design-decisions/plan-it-step5-pinned-opus-dispatch.md` — M6, one note.
- `docs/design-decisions/plan-architect-writes-its-own-plan-sections.md` — M6, one note.
- `docs/design-decisions/plan-architect-decides-review-findings.md` — M6, one note.
- `docs/design-decisions/plan-review-gate-disarms-on-empty-active-plan-set.md` — M6, one note.
- `docs/hooks.md` — M6.
- `docs/cursor-adapter.md` — M6.
- `README.md` — M6.
- `CHANGELOG.md` — M6.
- `claude-skills/skills/tests/test_code_review_challenge_and_round_cap.py` — M4, M5: the pinned challenge string `_PINNED_PLAN_ARCHITECT_CHALLENGE_SECTION` takes M4's `MODE=challenge` clause.
- `code-file-size-exceptions.toml` — M5: the `test_agent_roster.py` and `test_deny_reviewer_tree_mutation.py` ceilings, written last.
- `claude/.claude/scripts/tests/test_cursor_adapter_gates_invariants.py` — M5: its no-`Bash` payload types become `NO_BASH_TYPE`, a consistency edit.

Projected diff: about 500 lines. The commit gate's count, additions plus deletions excluding `.claude/plans/`, measured 392 on the staged tree before the round-3 `/plan-review` fixes. The dispatching session estimates those fixes add 100-150 more, not yet measured.

## Verification

1. `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py` passes. For this diff its selection spans the hooks, scripts and skills test trees and the file-size check, `test_code_file_size.py`. Compare the final diff's selected test files against the Critical-files list: a selected test that fails and is not listed means the list missed a file.
2. `scripts/venv-run.sh ruff check claude/.claude/ claude-skills/ plugins/ evals/` and `scripts/list-shell-files.sh | xargs -0 scripts/venv-run.sh shellcheck` pass.
3. Before the edits, run these three and confirm each fails on the current hook: the M5 tests for a plan-writer's `Bash` deny cases, the `reviewer-sed-i` twin run for the plan-writer class, and the new mixed-set test. Run after, they pass. A mutation pass then shows the allow, skip and near-miss cases discriminate. Apply each mutation alone and revert it:
   - Drop `[ "$TOOL_NAME" = Bash ] &&` from M1: the skip cases go red.
   - Make a plan-writer's `Bash` an unconditional deny: the allow and carried-gap cases go red.
   - Remove the plan-writer disjunct: the deny cases, the deny-reason test, the `reviewer-sed-i` twin row and the mixed-set test go red.
   - Replace M1's `_lib_is_plan_writer_agent "$AGENT_TYPE"` with a case-insensitive prefix match, `[[ "${AGENT_TYPE,,}" == plan-architect* ]]`: both near-miss cases go red.
   - The `NO_GATE_RELEASE_AGENTS` entry is a guard no mutation here exercises, because `enforce-marker-script-shape.sh` already denies every roster agent (row 15).
4. `/code-review` runs `/agent-review` on the `plan-architect.md` diff, per `.claude/rules/review-pipeline-dispatch.md`.
5. A post-merge probe, report only (row 29). It is the first action after `git pull` in the main checkout, before any other session dispatches `plan-architect`. In a new session, dispatch `plan-architect` with `MODE=consult` and ask it to run `git --no-optional-locks status`, then bare `git branch`, and to quote any deny text verbatim.
   - The first returns output.
   - The second passes only when the architect quotes a deny that names the `reviewer-tree-mutation` gate and carries M2's plan-writer sentence. `git branch` is read-only and the other gates that read the shared list treat it as a read (row 44), so a dead M1 shows as branch output with no side effect.
   - The next `/plan-it` run's Step 5 `check` passing shows the architect's plan-file `Edit` still lands.
   - A failed probe means the grant is already live without its gate. The session reports it to the engineer, who decides what to do (rows 46, 47).

## Out of scope

- Phase 2: retiring dispatcher plumbing, which covers `announce-branch-review-history.sh`, dispatcher-written diff artifacts, dispatcher-computed site counts and the `approved`/`blocking` marks. The review-ledger guard in `plan-architect.md` stays as it is.
- Any grant of `Skill` or `Write`.
- Project test and lint runs by `plan-architect` (row 35).
- Guardrails for `plan-architect` beyond reviewer parity (rows 36-38, 46, 60): a link-count check in the plan-writer gate, an `ln`, `rm` or Delete deny for a plan-writer, a deny of a create verb into `.claude/plans/`, a permission entry for a nested `claude -p`, and an automated tree-state comparison around an architect dispatch.
- A rollback mechanism, or a split into a gate PR and a grant PR (rows 46, 47).
- A test of `deny-plan-writer-off-plan-writes.sh`'s verdict on an `Edit` through a hard-linked plan file. That gap and the code behind it predate this change, which edits only that gate's header. M5's `ln` allow pins the half this change makes reachable.
- Counting how often agents need the over-denied git shapes of row 44 (row 56).
- Edits to dated plan files under `.claude/plans/`.
- Closing the reviewer gate's carried `Bash` gaps: `rm`, inline interpreter writes, `ruff check` under `fix = true`, the bare `&`, and the `/tmp` link gap. GH-1208, GH-811 and GH-1295 track them.
- Changing either gate's tier line. Row 7 accepts a steered architect for this change. It does not ask for a reclassification, which `docs/hooks.md` § "Threat-model tiers" treats as its own change with its own rationale.
- Renaming `deny-reviewer-tree-mutation.sh`, its deny label, or its per-check "review-only agent" wording.
- Supersession notes on `plan-architect-consult-mode.md` and `review-orchestrator-gate-release-decoupling.md`. Their `Bash` statements concern an ungated `Bash` or another agent, and both still hold.
- Changing the Cursor adapter's per-type attribution (G2).
