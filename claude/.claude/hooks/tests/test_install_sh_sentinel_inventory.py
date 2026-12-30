"""Tests for the REPO_MARKER_INVENTORY array and report_sentinel_inventory in
install.sh."""
from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest
from _config import schema

from .conftest import _write_repo_optout

_INSTALL_SH = Path(__file__).resolve().parents[4] / "install.sh"
_CONFIG_SH = Path(__file__).resolve().parents[1] / "_config.sh"
_BASH = shutil.which("bash") or "/bin/bash"

_OPT_INS_START = "# INSTALL_TEST_FIXTURE: machine-level-opt-ins — start\n"
_OPT_INS_END = "# INSTALL_TEST_FIXTURE: machine-level-opt-ins — end"
_INVENTORY_START = "# INSTALL_TEST_FIXTURE: sentinel-inventory — start\n"
_INVENTORY_END = "# INSTALL_TEST_FIXTURE: sentinel-inventory — end"


def _extract_block(start_marker: str, end_marker: str, must_contain: str) -> str:
    """Delimited extraction by marker comment, not shell-syntax matching --
    same strategy as every other test_install_sh_*.py file, so a future
    reorder can't silently pick up the wrong text while the test keeps
    passing."""
    install_text = _INSTALL_SH.read_text()
    start = install_text.find(start_marker)
    assert start != -1, f"{start_marker!r} not found in {_INSTALL_SH}"
    end = install_text.find(end_marker, start)
    assert end != -1, f"{end_marker!r} not found after start marker in {_INSTALL_SH}"
    block = install_text[start + len(start_marker) : end]
    assert must_contain in block, (
        f"extracted block is missing {must_contain!r}; markers in {_INSTALL_SH} "
        f"are probably misplaced. Got: {block!r}"
    )
    return block


def _extract_inventory_block() -> str:
    """REPO_MARKER_INVENTORY + report_sentinel_inventory (and their small
    helpers) -- self-contained apart from _config.sh, which every caller
    below sources first (see _config_sh_prelude)."""
    return _extract_block(_INVENTORY_START, _INVENTORY_END, "REPO_MARKER_INVENTORY=(")


def _repo_marker_inventory_rows(tmp_path: Path) -> list[str]:
    """The rows of REPO_MARKER_INVENTORY as bash evaluates the array, one string per element."""
    home = tmp_path / "home"
    home.mkdir()
    repo = tmp_path / "repo"
    repo.mkdir()
    script = (
        "set -e\n"
        + _extract_inventory_block()
        + '\nprintf \'%s\\n\' "${REPO_MARKER_INVENTORY[@]}"\n'
    )
    result = subprocess.run(
        [_BASH, "-c", script],
        capture_output=True,
        text=True,
        check=False,
        env=_base_env(home, repo),
    )
    assert result.returncode == 0, f"stderr={result.stderr!r}"
    return result.stdout.splitlines()


def _extract_opt_ins_and_inventory_blocks() -> str:
    """configure_machine_level_opt_ins (machine-level-opt-ins block) plus
    the reporter (sentinel-inventory block) -- needed together for any test
    exercising configure_machine_level_opt_ins's real prompting behavior
    followed by a report of what it just wrote."""
    opt_ins = _extract_block(_OPT_INS_START, _OPT_INS_END, "configure_machine_level_opt_ins")
    inventory = _extract_block(_INVENTORY_START, _INVENTORY_END, "REPO_MARKER_INVENTORY=(")
    return opt_ins + "\n" + inventory


def _config_sh_prelude() -> str:
    """install.sh's bash-floor-check block's own `. "$REPO_DIR/claude/.claude/hooks/_config.sh"`
    line, sourced the real (not extracted) file at its absolute test-time
    path -- every test below that touches configure_machine_level_opt_ins
    or report_sentinel_inventory needs this, since both now read
    _CONFIG_SCHEMA_FILE and call _config_value/_config_set/_lib_config_dir,
    all defined only in _config.sh."""
    return f'. "{_CONFIG_SH}"\n'


def _base_env(home: Path, repo_dir: Path) -> dict:
    env = dict(os.environ)
    env["HOME"] = str(home)
    env["REPO_DIR"] = str(repo_dir)
    env.pop("CLAUDE_CONFIG_DIR", None)
    return env


