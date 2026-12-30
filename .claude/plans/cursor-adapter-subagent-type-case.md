# Match agent types case-insensitively in the agent-type gates

## Context

Goal: a Cursor subagent whose `subagent_type` arrives lowercase (`explore`) gets the same bars as the same type spelled `Explore`.

Ask: my proposal, "make the gate's type match case-insensitive and not investigate further", accepted by the engineer's answer "Yes please".

Cursor (Grok Build 3.36) sends `subagent_type` in lowercase. The gates match types case-sensitively (`has($type)` in `gate-agent-tools.sh`, and the review-only roster in `_lib.sh`). Today an unattributed Cursor subagent falls to the malformed-entry path and is held to Read and Grep. A separate PR (the newline-joined `subagent_id` fix) makes such a subagent attributed, so an `explore` entry would then meet no rule and fail open. The follow-up must hold under Claude Code too: case-folding may not widen any allowlist or weaken any bar.

Series: this plan is the second of two PRs. The first, the newline-joined `subagent_id` fix, is open and must not merge until this one lands or the engineer decides otherwise.

## Approach

When the shim reads a marked call's active set, it replaces each entry's type with the agent name equal to it under case folding, drawn from the allowlist table's names and the roster names no agent file has, today `Plan`. `gate-agent-tools.sh` and the four agent-keyed hooks then receive `Explore` for a Cursor `explore` and `Plan` for a Cursor `plan`, and apply those agents' limits and bars with their own exact match unchanged.

The guarantee covers spellings equal under case folding, not every spelling Cursor might resolve to the same agent (Out of scope). The marked call's log line records each type as sent that the fold changed. No hook, `_lib.sh` roster or Claude Code path changes. `install` and the shim refuse a set of names holding two that differ only in letter case, and a test pins the roster-only names to `_lib.sh`'s roster.

**Scope: the shim only.** The engineer left this choice to the architect and said "I think adding case insensitivity everywhere is safe" (row 2). That holds in the sense the Context's constraint asks about: at every site that keys a bar on the type, a type that matches no name gets the most permissive verdict, so a fold there only adds matches, and an added match only adds limits or bars (row 5). This plan still folds only in the shim, for four reasons:

- The shim fold hands every hook the target's spelling for any Cursor type that matches a table name or a roster-only name. Each exact compare downstream therefore already matches a case variant of every name a hook keys a bar on. A second fold downstream changes no Cursor verdict (rows 3, 4, 19).
- Under Claude Code no payload carries this mismatch, because hooks receive the agent's own frontmatter `name` (given G2). A fold in `_lib.sh` would still change Claude Code verdicts for every stow consumer whose repo defines an agent named `plan` or `explore`, the lowercase spelling that same doc asks for. Such an agent would meet `Plan`'s or `Explore`'s review-only and no-gate-release bars and be denied tracked-file and marker writes it makes today (row 9). `test_lib_payload_matchers.py:238-267` pins that exact match, refusing `PLAN-ARCHITECT` and `CODE-WRITER`.
- Two sites that read a type are not bars (row 10). `log-reviewer-round.sh:148-150` matches `plan-architect` to clear the round count and write the latch that releases `require-architect-consult.sh`. A fold there lets a case-variant dispatch release the consult gate. That is right only if the harness ran `plan-architect` for that spelling, and neither harness is verified to do so. `_review-ledger-lib.sh:332` validates a ledger lane name through `_lib_is_reviewer_persona`, and a fold there admits lane spellings the ledger refuses today.
- `_lib_list_contains` also checks `_review-ledger-lib.sh`'s verdict, stop-rule, pass-kind and DEFER-criterion lists (`:132`, `:158`, `:186`, `:283`), so the fold cannot go in that primitive (row 10). "Everywhere" therefore means a second, agent-only compare primitive and edits to four roster predicates, three single-name literals, the gate's jq lookup and three transcript-analysis modules, against one function in the shim.

`gate-agent-tools.sh` runs only under Cursor, so the second reason does not reach it, and only redundancy argues against a second fold in its jq as a backstop. Row 4 shows that `read_marked_set` is the only path that builds the gate's `agents`, so such a backstop would guard no input the gate can receive. This plan keeps the one layer, which Verification 1's classify rows pin.

