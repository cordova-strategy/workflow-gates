"""The correction-labels command's `compare` action: the two labeling passes' labels side by side, and the
registration that attaches it to the command.

Reaches `correction_labels` and `correction_labels_returns` by attribute access; see `scope.py`'s top-of-file comment.
"""
from __future__ import annotations

import argparse
import sys
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass

from transcript_analysis import correction_labels, correction_labels_returns

_PASS_LABELS = ("first", "second")
_SUMMARY_QUOTES = 3
# The end of the agent's text is what the reply answers.
_AGENT_TEXT_CHARS = 300
_LEFT_OUT_UNLABELLED = "unlabelled"
_LEFT_OUT_CANNOT_JUDGE = "cannot_judge"
_LEFT_OUT_REASONS = (_LEFT_OUT_UNLABELLED, _LEFT_OUT_CANNOT_JUDGE)


@dataclass(frozen=True)
class _ComparedUnit:
    """A unit both passes labelled. One label's act may be `cannot_judge` when the other names a problem."""

    first: correction_labels._LabelledUnit
    second: correction_labels_returns.Label

    @property
    def shared_problems(self) -> set[str]:
        return set(self.first.label.problems) & set(self.second.problems)

    @property
    def is_disputed(self) -> bool:
        return set(self.first.label.problems) != set(self.second.problems)


def _left_out_reason(labels: Sequence[correction_labels_returns.Label | None]) -> str | None:
    if any(label is None for label in labels):
        return _LEFT_OUT_UNLABELLED
    either_cannot_judge = any(label.act == correction_labels_returns.ACT_CANNOT_JUDGE for label in labels)
    if either_cannot_judge and not any(label.problems for label in labels):
        return _LEFT_OUT_CANNOT_JUDGE
    return None


def _compare_units(
    first_outcomes: Sequence[correction_labels._BatchOutcome],
    second_outcomes: Sequence[correction_labels._BatchOutcome],
) -> tuple[list[_ComparedUnit], Counter[str]]:
    """The compared units in file, line and unit order, and the left-out units counted by reason.

    Both passes come from one batch plan, so their outcomes pair up in order.
    """
    compared_units = []
    left_out_counts: Counter[str] = Counter()
    for first_outcome, second_outcome in zip(first_outcomes, second_outcomes, strict=True):
        for pair, unit in sorted(first_outcome.units.items()):
            first_label, second_label = first_outcome.labels.get(pair), second_outcome.labels.get(pair)
            reason = _left_out_reason((first_label, second_label))
            if reason is None:
                first = correction_labels._LabelledUnit(unit, first_label)
                compared_units.append(_ComparedUnit(first, second_label))
            else:
                left_out_counts[reason] += 1
    return compared_units, left_out_counts


def _count_lines(compared_units: Sequence[_ComparedUnit], left_out_counts: Counter[str]) -> list[str]:
    disputed = [compared for compared in compared_units if compared.is_disputed]
    first_only_count = sum(not compared.second.problems for compared in disputed)
    second_only_count = sum(not compared.first.label.problems for compared in disputed)
    same_count = sum(bool(compared.second.problems) and not compared.is_disputed for compared in compared_units)
    none_count = len(compared_units) - len(disputed) - same_count
    # `cannot_judge` stands in place of an act, so a unit with one has no act agreement to count.
    both_acted = [
        compared for compared in compared_units
        if correction_labels_returns.ACT_CANNOT_JUDGE not in (compared.first.label.act, compared.second.act)
    ]
    same_act_count = sum(compared.first.label.act == compared.second.act for compared in both_acted)
    left_out = ", ".join(f"{reason} {left_out_counts[reason]}" for reason in _LEFT_OUT_REASONS)
    return [
        f"compared {len(compared_units)}; left out: {left_out}",
        f"problems: same in both {same_count}; disputed {len(disputed)} (first only {first_only_count},"
        f" second only {second_only_count}, different {len(disputed) - first_only_count - second_only_count});"
        f" none in either {none_count}",
        f"acts: same in {same_act_count} of {len(both_acted)}",
    ]