def _run_report(env: dict) -> subprocess.CompletedProcess:
    script = (
        "set -e\n" + _config_sh_prelude() + _extract_inventory_block() + "\nreport_sentinel_inventory\n"
    )
    return subprocess.run(
        [_BASH, "-c", script],
        capture_output=True,
        text=True,
        check=False,
        env=env,
    )


def _run_report_config_key_directly(
    env: dict, config_sh_path: Path, args: str
) -> subprocess.CompletedProcess:
    """Calls _report_config_key directly, bypassing report_sentinel_inventory's
    own outer `while read < "$_CONFIG_SCHEMA_FILE"` loop -- that loop's own
    redirection fails outright (under `set -e`) when config-keys.psv is
    missing, before ever reaching a per-key _report_config_key call, so
    testing _report_config_key's OWN schema-unreadable branch needs a direct
    call, not a report_sentinel_inventory run."""
    script = f'. "{config_sh_path}"\n' + _extract_inventory_block() + f"\n_report_config_key {args}\n"
    return subprocess.run(
        [_BASH, "-c", script],
        capture_output=True,
        text=True,
        check=False,
        env=env,
    )


class TestBlockOrderingDependency:
    def test_config_sh_sourced_before_configure_call_site_in_file_order(self) -> None:
        """configure_machine_level_opt_ins's body reads $_CONFIG_SCHEMA_FILE
        and calls _config_value/_config_set, all defined only by sourcing
        _config.sh -- install.sh does that once, in its bash-floor-check block at the top of
        the file, well before either function is even defined. Unlike a bash
        array (populated at the point its own assignment runs) a function
        body defers evaluation to call time, so the real risk this test
        pins is a future edit moving the source line below the real
        configure_machine_level_opt_ins call site at the bottom of the
        file: under `set -e` (no `set -u`), `_CONFIG_SCHEMA_FILE` would
        then expand to an empty string, and `done < "$_CONFIG_SCHEMA_FILE"`
        against that empty path aborts the whole script with a redirection
        error rather than silently iterating zero times."""
        install_text = _INSTALL_SH.read_text()
        source_index = install_text.index(
            '. "$REPO_DIR/claude/.claude/hooks/_config.sh"'
        )
        real_call_site_index = install_text.index("\nconfigure_machine_level_opt_ins\n")
        assert source_index < real_call_site_index, (
            "_config.sh must be sourced before configure_machine_level_opt_ins's "
            "real call site, or its schema-driven loop aborts the script"
        )

    def test_report_call_site_follows_configure_call_site_in_file_order(self) -> None:
        """report_sentinel_inventory re-resolves every key's value fresh on
        each call (via _config_value, which re-reads claude-config.toml),
        so a value configure_machine_level_opt_ins just wrote via
        _config_set is only visible to the report if the report runs
        after. Every functional test that exercises both functions
        together hand-assembles its own script as
        "configure_machine_level_opt_ins\\nreport_sentinel_inventory\\n" --
        validating the functions' joint behavior under an order the test
        chose, not install.sh's own real order. This pins that order
        directly against install.sh's own text, the same technique as the
        test above."""
        install_text = _INSTALL_SH.read_text()
        configure_call_site_index = install_text.index("\nconfigure_machine_level_opt_ins\n")
        report_call_site_index = install_text.index("\nreport_sentinel_inventory\n")
        assert configure_call_site_index < report_call_site_index, (
            "configure_machine_level_opt_ins's real call site must precede "
            "report_sentinel_inventory's, or a value the user just opted "
            "into isn't reflected in the same run's report"
        )


