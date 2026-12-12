# Deterministic re-arm of the ready-for-review push release

## Context

Goal: replace the agent-judgment re-arm of the ready-for-review active-bypass push release with a script-checked `marker.sh resume ready-for-review` that re-arms only when the reviewed state still matches the current diff.

Ask: "yes, /handoff" (carried from a handoff), answering whether to start the follow-up PRs to #1689 in a new worktree; scope per `.claude/plans/explain-expired-bypass-marker-denials.md` rows 24-25 and its Out-of-scope entry for `marker.sh resume ready-for-review`.

Problem: the ready-for-review active-bypass marker expires after 60 idle minutes, and a long `/ready-for-review` run can outlive it. #1689 made the push deny name the eviction but deliberately gave it no re-activation path (that plan's row 26). The only way back is the pre-approved `marker.sh activate ready-for-review`, which checks no skill state. The engineer ruled out agent judgment as the re-arm check in #1689's row 24. PR #1701 has since stopped `capture-session-id.sh` reviving idle-expired markers, so the expiry now holds and this re-arm path matters more.

Why now: #1701 merged, which unblocks this follow-up. It also closes the review ledger's deferred finding "Ready-for-review note seldom fires mid-run", whose recorded remediation is this subcommand.

Intended outcome: a `resume` subcommand whose release depends on a deterministic check (at minimum a `live` cumulative-review marker for the current diff), classified by `enforce-marker-script-shape.sh`, with a threat-model tier review of the gate it reaches, and a decision on what becomes of the unchecked pre-approved `activate ready-for-review`.

## Approach

Add `marker.sh resume ready-for-review`, which re-arms the ready-for-review push release only while this session has an open `/ready-for-review` run and a clean cumulative review, which may predate that run, matches the current cumulative diff. Make `activate ready-for-review` refuse to re-arm an open run whose marker has lapsed, so a cooperative agent mid-run is routed to the checked `resume`, and to a restart at step 0 only when `resume` refuses.

How it works:

- **Run record.** `activate ready-for-review` writes the active marker as today, then an empty run record at `<config-dir>/.ready-for-review-active.d/<session-id>.run-started`. Only `deactivate ready-for-review` removes it. It never expires, and `clear-stale` skips it as it skips `.planmode-path`. Its presence means "this session started a run and has not ended it" (rows 5-7). If the record write fails, `activate` exits 1 and leaves the marker it wrote, which is the state the merge-base's `activate` leaves (row 8).
- **The `activate` refusal.** When the record exists and `_lib_active_bypass_marker_live` reports this session's marker not live, `activate ready-for-review` exits 3 and writes nothing. Exit 3 means the refusal alone: 1 stays a failed write, and 2 a usage or session failure (row 37). Its message:
  - names `resume`;
  - defers to `resume`'s own refusal message only if `resume` refuses;
  - says to stop and report if `resume` fails any other way.

  It names no `deactivate` or `activate` command (rows 8-10).
- **`resume`.** `resume ready-for-review` re-arms only when the run record exists and the `cumulative-review` marker matches the current cumulative diff, computed through the two helpers behind `status`'s `cumulative-review` line. On a match it writes the active marker through the same helper `activate` uses, and exits 0. Otherwise it exits 3 with one message per refusal, each naming its remedies: no open run, a diff it could not compute or that is empty, or no match (rows 1-4, 35-36).
- **Where the agent learns it.** Every push deny puts `resume` ahead of its other instructions (row 11). An agent whose run is mid-way runs `resume`. The deny routes each case:
  - `resume` exits 0: the agent retries the push.
  - `resume` exits 3, its refusal: the agent follows that refusal's message.
  - `resume` fails any other way, or the push is denied again right after exit 0: the agent stops and reports.
  - No run is mid-way: the rest of the deny applies.
  - The agent is a dispatched subagent: it reports the deny to its caller instead.

  `ready-for-review/SKILL.md` step 0 says exit 3 is a separate branch from its abort-and-report failure, and sends that branch through `resume` (row 12).
- **Gate surfaces.** `enforce-marker-script-shape.sh` accepts the new shape and the `&&` chains that contain it (rows 13, 32). It bars the review-only roster from the shape as it bars `activate` (row 13). `settings.json` pre-approves it (row 14).

After a lapse, a cooperative agent mid-run that hits the push deny runs `resume`. If the review still covers the diff, the push is released again. If `resume` refuses, its message gives the remedy for that cause: retry once and then stop and report, or restart at step 0 with `deactivate`, `activate` and every step. A bare `activate` mid-run is refused, and that bare re-arm on the agent's own judgment is what #1689 row 24 rules out.

Four residuals remain, each debt the engineer accepted:

- An unchecked route around `resume`: `deactivate` then `activate`, with the steps skipped (row 9).
- An unchecked route around `resume`: a bare `activate` in a session continued under a new session id, which finds no record (row 31).
- A run that halted after a clean step 3 stays resumable while its diff is unchanged (row 33).
- A run that halted at step 1 or 2 resumes when a clean review from outside that run, such as an earlier run's or another session's, matches its unchanged diff (rows 24, 52).

The threat-model tier review is rows 15-19, 28, 32 and 38-40. The normalized-key doc's "Consumer premise", the gate's Known-gaps bullets and the PR body record it, with no new design-decision file (row 20). Its verdict: no gate releases anything it could not release at the merge-base, because every release `resume` grants is one the merge-base's `activate` grants with no check, and one rows 9 and 31 still grant unchecked after the change. That verdict holds only while such an unchecked re-arm exists, so a change that narrows them reopens the review (row 38). The shape gate's new shape and its chains are still merge-base denies the change allows, which the engineer accepted (rows 16, 32).

Alternatives set aside:

- **The check folded into `activate`**, with no new subcommand: `activate` would demand a live cumulative review only when it finds an open, lapsed run. It touches fewer surfaces. But `activate` stays unchecked for a session with no open run, so the push deny could not name it on every deny, and the mid-run path would reach the agent only when the eviction note fires (row 11).
- **Dropping `activate ready-for-review` from `permissions.allow`**: every unchecked arm becomes a human decision, but step 0 of every run would prompt for every stow consumer. The engineer kept the entry (row 10).
- **Requiring a live `verification` marker too**: it cannot pass in a repository without the verification-cache opt-in, or on a diff that step 2 skips as non-executable (rows 2-3).
- **A record keyed per repository**: `activate` would need a repo root it does not resolve today, and a step 0 run from the main tree before step 1 re-anchors would key the record to the wrong tree (rows 6, 25).
- **A record written at eviction**, the durable expiry record #1689 set aside: it puts a write inside the shared liveness predicate, which today only reads and evicts, for every active-bypass marker.
- **The push gate reading the `cumulative-review` marker itself**: it adds a network call of up to 15 seconds to the push gate, and it makes a hook consume the normalized key that `docs/design-decisions/cumulative-review-marker-keyed-on-normalized-diff.md:88` tolerates only because no hook reads it.
- **`resume` refusing whenever `gh pr view` fails**: it would break `resume`'s agreement with `status`. It would also refuse wherever `gh` is unauthenticated, where step 3's `--record` computes its subject through the same default-branch fallback (row 36).

### Assumption ledger

**Root:** A ready-for-review push release lapses mid-run after 60 idle minutes, a failed liveness probe of its recorded PID, or a timed-out read. Only the pre-approved `marker.sh activate ready-for-review` re-arms it, and that command checks no skill state. So whether a halted run re-arms the push release of an `irreversible`-tier gate rests on the agent's own judgment.

**Givens:**

- **G1.** Computing the cumulative diff calls `gh pr view` for the PR's base, so `_lib_cumulative_diff_hash` makes a network call capped at 15 seconds. Reason: GitHub holds the PR's base. `[verified: claude/.claude/hooks/_lib.sh:1292-1301]`

