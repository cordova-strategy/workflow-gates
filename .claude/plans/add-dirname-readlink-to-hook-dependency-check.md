# Warn at session start when dirname or readlink is missing from the hooks' PATH

## Context

Goal: make `check-hook-dependencies.sh` warn at session start and resume when `dirname` or `readlink` is not on the PATH Claude Code started with, so a missing tool is named before two gates silently allow.

Ask: "Dude if we really care, separate PR to add those in check hook dependencies" (the engineer's answer to whether #1843 should change the two gates that allow when `PATH` has no `dirname`). Then, once that PR was named as the open follow-up: "Ok continue with that PR".

Series: this PR is the only one for this work. No issue exists for it. It builds on #1843, and the #1117 comment of 2026-12-29 records the gate behavior it addresses. #1117's other work is outside this series.

Why now: #1843 removed the source-time `dirname` fork, so a PATH without `dirname` no longer makes every gate deny at load. Two gates now allow instead. `require-worktree-for-file-writes.sh` (lines 169-173) walks up from the target with `dirname`, gets no directory and exits 0. `deny-repo-relocation.sh` (lines 78-89) exits 0 at its root check when `readlink -f` fails. A PATH missing only `readlink` already reached that exit before #1843. Other gates that call `dirname` or `readlink` after loading deny. The engineer chose to leave the gates as they are and warn at session start instead, because `SessionStart` cannot refuse a session and the hook already warns for `python3`, `shfmt` and a missing `timeout`/`gtimeout`.

Intended outcome: a session whose harness PATH lacks `dirname` or `readlink` gets one notice on screen and one in the agent's context, naming the missing tool, in the shape the hook's existing notices use. A PATH with both tools gets no new output.

Constraints:

- The hook stays informational: every path exits 0, and only fixed text and constants reach the output (the hook's own header).
- A bash below `_config.sh`'s floor still prints nothing, and a missing `jq` still ends the hook with no notice.
- `install.sh` and the Cursor adapter are not part of this change.

Proposals the session makes, for `plan-architect` to accept or change (these are the session's, not the engineer's):

- Presence is `command -v`, as the existing `timeout` lookup and `deny-repo-relocation.sh:169` do. No functional `readlink -f` probe, because no existing hook does one.
- The check runs before the `python3` and `shfmt` checks, because with `dirname` missing `_lib_shell_syntax_tree_path` (`_lib.sh:2602`) builds a wrong parser path and the `shfmt` probe then reports a shfmt cause that is really a `dirname` fault. One fault should yield one notice.
- The change updates the hook's header, `docs/hooks.md` (the `check-hook-dependencies.sh` bullet at line 207), `README.md` § "Requirements", and `CHANGELOG.md`, and extends `test_check_hook_dependencies.py`.
- The Cursor adapter's declined registration stays as it is.

## Approach

`check-hook-dependencies.sh` looks up `dirname` and `readlink` with `command -v`. When either is missing, it puts one fixed sentence naming the missing tool into the slot the cap-tool line already uses, so the sentence joins any `python3` or shfmt notice and shares its one README citation. The screen text follows the sentence with a fixed remedy, which the agent text leaves out. A missing `dirname` also skips the shfmt check, whose cause it would falsify. While `dirname` is missing, the hook therefore reports no shfmt verdict, a true below-floor one included (row 21). A missing `readlink` skips nothing.

Each stow consumer's Claude Code sessions get the lookups at the first session start or resume after pulling. The Cursor adapter does not run them (rows 12-14). A PATH that holds both tools prints nothing new.

The session's proposals in the Context, decided:
- **`command -v` presence, with no functional `readlink -f` probe:** accepted (row 9). Out of scope records the probe, and the README bullet names `readlink -f` as what the gates need (row 23).
- **The check runs before `python3` and shfmt, and its notice ends the check:** changed. The lookups run before both checks, but only a missing `dirname` stops anything, and it stops only the shfmt check (M2).
  - The `python3` check's code uses neither tool (row 6), so ending before it would hide a second, real fault until the next restart.
  - A `python3` shim may still fail for the same missing tool. M3 then names the tool after the `python3` text (row 22).
  - A missing `readlink` leaves the shfmt check's cause true (row 5).
  - The hook's one-fault-one-notice rule still holds, because the one check a missing tool falsifies is skipped (rows 4, 21).
- **The header, `docs/hooks.md:207`, `README.md` § "Requirements", `CHANGELOG.md` and the test file:** accepted. M4 adds the test file's module docstring and `docs/hooks.md:214`, whose text the change makes false. It also adds `docs/hooks.md:698`, whose recovery cannot fix a missing `dirname` (row 24).
- **The Cursor adapter's declined registration stays as it is:** accepted (rows 12-14).

Alternatives weighed:
- **A third branch after the `python3` check:** the `python3` notice, else the tool notice, else shfmt. Set aside: it costs about the lines composing costs, and it hides a missing tool behind a `python3` fault, which the hook's own code keeps independent (row 6).
- **Skipping shfmt for either tool.** Set aside: with only `readlink` missing the shfmt check's cause stays true (row 5), so a skip would hide a real shfmt fault.
- **Running only the shfmt version check when `dirname` is missing**, so a below-floor shfmt is still named. Set aside: the hook would need a second home for the below-floor text outside `_lib_shfmt_dependency_cause` (`_lib.sh:3089-3092`), or a change to that shared function. Both buy a verdict that one restart surfaces once `dirname` is fixed (row 21). The hook already defers a shfmt fault behind a `python3` notice the same way (`check-hook-dependencies.sh:10`).
- **One sentence per tool.** Set aside: two sentences would say the same thing twice. One sentence with a fixed tool phrase keeps the single README citation the tests pin (row 11).
- **A shared presence helper in `_lib.sh`.** Set aside: this hook is its only caller, and the hooks' presence checks are inline `command -v` (row 9).
- **Changing the gates that allow:** set aside. Row 1's quote names a check in `check-hook-dependencies.sh` as the response, and row 19 reads it as leaving the gates as they are.

**Assumption ledger**

**Root:** When the PATH Claude Code starts with lacks `dirname` or `readlink`, gates that have loaded decide differently. Two allow what they would check, and others deny naming the wrong cause (rows 2, 4). No notice names the missing tool.

**Givens:**
- G1. A SessionStart hook cannot refuse a session, so a notice is the strongest response at session start. Reason: the harness imposes it (`check-hook-dependencies.sh:4`).

**Mechanisms:**
- **M1. Lookups, sentence and remedy.** Beside the cap-tool lookup (`check-hook-dependencies.sh:36-40`), run `command -v dirname` and `command -v readlink`. `command` is a bash builtin, so the lookups start no process. Build a tool phrase from fixed text, `dirname`, `readlink` or `dirname or readlink`, and from it the sentence `The PATH Claude Code started with has no <tool phrase>, so some hooks allow calls they would otherwise check, and others deny calls naming the wrong cause.`
  - The sentence is the same in the screen and agent texts, as the cap-tool line is. The agent follows this hook text, so its wording is fixed here. It names no gate, command or path, and it holds only fixed text (rows 10, 11).
  - The screen text alone follows the sentence with a fixed remedy, as the `python3` notice carries its own (`check-hook-dependencies.sh:58`, `:61`). The remedy tells the engineer to put the directory that holds each missing tool on that PATH and restart Claude Code. It names no gate or command.
  - The agent text leaves the remedy out, because the hook limits the agent to reporting (`check-hook-dependencies.sh:9`).
  - Keep the `dirname` result in a flag of its own for M2.

  anchors: row1, row2, row3, row9, row10, row11
- **M2. Shfmt skip.** Turn the `else` at `check-hook-dependencies.sh:69` into an `elif` that runs the shfmt check only when `dirname` resolved. A missing `readlink` alone does not skip it. While `dirname` is missing, the skip withholds every shfmt verdict, a true below-floor one included (row 21). M5's case 6 fails once the shared check stops naming the unlinked module without `dirname`, so the skip cannot outlive its premise unnoticed (row 20).

  anchors: row4, row5, row6, row20, row21
- **M3. Composition.** The missing-tool sentence joins the slot the cap-tool line fills today, ahead of that line. The slot becomes one per text, because only the screen text carries the remedy. Lines 87-99 read those slots where they read `cap_tool_line` now. A notice then reads, in order:
  1. the `python3` or shfmt text, when present;
  2. the missing-tool sentence;
  3. the remedy, on screen only;
  4. the cap-tool line;
  5. the README citation, once, on screen;
  6. the shfmt recovery citation, when present.

  With no `python3` or shfmt notice, the agent text ends with the README duty, as it does for the cap-tool line alone. A `python3` notice caused by the same missing tool still leads, and the sentence follows it (row 22).

  anchors: row6, row10, row11, row22
- **M4. Text the change makes false, and the text the notice points to.**
  - `check-hook-dependencies.sh` header lines 3 and 5 list when the hook warns and when it prints nothing. Correct both to include a missing `dirname` or `readlink`.
  - `test_check_hook_dependencies.py`'s module docstring (lines 3-6) lists what the hook prints a notice for. Correct it the same way.
  - `docs/hooks.md`:
    - At `:207`, add the missing-tool warning to what the bullet says the hook warns for.
    - At `:207`, say that a missing `dirname` skips the shfmt check, so the hook reports no shfmt verdict while `dirname` is missing, a missing or below-floor shfmt included. Say that a missing `readlink` skips nothing. Give the reason after them as its own sentence: the check would otherwise name an unlinked module in place of the real cause (rows 4, 21).
    - At `:214`, correct "both checks" so the sentence on removing the registration covers the new lookup. The hazards sentence stays limited to `python3` and shfmt.
    - At `:698`, the unlinked-module item: add that when `./install.sh` passes and the clause persists, `dirname` may be missing from the PATH Claude Code started with. Give `command -v dirname`, run from the shell that launches Claude Code, as the check, and cite `README.md` § "Requirements" for the fix (row 24).
    - `:539` and `:657` stay. They say which causes the hook names, and `:207` is the one home for when the hook skips its shfmt check, as it already is for the `python3`-first skip.
  - `README.md` § "Requirements": add a bullet after the **Tools** bullet, not inside its list, because that bullet says `install.sh` verifies each tool it names (row 15). The notice's README citation points here (row 10). Its bold opener must not begin with an existing bullet's opener, because `readme_requirements_bullet` (`test_bash_floor.py:78-85`) finds a bullet by its opener. The bullet says:
    - `dirname` and `readlink` must be on the PATH Claude Code starts with.
    - The gates call `readlink -f`, which macOS before 12.3 lacks, and the session-start check tests presence only (row 23).
    - Without `dirname`, every command the parse gates check is denied as if `shell-syntax-tree.py` were not linked, and re-running `install.sh` does not help (row 4). It names `git commit` and `gh pr create` as examples and cites `docs/hooks.md` § "Gate deadlock recovery" for the full list (row 24).
    - Without `readlink`, a read of a symlinked `.env`, credential file or, when armed, data file is denied as unresolvable (row 2).
    - Without either tool, some gates allow what they would otherwise check (row 2).
    - `check-hook-dependencies.sh` warns at session start and resume and cannot stop the session. While `dirname` is missing, it reports no shfmt verdict, a missing or below-floor shfmt included (row 21).
    - `install.sh` does not check them.
    - `command -v dirname readlink`, run from the shell that launches Claude Code, is the check. The fix is to put the directory that holds them on that PATH and restart Claude Code.
  - `README.md:125`, the **`shfmt` version** bullet, stays. The new bullet's shfmt clause states the one condition under which the hook does not warn about the same causes.
  - `CHANGELOG.md`, in the `Added` list under `[Unreleased]`, one entry that says:
    - the hook now warns at session start and resume when either tool is missing from the PATH Claude Code started with;
    - what that PATH does to the gates (rows 2, 4);
    - a missing `dirname` skips the shfmt check, so no shfmt verdict is reported while it is missing (row 21);
    - the notice is for Claude Code sessions, and the Cursor adapter's sessionStart report does not carry it (rows 12-14). It asserts nothing about the macOS system PATH, because row 13 is unverified.

    It reaches each stow consumer's Claude Code sessions at the next session start or resume after a pull, with no migration step.

  anchors: row2, row4, row10, row15, row21, row23, row24
- **M5. Tests**, in `test_check_hook_dependencies.py`, on its existing rig.
  - Add module-scoped PATH mirrors built by `_mirror_without_python3_or_shfmt(farm_dir, *also_dropped)`, which also drop `dirname`, `readlink`, both, and `dirname` with `timeout` and `gtimeout`. Each gets a rig fixture, as `rig_without_timeout` does.
  - Spell the full sentence as one constant whose only variable is the tool phrase, and the remedy as a second constant, because both are text the hook emits (`CLAUDE.md` § "Engineering Judgment", single source of truth). No other file uses them.
    - Each case asserts the sentence for its literal tool phrase as one substring.
    - The single-tool sentence is not a substring of the both-form one, because a comma follows the tool phrase.
  - Add these cases in a new class:
    1. `dirname` missing, real `python3`, and a shfmt stub with `CLEAN_COMMAND_TREE` and the floor version: both texts open with the sentence naming `dirname` alone and lack the both-form sentence. Neither holds `NOT_LINKED_CLAUSE` or `PROBE_MISMATCH_CLAUSE`, and the stub logged no call.
    2. `readlink` missing, real `python3`, and the passing stub under `real_shfmt`: both texts open with the sentence naming `readlink` alone and lack the both-form sentence, and the stub logged a parse call.
    3. Both missing, set up as case 1: both texts hold the sentence naming `dirname or readlink` exactly once and neither single-tool sentence, and the stub logged no call.
    4. `readlink` missing and shfmt off PATH: both texts hold `NO_SHFMT_CLAUSE` before the sentence, and neither holds `NOT_LINKED_CLAUSE`. The screen text holds `README_REQUIREMENTS.text` exactly once, after the sentence and before `HOOKS_DOC_GATE_DEADLOCK_RECOVERY.text`.
    5. `dirname`, `timeout` and `gtimeout` missing, with a below-floor `python3` stub: both texts hold the found version, then the sentence, then `CAP_TOOL_LINE_PHRASE`. The screen text cites `README_REQUIREMENTS` once, and the stub ran.
    6. On case 1's PATH and stub, `_lib_shfmt_dependency_cause`, run through `run_bash_after_sourcing` on `_LIB_SH`, prints `NOT_LINKED_CLAUSE`. Its failure message says the hook's shfmt skip for a missing `dirname`, and the docs that describe it, rest on this clause (row 20). It passes before M1 to M3 as well.
  - Cases 1 to 3 also assert what the shfmt and cap-tool cases do:
    - no text holds a `NAMES_A_GATE_OR_COMMAND` fragment or a rig path;
    - the screen text cites `README_REQUIREMENTS` once;
    - the screen text holds the remedy once, right after the sentence, and the agent text lacks it;
    - neither text holds `HOOKS_DOC_GATE_DEADLOCK_RECOVERY.text`, and the agent text holds `README_REQUIREMENTS.text`, as `TestCapToolLine` asserts (`test_check_hook_dependencies.py:383-386`);
    - the agent text carries `REPORT_DUTY` and `REPORT_ONLY_DIRECTIVE`, and the screen text lacks the latter.
  - Neither tool missing needs no new case. `test_the_running_interpreter_with_real_shfmt_prints_nothing` and `test_a_passing_shfmt_stub_prints_nothing_after_its_parse_call` run on a mirror that keeps both tools, so they pin that such a PATH prints nothing new.
  - Below the bash floor needs no new case, and `TestBelowTheBashFloor` stays as it is. M1 runs after the `_lib.sh` bootstrap, where a below-floor bash exits 0 (`check-hook-dependencies.sh:23-25`), and the hook prints only through `_lib_jq`, which `_lib.sh` defines. A copy of that test with `dirname` missing would test the same exit.

  anchors: row4, row5, row6, row7, row11, row20

**Rows:**
1. The response to the gates that allow when the PATH has no `dirname` is a check in `check-hook-dependencies.sh`, in a PR separate from #1843, not a change to those gates. anchors: root [engineer-verified: "Dude if we really care, separate PR to add those in check hook dependencies"] — superseded by row19: its last clause, "not a change to those gates", which the quote does not state
2. Without `dirname`, `require-worktree-for-file-writes.sh` gets an empty `lookup_dir` and exits 0 (`:169-173`). Without `readlink`, `deny-repo-relocation.sh` gets an empty root and exits 0 (`:83-89`). `deny-env-reads.sh` (`:84-87`), `deny-credential-file-reads.sh` (`:96-99`) and `deny-data-file-reads.sh` (`:160-163`) then deny a symlinked read as unresolvable. [verified: those lines]
3. "those" in row 1's quote covers `readlink` as well as `dirname`. This is the session's reading, carried into the Context's goal line: the question named two gates that allow, and row 2 shows `deny-repo-relocation.sh` allowing without `readlink`. anchors: row1 [unverified]
4. Without `dirname`, `_lib_shell_syntax_tree_path` prints `/shell-syntax-tree.py` (`_lib.sh:2602-2618`). `_lib_shell_parse` then returns 2 before any parse (`:2655-2657`), and every `_lib_command_words` caller denies on that status (`:2711-2712`). `_lib_shell_parse_failure_clause` names an unlinked module whatever the status (`:2731-2733`), so the hook's shfmt check would report that wrong cause. [verified: those lines; Verification step 1 confirms it by a run] — superseded by row20: the tag's "Verification step 1 confirms it by a run", because row 20 records the run for the path and the clause, and the status part rests on those lines alone
5. Without `readlink` alone, the module lookup differs only when the sibling module is unreadable (`_lib.sh:2604-2616`). The module is then not linked beside `_lib.sh`, so the unlinked-module cause is true, and `./install.sh` is its fix (`docs/hooks.md:698`). [verified: those lines]
6. The `python3` check and its cap call neither `dirname` nor `readlink` (`_config.sh:98-113`; `_lib.sh:129-138`). [verified: those lines]
7. `_lib.sh` and `_config.sh` load with no external command on PATH (`test_lib_own_directory.py:18-45`), so the hook reaches its checks without either tool. [verified: that test]
8. The hook prints nothing without `cat` (`check-hook-dependencies.sh:21`) or `jq` (`:28-29`). On one merged-`/usr` Linux system, `/bin` links to `usr/bin`, and `cat`, `jq`, `dirname` and `readlink` all resolve from `/usr/bin`. A PATH that loses that directory therefore also silences the hook. The notice reaches only a PATH that keeps `bash`, `cat` and `jq` while it lacks the directory that holds `dirname` or `readlink`. [verified: those lines; `ls -ld /bin` and `command -v` on that system]
9. `claude/.claude/hooks/*.sh` holds 11 `command -v` presence checks across 8 files and no shared presence helper. The cap-tool lookup uses that form (`_config.sh:174`, `:176`). [verified: `grep -c 'command -v'` over those files; `_config.sh:173-183`]
10. Only fixed text, the floor constants, a validated version and a status number reach the output (`check-hook-dependencies.sh:7`). The cap-tool line's slot appends `README.md` § "Requirements" once on screen, and the README duty in the agent text when no `python3` or shfmt notice is present (`:32-34`, `:87-100`). [verified: those lines]
11. The tests pin four behaviors in `test_check_hook_dependencies.py`, one per item below. [verified: those lines]
    - No notice names a gate or a command (`:98`, `:338-347`).
    - The cap-tool line opens a notice it is alone in (`:382`).
    - A shfmt cause precedes the cap-tool line (`:397`).
    - The screen text cites the README once (`:411`).
12. The Cursor shim sets the hooks' PATH to the recorded tool directories followed by `/usr/bin`, `/bin`, `/usr/sbin` and `/sbin` (`hook-shim.py:96`, `:684`). On one Linux system, `dirname` and `readlink` sit in `/usr/bin`. [verified: those lines; `ls`]
13. macOS ships `dirname` and `readlink` in `/usr/bin`, so row 12's PATH holds them there too. [unverified]
14. The declined registration's detail claims parity only for the `python3` probe and the shfmt check, not for the cap-tool line (`parity-exceptions.json:18`; `docs/cursor-adapter.md:501`). [verified: those lines]
15. `install.sh`'s presence loop runs `command -v` in its own shell and names neither tool (`install.sh:33-42`). [verified: those lines]
16. `readlink` stays in this plan's scope. anchors: root [engineer-verified: "Keep readlink (Recommended)"]
17. The shfmt skip when `dirname` is missing stays in this plan's scope. anchors: root [engineer-verified: "Keep the skip (Recommended)"]
18. This plan goes ahead although the notice reaches only a PATH that keeps `bash`, `cat` and `jq` while it lacks the directory holding `dirname` or `readlink` (row 8). anchors: root [engineer-verified: "Go ahead (Recommended)"]
19. This PR leaves unchanged the gates that allow or deny without `dirname` or `readlink`. This is the session's reading of row 1's quote, which names a separate PR that adds a check to `check-hook-dependencies.sh` and says nothing about the gates. anchors: row1 [unverified]
20. Under a PATH farm without `dirname`, `_lib_shell_syntax_tree_path` printed `/shell-syntax-tree.py`, and `_lib_shell_parse_failure_clause` printed the clause that the projection module is not linked. [verified: a run of those functions under a PATH without dirname]
21. With `dirname` missing, the shfmt check's verdict depends on shfmt's state. The skip therefore withholds a true verdict only for a below-floor shfmt. [verified: those lines]
    - At or above the floor: the probe returns 2, and the clause names the unlinked module (row 4).
    - Missing: the probe returns 6 before the module check (`_lib.sh:2654`). The clause still names the unlinked module, because it checks the module first (`:2731-2733`).
    - Below the floor: the check prints the true below-floor verdict and returns 10 before it reaches the probe clause (`:3088-3094`).
22. A `python3` that is a version-manager shim, a route `README.md:121` names, runs a script that may call `dirname` or `readlink`. On the PATH this notice targets, the `python3` notice can then accompany the sentence for one root cause. anchors: row6 [unverified]
23. The gates call `readlink -f` (`deny-repo-relocation.sh:83`). The repo documents macOS before 12.3 as a platform whose `readlink` lacks `-f` (`deny-env-reads.sh:12-13`, `deny-credential-file-reads.sh:5`, `_lib.sh:2597`). `command -v readlink` passes there. [verified: those lines]
24. `docs/hooks.md` § "Gate deadlock recovery" lists the commands the parse reaches (`:643-646`). Its unlinked-module item gives re-running `./install.sh` as the only fix (`:698`), and `install.sh` names neither tool (row 15). [verified: those lines]

## Critical files

Modify:
- `claude/.claude/hooks/check-hook-dependencies.sh` (M1, M2, M3, and M4's header lines).
- `claude/.claude/hooks/tests/test_check_hook_dependencies.py` (M5, and M4's docstring).
- `docs/hooks.md`, `README.md` and `CHANGELOG.md` (M4).

Reuse rather than reimplement:
- In the hook: `readme_citation`, `readme_agent_duty` and the cap-tool composition at lines 87-100.
- In the tests: `_mirror_without_python3_or_shfmt`, `_HookRig`, `_notice_texts`, `_place_shfmt`, `_passing_shfmt_stub_options` and `_stub_output_and_dotted_version`.
- The constants `CAP_TOOL_LINE_PHRASE`, `PYTHON3_CONDITION_PHRASE`, `NAMES_A_GATE_OR_COMMAND`, `REPORT_DUTY`, `REPORT_ONLY_DIRECTIVE`, `README_REQUIREMENTS` and `HOOKS_DOC_GATE_DEADLOCK_RECOVERY`, and from `_shell_parse_expectations.py` `NO_SHFMT_CLAUSE`, `PROBE_MISMATCH_CLAUSE`, `CLEAN_COMMAND_TREE`, `SHFMT_FLOOR_VERSION` and `NOT_LINKED_CLAUSE` (`:55`), which the test file does not import yet.
- For case 6, `run_bash_after_sourcing` and `_LIB_SH` from `_lib_sh_helpers.py` (`:34`, `:176-187`), which the test file does not import yet.

Dispatch split: one `code-writer` dispatch covers every file above, because each edit follows from M1 to M3. It runs Verification steps 1 to 3. The session runs step 4 on the PR.

Projected diff: about 205 changed lines, an estimate. About 150 are in the test file, about 30 in the hook, and about 25 across `docs/hooks.md`, `README.md` and `CHANGELOG.md`.

## Verification

Send each command's output to its own new file in a `mktemp -d` directory outside the worktree, and search the file for the runner's summary line.

1. **Red first.** Write M5's tests before M1 to M3, then run `scripts/venv-run.sh pytest claude/.claude/hooks/tests/test_check_hook_dependencies.py -k <new class name> -n 2`.
   1. Cases 1 to 5 must fail. Outside CI, the run skips case 2 when shfmt is not on PATH (`claude/.claude/hooks/tests/conftest.py:54-57`). A skip is not a fail, so the step then rests on the other four cases.
   2. Search the failure log for the `NOT_LINKED_CLAUSE` text. Cases 1 and 3 must fail on a notice that holds it.
   3. Case 6 must pass, which confirms row 20 by a run in the suite.
   4. After M1 to M3, the same run passes.
2. **Mutation.** After M2:
   1. Copy the hook into the `mktemp -d` directory.
   2. Make the skip also fire when `readlink` is missing.
   3. Run case 4 alone. It must fail because `NO_SHFMT_CLAUSE` is gone.
   4. Restore the hook from the copy, and confirm with `cmp` that it equals the copy.
   5. On any stop before sub-step 4, restore and confirm the hook the same way first.

   This pins the half of M2 that differs from the session's proposal (row 5).
3. **Scoped checks.**
   1. Run `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py`. Its selection must hold `test_check_hook_dependencies.py`.
   2. Run by hand no path it prints as left to CI, as `CLAUDE.md` § "Commands" requires.
   3. Run `scripts/venv-run.sh ruff check claude/.claude/ claude-skills/ plugins/ evals/`.
   4. Run `scripts/list-shell-files.sh | xargs -0 scripts/venv-run.sh shellcheck`.
4. **On the PR.**
   1. CI's `tests` check passes on the PR's head commit. Cite it for any whole-suite claim, because `CLAUDE.md` § "Commands" makes it the only whole-suite run.
   2. The PR body names the notice sentence, the README bullet and the `docs/hooks.md:698` addition as text that changes with any fix to the gates row 2 cites.
   3. The PR body gives each item under Out of scope a tracked home, or says it has none.

## Out of scope

- Changing the gates that allow or deny without `dirname` or `readlink` (rows 1, 19).
- The unlinked-module cause that the parse gates give when `dirname` is missing (`_lib_shell_syntax_tree_path`, `_lib_shell_parse_failure_clause`). It is a gate denial, which row 19 leaves as it is. M4's `docs/hooks.md:698` addition points a reader of that denial to the real cause.
- Gate-layer cases that run `require-worktree-for-file-writes.sh` or `deny-repo-relocation.sh` without the tool and assert the allow. Each would pin fail-open behavior as if it were intended, in a test file outside this change (row 19). Verification step 4's PR-body line names the text such a fix changes instead.
- A functional `readlink -f` probe. The README bullet names the capability the gates need (row 23). Whether bash at the README's floor still installs on macOS before 12.3 is unverified, and no such failure has been seen.
- A presence check in `install.sh` (row 15). It checks the shell that runs it, not the PATH Claude Code starts with, and the Ask names `check-hook-dependencies.sh`.
- The Cursor adapter's sessionStart report and its parity text (rows 12-14). Its hooks' PATH always ends with the system directories, and its declined entry claims parity only for `python3` and shfmt.
- Lookups for other tools that hooks call after loading, such as `basename` or `sed`. The Ask names `dirname` and `readlink` (rows 1, 3).
- A notice on a PATH that also lacks `cat` or `jq` (row 8). The Context keeps a missing `jq` silent.
- The agent text pointing only at the shfmt recovery doc when a shfmt notice shares the notice with a README-cited line (`check-hook-dependencies.sh:83`). The cap-tool line already behaves this way, and the screen text still cites the README.
- #1117's other work, which the Context's `Series:` line leaves outside this series.
