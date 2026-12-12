# Fix the transcript readers' project-slug rule

## Context

Goal: make every reader of Claude Code's `projects/<slug>/` transcript directories compute the same slug for a working-directory path as the branch-records archive writer does, so a reader and the writer never disagree about which directory holds a worktree's sessions.

Ask: "Start PR 2" — the second of the four changes in `.claude/plans/archive-transcripts-with-branch-records.md` (first PR merged as #1667): "A second PR fixes the transcript readers' slug rule, a third makes readers scan the archive, and a fourth deletes an original once its archive copy verifies." Also carried from that plan's Verification step 1: a by-hand slug check against real `claude -p` sessions, and the open question of how a non-ASCII or over-200-character path is slugged.

Why now: the writer (`claude/.claude/scripts/_branch-records-lib.sh`) writes every character other than an ASCII letter or digit as `-`, which the first plan records as an engineer-verified decision. The readers still spell the rule three different ways: `/` and `.` only in `transcript_analysis/scope.py`, `/` alone in `analyze-context.py` and two `evals/` sites, and both spellings accepted in one eval. A path holding `_`, a space, `@`, `+` or `~` is therefore found by the writer and missed by a reader, or the reverse, with no message.

Intended outcome: one documented slug rule, one shared definition on the Python side pinned against the bash writer's rule, every reader and test copy using it, and the non-ASCII and long-path behavior recorded from a real run or stated as unverified.

## Approach

`scope._path_to_project_slug` becomes the one Python definition of Claude Code's project-directory rule. The rule writes every character other than an ASCII letter or digit as `-`. `analyze-context.py` and the two eval harnesses call it instead of keeping their own spellings.

The other decisions:
- The tests' copies collapse into one independent spelling in `claude/.claude/tests/helpers.py`.
- Beside it sit two spelled-out path-and-name pairs, which the writer's tests, the reader's tests and the helper's own pin all assert.
- The reader and the writer slug the same path text, so they agree with each other. Whether Claude Code names that text or its resolved form for a checkout reached through a symlink is unconfirmed, and the docs say so.
- The bash writer does not change.
- A name Claude Code shortens past 200 characters stays a documented limit.

`routing-guard --capture` checks that its working directory is in a worktree of the running checkout by comparing resolved paths, not names (M10), because M1 gives more paths one name.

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
- Resolving `run_skill_evals.py`'s temp project paths, so its cleanup finds its store on macOS. Out of scope gives the reasons.
- An unpinned `sed` for the doc's fallback. It keeps `é` in a common UTF-8 locale (G3).
- A Python one-liner for the doc's fallback. It would also cover a non-ASCII path, but it lengthens the command for a narrow case the doc can state instead.

**Assumption ledger.**

**Root:** Claude Code files a session under `<config-dir>/projects/<name>/` (G1). The archive writer computes `<name>` with every character other than an ASCII letter or digit as `-`, but the Python readers compute it three other ways. So for a path holding such a character, a reader misses or mis-scopes that path's sessions, and `run_skill_evals.py` leaves a session store it means to remove, with no message. This plan gives the Python side one definition that matches the writer. It moves every copy of the rule onto that definition or onto one test-side spelling. It pins both sides to one set of spelled-out names, so a test fails when they disagree.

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
4. The production readers, cited by the merge base's line numbers. [verified: grep this session across `*.py` and `*.sh` for `replace("/", "-")`, `[/.]` and `[^A-Za-z0-9]`, plus the callers of each]
   - `scope._path_to_project_slug` (`scope.py:85-93`), called at `scope.py:121` inside `_repo_scoped_project_slugs`, at `routing_guard.py:945` and at `reviewer_reads.py:939`. `_repo_scoped_project_slugs` is called at `scope.py:661`, `skill_invocation.py:113` and `routing_guard.py:944`.
   - M10 replaces both `routing_guard.py` calls (:944-945) with one `scope._repo_worktree_paths` call whose raw paths it slugs, the pairing `reviewer_reads.py:938-939` already uses (row 17).
   - `analyze-context.py:62-63`, used at :310.
   - `evals/run_skill_evals.py:740-752`, whose `/`-only name feeds the cleanup at :1514-1520.
   - `evals/measure_main_session_rule_adherence.py:1857-1861`, which returns both spellings to the deletion gate at :2321.
   - Callers that follow M1 with no edit. [verified: the backend and platform reviewers' caller traces, relayed; the architect read only the `measure_explore_recall.py` lines]
     - `evals/review_bench/mine_review_rounds.py:64` calls `_repo_scoped_project_slugs`.
     - `scope.py:661` serves the `--this-repo` subcommands that resolve their scope through `_resolve_project_scope`, the publication-scoped `cost --summary`, `read-cost` and `cost-counts` among them.
     - `routing_guard.py:951-953` matches orphaned worktree directories by a `startswith` on the main checkout's name.
     - `compute_session_store_dir` is also called at `evals/measure_explore_recall.py:839` and `:891`, and at `evals/measure_subagent_model_resolution.py:887` and `:905`.
   - Unaffected: `redaction.py:23-44` reads directory names from disk, and `publication_scope.py:61-75` hashes worktree paths. [verified: the backend reviewer's read, relayed]
5. The test copies and the literals that encode the old rule. [verified: the same grep, plus a grep of `test_*.py` for slug-shaped literals; a test that encodes the old rule some other way surfaces only in Verification step 2]
   - Copies:
     - `tests/_branch_records_helpers.py:576-578`, already the broad rule.
     - `tests/test_transcript_cli_bootstrap.py:1380-1381` and `:1405`.
     - `tests/test_analyze_context.py:286`, through `cwd_to_project_key`.
     - `claude-skills/skills/tests/test_trigger_detector.py:1138`, `:1154` and `:1159`.
     - `evals/test_measure_main_session_rule_adherence.py:4201`, `:4927`, `:4939`, `:4946`, `:4979`, `:5042` and `:5052`.
   - Old-rule literals:
     - `tests/test_transcript_scope.py:441`, `:444-445` and the `[/.]` in `:514`.
     - `tests/test_transcript_skill_invocation.py:578-592`, whose case needs a derived slug that keeps `*`.
     - `evals/test_measure_main_session_rule_adherence.py:4905-4911`, which tests the function M2 deletes.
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
   - Eleven files this plan changes have rows: `scope.py`, `helpers.py`, `run_skill_evals.py`, `measure_main_session_rule_adherence.py`, `test_measure_main_session_rule_adherence.py`, `test_trigger_detector.py`, `select-tests.py`, `test_select_tests.py`, `test_transcript_cli_bootstrap.py`, `routing_guard.py` and `test_transcript_routing_guard_capture.py`. [verified: the rows read; the platform reviewer's `wc -l` matched the first nine ceilings at design time]
   - The counts below snapshot the staged tree when this revision was written. M8 takes the count the check prints after the last edit.
   - `routing_guard.py` has 2073 lines and `test_transcript_routing_guard_capture.py` 5565, each its raised row's ceiling. `test_select_tests.py` has 4495, its row's ceiling. [verified: each file's end and its row read by the architect; the capture test's 5565 recounted against `code-file-size-exceptions.toml:439`]
   - The capture test's count includes two lines for row 23's constant: its name in the file's `_routing_guard_helpers` import (:41), which lists one name per line, and its assertion in the neighbouring refusal test (:2421, M10). [verified: both read by the architect]
   - `run_skill_evals.py` has its row's 1522 lines, and no comment sits beside the store's `rmtree` (row 19). [verified: the file's end at :1510-1522 and its row read by the architect]
   - In the staged diff `scope.py` has 1249 lines, and the staged table already lowers its row from 1252 to 1249. [verified: the row read by the architect; the line counts relayed by the staff-sdet reviewer]
   - `tests/test_transcript_scope.py` has 988 lines in the staged diff and no row, so it must stay under 1,000. [verified: its end and the table read by the architect]
   - `tests/_routing_guard_helpers.py` has 543 lines, row 23's constant included, and `evals/test_main_session_rule_adherence_fixtures.py` 605, and neither has a row, so each must stay under 1,000. [verified: the table grepped and each file's lines counted by the architect]
10. The `/`-only name `compute_session_store_dir` gave at the merge base misses a `mkdtemp` project's store whenever the project's path holds a character other than an ASCII letter, a digit, `/` or `-`. The rule reads the whole path, not only the random name. [verified: the two rules compared by the architect, G1 for Claude Code's]
    - CPython's `tempfile` draws its random names from lowercase letters, digits and `_`, so a drawn `_` is one such case. [verified: CPython 3.12's `tempfile._RandomNameSequence.characters`, read by the architect; 3.14.10's, read by the backend reviewer]
    - The prefixes passed at `run_skill_evals.py:379`, `measure_explore_recall.py:819` and `measure_subagent_model_resolution.py:876` hold only lowercase letters and `-`, so none is such a case. [verified: read by the architect]
    - A temp root holding such a character is another case, and it shifts every run, not some. Whether macOS's per-user temp root holds one was not checked. [unverified: not probed]
    - `run_skill_evals.py` builds the dispatch project whose store its cleanup removes from an unresolved `mkdtemp` path (:379), and the cleanup names that store from the same path (:1516 in the staged diff). [verified: read by the architect]
    - The adherence harness (`measure_main_session_rule_adherence.py:2241` in the staged diff), `measure_explore_recall.py:819` and `measure_subagent_model_resolution.py:876` take their temp projects from `_resolved_temp_project_dir`, which returns the resolved `mkdtemp` path (`measure_subagent_model_resolution.py:831-839`). [verified: read by the architect]
    - So on macOS only `run_skill_evals.py`'s cleanup names a path under the `/var` symlink (G1). That each of the other harnesses passes the resolved path on to `compute_session_store_dir` is the backend reviewer's read. [verified: relayed; the architect read only the lines above]
11. The eval deletion gate (`measure_main_session_rule_adherence.py:2315-2324`) finds a sample's store by session id. It deletes that store only when its name is one `own_session_store_dir_names` returns. Narrowing that set to one name therefore only removes an accepted name. [verified: read] The dropped `/`-only name differs from Claude Code's whenever the path holds a character such as `.` or `_`, and G1 says Claude Code never writes it for such a path. [unverified: follows from G1]
12. After M1 no derived slug holds `*`, `?` or `[`, but the literal match in `_iter_scoped_sessions` (`p.name in wanted`, `scope.py:421` in the staged diff) still has a caller whose names can hold one. `routing_guard.py:953` adds directory names read from disk to the slugs it passes to `_iter_scoped_sessions` at :1141. [verified: read]
    - `TestThisRepoUnionsAcrossRoots::test_slug_is_matched_as_a_literal_name_not_a_glob` in `tests/test_transcript_scope.py` pins the literal match directly. [verified: read in the staged diff]
    - The rewritten skill-invocation case (M5) catches a derivation that keeps `*`, but no longer a switch to glob matching. [verified: read in the staged diff]
13. Choices with no engineer answer. [unverified: the architect's defaults, not the engineer's words]
    - The bash writer does not change.
    - No reader matches a shortened name or warns when a derived name passes 200 characters. The docs state the limit.
    - No path is resolved before slugging, which leaves `run_skill_evals.py`'s macOS cleanup miss in place (Out of scope).
    - The test-side spelling and the shared path-and-name pairs live in `helpers.py`.
    - The rule's one doc home is a new "project directory" bullet under `docs/transcript-analysis.md` § "Terms".
    - The doc's `--projects` fallback runs `LC_ALL=C sed 's/[^A-Za-z0-9]/-/g'`, and the doc says it is right for an ASCII path only (G3).
    - One CHANGELOG entry under Unreleased, Changed.
14. The `select-tests.py` rule-table change and its pin in `test_select_tests.py` stay in this plan's scope. [engineer-verified: "Keep it (Recommended)"] anchors: root
15. Narrowing the eval deletion gate in `evals/measure_main_session_rule_adherence.py` to the one name Claude Code writes stays in this plan's scope. [engineer-verified: "Keep it (Recommended)"] anchors: root
16. The `code-file-size-exceptions.toml` ceiling changes stay in this plan's scope. [engineer-verified: "Keep it (Recommended)"] anchors: root
17. The `--capture` refusal and the paths it can compare. [verified: read in the staged diff, not run]
    - `docs/transcript-analysis.md:2383` documents exit 1 when the working directory is not in a worktree of the running checkout.
    - `_CHECKOUT_ROOT` (`routing_guard.py:75`) is the running checkout's resolved root. :944-945 refuse only when its slug is missing from the slugs of the working directory's worktrees.
    - After M1, a sibling checkout whose path differs only in characters other than an ASCII letter or digit, such as `/w/my_repo` beside `/w/my-repo`, has the running checkout's slug. A run from that sibling's worktree therefore passes the check instead of exiting 1. [unverified: read from the code, not run until Verification step 3]
    - `scope._repo_worktree_paths` (`scope.py:123-208`) returns the paths as `git worktree list` prints them (:124). It resolves them (:158) only for its own containment guard (:164) and identity guard (:199-200).
    - Whether `git worktree list --porcelain` can print a path that is not the real path, such as a symlink to the checkout, is unverified. [unverified: not run]
    - `reviewer_reads.py:938-939` already takes those paths once and slugs each raw path with M1.
    - The tests that drive `_capture_scope` are the capture file's `world` tests and two real-process tests, `test_transcript_cli_bootstrap.py:1376-1412`. The two real-process tests are the only runs of the unpatched `_CHECKOUT_ROOT` against the check. [verified: the staff-backend reviewer's trace, relayed; the architect read the two tests]
    - At the merge base the old rule already gave `/w/my.repo` and `/w/my-repo` one slug, so a sibling differing only by `.` passed the check there too. M1 widens that to every such character. [unverified: reasoning from the Context's old rule and row 4's call sites, not run]
18. [engineer-verified: "Small exact-identity fix"], the option label selected on how this PR answers the `/code-review` round's finding on the `--capture` refusal. Covers: the refusal compares the checkout's identity exactly, and the fix stays small. anchors: root
    - The label's description, which routed the refusal through worktree paths and named one deny test and one doc bullet, was the dispatching session's proposal. `routing_guard.py` and `test_transcript_routing_guard_capture.py` join Critical files on that description. [unverified: not the engineer's words]
19. [engineer-verified: "Accept architect's split (Recommended)"], the option label selected on which review-round scope items stay. Covers: the literal-name test in `tests/test_transcript_scope.py` and the hand-typed membership assertions in `tests/test_select_tests.py` stay in this plan's scope, and the `rmtree` boundary comment in `evals/run_skill_evals.py` leaves it. anchors: root
    - The label's description, and its consequences as the dispatching session relayed them, were the dispatching session's. Those consequences are that the comment leaves the diff and `run_skill_evals.py`'s size row stays unchanged. [unverified: not the engineer's words]
20. [engineer-verified: "Let's leave it out because I think it's intuitive that this case would cause a problem and also it's not realistic"], typed in answer to the question on `docs/private-project-redaction.md`. Covers: `docs/private-project-redaction.md` stays out of this plan. anchors: root
21. [engineer-verified: "Keep it unmarked (Recommended)"], the option label selected on the deferred finding that `evals/run_skill_evals.py`, `evals/measure_explore_recall.py` and `evals/measure_subagent_model_resolution.py` remove a session store by its name alone. Covers: the finding stays unmarked in this PR. anchors: root
    - Row 19 already took the `rmtree` boundary comment out of this plan. This row is the engineer's own keep of the finding unmarked.
    - That "unmarked" also rules out a docstring sentence at any of the three sites is the dispatching session's reading, as are the option descriptions. [unverified: not the engineer's words]
22. [engineer-verified: "Stale comment (Recommended)"], the option label selected on which review-round findings bring a file into this plan. Covers: `evals/test_main_session_rule_adherence_fixtures.py` joins this plan's Critical files, to fix its comment at :25, which states the `/`-only rule. anchors: root
    - The fix's shape, a comment that states no rule or points at `docs/transcript-analysis.md` § "Terms" with the denylist beneath it unchanged, is the dispatching session's relay of the backend reviewer's finding. [unverified: not the engineer's words]
23. [engineer-verified: "Shared refusal text"], the option label selected on the same question. Covers: `claude/.claude/scripts/tests/_routing_guard_helpers.py` joins this plan's Critical files, to hold the `--capture` refusal text that `tests/test_transcript_routing_guard_capture.py` and `tests/test_transcript_cli_bootstrap.py` both assert. anchors: root
    - The fix's shape, one constant spelled out rather than read from `routing_guard`, is the dispatching session's relay of the staff-sdet reviewer's finding. [unverified: not the engineer's words]
24. [engineer-verified: "Disclose only (Recommended)"], the option label selected on how the CHANGELOG discloses the project-directory collision. Covers: the shipped CHANGELOG entry discloses the collision and carries no detection procedure. It also says a capture file is never rebuilt. It points at `docs/transcript-analysis.md` § "Known gaps" and `docs/transcript-analysis.md` § "The captures directory". anchors: root
    - The entry's text matches that coverage and holds no pointer at § "Terms". [verified: `CHANGELOG.md:811-824`, read by the architect]
    - That coverage is the dispatching session's description. So is its consequence that the `cwd`-listing check and the instruction to run it leave the entry. [unverified: not the engineer's words]
    - The code-writer edits the entry in `CHANGELOG.md`.
