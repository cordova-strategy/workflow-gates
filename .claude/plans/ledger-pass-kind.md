# GH-1533: record pass kind on review-ledger rows

## Context

Make every review-ledger row say which kind of pass wrote it, so counts split by pass kind come from a script instead of a hand scan.

Ask: "GH-1533: record pass kind on review-ledger rows." The engineer added: "It lists two open choices (the value set, and whether append refuses a row with no pass kind); recommend one for each in the plan." Constraints, in the engineer's words:

- "code-review/SKILL.md is at its line cap (see GH-1351). Offset every line you add there, or put the rule in review-ledger.sh as a fail-closed check instead of prose."
- "Bump the ledger schema version and state the reader rule for older rows in docs/scripts.md."
- "Keep the unrouted contract that review-pr, ready-for-review and review-orchestrator share."
- "Out of scope: fix shape, and any new report."

**Problem.** A ledger row does not record whether its round was a staged-diff round or a cumulative pass. GH-1533 cites `docs/cost-levers-considered.md`, which records the gap as "no row field marks a pass kind". The pass kind lives in `/ready-for-review`'s disposition record, not in the ledger.

**Why now.** GH-1533 lists three places that stopped at this gap:

- Two register sections took pass kind from local findings files by hand.
- `docs/design-decisions/defect-class-exit-rule.md` § "Revisit trigger" waits on "a fresh snapshot taken after the ledger records pass kind and fix shape".
- The register did not measure clean cumulative re-passes.

Another hand scan would repeat those studies.

**Intended outcome.**

- `review-ledger.sh append` accepts and stores a pass-kind value under a bumped schema version.
- Every skill and agent that appends a row passes the value.
- `docs/scripts.md` states how a reader treats rows written before the bump.

This change records the field only; fix shape and any report that reads the field are separate work.

The issue leaves two choices to this plan, and the plan recommends one for each:

1. The value set: at least staged and cumulative, and whether a round run from `/review-pr` is its own value.
2. Whether `append` refuses a row with no pass kind or records it as undeclared.

## Approach

`review-ledger.sh append` gains a required `--pass-kind` flag with four values: `staged`, `cumulative`, `review-pr` and `other`. Each new row stores the value as `pass_kind` under `schema_version` 8. The script refuses an append without a valid value, and the rejection says what each value means. `/code-review` fixes the value once per round in Step 0.1, from the subject it already identifies, and its five append templates pass it. No other skill or agent gains an instruction. `/ready-for-review` loses one sentence fragment that turns false.

**The two open choices.**

1. **Value set: `staged`, `cumulative`, `review-pr` and `other`, with `/review-pr` as its own value (M2).** The challenge pilot already needs `/review-pr` rounds by name (row 13). Folded into `cumulative`, a `/review-pr` pass could read as an exit pass in a replay keyed on this field (row 33). `other` exists because the flag is required, and `/code-review` also runs on subjects that are none of the three (row 11).
2. **`append` refuses a row with no pass kind (M1).** This follows the model of `--round`, the lane flags and the ADDRESS `--source` (row 15). It also avoids the silent empty values that the one optional pair left behind (row 16). The cost is an exit 2 for a session that loaded `/code-review` before a pull, and for any outside caller. The rejection says what each value means, so a caller holding no Step 0.1 sentence can correct its call from the message alone (M11). Refusal also means no row at schema 8 or above is undeclared, so the reader rule has one fewer state.

The rest of the design, one fact per item:

- `pass_kind` sits right after `round` in the built row, which keeps the `"disposition":"CONSULT","rationale":"noise"` run the noise count greps for (M5).
- `pass_kind` joins the dedup include list at `review-ledger.sh:790` and stays out of the retry check's exclude list at `_review-ledger-lib.sh:974` (M4).
- `_REVIEW_LEDGER_PASS_KINDS=(staged cumulative review-pr other)`, `_review_ledger_pass_kind_hint` and `_review_ledger_validate_pass_kind VALUE` join the lib beside the CONSULT verdict helpers (M6). The hint's comment reads "Appended to every --pass-kind rejection, so the message alone tells a caller how to correct its call.", as its siblings' comments do.
- The script calls the validator between `_review_ledger_validate_lanes` and `_review_ledger_validate_stop` (`review-ledger.sh:611-613`). A rejection from a check that runs before it still meets its own message first. A call that also lacks `--pass-kind` meets the missing-value message before a `--stop` or `--architect-matched` rejection. A refused append writes nothing.
- The pass-kind notice (M4):
  - Once the append has written its row, or found it already written, the script calls `_review_ledger_note_pass_kind_conflict LEDGER_FILE SESSION_ID ROUND PASS_KIND DISPOSITION`.
  - `_REVIEW_LEDGER_PASS_KIND_FIRST_SCHEMA=8` joins the lib with it.
  - It fires when another row of the same `session_id` and `round` at schema 8 or more holds a different `pass_kind`.
  - It prints one stderr line naming the stored kind.
  - The row still lands, and the exit stays 0.
  - A failed read of the ledger skips the notice, so the notice is best-effort.
  - The line, verbatim: `review-ledger.sh: round <N> already holds a row with pass kind '<kind>', so the round now reads as an unknown pass kind. Give every row of a round the same --pass-kind.`
- Round membership:
  - CONSULT and STOP rows are not round members, so a CONSULT or STOP append prints no notice and a stored CONSULT or STOP row triggers none.
  - One jq `round_member` def in `_REVIEW_LEDGER_JQ_COMMON` decides membership.
  - `--trend`'s filter reads the same def, and the comment above `_review_ledger_takes_no_finding` names it among the readers a new no-finding kind must also join.
- The validator prints one stderr line per rejection (M11):
  - An empty or absent value: `review-ledger.sh: --pass-kind is required and missing. ` followed by the hint.
  - Any other value outside the four: `review-ledger.sh: --pass-kind '<value>' is not a pass kind. ` followed by the hint.
  - The hint, verbatim: `The value names what the round reviewed: cumulative in /ready-for-review step 3's cumulative pass, review-pr in a /review-pr pass, staged in any other round whose diff under review is exactly git diff --cached (a default-branch commit included), and other for any other subject. Pass one of: staged, cumulative, review-pr, other`
  - The hint builds its closing listing from the array with the shared `_review_ledger_pass_one_of_hint` (`_review-ledger-lib.sh:78-84`), and the listing ends the line.
- `--pass-kind` joins the value-flag arity list (`review-ledger.sh:500`) and the parse loop. It is not added to `EMPTY_VALUE_FLAGS`, because an empty value is already rejected as missing.
- `_LEDGER_SCHEMA_VERSION` becomes 8.
- The usage text changes in three places:
  - The synopsis names `--pass-kind staged|cumulative|review-pr|other` unbracketed beside `--round <N>`.
  - One sentence follows the `--round` sentence: `--pass-kind is required and names the kind of pass the round ran; code-review/SKILL.md's Step 0.1 says which value a round passes.`
  - The dedup field list at `:137-140` gains `pass_kind` after `round`.
- `code-review/SKILL.md:25`, the Step 0.1 paragraph that already fixes the round number, gains two sentences at its end, verbatim: "Also fix this round's pass kind and pass `--pass-kind <kind>` to every append after this step. Where `<kind>` is `cumulative` in `/ready-for-review` step 3's cumulative pass, `review-pr` in a `/review-pr` pass, `staged` in any other round whose diff under review is exactly `git diff --cached`, a default-branch commit included, and `other` for any other subject." The parity test finds the second sentence by its case-sensitive opener "Where `<kind>` is" and reads it up to the first period. The text after the opener therefore holds no period before the sentence's end (row 22).
- The five append template spans gain the flag:
  - `:27` (Step 0.1 CLEAN) gets `--pass-kind staged` after `--authoring-effort high`, and its "(this round's number)" becomes "(`<N>` is this round's number)". A sentence follows "not an un-reviewed one.", verbatim: "The kind is `staged` in every invocation, because the check matched the staged diff." (M13).
  - `:462` (main CLEAN) gets `--pass-kind <kind>` after `--authoring-effort high`.
  - `:441` (per-finding) gets `--pass-kind <kind>` after `--authoring-effort high`, which keeps the `--round <N> --source` pin (row 23). Its sentence "`--round <N>` is the round number Step 0.1 tracks." becomes "`--round <N>` and `--pass-kind <kind>` take the round number and pass kind Step 0.1 tracks."
  - `:451` (STOP) gets `--pass-kind <kind>` after `--round <N>`.
  - `:333` (CONSULT) gets `--pass-kind <kind>` after `--round <N>`. Its "where `<N>` is the round number Step 0.1 tracks" becomes "where `<N>` and `<kind>` are the round number and pass kind Step 0.1 tracks".
