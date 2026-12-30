# config-keys.psv schema provenance

For every one of the 20 keys in `config-keys.psv`, this table traces the
actual current call site(s) and records the current fail-direction on a
`_lib_config_dir`/`config_dir()` resolution failure. The four
enforcement-critical keys (`worktree_required`, `round_consult_gate`,
`commit_stall_block`, `authorization_boundary_restore`)
are each confirmed individually below, not asserted only in aggregate.

Legend:
- **Call site(s)**: where the key is read today, file plus function or section.
- **Fail direction on resolution failure**: what the call site does today
  when `_lib_config_dir`/`config_dir()` itself cannot resolve (relative
  `CLAUDE_CONFIG_DIR`, or empty/unset `$HOME` with `CLAUDE_CONFIG_DIR` also
  unset).

## Enforcement-critical keys (individually confirmed)

### `worktree_required`

- Call site: `claude/.claude/hooks/_lib.sh`'s `_lib_worktree_enforcement_active`
  (delegated to by every gate or guard that calls it). After its own
  committed-repo-sentinel check, this function calls `_config_enabled
  worktree_required` — a single call, no raw `[ -f ]` probe at the call
  site itself.
- Fail direction on resolution failure: enforced unless a per-repo opt-out
  exists. The causes of the failure are a relative `CLAUDE_CONFIG_DIR`, or
  `CLAUDE_CONFIG_DIR` unset or empty with `$HOME` unset or empty.
  `_config_enabled` exits 2, and
  `_lib_worktree_enforcement_active` treats only exit 1 (an explicit `false`)
  as not enforced, so it enforces. A committed `.claude/worktree-required`
  enforces even over an opt-out.

### `round_consult_gate`

- Call site: `_lib.sh`'s `_lib_round_consult_gate_disabled` (delegated to by
  `require-architect-consult.sh`). `_config_enabled round_consult_gate`,
  with an explicit `case "$?"` distinguishing exit 1 (disabled) from every
  other exit (armed).
- Fail direction on resolution failure: `return 1` — the gate stays armed
  (fails toward requiring the consult), the safe direction for a gate this
  key switches off.

### `commit_stall_block`

- Call site: `advance-past-commit-stall.sh`. `CONFIG_DIR=$(_lib_config_dir)
  || exit 0` resolves the config dir directly (needed later in the script
  for its log/state paths), then `_config_enabled commit_stall_block` gates
  the rest of the hook via an explicit `case "$?"` — only exit 1
  (explicitly disabled) exits; every other code falls through and the hook
  proceeds — no raw `[ -f ]` probe against `$CONFIG_DIR` for this key at the
  call site itself.
