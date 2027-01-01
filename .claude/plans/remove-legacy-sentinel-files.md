# Remove legacy sentinel-file support for config keys

## Context

Goal: make `claude-config.toml` the only source for every config key, so that no hook, script or installer reads, imports or reports a legacy per-key sentinel file.

Ask: "Ask the architect. Keep in mind I want to deprecate support for the legacy file altogether. It’s too much complication for this repo" (carried from a handoff); "Approved but there's lots of prose and I think  a lot of it can be removed when the sentinel file support is fully deprecated " (carried from a handoff)

A config key is still honored from a legacy file when `claude-config.toml` has no conforming row for it, so each such key has two sources of truth and precedence rules between them (issue #1524). The removal is outright, with no deprecation warning period. The outcome is one reader path per key, no import script, and less prose describing precedence.

Series: this is PR 3, the removal, of the series in `.claude/plans/hook-tests-use-config-rows.md`. PR 1a (#1659), PR 1b (#1673) and the round-2 pilot retirement (#1666) have merged, and no PR of that series follows this one.

## Approach

Each config key resolves from its `claude-config.toml` row in the one resolved config dir, or from its `config-keys.psv` default. The legacy fallback, the `$HOME/.claude` union, the import script, the default-row writer and the five schema columns that serve them are deleted, along with their tests and prose.

**User surface.** Every stow consumer gets this on `git pull`. It affects anyone whose config dir holds a legacy file and has no valid row for that key, whether or not they ever ran `install.sh` (row 23). The key then takes its default, so opt-outs turn back on, the three safety hooks among them, and opt-ins turn off. The CHANGELOG entry is how they find out (row 18).

**M1. One reader path.** `_config_resolve` in `_config.sh` and `config_value` in `_config.py` read the schema row, then the state-file row, then the default. The Bash per-location helper, internal-failure fallback and not-memoizable flag go, and so does the Python per-location helper. Exit codes 0 to 4 keep their meanings. A relative `CLAUDE_CONFIG_DIR` still gives 2. (anchors: root, row 5)

- Set aside: keeping the helpers and passing an empty legacy filename. It leaves the second path in place with nothing to read.

**M2. Six columns instead of eleven.** The grammar becomes `key|type|default|human-name|docs-anchor|prompt-description`. The `resolution` column goes with the four `legacy-*` columns, because its only other value exists for legacy files. (anchors: rows 5, 21, 22)

- Set aside: keeping `resolution` with one legal value. Nothing would read it.
- Set aside: keeping the union. It is a second reader path, which the goal rules out.

**M3. The torn-row check moves to `default` itself.** Both readers return their truncated-row error when `default` is not a legal value of the key's `type`. A `default` that an interrupted pull cut mid-word, for example to `fal`, is never legal. Unchecked, `_config_enabled` would read `fal` as on. Both readers already have the type check. (anchors: rows 7, 19, 20)

- Set aside: requiring a non-empty `human-name` after `default` (row 19).
- Set aside: requiring only a non-empty `default`. It accepts `fal`.

**M4. No import, and no default-row writer.** `migrate-legacy-config.sh` is deleted, and `_config_scaffold` with it. A fresh install therefore has no `claude-config.toml` until a setting is written. `install.sh`'s inventory still prints every key's value. No shipped text may say that install wrote every setting's default, because today's writer covers only six keys. (anchors: rows 1, 6, 16, 24)

- Set aside: calling `_config_scaffold` from `install.sh`. It would write all 20 defaults as explicit rows, which change no value today and block every later default change.

**M5. The installer reports two sources.** A key's source reads "config file" or "default". The opt-in prompt's recheck after writing `false` goes, because nothing can override that row. (anchors: rows 1, 5)

**M6. Prose goes with the code.** Three rules decide each edit. (anchors: rows 2, 11, 18)

- Delete text that describes precedence, import or a legacy file.
- Correct a sentence, rather than delete it, where the rest of it stays true. The main case is the warning that a row an earlier install wrote hides a later default change.
- Add no prose beyond the CHANGELOG entry and one supersession note.

**M7. Two gaps left over from PR #1837.** Two sentences in `docs/pr-cost.md` that make the same false promise are corrected, and one parameter is added to an existing test. They are not legacy removal, but both files change anyway. (anchors: rows 12, 15, 25)

**Assumption ledger**

Root: a key with a legacy file has two sources of truth, and every reader, the installer and the docs carry precedence rules between them (issue #1524).

Given: `claude/.claude/**` goes live on `git pull`, with no `install.sh` run, because stow links point into the checkout. Reason: changing how the repo installs needs a decision outside this plan. No installer step can therefore run before the readers lose the fallback.

1. `migrate-legacy-config.sh` is deleted. The question's text said that users who never ran the import would lose settings, in the two ways below. `[engineer-verified: "Delete it all (Recommended)"]` anchors: root — superseded by row23: who loses settings, which is wider than the question said
   - Opt-outs, including the three safety hooks, turn back on.
   - Opt-ins such as cost recording turn off.
2. The dispatcher's description of that label had three parts. `[unverified]` anchors: row1
   - The script, the legacy columns and their tests go.
   - The CHANGELOG lists each legacy file with the row to set instead.
   - Nothing detects leftover files.
3. The plan is reviewed against legacy removal, not against the pr-cost and cost-ledger automation goals. `[engineer-verified: "Legacy removal only (Recommended)"]` anchors: root
4. The removal has no warning period and gets its own PR before pr-cost PR 3b. Carried from a handoff. `[unverified]` anchors: root
5. All 20 rows have `resolution` `config-dir` and a `false` probe, so no shipped key uses the union. The header says the union lets "a sentinel armed before CLAUDE_CONFIG_DIR adoption" still activate. `[verified: claude/.claude/hooks/config-keys.psv:28-34, 84-103]` anchors: root
6. `migrate-legacy-config.sh:412` is `_config_scaffold`'s only production caller. An explicit row keeps its value when a default changes, and a row for a removed key warns on every read. `[verified: git grep _config_scaffold; docs/config-file.md:179-180; CHANGELOG.md:244]` anchors: row1
7. Today a non-empty `resolution` and probe column are what prove `default` complete. Every shipped row has a non-empty `human-name`. `[verified: _config.sh:939-950; config-keys.psv:84-103]` anchors: row5
8. A pull that lands only one of the reader and the schema resolves safely in both directions, because `key`, `type` and `default` keep their positions. `[verified: read of _config_schema_row, _config_resolve, schema() and config_value; not run]` anchors: row7 — superseded by row21: the scope, which is key resolution only
   - The old reader with the new schema finds text where it expects `resolution` and the probe, finds no legacy filename or polarity, and returns the default when no row exists.
   - The new reader with the old schema finds `config-dir` where it expects `human-name`.
9. No hook reads a legacy file itself. Outside `_config.sh`, the hooks name legacy files only in comments, so no hook logic changes. `[verified: git grep of every legacy filename and of the schema column parsers]` anchors: root
10. The three enforcement keys with a legacy file already have row-planted tests of a relative config dir, an unreadable schema and a missing schema row. `.claude/plans/hook-tests-use-config-rows.md` made those a prerequisite of this removal. `[verified: test_lib_config_gates.py:705-790; test_advance_past_commit_stall.py:495, :531; test_restore_authorization_boundary_on_compact.py:68-103]` anchors: root
11. The design record calls the fallback permanent because removing it "would silently disable enforcement". That reason no longer holds. All four enforcement keys default to `true`. `worktree_required` has no legacy file. `[verified: docs/design-decisions/sentinel-config-consolidation.md:25; config-keys.psv:84, 94, 96, 98]` anchors: root
12. This PR takes two gaps kept out of PR #1837. Carried from a handoff. `[unverified]` anchors: root
    - `docs/pr-cost.md:565` says that `--record` does not read the transcripts of an account that is not opted in. The scan follows links, so an opted-in account reads them when its `projects/`, or a project directory or transcript file below it, links to another account's. `[verified: read of session_scan.py:96-101, 258-275, 400-415; not run]`
    - The opt-in check runs before the ledger's git-working-tree check. `[verified: pr_cost.py:792-897]` No test pins that order. `[unverified]`
13. The `.gitignore` lines for legacy filenames are inert. They keep a leftover file in a folded install from showing as untracked in this public repo. `[verified: .gitignore:90-108, 186]` anchors: root
14. The two quotes on the `Ask:` line are still the goal. `[engineer-verified: "Yes, still the goal (Recommended)"]` anchors: root
15. The `docs/pr-cost.md` sentence correction and the added test case stay in this plan's scope. `[engineer-verified: "Keep both (Recommended)"]` anchors: root
16. Ending the default rows that install writes stays in this plan's scope. `[engineer-verified: "Stop writing them (Recommended)"]` anchors: root
17. This plan goes ahead at its `Projected diff:` without a split. `[engineer-verified: "Proceed anyway"]` anchors: root
18. The deletion stays with no warning period, and affected people find out through the CHANGELOG entry with a leftover-file check. `[engineer-verified: "CHANGELOG with check (Recommended)"]` anchors: root
19. Dropped form of M3 (/plan-review round 1): a non-empty `human-name` was to prove `default` complete. `human-name` may legitimately be empty, and `config-set.sh` then prints the key instead. That form would refuse a key whose `type` and `default` are intact. `[verified: _config.sh:613-620; config-set.sh:130-131; test_config_set.py:581]` anchors: row7
20. A `default` cut mid-word is never a legal value of its `type`. The legal values are `true`, `false` and `dollars`, and none of them begins another. Both readers already have a function that checks a value against a `type`. `[verified: _config.sh:1146-1165; _config.py:212-221; config-keys.psv:84-103]` anchors: row7
21. Row 8 holds for key resolution only. A new `install.sh` beside an eleven-column schema would take the rest of each row as `prompt-description`, so it would offer every key under the label `config-dir`. `[verified: read of install.sh:696-705, 837-845; not run]` anchors: row8
22. Both mixed pairings of reader and schema return the row's value or the default for all 20 keys, in Bash and in Python. The new-reader half predicts code that is not written yet. Verification step 4 settles it. `[unverified]` anchors: row8
23. A legacy file decides its key today when the resolved config dir has no valid row for that key, even after `install.sh` ran. The import leaves the key without a row in each case below. `[verified: migrate-legacy-config.sh:232-250, 261-318, 371-376; _config.sh:1424-1431]` anchors: root
    - The file turns off one of the three safety hooks.
    - The file is unreadable, the key's row has a value of the wrong type, or the write fails.
    - The file is in a config dir other than the one the import resolved.
    - The file was created after the last import.
24. Today's install writes a default row only for the six keys that have no legacy file. `[verified: _config.sh:1424-1431; config-keys.psv:84, 99-103]` anchors: row6
25. `docs/pr-cost.md:360` says that under `--record` branch names are sent only for opted-in accounts. The links in row 12 break that too, because every branch name the scan finds is looked up on the `origin` host. `[verified: read of pr_cost.py:397-417, 929, 984-993; not run]` anchors: row12
26. `claude/.claude/hooks/tests/test_marker_lib.py` and `claude/.claude/scripts/config-get.sh` join this plan's Critical files. `[engineer-verified: "Keep both (Recommended)"]` anchors: root
27. `claude/.claude/scripts/tests/_config_script_helpers.py` stays in this plan's scope. `[engineer-verified: "Delete them (Recommended)"]` anchors: root
28. `claude/.claude/hooks/record-session-config-keys.sh` joins this plan's Critical files. A handoff records that the engineer selected "Fix it (Recommended)" for correcting its false comment. `[unverified]` anchors: root
29. `claude/.claude/hooks/record-session-config-keys.sh` stays in this plan's scope. `[engineer-verified: "Keep it (Recommended)"]` anchors: root

## Critical files

Dispatch 1 goes first and dispatch 2 follows, because the docs and their count tests describe what dispatch 1 leaves. Both are `code-writer` dispatches, and their file sets do not overlap. HT is `claude/.claude/hooks/tests/` and ST is `claude/.claude/scripts/tests/`. Line numbers are from the branch base.

**Reuse:**
- `append_config_rows` for every fixture that becomes a row
- `_config_read_key_from_file` and `_read_key_from_file`, unchanged, as the one state-file read
- `_config_type_accepts` and `_value_matches_schema_type` for M3's check
- `hook_beside_degraded_schema` for degraded schemas

**Dispatch 1: schema, readers, installer, scripts and their tests**

Delete whole:
- `claude/.claude/scripts/migrate-legacy-config.sh`
- `claude/.claude/scripts/tests/test_migrate_legacy_config.py`
- `claude/.claude/hooks/tests/legacy-filename-references.md`, which lists only sites this PR removes

Production:
- `claude/.claude/hooks/config-keys.psv`: the 20 rows and the header go to six columns.
  - Keep the header phrase `The four enforcement-critical keys (…)`, which a test parses.
  - The header's review requirement narrows to the `default` column.
- `claude/.claude/hooks/_config.sh`:
  - `_config_schema_row` and `_config_schema_field` go to six columns.
  - Delete `_config_location_value`, `_config_resolve_fail_safe`, `_CONFIG_RESOLVED_MEMOIZABLE` and `_config_scaffold`.
  - `_config_resolve` follows M1 and M3. `_config_lookup` drops the flag.
  - `_config_warn_truncated_row`'s message covers an illegal `default`, not only an empty column.
  - Correct or cut the comments that name any deleted function, script or column.
- `claude/.claude/scripts/_config.py`:
  - `SchemaRow` and `schema()` go to six columns.
  - Delete `_location_value`.
  - `config_value` mirrors the Bash reader. It must also refuse an unrecognized `type`, as Bash does, because `_value_matches_schema_type` accepts any value for one (`:221`).
  - Leave `opt_in_unusable` unchanged.
- `install.sh`:
  - `_prompt_sentinel_opt_in` (`:626-650`): the recheck becomes the plain disabled line.
  - The two column loops (`:696`, `:837`) go to six columns.
  - `_config_key_source` and `_report_config_key` lose the legacy source, the `resolution` argument and the home-side report.
  - Delete the migration block (`:856-871`).
  - Keep the phrase `so one function reports all 20.`, which `test_doc_counts.py` pins.
- `claude/.claude/scripts/config-set.sh`:
  - `:138`: the notice drops "once nothing else overrides this row".
  - `:154-168`: only the "another writer" cause stays. Keep `§ "Resolution precedence"` in the message, which a test pins.
- `claude/.claude/scripts/_named_tests.py:136`: remove the deleted test file's entry.
- `claude/.claude/scripts/config-get.sh:12-14, 85`: correct two comments, the exit 3 clause and the exit-4 branch, to cover an illegal `default` as well as an empty one. No logic changes.
- `scripts/dev/lib-source-cost-clusters.psv:16`: the span's end anchor becomes `_config_set`.
- Comments or help strings that name a legacy file or its polarity, cut or corrected with no logic change:
  - `claude/.claude/hooks/_lib.sh:6181` (`:5546` is an unrelated guard and stays)
  - `claude/.claude/hooks/advance-past-commit-stall.sh:27-28, 66`
  - `claude/.claude/hooks/consume-durable-continuity-file-on-read.sh:108`
  - `claude/.claude/hooks/nudge-error-mode-analysis.sh:84-87`, where "this file" means the legacy file
  - `claude/.claude/hooks/nudge-handoff-near-context-cap.sh:421, 542`
  - `claude/.claude/hooks/nudge-memory-store-audit.sh:25-26`
  - `claude/.claude/hooks/record-session-config-keys.sh`
  - `claude/.claude/hooks/restore-authorization-boundary-on-compact.sh:48`
  - `claude/.claude/hooks/set-session-title-from-branch.sh:86`
  - `claude/.claude/scripts/pr-cost-section.sh:3-10, 20-23`
  - `claude/.claude/scripts/transcript_analysis/cost_ledger.py:589, 728`
  - `claude/.claude/scripts/transcript_analysis/pr_cost.py:712, 877-882, 1280`
  - `claude/.claude/scripts/transcript_analysis/pr_cost_export.py:173-176`
- `code-file-size-exceptions.toml`:
  - Delete the row for `test_migrate_legacy_config.py`.
  - Set each touched file's row to its new line count, and delete the row of a file that lands at 1,000 lines or fewer.
  - The `_config.sh` and `test_config_lib.py` seams stop naming deleted code.

Reader and schema tests:
- HT`test_config_lib.py`: delete every test of the fallback, polarity, probe, union, memoizable flag, `_config_location_value` arity and `_config_scaffold`, with the helpers only they use.
  - The case at `:386` cuts `default` mid-word on a default-`false` key and expects exit 4. The fixtures that end before `default` or empty it stay.
  - The memo test at `:2067-2098` stays. Its torn row has six columns and a `default` cut mid-word in place of an empty `resolution`, and it keeps its expectations.
  - The default fall-through test expects one schema pass (`:972`).
  - The column lists go to six (`:2474-2589`).
  - The docstring at `:1420` stops naming the migrator tests.
- HT`test_marker_lib.py:34`: import `_installed_utf8_locale_names` from `helpers`, because `test_config_lib.py` no longer imports it. No test changes.
- ST`test_config_py.py`: the same deletions and the same mid-word case for the Python reader. The hand-typed defaults test covers all 20 keys.
- ST`test_config_parser_parity.py`:
  - Delete `TestUnionKeyWithoutResolutionFailureProbe` and the legacy-file fixtures.
  - Keep the case that reads the config dir alone.
  - Cut the synthetic rows to six columns.
  - The case at `:658` cuts `default` mid-word, and one more case has an unrecognized `type`. Both readers must refuse each.
- ST`test_config_get.py`:
  - The case at `:51` cuts `default` mid-word.
  - The case at `:148-166` writes by hand the `false` row that an earlier install wrote, and expects no warning on stderr. That is its only job, because `false` is the default.
- ST`test_config_set.py`:
  - Cut the column helper (`:39-43`) and the row at `:248` to six columns.
  - The row at `:385` cuts `default` mid-word, and the case keeps its expectations.
  - The empty `human-name` test (`:581`) keeps its expectations.
  - The assertion at `:519` expects a space after the config dir, so it changes with the shorter notice.
- ST`_config_script_helpers.py`: delete `STOW_SOURCE_SETTINGS_PATH`, `stow_source_ask_rules` and `engineer_only_qualifier`, which only the deleted migrator test used.
- ST`test_branch_records_lib.py:534`: cut the synthetic row to six columns.
- HT`test_record_session_config_keys.py`:
  - Cut the column list (`:79-91`) and the synthetic row (`:166-169`) to six columns.
  - Delete `assert_polarity_agrees_with_default` and the legacy-file test (`:690`).
  - Replace the row filters by resolution or polarity with filters by `type` or `default`.
  - The two unreadable-state-file cases (`:747-783`) lose the legacy file. The permission-denied one plants a non-default row, so it still proves the file was not read.
  - The two tests that feed an illegal default through the reader (`:853-901`) stub `_config_value` instead, as the tests at `:785-851` do.
- HT`test_install_sh_sentinel_inventory.py`: delete the migration-block tests and the legacy-source tests. The test at `:457` writes a row.
- HT`test_install_sh_machine_level_opt_ins.py`:
  - Reword the text that names the deleted script or its test (`:371, 401, 430, 443`).
  - Delete the two `still resolves ENABLED` assertions (`:460, 482`), which could never fail again.
  - Correct the class docstring (`:437-441`), which describes the deleted recheck.
- ST`test_install_dev.py:176`: reword the comment that names the deleted test.

Tests that gain a case, or keep one whose legacy fixture goes. Do not delete these with the legacy cases:
- HT`test_config_lib.py:2006-2024`: keep the test of a cached second lookup. A direct write to `claude-config.toml`, bypassing `_config_set`, now changes the answer behind the cache. The second bare `_config_value` must still return the first value.
- HT`test_lib_config_gates.py:698-703`: keep the leftover `.round-consult-gate-disabled` with no row, and expect the gate to stay armed. This is the Bash reader's deny test.
- ST`test_transcript_pr_cost_export_accounts.py:218-243`: keep the leftover `.pr-cost-enabled`, spelled out because the shared constant goes. Drop the `false` row, and expect the account to be left out. This is the Python reader's deny test.
- HT`test_install_sh_sentinel_inventory.py:347-395`: run the configure-plus-report snapshot test on a home with no `claude-config.toml`, which must still be absent afterward. Run it again with a row in place of the legacy file.
- HT`test_record_session_config_keys.py:603-614`: keep the `git check-ignore` test, and list the 14 legacy filenames in the test itself.
- ST`test_transcript_pr_cost_archive.py:62-68, 196-264`: keep both unusable opt-in cases on both `--record` paths, one account and `--all-accounts`. Each keeps its current expectations, including that no transcript is parsed and no ledger row is written.
  - The key reads on: a `pr_cost_recording = true` row above a rejected `pr_cost_recording = "false"` line.
  - The key reads off: the rejected line alone.
- ST`test_transcript_pr_cost_archive.py:124`, for M7: add a case for an account that is not opted in and whose ledger is inside a git working tree. It expects the "not opted in" skip line and no exit 1.

Tests that lose a legacy arm, a legacy-only case or a mention:
- HT`test_advance_past_commit_stall.py:780, 794, 805, 858, 890`
- HT`test_consume_durable_continuity_file_on_read.py:286`
- HT`test_lib_config_gates.py:147-152, 566-601, 665, 683-690`
- HT`test_nudge_error_mode_analysis.py:174`
- HT`test_nudge_handoff_near_context_cap.py:1738`
- HT`test_nudge_memory_store_audit.py:183, 282-301` (`:1051` pins a `.gitignore` line and stays)
- HT`test_require_architect_consult.py:496, 524`
- HT`test_restore_authorization_boundary_on_compact.py:264, 281, 308`
- HT`test_set_session_title_from_branch.py:443`
- ST`_pr_cost_helpers.py:337`
- ST`test_pr_cost_section.py:12, 532-590, 759-800`: the wrong-value case becomes a row, and the cases for reading the file's content go.
- ST`test_transcript_cost_ledger.py:937`
- ST`test_transcript_pr_cost.py:737`
- ST`test_transcript_pr_cost_archive.py:12`: drop the import of the legacy filename.
- ST`test_transcript_pr_cost_export.py:524, 771`
- ST`test_transcript_pr_cost_export_accounts.py:17, 141-145, 163-216`: the live-link test links `claude-config.toml` instead. The dangling-link test goes.
- ST`test_transcript_pr_cost_gh.py:34, 891-899`: links `claude-config.toml` instead.
- ST`test_transcript_routing_guard_compute.py:24, 2015`

Dispatch 1 is checked with `scripts/venv-run.sh pytest <the changed HT and ST test files> -n 2`. `test_doc_counts.py` fails until dispatch 2 lands.

**Dispatch 2: docs, count tests and the skill**

- `claude/.claude/hooks/tests/test_doc_counts.py:721-735, 834-859`: drop the pins on deleted text and the table test's Resolution cell.
- `claude/.claude/hooks/tests/config-schema-audit.md`: cut the probe, import-location and "config-dir" resolution bullets, and the fail-safe bullet. Keep the key headings, call sites and fail directions. The fail directions at `:190` and `:246` stop naming a polarity.
- `docs/config-file.md`:
  - Delete § "Migration", the hand-edit-loss section, and the union and legacy text in § "Performance".
  - § "Resolution precedence" keeps its heading, the unresolvable-dir rule, and one fact moved in from § "Migration": an explicit row hides a later default change.
  - The schema list and key table lose the dropped columns.
  - Two entry points write the file, not three (`:234`, `:257`, `:259`).
  - `:238` must not say that another source can override the row. The command can still exit 1 after the notice, when another writer replaces the row.
  - `:284-286` loses its legacy file.
- `docs/hooks.md:176, 258, 271, 383, 448, 450, 456, 460, 789`
  - `:383` keeps its warning that a changed default does not reach an account holding an explicit `plugin_bootstrap = true` row. It must say that earlier installs wrote that row, not that current ones do.
  - The heading at `:448` names config keys instead of sentinels.
- `README.md:433`: cite the new `docs/hooks.md` heading.
- `.gitignore:90-93`: the comment must stop telling users to create the legacy files by hand. It must say that their lines keep a leftover copy out of git.
- `docs/transcript-analysis-architecture.md:673`: drop "sentinel" from "The sentinel opt-in check".
- `docs/commit-stall-block.md:47, 77`
- `docs/cost-ledger.md:17`
- `docs/cursor-adapter.md:574`: drop "once nothing else overrides it", and drop the sentence that says a `worktree_required` row in `$HOME/.claude` reaches sessions on another config dir.
- `docs/memory-audit-nudge.md:125-126`
- `docs/pr-cost.md:326, 360, 377, 563, 565, 606`. For M7:
  - `:565` must say that the promise covers each account's own transcripts. It must also say that a link at `projects/` or anywhere below it is followed into the account it points to.
  - `:360` must carry the same limit: branch names from a linked account's transcripts are sent too.
- `docs/private-project-redaction.md:214`
- `docs/session-config-keys-log.md:28`: the fail-safe sentences go with the code they describe.
- `docs/transcript-analysis-cost.md:54, 186`
- `docs/design-decisions/sentinel-config-consolidation.md`: a supersession note under the provenance line. It must say that the permanent fallback, the legacy columns and the import are gone, and why the record's reason no longer holds (row 11). It replaces the `:7` note, whose link target is deleted.
- `docs/design-decisions/architect-authored-fix-plan-pilot.md:178-183` and `docs/design-decisions/review-orchestrator-routing-gate.md:66`:
  - Each must say that a `false` row an earlier install wrote hides a later default change, and cite § "Resolution precedence" for that instead of § "Migration".
  - Neither may say that a current install or the deleted script writes such a row.
- `docs/design-decisions/architect-disposition-challenge-standing-rule.md:68`: a legacy file no longer decides the key.
- `docs/design-decisions/round2-consult-trigger-pilot.md:5`: cut the leftover-file and import sentences.
- `claude-skills/skills/pr-description/SKILL.md:87, 104, 112, 114`: name the `pr_cost_disclosure` key instead of the file or "the sentinel", and drop "trimmed and lowercased".
- `claude-skills/skills/tests/test_pr_lifecycle_skills.py:555`: pin the key name.
- `CHANGELOG.md`: one breaking entry under `[Unreleased]`. A reader who has only the entry must be able to tell whether they are affected, where, and how to fix and confirm it. It must say:
  - **Who is affected:** anyone whose config dir holds a file listed below and has no valid row for its key.
    - A past `install.sh` run does not rule that out. It never wrote rows for the three safety-hook opt-outs, and each run covered one config dir.
    - A key that has a valid row needs nothing.
  - **When:** the setting changes on `git pull`, before any `install.sh` run. A recording opt-in stays off until its row is written.
  - **Where to look:** each account's own config dir, which is `$CLAUDE_CONFIG_DIR`, or `~/.claude` when that is unset. The entry gives a one-line, read-only command, for bash and zsh, that lists which of the files exist there.
  - **How to fix it:** write each row with `config-set.sh` from that account's own session, then confirm it with `config-get.sh`. The entry cites `docs/config-file.md` § "Writing a value".
  - **Fresh installs:** `install.sh` no longer writes default rows.
  - **Which row replaces each file:**
    - `track-permission-prompts`: `permission_prompt_tracking = true`
    - `.error-mode-nudge-enabled`: `error_mode_nudge = true`
    - `.cost-ledger-enabled`: `cost_ledger_recording = true`
    - `.pr-cost-enabled`: `pr_cost_recording = true`
    - `pr-cost-disclosure` holding `dollars`: `pr_cost_disclosure = "dollars"`
    - `pr-description-tighten-prose-optout`: `pr_description_tighten_prose = false`
    - `.handoff-nudge-disabled`: `handoff_nudge = false`
    - `.memory-audit-nudge-disabled`: `memory_audit_nudge = false`
    - `.consume-durable-continuity-disabled`: `consume_durable_continuity = false`
    - `.commit-stall-block-disabled`: `commit_stall_block = false`
    - `.session-title-disabled` in the config dir: `session_title_from_branch = false`
    - `.round-consult-gate-disabled`: `round_consult_gate = false`
    - `.authorization-boundary-disabled`: `authorization_boundary_restore = false`
    - `.round-consult-round2-pilot`: `round_consult_round2_pilot = true`. The pilot is retired, so the row only keeps the value that the session config-keys log records and the routing guard compares.

Projected diff: about 4,700 changed lines, roughly 90% of them deletions. The three whole-file deletions account for 1,692.

## Verification

1. After dispatch 2, run `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py`. Cite CI's `tests` check for any whole-repo claim.
2. Run both linters:
   - `scripts/venv-run.sh ruff check claude/.claude/ claude-skills/ plugins/ evals/`
   - `scripts/list-shell-files.sh | xargs -0 scripts/venv-run.sh shellcheck`
3. Prove that the torn-row tests test something. Weaken M3's check in each reader in turn to a non-empty `default`, as a scratch edit. The mid-word case for that reader must fail. Restore the check.
4. Run both mixed pairings in a scratch directory (row 22): the merge-base readers with this branch's schema, and this branch's readers with the merge-base schema. Point `HOME` and `CLAUDE_CONFIG_DIR` inside that directory for every call, so that none reads or writes a real config dir. In each pairing, resolve all 20 keys in Bash and in Python, once with no row and once with a row that holds a non-default value. Every call must succeed and return the row's value, or the default when there is no row.
5. Probe all 14 leftover files from a scratch script, because the worktree Bash guard can refuse an inline command that names `$CLAUDE_CONFIG_DIR`. Keep `HOME` and every config dir inside a scratch directory. The planted config dir holds each file the CHANGELOG entry lists, with `dollars` in `pr-cost-disclosure`, and no `claude-config.toml`.
   - **Rows.** Run `claude/.claude/scripts/config-get.sh` for each of the 14 keys against the planted dir:
     - On the merge base, it must print the value in the entry's row for that key.
     - On this branch, it must print the key's default, which differs from that value.
     - On this branch, after `config-set.sh` writes the entry's row, it must print the same value as on the merge base.
   - **Check command.** Run the entry's command exactly as printed, in bash and in zsh. In each shell, run it with `CLAUDE_CONFIG_DIR` set to the planted dir, then with `CLAUDE_CONFIG_DIR` unset and the files only in the scratch `$HOME/.claude`. Every run must list exactly the 14 files. Repeat with an empty dir, where every run must print nothing, not even an error.
6. Confirm that nothing else creates `claude-config.toml`. Read every hit of `git grep -nE '_config_set |claude-config[.]toml|_CONFIG_STATE_FILENAME' -- install.sh claude/.claude/scripts claude/.claude/hooks ':!*/tests/*'`. The only write must be `_config_set`'s own, called from the opt-in prompt in `install.sh` and from `config-set.sh`.
7. Search the repo for anything that still names the removed mechanism. Hits may remain in `CHANGELOG.md`, `.claude/plans/`, `docs/design-decisions/` and `docs/reports/`, in the tests that plant or list a leftover file, and where a search below says so.
   - Identifiers and prose: `git grep -niE 'migrate-legacy-config|migrate_legacy_config|migrator|legacy-filename-references|_config_scaffold|_location_value|_config_resolve_fail_safe|_CONFIG_RESOLVED_MEMOIZABLE|_CONFIG_ROW_(LEGACY|RESOLUTION)|config-dir-(or|and)-home|LEGACY_PR_COST_OPT_IN|legacy[-_ ]*(per-key )?(polarity|filename|probe|import|file|sentinel|fallback)|presence-(enables|disables)|content-matches|absent this file|(else|source) overrides'`. Three files hold unrelated hits: `_post_crash_transcript.py`, `post-crash-sessions.py` and `test_author_outcome.py`.
   - Legacy filenames: `git grep -nE 'track-permission-prompts([^.]|$)|[.]error-mode-nudge-enabled|[.]cost-ledger-enabled|[.]pr-cost-enabled|(^|[^#])pr-cost-disclosure|pr-description-tighten-prose-optout|[.]handoff-nudge-disabled|[.]memory-audit-nudge-disabled|[.]consume-durable-continuity-disabled|[.]commit-stall-block-disabled|[.]session-title-disabled|[.]round-consult-gate-disabled|[.]round-consult-round2-pilot|[.]authorization-boundary-disabled'`. `.gitignore` keeps its 14 lines.
   - The tests that plant or list a leftover file are HT`test_lib_config_gates.py`, HT`test_install_sh_sentinel_inventory.py`, HT`test_record_session_config_keys.py`, HT`test_nudge_memory_store_audit.py` and ST`test_transcript_pr_cost_export_accounts.py`.
8. Run `claude-hook-review:claude-hook-review` on the schema and hook changes, and `skill-management:skill-review` on the `pr-description` change.

## Out of scope

- **`.gitignore` lines for legacy filenames.** They stay, for the reason in row 13.
- **Detecting, warning about or deleting leftover files.** The CHANGELOG entry with its check is the only notice (row 18). A notice in `install.sh` would reach only the people who run it, and would keep the legacy names in a script.
- **An installer guard against an eleven-column schema** (row 21). One pull updates `install.sh` and the schema together. If only one lands, the prompt shows the rest of the row as its description, and Enter writes nothing.
- **Default rows that earlier installs already wrote.** They stay valid, and a script cannot tell them from a deliberate setting.
- **Per-repo markers** such as `.claude/worktree-optout`. They are not key fallbacks.
- **Splitting `_config.sh`.** Issue #1117 owns it.
- **Renaming internal names that still say "sentinel"**, such as `skipped_no_sentinel` and `report_sentinel_inventory`.
- **pr-cost PR 3b** (`.claude/plans/pr-cost-runner.md`, Part B). It must not run in parallel with this PR. Its planned tests that place a legacy file beside an unusable opt-in no longer apply once this PR merges.
- **Historical records:** past CHANGELOG bullets, `docs/reports/`, merged plans, and design records whose text describes what was decided then.
