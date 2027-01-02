"""Pins on code-review's clean definition and its contradiction-route, defer-invariant, new-primitive and coverage rules."""
from __future__ import annotations

from _skill_md_helpers import (
    _CODE_REVIEW_CHECKLIST_PATH,
    _CODE_REVIEW_CONTRADICTION_ROUTE_ANCHOR,
    _CODE_REVIEW_DEFER_CITATION,
    _CODE_REVIEW_DEFER_CRITERIA_HEADING,
    _CODE_REVIEW_DEFER_INVARIANT_ANCHOR,
    _CODE_REVIEW_DEFER_PATH,
    _CODE_REVIEW_DISPOSITION_PATH,
    _CODE_REVIEW_FINDING_DISPOSITION_HEADING,
    _CODE_REVIEW_NEW_PRIMITIVE_ROUTE_ANCHOR,
    _assert_pinned_clause_right_bounded,
    _heading_section_text,
    _normalized_anchor_text,
    _raw_heading_section_text,
    _raw_subsection_text,
    _skill_file,
)

_CODE_REVIEW_RECORD_COMPLETION_HEADING = "## Step — Record review completion"
_CODE_REVIEW_SECURITY_HEADING = "### Security"
_CODE_REVIEW_CLARITY_HEADING = "### Clarity"

# The clean-definition sentence: a finding logged DEFER or SETTLED, by a
# consult, the human, or a carry, counts as resolved, so none of them blocks
# the review-completion marker written by `marker.sh write code-review`.
_PINNED_CLEAN_DEFINITION_CLAUSE = (
    "A finding logged DEFER or SETTLED (by a consult, the human, or a carry) "
    "counts as resolved. If the review is **clean** (no blockers, no "
    "unresolved critical findings, and you reviewed the currently staged "
    "changes), record it by running this command exactly once:"
)


class TestCodeReviewCleanDefinitionCountsSettledAndDefer:
    """Pin code-review/SKILL.md's clean-definition sentence, so a future edit
    can't silently drop the DEFER or SETTLED branch (a consult, human, or
    carry decision) and make a settled-keep finding block the
    review-completion marker.
    """

    def test_clean_definition_clause_matches_live_text(self) -> None:
        raw_section = _raw_heading_section_text(
            _skill_file("code-review"), _CODE_REVIEW_RECORD_COMPLETION_HEADING
        )
        pinned_text = " ".join(_PINNED_CLEAN_DEFINITION_CLAUSE.split())
        _assert_pinned_clause_right_bounded(
            pinned_text,
            raw_section,
            context="code-review/SKILL.md: clean-definition clause no longer matches.",
        )


