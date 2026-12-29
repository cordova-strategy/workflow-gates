"""scope.py's --projects keywords on _add_project_scope_args."""
import argparse

from transcript_analysis import scope

from .conftest import _option_help


class TestAddProjectScopeArgsProjectsKeywords:
    def test_a_caller_that_omits_both_keywords_keeps_the_machine_wide_default_and_no_projects_help(self):
        parser = argparse.ArgumentParser()
        scope._add_project_scope_args(parser)
        assert parser.get_default("projects") == "*"
        assert _option_help(parser, "--projects") is None

    def test_repo_scope_default_leaves_projects_unset_so_a_bare_run_differs_from_an_explicit_glob(self):
        parser = argparse.ArgumentParser()
        scope._add_project_scope_args(parser, repo_scope_default=True)
        assert parser.parse_args([]).projects is None
        assert parser.parse_args(["--projects", "*"]).projects == "*"

    def test_projects_help_keyword_sets_the_projects_help(self):
        parser = argparse.ArgumentParser()
        scope._add_project_scope_args(parser, projects_help="Select a caller-specific glob.")
        assert _option_help(parser, "--projects") == "Select a caller-specific glob."