- `code-review/SKILL.md:464`'s retry list "an invalid `--authoring-agent`/`--authoring-effort`/`--round` value" gains `/--pass-kind`.
- `ready-for-review/SKILL.md:93`'s "The branch ledger holds each disposition canonically; this record is canonical for the pass kind and Outcome the ledger has no column for." becomes "The branch ledger holds each disposition and its pass kind canonically; this record is canonical for the Outcome the ledger has no column for." (M8).
- `docs/scripts.md` gains a **Pass kind.** bullet after the **Lanes.** bullet (ending `:204`). It states the reader rule and the retry outcome per row type, and Critical files gives its text (M4, M7, M14).
- The `--ref` retry sub-item under `docs/scripts.md`'s **Row links.** bullet (`:307`) names the schema a no-op retry landed under. Its first sentence moves to schema 8 and points an earlier first attempt at the new bullet, and Critical files gives its text.
- `CHANGELOG.md` gains an `[Unreleased]` / `### Changed` entry, which Critical files gives (M7, M12).
- Three comments in `review-ledger.sh` change:
  - `:44-45` gains "and its pass kind only from rows with 8 or more".
  - `:762-764` gains "A row before schema 8 lacks pass_kind." after its sentence on rows before schema 7 and schema 5, and its retry outcome then covers all three.
  - The call-tally comment (`:769-770`) adds the pass-kind notice to the capped `_lib_jq` calls each append makes.
- Rollback is a revert (M12). It needs no data step. The CHANGELOG entry tells the engineer who pulls the change which sessions to restart, and tells the engineer deciding a revert which sessions to restart after it.
- Nothing else changes. These stay as they are:
  - `review-pr/SKILL.md`.
  - `review-orchestrator.md`.
  - `subagent-delegation/SKILL.md`.
  - `require-review-orchestrator-routing.sh` and every `unrouted` args shape.
  - `show` and `render`.
  - `--trend`'s output. Its filter reads round membership from the shared `round_member` def, which leaves out CONSULT and STOP rows.
  - `author_outcome.py`.
  - `_review_ledger_check_not_retired`. It already compares every field outside the per-attempt set, so it covers `pass_kind` unedited.
  - The last sentence of `docs/scripts.md`'s `--ref` retry sub-item (`:307`). It says the retry check compares every field outside the per-attempt set, which stays true.

**Assumption ledger.**

**Root:** a ledger row does not say which kind of review pass wrote it. A count split by pass kind therefore needs a hand scan of disposition records and findings files, not a script over the ledger.

**Givens:**

- **G1.** Rows already written sit in each stow consumer's own `<config-dir>/review-narrative-ledger/` and carry no pass kind. Reason: those files belong to each user, not to this repository, and no row ever captured the pass kind it ran under. `[verified: review-ledger.sh:345, :583-602]`
- **G2.** A running session keeps the `code-review/SKILL.md` text it loaded, while the stowed `review-ledger.sh` changes for every stow consumer on `git pull`. Reason: the harness loads skill text at invocation, and the stow install links the script in place. `[verified: CLAUDE.md § "Working in this repo", "go live on git pull"; review-ledger.sh:412-414; CHANGELOG.md:156, :164]`

**Rows:**

1. `[engineer-verified: "GH-1533: record pass kind on review-ledger rows."]` The Ask.
2. `[engineer-verified: "It lists two open choices (the value set, and whether append refuses a row with no pass kind); recommend one for each in the plan."]` The engineer delegated both choices to this plan.
3. `[engineer-verified: "code-review/SKILL.md is at its line cap (see GH-1351). Offset every line you add there, or put the rule in review-ledger.sh as a fail-closed check instead of prose."]`
4. `[engineer-verified: "Bump the ledger schema version and state the reader rule for older rows in docs/scripts.md."]`
5. `[engineer-verified: "Keep the unrouted contract that review-pr, ready-for-review and review-orchestrator share."]`
6. `[engineer-verified: "Out of scope: fix shape, and any new report."]`
7. `[engineer-verified: "Physical lines (Recommended)"]` The engineer selected this label when asked whether "line" in row 3 means a physical line, the unit `check-skill-length.sh` counts (row 30). The question stated that the plan adds zero physical lines to `code-review/SKILL.md` and grows six existing lines by about 90 words in total. The plan merges no paragraphs. The refusal itself lives in the script, the other route row 3 offers.
8. `[verified: grep of "append code-review" and "review-ledger.sh append" outside tests and plans; review-orchestrator.md:16-19; ready-for-review/SKILL.md:91; review-pr/SKILL.md:86]` Only `code-review/SKILL.md` holds append commands. `/ready-for-review`, `/review-pr` and `review-orchestrator` reach `append` only by running `/code-review`. GH-1533's Scope bullet about the `ready-for-review` body passing the value therefore has no append there to edit.
9. `[verified: code-review/SKILL.md:50, :244, :426]` `/code-review` already identifies its subject on each invocation. Step 0.6's discriminator asks whether the diff under review is "exactly `git diff --cached` on a `HEAD` that is not the default branch". The `scope:` tag names `RFR cumulative pass`, and `:426` defines a `/review-pr` pass.
10. `[verified: ready-for-review/SKILL.md:91; review-pr/SKILL.md:86; require-review-orchestrator-routing.sh:16-17; subagent-delegation/SKILL.md:215 per the exploration summary]` A cumulative pass and a `/review-pr` pass both pass args `unrouted <path>`. The HALT fallback passes `unrouted` alone for a staged round. The args alone therefore do not tell the kinds apart.
11. `[verified: code-review/SKILL.md:46-50, :303]` `/code-review` also runs as a presentation-path review and as an ad-hoc review, which `:46-47` list among the contexts that typically run unnarrowed. `:50` classifies those contexts by the diff under review, not by which context fired. Only `:303` names a subject with no git diff: "a pasted-snippet or ad-hoc review with no git diff behind it at all". Nothing in the file says which diff a presentation-path review reads.
12. `[verified: docs/design-decisions/defect-class-exit-rule.md:47, :49; ready-for-review/SKILL.md:93]` The exit-rule replay counts "a branch's first recorded cumulative pass with no ADDRESS-class row". It takes a recorded pass from a surviving disposition record, which `/ready-for-review` writes, and the record never mentions `/review-pr`.
13. `[verified: docs/design-decisions/architect-disposition-challenge-pilot.md:106]` The challenge pilot's tag-coverage tally leaves out `/review-pr` rounds. Today it needs a transcript read to find them, because "neither skill text settles whether such a pass appends ledger rows".
14. `[unverified]` Whether a `/review-pr` pass appends ledger rows today. The design does not depend on it, because any row such a pass writes says `review-pr`.
15. `[verified: review-ledger.sh:423-439; CHANGELOG.md:152-157, :158-165]` Three earlier declared inputs are refused when absent: `--round`, a lane on ADDRESS, DEFER and SETTLED, and `--source` on ADDRESS. Each CHANGELOG entry tells callers outside `/code-review` to pass the flag.
16. `[verified: review-ledger.sh:463-473; test_author_outcome.py:1902]` The one optional declared pair, `--authoring-agent` and `--authoring-effort`, stores `""` when omitted, and the author-outcome reader carries a case for that empty value.
17. `[verified: review-ledger.sh:412-419; code-review/SKILL.md:460]` Unrecognized flags exit 2, so a pre-pull session can meet a changed flag set. The `:460` text such a session holds corrects and retries a listed set of rejections, never skipping them. A missing `--pass-kind` is not in that set. That text reports a rejection with no correction to the engineer with the script's reason. — superseded by row46: The `code-review/SKILL.md:460` cite is obsolete, because the retry list is at `:464`.
18. `[verified: review-ledger.sh:639-645, :671; _review-ledger-lib.sh:874-886]` The dedup key is an include list of every declared field, `authoring_agent`, `authoring_effort` and `reviewers` among them. It leaves out the stamped or captured fields: `schema_version`, `event_time`, `id`, `reviewed_head` and `reviewed_tree`. The retry check compares every field outside its exclude list, which matches that key.
19. `[verified: code-review/SKILL.md:327; test_review_ledger_script.py:2072-2084]` The noise count greps `show --out` rows for `"disposition":"CONSULT","rationale":"noise"`, and an existing test pins that run in a shown row.
20. `[verified: review-ledger.sh:583-602]` One `jq -nc` object literal builds the row, so a field's position in that literal is its position in the stored line.
21. `[verified: _review-ledger-lib.sh:23, :59-64, :93-113; test_review_ledger_lib.py:308-311]` The lib already holds the closed-set pattern: `_REVIEW_LEDGER_CONSULT_VERDICTS`, `_review_ledger_consult_hint` and `_review_ledger_validate_consult`. Their input matrix lives in `TestValidateRoundCapVerdict`.
22. `[verified: test_review_ledger_script.py:2027-2070, :2094-2167]` The verdict parity tests read the skill's words from a "where `<verdict>` is ..." sentence up to its first period. They compare those words with the script's `Pass one of:` listing and its usage text. The flag parity tests require every `append` flag in the usage text to appear in a skill template span, and the reverse.
23. `[verified: test_review_ledger_wiring.py:45, :62, :220, :225; test_code_review_challenge_and_round_cap.py:378-382]` Several text pins hold:
    - `--authoring-effort high` appears exactly three times, and `--reviewer '<lane>'` once.
    - The substrings `--round <N> --source '<file:line>' [--decided-by` and `--defer-criterion '<name>' --ref '<id>' --relog --cited-line '<file:line>']` are pinned.
    - The CONSULT command is pinned through `--round <N>` and its closing backtick. — superseded by row46: The `test_code_review_challenge_and_round_cap.py:378-382` cite is obsolete, because the CONSULT pin is at `:402`.
