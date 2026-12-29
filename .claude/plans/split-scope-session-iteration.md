# Move scoped session iteration and transcript counting out of scope.py

## Context

Move scoped session iteration, the helpers it depends on, and transcript scanning and counting out of `claude/.claude/scripts/transcript_analysis/scope.py` into its own module, with no behavior change.

Ask: "you know we're just gonna defer to CI at this point. proceed with sdlc" (carried from a handoff); "I wouldn't fold anything into your PR. It's already pretty big and almost fully reviewed." (carried from a handoff); "Ok 1631 is merged what's next" (carried from a handoff); "Yes and that sequence from the architect looks good and I'd tack on the side note about transcript analysis as well" (carried from a handoff); "Why don't you start another session with remote control activated to work on the gate fix and you continue with the architects sequence" (carried from a handoff); "1809 is merged" (carried from a handoff); "move scoped session iteration, its helpers, and transcript scanning and counting out of scope.py into a new session_scan.py, with no behavior change" — accepted via label "Yes, that's the goal"

`scope.py` is 1,517 lines (`wc -l` at `fe05c699`), over the repo's 1,000-line cap (`docs/design-decisions/code-file-line-limit.md`). `code-file-size-exceptions.toml` records it as "split pending", naming two remaining seams: scan-root and project scope, and scoped session iteration. The intended outcome is that session iteration and counting have their own module, `scope.py` shrinks by that code, and every command prints what it printed before.

