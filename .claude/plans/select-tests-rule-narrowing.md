# Narrow the docs-family rows in `select-tests.py`

## Context

Goal: make a docs-only edit select only the tests that read `docs/`, instead of the whole hooks and scripts test directories, without risking silent under-selection.

Ask: "Yes I think the rule table should be examined in a follow up", then "Number 2. But let's get clearer on what we are trying to accomplish first. Ask the architect", then "Yes that scope works", then "I agree" (to the architect's plan: merge the three docs rows, with an audit guard).

Why now: a replay of the last 60 squash-merge commits found `select-tests.py` over-selecting on docs edits. Rows 46 and 47 map six docs files to all of `SCRIPTS_TESTS_DIR` (20,929 items) though about 9 scripts tests read them. Row 48 maps every `docs/` path to all of `HOOKS_TESTS_DIR` (17,490 items) though about 11 hooks tests read `docs/`. A docs-only PR selects 19,285 to 40,214 items; the architect estimates about 7,200 after narrowing (line-count estimate, nothing run).

Evidence for the plan author (the architect has not opened each candidate reader; the audit test must force classification):
- Rows: `claude/.claude/scripts/select-tests.py` lines 957-969 (rows 46-48), `DOCS_DIR` at line 460, doc constants at lines 448-454 (used only by the row at 957-969 and by `_FILE_TARGETS` in the tests), the `DOCS_DIR` comment at lines 456-459.
- Tests: `claude/.claude/scripts/tests/test_select_tests.py`, the docs-row tests at lines 1301-1343, `_FILE_TARGETS` at about line 2310-2330, `TestCrossDomainReadCompleteness` at line 396, `_HAND_AUDITED_AGENTS_DIR_READERS` at about line 553.
- Candidate hooks readers: test_bash_floor, test_case_study_anchors, test_config_lib, test_config_set_doc_call_sites, test_cursor_adapter_gate_matrix_generated_entries, test_design_decision_files, test_doc_counts, test_hook_alignment, test_nudge_handoff_near_context_cap, test_record_session_config_keys, test_nudge_transcript_toolkit.
- Candidate scripts readers: test_branch_records_lib, test_transcript_analysis_architecture_doc, test_transcript_period_cost, test_transcript_review_cost_by_size, test_transcript_review_rounds, test_transcript_routing_guard_capture, test_transcript_routing_guard_compute, test_transcript_session_pricing, test_setup_branch_records_archive.
- Known non-readers: test_deny_repo_relocation, test_require_stow_reminder, test_check_claude_md_length, test_worktree_lib, test_compaction_context_skills, test_shellcheck.
- Audit caveat: `_branch_records_helpers.py:592` defines `SETUP_DOC_PATH`, which `test_setup_branch_records_archive.py:993` reads inside a function, so the audit must propagate helper-module matches to importers.

Scope decided with the engineer: one PR merging rows 46, 47 and 48 into one docs row, predicate `_is_under(p, DOCS_DIR)`, targets `(SKILLS_TESTS_DIR, *sorted(DOCS_READING_TESTS))`, plus an audit test. Out of scope: rows 42, 29, 1 and 64, the evals pricing row, the global triggers, per-file selection inside directories, the `SECURITY.md` and `CONTRIBUTING.md` no-rule gap, and any change to the selection log. No item-count budget test: assert the selection shape. The PR body carries before/after numbers from rerunning `/tmp/stm60/measure.py` over the same 60 commits. Because `select-tests.py` is itself a global trigger, a local scoped run on this branch is the full suite, so verification leans on CI.

## Approach

Replace rows 46-48 (`select-tests.py:957-969`) with one row: any path under `docs/` selects `SKILLS_TESTS_DIR` plus `DOCS_READING_TESTS`, a new frozenset naming the 20 test files outside `SKILLS_TESTS_DIR` that read `docs/`. A new audit in `test_select_tests.py` scans every test tree's Python source for `docs/` path literals and repo-root enumerations, follows helper-module definitions into the tests that use them, and fails on any flagged test that a docs change does not select and that is not classified as a non-reader. The scan is a heuristic with named gaps: a reader it cannot see goes on a hand list, and CI's full run backstops the rest (G1).

Alternatives weighed:
- **Lean on `TestCrossDomainReadCompleteness` alone.** Rejected: its resolver reads only module-level `Path` chains (`test_select_tests.py:81-152`), so it misses at least five current readers (row 4).
- **A raw-text regex over each test file.** Rejected: it flags docstrings, comments and message needles, and it cannot see an `rglob` over the repo root (row 7).
- **Flag every importer of a flagged helper module**, the one-hop shape `_skill_structure_validator_importers` uses (`test_select_tests.py:209-224`). Rejected: 13 of the 14 importers of `_branch_records_helpers` never touch `SETUP_DOC_PATH` (row 8), and each new importer would need hand classification.
- **Put the scanner and audit in their own test file**, the first remedy the size check prints (`claude/.claude/tests/code_file_size.py:416`). It is feasible: one more target on `select-tests.py:991` would select the file locally, and sibling test modules already import private helpers with `from .test_<module> import` (row 18). It is set aside for its costs, so raising `test_select_tests.py`'s ceiling is a chosen remedy, not a forced one (M5).
  - Every test-file change would select two files, and each set-equality assertion for a test-file change, such as `test_select_tests.py:1448-1451`, would name both.
  - The scanner reuses five private helpers of `test_select_tests.py` (row 18), so the new file would import from a module whose split issue 1603 owns.
  - Issue 1603's seam already groups this audit's family, the rule-table audits, for one split (`code-file-size-exceptions.toml:380`).
- **Keep an `"ls-files"` string signal.** Rejected: on today's corpus it flags nine non-readers and no reader (row 19). A future `git ls-files` reader goes on M3's hand list instead.
- **Keep per-doc rows for the scripts readers.** Rejected: the engineer agreed to one merged row (row 2).

### Assumption ledger

**Root:** Rows 46-48 make a `docs/` change select all of `HOOKS_TESTS_DIR`, plus all of `SCRIPTS_TESTS_DIR` for six docs files, though about 20 test files outside `SKILLS_TESTS_DIR` read `docs/`. Narrowing the targets is safe only if a test that starts reading `docs/` cannot drop out of a docs change's selection unnoticed.

**Givens:**
- G1. CI runs the full suite, whatever `select-tests.py` selects, on every PR and `main` push whose diff touches a path outside its five-file skip list, and that list holds no `docs/` path (`.github/workflows/tests.yml:83`, `:312`, `:317`; `README.md:641`). `claude/.claude/tests/test_ci_path_filter.py::test_skip_regex_matches_exactly_the_intended_deny_list` pins that list. Reason: the recorded decision `docs/design-decisions/ci-stays-an-unconditional-full-suite-backstop.md` owns CI's test strategy. Narrowing CI would supersede that record on one of its own revisit triggers (`:17-20`). That decision is outside this plan. Without G1, a reader in one of M2's `# Gaps:` cases that nobody hand-lists would drop out of a docs change's selection with nothing failing, and the audit, plus `TestCrossDomainReadCompleteness` for module-level readers (row 4), would be the only guard.

**Mechanisms:**
- **M1. `claude/.claude/scripts/select-tests.py`.**
  - Delete the six doc constants (`:448-454`) and the `DOCS_DIR` comment (`:456-459`).
  - Define `DOCS_DIR` and `DOCS_READING_TESTS: frozenset[str]` together, after `DESIGN_DECISION_FILES_TEST_PATH` (`:494`), because four members reuse constants defined up to that line (row 12).
  - Members, using the existing constant where one exists:
    - Hooks tests: `test_bash_floor.py`, `test_case_study_anchors.py`, `test_config_lib.py`, `test_config_set_doc_call_sites.py`, `test_cursor_adapter_gate_matrix_generated_entries.py`, `DESIGN_DECISION_FILES_TEST_PATH`, `DOC_COUNTS_TEST_PATH`, `test_hook_alignment.py`, `test_nudge_handoff_near_context_cap.py`, `test_nudge_transcript_toolkit.py`, `test_record_session_config_keys.py`.
    - Scripts tests: `test_branch_records_lib.py`, `test_setup_branch_records_archive.py`, `test_transcript_analysis_architecture_doc.py`, `test_transcript_period_cost.py`, `test_transcript_review_cost_by_size.py`, `TRANSCRIPT_REVIEW_ROUNDS_TEST_PATH`, `ROUTING_GUARD_CAPTURE_TEST_PATH`, `test_transcript_routing_guard_compute.py`, `test_transcript_session_pricing.py`.
  - Comment above the set, four lines, one fact each:
    - `# Test files outside SKILLS_TESTS_DIR that read a file under DOCS_DIR.`
    - `# TestDocsReadingTestsAudit (test_select_tests.py) fails on a test whose source holds a docs/ path literal or enumerates the repo root, unless this set or its non-reader list names it.`
    - `# That scan is a heuristic with listed gaps, the first being that it never re-checks a test classified as a non-reader.`
    - `# A reader the scan cannot see goes here by hand and in _DOCS_READERS_THE_SCAN_CANNOT_SEE.`
  - Replace rows `:957-969` with `(lambda p: _is_under(p, DOCS_DIR), (SKILLS_TESTS_DIR, *sorted(DOCS_READING_TESTS))),`.

  anchors: root, row1, row2, row3, row5, row11, row12, row21
- **M2. The scanner, in `test_select_tests.py` next to `_skill_structure_validator_importers`.**
  - Hoist the six directory globs `_test_corpus` holds (`:160-167`) into one tuple. `_test_corpus` keeps globbing `test_*.py` under them, and a new `_test_tree_modules` globs `*.py` under the same tuple, so the two cannot drift.
  - `_docs_reading_modules(sources: dict[str, str]) -> dict[str, str]` maps each key whose source reads `docs/`, directly or through a definition it reaches, to the evidence for its first flag: a line number and the signal kind or the docs-carrying name referenced there. A node is a signal when it is one of:
    1. a `str` constant, f-string parts included, matching `^(\./|/)?docs(/|$)`;
    2. a call to `rglob`, `glob`, `iterdir` or `walk` whose receiver (`X.rglob(...)`) or first positional argument (`os.walk(X)`) is a name bound to the repo root: `REPO_ROOT`, or any name `_resolve_module_level_repo_paths` maps to `""`.
  - Signal 1 does not count inside a docstring, or inside the left operand of a comparison whose operators are all `in`/`not in` (row 7). A docstring is a string-constant expression statement that opens a module, class or function body.
  - Propagation. A module's docs-carrying names are its top-level assignments, functions and classes whose subtree holds a signal or references a docs-carrying name the module reaches. A module reaches its own names and those of every scanned module whose stem `_imported_module_basenames` finds in its imports. A reference is a `Name` id, an `Attribute` attr or an imported alias. Iterate to a fixed point. A module is flagged when any node in it is a signal or references a reachable docs-carrying name.
  - A `# Gaps:` comment in the shape of `:212-216`, one gap per line:
    - A test classified as a non-reader is never re-checked.
    - `evals/` is unscanned.
    - Production modules a test imports in-process are unscanned (row 20).
    - importlib loads are unseen.
    - A subprocess's own reads are unseen.
    - A conftest fixture reaches a test by parameter name, unseen.
    - Signal 2 sees a repo-root receiver only as a name, so an unnamed one such as `Path(__file__).resolve().parents[4].rglob("*.md")` is unseen.
    - A repo-root name other than `REPO_ROOT` bound inside a function is unseen by signal 2.
    - `listdir` and `scandir` are not signal-2 calls.
    - A `git ls-files` sweep is unseen.
    - A path with no literal `docs` segment is unseen.
    - A star import is unseen.
    - A name module `a` imports from module `b` is unseen in a test that imports it from `a` without importing `b`.
    - A docs path only in the left operand of an `in` or `not in` comparison is unseen.
    - A docs path only in a docstring is unseen.
  - Cache the corpus scan with `functools.cache`, as `_corpus_imported_module_basenames` does (`:201-206`).

  Over-powered check: this is an AST scan with name-level propagation. The lighter primitives each fail. A regex scan fails on noise and the missed `rglob` (row 7). Module-level propagation forces 13 non-reader entries (row 8). `TestCrossDomainReadCompleteness`'s resolver alone misses five readers (row 4).

  anchors: root, row4, row7, row8, row10, row19, row20
- **M3. `TestDocsReadingTestsAudit`, its comparison function and two hand lists, after `TestSkillStructureValidatorSelection`.**
  - `_DOCS_NON_READING_TESTS: dict[str, tuple[str, ...]]`, reason to paths, as test-only DAMP data in the shape of `_KNOWN_CROSS_DOMAIN_READS` (`:2398-2450`). Seed it with `test_select_tests.py` itself, whose synthetic `docs/` paths the scan flags, and with five of the six known non-readers Context names. The sixth, `test_shellcheck.py`, holds neither signal (row 19), so listing it would fail the stale check below.
  - `_DOCS_READERS_THE_SCAN_CANNOT_SEE: dict[str, str]`, test path to the name of the function in it that reads `docs/`, in the shape of `_HAND_AUDITED_AGENTS_DIR_READERS` (row 21). It holds a reader in one of M2's `# Gaps:` cases, and each entry also goes in `DOCS_READING_TESTS`. It starts empty, because the scan flags all 20 M1 members (rows 5 and 6).
    - An entry stays when the scan later flags its file, because that flag may rest on a fixture or needle literal that a later edit removes (rows 6 and 7).
    - One comment line above the dict states it: `# An entry stays when the scan flags its file, since the flag may rest on an incidental literal.`
  - Flagged tests are `_docs_reading_modules` over every `_test_tree_modules` file, intersected with `_test_corpus`.
  - `_docs_audit_problems(flagged, corpus, docs_selection, listed_readers, unseen_readers, non_readers) -> list[str]`, a pure function, returns one line per problem, and every line names its path:
    - a corpus test that is flagged, that `_selection_covers` misses for `docs_selection`, and that no non-reader group lists, with its evidence; the line tells the author to add a reader to `DOCS_READING_TESTS` or a non-reader to `_DOCS_NON_READING_TESTS` with its reason;
    - a `DOCS_READING_TESTS` member that the scan does not flag and that is not a hand-listed reader, as stale; the line tells the author to check the test's read first, then either remove it from `DOCS_READING_TESTS` or add it to `_DOCS_READERS_THE_SCAN_CANNOT_SEE` with its reader function;
    - a listed non-reader that the scan does not flag, as stale; the line tells the author to remove it from `_DOCS_NON_READING_TESTS`;
    - a hand-listed reader that `_selection_covers` misses; the line tells the author to add it to `DOCS_READING_TESTS`;
    - a path in either reader list that a non-reader group also lists, or a listed path under `SKILLS_TESTS_DIR`.
  - No problem kind fails a hand-listed reader that the scan flags. Such an entry is redundant, not wrong. Failing it would push the author to delete the only record that the read is invisible, and a later removal of the incidental literal would then make the member stale with removal as the obvious fix.
  - `test_the_real_corpus_has_no_docs_audit_problem`: select `["docs/any-doc.md"]`, assert it is not the full suite, and assert `_docs_audit_problems` over the real corpus returns no line. Its stale check also proves both signals and propagation live on the real corpus, because `DOCS_READING_TESTS` holds an `rglob` reader (`test_nudge_transcript_toolkit.py`) and a helper-propagated reader (`test_setup_branch_records_archive.py`).
  - `_function_definitions_named(source, function_name)`, extracted from `:1243-1247`, returns every function and async function definition of that name anywhere in the source. The existing check at `:1235-1250` and the new one below both call it.
  - `test_each_hand_listed_reader_defines_its_reader_function` loops over the hand list rather than parametrizing over it, because a parametrize over the empty dict reports a skip on every run (row 24). It asserts each key is a file on disk whose source holds exactly one definition `_function_definitions_named` returns.
  - `test_function_definitions_named_finds_each_definition`, parametrized over synthetic sources holding zero, one and two definitions of the name, one of the two nested in a class, asserts the count. It pins the check's logic while the hand list is empty.
  - A parametrized test of `_docs_audit_problems` on synthetic inputs, independent of the real corpus, one case per outcome. Each failing case asserts exactly one line, containing the case's path.
    - Fails: flagged and unselected; a listed reader the scan does not flag; a listed non-reader the scan does not flag; a hand-listed reader the selection misses; a path listed as both reader and non-reader; a listed path under `SKILLS_TESTS_DIR`.
    - Passes: flagged and selected; flagged and classified; a hand-listed reader that is unflagged and selected; a hand-listed reader that is flagged and selected.
    - The flagged-and-unselected line also contains `DOCS_READING_TESTS` and `_DOCS_NON_READING_TESTS`. The stale-member line also contains `DOCS_READING_TESTS` and `_DOCS_READERS_THE_SCAN_CANNOT_SEE`. Both are substring checks, not the full text.
  - A parametrized scanner test in the shape of `:518-548`, one small `sources` dict per case.
    - Flagged: a module-level `REPO_ROOT / "docs" / "x.md"`, a function-body `Path("docs/x.md").read_text()`, an assigned `p = "docs/x.md"`, `"./docs/x.md"`, an f-string `f"{root}/docs/x.md"`, a bare string statement that does not open a body, `"docs/x.md" == path`, a chained comparison mixing `in` with `==`, `x in ("docs/a.md",)`, `REPO_ROOT.rglob("*.md")`, `REPO_ROOT.glob("*")`, `REPO_ROOT.iterdir()`, `os.walk(REPO_ROOT)`, an `rglob` on a root name the resolver binds (`ROOT = Path(__file__).resolve().parents[4]` in a key at `claude/.claude/scripts/tests/test_x.py`), a helper constant imported by name, a helper constant read as a module attribute, a helper function holding a docs literal, and a two-helper chain.
    - Not flagged: a module docstring, a class docstring and a function docstring that each name `docs/x.md`, a comment mention, `assert "docs/x.md" in err`, `assert "docs/x.md" not in err`, `"see docs/x.md"`, `"docstring"`, `"docs-site/x"`, `tmp_path.rglob("*")`, and an importer of the same helper that uses only a name holding no docs literal.
  - Before classifying any file, run the scan over the real corpus and count the flagged files outside `SKILLS_TESTS_DIR` that are neither M1 members nor the six seeds. If the count exceeds 25, stop and return the list to the dispatching session for the engineer, with no classification written beyond the seeds (row 6).
  - Otherwise classify each counted file only after reading the line its evidence names. A non-reader goes in `_DOCS_NON_READING_TESTS` with its reason. A reader goes in `DOCS_READING_TESTS`, the audit's own remedy, and the dispatch's return names each reader it added with its evidence line, because the PR body's reader count then changes.

  anchors: root, row5, row6, row7, row9, row10, row18, row19, row21, row24
- **M4. Other `test_select_tests.py` edits.**
  - Replace the six docs-row tests (`:1301-1343`) with one test parametrized over `docs/some-guide.md`, `docs/reports/2026-08-audit.md` and `docs/transcript-analysis.md`. It asserts a domain selection equal to `{SKILLS_TESTS_DIR, *DOCS_READING_TESTS}` in which every target except `SKILLS_TESTS_DIR` is a file on disk. That asserts the selection's shape, not an item count (row 1).
  - Remove the four doc constants from `_EXACT_MATCH_LITERAL_PATH_CONSTANTS` (`:2325-2328`).
  - Add `*_mod.DOCS_READING_TESTS` to `_FILE_TARGETS` (`:2365-2396`), because `test_every_directory_target_exists_on_disk` (`:2776-2783`) treats any other non-glob target as a directory.

  anchors: row1, row3
- **M5. Other files the change touches.**
  - `code-file-size-exceptions.toml`: write the two ceilings (`:262`, `:378`) the size check prints, as the branch's last edit (Verification step 5, row 13). Raising `test_select_tests.py`'s row is the size check's third remedy, chosen over a new test file (Alternatives, row 18).
  - `docs/transcript-analysis.md:2454`: the retirement step names `SESSION_CONFIG_KEYS_LOG_DOC_MD`, which M1 deletes. Rewrite it to "Remove `ROUTING_GUARD_CAPTURE_TEST_PATH`, which `DOCS_READING_TESTS` in `select-tests.py` also lists." and drop the sentence after it, whose only job was to justify removing that constant (row 14).
  - `CHANGELOG.md`: one `### Changed` bullet under `[Unreleased]`, as `:60`, `:628` and `:783` do for earlier selection changes (row 15). Draft: "**`select-tests.py` now selects `claude-skills/skills/tests/` and the tests outside it that read `docs/` for a change under `docs/`, instead of every hooks test and, for six docs files, every scripts test.** A test in `test_select_tests.py` flags a test whose source holds a `docs/` path literal or enumerates the repository root, and fails when a flagged test is neither listed as a reader nor classified as a non-reader. The flagging is a heuristic. It never re-checks a test classified as a non-reader, and a reader it cannot see must be listed by hand."

  anchors: row13, row14, row15, row17, row18

**Rows:**
1. The scope as Context's "Scope decided with the engineer" paragraph records it, including its exclusions and no item-count budget test. [engineer-verified: "Yes that scope works"]
2. Merge rows 46, 47 and 48 into one docs row, predicate `_is_under(p, DOCS_DIR)`, targets `(SKILLS_TESTS_DIR, *sorted(DOCS_READING_TESTS))`, plus an audit test. [engineer-verified: "I agree"]
3. The six doc constants (`select-tests.py:448-454`) appear only in rows 46-47, in `test_select_tests.py:1323` and `:2325-2328`, and in `docs/transcript-analysis.md:2454`. The test-side list holding four of them is `_EXACT_MATCH_LITERAL_PATH_CONSTANTS`, not `_FILE_TARGETS`. [verified: repo-wide grep for the six names]
4. `TestCrossDomainReadCompleteness` (`test_select_tests.py:396-426`) checks only module-level `Path` chains rooted at `__file__` or a seeded `helpers.py` name. It misses these readers:
   - a function-body read (`test_config_lib.py:1540`);
   - a bare string constant (`test_case_study_anchors.py:44`);
   - a path built by a call (`test_bash_floor.py:66-68`, read at `:420`);
   - an `rglob` over the repo (`test_nudge_transcript_toolkit.py:119`);
   - a helper constant read in a function (`test_setup_branch_records_archive.py:993` via `_branch_records_helpers.py:592`).

   It still fails for any module-level reader left out of `DOCS_READING_TESTS`, so it stays a second guard. [verified: reads of the resolver at `:81-152` and the cited lines]
5. Each M1 member builds or names a `docs/` path at the cited line. [verified: grep for the path construction; the read call itself was opened only for `test_bash_floor.py:420`, `test_config_lib.py:1540`, `test_nudge_transcript_toolkit.py:119` and `test_setup_branch_records_archive.py:993`] A member that turns out to read nothing is over-selection, the safe direction, and moves to the non-reader list.
   - Hooks: `test_bash_floor.py:66-68`, `test_case_study_anchors.py:44`, `test_config_lib.py:1540`, `test_config_set_doc_call_sites.py:281-282`, `test_cursor_adapter_gate_matrix_generated_entries.py:31`, `test_design_decision_files.py:85`, `test_doc_counts.py:777`, `test_hook_alignment.py:154`, `test_nudge_handoff_near_context_cap.py:118`, `test_nudge_transcript_toolkit.py:119`, `test_record_session_config_keys.py:43`.
   - Scripts: `test_branch_records_lib.py:55`, `test_setup_branch_records_archive.py:993`, `test_transcript_analysis_architecture_doc.py:11`, `test_transcript_period_cost.py:3012`, `test_transcript_review_cost_by_size.py:26-28`, `test_transcript_review_rounds.py:50-51`, `test_transcript_routing_guard_capture.py:103-105`, `test_transcript_routing_guard_compute.py:72`, `test_transcript_session_pricing.py:44`.
6. The first audit run will flag about 17 non-readers outside `SKILLS_TESTS_DIR` beyond the six seeds, in the kinds below. [unverified: a reviewer's approximate re-implementation of this scanner, with no `"ls-files"` signal, flagged 43 files outside `SKILLS_TESTS_DIR`: the 20 readers, the six seeds and 17 others; nothing was run this session]
   - Temporary-repo fixtures that write a `docs/` path, for example `test_require_stow_reminder.py:122`.
   - `docs/`-shaped data passed to the code under test, for example `test_send_back_skipped_self_review.py:80`, `test_review_pr_lib.py:127` and `claude-skills/skills/review-pr/tests/test_audit_execution_surface.py:67`.
   - Importers of a test module's docs-carrying constant that use only its text, for example `test_check_python_floor.py`, `test_install_sh_bash_floor.py` and `test_require_respond_pr.py`, which import `test_bash_floor.py`'s `Citation("docs/hooks.md", ...)` constants (`:66-68`).
   - A repo-root `glob` whose pattern cannot reach `docs/`, for example `REPO_ROOT.glob("plugins/*/hooks/*.sh")` (`test_lib_session_identity.py:155`).

   The count includes trees no docs row selected before: `claude/.claude/tests/` (`test_ci_path_filter.py:54`, `test_code_file_size.py:619`), `claude-skills/skills/review-pr/tests/` and `plugins/*/tests/`. Their flagged files need classification too.
7. Many tests assert that a message cites a docs path, as a needle searched for in other text (`test_ci_watch.py:447`, `test_config_get.py:80`, `test_config_set.py:211`, `test_cleanup_merged_branches.py:4900`, `test_transcript_ledger_common.py:377`, `test_worktree_ensure.py:681`). A needle is compared, never opened, so excluding it drops a non-reader class without hiding a read. `test_nudge_transcript_toolkit.py:119` reads every `.md` through `REPO_ROOT.rglob` with no `docs` literal anywhere in the file, so a literal-only scan misses it. [verified: reads and grep]
8. `_branch_records_helpers` is imported by 14 test files, and only `test_setup_branch_records_archive.py` uses `SETUP_DOC_PATH` (`:38`, `:570`, `:993`). `claude/.claude/tests/helpers.py`, which nearly every test imports, holds no M2 signal, so name-level propagation does not fan out from it. [verified: grep for `_branch_records_helpers` and `SETUP_DOC_PATH`; grep of the helper modules for the three signal shapes]
9. `_is_test_source_change` (`select-tests.py:991`) selects `SELECT_TESTS_TEST_PATH` for a change to any `test_*.py` under a `tests/` directory, so the audit runs locally whenever a test file changes. [verified: `select-tests.py:991`, docstring at `test_select_tests.py:437-441`] A change to a non-`test_` helper module outside `claude/.claude/scripts/` is not guaranteed to select it locally, and CI catches that case (G1). [unverified: reasoning from the rule tables, not a probe]
10. No code under `claude/.claude/` outside its test trees reads `docs/` at runtime. Its `docs` mentions are URLs in comments and cited paths in messages, such as `transcript_analysis/review_rounds.py:668`. So the subprocess gap in M2 has no current instance. [verified: grep]
11. A code file under `docs/` is a separate defect, not a case the docs row must route, so row 2's predicate takes no code-file exclusion. [engineer-verified: "Code files should not live under docs/ - that would be a different defect."]
12. The six test-file sets at `select-tests.py:325-369` are frozensets that their rows pass through `sorted` (`:879-919`), and `CURSOR_ADAPTER_READING_TESTS` (`:53`) is the one tuple. `TRANSCRIPT_REVIEW_ROUNDS_TEST_PATH` (`:180`), `DOC_COUNTS_TEST_PATH` (`:251`), `ROUTING_GUARD_CAPTURE_TEST_PATH` (`:466`) and `DESIGN_DECISION_FILES_TEST_PATH` (`:494`) already exist. [verified: reads]
13. Exception ceilings are exact in both directions (`docs/design-decisions/code-file-line-limit.md:47-50`, `claude/.claude/tests/code_file_size.py:349-352`). CI counts the branch merged with main, and the check's message says to merge `origin/main` before writing a printed value (`code_file_size.py:53-56`). Its procedure for a mismatch that came from `main` begins "Fetch `origin/main`, merge it into the branch" (`:70`). The check counts the working-tree lines of every tracked file, and a new file counts once staged (`code_file_size.py:171-181`, `select-tests.py:1004`). `select-tests.py` sits at 1448 (`code-file-size-exceptions.toml:262`) and `test_select_tests.py` at 4219 (`:378`). [verified: reads]
14. `docs/transcript-analysis.md:2454` sits in a living retirement procedure, not a preserved record, and it names a constant M1 deletes. [verified: read of `:2448-2467`]
15. `CHANGELOG.md` records earlier selection changes to these same rows (`:628`, `:783`) and to `.rgignore` (`:60`). [verified: grep]
16. `select-tests.py` lists itself in `GLOBAL_TRIGGER_PATHS` (`select-tests.py:555-559`), so every local `select-tests.py` run on this branch selects the full suite. [verified: read of `select-tests.py:548-559`]
17. `CHANGELOG.md` stays in this plan's scope. anchors: root [engineer-verified: "Keep it (Recommended)"]
18. The scanner reuses five private helpers of `test_select_tests.py`: `_SEED_REPO_PATHS` (`:56`), `_resolve_module_level_repo_paths` (`:129`), `_test_corpus` (`:155`), `_selection_covers` (`:176`) and `_imported_module_basenames` (`:187`). The size check's message says "take the first remedy that fits", listing a new module or test file first and a raised row third (`claude/.claude/tests/code_file_size.py:37`, `:416-418`). Sibling test modules import private helpers with `from .test_<module> import`: `grep -rn "^from \.test_" claude/.claude/hooks/tests/` matches 42 lines in 30 files, and `claude/.claude/scripts/tests/test_transcript_review_rounds.py:43` does. The row at `select-tests.py:991` selects only `SELECT_TESTS_TEST_PATH`, and `test_select_tests.py:1448-1451` asserts that set for a test-file change. [verified: reads and grep]
19. An `"ls-files"` string signal would flag nine test files outside `SKILLS_TESTS_DIR` that no other signal flags. None of them reads `docs/`. Three of them, `test_lib_gate_diff_base.py`, `test_git_repo_builders.py` and `test_transcript_shared_fixtures.py`, run `git ls-files` in a temporary repository. [unverified: a reviewer's approximate re-implementation of the scanner and reads of those files] `test_shellcheck.py` holds no `docs` literal and no `rglob`, `glob`, `iterdir` or `walk` call. [verified: grep]
20. No production module outside the test trees reads `docs/` today. `plugins/`, `claude-skills/`, `scripts/` and `install*.sh` mention it only in comments and messages, as `claude/.claude/` does (row 10). [unverified: a reviewer's grep]
21. `_HAND_AUDITED_AGENTS_DIR_READERS` (`test_select_tests.py:551-558`) pairs each hand-audited target with the name of its reader function, and `:1235-1250` checks that each target defines exactly one function of that name. For the rules rows, `select-tests.py:489-490` already tells authors to add by hand a reader `TestCrossDomainReadCompleteness` cannot see. [verified: reads]
22. `/tmp/stm60/measure.py` takes its 60 commits from `git log --first-parent -n 60 origin/main` at run time (`:27`) and records each as an 8-character prefix in `out[].c` (`:33`). It writes `/tmp/stm60/result.json`, which holds the "before" data, unconditionally (`:44`). It counts items per file from the one-time snapshot `/tmp/stm60/collect.txt` (`:7-8`). It loads the `select-tests.py` under its working directory (`:2-5`). It computes each commit's path list (`:30`) and records none of it (`:33-34`). [verified: read]
23. This plan goes ahead at its `Projected diff:` without a split. anchors: root [engineer-verified: "Proceed anyway"]
24. `pyproject.toml:24` sets `-ra`, and the file sets no `empty_parameter_set_mark`, so a test parametrized over an empty dict reports a skip on every run. [verified: grep of `pyproject.toml`; pytest's default of skipping an empty parameter set was not re-read this session]
25. Rows 46-48 match only paths under `docs/` (`select-tests.py:448-454`, `:957-969`), so a commit that touches no `docs/` path selects the same targets with the base's `select-tests.py` and with this branch's. [verified: read]

## Critical files

- `claude/.claude/scripts/select-tests.py`: M1.
- `claude/.claude/scripts/tests/test_select_tests.py`: M2, M3 and M4.
- `code-file-size-exceptions.toml`: the two ceilings (M5).
- `docs/transcript-analysis.md`: line 2454 (M5).
- `CHANGELOG.md`: one `[Unreleased]` bullet (M5).

Reuse instead of writing a second parser: `_test_corpus` (`test_select_tests.py:155`), `_resolve_module_level_repo_paths` (`:129`) with `_SEED_REPO_PATHS` (`:56`), `_selection_covers` (`:176`), `_imported_module_basenames` (`:187`), and `_is_under` (`select-tests.py:562`). The hand list follows `_HAND_AUDITED_AGENTS_DIR_READERS` (`test_select_tests.py:551-558`), and its function check shares `_function_definitions_named`, extracted from `:1243-1247`, with the existing check at `:1235-1250`.

Dispatch split: one `code-writer` dispatch for all five files. The test file reads `select-tests.py`'s constants, so the two cannot be specified apart. The dispatch stops at M3's count stop condition when it fires, and otherwise its return names any reader it added to `DOCS_READING_TESTS`.

Projected diff: about 530 lines, roughly 55 in `select-tests.py`, 465 in `test_select_tests.py` and 10 across the other three files. That is above the 400-line threshold `/plan-review` asks about.

## Verification

1. While iterating: `scripts/venv-run.sh pytest claude/.claude/scripts/tests/test_select_tests.py`.
2. Confirm on the real corpus what M3's synthetic `_docs_audit_problems` cases pin permanently, reverting each probe. Drop `test_setup_branch_records_archive.py`, then `test_nudge_transcript_toolkit.py`, then `test_case_study_anchors.py` from `DOCS_READING_TESTS`. Each run must fail `test_the_real_corpus_has_no_docs_audit_problem` naming the dropped file and its evidence line, while `TestCrossDomainReadCompleteness` passes, since none of the three is visible to it (row 4).
3. Lint: `scripts/venv-run.sh ruff check claude/.claude/ claude-skills/ plugins/ evals/`.
4. For the PR body, measure docs-only selection sizes before and after over the 60 commits `/tmp/stm60/result.json` already records (row 22).
   - Copy `/tmp/stm60/measure.py` and change three places: take the commit list from `result.json`'s `out[].c` instead of `git log` (`:27`), add each commit's `paths` to its record (`:33-34`), and write the file its first argument names instead of `result.json` (`:44`).
   - Run the copy from this worktree's root, so it loads the branch's `select-tests.py`, with the same `/tmp/stm60/collect.txt`, writing `/tmp/stm60/result-after.json`. `result.json` stays the "before" data.
   - Control: every commit whose `paths` hold no path under `docs/` has the same `n` in both files (row 25). A difference means `result.json` did not come from the base's `select-tests.py`. Then run the copy from a checkout of the branch's merge-base (`git worktree add <tmp> <merge-base>`), writing `/tmp/stm60/result-before.json`, use that as the "before" data, check the control again, and remove the checkout.
   - A docs-only commit is one whose every path sits under `docs/`. The PR body names the docs-only commit ids its figures cover. It also names the method: the 60 pinned commit ids, per-file item counts from one collection snapshot for both runs, and the control. It says the script is a local scratch artifact outside the repository.
5. As the branch's last edit (row 13), run `git fetch origin main`, merge `origin/main` into the branch, run `scripts/venv-run.sh pytest claude/.claude/tests/test_code_file_size.py`, and write the ceilings it prints for the two `.py` files into `code-file-size-exceptions.toml`. Repeat this step after any later edit to either file, a review-fix edit included.
   - Immediately before every push, run `git fetch origin main`, then `git log --oneline HEAD..origin/main -- claude/.claude/scripts/select-tests.py claude/.claude/scripts/tests/test_select_tests.py`. When it prints a line, repeat this step before pushing. Then re-run the size check.
   - A `main` commit that lands between the push and CI's merge still turns CI red, and the size check's printed procedure covers it (`code_file_size.py:70`).
6. The documented scoped command is `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py`. On this branch it reports a `global-trigger` selection and runs the full suite (row 16), the first full-suite case `CLAUDE.md` names. `/ready-for-review` runs it, and CI's full run on push is the authoritative pass (G1).

## Out of scope

- Rows 42, 29, 1 and 64, the evals pricing row and the global triggers: the agreed scope excludes them (row 1). That includes `select-tests.py`'s own global-trigger entry (row 16), though M1 edits the same file.
- Per-file selection inside a test directory: `SKILLS_TESTS_DIR` stays whole (rows 1 and 2).
- The `SECURITY.md` and `CONTRIBUTING.md` paths no row maps: the agreed scope excludes them (row 1).
- Any change to the selection log, and an item-count budget test: the agreed scope excludes both (row 1).
- Scanning `evals/` for docs readers: the docs rows never selected `evals/` either, and `_test_corpus` already leaves it out (`test_select_tests.py:155-173`), so a reader there is a gap this change neither opens nor closes.
- Splitting `select-tests.py` or `test_select_tests.py`: issue 1603 owns both splits (`code-file-size-exceptions.toml:261-265`, `:377-381`).
- A guard test that fails on a `.sh` or `.py` file under `docs/`: such a file is a separate defect (row 11), and `docs/` holds none today (Glob `docs/**/*.{sh,py}` matched nothing). If one lands, the docs row would not select `test_shellcheck.py` or `test_shell_lib_function_liveness.py`. Those two sweep every tracked shell or Python file (`test_shellcheck.py:61-101`, `test_shell_lib_function_liveness.py:126`). CI's full run catches that case (G1).
