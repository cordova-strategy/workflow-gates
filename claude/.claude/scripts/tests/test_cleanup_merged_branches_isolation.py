from __future__ import annotations

from pathlib import Path

from shadow_module import plant_shadow_module

from ._branch_records_helpers import (
    pinned_script_env_base,  # noqa: F401 -- an autouse fixture that applies to every test here
)
from ._command_shim_helpers import _shimmed_env
from ._git_worktree_helpers import _make_feature_branch, _make_repo_with_remote
from .test_cleanup_merged_branches import _gh_shim_source, _run_script


def test_cleanup_merged_branches_does_not_import_the_repositorys_json_module(tmp_path: Path) -> None:
    local, _ = _make_repo_with_remote(tmp_path)
    _make_feature_branch(local, "feat/shadowed")
    import_record = plant_shadow_module(local, "json")
    env = _shimmed_env(tmp_path, _gh_shim_source({"feat/shadowed": {"number": 1, "mergedAt": "2026-05-01"}}))

    result = _run_script(local, env, ["--dry-run"])

    assert not import_record.exists()
    assert result.returncode == 0, result.stderr
    assert "PR #1, merged 2026-05-01" in result.stdout