# The whole contradiction-route region: the consult route, the site definition,
# the settled-site consult with its direct human stops, the no-reversal rule
# and the site-count ceiling, the three verdicts, the
# enforcement-invariant carve-out on *keep current text*, the
# no-explicit-verdict blocking stop, and how a keep is logged and carried. It
# is pinned whole so removing or weakening any sentence fails a test. The whole
# region is compared by exact equality, so any added, removed, or reworded text
# inside the anchors fails. The mid-sentence "- " tokens are SKILL.md's
# verdict bullets after whitespace collapse, not typos.
_PINNED_CONTRADICTION_ROUTE_CLAUSE = (
    "**A finding whose fix would undo a fix an earlier round applied "
    "is also a design question, in every round, staged commit-gate "
    "rounds included.** Write `plan-architect — consult` for it on the "
    "`Fix route:` line. Dispatch, verbatim relay, and the disagreement "
    "stop-and-ask follow the heavier-mechanism rule directly above, "
    "and the consult prompt also carries the earlier finding and its "
    "fix (the consult never invokes `review-ledger.sh` or `marker.sh`). In "
    "your own words, the prompt names this region by its path and block "
    "name as the standard to judge by, and names its three verdicts below "
    "as the ones you parse, one per finding. It restates none of the "
    "region's rules. A "
    "site is the file plus the contiguous block — paragraph, list "
    "item, table row, or function — that an earlier round's fix "
    "edited, that a live DEFER or SETTLED decision's `--source` names, "
    "or, when the earlier round's outcome was *keep current text* with "
    "nothing edited, the block the settled finding's own cited "
    "location named. A finding's location is matched against that site "
    "via the ledger's `--source` field or the "
    "fix commit's own diff hunk, read generously enough to include an "
    "adjacent or wrapped continuation of the same clause and any "
    "duplicate expression of the same defect elsewhere in the block — "
    "a finding is not a different site merely because its cited "
    "location sits just outside the literal edited or cited range. A "
    "finding against a site an earlier verdict already settled, or "
    "whose site count below is two or more, also takes this consult "
    "unless it carries as below. For such a finding, the consult prompt "
    "also carries the earlier decision's words, date and round, the "
    "history file below by path, the ids of the site's earlier rows, and "
    "the site count. Three kinds "
    "of such finding go straight to the human instead, as a blocking "
    "stop-and-ask with no consult: an invariant-class finding, a "
    "same-failure-mode repeat at a live engineer SETTLED that does not "
    "carry, and a finding at a site whose count is three or more or "
    "unknown. On the contradiction route, a finding counts as one of "
    "them when unsure. "
    "Count from the ledger, never from "
    "recall: write the branch's rows with "
    "`~/.claude/scripts/review-ledger.sh show --out "
    "agent-reviews/review-history-<suffix>.md`, Grep that file for the "
    "finding's path, and the site count is the number of earlier rounds "
    "holding an ADDRESS row, or a SETTLED row `plan-architect` decided, "
    "on that path whose `finding` and `rationale` concern this block. The "
    "path is the key, because a row's range gives its own round's lines "
    "and later fixes shift them, so the range is a hint, never a test. A "
    "row the recorded text cannot place in or out of this block counts "
    "its round toward the site count, so that error over-fires: toward "
    "the consult at two, and toward the human at three. "
    "The count sees only where findings pointed, so a "
    "fix that landed at another path is not counted, an accepted miss. "
    "`unchanged` writes no file. "
    "It counts zero only when no earlier round of this session logged a "
    "row. Otherwise, and after a non-zero exit, the count is unknown. "
    "That stop names its trigger — an invariant-class finding, the "
    "engineer's own decision (relay any script rejection), the site "
    "count, or an unknown count (relay any script error) — and quotes "
    "the earlier decision's words, date and round. The consult's judgment "
    "standard is that the current text wins unless the finding names a "
    "defect, under a stated rule, that the current text actually has. "
    "What a plan orders a doc file to say is neither a stated rule nor a "
    "reason to keep that file's text, unless an "
    "`[engineer-verified: \"<quote>\"]` row's quote states the order. "
    "At a settled or twice-rewritten site, a fix that would make a change "
    "an earlier keep there declined, or break the rule an earlier fix "
    "there applied, is never applied: such a finding is *keep current "
    "text* when the standard above keeps the text, and *cannot choose* "
    "otherwise. "
    "One consult carries every such finding in the round and returns "
    "exactly one of the three verdicts per finding: - *Keep current "
    "text* resolves it with nothing dispatched, logged as "
    "`--disposition SETTLED --decided-by plan-architect` with the "
    "verdict in `--rationale`, a range-form `--source` naming the whole "
    "block, and `--ref <id>` to any live earlier `plan-architect` "
    "decision on the same failure mode. It is never available to a "
    "finding the "
    f"enforcement-invariant rule in {_CODE_REVIEW_DEFER_CITATION} covers, and such a finding ends "
    "in that rule's blocking stop-and-ask. - *Apply this round's fix* "
    "is an ordinary ADDRESS row on the `code-writer` route, except at a "
    "site holding a live engineer SETTLED, where it is a blocking "
    "stop-and-ask that relays the consult's argument beside the "
    "engineer's quote. - *Cannot "
    "choose* is a blocking stop-and-ask to the human. A finding with "
    "no explicit per-finding verdict from the consult (failed "
    "dispatch, empty, hedged, or partial coverage) is likewise a "
    "blocking stop-and-ask, never *keep current text*. A human keep is "
    "logged `--disposition SETTLED --decided-by engineer "
    "--engineer-quote '<their words>'` with a range naming the whole "
    "block (widen when unsure). It also carries `--ref <id>` to the "
    "live earlier decision on the same failure mode, if any (take ids "
    "from the digest's Id column; `append` prints none). It "
    "adds `--carry-forward` only when the engineer's answer states no "
    "scope or time limit, neither declines carries nor asks to be asked "
    f"again, and the enforcement-invariant rule in {_CODE_REVIEW_DEFER_CITATION} does not apply. "
    "A keep \"for now\" or \"just this file\", a decline, or an ask to "
    "be asked again is logged without `--carry-forward`. "
    "Relay the `stored engineer quote:` line. Every "
    f"stop-and-ask in this section and in {_CODE_REVIEW_DEFER_CITATION} whose keep is logged this way first "
    "tells the engineer that the answer is quoted in the public "
    "PR body, where tracker IDs, UUIDs, long hex runs, home paths and "
    "blocklisted names block the update, and, except at the "
    "enforcement-invariant stop, that the keep also applies without asking to "
    "same-failure-mode repeats on this unchanged block unless they "
    "decline or limit it. A same-failure-mode repeat at a live DEFER decision, or "
    "at a live engineer SETTLED logged `--carry-forward`, carries "
    "without a stop. Apply the enforcement-invariant rule to the new "
    "finding first, since an invariant-class finding never carries. Then "
    "log it with the decision's disposition, `--decided-by carry --ref "
    "<id>`, `--rationale` naming the shared defect, the reviewer's "
    "`--cited-line`, and a `--source` range reproducing the "
    "decided text at its current lines (rules: `--help`). A DEFER "
    "carry also restates `--defer-criterion` after re-running the "
    "closed list. A "
    "repeat that does not carry is routed as above at a SETTLED site, and "
    "takes a fresh disposition against the closed list at a DEFER site. An "
    "ADDRESS or fresh DEFER of a repeat carries `--ref <id>` so the old "
    "row retires; another finding at the site leaves it live. The "
    "round report relays each `carry of decision` line, and a reopen "
    "is logged `ADDRESS --ref <id> --relog` with the decision's `--source`, "
    "which retires the decision and its carries from the PR block."
)


