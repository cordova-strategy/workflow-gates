# Route the contradiction route's settled-site stop through the architect first (PR 1a)

## Context

Goal: cut the in-the-weeds questions `/code-review` sends to the engineer, with no drop in decision quality, by sending the contradiction route's settled-site and twice-rewritten-site findings to the existing `plan-architect` contradiction consult before the human.

Ask: "if I can have fewer questions to me with no drop in quality/decision making that's a net improvement." (carried from a handoff); "too many in-the-weeds questions are coming to me" (carried from a handoff); "If I need to carefully review every question that gets raised to me in every PR that's not sustainable for me" (carried from a handoff); "You may continue with PR1A branch and plan."

Why now: `claude-skills/skills/code-review/SKILL.md` § "Finding disposition", region `code-review-contradiction-route`, sends a finding against a site an earlier verdict already settled, or that two earlier rounds' fixes already rewrote, straight to the human with no consult. `docs/design-decisions/ready-for-review-fix-loop-convergence.md` § "The contradiction route" records that this branch bounds A→B→C drift at one site under a different rule each time, so the change must keep that bound or replace it.

This is PR 1a of a sequence. The session's own design, not the engineer's words:
- PR 1b adds per-question stop logging: a ledger row per blocking stop, with its trigger class and whether the answer matched the recommended option.
- PR 2 resolves unbarred challenge disputes without the human and retires the challenge pilot.
- PR 3 adds `narrow`.
- PR 4 recalibrates the plan-size threshold.

The 1a/1b split is the session's proposal (row19, row20).

PR 0 removed the fix-plan pilot region, so no edit here touches it. **Out of scope** lists what else this PR leaves out.

An earlier untracked draft of this plan, written before PR 0 merged and bundling 1b, was replaced. Its provenance is unconfirmed. Its design ideas are re-verified against current `origin/main`, not carried.

## Approach

A finding at a settled or twice-rewritten site joins the round's existing `plan-architect` contradiction consult, with the site's history, instead of going straight to the engineer, except for the three kinds M2 lists. The consult may never approve a fix that undoes an earlier keep, breaks the rule an earlier fix applied, or changes text the engineer chose to keep.

**M1. Settled and twice-rewritten sites take the consult — anchors: root, row1, row3, row7, row21, row26.** In `claude-skills/skills/code-review/SKILL.md:388`, three passages change:
- "A finding against a site an earlier verdict already settled, or that two earlier rounds' fixes already rewrote, goes straight to the human as a blocking stop-and-ask, with no consult, unless it carries as below." becomes: "A finding against a site an earlier verdict already settled, or whose site count below is two or more, also takes this consult unless it carries as below, and the prompt adds the earlier decision's words, date and round, the history file below by path, the ids of the site's earlier rows, and the site count. Three kinds of such finding go straight to the human instead, as a blocking stop-and-ask with no consult: an invariant-class finding, a same-failure-mode repeat at a live engineer SETTLED that does not carry, and a finding at a site whose count is three or more or unknown."
- "Count those rewrites from the ledger, never from recall:" becomes "Count from the ledger, never from recall:".
- "and count the earlier rounds holding an ADDRESS row on that path whose `finding` and `rationale` concern this block." becomes "and the site count is the number of earlier rounds holding an ADDRESS row, or a SETTLED row `plan-architect` decided, on that path whose `finding` and `rationale` concern this block."

Entry at a count of two or more matches today's twice-rewritten branch exactly. A site at two or more that fewer than two earlier rounds' fixes rewrote holds a consult keep, so an earlier verdict already settled it (row26).
- The history file goes by path, as `CLAUDE.md`'s Agent Briefing asks for any file the agent can read.
- The `Fix route:` wording, the one consult per round, the three verdicts and the no-verdict stop stay as they are.
- A `plan-architect` SETTLED never carries (row3), so today every repeat at a consult-settled site stops for the engineer. Under this change each such repeat outside M2's three kinds takes the consult.
- The count's old name follows (row11):
  - `docs/scripts.md:171`'s "its two-rewrites count" becomes "its contradiction-route site count".
  - `claude/.claude/hooks/tests/test_review_ledger_script.py:382`'s "two-rewrites count" becomes "site count".
  - `test_review_ledger_script.py:2864`'s "the rewrite count" becomes "the contradiction route's site count".

**M2. What still goes straight to the engineer — anchors: row3, row4, row6, row8, row23.** Three kinds of finding at a settled or twice-rewritten site still go straight to the engineer, with no consult:
- *An invariant-class finding.* It stays with the engineer by the session's design (row23), for three reasons:
  - The enforcement-invariant rule leaves only ADDRESS or the engineer's stop, and asks the engineer again on every re-raise (row6).
  - Keep is barred for it, so the consult could only apply a fix or stop.
  - At a site earlier rounds already settled or rewrote, an applied fix that touches a gate's guarantee is the costliest wrong call on this route.

  A first-time contradiction consult may still apply such a fix, as today.
- *A same-failure-mode repeat at a live engineer SETTLED that does not carry.* The region already stops for it. A consult answer would put an architect's judgment in place of the engineer's own reservation. Such a repeat fails to carry only when one of these holds (row3, row4):
  - the engineer limited the keep;
  - the engineer declined carries or asked to be asked again;
  - the decision is invariant-class;
  - the block changed since.
- *A site whose count is three or more, or unknown.* This is M3's ceiling. An unknown count cannot be tested against it, so it fails toward the engineer, as an uncertain match does today (row8).