**Rows:**

1. Mechanism: a `resume)` arm in `marker.sh`, placed after `deactivate)`, accepting only `ready-for-review`. Any other argument exits 2 with `'resume' supports: ready-for-review`, as `check` rejects at `:1199`. In order, it:
   - resolves the session and PID (exit 2 on failure);
   - refuses unless the run record exists;
   - resolves the repo root through `_resolve_repo_root`, keeping its main-tree refusal (exit 2);
   - computes `_lib_cumulative_diff_hash` and matches it with `_lib_marker_value_present "$CONFIG_DIR/cumulative-review-markers" <value> "$REPO_HASH."`;
   - refuses on a failed computation or no match;
   - on a match, writes `$CLAUDE_PID` to the active marker through a helper it shares with `activate`, leaves the record in place for the run's next lapse, and exits 0.

   Those two calls are the ones behind `status`'s `cumulative-review` line, so `resume`'s verdict and that line's `live` agree by construction. Exit 0 therefore always means the check passed. Every refusal exits 3 and writes nothing (row 37), with one message per refusal:
   - No record: this session has no open `/ready-for-review` run on record, which includes a run whose step 0 ran a `marker.sh` that wrote no record. Run `/ready-for-review` from step 0.
   - A failed computation, which includes an empty diff (rows 35, 36): the check could not run, or the cumulative diff against the base is empty. Retry `resume` once. If it fails the same way, run `~/.claude/scripts/pr-diff-against-base.sh > /dev/null` and act on its outcome:
     - Its stderr names a cause, as it does when the script fails or the diff is empty: stop and report that cause. A restart would not help, because step 3 computes the diff through the same script.
     - It exits 0 silently: stop and report that too. The cause is then the diff normalizer or this check's 15-second cap. A restart would not help with the normalizer. Step 3 has no such cap, so the message names a restart as one that may get past it: `deactivate`, then `activate`, then every step from step 1.
   - No match: no clean cumulative review matches the current cumulative diff. The remedy ends this run and restarts it: run `~/.claude/scripts/marker.sh deactivate ready-for-review`, then `~/.claude/scripts/marker.sh activate ready-for-review`, then every step from step 1.

   Two lighter primitives fail:
   - `marker.sh status`, read by the agent before it runs `activate`: the agent's own reading decides, which #1689 row 24 rules out.
   - A read-only `check cumulative-review` followed by `activate`: the release stays a separate call the agent can make without the check.

   `anchors: root` `[verified: claude/.claude/scripts/marker.sh:154-169, 177-210, 269, 889-911, 1068-1078, 1199; claude/.claude/hooks/_lib.sh:718, 1280-1301; claude-skills/skills/ready-for-review/SKILL.md:86; .claude/plans/explain-expired-bypass-marker-denials.md:144; on this branch, claude/.claude/scripts/marker.sh:1023]`
2. Requiring a live `verification` marker as well would refuse two whole classes of run, whatever step 2 did:
   - `check verification` reads `no-match` in every repository whose default branch lacks `.claude/ready-for-review-verification-cache-optin`. This repository has it. A stow consumer's repository has it only if its owner opted in.
   - Step 2's scope exception writes no `verification` marker, so a diff of only markdown, plans, skills or docs never has one, in any repository. A raw `HEAD^{tree}` comparison that skips the opt-in avoids the first class but not this one.

   `anchors: row1` `[verified: claude/.claude/scripts/marker.sh:1163; claude/.claude/hooks/_lib.sh:1330-1355; claude-skills/skills/ready-for-review/SKILL.md:61, 68; .claude/ready-for-review-verification-cache-optin exists in this checkout]`
3. `resume` checks the `cumulative-review` marker only, with no `verification` marker check. `anchors: row2` `[engineer-verified: "Cumulative-review only (Recommended)"]`
4. `resume` covers only ready-for-review, so the run record and the `activate` refusal, which exist only to keep `activate` from going around `resume`, apply to ready-for-review alone. `anchors: root` `[engineer-verified: "ready-for-review only (Recommended)"]`
5. Mechanism: the run record is the empty file `.ready-for-review-active.d/<session-id>.run-started`, written by `activate ready-for-review` and removed by `deactivate ready-for-review`. It copies these properties of `.planmode-path`:
   - a per-session sibling of its skill's active marker;
   - a file that holds no PID;
   - removed by `deactivate`;
   - exempted by name in `clear-stale`.

   Every other reader opens `<dir>/<session-id>` exactly, so the sibling changes no gate, `status`, nudge or dashboard read. `enforce-marker-script-shape.sh` already protects it through its `.*-active.d/*` path glob. Three lighter primitives fail:
   - The existing `cumulative-review-diff-markers/<repo-hash>.<session-id>` artifact as the open-run signal: step 3 writes it only on a cache miss and step 4 only on a non-empty skill list, so a run with a step-3 cache hit and no invoked skills leaves none.
   - A dot-prefixed name that `clear-stale` skips implicitly: that skip exists for stray files and `capture-session-id.sh`'s temp files, so the record would rest on an undocumented use of it.
   - Keeping the evicted marker file as the record: it changes eviction, which this plan leaves as it is (Out of scope).

   `anchors: root` `[verified: claude/.claude/scripts/marker.sh:899-910, 926-932, 933-948; claude/.claude/scripts/marker-clear-stale.py:164-174; claude-skills/skills/ready-for-review/SKILL.md:83, 105-106; claude/.claude/hooks/_lib.sh:3550; claude/.claude/hooks/nudge-handoff-near-context-cap.sh:678-690; claude/.claude/hooks/session-marker-dashboard.sh:90; claude/.claude/hooks/enforce-marker-script-shape.sh:416, 423; claude/.claude/hooks/capture-session-id.sh:119]`
6. The run record is keyed by session alone, not by repository. `anchors: row5` `[engineer-verified: "Refuse + accept residual (Recommended)"]`
7. The record survives a plain `--resume` or `--continue` of the session, because the CLI reuses the session id unless `--fork-session` is passed, and `capture-session-id.sh` repoints only in-window markers under that id. A resume past the idle window is one way a run outlives its marker. A sweep keyed on a dead owning PID would erase the record across exactly that resume, so `clear-stale` exempts it by name. A session that dies with its run open leaks one empty file, the gap `marker.sh` already accepts for the cumulative-review subject and diff artifacts. A forked or fresh session gets a new id and no record (row 31). `anchors: row5` `[verified: the --fork-session option description in the installed claude 2.1.345 binary, found by grep as "When resuming, create a new session ID instead of reusing the original (use with --resume or --continue)"; evals/README.md:265-268; claude/.claude/hooks/capture-session-id.sh:115-142; claude/.claude/scripts/marker.sh:952-958]`
8. Mechanism: `activate ready-for-review` changes in three ways.
   - **Refusal condition.** Before writing, it refuses when the record exists and `_lib_active_bypass_marker_live ".ready-for-review-active.d" "$SESSION_ID"` returns nonzero, exiting 3 with nothing written (row 37). That predicate does not refresh the marker. It evicts a lapsed marker as a side effect, which changes nothing here because `activate` then either refuses or overwrites.
   - **Message.** It states that this session's earlier run never ran `deactivate` and its marker lapsed. It then names `~/.claude/scripts/marker.sh resume ready-for-review` and splits on that command's exit status:
     1. Exit 0: continue from the first unfinished step of the run being executed. For a run at step 0, that is step 1.
     2. Exit 3, the refusal status (row 37): follow `resume`'s message.
     3. Any other nonzero status: stop and report.

     It names no `marker.sh deactivate` or `marker.sh activate` command. The unchecked restart is named only in `resume`'s refusals: the no-match message, and the failed-computation message's 15-second-cap clause (row 1). Each mandates every step.

     Clause 3 deliberately covers exit 2, as the matching clauses at the push deny (row 11) and at step 0 (row 12) do. In all three, exit 2 includes `resume`'s main-tree refusal under worktree enforcement (row 1). That refusal writes nothing. Its own message names the remedy, re-entering the worktree, so the report puts that remedy before the engineer. Row 44 already cut the main-tree `resume` test. Row 49 keeps the test of the same exit-2 guard run from a non-git directory.
   - **Write order.** On a pass, it writes the marker first and the record second. Each write carries its own `|| exit 1`, because `marker.sh` runs without `set -e`. A failed marker write therefore leaves no record. A failed record write exits 1 and leaves the marker it just wrote, the state the merge-base's `activate` leaves. Step 0 aborts and reports on that nonzero exit. Removing the marker on a failed record write was set aside. That rollback would guard only a failed create of an empty file in the directory the marker write just succeeded in. The cooperative agent has already stopped at that exit.

   `anchors: row5, row4, row1` `[verified: claude/.claude/scripts/marker.sh:10, 889-898, 921-925; claude/.claude/hooks/_lib.sh:3494-3562; claude-skills/skills/ready-for-review/SKILL.md:37; on this branch, claude/.claude/scripts/marker.sh:233, 237-249, 1018, 1023, 1028]`