_HEAVIER_MECHANISM_CONSULT_DISPATCH_SENTENCES = (
    "Always dispatch `plan-architect` first, with `MODE=consult` as the prompt's "
    "first line, carrying the fix, the paths it would touch, and — when "
    "`.claude/plans/<slug>.md` exists on the branch — that file's path for "
    "`plan-architect` to read. Name each finding a findings file holds by that "
    "file's path and the finding's id, restating none of it, and carry any other "
    "finding whole. Add no argument of your own for an outcome, such as an "
    "account of what the plan decides."
)


class TestCodeReviewContradictionRouteRegionPin:
    """Pin parts/DISPOSITION.md's contradiction-route region whole, so dropping
    any of these rules fails a test instead of drifting silently:

    - the enforcement-invariant carve-out on *keep current text*;
    - the settled-site consult;
    - its direct human stops, with the unsure-counts-as-one default;
    - the no-reversal rule;
    - the site-count ceiling;
    - the no-explicit-verdict blocking stop-and-ask;
    - an apply verdict at a site holding a live engineer SETTLED, which is a blocking stop-and-ask;
    - a consult keep carrying `--ref` to any live earlier `plan-architect` decision;
    - the consent notice before an engineer keep is logged;
    - `--carry-forward` only for an answer with no scope or time limit;
    - the carry rules: the invariant check before a carry, and a `--source`
      range reproducing the decided text at its current lines (the rest of the
      carry rules live in `--help`, pinned by test_review_ledger_script.py);
    - the `--ref` that retires a decision, and the `ADDRESS --ref` reopen;
    - the consult prompt's bar on invoking `review-ledger.sh` or `marker.sh`;
    - the prompt naming this region and its three verdicts in the orchestrator's own words;
    - the standard giving no weight to what a plan orders a doc file to say, except an engineer-quoted order.

    It also checks the referents and the ordering the region cites. The heavier-mechanism rule must
    still state its disagreement stop-and-ask, the region must sit after that rule, and the
    DEFER part must hold the DEFER criteria heading and the defer-invariant region.
    """

    def test_contradiction_route_region_matches_live_text(self) -> None:
        skill_md_path = _CODE_REVIEW_DISPOSITION_PATH
        live_text = _normalized_anchor_text(
            skill_md_path, _CODE_REVIEW_CONTRADICTION_ROUTE_ANCHOR
        )
        pinned_text = " ".join(_PINNED_CONTRADICTION_ROUTE_CLAUSE.split())
        assert live_text == pinned_text, (
            f"{skill_md_path}: {_CODE_REVIEW_CONTRADICTION_ROUTE_ANCHOR} no longer "
            f"matches its pinned text.\n"
            f"  live:   {live_text!r}\n"
            f"  pinned: {pinned_text!r}"
        )

    def test_cited_disagreement_stop_still_exists(self) -> None:
        """The region defers its disagreement stop-and-ask to the heavier-mechanism rule, which must still state it."""
        skill_md_path = _CODE_REVIEW_DISPOSITION_PATH
        disagreement_stop = (
            "A disagreement between the orchestrator and the returned recommendation "
            "is a blocking stop-and-ask to the human"
        )
        heavier_mechanism_text = _normalized_anchor_text(
            skill_md_path, _CODE_REVIEW_NEW_PRIMITIVE_ROUTE_ANCHOR
        )
        assert disagreement_stop in heavier_mechanism_text, (
            f"{skill_md_path}: the heavier-mechanism region must still contain "
            f"{disagreement_stop!r}, which the contradiction-route region cites"
        )

    def test_heavier_mechanism_consult_dispatch_still_names_findings_by_reference(self) -> None:
        """The contradiction route borrows the heavier-mechanism consult dispatch,
        which must still name a findings file's findings by path and id and bar the
        orchestrator's own argument for an outcome."""
        skill_md_path = _CODE_REVIEW_DISPOSITION_PATH
        heavier_mechanism_text = _normalized_anchor_text(
            skill_md_path, _CODE_REVIEW_NEW_PRIMITIVE_ROUTE_ANCHOR
        )
        dispatch_sentences = " ".join(_HEAVIER_MECHANISM_CONSULT_DISPATCH_SENTENCES.split())
        assert dispatch_sentences in heavier_mechanism_text, (
            f"{skill_md_path}: the {_CODE_REVIEW_NEW_PRIMITIVE_ROUTE_ANCHOR} region "
            f"must still contain {dispatch_sentences!r}, which the contradiction-route "
            "region borrows"
        )

    def test_region_sits_after_new_primitive_route_and_defer_part_holds_its_referents(self) -> None:
        """The region sits after the heavier-mechanism region it cites as 'directly
        above'. Its citations of the enforcement-invariant rule name the DEFER part,
        which holds the DEFER criteria heading and the defer-invariant region."""
        skill_md_path = _CODE_REVIEW_DISPOSITION_PATH
        raw_text = skill_md_path.read_text()
        new_primitive_route_end = raw_text.find(
            f"<!-- {_CODE_REVIEW_NEW_PRIMITIVE_ROUTE_ANCHOR} end -->"
        )
        contradiction_route_start = raw_text.find(
            f"<!-- {_CODE_REVIEW_CONTRADICTION_ROUTE_ANCHOR} start -->"
        )
        offsets = (new_primitive_route_end, contradiction_route_start)
        assert -1 not in offsets, (
            f"{skill_md_path}: placement needs the new-primitive-route end anchor and the "
            f"contradiction-route start anchor; offsets found: {offsets}"
        )
        assert new_primitive_route_end < contradiction_route_start, (
            f"{skill_md_path}: {_CODE_REVIEW_CONTRADICTION_ROUTE_ANCHOR} start anchor must "
            f"fall after the {_CODE_REVIEW_NEW_PRIMITIVE_ROUTE_ANCHOR} end anchor"
        )
        defer_text = _CODE_REVIEW_DEFER_PATH.read_text()
        for referent in (
            _CODE_REVIEW_DEFER_CRITERIA_HEADING,
            f"<!-- {_CODE_REVIEW_DEFER_INVARIANT_ANCHOR} start -->",
        ):
            assert referent in defer_text, f"{_CODE_REVIEW_DEFER_PATH}: no longer carries {referent!r}"


