# Explain expired active-bypass markers at the denial

## Context

Goal: when an active-bypass gate denies a call right after evicting this session's own stale marker (idle 60 minutes or more, or its stored PID dead), the agent learns that the marker expired and how to re-activate it, instead of seeing no trace of a marker it activated.

Ask: "yes i'd like that small separate PR" — typed in reply to the session's offer of a small separate PR making the expired-versus-never-activated case visible, because `marker.sh status` cannot tell those apart once a gate has evicted the entry and the deny message never mentions expiry.

Why now: in one recorded session, an agent activated the memory-skill bypass, then waited more than 60 minutes on an `AskUserQuestion` answer, twice. Each following memory `Edit` was denied. `marker.sh status` then reported `memory-skill: absent` rather than `stale`, because the gate had already deleted the entry while denying. The agent recorded the episode as a bug. The gate behaved as documented: `_lib_active_bypass_marker_live` evicts a marker whose mtime is 60 minutes or older (`claude/.claude/hooks/_lib.sh`, the `find -mmin -60` check). Nothing in the gate's output said so.

Intended outcome: the gate's deny names the expiry and the re-activation command when, and only when, that same gate call evicted the session's marker. `marker.sh status` derives its `stale` label from the same signal. The allow/deny decision, the 60-minute idle window, PID-liveness eviction, refresh-on-gate-pass, and per-session scoping do not change.

## Approach

Make `_lib_active_bypass_marker_live` return a distinct named status only when it evicts this session's marker, and have the touch wrapper pass that status through instead of flattening it to 1. Three of the four bypass gates capture the status and, on every deny a live marker would have pre-empted, append one shared `_lib.sh` note. The note names the eviction and gives the skill's `marker.sh activate <label>` command to a run that is still mid-way. It tells a halted or abandoned run, a call outside the skill's own steps, and a dispatched subagent not to re-activate (row 19). `marker.sh status` takes its `stale` label from the same status, and its `absent` line stops reading as "never activated".

Scope covers `require-memory-skill.sh`, `require-respond-pr.sh` and `require-ready-for-review.sh`, because each denies with no trace of an evicted marker and the change costs one interpolation per deny site (row 5). `require-plan-review.sh` gets no note, because re-activating its marker at its write deny would release only writes the plan-review skill never makes (rows 5 and 18). One note serves both eviction causes, because the predicate decides eviction in one compound test and no branch of the note depends on which cause fired (row 7). The note is reliable for the observed memory-skill case. It is partial for the other two gates, whose markers an earlier, non-denying check often evicts first (row 9). `docs/hooks.md` states that limit.

Alternatives set aside:

- **A durable expiry record**, a sibling file the predicate writes on eviction and the deny and `marker.sh status` read. It is the only design that also explains an eviction another reader performed first. It adds on-disk state with its own lifecycle (`activate` and `deactivate` clearing it, `clear-stale` sweeping it) and a write inside a predicate that today only reads and evicts. Its note would also repeat on every later deny for the rest of the session, prompting re-activation long after the expiry. That is not the small PR the engineer asked for (row 14).
- **An unconditional note on every deny**, such as "if you activated the skill earlier, its marker may have expired". It shows the re-activation command to sessions that never ran the skill, which invites releasing the gate without it.
- **Keeping idle-expired markers on disk** so the deny can see them. It changes eviction, which this plan holds fixed, and leaves an expired file for anything that touches it to revive.
- **A global flag, or a per-gate existence pre-check**, in place of the status (row 1).

### Assumption ledger

**Root:** When an active-bypass gate denies a call right after its own check evicted this session's expired marker, the deny says nothing about the marker, so the agent cannot tell an expired bypass from one it never activated.

**Givens:**

- **G1.** `enforce-marker-script-shape.sh` decides which agents may run `marker.sh activate`. On Claude Code it bars gate-releasing `marker.sh write|activate` calls only from the `_LIB_NO_GATE_RELEASE_AGENTS` roster, matched on `.agent_type`: the review-only agents, the plan writers and `code-writer`. `general-purpose` and every other subagent may run it. Under the Cursor shim, no adapter entry bars it for any subagent. Reason: another gate owns that decision, and this plan only names the command inside a deny. `[verified: claude/.claude/hooks/enforce-marker-script-shape.sh:4-8, 968; claude/.claude/hooks/_lib.sh:5195-5205; docs/cursor-adapter.md:323]`
- **G2.** Under Cursor's Auto-Review sandbox, a `kill -0` probe of the recorded host PID was observed to fail, so the predicate may judge a live marker dead there. Reason: the vendor's sandbox imposes it. `[verified: docs/cursor-adapter.md:325]`

