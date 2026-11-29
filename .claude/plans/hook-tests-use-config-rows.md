# Convert sentinel-only hook tests to config rows (PR 1a)

## Context

Goal: make the hook tests that turn a hook on or off only by touching a legacy sentinel file write a `claude-config.toml` row instead, so a later removal of the sentinel fallback leaves them testing the real switch.

Ask: "the right solution to that is to remove support for Sentinel files altogether" (engineer, this session, about the gap where hook tests never write a config row). This plan is PR 1a of that removal, a preparatory test conversion with no production change. The engineer started it by answering "sure" to my proposal to start a fresh worktree off `main` and run `/plan-it` for the hook-test conversion. The engineer chose the label "Split by area (Recommended)" for PR 1 scope, and asked me to "Ask fable" on where the shared row-writer helper lives.

Why now: the sentinel read tier in `_config.sh` and `_config.py` is to be removed (PR 3), and the engineer reversed the earlier design record that called the fallback permanent. A hook test that only touches the legacy file would then break or silently stop testing the real path. The reviewer of PR 1625 also flagged that today a hook that bypassed `_config_enabled` for a bare file check would keep these tests green.

Scope of this PR (1a): the hook tests under `claude/.claude/hooks/tests/` that set a key only through its legacy sentinel, except the round-2 pilot's sites, plus one shared row-writer helper usable from both `claude/.claude/hooks/tests/` and `claude/.claude/scripts/tests/`. The pilot's sites are left out as my call, because a retirement the engineer would like ("I’d like to retire the round2 pilot anyway") would delete any conversion of them. M7 records that the retirement is undecided. The `pr_cost`, `cost_ledger` and worktree-gate tests are PR 1b. The tests that pin the legacy fallback itself stay unchanged, because they belong to PR 3. The per-repo markers that are not key fallbacks stay.

Evidence from this session's discovery (agent reports, not yet re-verified here): a survey found about 25 sentinel-only test files across both suites. Four local row writers exist (`test_config_lib.py:91`, `test_nudge_memory_store_audit.py:121`, `test_autonomous_shipping_grant_boundary.py:59`, `test_bootstrap_project_plugins.py:139`), plus inline writes in other files. The row grammar is plain `key = value` with no sections (`_config.sh:247-296`). `pyproject.toml:18` puts `claude/.claude/tests` on `pythonpath` for both suites, and `helpers.py` sits at its size ceiling.

## Approach

In nine hook-test files, every legacy-file write that sets a key as test setup becomes the equivalent `claude-config.toml` row. The PR adds four things:
- A new module at the engineer's chosen home, `claude/.claude/tests/config_rows.py`, whose `append_config_rows` writes each row, and a one-test file that pins that it appends.
- Four `legacy_file` arms on converted tests, so `consume_durable_continuity`, `error_mode_nudge`, `handoff_nudge` and the machine-wide `session_title_from_branch` keep a hook-level test that creates the legacy file by literal name until PR 3. `permission_prompt_tracking` and `round_consult_gate` keep lib-level tests of the resolved outcome instead (M14).
- A new `select-tests.py` row, pinned by a test, that makes a change to the module select the hooks and scripts test directories.
- An importer scan, which the engineer added to this PR, that fails when a test imports a non-test `claude/.claude/tests/` module from a tree that the module's change does not select.

Four kinds of site stay: tests that pin the legacy tier, sentinel tests whose row twin already sits in the same file, mentions that write nothing, and every round-2 pilot site. The pilot sites stay on this plan's recommendation to the engineer (M7).

Alternatives weighed for the helper's home, which the engineer chose (row 29):
- **`claude/.claude/hooks/tests/_config_rows.py`**, this plan's earlier choice. Its one advantage was that the existing hooks domain rule already selects every PR 1a caller, so PR 1a would have needed no `select-tests.py` edit and no full-suite run (rows 8, 40). Set aside because the engineer selected the `claude/.claude/tests/` home (row 29). The engineer kept it after a question that named that cost (rows 47, 48).
- **`helpers.py`.** Set aside. As a global trigger it would need no selection rule. But one added line fails its exact ceiling, and the row's own reason sends a helper used by one test tree to that tree's local module (row 11).
- **Import `_write_state_file` from `test_config_lib.py`.** Set aside: it is a `_`-private function in a test module reserved for PR 3 (row 26), and nine converted test modules would then import a test module.
- **`_lib_sh_helpers.py`.** Set aside: it is scoped to `_lib.sh`, and a row writer has nothing to do with `_lib.sh`.
- **`config-set.sh` per write.** Set aside as heavier: a subprocess per write, and by the survey's report it rejects the malformed row one folded call site needs (rows 6, 7).

Alternatives weighed for the selection rule:
- **A `SUPPLEMENTARY_RULES` row beside `code_file_size.py`'s (`select-tests.py:1117-1118`).** Set aside:
  - That table exists to add targets without marking a path matched (row 9b).
  - 11 of the 12 rows that encode a test's import of a module sit in `CROSS_DOMAIN_EXCEPTIONS` (row 9b).
  - For this path the two tables act alike in `main`, because the `claude/.claude/tests` domain rule already matches it (row 8).
  - Only a `CROSS_DOMAIN_EXCEPTIONS` row shows in `select_pytest_targets`, which the rule tests call directly (row 9b).
  - What still mirrors `code_file_size.py`'s row: the constant, the fidelity entry and the test (row 10).
- **An enumerated importer set as the target, like `HOOKS_TESTS_IMPORTING_CONFIG`.** Set aside. M13's scan would fail on a missing entry for a `test_*.py` file that imports the module directly. But it reads no `conftest.py` and follows no import through another module (M13), and PR 1b's conversion of `hooks/tests/conftest.py`'s fixture would add an importer of that shape. Every hooks test and two scripts tests would then reach the module through that file, one of the two through another hooks test module (row 67b). An enumerated set would need a hand entry for each, and the scan would pass with any entry missing. Whole-tree targets cover them with no entry. The cost is over-selection on a change to `config_rows.py`: today it selects every scripts test, though none imports the module, and every hooks test outside the nine that do (row 67a). The file already accepts over-selection for the same kind of gap and calls it the safe direction (row 9c).
- **Target `HOOKS_TESTS_DIR` alone, this plan's earlier choice.** Set aside. M13's scan would report a PR 1b scripts `test_*.py` file that imports the module. It would not report `test_transcript_review_ledger.py` or `test_review_ledger_lib.py`, which reach the module through `hooks/tests/conftest.py` once PR 1b converts that file's fixture, the second through `hooks/tests/test_review_ledger_script.py` (row 67b). Naming both trees now covers both with no PR 1b edit. Until PR 1b it over-selects the scripts tests on a change to the module, since none imports it today (row 67a). That is the safe direction (row 9c).
- **`GLOBAL_TRIGGER_PATHS` membership, as `helpers.py` has.** Set aside: it would run the full suite on every change to a module that ten test files import.

Alternatives weighed for the importer scan, which the engineer added (row 43):
- **List only `config_rows.py` and `code_file_size.py`, the two modules the question named (row 44).** Set aside: each later module would then need a hand edit whose omission no test catches, the shape the enumerated-importer alternative above sets aside (row 9c). A glob over the directory picks up a later module with no edit, and a liveness test still pins those two (M13).
- **A wider corpus than `_test_corpus`, such as an `rglob("*.py")` from the repo root.** Set aside: `_test_corpus` is the corpus the file's read-completeness scan (`test_select_tests.py:398`) and validator importer scan (`:476`) already read. Its globs already reach the `claude-skills/` and `plugins/` test trees (row 41a). An `rglob` would also walk directories that pytest's `norecursedirs` excludes, `worktrees` and `evals/fixtures` among them (`pyproject.toml:38-43`). Out of scope lists the gaps that remain.
- **Follow one hop through another test module, as the validator scan's importer helper does.** Set aside: that helper hard-codes the validator's basename (row 41b), so this scan would need its own copy of the hop logic in a `split pending` file. The scan's `# Gaps:` list names the transitive gap instead (M13).
- **A separate non-vacuity test, as at `:2137-2146`.** Set aside: the same assertion inside the scan fails the same way, as `:478-485`'s liveness checks do, in fewer lines.
- **A permanent seeded-importer case for the whole scan.** Set aside: a case fed a seeded source would bypass `_test_corpus`, so it would still pass if a corpus glob dropped a tree. The part it would still guard, the coverage comparison, is `_importers_outside_selection`, which has its own permanent three-case seeded test (row 68a). Verification steps 4 and 5 each run the whole failure path once, from corpus files, and M13 says what each shows.

Alternatives weighed for the pilot sites:
- **Convert them here, by moving `enable_round2_pilot` beside the writer, as the second consult proposed (row 35), or by rewriting its body in `helpers.py`.** Set aside on this plan's recommendation (M7): a retirement of the pilot would delete that work, and the engineer did not select the label that kept it (rows 33, 34).

Alternatives weighed for the stay rule:
- **Convert the twins too.** Set aside: a converted twin is a copy of the row test beside it (row 17), and PR 3 deletes every sentinel test anyway.
- **Delete the twins now.** Set aside: the legacy tier still ships to every stow consumer until PR 3 (G1). Each twin is one of its key's hook-level tests that create the legacy file by literal name (row 54b), the coverage M14 keeps for every converted key.

Alternatives weighed for the legacy-filename tests, which the engineer kept (row 49):
- **One shared parametrized test across the keys.** Set aside: each hook's run needs its own file's setup, such as the session-title file's `feature_clone` fixture and `_title` helper (row 55d). A shared test would import four test modules, the shape set aside above for `_write_state_file`, or copy their setup, which `CLAUDE.md`'s single-source rule calls a defect (row 38).
- **Leave one site per key unconverted.** Set aside: that site's scenario would then have no row test, so PR 3 would have to convert it rather than delete it.
- **A standalone legacy test per key.** Set aside: it would copy the body of the row test beside it, the copy row 17 gives as the reason not to convert twins. A `legacy_file` arm shares that body.
- **Hook-level arms for `permission_prompt_tracking` and `round_consult_gate` too.** Set aside: lib-level tests already create both legacy files by literal name and read them through the hooks' own `_lib.sh` and `config-keys.psv` (row 53). Those are the functions both hooks call (row 1), and those tests stay for PR 3 (row 26).

Alternatives weighed for the append test:
- **Drop the claim that a second call keeps the first row.** Set aside: the choice to append rather than overwrite would then have no stated reason. A regression to overwrite would also go unseen wherever the dropped row's test asserts the default outcome, the root's failure class (root).

### Assumption ledger

**Root:** A hook test that switches its key only by touching the key's legacy file passes whether the hook reads the key through `_config_enabled` or through a bare file check. Once PR 3 removes the legacy read tier, such a test either fails or, where it asserts the default outcome, passes whatever the hook does.

**Givens:**
- G1. The legacy read tier in `_config.sh` and `_config.py`, and every `legacy-filename` in `config-keys.psv`, ship unchanged through this PR, so a sentinel still works today. Reason: removing the tier changes what every stow consumer's hooks read, and that is PR 3's decision, outside this plan (row 26).
- G2. Every `code-file-size-exceptions.toml` ceiling must equal its file's exact line count (row 11). Reason: the size check and its design record own that rule repo-wide, so this plan only writes the counts the check prints.