- Fail direction: **two distinct failure modes, two distinct directions**.
  An unresolvable config dir (the `CONFIG_DIR=$(_lib_config_dir) || exit 0` line's own failure) exits
  0 before `commit_stall_block`'s schema row is ever read — "no kill-switch
  location to check," so the hook does not block on the strength of an
  unreadable kill switch. Config-keys.psv itself being unreadable (exit 3
  from the later `_config_enabled` call), or readable but missing
  `commit_stall_block`'s own row (exit 4), is different: `commit_stall_block`
  is one of the four enforcement-critical keys, and its fail-closed
  direction is "stays armed," the same class as `round_consult_gate` and
  `authorization_boundary_restore` — the `case "$?"` at the call site keeps
  the hook running rather than collapsing exit 3 or 4 into the same "off"
  outcome as exit 1 (explicitly disabled).
- This exit-3/4 direction is observable end to end: with `config-keys.psv`
  unreadable or missing `commit_stall_block`'s row, the hook still fires
  even when `claude-config.toml` carries `commit_stall_block = false`,
  because the key stays armed by design. The exit-3 and exit-4 case tests
  in `test_advance_past_commit_stall.py` pin it with such a row, and
  `docs/commit-stall-block.md` states the gap.

### `authorization_boundary_restore`

- Call site: `restore-authorization-boundary-on-compact.sh`: a bare
  `_config_enabled authorization_boundary_restore` whose status selects a
  `case`, with no raw `[ -f ]` probe at the call site itself.
- Fail direction on resolution failure: the boundary text is skipped
  (advisory hook; an unresolvable config dir leaves no kill-switch location
  to check, so it omits the text rather than guessing). The message has a
  second part, the autonomous-shipping statement, which depends only on the
  repo root guard and not on this key, so this key's kill switch silences
  only the boundary text. An unresolvable config dir therefore skips the
  boundary text and still emits the statement for an eligible root.

## Remaining sixteen keys

### `permission_prompt_tracking`

- Call site: `track-permission-prompts.sh`, gated by `_lib_permission_prompt_tracking_active`
  in `_lib.sh`.
- Fail direction on resolution failure: `exit 0` (hook takes no action;
  tracking silently doesn't fire).

### `error_mode_nudge`

- Call site: `nudge-error-mode-analysis.sh`. `CONFIG_DIR=$(_lib_config_dir)
  || exit 0` resolves the config dir directly (needed later for its
  marker/checkpoint/log paths), then `_config_enabled error_mode_nudge ||
  exit 0` gates the rest of the hook — no raw `[ -f ]` probe against
  `$CONFIG_DIR` for this key at the call site itself.
- Fail direction on resolution failure: `exit 0` (nudge doesn't fire).

### `cost_ledger_recording`

- Call site: `claude/.claude/scripts/transcript_analysis/cost_ledger.py`'s
  `_cost_ledger_report` (`--record` path), through
  `_config.config_enabled("cost_ledger_recording")`.
- Fail direction on resolution failure: recording is refused and nothing is
  written, because an unresolvable config dir is not treated as "enabled".

### `pr_cost_recording`

- Call site: `claude/.claude/scripts/transcript_analysis/pr_cost.py`'s
  `_pr_cost_report` (`--record` path), through
  `_config.config_enabled("pr_cost_recording", config_dir_override=account_config_dir)`
  once per root in `for root in roots`, in every mode, with
  `account_config_dir = root.parent`. `--all-accounts` only lets more than
  one root through and switches the not-opted-in outcome between skip and
  exit.
- Fail direction on resolution failure: recording is refused. An
  unresolvable default config dir exits 2 in `_resolve_cost_roots`. The
  defensive `None` arm skips the account under `--all-accounts` and exits 1
  otherwise.
- Second call site: `claude/.claude/scripts/transcript_analysis/routing_guard.py` (`routing_guard._read_opt_in`,
  the `routing-guard` subcommand's one read of this key, for both its capture and compute modes).
  - Fail direction: **refused**. Either mode proceeds only when the read resolves opted in; any other
    outcome stops it.

### `pr_cost_disclosure`

- Call site: `claude/.claude/scripts/pr-cost-section.sh`.
- Fail direction on resolution failure: exits 1 (disabled) — matches the
  key's `false` default.

### `pr_description_tighten_prose`

- Call site: `claude-skills/skills/pr-description/SKILL.md`'s "Prose
  tightening pass" section (prose, instructing the agent to run
  `config-get.sh pr_description_tighten_prose` — the same single
  config-dir resolution `_config_enabled` uses).
- Fail direction on resolution failure: `config-get.sh`'s exit 3 (see that
  script's own header for the full exit-code table) skips the pass, per
  `pr-description/SKILL.md`'s "Prose tightening pass" section — failing
  toward off.

### `handoff_nudge`

- Call site: `nudge-handoff-near-context-cap.sh` (two read sites —
  a script-level `CONFIG_DIR` resolution, and `_config_enabled
  handoff_nudge` gating the nudge itself, both inside `run_check_mode`).
- Fail direction on resolution failure: the kill switch reads as absent
  (nudge behaves as enabled/undisabled) — an unresolvable config dir does
  not block a resolved-earlier nudge.

### `memory_audit_nudge`

- Call site: `nudge-memory-store-audit.sh` (two read sites — the
  script-level `CONFIG_DIR=$(_lib_config_dir)` resolution, and
  `_config_enabled memory_audit_nudge` gating the scan itself).
- Fail direction on resolution failure: the kill switch reads as absent
  (nudge behaves as enabled/undisabled) — an unresolvable config dir
  already exited the whole script before the kill switch is checked.
- Fail direction on schema-read failure: **enabled**. An unreadable
  `config-keys.psv`, an absent `memory_audit_nudge` row, or a truncated row
  keeps the nudge firing, since every `_config_enabled` status other than the
  disabled one falls through enabled.
- Malformed-value grammar: a non-bare value such as a quoted `"false"` is a
  skipped line, so the nudge keeps firing.

### `consume_durable_continuity`

- Call site: `consume-durable-continuity-file-on-read.sh`.
  `CONFIG_DIR=$(_lib_config_dir) || exit 0` resolves the config dir
  directly (needed later for its handoff/brief glob paths), then
  `_config_enabled consume_durable_continuity || exit 0` gates the rest of
  the hook — no raw `[ -f ]` probe against `$CONFIG_DIR` for this key at
  the call site itself.
- Fail direction on resolution failure: `exit 0` — the hook takes no
  action (does not consume/inject the continuity file) rather than guess.

### `session_title_from_branch`

- Call site: `set-session-title-from-branch.sh` (machine check only —
  the separate repo-scope check reads
  `$MAIN_WORKTREE_ROOT/.claude/session-title-disabled`, a committed repo
  marker that is not a config key). The machine check is a single `_config_enabled
  session_title_from_branch || exit 0` with no raw `[ -f ]` probe of its
  own — no separate `CONFIG_DIR` resolution even runs at this call site,
  since `_config_enabled` resolves it internally.
- Fail direction on resolution failure: `exit 0` — "An unresolvable config
  dir leaves no kill-switch location to check, so this hook fails open
  (today's auto-titler behavior) rather than guess" (the hook's own
  comment).

### `round_consult_round2_pilot`

- Call site: `record-session-config-keys.sh` reads the key, as it does every
  schema key, and logs its state. `transcript_analysis/routing_guard.py`
  reads that logged state. Once the routing guard stops reading the key, the
  schema row can go with every site that names the key, and a
  `claude-config.toml` that still holds it then warns on every read.
- Fail direction on resolution failure: no behavior changes. When the config
  dir cannot resolve, `record-session-config-keys.sh` writes no row and
  prints its no-row notice. When one key's read fails, the row carries
  `unreadable`. Either way the routing guard treats the key's state as
  unknown and refuses the branch.

### `test_selection_tracking`

- Call site: `claude/.claude/scripts/select-tests.py`'s `_append_log_line`,
  shared by `record_selection` and `record_duration`, both called from
  `main()`.
- Fail direction on resolution failure: on resolution failure, logging is
  skipped — matching this key's off-by-default polarity, an unresolvable
  config dir must not turn into a failed test run over a telemetry write.

### `architect_fix_plan_pilot`

- Call site: none. The session config-keys
  recorder logs its state, and `transcript_analysis/routing_guard.py` reads
  that logged state.
- Fail direction on resolution failure: no behavior changes. When the config
  dir cannot resolve, `record-session-config-keys.sh` writes no row and
  prints its no-row notice. When one key's read fails, the row carries
  `unreadable`. Either way the routing guard treats the key's state as
  unknown and refuses the branch.

### `review_orchestrator_routing`

- Call site: `require-review-orchestrator-routing.sh`, through
  `_config_enabled`.
- Fail direction: only exit 0 from `_config_enabled` routes. Any other
  exit, including an unresolvable config dir, an unreadable schema or a
  missing row, allows the call, which leaves the round inline.

### `plugin_bootstrap`

- Call site: `bootstrap-project-plugins.sh`, a single `_config_enabled
  plugin_bootstrap || exit 0` ahead of any repo read, then `CONFIG_DIR=$(_lib_config_dir)
  || exit 0` for the trust-record, registry, and audit-log paths.
- Fail direction on resolution failure: `exit 0` — the hook installs
  nothing rather than guess.
- Fail direction on schema-read failure: **disabled**. An unreadable
  `config-keys.psv` or an absent `plugin_bootstrap` row exits the hook (the
  `_config_enabled` statuses 3 and 4). A malformed or wrong-type value in
  `claude-config.toml` falls back to the schema default `true`.

### `agent_branch_records`

- Call site: `branch_records_status` in `_branch-records-lib.sh`, a single
  `_config_enabled agent_branch_records` ahead of any archive-root read. Both
  cleanup scripts call it, and so does the retention sweep in `review-ledger.sh`.
- Fail direction on resolution failure: **keep every item**. The
  `_config_enabled` statuses 2, 3 and 4 make the archive `unavailable`, so a
  cleanup script removes no worktree and exits 1. On statuses 3 and 4 the ledger
  sweep keeps every due ledger file, warns, and does not change its exit status.
  Status 2 never reaches the sweep, because `review-ledger.sh` exits 2 at its
  config-directory resolution first.
- Fail direction on a malformed or unreadable enabling line: **keep every
  item**. When `_config_enabled` reads the key as off, `branch_records_status`
  makes the archive `unavailable` unless `claude-config.toml` provably does not
  exist or was read and holds no offending line.
  `docs/agent-branch-records.md` § "Fail direction" holds the residuals, and
  the reason table's last row holds the condition list. The ledger sweep keeps
  every due ledger file, warns, and does not change its exit status.
- Check scope: the check does not run when `_config_enabled` reads the key as
  on, so a `= true` line followed by a malformed duplicate still archives.