25. [engineer-verified: "Do the one plan edit (Recommended)"], the option label selected on the plan edit. Covers: `claude/.claude/tests/test_project_slug.py` joins this plan's Critical files, to hold the helper's pin M4 moves out of the writer's test file. M9's drafted CHANGELOG text gives way to a pointer at `CHANGELOG.md`. Row 4 drops `review-cost-by-size`. anchors: root
    - That coverage, and the label's description, are the dispatching session's words, relaying the architect's consult recommendation. [unverified: not the engineer's words]

**Mechanisms:**
- M1. `scope._path_to_project_slug` (:85-93) returns `re.sub(r"[^A-Za-z0-9]", "-", path)` for the path it is given, unresolved. anchors: root, row3, row4.
  - Its docstring keeps only facts the code does not show, one sentence each:
    - The name is Claude Code's project-directory name.
    - `_branch-records-lib.sh` writes the same rule.
    - `test_transcript_scope.py` and the transcript-archive tests pin the two to one set of shared names.
    - Claude Code shortens a name past 200 characters with a suffix this function does not compute.
  - `_iter_scoped_sessions`'s docstring (:389-392) drops its claim that a home or username path puts `*`, `?` or `[` into a slug, which M1 makes false.
- M2. Every other production reader calls M1. anchors: row4, row7, row10, row11, row19.
  - `analyze-context.py` deletes `cwd_to_project_key` (:62-63), and :310 calls `scope._path_to_project_slug(str(Path.cwd()))` through the existing `scope` import (:28).
  - `evals/run_skill_evals.py` imports `scope` from `transcript_analysis` on the line after its `_config_dir` import (:57), with the same `# noqa: E402`. The insert at :56 runs on every import of the module, a spawned worker's included.
  - `compute_session_store_dir` (:740-752) names the directory with M1. Its docstring and the comment at the merge base's :1514-1517 stop stating a rule.
  - No comment sits beside the store's `rmtree` (row 19).
  - `evals/measure_main_session_rule_adherence.py` deletes `own_session_store_dir_names` (:1857-1861). The gate at :2321 compares `store_dir` with `self.config.projects_root / run_skill_evals.compute_session_store_dir(project_dir).name`, through the existing import (:43), so the module gains no import and no `sys.path` insert.