The consult-outcome stops stay as they are, and M4 adds one:
- *cannot choose*, kept with the engineer by the session's design (row23);
- a consult failure or a return with no explicit per-finding verdict, kept by the session's design (row23);
- the orchestrator's disagreement with the return (row7);
- an apply at a site holding a live engineer SETTLED, which M4 adds.

The count text in `:388` follows:
- "A row the recorded text cannot place in or out of this block makes the match uncertain, so that error is over-firing, which stops for the engineer." becomes "A row the recorded text cannot place in or out of this block counts its round toward the site count, so that error over-fires: toward the consult at two, and toward the human at three."
- "It counts zero only when no earlier round of this session logged a row, and is uncertain otherwise. A non-zero exit makes the match uncertain." becomes "It counts zero only when no earlier round of this session logged a row. Otherwise, and after a non-zero exit, the count is unknown."
- "That stop names its trigger — a script rejection (relay its reason), a different failure mode, an uncertain match, or an invariant-class finding — and quotes the earlier decision's words, date and round." becomes "That stop names its trigger — an invariant-class finding, the engineer's own decision (relay any script rejection), the site count, or an unknown count (relay any script error) — and quotes the earlier decision's words, date and round." A different failure mode at a settled site now takes the consult, so it leaves the list.

In `:394`, "A repeat that does not carry takes the stop at a SETTLED site and a fresh disposition against the closed list at a DEFER site." becomes "A repeat that does not carry is routed as above at a SETTLED site, and takes a fresh disposition against the closed list at a DEFER site."

**M3. Drift and consult rounds stay bounded — anchors: root, row2, row9, row22, row26, row27, row28.** Two rules replace the bound the no-consult branch gave:
- *No reversal.* After the judgment-standard sentence in `:388`, add: "At a settled or twice-rewritten site, a fix that would make a change an earlier keep there declined, or break the rule an earlier fix there applied, is never applied: such a finding is *keep current text* when the standard above keeps the text, and *cannot choose* otherwise." A→B→C drift is a run of findings that each win under a different rule, where a later fix breaks the rule an earlier fix applied. Every such conflict now reaches the engineer as *cannot choose*. A fix that reverses no keep and breaks no earlier rule is convergence, not drift, so the consult may approve it.
- *A site ceiling.* The consult decides a finding at a site whose count is below three, and a finding at three or more reaches the engineer (M2). The site count adds one for each earlier round that applied a fix or took a consult keep at the site, however many findings that round decided there (M1). The ceiling therefore bounds the number of such rounds at the site (the run-level bound below). A re-keep's `--ref` retires the earlier keep, whose round still counts (row26). A keep changes no text and adds no drift. A keep's round counts anyway, because each consult restarts the round-cap gate's count (G3). Left uncounted, keeps would let one site restart that count in every round.

Beyond these two rules, `plan-architect` applies its design principles in every mode, and they report a compounding-patch foundation as an open decision. A return without an explicit verdict already stops for the engineer (row9). The site history in the prompt is what lets the consult see that pattern.

The run-level bound: rounds that restart the round-cap gate's count through this route with no engineer stop number at most three per site in the PR. Today they number one where the earlier fix is counted and two where it is not (row27).
- *The tight figure.* It is three minus the site's count when its first finding reaches the consult. A contradiction finding needs an earlier round's fix at the site (row27). Where that fix is counted, because its ADDRESS row names the site's path, the bound is at most two. Three holds wherever the site's path holds no counted row when its first finding reaches the consult, settled or not.
- *Derivation.* A round restarts the count through this route only by running a contradiction consult. When that consult sends no finding to the engineer, its round adds one to the site count of every site where it decided a finding. A site at three sends every later finding to the engineer.
- *Precedent.* `round-cap-consult-rearm.md:129` accepts that residual for a narrow consult, which still receives the series and the history (row28). This change keeps its shape. It raises the per-site constant to three, the smallest ceiling that lets the route run at a twice-rewritten site (row22), from today's one where the earlier fix is counted and two where it is not (row27).

A grind spread across many sites stays an accepted residual (**Out of scope**).

Set aside for the run-level bound:
- *The foundation question in the settled-site consult.* A re-plan verdict ends the round before any reviewer spawns (`code-review/SKILL.md` § "Round-cap architect consult"), and a contradiction consult runs after the round's reviewers, so the region would carry a second variant of that routing. A foundation concern already reaches the engineer without it, as an open decision in a return with no explicit verdict (row9).
- *A branch-level count of settled-site consults that forces a stop.* No row tells a settled-site consult from a first-time one. Counting them needs a new value in the library's closed `CONSULT` verdict set (`_review-ledger-lib.sh:23`), a step in the region that logs it, and a second counter beside the gate's own.
- *Not restarting the gate's count on a narrow consult.* The gate's recorder restarts the count on every `plan-architect` dispatch whose first line is neither `MODE=plan-sections` nor `MODE=challenge` (`log-reviewer-round.sh:119-138`). `plan-architect.md` reads any other first line as a consult. Exempting this consult needs a third first-line value in the agent, the recorder and the `review-trace` classifier (`review_trace.py:755-757`), and it changes the counter `round-cap-consult-rearm.md` owns (G3).