24. `[verified: grep of review-ledger.sh across test files; test_lib_cursor_identity.py:73, :960; test_author_outcome.py:1202-1208, :1226-1325]` Seven test files run the real `append` and expect a row:
    - `test_review_ledger_script.py`.
    - `test_announce_branch_review_history.py:116`.
    - `test_require_code_review.py:893`.
    - `test_enforce_marker_script_shape.py:2878`.
    - `test_author_outcome.py:1202-1208`, one helper behind six calls.
    - `test_branch_records_archive.py:141`.
    - `test_lib_cursor_identity.py:960`, through the `_append_args` it imports from `test_review_ledger_script.py` (`:73`). It needs no edit while `_append_args` defaults `pass_kind` to `"staged"`. — superseded by row45: The `test_author_outcome.py:1202-1208` entry is obsolete, because that file no longer runs the real `append`. The `test_lib_cursor_identity.py` entry is obsolete, because that file imports `_append_args` from `_review_ledger_helpers.py` and the diff edits it. M1's "six of row 24's seven files" rests on both entries, and row 45 names the six.
25. `[verified: ready-for-review/SKILL.md:93]` The disposition-record paragraph says the record "is canonical for the pass kind and Outcome the ledger has no column for". Once the ledger stores the field, that is false.
26. `[verified: defect-class-exit-rule.md:3, :143-145; cost-levers-considered.md:758 per the exploration summary]` The Revisit trigger and the 2026-11-17 follow-up paragraph are dated records.
27. `[verified: grep of "pass kind" and "pass-kind" under docs/]` Four lines in design-decision records say the ledger lacks a pass kind:
    - `branch-scoped-review-ledger.md:5` and `:240`.
    - `round-cap-consult-rearm.md:90`.
    - `architect-disposition-challenge-pilot.md:94`.

    This change removes a premise of each line but overturns none of the decisions they record.
28. `[verified: CHANGELOG.md:87-92, :152-157; grep of CHANGELOG in README.md, CONTRIBUTING.md, docs/ and .claude/rules/]` The schema-6 change and the lane change each got an `[Unreleased]` entry. No doc requires one.
29. `[verified: select-tests.py:732-745]` For this file set the domain rules select `claude/.claude/hooks/tests`, `claude/.claude/scripts/tests` and `claude-skills/skills/tests`. `CHANGELOG.md` selects nothing.
30. `[verified: check-skill-length.sh:130-145; hooks/_lib.sh:3233-3240]` The skill-length gate counts physical lines (`awk 'END{print NR}'` over the staged file), with a cap of 550 for `code-review/SKILL.md` and 200 for `ready-for-review/SKILL.md`.
31. `[engineer-verified: "Keep the entry (Recommended)"]` The engineer selected this label when asked whether the `CHANGELOG.md` entry, which the Ask does not name, stays in this plan.
32. `[unverified]` Whether a session holding the pre-pull `:460` text treats a `--pass-kind` rejection that states each value's meaning as one it can correct, or reports it to the engineer (row 17). — superseded by row46: The `:460` cite is obsolete, because the retry list is at `:464`.
33. `[unverified]` A later replay keyed on the ledger's `pass_kind`, which the Revisit trigger (`defect-class-exit-rule.md:145`) waits on without specifying, would read a `/review-pr` pass labelled `cumulative` as a cumulative pass and could take it for an exit pass.
34. `[verified: review-ledger.sh:412-419, :671, :784; _review-ledger-lib.sh:884-886; scripts/tests/conftest.py:979-980]` What a revert leaves:
    - The reverted script rejects `--pass-kind` as an unknown argument, with exit 2 and the usage text.
    - Rows at schema 8 stay readable:
      - The readers read no version field and read rows by key.
      - `show` prints each whole row through `tojson`.
      - The dedup projection ignores a key it does not list.
    - The reverted retry check still sees `pass_kind` on a schema-8 retirer, so a retry against one is rejected as no longer live.
35. `[verified: test_review_ledger_script.py:3126-3141, :3219-3232]` The two earlier schema bumps split on retry. A retry against a retirer from before schema 5, which has no `reviewers` key, is rejected as no longer live. A retry against a retirer from before schema 6, which has no reviewed state, adds no row.
36. `[verified: ready-for-review/SKILL.md:15, :17, :43, :91; marker.sh:1110-1122; review-pr/SKILL.md:86]` In `/ready-for-review`'s documented flow, Step 0.1's short-circuit cannot fire in the cumulative invocation:
    - Step 1 requires a clean working tree, and each fix lands as a commit before the loop returns to step 2.
    - `marker.sh check code-review` reads an empty staged diff as `no-match`, a case its comment names for step 3.
    - `ready-for-review/SKILL.md` does not say whether the short-circuit applies there, and nothing re-checks the index between step 2 and step 3.
    - `review-pr/SKILL.md:86` says the short-circuit does not apply in a `/review-pr` pass.
