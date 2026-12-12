# Explain expired active-bypass markers at the denial

## Context

Goal: when an active-bypass gate denies a call right after evicting this session's own stale marker (idle 60 minutes or more, or its stored PID dead), the agent learns that the marker expired and, at gates where it is safe, how to re-activate it, instead of seeing no trace of a marker it activated.

Ask: "yes i'd like that small separate PR" — typed in reply to the session's offer of a small separate PR making the expired-versus-never-activated case visible, because `marker.sh status` cannot tell those apart once a gate has evicted the entry and the deny message never mentions expiry.

Why now: in one recorded session, an agent activated the memory-skill bypass, then waited more than 60 minutes on an `AskUserQuestion` answer, twice. Each following memory `Edit` was denied. `marker.sh status` then reported `memory-skill: absent` rather than `stale`, because the gate had already deleted the entry while denying. The agent recorded the episode as a bug. The gate behaved as documented: `_lib_active_bypass_marker_live` evicts a marker whose mtime is 60 minutes or older (`claude/.claude/hooks/_lib.sh`, the `find -mmin -60` check). Nothing in the gate's output said so.

Intended outcome: the gate's deny names the expiry when, and only when, that same gate call evicted the session's marker. The memory-skill deny and respond-pr's write and final denies also give the re-activation command. `marker.sh status` derives its `stale` label from the same signal. The allow/deny decision, the 60-minute idle window, PID-liveness eviction, refresh-on-gate-pass, and per-session scoping do not change.

## Approach

Make `_lib_active_bypass_marker_live` return a distinct named status only when it runs its eviction branch on this session's marker, and have the touch wrapper pass that status through instead of flattening it to 1. Three of the four bypass gates capture the status and, on every deny a live marker would have pre-empted, append one shared `_lib.sh` note naming the eviction. At the memory-skill deny and at respond-pr's write and final denies, all at gates tiered `cooperative`, the note goes on to give the skill's `marker.sh activate <label>` command to a run that is still mid-way. It tells a halted or abandoned run, a call outside the skill's own steps, and a dispatched subagent not to re-activate (row 19). Two denies get the eviction sentences alone, with no re-activation command:

- The ready-for-review push deny, whose gate is tiered `irreversible`. The way back to a released push stays the deny's own instruction to run `/ready-for-review`, as on the base (row 26).
- Respond-pr's `awk` failure deny, which refuses every Bash call the gate sees, `marker.sh activate` included, until awk runs again. The way back is the deny's own instruction to ask the user to repair awk (row 30).

`marker.sh status` takes its `stale` label from the same status, and that label names the note's three eviction causes. Its `absent` line stops reading as "never activated".

Scope covers `require-memory-skill.sh`, `require-respond-pr.sh` and `require-ready-for-review.sh`, because each denies with no trace of an evicted marker and the change costs one interpolation per deny site (row 5). `require-plan-review.sh` gets no note, because re-activating its marker at its write deny would release only writes the plan-review skill never makes (rows 5 and 18). One note serves every eviction cause, because the predicate decides eviction in one compound test and no branch of the note depends on which cause fired (row 7). The note is reliable for the observed memory-skill case. It is partial for the other two gates, whose markers an earlier, non-denying check often evicts first (row 9). `docs/hooks.md` states that limit.

Alternatives set aside:

- **A durable expiry record**, a sibling file the predicate writes on eviction and the deny and `marker.sh status` read. It is the only design that also explains an eviction another reader performed first. It adds on-disk state with its own lifecycle (`activate` and `deactivate` clearing it, `clear-stale` sweeping it) and a write inside a predicate that today only reads and evicts. Its note would also repeat on every later deny for the rest of the session, prompting re-activation long after the expiry. That is not the small PR the engineer asked for (row 14).
- **An unconditional note on every deny**, such as "if you activated the skill earlier, its marker may have expired". It shows the re-activation command to sessions that never ran the skill, which invites releasing the gate without it.
- **Keeping idle-expired markers on disk** so the deny can see them. It changes eviction, which this plan holds fixed, and leaves an expired file for anything that touches it to revive.
- **A global flag, or a per-gate existence pre-check**, in place of the status (row 1).
- **Re-activation at the ready-for-review push deny on the agent's own judgment** that its run is mid-way, the design row 22 accepted. It lets a halted run re-arm a push release at an `irreversible`-tier gate, and the engineer judged that too risky (row 24).
- **A deterministic `marker.sh resume ready-for-review`** that re-arms the push release only when the cumulative-review marker matches the current diff. It answers row 24 only under the conditions the Out-of-scope entry records. It also adds a gate-releasing `marker.sh` subcommand that needs its own threat-model tier review. It therefore follows in a later PR (rows 25 and 31, Out of scope).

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
2. The predicate's only removal is `rm -f` then `return 1` at `_lib.sh:3502-3503`, reached for a non-numeric or dead PID, a capped-out `cat` or `find`, or an mtime 60 minutes or older. Its other non-live returns remove nothing: arity (3474), session id (3476), config dir (3484) and no file (3486). This plan runs that `rm -f` through `_lib_capped`, as the `cat` and `find` already run, with its stdout and stderr sent to `/dev/null` and `|| true` after it (row 28). Wherever `timeout(1)` or `gtimeout(1)` is on PATH, a stalled filesystem then holds a gate at the eviction only as long as `_lib_capped_for`'s Bound bullets allow, which leave an `rm` blocked in uninterruptible kernel I/O unbounded. Its stdout goes to `/dev/null` because a nested capped call holding a captured pipe keeps a `$(...)` caller waiting (`_lib.sh:80-84`). Under a capped `$(...)`, such as `nudge-handoff-near-context-cap.sh:677-693`'s enumeration, an `rm` that outlives its own cap therefore holds no pipe, and the enclosing cap still bounds that caller. The evicted status follows the `rm` unconditionally. The new status therefore means "this call found this session's marker and ran its eviction branch". It does not mean the file is gone, because the `rm` runs with its output discarded, may be capped out, and nothing checks its status (row 15). Two consequences follow:
   - A stall can make the expiry temporary. When the capped `cat` and the capped `rm` both time out, the predicate returns the evicted status and the file stays. If the filesystem recovers inside the idle window, the next check reads the session's live PID and an in-window mtime and returns 0. The gate then releases again with no re-activation, a retried push at `require-ready-for-review.sh:353` as staged included. That release is bounded to the grant the live marker already held, because every check re-tests PID liveness and the idle window. It involves no `activate`, so it is not row 31's residual.
   - Text A therefore says the marker "was treated as expired on this check", not that it was evicted, so it stays true when the file remains and when a stalled marker later reads live again.

   `anchors: row1` `[verified: claude/.claude/hooks/_lib.sh:3466-3504; claude/.claude/hooks/_lib.sh:50-62, 69-86, and 3506 and 3516-3517 as staged; claude/.claude/hooks/nudge-handoff-near-context-cap.sh:677-693; claude/.claude/hooks/require-ready-for-review.sh:353 as staged]`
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
7. One note covers every eviction cause. The predicate decides eviction in one compound test (`_lib.sh:3498-3499`), and no branch of the note depends on which cause fired. The note names all three causes: the idle window, a failed liveness probe, and a timed-out read, which it says usually means a stalled filesystem. `anchors: row1` `[verified: claude/.claude/hooks/_lib.sh:3493-3503]`
8. The note grants no capability a session lacks today:
   - The command it names, at the memory-skill deny and respond-pr's write and final denies only (rows 26 and 30), is each skill's own step-0 activation (`ai-instruction-and-memory-files/SKILL.md:17`, `respond-pr/SKILL.md:14`).
   - `respond-pr/SKILL.md:18` already prescribes recreating a lost marker mid-run, in its own Bash call before the next `gh` command.
   - G1's gate still decides who may run it.

   The note reaches only a call whose own check evicted this session's marker, so a session that never activated the skill never sees it. That call can come from a dispatched subagent, because a subagent's calls carry the parent's `session_id` (`docs/hooks.md:604`), and G1 lets `general-purpose` run `activate`. Row 19's subagent clause addresses that audience. `anchors: row6` `[verified: the cited SKILL.md lines under claude-skills/skills/; docs/hooks.md:604]`
