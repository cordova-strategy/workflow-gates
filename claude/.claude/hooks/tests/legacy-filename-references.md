# Legacy filename references

This table lists every tracked non-Markdown file outside `.claude/plans/` and
`docs/`, except `.gitignore` and `config-keys.psv`, that names a
`legacy-filename` from `config-keys.psv`, and says what removing the legacy
read tier does to each reference. The legacy read tier is the fallback in
`_config.sh` and `_config.py` that reads a key's legacy file when
`claude-config.toml` holds no row for the key.

The table is a snapshot of the command below at the commit that last changed
this file. Rerun the command from the repository root before relying on the
table.

```bash
git grep -n -F \
  -e worktree-required \
  -e track-permission-prompts \
  -e .error-mode-nudge-enabled \
  -e .cost-ledger-enabled \
  -e .pr-cost-enabled \
  -e pr-cost-disclosure \
  -e pr-description-tighten-prose-optout \
  -e .handoff-nudge-disabled \
  -e .memory-audit-nudge-disabled \
  -e .consume-durable-continuity-disabled \
  -e .commit-stall-block-disabled \
  -e .session-title-disabled \
  -e .round-consult-gate-disabled \
  -e .round-consult-round2-pilot \
  -e .authorization-boundary-disabled \
  -- . ':!.claude/plans/' ':!docs/' ':!*.md' ':!.gitignore' \
  ':!claude/.claude/hooks/config-keys.psv'
```

`.round-consult-round2-pilot` has no match outside the excluded paths, so it has
no row.

A test that writes a legacy file by the name the `legacy-filename` column
gives, not a literal name, is outside the table. `test_config_parser_parity.py`
and `test_record_session_config_keys.py` do so and have no literal match, so
the command finds neither. `test_migrate_legacy_config.py` also reaches legacy
files through that column, beside the literal matches the table lists.

## Marks

- `row-planted`: the test writes the key's `claude-config.toml` row. A
  legacy-file write in it, or in the parametrize mark it takes, is a
  `legacy_file` arm beside a `config_row` arm. Removing the tier means
  deleting the `legacy_file` arm.
- `pin`: the test exercises legacy-file handling itself, such as the read tier
  honoring a legacy file, a row outranking one, the tier's handling of a legacy
  file's content or of one it cannot read, or the migration import or install
  inventory reading one. Removing the tier removes what the test pins, so it
  needs a decision: delete it, or convert it to a row.
- `mention`: the reference creates no file, such as a docstring, a comment,
  runtime text, or an assertion that a message omits the name. Removing the
  tier can leave it describing behavior that no longer exists.
- `other file`: the string names something other than the key's legacy file,
  such as the per-repo `.claude/worktree-required` marker or the
  `track-permission-prompts.sh` hook. Removing the tier leaves it unchanged.

## Invariant

No listed test of a key's resolved value creates the key's legacy file only to
show the key ignores it because of where the file sits or because the schema is
degraded. Each such test also writes the key's row, or pairs with a control
that needs the file honored.

The control plants the same file in the same place. It differs from the
ignoring run only in the config dir, override or schema that should make the
key ignore the file. It runs in the same test or in a separate one. A separate
control pairs when the control's docstring names the ignoring test, by name or
as the test beside it, or when the ignoring test's docstring names the control.

The file sits at `$HOME/.claude` under a relocated or unresolvable config dir,
or outside a `config_dir_override`. The schema is degraded when
`config-keys.psv` is missing, unreadable or lacks the key's row.

A test of a resolved value asserts through `_config_enabled`, `_config_value`,
`_config.py`'s `config_enabled` or `config_value`, a `_lib.sh` gate, or a hook.
A test of a legacy file's own content or readability is a `pin`, whatever it
asserts, and the invariant leaves it out.

