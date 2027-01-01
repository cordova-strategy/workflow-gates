# Sparse-findings sweep report: state the question, the answer and what the evidence fields mean

## Context

Goal: add to the merged sparse-findings sweep report a plain statement of the question the sweeps answer and the answer, and a field guide for the evidence rows.

Ask: "approved, but it's not clear what the conclusion is, and I think the report and maybe the evidence needs more context." (carried from a handoff)

Why now: the report merged in #1868, and the reviewer's non-blocking comment on that PR says its conclusion is unclear. `docs/reports/2026-12-31-sparse-findings-sweep/findings.md` lists what the sweeps found, but never states the question they were run to answer, and it does not say what the fields in the evidence files mean.

Intended outcome: a reader can tell from "In plain terms" what was asked and what the answer is, and can read an evidence row from the "Evidence" section. No figure, finding or table in the report changes.

Part of GH-1114.

## Approach

Add two passages to the merged report and change nothing that is already in it. The first is a conclusion bullet in "In plain terms" that states the question and the answer. The second is a field guide at the end of "Evidence".

`report:N` below means line N of `docs/reports/2026-12-31-sparse-findings-sweep/findings.md` as merged.

Alternatives set aside:
- **Put the conclusion above the section's first paragraph.** It needs the terms false-adopt cell, power cell and floor-1 control, which the section defines just before the findings list (report:5-11).
- **Fold the answer into the "What the sweeps found" bullet.** That edits a recorded finding, which `docs/reports/README.md:8-14` bars and row 13's exception does not cover.
- **Use the dated `## Status` section the README already allows.** It records which findings have since been closed, and this is neither a closure nor a later event.
- **Add an `evidence/README.md`.** The report's "Evidence" section already describes those files, so a second file would split one subject.
- **Mark the passages as added later.** They describe the same run at the same pin, so nothing in them postdates the report. The PR description states the exception instead.
- **Change the README's rule to allow clarifying additions.** One case does not need a standing rule.

### Assumption ledger

**Root:** The merged report never states the question its sweeps were run to answer, never gives the answer as a conclusion, and leaves several evidence fields unexplained. So a reader can follow the findings and still not know what they conclude (Context).

**Givens:**
- G1. The repository is public, so the added text falls under the repository `CLAUDE.md`'s "Redact private-project-identifying content". Reason: that rule lies outside this plan.

**Mechanisms:**
- **M1. The conclusion bullet.** It is the first item under "What the sweeps show:", before "What the sweeps found", with a bold label like its siblings.
  - It says:
    - the question: how many fixtures with findings the precision sign-flip rule needs, asked so the engineer can decide how many defects to curate;
    - the answer: the sweeps give no such number, because no fixture count run, up to 126, reaches a power of 0.8 in any of the three sweeps, the floor-1 control included;
    - that 0.8 is the power `n_min` is built for, with a pointer to the section "`n_min` and the verdict floor";
    - that false-adopt rates sit modestly above alpha in most cells of every sweep;
    - that all of this is at k = 1 under `calibrate`'s invented settings, so it is not a test of `n_min`, although 126 is also `n_min`'s value at K = 10 (row 6);
    - that how the verdict floor should relate to `n_min` is still the engineer's open decision.
  - It leaves the rates to the "What the sweeps found" bullet. Every figure it does use already appears in the report.
  - It calls 126 a count of fixtures run, never of fixtures with findings (row 5).
  - It makes none of these claims:
    - that most fixtures carry no finding. The share is about 4% at the default volume and about 25% at a quarter of it (report:68-69);
    - that the rule rarely detects a real gain. A power cell's two arms are truly equal, and the 5 points are a drop (report:11);
    - that sparsity causes the false-adopt excess. The control shows it too, and the report calls the cause undetermined (report:17-18);
    - that a particular larger count would be enough, or that the rule is or is not fit to gate `analyze`.

  anchors: root, row3, row4, row5, row6, row13