Lighter primitives checked for drift at one site:
- *Site history in the prompt alone*, the alternative the dispatch named. The judgment standard lets a finding win whenever the current text has the defect it names under a stated rule (row2). History informs that judgment without constraining it, so a consult that sees A→B under one rule still approves C under a second rule even when C breaks the first. History alone also hands the engineer's reserved questions to the consult (M2) and puts no limit on churn that breaks no rule.
- *The round-cap gate as the only bound.* Every contradiction consult restarts its count (G3), so more contradiction consults delay its foundation check rather than bring it forward.
- *Moving only settled sites and keeping the twice-rewritten branch with the engineer.* It keeps the old bound, but every third finding at a twice-rewritten site would still reach the engineer, and the Context's goal names both branches. The ceiling bounds the same churn one fix later.

**M4. Text the engineer chose to keep — anchors: row4, row5, row17, row18.** In `:391`, "*Apply this round's fix* is an ordinary ADDRESS row on the `code-writer` route." becomes "*Apply this round's fix* is an ordinary ADDRESS row on the `code-writer` route, except at a site holding a live engineer SETTLED, where it is a blocking stop-and-ask that relays the consult's argument beside the engineer's quote." A *keep current text* verdict at such a site resolves the finding, because it leaves the engineer's text and decision as they are. It is logged as a consult keep with no `--ref` to the engineer's row, and the ledger would reject one anyway (row5). The engineer's decision therefore stays live.

Set aside:
- *Excluding engineer-decided sites from the consult.* Every different-failure-mode finding there would still reach the engineer, including the ones the consult dismisses, which is the in-the-weeds traffic the Ask names (row18).
- *Letting the consult apply a fix there.* It would change text the engineer chose to keep on an architect's word alone. The stop instead brings the engineer a question the consult has already argued, which is cheaper to review (row18).

**M5. Logging that follows — anchors: row3, row5, row13, row26.**
- In `:390`, "with the verdict in `--rationale` and a range-form `--source` naming the whole block," becomes "with the verdict in `--rationale`, a range-form `--source` naming the whole block, and `--ref <id>` to any live earlier `plan-architect` decision on the same failure mode,". Today a repeat at a consult-settled site goes to the engineer, so no site holds consult keeps from two rounds. The engineer's keep already takes `--ref` (`:394`). Without it, a re-keep leaves two live rows for one decision in the PR block. The ledger already accepts a consult SETTLED superseding a live consult decision (row5), and the retired keep still counts toward the site count (row26).
- In `claude/.claude/scripts/_review-ledger-lib.sh`, two carry rejections change (row13):
  - `:849`'s rejection for a `plan-architect` decision gains a closing "; send the finding to the contradiction route". Today it names no route.
  - `:853`'s "; take the settled-site stop" becomes "; ask the engineer". It named the stop every settled-site finding took. This repeat now takes one of M2's direct stops, which ask the engineer.

**M6. The disposition-challenge region stays as it is — anchors: row10, row30.** `:418` orders the challenge after "the contradiction route's carries and settled-site stops". M2's direct stops are stops at a settled or twice-rewritten site, so the sentence still holds. A finding that now takes the consult sits on the contradiction route. The challenge skips a row on that route (row10). It also skips the human-decided row today's stop produces (row10). The challenge's candidate rows therefore do not change. Every `SKILL.md` edit sits in lines 388 to 394, above the DEFER rules' lead at `:396`, so no span the challenge pilot's fixture set checks changes (row30). No recorded disable applies, whatever the pilot key reads on any account.

Set aside: rewording `:418` to name the new stops. It changes the fixture set's first span for wording alone, which makes this PR a recorded disable wherever the key is on. The key resolves per account, so no one session can read its state for every account.

**M7. Records and changelog — anchors: row11, row15, row28.**
- A new decision file, `docs/design-decisions/settled-site-findings-take-the-contradiction-consult.md`, holds an H1, a blank line and the italic date line. It then records:
  - the decision, citing `code-review/SKILL.md` § "Finding disposition" for the rule rather than restating it;
  - why each direct stop stays (M2);
  - how drift stays bounded, why a round holding a consult keep counts toward the ceiling, and why the ceiling is three (M3);
  - the bound on rounds that restart the round-cap gate's count through this route, citing `round-cap-consult-rearm.md` for the counter and its narrow-consult residual (M3);
  - why site history alone was not enough, and the other alternatives set aside (M3, M4);
  - the accepted residuals listed under **Out of scope**.

  It uses no term defined only in this plan or its PR. It calls the new rules text-pinned and unmeasured, never bounded by tests.
- `docs/design-decisions/ready-for-review-fix-loop-convergence.md` gets one note directly under its italic date line, above the 2026-11-11 note, followed by a blank line: "**Superseded in part by [settled-site-findings-take-the-contradiction-consult.md](settled-site-findings-take-the-contradiction-consult.md) (<date>):** a finding at a settled or twice-rewritten site now takes the contradiction consult before the human. The last sentence of the first paragraph of "The contradiction route", the first contradiction-route bullet under "How often the new stops interrupt a run", and that section's sentences from "The site stop has no non-convergence precondition" through "still stops at that site" no longer hold." Its body stays. `:107` needs no clause, because the 2026-10-29 note already retired the section it sits in (row11).
- Both `<date>` values, the note's and the new file's italic line, are the ISO date the dispatch writes them.
- `CHANGELOG.md` gets an `[Unreleased]` → `### Changed` entry led by "**`/code-review` sends a finding at a settled or twice-rewritten site to the contradiction consult before the engineer.**" Its sub-bullets cover:
  - M2's direct stops;
  - M3's no-reversal rule and site-count ceiling;
  - M4's apply stop;
  - M5's re-keep `--ref`;
  - the two reworded carry rejections.

  It ends "The change is live on `git pull`. Reverting this change is the off switch, and ledger rows written under it need no migration.", following the precedent at `CHANGELOG.md:229`. The no-migration claim is Verification 5's revert-unit argument.