class TestSentinelInventoryArray:
    def test_nonzero_entry_count(self, tmp_path: Path) -> None:
        """Both the array declaration and its consumers must be captured
        together by the sentinel-inventory marker block -- install.sh runs
        without `set -u`, so a block missing either half would silently
        iterate zero times rather than erroring. This pins the array itself
        is non-empty in the extracted text.

        Also asserts empty stderr: every row is a double-quoted bash string
        literal, so an unescaped backtick or `$(...)` in a field is live
        command substitution, not inert text. The stderr assertion guards a
        substitution that exits zero but writes to stderr."""
        home = tmp_path / "home"
        home.mkdir()
        repo = tmp_path / "repo"
        repo.mkdir()
        script = (
            "set -e\n"
            + _extract_inventory_block()
            + '\nprintf \'%s\\n\' "${#REPO_MARKER_INVENTORY[@]}"\n'
        )
        result = subprocess.run(
            [_BASH, "-c", script],
            capture_output=True,
            text=True,
            check=False,
            env=_base_env(home, repo),
        )
        assert result.returncode == 0, f"stderr={result.stderr!r}"
        assert result.stderr == "", (
            f"sourcing REPO_MARKER_INVENTORY produced stderr -- likely an "
            f"unescaped backtick or $(...) in a row's field triggering "
            f"command substitution: {result.stderr!r}"
        )
        count = int(result.stdout.strip())
        assert count > 0, "REPO_MARKER_INVENTORY must not be empty"

    def test_every_row_has_exactly_three_pipe_delimited_fields_with_no_surrounding_whitespace(
        self, tmp_path: Path
    ) -> None:
        """The schema comment requires no whitespace around any `|` --
        IFS='|' read -r bakes leading/trailing spaces into a field
        otherwise. REPO_MARKER_INVENTORY carries only the three repo-scope
        committed markers, each a fixed path-template|human-name|docs-anchor
        row with no optional trailing field."""
        rows = _repo_marker_inventory_rows(tmp_path)
        assert rows, "no rows read from the evaluated REPO_MARKER_INVENTORY array"
        for row in rows:
            fields = row.split("|")
            assert len(fields) == 3, f"row {row!r} does not have exactly 3 fields"
            for field in fields:
                assert field == field.strip(), (
                    f"field {field!r} in row {row!r} has leading/trailing whitespace"
                )

    def test_inventory_names_exactly_the_three_repo_markers_and_not_the_retired_optout(
        self, tmp_path: Path
    ) -> None:
        """The evaluated REPO_MARKER_INVENTORY array lists exactly the
        session-title, worktree-optout and worktree-required markers, and no
        `autonomous-shipping-optout` row."""
        path_templates = [row.split("|")[0] for row in _repo_marker_inventory_rows(tmp_path)]
        assert sorted(path_templates) == [
            ".claude/session-title-disabled",
            ".claude/worktree-optout",
            ".claude/worktree-required",
        ]


class TestConfigureMachineLevelOptInsNonInteractiveSnapshot:
    @pytest.mark.parametrize(
        ("planted_filename", "planted_content", "reported_line"),
        [
            pytest.param(
                "pr-cost-disclosure",
                "dollars\n",
                "PR cost disclosure: false (source: default)",
                id="leftover-legacy-file-and-no-config-file",
            ),
            pytest.param(
                "claude-config.toml",
                'pr_cost_disclosure = "dollars"\n',
                "PR cost disclosure: dollars (source: config file)",
                id="config-row",
            ),
        ],
    )
    def test_non_tty_run_leaves_full_home_snapshot_byte_identical(
        self, tmp_path: Path, planted_filename: str, planted_content: str, reported_line: str
    ) -> None:
        """report_sentinel_inventory is read-only by design, and
        configure_machine_level_opt_ins must still no-op under closed
        stdin now that both are schema-driven."""
        home = tmp_path / "home"
        home.mkdir()
        (home / ".claude").mkdir()
        (home / ".claude" / "existing-file.txt").write_text("pre-existing content\n")
        (home / ".claude" / planted_filename).write_text(planted_content)
        repo = tmp_path / "repo"
        repo.mkdir()
        _write_repo_optout(repo)

        def snapshot() -> dict[str, tuple[bool, str | None]]:
            result = {}
            for path in home.rglob("*"):
                rel = str(path.relative_to(home))
                if path.is_file():
                    result[rel] = (True, path.read_bytes().hex())
                else:
                    result[rel] = (False, None)
            return result

        before = snapshot()
        script = (
            "set -e\n"
            + _config_sh_prelude()
            + _extract_opt_ins_and_inventory_blocks()
            + "\nconfigure_machine_level_opt_ins\nreport_sentinel_inventory\n"
        )
        result = subprocess.run(
            [_BASH, "-c", script],
            input="",
            capture_output=True,
            text=True,
            check=False,
            env=_base_env(home, repo),
        )
        after = snapshot()

        assert result.returncode == 0, f"stderr={result.stderr!r}"
        assert after == before, (
            "a non-interactive run must not create, remove, or modify anything under $HOME"
        )
        assert reported_line in result.stdout