9. `deactivate ready-for-review` removes the run record. The residual this leaves is accepted as permanent debt: after a lapse, `deactivate` then `activate`, both pre-approved, re-arm the push release with no check. One bullet in `require-ready-for-review.sh`'s Known gaps records it. `anchors: row8` `[engineer-verified: "Refuse + accept residual (Recommended)"]`
10. `activate ready-for-review` refuses an open run whose marker has lapsed (row 8) and keeps its `permissions.allow` entry, rather than dropping that entry or refusing nothing. `anchors: row8, row9` `[engineer-verified: "Refuse + accept residual (Recommended)"]`
11. Mechanism: every push deny at `require-ready-for-review.sh:447` gains a `resume` instruction placed before "Run the /ready-for-review skill now", not only beside the eviction note. The eviction note seldom fires, because any earlier Bash call evicts the marker first. `resume` refuses a session with no open run, so the instruction is safe on a deny outside any run. The changes:
    - The instruction, in this order:
      1. If a `/ready-for-review` run in this session is mid-way, run `~/.claude/scripts/marker.sh resume ready-for-review`, and if it exits 0, retry the push. It re-activates the marker only while that run is open and a clean cumulative review matches the current diff. That review may predate this run (row 24).
      2. If `resume` exits 3, follow its message.
      3. If `resume` exits with any other nonzero status, or the push is denied again right after `resume` exited 0, stop and report instead of retrying.
      4. Follow the rest of this deny only when no run in this session is mid-way.
    - Step 1's exit-0 guard gives each of `resume`'s exit statuses exactly one instruction, as row 8's message and row 12's step-0 text do. Without it, a refusal would map to both retrying the push and following `resume`'s message. The deny text at `:465` on this branch and the pinned `PUSH_DENY_RESUME_ROUTING_SENTENCE` in `test_require_ready_for_review.py` (`:60-62`) change with it.
    - The third instruction ends the loop a persistent eviction cause would otherwise start. `resume` cannot cure a stalled filesystem, so the retried push's own gate check would evict the marker again.
    - The subagent clause: a dispatched subagent must report this denial to its caller instead of running `resume` or the skill itself, because it cannot tell whether that run is mid-way. That rule overrides this deny's own instructions. The evicted hint at `_lib.sh:3621` and the live-marker note at `:377` carry the same override for their own commands.
    - It names no `activate` command.
    - The `gh pr ready` and `gh pr create` denies do not take it, because a live marker never releases them. It therefore stays out of `ACTIVE_MARKER_NOTE`.
    - The comment at `:445-446` says the deny names only the checked `resume`.
    - It replaces #1689's stopgap, which row 25 there scheduled to give way to `resume`.

    `anchors: row1, row5` `[verified: claude/.claude/hooks/require-ready-for-review.sh:368-378, 445-447; claude/.claude/hooks/_lib.sh:3605-3610, 3621; docs/hooks.md:640-646; .claude/plans/explain-expired-bypass-marker-denials.md:144-157; on this branch, claude/.claude/hooks/require-ready-for-review.sh:465 and claude/.claude/hooks/tests/test_require_ready_for_review.py:60-62, 817]`
12. Mechanism: `ready-for-review/SKILL.md`'s step-0 paragraph at line 37 gains an exit-3 branch, appended to that line so the change adds no line. The file has 199 lines, and `check-skill-length.sh` caps it at 200 (Out of scope). In order, the appended text:
    - leads with the instruction: on exit 3, which is not the chain failure the line's first sentence aborts on, run `~/.claude/scripts/marker.sh resume ready-for-review`;
    - states the cause in its own sentence: an earlier run in this session never reached step 9 and its marker lapsed;
    - splits on `resume`'s exit status: on 0, continue with step 1, and on 3, follow its message;
    - ends with any other nonzero exit, from `activate` or `resume`, as a failure: abort and report.

    Three things stay unchanged:
    - No step-0 sentence forbids `activate` mid-run.
      - The `activate` refusal already routes a mid-run `activate` to `resume`.
      - Such a sentence would also read as contradicting `resume`'s no-match remedy, which runs `activate` once `deactivate` has ended the run.
    - The `activate-gate` HOOK_TEST_FIXTURE block stays byte-identical.
    - The CI-watch text at `:199` needs no change. It normally re-activates after step 9's `deactivate` removed the record, and in a run halted before step 9 the refusal's own message routes the agent.

    `anchors: row8, row9, row37` `[verified: claude-skills/skills/ready-for-review/SKILL.md:32-37, 199; SKILL.md has 199 lines at 938e2e0c, per a Read of the unmodified file; claude/.claude/hooks/check-skill-length.sh:152-153]`
13. Mechanism: `enforce-marker-script-shape.sh` changes at these sites:
    - `MARKER_SHAPE` (`:1019`) gains `resume[[:space:]]+ready-for-review`, which also admits it to `VALID_MARKER_CHAIN_PATTERN` (`:1074`) (row 32);
    - the gate-release op scan (`:969`) gains `resume` among its ops;
    - its fail-closed message (`:978`) names `resume`;
    - the deny text's shape list (`:1084-1107`) lists the shape;
    - the header (`:5-8`) and the comments at `:953-964` name `resume` beside `write` and `activate`.

    The documented accepted false-deny, a roster agent grepping the literal op phrase, now covers `marker.sh resume` too. It also covers a roster command that names `marker.sh` just before `resume-context.sh`, because the raw-text detector at `:729` has no trailing word boundary (Out of scope). `anchors: row1` `[verified: claude/.claude/hooks/enforce-marker-script-shape.sh:5-8, 696-733, 953-981, 1019, 1074, 1084-1107; claude/.claude/scripts/resume-context.sh exists]`
