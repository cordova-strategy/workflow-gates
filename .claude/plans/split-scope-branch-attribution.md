# Move branch attribution out of scope.py

## Context

Move the per-record branch attribution in `claude/.claude/scripts/transcript_analysis/scope.py` to a new `branch_attribution.py` module, with no behavior change.

Ask: "you know we're just gonna defer to CI at this point. proceed with sdlc" (carried from a handoff); "I wouldn't fold anything into your PR. It's already pretty big and almost fully reviewed." (carried from a handoff); "Ok 1631 is merged what's next" (carried from a handoff); "Yes and that sequence from the architect looks good and I'd tack on the side note about transcript analysis as well" (carried from a handoff); "Why don't you start another session with remote control activated to work on the gate fix and you continue with the architects sequence" (carried from a handoff); "split scope.py as step 3 of the architect's sequence, starting with a PR that moves branch attribution into branch_attribution.py with no behavior change" — accepted via label "Yes, that's the goal"

`scope.py` is 1,799 lines, over the repo's 1,000-line cap (`docs/design-decisions/code-file-line-limit.md`). `code-file-size-exceptions.toml` records it as "split pending". That record names three seams: scan-root and project scope, scoped session iteration, and branch attribution. The intended outcome is that branch attribution has its own module, `scope.py` shrinks by that region, and every command prints what it printed before.

Series: PR 1 (this plan) moves branch attribution. Still to merge after it, in order: PR 2 moves scoped session iteration, the helpers it depends on, and transcript scanning and counting, out of `scope.py`. `scope.py` is then measured again, and PR 3 moves scan-root and project scope only if the file is still over 1,000 lines. The `docs/transcript-analysis.md` split follows the `scope.py` PRs as a separate change. Each of these gets its own plan.

## Approach

Move the 20 attribution names at `scope.py:1464-1736` into a new `transcript_analysis/branch_attribution.py`, and point every reader at the new module. `scope.py` keeps no alias for them. The function bodies do not change, except that names from `corpus` and `cwd_scope` gain their module prefix.

The tests of those functions move with them. The cross-command agreement tests stay where they are.

The proof is static, because no parser, handler or help string moves. It shows three things:

- The moved code and its moved tests are the same.
- Each reader differs only in its prefix.
- No old prefix is left.

Paths below are under `claude/.claude/scripts/` unless they start at the repository root.

**Root problem:** `scope.py` is 1,799 lines against a 1,000-line cap, and branch attribution is the one of its three seams that uses nothing else in the file.

**Givens:**

- G1. The 1,000-line cap and exact row ceilings. `docs/design-decisions/code-file-line-limit.md` owns them, and changing them is a decision outside this plan.
- G2. Each test goes in the file named for the code whose defect it would catch, and a new module's test file ships with the module. `.claude/rules/transcript-analysis-tests.md` owns this rule.

**Ledger:**