**Mechanisms:**
- **M1.** The one row writer lives in a new plain module, `claude/.claude/tests/config_rows.py`, the engineer's selected home. Hooks tests import it as a top-level name, `from config_rows import append_config_rows`, placed where ruff's import sorting puts it. The directory stays unpackaged, as `.claude/rules/test-tree-packaging.md` requires. The engineer chose only the path, so this plan still decides the function's name and signature (M2). The new module takes nothing out of `helpers.py`, so it leaves alone the decomposition that the `helpers.py` row's reason says #1015 declines.

  anchors: row13, row28, row29, row30, row37
- **M2.** `append_config_rows(config_dir: Path, rows: str) -> Path` does four things:
  - It appends `rows` verbatim to `config_dir / "claude-config.toml"`.
  - It creates the directory and the file when absent.
  - It returns the file's path.
  - It skips validation, because a folded call site writes a malformed row on purpose (row 6).

  It appends rather than overwrites for two reasons:
  - At every PR 1a site, appending acts as an overwrite would, because each call is the first row write into its file or repeats the row already there (rows 5a, 5c, 20).
  - A second call for another key cannot drop the first. `test_config_rows.py` asserts that with two keys in one new config dir (row 62). A later conversion of `test_require_architect_consult.py:678-679`, if the pilot is converted rather than retired, needs it (row 5b).

  A repeated row is harmless, because the last duplicate wins (row 3). The case that first called for appending, `:678-679`, no longer arises in this PR, because `:678`'s pilot touch stays (M7). The name says it appends, so the first consult's `write_config_rows` is set aside, as the second consult also advised (rows 25, 35).

  anchors: root, row3, row4, row5a, row5b, row5c, row6, row20, row25, row35, row62
- **M3.** `select-tests.py` gains a `CONFIG_ROWS_MODULE` path constant and a `CROSS_DOMAIN_EXCEPTIONS` row that maps it to `HOOKS_TESTS_DIR` and `SCRIPTS_TESTS_DIR`.
  - Without the row, a change to the module alone selects only `claude/.claude/tests` and the ticket-reference test, though nine hooks test files import it (row 8).
  - The row names the two test trees the module serves, not its importers, so PR 1b's scripts-test importers need no further edit (row 9c). The trees also cover the tests that reach the module through `hooks/tests/conftest.py`, which M13's scan cannot see (row 67b).
  - Until PR 1b, the row over-selects the scripts tests on a change to the module, which is the safe direction (row 9c).
  - The rationale goes in a comment on the constant, with a header pointer in `CURSOR_ADAPTER_DIR`'s form. No test requires either (row 36).
  - The constant's name follows the five `_MODULE` constants, not `code_file_size.py`'s one `_MODULE_PATH` constant (row 9d).
  - The constant sits beside `SKILL_AUXILIARY_FILES_MODULE` and `TIMING_SPLIT_MODULE`, whose rows also encode a by-name import (row 9d). There it stays out of the hand-enumerated import declarations, whose header governs importer lists this row does not have (row 9c).

  anchors: row8, row9c, row9d, row10, row35, row36, row67a, row67b
- **M4.** `test_select_tests.py` pins the row the way it pins `code_file_size.py`'s. The constant joins `_EXACT_MATCH_LITERAL_PATH_CONSTANTS`, whose on-disk check catches a path that drifts. No test requires the entry, but the list's own comment defines its members as every constant behind an exact-match predicate (row 36). One test asserts a scoped selection that holds both directories, so deleting the row or either target fails it. No existing scan needs an entry. `TestCrossDomainReadCompleteness` reads only path constants in `test_*.py` files, and `_KNOWN_CROSS_DOMAIN_READS` takes only SKILL.md and settings reads. Both directory targets already exist, and `config_rows` is no hooks test's same-directory sibling.

  anchors: row10, row13, row36
- **M5.** Every converted site follows these rules:
  - It writes its row into the same config dir the legacy file sat in.
  - The value follows the key's legacy polarity: `= false` for a presence-disables key, `= true` for a presence-enables key.
  - A `mkdir` that existed only so the legacy file could be created goes, because the helper creates the directory.
    - Where a `legacy_file` arm still needs the directory, its `mkdir` stays (M14).

  `test_track_permission_prompts.py`'s 18 tests convert under the same rules.

  anchors: root, row1, row2, row3, row4, row15, row18, row31, row55b
- **M6.** Three kinds of site stay unchanged for PR 3: legacy-tier pins, legacy-path twins and mentions that write nothing. Out of scope lists each one. The twins and pins also keep a hook-level test that creates the legacy file by literal name for three converted keys: `commit_stall_block`, `memory_audit_nudge` and `authorization_boundary_restore` (row 54b). M14 covers the other six converted keys.

  anchors: row16, row17, row26, row54b
- **M7.** No round-2 pilot site changes, on this plan's recommendation to the engineer rather than their decision.
  - `enable_round2_pilot` stays in `helpers.py`, so neither `helpers.py` nor its ceiling row changes.
  - `test_lib_reviewer_round_state.py` and `test_log_reviewer_round.py` are not edited.
  - In `test_require_architect_consult.py`, only the `round_consult_gate` sites (`:197`, `:251`, `:679`) convert.

  The engineer would like to retire the pilot but has not decided the retirement (row 33). Converting these sites is work a retirement would delete. The engineer did not select the label that kept the pilot's move in PR 1a (row 34). Out of scope states what PR 3 then depends on.

  anchors: root, row14, row33, row34
- **M8.** `test_nudge_memory_store_audit.py`'s local `_write_state_toml` folds into `append_config_rows`, because this PR edits that file and would otherwise leave two writers for one file side by side. The other three local writers stay (Out of scope).

  anchors: row20, row32
- **M9.** At converted sites, a docstring, comment or identifier that the conversion makes false is reworded to name the row or the switch. That covers text that names the legacy file, says a sentinel or marker is present, or calls the helper an arming of one. Text that stays true is left alone, and so is all text in the tests that stay. Under that rule these names stay:
  - `test_sentinel_absent_is_no_op` (`test_track_permission_prompts.py:99`), since its test still runs with no legacy file and arms nothing.
  - `test_config_dir_kill_switch_disables` (`test_advance_past_commit_stall.py:480`) and `test_kill_switch_present_produces_no_output` (`test_restore_authorization_boundary_on_compact.py:152`), since a `false` row is still a kill switch.
  - `test_machine_global_kill_switch_at_home_does_not_suppress_when_config_dir_set` (`test_set_session_title_from_branch.py:485`), for the same reason.

  Holding renames to text the conversion falsifies keeps every reword checkable against a converted line.

  anchors: root, row15
- **M10.** The session writes each ceiling that `test_code_file_size.py` prints, after merging `origin/main` and rerunning the check, as the check's own message directs (Verification step 7). Projected rows:
  - `select-tests.py` grows from 1557 to 1563.
  - `test_select_tests.py` grows from 4396 to 4480, the count its row holds on this branch. The 84 lines are 86 added for the scan block (63), its two module-level helpers (14), the selection test (7), the list entry (1) and `import functools` (1), less two at the validator scan (row 70).
  - `test_nudge_handoff_near_context_cap.py` grows from 3740 to 3748, because its `legacy_file` arm adds eight decorator lines and keeps the `mkdir` at `:1740` (M14).
  - `test_nudge_memory_store_audit.py` shrinks below 1069.
  - `test_advance_past_commit_stall.py` is projected to stay at 1643, so its row stays unless the check prints it.

  The three growing files pass their `split pending` ceilings, so the check also prints its three remedies in order. The third applies to each file: raise the ceiling and keep the verdict, seam and any issue. The first remedy, a new module or test file, fits none of them:
  - The `select-tests.py` lines must sit in the table `select_pytest_targets` reads.
  - In `test_select_tests.py`, the list entry must sit in its list. Moving the selection test and the importer scan to a new file would copy the module-loading preamble (`:40-44`), and the scan reaches six helpers this file defines, among them `_importers_outside_selection`, which the validator scan also calls (rows 41a, 41c, 68a).
  - The handoff file's arm parametrizes a test in that file, and a new file would copy its run and transcript helpers (row 55d).

  `CLAUDE.md`'s single-source rule calls such a copied setup step a defect (row 38). The second remedy is the pending split itself, a broader change than this one (Axis 4).

  anchors: row11, row12, row38, row41a, row41c, row55d, row68a, row70
- **M11.** The worktree-gate tests stay in PR 1b with the `pr_cost`, `cost_ledger` and `pr_cost_disclosure` scripts tests. `worktree_required` is the only key with union resolution and one of the four enforcement-critical keys. Its fixtures also live in `hooks/tests/conftest.py`, whose edit selects every scripts importer as well.

  anchors: row21, row22, row23
- **M12.** The change stays inside test code and test selection:
  - The diff touches `claude/.claude/hooks/tests/`, the new `claude/.claude/tests/config_rows.py` and `test_config_rows.py`, `claude/.claude/scripts/select-tests.py` with its test, and the root `code-file-size-exceptions.toml`.
  - No hook or setting changes.
  - `select-tests.py` is the one script that changes, and it is stowed with the rest of `claude/.claude/scripts/`.
  - The added row changes what `select-tests.py` selects only for a diff that touches this repository's `claude/.claude/tests/config_rows.py`.
  - `git pull` brings consumers the edited files, and nothing outside pytest imports the new module (row 28).
  - No doc lists the table's rows, so none needs an edit (row 42).

  anchors: row8, row28, row42
- **M13.** `test_select_tests.py` gains an importer scan in `TestSupplementaryTargets`, after the `code_file_size.py` selection test, which the engineer added to PR 1a (row 43). Its parts:
  - **Module set.** Every non-test `.py` file directly in `claude/.claude/tests/` outside `GLOBAL_TRIGGER_PATHS`, other than a `conftest.py`, globbed at collection (row 68b). That is `code_file_size.py` today, plus `config_rows.py` once this PR adds it (row 45a).
  - **Importers.** For each module, the `_test_corpus` files whose imports name it, found through `_imported_module_basenames`, which `_corpus_imported_module_basenames` runs once per file (rows 41a, 68b).
  - **Non-empty assertion.** The importer set is not empty, the assertion `:2144-2146` makes, placed inline as `:478-485` places its liveness checks (row 41b). A later non-test module there with no test importer fails it, unless a same-named import stands in (row 68d).
  - **Coverage assertion.** The module's selection, with `SUPPLEMENTARY_RULES` applied, covers every importer, checked through `_importers_outside_selection`. That helper wraps `_selection_covers`, and the validator scan calls it too (rows 41b, 41c, 68a).
  - **Seeded test.** A three-case parametrized test pins `_importers_outside_selection` against seeded importers and targets (row 68a).
  - **Liveness test.** A separate test asserts both modules sit in the globbed set, because pytest skips a parametrized test whose parameter set is empty instead of failing it (row 46).
  - **`# Gaps:` list.** It names what the scan cannot see, in the form the file already uses (row 41d). Out of scope lists its five gaps (row 68c).
  - **Module-set comment.** The comment line above `_RULE_SELECTED_CLAUDE_TESTS_MODULES` gives the reason the set leaves out a `conftest.py`: imports match by basename, so the scan cannot tell which `conftest.py` an import names, and any same-named import counts for a module. That names a sixth gap, the same-basename false match, which Out of scope lists after the five (rows 68b, 68d, 69).

  The scan sits in `TestSupplementaryTargets` because it calls that class's `_selection_with_supplements` (row 41c). The glob is this plan's choice, so a later module joins the scan with no edit. The question named only two modules (row 44). On the base the scan flags no importer (row 45c). After this PR, `config_rows.py`'s importers are the nine converted files under `HOOKS_TESTS_DIR`, which M3's row selects, and `test_config_rows.py` under `CLAUDE_TESTS_DIR`, which the domain rule selects (row 62). The seeded test pins only the comparison. Verification step 4 runs the whole failure path once from real corpus files: with M3's row deleted, the hooks importers fall outside `config_rows.py`'s selection. Step 5 shows what step 4 cannot: that the scan catches a newly added importer, in a tree neither module's selection reaches, for both modules. On this branch the scan's tests come to 62 lines, the seeded test included, plus two module-level helpers, against the about 20 that the option text named (rows 44, 68a, 68c).

  anchors: row9c, row41a, row41b, row41c, row41d, row43, row44, row45a, row45c, row46, row62, row68a, row68b, row68c, row68d, row69
