# Replace the source-time dirname forks in _lib.sh and _config.sh

## Context

Goal: stop `_lib.sh` and `_config.sh` from forking `dirname` each time a hook sources them, by resolving their own directory with parameter expansion.

Ask: GitHub issue #1435, "Replace the two source-time dirname forks in _lib.sh and _config.sh with parameter expansion", a sub-issue of #1117.

Series: this PR is the only one for #1435. It cites #1117 as `Part of`, never `Fixes`. #1117's other work (the in-file reorganization, the tail cut, any further sibling move) is outside this series and has its own PRs.

Why now: the benchmark from #1433 has merged. The resume-continuity pilot (#1436, merged) showed that a sourced-library change of under 1 ms resolves above the script's noise floor. The script's `param-expansion` arm read a saving of 1.02 to 1.10 ms per replaced `dirname` fork across nine runs. A source of `_lib.sh` forks twice, at `claude/.claude/hooks/_lib.sh:25` and `claude/.claude/hooks/_config.sh:130`. The issue text still says `_config.sh:70`. Every hook pays both forks.

Intended outcome: both lines resolve the file's own directory with `${BASH_SOURCE[0]%/*}` plus a guard for a path with no slash, so a hook sourcing `_lib.sh` forks no `dirname`. The saving is recorded with `scripts/dev/lib-source-cost.sh`, read by its header's reporting rule. Constraints:

- Bash 3.2 binds only `_lib.sh:25`, which runs before the floor check (`.claude/rules/shell-floor.md`).
- Every direct sourcer of `_config.sh` still works: the issue names `install.sh`, `config-get.sh` and `migrate-legacy-config.sh`, and rows 18 and 26 add the rest.
- A new test sources `_lib.sh` by bare name from its own directory and asserts `_config_value` is defined.
- Tests and comments that assume `dirname` is on `PATH` for the `_lib.sh` bootstrap are re-read, because that premise changes.

## Approach

Replace each fork with a `case` on `${BASH_SOURCE[0]}`. A path with a slash takes `${BASH_SOURCE[0]%/*}`, and a slash-free one takes `.`, which is what `dirname` returns for it. In `_lib.sh` the `case` itself sources `_config.sh`, so the only code ahead of the floor check is that guard. An exact-text pin of `_lib.sh`'s first four command lines replaces the test that required the source to be its first command. A new test sources each library by bare name, and `_lib.sh` by absolute path, under an empty PATH. Tests that put `dirname` on a stripped PATH only for this bootstrap stop doing so. A before/after benchmark pair on the committed head decides whether the PR opens.

Alternatives weighed:
- **No guard: `if ! . "${BASH_SOURCE[0]%/*}/_config.sh"; then`**, which would keep the pinned first line. Set aside: a bare-name source would look for `_lib.sh/_config.sh` and fail, and #1435 keeps that case working (row 3). That requirement comes from #1435's Scope text alone, not from a consumer: no code in the tree sources either library by a slash-free name (row 27).
- **Keeping the pinned first line and retrying `./_config.sh` in its `then` branch for a slash-free path.** Set aside: a bare-name source first tries `_lib.sh/_config.sh` and prints bash's error for it.
- **A guard that sets a path variable, then the existing `if ! . "$var"; then`.** Set aside: it leaves a new global in every hook's shell and is a line longer than M1, and the pin changes either way (row 2).
- **`if ! case ... esac; then return 1; fi`.** Set aside: two lines longer than M1's `esac || return 1`, for the same status (row 3).
- **Extending the 3.2 tripwire to `_lib.sh` instead of an exact pin.** See M3.
- **Fixing only the comments in the stripped-PATH tests.** See M5.

**Assumption ledger**

**Root:** Every hook that sources `_lib.sh` forks `dirname` twice while loading it, at `_lib.sh:25` and `_config.sh:130` (row 1). #1435 asks for both to become `${BASH_SOURCE[0]%/*}` with a guard for a slash-free path, for every direct sourcer of `_config.sh` to keep working, and for the saving to be recorded with #1433's script. It closes the issue as not worth the churn when the saving is below the script's floor (row 15).

**Givens:**
- G1. Code above the floor check must parse and run on bash 3.2. Reason: macOS ships bash 3.2 as `/bin/bash`, and a below-floor bash must reach the floor check to print its fix (`.claude/rules/shell-floor.md`; `docs/hooks.md:525`).
- G2. A size-exception row's ceiling must equal its file's line count, in both directions. Reason: `docs/design-decisions/code-file-line-limit.md:46-49` decides it, and changing that needs a decision outside this plan.
- G3. CI's `tests` check is the only whole-suite run. Locally an agent runs `select-tests.py` and does not widen it by hand for a path it prints as left to CI. Reason: `CLAUDE.md` § "Commands" sets this.