1. [verified: scope.py:1464-1736, 15, 38-52] The region is contiguous. From the package it uses only `corpus._parse_ts` and `cwd_scope`'s `BranchHomes`, `AncestorCwdScope`, `_valid_cwd` and `head_turn_ran_in_branch_checkout`. Neither `corpus.py` nor `cwd_scope.py` imports a package module. — anchors: root
2. [verified: scope.py:634; word-match grep for all 20 names] The rest of `scope.py` reads one moved name, `_session_branch_homes`, in `_iter_admitted_sessions`. The import therefore runs one way, from `scope.py` to the new module. After the move `scope.py` no longer uses `bisect`, `BranchHomes`, `_valid_cwd` or `head_turn_ran_in_branch_checkout`. — anchors: row1
3. [verified: the same grep over every tracked `.py`, `.sh`, `.toml`, `.yml` and `.psv` file] Outside `scope.py` and tests, the readers are 17 package modules and `compaction-context.py`. All 17 modules still read other `scope` names. `compaction-context.py` reads only `_branch_tag` and `_DETACHED_HEAD_BRANCH` from `scope`. — anchors: root
4. [verified: grep for `setattr(scope` under tests/] No test patches a moved name on `scope`. — anchors: root
5. [verified: docs/transcript-analysis-architecture.md:177-179] `session_pricing.py` is the only package module with a stability promise, so no outside importer is owed the old names. — anchors: row3
6. [verified: tests/test_transcript_package_module_prefixes.py:27-74, 262-284, 468-509] That test fails a `<module>.<name>` read the module does not bind, and it counts an import alias as a binding. Its production list omits `cost.py`, `pr_cost.py`, `review_rounds.py`, `review_trace.py` and `compaction-context.py`, so it would not catch a stale `scope.` read in those five. — anchors: row3
7. [verified: tests/test_transcript_analysis_branch_attribution_structure.py:32, 190-240] The structure test keys the one tag read to `scope.py` and leaves `scope.py` out of its two caller scans. Left unedited after the move, all three checks fail, so none passes vacuously. Keyed to the new module, they also start scanning `scope.py`. — anchors: root
8. [verified: tests/test_transcript_analysis_branch_attribution.py:52-426, 429-926] The file's first eight test classes test only the moved functions. The rest run several commands over one corpus. The only helper that crosses the line is `_ts`, used once at line 575. `tests/conftest.py`'s `_attr_ts` already builds the timestamps `_iso` builds, on another date, and the eight classes compare only order and equality. — anchors: row1
9. [verified: _named_tests.py:250-283, 336-372] `select-tests.py` matches a module to its tests by file name, so tests left in a `test_transcript_scope_*.py` file would not run locally when `branch_attribution.py` changes. — anchors: root
10. [verified: pyproject.toml:2; code-file-size-exceptions.toml:456-484] The new prefix is 13 characters longer than `scope.`, and the line length is 130, so some lines wrap. `period_cost.py`, `pr_cost.py`, `review_rounds.py` and `routing_guard.py` also gain a line in their parenthesized import. These over-cap files grow by a few lines each, and their rows must match. — anchors: row3
11. [verified: docs/pr-cost.md:513; `git log -S` run for this name and for one that has already moved out of a file] The cutover lookup prints one commit today. Once the name leaves `scope.py` it prints two, the move first, and the boundary is the older. — anchors: root
12. [verified: scope.py:1417-1461] `_branch_filter` reads an argparse namespace, as the functions beside it do, and uses no attribution name. — anchors: row1
13. [engineer-verified: "Widened PR 2, then re-measure (Recommended)"] This answered what the remaining PRs of the `scope.py` split should be after this one. — anchors: root
14. [unverified] The label in row 13 does not say what PR 2 holds or what the re-measure decides. The option text shown with it, which the session wrote, states both. By that text, PR 2 moves session iteration with the helpers it depends on, and transcript scanning and counting. By the same text, scan-root and project scope moves as PR 3 only if the re-measure shows a need. This plan reads a need as `scope.py` still being over 1,000 lines. — anchors: row13
15. [verified: listing of each top-level name's line span and in-file uses; scope.py:67-92, 108-143, 265-387, 438-789, 1263-1374] The code row 14 gives PR 2 uses no name that would stay in `scope.py`, so that import can also run one way. Taking those spans from the 1,520 lines this PR leaves gives an estimate of about 860. — anchors: row14
16. [engineer-verified: "Proceed anyway"] This plan goes ahead at its `Projected diff:` without a split. — anchors: root
17. [verified: grep of scope.py for `.get(` and string-key reads] Every record-field read in `scope.py` is inside the moved region. — anchors: row1
18. [verified: grep under tests/ for `_session_branch_context` calls and `branch_homes_by_transcript`] The only test that calls `_session_branch_context` with a transcript path is in `tests/test_transcript_scope_ancestor_sessions.py`. It reads its sessions through `scope._iter_scoped_sessions`, so it tests `scope.py` too and stays there. — anchors: row8, row9
19. [verified: AST probe of the four package files that row 6 names, applying the prefix test's production rules; the pytest file was not run] `cost.py`, `pr_cost.py`, `review_rounds.py` and `review_trace.py` import siblings only by unaliased module, read no unbound sibling name and rebind none. They can join the production list with no other source change. — anchors: row6

**Mechanisms:**

- M1. `branch_attribution.py` holds the 20 names in their present order, with the comments above the three constants. It imports `corpus` and `cwd_scope` by module, which lets it join the prefix test's production list. — anchors: root, row1, row6
  - Folding the region into `cwd_scope.py` is set aside, because that module is about paths and imports no package module.
- M2. `scope.py` imports the new module by module and calls `branch_attribution._session_branch_homes`. A by-name import would leave `scope._session_branch_homes` resolving by accident. — anchors: row2, row6
- M3. Every reader calls the new module directly, in code, comments and docstrings. This touches 18 files where a forwarding line in `scope.py` would touch none. The four package modules row 6 names join the prefix test's production list, because a branch cut before this merge can still add a `scope.` read of a moved name to one of them. — anchors: row3, row5, row19
  - A re-export in `scope.py` fails because each name keeps two addresses and row 6's check accepts either, so nothing would ever retire the old one. No reader needs it (row 5).
  - Forwarding through `scope.py`'s module `__getattr__` fails because row 6's check does not see such names, so it would report every remaining `scope.` read as unbound.
- M4. The eight unit-test classes and `TestBranchNeverJoinsAPr` move to `tests/test_transcript_branch_attribution.py`. `tests/test_transcript_scope_head_attribution.py` is renamed `tests/test_transcript_branch_attribution_detached_head.py`. The renamed file gains one test of the arm where kept `branch_homes_by_transcript` values replace homes read from the records, because no moved test covers it. — anchors: G2, row8, row9, row18
  - A `MODULES_TESTED_ELSEWHERE` or `TEST_OVERRIDES` entry would save the move, but it breaks G2: files named for `scope.py` would hold another module's tests.
- M5. The structure test's module path, table key, messages and two test names follow the move. — anchors: row7
- M6. The docs name the new home, including where `docs/pr-cost.md` sorts a traceback by the file it ends in. The cutover lookup says which of its two commits is the boundary. — anchors: row11, row17

`_branch_filter` stays in `scope.py` (row 12).

**Dispatch split:** one `code-writer` dispatch. The module, its readers and its tests change together, and each file needs the same list of moved names.

## Critical files

New:

- `transcript_analysis/branch_attribution.py`. The module docstring states what the module decides, that `scope.py` imports it and not the reverse, and where the attribution rules are documented. Function docstrings move unchanged.
- `tests/test_transcript_branch_attribution.py`. Holds the classes in M4, with `_ts`, `_record` and `_attributed`. It builds timestamps with `tests/conftest.py`'s `_attr_ts` instead of a copy of `_iso`.
- `tests/test_transcript_branch_attribution_detached_head.py`, by `git mv` from `tests/test_transcript_scope_head_attribution.py`. Its new test passes a transcript path and an ancestor scope that keeps homes for it, and fails if those homes stop replacing the ones read from the records.

Changed modules:

- `transcript_analysis/scope.py`: the region and its four unused imports go, and line 634 calls the new module. It ends near 1,520 lines.
- `transcript_analysis/cwd_scope.py`: the comment at line 17 names the new home.
- The 17 readers get the import, the new prefix, and any import list in their docstrings. In `transcript_analysis/`:
  - `buckets.py`
  - `cost.py`
  - `duration.py`
  - `fail_seq.py`
  - `judgment_pair.py`
  - `period_cost.py`
  - `pr_cost.py`
  - `pr_link.py`
  - `review_rounds.py`
  - `review_trace.py`
  - `routing_guard.py`
  - `skill_invocation.py`
  - `skill_pair.py`
  - `struggle.py`
  - `subagent_mix.py`
  - `subagents.py`
  - `user_input.py`
- `compaction-context.py`: imports `branch_attribution` in place of `scope`.

Changed tests:

- `tests/test_transcript_analysis_branch_attribution.py`: keeps the cross-command classes. Its docstring says so, and line 575 uses `corpus._parse_ts` with `_agreement_ts`.
- `tests/test_transcript_analysis_branch_attribution_structure.py`: M5. `test_no_file_outside_scope_calls_the_tag_helper` and `test_main_thread_branch_callers_outside_scope_equal_the_positional_table_exactly` say `branch_attribution` instead of `scope`.
- `tests/test_transcript_package_module_prefixes.py`: `branch_attribution.py`, `cost.py`, `pr_cost.py`, `review_rounds.py` and `review_trace.py` join `PRODUCTION_MODULES`. `TEST_FILES` gains the new test file and the renamed one, and loses the old name.
- `tests/test_transcript_scope_repo_scope.py`: loses `TestBranchNeverJoinsAPr`, its docstring clause and the unused import.
- New prefix in code: `tests/test_transcript_analysis_branch_prefilter.py`, `tests/test_transcript_scope_ancestor_sessions.py`, `tests/test_transcript_period_cost.py`.
- New prefix in docstrings only: `tests/test_transcript_cost.py`, `tests/test_transcript_pr_cost.py`, `tests/test_transcript_review_rounds.py`, `tests/test_transcript_workstream_cost.py`.

Table and docs, from the repository root:

- `code-file-size-exceptions.toml`: the `scope.py` row gets its new ceiling and loses the branch-attribution clause of its `seam`. Every other row whose file changed length gets the count the size test prints.
- `docs/transcript-analysis-architecture.md`:
  - a `branch_attribution.py` section takes the attribution text from the `scope.py` section, and the `scope.py` section says what it reads from the new module;
  - the `cwd_scope.py` section names the new caller of the `cwd` helper;
  - the import list in each of the 17 readers' sections, and the qualified names in the `review_rounds.py` and `period_cost.py` sections;
  - the `compaction-context.py` list under "Sibling scripts";
  - the test map under "Tests".
- `docs/transcript-analysis.md`: the five qualified names.
- `docs/pr-cost.md`:
  - line 235 names `branch_attribution.py` in place of `scope.py` as a file whose record parsing a traceback can end in (row 17);
  - line 513 states that the lookup also prints the later commit that moved the name out, and that the oldest commit printed is the boundary.

Reuse: `corpus._parse_ts`, `cwd_scope._valid_cwd` and `cwd_scope.head_turn_ran_in_branch_checkout` in the new module, `tests/conftest.py`'s `_attr_ts`, and `tests/_move_fidelity.py` for the proof.

Projected diff: about 1,900 changed lines, most of them moved text.

## Verification

`<mf>` is `scripts/venv-run.sh python3 claude/.claude/scripts/tests/_move_fidelity.py`. `<scratch>` is one `mktemp -d` directory, and all command output goes to files in it.

1. **Before the first edit:**
   - With `git show`, save under `<scratch>/base/` the merge-base copies of `scope.py`, the 17 readers, `compaction-context.py`, `test_transcript_analysis_branch_attribution.py` and `test_transcript_scope_repo_scope.py`.
   - Run `scripts/venv-run.sh pytest` with `-n 2` and `--junitxml <scratch>/before.xml` on these four files: `test_transcript_analysis_branch_attribution.py`, `test_transcript_analysis_branch_attribution_structure.py`, `test_transcript_scope_head_attribution.py` and `test_transcript_scope_repo_scope.py`.
2. **The moved code and its moved tests are the same.** Each of these exits 0 and prints the count given:
   - `compared-nodes: 20` from `<mf> nodes --before <scratch>/base/scope.py --after <new module> --moved <the 20 names> --rename _parse_ts=corpus._parse_ts _valid_cwd=cwd_scope._valid_cwd BranchHomes=cwd_scope.BranchHomes AncestorCwdScope=cwd_scope.AncestorCwdScope head_turn_ran_in_branch_checkout=cwd_scope.head_turn_ran_in_branch_checkout`.
   - `compared-nodes: 11` from `<mf> nodes` between the base copy of `test_transcript_analysis_branch_attribution.py` and the new test file, with `_ts`, `_record`, `_attributed` and the eight classes as `--moved` and `--rename scope=branch_attribution _iso=_attr_ts scope._parse_ts=corpus._parse_ts`.
   - `compared-nodes: 1` from `<mf> nodes` between the base copy of `test_transcript_scope_repo_scope.py` and the new test file, with `--moved TestBranchNeverJoinsAPr --rename scope=branch_attribution`.
3. **The rest of `scope.py` is unchanged.**
   - `<mf> nodes` on `_iter_admitted_sessions` between the two copies of `scope.py`, with `--rename _session_branch_homes=branch_attribution._session_branch_homes`, exits 0.
   - `<mf> remainder` between the same copies, with the 20 names as `--removed`, `_iter_admitted_sessions` as `--changed`, and row 2's import changes declared, reports only the three comment blocks above the moved constants. It exits 1 because of them. Check by eye that each is in the new module.
4. **Each reader differs only in its prefix.** For each of the 17 readers and `compaction-context.py`:
   - Copy its merge-base file to `<scratch>/expected/`. In the copy, change the whole word `scope` to `branch_attribution` wherever a dot and one of the 20 names follow it, and nowhere else. A wrong prefix on any other name in the reader then shows as a difference.
   - Run `<mf> remainder --before <that copy> --after <the reader> --changed __doc__ --import-added transcript_analysis:branch_attribution`. `compaction-context.py` also takes `--import-removed transcript_analysis:scope`.
   - The command ignores line breaks in code, so it may report only a function whose docstring was re-wrapped, or a re-wrapped comment. Diff each one it reports, and each module docstring, against the copy. Only line breaks and a docstring's import list may differ.
5. **No old prefix is left.** Stage the new files first, because `git grep` here and the size test in step 7 read only tracked files. Then `git grep -nwE "scope\.(<the 20 names joined by |>)" -- ":!.claude/plans" ":!docs/reports"` prints nothing.
6. **No test was lost.**
   - Repeat step 1's test run on the files as they now stand, `<scratch>/after.xml` included.
   - `<mf> test-ids --before <scratch>/before.xml --after <scratch>/after.xml`, with one `--rename` for each of the two renamed structure tests and `--expect-new` for the test M4 adds, exits 0. The after count is higher by that test alone.
   - The test M4 adds fails while the arm is temporarily made to read the homes from the records.
7. **Project checks.** Run `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py`, and `scripts/venv-run.sh ruff check claude/.claude/ claude-skills/ plugins/ evals/`. If the size test prints a ceiling, write that value and run it again.
8. **Read size.** One default Read call returns `branch_attribution.py`, and one returns `tests/test_transcript_branch_attribution.py`, each with no `PARTIAL view` notice.
9. **CI's `tests` check** covers what local selection leaves out, including the import-cycle, architecture-doc and module-test-file tests.

## Out of scope

- **The other two seams of `scope.py`.** They go to the later PRs on the `Series:` line (rows 13 and 14). `scope.py` keeps a "split pending" row until it is under the 1,000-line cap.
- **Moving `BranchHomes` or `head_turn_ran_in_branch_checkout` out of `cwd_scope.py`.** `AncestorCwdScope` holds a `BranchHomes` value, so `cwd_scope.py` would have to import the new module, which imports it.
- **Splitting the readers that are over the cap.** They grow by a few lines here (row 10). Each keeps its own row and seam.
- **Mentions under `docs/reports/` and in earlier plans.** They are records of what was true when written.