14. `settings.json` gains the exact-match entry `Bash(~/.claude/scripts/marker.sh resume ready-for-review)`. `anchors: row13` `[engineer-verified: "Add exact-match entry (Recommended)"]`
15. Tier review, `require-ready-for-review.sh` (tiered `cooperative, untrusted-input, irreversible`): the change edits only deny text, comments and seven Known-gaps bullets. Its matcher, registration, early exits, error paths and release decision are unchanged, so no input it denied at the merge-base is allowed after the change. `anchors: root` `[verified: claude/.claude/hooks/require-ready-for-review.sh:3, 239-244, 359-370; docs/hooks.md:26-32]`
16. Tier review, `enforce-marker-script-shape.sh` (tiered `cooperative, untrusted-input, irreversible`): newly allowing `marker.sh resume ready-for-review`, which it denies at the merge-base, is a regression the regression-only rule makes a stop-and-ask, and it is accepted. `anchors: row13, row28` `[engineer-verified: "Accept (Recommended)"]`
17. Tier review, the `untrusted-input` and `irreversible` axes: `resume` adds no shape steered input could use that it cannot already use. So the set of releases reachable after the change is the set reachable before it, no gate is relaxed, and the `irreversible` tier is untouched. The push arm is released by the bare fact that the active marker is live, which the gate's header calls a cooperative mistake-catcher rather than a barrier to a steered agent. A steered agent already reaches a released push through `activate`, and through the pre-approved `write ready-for-review`, which attests nothing. `anchors: root` `[verified: claude/.claude/hooks/require-ready-for-review.sh:159-179; docs/design-decisions/ready-for-review-bypass-releases-push-only.md:14; docs/hooks.md:13-15]`
18. Tier review, the normalized cumulative-review key. `_lib.sh:1272` and the key's design doc say it must not back a hook-enforced marker without a threat-model tier review. Verdict: a false `live` at `resume` widens nothing, because it releases only what an unchecked re-arm releases: `activate` at the merge-base, and rows 9 and 31 after the change. The backstops are the same CI and human review that cover step 3's cache skip. The false-`live` shapes are those the design doc lists, for bytes no step 3 reviewed:
    - base-side widening;
    - PR-side relocation;
    - cross-branch replay;
    - abbreviated binary blob ids.

    The edits keep `_lib.sh`'s line count, so its ceiling holds:
    - `_lib.sh:1282-1284` says `status` and `resume` call `_lib_cumulative_diff_hash`.
    - `_lib.sh:1272` stays as it is. This review is the one it asks for, and `:1271` already points at the doc that records it.
    - The design doc's "Consumer premise" names `resume` as the one non-hook consumer whose false `live` re-activates a hook-honored marker, gives this verdict, and states row 38's condition.

    `test_no_hook_references_the_cumulative_review_value_helpers` stays green, because `marker.sh` is not a hook. `anchors: row1` `[verified: claude/.claude/hooks/_lib.sh:1265-1301; docs/design-decisions/cumulative-review-marker-keyed-on-normalized-diff.md:22, 34, 41-46, 86-92]`
19. Every release `resume` grants is the active marker's session-wide, repo-agnostic window: a check passed in one tree re-arms pushes in every tree the session touches. That window predates this plan, and GH-502 tracks the halted-run exposure it carries. `anchors: root` `[verified: docs/hooks.md:622, 632; docs/design-decisions/ready-for-review-bypass-releases-push-only.md:16]`
20. The tier review and its accepted debts are recorded where each fact already has a home, with no new design-decision file:
    - The normalized-key doc's "Consumer premise" names `resume` and states row 38's condition (row 18). `_lib.sh:1271` already sends every reader of the key to that doc.
    - The gate's seven Known-gaps bullets, which Critical files lists, record the debts and `resume`'s cooperative-routing scope (rows 27, 39).
    - The PR body states each debt's rationale, the record `docs/hooks.md:20` names for an accepted gap.

    A separate decision file would restate those three, plus behavior that `pr-diff-against-base.sh`'s header (row 36) and `docs/hooks.md:638` (row 40) already document. `anchors: row9, row15, row16, row17, row18` `[verified: docs/hooks.md:20; claude/.claude/hooks/_lib.sh:1270-1272; docs/design-decisions/cumulative-review-marker-keyed-on-normalized-diff.md:86-92; .claude/rules/design-decisions.md]`
21. Existing flows keep working:
    - Step 0 of a first run, or of any run after step 9: there is no record, so `activate` writes as today.
    - CI-watch's land-the-fix step: it re-activates after step 9's `deactivate` removed the record.
    - Step 1's `/handoff` deferral: `deactivate` runs once the handoff file is written and removes the record. A new session started from that file has its own session id. A declined handoff keeps the marker and the record, the same as a halted run.

    `anchors: row8, row9` `[verified: claude-skills/skills/ready-for-review/SKILL.md:41, 46, 160, 199]`
22. This plan takes up the residual #1689 row 31 deferred to it, under the "Hardening not gardening" quote that row carries. `anchors: root` `[verified: .claude/plans/explain-expired-bypass-marker-denials.md:173, 383-386]`
23. Five fixed values the code emits, and one name builder, are each defined once in `claude/.claude/tests/helpers.py`, which the size table reserves for helpers more than one test tree uses:
    - `READY_FOR_REVIEW_RESUME_COMMAND`, `~/.claude/scripts/marker.sh resume ready-for-review`, which `marker.sh`, the hook, the shape gate's deny list and the skill emit. Its consumers are `test_marker_script.py`, `test_require_ready_for_review.py` and `test_enforce_marker_script_shape.py` in `claude/.claude/hooks/tests/`, and `test_per_account_path_contracts.py` and `test_ready_for_review_skill.py` in `claude-skills/skills/tests/`. The shape gate's `TILDE_MARKER_SHAPES` entry and `NON_ARRAY_SUBCOMMANDS` row derive from it.
    - `READY_FOR_REVIEW_ACTIVATE_COMMAND` and `READY_FOR_REVIEW_DEACTIVATE_COMMAND`. Their consumers are `test_marker_script.py` and `test_enforce_marker_script_shape.py`, and `test_per_account_path_contracts.py`.
    - `MARKER_REFUSAL_EXIT_STATUS`, 3 (row 37). Its consumers are `test_marker_script.py` and `test_require_ready_for_review.py`, and `test_ready_for_review_skill.py`.
    - `READY_FOR_REVIEW_RUN_RECORD_SUFFIX`, `.run-started`. Its one consumer is the name builder beside it.
    - `ready_for_review_run_record_name(session_id)`, the form both consumer trees use. Its two consumers:
      - `rfr_run_record(home, session_id)` in `_lib_sh_helpers.py`, beside `rfr_active_marker`. `rfr_run_record` builds `test_marker_script.py`'s record paths.
      - `test_cursor_adapter_install_sandbox_dirs.py` in `claude/.claude/scripts/tests/`.

    All three test trees already import `helpers`. The Cursor adapter's sandbox directory list needs no change, because the record sits in an already-listed directory. `anchors: row5, row11, row37` `[verified: claude/.claude/hooks/tests/_lib_sh_helpers.py:13-24, 38-82; claude/.claude/hooks/tests/test_enforce_marker_script_shape.py:13-28, 105-129, 4319-4326; claude-skills/skills/tests/test_per_account_path_contracts.py:70-86, and 20 files under claude-skills/skills/tests/ import helpers; claude/.claude/scripts/tests/test_cursor_adapter_install_sandbox_dirs.py:13, 170-179; code-file-size-exceptions.toml:488-491; claude/.claude/scripts/cursor-adapter/cursor_adapter/core.py:93-100; on this branch, claude/.claude/tests/helpers.py:1377-1390, claude/.claude/hooks/tests/_lib_sh_helpers.py:21, 43-48, claude/.claude/scripts/tests/test_cursor_adapter_install_sandbox_dirs.py:13, 179, and a grep of the three test trees for each symbol]`
24. The residual rows 1 and 3 leave: `resume` matches the `cumulative-review` marker by repo hash and diff value, not by run or session, so the clean review it matches need not come from the open run. That review may predate the run, come from another session in this worktree, or, because the record names no repository (row 6), belong to another tree the session runs `resume` from. A run that halted at step 1 or 2 therefore passes `resume` whenever such a review matches its unchanged normalized diff. So does a step-1 sync that leaves that diff unchanged, followed by a step-2 failure on the synced tree. The gate's fifth Known-gaps bullet, the cross-tree sentence of its seventh, and the push deny's "That review may predate this run." record it. It releases nothing that rows 9 and 31 do not already release unchecked (row 18). CI on the push and human review remain the backstops. `anchors: row3, row1, row6` `[verified: on this branch, claude/.claude/scripts/marker.sh:1021-1026; claude/.claude/hooks/require-ready-for-review.sh:138-140, 145-146, 465]`
25. Row 6's session keying rests on three facts and has one cost:
    - The marker the record guards is itself session-wide and repo-agnostic (row 19).
    - `activate` resolves no repo root today, and `_resolve_repo_root` refuses from the main tree under worktree enforcement. Step 1 re-anchors an unanchored session and restarts step 1, not step 0, so a per-repo record written at step 0 could name the main tree while every later step runs in the worktree.
    - `deactivate` can remove a session-keyed record with no repo-root resolution, which it treats as best-effort.

    The cost: a run left open in repository A makes a new run in repository B, in the same session, refuse at step 0 until `deactivate` runs. `anchors: row6` `[unverified]`