So folding everywhere is safe at the bar sites, the gate and the twins included. It is not needed, it changes Claude Code verdicts that no defect asks to change, and two of its sites are not bars. Folding the hooks for Claude Code's own sake would be a separate change with its own goal.

**M1 — The fold at the read.** `read_marked_set` (`hook-shim.py:1871-1884`) is the only path from the active set to a hook (row 4). After its install-current check, it returns each entry with its type replaced by the fold target equal to it under `str.casefold`, or as read when no target is. The targets are the recorded table's names and M3's built-in names. Everything downstream then uses the target's spelling:

- the gate's lookup and its `unique` over types;
- each twin run's `agent_type`, and `run_per_type`'s grouping by type;
- the distinct-type count behind the running-sibling sentence and the timeout text;
- the stale-entry sentence and the log's `denier` field.

`read_marked_set` also sets a new `folded` field on the marked call's log line (row 21):

- It holds the distinct types as sent that the fold changed, in sorted order, joined by `+`. The log grammar allows `+`, and no type the fold changes holds one, because no target does.
- A call whose types all matched exactly writes no such field, so a folded call reads apart from an exact one.
- It takes `denier`'s maximum of 64 and the log's overflow rule (`hook-shim.py:107`, `:340-346`). An ASCII variant such as `explore` therefore logs as sent, and a non-ASCII one logs as the overflow token.
- It needs a `LOG_FIELDS` row (`:115-136`), a `CallState` attribute (`:269-290`) and a `log_call` key (`:2195-2212`). The comment above `LOG_FIELDS` that names a marked call's fields (`:110-114`) is corrected to include it.

Deny text keeps the target's spelling. The gate builds its own deny in a file this plan does not edit, so only the log reaches every folded call (row 20).

One new shim function holds the fold rule, and `install` reaches it as M2 describes, so the two cannot drift. `publish_active_entry` is unchanged, so an entry file keeps the type Cursor sent. `str.casefold` is the standard library's caseless-match primitive. Every target fits `[A-Za-z][A-Za-z0-9-]*` (`install.py:110-111`), so on the target side it equals ASCII lowercasing. On the type side it also maps a non-ASCII case variant, such as `ſ` (U+017F) for `s`, onto a name. An ASCII-only fold, which the adapter's credential arms use (`docs/cursor-adapter.md:663`), would leave such a variant matching no name and meeting no limit. By row 5 a match only adds limits and bars, so the wider fold is the stricter one.

**M2 — The collision refusal.** The fold picks one target only while no two targets are equal under it. Both readers of the targets refuse a set that breaks this:

- Shim: `agent_tools_table_is_usable` (`hook-shim.py:1962-1968`) also refuses a table whose names, with M3's built-in names, hold two different names equal under the fold. A recorded table that breaks this reads as a stale install (`:1840-1846`). A marked call whose parent's set holds an entry then denies with the stale-install outcome, Read and Grep included (`:1882-1883`). One whose parent's set is empty passes Read and Grep and denies every other tool that way (`:1862-1865`).
- Install: `agent_tools_table` (`install.py:153-193`) keeps its exact-duplicate refusal and adds one for a name that differs from an earlier file's name, or from a built-in name, only in letter case. It names the file and its name, names the other file or says the other name is a harness built-in's, and writes nothing. Its message says that names are compared with letter case ignored. The docstring's list of refusals (`:156-162`) is corrected to include it.
- Seam: `agent_tools_table` keeps its one-argument form and reaches the fold function and the built-in names through `load_shim()`, as `parse_json_bytes` reaches the shim's parser (`core.py:445-451`). Both production callers load the shim before the call, so its failure kinds stay as they are, and the four one-argument stubs need no edit (row 23). `check` calls it inside its load-failure handler (`check.py:520-529`), so a checkout holding such a pair shows there as a finding.

Only a hand-edited record, or one an earlier `install` wrote from a checkout holding such a pair, reaches the shim's check. Its stale-install deny sends the engineer to `install`, which then refuses with the collision message, so the stale-install Recovery entry needs no new case.