- M3. `project_slug` moves, unchanged, from `tests/_branch_records_helpers.py:576-578` to `claude/.claude/tests/helpers.py`. Every copy in row 5 whose path is built at run time uses it. anchors: row1, row5, row9.
  - The tests use it, not `scope`, so it stays a spelling separate from M1. CLAUDE.md § "Engineering Judgment" has a test spell out a value the code under test parses outside its process, rather than derive it from that code. For the tests, the Context's "every reader and test copy using it" therefore means this test-side definition.
  - Its docstring adds that it is spelled apart from `scope._path_to_project_slug` on purpose, the fact `test_transcript_cli_bootstrap.py:1380`'s comment carried.
  - `_branch_records_helpers.py` imports it from `helpers`, so the three test files that import it from that module stay unchanged: `test_branch_records_transcript_wiring.py`, `test_cleanup_merged_branches.py` and `test_cleanup_idle_open_pr_worktrees.py`.
  - A test whose path is fixed asserts a spelled-out name instead, so a helper and `scope` that drift together still fail it.
  - A spelling local to each of the three test trees fails: it is a second test file's copy of a helper, which the same CLAUDE.md bullet names a defect.
  - A new module under `claude/.claude/tests/` is the size table's first remedy, and it fails here.
    - It needs its own `select-tests.py` constant.
    - It needs a row covering importers in three trees, which `test_select_tests.py:2879-2909` enforces for every such module.
    - `helpers.py` already selects the full suite (`select-tests.py:597-604`).
    - The size-table row for `helpers.py` bars only a helper one tree uses (`code-file-size-exceptions.toml:491`).