26. Row 9's record removal keeps a lapsed run from locking the session out of `/ready-for-review`. Without it, once a run lapses with no live cumulative review for the current diff, `resume` refuses for want of that review and `activate` refuses because the record exists, and nothing clears the record. `anchors: row1, row8` `[unverified]`
27. The gate's seven Known-gaps bullets, which Critical files lists, record the accepted residuals. The PR body states each accepted residual's rationale. Each residual needs only shapes a cooperative agent emits: `deactivate`, `activate`, `resume` and `git push`, with steps skipped between them or left unfinished. `docs/hooks.md:20` counts such a residual as recorded debt only once the engineer's answer to a blocking stop-and-ask accepts it, with the rationale in the commit message or PR body that records it. Rows 9, 31 and 33 are those answers, and row 52 is the answer for row 24's residual. `anchors: row9, row31, row33, row24, row52` `[verified: docs/hooks.md:20; claude/.claude/hooks/require-ready-for-review.sh:60; on this branch, claude/.claude/hooks/require-ready-for-review.sh:130-147]`
28. The merge-base deny that rows 16 and 32 give up guarded no release: there the shape, alone or chained, would reach `marker.sh`'s unknown-subcommand exit 2 and write nothing. After the change, the roster bar covers the shape as it covers `activate` (row 13). A chain's end state equals running its segments one at a time. Every release the shape grants is one `activate` already grants a non-roster caller (row 17). `anchors: row13, row17, row32` `[verified: claude/.claude/scripts/marker.sh:495-520; claude/.claude/hooks/enforce-marker-script-shape.sh:1061-1078]`
29. This plan goes ahead at its `Projected diff:` without a split. `anchors: root` `[engineer-verified: "Proceed anyway"]` — superseded by row41: its size coverage now applies to the ~720-line projection
30. The `Ask:` line's carried goal stays this plan's goal. `anchors: root` `[engineer-verified: "Yes, that's the goal"]`
31. A run continued under a new session id finds no run record, whether through `claude --resume --fork-session` or a fresh session picking the run up. So its bare `activate ready-for-review` re-arms the push release with no check: the same release class as row 9's residual, and how the merge-base behaves. It is accepted as recorded debt. `anchors: row6, row9` `[engineer-verified: "Accept as debt (Recommended)"]`
32. Adding `resume` to the shape gate's `MARKER_SHAPE` also newly allows the `&&` chains that contain it, such as `marker.sh write cumulative-review && marker.sh resume ready-for-review`, which the merge-base denies. Each segment is allowed on its own, and no new release results. Row 16's acceptance covers these chain forms too. `anchors: row16, row13` `[engineer-verified: "Accept chains too (Recommended)"]`
33. The run record never expires and the push deny names `resume`, so a run that passed step 3 and then halted stays resumable for the rest of the session while its diff is unchanged. Its push then releases with steps 4-6 unfinished. That is accepted, with the rationale row 34 states. `anchors: row1, row5, row11` `[engineer-verified: "Accept with rationale (Recommended)"]`
34. Row 33's rationale: at the merge-base, `activate ready-for-review` releases the same push with no check, so `resume` adds no release. `docs/hooks.md:620` says the idle eviction bounds a skill that halts between its `activate` and `deactivate` steps. That no longer holds for ready-for-review, so the sentence gains a qualifier naming `resume` and pointing at the gate's Known gaps. `anchors: row33, row17` `[verified: claude/.claude/scripts/marker.sh:889-898; docs/hooks.md:620]`
35. An empty cumulative diff gets no refusal of its own. `_lib_cumulative_diff_hash` returns 1 for it, as for any failure, so `resume` gives it the failed-computation refusal. That refusal's diagnostic run of `pr-diff-against-base.sh` prints `DIFF_EMPTY: no changes against base` on stderr. The agent then stops and reports, the outcome step 3's halt gives, after one wasted retry. No `cumulative-review` marker can hold an empty diff's value, because `_lib_cumulative_review_value` refuses empty text, so the state is never resumable either way. A distinct status was set aside: it rewrites the helper's two-outcome contract and needs a lib test of its own, only to skip that one retry. `anchors: row1` `[verified: claude/.claude/hooks/_lib.sh:1276, 1286-1300; claude/.claude/scripts/pr-diff-against-base.sh:161-169]`
36. A fast `gh pr view` failure does not make `resume` refuse. With no `branch.<b>.gh-merge-base` key set, `pr-diff-against-base.sh` falls back to the default branch and exits 0. `resume` fails closed whenever that script exits nonzero, the 15-second cap kills it, or the helper's own `cd` or normalizer fails. The script's nonzero exits include, for example, no default branch or merge-base resolving, a failed `git diff-tree`, and the key-path stops its header lists. The fallback widens nothing, because a match still needs a `cumulative-review` marker for that same diff. Its one cost is accepted:
    - On a stacked PR with no key set, a transient `gh` failure during `resume` hashes the default-branch diff, not the PR-base diff step 3 recorded. `resume` then reports no match and sends the agent through a restart.
    - That restart releases nothing wrongly, and step 3's cache check matches the existing marker once `gh` recovers.
    - A retry-once clause in the no-match message would avoid the restart, but it would charge every genuine no-match up to the 15-second cap.

    `anchors: row1` `[verified: claude/.claude/scripts/pr-diff-against-base.sh:8-18, 114-135, 155-158; claude/.claude/hooks/_lib.sh:1275-1276, 1298; claude/.claude/hooks/tests/test_marker_script.py:4151-4167]`
37. Mechanism: every `activate` and `resume` refusal exits 3, through one named status in `marker.sh`, so a caller tells a refusal apart from a failed write (1) and from a usage, session or repo-root failure (2). `marker.sh` has no exit 3 today. The lighter primitive fails: step-0 text that tells the refusal apart by its stderr wording. A later rewording of the message would silently break it, while an exit status is part of the interface `--help` documents. `anchors: row8, row1` `[verified: claude/.claude/scripts/marker.sh:494-520, 889-898, 912-949; a grep of marker.sh for exit 3 finds none]`
38. `resume`'s tolerance of the normalized key holds only while an unchecked re-arm of equal reach exists: rows 9 and 31, with row 10's kept allow entry. Once a change narrows the `activate` or `deactivate` re-arm, `resume`'s match becomes the push boundary of a `cooperative, untrusted-input, irreversible` gate and needs a fresh tier review. The design doc's "Consumer premise" states that condition in one sentence. No new test or failure message enforces it:
    - Such a change only removes releases, so it allows no input the gate denied before it, and the regression-only rule finds no regression in it (`docs/hooks.md:26`).
    - Three tests already fail on it: dropping row 10's allow entry fails `TestPrescriptionAllowlistAlignment`, closing row 9's route fails the `deactivate`-then-`activate` test, and closing row 31's route fails the no-record `activate` test.

    `anchors: row18, row9, row31` `[verified: docs/hooks.md:26; claude/.claude/hooks/tests/test_hook_alignment.py:1850; claude/.claude/hooks/tests/test_enforce_marker_script_shape.py:4258-4311; docs/design-decisions/cumulative-review-marker-keyed-on-normalized-diff.md:88, 92]`
