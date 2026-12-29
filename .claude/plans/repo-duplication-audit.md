# Repo duplication audit: fix series

## Context

Goal: land, as a series of small PRs with one fix theme each, the confirmed duplicated code and guidance violations found by a read-only scan of this repository.

Ask: "scan this repo for duplicated code and other violations of best practices as defined in this repo's guidance" and "Just add this to the PR series please".

Series: this plan covers eighteen PRs, merged one at a time in the order below. The engineer approved this order and split by selecting "Approve as written (Recommended)". PR 1 is this branch: it already holds commit `ca5c2e1c2` (the four-name code-write tool set defined once as `corpus.CODE_WRITE_TOOLS`), adds a second commit folding the copy in `evals/replay_bench/`, and carries this plan. Still to merge:
- PR 2: the repeated git environment-variable scrub lists.
- PR 3: the `compact_boundary` record test spelled at six production sites, and the inline test records.
- PR 4: the merge fixtures repeated in four hooks test files.
- PR 5: the identical one-worktree `fake_run` stub.
- PR 6: the identical transcript-test argument builders.
- PR 7: the helpers the preflight scripts repeat.
- PR 8: lint suppressions that state no reason.
- PR 9: the worktree-listing failure check, `die`, and the audit-field sanitizer.
- PR 10: the tests that slice function text out of shell, and the `declare -f` harness.
- PR 11: the `set` flags and single-value `read` calls.
- PRs 12 and 13: embedded Python programs moved into Python files.
- PR 14: the prose restatements.
- PRs 15 to 18: the `[[ ... ]]` conversion by file family, the last turning on shellcheck's check for it.

Why now: the scan is complete and the first fix is committed. The engineer asked that the remaining themes be planned as one series instead of fixed ad hoc.

Where the scan's claims were re-checked against the code this session, several changed. The plan builds on the corrected facts below, not the scan's original numbers.
- The `evals/replay_bench/checks.py` copy is also read by `evals/replay_bench/smoke.py:31`, and `evals/test_replay_bench_smoke.py:357-358` hardcodes the hint text without naming the constant. `checks.py` already reaches `transcript_analysis` on `sys.path` through `review_bench.runner`.
- The git env lists are two real variants: a 12-name set in `redaction.py` and a 15-name set in `gh_cli.py` and `evals/measure_subagent_model_resolution.py`. `redaction.py:255-257` documents the 3-name difference (`GIT_CONFIG*`). `gh_cli.py` already imports `redaction`.
- `compact_boundary`: the two same-named `test_compact_boundary_resets_the_chain` tests cover different modules and are not duplicates. The real duplication is the record test spelled at six production sites, plus inline record literals in tests that should use the existing conftest helper.
- `fake_run` has about 148 definitions in three test trees, with differing signatures and behavior, so they are not one fact. The merge helpers are in four hooks test files, not byte-identical. `_dead_pid` in two conftests is a documented deliberate copy.
- Shell `[ ]` tests: about 2,485 sites in 107 of 154 files by a regex count with 0 false positives in a 40-site sample. About 2,311 are plain. Hooks hold about 1,230, scripts about 967, plugins and top-level scripts the rest.
- Not findings: the library-function EXIT traps are a documented single-owner convention, and the eight byte-identical `## Scratch execution` sections are enforced equal by `test_agent_roster.py`.

