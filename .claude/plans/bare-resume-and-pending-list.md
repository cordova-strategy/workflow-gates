# Resume without a copied file name, and list pending files when a name is not found

## Context

Stop a resume after `/handoff` from depending on the model copying a file name correctly, and show the pending files when a name matches none.

Ask: "make both changes: the announce hook advertises `/resume-context` with no file name for a same-session resume in a linked worktree, and the resume scripts list pending files when a name is not found" — accepted via label "Yes, make both changes"; the no-argument form narrowed to handoffs via label "Handoffs only (Recommended)"; the shell `resume-context` list removed via label "Drop the shell list (Recommended)"

Problem: the announce hook can give the model the correct resume command for a newly written handoff while the model's reply names an older, already consumed handoff, and this has been observed. Nothing checks the reply. Why the model chooses the older name is unknown. For a name that is no longer pending while another file is, `resume-context-same-session.sh` stops with `not-pending` and suggests only finding the consumed copy.

Why now: the engineer's resume command can be wrong even when the hook's is right.

Intended outcome:

1. For a same-session resume of a handoff in a linked worktree, the announced command is `/resume-context` with no argument. A brief's announced command keeps its file name.
2. When a named file is not pending, `resume-context-same-session.sh` lists the pending files, if any can be listed, and loads none of them automatically. The shell `resume-context.sh` does not change.

## Approach

For a handoff written in a linked worktree, the announce hook gives `/resume-context` with no argument, so the command the engineer runs after `/clear` carries no file name for the model to mis-copy. A brief, and any file outside a linked worktree, keeps `/resume-context <file name>`. When a name matches no pending file while at least one listable file is pending, `resume-context-same-session.sh` lists the pending files and loads none of them. With no listable file pending it stops with `nothing-pending`, as it does today (row 6). The shell `resume-context.sh` does not change (row 30).

With no argument, the script loads the only pending file under 7 days old whose resume command targets this worktree. That file need not be the one just written. With none or several such files, it lists candidates and loads nothing (row 1). Neither announce channel names a file (row 22). The engineer's `systemMessage` does not state that condition (row 23). The model's `additionalContext` does not state it either, because the model only relays the route and runs nothing.

The slash script prints its no-argument candidate list after `STOP_REASON: not-pending`. Skill step 4 already relays the two together, so no skill text changes (row 12). A pinned-clause test now guards step 4's instruction to relay those lines and stop, because that instruction alone keeps the model from rerunning with a listed name (row 34).

Paths are repository-relative. Line numbers are as read on this branch before any edit. Ledger rows keep the numbers earlier drafts gave them, so the numbering skips the rows that served only the shell list, which row 30 removed.

**Alternatives set aside.**
- The hook checks that the new file is the worktree's only fresh pending file and falls back to the named form when it is not. The fallback is the copy-prone form this plan removes, and the check would parse every pending file's resume command on each write. A tie under the bare form fails safe: it lists the candidates through skill step 4 and loads nothing (rows 1 and 12).
- The bare form outside a linked worktree too. A no-argument run there never loads, so the engineer would need a second command (row 2).
- The bare form for a linked brief too. The engineer chose handoffs only (row 21).
- Tying the load to the announced file through a marker, or checking the model's reply. Either adds state or a hook to close residuals the engineer declined to mitigate (rows 4 and 20).
- The not-pending branch calling `resume_without_argument`. With one pending file under 7 days old targeting this worktree, it would load a file the argument did not name (row 1).
- The not-pending branch calling `list_candidates` on the unclassified pending list. Every file would land in `OTHER_LIST`, so the worktree's own files would lose first place in the list (rows 1 and 17).

**M1 — the announce hook gives the bare command for a linked handoff** (anchors: root, row 1, row 2, row 3, row 4, row 21, row 22, row 23). In `claude/.claude/hooks/announce-resume-command.sh`, the load branch at :184-202:
- Keep `CMD="/resume-context $FILE_NAME"` at :185 and the `PROVENANCE` at :191 as the branch's defaults. The brief arm and the not-linked handoff use them unchanged (rows 2 and 21).
- In the handoff arm of the `case "$FILE_PATH"` at :198-201, when `SESSION_STATE` is `linked`, set `CMD="/resume-context"` and the `PROVENANCE` below. Set `CMD` before `ROUTE` interpolates it.
- The handoff `LEAD` and `ROUTE` at :199-200 keep their wording, so neither channel names a file (rows 22 and 23).
- Set the linked-handoff `PROVENANCE` to exactly this string: "The route compares the working directory of this session with the file's own resume command, and the command names no file"
  - It replaces :191's text, whose first clause would be false for the bare command.
  - It ends without a period, because :238 appends " -- use the command verbatim ..." after it.
  - It states no load condition, because the model only relays the route and runs nothing.