39. `resume` and the `activate` refusal are cooperative routing only. The gate honors any PID-bearing file at `.ready-for-review-active.d/<session-id>` and cannot tell how it was written, and both checks live inside `marker.sh` with no hook backstop. So the first Known-gaps bullet describes them that way, and nothing cites them as narrowing the gate's steered-input exposure. `anchors: row17` `[verified: claude/.claude/hooks/require-ready-for-review.sh:239-244, 368-370; docs/hooks.md:53, 494-496]`
40. The `activate` refusal reads liveness through `_lib_active_bypass_marker_live`, the predicate the push gate itself uses, not `status`'s `--pid-alive` probe. So it refuses exactly where the gate reads the marker not live. `docs/hooks.md:638` already records that a gate can evict a marker `status` printed live, and points at the Cursor sandbox case. `anchors: row8` `[verified: claude/.claude/hooks/require-ready-for-review.sh:240; docs/hooks.md:638]` — superseded by row50: its "exactly" does not hold under Cursor's sandbox
41. This plan goes ahead at its `Projected diff:` of about 720 changed lines without a split. `anchors: root` `[engineer-verified: "Proceed anyway"]` — superseded by row47: its size coverage now applies to the ~1060-line projection
42. The `docs/hooks.md:475` session-id correction stays in this plan's scope. `anchors: root` `[engineer-verified: "Keep hooks.md:475 fix"]`
43. The `marker.sh:4` `# Usage:` header update stays in this plan's scope. `anchors: root` `[engineer-verified: "Keep marker.sh:4 header"]`
44. The nine cuts from the `plan-architect` scope review stay out of this plan:
    - the design-decision file and its pointers;
    - the re-review-trigger test machinery;
    - the separate empty-diff status;
    - the marker rollback on a failed record write;
    - the main-tree `resume` test;
    - the `deactivate` record-removal failure test;
    - the dead-PID refusal case;
    - the no-`cumulative-review` `resume` case;
    - the `bash -c`/`&&` roster forms.

    `anchors: root` `[engineer-verified: "Accept all cuts (Recommended)"]`
45. Two transcript-analysis readers of `marker.sh` commands were reviewed and need no change:
    - `denials.py:314`'s `_DENIAL_COMMAND_SUBCOMMANDS` closed allowlist summarizes a denied `marker.sh resume` as `other`, as it already does `check`. Its comment at `:300-306` adds entries deliberately, from denials observed in the corpus.
    - `handoff_signal_response.py:70-83` recognizes only `activate` and `deactivate`. Its caller at `:281-285` treats the marker as active from `activate` to `deactivate`, with no lapse modeled. A refused `activate` runs only after an `activate` with no `deactivate` since, so the flag it sets is already set. `resume` needs no recognition, because it re-activates only between an `activate` and its `deactivate`, a span the caller already treats as active.

    `anchors: row1, row8` `[verified: claude/.claude/scripts/transcript_analysis/denials.py:300-314; claude/.claude/scripts/transcript_analysis/handoff_signal_response.py:70-83, 281-285]`
46. The consolidation of the config-dir test helpers into the shared test modules stays in this plan's scope, so `claude/.claude/hooks/tests/conftest.py` joins this plan's Critical files. `anchors: root` `[engineer-verified: "helper consolidation keep please. we want to do best practices to not end up with monolithic files"]`
47. This plan goes ahead at its `Projected diff:` of about 1060 changed lines without a split. `anchors: root` `[engineer-verified: "Proceed anyway"]` — superseded by row54: its size coverage now applies to the ~1150-line projection
48. The config-dir lapse test, which uses a dead PID only to make the marker lapse, is not row 44's cut dead-PID refusal case and stays in this plan's scope. `anchors: root` `[engineer-verified: "Keep it, not the cut case"]`
49. `test_resume_outside_any_repository_exits_two_not_the_refusal_status_and_writes_no_marker`, which runs `resume` from a non-git directory and asserts exit 2, not 3, with no marker written, is not row 44's cut main-tree `resume` test and stays in this plan's scope. `anchors: root` `[engineer-verified: "Keep it, not the cut case"]`
50. The fourth Cursor sandbox residual at `docs/cursor-adapter.md:334`, where the `activate ready-for-review` refusal's `kill -0` liveness check can diverge from the push gate's, is accepted as documented there, with no fix in this PR. It is the parity gap `.claude/rules/cursor-adapter-parity.md` raises to the engineer before it ships. `docs/cursor-adapter.md` joins this plan's Critical files. `anchors: root` `[engineer-verified: "Accept as documented"]`
51. The comment edits at `claude/.claude/hooks/require-code-review.sh:30` and `claude/.claude/hooks/require-plan-review.sh:56`, which make row 42's "a forked or fresh session" correction, stay in this plan's scope, so both hooks join this plan's Critical files. `anchors: root` `[engineer-verified: "Keep in scope (Recommended)"]`
52. Row 24's residual is accepted as recorded debt: `resume` matches the clean cumulative review by repo hash and diff, not by run or session, so a run halted at step 1 or 2 can resume on an earlier run's review, another session's, or another tree's. The gate header and the push deny's "That review may predate this run." record it. `anchors: row24` `[engineer-verified: "Accept as debt (Recommended)"]`
53. `test_resume_refuses_when_the_matching_review_was_recorded_for_another_repo` is not row 44's cut no-`cumulative-review` `resume` case and stays in this plan's scope. It renames the matching review's marker to another repo's hash and asserts that `resume` still refuses, so it pins the repo-hash prefix match. `anchors: root` `[engineer-verified: "Keep it, not the cut case (Recommended)"]`
54. This plan goes ahead at its `Projected diff:` of about 1150 changed lines without a split. `anchors: root` `[engineer-verified: "Proceed anyway at 1150"]`

## Critical files

Single `code-writer` dispatch: the record's path, `resume`'s check, the refusal status and the refusal and deny texts are background every file below shares, so a split would restate them in each prompt.

Shipped text says `resume` re-activates the marker, and never that it re-arms anything. This repo already uses "re-arm" for a gate that denies again (`enforce-marker-script-shape.sh:80`, `:960`; `docs/hooks.md:428`).

Code:

- `claude/.claude/scripts/marker.sh`:
  - the `resume)` arm with its three refusal messages (row 1);
  - one named refusal status, 3, used by both arms (row 37);
  - the `activate)` refusal, its ordered message, and the record write after the marker write, each write with its own `|| exit 1` (row 8);
  - the `deactivate)` record removal, placed outside the `_resolve_repo_root` block (rows 9, 25). A failed removal sets the exit status, as `.planmode-path`'s does;
  - `resume` in the arg-count case at `:496`;
  - usage text:
    - `resume` and its exit statuses;
    - `activate`'s exit 3;
    - `deactivate`'s record removal;
    - a `resume      ready-for-review` line under "Valid combinations";
    - no `completion marker (` text added before the `status` entry;
  - the stale `# Usage:` header line at `:4`.

  Reuse `_resolve_session_and_pid`, `_resolve_repo_root`, `_marker_lib_repo_hash`, `_lib_cumulative_diff_hash`, `_lib_marker_value_present` and `_lib_active_bypass_marker_live`. Extract the PID write that `activate` and `resume` share into one helper.
- `claude/.claude/hooks/_lib.sh` — three comment edits, each line for line:
  - `:1282-1284` (row 18);
  - `:3557` names `resume` beside `activate` in the truncate-then-write race, because `resume` shares the marker write;
  - `:5266-5267` names both hooks that source `_LIB_NO_GATE_RELEASE_AGENTS` and defers to each call site for what it denies, where the comment listed only `write` and `activate`.