- **M14.** Four converted tests gain a `legacy_file` arm that asserts the real hook outcome, so each of their keys keeps a hook-level test that creates its legacy file by literal name until PR 3 (row 49). Each of the four is parametrized over two writers with `ids=["config_row", "legacy_file"]`, the form `test_restore_authorization_boundary_on_compact.py` already uses (row 55a):
  - `test_kill_switch_disables_consumption` (`test_consume_durable_continuity_file_on_read.py:280`), for `.consume-durable-continuity-disabled`.
  - `test_at_threshold_fires_nudge` (`test_nudge_error_mode_analysis.py:191`), for `.error-mode-nudge-enabled`. Its `config_row` arm is `_enable_nudge` itself (row 55c).
  - `test_killswitch_suppresses` (`test_nudge_handoff_near_context_cap.py:1735`), for `.handoff-nudge-disabled`.
  - `test_machine_global_kill_switch` (`test_set_session_title_from_branch.py:438`), for the machine-wide `.session-title-disabled`.

  After the conversions, no other test spells those four names, except migration-script inputs for one of them (row 54a). The `config_row` arm keeps the row test, and the `legacy_file` id marks the arm PR 3 deletes. Each arm sits in a test whose directory already exists or is created before the switch is written (row 55b). `permission_prompt_tracking` and `round_consult_gate` gain no arm, because lib-level tests already spell their filenames and assert the resolved outcome of the `_lib.sh` functions their hooks call (rows 1, 53). The other three converted keys keep their twins and pins (M6). The question behind the engineer's answer named six keys (row 50).

  anchors: root, row1, row26, row49, row50, row53, row54a, row55a, row55b, row55c

**Rows:**
1. Every hook these tests drive reads its key through `_config_enabled`. The direct calls are `consume-durable-continuity-file-on-read.sh:109`, `set-session-title-from-branch.sh:87`, `nudge-handoff-near-context-cap.sh:429` and `:548`, `nudge-error-mode-analysis.sh:88`, `advance-past-commit-stall.sh:72`, `nudge-memory-store-audit.sh:78` and `restore-authorization-boundary-on-compact.sh:53`. The other two go through `_lib.sh`: `track-permission-prompts.sh:53` (`_lib.sh:3442-3444`) and `require-architect-consult.sh:79` (`_lib.sh:5518-5531`). `permission_prompt_tracking` and `error_mode_nudge` are presence-enables. `handoff_nudge`, `memory_audit_nudge`, `consume_durable_continuity`, `commit_stall_block`, `session_title_from_branch`, `round_consult_gate` and `authorization_boundary_restore` are presence-disables (`config-keys.psv:87-100`). [verified: Grep, reads]
2. `_config_resolve` reads the key's schema row first. It returns 3 or 4 before it reads the state file or the legacy file when `config-keys.psv` is missing, truncated or lacks the key (`_config.sh:862-890`). So the converted degraded-schema test (`test_nudge_memory_store_audit.py:227`) still asserts the fail direction with a row in place. [verified: read]
3. A row is one `key = value` line, with a bare `true`/`false` for a bool and no sections (`_config.sh:247-290`). A duplicate key row resolves last-wins in both readers (`_config.sh:321-322`, `_config.py:226`). [verified: reads]
4. The shared `isolated_home` fixture creates `home/.claude` and unsets `CLAUDE_CONFIG_DIR` (`hooks/tests/conftest.py:493-503`). `test_set_session_title_from_branch.py:56-60` shadows it with a fixture that creates only `home`. Several converted sites write into a `profile` dir that no fixture creates. [verified: reads]
5. Row writes into a shared config dir.
   - 5a. Repeat writes. `test_nudge_error_mode_analysis.py:100-101` re-arms the nudge on every `_run_hook` call, so a test that runs the hook twice writes its row twice. [verified: read]
   - 5b. Two keys in one dir. `test_require_architect_consult.py:678` touches the pilot's legacy file and `:679` the gate's, in one config dir. [verified: read]
   - 5c. No second row. No converted test writes a second row into a dir that already holds one. Five converted files name `claude-config.toml` nowhere, and `test_require_architect_consult.py` names it only in assertions (`:469`, `:500`). [verified: Grep, reads]
   - 5d. Existing row writes sit apart. Each remaining row write sits in a test with no converted site. `test_advance_past_commit_stall.py`'s converted test spans `:480-492`. `test_restore_authorization_boundary_on_compact.py`'s writes at `:264`, `:272` and `:299` sit apart from its converted tests at `:152-187` and `:305-309`. `test_nudge_memory_store_audit.py`'s converted test at `:227-256` writes no row. [verified: Grep, reads]
6. `test_nudge_memory_store_audit.py:316` writes the malformed `memory_audit_nudge = "false"` through `_write_state_toml`. [verified: read]
7. The discovery survey reports that `config-set.sh` rejects unknown keys and invalid values. I did not read `config-set.sh`. [unverified]
8. `select-tests.py:771` maps any path under `claude/.claude/hooks` to `claude/.claude/hooks/tests` (`:45-46`). `:780` maps a path under `claude/.claude/tests` to that directory alone, and `:1098` adds the ticket-reference test for a `.py` file under `claude/`. So a change to a new module there selects only those two, the under-selection the `GLOBAL_TRIGGER_PATHS` comment names for `helpers.py` (`:589-592`). `helpers.py`, `pyproject.toml` and `select-tests.py` itself force the full suite (`:596-600`). [verified: reads]
9. `select-tests.py`'s rows that encode an import.
   - 9a. Definition. `select-tests.py:40-42` defines a cross-domain exception as a source change outside a domain's own directory that still needs that domain's tests re-run. [verified: read]
   - 9b. The two tables. By my count 11 `CROSS_DOMAIN_EXCEPTIONS` rows encode a test's import of a module, directly or through another module (`:1002-1003`, `:1011-1026`, `:1037-1041`). `SUPPLEMENTARY_RULES` holds one such row, `code_file_size.py`'s (`:1117-1118`). Its header says a match there adds targets without marking the path matched (`:1109-1111`). `main` applies both tables (`:1503`), but `select_pytest_targets` reads only `DOMAIN_RULES` and `CROSS_DOMAIN_EXCEPTIONS` (`:1150-1157`). [verified: reads]
   - 9c. Unlisted importers. The hand-listed import declarations warn that their grep misses imports resolved through other `sys.path` entries (`:289-296`). Whole-directory targets already stand in for unlisted importers. `_cursor_identity_fixtures.py`'s row selects all of `SCRIPTS_TESTS_DIR` (`:1040-1041`), and `HOOK_HELPERS_RUN_BY_SCRIPTS_TESTS` selects it "so a later scripts test that runs the helper is covered too" (`:64-65`). The file justifies one over-selecting row "since over-selection is the safe direction" (`:847-849`). [verified: reads]
   - 9d. Naming and placement. Five module constants end in `_MODULE` (`:233`, `:236`, `:300`, `:305`, `:314`), and one ends in `_MODULE_PATH` (`:208`). `SKILL_AUXILIARY_FILES_MODULE` and `TIMING_SPLIT_MODULE` sit at `:232-237`, before the hand-enumerated block. Their rows sit at `:1011-1012`, the first selecting all of `SKILLS_TESTS_DIR`, and their header entries sit at `:806-809`. [verified: reads]