- **M2. The field guide.** It goes after the last line of "Evidence" (report:231) as a list with one item per field. It cites `summarize_cell` at `evals/review_bench/calibrate.py:540-583`, and names `precision_fixture_terms` in `evals/review_bench/analysis.py` without line numbers (row 9).
  - It explains the fields the report does not explain elsewhere:
    - `k`: how many times each arm runs on each defect. In `calibrate`'s precision draws it scales how many findings a fixture is expected to get, which the "What k = 1 stands for" bullet describes (report:73).
    - `replicates`: how many simulated campaigns the row's rates are taken over.
    - `true_difference` and `delta`: `true_difference` is the new arm's true precision minus the baseline's. A row at -0.05 is a false-adopt cell and a row at 0.0 is a power cell. `delta` is the margin, so a false-adopt row sits at minus `delta`.
    - `harm`: how the true difference is spread over the fixtures `acted_fixtures` counts. `normal`, the only value run, gives each of them the same shift, plus noise of its own.
    - `flips` and `sign_flip_path`: an `exact` replicate works out its p-value from every sign pattern of its kept fixtures and does not use `flips`. A `monte-carlo` replicate keeps too many fixtures for that, so it draws `flips` random sign patterns instead. A `mixed` row holds replicates of both kinds. The item does not say "cap", which the report uses only in "over-cap share", and does not give the count of 20 where the path switches, because 20 is also the verdict floor (report:183).
    - `alphas`: one entry per one-sided alpha. `sign_flip_adopt_rate` is the rate the report's tables give. `t_interval_adopt_rate` is the same kind of rate for the fixture t-interval, which the report does not discuss.
    - `finding_floor` and `finding_volume_scale`: a row omits each one at its default, 1 and 1.0. So sweep (b)'s rows carry neither, and sweep (a)'s carry only the floor.
    - `undefined_replicates`: replicates where the statistic cannot be computed, because fewer than two fixtures carry a finding or one arm carries none at all (row 8). They adopt nothing.
    - `replicates_by_kept_fixtures`: each key is a kept-fixture count and each value is how many defined replicates kept that many. Only floor-0 rows carry it. Its values plus `undefined_replicates` add up to `replicates`.
    - `acted_fixtures` and `over_cap_share`: how many fixtures, and what share of them, can have a new-arm rate that differs from the baseline's. The share is 1.0 in every row, so `acted_fixtures` equals `fixtures`. The item does not say "the rule acts on" (row 10).
    - `cells_planned`: how many cells the row's invocation planned, which equals the row count of its file.
  - For the remaining fields it points to the sections that already cover them: "In plain terms" for `metric`, "What ran" for `seed`, "How to read the tables" for `fixtures`, and "Header lines" for `python_version`.
  - It carries no `python_version` value, timing, worker count, host, OS or absolute path. It does not repeat the six commands, the file-to-sweep mapping or the statement that the files are committed as written.

  anchors: root, row7, row8, row9, row10, row13, row14

