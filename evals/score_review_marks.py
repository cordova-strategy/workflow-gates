#!/usr/bin/env python3
"""Review marks eval scorer: compares each arm's recorded verdicts with the marks in the keys. No model call.

The unit is the case, scored by the majority verdict over its parsed reps. evals/README.md's "Review marks eval"
section holds the usage.
"""
from __future__ import annotations

import argparse
import sys
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path

import review_marks_store as store
from review_bench.analysis import bootstrap_interval

DISPOSITION_ADDRESS = "ADDRESS"
DISPOSITION_DEFER = "DEFER"
# The report prints these two fields as written, so each takes only these values.
TIERS = ("fix", "fix-hedged", "not-fyi", "not-should-not-raise")
STRATA = ("A", "C", "D")


class ScoringError(Exception):
    """The results cannot be scored as asked."""


@dataclass(frozen=True)
class Key:
    mark: str
    tier: str
    label_flags: tuple[str, ...]
    stratum: str
    logged_disposition: str
    project: str
    cluster: str


@dataclass
class ArmResults:
    name: str
    model: str = ""
    rule_sha256: str = ""
    # Parsed verdicts per case that has any record.
    verdicts: dict[str, list[str]] = field(default_factory=dict)
    resolved_model: str | None = None
    # The `unruled_prompt_sha256` values of each case's answered records.
    unruled_prompts: dict[str, set[str | None]] = field(default_factory=dict)
    runs: Counter[str] = field(default_factory=Counter)
    results_without_key: int = 0

    def majority(self, case_id: str) -> str | None:
        """None for a case with no parsed verdict or a tie."""
        counts = Counter(self.verdicts.get(case_id, ()))
        if counts[store.MARK_FIX] == counts[store.MARK_NOT]:
            return None
        return max(store.MARKS, key=counts.__getitem__)


def load_key(ref: store.CaseRef) -> Key:
    record = store.read_json_object(ref.directory(store.KEYS_DIR_NAME) / "key.json")
    texts = {name: record.get(name) for name in ("mark", "tier", "stratum", "logged_disposition", "project", "cluster")}
    flags = record.get("label_flags")
    if (
        not all(isinstance(value, str) for value in texts.values())
        or not isinstance(flags, list) or not all(isinstance(flag, str) for flag in flags)
        or texts["mark"] not in store.MARKS
        or texts["tier"] not in TIERS
        or texts["stratum"] not in STRATA
        or texts["logged_disposition"] not in (DISPOSITION_ADDRESS, DISPOSITION_DEFER)
    ):
        raise ValueError("key.json lacks a field or holds an unknown value")
    return Key(label_flags=tuple(flags), **texts)


def load_keys(roots: list[Path]) -> tuple[dict[str, tuple[store.CaseRef, Key]], int]:
    """(case ID to its key, count of unreadable keys)."""
    keys: dict[str, tuple[store.CaseRef, Key]] = {}
    unreadable = 0
    for ref in store.list_cases(roots, store.KEYS_DIR_NAME):
        try:
            keys[ref.label] = (ref, load_key(ref))
        except (OSError, ValueError):
            unreadable += 1
    return keys, unreadable


def label_projects(
    keys: dict[str, tuple[store.CaseRef, Key]], *, show_active_names: bool,
) -> dict[str, tuple[store.CaseRef, Key]]:
    """Swaps each project name for its position, so one account's report does not name another's projects. With
    `show_active_names`, a project that a key under the active config dir names keeps its name."""
    labels: dict[str, str] = {}
    for _ref, key in keys.values():
        labels.setdefault(key.project, f"#{len(labels) + 1}")
    if show_active_names:
        labels.update({key.project: key.project for ref, key in keys.values() if store.is_active_root(ref.root)})
    return {case_id: (ref, replace(key, project=labels[key.project])) for case_id, (ref, key) in keys.items()}


