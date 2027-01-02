"""Integration-layer tests for relocate-claude-config.sh's re-pointing of the config dirs listed in
~/.claude/transcript-config-dirs: whole runs in both modes, for wiring only.
"""
from __future__ import annotations

import os
import shlex
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

import pytest

from ._declared_dirs_helpers import (
    _PACKAGE_ROOT,
    _ROOTS_LABEL,
    _SKILLS_ROOT,
    _left_alone,
    _live_link,
    _outcomes,
    _stale_link,
    _write_roots_file,
)
from ._relocate_helpers import (
    _DONE_FRAGMENT,
    _MANIFEST_NAME,
    _RELINK_FAILED_FOR_FRAGMENT,
    _SUBPROCESS_TIMEOUT_SECONDS,
    _assert_hooks_link_into,
    _claude_shim,
    _make_repo,
    _relocation_args_for_mode,
    _run_printed_retry_line,
    _run_script,
    _script_env,
    _stow,
)


def _installed_checkout(tmp_path: Path) -> tuple[Path, Path, Path]:
    """A home with `old-repo` stowed into it, plus the claude shim dir. Returns (home, old_repo, bin_dir)."""
    home = tmp_path / "home"
    old_repo = _make_repo(tmp_path, "old-repo")
    _stow(old_repo, home, with_claude_skills=True)
    bin_dir, _, _ = _claude_shim(tmp_path)
    return home, old_repo, bin_dir


@dataclass
class _ListedAccounts:
    home: Path
    bin_dir: Path
    new_repo: Path
    args: list[str]
    accounts: dict[str, Path]
    old_texts: dict[str, str]
    listing_of_b: list[str]


def _build_listed_accounts(tmp_path: Path, mode: str) -> _ListedAccounts:
    home, old_repo, bin_dir = _installed_checkout(tmp_path)
    other_repo = _make_repo(tmp_path, "other-repo")
    accounts = {name: tmp_path / name for name in ("acct-a", "acct-b", "acct-c", "acct-unlisted")}
    old_texts = {
        "a-hooks": _stale_link(accounts["acct-a"], "hooks", old_repo),
        "a-example": _stale_link(accounts["acct-a"], "skills/example", old_repo, _SKILLS_ROOT),
        "a-retired": _stale_link(accounts["acct-a"], "retired", old_repo),
        "unlisted-hooks": _stale_link(accounts["acct-unlisted"], "hooks", old_repo),
        "c-hooks": _live_link(accounts["acct-c"], "hooks", other_repo),
    }
    accounts["acct-b"].mkdir()
    (accounts["acct-b"] / "settings.json").write_text("{}\n")
    (accounts["acct-b"] / "notes.txt").write_text("notes\n")
    old_texts["b-scripts"] = str(tmp_path / "elsewhere" / "scripts")
    (accounts["acct-b"] / "scripts").symlink_to(old_texts["b-scripts"])
    _write_roots_file(
        home,
        [
            "# my accounts",
            "~/.claude",
            str(accounts["acct-a"]),
            str(tmp_path / "acct-missing"),
            str(accounts["acct-b"]),
            str(accounts["acct-c"]),
        ],
    )
    new_repo, args = _relocation_args_for_mode(tmp_path, home, old_repo, mode)
    return _ListedAccounts(
        home=home,
        bin_dir=bin_dir,
        new_repo=new_repo,
        args=args,
        accounts=accounts,
        old_texts=old_texts,
        listing_of_b=sorted(entry.name for entry in accounts["acct-b"].iterdir()),
    )


@pytest.mark.parametrize("mode", ["primary", "repair"])
def test_both_modes_repoint_listed_dirs_and_report_each(tmp_path: Path, mode: str) -> None:
    scene = _build_listed_accounts(tmp_path, mode)
    acct_a = scene.accounts["acct-a"]

    result = _run_script(*scene.args, home=scene.home, bin_dir=scene.bin_dir, timeout=_SUBPROCESS_TIMEOUT_SECONDS)

    assert result.returncode == 0, result.stderr
    assert (acct_a / "hooks").resolve() == (scene.new_repo / _PACKAGE_ROOT / "hooks").resolve()
    assert (acct_a / "skills" / "example").resolve() == (scene.new_repo / _SKILLS_ROOT / "skills" / "example").resolve()
    assert os.readlink(acct_a / "retired") == scene.old_texts["a-retired"]
    assert os.readlink(scene.accounts["acct-c"] / "hooks") == scene.old_texts["c-hooks"]
    assert os.readlink(scene.accounts["acct-unlisted"] / "hooks") == scene.old_texts["unlisted-hooks"]
    assert sorted(entry.name for entry in scene.accounts["acct-b"].iterdir()) == scene.listing_of_b
    assert _outcomes(result.stdout) == [(3, 2, 0, 0, 0), (5, 0, 0, 1, 0), (6, 0, 0, 0, 0)]
    assert _left_alone(result.stdout) == ["scripts"]
    assert "This command did not touch a link reported above as left alone" in result.stdout
    assert scene.old_texts["b-scripts"] not in result.stdout and scene.old_texts["b-scripts"] not in result.stderr
    last_outcome = result.stdout.index(f"the dir on line 6 of {_ROOTS_LABEL}: re-pointed")
    assert last_outcome < result.stdout.index(_DONE_FRAGMENT)
    assert last_outcome < result.stdout.index("relocate-claude-config --repair [--allow-outside-home]")
    assert "gives this command write access to its links" in result.stdout