- M4. One set of spelled-out names pins the writer, the reader and the helper. anchors: root, row1, row3, row25.
  - `helpers.py` gains two path-and-name pairs, the names spelled out:
    - `/Ab.c d_e@f+g~h/_w7` and `-Ab-c-d-e-f-g-h--w7`, holding every ASCII character G1 lists, two of them adjacent.
    - `/café/w` and `-caf--w`, the name a UTF-8 locale gives.
  - A one-line comment above them names the Claude Code version whose probe wrote names this way (Verification step 1).
  - `tests/test_branch_records_transcript_archive.py` takes `_WORKTREE_PATH`, `_SLUG`, `_NON_ASCII_WORKTREE` and `_UTF8_LOCALE_SLUG` from those pairs in place of its own definitions (:46-49, :265, :268). Its faithful-copy test (:137-153) and UTF-8 test (:296-303) then pin the writer to them. `_C_LOCALE_SLUG` stays local, because only the writer computes it.
  - That file's side-assertion at :142 becomes `TestProjectSlugHelper`, one parametrized test that `project_slug` returns each pair's name. It lives in a new `claude/.claude/tests/test_project_slug.py` beside `helpers.py`, because its subject is the helper, not the writer (row 25).
    - Its docstring is `"""Contract tests for helpers.project_slug against the shared SLUG_PAIRS."""`, and it imports `from helpers import SLUG_PAIRS, project_slug`.
    - `tests/test_branch_records_transcript_archive.py` drops `SLUG_PAIRS` from its `helpers` import and `project_slug` from its `_branch_records_helpers` import, because the moved test was each name's only use there. [verified: the file read by the architect]
    - It needs no `__init__.py`, because `.claude/rules/test-tree-packaging.md` keeps `claude/.claude/tests/` unpackaged.
    - It needs no `select-tests.py` row. Any path under `claude/.claude/tests` selects that directory (`select-tests.py:787`), and `helpers.py`, its subject, is a `GLOBAL_TRIGGER_PATHS` member (:604) that selects the full suite.
  - M5's table pins `scope` to the same pairs in `tests/test_transcript_scope.py`. A rule changed on either side then fails a test, even with the pairs updated to match it.
