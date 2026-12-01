# Fix the transcript readers' project-slug rule

## Context

Goal: make every reader of Claude Code's `projects/<slug>/` transcript directories compute the same slug for a working-directory path as the branch-records archive writer does, so a reader and the writer never disagree about which directory holds a worktree's sessions.

Ask: "Start PR 2" — the second of the four changes in `.claude/plans/archive-transcripts-with-branch-records.md` (first PR merged as #1667): "A second PR fixes the transcript readers' slug rule, a third makes readers scan the archive, and a fourth deletes an original once its archive copy verifies." Also carried from that plan's Verification step 1: a by-hand slug check against real `claude -p` sessions, and the open question of how a non-ASCII or over-200-character path is slugged.

Why now: the writer (`claude/.claude/scripts/_branch-records-lib.sh`) writes every character other than an ASCII letter or digit as `-`, which the first plan records as an engineer-verified decision. The readers still spell the rule three different ways: `/` and `.` only in `transcript_analysis/scope.py`, `/` alone in `analyze-context.py` and two `evals/` sites, and both spellings accepted in one eval. A path holding `_`, a space, `@`, `+` or `~` is therefore found by the writer and missed by a reader, or the reverse, with no message.

Intended outcome: one documented slug rule, one shared definition on the Python side pinned against the bash writer's rule, every reader and test copy using it, and the non-ASCII and long-path behavior recorded from a real run or stated as unverified.

## Approach

`scope._path_to_project_slug` becomes the one Python definition of Claude Code's project-directory rule. The rule writes every character other than an ASCII letter or digit as `-`. `analyze-context.py` and the two eval harnesses call it instead of keeping their own spellings.

The tests' copies collapse into one independent spelling in `claude/.claude/tests/helpers.py`. Beside it sit two spelled-out path-and-name pairs, which the writer's tests, the reader's tests and the helper's own pin all assert. The reader and the writer slug the same path text, so they agree with each other. Whether Claude Code names that text or its resolved form for a checkout reached through a symlink is unconfirmed, and the docs say so. The bash writer does not change, and a name Claude Code shortens past 200 characters stays a documented limit.

Alternatives set aside:
- A new dependency-free module, or `_config_dir.py`, as the rule's home. `scope.py` already holds the function, its three production callers and its test call sites, so moving it means an alias in `scope.py` or renaming every caller, and a new module also needs new `select-tests.py` rows.
- Keeping each eval's own spelling, fixed to the broad rule, so `evals/` never imports `scope`. That is a second production definition, which CLAUDE.md's single-source rule names a defect.
- A `scope` import and a `sys.path` insert in `measure_main_session_rule_adherence.py`. It already imports `run_skill_evals` (:43), whose `compute_session_store_dir` gives the same one name.
- A test that compares `scope` with a copy of the bash expression. It tests the copy, not the writer.
- Extracting the writer's slug into its own bash function. The writer's direct tests already prove which directory it reads, so the pin needs no writer change.
- Pinning each side only to its own literals. A rule changed on one side, with that side's literals updated, would leave the other side's tests passing.
- A reader test in the writer's test file, against that file's literals. `.claude/rules/transcript-analysis-tests.md` puts a test in the file named for its subject, and that test's subject is `scope`.
- Matching a shortened name by its first 200 characters. The suffix's derivation is unknown (G1), and a prefix match admits any other path whose name shares those characters, the match `_repo_scoped_project_slugs` refuses (`scope.py:108-111`).
- A reader-side notice when a derived name passes 200 characters. The writer shares the miss and it predates this change, so it is no reader-writer disagreement, and the threshold rests on one probed name (G1).
- Resolving each path before slugging it. The writer slugs the path it is given (row 3), so a resolve on the reader side alone would split the reader from the writer.
- Resolving the eval harnesses' temp paths, so their stores are found on macOS. That leak predates this change and lies in the rule's input, not the rule, so Out of scope names it and the CHANGELOG scopes its claim.
- An unpinned `sed` for the doc's fallback, or a Python one-liner. An unpinned `sed` keeps `é` in a common UTF-8 locale (G3). A one-liner would also cover a non-ASCII path, but it lengthens the command for a narrow case the doc can state instead.

**Assumption ledger.**

**Root:** Claude Code files a session under `<config-dir>/projects/<name>/` (G1). The archive writer computes `<name>` with every character other than an ASCII letter or digit as `-`, but the Python readers compute it three other ways. So for a path holding such a character, a reader misses or mis-scopes that path's sessions, and `run_skill_evals.py` leaves a session store it means to remove, with no message. This plan gives the Python side one definition that matches the writer, moves every copy of the rule onto it or onto one test-side spelling, and pins both sides to one set of spelled-out names, so a test fails when they disagree.

**Givens:**
- G1. Claude Code names the project directory from the session's startup directory. Anthropic owns that rule, and nothing read publishes it.
  - `/`, `.`, `_`, a space, `@`, `+`, `~` and `é` each became one `-`, so every name probed equalled `re.sub(r"[^A-Za-z0-9]", "-", <pwd -P output>)`. [verified: the dispatching session's probe this session on Linux, bash 5.2.21, a UTF-8 locale, relayed to the architect, who did not read its output]
  - A name past 200 characters became its first 200 characters, then `-` and a 6-character suffix, in the one case probed. [verified: the same probe, one 232-character name] What the suffix is computed from is unknown. [unverified]
  - An in-repo docstring says Claude Code names the resolved path when `mkdtemp` returns one under macOS's `/var` symlink. [verified: `evals/measure_subagent_model_resolution.py:831-838`, read; the claim was not probed this session]
  - Not probed: a character outside Unicode's Basic Multilingual Plane, a locale other than UTF-8, a symlinked path, and macOS. [unverified]
- G2. Bash writes a non-ASCII character as one `-` in a UTF-8 locale and as one per byte in the C locale. The bash project owns that behavior. [verified: `_branch-records-lib.sh:426` and `test_branch_records_transcript_archive.py:265-309`, read, not run]
- G3. `sed 's/[^A-Za-z0-9]/-/g'` writes a non-ASCII character differently per locale. GNU owns that behavior. [verified: the platform reviewer's GNU sed 4.9 run, relayed; the architect ran nothing, and BSD `sed` was not run]
  - Under `LC_ALL=C` it writes one `-` per byte of `é`.
  - Under `en_US.utf8` it keeps `é`, because the range widens there.
  - Under `C.utf8` it writes one `-`, as Python does.
  - Every locale run agreed with Python for an ASCII path.

**Rows:**
1. [engineer-verified: "All production readers and their test copies (Recommended)"], the option label selected on which sites this PR changes. Covers: every production reader of the rule and every test copy of it changes in this PR.
   - The label's description, which named the sites and "one shared Python definition pinned against the bash writer's rule", was the dispatching session's proposal. [unverified: not the engineer's words]
   - This plan reads "test copies" as copies of the rule, not tests that call `scope._path_to_project_slug` to name a fixture (Out of scope). [unverified: the architect's reading]
2. [engineer-verified: "You run the script"], typed on who runs the slug probe. Covers: the dispatching session ran the probe before design, and G1 rests on that run.
3. The writer's rule is `${worktree//[^A-Za-z0-9]/-}` (`_branch-records-lib.sh:439`), which `.claude/plans/archive-transcripts-with-branch-records.md` row 7 records as an engineer decision from an earlier session. [verified: both read]
   - It slugs its `WORKTREE` argument as given, with no resolve (`_branch-records-lib.sh:434-439`). [verified: read] Where its callers take that path from was not traced. [unverified]
4. The production readers. [verified: grep this session across `*.py` and `*.sh` for `replace("/", "-")`, `[/.]` and `[^A-Za-z0-9]`, plus the callers of each]
   - `scope._path_to_project_slug` (`scope.py:85-93`), called at `scope.py:121` inside `_repo_scoped_project_slugs`, at `routing_guard.py:945` and at `reviewer_reads.py:939`. `_repo_scoped_project_slugs` is called at `scope.py:661`, `skill_invocation.py:113` and `routing_guard.py:944`.
   - `analyze-context.py:62-63`, used at :310.
   - `evals/run_skill_evals.py:740-752`, whose `/`-only name feeds the cleanup at :1514-1520.
   - `evals/measure_main_session_rule_adherence.py:1857-1861`, which returns both spellings to the deletion gate at :2321.
   - Callers that follow M1 with no edit. [verified: the backend and platform reviewers' caller traces, relayed; the architect read only the `measure_explore_recall.py` lines]
     - `evals/review_bench/mine_review_rounds.py:64` calls `_repo_scoped_project_slugs`.
     - `scope.py:661` serves every `--this-repo` subcommand through `_resolve_project_scope`, the publication-scoped `cost --summary`, `read-cost`, `cost-counts` and `review-cost-by-size` among them.
     - `routing_guard.py:951-953` matches orphaned worktree directories by a `startswith` on the main checkout's name.
     - `compute_session_store_dir` is also called at `evals/measure_explore_recall.py:839` and `:891`, and at `evals/measure_subagent_model_resolution.py:887` and `:905`.
   - Unaffected: `redaction.py:23-44` reads directory names from disk, and `publication_scope.py:61-75` hashes worktree paths. [verified: the backend reviewer's read, relayed]
5. The test copies and the literals that encode the old rule. [verified: the same grep, plus a grep of `test_*.py` for slug-shaped literals; a test that encodes the old rule some other way surfaces only in Verification step 2]
   - Copies: `tests/_branch_records_helpers.py:576-578` (already the broad rule); `tests/test_transcript_cli_bootstrap.py:1380-1381` and `:1405`; `tests/test_analyze_context.py:286`, through `cwd_to_project_key`; `claude-skills/skills/tests/test_trigger_detector.py:1138`, `:1154` and `:1159`; `evals/test_measure_main_session_rule_adherence.py:4201`, `:4927`, `:4939`, `:4946`, `:4979`, `:5042` and `:5052`.
   - Old-rule literals: `tests/test_transcript_scope.py:441`, `:444-445` and the `[/.]` in `:514`; `tests/test_transcript_skill_invocation.py:578-592`, whose case needs a derived slug that keeps `*`; `evals/test_measure_main_session_rule_adherence.py:4905-4911`, which tests the function M2 deletes.
6. The docs that state a rule: `docs/transcript-analysis.md:87`, `:90` and `:2344`; `evals/README.md:275-276`; `docs/agent-branch-records.md:112-113` and `:186`. Of these, :112 and :186 stay true. [verified: grep and read]
7. The imports M2 needs already have precedent. [verified: read]
   - `analyze-context.py:28` already imports `scope`.
   - `run_skill_evals.py:56` already puts `claude/.claude/scripts` on `sys.path`, and `evals/review_bench/mine_review_rounds.py:32` already imports `scope` from `evals/`.
   - `measure_main_session_rule_adherence.py:43` already imports `run_skill_evals`.
8. `select-tests.py` and the new `scope` import. [verified: read, not run]
   - `scope.py` is already in `_REVIEW_BENCH_SCRIPTS_DEPENDENCIES` (`select-tests.py:146-158`), so the ground-truth walk from every `evals/run_*.py` and `evals/measure_*.py` (`test_select_tests.py:1092-1155`) reaches no new file.
   - `test_skills.py` and `test_trigger_detector.py` import `run_skill_evals` (`select-tests.py:369-374`), so they gain a dependency on the transcript_analysis package, which its row (`select-tests.py:1038`) does not select them for.
   - `test_select_tests.py:1933-1949` is the only test that pins that row's exact selection. The other cases check one target's membership. [verified: the staff-sdet and platform reviewers' reads, relayed]
9. `code-file-size-exceptions.toml` holds each listed file's exact line count (its line 3), and the check fails a count that is higher or lower (`code_file_size.py:337-353`). [verified: the table read; the check's lines relayed by the platform reviewer]
   - Nine files this plan changes have rows: `scope.py`, `helpers.py`, `run_skill_evals.py`, `measure_main_session_rule_adherence.py`, `test_measure_main_session_rule_adherence.py`, `test_trigger_detector.py`, `select-tests.py`, `test_select_tests.py` and `test_transcript_cli_bootstrap.py`. [verified: the rows read; the platform reviewer's `wc -l` matched all nine ceilings]
   - `tests/test_transcript_scope.py` has 962 lines and no row, so it must stay under 1,000. [verified: line count]
10. CPython's `tempfile` draws names from lowercase letters, digits and `_`, so `run_skill_evals.py`'s `/`-only name misses the store of any `mkdtemp` project whose name drew a `_`. [verified: CPython 3.12's `tempfile._RandomNameSequence.characters`, read by the architect; 3.14.10's, read by the backend reviewer]
11. The eval deletion gate (`measure_main_session_rule_adherence.py:2315-2324`) finds a sample's store by session id. It deletes that store only when its name is one `own_session_store_dir_names` returns. Narrowing that set to one name therefore only removes an accepted name. [verified: read] The dropped `/`-only name differs from Claude Code's whenever the path holds a character such as `.` or `_`, and G1 says Claude Code never writes it for such a path. [unverified: follows from G1]
12. After M1 no derived slug holds `*`, `?` or `[`, so the literal match in `_iter_scoped_sessions` (`scope.py:389-392`) has no derived-slug case. The rewritten skill-invocation case (M5) catches a derivation that keeps `*`, but not a switch to glob matching on its own. [unverified: reasoning] This is accepted, because a glob of a name with no metacharacter matches only that name.
13. Choices with no engineer answer. [unverified: the architect's defaults, not the engineer's words]
    - The bash writer does not change.
    - No reader matches a shortened name or warns when a derived name passes 200 characters. The docs state the limit.
    - No path is resolved before slugging. On macOS, `run_skill_evals.py`'s cleanup therefore still leaves its store, and the adherence gate leaves its store in place with a notice.
    - The test-side spelling and the shared path-and-name pairs live in `helpers.py`.
    - The rule's one doc home is a new "project directory" bullet under `docs/transcript-analysis.md` § "Terms".
    - The doc's `--projects` fallback runs `LC_ALL=C sed 's/[^A-Za-z0-9]/-/g'`, and the doc says it is right for an ASCII path only (G3).
    - One CHANGELOG entry under Unreleased, Changed.
14. The `select-tests.py` rule-table change and its pin in `test_select_tests.py` stay in this plan's scope. [engineer-verified: "Keep it (Recommended)"] anchors: root
15. Narrowing the eval deletion gate in `evals/measure_main_session_rule_adherence.py` to the one name Claude Code writes stays in this plan's scope. [engineer-verified: "Keep it (Recommended)"] anchors: root
16. The `code-file-size-exceptions.toml` ceiling changes stay in this plan's scope. [engineer-verified: "Keep it (Recommended)"] anchors: root

**Mechanisms:**
- M1. `scope._path_to_project_slug` (:85-93) returns `re.sub(r"[^A-Za-z0-9]", "-", path)` for the path it is given, unresolved. anchors: root, row3, row4.
  - Its docstring keeps only facts the code does not show, one sentence each:
    - The name is Claude Code's project-directory name.
    - `_branch-records-lib.sh` writes the same rule.
    - `test_transcript_scope.py` and the transcript-archive tests pin the two to one set of shared names.
    - Claude Code shortens a name past 200 characters with a suffix this function does not compute.
  - `_iter_scoped_sessions`'s docstring (:389-392) drops its claim that a home or username path puts `*`, `?` or `[` into a slug, which M1 makes false.
- M2. Every other production reader calls M1. anchors: row4, row7, row10, row11.
  - `analyze-context.py` deletes `cwd_to_project_key` (:62-63), and :310 calls `scope._path_to_project_slug(str(Path.cwd()))` through the existing `scope` import (:28).
  - `evals/run_skill_evals.py` imports `scope` from `transcript_analysis` on the line after its `_config_dir` import (:57), with the same `# noqa: E402`. The insert at :56 runs on every import of the module, a spawned worker's included.
  - `compute_session_store_dir` (:740-752) names the directory with M1. Its docstring and the comment at :1514-1517 stop stating a rule.
  - `evals/measure_main_session_rule_adherence.py` deletes `own_session_store_dir_names` (:1857-1861). The gate at :2321 compares `store_dir` with `self.config.projects_root / run_skill_evals.compute_session_store_dir(project_dir).name`, through the existing import (:43), so the module gains no import and no `sys.path` insert.
- M3. `project_slug` moves, unchanged, from `tests/_branch_records_helpers.py:576-578` to `claude/.claude/tests/helpers.py`. Every copy in row 5 whose path is built at run time uses it. anchors: row1, row5, row9.
  - It stays a spelling separate from M1. CLAUDE.md § "Engineering Judgment" has a test spell out a value the code under test parses outside its process, rather than derive it from that code. So the tests use it, not `scope`, though the Context speaks of every test copy using the shared definition.
  - Its docstring adds that it is spelled apart from `scope._path_to_project_slug` on purpose, the fact `test_transcript_cli_bootstrap.py:1380`'s comment carried.
  - `_branch_records_helpers.py` imports it from `helpers`, so its four importers stay unchanged.
  - A test whose path is fixed asserts a spelled-out name instead, so a helper and `scope` that drift together still fail it.
  - A spelling local to each of the three test trees fails: it is a second test file's copy of a helper, which the same CLAUDE.md bullet names a defect.
  - A new module under `claude/.claude/tests/` is the size table's first remedy, and it fails here.
    - It needs its own `select-tests.py` constant.
    - It needs a row covering importers in three trees, which `test_select_tests.py:2879-2909` enforces for every such module.
    - `helpers.py` already selects the full suite (`select-tests.py:597-604`).
    - The size-table row for `helpers.py` bars only a helper one tree uses (`code-file-size-exceptions.toml:491`).
- M4. One set of spelled-out names pins the writer, the reader and the helper. anchors: root, row1, row3.
  - `helpers.py` gains two path-and-name pairs, the names spelled out:
    - `/Ab.c d_e@f+g~h/_w7` and `-Ab-c-d-e-f-g-h--w7`, holding every ASCII character G1 lists, two of them adjacent.
    - `/café/w` and `-caf--w`, the name a UTF-8 locale gives.
  - A one-line comment above them names the Claude Code version whose probe wrote names this way (Verification step 1).
  - `tests/test_branch_records_transcript_archive.py` takes `_WORKTREE_PATH`, `_SLUG`, `_NON_ASCII_WORKTREE` and `_UTF8_LOCALE_SLUG` from those pairs in place of its own definitions (:46-49, :265, :268). Its faithful-copy test (:137-153) and UTF-8 test (:296-303) then pin the writer to them. `_C_LOCALE_SLUG` stays local, because only the writer computes it.
  - That file's side-assertion at :142 becomes one parametrized test that `project_slug` returns each pair's name.
  - M5's table pins `scope` to the same pairs in `tests/test_transcript_scope.py`. A rule changed on either side then fails a test, even with the pairs updated to match it.
- M5. The reader's own unit pins, in `tests/test_transcript_scope.py` unless named otherwise. anchors: row5, row12.
  - `TestPathToProjectSlug`'s two `<user>` cases (:440-445), which M1 turns into `-home--user--repo`, become one parametrized case. It pairs paths with spelled-out names: M4's two pairs, and `/home/<user>/repo/.claude/worktrees/b` with `-home--user--repo--claude-worktrees-b`.
  - The collision case (:447-452) becomes parametrized over three pairs of paths that share one name, and its docstring states the new rule. The pairs are `/home/<user>/a/b` with `/home/<user>/a.b`, `/w/my_app` with `/w/my-app`, and `/w/my app` with `/w/my-app`.
  - `test_this_repo_slug_collision_admits_foreign_project_with_identical_slug` (:511-543) takes `/a/b_c` as its foreign path, which collides with `/a/b/c` only under the new rule. Its docstring states the new rule in place of `[/.]`.
  - In `tests/test_transcript_skill_invocation.py`, `test_scope_matches_by_literal_name_not_glob` (:572-605) keeps `/r*/main` as the checkout and seeds three directories: `-r--main`, the name M1 gives it; `-r*-main`, the name the old rule gave it; and `-rX-main`, which a glob of the old name matches. Only the first may be read.
    - The test takes a name saying it pins which directory the rule names, since it can no longer tell a literal match from a glob.
    - Its docstring and the :589-592 comment say the same.
  - `tests/test_transcript_scope.py` stays under 1,000 lines.
- M6. The eval, skill and `analyze-context` tests. anchors: row1, row5, row10, row11.
  - In `evals/test_measure_main_session_rule_adherence.py`, the launchers at :4201, :4927, :4939, :4979, :5042 and :5052 name the store with `project_slug`, and the test of the deleted function (:4905-4911) goes.
  - :4925-4932 folds into :4934-4948. That case keeps :4946's check, now against `project_slug`, that the sample's project directory holds a character the `/`-only spelling keeps, so a gate back on that spelling fails it.
  - A new deny case seeds a store under the `/`-only spelling of the same project directory. It asserts the gate leaves that store in place with the "left ... in place" notice. Its precondition asserts the two spellings differ, so a gate that accepts both names fails it.
  - In `claude-skills/skills/tests/test_trigger_detector.py`, the fixed paths at :1137 and :1153 gain a `_`, as `/tmp/claude-eval-bd-abc_123` and `/tmp/claude-eval-bd-run_123`.
    - :1138-1139, :1154 and :1159 assert spelled-out names: `-tmp-claude-eval-bd-abc-123`, `-tmp-claude-eval-bd-run-123` and `-tmp-some-unrelated-project`.
    - A `/`-only `compute_session_store_dir` then fails both tests.
  - In `tests/test_analyze_context.py`, the test at :270-292 runs from a directory named `a.b_c d` under `tmp_path`, through `monkeypatch.chdir`.
    - Its header assertion names `project_slug(tmp_path) + "-a-b-c-d"`, so the discriminating part is spelled out whatever the checkout path.
    - A new test seeds a session under that name and asserts `main()` hands that session to `analyze_session`.
- M7. `select-tests.py:1038`'s transcript_analysis package row adds `SKILLS_TESTS_IMPORTING_SKILL_EVALS_RUNNER` to its targets. anchors: row8.
  - The comments at :312-315, :369-370 and :825-827 are updated to name `run_skill_evals.py`'s `scope` import as the skills set's link to the package. :824 stays true, because `run_skill_evals.py` still imports `_config_dir`.
  - `test_select_tests.py:1933-1949` adds that set to its exact expectation and names the edge in its docstring.
  - Leaving the row alone fails: the repo's `CLAUDE.md` § "Commands" calls a path `select-tests.py` cannot map a bug in its rule table.
- M8. Every changed file with a row in `code-file-size-exceptions.toml` takes the count the check prints, run after the last edit. anchors: row9.
  - `helpers.py` grows and takes the table's third remedy, raising its row, for the reason M3 gives.
  - `scope.py`, `select-tests.py` and `test_select_tests.py` may grow by a few lines and take the third remedy. The first two remedies, a new module and a split, do not fit: the growth is docstring, comment and rule-table text tied to code that stays in those files, and a split is a refactor beyond the Ask.
  - `test_measure_main_session_rule_adherence.py` should not grow, because the deleted test and the fold remove about as many lines as the deny case adds. If it grows, it takes the third remedy, because the deny case pairs with the allow case it inverts.
  - `run_skill_evals.py`, `measure_main_session_rule_adherence.py`, `test_trigger_detector.py` and `test_transcript_cli_bootstrap.py` should not grow, so their ceilings only fall. [unverified: estimates until the check runs]
- M9. Docs and changelog. anchors: row6, row13.
  - `docs/transcript-analysis.md` § "Terms" gains a "project directory" bullet as the rule's one home. It states five things:
    - Claude Code names a session's project directory from its startup directory, writing every character other than an ASCII letter or digit as `-`.
    - Paths that differ only in such characters share one directory.
    - Claude Code shortens a name past 200 characters. No reader computes the shortened name, so that path's sessions are missed with no message.
    - A character outside the Basic Multilingual Plane is not confirmed.
    - A checkout reached through a symlink is not confirmed. The readers slug the path `git worktree list` prints, and Claude Code may name the resolved path instead (G1).
  - :87 drops its "replacing `/` and `.`" clause, and :2344 defines `<main-project-slug>` by pointing at "Terms".
  - :90's fallback pipes `dirname`'s output through `LC_ALL=C sed 's/[^A-Za-z0-9]/-/g'` in place of `tr '/.' '-'`. The text after it says two things (G3):
    - The result is right for an ASCII path in every locale.
    - A non-ASCII character comes out as one `-` per byte, where Claude Code writes one per character. For such a path, copy the name from `<config-dir>/projects/` instead.
  - `evals/README.md:275-276` defines `<hash>` by citing `docs/transcript-analysis.md` § "Terms".
  - `docs/agent-branch-records.md:113` replaces "not confirmed" with G1's `é` result and G2's C-locale miss, and keeps the character outside the Basic Multilingual Plane unconfirmed.
  - `CHANGELOG.md` gains one entry under Unreleased, Changed, written for every stow consumer. It says:
    - The readers now name a project directory as Claude Code does, and the change is live on `git pull`.
    - `--this-repo`, `skill-invocation`'s default scope, `routing-guard --capture`, `reviewer-reads` and the review bench's round mining can read more sessions for a checkout whose path holds a character such as `_` or a space. `--this-repo` includes the publication-scoped `cost --summary`, `read-cost`, `cost-counts` and `review-cost-by-size`, so their counts and cost figures for such a checkout can grow.
    - Those figures can also take in a sibling checkout whose path differs only in such characters, such as `/w/my_repo` beside `/w/my-repo`.
    - A `routing-guard --capture` file published before the change keeps its figures, because a re-run reports it `already captured` (`docs/transcript-analysis.md:2382`).
    - `analyze-context.py` with no session ID now finds the sessions of any working directory whose path holds such a character, a linked worktree's included.
    - `run_skill_evals.py`'s cleanup, `measure_explore_recall.py` and `measure_subagent_model_resolution.py` now find a temp project's store whose name drew a `_`, so their results from before and after the change are not like-for-like.
    - On macOS, `run_skill_evals.py`'s cleanup still leaves its store, because its temp path runs through the `/var` symlink.
    - The documented `--projects` fallback command changed, and it covers an ASCII path only.

## Critical files

One `code-writer` dispatch takes the whole change. M1 breaks the tests that pin the old rule, and M3's helper feeds three test trees, so the parts share one context. Paths below `tests/` are under `claude/.claude/scripts/`. No row, G or M tag appears in a shipped file.

The dispatch makes the test changes first and runs Verification step 2 before it touches production code. Its brief carries the `claude --version` output the probe ran under, for M4's comment.

Production:
- `claude/.claude/scripts/transcript_analysis/scope.py`: M1.
- `claude/.claude/scripts/analyze-context.py`: M2. Reuse: the existing `scope` import (:28).
- `evals/run_skill_evals.py`: M2. Reuse: its `sys.path` insert (:56).
- `evals/measure_main_session_rule_adherence.py`: M2. Reuse: `run_skill_evals.compute_session_store_dir`, through the import at :43.

Tests:
- `claude/.claude/tests/helpers.py`: M3 and M4. Reuse: its `re` import (:13).
- `tests/_branch_records_helpers.py`: M3. It drops the definition and the `import re` that only it used, and adds `project_slug` to the `helpers` import on :26.
- `tests/test_branch_records_transcript_archive.py`: M4.
- `tests/test_transcript_scope.py`: M4 and M5, staying under 1,000 lines.
- `tests/test_transcript_skill_invocation.py`: M5.
- `tests/test_transcript_cli_bootstrap.py`: :1381 and :1405 use `project_slug`, added to the `helpers` import on :24. The :1380 comment goes, and :1381's local variable takes another name so it does not shadow the function.
- `tests/test_analyze_context.py`: M6, importing `project_slug` from `helpers`.
- `evals/test_measure_main_session_rule_adherence.py`: M6.
- `claude-skills/skills/tests/test_trigger_detector.py`: M6.
- `claude/.claude/scripts/select-tests.py`: M7.
- `tests/test_select_tests.py`: M7.
- `code-file-size-exceptions.toml`: M8.

Docs:
- `docs/transcript-analysis.md`: M9.
- `docs/agent-branch-records.md`: M9, :113 only.
- `evals/README.md`: M9, :275-276 only.
- `CHANGELOG.md`: M9, one entry under Unreleased, Changed.

Projected diff: about 300 changed lines across 20 files. [unverified: an estimate, not measured]

## Verification

1. Slug probe, by hand, run this session by the dispatching session before design (row 2). [verified: relayed by the dispatching session, which read the output]
   - Method: `claude -p` with a one-word prompt in throwaway directories, each new `projects/` name compared with `re.sub(r"[^A-Za-z0-9]", "-", <pwd -P output>)`. G1 holds the characters probed, the results and the cases not run.
   - The PR description records only the characters matched, `LC_CTYPE`, the bash version, the `claude --version` output, the long-name shape and the pass, never paths or names. It names G1's cases not run.
2. Red first: with M3-M6's test changes made and production code unchanged, run `scripts/venv-run.sh pytest` on the changed test files. [unverified until run]
   - Each of these must fail on a name or path assertion, not on an import or collection error:
     - M5's table cases, every one of which holds a character other than `/` and `.`.
     - M5's collision pairs holding `_` or a space, and the foreign-path collision test.
     - M5's skill-invocation case.
     - M6's two `analyze-context` tests, its two `compute_session_store_dir` tests and its deny case.
   - The writer's tests and the helper's pin stay green, because neither rule changes.
   - A listed test that passes gets a discriminating input before production code changes. The PR description records the red list.
3. `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py`. `helpers.py` and `select-tests.py` are `GLOBAL_TRIGGER_PATHS` members (`select-tests.py:597-606`), so it selects the full suite on its own.
   - A failure in a file outside Critical files that encodes the old rule needs the engineer's answer before that file joins this plan.
4. `scripts/venv-run.sh ruff check claude/.claude/ claude-skills/ plugins/ evals/`. No shell file changes, so the shellcheck command does not apply.
5. Entry points, run the way an operator runs them, because pytest's `pythonpath` would hide a missing or misordered `sys.path` insert. [unverified until run]
   - `scripts/venv-run.sh python3 -B evals/run_skill_evals.py --help`
   - `scripts/venv-run.sh python3 -B evals/measure_main_session_rule_adherence.py --help`
   - Each must exit 0 and print its usage.
6. The doc's new `--projects` fallback, by hand. [unverified until run]
   - In a scratch `mktemp -d` directory, `git init` one repository named `a_b.c d@e+f~g` and one named `café`, and run the fallback's `$(…)` expression from each.
   - Run each under `LC_ALL=C`, `LC_ALL=C.UTF-8` and the machine's default UTF-8 locale.
   - The ASCII repository's output must equal `scope._path_to_project_slug` of its `pwd -P` path in every locale.
   - The non-ASCII repository's output must carry one `-` per byte of `é` in every locale, as the doc states.
   - The PR description records each result, and names BSD `sed` and macOS as not run. A mismatch changes the doc, not the check.

## Out of scope

- Reading the archive (the third PR) and deleting a verified original (the fourth PR).
- Sessions started in a subdirectory: the readers' exact-name match stays (`.claude/plans/archive-transcripts-with-branch-records.md` row 6, `scope.py:111-114`).
- A name Claude Code shortens past 200 characters. No reader or writer computes it, because the suffix's derivation is unknown and a prefix match admits colliding paths (G1). The docs state the limit.
  - No reader warns when a derived name passes 200 characters. The writer shares the miss, it predates this change, and the threshold rests on one probed name.
- A checkout reached through a symlink. The writer slugs the path it is given (row 3), so a resolve on the reader side alone would split the reader from the writer. The docs name the case unconfirmed.
- Resolving the eval harnesses' temp paths, so `run_skill_evals.py`'s cleanup and the adherence gate find their stores on macOS. There `mkdtemp` returns a path under the `/var` symlink (G1). The leak predates this change, and the CHANGELOG states it.
- Any change to the bash writer, including a locale-independent slug for a non-ASCII path, which the first plan's Out of scope already leaves out (G2).
- A character outside the Basic Multilingual Plane. Claude Code may write it as two `-`, one per UTF-16 code unit, while Python and bash write one. [unverified: not probed] The docs name it unconfirmed.
- Separating paths that share a project directory.
- Tests that call the rule to name a fixture rather than copy it. These are the `scope._path_to_project_slug` calls in `tests/test_transcript_scope.py`, `tests/test_transcript_routing_guard_capture.py` and `tests/test_transcript_routing_guard_compute.py`, and the `compute_session_store_dir` calls in `evals/test_measure_subagent_model_resolution.py` and `evals/test_measure_explore_recall.py`. M5's literals catch a rule change those tests would follow.
- A structural check that fails when a module outside `scope.py` computes a project-directory name itself. It needs an AST scan with seeded-violation controls in a new test file, beyond this plan's Critical files.
- A direct test that `_iter_scoped_sessions` matches a name holding `*` literally. After M1 no derived name holds a glob metacharacter (row 12), and `tests/test_transcript_scope.py` must stay under 1,000 lines.
- The `correction-candidates` runbook's `*-<name>*` glob (`docs/transcript-analysis.md:710`), which states no rule.