- `SLASH_NAME_ACCEPTED` and its gate at :158-168 stay as they are (Out of scope).
- Header :17, "It announces only /resume-context <file name> when all of these hold:", becomes "It announces the slash form only when all of these hold:". After that list's last bullet (:24-25), add these one-line comment facts:
  - "For a handoff in a linked worktree the slash form is /resume-context with no argument."
  - "That command loads the only pending file under 7 days old whose resume command targets this worktree."
  - "That file need not be the written one."
  - "With none or several such files, the command lists candidates and loads nothing."
  - "For a brief, or outside a linked worktree, the slash form is /resume-context <file name>."
  - "The dash and @ gate also applies to the no-argument form, which carries no name."
- Add one bullet, one sentence, to the header's Known gaps (:86-108), wrapped as these two comment lines:
  - "#   - A linked handoff gets the no-argument command even when other pending files under 7 days old target the same worktree,"
  - "#     so while it stays pending and under 7 days old that command lists the candidates and loads none."
  - The condition matters: once the written handoff leaves pending or turns 7 days old, a single remaining fresh match loads, as the header facts above already state (row 4).

**M2 — the same-session script lists the pending files for an unmatched argument** (anchors: row 1, row 6, row 15, row 17, row 32). In `claude/.claude/scripts/resume-context-same-session.sh`:
- Extract `classify_pending` from :341-359.
  - It sets `TARGET_MATCH_LIST`, `OTHER_LIST` and two new globals that replace `resume_without_argument`'s locals: the last fresh target match and the fresh-match count.
  - It resets all four on every path, the not-linked path that skips the loop included, because the script runs under `set -u`.
  - `resolve_session_state` must run first.
- `resume_without_argument` becomes `resolve_session_state`, `classify_pending`, `act_on_file` on a unique fresh match, then `list_candidates`.
- Add `list_pending_without_loading`: `resolve_session_state`, `classify_pending`, `list_candidates`. It never calls `act_on_file`.
- Change `resume_with_argument`'s zero-match branch at :383-385:
  - Print the `not-pending` `STOP_REASON:` line with `printf` in `stop`'s format, ending in a newline. `stop` exits, so it cannot print a line that more output follows (row 15).
  - The line keeps every current clause and gains one, placed before the lookup clause so the `find_hint` command still ends the line: "nothing was loaded, and up to $CANDIDATE_CAP pending files follow as CANDIDATE lines". The value then reads "no pending handoff or brief matches that argument; accepted forms are a slug, a file name, or the full path of a pending file; nothing was loaded, and up to $CANDIDATE_CAP pending files follow as CANDIDATE lines; if it was already consumed, look it up with $(find_hint "$arg")".
  - "Up to" because `list_candidates` caps the list and only counts the rest in `MORE:` and `SKIPPED_UNPRINTABLE:` (row 1).
  - Then call `list_pending_without_loading`. The line prints before any session-state or parse work (row 32).
- Two results follow with no further code:
  - An argument naming a consumed file lists the worktree's one fresh match without loading it.
  - If every listed file vanishes before it prints, `list_candidates` adds its `nothing-pending` stop as a second `STOP_REASON:` line, which skill step 4 relays like any other.
- The script gains no environment variable and no header line.