- M5. The reader's own unit pins, in `tests/test_transcript_scope.py` unless named otherwise. anchors: row5, row12, row19.
  - `TestPathToProjectSlug`'s two `<user>` cases (:440-445), which M1 turns into `-home--user--repo`, become one parametrized case. It pairs paths with spelled-out names: M4's two pairs, and `/home/<user>/repo/.claude/worktrees/b` with `-home--user--repo--claude-worktrees-b`.
  - The collision case (:447-452) becomes parametrized over three pairs of paths that share one name, and its docstring states the new rule. The pairs are `/home/<user>/a/b` with `/home/<user>/a.b`, `/w/my_app` with `/w/my-app`, and `/w/my app` with `/w/my-app`.
  - `test_this_repo_slug_collision_admits_foreign_project_with_identical_slug` (:511-543) takes `/a/b_c` as its foreign path, which collides with `/a/b/c` only under the new rule. Its docstring states the new rule in place of `[/.]`.
  - In `tests/test_transcript_skill_invocation.py`, `test_scope_matches_by_literal_name_not_glob` (:572-605) becomes `test_scope_reads_only_the_directory_the_rule_names`. It keeps `/r*/main` as the checkout and seeds two directories: `-r--main`, the name M1 gives it, and `-r*-main`, the name a rule that keeps `*` gives it. Only the first may be read.
    - The test can no longer tell a literal match from a glob, so its name, docstring and comments say which directory the rule names.
  - `TestThisRepoUnionsAcrossRoots::test_slug_is_matched_as_a_literal_name_not_a_glob` in `tests/test_transcript_scope.py` takes over the literal-match pin (row 12, row 19).
    - It seeds `-r*-main` and `-rX-main` under one root, passes `-r*-main` to `_iter_scoped_sessions`, and asserts that only that directory is read.
    - It is not a red-first test, because no change here touches the match it pins.
  - `tests/test_transcript_scope.py` stays under 1,000 lines.