**M3 — The built-in fold targets.** `Plan` is the one roster name with no agent file (row 6). A fold onto the table's names alone would leave a Cursor `plan` meeting none of `Plan`'s bars (row 18), and the engineer chose that roster-only names fold too (row 16). A shim constant lists them, today `Plan`, and M1 folds onto them beside the table's names. The gate then receives `Plan`, which the table does not hold, so it applies no tool limit, as it does for an unmatched type today (`gate-agent-tools.sh:66`). The twins apply `Plan`'s review-only and no-gate-release bars (`_lib.sh:5781-5782`, `:5869-5873`).

The constant sits in the shim rather than in the install record. The shim the hooks run and `_lib.sh` are both stowed files that resolve into the checkout, so one pull changes both, while a recorded list would change only at the next `install` (row 22). The constant repeats one name `_lib.sh` holds, which `claude/.claude/CLAUDE.md:25` allows as "a small duplicated value that beats a bad abstraction". The abstraction it beats is a bash read of `_lib.sh` in `install` and `check` plus a new record key (Alternatives).

A test pins the constant to the roster. It sits beside the Edit-without-Write tripwire in `test_cursor_adapter_install_agent_tools_table.py` and reads the real agent files and `_lib_no_gate_release_agents`, which holds the review-only and plan-writer rosters (`_lib.sh:5869-5873`). It asserts:

- the constant equals the roster names the real table does not hold;
- the production fold returns every roster name unchanged over the real table;
- the shim accepts the real table, and refuses a copy that also holds `plan`, the seeded control.

`test-conventions/SKILL.md` § "3. Design for testability" asks a test that reads another domain's files by path to declare that reach. So `claude/.claude/scripts/_named_tests.py` adds the install table test to `_AGENT_TESTS` (`:57-60`) and to the `hook-shim.py` entry (`:221`), and adds the new test file to the latter. The `_lib.sh` reach stays CI's, because `_lib.sh` has no entry there and an entry would replace its name match (`_named_tests.py:79-80`).

**M4 — Docs.** `docs/cursor-adapter.md` must say:

- in "Subagent attribution" (`:92`):
  - the adapter matches an entry's type to a table name, or to `Plan`, with letter case ignored by Unicode case folding, so a non-ASCII case variant matches too;
  - a type that matches no name meets no limit;
  - `install` refuses two agent files whose names differ only in letter case, and an agent file whose name differs from `Plan` only in letter case.
- in the Limitations entry on shared names (`:594`): a consuming repo's agent or a Cursor built-in whose name equals a harness agent's name or `Plan`, letter case ignored, meets that agent's limits and bars. A repo's own `explore` agent therefore meets `Explore`'s, and a Cursor `plan` meets `Plan`'s bars (rows 13, 16, 17). While it runs, such a subagent also restricts its siblings' calls as the entry at `:606-611` describes, an Agent or Task call included (row 17).
- in the Limitations entry on the pending premise (`:599`): the letter-case pending mark goes. A sitting saw Cursor send `explore` for `Explore`, and the adapter ignores letter case for that reason. Whether that subagent was `Explore.md` or a Cursor built-in of that name is unrecorded. The premise that the type names the agent Cursor ran, letter case aside, stays pending. The marked call's `folded` log field shows the type Cursor sent wherever the fold changed it.
- in a new Limitations sub-item beside `:599`: the Task call's `subagent_type` and the subagentStart and subagentStop `agent_type` reach their hooks as Cursor sent them (Out of scope). A reviewer persona dispatched under a case variant therefore counts no review round and meets no consult gate, while its subagent's calls meet the persona's bars.

**M5 — Sequencing against the `subagent_id` PR.** That PR edits `parse_active_entry`, `run_subagent_start` and `run_per_type`, adds `is_valid_entry_id`, raises the `hook-shim.py` ceiling and edits five test files (row 11). This plan's shim edits stay in `read_marked_set`, `agent_tools_table_is_usable`, `LOG_FIELDS`, `CallState`, `log_call` and new code beside `agent_tools_table_is_usable`. Its edits to the two test files that PR also edits sit clear of that PR's hunks (row 24). Git therefore merges `hook-shim.py` and both test files without a conflict. The one conflict is the ceiling row in `code-file-size-exceptions.toml`, whose value is `hook-shim.py`'s exact line count. Per the Series line, this PR merges first. The other PR then rebases and resolves that row by the table's own conflict rule (`code-file-size-exceptions.toml:19-24`): keep either value, run the check and write the value it prints. That PR's added tests plant `plan-architect` and `general-purpose`, which the fold leaves as they are, because one equals a target and the other matches none (row 24). Only the Series line and the human merge hold that order, since neither PR's code can enforce it.