**Rows:**

1. Mechanism: `_lib_active_bypass_marker_live` returns `_LIB_ACTIVE_BYPASS_MARKER_EVICTED_STATUS` (2) from its eviction branch, and `_lib_active_bypass_marker_live_and_touch` returns that status rather than 1. A distinct status that changes only a message has precedent in `_LIB_COMMAND_WORDS_NO_WORDS_STATUS` (`_lib.sh:2560-2562`) and `GATE_DIFF_BASE_STATUS` (`require-plan-review.sh:159`, `:321-328`). Two lighter primitives fail:
   - A global flag set on eviction adds hidden cross-call state where a return-status channel already exists.
   - A per-gate `[ -f ]` pre-check, the `existed_before` shape at `marker.sh:330-331`, would make each gate rebuild the marker path and re-validate the session id. The predicate keeps both to itself so callers cannot forget them (`_lib.sh:3449-3450`).

   `anchors: root` `[verified: claude/.claude/hooks/_lib.sh:2560-2562, 3449-3450; claude/.claude/hooks/require-plan-review.sh:159, 321-328; claude/.claude/scripts/marker.sh:330-331]`
2. The predicate's only removal is `rm -f` then `return 1` at `_lib.sh:3502-3503`, reached for a non-numeric or dead PID, a capped-out `cat` or `find`, or an mtime 60 minutes or older. Its other non-live returns remove nothing: arity (3474), session id (3476), config dir (3484) and no file (3486). The new status therefore means "this call found this session's marker and ran its eviction branch". It does not mean the file is gone, because `rm -f` runs with `2>/dev/null`, nothing checks its status, and the return follows it unconditionally (row 15). `anchors: row1` `[verified: claude/.claude/hooks/_lib.sh:3466-3504]`
3. Returning 2 changes no other caller's verdict, because none reads the value:
   - `require-architect-consult.sh:89` and `log-reviewer-round.sh:81` test it with `&& exit 0` and `&& return 0`, each followed by further statements.
   - `nudge-handoff-near-context-cap.sh:688` and `:690` use `&& printf` inside a `bash -c` whose exit status the assignment at `:677` discards.
   - `marker.sh:332` uses `if`.
   - `require-plan-review.sh:258-259`, which this plan leaves unedited (row 18), calls the wrapper as the second operand of an `if … &&` condition, where 2 reads as false just as 1 does. `test_require_plan_review.py:679` already pins its evicted-marker deny.

   The wrapper's `|| return 1` at `_lib.sh:3526` is the only place the status is flattened. The first two callers have no test with an evicted marker, so this plan adds one for each. `anchors: row1` `[verified: the cited lines under claude/.claude/]`
4. The three gates that take the note run `set -uo pipefail` without `-e`, so a bare call that returns nonzero, followed by `ACTIVE_MARKER_STATUS=$?`, does not abort the hook. `anchors: row1` `[verified: require-memory-skill.sh:5, require-respond-pr.sh:80, require-ready-for-review.sh:173]`
5. The note goes on each deny that a live marker would have pre-empted and that can follow an eviction.

   Included:
   - `require-memory-skill.sh:145`.
   - `require-respond-pr.sh:150`, `:299` and `:354`, all after its marker exit at 115. The session's own list missed 150, the `awk` failure deny.
   - `require-ready-for-review.sh:426`, the push deny, because the release at 351 covers a pure push only.

   Excluded:
   - `require-ready-for-review.sh:320`, which the release at 351 follows.
   - `require-ready-for-review.sh:422` and `:424`, which a live marker never releases (351).
   - `require-ready-for-review.sh:411`, where the failing `_lib_config_dir` also makes the predicate return 1 at `_lib.sh:3484` before it can evict.
   - Every `require-plan-review.sh` deny (row 18). The gate already passes each write the plan-review skill makes: plan files (`:204`), `agent-reviews/` (`:198`), and out-of-repo paths (`:207`). Out-of-repo paths cover Step 0's planmode-path file under the config dir (`plan-review/SKILL.md:31`). A re-activated marker would therefore release, at the write deny at `:337`, only writes the skill never makes. Its ExitPlanMode deny at `:331` follows no predicate call (258).

   `anchors: root` `[verified: the cited lines under claude/.claude/hooks/; claude-skills/skills/plan-review/SKILL.md:15-35]`