- M6. The eval, skill and `analyze-context` tests. anchors: row1, row5, row10, row11, row22.
  - In `evals/test_measure_main_session_rule_adherence.py`, the launchers at :4201, :4927, :4939, :4979, :5042 and :5052 name the store with `project_slug`, and the test of the deleted function (:4905-4911) goes.
  - :4925-4932 folds into :4934-4948. That case keeps :4946's check. The check now compares against `project_slug`. It asserts that the sample's project directory holds a character the `/`-only spelling keeps, so a gate back on that spelling fails it.
  - A new deny case seeds a store under the `/`-only spelling of the same project directory. It asserts the gate leaves that store in place with the "left ... in place" notice. Its precondition asserts the two spellings differ, so a gate that accepts both names fails it.
  - In `evals/test_main_session_rule_adherence_fixtures.py`, the comment at :25 stops stating a rule and points at the rule's one home (row 22). It becomes one line: ``# Home and temp roots as a project directory's name spells them, by the rule in `docs/transcript-analysis.md` § "Terms".``
    - The denylist beneath it (:26) stays, because the rule turns `/Users/`, `/home/` and `/private/var/` into the fragments it already lists. [verified: the tuple read by the architect; the backend reviewer's read agrees]
    - The file keeps its 605 lines (row 9).
  - In `claude-skills/skills/tests/test_trigger_detector.py`, the fixed paths at :1137 and :1153 gain a `_`, as `/tmp/claude-eval-bd-abc_123` and `/tmp/claude-eval-bd-run_123`.
    - :1138-1139, :1154 and :1159 assert spelled-out names: `-tmp-claude-eval-bd-abc-123`, `-tmp-claude-eval-bd-run-123` and `-tmp-some-unrelated-project`.
    - A `/`-only `compute_session_store_dir` then fails both tests.
  - In `tests/test_analyze_context.py`, the test at :270-292 runs from a directory named `a.b_c d` under `tmp_path`, through `monkeypatch.chdir`.
    - Its header assertion names `project_slug(tmp_path) + "-a-b-c-d"`, so the discriminating part is spelled out whatever the checkout path.
    - A new test seeds a session under that name and asserts `main()` hands that session to `analyze_session`.
- M7. `select-tests.py:1038`'s transcript_analysis package row adds `SKILLS_TESTS_IMPORTING_SKILL_EVALS_RUNNER` to its targets. anchors: row8, row14, row19.
  - The comments at :312-315, :369-370 and :825-827 are updated to name `run_skill_evals.py`'s `scope` import as the skills set's link to the package. :824 stays true, because `run_skill_evals.py` still imports `_config_dir`.
  - `test_select_tests.py:1933-1949` adds that set to its exact expectation and names the edge in its docstring.
    - It also asserts the two skills test files by hand-typed path, `claude-skills/skills/tests/test_trigger_detector.py` and `claude-skills/skills/tests/test_skills.py` (:1953-1954 in the staged diff).
    - The exact expectation reads the set from `select-tests.py`, so only the two literals fail when that set loses a file (row 19).
  - Leaving the row alone fails: the repo's `CLAUDE.md` § "Commands" calls a path `select-tests.py` cannot map a bug in its rule table.
- M8. Every changed file with a row in `code-file-size-exceptions.toml` takes the count the check prints, run after the last edit. anchors: row9, row16, row19.
  - `helpers.py` grows and takes the table's third remedy, raising its row, for the reason M3 gives.
  - Four more files grow and take the third remedy. A new module, the first remedy, does not fit, because each file's growth is code, comment, rule-table or test text tied to code that stays in it. A split, the second, does not fit, because it is a refactor beyond the Ask.
    - `select-tests.py`, at 1574 lines in the staged diff, because M7 widens the package row and updates its comments.
    - `test_select_tests.py`, at 4495 lines in the staged diff. M7 adds the skills set to the package row's exact expectation. It spells out that set's two files. It names the edge in that test's docstring.
    - `routing_guard.py`, by M10's change to `_capture_scope`.
    - `test_transcript_routing_guard_capture.py`. M10's deny test adds lines. That test pairs with the sibling refusal test it sits beside in `TestScope`, so it stays in this file. M10's shared refusal-text constant adds two lines: its name in the file's `_routing_guard_helpers` import, and its assertion in the neighbouring refusal test (row 9).
  - `test_measure_main_session_rule_adherence.py` should not grow, because the deleted test and the fold remove about as many lines as the deny case adds. If it grows, it takes the third remedy, because the deny case pairs with the allow case it inverts.
  - Five files' ceilings only fall or stay:
    - `scope.py`, at 1249 lines in the staged diff, its lowered row (row 9).
    - `run_skill_evals.py`, at its row's 1522, with no comment beside the store's `rmtree` (row 9, row 19).
    - `measure_main_session_rule_adherence.py`, `test_trigger_detector.py` and `test_transcript_cli_bootstrap.py`, which should not grow. `test_transcript_cli_bootstrap.py`'s one-line `_routing_guard_helpers` import takes M10's constant and stays one line. [unverified: estimates until the check runs]
  - `tests/_routing_guard_helpers.py` and `evals/test_main_session_rule_adherence_fixtures.py` have no row and stay under 1,000 lines (row 9).
- M9. Docs and changelog. anchors: row6, row10, row13, row20, row24.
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
  - `CHANGELOG.md` gains one entry under Unreleased, Changed, written for every stow consumer. The entry's text lives in `CHANGELOG.md`, and row 24 sets its collision disclosure.
- M10. `routing_guard._capture_scope` refuses by path identity, not by slug, so the exit-1 contract at `docs/transcript-analysis.md:2383` holds after M1. anchors: row4, row13, row17, row18, row23.
  - It takes `worktree_paths = scope._repo_worktree_paths(_COMMAND)` once and refuses unless `_CHECKOUT_ROOT in {Path(p).resolve() for p in worktree_paths}`.
    - The comparison resolves both sides, as `scope.py:158` and `:199-200` do for the working directory's repo root.
    - `_CHECKOUT_ROOT` is already resolved (:75).
  - `slugs` becomes `[scope._path_to_project_slug(p) for p in worktree_paths]`, slugging the raw paths, so row 13's "no path is resolved before slugging" holds.
  - The `_repo_scoped_project_slugs` call at :944 goes, so git runs once. The refusal's message and exit code stay.
  - It changes which runs pass in two directions. Both bring the check to `docs/transcript-analysis.md:2383`'s contract, exit 1 only when the working directory is not in a worktree of the running checkout.
    - It tightens. A run from a sibling checkout's worktree whose slug equals the running checkout's now exits 1. Under the merge base's rule only `/` and `.` could make such a sibling. After M1 any character other than an ASCII letter or digit can (row 17).
    - It loosens. A listing that names the running checkout through a symlink now passes, where the slug comparison refused it. Capture then reads the directory named for the listed path, which may not be the name Claude Code used (G1). Whether git prints such a path is unverified (row 17). The :2404 bullet names the case unconfirmed, and no test pins it.
  - Alternatives set aside:
    - Keeping the slug comparison. After M1 it passes a run from a sibling checkout that shares the running checkout's slug (row 17).
    - Comparing the raw listed paths, so a symlink listing still refuses. Such a listing names a worktree of the running checkout, so a refusal breaks the :2383 contract, and `scope`'s own identity guard resolves both sides (:199-200).
    - Calling `_repo_scoped_project_slugs` beside `_repo_worktree_paths`. It runs git twice, and the two reads could disagree.
    - A `scope` helper returning paths and slugs together. The rule already has its one home in M1, and each caller's slugging is one comprehension.
    - A repository identity the listing cannot forge, such as one git common directory compared by file identity. The slug comparison trusted the same listing, so M10 is no regression, and the :2404 bullet states the trust.
    - An allow test whose stubbed listing names the checkout through a symlink. It pins input git may never print (row 17), and a change that drops the resolve only restores the merge base's refusal.
    - An allow test with `_CHECKOUT_ROOT` set to a linked worktree. The old check also tested membership in the whole listing, so that gap predates M10, and row 18 keeps the fix small.
  - A deny test in `tests/test_transcript_routing_guard_capture.py`, in `TestScope` beside `test_a_run_from_another_repos_worktree_exits_1_reads_no_session_and_names_neither_repo`:
    - It sets `_CHECKOUT_ROOT` to `Path(f"{world.repo.parent}_{world.repo.name}")`, a path that differs from the checkout's only by `_` for its last `/`.
    - Its precondition asserts that path's `scope._path_to_project_slug` equals `world.main_slug`, so a rule that splits the two fails the test instead of letting it pass vacuously.
    - It writes a session and the note, installs the path spies, and asserts exit 1 and that no `.jsonl` was opened.
    - It asserts that stderr holds the shared refusal text below, the text at `routing_guard.py:947`, as `test_transcript_cli_bootstrap.py:1412` does. An exit 1 from one of `scope`'s own guards then fails the test.
    - It asserts `_published_files(world) == []`, and that neither path nor `world.main_slug` appears in the output, as the neighbouring refusal test does (:2423-2426).
  - `tests/_routing_guard_helpers.py` gains one spelled-out constant, `_CAPTURE_OUTSIDE_CHECKOUT_REFUSAL = "must run from a worktree of the checkout holding this script"` (row 23).
    - The deny test and `test_transcript_cli_bootstrap.py:1412` assert it in place of their own literals. Each file adds it to its existing `_routing_guard_helpers` import (`test_transcript_routing_guard_capture.py:39`, `test_transcript_cli_bootstrap.py:27`).
    - The neighbouring refusal test, `test_a_run_from_another_repos_worktree_exits_1_reads_no_session_and_names_neither_repo`, asserts it too (`test_transcript_routing_guard_capture.py:2421`). An exit 1 from one of `scope`'s own guards then fails that test as well.
    - It is spelled out, so a reworded refusal fails both tests. CLAUDE.md § "Engineering Judgment" has text the code under test emits defined once in a shared test module when two test files must keep it equal, spelled out rather than derived from that code.
    - Two literals fail that same rule.
    - Reading the text from `routing_guard` fails too. The text sits inside an f-string with no constant to import (`routing_guard.py:947`), and the helper module keeps `routing_guard` out of its module-level imports (`_routing_guard_helpers.py:3-4`).
    - `tests/conftest.py` fails as the home, because `.claude/rules/transcript-analysis-tests.md` keeps there only helpers several families share. `helpers.py` fails because its size row bars a helper one tree uses (M3).
  - `docs/transcript-analysis.md:2404`'s bullet becomes a lead and three sub-items. The lead says that capture selects project directories by two name tests, so it can read sessions that are not this repo's.
    - An equal name: a directory named for one of this repo's worktrees, as "Terms" defines the name. A sibling checkout whose path differs only in characters other than an ASCII letter or digit has that name. Every run the refusal lets through reads the sibling's sessions as this repo's, so the refusal does not keep them out.
    - A name that begins with the main checkout's name and the worktrees infix. Besides an orphaned worktree's directory, it admits the sibling's linked worktrees, a foreign clone under the worktrees directory, and a session started in a subdirectory whose path the rule maps under that prefix.
    - The refusal trusts the `git worktree list` output of the repo the run starts in. It resolves each listed path, so it accepts a checkout listed through a symlink, a case "Terms" names unconfirmed.
  - Separating paths that share a name stays Out of scope.

## Critical files

One `code-writer` dispatch takes the whole change. M1 breaks the tests that pin the old rule, and M3's helper feeds three test trees, so the parts share one context. Paths below `tests/` are under `claude/.claude/scripts/`. No row, G or M tag appears in a shipped file.

When this revision was written, the staged changes touched every Critical file except `tests/_routing_guard_helpers.py` and `evals/test_main_session_rule_adherence_fixtures.py`, M10's `_capture_scope` change and deny test included. [verified: the backend reviewer's `git status`, relayed; the architect read `routing_guard.py:944-951` and `test_transcript_routing_guard_capture.py:2426-2444`] The dispatch brings every file to this plan, and checks a part already staged instead of redoing it. Both red runs (Verification steps 2 and 3) therefore use the merge base's production code in a scratch worktree. The brief carries the `claude --version` output the probe ran under, for M4's comment.