**M4 — docs** (anchors: M1, M2, row 6, row 16, row 20).
- `docs/scripts.md`:
  - :517: "That line prints only with the no-argument candidate list or beside `nothing-pending`." becomes "That line prints beside `nothing-pending` or with the no-argument candidate list, which an argument that matches no pending file also prints."
  - :533: "With no argument, a linked session parses every pending file" becomes "With no argument, or with an argument that matches no pending file, a linked session parses every pending file".
  - :548: after "An explicit argument loads a file of any age.", add three sentences (row 6):
    - "When at least one listable file is pending, an argument that matches none of them prints `STOP_REASON: not-pending`, then the candidate list a no-argument run prints."
    - "It loads none of the listed files, a unique fresh match included."
    - "When no listable file is pending, any argument stops with `nothing-pending` before matching."
  - :552: after "An explicit argument avoids it.", add "The announce hook gives the no-argument form when a session in a linked worktree writes a handoff that targets the session's own worktree, so that route's default command carries this residual."
  - After the :552 paragraph, add a paragraph of four sentences (rows 16 and 20):
    - "Accepted residual: with no argument, a Bash `$PWD` left in another linked worktree selects that worktree's single fresh match."
    - "The script consumes it before the skill compares `SESSION_TARGET:` with the anchored worktree, so that comparison stops only the `Read`."
    - "An argument naming a file whose target is not the worktree at the Bash `$PWD`, such as the anchored worktree's own handoff, gets `SHELL_COMMAND:` instead and moves nothing."
    - "The moved copy stays recoverable until the temp-dir root is cleared."
- `docs/skills.md`:
  - :30: the last sentence, from "Elsewhere, such as a main checkout" through "is the argument to pass.", becomes five sentences:
    - "The announce message gives the no-argument command for a handoff written in a linked worktree."
    - "Elsewhere, such as a main checkout, a no-argument run only lists candidates, so the announce message gives the file name as the argument."
    - "The announce message gives the file name for every brief."
    - "An argument that matches no pending file stops with `not-pending` and lists the candidates without loading one."
    - "When no pending file can be listed, it stops with `nothing-pending` instead."
  - :43: "The cases where the hook picks the shell route for a file the slash script would load are listed under Known gaps" becomes "The cases where the hook picks the shell route for a file the slash script would load, and the case where its no-argument command only lists, are listed under Known gaps".
- `docs/hooks.md`:
  - :213: "carries the condition for advertising `/resume-context <file name>`," becomes "carries the condition for advertising the slash form,", so the series keeps its four items. Directly after that series sentence, add: "The slash form is `/resume-context` with no argument for a handoff written in a linked worktree, and `/resume-context <file name>` for a brief or outside a linked worktree."
  - After the Known gaps bullet at :224, add: "a handoff written in a linked worktree gets `/resume-context` with no argument even when other pending files under 7 days old target that worktree, so while the handoff stays pending and under 7 days old that command lists the candidates and loads none".

**M5 — tests** (anchors: M1, M2, row 13, row 34, row 35).
- `claude/.claude/tests/helpers.py`:
  - Add `SLASH_COMMAND_BARE = "/resume-context"` beside `SLASH_COMMAND_PREFIX` (:1599), and make `announced_route` (:1603-1608) also return `load` for a command equal to it.
  - Both test files below import `SLASH_COMMAND_BARE` and spell the bare command only through it, never as a literal.
- `claude/.claude/hooks/tests/test_announce_resume_command.py`:
  - The `load-linked-handoff` arm (:201-204) takes the command `SLASH_COMMAND_BARE` and a new `_LINKED_HANDOFF_LOAD_PROVENANCE` holding M1's linked-handoff `PROVENANCE` text. `load-linked-brief` and the not-linked arms keep the named command and `_LOAD_PROVENANCE`.
  - Add a `load-verdict-refused-at-name-linked` arm after `load-verdict-refused-name-linked` (:247-250), identical except for the path `.claude/handoffs/@lead-handoff.md`. A linked session writing an `@`-led handoff that names its own worktree must then get the shell command and `_REFUSED_NAME_REASON` (row 35).
  - The arm test (:742) needs no edit. It already expects `_HANDOFF_LOAD_LEAD` for both handoff load arms and the shell lead for both refused-name arms.
  - `test_linked_worktree_with_matching_cwd_advertises_slash_form_in_both_channels` (:473) asserts:
    - `code_span_command(message)` equals `SLASH_COMMAND_BARE`.
    - The context contains `` f"`{SLASH_COMMAND_BARE}`" ``, with both backticks. A bare substring check would also pass on the named command.
    - Neither channel contains `example-handoff.md`.
  - Every `"/resume-context example-handoff.md" not in ...` assertion becomes `` f"`{SLASH_COMMAND_BARE}" not in ... ``, and :853's literal `` "`/resume-context" `` takes the same form. It rejects both the bare and the named command, and it does not match the unbackticked reason text "/resume-context cannot ...". The sites are :505, :524, :558, :575, :597, :611, :635, :655, :680, :714, :831, :841 and :1023.