Series: PR 1 (merged, #1809) moved branch attribution. PR 2 (this plan) moves scoped session iteration, the helpers it depends on, and transcript scanning and counting. `scope.py` is then measured again, and PR 3 moves scan-root and project scope only if the file is still over 1,000 lines. The `docs/transcript-analysis.md` split follows the `scope.py` PRs as a separate change. PR 3 and the docs split each get their own plan.

## Approach

Move the 35 names in three blocks of `scope.py` (lines 100-136, 258-782 and 1256-1407) into a new `transcript_analysis/session_scan.py`, and point every reader and every test patch at the new module. `scope.py` imports the new module and keeps no alias for the names it gave up. It ends near 800 lines, under the cap.

33 of the 35 definitions move byte for byte. `_iter_scoped_sessions` loses a default that no caller uses, and the docstring of `_redaction_ordinals` names its new home.

The tests of those functions move with them, including the nine that call `_resolve_project_scope` only to reach them. A test of what `_resolve_project_scope` or a command itself decides stays with that caller.

Paths below are under `claude/.claude/scripts/` unless they start at the repository root.

**Root problem:** `scope.py` is 1,517 lines against a 1,000-line cap, and it holds two jobs: resolving which roots and projects a command reads, and reading and counting the sessions in them.

**Givens:**

- G1. The 1,000-line cap and exact row ceilings. `docs/design-decisions/code-file-line-limit.md` owns them, and changing them is a decision outside this plan.
- G2. Each test goes in the file named for the code whose defect it would catch, and a new module's test file ships with the module. `.claude/rules/transcript-analysis-tests.md` owns this rule.

**Ledger:**

1. [verified: AST probe of every top-level name in scope.py and its uses] The 35 names use one name that stays, `_projects_dir`, in the `roots is None` default of `_iter_scoped_sessions`. Of the code that stays, only `_resolve_project_scope` uses moved names. It uses six. The merged PR 1 plan's claim that the moved code uses no staying name is therefore wrong for `_projects_dir`. — anchors: root
2. [verified: AST probe of every `_iter_scoped_sessions` call in the `.py` files under claude/, claude-skills/, plugins/, scripts/ and evals/] No call omits `roots`. Three test spies forward their arguments, and the production call they stand in for, `routing_guard.py:1139`, passes `[root]`. — anchors: row1
3. [verified: scope.py:5-11, 48-85; grep for `PROJECTS_DIR` under tests/] `_projects_dir` reads the reassignable global `scope.PROJECTS_DIR`. `cli.main()` assigns that global and over 100 test sites patch it, so it cannot leave `scope.py` cheaply. — anchors: row1 — superseded by row22: the count of patch sites
4. [verified: AST listing of package imports in scope.py, corpus.py, archived_sessions.py, branch_attribution.py and cwd_scope.py] From the package, the moved code uses only those four other modules, and none of them imports `scope.py`. The import can run one way, from `scope.py` to the new module. — anchors: row1
5. [verified: scope.py:333-354, 549-690; redaction.py:19; grep for `_root_index_for_path`] Two moved generators call `_redaction_ordinals`. `redaction.py` imports `scope.py`, so placing the function in `redaction.py` would close an import cycle. Every production module that reads `_root_index_for_path` also reads `_redaction_ordinals`. — anchors: row4
6. [verified: word-match grep for all 35 names over tracked `.py`, `.sh`, `.toml` and `.md` files] Outside `scope.py` and the tests, the readers are 26 package modules and `evals/review_bench/mine_review_rounds.py`. `ledger_rounds.py` and `review_ledger.py` read no other `scope` name in code. — anchors: root
7. [verified: grep for `scope's`, `from scope` and `scope.py`] Six code comments and docstrings outside the moved tests credit `scope.py` with moved code without using a `scope.<name>` prefix, so a prefix search misses them. `redaction.py:318` cites `scope.py` by line numbers that are already wrong. **Critical files** marks all seven. — anchors: row6 — superseded by row23: the count of sites
8. [verified: probe of `MonkeyPatch.setattr` on a module without the name; grep for `setattr(scope`, multi-line calls included] A patch of a name that `scope` no longer binds raises `AttributeError`. It succeeds, and changes nothing the code reads, when the patch passes `raising=False` or when the module has a `__getattr__` that answers for the name. One patch of a moved seam passes `raising=False`: the `open` patch in `tests/_transcript_archive_helpers.py:271`. — anchors: root
9. [verified: corpus.py's `read_session_file`; tests/test_transcript_analysis_branch_prefilter.py:72-85, 157, 176] `corpus.read_session_file` also calls `_read_session_file_partitioned`. The prefilter tests patch the by-name copy in the iterators' module, which is how they count only what the iterators read. — anchors: root
10. [verified: count of the three blocks with their blank lines] About 720 lines leave `scope.py`. The estimates that follow are about 800 lines for `scope.py` and 750 for the new module. — anchors: G1
11. [verified: AST listing of the `scope` names each test reads in the five affected test files] Tests that call moved functions directly make up most of `test_transcript_scope_scan.py`, `test_transcript_scope_archive.py` and `test_transcript_scope_ancestor_sessions.py`. In those three files, 12 tests only call `_resolve_project_scope`. `test_transcript_scope_worktree_admission.py` has four direct tests and `test_transcript_scope.py` has five, plus one that uses the cost report only to drive `_redaction_ordinals`. — anchors: G2
12. [verified: _named_tests.py] `select-tests.py` matches a module to its tests by file name, so tests left in a `test_transcript_scope_*.py` file would not run locally when `session_scan.py` changes. — anchors: G2
13. [verified: AST probe applying the prefix test's production rules] `audit_routing.py` and `pr_cost_export.py` meet those rules today and are not on its list. `scope.py`, `cache_rebuild.py` and `redaction.py` import siblings by name, so they cannot join it. — anchors: row6
14. [verified: AST probe of the three blocks] The moved code reads no transcript record field by key, so `docs/pr-cost.md`'s list of files whose record parsing a traceback can end in does not change. — anchors: row1
15. [unverified] The engineer selected the label "Widened PR 2, then re-measure (Recommended)" when asked what the remaining PRs should be after PR 1. A handoff carried this into the session. — anchors: root
16. [unverified] The option text behind that label, which a session wrote, gives PR 2 session iteration with its helpers plus transcript scanning and counting, and makes PR 3 depend on the re-measure. This plan follows it. — anchors: row15
17. [engineer-verified: "Proceed anyway"] This plan goes ahead at its `Projected diff:` without a split. — anchors: root
18. [engineer-verified: "Keep it (Recommended)"] Adding `audit_routing.py` and `pr_cost_export.py` to the module-prefix test's production list stays in this plan's scope. — anchors: row13
19. [engineer-verified: "Keep it (Recommended)"] Fixing the stale line citation at `redaction.py:318` stays in this plan's scope. — anchors: row7
20. [verified: read of each test's assertions in the five split test files] Nine tests call `_resolve_project_scope` only to reach moved code: four in `TestScopeBranches`, `test_empty_slugs_admit_nothing` and four in `TestThisRepoProjectDirCounts`. In those five files they hold the only checks that an unselected archived project is not read and that an empty `slugs` counts nothing. No test checks the `on_disk` count directly. — anchors: G2, row12
21. [verified: grep for `scope.<name>` over every name `scope.py` stops importing] Tests also read `_read_session_file_partitioned` through `scope`, at `test_transcript_analysis_branch_prefilter.py:79` and `test_transcript_period_cost.py:4510` and `:5734`. No other name that `scope.py` stops importing is read through it. — anchors: row9
22. [verified: AST count of `setattr` calls in tracked `.py` files] 81 test calls patch `PROJECTS_DIR`, which is still too many for `_projects_dir` to move cheaply. — anchors: row3
23. [verified: grep for `scope.py` and for the possessive and backticked forms of `scope`, moved tests included] More prose than row 7 lists credits `scope` with moved code: one test docstring, two doc passages, `scope.py`'s module docstring, and docstrings in four split test files. Four docstrings that stay in `scope.py` also name moved code as if it were local. **Critical files** marks each. — anchors: row7
24. [verified: AST probe applying the prefix test's production rules to every module not on its list] `author_outcome.py` and `reviewer_yield.py` also meet those rules and import `scope`. Neither reads a moved name. — anchors: row13

**Mechanisms:**

- M1. `session_scan.py` holds the 35 names in their present order, with the comments above the moved constants. The name covers all it does: iterating, recording scan gaps, merging the archive and counting. — anchors: root, row4, row5
  - `session_iteration.py` is set aside because it leaves out counting and makes every prefix longer.
  - Two modules, one for iterating and one for counting, are set aside because the counters call the iterators' private helpers.
- M2. `roots` becomes a required argument of `_iter_scoped_sessions`, and its two-line default goes. That removes the only use of `scope.py`. — anchors: row1, row2
  - Importing `scope` inside the function fails because it hides an import cycle.
  - Moving `_projects_dir` fails because of row 3.
- M3. `scope.py` imports the new module by module, and every reader and test patch names it directly. This touches about 45 files where a forwarding line would touch none. — anchors: row6, row8
  - A re-export in `scope.py` fails because a patch on `scope` would still succeed while the iterators read the name in `session_scan` (row 8).
  - Forwarding through `scope.py`'s module `__getattr__` fails for the same reason (row 8).
- M4. `session_scan.py` keeps `scope.py`'s by-name imports from `corpus`, so the bodies move unchanged and row 9's patch keeps its meaning. It therefore stays off the prefix test's production list, as `scope.py` does. `audit_routing.py` and `pr_cost_export.py` join that list, because they read moved names and a branch cut before this merge can still add a stale `scope.` read to them. `author_outcome.py` and `reviewer_yield.py` stay off it, because they read no moved name and this change does not edit them. — anchors: row9, row13, row24
- M5. The tests are placed by the code they check. — anchors: row11, row12, row20
  - Three test files are renamed for the new module, so git shows the move as a rename.
  - The tests in them of what `_resolve_project_scope` itself decides go to one new `scope` test file.
  - The tests of moved code in the two files that stay move out.
  - Each moved test keeps its class and test name.
  - One new test checks the `on_disk` count.
  - Leaving the resolver tests in the old file names is set aside because git would then show most of three files as deleted and added.
  - Selecting the `scope` test files for `session_scan.py` through `ADDED_TESTS` in `_named_tests.py` is set aside because the nine tests of row 20 would still sit in a file named for other code (G2).
- M6. A helper or constant that both sides of a split need moves to a shared helper module instead of being copied. A slug that the tests computed with `_path_to_project_slug` is spelled out there, as `_ancestor_session_helpers.py` does. — anchors: G2
- M7. The `scope.py` row leaves `code-file-size-exceptions.toml`, because the table holds only files over 1,000 lines. — anchors: G1, row10

**Dispatch split:** one `code-writer` dispatch. The module, its readers and its tests change together, and each file needs the same list of moved names.

## Critical files

New:

- `transcript_analysis/session_scan.py`. The module docstring states what the module holds, that `scope.py` and `redaction.py` import it and not the reverse, and that its callers pass the scan roots. The docstring of `_redaction_ordinals` gives the reason it is not in `redaction.py`: the iterators here call it, and `redaction.py` depends on this module.
- `tests/test_transcript_session_scan.py`, by `git mv` from `tests/test_transcript_scope_scan.py`. It loses `test_resolve_project_scope_single_root_glob_branch_raises_on_scan_gaps` and gains `TestRedactionOrdinalStability` from `tests/test_transcript_scope.py`. Its module docstring and the docstring of `TestScanGapCounter` credit `session_scan.py` (row 23).
- `tests/test_transcript_session_scan_archive.py`, by `git mv` from `tests/test_transcript_scope_archive.py`.
  - `TestScopeBranches` loses three tests: the two whose arguments set `config_dir`, and the one on an unmounted archive.
  - One new test, in a class of its own, calls `_repo_project_dir_counts` with one live directory and one slug that only the archive holds, and checks that `on_disk` counts only the first.
  - Its module docstring credits `session_scan.py` (row 23).
- `tests/test_transcript_session_scan_ancestor_sessions.py`, by `git mv` from `tests/test_transcript_scope_ancestor_sessions.py`. It loses `TestResolveProjectScopeAncestorOptIn`. Its module docstring credits `session_scan.py` (row 23).
- `tests/test_transcript_session_scan_admission.py`. It holds:
  - `TestRepoProjectDirMatcherPredicates`;
  - of `TestThisRepoAdmitsUnlistedWorktreeDirs`, the three tests that call only `_iter_scoped_sessions`, and `test_empty_slugs_admit_nothing`;
  - the first four tests of `TestThisRepoUnionsAcrossRoots`, with the class docstring;
  - the first four tests of `TestThisRepoProjectDirCounts`.
- `tests/test_transcript_scope_project_scope.py`. It holds the eight tests that leave the three renamed files: the scan-gap test, the three from `TestScopeBranches` with `_zero_match_refusal_prefix`, and `TestResolveProjectScopeAncestorOptIn`.
- `tests/_worktree_admission_helpers.py`. It holds `_write_session_dirs`, `_branches_read`, `_this_repo_args`, `_MODEL` and `_WORKTREES_INFIX`.

Changed modules, in `transcript_analysis/` unless a path is given:

- `scope.py`: the three blocks go, `_resolve_project_scope` reads its six names from `session_scan`, and the imports only the moved code used go. They are:
  - `errno`, `fnmatch`, `hashlib` and `stat`;
  - `Callable`, `Iterable` and `NamedTuple`;
  - `branch_attribution`, `corpus`, `AncestorCwdScope`, and every by-name `corpus` import except `_parse_ts`.

  Five docstrings in it change too (row 23). The module docstring stops claiming every function that resolves which sessions a command reads, because the admission rule and the iterators leave. In the docstrings of `_repo_scoped_project_slugs`, `_add_project_scope_args`, `_resolve_project_scope` and `_resolve_cost_roots`, each moved name gets the `session_scan.` prefix.
- `branch_attribution.py`: its docstring names `session_scan.py` as the module that imports it (row 7).
- The 26 readers get the import, the new prefix in code, comments and docstrings, and any import list in their docstrings: `audit_routing.py`, `cache_efficiency.py`, `cache_rebuild.py`, `context_composition.py`, `context_distribution.py`, `cost.py`, `edit_format.py`, `ledger_rounds.py`, `period_cost.py`, `pr_cost.py`, `pr_cost_export.py`, `publication_scope.py`, `read_cost.py`, `read_scope.py`, `rearm_backtest.py`, `redaction.py`, `review_ledger.py`, `review_rounds.py`, `routing_guard.py`, `routing_study.py`, `skill_invocation.py`, `skill_reinjection.py`, `subagent_mix.py`, `subagents.py`, `user_input.py`, `workstream_cost.py`. Also:
  - `ledger_rounds.py` and `review_ledger.py` drop the `scope` import;
  - these comments credit `scope` without the prefix and name `session_scan` instead (row 7): `read_cost.py:50`, `review_ledger.py:296`, `review_rounds.py:756` and `review_rounds.py:1441`;
  - `redaction.py:318` cites stale line numbers for the git-timeout reason. It names `_repo_worktree_paths` in `scope.py` instead (row 7).
- `evals/review_bench/mine_review_rounds.py`, from the repository root: line 65 calls the new module.

Changed tests, in `tests/` unless a path is given:

- `_transcript_archive_helpers.py`: the import-time read, the `_archive_home` patch, the docstring of `build_archive_home` and the `raising=False` `open` patch name `session_scan`. It gains `_marked` with `_MODEL`, `_markers`, `_LIVE_SLUG`, `_ARCHIVE_ONLY_SLUG`, `_MAIN_SLUG` and `_REMOVED_SLUG`. The last two are spelled out (M6).
- `_ancestor_session_helpers.py`: gains `_turn` and `_texts`.
- `test_transcript_scope.py`: loses the tests named above and the imports they alone used.
- `test_transcript_scope_worktree_admission.py`: loses the tests, helpers and constants named above. The tests it keeps check what the resolver caches, passes on or refuses. Its module docstring stops crediting `scope.py` with the admission rule and the counting (row 23).
- `test_transcript_package_module_prefixes.py`: `TEST_FILES` gains the five new names and loses the three old ones. `PRODUCTION_MODULES` gains `audit_routing.py` and `pr_cost_export.py`.
- `test_transcript_analysis_iter_sessions_callers.py`: the pinned caller, the docstring and one test name say `session_scan`.
- New prefix on patches and reads: `test_transcript_analysis_branch_prefilter.py`, `test_transcript_analysis_multi_root_scope.py`, `test_transcript_cost.py`, `test_transcript_period_cost.py`, `test_transcript_pr_cost_archive.py`, `test_transcript_review_ledger_copies.py`, `test_transcript_routing_guard_capture.py`, and from the repository root `claude/.claude/tests/helpers.py`. `test_transcript_cost.py:2835` also names the renamed scan test file. The three reads of `_read_session_file_partitioned` in the prefilter and period-cost tests get the prefix too (row 21), and the docstring of `_ReadSpies` in the prefilter test credits `session_scan` (row 23).
- New prefix on reads only: `test_transcript_cli_bootstrap.py` (a comment), `test_transcript_ledger_rounds.py`, `test_transcript_rearm_backtest.py`, `test_transcript_redaction.py`, `test_transcript_review_ledger.py`, `test_transcript_review_rounds.py`, `test_transcript_shared_fixtures.py`, and from the repository root `evals/test_review_bench_mining.py`. The comment at `test_transcript_review_rounds.py:6363` credits `scope` without the prefix (row 7).

Table and docs, from the repository root:

- `code-file-size-exceptions.toml`: the `scope.py` row goes. Every other row whose file changed length gets the count the size test prints.
- `docs/transcript-analysis-architecture.md`:
  - a `session_scan.py` section takes `_redaction_ordinals`, the live-then-archived merge and the worktree-name matcher from the `scope.py` section, and says which way the import runs;
  - the `cwd_scope.py` and `branch_attribution.py` sections name `session_scan.py` as the reader and the importer;
  - the `redaction.py` and `publication_scope.py` sections, and the import list in each other reader's section that spells one out;
  - the `skill_reinjection.py` section credits the scan-gap tags to `session_scan` (row 23);
  - the test map under "Tests", with the `iter_sessions` caller pin.
- `docs/transcript-analysis.md`:
  - line 218: the archive-reading commands are those that enumerate sessions through `session_scan.py`;
  - line 891: the per-root progress line and the notice for a root that cannot be listed come from `session_scan` (row 23).
- `docs/private-project-redaction.md:383`: the matcher's test table is in `test_transcript_session_scan_admission.py`.

Reuse: the existing `corpus`, `archived_sessions`, `branch_attribution` and `cwd_scope` functions the moved code already calls, and `tests/_move_fidelity.py` for the proof.

Projected diff: about 3,200 changed lines with renames detected. About 1,450 of them are the module's code, counted once leaving `scope.py` and once arriving.

## Verification

`<mf>` is `scripts/venv-run.sh python3 claude/.claude/scripts/tests/_move_fidelity.py`. `<scratch>` is one `mktemp -d` directory, and all command output goes to files in it. `<names>` is every top-level name in the three blocks of the merge-base `scope.py`. `<reads>` is `<names>` plus `_read_session_file_partitioned` (row 21).

1. **Before the first edit:**
   - With `git show`, save under `<scratch>/base/` the merge-base copy of every file **Critical files** lists as changed or renamed, docs and the table excepted.
   - Run `scripts/venv-run.sh pytest` with `-n 2` and `--junitxml <scratch>/before.xml` on these six files: `test_transcript_scope.py`, `test_transcript_scope_scan.py`, `test_transcript_scope_archive.py`, `test_transcript_scope_ancestor_sessions.py`, `test_transcript_scope_worktree_admission.py` and `test_transcript_analysis_iter_sessions_callers.py`.
2. **The moved code is the same.**
   - `<mf> nodes --before <scratch>/base/scope.py --after <new module>`, with `<names>` less `_iter_scoped_sessions` and `_redaction_ordinals` as both `--moved` and `--verbatim`, exits 0 and prints `compared-nodes: 33`.
   - A diff of the other two shows only the `roots` signature, its deleted default, and the docstring change.
3. **The rest of `scope.py` differs only in its prefix.**
   - Copy the merge-base `scope.py` to `<scratch>/expected/`. In the copy, inside the four functions whose docstrings **Critical files** lists, put `session_scan.` before each bare use of one of `<names>`, in code and docstrings.
   - Run `<mf> remainder --before <that copy> --after <scope.py> --changed __doc__`, with `<names>` as `--removed` and the import changes declared. It reports the three comment blocks above moved constants and any of the four docstrings that was re-wrapped, and exits 1 because of them. Check by eye that each comment block is in the new module and that each docstring differs only in its wrapping.
4. **Each reader, and each test file that keeps its tests, differs only in its prefix.** For each of the 26 readers, the miner and the test files under "New prefix":
   - Copy its merge-base file to `<scratch>/expected/`. In the copy, change `scope` to `session_scan` where a dot and one of `<reads>` follow it, and in a `setattr(scope, "<name>"` call for one of `<reads>`, line breaks allowed. Change nothing else.
   - Run `<mf> remainder --before <that copy> --after <the file>`. Add `--changed __doc__` when the file has a module docstring, which only `test_transcript_redaction.py` lacks. Add `--import-added transcript_analysis:session_scan` when the file's top-level imports gain it, and `--import-removed transcript_analysis:scope` when they lose `scope`.
   - It may report only re-wrapped comments and docstrings, the edits rows 7 and 23 mark, and a function that imports the package inside its body, as `helpers.py` does. Diff each one it reports by eye.
5. **No old prefix is left.** Stage the new files first, because `git grep` here and the size test in step 7 read only tracked files. Run both searches again after any merge of `main`.
   - `git grep -nwE "scope\.(<reads joined by |>)" -- ":!.claude/plans" ":!docs/reports"` prints nothing.
   - `git grep -nE "setattr\(scope, .open" -- claude evals` prints nothing. Row 8 names this as the one stale patch that would not raise.
6. **No test was lost or changed.**
   - Apply step 4's rewrite to the base copies of the five split test files. For each, run `<mf> nodes --before <that copy>`, with one `--after` for each file or helper module its contents went to, and with `--moved` naming every top-level name except the five classes that are split between two files. It compares constants, class decorators and class attributes as well as functions, and it reports a name that is missing or defined twice. It may report only re-wrapped comments and docstrings, and the two slugs that M6 spells out.
   - The split classes are `TestScanGapCounter`, `TestScopeBranches`, `TestThisRepoAdmitsUnlistedWorktreeDirs`, `TestThisRepoProjectDirCounts` and `TestThisRepoUnionsAcrossRoots`. None has a decorator or an attribute. For each, a scratch script checks that every method of the rewritten base class is in exactly one of the two resulting classes, with an equal AST, and that neither has another method.
   - Repeat step 1's run on the resulting files, writing `<scratch>/after.xml`: the four `test_transcript_session_scan*.py` files, `test_transcript_scope.py`, `test_transcript_scope_project_scope.py`, `test_transcript_scope_worktree_admission.py` and `test_transcript_analysis_iter_sessions_callers.py`.
   - `<mf> test-ids --before <scratch>/before.xml --after <scratch>/after.xml`, with one `--rename` for the renamed caller test and `--expect-new` for the new `on_disk` test, exits 0 with one more test after than before. The tool leaves the file name out of an ID, so a test that changed file matches itself.
   - The two `fails-to-open` cases of `TestScanRootTranscriptsCountsArchive` pass. They cannot if the `open` patch misses the counting code, because each expects one skipped file.
7. **Project checks.** Run `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py`, and `scripts/venv-run.sh ruff check claude/.claude/ claude-skills/ plugins/ evals/`. If the size test prints a ceiling, write that value and run it again. `wc -l` shows `scope.py` at or under 1,000 lines.
8. **Read size.** One default Read call returns `session_scan.py`, and one returns `tests/test_transcript_session_scan.py`, each with no `PARTIAL view` notice.
9. **CI's `tests` check** covers what local selection leaves out, including the import-cycle, architecture-doc and module-test-file tests.

## Out of scope

- **Scan-root and project scope, PR 3 on the `Series:` line.** `scope.py` should end near 800 lines (row 10), so that line's condition for PR 3 would not hold. The re-measure happens after this PR merges.
- **The `docs/transcript-analysis.md` split.** It follows as its own change on the `Series:` line. This plan edits two lines of that file.
- **By-module `corpus` reads in `session_scan.py`.** They would change the moved bodies and move row 9's patch onto a function that other readers share.
- **Splitting the readers and test files that are over the cap.** Each keeps its own row and seam, and grows here by a few lines at most.
- **Mentions under `docs/reports/`, in case studies and in earlier plans.** They are records of what was true when written.