37. `[verified: test_review_ledger_lib.py:43-46, :616-626, :1962-1977, :1987-1993]` The lib tests import `_DEDUP_KEY_CHANGES` from the script tests. `test_the_fixture_row_has_exactly_the_keys_the_script_writes` compares the lib's `_row` keys with it, and `test_the_differing_field_cases_name_every_dedup_key_field` compares `_RETIRER_KEY_FIELD_CHANGES` with it. Neither lib table holds `pass_kind`, and `_row` is at schema 6.
38. `[verified: test_review_ledger_script.py:2094-2112, :2155-2167; test_review_ledger_wiring.py:26-50]` The flag parity tests compare the usage text's flags with the union of every template span's flags, so one span carrying a flag satisfies both directions. The `--authoring-effort high` literal is pinned by an exact count of 3.
39. `[verified: docs/scripts.md:251-253, :257; test_review_ledger_script.py:3854-3857]` Rounds are whole groups by `session_id` and `round`, whatever their schema, with CONSULT rows left out. A pair needs an ADDRESS row in round N, and its tally is per row of round N+1. Test fixtures write rows with no `schema_version` key.
40. `[verified: _review-ledger-lib.sh:66-83; review-ledger.sh:269-292]` Two rejections already state the meaning of what they ask for: the lane hint glosses each non-agent lane, and the missing-`--round` message explains the round number.
41. `[verified: code-review/SKILL.md:25; author_outcome.py:105, :818-821 per the round-2 review]` Step 0.1 defines the round number as a count of `/code-review` invocations and passes one value to every append of a round, so one `session_id` and `round` group holds one invocation's rows. That holds only while the session tracks its counter. `author_outcome.py` already treats a session whose ledger round sequence does not match its round-opens as untrusted.
42. `[verified: marker.sh:1099-1100; hooks/_lib.sh:1828-1829]` While a merge, rebase, cherry-pick or revert is in progress, the marker check hashes `git diff --cached "$BASE"`, the staged diff relative to that base, not plain `git diff --cached`.
43. `[engineer-verified: "Keep the notice in scope, finish plan review (Recommended)"]` `anchors: root`. The pass-kind conflict notice stays in this plan's scope. The engineer selected this label when plan review asked whether the added notice and its `round_member` jq def stay in scope.
44. `[engineer-verified: "Proceed anyway"]` `anchors: root`. This plan goes ahead at its `Projected diff:` without a split. The engineer selected this label when asked "This plan projects about 1330 changed lines (an estimate; threshold 400). Split into smaller PRs now, or proceed?"
45. `[verified: _review_ledger_append_argv.py:7-9; _ledger_reader_helpers.py:10, :36-45; test_branch_records_archive.py:53, :134; test_lib_cursor_identity.py:65; grep of review-ledger.sh, run_review_ledger_append and append_finding in test_author_outcome.py and scripts/tests; the session's git diff --numstat origin/main...HEAD]` The real-`append` callers row 24 lists have moved:
    - `test_author_outcome.py` runs no real `append`.
    - The scripts tests that do run it reach it through `review_ledger_append_argv`, which passes `--pass-kind staged`. `test_branch_records_archive.py` calls it directly. `test_transcript_review_ledger.py`, `test_transcript_review_ledger_copies.py` and `test_transcript_ledger_dispositions.py` call it through `_ledger_reader_helpers.py`'s runners, and the diff does not touch those three.
    - `test_lib_cursor_identity.py` imports `_append_args` from `_review_ledger_helpers.py` (`:65`), and the diff changes one of its lines (1 added, 1 deleted).
    - Of row 24's seven files the diff edits six, all but `test_author_outcome.py`. M1's count of six still holds, but `test_lib_cursor_identity.py` is among the six and `test_author_outcome.py` is not.
46. `[verified: code-review/SKILL.md:464; test_code_review_challenge_and_round_cap.py:402]` Two cites in earlier rows name lines that have since moved:
    - The retry list that rows 17 and 32 cite as `code-review/SKILL.md:460` is at `:464`.
    - The CONSULT pin that row 23 cites as `test_code_review_challenge_and_round_cap.py:378-382` is at `:402`.

**Mechanisms:**

**M1. A required `--pass-kind` with a closed value set, refused when absent.** `anchors: root, row2, row3, row15, row16, row17`. This is the recommendation for open choice 2, and G2 is the cost it accepts. Five other primitives fail:

- An optional flag that stores `""` as undeclared, the `--authoring-agent` model (row 16). A pre-pull session or an outside caller would then write undeclared rows silently and with no end date, and every reader would carry a fifth state at schema 8 and above. Refusal turns the same staleness into one exit 2 whose message carries the fix (M11).
- Deriving the kind from git state, such as the index tree against HEAD's tree. A cumulative pass, a `/review-pr` pass and an ad-hoc review of a clean tree all show the index equal to HEAD (rows 10, 11), and schema-6 rows already let a reader compute that much.
- Deriving it from marker state. `/ready-for-review`'s active marker spans step 3's staged fix-commit rounds as well as its cumulative pass (`ready-for-review/SKILL.md:30-35`, `:91`), so it cannot tell them apart.
- A token in the args, or an environment variable set by the invoking skill. A new args word changes the contract row 5 keeps, and `code-review/SKILL.md:303` reads the path as whatever follows `unrouted`. An environment variable does not survive across Bash tool calls.
- A `--rationale` prefix, as the challenge pilot's `<scope>` is. CLEAN rows take no `--rationale` (`review-ledger.sh:450-453`), so clean rounds would carry no kind.

What refusal costs beyond recording `""`: test edits in six of row 24's seven files. Both choices need the template edits and the CONSULT pin change.

**M2. Four values, two named for an invocation and two for a diff, in a stated order.** `anchors: row2, row9, row10, row11, row12, row13, row33`. This is the recommendation for open choice 1.

- `cumulative`: `/ready-for-review` step 3's cumulative PR-vs-base pass.
- `review-pr`: a `/review-pr` pass.
- `staged`: any other round whose diff under review is exactly `git diff --cached`, on any branch. That covers every commit-gate round, routed or not, the HALT fallback, a commit to the default branch, and an ad-hoc or presentation-path review whose diff is exactly the staged diff. Step 0.1's short-circuit passes it in every invocation (M13).
- `other`: any other subject, such as a commit range, a diff that also holds unstaged changes, or a review with no git diff behind it (row 11).

The Step 0.1 sentence lists the two invocation values first and gives `staged` to "any other round", so a round that two descriptions fit gets one value. `staged` keys on the diff, not on which context fired, as `:50` does for narrowing (row 11). Step 0.1's sentence drops Step 0.6's default-branch qualifier (row 9) and says so inline. A default-branch commit is therefore `staged`. `:244`'s example tag calls that case a "cumulative diff", and the tag does not decide the value.

A commit-gate round is also `staged` while a merge, rebase, cherry-pick or revert is in progress. The gate then reads the staged diff relative to that operation's base (row 42), and it is still the staged diff the round reviews. The sentence's "exactly `git diff --cached`" is `:50`'s own wording for the same rounds, so the two read alike.

Four other value sets fail:

- `staged` and `cumulative` alone. A `/review-pr` pass folded into `cumulative` could read as an exit pass (rows 12 and 33), and a required flag would leave a review with no git diff behind it no honest value.
- Three values without `other`. This fails on a review with no git diff behind it alone.
- The pilot's `narrowed` and `unnarrowed`. A default-branch commit is a staged round that runs unnarrowed (`code-review/SKILL.md:48`, `:244`), so the pair does not separate staged rounds from cumulative passes.
- `/review-pr` folded into `other`. The pilot tally needs those rounds by name (row 13).

**M3. Step 0.1 fixes the kind, inside the paragraph that already fixes the per-round value, and each template carries `--pass-kind <kind>`.** `anchors: row3, row7, row8, row9, row10`. Neither SKILL.md gains a physical line. The delivered diff changes seven existing lines of `code-review/SKILL.md`, one more than the six row 7's question stated, because the STOP template at `:451` also takes the flag. Four alternatives were set aside:

- A new paragraph. It adds a line that needs an offsetting deletion, and the existing paragraph is already the home of the rule that every append in a round passes the same value.
- Value meanings in `--help` only. Each round would have to run `--help`, or fail one append, before it knew the value.
- An instruction in `/ready-for-review` and `/review-pr`. Neither holds an append (row 8). Each sits at or one line under its 200-line cap (row 30 and the exploration summary). A routed `review-orchestrator` round would get no instruction.
- Reading the kind from the args. Row 10 rules this out.

**M4. `pass_kind` is in the dedup key and is compared by the retry check, as `reviewers` is.** `anchors: row18, row35`. Declared inputs go in the dedup key, and lanes did. Captured or stamped values stay out of it, and the reviewed state did. `pass_kind` is declared, and it is the same for every append of one round. The retry check must compare every field the key holds, because a retry that passed the check and then missed the dedup would land a second row retiring the same decision.

An append that repeats a landed row with another `pass_kind` is therefore not a retry. Its outcome by row type, which the docs bullet states:

- A ref-less row or a carry lands as a second row and exits 0. It prints the pass-kind notice, except on a CONSULT or STOP row. Its round then holds two values and reads as unknown (M14). A per-row tally counts that finding twice.
- Any other `--ref` row is rejected as no longer live, so a landed `--ref` row's pass kind is final.
- A `--ref` append that landed before the pull, retried after it, is rejected as no longer live, because the landed row has no `pass_kind`. `docs/scripts.md:307`'s no-op covers only a retry with the same fields, which this is not. A retry against a pre-schema-5 retirer already meets the same rejection for `reviewers` (row 35).

The notice does not need a repeat. Any append other than a CONSULT or STOP row prints it when its round already holds a round-member row at schema 8 or more with another `pass_kind`, because the round then reads as unknown (M14). The row still lands and the exit stays 0. A failed read of the ledger skips the notice, so it is best-effort. The round still reads as unknown to every reader, because each reader works out a round's kind from its rows (M14). Refusing that append was set aside, because the round's first row would then fix the kind for every later append of the round, a wrong kind included.

Two alternatives were set aside:

- Out of both the key and the retry check, as the reviewed state is. Every retry would then be a no-op, the pull-window one included. A changed retry would also exit 0 and keep the first value. A session correcting a label would then wrongly believe it had. Its round would carry the wrong kind with nothing marking it. Under the chosen design the same correction either marks the round unknown or is refused aloud. The pull-window `--ref` retry this would fix needs a lost response and a pull between two attempts.
- In the key but out of the retry check. A retry with another value would pass the check, miss the dedup and retire one decision twice.

**M5. The field sits right after `round`.** `anchors: row19, row20`. A field between `disposition` and `rationale` would break the noise grep and its pinned test. After `round` also keeps it beside the round's other per-round value.

**M6. Validation and its hint live in the lib, with the matrix in the lib's tests.** `anchors: row21`. This follows `.claude/rules/bash-unit-test-seams.md` item 1, extending a sibling lib whose domain covers it. The subprocess tests keep one case per branch, per `shell-script-conventions.md`.

**M7. The reader rule goes in `docs/scripts.md`, and the CHANGELOG gets an entry.** `anchors: row4, row15, row28, root`. The bullet cites `code-review/SKILL.md` § "Step 0.1 — Short-circuit already-reviewed diff" for what each value marks rather than restating the mapping. M14 sets the rule's grain, and M4 the retry outcomes it states. The CHANGELOG entry follows row 28's precedent. It carries the migration notice G2 makes necessary and the restart the lane entry asked for (row 15), and M12 adds the revert text.

The shipped docs bullet (`docs/scripts.md:213`) and CHANGELOG line (`CHANGELOG.md:171`) say the notice prints, without the best-effort and CONSULT/STOP qualifiers, and Critical files quotes both as they ship. Both stay as written, for three reasons:

- An earlier sub-item of the same docs bullet (`docs/scripts.md:211`) already leaves CONSULT and STOP rows out of their round.
- A skipped notice loses no data, because every reader works out a round's kind from its rows (M14).
- The CHANGELOG line summarizes the docs bullet rather than restating its rules.

**M8. `ready-for-review/SKILL.md:93` drops its pass-kind claim within its own line.** `anchors: row25, row30`. The record stays canonical for Outcome only, and the ledger becomes the one home of the pass kind.

**M9. Dated and decision records stay as written.** `anchors: row6, row26, row27`. Scope discipline Axis 3 makes the dated records read-only. `.claude/rules/design-decisions.md` edits a decision record only when a later decision overturns it, and this change overturns none (row 27). The Revisit trigger stays half met until fix shape lands, which row 6 puts out of scope.

**M10. One `code-writer` dispatch covers every file.** `anchors: row22, row23, row24`. The parity tests read the Step 0.1 sentence, the rejection text and the usage text together. A split would restate the flag name, the value set, the field position and the sentence shape in every prompt.

**M11. The rejection states each value's meaning.** `anchors: G2, row17, row32, row40`. The callers that meet the rejection are a session whose loaded skill predates the flag (G2) and an outside caller. Neither holds the Step 0.1 sentence. A message that only pointed at Step 0.1 would point a stale session at text it lacks, and the `:464` text that session holds names no correction for a missing flag (row 17). The hint therefore carries the mapping, as the lane hint glosses its lanes and the missing-`--round` message explains the round number (row 40).

The mapping then has two homes, Step 0.1 and the hint. `CLAUDE.md` § "Engineering Judgment" names instructional prose that must stand alone as an exception to single source of truth, and a rejection read by a caller without the skill is that case. The parity tests pin the value set across Step 0.1, the hint and the usage text (M15). Two alternatives were set aside:

- A pointer to Step 0.1 alone. A stale session holds the old Step 0.1, so it would guess from four bare words or stop.
- An instruction to re-read the skill from disk. An outside caller has no skill to read, and the step depends on the session finding its stowed skill file, which the old `:464` never asks it to do.

A value a stale session declares from the hint is its reading of its own round, the reading Step 0.1 asks of a fresh session. Nothing in the row tells the two apart. Whether a stale session corrects from the hint or reports the rejection is row 32's open fact. Either way the validator runs before any I/O, so no row lands without a valid value. The CHANGELOG entry asks for a restart, so the first append after the pull is not rejected at all.

**M12. Rollback is a revert, and the CHANGELOG says what it leaves.** `anchors: G2, row34`. A revert needs no data step, because the reverted script reads rows at schema 8 (row 34). It leaves two things:

- G2's window, flipped. A session that loaded the new `/code-review` passes `--pass-kind` to a script that rejects it as an unknown argument, on every append, until the session restarts.
- A `--ref` retry against a schema-8 retirer, rejected as no longer live. This is the reverse of M4's pull-window case, and it is as narrow.

The CHANGELOG entry states the data safety, the restart and the `--ref` residual. A revert deletes that entry with the rest of the change. The entry therefore reaches the engineer deciding the revert, not a stow consumer who pulls it, as the schema-6 entry's revert note does (`CHANGELOG.md:342`). A config switch that turns the requirement off was set aside: it adds a key and a second code path for a window that a restart closes.

**M13. Step 0.1's short-circuit CLEAN append passes `staged` literally.** `anchors: row11, row36, row42`. The short-circuit matches only the staged diff's marker, read relative to a base while a merge, rebase, cherry-pick or revert is in progress (row 42). `staged` is therefore true of its row in every invocation (M2). A literal needs no judgment, so the row cannot read `cumulative` in an invocation where no cumulative review ran, which would corrupt the clean-cumulative-re-pass count. In `/ready-for-review`'s documented flow the short-circuit never fires in the cumulative invocation, and `/review-pr` bars it (row 36). Two alternatives were set aside:

- Letting the Step 0.1 sentence's order decide. In an invocation from `/ready-for-review` step 3 the sentence picks `cumulative`, for a row no cumulative review wrote.
- Barring the short-circuit there, as `review-pr/SKILL.md:86` does for its own pass. That changes `/ready-for-review`'s behavior, which the Ask does not cover, in a file at its line cap (row 30). Out of scope records it.

**M14. The reader rule has one grain, the round.** `anchors: row4, row39, row41, root`. A round's rows come from one `/code-review` invocation (row 41), so they share one subject, and the pass kind belongs to the round. Each row only records it.

- A round's pass kind is the one value its rows at schema 8 or more hold. With no such row, or with two values among them, it is unknown, and unknown is none of the four.
- Every row of a round counts under that value, a row below schema 8 included. A pair's tally, which is per row of round N+1 (row 39), therefore counts under round N+1's kind.
- A row below schema 8 takes its round's kind on the round number alone (row 41). The docs bullet says so, so a count can leave out a session whose round sequence it does not trust.
- A CONSULT or STOP row is left out of its round, as `docs/scripts.md:278` has it:
  - It counts under its own value.
  - Below schema 8 it counts as unknown even when its round has a known kind, because it is not a member of that round.
  - A CONSULT row can also be appended with no `/code-review` round in flight.
  - STOP rows began at schema 7, so a STOP row below schema 8 is a schema-7 row.