- `claude/.claude/scripts/tests/test_resume_context_same_session.py`:
  - `_announced_and_scripted_routes` (:1411) runs the script with the argument the announced slash command carries: none for `SLASH_COMMAND_BARE`, the file name for the named form, and the file name after a shell announce.
  - Rename `test_the_file_name_the_announce_hook_advertises_loads_exactly_that_file` (:1259) to `test_the_bare_command_announced_for_a_linked_handoff_loads_exactly_the_written_file`. In `worktree_a`, write the handoff naming `worktree_a` and a decoy naming `worktree_b`, both fresh. Then assert:
    - the announced command equals `SLASH_COMMAND_BARE`;
    - a no-argument run in `worktree_a` prints `SOURCE:` equal to the written file;
    - the decoy stays pending.
  - A second fresh file naming `worktree_a` would make a tie, which `test_several_fresh_matches_list_candidates_and_move_nothing` (:310) already covers.
  - New, the not-pending list, in `worktree_a`:
    - Write `mine` naming `worktree_a` at `_AGE_MIDDLE_DAYS` and `other` naming `worktree_b` at `_AGE_FRESH_DAYS`. `mine` is then older, and it is the single fresh target match.
    - Run with an argument that names no pending file.
    - Assert `stop_code` is `not-pending`, `SESSION_TARGET:` equals `str(sandbox.worktree_a.resolve())` as :366 asserts, `candidate_names` is `[mine.name, other.name]`, no `LOAD:` printed, and nothing moved.
    - `mine` comes first only through target matching. A branch that loaded the unique fresh match would consume it.
    - A `STOP_REASON:` line printed without its newline would absorb the `SESSION_TARGET:` line, which skill step 4 compares each candidate's target with.
  - `test_not_pending_names_the_lookup_script_with_the_argument` (:713) asserts that the `STOP_REASON:` value ends with the lookup command, in place of containing it.
  - New: one printable pending file and one named `has space-handoff.md`, with an unmatched argument, give `not-pending`, the printable file's `CANDIDATE:` line and `SKIPPED_UNPRINTABLE: 1`.
  - New: an unmatched argument whose only pending file vanishes at the `ls -t` call, through the shim at :470-494, prints `not-pending` as the first `STOP_REASON:`, `nothing-pending` as the second, and no `CANDIDATE:`.
- `claude-skills/skills/tests/test_handoff_and_resume_skills.py`:
  - Add a `list_relay_and_stop` entry to `_PINNED_RESUME_CONTEXT_CLAUSES` (:552-645) holding step 4's lead sentence at `resume-context/SKILL.md:53`, "On `CANDIDATE:`, `MORE:`, `SKIPPED_UNPRINTABLE:` or `STOP_REASON:` lines, relay them and stop."
  - The parametrized `test_pinned_clause_matches_live_text` (:655-663) picks the entry up, so a reword that drops or weakens "relay them and stop" fails (row 34).
  - A test is chosen over asking the engineer to accept the rerun risk, because it changes no skill text and costs one dictionary entry.

**M6 — line ceilings** (anchors: row 33). In `code-file-size-exceptions.toml`, raise the `ceiling` of the rows for `claude/.claude/tests/helpers.py`, `claude/.claude/hooks/tests/test_announce_resume_command.py` and `claude/.claude/scripts/tests/test_resume_context_same_session.py` to the counts `test_code_file_sizes` prints after merging `origin/main`. Keep each row's verdict and its seam or reason. The check's first two remedies, moving the new code to a new file and splitting along the row's seam, do not fit any of the three:
- `helpers.py`: its row's reason keeps a helper both test trees use in `helpers.py` and declines decomposition. `SLASH_COMMAND_BARE` serves both trees, and `announced_route` beside it reads it.
- `test_announce_resume_command.py`: its growth is assertions inside existing tests, one arm of the existing arm table, and a constant that arm reads, so no new code stands apart to move. A split along the row's seam would move test families this plan does not otherwise change.
- `test_resume_context_same_session.py`: the new tests need `_Sandbox`, the `sandbox` and `git_trees` fixtures and `_write_path_shim`, all private to this file. A new test file could take them only after they move to a shared module, which is the row's pending split along its seam (Out of scope).

