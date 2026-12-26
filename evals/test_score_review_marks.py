"""Tests for the review-marks scorer, over synthetic keys and results."""
from __future__ import annotations

import json
from pathlib import Path

import pytest
import score_review_marks
from review_marks_test_helpers import key_path, result_path, use_two_roots, write_key, write_result


class Store:
    def __init__(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        self.root, self.other_root = use_two_roots(monkeypatch, tmp_path)

    def add(
        self, item: str, *verdicts: str | None, arm: str = "arm-a", root: Path | None = None, repo_dir: str = "repo-dir",
        **key_fields,
    ) -> None:
        root = root or self.root
        write_key(root, repo_dir, item, **key_fields)
        for rep, verdict in enumerate(verdicts, start=1):
            write_result(root, arm, repo_dir, item, rep, verdict, status="ok" if verdict else "unparsed")


@pytest.fixture
def store(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Store:
    return Store(tmp_path, monkeypatch)


def report(capsys, *arms: str, show_project_names: bool = False) -> str:
    argv = [argument for arm in arms or ("arm-a",) for argument in ("--arm", arm)]
    if show_project_names:
        argv.append("--show-project-names")
    assert score_review_marks.main(argv) == 0
    return capsys.readouterr().out


def section(text: str, heading: str) -> str:
    start = text.index(heading)
    return text[start:].split("\n\n", 1)[0]


def row(text: str, label: str) -> str:
    (match,) = [line for line in text.splitlines() if line.strip().startswith(f"{label} |")]
    return " ".join(match.split())


class TestCaseScoring:
    def test_a_case_counts_once_by_its_majority_over_reps(self, store, capsys):
        store.add("item-01", "fix", "not", "fix", mark="fix", logged_disposition="ADDRESS")
        store.add("item-02", "fix", mark="not", tier="not-fyi", logged_disposition="DEFER")

        primary = section(report(capsys), "primary set")

        assert row(primary, "all") == (
            "all | mark=fix: arm 1/1 (100.0%), always-fix 1/1 (100.0%), logged 1/1 (100.0%) "
            "| mark=not: arm 0/1 (0.0%), always-fix 0/1 (0.0%), logged 1/1 (100.0%)"
        )

    def test_the_majority_wins_over_the_first_and_last_reps(self, store, capsys):
        store.add("item-01", "fix", "not", "not", "not", "fix", mark="not")

        primary = section(report(capsys), "primary set")

        assert "mark=not: arm 1/1 (100.0%)" in row(primary, "all")

    def test_the_logged_baseline_follows_the_logged_disposition_against_the_mark(self, store, capsys):
        store.add("item-01", "fix", mark="fix", logged_disposition="DEFER")
        store.add("item-02", "not", mark="not", logged_disposition="ADDRESS")

        primary = section(report(capsys), "primary set")

        assert row(primary, "all") == (
            "all | mark=fix: arm 1/1 (100.0%), always-fix 1/1 (100.0%), logged 0/1 (0.0%) "
            "| mark=not: arm 1/1 (100.0%), always-fix 0/1 (0.0%), logged 0/1 (0.0%)"
        )

    def test_tied_unanswered_and_missing_cases_are_excluded_and_counted(self, store, capsys):
        store.add("item-01", "fix")
        store.add("item-02", "fix", "not")
        store.add("item-03", None, None)
        store.add("item-04")

        text = report(capsys)

        assert "cases: 4 keyed, 1 scored, 1 without a result, 1 without a parsed rep, 1 tied" in text
        assert "runs: 3 parsed, 2 unparsed, 0 failed or timed out" in text

    def test_tied_and_no_verdict_cases_stay_out_of_the_set_count_and_rows_but_not_out_of_stability(
        self, store, capsys,
    ):
        store.add("item-01", "fix", mark="fix", logged_disposition="ADDRESS")
        store.add("item-02", "fix", "not", mark="fix", logged_disposition="ADDRESS")
        store.add("item-03", None, mark="fix", logged_disposition="ADDRESS")

        primary = section(report(capsys), "primary set")

        assert "primary set (cases with no label flags), 1 scored" in primary
        assert row(primary, "all") == (
            "all | mark=fix: arm 1/1 (100.0%), always-fix 1/1 (100.0%), logged 1/1 (100.0%) "
            "| mark=not: arm n/a, always-fix n/a, logged n/a"
        )
        assert "stability: 0 of 1 cases with 2 or more parsed reps gave one verdict on every rep" in primary

    def test_flagged_cases_are_left_out_of_the_primary_set_only(self, store, capsys):
        store.add("item-01", "fix", mark="fix")
        store.add("item-02", "not", mark="fix", label_flags=["flag-a"])

        text = report(capsys)

        assert "mark=fix: arm 1/1 (100.0%)" in row(section(text, "primary set"), "all")
        assert "mark=fix: arm 1/2 (50.0%)" in row(section(text, "secondary set"), "all")

    def test_groups_and_leave_one_project_out_cover_every_root(self, store, capsys):
        store.add("item-01", "fix", mark="fix", project="project-alpha", tier="fix", stratum="A")
        store.add(
            "item-01", "not", root=store.other_root, mark="fix", project="project-beta", tier="fix-hedged",
            stratum="C",
        )

        primary = section(report(capsys), "primary set")

        assert "mark=fix: arm 1/1" in row(primary, "tier=fix")
        assert "mark=fix: arm 0/1" in row(primary, "tier=fix-hedged")
        assert "mark=fix: arm 0/1" in row(primary, "stratum=C")
        assert "mark=fix: arm 1/1" in row(primary, "project=#1")
        assert "mark=fix: arm 0/1" in row(primary, "project=#2")
        assert "mark=fix: arm 0/1" in row(primary, "without project=#1")
        assert "mark=not: arm n/a" in row(primary, "tier=fix")

    def test_no_project_name_is_printed_by_default(self, store, capsys):
        store.add("item-01", "fix", project="SECRET-ALPHA")
        store.add("item-01", "fix", root=store.other_root, project="SECRET-BETA")

        text = report(capsys)

        assert "SECRET-ALPHA" not in text
        assert "SECRET-BETA" not in text

    def test_show_project_names_names_only_the_active_config_dirs_projects(self, store, capsys):
        store.add("item-01", "fix", mark="fix", project="project-alpha")
        store.add("item-01", "fix", root=store.other_root, mark="fix", project="SECRET-BETA")

        text = report(capsys, show_project_names=True)

        primary = section(text, "primary set")
        assert "mark=fix: arm 1/1" in row(primary, "project=project-alpha")
        assert "mark=fix: arm 1/1" in row(primary, "project=#2")
        assert "SECRET-BETA" not in text

    def test_with_the_second_config_dir_active_only_its_projects_are_named_under_the_same_numbers(
        self, store, capsys, monkeypatch,
    ):
        store.add("item-01", "fix", mark="fix", project="SECRET-ALPHA")
        store.add("item-01", "not", root=store.other_root, mark="fix", project="project-beta")
        monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(store.other_root))

        text = report(capsys, show_project_names=True)

        primary = section(text, "primary set")
        assert "mark=fix: arm 1/1" in row(primary, "project=#1")
        assert "mark=fix: arm 0/1" in row(primary, "project=project-beta")
        assert "SECRET-ALPHA" not in text

    def test_the_output_says_its_figures_are_not_publishable(self, store, capsys):
        store.add("item-01", "fix")

        first_line = report(capsys).splitlines()[0]

        assert first_line == "DO NOT PUBLISH: no figure below is publishable, with or without project names."

    def test_stability_counts_cases_whose_parsed_reps_all_agree(self, store, capsys):
        store.add("item-01", "fix", "fix", "fix")
        store.add("item-02", "fix", "fix", "not")
        store.add("item-03", "fix")

        primary = section(report(capsys), "primary set")

        assert "stability: 1 of 2 cases with 2 or more parsed reps gave one verdict on every rep" in primary

    def test_output_carries_no_repo_path_cluster_or_repo_directory(self, store, capsys):
        store.add("item-01", "fix", cluster="SECRET-CLUSTER", repo="/nonexistent/SECRET-REPO")
        store.add("item-01", "not", arm="arm-b")

        text = report(capsys, "arm-a", "arm-b")

        for private in ("SECRET-CLUSTER", "SECRET-REPO", "repo-dir", str(store.root)):
            assert private not in text


class TestPairedComparison:
    def test_the_difference_and_discordant_counts_cover_cases_scored_in_both_arms(self, store, capsys):
        for number, (first, second, cluster) in enumerate(
            [("not", "fix", "c1"), ("not", "fix", "c1"), ("fix", "fix", "c2"), ("fix", "fix", "c3")], start=1,
        ):
            item = f"item-{number:02d}"
            store.add(item, first, mark="fix", cluster=cluster)
            store.add(item, second, arm="arm-b", mark="fix", cluster=cluster)
        store.add("item-05", "fix", mark="fix", cluster="c4")

        paired = section(report(capsys, "arm-a", "arm-b"), "paired comparison, arm-b minus arm-a, primary set")

        assert "4 cases in both arms, 3 clusters" in paired
        fix_line = next(line for line in paired.splitlines() if "mark=fix" in line)
        assert "arm-a 2/4 (50.0%), arm-b 4/4 (100.0%), difference +50.0 pp" in fix_line
        assert "only arm-b right 2, only arm-a right 0" in fix_line
        assert "95% interval [+0.0, +100.0] pp" in fix_line
        assert "mark=not: no cases" in paired

    def test_a_first_arm_that_wins_more_cases_gives_a_negative_difference(self, store, capsys):
        for number, (first, second) in enumerate(
            [("fix", "not"), ("fix", "not"), ("not", "fix"), ("fix", "fix")], start=1,
        ):
            item = f"item-{number:02d}"
            store.add(item, first, mark="fix", cluster=f"c{number}")
            store.add(item, second, arm="arm-b", mark="fix", cluster=f"c{number}")

        paired = section(report(capsys, "arm-a", "arm-b"), "paired comparison, arm-b minus arm-a, primary set")

        fix_line = next(line for line in paired.splitlines() if "mark=fix" in line)
        assert "arm-a 3/4 (75.0%), arm-b 2/4 (50.0%), difference -25.0 pp" in fix_line
        assert "only arm-b right 1, only arm-a right 2" in fix_line

    def test_a_not_case_the_second_arm_gets_right_counts_for_it(self, store, capsys):
        store.add("item-01", "fix", mark="not")
        store.add("item-01", "not", arm="arm-b", mark="not")

        paired = section(report(capsys, "arm-a", "arm-b"), "paired comparison, arm-b minus arm-a, primary set")

        not_line = next(line for line in paired.splitlines() if "mark=not" in line)
        assert "arm-a 0/1 (0.0%), arm-b 1/1 (100.0%), difference +100.0 pp" in not_line
        assert "only arm-b right 1, only arm-a right 0" in not_line

    def test_cases_sharing_one_cluster_give_no_interval(self, store, capsys):
        for number, second in enumerate(["fix", "fix", "not"], start=1):
            item = f"item-{number:02d}"
            store.add(item, "not", mark="fix", cluster="c1")
            store.add(item, second, arm="arm-b", mark="fix", cluster="c1")

        assert "interval not available (fewer than two clusters)" in report(capsys, "arm-a", "arm-b")

    def test_flagged_cases_enter_the_secondary_paired_figures_only(self, store, capsys):
        store.add("item-01", "fix", mark="fix", cluster="c1")
        store.add("item-01", "fix", arm="arm-b", mark="fix", cluster="c1")
        store.add("item-02", "not", mark="fix", cluster="c2", label_flags=["flag-a"])
        store.add("item-02", "fix", arm="arm-b", mark="fix", cluster="c2", label_flags=["flag-a"])

        text = report(capsys, "arm-a", "arm-b")

        primary = section(text, "paired comparison, arm-b minus arm-a, primary set")
        assert "arm-a 1/1 (100.0%), arm-b 1/1 (100.0%), difference +0.0 pp" in primary
        secondary = section(text, "paired comparison, arm-b minus arm-a, secondary set")
        assert "arm-a 1/2 (50.0%), arm-b 2/2 (100.0%), difference +50.0 pp" in secondary

    def test_a_case_sent_with_other_text_in_the_second_arm_is_left_out_of_the_pair_and_counted(self, store, capsys):
        for item in ("item-01", "item-02"):
            store.add(item, "not", mark="fix")
            store.add(item, "fix", arm="arm-b", mark="fix")
        write_result(store.root, "arm-b", "repo-dir", "item-02", 1, "fix", unruled_prompt_sha256="d" * 64)

        paired = section(report(capsys, "arm-a", "arm-b"), "paired comparison, arm-b minus arm-a, primary set")

        assert "1 cases in both arms, 1 clusters, 1 left out because more than the rule differed" in paired
        assert "arm-a 0/1 (0.0%), arm-b 1/1 (100.0%)" in paired

    def test_a_common_case_with_unequal_parsed_reps_is_counted(self, store, capsys):
        store.add("item-01", "fix", "fix", "fix")
        store.add("item-01", "fix", arm="arm-b")
        store.add("item-02", "fix", None)
        store.add("item-02", "fix", arm="arm-b")

        paired = section(report(capsys, "arm-a", "arm-b"), "paired comparison, arm-b minus arm-a, primary set")

        assert "2 cases in both arms, 1 clusters, 0 left out because more than the rule differed, " in paired
        assert "1 with unequal parsed reps" in paired


class TestRefusals:
    @pytest.mark.parametrize(
        "fields", [{"model": "model-y"}, {"rule_sha256": "b" * 64}, {"resolved_model": "model-y-resolved"}],
        ids=["model", "rule", "resolved-model"],
    )
    def test_an_arm_holding_two_models_or_rules_is_refused(self, store, capsys, fields):
        store.add("item-01", "fix")
        write_result(store.root, "arm-a", "repo-dir", "item-01", 2, "fix", **fields)

        assert score_review_marks.main(["--arm", "arm-a"]) == 2

        assert "arm-a" in capsys.readouterr().err

    def test_an_arm_with_no_results_is_refused(self, store, capsys):
        store.add("item-01")

        assert score_review_marks.main(["--arm", "arm-a"]) == 2

    @pytest.mark.parametrize(
        "arms", [["a", "b", "c"], ["arm-a", "arm-a"], ["../escape"]], ids=["three", "duplicate", "invalid-label"],
    )
    def test_an_unusable_set_of_arm_labels_is_refused(self, store, capsys, arms):
        store.add("item-01", "fix")

        assert score_review_marks.main([argument for arm in arms for argument in ("--arm", arm)]) == 2

        assert "give one arm label, or two different ones" in capsys.readouterr().err

    def test_a_timed_out_run_counts_as_failed_or_timed_out(self, store, capsys):
        store.add("item-01", "fix")
        write_result(store.root, "arm-a", "repo-dir", "item-01", 2, None, status="timeout")

        assert "runs: 1 parsed, 0 unparsed, 1 failed or timed out" in report(capsys)

    def test_a_filesystem_error_is_reported_without_the_path(self, store, capsys, monkeypatch):
        def refuse(roots: list[Path], tree: str):
            raise PermissionError(13, "Permission denied", "/nonexistent/SECRET-REPO")

        monkeypatch.setattr(score_review_marks.store, "list_cases", refuse)

        assert score_review_marks.main(["--arm", "arm-a"]) == 2

        output = capsys.readouterr()
        assert "PermissionError: Permission denied" in output.err
        assert "SECRET-REPO" not in output.out + output.err

    @pytest.mark.parametrize(
        "change",
        [{"cluster": None}, {"mark": "maybe"}, {"logged_disposition": "ADDRESSS"}],
        ids=["missing-field", "unknown-mark", "unknown-disposition"],
    )
    def test_an_incomplete_or_unknown_valued_key_is_counted_and_left_out(self, store, capsys, change):
        store.add("item-01", "fix")
        store.add("item-02", "fix")
        path = key_path(store.root, "repo-dir", "item-02")
        record = {**json.loads(path.read_text()), **change}
        path.write_text(json.dumps({name: value for name, value in record.items() if value is not None}))

        text = report(capsys)

        assert "keys skipped as unreadable: 1" in text
        assert "results without a readable key: 1" in text

    @pytest.mark.parametrize("field_name", ["resolved_model", "unruled_prompt_sha256"])
    def test_a_record_whose_provenance_field_is_not_text_counts_as_a_failed_run(self, store, capsys, field_name):
        store.add("item-01", "fix")
        write_result(store.root, "arm-a", "repo-dir", "item-01", 2, "fix", **{field_name: ["not", "text"]})

        assert "runs: 1 parsed, 0 unparsed, 1 failed or timed out" in report(capsys)

    @pytest.mark.parametrize("field_name", ["tier", "stratum"])
    def test_an_unknown_tier_or_stratum_from_another_root_leaves_the_key_out_and_is_not_printed(
        self, store, capsys, field_name,
    ):
        store.add("item-01", "fix")
        store.add("item-01", "fix", root=store.other_root, **{field_name: "SECRET-PROJECT-NAME"})

        assert score_review_marks.main(["--arm", "arm-a"]) == 0

        output = capsys.readouterr()
        assert "keys skipped as unreadable: 1" in output.out
        assert "SECRET-PROJECT-NAME" not in output.out + output.err

    @pytest.mark.parametrize(
        "fields",
        [
            {"tier": "fix"}, {"tier": "fix-hedged"}, {"tier": "not-fyi"}, {"tier": "not-should-not-raise"},
            {"stratum": "A"}, {"stratum": "C"}, {"stratum": "D"},
        ],
        ids=lambda fields: "-".join(*fields.items()),
    )
    def test_each_allowed_tier_and_stratum_is_scored(self, store, capsys, fields):
        store.add("item-01", "fix", **fields)

        text = report(capsys)

        assert "keys skipped as unreadable: 0" in text
        ((name, value),) = fields.items()
        assert row(section(text, "primary set"), f"{name}={value}")

    def test_a_record_that_does_not_read_back_counts_as_a_failed_run(self, store, capsys):
        store.add("item-01", "fix")
        result_path(store.root, "arm-a", "repo-dir", "item-01", 2).write_text("{truncated")

        assert "runs: 1 parsed, 0 unparsed, 1 failed or timed out" in report(capsys)

    @pytest.mark.parametrize(
        "fields", [{"model": "model-y"}, {"resolved_model": "model-y-resolved"}], ids=["model", "resolved-model"],
    )
    def test_arms_run_on_different_models_are_flagged(self, store, capsys, fields):
        store.add("item-01", "fix")
        write_result(store.root, "arm-b", "repo-dir", "item-01", 1, "fix", **fields)

        assert "note: the arms used different models" in report(capsys, "arm-a", "arm-b")

    def test_arms_run_on_one_model_are_not_flagged(self, store, capsys):
        store.add("item-01", "fix")
        store.add("item-01", "fix", arm="arm-b")

        assert "note:" not in report(capsys, "arm-a", "arm-b")