**Mechanisms:**
- **M1. `_lib.sh` bootstrap.** Replace `_lib.sh:25-27` with these four lines, which M3 pins:

  ```bash
  case ${BASH_SOURCE[0]} in
    */*) . "${BASH_SOURCE[0]%/*}/_config.sh" ;;
    *) . ./_config.sh ;;
  esac || return 1
  ```

  - The `*` arm's operand is the string today's line builds from `dirname`'s `.`, so a bare-name source resolves as it does now (row 4).
  - `esac || return 1` returns 1 exactly when the arm's source fails, as `if ! . ...; then return 1; fi` does (row 3).
  - The comment block above the line stays true as it stands (row 1).
  - A PATH with no `dirname` now loads the bootstrap where it failed before, which row 22 accepts.

  anchors: row1, row2, row3, row4, row5, row6, row22, row24, G1
- **M2. `_config.sh` schema path.** Replace `_config.sh:130` with:

  ```bash
  case ${BASH_SOURCE[0]} in
    */*) _CONFIG_SCHEMA_FILE="${BASH_SOURCE[0]%/*}/config-keys.psv" ;;
    *) _CONFIG_SCHEMA_FILE=./config-keys.psv ;;
  esac
  ```

  It runs after the floor check, so G1 does not bind it. A default assignment followed by a `[[ ${BASH_SOURCE[0]} == */* ]] &&` override is one line shorter. It is set aside so both sites read alike.

  anchors: row1, row3, row5, row24, row26
- **M3. Bootstrap pin.** In `test_bash_floor.py`, replace `test_lib_sh_first_command_sources_config_sh` (`:252-254`) with a test of two assertions. `_lib.sh`'s first four command lines equal M1's four lines, held in a module constant beside `_CALL_LINE` (`:50`). `banned_pre_floor_constructs` (`:307-310`) returns an empty list for those four lines joined by newlines.
  - One helper returns a file's command lines after line 1, each stripped, with comment and blank lines skipped. `_first_command_line` (`:120-125`) returns that helper's first line, so the skip rule has one home.
  - The old pin let no command run before the floor check. The new one admits only M1's guard, and its second assertion holds that guard to constructs the 3.2 tripwire passes (row 6).
  - An exact pin of pre-floor text is this file's existing form (`_CALL_LINE`, checked at `:229-242`).
  - Set aside: adding `_lib.sh` to `_FLOOR_REGION_FILES` with a region ending at its `_config.sh` source. It needs a new region pattern, and it would admit any 3.2-safe command ahead of the floor check, which the old pin barred.

  anchors: row2, row6, G1
- **M4. Own-directory test.** Create `claude/.claude/hooks/tests/test_lib_own_directory.py` with one test parametrized over three cases:
  - `_lib.sh` by bare name, in the working directory `HOOKS_DIR`;
  - `_config.sh` by bare name, in the working directory `HOOKS_DIR`;
  - `_lib.sh` by its absolute path, in a temporary working directory.

  Details:
  - Each case runs bash, found before the environment is replaced. Its environment holds only `HOME`, a temporary directory, and `PATH`, an empty temporary directory.
  - It sources the case's operand, then asserts exit status 0, empty stderr, that `declare -F _config_value` succeeds and that `$_CONFIG_SCHEMA_FILE` is readable.
  - Under the empty PATH, any external command that loading forks fails and breaks the status or stderr assertion, so the test pins both forks' removal.
  - The empty PATH also sends a bare `.` operand to the working directory (row 4). It is a precondition of the bare-name cases: a PATH entry that holds the file, `.` included, or an empty PATH element gives `BASH_SOURCE[0]` a slash, and the `*` arms would not run (row 24).
  - The bare `_lib.sh` case runs M1's `*` arm, then M2's `*/*` arm on `./_config.sh`. The bare `_config.sh` case runs M2's `*` arm. The absolute-path case runs both `*/*` arms, the path every hook takes.
  - Its `_lib.sh` cases are the only tests that see a returned `_config.sh:130` fork (row 25).
  - Reuse `_run_in_bash` for its `cwd` and `env` parameters, imported as `test_python_floor.py:18` imports it.
  - A topic file, not `test_lib.py`, because that file's docstring scopes it to two helpers and 37 `test_lib_<topic>.py` files already split `_lib.sh`'s tests by topic (row 7).

  anchors: row4, row5, row7, row24, row25