`claude-skills/skills/tests/test_handoff_and_resume_skills.py` has no row and stays under the line limit with M5's entry.

Dispatch split: one `code-writer` dispatch. The bare round trip in `test_resume_context_same_session.py` runs the hook's announce and the script's load together, `helpers.py` serves both test files, and M6's ceilings come from the other files' final counts, so the file sets do not partition.

**Assumption ledger**

**Root:** The command the announce hook gives for a same-session resume names the file, so the engineer's command depends on the model copying that name. While another file is pending, a consumed name ends in a `not-pending` stop that points only at the consumed copy, not at the pending files. `[verified: announce-resume-command.sh:184-202; resume-context-same-session.sh:383-385]`

**Givens:**
- G1. `/clear` and `/resume-context` work over Remote Control. Reason: the vendor owns `/clear`, slash-command delivery and Remote Control. `[engineer-verified: "I can confirm that clear and resume context work just fine on remote control"]`

**Rows:**
1. With no argument in a linked session, the script loads only when exactly one pending file under 7 days old targets this worktree. Otherwise it lists up to 5 candidates, target matches first, each group newest first. `[verified: resume-context-same-session.sh:308-364]` — anchors: root
2. Outside a linked worktree, a no-argument run classifies nothing, so it never loads and only lists. `[verified: resume-context-same-session.sh:341-343, 360-363]` — anchors: row 1
3. The load announce is one branch. Its handoff and brief wordings both interpolate `$CMD`, and a linked/not-linked split already picks the reason. `[verified: announce-resume-command.sh:184-202]` — anchors: root
4. The engineer accepts, with no added mitigation, the two residuals the session described before asking "Are you comfortable with that tradeoff?". In the session's wording:
   - (1) with no file name, an honest mistake can leave an older, never-resumed file as the only recent match, so it loads;
   - (2) with or without the change, a model that names an old file that is still pending gets it loaded.

   `[engineer-verified: "Yes I am. As you said the concerns you listed are unobserved. I'd call them gold plating"]` — anchors: root