- These records stay as they are (row11):
  - `architect-disposition-challenge-pilot.md:399` quotes `:418`, which stays (M6).
  - `round-cap-consult-rearm.md:129` still holds, because a narrow consult still restarts the count without the foundation question.
  - `branch-scoped-review-ledger.md`.

**M8. Size budgets — anchors: root.** An edit that would cross a cap stops and reports instead of trimming other text. Each file's budget:
- `code-review/SKILL.md`: every edit stays inside lines 388, 390, 391 and 394, so the file stays at 538 lines under its 550-line cap (G2).
- `_review-ledger-lib.sh`: the edits stay inside lines 849 and 853, so it stays at its 1,359-line ceiling (G4).
- `test_review_ledger_script.py`: the two docstring edits stay on their lines, and the new `show --out` control grows the file. Its exact ceiling in `code-file-size-exceptions.toml` (`:217`) takes the file's line count after the last edit to it (G4).
- `test_review_ledger_lib.py`: it grows, so its exact ceiling (`:348`) takes the file's line count after the last edit to it (G4).

Staying line-neutral in `SKILL.md` is deliberate, because the 12 lines left under its cap are shared with other changes. It never licenses flattening a list into a run-on (`.claude/rules/skill-and-agent-self-review.md`).

**M9. One `code-writer` dispatch — anchors: row12.** The new region wording, its exact-equality pin, the ledger messages and the records must agree word for word. A split would restate that wording in every prompt.

**M10. Landing before stop logging — anchors: row1, row20, row29, row31.** This plan keeps the session's order, this PR before PR 1b's stop log (row20).
- *The ground that selects it.* PR 1b classes each blocking stop by trigger (row31). For this route's stops, those triggers are the ones `:388`'s stop names, which M2 rewrites. Landing PR 1b first would define its classes against the old list and change them again here.
- *The cost, an accepted choice.* A stop log landed first would record today's settled-site stops, their trigger classes and the engineer's answers, a per-stop baseline this order gives up (row1). Today the ledger holds only the engineer's keeps at those stops, as engineer SETTLED rows (`:394`).

PR 1b would not measure this PR's quality in either order. The quality the Ask asks to hold here is whether a moved finding is decided as the engineer would decide it. A moved finding no longer stops, so no stop log records it (row31).

The observable for that quality, by verdict:
- *Keep.* Each live consult keep is a SETTLED decision in the PR-body block, listed with `plan-architect` under "Decided by" (row29). `render` writes that block only once a PR is open (`code-review/SKILL.md:464-466`). Only a human merges (G6), so the block sits in the PR the engineer merges, but nothing schedules a read of it. An engineer overturn of a keep shows in `review-ledger.sh show` as a reopen, `ADDRESS --ref <id> --relog` naming a `plan-architect` row, when the session logs the engineer's answer that way (`:394`).
- *Apply.* A consult-applied fix is diff-only. It is an ordinary ADDRESS row. The library rejects `--decided-by` on one (`_review-ledger-lib.sh:154`). `render` persists no ADDRESS row (`code-review/SKILL.md:462`). Only the session's round report names its `plan-architect — consult` fix route (`:388`), so no record that outlives the session tells it from any other fix. Only the text of M3's no-reversal rule and ceiling constrains an apply.
- *Cost.* `transcript-analysis.py review-trace --this-repo` counts `architect-consult` dispatches per branch (`review_trace.py:755-757, :855`; `round-cap-consult-rearm.md:33`), and transcripts from before this change give a baseline. No figure from it enters a public artifact (G1).

The revert trigger is an engineer overturn of a consult keep at a settled or twice-rewritten site, logged as above. Each one is the engineer's choice between reverting under the unit Verification 5 names and keeping the route. An overturned consult apply has no record to fire on (**Out of scope**).

Set aside:
- *A config key that turns the route off*, as `architect_disposition_challenge_pilot` turns its rule off. It adds a `config-keys.psv` row under hook review and a `config-get.sh` call on every round for every stow consumer, for a prose rule one revert removes.
- *Naming the consult in an apply's ADDRESS `--rationale`.* It would put the attribution in `show`, which nothing asks the engineer to read, and not in the PR body, which persists no ADDRESS row. An overturn would still go unrecognized unless a session went looking.

Of the earlier draft's ideas, M3 adopts the no-reversal rule and a site ceiling, M4 adopts the engineer-decision rule in a narrower form, and M5 adopts the re-keep `--ref`.

**Root:** `/code-review` sends every finding at a settled or twice-rewritten site that does not carry straight to the engineer with no consult, so the engineer answers in-the-weeds questions an architect consult could decide. Any replacement must keep the bound that branch puts on A→B→C drift at one site.