- **M5. Stripped-PATH tests that carried `dirname` for the bootstrap.** At each row 8 site, delete `dirname` from the PATH the test builds, its `shutil.which("dirname")` lookup, its mention in the skip condition and message, and the comment sentence that names the bootstrap. Keep every other tool, comment sentence and assertion.
  - Each test then sources `_lib.sh` on a PATH with no `dirname`, so a reintroduced `_lib.sh:25` fork fails its assertions (rows 9 and 25). A reintroduced `_config.sh:130` fork does not, and M4 alone catches it (row 25).
  - Verification step 3 runs a subset of these tests before and after M1 and M2, so that claim is observed, not only traced.
  - Set aside: correcting only the comments. That leaves lookups and skip guards for a tool nothing in the test calls, such as `test_lib_capped_for.py:32-34`, which skip the test on a machine without `dirname`.

  anchors: row8, row9, row25
- **M6. Text-only corrections.** At each site below, remove the clause that says loading `_lib.sh` or `_config.sh` calls `dirname`, and leave the code as it is (row 10):
  - `test_lib_realpath.py:182-184`, the docstring's opening clause;
  - `test_lib_realpath.py:373-375`, the comment's reason for scoping the stub to `--` calls. The stub keeps that scoping, which still confines it to the fallback loop's calls;
  - `test_lib_realpath.py:412-413`, the clause that contrasts `basename` with a bootstrap caller;
  - `test_python_floor.py:3`, the module docstring's sentence on why `_config.sh` is sourced before PATH narrows;
  - `test_cursor_adapter_gates_invariants.py:413-414`, the clause saying a PATH without `dirname` reaches the bootstrap stub first.

  anchors: row10
- **M7. Size ceilings.** In `code-file-size-exceptions.toml`, set the ceilings of `_lib.sh` (expected 6084), `_config.sh` (expected 1400) and `test_require_skill_review.py` (it shrinks) to the counts `test_code_file_size.py` prints. A shellcheck directive that Verification step 2 may add raises `_lib.sh`'s count by one (row 19). No other edited file has a row (row 11). Any edit to one of these three files after the dispatch returns, from `/code-review` or `/ready-for-review` included, runs Verification step 1 again for the size check.

  anchors: row11, row19, G2
- **M8. Measurement and the outcome gate.** The session runs Verification step 5's benchmark pair on the committed head before opening the PR. When a pair that step 5 treats as conclusive does not count the change as a saving under the header's rule, the session opens no PR and reports both runs to the engineer with #1435's Measure rule, because closing the issue is the engineer's call (row 15). The PR body carries the figures, and this plan carries none.

  anchors: row12, row13, row14, row15