# The whole defer-invariant region: the enforcement-invariant class definition,
# its never-DEFER-eligible ruling, the ADDRESS-or-blocking-stop disposition,
# the scope of the bar (an invariant break a round notices anywhere in the PR),
# and its precedence over checklist item 14's informational-only route.
# The contradiction-route region's *keep current text* carve-out takes its scope
# from this class, so it is pinned whole by exact equality, like that region.
_PINNED_DEFER_INVARIANT_CLAUSE = (
    "- **\"Enforcement invariant weakened, but disclosed\"** — a "
    "finding that the diff opens a path around an enforcement "
    "invariant (a gate, hook, permission check, required-approval, or "
    "marker guarantee some mechanism currently makes unbypassable) is "
    "never DEFER-eligible, regardless of which criterion above seems "
    "to match. Disposition is ADDRESS (fix the hole) or a blocking "
    "stop-and-ask to the human, whose keep is logged with "
    "`--enforcement-invariant` and without `--carry-forward`: it is "
    "asked again on every re-raise, never carried, and never DEFERred. "
    "Approval of a diff or PR does not function as informed consent "
    "for an invariant-break buried in the body. The bar applies to an "
    "invariant break a round notices anywhere in the PR, not only inside "
    "the diff that round enumerates (the staged diff in a staged round, "
    "the PR against its base in the cumulative pass). Checklist item 14's "
    "informational-only route does not apply to such a break."
)