Engineer selections this session (the labels are theirs, the descriptions came from this session's proposal):
- Theme 6 scope: "All four (Recommended)" meaning the shared `die` and `collect_or_die`, the `set -euo pipefail` deviations, the function-slicing tests, and the prose pairs.
- Eval `EDIT_TOOLS` omitting `NotebookEdit`: "Leave out, record as open (Recommended)".
- Test-helper breadth: "Real duplicates only (Recommended)".

## Approach

Land the confirmed findings as eighteen PRs, merged one at a time in the `Series:` line's order, which the engineer approved (row 60). Eight Python PRs define a duplicated fact or helper once, or give a lint suppression its reason. Five PRs fix shell structure: the worktree-listing check with the audit-field sanitizer, the function-slicing tests, the `set` flags with single-value reads, and two that move embedded Python programs into Python files. One PR fixes prose. Four PRs convert `[ ... ]` tests to `[[ ... ]]` by file family without changing any decision a test makes, apart from two statusline inputs: an invalid width (row 68) and a percentage of 19 digits (**S1 to S4.**). The last of them turns on shellcheck's `require-double-brackets` check so the rule stays enforced.

Everything here except the `evals/` changes ships to every stow consumer: the hooks, scripts, statusline and `install.sh` run on every contributor's machine.

**Order.** The `Series:` line gives the order, and this section names PRs 15 to 18 S1 to S4. The mechanisms by PR: PR 1 M1, PR 2 M2, PR 3 M3, PR 4 M4, PR 5 M5, PR 6 M14, PR 7 M15, PR 8 M16, PR 9 M6 and M17, PR 10 M7, PR 11 M8, PRs 12 and 13 M18, PR 14 M9, and S1 to S4 M10 to M12.

Why this order:
- Each PR merges only after the one before it, rebased onto the default branch first, and settles `code-file-size-exceptions.toml` by its header's conflict rule (rows 59 and 60). Most PRs change a row of that table, whose ceilings must equal the merged files' exact lengths (row 33). Many PRs also share a file with another, such as `conftest.py` in PRs 5 and 6, `test_migrate_legacy_config.py` in PRs 8 and 10, and `_lib.sh` in PR 9 and S1. At most four PRs add a changelog entry, so its shared hunk is not the reason.
- PR 3 edits `corpus.py` after PR 1 does. S1's parity test reuses the `declare -f` helper PR 10 shares.
- PRs 9 to 13 change shell files that S1 to S4 then convert. A scripted conversion is cheaper to regenerate on a rebase than a hand edit.
- The enforcement goes last, because it fails the shell lint until every file is converted.
- PRs 1 to 14 need nothing from S1 to S4, so the series can stop after PR 14.
- The S PRs revert newest first: S4, then S3, S2 and S1. PR 10 stays while S1 does. S2 to S4 call the helper S1 adds. S4's `.shellcheckrc` line also fails the lint once any of S1 to S3 is gone. A plugin returns to earlier code only through a further patch bump, because its gate requires a strictly raised version (row 30).

**Changelog entries.** A PR adds an entry under `CHANGELOG.md`'s `## [Unreleased]` only when it changes what a stow consumer or plugin user gets (row 61, M19). The entry goes in the Keep a Changelog section that fits and states what changed, who sees a difference and when it is live. A plugin bump gets a line in row 40's shape, which says so when the bump changes no behavior.
- PR 11: each script whose `set` flags change, named from the merged diff with the flags it gained, and the reads that now keep a value's leading and trailing whitespace.
- S1: one line naming each plugin S1 bumps with its new patch version, and saying the bumps change no behavior (row 30, row93).
- S4: the statusline now draws at 80 columns when the terminal reports no width and `COLUMNS` is not `0` or a digit string of at most 18 digits with no leading zero (row 68). That includes a `COLUMNS` of `080`, which today ends in an arithmetic error and shortens nothing. A rate-limit percentage of 19 digits within the 64-bit range now takes the color a non-integer gets, where `[` compared it. The shell conventions rule now says where an integer comparison of outside text goes. Any plugin S4 changes gets a line as S1's.
- S3 and S4: each file they newly make source `_config.sh`, which then stops below the floor (M12).

No other PR adds one:
- PRs 1 to 3, 7, 9, 10, 12 and 13 restructure shipped code and keep each output and exit status. The files they add under `claude/.claude/scripts/` are live on `git pull` (row 64). PR 1's new hint order is an eval's output, and no consumer installs `evals/`.
- PRs 4 to 6 change only tests, PR 8 tests and an eval, and PR 14 prose.
- S2, and S3 when no file newly sources `_config.sh`, change no decision a test makes (row 36) and keep each site's redirections. Bash's message for a non-integer operand then names the helper's line in `_config.sh` instead of the caller's (M11).

**PR 1, second commit.** `checks.py` gets its own guarded `sys.path` insert and imports `corpus`. `WRITE_TOOL_NAMES` and `_WRITE_TOOL_NAMES` go, and the two membership checks read `corpus.CODE_WRITE_TOOLS`. `smoke.py` names the tools in sorted order, so the hint lists Edit, MultiEdit, NotebookEdit, then Write, and the smoke test's literal changes to match. `measure_plan_architect_cells.py`, the one other reader of `WRITE_TOOL_NAMES` (row108), gets its own guarded insert too, imports `corpus`, and its `writes_outside` filter reads `corpus.CODE_WRITE_TOOLS`. The set holds the tuple's four names, so what the eval counts does not change.

**PR 2.** `redaction.py` holds the 15 names `git rev-parse --local-env-vars` prints, once, as a public tuple. It derives its existing 12-name set from that tuple by leaving out the `GIT_CONFIG` names, and the set keeps its name, so its readers in `conftest.py` and `test_transcript_shared_fixtures.py` do not change.
- `gh_cli.py`, `_period_cost_helpers.py`, both evals and the eval test read the tuple.
- `measure_subagent_model_resolution.py` and `measure_main_session_rule_adherence.py` each get their own guarded `sys.path` insert to import `redaction`.
- The eval's `_GIT_LOCAL_ENV_VARS` goes, and `environment_without_git_local_vars` reads the tuple.
- `test_transcript_redaction.py`'s check against git's printed list (row 50) takes the whole list and the full tuple. It stays a subset check, with its fixture and its `GIT_DIR` guard.
- gh_cli's copy of that check goes, because the derivation implies the old check on the derived set.
- The test that no `GIT_CONFIG` name is stripped stays.
- The oracle at `test_transcript_gh_cli.py:1875-1880` stays. `evals/test_measure_subagent_model_resolution.py:580-591` tests the eval's stripping by behavior and needs no edit.

**PR 3.** `corpus.is_compact_boundary(record)` holds the two-field record test once. The five package modules and `evals/measure_skill_reinjection.py:395` call it. `test_transcript_corpus.py` tests it on records that spell both fields out. On the test side, the two inline records in `test_transcript_context_composition.py` call `_compact_boundary_rec()`, and `_compaction_context_helpers.compact_boundary` builds on it.

**PR 4.** `_lib_sh_helpers.py` holds `_build_conflicted_merge_via_origin`, `_merge_tree_base` and `_build_forged_anchor_clean_merge` once, and the four test files row 14 names import them. `_merge_tree_base` takes the `absolute_git_dir` form.
- `_merge_tree_base_for_gitdir` and `_resolve_gitdir` go from `test_require_code_review.py`, since they reduce to the shared helper and `helpers.absolute_git_dir`, which their one caller then uses (row 77).
- The comments at `test_marker_script.py:212-213` and `test_require_plan_review.py:2596-2597` name `_lib_sh_helpers.py` as the home of `_build_forged_anchor_clean_merge` (row 77).
- `test_require_plan_review.py`'s `test_status_2_deny_message_names_undetermined_base` spells out every step of `_build_conflicted_merge_via_origin`, and calls it instead (rows 111 and 112).
- `test_lib_gate_diff_base.py`'s `test_merge_trusted_via_origin_default_branch` spells out the same steps up to the failed merge, and calls `_build_conflicted_merge_via_origin` instead (row 110). The helper's extra resolve-and-stage leaves `MERGE_HEAD` in place. `_lib_gate_diff_base` reads neither the index nor the working tree, so those extra steps do not change what it prints (row 112).
- Any other inline copy of the helper's steps stays when the helper cannot build what its test needs, such as a copy after a linked-worktree or seeded-file preamble, one that cherry-picks instead of merging, or one with a `theirs` branch (row 4). The PR description names each copy left and how it differs.

**PR 5.** One helper in `scripts/tests/conftest.py` installs the stub.
- The caller passes only the worktree path, the same path the helper gives `os.getcwd`, so the two cannot drift apart. It passes no branch, because nothing under test reads the listing's branch line (row120). The two copies that listed `main` therefore list `x`.
- The helper calls `stub_git_worktree_listing` and `worktree_porcelain` as they stand, so `claude/.claude/tests/helpers.py` does not change (row119).
- The stub answers `git worktree list` with one worktree record for that path, and `git rev-parse --show-toplevel` with the path. It fails the test on any other command, as each copy's `assert cmd == ...` does.
- Each copy identical to it apart from the branch name calls it instead.
- Each copy that differs from it only in the working directory, the top-level path or the worktree list calls `stub_git_worktree_listing` (`claude/.claude/tests/helpers.py`) directly, which takes those three as its arguments. Each call passes all three exactly as the copy it replaces set them. Row 117 names the six (row 116).
- A copy that answers git differently stays, such as one that answers every command with the listing or one whose `git rev-parse` raises (row 117).
- One test in `test_transcript_shared_fixtures.py` covers the helper: both commands and `os.getcwd` answer for the path it was given, and any other command fails the test. It asserts nothing about the listing's branch line (row119, row120).
- `conftest.py`'s ceiling rises by the helper's lines.

**PR 6.** Each group of identical argument builders in rows 55 and 122 keeps one definition in `scripts/tests/conftest.py`.
- Two groups already have theirs there. For each of the other two, conftest gains one builder named for the options it fills.
- A family helper module that held a copy keeps exporting its name, bound to the shared builder and listed in its `__all__`, so the test files that import from it do not change.
- Every other file with a named copy binds that name to the shared builder with an aliased import, so its call sites do not change.
- Each of row 122's five unnamed lambdas goes, and its table entry names the shared builder directly.
- The 25 inline copies of `_branch_args()` go too: row 124's 14, which use its defaults, and row 126's 11, which change one value. A default table entry names `_branch_args`. The `fail-seq` table entry calls it in a lambda, and every other site calls it directly, each passing only the value it changes. The helper stays in `_session_signal_helpers.py`, and each file that lacks it imports it from there.
- The docstring of `_session_signal_helpers.py` stops naming the files that use it (rows 125 and 126).
- A named builder stays when its parameters or fields differ from every other's. A different order alone is not a difference.
- `test_transcript_shared_fixtures.py` tests each new builder: it fills the fields its name says.
- `conftest.py`'s ceiling rises by the two builders' lines.

**PR 7.** `claude/.claude/scripts/_preflight_common.py` holds `_emit`, `_run` and `_output_value` once.
- The three scripts import them by name, so a test that replaces `_run` on a loaded script still takes effect. Each script keeps its own `_line`.
- The tests that call `_run` and `_output_value` through `plan-push-preflight.py` move to `test__preflight_common.py`, which also tests `_emit`. The test that replaces `_run` stays.
- `_named_tests.py` maps `_preflight_common.py` to its own test file and to the three scripts' test files. Those tests load the scripts by path, which the import scan does not follow (row 72).
- The PR description says the new file leaves out the unsupported per-file link layout `docs/hooks.md:336` describes (row 64).

**PR 8.** Each suppression in row 56 goes, or gains a one-line reason naming the alternative and why it fails.
- An insert of `claude/.claude/scripts` goes with its `noqa`, and the import joins the file's import block.
- The two `claude/.claude` inserts and `evals/run_skill_evals.py`'s insert stay, and each gains the reason its siblings already state.
- `_cursor_identity_fixtures.py:240` unpacks each log line into its three fields, so its `type: ignore` goes.
- The `SC2034` lines go to PR 9, which edits their function.

**PR 9.** `collect_all_worktrees` returns non-zero when it collected no worktree, so the library holds the fact that an empty list means the listing failed.
- The six `collect_or_die` calls become `collect_all_worktrees || die <token> <message>`, with the same tokens and messages, and both `collect_or_die` definitions go.
- `worktree-removal-status.sh` tests the function's status instead of the array's length. Under its `set -e`, a bare call would otherwise exit before its message.
- The function's header comment states the new return status, and its `SC2034` lines gain the reason `_worktree-lib.sh:207-209` gives for the same case. `test_worktree_lib.py` gains a test that the function fails outside a repository. That test reads the status before its harness's `set -e` can end the run.
- `test_import_peer_worktrees.py` makes `git worktree list` fail inside a valid repository, through conftest's `_git_shim_that_fails_on_subcommand`. It asserts the `list-failed` token and the exit status at each of the script's three such sites. `test_worktree_removal_status.py` asserts the message and exit 1 the same way (row 76).
- `die` stays in both scripts. Each copy gets a one-line comment saying it is defined before the libraries because it reports a failure to source them. The engineer accepted this in place of the shared `die` the session described (row 62).
- `_audit_sanitize` moves into `_lib.sh` as `_lib_strip_control_chars`, and both callers call it. Its header keeps the precondition that the value fits `PATH_MAX`. It also states that a failing `jq` returns non-zero and prints nothing, which only one of the two comments says today.
- `test_lib_strip_control_chars.py` checks that it strips C0, DEL and C1 characters and keeps other text, multibyte characters whose UTF-8 bytes fall in 0x80 to 0x9F included. It also checks that a failing `jq` returns non-zero with no output. That case pins the contract for every `jq` failure. So no case passes a value too long for one argument, which fails only where the platform caps one argument, as Linux does and macOS does not.

**PR 10.** No test extracts a function's text with a regex or a line scan.
- `direnv_probe` moves from `ci-watch.sh` into `_direnv-lib.sh`, which `ci-watch.sh` already sources, with its header comment, and the library's list of what it provides names it. The header gains that its name argument must be a literal variable name, because `unset "$name"` and `${!name+x}` (`ci-watch.sh:113-128`) evaluate any subscript it holds. `test_ci_watch.py` sources the library, defines its `direnv_export_bash` stub after that, and calls `direnv_probe`.
- `_declared_function_body` moves from `test_lib_skill_management_plugin_lib.py:111-120` into `claude/.claude/tests/helpers.py`, because both test trees now use it. It discards what the library prints while loading, as `test_require_skill_review.py:1771` does. `test_lib.py`, `test_cursor_adapter_translate.py` and the `_migrate_process_key` tripwire in `test_migrate_legacy_config.py` read their function through it.
- `test_timeout_binary_lookup.py` imports it from `helpers.py`, and the three harness copies in `test_require_skill_review.py` call it. The other `declare -f` users stay, since each does more than print a body (row 48).
- The parse function's seven payload paths are spelled once in `helpers.py`. Both files that check them take them from there, and `test_lib.py` keeps only its mapping from path to flat key.
- The fourth source-then-`declare -f` harness, at `test_lib_skill_management_plugin_lib.py:100-110`, also calls the shared helper.
- Each scan that now reads `declare -f` output gets a control that fails when bash prints a layout the scan cannot read. The `_migrate_process_key` tripwire runs its scan over a printed body that does name `_MIGRATE_TTY` and expects it to fail. `test_cursor_adapter_translate.py` gains the non-empty check `test_lib.py` already has.

**PR 11.** Each of the seven scripts in row 22 runs under `set -euo pipefail`, except for a flag that would break something the script does by design. A flag stays off for:
- `-e`: a command outside a test whose failure the script survives by design. It reads the status as an answer, maps each status to an exit code its usage documents, treats the command as best-effort, or must always print, as `statusline-command.sh` must.
- `-u`: a name the script expands without a default and does not assign, which may be unset by design. Also an input value that reaches arithmetic in a script that must always print, since a word such as `nan` then reads as an unset name (G1, row71). The statusline's percentages reach `build_bar`'s arithmetic this way.
- `pipefail`: a pipeline whose left side fails by design and whose status the script reads. A left side that an early-exiting reader such as `grep -q` or `head` can end counts.
- any flag: a library the script sources whose file header says it is written for a caller without that flag. A function header saying no caller runs under `-e`, such as `_lib.sh:2706`, instead marks a callee whose status the script must check, which the `-e` list below traces (row98).

The edit follows these rules:
- The script omits only those flags, and a one-line comment beside its `set` line names the construct, as `diff-size-ack.sh:13` does.
- `install.sh` keeps `set -e` alone under the last case, which `_stow_migration_lib.sh:7-9` states, so its `set` line gains only the comment (row 70).
- `config-set.sh` already states why it omits `-e`, so it does not change. `config-get.sh` keeps `-e` off and gains the comment. `marker.sh` keeps `-e` off, and its `set` line gains the comment too (row 70).
- `review-ledger.sh` keeps `-e` off. Its append maps every refusal to exit 2, and its tree capture is best-effort over a function that returns 1 after a timeout (row97). Its comment that the script runs with `set -u` only changes with its flags.
- For each flag a script gains, the PR description lists every site the flag newly decides, with the decision for each. For `-u`, these are the names it expands without a default and does not assign. For `pipefail`, they are the pipelines whose status it reads.
- For `-e`, the sites are the commands outside a test whose non-zero status the script continues past today. The implementer finds them through each `$?` read, and through each bare command or assignment whose callee can return non-zero, by its header or as an answer, such as `grep` with no match.
- Each single-value read in row 51 except `install.sh:832` and `register-marketplace.sh:133` gains `IFS=`, so the value keeps leading and trailing whitespace. The PR description names, for each read, what consumes the value (row 80, row100).
- `test_require_worktree_for_git_writes.py` gains two tests whose layouts put a space at the end of a git directory's last component (row100). In the first, two repositories have git directories that differ only by that space, and a write from a session in one into the other is denied as outside this repository. In the second, a linked worktree whose git directory ends in a space holds another live session's lock, and a write there is denied. The test builds that worktree's layout by hand if `git worktree add` will not name its git directory so.
- `test_marker_script.py` gains a test that `marker.sh` decides for a repository whose git directory ends in a space as it does for one without the space.
- `announce-branch-review-history.sh` maps `review-ledger.sh show`'s stdout (row97), so V1 also names that hook's test file.

**PR 12 and PR 13.** Each embedded program in row 57 moves into a Python file beside its script, named for what it decides, with its own test file holding the input matrix. PR 12 takes the two cleanup scripts, and PR 13 takes `update-claude-config-plugins.sh`.
- The script finds the file once, before any `cd`, from its own resolved path, as `reconcile-project-plugins.sh:18-22` finds `_lib.sh`. The directory it keeps is absolute, made with `pwd -P`. That precedent falls back to the unresolved `$0` when `readlink -f` fails, and both scripts `cd` before running the program (row105). Before the first use it checks that the file is readable.
- A missing file stops the script before it removes or updates anything. The message names the file and tells the agent to ask the user to run `./install.sh`, as `review-ledger.sh:15` does (row105).
- It runs the file with `python3 -I`, as `marker.sh:367` and `:1056` run theirs, so neither the script's directory nor a `PYTHONPATH` entry is on its import path (row 74, row96). Each module therefore imports only the standard library.
- Commit 1 adds the input matrix as subprocess tests of the script and runs them green against the inline program. Commit 2 moves the program, moves the matrix into the module's direct tests, and leaves the script's tests one case per branch.
- PR 12's matrix holds a non-array body, a null `state`, a merged row with no `number` and a null `headRefName`. PR 13's holds malformed JSON, a missing field, an empty version, versions of unequal length and a prerelease version. Each case pins what the inline program does.
- Commit 2 also gives each script's tests a run with `PYTHONPATH` naming a directory that holds a module named for a standard-library module the program imports. That module records being imported, and the run asserts nothing recorded it. A control runs the moved module with plain `python3` and the same `PYTHONPATH` and asserts the plant was imported, so the run fails when `-I` is dropped (row96).
- Commit 2 adds a run with the file missing, asserting the message, its ask-the-user clause, and that nothing was removed or updated. It adds a run by a relative path from another directory with a `readlink` that fails, asserting the module is still found.
- Each moved program keeps its exit status and output, its fail-closed cases included. The comments that warn about shell expansion inside the double-quoted source go with it.
- In `update-claude-config-plugins.sh`, one module holds the five parsers, the version comparison and the `@claude-config` filter, so the count at `:229` reads the filter `:210` applies.
- `_named_tests.py` maps each new module to its own test file and to its script's test file, which runs it by path (row 72).
- Each PR description says the new file leaves out the unsupported per-file link layout `docs/hooks.md:336` describes (row 64).

**PR 14.** Each restatement becomes a pointer to the file that owns the fact.
- `README.md` drops each threshold `docs/hooks.md` or `docs/handoff-nudge.md` states: 400 lines at `:200`, 40% and 150000 at `:496`, and 150000, 40% and 470000 at `:512-513`. Each pointer lands on the passage that states the default: `docs/hooks.md`'s `require-diff-size-prompt.sh` entry, or `docs/handoff-nudge.md` § "What the hook does" (row 79).
- The hook-table cell at `:200` still names its trigger, a commit that brings the diff to the size threshold. The sentence at `:496` keeps its reason, that every turn past the cap pays to carry that prefix.
- The "Threshold reference" heading stays, because its list still covers every threshold, two of them by pointer. Its `~83.5%` and `analyze-context` bullets do not change.
- `test_doc_counts.py` drops its four README occurrences in the same commit as the text.
- `docs/transcript-analysis.md:2140` keeps that the report is not a publication instrument, and its pointers, and drops the restated reason.
- `CONTRIBUTING.md:25-27` points at the project `CLAUDE.md` § "AI agents: don't merge your own PRs" and keeps that the maintainer merges.

**S1 to S4.**
- Sites come from shellcheck's `require-double-brackets` reports. Shellcheck parses the file, so the reports skip strings, comments, heredocs and `#!/bin/sh` files.
- One conversion script, a Python file, rewrites each reported test by its operator. The S1 implementer commits it under `scripts/dev/`, S2 to S4 run it, and S4 deletes it after its own run. It prints each test it leaves, with that test's class. It may take shellcheck's `-f diff` hunks as its locator, since it classifies each hunk's test before keeping it (row 81).
  - A unary test with a quoted operand, and a comparison whose operands are quoted (`$'...'` included) or literals with no glob character, converts as it stands. A `=`, `==` or `!=` test inside a `nocasematch` stretch, defined below, is left instead.
  - An integer comparison whose operands are both proven decimal (M11) converts as it stands.
  - Every other integer comparison that sits alone in its brackets on one line becomes the `_integer_test` call M11 gives, in a file that reaches the helper.
  - It leaves every other test and any test whose words it cannot split. It also leaves a test with an operand that can expand to several words, such as `"$@"` or `"${name[@]}"`, which `[` takes as several arguments and `[[` joins.
  - In a file, or a part of one, that runs before the helper is defined, such as code above a floor check or a hook's `_lib.sh` bootstrap, it leaves each integer comparison it cannot prove. Every other test there converts by its class, since `[[` parses on bash 3.2 (row95).
- The script runs the `shellcheck` on `PATH` and prints that binary's version first, because report positions and fix hunks differ between versions. Every run outside its own tests goes through `scripts/venv-run.sh`, which puts the pinned binary first, V6 included.
- Run with a dry-run option, the script changes no file. It prints, for each S PR's family, how many tests fall in each class, the left ones included, and which files would newly source `_config.sh`. S1's PR description carries that table.
- The script's test file, named for it (row 85), runs it on fixture files with the pinned shellcheck. It resolves the binary with `_require_shellcheck`, which moves with the three functions it calls from `test_shellcheck.py` into `claude/.claude/tests/helpers.py`, so both test trees share one copy (row104). Each fixture asserts the rewritten line, or the line printed as left with its class:
  - a positive for each convert rule: each proven form, a name proven by a plain and by a `local` assignment, and each helper rewrite, which keeps every word and redirection around the test and maps an inner `!` to the complementary operator;
  - a negative for each unproven shape M11 names, and one for each leave class: a `nocasematch` stretch, code that runs before the helper is defined, `-a`, `-o` and `\( \)`, `\<` and `\>`, an unquoted glob on the right, an unquoted operand, a multi-word operand, and a test the script cannot split;
  - controls that each fixture file is in the scanned set, that a `[ ]` inside a heredoc or a string stays untouched, and that a file which cannot reach the helper keeps its unproven comparisons.
- S1's first commit adds the helper and its plugin copies with their tests, and the conversion script with its tests. In each S PR, one commit then holds the script's output and nothing else, so a reviewer can re-run the script on that commit's parent and compare. The last commit settles each test the script left, and adds the remaining tests and the prose edits.
- The implementing agent settles each left test by its class, and no site waits on a person (row 35). No site ships with a changed decision, so no PR description lists one (row 36).
  - An integer comparison: M11. One above a floor check that M11 cannot prove keeps `[` under the floor predicate's suppression.
  - A `=`, `==` or `!=` test inside a `nocasematch` stretch, which runs from a `shopt -s nocasematch` to the line that turns it off or restores the saved setting. The test converts when each operand can hold only literals the file assigns, no two differing only in letter case, as at `enforce-marker-script-shape.sh:420`. Otherwise it moves out of the stretch, and its file's tests drive a value that differs from its literal only in case. The reason is that `[[` matches it without regard to case, where `[` did not (row 69).
  - A function such a stretch calls belongs to the stretch, and the script cannot see that. Before settling, the agent re-lists the stretches at the PR's base with `git grep nocasematch` and follows each function they call, transitively. A `=`, `==` or `!=` test found there is this class, and the stretch turns `nocasematch` off around that call. Row 103 found none today.
  - `-a`, `-o` and `\( \)` used as connectives become `&&`, `||` and `( )` inside one `[[ ]]`, with the same grouping. Each operand test follows its own class. When one of them is an integer comparison M11 does not prove, M11's rule for a joined test applies instead.
  - `\<` and `\>` keep `[`'s ASCII order, which `[[` replaces with the locale's (row 26). A test whose two operands sort differently in the two orders proves it.
  - An unquoted literal right side holding a glob character is quoted, so `[[` compares it as text, as `[` did whenever the glob matched no file.
  - An unquoted operand is quoted when no path to the test can leave it empty or holding whitespace or a glob character. Otherwise the agent writes the `[[` form that makes `[`'s decision for those values, with a test per polarity.
  - Row 43 found no single-line site of the last four classes, so those rules cover only a test that spans lines or one the script could not split.
- `statusline-command.sh` sources no library (row 68), so the script leaves its unproven comparisons. S4's last commit proves their operands inside the file and converts them (row 71):
  - The width, from `stty` or the `COLUMNS` fallback, reaches a comparison only once it is `0` or a digit string with no leading zero, at most 18 digits. A width that fails is 80, the script's existing default.
  - Each `printf "%.0f"` capture reaches a comparison only once it has that form, with an optional minus sign. A capture that fails takes the branch `[`'s status 2 took. That keeps `[`'s decision for every capture except one of 19 digits within the 64-bit range, which `[` compared and which now takes the status-2 branch.
  - `test_statusline_command.py` pins the output for a `COLUMNS` of `abc`, `080` and 20 digits, which now draw at 80 columns. These runs start the script in a new session, so it has no controlling terminal and the width comes from `COLUMNS` on every machine (row101). A control runs `stty size </dev/tty` the same way and asserts it fails.
  - It also pins the output for a context percentage of `abc` and `nan`, and a rate-limit percentage of `abc`, `nan` and `1e30`, each matching what the PR's base draws. No test feeds a context percentage of `1e30`, which reaches `build_bar`, whose loops do not end on the base or after (row101).
  - `_run_statusline` gains a hang guard, as `test_git_floor.py:56-57` bounds its bash runs.
- Each S PR updates any doc passage, comment or docstring that quotes, as current code, a test it converts. S4 also updates a passage that calls a kind of check a single-bracket test, such as `docs/hooks.md:378`, since none is left after it.
- Before converting, the implementer greps the test trees for a literal or pattern that matches a line it converts. Row 29 lists the one known pin. A newly found pin goes to the session, because its test file is not in Critical files.
- S4 converts every report left in any file `scripts/list-shell-files.sh` lists, wherever it landed meanwhile. Then it adds `enable=require-double-brackets` to `.shellcheckrc` and asserts the line in `test_shellcheck.py::TestShellcheckrc`.
- Beside `TestGateActuallyBites`, S4 adds a test that runs the pinned shellcheck with `--rcfile` naming the repo's `.shellcheckrc` on a fixture holding one single-bracket test, and asserts `SC2292`. Shellcheck accepts an unknown check name in silence, so the substring check alone cannot show the check is on (row94). `--rcfile` names the file and repeats no directive, so the `.shellcheckrc` header's rule holds (row47).
- S4 edits the `[[ ... ]]` bullet of `claude/.claude/rules/shell-script-conventions.md`, which every stow consumer loads. The bullet gains that `[[`'s integer operators evaluate both operands as arithmetic (G1). So text from outside the script is either proven a decimal integer before such a comparison or compared with `[`, as this repo does through `_integer_test`.

**Assumption ledger.**

**Root:** The repo's guidance asks for these things:
- one home for each fact, shared rather than copied test helpers, and a stated reason on every inline lint suppression (`claude/.claude/CLAUDE.md` § "Engineering Judgment");
- shell functions tested through a sourced library, not sliced out of a script;
- `set -euo pipefail` in every bash script, and `IFS= read -r`;
- `[[ ... ]]` over `[ ... ]`;
- Python with control flow or data structures in a `.py` file with its own tests, not embedded in shell (`claude/.claude/rules/shell-script-conventions.md` for these four).

A read-only scan, re-checked this session, found each one broken at the sites the rows below list.

**Givens:**
- G1. Bash evaluates both operands of `[[`'s integer operators as arithmetic expressions, where `[` accepts only integers. Under `[[`, an empty or unset name reads as 0, a word reads as a variable name, and a leading 0 means octal. GNU bash defines this. [verified: bash(1): "When used with the [[ command, Arg1 and Arg2 are evaluated as arithmetic expressions"; "A shell variable that is null or unset evaluates to 0"; "The value of a variable is evaluated as an arithmetic expression"; "Constants with a leading 0 are interpreted as octal numbers"]
- G2. Git decides which names `git rev-parse --local-env-vars` prints. [verified: git-rev-parse(1) as `redaction.py:255-256` cites it; `test_transcript_redaction.py:365-377` checks the set against git's output]
- G3. Shellcheck 0.11 ships `require-double-brackets` as an optional check that is off unless enabled. The repo pins that version as `shellcheck-py==0.11.*`, and shellcheck's maintainers own the check. [verified: `requirements-dev.txt`; the check name and its message "Prefer [[ ]] over [ ] for tests in Bash/Ksh/Busybox." in the installed binary]

**Rows.**

1. [engineer-verified: "Just add this to the PR series please"] The conversion of single-bracket shell tests to `[[ ... ]]` joins this series. The quote answered the session's description of that conversion.
2. The engineer objected to relaxing the `[[ ... ]]` rule and to a per-site human check. The dispatcher relayed both objections without quoting them. The plan enforces the rule as written, and the implementing agent settles every residual site (M11). [unverified] — superseded by row35: the unquoted human-check objection, which row35 quotes — superseded by row36: how the agent settles a residual site
3. [engineer-verified: "All four (Recommended)"] on which theme-6 items join the series. The label covers including all four. Their descriptions were the session's: the shared `die` and `collect_or_die`, the `set -euo pipefail` deviations, the function-slicing tests and the prose pairs.
4. [engineer-verified: "Real duplicates only (Recommended)"] on how wide the test-helper PRs go. The label covers limiting them to real duplicates. The description was the session's: the merge helpers, the identical `fake_run` copies and the `compact_boundary` duplicates; `_dead_pid` left as a documented copy; single-consumer conftest helpers moved only where the plan names a seam. — superseded by row116: the description's limit of the `fake_run` copies to identical ones
5. [engineer-verified: "Leave out, record as open (Recommended)"] on the eval `EDIT_TOOLS` that omits `NotebookEdit`. The label covers leaving it out of the series and recording it as open.
6. The engineer has not decided the PR order or split. Both are this plan's proposal, including folding the `replay_bench` copy into PR 1 and splitting the test helpers into PRs 4 and 5. [unverified: the dispatcher's statement] — superseded by row37: the PR count, numbering and grouping — superseded by row60: that the engineer has not decided the PR order or split, and that both are this plan's proposal
7. `evals/replay_bench/checks.py:84-86` defines the four code-write tool names a fourth time. `:666` and `:726` test membership, and `smoke.py:30-33` builds the hint from the tuple's order. Nothing else reads it. [verified: those lines; `git grep WRITE_TOOL_NAMES`] — superseded by row108: that nothing else reads it
8. `checks.py` reaches `transcript_analysis` today only through `review_bench.runner`'s import-time `sys.path` edit. `runner.py:58-61` keeps an explicit insert so it has no hidden ordering dependency. `mine_review_rounds.py:24-32` is the guarded form, with the `noqa: E402` rationale. [verified: those lines]
9. `evals/test_replay_bench_smoke.py:356-360` spells the hint the smoke run prints. That is an emitted value, so it stays a literal. [verified: those lines]
10. `gh_cli.py:147-154` and `evals/measure_subagent_model_resolution.py:68-74` hold the same 15 names, the list `git rev-parse --local-env-vars` prints. `redaction.py:255-262` holds those names minus the three `GIT_CONFIG*` names and says why. `gh_cli.py` imports `redaction`. [verified: those lines]
11. `measure_main_session_rule_adherence.py:3024` and `test_measure_main_session_rule_adherence.py:51,55` read the eval's tuple. `_period_cost_helpers.py:116` and `test_transcript_gh_cli.py:2283` read gh_cli's. `measure_subagent_model_resolution.py` imports nothing from `transcript_analysis`. [verified: those lines; the eval's import block]
12. Six production sites spell the same `compact_boundary` record test: `cache_efficiency.py:103`, `context_composition.py:87`, `read_cost.py:347`, `read_scope.py:165`, `skill_reinjection.py:197` and `evals/measure_skill_reinjection.py:395`. Each of these modules already imports `corpus`. [verified: `git grep compact_boundary`; `measure_skill_reinjection.py:60`]
13. The two `test_compact_boundary_resets_the_chain` tests (`test_transcript_cache_efficiency.py:92`, `test_transcript_read_scope.py:704`) test different modules with different assertions, so they are not duplicates. The test duplicates are the inline records at `test_transcript_context_composition.py:234,265`, and `_compaction_context_helpers.py:176`, which restates `conftest.py:933-934`. `test_transcript_reviewer_reads.py:961` is one of a list of record shapes there and only looks alike. [verified: those lines]
14. `_build_conflicted_merge_via_origin` and `_merge_tree_base` are each defined in `test_require_code_review.py`, `test_lib_reviewer_round_state.py`, `test_marker_script.py` and `test_require_skill_review.py`. `_build_forged_anchor_clean_merge` is defined in the first two. Two `_merge_tree_base` copies read `.git/MERGE_HEAD`, and two read under `absolute_git_dir(repo)`, which `helpers.py:1874-1880` says holds in a linked worktree too. `_lib_sh_helpers.py` is the hooks tree's shared module. [verified: the definition lines; `helpers.py:1874-1880`; `_lib_sh_helpers.py:1`]
15. Thirty-nine `fake_run` stubs answer `git worktree list` with the same one-record porcelain and assert `git rev-parse --show-toplevel`. Thirty-six are in `test_transcript_cost.py`, and `test_transcript_cli.py`, `test_transcript_pr_cost.py` and `test_transcript_analysis_multi_root_scope.py` hold one each. The branch is `x` in most and `main` in two. [verified: porcelain grep counts; `test_transcript_cost.py:436-442`] — superseded by row118: the counts of thirty-nine stubs and of thirty-six in `test_transcript_cost.py`
16. Once callers inside `scripts/tests/conftest.py` are counted, four of its helpers have a single consuming test file: `require_direnv`, `_direnv_shim_source_stalls_without_reading_stdin`, `require_zsh` and `_worktree_lock_states`. None is a duplicate. [verified: grep this session]
17. `collect_all_worktrees` (`_worktree-lib.sh:469-510`) returns 0 when it collected no record. So three scripts each restate that an empty list means the listing failed: `import-peer-worktrees.sh:53-57`, `worktree-ensure.sh:107-113` and `worktree-removal-status.sh:48-52`. No other script calls the function. [verified: those lines; `git grep collect_all_worktrees`]
18. `die` in `import-peer-worktrees.sh:25-29` and `worktree-ensure.sh:70-74` reports a failure to source the libraries and is defined before them, so no library can hold it. [verified: `import-peer-worktrees.sh:45-51`; `worktree-ensure.sh:80-87`]
19. Several tests slice a function's text out of a script:
    - `test_ci_watch.py:835-853` regex-slices `direnv_probe` out of `ci-watch.sh:113-129`, which sources `_direnv-lib.sh`.
    - `test_migrate_legacy_config.py:711-723` regex-slices `_migrate_process_key` from a script that a main guard makes safe to source (`migrate-legacy-config.sh:435`).
    - `test_lib.py:303-347` line-scans, and `test_cursor_adapter_translate.py:772-776` regex-slices, `_lib_parse_tool_input_or_deny` out of `_lib.sh`.

    `test_lib_skill_management_plugin_lib.py:111-120` already reads a function through `declare -f` after sourcing. [verified: those lines]
20. Both files that read the parse function spell its seven payload paths: `test_cursor_adapter_translate.py:729-737`, and the keys of `test_lib.py:350-359`. The comment at `test_cursor_adapter_translate.py:728` says they pin the same list. The harness sends these paths in the hook payload, so the shared definition spells them out. [verified: those lines]
21. `declare -f` prints a function in bash's own layout, without its comments, so a scan written against source text may read the printed form differently. [unverified]
22. Seven scripts deviate from `set -euo pipefail` with no stated reason:
    - `install.sh:6` sets `-e` only.
    - `marker.sh:10` and `review-ledger.sh:10` set `-u` only.
    - `config-get.sh:2` and `config-set.sh:2` leave out `-e`.
    - `claude-auto.sh` and `statusline-command.sh` have no `set` line.

    `marker.sh:938` shows `-e` left out on purpose. `diff-size-ack.sh:13` is the precedent for a one-line reason. [verified: those lines] — superseded by row70: that `install.sh` and `config-set.sh` state no reason
23. No test runs `install.sh`'s `set` line. Its tests run blocks extracted between `INSTALL_TEST_FIXTURE` markers. `test_statusline_command.py:47-48` runs the statusline whole. [verified: a grep found no test file running `install.sh` as a command; `test_install_sh_bash_floor.py:5,37-47`]
24. The prose pairs are these:
    - `README.md:200`, `:496` and `:512-513` state the diff-size and handoff thresholds that `docs/hooks.md` and `docs/handoff-nudge.md` also state. `test_doc_counts.py:642-646,684-698` pins the README copies to the constants.
    - `docs/transcript-analysis.md:2140` restates the reason `docs/private-project-redaction.md:141-144` gives.
    - `CONTRIBUTING.md:23-25` restates the project `CLAUDE.md` § "AI agents: don't merge your own PRs".

    [verified: those lines] — superseded by row49: the `CONTRIBUTING.md:23-25` anchor
25. About 2,170 lines in the files `scripts/list-shell-files.sh` lists hold a `[ ... ]` test, by a regex count that also counts comments and strings: 594 in `hooks/_lib.sh`, `hooks/_config.sh` and the plugins, 657 in the other hooks, 824 in `claude/.claude/scripts/`, and 94 in the rest. [verified: grep count this session]
26. Under `[[`, the right side of `=` and `!=` is a pattern, and `<` and `>` sort in the current locale, where `[` sorts by ASCII. Given one argument, `[` is true when that argument is non-null, so `[ -n $x ]` with an empty `x` is true. `[[` does no word splitting, so it sees the empty operand. [verified: bash(1): "When used with the [[ command, this performs pattern matching"; "When used with [[, the < and > operators sort lexicographically using the current locale. The test command sorts using ASCII ordering."; "The expression is true if and only if the argument is not null."; "Word splitting and pathname expansion are not performed"]
27. Most integer operands in `[ ]` tests are status captures, `$#`, `${#...}`, 0/1 flags, counters or named constants. A smaller set holds text read from a file, a setting, a payload or command output. Examples are `cleanup_period_days`, the statusline's percentage, `pid`, `stored_offset`, and `_bash_version_meets_floor`'s `$1` and `$2`. [verified: an operand grep this session; the split is approximate]
28. `test_lib_skill_management_plugin_lib.py` compares `declare -f` output for nine functions between the stowed `_lib.sh` and the skill-management plugin's copy. `test_bash_floor.py::TestCopyParity` compares `_bash_version_meets_floor` in `_config.sh` with every plugin `_lib.sh`. [verified: those tests]
29. `test_find_consumed_continuity_file.py:503-505` asserts single-bracket `-O` text in `hooks/_lib.sh` and `find-consumed-continuity-file.sh`. A grep found no other test pinning bracket text. [verified: those lines; grep this session]
30. A change to a file in a plugin needs a strictly raised `version` in that plugin's `plugin.json`, which `require-plugin-version-bump.sh` enforces once installed. [verified: `.claude/rules/review-pipeline-dispatch.md`]
31. `test_bash_floor.py:293-304` bans `[[ -v` above the floor check, but not `[[` itself. `_config.sh:31-38`'s floor predicate, which runs above the check, rejects empty and non-digit operands with `case` before its integer tests. [verified: those lines]
32. `[[` parses on bash 3.2, so a converted test above a floor check still parses there. No bash 3.2 binary was run, and CI's Linux runners skip the below-floor cases (`CLAUDE.md` § "Commands"). [unverified] — superseded by row95: the `[unverified]` tag on the claim that `[[` parses on bash 3.2
33. `code-file-size-exceptions.toml` holds each over-limit file's exact line count, so a PR that changes such a file's length updates its row. [verified: the toml header]
34. Under `[[`, an operand that names an array element with a command substitution in its subscript runs that command during arithmetic evaluation. A hook denied the probe. [unverified]
35. [engineer-verified: "We need a human check are you serious? That can't be right"] The engineer rejected the session's claim that a human must check each converted site. The quote covers only that rejection.
36. The session decided, and the engineer did not, that no conversion PR ships a changed decision in a gate. Each integer test whose operand is not proven decimal goes through a guard that keeps `[`'s result for every input `[` handled, empty, whitespace, sign, leading zero and non-numeric included. The implementing agent settles each such site with a test per polarity, and no PR description lists a changed result as acceptable. [unverified: the dispatcher's statement of the session's decision] — superseded by row92: the test per polarity for each site the conversion script writes
37. [engineer-verified: "Have fable adversarially review this. Alternatively we can have the plan review process handle it"] This answered "Do you approve this order and split?". It sends the order and split to an adversarial review or to plan review and approves neither, so the engineer has not decided them. The eighteen-PR order and grouping are this plan's proposal. — superseded by row60: that the engineer has not decided the order and split, and that the order and grouping are this plan's proposal
38. [engineer-verified: "Re-check now and add"] on the scan findings the plan had left unchecked. The label covers re-checking them and adding the ones the re-check confirms.
39. [engineer-verified: "Yes, add an [Unreleased] entry per PR (Recommended)"] Each PR in the series adds an entry under `CHANGELOG.md`'s `## [Unreleased]`. The label covers that, and the description was the session's. — superseded by row61: an entry in every PR of the series
40. The question row 39 answered said the merged PRs #1759 to #1781 each added such an entry. Four of them added none: #1764, #1767, #1768 and #1769. Recent entries open with a bold sentence stating the change, give its consequences as sub-bullets, and say when it is live (`CHANGELOG.md:9-33`). A plugin bump gets a line naming the plugin, its new version and bump level, and that the plugin must update to that version to carry the change (`:39`, `:87`). [verified: `git show --stat` of those four commits; those lines]
41. PR 9 keeps both `die` definitions (M6). That departs from "the shared `die` and `collect_or_die`", the session's description of the option whose label row 3 quotes, so it is not the engineer's decision, and the session reports it to them. Only two definitions exist (`import-peer-worktrees.sh:25-29`, `worktree-ensure.sh:70-74`). [unverified: awaiting the engineer] — superseded by row62: that the departure is not the engineer's decision and awaits them
42. On bash 5.2.21, `[`'s integer tests accept `   12`, `12 `, a leading tab or newline, a trailing tab, `-3`, `+5` and `08` (as 8). They exit 2 for an empty value, `abc`, `0x1A`, `1e3`, a trailing newline, and a value past the 64-bit range. `[[` reads an empty value and `abc` as 0 and `0x1A` as hexadecimal, fails on `08` and `1e3`, and wraps a value past the range. Under `set -u`, `[[` with an unset name as an operand ends the shell. `[[ "10#$v" -le 20 ]]` rejects a value with a sign or leading blanks. A non-integer operand anywhere in a `[` test makes the whole test return 2, whatever a `!` or `-o` inside it would do: `[ ! abc -gt 3 ]` and `[ 5 -gt 1 -o abc -lt 2 ]` both return 2, while `! [ abc -gt 3 ]` returns 0. [verified: probes this session]
43. Twenty-eight lines in nine hook files read `[`'s exit 2 for a non-integer and silence it with `2>/dev/null`: nine each in `nudge-handoff-near-context-cap.sh` and `nudge-long-turn-subagent.sh`, three in `nudge-memory-store-audit.sh`, two in `_lib.sh`, and one each in `advance-past-commit-stall.sh`, `deny-data-file-reads.sh`, `nudge-error-mode-analysis.sh`, `redact-credential-values.sh` and `track-permission-prompts.sh`. A one-line grep found no `[` test using `\<` or `\>`, an unquoted operand of a unary operator or on either side of `=` or `!=`, or an unquoted glob on the right. Its one `-o` sits inside a `find` call (`_lib.sh:6097`). [verified: grep this session; tests that span lines unchecked]
44. `_config.sh` is sourced by `_lib.sh`, by `install.sh` before anything is stowed (`install.sh:30`), and by `config-get.sh:36`, which exits 3 when that fails. Below its floor check, `_python_version_meets_floor` (`_config.sh:76-91`) compares in base 10 after a `case` check. `TestCopyParity` (`test_bash_floor.py:206-226`) compares `_config.sh`'s floor predicate with each plugin `_lib.sh`'s copy by `declare -f`, over `_bash_floor_copies.PLUGIN_LIBS`. `_named_tests.py:91-102` lists the tests run for a change to `_config.sh`. [verified: those lines]
45. `statusline-command.sh` sources no library. Its comparisons at `:48`, `:50`, `:69`, `:70` and `:148` read `printf "%.0f"` output of payload values and a width that falls back to `COLUMNS`. [verified: `:44-79`, `:145-148`]
46. CI installs a pinned shfmt (`.github/workflows/tests.yml:220-225`), which `_lib.sh` reads through `shell-syntax-tree.py` when present. No shfmt is on this machine's PATH, and `requirements-dev.txt` does not declare it. [verified: those lines; `command -v shfmt`]
47. `.shellcheckrc:3-7` says no directive in it is repeated as a flag in `test_shellcheck.py`. `TestShellcheckrc` checks its directives by substring (`test_shellcheck.py:392-397`). [verified: those lines]
48. `test_timeout_binary_lookup.py:23` imports `_declared_function_body` from `test_lib_skill_management_plugin_lib.py`. `test_require_skill_review.py:1771`, `:1808` and `:1833` run the same source-then-`declare -f` harness, discarding what the library prints while loading. `test_bash_floor.py:211-213` also prints the floor constants, `test_lib_cursor_identity.py:708` runs inside its scene's environment, and `test_config_lib.py` edits the printed body with `sed` before an `eval`. [verified: those lines]
49. `CONTRIBUTING.md:25-27` is the heading and the sentence that restate the project `CLAUDE.md` § "AI agents: don't merge your own PRs". The README thresholds sit in the hook table at `README.md:200`, in prose at `:496`, and under the "Threshold reference" heading at `:510-513`. [verified: those lines]
50. `test_transcript_gh_cli.py:2275-2283` checks git's printed list as a subset of gh_cli's tuple, run in a directory under the class's fake HOME. `test_transcript_redaction.py:364-373` checks the list less its `GIT_CONFIG` names as a subset of the 12-name set, after asserting that git printed `GIT_DIR`. `evals/test_measure_subagent_model_resolution.py:580-591` checks by behavior that the eval strips every name git prints. [verified: those lines]
51. These reads use `read -r` without `IFS=`, which strips leading and trailing whitespace: `require-worktree-for-git-writes.sh:297,298,479,480` and `marker.sh:215,216` read git paths, and `register-marketplace.sh:133` and `install.sh:832` loop over plugin ids. [verified: those lines]
52. `_audit_sanitize` is the same three lines at `bootstrap-project-plugins.sh:114-117` and `reconcile-project-plugins.sh:76-79`. Each file sources `_lib.sh` first (`:18`, `:22`), and the reconciler finds `_lib.sh` from its own resolved path (`:18-22`). No other shell file strips `\p{Cc}`. [verified: those lines; grep]
53. `_emit` has the same code in `plan-shape.py:232`, `pr-create-preflight.py:137` and `plan-push-preflight.py:152`. `_run` and `_output_value` match between `plan-push-preflight.py:158,140` and `pr-create-preflight.py:147,143`. Each `_line` checks its own key set. The three scripts import only the standard library. Their tests load each script with `spec_from_file_location` and replace `_run` on the loaded module (`test_plan_push_preflight.py:144,786`). `analyze-context.py:27` imports a sibling underscore module, whose test file is `test__config_dir.py`. [verified: those lines]
54. `audit_routing.py:306-335` and `turn_shape.py:71-98` hold the same two bucket functions and label tuples. One buckets files Read per turn and the other tool calls per turn. `turn_shape.py:104-106` and `docs/transcript-analysis.md` § "turn-shape" call turn-shape independent of `audit-routing-shape`. [verified: those lines]
55. Four groups of test argument builders have identical bodies under different names:
    - five fields: `conftest.py:1460`, `test_transcript_context_composition.py:27` and `test_transcript_plan_boundary.py:216`;
    - projects, this_repo and extra_config_dirs: `conftest.py:1452` and `test_transcript_instrument_authoring.py:22`;
    - four fields, without since: `_cache_efficiency_helpers.py:6` and `test_transcript_edit_format.py:24`;
    - projects, this_repo and since: `_audit_routing_helpers.py:22` and `_turn_shape_helpers.py:5`.

    Over a hundred lines name these builders. `.claude/rules/transcript-analysis-tests.md` puts helpers several families share in `conftest.py`, and `test_review_pr_lib.py:44` imports from `.conftest`. [verified: those lines; grep this session]
56. `pyproject.toml:18` puts `claude/.claude/scripts` on pytest's path, and no entry before it holds `_config.py` or `_config_dir.py`. These suppressions state no reason:
    - seven inserts of that directory, each before a `noqa: E402` import: `test_config_lib.py:41-42` and `test_doc_counts.py:44-45` in the hooks tests, and `test__config_dir.py:9-10`, `test_config_parser_parity.py:17-19`, `test_config_py.py:21-22`, `test_config_set.py:30-31` and `test_migrate_legacy_config.py:36-37` in the scripts tests;
    - two inserts of `claude/.claude`, at `test_cursor_adapter_install_session_start.py:39-41` and `test_cursor_adapter_scripts_env_scrub.py:19-20`, where siblings such as `test_review_ledger_lib.py:39-40` state one;
    - `evals/run_skill_evals.py:57-58`, where `mine_review_rounds.py:27-28` states one;
    - `type: ignore[misc]` at `_cursor_identity_fixtures.py:240`, with no type checker configured;
    - the `SC2034` lines at `_worktree-lib.sh:471-480`, where `:207-209` states one.

    [verified: those lines; no mypy or pyright in `requirements-dev.txt`, `pyproject.toml` or the workflows]
57. These embedded Python programs carry control flow or data structures of their own: `cleanup-merged-branches.sh:595-646` and `cleanup-idle-open-pr-worktrees.sh:225` classify `gh pr list` rows, and `update-claude-config-plugins.sh:76`, `:123`, `:139`, `:196` and `:210` parse plugin JSON or compare versions. `:229` counts the entries `:210` keeps, with the same `@claude-config` test. Each script has its own test file. [verified: those lines]
58. `require-diff-size-prompt.sh` denies a commit that brings a branch's diff to 400 or more changed lines until the engineer answers (`docs/hooks.md:184`). [verified: that line]
59. `code-file-size-exceptions.toml:19-24` gives the order for resolving a conflict in that table between two PRs. [verified: those lines]
60. [engineer-verified: "Approve as written (Recommended)"] This answered whether the engineer approves the eighteen-PR order and split. The label covers the order and split as the Approach and the `Series:` line state them, and nothing else. The option's description, which said to rewrite the `Series:` line, run `/plan-review`, and commit the plan on this branch if clean, was the session's.
61. [engineer-verified: "Only PRs that change shipped behavior (Recommended)"] This answered whether every PR still adds an `[Unreleased]` entry, once the session reported row 40's four exceptions. The label covers adding an entry only in a PR that changes shipped behavior. The description, including its list of which PRs those are, was the session's, and the Approach's **Changelog entries.** paragraph decides the list.
62. [engineer-verified: "Accept both (Recommended)"] This answered which of two plan choices the engineer wanted. The label covers exactly these two, as the plan states them: `statusline-command.sh` sources `_config.sh` for `_integer_test`, so below the bash floor it prints the floor message and stops instead of drawing (M12); and `die` stays defined in both `import-peer-worktrees.sh` and `worktree-ensure.sh`, each with a comment saying why (M6). — superseded by row68: that `statusline-command.sh` sources `_config.sh` for `_integer_test` and below the bash floor prints the floor message and stops instead of drawing
63. The four merged PRs from #1759 to #1781 that added no changelog entry changed only tests, evals, docs, a plan and the size table: #1764 and #1767 changed test files, #1768 the README and docs, and #1769 evals and a plan. [verified: `git show --stat` of those four merges]
64. A new file nested under a directory `~/.claude` already links, such as `scripts/`, is live on `git pull`. Only a new entry directly under `claude/.claude/` needs `./install.sh` (`README.md:98-100`). `docs/hooks.md:336` calls the layout of per-file links unsupported. [verified: those lines]
65. [engineer-verified: "The `_integer_test` helper"] The `_integer_test` helper, with its plugin copies and tests, stays in this plan's scope. The engineer selected it from a list of items the `Ask:` line does not plainly call for. The description of what it does was the session's.
66. [engineer-verified: "Turning on shellcheck's double-bracket check"] Turning on shellcheck's double-bracket check, with the `.shellcheckrc` line and its test, stays in this plan's scope. The engineer selected it from the same list. The description was the session's.
67. [engineer-verified: "Proceed anyway"] This plan goes ahead at its `Projected diff:` without a split. The engineer chose this option when asked whether to split the plan into smaller PRs.
68. [engineer-verified: "Statusline stays self-contained (Recommended)"] This answered whether `statusline-command.sh` should still source `_config.sh` for `_integer_test`, once reviewers found that `_config.sh` writes its floor text to stderr, so below the floor the statusline would print nothing. The label covers the statusline sourcing no library. The option's description, which said to prove the statusline's integer operands inside the file, validate its `COLUMNS` fallback and not source `_config.sh`, was the session's.
69. Under `[[`, `=`, `==` and `!=` ignore letter case while `nocasematch` is set, and `[` has no such option. Twelve stretches in eight shell files set it. The only single-bracket `=` or `!=` test inside one is `enforce-marker-script-shape.sh:420`, whose `candidate_kind` is assigned only `ledger`, `marker` or empty (`:399`, `:416-417`, `:423-424`). One stretch calls `emit_deny` (`deny-credential-bash-reads.sh:111`), whose callees were not traced. Another reads `candidate_gh_hosts` (`ci-watch.sh:250`), which holds no single-bracket test. [verified: bash(1): "If the nocasematch shell option is enabled, the match is performed without regard to the case of alphabetic characters"; `git grep nocasematch`; those lines] — superseded by row103: that `emit_deny`'s callees were not traced
70. Four of row 22's scripts state or show why a flag is off:
    - `install.sh:207-209` and `:793-795` avoid sourcing what would turn on `set -u` and `pipefail` for the rest of the script, and `_stow_migration_lib.sh:7-9`, which `install.sh` sources, says it must not pick them up.
    - `config-set.sh:34-35` omits `-e` because every status maps to its own exit code.
    - `config-get.sh:55-56` reads a status as an answer.
    - `marker.sh:938` relies on running without `-e`.

    [verified: those lines]
71. `_config.sh` prints its floor text inside `{ ... } >&2` and then returns 1 (`:41-67`). On bash 5.2.21, `printf "%.0f"` prints `nan`, `inf` and `-inf` for those words, 31 digits for `1e30`, `0` with status 1 for `abc`, and `-0` for `-0.4`. `[[ "$x" -ge 85 ]]` reads `nan` as an unset name, which ends the shell under `set -u`, and is true for the 31-digit value. `[` returns 2 for both. [verified: those lines; probes this session]
72. `_named_tests.py` takes a path's `TEST_OVERRIDES` entry in place of its name-matched tests (`:349-353`). It follows imports only from a changed test file or test support module, and reads import statements alone (`:294-303`, `:360-370`). A source's name keys come from its stem with `-` read as `_` (`:250-257`), so `scripts/dev/lib-source-cost.sh` is tested by `claude/.claude/scripts/tests/test_lib_source_cost.py`. `scripts/dev/fork-topology-probe.sh` has an empty entry (`:207`). [verified: those lines; `git grep lib-source-cost`]
73. Given three arguments whose second is a binary operator, bash's `[` runs that binary test on the first and third, whatever they hold. [verified: bash(1), `test`: "If the second argument is one of the binary conditional operators listed above under CONDITIONAL EXPRESSIONS, the result of the expression is the result of the binary test using the first and third arguments as operands."]
74. On Python 3.14.10, `python3 -I <file>` puts neither the file's directory nor the current directory first on `sys.path`, where `python3 <file>` puts the file's directory first. `marker.sh:367` and `:1056` run their Python file with `python3 -I`. [verified: a probe this session; those lines]
75. `TestSourcingConfigSh` sources `_config.sh` and each floor copy alone on the running bash and expects status 0 (`test_bash_floor.py:443-457`), so a predicate calling an undefined function fails there. `TestPredicate`'s matrix has no zero-padded or over-range row (`:171-203`). `TestCallersStopWhenConfigShFails` lists the scripts that stop when `_config.sh` fails (`:460-505`). [verified: those lines]
76. `test_worktree_ensure.py:839` and `:847` pin `list-failed`. No test pins `import-peer-worktrees.sh`'s three `list-failed` sites or `worktree-removal-status.sh`'s "no worktrees at all" message. [verified: `git grep` this session]
77. `_resolve_gitdir` (`test_require_code_review.py:1632-1641`) runs `git rev-parse --absolute-git-dir`, as `helpers.absolute_git_dir` (`helpers.py:1874-1880`) does. Its one caller passes the result to `_merge_tree_base_for_gitdir` (`:1730-1735`). `test_marker_script.py:212-213` and `test_require_plan_review.py:2596-2597` name the test files that hold `_build_forged_anchor_clean_merge` today. [verified: those lines]
78. #1730 (`4c38caa96`) moved shared shell code into a new library, and #1518 (`bc9c91948`) split a shipped script into part files. Neither changed `CHANGELOG.md`. [verified: `git show --stat` of those commits]
79. `docs/handoff-nudge.md:7` states the 40% threshold and the 150000 default cap, and `:30` the 470000 default block point. `docs/hooks.md:184` states the 400-line trigger. `test_doc_counts.py` pins the README's 400 and three 150000s (`:644`, `:686`, `:691`, `:696`), and nothing pins its 40% or 470000. [verified: those lines; grep of its README patterns]
80. `install.sh:832-835` reads plugin ids with `read -r` and compares each at `:834` with `issue-triage@claude-config` to decide whether the live-credentials warning prints. Whether `claude plugin install` trims a padded id was not checked. [verified: those lines]
81. With the repo's shellcheck 0.11.0, `--enable=require-double-brackets -f diff` rewrites a simple `[ ... ]` to `[[ ... ]]` and rewrites `[ "$a" = b* ]` and `[ "$n" -eq 0 ]` as they stand. It offers no fix for `-a`, `-o`, `\( \)` or `\<`. [verified: the platform review's probe this round]
82. `select-tests.py` runs at most 50 test files and leaves the rest to CI (`:54`, `:89-90`). It refuses more than 50 named files (`:338-339`). [verified: those lines]
83. [engineer-verified: "Add all of them (Recommended)"] `claude/.claude/hooks/tests/test_shell_dialect.py` joins this plan's Critical files, under S1. anchors: root
84. [engineer-verified: "Add all of them (Recommended)"] `claude/.claude/hooks/tests/test_bash_floor.py` joins this plan's Critical files, under S1. anchors: root
85. [engineer-verified: "Add all of them (Recommended)"] A test file for the conversion script, under `claude/.claude/scripts/tests/` and named for the script, joins this plan's Critical files, under S1; S4 deletes it with the script. anchors: root
86. [engineer-verified: "Add all of them (Recommended)"] `claude/.claude/scripts/tests/test_import_peer_worktrees.py` joins this plan's Critical files, under PR 9. anchors: root
87. [engineer-verified: "Add all of them (Recommended)"] `claude/.claude/scripts/tests/test_worktree_removal_status.py` joins this plan's Critical files, under PR 9. anchors: root
88. [engineer-verified: "Add all of them (Recommended)"] `claude/.claude/scripts/tests/test_transcript_shared_fixtures.py` joins this plan's Critical files, under PRs 5 and 6. anchors: root
89. [engineer-verified: "Add all of them (Recommended)"] `claude/.claude/hooks/tests/test_require_plan_review.py` joins this plan's Critical files, under PR 4. anchors: root
90. [engineer-verified: "Keep the helper (Recommended)"] The `_integer_test` helper stays in this plan, as the thin wrapper M11 and M12 describe. The engineer chose this option when asked whether to drop it for per-site reasoned suppressions. anchors: row65
91. [engineer-verified: "Proceed anyway"] This plan goes ahead at its larger `Projected diff:` of about 8,000 changed lines without a split. The engineer chose this option when asked again after the revision raised the figure. anchors: row67 — superseded by row106: the figure of about 8,000 changed lines
92. [engineer-verified: "Yes"] Sites the conversion script writes get no test of their own. Tests stay for the conversion script itself and for integer sites settled by hand. This answered "Do you accept dropping the per-site test rule for sites the script writes, and keeping tests for the script itself and for hand-settled sites?", whose wording was the session's. anchors: row36
93. [engineer-verified: "One-line plugin-bump note (Recommended)"] S1 adds a `CHANGELOG.md` entry, and that entry is a one-line plugin-bump note. This answered whether S1, which changes no behavior but bumps four plugins' patch versions and adds the helper, gets an entry under row 61's label. The option's description, a short entry saying the four plugins got a patch bump with no behavior change, was the session's. anchors: row61
94. Shellcheck 0.11.0 reports `[ "$1" "$2" "$3" ]` as parse errors (SC1072, SC1073), which no directive suppresses. With `require-double-brackets` enabled, it reports nothing for `test "$1" "$2" "$3"` and SC2292 for `[ "$x" -eq 1 ]`. A `case` of literal-operator `[` tests under a function-level `# shellcheck disable=SC2292` reports nothing. It accepts an unknown `--enable` name in silence, and `--rcfile` naming a file that holds `enable=require-double-brackets` turns the check on. [verified: probes this session with the main checkout's `.venv` shellcheck 0.11.0 and `--norc`] anchors: G3
95. Bash 2.02 added `[[`, so a unary or string test converted to `[[` parses on bash 3.2. No bash 3.2 binary was run. [verified: bash's NEWS, bash-2.02 item e: "There is a new ksh-like `[[' compound command, which implements extended `test' functionality."] anchors: root
96. `python3 -I` implies `-E`, which ignores `PYTHON*` variables such as `PYTHONPATH`, and `-s`, which leaves the user site directory off `sys.path`. `python3 <file>` puts the file's directory first on `sys.path`, not the working directory (row 74), so a module planted in the working directory is not imported with or without `-I`. [verified: `python3 --help`: "-I     : isolate Python from the user's environment (implies -E, -P and -s)", "-E     : ignore PYTHON* environment variables (such as PYTHONPATH)"; the SDET review's probe this round] anchors: row74
97. `review-ledger.sh` runs under `set -u` alone (`:10`). Its append exits 2 on every refusal, environment failures included (`:231-232`). Its tree capture at `:665-674` is best-effort, and the assignment at `:670` sits in an `if` body and calls `_review_ledger_reviewed_tree`, which returns 1 after a timeout (`_review-ledger-lib.sh:578-584`). `announce-branch-review-history.sh:59-86` maps `show`'s stdout to three outputs. [verified: those lines] anchors: row22
98. Three `_lib.sh` function headers say no caller runs under `set -e` (`:2706`, `:4814`, `:4852`). `reconcile-project-plugins.sh:16` runs `set -euo pipefail` over the whole library. [verified: those lines] anchors: row22
99. `register-marketplace.sh` runs under `set -euo pipefail` (`:2`). Its read at `:133` takes plugin ids from `enabledPlugins` keys. A trailing pad would change the marketplace name the `grep -qFx` at `:135` checks, and a leading pad would reach `claude plugin install` at `:143`. Whether that command trims a padded id was not checked. [verified: those lines] anchors: row51, row80
100. In `require-worktree-for-git-writes.sh`, the reads at `:297-298` feed `-z` checks and a `!=` between the two values read (`:300`, `:305`). The reads at `:479-480` feed the `!=` against `REPO_GIT_COMMON_DIR` at `:482`, and `eff_git_dir` reaches `_lib_worktree_lock_absent` at `:492`. `marker.sh:215-216` read the same pair. [verified: those lines; the hook and CISO reviews' traces this round] anchors: row51
101. `statusline-command.sh:145-146` takes the width from `stty size </dev/tty` and falls back to `COLUMNS` only when that prints no digits. With no controlling terminal the `stty` call fails, and under a pseudo-terminal it prints `0 0`. `:46` passes the context percentage's capture to `build_bar` before any comparison, and `build_bar`'s `seq` loops (`:36-40`) do not end for a 31-digit capture. The rate-limit captures (`:76-79`) reach only `rate_color`'s comparisons (`:67-73`). [verified: those lines; the platform and SDET reviews' probes this round] anchors: row45, row71
102. `.py` is a `_named_tests.py` source suffix (`:20`), so a Python file under `scripts/dev/` is matched to the test file named for its stem. An override replaces that match (`:349-353`), and `scripts/dev/fork-topology-probe.sh`'s empty entry (`:207`) stands for a script with no test. `test_named_tests.py:297-306` fails when an override hides a name-matched test that `_DELIBERATE_OMISSIONS` does not declare. [verified: those lines] anchors: row72
103. No function that a `nocasematch` stretch calls holds a single-bracket `=`, `==` or `!=` test. `emit_deny` at `deny-credential-bash-reads.sh:111` reaches `_lib_emit_deny` (`_lib.sh:416-442`, `-z` tests only), `_lib_jq` (`:38-40`), `_lib_capped_for` (`:128-137`) and `_lib_resolve_timeout_binary`. The other stretches' callees use `[[` or `case`. [verified: `_lib.sh:38-40`, `:128-137`; the backend, CISO and hook reviews' traces this round] anchors: row69
104. `_require_shellcheck` (`test_shellcheck.py:131-160`) fails in CI and skips locally when no shellcheck is on `PATH`, and fails when the binary's version is off `requirements-dev.txt`'s pin. CI installs shellcheck by pip with no `.venv`, so `scripts/venv-run.sh` does not run there (`:354-359`). [verified: those lines] anchors: G3
105. `review-ledger.sh:15` and `:21` tell the agent to ask the user to run `./install.sh` when a library beside the script fails to load. `reconcile-project-plugins.sh:18-20` falls back to the unresolved `$0` when `readlink -f` fails. [verified: those lines] anchors: row57
106. [engineer-verified: "Proceed anyway"] This plan goes ahead at its restated `Projected diff:` of about 9,400 changed lines without a split. The engineer chose this option when asked whether to proceed at about 9,400 or split now. The question's figures were this plan's estimate as the session relayed it, and the option's description was the session's. anchors: row91
107. [engineer-verified: "Edit that file, update plan (Recommended)"] `evals/measure_plan_architect_cells.py` joins this plan's Critical files, under PR 1. anchors: root
108. `evals/measure_plan_architect_cells.py`, which the default branch gained in #1785, imports `WRITE_TOOL_NAMES` from `replay_bench.checks` (`:23`) and tests membership in it (`:269`). Apart from that eval, only `checks.py` and `smoke.py` read either deleted name. At `83b5f6f37`, the tuple at `checks.py:85` takes its fourth name from `:83`, `"NotebookEdit"`, so it holds the four names `corpus.CODE_WRITE_TOOLS` holds. [verified: `git grep -n -w -e WRITE_TOOL_NAMES -e _WRITE_TOOL_NAMES 83b5f6f37`, the whole tree at `origin/main`'s tip; `git log --diff-filter=A` on the eval; `checks.py:83-85` at `83b5f6f37`; `corpus.py:322`] anchors: row7
109. `select-tests.py` follows imports only from a changed test file or test support module (`_named_tests.py:360-370`). A changed source with no `TEST_OVERRIDES` entry selects the tests its name matches (`:353`), plus those of any `ADDED_TESTS` pattern it matches (`:354-356`). Neither table names an `evals/` path (`:76-220`), so a change to `checks.py` selects the five `test_replay_bench_checks*.py` files by the package prefix (`:16`) and not `evals/test_measure_plan_architect_cells.py`. With the eval in the diff, its own name selects that test. [verified: `_named_tests.py:16`, `:76-220`, `:250-283`, `:336-372`; `git ls-files 'evals/test_replay_bench_checks*'`] anchors: row108
110. [engineer-verified: "Add it to PR 4 (Recommended)"] `claude/.claude/hooks/tests/test_lib_gate_diff_base.py` joins this plan's Critical files, under PR 4. anchors: root
111. [engineer-verified: "Keep it in PR 4 (Recommended)"] The second edit in `claude/.claude/hooks/tests/test_require_plan_review.py`, which replaces `test_status_2_deny_message_names_undetermined_base`'s inline copy of the conflicted-merge builder with a call to the shared helper, stays in this plan's scope, under PR 4. This answered the session's question whether that edit stays in PR 4's scope. anchors: root
112. At `fa57663c`, `test_status_2_deny_message_names_undetermined_base` (`test_require_plan_review.py:2561-2573`) runs every step of `_build_conflicted_merge_via_origin` (`_lib_sh_helpers.py` in this branch's working tree). It checks `MERGE_HEAD` under `.git`, where the helper checks it under `absolute_git_dir`. `test_merge_trusted_via_origin_default_branch` (`test_lib_gate_diff_base.py:268-278`) runs the helper's steps up to and including that check. `_lib_gate_diff_base` reads no index or working-tree file. It tests for files in the git dir (`_lib.sh:1668-1696`) and reads `MERGE_HEAD` there (`:1741-1750`). For a merge, it prints the tree `git merge-tree --write-tree` computes from `HEAD` and that OID (`:1766`). Staging a resolution leaves `MERGE_HEAD` in place: `test_lib_reviewer_round_state.py:440-450` reads it through the shared `_merge_tree_base` (`_lib_sh_helpers.py`) after the builder returns. [verified: those lines; the `_build_conflicted_merge_via_origin` and `_merge_tree_base` definitions] anchors: row14, row110, row111
113. [engineer-verified: "Yes, add it (Recommended)"] `claude/.claude/tests/helpers.py` joins this plan's Critical files, under PR 5. anchors: root — superseded by row119: that `helpers.py` is among PR 5's Critical files
114. [engineer-verified: "Yes, convert them (Recommended)"] `claude/.claude/scripts/tests/test_transcript_scope.py` joins this plan's Critical files, under PR 5. anchors: root
115. [engineer-verified: "Yes, convert them (Recommended)"] `claude/.claude/scripts/tests/test_transcript_skill_invocation.py` joins this plan's Critical files, under PR 5. anchors: root
116. [engineer-verified: "Convert them in PR 5 (Recommended)"] PR 5 converts the six inline copies of the shared git-worktree test stub in `test_transcript_scope.py` and `test_transcript_skill_invocation.py` that differ only in directory, top-level path or worktree count. This answered the session's question, which said the approved plan keeps differing copies. anchors: root
117. Row 116's six copies are in these tests:
    - `test_transcript_scope.py`: `test_cwd_inside_worktree_subdirectory_resolves_successfully`, `test_fails_closed_when_cwd_repo_root_diverges_from_worktree_list`, `test_cwd_outside_worktrees_is_rejected_by_containment_check`, `test_cwd_under_non_first_worktree_is_accepted_and_returns_all_slugs` and `test_returns_the_porcelain_paths_in_order_unslugged`.
    - `test_transcript_skill_invocation.py`: `test_multiple_worktrees_all_in_scope`.

    `stub_git_worktree_listing` is stricter than they are in two ways. It matches the whole listing command, where each copy matches the first three words. It also fails on any other command, where the copy in `test_returns_the_porcelain_paths_in_order_unslugged` answers it. Neither changes a result, because `scope.py` runs exactly the two commands the stub answers. The two files' other inline stubs answer every command alike or make a git call fail. [verified: `helpers.py:3917-3927`; `scope.py:124-127`, `:176-179`, its only `subprocess.run` calls; each `subprocess.run` stub in the two test files] anchors: row116
118. Row 15's four files hold forty stubs that spell out the porcelain, 37 of them in `test_transcript_cost.py`. Five more build a one-worktree listing with `worktree_porcelain`, three in `test_transcript_scope.py` and two in `test_transcript_skill_invocation.py` (rows 114 and 115). [verified: `git grep -c "HEAD 0000"` over the four files at `2edf1557` and `ae122c57`; the `git rev-parse --show-toplevel` assert after each of the 37; the five stubs at `ae122c57`] anchors: row15
119. [engineer-verified: "Yes, do that (Recommended)"] PR 5 keeps its new test helper without the unused branch argument. `claude/.claude/tests/helpers.py` returns to its original text and leaves PR 5's Critical files. The helper's two tests become one, and this plan is updated to match. This answered the session's question, which listed those changes as the architect's recommendation. anchors: root
120. The code under test reads only the `worktree ` lines of the listing, so the branch a stub lists changes no result. [verified: `scope.py:141-144`; a grep of `claude/.claude/scripts/transcript_analysis/` for `porcelain`, which finds only the call at `scope.py:125`] anchors: row15, row118
121. [engineer-verified: "Yes, include both (Recommended)"] `claude/.claude/scripts/tests/test_transcript_read_scope.py` and `claude/.claude/scripts/tests/test_transcript_analysis_multi_root_scope.py` join this plan's Critical files, under PR 6. anchors: root
122. Row 121's two files hold six more copies of row 55's groups, each with the same fields and defaults as its group:
    - five fields: `_read_scope_args`, which lists `since` last (`test_transcript_read_scope.py:34`), and two unnamed lambdas (`test_transcript_analysis_multi_root_scope.py:117` and `:140`);
    - projects, this_repo and extra_config_dirs: one unnamed lambda (`:137`);
    - four fields, without since: two unnamed lambdas (`:133` and `:135`).

    The five lambdas are entries of the `_UNCONDITIONAL_HEADER_CASES` table. [verified: those lines at `ece1e0e2`] anchors: row55, row121
123. [engineer-verified: "Yes, add to PR 6 (Recommended)"] PR 6 replaces the 14 inline copies of `_branch_args()`, and `claude/.claude/scripts/tests/test_transcript_buckets.py`, `claude/.claude/scripts/tests/test_transcript_duration.py` and `claude/.claude/scripts/tests/test_transcript_scope.py` join this plan's Critical files, under PR 6. This answered the session's question, which gave the number of copies in each of these files and in `test_transcript_analysis_multi_root_scope.py`, which row 121 already lists. anchors: root
124. `_branch_args` (`_session_signal_helpers.py:9-13`) fills `projects`, `this_repo` and `branches`, and takes overrides. Fourteen sites build the same three fields with its defaults inline:
    - eight in `test_transcript_buckets.py` (`:17`, `:36`, `:52`, `:69`, `:88`, `:111`, `:131`, `:157`), which already imports it;
    - three entries of the `_UNCONDITIONAL_HEADER_CASES` table (`test_transcript_analysis_multi_root_scope.py:94`, `:98`, `:100`);
    - two in `test_transcript_duration.py` (`:46`, `:71`);
    - one in `test_transcript_scope.py` (`:385`).

    Each site runs `buckets`, `struggle` or `duration`, which are session-signal commands. [verified: those lines at `ece1e0e2`; a `git grep` there for the exact construction, which finds these 14] anchors: row121, row123
125. [engineer-verified: "Yes, finish the group (Recommended)"] PR 6 also converts the 11 inline copies of `_branch_args()` that pass one value other than its default, and the docstring in `claude/.claude/scripts/tests/_session_signal_helpers.py` drops its list of user files. That file, `claude/.claude/scripts/tests/test_transcript_struggle.py`, `claude/.claude/scripts/tests/test_transcript_friction_count.py` and `claude/.claude/scripts/tests/test_transcript_analysis_branch_attribution.py` join this plan's Critical files, under PR 6. This answered the session's question, which named these four files, gave the number of copies and called the list stale. anchors: root
126. Row 125's 11 sites set `_branch_args`'s three fields inline and change one value:
    - `branches`, at nine sites: five in `test_transcript_struggle.py` (`:27`, `:54`, `:74`, `:92`, `:122`), and one each in `test_transcript_buckets.py` (`:29`), `test_transcript_friction_count.py` (`:350`), `test_transcript_analysis_branch_attribution.py` (`:228`) and the `fail-seq` entry of `_UNCONDITIONAL_HEADER_CASES` (`test_transcript_analysis_multi_root_scope.py:96`);
    - `this_repo`, at two: `test_transcript_scope.py:381` and `:473`.

    Each site runs `buckets`, `fail-seq` or `struggle`, which are session-signal commands. Six other inline constructions set the three fields and more: `test_transcript_scope.py:662`, `test_transcript_analysis_multi_root_scope.py:103` and `:107`, `test_transcript_analysis_branch_attribution.py:250`, and `test_transcript_pr_link.py:43` and `:66`. The docstring's list (`_session_signal_helpers.py:1-4`) omits `test_transcript_analysis_listing_scope.py`, which imports `_branch_args` (`:41`). `docs/transcript-analysis-architecture.md:1349-1352` also describes the module, and what it says stays true, so it needs no edit. [verified: those lines at `ece1e0e2`; a `git grep` there for `"branches":` and `branches=` over the test tree] anchors: row124, row125

**Mechanisms.**
- M1. PR 1 takes the `replay_bench` copy as a second commit. It is the fact PR 1 defines once, and the separate commit keeps the hint change reviewable on its own. `checks.py` makes its own guarded insert rather than relying on `runner`'s, and `measure_plan_architect_cells.py` makes its own rather than relying on `checks.py`'s. Set aside: keeping `WRITE_TOOL_NAMES` in `checks.py` as an alias of `corpus.CODE_WRITE_TOOLS` for that eval. The engineer chose to edit the eval (row107), and an alias kept for that one reader is the narrowly-scoped label that `claude/.claude/CLAUDE.md` § "Engineering Judgment" pushes up to the canonical name. anchors: row7, row8, row9, row60, row107, row108.
- M2. One 15-name tuple in `redaction.py`, with the 12-name set derived from it. Set aside:
  - A new module for the list would need its own test file and two moved tests, while `redaction` already documents the subset and is checked against git.
  - Asking git at run time adds a subprocess and a failure path to every caller, while the subset test already fails when git adds a name.

  anchors: row10, row11, G2.
- M3. A predicate in `corpus.py`, not a named constant for the subtype: with a constant, each site would still spell the two-field test. anchors: row4, row12, row13.
- M4. The merge builders live in `_lib_sh_helpers.py`, the hooks tree's module, not in `helpers.py`, whose ceiling row says one tree's helpers go in that tree's own module. The `absolute_git_dir` form wins because it holds in a linked worktree. anchors: row4, row14, row77.
- M5. A plain helper that takes the worktree path, not a fixture, since the path varies per test. It takes no branch name, which no test's result depends on. Copies identical apart from the branch move to it. Copies that differ only in an argument `stub_git_worktree_listing` takes call that shared stub directly, so a successful listing and top-level query is answered in one place. No assertion a test makes on its result changes. anchors: row4, row15, row116, row117, row119, row120.
- M6. The library owns the listing-failure fact. `die` stays in both scripts because no library can report its own failure to load, so the only code both reach before their libraries is their own (row18). No named exception covers that, and the engineer accepted the departure from the shared `die` the session described (row 62). anchors: row3, row17, row18, row41, row62, row76.
- M7. `direnv_probe` goes to `_direnv-lib.sh`, by the first placement rule in `.claude/rules/bash-unit-test-seams.md`. The other three tests read through `declare -f`, which needs no new seam. Deleting the migrate tripwire is set aside: the behavioral tests at `test_migrate_legacy_config.py:650` and `:725` cover only the inputs they pass. One shared `declare -f` helper, which discards load output, serves every test that only reads a body. anchors: row3, row19, row20, row21, row48.
- M8. A closed rule per file rather than a judgment per file, so every omitted flag names the construct that needs it. The library case keeps the reason `install.sh` and `_stow_migration_lib.sh` already state (row70). Adding the flags to `install.sh` would change how libraries written for a caller without them run. No test executes that line (row23). Each single-value read takes the rule's own `IFS= read -r` form, which changes only a value with leading or trailing whitespace. Two reads keep their stripping, each over a plugin id: `install.sh:832` decides whether a credential warning prints (row80), and `register-marketplace.sh:133` feeds an install under `set -e` whose handling of a padded id is unchecked (row99). anchors: row3, row22, row23, row38, row51, row70, row80, row97, row98, row99, row100.
- M9. A pointer replaces the restated text in the file that does not own the fact. A test pin is not a named exception. The `## Scratch execution` copies stay because an agent body loads alone and cannot follow a pointer, which the second named exception covers, while a README reader can follow a link. anchors: row3, row24, row49, row79.
- M10. Shellcheck's reports locate the sites. An operator-aware script writes the proven conversions and the helper calls as one commit, and the agent settles the rest in a later one, so a reviewer checks the script's commit by re-running it. Set aside:
  - A `sed` or regex rewrite cannot tell code from strings and heredocs, misses tests that span lines, and cannot classify operators (row26, G1).
  - Shellcheck's own `-f diff` fix rewrites a glob right side and an integer comparison as they stand (row81), so it can locate sites but not decide them.
  - Shfmt's syntax tree would classify operators, but only CI installs shfmt, and installing it here needs the engineer's confirmation (row46).
  - One PR for every left site, ahead of the families, would bump each touched plugin twice and split a file's conversion across two PRs (row30).
  - A script kept outside the repository can be neither re-run by a reviewer nor found by a later dispatch.

  anchors: row1, row25, row26, row30, row35, row46, row69, row72, row81, row82, row92, row95, row102, row103, row104, G3.
- M11. An integer comparison makes the decision `[` made for every input, because `[[` evaluates both operands as arithmetic (G1, row42). The guarantee covers the converted test alone. Arithmetic beside it, such as `statusline-command.sh:59`, evaluates its operands as before.
  - It converts as it stands when each operand is proven decimal. The script decides that from the operand's text and the code line above the test, with no path analysis:
    - a decimal literal of at most 18 digits with no leading zero, `$#`, `$?`, `${#...}` or `$((...))`;
    - a name whose nearest code line above the test holds only a plain or `local` assignment of one of those forms to it.
  - The name rule holds only when neither line continues another command. The line above the assignment ends in no `\`, `|`, `&&` or `||`, and the test starts its own line, alone or after `if` or `!`. A test after `elif`, `while` or `until`, or in a function defined on its line, is unproven, as is a name set in any other way. Proving less costs only a helper call where `[[` would have served, because the helper keeps `[`'s decision for every input.
  - Every other integer comparison calls `_integer_test LEFT OP RIGHT` where it ran `[`. The helper returns 2 when it gets other than three arguments or OP is not one of the six integer operators. Otherwise a `case` on OP runs `[` with that operator written out on LEFT and RIGHT, one arm per operator, and leaves stderr alone. One function-level `# shellcheck disable=SC2292` with a one-line reason covers its six tests (row94).
  - Bash reads three arguments whose second is a binary operator as that binary test, whatever the first holds (row73). So the helper returns 0, 1 or 2 exactly as `[` does, and evaluates no operand as an expression (row34).
  - A `!`, `&&`, `||` or `if` outside the brackets stays as it is, and so does every redirection, `2>/dev/null` included. Bash's message for a non-integer operand then names the helper's line instead of the caller's.
  - A `!` inside the brackets becomes the complementary operator instead: `-eq` and `-ne`, `-lt` and `-ge`, `-gt` and `-le`. `[` returns 2 for a non-integer whatever that `!` says, and a `!` before the call would turn the 2 into 0 (row42).
  - A test that joins such a comparison to others first calls `_integer_test X -eq X` for each such operand, joined by `&&`, which returns 0 exactly when `[` accepts X. A `[` test that joins such a comparison with `-a`, `-o`, `!` or `\( \)` returns 2 as a whole when any such operand is not an integer, even where `-o` would otherwise decide it (row42). Then the conversion runs the original expression:
    - each comparison becomes a helper call;
    - `-a` and `-o` become `&&` and `||`;
    - `{ ...; }` keeps `[`'s grouping, in which `-a` binds tighter than `-o`.
  - `_bash_version_meets_floor` runs at the floor check, before anything below it is defined, so nothing above a floor check calls the helper. Its integer tests keep `[`, so its decision cannot change (row75). They carry the helper's suppression and reason, identical in all five copies.
  - The helper's test compares its status with `[`'s own, run by bash:
    - for each of the six operators, over each kind of value row42 lists;
    - with each value in the left operand, the right and both;
    - at both ends of the 64-bit range;
    - for an operator outside the six and for a call with other than three arguments, each of which returns 2;
    - with nothing on stdout, and a message on stderr exactly when `[` prints one.
  - No site the script writes gets a test of its own (row92). Its decision rests on the helper's test, the script's fixture tests and V6.
  - Each integer comparison the implementing agent settles by hand gets tests whose inputs give status 0, 1 and 2, one of them with equal operands, each checking what the site does. Where a guard on every path keeps a non-integer from the test, the status-2 test drives the guard with one and checks the site's outcome instead. An existing test counts only when it asserts that outcome for that input, and the PR description names it.
  - Set aside:
    - A `^[0-9]+$` check before `[[`, or a `10#` prefix, rejects the blanks and signs `[` accepts, and `[[` wraps a value past the 64-bit range (row42).
    - `(( ))` evaluates operands as `[[` does (G1).
    - A grammar written into the helper would have to copy bash's integer parsing byte for byte, where running `[` matches it by construction.
    - A reasoned suppression at each unproven site, in place of the helper's one, states one reason at every site, and the engineer kept the helper in scope (row65).
    - Proving names by path analysis: a script with no bash parser cannot do it soundly, and a wrong proof would ship a changed decision that no site test covers (row92).
    - A helper body of `test "$1" "$2" "$3"`: it passes the lint only because the check does not report the `test` builtin (row94), so its exemption would carry no stated reason.

  anchors: row27, row34, row35, row36, row42, row43, row65, row73, row75, row92, row94, G1.
- M12. `_integer_test` lives in `_config.sh` below its floor check, beside `_python_version_meets_floor`, and lands in S1 with its first callers. `_config.sh` reaches further than `_lib.sh`, since `install.sh` sources it alone (row44).
  - A plugin's `_lib.sh` carries a copy, below its floor check, exactly when a file of that plugin calls the helper. A test in `test_bash_floor.py`, beside `TestCopyParity`, finds the copies with `declare -F`, without assuming every plugin has one. It compares each with `_config.sh`'s by `declare -f`, as `TestCopyParity` does for the floor predicate.
  - A test in `test_shell_dialect.py`, over its list of shipped shell files, fails when a file calls the helper but neither it nor a file it sources, followed through its source lines, defines it. It also fails when a call sits above the line that provides the definition, such as above a hook's `_lib.sh` bootstrap.
  - An unresolved call returns 127, which an `if` or `||` reads as false. The callee scan at `test_require_skill_review.py:1837` matches only `_lib_` names, so it cannot catch one.
  - The resolution test has controls: its scanned set is non-empty and holds a known caller. Seeded files show that a call with no definition fails, a call below a source line that defines the helper passes, and a call above that line fails. Its docstring names the gap it leaves: a source line whose path it cannot resolve, such as one built from a variable.
  - A file that sources neither library and needs the helper sources `_config.sh` from its own directory, resolved as `reconcile-project-plugins.sh:18-22` resolves it. A script then exits non-zero when that fails. A library returns 1 instead, and its test checks that.
  - The S PR that makes a script newly source `_config.sh` adds that script's case to `TestCallersStopWhenConfigShFails` (row75). The PR description and changelog entry name each such file.
  - `statusline-command.sh` sources nothing (row68). Sourcing `_config.sh` would stop it below the floor with the floor text on stderr and nothing on stdout, where the statusline draws (row71). Its operands are proven inside the file instead, as **S1 to S4.** gives.
  - S1 keeps every `declare -f` parity pair in one PR, along with any other file a `declare -f` test pairs with `_lib.sh` or `_config.sh`, and gives each plugin whose file changes a patch bump.
  - S4 converts every report left anywhere, then enables the check. Set aside:
    - A ratchet in `test_shellcheck.py`: until S4 it would pass that test a flag the `.shellcheckrc` header says it never passes (row47).
    - A `# shellcheck enable=require-double-brackets` line in each file as its S PR converts it: S4's sweep already converts what lands meanwhile, and the line would be added to and later removed from every file S1 to S3 convert.

  anchors: row28, row29, row30, row31, row32, row44, row45, row47, row68, row71, row75, row94, row95, G3.
- M13. One `code-writer` dispatch per PR, every commit of an S PR included. No PR splits further: each shell PR's sites share one conversion script and one rule set, and each Python PR's files share one fact or one rule. anchors: row60.
- M14. Each group of identical builders keeps one definition in `scripts/tests/conftest.py`, the home `.claude/rules/transcript-analysis-tests.md` gives a helper several families share, and each named copy becomes an alias of its group's builder. Set aside: a new shared module, which that rule makes no place for, and renaming every caller, over a hundred lines, when each alias's import line already names the shared builder. `_branch_args` stays in `_session_signal_helpers.py`, the home that rule gives one family's helpers, because every copy it replaces runs a command of that family (rows 124 and 126). Moving it to `conftest.py` is set aside, since that file is already over the line limit. anchors: row4, row38, row55, row122, row123, row124, row125, row126.
- M15. One module holds the three shared helpers, imported by name so the tests' replacement of `_run` still works. `_line` stays per script because each checks its own key set. Set aside: the third named exception covers a small duplicated value, not functions whose docstrings state a contract. anchors: row38, row53, row72.
- M16. A suppression goes where its cause goes, and otherwise names its alternative. An insert of a directory pytest's path already holds has no cause. Set aside: a per-file ignore in `pyproject.toml` hides every later E402 in the file, since its scope is the whole file (`pyproject.toml:11-12`). Dropping the `claude/.claude` inserts would leave those files unlike their siblings, which state why they keep theirs. anchors: row38, row56.
- M17. The sanitizer moves to `_lib.sh`, which both callers already source, and both callers write one audit-log shape, so one definition keeps their fields equal. Unlike `die` (M6), it has a home both callers reach, and the move only raises `_lib.sh`'s row in the size table. Set aside: leaving the pair because it has only two sites. `claude/.claude/CLAUDE.md` § "Engineering Judgment" counts duplication a defect absent a named exception, and none of its three covers a two-site function. anchors: row38, row52.
- M18. Each program with control flow moves into a Python file with its own tests, as the rule prescribes. The script finds it from its own resolved path, so a per-file stow layout links nothing new. Running it with `python3 -I` keeps the program's own directory, `PYTHON*` variables such as a project's `PYTHONPATH`, and the user site directory off its import path (row74, row96). Set aside: rewriting the programs in `jq`, which can parse the JSON and compare version arrays. A rewrite changes each program's parse and failure behavior, which would then need its own proof, where a move keeps each program as it is. anchors: row38, row57, row72, row74, row96, row105.
- M19. Row 61's test, read as what a stow consumer or plugin user gets, gives an entry to a PR that changes a result they see or a version they update to. A PR that only restructures shipped code adds none, as #1730 and #1518 added none (row78). Nor does one that changes only tests, evals or prose (row 63). Set aside: judging by whether a PR touches a shipped path, which would add entries to eight restructuring PRs no consumer can tell apart from their base. anchors: row40, row61, row63, row64, row78, row93.

## Critical files

Verification commands V1 to V6 are defined under Verification.
- Every PR whose diff changes an over-limit file's length updates that file's row in `code-file-size-exceptions.toml` (row 33). Each PR below names the table where that applies.
- A PR whose diff reaches 400 changed lines stops at `require-diff-size-prompt.sh` until the engineer answers (row 58). By their projections S1 to S4 and PRs 5 and 12 will, and PRs 4 and 13 come close. `code-writer` does not commit (`claude/.claude/agents/code-writer.md:40`), so the stop reaches the session at that PR's commit, and the session asks the engineer then.
- A check or pin outside a PR's list that its change trips goes to the session, because that file is not in Critical files.

**PR 1, this branch.** Guidance: `claude/.claude/CLAUDE.md` § "Engineering Judgment", single source of truth. Dispatch: one `code-writer` for the second commit. Verify: V1, V2.
- Committed in `ca5c2e1c2`: `claude/.claude/scripts/transcript_analysis/corpus.py`, `claude/.claude/scripts/transcript_analysis/audit_routing.py`, `claude/.claude/scripts/transcript_analysis/read_cost.py`, `claude/.claude/scripts/transcript_analysis/reviewer_yield.py`, `claude/.claude/scripts/token-analyzer.py`, `claude/.claude/scripts/tests/test_transcript_reviewer_yield.py`, `evals/review_bench/mine_review_rounds.py`.
- Second commit: `evals/replay_bench/checks.py`, `evals/replay_bench/smoke.py`, `evals/test_replay_bench_smoke.py`, `evals/measure_plan_architect_cells.py`. Reuse the guarded insert in `evals/review_bench/mine_review_rounds.py:24-32`.

**PR 2.** Guidance: single source of truth. Dispatch: one `code-writer`. Verify: V1, V2.
- `claude/.claude/scripts/transcript_analysis/redaction.py`, `claude/.claude/scripts/transcript_analysis/gh_cli.py`.
- `claude/.claude/scripts/tests/_period_cost_helpers.py`, `claude/.claude/scripts/tests/test_transcript_gh_cli.py`, `claude/.claude/scripts/tests/test_transcript_redaction.py`.
- `evals/measure_subagent_model_resolution.py`, `evals/measure_main_session_rule_adherence.py`, `evals/test_measure_main_session_rule_adherence.py`.
- `code-file-size-exceptions.toml`: the rows for `test_transcript_gh_cli.py` and the three eval files.

**PR 3.** Guidance: single source of truth; `code-review/SKILL.md` item 9a; `.claude/rules/transcript-analysis-tests.md` for the test's file. Dispatch: one `code-writer`. Verify: V1, V2.
- `claude/.claude/scripts/transcript_analysis/corpus.py`, `cache_efficiency.py`, `context_composition.py`, `read_cost.py`, `read_scope.py`, `skill_reinjection.py`, all under `claude/.claude/scripts/transcript_analysis/`.
- `evals/measure_skill_reinjection.py`.
- `claude/.claude/scripts/tests/test_transcript_corpus.py`, `claude/.claude/scripts/tests/test_transcript_context_composition.py`, `claude/.claude/scripts/tests/_compaction_context_helpers.py`. Reuse `_compact_boundary_rec` (`conftest.py:933-934`).
- `code-file-size-exceptions.toml`, where a listed file's length changes.

**PR 4.** Guidance: the test-helper clause of the single-source-of-truth bullet; `code-review/SKILL.md` item 9's test-code carve-out; `test-conventions/SKILL.md` § "6. Test data". Dispatch: one `code-writer`. Verify: V1, V2.
- `claude/.claude/hooks/tests/_lib_sh_helpers.py`.
- `claude/.claude/hooks/tests/test_require_code_review.py`, `claude/.claude/hooks/tests/test_lib_reviewer_round_state.py`, `claude/.claude/hooks/tests/test_marker_script.py`, `claude/.claude/hooks/tests/test_require_skill_review.py`, `claude/.claude/hooks/tests/test_require_plan_review.py`, `claude/.claude/hooks/tests/test_lib_gate_diff_base.py`.
- `code-file-size-exceptions.toml`: the rows for `test_marker_script.py`, `test_require_code_review.py`, `test_require_skill_review.py` and `test_require_plan_review.py`, and any other listed file whose length changes.
- Reuse `absolute_git_dir`, `bare_remote_with_default_branch` and `push_conflicting_edit_to_origin` from `claude/.claude/tests/helpers.py`.

**PR 5.** Guidance: as PR 4, plus `.claude/rules/transcript-analysis-tests.md`, under which a helper several families share goes in `conftest.py`. Dispatch: one `code-writer`. Verify: V1, V2.
- `claude/.claude/scripts/tests/conftest.py`, `claude/.claude/scripts/tests/test_transcript_shared_fixtures.py`.
- `claude/.claude/scripts/tests/test_transcript_cost.py`, `claude/.claude/scripts/tests/test_transcript_cli.py`, `claude/.claude/scripts/tests/test_transcript_pr_cost.py`, `claude/.claude/scripts/tests/test_transcript_analysis_multi_root_scope.py`, `claude/.claude/scripts/tests/test_transcript_scope.py`, `claude/.claude/scripts/tests/test_transcript_skill_invocation.py`.
- `code-file-size-exceptions.toml`: the rows for `conftest.py`, `test_transcript_cost.py` and `test_transcript_pr_cost.py`.
- Reuse `stub_git_worktree_listing` and `worktree_porcelain` from `claude/.claude/tests/helpers.py`, which this PR does not edit (row119).

**PR 6.** Guidance: the test-helper clause of the single-source-of-truth bullet; `.claude/rules/transcript-analysis-tests.md`, under which a helper several families share goes in `conftest.py`; the `durable-text` skill for the docstring. Dispatch: one `code-writer`. Verify: V1, V2.
- `claude/.claude/scripts/tests/conftest.py`, `claude/.claude/scripts/tests/test_transcript_shared_fixtures.py`.
- `claude/.claude/scripts/tests/_cache_efficiency_helpers.py`, `claude/.claude/scripts/tests/_audit_routing_helpers.py`, `claude/.claude/scripts/tests/_turn_shape_helpers.py`.
- `claude/.claude/scripts/tests/test_transcript_context_composition.py`, `claude/.claude/scripts/tests/test_transcript_plan_boundary.py`, `claude/.claude/scripts/tests/test_transcript_instrument_authoring.py`, `claude/.claude/scripts/tests/test_transcript_edit_format.py`.
- `claude/.claude/scripts/tests/test_transcript_read_scope.py`, `claude/.claude/scripts/tests/test_transcript_analysis_multi_root_scope.py`.
- `claude/.claude/scripts/tests/test_transcript_buckets.py`, `claude/.claude/scripts/tests/test_transcript_duration.py`, `claude/.claude/scripts/tests/test_transcript_scope.py`, `claude/.claude/scripts/tests/test_transcript_struggle.py`, `claude/.claude/scripts/tests/test_transcript_friction_count.py`, `claude/.claude/scripts/tests/test_transcript_analysis_branch_attribution.py`. Reuse `_branch_args` from `claude/.claude/scripts/tests/_session_signal_helpers.py`.
- `claude/.claude/scripts/tests/_session_signal_helpers.py`, its module docstring only.
- `code-file-size-exceptions.toml`: the row for `conftest.py`, and any listed test file whose length changes.

**PR 7.** Guidance: single source of truth. Dispatch: one `code-writer`. Verify: V1, V2.
- New: `claude/.claude/scripts/_preflight_common.py`, `claude/.claude/scripts/tests/test__preflight_common.py`.
- `claude/.claude/scripts/plan-shape.py`, `claude/.claude/scripts/pr-create-preflight.py`, `claude/.claude/scripts/plan-push-preflight.py`.
- `claude/.claude/scripts/tests/test_plan_push_preflight.py`.
- `claude/.claude/scripts/_named_tests.py`: the `_preflight_common.py` entry.
- `code-file-size-exceptions.toml`, where a listed file's length changes.
- Reuse the `spec_from_file_location` loader in the scripts' tests, and `test__config_dir.py`'s naming for an underscore module's test file.

**PR 8.** Guidance: `claude/.claude/CLAUDE.md` § "Engineering Judgment", inline lint suppressions. Dispatch: one `code-writer`. Verify: V1, V2.
- `claude/.claude/hooks/tests/test_config_lib.py`, `claude/.claude/hooks/tests/test_doc_counts.py`, `claude/.claude/hooks/tests/_cursor_identity_fixtures.py`.
- `claude/.claude/scripts/tests/test__config_dir.py`, `claude/.claude/scripts/tests/test_config_parser_parity.py`, `claude/.claude/scripts/tests/test_config_py.py`, `claude/.claude/scripts/tests/test_config_set.py`, `claude/.claude/scripts/tests/test_migrate_legacy_config.py`.
- `claude/.claude/scripts/tests/test_cursor_adapter_install_session_start.py`, `claude/.claude/scripts/tests/test_cursor_adapter_scripts_env_scrub.py`.
- `evals/run_skill_evals.py`.
- `code-file-size-exceptions.toml`, where a listed file's length changes.
- Reuse the reasons at `claude/.claude/scripts/tests/test_review_ledger_lib.py:39-40` and `evals/review_bench/mine_review_rounds.py:27-28`.

**PR 9.** Guidance: single source of truth; `.claude/rules/bash-unit-test-seams.md`; `claude/.claude/rules/shell-script-conventions.md`. Dispatch: one `code-writer`. Verify: V1, V3, V4.
- `claude/.claude/scripts/_worktree-lib.sh`, `claude/.claude/scripts/import-peer-worktrees.sh`, `claude/.claude/scripts/worktree-ensure.sh`, `claude/.claude/scripts/worktree-removal-status.sh`.
- `claude/.claude/scripts/tests/test_worktree_lib.py`. Reuse its `_run_bash` and repo builders.
- `claude/.claude/scripts/tests/test_import_peer_worktrees.py`, `claude/.claude/scripts/tests/test_worktree_removal_status.py`. Reuse `_git_shim_that_fails_on_subcommand` from `claude/.claude/scripts/tests/conftest.py`.
- `claude/.claude/hooks/_lib.sh`, `claude/.claude/hooks/bootstrap-project-plugins.sh`, `claude/.claude/scripts/reconcile-project-plugins.sh`.
- New: `claude/.claude/hooks/tests/test_lib_strip_control_chars.py`. Reuse `_run_lib_call` from `claude/.claude/hooks/tests/_lib_sh_helpers.py`.
- `code-file-size-exceptions.toml`: the rows for `_lib.sh` and `test_worktree_lib.py`.

**PR 10.** Guidance: `claude/.claude/rules/shell-script-conventions.md`, never regex-extract a function's source text; `.claude/rules/bash-unit-test-seams.md`; single source of truth for the payload paths and the `declare -f` harness. Dispatch: one `code-writer`. Verify: V1, V2, V3, V4, plus PR 10's check under Verification.
- `claude/.claude/scripts/_direnv-lib.sh`, `claude/.claude/scripts/ci-watch.sh`, `claude/.claude/scripts/tests/test_ci_watch.py`.
- `claude/.claude/tests/helpers.py`.
- `claude/.claude/hooks/tests/test_lib_skill_management_plugin_lib.py`, `claude/.claude/hooks/tests/test_lib.py`, `claude/.claude/hooks/tests/test_timeout_binary_lookup.py`, `claude/.claude/hooks/tests/test_require_skill_review.py`.
- `claude/.claude/scripts/tests/test_cursor_adapter_translate.py`, `claude/.claude/scripts/tests/test_migrate_legacy_config.py`.
- `code-file-size-exceptions.toml`: the rows for `helpers.py`, `test_ci_watch.py`, `test_cursor_adapter_translate.py`, `test_migrate_legacy_config.py` and `test_require_skill_review.py`.

**PR 11.** Guidance: `claude/.claude/rules/shell-script-conventions.md`, `set -euo pipefail` and `IFS= read -r`. Dispatch: one `code-writer`. Verify: V1 with `claude/.claude/hooks/tests/test_announce_branch_review_history.py` named, V3, V4, plus the per-flag lists and the per-read consumers in the PR description.
- `install.sh`, `claude/.claude/statusline-command.sh`.
- `claude/.claude/scripts/marker.sh`, `claude/.claude/scripts/review-ledger.sh`, `claude/.claude/scripts/config-get.sh`, `claude/.claude/scripts/claude-auto.sh`.
- `claude/.claude/hooks/require-worktree-for-git-writes.sh`.
- `claude/.claude/hooks/tests/test_require_worktree_for_git_writes.py`, `claude/.claude/hooks/tests/test_marker_script.py`.
- `code-file-size-exceptions.toml`: the rows for `install.sh`, `marker.sh`, `review-ledger.sh` and any other listed file, where a length changes.
- `CHANGELOG.md`.

**PR 12.** Guidance: `claude/.claude/rules/shell-script-conventions.md`, embedded Python. Dispatch: one `code-writer`. Verify: V1, V2, V3, V4.
- `claude/.claude/scripts/cleanup-merged-branches.sh`, `claude/.claude/scripts/cleanup-idle-open-pr-worktrees.sh`.
- New: one Python file beside each script, and one test file for each under `claude/.claude/scripts/tests/`, named for its module.
- `claude/.claude/scripts/tests/test_cleanup_merged_branches.py`, `claude/.claude/scripts/tests/test_cleanup_idle_open_pr_worktrees.py`.
- `claude/.claude/scripts/_named_tests.py`: an entry for each new module.
- `code-file-size-exceptions.toml`: the row for `cleanup-merged-branches.sh`, and any listed test file whose length changes.

**PR 13.** Guidance, dispatch and verification as PR 12.
- `claude/.claude/scripts/update-claude-config-plugins.sh`.
- New: one Python file beside it, and its test file under `claude/.claude/scripts/tests/`, named for its module.
- `claude/.claude/scripts/tests/test_update_claude_config_plugins.py`.
- `claude/.claude/scripts/_named_tests.py`: the new module's entry.
- `code-file-size-exceptions.toml`, where a listed file's length changes.

**PR 14.** Guidance: single source of truth, applied to prose; the `durable-text` skill. Dispatch: one `code-writer`. Verify: V1.
- `README.md`, `CONTRIBUTING.md`, `docs/transcript-analysis.md`.
- `claude/.claude/hooks/tests/test_doc_counts.py`.

**S1, PR 15.** Guidance: `claude/.claude/rules/shell-script-conventions.md`, `[[ ... ]]` over `[ ... ]`; `.claude/rules/shell-floor.md`; `plugin-semver` for the bumps. Dispatch: one `code-writer`, which also writes the conversion script and the helper. Verify: V1, V2 with the conversion script's path added, V3, V4, V5, V6, each with a baseline at the PR's base.
- `claude/.claude/hooks/_lib.sh`, `claude/.claude/hooks/_config.sh`.
- `plugins/lovable-cloud/hooks/_lib.sh`, `plugins/lovable-cloud/hooks/consume-migration-token.sh`, `plugins/lovable-cloud/hooks/validate-migration-filename.sh`, `plugins/lovable-cloud/lib/token-path.sh`, `plugins/lovable-cloud/scripts/new-migration`.
- `plugins/npm-semver/hooks/_lib.sh`, `plugins/npm-semver/hooks/require-npm-version-bump.sh`.
- `plugins/plugin-semver/hooks/_lib.sh`, `plugins/plugin-semver/hooks/require-plugin-version-bump.sh`.
- `plugins/skill-management/hooks/_lib.sh`, `plugins/skill-management/hooks/provision-validator-venv.sh`, `plugins/skill-management/hooks/require-skill-review.sh`.
- `plugins/lovable-cloud/.claude-plugin/plugin.json`, `plugins/npm-semver/.claude-plugin/plugin.json`, `plugins/plugin-semver/.claude-plugin/plugin.json`, `plugins/skill-management/.claude-plugin/plugin.json`.
- `claude/.claude/scripts/tests/test_find_consumed_continuity_file.py`: the `_lib.sh` pin at `:504`.
- New: the conversion script, a Python file under `scripts/dev/`, its test file under `claude/.claude/scripts/tests/` named for the script, and `claude/.claude/hooks/tests/test_config_integer_test.py` for the helper's status matrix.
- `claude/.claude/hooks/tests/test_shell_dialect.py`, for the resolution test, reusing its shipped-file list. `claude/.claude/hooks/tests/test_bash_floor.py`, for the copy-parity test, reusing `_bash_floor_copies.PLUGIN_LIBS` and PR 10's shared `declare -f` helper.
- `claude/.claude/tests/helpers.py` and `claude/.claude/hooks/tests/test_shellcheck.py`, for the move of `_require_shellcheck` and the three functions it calls.
- `claude/.claude/scripts/_named_tests.py`: `test_config_integer_test.py` and `test_shell_dialect.py` join the `_config.sh` entry. The four plugin `_lib.sh` entries already list `test_bash_floor.py`. The conversion script takes no entry, since its test file is name-matched and an entry would replace that match (row102).
- The test file of each file with a site the last commit settles, and each doc, comment or docstring file that quotes a converted test.
- `code-file-size-exceptions.toml`: the rows for `_lib.sh`, `_config.sh`, `helpers.py` and any other listed file, where a length changes. `plugins/skill-management/hooks/_lib.sh` is 969 lines with no row, so S1 adds its row if the helper's copy takes it past 1,000.
- `CHANGELOG.md`, with the one-line plugin-bump note (row93).

**S2, PR 16.** Guidance, dispatch and verification as S1, reusing its conversion script.
- Every file `scripts/list-shell-files.sh` lists under `claude/.claude/hooks/` except `_lib.sh` and `_config.sh`, 64 files today. Only a file with a `require-double-brackets` report changes.
- The test file of each file with a site the last commit settles, and each doc, comment or docstring file that quotes a converted test.
- `code-file-size-exceptions.toml`, where a listed file's length changes.

**S3, PR 17.** As S2.
- Every file `scripts/list-shell-files.sh` lists under `claude/.claude/scripts/`, 54 files today. Only a file with a report changes.
- `claude/.claude/scripts/tests/test_find_consumed_continuity_file.py`: the script pin at `:505`.
- `claude/.claude/hooks/tests/test_bash_floor.py`, for the stop case of each script S3 newly makes source `_config.sh` (M12).
- The test file of each file with a site the last commit settles, and each doc, comment or docstring file that quotes a converted test.
- `code-file-size-exceptions.toml`: rows such as `cleanup-merged-branches.sh`, `marker.sh`, `relocate-claude-config.sh` and `review-ledger.sh`, where a length changes.
- `CHANGELOG.md`, only when a file S3 changes newly sources `_config.sh` (M12).

**S4, PR 18.** As S2, last in the series.
- Every file `scripts/list-shell-files.sh` lists that still holds a report, in any family. Today that includes `install.sh`, `install-dev.sh`, `claude/.claude/statusline-command.sh` and `scripts/list-shell-files.sh`.
- A plugin's `.claude-plugin/plugin.json`, with its patch bump, if one of that plugin's files changes.
- `.shellcheckrc`, `claude/.claude/hooks/tests/test_shellcheck.py`.
- `claude/.claude/rules/shell-script-conventions.md`, its `[[ ... ]]` bullet.
- The conversion script under `scripts/dev/` and its test file, deleted.
- `claude/.claude/tests/test_statusline_command.py`, for the statusline's checks.
- `claude/.claude/hooks/tests/test_bash_floor.py`, for the stop case of each script S4 newly makes source `_config.sh` (M12).
- The test file of each file with a site the last commit settles, and each doc, comment or docstring file that quotes a converted test or names single-bracket tests as current code, `docs/hooks.md` included.
- `code-file-size-exceptions.toml`: the `install.sh` row and any other listed file's, where a length changes.
- `CHANGELOG.md`, with the S4 entry the Approach gives.

Projected diff: about 9,400 changed lines. By PR: PR 1 ~57, PR 2 ~75, PR 3 ~40, PR 4 ~330, PR 5 ~550, PR 6 ~270, PR 7 ~130, PR 8 ~40, PR 9 ~125, PR 10 ~250, PR 11 ~45, PR 12 ~435, PR 13 ~345, PR 14 ~45, S1 ~2,355, S2 ~1,700, S3 ~1,900, S4 ~1,050. The total is the one row106 accepts. It counts PR 5 at about 340, the projection before rows 114 to 116 added copies, and PR 6 at about 150, the projection before rows 121, 123 and 125 did. The figures for PR 11, S1, S3 and S4 include their changelog lines. The S figures count two changed lines for each line row 25 counts, plus the tests of hand-settled sites and the prose edits. S1 also counts about 540 lines for the helper, its plugin copies, the helper's status matrix, the parity and resolution tests, and the move of `_require_shellcheck` with the three functions it calls. S1 and S4 each count about 570 lines for the conversion script and its tests, which S1 adds and S4 deletes. That size is the largest unknown: each 100 lines more there adds about 200 to the series.

## Verification

Write each log to a fresh scratch directory from `mktemp -d`, outside the working tree, with a new file name per run.

- V1: `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py > <scratch>/select-<pr>.log 2>&1`
- V2: `scripts/venv-run.sh ruff check claude/.claude/ claude-skills/ plugins/ evals/ > <scratch>/ruff-<pr>.log 2>&1`
- V3: `scripts/list-shell-files.sh | xargs -0 scripts/venv-run.sh shellcheck > <scratch>/shellcheck-<pr>.log 2>&1`. The platform review's run took 540 seconds, past a foreground tool call's default limit, so run it in the background and read its log once it exits.
- V4: `bash -n <file>` for each shell file the PR changes.
- V5: `scripts/venv-run.sh shellcheck --enable=require-double-brackets <the family's files> > <scratch>/brackets-<family>.log 2>&1`. After the change, the log holds no report from that check.
- V6: in a checkout, outside the working tree, of the parent of the commit holding the script's output, run the conversion script that parent holds through `scripts/venv-run.sh` over the family's files and compare the result with that commit. They match byte for byte. The PR description gives the command.

For PRs 9 to 13 and S1 to S4, run V1 and V3 at the PR's base before editing, and keep those logs. A failure after the change counts as the PR's only when the base log lacks it, per the merge-base bullet in `claude/.claude/CLAUDE.md` § "Engineering Judgment".

Per-PR checks, beyond the V commands:
- Each PR the Approach's **Changelog entries.** names: its `CHANGELOG.md` entry sits under `## [Unreleased]` and has the parts that paragraph lists.
- PR 1: `evals/test_replay_bench_smoke.py` passes with the reordered literal, and `evals/test_measure_plan_architect_cells.py` passes, both through V1. `evals/README.md:1971` and `:2037-2038` name the four tools in prose without quoting the smoke hint, so they need no edit. After each rebase onto the default branch, `git grep -n -w -e _CODE_WRITE_TOOLS -e _EDIT_TOOLS -e WRITE_TOOL_NAMES -e _WRITE_TOOL_NAMES -- ':!.claude/plans'` prints nothing, and `git grep -n -w EDIT_TOOLS -- ':!.claude/plans'` prints lines only from `evaluate-code-writer-self-review.py`, its test `test_send_back_skipped_self_review.py` and `measure_main_session_rule_adherence.py`, which define or read their own. Those five are the names PR 1's two commits delete or rename. V1 does not select the tests of a module that imports a changed source (row109), so it would not catch a reader the default branch adds.
- PR 2: `test_transcript_redaction.py`'s subset check against git's printed list passes on the git in use.
- PR 3: the new `test_transcript_corpus.py` test passes, and `git grep` finds `"compact_boundary"` in production code only inside `corpus.py`.
- PR 4: a whole-word `git grep` of `claude/.claude/hooks/tests/` finds a `def` of `_build_conflicted_merge_via_origin`, `_merge_tree_base` or `_build_forged_anchor_clean_merge` only in `_lib_sh_helpers.py`, and no `def` of `_merge_tree_base_for_gitdir` or `_resolve_gitdir`. A grep there for the helper's `"ours edits f"` commit message finds it only in the helper and in the copies the PR description names as left because they differ.
- PR 5: a grep of the test trees for `HEAD 0000` finds no inline `fake_run` stub that spells out the one-worktree porcelain. A fixed-string grep there for `cmd[:3] == ["git", "worktree", "list"]` finds only `test_fails_closed_when_rev_parse_toplevel_command_fails`, whose `git rev-parse` raises. In the diff, each of row 117's six calls passes the working directory, top-level path and worktree list of the copy it replaces. A passing run does not show this: `test_cwd_inside_worktree_subdirectory_resolves_successfully` and `test_multiple_worktrees_all_in_scope` still pass with `/repo` as the working directory, which drops the case each sets up. The PR's diff does not touch `claude/.claude/tests/helpers.py`.
- PR 6: grep `claude/.claude/scripts/tests/`, outside `conftest.py`, for `"since":`, `"extra_config_dirs":`, `"branches":` and `Namespace(`, and compare each construction it finds with the fields and defaults of the four shared builders (rows 55 and 122), and with the three fields of `_branch_args`, whatever values they hold (rows 124 and 126). Field order, line wrapping, and `def` or `lambda` form do not count as differences. A construction that always sets a further field does not match. Apart from `_branch_args` itself, only two match, and both stay because their parameters differ:
  - `_spend_over_threshold_args` (`_handoff_nudge_helpers.py`) takes no `this_repo` parameter.
  - `_cost_counts_args` (`test_transcript_cost_counts.py`) also takes `this_repo_slugs`, which adds a field when given.

  `git grep -n test_transcript_ -- claude/.claude/scripts/tests/_session_signal_helpers.py` prints nothing.
- PR 7: a grep of `claude/.claude/scripts/` finds `_emit`, `_run` and `_output_value` defined only in `_preflight_common.py`, and the three scripts' tests pass, through V1.
- PR 8: V2 passes, and no line row 56 lists still carries a suppression without a reason beside it or in the comment above it.
- PR 9: `test_worktree_ensure.py` still pins `list-failed` and `no-repo`, and the import tests still see `no-repo`. The new `list-failed` and removal-status cases and the strip, bootstrap and reconcile tests pass, through V1.
- PR 10: before editing, a scratch probe outside the repository prints `_JQ_FIELDS`, `_READ_NAMES` and the payload-path scan result twice, once from the current slice and once from `declare -f` output (row 21). If the two differ, stop and report to the session. After the change, a grep of the test trees finds no regex anchored on a shell function's definition line, and the tripwire's seeded control and the cursor-adapter non-empty check pass, through V1.
- PR 11: `test_statusline_command.py`, the tests of each file with a changed read, the new trailing-space tests and `test_announce_branch_review_history.py` pass, through V1. The PR description carries the per-flag lists and, for each read, what consumes it.
- PR 12 and PR 13: the matrix tests pass on commit 1 against the inline program and on commit 2 against the module. The `PYTHONPATH` run and its control, the missing-file run and the relative-path run pass, and none of row 57's programs is left inline in its script.
- PR 14: `test_doc_counts.py` passes, through V1, and the README passages at `:200`, `:496` and `:512-513` state none of the dropped thresholds.
- S1 to S4: V6 matches. The helper's test, the copy-parity and resolution tests, the conversion script's tests, and the tests of each hand-settled integer site pass. Each test of a `=`, `==` or `!=` site moved out of a `nocasematch` stretch drives a value that differs from its literal only in letter case.
- S1 to S4, how to run V1: a whole-family change selects more than the 50 test files `select-tests.py` runs (row 82), so CI's `tests` check is the PR's gate. Locally, name the PR's changed test files to `select-tests.py`, at most 50 per run.
- S1: the PR description carries the dry run's table, and says whether `TestCopiesUnderARealBelowFloorBash` ran on a bash below the floor or skipped.
- S4: V3 passes over the whole repository with the new `.shellcheckrc` line, and the `--rcfile` test sees `SC2292`. Neither the conversion script nor its test file remains. `test_statusline_command.py` passes, through V1.

Do not widen a run by hand for a path that `select-tests.py` prints as left to CI. Pass `-n 2` or fewer, after the paths, to a direct `pytest` run. Cite CI's `tests` check, not a local run, for any whole-repo claim.

## Out of scope

- The eval `EDIT_TOOLS` at `evals/measure_main_session_rule_adherence.py:524`, which omits `NotebookEdit`. The engineer chose to leave it out and record it as open (row 5). Folding it into `CODE_WRITE_TOOLS` would change what that eval measures, so the owner decides.
- The library EXIT traps in `_worktree-lib.sh` and `hooks/_lib.sh`. They follow a documented single-owner convention, and no caller sets a trap of its own.
- The eight identical `## Scratch execution` agent sections. `test_agent_roster.py` enforces their equality, and each agent body must stand alone.
- `_dead_pid` in the two conftests. The hooks copy's docstring says it avoids a cross-tree import on purpose (row 4). Both conftests already import `helpers.py`, which the owner may weigh separately.
- `set` flags in hooks: every file under `claude/.claude/hooks/` and `plugins/*/hooks/`, `provision-validator-venv.sh` included, and the four cursor-adapter gates. Gates run without `set -e` by the documented convention (`docs/hooks.md:590`). Also out: the 14 two-line `exec` wrappers in `claude/.local/bin/`, and the sourced libraries.
- `known_editing_tools` in `test_send_back_skipped_self_review.py:808-811`. It is an oracle that checks the code-writer agent's declared tools, so it must not come from the code under test.
- The code-write row of the `audit_routing.py:41-50` docstring table. It is accurate, and its sibling rows restate `_ORCHESTRATION_TOOLS` and `_CODE_READ_TOOLS` the same way, so a fix means rewriting the whole table.
- `test_transcript_reviewer_reads.py:961` and the two same-named compaction tests, which are not duplicates (row 13).
- The other git variable lists: `ledger_common.py:221`, `conftest.py:111`, `code_file_size.py:23`, the shorter lists in test files, and the shell `unset` lines. Each names a different set for a different purpose.
- `fake_run` definitions that answer git differently from `stub_git_worktree_listing`, such as one that answers every command with the listing or one whose `git rev-parse` raises. They are separate facts (row 117).
- Inline argument objects that copy neither one of the four shared builders nor `_branch_args`. PR 6 covers only those five (rows 55, 122, 124 and 126). No full inventory of the others was taken, so a change that folds them in starts with one. Those seen:
  - The six that add fields to `_branch_args`'s three (row 126). One of them, `test_transcript_analysis_branch_attribution.py:250`, sets exactly the fields of `_subagent_mix_args` (`_subagent_helpers.py:34-56`).
  - Ten in `test_transcript_skill_invocation.py` that set exactly the fields of `_skill_inv_args` (`_skill_helpers.py:26-32`), which that file already imports.
- The four single-consumer conftest helpers (row 16). They are not duplicates, and moving them belongs to the split that the conftest's row in `code-file-size-exceptions.toml` records.
- `install.sh`'s `INSTALL_TEST_FIXTURE` block extraction. The rule bans slicing a function, and these markers delimit top-level blocks of a file that must never be sourced (`install.sh:2-5`). Moving them into a library would redesign the installer, and the scan did not raise it.
- `[` text inside strings, heredocs and `eval`, `trap` or `bash -c` arguments, and shell inside Python tests. Shellcheck reports none of them, and the rule governs shell source. The check does not report the `test` builtin form either (row94), so that form stays.
- The bucket functions and label tuples in `audit_routing.py` and `turn_shape.py` (row 54). The two reports bucket different quantities, files Read per turn and tool calls per turn, so their edges may diverge, and one shared definition would tie them together.
- Items the session's re-check found are not duplicates, not re-verified here: the reviewer roster lists, which have different scopes; the cursor guard fixtures, one-line delegates whose docstrings say why each tree defines its own; the plugin copies of `_bash_version_meets_floor` and `_lib_resolve_timeout_binary`, pinned by parity tests; the `emit_deny` shims; and the `usage` functions.
- Embedded Python that stays. The `fcntl.flock` call at `reconcile-project-plugins.sh:172` and the `os.path.realpath` call at `_stow_migration_lib.sh:204` are calls bash cannot make, which the rule allows. The one-line `re.escape` call at `_stow_migration_lib.sh:215` and `relocate-claude-config.sh:540` is a small duplicate under the third named exception.
- Single-value reads the session's re-check cleared: `_config.sh:102`, `cleanup-merged-branches.sh:1030`, `update-claude-config-plugins.sh:310` and `cursor-adapter/gate-credential-exposure.sh:306`.
- `noqa: E402` lines that already state a reason, such as `test_review_ledger_lib.py:39-40` and `mine_review_rounds.py:27-28`.
- The empty `model_args` array that `claude-auto.sh:22-27` expands. `set -u` rejects that only on a bash older than 4.4, below the floor `.claude/rules/shell-floor.md` makes the target.
- `IFS=` on the reads at `install.sh:832` and `register-marketplace.sh:133`, each over a plugin id. At `install.sh:832` the value decides whether the live-credentials warning prints, and keeping a padded id could hide the warning (row 80). At `register-marketplace.sh:133` the value goes to `claude plugin install` under `set -e`, whose handling of a padded id is unchecked, so keeping the pad could end the remaining installs (row99).
- A guard on the operands of existing `[[ ... ]]` integer tests and `(( ))` expressions. They already evaluate operands as arithmetic, the series does not touch them, and such a guard is a new lint outside the ask. After S4, the only `[` integer tests left are the helper's and the floor predicate's.
- Arithmetic outside a converted test, such as `statusline-command.sh:36` and `:59`, which evaluates payload values as expressions today. That includes `build_bar`'s loops, which do not end for a 31-digit capture (row101). The series changes only tests (M11).
