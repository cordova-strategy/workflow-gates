"""ask-new-dependency-disclosure.sh does not import a module from the directory the hook runs in."""
from __future__ import annotations

from pathlib import Path

import pytest
from helpers import HOOKS_DIR, run_hook_reason, write_input
from shadow_module import plant_shadow_module


# linecache covers the interpreter probe, json the manifest helper.
@pytest.mark.parametrize("module_name", ["linecache", "json"])
def test_module_in_the_session_directory_is_not_imported(
    isolated_home: Path, tmp_path: Path, module_name: str
) -> None:
    manifest = tmp_path / "package.json"
    manifest.write_text('{"dependencies":{}}')
    session_directory = tmp_path / "session"
    session_directory.mkdir()
    import_record = plant_shadow_module(session_directory, module_name)
    payload = write_input(str(manifest), content='{"dependencies":{"lodash":"^4.0.0"}}')

    reason = run_hook_reason(
        HOOKS_DIR / "ask-new-dependency-disclosure.sh",
        payload,
        cwd=session_directory,
        home=isolated_home,
        extra_env={"PYTHONPATH": ":"},
    )

    assert not import_record.exists()
    assert reason is not None
    assert "lodash@^4.0.0" in reason