def _stow_into_account(old_repo: Path, account: Path, home: Path, *, real_skills_dir: bool = False) -> None:
    """Stow `old_repo`'s two packages into `account` with the invocations real accounts use, so the links are Stow's own.
    With a real `skills/` dir in the account, Stow links inside it instead of folding the dir into one link."""
    account.mkdir()
    if real_skills_dir:
        (account / "skills").mkdir()
    for stow_args in (
        ["-d", str(old_repo / "claude"), "-t", str(account), ".claude"],
        ["-d", str(old_repo), "-t", str(account), "claude-skills"],
    ):
        subprocess.run(["stow", *stow_args], check=True, capture_output=True, text=True, env=_script_env(home))


@pytest.mark.parametrize("mode", ["primary", "repair"])
def test_both_modes_repoint_links_that_real_stow_wrote(tmp_path: Path, mode: str) -> None:
    home, old_repo, bin_dir = _installed_checkout(tmp_path)
    account = tmp_path / "acct-stowed"
    _stow_into_account(old_repo, account, home)
    stow_written_links = {"hooks": _PACKAGE_ROOT, "scripts": _PACKAGE_ROOT, "skills": _SKILLS_ROOT}
    assert all((account / name).is_symlink() for name in stow_written_links)
    nested_account = tmp_path / "acct-stowed-nested"
    _stow_into_account(old_repo, nested_account, home, real_skills_dir=True)
    nested_link = nested_account / "skills" / "example"
    assert nested_link.is_symlink() and not (nested_account / "skills").is_symlink()
    _write_roots_file(home, [str(account), str(nested_account)])
    new_repo, args = _relocation_args_for_mode(tmp_path, home, old_repo, mode)

    result = _run_script(*args, home=home, bin_dir=bin_dir, timeout=_SUBPROCESS_TIMEOUT_SECONDS)

    assert result.returncode == 0, result.stderr
    for name, root in stow_written_links.items():
        assert (account / name).is_symlink()
        assert (account / name).resolve() == (new_repo / root / name).resolve()
    assert nested_link.is_symlink()
    assert nested_link.resolve() == (new_repo / _SKILLS_ROOT / "skills" / "example").resolve()


def _write_failing_mv_shim(shim_dir: Path, failing_destination: Path, manifest: Path, manifest_record: Path) -> None:
    """An `mv` that fails for one destination, after copying the manifest as it stands to `manifest_record`.
    Every other call goes to the real `mv`, found before the shim's directory joins PATH."""
    shim_dir.mkdir()
    real_mv = shutil.which("mv")
    assert real_mv is not None
    shim = shim_dir / "mv"
    shim.write_text(
        "#!/bin/bash\n"
        'for last_argument in "$@"; do :; done\n'
        f'if [ "$last_argument" = {shlex.quote(str(failing_destination))} ]; then\n'
        f"  cp -- {shlex.quote(str(manifest))} {shlex.quote(str(manifest_record))} 2>/dev/null\n"
        '  echo "mv: $last_argument: Permission denied" >&2\n'
        "  exit 1\n"
        "fi\n"
        f'exec {shlex.quote(real_mv)} "$@"\n'
    )
    shim.chmod(0o755)


@pytest.mark.parametrize("mode", ["primary", "repair"])
def test_a_failed_dir_exits_3_and_the_printed_retry_repoints_it(tmp_path: Path, mode: str) -> None:
    home, old_repo, bin_dir = _installed_checkout(tmp_path)
    failing_account = tmp_path / "acct-a"
    passing_account = tmp_path / "acct-b"
    failing_text = _stale_link(failing_account, "hooks", old_repo)
    _stale_link(passing_account, "hooks", old_repo)
    _write_roots_file(home, [str(failing_account), str(passing_account)])
    new_repo, args = _relocation_args_for_mode(tmp_path, home, old_repo, mode)
    manifest = home / _MANIFEST_NAME
    manifest_record = tmp_path / "manifest-at-failure"
    _write_failing_mv_shim(tmp_path / "shim-bin", failing_account / "hooks", manifest, manifest_record)
    assert not manifest.exists() or manifest.read_text().strip() != str(new_repo)

    first_run = _run_script(
        *args, home=home, bin_dir=bin_dir, leading_path_dirs=[tmp_path / "shim-bin"], timeout=_SUBPROCESS_TIMEOUT_SECONDS
    )

    assert first_run.returncode == 3, first_run.stderr
    assert f"{_RELINK_FAILED_FOR_FRAGMENT} transcript-config-dirs:line-1" in first_run.stderr
    assert "re-pointing the dir on line 1 of ~/.claude/transcript-config-dirs failed" in first_run.stderr
    assert "delete the dir's line from ~/.claude/transcript-config-dirs" in first_run.stdout + first_run.stderr
    assert _outcomes(first_run.stdout)[0] == (1, 0, 1, 0, 0)
    assert "acct-" not in first_run.stdout
    assert "acct-" not in first_run.stderr
    assert os.readlink(failing_account / "hooks") == failing_text
    assert (passing_account / "hooks").resolve() == (new_repo / _PACKAGE_ROOT / "hooks").resolve()
    _assert_hooks_link_into(home, new_repo)
    assert manifest_record.read_text() == manifest.read_text()

    retry = _run_printed_retry_line(first_run.stderr, home, bin_dir, timeout=_SUBPROCESS_TIMEOUT_SECONDS)

    assert retry.returncode == 0, retry.stderr
    assert (failing_account / "hooks").resolve() == (new_repo / _PACKAGE_ROOT / "hooks").resolve()