**Givens:**
- **G1.** The repository is public, so no figure from private analysis and no private-project identifier enters any artifact. Reason: `CLAUDE.md` § "Redact private-project-identifying content" imposes it. `[verified: CLAUDE.md]`
- **G2.** `code-review/SKILL.md` has 538 lines under a 550-line cap. Reason: `check-skill-length.sh`'s `limit_for()` sets the cap, and the restructure that would lift it belongs to another change. `[verified: claude/.claude/hooks/check-skill-length.sh:130-134; code-review/SKILL.md ends at line 538]`
- **G3.** Every `plan-architect` consult restarts the round-cap gate's count, and a contradiction consult does so without asking the foundation question. Reason: `docs/design-decisions/round-cap-consult-rearm.md` owns the counter and accepts that residual, and changing it reopens that decision. `[verified: round-cap-consult-rearm.md:27, :129; log-reviewer-round.sh:119-138]`
- **G4.** A code file over 1,000 lines passes only when its line count equals its exception row's ceiling, and `_review-ledger-lib.sh` (1,359 lines), `test_review_ledger_lib.py` (3,847) and `test_review_ledger_script.py` (4,937) each sit exactly at theirs. Reason: `docs/design-decisions/code-file-line-limit.md` owns the limit. `[verified: code-file-line-limit.md:47-49; code-file-size-exceptions.toml:216-217, :231-232, :347-348; line counts]`
- **G5.** This session's stowed files resolve into the main checkout, not this worktree, so this branch's own review rounds do not run the edited skill or library. Reason: stow links one checkout into the config directory for every session on the machine. `[verified: the stowed rule files this session loaded resolve into the main checkout]` The skill and library follow by the same stow and were not checked separately.
- **G6.** Only a human merges a PR. Reason: `CLAUDE.md` § "AI agents: don't merge your own PRs" imposes it, and `block-gh-pr-merge.sh` enforces it. `[verified: CLAUDE.md]`

**Rows:**
1. `[verified: code-review/SKILL.md:388]` The region sends "a finding against a site an earlier verdict already settled, or that two earlier rounds' fixes already rewrote" to the human with no consult unless it carries. The stop names one of four triggers: a script rejection, a different failure mode, an uncertain match, or an invariant-class finding.
2. `[verified: docs/design-decisions/ready-for-review-fix-loop-convergence.md:60, :100; code-review/SKILL.md:388]` The no-consult branch "is what bounds A→B→C drift at one site under a different rule each time", and the site stop fires even when "successive findings each name a distinct defect". The consult's standard, that the current text wins unless the finding names a defect under a stated rule that the text actually has, lets each such finding win on its own terms.
3. `[verified: _review-ledger-lib.sh:838-855; review-ledger.sh:95-100; code-review/SKILL.md:394]` Only a live DEFER decision with a range-form source, or a live engineer SETTLED logged `--carry-forward`, carries, and only when the carry's range hashes to the decision's `site_hash`. A `plan-architect` SETTLED never carries, and today a repeat that does not carry takes the stop at a SETTLED site.
4. `[verified: code-review/SKILL.md:394]` An engineer keep takes `--carry-forward` only when the answer states no scope or time limit, neither declines carries nor asks to be asked again, and the enforcement-invariant rule does not apply.
5. `[verified: _review-ledger-lib.sh:857-861; review-ledger.sh:90-94; test_review_ledger_lib.py:1806-1822]` A DEFER or SETTLED `--ref` supersedes a live decision, but an engineer decision is superseded only by ADDRESS or an engineer SETTLED. A consult SETTLED may therefore supersede a consult decision and never an engineer's. The library tests at `:1806-1816` and `:1818-1822` already pin the deny half and the allow half for an engineer decision, which M4 relies on.
6. `[verified: code-review/SKILL.md:390, :412]` *Keep current text* is never available to an invariant-class finding. Its disposition is ADDRESS or a blocking stop-and-ask, and an engineer keep of it is asked again on every re-raise.
7. `[verified: code-review/SKILL.md:374, :388, :390-392, :394]` One consult per round carries every finding on the route. A keep dispatches nothing and an apply is an ADDRESS row, so only an apply adds to a site's rewrite count. A missing verdict and an orchestrator disagreement each stop for the engineer.
8. `[verified: code-review/SKILL.md:388]` The rewrite count comes from earlier rounds' ADDRESS rows on the finding's path in the `show --out` file. A row the text cannot place makes the match uncertain, as do `unchanged` after an earlier logged row and a non-zero exit. Today an uncertain match stops for the engineer.
9. `[verified: claude/.claude/agents/plan-architect.md:35, :40, :158; code-review/SKILL.md:394]` `plan-architect` applies its design principles in every mode, including reporting a compounding-patch foundation as an open decision, and says so when no caller-named verdict fits rather than bending one. The region treats a return with no explicit per-finding verdict as a blocking stop-and-ask.
10. `[verified: code-review/SKILL.md:418, :420]` The disposition challenge runs "after the contradiction route's carries and settled-site stops", and skips a row the human decided, a carry, and a row on the contradiction route.
11. `[verified: grep of the repository for "settled-site", "with no consult", "goes straight to the human", "two-rewrites" and "rewrite count"; ready-for-review-fix-loop-convergence.md:15-20, :105]` The old stop and its count appear at these sites:
    - Live text to change: `code-review/SKILL.md:388`, `_review-ledger-lib.sh:853`, and the pins at `test_code_review_disposition_rules.py:49-57, :78-79, :155`.
    - Live text that stays: `code-review/SKILL.md:418` and its pin at `test_code_review_challenge_and_round_cap.py:48` say "settled-site stops", which M2's direct stops still are.
    - The count's old name: `docs/scripts.md:171` and `test_review_ledger_script.py:382, :2864`.
    - Records naming the old stop: `ready-for-review-fix-loop-convergence.md:60, :91, :100, :107` and `architect-disposition-challenge-pilot.md:399`.
    - The `:107` note: it sits under "The keep/cap interaction", which that record's 2026-10-29 note already retired.