_ENFORCEMENT_INVARIANT_CONSULT_STOP_SENTENCE = (
    f"For a finding the enforcement-invariant rule in {_CODE_REVIEW_DEFER_CITATION} covers, Endorsed with "
    "no plan file and Rejected each end in that rule's blocking stop-and-ask, "
    "since neither fixes the hole."
)


class TestCodeReviewDeferInvariantRegionPin:
    """Pin the text that keeps an enforcement-invariant break from being
    deferred or silently accepted, so drifting from it fails a test.

    Whole-region equality against _PINNED_DEFER_INVARIANT_CLAUSE guards:
    - the never-DEFER-eligible ruling;
    - the enforcement-invariant class definition;
    - the ADDRESS-or-blocking-stop-and-ask disposition;
    - the bar covering an invariant break noticed anywhere in the PR, not only
      the diff a round enumerates;
    - the sentence keeping checklist item 14's informational-only route from
      absorbing such a break.

    Two narrower checks guard the rest:
    - The Finding disposition section must contain the walk clause that adds an
      orchestrator-noticed invariant break to the disposition walk. This pins
      the clause's presence in that section, not the walk sentence's structure.
    - The new-primitive-route region must contain
      _ENFORCEMENT_INVARIANT_CONSULT_STOP_SENTENCE, which ends the
      Endorsed-with-no-plan-file and Rejected returns of an enforcement-invariant
      finding's heavier-mechanism consult in the blocking stop-and-ask. The region
      must also keep the `**Rejected` outcome bullet the sentence names.

    On failure, update the pinned text only if the new wording preserves what
    every sentence of the current pinned text guarantees.
    """

    def test_defer_invariant_region_matches_live_text(self) -> None:
        skill_md_path = _CODE_REVIEW_DEFER_PATH
        live_text = _normalized_anchor_text(
            skill_md_path, _CODE_REVIEW_DEFER_INVARIANT_ANCHOR
        )
        pinned_text = " ".join(_PINNED_DEFER_INVARIANT_CLAUSE.split())
        assert live_text == pinned_text, (
            f"{skill_md_path}: {_CODE_REVIEW_DEFER_INVARIANT_ANCHOR} no longer "
            f"matches its pinned text.\n"
            f"  live:   {live_text!r}\n"
            f"  pinned: {pinned_text!r}"
        )

    def test_disposition_walk_covers_orchestrator_noticed_invariant_break(self) -> None:
        """The Finding disposition section carries the clause that routes an
        orchestrator-noticed invariant break into the disposition walk."""
        skill_md_path = _CODE_REVIEW_DISPOSITION_PATH
        walk_clause = (
            "plus any break the orchestrator's own pass noticed that the "
            f"enforcement-invariant rule in {_CODE_REVIEW_DEFER_CITATION} covers"
        )
        section_text = _heading_section_text(
            skill_md_path, _CODE_REVIEW_FINDING_DISPOSITION_HEADING
        )
        assert " ".join(walk_clause.split()) in section_text, (
            f"{skill_md_path}: the {_CODE_REVIEW_FINDING_DISPOSITION_HEADING} "
            f"section must still contain {walk_clause!r}"
        )

    def test_enforcement_invariant_finding_ends_unfixing_consult_returns_in_human_stop(
        self,
    ) -> None:
        """An enforcement-invariant finding's Endorsed-with-no-plan-file and
        Rejected consult returns still end in the human stop, and the Rejected
        bullet the pinned sentence names still exists."""
        skill_md_path = _CODE_REVIEW_DISPOSITION_PATH
        heavier_mechanism_text = _normalized_anchor_text(
            skill_md_path, _CODE_REVIEW_NEW_PRIMITIVE_ROUTE_ANCHOR
        )
        stop_sentence = " ".join(_ENFORCEMENT_INVARIANT_CONSULT_STOP_SENTENCE.split())
        assert stop_sentence in heavier_mechanism_text, (
            f"{skill_md_path}: the {_CODE_REVIEW_NEW_PRIMITIVE_ROUTE_ANCHOR} region "
            f"must still contain {stop_sentence!r}"
        )
        assert "**Rejected" in heavier_mechanism_text, (
            f"{skill_md_path}: the {_CODE_REVIEW_NEW_PRIMITIVE_ROUTE_ANCHOR} region "
            "must still contain the `**Rejected` outcome bullet the stop sentence names"
        )