**Rows:**
1. `docs/reports/README.md:3-14` says a report is left unedited after it lands. It permits a dated `## Status` section, and marking an instruction superseded in place. Neither covers M1 or M2, so this change needs an exception. [verified: read]
2. The engineer allowed that exception: "Yes it may add to the merged report", carried from a handoff. [unverified: carried from a handoff, not said in this session] The handoff describes it as a one-time exception for additions only, with no figure, finding or table changed. That description is the handoff's wording, not the engineer's. [unverified: the handoff's account] This plan keeps to those limits. — superseded by row13: the unverified status of the permission and its limits
3. The question M1 states comes from the Goal line of the merged plan `.claude/plans/sparse-findings-sweep-report.md:5`. No line of the report states it. [verified: read of both]
4. The findings M1 summarizes hold in the report's tables. [verified: recounted from report:91-158 this session]
   - The highest power in each sweep is at 126 fixtures and alpha 0.025: 0.396 in (a), 0.453 in (b) and 0.113 in (c).
   - 13 of (a)'s 16 false-adopt cells, 12 of (b)'s and 10 of (c)'s exceed their alpha.
5. A table row's fixture count is the number drawn, not the number that carry a finding (report:63). At 126 fixtures the mean kept count is about 121 in (a) and 94.4 in (c). [verified: read of report:98, :110, :146 and :158]
6. No sweep row estimates power at `n_min`. `calibrate` draws from its own settings, not from the planning variance, and a 126-fixture row at k = 1 does not model a K = 10 campaign (report:73, :181). `n_min` at K = 1 is 974 (report:179). [verified: read] A bullet that puts 126, 0.8 and `n_min` together without saying so would read as `n_min` failing its own target.
7. M2's field meanings match `summarize_cell` (`calibrate.py:540-583`), which is unchanged since the report's pin `d5d3ffd139ba`. [verified: read, and `git diff --stat` against the pin lists no change to `calibrate.py`] In all six files every row has `acted_fixtures` equal to `fixtures` and `cells_planned` equal to its file's row count. In the four floor-0 files the histogram plus `undefined_replicates` adds up to `replicates`. [verified: a jq query over the six files this session] — superseded by row14: `summarize_cell` as the source of every M2 field's meaning
8. An undefined replicate is not only one with no kept fixture. `precision_fixture_terms` returns None when fewer than two fixtures carry a finding, or when either arm has no finding at all (`analysis.py:617-618`, `:633-634`). [verified: read] The evidence agrees: sweep (c)'s 6-fixture false-adopt row has 72 undefined replicates of 4,000, and at about 25% finding-free fixtures only about 1 in 4,000 replicates would have no finding in any of 6. [verified: read of `floor0-scale0.25-r4000.json:12`, and arithmetic]
9. `analysis.py` has changed since the pin, so a line number there differs between the pin and the current tree. `precision_fixture_terms` itself has not changed. [verified: `git diff` of the file against the pin]
10. In the report, "the rule" is the precision sign-flip rule (report:11, :73). In `calibrate`, the rule that "acts on" a fixture is the new arm's behavior: past `acted_fixtures`, the new arm keeps the baseline's rate (`calibrate.py:318-319`, `evals/run_review_bench.py:2357-2359`). [verified: read] So `calibrate`'s phrase, copied into the report, would say the sign-flip rule acts on fixtures.
11. The earlier report branch's uncommitted check script, `evals/review_bench/.local/sparse-findings-sweep/check_report.py` in that branch's worktree, takes a report path and reads the evidence from its own worktree. Neither added passage touches a line or block it checks. [verified: read of the script; both worktrees hold identical report directories by `diff -rq`] It has not been run on this branch. [unverified]
12. Answering the reviewer's comment on #1868, quoted on the `Ask:` line, is this follow-up's goal. [engineer-verified: "Yes, that's the goal"] anchors: root
13. This follow-up adds two passages to the merged report, a conclusion bullet and a guide to the evidence fields, and changes no existing line, figure or table. [engineer-verified: "Yes, additions only"] anchors: root
14. `summarize_cell` copies `k`, `replicates`, `delta`, `harm` and `flips` from the config without saying what they mean, and the report gives only the values of `harm`, `flips` and `sign_flip_path` (report:47, :66). Their meanings come from these sources, none changed since the pin. [verified: read, and `git diff` of the three files against the pin]
    - All five settings: the `calibrate` help strings (`evals/run_review_bench.py:2345-2381`).
    - `k`: `calibrate.py:324`.
    - `delta`: `calibrate.py:280`.
    - `harm`: `calibrate.py:206-212`. The help string's "shifts every acted fixture alike" leaves out the per-fixture noise added there, so M2 names it.
    - `flips` and `sign_flip_path`: `calibrate.py:85-87` and `:430-436`, and `sign_flip_p_value` in `analysis.py`.

## Critical files

- `docs/reports/2026-12-31-sparse-findings-sweep/findings.md`: M1 and M2. Reuse the report's own defined terms, its bullet form with a bold label, and its `file:line` citation form.
- This plan file.

Dispatch split: one `code-writer` dispatch writes both passages and runs Verification steps 2 and 3. It is not split, because both are in one file and share its terms.

The PR description says that this change adds to a merged report as an exception to `docs/reports/README.md`, and that no existing line changed.

Projected diff: about 24 added lines, within 12 to 30, and no deletions.

## Verification

1. Additions only. After the commit:
   - `git diff --numstat origin/main...HEAD` lists `findings.md` and this plan file and nothing else.
   - In that output the second column, deletions, is 0 for `findings.md`.
   - `git diff origin/main...HEAD -- docs/reports/2026-12-31-sparse-findings-sweep/findings.md` shows two added passages, at the places M1 and M2 name.
2. On the final text, run the check script from this worktree's root: `scripts/venv-run.sh python3 <earlier report worktree>/evals/review_bench/.local/sparse-findings-sweep/check_report.py docs/reports/2026-12-31-sparse-findings-sweep/findings.md`. It passes when:
   - the script's last line is `PASS`;
   - each number it lists from an added line traces to an existing report line or to an evidence field.

   If that worktree is gone, trace the added numbers by reading, and leave it to step 1 to show that no table line changed.
3. By hand, against the final text:
   - M1's bullet says each thing M1 lists, and makes none of the claims M1 bars.
   - Each M2 item matches `summarize_cell`, the items for the fields row 14 names match that row's sources, and the `undefined_replicates` item matches `precision_fixture_terms`.
   - Every key that `jq -r '[.[] | keys[]] | unique[]' docs/reports/2026-12-31-sparse-findings-sweep/evidence/floor0-scale0.25-r4000.json` prints is explained in the guide or in a section the guide points to. Giving only a field's value does not explain it. That sweep's rows carry every key that any row carries.
   - The added text holds nothing that M2 or G1 excludes.
4. `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py` passes.

## Out of scope

- **Any change to an existing line of the report, its figures, its tables or its evidence files.** That includes three prose observations already left as they are on #1868. Row 13's exception covers additions only.
- **Correcting the report's citation for `GATING_RULE`.** Report line 209 cites `analysis.py:226-233`, its place in the current tree, while at the pin it is at 222-229. Fixing it changes an existing line.
- **Any code change**, including to `calibrate`, `summarize_cell` or `analyze`.
- **New sweeps, redaction scans or controls.** The passages summarize figures the report already carries.
- **Deciding how the verdict floor relates to `n_min`**, or whether the rule is fit to gate `analyze`. Both are the engineer's.
- **Changing `docs/reports/README.md`**, neither its edit rule nor this report's index row.