9. The note appears only when the denying gate's own check did the evicting. The earlier evicting readers differ by gate:
   - `require-memory-skill.sh`, the observed case: its marker's other evicting readers are `marker.sh status`, `clear-stale`, and `nudge-handoff-near-context-cap.sh`'s enumeration, which runs only once the context estimate passes its threshold (`:601-603`, `:622-624`). The gate's own check is therefore normally the first after an expiry.
   - `require-respond-pr.sh:115` and `require-ready-for-review.sh:225` check the marker on every Bash call before their command filters, so the first Bash call after an expiry evicts it. The note appears only when that call is the gated one.

   `anchors: root` `[verified: the cited lines under claude/.claude/hooks/]`
10. Taking `stale` from the status keeps `marker.sh status`'s three labels on the same inputs:
    - Today `stale` means the file existed before the predicate call and the predicate returned nonzero.
    - That matches the predicate reaching its eviction branch (row 2), except in two cases: row 11's concurrent-removal race and an invalid session id.
    - An invalid session id now reads `absent`, because the predicate returns at 3476 and evicts nothing.
    - Row 11's races still read `stale`, because the predicate still reaches its `rm -f`.
    - The `stale` line fires on exactly the status the note explains, so it names the note's three causes (row 7). The base line names only a dead PID or an idle timeout, so a stalled read would read as a cause re-activation cures. The new line leads with "eviction attempted", because the eviction branch's `rm` is not verified (row 2). It words the liveness cause as "a failed liveness probe of its recorded PID", not "dead PID", because under G2's sandbox a live process can fail the probe.

    `test_marker_script.py:5679-5734` already pins `live`, `stale` for both causes, and `absent` for all five labels. It asserts only the label prefix of `absent`. This plan adds assertions on the `stale` line's qualifier and cause wording (Critical files). `anchors: row1` `[verified: claude/.claude/scripts/marker.sh:327-339, and 333 as staged; claude/.claude/hooks/tests/test_marker_script.py:5679-5734]`
11. The predicate returns the evicted status whenever it reaches `rm -f`, including in two races where no eviction cause the note names holds:
    - A concurrent `deactivate` or `clear-stale` removed the file between the `[ -f ]` test (3486) and the `cat` (3493).
    - The check landed between `marker.sh activate`'s truncating redirect and its `printf` write (`marker.sh:877` as staged), so it read an empty PID. Its `rm` then also removes the marker that `activate` is writing, as the base predicate already does for a non-numeric PID (row 2).

    The note then misattributes one deny, and the one-line comment above the `rm` says so. Accepted, because:
    - The first window spans two subprocess calls.
    - The second window spans one redirect and one builtin.
    - The cost is one advisory sentence.

    `marker.sh`'s `existed_before` check has the first window on the base. `anchors: row1` `[verified: claude/.claude/hooks/_lib.sh:3486-3503, and 3515 as staged; claude/.claude/scripts/marker.sh:330-335, and 877 as staged]`
12. `_LIB_ACTIVE_BYPASS_MARKER_IDLE_MINUTES=60` feeds the predicate's `find -mmin` test, the note, and the memory-skill deny's lifetime sentence (row 28), so neither stated window can drift from the one enforced. The value does not change. No test pins the `-mmin -60` source text. The hint test and the memory-skill lifetime test pin the rendered window by asserting `<N> minutes`. N comes from one test constant in `_lib_sh_helpers.py` that spells out 60. Every test that builds an idle offset in seconds takes it from the same constant. The constant is shared because several test files must keep it equal (`test-conventions/SKILL.md` § "6. Test data"). `anchors: row6` `[verified: claude/.claude/hooks/_lib.sh:3494-3499; claude/.claude/hooks/require-memory-skill.sh:147 as staged; Grep for "mmin" over claude/.claude test files]`
13. Tests read the status value through `helpers._sourced_value`, as `test_lib_command_words.py:62` does, because the status never leaves the hook process. The note leaves the hook process inside deny JSON, and several test files assert its fixed text. Its lead and three of its clauses (the re-activate condition, the abandoned-run clause and the subagent clause) are therefore spelled out once, per CLAUDE.md's "Single source of truth" bullet. They live in `claude/.claude/hooks/tests/_lib_sh_helpers.py`, not `claude/.claude/tests/helpers.py`:
    - Every consumer is under `claude/.claude/hooks/tests/`, and `helpers.py`'s own exception row puts a one-tree helper in that tree's local module (`code-file-size-exceptions.toml:491`).
    - `helpers.py` is a `GLOBAL_TRIGGER_PATHS` file, so editing it widens every `select-tests.py` run to the full suite (`select-tests.py:621-625`).

    No test spells out the note's `activate` command where it asserts the command is present:
    - Each gate test that asserts it takes it from its skill's step-0 `HOOK_TEST_FIXTURE` block through `extract_skill_command` (`claude/.claude/tests/helpers.py:148`), which `_lib.sh` never reads. The tests therefore check row 8's claim that the note names each skill's own step-0 command.
    - The ready-for-review push-deny test and respond-pr's `awk`-deny test assert the command's absence instead, spelled out (rows 26 and 30).
    - `test_lib_markers.py` asserts no skill's step-0 command, only `activate <label>` built from its label. A SKILL.md read there would add a hooks-tests reader missing from `_KNOWN_CROSS_DOMAIN_READS`, whose comment calls its hooks-tests entries complete (`test_select_tests.py:2694-2695`).

    No assertion in `test_lib_markers.py` depends on a status of 1. Its boolean helpers at 191-206 and 335-350 test `== 0`, and its capped-hang tests at 489 and 539 test `!= 0`. The Step 3 exploration found no such assertion elsewhere. `anchors: row1` `[verified: claude/.claude/hooks/tests/test_lib_command_words.py:62; claude/.claude/hooks/tests/test_lib_markers.py:191-206, 335-350, 489, 539; claude/.claude/hooks/tests/_lib_sh_helpers.py:1; code-file-size-exceptions.toml:488-491; claude/.claude/tests/helpers.py:148-172; claude/.claude/scripts/tests/test_select_tests.py:2694-2706; the step-0 fixture blocks at ai-instruction-and-memory-files/SKILL.md:15-18, respond-pr/SKILL.md:12-15, ready-for-review/SKILL.md:32-35]`