class TestReportSentinelInventory:
    def test_absent_config_key_reports_default_state_and_docs_anchor(
        self, tmp_path: Path
    ) -> None:
        home = tmp_path / "home"
        home.mkdir()
        repo = tmp_path / "repo"
        repo.mkdir()

        result = _run_report(_base_env(home, repo))

        assert result.returncode == 0, f"stderr={result.stderr!r}"
        assert "Worktree enforcement: true (source: default)" in result.stdout
        assert "docs: README.md § Worktree enforcement" in result.stdout

    def test_state_file_row_reports_config_file_source(self, tmp_path: Path) -> None:
        home = tmp_path / "home"
        (home / ".claude").mkdir(parents=True)
        (home / ".claude" / "claude-config.toml").write_text(
            "permission_prompt_tracking = true\n"
        )
        repo = tmp_path / "repo"
        repo.mkdir()

        result = _run_report(_base_env(home, repo))

        assert result.returncode == 0, f"stderr={result.stderr!r}"
        assert "Permission-prompt tracking: true (source: config file)" in result.stdout

    def test_unreadable_state_file_warns_that_keys_show_defaults(self, tmp_path: Path) -> None:
        home = tmp_path / "home"
        (home / ".claude").mkdir(parents=True)
        state_file = home / ".claude" / "claude-config.toml"
        state_file.symlink_to(tmp_path / "absent-target")
        repo = tmp_path / "repo"
        repo.mkdir()

        result = _run_report(_base_env(home, repo))

        assert result.returncode == 0, f"stderr={result.stderr!r}"
        assert (
            f"[install] warning: {state_file} exists but cannot be read, "
            "so every config key below shows its default" in result.stderr
        )

    def test_repo_scope_reports_current_repo_only(self, tmp_path: Path) -> None:
        home = tmp_path / "home"
        home.mkdir()
        repo = tmp_path / "repo"
        repo.mkdir()
        _write_repo_optout(repo)

        result = _run_report(_base_env(home, repo))

        assert result.returncode == 0, f"stderr={result.stderr!r}"
        assert "Worktree enforcement opt-out (this repo): ENABLED (.claude/worktree-optout)" in result.stdout
        assert "Worktree enforcement (committed, this repo): disabled" in result.stdout

    def test_pr_cost_disclosure_dollars_reports_enum_value_and_source(
        self, tmp_path: Path
    ) -> None:
        home = tmp_path / "home"
        (home / ".claude").mkdir(parents=True)
        (home / ".claude" / "claude-config.toml").write_text('pr_cost_disclosure = "dollars"\n')
        repo = tmp_path / "repo"
        repo.mkdir()

        result = _run_report(_base_env(home, repo))

        assert result.returncode == 0, f"stderr={result.stderr!r}"
        assert "PR cost disclosure: dollars (source: config file)" in result.stdout

    def test_pr_cost_disclosure_absent_reports_false_default(self, tmp_path: Path) -> None:
        home = tmp_path / "home"
        home.mkdir()
        repo = tmp_path / "repo"
        repo.mkdir()

        result = _run_report(_base_env(home, repo))

        assert result.returncode == 0, f"stderr={result.stderr!r}"
        assert "PR cost disclosure: false (source: default)" in result.stdout

    def test_unresolvable_config_dir_reports_could_not_resolve(
        self, tmp_path: Path
    ) -> None:
        """A relative CLAUDE_CONFIG_DIR makes the config dir unresolvable, and
        the report must surface that rather than silently falling back."""
        home = tmp_path / "home"
        home.mkdir()
        repo = tmp_path / "repo"
        repo.mkdir()
        env = _base_env(home, repo)
        env["CLAUDE_CONFIG_DIR"] = "relative/not-absolute"

        result = _run_report(env)

        assert result.returncode == 0, f"stderr={result.stderr!r}"
        assert (
            "Permission-prompt tracking: could not resolve (CLAUDE_CONFIG_DIR is a "
            "relative path, or $HOME is unset/empty)" in result.stdout
        )

    def test_unreadable_schema_reports_schema_specific_message(self, tmp_path: Path) -> None:
        """_report_config_key's exit-3 branch (config-keys.psv itself
        missing or unreadable) must not reuse exit 2's CLAUDE_CONFIG_DIR/
        $HOME message -- the two failure modes have different causes and
        different fixes. Mirrors test_config_parser_parity.py's
        TestMissingSchemaFile isolation: symlink only _config.sh into a
        directory with no config-keys.psv sibling."""
        home = tmp_path / "home"
        home.mkdir()
        repo = tmp_path / "repo"
        repo.mkdir()
        env = _base_env(home, repo)
        isolated_hooks_dir = tmp_path / "isolated-hooks"
        isolated_hooks_dir.mkdir()
        (isolated_hooks_dir / "_config.sh").symlink_to(_CONFIG_SH)

        result = _run_report_config_key_directly(
            env,
            isolated_hooks_dir / "_config.sh",
            'permission_prompt_tracking "Permission-prompt tracking" "docs/x.md#y"',
        )

        assert result.returncode == 0, f"stderr={result.stderr!r}"
        assert "Permission-prompt tracking: could not resolve (config-keys.psv is missing or unreadable" in result.stdout
        assert "CLAUDE_CONFIG_DIR is a relative path" not in result.stdout

    def test_truncated_schema_row_reports_schema_specific_message(self, tmp_path: Path) -> None:
        """Covers _report_config_key's exit-4 branch. `fal` is a `false` default
        cut short."""
        home = tmp_path / "home"
        home.mkdir()
        repo = tmp_path / "repo"
        repo.mkdir()
        env = _base_env(home, repo)
        isolated_hooks_dir = tmp_path / "isolated-hooks"
        isolated_hooks_dir.mkdir()
        (isolated_hooks_dir / "_config.sh").symlink_to(_CONFIG_SH)
        # Without the trailing newline, the reader's `read` loop skips the row.
        (isolated_hooks_dir / "config-keys.psv").write_text("permission_prompt_tracking|bool|fal\n")

        result = _run_report_config_key_directly(
            env,
            isolated_hooks_dir / "_config.sh",
            'permission_prompt_tracking "Permission-prompt tracking" "docs/x.md#y"',
        )

        assert result.returncode == 0, f"stderr={result.stderr!r}"
        assert "Permission-prompt tracking: could not resolve (config-keys.psv is missing or unreadable" in result.stdout
        assert "CLAUDE_CONFIG_DIR is a relative path" not in result.stdout
        assert "schema row truncated?" in result.stderr

    def test_enable_hint_shown_for_every_disabled_repo_marker(
        self, tmp_path: Path
    ) -> None:
        """Every disabled repo marker gets its enable-hint -- there is no
        per-run suppression of it. config-keys.psv rows never need that
        suppression, since a hand-edited claude-config.toml row, not a raw
        touch/rm target, is the sanctioned way to change a non-promptable
        key."""
        home = tmp_path / "home"
        home.mkdir()
        repo = tmp_path / "repo"
        repo.mkdir()

        result = _run_report(_base_env(home, repo))

        assert result.returncode == 0, f"stderr={result.stderr!r}"
        assert "to enable: touch .claude/worktree-required" in result.stdout
        assert "to enable: touch .claude/worktree-optout" in result.stdout