5. The planted-file residual recorded at `docs/scripts.md:552` needs no mitigation in this plan. `[engineer-verified: "If I understand one of them is a steered handoff which is not a real concern from my perspective. No malicious process is writing a handoff"]` — anchors: root
6. When at least one listable file is pending, an argument that matches none of them stops with `not-pending` and prints only a `find-consumed-continuity-file.sh` hint. When no listable file is pending, any argument stops first with `nothing-pending`, and M2 leaves that branch alone. `[verified: resume-context-same-session.sh:383-385, 417-421]` — anchors: root
12. No skill or nudge text changes. Skill step 4 already relays `STOP_REASON:` and `CANDIDATE:` lines together, and the change emits no new key. `handoff` §7 and `brief` §7.5 tell the model to relay the route the announce hook names. The near-cap nudge already names `/clear` and then `/resume-context` with no argument. `[verified: resume-context/SKILL.md:53-59; handoff/SKILL.md:147; brief/SKILL.md:103; nudge-handoff-near-context-cap.sh:201]` — anchors: root
13. `announced_route` recognizes a slash command only by the prefix `/resume-context ` with its trailing space, so it fails on the bare command. `[verified: claude/.claude/tests/helpers.py:1599-1608]` — anchors: M1
15. `stop` prints its `STOP_REASON:` line and exits 0, so a `STOP_REASON:` line that more output follows must be printed another way. `[verified: resume-context-same-session.sh:58-61]` — anchors: M2
16. With the bare form, a Bash `$PWD` left in another linked worktree loads that worktree's single fresh match. Skill step 2 then stops before the `Read` and gives recovery text. The named form printed `SHELL_COMMAND:` there and moved nothing. `[verified: resume-context/SKILL.md:29, 35; resume-context-same-session.sh:294-305]` `[unverified: whether /clear resets the Bash working directory]` — anchors: row 1
17. Neither the `Ask:` line nor Context fixes the not-pending list's order or length. It keeps the no-argument candidate list's order and cap (row 1), and a `MORE:` line counts the files past the cap. `[verified: resume-context-same-session.sh:308-334]` `[unverified: the architect's reading of "list pending files"]` — anchors: root
19. The two changes the `Ask:` line names stay in this plan's scope. `[engineer-verified: "Yes, make both changes"]` — anchors: root
20. The engineer accepts row 16's risk, asked as its own question: with no file name, a shell moved into another worktree can consume that worktree's pending file, and only the skill's later comparison stops the read. `[engineer-verified: "Accept it (Recommended)"]` — anchors: row 16
21. A linked brief keeps `/resume-context <file name>`, and only a linked handoff's announce gives the no-argument form. `[engineer-verified: "Handoffs only (Recommended)"]` — anchors: root
22. The handoff `LEAD` and `ROUTE` interpolate only `$LOAD_REASON`, which names the worktree root and no file, and `$CMD`. `systemMessage` adds `$CMD`, and `additionalContext` adds `$PROVENANCE` and fixed text. With the bare `CMD` and M1's `PROVENANCE`, neither channel names a file. `[verified: announce-resume-command.sh:187, 199-200, 230, 238]` — anchors: row 3
23. Naming the written file and stating the load condition in the linked-handoff `systemMessage` leaves this plan's scope. `[engineer-verified: "If the hook message is telling me to check something that requires a manual step from me I’m not gojng to do it"]` — anchors: root
24. The engineer runs the resume command the model's reply relays, so a file name the model mis-copies becomes the engineer's command. Row 12 shows only that the skills tell the model to relay the route. `[unverified: inferred from the failure the Context's Problem paragraph describes]` — anchors: root
30. The pending-file list in the shell `resume-context` leaves this plan's scope. `[engineer-verified: "Drop the shell list (Recommended)"]` — anchors: root
31. This plan goes ahead at its `Projected diff:` without a split. `[engineer-verified: "Proceed anyway"]` — anchors: root
32. After M2, a linked run with an argument that matches no pending file resolves the session state and parses every pending file, as a no-argument run does. Its cost grows with the pending count, and the `not-pending` line prints before either step. `[verified: resume-context-same-session.sh:338-359, 383-385]` `[unverified: the run time with a large pending backlog, which nobody has measured]` — anchors: row 1
33. `helpers.py`, `test_announce_resume_command.py` and `test_resume_context_same_session.py` hold exactly 4182, 1146 and 1664 lines, the ceilings their rows record. A row fails on any count above its ceiling, so M5's growth fails `test_code_file_sizes` until each row is raised. `[verified: line counts by Grep on this branch; code-file-size-exceptions.toml:63-66, 332-335, 478-481; code_file_size.py:349-350]` — anchors: root
34. No test pins skill step 4's lead sentence, "relay them and stop". After M2 prints pending file names on a failed lookup, that sentence alone keeps the model from rerunning with a listed name, which would consume that file. `[verified: resume-context/SKILL.md:53; test_handoff_and_resume_skills.py:552-645; resume-context-same-session.sh:396-397]` — anchors: row 12
35. The announce arm table holds a linked refused-name arm for a leading dash only, and `test_the_skill_withholds_the_slash_form_from_exactly_the_listed_candidates_the_announce_hook_sends_to_the_shell` announces only from the main checkout. `[verified: test_announce_resume_command.py:200-255; test_resume_context_same_session.py:1497-1504]` `[unverified: that no other test runs an @-led name through the linked load route, which a reviewer's search reported]` — anchors: row 3

## Critical files

- `claude/.claude/hooks/announce-resume-command.sh` — M1. Reuse `SESSION_STATE` and the briefs/handoffs `case` at :193-202.
- `claude/.claude/scripts/resume-context-same-session.sh` — M2. Reuse `list_candidates`, `resolve_session_state` and `parse_file_target` as they stand.
- `claude/.claude/tests/helpers.py` — M5.
- `claude/.claude/hooks/tests/test_announce_resume_command.py` — M5.
- `claude/.claude/scripts/tests/test_resume_context_same_session.py` — M5.
- `claude-skills/skills/tests/test_handoff_and_resume_skills.py` — M5. Reuse `_PINNED_RESUME_CONTEXT_CLAUSES` and its parametrized test.
- `code-file-size-exceptions.toml` — M6.
- `docs/scripts.md` — M4.
- `docs/skills.md` — M4.
- `docs/hooks.md` — M4.