10. `test_select_tests.py` pins `code_file_size.py`'s row twice. `CODE_FILE_SIZE_MODULE_PATH` sits in `_EXACT_MATCH_LITERAL_PATH_CONSTANTS` (`:2600`), a list kept so that a constant drifting from its on-disk path fails (`:2544-2549`), through `test_every_exact_match_literal_path_constant_exists_on_disk` (`:2989-2991`). `test_size_check_module_path_gains_the_select_tests_test_and_the_size_check` asserts the row's targets (`:2839-2844`). `TestCrossDomainReadCompleteness` resolves only module-level path constants in `test_*.py` files (`:154-172`, `:396-413`), so an import needs no entry there, and a missing import rule fails nothing there. A directory target needs no `_FILE_TARGETS` entry (`:2953-2967`). The `claude/.claude/tests` selection cases end at `:1848`, inside `TestSelectPytestTargets` (`:550`), and the module-loading preamble sits at `:40-44`. [verified: reads]
11. `helpers.py`'s row is `ceiling = 4182`, verdict structural exception, with a reason ending "A helper used by one test tree goes in that tree's local module, not in helpers.py." (`code-file-size-exceptions.toml:478-481`). Ceilings are exact in both directions (`docs/design-decisions/code-file-line-limit.md:47-49`). The check prints three remedies in order: a new module or test file, a split along a named seam, then adding or raising the file's row with a seam or a reason (`claude/.claude/tests/code_file_size.py:415-418`). [verified: reads]
12. Five changed files have rows. `test_advance_past_commit_stall.py` is at 1643, `test_nudge_handoff_near_context_cap.py` at 3740 and `test_nudge_memory_store_audit.py` at 1069 (`code-file-size-exceptions.toml:53-54`, `:166-167`, `:176-177`). `select-tests.py` is at 1557, its last line (`select-tests.py:1557`), and `test_select_tests.py` is at 4396 (`code-file-size-exceptions.toml:256-259`, `:367-369`). Both select-tests rows carry the verdict `split pending` and `issue = 1603` (`:260`, `:371`). No other changed file has a row, and the other six converted files count 399 to 685 lines. At `test_advance_past_commit_stall.py:481-483`, the `mkdir` and the touch become one call while `config_dir` stays for `CLAUDE_CONFIG_DIR` (`:490`). With the import's one added line, that file's count is projected to stay at 1643. [verified: Grep, reads]
13. Hooks tests import `claude/.claude/tests` modules as top-level names. `pyproject.toml:18` lists that directory first in pytest's `pythonpath`, and `.claude/rules/test-tree-packaging.md` keeps it unpackaged so such names stay top-level. All nine converted files already import `helpers` that way, as at `test_require_architect_consult.py:10`. The bare-sibling scan flags only a same-directory module (`claude/.claude/tests/test_pytest_collection_config.py:540-545`), and `config_rows` is no hooks test's sibling. `pyproject.toml:5-6` selects ruff's `I` rule with no isort settings, and `test_select_tests.py:25-36` shows such modules sorted in one block with `pytest`, straight imports before `from` imports. I did not run ruff on the new import. [verified: reads, Grep]
14. Every round-2 pilot site sets its key through the legacy file. `enable_round2_pilot` touches `.round-consult-round2-pilot` (`helpers.py:2591-2597`), and it has 12 calls: 7 in `test_require_architect_consult.py`, 3 in `test_lib_reviewer_round_state.py` and 2 in `test_log_reviewer_round.py`. Inline touches sit at `test_require_architect_consult.py:548`, `:590`, `:609` and `:678`, and at `test_log_reviewer_round.py:355`, `:380` and `:405`. `test_lib_reviewer_round_state.py:440-473` pins the legacy tier itself and calls `:441` the "Legacy fallback arm". Those two files touch no other key's legacy file. `round_consult_round2_pilot` is presence-enables (`config-keys.psv:87-100`), and the round-state cap reads it (`_lib.sh:5242-5249`). [verified: Grep]
15. The survey missed one setup write. `test_track_permission_prompts.py:61-63` touches `SENTINEL_FILENAME = "track-permission-prompts"` (`:28`), the `permission_prompt_tracking` legacy file (`config-keys.psv:87`), from 18 tests. The file writes no row anywhere. The Context's scope sentence covers it, though the option description in row 23 does not name it. [verified: Grep]
16. These survey candidates are not setup writes. `test_require_architect_consult.py:467` and `:498`, and `test_advance_past_commit_stall.py:858`, assert that a deny reason omits the legacy name. `test_nudge_memory_store_audit.py:1057` is a `.gitignore` case. [verified: reads]
17. Three sentinel tests have a row twin in the same file, with the same config location and the same assertions: `test_advance_past_commit_stall.py:779` (twin `:805`), `test_nudge_memory_store_audit.py:184` (twin `:258`, which also proves the scan never runs) and `test_restore_authorization_boundary_on_compact.py:253` (twin `:261`). The `legacy_file` parameter at `test_restore_authorization_boundary_on_compact.py:273` pairs with the `config_row` parameter at `:272`. [verified: reads]
18. `test_restore_authorization_boundary_on_compact.py:172` and `test_set_session_title_from_branch.py:485` assert that a `$HOME/.claude` switch is ignored once `CLAUDE_CONFIG_DIR` is set. Both keys resolve `config-dir` (`config-keys.psv:97`, `:100`). With the legacy file inert after PR 3, both would pass whatever the hook did, so both convert. The survey called `:178` a legacy pin, but "legacy" in its docstring names the `$HOME/.claude` location, not the legacy file. [verified: reads]
19. `test_config_parser_parity.py:24-27` imports `_isolated_hooks_dir_with_truncated_key_row` and `_isolated_hooks_dir_with_union_resolution` from `test_config_lib`, not `_write_state_file`. [verified: read]
20. All four local writers overwrite. They are `_write_state_file` (`test_config_lib.py:91-94`), `_write_state_toml` (`test_nudge_memory_store_audit.py:121-124`), `_write_machine_config` (`test_autonomous_shipping_grant_boundary.py:59-60`) and the `write_config_toml` method (`test_bootstrap_project_plugins.py:139-142`). `_write_state_toml`'s four calls are each the first write in a fresh `tmp_path`, so appending there changes nothing. No conversion touches the last two files. [verified: reads, Grep]
21. `worktree_required` alone resolves `config-dir-or-home`, and it is one of the four enforcement-critical keys (`config-keys.psv:81-86`). `hooks/tests/conftest.py` is among the hooks-tree modules scripts tests import (`select-tests.py:322`). [verified: reads]
22. PR 1's scope splits by area. [engineer-verified: "Split by area (Recommended)"]
23. That option's description, which the dispatching session wrote: PR 1a converts the session-title, durable-continuity, error-mode-nudge, handoff-nudge, memory-audit, round-consult, restore-boundary and commit-stall hook tests plus the shared helper, and PR 1b converts the `pr_cost`, `cost_ledger` and worktree-gate tests. [unverified]
24. The engineer asked for a consult on the helper's home. [engineer-verified: "Ask fable"]
25. The consult recommended a new plain module in `claude/.claude/tests/`, suggested name `config_rows.py`, with a signature such as `write_config_rows(config_dir: Path, content: str) -> Path`. The dispatching session relayed it. This plan follows its home, which the engineer selected (row 29), and departs from its signature (M2). [unverified]
26. The dispatching session relayed these as the engineer's standing statements, not verbatim. The fallback is not permanent and is to be removed in a later PR 3. `test_config_lib.py`, `test_config_py.py`, `test_config_parser_parity.py`, `test_lib_config_gates.py`, `test_migrate_legacy_config.py`, `test_install_sh_machine_level_opt_ins.py`, `test_install_sh_sentinel_inventory.py` and `test_config_set.py` stay for PR 3. Per-repo markers that are not key fallbacks stay. [unverified]
27. `docs/design-decisions/sentinel-config-consolidation.md:23` records the legacy fallback as permanent, and `config-keys.psv:65-68` says the same. [verified: Grep]
28. No tracked file outside `.claude/plans/` names `config_rows`, and no file of that name exists in the checkout, so the new top-level module shadows nothing on pytest's `pythonpath`. No doc names any local writer. [verified: Grep, Glob]
29. The shared row writer lives at `claude/.claude/tests/config_rows.py`. [engineer-verified: "claude/.claude/tests/config_rows.py"]
30. The option text for that answer, which the dispatching session wrote, called it the Fable consult's recommendation and said it needs a `select-tests.py` rule and a test of it. [unverified]
31. `test_track_permission_prompts.py`'s conversion stays in PR 1a. [engineer-verified: "Convert test_track_permission_prompts.py"]
32. Folding `_write_state_toml` into the shared writer stays in PR 1a. [engineer-verified: "Fold _write_state_toml into the helper"]
33. The engineer would like to retire the round-2 pilot and was unsure whether that changes the plan. [engineer-verified: "I’d like to retire the round2 pilot anyway not sure if that changes your decision"]
34. The dispatching session relayed that the engineer did not select the label "Move enable_round2_pilot out of helpers.py". It was one option of a multi-select question whose text, which that session wrote, said the plan had three deliverables the Ask does not name. [unverified]
35. A second consult reviewed the design for this home, and the dispatching session relayed an excerpt of its report. The consult recommended a row that targets `HOOKS_TESTS_DIR` and `SCRIPTS_TESTS_DIR`, a selection test, a scan of importers, and moving `enable_round2_pilot` into `config_rows.py`. The dispatching session said not to follow the last, and to list the scan under Out of scope for the engineer's call. The engineer later added the scan (row 43). [unverified]
36. No test requires a rationale comment for a `CROSS_DOMAIN_EXCEPTIONS` row, and none requires `_EXACT_MATCH_LITERAL_PATH_CONSTANTS` to be complete. No test in `test_select_tests.py` reads `select-tests.py`'s comments. The `_cursor_identity_fixtures.py` row keeps its rationale inline (`select-tests.py:1040-1041`) and has no header entry. Only the on-disk check reads the list (`test_select_tests.py:2550`, `:2989-2991`). The list already omits `REPLAY_BENCH_ARMS_TEST_PATH`, which backs the `p ==` row at `select-tests.py:1007`. The list's comment opens "Every constant backing an exact-match predicate" (`test_select_tests.py:2544`). `_KNOWN_CROSS_DOMAIN_READS` takes only SKILL.md and settings.json path reads (`:2636-2638`). [verified: Grep, reads]
37. The `helpers.py` row's reason reads "#1015 declines decomposition until its data and mapping gates hold, and governs over #1396's proposal to decompose the file" (`code-file-size-exceptions.toml:481`). The repo's other mentions, at `docs/reports/2026-11-19-code-file-size-offenders/findings.md:70`, `:120` and `:122`, likewise treat #1015's gates as a recorded decision on `helpers.py`'s shape. I could not read issue #1015 itself, because I have no shell or network tool. [verified: Grep; issue unread]
38. For a file with a row, the size check prints `<path>: <count> lines, and its row holds <ceiling>. Write ceiling = <count>.` (`claude/.claude/tests/code_file_size.py:387`). Its message opens by saying to merge `origin/main` and rerun before writing any printed value (`:53-56`). It prints the remedies only when a file is over its ceiling or has no row, with no qualifier for a `split pending` row (`:407-420`). `CLAUDE.md`'s single-source rule says no named exception covers "a second test file's copy of a helper or of setup steps whose details its assertions do not depend on". [verified: reads]
39. `.github/workflows/tests.yml:43` caps each CI slice leg at `timeout-minutes: 30`. This plan has no measured duration for a full local run, so Verification step 8 states none. [verified: read]
40. `select-tests.py`'s changed-path set is every path changed on HEAD since its merge-base with `origin/main`, plus every dirty or untracked path (`select-tests.py:1216-1236`). `CLAUDE.md` names "`select-tests.py` itself selected the full suite for this diff" as the first of two legitimate full-suite cases. [verified: reads]
41. The importer scan reuses parts of `test_select_tests.py`.
   - 41a. Reused helpers. `_imported_module_basenames` returns the last segment of every imported module and name (`:182-193`). `_test_corpus` lists the `test_*.py` files of six test-tree globs, which take in the `claude-skills/` and `plugins/` test trees but not `evals/` (`:154-172`). `_selection_covers` checks a path against selected targets (`:175-179`). [verified: reads]
   - 41b. Existing scans. The non-vacuity assertion at `:2137-2146` keeps a scan from passing on an empty importer set. `TestSkillStructureValidatorSelection` already runs a scan of this shape: it reads `_test_corpus`'s sources (`:476`), asserts liveness members inline (`:478-485`) and fails on any importer `_selection_covers` misses (`:491-499`). Its importer helper follows one hop through another test module (`:196-210`) and hard-codes the validator's basename (`:204`). `_selection_covers` has a permanent seeded case (`:501-505`). [verified: reads]
   - 41c. Supplements and placement. `test_select_tests.py` imports `code_file_size` (`:25`), and only `SUPPLEMENTARY_RULES` adds `test_select_tests.py` to that module's selection (`select-tests.py:1117-1118`). So the scan must apply those rules, as `_selection_with_supplements` does (`test_select_tests.py:2776-2778`). That staticmethod belongs to `TestSupplementaryTargets` (`:2772`), whose `code_file_size.py` selection test spans `:2839-2844`, with a blank line before the next test at `:2846`. [verified: reads, Grep]
   - 41d. Gaps. The file's gap notes take a `# Gaps:` list form (`:199-203`, `:2102-2105`). A test outside the hooks, scripts and `claude/.claude/tests` trees that imported `config_rows` would go unselected by a change to the module. [verified: reads]