def load_arm(name: str, roots: list[Path], keys: dict[str, tuple[store.CaseRef, Key]]) -> ArmResults:
    arm = ArmResults(name)
    provenance: set[tuple[str, str]] = set()
    resolved_models: set[str | None] = set()
    keyed = {(ref.root, ref.repo_name, ref.item_name) for ref, _key in keys.values()}
    recorded = store.list_cases(roots, f"{store.RESULTS_DIR_NAME}/{name}")
    arm.results_without_key = sum((ref.root, ref.repo_name, ref.item_name) not in keyed for ref in recorded)
    for case_id, (ref, _key) in keys.items():
        records = store.read_results(ref, name)
        if not records:
            continue
        verdicts = arm.verdicts[case_id] = []
        for record in records.values():
            status = store.STATUS_FAILED if record is None else record["status"]
            arm.runs[status] += 1
            if status in store.ANSWERED_STATUSES:
                provenance.add((record["model"], record["rule_sha256"]))
                resolved_models.add(record.get("resolved_model"))
                arm.unruled_prompts.setdefault(case_id, set()).add(record.get("unruled_prompt_sha256"))
            if status == store.STATUS_OK:
                verdicts.append(record["verdict"])
    if not provenance:
        raise ScoringError(f"arm {name} has no answered result for any keyed case")
    if len(provenance) > 1:
        raise ScoringError(f"arm {name} mixes results from more than one model or rule")
    if len(resolved_models) > 1:
        raise ScoringError(f"arm {name} mixes answers from more than one resolved model")
    ((arm.model, arm.rule_sha256),) = provenance
    (arm.resolved_model,) = resolved_models
    return arm


def _logged_verdict(key: Key) -> str:
    return store.MARK_FIX if key.logged_disposition == DISPOSITION_ADDRESS else store.MARK_NOT


def _rate(correct: int, total: int) -> str:
    return "n/a" if total == 0 else f"{correct}/{total} ({100 * correct / total:.1f}%)"


def _accuracy(cases: Sequence[tuple[str, Key]], predict: Callable[[str, Key], str | None]) -> str:
    return _rate(sum(predict(case_id, key) == key.mark for case_id, key in cases), len(cases))


def _group_row(label: str, cases: Sequence[tuple[str, Key]], arm: ArmResults) -> str:
    cells = []
    for mark in store.MARKS:
        marked = [(case_id, key) for case_id, key in cases if key.mark == mark]
        cells.append(
            f"mark={mark}: arm {_accuracy(marked, lambda case_id, _key: arm.majority(case_id))}, "
            f"always-fix {_accuracy(marked, lambda _case_id, _key: store.MARK_FIX)}, "
            f"logged {_accuracy(marked, lambda _case_id, key: _logged_verdict(key))}"
        )
    return f"    {label} | {' | '.join(cells)}"


def _set_report(title: str, cases: Sequence[tuple[str, Key]], arm: ArmResults) -> list[str]:
    scored = [(case_id, key) for case_id, key in cases if arm.majority(case_id) is not None]
    repeated = [arm.verdicts[case_id] for case_id, _key in cases if len(arm.verdicts.get(case_id, ())) >= 2]
    unanimous = sum(len(set(verdicts)) == 1 for verdicts in repeated)
    lines = [
        f"  {title}, {len(scored)} scored",
        f"    stability: {unanimous} of {len(repeated)} cases with 2 or more parsed reps gave one verdict on every rep",
        _group_row("all", scored, arm),
    ]
    for name in ("tier", "stratum", "project"):
        for value in sorted({getattr(key, name) for _case_id, key in scored}):
            group = [(case_id, key) for case_id, key in scored if getattr(key, name) == value]
            lines.append(_group_row(f"{name}={value}", group, arm))
    for project in sorted({key.project for _case_id, key in scored}):
        rest = [(case_id, key) for case_id, key in scored if key.project != project]
        lines.append(_group_row(f"without project={project}", rest, arm))
    return lines


def _arm_report(arm: ArmResults, sets: Sequence[tuple[str, str, list[tuple[str, Key]]]]) -> list[str]:
    every_case = sets[-1][2]
    without_result = sum(case_id not in arm.verdicts for case_id, _key in every_case)
    without_parsed = sum(arm.verdicts.get(case_id) == [] for case_id, _key in every_case)
    scored = sum(arm.majority(case_id) is not None for case_id, _key in every_case)
    tied = len(every_case) - without_result - without_parsed - scored
    failed = arm.runs[store.STATUS_FAILED] + arm.runs[store.STATUS_TIMEOUT]
    lines = [
        f"arm {arm.name}: model {arm.model}, rule {arm.rule_sha256[:12]}",
        f"  runs: {arm.runs[store.STATUS_OK]} parsed, {arm.runs[store.STATUS_UNPARSED]} unparsed, "
        f"{failed} failed or timed out",
        f"  cases: {len(every_case)} keyed, {scored} scored, {without_result} without a result, "
        f"{without_parsed} without a parsed rep, {tied} tied",
        f"  results without a readable key: {arm.results_without_key}",
    ]
    for _short_name, title, cases in sets:
        lines.append("")
        lines.extend(_set_report(title, cases, arm))
    return lines