def _summary_lines(compared_units: Sequence[_ComparedUnit]) -> list[str]:
    lines = []
    for problem in correction_labels_returns.PROBLEMS:
        sharing_units = [compared for compared in compared_units if problem in compared.shared_problems]
        if not sharing_units:
            continue
        typed_quotes = [
            correction_labels._quoted(compared.first.label.quote)
            for compared in sharing_units
            if correction_labels._quote_is_typed(compared.first)
        ]
        summary_fields = [f"both passes: {problem} {len(sharing_units)}"]
        if typed_quotes:
            first_quote, *later_quotes = typed_quotes[:_SUMMARY_QUOTES]
            summary_fields += [f"first pass quotes: {first_quote}", *later_quotes]
        lines.append(" | ".join(summary_fields))
    return lines


def _label_field(pass_label: str, labelled: correction_labels._LabelledUnit) -> str:
    label = labelled.label
    parts = [f"{pass_label}: {label.act}", f"problems: {', '.join(label.problems) or 'none'}"]
    if label.problems:
        quote_name = "quote" if correction_labels._quote_is_typed(labelled) else "quote not found"
        parts.append(f"{quote_name}: {correction_labels._quoted(label.quote)}")
    return "; ".join(parts)


def _agent_text_end(agent_text: str) -> str:
    return agent_text if len(agent_text) <= _AGENT_TEXT_CHARS else f"…{agent_text[-_AGENT_TEXT_CHARS:]}"


def _disputed_line(compared: _ComparedUnit) -> str:
    unit = compared.first.unit
    first_pass_label, second_pass_label = _PASS_LABELS
    return " | ".join([
        f"{unit.file.literal_path} line {unit.line} unit {unit.index}",
        _label_field(first_pass_label, compared.first),
        _label_field(second_pass_label, correction_labels._LabelledUnit(unit, compared.second)),
        f"agent text: {correction_labels._quoted(_agent_text_end(unit.agent_text))}",
        *correction_labels._reply_fields(unit),
    ])


def _run_compare(args: argparse.Namespace) -> None:
    correction_labels._refuse_negative_page(args.page)
    classification = correction_labels._classify_batches(args, correction_labels._ALL_PASSES)
    batch_plan = classification.batch_plan
    first_outcomes, second_outcomes = correction_labels._outcomes_by_pass(classification.outcomes)
    exit_status = correction_labels._exit_status([outcome.status for outcome in classification.outcomes])
    batches_lines = [
        f"{pass_label} pass"
        f" {correction_labels._batches_text(Counter(outcome.status for outcome in outcomes), batch_plan)};"
        f" {correction_labels._line_counts_text(batch_plan)}"
        for pass_label, outcomes in zip(_PASS_LABELS, (first_outcomes, second_outcomes), strict=True)
    ]
    lines = [
        *correction_labels._both_passes_heading_lines(
            first_outcomes, second_outcomes, classification.unreadable_file_count,
        ),
        *batches_lines,
        *correction_labels._model_lines(first_outcomes, second_outcomes),
    ]
    # A stopped batch gives no labels, so its units would count as unlabelled even when the pass labelled them.
    if exit_status != correction_labels._EXIT_STOPPED:
        compared_units, left_out_counts = _compare_units(first_outcomes, second_outcomes)
        lines = correction_labels._paged_lines(
            "disputed",
            [*lines, *_count_lines(compared_units, left_out_counts), *_summary_lines(compared_units)],
            [_disputed_line(compared) for compared in compared_units if compared.is_disputed],
            args.page,
        )
    correction_labels._print_lines(lines)
    # The harness's redaction hook does not run on a command that exits non-zero, and `compare` prints message text.
    if exit_status == correction_labels._EXIT_STOPPED:
        sys.exit(exit_status)


def _add_compare_action(actions: argparse._SubParsersAction) -> None:
    """Attach `compare` to the action object of the correction-labels subparser. Its `func` default replaces the
    command's own.
    """
    p_compare = actions.add_parser(
        correction_labels._COMPARE_ACTION,
        help="Print where the two labeling passes dispute a reply's problems, and what both flagged.",
    )
    correction_labels._add_file_arguments(p_compare)
    p_compare.add_argument(
        "--page",
        type=int,
        default=1,
        metavar="K",
        help="The page of disputed replies to print, from 1. Page 0 prints no disputed reply.",
    )
    p_compare.set_defaults(func=_run_compare)
