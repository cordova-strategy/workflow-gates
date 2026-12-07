# Default `worktree_required` to on

## Context

Goal: make worktree enforcement on by default, so every stow consumer's main working tree denies git writes unless they opt out per repo.

Ask: "What if we have PR 2 default it on? I think it's standard practice to use worktrees now especially with agents and users can always opt out of worktrees if they want - that feature already exists" and "I just don't want this to be so complicated. I don't want to complicate the migration. I am fine if stowed users suddenly have worktree required as default true"

This is PR 2 of the sentinel-removal series (tracker #1524). It replaces the earlier notice-plus-migration scope for PR 2, which the engineer's second quote rules out. PR 3 (remove the legacy read tier) and PR 4 (final cleanup) follow.

## Approach

Make `worktree_required` an ordinary `config-dir` bool whose default is `true` and which has no legacy file (row 21). Both resolvers then read only the resolved config dir and fall to the default `true` when it holds no row, with no resolver change (row 2). One code line changes: `_lib_worktree_enforcement_active` treats only an explicit `false` as off, so an unresolvable config dir stays enforced (row 23). The rest of the diff corrects the comments, deny text, docs and tests that describe the old row. Code that only the old row reached stays for PR 3 to remove.

- Schema: one row changes, with the header lines that name it (M1).
- `_lib.sh` (M2):
  - The enforcement `case` changes.
  - The deny's shared parenthetical drops its false claims, keeps its `config-get.sh` pointer, and points to README for turning enforcement off.
  - The deny's exemption sentence becomes one shared constant addressed to the engineer, which says a sentinel overrides the opt-out.
  - The stray-marker hint stops saying that removing the file ends enforcement.
- Comments that give this key its old row's properties are reworded in the code files this PR edits (M3).
- Tests change under five rules keyed by test name, with new pins, the eval fixture and its pin, and the size table's ceilings (M4).
- Docs describe default-on and the two ways out (M5):
  - The README template, this checkout's marker and `.gitignore` stop saying the sentinel activates enforcement.
  - Three design records get supersession notes.
  - `branch-management`'s skill body stops calling enforcement opt-in and starts its branch flow from `worktree-ensure.sh`.
- Paths that no real row reaches any more stay unchanged, and M6 lists what they leave untested (M6).

Alternatives weighed:
- **Flip only the `default` cell** (round 1's plan). Rejected: a `presence-enables` key never reads its default, because an absent legacy file returns `false` (`_config.sh:674-678`, `_config.py:295-296`). The flip would change nothing.
- **Keep the legacy file and make both resolvers read the default.** Rejected: it changes both resolvers, and row 21 accepted the row change, which changes neither.
- **Flip the legacy polarity to `presence-disables`.** Rejected: an existing `~/.claude/worktree-required` would then turn enforcement off.
- **Keep `config-dir-or-home` with default `true`.** Rejected: `$HOME/.claude` with no row would OR `true` into every account whose config dir is elsewhere, so a config-dir `false` could never turn enforcement off there. That interaction is what made round 1's plan complicated.
- **Delete the union, the home probe and the legacy arms now.** Rejected on cost: deleting them also deletes their synthetic-row tests and adds to an already large diff (see `Projected diff:`). Row 26 covers only the legacy-file migration code. PR 3 removes these with it, and under M1 no real row reaches them (row 6).
- **Retarget the real-row tests of those paths to a synthetic row.** Rejected: PR 3 deletes the code they test. M6 lists the paths left untested until then.
- **Seed a `worktree_required = false` row in `isolated_home` to keep the old test baseline.** Rejected: row 11.
- **Leave exit 2 as "not enforced".** Rejected: row 23.
- **Edit the two still-enabled messages.** Rejected: row 24, and no real row reaches them under M1 (row 6).
- **Name `config-set.sh worktree_required false` in the deny.** Rejected for friction, not as a control. The control on an agent running that command is the `ask` rule at `settings.json:46`, which prompts the engineer. The README pointer reaches the command in one read, while naming it would put a `config-set.sh` literal in `_lib.sh`, which `test_config_set_doc_call_sites.py` reads, before that test's expected sites move in Dispatch 2.
- **Move the `config-get.sh worktree_required` pointer from the deny to README.** Rejected: a consumer whose `false` row did not take meets the deny first, and the merge-base constant already carries the clause.
- **Exempt a work tree rooted at `$HOME`, as `_lib_autonomous_shipping_root_for_cwd` (`_lib.sh:3379-3402`) does for its hooks.** Rejected: row 38.
- **Blank `worktree_required`'s prompt-description, as the other default-`true` keys have.** Rejected: row 37.

### Assumption ledger

**Root:** A stow consumer's main working tree is protected from concurrent-session clobbering only once they opt in. The goal makes it protected by default, with the per-repo opt-out and the machine-level key as the ways out.

**Givens:**
- G1. `claude/.claude/**` goes live on `git pull` with no guaranteed `install.sh` or `migrate-legacy-config.sh` re-run (`config-keys.psv:65-68`; repo `CLAUDE.md` § "Working in this repo"). Reason: the repo's stow distribution model, which this plan does not change.
- G2. Each consumer's `claude-config.toml`, legacy sentinel files and per-repo `.claude/worktree-optout` and `.claude/worktree-required` files are that machine's or repo's own state. Reason: their owners hold them, and this repo writes the state file only through its sanctioned writers (`docs/config-file.md:249`).

**Mechanisms:**
- **M1. Replace the schema row.** `config-keys.psv:86` keeps its key, type, human-name, docs-anchor and prompt-description. Its other six columns become `true|config-dir|false|config-dir||`: default `true`, resolution `config-dir`, probe `false`, import `config-dir`, and an empty legacy filename and polarity.
  - The header comment stops naming this key as the `config-dir-or-home` row. At `:28-31`, `config-dir-or-home` has no current row. At `:42-46`, the `config-dir-or-home` bullet goes, "three reason categories" becomes "two", and the next bullet names its keys without leaning on the removed one.
  - `docs/config-file.md:63`'s table row moves in the same dispatch, because `test_doc_counts.py:792-818` compares it with the schema.

  anchors: root, row2, row5, row14, row21, row22
- **M2. Enforcement code and deny text (`_lib.sh`).**
  - In `_lib_worktree_enforcement_active`, the `case` at `:3355-3365` keeps one arm, `1) return 1 ;;`. Every other status falls through to the opt-out check, the shape `_lib_round_consult_gate_disabled` uses (`:5577-5581`).
  - Its header (`:3332-3344`) and inline comment (`:3349-3353`) state the current markers:
    - A committed `.claude/worktree-required` always enforces.
    - The `worktree_required` key is on by default, and only an explicit `false` turns it off.
    - The per-repo opt-out exempts the repo from the key only.
    - The filesystem-error sentence covers the two repo-level `[ -f ]` checks only.
  - `_LIB_WORKTREE_REQUIRED_UNION_EXPLANATION` (`:3325-3330`) becomes `_LIB_WORKTREE_ENFORCEMENT_EXPLANATION` at its definition and its nine uses in the two hooks. Its comment drops "config-dir-or-home union". Its text becomes `(the worktree_required config key, which is on by default, or a committed .claude/worktree-required; config-get.sh worktree_required prints the key's resolved value and any malformed-line warning, and the engineer turns enforcement off as claude-config README 'Worktree enforcement' describes)`.
    - The text drops the two false claims row 8 names, and every deny gains a pointer to both ways out.
    - It keeps the merge-base text's read-only `config-get.sh worktree_required` pointer, the one place a consumer sees why a `false` row did not take (row 43).
    - It names no `config-set.sh` command, for the reason the Alternatives bullet on that command gives.
    - Git-writes' main-tree deny (merge-base `:477`) drops its own closing "See claude-config README 'Worktree enforcement' for details.", which the constant now carries.
  - A new `_LIB_WORKTREE_OPTOUT_DEFER_TO_ENGINEER`, defined after the explanation constant, holds `Only the engineer can exempt this repo, by creating .claude/worktree-optout, which has no effect while .claude/worktree-required exists. Do not create it yourself.`
    - It replaces the seven `To exempt this repo from machine-level enforcement, add .claude/worktree-optout.` sentences row 31 lists, as `${_LIB_WORKTREE_OPTOUT_DEFER_TO_ENGINEER}`. The other two deny sites, `file-writes:162` and `git-writes:468`, carry no such sentence and gain none.
    - The sentinel clause tells the engineer in a repo that commits the sentinel, this checkout included, why the opt-out would not help.
    - Its one-line comment says every worktree-enforcement deny that names the per-repo opt-out uses it, and only the engineer creates that file.
  - `_lib_stray_marker_hint`'s text (`:3655`) becomes ` Note: .claude/worktree-required is present but untracked, and while it exists no opt-out can exempt this repo. Commit it if intentional. If it was created by accident, remove it, which returns the repo to the worktree_required key, on by default.` Its header's "(the normal opted-in case)" (`:3644`) becomes "(the normal committed case)".
  - Text constraints (row 44):
    - The hint keeps "present but untracked".
    - No other new deny text contains "untracked".
    - File-writes' main-tree deny keeps "Write the file at its worktree path instead".
    - No comment names either constant, so Verification step 4's counts hold.

  anchors: row8, row15, row23, row29, row31, row43, row44
- **M3. Comments in the code files this PR edits.** Each comment that gives `worktree_required` a property of its old row, or calls enforcement opt-in, states one current fact instead:
  - `_config.sh:724-726` and `_config.py:321-323`: `worktree_required` fails closed to `"true"` here. The default clause goes, and the sentence on the other three keys stays.
  - `_config.sh:802-806`: a `true` LEGACY_PROBE forces `"true"` whatever DEFAULT says, and no current row sets one. "Every other key's DEFAULT" becomes "Every key's DEFAULT".
  - `_config.sh:853-856`: drop "the same invariant _lib_worktree_enforcement_active already preserves today".
  - `_config.sh:1113-1115`: drop "and equals the safe value only for worktree_required".
  - `_config.py:418-419`: no current row carries `legacy_probe_on_resolution_failure: true`.
  - `require-worktree-for-git-writes.sh:5-8` and `require-worktree-for-file-writes.sh:5-8`: the machine-level marker is the `worktree_required` key, on by default, and the opt-out exempts the repo from that key only.
  - `require-worktree-for-git-writes.sh:56-57`: "or remove the machine-level sentinel" becomes "or turn the machine-level `worktree_required` key off". Write no `config-set.sh` literal, because `test_config_set_doc_call_sites.py:3-4` reads every `claude/.claude/hooks/*.sh`.
  - `require-worktree-for-file-writes.sh:82-83`: "a repo that has opted into worktree discipline" becomes "a repo where worktree discipline is active". At `:135`, "machine sentinel" becomes "machine-level key".
  - `nudge-worktree-anchor.sh:28`: "(opted in, no worktree yet)" becomes "(enforced, no worktree yet)". At `:117-118`, the hook follows `_lib_worktree_enforcement_active`: enforcement is on by default, off where the key is `false` or the repo opts out, and always on with a committed sentinel. At `:153`, "Opted in, but no worktree yet" becomes "Enforced, but no worktree yet".

  anchors: row7
- **M4. Tests.** No fixture-wide baseline (row 11). Five rules, a fixture change, new pins, one eval fixture and the size table's ceilings. The known sites come from Grep (row 17), and Verification steps 1 and 8 check them.
  - Locating sites: every line number in M4 is a merge-base locator, which the dispatch re-locates as Critical files' lead says.
  - (a) **Sample key.** A test that uses `worktree_required` only as a default-`false` key, or as a `presence-enables` key whose legacy file it reads, switches to `permission_prompt_tracking` (`config-keys.psv:87`: default `false`, `config-dir`, legacy file `track-permission-prompts`). Known sites: `test_config_lib.py:276-290`; `test_config_py.py:155-158`, `:518-529`; `test_config_get.py:34-38`; `test_config_parser_parity.py:319-328`; `test_install_sh_sentinel_inventory.py:425-436`. `test_record_session_config_keys.py:1092-1105` switches to the `config-dir` `presence-enables` row that `:692` already picks.
  - (b) **Unreachable path.** Delete each test below, which reaches a path row 6 lists through this key's real row. Delete each one by name, from its decorator through its last line. Delete a banner comment only together with its whole class, and keep two blank lines before whatever follows. A test that drives such a path with a synthetic row or record stays.
    - `test_config_lib.py`:
      - `TestLegacyProbeOnResolutionFailure::test_worktree_required_probes_home_legacy_file_on_resolution_failure` (`:484-489`). The class stays.
      - `TestUnionSemantics`, the whole class with its banner (`:519-553`).
      - `TestHomeOnlyFallbackBranchSchemaRowCallCount`, the whole class (`:1056-1085`).
      - `TestUnionBranchLocationValueFailure::test_location_value_failure_resolves_worktree_required_to_enabled` (`:1143-1166`).
      - `TestMemoizationUnionBranch::test_union_branch_memoizes_and_override_call_does_not_pollute_it` and `::test_internal_failure_fail_safe_is_not_memoized` (`:2310-2397`).
      - `TestMemoizationUnionBranch::test_union_branch_fail_safe_when_only_primary_location_fails` (`:2466-2495`).
      - `TestMemoizationHomeOnlyFallbackBranch`, the whole class (`:2649-2723`).
    - `test_config_py.py`: `TestConfigValue::test_config_dir_override_skips_the_config_dir_or_home_union`, from its `@pytest.mark.parametrize` (`:185-206`).
    - `test_config_parser_parity.py`: `TestLegacyFileFixtureParity::test_legacy_probe_on_resolution_failure` (`:371-381`).
    - `test_config_set.py`: `test_row_written_but_overridden_by_a_home_legacy_sentinel_names_that_file_and_when_it_counts` (`:336-361`).
    - `test_install_sh_machine_level_opt_ins.py`: `TestDisableStillEnabledReport::test_disabling_at_config_dir_with_surviving_home_legacy_file_reports_still_enabled` (`:434-456`).
    - `test_install_sh_sentinel_inventory.py`: `TestReportSentinelInventory::test_worktree_required_falls_back_to_home_legacy_probe_on_resolution_failure` and `::test_config_dir_or_home_union_prints_home_value_when_it_differs` (`:523-567`).
    - `test_migrate_legacy_config.py`: `test_real_pty_stdin_still_imports_the_fail_closed_direction_value` (`:756-780`) and `TestEnforcementCriticalDirectionAwareImport::test_worktree_required_legacy_presence_imports_with_no_gate` (`:802-812`).
    - `test_record_session_config_keys.py`: `test_config_dir_or_home_key_keeps_the_union_a_gate_sees` (`:708-723`).
    - `test_require_worktree_for_git_writes.py`: `TestMachineMarkerUnderConfigDir::test_legacy_home_claude_marker_still_enforces_once_config_dir_set` (`:1204-1228`).
    - `test_require_worktree_for_file_writes.py` has nothing to delete under this rule. It has no legacy-file test, and its only union test (`:344-360`) is P7's to invert.
    - Two more tests go because M1 makes them moot: each asserts an outcome the default now gives on its own. They are `TestReportSentinelInventory::test_config_dir_or_home_union_prints_no_home_line_when_config_dir_unset` (`test_install_sh_sentinel_inventory.py:569-584`) and `TestMachineMarkerUnderConfigDir::test_config_dir_marker_takes_precedence_over_legacy` (`test_require_worktree_for_git_writes.py:1230-1244`).
  - (c) **Enforcement off as setup.** A test that needs enforcement off only as setup uses `repo_with_optout`, or the new `machine_optout_home`. Known sites:
    - `test_nudge_worktree_anchor.py`:
      - `test_silent_when_enforcement_inactive` (`:95-107`) uses `repo_with_optout`, and its docstring says the repo opts out.
      - `test_enforcement_inactive_also_re_arms` (`:330-339`) uses `repo_with_optout` with a live linked worktree added, as `:98-103` adds one. Without it, the no-linked-worktree branch (`nudge-worktree-anchor.sh:152-157`) also re-arms, so the test would pass whether or not the inactive branch does.
    - `test_marker_worktree_keying.py:185-196`. It also gains a live non-review linked worktree, so it reaches `marker.sh`'s refusal branch (`marker.sh:177-210`) as `test_denies_from_main_tree_when_worktree_exists` (`:83`) does.
    - `test_cursor_adapter_gate_matrix_leading_cd.py:98-103`: the `worktree-git-writes` family's setup also writes `.claude/worktree-optout` into `world.clean_repo`, so a shim that judges the wrong repo still gets `allow` against the reference's `deny`. That setup function lives in this file, and the shared `_require_worktree_sentinel` stays as is.
  - (d) **Inverted.** A hook or gate test asserting that a repo with no marker is not enforced asserts enforcement instead, renamed for the default. Known sites:
    - `test_require_worktree_for_git_writes.py`: `test_no_sentinel_allows_commit` and `test_no_sentinel_allows_push` (`:41-45`), and `test_neither_marker_allows` (`:1171-1173`).
    - `test_require_worktree_for_file_writes.py`: `test_no_sentinel_allows_edit` and `test_no_sentinel_allows_write` (`:35-42`), and `test_neither_marker_allows` (`:321-324`).
    - `test_lib_config_gates.py:127-136` and `:173-178`.
    - The two `test_optout_alone_is_inert` tests (`git-writes:1175`, `file-writes:326`) keep `allow` and are renamed for the opt-out exempting the repo from the default.
    - `test_sentinel_as_directory_treated_as_unopted` (`git-writes:334-347`) becomes: a directory at `.claude/worktree-required` plus `.claude/worktree-optout` allows. A real sentinel would override the opt-out, so the allow proves the directory does not count.
  - (e) **Old-row statements.** Every other assertion, expectation, docstring or comment that states the old row states the new one. Known sites:
    - `test_config_py.py`:
      - `:72-79` (P10) and `:86-101` (add `"worktree_required": "true"`).
      - `:276-287` and `:537-540`: drop "unlike worktree_required".
      - `:347-358` and `:440-500`.
    - `test_config_lib.py`:
      - `:383-388`, `:704-760`, `:1179-1190`, `:2581-2584` and `:2886-2898`.
      - `:475-480`, the banner of `TestLegacyProbeOnResolutionFailure`, which after rule (b) covers only the synthetic probe-`false` side.
      - `:1891-1906`: its expected rows also drop `worktree_required`, which the call excludes.
      - `:2299-2306`, the banner of `TestMemoizationUnionBranch`. After rule (b) the class holds only its two probe-`false` fail-safe tests, so the banner drops its claim to cover the OR comparison and memoization on success.
      - `:2400-2401` and `:2438-2439`, the docstrings of `test_probe_false_union_key_fail_safe_is_not_memoized` and `test_probe_false_union_key_fail_safe_when_only_primary_location_fails`. Each names a test rule (b) deletes, so each states its own property instead. The `:2438-2439` rewrite keeps the deleted sibling's reason for stubbing only the primary location (`:2469-2474`): other union failure tests fail both locations and cannot tell `||` from a flipped `&&`.
      - `:2604-2608`, the docstring of `test_internal_failure_resolves_value_and_exit_code_for_critical_and_noncritical_keys`.
    - `test_config_get.py:47-50` and `test_config_parser_parity.py:661-664`.
    - `test_migrate_legacy_config.py:544-549`, `:783-789`, `:898-906`.
    - `test_install_sh_machine_level_opt_ins.py`: the class docstring at `:426-432`, and `:461-463`, whose "the test above" rule (b) deletes.
    - `test_lib_config_gates.py:103-112`, and `:205-209`, the docstring of `test_active_when_config_keys_psv_unreadable`, which drops its comparison with the exit-2 tradeoff that row 23 removes.
    - `test_require_worktree_for_git_writes.py`: `TestMachineMarkerUnderConfigDir`'s class docstring, and `test_config_dir_marker_plus_optout_allows`'s docstring (`:1247-1253`), whose pairing no longer proves row detection because the default denies too. That class exists only in this file.
    - `claude-skills/skills/tests/test_per_account_path_contracts.py:51-54` (row 39): `~/.claude/worktree-required` is the retired legacy file, which no reader resolves for the key.
    - The truncated-row fixtures that spell `worktree_required|bool|false|config-dir-or-home` (`test_config_get.py:52`, `test_config_lib.py:390`, `test_config_parser_parity.py:670`, `test_config_set.py:420`) stay, because truncation reads none of the cut columns.
  - **Fixtures (`conftest.py`).**
    - `_enable_worktree_required` (`:631-632`) becomes `_set_worktree_required(config_dir, value)`, and `user_marker_home` calls it with `"true"`. Its other importer, `test_require_worktree_for_git_writes.py`, changes its import (`:29`) and its two surviving calls: `:1193` in `test_machine_marker_under_config_dir_enforces` and `:1255` in `test_config_dir_marker_plus_optout_allows`.
    - A new `machine_optout_home` calls it with `"false"` on `isolated_home / ".claude"`. Its docstring says it turns enforcement off only while `CLAUDE_CONFIG_DIR` is unset, which `isolated_home` ensures.
    - `non_opted_repo`'s docstring (`:627`) says the repo has no repo-level marker and is enforced by the default. `repo_with_optout`'s (`:644-645`) says the opt-out exempts the repo from the machine-level key.
    - A new `_OPTOUT_DEFER_TO_ENGINEER_TEXT`, beside `_DEFER_TO_ENGINEER_TEXT` (`:201-202`), spells out M2's exemption sentence rather than reading `_lib.sh`.
    - A new `_names_optout_outside_the_deferral(text, repo_path)` returns whether `worktree-optout` appears in `text` once that sentence and `repo_path` are removed. Its shape is `_names_unlock_outside_the_deferral` (`:213-217`).
  - **New pins.** Verification step 3 names the mutation each must fail. P6-P8 request `isolated_home`, so a developer's own `claude-config.toml` cannot decide them. There is no P13, which left this plan with row 35.
    - P1, `test_lib_config_gates.py`: active with no row at either location, with `CLAUDE_CONFIG_DIR` distinct from `$HOME/.claude` (rule d's `:127-136`).
    - P2, `test_lib_config_gates.py`: inactive with a `false` row at the config dir while `$HOME/.claude` holds a `true` row and the legacy `worktree-required` file (rewrite of `:138-153`).
    - P3, `test_lib_config_gates.py`: active with a relative `CLAUDE_CONFIG_DIR` while `$HOME/.claude` holds a `false` row (rewrite of `:155-171`).
    - P4, `test_lib_config_gates.py`: active with `HOME` empty and a relative `CLAUDE_CONFIG_DIR` (rule d's `:173-178`).
    - P5, `test_config_parser_parity.py`: both readers give `true` with no row, and `false` for a config-dir `false` row beside a `$HOME/.claude` `true` row and legacy file (rewrite of `test_config_dir_or_home_union_disagreeing_locations`, `:356-369`). The test spells the legacy file as the literal `worktree-required`. `_write_legacy_file` (`:305-315`) takes the name from the schema, which M1 empties, so it would touch the directory and plant nothing.
    - P6, each hook test file: `non_opted_repo` with no row denies (rule d).
    - P7, each hook test file: a config-dir `false` row beside a `$HOME/.claude` `true` row allows (inversion of `git-writes:1266-1285` and `file-writes:345-360`).
    - P8, each hook test file's `TestMachineLevelMarker`: `non_opted_repo` under `machine_optout_home` allows.
    - P9, `test_config_set.py`: a `false` write under a diverged config dir beside a `$HOME/.claude` `true` row exits 0, prints `false`, and leaves `worktree_required = false` as the account dir's bytes (rewrite of `:310-334`).
    - P10, `test_config_py.py:72-79` and `:86-101` (rule e). `:72-79` asserts all six changed columns, adding a hand-typed `row.legacy_import_locations == "config-dir"`, a column no assertion reads today.
    - P11, `test_install_sh_machine_level_opt_ins.py`: with no row, `n` at "Keep it enabled? [Y/n]" writes `worktree_required = false`, and the test asserts that prompt text (rewrite of `test_worktree_required_key_written_on_y`, `:309-317`).
      - The dispatch renames `test_disabling_at_config_dir_with_home_state_file_row_reports_generic_fallback` (`:478-503`) for a `$HOME/.claude` `true` row no longer keeping the key on. It asserts "→ disabled", asserts no "still resolves ENABLED", and its docstring says so.
    - P12, `test_install_sh_sentinel_inventory.py:397-410`: an absent row reports `true (source: default)`.
    - P14, each hook test file: one parametrized test over every deny site that names the opt-out. Each reason contains `_OPTOUT_DEFER_TO_ENGINEER_TEXT`, and `_names_optout_outside_the_deferral` is false for it. A reword or a new deny site that tells the agent to create the opt-out then fails a test (row 29).
      - Git-writes sites: merge-base `:376`, `:421`, `:432`, `:457` and `:477`. File-writes site: `:173`.
      - Each case also asserts the phrase row 47 gives for its site, which only that site's deny emits, so a case whose command reaches another deny fails.
      - File-writes `:150` is left out, because its comment (`:144`) says no test reaches it deterministically.
    - P15, new `evals/test_run_skill_evals.py`: in the project each of `build_temp_project` and `build_dispatch_project` returns, `git ls-files --error-unmatch .claude/worktree-optout` succeeds and `git diff --cached --name-only` does not list it, so the file is in the initial commit.
      - The test sets `tempfile.tempdir` to `tmp_path` with `monkeypatch.setattr`, because both builders call `tempfile.mkdtemp` and `tempfile.gettempdir` caches its first answer, so setting `TMPDIR` alone may not redirect them.
      - It imports the module as `evals/test_replay_bench_arms.py:12` does.
  - **Eval fixtures.** `evals/run_skill_evals.py`'s `build_temp_project` and `build_dispatch_project` write an empty `.claude/worktree-optout` beside `settings.json`, as `evals/replay_bench/tasks.py:453` does (row 27). In each builder the write comes before its `git add -A` and initial commit (`build_temp_project` calls them through `seed_temp_project_git`, `:206-208`; `build_dispatch_project` runs them at `:395-397`). The file is then tracked from the initial commit, and it stays out of the staged diff `seed_temp_project_git` builds (`:209-210`).
  - **Size table (`code-file-size-exceptions.toml`, row 45).**
    - Write each row's `ceiling` from the value `test_code_file_size.py` prints, once Dispatch 1's edits are in and before its `/code-review`, in Verification's order.
    - A later edit that changes a listed file's line count, a `/code-review` fix included, rewrites only that file's ceiling.
    - A later base sync, `/ready-for-review`'s included, rewrites each listed ceiling from the values the check prints, as the table's conflict rule says (`code-file-size-exceptions.toml:19-24`).
    - A file that ends at or under 1,000 lines loses its row.
    - `test_config_lib.py`'s `seam` names `TestUnionSemantics`, which rule (b) deletes, so `TestLegacyPrecedence` replaces it.

  anchors: row6, row11, row17, row27, row29, row45, row47
- **M5. Docs.**
  - `docs/config-file.md`, in Dispatch 1 with M1. Each sentence that names `worktree_required` as the union key, the probe key or a key with a legacy file states the new row:
    - `:63`: the row reads `bool`, `true`, `config-dir`.
    - `:114-132` becomes one paragraph. A `config-dir-or-home` key ORs the config dir with `$HOME/.claude`, and no current row uses it. When the config dir cannot be resolved, every key reports "unresolvable" and its caller picks the fail direction (`claude/.claude/hooks/tests/config-schema-audit.md`).
    - `:153`: "the five keys" becomes "the four keys".
    - `:165-169`: the direction-aware import covers the three enforcement-critical keys that have a legacy file, so `worktree_required=true` leaves the list. `:249`'s "the four enforcement-critical keys", about the same import, becomes "the three enforcement-critical keys that have a legacy file".
    - `:182-194`: the scaffold list adds `worktree_required`, and "all six keys'" becomes "all seven keys'".
    - `:205-212`: the bold sentence becomes: `worktree_required` has no legacy file, so `$HOME/.claude/worktree-required` is no longer read for the key, imported or offered for deletion. The load-bearing rationale goes. ("For the key", because in a work tree rooted at `$HOME` that path is the repo's own sentinel, row 42.)
    - `:272`: drop the sentence about `worktree_required` as the union key.
    - `:310-313`: the union key has no current row.
  - `claude/.claude/hooks/tests/config-schema-audit.md:36-69`, in Dispatch 1: resolution `config-dir`, probe `false`, and import `config-dir` with no legacy predecessor. On resolution failure `_config_enabled` exits 2 and `_lib_worktree_enforcement_active` enforces (M2). A committed sentinel still enforces.
  - `README.md` § "Worktree enforcement":
    - `:298`: enforcement is on in every repo by default, through `worktree_required`'s default `true`. A committed `.claude/worktree-required` keeps it on whatever any opt-out says. The legacy-location sentence goes, and the paragraph ends with a link to "Turning enforcement off".
    - `:306-308`: the heading becomes "Requiring enforcement for every contributor". A lead sentence says committing the sentinel makes enforcement travel with the repo, so no contributor's opt-out or machine-level `false` turns it off there.
    - `:313-324`, the snippet: the heredoc's comment says the file keeps enforcement on in this repo whatever any opt-out or machine-level `false` says. The commit message becomes "Require Claude Code worktree enforcement for every contributor".
    - `:342` moves to the end of that subsection and says deleting `.claude/worktree-required` returns the repo to the machine-level key, which is on by default.
    - `:362-370`, the global-excludes paragraph and its snippet, move to the end of "Working inside a worktree", because every enforced repo gets a `.claude/worktrees/`. "Machine-level enforcement produces an untracked `.claude/worktrees/` directory in *every* repo you open, not just ones you've configured" becomes "Enforcement produces an untracked `.claude/worktrees/` directory in every repo you open". The rest of the advice stays.
    - `:344-360` becomes "#### Turning enforcement off" (no file links to the old heading). In this order:
      - The per-repo opt-out snippet comes first. After `touch`, it adds `.claude/worktree-optout` to the exclude file git reports, with these three lines:

        ```bash
        f=$(git rev-parse --git-path info/exclude)
        mkdir -p "$(dirname "$f")"
        grep -qxF .claude/worktree-optout "$f" 2>/dev/null || echo .claude/worktree-optout >> "$f"
        ```

        The lines take the shape of README's own global-excludes snippet (`:365-367`) and `findings-path-suffix.sh:27-28`. A sentence says this keeps the file untracked, because a committed opt-out exempts every collaborator.
      - Three sentences cover the repos where `worktree-ensure.sh` cannot make a worktree (row 28):
        - Where the repo has no remote, such as after a fresh `git init`, the opt-out is a way out.
        - Where a remote was added without a clone, `git remote set-head origin --auto` sets `origin/HEAD` and keeps enforcement.
        - For a branch checked out in the main tree, or a local branch with no worktree, the script's own output names the next step.
      - A `$HOME` that is itself a git work tree (rows 38, 42):
        - Git and file writes in its main tree are enforced, except file writes under `~/.claude/` or `$CLAUDE_CONFIG_DIR`.
        - Its main tree is every directory under `$HOME` outside a nested repo, so `git init` and `git clone` from there are denied too.
        - Its opt-out is `$HOME/.claude/worktree-optout`. A `~/.claude/worktree-required` there is that repo's own sentinel, which the opt-out cannot override, so removing that file is the step that lets the opt-out take effect.
      - The machine-wide switch, `~/.claude/scripts/config-set.sh worktree_required false`, sits on its own line in a `bash` block and replaces the `true` command (row 12). It acts on the config dir the shell resolves, so an account with its own `CLAUDE_CONFIG_DIR` runs it in that account. `./install.sh` offers the same switch (row 37).
      - A committed `.claude/worktree-required` overrides both.
  - `docs/hooks.md`:
    - At `:159-160`, "opt-in per repo or per machine" becomes "on by default, and a repo opts out with `.claude/worktree-optout`", and "an opted-in checkout" becomes "an enforced checkout". `:160`'s "(same sentinel files)" becomes "(the same key, opt-out and sentinel)".
    - At `:210`, "an opted-in repo with no worktree yet" becomes "an enforced repo with no worktree yet".
    - At `:441`, both mentions of `worktree_required` go: "a presence-only key (`worktree_required`)" becomes "a plain bool key", and the comparison with its union goes. The line keeps "opt-in", so Verification step 6 relies on it naming no `worktree_required`.
  - `SECURITY.md:9`: "an opt-in hook" becomes "a hook, on by default,".
  - `.claude/worktree-required`, this checkout's committed marker (row 39): `:3-6` say the file keeps `require-worktree-for-git-writes.sh` and `require-worktree-for-file-writes.sh` enforcing in this repo whatever any opt-out or machine-level `false` says. `:13` says deleting it returns the repo to the `worktree_required` key, which is on by default.
  - `.gitignore:11`: "(activates worktree enforcement)" becomes "(keeps worktree enforcement on whatever any opt-out says)". The old clause is false under M1, because the default already enforces.
  - `claude-skills/skills/branch-management/SKILL.md`:
    - `:151`: delete "It's opt-in, and " and capitalize the next word, so the sentence reads "It doesn't stop those same commands inside a worktree you're already anchored in." The edit touches no citation (row 32).
    - `:47-59`, "Branch from a fresh default" (row 40): the section opens by saying that where worktree enforcement is on, as it is by default, `worktree-ensure.sh` (below) creates the branch in a linked worktree from the default tip, so start there. The `checkout`/`pull` commands follow as the flow for any other repo. The closing sentence that says a linked-worktree branch skips those commands (`:56-59`) goes, because the opening now says it. The section holds no citation (`.claude/rules/citation-grammar.md`), and the edit adds none.
  - `docs/design-decisions/worktree-required-sentinel.md`: a `**Superseded in part by [README § "Worktree enforcement"](../../README.md#worktree-enforcement) (<commit date>):**` note goes immediately under the provenance line (row 10). The record's body stays. The note states:
    - `worktree_required` defaults to `true` and reads only the config dir, so every repo is enforced unless it carries `.claude/worktree-optout` or the key is `false`.
    - The reason: worktrees are standard practice for agent sessions, and the per-repo opt-out already exempts a repo with no concurrent-session race.
    - The legacy `~/.claude/worktree-required` file no longer counts as the machine-level switch, and `$HOME/.claude` is no longer unioned with the config dir.
    - A committed sentinel still overrides both ways out, and the rest of the record stands.
  - `docs/design-decisions/sentinel-config-consolidation.md`: a second note follows the one at `:5`, headed `**Superseded in part by [`docs/config-file.md` § "Resolution precedence"](../config-file.md#resolution-precedence) (<commit date>):**`. It states:
    - `worktree_required`'s row has no legacy columns, so `:23`'s "Every schema row keeps its `legacy-filename`/`legacy-polarity` columns" no longer holds for it.
    - `worktree_required` no longer takes part in `:32`'s import step, because it has no legacy-derived value.
    - Dropping that file cannot disable enforcement, because the key now defaults to `true`.
    - Everything else in the record stands.
  - `docs/design-decisions/sentinel-promotion-criterion.md` (row 37): a `**Superseded in part by [README § "Worktree enforcement"](../../README.md#worktree-enforcement) (<commit date>):**` note goes immediately under the provenance line. The note states:
    - `worktree_required` now defaults to `true` and keeps its install prompt, so it fails leg 2. The closing paragraph's statement that `worktree-required` satisfies both legs no longer holds.
    - The prompt stays because it is the key's only interactive off switch, and `TestRealPtyTTYSpoofCanary` (`test_install_sh_machine_level_opt_ins.py:387-423`) needs a promptable enforcement-critical key.
    - Everything else in the record stands.
    - The note goes here, not as a sentence in the `worktree-required-sentinel.md` note, because `.claude/rules/design-decisions.md` "Supersession" puts it on the record a later decision overturns. A sentence elsewhere would leave this record's closing paragraph contradicting M1 with nothing beside it.
  - `CHANGELOG.md`: one `[Unreleased]` → `### Changed` entry (rows 13, 18) that cites `` `README.md` § "Worktree enforcement" `` for current behavior and the commands. Each statement is its own sub-bullet:
    - Bold lead: worktree enforcement is on by default for every stow consumer at `git pull`, and `worktree_required` reads only the config dir.
    - `~/.claude/worktree-required` no longer counts as the machine-level switch.
    - A `$HOME/.claude` row no longer counts on an account whose config dir is elsewhere.
    - An unresolvable config dir now enforces.
    - The next `./install.sh` writes `worktree_required = true` when the key has no row.
    - `**Migration:**` an account whose config dir has no `worktree_required` row is now enforced. That includes one that declined `./install.sh`'s prompt, removed `~/.claude/worktree-required`, or set `false` only at `$HOME/.claude` while its config dir is elsewhere. To turn enforcement off, create `.claude/worktree-optout` in a repo, or run the machine-wide switch in that account.
    - `**Migration:**` a `worktree_required` value the reader rejects, such as a quoted `"false"`, or an unreadable `claude-config.toml`, now counts as absent and enforces (row 43). Correct the line to `worktree_required = false`, or make the file readable.
    - `**Migration:**` on an account whose config dir is not `$HOME/.claude`, a `false` row in that account's config dir now turns enforcement off, where before the `$HOME/.claude` `true` row or legacy file kept it on (row 5). To keep enforcement on, delete that row from the config dir's `claude-config.toml`.

  anchors: root, row4, row5, row10, row12, row13, row28, row30, row32, row37, row38, row39, row40, row42, row43
- **M6. Leave unchanged for PR 3.** Row 6's paths keep their code: the union and home probe in both resolvers, the probe-`true` fail-safe arm, the `worktree_required` case in both unrecognized-polarity arms, `migrate-legacy-config.sh`, and `install.sh`'s and `config-set.sh`'s union-only messages. PR 3 deletes the code and its tests.
  - The Alternatives bullet "Delete the union, the home probe and the legacy arms now" gives the reason for deferring them.
  - Their remaining tests for this key, such as the `worktree_required` cases at `test_config_lib.py:704-760`, no longer discriminate, because the special case and the default now agree.
  - After rule (b), these paths have no test, by design, until PR 3 deletes them:
    - the union's OR when the config dir holds an explicit `false`. The remaining synthetic tests plant only a home legacy file, so a union that lets a present config-dir row win passes them in both readers;
    - the union branch's memoization on success, and `_config_set`'s memo reset on it;
    - the union branch's internal-failure fail-safe under probe `true`, which only the deleted `worktree_required` tests resolved to `"true"` (`test_config_lib.py:1143-1166`, `:2354-2397`, `:2466-2495`);
    - the probe-`true` home-only branch (`_config.sh:969-990`, `_config.py:418-427`), including its schema-row call count and its memoization;
    - `config-set.sh`'s union override cause (`:157-165`), `install.sh`'s still-enabled messages (`:553-568`), and its reporter's legacy-file source and home line (`:721-737`);
    - `migrate-legacy-config.sh`'s fail-closed-direction import and its load-bearing record (`:86-93`), which only this key's legacy file reached (`test_migrate_legacy_config.py:757-762`).

  anchors: row6, row22, row24, row26, row33, row35

**Rows:**
1. On an account whose config dir is not `$HOME/.claude`, keeping only the per-repo `.claude/worktree-optout` as the off switch is acceptable, since `config-set.sh worktree_required false` there no longer switches enforcement off machine-wide. [engineer-verified: "Yes per repo opt out only is acceptable for those accounts"]
2. Under M1's row, both resolvers read the resolved config dir alone and reach the default `true` when it holds no row, with no code change. An empty legacy-polarity falls through to the default (`_config.sh:715-718`, `:738`; `_config.py:313-316`). The union runs only for `config-dir-or-home` (`_config.sh:912-917`; `_config.py:409`), and the home probe only for `config-dir-or-home` with probe `true` (`_config.sh:974`; `_config.py:421-426`). [verified: those lines, read and not run]
3. This PR adds no migration step: `migrate-legacy-config.sh` is unchanged, and nothing writes a `worktree_required` row on a consumer's behalf. [engineer-verified: "I don't want to complicate the migration"]
4. Consumers get the new default at their next pull with no advance notice: no `session-marker-dashboard.sh` change and no other runtime announcement. [engineer-verified: "I am fine if stowed users suddenly have worktree required as default true"]
5. At pull, enforcement turns off only for a consumer whose config dir is not `$HOME/.claude`, holds `worktree_required = false`, and sits beside a `$HOME/.claude` that holds a `true` row or the legacy file. That consumer wrote the `false` row, which `config-set.sh` then reported as overridden (`config-set.sh:154-169`). A consumer with a valid `false` row at the resolved config dir and no such `$HOME/.claude` state stays off. Every other consumer stays enforced or becomes enforced, including one with a relative `CLAUDE_CONFIG_DIR` or an empty `$HOME` (row 23), or one whose `worktree_required` value the reader rejects (row 43). [verified: `_config_resolve` (`_config.sh:859-992`) traced under the merge-base row and M1's row, not run; the round-2 platform review ran the same cases in both readers]
6. Under M1 no real row reaches these paths, because each needs a `config-dir-or-home` row, a `true` probe, or this key's legacy file:
   - the union and home-only branches (`_config.sh:912-950`, `:969-990`; `_config.py:406-415`, `:418-427`);
   - `install.sh`'s still-enabled messages (`:553-568`), its reporter's `$HOME/.claude` line (`:731-737`) and its `legacy file` fallback source (`:721-728`);
   - `config-set.sh`'s union override cause (`:157-165`);
   - `migrate-legacy-config.sh`'s load-bearing record (`:86-93`), which needs this key's legacy file path.

   `config-keys.psv:86` is the only row with `config-dir-or-home` or a `true` probe, so M1 leaves none. [verified: those lines; Grep of `config-keys.psv`'s rows]
7. The comments M3 lists give `worktree_required` a property of its old row or call enforcement opt-in, so M1 makes them false. The code under them stays correct. [verified: Grep of the six code files M3 names and `config-keys.psv` for `worktree_required`, `worktree-required`, `opted` and `machine sentinel`; a case-insensitive Grep of the same code files for `opted` and `opt-in` adds only `nudge-worktree-anchor.sh:153` beyond the sites M2 and M3 already list]
8. `_LIB_WORKTREE_REQUIRED_UNION_EXPLANATION` (`_lib.sh:3330`), which every enforcement deny in both hooks quotes, says the legacy `~/.claude/worktree-required` file "still works" and calls the key "your machine-level worktree_required setting". Under M1 the file is not read (row 2), and most enforced consumers never set the key. No test pins the string. [verified: `_lib.sh:3325-3330`; Grep of `claude/.claude/hooks/tests/` for both phrases]
9. Under M1, `_prompt_sentinel_opt_in` reads `true` and asks "Keep it enabled? [Y/n]". An `n` writes `false` at the resolved config dir, which then resolves `false`, so the prompt prints "→ disabled". The key stays promptable through its non-empty prompt-description. [verified: `install.sh:532-556`, `:621-624`]
10. `worktree-required-sentinel.md` says enforcement "is not a global setting", that the machine sentinel is checked as a union with `~/.claude/worktree-required`, and that stow users who never set it "are unaffected". `sentinel-config-consolidation.md:23` says every schema row keeps its legacy columns "for as long as this scheme exists". M1 overturns each claim, and the design-decisions rule requires an in-place supersession note under the provenance line. [verified: `docs/design-decisions/worktree-required-sentinel.md:5-7`; `docs/design-decisions/sentinel-config-consolidation.md:3-5`, `:23`; `.claude/rules/design-decisions.md` "Supersession"]
11. `isolated_home` appears in 68 test files. Seeding a state file there would reach tests that assert on that file's absence or contents, such as `test_config_lib.py`'s default-resolution and scaffold classes. It would also hide the new default from the tests that should pin it. [verified: Grep of `claude/.claude/**/tests/*.py` for `isolated_home`, 7,287 matches in 68 files; `conftest.py:543-553`]
12. README's one `config-set.sh worktree_required` site is pinned as `("worktree_required", "true")` at `test_config_set_doc_call_sites.py:89`, and `:473-483` names that pair. The ask-match rule accepts `false` there, because `settings.json:46` carries that exact `Bash(...)` entry. [verified: `test_config_set_doc_call_sites.py:14-27`, `:87-95`, `:473-483`; `claude/.claude/settings.json:46`]
13. The changelog states that it records "all notable changes", and a default flip that reaches every stow consumer is one. [verified: `CHANGELOG.md:3`]
14. M1 changes the `default`, `resolution`, `legacy-probe-on-resolution-failure` and `legacy-import-locations` columns of an enforcement-critical row. That needs a `claude-hook-review` pass, which `/code-review` dispatches for `config-keys.psv` and no hook enforces. [verified: `config-keys.psv:81-85`; `.claude/rules/review-pipeline-dispatch.md`]
15. Under M1, `_config_enabled worktree_required` exits 2 whenever `_lib_config_dir` fails, which happens for a relative `CLAUDE_CONFIG_DIR` or for an empty `$HOME` with none set, because no home probe runs. At the merge base, `_lib_worktree_enforcement_active` maps 2 to "not enforced". [verified: `_config.sh:155-169`, `:969-991`; `_lib.sh:3354-3365`]
16. Under M1 the two hooks deny main-tree writes in every repo without an opt-out. `marker.sh` refuses a main-tree marker under enforcement only while a live linked worktree other than a detached review-pr checkout exists, and a stale branch worktree or a subagent's worktree counts. A repo with no live linked worktree keeps recording reviews from its main tree. [verified: `marker.sh:177-210`; `_lib.sh:3611-3634`]
17. Critical files lists every test file that fails or stops discriminating under M1. The list comes from Grep for `worktree_required`, `worktree-required`, `config-dir-or-home` and the conftest fixtures, not from a run. Verification steps 1 and 8 check it, and anything resting on its completeness inherits the flag until they pass. [unverified]
18. The `CHANGELOG.md` entry stays in this plan's scope. [engineer-verified: "Keep in this PR (Recommended)"] anchors: root
19. The two still-enabled message edits (`install.sh:565-567`, `config-set.sh:159`) stay in this plan's scope. [engineer-verified: "Keep in this PR (Recommended)"] anchors: root
20. The README off-switch rewrite (`README.md:344-360` and its doc-site test pin) stays in this plan's scope. [engineer-verified: "Keep in this PR (Recommended)"] anchors: root
21. The plan's foundation is the proposal to make `worktree_required` an ordinary `config-dir` bool with default `true` and no legacy filename or polarity, so no resolver changes. It supersedes the union premise of rows 1 and 2. [engineer-verified: "That makes sense to me."] anchors: root
22. The next `./install.sh` writes `worktree_required = true` into the resolved config dir's `claude-config.toml` when the key has no row, through the existing `_config_scaffold` (`_config.sh:1365-1374`, called at `migrate-legacy-config.sh:395`), which skips only keys with a legacy polarity. No migration code changes. This corrects row 3's "nothing writes a `worktree_required` row on a consumer's behalf". [engineer-verified: "Sure I accept"] anchors: root
23. A config dir that cannot be resolved, from a relative `CLAUDE_CONFIG_DIR` or from an empty `$HOME` with none set, stays enforced. This reverses the plan's earlier position that this case stays "not enforced". [engineer-verified: "Enforce it (Recommended)"] anchors: root
24. The two still-enabled message edits (`install.sh:565-567`, `config-set.sh:159`) leave this plan's scope, because under row 21 a `false` write always takes effect for this key. This supersedes row 19. [engineer-verified: "Drop them (Recommended)"] anchors: root
25. The plan stays one PR with two dispatches. The question it answered projected about 500-650 changed lines. [engineer-verified: "One PR (Recommended)"] anchors: root
26. Removing the legacy-file migration code is too much scope for this plan. [engineer-verified: "I want to simplify and get rid of the legacy file migration code but that's too much scope creep I think"] anchors: root
27. `evals/run_skill_evals.py` builds two git fixtures (`:195-210`, `:369-399`) and launches `claude -p` in them with no `.claude/worktree-optout`, so under M1 a skill under test that writes in a fixture's main tree is denied. `evals/replay_bench/tasks.py:453` and `evals/measure_main_session_rule_adherence.py:1415` already write the opt-out. `evals/measure_subagent_model_resolution.py:876-883` launches outside a git repo, and `evals/measure_explore_recall.py:262-276` asks only for a read-only search. `evals/review_bench/runner.py:168`, `:186` is not traced. [verified: those lines; that user-level hooks fire under a fixture whose project `settings.json` holds empty `hooks` is the round-1 platform review's reading, not checked here]
28. `worktree-ensure.sh`, which the git-write hook's main-tree deny names (`test_require_worktree_for_git_writes.py:982`), stops with `in-main` for a branch checked out in the main tree, `branch-without-worktree` for a local branch with no worktree, `no-origin-head` with no readable `origin/HEAD`, and `fetch-failed` when the fetch fails. Under M1, repos their owners never chose reach those stops. The per-repo opt-out is a way out for a repo with no remote. `git remote set-head origin --auto` sets `origin/HEAD` for a remote added without a clone, and the `in-main` and `branch-without-worktree` stops print their own next step. [verified: `worktree-ensure.sh:134-135`, `:184-185`, `:199`, `:205-208`; `docs/hooks.md:154` for `git remote set-head origin --auto`]
29. The deny's exemption-sentence rewrite (the seven "To exempt this repo from machine-level enforcement, add .claude/worktree-optout." sentences in the two hooks, addressed to the engineer through one shared `_lib.sh` constant) stays in this plan's scope. [engineer-verified: "Yes, address it to the engineer (Recommended)"] anchors: root
30. The `claude-skills/skills/branch-management/SKILL.md:151` edit (deleting "It's opt-in, and") stays in this plan's scope. [engineer-verified: "Yes, fix the sentence (Recommended)"] anchors: root
31. The exemption sentence appears at seven deny sites: `require-worktree-for-git-writes.sh:376`, `:421`, `:432`, `:457`, `:477` and `require-worktree-for-file-writes.sh:150`, `:173`. Each of those lines also quotes the shared parenthetical, so M2's rename already changes it. No test or eval pins the sentence. [verified: Grep of the repo for `exempt this repo` and `machine-level enforcement`, which finds only those lines, `README.md:354` and `docs/case-studies/worktree-enforcement.md`; Grep of every `*.py` for `add \.claude/worktree-optout`, no match; Grep of both hooks for `_LIB_WORKTREE_REQUIRED_UNION_EXPLANATION`]
32. `branch-management/SKILL.md:150-152` calls worktree enforcement opt-in, which M1 makes false, and M1 does not affect the rest of that sentence. No test pins it. A staged `SKILL.md` makes `require-skill-review.sh` block `git commit` until `/skill-review` has reviewed that diff. [verified: `claude-skills/skills/branch-management/SKILL.md:150-152`; Grep of the repo for `It's opt-in`, only that line; `plugins/skill-management/hooks/require-skill-review.sh:4-5`; `.claude/rules/review-pipeline-dispatch.md`]
33. This plan goes ahead at its `Projected diff:` without a split. [engineer-verified: "Proceed anyway"] anchors: root
34. The `evals/run_skill_evals.py` fixture opt-out stays in this plan's scope. [engineer-verified: "Keep in this PR"] anchors: root
35. The tripwire test P13 leaves this plan's scope. [engineer-verified: "No one is adding a config for or home row before PR 3. I am the only contributor to this repo."] anchors: root
36. The `docs/hooks.md:159-160` and `SECURITY.md:9` wording edits stay in this plan's scope. [engineer-verified: "Keep in this PR"] anchors: root
37. `worktree_required` keeps its `./install.sh` prompt (its non-empty prompt-description) although it now defaults to `true`, against leg 2 of `docs/design-decisions/sentinel-promotion-criterion.md`. [engineer-verified: "Keep the prompt (Recommended)"] anchors: root
38. A work tree rooted at `$HOME` stays enforced under M1 with no hook change, and README's "Turning enforcement off" names its opt-out location. [engineer-verified: "Accept and document (Recommended)"] anchors: root
39. This checkout's committed `.claude/worktree-required` marker comment and the comment at `claude-skills/skills/tests/test_per_account_path_contracts.py:51-54` join this plan's Critical files. [engineer-verified: "Add both (Recommended)"] anchors: root
40. `claude-skills/skills/branch-management/SKILL.md`'s lead branch-creation flow (`:45-59`) is reordered so that in an enforced repo it starts from `worktree-ensure.sh`. [engineer-verified: "Reorder the lead flow (Recommended)"] anchors: root
41. Rows 1, 3 and 19 each carry a clause a later row supersedes:
   - Row 1: under row 21, `config-set.sh worktree_required false` on an account whose config dir is not `$HOME/.claude` does turn enforcement off for that account (rows 5 and 24, P9), so row 1's reason clause no longer holds.
   - Row 3: row 22 corrects its "nothing writes a `worktree_required` row on a consumer's behalf".
   - Row 19: row 24 supersedes it.

   Each quote still holds. [verified: rows 1, 3, 5, 19, 21, 22 and 24 of this ledger; `_config.sh:715-718`]
42. In a git work tree rooted at `$HOME`, both hooks take `REPO_ROOT` from `git rev-parse --show-toplevel`, which is `$HOME` for any path outside a nested repo (`require-worktree-for-git-writes.sh:253`, `require-worktree-for-file-writes.sh:132`). `_lib_worktree_enforcement_active` then reads `$HOME/.claude/worktree-required` as that repo's sentinel and `$HOME/.claude/worktree-optout` as its opt-out (`_lib.sh:3348`, `:3366`). The file-writes hook exempts paths under `$HOME/.claude/` and the resolved config dir (`require-worktree-for-file-writes.sh:95-120`). Under M1 that main tree is enforced. It covers every directory under `$HOME` outside a nested repo, so a `git init` or `git clone` run from one is judged against it. [verified: those lines, read and not run; that the git-writes hook has no `$HOME` exemption is the round-2 platform review's Grep, not checked here; the `git init` and `git clone` reach is the round-3 product review's trace of `require-worktree-for-git-writes.sh:253` and `:477`, read and not run, and Grep of that hook finds no `clone` or `init` case]
43. A `worktree_required` value the reader rejects counts as absent, so under M1 it resolves `true` where the old default gave `false`. A quoted value on this bool key warns "malformed line" on stderr, which a hook does not show, and falls through to the default. [verified: `test_config_lib.py:1179-1190`, read and not run; the inline-comment and unreadable-state-file cases are the round-2 platform review's run in both readers, not checked here]
44. Hook tests assert "present but untracked" in the stray-marker hint, and assert "untracked" absent from the committed-, staged- and machine-marker denies (`test_require_worktree_for_git_writes.py:62-118`, `test_require_worktree_for_file_writes.py:60-103`). `test_case_study_anchors.py:99` pins "Write the file at its worktree path instead". No test pins the hint's other text or git-writes' closing README sentence. [verified: Grep of `claude/.claude/hooks/tests/` for `untracked`, `stray` and `worktree path instead`; Grep of the repo for `README 'Worktree enforcement'`]
45. At the merge base, `code-file-size-exceptions.toml` holds a row for seven files Dispatch 1 edits: `_lib.sh` (6313), `_config.sh` (1393), `test_config_lib.py` (3111), `test_record_session_config_keys.py` (1826), `test_require_worktree_for_git_writes.py` (1946), `test_migrate_legacy_config.py` (1065) and `evals/run_skill_evals.py` (1524). Its header says `ceiling` is the file's exact line count. `test_config_lib.py`'s `seam` names `TestUnionSemantics`. No other test file Dispatch 1 edits exceeds 760 lines. [verified: Grep of the toml and its header `:1-8`; Grep line counts of `conftest.py` and the other test files in Critical files; that `test_code_file_size.py` fails a count above or below the ceiling is the round-2 platform and SDET reviews' reading, not checked here]
46. The plan stays one PR with two dispatches at the recounted `Projected diff:` of about 1,700-2,200 changed lines, rather than first landing a prep PR. This confirms rows 25 and 33 at that figure and supersedes neither. [engineer-verified: "One PR, two dispatches (Recommended)"] anchors: root
47. Each phrase below appears among `claude/.claude/hooks/*.sh` only on the deny line beside it, and none appears in the text M2 adds:
   - "or use the EnterWorktree tool": git-writes `:376`.
   - "cannot be safely determined": git-writes `:421`.
   - "does not exist or is unreachable": git-writes `:432`.
   - "targets a working directory outside this repository": git-writes `:457`.
   - "is not on the read-only allowlist": git-writes `:477`.
   - "which is in the main working tree": file-writes `:173`.

   [verified: Grep of `claude/.claude/hooks/*.sh` for the six phrases at the merge base; M2's prescribed texts, read]

## Critical files

Line numbers are merge-base (`1f460c8f`) lines that only locate a site. `origin/main` has already moved past it, so after a rebase each dispatch re-locates its sites by test, class, function or heading name before editing. Run Dispatch 1, then Dispatch 2, each through `code-writer`, with `/code-review` and a commit after each, in the order Verification gives. Dispatch 2 goes second because its prose describes what Dispatch 1 lands. The two share no file, and each commit passes Verification step 1 alone:
- Dispatch 1 carries `docs/config-file.md`'s table row with the schema, which `test_doc_counts.py:792-818` compares.
- Dispatch 1 carries the size table, whose ceilings it writes before its `/code-review` (M4).
- README's `config-set.sh worktree_required true` command stays valid until Dispatch 2 changes it together with its pin.

**Dispatch 1: schema, code, comments, config docs, tests and eval fixture (M1-M4, and M5's `docs/config-file.md` and `config-schema-audit.md`).** Verify with Verification steps 1-5 and 7.
- `claude/.claude/hooks/config-keys.psv` (M1)
- `claude/.claude/hooks/_lib.sh` (M2, M3)
- `claude/.claude/hooks/require-worktree-for-git-writes.sh`, `claude/.claude/hooks/require-worktree-for-file-writes.sh` (M2's rename, M3)
- `claude/.claude/hooks/_config.sh`, `claude/.claude/scripts/_config.py`, `claude/.claude/hooks/nudge-worktree-anchor.sh` (M3, comments only)
- `docs/config-file.md`
- `claude/.claude/hooks/tests/config-schema-audit.md`
- `evals/run_skill_evals.py`
- `evals/test_run_skill_evals.py` (new, P15)
- `code-file-size-exceptions.toml` (M4's size table)
- `claude-skills/skills/tests/test_per_account_path_contracts.py` (rule e, comment only)
- `claude/.claude/hooks/tests/conftest.py`
- `claude/.claude/hooks/tests/test_config_lib.py`
- `claude/.claude/hooks/tests/test_lib_config_gates.py`
- `claude/.claude/hooks/tests/test_require_worktree_for_git_writes.py`
- `claude/.claude/hooks/tests/test_require_worktree_for_file_writes.py`
- `claude/.claude/hooks/tests/test_nudge_worktree_anchor.py`
- `claude/.claude/hooks/tests/test_marker_worktree_keying.py`
- `claude/.claude/hooks/tests/test_cursor_adapter_gate_matrix_leading_cd.py`
- `claude/.claude/hooks/tests/test_install_sh_machine_level_opt_ins.py`
- `claude/.claude/hooks/tests/test_install_sh_sentinel_inventory.py`
- `claude/.claude/hooks/tests/test_record_session_config_keys.py`
- `claude/.claude/scripts/tests/test_config_py.py`
- `claude/.claude/scripts/tests/test_config_set.py`
- `claude/.claude/scripts/tests/test_config_get.py`
- `claude/.claude/scripts/tests/test_config_parser_parity.py`
- `claude/.claude/scripts/tests/test_migrate_legacy_config.py`

**Dispatch 2: user-facing docs and records (the rest of M5).** Verify with Verification steps 1, 2, 6 and 9.
- `README.md`
- `claude/.claude/hooks/tests/test_config_set_doc_call_sites.py` (`:89` and `:483` move with the README command)
- `docs/hooks.md`
- `SECURITY.md`
- `docs/design-decisions/worktree-required-sentinel.md`
- `docs/design-decisions/sentinel-config-consolidation.md`
- `docs/design-decisions/sentinel-promotion-criterion.md`
- `CHANGELOG.md`
- `claude-skills/skills/branch-management/SKILL.md`
- `.claude/worktree-required` (this checkout's marker, row 39)
- `.gitignore` (`:11` only)

Reuse:
- `append_config_rows` and `_enable_worktree_required` (`conftest.py:631-639`) become `_set_worktree_required`, which `machine_optout_home` also calls.
- `repo_with_optout` (`conftest.py:642-649`) already builds the per-repo opt-out for rule (c).
- `_DEFER_TO_ENGINEER_TEXT` and `_names_unlock_outside_the_deferral` (`conftest.py:201-217`) are the shape for P14's helpers.
- `_lib_round_consult_gate_disabled`'s `case` (`_lib.sh:5577-5581`) is the shape for M2's arm.
- `_LIB_WORKTREE_LOCK_DEFER_TO_ENGINEER` (`_lib.sh:4087-4090`) is the shape for M2's exemption constant.
- `first_row(SHIPPED_SCHEMA_TEXT, resolution="config-dir", legacy_polarity="presence-enables")` (`test_record_session_config_keys.py:692`) picks rule (a)'s row there.
- `evals/replay_bench/tasks.py:453` is the opt-out write the eval fixtures copy.
- `findings-path-suffix.sh:27-28` and README's global-excludes snippet (`:365-367`) are the shape for the README opt-out's exclude write.

Projected diff: ~1,700-2,200 changed lines, most likely ~1,900, in the diff-size gate's units (additions plus deletions). Row 46 accepts this size as one PR with two dispatches.
- ~150-195 in code and comments.
- ~90-125 in Dispatch 1's config docs.
- ~535-555 deleting the tests rule (b) names.
- ~750-1,100 in the other test changes.
- ~12-20 in the size table.
- ~160-215 in Dispatch 2.
- The figures come from line ranges and Grep counts, not a run. An AST script over rule (b)'s names can settle the deletions exactly, and the rest settles only once the files are staged. The diff-size gate prints Dispatch 1's measured count at its commit.

## Verification

Order: fetch `origin`, then rebase onto `origin/main` before Dispatch 1, then re-locate sites as Critical files' lead says.
- Dispatch 1: implement, write the size-table ceilings (M4), pass step 1, run step 3's mutations, then steps 4, 5 and 2. Stage Dispatch 1's files and this plan file, run `/code-review` with `claude-hook-review` (step 7), fix its findings, and commit. The plan file is staged before that review so no later restage invalidates its marker.
- Dispatch 2: implement, pass steps 1, 2 and 6, stage, run `/code-review` with `/skill-review` (step 9), fix its findings, and commit.
- Then run `/ready-for-review`, push, open the PR, and pass step 8.
- `require-architect-consult.sh` denies the first reviewer spawn at this branch's third distinct `(HEAD sha, staged-diff sha256)` state (`docs/hooks.md:170`).
  - With no fix round, that is `/ready-for-review`'s cumulative pass. A Dispatch 1 fix round moves it to Dispatch 2's `/code-review`.
  - The session then dispatches `plan-architect` with `MODE=consult` per `code-review/SKILL.md` § "Round-cap architect consult" and acts on its verdict as that section says.
  - On a `re-plan` verdict, the session revises this plan through `plan-it` Step 5's revision re-dispatch, runs `/plan-review`, and then implements the revision.
  - The plan accepts this cost because it follows from the two-commit shape row 46 confirms.
- The ceilings and mutations come before `/code-review` because its marker invalidates whenever the staging area changes (`docs/hooks.md:132`). A ceiling write after the review would force a second round even when the review found nothing.
- Dispatch 1's commit trips `require-diff-size-prompt.sh`, which releases only after the engineer answers `Proceed anyway` and the session runs `diff-size-ack.sh`. Row 33's plan-time answer writes no latch.
- The PR body lists by name each test rule (b) deletes. It marks as mechanical rule (a), rule (e) except P10, and rule (c)'s fixture swaps except the linked worktrees and opt-out write it adds to keep its tests discriminating.

1. After each dispatch, `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py` passes.
   - A failing test whose fix needs a file Critical files does not list stops the dispatch, and the session asks the engineer before adding that file, per `plan-it/SKILL.md` § "Step 5 — Architecture design".
   - In Dispatch 1, `test_code_file_size.py` fails until M4's size-table ceilings are written. That failure is expected until then, because its fix is in a listed file.
   - `select-tests.py` maps `config-keys.psv` to the hooks, scripts and skills domains (`select-tests.py:988`) and widens on its own.
2. After each dispatch, `scripts/list-shell-files.sh | xargs -0 scripts/venv-run.sh shellcheck` and `scripts/venv-run.sh ruff check claude/.claude/ claude-skills/ plugins/ evals/` pass.
3. Before Dispatch 1's `/code-review`, after the size-table ceilings are written, apply each mutation below with Edit, run step 1's command once, and revert it with Edit. A final run with every mutation reverted passes. No mutation changes a line count, so the ceilings hold through them. A `/code-review` fix that edits a pin, or a line a mutation changes, reruns that mutation.
   - M-a: restore `config-keys.psv:86`'s columns 3-8 to their merge-base text, `false|config-dir-or-home|true|config-dir-and-home|worktree-required|presence-enables`. P1-P3, P5-P7 and P9-P12 fail.
   - M-b: change M2's arm to `1|2) return 1 ;;`. P3 and P4 fail.
   - M-c: change M2's arm to `1) ;;`, so a `false` row is ignored. P2, P7 and P8 fail.
   - M-d, run once in each hook: in git-writes' main-tree deny (merge-base `:477`), then in file-writes' main-tree deny (`:173`), replace `${_LIB_WORKTREE_OPTOUT_DEFER_TO_ENGINEER}` with the merge-base sentence `To exempt this repo from machine-level enforcement, add .claude/worktree-optout.` That hook's P14 case for the site fails.
   - P15 asserts a file each builder writes and commits, so dropping either write, or moving it after the initial commit, fails it directly. It needs no mutation run.
   - A pin that passes under its mutation is fixed until it fails. The dispatch's return lists each pin with the mutation that failed it.
4. After Dispatch 1:
   - `git grep -nE '(default|DEFAULT) \("false"\)' -- claude/.claude/` prints only `test_config_parser_parity.py:243`, which is about `pr_cost_disclosure`. Before the change it also prints `_config.sh:724`, `:802`, `_config.py:321`, `test_config_lib.py:709`, `:2582` and `test_config_py.py:443`.
   - `git grep -n -e 'never opted in' -e 'Opted in, but' -e 'still works too' -e '_UNION_EXPLANATION' -- claude/.claude/hooks/` prints only lines of `tests/legacy-filename-references.md`.
   - `git grep -c 'config-get.sh worktree_required' -- claude/.claude/hooks/` prints only `_lib.sh:1`, the renamed constant's definition, as before the change.
   - `git grep -nF 'exempt this repo from machine-level enforcement' -- claude/.claude/ evals/` prints nothing. Before the change it prints only the seven deny lines row 31 lists, none of them in a test.
   - `git grep -c _LIB_WORKTREE_OPTOUT_DEFER_TO_ENGINEER -- claude/.claude/hooks/` prints `_lib.sh:1`, `require-worktree-for-file-writes.sh:2` and `require-worktree-for-git-writes.sh:5`.
   - `git grep -c _LIB_WORKTREE_ENFORCEMENT_EXPLANATION -- claude/.claude/hooks/` prints `_lib.sh:1`, `require-worktree-for-file-writes.sh:3` and `require-worktree-for-git-writes.sh:6`. Under git-writes' `set -u`, a misspelled use would abort the hook instead of denying, and this count catches it.
   - `git grep -n 'activates enforcement exactly like' -- claude/.claude/hooks/` prints nothing.
5. Before Dispatch 1's commit, each launch that `git grep -n '"claude", "-p"' -- evals/` finds runs outside a git repo, in a fixture that carries `.claude/worktree-optout`, or for a read-only agent. Row 27 has not traced `evals/review_bench/runner.py:168` or `:186`. A gap there stops the dispatch for the engineer, as in step 1.
6. After Dispatch 2:
   - `sed -n '/^### Worktree enforcement$/,/^### Autonomous shipping$/p' README.md | grep -niE 'opt-in|opted[- ]in|activat'` prints nothing.
   - `git grep -niE 'activates|to disable enforcement' -- .claude/worktree-required .gitignore` prints nothing.
   - `git grep -niE 'opt-in|opted[- ]in' -- SECURITY.md docs/hooks.md` prints no line that names `require-worktree`, `worktree_required` or `nudge-worktree-anchor`.
   - `git grep -n 'opt-in' -- claude-skills/skills/branch-management/SKILL.md` prints nothing.
7. Before Dispatch 1's commit, `/code-review` dispatches `claude-hook-review:claude-hook-review` for the `config-keys.psv` row (row 14), and its findings are resolved first.
8. CI's full-suite run on the pushed branch passes before the PR is marked ready. It is the run that settles row 17.
9. Before Dispatch 2's commit, `/code-review` runs `/skill-review` on the `branch-management/SKILL.md` diff, and its findings are resolved first. `require-skill-review.sh` blocks that commit until the review covers the staged diff (row 32).

## Out of scope

- Removing the legacy-file migration code, including `migrate-legacy-config.sh`'s import of this key's file and its load-bearing record (row 26). PR 3 carries it.
- Removing the other paths row 6 lists, which no real row reaches: the union, the home probe, the probe-`true` fail-safe arm, the unrecognized-polarity `worktree_required` cases, `install.sh`'s still-enabled messages and reporter home line, and `config-set.sh`'s union override cause. PR 3 removes them with the legacy read tier, deferred on cost as Alternatives says.
  - Their comments in files this plan leaves untouched keep naming this key until then: `install.sh:545-548`, `:692-699`, `:722-727`, and `migrate-legacy-config.sh:79-85`, `:163-172`. `.gitignore:84-88`'s "machine-level opt-in markers" comment also stays for PR 3, though this plan edits `.gitignore:11`.
  - M6 says which of their tests stop discriminating and lists the paths left with no test.
- A test that fails when a later `config-keys.psv` row would reach row 6's paths before PR 3 removes them (row 35).
- The two still-enabled message edits (row 24).
- A runtime notice to consumers, including any `session-marker-dashboard.sh` change (row 4). The changelog entry is the only record.
- `claude/.claude/hooks/tests/legacy-filename-references.md`, a snapshot its own `:10-12` says to rerun before use. PR 3 reruns it.
- Measuring hook latency on the enforced path. M1 widens who runs that path, not what each call costs.
- Writing a global git-excludes entry on a consumer's behalf. README's manual step stays, and the opt-out snippet's repo-local exclude is a line the consumer runs.
- A rollback beyond a revert.
  - A revert leaves each scaffolded `worktree_required = true` row in place, so a consumer who re-ran `./install.sh` stays enforced afterwards. Their way back is the machine-wide switch, which `settings.json:46` sends to a permission prompt, or a per-repo opt-out.
  - The three supersession notes and the changelog entry are preserved records, so a revert adds counter-notes and a second entry rather than deleting them.
- Preserved records stay as written: `docs/case-studies/worktree-enforcement.md`, the bodies of the three design records, and existing `CHANGELOG.md` entries.
- Sentinel files other repos copied from the earlier README template keep its "activates" comment. The file behaves there as README now describes.
- An exemption for a work tree rooted at `$HOME` (row 38).
- Three residual "opt-in" phrasings stay:
  - `marker.sh:203`'s "opted in", in a file this plan leaves untouched.
  - The repo `CLAUDE.md:52`'s "the opt-in mechanism", which stays true here because this repo commits `.claude/worktree-required`.
  - `docs/hooks.md:161` and `:163`'s "no worktree-enforcement opt-in required", which still reads as "no enforcement setting is needed".
- Renaming `non_opted_repo`, whose docstring carries the new meaning.
- A test of the deny, opt-out, allow transition. The `repo_with_optout` allow tests reach the same branch.
