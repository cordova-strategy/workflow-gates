"""Contract tests for helpers.project_slug against the shared SLUG_PAIRS."""
from __future__ import annotations

import pytest
from helpers import SLUG_PAIRS, project_slug


class TestProjectSlugHelper:
    @pytest.mark.parametrize(("worktree_path", "expected_name"), SLUG_PAIRS)
    def test_the_helper_names_each_shared_pair(self, worktree_path, expected_name):
        assert project_slug(worktree_path) == expected_name