12. `[verified: test_code_review_disposition_rules.py:57-181; test_code_review_challenge_and_round_cap.py:42-48, :141-145]` The contradiction-route and disposition-challenge regions are each pinned whole by exact equality.
13. `[verified: test_review_ledger_lib.py:2101-2120; test_review_ledger_script.py:3405-3413; grep of claude/ for both messages]` The tests on the two carry rejections assert only "--carry-forward" and "plan-architect", so neither message's route wording is pinned today.
14. `[verified: .claude/skills/code-review-claude-config/SKILL.md:59; test_doc_cross_references.py:117-119; test_code_review_challenge_and_round_cap.py:215-223]` The layered skill and two substring pins cite only the region's human-keep logging and notice sentences, which this change leaves as they are, so neither the layer nor those pins change.
15. `[verified: .claude/rules/design-decisions.md; ready-for-review-fix-loop-convergence.md:5-22]` An overturned decision gets a dated supersession note under its provenance line, and a new decision gets its own file.
16. `[verified: grep of evals/ for "contradiction" and "SETTLED"]` No eval covers the contradiction route.
17. `[unverified]` "if I can have fewer questions to me with no drop in quality/decision making that's a net improvement." (carried from a handoff): the change must cut questions without lowering decision quality. The quote chooses no mechanism.
18. `[unverified]` "too many in-the-weeds questions are coming to me" and "If I need to carefully review every question that gets raised to me in every PR that's not sustainable for me" (both carried from a handoff): today's number of questions, and the effort each one takes, are too high.
19. `[engineer-verified: "You may continue with PR1A branch and plan."]` The engineer authorized starting PR 1a's branch and plan. The quote does not approve the 1a/1b split or the later PRs.
20. `[unverified]` The 1a/1b split and the PR 2-4 sequence are the session's own proposal. Downstream: **Out of scope**'s deferral of stop logging and M10's landing order.
21. `[unverified]` Most settled-site findings are neither invariant-class nor engineer repeats that do not carry, and arrive while their site's count is below three, so this change moves most of today's site stops to the consult. No count was taken, and none may be published from a private corpus (G1). Downstream: the size of the cut, not the design's correctness.
22. `[unverified]` The ceiling of three on the site count is a design choice, not a measurement. It is the smallest ceiling that lets the consult decide any finding at a twice-rewritten site, whose count is already two, so it also sets the tightest per-site bound the route allows on rounds whose consult keeps or applies a finding there. Downstream: M3's bounds and the decision record's reason for three.
23. `[unverified]` The stops kept with the engineer before this plan's additions — *cannot choose*, a consult failure or missing verdict, and an invariant-class finding — are the session's design, not the engineer's words. M2 and M4 add the engineer-repeat, ceiling and engineer-site apply stops.
24. `[engineer-verified: "Keep in PR 1a (Recommended)"]` M5's two carry-rejection messages in `_review-ledger-lib.sh` and their tests stay in this plan's scope. anchors: root
25. `[engineer-verified: "Yes, my words, keep them"]` The three Ask-line quotes marked carried from a handoff are the engineer's own words and stay on the Ask line. anchors: root
26. `[verified: review-ledger.sh:885, :136-137, :164-165; _review-ledger-lib.sh:647-669; grep of claude-skills/skills/ for "decided-by plan-architect"]` `show`'s jq sorts and prints every row (`review-ledger.sh:885`). `render` and the `--ref` lookup share the liveness definitions (`_review-ledger-lib.sh:647-669`). Those definitions derive a row's retirement from a later row's `ref`. `show` calls none of them. A keep a later `--ref` retired therefore still appears in `show --out`, as `show`'s help text also says. The contradiction route's keep at `code-review/SKILL.md:390` is the only `--decided-by plan-architect` row any skill logs. The site count therefore counts every earlier round that holds a consult keep at the site, retired keeps included. The new `show --out` control pins it (**Critical files**). Not run: `show` itself.
27. `[verified: code-review/SKILL.md:388]` A contradiction finding needs an earlier round's fix at the site. Today a site takes at most one contradiction consult before the engineer where that fix is counted, and at most two where it is not:
    - *Counted*, because the fix's ADDRESS row names the site's path. A keep leaves the site settled, and an apply leaves it twice rewritten, so its next finding goes straight to the human.
    - *Not counted*, because the fix landed at another path, a miss `:388` accepts. The count starts at zero, so an apply leaves it at one and the site's next finding takes a second consult. A keep, or a second apply, sends the finding after it straight to the human.
28. `[verified: round-cap-consult-rearm.md:15, :117, :129]` A gate consult receives the per-round finding series, the plan's `Ask:` line and the branch's SETTLED and DEFER rows, with an instruction to judge the foundation. Every `plan-architect` dispatch receives the series and the history, so a narrow consult does too, but it is not asked the foundation question.
29. `[verified: _review-ledger-lib.sh:1040; review-ledger.sh:170-171]` `render` builds the PR-body block from the live decisions, and its SETTLED table carries a "Decided by" column, so each live consult keep shows there as `plan-architect`.
30. `[verified: architect-disposition-challenge-pilot.md:36, :154-169; code-review/SKILL.md:396, :413, :417]` The challenge pilot's key resolves per account. While the key is on, a PR that changes any span the pilot's fixture set checks is a recorded disable. An edit outside those spans, even in the same file, neither ends nor restarts the pilot's window. The fixture set checks four spans:
    - the challenge region, which opens at `:417`;
    - the DEFER rules, from `:396` through the defer-invariant region's end anchor at `:413`;
    - `plan-architect.md` § "MODE=challenge";
    - the layer's § "Finding disposition addition".