14. The deliverable is a small, separate PR. `anchors: root` `[engineer-verified: "yes i'd like that small separate PR"]`
15. Under G2's sandbox the note fires whenever the predicate evicts, as it does on Claude Code. Its "liveness probe … failed" clause stays true there. If a gate hook runs under that restriction, its next check evicts any marker `activate` writes, so the re-activation the full note offers (row 19) cannot stick and each retry evicts again. The skill's own step-0 activation already loops the same way after the plain deny, so that loop adds no divergence the plain deny lacks. The recurrence does:
    - If that hook's `rm` also fails, which `docs/cursor-adapter.md:325` infers as the reason the file survived, the marker stays on disk and every later check returns the evicted status (row 2).
    - The note then repeats on every deny from that gate that carries it, for the rest of the session, with no re-activation. For the respond-pr gate that is every gated Bash deny. For the ready-for-review gate it is the push deny alone (rows 5 and 26).
    - On Claude Code the capped `rm` normally succeeds, so the note appears at most once per eviction. The note repeats there only while the eviction's capped `rm` fails, as when a stalled filesystem keeps it from completing (row 2).

    That deny-text difference is noted beside the `:325` residual, because the doc's Parity section lists every known difference (`:97`). Whether a gate hook runs under that restriction, and whether its `rm` fails there, is unobserved. `anchors: row7` `[verified: docs/cursor-adapter.md:97-99, 324-325; claude/.claude/hooks/_lib.sh:3502-3503, and 3516-3517 as staged]`
16. The eviction hint in `require-respond-pr.sh`, `require-ready-for-review.sh` and `require-plan-review.sh` stays in this plan's scope. `anchors: root` `[engineer-verified: "Keep all four gates (Recommended)"]`
17. `_LIB_ACTIVE_BYPASS_MARKER_IDLE_MINUTES` replacing the literal 60 in the predicate's `find -mmin` check stays in this plan's scope. `anchors: root` `[engineer-verified: "Keep the constant (Recommended)"]`
18. The eviction note in `require-plan-review.sh` is dropped from this plan's scope, superseding row 16 for that gate. `anchors: root` `[engineer-verified: "Makes sense to drop it at plan review. What does the architect think?"]`
19. Mechanism: at the memory-skill deny and respond-pr's denies at `:299` and `:354`, all at gates tiered `cooperative`, the note gives the re-activation command only to a run still mid-way whose own step this call is. The note names three audiences that must not re-activate:
    - A run that halted on a failure or was abandoned. The idle eviction exists to end such a run (`docs/hooks.md:598`), so the note sends it to the deny's own instructions. Those name the skill to run at every site that takes this row's text. `require-ready-for-review.sh:360` gives a live abandoned marker `marker.sh deactivate` as its remedy. The note does not, because the eviction branch has already attempted the marker's removal (row 2).
    - A call that is not one of the skill's steps. At `require-respond-pr.sh:299`, the deny says `/respond-pr` cannot service a write to another repo or an unrelated PR, and to "Stop and ask the user how they want to proceed." The note defers to that text instead of contradicting it.
    - A dispatched subagent, which cannot see whether the parent's skill run is still in progress. It reports the denial to its caller instead of re-activating the marker or running the skill itself. The deny's own instructions name the skill to run, and running it would activate the session-shared marker at its step 0 and deactivate it at its last step. The clause therefore says it overrides the deny's own instructions, as `require-ready-for-review.sh:360` already overrides that deny's earlier guidance for a subagent.

    Two alternatives for the subagent case fail:
    - A command-free variant keyed on `AGENT_ID` would be inert under the Cursor shim, which does not forward `agent_id` (`_cursor_gate_matrix_helpers.py:478-479`). The deny would then differ between platforms, against `.claude/rules/cursor-adapter-parity.md`.
    - Withholding the note when `AGENT_ID` is set is inert there too. It also hides the expiry from the parent, the one party that can tell whether to re-activate.

    The ready-for-review push deny (row 26) and respond-pr's `awk` failure deny at 150 (row 30) take none of this row's text.

    `anchors: row6` `[verified: docs/hooks.md:598; claude/.claude/hooks/require-memory-skill.sh:3, and 147 as staged; claude-skills/skills/ai-instruction-and-memory-files/SKILL.md:17, 193; claude-skills/skills/respond-pr/SKILL.md:14, 100; claude/.claude/hooks/require-respond-pr.sh:3; claude/.claude/hooks/require-ready-for-review.sh:360; claude/.claude/hooks/require-respond-pr.sh:299; claude/.claude/hooks/tests/_cursor_gate_matrix_helpers.py:478-479; claude/.claude/hooks/_lib.sh:522-523]`