_ADDITIVE_FINDINGS_DECISION_RECORD = "docs/design-decisions/additive-review-findings-need-a-real-use.md"

_PINNED_ADDITIVE_COVERAGE_SENTENCES = (
    "A finding that shows no shipped code, test or text wrong and whose fix only "
    "adds a test, check or doc coverage the diff did not remove is ADDRESS only "
    'when its rationale names a checklist item in `code-review/parts/CHECKLIST.md` § "Base checklist" or '
    "`code-review/parts/DOMAINS.md` requiring the addition at "
    "the item's unit, or a real use reaching what it covers.",
    "A real use is typical use of the change's code path or of the writer of the "
    "data it reads.",
    "Otherwise the finding is DEFER under criterion 3, and its rationale says why "
    "no real use reaches what the fix covers in place of criterion 3's declared-field rationale.",
    "Such a finding is also DEFER under criterion 3 when only a real use supports "
    "ADDRESS, its fix adds or tightens a test or check, and a test or check, the "
    "diff's own included, already covers that use.",
    "Its rationale names that test or check in place of criterion 3's declared-field rationale.",
    "One covers a use when it runs that use and would fail if what the change does "
    "there stopped happening, even if it would miss a wrong detail or an unwanted "
    "extra effect.",
    "A covered use never defers a finding whose gap would let through a failure that "
    "has happened in use, the bug the change fixes, a security exposure or a loss "
    "that cannot be undone, even when only an unwanted extra effect would cause it.",
    "A shipped test is wrong when it cannot fail for what it claims to check, not "
    "because it would miss something else.",
)

