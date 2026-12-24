# Drop the origin-name scope test and arm the hooks by committed markers

## Context

Goal: remove the origin-URL test `_lib_origin_names_claude_config` and arm the redaction hook and the stow reminder from committed in-tree markers, so no hook has to decide which repository it is in.

Ask: PR #1545 review by the reviewer: "One huge simplification to the hook logic - don't carve out an exception for detecting whether or not this is the workflow-gates/claude-config repo. Instead, just commit the opt-in for the private project redaction hook. Full stop. Easy. Followup PR for that please." Engineer, this session: "Let's go with the architect's recommendations. I'm in agreement." Engineer's earlier selection for the stow reminder: label "Scope by a tracked file (Recommended)".

Why now: #1545 merged with the origin test in both hooks, and the reviewer asked for this follow-up.

Decisions carried in (the architect consult's recommendations, which the engineer accepted in the words quoted above). The specifics below are the architect's and the session's wording, not the engineer's.
- Redaction hook: commit the existing `.claude/private-projects-optin` at this repo's toplevel and delete the origin branch and its fail-closed deny for a helper status other than 0 or 1.
- One scan mode: the staged-diff pathspec keeps excluding `claude/.claude/hooks/tests/**` for every armed repo, because that path is the hook's own fixture directory and matches nothing elsewhere.
- One deny text for every armed repo, built from the opted-in note. The agent's only actions are to reword the content or to stop and ask the human, and only the human extends `OSS_ALLOWLIST` (row 33).
- Stow reminder: scope by the committed marker `.claude/claude-config-identity`, not by `stow-packages.sh`. The identity marker as the specific file is the architect's recommendation.
- After both hooks stop calling it, delete `_lib_origin_names_claude_config` and its tests.
- UUID and hex false positives (the detector `_LIB_LONG_HEX_IDENTIFIER_REGEX`) are out of scope: no change cuts them without relaxing a gate tagged `cooperative, irreversible`, so any relief is a separate rule decision for the engineer.

Coordination: another session owns PR #1560 on branch `GH-1542/hook-scope-layout-check`, whose plan adds the same identity marker and keeps the origin test. Both plans edit the same hook lines, tests and docs. The engineer agreed this branch carries the arming change, and #1560 is superseded or cut down.

Costs the PR body must state, with the detail in Approach rows 6-7 and Verification 9:
- Branches and worktrees cut before the marker commit stay ungated until rebased.
- The opt-in marker needs `git add -f`, because this machine's `.git/info/exclude` lists it, and the engineer removes that exclude line.

## Approach

Each hook arms only from a marker file committed at its repo's toplevel, the redaction hook from `.claude/private-projects-optin` and the stow reminder from `.claude/claude-config-identity`, and neither keeps an origin-URL test. Context's "Decisions carried in" gives the one scan mode and the one deny text, and Design below gives each change.

This branch adds the identity marker. The stow reminder and `/memory-store-audit` Step 4 read it, and the marker's own comment is the one list of its readers. Step 4 checks only the identity marker and does not confirm the opt-in marker, so passing Step 4 no longer implies that the redaction scan is armed (row 51).

The engineer accepted the cost that the checked-out tree alone now arms or disarms both hooks in claude-config: row 28 accepts it for the redaction hook and row 58 for the stow reminder. The plan mitigates it in three ways:
- a pull order stated as a step for every stow user;
- a listing in the docs that finds a worktree whose tree lacks the marker (row 60);
- docs that make removing a marker the human's decision.

**Design.**

- Redaction hook scope block (`deny-private-project-refs.sh:480-498`): only the existing marker test remains, `[[ -f "$REPO_ROOT/.claude/private-projects-optin" ]] || exit 0`, read at `git rev-parse --show-toplevel` as today (rows 3-5). The deny on a helper status other than 0 or 1 goes with the helper call it guarded (row 16).
- One scan mode: the staged-diff read at :628 uses the literal pathspec `':(top,exclude)claude/.claude/hooks/tests/**'` in every armed repo. `STAGED_DIFF_PATHSPEC` and its `':(top)'` branch go (rows 8-10).
- Message scan (rows 42-45): today the guard at :634 adds the command and the `-F` message sources to the scan only when the excluded diff is non-empty, so the exclusion alone can hide a message. The guard becomes `[ -n "$STAGED_DIFF" ] || ! git -c diff.relative=false diff --cached --quiet --no-ext-diff --no-textconv`. The added-line scan still reads the excluded `$STAGED_DIFF`.
- One deny text (rows 11, 13, 33-34):
  - `OPTIN_DENY_NOTE` is assigned once, after the scope test, and appended to the three content denies as today. Two phrases change. "(its own tracker IDs," becomes "(tracker IDs including its own,". "or add this repo's own tracker prefix to OSS_ALLOWLIST in deny-private-project-refs.sh, which ships in the public claude-config repo." becomes "or add any tracker prefix to OSS_ALLOWLIST in deny-private-project-refs.sh, which ships in the public claude-config repo. Only the human extends OSS_ALLOWLIST."
  - `TRACKER_REMEDY_LEAD` goes. The tracker deny at :875 carries today's opted-in lead, "Rewrite", inline. The note's "Reword the content; if it cannot be reworded, stop and ask the human." already follows it.
- Marker removal (rows 28, 30): the scope block's comment and the header's Known gaps state that a tree without the marker is unscanned, claude-config's included. The docs state that removing the marker is the human's decision, never an agent's remedy, which matches the note's "Do not delete or edit the marker".
- Pull order (rows 29, 60): the `CHANGELOG.md` `**Migration:**` entry and the PR body state it as a step for every stow user. A read-only listing in `docs/private-project-redaction.md` prints each registered worktree whose tree lacks the opt-in marker, and both point at it.
- Stow reminder (`require-stow-reminder.sh:135-138`): exit 0 unless `[[ -f "$REPO_ROOT/.claude/claude-config-identity" ]]`, inline in the hook (rows 17-19). The identity marker's comment lists its readers. It states that any repo can add the file, so a reader must treat its presence as a hint, not proof of identity. The hook header points at that comment (rows 36, 52).
- `/memory-store-audit` Step 4 (rows 36, 49-51, 55-56, 62, 64):
  - The origin check becomes the fixed command `git cat-file -e HEAD:.claude/claude-config-identity && echo identity-ok`, which pastes no earlier output. `git rev-parse --show-toplevel` stays as the cwd check.
  - A marker missing from the checked-out commit downgrades the item to *keep* through the existing "If any check fails" clause in the same numbered sub-step.
  - The step's opening sentence says the engineer confirms the filing target in sub-step 3.
  - The skill's "What holds these gates" paragraph states that the redaction scan runs only where `.claude/private-projects-optin` is at the toplevel, and that Step 4 does not confirm it.
  - The skill test takes the marker path from `IDENTITY_MARKER_RELATIVE_PATH`. A second test pins the downgrade clause inside the identity check's own numbered sub-step, and a third pins the "What holds these gates" consequence sentence.
  - `select-tests.py` drops the `_lib.sh` rule that existed only for the skill test's old read of `_lib.sh`.
  - `docs/memory-audit-nudge.md` gains one sentence saying the redaction gate its filing reasons rely on runs only where the opt-in marker is at the toplevel.
- Delete `_lib_origin_names_claude_config` (`_lib.sh:829-856`) and its unit tests. Also delete the two status-127 hook tests, and `copy_hooks_tree` and `remove_lib_function` in `_lib_sh_helpers.py`, whose only callers are those two tests (rows 14-15).
- Each hook's test file gets one self-check that the repository's own marker is a file, and one test that the other hook's marker alone does not arm its hook. `select-tests.py` maps both marker paths to `HOOKS_TESTS_DIR` (rows 20-22, 61).

**Alternatives set aside.**

- Keep the origin arm next to the committed marker. The reviewer asked for no claude-config carve-out (given 1).
- Two scan modes keyed on the identity marker. That is a claude-config carve-out by another test, which given 1 rules out.
- Let the opt-in marker's content list excluded paths, so only claude-config's marker exempts its fixture directory. That would avoid row 9's regression. It adds a parser to a gate tagged `irreversible`. It also gives every opted-in repo a self-disarm lever in a file the repo controls: a marker listing `**` excludes everything.
- Leave a commit that stages only test-directory files with its message unscanned. The engineer chose to keep scanning it (row 42).
- Test the unexcluded index for changes by reading the whole diff, as `require-code-review.sh:130` does, or by listing `--name-only`. Both print output the guard discards, and `--quiet` prints nothing (row 44).
- Arm the redaction gate when the marker is in the working tree or in the default branch's committed ref, read with `git cat-file -e` as the stow reminder reads `main:` paths. That would survive a deletion of the marker and a pre-marker branch. Row 28 accepts the tree-content risk instead.
- Arm both hooks when the session's `git rev-parse --git-common-dir` equals that of the checkout the hook file itself resolves into. That reads no tree content, so pre-marker, sparse and marker-deleting trees would stay armed. It is a claude-config detection, which given 1 rules out, and the engineer chose working-tree-only arming (row 47).
- Run Step 4's identity check as `test -f '<toplevel>/.claude/claude-config-identity' && echo identity-ok`, with the printed toplevel pasted inside the single quotes. It would read the working tree, as both hooks do. It would paste an earlier command's output into a shell command, and only a prose rule would stop a toplevel holding a `'` from breaking out of the quotes. The engineer chose the fixed command (row 64).
- Arm the stow reminder with the opt-in marker. It would then remind in every opted-in repo whose PR changes an `install.sh`.
- Arm the stow reminder with `stow-packages.sh`. That file has another purpose, and standing it in for identity is the shape #1560's review rejected (row 18).
- Keep the stowed-path `OSS_ALLOWLIST` advice. From any armed repo, it sends the agent to edit the shared checkout's hook through `~/.claude/hooks/` (row 11).
- Route an open-source prefix to a claude-config pull request from the tracker deny. An agent in a private armed repo could judge a private prefix to be open-source and publish it, and the engineer chose reword or stop-and-ask instead (row 33).
- Put the stow reminder's marker test in `_lib.sh`. Only one hook reads it (row 19).
- Skip the self-checks and map the markers to no tests, like `PLANS_DIR`. A deleted marker would then disarm both hooks with no signal (row 21).
- Have Step 4 require both markers, so that passing it implies an armed redaction scan. The engineer chose the identity marker alone (row 50), and row 51 states the consequence instead.
- Have Step 4 read the opt-in marker alone, the file that arms the scan. Every opted-in private repo commits that file and is not a filing target, and the engineer chose the identity marker alone (row 50).

**Assumption ledger.**

Root: both hooks decide whether to run from the origin URL (`_lib_origin_names_claude_config`). The PR #1545 reviewer asked that claude-config instead commit the redaction hook's opt-in marker, with no claude-config detection.

Givens:

- The reviewer's directive (Ask line) sets how the redaction hook is armed in claude-config. The reviewer owns that review decision. Context relays it, and this session did not read the PR comment.
- `docs/hooks.md` § "Threat-model tiers" binds this change through its `irreversible` relaxation rule and its regression-only rule. That section owns those rules, and changing them is outside this plan. `[verified: docs/hooks.md:15, :26-31; deny-private-project-refs.sh:3 "cooperative, irreversible"; require-stow-reminder.sh:3 "cooperative"]`
- git checks out only the files in the commit a branch points at, so a branch cut before the marker commit has no marker until it is rebased. git imposes this. `[verified: test_deny_private_project_refs.py:963-992 pins it for the opt-in marker]`

Rows:

1. `[engineer-verified: "Let's go with the architect's recommendations. I'm in agreement."]` The decisions under "Decisions carried in" in Context are accepted: commit the opt-in marker, one scan mode, one deny text, the identity marker for the stow reminder, delete the helper, and leave UUID and hex out of scope. The tag covers those recommendations as Context states them. `anchors: root`
2. `[engineer-verified: "Scope by a tracked file (Recommended)"]` The stow reminder is scoped by a tracked file. The option's description named `stow-packages.sh`, which was the session's proposal. Row 1 covers the identity marker as the file. `anchors: root`
3. `[verified: deny-private-project-refs.sh:475-498]` Today the origin helper's status selects the arm. `anchors: root`
   - Status 0 selects the claude-config arm: the exclusion pathspec, the stowed-path `OSS_ALLOWLIST` lead and no note.
   - Status 1 exits 0 unless the marker is present. With the marker, it sets the whole-tree pathspec, the note and the `Rewrite` lead.
   - Any other status denies.
4. Mechanism: the scope block keeps only its marker branch, now unconditional. It removes an arm and adds no mechanism. `anchors: row3`
5. `[verified: deny-private-project-refs.sh:475, :494; require-stow-reminder.sh:119, :130; test_deny_private_project_refs.py:864-874, :936-961; test_require_stow_reminder.py test_new_toplevel_entry_denied_when_hook_runs_from_a_repo_subdirectory and test_install_sh_change_denied_when_hook_runs_from_a_repo_subdirectory; Grep of test_require_stow_reminder.py for "worktree" found no test]` No stow test runs in a linked worktree, so this plan adds that pin. Both hooks resolve REPO_ROOT with `git rev-parse --show-toplevel`, which is the worktree's own root in a linked worktree. The stow reminder runs it from the tool input's cwd. Existing tests already pin the other lookups. `anchors: row4`
   - The deny hook's tests pin the subdirectory lookup and the linked-worktree lookup.
   - Two stow deny tests run from a subdirectory, so they also pin the marker lookup once `stow_repo` commits the marker.
6. `[verified: .gitignore:9-13; main checkout .git/info/exclude:19]` `.gitignore` ignores neither marker path. This machine's `.git/info/exclude` lists `.claude/private-projects-optin`. Staging that marker therefore needs `git add -f`. `[unverified]` gitignore(5), not read this session, says an ignore rule never affects a tracked file, so the exclude line stops mattering once the marker is committed. `anchors: row4`
7. `[verified: deny-private-project-refs.sh:487-498; test_deny_private_project_refs.py:655-720]` Regression: a claude-config checkout whose tree lacks the marker was scanned through the origin arm, which never reads the tree, and is now silent. `docs/hooks.md:26` counts this as a regression. Row 28 accepts it. `anchors: row4`
   - A branch or worktree cut before the marker commit, and a bisect step at an older commit.
   - A sparse checkout without `.claude/`.
   - A deletion of the marker, in the working tree or in a commit on the checked-out branch.
   - Every in-flight worktree from the moment the main checkout pulls this change until that worktree is rebased.
8. Mechanism: one pathspec literal for every armed repo, as row 1 accepts. `anchors: row1`
9. `[verified: deny-private-project-refs.sh:493-497, :634-641; test_deny_private_project_refs.py:1061-1078]` Regression: an opted-in repo outside claude-config's lineage scanned the content of `claude/.claude/hooks/tests/**` at the merge-base and stops scanning it. `docs/hooks.md:26` counts any input the gate denied at the merge-base and allows after the change, however rare the path. `anchors: row8`
   - All three scans skip that path's content: the tracker-ID scan, the structural scan and the blocklist scan.
   - With the exclusion alone, a commit that stages only files there would read as an empty diff, and the guard at :634 would then skip its message too. Row 44 keeps that message scanned.
10. `[engineer-verified: "Accept the loss (Recommended)"]` The engineer accepted, as the answer to whether opted-in repos other than claude-config may stop scanning `claude/.claude/hooks/tests/**`, row 9's lost scan. The label covers only that acceptance. Row 9's cause is that the hook no longer tells claude-config apart from other repos (given 1), not false-positive cost in those repos, so `docs/hooks.md:15` does not bar it. `anchors: row9`
11. `[verified: deny-private-project-refs.sh:485, :495, :875, :936, :991]` The claude-config lead tells the agent, in any repo, to edit the stowed `~/.claude/hooks/deny-private-project-refs.sh`. The opted-in note forbids adding "this repo's own tracker prefix". The note goes on all three content denies, and the lead goes only on the tracker deny. `anchors: root`
12. Superseded by row 33: the stowed-path edit advice goes, and no new lead replaces it. `anchors: row1`
13. Mechanism: the tracker deny carries today's opted-in lead, "Rewrite", inline, and `OPTIN_DENY_NOTE` is assigned once with the wider prohibition. The prohibition sits in the note, not the lead, because the note reaches all three content denies. `anchors: row33`
14. `[verified: Grep of the repo for _lib_origin_names_claude_config]` The helper has four callers: `deny-private-project-refs.sh:487`, `require-stow-reminder.sh:136`, `claude-skills/skills/memory-store-audit/SKILL.md` Step 4 and `test_memory_skill_and_global_instructions.py`. The skill and its test are repointed to the identity marker (rows 49, 55). `anchors: root`
    - `[verified: Grep of this worktree for _lib_origin_names_claude_config and origin-check; Read of CHANGELOG.md's repository-move entry]` Besides the two hook headers, the only prose naming the helper is `docs/security-hardening.md:548` and the merged `/memory-store-audit` *remove*-verdict entry in `CHANGELOG.md`. Two more sites describe it without its name: the repository-move entry's `memory-store-audit` line in `CHANGELOG.md`, and the "origin-check helper" comment above the `HOOKS_SHARED_LIB_SH` rule in `select-tests.py` (rows 53-54, 56).
    - `[verified: Grep of the repo for copy_hooks_tree and remove_lib_function]` `copy_hooks_tree` and `remove_lib_function` are called only from `test_deny_private_project_refs.py:687-701` and `test_require_stow_reminder.py:230-244`.
15. Mechanism: delete the helper, its unit tests, the two status-127 hook tests and the two test helpers whose only callers those tests are. The skill's two origin-check tests give way to row 55's tests, and the `select-tests.py` rule that served them goes (row 56). `anchors: row14`
16. `[verified: deny-private-project-refs.sh:487-492 in the main checkout]` The deny on a status other than 0 or 1 guards only the helper call, so it goes with that call. `anchors: row15`
    - `[unverified]` A pull that writes `_lib.sh` before the deny hook leaves a short window. A gated call in that window meets the old hook and the new `_lib.sh`, gets status 127 and is denied once.
    - The old hook calls the helper before any marker test, so that deny can reach a session in any repo. Its text says the user re-runs `./install.sh`. The `**Migration:**` entry tells the user to retry after the pull instead, with no re-run.
    - The old stow hook in the same window fails open. Both end when the pull finishes.
17. `[verified: require-stow-reminder.sh:88, :130-138]` The stow reminder exits 0 unless the origin helper returns 0, so it fails open on any other status. `anchors: root`
18. `[verified: plan .claude/plans/hook-scope-layout-check.md in the GH-1542/hook-scope-layout-check worktree, lines 10 and 165-171]` #1560's review rejected a file with another purpose standing in for identity. #1560 plans the same path, `.claude/claude-config-identity`, as an identity marker that both hooks read. `anchors: row2`
19. Mechanism: an inline `-f` test in the stow reminder. `_lib.sh` holds a helper only "once two or more hooks need the helper" `[verified: .claude/rules/bash-unit-test-seams.md]`. The marker-absent exit is a new fail-open path, so its test carries a deny control from the same fixture `[verified: docs/hooks.md:31]`. `anchors: row17`
20. `[verified: select-tests.py select_pytest_targets "unmatched-path" return; the ROOT_SETTINGS_JSON entry of CROSS_DOMAIN_EXCEPTIONS]` A changed path that no rule matches sends `select-tests.py` to the full suite, and at the merge base only `settings.json` is mapped directly under the root `.claude/`. The repo CLAUDE.md calls an unmappable path a bug in the rule table. `anchors: root`
21. Mechanism: one self-check per hook test file asserts that the repository's own marker is a file. Both hooks fail open silently on a missing marker, and nothing else signals a deletion. The check passes on an untracked local copy, so each self-check's docstring says CI's clean checkout is what verifies the marker is tracked. `anchors: row4`
22. Mechanism: `select-tests.py` gets one constant per marker and one `CROSS_DOMAIN_EXCEPTIONS` entry that maps both to `HOOKS_TESTS_DIR`, because the row 21 tests read them. `anchors: row20`
23. `[verified: test_deny_private_project_refs.py:63-77, :1914-1920; test_require_stow_reminder.py:42-77, :868-886]` `claude_config_repo`, one merge test, `stow_repo` and the stow no-`main` test arm their hook with a `workflow-gates` origin. Without a marker, each would allow for the wrong reason, so each writes its marker. `anchors: row4`
24. `[verified: Grep of **/*.py for "For fork contributors", "Opting in another repository", "claude-config and its forks" and "The three scans" returned nothing; Grep of **/*.py for "only in-hook remedy", "fixes it upstream", "unsupported shape", "Remedies" and "Opt out" found no pin of the redaction doc]` No test pins the doc sentences this change rewrites. Every heading stays, so citations of those headings still resolve. `anchors: root`
25. `[unverified]` Claude Code ignores unknown files directly under a project's `.claude/`. The two markers already tracked there are precedent `[verified: Glob of .claude/*: worktree-required, ready-for-review-verification-cache-optin]`. `anchors: row4`
26. `[engineer-verified: "Keep all three (Recommended)"]` The engineer kept the three deliverables the Ask does not name: the `select-tests.py` marker mapping and its test, the per-hook marker self-check, and the stow reminder's linked-worktree test. The label covers only that choice. `anchors: row1`
27. `[engineer-verified: "Proceed anyway"]` The engineer proceeds at the projected diff of about 750 changed lines, with the plan's own breakdown showing about 500 of them deletions. The label covers only that choice. `anchors: root`
28. `[engineer-verified: "Accept, with mitigations (Recommended)"]` The engineer accepted that the redaction gate becomes disarmable by tree content. The question named a deletion of the marker and a pre-marker branch as its examples, and every case in row 7 is the checked-out tree lacking the marker. The label covers only that acceptance, and it is the acceptance row 7 needs. `anchors: row7`
29. Mechanism: the `CHANGELOG.md` `**Migration:**` entry and the PR body state the pull order as a step for every stow user, and Critical files gives the order under `CHANGELOG.md`. Before that pull, row 60's listing finds each worktree whose tree lacks the marker. The order closes row 7's in-flight-worktree case, because the old hooks keep the origin arm until the main checkout pulls. It cannot cover a bisect step, an old-commit checkout or a sparse checkout, which row 28 accepts. `anchors: row28`
30. Mechanism: the docs state that removing either marker is the human's decision, never an agent's remedy, in any armed repo, claude-config and its forks included. The deny note's "Do not delete or edit the marker" already tells the agent the same. The scope block's comment states that a tree without the marker is unscanned. `anchors: row28`
31. Mechanism: the PR body names the deletion shapes as accepted (Verification 9). `anchors: row28`
32. `[verified: docs/hooks.md:13; deny-private-project-refs.sh:3]` Staging content under `claude/.claude/hooks/tests/` in an armed repo to keep it out of the scans needs input a cooperative agent would not emit, and the hook's tier does not list `untrusted-input`. It is accepted risk with no mechanism. Row 59 records the contributor-branch deletion shape, which this waiver does not cover. `anchors: row9`
33. `[engineer-verified: "Reword or stop and ask (Recommended)"]` For the tracker deny's text, the engineer chose that the agent's remedies are to reword the content or to stop and ask the human. This later answer replaces Context's decision that routed an open-source prefix to a claude-config pull request, which row 1 had accepted. The label covers only that choice. `anchors: row11`
34. `[unverified]` The option's description, which was the session's wording, also made extending `OSS_ALLOWLIST` a human-initiated change and dropped the "outside a claude-config branch" clause. The plan implements both. `anchors: row33`
35. `[unverified]` This branch merges first, and #1560's owner then rebases it, cuts it down or closes it. That order is the session's coordination proposal, not an engineer answer, and #1560's owner has not confirmed it. The conflict surface is both hooks' scope blocks, `_lib.sh`, both hook test files and the docs, not only the identity marker. `anchors: row18`
36. Mechanism: the identity marker's comment states that any repo can add the file, so a reader must treat its presence as a hint, not proof of identity. `anchors: row18`
    - The rule binds both readers the comment lists, the stow reminder and `/memory-store-audit` Step 4 (row 52).
    - The stow hook's header points at the comment.
    - For the stow reminder, presence only turns a reminder on.
    - For Step 4, presence lets a filing go ahead, so a repo outside claude-config's lineage that adds the file passes. Rows 50-51 accept that.
    - In Step 4, the engineer's confirmation of the target repo in sub-step 3 decides the filing, and the step's opening sentence says so.
    - A migrate bound for the `claude-config` checkout, which Step 3 verifies the way Step 4 does, has Step 3's own per-migrate `AskUserQuestion` as its compensating control. That question shows the repo, the file and the exact text, and Step 3 does not say how it resolves the repo it shows `[verified: memory-store-audit/SKILL.md Step 3]`.
    - Any reconciliation with #1560 keeps the rule.
37. Superseded by row 42: no message loss remains. `anchors: row10`
38. `[verified: deny-private-project-refs.sh:487-498; require-stow-reminder.sh:136-138]` A fork whose origin URL names neither `claude-config` nor `workflow-gates` gets neither hook today. The committed markers arm both after its next sync, which adds restriction only. `anchors: row4`
39. `[verified: claude/.claude/scripts/stow-packages.sh:26-29; repo CLAUDE.md "Working in this repo"]` The stow packages are `claude` and `claude-skills`, so both markers at the repo-root `.claude/` are outside them. The edited hooks and `_lib.sh` are existing files under `claude/.claude/`, which go live on `git pull`. No stow user re-runs `./install.sh` for this change. `anchors: row38`
40. `[unverified]` The `CHANGELOG.md` entry omits first-sync behavior for a pre-existing copy of either marker path, so no check is scheduled (Verification 8). The platform reviewer stated these cases for a stow user's first sync. `anchors: row38`
    - An untracked, unignored copy makes git refuse the pull before it writes anything.
    - A copy committed with different text gives an add/add conflict.
    - An ignored untracked copy, such as one under this machine's exclude line, is replaced without a prompt.
41. `[engineer-verified: "Proceed anyway"]` The engineer proceeds at the revised estimate of about 900 changed lines. The label covers only that choice, and row 27 stays as the record of the first estimate. The message-scan change below adds about 20 lines, for about 920. `anchors: row27`
42. `[engineer-verified: "Keep scanning the message (Recommended)"]` For a commit that stages only files under `claude/.claude/hooks/tests/`, the engineer chose to keep scanning its message in every armed repo. The label covers only that choice. `anchors: row9`
43. `[unverified]` The option's description was the session's wording, built on this plan's earlier proposal: decide whether to scan the message from the staged diff before the exclusion applies, with a `git diff --cached --quiet` read. Row 44 implements it. `anchors: row42`
44. Mechanism: the guard at :634 also passes when `git -c diff.relative=false diff --cached --quiet --no-ext-diff --no-textconv` exits non-zero. `anchors: row42`
    - The second read runs only when the excluded diff is empty, so an ordinary commit forks no extra git process.
    - Any non-zero status counts as staged changes, so a failed read errs toward scanning the message and adds no deny path.
    - `-c diff.relative=false`, `--no-ext-diff` and `--no-textconv` keep the read repo-wide and blind to diff config, as at :621-622 and :628. It takes no pathspec, so the variables :627 unsets cannot affect it.
    - `[unverified]` git's documentation, not read this session, says `--quiet` implies `--exit-code`: exit 1 when changes exist, 0 when none. The message test's deny case and Verification 3's seeds check it.
45. `[verified: deny-private-project-refs.sh:194-195, :634, :680-686]` In claude-config, a commit that stages only files under `claude/.claude/hooks/tests/` has its message unscanned at the merge-base. Row 44 scans it, which adds restriction only. An index that matches HEAD (`--amend -m`, `--allow-empty -m`, nothing staged) still leaves the message unscanned, as header :192-193 records. `anchors: row44`
46. `[engineer-verified: "Accept the loss (Recommended)"]` The engineer accepted a loss for a repository the old origin-URL substring match armed and that carries no `.claude/private-projects-optin`. The redaction hook no longer scans it. The stow reminder no longer reminds in it unless it commits `.claude/claude-config-identity`. This label answered a second question, and row 10 binds the same label to a different one. The label covers only this acceptance. `anchors: row7`
47. `[engineer-verified: "Keep working-tree only (Recommended)"]` The engineer chose that the redaction hook reads the marker from the working tree only, and does not also arm from the checked-out commit's tree. The label covers only that choice. `anchors: row28`
48. `[engineer-verified: "Add it to the plan (Recommended)"]` The engineer chose to add `claude/.claude/hooks/deny-pii-in-commits.sh` to this plan's Critical files, keeping its one-line comment fix. The label covers only that file and edit. `anchors: row3`
49. `[engineer-verified: "Check the identity marker (Recommended)"]` Asked how `/memory-store-audit` Step 4's check should work once the deleted helper is gone, the engineer chose to repoint it to the identity marker. It is a fourth deliverable the Ask does not name, beside row 26's three. The label covers only that choice. `anchors: row14`
50. `[engineer-verified: "Identity marker alone"]` Asked which predicate Step 4's guard should use (both markers, the identity marker alone, or the opt-in marker alone), the engineer chose the identity marker alone. The label covers only that choice. `anchors: row49`
51. `[verified: memory-store-audit/SKILL.md Step 4]` Under row 50, passing Step 4 no longer implies that the redaction scan is armed. `anchors: row50`
    - A checkout can hold the identity marker and lack `.claude/private-projects-optin`, such as one where the opt-in marker was deleted.
    - Another repo holding the identity file passes too.
    - The per-issue `AskUserQuestion` still shows the target repo and the login, and an absent identity marker only downgrades to *keep*.
    - For a migrate, Step 3's own per-migrate `AskUserQuestion` is the compensating control (row 36).
    - The plan adds no mechanism. It states the consequence in the skill's "What holds these gates" paragraph, in `docs/memory-audit-nudge.md` § "Why the filing rules are shaped this way", in the skill's `CHANGELOG.md` entry and in Verification 9.
52. Mechanism: this branch defines the identity marker's content, and the stow reminder and `/memory-store-audit` Step 4 read it. Its comment is the one list of its readers, and the docs and the stow hook's header point at it. `anchors: row18`
53. `[engineer-verified: "Keep the record (Recommended)"]` Asked whether to edit or keep `CHANGELOG.md:10`, the merged entry that names the deleted helper, the engineer chose to keep it. The label covers only that line. `anchors: row14`
54. Mechanism: the repository-move entry's `memory-store-audit` line in `CHANGELOG.md` also stays a record, per Scope discipline Axis 3 and `.claude/rules/changelog-entries.md`. It says the skill's check expects an origin containing `claude-config`. The skill's new entry gets one sentence pointing at it, as the hooks entry already points at that entry's "match either name" line. `anchors: row53`
55. Mechanism: the skill test takes Step 4's marker path from `IDENTITY_MARKER_RELATIVE_PATH` in `claude/.claude/tests/helpers.py`. A second test pins that the downgrade-to-keep clause sits in the same numbered sub-step as the identity check. A third pins row 51's consequence sentence. `anchors: row49`
    - The suite's `_block_containing` splits only on blank lines and `- ` bullets, and Step 4's numbered sub-steps are consecutive lines, so the second test splits Step 4 on its numbered items `[verified: test_memory_skill_and_global_instructions.py _block_containing; memory-store-audit/SKILL.md Step 4]`.
    - The stow test's self-check, `test_repository_identity_marker_is_a_file`, asserts that the same constant names a file in this checkout `[verified: test_require_stow_reminder.py REPOSITORY_IDENTITY_MARKER]`, so the two tests together tie Step 4's path to the shipped marker.
    - Importing the constant needs no `select-tests.py` rule, because `helpers.py` is a global trigger `[verified: select-tests.py GLOBAL_TRIGGER_PATHS]`.
56. `[verified: select-tests.py HOOKS_SHARED_LIB_SH and MEMORY_SKILL_TEST_PATH constants, comment and rule; test_select_tests.py assertions]` The `HOOKS_SHARED_LIB_SH` rule in `CROSS_DOMAIN_EXCEPTIONS` exists only because the skill test sourced `_lib.sh` to confirm the helper Step 4 named, as its comment says. Neither constant has another use. The plan deletes the rule, both constants, the comment, and the `test_select_tests.py` assertions and docstring sentence Critical files names. `anchors: row14`
57. `[engineer-verified: "Proceed anyway"]` The engineer proceeds at the measured diff of about 1,830 changed lines, shown to them in the question. The label covers only that choice, and rows 27 and 41 stay as the record of the earlier estimates. `anchors: row41`
58. `[engineer-verified: "Accept both, one more pass (Recommended)"]` Asked how to proceed on two open decisions from the plan review, the engineer accepted both. The label covers only these two points. `anchors: root`
    - The stow reminder is not armed in a tree lacking `.claude/claude-config-identity`.
    - The shared marker-writing helper in `claude/.claude/tests/helpers.py` and its test, `claude/.claude/tests/test_arming_marker_helper.py`, stay in scope.
59. `[verified: require-stow-reminder.sh:130-138, as row 17 cites; docs/hooks.md:9, :13, :26]` Regression: a claude-config checkout whose tree lacks `.claude/claude-config-identity` got the stow reminder through the origin arm and now gets none. `docs/hooks.md:26` counts this as a regression, and row 58 accepts it. `anchors: row4`
    - The cases are row 7's, read for the identity marker.
    - One case is an outside contributor's branch that deletes either marker, checked out by the maintainer's session. Row 28 accepts it for the redaction hook, and row 58 for the stow reminder.
    - The `cooperative` waiver does not cover that case. The agent's commands there are ordinary and only the tree is third-party content, and `docs/hooks.md:13` waives only shapes a cooperative agent would not emit.
60. Mechanism: the listing of registered worktrees whose tree lacks the opt-in marker lives in the **Activation.** paragraph of `docs/private-project-redaction.md` § "Opting in another repository". The `CHANGELOG.md` `**Migration:**` entry and the PR body point at it. `anchors: row29`
    - A living doc, not a changelog entry, is the home for how something behaves now `[verified: .claude/rules/changelog-entries.md]`. The doc also outlives the one-time migration, so an operator can later check a worktree cut before the marker.
    - The listing checks the opt-in marker only. Both markers reach main in this change, so a worktree based before it lacks both.
61. Mechanism: each hook's test file holds one test that the other hook's marker alone does not arm its hook, with a deny control from the same fixture. They are `test_identity_marker_alone_does_not_arm_gate_and_optin_marker_does` and `test_redaction_optin_marker_alone_does_not_arm_hook_and_identity_marker_does`. Every other fixture writes only its own hook's marker, so without these tests a hook that also armed on the other marker would pass. `anchors: row4`
62. Mechanism: Step 4's identity check is the fixed command `git cat-file -e HEAD:.claude/claude-config-identity && echo identity-ok`. `anchors: row64`
    - The command pastes no earlier command's output, so no printed value can inject text into it. The origin check it replaces pasted none either.
    - It reads the committed marker, because Step 4 checks identity and does not arm the redaction scan (row 51).
    - Step 4 reads the commit, while both hooks read the working tree. A working-tree deletion of the identity marker leaves Step 4 passing and the stow reminder unarmed.
    - `[verified: the fourth plan review's platform-engineer run, from claude/.claude in this worktree]` git resolves the `HEAD:.claude/claude-config-identity` path from the repository root, not the cwd. Run there, where `claude/.claude/.claude/` holds no such file, the command printed `identity-ok` and exited 0. A missing path, `HEAD:.claude/no-such-marker`, exited 128 with no stdout. The command therefore works from any subdirectory and prints nothing for an absent marker, which Verification 12 and 13 also check.
    - `git rev-parse --show-toplevel` stays in Step 4's sub-step 1 as the cwd check.
63. `[unverified]` Rollback is a revert of the whole PR, then a pull. The revert restores the helper and the origin arm. Its pull deletes both tracked markers. claude-config's restored hooks do not need them, because they arm by origin. A partial revert can leave Step 4 or its test naming the deleted helper, which downgrades every filing to *keep* and fails that test. The PR body states the whole-PR revert (Verification 9). `anchors: root`
64. `[engineer-verified: "Proceed with the architect's plan (Recommended)"]` The engineer selected this label on a question the session wrote to summarize the architect's consult on the third plan review's findings. The label covers only two points. `anchors: row49`
    - Step 4's identity check becomes the fixed command `git cat-file -e HEAD:.claude/claude-config-identity && echo identity-ok`.
    - The findings the consult declined stay declined (Out of scope).

## Critical files

Line cites in this plan name the merge base of `git diff origin/main...HEAD`, the tree the ledger's "today" claims describe. A site that exists only on this branch, or whose earlier cite fit neither tree, is cited by symbol or quoted text. This revision re-read only this branch's tree, so the remaining numbers rest on earlier rounds' reads. An `[engineer-verified]` row keeps its wording as it stood, and row 53's `CHANGELOG.md:10` is the *remove*-verdict entry named under `CHANGELOG.md` below.

- `.claude/private-projects-optin`, already tracked at this branch's HEAD. Its three comment lines already match, verbatim, the heredoc in the **Opt in.** paragraph of `docs/private-project-redaction.md` § "Opting in another repository", so its content does not change. Its first commit needed `git add -f` (row 6).
- `.claude/claude-config-identity`, already tracked at this branch's HEAD, content changed. It holds these three comment lines, the one list of its readers (rows 36, 52):
  - `# Marks this repository as claude-config or a fork of it.`
  - `# Readers: require-stow-reminder.sh reads it at the working tree's toplevel, and memory-store-audit/SKILL.md Step 4 reads it at HEAD, so only a committed removal turns Step 4 off.`
  - `# Any repo can add this file, so a reader must treat its presence as a hint, not proof of identity.`
- `claude/.claude/hooks/_lib.sh`: delete `_lib_origin_names_claude_config` and its header (:829-856).
- `claude-skills/skills/memory-store-audit/SKILL.md` (rows 36, 49-51, 62, 64):
  - Step 4's opening: "Only the `claude-config` checkout is a filing target" becomes "Only the `claude-config` checkout, which the engineer confirms in sub-step 3, is a filing target". The rest of the sentence stays.
  - Sub-step 1: the origin check becomes the fixed command `git cat-file -e HEAD:.claude/claude-config-identity && echo identity-ok`, with no pasted toplevel. The "(with the printed toplevel path)" parenthetical goes. `git rev-parse --show-toplevel` stays in the sub-step as the cwd check.
  - The check must print `identity-ok`. A marker missing from the checked-out commit downgrades the item to *keep* through the existing "If any check fails, or you cannot tell" clause, and the command and that clause both stay in sub-step 1.
  - "What holds these gates": `deny-private-project-refs.sh` scans a filing or a migrate commit only where `.claude/private-projects-optin` is at the toplevel. Step 4's identity check does not confirm that marker, so a filing can pass Step 4 with no scan.
  - In that paragraph, delete "A migrate into any other repo has no scan.", which "only where" now states. The rest of the paragraph stays.
  - Length: the file is 199 lines at HEAD, and its cap is the 200-line default of `check-skill-length.sh:11`. Verification 11 counts the staged file. Over 200, rewrap the Step 4 opening paragraph or the "What holds these gates" paragraph, and flatten no list.
- `claude-skills/skills/tests/test_memory_skill_and_global_instructions.py` (row 55):
  - One module-level constant holds the expected identity command, built from `IDENTITY_MARKER_RELATIVE_PATH`, which is imported from `helpers` as `_skill_md_helpers.py:16` imports its names. Both Step 4 tests below take the command from it.
  - The two origin-check tests become `test_step_4_checks_the_claude_config_identity_marker`. It asserts the constant's command in Step 4 and keeps its pins that Step 4 has no origin read.
  - A new test splits Step 4 into its numbered sub-steps and asserts that exactly one sub-step holds the constant's command. It asserts that the same sub-step holds "If any check fails, or you cannot tell, downgrade the item to *keep* plus a report line".
  - A new test pins row 51's consequence. In Step 7's `**What holds these gates.**` block, found with `_block_containing`, it asserts `.claude/private-projects-optin` and "does not confirm that marker".
  - `test_step_4_verifies_cwd_separately_and_never_combines_cd_or_repo_flags`: its docstring calls the cwd check "the sole enabler of the redaction scan", which row 51 makes false. Reword it to say that a `cd` or `-R`/`--repo` would file somewhere other than the checkout the checks verified.
- `docs/memory-audit-nudge.md`, § "Why the filing rules are shaped this way": after the section's first sentence, add "The redaction gate these reasons rely on scans only where `.claude/private-projects-optin` is at the checkout's toplevel, and Step 4 does not confirm that marker." (row 51).
- `claude/.claude/hooks/deny-pii-in-commits.sh`: its header comment names where the redaction hook's content scans run. Reword it to "only in repos that commit `.claude/private-projects-optin`, claude-config among them" (row 48).
- `claude/.claude/hooks/deny-private-project-refs.sh`:
  - Header :27-31: the content scans run only in a repo with `.claude/private-projects-optin` at its toplevel, which claude-config commits itself, and are silent elsewhere. Delete :35-36 and :155-156.
  - Header :168-170: drop "In a repo armed only by", so the bullet covers every armed repo. At :171, "a marker-armed repo" becomes "an armed repo, claude-config included".
  - Header :172-177 list gains one item: a deletion of the marker, in the working tree or in a commit on the checked-out branch (rows 7, 28).
  - Header :194-195 become one bullet: all three scans skip content staged under `claude/.claude/hooks/tests/` in every armed repo, because the hook does not tell claude-config, whose fixtures live there, apart from other armed repos. The empty-diff gap no longer covers a commit that stages only files there, so the old wording goes (row 44).
  - Scope block :480-498, per Design:
    - :480 reads "Scope: a repo with .claude/private-projects-optin at its toplevel, which claude-config commits itself."
    - :481 begins "Repos without it" in place of "Repos with neither".
    - :482 reads "The marker is read from the working tree, so a checkout whose tree lacks it, claude-config's included, is unscanned." :483 stays.
    - Then the marker test, then `OPTIN_DENY_NOTE` with the Design's two phrase changes.
    - `TRACKER_REMEDY_LEAD`, `STAGED_DIFF_PATHSPEC`, the helper call and both status branches are deleted.
  - Pathspec: replace the comment line at :620 with "Every armed repo gets this exclusion, because the hook does not tell claude-config apart from other armed repos." At :628, use the pathspec literal instead of the variable.
  - Guard at :634, per row 44, with one comment line above it: "The exclusion can empty this diff while changes are staged, so a read of the whole index decides whether the message is scanned."
  - :680-686: drop "or only test-dir changes" from the comment.
  - :875: "Rewrite" inline, in place of `${TRACKER_REMEDY_LEAD}`.
- `claude/.claude/hooks/require-stow-reminder.sh`:
  - Header :24-27 become two bullets:
    - The hook fires only where the checked-out tree holds `.claude/claude-config-identity` at the toplevel. claude-config commits that file and its forks inherit it.
    - That file's own comment lists its readers and the one rule they follow (rows 36, 52).
  - Header :88-90 become one Known-gaps bullet: an absent marker exits 0. That covers a branch cut before the marker commit or one that deletes it, a sparse checkout without `.claude/`, and a filesystem error on the `-f` test.
  - :135-138: the inline marker test.
- `claude/.claude/hooks/tests/_lib_sh_helpers.py`: delete `copy_hooks_tree` and `remove_lib_function` (:41-57).
- `claude/.claude/hooks/tests/test_lib_gh.py`: delete `TestLibOriginNamesClaudeConfig` (:139-307) and the imports the deletion leaves unused.
- `claude/.claude/hooks/tests/test_deny_private_project_refs.py`:
  - `claude_config_repo` (:63-77) adds no origin and writes an untracked marker, as `private_projects_optin_repo` does. Its docstring calls it an armed repo with no remote. The file's fixtures and inline marker writes all call the shared helper in `claude/.claude/tests/helpers.py`.
  - Replace :655-720 (the three origin tests and the status-127 test) with one test. A `workflow-gates` origin with no marker allows a tracker commit. Writing the marker then makes the same command deny, and the reason names the token and the marker path.
  - `test_identity_marker_alone_does_not_arm_gate_and_optin_marker_does`, in `git_repo`: with only `.claude/claude-config-identity` written, a tracker commit allows. Writing `.claude/private-projects-optin` then makes the same command deny (row 61).
  - At :1914-1920, write the marker instead of setting the origin, and replace the comment at :1914-1915 with one saying the marker arms the gate.
  - Constants :728-745:
    - `_TRACKER_REWRITE_SENTENCE` holds today's `_OPTIN_TRACKER_REWRITE_SENTENCE` value, "Rewrite the commit message / ... before retrying.". `_OPTIN_TRACKER_REWRITE_SENTENCE`, `_CLAUDE_CONFIG_TRACKER_REWRITE_SENTENCE` and `_OSS_ALLOWLIST_ADVICE` go.
    - `_OPTIN_NOTE_ALLOWLIST_PHRASE` holds "add any tracker prefix to OSS_ALLOWLIST".
    - `_OPTIN_NOTE_HUMAN_EXTENDS_PHRASE` holds "Only the human extends OSS_ALLOWLIST".
  - `test_optin_marker_arms_whole_hook` (:753-779) also asserts both new note constants. Its structural and blocklist rows carry the note without the tracker lead, so they pin the clause to the note.
  - Rewrite :812-826 as the one tracker-deny text test, run in `claude_config_repo`. The reason carries `_TRACKER_REWRITE_SENTENCE`, every `_OPTIN_NOTE_*` phrase and the marker path. It carries neither "not on the allowlist" nor `~/.claude/hooks/`.
  - Delete the tests that differed only by arm: :1061-1078, :1097-1113, :1132-1146, :1427-1438, :1440-1454, :1456-1472 and :1474-1494.
  - The surviving twins at :1115 and :1147 drop `claude_config_` from their names. The :1118-1120 docstring takes the deleted twin's wording at :1101-1102.
  - The exclusion pair at :1524-1572 runs in `private_projects_optin_repo`. Delete `test_test_dir_pathspec_exclusion_allow_path_locked_in`, whose docstring calls it a mirror of `test_test_dir_changes_exempt_from_scan`, so one allow-path test pins the exclusion.
    - The :1530-1532 docstring already says the exclusion does not cover the commit message, which row 44 makes true. It gains a pointer to the test below.
    - `test_test_dir_exemption_does_not_mask_non_test_file` is parametrized over three non-test paths, each staged beside a test-directory file and each denying: `other.txt` at the root, a nested `vendor/claude/.claude/hooks/tests/other.txt`, and a sibling `claude/.claude/hooks/tests-other/other.txt`.
  - New test, in `private_projects_optin_repo`. Only a test-directory file carrying a synthetic tracker token is staged. It runs in three cases: from the toplevel, from a subdirectory, and from a subdirectory with `diff.relative=true` set.
    - With a clean message, the hook allows, so the token in the excluded content is unscanned.
    - With a tracker token in the message, the hook denies. The reason names the message token and not the content token (row 44).
  - The guard's other paths keep the tests already in this worktree (row 44):
    - `test_commit_staging_only_test_dir_files_scans_message_file` covers a `-F` message file.
    - `test_commit_with_index_matching_head_scans_message_when_whole_index_read_fails` covers a failed whole-index read.
    - `test_optin_marker_allows_clean_message_for_only_test_dir_file_in_repo_with_no_commits` and `test_optin_marker_denies_tracker_message_for_only_test_dir_file_in_repo_with_no_commits` cover an unborn HEAD.
  - The docstring at :839-840 says that no path other than `claude/.claude/hooks/tests/` is excluded.
  - Add a module-level constant, `REPO_ROOT / REDACTION_OPTIN_MARKER_RELATIVE_PATH`, and a self-check that it is a file (row 21). Its docstring says CI's clean checkout verifies that the marker is tracked, and a local run does not.
  - Restate by the marker every docstring and comment in this file that describes scope by origin URL or names claude-config as a separate arm: :65-71, :82-87, :612-616, :722-726, :788, :1392, :2179-2182 and :5318. Verification 5 sweeps for the rest.
  - Drop the `._lib_sh_helpers` import.
- `claude/.claude/hooks/tests/test_require_stow_reminder.py`:
  - `stow_repo` (:42-77) adds no origin, and its `main` init commit includes the identity marker. Its docstring drops the origin wording. The fixture and the tests below take the marker path constants and the writer from `claude/.claude/tests/helpers.py`.
  - Replace :214-279 (the three origin tests, the status-127 test and the unrelated-remote test) with one test. A `workflow-gates` origin, a trigger commit and the marker removed from the working tree give allow. Restoring the marker then passes `assert_live_deny_control` (row 19).
  - `test_redaction_optin_marker_alone_does_not_arm_hook_and_identity_marker_does`: with the identity marker removed from the working tree, the opt-in marker written and a trigger commit, the hook allows. Writing the identity marker then passes `assert_live_deny_control` (row 61).
  - Two linked-worktree tests, because claude-config sessions run in linked worktrees and a session's cwd is often below the toplevel (row 5). `test_deny_private_project_refs.py:936-992` shows the shape. Each runs the hook from a subdirectory of the worktree:
    - The main checkout's marker is removed from its working tree, and the worktree's branch carries a trigger commit. The hook denies.
    - The main checkout keeps its marker, and the worktree's branch commits a `git rm` of the marker and a trigger commit. The hook allows. Writing the marker back in the worktree then makes it deny.
  - At :868-886, commit the identity marker on `trunk` instead of adding the origin. First, a `main` branch at `trunk`'s commit and a trigger commit on a feature branch make the hook deny. Then `git branch -D main` makes the same command allow, so the allow comes from the missing `main`.
  - Add a module-level constant, `REPO_ROOT / IDENTITY_MARKER_RELATIVE_PATH`, and a self-check that it is a file (row 55). Its docstring says CI's clean checkout verifies that the marker is tracked, and a local run does not.
  - Drop the `._lib_sh_helpers` import.
- `claude/.claude/tests/helpers.py` (row 58):
  - One marker-writing helper, `write_arming_marker`, parametrized by marker path, with the two marker path constants beside it.
  - The helper refuses a resolved destination outside its `repo` argument or inside the checkout running the tests.
  - `claude/.claude/tests/test_arming_marker_helper.py` pins that refusal contract against a stand-in checkout root.
  - Both hook test files import the helper in place of their own marker writers.
  - The comment above the constants names the hooks they arm. The skill test now reads one of them too, so the comment becomes "Repo-relative paths of the committed marker files, whose own comments name what reads them." (row 52).
- `claude/.claude/tests/test_arming_marker_helper.py`, new against the merge base and already in this worktree: contract tests for the marker helper's refusals and its two write paths (row 58).
- `claude/.claude/scripts/select-tests.py`:
  - Two constants beside `ROOT_SETTINGS_JSON`, each with a comment naming the test file that reads it.
  - One `CROSS_DOMAIN_EXCEPTIONS` entry, after the `ROOT_SETTINGS_JSON` entry, maps both to `(HOOKS_TESTS_DIR,)`.
  - Delete `HOOKS_SHARED_LIB_SH` and `MEMORY_SKILL_TEST_PATH`, their comment beginning `# HOOKS_SHARED_LIB_SH:`, and their `CROSS_DOMAIN_EXCEPTIONS` rule (row 56).
- `claude/.claude/scripts/tests/test_select_tests.py`:
  - Add both marker constants to `_EXACT_MATCH_LITERAL_PATH_CONSTANTS`.
  - Add one selection test after `test_root_settings_json_change_selects_hooks_and_scripts_tests`, asserting that each marker path selects exactly `HOOKS_TESTS_DIR`.
  - In `test_hooks_dir_shell_script_change_also_selects_scripts_tests`, the `_lib.sh` case expects `hooks_dir_shell_script_targets` alone.
  - That test's docstring drops its sentence on `MEMORY_SKILL_TEST_PATH`.
  - Drop `_mod.HOOKS_SHARED_LIB_SH` from `_EXACT_MATCH_LITERAL_PATH_CONSTANTS` (row 56).
  - Drop `_mod.MEMORY_SKILL_TEST_PATH` from `_FILE_TARGETS` (row 56).
- `docs/private-project-redaction.md`, cited by section and paragraph, because its earlier line cites fit neither tree:
  - The opening paragraph of the section "The three scans": the hook runs in any repo that commits `.claude/private-projects-optin` at its toplevel, as claude-config and its forks do.
  - The blocklist header template in the section "Opt-in: enable the blocklist": repos that commit `.claude/private-projects-optin`, claude-config included.
  - The opening paragraph of the section "Opting in another repository": a repo without the marker gets silent content scans. claude-config commits the marker itself, and committing it in another repo runs the whole hook there.
  - That section's list of the hook's limits and the paragraph after it:
    - The hook has no per-repo exclusion and no bypass. Its one path exclusion is `claude/.claude/hooks/tests/`, where claude-config's hook fixtures live, and it applies in every armed repo. It covers staged content only, and the commit message is still scanned.
    - For content that cannot be reworded, such as a lockfile, the agent stops and asks the human.
    - Removing the marker disarms every scan, so it is the human's decision, never an agent's remedy, in any armed repo, claude-config included (row 30).
  - **Activation.** paragraph, after its sentence naming the positive signal (row 60):
    - Add "To list each registered worktree whose tree lacks the marker, run this from inside the repo. It also lists a registered worktree whose directory was deleted."
    - Follow it with a `bash` fenced block holding `git worktree list --porcelain | sed -n 's/^worktree //p' | while IFS= read -r worktree_path; do [ -f "$worktree_path/.claude/private-projects-optin" ] || printf '%s\n' "$worktree_path"; done`.
  - **Remedies.** paragraph:
    - Reword the content. If it cannot be reworded, stop and ask the human.
    - Never add a tracker prefix to `OSS_ALLOWLIST` to get past a deny, because the file ships in the public repo.
    - Only the human extends `OSS_ALLOWLIST`, upstream in claude-config.
    - Every armed repo, claude-config included, gets the same deny message, which carries these prohibitions.
  - **Opt out.** paragraph: add that opting out is the human's decision, never an agent's remedy for a deny, and that it covers both markers. The rest stays.
    - For `.claude/claude-config-identity`, in place of the sentence naming the stow reminder alone, the paragraph says that removing the marker turns off each reader the file's own comment lists. `/memory-store-audit` Step 4 reads the marker at HEAD, so only a committed removal turns Step 4 off. The removal is also the human's decision (row 52).
  - The section "For fork contributors":
    - Forks inherit claude-config's committed markers, so both hooks run in a fork whatever its name, with the same `claude/.claude/hooks/tests/` exclusion.
    - A checkout of a commit that predates the marker is unscanned until it is rebased.
    - A fork that contributes back keeps the markers. The fork section points to Opt out for removing either one.
    - Delete the origin-URL sentences and the "marker is no substitute" sentence. Keep the closing sentences on a fork user's own `<config-dir>/private-projects.md` and `install-dev.sh`.
- `docs/hooks.md`:
  - :140: the hook runs in any repo that commits `.claude/private-projects-optin` at its toplevel, as claude-config and its forks do.
  - :147: replace "scoped to the `claude-config` repo" with "scoped to a repo that commits `.claude/claude-config-identity` at its toplevel, as claude-config and its forks do".
- `docs/security-hardening.md:548`: the scans run where the repo commits `.claude/private-projects-optin`, as claude-config does.
- `README.md` § "Private-project redaction": the hook runs in any repo that commits `.claude/private-projects-optin`, as claude-config and its forks do.
- `claude-skills/skills/review-pr/REFERENCES.md:713-716`: the policy short-circuits unless the clone commits `.claude/private-projects-optin`, as claude-config does.
- `CHANGELOG.md`: three merged lines stay as records (rows 53-54, `docs/hooks.md:310` precedent). They are the `/memory-store-audit` *remove*-verdict entry, which names `_lib_origin_names_claude_config`, and the repository-move entry's `memory-store-audit` line and "match either name" line. Two new `[Unreleased]` `Changed` entries go in.
  - The `/memory-store-audit` entry, directly after the *remove*-verdict entry:
    - Step 4 checks for `.claude/claude-config-identity` in the checked-out commit, not the origin URL. A checkout whose commit lacks it downgrades each filing and each migrate bound for the `claude-config` checkout to *keep*.
    - Step 4 does not confirm `.claude/private-projects-optin`, so a filing can pass Step 4 where the redaction scan is not armed (row 51).
    - A filing that passes still waits on Step 4's per-issue `AskUserQuestion`. A migrate waits on Step 3's own per-migrate `AskUserQuestion`, which shows the repo, the file and the exact text (rows 36, 51).
    - One sentence says the `memory-store-audit` line in the repository-move entry below records the origin check this entry replaces (row 54).
  - The hooks entry:
    - Both hooks are armed by files claude-config commits, not by the origin URL.
    - Every armed repo excludes content under `claude/.claude/hooks/tests/` from all three scans. The commit message is still scanned, so in claude-config a commit that stages only files there now has its message scanned.
    - Every armed repo gets the same deny text. The agent's only remedies are to reword or to stop and ask the human, and only the human extends `OSS_ALLOWLIST`.
    - `**Migration:**`, as sub-bullets:
      - No `./install.sh` re-run is needed.
      - A call the redaction hook gates that runs while the pull writes files can be denied once, with text saying the user re-runs `./install.sh`. Retry the call once the pull finishes, with no re-run (row 16).
      - Every stow user follows this pull order: `git fetch`, rebase or merge each in-flight branch onto `origin/main`, then pull the main checkout. A worktree whose tree still lacks the markers gets neither hook once the main checkout pulls.
      - Before that pull, find those worktrees with the listing in `docs/private-project-redaction.md` § "Opting in another repository". It checks `.claude/private-projects-optin` only. Both markers reach main in this change, so a worktree it lists lacks both. It also lists the main checkout until it pulls (row 60).
      - The main checkout's copy of that doc predates the pull, so read the listing before pulling with `git show origin/main:docs/private-project-redaction.md` after the fetch.
      - A fork whose origin URL names neither `claude-config` nor `workflow-gates` gets neither hook before its next sync and both after it. A fork owner removes either marker through the **Opt out.** paragraph of `docs/private-project-redaction.md` § "Opting in another repository".
      - A repository the old origin-URL substring match armed, and that carries no marker, is no longer covered by either hook. Committing `.claude/private-projects-optin` there re-arms the redaction hook, and committing `.claude/claude-config-identity` re-arms the stow reminder.

Reuse: `run_hook`, `run_hook_reason`, `bash_input`, the `git_repo`, `unrelated_remote_repo` and `private_projects_optin_repo` fixtures, `_stage_clean_file`, `assert_live_deny_control` and `commit_new_toplevel_dir`.

Dispatch: one `code-writer` dispatch covers every file above. The docs restate the scope rule the hooks encode, and one agent keeps the two consistent.
- If the harness refuses the dispatch's write of the identity marker under `.claude/`, the parent writes that file.
- `code-writer` cannot stage or commit.
- The staged `memory-store-audit/SKILL.md` and `test_memory_skill_and_global_instructions.py` still carry the superseded `test -f <toplevel>/.claude/claude-config-identity && echo identity-ok` form, and the test hard-codes the marker path. The dispatch replaces both with the fixed command and with row 55's tests built from `IDENTITY_MARKER_RELATIVE_PATH`, rather than patching the old form.
- Both markers are already tracked at this branch's HEAD, so no `git add -f` remains. The parent stages the identity marker's content change with the other edited paths, runs Verification 3, 6, 10, 11 and 13, and commits.
- In Verification 3, the parent confirms that the `IDENTITY_MARKER_RELATIVE_PATH` seed fails against the replaced skill test before reverting the seed.

Diff measurement behind the line below:
- The measured figure is 1,832 changed lines: 1,071 insertions and 725 deletions in `git diff --shortstat origin/main...HEAD`, plus 9 insertions and 27 deletions staged.
- It counts the plan file, which `plan-it/SKILL.md` Step 5 leaves out of the line. This revision did not measure the plan file's share, which `git diff --shortstat origin/main...HEAD -- . ':!.claude/plans/'` would give for the committed part.
- Deletions are most of the test-file total.
- The third revision's additions fall outside the measurement, because this worktree holds neither new skill test nor the `docs/memory-audit-nudge.md` sentence. They are two skill tests and the doc, changelog and skill edits, about 40 lines.
- This revision's edits also fall outside it. They are about 25 deleted lines for `test_test_dir_pathspec_exclusion_allow_path_locked_in` and a few lines of doc, changelog and comment wording.
- Row 57's acceptance covers about 1,830 changed lines, the figure the engineer saw. It covers neither revision's additions.

Projected diff: about 1,900 changed lines with the plan file counted, and fewer by the plan file's committed lines without it.

## Verification

1. Focused loop: `scripts/venv-run.sh pytest claude/.claude/hooks/tests/test_deny_private_project_refs.py claude/.claude/hooks/tests/test_require_stow_reminder.py claude/.claude/hooks/tests/test_lib_gh.py claude/.claude/hooks/tests/test_shell_lib_function_liveness.py claude/.claude/hooks/tests/test_hook_alignment.py claude/.claude/scripts/tests/test_select_tests.py claude-skills/skills/tests/test_memory_skill_and_global_instructions.py claude/.claude/tests/test_arming_marker_helper.py`.
2. The documented run: `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py`. The diff edits `select-tests.py`, a global trigger (`GLOBAL_TRIGGER_PATHS` in `select-tests.py`), so the script selects the full suite itself, which is case 1 in the repo CLAUDE.md.
3. The parent seeds each regression below, sees the named test fail, then reverts the seed:
   - Delete the stow reminder's marker test, and the origin-without-marker stow test fails.
   - In the stow reminder's marker test, replace `$REPO_ROOT` with `$CWD`, and the first linked-worktree stow test fails, as do `test_new_toplevel_entry_denied_when_hook_runs_from_a_repo_subdirectory` and `test_install_sh_change_denied_when_hook_runs_from_a_repo_subdirectory`.
   - Make the stow reminder's marker test also accept `.claude/private-projects-optin`, and `test_redaction_optin_marker_alone_does_not_arm_hook_and_identity_marker_does` fails.
   - Make the deny hook's scope test also accept `.claude/claude-config-identity`, and `test_identity_marker_alone_does_not_arm_gate_and_optin_marker_does` fails.
   - Rename `.claude/claude-config-identity`, and `test_repository_identity_marker_is_a_file` fails while `test_step_4_checks_the_claude_config_identity_marker` passes. Rename `.claude/private-projects-optin`, and `test_repository_optin_marker_is_a_file` fails.
   - Set the deny hook's pathspec to `':(top)'`, and `test_test_dir_changes_exempt_from_scan` fails.
   - Drop `top` from the exclude pathspec, leaving `':(exclude)claude/.claude/hooks/tests/**'`, and the new test-directory test's subdirectory allow case fails.
   - Revert the guard at :634 to `[ -n "$STAGED_DIFF" ]`, and that test's deny cases fail.
   - Drop `-c diff.relative=false` from the guard's second read, and that test's `diff.relative=true` deny case fails.
   - Replace "Rewrite" at :875 with the old stowed-path lead text, and the tracker-deny text test fails.
   - Delete the `OSS_ALLOWLIST` clause from `OPTIN_DENY_NOTE`, and `test_optin_marker_arms_whole_hook` fails on every row, its structural and blocklist rows included.
   - Drop the new `CROSS_DOMAIN_EXCEPTIONS` entry, and the marker selection test fails.
   - Change `IDENTITY_MARKER_RELATIVE_PATH` in `claude/.claude/tests/helpers.py` and leave the skill text alone, and `test_step_4_checks_the_claude_config_identity_marker` fails.
   - Delete Step 4's "If any check fails, or you cannot tell, downgrade the item to *keep* plus a report line" clause, and the new downgrade test fails.
   - Move the identity command from Step 4's sub-step 1 into sub-step 2, and the new downgrade test fails.
   - Delete the "What holds these gates" sentence that Step 4 does not confirm the opt-in marker, and the new consequence test fails.
4. Lint: `scripts/venv-run.sh ruff check claude/.claude/hooks/tests/ claude/.claude/scripts/ claude/.claude/tests/ claude-skills/skills/tests/`, then `scripts/list-shell-files.sh | xargs -0 scripts/venv-run.sh shellcheck`.
5. Residue checks:
   - `git grep -n -e _lib_origin_names_claude_config -e ORIGIN_SCOPE_STATUS -e TRACKER_REMEDY_LEAD -e STAGED_DIFF_PATHSPEC -e remove_lib_function -e copy_hooks_tree -e _OSS_ALLOWLIST_ADVICE -e 'claude-config pull request' -e HOOKS_SHARED_LIB_SH -e MEMORY_SKILL_TEST_PATH -e origin-check -- ':!.claude/plans/' ':!CHANGELOG.md'` prints nothing. `CHANGELOG.md` is excluded because its merged *remove*-verdict entry names the helper in a record this change keeps (rows 53-54).
   - `git grep -n -i 'origin url' -- docs/private-project-redaction.md docs/security-hardening.md README.md claude-skills/skills/review-pr/REFERENCES.md claude/.claude/hooks/deny-private-project-refs.sh claude/.claude/hooks/require-stow-reminder.sh` prints no line that scopes either hook.
   - `git grep -n -i -e 'neither claude-config' -e 'marker-conditional' -e 'claude-config checkout' -e 'origin url' -e 'scope check' -- claude/.claude/hooks/tests/test_deny_private_project_refs.py claude/.claude/hooks/tests/test_require_stow_reminder.py` prints no line that scopes either hook by origin or treats claude-config as a separate arm.
6. Live check of the branch's own hook in this worktree, once the markers are written. Write two tool-input JSON files outside the repo, shaped like `bash_input` in `claude/.claude/tests/helpers.py`. Feed each to `claude/.claude/hooks/deny-private-project-refs.sh` on stdin from the worktree root, because the stowed hook stays main's until the main checkout pulls:
   - `gh pr create` with a title holding one of the synthetic tracker tokens listed in the deny test module's docstring. The output is a deny that names the token and `.claude/private-projects-optin`, so the committed marker arms the hook in a linked worktree.
   - `git commit -m` with a clean message, run while this change is staged, including the edited tests' synthetic tokens under `claude/.claude/hooks/tests/`. The output is empty, which means allow: the real tree's fixture directory is excluded while the hook is armed. An unexpected deny names the staged content to fix.
7. Both markers are already tracked at this branch's HEAD, so a tracked-file check passes before the commit too. Only the identity marker's content changes. After the commit, `git show HEAD:.claude/claude-config-identity` prints exactly the three lines Critical files gives, and `git status --porcelain -- .claude/claude-config-identity .claude/private-projects-optin` prints nothing.
8. The engineer chose "Drop the sentence (Recommended)", so the `CHANGELOG.md` entry carries no sentence on a pre-existing copy of a marker path. No scratch-repository check of row 40 is scheduled, and row 40 stays `[unverified]`.
9. The PR body states:
   - The pull order as a step for every stow user, as the `CHANGELOG.md` entry gives it, with a pointer to the listing in `docs/private-project-redaction.md`. Until a worktree is rebased, it gets neither hook once the main checkout pulls (rows 7, 29, 59, 60).
     - The main checkout has that doc only after the pull, so before pulling, read the listing with `git show origin/main:docs/private-project-redaction.md` after the fetch.
   - Accepted, by the engineer: the checked-out tree alone arms or disarms both hooks in claude-config, the redaction gate by row 28 and the stow reminder by row 58. The shapes are these (rows 31, 59):
     - a working-tree deletion of a marker;
     - a branch or PR that deletes one, including an outside contributor's branch, the case row 59 names;
     - a checkout of a pre-marker commit;
     - a sparse checkout without `.claude/`.
   - Accepted under the `cooperative` tier, with no mechanism: row 32's shape.
   - A gated call during the pull can be denied once with the old hook's `./install.sh` text, and a retry after the pull needs no re-run (row 16).
   - Rollback: revert the whole PR, then pull. A partial revert can leave Step 4 naming the deleted helper (row 63).
   - The opt-in marker needed `git add -f` because this machine's `.git/info/exclude` lists it, and the engineer removes that line (row 6).
   - The `claude/.claude/hooks/tests/` exclusion now applies in every armed repo. All three scans, tracker-ID, structural and blocklist, skip that path's content, and the rationale is in rows 9-10, as `docs/hooks.md:20` and `:24-26` ask. The commit message is still scanned, so in claude-config a commit staging only files there now has its message scanned (rows 42-45).
   - In claude-config, the tracker deny no longer tells the agent to edit `OSS_ALLOWLIST`. In every armed repo, the agent rewords or stops and asks the human, and only the human extends the allowlist (rows 33-34).
   - A repository the old origin-URL substring match armed, and that carries no marker, is no longer covered by the redaction hook or the stow reminder. Committing `.claude/private-projects-optin` re-arms the first, and `.claude/claude-config-identity` re-arms the second (row 46).
   - The engineer's keep of working-tree-only arming, with no arming from the checked-out commit's tree (row 47).
   - `/memory-store-audit` Step 4 now checks the identity marker, a deliverable the Ask does not name, by the engineer's "Check the identity marker (Recommended)", and checks that marker alone, by "Identity marker alone" (rows 49-50).
   - Passing Step 4 no longer implies that the redaction scan is armed. A checkout can hold the identity marker without `.claude/private-projects-optin`. Another repo holding the identity file passes too. The per-issue `AskUserQuestion` still shows the target repo and the login, and an absent identity marker only downgrades to *keep* (row 51).
   - Step 4 reads the identity marker at HEAD with a fixed command, while both hooks read the working tree (rows 62, 64).
   - The merged `/memory-store-audit` *remove*-verdict entry in `CHANGELOG.md` stays as it is, by the engineer's "Keep the record (Recommended)". The repository-move entry's `memory-store-audit` line stays as a record, which the skill's new entry points at (rows 53-54).
   - The shared marker helper in `claude/.claude/tests/helpers.py` and its contract test, kept in scope by the engineer's "Accept both, one more pass (Recommended)" (row 58).
   - `test_deny_private_project_refs.py` has pre-existing `ruff format` drift that also fails at the merge base.
   - This branch merges before #1560, whose owner rebases, cuts down or closes it (row 35).
10. Before the main checkout pulls, the parent runs the listing once from this worktree, copied as written in `docs/private-project-redaction.md`. The output leaves out this worktree, which holds the marker, and includes the main checkout, which lacks it. The output stays local.
11. Before committing, `git show :claude-skills/skills/memory-store-audit/SKILL.md | awk 'END{print NR}'` prints at most 200.
12. After the commit, `git -C claude/.claude cat-file -e HEAD:.claude/claude-config-identity && echo identity-ok` prints `identity-ok`, so git resolves the `HEAD:` path from the toplevel and not from the cwd (row 62).
13. Executed check of Step 4's command, a Verification step with no new test file (rows 62, 64). In a scratch repository made with `mktemp -d`, outside this tree, the parent runs `git cat-file -e HEAD:.claude/claude-config-identity && echo identity-ok`, the command as Step 4's sub-step 1 gives it, in each state below:
    - Marker committed: prints `identity-ok` from the toplevel and from a subdirectory.
    - Marker untracked in the working tree, absent from HEAD: prints nothing.
    - Marker staged but not committed: prints nothing.
    - Marker absent: prints nothing.
    - Unborn HEAD, with the marker staged: prints nothing.

    If the harness denies git in the scratch repository, as it denied the platform reviewer's scratch-repo forms, the parent reports the denial and leaves this step unrun.

## Out of scope

- UUID and hex false positives from `_LIB_LONG_HEX_IDENTIFIER_REGEX`. No change cuts them without relaxing a gate tagged `cooperative, irreversible`, so any relief is a separate rule decision for the engineer.
- #1560's rebase, which follows this branch's merge (row 35). It meets conflicts in both hooks' scope blocks, `_lib.sh`, both hook test files, the docs and the add/add of `.claude/claude-config-identity`. The identity marker resolves in favor of this branch's content and readers, and any reconciliation keeps row 36's property.
- The rest of #1560's design: `_lib_repo_is_claude_config`, the origin test kept as a run rule, the opt-in-first ordering, the shared stop-and-ask note and the restore step. This branch removes the origin test that design builds on.
- Cutting #1560 down or closing it, which is its owner's call.
- `claude-skills/skills/error-mode-analysis/SKILL.md:109`, a file this branch does not edit. It says the hook re-checks a commit only when the destination repo is `claude-config` or commits `.claude/private-projects-optin`, and that "only when" still holds, because the hook now scans only where the marker is present.
- The three merged `CHANGELOG.md` lines that Critical files keeps: the `/memory-store-audit` *remove*-verdict entry, and the repository-move entry's `memory-store-audit` line and "match either name" line. They are preserved records of the origin-URL checks (rows 53-54), and the new entries record this change.
- A Step 4 check of `.claude/private-projects-optin`, alone or beside the identity marker. The engineer chose the identity marker alone (row 50), and row 51 states what passing Step 4 then no longer implies.
- Rules in `select-tests.py` for `.claude/worktree-required` and `.claude/ready-for-review-verification-cache-optin`. Both are unmapped today and unrelated to this change.
- A gate that denies a commit deleting either marker, and a default-branch-ref read of the marker. Rows 28 and 58 accept the deletion shapes, the contributor-branch shape included (row 59). The row 21 self-checks show a deletion of a committed marker in CI.
- A mechanism for row 32's shape. The redaction hook's `cooperative` tier waives shapes that need input a cooperative agent would not emit (`docs/hooks.md:13`).
- Removing the line from `.git/info/exclude`. It is the engineer's local action on a file outside the repository.
- The third plan review's findings that the architect's consult declined, which stay declined by the engineer's choice (row 64):
  - hardening the worktree listing;
  - rollback-window prose;
  - extra Verification 3 seeds;
  - restoring the identity marker's "never relax" sentence;
  - revisiting the redaction hook's tier line;
  - a tripwire on the identity marker's reader list.
