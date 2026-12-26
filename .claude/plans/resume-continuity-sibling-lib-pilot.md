# Pilot: move the resume-continuity helpers out of `_lib.sh` into a consumer-sourced sibling

## Context

Goal: move the resume-context and continuity helpers out of `claude/.claude/hooks/_lib.sh` into a sibling library that only its own consumers source, and record whether the move pays off.

Ask: the ticket #1436 ("Pilot: move the resume-continuity helpers into a consumer-sourced sibling of _lib.sh"), a sub-issue of #1117, cited as the source of the goal. No engineer wording from this session adds to it.

Series: one PR for this plan. It cites #1117 as `Part of` and closes #1436 only. #1435 (the source-time `dirname` forks) is independent and ships separately. Moving any further cluster waits on #1117's gate and is not part of this series.

Why now: both blockers named in #1436 are closed (#1433's benchmark script and #1434's helper-library naming rule are merged), so the pilot can run.

Re-survey on current `origin/main` (the line ranges in #1436 are stale):
- The cluster now spans `_lib.sh` lines 6048-6521 (its section comment starts at 6048), about 475 lines. It is wider than #1436 describes: it also holds `_lib_linked_worktree_root`, `_lib_transcript_worktree_binding`, `_lib_print_recovery_hint` and `_lib_sanitize_for_terminal`. The benchmark's own `resume-context` cluster row already spans exactly this range.
- No line of `_lib.sh` outside that span names a cluster symbol. Outside `_lib.sh`, the only non-test callers are the four consumers #1436 names.
- Outbound calls reach only `_lib_capped`, `_lib_jq` (from `_lib_transcript_worktree_binding`) and `_lib_passes_path_char_allowlist`, which stay in the core. #1436 lists only the first and last.
- The cluster's globals are four scalars (`_LIB_RESUME_CWD_UNUSABLE`, `_LIB_RESUME_CWD_TAIL_BYTES`, `_LIB_RESUME_CWD_LINE_TOKEN`, `_LIB_RESUME_CWD_NORMALIZED`) plus the array `_LIB_PENDING_CONTINUITY_FILES`, which is assigned at call time. Only the cluster and its consumers read them.

Consequences the plan must carry that #1436 does not list:
- The benchmark's `resume-context` row names `_lib.sh` as its file, and the script accepts only `_lib.sh` or `_config.sh` there. Once the functions leave `_lib.sh`, the script stops on that row.
- `_lib.sh`'s size ceiling in `code-file-size-exceptions.toml` is exact in both directions, so it must drop to the new line count.
- `select-tests.py` maps a changed hooks-directory sibling by file name only, so the existing resume tests are not selected by a sibling change.

Decisions taken as defaults, to be confirmed at review:
- Drop the benchmark's `resume-context` row instead of extending the script to a third file. The interleaved `minus-resume-context` row of the same-conditions before run is the saving estimate, read per the script's header.
- The announce hook stays silent when the sibling cannot be sourced, matching its documented behavior for a missing `_lib.sh`. It gains no new message.
- Shellcheck cost is not added as a metric, since #1436 lists five metrics and it is not one.
- The unsupported legacy per-file stow layout gets the minimum text needed to be correct. The supported layout needs none, because a pull makes the new file live there.

Evidence kept outside the plan: a before-benchmark run at the base commit and the issue texts. Figures stay out of this file.

## Approach

Move the twelve resume-continuity functions and their four scalar globals, byte for byte and in order, from the end of `claude/.claude/hooks/_lib.sh` into a new `claude/.claude/hooks/_resume-continuity-lib.sh`. The announce hook and the three resume scripts source it after `_lib.sh`, and `_lib.sh` never sources it. The new library first checks that the three core functions it calls are defined, and fails its own source otherwise. Its direct tests move under a name that `select-tests.py` maps to it. A new test file pins the source-time check, that `_lib.sh` alone defines nothing from the cluster, and how each consumer behaves when the library is removed or empty. The PR records #1436's five metrics as Verification describes.

Alternatives weighed:
- **The library under `claude/.claude/scripts/`, beside three of its four consumers.** Set aside: #1436 picks `hooks/` because every later hook-consumed cluster needs that mechanism (row 15), and a hooks-directory helper registers by naming rule with no test edit (row 8).
- **Keeping the test file's name, or adding a `TEST_OVERRIDES` entry.** See M5.
- **Extending the benchmark to read a third file instead of dropping its row.** See M7.
- **A consumer-side `declare -F` check instead of one in the library.** See M2.
- **An announce that reports a failed library source.** See M4.

**Assumption ledger**

**Root:** Every hook that sources `_lib.sh` parses the resume-continuity cluster, which only one informational hook and three scripts call (rows 1, 4). #1436 asks for a pilot that moves it into a sibling only those consumers source, and that records whether the move pays off for #1117's gate (row 15).

**Givens:**
- G1. Bash fixes three sourcing facts:
  - A sourced file runs in its caller's shell, under the caller's `set` options.
  - A top-level `return N` in a sourced file ends that source with status N before any later line runs.
  - `declare -F` given several names fails when any one is undefined.

  Reason: bash defines this behavior. The `declare -F` case was probed this session, and `test_shell_lib_function_liveness.py:180-189` relies on the top-level `return`.
- G2. On the supported layout, where `~/.claude/hooks` links into the checkout, a new file under `claude/.claude/hooks/` is live on `git pull`. On the unsupported legacy layout, a real directory of per-file links, it stays unlinked until the installer that stows that config directory reruns, as `docs/hooks.md` § "Gate deadlock recovery" says. Reason: GNU Stow's folding and each user's existing layout impose it (#1117's "Stow" bullet; `README.md` § "Updating after git pull"; `docs/hooks.md:585-589`).
- G3. Whether further clusters move, and what saving justifies a move, is decided under #1117's gate by the engineer, who has not set that bar. Reason: the engineer owns the gate (#1117, "Gate for moving clusters beyond the pilot", item 4).
- G4. CI's `tests` check is the only whole-suite run. Agents run `select-tests.py` locally and do not widen it by hand. Reason: `CLAUDE.md` § "Commands" sets this.

**Mechanisms:**
- **M1. The move.** Cut `_lib.sh` from the blank line after `_lib_review_ledger_path` through the end of the file. The cut holds the twelve functions from `_lib_resume_context_tmpdir_root` to `_lib_sanitize_for_terminal`, their header comments and the four `_LIB_RESUME_CWD_*` assignments. The library holds them byte for byte and in the same order. The scalars therefore still sit directly above `_lib_continuity_file_resume_cwd`, whose header documents them. They also sit below M2's check. `_LIB_PENDING_CONTINUITY_FILES` stays assigned only at call time. Nothing else leaves the core. `_lib_sanitize_for_terminal` moves with the rest because no hook calls it. The seams rule's `_lib.sh` step needs two hooks, so it does not hold the function (row 25).
  - The library is mode 644 and starts with `#!/usr/bin/env bash`, like `_data-file-lib.sh`.
  - Its header comment states two facts: its consumers source it after `_lib.sh`, and `_lib.sh` never sources it.
  - The moved header of `_lib_resume_context_index_dir` names the renamed test file (M5). It is the one moved line that changes.

  anchors: row1, row3, row5, row15, row25
- **M2. Source-time check.** The library's first statement, before any assignment or definition, is one `declare -F` of `_lib_capped`, `_lib_jq` and `_lib_passes_path_char_allowlist`, with its stdout discarded. When it fails, the library prints one fixed stderr line naming itself and those three functions, and returns 1, so a failed check defines nothing. That branch expands no variable and uses no `local`, so it behaves the same under `set -uo pipefail` and `set -euo pipefail`. A successful source prints nothing. Lighter primitives:
  - **No check:** a stale core makes the moved functions return 127 with empty output, the failure #1436 step 3 names (row 15).
  - **A consumer-side `declare -F` of the core functions:** four copies where one suffices, two of them in consumers that call none of the three (row 22), and nothing makes a fifth consumer add one.
  - **A consumer-side `declare -F` of a library function**, as `deny-data-file-reads.sh:135` does for a gate: it would also catch an empty library, which M2 cannot. Each consumer already stops or degrades safely on an empty library (row 27), and M6 pins that, so four copies would add no protection.

  anchors: row2, row13, row15, row22, row27, G1
- **M3. Sourcing, with no new fork.**
  - `announce-resume-command.sh`: `if ! . "${0%/*}/_resume-continuity-lib.sh" 2>/dev/null; then exit 0; fi`, placed after the `_lib_passes_path_char_allowlist "$FILE_PATH" || exit 0` line and before `resolve_worktree_state`, so only a continuity-file write loads the library.
  - `resume-context.sh` and `find-consumed-continuity-file.sh`: store `SCRIPT_DIR=$(dirname "$0")` once, the name and form `resume-context-same-session.sh:38` already uses, and source `_lib.sh` and the library through it. Each script still forks once.
  - `resume-context-same-session.sh`: source the library through its existing `SCRIPT_DIR`, directly after its `_lib.sh` line.
  - Each script's new source line carries a `# shellcheck source=../hooks/_resume-continuity-lib.sh` directive, as its `_lib.sh` line does.
  - If #1435 has merged by implementation time, each script's library line copies the form its `_lib.sh` line then has, and no `SCRIPT_DIR` is added. No script gains a fork either way.

  anchors: row4, row6, row7, row8
- **M4. Announce hook on a failed library source.** It exits 0 with no output, the posture its header gives a missing `_lib.sh`, and the header's fail-posture list gains the library. Its source line discards stderr, as its `_lib.sh` line does, so M2's line reaches a user only through the three scripts.
  - The silence hides no working route. In that state the file's own §7 or §7.5 command runs `resume-context.sh`, `/resume-context` runs `resume-context-same-session.sh`, and both stop at the same source (M6).
  - The plan relies instead on two facts. The state arises only on the unsupported legacy layout or from a damaged or mid-pull checkout (G2). The `CHANGELOG.md` entry points the legacy-layout user at the recovery (M8).
  - An announce that reports the failure was set aside. It adds an output path to a hook whose documented posture is silence, and in the unlinked state the shell `resume-context` already stops with bash's error naming the library path (M6).
  - The silence stays a session default (rows 16, 21).

  anchors: row6, row16, row21, G2
- **M5. Existing tests.**
  - Rename `claude/.claude/hooks/tests/test_lib_resume_context.py` to `test_resume_continuity_lib.py` with `git mv`, so a change to the library selects its direct tests by name (row 10).
    - Its 16 inline sites source `_lib.sh` and then the library through one module-level prefix.
    - Its two `_run_lib_call` calls prepend a source of the library to their call string, so the shared `_run_lib_call` stays unchanged.
    - Its three index-directory guard negatives (`:107`, `:134`, `:145`) assert exit status 1, the guard's own `return`, so a 127 from a missed source cannot pass them (row 24).
    - Its module docstring, the docstring that cites `resume-context.sh`'s source order (`:168`) and the stderr comment (`:390`) name the library. Class names stay.
    - The importers `test_continuity_glob_parity.py` and `test_resume_command_template_contract.py` import from the new name. The new name replaces the old in `test_resume_command_template_contract.py`'s docstring, `test_announce_resume_command.py`'s docstring (`:1110`) and `test_find_consumed_continuity_file.py`'s comment (`:154`).
  - The library's path constant:
    - `claude/.claude/hooks/tests/_lib_sh_helpers.py` defines it once, beside `_LIB_SH`;
    - `test_find_consumed_continuity_file.py` imports it the way `test_config_parser_parity.py:19` imports a hooks-tree module;
    - that file's `[ -O "$dir" ]` source-grep pin reads the library;
    - the comment at `_lib_sh_helpers.py:69` names the library as `_lib_transcript_worktree_binding`'s home.
  - In `test_announce_resume_command.py`'s `_run_hook_with_stubbed_file_target`, the stub `_lib.sh` keeps only its source of the real one. A stub library beside it sources the real library and then redefines `_lib_continuity_file_resume_cwd`. `.claude/rules/bash-unit-test-seams.md` already names this hand-built-directory case.
  - Three on-disk names get one test-side home: the index directory and the `consumed.<day>.tsv` day-file (rows 28, 29), and the destination's `resume-context.` prefix (rows 31, 32):
    - `_lib_sh_helpers.py` spells each out once rather than deriving it from the library or the scripts, which write them outside the test process. It holds:
      - the index-directory helper;
      - a day-file helper that composes the path for a given day and defaults to today's UTC date, and the day-file glob built from that helper;
      - the destination prefix, and one function that lists, sorted, the destinations directly under a tmpdir root.
    - `test_resume_context.py`, `test_consume_durable_continuity_file_on_read.py`, `test_find_consumed_continuity_file.py`, `test_resume_continuity_lib.py` and `test_resume_continuity_lib_bootstrap.py` take the index-directory and day-file names from there and spell neither. `test_resume_context.py` drops its own `_index_dir` and `_day_file` and imports the helpers the way `test_find_consumed_continuity_file.py` does. The `_day_file` of `test_find_consumed_continuity_file.py` keeps only its own default day.
    - Every code site row 32 counts takes the prefix from there:
      - the destination listings of `test_resume_context.py` and `test_consume_durable_continuity_file_on_read.py`, and `moved_copies` in `test_resume_context_same_session.py`, call the shared listing function;
      - `test_resume_context.py`'s shim pattern, hint assertion, basename check and basename length compose from the prefix;
      - the index-row destinations `test_find_consumed_continuity_file.py` writes compose from it too. Row 31's question did not count them, but `find-consumed-continuity-file.sh` rejects a row whose destination lacks the prefix, so they spell the value row 31 moves;
      - `test_resume_context_same_session.py` imports from the shared home the way `test_find_consumed_continuity_file.py` does.
    - The matrix row (`test_cursor_adapter_gate_matrix_arms.py:251-252`) builds its destination regex from the shared prefix and its index-directory regex from the shared index-directory helper, each escaped. The index-directory regex accepts the directory and one child whose name matches the shared day-file glob, which `fnmatch.translate` turns into a regex. The row therefore spells no day-file name and still flags any other file the hook leaves in the index directory (row 35).
    - The two hooks-tree files, `test_consume_durable_continuity_file_on_read.py` and the matrix file, import from the shared home with `from ._lib_sh_helpers import`, the relative form `.claude/rules/test-tree-packaging.md` requires in a packaged test tree.
    - The day-file checks at `test_resume_context.py:407-408` and `:1249` match through the shared glob. A renamed day-file then fails every positive read of the index, so the negative glob at `:1249` cannot pass vacuously unnoticed.
    - The module docstring of `_lib_sh_helpers.py` covers the resume-continuity library's tests and `resume-context.sh`'s on-disk names besides `_lib.sh`'s tests. The comment above the names states only that the library and the scripts write them outside the test process.
    - The exact size rows of `test_resume_context.py` and `test_resume_context_same_session.py` follow their new counts (M7, rows 30, 32).
  - Set aside:
    - **Keeping the old name.** Every later library-only change would leave the direct tests out of the local run. The rename has the opposite cost: a change to `_lib_capped`, `_lib_jq` or `_lib_passes_path_char_allowlist` no longer selects these tests locally, so only CI runs them then (G4), and metric 2 records that.
    - **A `TEST_OVERRIDES` entry.** It is a registry edit, which metric 2 aims to avoid.
    - **`helpers.py` as the home of the constant and the on-disk names**, which the scripts tree imports with no path edit. It would edit a file #1436 step 4 expects untouched and change its exact size row (row 34). It is also in `_NO_FAN_OUT_NAMES` (row 23), so a later edit to the names there would select none of their tests. The chosen home's cost runs the other way: M5's four new importers take an edit to `_lib_sh_helpers.py` past `select-tests.py`'s cap, so some importers then run only in CI (row 34, metric 2).
    - **A new test module holding only the three names**, which only their tests would import. An edit to it would select just them, but it adds a file to the approved Critical files to close a selection edge that CI's run covers (G4).
    - **The directory-plus-any-child shape of the three other directory rows** for the matrix's index directory (row 32). It would stop the matrix flagging a file other than a day-file there, and the shared glob already gives the child pattern (row 35). A day-file regex kept beside the glob in the shared home would spell the name there twice.

  anchors: row9, row10, row11, row15, row23, row24, row28, row29, row30, row31, row32, row34, row35
- **M6. New `claude/.claude/hooks/tests/test_resume_continuity_lib_bootstrap.py`.** Its name also satisfies the named-test check for the new source (row 10).
  - **Source-time check.** Each of three cases runs in each of the consumers' two shapes.
    - The cases:
      - A shim `_lib.sh` that sources the real one and then drops one of the three core functions, in the shape of `test_deny_data_file_reads.py:117-121`, makes the library's source return 1 with exactly M2's line on stderr.
      - With no `_lib.sh` sourced at all, the source also returns 1 with that line.
      - After the real `_lib.sh`, the source returns 0 and prints nothing.
    - The shapes:
      - `set -uo pipefail` with a guarded source, as the announce hook has (row 6). Only a guarded source lets the shell run on after a failure. So only this shape also asserts that each failed source left the shell's `declare -F` list as it was, and that the shim left the other two core functions defined.
      - `set -euo pipefail` with a plain `. lib`, as the three scripts have (row 7), with the exit status and stderr read from the subprocess. A guarded source suspends `-e` inside the library, so this shape never guards its source.
  - **The core never sources the library.** A shell that sources the real `_lib.sh` alone has none of the twelve functions declared and none of the four scalars set. A shim `_lib.sh` that sources the real one and then the library is a permanent seeded control, which the same check must flag. The check cannot see a source inside a core function that no test calls.
  - **Blast radius (metric 3).** One builder in this module links the four consumers, `consume-durable-continuity-file-on-read.sh` and `deny-env-reads.sh` into one `isolated_home` config directory, with each script's other sourced libraries beside it. Every arm sets `RESUME_CONTEXT_TMPDIR` to a mode-0700 directory under `tmp_path`. A runner in this module returns each run's exit status, stdout and stderr.
    - The library takes two states, the two `test_deny_data_file_reads.py:124` pins. Each unlinks the `isolated_home` link first and never writes through it (`:104-114`):
      - `removed`: no file;
      - `empty`: a file that sources with status 0 and defines nothing.
    - No state stubs a library whose source returns non-zero. Such a library gives a consumer's source line the same failing status as `removed`, and the source-time cases and the announce stale-core arm already pin M2's own failure.
    - Every consumer arm is a differential inside one fixture. The same call with the library linked gives the baseline result named below, and each state must lose that result.
    - The announce hook, on a continuity-file write whose baseline announces the `/resume-context` slash route:
      - `removed`: exit 0 with no output;
      - `empty`: exit 0 with no slash route;
      - a stale core, where a `_lib.sh` shim drops `_lib_capped`: exit 0 with no output. Only `_lib_capped` reaches M2 here, because the hook calls `_lib_jq` and the allowlist before it sources the library.
    - `resume-context.sh --consume-only` on a pending file, whose baseline moves it, writes an index row and prints the destination: each state exits non-zero, prints none of the baseline stdout, leaves the file in place and writes no index row.
      - The baseline recognizes the printed destination as an existing file directly under the tmpdir root. It spells no part of the destination's `mktemp` name, which `test_resume_context.py` also spells (row 29).
    - `resume-context-same-session.sh` on that file's name, and `find-consumed-continuity-file.sh` with no argument over one consumed copy: each state exits non-zero and prints none of the baseline stdout.
    - In the `removed` state, each of the three scripts' stderr also names the library path.
    - The consume hook and `deny-env-reads.sh` run in `removed` only:
      - `consume-durable-continuity-file-on-read.sh`, on a Read of a pending file whose baseline consumes it and reports the destination, exits 0 with no output and leaves the file in place. Its `|| DEST=""` (`:132`) treats every non-zero child status alike, and the `resume-context.sh` arms pin that child's non-zero exit in both states.
      - `deny-env-reads.sh`, which does not consume the library, keeps its baseline result: it denies a `.env` Read with its own reason, not `could not source _lib.sh`, and allows a benign Read. It is a control, and the "core never sources the library" cases pin the direct way the library could reach it.
  - **Announce placement.** A replacement library that records its own load in a marker file, then sources the real one, is loaded for a continuity-file write and not for a write to another path (M3).

  anchors: row4, row6, row7, row13, row15, row27, row29, G1
- **M7. Registry edits the move forces.**
  - In `code-file-size-exceptions.toml`, the ceilings of `_lib.sh` and of each edited file that has a row take the values `test_code_file_size.py` prints. The renamed test file's row moves to its new path and keeps `split pending`.
  - Drop the `resume-context` row from `scripts/dev/lib-source-cost-clusters.psv`, as row 19 keeps in scope. Its span leaves `_lib.sh`, so the script would stop on it. The script's header names the before run's interleaved `minus-<cluster>` row as the estimate for a pair of runs that no loop interleaves.
  - Set aside: extending the script to read the library would change #1433's tool for a comparison its reading rule already covers.
  - The table edit selects no test locally, since `.psv` is not a named-source suffix (row 23). `test_lib_source_cost.py`'s smoke test therefore runs only in CI, and Verification step 8's after run also stops if the table names a span `_lib.sh` lacks.

  anchors: row11, row12, row19, row23, row30
- **M8. Text and records.**
  - Living text that names `_lib.sh` as a moved symbol's home names the library instead: `announce-resume-command.sh:88`, `resume-context.sh:149`, `docs/hooks.md:213` (two mentions), `docs/scripts.md:604`, `:625` and `:689`, and `docs/skills.md:43`.
  - `docs/scripts.md:618` also names the library among what the shell `resume-context` shares with the slash script.
  - `.claude/rules/bash-unit-test-seams.md`'s preference list gains a step with these facts:
    - it applies to a helper whose consumers are one hook plus scripts, which the two-hook `_lib.sh` step does not reach;
    - the helper goes in a `_<topic>-lib.sh` under `claude/.claude/hooks/`;
    - each consumer sources it after `_lib.sh`, and `_lib.sh` never sources it;
    - a hook that fails to load it acts by its hook class:
      - an informational hook may exit 0;
      - a gate denies, as `deny-data-file-reads.sh` does, when the source fails and also when a library function is undefined after a clean source. The library's own source-time check of the core functions does not cover the second case.
  - The rules file's "Already-seamed libs" list gains the library and its two test files.
  - A `CHANGELOG.md` entry under Unreleased (row 18) states these facts:
    - the helpers now live in the new library, which only the announce hook and the three resume scripts load;
    - it is live on `git pull` on the supported layout (G2);
    - on the unsupported legacy layout a pull leaves it unlinked, and until it is linked:
      - the scripts that `resume-context`, `/resume-context` and `find-consumed-continuity-file.sh` run stop at the library's source line;
      - a written continuity file gets no announcement;
      - a continuity file that is read stays pending;
    - the recovery is the `ls` check in `README.md` § "Updating after git pull", run on `hooks/_resume-continuity-lib.sh` and cited rather than restated, as the `durable-text` entry (`CHANGELOG.md:119`) cites it.
  - #1744's entry for `_data-file-lib.sh` is the entry's precedent (row 13).

  anchors: row13, row14, row15, row18, G2
- **M9. Metrics.** The PR records metrics 1 to 5 as Verification describes.

  anchors: row12, row15, row26, row34, G3, G4

**Rows:**
1. The cluster is twelve functions, `_lib_resume_context_tmpdir_root` through `_lib_sanitize_for_terminal`. It also holds the scalars `_LIB_RESUME_CWD_UNUSABLE`, `_LIB_RESUME_CWD_TAIL_BYTES`, `_LIB_RESUME_CWD_LINE_TOKEN` and `_LIB_RESUME_CWD_NORMALIZED`, assigned at source time directly above `_lib_continuity_file_resume_cwd`, and the array `_LIB_PENDING_CONTINUITY_FILES`, assigned only inside `_lib_collect_pending_continuity_files`. It runs from the header comment after `_lib_review_ledger_path` to the end of the file. [verified: `_lib.sh:6048-6521`; definitions at `:6054-6509`, scalars at `:6278-6281`, array at `:6465-6467`]
2. The cluster's code calls three core functions: `_lib_capped`, `_lib_passes_path_char_allowlist`, and `_lib_jq`, which `_lib_transcript_worktree_binding` calls at `_lib.sh:6218`. It reads no core global. The Context and #1436 list only the first two. [verified: symbol scan of the span's non-comment lines]
3. No line of `_lib.sh` outside the span names a cluster symbol. [verified: scan of `_lib.sh:1-6047`]
4. The non-test files that name a cluster symbol are `announce-resume-command.sh`, `resume-context.sh`, `resume-context-same-session.sh` and `find-consumed-continuity-file.sh`. `consume-durable-continuity-file-on-read.sh` runs `resume-context.sh --consume-only` through `_lib_capped_for`. When that call fails, the hook emits nothing and exits 0. [verified: `git grep -l` over the repository; `consume-durable-continuity-file-on-read.sh:129-147`]
5. Outside the cluster, only `announce-resume-command.sh` (`:216-221`) and `resume-context-same-session.sh` (`:84`, `:193`, `:216`) read the moved globals. [verified: `git grep`]
6. The announce hook runs under `set -uo pipefail`, exits 0 with no output when `_lib.sh` fails to source, and lists that case in its header's fail posture. Its path filter ends with the allowlist check at `:173`, and its first cluster call runs at `:192`. [verified: `announce-resume-command.sh:56-58`, `:149-153`, `:167-192`]
7. The three scripts run under `set -euo pipefail` (`resume-context.sh:137`, `resume-context-same-session.sh:36`, `find-consumed-continuity-file.sh:60`), so a failed source stops each before its own work. [unverified: a probe was denied by the reviewer-tree-mutation hook; M6's blast-radius cases pin it]
8. A `_`-prefixed `.sh` file in `claude/.claude/hooks/` registers by naming rule. [verified: reads]
   - `is_helper_library` and `helper_libraries` (`helpers.py:406-412`) drive `build_isolated_hook` and `symlink_hooks_lib_chain` (`helpers.py:1353-1374`, `:2863-2877`), and `isolated_home` uses the latter (`hooks/tests/conftest.py:646-655`).
   - The liveness test sources `_lib.sh` before each other helper library (`test_shell_lib_function_liveness.py:148-154`).
   - The sourcing check accepts a `${0%/*}` source beside the library and any directory part ending in `/hooks` (`test_helper_library_sourcing.py:35-66`).
   - `_LIB_SOURCE_LINE_RE` matches only `/_lib.sh"` source lines (`test_hook_alignment.py:2810`).
9. Test sites. [verified: reads]
   - Needing edits: the 16 inline `. {_LIB_SH}` sites and the two `_run_lib_call` calls (`:1339`, `:1353`) in `test_lib_resume_context.py`, where `_run_lib_call` is shared with other modules (`_lib_sh_helpers.py:134-136`); the stub `_lib.sh` at `test_announce_resume_command.py:163-183`; and the source-grep pin at `test_find_consumed_continuity_file.py:503`.
   - Needing none: `test_resume_context_same_session.py:1764` sources `_lib.sh` only for `_lib_passes_path_char_allowlist`, which stays, and `test_consume_durable_continuity_file_on_read.py` builds its hooks directory with `symlink_hooks_lib_chain` (`:57-73`). — superseded by row28: `test_consume_durable_continuity_file_on_read.py` among the files needing no edit — superseded by row31: `test_resume_context_same_session.py` among the files needing no edit
10. `select-tests.py` maps a source to tests by file name. `_resume-continuity-lib.sh` yields the key `test_resume_continuity_lib`, which matches `test_resume_continuity_lib.py` and `test_resume_continuity_lib_<seam>.py`. `test_lib_resume_context.py` matches `_lib.sh`'s key `test_lib` (`_named_tests.py:250-283`). A hooks source with neither a named test nor an override fails `test_every_hook_and_script_has_a_named_test_or_an_override` (`test_named_tests.py:417-438`). [verified: reads]
11. `code-file-size-exceptions.toml` holds exact ceilings for `_lib.sh` (`:48-51`), `test_announce_resume_command.py` (`:68-69`) and `test_lib_resume_context.py` (`:150-153`, `split pending`). [verified: read]
12. The cluster table's file field accepts only `_lib.sh` or `_config.sh` (`lib-source-cost-clusters.psv:3`), and its `resume-context` row is `:8`. The smoke test expects one span per real row (`test_lib_source_cost.py:171-194`). The script's header gives the reading rule for a pair of runs that no loop interleaves (`scripts/dev/lib-source-cost.sh:12-16`), and says to read `dirname=` and `commit=` before posting a report (`:9`). [verified: reads]
13. Precedents. [verified: reads]
    - `_data-file-lib.sh` (#1744) is a consumer-sourced hooks-directory library. Its consumer checks it with `declare -F` (`deny-data-file-reads.sh:133-137`), its test class replaces its link without writing through it (`test_deny_data_file_reads.py:98-144`), and its `CHANGELOG.md` entry carries a legacy-layout note (`:126`).
    - The liveness test seeds a library whose first line is `declare -F _lib_jq >/dev/null || return 1` (`test_shell_lib_function_liveness.py:180-189`).
14. Living text naming `_lib.sh` as a moved symbol's home is at M8's sites and in M5's test comments. Every other match is a dated record, read-only under Scope discipline Axis 3: two files under `docs/design-decisions/`, one under `docs/reports/`, past `CHANGELOG.md` entries and files under `.claude/plans/`. [verified: `git grep`]
15. #1436 sets scope steps 1 to 5 and metrics 1 to 5, including the fixture set metric 5 enumerates and the aim of zero registry edits in metric 2. [verified: #1436's issue body, read this session]
16. Three choices in the Context are the session's defaults, not engineer decisions: dropping the benchmark row, a silent announce on a failed library source, and no shellcheck metric. M7 and M4 adopt the first two on the grounds they cite. Out of scope keeps the third on a different ground than the Context gives. [unverified: session proposals with no engineer answer this session] — superseded by row19: dropping the benchmark row as a session default — superseded by row21: that Out of scope's ground for no shellcheck metric differs from the Context's
17. The rename of `test_lib_resume_context.py` to `test_resume_continuity_lib.py` and its knock-on edits stay in this plan's scope. anchors: root [engineer-verified: "Rename the direct test file"]
18. The `CHANGELOG.md` entry stays in this plan's scope. anchors: root [engineer-verified: "CHANGELOG.md entry"]
19. Dropping the benchmark's `resume-context` row stays in this plan's scope. anchors: root [engineer-verified: "Drop the benchmark's resume-context row"]
20. This plan goes ahead at its `Projected diff:` without a split. anchors: root [engineer-verified: "Proceed anyway"]
21. Two Context defaults stay session proposals with no engineer decision: the silent announce on a failed library source (M4), and the least legacy-layout text that is correct (G2, M8). Asked to choose between printing one line and staying silent in that state, the engineer chose neither option, said the session was overengineering, and asked how a pull on an older layout is possible at all. The session reads that, in its own words, as asking for no new output path and no more text than correctness needs. The Context and Out of scope now give the same reason for no shellcheck metric. [unverified: the session's reading of an answer that named neither option]
22. Of the four consumers, `resume-context.sh` and `find-consumed-continuity-file.sh` call none of `_lib_capped`, `_lib_jq` and `_lib_passes_path_char_allowlist`. `resume-context-same-session.sh` calls only the allowlist, and the announce hook calls all three. [verified: grep of each consumer's non-comment lines]
23. Selection facts. [verified: reads; `git grep -l _lib_sh_helpers -- '*.py'`]
    - The comment at `_lib_sh_helpers.py:69` names `_lib.sh` as `_lib_transcript_worktree_binding`'s home, so the move must edit that file.
    - 49 Python files name `_lib_sh_helpers`, and `select-tests.py` caps a run at 50 test files (`:54`).
    - `helpers.py` is in `_NO_FAN_OUT_NAMES` (`_named_tests.py:22`).
    - `.psv` is not a named-source suffix, and only `config-keys.psv` has an override (`_named_tests.py:20`, `:103`). — superseded by row34: 49 as the count of files naming `_lib_sh_helpers` once this diff lands
24. `_lib_resume_context_index_dir` returns 1 on each guard failure (`_lib.sh:6098`, `:6105`). Its three guard negatives in `test_lib_resume_context.py` assert only a non-zero status (`:107`, `:134`, `:145`). [verified: reads]
25. No hook calls `_lib_sanitize_for_terminal`. Its non-test callers are `resume-context.sh` and `find-consumed-continuity-file.sh`. `.claude/rules/bash-unit-test-seams.md` puts a helper in `_lib.sh` once two or more hooks need it. [verified: `git grep -l` outside test directories; read]
26. Benchmark facts. [verified: reads]
    - `lib-source-cost.sh` defaults to 200 iterations and 3 repetitions (`:29-30`).
    - Its header line prints `bash`, `system`, `machine`, `dirname`, `commit`, `lib_blob`, `config_blob`, `iterations` and `repetitions` (`:151-152`).
    - `commit=` names the live HEAD and says nothing of uncommitted edits, while the blob ids name the measured bytes (`:81`, `:88-89`).
    - `full`'s reference is its own run's `baseline` (`_lib-source-cost-lib.sh:361`).
27. Each consumer's outcome under a library that sources with status 0 and defines nothing. [verified: reads; M6 pins each]
    - `resume-context.sh` and `find-consumed-continuity-file.sh` stop under `set -e` at their first cluster call, a command-substitution assignment, before any move, index write or stdout line (`resume-context.sh:257`, `find-consumed-continuity-file.sh:66`).
    - `resume-context-same-session.sh` stops at `collect_pending` (`:453`, `:83`).
    - The announce hook gets an empty verdict, so it cannot take the slash route (`announce-resume-command.sh:224`, `:234`).
28. `claude/.claude/scripts/tests/test_resume_context.py` and `claude/.claude/hooks/tests/test_consume_durable_continuity_file_on_read.py` join this plan's Critical files, and their own copies of the index directory name and the `consumed.<day>.tsv` day-file name move onto the shared test helpers in this PR. anchors: root [engineer-verified: "Fix them in this PR"]
29. Where the on-disk names are spelled. [verified: `git grep` and reads of the working tree]
    - The library spells the index directory (`_resume-continuity-lib.sh:49`). `resume-context.sh` names the day-file by the UTC date of its stamp (`:177`), and `find-consumed-continuity-file.sh` globs it (`:93`).
    - `_lib_sh_helpers.py` holds the day-file glob and the index-directory helper (`:44-49`), which this PR's staged edits add and HEAD lacks. Its module docstring scopes it to tests that exercise `_lib.sh` (`:1`).
    - `test_resume_context.py` holds its own `_index_dir` and `_day_file` (`:1008-1015`), which compute today's UTC date. It also spells the glob (`:316`, `:1249`), the day-file prefix (`:407`) and fixed-day names (`:1431`, `:1434`, `:1462`, `:1554`).
    - `test_consume_durable_continuity_file_on_read.py` spells both names and computes today's UTC date (`:165-166`).
    - `test_find_consumed_continuity_file.py`'s `_day_file` spells the day-file name (`:30-31`).
    - `test_resume_continuity_lib_bootstrap.py:347` spells the destination's `mktemp` prefix `resume-context.`, which `test_resume_context.py` spells at 21 sites.
30. `code-file-size-exceptions.toml` holds an exact `split pending` ceiling for `test_resume_context.py` equal to its line count, 1621 (`:341-343`). `test_consume_durable_continuity_file_on_read.py`, `test_find_consumed_continuity_file.py` and `_lib_sh_helpers.py` have no row and sit under the 1000-line limit. [verified: read; `wc -l`; `test_code_file_size.py:366-367`]
31. `claude/.claude/hooks/tests/test_cursor_adapter_gate_matrix_arms.py` and `claude/.claude/scripts/tests/test_resume_context_same_session.py` join this plan's Critical files. In this PR, the matrix regex's index-directory and day-file spellings move onto the shared test helpers, and so does the destination's `resume-context.` prefix, spelled in `test_resume_context.py`, `test_consume_durable_continuity_file_on_read.py`, `test_resume_context_same_session.py` and that regex. anchors: root [engineer-verified: "Both now"]
32. Where the destination prefix is set, read and spelled. [verified: `git grep` and reads of the working tree]
    - `resume-context.sh` sets it in its `mktemp` template (`:339`) and prints it in its not-found hint (`:305`).
    - `find-consumed-continuity-file.sh` accepts an index row only when the destination's basename carries it (`:112-116`).
    - `resume-context-same-session.sh`'s `is_usable_destination` does not read it (`:256-264`).
    - `test_resume_context.py` spells it at 21 code sites. 17 list the destinations under the tmpdir root, and the others are a shim pattern (`:65`), the hint assertion (`:118`), a basename check (`:396`) and the basename length (`:1031`).
    - `test_consume_durable_continuity_file_on_read.py` lists the destinations the same way (`:134`, `:163`, `:430`), and `test_resume_context_same_session.py`'s `moved_copies` globs them (`:266`).
    - `test_find_consumed_continuity_file.py` spells it in the 23 index-row destinations it writes (`:94` to `:489`), each of which needs it to pass the script's basename check. The question row 31 answers did not count them.
    - `test_resume_context_same_session.py` also gives it to stub destinations on 10 lines (`:1210` to `:1346`), which only a stub consumer prints.
    - The matrix row lists the destination, the index directory and its day-file as snapshot-key regexes (`test_cursor_adapter_gate_matrix_arms.py:251-252`). The three other directory rows match the directory and any one child (`:241`, `:245`, `:250`). The test asserts that a trigger makes only the listed writes (`:644-658`).
    - `code-file-size-exceptions.toml` holds an exact `split pending` ceiling for `test_resume_context_same_session.py` equal to its line count, 1939 (`:346-349`). The matrix file has 891 lines and no row.
33. This plan ships as one PR, without a split, at its `Projected diff:` of about 1,800 changed lines. The engineer gave it against that figure: the question put the plan's own projection at about 1,650 and reviewers' counts nearer 1,750 to 1,800, against a threshold of 400, and said row 20's answer had been given at about 1,300. anchors: root [engineer-verified: "Proceed anyway"]
34. Selection facts for `_lib_sh_helpers.py` once M5 lands. [verified: `git grep -l _lib_sh_helpers -- '*.py'` at HEAD and in the working tree; `select-tests.py:54`, `:69-77`, `:89-90`; `_named_tests.py:306-333`, `:360`; `code-file-size-exceptions.toml:486-489`; `wc -l`]
    - 49 files name it at HEAD and 51 in the working tree. Two are not test files, and they name it only in a docstring (`_cursor_payloads.py:3`) and a comment (`claude/.claude/tests/helpers.py:1701`). `select-tests.py` follows parsed imports, so it selects nothing through them.
    - M5 adds four test-file importers: `test_resume_context.py`, `test_consume_durable_continuity_file_on_read.py`, `test_resume_context_same_session.py` and the matrix file. An edit to `_lib_sh_helpers.py` then selects about 53 test files against the cap of 50, and `select-tests.py` reports `over-ceiling`.
    - Over the cap it keeps edited test files first, then those a narrower change selected, then the rest in path order, so hooks-tree importers come before scripts-tree ones. By the `git grep -l` count, a change to `_lib_sh_helpers.py` alone leaves three scripts-tree importers to CI, `test_resume_context.py` and `test_resume_context_same_session.py` among them.
    - `claude/.claude/tests/helpers.py` has an exact `structural exception` ceiling equal to its line count, 4707.
35. The shared day-file glob gives the matrix its child pattern. [verified: a `fnmatch.translate` probe under Python 3.14.10 this session, matching the backend reviewer's; read of `test_cursor_adapter_gate_matrix_arms.py:151-164`, `:247-255`]
    - `assert_no_effects` fails on any changed snapshot key that no listed pattern matches with `re.fullmatch` (`:151-164`).
    - `fnmatch.translate("consumed.*.tsv")` gives an anchored regex. Appended to the escaped index-directory key as an optional `/` child, it matches the directory key and a `consumed.2026-01-01.tsv` child, and rejects a `stray.lock` child and a `consumed.2026-01-01.tsv.tmp` child.
    - The probe did not run under the repository's interpreter. Verification step 11 checks the same keys there.

## Critical files

Create:
- `claude/.claude/hooks/_resume-continuity-lib.sh` (M1, M2).
- `claude/.claude/hooks/tests/test_resume_continuity_lib_bootstrap.py` (M6).

Rename and modify:
- `claude/.claude/hooks/tests/test_lib_resume_context.py` to `claude/.claude/hooks/tests/test_resume_continuity_lib.py` (M5).

Modify:
- `claude/.claude/hooks/_lib.sh` (M1).
- `claude/.claude/hooks/announce-resume-command.sh` (M3, M4, M8).
- `claude/.claude/scripts/resume-context.sh`, `claude/.claude/scripts/resume-context-same-session.sh` and `claude/.claude/scripts/find-consumed-continuity-file.sh` (M3, M8).
- `claude/.claude/hooks/tests/_lib_sh_helpers.py`, `claude/.claude/hooks/tests/test_announce_resume_command.py`, `claude/.claude/hooks/tests/test_continuity_glob_parity.py`, `claude/.claude/hooks/tests/test_resume_command_template_contract.py`, `claude/.claude/hooks/tests/test_consume_durable_continuity_file_on_read.py`, `claude/.claude/hooks/tests/test_cursor_adapter_gate_matrix_arms.py`, `claude/.claude/scripts/tests/test_find_consumed_continuity_file.py`, `claude/.claude/scripts/tests/test_resume_context.py` and `claude/.claude/scripts/tests/test_resume_context_same_session.py` (M5).
- `code-file-size-exceptions.toml` and `scripts/dev/lib-source-cost-clusters.psv` (M7).
- `.claude/rules/bash-unit-test-seams.md`, `docs/hooks.md`, `docs/scripts.md`, `docs/skills.md` and `CHANGELOG.md` (M8).

Reuse rather than reimplement:
- `isolated_home`, `build_isolated_hook`, `symlink_hooks_lib_chain` and `install_resume_context_script` for the isolated layout;
- `post_clear_hook_inputs`, `install_resume_context_stub`, `write_continuity_file`, `code_span_command` and `announced_route` (`claude/.claude/tests/helpers.py`) for the announce arm's slash-route baseline;
- `run_hook`, `run_hook_reason`, `read_input` and `write_input` for the `deny-env-reads.sh` arm and the payloads;
- `_run_lib_call` unchanged;
- the link-replacement and `_lib.sh`-shim shapes of `test_deny_data_file_reads.py`'s "Library bootstrap" tests.

`run_hook_advisory` cannot be M6's runner, because it maps silence and an advisory payload to the same `allow`.

Dispatch split: one `code-writer` dispatch covers every file above. The files share one library name, one path constant and one check line that the tests pin, so a split would restate that background in each prompt. Its verification is Verification steps 1 to 3, 6, 10 and 11. The session then runs steps 4, 5 and 7 to 9 after the dispatch and its review, and runs steps 10 and 11 again after every review-round fix.

Projected diff: about 1,800 changed lines, an estimate (row 33). About 960 are the byte-for-byte move (deleted from `_lib.sh`, added in the library), and about 230 are the three shared on-disk names (M5). The staged tree already holds 1,598 by `git diff --cached --numstat -M`, which lacks most of the names' edits.

## Verification

1. Stage the new library and `test_resume_continuity_lib_bootstrap.py` with `git add` before steps 2 and 3. `scripts/list-shell-files.sh` and the liveness and helper-sourcing tests read `git ls-files`, so an unstaged library is neither linted nor scanned.
2. `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py`, with its output sent to a new file in a `mktemp -d` scratch directory outside the worktree. Search the file for the runner's summary line.
   - The `_lib_sh_helpers.py` edit selects more importers than the cap, so the run reports `over-ceiling` and leaves the importers it drops to CI (row 34, G4). It keeps edited test files first, so confirm it holds `test_resume_continuity_lib.py`, `test_resume_continuity_lib_bootstrap.py`, `test_resume_context.py`, `test_consume_durable_continuity_file_on_read.py`, `test_find_consumed_continuity_file.py`, `test_resume_context_same_session.py` and `test_cursor_adapter_gate_matrix_arms.py`.
   - Run by hand no path it prints as left to CI.
   - `test_helper_library_sourcing.py`, `test_shell_lib_function_liveness.py`, `test_named_tests.py` and `test_lib_source_cost.py` are not selected for this diff, so only CI's run (step 7) covers them.
3. `scripts/venv-run.sh ruff check claude/.claude/ claude-skills/ plugins/ evals/` and `scripts/list-shell-files.sh | xargs -0 scripts/venv-run.sh shellcheck`, each to its own new file in the scratch directory. Confirm that `scripts/list-shell-files.sh` lists the library.
4. Two greps for metric 4:
   - a `git grep` of `claude/.claude/hooks/_lib.sh` for each moved function name finds none;
   - a `git grep -l` of the twelve function names and the five globals over `claude/` and `plugins/`, excluding test directories, lists only the library and the four consumers, and each consumer sources the library.
5. Move fidelity: the merge-base's `_lib.sh` lines 6048-6521, compared with the library from its first moved line to its end, differ only in the one moved comment line that names the renamed test file (M1, M5).
6. Mutation check, run by the `code-writer` dispatch before its final run of step 2. Run the bootstrap module once against each of two mutations, restoring the file after each:
   - the library without M2's check;
   - the announce hook without its failed-source `exit 0`.

   Each mutation must fail named cases, and the dispatch's report names them.
7. CI's `tests` check passes on the PR's head commit. Cite it for every whole-suite claim (G4).
8. The benchmark pair, run by the session on the committed head with a clean tree.
   - On one machine, run `scripts/dev/lib-source-cost.sh` twice, back to back, at its default `--iterations` and `--repetitions` (row 26).
   - The first run is in a temporary detached worktree at `git merge-base HEAD origin/main`, outside this worktree. Remove it afterwards, and confirm with `git worktree list` that it is gone.
   - The second run is in this worktree.
   - Each run starts in the background, as the script's usage text says (`lib-source-cost.sh:35`), with its output sent to its own new file in the scratch directory.
   - If either run is denied or fails, metric 1 is reported as not measured, with no figure taken from any other run. A run whose file holds no header line counts as failed.
   - When a later commit changes `_lib.sh` at the head or at the merge-base, run the pair again.
9. The PR body, written through `/pr-description`, reports the five metrics below.
10. One home for the on-disk names (M5). Run `git grep -n -E -e 'resume-context-index' -e 'consumed\\*\.[^a-z]' -e '"\\*\.tsv"' -e 'resume-context\\*\.([^s]|s[^h]|$)'` over `_lib_sh_helpers.py` and the seven test files M5 names for them.
   - `\\*` admits any number of backslashes, so a regex spelling with one or two counts. The third pattern catches the day-file suffix quoted on its own, as `.endswith(".tsv")` spells it today.
   - Positive control: `_lib_sh_helpers.py` matches the index-directory, day-file and prefix patterns.
   - Pass: every match outside `_lib_sh_helpers.py` is one of these kinds, and the report lists each match by file and kind:
     - a comment or docstring that describes a name to a reader (Out of scope);
     - a stub destination name in `test_resume_context_same_session.py` (Out of scope);
     - the continuity-file body text `Do not touch resume-context.` in `test_resume_continuity_lib.py`, which names no file.
11. Matrix day-file pattern (M5, row 35). Under `scripts/venv-run.sh python3`, the matrix row's index-directory pattern fullmatches the directory key and a `consumed.<day>.tsv` child key, and rejects a `stray.lock` child key and a `consumed.<day>.tsv.tmp` child key.

How each metric is recorded, and what the PR reports:
- **Metric 1, parse cost.** Read step 8's pair by the script header's rule (row 12), and cite no other run.
  - The pair is comparable only when both header lines share `bash=`, `system=`, `machine=`, `dirname=`, `config_blob=`, `iterations=` and `repetitions=`, and each run's `lib_blob=` equals the `_lib.sh` blob of the commit it measured (`git rev-parse <commit>:claude/.claude/hooks/_lib.sh`). Otherwise the PR reports the pair as not comparable, with no change or verdict.
  - The after run lacks the before run's `minus-resume-context` arm, so the two runs rotate different arm sets. The PR names that difference. `full`'s `cost_ms` subtracts its own run's `baseline` (row 26).
  - The change is the before run's `full` `cost_ms` minus the after run's, so a positive change is a saving.
  - The reported figure is that change, unless it misses the before run's `minus-resume-context` saving by more than the larger of the two `full` rows' `floor_ms`. Then the reported figure is that row's saving, as the header's rule says, and the PR gives both.
  - The pilot has a performance case only when the reported figure clears its own threshold:
    - a reported change must exceed the larger `full` `floor_ms`;
    - a reported row saving needs a positive `saving_ms` and the row's `verdict` `above`, because `verdict` tests the saving's absolute value (`lib-source-cost.sh:8`);
    - otherwise the PR reports no performance case, and the pilot stands on metrics 2 to 5.
  - The PR gives both header lines, with a `dirname=` value under the home directory replaced by a placeholder, and says whether the two `dirname=` values matched. It also gives each run's `full` `cost_ms` and `floor_ms`, the change, the before run's `minus-resume-context` saving, floor and verdict, and the reported figure with its verdict.
  - The PR states that the script prices sourcing `_lib.sh` alone, so the consumers' added source of the library is not measured.
- **Metric 2, registry cost.** From `git diff --name-status -M` against the merge-base, list every registry the diff edits. A registry here is a file that registers or lists sources for a tool: the size table, the benchmark table, `_named_tests.py`, a `settings.json` and the Cursor adapter's protected-file list. Every other edited test file or shared test helper belongs to metric 5.
  - Edits that register the library, aiming for none, with the registration points of rows 8 and 10 named as needing no edit.
  - Edits forced because code left `_lib.sh` or a file's line count changed: the size-table rows, each with its ceiling change, the benchmark row, and any edit CI forced that this plan did not foresee. Mark the rows of `test_resume_context.py` and `test_resume_context_same_session.py` as forced by the three shared on-disk names (M5), not by the move.
  - The selection edges the diff leaves to CI instead of registering:
    - a change to `_lib.sh` no longer selects the moved functions' direct tests (M5);
    - a change to a consumer alone does not select the bootstrap tests;
    - the benchmark table selects no test (M7);
    - M5's four new importers take a change to `_lib_sh_helpers.py` alone past `select-tests.py`'s cap, so the scripts-tree importers last in path order run only in CI (row 34).
- **Metric 3, blast radius.**
  - Name the blast-radius tests in `test_resume_continuity_lib_bootstrap.py` and what each shows (M6).
  - State that the consumers tested are the announce hook, the consume hook and the three scripts, and that no gate consumes the library.
  - State that the gate posture the rules file gains (M8) is `deny-data-file-reads.sh`'s, and that this pilot did not validate it.
- **Metric 4, nothing stranded.**
  - Report step 4's greps.
  - Cite CI's `tests` check (step 7), not step 2, for the liveness test. That test runs over every helper library, so it covers the moved functions (row 8).
  - State that no static check makes a consumer source the library. M6's baselines fail when one of the four consumers stops sourcing it, and nothing covers a fifth.
- **Metric 5, fixture churn.**
  - For each of the seven files #1436 enumerates, state whether the diff edits it and why.
  - List each test file or shared helper outside that set that the diff edits, with its changed-line count from `git diff --numstat -M` against the merge-base.
    - Label each file by what causes its edits: the move and rename, the three shared on-disk names (M5, the matrix regex included), which the move does not force, or both.
    - A file labelled both, such as `_lib_sh_helpers.py` and `test_find_consumed_continuity_file.py`, keeps its count undivided, and the PR says the two causes share its hunks. Give a total for each label.
  - For the tail cut, give the count on the same set, labelled as an estimate that was not measured. It rests on #1117's statement that tests and scripts load the whole file by default.

## Out of scope

- Renaming the moved functions and globals off their `_lib_` and `_LIB_` prefixes. #1436 asks for a move, and a rename would edit every call site, test and doc for no change in behavior.
- Replacing the scripts' `$(dirname "$0")` fork. #1435 owns it, and this plan adds no fork (M3).
- Any other cluster, the in-file reorganization, the guard widening and the `_config.sh` writer half, which #1436 excludes.
- Extending `scripts/dev/lib-source-cost.sh` to read a third file or to price a consumer's second source.
- A shellcheck-time metric. #1436 lists five metrics and this is not one of them.
- Detecting an empty or truncated library at source time. M2's third set-aside primitive gives the reason.
- A check that M2's list names every core function the library calls. A function it misses fails as M2's "No check" item describes, and row 2's scan is the list's source.
- Legacy-layout text in the living docs for the announce and consume hooks. The announce hook's docs entry defers its fail posture to the hook header, which M4 updates, and no living doc's statement becomes false.
- A layout self-check or a damaged-library note in the `CHANGELOG.md` entry. The README check the entry cites shows whether the library is linked, whatever the layout, and a damaged checkout threatens every hooks file alike.
- A merge condition on metric 1. Merging is the engineer's, and the PR body reports metric 1 before review.
- Splitting the renamed test file, which keeps its `split pending` row.
- The `_lib.sh:114` line citations at `resume-context.sh:282` and `test_resume_context.py:950`. They name `_lib_config_dir`'s location, not a moved symbol.
- `test_consume_durable_continuity_file_on_read.py`'s docstring (`:61-64`). It still holds, because the chain it names now includes the library.
- Comments and docstrings in `test_resume_context.py` and `test_find_consumed_continuity_file.py` that describe the index directory, the day-file format or the destination's name to a reader. They assert nothing, so a renamed name leaves no check passing on them.
- The names `test_resume_context_same_session.py` gives the stub destinations its stub consumer prints. `is_usable_destination` does not read the prefix (row 32), so those names are the tests' own input, not a value they must keep equal to the script's.
- A standing check that no later test file spells one of the three names again. Step 10 checks this diff only. Rows 28 and 31 ask for this PR's copies to move, not for a new convention that keeps them in one place.
- Adding the library to the Cursor adapter's `PROTECTED_HOOKS_FILE_NAMES` (`hook-shim.py:2071-2072`). That list holds the files gates source, and no gate sources the library.
- The dated records row 14 names.
- Recording the metrics on #1117 for its gate, and the go or no-go that follows. The engineer owns both (G3).