_PINNED_SECURITY_CONTROL_TEST_UNIT_QUESTION = (
    "Does each control that `test-conventions/SKILL.md` § "
    '"Security controls require both allow and deny paths" covers have one allow '
    "test and one deny test, however many arms or sites enforce it?"
)

_PINNED_UNDOCUMENTED_LIMITATIONS_ITEM = (
    "10. **Undocumented limitations** — Can even a rare case in the code's typical "
    "use break an assumption or constraint invisible to future readers, such as "
    "handling only the first element?"
)


class TestCodeReviewAdditiveCoverageNeedsRealUsePin:
    """Pin the rule that keeps an additive-coverage finding from being ADDRESS
    for free, so a later trim of code-review fails a test instead of
    dropping the rule unexplained.

    On failure, read the decision record before editing a pin.
    """

    def test_finding_disposition_keeps_additive_coverage_sentences(self) -> None:
        skill_md_path = _CODE_REVIEW_DISPOSITION_PATH
        section_text = _heading_section_text(
            skill_md_path, _CODE_REVIEW_FINDING_DISPOSITION_HEADING
        )
        for pinned_sentence in _PINNED_ADDITIVE_COVERAGE_SENTENCES:
            assert " ".join(pinned_sentence.split()) in section_text, (
                f"{skill_md_path}: the {_CODE_REVIEW_FINDING_DISPOSITION_HEADING} "
                f"section must still contain {pinned_sentence!r}; read "
                f"{_ADDITIVE_FINDINGS_DECISION_RECORD} before editing this pin"
            )

    def test_item_13_keeps_test_conventions_citation_and_per_control_unit(self) -> None:
        skill_md_path = _CODE_REVIEW_CHECKLIST_PATH
        security_text = " ".join(
            _raw_subsection_text(skill_md_path, _CODE_REVIEW_SECURITY_HEADING).split()
        )
        pinned_question = " ".join(_PINNED_SECURITY_CONTROL_TEST_UNIT_QUESTION.split())
        assert pinned_question in security_text, (
            f"{skill_md_path}: checklist item 13 under {_CODE_REVIEW_SECURITY_HEADING} must still contain "
            f"{pinned_question!r}; read {_ADDITIVE_FINDINGS_DECISION_RECORD} "
            "before editing this pin"
        )

    def test_item_10_keeps_typical_use_condition_as_its_whole_line(self) -> None:
        skill_md_path = _CODE_REVIEW_CHECKLIST_PATH
        clarity_text = _raw_subsection_text(skill_md_path, _CODE_REVIEW_CLARITY_HEADING)
        _assert_pinned_clause_right_bounded(
            " ".join(_PINNED_UNDOCUMENTED_LIMITATIONS_ITEM.split()),
            clarity_text,
            context=(
                f"{skill_md_path}: checklist item 10 under {_CODE_REVIEW_CLARITY_HEADING} "
                f"must still be the pinned line; read {_ADDITIVE_FINDINGS_DECISION_RECORD} "
                "§ \"Known gaps\" before editing this pin"
            ),
        )
