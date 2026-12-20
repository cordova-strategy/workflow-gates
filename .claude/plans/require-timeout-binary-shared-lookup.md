# Require a timeout binary, resolved through one shared lookup

## Context

Goal: make a GNU-style time-limit binary (`timeout` or `gtimeout`) a required dependency of the hooks, found through one shared lookup that every call site uses, so no helper can look up only `timeout` or run uncapped by accident.

Ask: "Sure either name and one shared lookup" — in answer to the agent's offer to require a timeout binary accepted under either name, resolved once, instead of requiring `timeout` only.

Today the requirement is optional. `install.sh` only warns when neither name is on PATH, and `_lib_capped_for` in `claude/.claude/hooks/_lib.sh` runs the command with no time limit. Several call sites probe on their own: `consume-durable-continuity-file-on-read.sh` and four plugin `_lib_jq` copies look up only `timeout` (so a host with only Homebrew's `gtimeout` runs them uncapped), and the divergence hook and script, the plugin-update reconciler and `install.sh` carry their own both-names probes. The previous PR made the gates deny when a repo-root lookup fails, but a missing binary still leaves a stalled gate without a cap. This change replaces the parked follow-ups for a CI check on a gtimeout-only host and for fixing the timeout-only helpers.

Scope answers from the engineer this session:
- Plugin copies: selected label "Hooks plus plugin copies (Recommended)" — the shared lookup reaches the stowed hooks and scripts and the four plugin `_lib_jq` copies.
- Smaller scope: after a larger design (a run-time refusal that makes gates deny, a recovery doc, a redaction special case and a comment sweep, about 1,650 lines) was drafted, the engineer typed "This is way overengineered. Why is there a recovery doc section? This bug fix should just work. It’s not a toggle able feature." and then "Yes I want that smaller plan. That's clearly the correct one." The smaller plan is the agent's four-step proposal: one resolver in `_lib.sh` (each plugin carrying its own copy), every timeout-only or self-probing call site using it, `install.sh` failing instead of warning when neither binary exists, and no change to run-time behavior when a binary is missing.

## Approach

`_lib_resolve_timeout_binary`, one function in `_config.sh`, finds `timeout` or else `gtimeout`, and every shell site that looked for a time-limit binary on its own now asks it. `install.sh` exits before changing anything when it finds neither, and at run time a host with neither binary behaves exactly as today (rows 32-33).

- `_lib_capped_for`, and through it `_lib_jq`, `_lib_capped` and `_lib_gh`, calls the resolver. `_lib.sh` sources `_config.sh` first, so the resolver is in scope for every `_lib.sh` caller, and `install.sh` shares the same definition (M1, M2, row 34).
- The durable-continuity consume hook, which looked up only `timeout`, runs its call through `_lib_capped_for`, whose no-binary fallback is the hook's own bare call (M6, row 35).
- Each plugin `_lib.sh` carries a copy of the resolver, and its `_lib_jq`, which looked up only `timeout`, uses it with an unchanged call shape. A new test pins each copy to `_config.sh`'s (M4, M8).
- The divergence hook, the divergence script and the plugin reconciler keep their own no-binary branch and take only the binary's name from the resolver (M6, row 36).
- `install.sh`'s warning becomes an exit before any change (M5), and the statements the change makes false are corrected (M7).

Paths are relative to the repository root.

**Alternatives weighed and set aside:**
- **The resolver in `_lib.sh` itself, as the proposal words it (row 33).** `install.sh` cannot source `_lib.sh` (row 6), so it would keep a second probe. A `_config.sh` definition reaches every `_lib.sh` caller (row 34), as the Python floor probe already does (row 7).
- **A resolver that prints the name for `$(...)`.** That forks a subshell on every capped call (row 8).
- **Resolve once at source time and cache the result.** A PATH change later in the same process would go unseen, which today's per-call probe sees. The per-call probe costs two `command -v` builtins.
- **Route the divergence hook, the divergence script and the reconciler through `_lib_capped_for`.** With neither binary, `_lib_capped_for` runs the call uncapped, where today these three skip the fetch, exit 1, or log and exit (row 36). That is a run-time change row 32 rules out.
- **Copy `_lib_capped_for` into the three plugins that lack it and define their `_lib_jq` through it, as the stowed library does.** It adds `-k 2` and a stderr note to those plugins' jq calls, and more copied code, for no change to the lookup (row 37).
- **Add `timeout` to `install.sh`'s presence loop.** The loop takes one name per tool, so it would reject a gtimeout-only host. It would also break the presence test's first-line assertion (row 21).
- **Turn the warning at `install.sh:1048` into an exit where it stands.** It would exit after stow and every other change had run, while the other dependency checks exit before any change (row 40).
- **Pin the plugin resolver copies in `test_bash_floor.py`'s parity class.** That class compares the same kind of `_config.sh` copy. Its `_sourced_definition` also asserts the floor constants. The file's scope is the floor (row 39). The new test reuses its plugin glob instead. Adding the resolver to `_SHARED_CLOSURE_FUNCTIONS` would pin skill-management's copy only (row 38).
- **A text tripwire that fails on `command -v timeout` outside the resolver copies.** It would catch a later hand-rolled lookup, which Verification's one-time grep cannot. The engineer chose the four-step fix (row 32), which carries no such test, so a lookup added outside the resolver after this change goes uncaught.

### Assumption ledger

**Root:** Several call sites look for a time-limit binary on their own. `consume-durable-continuity-file-on-read.sh` and the four plugin `_lib_jq` copies look up only `timeout`, so a host with only Homebrew's `gtimeout` runs them uncapped. Every other capped call on that host is capped. `install.sh` only warns when neither name exists. This plan makes one resolver the only lookup and makes `install.sh` refuse a host with neither binary. At run time such a host keeps today's behavior (M1, M4, M5, M6).

**Givens:**
- G1. `git pull` puts hook, script and plugin-library changes live with no install step, and `install.sh` runs only when a user runs it. *Reason: stow links the checkout into the config dir (`CLAUDE.md`: edits under `claude/.claude/**` "go live on `git pull`"). Changing that is an install-architecture decision outside this plan.*
- G2. A plugin cannot source a file across the plugin boundary, so each plugin `_lib.sh` carries its own copy of shared helpers. *Reason: Claude Code's plugin packaging, recorded at `plugins/skill-management/hooks/_lib.sh:31-32`.*
- G3. Hooks resolve binaries on the PATH Claude Code started with, which can differ from the terminal PATH `install.sh` checks. *Reason: Claude Code runs hooks in its own environment, as `docs/hooks.md` § "Gate deadlock recovery" records for bash.*
- G4. Homebrew's coreutils installs `gtimeout`, and the unprefixed `timeout` only in its gnubin directory. *Reason: Homebrew packages it that way (`README.md:123`, `install.sh:1056`).*

**Rows:**
1. `[engineer-verified: "Sure either name and one shared lookup"]` The Ask: require the binary under either name, resolved by one shared lookup. `anchors: root, M1`
2. `[engineer-verified: "Hooks plus plugin copies (Recommended)"]` This is the selected label on the change's scope: the shared lookup reaches the stowed hooks and scripts and the four plugin `_lib.sh` copies. `anchors: M4, M6`
3. `[unverified]` Pending the engineer's confirmation. This is the architect's recommendation for a host with neither binary on PATH: every gate denies, naming the missing binary and its install; informational hooks exit 0 silently, except that `redact-credential-values.sh` exits 1 saying redaction is off; scripts fail by their own contract on the refused call; `install.sh` exits 1 before any change. The engineer's typed answer, "I think your recommended option makes sense. What does the architect think?", asks for this view and does not settle it. `anchors: root, M2, M3, M5, M6` — superseded by row32: every outcome but `install.sh` exiting 1
4. `[unverified]` This is the agent's proposal, not the engineer's words: the option description behind row 2's label, which routes the durable-continuity hook and the divergence scripts through `_lib_capped_for` and gives each plugin copy the same resolver with a parity test. M4 and M6 follow it. `anchors: M4, M6` — superseded by row32: routing the divergence scripts through `_lib_capped_for`; M4 and M6 now follow row 33
5. `[verified: git grep -n -E "command -v (g)?timeout" -- ':!*.md']` These are the runtime lookups. Every other hit is in a test.
   - `_lib.sh:132-135`.
   - `consume-durable-continuity-file-on-read.sh:131`, `timeout` only.
   - The four plugin `_lib_jq` copies, `timeout` only: `plugins/lovable-cloud/hooks/_lib.sh:36`, `plugins/npm-semver/hooks/_lib.sh:38`, `plugins/plugin-semver/hooks/_lib.sh:38` and `plugins/skill-management/hooks/_lib.sh:105`.
   - skill-management's `_lib_capped_for`, at `:146-148`.
   - `check-branch-divergence.sh:71-73`.
   - `branch-divergence-status.sh:89-91`.
   - `reconcile-project-plugins.sh:145`.
   - `install.sh:1048`.

   `anchors: root, M1, M4, M6`
6. `[verified: install.sh:22-30, _config.sh:10-12]` `install.sh` sources `_config.sh` by its repo-relative path before any change, because `_lib.sh` is not stowed yet. `_config.sh` keeps itself free of `_lib.sh` dependencies so that it can. `anchors: M1, M5`
7. `[verified: _config.sh:70-110, check-python-floor.sh:32]` `_config.sh` already holds the Python floor and probe that `install.sh` and a hook both call. `anchors: M1`
8. `[verified: _lib.sh:6-7]` Hooks avoid a subshell fork where they can (`${0%/*}` over `$(dirname "$0")`), so the resolver sets a variable instead of printing into `$(...)`. `anchors: M1`
9. `[verified: git grep over the 35 files with a "# hook-class: gate" line]` All 35 gates, 31 stowed and 4 plugin, call `_lib_parse_tool_input_or_deny`. It runs `_lib_jq` and denies on any nonzero exit (`_lib.sh:533-538`, `plugins/npm-semver/hooks/_lib.sh:84-89`). `anchors: M2, M3` — superseded by row32: its use for the refusal and the gate's deny reason, both retired
10. `[verified: _lib.sh:419-442, plugins/npm-semver/hooks/require-npm-version-bump.sh:93-105, claude/.claude/scripts/transcript_analysis/denials.py:509, claude/.claude/scripts/tests/_cursor_gates_helpers.py:112, claude/.claude/scripts/tests/test_transcript_denials.py:1006 and :1098, claude/.claude/hooks/tests/test_lib.py:371]` A gate's `emit_deny` encodes its reason through `_lib_jq`. When that fails, it exits 2 with a fixed prefix that names jq "(and GNU coreutils timeout)", followed by the underlying reason. Classification and four test files pin that prefix. `anchors: M3` — superseded by row32: the gate's deny reason it constrains, retired
11. `[verified: _lib.sh:57-58, :107-120]` `_lib_capped_for`'s contract makes every caller check the status and fail closed on any status it does not recognise. It lists 125 among GNU `timeout`'s own-failure statuses. `anchors: M2` — superseded by row32: the refusal status it supports
12. `[verified: _lib.sh:151-154, :207-225, :1784-1786, :1798-1800, plugins/skill-management/hooks/require-skill-review.sh:340-350]` Callers partition statuses: `_lib_realpath_m` reads 1 as "does not exist", two merge-tree sites map 124-127, 137 and 143 to an error, `require-skill-review.sh` reports 127 as "validator command not found", and `_lib_status_consistent_with_cap_kill` accepts only 124, 137 and 143. Status 125 falls in each error arm. `anchors: M2` — superseded by row32: the refusal status it supports
13. `[unverified]` Each of the 34 `_lib_status_consistent_with_cap_kill` call sites (`git grep -n _lib_status_consistent_with_cap_kill -- '*.sh'`) treats 125 in its other arm as a failure, not as a clean negative that permits an action. Only `_branch-records-lib.sh:158-240` was read: a refused probe marks archiving unavailable or reports a miss, with a misattributed reason and no destructive step. `anchors: M2` — superseded by row32: the refusal it checks
14. `[unverified]` Derived from row 9 and not exercised: with neither binary, every gate denies its matched tools, Bash among them, so an agent session reaches no script through Bash. Scripts then run only from hooks and from a user's terminal. `anchors: M2, M6` — superseded by row32: the refusal it derives from
15. `[verified: reconcile-project-plugins.sh:108-120, :139-148]` The reconciler writes its audit lines through `_lib_jq`, so under the refusal its `missing_timeout_and_gtimeout` line can never be written. `anchors: M6` — superseded by row32: the refusal clause; with no refusal the reconciler's preflight line still fires
16. `[unverified]` Without its early exit, the reconciler's later capped calls would each be refused, and could record failure state that delays a retry after the fix. The script was not read past `:148`. `anchors: M6` — superseded by row32: the refusal it weighs
17. `[verified: redact-credential-values.sh:5-6, :15-18, :23-25, claude/.claude/settings.json:611]` `redact-credential-values.sh` is the only hook whose matcher names `Grep` or `WebFetch`. It exits 0 unredacted when `_lib_jq` fails, and exits 1 with "credential redaction is OFF for this result" only when `_lib.sh` fails to source. `anchors: M6` — superseded by row32: the redaction change it serves
18. `[unverified]` No gate registers without a matcher, so `Grep` and `WebFetch` still run on a host with neither binary, and their results reach the model. Only matchers that name those tools were searched. `anchors: M6` — superseded by row32: the redaction change it serves
19. `[verified: review-pr-checkout.sh:392, review-pr-diff.sh:315, reconcile-project-plugins.sh:194]` `GIT_TERMINAL_PROMPT=0 _lib_capped_for …` is the existing form for an environment-prefixed capped call. Whether bash exports a prefix assignment to the commands a function runs was not probed. The form rests on those reviewed sites. `anchors: M6` — superseded by row32: the fetch's move to `_lib_capped_for`; the fetch keeps its own binary call (row 36)
20. `[verified: _lib.sh:1385-1394, check-branch-divergence.sh:61, claude/.claude/hooks/tests/test_check_branch_divergence.py:382-389]` The divergence hook resolves the default branch through `_lib_capped` before its fetch. With neither binary it therefore exits 0 silently, and case (j), which asserts the stale-ref advisory, flips. `anchors: M6, M8` — superseded by row32: the silent exit and the flip of case (j); with neither binary the hook still skips its fetch and case (j) passes unchanged
21. `[verified: claude/.claude/hooks/tests/test_install_sh_timeout_warning.py:13-31, claude/.claude/hooks/tests/test_install_sh_claude_code_version_check.py:33-64 and :240-265]` The warning test finds its block by the text `if ! command -v timeout` and the next `\nfi\n`. The presence-check test runs that block alone with stub tools and asserts that the first stdout line is exactly `Missing dependencies: claude`. That file's `_extract_marked_block` extracts any fixture block by its markers. `anchors: M5`
22. `[verified: claude/.claude/hooks/tests/test_require_skill_review.py:1392-1575, claude/.claude/hooks/tests/test_require_npm_version_bump.py:529, claude/.claude/hooks/tests/test_require_plugin_version_bump.py:419]` skill-management's four `_lib_capped_for` parity tests and its jq-fallback parity test compare the plugin copy with the stowed one by behavior. npm-semver and plugin-semver each carry a jq-fallback twin, and lovable-cloud has none. `anchors: M4`
23. `[verified: claude/.claude/hooks/tests/test_scaled_timeout_shim.py:321-327]` The protected-function tuple names `test_lib.test_timeout_absent_fallback_valid_payload_returns_ok` and `test_lib_capped_for.test_lib_capped_for_runs_uncapped_when_neither_timeout_nor_gtimeout_present` by attribute, so renaming either breaks it. `anchors: M8`
24. `[verified: .claude-plugin/marketplace.json:11, :20, :38, :47]` The four plugins' marketplace descriptions state their runtime requirements. `anchors: M7`
25. `[verified: README.md:112, :115, :123, :134]` README § "Requirements" lists the tools `install.sh` checks without `timeout`, and requires a `-k`-capable `timeout` or `gtimeout`. It has macOS users install coreutils with its gnubin directory on PATH for `sha256sum`. Whether that gnubin directory also supplies an unprefixed `timeout`, and how many stow consumers have neither binary, is unverified. `anchors: M5, M7`
26. `[unverified]` The three plugin `_lib_jq` copies without `_lib_capped_for` run `timeout 5 jq`, with no `-k`. Sharing `_lib_capped_for` adds `-k 2`, so a `timeout` that rejects `-k` now blocks those plugins' gates too. `README.md:115` already states that requirement. `anchors: M4` — superseded by row32: sharing `_lib_capped_for` with those three plugins; their `_lib_jq` keeps its call shape (row 37)
27. `[verified: plugins/claude-hook-review/skills/claude-hook-review/SKILL.md:90, _lib.sh:134, install.sh:1048]` The claude-hook-review skill says the helper falls back to bare `jq` and that `install.sh` warns "including the `gtimeout` macOS alias case". The gtimeout half is already stale before this change. `anchors: root`
28. `[verified: claude/.claude/settings.json:260-270 and :301-317, advance-past-commit-stall.sh:15-18, send-back-skipped-self-review.sh:11]` The Stop hook `advance-past-commit-stall.sh` and the SubagentStop hook `send-back-skipped-self-review.sh` allow on a failure, so a refused call cannot hold a stop in a block loop. The posture of the other Stop hook, `nudge-handoff-near-context-cap.sh`, was not read. `anchors: M2` — superseded by row32: the refusal it bounds
29. `[engineer-verified: "Proceed as planned"]` This is the selected label on the question of whether to proceed with this plan, after the question put row 3's no-binary behavior (gates deny, informational hooks exit quietly, `install.sh` fails) to the engineer; the option description naming row 3's three consequences is the agent's. `anchors: root` — superseded by row32: proceeding with row 3's design
30. `[engineer-verified: "Keep the sweep"]` The comment and doc sweep (Dispatch C, M9) stays in this plan's scope. `anchors: root` — superseded by row32: the comment and doc sweep
31. `[engineer-verified: "Keep the redaction change"]` The `redact-credential-values.sh` change (M6) stays in this plan's scope. `anchors: root` — superseded by row32: the redaction change
32. `[engineer-verified: "Yes I want that smaller plan. That's clearly the correct one."]` This is the engineer's answer to the agent's four-step proposal (row 33), typed after the remark the Context quotes. The plan follows that proposal in place of the design rows 3 and 29-31 carried, so it has no run-time refusal, recovery doc, redaction change or comment sweep. `anchors: root`
33. `[unverified]` This is the agent's proposal that row 32 answers, in the agent's wording, not the engineer's. Its parts, in order:
    - one resolver in `_lib.sh` that tries `timeout`, then `gtimeout`;
    - the sites that look up only `timeout`, `consume-durable-continuity-file-on-read.sh` and the plugin `_lib_jq` copies, use it, with each plugin carrying its own copy;
    - the sites that probe both names on their own use it too;
    - `install.sh` fails instead of warning when neither binary exists;
    - at run time nothing changes when a binary is missing.

    `anchors: root, M1, M2, M4, M5, M6`
34. `[verified: claude/.claude/hooks/_lib.sh:25-27, install.sh:22-30]` `_lib.sh` sources `_config.sh` as its first command, so a function defined in `_config.sh` is defined wherever `_lib.sh` is sourced. `install.sh` sources `_config.sh` alone (row 6), so it can call the same function. `anchors: M1, M2, M5`
35. `[verified: claude/.claude/hooks/_lib.sh:129-140, claude/.claude/hooks/consume-durable-continuity-file-on-read.sh:128-135, claude/.claude/tests/helpers.py:3821-3828]` With neither binary, `_lib_capped_for` runs its command bare after a stderr note, which matches the consume hook's own bare fallback. The hook discards stderr at that call. With a binary present, `_lib_capped_for` adds `-k 2`, which the hook's call lacks today. `README.md:115` already requires a `timeout` that accepts `-k` (row 25). The scaled-timeout shim that the hook's cap test uses strips a leading `-k` pair. `anchors: M6`
36. `[verified: claude/.claude/hooks/check-branch-divergence.sh:65-90, claude/.claude/scripts/branch-divergence-status.sh:87-99, claude/.claude/scripts/reconcile-project-plugins.sh:145-148, claude/.claude/hooks/tests/test_hook_alignment.py:983-988]` With neither binary, the divergence hook skips its fetch, the divergence script exits 1, and the reconciler logs `preflight_failed` and exits 0. `_lib_capped_for` would run the call uncapped instead. `test_hook_alignment.py`'s bare-jq exemption for the divergence hook names its `TIMEOUT_CMD` probe. `anchors: M6`
37. `[verified: plugins/lovable-cloud/hooks/_lib.sh:28-41, plugins/npm-semver/hooks/_lib.sh:30-43, plugins/plugin-semver/hooks/_lib.sh:30-43, plugins/skill-management/hooks/_lib.sh:96-110]` Each plugin `_lib_jq` runs `timeout 5 jq` with no `-k` and falls back to bare `jq`. The comment above each says the fallback fires when `timeout(1)` is absent and that `install.sh` warns. `anchors: M4, M7`
38. `[verified: claude/.claude/hooks/tests/test_lib_skill_management_plugin_lib.py:98-133]` `_SHARED_CLOSURE_FUNCTIONS` pins skill-management's `_lib_capped_for` to the stowed copy by `declare -f` output, so the two must change together. `_declared_function_body` is that file's `declare -f` reader. `anchors: M2, M4, M8`
39. `[verified: claude/.claude/hooks/tests/test_bash_floor.py:45-49, :166-169, :207-227, plugins/npm-semver/hooks/_lib.sh:9-10]` `test_bash_floor.py` finds the plugin libraries through `_PLUGIN_LIBS`, a `plugins/*/hooks/_lib.sh` glob that a discovery test pins to the four plugins. Its parity test compares a `_config.sh` function's `declare -f` output with each plugin copy's, and its `_sourced_definition` also asserts the floor constants. Each plugin's floor copy sits under a two-line comment naming `_config.sh` and the test that pins it. `anchors: M4, M8`
40. `[verified: install.sh:1-117, claude/.claude/hooks/tests/test_python_floor.py:27]` Nothing in `install.sh:1-100` changes the machine. The presence check ends at `:44`. The Python floor check (`:78-100`) calls a `_config.sh` function, writes its failure to stderr and exits 1. `test_python_floor.py` imports `_extract_marked_block` from `test_install_sh_claude_code_version_check.py`. `anchors: M5`
41. `[verified: claude/.claude/hooks/tests/test_install_sh_continuity_hardening.py:21-27]` That docstring names `test_install_sh_timeout_warning.py` as its extraction precedent. `anchors: M5`
42. `[verified: git grep -n -i -E "install\.sh (warns|warning)|warns about missing timeout|timeout.*install\.sh|install\.sh.*timeout" -- ':!CHANGELOG.md' ':!docs/design-decisions*' ':!docs/reports' ':!.claude/plans', docs/hooks.md:432, README.md:112]` The change makes these statements false:
    - The `install.sh` warning line at `_lib.sh:34` and in each plugin `_lib.sh`.
    - `docs/commit-stall-block.md:76`, which says `install.sh` only warns.
    - `docs/handoff-nudge.md:201`, which says the same.
    - `docs/hooks.md:432`, which says the consume hook falls back when `timeout(1)` is absent.
    - `README.md:112`, whose list of the tools `install.sh` checks omits `timeout`.
    - `plugins/claude-hook-review/skills/claude-hook-review/SKILL.md:90` (row 27).

    `anchors: M7`
43. `[verified: git grep over .claude-plugin/marketplace.json and the four plugin.json files for name, version, timeout, coreutils and jq; git ls-files over the four plugins]` `marketplace.json` names no `timeout`, `jq` or coreutils requirement and carries no plugin version. Each plugin's version lives only in its `plugin.json`, and none of the four has its own changelog. `anchors: M7`
44. `[verified: staff-sdet round 2, agent-reviews/staff-sdet-1797727790-require-timeout-bina.md; grep of the test trees for "verifies they exist" and "**Tools:**"; claude/.claude/hooks/tests/test_bash_floor.py:71-78, test_git_floor.py:324, test_python_floor.py:531]` No test pins `README.md`'s Tools bullet to `install.sh`'s presence loop. `readme_requirements_bullet` reads Requirements bullets by opener, and its only callers read the `git` version and Python bullets. `anchors: M7`
45. `[engineer-verified: "Keep the three doc fixes"]` The one-sentence fixes to `docs/hooks.md`, `docs/commit-stall-block.md` and `docs/handoff-nudge.md` stay in this plan's scope. `anchors: M7`
46. `[verified: claude/.claude/settings.json:604-607, docs/hooks.md:584]` The consume hook's PostToolUse entry sets no `timeout`. `docs/hooks.md:584` records the harness default hook timeout as 600 s, from the hooks reference. That exceeds the 7 s the hook's capped call can take at its default 5 s cap plus the `-k 2` grace, when the signal lands. In the residual the hook's header accepts at `:49-64`, where the signal does not reach a grandchild stuck on a hung mount, the bound stays the 600 s default, as today. `anchors: M6`
47. `[verified: claude/.claude/hooks/check-branch-divergence.sh:43, :114, claude/.claude/hooks/tests/test_hook_alignment.py:983-988, :1084-1091]` The bare-`jq` exemption's reason string says the divergence hook does not source `_lib.sh` and carries its own `TIMEOUT_CMD` probe. The hook sources `_lib.sh` at `:43`, and its one bare `jq` is the advisory emit at `:114`. The test asserts only that a bare-`jq` hit remains, not the reason's text. `anchors: M8`
48. `[verified: claude/.claude/hooks/tests/test_git_floor.py:59, :264-317, claude/.claude/hooks/tests/test_python_floor.py:25, :477-491, ls of /usr/bin and /bin on a macOS host]` `run_install_sh_in_tmp_repo` runs a tmp copy of the whole `install.sh` on PATH `<stubs>:/usr/bin:/bin`, and none of its stubs is a `timeout`. The git and Python floor tests call it and assert their floor's version on stderr. The macOS host checked has neither `timeout` nor `gtimeout` in `/usr/bin` or `/bin`, so a check ahead of the floor blocks ends those runs first there. `anchors: M5`
49. `[verified: claude/.claude/hooks/tests/conftest.py:126-135, claude/.claude/hooks/tests/test_lib_markers.py:37, claude/.claude/tests/helpers.py:3444-3466, claude/.claude/hooks/tests/test_lib_capped_for.py:239-246, git grep of helpers.py and conftest.py for stub-writing functions]` `_build_path_without_cap_binaries` mirrors the real PATH without `timeout` or `gtimeout` and asserts both are absent. `test_lib_markers.py` imports it from `.conftest`. `write_prewarmed_stub` writes any stub script. No shared helper writes an argv-recording timeout stub, and `test_lib_capped_for.py` writes one inline. `anchors: M5, M8`
50. `[verified: claude/.claude/hooks/_lib.sh:29-41]` `_lib_jq` has no probe or fallback of its own. It is `_lib_capped_for 5 jq "$@"`, and the probe sentence in its comment describes `_lib_capped_for`'s. `anchors: M2`
51. `[engineer-verified: "Proceed anyway"]` This plan goes ahead at its `Projected diff:` without a split. `anchors: root`
52. `[verified: code-file-size-exceptions.toml:1-3, :37-46, :134-135, :493-496, :603-604, claude/.claude/tests/code_file_size.py:337-353, wc -l of the edited files]` `code-file-size-exceptions.toml` pins `_config.sh` at 1393 lines, `_lib.sh` at 6490, `install.sh` at 1080, `helpers.py` at 4668 and `test_hook_alignment.py` at 3810, each its exact count today. `test_code_file_size.py` fails on a count above or below a row's ceiling, and on an unlisted file over 1,000 lines. `plugins/skill-management/hooks/_lib.sh` has 959 lines and the hooks tree's `conftest.py` 719. `helpers.py`'s row says a helper used by one test tree goes in that tree's local module. `anchors: M8`
53. `[engineer-verified: "Fix memory-audit-nudge.md only (Recommended)"]` `docs/memory-audit-nudge.md` stays in this plan's scope for its one stale `install.sh` sentence, and the `SKILL.md:90` sentence stays a follow-up. `anchors: root`

**Mechanisms:** M3 (the gate's deny reason) and M9 (the comment sweep) are retired by row 32. The others keep their numbers.
- **M1 — the shared lookup.** `_lib_resolve_timeout_binary` sits in `_config.sh` after the Python floor helpers, outside the bash-3.2 region. `anchors: row1, row5, row6, row7, row8, row33, row34`
  - It sets `_LIB_TIMEOUT_BINARY=timeout` when `command -v timeout` succeeds, else `gtimeout` when that succeeds, and returns 0. Otherwise it sets `_LIB_TIMEOUT_BINARY` empty and returns 1.
  - It prints nothing and resolves on every call.
  - Its comment names `gtimeout` as Homebrew coreutils' prefixed name and says the function sits in `_config.sh` so `install.sh` can call it.
- **M2 — `_lib_capped_for`.** `anchors: row1, row33, row34, row38, row50`
  - Its two probes (`_lib.sh:132-135`) become one `if _lib_resolve_timeout_binary; then "$_LIB_TIMEOUT_BINARY" -k 2 "$seconds" "$@"`. The `else` arm, with its stderr note and its bare run, is unchanged.
  - `_lib_jq` (`:39-41`) has no probe or fallback arm of its own, so it changes only through `_lib_capped_for` (row 50).
  - The `install.sh` sentence in the `_lib_jq` comment (`:34-35`) says `install.sh` exits when neither binary is on PATH.
  - A `_config.sh` older than `_lib.sh`, as partway through a `git pull`, leaves the resolver undefined, and its status 127 takes the uncapped arm. The three M6 sites with their own branch read the same status as neither binary: the divergence hook skips its fetch, the divergence script exits 1, and the reconciler logs `missing_timeout_and_gtimeout` and exits 0 before any failure stamp. Each is one run's misreport. The plan accepts that window rather than add a status check to every resolver call.
- **M4 — the plugin copies.** `anchors: row2, row5, row22, row33, row37, row38, row39`
  - Each of the four plugin `_lib.sh` files gains a copy of `_lib_resolve_timeout_binary` directly after its floor block, under a two-line comment in the floor copy's form that names `_config.sh` and `test_timeout_binary_lookup.py`.
  - Each `_lib_jq` keeps its call shape and its fallback, and takes the probe and the binary from the resolver: `if _lib_resolve_timeout_binary; then "$_LIB_TIMEOUT_BINARY" 5 jq "$@"; else jq "$@"; fi`.
  - skill-management's `_lib_capped_for` changes exactly as M2 changes the stowed one (row 38).
  - Each header's helper list adds the resolver. The comment above each `_lib_jq` says the fallback fires when neither binary is on PATH and drops its `install.sh` line (row 37).
  - Each plugin's version gets a patch bump per `plugin-semver:plugin-semver`.
- **M5 — `install.sh`.** `anchors: row6, row21, row25, row33, row34, row40, row41, row48, row49`
  - A new block goes directly after the presence-check end marker (`:44`), so it runs after the `_config.sh` source at `:22-30`. It sits between `# INSTALL_TEST_FIXTURE: timeout-binary-check — start` and `— end` markers, under the two-line extraction note its siblings carry.
  - The block runs `if ! _lib_resolve_timeout_binary; then`, prints its message to stderr and exits 1. The check is presence-only, as the warning it replaces was. It runs no `-k` probe, because `README.md:115` already states that requirement and the Ask names only the two binaries.
  - The message says:
    - that it needs `timeout` or `gtimeout` from GNU coreutils;
    - that nothing was changed;
    - `brew install coreutils` for macOS, which installs `gtimeout`;
    - `apt install coreutils` for Debian and Ubuntu;
    - that the binary must be on the PATH Claude Code starts with, so Claude Code needs a restart after the install, as the Python floor message at `:95` says (G3).
  - The message does not say `brew install coreutils` puts an unprefixed `timeout` on PATH (G4).
  - The warning block at `:1048-1057` goes.
  - `run_install_sh_in_tmp_repo` (`test_git_floor.py:264-298`) gains a `timeout_binary_on_path` keyword, default true. When true, it writes a `timeout` stub that exits 0 into its stub directory, so the git and Python floor tests reach their own blocks on a host with no `timeout` in `/usr/bin` or `/bin` (row 48). When false, it writes no stub and replaces `/usr/bin:/bin` with `_build_path_without_cap_binaries`'s mirror (row 49).
  - The block stays beside the presence check rather than below the floor blocks. It is a presence check, and the helper must change for the whole-script case below either way.
  - `git mv` renames `test_install_sh_timeout_warning.py` to `test_install_sh_timeout_binary_check.py`. The renamed file extracts the block with `_extract_marked_block` imported from `test_install_sh_claude_code_version_check.py`, and runs it under `set -e` after sourcing `_config.sh`, followed by a sentinel line. Its PATH comes from `_build_path_without_cap_binaries`, which replaces `_bin_dir_excluding`.
  - With only an executable stub named `gtimeout`, or only one named `timeout`, the extracted block exits 0 with empty stderr and prints the sentinel.
  - The renamed file's whole-script case calls `run_install_sh_in_tmp_repo` with `timeout_binary_on_path=False` and floor-passing `python3` and `git` stubs. It asserts exit 1, separate stderr matches for `\btimeout\b` and for `gtimeout`, and an empty HOME.
  - `test_install_sh_continuity_hardening.py:25` names the renamed file.
- **M6 — the stowed call sites.** `anchors: row2, row5, row33, row35, row36, row46`
  - `consume-durable-continuity-file-on-read.sh:131-135` becomes `DEST=$(_lib_capped_for "$TIMEOUT_SECONDS" "$RESUME_SCRIPT" --consume-only "$FILE_PATH" 2>/dev/null) || DEST=""`.
  - That hook's header sentence at `:44-49` says the call runs under `_lib_capped_for`, which sends TERM at `RESUME_CONTEXT_HOOK_TIMEOUT_SECONDS` (default 5) and KILL 2 s later. It says that with neither binary on PATH the call runs bare with no diagnostic. It states that signal schedule only, not a 7 s return bound (row 46). Its clause on the env override stays.
  - `check-branch-divergence.sh:70-75` sets `TIMEOUT_CMD` from the resolver, so with neither binary it stays empty and the fetch is skipped, as today.
  - In `branch-divergence-status.sh:88-99`, the guard becomes `if ! _lib_resolve_timeout_binary; then` with its message unchanged, followed by `TIMEOUT_CMD="$_LIB_TIMEOUT_BINARY"`. Its comments at `:87` and `:95` stay.
  - `reconcile-project-plugins.sh:145` tests `! _lib_resolve_timeout_binary`.
- **M7 — the statements.** `anchors: row24, row25, row27, row37, row42, row43, row44`
  - In README § "Requirements", the Tools bullet (`:112`) adds `timeout` or `gtimeout` from GNU coreutils.
  - Within their existing sentences, `docs/commit-stall-block.md:76` and `docs/handoff-nudge.md:201` say `install.sh` exits without either binary, and `docs/hooks.md:432` says the consume hook falls back when neither is on PATH.
  - A CHANGELOG `[Unreleased]` `### Changed` entry says:
    - `install.sh` now stops before changing anything when neither binary is on PATH, so a re-run on such a host is refused until one is installed.
    - The consume hook now accepts `gtimeout`, live on `git pull`.
    - The four plugins' `_lib_jq` accept `gtimeout` only once each plugin updates to its bumped version.
    - A host with neither binary runs as before.
  - The entry does not claim hooks are always capped after install (G3).
  - `.claude-plugin/marketplace.json` stays as it is, because no plugin's runtime requirement changes (row 43).
- **M8 — the tests.** `anchors: row22, row23, row36, row38, row39, row47, row49, row52`
  - `claude/.claude/hooks/tests/conftest.py` gains `_write_recording_timeout_stub` beside `_build_path_without_cap_binaries`, built on `write_prewarmed_stub`. Both of its callers are in the hooks test tree, so it stays out of `helpers.py` (row 52).
  - The stub writes each call's argv to its own NUL-terminated file, in the indexed form `write_stub_shfmt` uses (`helpers.py:3595-3598`), and the helper returns a reader that gives one argv list per call. The stub drops an optional leading `-k <grace>` pair, exits nonzero with a stderr message when the next word is not a number, drops that duration and execs the rest.
  - New `claude/.claude/hooks/tests/test_timeout_binary_lookup.py` is parametrized over `_PLUGIN_LIBS`. Its imports are relative: `_PLUGIN_LIBS` from `.test_bash_floor`, `_declared_function_body` from `.test_lib_skill_management_plugin_lib`, and `_build_path_without_cap_binaries` from `.conftest`.
  - Its first case asserts that each plugin copy's `declare -f` output for the resolver equals `_config.sh`'s.
  - Its second case runs `_lib_jq -n 1` with the recording stub as `gtimeout` ahead of `_build_path_without_cap_binaries`'s mirror. It asserts that `shutil.which("timeout", path=...)` is None for that PATH, that the stub logged one call, `5 jq -n 1`, and that the output is `1`.
  - Its third case runs `_lib_jq -n 1` on the mirror alone and asserts output `1`, exit 0 and empty stderr.
  - `test_consume_durable_continuity_file_on_read.py` gains a case that runs the hook on a continuity-file read, with the recording stub as `gtimeout` ahead of the mirror. It asserts that one logged call is `-k 2 5` followed by the resume script, `--consume-only` and the file's path. It does not assert that call is the only one, because the hook's `_lib_jq` emit (`:139`) and the resume script's own capped calls also reach the stub. The docstring at `:396-404` drops its clause about the hook's `if`/`else` branches, which the change removes.
  - In `test_hook_alignment.py`, `_BARE_JQ_EXEMPT_HOOKS`'s reason for `check-branch-divergence.sh` says the hook sources `_lib.sh`, emits its advisory with one bare `jq -n`, and caps only its fetch, with the resolver's binary (row 47).
  - In `code-file-size-exceptions.toml`, each row among `_config.sh`, `_lib.sh`, `install.sh` and `test_hook_alignment.py` whose file's line count changes takes the new `wc -l` as its `ceiling`, the value `test_code_file_size.py` prints (row 52). `plugins/skill-management/hooks/_lib.sh` must stay at or under 1,000 lines, which M4's additions to its 959 are not expected to pass.
  - Every other existing test keeps its assertions and passes, because no-binary behavior does not change and the parity tests in rows 22 and 38 compare copies that change together. `test_code_file_size.py` passes only with the ceilings above.

## Critical files

One `code-writer` dispatch. Every file depends on the resolver's name and its `_LIB_TIMEOUT_BINARY` contract, so a split would restate that contract in each prompt. The dispatch ends with the commands under Verification.

- `claude/.claude/hooks/_config.sh` — the resolver (M1).
- `claude/.claude/hooks/_lib.sh` — `_lib_capped_for` and the `install.sh` sentence (M2).
- `install.sh` — the new fixture block and the warning's removal (M5).
- `claude/.claude/hooks/consume-durable-continuity-file-on-read.sh`, `claude/.claude/hooks/check-branch-divergence.sh`, `claude/.claude/scripts/branch-divergence-status.sh`, `claude/.claude/scripts/reconcile-project-plugins.sh` — M6.
- `plugins/lovable-cloud/hooks/_lib.sh`, `plugins/npm-semver/hooks/_lib.sh`, `plugins/plugin-semver/hooks/_lib.sh`, `plugins/skill-management/hooks/_lib.sh` — M4.
- `plugins/lovable-cloud/.claude-plugin/plugin.json`, `plugins/npm-semver/.claude-plugin/plugin.json`, `plugins/plugin-semver/.claude-plugin/plugin.json`, `plugins/skill-management/.claude-plugin/plugin.json` — the version bumps (M4).
- `README.md`, `CHANGELOG.md`, `docs/hooks.md`, `docs/commit-stall-block.md`, `docs/handoff-nudge.md`, `docs/memory-audit-nudge.md` — M7.
- `claude/.claude/hooks/tests/conftest.py`, `claude/.claude/hooks/tests/test_timeout_binary_lookup.py` (new), `claude/.claude/hooks/tests/test_consume_durable_continuity_file_on_read.py`, `claude/.claude/hooks/tests/test_hook_alignment.py` — M8.
- `code-file-size-exceptions.toml` — the ceilings (M8, row 52).
- `claude/.claude/hooks/tests/test_install_sh_timeout_warning.py`, renamed to `claude/.claude/hooks/tests/test_install_sh_timeout_binary_check.py`, `claude/.claude/hooks/tests/test_git_floor.py` and `claude/.claude/hooks/tests/test_install_sh_continuity_hardening.py` — M5.

**Reuse opportunities:**
- `_python3_floor_status` and the python-floor-check block (`install.sh:78-100`) are the existing shape for a `_config.sh` probe that `install.sh` calls.
- `_extract_marked_block` (`claude/.claude/hooks/tests/test_install_sh_claude_code_version_check.py:48`), imported the way `test_python_floor.py:27` imports it.
- `_PLUGIN_LIBS` (`claude/.claude/hooks/tests/test_bash_floor.py:45`) and `_declared_function_body` (`claude/.claude/hooks/tests/test_lib_skill_management_plugin_lib.py:111`).
- `_build_path_without_cap_binaries` (`claude/.claude/hooks/tests/conftest.py:126`) for every PATH without a cap binary, and `write_prewarmed_stub` (`claude/.claude/tests/helpers.py:3444`) for every stub.
- `run_install_sh_in_tmp_repo` (`claude/.claude/hooks/tests/test_git_floor.py:264`) for the whole-script case, imported the way `test_python_floor.py:25` imports it.

Projected diff: about 445 lines. The four plugin library copies account for about 100 of them, the test files for about 240 and the ceilings for about 8.

## Verification

1. Red runs come first, before the production edits each covers:
   - `test_timeout_binary_lookup.py`'s first two cases fail for all four plugins, because the resolver is undefined and `_lib_jq` never reaches the `gtimeout` stub.
   - The consume hook's `gtimeout` case fails, because the hook looks up only `timeout` and runs its call bare.
   - The renamed install test fails. Its extracted cases find no marked block, and its whole-script case runs past the presence check into the changes.
   - The plugin neither-binary case passes before and after, since that behavior does not change.
2. `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py` (`CLAUDE.md` § "Commands") passes. If it does not select every test file listed here, report that as a select-tests rule-table bug, per `CLAUDE.md`:
   - every test file under Critical files;
   - `test_lib_capped_for.py`, `test_lib_skill_management_plugin_lib.py`, `test_bash_floor.py` and `test_python_floor.py`;
   - `test_check_branch_divergence.py`, `test_branch_divergence_status.py` and `test_reconcile_project_plugins.py`;
   - `test_require_skill_review.py`, `test_require_npm_version_bump.py` and `test_require_plugin_version_bump.py`;
   - `test_install_sh_claude_code_version_check.py` and `test_code_file_size.py`.
3. Lint with `scripts/list-shell-files.sh | xargs -0 scripts/venv-run.sh shellcheck` and `scripts/venv-run.sh ruff check claude/.claude/ claude-skills/ plugins/ evals/` (`CLAUDE.md` § "Commands").
4. `git grep -n -E "command -v (g)?timeout" -- ':!*.md' ':!*/tests/*'` matches only the five resolver definitions, in `_config.sh` and the four plugin `_lib.sh` files.
5. `/code-review` dispatches `plugin-semver:plugin-semver` for the four plugins, and `require-plugin-version-bump.sh` blocks the commit until each version rises.

## Out of scope

- **A host with neither binary at run time** (rows 32-33). Hooks, scripts and plugin libraries behave as they do today: capped calls run uncapped, the divergence hook skips its fetch, and the divergence script and the reconciler stop as they do now. The comments and docs that describe that fallback stay true and stay as they are.
- **`plugins/claude-hook-review/skills/claude-hook-review/SKILL.md:90`** (rows 27, 42). Its `install.sh` sentence was already stale about `gtimeout`, and fixing it brings a fifth plugin's version bump and a `/skill-review` pass. Raise it as a follow-up.
- **Test docstrings in files this change does not otherwise edit** that describe the old `command -v timeout` probe: `test_require_skill_review.py:1393-1401`, `test_require_npm_version_bump.py:529-537` and its twin at `test_require_plugin_version_bump.py:418`. Their assertions still hold.
- **`gtimeout`-only cases for the divergence hook and script.** Both accept `gtimeout` today (row 5), so such a case cannot fail first. The resolver's `gtimeout` arm is exercised through `_lib_jq` (M8) and `test_lib_capped_for.py:221-263`.
- **The Cursor adapter's own GNU-coreutils probe** under `claude/.claude/scripts/cursor-adapter/`. It is a stricter, separate requirement in Python, which cannot call a bash function.
- **Preserved records:** past CHANGELOG entries, `docs/design-decisions/**` and `docs/reports/**`.