def _paired_line(mark: str, cases: Sequence[tuple[str, Key]], first: ArmResults, second: ArmResults) -> str:
    marked = {case_id: key for case_id, key in cases if key.mark == mark}
    if not marked:
        return f"  mark={mark}: no cases"
    first_right = {case_id: first.majority(case_id) == mark for case_id in marked}
    second_right = {case_id: second.majority(case_id) == mark for case_id in marked}

    def difference(case_ids: Sequence[str]) -> float:
        return 100 * sum(second_right[case_id] - first_right[case_id] for case_id in case_ids) / len(case_ids)

    interval = bootstrap_interval(
        list(marked), difference, cluster_by_defect={case_id: key.cluster for case_id, key in marked.items()},
    )
    interval_text = (
        "interval not available (fewer than two clusters)" if interval is None
        else f"95% interval [{interval[0]:+.1f}, {interval[1]:+.1f}] pp"
    )
    only_second = sum(second_right[case_id] and not first_right[case_id] for case_id in marked)
    only_first = sum(first_right[case_id] and not second_right[case_id] for case_id in marked)
    return (
        f"  mark={mark}: {first.name} {_rate(sum(first_right.values()), len(marked))}, "
        f"{second.name} {_rate(sum(second_right.values()), len(marked))}, "
        f"difference {difference(list(marked)):+.1f} pp, {interval_text}, "
        f"only {second.name} right {only_second}, only {first.name} right {only_first}"
    )


def _paired_report(set_name: str, cases: Sequence[tuple[str, Key]], first: ArmResults, second: ArmResults) -> list[str]:
    scored_in_both = [
        (case_id, key) for case_id, key in cases
        if first.majority(case_id) is not None and second.majority(case_id) is not None
    ]
    common = [
        (case_id, key) for case_id, key in scored_in_both
        if first.unruled_prompts[case_id] == second.unruled_prompts[case_id]
    ]
    clusters = len({key.cluster for _case_id, key in common})
    unequal_reps = sum(len(first.verdicts[case_id]) != len(second.verdicts[case_id]) for case_id, _key in common)
    return [
        f"paired comparison, {second.name} minus {first.name}, {set_name}: "
        f"{len(common)} cases in both arms, {clusters} clusters, "
        f"{len(scored_in_both) - len(common)} left out because more than the rule differed, "
        f"{unequal_reps} with unequal parsed reps",
        *(_paired_line(mark, common, first, second) for mark in store.MARKS),
    ]


def build_report(arm_names: Sequence[str], *, show_project_names: bool) -> str:
    roots = store.discover_roots()
    keys, unreadable_keys = load_keys(roots)
    keys = label_projects(keys, show_active_names=show_project_names)
    arms = [load_arm(name, roots, keys) for name in arm_names]
    every_case = [(case_id, key) for case_id, (_ref, key) in keys.items()]
    sets = (
        ("primary set", "primary set (cases with no label flags)",
         [(case_id, key) for case_id, key in every_case if not key.label_flags]),
        ("secondary set", "secondary set (all cases)", every_case),
    )
    lines = [
        "DO NOT PUBLISH: no figure below is publishable, with or without project names.",
        f"keys skipped as unreadable: {unreadable_keys}",
    ]
    if len({(arm.model, arm.resolved_model) for arm in arms}) > 1:
        lines.append("note: the arms used different models, so a difference is not the rule's alone")
    for arm in arms:
        lines.append("")
        lines.extend(_arm_report(arm, sets))
    if len(arms) == 2:
        for set_name, _title, cases in sets:
            lines.append("")
            lines.extend(_paired_report(set_name, cases, *arms))
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument(
        "--arm", action="append", required=True,
        help="arm label to score; give two for a paired comparison of the second against the first",
    )
    parser.add_argument(
        "--show-project-names", action="store_true",
        help="name the projects of keys stored under the active config dir; other projects stay numbered",
    )
    arguments = parser.parse_args(argv)
    arm_names = arguments.arm
    if len(arm_names) > 2 or len(set(arm_names)) != len(arm_names) or not all(map(store.is_arm_label, arm_names)):
        print("give one arm label, or two different ones", file=sys.stderr)
        return 2
    try:
        print(build_report(arm_names, show_project_names=arguments.show_project_names))
    except ScoringError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except OSError as exc:
        print(store.os_error_message(exc), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