- A row whose `schema_version` is absent or not a number counts as below 8, because fixtures and early rows carry none (row 39).

A per-row grain was set aside. A round that straddles the pull would then count its schema-7 rows as unknown and its schema-8 rows as their kind, so a per-row count and a per-round count of one file would disagree. Which round labels a pair in a report is report design, which row 6 puts out of scope.

**M15. Tests pin each template, each message and each stored value.** `anchors: row22, row23, row24, row37, row38`.

- The flag parity tests compare sets, so one span carrying `--pass-kind` satisfies them (row 38). A per-span pin in `test_review_ledger_wiring.py`, beside the `--authoring-effort high` count it follows, catches a span that drops or doubles the flag.
- The subprocess rejection cases assert the whole message line, as the missing-`--round` case does (`test_review_ledger_script.py:810-816`), so an exit 2 from another branch cannot pass them.
- A CLEAN row and a CONSULT row each assert their stored value, because clean cumulative re-passes are the count the issue exists for.
- The lib fixtures that mirror the row's keys gain `pass_kind` (row 37), and two cells pin M4's old-schema outcomes, one at each layer.

## Critical files

Implementation:

1. `claude/.claude/scripts/_review-ledger-lib.sh`, cited at its lines on the branch:
   - It adds, as the Approach gives them:
     - `_REVIEW_LEDGER_PASS_KINDS`, `_review_ledger_pass_kind_hint` and `_review_ledger_validate_pass_kind VALUE`.
     - `_REVIEW_LEDGER_PASS_KIND_FIRST_SCHEMA` and `_review_ledger_note_pass_kind_conflict`.
     - The `round_member` def in `_REVIEW_LEDGER_JQ_COMMON`, which `_REVIEW_LEDGER_JQ_TREND`'s filter also reads for its CONSULT and STOP exclusion.
   - The pass-kind helpers sit beside `_REVIEW_LEDGER_CONSULT_VERDICTS` (`:23`), `_review_ledger_pass_one_of_hint` (`:78-84`) and `_review_ledger_validate_non_finding` (`:122`).
   - The hint ends with `_review_ledger_pass_one_of_hint`'s listing.
   - Both rejections reuse `_review_ledger_reject` (`:63-69`). Membership reuses `_lib_list_contains` (`hooks/_lib.sh:5253`), as `_review_ledger_validate_lanes` (`:327`) does.
   - The validator performs no I/O, prints its reason to stderr and returns 1.
   - The comment above `_review_ledger_takes_no_finding` (`:110-111`) names the `round_member` def.
   - The retry check, `_review_ledger_check_not_retired` (`:968-981`), is unchanged (M4).
2. `claude/.claude/scripts/review-ledger.sh`, in file order, cited at its lines on the branch:
   - `:44-46`: the schema comment and constant, per the Approach's schema and comment bullets.
   - `:54` and `:82`: the usage synopsis and the `--pass-kind` sentence, per the Approach's usage bullet.
   - `:137-140`: the usage text's dedup field list, per the same bullet.
   - `:479`: a `PASS_KIND=""` initialization after `ROUND=""`.
   - `:500`: `--pass-kind` in the value-flag arity list.
   - `:518`: a `--pass-kind) PASS_KIND="$2"; shift 2 ;;` parse arm.
   - `:612`, between `_review_ledger_validate_lanes` and `_review_ledger_validate_stop`: `_review_ledger_validate_pass_kind "$PASS_KIND" || exit 2`.
   - `:710-711`: `--arg pass_kind "$PASS_KIND"`, and `pass_kind: $pass_kind` right after `round: $round` in the object literal (M5).
   - `:762-764`: the dedup comment, per the Approach's comment bullets.
   - `:769-770`: the call-tally comment, per the same bullets.
   - `:790`: `pass_kind` right after `round` in the include list (M4).
   - `:796`, right after the append's failure check: `_review_ledger_note_pass_kind_conflict "$LEDGER_FILE" "$SESSION_ID" "$ROUND" "$PASS_KIND" "$DISPOSITION"` (M4).
3. `claude-skills/skills/code-review/SKILL.md`. Changes lines `:25`, `:27`, `:333`, `:441`, `:451`, `:462` and `:464` as the Approach gives them, with net zero lines.
4. `claude-skills/skills/ready-for-review/SKILL.md`. Changes `:93` as the Approach gives it, with net zero lines.
5. `docs/scripts.md`. Adds this bullet after `:204`, at the **Lanes.** bullet's indent:
   - **Pass kind.** From schema 8 each row stores `pass_kind`, one of `staged`, `cumulative`, `review-pr` or `other`. `code-review/SKILL.md` § "Step 0.1 — Short-circuit already-reviewed diff" says which value a round passes.
     - `append` refuses a row without one of the four, so every row at schema 8 or more holds one.
     - A row is below schema 8 when its `schema_version` is absent, not a number, or less than 8. Such a row has no `pass_kind`.
     - A pass kind belongs to a round, as "To compare two rounds" below forms rounds. A round's pass kind is the one value its rows at schema 8 or more hold. A round with no such row, or with two values among them, has an unknown pass kind, which is none of the four.
     - Every row of a round counts under its round's pass kind, a row below schema 8 included. A pair's tally of round N+1's rows therefore counts under round N+1's pass kind.
     - A row below schema 8 takes its round's pass kind on the round number alone, so the count is only as good as that session's round sequence.
     - A CONSULT or STOP row is left out of its round, as "To compare two rounds" has it. It counts under its own `pass_kind`, or as unknown below schema 8 even when its round has a known pass kind. STOP rows began at schema 7, so a STOP row below schema 8 is a schema-7 row.
     - The value is the appending session's declaration. Nothing checks it against the diff the round reviewed.
     - An append whose round already holds a row at schema 8 or more with a different `pass_kind` still lands and exits 0, and prints a stderr notice naming the stored kind and saying the round now reads as an unknown pass kind.
     - `pass_kind` is in the dedup key, so an append that repeats a landed row with another value is not a retry:
       - A ref-less row or a carry lands as a second row. Its round then holds two values, and a per-row tally counts that finding twice.
       - Any other `--ref` row is rejected as no longer live, so a landed `--ref` row's pass kind is final.
       - A `--ref` append that landed before schema 8, retried after it, is rejected as no longer live, because the landed row has no `pass_kind`.
     - `show` prints `pass_kind`, and `render` does not.

   It also rewrites the first sentence of the `--ref` retry sub-item under the **Row links.** bullet (`:307`) as these two, and the sub-item's last sentence stays:
   - A retry of a `--ref` append whose first attempt landed under schema 8 is a no-op. An earlier first attempt is rejected as no longer live, as the **Pass kind** bullet above says, and `docs/design-decisions/review-ledger-stop-records.md` § "Accepted residuals" records the same outcome across the schema-7 upgrade.
6. `CHANGELOG.md`. Adds this entry under `## [Unreleased]` / `### Changed`, after the `git-feature-branch-sync` entry:
   - **`review-ledger.sh append` now requires `--pass-kind` and records it on each row.**
     - Each new row stores `pass_kind` (`staged`, `cumulative`, `review-pr` or `other`), and `schema_version` is now 8. `docs/scripts.md`'s `review-ledger.sh` entry says how to read rows written before schema 8. An `append` whose round already holds a row of another kind still lands and prints a stderr notice naming the stored kind.
     - `/code-review` passes the value on every append, and `/ready-for-review`'s disposition record is no longer the home of a pass's kind.
     - **Migration:** an `append` without a valid `--pass-kind` now exits 2 and writes nothing, and the rejection says what each value means. Any caller outside the stowed `/code-review` skill must pass the flag.
     - A session that loaded `/code-review` before the pull may keep its old skill text, so each of its appends is rejected (exit 2, nothing written) until the call carries `--pass-kind`, and a value picked from the rejection hint is that session's own reading of the round. Restart any session that loaded `/code-review` before the pull: a restart avoids a rejected first call and a pass kind guessed from the rejection hint.
     - The change is live on `git pull`.
     - Reverting it needs no data change, because the reverted script's readers that read rows by named key ignore the added field. The exception is the retry check: a `--ref` append that landed at schema 8 and is retried after the revert is rejected as no longer live. After a revert, restart any session that loaded `/code-review` since the pull, because the reverted script rejects `--pass-kind` as an unknown argument.