20. Tests pinning that `require-plan-review.sh`'s ExitPlanMode guard skips the active-bypass marker check are dropped from this plan's scope, because the plan no longer edits that gate (row 18). `anchors: root` `[engineer-verified: "Drop the tests (Recommended)"]`
21. Dropping the eviction note from `require-plan-review.sh` (row 18) is final. `anchors: root` `[engineer-verified: "Yes, drop is final (Recommended)"]`
22. Superseded by row 26, which gives the push deny no re-activation path. The note's own-steps condition names no repository, and no marker path carries a repo hash (`_lib.sh:3454-3456`). A `/ready-for-review` run mid-way in one repo can therefore read a push in another repo as one of its steps at the push deny (`require-ready-for-review.sh:426`), re-activate, and have `:351` release that push. Accepted as a residual: a live marker already releases the same cross-repo push (`docs/hooks.md:610`), so re-activation restores the pre-expiry exposure and opens no new release (row 8). A repo-or-PR clause in the note was set aside, because a push in another repo is already not one of the run's own steps, and a live marker leaves that same judgment to the agent with no text at all. `anchors: row19` `[verified: claude/.claude/hooks/_lib.sh:3454-3456; docs/hooks.md:600, 610]`
23. The design ships unchanged under row 15's Cursor gap, where a sandboxed gate hook whose `rm` fails repeats the note on every deny. That gap is documented in `docs/cursor-adapter.md`'s Limitations residual. `anchors: root` `[engineer-verified: "Ship and document it (Recommended)"]`
24. Re-activation at the ready-for-review push deny must not rest on the agent's own judgment, and the engineer wants a deterministic, ideally script-based, check there instead. `anchors: root` `[engineer-verified: "just relying on model judgment to reactivate seems too risky. There should be a deterministic (ideally script-based) check here."]`
25. This PR handles the ready-for-review push gate with the stopgap row 26 specifies, and `marker.sh resume` follows in a later PR. `anchors: root` `[engineer-verified: "Stopgap now, resume later (Recommended)"]`
26. Mechanism: the ready-for-review push deny appends `_lib_active_bypass_marker_eviction_note`, which prints the eviction sentences alone, with no re-activation clause or command:
    - The gate is tiered `cooperative, untrusted-input, irreversible`, because a bypass pushes to a shared remote. The memory-skill and respond-pr gates are tiered `cooperative`.
    - The deny's own text already says to run `/ready-for-review`. The skill's step 0 re-activates the marker. Its first push comes at step 1, when a behind branch invokes `/git-feature-branch-sync`, whose solo-branch recipe force-pushes. Its other push comes at step 6, which the run reaches after every fix loop. The way back to a released push is therefore the base's, and naming the eviction does not change it. `marker.sh activate ready-for-review` stays pre-approved and checks no skill state. Row 31 defers that residual to the follow-up PR.
    - The eviction sentences still go on this deny, so the agent learns why a marker it activated no longer releases the push. Row 16 keeps the eviction hint at this gate.

    This supersedes row 22 and narrows row 19 to the memory-skill and respond-pr gates, where row 30 narrows it further.

    Two alternatives fail:
    - Dropping the note from this deny hides the expiry that the plan's goal asks the deny to name, against row 16.
    - One helper switched between the two texts by a third argument adds a mode flag to a deny-path helper. With two helpers, the full one printing the eviction note and then its re-activation text, each call site's text is fixed by the function it names.

    `anchors: row24` `[verified: claude/.claude/hooks/require-ready-for-review.sh:3, 426; claude/.claude/hooks/require-memory-skill.sh:3; claude/.claude/hooks/require-respond-pr.sh:3; docs/hooks.md:87; claude-skills/skills/ready-for-review/SKILL.md:30-37, 56; claude-skills/skills/git-feature-branch-sync/SKILL.md:153; claude/.claude/settings.json:12]`
27. This plan goes ahead at its `Projected diff:` without a split. `anchors: root` `[engineer-verified: "Proceed anyway"]`
28. The four code-review round-2 additions stay in this plan's scope: the memory-skill deny's lifetime sentence, the respond-pr awk-failure deny's repair-awk instruction, the capped eviction `rm`, and the shared dead-PID marker test helper. `anchors: root` `[engineer-verified: "Keep all four (Recommended)"]`
29. Respond-pr's `awk` failure deny takes the eviction-only note, naming the expiry with no re-activation command, as the ready-for-review push deny does. `anchors: root` `[engineer-verified: "Eviction-only note (Recommended)"]`
30. Mechanism: respond-pr's `awk` failure deny (`require-respond-pr.sh:150` on the base) appends `_lib_active_bypass_marker_eviction_note`, row 26's helper, never `_lib_active_bypass_marker_evicted_hint`:
    - The gate exits before its `awk` flatten only for a non-Bash tool or a live marker. A failed flatten therefore denies `marker.sh activate respond-pr` itself, so the full note would name a command this same deny refuses.
    - The sentence row 28 adds to this deny already says the activate command is denied here until awk runs again, and tells the agent to ask the user to repair awk in a separate terminal. That instruction is this deny's way back.
    - The eviction sentences still go on, so the agent learns why a marker it activated no longer releases its calls (row 16).

    The memory-skill deny and respond-pr's denies at `:299` and `:354` keep the full note.

    Two alternatives fail, as at row 26:
    - The full note contradicts the deny's own text, naming as the way back a command the deny says it refuses.
    - Dropping the note hides the expiry the plan's goal asks the deny to name, against row 16.

    `anchors: row29` `[verified: claude/.claude/hooks/require-respond-pr.sh:106-119, 149-152 as staged; claude-skills/skills/respond-pr/SKILL.md:12-15]`
31. Further hardening at the ready-for-review push deny, against the residual that `marker.sh activate ready-for-review` stays pre-approved and unchecked, is deferred to the follow-up PR. `anchors: root` `[engineer-verified: "Please defer to the follow up PR."; "Hardening not gardening"]`
32. The `marker.sh status` `stale` label wording stays in this plan's scope. `anchors: root` `[engineer-verified: "Stale label wording"]`
33. The hint's subagent-clause override stays in this plan's scope. `anchors: root` `[engineer-verified: "Subagent override"]`
34. Discarding the stdout of the eviction `rm` and the wrapper's `touch -c` stays in this plan's scope. `anchors: root` `[engineer-verified: "Discard rm/touch output"]`
35. Deleting the `docs/handoff-nudge.md:201` bullet stays in this plan's scope. `anchors: root` `[engineer-verified: "Delete the bullet (Recommended)"]`
36. The architect's `docs/hooks.md` trims stay in this plan's scope. `anchors: root` `[engineer-verified: "Apply the trims (Recommended)"]`
37. This plan goes ahead at its updated `Projected diff:` without a split. `anchors: root` `[engineer-verified: "Still proceed (Recommended)"]`

## Critical files

Single `code-writer` dispatch: `_lib.sh`'s status and helpers are the input to every other file, and splitting would restate the same background in each prompt.

**`claude/.claude/hooks/_lib.sh`** (modify)
- Above the `_lib_active_bypass_marker_live` docstring (3441), add `_LIB_ACTIVE_BYPASS_MARKER_EVICTED_STATUS=2` and `_LIB_ACTIVE_BYPASS_MARKER_IDLE_MINUTES=60`. The idle constant takes a one-line comment. The status takes a two-line comment, one fact per line (row 2):
  - It is returned only when the call found this session's marker not live and ran its eviction branch, unlike 1, which means no marker or no buildable path.
  - That branch attempts removal without verifying it, so the marker file can remain after this status.

  Keep both plain assignments, not `${…:=…}` defaults, so the environment cannot change them.
- In the predicate:
  - Replace the `rm -f` at 3502 with `_lib_capped rm -f "$marker" >/dev/null 2>&1 || true`, then return `"$_LIB_ACTIVE_BYPASS_MARKER_EVICTED_STATUS"` unconditionally (row 2).
  - Above that `rm`, add a one-line comment: a check landing between `marker.sh activate`'s truncate and write, or after a concurrent `deactivate` or `clear-stale` removed the file once `[ -f ]` passed, also takes this branch, so the evicted status can misname its cause (row 11).
  - Above that `rm`, add a second one-line comment: its stdout goes to `/dev/null` so it holds no captured pipe of a capped `$(...)` caller, per `_lib_capped_for`'s Bound bullets (row 2).
  - Use `-mmin "-$_LIB_ACTIVE_BYPASS_MARKER_IDLE_MINUTES"` at 3499.