One listed test is an exception: `test_config_lib.py`'s
`TestPrCostDisclosureDoesNotUnion` plants only a legacy file. `_config_resolve`
picks a key's location without reading its type, so the row-planted swap tests
in `test_lib_config_gates.py` cover the read it shows. Three tests keep
`pr_cost_disclosure` out of the union. `test_config_py.py`'s
`TestSchema.test_pr_cost_disclosure_row_is_enum_typed` pins the key as
enum-typed. `test_config_py.py`'s
`TestSchema.test_every_config_dir_or_home_row_is_bool_typed` and
`test_config_lib.py`'s `TestConfigDirOrHomeRowsAreAllBoolTyped` each fail on a
`config-dir-or-home` row that is not bool-typed.

No test enforces the invariant. Rerunning the command prints every matching
line, and a person must check each against the table. The rerun does not check
that a listed test planting only a legacy file to show it is ignored also writes
the key's `claude-config.toml` row or pairs with a control.

## Table

`Where` names the location of each match; a method is class-qualified and a
module-level function or constant is bare. A match in a docstring, comment or
config entry names that docstring, comment or entry. The table holds no line
numbers.

| Legacy filename | File | Mark | Where |
|---|---|---|---|
| `.authorization-boundary-disabled` | `claude/.claude/hooks/tests/test_config_lib.py` | pin | `TestSchemaTypeValidationOnRead.test_presence_disables_key_non_boolean_value_resolves_legacy_opt_out` |
| `.authorization-boundary-disabled` | `claude/.claude/hooks/tests/test_restore_authorization_boundary_on_compact.py` | pin | `TestShippingStatementOnCompact.test_kill_switch_silences_only_the_boundary_text`, `TestShippingStatementOnCompact.test_config_row_true_outranks_the_legacy_kill_switch_file` |
| `.authorization-boundary-disabled` | `claude/.claude/scripts/tests/test_config_py.py` | pin | `TestSchemaTypeValidationOnRead.test_presence_disables_key_non_boolean_value_resolves_legacy_opt_out` |
| `.commit-stall-block-disabled` | `claude/.claude/hooks/advance-past-commit-stall.sh` | mention | the kill-switch paragraph of the header comment |
| `.commit-stall-block-disabled` | `claude/.claude/hooks/tests/test_advance_past_commit_stall.py` | mention | `_disable_command_from` |
| `.commit-stall-block-disabled` | `claude/.claude/hooks/tests/test_advance_past_commit_stall.py` | pin | `test_kill_switch_disables`, `test_config_row_true_still_fires_when_the_legacy_kill_switch_file_exists` |
| `.commit-stall-block-disabled` | `claude/.claude/hooks/tests/test_config_lib.py` | pin | `TestLegacyPrecedence.test_legacy_file_only_consulted_when_key_entirely_absent_from_state_file`, `TestSchemaTypeValidationOnRead.test_presence_disables_key_non_boolean_value_resolves_legacy_opt_out` |
| `.commit-stall-block-disabled` | `claude/.claude/hooks/tests/test_restore_authorization_boundary_on_compact.py` | row-planted | `TestShippingStatementOnCompact.test_disabling_the_stop_hook_leaves_the_compact_output_unchanged` |
| `.commit-stall-block-disabled` | `claude/.claude/scripts/tests/test_config_py.py` | pin | `TestSchemaTypeValidationOnRead.test_presence_disables_key_non_boolean_value_resolves_legacy_opt_out` |
| `.consume-durable-continuity-disabled` | `claude/.claude/hooks/tests/test_consume_durable_continuity_file_on_read.py` | row-planted | `TestConsumeDurableContinuityFileOnRead.test_kill_switch_disables_consumption` |
| `.cost-ledger-enabled` | `claude/.claude/scripts/tests/test_transcript_cost_ledger.py` | row-planted | `TestCostLedgerDefaultPathCliWiring.test_cmd_cost_ledger_record_lands_at_config_dir_default_path` |
| `.error-mode-nudge-enabled` | `claude/.claude/hooks/tests/test_nudge_error_mode_analysis.py` | row-planted | `TestNudgeErrorModeAnalysis.test_at_threshold_fires_nudge` |
| `.handoff-nudge-disabled` | `claude/.claude/hooks/tests/test_nudge_handoff_near_context_cap.py` | row-planted | `TestNudgeHandoffNearContextCap.test_killswitch_suppresses` |
| `.handoff-nudge-disabled` | `claude/.claude/scripts/tests/test_migrate_legacy_config.py` | pin | `TestHandEditSurvivesRerun.test_second_run_does_not_revert_a_hand_edit_made_between_runs`, `TestStateFileUnreadableBeforeMigrationRuns` |
| `.memory-audit-nudge-disabled` | `claude/.claude/hooks/nudge-memory-store-audit.sh` | mention | the kill-switch paragraph of the header comment |
| `.memory-audit-nudge-disabled` | `claude/.claude/hooks/tests/test_nudge_memory_store_audit.py` | mention | `TestMemoryAuditGitignoreEntries` |
| `.memory-audit-nudge-disabled` | `claude/.claude/hooks/tests/test_nudge_memory_store_audit.py` | pin | `TestNudgeMemoryStoreAudit.test_kill_switch_suppresses_before_scan`, `TestNudgeMemoryStoreAudit.test_explicit_true_row_beats_legacy_disabled_file`, `TestNudgeMemoryStoreAudit.test_legacy_disabled_file_alone_suppresses` |
| `.pr-cost-enabled` | `claude/.claude/scripts/tests/test_transcript_pr_cost.py` | mention | `TestPrCostRecordingConfigDirUnresolvable` |
| `.pr-cost-enabled` | `claude/.claude/scripts/tests/test_transcript_pr_cost_export.py` | mention | `TestPrCostExportRefusals.test_existing_out_refuses_fast_before_any_ledger_read_with_bytes_intact`, `TestPrCostExportSymlinks.test_dangling_symlink_at_out_skips_the_early_check_and_refuses_at_publish` |
| `.pr-cost-enabled` | `claude/.claude/scripts/tests/test_transcript_pr_cost_export_accounts.py` | mention | `TestPrCostExportOptIn.test_fully_skipped_run_with_no_opted_in_account_exits_0_with_header_only_file`, `TestPrCostExportOptIn.test_toml_true_with_no_sentinel_file_is_included` |
| `.pr-cost-enabled` | `claude/.claude/scripts/tests/test_transcript_pr_cost_export_accounts.py` | pin | `TestPrCostExportOptIn.test_symlinked_sentinel_opts_both_accounts_into_export_together`, `TestPrCostExportOptIn.test_dangling_symlinked_sentinel_is_skipped_not_included`, `TestPrCostExportOptIn.test_toml_false_overrides_a_present_legacy_sentinel_and_is_excluded` |
| `.pr-cost-enabled` | `claude/.claude/scripts/tests/test_transcript_pr_cost_gh.py` | pin | `TestPrCostAllAccounts.test_symlinked_sentinel_opts_both_accounts_in_together` |
| `.pr-cost-enabled` | `claude/.claude/scripts/tests/test_transcript_routing_guard_compute.py` | mention | `TestReadsMadeInComputeMode._is_allowed` |
| `.round-consult-gate-disabled` | `claude/.claude/hooks/tests/test_config_lib.py` | pin | `TestLegacyPolarity.test_presence_disables`, `TestConfigScaffold.test_legacy_file_created_after_scaffold_still_takes_effect`, `TestSchemaTypeValidationOnRead.test_presence_disables_key_non_boolean_value_resolves_legacy_opt_out` |
| `.round-consult-gate-disabled` | `claude/.claude/hooks/tests/test_lib_config_gates.py` | pin | `TestRoundConsultGateDisabled.test_disabled_when_sentinel_present` |
| `.round-consult-gate-disabled` | `claude/.claude/hooks/tests/test_lib_config_gates.py` | row-planted | `_round_consult_gate_switches` |
| `.round-consult-gate-disabled` | `claude/.claude/hooks/tests/test_require_architect_consult.py` | mention | `TestRequireArchitectConsult.test_deny_message_contents`, `TestRequireArchitectConsult.test_latch_present_deny_message_reports_the_rearm_window` |
| `.round-consult-gate-disabled` | `claude/.claude/scripts/tests/test_config_py.py` | pin | `TestSchemaTypeValidationOnRead.test_presence_disables_key_non_boolean_value_resolves_legacy_opt_out` |
| `.round-consult-gate-disabled` | `claude/.claude/scripts/tests/test_migrate_legacy_config.py` | pin | `TestHandEditSurvivesRerun.test_pre_first_run_hand_authored_row_survives_first_run`, `TestDeleteConfirmationPrompt`, `TestTTYInvarianceOfEnforcementCriticalImport`, `TestPerKeyFailureIsolation.test_enforcement_critical_key_unreadable_legacy_file_isolated` |
| `.session-title-disabled` | `claude/.claude/hooks/tests/test_set_session_title_from_branch.py` | row-planted | `TestSetSessionTitleFromBranch.test_machine_global_kill_switch` |
| `pr-cost-disclosure` | `claude-skills/skills/tests/test_pr_lifecycle_skills.py` | mention | `TestPrDescriptionCostSectionWiring.test_declares_account_scoped_mode_gate` |
| `pr-cost-disclosure` | `claude/.claude/hooks/tests/test_config_lib.py` | pin | `TestLegacyPrecedence.test_state_file_value_wins_over_disagreeing_legacy_file`, the `test_content_matches_*` tests of `TestLegacyPolarity`, `TestPrCostDisclosureDoesNotUnion` |
| `pr-cost-disclosure` | `claude/.claude/hooks/tests/test_install_sh_sentinel_inventory.py` | pin | `TestConfigureMachineLevelOptInsNonInteractiveSnapshot.test_non_tty_run_leaves_full_home_snapshot_byte_identical`, `TestReportSentinelInventory.test_pr_cost_disclosure_dollars_reports_enum_value_and_source` |
| `pr-cost-disclosure` | `claude/.claude/scripts/migrate-legacy-config.sh` | mention | the comment above `_migrate_probe_legacy_location` |
| `pr-cost-disclosure` | `claude/.claude/scripts/pr-cost-section.sh` | mention | the header comment |
| `pr-cost-disclosure` | `claude/.claude/scripts/tests/test_config_py.py` | pin | `TestConfigValue.test_state_file_row_wins_over_disagreeing_legacy_file`, the `test_content_matches_*` tests of `TestConfigValue` |
| `pr-cost-disclosure` | `claude/.claude/scripts/tests/test_config_py.py` | row-planted | `TestConfigValue.test_home_only_legacy_file_does_not_activate_a_diverged_config_dir` |
| `pr-cost-disclosure` | `claude/.claude/scripts/tests/test_migrate_legacy_config.py` | pin | `TestPrCostDisclosureTwoLocationPrecedence`, `TestDeleteConfirmationPrompt`, `TestPerKeyFailureIsolation.test_pr_cost_disclosure_unrecognized_content_isolated` |
| `pr-cost-disclosure` | `claude/.claude/scripts/tests/test_pr_cost_section.py` | mention | the module docstring |
| `pr-cost-disclosure` | `claude/.claude/scripts/tests/test_pr_cost_section.py` | pin | `_write_sentinel`, `TestSentinelMixedCase`, `TestSentinelWrongValue`, `TestSentinelBlankLineThenDollars` |
| `pr-description-tighten-prose-optout` | `claude/.claude/hooks/tests/test_install_sh_sentinel_inventory.py` | pin | `TestProseTighteningOptOutSentinel.test_legacy_optout_file_present_reports_false_state` |
| `track-permission-prompts` | `claude/.claude/hooks/_lib.sh` | other file | the comment above `_lib_permission_prompt_tracking_active` |
| `track-permission-prompts` | `claude/.claude/hooks/redact-credential-values.sh` | other file | the comment above the `_lib_redact_credential_shaped_strings` call |
| `track-permission-prompts` | `claude/.claude/hooks/tests/test_config_lib.py` | pin | `TestLegacyProbeOnResolutionFailure.test_union_key_with_probe_false_does_not_probe_on_resolution_failure`, `TestLegacyProbeOnResolutionFailure.test_union_key_with_probe_false_honors_the_legacy_file_when_resolution_succeeds`, `TestLegacyPolarity.test_presence_enables`, `TestUnionBranchLocationValueFailure`, `TestMemoization.test_legacy_file_created_mid_process_does_not_affect_memoized_value` |
| `track-permission-prompts` | `claude/.claude/hooks/tests/test_lib_config_gates.py` | pin | `TestPermissionPromptTrackingActive.test_active_when_sentinel_present`, `TestPermissionPromptTrackingActive.test_uses_config_dir_when_set` |
| `track-permission-prompts` | `claude/.claude/hooks/tests/test_lib_config_gates.py` | row-planted | `_permission_prompt_tracking_switches` |
| `track-permission-prompts` | `claude/.claude/hooks/tests/test_lib_credentials.py` | other file | the section comment above the `_lib_redact_credential_shaped_strings` tests, `TestRedactCredentialShapedStrings.test_malformed_input_fails_closed_emits_nothing` |
| `track-permission-prompts` | `claude/.claude/hooks/tests/test_track_permission_prompts.py` | other file | the module docstring, `TRACK_HOOK` |
| `track-permission-prompts` | `claude/.claude/scripts/cursor-adapter/parity-exceptions.json` | other file | the `Notification\|permission_prompt\|track-permission-prompts.sh` registration entry |
| `track-permission-prompts` | `claude/.claude/scripts/reconcile-project-plugins.sh` | other file | the comment above `_audit_log` |
| `track-permission-prompts` | `claude/.claude/scripts/tests/test_migrate_legacy_config.py` | pin | `TestDeleteConfirmationPrompt` |
| `track-permission-prompts` | `claude/.claude/settings.base.json` | other file | the `permission_prompt` Notification hook command |
| `worktree-required` | `claude/.claude/hooks/_lib.sh` | mention | `_LIB_WORKTREE_REQUIRED_UNION_EXPLANATION`, the header comment of `_lib_worktree_enforcement_active` |
| `worktree-required` | `claude/.claude/hooks/_lib.sh` | other file | `_lib_worktree_enforcement_active`, `_lib_stray_marker_hint`, `_LIB_WORKTREE_REQUIRED_UNION_EXPLANATION` |
| `worktree-required` | `claude/.claude/hooks/require-worktree-for-file-writes.sh` | mention | the activation-marker list in the header comment, machine-level entry |
| `worktree-required` | `claude/.claude/hooks/require-worktree-for-file-writes.sh` | other file | the activation-marker list in the header comment, committed repo entry |
| `worktree-required` | `claude/.claude/hooks/require-worktree-for-git-writes.sh` | mention | the activation-marker list in the header comment, machine-level entry |
| `worktree-required` | `claude/.claude/hooks/require-worktree-for-git-writes.sh` | other file | the activation-marker list in the header comment, committed repo entry |
| `worktree-required` | `claude/.claude/hooks/tests/_cursor_gate_matrix_helpers.py` | other file | `_require_worktree_sentinel` |
| `worktree-required` | `claude/.claude/hooks/tests/_cursor_payloads.py` | other file | `make_linked_worktree` |
| `worktree-required` | `claude/.claude/hooks/tests/conftest.py` | other file | the `opted_in_repo`, `stray_marker_repo`, `staged_marker_repo` and `repo_with_optout` fixtures |
| `worktree-required` | `claude/.claude/hooks/tests/test_config_lib.py` | mention | `TestPrecomputedArgsArityGuard.test_location_value_rejects_five_args` |
| `worktree-required` | `claude/.claude/hooks/tests/test_config_lib.py` | pin | `TestLegacyProbeOnResolutionFailure.test_worktree_required_probes_home_legacy_file_on_resolution_failure`, `TestUnionSemantics` |
| `worktree-required` | `claude/.claude/hooks/tests/test_cursor_adapter_gate_matrix_leading_cd.py` | other file | `_add_linked_worktrees` |
| `worktree-required` | `claude/.claude/hooks/tests/test_install_sh_machine_level_opt_ins.py` | pin | `TestDisableStillEnabledReport.test_disabling_at_config_dir_with_surviving_home_legacy_file_reports_still_enabled` |
| `worktree-required` | `claude/.claude/hooks/tests/test_install_sh_sentinel_inventory.py` | other file | `TestSentinelInventoryArray.test_inventory_names_exactly_the_three_repo_markers_and_not_the_retired_optout`, `TestReportSentinelInventory.test_enable_hint_shown_for_every_disabled_repo_marker` |
| `worktree-required` | `claude/.claude/hooks/tests/test_install_sh_sentinel_inventory.py` | pin | `TestReportSentinelInventory.test_legacy_file_row_reports_legacy_file_source`, `TestReportSentinelInventory.test_worktree_required_falls_back_to_home_legacy_probe_on_resolution_failure`, `TestReportSentinelInventory.test_config_dir_or_home_union_prints_home_value_when_it_differs` |
| `worktree-required` | `claude/.claude/hooks/tests/test_lib_config_gates.py` | other file | `TestWorktreeEnforcementActive.test_active_when_config_dir_unresolvable_and_home_empty_but_repo_has_committed_sentinel`, `TestWorktreeEnforcementActive.test_committed_sentinel_not_defeated_by_optout_when_config_dir_unresolvable_and_home_empty` |
| `worktree-required` | `claude/.claude/hooks/tests/test_lib_config_gates.py` | pin | `TestWorktreeEnforcementActive.test_active_when_config_dir_absent_sentinel_but_home_claude_has_it`, `TestWorktreeEnforcementActive.test_active_when_config_dir_unresolvable_but_home_claude_has_sentinel` |
| `worktree-required` | `claude/.claude/hooks/tests/test_require_worktree_for_file_writes.py` | other file | `TestRequireWorktreeForFileWrites.test_stray_untracked_marker_still_denies`, `TestRequireWorktreeForFileWrites.test_stray_untracked_marker_deny_includes_hint`, `TestRequireWorktreeForFileWrites.test_machine_marker_only_deny_omits_stray_hint`, `TestRequireWorktreeForFileWritesHomeExemption` |
| `worktree-required` | `claude/.claude/hooks/tests/test_require_worktree_for_git_writes.py` | other file | `TestRequireWorktreeForGitWrites.test_stray_untracked_marker_still_denies`, `TestRequireWorktreeForGitWrites.test_stray_untracked_marker_deny_includes_hint`, `TestRequireWorktreeForGitWrites.test_machine_marker_only_deny_omits_stray_hint`, `TestRequireWorktreeForGitWrites.test_sentinel_as_directory_treated_as_unopted` |
| `worktree-required` | `claude/.claude/hooks/tests/test_require_worktree_for_git_writes.py` | row-planted | `TestMachineMarkerUnderConfigDir.test_legacy_home_claude_marker_still_enforces_once_config_dir_set` |
| `worktree-required` | `claude/.claude/scripts/migrate-legacy-config.sh` | mention | the comment above `literal_home_path` |
| `worktree-required` | `claude/.claude/scripts/tests/test_config_py.py` | mention | `TestSchema.test_worktree_required_row_matches_known_columns` |
| `worktree-required` | `claude/.claude/scripts/tests/test_config_py.py` | pin | `TestConfigGetShExitCodes.test_enabled_key_exits_0_and_prints_value` |
| `worktree-required` | `claude/.claude/scripts/tests/test_config_py.py` | row-planted | `TestConfigValue.test_config_dir_override_skips_the_config_dir_or_home_union` |
| `worktree-required` | `claude/.claude/scripts/tests/test_config_set.py` | pin | `TestWriteRefusedExitsOne.test_row_written_but_overridden_by_a_home_legacy_sentinel_names_that_file_and_when_it_counts` |
| `worktree-required` | `claude/.claude/scripts/tests/test_migrate_legacy_config.py` | pin | `TestDeleteConfirmationPrompt`, `TestTTYInvarianceOfEnforcementCriticalImport`, `TestEnforcementCriticalDirectionAwareImport`, `TestSchemaRowValidation` |
| `worktree-required` | `install.sh` | other file | `REPO_MARKER_INVENTORY` |