42. No markdown file lists a `CROSS_DOMAIN_EXCEPTIONS` row. The table's one markdown mention is a dated report's table of oversized files (`docs/reports/2026-11-19-code-file-size-offenders/findings.md:260`). [verified: Grep]
43. The importer scan is in PR 1a. [engineer-verified: "Add it"]
44. The dispatching session wrote both the question and that label's option text. The question asked whether PR 1a should add "a ~20-line test in test_select_tests.py that fails when any test imports claude/.claude/tests/config_rows.py (or code_file_size.py) from a directory the new selection rule doesn't cover". The option text read "Turns that gap into a failing test locally. Costs about 20 more lines and a matching ceiling raise in test_select_tests.py, which is already a split-pending file." So the two-module scope and the size of about 20 lines are that session's wording, not the engineer's. [unverified]
45. The scan's base state.
   - 45a. Module set. On the base, `claude/.claude/tests/` holds two non-test `.py` modules, `code_file_size.py` and `helpers.py`. `helpers.py` is a `GLOBAL_TRIGGER_PATHS` member (`select-tests.py:596-600`), so a change to it selects the full suite. [verified: Glob, reads]
   - 45b. Importers of `code_file_size`. Two files import it: `claude/.claude/tests/test_code_file_size.py` (`:17`, `:19`) and `test_select_tests.py` (`:25`). No other `.py` file names it except `select-tests.py`, through its path constant (`:208`). [verified: Grep, reads]
   - 45c. Base result. A change to `code_file_size.py` selects `CLAUDE_TESTS_DIR` (`select-tests.py:780`), which holds the first importer, and `SUPPLEMENTARY_RULES` adds `test_select_tests.py` (`:1118`). So the scan flags no importer on the base. [verified: reads]
   - 45d. Reach of each selection. Beyond those two rows and M3's new one, a change to either module selects only `CLAUDE_TESTS_DIR` and the ticket-reference test (row 8), because `_is_test_tree_packaging_change` takes only a `conftest.py`, an `__init__.py` or a path under the hooks or scripts test trees (`:707-713`). Neither module's selection reaches `claude-skills/skills/tests/`. [verified: reads]