Projected diff: about 270 lines.

## Verification

1. `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py` passes.
2. While iterating, `scripts/venv-run.sh pytest claude/.claude/scripts/tests/test_resume_context_same_session.py claude/.claude/hooks/tests/test_announce_resume_command.py claude/.claude/hooks/tests/test_continuity_glob_parity.py claude-skills/skills/tests/test_handoff_and_resume_skills.py claude/.claude/tests/test_code_file_size.py` passes. The glob-parity file runs unchanged and still pins the main-checkout named form.
3. `scripts/list-shell-files.sh | xargs -0 scripts/venv-run.sh shellcheck` and `scripts/venv-run.sh ruff check claude/.claude/ claude-skills/ plugins/ evals/` are clean.
4. Each new or changed test named in M5 exists and passes. Each change below fails the tests named with it:
   - M1's linked-handoff `CMD` back to `/resume-context $FILE_NAME`: the `load-linked-handoff` arm, the :473 test and the bare round trip.
   - M1's linked-handoff values applied to briefs too: the `load-linked-brief` arm.
   - M1's linked-handoff `PROVENANCE` left as :191's: the `load-linked-handoff` arm.
   - M2's zero-match branch calling `resume_without_argument` in place of `list_pending_without_loading`: the not-pending list test, whose single fresh target match would load.
   - M2's list made without `classify_pending`, every file in `OTHER_LIST`: the not-pending list test, through its order.
   - M2's zero-match branch back to `stop not-pending`: the not-pending list test and the `SKIPPED_UNPRINTABLE` test.
   - M2's `STOP_REASON:` `printf` without its trailing newline: the not-pending list test, through `SESSION_TARGET:`, and the :713 test.
   - M2's added clause placed after the lookup command: the :713 test.
   - The `@` refusal lifted for a linked handoff: the `load-verdict-refused-at-name-linked` arm.
   - "and stop" dropped from step 4's lead sentence in `resume-context/SKILL.md`: the `list_relay_and_stop` pin.
   - Any of M6's three files grown without its row raised: `test_code_file_sizes`.
5. Each search below gives the opposite result on the unedited tree:
   - `git grep -n "It announces only /resume-context <file name>" claude/.claude/hooks/announce-resume-command.sh` prints nothing.
   - `git grep -n "That file need not be the written one" claude/.claude/hooks/announce-resume-command.sh` prints one line.
   - `git grep -n "stays pending and under 7 days old" claude/.claude/hooks/announce-resume-command.sh docs/hooks.md` prints one line in each file.
   - `git grep -n "condition for advertising the slash form" docs/hooks.md` prints one line.
   - `git grep -n "a unique fresh match included" docs/scripts.md` prints one line.
   - `git grep -n "file name for every brief" docs/skills.md` prints one line.
6. The implementing agent runs `resume-context-same-session.sh` only inside the test sandboxes, so no run lists or consumes the real config dir's pending files.

## Out of scope

- Lifting the leading `-` and `@` name gate on the linked route.
  - The bare command carries no name, so the gate no longer protects that command.
  - Lifting it would split one gate into per-route rules for a name shape the shell route already serves, and such names keep that working route.
  - On the linked route the `load-verdict-refused-name-linked` arm and M5's `load-verdict-refused-at-name-linked` arm pin the gate. `test_the_skill_withholds_the_slash_form_from_exactly_the_listed_candidates_the_announce_hook_sends_to_the_shell` pins it against `resume-context/SKILL.md` step 4 from the main checkout.
- Splitting `test_announce_resume_command.py` or `test_resume_context_same_session.py` along its seam in `code-file-size-exceptions.toml`. M6 raises their ceilings instead.
- The not-linked load route, which keeps `/resume-context <file name>` (row 2).
- Naming the written file, or stating the no-argument load condition, in the linked-handoff `systemMessage` (row 23).
- Mitigating rows 4, 5 and 16: no uniqueness check in the hook, no marker tying the announce to the load, and no change to the 7-day bound (rows 4, 5 and 20).
- A pending-file list in the shell `resume-context.sh`. Its not-found branch keeps today's hints and lists nothing (row 30).
- Edits to `resume-context/SKILL.md`, `handoff/SKILL.md`, `brief/SKILL.md` and `nudge-handoff-near-context-cap.sh` (row 12).