**Rows:**
1. `_lib.sh:25` is `_lib.sh`'s first command. It sources `_config.sh` through `$(dirname "${BASH_SOURCE[0]}")`, before `_config.sh`'s floor check (`_config.sh:40-68`). `_config.sh:130` builds `_CONFIG_SCHEMA_FILE` the same way, after the check. No other `.sh` file in `claude/.claude/hooks/` or `plugins/*/hooks/` uses `dirname "${BASH_SOURCE[0]}"`, so no sibling arm shares the fix. The comments at `_lib.sh:14-24` say only that the source is `BASH_SOURCE`-relative and explicitly checked. [verified: `_lib.sh:1-27`; `_config.sh:26-68`, `:130`; `git grep` of both directories]
2. `test_lib_sh_first_command_sources_config_sh` requires `_lib.sh`'s first command line to start `if ! . ` and end `/_config.sh"; then`. #1435's guard is a `[[ ... ]]` test or a `case`, a command of its own, so it either precedes the source or wraps it, and the pin fails either way. The Context's evidence did not list this pin. [verified: `test_bash_floor.py:120-125`, `:252-254`; issue #1435 Scope]
3. For a path with no slash, `%/*` returns the path unchanged while `dirname` returns `.`. A file at the root gives an empty prefix, so `/_config.sh`, the file `dirname` names. `case` returns the status of the last command it ran. [verified: issue #1435 Scope; `help case`]
4. `.` uses PATH to find its operand, so a bare `_config.sh` operand could resolve outside the hooks directory. For a slash-free `BASH_SOURCE[0]`, today's line sources `./_config.sh`, since `dirname` gives `.`, and M1's `*` arm uses that same string. [verified: `help source`; issue #1435 Scope]
5. When `.` finds a slash-free name in the working directory, `BASH_SOURCE[0]` holds the name as given, so M1's and M2's `*` arms run. [unverified: a scratch probe of a bare-name source was denied by the reviewer-tree-mutation hook; Verification step 3's first two mutations settle it] — superseded by row24: the `[unverified]` tag, since reviewer probes settled the claim on bash 5.2
6. The 3.2 tripwire's banned list names none of M1's constructs, and its control table passes a `case` with `;;` terminators (`case-terminators-on-3.2`). #1435 names `[[ ... ]]` and `case` as the guard for this pre-floor line. The module's below-floor runs source the floor copies, not the core `_lib.sh`. [verified: `test_bash_floor.py:3-24`, `:293-304`, `:379`; issue #1435 Scope]
7. `_run_in_bash` takes `cwd` and an `env` that replaces the whole environment, and runs the bash that `shutil.which` found. `test_python_floor.py` already imports it. `test_lib.py`'s docstring scopes it to `_lib_parse_tool_input_or_deny` and `_lib_jq`. `claude/.claude/hooks/tests/` holds 37 `test_lib_<topic>.py` files. [verified: `test_bash_floor.py:43`, `:88-105`; `test_python_floor.py:18`; `test_lib.py:1-3`; directory listing]
8. These tests put `dirname` on a stripped PATH. Each either says it is there for `_lib.sh`'s source of `_config.sh`, or repeats a sibling that says so:
   - `test_lib.py:512-519` and `:553-557`;
   - `test_lib_capped_for.py`, in the functions starting at `:20`, `:57`, `:94`, `:129`, `:153`, `:180`, `:223` and `:270`, and in `_cap_fire_path_env` (`:338-345`);
   - `test_require_skill_review.py:1410-1413`, `:1446-1467`, `:1485-1505`, `:1522-1542` and `:1584-1602`;
   - `test_require_npm_version_bump.py:547-550` and `test_require_plugin_version_bump.py:437-440`.

   The functions they call, `_lib_jq`, `_lib_capped_for`, `_lib_status_consistent_with_cap_kill` and `_lib_parse_tool_input_or_deny`, make no `dirname` call. `_lib.sh`'s other `dirname` calls sit in `_lib_realpath_m` (`:246`, `:255`), `_lib_main_repo_root` (`:662`) and later functions. The plugin `_lib.sh` copies that the parity tests also source contain no `dirname`. [verified: reads of each site; `_lib.sh` function starts at `:38`, `:128`, `:148`, `:174`, `:499`, `:652`; `git grep dirname` over the three plugin copies]
9. Each row 8 test asserts on the called function's result: an exit status of 124, 137 or 0, a stdout or stderr text, or equal output from the plugin and core copies. When `_lib.sh` fails to source, the function is undefined, so the assertion fails rather than passing. [verified: `test_lib_capped_for.py:50`, `:89`, `:125`, `:149-150`, `:174-175`, `:217-218`, `:259-263`, `:301`; `test_lib.py:531-532`, `:564-565`; `test_require_skill_review.py:1434`, `:1478`, `:1516`, `:1555`, `:1614`; `test_require_npm_version_bump.py:571`; `test_require_plugin_version_bump.py:461`] — superseded by row25: "the assertion fails rather than passing", which holds only when the stowed `_lib.sh` alone fails to source
10. M6's sites state the premise in text only:
    - The realpath stub fails only `--`-prefixed calls (`test_lib_realpath.py:376-381`), and the fallback loop passes `--` (`_lib.sh:246`, `:255`).
    - `test_python_floor.py:127` sources `_config.sh` before it sets PATH.
    - The five Cursor gate scripts contain no `dirname` and source `_lib.sh` through `${0%/*}` (`gate-agent-tools.sh:45`).

    [verified: reads; `grep -c dirname` over `claude/.claude/scripts/cursor-adapter/gate-*.sh`]
11. The ceilings of `_lib.sh` (6083), `_config.sh` (1397) and `test_require_skill_review.py` (5979) equal those files' current line counts. Every other file this plan edits or creates is under 1,000 lines and has no row. [verified: `code-file-size-exceptions.toml:42-50`, `:211-214`; `wc -l`]
12. The benchmark needs no edit. Its `dirname-fork` and `param-expansion` arms are fixed one-line files, and its cluster table names spans by function, so added lines move no span. `test_lib_source_cost_lib.py:647-685` pins those arms' own text. [verified: `_lib-source-cost-lib.sh:474-496`; `lib-source-cost-clusters.psv:2-6`]
13. The header's rule for a pair of runs that no loop interleaves compares `full`'s `cost_ms`, counts a saving only above the larger `full` `floor_ms`, and cites the before run's `param-expansion` row when the change misses it by more than that floor. Its line 9 names `dirname=` and `commit=` as local values to read before posting. [verified: `lib-source-cost.sh:9-16`]
14. The `param-expansion` row prices replacing one fork, under a small parent shell (`lib-source-cost.sh:16`). This plan takes twice that row's `saving_ms` as the interleaved estimate the header's rule cites. This change replaces two forks. Each runs while the shell has loaded at most the top of `_config.sh`. [unverified: this plan's reading of the rule's "the same change"]
15. #1435's Measure section says: "If the saving is below the floor, close this as not worth the churn." [verified: issue #1435 Measure]
16. `_config.sh`'s override entry selects `test_config_rows.py`, `test_bash_floor.py`, `test_config_lib.py`, `test_config_parser_parity.py`, `test_config_py.py` and four below-floor tests, `test_install_sh_bash_floor.py` among them. It names none of the consumer tests that Verification step 1 names. Untracked files count as changed. Files the caller names run beside the selection, outside its ceiling. [verified: `_named_tests.py:96-107`; `select-tests.py:89`, `:128-162`, `:363-404`]
17. `test_helper_library_sourcing.py` needs no edit. `_config.sh` stays sourced through `config-get.sh:36`, `config-set.sh:37`, `migrate-legacy-config.sh:28` and `install.sh:30`, whose directory parts end in `/hooks`. M1's arm lines start with a pattern, so `_SOURCE_STATEMENT_RE`'s line-start anchor never matches them, and adding a `${BASH_SOURCE[0]%/*}` spelling to `_SAME_DIRECTORY_EXPRESSIONS` would match nothing. [verified: `test_helper_library_sourcing.py:36-39`, `:59-66`; the four source lines] — superseded by row26: the list of direct sourcers, which has six entries
18. `config-set.sh` also sources `_config.sh` directly, and `_config.sh:2-6` lists it. #1435's list of direct sourcers omits it. [verified: `config-set.sh:36-37`; `_config.sh:2-6`]
19. M1's source operands lint clean with no `shellcheck source=` directive. [unverified: Verification step 2 settles it. `.shellcheckrc` sets `external-sources=true` and `source-path=SCRIPTDIR`, and hooks' `${0%/*}/_lib.sh` source lines carry no directive (`activate-handoff-bypass.sh:15`)]
20. M5 (the stripped-PATH test edits) stays in this plan's scope. anchors: root [engineer-verified: "Keep M5 (Recommended)"]
21. M6 (the text-only corrections) stays in this plan's scope. anchors: root [engineer-verified: "Keep M6 (Recommended)"]
22. The change from deny to allow for a PATH with no `dirname` is accepted: the bootstrap now sources cleanly there, and `require-worktree-for-file-writes.sh` (`:169-173`) allows where it denied. anchors: root [engineer-verified: "Accept and record (Recommended)"]
23. The residual risk that M1 is unobserved under a real bash 3.2 before merge is accepted. anchors: root [engineer-verified: "Accept and record (Recommended)"]
24. When `.` finds a slash-free name in the working directory, `BASH_SOURCE[0]` holds the name as given, so M1's `*` arm runs. `_config.sh` then loads as `./_config.sh` and takes M2's `*/*` arm. A bare-name source of `_config.sh` takes M2's `*` arm. When a PATH entry holds the file, `.` and an empty PATH element included, `BASH_SOURCE[0]` carries a slash and the `*` arms do not run. [verified: reviewer scratch probes on bash 5.2.21; mutation check in Verification step 3]
25. Row 9's claim holds when the stowed `_lib.sh` alone fails to source, as a returned `_lib.sh:25` fork makes it. The plugin copies source no `_config.sh` and hold no `dirname` or `BASH_SOURCE` code, so such a fork leaves them working.
    - The three parity tests (`test_require_skill_review.py:1434-1438`, `test_require_npm_version_bump.py:571`, `test_require_plugin_version_bump.py:461`) assert only that plugin and stowed stdout are equal. Their harness prints `OK::` when `_lib_parse_tool_input_or_deny` is undefined, so a failure in both copies passes them.
    - A returned `_config.sh:130` fork leaves `_lib.sh` sourcing with status 0 and every function defined. It shows only as a `dirname: command not found` line on stderr and a `_CONFIG_SCHEMA_FILE` of `/config-keys.psv`, which no row 8 test reads.

    [verified: `test_require_skill_review.py:1419-1438`; `git grep` of `_config.sh`, `dirname` and `BASH_SOURCE` over `plugins/*/hooks/_lib.sh`, which matches only comments; reviewer scratch probes on bash 5.2.21 of a `_config.sh` whose `*/*` arm forks `dirname`]
26. `_config.sh` has six direct sourcers besides `_lib.sh`. Each passes a path whose directory part ends in `/hooks`, so each takes M2's `*/*` arm. #1435's list names the first three, and these tests cover each:
    - `install.sh:30`: `test_install_sh_machine_level_opt_ins.py`, named in Verification step 1, and `test_install_sh_bash_floor.py`, in `_config.sh`'s override set (row 16);
    - `config-get.sh:36`: `test_config_get.py`, named in step 1;
    - `migrate-legacy-config.sh:28`: `test_migrate_legacy_config.py`, named in step 1;
    - `config-set.sh:37`: `test_config_set.py`, named in step 1 (row 18);
    - `worktree-removal-status.sh:36`: `test_worktree_removal_status.py`, named in step 1, and its failure path in `test_bash_floor.py`'s `TestCallersStopWhenConfigShFails` (`:459-504`), which M3's edit selects;
    - `scripts/dev/lib-source-cost.sh:21`: `test_lib_source_cost.py`, in CI alone (G3). Verification step 5's after run also sources it from this branch.

    [verified: `git grep` of line-start `.` and `source` commands naming `_config.sh`; `test_bash_floor.py:459-504`; `git ls-files` for each test]
27. Neither `install.sh` nor any file under `claude/`, `plugins/` or `scripts/` sources `_lib.sh` or `_config.sh` by a slash-free name. A search for a `.` or `source` command whose operand is either bare name matches only message strings, comments and docstrings there, and only Markdown files elsewhere in the tree. [verified: `git grep -nE` of that pattern over the whole tree]

## Critical files

Create:
- `claude/.claude/hooks/tests/test_lib_own_directory.py` (M4).

Modify:
- `claude/.claude/hooks/_lib.sh` (M1) and `claude/.claude/hooks/_config.sh` (M2).
- `claude/.claude/hooks/tests/test_bash_floor.py` (M3).
- `claude/.claude/hooks/tests/test_lib.py`, `claude/.claude/hooks/tests/test_lib_capped_for.py`, `claude/.claude/hooks/tests/test_require_skill_review.py`, `claude/.claude/hooks/tests/test_require_npm_version_bump.py` and `claude/.claude/hooks/tests/test_require_plugin_version_bump.py` (M5).
- `claude/.claude/hooks/tests/test_lib_realpath.py`, `claude/.claude/hooks/tests/test_python_floor.py` and `claude/.claude/scripts/tests/test_cursor_adapter_gates_invariants.py` (M6).
- `code-file-size-exceptions.toml` (M7).

Reuse rather than reimplement:
- `_run_in_bash`, `_first_command_line` and `banned_pre_floor_constructs` from `test_bash_floor.py`;
- `HOOKS_DIR` from `claude/.claude/tests/helpers.py`.

Dispatch split: one `code-writer` dispatch covers every file above. Every edit follows from M1's and M2's text, so a split would restate it in each prompt. Its verification is steps 1 to 4. The session then commits and runs steps 5 and 6.

Projected diff: about 220 changed lines, an estimate. About 130 are M5's and M6's test edits, mostly deletions. About 45 are the new test with its three cases. About 45 are M1 to M3 and M7, including M3's shared line reader and banned-construct assertion.

## Verification

Send each command's output to its own new file in a `mktemp -d` directory outside the worktree, and search the file for the runner's summary line.

1. `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py claude/.claude/scripts/tests/test_config_get.py claude/.claude/scripts/tests/test_config_set.py claude/.claude/scripts/tests/test_migrate_legacy_config.py claude/.claude/hooks/tests/test_install_sh_machine_level_opt_ins.py claude/.claude/scripts/tests/test_worktree_removal_status.py`
   - The named files test `_config.sh`'s direct sourcers, as #1435 asks, including `config-set.sh` and `worktree-removal-status.sh`, which its list omits (row 26). They run beside the selection (row 16).
   - `lib-source-cost.sh`'s test is left to CI, and step 5 runs the script itself (row 26).
   - The selection holds every edited and new test file, `_config.sh`'s override set, `test_hook_alignment.py` and the code-file-size check that M7 must pass. If the run reports `over-ceiling`, confirm it kept the edited and new test files.
   - Run by hand no path it prints as left to CI (G3).
2. `scripts/venv-run.sh ruff check claude/.claude/ claude-skills/ plugins/ evals/` and `scripts/list-shell-files.sh | xargs -0 scripts/venv-run.sh shellcheck`. If shellcheck reports a finding on M1's source operands, fix it with a `shellcheck source=` directive as `config-get.sh:35` does, and re-run step 1 for M7's count (row 19). M3's pin skips comment lines, so the directive leaves it unchanged.
3. Fault checks, run by the `code-writer` dispatch. Its report names the failing case for each run that must fail.
   - **M5 before M1 and M2.** Make M5's edits while `_lib.sh` and `_config.sh` are still unmodified, then run `scripts/venv-run.sh pytest` on the seven tests below with `-n 2`. Every case must fail, except the kill-after-flag test's `plugin` cases, which source no `_config.sh`. After M1 and M2, the same run must pass.
     - `claude/.claude/hooks/tests/test_lib.py::test_timeout_absent_fallback_valid_payload_returns_ok`
     - `claude/.claude/hooks/tests/test_lib_capped_for.py::test_lib_capped_for_uncapped_fallback_emits_stderr_note`
     - `claude/.claude/hooks/tests/test_lib_capped_for.py::test_lib_capped_for_uncapped_fallback_note_fires_every_call`
     - `claude/.claude/hooks/tests/test_lib_capped_for.py::test_lib_capped_for_passes_kill_after_flag_before_the_duration`
     - `claude/.claude/hooks/tests/test_require_skill_review.py::TestRequireSkillReview::test_plugin_lib_sh_jq_fallback_matches_stowed_lib_sh`
     - `claude/.claude/hooks/tests/test_require_npm_version_bump.py::TestRequireNpmVersionBump::test_npm_semver_lib_sh_jq_fallback_matches_stowed_lib_sh`
     - `claude/.claude/hooks/tests/test_require_plugin_version_bump.py::TestRequirePluginVersionBump::test_plugin_lib_sh_jq_fallback_matches_stowed_lib_sh`
   - **Mutations.** After M1 and M2, copy `_lib.sh` and `_config.sh` into the `mktemp -d` directory before the first mutation. Run `scripts/venv-run.sh pytest claude/.claude/hooks/tests/test_lib_own_directory.py -n 2` once against each mutation below. Restore the mutated file from its copy after each run, and also on any stop before the last restore.
     - M1's `*` arm sources `"${BASH_SOURCE[0]%/*}/_config.sh"`: the bare `_lib.sh` case must fail.
     - M1's `*/*` arm sources `"$(dirname "${BASH_SOURCE[0]}")/_config.sh"`: the absolute-path case must fail.
     - M2's `*` arm assigns `"${BASH_SOURCE[0]%/*}/config-keys.psv"`: the bare `_config.sh` case must fail.
     - M2's `*/*` arm assigns `"$(dirname "${BASH_SOURCE[0]}")/config-keys.psv"`: both `_lib.sh` cases must fail.
   - When a mutation leaves its case passing, the dispatch first checks whether that case's assertions can see the mutation at all, then reports what it found. It removes no arm.
   - After the last restore, `cmp` shows each library equal to its copy, and step 1 runs again.
4. Two greps:
   - `git grep -nF 'dirname "${BASH_SOURCE[0]}"' -- claude/.claude/hooks/ claude/.claude/scripts/tests/` lists only `test_helper_library_sourcing.py`, for its accepted-shape set and control row, and `test_lib_source_cost_lib.py`, for the benchmark's own arm text.
   - `git grep -nF -e dirname --and --not -e '"mktemp", "dirname"' -- claude/.claude/hooks/tests/test_lib.py claude/.claude/hooks/tests/test_lib_capped_for.py claude/.claude/hooks/tests/test_require_skill_review.py claude/.claude/hooks/tests/test_require_npm_version_bump.py claude/.claude/hooks/tests/test_require_plugin_version_bump.py` prints nothing. It covers M5's PATH lists, tuples, lookups, skip guards and comments. The excluded text matches only the three whole-hook stripped lists in `test_require_skill_review.py` that Out of scope keeps.
5. The benchmark pair (M8), run by the session on the committed head with a clean tree, before any PR opens.
   - It runs after the last commit that changes `_lib.sh`, `_config.sh` or `config-keys.psv`. A later commit that changes any of them, from `/code-review` or `/ready-for-review` included, runs this step again, and the PR body's figures come from the new pair.
   - On one machine, run `scripts/dev/lib-source-cost.sh` twice, back to back, at its default `--iterations` and `--repetitions`. Start each run in the background, as its usage text says (`lib-source-cost.sh:35`).
   - Quiet host: start a run only when `pgrep -f '[p]ytest|[l]ib-source-cost'` prints nothing, and record `uptime`'s load averages before and after it. A run after which that `pgrep` prints a process does not count, and the session runs it again.
   - Run the first in a temporary detached worktree at `git merge-base HEAD origin/main`, at a new path inside a fresh `mktemp -d` directory for each attempt. Remove that worktree on every exit path, a failed or denied run included, and confirm with `git worktree list` that it is gone. Run the second in this worktree.
   - The pair is comparable only when both header lines share `bash=`, `system=`, `machine=`, `dirname=`, `iterations=` and `repetitions=`. Each run's `lib_blob=` and `config_blob=` must also equal `git rev-parse <commit>:claude/.claude/hooks/_lib.sh` and `git rev-parse <commit>:claude/.claude/hooks/_config.sh` for the commit it measured.
   - A run whose file holds no header line counts as failed. A failed or denied run, a pair that is not comparable, or a worktree removal that fails goes to the engineer with no figure, and no PR opens until they decide.
   - The change is the before run's `full` `cost_ms` minus the after run's. Read it by the header's rule (row 13), with twice the before run's `param-expansion` `saving_ms` as the interleaved estimate (row 14).
   - A pair whose larger `full` `floor_ms` is at or above the estimate is inconclusive, because its noise can hide or fake the whole expected saving. Run the pair once more. A second inconclusive pair goes to the engineer with both pairs' figures, and no PR opens until they decide.
   - A pair whose larger floor is below the estimate is conclusive. When the rule does not count its change as a saving, follow M8.
   - The PR body, written through `/pr-description`, gives both header lines as printed, after reading `dirname=` and `commit=` (row 13). A `dirname=` value under the home directory is replaced by a placeholder, which `CLAUDE.md` § "Redact private-project-identifying content" requires. It also gives each run's `full` `cost_ms` and `floor_ms` and its recorded load averages, the change, the before run's `param-expansion` row, the estimate, and whether the change counts as a saving.
6. CI's `tests` check passes on the PR's head commit. Cite it for every whole-suite claim, including the gate and Cursor matrix tests that a shared-library change does not select locally (G3; `docs/design-decisions/local-test-selection-is-name-and-import-only.md`).

## Out of scope

- Hooks' own `${0%/*}` source lines, the scripts' `$(dirname "$0")/../hooks/_lib.sh` lines and the non-source `dirname` sites pinned in `test_hook_alignment.py`. #1435's Out of scope section excludes them.
- `claude/.claude/scripts/*.sh` files and `scripts/dev/lib-source-cost.sh:24` that source their own libraries through `$(dirname "${BASH_SOURCE[0]}")`. They are scripts, which #1435 leaves out on call frequency.
- Adding a `${BASH_SOURCE[0]%/*}` spelling to `test_helper_library_sourcing.py`'s `_SAME_DIRECTORY_EXPRESSIONS`. It would match nothing (row 17).
- Stripped-PATH lists that run a whole hook: `test_require_skill_review.py:1057`, `:2543` and `:3184`, and `test_hook_alignment.py:3433`. They state no bootstrap premise, so nothing this plan changes makes their text false.
- Docstrings that call `dirname` "a harmless superset entry" the hook's own bootstrap does not call, for example `test_check_claude_md_length.py:101-102`, `test_check_skill_length.py:45-46`, `test_guard_settings_session_keys.py:965-966` and `test_nudge_error_mode_analysis.py:140-141`. Their statement stays true after this change.
- A run of the core `_lib.sh` under a real bash 3.2 before merge, a risk row 23 accepts. No check before merge runs M1 under bash 3.2, because `test_bash_floor.py`'s below-floor runs source only the floor copies (row 6). The first signal is the scheduled macOS job, `.github/workflows/macos-gate-tests.yml`, which runs against main after merge. Three hooks' macOS cases reach the core bootstrap there under a below-floor bash:
  - `test_announce_branch_review_history.py:296`, for `announce-branch-review-history.sh:27`;
  - `test_check_python_floor.py:407`, for `check-python-floor.sh:20`;
  - `test_record_session_config_keys.py:1533`, for `record-session-config-keys.sh:42`.

  Each hook sources `_lib.sh` with `2>/dev/null`, and bash 3.2.57 returns 1 for a syntax error in a sourced file (`test_bash_floor.py:509-510`). So that job cannot tell a parse failure in M1 from a correct floor deny.
- Hardening `require-worktree-for-file-writes.sh` (`:169-173`) against a PATH with no `dirname`, under which it now allows (row 22). That is left to a separate issue.
- `_lib_command_words_tokenizer_path` (`_lib.sh:2599-2600`, and `:2609` on its symlink hop), which runs `dirname` on `${BASH_SOURCE[0]}` each time it is called, not at source time. Row 1's no-sibling claim covers source-time forks, which #1435's title names.
- A test that sources `_lib.sh` by bare name beside a missing or failing `_config.sh`. Nothing sources it by bare name (row 27). M3's exact pin rejects any edit to the `*` arm's text, such as an appended `|| true`. Both arms share the one `|| return 1` that `TestCallersStopWhenConfigShFails` (`test_bash_floor.py:459-504`) exercises through the `*/*` arm.
- An absolute allow oracle for the three parity tests that row 25 names. A failure in both copies is outside this change, because the plugin copies source no `_config.sh` (row 25).
- The dated plan records that quote the old line, `.claude/plans/code-file-size-splits.md:524` and `.claude/plans/lib-source-cost-benchmark.md:361`. They are records, which the global `CLAUDE.md`'s scope-discipline rule (Axis 3) keeps read-only.
- A `CHANGELOG.md` entry. No behavior that a user sees or acts on changes.
- #1117's other work, which the Context's `Series:` line assigns to other PRs.