46. pytest skips, rather than fails, a test whose parameter set is empty, unless the `empty_parameter_set_mark` ini option says otherwise (`_pytest/mark/structures.py:66-68` in the contributor venv's pytest). `pyproject.toml` does not set that option. It sets `line-length = 130` (`:2`). [verified: reads]
47. The engineer kept the helper's home after a question on its full-suite cost. [engineer-verified: "Keep claude/.claude/tests/config_rows.py (Recommended)"]
48. The dispatching session wrote that question. It reports that the question showed this home makes every local `select-tests.py` run on the branch a full suite, and that the home's `select-tests.py` rule and its test stay. [unverified]
49. Every converted key keeps one test that spells its legacy filename. [engineer-verified: "Keep one literal-filename test per key (Recommended)"]
50. The dispatching session wrote that question. Its text said converting every site removes the only hook-level test spelling the legacy filename for six keys: `consume_durable_continuity`, `error_mode_nudge`, `handoff_nudge`, machine-wide `session_title_from_branch`, `permission_prompt_tracking` and `round_consult_gate`. [unverified]
51. The guard on `append_config_rows` waits for PR 1b, so the helper stays unguarded in PR 1a. [engineer-verified: "Defer the guard to PR 1b (Recommended)"]
52. The dispatching session relayed the guard that question deferred: `append_config_rows` refuses a relative path, a target outside the pytest tmp root and a symlinked target, with one test per refusal, as a prerequisite of PR 1b. [unverified]
53. Two keys already have lib-level tests that spell their legacy filenames and read them through the hooks' own `_lib.sh`.
   - 53a. `test_lib_config_gates.py:516-520` touches `track-permission-prompts` at `$HOME/.claude` and asserts `_lib_permission_prompt_tracking_active` succeeds, and `:522-532` does the same at a `CLAUDE_CONFIG_DIR`. `:586-590` touches `.round-consult-gate-disabled` and asserts `_lib_round_consult_gate_disabled` succeeds. Both helpers source `_LIB_SH` (`:499-507`, `:569-577`), imported at `:19` from `_lib_sh_helpers.py:24`, which points it at the hooks' own `_lib.sh`. [verified: reads, Grep]
   - 53b. `test_config_lib.py`'s `TestLegacyPolarity` (`:621-630`) touches both filenames and reads each key through `_run`, which sources the same `_lib.sh` (`:34`, `:67-70`). `_config.sh` reads the `config-keys.psv` beside it (`_config.sh:115`). [verified: reads, Grep]
54. Literal legacy names in tests after the conversions.
   - 54a. `.consume-durable-continuity-disabled`, `.error-mode-nudge-enabled`, `.handoff-nudge-disabled` and the machine-wide `.session-title-disabled` appear in no `*.py` file except at the sites this PR converts and at `test_migrate_legacy_config.py:351` and `:980`. Those two lines use `.handoff-nudge-disabled` as input to the migration script, not to a hook. `test_install_sh_sentinel_inventory.py:246` names the per-repo `.claude/session-title-disabled`, a different file. [verified: Grep]
   - 54b. The stay sites spell the other three converted keys' legacy names: `.commit-stall-block-disabled` at `test_advance_past_commit_stall.py:780` and `:794`, `.memory-audit-nudge-disabled` at `test_nudge_memory_store_audit.py:188`, `:293` and `:305`, and `.authorization-boundary-disabled` at `test_restore_authorization_boundary_on_compact.py:256` and `:300`. [verified: Grep]
55. The `legacy_file` arms' setup.
   - 55a. Form. `test_restore_authorization_boundary_on_compact.py:269-276` parametrizes a test over two writer lambdas with `ids=["config_row", "legacy_file"]`. [verified: read]
   - 55b. Directories. The shared `isolated_home` creates `home/.claude` (row 4), which `test_consume_durable_continuity_file_on_read.py:280-286` relies on. `test_set_session_title_from_branch.py:439` and `test_nudge_handoff_near_context_cap.py:1740` create the dir their touch needs. `test_nudge_error_mode_analysis.py`'s `_prepare_home` creates `$HOME/.claude/scripts` with its parents (`:83-90`). `_run_hook` calls it on every run (`:99`) and calls `_enable_nudge` only when `enabled` is true (`:100-101`). [verified: reads]
   - 55c. Names. `_enable_nudge` is defined at `test_nudge_error_mode_analysis.py:130`, above the class at `:180`, so a decorator in the class can name it. All four files import pytest (`test_consume_durable_continuity_file_on_read.py:12`, `test_nudge_error_mode_analysis.py:31`, `test_nudge_handoff_near_context_cap.py:37`, `test_set_session_title_from_branch.py:21`). [verified: reads, Grep]
   - 55d. Local setup. The session-title file defines its own `feature_clone` fixture and `_title` helper (`:82`, `:96`). The consume file defines `_run_hook_raw` (`:72`). The handoff file defines `_record_totalling`, `_write_transcript`, `_run_hook`, `_base_payload` and `_log_path` (`:220`, `:225`, `:283`, `:300`, `:357`). [verified: Grep]
56. Verification step 3's passes and controls. I read the assertions of every test step 3 classifies.
   - 56a. Passes. Each test step 3 lists as passing, except `test_nudge_memory_store_audit.py:301`, asserts only the outcome its hook gives with no row. For the presence-enables keys that is silence, no log line, an untouched target, an exit code or a duration. At `test_nudge_memory_store_audit.py:227` and `:313` it is a fire, because `memory_audit_nudge` is presence-disables. None of the passes runs a context manager or helper that asserts a shim ran, as `assert_cap_engaged` does (`helpers.py:3455-3459`), which is why `test_nudge_error_mode_analysis.py:484` is on the fail list. [verified: reads, Grep]
   - 56b. The memory-audit exceptions. `:301` asserts silence, which is not `memory_audit_nudge`'s no-row outcome. It passes under the stub because its only row is a comment and it also touches the legacy file, which suppresses the nudge (`:298-299` on this branch), so it has no row control. `:313` writes a quoted `"false"`, while its control `:258` writes a bare `false`. `:227` passes under the stub and with either row value, because its corrupted schema row keeps the nudge enabled whatever the state file says (row 2). [verified: reads]
   - 56c. Controls. Every other control step 3 names writes the same row through the same writer into the same dir and asserts the switched outcome. `test_set_session_title_from_branch.py:485` and `test_restore_authorization_boundary_on_compact.py:172` carry their control in the same test. Before setting `CLAUDE_CONFIG_DIR`, each asserts that its `$HOME/.claude` row suppresses the output (`:498-500` and `:174-177` on this branch). With a resolvable config dir and an intact schema, both hooks stay enabled unless the key resolves disabled (`set-session-title-from-branch.sh:87`, `restore-authorization-boundary-on-compact.sh:53-60`). The session-title hook also exits on any other non-zero status, and the restore hook also skips its text on status 2. So that control fails with no row or a `true` row, and step 3 lists both tests as failing. [verified: reads, Grep]
57. The name `pr-cost-enabled` appears in nine files under `claude/.claude/scripts/tests/`, 65 times in all, and in `config-keys.psv:90`. [verified: Grep]
58. `select_pytest_targets` returns the reason `global-trigger` with the triggering paths when a changed path is a `GLOBAL_TRIGGER_PATHS` member (`select-tests.py:1161-1163`). `main` then prints `select-tests: running the full suite (global-trigger: <paths>)` to stderr (`:1515-1518`). A `git` failure instead prints a `falling back to the full suite` line, with the reason `git-unavailable` (`:1499-1501`). [verified: reads]
59. CI's test job runs whenever a changed path falls outside a deny-list of five root files (`.github/workflows/tests.yml:77-103`, deny-list at `:83`). It runs pytest on the four test roots (`:228`, `:233`) and never calls `select-tests.py`. [verified: reads, Grep]
60. `git diff` with no arguments shows nothing for a file never added to the index, such as the new `config_rows.py`. `git hash-object <path>` prints a file's blob hash without writing an object. I did not run either. [unverified]
61. `CLAUDE.md` says "Agents: run `select-tests.py`, not the full suite — including in `/ready-for-review`." [verified: read]
62. `claude/.claude/tests/` has no `__init__.py`, so the bare-sibling scan skips it (`claude/.claude/tests/test_pytest_collection_config.py:535-541`). `test_code_file_size.py` already imports its sibling `code_file_size` by a bare name (`:17`). A file there is selected by the `claude/.claude/tests` domain rule (row 8). The size check flags a file only past 1,000 lines without a row (`test_code_file_size.py:1`). [verified: reads]
63. The engineer kept the new file `claude/.claude/tests/test_config_rows.py`. [engineer-verified: "Keep test_config_rows.py (Recommended)"]
64. The dispatching session wrote that question. It said the file pins that a second write for another key keeps the first row, and that the alternative dropped the claim and the file. [unverified]
65. The engineer accepted lib-level legacy pins for `permission_prompt_tracking` and `round_consult_gate`, so those two keys get no new hook-level test. [engineer-verified: "Accept the lib-level pins for those two (Recommended)"]
66. The dispatching session wrote that question. It said the lib tests call the same `_lib.sh` functions as the hooks, and that a hook-level test for both would cost about 16 lines and a ceiling raise. [unverified]
67. `config_rows`'s importers on this branch.
   - 67a. Direct importers. Nine `claude/.claude/hooks/tests/test_*.py` files and `claude/.claude/tests/test_config_rows.py` import `config_rows`. No file under `claude/.claude/scripts/tests/` imports it, and `test_select_tests.py` names it only in two test names (`:1863`, `:2877`). [verified: Grep]
   - 67b. Reach through `hooks/tests/conftest.py`. `_test_corpus` lists only `test_*.py` files (row 41a), so M13's scan reads no `conftest.py`. That file's `user_marker_home` fixture writes the machine-level `worktree-required` legacy file (`hooks/tests/conftest.py:581-591`), one of the fixtures PR 1b converts (M11). pytest applies that conftest to every hooks test. Two scripts tests import it. `test_transcript_review_ledger.py:10` imports it directly as `hooks.tests.conftest`. `test_review_ledger_lib.py:43` imports `hooks.tests.test_review_ledger_script`, which imports `.conftest` at `:37`. `select-tests.py` already lists both hooks-tree links (`:326`, `:332`) and both scripts tests (`:403`, `:406`). No other hooks-tree module a scripts test imports imports that conftest. [verified: reads, Grep; pytest's conftest scoping not re-read in its docs]
68. The importer scan's shape on this branch, in `test_select_tests.py`.
   - 68a. Shared comparison. `:183-185` defines `_importers_outside_selection`, which returns the sorted importers that `_selection_covers` does not cover. The scan calls it (`:2900`), and so does the validator scan (`:508`). A three-case parametrized test pins it with seeded importers and targets (`:2902-2928`): it reports only the importer outside the targets, nothing when every importer is covered, and every importer when no target is selected. [verified: reads, Grep]
   - 68b. Importers and module set. The scan reads importers from `_corpus_imported_module_basenames` (`:202-208`), which runs `_imported_module_basenames` once on each `_test_corpus` file and caches the result. Its module set also leaves out a `conftest.py` (`:2873`), because the scan matches imports by basename and cannot tell which `conftest.py` an import names. `_imported_module_basenames` keeps only an import's last dotted segment (`:188-199`), and tests in other trees import a conftest module, as `:39` and `test_transcript_review_ledger.py:10` do. `claude/.claude/tests/` holds no `conftest.py` today. The comment line above the set (`:2868`) gives another reason today: that no test imports a `conftest.py`, so the scan would fail it. [verified: reads, Grep, Glob]
   - 68c. Gaps and size. The scan's `# Gaps:` list has five bullets (`:2883-2888`), and none of them names the same-basename false match (row 68d). Its tests span `:2867-2928`, 62 lines, the seeded test included. [verified: read]
   - 68d. Same-basename false match. `_imported_module_basenames` also keeps every name a `from ... import` statement imports (`:195-198`). So an unrelated module or imported name that shares a module's basename counts as that module's importer. Such an import in a covered tree satisfies both the non-empty assertion (`:2893`) and the coverage assertion (`:2900`). The list's second bullet says a module that only non-test modules import fails the scan (`:2885`), and such an import makes that false. No `.py` file names `config_rows` as a whole word except its ten importers and `select-tests.py`'s path constant, and row 45b covers `code_file_size`. [verified: reads, Grep]
69. The dispatching session relayed that the engineer chose to keep the scan's `# Gaps:` block as it stands, with no added bullet. It said a one-line comment above `_RULE_SELECTED_CLAUDE_TESTS_MODULES` replaces the one at `:2868`, keeping the line count, and says that imports match by basename, so the scan cannot tell which `conftest.py` an import names and any same-named import counts for a module. [unverified]
70. `test_select_tests.py`'s size on this branch. Its last line is `:4480`, and its row holds `ceiling = 4480` (`code-file-size-exceptions.toml:368`), 84 over the base's 4396 (row 12). The additions I counted come to 86:
   - the scan block from its leading blank line, `:2866-2928` (63);
   - the two module-level helpers with the two blank lines before each, `:181-185` and `:200-208` (14);
   - the selection test with its leading blank line, `:1862-1868` (7);
   - the list entry at `:2573` (1);
   - `import functools` at `:14` (1).

   A reviewer's diff count attributes the remaining two-line reduction to the validator scan's switch to `_importers_outside_selection` (`:508`). I did not read the base side of that edit. [verified: reads, Grep; the validator-scan attribution unverified]

## Critical files

Before the dispatch, while the tree holds only the untracked plan file, the session runs `git fetch origin main` and then `git merge origin/main`. Verification step 7.1 re-checks that merge.

One `code-writer` dispatch covers every file except `code-file-size-exceptions.toml`, in this order:
1. Create `config_rows.py` and `test_config_rows.py`.
2. Add the `select-tests.py` row and that row's test.
3. Convert the sites and add the four `legacy_file` arms.
4. Add the importer scan.

The dispatch runs Verification steps 1-6 and leaves every ceiling unwritten. The session runs steps 7 and 8 after the dispatch returns. Step 7 writes the ceilings after merging `origin/main`, and step 8 runs once. The work is one dispatch because every conversion applies one rule (M5, M6, M9), so split dispatches would each restate it and could apply it differently.

Line numbers below are the base's. Across the converted files:
- Every converted file gains `from config_rows import append_config_rows`, placed where ruff's import sorting puts it, in the block that holds `from helpers import` (row 13).
- `append_config_rows` replaces every converted legacy-file write below and `_write_state_toml`, and each `legacy_file` arm reuses its test's body (M14).
- `enable_round2_pilot` and its calls stay (M7).

New `claude/.claude/tests/config_rows.py`, 13 lines:

```python
"""claude-config.toml row writer, importable from every test tree through pytest's pythonpath."""
from __future__ import annotations

from pathlib import Path


def append_config_rows(config_dir: Path, rows: str) -> Path:
    """Append `rows` unvalidated, so a test can also write a malformed row."""
    config_dir.mkdir(parents=True, exist_ok=True)
    state_file = config_dir / "claude-config.toml"
    with state_file.open("a") as state:
        state.write(rows)
    return state_file
```

New `claude/.claude/tests/test_config_rows.py`, 10 lines (M2, row 62):

```python
from __future__ import annotations

from config_rows import append_config_rows


def test_a_second_call_for_another_key_keeps_the_first_row(tmp_path):
    config_dir = tmp_path / "profile"
    append_config_rows(config_dir, "handoff_nudge = false\n")
    state_file = append_config_rows(config_dir, "error_mode_nudge = true\n")
    assert state_file.read_text() == "handoff_nudge = false\nerror_mode_nudge = true\n"
```

`claude/.claude/scripts/select-tests.py`, 6 added lines:
- After the `TIMING_SPLIT_MODULE` block (`:235-237`) and its blank line, add these three lines and a blank line:

```python
# Imported by name by the tests that write claude-config.toml rows, an import path-constant scanning cannot see.
# Its row selects HOOKS_TESTS_DIR and SCRIPTS_TESTS_DIR whole, so a new importer in either needs no entry here.
CONFIG_ROWS_MODULE = "claude/.claude/tests/config_rows.py"
```

- In the `CROSS_DOMAIN_EXCEPTIONS` header, after the `TIMING_SPLIT_MODULE` entry (`:808-809`), add `# CONFIG_ROWS_MODULE: see that constant's own comment above.`, the form the `CURSOR_ADAPTER_DIR` entry uses (`:827`).
- After the `TIMING_SPLIT_MODULE` row (`:1012`), add `(lambda p: p == CONFIG_ROWS_MODULE, (HOOKS_TESTS_DIR, SCRIPTS_TESTS_DIR)),`.

`claude/.claude/scripts/tests/test_select_tests.py`:
- Add `_mod.CONFIG_ROWS_MODULE,` after `_mod.TIMING_SPLIT_MODULE,` (`:2552`).
- After `test_non_py_file_under_claude_tests_dir_is_domain_selected_alone` (`:1842-1848`), add a blank line and:

```python
    def test_config_rows_module_selects_the_hooks_and_scripts_test_dirs(self):
        result = _mod.select_pytest_targets([_mod.CONFIG_ROWS_MODULE])

        assert result.is_full_suite is False
        assert _mod.HOOKS_TESTS_DIR in result.target_paths
        assert _mod.SCRIPTS_TESTS_DIR in result.target_paths
```

- After `test_size_check_module_path_gains_the_select_tests_test_and_the_size_check` (`:2839-2844`), add a blank line and the importer scan with its seeded test. M13 and rows 68a-68d specify the scan, and the shipped test on this branch (`:2867-2928`) is its reference. Every line stays within the 130-column limit (row 46).
- The comment line above `_RULE_SELECTED_CLAUDE_TESTS_MODULES` (`:2868` on this branch) is replaced by one line saying that imports match by basename, so the scan cannot tell which `conftest.py` an import names and any same-named import counts for a module (rows 68b, 69). The line count stays, and the `# Gaps:` block stays as it is.
- At module level, add `_importers_outside_selection` after `_selection_covers` (`:175-179`), and `_corpus_imported_module_basenames` after `_imported_module_basenames` (`:182-193`) (rows 68a, 68b). The second is `functools.cache`-decorated, so `import functools` joins the standard-library imports.
- The validator scan's uncovered-importer check (`:491-499`) calls `_importers_outside_selection` (row 68a).

`claude/.claude/hooks/tests/test_require_architect_consult.py`:
- Replace the gate touches at `:197`, `:251` and `:679` with `append_config_rows(isolated_home / ".claude", "round_consult_gate = false\n")`.
- Rename `:190` and `:246` from `..._with_disable_sentinel_allows` to `..._with_gate_row_false_allows`.
- Rename `:673` to `test_gate_row_false_wins_even_with_pilot_sentinel_present`.
- Stays:
  - the docstrings at `:191-193`, `:247-248` and `:674-676`, since a `false` gate row is still the machine-wide kill switch they name;
  - every pilot site (M7): the `enable_round2_pilot` import at `:16` and its calls, the touches at `:548`, `:590`, `:609` and `:678`, and the pilot docstrings, the class docstring at `:537-541` included;
  - `:444`, `:467`, `:498` and `:556-561`.

`claude/.claude/hooks/tests/test_consume_durable_continuity_file_on_read.py`:
- `test_kill_switch_disables_consumption` (`:280`) gains its `legacy_file` arm (M14). Its first three lines (`:280-282`) become the block below, and `:283-286` stay:

```python
    @pytest.mark.parametrize(
        "disable_consumption",
        [
            lambda claude_dir: append_config_rows(claude_dir, "consume_durable_continuity = false\n"),
            lambda claude_dir: (claude_dir / ".consume-durable-continuity-disabled").touch(),
        ],
        ids=["config_row", "legacy_file"],
    )
    def test_kill_switch_disables_consumption(self, isolated_home, disable_consumption):
        install_resume_context_script(isolated_home)
        disable_consumption(isolated_home / ".claude")
```

- `:475` writes `consume_durable_continuity = false` into the same dir.

`claude/.claude/hooks/tests/test_set_session_title_from_branch.py`:
- `test_machine_global_kill_switch` (`:438-441`) becomes the block below, gaining its `legacy_file` arm (M14). `:439`'s `mkdir` stays, because the legacy arm needs the directory and this file's `isolated_home` creates only `home` (row 4):

```python
    @pytest.mark.parametrize(
        "disable_title",
        [
            lambda claude_dir: append_config_rows(claude_dir, "session_title_from_branch = false\n"),
            lambda claude_dir: (claude_dir / ".session-title-disabled").touch(),
        ],
        ids=["config_row", "legacy_file"],
    )
    def test_machine_global_kill_switch(self, feature_clone, isolated_home, disable_title):
        (isolated_home / ".claude").mkdir()
        disable_title(isolated_home / ".claude")
        assert _title(feature_clone, isolated_home) is None
```

- `:479-480` and `:490-491` each become one call writing `session_title_from_branch = false` into the same dir, dropping that dir's `mkdir`.
- `:485`'s test gains a control after its row write: with `CLAUDE_CONFIG_DIR` unset, it asserts that `_title` returns `None`, so the row is shown to suppress the title before the swap (row 56).
- Stays: the `mkdir` at `:493`, and the per-repo sites `:446`, `:460` and `:470`.

`claude/.claude/hooks/tests/test_nudge_handoff_near_context_cap.py`:
- `test_killswitch_suppresses` (`:1735`) gains its `legacy_file` arm (M14). Its first two lines (`:1735-1736`) become the block below. `:1737-1740` stay, because the legacy arm needs the directory, and `:1741` becomes `disable_nudge(claude_dir)`:

```python
    @pytest.mark.parametrize(
        "disable_nudge",
        [
            lambda claude_dir: append_config_rows(claude_dir, "handoff_nudge = false\n"),
            lambda claude_dir: (claude_dir / ".handoff-nudge-disabled").touch(),
        ],
        ids=["config_row", "legacy_file"],
    )
    def test_killswitch_suppresses(self, tmp_path, disable_nudge):
        """A `handoff_nudge = false` row or the legacy file suppresses the nudge and produces no log line."""
```

- `:2735-2736` becomes one call writing `handoff_nudge = false` into `config_dir`, dropping the `mkdir` at `:2735`.
- `:3470` and `:3651` write `handoff_nudge = false` into the same dir.
- Stays: the `mkdir` at `:3467`, since `_seed_session` needs it.

`claude/.claude/hooks/tests/test_nudge_error_mode_analysis.py`:
- `_enable_nudge`'s body (`:132-134`) becomes `append_config_rows(tmp_path / ".claude", "error_mode_nudge = true\n")`.
- `_prepare_config_dir`'s `:146` becomes `append_config_rows(config_dir, "error_mode_nudge = true\n")`.
- `test_at_threshold_fires_nudge` (`:191`) gains its `legacy_file` arm (M14). Its `config_row` arm is `_enable_nudge` itself, and the test arms before the run instead of through `_run_hook`'s default. `:191-196` become the block below, and `:197-205` stay:

```python
    @pytest.mark.parametrize(
        "enable_nudge",
        [_enable_nudge, lambda home: (home / ".claude" / ".error-mode-nudge-enabled").touch()],
        ids=["config_row", "legacy_file"],
    )
    def test_at_threshold_fires_nudge(self, tmp_path, enable_nudge):
        """Composite exactly at FRICTION_THRESHOLD fires: JSON emitted, marker
        created, log has 'nudged'."""
        transcript = tmp_path / "t.jsonl"
        _write_denial_transcript(transcript, FRICTION_THRESHOLD)
        _prepare_home(tmp_path)
        enable_nudge(tmp_path)
        result = _run_hook(_base_payload(transcript), tmp_path, enabled=False)
```

- Reword the module docstring at `:12-15`.
- Reword the docstrings at `:96-98`, `:131`, `:138-140` and `:309`, the last of which names the legacy file as the opt-in.

`claude/.claude/hooks/tests/test_advance_past_commit_stall.py`:
- `:482-483` becomes `append_config_rows(config_dir, "commit_stall_block = false\n")`.
- Stays: `:779-788`, `:791-802` and `:858`.

`claude/.claude/hooks/tests/test_nudge_memory_store_audit.py`:
- Delete `_write_state_toml` (`:121-124`).
- Call `append_config_rows(_config_dir(tmp_path), ...)` at `:262`, `:292`, `:304` and `:316`.
- `:240-241` becomes `append_config_rows(_config_dir(tmp_path), "memory_audit_nudge = false\n")`.
- `:230`'s "legacy kill-switch file" becomes that row.
- Stays: `:184-196`, `:293`, `:305` and `:1057`.

`claude/.claude/hooks/tests/test_restore_authorization_boundary_on_compact.py`:
- `:153-155`, `:161-163`, `:176-178` and `:306` write `authorization_boundary_restore = false` into the same dir.
- Drop the `mkdir` at `:154`, `:162` and `:177`.
- `:172`'s test gains a control after its row write: with `CLAUDE_CONFIG_DIR` unset, it runs the hook and asserts empty stdout, so the row is shown to suppress the boundary text before the swap (row 56).
- Stays: the `mkdir` at `:180`, and `:253-259`, `:273` and `:293-303`.

`claude/.claude/hooks/tests/test_track_permission_prompts.py`:
- Delete `SENTINEL_FILENAME` (`:28`).
- Rename `_enable_sentinel` to `_enable_tracking` at its definition and its 18 calls, with the body `append_config_rows(config_dir, "permission_prompt_tracking = true\n")`.
- Rename `:108` to `test_tracking_row_true_appends_log_line`.
- Reword the module docstring at `:5-6`, the section banner at `:96` and the docstrings at `:109`, `:124` and `:138`.
- Stays: `:99-106`.

`code-file-size-exceptions.toml`, written by the session in Verification step 7 (M10). Change nothing but the printed ceilings. With the lines above, the check is projected to print:
- `claude/.claude/scripts/select-tests.py: 1563 lines, and its row holds 1557. Write ceiling = 1563.`
- `claude/.claude/scripts/tests/test_select_tests.py: 4480 lines, and its row holds 4396. Write ceiling = 4480.`
- `claude/.claude/hooks/tests/test_nudge_handoff_near_context_cap.py: 3748 lines, and its row holds 3740. Write ceiling = 3748.`
- a count below the current ceiling for `test_nudge_memory_store_audit.py` (1069).
- the three remedies, in order. The third, raising the row, applies to all three growing files.

A printed count that differs from the projection wins. The `helpers.py` row stays at 4182 (row 11), and `test_advance_past_commit_stall.py`'s stays at 1643 unless the check prints it.

Projected diff: about 280 lines.

## Verification

1. `scripts/venv-run.sh ruff check claude/.claude/ claude-skills/ plugins/ evals/` passes, which also settles where `from config_rows import` sorts.
2. For fast feedback, run `scripts/venv-run.sh pytest` on the nine converted test files plus `claude/.claude/tests/test_config_rows.py`, `claude/.claude/tests/test_code_file_size.py`, `claude/.claude/tests/test_pytest_collection_config.py` and `claude/.claude/scripts/tests/test_select_tests.py`. Every test passes except the size test in `test_code_file_size.py`, which fails until step 7 writes the ceilings. Its failure prints each ceiling still to write. Compare those counts with the projections in Critical files, and write none of them yet.
3. Root check. Record the output of `git hash-object claude/.claude/tests/config_rows.py`. As a scratch edit, replace `state.write(rows)` in that file with `pass`, and rerun step 2's set. Each test below must fail or pass as listed, and every `legacy_file` arm (M14) passes, since it writes no row. On any mismatch, stop and report it.
   - A `timing`-marked test is the one exception. When its result differs from the list, rerun that test alone with `-n0` first, then apply the stop rule to the serial result. The parallel pass can flake such a test.
   - A test that passes where a failure is listed means a conversion the tests do not depend on.
   - A test that fails where a pass is listed means this list misreads it.

   Each listed pass asserts only the outcome its hook gives with no row, and its named control writes the same row into the same dir and fails. The memory-audit item names the two exceptions (row 56).
   - `test_config_rows.py`: its one test fails.
   - `test_require_architect_consult.py`: the three converted tests, `:190`, `:246` and `:673`, fail.
   - `test_consume_durable_continuity_file_on_read.py`: `:280`'s `config_row` arm and `:470` fail.
   - `test_set_session_title_from_branch.py`: `:438`'s `config_row` arm, `:475` and `:485` fail. `:485` fails at its same-test control, which asserts that its `$HOME/.claude` row suppresses the title with `CLAUDE_CONFIG_DIR` unset (row 56).
   - `test_nudge_handoff_near_context_cap.py`: `:1735`'s `config_row` arm, `:2731`, `:3463` and `:3647` fail.
   - `test_nudge_error_mode_analysis.py`: the armed tests that assert a fire, a checkpoint or a python3 invocation fail: `:191`'s `config_row` arm, `:207`, `:223`, `:270`, `:394`, `:408`, `:433`, `:484`, `:503` and `:551`. The armed tests that assert only silence, an exit code or a duration pass: `:181`, `:246`, `:286`, `:334`, `:345`, `:355`, `:362`, `:371`, `:381`, `:469`, `:530`, `:538`, `:573`, `:588`, `:603`, `:610` and `:648`. Their control is `:191`'s `config_row` arm, which arms the same `$HOME/.claude` dir. `:308` arms nothing.
   - `test_advance_past_commit_stall.py`: `:480` fails.
   - `test_nudge_memory_store_audit.py`: `:258` and `:288` fail. `:227`, under both parameters, and `:313` pass. Their control is `:258`, which writes its row through the same helper into the same dir. `:258` writes a bare `false`, so for `:313`, which writes a quoted `"false"`, it shares the writer and dir but not the row. `:301` passes because its only row is a comment and it also touches the legacy file, which suppresses the nudge, so it has no row control (row 56).
   - `test_restore_authorization_boundary_on_compact.py`: `:152`, `:160`, `:172` and `:305` fail. `:172` fails at its same-test control, which asserts that its `$HOME/.claude` row suppresses the boundary text with `CLAUDE_CONFIG_DIR` unset (row 56).
   - `test_track_permission_prompts.py`: the tests that read the log fail: `:108`, `:137`, `:224`, `:244`, `:264`, `:274`, `:317` and `:390`. The tests that assert no log line or an untouched symlink target pass: `:122`, `:151`, `:169`, `:177`, `:186` under all four parameters, `:204`, `:292`, `:338`, `:357` and `:371`. Their control is `:108`, which arms the same `$HOME/.claude` dir. `:99` arms nothing.

   Revert the scratch edit once the results are in, even after a stop. Confirm that `git hash-object` prints the recorded hash, since `git diff` cannot see the untracked file (row 60).

   This step gives no signal about the call site at `test_nudge_memory_store_audit.py:227`, which passes with the writer stubbed and with either row value. M5's polarity rule and diff review fix its value and directory, and the plan names no mutation that turns it red. The same-test controls at `test_restore_authorization_boundary_on_compact.py:172` and `test_set_session_title_from_branch.py:485` do fix their row's value. With a resolvable config dir and an intact schema, a `true` row leaves the hook enabled as a missing row does (row 56).
4. Rule check. Record the output of `git hash-object claude/.claude/scripts/select-tests.py`. As a scratch edit, delete the `CONFIG_ROWS_MODULE` row from `CROSS_DOMAIN_EXCEPTIONS`, and run `scripts/venv-run.sh pytest claude/.claude/scripts/tests/test_select_tests.py -k 'config_rows_module or claude_tests_module_change'`. The new selection test and the scan's `config_rows.py` case fail, and every other selected test passes. Revert the scratch edit and confirm that `git hash-object` prints the recorded hash. That also catches a byte-level drift that would move the file's exact ceiling.
5. Scan check. As a scratch file, create `claude-skills/skills/tests/test_scratch_claude_tests_importer.py` holding two lines, `import code_file_size` and `import config_rows`. Run `scripts/venv-run.sh pytest claude/.claude/scripts/tests/test_select_tests.py -k claude_tests_module_change`. Both scan cases fail, each listing the scratch file as uncovered, because neither module's selection reaches `claude-skills/skills/tests/` (row 45d). If a case passes, stop and report it. A passing case means the scan cannot see an importer outside the selected trees. Delete the scratch file, even after a stop, and confirm `git status --short` does not list it. M13 says what this step shows that step 4 does not.
6. Run `git grep -n -E 'consume-durable-continuity-disabled|session-title-disabled|handoff-nudge-disabled|error-mode-nudge-enabled|round-consult-gate-disabled|commit-stall-block-disabled|memory-audit-nudge-disabled|authorization-boundary-disabled|"track-permission-prompts"' -- claude/.claude/hooks/tests/ claude/.claude/tests/`. Every match falls in one of four places:
   - the PR 3 files from row 26;
   - `config-schema-audit.md`;
   - a stay site Out of scope lists, the per-repo `session-title-disabled` tests included;
   - a `legacy_file` arm M14 adds.

   The pattern leaves out the pilot's legacy name, whose sites all stay (M7).
7. Ceilings, run by the session after the dispatch returns, in this order:
   1. Run `git fetch origin main`, then `git merge origin/main`, as the size check's own message directs (row 38). This run re-checks the pre-dispatch merge that Critical files names. If git refuses the merge over uncommitted changes, stop rather than stash, and ask the engineer whether to commit the dispatch's work as a WIP commit before merging.
   2. Run `scripts/venv-run.sh pytest claude/.claude/tests/test_code_file_size.py`. It fails, printing each ceiling still to write.
   3. Write the printed count for each of the five files M10 names into `code-file-size-exceptions.toml` (M10). For any other printed path, write nothing and report it, as the size check's own did-not-change procedure directs.
   4. Rerun step 2's set on the tree as it stands after step 3, scratch-free. Every test passes, the size test included.

   After step 7, any merge and any edit to a file with a row (a `/code-review` fix included) reruns only `scripts/venv-run.sh pytest claude/.claude/tests/test_code_file_size.py` and writes what it prints, before the next full run. Step 8 does not rerun for that.
8. Run `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py` once, after step 7 passes. Run it detached, through the Bash tool's background mode, and act on it when its completion notice arrives, not through a foreground wait or a polling loop. A full run's output is large, so read the output file's head for the `select-tests:` stderr lines and its tail for the pytest session summary.
   - **Passes** means exit 0, with a stderr line `select-tests: running the full suite (global-trigger: ...)` whose listed paths include `claude/.claude/scripts/select-tests.py` (row 58). Any other full-suite reason, such as `git-unavailable`, means the run did not test what this step expects, so stop and report it.
   - **Why the full suite.** The diff touches `select-tests.py` itself, a `GLOBAL_TRIGGER_PATHS` member (`select-tests.py:596-600`). That is `CLAUDE.md`'s first full-suite case, not a hand-widened run (row 40).
   - **Every run selects the full suite.** Every later `select-tests.py` run on this branch does too, because the changed-path set is the whole branch diff against its merge-base with `origin/main` (row 40). Expect at least two full runs: this step and the first `/ready-for-review`, whose test command is `select-tests.py` (row 61). Each further `/ready-for-review` pass or other `select-tests.py` run adds one. CI is unaffected, because it runs the full suite on any diff outside its doc deny-list and never calls `select-tests.py` (row 59).
   - **Did not finish.** A completion notice with a non-zero exit and no pytest session summary means the run did not finish. Record and report it. It is neither a pass nor a failure to triage.
   - **Triage.** Reproduce each failure at `git merge-base HEAD origin/main`, in a worktree at that commit as `CLAUDE.md` directs, before treating it as in scope. A failure that reproduces there is pre-existing. Rerun only those failures with `scripts/venv-run.sh pytest <test ids>`, never through `select-tests.py`, which always adds the full suite on this branch, and report them as pre-existing drift. A failure that does not reproduce there is in scope: fix it, rerun step 2's set, and leave the next full run to `/ready-for-review`.

## Out of scope

- **PR 1b.** It converts `test_require_worktree_for_file_writes.py`, `test_require_worktree_for_git_writes.py`, the worktree fixtures in `hooks/tests/conftest.py`, `_cursor_gate_matrix_helpers.py`, `test_cursor_adapter_gate_matrix_leading_cd.py` and the `pr_cost`, `cost_ledger` and `pr_cost_disclosure` scripts tests (M11). The `CONFIG_ROWS_MODULE` row already selects `SCRIPTS_TESTS_DIR`, so PR 1b's importers need no `select-tests.py` edit (M3).
- **The helper guard, a prerequisite of PR 1b.** The engineer deferred it (row 51). PR 1b adds it before its first scripts-test caller, with one test per refusal (row 52). `append_config_rows` then refuses:
  - a relative `config_dir`;
  - a `config_dir` that resolves outside the pytest tmp root;
  - a `claude-config.toml` that is a symlink.
- **PR 1b's timing.** This plan recommends to the engineer that PR 1b wait for this PR to merge rather than stack on this branch. That is a recommendation, not a decision. A stacked branch's changed-path set would include this branch's `select-tests.py` edit until this PR merges, so every local `select-tests.py` run on it would select the full suite as well (row 40). The guard also edits `config_rows.py`, which this PR's review can still change.
- **Round-2 pilot sites** (M7, row 14). `enable_round2_pilot` and its 12 calls, the inline pilot touches in `test_require_architect_consult.py`, and `test_lib_reviewer_round_state.py` and `test_log_reviewer_round.py`, which this PR does not edit, all stay as they are. They stay until the pilot's retirement, whose status M7 records. The second consult's proposal to move `enable_round2_pilot` into `config_rows.py` falls under this item (row 35). A PR 3 that lands first breaks these sites. Once the legacy file is inert, every test that asserts a pilot-on outcome fails, and every test that asserts the default outcome passes whatever the hook does (root).
- **PR 3's prerequisites.** PR 3 removes the legacy read tier, and four conditions must hold before it lands:
  - PR 1b has merged, because `worktree_required`'s gate tests set it only through the legacy file (`hooks/tests/conftest.py:583-588`, M11).
  - The pilot is retired, or its sites are converted (M7).
  - The fail-closed and swap cases below that plant a legacy file are re-planted as rows, not deleted with the pin files. Once the tier is inert, each existing plant passes whatever the code does.
    - Fail-closed shapes. `test_lib_config_gates.py:601`, `:614` and `:637` plant `round_consult_gate`'s legacy file under a relative `CLAUDE_CONFIG_DIR`, an unreadable schema and a schema missing the key's row. Each of `round_consult_gate`, `commit_stall_block` and `authorization_boundary_restore` needs a row-planted test of each of those three shapes.
    - The two schema shapes. Each test asserts that the key stays armed. Only `commit_stall_block` has row-planted versions today (`test_advance_past_commit_stall.py:495`, `:531`).
    - The relative-dir shape. No key has a row-planted version today. For each key it is a lib-level test with a `false` row at `$HOME/.claude` and a relative `CLAUDE_CONFIG_DIR` that asserts `_config_enabled` for the key does not return 1. Today it returns 2 (`_config.sh:969-991`). A silent-hook test does not count for `commit_stall_block` or `authorization_boundary_restore`, because both hooks skip their gated action on an unresolvable dir whether or not the row is read (`advance-past-commit-stall.sh:62`, `restore-authorization-boundary-on-compact.sh:49-60`).
    - Swap, not union. `test_lib_config_gates.py:543` plants `permission_prompt_tracking`'s legacy file at `$HOME/.claude` under an absolute `CLAUDE_CONFIG_DIR` that holds none. Its row version writes `permission_prompt_tracking = true` at `$HOME/.claude`, with an absolute `CLAUDE_CONFIG_DIR` that holds no row, and asserts tracking resolves inactive. No row-planted version exists today, since `test_track_permission_prompts.py:137` plants only at the resolved dir.
  - A whole-repo `git grep` for every `legacy-filename` in `config-keys.psv`, the pilot's `round-consult-round2-pilot` included, is recorded, with each match marked converted, pin or PR 1b. Verification step 6 searches only `claude/.claude/hooks/tests/` and `claude/.claude/tests/` and leaves out the pilot's name, and the name `pr-cost-enabled` appears in nine files under `claude/.claude/scripts/tests/` (row 57).
- **PR 3: the `legacy_file` arms** M14 adds. PR 3 deletes each arm with the legacy tier, and its `config_row` arm stays as the row test.
- **PR 3: the legacy-tier pin files** in row 26.
- **PR 3: stay sites in this PR's files.** These are the legacy-tier pins, legacy-path twins and non-writing mentions M6 keeps:
  - `test_advance_past_commit_stall.py`: `test_kill_switch_disables` (twin), `test_config_row_true_still_fires_when_the_legacy_kill_switch_file_exists` (pin) and the omitted-name assertion at `:858`.
  - `test_nudge_memory_store_audit.py`: `test_kill_switch_suppresses_before_scan` (twin), `test_explicit_true_row_beats_legacy_disabled_file` and `test_legacy_disabled_file_alone_suppresses` (pins), and the `.gitignore` case at `:1057`.
  - `test_restore_authorization_boundary_on_compact.py`: `test_kill_switch_silences_only_the_boundary_text` (twin), the `legacy_file` parameter at `:273` and `test_config_row_true_outranks_the_legacy_kill_switch_file` (pin).
  - `test_require_architect_consult.py`: the omitted-name assertions at `:467` and `:498` and the docstring line at `:444`. Its pilot sites fall under the pilot item above.
- **PR 3: production code and its records.** The legacy tier in `_config.sh` and `_config.py`, the `legacy-*` columns and the "permanently readable" comment in `config-keys.psv:65-68`, and hook header prose such as `nudge-memory-store-audit.sh:25` all stay. So does the supersession note on `docs/design-decisions/sentinel-config-consolidation.md:23` (row 27). That note belongs with the PR that removes the tier, because until then the record still describes shipped behavior.
- **Inline row writes already in converted files** (`test_advance_past_commit_stall.py:511`, `:544`, `:793` and `:806`; `test_restore_authorization_boundary_on_compact.py:264`, `:272` and `:299`). They already write a row, and the fold the engineer kept names only `_write_state_toml` (row 32). Moving them onto the helper would widen the diff beyond the change (Axis 4).
- **The other three local writers** (`test_config_lib.py:91`, `test_autonomous_shipping_grant_boundary.py:59`, `test_bootstrap_project_plugins.py:139`). No conversion touches their files, and `test_config_lib.py` is reserved for PR 3. Folding them would widen the diff beyond the change (Axis 1). PR 3 can fold `_write_state_file` when it edits that file.
- **Per-repo markers**, including the per-repo `session-title-disabled` tests in `test_set_session_title_from_branch.py` (row 26).
- **A wider reach for the importer scan.** The scan reads `_test_corpus` and globs only the top level of `claude/.claude/tests/`. Its `# Gaps:` list names the first five of these gaps, and the comment above its module set names the sixth (M13):
  - an importer under `evals/`;
  - a `conftest.py` file or another non-test module;
  - an importlib load;
  - a transitive importer through another test module;
  - a module in a subdirectory of `claude/.claude/tests/`;
  - a same-named import, which counts as an importer, so a module whose only real importers the scan cannot see can still pass (row 68d).

  The Approach's scan alternatives say why a wider corpus, a one-hop follow and a permanent seeded-importer case for the whole scan are set aside.
- **No design-decision note, doc edit or `CHANGELOG.md` entry.** No doc lists `select-tests.py`'s rows, and the change alters no documented behavior or convention. The one stowed script it edits, `select-tests.py`, changes only what it selects for a diff touching this repository's `config_rows.py` (M12, rows 28, 42).