- `claude/.claude/scripts/marker-clear-stale.py` — exempt `.run-started` beside `.planmode-path` at `:173`, with its comment (row 7).
- `claude/.claude/hooks/enforce-marker-script-shape.sh` — row 13.
- `claude/.claude/hooks/require-ready-for-review.sh`:
  - the four-step `resume` instruction, its sentence "That review may predate this run." (row 24) and its subagent clause, ahead of "Run the /ready-for-review skill now" in the push deny (row 11);
  - the comment at `:445-446` (row 11);
  - seven bullets under the header's Known gaps at `:60` (rows 27, 39), one each for:
    - `resume` and the `activate` refusal as cooperative routing inside `marker.sh` (row 39);
    - `deactivate` then `activate` (row 9);
    - a bare `activate` under a new session id (row 31);
    - the halted-run release with steps 4-6 unfinished (row 33);
    - a matched review that predates the run or comes from another session (row 24);
    - the run record's persistence and accumulation (row 7);
    - its session keying, which lets a session resume from another tree (rows 6, 19, 24);
  - the header comment at `:34-35` says a forked or fresh session, not any resumed session, gets a new session id, the same correction as `docs/hooks.md:475` (row 7).
- `claude/.claude/hooks/require-code-review.sh:30` — the same session-id comment correction.
- `claude/.claude/hooks/require-plan-review.sh:56` — the same session-id comment correction.
- `claude/.claude/settings.json` — the allow entry after `:15` (row 14).
- `claude-skills/skills/ready-for-review/SKILL.md` — line 37 (row 12), and line 163, step 9's clause that `deactivate` also removes the run record, which persists until that step (row 9).

Docs:

- `docs/design-decisions/cumulative-review-marker-keyed-on-normalized-diff.md` — "Consumer premise" at `:86-92` (rows 18, 20, 38).
- `docs/hooks.md`:
  - `:428` and `:497` name `resume` among the gate-releasing ops;
  - `:475` says a session forked with `--fork-session`, or a fresh one, gets a new session id, where it now says any resumed session does (row 7);
  - `:620` gains the ready-for-review qualifier (row 34);
  - `:640` says the push deny names `resume`, not `activate`, and that `activate ready-for-review` refuses an open, lapsed run.
- `docs/cursor-adapter.md` — under "Marker-gated gates", `resume` among a restricted subagent's releases at `:328`, and the fourth sandbox residual at `:334` with its count at `:330` (row 50).
- `docs/scripts.md:159` — one sentence on `resume` and the refusal, deferring to `marker.sh --help` for exit statuses.
- `CHANGELOG.md` — an Unreleased entry. It says the change is live on `git pull`. It also says a running session loads the new step-0 text on its next `/ready-for-review` invocation, and that until then the refusal and push-deny messages carry the commands.

An unlabelled line anchor into a test file, in this section or in the ledger, is a merge-base line: `git show 8f25fcb8:<path>`.

Tests:

- `claude/.claude/tests/helpers.py` — the five constants and the run-record name builder row 23 lists.
- `claude/.claude/hooks/tests/_lib_sh_helpers.py`:
  - `rfr_run_record(home, session_id)` (row 23);
  - a `config_dir=None` keyword on `rfr_run_record` and `rfr_active_marker`, so the config-dir tests build their paths through these helpers (row 46);
  - `READY_FOR_REVIEW_ACTIVE_DIR_NAME`, defined once here and imported by `test_marker_script.py` and `test_require_ready_for_review.py` (row 46);
  - `write_fake_gh_pr_exists(bin_dir)`, extracted from `test_require_ready_for_review.py`'s `fake_gh_pr_exists` fixture, which now calls it. `test_marker_script.py`'s push-gate round-trip test is its second consumer.
- `claude/.claude/hooks/tests/conftest.py` — a `config_dir=None` keyword on `_seed_session`, so the config-dir tests seed their session through the shared helper (row 46).
- `claude/.claude/hooks/tests/test_marker_script.py`:
  - a new `TestMarkerScriptResume`, whose refusal cases each start from the pass fixture with exactly one precondition removed and assert exit 3, no marker written, and stderr naming their own cause's remedy:
    - pass: with the record seeded and the cumulative review live, `resume` exits 0, the marker holds `_active_bypass_marker_content(os.getpid())`, the record remains, and `status` reads `live` on the same fixture, reusing the recipe at `:4151-4167`;
    - no record, with the cumulative review live;
    - the diff changed after the write, naming the `deactivate`-then-`activate` restart;
    - the matching review's marker moved to another repo's hash: `resume` refuses with the no-match message, so a review recorded for another tree releases nothing (row 53);
    - a failed computation: the failing `gh` shim with origin's refs removed, so `pr-diff-against-base.sh` exits 1 at `:120-122` or `:127-134`. Its stderr also names `pr-diff-against-base.sh` and the cap clause's restart. That fixture fails without the cap firing, so the test pins the shared message, not a cap-specific path;
    - `resume plan-review` exits 2 naming `'resume' supports: ready-for-review`;
    - run from a non-git directory, `resume` exits 2, not 3, and writes no marker (row 49);
    - an empty cumulative diff, from an open run with no review, since no review can hold that diff's value: the failed-computation refusal names the empty diff (row 35);
    - an unwritable active directory: `resume` exits 1, names the directory and writes no marker, the exit-1 leg of row 11's stop rule;
    - a clean review recorded under another session in the same repo: `resume` exits 0. This pins row 24's residual, which row 52 accepts, so a change that closes that residual flips it;
    - the push-gate round trip: the gate denies the push from the lapsed state and allows it once `resume` exits 0, with `write_fake_gh_pr_exists` as its `gh`.
  - `["resume", "ready-for-review"]` joins `ALL_MARKER_SUBCOMMAND_ARGS` (`:474-493`).
  - `activate ready-for-review` writes the record, and every other skill's `activate` writes none.
  - `activate` refuses with the record present and each lapse:
    - an absent marker;
    - a marker holding `os.getpid()` aged past 60 minutes through `_write_active_bypass_marker_file(age_seconds=...)`. This case also asserts the marker evicted and the record kept.

    Each case asserts:
    - exit 3;
    - no marker written;
    - stderr names `READY_FOR_REVIEW_RESUME_COMMAND`;
    - stderr carries row 8's three exit-status clauses, each pinned with its status guard;
      - so the exit-0 pin starts at "If it exits 0,", as `TestReadyForReviewStep0RefusalBranch` pins each of step 0's four ordered routing sentences with its status guard;
    - stderr names neither `marker.sh deactivate ready-for-review` nor `marker.sh activate ready-for-review`.
  - `activate` succeeds with the record and a fresh live marker.
  - A failed record write makes `activate` exit 1 and leaves a live marker in place, with no rollback (row 8). The test seeds the marker with another live PID and asserts it holds `_active_bypass_marker_content(os.getpid())` after the exit, which pins row 8's write order: marker first, record second.
  - With `CLAUDE_CONFIG_DIR` set, `activate` and `resume` resolve the marker and the run record only under it. `resume` also resolves the `cumulative-review` markers only under it. A same-session decoy under `$HOME/.claude` changes no verdict:
    - a live marker there does not lift `activate`'s refusal of a lapse in the config directory (row 48);
    - a record or a matching review there does not release `resume`.
  - `deactivate`:
    - from the refused state (record present, marker lapsed), it removes the record, after which `activate` succeeds;
    - run from a non-git cwd, it still removes the record;
    - `TestMarkerScriptActiveBypassRoster`'s round trip asserts no record remains.
  - Another session's record, for both a different id and an id that extends this session's:
    - `activate` writes its own record and leaves the other's;
    - `resume` refuses with the no-record message;
    - `deactivate` removes only its own record.
  - `clear-stale` keeps a `.run-started` record beside a live and a dead marker, mirroring `:3345-3374`.
  - `--help` names `resume`, and its `activate` and `resume` entries each state exit 3.
  - Unedited, and still green: `TestMarkerScriptStatusUsageBannerCompleteness` (`:6008`), and `TestMarkerScriptSessionMissing` and `TestMarkerScriptSessionIdValidation` over the new `ALL_MARKER_SUBCOMMAND_ARGS` row.