Tests:

7. `claude/.claude/hooks/tests/test_review_ledger_script.py`. The edits are:
   - It imports the shared helpers item 13 holds, `_append_args`, `_clean_args`, `_non_finding_args`, `_run` and `CURRENT_SCHEMA_VERSION` among them, rather than defining them.
   - `_round_cap_verdict_args` gains a `pass_kind: str = "staged"` parameter that it passes as `--pass-kind`.
   - Each hand-built append that expects a row gains `--pass-kind staged`. A hand-built append that expects a rejection from a check that runs before the validator needs none.
   - Every expected current schema reads item 13's `CURRENT_SCHEMA_VERSION`, and no test spells it as a literal. `_row_envelope_bytes` (`:154`) also gains `"pass_kind": "staged"` after `"round"`.
   - `TestReviewLedgerAppendHappyPath`'s expected row moves to schema 8 and gains `"pass_kind": "staged"` after `"round"`.
   - `_DEDUP_KEY_CHANGES` gains `"pass_kind": "cumulative"`. Its cases then show a ref-less row with another value landing a second row, and a `--ref` retry with another value rejected as no longer live (M4).
   - `TestReviewLedgerDedupKey` gains a case (`:3415-3432`). It appends a CLEAN row, rewrites it with `pass_kind` deleted and `schema_version` 7, appends it again, and asserts two rows whose schema versions are `[7, 8]`.
   - The `TestReviewLedgerShow` case that shows a schema-2 row beside a current one also asserts that the schema-8 row shows `pass_kind` `staged` and the schema-2 row shows no `pass_kind`.
   - The `TestReviewLedgerRoundCapVerdictAppend` case at `:1382-1389` passes `pass_kind="review-pr"` and asserts the stored `pass_kind` is `review-pr`.
8. `claude/.claude/scripts/tests/test_review_ledger_lib.py`. The edits are:
   - It imports `CURRENT_SCHEMA_VERSION` from item 13, and `_bash` and `_call` from item 15.
   - `_row` (`:784-786`) moves to `schema_version` 8 through `CURRENT_SCHEMA_VERSION` and gains `"pass_kind": "staged"` after `"round"`, which `test_the_fixture_row_has_exactly_the_keys_the_script_writes` (`:2186`) needs (row 37).
   - `_RETIRER_KEY_FIELD_CHANGES` (`:2174-2182`) gains `"pass_kind": "cumulative"`, which `test_the_differing_field_cases_name_every_dedup_key_field` (`:2189`) needs. Its parametrized case in `TestCheckNotRetired` then pins at the lib layer that the retry check compares `pass_kind`.
   - The per-attempt retry case (`:2192-2198`) takes `schema_version` from `_DEDUP_KEY_EXEMPT_CHANGES`, as it takes its other per-attempt fields.
   - `TestCheckNotRetired` gains `test_a_retry_is_rejected_against_a_retirer_written_at_schema_7` (`:2208`). A retirer at `schema_version` 7 with `pass_kind` deleted, and a retry identical to it apart from a `pass_kind` and its per-attempt fields, is rejected as no longer live (M4).
9. `claude-skills/skills/tests/test_code_review_challenge_and_round_cap.py`. The CONSULT pin at `:402` ends `--round <N> --pass-kind <kind>` and then the backtick.
10. `claude/.claude/hooks/tests/test_announce_branch_review_history.py` (`:116-120`), `claude/.claude/hooks/tests/test_require_code_review.py` (`:893-895`), `claude/.claude/hooks/tests/test_enforce_marker_script_shape.py` (`:2878`) and `claude/.claude/scripts/tests/test_branch_records_archive.py` (`:141-142`). Each real `append` passes `--pass-kind staged`: the three hooks tests through item 13's `_append_args` or `_clean_args`, and `test_branch_records_archive.py` through item 17's `review_ledger_append_argv`.
11. `claude/.claude/scripts/tests/_ledger_reader_helpers.py`. Its `run_review_ledger_append`, the real-`append` runner the ledger-reader tests share, builds its command line with item 17's `review_ledger_append_argv`.
12. `claude-skills/skills/tests/test_review_ledger_wiring.py`. Adds `TestReviewLedgerPassKindLiteral` beside `TestReviewLedgerAuthoringEffortLiteral` (M15). It takes every inline code span of `code-review/SKILL.md` that holds both `review-ledger.sh append` and `--disposition`, and asserts:
    - There are five such spans.
    - Each holds `--pass-kind ` exactly once.
    - The span inside Step 0.1's section, read with `_heading_section_text` and `_CODE_REVIEW_STEP_0_1_HEADING` (`_skill_md_helpers.py:585`), passes `staged`, and the other four pass `<kind>`.

13. `claude/.claude/hooks/tests/_review_ledger_helpers.py`, new. It holds what the tests that run `review-ledger.sh` share: the schema version, the flag values and rejection text the script emits, the argv builders and the runners. It spells each text out rather than deriving it from the script.
    - `_append_args`, `_clean_args` and `_non_finding_args` take a `pass_kind` that defaults to `"staged"` and pass it as `--pass-kind` after `--round`, through `_append_prefix`. The `"staged"` default is load-bearing for `test_lib_cursor_identity.py` (row 24).
    - `CURRENT_SCHEMA_VERSION`, `PASS_KINDS`, `PASS_KIND_MISSING_MESSAGE`, `PASS_KIND_LISTING`, `pass_kind_unknown_message(value)` and `pass_kind_conflict_notice(round, stored_kind)` hold the expected values and texts once. Items 14 and 16 import them.
    - Items 7, 18, 19 and 20, and item 10's three hooks tests, import from it.
14. `claude/.claude/hooks/tests/test_review_ledger_pass_kind.py`, new. Its `TestReviewLedgerPassKind` covers one subprocess case per branch, each with a seeded session and every other flag valid:
    - Absent, on a finding row and on a CLEAN row: exit 2, no ledger file, and stderr holds the whole missing-value line the Approach gives.
    - `cumulative-pass`: exit 2, no ledger file, and stderr holds the whole unknown-value line for that value.
    - A CLEAN row with `--pass-kind cumulative` lands with `pass_kind` `cumulative` and `schema_version` 8.
    - A `--relog` or carry row stores its own `pass_kind`, not its decision's.
    - A second kind in one round lands and prints the pass-kind notice naming the first kind, and a second row of the same kind prints none (M4).
    - The same class holds parity cases modeled on `TestRoundCapVerdictSkillParity`:
      - `_skill_pass_kind_words` finds Step 0.1's sentence by its case-sensitive opener "Where `<kind>` is" and reads it up to its first period. They keep each backticked token that `re.fullmatch(r"[a-z][a-z-]*", token)` accepts, which drops `/ready-for-review`, `/review-pr` and `git diff --cached`.
      - Exactly four words appear. This count also guards against a skill name leaking in through a looser match.
      - Each word is accepted.
      - The set equals the rejection's `Pass one of:` listing.
      - The set equals the usage synopsis's alternatives, read from the first `--pass-kind` followed by `|`-joined words.
15. `claude/.claude/scripts/tests/_review_ledger_lib_helpers.py`, new. It holds the runners that source `_review-ledger-lib.sh` and call one of its functions, for that library's tests.
16. `claude/.claude/scripts/tests/test_review_ledger_lib_pass_kind.py`, new. Item 13's texts give its expected lines.
    - `TestValidatePassKind`, modeled on `TestValidateRoundCapVerdict`, accepts each of the four values. It rejects `""` with the missing-value line. It rejects `Staged`, ` staged`, `staged `, `review_pr` and `cumulative-pass` with the unknown-value line for each. Every rejection ends with the four-value listing.
    - `TestNotePassKindConflict` covers `_review_ledger_note_pass_kind_conflict`. A stored row of another kind in the same round prints the notice naming the stored kind. The printed kind has each control, format, line-separator or paragraph-separator character replaced by a space, as the lib's `clean` def does. It prints nothing for any of these:
      - A stored row of the same kind.
      - A row outside the round or below schema 8.
      - A stored CONSULT or STOP row of another kind.
      - A CONSULT or STOP append.
      - A missing ledger file.