6. Mechanism: `_lib_active_bypass_marker_evicted_hint STATUS LABEL` prints the note when STATUS is the evicted status and nothing otherwise. Gates call it inside the deny string, so it forks only on a deny. `_lib_stray_marker_hint` (`_lib.sh:3604`) is the precedent, interpolated the same way at `require-worktree-for-file-writes.sh:173`. Writing the text into each gate would put one message in three files. `anchors: row5` `[verified: claude/.claude/hooks/_lib.sh:3591-3610; claude/.claude/hooks/require-worktree-for-file-writes.sh:173]`
7. One note covers every eviction cause. The predicate decides eviction in one compound test (`_lib.sh:3498-3499`), and no branch of the note depends on which cause fired. The note names the idle window and a failed liveness probe; the capped-out-read cause, a stalled filesystem, goes unnamed. `anchors: row1` `[verified: claude/.claude/hooks/_lib.sh:3493-3503]`
8. The note grants no capability a session lacks today:
   - The command it names is each skill's own step-0 activation (`ai-instruction-and-memory-files/SKILL.md:17`, `ready-for-review/SKILL.md:34`, `respond-pr/SKILL.md:14`).
   - `respond-pr/SKILL.md:18` already prescribes recreating a lost marker mid-run, in its own Bash call before the next `gh` command.
   - G1's gate still decides who may run it.

   The note reaches only a call whose own check evicted this session's marker, so a session that never activated the skill never sees it. That call can come from a dispatched subagent, because a subagent's calls carry the parent's `session_id` (`docs/hooks.md:604`), and G1 lets `general-purpose` run `activate`. Row 19's subagent clause addresses that audience. `anchors: row6` `[verified: the cited SKILL.md lines under claude-skills/skills/; docs/hooks.md:604]`
9. The note appears only when the denying gate's own check did the evicting. The earlier evicting readers differ by gate:
   - `require-memory-skill.sh`, the observed case: its marker's other evicting readers are `marker.sh status`, `clear-stale`, and `nudge-handoff-near-context-cap.sh`'s enumeration, which runs only once the context estimate passes its threshold (`:601-603`, `:622-624`). The gate's own check is therefore normally the first after an expiry.
   - `require-respond-pr.sh:115` and `require-ready-for-review.sh:225` check the marker on every Bash call before their command filters, so the first Bash call after an expiry evicts it. The note appears only when that call is the gated one.

   `anchors: root` `[verified: the cited lines under claude/.claude/hooks/]`
10. Taking `stale` from the status keeps `marker.sh status`'s three labels on the same inputs:
    - Today `stale` means the file existed before the predicate call and the predicate returned nonzero.
    - That matches the predicate reaching its eviction branch (row 2), except in two cases: row 11's race and an invalid session id.
    - An invalid session id now reads `absent`, because the predicate returns at 3476 and evicts nothing.
    - Row 11's race still reads `stale`, because the predicate still reaches its `rm -f`.

    `test_marker_script.py:5679-5734` already pins `live`, `stale` for both causes, and `absent` for all five labels. It asserts only the label prefix of `absent`. `anchors: row1` `[verified: claude/.claude/scripts/marker.sh:327-339; claude/.claude/hooks/tests/test_marker_script.py:5679-5734]`
