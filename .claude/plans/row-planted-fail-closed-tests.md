# Row-planted fail-closed and swap tests before the legacy-tier removal

## Context

Goal: the tests that guard a config key's fail-closed and swap-not-union behavior plant a `claude-config.toml` row, not only the key's legacy sentinel file, so the later PR that removes the legacy read tier in `claude/.claude/hooks/_config.sh` and `claude/.claude/scripts/_config.py` (sentinel-removal PR 3) cannot leave those tests passing whatever the code does.

Ask: "sure", answering "Do you want me to check whether prerequisites 1 and 2 are still open, then plan whatever remains?"

Why now: PR 1a, PR 1b (#1673) and the round-2 pilot retirement (#1666) have merged. PR 3's prerequisites are what remain before PR 3, and `.claude/plans/hook-tests-use-config-rows.md` § "Out of scope" bullet "PR 3's prerequisites" lists them. Two of the four still look open against `origin/main` at `c20449ca`:

- Row-planted replacements for the fail-closed and swap-not-union tests that plant only a legacy file.
- A recorded whole-repo `git grep` of every `legacy-filename` in `claude/.claude/hooks/config-keys.psv`, each match marked converted, pin or PR 1b.

Evidence read so far (this session, reading `origin/main`; not yet re-derived against this branch's tree):
- `round_consult_gate`: the relative-`CLAUDE_CONFIG_DIR`, unreadable-schema and schema-missing-the-row shapes plant only `.round-consult-gate-disabled`, in `claude/.claude/hooks/tests/test_lib_config_gates.py` (`TestRoundConsultGateDisabled`).
- `permission_prompt_tracking`: the swap-not-union test in the same file plants only the legacy file at `$HOME/.claude`.
- `commit_stall_block`: both schema shapes already plant rows (`test_advance_past_commit_stall.py`, the two `test_known_gap_explicit_false_is_ignored_when_schema_*` tests). Its relative-dir shape has only a silent-hook test (`test_relative_config_dir_fails_open`), which the 1a plan says does not count.
- `authorization_boundary_restore`: the two schema-shape tests in `test_restore_authorization_boundary_on_compact.py` plant no switch at all, and its relative-dir shape has hook-level tests only.

Not yet checked: whether `test_config_lib.py` already holds lib-level relative-dir row tests for these keys, and whether PR 1b already converted the nine scripts-test files that name `pr-cost-enabled` (1a plan row 57).

Scope boundaries: out of scope are PR 2 and PR 4 (undefined here; the engineer will have another session mine transcripts for them), PR 3 itself, and any production-code change. The change is test-only, in a public repository.

## Approach

Fill the 13 key × shape cells that plant only a legacy file or nothing with tests that plant a `claude-config.toml` row, give the same row and control to the two `test_config_py.py` tests that show a `$HOME/.claude` switch ignored with only a legacy file planted (M11), and record the whole-repo `git grep` of the 15 legacy filenames as a classified table in a new `claude/.claude/hooks/tests/legacy-filename-references.md`. Every re-planted or new test first shows the planted switch flips the key in the same shape as its "ignored" run, so it cannot pass on a row nothing reads or in a directory where `_lib.sh` fails to source. Once the legacy read tier is removed, each `legacy_file` arm fails on that assertion instead of passing silently.

The shapes:
- (a) A relative `CLAUDE_CONFIG_DIR`.
- (b) An unreadable `config-keys.psv`.
- (c) A `config-keys.psv` missing the key's row.
- (d) Swap-not-union: a switch in only one of `$HOME/.claude` and an absolute `CLAUDE_CONFIG_DIR`. A presence-disables key's (d) cell needs a switch in the relocated dir with none at `$HOME/.claude`, because only that direction tells a swap from a union for such a key (row 26).

Each cell is tested at the narrowest consumer that can show whether the row was read (row 8):
- `round_consult_gate`, through `_lib_round_consult_gate_disabled`: (a), (b) and (c) are the three existing legacy-only tests, which gain a `config_row` arm (M3). (d) is new and asserts both directions (M4).
- `permission_prompt_tracking`, through `_lib_permission_prompt_tracking_active`: (d) is the existing legacy-only test, which gains a `config_row` arm. Its `$HOME/.claude` direction already tells a swap from a union (row 26). (a) is new, and (b) and (c) are one new test parametrized over the two schema shapes (M5).
- `commit_stall_block`: (b) and (c) already plant a row. (a) and (d) are new lib-level tests of `_config_enabled commit_stall_block`, and (d) asserts both directions (M6).
- `authorization_boundary_restore`: (d) already plants a row with a control, and `test_kill_switch_under_config_dir_produces_no_output` covers its relocated-dir direction (row 29). (a) is new at lib level (M6). (b) and (c) are the two existing hook tests, which gain a `false` row and a control run (M7).

Outside those cells, the engineer chose to fix two `_config.py` tests the doc's first check found (row 32): `pr_cost_disclosure`'s home switch under a relocated dir, and `worktree_required`'s home switch under a `config_dir_override` (M11).

The doc lands after the tests, so its marks describe the tests as they ship (M8-M10).

Alternatives weighed:
- **One `_config_enabled` matrix for all 16 cells.** Set aside: for `round_consult_gate` and `permission_prompt_tracking` it would skip the `_lib.sh` functions their hooks call, which own the exit-code mapping (row 8). `authorization_boundary_restore`'s hook output shows whether the row was read under (b) and (c), in a file with no size ceiling.
- **Rewrite each legacy plant as a row in place.** Set aside: the tier still ships (G1), so the legacy arm still guards today's reads. The series' form keeps a `legacy_file` arm for the tier's removal to delete (row 11).
- **The two writers inline on each test, where the seven existing sites put them.** Set aside: four tests per key would repeat the same two lambdas, and removing the tier would then edit four places per key instead of one.
- **One positive test per key in place of a control inside each test.** Set aside: `test_lib_config_gates.py` has no row test for either gate key today, and an inline control keeps each test self-proving, the form `test_restore_authorization_boundary_on_compact.py:175-177` uses (row 10).
- **Name an existing relocated-dir test in each presence-disables key's (d) docstring.** Taken only for `authorization_boundary_restore`, whose two tests share one class (row 29). `round_consult_gate` has no such test. `commit_stall_block`'s is a hook test in a file with an exact ceiling (row 16), so a lib-level assertion keeps its new (d) test self-proving.
- **Assert each (b) or (c) run's exact status, 3 or 4, in place of a same-shape control.** Set aside: `_lib_round_consult_gate_disabled` returns 1 for every status but 1, so its status cannot show the schema failure caused it. No status shows the switch would be honored in that directory shape either (row 28).
- **`commit_stall_block` (d) as a hook test in `test_advance_past_commit_stall.py`, and (a) for both hook-gated keys in `test_config_lib.py`'s `TestExitCodeContract`.** Set aside: both files carry exact `split pending` ceilings, so either addition would also edit `code-file-size-exceptions.toml` and conflict with any concurrent PR that changes the file's length (row 16). The hook decides its switch with one `_config_enabled commit_stall_block` call with no override (`advance-past-commit-stall.sh:72`), so the lib-level test sees the same read (row 8). `test_config_dir_kill_switch_disables` (`test_advance_past_commit_stall.py:481`) already drives that call's exit-1 arm through the hook.
- **A pytest that fails on any unclassified legacy-filename match, in place of a doc.** Set aside: heavier than recording the grep, and the engineer chose a doc (row 3).
- **The table inside `config-schema-audit.md`.** Set aside: that doc records each key's schema provenance and fail direction, and `test_doc_counts.py` pins its headings. A reference inventory answers a different question.
- **The doc under `docs/`.** Set aside: its reader edits these tests, and the test tree already holds the one doc of its kind.
- **Fix every test the doc's first check flagged.** Set aside: the engineer selected fixing the two real gaps and narrowing the doc (row 32). Among the others, a content or readability test guards the tier itself, which PR 3 deletes (row 36), and `TestPrCostDisclosureDoesNotUnion` shows a read the row-planted swap tests cover (row 34).
- **A module-level mark per Python key, as M1 does.** Set aside: each key has one test in `test_config_py.py`, so the inline form of row 11's seven sites fits, and removing the tier edits one place per key either way.
- **Control the override test with no `CLAUDE_CONFIG_DIR`.** Set aside: `$HOME/.claude` is then the primary dir and the union never runs (`_config.py:409-411`), so the run would show the switch is read but not that the override is what keeps it out.

### Assumption ledger

**Root:** A test that shows a key ignores a switch it must not read cannot fail on a wrongful read of a `claude-config.toml` row unless it plants that row. Thirteen fail-closed and swap-not-union cells of four keys plant only the key's legacy file or nothing. Two `test_config_py.py` tests, of `pr_cost_disclosure` and `worktree_required`, also show a `$HOME/.claude` switch ignored with only its legacy file planted (row 35). Once the legacy read tier is removed (sentinel-removal PR 3), the legacy plants go inert too, and every such test passes whatever the code does. No record yet shows that every `legacy-filename` reference in the repository is accounted for.

**Givens:**
- G1. The legacy read tier in `_config.sh` and `_config.py`, and every `legacy-filename` and `legacy-polarity` in `config-keys.psv`, ship unchanged through this PR. Reason: removing the tier changes what every stow consumer's hooks read, a decision that belongs to the PR that removes it.

**Mechanisms:**
- **M1.** Two module-level marks in `test_lib_config_gates.py` parametrize each gate key's switch over a row writer and a legacy writer, with `ids=["config_row", "legacy_file"]` (row 11):
  - `_round_consult_gate_switches`, parameter `disable_round_consult_gate`: `round_consult_gate = false` through `append_config_rows`, or a touch of `.round-consult-gate-disabled`.
  - `_permission_prompt_tracking_switches`, parameter `enable_permission_prompt_tracking`: `permission_prompt_tracking = true` through `append_config_rows`, or a touch of `track-permission-prompts`.

  Each mark decorates every shape test of its key, new ones included, so removing the tier deletes one list entry per key. The `legacy_file` arms on the new tests also cover today's tier in shapes no test reaches now.

  anchors: row1, row2, row11
- **M2.** Every re-planted or new test asserts an outcome that needs its planted switch honored before it asserts the "ignored" outcome, in the same shape as the "ignored" run. Without that control, a malformed row, a renamed key, or a directory where `_lib.sh` fails to source would leave the "ignored" assertion passing (rows 10, 28). The control, by cell:
  - (a) and (d): the same `HOME` with no `CLAUDE_CONFIG_DIR`, through the real `_LIB_SH` or the real hook. A presence-disables key's (d) test first asserts that a switch in the relocated dir, with none at `$HOME/.claude`, disables the key (row 26).
  - (b) and (c) at lib level: `_lib.sh` in `hook_beside_degraded_schema`'s directory shape, with only `test_selection_tracking`'s row removed. That is the positive control the helper's docstring names (row 27).
  - (b) and (c) at hook level (M7): the real hook in the healthy shape. The degraded run asserts the boundary text is present, which a hook that fails to source `_lib.sh` cannot print (row 28).
  - M11's `_config.py` tests: `config_value` with the same `HOME`.
    - `test_home_only_legacy_file_does_not_activate_a_diverged_config_dir`: no `CLAUDE_CONFIG_DIR`.
    - `test_config_dir_override_skips_the_config_dir_or_home_union`: `CLAUDE_CONFIG_DIR` at the overridden dir and no override, so the run goes through the union (row 34).

  Once the tier is removed, each `legacy_file` arm fails on its control, so the removal cannot keep one passing silently (Verification step 2).

  anchors: root, row10, row26, row27, row28, row34
- **M3.** `round_consult_gate` (a), (b) and (c). `test_not_disabled_when_config_dir_unresolvable` (`:592`), `test_not_disabled_when_config_keys_psv_unreadable` (`:606`) and `test_not_disabled_when_config_keys_psv_readable_but_missing_round_consult_gate_row` (`:625`) take `_round_consult_gate_switches` and replace their touch with the writer.
  - (a) gains the M2 control. Its failure-shape run stays as it is.
  - (b) and (c) run the M2 control and the failure-shape run through a new `lib_sh` parameter of `_round_consult_gate_disabled`. The failure-shape run sources `_lib.sh` from `hook_beside_degraded_schema`, with `schema_without_key` `None` for (b) and `"round_consult_gate"` for (c). Their hand-linked directories link only `_lib.sh` and `_config.sh`, so `hook_beside_degraded_schema` replaces them. `symlink_hooks_lib_chain` links every helper library (row 12). Their failure messages stay.

  anchors: row6, row7, row8, row9, row12, row19, row27, row28
- **M4.** `round_consult_gate` (d). New `test_switch_disables_only_from_resolved_config_dir` asserts three runs, in order:
  - With `$HOME/.claude` empty and `CLAUDE_CONFIG_DIR` set to a dir holding the switch, the gate is disabled. A union with `$HOME/.claude`'s default would leave it armed (row 26). This run is also the `legacy_file` arm's M2 control, so its failure message names a switch nothing reads as well as a union.
  - With the switch also at `$HOME/.claude` and no `CLAUDE_CONFIG_DIR`, the gate is disabled.
  - With `CLAUDE_CONFIG_DIR` set to an empty dir, the gate is not disabled.

  anchors: row6, row9, row26
- **M5.** `permission_prompt_tracking`:
  - (d): `test_sentinel_at_home_claude_ignored_when_config_dir_points_elsewhere` (`:534`) takes `_permission_prompt_tracking_switches`, replaces its touch with the writer and gains the M2 control. Its name stays.
  - (a): new `test_home_switch_ignored_when_config_dir_unresolvable`. Tracking is active with no `CLAUDE_CONFIG_DIR` and inactive with `CLAUDE_CONFIG_DIR="relative/path"`.
  - (b) and (c): new `test_switch_ignored_when_schema_degraded`, also parametrized over `schema_without_key` in `[None, "permission_prompt_tracking"]` with `ids=["schema-absent", "row-missing"]`. That parametrization takes the form `test_restore_authorization_boundary_on_compact.py:391-393` uses. Tracking is active through the M2 same-shape control and inactive through `hook_beside_degraded_schema(tmp_path, _LIB_SH, schema_without_key=...)` (row 12). For that, `_permission_prompt_tracking_active` gains a `lib_sh` parameter that defaults to `_LIB_SH`.

  The shared helper builds every degraded directory M3 and M5 use, so no new inline copy of the schema-pruning code at `:227-233` appears.

  anchors: row6, row7, row8, row9, row12, row19, row27, row28
- **M6.** A new class, `TestOnlyResolvedConfigDirRowCounts`, calls `_config_enabled` directly through `_run_lib_call` (row 13) for the two keys whose hooks call it with no `_lib.sh` gate. Its docstring names `test_config_lib.py`'s `TestExitCodeContract` (`:298`), the main home of `_config_enabled`'s exit-code tests, so a reader of either finds the other.
  - (a), parametrized over `commit_stall_block` and `authorization_boundary_restore`: a `false` row at `$HOME/.claude` gives exit 1 with no `CLAUDE_CONFIG_DIR` and exit 2 with `CLAUDE_CONFIG_DIR="relative/path"`. It sits at lib level because neither hook's output shows whether the row was read in this shape: `advance-past-commit-stall.sh` exits before the call, and the compact hook treats exits 1 and 2 alike (row 8). This is the lib-level test the prerequisite asks for (row 19).
  - (d), for `commit_stall_block`: M4's three runs, as exit codes. A `false` row only in the relocated dir gives exit 1. The row also at `$HOME/.claude` gives exit 1 with no `CLAUDE_CONFIG_DIR`. An empty relocated dir then gives exit 0. Approach's alternative of a hook-level `commit_stall_block` (d) test gives why it sits at lib level.

  anchors: row6, row8, row9, row13, row16, row19, row26
- **M7.** `authorization_boundary_restore` (b), (c) and (d):
  - (b) and (c): `test_emits_output_when_config_keys_psv_unreadable` (`:69`) and `test_emits_output_when_config_keys_psv_readable_but_missing_row` (`:84`) each write `authorization_boundary_restore = false` at `$HOME/.claude` and run the real hook once, asserting no output, before their degraded-schema run. The degraded run's assertions stay. `:394` covers the same cells for the shipping statement and stays unplanted.
  - (d): `test_legacy_home_kill_switch_ignored_when_config_dir_set` (`:170`) gains two docstring sentences naming `test_kill_switch_under_config_dir_produces_no_output` (`:159`) as the case a union fails (row 29).

  anchors: row7, row8, row9, row10, row26, row28, row29
- **M8.** The doc lives at `claude/.claude/hooks/tests/legacy-filename-references.md`, beside `config-schema-audit.md`. Its contents, in order:
  - A lead: it lists every tracked test and production file that names a `config-keys.psv` `legacy-filename`, and what removing the legacy read tier does to each reference. It defines the tier as the fallback in `_config.sh` and `_config.py` that reads a key's legacy file when `claude-config.toml` holds no row for the key.
  - A sentence saying the table is a snapshot of the command at the commit that last changed the file, to rerun before relying on it.
  - The command in a `bash` block: one `git grep -n -F` with one `-e` per non-empty `legacy-filename`, the 15 names written out, `.round-consult-round2-pilot` among them.
  - One sentence naming the matches it leaves out: `.claude/plans/`, `docs/`, other Markdown files, `.gitignore` and `config-keys.psv` itself.
  - One sentence saying a test that writes a legacy file by the name `config-keys.psv`'s `legacy-filename` column gives, not a literal name, is outside the table, and naming `test_config_parser_parity.py` and `test_record_session_config_keys.py`, which do so with no literal match (row 41).
  - The marks (M9), then the invariant (M10).
  - One table with columns `Legacy filename | File | Mark | Where`, one row per filename, file and mark, sorted by filename then path. `Where` names, by case:
    - A match in a test: the test functions, or their class when every match in it shares the mark.
    - A match inside a module-level parametrize mark: the mark.
    - A match in a production file: the constant or comment.

    The table holds no line numbers.

  The doc names no PR number or series label.

  anchors: row3, row4, row18, row25, row41
- **M9.** The doc defines four marks in its own words:
  - `row-planted`: the test writes the key's `claude-config.toml` row. A legacy-file write in it, or in the parametrize mark it takes, is a `legacy_file` arm beside a `config_row` arm.
  - `pin`: the test exercises legacy-file handling itself, such as the read tier honoring a legacy file, a row outranking one, the tier's handling of a legacy file's content or of one it cannot read, or the migration import or install inventory reading one.
  - `mention`: the reference creates no file, such as a docstring, a comment, runtime text, or an assertion that a message omits the name.
  - `other file`: the string names something other than the key's legacy file, such as the per-repo `.claude/worktree-required` marker or the `track-permission-prompts.sh` hook.

  These depart from row 4's three marks in four ways:
  - `row-planted` replaces "converted", because a durable doc carries no term a PR series defined, and the mark says what the test does now.
  - No `PR 1b` mark, because PR 1b has merged (row 17). A site it owned is now one of the other marks, or an M10 gap.
  - `mention` and `other file` exist because most matches outside plans create no file. `test_require_architect_consult.py:496` asserts a reason omits `.round-consult-gate-disabled`, and `settings.json:691` names the hook `track-permission-prompts.sh`.
  - Prose matches are named by path, not counted, because every later plan that names a legacy filename would make a count stale.

  anchors: row4, row17, row18, row32
- **M10.** One invariant, as the doc states it and as dispatch 2 applies it:
  - The doc states, in order:
    - The invariant: no listed test of a key's resolved value creates the key's legacy file only to show the key ignores it because of where the file sits or because the schema is degraded. Each such test also writes the key's row, or pairs with a control that needs the file honored.
    - The control: it plants the same file in the same place, and differs from the ignoring run only in the config dir, override or schema that should make the key ignore the file. It runs in the same test or in a separate one. A separate control pairs when the control's docstring names the ignoring test, by name or as the test beside it, or when the ignoring test's docstring names the control.
    - Where the file sits: at `$HOME/.claude` under a relocated or unresolvable config dir, or outside a `config_dir_override`. A degraded schema: `config-keys.psv` missing, unreadable or lacking the key's row.
    - What counts: a test of a resolved value asserts through `_config_enabled`, `_config_value`, `_config.py`'s `config_enabled` or `config_value`, a `_lib.sh` gate or a hook.
    - What it leaves out: a test of a legacy file's own content or readability is a `pin` (M9), whatever it asserts.
    - Its one exception: `test_config_lib.py`'s `TestPrCostDisclosureDoesNotUnion` plants only a legacy file. `_config_resolve` picks a key's location without reading its type, so the row-planted swap tests (M4-M7) cover the read it shows. `TestConfigDirOrHomeRowsAreAllBoolTyped` keeps an enum-typed key such as `pr_cost_disclosure` out of the union.
    - The guard: no test enforces the invariant (row 3 chose a doc over a pytest), so the doc's rerun sentence (M8) is its only guard against drift.
  - Dispatch 2 stops and reports to the engineer any match that breaks the invariant, and does not fix it. The engineer chose to fix the two tests M11 re-plants (row 32), so a fix for any other match goes past that answer and may need a file this plan does not list.

  The invariant covers where a file sits and a degraded schema because tests of those shapes guard behavior that outlives the tier, which PR 3 deletes (row 36).

  anchors: root, row1, row2, row3, row22, row32, row34, row36
- **M11.** Two `test_config_py.py` tests show a `$HOME/.claude` switch ignored with only its legacy file planted and no control (row 35). Each gains an inline `pytest.mark.parametrize` over a row writer, through `append_config_rows`, and a legacy writer, with `ids=["config_row", "legacy_file"]`. That is the form row 11's seven sites use for one test per key. Each runs its M2 control before its "ignored" assertion:
  - `test_home_only_legacy_file_does_not_activate_a_diverged_config_dir` (`:252`), parameter `enable_dollars_disclosure`: `pr_cost_disclosure = "dollars"` as a row, or `dollars` written to `pr-cost-disclosure`. `config_value` reads `"dollars"` with no `CLAUDE_CONFIG_DIR`, then `"false"` with `CLAUDE_CONFIG_DIR` at an empty dir. This test cannot see a union, because the union returns `true` only on a literal `true` (row 34). `test_every_config_dir_or_home_row_is_bool_typed` (`:128`) guards that instead, so Verification step 2's edit B leaves this key's row alone.
  - `test_config_dir_override_skips_the_config_dir_or_home_union` (`:184`), parameter `enable_worktree_enforcement`: `worktree_required = true` as a row, or a touch of `worktree-required`. With `CLAUDE_CONFIG_DIR` at the empty account dir, `config_value` reads `"true"` through the union with no override, then `"false"` with that dir as `config_dir_override`. The two runs differ only in the override.

  Both names stay. The first matches its shell twin at `test_config_lib.py:768`, which stays unchanged (row 16). M5 likewise keeps its re-planted test's name. In each docstring, "a legacy file" becomes "a switch". The file stays far under the line limit with no ceiling row (row 37).

  PR 3 as recorded removes only the tier, not `worktree_required`'s union (row 36). If a later change drops that union, the override test's control fails, rather than passing on a premise that no longer holds.

  anchors: row11, row16, row32, row34, row35, row36, row37, row38

**Rows:**
1. The row-planted tests close every missing key × shape cell for all four keys. [engineer-verified: "All four keys, every missing shape (Recommended)"]
2. The option description behind row 1, which the dispatching session wrote: cover each key × shape cell (relative `CLAUDE_CONFIG_DIR`, unreadable schema, schema missing the row, swap-not-union) that plants only a legacy file or nothing, for `round_consult_gate`, `permission_prompt_tracking`, `commit_stall_block` and `authorization_boundary_restore`. This plan also counts a cell with no test at all as missing. [unverified]
3. The recorded `git grep` lives in a doc, as a table of test files. [engineer-verified: "Test-file table in a doc (Recommended)"]
4. The option description behind row 3, which the dispatching session wrote: a table listing only test and production files per legacy-filename, each marked converted, pin or PR 1b, with the exact `git grep` command beside it, plan and doc prose matches summarized by count, and the doc's location and name left to this plan. [unverified]
5. The tests and the doc ship in one PR. [engineer-verified: "One PR (Recommended)"]
6. The four keys resolve `config-dir` with `legacy-probe-on-resolution-failure` false (`config-keys.psv:87`, `:96`, `:98`, `:100`). On a relative `CLAUDE_CONFIG_DIR`, `_config_resolve` returns 2 without reading any location (`_config.sh:969-991`). With an absolute `CLAUDE_CONFIG_DIR` it reads that directory alone, because only a `config-dir-or-home` key adds `$HOME/.claude` (`_config.sh:912-917`). [verified: reads]
7. With `config-keys.psv` missing, unreadable or lacking the key's row, `_config_resolve` returns 3 or 4 from `_config_schema_row` before it reads any state file (`_config.sh:862-864`). [verified: read]
8. The consumers:
   - `_lib_round_consult_gate_disabled` returns 0 only on `_config_enabled` exit 1 (`_lib.sh:5569-5582`).
   - `_lib_permission_prompt_tracking_active` returns `_config_enabled`'s status unchanged (`_lib.sh:3418-3420`).
   - `advance-past-commit-stall.sh` exits on an unresolvable config dir before it calls `_config_enabled` (`:62`), and after the call exits only on 1 (`:72-76`).
   - `restore-authorization-boundary-on-compact.sh` keeps the boundary text on exits 0, 3 and 4 and skips it on 1 and 2 (`:53-61`).

   [verified: reads]
9. Coverage today, by cell:
   - `round_consult_gate`: (a) `test_lib_config_gates.py:592`, (b) `:606` and (c) `:625` touch only `.round-consult-gate-disabled`. No (d) test exists in either direction. `test_config_lib.py:299` runs (a) with nothing planted.
   - `permission_prompt_tracking`: (d) `test_lib_config_gates.py:534` touches only `track-permission-prompts`. No (a), (b) or (c) test drives `_lib_permission_prompt_tracking_active`.
   - `commit_stall_block`: (b) `test_advance_past_commit_stall.py:495` and (c) `:531` write `commit_stall_block = false`. (a) `:759` plants nothing, and the hook exits before `_config_enabled`. `:481` plants a `false` row only in the relocated dir, and no test plants one at `$HOME/.claude` under a relocated dir.
   - `authorization_boundary_restore`: (b) `test_restore_authorization_boundary_on_compact.py:69`, (c) `:84` and the parametrized `:394` plant nothing. (a) `:211` and `:379` plant nothing, and the hook skips the text on exit 2 as on 1. (d) `:170` writes a row at `$HOME/.claude` and runs a control, and `:159` writes one only in the relocated dir.

   [verified: reads]
10. `test_restore_authorization_boundary_on_compact.py:175-177` runs the hook once with `CLAUDE_CONFIG_DIR` unset to show the planted row silences it, before asserting the relocated run ignores it. An "ignored" assertion with no such run would also pass if the row were malformed or named a renamed key. [verified: read]
11. Seven tests parametrize a row writer against a legacy writer with `ids=["config_row", "legacy_file"]`, each inline on one test: `test_consume_durable_continuity_file_on_read.py:288`, `test_nudge_error_mode_analysis.py:175`, `test_nudge_handoff_near_context_cap.py:1742`, `test_require_worktree_for_git_writes.py:1207`, `test_restore_authorization_boundary_on_compact.py:274`, `test_set_session_title_from_branch.py:445` and `test_transcript_cost_ledger.py:791`. [verified: Grep]
12. `hook_beside_degraded_schema(tmp_path, hook, schema_without_key=...)` symlinks any file into a fresh directory beside the lib chain, with `config-keys.psv` absent or pruned of one key, and returns the symlink (`claude/.claude/tests/helpers.py:2698-2712`). `symlink_hooks_lib_chain` skips a name already linked (`:2672-2686`). Passing `_LIB_SH` therefore yields a sourceable `_lib.sh` beside a degraded schema. I did not run it. [verified: read]
13. `_run_lib_call(call, env)` sources `_LIB_SH` and runs one statement under an explicit environment (`claude/.claude/hooks/tests/_lib_sh_helpers.py:67-76`). `test_lib_config_gates.py:19` already imports `_LIB_SH` from that module. [verified: read]
14. An empty `legacy-polarity` makes `_config_location_value` skip the legacy file and fall back to the schema default (`_config.sh:715-718`). The six keys at `config-keys.psv:101-106` already have both legacy columns empty. [verified: reads]
15. No production Python reads the four keys: every match for their names in a `.py` file under `claude/.claude/scripts/` sits in `scripts/tests/`. [verified: Grep]
16. `test_advance_past_commit_stall.py` and `test_config_lib.py` carry `split pending` rows with exact ceilings of 1643 and 3111 (`code-file-size-exceptions.toml:53-55`, `:88-90`). Any change to either file's length must edit its row, and exact rows make every pair of PRs that change one file's length conflict on that row (`docs/design-decisions/code-file-line-limit.md:47-50`, `:69-71`). Neither `test_lib_config_gates.py`, at about 650 lines, nor `test_restore_authorization_boundary_on_compact.py` has a row. [verified: Grep, reads]
17. PR 1b (#1673) has merged, so no match still waits on it. [verified: `git log` as the round-1 staff-sdet review ran it, 62298a1e for #1673; that SHA is in this checkout's `main` reflog]
18. About 45 tracked non-Markdown files outside `.claude/plans/` and `docs/` name one of the 15 legacy filenames, `.gitignore` and `config-keys.psv` among them. The count is ripgrep's, which skips ignored files where `git grep` skips untracked ones, so the doc's own count may differ. [verified: Grep]
19. `.claude/plans/hook-tests-use-config-rows.md:565-568`, the PR 3 prerequisite bullet, names `test_lib_config_gates.py:601`, `:614`, `:637` and `:543` as the plants to re-plant as rows. It asks for a lib-level relative-dir test per key that asserts `_config_enabled` does not return 1 (`:567`). The same plan's row 26 (`:218`) lists `test_lib_config_gates.py` among files that "stay for PR 3", a row it tags unverified. [verified: reads]
20. Text that says a legacy file still works: `_lib.sh:3330`'s `_LIB_WORKTREE_REQUIRED_UNION_EXPLANATION`, which hooks show at runtime, and the comments at `advance-past-commit-stall.sh:27` and `nudge-memory-store-audit.sh:25`. [verified: Grep]
21. `worktree_required`'s lib tests: `test_lib_config_gates.py:194` and `:213` (degraded schema) plant nothing. `:127` (union) and `:144` (probe) touch `worktree-required` at `$HOME/.claude` and assert enforcement is active, an outcome only that file produces there. [verified: read]
22. `test_config_lib.py:299-303` runs `round_consult_gate` under a relative config dir with nothing planted. Each of the file's other matches for the four keys' legacy filenames that I read (`:495`, `:510`, `:573`, `:624`, `:629`, `:1113`, `:1136`, `:1214-1216`) asserts the legacy file is honored, or pairs with a positive-control test that does (`:501`, `:1126`). I did not read `:1888` or `:2111`. [verified: reads, Grep]
23. The Step 3 survey reports `.pr-cost-enabled` in five files and 17 lines under `claude/.claude/scripts/tests/`, not the nine files and 65 lines that `.claude/plans/hook-tests-use-config-rows.md:268` (its row 57) recorded. The doc records the current state, and this plan does not reconcile the two. [unverified]
24. The goal on the `Ask:` line, which covers both the row-planted tests and the recorded `git grep` doc, stays this plan's scope. anchors: root [engineer-verified: "Ask line is right"]
25. The doc's table lists production files as well as test files. [engineer-verified: "Test and production files (Recommended)"]
26. For a `config-dir-or-home` key, `_config_resolve` ORs the literal `true` across the relocated dir and `$HOME/.claude` (`_config.sh:945-949`). A presence-disables key defaults to `true`, so a `false` switch at `$HOME/.claude` with none in the relocated dir resolves `true` under a union, as under a swap. For such a key, only a switch in the relocated dir with none at `$HOME/.claude` tells the two apart. For `permission_prompt_tracking`, which defaults to `false`, the `$HOME/.claude` direction does. [verified: read]
27. `hook_beside_degraded_schema` creates a fixed `degraded-schema-hooks` dir with a bare `mkdir()`, so a second call needs its own parent directory (`helpers.py:2704-2705`). Its docstring names removing a key the hook never reads as the positive control for the same directory shape (`:2703`). Under `claude/.claude/hooks/`, only `config-keys.psv`, `tests/test_config_lib.py` and `tests/config-schema-audit.md` name `test_selection_tracking`. [verified: read, Grep]
28. At lib level, a directory where `_lib.sh` fails to source reads as the fail-closed outcome. Both test helpers fold any nonzero status into "inactive" or "not disabled" (`test_lib_config_gates.py:499-507`, `:569-577`), an undefined function's 127 included. `_lib_round_consult_gate_disabled` returns 1 for every `_config_enabled` status but 1 (`_lib.sh:5578-5581`). The compact hook instead exits 0 with no output when `_lib.sh` fails to source (`restore-authorization-boundary-on-compact.sh:39-41`). [verified: reads]
29. `test_kill_switch_under_config_dir_produces_no_output` (`test_restore_authorization_boundary_on_compact.py:159`) and `test_config_dir_kill_switch_disables` (`test_advance_past_commit_stall.py:481`) each plant a `false` row only in the relocated dir and assert the hook goes silent. `test_lib_config_gates.py` has no such test for `round_consult_gate`. [verified: reads]
30. The option description behind row 25, which the dispatching session wrote: the production-file rows are marked `mention` or `other file`, so PR 3 sees every non-prose reference in one place. [unverified]
31. Asked how the doc should handle the 14 tests Dispatch 2's M10 check found that plant a legacy file only to show a key ignores it, the engineer answered that the gaps are fixed in this PR, and asked what the architect thinks. anchors: root [engineer-verified: "I’d say fix the gaps in this PR. What does the architect think?"]
32. Asked whether to fix only the 2 real gaps in `test_config_py.py` and narrow the doc, fix all 14, or narrow the doc only, the engineer chose the first: this PR fixes those 2 gaps and narrows the doc's invariant. `claude/.claude/scripts/tests/test_config_py.py` joins this plan's Critical files. anchors: root [engineer-verified: "Fix the 2 real gaps, narrow the doc (Recommended)"]
33. The option description behind row 32, which the dispatching session wrote: revise the plan to add `test_config_py.py` (about 30 lines, no ceiling row), narrow the doc's invariant, and re-run /plan-review before implementing. [unverified]
34. `config_value` picks its location from the key's `resolution` and the override alone. It reads the override dir, else the resolved config dir. It adds `$HOME/.claude` only for a `config-dir-or-home` key with no override when that dir differs, and then returns `true` when either location reads the literal `true`, else the primary dir's value (`_config.py:395-416`). `_config_resolve` picks a location the same way and never from the key's type (`_config.sh:892-917`, `:945-966`). `pr_cost_disclosure` resolves `config-dir`, and `worktree_required`'s row is the only `config-dir-or-home` one (`config-keys.psv:91`, `:86`). [verified: reads, Grep]
35. In `test_config_py.py`, `test_config_dir_override_skips_the_config_dir_or_home_union` (`:184`) touches only `worktree-required` at `$HOME/.claude` and asserts `"false"` under a `config_dir_override`. `test_home_only_legacy_file_does_not_activate_a_diverged_config_dir` (`:252`) writes only `pr-cost-disclosure` there and asserts `"false"` under an absolute `CLAUDE_CONFIG_DIR`. Neither runs a control, and each asserts its key's default, so with the tier removed each passes whatever the code does. No test in `test_config_py.py` or `test_config_parser_parity.py` writes a row at `$HOME/.claude` under an absolute `CLAUDE_CONFIG_DIR` and asserts it ignored. [verified: reads, Grep]
36. The one statement of PR 3's scope this revision found says "PR 3 removes the legacy read tier" (`.claude/plans/hook-tests-use-config-rows.md:561`). Neither that plan nor `docs/design-decisions/sentinel-config-consolidation.md` says PR 3 removes the `config-dir-or-home` union. No other source of PR 3's scope was searched. [verified: read, Grep]
37. `test_config_py.py` is 568 lines and has no row in `code-file-size-exceptions.toml`. The limit is 1000 lines: `test_code_file_size.py:367` expects a 1001-line file with no row to fail. [verified: Grep]
38. `append_config_rows` (`claude/.claude/tests/config_rows.py:19`) is already imported under `claude/.claude/scripts/tests/`, by `conftest.py:36` and three other modules. `_config.py` caches no resolved value, so one test can run a control and then its "ignored" case in one process. [verified: Grep]
39. Both dispatches' first runs are in the working tree: M1's marks, M3-M5's tests, `_same_shape_control_lib_sh` and M6's class in `test_lib_config_gates.py`, M7's planted rows in `test_restore_authorization_boundary_on_compact.py`, and a 153-line `legacy-filename-references.md`. That doc states M10's first invariant and marks both M11 tests `pin`. [verified: Grep, Glob]
40. This plan goes ahead at its `Projected diff:` without a split. anchors: root [engineer-verified: "Proceed anyway"]
41. `test_config_parser_parity.py` (`:311`) and `test_record_session_config_keys.py` (`:694-695`, `:769`, `:790`) write legacy files by the name `config-keys.psv`'s `legacy-filename` column gives. Neither file names any of the 15 legacy filenames literally, so the doc's command finds no match in either. `test_migrate_legacy_config.py` also reaches legacy files through that column (`:139`, `:834`), beside the literal matches the doc lists. [verified: Grep, read]

## Critical files

Two `code-writer` dispatches, in order. The second waits for the first, because the doc's marks for the test files describe the first dispatch's tests. Each has run once, and its output is in the working tree (row 39), uncommitted as the dispatching session reports. Row 32 then added `test_config_py.py`, so each runs again.

Dispatch 1 edits three files and runs Verification steps 1-3. Its first run edited the first two. Its second run edits only `test_config_py.py`, then runs steps 1-3 over all three:
- `claude/.claude/hooks/tests/test_lib_config_gates.py` (M1-M6). It reuses `append_config_rows` (`claude/.claude/tests/config_rows.py`), `hook_beside_degraded_schema` (`claude/.claude/tests/helpers.py`), `_run_lib_call` (`claude/.claude/hooks/tests/_lib_sh_helpers.py`), and the file's own `_round_consult_gate_disabled` and `_permission_prompt_tracking_active`.
- `claude/.claude/hooks/tests/test_restore_authorization_boundary_on_compact.py` (M2, M7). It reuses `append_config_rows`, already imported, and `_run_hook`.
- `claude/.claude/scripts/tests/test_config_py.py` (M2, M11). It reuses `append_config_rows` and the file's own `_make_home`.

Dispatch 2 creates one file and runs Verification step 4. Its first run created it. Its second run revises it to M8's, M9's and M10's revised text, marks M11's two tests `row-planted`, and reruns step 4:
- `claude/.claude/hooks/tests/legacy-filename-references.md` (M8-M10).

The session runs Verification step 5 after both. `test_advance_past_commit_stall.py`, `test_config_lib.py` and `code-file-size-exceptions.toml` stay unchanged (row 16).

Line numbers below are the base's. In `test_lib_config_gates.py`:
- The module docstring's list of covered functions gains `_config_enabled` for `commit_stall_block` and `authorization_boundary_restore`, whose hooks call it with no `_lib.sh` gate between.
- Imports gain `import pytest`, `from config_rows import append_config_rows`, `hook_beside_degraded_schema` in the `helpers` block and `_run_lib_call` beside `_LIB_SH`, placed where ruff's import sorting puts them.
- `_same_shape_control_lib_sh`, below, sits after `_lib_sh_with_missing_config_sh`.
- `_permission_prompt_tracking_active` and `_round_consult_gate_disabled` each become `(env: dict, lib_sh: Path = _LIB_SH) -> bool` and source `f'. "{lib_sh}"; <the _lib.sh gate they call>'`.
- `test_not_disabled_when_config_dir_unresolvable` (`:592`, touch at `:601`) takes `_round_consult_gate_switches` and its parameter, replaces the touch with `disable_round_consult_gate(home / ".claude")`, and gains `assert _round_consult_gate_disabled({"HOME": str(home), "PATH": os.environ["PATH"]})` before its failure-shape run. In its docstring, "with a disable sentinel sitting right at $HOME/.claude" becomes "with a disabling switch at $HOME/.claude".
- `test_not_disabled_when_config_keys_psv_unreadable` (`:606`) and `test_not_disabled_when_config_keys_psv_readable_but_missing_round_consult_gate_row` (`:625`) keep their docstrings and failure messages, and their bodies take the shape below. The second passes `schema_without_key="round_consult_gate"` to `hook_beside_degraded_schema`.
- `test_sentinel_at_home_claude_ignored_when_config_dir_points_elsewhere` (`:534`, touch at `:543`) takes `_permission_prompt_tracking_switches` and its parameter, replaces the touch with `enable_permission_prompt_tracking(home / ".claude")`, and gains `assert _permission_prompt_tracking_active({"HOME": str(home), "PATH": os.environ["PATH"]})` before `config_dir = ...`. In its docstring, "a sentinel sitting at $HOME/.claude" becomes "a switch at $HOME/.claude", and "with no sentinel of its own" becomes "with none of its own".

The control helper:

```python
def _same_shape_control_lib_sh(tmp_path: Path) -> Path:
    """`_lib.sh` in `hook_beside_degraded_schema`'s directory shape, its schema missing only a key no gate here reads."""
    control_root = tmp_path / "same-shape-control"
    control_root.mkdir()
    return hook_beside_degraded_schema(control_root, _LIB_SH, schema_without_key="test_selection_tracking")
```

The two marks sit above the classes they serve:

```python
_permission_prompt_tracking_switches = pytest.mark.parametrize(
    "enable_permission_prompt_tracking",
    [
        lambda claude_dir: append_config_rows(claude_dir, "permission_prompt_tracking = true\n"),
        lambda claude_dir: (claude_dir / "track-permission-prompts").touch(),
    ],
    ids=["config_row", "legacy_file"],
)

_round_consult_gate_switches = pytest.mark.parametrize(
    "disable_round_consult_gate",
    [
        lambda claude_dir: append_config_rows(claude_dir, "round_consult_gate = false\n"),
        lambda claude_dir: (claude_dir / ".round-consult-gate-disabled").touch(),
    ],
    ids=["config_row", "legacy_file"],
)
```

New tests in `TestPermissionPromptTrackingActive`:

```python
    @_permission_prompt_tracking_switches
    def test_home_switch_ignored_when_config_dir_unresolvable(
        self, tmp_path: Path, enable_permission_prompt_tracking
    ) -> None:
        """A relative CLAUDE_CONFIG_DIR resolves no location, so a switch at $HOME/.claude leaves tracking off."""
        home = tmp_path / "home"
        (home / ".claude").mkdir(parents=True)
        enable_permission_prompt_tracking(home / ".claude")
        assert _permission_prompt_tracking_active({"HOME": str(home), "PATH": os.environ["PATH"]})
        assert not _permission_prompt_tracking_active(
            {"HOME": str(home), "CLAUDE_CONFIG_DIR": "relative/path", "PATH": os.environ["PATH"]}
        )

    @_permission_prompt_tracking_switches
    @pytest.mark.parametrize(
        "schema_without_key", [None, "permission_prompt_tracking"], ids=["schema-absent", "row-missing"]
    )
    def test_switch_ignored_when_schema_degraded(
        self, tmp_path: Path, enable_permission_prompt_tracking, schema_without_key
    ) -> None:
        """A missing config-keys.psv, or one without this key's row, leaves tracking off whatever the switch says."""
        home = tmp_path / "home"
        (home / ".claude").mkdir(parents=True)
        enable_permission_prompt_tracking(home / ".claude")
        env = {"HOME": str(home), "PATH": os.environ["PATH"]}
        assert _permission_prompt_tracking_active(env, lib_sh=_same_shape_control_lib_sh(tmp_path))
        degraded_lib_sh = hook_beside_degraded_schema(tmp_path, _LIB_SH, schema_without_key=schema_without_key)
        assert not _permission_prompt_tracking_active(env, lib_sh=degraded_lib_sh)
```

In `TestRoundConsultGateDisabled`, the body shape of the two schema tests, shown for the first:

```python
    @_round_consult_gate_switches
    def test_not_disabled_when_config_keys_psv_unreadable(self, tmp_path: Path, disable_round_consult_gate) -> None:
        """<docstring unchanged>"""
        home = tmp_path / "home"
        (home / ".claude").mkdir(parents=True)
        disable_round_consult_gate(home / ".claude")
        env = {"HOME": str(home), "PATH": os.environ["PATH"]}
        assert _round_consult_gate_disabled(env, lib_sh=_same_shape_control_lib_sh(tmp_path))
        degraded_lib_sh = hook_beside_degraded_schema(tmp_path, _LIB_SH)
        assert not _round_consult_gate_disabled(env, lib_sh=degraded_lib_sh), (
            "the gate must stay armed (not disabled) when the schema is unreadable"
        )
```

New test in `TestRoundConsultGateDisabled`:

```python
    @_round_consult_gate_switches
    def test_switch_disables_only_from_resolved_config_dir(self, tmp_path: Path, disable_round_consult_gate) -> None:
        """Config-dir resolution is a swap, not a union, so only the resolved dir's switch disables the gate."""
        home = tmp_path / "home"
        (home / ".claude").mkdir(parents=True)
        home_env = {"HOME": str(home), "PATH": os.environ["PATH"]}
        switched_config_dir = tmp_path / "switched-profile"
        switched_config_dir.mkdir()
        disable_round_consult_gate(switched_config_dir)
        assert _round_consult_gate_disabled({**home_env, "CLAUDE_CONFIG_DIR": str(switched_config_dir)}), (
            "a union with $HOME/.claude's default, or a switch nothing reads, would leave the gate armed"
        )
        disable_round_consult_gate(home / ".claude")
        assert _round_consult_gate_disabled(home_env)
        empty_config_dir = tmp_path / "empty-profile"
        empty_config_dir.mkdir()
        assert not _round_consult_gate_disabled({**home_env, "CLAUDE_CONFIG_DIR": str(empty_config_dir)})
```

New class at the end of the file:

```python
class TestOnlyResolvedConfigDirRowCounts:
    """`_config_enabled` for the keys whose hooks call it with no `_lib.sh` gate.

    `test_config_lib.py`'s `TestExitCodeContract` is the main home of `_config_enabled`'s exit-code tests.
    """

    @pytest.mark.parametrize("key", ["commit_stall_block", "authorization_boundary_restore"])
    def test_home_row_ignored_when_config_dir_unresolvable(self, tmp_path: Path, key: str) -> None:
        """Neither hook's output shows whether this row was read, so the exit code is pinned here."""
        home = tmp_path / "home"
        append_config_rows(home / ".claude", f"{key} = false\n")
        home_env = {"HOME": str(home), "PATH": os.environ["PATH"]}
        assert _run_lib_call(f"_config_enabled {key}", home_env).returncode == 1
        relative_env = {**home_env, "CLAUDE_CONFIG_DIR": "relative/path"}
        assert _run_lib_call(f"_config_enabled {key}", relative_env).returncode == 2

    def test_commit_stall_block_row_read_only_from_resolved_config_dir(self, tmp_path: Path) -> None:
        """Config-dir resolution is a swap, not a union, so only the resolved dir's row counts."""
        home = tmp_path / "home"
        (home / ".claude").mkdir(parents=True)
        home_env = {"HOME": str(home), "PATH": os.environ["PATH"]}
        switched_config_dir = tmp_path / "switched-profile"
        append_config_rows(switched_config_dir, "commit_stall_block = false\n")
        switched_env = {**home_env, "CLAUDE_CONFIG_DIR": str(switched_config_dir)}
        assert _run_lib_call("_config_enabled commit_stall_block", switched_env).returncode == 1, (
            "a union with $HOME/.claude's default would read true"
        )
        append_config_rows(home / ".claude", "commit_stall_block = false\n")
        assert _run_lib_call("_config_enabled commit_stall_block", home_env).returncode == 1
        empty_config_dir = tmp_path / "empty-profile"
        empty_config_dir.mkdir()
        relocated_env = {**home_env, "CLAUDE_CONFIG_DIR": str(empty_config_dir)}
        assert _run_lib_call("_config_enabled commit_stall_block", relocated_env).returncode == 0
```

In `test_restore_authorization_boundary_on_compact.py`:
- `test_emits_output_when_config_keys_psv_unreadable` (`:69`) and `test_emits_output_when_config_keys_psv_readable_but_missing_row` (`:84`) each gain the two lines below before `isolated_hook = ...`, and one docstring sentence: "A `false` row is planted, and the intact-schema run shows it silences the text."
- `test_legacy_home_kill_switch_ignored_when_config_dir_set` (`:170`) gains two docstring sentences: "A union with this key's default `true` would also emit here. `test_kill_switch_under_config_dir_produces_no_output` is the case that tells a swap from a union."

```python
        append_config_rows(isolated_home / ".claude", "authorization_boundary_restore = false\n")
        assert _run_hook({"source": "compact"}, isolated_home).stdout == b""
```

In `test_config_py.py`:
- Imports gain `from config_rows import append_config_rows`, placed where ruff's import sorting puts it.
- `TestConfigValue.test_config_dir_override_skips_the_config_dir_or_home_union` (`:184`, touch at `:190`) and `TestConfigValue.test_home_only_legacy_file_does_not_activate_a_diverged_config_dir` (`:252`, write at `:258`) take the shapes below, each where it sits now.

```python
    @pytest.mark.parametrize(
        "enable_worktree_enforcement",
        [
            lambda claude_dir: append_config_rows(claude_dir, "worktree_required = true\n"),
            lambda claude_dir: (claude_dir / "worktree-required").touch(),
        ],
        ids=["config_row", "legacy_file"],
    )
    def test_config_dir_override_skips_the_config_dir_or_home_union(
        self, tmp_path, monkeypatch, enable_worktree_enforcement
    ):
        """An override caller (e.g. transcript-analysis.py's --all-accounts
        loop) has already opted out of the config-dir-or-home union -- a
        switch at $HOME/.claude must not leak into an overridden
        account's own resolution."""
        home = _make_home(tmp_path, monkeypatch)
        enable_worktree_enforcement(home / ".claude")
        account_dir = tmp_path / "account-2"
        account_dir.mkdir()
        monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(account_dir))
        assert config_value("worktree_required") == "true", "a switch nothing reads, or no union to skip, would read false"
        assert config_value("worktree_required", config_dir_override=account_dir) == "false"
```

```python
    @pytest.mark.parametrize(
        "enable_dollars_disclosure",
        [
            lambda claude_dir: append_config_rows(claude_dir, 'pr_cost_disclosure = "dollars"\n'),
            lambda claude_dir: (claude_dir / "pr-cost-disclosure").write_text("dollars\n"),
        ],
        ids=["config_row", "legacy_file"],
    )
    def test_home_only_legacy_file_does_not_activate_a_diverged_config_dir(
        self, tmp_path, monkeypatch, enable_dollars_disclosure
    ):
        """pr_cost_disclosure's `resolution` column is `config-dir`, not
        `config-dir-or-home` -- unlike worktree_required, a switch
        present only at $HOME/.claude must never activate it once
        CLAUDE_CONFIG_DIR diverges from $HOME/.claude."""
        home = _make_home(tmp_path, monkeypatch)
        enable_dollars_disclosure(home / ".claude")
        assert config_value("pr_cost_disclosure") == "dollars", "a switch nothing reads would read false"
        config_dir = tmp_path / "altconfig"
        config_dir.mkdir()
        monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(config_dir))
        assert config_value("pr_cost_disclosure") == "false"
```

Projected diff: about 410 lines. Roughly 200 are in `test_lib_config_gates.py` and 12 in `test_restore_authorization_boundary_on_compact.py`, the first estimates, which this revision did not re-measure. About 35 are in `test_config_py.py`. About 160 are in the new doc, which holds 153 lines in the working tree before its revision.

## Verification

1. `scripts/venv-run.sh pytest claude/.claude/hooks/tests/test_lib_config_gates.py claude/.claude/hooks/tests/test_restore_authorization_boundary_on_compact.py claude/.claude/scripts/tests/test_config_py.py claude/.claude/tests/test_code_file_size.py` passes. The last file confirms the three test files stay under the size limit with no row.
2. Tier-removal and union checks, as two scratch edits of `claude/.claude/hooks/config-keys.psv` that never stay in the tree. In order:
   1. The rerun set is these tests, run by node id with `scripts/venv-run.sh pytest`, 26 instances in all:
      - `claude/.claude/hooks/tests/test_lib_config_gates.py::TestRoundConsultGateDisabled`: the three M3 tests and `test_switch_disables_only_from_resolved_config_dir`.
      - `test_lib_config_gates.py::TestPermissionPromptTrackingActive`: `test_sentinel_at_home_claude_ignored_when_config_dir_points_elsewhere`, `test_home_switch_ignored_when_config_dir_unresolvable` and `test_switch_ignored_when_schema_degraded`.
      - `test_lib_config_gates.py::TestOnlyResolvedConfigDirRowCounts`.
      - `claude/.claude/hooks/tests/test_restore_authorization_boundary_on_compact.py::TestRestoreAuthorizationBoundaryOnCompact`: `test_emits_output_when_config_keys_psv_unreadable`, `test_emits_output_when_config_keys_psv_readable_but_missing_row` and `test_kill_switch_under_config_dir_produces_no_output`.
      - `claude/.claude/scripts/tests/test_config_py.py::TestConfigValue`: `test_home_only_legacy_file_does_not_activate_a_diverged_config_dir` and `test_config_dir_override_skips_the_config_dir_or_home_union`.
   2. Edit A, the tier's removal: clear the `legacy-filename` and `legacy-polarity` fields (the 7th and 8th `|`-separated fields) of six rows: the four keys', `pr_cost_disclosure`'s (`config-keys.psv:91`) and `worktree_required`'s (`:86`). That is the state `config-keys.psv:101-106` already holds for keys with no legacy file (row 14). Run the rerun set. Expect the 10 instances whose id contains `legacy_file` to fail, each on its M2 control, and the other 16 to pass.
   3. Run `git restore claude/.claude/hooks/config-keys.psv`.
   4. Edit B, a union with a home probe: set the four keys' rows' 4th field (`resolution`) to `config-dir-or-home` and 5th field (`legacy-probe-on-resolution-failure`) to `true`, the values `worktree_required`'s row carries (`config-keys.psv:86`). Run the rerun set. Expect 12 instances to fail, both arms included:
      - The (a) tests: `test_not_disabled_when_config_dir_unresolvable`, `test_home_switch_ignored_when_config_dir_unresolvable` and `test_home_row_ignored_when_config_dir_unresolvable`.
      - The (d) tests: `test_switch_disables_only_from_resolved_config_dir`, `test_sentinel_at_home_claude_ignored_when_config_dir_points_elsewhere`, `test_commit_stall_block_row_read_only_from_resolved_config_dir` and `test_kill_switch_under_config_dir_produces_no_output`.

      The other 14 pass. The 10 (b) and (c) instances pass because edit B leaves a degraded schema unread, and M2's same-shape control is what guards them. The 4 `test_config_py.py` instances pass because edit B leaves their keys' rows unchanged (M11).
   5. Run `git restore claude/.claude/hooks/config-keys.psv`, then confirm `git diff --exit-code -- claude/.claude/hooks/config-keys.psv` exits 0.

   On any outcome other than the expected one, run sub-step 5 first, then stop and report the outcome.
3. `scripts/venv-run.sh ruff check claude/.claude/hooks/tests/test_lib_config_gates.py claude/.claude/hooks/tests/test_restore_authorization_boundary_on_compact.py claude/.claude/scripts/tests/test_config_py.py` passes.
4. Doc check:
   - Run the doc's command, list the matching files with `git grep -l` and the same patterns, and drop the paths the doc excludes.
   - That set equals the set of paths in the table's File column.
   - The two M1 marks and M11's two tests each appear in a `row-planted` row.
   - Report any match that breaks M10's invariant to the engineer before anything is committed.
5. `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py` passes. If it selects the full suite on its own, let it; do not widen it by hand.

## Out of scope

- PR 2, PR 4, PR 3 itself and every production-code change, as the Context sets. That includes the text that says a legacy file still works (row 20). The doc lists each such site as a `mention`, and rewriting it belongs with the tier's removal.
- `worktree_required`'s lib tests (row 21). Its degraded-schema tests plant nothing, so removing the tier does not weaken them. Its union and probe tests assert an outcome only the legacy file gives, so they fail once the tier goes instead of passing. The engineer's answer names four other keys (rows 1, 2), and row 32 adds only its `_config.py` override test (M11).
- Cells that already plant a row: `commit_stall_block`'s schema shapes (`test_advance_past_commit_stall.py:495`, `:531`) and `authorization_boundary_restore`'s swap (`test_restore_authorization_boundary_on_compact.py:159`, `:170`). The first two run no inline control, but `test_config_row_false_disables_when_no_legacy_file_exists` (`:805`) writes the same row and asserts it disables. The swap's tests change only in `:170`'s docstring (M7). These cells are not missing (row 1).
- `test_restore_authorization_boundary_on_compact.py:211`, `:379` and `:394` stay unplanted. M6 covers the (a) cell of `:211` and `:379`, where a row planted at the hook level would show nothing (row 8). M7 covers the (b) and (c) cells of `:394`.
- `test_config_lib.py:299` stays unplanted. M3 covers its cell, `round_consult_gate` (a), with a row-planted test. Planting a row there would change the file's length, which its exact ceiling ties to an edit of `code-file-size-exceptions.toml` (row 16).
- Folding the worktree tests' `_lib_sh_with_unreadable_schema` call (`:203`) and inline schema-pruning copy (`:227-233`) onto `hook_beside_degraded_schema`. Their assertions are positive (`:211`, `:247`), so a directory that fails to source `_lib.sh` already fails them. M3 moves only `round_consult_gate`'s two schema tests, whose same-shape control needs the helper.
- Any M10 gap the doc phase finds beyond M11's two tests. It is reported to the engineer, not fixed here (row 32).
- `test_config_lib.py`'s `TestPrCostDisclosureDoesNotUnion` (`:761`) stays legacy-only. The row-planted swap tests cover the read it shows (row 34), and M10's exception sentence records that. Planting a row there would change the file's length, which its exact ceiling ties to an edit of `code-file-size-exceptions.toml` (row 16).
- A test that enforces the inventory (Approach alternatives).
- Editing `.claude/plans/hook-tests-use-config-rows.md` to point at the new doc. That file records a merged PR's plan.
- Python-side tests other than M11's two. `test_config_parser_parity.py` and the rest of `test_config_py.py` exercise `_config.py`'s legacy tier. The doc gives `test_config_py.py`'s other matches rows, and names the parity file as outside its table (M8, row 41). No production Python reads the four keys (row 15), and row 32 names only M11's two tests.