class TestPrCostDisclosureExpectedContentField:
    """pr_cost_disclosure's "dollars" comparison lives in config-keys.psv's
    own `type` column (`enum:dollars`), not a literal hardcoded in
    install.sh's reporter -- TestReportSentinelInventory's
    test_pr_cost_disclosure_dollars_reports_enum_value_and_source already
    covers that the generalized _report_config_key/_config_key_source path
    still surfaces it correctly; this pins the schema-level field itself
    didn't silently drop to a bare `bool`, which would turn the check into
    presence-only."""

    def test_pr_cost_disclosure_row_declares_enum_dollars_type(self) -> None:
        assert schema()["pr_cost_disclosure"].type == "enum:dollars", (
            "expected pr_cost_disclosure's type column to be 'enum:dollars'"
        )


class TestProseTighteningDefault:
    def test_absent_reports_default_true_state(self, tmp_path: Path) -> None:
        home = tmp_path / "home"
        home.mkdir()
        repo = tmp_path / "repo"
        repo.mkdir()

        result = _run_report(_base_env(home, repo))

        assert result.returncode == 0, f"stderr={result.stderr!r}"
        assert "Prose-tightening pass: true (source: default)" in result.stdout

    def test_false_row_reports_false_from_config_file(self, tmp_path: Path) -> None:
        home = tmp_path / "home"
        (home / ".claude").mkdir(parents=True)
        (home / ".claude" / "claude-config.toml").write_text("pr_description_tighten_prose = false\n")
        repo = tmp_path / "repo"
        repo.mkdir()

        result = _run_report(_base_env(home, repo))

        assert result.returncode == 0, f"stderr={result.stderr!r}"
        assert "Prose-tightening pass: false (source: config file)" in result.stdout