11. The predicate returns the evicted status whenever it reaches `rm -f`, including when a concurrent `deactivate` or `clear-stale` removed the file between the `[ -f ]` test (3486) and the `cat` (3493). The note then misattributes one deny. Accepted: the window spans two subprocess calls, the cost is one advisory sentence, and `marker.sh`'s `existed_before` check has the same window today. `anchors: row1` `[verified: claude/.claude/hooks/_lib.sh:3486-3503; claude/.claude/scripts/marker.sh:330-335]`
12. `_LIB_ACTIVE_BYPASS_MARKER_IDLE_MINUTES=60` feeds both the predicate's `find -mmin` test and the note, so the window the note states cannot drift from the one enforced. The value does not change, and no test pins the `-mmin -60` source text. The hint test pins the rendered window by asserting `60 minutes`, spelled out. `anchors: row6` `[verified: claude/.claude/hooks/_lib.sh:3494-3499; Grep for "mmin" over claude/.claude test files]`
13. Tests read the status value through `helpers._sourced_value`, as `test_lib_command_words.py:62` does, because the status never leaves the hook process. The note leaves the hook process inside deny JSON, and several test files assert its fixed text. Its lead and three of its clauses (the re-activate condition, the abandoned-run clause and the subagent clause) are therefore spelled out once, per CLAUDE.md's "Single source of truth" bullet. They live in `claude/.claude/hooks/tests/_lib_sh_helpers.py`, not `claude/.claude/tests/helpers.py`:
    - Every consumer is under `claude/.claude/hooks/tests/`, and `helpers.py`'s own exception row puts a one-tree helper in that tree's local module (`code-file-size-exceptions.toml:491`).
    - `helpers.py` is a `GLOBAL_TRIGGER_PATHS` file, so editing it widens every `select-tests.py` run to the full suite (`select-tests.py:621-625`).

    The note's `activate` command is not spelled out in test code. Each gate test takes it from its skill's step-0 `HOOK_TEST_FIXTURE` block through `extract_skill_command` (`claude/.claude/tests/helpers.py:148`), which `_lib.sh` never reads, so the tests check row 8's claim that the note names each skill's own step-0 command. `test_lib_markers.py` asserts no command, because a SKILL.md read there would add a hooks-tests reader missing from `_KNOWN_CROSS_DOMAIN_READS`, whose comment calls its hooks-tests entries complete (`test_select_tests.py:2694-2695`).

    No assertion in `test_lib_markers.py` depends on a status of 1. Its boolean helpers at 191-206 and 335-350 test `== 0`, and its capped-hang tests at 489 and 539 test `!= 0`. The Step 3 exploration found no such assertion elsewhere. `anchors: row1` `[verified: claude/.claude/hooks/tests/test_lib_command_words.py:62; claude/.claude/hooks/tests/test_lib_markers.py:191-206, 335-350, 489, 539; claude/.claude/hooks/tests/_lib_sh_helpers.py:1; code-file-size-exceptions.toml:488-491; claude/.claude/tests/helpers.py:148-172; claude/.claude/scripts/tests/test_select_tests.py:2694-2706; the step-0 fixture blocks at ai-instruction-and-memory-files/SKILL.md:15-18, respond-pr/SKILL.md:12-15, ready-for-review/SKILL.md:32-35]`
14. The deliverable is a small, separate PR. `anchors: root` `[engineer-verified: "yes i'd like that small separate PR"]`
15. Under G2's sandbox the note fires whenever the predicate evicts, as it does on Claude Code. Its "liveness probe … failed" clause stays true there. If a gate hook runs under that restriction, its next check evicts any marker `activate` writes, so the note's re-activation cannot stick and each retry evicts again. The skill's own step-0 activation already loops the same way after the plain deny, so that loop adds no divergence the plain deny lacks. The recurrence does:
    - If that hook's `rm` also fails, which `docs/cursor-adapter.md:325` infers as the reason the file survived, the marker stays on disk and every later check returns the evicted status (row 2).
    - The note then repeats on every deny from that gate for the rest of the session, with no re-activation. For the respond-pr and ready-for-review gates, that is every gated Bash deny.
    - On Claude Code `rm` succeeds, so the note appears once per eviction.

    That deny-text difference is noted beside the `:325` residual, because the doc's Parity section lists every known difference (`:97`). Whether a gate hook runs under that restriction, and whether its `rm` fails there, is unobserved. `anchors: row7` `[verified: docs/cursor-adapter.md:97-99, 324-325; claude/.claude/hooks/_lib.sh:3502-3503]`
