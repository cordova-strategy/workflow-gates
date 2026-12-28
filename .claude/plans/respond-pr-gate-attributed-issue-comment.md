# Release an attributed issue comment through the respond-pr gate

## Context

Move the origin URL to `HOST/OWNER/REPO` parser out of `require-respond-pr.sh` into a sourceable library with direct unit tests.

Ask: "Let's follow the architect's recommendations" (the engineer's typed answer to whether the URL parser should stay in the hook or move into its own tested file).

Why now: the rest of this branch is implemented. It lets the respond-pr gate release an attributed issue comment on the `origin` host and repo, for github.com and GitHub Enterprise alike. The parser it adds is pure bash tested only through full hook runs, which `.claude/rules/shell-script-conventions.md` says to extract. The intended outcome is the same hook behavior, with the URL matrix tested directly against the library.

Constraints the engineer stated: "No hypotheticals please. However what we do should be extendable to GitHub enterprise".

## Approach

Move the URL parser and its two patterns into a new `claude/.claude/hooks/_origin-url-lib.sh`, and leave the git read in the hook. The hook loads the library only once a command is a gated write, so a missing library can turn exactly one thing from allow to deny: the released comment form.

**Library.** `_origin-url-lib.sh` holds `PATTERN_REPO_HOST`, `PATTERN_REPO_SLUG` and one function, `origin_url_host_owner_repo`.
- The function takes the URL as `$1`. It prints `HOST/OWNER/REPO`, or prints nothing and returns 1. Its body is `_origin_host_owner_repo`'s, minus the git read.
- It needs nothing from `_lib.sh`, runs no command and reads no global but the two patterns. It takes any host, so github.com and GitHub Enterprise share one path with no per-host setting (row 2).
- The header follows `_data-file-lib.sh`: which hook sources it, that it is sourced and not run, and what it provides.
- Two facts move with the code:
  - The patterns are the grammars of both the released form's `-R` value and an accepted origin URL.
  - Only the host and slug captures are printed, so URL userinfo cannot reach output.

**Hook.** `require-respond-pr.sh` changes in four places:
- Delete `_origin_host_owner_repo` and the two pattern assignments.
- Make the source of `"${0%/*}/_origin-url-lib.sh"` the first statement of the `if [ "$GATED_WRITE" -eq 1 ]` block. On failure it denies and exits 0. The deny text is `deny-data-file-reads.sh`:136's, with `_origin-url-lib.sh` in both places that name the library.
- Below that, read the URL with `_lib_capped git remote get-url origin`, empty on failure, and pass it to the function. The fact that `get-url` gives the first of several URLs with `insteadOf` expanded stays as a comment at this read.
- Move the released-form pattern into `_attributed_issue_comment_is_released` as a local, with its comment. It interpolates the library's patterns, and `set -u` would abort every Bash call if it stayed above the source statement.

The header gains one fact: a gated write denies when the library cannot be sourced.

**Tests.** `test_origin_url_lib.py` sources the library alone and calls the function, in the shape of `test_data_file_lib.py`.
- Accepted URLs, each asserting exit 0 and the exact output:
  - the six rows of `test_enterprise_origin_releases_its_own_host_only`;
  - both userinfo rows;
  - the `owner-1/some_repo-2.js` URL.
- Refused URLs, each asserting exit 1 and empty output:
  - the five rows of `test_origin_without_an_accepted_shape_is_unresolved_and_its_slug_not_printed`;
  - the gist URL with userinfo and no owner segment;
  - `https://ghe;id.example.com/foo/bar` and `https://ghe.example.com/foo/bar$(id)`, one per pattern, because the deny prints the parsed value inside a ready-to-run command;
  - the empty string, which the hook passes when `get-url` fails.

`test_require_respond_pr_comment_forms.py` keeps one hook case per branch:
- The enterprise test keeps its `https` and `scp_like` rows, one per accepted URL shape.
- The refused-shape test keeps `nested_group` only.
- The resolvable-userinfo test keeps `https` only.
- Six other cases stay unchanged: no origin, two URLs, `insteadOf`, fork clone, gist userinfo and the punctuated slug. They test the git read, the deny text or the command's own grammar.
- Two cases are new, both on a `build_isolated_hook` copy with the library link removed:
  - The released command is denied. The reason holds `could not source _origin-url-lib.sh`, the tried path and `HOOKS_DOC_GATE_DEADLOCK_RECOVERY.text`.
  - A cross-repo comment read is allowed. It passes every check above the write branch, so it fails if the source statement moves up.

`test_every_pattern_is_accounted_for_in_a_gate_bucket` returns to the one-name allowlist, `PATTERN_REPO_FLAG_RUN`. Its docstring stops naming the two moved patterns and the released-form pattern.

**Alternatives set aside.**
- Put the function in `_lib.sh`: one hook uses it, and the seams rule reserves `_lib.sh` for helpers two or more hooks need (row 4).
- Reuse `_lib_origin_owner_repo`: it prints no host, and it prints userinfo as the owner for a URL with no owner segment (row 5).
- Source the library beside `_lib.sh` at the top of the hook: on a layout where the file is not linked yet, every Bash call would deny (row 7).
- Copy the data gate's `declare -F` check for a library that loads but defines nothing (rows 2, 8):
  - No case is on record.
  - The engineer asked for no hypotheticals.
  - The gate would abort, which blocks the call.
- Keep a second copy of the two patterns in the hook, so the released-form pattern could stay where it is: two copies of one grammar can drift.

**Dispatch.** One `code-writer` dispatch covers all of it, because the library, the hook and the tests share one interface.

**Assumption ledger.**

Root: the gate's origin URL parser is pure bash that only full hook runs test. It must become directly testable while the hook decides every command as it does now, on github.com and GitHub Enterprise.

Givens:
- G1. On the unsupported legacy layout, a pull leaves a new hooks file unlinked until the user runs the installer. The layout of a user's config directory is outside this change.
- G2. The harness blocks a call when a gate registered with `onFailure: "block"` exits with a status other than 0 or 2. The vendor sets that behavior.

Mechanisms:
- M1 — `_origin-url-lib.sh`, holding the two patterns and a function of the URL alone. It is the seam the shell rule asks for, and it keeps one copy of each pattern. `anchors: root, row1, row3, row4, row5`
- M2 — Sourcing inside the write branch, with a deny on failure. The deny names the file and the recovery on the one layout known to lack it, and no read or ungated command depends on the file. `anchors: root, row6, row7, row8`
- M3 — The released-form pattern as a local of the one function that matches it. It must be built after the source statement, and that function runs only there. `anchors: M2, row6, row11`
- M4 — Direct tests for the URL matrix, and one hook case per branch. `anchors: root, row3, row9, row10, row13`

Rows:
1. `[engineer-verified: "Let's follow the architect's recommendations"]` The parser moves into its own tested file. The question offered keeping it in the hook or moving it, and named moving it as the architect's position. `anchors: root`
2. `[engineer-verified: "No hypotheticals please. However what we do should be extendable to GitHub enterprise"]` The design adds no guard for a case nobody has seen, and it stays open to GitHub Enterprise hosts. `anchors: root`
3. `[verified: require-respond-pr.sh:343-354; claude/.claude/rules/shell-script-conventions.md:53-57]` The parser's only impure line is its git read. The rule says "Extract pure bash into a sourceable `_<topic>-lib.sh`, then unit-test it by sourcing that file directly" and "Keep the subprocess test to one case per branch; move the input matrix to the direct tests instead." `anchors: root`
4. `[verified: .claude/rules/bash-unit-test-seams.md; git grep of _origin_host_owner_repo; code-file-size-exceptions.toml:48-51]` One hook calls the parser. The seams rule puts a helper in `_lib.sh` "once two or more hooks need the helper", and otherwise in a new `_<topic>-lib.sh`. `_lib.sh` also sits at its exact ceiling, 6521 lines. `anchors: root`
5. `[verified: _lib.sh:823-834]` `_lib_origin_owner_repo` prints the last two path segments and no host. For `https://<userinfo>@<host>/<repo>.git` those segments include the userinfo. `anchors: row4`
6. `[verified: require-respond-pr.sh:136-140, :279-297, :416-426]` A live respond-pr marker exits before any pattern runs, and an ungated command exits after the arm chain. Only a gated write enters the `GATED_WRITE` block, and today every command there is denied except the released form. `/respond-pr` therefore works without the library. `anchors: root`
7. `[verified: docs/hooks.md:586-590; deny-data-file-reads.sh:133-138; git grep of source statements over claude/.claude/hooks/]` On the legacy layout a pull leaves a new hooks file unlinked, and the runbook already gives the recovery for `_data-file-lib.sh`. `deny-data-file-reads.sh` is the only hook that sources a library besides `_lib.sh`, and it does so late so that an unarmed gate never depends on the file. `anchors: G1`
8. `[verified: a bash 5.3.20 probe of an unset variable expanded in a function under set -u; docs/hooks.md:524; claude/.claude/settings.json:385-386; README.md:121]` The probe aborted the script with status 127. This gate is registered with `onFailure: "block"`, which blocks on any status but 0 and 2 on Claude Code 2.1.295 or later, the version the README requires. An empty library would therefore block a gated write, not release it. `anchors: G2`
9. `[verified: test_helper_library_sourcing.py:36-38; test_shell_lib_function_liveness.py:65; claude/.claude/tests/helpers.py:1353-1373, :2863-2878; .claude/rules/bash-unit-test-seams.md]` A new library needs no `docs/hooks.md` list entry, no `# hook-class:` header and no edit to a hook check. An indented `if ! . "${0%/*}/<name>"` counts as sourcing it, and `build_isolated_hook` and `symlink_hooks_lib_chain` link every helper library. `anchors: root`
10. `[verified: claude/.claude/scripts/_named_tests.py:217-220, :250-257, :271-283]` `select-tests.py` maps `_origin-url-lib.sh` to `test_origin_url_lib.py` by name and adds `test_hook_alignment.py`, so no override entry is needed. `anchors: root`
11. `[verified: test_require_respond_pr.py:1164-1179]` The structural test reads only column-0 `PATTERN_*=` lines of the hook's own source, so it no longer sees the moved patterns or a local. `anchors: root`
12. `[verified: claude/.claude/scripts/transcript_analysis/denials.py:508-513]` The denial classifier matches the literal `could not source _lib.sh`, so it files the new deny as behavioral, as it already does for `_data-file-lib.sh`. `anchors: row7`
13. `[verified: a probe of the parser body as a function of $1 under set -euo pipefail]` Every URL listed under **Tests.** gives the result listed there. `anchors: row3`
14. `[unverified]` No test outside the two respond-pr test files reaches this hook's write branch from a hooks directory that links libraries by name. The one Cursor matrix directory read, `test_cursor_adapter_gate_matrix_arms.py`:203-205, uses `symlink_hooks_lib_chain`. CI's full suite settles it. `anchors: row9`
15. `[engineer-verified: "Keep them (Recommended)"]` The five files already changed on this branch stays in this plan's scope. `anchors: root`
16. `[engineer-verified: "Proceed anyway"]` This plan goes ahead at its `Projected diff:` without a split. `anchors: root`
17. `[engineer-verified: "Yes, share it (Recommended)"]` `claude/.claude/hooks/tests/test_data_file_lib.py` joins this plan's Critical files. `anchors: root`
18. `[engineer-verified: "Yes, edit both"]` `README.md` and `docs/cursor-adapter.md` join this plan's Critical files. `anchors: root`

## Critical files

New work:
- `claude/.claude/hooks/_origin-url-lib.sh` (new) — the two patterns and `origin_url_host_owner_repo`.
- `claude/.claude/hooks/require-respond-pr.sh` — the four changes under **Hook.** and the header fact. Reuse `_lib_capped` and `emit_deny`.
- `claude/.claude/hooks/tests/test_origin_url_lib.py` (new) — the URL matrix.
- `claude/.claude/hooks/tests/test_data_file_lib.py`
- `claude/.claude/hooks/tests/test_require_respond_pr_comment_forms.py` — trim the three URL parametrizations and add the two missing-library cases. Reuse `build_isolated_hook` from `helpers.py` and `HOOKS_DOC_GATE_DEADLOCK_RECOVERY` from `test_bash_floor.py`.
- `claude/.claude/hooks/tests/test_require_respond_pr.py` — the structural test's allowlist and docstring.
- `code-file-size-exceptions.toml` — `test_require_respond_pr.py`'s exact ceiling, if its line count changes.
- `docs/hooks.md` — § "Gate deadlock recovery", beside the `_data-file-lib.sh` lines (:589-590). It must say that `require-respond-pr.sh` gives `could not source _origin-url-lib.sh` on a gated write only. It must also say that the library has the same recovery as `_data-file-lib.sh`, whether its copy is unlinked, missing, empty or damaged.
- `CHANGELOG.md` — one sub-item under the existing `require-respond-pr.sh` entry. It must say that the hook loads a new library, that a gated write denies while the library is unlinked on the legacy per-file layout, and that the user runs `./install.sh` there.

Already changed on this branch, with no new work:
- `claude-skills/skills/respond-pr/SKILL.md`
- `claude/.claude/hooks/tests/conftest.py`
- `docs/design-decisions/attribution-in-skill-prose-and-hook.md`
- `plugins/issue-triage/.claude-plugin/plugin.json`
- `plugins/issue-triage/skills/issue-triage/SKILL.md`
- `README.md`
- `docs/cursor-adapter.md`

The branch holds 879 changed lines before this work, from `git diff --shortstat --merge-base origin/main` without `.claude/plans/`. This plan adds about 100.

Projected diff: about 980 lines.

## Verification

- Stage the two new files first, because the size, sourcing and liveness checks and `scripts/list-shell-files.sh` read tracked files only.
- `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py` passes, and its run includes `test_origin_url_lib.py`, both respond-pr test files, `test_hook_alignment.py` and `test_code_file_size.py`.
- `scripts/venv-run.sh pytest claude/.claude/hooks/tests/test_helper_library_sourcing.py claude/.claude/hooks/tests/test_shell_lib_function_liveness.py -n 2` passes. These are the two tests that fail an unsourced or unreferenced library, and the selection does not include them.
- `scripts/venv-run.sh ruff check claude/.claude/ claude-skills/ plugins/ evals/`
- `scripts/list-shell-files.sh | xargs -0 scripts/venv-run.sh shellcheck`
- Every URL row removed from `test_require_respond_pr_comment_forms.py` appears in `test_origin_url_lib.py`.
- CI's `tests` check passes, which covers row 14.

## Out of scope

- A check for a library that loads but defines nothing, or a test of that case (rows 2, 8).
- Any change to which origin URLs the parser accepts. The hook header's SSH-host-alias gap stays as written.
- Moving `_lib_origin_owner_repo`'s callers onto the new parser. Its scripts and this hook's cross-repo read compare owner/repo only, and the stricter parser would change what they accept.
- Classifying `could not source _origin-url-lib.sh` as an infrastructure failure in the transcript-analysis tooling (row 12).
- A shared source-or-deny helper for this gate and `deny-data-file-reads.sh`. The sourcing check needs each library's literal name in a source statement, so a helper that takes the name as an argument would fail it (row 9).