- In the predicate's docstring:
  - Rewrite the first bullet (3442-3445) to name the three outcomes: 0 live, the evicted status, 1 otherwise. It names the marker's root as the directory `_lib_config_dir` resolves, not `$HOME/.claude`, because the predicate builds the path from `_lib_config_dir`. It also says the eviction branch's `rm` is attempted, not verified, so the marker file can remain after the evicted status (row 2).
  - Rewrite the capped-read bullet (3446-3448) to state three facts:
    - The `cat`, `find` and `rm` each run through `_lib_capped`, capped at 5 seconds wherever `timeout(1)` or `gtimeout(1)` is on PATH.
    - A capped-out read evicts as a dead PID or an aged-out mtime does.
    - The `[ -f ]` builtin cannot be capped, so a stall there still hangs the caller.
  - In the liveness bullet (3451-3453), "a 1 withholds" becomes "any nonzero status withholds".
- In the wrapper:
  - Replace `|| return 1` at 3526 with `|| return "$?"`.
  - Make its first docstring bullet (3507) say it returns the same status as the predicate.
  - Send its capped `touch -c` call's stdout to `/dev/null` as well as its stderr, `>/dev/null 2>&1`, for row 2's reason, because `nudge-handoff-near-context-cap.sh:688` calls the wrapper inside that same capped `$(...)`. Add the same one-line stdout comment as at the `rm`.
- Add two helpers after the wrapper (rows 19, 26 and 30). Both share one contract:
  - Each prints only when it gets exactly two arguments and STATUS equals the evicted status.
  - Otherwise it prints nothing and returns 0.
  - LABEL is the second argument, and N is the idle constant.
  - The backticks are literal text, never a command substitution.

  The two helpers:
  - `_lib_active_bypass_marker_eviction_note STATUS LABEL` prints text A below with a leading space. Its docstring gives one line for what it prints and when, and one line saying it is deny-path only and names no re-activation path.
  - `_lib_active_bypass_marker_evicted_hint STATUS LABEL` calls `_lib_active_bypass_marker_eviction_note "$1" "$2"`, then prints text B below with a leading space. Its docstring gives one line saying it prints the eviction note followed by who may re-activate LABEL's marker, and one line saying it is deny-path only.

  Text A says the marker "was treated as expired", not that it was evicted, because the eviction's `rm` is not verified and a stalled marker can read live again (row 2).

  Text A:

  > This session's LABEL active-bypass marker was treated as expired on this check: it had been idle for about N minutes or longer, a liveness probe of the process it recorded failed, or a read of the marker timed out. A timed-out read usually means the filesystem holding the marker has stalled.

  Text B:

  > In that case, re-activating the marker does not help until that filesystem responds again. If the skill that activated it is still mid-run and this call is one of that skill's own steps, re-run `~/.claude/scripts/marker.sh activate LABEL`, then retry. If that run halted on a failure or was abandoned, or this call is not one of its steps, do not re-activate the marker: follow this deny's own instructions. A dispatched subagent cannot tell whether that skill is still mid-run, so it must report this denial to its caller instead of re-activating the marker or running the skill itself, and that rule overrides this deny's own instructions.

- Reuse: `_lib_stray_marker_hint` (3591-3610) for the helpers' shape.

**`claude/.claude/hooks/require-memory-skill.sh`** (modify)
- Replace the `if` at 141-143 with the bare call, `ACTIVE_MARKER_STATUS=$?`, and `if [ "$ACTIVE_MARKER_STATUS" -eq 0 ]; then exit 0; fi`, keeping the comment at 136-140.
- In the deny string at 145, replace its last sentence, which promises that all memory writes in the session pass through, with the lifetime sentence below, so the appended note does not contradict it (row 28). Its idle figure is `$_LIB_ACTIVE_BYPASS_MARKER_IDLE_MINUTES` (row 12).

  > The skill's Step 0 activates a bypass marker that lets memory writes through until the skill's final step deactivates it, or until it sits idle for about N minutes.

- Append `$(_lib_active_bypass_marker_evicted_hint "$ACTIVE_MARKER_STATUS" memory-skill)` to that deny string.

**`claude/.claude/hooks/require-respond-pr.sh`** (modify)
- The same capture at 115-117.
- Append `$(_lib_active_bypass_marker_evicted_hint "$ACTIVE_MARKER_STATUS" respond-pr)` to the deny strings at 299 and 354.
- Above each of those two denies, put a one-line comment: the full hint suits this gate's `cooperative` tier, and a tier adding `untrusted-input` or `irreversible` moves the deny to `_lib_active_bypass_marker_eviction_note` (row 26).
- At the `awk` failure deny at 150, add the sentence below to the deny's own text (row 28), then append `$(_lib_active_bypass_marker_eviction_note "$ACTIVE_MARKER_STATUS" respond-pr)`, never the evicted hint (row 30). Put a one-line comment above the deny: the note gives no re-activation path here, because this deny also refuses `marker.sh activate`.

  > Every Bash call this gate sees, `~/.claude/scripts/marker.sh activate` included, denies here until awk runs again: ask the user to repair awk in a separate terminal (see docs/hooks.md § "Gate deadlock recovery" in the claude-config repository).

**`claude/.claude/hooks/require-ready-for-review.sh`** (modify)
- Keep the `ACTIVE_MARKER_LIVE=false` default at 224, which `set -u` (173) needs at `:351` on a no-marker push.
- At 225-227, replace the `if` with the bare call, capture its status in `ACTIVE_MARKER_STATUS` on the next line, and set `ACTIVE_MARKER_LIVE=true` when it is 0.
- Append `$(_lib_active_bypass_marker_eviction_note "$ACTIVE_MARKER_STATUS" ready-for-review)` to the push deny at 426 only, never `_lib_active_bypass_marker_evicted_hint` (row 26).
- Put two one-line comments above that deny. One says a live marker releases nothing else here. The other says the note gives no re-activation path, because this gate is tiered `irreversible`.

**`claude/.claude/scripts/marker.sh`** (modify), in `_status_report_active_bypass` (318-339):
- Call the predicate once and capture its status.
- Print `live` on 0, `stale` on the evicted status, and `absent` otherwise.
- Drop `marker_path` and `existed_before`.
- Change the `stale` text to `stale (eviction attempted: a failed liveness probe of its recorded PID, idle timeout, or a timed-out read of the marker)` (row 10).
- Change the `absent` text to `absent (no bypass marker for this session: never activated, deactivated, or evicted by an earlier check)`.
- In the docstring (318-326), replace the existence-capture rationale with two lines, one fact each (row 2):
  - `stale` comes from the predicate's evicted status, so it shows only when this call found the marker not live and ran the eviction branch.
  - That branch attempts the marker's removal without verifying it, so the file can remain after a `stale` line.
- Keep the docstring's status-only-read sentence.