16. The eviction hint in `require-respond-pr.sh`, `require-ready-for-review.sh` and `require-plan-review.sh` stays in this plan's scope. `anchors: root` `[engineer-verified: "Keep all four gates (Recommended)"]`
17. `_LIB_ACTIVE_BYPASS_MARKER_IDLE_MINUTES` replacing the literal 60 in the predicate's `find -mmin` check stays in this plan's scope. `anchors: root` `[engineer-verified: "Keep the constant (Recommended)"]`
18. The eviction note in `require-plan-review.sh` is dropped from this plan's scope, superseding row 16 for that gate. `anchors: root` `[engineer-verified: "Makes sense to drop it at plan review. What does the architect think?"]`
19. Mechanism: the note gives the re-activation command only to a run still mid-way whose own step this call is. It names three audiences that must not re-activate:
    - A run that halted on a failure or was abandoned. The idle eviction exists to end such a run (`docs/hooks.md:598`), so the note sends it to the deny's own instructions. Those name the skill to run at every included site except the `awk` failure deny at 150. `require-ready-for-review.sh:360` gives a live abandoned marker `marker.sh deactivate` as its remedy. The note does not, because the evicted marker is already gone (row 2).
    - A call that is not one of the skill's steps. At `require-respond-pr.sh:299`, the deny says `/respond-pr` cannot service a write to another repo or an unrelated PR, and to "Stop and ask the user how they want to proceed." The note defers to that text instead of contradicting it.
    - A dispatched subagent, which cannot see whether the parent's skill run is still in progress. It reports the denial to its caller, as `require-ready-for-review.sh:360` already tells a subagent.

    Two alternatives for the subagent case fail:
    - A command-free variant keyed on `AGENT_ID` would be inert under the Cursor shim, which does not forward `agent_id` (`_cursor_gate_matrix_helpers.py:478-479`). The deny would then differ between platforms, against `.claude/rules/cursor-adapter-parity.md`.
    - Withholding the note when `AGENT_ID` is set is inert there too. It also hides the expiry from the parent, the one party that can tell whether to re-activate.

    `anchors: row6` `[verified: docs/hooks.md:598; claude/.claude/hooks/require-ready-for-review.sh:360; claude/.claude/hooks/require-respond-pr.sh:299; claude/.claude/hooks/tests/_cursor_gate_matrix_helpers.py:478-479; claude/.claude/hooks/_lib.sh:522-523]`
20. Tests pinning that `require-plan-review.sh`'s ExitPlanMode guard skips the active-bypass marker check are dropped from this plan's scope, because the plan no longer edits that gate (row 18). `anchors: root` `[engineer-verified: "Drop the tests (Recommended)"]`
21. Dropping the eviction note from `require-plan-review.sh` (row 18) is final. `anchors: root` `[engineer-verified: "Yes, drop is final (Recommended)"]`
22. The note's own-steps condition names no repository, and no marker path carries a repo hash (`_lib.sh:3454-3456`). A `/ready-for-review` run mid-way in one repo can therefore read a push in another repo as one of its steps at the push deny (`require-ready-for-review.sh:426`), re-activate, and have `:351` release that push. Accepted as a residual: a live marker already releases the same cross-repo push (`docs/hooks.md:610`), so re-activation restores the pre-expiry exposure and opens no new release (row 8). A repo-or-PR clause in the note was set aside, because a push in another repo is already not one of the run's own steps, and a live marker leaves that same judgment to the agent with no text at all. `anchors: row19` `[verified: claude/.claude/hooks/_lib.sh:3454-3456; docs/hooks.md:600, 610]`
23. The design ships unchanged under row 15's Cursor gap, where a sandboxed gate hook whose `rm` fails repeats the note on every deny. That gap is documented in `docs/cursor-adapter.md`'s Limitations residual. `anchors: root` `[engineer-verified: "Ship and document it (Recommended)"]`

## Critical files

Single `code-writer` dispatch: `_lib.sh`'s status and helper are the input to every other file, and splitting would restate the same background in each prompt.

**`claude/.claude/hooks/_lib.sh`** (modify)
- Above the `_lib_active_bypass_marker_live` docstring (3441), add `_LIB_ACTIVE_BYPASS_MARKER_EVICTED_STATUS=2` and `_LIB_ACTIVE_BYPASS_MARKER_IDLE_MINUTES=60`, each under a one-line comment. The status's comment says it is returned only when the call evicted this session's marker, unlike 1, which means no marker or no buildable path. Keep both plain assignments, not `${…:=…}` defaults, so the environment cannot change them.
- In the predicate, return `"$_LIB_ACTIVE_BYPASS_MARKER_EVICTED_STATUS"` after the `rm -f` at 3502, and use `-mmin "-$_LIB_ACTIVE_BYPASS_MARKER_IDLE_MINUTES"` at 3499. Rewrite the docstring's first bullet (3442-3445) to name the three outcomes: 0 live, the evicted status, 1 otherwise.
- In the wrapper, replace `|| return 1` at 3526 with `|| return "$?"`, and make its first docstring bullet (3507) say it returns the same status as the predicate.
- Add `_lib_active_bypass_marker_evicted_hint STATUS LABEL` after the wrapper. When it gets exactly two arguments and STATUS equals the evicted status, it prints the text below with a leading space, where LABEL is its second argument and N is the idle constant. Otherwise it prints nothing and returns 0. The backticks are literal text, never a command substitution. Its docstring gives one line for what it prints and when, and one line saying it is deny-path only.

  > This session's LABEL active-bypass marker was evicted on this check: it had been idle for N minutes or more, or a liveness probe of the process it recorded failed. If the skill that activated it is still mid-run and this call is one of that skill's own steps, re-run `~/.claude/scripts/marker.sh activate LABEL`, then retry. If that run halted on a failure or was abandoned, or this call is not one of its steps, do not re-activate the marker: follow this deny's own instructions. A dispatched subagent cannot tell whether that skill is still mid-run, so it must report this denial to its caller instead of re-activating the marker.