31. `[unverified]` PR 1b's stop log, as the session proposed it, records a blocking stop's trigger class and whether the answer matched a recommended option, and records nothing for a finding that does not stop. Downstream: M10's reasons for landing this PR first.

## Critical files

**One `code-writer` dispatch (M9).** Its brief gives these steps, in order:
1. Write the test edits and both `code-file-size-exceptions.toml` ceilings.
2. Run Verification 1 against the unchanged production files.
3. Only then edit `SKILL.md`, the library and the docs, writing each `<date>` M7 names as the ISO date it writes them.
4. After the last edit to `test_review_ledger_lib.py` and to `test_review_ledger_script.py`, set each file's ceiling again.
5. Run Verification 2 to 4.
6. Return the test ids that failed in the red run.

- `claude-skills/skills/code-review/SKILL.md`: `:388` (M1, M2, M3), `:390` (M5), `:391` (M4) and `:394` (M2), worded as in Approach.
- `claude-skills/skills/tests/test_code_review_disposition_rules.py`: `_PINNED_CONTRADICTION_ROUTE_CLAUSE` (`:57-147`) takes the region's new text. The comment above it (`:49-56`) and the class docstring's second bullet (`:155`) name the settled-site consult, its direct stops, the no-reversal rule and the site-count ceiling in place of "the settled-site and two-rewrites human stop" and "the settled-site / two-rewrites human stop".
- `claude/.claude/scripts/_review-ledger-lib.sh`: the messages at `:849` and `:853` (M5).
- `claude/.claude/scripts/tests/test_review_ledger_lib.py`:
  - `test_an_engineer_decision_without_carry_forward_never_carries` (`:2101`) also asserts "ask the engineer" in stderr;
  - `test_a_plan_architect_decision_never_carries` (`:2114`) also asserts "contradiction route" in stderr;
  - a control, `test_a_consult_settled_may_supersede_a_live_consult_decision`, in the class holding `:1818-1822`, writes `_consult_decision(_DECISION_ID)` and asserts `_check_ref(ledger, "SETTLED", "plan-architect").returncode == 0`, pinning what M5's `--ref` relies on.
- `claude/.claude/hooks/tests/test_review_ledger_script.py`:
  - the docstrings at `:382` and `:2864` (M1);
  - a control in `TestReviewLedgerShowOut` (`:4125`), `test_show_out_prints_a_retired_consult_keep_beside_the_keep_that_retired_it`, pinning the site count's input and M5's re-keep through a real `append` (row5, row26). On the class's `feature_repo` fixture it appends `_consult_args(round="1")`, takes that row's id with `_logged_id`, then appends `_consult_args(round="2", ref=<that id>)` with a different `rationale` and asserts exit 0. It runs `show --out` to the class's `OUT` path and asserts the file holds both rows, each with `decided_by` `plan-architect` and `source` `file.txt:1-2`.
- `code-file-size-exceptions.toml`: the ceilings of `test_review_ledger_script.py` (`:217`) and `test_review_ledger_lib.py` (`:348`) each take the file's new `wc -l` count.
- `docs/scripts.md`: the count's name at `:171` (M1).
- `docs/design-decisions/settled-site-findings-take-the-contradiction-consult.md` (new), per M7.
- `docs/design-decisions/ready-for-review-fix-loop-convergence.md`: the dated note, per M7.
- `CHANGELOG.md`: the `[Unreleased]` entry, per M7.

Reuse:
- `_normalized_anchor_text` in `_skill_md_helpers.py`;
- `_write_ledger`, `_consult_decision`, `_engineer_decision` and `_check_ref` in `test_review_ledger_lib.py`;
- `_consult_args`, `_logged_id`, `_run` and `TestReviewLedgerShowOut`'s `feature_repo` fixture in `test_review_ledger_script.py`.