Production:
- `claude/.claude/scripts/transcript_analysis/scope.py`: M1.
- `claude/.claude/scripts/analyze-context.py`: M2. Reuse: the existing `scope` import (:28).
- `evals/run_skill_evals.py`: M2, with no comment beside the store's `rmtree` (row 19). Reuse: its `sys.path` insert (:56).
- `evals/measure_main_session_rule_adherence.py`: M2. Reuse: `run_skill_evals.compute_session_store_dir`, through the import at :43.
- `claude/.claude/scripts/transcript_analysis/routing_guard.py`: M10. Reuse: `scope._repo_worktree_paths` and `scope._path_to_project_slug`, paired as `reviewer_reads.py:938-939` pairs them.

Tests:
- `claude/.claude/tests/helpers.py`: M3 and M4. Reuse: its `re` import (:13).
- `claude/.claude/tests/test_project_slug.py`, new: M4's helper pin (row 25).
- `tests/_branch_records_helpers.py`: M3. It drops the definition and the `import re` that only it used, and adds `project_slug` to the `helpers` import on :26.
- `tests/test_branch_records_transcript_archive.py`: M4.
- `tests/test_transcript_scope.py`: M4 and M5, staying under 1,000 lines.
- `tests/test_transcript_skill_invocation.py`: M5.
- `tests/_routing_guard_helpers.py`: M10's shared refusal-text constant (row 23). Reuse: the routing-guard family's existing shared test module, which both files below already import from.
- `tests/test_transcript_routing_guard_capture.py`: M10's deny test, in `TestScope`, asserting the shared constant.
- `tests/test_transcript_cli_bootstrap.py`, three edits:
  - :1381 and :1405 use `project_slug`, added to the `helpers` import on :24.
  - The :1380 comment goes, and :1381's local variable takes another name so it does not shadow the function.
  - :1412 asserts M10's shared constant, added to the `_routing_guard_helpers` import on :27.
- `tests/test_analyze_context.py`: M6, importing `project_slug` from `helpers`.
- `evals/test_measure_main_session_rule_adherence.py`: M6.
- `evals/test_main_session_rule_adherence_fixtures.py`: M6, the :25 comment only (row 22).
- `claude-skills/skills/tests/test_trigger_detector.py`: M6.
- `claude/.claude/scripts/select-tests.py`: M7.
- `tests/test_select_tests.py`: M7.
- `code-file-size-exceptions.toml`: M8.

Docs:
- `docs/transcript-analysis.md`: M9, and M10's :2404 bullet.
- `docs/agent-branch-records.md`: M9, :113 only.
- `evals/README.md`: M9, :275-276 only.
- `CHANGELOG.md`: M9, one entry under Unreleased, Changed.

Projected diff: about 350 changed lines across 25 files. [unverified: an estimate, not measured]

## Verification

1. Slug probe, by hand, run this session by the dispatching session before design (row 2). [verified: relayed by the dispatching session, which read the output]
   - Method: `claude -p` with a one-word prompt in throwaway directories, each new `projects/` name compared with `re.sub(r"[^A-Za-z0-9]", "-", <pwd -P output>)`. G1 holds the characters probed, the results and the cases not run.
   - The PR description records only the characters matched, `LC_CTYPE`, the bash version, the `claude --version` output, the long-name shape and the pass, never paths or names. It names G1's cases not run.