- Reuse: `_lib_stray_marker_hint` (3591-3610) for the helper's shape.

**`claude/.claude/hooks/require-memory-skill.sh`** (modify) — replace the `if` at 141-143 with the bare call, `ACTIVE_MARKER_STATUS=$?`, and `if [ "$ACTIVE_MARKER_STATUS" -eq 0 ]; then exit 0; fi`, keeping the comment at 136-140. Append `$(_lib_active_bypass_marker_evicted_hint "$ACTIVE_MARKER_STATUS" memory-skill)` to the deny string at 145.

**`claude/.claude/hooks/require-respond-pr.sh`** (modify) — the same capture at 115-117, and the same append, label `respond-pr`, to the deny strings at 150, 299 and 354.

**`claude/.claude/hooks/require-ready-for-review.sh`** (modify) — keep the `ACTIVE_MARKER_LIVE=false` default at 224, which `set -u` (173) needs at `:351` on a no-marker push. At 225-227, replace the `if` with the bare call, capture its status in `ACTIVE_MARKER_STATUS` on the next line, and set `ACTIVE_MARKER_LIVE=true` when it is 0. Append the hint, label `ready-for-review`, to the push deny at 426 only, under a one-line comment that a live marker releases nothing else here.

**`claude/.claude/scripts/marker.sh`** (modify), in `_status_report_active_bypass` (318-339):
- Call the predicate once and capture its status.
- Print `live` on 0, `stale` on the evicted status, and `absent` otherwise.
- Drop `marker_path` and `existed_before`.
- Change the `absent` text to `absent (no bypass marker for this session: never activated, deactivated, or evicted by an earlier check)`.
- In the docstring (318-326), replace the existence-capture rationale with one line: `stale` comes from the predicate's evicted status, so it shows only when this call evicted the marker.
- Keep the docstring's status-only-read sentence.

**`claude/.claude/hooks/tests/_lib_sh_helpers.py`** (modify) — add four constants, each spelled out rather than read from `_lib.sh`:
- `ACTIVE_BYPASS_MARKER_EVICTED_NOTE_LEAD = "active-bypass marker was evicted on this check"`
- `ACTIVE_BYPASS_MARKER_REACTIVATE_CONDITION = "If the skill that activated it is still mid-run and this call is one of that skill's own steps, re-run "`
- `ACTIVE_BYPASS_MARKER_ABANDONED_RUN_CLAUSE = "If that run halted on a failure or was abandoned, or this call is not one of its steps, do not re-activate the marker: follow this deny's own instructions"`
- `ACTIVE_BYPASS_MARKER_SUBAGENT_CLAUSE = "must report this denial to its caller instead of re-activating the marker"`

The re-activate condition and the abandoned-run clause each hold row 19's audience conditions together with their consequence, so dropping a condition from the note fails a test.

**`claude/.claude/hooks/tests/test_lib_markers.py`** (modify)
- Extract `_marker_function_status(function_name, home, session_id) -> int` from the helpers at 191-206 and 335-350, and have both boolean helpers delegate to it. Read `_EVICTED_STATUS = int(_sourced_value("_LIB_ACTIVE_BYPASS_MARKER_EVICTED_STATUS"))` at module level.
- In `test_active_bypass_marker_live_evicts_orphan` (238, all four cases), `test_active_bypass_marker_live_at_3601_seconds_already_expired` (599), and `test_active_bypass_marker_live_and_touch_evicts_idle_expired_live_pid` (379), replace the boolean call with one `_marker_function_status` call. Assert its result equals `_EVICTED_STATUS`, and keep the check that the marker is gone. A second call would find no marker and return 1. The last test is the regression test for the wrapper's flattening.
- Assert the status is neither 0 nor `_EVICTED_STATUS` in `test_active_bypass_marker_live_false_when_no_marker` (224) and `test_active_bypass_marker_live_and_touch_false_when_no_marker` (396).
- Add hint-helper tests, importing the shared constants from `_lib_sh_helpers.py`. Run each through `_run_lib_call` with `env={"HOME": str(tmp_path), "PATH": os.environ["PATH"]}`, the env shape of the predicate helper at 191-206, so a backtick slip that makes the command a substitution finds no `marker.sh` to run.
  - The evicted status with label `memory-skill` prints text containing the lead, `60 minutes` spelled out, the re-activate condition, the abandoned-run clause and the subagent clause. It asserts no `activate` command (row 13).
  - Status 1 prints nothing.
  - A one-argument call prints nothing and returns 0.