- `claude/.claude/hooks/tests/test_enforce_marker_script_shape.py`:
  - `TILDE_MARKER_SHAPES` (`:105-129`) and `NON_ARRAY_SUBCOMMANDS` (`:4319-4326`) take the shape from `READY_FOR_REVIEW_RESUME_COMMAND`;
  - `test_valid_marker_chains_allowed` (`:311`) gains `write cumulative-review && resume ready-for-review` (row 32);
  - a `test_resume_denied_for_no_release_agents` beside `:859` asserting the roster deny's "cannot release a review gate" text, not only `deny`;
  - `marker.sh resume plan-review`, and the shape with an extra argument, are denied as invalid shapes;
  - `test_roster_agent_denied_for_marker_sh_just_before_resume_context` pins row 13's accepted false-deny, so the Out-of-scope word boundary would flip it.
- `claude/.claude/hooks/tests/test_require_ready_for_review.py`:
  - the push deny, with no marker and after an eviction, names the resume command in a routing sentence that ties "retry the push" to exit 0 (row 11). It carries the stop rule, the sentence "That review may predate this run." (row 24) and the subagent clause with its override. The routing sentence, the exit-3 sentence, the stop rule and the no-run-midway sentence appear in row 11's order, and they and the subagent clause all precede "Run the /ready-for-review skill now";
  - the `gh pr ready` and `gh pr create` denies do not name it, with no marker and with a live marker beside `:2173`;
  - `:774`'s docstring changes, and its no-`activate` assertion stays;
  - its inline live-marker seed blocks call `seed_live_active_marker` instead, so only one docstring still spells `.ready-for-review-active.d`.
- `claude-skills/skills/tests/test_per_account_path_contracts.py` — a `_MARKER_TRIPLE_SITES` row (`:70-86`) for the new SKILL.md site, from `READY_FOR_REVIEW_RESUME_COMMAND`.
- `claude-skills/skills/tests/test_ready_for_review_skill.py` — `TestReadyForReviewStep0RefusalBranch`, a prose tripwire pinning step 0's exit-3 branch (row 12).
- `claude/.claude/scripts/tests/test_cursor_adapter_install_sandbox_dirs.py` — for ready-for-review, `:177`'s exact listing after `activate` becomes the session id plus its record, built through `ready_for_review_run_record_name`, and the listing after `deactivate` stays `[]`.
- `code-file-size-exceptions.toml` — the ceilings of `marker.sh`, `enforce-marker-script-shape.sh`, `helpers.py`, `test_marker_script.py`, `test_enforce_marker_script_shape.py` and `test_require_ready_for_review.py`, set to the values `test_code_file_size.py` prints. This branch leaves `_lib.sh`'s ceiling unchanged.

Projected diff: about 1150 changed lines, the 1006 insertions and 144 deletions `git diff --cached --shortstat 80af49e5 -- . ':!.claude/plans'` reports for the staged tree (row 54). `git diff --numstat` with the same arguments splits them:

- 616 in `test_marker_script.py`, 588 insertions and 28 deletions.
- 534 across every other file above.

## Verification

Scoped to the diff, using this repo's `CLAUDE.md` Commands:

```bash
scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py
scripts/list-shell-files.sh | xargs -0 scripts/venv-run.sh shellcheck
scripts/venv-run.sh ruff check claude/.claude/ claude-skills/ plugins/ evals/
```

`select-tests.py` selects the full suite for this diff, because `claude/.claude/tests/helpers.py` is in its `GLOBAL_TRIGGER_PATHS` (`select-tests.py:577-580`). That is the first full-suite case this repo's `CLAUDE.md` allows, so no run is widened by hand. Because every run is the full suite, any failure outside the new or edited assertions is first reproduced at the merge-base, per the global `CLAUDE.md` rule, before it is treated as in scope.

The new and edited assertions need no baseline run, because the base's outcome for each follows from the base's code:

- Every `resume` test fails on the base, which exits 2 with `unknown subcommand 'resume'` (`marker.sh:515-518`).
- The record and refusal tests fail on the base, which writes no record and never exits 3.
- The push-deny assertions on the resume command, its place, its stop rule and its subagent clause fail against the base text at `require-ready-for-review.sh:447`.
- The Cursor sandbox listing fails on the base, which writes no record.
- `test_resume_denied_for_no_release_agents` fails on the base, whose deny for that shape is the invalid-shape text, not the roster bar's "cannot release a review gate".
- `TestPrescriptionAllowlistAlignment`, `TestMarkerRegistryShapeCountConsistency` and `test_marker_triple_site_stays_unmigrated` pass on the base, and must still pass once the shape, its allow entry and its SKILL.md site land together.

Before the PR:

- `claude-skills/skills/ready-for-review/SKILL.md` has at most 200 lines, the cap at `check-skill-length.sh:152-153` (row 12).
- After syncing with the default branch, re-derive the `helpers.py` and `_lib.sh` ceilings in `code-file-size-exceptions.toml` from the values `test_code_file_size.py` prints on the synced tree.
- Run `/code-review` before committing.
- Run `/skill-review` for the SKILL.md change, which `require-skill-review.sh` enforces at commit.
- The PR body states the rationale for the debts rows 9, 31, 33 and 52 accept, as row 27 requires, and for the shape and chains rows 16 and 32 accept. Row 52's rationale is row 24's: the residual releases nothing rows 9 and 31 do not already release unchecked.

## Out of scope

- **The active marker's 60-minute idle window, PID-liveness eviction and touch-on-use refresh.** `_lib_active_bypass_marker_live` applies them to every active-bypass skill's marker, not only the ready-for-review release this plan's `Ask:` scopes. `resume` re-arms within them without changing any (`claude/.claude/hooks/_lib.sh:3454-3562`, `docs/hooks.md:620-632`). The marker's session-wide scope is the push-window entry below.
- **Raising `check-skill-length.sh`'s 200-line cap on `ready-for-review/SKILL.md`.** Row 12 adds no line.
- **The pre-approved, unchecked `write ready-for-review`, `write cumulative-review` and `write verification`.** Each attests only the caller's word. `docs/design-decisions/ready-for-review-bypass-releases-push-only.md:14` and the gate header's threat-model bullets record this. Changing completion-marker authority is a separate change.
- **`resume`, a run record or an `activate` refusal for the other four active-bypass skills** (row 4).
- **Dropping `activate ready-for-review` from `permissions.allow`.** The engineer kept the entry (row 10), which leaves row 9's residual as accepted debt.
- **The session-wide, repo-agnostic push window** that `resume` re-arms (row 19, GH-502).
- **Sweeping a dead session's run record.** An accepted one-file leak (row 7).
- **`marker.sh status` and `session-marker-dashboard.sh` reporting the run record or naming `resume`.** Neither is needed for the re-arm. The push deny is where the agent needs the command.
- **Narrowing the push deny's `resume` instruction to a run the agent is still executing.** The engineer accepted the halted-run release instead (row 33).
- **A word boundary after the op in `_script_op_scan`'s raw-text detector.** It would also narrow the existing `write` and `activate` denials of an `irreversible` gate, which `.claude/rules/hook-conventions.md` bars on false-positive cost alone. The `resume-context.sh` over-match is row 13's accepted false-deny.
- **A Cursor sandbox test row for `resume`.** It writes only the active marker, in the directory the ready-for-review activation row already pins.
- **Splitting `test_marker_script.py`.** `code-file-size-exceptions.toml` already marks it `split pending` under issue 1530, so this plan's new classes land in it and raise its ceiling, and that split is a separate change.