**The adapter plan.** `.claude/plans/cursor-adapter.md` records exact matching in requirement 8 (`:2540`) and its row 455, whose quote "Keep (a), drop the fold (Recommended)" dropped this same fold, drafted at `:5713`. The engineer accepted that this plan reverses that choice (row 17). The adapter plan's PRs have merged (row 12). `claude/.claude/rules/approved-plans.md` bars updating an approved plan's claims for a later change unless the engineer asks, so that plan gets no revision note. This plan is the record of the reversal (rows 1, 17). OD18's option (a) stands, and row 13 states what the fold adds to it.

**Threat model.** `gate-agent-tools.sh`'s tier line is `cooperative, untrusted-input` (`:3`), and its input changes, because the shim now hands it the target's spelling. A steered parent or a planted entry can choose the type. The fold only maps a type that matches no name onto one, and each consumer gives an unmatched type its most permissive verdict (row 5). So, on a current install, no type gains a tool or loses a bar.

One window falls outside that. The table's names are install-time data, while the hooks read their rosters live (row 22). Suppose a pull renames an agent file and its roster entry by letter case only. Until the next `install`, a Cursor type spelled as the new name folds onto the recorded old name, which the roster no longer holds, so it loses the twins' bars. The gate keeps its limit from the recorded table. `check` reports the drift, and `docs/cursor-adapter.md:92` already asks for `install` after a pull that changes an agent file. M3's built-in names have no such window.

A spelling outside case folding, such as one with a trailing space, still matches no name and meets no limit, as today (Out of scope). No gate file is edited, and no tier line changes.

Alternatives set aside:

- Fold in the gates and hooks too: the scope reasons above.
- Fold at the publish in `run_subagent_start`: an entry published before this change, or planted, would keep its raw type. Meeting no limit, it would lend its tools outside the Agent class to every sibling (`gate-agent-tools.sh:15-16`), which the fold at the read prevents.
- Fold only in the gate's jq, with `ascii_downcase` in `permits`: the four twins would still receive `explore` and apply no bar.
- Record the roster-only names at `install`, read from `_lib_no_gate_release_agents`: the record would lag `_lib.sh` after a pull until `install` re-runs (row 22). `install` and `check` would also need a bash read of `_lib.sh` and a new record key, which either makes every existing install stale or leaves it unfolded until it re-runs.
- Read `_lib.sh`'s rosters in the shim: a bash call on every marked call.
- An ASCII-only fold: M1's last paragraph.
- Try an exact match first, then the fold, in place of M2's refusal: a recorded table with two such names would still need a rule for a variant of both, and leaving it unmatched gives it no limit. M2 fails closed instead.

**Assumption ledger**

Root: a Cursor subagent whose `subagent_type` differs only in letter case from an agent name in `claude/.claude/agents/` meets none of that agent's tool limits or agent-keyed bars. The shim passes the type on as read, and the gate and the hooks match names exactly.

Givens:

- G1. Cursor decides what `subagent_type` holds, and one acceptance sitting saw `explore` for the agent file named `Explore`. Beyond reach: the vendor owns the payload.
- G2. Under Claude Code, hooks receive an agent's frontmatter `name` as `agent_type`, and the documented `name` form is lowercase letters and hyphens (`claude-skills/skills/agent-review/REFERENCES.md:10`, quoting Claude Code's subagent doc). Beyond reach: the vendor defines both.

Rows:

1. [assumption] The fold goes in, and what Cursor's `explore` is, and what the parent's Task call typed, go uninvestigated. The label accepted the session's proposal "make the gate's type match case-insensitive and not investigate further", whose wording is the session's. [engineer-verified: "Yes please"] — anchors: root
2. [assumption] The engineer left where the fold goes to the architect and stated a preference for folding in the gates and hooks too. The answer replied to the session's question of where to fold case. The three options it showed, shim only, gates and hooks too, and exact match, were the session's. [engineer-verified: "Ask the architect. I think adding case insensitivity everywhere is safe"] — anchors: root
3. [mechanism] M1, the fold in `read_marked_set` — anchors: row1, row4, row5 — both consumers take their types from this one reader, so one function covers the gate, the twins and every sentence that names a type.
4. [assumption] `read_marked_set` is the only path from the active set to a hook. Its only callers are `run_classify`, which builds the gate's `agents` from its return (`hook-shim.py:1976`, `:1986`), and `run_hook`, which hands it to `run_per_type` (`:2124`, `:2135`). `cursor_adapter/check.py:258` only tests an entry's shape. [verified: `git grep` of `read_marked_set`, `read_active_set` and `parse_active_entry` under `claude/.claude/scripts/`, this revision] — anchors: root
5. [assumption] Each consumer gives a type that matches no name its most permissive verdict. The gate gives it no limit (`gate-agent-tools.sh:66`). Each twin skips its bar on a roster miss (`deny-reviewer-tree-mutation.sh:294-296`, `deny-plan-writer-off-plan-writes.sh:110`, `enforce-marker-script-shape.sh:447`, `:891`, `:976`, `require-diff-size-prompt.sh:163`). So mapping such a type onto a name only adds limits and bars. [verified: read this revision] — anchors: root
6. [assumption] The 14 agent files' names are distinct under the fold, and `Explore` is the only one with an uppercase letter. Every roster name equals an agent file's name exactly, except `Plan`, which has no agent file. [verified: `grep '^name:'` over `claude/.claude/agents/*.md`, and `_lib.sh:5770-5783`, `:5820-5822`, `:5869-5873`, this revision] — anchors: root
7. [mechanism] M2, the collision refusal — anchors: row3, row6, row19, row23 — the fold maps a variant to exactly one name only while no two names fold equal, and `install` names the file that breaks that.
8. [mechanism] M3, the roster tripwire — anchors: row3, row6 — a later agent file named as a roster-only name in other letter case would fold that roster spelling off its bars. — superseded by row19: the tripwire as M3's whole form, and this reason, since M2 now refuses an agent file whose name differs from a built-in name only in letter case
9. [assumption] A fold in `_lib.sh`'s roster predicates would hold a consuming repo's agent named `plan` or `explore` to the review-only and no-gate-release bars under Claude Code, and it meets neither today. [verified: `_lib.sh:5770-5783`, `:5797-5805`, `:5811-5815`, `:5882-5886`, this revision; given G2] — anchors: row2
10. [assumption] Two type reads are not bars. For a `plan-architect` dispatch, `log-reviewer-round.sh:148-150` writes the latch that releases `require-architect-consult.sh` (its header, `:16-20`). `_review-ledger-lib.sh:332` validates a ledger lane through `_lib_is_reviewer_persona`. `_lib_list_contains` also serves `_review-ledger-lib.sh:132`, `:158`, `:186` and `:283`. [verified: read and `git grep`, this revision] — anchors: row2
11. [assumption] The `subagent_id` PR changes `hook-shim.py`'s `parse_active_entry`, `run_subagent_start` and `run_per_type`, adds `is_valid_entry_id` and raises the `hook-shim.py` ceiling. It edits `_cursor_gates_helpers.py`, `test_cursor_adapter_gates_attribution.py`, `test_cursor_adapter_gates_twin_runs.py` and `test_cursor_adapter_install_host_pid_writer.py`, and adds `test_cursor_adapter_gates_attribution_id.py`. [verified: `git diff main...cursor-adapter-subagent-id-newline`, this revision] — anchors: root
12. [assumption] `.claude/plans/cursor-adapter.md`'s PRs have merged. [verified: `git log main -- .claude/plans/cursor-adapter.md` lists #1681, #1720 and #1748, this revision] — anchors: root
13. [assumption] Under Cursor, a subagent whose type is a case variant of a harness agent's name meets that agent's limits and bars. That holds whether it is that agent's file run by Cursor, a Cursor built-in of that name or a consuming repo's own agent, because the shim reads no workspace agent file (OD18's option (a)) and cannot tell them apart. A repo's own `explore` agent therefore meets `Explore`'s list, Read, Grep and Glob (`Explore.md:6`). Today it meets no limit, and Claude Code gives it its own `tools:` line. [unverified: the architect's reading of what row 1 and OD18's option (a) imply, not shown to the engineer] — anchors: row1, row3 — superseded by row17: that the bars, beyond the limits, and the running-sibling effect were not shown to the engineer
14. [mechanism] M5, the sequencing — anchors: row11, row24 — the two PRs' hunks stay apart, so the rebase meets one conflict, which a documented rule resolves.
15. [assumption] The engineer accepted the shim-only fold with its parity consequence, asked as: under Cursor, a subagent whose name matches a harness agent's name apart from letter case, such as a repo's own `explore`, meets that agent's limits, documented in Limitations. The answer is the selected label; the option's description was the session's. [engineer-verified: "Accept, shim-only fold (Recommended)"] — anchors: root
16. [assumption] The engineer chose that `install` also records roster-only names (`Plan`, which has no agent file) as fold targets, asked as: a Cursor `plan` subagent would otherwise run without Plan's review-only bars. The option description was the session's. [engineer-verified: "Also fold roster-only names (Recommended)"] — anchors: root
17. [assumption] The engineer accepted three wider effects asked together: the twin hooks' bars apply to a folded type and not only tool limits, a running folded `explore` sibling subjects other subagents to Explore's Agent-class and review-only bars, and this plan reverses the adapter plan's row 455 choice to drop the fold. The three effects were the session's wording. [engineer-verified: "Accept all three (Recommended)"] — anchors: root
18. [assumption] Dropped form of M3 (/plan-review round 1): a tripwire over the table's names alone left `Plan`, a roster name with no agent file, outside the fold's targets. A Cursor `plan` then stayed unmatched and met none of `Plan`'s review-only and no-gate-release bars. [verified: `_lib.sh:5781-5782`, `:5869-5873`; `test_agent_roster.py:742`, this revision] — anchors: root
19. [mechanism] M3, the built-in fold targets — anchors: row16, row18, row22 — a shim constant lists the roster names no agent file has, and M1 folds onto them, so a Cursor `plan` meets `Plan`'s bars. The constant changes with `_lib.sh` on a pull, and a test pins it to the live roster.
20. [assumption] After the fold, the type Cursor sent survives only in the entry file, which a subagentStop removes (`hook-shim.py:1822-1830`). The gate's deny names the types it receives (`gate-agent-tools.sh:75-80`), and the stale-entry sentence and `denier` take `run_per_type`'s type (`hook-shim.py:2158-2162`). A log value outside `[0-9A-Za-z._:+-]` or past its field's maximum logs as the overflow token (`:107`, `:340-346`). [verified: read this revision] — anchors: root
21. [mechanism] M1's `folded` log field — anchors: row20 — the marked call's line records each type as sent that the fold changed, so a folded call reads apart from an exact one and G1's spelling stays in the log after the entry is gone. It adds no probe, so row 1's waiver stands.
22. [assumption] The shim the hooks run and `_lib.sh` are stowed files that resolve into the checkout, so a pull changes both at once. The table's names change only at the next `install`. [verified: `install.py:296-317` refuses an `install` whose shim is not the stowed file; `gate-agent-tools.sh:44-45` sources `_lib.sh` from the stow tree; `docs/cursor-adapter.md:92`, this revision] — anchors: root
23. [assumption] `agent_tools_table`'s two production callers load the shim before they call it: `run_install` at `install.py:321`, and `check` in the left operand of `check.py:521`'s compare. `parse_json_bytes` already reaches the shim through `load_shim()` inside a reader (`core.py:445-451`). Four tests replace `agent_tools_table` with a one-argument stub (`test_cursor_adapter_install_agent_tools_table.py:107`, `:127`; `test_cursor_adapter_install_check_state.py:964`, `:986`). [verified: read and `git grep`, this revision] — anchors: root
24. [assumption] The `subagent_id` PR's hunks in `test_cursor_adapter_gates_attribution.py` start at `:595`, and its one hunk in `_cursor_gates_helpers.py` sits at `:435-441`. Its added tests plant only `plan-architect` and `general-purpose`, besides the malformed bytes in `_cursor_gates_helpers.py`. [verified: `git diff main...cursor-adapter-subagent-id-newline`, this revision] — anchors: row11

## Critical files

- `claude/.claude/scripts/cursor-adapter/hook-shim.py`: the fold function and the built-in names constant, placed beside `agent_tools_table_is_usable` (M1, M3). `read_marked_set` returns the folded types and sets the `folded` field, which `LOG_FIELDS`, `CallState` and `log_call` carry (M1). `agent_tools_table_is_usable` refuses two targets equal under the fold (M2).
- `claude/.claude/scripts/cursor-adapter/cursor_adapter/install.py`: `agent_tools_table`'s letter-case refusal, its message and its docstring's list of refusals (M2).
- `claude/.claude/scripts/_named_tests.py`: `_AGENT_TESTS` and the `hook-shim.py` entry gain the test files M3 names.
- `code-file-size-exceptions.toml`: the `hook-shim.py` row's `ceiling`, set to the file's new line count.
- `docs/cursor-adapter.md`: `:92`, `:594`, `:599` and a new Limitations sub-item beside `:599` (M4).
- `claude/.claude/scripts/tests/test_cursor_adapter_gates_attribution_case.py` (new): Verification 1's rows.
- `claude/.claude/scripts/tests/test_cursor_adapter_install_agent_tools_table.py`: Verification 2's rows, M3's test among them.
- `claude/.claude/scripts/tests/_cursor_gates_helpers.py`: `_marked_verdict` moves here from `test_cursor_adapter_gates_attribution.py:141`, beside `tool_call` (`:318`). It keeps its name, as `_assert_stale_install` is shared there under an underscore name.
- `claude/.claude/scripts/tests/test_cursor_adapter_gates_attribution.py`: imports `_marked_verdict` in place of its own definition.

Reuse:

- From `_cursor_gates_helpers.py`: `gates_env(table=...)`, `plant_entry`, `run_classify`, `marked`, `tool_call`, `decision`, `is_deny`, `twin_verdict`, `reference_verdict`, `REFERENCE_CALLS`, `workspace_repo`, `_assert_stale_install`, `RUNNING_SIBLING_TEXT`, `AGENT_TOOLS_TABLE`, `run_start`, `start_payload`, `read_entry`, `last_line`, `PERMISSIVE_TYPE`, `CODE_WRITER_TYPE` and the moved `_marked_verdict`.
- `Explore`'s real list from `load_adapter().agent_tools_table(str(CLAUDE_DIR / "agents"))["Explore"]`, as `test_cursor_adapter_gates_attribution.py:381` takes it.
- `SHIM_MODULE` from `_cursor_shim_helpers.py` for the fold function's unit rows and M3's test.
- `no_gate_release_agents()` (`claude/.claude/tests/helpers.py:273`) and `agent_file` from `_cursor_install_helpers.py`.

The new test file composes these and copies no helper. One `code-writer` dispatch covers the change, because the shim, install and test edits all turn on the one fold function.

Projected diff: about 380 lines (`hook-shim.py` about 35, `install.py` about 15, `_named_tests.py` about 4, the size table 2, the doc about 15, the two shared test files about 10, the new test file about 230, the install table test about 70).

## Verification

Run each command below as `<command> > <file> 2>&1`, each into a new file in one scratch directory made with `mktemp -d`.

1. The new file `test_cursor_adapter_gates_attribution_case.py` holds these rows, each against a table holding `Explore`'s real list beside `AGENT_TOOLS_TABLE` unless the row says otherwise:
   - Publish: a subagentStart whose `subagent_type` is `explore` runs through `run_start`. `read_entry` shows the entry still holds `explore`, a marked Write denies naming `"Explore"`, and that call's log line carries `folded=explore`.
   - An `explore` entry: a marked Write denies naming `"Explore"`, and a marked Read passes. Both verdicts equal an `Explore` entry's, whose log line carries no `folded` field. Under a table without `Explore`, the same `explore` entry's Write passes, which shows that the fold, not the gate, made the match.
   - An `explore` entry beside a `PERMISSIVE_TYPE` entry: a marked Task denies naming `"Explore"` and carries `RUNNING_SIBLING_TEXT`, while a `PERMISSIVE_TYPE` entry alone passes it.
   - An `explore` entry meets the review-only twins: `reviewer-tracked-write` and `marker-write` each deny naming `"Explore"`, as `reference_verdict` does for an `Explore` agent.
   - A `plan` entry and a `Plan` entry each meet `reviewer-tracked-write` and `marker-write`, denying naming `"Plan"`. The gate passes the `plan` entry's marked Write, because the table holds no `Plan`.
   - A `Plan-Architect` entry: `plan-writer-off-plan-edit` denies naming `"plan-architect"`.
   - An `explore` entry and an `Explore` entry together count as one type: `reviewer-tracked-write` denies without `RUNNING_SIBLING_TEXT`. In the same test, an `explore` entry beside a `CODE_WRITER_TYPE` entry denies with it.
   - An `explore ` entry, with a trailing space, meets no limit: a marked Write passes. The row pins an accepted gap, so it says that a later closure must change it, as `_cursor_gates_helpers.py:690-691` does for its own.
   - A recorded table holding both `Explore` and `explore`, and one holding `plan`, each make a marked Write deny with the stale-install outcome (`_assert_stale_install`).
   - The fold function maps `explore`, `EXPLORE` and an exact `Explore` to `Explore`, `plan` to `Plan`, and `ſtaff-sdet` (U+017F) to `staff-sdet`. It keeps `general-purpose` and `explore ` as read.
2. `test_cursor_adapter_install_agent_tools_table.py` gains these rows:
   - Two agent files with distinct file names, whose frontmatter names are `Explore` and `explore`, refuse the install. The message names both files and says that names are compared with letter case ignored. The file names differ because a case-insensitive volume would make `Explore.md` and `explore.md` one file, as `test_cursor_adapter_install_unusable_inputs.py:733-736` shows.
   - A control: the same two files, with a second name that differs other than in letter case, record two entries.
   - An agent file named `plan` refuses the install, and the message names `Plan` as a harness built-in's name.
   - M3's three assertions over the real agent files and the roster, the seeded control included.
3. `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py` passes. `_named_tests.py:221` maps a `hook-shim.py` change to `test_cursor_adapter_shim_*.py` and the two files M3 adds, none of them an existing gate file. This diff also edits `_cursor_gates_helpers.py`, so the run selects every test file that imports it (`_named_tests.py:401-411`). Those include the existing gate files that route planted entries through `read_marked_set` with exactly spelled types, such as `test_cursor_adapter_gates_twin_runs.py` and `test_cursor_adapter_gates_invariants.py`. `test_code_file_size.py` runs too, because `select-tests.py` adds it to every run (`select-tests.py:47-49`, `:89`). A path the run prints as left to CI, which the file ceiling (`select-tests.py:54`) can cause, is left to CI's `tests` check and is not run by hand.
4. `scripts/venv-run.sh ruff check claude/.claude/ claude-skills/ plugins/ evals/` passes. The diff changes no shell file, so shellcheck has nothing new to lint.
5. `grep -n "letter case included" docs/cursor-adapter.md` prints nothing, because M4 removes the pending mark.
6. After the commit, `git diff --name-only main...HEAD` lists exactly the Critical files and this plan file.

## Out of scope

- Folding in `_lib.sh`'s roster predicates, the hooks' single-name literals, `gate-agent-tools.sh` or the transcript-analysis comparisons in `reviewer_yield.py`, `review_trace.py` and `author_outcome.py`, which read Claude Code transcripts. The scope reasons in Approach cover this. Claude Code's behavior stays byte-for-byte as it is.
- The SubagentStart and SubagentStop payloads' `agent_type` and matcher target (`hook-shim.py:1033-1035`, `field-table.json:98`, `:109`), and the Task call's `subagent_type` (`hook-shim.py:1229-1230`), stay as Cursor sent them. A fold of the Task call's type would also reach row 10's latch release. M4 documents what a case-variant dispatch then meets. Every registration and compare that reads them keys on an all-lowercase name, so a lowercase type from Cursor already matches:
  - `plan-architect`: `settings.json:286`, `announce-branch-review-history.sh:33`;
  - `code-writer`: `settings.json:298`, `send-back-skipped-self-review.sh:66`;
  - the reviewer personas and `plan-architect`: `require-architect-consult.sh:76`, `log-reviewer-round.sh:148-150`.
- A spelling that differs other than by letter case, such as a trailing space or a confusable letter from another script, stays as read and meets no limit. No evidence shows Cursor sending one, and Verification 1 pins the trailing-space case as an accepted gap.
- What Cursor's `explore` is, and what the parent's Task call typed (row 1).
- A revision note in `.claude/plans/cursor-adapter.md` ("The adapter plan" in Approach).