**`claude/.claude/hooks/tests/test_require_memory_skill.py`**, **`test_require_respond_pr.py`** and **`test_require_ready_for_review.py`** (modify, all in `claude/.claude/hooks/tests/`). Each imports the shared constants with `from ._lib_sh_helpers import …`. Where a bullet below asserts "the skill's command", the reason must contain `extract_skill_command(<skill constant>, <fixture id>)`, using each file's existing skill constant (row 13): `AI_MEMORY_SKILL` with `activate-gate`, `RESPOND_PR_SKILL` with `enable-bypass`, and `READY_FOR_REVIEW_SKILL` with `activate-gate`.
- Switch each file's dead-PID evicts-and-denies test (memory-skill 397, respond-pr 436, ready-for-review 769) to `run_hook_reason` (`claude/.claude/tests/helpers.py:704`). Assert the reason contains the lead and the skill's command, and keep the eviction assertion. The ready-for-review test also asserts the abandoned-run clause, pinning it at the push deny.
- In each file, make one existing deny test whose session holds no marker of its own assert the lead is absent from the reason.
- In `test_require_ready_for_review.py`, add one test: a dead-PID marker plus `gh pr create` on `repo_on_feature_branch` still evicts and denies, and the reason lacks the lead.
- In `test_require_respond_pr.py`, add two dead-PID-marker tests, each asserting the lead and the skill's command:
  - A write, `gh pr comment 5 --body x` in `current_repo_foo_bar`, which reaches the deny at 299. It also asserts the re-activate condition and the abandoned-run clause, since 299 is the deny that says to stop and ask the user.
  - The awk-free PATH setup of `test_awk_absent_from_path_denies` (123), which reaches the deny at 150. The predicate runs `cat`, `tr`, `find` and `kill`, not `awk`, so it still evicts under that PATH. Unlike the test at 123, it passes `session_id` to `bash_input`.
- In `test_require_memory_skill.py`, add two tests:
  - The recorded incident: a marker holding a live PID (`os.getpid()`) and an mtime 3,700 seconds old, then an Edit on `MEMORY.md`. Assert a deny, the marker evicted, and the lead plus the skill's command. Its docstring names the idle-expiry scenario.
  - The same `MEMORY.md` Edit payload sent twice, each against its own freshly seeded dead-PID marker: once with `agent_id` set on the dict `_memory_input` returns, once without. Assert both deny, the two reasons are equal, and they contain the lead and the subagent clause. Its docstring names the invariant: no deny text depends on `agent_id` (row 19). The key is set inside this file, because `claude/.claude/tests/helpers.py` stays out of the diff and `edit_input` gains no `agent_id` parameter (row 13).

**`claude/.claude/hooks/tests/test_require_architect_consult.py`** and **`test_log_reviewer_round.py`** (modify, both in `claude/.claude/hooks/tests/`). Each new test seeds a plan-review marker holding `_dead_pid()` (`conftest.py:108`):
- Beside `test_live_plan_review_active_marker_allows` (333), add a test with the same at-cap state that asserts `deny` and the marker evicted.
- Beside `test_live_plan_review_active_marker_skips_recording` (281), add a test that asserts the round is recorded in the state file.

**`claude/.claude/hooks/tests/test_marker_script.py`** (modify) — in `test_absent_when_no_marker_exists` (5730), also assert the line contains `evicted by an earlier check`, spelled out. Only this file asserts that text, so it stays inline.

**`code-file-size-exceptions.toml`** (modify) — set the `ceiling` of the rows for `_lib.sh`, `marker.sh`, `test_marker_script.py`, `test_require_ready_for_review.py` and `test_require_respond_pr.py` to the exact counts `claude/.claude/tests/test_code_file_size.py` prints, since each ceiling must equal its file's line count (the file's header, line 3). These files stay under the 1,000-line limit and need no row: `test_lib_markers.py` (607 lines), `test_require_memory_skill.py` (483), `test_require_architect_consult.py` (551), `test_log_reviewer_round.py` (820) and `_lib_sh_helpers.py` (290).