**`claude/.claude/hooks/tests/_lib_sh_helpers.py`** (modify) — add four constants, each spelled out rather than read from `_lib.sh`. The lead is in text A, which every noted deny carries. The other three are in text B, which only the memory-skill deny and respond-pr's denies at 299 and 354 carry. The constants' comment says which text holds each constant and which denies carry it. The four constants:
- `ACTIVE_BYPASS_MARKER_EVICTED_NOTE_LEAD = "active-bypass marker was treated as expired on this check"`
- `ACTIVE_BYPASS_MARKER_REACTIVATE_CONDITION = "If the skill that activated it is still mid-run and this call is one of that skill's own steps, re-run "`
- `ACTIVE_BYPASS_MARKER_ABANDONED_RUN_CLAUSE = "If that run halted on a failure or was abandoned, or this call is not one of its steps, do not re-activate the marker: follow this deny's own instructions"`
- `ACTIVE_BYPASS_MARKER_SUBAGENT_CLAUSE = "must report this denial to its caller instead of re-activating the marker or running the skill itself, and that rule overrides this deny's own instructions"`

The re-activate condition and the abandoned-run clause each hold row 19's audience conditions together with their consequence, so dropping a condition from the note fails a test.

Also add `ACTIVE_BYPASS_MARKER_IDLE_MINUTES = 60`, spelled out rather than read from `_lib.sh`, under a one-line comment saying the deny text renders it as `<N> minutes`. The hint test in `test_lib_markers.py` and the lifetime test in `test_require_memory_skill.py` build their `<N> minutes` text from it. Every test that builds an idle offset in seconds builds it from this constant too, as `ACTIVE_BYPASS_MARKER_IDLE_MINUTES * 60` plus or minus a margin (row 12).

Also add `write_dead_pid_active_bypass_marker(home: Path, marker_dir_name: str, session_id: str) -> Path` (row 28):
- It creates `<home>/.claude/<marker_dir_name>/`, writes the literal `99999999` to `<session_id>` there, and returns the marker path.
- Every new or switched dead-PID marker test in the three gate test files, `test_lib_markers.py`'s rm-hang test, and the architect-consult and log-reviewer-round test files below seeds through it, so the seeding steps live once, per CLAUDE.md's "Single source of truth" bullet.
- It writes a literal rather than calling `conftest.py`'s `_dead_pid()` (`:108`), because scripts tests import this module (`claude/.claude/scripts/tests/test_diff_size_ack.py`, for one) and would then load the hooks conftest.
- It carries two one-line comments. One says the value lies above Linux's and macOS's PID ceilings, so no live process can hold it. The other says why it is a literal rather than a `_dead_pid()` call.

**`claude/.claude/hooks/tests/test_lib_markers.py`** (modify)
- Extract `_marker_function_status(function_name, home, session_id) -> int` from the helpers at 191-206 and 335-350, and have both boolean helpers delegate to it. Read `_EVICTED_STATUS = int(_sourced_value("_LIB_ACTIVE_BYPASS_MARKER_EVICTED_STATUS"))` at module level.
- In `test_active_bypass_marker_live_evicts_orphan` (238, all four cases), the expired-side boundary test (599, renamed below), and `test_active_bypass_marker_live_and_touch_evicts_idle_expired_live_pid` (379), replace the boolean call with one `_marker_function_status` call. Assert its result equals `_EVICTED_STATUS`, and keep the check that the marker is gone. A second call would find no marker and return 1. The last test is the regression test for the wrapper's flattening.
- Assert the status is neither 0 nor `_EVICTED_STATUS` in `test_active_bypass_marker_live_false_when_no_marker` (224) and `test_active_bypass_marker_live_and_touch_false_when_no_marker` (396).
- Build every idle offset from the shared idle constant, never a seconds literal (row 12):
  - The just-expired offsets at 401 and 638 as staged become `ACTIVE_BYPASS_MARKER_IDLE_MINUTES * 60 + 100`.
  - The boundary offsets at 652 and 663 as staged become `ACTIVE_BYPASS_MARKER_IDLE_MINUTES * 60 - 1` and `ACTIVE_BYPASS_MARKER_IDLE_MINUTES * 60 + 1`.
  - Rename the two boundary tests, `test_active_bypass_marker_live_at_3599_seconds_still_live` and `test_active_bypass_marker_live_at_3601_seconds_already_expired`, so each name states its offset relative to the idle window rather than in seconds, such as `test_active_bypass_marker_live_one_second_inside_idle_window_still_live`.
- Keep the staged rm-hang test, `test_active_bypass_marker_live_rm_hang_capped_returns_evicted_status` (563 as staged), marked `timing` (row 2):
  - An `rm` PATH stub sleeps past the 5-second cap under `assert_cap_engaged`, then would exec the real `rm`.
  - The test asserts the evicted status, which pins the capped `rm`.
  - It asserts the marker remains, which pins that the evicted status does not mean the file is gone.
- Add one test, with no timing mark, that the eviction `rm` and the wrapper's `touch -c` send no stdout to their caller (row 2):
  - It reuses the rm-hang test's PATH-stub technique. The `rm` and `touch` stubs each print a sentinel to stdout, append a line to a call log, and then exec the real command.
  - The predicate on a dead-PID marker and the wrapper on a live marker must each produce stdout without the sentinel.
  - It asserts each stub's call log exists, so a stub the PATH never reached cannot pass it.
  - Neither function prints to stdout itself, so the check holds on the uncapped fallback too.
- Add tests for both helpers, importing the shared constants from `_lib_sh_helpers.py`. Run each through `_run_lib_call` with `env={"HOME": str(tmp_path), "PATH": os.environ["PATH"]}`, the env shape of the predicate helper at 191-206, so a backtick slip that makes the command a substitution finds no `marker.sh` to run. Each test that pins the label asserts `f"{label} {ACTIVE_BYPASS_MARKER_EVICTED_NOTE_LEAD}"`, so the note's fixed text is spelled out only in the shared constant.
  - `_lib_active_bypass_marker_evicted_hint` with the evicted status and label `memory-skill` prints text containing the lead composed with its label, `<N> minutes` built from the shared idle constant, the re-activate condition, the abandoned-run clause and the subagent clause. It asserts `activate memory-skill`, built from its label, but not the skill's step-0 command (row 13).
  - `_lib_active_bypass_marker_eviction_note` with the evicted status and label `ready-for-review` prints text containing the lead composed with its label and `<N> minutes` built from the shared idle constant. It contains none of the re-activate condition, the abandoned-run clause, the subagent clause, or `activate ready-for-review` built from its label (row 26).
  - The boundary between the two texts is pinned on both sides. The hint test asserts `a read of the marker timed out` and `re-activating the marker does not help until that filesystem responds again`, each spelled out. The note test asserts the first and that no `re-activat` text appears. Neither clause can then move between text A and text B unnoticed.
  - For the evicted status and one label, the evicted hint's non-empty output starts with the eviction note's non-empty output and is longer, so text A cannot drift between the two helpers.
  - For each helper, statuses 0 and 1 print nothing, and a one-argument call prints nothing and returns 0. Status 0 is a live marker, so a guard rewritten as `!= 1` fails the test.

