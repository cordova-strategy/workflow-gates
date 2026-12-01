# Convert the remaining sentinel-arming tests to config rows (sentinel-removal PR 1b)

## Context

Goal: every test and fixture that arms a config key by creating a legacy sentinel file instead writes a `claude-config.toml` row through the shared row-writer helper, so PR 3 can remove the legacy read tier without breaking a test that only incidentally depends on it.

Ask: "Start PR 1b yes", answering the offer "Should I go ahead with PR 1b? That means a fresh worktree off `main`, then `/plan-it` with the 1a plan as its source."

Why now: PR 1a (#1659) converted the hook tests and added `append_config_rows` in `claude/.claude/tests/config_rows.py`. PR 1b is the second step of the series and covers the tests 1a left: the `pr_cost`, `cost_ledger` and `pr_cost_disclosure` scripts tests and the worktree-gate tests. The 1a plan (`.claude/plans/hook-tests-use-config-rows.md`, § "Out of scope" and M11) fixed that split and made the helper guard (its row 51) a PR 1b prerequisite. Its target list predates the code as it now stands, so the exploration below replaces it where they differ.

Scope boundaries, written by this session from the 1a plan and the exploration, not stated by the engineer in this session:
- Out of scope: PR 2 (no recorded scope; the engineer will have a separate session mine it), PR 3 (removes the legacy read tier and deletes the pinned legacy tests), the routing-guard retirement, and the sibling pilot key `architect_fix_plan_pilot`.
- Per-repo `.claude/worktree-required` markers are repo markers, not a key fallback, and stay.

Exploration evidence (read-only agent, verified against the tree at `19dcd6ec`):
- Helper: `append_config_rows(config_dir: Path, rows: str) -> Path` appends unvalidated text to `claude-config.toml`. It has no guard yet. Callers: `test_config_rows.py` and the ten hooks test files row 3 lists.
- Scripts tests arming by sentinel:
  - `scripts/tests/conftest.py:1763`: `cost_ledger_enabled`, key `cost_ledger_recording`.
  - `_pr_cost_helpers.py:239`: `_enable_pr_cost`, key `pr_cost_recording`.
  - `test_pr_cost_section.py:532`: `_write_sentinel`, enum key `pr_cost_disclosure`, 14 calls.
  - Inline touches of `.pr-cost-enabled` or `.cost-ledger-enabled`: `test_transcript_pr_cost_export_accounts.py`, `test_transcript_pr_cost_gh.py`, `test_transcript_ledger_common.py`, `test_transcript_pr_cost_export.py`, `test_transcript_cli_bootstrap.py`, `test_transcript_pr_cost.py` and `test_transcript_cost_ledger.py`.
  - Disarming unlinks: `test_transcript_routing_guard_capture.py` and `test_transcript_pr_cost.py:2191`.
- Hook tests arming `worktree_required` by machine-level sentinel: `hooks/tests/conftest.py:602` (`user_marker_home`), `test_require_worktree_for_git_writes.py:1183, 1224, 1248`, `test_require_worktree_for_file_writes.py:175` (`opted_in_home`).
- Bare 1a leftovers: `test_advance_past_commit_stall.py:780`, `test_restore_authorization_boundary_on_compact.py:255, 299` and the `test_nudge_memory_store_audit.py` twin and pin at `:183` and `:297-299`.
- Per-repo markers only, so not targets despite the 1a list: `_cursor_gate_matrix_helpers.py:248`, `test_cursor_adapter_gate_matrix_leading_cd.py:82`, `_cursor_payloads.py:695`.
- Pins that stay for PR 3:
  - Pin files: `test_config_lib.py`, `test_lib_config_gates.py`, `test_install_sh_sentinel_inventory.py`, `test_install_sh_machine_level_opt_ins.py`, `test_migrate_legacy_config.py`, `test_config_py.py` and `test_config_set.py`.
  - The `legacy_file` parametrize arms.
  - Symlink-shaped sentinel tests: `test_transcript_pr_cost_export_accounts.py:172, 191` and `test_transcript_pr_cost_gh.py:871`.
  - The union-resolution case at `test_require_worktree_for_git_writes.py:1197`.

  The symlink-shaped tests and the union-resolution case are this session's reading of their docstrings, to be confirmed against the code at planning time.
- Size ceilings (`code-file-size-exceptions.toml`): `test_require_worktree_for_git_writes.py` 1896, `scripts/tests/conftest.py` 2089, `test_transcript_cli_bootstrap.py` 1499, `test_transcript_pr_cost.py` 4017, `test_transcript_pr_cost_gh.py` 1007, `test_transcript_routing_guard_capture.py` 5543. The size check requires each row to equal its file's exact line count, so a file that grows takes a raised row (ledger row 35).

## Approach

`append_config_rows` gains its guard first. Then every test that arms `pr_cost_recording`, `cost_ledger_recording`, `pr_cost_disclosure` or the machine-level `worktree_required` by creating the key's legacy file writes the key's row instead. Each key keeps only the legacy-file tests that pin the legacy tier. A scratch run with the legacy read tier switched off, over every test tree that reads either reader, then shows that those pins and the PR 3 pin files are the only tests that still depend on it.

The PR adds or changes five things:
- **The guard** (M1, M2). `append_config_rows` refuses a relative `config_dir` and a `config_dir` that resolves to or under a real Claude config directory, the `~/.claude` and `$CLAUDE_CONFIG_DIR` the test process started with. The relative refusal gets one test, the real-directory refusal two, and the constant that refusal reads one.
- **One row helper per key** (M3, M4, M5), defined beside what already arms that key. The existing arming helpers and fixtures call them, and every inline touch or unlink becomes a call to one.
- **An append in `_write_noisy_config_state_file`** (M6). It overwrites `claude-config.toml` today, which would drop the opt-in row `_enable_pr_cost` now writes.
- **Two `legacy_file` arms** (M8). `cost_ledger_recording` and `worktree_required` each keep a test that creates the legacy file by literal name until PR 3.
- **The recorder's two union cases** (M13). `test_record_session_config_keys.py` arms `worktree_required` by a legacy file it names through the schema. Both cases write the row instead.

The dispatching session set five defaults that this plan departs from, each for a reason the code shows:
- The inline touches do not become calls to `_enable_pr_cost` or `cost_ledger_enabled`. Both helpers also seed a machine identity, and the inline sites' tests assert that no identity exists yet or that two accounts get distinct ones (row 12). The sites call row-only helpers instead (M4).
- The three 1a leftovers stay. `test_advance_past_commit_stall.py:779` and `test_restore_authorization_boundary_on_compact.py:252` are row twins, and `:292` is a pin. 1a kept them as the literal-filename tests for `commit_stall_block` and `authorization_boundary_restore`, under the engineer's per-key answer there (row 17).
- The union case at `test_require_worktree_for_git_writes.py:1194` converts, with a `legacy_file` arm. It asserts a deny, so on the legacy file alone it fails once PR 3 lands. It depends on that file incidentally, not as a pin (row 18).
- `opted_in_home` (`test_require_worktree_for_file_writes.py:164-182`) is not a target. It commits `.claude/worktree-required` at a repo root, a per-repo marker that the hook reads apart from the key (row 19).
- The Context's "at or under the ceiling" is not the size check's rule. Each row must equal its file's exact count, and a file that grows takes the check's remedies (M10, row 35).

Alternatives weighed for the guard's second check, which refuses the real config directories (row 45):
- **Refuse a `config_dir` outside pytest's temp root**, `PYTEST_DEBUG_TEMPROOT` or `tempfile.gettempdir()`. Set aside: it protects the real directories only while that root does not widen over them, and only advice could keep it from widening. A `TMPDIR` set to the home directory, or a sandbox whose home lies under the temp root, would accept `~/.claude`. A `--basetemp` outside the root also needed a matching `TMPDIR`.
- **Refuse outside the run's own basetemp, passed in by each tree's autouse fixture.** Set aside: it needs module state set from every test tree that imports the helper, `claude/.claude/tests/` included, which has no conftest. The real-directory check needs no wiring and refuses exactly the harm.
- **Read `HOME` and `CLAUDE_CONFIG_DIR` at call time.** Set aside: by then the fixtures have pointed both at the test's sandbox, so the check would refuse the sandbox's own config directory, which callers such as `test_require_architect_consult.py:210` write as `isolated_home / ".claude"` (row 46).
- **Refuse paths under the real home or the checkout.** Set aside: a `TMPDIR` under the home directory puts every `tmp_path` there too, so the guard would refuse every caller.
- **No second check, only the relative refusal.** Set aside: an absolute real path would pass, such as `Path.home() / ".claude"` in a test that never patched `HOME`.

Alternatives weighed for where each row's text lives:
- **`append_config_rows` with the row text at every site.** Set aside: `pr_cost_recording = true` would repeat across seven files. `CLAUDE.md`'s single-source rule calls a second test file's copy of a setup step whose details its assertions do not depend on a defect.
- **Key helpers in `config_rows.py`.** Set aside: the generic writer would then know keys, and 1a set aside the same move for the pilot helper (1a row 35).

Alternatives weighed for revoking an opt-in:
- **Rewrite the file without the row.** Set aside as heavier: an appended `false` row already wins, because the last row for a key wins in both readers (row 9).

Alternatives weighed for the `pr_cost_disclosure` pins:
- **Convert `TestSentinelMixedCase` to a `"DOLLARS"` row.** Set aside: its docstring's claim is about a user's legacy file content. A row test would check the row grammar's case fold instead, a different claim.

Alternatives weighed for legacy-filename coverage:
- **No arm for `cost_ledger_recording`.** Set aside: once its sites convert, no test spells `.cost-ledger-enabled` (row 22).
- **Lib-level pins alone for `worktree_required`, as 1a accepted for two keys.** Set aside: the hook-level union through `$HOME/.claude`'s legacy file is the state an older stow consumer holds. The arm costs five lines on a test this PR already edits (rows 18, 23).
- **Leave `:1194` on the legacy file alone.** Set aside: its scenario would then have no row test, so PR 3 would have to convert it rather than delete an arm, 1a's reason for its arms.

Alternatives weighed for names:
- **Rename every identifier that says sentinel or marker.** Set aside: about eighteen test, class and fixture names would change, with two cross-file docstring references and the seam text of `test_require_worktree_for_git_writes.py`'s size row. The production prose these names mirror keeps that vocabulary until PR 3 (M9, row 29).

### Assumption ledger

**Root:** A test that arms `pr_cost_recording`, `cost_ledger_recording`, `pr_cost_disclosure` or machine-level `worktree_required` only by creating the key's legacy file depends on the legacy read tier PR 3 removes. Once the tier is gone, such a test either fails or, where it asserts the default outcome, passes whatever the code does. The row writer that replaces those writes can also append to a real account's `claude-config.toml`, in `~/.claude` or `$CLAUDE_CONFIG_DIR`, when a test reaches one with `HOME` or `CLAUDE_CONFIG_DIR` left unpatched.

**Givens:**
- G1. The legacy read tier in `_config.sh` and `_config.py`, and every `legacy-filename` in `config-keys.psv`, ship unchanged through this PR. Reason: removing the tier changes what every stow consumer's hooks and scripts read, and that is PR 3's decision, outside this plan.
- G2. Every `code-file-size-exceptions.toml` ceiling must equal its file's exact line count. Reason: the size check owns that rule repo-wide, so this plan writes only the counts the check prints (row 24).

**Mechanisms:**
- **M1.** `append_config_rows` makes two checks before it creates or writes anything, each raising `ValueError` with the path:
  - `config_dir` is absolute. This runs first, because `resolve()` would anchor a relative path at the cwd.
  - `config_dir.resolve()` lies neither at nor under any directory in `_REAL_CONFIG_DIRS`. `_real_config_dirs()` builds that constant once, at import: `Path.home() / ".claude"`, plus `CLAUDE_CONFIG_DIR` when it is set and not empty, each resolved. The module loads at collection, before any fixture points `HOME` or `CLAUDE_CONFIG_DIR` at a sandbox, so the constant holds the real directories (row 46). The message names the real directory the path lies in.

  The check refuses only the harm the root names, so a `--basetemp` or `TMPDIR` outside the real config directories needs no matching setting. A run whose temp directory lies inside a real config directory fails every row write with that message rather than writing there. The helper does not check `claude-config.toml` itself, so it writes through a symlinked one (row 37). Out of scope records that gap, the case-variant spelling a case-insensitive filesystem lets through (row 49), and the hand writes that bypass the helper.

  anchors: root, row1, row2, row3, row37, row45, row46, row49
- **M2.** `test_config_rows.py` gains one test for the relative refusal, two for the real-directory refusal, and one for the constant that refusal reads. Each refusal test:
  - isolates its own check, by the setup below;
  - matches a phrase that holds a space, so no `tmp_path` name can match it (row 39);
  - asserts that the call added nothing to `tmp_path`.

  The setups:
  - The relative test first changes the cwd to `tmp_path`, so the path would resolve inside it, away from every real config directory.
  - The real-directory test points `HOME` at `tmp_path / "home"` and `CLAUDE_CONFIG_DIR` at `tmp_path / "account-link"`, a symlink it makes to `tmp_path / "account"`. It rebuilds `_REAL_CONFIG_DIRS` from them through `_real_config_dirs()`, so it tests the builder and the comparison, not the constant built at import. Its cases fail on these regressions:
    - every case: the builder returns no directory.
    - `home_claude`, which passes `tmp_path / "home" / ".claude"`: the builder drops or misspells the home entry.
    - `under_the_link_target`, which passes `tmp_path / "account" / "profile"`: the builder drops the `CLAUDE_CONFIG_DIR` entry or stops resolving it, or the loop checks only the first entry.
    - `through_the_link`, which passes `tmp_path / "account-link" / "profile"`: the check stops resolving `config_dir`, or swaps `resolve()` for a lexical normalization such as `os.path.abspath`, which keeps the link (row 44).
    - both account cases: the check narrows to an equality test.
  - The unset-variable test points `HOME` at `tmp_path / "home"`, and its `unset` and `empty` cases remove `CLAUDE_CONFIG_DIR` or set it empty. It rebuilds `_REAL_CONFIG_DIRS` the same way and passes `tmp_path / "home" / ".claude"`. It fails when the builder drops the home entry while the variable is unset or empty.

  A regression in either check therefore writes only inside `tmp_path`. The existing append test shows that the real constant accepts a `tmp_path` directory.

  The constant test patches nothing. It asserts that `_REAL_CONFIG_DIRS` holds `(Path.home() / ".claude").resolve()`, so it fails when the import-time assignment holds no directory or lacks the home entry. Every `HOME` change sits in a monkeypatch scope that exits before the next test starts (row 46), so an unpatched test sees the `HOME` the module saw at import.

  anchors: row2, row3, row39, row44, row46
- **M3.** One helper per key holds that key's row text, beside what already arms the key:
  - `_opt_in_pr_cost` and `_revoke_pr_cost_opt_in` in `_pr_cost_helpers.py`, the home of `_enable_pr_cost`.
  - `_opt_in_cost_ledger` in `scripts/tests/conftest.py`, the home of `cost_ledger_enabled`. Its callers span the cost-ledger and ledger-common families, and `.claude/rules/transcript-analysis-tests.md` puts helpers several families share in `conftest.py`.
  - `_enable_cost_disclosure` in `test_pr_cost_section.py`, its only user.
  - `_enable_worktree_required` in `hooks/tests/conftest.py`, imported by `test_require_worktree_for_git_writes.py` the way it already imports `_seed_session`.

  The rows are `pr_cost_recording = true`, `cost_ledger_recording = true`, `pr_cost_disclosure = "dollars"` and `worktree_required = true` (row 9).

  anchors: root, row9, row10, row11, row32
- **M4.** `_enable_pr_cost` calls `_opt_in_pr_cost` and then seeds the identity, and `cost_ledger_enabled` calls `_opt_in_cost_ledger` in place of its touch. Every inline touch calls the row-only helper, so no site gains an identity it did not have.

  anchors: row11, row12, row13
- **M5.** `_revoke_pr_cost_opt_in` appends `pr_cost_recording = false`. It replaces the unlinks at `test_transcript_pr_cost.py:2191` and `test_transcript_routing_guard_capture.py:2750`, `:3780` and `:4025`. Each unlink removes a file `_enable_pr_cost` no longer creates, so the capture sites must convert once that helper writes a row (row 36).

  anchors: row9, row13, row36
- **M6.** `_write_noisy_config_state_file` appends its two lines through `append_config_rows`. Both of its callers write into dirs armed through `_enable_pr_cost`: the capture test into `world.config_dir`, asserting exit 0, and the compute test into its two lab accounts. An overwrite would drop the opt-in row those dirs now hold. No other write in the converted files lands in an armed dir (row 15).

  anchors: row14, row15, row30
- **M7.** These stay unchanged for PR 3 or as repo markers, and Out of scope lists each:
  - legacy-tier pins in this PR's files (row 16);
  - `test_record_session_config_keys.py`'s polarity test and its two tests that an unusable state file counts as absent, which observe the legacy tier itself (row 41);
  - `test_config_parser_parity.py`, a PR 3 pin file that 1a listed and the Context omits (row 42);
  - 1a's twins and pins (row 17);
  - per-repo markers (rows 19, 20);
  - mentions that write nothing.

  The 1a plan's PR 1b list named `_cursor_gate_matrix_helpers.py` and `test_cursor_adapter_gate_matrix_leading_cd.py`. Both hold only per-repo markers, so neither is a target (row 33).

  anchors: row16, row17, row19, row20, row33, row41, row42
- **M8.** Two converted tests gain a `legacy_file` arm with `ids=["config_row", "legacy_file"]`, the form 1a's arms use:
  - `TestCostLedgerDefaultPathCliWiring.test_cmd_cost_ledger_record_lands_at_config_dir_default_path` (`test_transcript_cost_ledger.py:787`), for `.cost-ledger-enabled`;
  - `TestMachineMarkerUnderConfigDir.test_legacy_home_claude_marker_still_enforces_once_config_dir_set` (`test_require_worktree_for_git_writes.py:1194`), for `$HOME/.claude/worktree-required`.

  With the pins M7 keeps, each of the four keys then has a test that creates its legacy file and asserts a non-default outcome: the symlink pins for `pr_cost_recording`, `TestSentinelMixedCase` and `TestSentinelBlankLineThenDollars` for `pr_cost_disclosure`, and these two arms. This extends the engineer's 1a answer for 1a's keys to 1b's keys (row 17). The extension is this plan's choice, not an engineer decision.

  anchors: row16, row17, row18, row22, row23
- **M9.** No identifier is renamed. Test, class, fixture and helper names use the vocabulary the production prose still uses, "machine marker" and "sentinel", which PR 3 rewords. A docstring or comment is reworded only when the conversion makes it false:
  - text saying that a test, helper or fixture creates, touches or holds a legacy file;
  - text naming a legacy path as what the tests below arm.

  Text saying that no sentinel exists, or describing how the production code gates, stays true and stays.

  `test_home_legacy_marker_overrides_disagreeing_config_dir_row`, in both worktree files, keeps its name though `user_marker_home` now arms a row. The code also uses "legacy" for the `$HOME/.claude` location itself (row 38). The `[legacy_file]` arm is then the only hook-level test of the legacy file there (M8). `test_config_dir_marker_takes_precedence_over_legacy` (`:1215`) also keeps its name, and its docstring says the union hides which location enforced (row 8).

  anchors: row8, row29, row38
- **M10.** The session writes each ceiling the size check prints, after merging `origin/main`. Projected counts:
  - `test_require_worktree_for_git_writes.py` stays at 1896. The arm adds five decorator lines and one call, the three config-dir sites each lose a `mkdir`, and the `:1218-1221` docstring shrinks to one line. A wrapped line in the `:1197` rewording would make it 1897.
  - `scripts/tests/conftest.py` grows from 2089 to 2094: one import and the four-line helper.
  - `test_transcript_cli_bootstrap.py` grows from 1499 to 1500: one import.
  - `test_transcript_pr_cost.py` grows from 4017 to 4019: two names in a parenthesized import.
  - `test_transcript_pr_cost_gh.py` grows from 1007 to 1008: one name in a parenthesized import.
  - `test_transcript_routing_guard_capture.py` stays at 5543, because its one-line import takes the new name.
  - `test_record_session_config_keys.py` stays at 1826: one import, and one call where `:715-716` held two lines (row 41).

  Each growing file takes the check's third remedy: raise the row and keep its verdict and seam. The first remedy, a new module or test file, fits none of them, because each added line is an import or an arm that must sit beside its call sites or test. `conftest.py` is also the declared home for a helper several families share (M3). The second remedy is the pending split itself, since each growing file carries `split pending`, and that split is a broader change than this one (Axis 4).

  anchors: row24, row25, row26, row27, row35, row41
- **M11.** Verification step 6 switches the legacy read tier off in a scratch edit to both readers and runs `select-tests.py`, which then selects every test tree that reads either reader (row 40). It checks the root across every selected tree rather than trusting the site inventory, which a name Grep can miss (row 41). Step 6.4 states which failures must, may and must not occur.

  anchors: root, row7, row10, row34, row40, row41, row42
- **M12.** The change stays in test code:
  - It touches no hook, script or setting.
  - It needs no `select-tests.py` edit, because 1a's `CONFIG_ROWS_MODULE` row already selects both test trees, and every new importer sits in one of them (row 28).
  - The routing-guard sites convert even though the Context leaves that tool's retirement out of scope. `_enable_pr_cost`'s change forces the capture sites, and the two `test_transcript_cli_bootstrap.py` fixtures cost two lines (row 36).

  anchors: row28, row32, row36
- **M13.** `test_record_session_config_keys.py`'s two `worktree_required` cases write a row where they wrote the legacy file. `test_config_dir_or_home_key_keeps_the_union_a_gate_sees` writes it at `$HOME/.claude` or in the config dir, and `test_an_unset_home_with_an_absolute_config_dir_still_writes_the_row` in the config dir. Their subjects, the recorder's union lookup and an unset `HOME`, hold for a row as for the file, because the union covers a `$HOME/.claude` row too. Each builds the row text from the schema row it already selects, as the file builds every expected value from the schema text. So each calls `append_config_rows`, not `_enable_worktree_required`, which names the key itself.

  anchors: root, row8, row41

**Rows:**
1. 1a's plan records that the engineer deferred the guard to PR 1b. [verified: `.claude/plans/hook-tests-use-config-rows.md` row 51]
2. 1a's row 52 relays the guard and asks for one test per refusal. It is the dispatching session's relay there, not an engineer quote. Rows 37 and 45 settle which refusals this plan builds. [verified: `.claude/plans/hook-tests-use-config-rows.md` row 52]
3. `append_config_rows` has no guard (`config_rows.py:7-13`). Its callers are `test_config_rows.py` and ten hooks test files:
    - `test_advance_past_commit_stall.py`
    - `test_consume_durable_continuity_file_on_read.py`
    - `test_lib_reviewer_round_state.py`
    - `test_nudge_error_mode_analysis.py`
    - `test_nudge_handoff_near_context_cap.py`
    - `test_nudge_memory_store_audit.py`
    - `test_require_architect_consult.py`
    - `test_restore_authorization_boundary_on_compact.py`
    - `test_set_session_title_from_branch.py`
    - `test_track_permission_prompts.py`

    [verified: read, Grep]
4. Retired, and asserts nothing: it grounded the temp-root check, which row 45's swap removed.
5. Retired, and asserts nothing: it grounded the `--basetemp` advice edit, which the real-directory check no longer needs (row 45).
6. Retired, and asserts nothing: it grounded the temp-root design's choice of root over the per-run basetemp, a choice row 45's swap removed.
7. Each reader checks `<dir>/claude-config.toml` first and reads the legacy file only when the file holds no row for the key. The Python reader tests the legacy file with `Path.exists()` and decodes `content-matches` content with a trim and a lowercase (`_config.py:281-312`). The bash reader builds the same path at `_config.sh:673`, in `_config_location_value` (`:638`). [verified: reads]
8. For `worktree_required`, without an override, the Python reader ORs the resolved dir's value with `$HOME/.claude`'s (`_config.py:406-416`). [verified: read]
9. A row's value is lowercased, an enum literal must be double-quoted, and a bool must be bare (`_config.py:183-205`). An `enum:dollars` key accepts only `false` or `dollars` (`:212-221`). The last row for a key wins (`:224-278`; 1a row 3 for the bash reader). [verified: reads]
10. The production reads go through `_config`:
    - `pr_cost.py:842-843`, `pr_cost_export.py:164-165` and `routing_guard.py:552` pass the account dir as an override.
    - `cost_ledger.py:511` passes none.
    - `pr-cost-section.sh:23-24` reads `_config_value pr_cost_disclosure` and compares it to `dollars`.
    - `_lib.sh:3384` calls `_config_enabled worktree_required`.
    - Outside the two readers (`_config.sh:673`, `_config.py:294`), only `migrate-legacy-config.sh`, `config-set.sh` and `install.sh` read these legacy files, through the schema's `legacy-filename` column. No converted file runs them.
    - Docs and comments name the files without reading them.

    [verified: Grep, reads; the non-reader list per staff-backend-engineer round-1 R3]
11. `_enable_pr_cost` touches `.pr-cost-enabled` and writes the machine identity (`_pr_cost_helpers.py:234-240`). `cost_ledger_enabled` touches `.cost-ledger-enabled` and writes an identity (`scripts/tests/conftest.py:1761-1768`). [verified: reads]
12. Inline sites depend on having no seeded identity. `test_transcript_ledger_common.py:43` and `:59` assert that no identity file exists before the run. `test_transcript_pr_cost_gh.py:892-903` asserts that two accounts record distinct identities, which `_enable_pr_cost`'s shared default identity would collapse. [verified: reads]
13. Inline site inventory, from a Grep of `pr-cost-enabled|cost-ledger-enabled` under `claude/.claude/scripts/tests/` and of `_write_sentinel` in `test_pr_cost_section.py`. Critical files lists every site by line. [verified: Grep]
14. `_write_noisy_config_state_file` overwrites `claude-config.toml` (`_routing_guard_helpers.py:234-236`). Both test files that call it write into armed dirs:
    - `test_transcript_routing_guard_capture.py` calls it at `:693`, `:694` and `:732`. `:693` writes into `world.config_dir`, which `world` arms through `_enable_pr_cost` (`:149`), and asserts exit 0 (`:701`).
    - `test_transcript_routing_guard_compute.py` calls it once, at `:296`, in a loop over two accounts. `_Lab.account` arms each through `_enable_pr_cost` by default (`:119-123`).

    [verified: reads; the compute arming per staff-sdet round-1 R4 and staff-backend-engineer round-1 R4]
15. In the files this PR's run set covers, the other `claude-config.toml` writes land in dirs nothing armed:
    - `test_transcript_pr_cost_export_accounts.py:207` and `:229`;
    - `test_transcript_routing_guard_capture.py:5208`;
    - `test_require_worktree_for_git_writes.py:1274`;
    - `test_require_worktree_for_file_writes.py:347`.

    [verified: Grep, reads]
16. Pins in this PR's files:
    - `test_transcript_pr_cost_export_accounts.py:161` asserts that a symlinked legacy file opts an account in.
    - `test_transcript_pr_cost_export_accounts.py:187` asserts that a dangling one does not, an assertion of the default outcome.
    - `test_transcript_pr_cost_export_accounts.py:220` asserts that a `false` row beats a present legacy file, also the default outcome.
    - `test_transcript_pr_cost_gh.py:863` is the `:161` shape for `pr-cost --all-accounts`.
    - `test_pr_cost_section.py`'s `TestSentinelMixedCase` (`:547`), `TestSentinelWrongValue` (`:576`) and `TestSentinelBlankLineThenDollars` (`:732`) write legacy content through `_write_sentinel`. `TestSentinelWrongValue` asserts the default outcome.

    [verified: reads]
17. 1a kept these as the hook-level literal-filename tests for three converted keys (1a rows 17, 54b, M6 and § "Out of scope"):
    - `commit_stall_block`: `test_advance_past_commit_stall.py:779`, a twin of the row test at `:805`.
    - `authorization_boundary_restore`: `test_restore_authorization_boundary_on_compact.py:252`, a twin of the row test at `:260`, and `:292`, a pin.
    - `memory_audit_nudge`: `test_nudge_memory_store_audit.py:179` (`test_kill_switch_suppresses_before_scan`), a twin of the row test at `:252`, and `:295` (`test_legacy_disabled_file_alone_suppresses`), a pin. Both assert a silent hook, so both fail once the tier is off.

    The engineer chose one literal-filename test per converted key there. [verified: 1a plan rows 17 and 49, M6 and § "Out of scope"; reads of the three test files; the memory-audit pair per staff-sdet round-2 R1]
18. `test_require_worktree_for_git_writes.py:1194` arms `$HOME/.claude` through `user_marker_home`, points `CLAUDE_CONFIG_DIR` at an empty dir, and asserts a deny. `:1259` adds a `worktree_required = false` row in the config dir and asserts a deny. [verified: read]
19. `opted_in_home` makes `$HOME` a git repo and commits `.claude/worktree-required` at its root (`test_require_worktree_for_file_writes.py:164-182`). `_lib_worktree_enforcement_active` tests that file before it reads the key (`_lib.sh:3378`). `:243` commits the same file in another repo. [verified: reads]
20. `_cursor_gate_matrix_helpers.py:248`, `test_cursor_adapter_gate_matrix_leading_cd.py:82` and `_cursor_payloads.py:695` write `.claude/worktree-required` under a repo root. [verified: Grep]
21. Only `test_require_worktree_for_git_writes.py` and `test_require_worktree_for_file_writes.py` request `user_marker_home`. [verified: Grep]
22. Outside the sites this PR converts, no `test_*.py` in the repository spells `.cost-ledger-enabled`. [verified: Grep]
23. `test_config_lib.py` and `test_lib_config_gates.py` name `worktree_required` or its legacy file, 79 and 12 times. [verified: Grep count]
24. The size test fails when a count differs from its row (`test_code_file_size.py:1`). Its message lists three remedies, to be taken in order: a new module or test file, a split along a named seam, or a raised row (`code_file_size.py:413-419`). [verified: reads]
25. Current ceilings: `test_require_worktree_for_git_writes.py` 1896, `scripts/tests/conftest.py` 2089, `test_transcript_cli_bootstrap.py` 1499, `test_transcript_pr_cost.py` 4017, `test_transcript_pr_cost_gh.py` 1007 and `test_transcript_routing_guard_capture.py` 5543. All six are `split pending`. `test_require_worktree_for_git_writes.py` ends at `:1896`. [verified: `code-file-size-exceptions.toml`, read]
26. Import shapes:
    - `test_transcript_cli_bootstrap.py` does not import `_pr_cost_helpers` (`:28`).
    - `test_transcript_pr_cost.py:29` and `test_transcript_pr_cost_gh.py:16` import from it in a parenthesized list.
    - `test_transcript_routing_guard_capture.py:29` imports `_enable_pr_cost` on one line.
    - `test_require_worktree_for_git_writes.py:24` imports from `.conftest` on one line.

    [verified: Grep]
27. `hooks/tests/conftest.py` has 633 lines and `test_transcript_cost_ledger.py` 826, and neither has a row. [verified: Grep line counts]
28. `CONFIG_ROWS_MODULE` selects `HOOKS_TESTS_DIR` and `SCRIPTS_TESTS_DIR` (`select-tests.py:1024`). The size table selects `test_code_file_size.py` (`:1114`). The global triggers are `helpers.py`, `pyproject.toml` and `select-tests.py` (`:603-607`), and a domain selection prints `select-tests: running <targets>` (`:1538`). [verified: reads]
29. `_lib.sh:3364-3370` calls the machine-level switch the "Machine sentinel (~/.claude/worktree-required)". Both worktree hooks' headers name `~/.claude/worktree-required` (`:6-7`), and `pr-cost-section.sh:2-13` calls its switch a sentinel. The size row for `test_require_worktree_for_git_writes.py` names `TestMachineLevelMarker` and `TestMachineMarkerUnderConfigDir` in its seam (`code-file-size-exceptions.toml:214`). [verified: reads]
30. The routing-guard path spies record opens and listings, not `exists()` (`_routing_guard_helpers.py:90-105`). The capture test's allowed reads include `world.config_dir / "claude-config.toml"` (`test_transcript_routing_guard_capture.py:3435`). The three revoke sites:
    - `:4025` revokes after `_install_path_spies`, so its append is recorded as an open.
    - `:3780` revokes before the spies are installed.
    - `:2750` runs under no spies.

    `:4025`'s recorded open lies outside what the only spy assertion there checks: `_consent_gated_paths` (`:217-225`) keeps just the projects root and the config-keys log.

    [verified: reads; the three revoke sites per staff-sdet round-1 R4, staff-backend-engineer round-1 R5 and staff-platform-engineer round-1 R5]
31. Retired, and asserts nothing: it showed that every xdist worker's `tmp_path` stayed under the temp root, which row 45's swap removed.
32. Scripts tests can import `config_rows` by bare name, because `pyproject.toml:18` puts `claude/.claude/tests` on `pythonpath`, and they already import `helpers` that way (`test_pr_cost_section.py:23`). [verified: reads]
33. 1a's Out of scope listed `_cursor_gate_matrix_helpers.py` and `test_cursor_adapter_gate_matrix_leading_cd.py` for PR 1b. Row 20 shows that both hold only per-repo markers. [verified: 1a plan § "Out of scope"]
34. `~/.claude/hooks`, `~/.claude/scripts` and `~/.claude/settings.json` resolve into the main checkout, while the tests derive `CLAUDE_DIR` from their own file's path (`helpers.py:32-36`). So a scratch edit in this worktree reaches the tests and not the hooks the session itself runs. [verified: staff-platform-engineer round-1 R5, by `readlink` and a read]
35. The Context says added lines "must stay at or under the ceiling". The size check instead requires each row to equal its file's exact count, a lower one included (row 24). [verified: compare]
36. The capture `world` fixture arms through `_enable_pr_cost` (`test_transcript_routing_guard_capture.py:149`), and `:2750`, `:3780` and `:4025` unlink `.pr-cost-enabled` to revoke. `test_transcript_cli_bootstrap.py:1330` and `:1428` touch it inside routing-guard fixtures. The Context leaves the routing-guard retirement out of scope. [verified: reads]
37. The guard stays in this PR, but `append_config_rows` does not refuse a symlinked `claude-config.toml`. [engineer-verified: "All of that except guarding against a sym linked Claude config toml"]
    anchors: root
38. `_lib.sh:4858-4859` calls `$HOME/.claude` "the legacy $HOME/.claude location" and "the legacy path". [verified: read]
39. pytest names a `tmp_path` after its test, with each non-word character replaced by `_` and the result cut to 30 characters (`_pytest/tmpdir.py:248-250`). So no `tmp_path` name holds a space. [verified: read, in the main checkout's contributor venv]
40. With `_config.sh` and `_config.py` changed, `select-tests.py` selects `claude/.claude/hooks/tests` (`:778`), `claude/.claude/scripts/tests` (`:779`), and the hooks and skills test files that import `_config.py` (`:1025-1028`). Its changed paths include dirty files, so a scratch edit counts. [verified: read; the dirty-path rule per staff-platform-engineer's round-1 answers]
41. `test_record_session_config_keys.py` arms keys by legacy file through the schema's `legacy_filename` column, which a literal-name Grep misses. Its docstring builds every expected value from the schema text (`:3-4`).
    - `test_config_dir_or_home_key_keeps_the_union_a_gate_sees` (`:707-723`) and `test_an_unset_home_with_an_absolute_config_dir_still_writes_the_row` (`:1092-1105`) arm the schema's `config-dir-or-home` row, `worktree_required`, and assert `"true"`.
    - `test_legacy_sentinels_resolve_by_the_polarity_column` (`:689-705`) checks the legacy polarity column.
    - `test_a_directory_at_the_state_file_path_counts_as_an_absent_state_file` (`:764-776`) and `test_a_state_file_the_account_cannot_read_counts_as_an_absent_state_file` (`:783-799`) show an unusable state file counting as absent by a legacy file taking effect. A row cannot stand in, because the state file is the unusable part.
    - The bash reader's union covers a `$HOME/.claude` row (`_config.sh:914-941`).
    - The file has 1826 lines, its ceiling.

    [verified: reads, Grep; `worktree_required` as the only `config-dir-or-home` row and the bash union per staff-sdet round-1 R1 and staff-backend-engineer round-1 R1 and R6]
42. In the repository's test files, `legacy_filename`, `legacy-filename` and `_write_legacy_file` appear only in `test_config_lib.py`, `test_config_py.py`, `test_config_parser_parity.py`, `test_migrate_legacy_config.py` and `test_record_session_config_keys.py`. 1a's row 26 lists `test_config_parser_parity.py` among the files that stay for PR 3, and the Context's pin list omits it. [verified: Grep; 1a plan row 26]
43. Retired, and asserts nothing: it grounded the `TMPDIR` pairing in the guard's error and in `test_pr_create_preflight.py`'s advice, which row 45's swap removed.
44. `PurePath.is_relative_to` compares path segments as written: it returns `other == self or other in self.parents`, and `parents` lists a path's logical parents. So `<parent>/account-link/profile` does not count as under `<parent>/account` until the link is resolved. `resolve()` follows a symlinked component, and `os.path.abspath` keeps it. [verified: `pathlib/__init__.py:391-395` and `:498-503` in the Python 3.14.7 the contributor venv runs, the first range per staff-backend-engineer round 3; ciso-reviewer round-3 R2's probe, which refused a path through a symlinked parent by `resolve()` and not by `abspath`]
45. The guard keeps its relative-path check and replaces its temp-root check with a refusal of the real config directories. [engineer-verified: "Swap the check (Recommended)"]
    anchors: root
46. Every file that imports `config_rows` does so at module top, so the module loads at collection, before any fixture runs. Every `HOME` or `CLAUDE_CONFIG_DIR` change sits in a monkeypatch scope that exits before the next test starts. Function-scoped fixtures make those changes through `monkeypatch` at `hooks/tests/conftest.py:515-516`, `scripts/tests/conftest.py:1414`, `:1765` and `:1817`, and `_cursor_install_helpers.py:115`. Two module-scoped fixtures set `HOME` inside a `pytest.MonkeyPatch.context()` that exits before the fixture returns: `smoke_outcomes` (`evals/test_replay_bench_smoke.py:153`) and `shared_scenario` (`hooks/tests/test_deny_default_branch_push.py:90`). No test module, conftest or `pyproject.toml` sets either at import, and no conftest defines `pytest_configure`, `pytest_sessionstart` or `pytest_load_initial_conftests`. The checks behind this row:
    - a Grep of `config_rows` imports;
    - a Grep across every `.py` file in the repository for `os.environ` assignments, `update`, `setdefault`, `putenv` and the three hook names, whose hits outside the fixtures above set neither variable;
    - staff-sdet round 3's wider Grep, which adds `pop`, `unsetenv` and `patch.dict` and also hits a function-scoped `TZ` fixture at `test_transcript_session_pricing.py:73-83`, which sets neither variable;
    - a Grep of `pyproject.toml` for a pytest `env` setting;
    - a read of `hooks/tests/conftest.py:507-517`.

    [verified: the checks listed; `_cursor_install_helpers.py:115` per staff-sdet round 3]
47. No file that calls `append_config_rows`, today or after this PR, symlinks a `claude-config.toml`. Three tests elsewhere do (`test_config_lib.py:1658`, `test_branch_records_lib.py:490`, `test_config_set.py:186`), and none of them calls the helper. [verified: Grep of `symlink_to` and `os.symlink` in the caller and converted files, and a multiline Grep pairing `claude-config.toml` with a symlink call in every `test*.py`]
48. `docs/config-file.md` § "Per-account isolation" (`:295-306`) says a symlinked `claude-config.toml` merges every key between two accounts, and directs: "Create each account's `claude-config.toml` as its own regular file — never a symlink to another account's copy." [verified: read]
49. On a case-insensitive filesystem, such as macOS's default, `resolve()` keeps the case a path is spelled in. With a directory named `RealClaude` as the real one, the guard's comparison did not refuse `realclaude/profile`. [verified: ciso-reviewer round-3 R3's probe]
50. The eighth guard test, `test_the_constant_built_at_import_holds_the_real_home_config_directory`, stays in this plan's scope. [engineer-verified: "Keep the eighth test (Recommended)"]
    anchors: root

## Critical files

Line numbers are the base's (`19dcd6ec`). Every helper call replaces the line it names one for one unless a bullet says otherwise.

**Dispatch split.** Three `code-writer` dispatches. The session itself runs Verification steps 3-8, the ceilings included.
1. **Guard**, first: `config_rows.py` and `test_config_rows.py`. It runs `scripts/venv-run.sh ruff check` on the two, then `scripts/venv-run.sh pytest` on `claude/.claude/tests/test_config_rows.py` and the ten hooks files in row 3. Everything passes, which shows the guard refuses no existing caller.
2. **Scripts conversion**, after dispatch 1: `_pr_cost_helpers.py`, `scripts/tests/conftest.py`, `_routing_guard_helpers.py`, `test_pr_cost_section.py`, and the eight `test_transcript_*.py` files below. It runs `scripts/venv-run.sh ruff check` on those twelve files and `scripts/venv-run.sh pytest` on the scripts run set: `test_pr_cost_section.py` and `test_transcript_{cli_bootstrap,cost_ledger,cost_ledger_record_gates,gh_cli,ledger_common,pr_cost,pr_cost_export,pr_cost_export_accounts,pr_cost_gh,pr_cost_ledger,routing_guard_capture,routing_guard_compute,shared_fixtures}.py` under `claude/.claude/scripts/tests/`. These are every file that holds a converted site or calls a converted helper or fixture.
3. **Worktree and recorder conversion**, after dispatch 1: `hooks/tests/conftest.py`, `test_require_worktree_for_git_writes.py`, `test_require_worktree_for_file_writes.py` and `test_record_session_config_keys.py`. It runs `scripts/venv-run.sh ruff check` on the four and `scripts/venv-run.sh pytest` on the three test files.

Dispatches 2 and 3 edit disjoint files and may run in parallel. Each of them:
- edits only the files on its own list;
- runs no `select-tests.py` and writes no ceiling;
- applies M9's text rule;
- sees every test pass in its pytest runs.

They share this worktree, so a stray edit or a wider run would clobber or read the other's work in progress. The session writes each run set out as full paths in the dispatch prompt.

New `claude/.claude/tests/config_rows.py`, replacing the whole file (M1):

```python
"""claude-config.toml row writer, importable from every test tree through pytest's pythonpath."""
from __future__ import annotations

import os
from pathlib import Path


def _real_config_dirs() -> tuple[Path, ...]:
    real_dirs = [Path.home() / ".claude"]
    if configured_dir := os.environ.get("CLAUDE_CONFIG_DIR"):
        real_dirs.append(Path(configured_dir))
    return tuple(real_dir.resolve() for real_dir in real_dirs)


# Every test tree imports this module at collection, before any fixture points HOME or CLAUDE_CONFIG_DIR at a sandbox.
_REAL_CONFIG_DIRS = _real_config_dirs()


def append_config_rows(config_dir: Path, rows: str) -> Path:
    """Append `rows` unvalidated, so a test can also write a malformed row."""
    if not config_dir.is_absolute():
        raise ValueError(f"append_config_rows: config_dir is relative: {config_dir}")
    resolved_dir = config_dir.resolve()
    for real_dir in _REAL_CONFIG_DIRS:
        if resolved_dir.is_relative_to(real_dir):
            raise ValueError(
                f"append_config_rows: config_dir lies in the real Claude config directory {real_dir}: {config_dir}"
            )
    config_dir.mkdir(parents=True, exist_ok=True)
    # The guard checks config_dir only, so a symlinked claude-config.toml is written through to its target.
    state_file = config_dir / "claude-config.toml"
    with state_file.open("a") as state:
        state.write(rows)
    return state_file
```

`claude/.claude/tests/test_config_rows.py` gains `import config_rows`, `import pytest` and `from pathlib import Path`, where ruff sorts them, and these four tests after the existing one (M2):

```python
def test_a_relative_config_dir_is_refused_before_anything_is_written(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    with pytest.raises(ValueError, match="config_dir is relative"):
        append_config_rows(Path("profile"), "handoff_nudge = false\n")
    assert not any(tmp_path.iterdir())


@pytest.mark.parametrize(
    "path_parts",
    [("home", ".claude"), ("account", "profile"), ("account-link", "profile")],
    ids=["home_claude", "under_the_link_target", "through_the_link"],
)
def test_a_config_dir_in_a_real_config_directory_is_refused_before_anything_is_written(
    tmp_path, monkeypatch, path_parts
):
    (tmp_path / "account").mkdir()
    (tmp_path / "account-link").symlink_to(tmp_path / "account")
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "account-link"))
    monkeypatch.setattr(config_rows, "_REAL_CONFIG_DIRS", config_rows._real_config_dirs())
    with pytest.raises(ValueError, match="lies in the real Claude config directory"):
        append_config_rows(tmp_path.joinpath(*path_parts), "handoff_nudge = false\n")
    assert sorted(tmp_path.rglob("*")) == [tmp_path / "account", tmp_path / "account-link"]


@pytest.mark.parametrize(
    "clear_config_dir_variable",
    [
        lambda monkeypatch: monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False),
        lambda monkeypatch: monkeypatch.setenv("CLAUDE_CONFIG_DIR", ""),
    ],
    ids=["unset", "empty"],
)
def test_the_home_config_directory_is_refused_when_claude_config_dir_is_unset_or_empty(
    tmp_path, monkeypatch, clear_config_dir_variable
):
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    clear_config_dir_variable(monkeypatch)
    monkeypatch.setattr(config_rows, "_REAL_CONFIG_DIRS", config_rows._real_config_dirs())
    with pytest.raises(ValueError, match="lies in the real Claude config directory"):
        append_config_rows(tmp_path / "home" / ".claude", "handoff_nudge = false\n")
    assert not any(tmp_path.iterdir())


def test_the_constant_built_at_import_holds_the_real_home_config_directory():
    assert (Path.home() / ".claude").resolve() in config_rows._REAL_CONFIG_DIRS
```

`claude/.claude/scripts/tests/_pr_cost_helpers.py` (M3, M4, M5):
- Add `from config_rows import append_config_rows` where ruff sorts it.
- Above `_enable_pr_cost` (`:234`), add:

```python
def _opt_in_pr_cost(config_dir: Path) -> None:
    append_config_rows(config_dir, "pr_cost_recording = true\n")


def _revoke_pr_cost_opt_in(config_dir: Path) -> None:
    """The appended row outranks an earlier opt-in, because the last row for a key wins."""
    append_config_rows(config_dir, "pr_cost_recording = false\n")
```

- `:239` becomes `_opt_in_pr_cost(config_dir)`.

`claude/.claude/scripts/tests/conftest.py` (M3, M4):
- Add `from config_rows import append_config_rows` where ruff sorts it.
- Above `cost_ledger_enabled` (`:1739`), add `def _opt_in_cost_ledger(config_dir: Path) -> None:` with the body `append_config_rows(config_dir, "cost_ledger_recording = true\n")`, then two blank lines.
- `:1763` becomes `_opt_in_cost_ledger(cfg_dir)`. The `mkdir` at `:1762` stays, because the identity write needs the directory as well.
- `:1741` "carrying the cost-ledger opt-in sentinel" becomes "carrying a `cost_ledger_recording = true` row".

`claude/.claude/scripts/tests/_routing_guard_helpers.py` (M6):
- Add `from config_rows import append_config_rows` where ruff sorts it.
- `:236` becomes `append_config_rows(config_dir, f"{_NOISY_CONFIG_MALFORMED_LINE}\n{_NOISY_CONFIG_UNKNOWN_KEY} = true\n")`.
- `:235`'s docstring becomes "Append lines the config reader reports on stderr, keeping any row already in the file."

`claude/.claude/scripts/tests/test_pr_cost_section.py` (M3, M7):
- Add `from config_rows import append_config_rows` where ruff sorts it.
- After `_write_sentinel` (`:530-532`), add `def _enable_cost_disclosure(config_dir: Path) -> None:` with the body `append_config_rows(config_dir, 'pr_cost_disclosure = "dollars"\n')`, then two blank lines.
- The eleven `_write_sentinel(config_dir, "dollars\n")` calls at `:539`, `:615`, `:634`, `:655`, `:677`, `:703`, `:723`, `:761`, `:780`, `:799` and `:820` become `_enable_cost_disclosure(config_dir)`.
- Stays: `_write_sentinel` and its calls at `:555`, `:581` and `:742`.
- The module docstring's `:10-12` names the row as what each test controls, and the legacy file only for the three content tests.

`claude/.claude/scripts/tests/test_transcript_cli_bootstrap.py` (M4; +1 line):
- Add `from ._pr_cost_helpers import _opt_in_pr_cost` above the `.conftest` import (`:28`).
- `:263`, `:1330` and `:1428` become `_opt_in_pr_cost(<that dir>)`.
- `:258`'s "the .pr-cost-enabled opt-in sentinel" becomes "a `pr_cost_recording = true` row".

`claude/.claude/scripts/tests/test_transcript_cost_ledger.py` (M8):
- Add `_opt_in_cost_ledger` to the `.conftest` import (`:22-37`).
- `test_cmd_cost_ledger_record_lands_at_config_dir_default_path` (`:787`) gains its arm. `:787` becomes the block below, `:800` becomes `opt_in(cfg_dir)`, and the `mkdir` at `:798` stays because the legacy arm needs it:

```python
    @pytest.mark.parametrize(
        "opt_in",
        [_opt_in_cost_ledger, lambda config_dir: (config_dir / ".cost-ledger-enabled").touch()],
        ids=["config_row", "legacy_file"],
    )
    def test_cmd_cost_ledger_record_lands_at_config_dir_default_path(self, monkeypatch, tmp_path, opt_in):
```

`claude/.claude/scripts/tests/test_transcript_ledger_common.py` (M4):
- Add `_opt_in_pr_cost` to the `._pr_cost_helpers` import (`:16`) and `_opt_in_cost_ledger` to the `.conftest` import (`:17`), wrapped as ruff requires.
- `:41`, `:158` and `:432` become `_opt_in_cost_ledger(<that dir>)`.
- `:56`, `:94`, `:159`, `:303`, `:329`, `:383` and `:449` become `_opt_in_pr_cost(<that dir>)`, keeping their trailing comments.
- `:160`'s "own sentinel check" becomes "own opt-in check".

`claude/.claude/scripts/tests/test_transcript_pr_cost.py` (M4, M5; +2 lines):
- Add `_opt_in_pr_cost` and `_revoke_pr_cost_opt_in` to the `._pr_cost_helpers` import (`:29`).
- `:827` becomes `_opt_in_pr_cost(acct_b)`, keeping its comment.
- `:2191` becomes `_revoke_pr_cost_opt_in(tmp_path)`.

`claude/.claude/scripts/tests/test_transcript_pr_cost_export.py` (M4):
- Add `_opt_in_pr_cost` to the `._pr_cost_helpers` import (`:17`).
- `:126`, `:640`, `:642` and `:935` become `_opt_in_pr_cost(<that dir>)`.

`claude/.claude/scripts/tests/test_transcript_pr_cost_export_accounts.py` (M4, M7):
- Add `_opt_in_pr_cost` to the `._pr_cost_helpers` import (`:15-32`).
- `:48`, `:52`, `:89`, `:93`, `:97`, `:370`, `:374`, `:420`, `:423`, `:502`, `:687`, `:688`, `:757`, `:763` and `:769` become `_opt_in_pr_cost(<that dir>)`, keeping their trailing comments.
- Stays: `:171-172`, `:191`, `:207` and `:229-230`.

`claude/.claude/scripts/tests/test_transcript_pr_cost_gh.py` (M4, M7; +1 line):
- Add `_opt_in_pr_cost` to the `._pr_cost_helpers` import (`:16-26`).
- `:524`, `:568`, `:603`, `:628`, `:629`, `:665`, `:666`, `:705`, `:780`, `:902` and `:903` become `_opt_in_pr_cost(<that dir>)`, keeping their trailing comments.
- `TestPrCostAllAccounts`'s docstring at `:477-479` names each account's own `pr_cost_recording` opt-in in place of `~/.claude/.pr-cost-enabled`.
- Stays: `:870-871`.

`claude/.claude/scripts/tests/test_transcript_routing_guard_capture.py` (M5; +0 lines):
- `:29` becomes `from ._pr_cost_helpers import _enable_pr_cost, _revoke_pr_cost_opt_in`.
- `:2750`, `:3780` and `:4025` become `_revoke_pr_cost_opt_in(world.config_dir)`.

`claude/.claude/hooks/tests/conftest.py` (M3, M4):
- Add `from config_rows import append_config_rows` where ruff sorts it.
- Above `user_marker_home` (`:595`), add `def _enable_worktree_required(config_dir: Path) -> None:` with the body `append_config_rows(config_dir, "worktree_required = true\n")`, then two blank lines.
- `user_marker_home` (`:595-605`) becomes a one-line docstring, "Sandboxed $HOME whose ~/.claude/claude-config.toml sets worktree_required = true.", then `_enable_worktree_required(isolated_home / ".claude")` and `return isolated_home`. The `assert` at `:604` goes: the write it checked can no longer miss its directory, because the helper creates it.

`claude/.claude/hooks/tests/test_require_worktree_for_git_writes.py` (M8, M9; about +0 lines, per M10):
- `:24` adds `_enable_worktree_required` to the `.conftest` import.
- `:1181-1183`, `:1222-1224` and `:1246-1248` each become `config_dir = tmp_path / "profile"` and `_enable_worktree_required(config_dir)`, dropping the `mkdir`.
- `:1194-1196` become the block below. The test body's first line is `arm_home(isolated_home / ".claude")`, and `:1203-1213` stay:

```python
    @pytest.mark.parametrize(
        "arm_home",
        [_enable_worktree_required, lambda claude_dir: (claude_dir / "worktree-required").write_text("# sentinel\n")],
        ids=["config_row", "legacy_file"],
    )
    def test_legacy_home_claude_marker_still_enforces_once_config_dir_set(
        self, non_opted_repo, isolated_home, tmp_path, arm_home
    ):
```

- Docstring rewording under M9:
  - `:1145` names the machine-level `worktree_required` switch.
  - `:1197-1202` opens "A `worktree_required` switch at $HOME/.claude, as a row or as the legacy file, still enforces when CLAUDE_CONFIG_DIR points elsewhere," and keeps its cross-reference.
  - `:1218-1221` becomes a one-line docstring saying that a `worktree_required = true` row in both the resolved config dir and $HOME/.claude still enforces, and that the union hides which one did. It drops the claim that the config dir takes precedence, because the two locations union (row 8). The docstring states that limit because the test's name, which M9 keeps, still says `takes_precedence`.
  - `:1236-1245` says "row" where it says the config dir holds a marker.
  - `:1262-1266` says the config-dir `false` row must not defeat a `worktree_required = true` row at $HOME/.claude.
- Stays: every test name, the per-repo site at `:332`, and `:1274`.

`claude/.claude/hooks/tests/test_require_worktree_for_file_writes.py` (M9):
- `TestMachineLevelMarker`'s docstring (`:294`) names the machine-level `worktree_required` switch.
- `:338-344` says the config-dir `false` row must not defeat a `worktree_required = true` row at $HOME/.claude.
- Stays: `opted_in_home` (`:164-182`), `:243`, `:347` and every name.

`claude/.claude/hooks/tests/test_record_session_config_keys.py` (M13; +0 lines):
- Add `from config_rows import append_config_rows` where ruff sorts it.
- `:715-716` become `append_config_rows(sentinel_dir, f'{union_row["key"]} = true\n')`.
- `:1098` becomes `append_config_rows(sandbox.config_dir, f'{union_row["key"]} = true\n')`.
- Stays: `test_legacy_sentinels_resolve_by_the_polarity_column`, the two counts-as-absent tests at `:764` and `:783`, the gitignore case at `:603-611`, and every name.

`code-file-size-exceptions.toml`, written by the session in Verification step 4. Only printed ceilings change. Projected (M10):
- `claude/.claude/scripts/tests/conftest.py`: 2094.
- `claude/.claude/scripts/tests/test_transcript_cli_bootstrap.py`: 1500.
- `claude/.claude/scripts/tests/test_transcript_pr_cost.py`: 4019.
- `claude/.claude/scripts/tests/test_transcript_pr_cost_gh.py`: 1008.

A printed count that differs from the projection wins. The rows for `test_require_worktree_for_git_writes.py` (1896), `test_transcript_routing_guard_capture.py` (5543) and `test_record_session_config_keys.py` (1826) stay unless the check prints them.

Projected diff: about 325 lines.

## Verification

Steps 3-8 start only after all three dispatches have returned, and no dispatch runs while they do. Step 6 makes scratch edits to tracked files that a concurrent pytest run would read, and step 3's merge rewrites files a dispatch may be editing. A session that resumes partway through verification runs step 5's check before anything else.

1. Run `scripts/venv-run.sh ruff check claude/.claude/ claude-skills/ plugins/ evals/` once all three dispatches return. It passes.
2. Each dispatch's own command, as Critical files names it, passes before the dispatch returns. A failing `timing`-marked test is rerun alone with `-n0` before it counts.
3. Run `git fetch origin main`, then `git merge origin/main`, as the size check's own message directs, so steps 4-8 test the tree CI will. If git refuses the merge over uncommitted changes, stop rather than stash, and ask the engineer whether to commit the work first.
4. Ceilings (M10):
   1. Run `scripts/venv-run.sh pytest claude/.claude/tests/test_code_file_size.py`. When it fails, it prints each ceiling to write.
   2. Write each printed count for a file this PR changed. For any other printed path, write nothing and report it, following the check's did-not-change procedure.
   3. Rerun the size test. It passes.

   After step 4, any merge or any edit to a file with a row, a `/code-review` fix included, reruns only the size test and writes what it prints.
5. Scratch-state check. Run it now, again before each of steps 6-8, before the commit, and first in any session that resumes during verification. Run `git diff --quiet HEAD -- claude/.claude/hooks/_config.sh claude/.claude/scripts/_config.py`. It compares against HEAD, as `select-tests.py`'s dirty-path rule does (`select-tests.py:1246`). This PR leaves both files unchanged, so exit 1 means step 6's scratch edits are still in place, and any step 6 result is void. Then:
   1. Run `git checkout HEAD -- claude/.claude/hooks/_config.sh claude/.claude/scripts/_config.py`, which also undoes a staged edit, and rerun the diff. It exits 0.
   2. Step 6 runs again from 6.1 in its turn.
6. PR 3 simulation (M11):
   1. Make two scratch edits:
      - In `claude/.claude/hooks/_config.sh:673`, change the right-hand side of `local legacy_path="$dir/$legacy_filename"` to `"$dir/.no-legacy-tier"`.
      - In `claude/.claude/scripts/_config.py:294`, change the right-hand side of `legacy_path = directory / row.legacy_filename` to `directory / ".no-legacy-tier"`.
   2. Run `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py` detached, as step 8 does. The two edits count as changed paths, so it selects every test tree that reads either reader (row 40). A full-suite line is acceptable here.
   3. Act only on the completion notice for the run this attempt's 6.2 started, known by the output file the Bash tool named when it started. Discard an earlier attempt's notice and output unread. Once this run completes, and before reading its result, revert both edits with `git checkout HEAD -- claude/.claude/hooks/_config.sh claude/.claude/scripts/_config.py`. Do this whatever the run shows. Then step 5's diff command exits 0.
   4. Read the pytest summary's failures against these rules:
      - **Must fail**, the legacy-file tests in the converted files:
        - `test_transcript_pr_cost_export_accounts.py`: `test_symlinked_sentinel_opts_both_accounts_into_export_together`.
        - `test_transcript_pr_cost_gh.py`: `test_symlinked_sentinel_opts_both_accounts_in_together`.
        - `test_pr_cost_section.py`: `TestSentinelMixedCase::test_uppercase_sentinel_still_enables` and `TestSentinelBlankLineThenDollars::test_judged_enabled_not_disabled`.
        - `test_transcript_cost_ledger.py`: `test_cmd_cost_ledger_record_lands_at_config_dir_default_path[legacy_file]`.
        - `test_require_worktree_for_git_writes.py`: `test_legacy_home_claude_marker_still_enforces_once_config_dir_set[legacy_file]`.
      - **May fail**:
        - any test in a PR 3 pin file: the Context's list and `test_config_parser_parity.py`;
        - any test whose id ends `[legacy_file]`, except the two Must-fail arms above;
        - 1a's twins and pins that row 17 names, `test_nudge_memory_store_audit.py`'s `test_kill_switch_suppresses_before_scan` and `test_legacy_disabled_file_alone_suppresses` among them;
        - the three `test_record_session_config_keys.py` tests M7 keeps.
      - **Any other failure**: rerun it alone with `scripts/venv-run.sh pytest <test id>` on the reverted tree. One that passes there is a site this plan missed. One that fails there too is no tier dependency, and step 8's triage handles it.
      - **A must-fail test that passes** means a reader still reads the legacy file somewhere these edits did not reach.

      Stop and report a missed site or a must-fail test that passes.
7. Inventory. Run two Greps:
   - `git grep -n -E '\.pr-cost-enabled|\.cost-ledger-enabled|"pr-cost-disclosure"|"worktree-required"' -- claude/.claude/scripts/tests/ claude/.claude/hooks/tests/conftest.py claude/.claude/hooks/tests/test_require_worktree_for_git_writes.py claude/.claude/hooks/tests/test_require_worktree_for_file_writes.py`. Every match falls in one of four places:
     - a pin or arm that M7 or M8 names;
     - a per-repo marker under a repo root's `.claude/`;
     - text that writes nothing: a docstring or comment M9 keeps, or `test_transcript_routing_guard_compute.py:2019`'s read allowlist;
     - a PR 3 pin file from the Context.
   - `git grep -n -E 'legacy_filename|legacy-filename|_write_legacy_file' -- 'claude/.claude/hooks/tests/*.py' 'claude/.claude/scripts/tests/*.py' 'claude/.claude/tests/*.py'`. It searches Python files only, because the doc `hooks/tests/config-schema-audit.md` also matches. Every match lies in a PR 3 pin file (row 42) or in `test_record_session_config_keys.py` outside the two cases M13 converts.
8. Run `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py` once. It runs the three largest test trees, so run it detached through the Bash tool's background mode and act on its completion notice. Read the output file's head for the `select-tests:` lines and its tail for the pytest summary.
   - **Expected selection.** The changed paths select `claude/.claude/hooks/tests` and `claude/.claude/scripts/tests` through `config_rows.py`'s row, `claude/.claude/tests` through its domain rule, and `test_code_file_size.py` and `test_select_tests.py`, so the stderr line reads `select-tests: running ...` (row 28). A `running the full suite` line means some path matched no rule or a global trigger changed. Stop and report its reason.
   - **Passes** means exit 0.
   - **Triage.** Reproduce each failure in a worktree at `git merge-base HEAD origin/main` before treating it as in scope, as `CLAUDE.md` directs. A failure that reproduces there is pre-existing drift: rerun it with `scripts/venv-run.sh pytest <test ids>` and report it. A failure that does not reproduce is in scope: fix it and rerun that dispatch's run set.
   - CI runs the full suite on push whatever this step selects.

## Out of scope

- **PR 2, PR 3, the routing-guard retirement and `architect_fix_plan_pilot`**, as the Context records. The routing-guard test sites convert anyway (M12).
- **Pins this PR keeps for PR 3** (M7, rows 16, 41, 42):
  - `test_transcript_pr_cost_export_accounts.py`: `test_symlinked_sentinel_opts_both_accounts_into_export_together`, `test_dangling_symlinked_sentinel_is_skipped_not_included` and `test_toml_false_overrides_a_present_legacy_sentinel_and_is_excluded`.
  - `test_transcript_pr_cost_gh.py`: `test_symlinked_sentinel_opts_both_accounts_in_together`.
  - `test_pr_cost_section.py`: `TestSentinelMixedCase`, `TestSentinelWrongValue`, `TestSentinelBlankLineThenDollars` and `_write_sentinel`.
  - `test_record_session_config_keys.py`: `test_legacy_sentinels_resolve_by_the_polarity_column`, `test_a_directory_at_the_state_file_path_counts_as_an_absent_state_file` and `test_a_state_file_the_account_cannot_read_counts_as_an_absent_state_file`.
  - `test_config_parser_parity.py`, which joins the Context's PR 3 pin files as 1a's row 26 listed it.
  - the two `legacy_file` arms M8 adds.

  PR 3 deletes or rewrites each one with the legacy tier. The three that assert the default outcome pass whatever the code does once the tier is gone. The two counts-as-absent tests observe the tier itself, so a row cannot replace their legacy file. What an unusable state file should show once the tier is gone is PR 3's decision (G1).
- **1a's twins and pins** (row 17): `test_advance_past_commit_stall.py`'s `test_kill_switch_disables`, `test_restore_authorization_boundary_on_compact.py`'s `test_kill_switch_silences_only_the_boundary_text` and `test_config_row_true_outranks_the_legacy_kill_switch_file`, and `test_nudge_memory_store_audit.py`'s `test_kill_switch_suppresses_before_scan` and `test_legacy_disabled_file_alone_suppresses`. They stay as 1a's plan left them, and its § "Out of scope" lists its other stay sites.
- **Per-repo markers** (rows 19, 20): `opted_in_home` and `:243` in `test_require_worktree_for_file_writes.py`, `:332` in `test_require_worktree_for_git_writes.py`, the repo fixtures in `hooks/tests/conftest.py`, `_cursor_gate_matrix_helpers.py`, `test_cursor_adapter_gate_matrix_leading_cd.py` and `_cursor_payloads.py`.
- **Text that writes nothing**: `test_transcript_routing_guard_compute.py:2019`'s read allowlist, which PR 3 edits when the reader stops probing the file, and every docstring or comment M9 keeps.
- **Inline row writes already present** (row 15) and the 1a files' own inline writes. They already write rows, and moving them onto the helper would widen the diff beyond the change (Axis 4), as 1a decided for its files.
- **Identifier renames** (M9). PR 3 rewords the production prose these names mirror and can rename them with it.
- **A symlinked `claude-config.toml`** (row 37). The guard checks only `config_dir`, so a row appends through a symlinked file wherever it points, a real config directory included. No file that calls the helper, today or after this PR, creates such a link (row 47). `docs/config-file.md` § "Per-account isolation" tells users to create each account's file as a regular file, never a symlink to another account's copy (row 48).
- **A case-variant spelling of a real config directory** (row 49). On a case-insensitive filesystem the guard accepts a path such as `Path.home() / ".Claude"`, which reaches the real `~/.claude`. No caller spells a config directory that way.
- **Hand writes outside the helper.** The guard covers `append_config_rows` alone. Examples that write without it: the two `legacy_file` lambdas M8 adds, `_write_sentinel` in `test_pr_cost_section.py`, and row 15's inline `claude-config.toml` writes. Guarding them would take a second guarded writer for legacy files and moving row 15's writes onto the helper, which the inline-row-writes bullet above already leaves out (Axis 4).
- **`test_transcript_routing_guard_compute.py`** is not edited. Its `_enable_pr_cost` calls convert through the helper, and its `_write_noisy_config_state_file` call through M6.
- **No doc, design-decision or `CHANGELOG.md` edit.** No hook, script or documented behavior changes (M12). This PR meets 1a's PR 3 prerequisite that PR 1b merge first, and the rest of that list stays PR 3's.