**`docs/hooks.md`** (modify) — after the idle-loss paragraph at 608, add one paragraph and one list, in the same shape the doc will carry.
- The paragraph says what the note does. When the memory-skill, respond-pr or ready-for-review gate's own check evicts this session's marker on a call a live marker would have released, the deny names the eviction. It gives the `marker.sh activate <skill>` command to a run still mid-way, and tells a halted or abandoned run and a dispatched subagent not to re-activate. `require-plan-review.sh` adds no such note, because its exemptions already pass every write the plan-review skill makes.
- The list names the earlier readers whose eviction leaves no note, one reader and its marker scope per item:
  - Any earlier Bash call, for the `require-respond-pr.sh` and `require-ready-for-review.sh` markers.
  - `nudge-handoff-near-context-cap.sh`'s enumeration once the context estimate passes its threshold, for each marker it enumerates.
  - `marker.sh status` or `clear-stale`, for every marker.
- A closing sentence says that after such an eviction, `marker.sh status` reports the marker `absent`.

**`docs/cursor-adapter.md`** (modify) — in the Limitations residual at 325, after its sentence on a gate hook running under the same restriction, add one sentence: if that hook's `rm` also fails, the marker file stays, so the memory-skill, respond-pr and ready-for-review gates repeat the expired-marker note on every deny, where Claude Code prints it once per eviction (row 15).

Projected diff: about 300 lines.

## Verification

Scoped to the diff, using this repo's `CLAUDE.md` Commands:

```bash
scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py
scripts/list-shell-files.sh | xargs -0 scripts/venv-run.sh shellcheck
scripts/venv-run.sh ruff check claude/.claude/ claude-skills/ plugins/ evals/
```

`select-tests.py` names the size check and its exception table at lines 203-208, so the ceiling edits are checked in the scoped run.

No baseline run is needed, because the base's outcome for each new assertion follows from the base's code:
- `test_lib_markers.py` errors at collection on the base. Its module-level `int(_sourced_value(...))` reads the unset status as an empty string and raises `ValueError`.
- The gate-level presence assertions and the new `absent` wording assertion fail on the base, because the base emits no note and prints the old `absent` text.
- The no-marker absence controls and the two caller-verdict tests pass on the base by design, since they pin behavior this change keeps.

The wrapper test at 379 is the one that fails if the constant lands without the `|| return "$?"` change.

Then `/code-review` before committing. No SKILL.md, agent, rule, plugin or `config-keys.psv` file changes, so no further review dispatch applies.

## Out of scope

- **A durable expiry record** for evictions another reader performed first. Weighed and set aside in Approach; `docs/hooks.md` states the remaining gap.
- **The pending change that stops `capture-session-id.sh` reviving idle-expired markers.** A separate change; this plan neither depends on it nor edits that hook.
- **The 60-minute idle window, PID-liveness eviction, refresh on a gate pass, and per-session scoping.** All unchanged; the new idle constant keeps the value 60.
- **`marker-clear-stale.py`.** Its sweep evicts with no deny to annotate.
- **The handoff marker's hard block in `nudge-handoff-near-context-cap.sh`.** It has the same silent-expiry shape, but its touch call runs inside a `bash -c` enumeration that reports only labels on stdout (`:677-693`), so carrying the eviction out needs a new output channel. Its expiry also needs a single tool batch longer than 60 minutes (`:673-675`).
- **`marker.sh`'s usage text for `status`** (`marker.sh:118-120`), which lists no `stale` label and names only dead-PID eviction. Pre-existing, and not needed for this change.
- **The plan-review active bypass releasing non-skill writes.** A live plan-review marker releases every in-repo non-plan write at `require-plan-review.sh:337`, though the gate's exemptions already pass every write the plan-review skill makes (row 5). Pre-existing, and a change to that gate's release rather than to its deny text.
- **The respond-pr active bypass releasing writes `/respond-pr` cannot service.** A live respond-pr marker exits at `require-respond-pr.sh:115`, before every arm, so it also releases the other-repo, unrelated-PR and hand-built `/review-pr` writes that the deny at `:299` says the skill cannot service. Pre-existing, and a change to that gate's release rather than to its deny text.