**`claude/.claude/hooks/tests/test_require_memory_skill.py`**, **`test_require_respond_pr.py`** and **`test_require_ready_for_review.py`** (modify, all in `claude/.claude/hooks/tests/`). Each imports the shared constants and `write_dead_pid_active_bypass_marker` with `from ._lib_sh_helpers import …`. Where a bullet below asserts "the skill's command", the reason must contain `extract_skill_command(<skill constant>, <fixture id>)`, using each file's existing skill constant (row 13): `AI_MEMORY_SKILL` with `activate-gate`, and `RESPOND_PR_SKILL` with `enable-bypass`.
- Switch each file's dead-PID evicts-and-denies test (memory-skill 397, respond-pr 436, ready-for-review 769) to `run_hook_reason` (`claude/.claude/tests/helpers.py:704`), seeding its marker with `write_dead_pid_active_bypass_marker`. Keep the eviction assertion, and assert the reason contains the lead.
  - The memory-skill and respond-pr tests also assert the skill's command.
  - The ready-for-review test, at the push deny, asserts the reason contains none of `marker.sh activate ready-for-review`, spelled out, the re-activate condition, the abandoned-run clause and the subagent clause (row 26). Its docstring says the push deny names the eviction and no re-activation path.
- In each file, make one existing deny test whose session holds no marker of its own assert the lead is absent from the reason.
- In the two note-only deny tests, the ready-for-review push-deny test above and respond-pr's `awk`-deny test below, also assert the reason contains the lead composed with the gate's own label, as `f"<label> {ACTIVE_BYPASS_MARKER_EVICTED_NOTE_LEAD}"`. A copy-pasted label at either call site then fails a test.
- In `test_require_ready_for_review.py`, add one test: a dead-PID marker plus `gh pr create` on `repo_on_feature_branch` still evicts and denies, and the reason lacks the lead.
- In `test_require_respond_pr.py`, add two dead-PID-marker tests, each asserting the lead and the marker evicted:
  - A write, `gh pr comment 5 --body x` in `current_repo_foo_bar`, which reaches the deny at 299. It also asserts the skill's command, the re-activate condition and the abandoned-run clause, since 299 is the deny that says to stop and ask the user.
  - The awk-free PATH setup of `test_awk_absent_from_path_denies` (123), which reaches the deny at 150. Unlike the test at 123, it passes `session_id` to `bash_input`. It asserts the reason contains neither the re-activate condition nor `marker.sh activate respond-pr`, spelled out (row 30). Its docstring says this deny names the eviction and no re-activation path, because it refuses the activate command too. The predicate runs `cat`, `tr`, `find` and `kill`, not `awk`, so it still evicts under that PATH.
- In `test_require_respond_pr.py`, add one test beside `test_awk_absent_from_path_denies` (row 28): under the same awk-free PATH, the skill's command (`extract_skill_command(RESPOND_PR_SKILL, "enable-bypass")`) sent as the Bash command still gets the flatten deny. Its reason contains two texts: `ask the user to repair awk in a separate terminal`, spelled out, and `HOOKS_DOC_GATE_DEADLOCK_RECOVERY.text`. The test imports that constant from `.test_bash_floor`, as `test_hook_alignment.py:94` does, because that citation's one test definition is `test_bash_floor.py:66`. Its docstring says the deny routes recovery to the user because it refuses the skill's own activate command too.
- In `test_require_respond_pr.py`, add one allow-side test. It seeds a dead-PID respond-pr marker with `write_dead_pid_active_bypass_marker` and sends a Bash command the gate does not gate, such as `echo hello`, with awk on PATH. `run_hook` returns `allow`, and the marker is evicted. It mirrors `test_require_ready_for_review.py`'s `test_dead_pid_active_marker_evicts_on_non_gated_command` (963 as staged), so a gate that turned the evicted status into a deny of every Bash call fails at respond-pr as it already does at ready-for-review.
- In `test_require_memory_skill.py`, add a no-marker deny test asserting the reason contains `until the skill's final step deactivates it, or until it sits idle for about <N> minutes`, spelled out except N, which comes from the shared idle constant (rows 12 and 28). Its docstring says the deny must not promise a session-long bypass that the appended note would contradict.
- In `test_require_memory_skill.py`, add two more tests:
  - The recorded incident: a marker holding a live PID (`os.getpid()`) and an mtime 100 seconds past the idle window, built as `ACTIVE_BYPASS_MARKER_IDLE_MINUTES * 60 + 100` (row 12), then an Edit on `MEMORY.md`. Assert a deny, the marker evicted, and the lead plus the skill's command. Its docstring names the idle-expiry scenario.
  - The same `MEMORY.md` Edit payload sent twice, each against its own freshly seeded dead-PID marker: once with `agent_id` set on the dict `_memory_input` returns, once without. Assert both deny, the two reasons are equal, and they contain the lead and the subagent clause. Its docstring names the invariant: no deny text depends on `agent_id` (row 19). The key is set inside this file, because `claude/.claude/tests/helpers.py` stays out of the diff and `edit_input` gains no `agent_id` parameter (row 13).

**`claude/.claude/hooks/tests/test_require_architect_consult.py`** and **`test_log_reviewer_round.py`** (modify, both in `claude/.claude/hooks/tests/`). Each new test seeds its plan-review marker with `write_dead_pid_active_bypass_marker` from `_lib_sh_helpers.py`:
- Beside `test_live_plan_review_active_marker_allows` (333), add a test with the same at-cap state that asserts `deny` and the marker evicted.
- Beside `test_live_plan_review_active_marker_skips_recording` (281), add a test that asserts the round is recorded in the state file.

**`claude/.claude/hooks/tests/test_marker_script.py`** (modify)
- In `test_absent_when_no_marker_exists` (5730), also assert the line contains `evicted by an earlier check`, spelled out.
- In `test_stale_when_pid_is_dead_and_the_marker_is_evicted` (5690), also assert the `stale` line contains `a timed-out read of the marker`, spelled out (row 10).
- In that test and in `test_stale_when_pid_is_alive_but_mtime_is_idle_expired` (5710 as staged), also assert the `stale` line contains `eviction attempted` and `a failed liveness probe of its recorded PID`, each spelled out (row 10). The idle-expired test holds a live PID, the case where "dead PID" would be false.
- Only this file asserts these texts, so they stay inline.
- Build the idle offsets at 941 and 5721 as staged from `ACTIVE_BYPASS_MARKER_IDLE_MINUTES`, imported from `_lib_sh_helpers.py`, as `ACTIVE_BYPASS_MARKER_IDLE_MINUTES * 60 + 100` (row 12).

**`code-file-size-exceptions.toml`** (modify) — set the `ceiling` of the rows for `_lib.sh`, `marker.sh`, `test_marker_script.py`, `test_require_ready_for_review.py` and `test_require_respond_pr.py` to the exact counts `claude/.claude/tests/test_code_file_size.py` prints, since each ceiling must equal its file's line count (the file's header, line 3). These files stay under the 1,000-line limit and need no row, at these staged counts: `test_lib_markers.py` (748 lines), `test_require_memory_skill.py` (547), `test_require_architect_consult.py` (567), `test_log_reviewer_round.py` (836) and `_lib_sh_helpers.py` (320). `test_lib_markers.py` stays under the limit after its pending tests, at about 805.

