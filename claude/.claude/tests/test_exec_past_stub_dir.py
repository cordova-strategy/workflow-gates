from __future__ import annotations

import subprocess
from pathlib import Path

from helpers import exec_past_stub_dir, write_prewarmed_stub


def test_handed_off_binary_finds_itself_on_path_instead_of_the_stub(tmp_path: Path) -> None:
    wrapper_bin = tmp_path / "wrapper-bin"
    wrapper_bin.mkdir()
    stub_bin = tmp_path / "stub-bin"
    stub_bin.mkdir()
    path_searching_binary = write_prewarmed_stub(
        wrapper_bin / "stubbed-tool", "#!/bin/bash\ncommand -v stubbed-tool\nprintf '%s\\n' \"$@\"\n"
    )
    stub = write_prewarmed_stub(
        stub_bin / "stubbed-tool", f"#!/bin/bash\n{exec_past_stub_dir(str(path_searching_binary))}"
    )

    completed = subprocess.run(
        [str(stub), "-f", "two words", "*"],
        env={"PATH": f"{stub.parent}:{path_searching_binary.parent}:/usr/bin:/bin"},
        capture_output=True,
        text=True,
        check=True,
    )

    assert completed.stdout.splitlines() == [str(path_searching_binary), "-f", "two words", "*"]