2. Red first, against the merge base's production code, because the staged tree already holds M1 and M2. [unverified until run]
   - Make a scratch worktree with `git worktree add <tmp> $(git merge-base HEAD origin/main)`.
   - Copy over the test files and helper modules M3-M6 change, and run `scripts/venv-run.sh pytest` on those test files there.
   - Remove the scratch worktree with `git worktree remove <tmp>` once the red list is recorded.
   - Each of these must fail on a name or path assertion, not on an import or collection error:
     - M5's table cases, every one of which holds a character other than `/` and `.`.
     - M5's collision pairs holding `_` or a space, and the foreign-path collision test.
     - M5's skill-invocation case.
     - M6's two `analyze-context` tests, its two `compute_session_store_dir` tests and its deny case.
   - The writer's tests and the helper's pin stay green, because neither rule changes.
   - `test_slug_is_matched_as_a_literal_name_not_a_glob` stays off the red list, because it passes before and after M1 (M5).
   - A listed test that passes at the merge base gets a discriminating input, and the red run repeats. The PR description records the red list.
3. M10's deny test, red then green, with `scripts/venv-run.sh pytest`. [unverified until run]
   - Its red tree is the merge base's production code with M1's `scope.py` copied in, because the staged changes hold M10's `_capture_scope` beside the test. It runs once row 23's constant has landed.
   - Make a scratch worktree with `git worktree add <tmp> $(git merge-base HEAD origin/main)`, as step 2 does.
   - Copy over `claude/.claude/scripts/transcript_analysis/scope.py`, `tests/_routing_guard_helpers.py` and `tests/test_transcript_routing_guard_capture.py`.
   - Run only `claude/.claude/scripts/tests/test_transcript_routing_guard_capture.py::TestScope::test_a_run_from_a_sibling_checkout_sharing_the_slug_exits_1_reads_no_session_and_names_neither_path` there. It must pass its slug-equality precondition and fail on its exit-code assertion, not on an import or collection error.
   - Remove the scratch worktree with `git worktree remove <tmp>` once the result is recorded. The PR description records it.
   - On the branch it passes, with the rest of its file and with `tests/test_transcript_cli_bootstrap.py`, whose :1412 asserts the same shared constant.
   - The red tree needs M1's `scope.py`, because the `_` case is this branch's own defect (row 17).
     - The merge base's rule keeps `_`, so there the two paths' slugs differ and the old check refuses the run.
     - Without M1 the test would stop at its precondition and never reach the refusal.
4. `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py`. `helpers.py` and `select-tests.py` are `GLOBAL_TRIGGER_PATHS` members (`select-tests.py:597-606`), so it selects the full suite on its own.
   - A failure in a file outside Critical files that encodes the old rule needs the engineer's answer before that file joins this plan.
5. `scripts/venv-run.sh ruff check claude/.claude/ claude-skills/ plugins/ evals/`. No shell file changes, so the shellcheck command does not apply.
6. Entry points, run the way an operator runs them, because pytest's `pythonpath` would hide a missing or misordered `sys.path` insert. [unverified until run]
   - `scripts/venv-run.sh python3 -B evals/run_skill_evals.py --help`
   - `scripts/venv-run.sh python3 -B evals/measure_main_session_rule_adherence.py --help`
   - Each must exit 0 and print its usage.
7. The doc's new `--projects` fallback, by hand. [unverified until run]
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
- Resolving `run_skill_evals.py`'s temp project paths, so its cleanup finds its store on macOS. There `mkdtemp` returns a path under the `/var` symlink (G1). The adherence harness, `measure_explore_recall.py` and `measure_subagent_model_resolution.py` already resolve theirs (row 10). The leak predates this change and lies in the rule's input, not the rule. The CHANGELOG states it.
- Marking or guarding the eval harnesses' removal of a session store by its name alone, in `run_skill_evals.py`, `measure_explore_recall.py` and `measure_subagent_model_resolution.py`. The finding stays unmarked on the engineer's answer (row 21), with no comment or docstring sentence at any of the three sites. A guard stays deferred, as the second review round recorded, because every name these harnesses remove comes from a `mkdtemp` path (row 10).
- Any change to the bash writer, including a locale-independent slug for a non-ASCII path, which the first plan's Out of scope already leaves out (G2).
- A character outside the Basic Multilingual Plane. Claude Code may write it as two `-`, one per UTF-16 code unit, while Python and bash write one. [unverified: not probed] The docs name it unconfirmed.
- Separating paths that share a project directory, such as by filtering each record on the `cwd` it carries (`reviewer_yield.py:131` reads it). That is a follow-up, not a condition of this PR, which row 18 keeps small.
  - It would change what six repo-scoped entry points read, cited by the staged line numbers: the `--this-repo` scope (`scope.py:658`), `skill-invocation` (`skill_invocation.py:113`), `routing-guard --capture` (`routing_guard.py:944`), `reviewer-reads` (`reviewer_reads.py:939`), the review bench's round mining (`mine_review_rounds.py:64`) and `analyze-context.py` (:306).
  - Until then `routing-guard --capture` selects directories by two name tests, which M10's doc bullet states.
- A collision caveat in `docs/private-project-redaction.md` for publication-scoped `--this-repo` figures, on the engineer's answer (row 20).
  - `cost`'s `Scope: this repository only` caption (`cost.py:996`) stays too. It is text in a file outside Critical files. The collision it leaves out already existed at the merge base, for paths that differ only by `/` or `.`. The CHANGELOG discloses that `--this-repo` figures can take in any checkout whose path maps to the same project-directory name as one of this repo's worktrees (M9, row 24). Filtering each record on its `cwd` stays the follow-up above.
- Tests that call the rule to name a fixture rather than copy it. These are the `scope._path_to_project_slug` calls in `tests/test_transcript_scope.py`, `tests/test_transcript_routing_guard_capture.py` and `tests/test_transcript_routing_guard_compute.py`, and the `compute_session_store_dir` calls in `evals/test_measure_subagent_model_resolution.py` and `evals/test_measure_explore_recall.py`. M5's literals catch a rule change those tests would follow.
- A structural check that fails when a module outside `scope.py` computes a project-directory name itself. It needs an AST scan with seeded-violation controls in a new test file, beyond this plan's Critical files.
- The `correction-candidates` runbook's `*-<name>*` glob (`docs/transcript-analysis.md:710`), which states no rule.