17. `claude/.claude/scripts/tests/_review_ledger_append_argv.py`, new. `review_ledger_append_argv(*args)` returns the real `review-ledger.sh append code-review` command line with `--pass-kind staged`, for the scripts tests that run the writer.
18. `claude/.claude/hooks/tests/test_lib_append_json_line_locked.py`. It imports `REVIEW_LEDGER_SCRIPT` and `_iter_lib_append_json_line_locked_call_sites` from item 13.
19. `claude/.claude/hooks/tests/test_lib_cursor_identity.py`. It imports `_append_args` from item 13, whose `"staged"` default lets its real `append` land (row 24).
20. `claude/.claude/hooks/tests/test_review_ledger_sweep_archive.py`. It imports `REVIEW_LEDGER_SCRIPT`, `SID`, `_append_args`, `_git` and `_run` from item 13.

Test selection and size ceilings:

21. `claude/.claude/scripts/select-tests.py`. `HOOKS_TESTS_MODULES_IMPORTED_BY_SCRIPTS_TESTS` gains `_review_ledger_helpers.py` (`:342`), and `SCRIPTS_TESTS_IMPORTING_HOOKS_TESTS_MODULES` gains `test_review_ledger_lib_pass_kind.py` (`:418`), so a change to the shared helpers selects the lib's pass-kind tests.
22. `claude/.claude/scripts/tests/test_select_tests.py`. Among its selection cases, it pins that a change to `_review_ledger_helpers.py` selects `test_review_ledger_lib_pass_kind.py` (`:2840-2843`).
23. `code-file-size-exceptions.toml`. Each `split pending` entry below carries its file's line count on this branch as its ceiling:
    - `_review-ledger-lib.sh`: 1476.
    - `review-ledger.sh`: 1002, a new entry.
    - `test_review_ledger_script.py`: 5043.
    - `test_review_ledger_lib.py`: 4235.
    - `test_enforce_marker_script_shape.py`: 4410.
    - `test_require_code_review.py`: 1909.
    - `select-tests.py`: 1494.
    - `test_select_tests.py`: 5263.

Dispatch split: one `code-writer` dispatch carries files 1-23 (M10), with Verification steps 1-4 as its commands. The session then runs `/code-review`, which invokes `/skill-review` for files 3 and 4, before the commit.

Changed lines by file group, from the branch's `git diff --numstat origin/main...HEAD`:

- Files 1 and 2: 84.
- Files 3 and 4: 16.
- Files 5 and 6: 23.
- File 7: 379.
- File 8: 66.
- Files 9-11: 36.
- File 12: 31.
- Files 13-16: 639.
- Files 17-20: 18.
- Files 21-23: 38.

Projected diff: 1330 lines changed (957 added, 373 deleted) across these 26 files, mostly tests, split by group as listed above.

## Verification

1. `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py` passes from the worktree root. For this file set it selects `claude/.claude/hooks/tests`, `claude/.claude/scripts/tests` and `claude-skills/skills/tests` (row 29). The run includes these tests:
   - The new `TestReviewLedgerPassKind` (`test_review_ledger_pass_kind.py`), `TestValidatePassKind` and `TestNotePassKindConflict` (`test_review_ledger_lib_pass_kind.py`), and `TestReviewLedgerPassKindLiteral`. The first two files import the shared `_review_ledger_helpers.py`, and the lib file also imports `_review_ledger_lib_helpers.py`.
   - `TestRoundCapVerdictSkillParity`, whose noise-row case guards the field position (M5).
   - `TestReviewLedgerSkillFlagParity`, which pins `--pass-kind` in the usage text and the template spans as sets.
   - The `_DEDUP_KEY_CHANGES` cases in `TestReviewLedgerDedupKey` and `TestReviewLedgerRefRetry`. They show a ref-less row with another `pass_kind` landing a second row, and a `--ref` retry with another `pass_kind` rejected as no longer live (M4).
   - The two old-schema cells: a schema-7 row without `pass_kind` that an append does not dedup against, and a retry rejected against a retirer without `pass_kind` (M4).
   - `TestCheckNotRetired`, whose `_RETIRER_KEY_FIELD_CHANGES` case covers `pass_kind` at the lib layer.
   - `test_review_ledger_wiring.py`, `test_code_review_challenge_and_round_cap.py` and `test_lib_cursor_identity.py`.
2. `scripts/venv-run.sh ruff check claude/.claude/ claude-skills/ plugins/ evals/` reports nothing.
3. `scripts/list-shell-files.sh | xargs -0 scripts/venv-run.sh shellcheck` reports nothing.
4. Before the commit, `git diff --numstat HEAD -- claude-skills/skills/code-review/SKILL.md claude-skills/skills/ready-for-review/SKILL.md` shows equal added and deleted counts on each output line (rows 3 and 7). `check-skill-length.sh` enforces the caps again at commit.
5. `/code-review`, and `/skill-review` for both SKILL.md files (hook-enforced, `.claude/rules/review-pipeline-dispatch.md`), run before the commit.

## Out of scope

- A fix-shape field (row 6).
- Any report or reader that consumes `pass_kind` beyond `append`'s own pass-kind notice, including `render`, `show --trend`, `transcript-analysis.py author-outcome` and the defect-class replay (row 6).
- Which round labels a pair in a count split by pass kind. Under M14 a pair's tally counts under round N+1's kind. A staged fix round follows a dirty cumulative pass. The cumulative stratum of that count is therefore empty by construction. The plan's reviewers traced this from the skill text and did not run it on a ledger file. A count labelled by round N's kind is a new report (row 6).
- A read-back for a pass kind lost to compaction before the round's first append. `code-review/SKILL.md:25` reads the round number back from `show`, but no row of the round has landed yet to carry its kind. Such a session re-derives the kind from the invocation's args and subject, as Step 0.1 asks. A read-back would need a stored per-round state this plan does not add.
- Rewording Step 0.1's "exactly `git diff --cached`" to name the base-relative staged diff of an in-progress merge, rebase, cherry-pick or revert. `:50` uses the same words for the same rounds, and M2 states that those rounds are `staged`.
- Which rows make a round clean in the clean-cumulative-re-pass count. `ready-for-review/SKILL.md:93` counts a DEFER as resolved, while a CLEAN row means zero findings, so the report that reads the field picks one (row 6).
- Backfilling or rewriting rows written before schema 8 (G1). M14 counts them under their round's kind, or as unknown.
- Barring Step 0.1's short-circuit in `/ready-for-review` step 3's invocation, as `review-pr/SKILL.md:86` bars it in a `/review-pr` pass. It does not fire there in the documented flow, and its row says `staged` either way (M13, row 36).
- A way to correct a landed `--ref` row's pass kind. M4 makes it final, and the docs bullet says so.
- A test that the hint's value meanings match Step 0.1's word for word. The parity tests pin the value set only (M11).
- The challenge pilot's `challenge:<outcome>:<scope>` tag (`code-review/SKILL.md:437-445`). Its record says it exists because the ledger lacked this field (`architect-disposition-challenge-pilot.md:94`). Dropping or re-deriving it would change that pilot's pre-registered strata (`:98-103`), so the call belongs to the pilot's owner.
- Rewording `code-review/SKILL.md:244`'s example tag that calls a default-branch commit a "cumulative diff". Step 0.1's sentence names a default-branch commit as `staged` inline, so the tag does not decide the value (M2).
- Editing the dated and decision records of rows 26 and 27 (M9).
- Checking the declared value against the round's subject, for example against `/review-pr`'s provenance file. The value is a declaration, as a lane is (`docs/scripts.md:188`).
- Settling whether a `/review-pr` pass appends ledger rows (row 14).
- Splitting `test_review_ledger_script.py`, already past the 1,000-line limit that `docs/design-decisions/code-file-line-limit.md` sets and that nothing yet enforces.