Checked and unchanged: `claude-skills/skills/tests/test_code_review_challenge_and_round_cap.py` and the disposition-challenge region (M6), `.claude/skills/code-review-claude-config/SKILL.md` and `test_doc_cross_references.py` (row14), `claude/.claude/agents/plan-architect.md` (row9), `claude-skills/skills/tests/test_skills.py` (the region's anchor name stays), `claude-skills/skills/ready-for-review/SKILL.md`, and the records M7 leaves as they are.

Projected diff: about 200 lines (additions plus deletions), most of them in `test_code_review_disposition_rules.py` (about 70), the new decision file (about 60) and the new `show --out` control (about 20).

## Verification

1. Red first, inside the dispatch. With the test edits and both toml ceilings written and no other file edited, run `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py`. Exactly these fail: `TestCodeReviewContradictionRouteRegionPin::test_contradiction_route_region_matches_live_text`, `test_an_engineer_decision_without_carry_forward_never_carries` and `test_a_plan_architect_decision_never_carries`. The controls `test_a_consult_settled_may_supersede_a_live_consult_decision` and `TestReviewLedgerShowOut::test_show_out_prints_a_retired_consult_keep_beside_the_keep_that_retired_it` pass, because they pin behavior the change keeps. The dispatch's return lists the failing test ids, so the session can compare them with these three. Any other failure is a defect in the test edits, or pre-existing drift if it also fails at the merge-base.
2. Green. After the production and doc edits, `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py` passes, `scripts/list-shell-files.sh | xargs -0 scripts/venv-run.sh shellcheck` is clean, and `scripts/venv-run.sh ruff check claude/.claude/ claude-skills/ plugins/ evals/` is clean. `select-tests.py` selects `claude/.claude/tests/test_code_file_size.py` for the toml change.
3. Sizes and spans:
   - `wc -l claude-skills/skills/code-review/SKILL.md` prints 538, and `wc -l claude/.claude/scripts/_review-ledger-lib.sh` prints 1359.
   - The hunk headers of `git diff -U0 HEAD -- claude-skills/skills/code-review/SKILL.md` name only lines 388 to 394 (M6).
   - `TestCodeReviewDispositionChallengeRegionPin::test_region_matches_pin` passes with its pin unchanged.
4. Stale wording: `git grep -n -e "two-rewrites" -e "rewrite count" -e "take the settled-site stop" -e "with no consult, unless it carries" -e "is uncertain otherwise" -e "takes the stop at a SETTLED site" -- claude/ claude-skills/ .claude/skills/ docs/scripts.md` prints nothing. The region pin must equal the live text, so this grep covers the text no pin checks: the pin's comment and docstring, the library message, `docs/scripts.md` and the ledger-script docstrings. `:418` and its pin keep "settled-site stops" (M6). Records under `docs/design-decisions/` and past `CHANGELOG.md` entries keep the old wording by design (M7).
5. The PR body carries:
   - The evidence limits. No eval covers the route (row16), and this branch's own review rounds run the main checkout's skill (G5). The region pin, the ledger tests and the decision record's design argument are the evidence, so the body calls the new rules text-pinned and unmeasured rather than claiming a measured cut.
   - The challenge pilot. This PR changes none of the four spans its fixture set checks, so no recorded disable applies and the merge needs no pilot step (M6).
   - The revert unit: every file under **Critical files**, reverted together in one commit. A plain `git revert` holds only until a later PR, PR 1b or PR 2 included, edits the same lines. After that, the revert is a forward edit of the same files in one commit, with each ceiling set to its file's count then. Ledger rows need no migration, because the library change is message text only, no field changes, and the old library already accepts a consult SETTLED superseding a consult decision (row5).
   - The landing order, its observable and its revert trigger, which covers consult keeps only (M10), as the session's proposal rather than an engineer decision (row20).
   - `SKILL.md`'s byte delta, from `wc -c` before and after, and the consult bounds: at most one added consult per round (row7), and the per-site bound on rounds with its comparison to today, both as M3's run-level paragraph states them.
6. Review gates:
   - `/plan-review` on this plan before any code edit.
   - `/code-review` on the staged diff, with `skill-management:skill-review` for `code-review/SKILL.md`, which `require-skill-review.sh` enforces.
   - `/ready-for-review` before the push.
   - No hook, agent, rule, plugin or `config-keys.psv` file changes, so `claude-hook-review`, `/agent-review`, `ai-instruction-and-memory-files` and `plugin-semver` do not apply. The edits under `claude/.claude/hooks/tests/` are test docstrings and one test, not a hook.

## Out of scope

- Stop logging (PR 1b), challenge-dispute resolution (PR 2), `narrow` (PR 3) and the plan-size threshold (PR 4), later PRs in the session's proposed sequence (row19, row20).
- A consult recommendation attached to the stops that still go straight to the engineer. It would make those questions cheaper to answer but not fewer, and the planned stop logging is what would show whether the engineer takes recommended options.
- Letting a consult keep carry its own same-failure-mode repeats with no consult. That changes the carry policy `docs/design-decisions/branch-scoped-review-ledger.md` owns and the ledger's carry check (row3), and one architect judgment would then silence a finding for the branch's life.
- Routing at a DEFER site. A repeat that does not carry there keeps its fresh disposition against the closed list.
- Rewording the disposition-challenge region's ordering sentence (M6).
- Changing the round-cap gate's restart on a narrow consult (G3).
- A config key that turns the route off (M10).
- An eval for the contradiction route. None exists (row16), and the first one needs a fixture ledger and a scripted multi-round review, a design of its own.
- `claude/.claude/agents/plan-architect.md`. The prompt carries every new input, and the agent's caller-named-verdict and design-principle rules already cover the new standard (row9).
- The bodies of dated decision records. They are records, and the dated note supersedes the part of the first that no longer holds.
- Accepted residual: below the ceiling, one architect judgment decides each finding at a settled or twice-rewritten site that is not one of M2's direct stops, the trust the route already places in a first-time contradiction consult (`ready-for-review-fix-loop-convergence.md:62`).
- Accepted residual: a round whose only contradiction-route findings sit at settled or twice-rewritten sites can now run a consult, which restarts the round-cap gate's count with no foundation question (G3). At most one consult is added per round, because one consult carries every route finding (row7). It is added only in a round that today stops for the engineer at such a site.
- Accepted residual: a run spread across many settled or twice-rewritten sites can restart that count through this route in as many rounds as M3's per-site bound allows at each site, with no engineer stop and no foundation question.
- Accepted residual: no per-stop baseline from before this change exists, because stop logging lands after it (M10).
- Accepted residual: an engineer overturn of a consult-applied fix leaves no record that ties it to this route, so the revert trigger covers consult keeps only, and only the text of M3's rules constrains an apply (M10).
- Accepted residual: the ceiling of three is unmeasured (row22).