**`docs/hooks.md`** (modify) — the staged block at 616-627 stays after the `nudge-handoff-near-context-cap.sh` refresh paragraph (614), not after the idle-loss paragraph at 608, so 608 and 610's "that … window" stay adjacent. Apply the trims row 36 keeps in scope, so the doc states the eviction's removal as attempted (row 2) and restates none of text B. In doc order:
- At 598, reword the capped-out read's clause, "the liveness check returns false and the marker is evicted, identically to a dead PID or an aged-out mtime", to "the liveness check returns false and the gate attempts the same eviction as for a dead PID or an aged-out mtime".
- Keep 616's first sentence as staged: when the memory-skill, respond-pr or ready-for-review gate's own check evicts this session's marker on a call a live marker would have released, the deny names the eviction.
- Shrink 616's second sentence to: at the `require-memory-skill.sh` deny and at `require-respond-pr.sh`'s write and comment-access denies, the deny also gives the skill's `~/.claude/scripts/marker.sh activate <skill>` command and says who may re-run it. The doc then restates none of text B's audience conditions, which live in `_lib.sh` alone.
- Replace 616's lead-in and the list at 618-619 with two sentences: "The `require-ready-for-review.sh` push deny and `require-respond-pr.sh`'s `awk` failure deny give no such command. Each one's own instruction is the way back." The reason each deny gives none stays in its own code comment, at `require-ready-for-review.sh:428-429` and `require-respond-pr.sh:152` as staged.
- Cut 621's first sentence, that `require-plan-review.sh` adds no such note. Reword its lead-in to "A marker an earlier reader already removed leaves no note:".
- Keep the list at 623-625 as staged, one reader and its marker scope per item:
  - Any earlier Bash call, for the `require-respond-pr.sh` and `require-ready-for-review.sh` markers.
  - `nudge-handoff-near-context-cap.sh`'s enumeration once the context estimate passes its threshold, for each marker it enumerates.
  - `marker.sh status` or `clear-stale`, for every marker.
- Cut 627, "After such an eviction, `marker.sh status` reports the marker `absent`."

**`docs/cursor-adapter.md`** (modify) — in the Limitations residual at 325, keep the staged last sentence through "on every deny that carries one". Its closing clause, "where Claude Code prints it at most once per eviction", becomes its own sentence, as staged (row 15): "On Claude Code the note repeats that way only while the eviction's capped `rm` fails, as when a stalled filesystem keeps it from completing."

**`docs/handoff-nudge.md`** (modify) — delete the sub-bullet at 201 whole (row 35):
- Its first sentence repeats 198's condition that every call honors SIGTERM.
- Its exception stops being true once the wrapper's `touch -c` and the eviction `rm` send stdout to `/dev/null` (row 2). The enumeration's nested capped calls then hold no captured pipe, so the enclosing `_lib_capped_for 2` bounds its `$(...)` like every other slot (`_lib.sh:80-84`).
- Its last sentence points at `_lib_capped_for`'s header for that exception alone.

Projected diff: about 820 lines. The staged diff holds 703 (583 additions, 120 deletions), from `git diff --cached --numstat -- . ':(exclude).claude/plans/*'`. The fixes still pending add about 118:
- About 55 in `test_lib_markers.py`: about 35 for the stdout-discard test, about 12 for the idle offsets and boundary-test names, and about 8 for the status-0 case and the label pins.
- About 20 in `test_require_respond_pr.py`, for the allow-side test and the label pin.
- About 13 in `test_marker_script.py`, for the `stale` assertions, the idle offsets and the import.
- About 12 in `_lib.sh`, for the two redirects and their comments, the docstring's root, and text A's lead.
- About 11 in `docs/hooks.md`, for the trims.
- About 7 across `marker.sh`, `_lib_sh_helpers.py`, `test_require_ready_for_review.py` and `docs/handoff-nudge.md`.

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
- **`marker.sh resume ready-for-review`**, the deterministic re-arm rows 24 and 25 leave to a later PR, which also takes row 31's deferred residual. It would re-arm the push release only when the cumulative-review marker reads `live` for the current diff, the check `ready-for-review/SKILL.md:77` already runs. It adds a gate-releasing `marker.sh` subcommand, which `enforce-marker-script-shape.sh` must classify and which reaches a gate tiered `cooperative, untrusted-input, irreversible` (`docs/hooks.md:80`, `:87`). It therefore needs its own threat-model tier review (`docs/hooks.md` § "Threat-model tiers"). Inputs to that PR's scope:
  - The deterministic check must bind the release itself. Beside it, the pre-approved `marker.sh activate ready-for-review` (`claude/.claude/settings.json:12`) still re-arms the release with no check, at step 0 and ahead of step 1's sync force-push, so choosing between the two stays the agent's judgment that row 24 rules out.
  - A live cumulative-review marker does not show that steps 2, 4 and 6 completed (`ready-for-review/SKILL.md:58`, `:95`, `:119`). A run that passed step 3 and then halted meets it.
  - It is the remediation the review ledger's deferred "Ready-for-review note seldom fires mid-run" finding now names. That finding first named a step-0 lifecycle line in `ready-for-review/SKILL.md` telling the agent to re-activate the marker, which row 24 rules out as an agent-judgment re-arm.
- **The pending change that stops `capture-session-id.sh` reviving idle-expired markers.** A separate change; this plan neither depends on it nor edits that hook.
- **The 60-minute idle window, PID-liveness eviction, refresh on a gate pass, and per-session scoping.** All unchanged; the new idle constant keeps the value 60.
- **`marker-clear-stale.py`.** Its sweep evicts with no deny to annotate.
- **The handoff marker's hard block in `nudge-handoff-near-context-cap.sh`.** It has the same silent-expiry shape, but its touch call runs inside a `bash -c` enumeration that reports only labels on stdout (`:677-693`), so carrying the eviction out needs a new output channel. Its expiry also needs a single tool batch longer than 60 minutes (`:673-675`).
- **`marker.sh`'s usage text for `status`** (`marker.sh:118-120`), which lists no `stale` label and names only dead-PID eviction. Pre-existing, and not needed for this change, because the `stale` line `status` prints names every eviction cause (row 10).
- **The plan-review active bypass releasing non-skill writes.** A live plan-review marker releases every in-repo non-plan write at `require-plan-review.sh:337`, though the gate's exemptions already pass every write the plan-review skill makes (row 5). Pre-existing, and a change to that gate's release rather than to its deny text.
- **The respond-pr active bypass releasing writes `/respond-pr` cannot service.** A live respond-pr marker exits at `require-respond-pr.sh:115`, before every arm, so it also releases the other-repo, unrelated-PR and hand-built `/review-pr` writes that the deny at `:299` says the skill cannot service. Pre-existing, and a change to that gate's release rather than to its deny text.
