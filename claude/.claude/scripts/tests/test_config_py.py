"""Tests for _config.py's config_value()/config_enabled()/schema() -- the
Python-runtime counterpart to claude/.claude/hooks/_config.sh, plus a
config-get.sh-specific test pinning its four-way exit-code contract and
confirming it has no writing verb.

test_config_parser_parity.py is the differential suite proving _config.py
and _config.sh agree byte-for-byte across an adversarial fixture corpus;
this file covers _config.py's own contract in isolation.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest
from config_rows import append_config_rows
from helpers import HOOKS_DIR, SCRIPTS_DIR

sys.path.insert(0, str(Path(__file__).parent.parent))
from _config import config_enabled, config_value, opt_in_unusable, schema  # noqa: E402

_CONFIG_GET_SH = SCRIPTS_DIR / "config-get.sh"
_CONFIG_KEYS_PSV = HOOKS_DIR / "config-keys.psv"
_CONFIG_SH = HOOKS_DIR / "_config.sh"
_PER_ACCOUNT_OPT_IN_KEYS = [
    "architect_fix_plan_pilot",
    "review_orchestrator_routing",
    "agent_branch_records",
    "test_selection_tracking",
    "round_consult_round2_pilot",
]


def _count_config_keys_psv_rows() -> int:
    """Return config-keys.psv's row count via a plain line scan, independently
    of schema()'s field-splitting parsing loop.
    The blank/comment predicate below is a strict mirror of schema()'s own
    (raw, non-stripped `not line` and `line.startswith("#")` over
    `text.split("\\n")`), not an independently re-derived approximation.
    This lets the count catch a parser bug in schema() -- e.g. a duplicate
    key silently collapsing two rows into one dict entry -- instead of a
    ground truth computed the same way schema() computes it."""
    count = 0
    for raw_line in _CONFIG_KEYS_PSV.read_text().split("\n"):
        line = raw_line[:-1] if raw_line.endswith("\r") else raw_line
        if not line or line.startswith("#"):
            continue
        count += 1
    return count


def _make_home(tmp_path: Path, monkeypatch) -> Path:
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    return home


# ---------------------------------------------------------------------------
# schema()
# ---------------------------------------------------------------------------


class TestSchema:
    def test_key_count_matches_config_keys_psv_row_count(self):
        assert len(schema()) == _count_config_keys_psv_rows()

    def test_worktree_required_row_matches_known_columns(self):
        row = schema()["worktree_required"]
        assert row.type == "bool"
        assert row.default == "true"
        assert row.resolution == "config-dir"
        assert row.legacy_probe_on_resolution_failure is False
        assert row.legacy_import_locations == "config-dir"
        assert row.legacy_filename == ""
        assert row.legacy_polarity == ""

    def test_pr_cost_disclosure_row_is_enum_typed(self):
        row = schema()["pr_cost_disclosure"]
        assert row.type == "enum:dollars"
        assert row.legacy_polarity == "content-matches"

    def test_keys_with_no_legacy_polarity_and_their_defaults_are_exactly_the_known_set(self):
        """Hand-typed literals, deliberately not derived from schema(): flipping
        a default here (e.g. the architect_fix_plan_pilot opt-in) or blanking a
        legacy-bearing key's polarity must fail this test, not silently
        re-derive."""
        no_legacy_polarity_defaults = {
            key: row.default for key, row in schema().items() if row.legacy_polarity == ""
        }
        assert no_legacy_polarity_defaults == {
            "worktree_required": "true",
            "test_selection_tracking": "false",
            "architect_fix_plan_pilot": "false",
            "review_orchestrator_routing": "false",
            "plugin_bootstrap": "true",
            "agent_branch_records": "false",
        }

    @pytest.mark.parametrize("key", _PER_ACCOUNT_OPT_IN_KEYS)
    def test_per_account_opt_in_key_resolves_from_the_config_dir_only(self, key):
        """A widening to config-dir-or-home would let a home-level file enable it
        for every account."""
        assert schema()[key].resolution == "config-dir"

    @pytest.mark.parametrize("key", _PER_ACCOUNT_OPT_IN_KEYS)
    def test_per_account_opt_in_key_is_bool_typed(self, key):
        """config-get.sh's exit-0 gate compares against the literal "false", which
        holds for a bool only."""
        assert schema()[key].type == "bool"

    @pytest.mark.parametrize("key", _PER_ACCOUNT_OPT_IN_KEYS)
    def test_per_account_opt_in_key_is_not_offered_in_the_install_prompt(self, key):
        """A non-empty prompt_description would offer it to every consumer."""
        assert schema()[key].prompt_description == ""

    def test_legacy_filename_is_empty_iff_legacy_polarity_is_empty(self):
        """A row's legacy-filename is empty if and only if its legacy-polarity
        is empty. Guards against a row gaining a legacy file path without a
        polarity, or the reverse, which the scaffold would then mis-handle."""
        for key, row in schema().items():
            assert (row.legacy_filename == "") == (row.legacy_polarity == ""), (
                f"{key}: legacy_filename={row.legacy_filename!r} legacy_polarity={row.legacy_polarity!r}"
            )

    def test_every_config_dir_or_home_row_is_bool_typed(self):
        """config_value()'s union branch (and _config.sh's own _config_value
        copy) compares a location's resolved value against the literal
        "true" -- an enum-typed config-dir-or-home row would silently defeat
        that comparison. Structural guard for the precondition both
        functions' comments already state rather than enforce."""
        for key, row in schema().items():
            if row.resolution == "config-dir-or-home":
                assert row.type == "bool", f"{key} is config-dir-or-home but type={row.type!r}"

    def test_every_enum_row_has_false_default(self):
        """"false" is the conventional off/fail-safe value for an enum:*
        key -- pins that every enum row's own `default` column is that
        literal, never its own bare enum token, so a key's off state is
        always the same value across every enum-typed row in the schema."""
        for key, row in schema().items():
            if row.type.startswith("enum:"):
                assert row.default == "false", f"{key} is enum-typed but default={row.default!r}"


# ---------------------------------------------------------------------------
# config_value() / config_enabled()
# ---------------------------------------------------------------------------


class TestConfigValue:
    def test_default_resolution_bool_key_defaulting_false(self, tmp_path, monkeypatch):
        _make_home(tmp_path, monkeypatch)
        assert config_value("permission_prompt_tracking") == "false"
        assert config_enabled("permission_prompt_tracking") is False

    def test_default_resolution_bool_key_defaulting_true(self, tmp_path, monkeypatch):
        _make_home(tmp_path, monkeypatch)
        assert config_value("commit_stall_block") == "true"
        assert config_enabled("commit_stall_block") is True

    def test_unresolvable_config_dir_returns_none(self, tmp_path, monkeypatch):
        _make_home(tmp_path, monkeypatch)
        monkeypatch.setenv("CLAUDE_CONFIG_DIR", "relative/not-absolute")
        assert config_value("round_consult_gate") is None
        assert config_enabled("round_consult_gate") is None

    def test_unknown_key_raises_key_error(self, tmp_path, monkeypatch):
        _make_home(tmp_path, monkeypatch)
        with pytest.raises(KeyError):
            config_value("not_a_real_key")

    def test_config_dir_override_skips_environment_resolution(self, tmp_path, monkeypatch):
        _make_home(tmp_path, monkeypatch)
        account_dir = tmp_path / "account-2"
        account_dir.mkdir()
        (account_dir / "claude-config.toml").write_text("pr_cost_recording = true\n")
        assert config_value("pr_cost_recording", config_dir_override=account_dir) == "true"
        # The environment's own (unset) config dir must be unaffected.
        assert config_value("pr_cost_recording") == "false"

    def test_state_file_row_wins_over_disagreeing_legacy_file(self, tmp_path, monkeypatch):
        home = _make_home(tmp_path, monkeypatch)
        (home / ".claude" / "claude-config.toml").write_text('pr_cost_disclosure = "dollars"\n')
        (home / ".claude" / "pr-cost-disclosure").write_text("notdollars\n")
        assert config_value("pr_cost_disclosure") == "dollars"

    def test_content_matches_crlf_authored_file_still_resolves(self, tmp_path, monkeypatch):
        home = _make_home(tmp_path, monkeypatch)
        (home / ".claude" / "pr-cost-disclosure").write_bytes(b"dollars\r\n")
        assert config_value("pr_cost_disclosure") == "dollars"

    @pytest.mark.parametrize("content", ["DOLLARS", "Dollars", "DoLLaRs\n"])
    def test_content_matches_case_folded(self, tmp_path, monkeypatch, content):
        home = _make_home(tmp_path, monkeypatch)
        (home / ".claude" / "pr-cost-disclosure").write_text(content)
        assert config_value("pr_cost_disclosure") == "dollars"

    def test_content_matches_whitespace_only_resolves_default(self, tmp_path, monkeypatch):
        home = _make_home(tmp_path, monkeypatch)
        (home / ".claude" / "pr-cost-disclosure").write_text(" \n")
        assert config_value("pr_cost_disclosure") == "false"

    def test_content_matches_second_line_of_junk_resolves_default(self, tmp_path, monkeypatch):
        """Fail-open shape: reading only the first line would treat
        "dollars\\nallowance" as a match -- the whole (trimmed) content must
        equal the expected literal, not just its first line."""
        home = _make_home(tmp_path, monkeypatch)
        (home / ".claude" / "pr-cost-disclosure").write_text("dollars\nallowance\n")
        assert config_value("pr_cost_disclosure") == "false"

    @pytest.mark.parametrize("content", ["dollars123", "xdollars"])
    def test_content_matches_glued_extra_characters_resolves_default(self, tmp_path, monkeypatch, content):
        """Fail-open shape: an unanchored substring compare would match
        extra characters glued onto either end of the expected literal --
        the compare must be an anchored equality test."""
        home = _make_home(tmp_path, monkeypatch)
        (home / ".claude" / "pr-cost-disclosure").write_text(content)
        assert config_value("pr_cost_disclosure") == "false"

    @pytest.mark.skipif(
        hasattr(os, "geteuid") and os.geteuid() == 0,
        reason="root bypasses discretionary file-permission bits (CAP_DAC_OVERRIDE on Linux), "
        "so chmod(0o000) does not make the file unreadable and this would resolve enabled instead of default",
    )
    def test_content_matches_unreadable_legacy_file_resolves_default(self, tmp_path, monkeypatch):
        """Proves the guarded read (OSError -> "") degrades to the schema
        default rather than raising or resolving as enabled."""
        home = _make_home(tmp_path, monkeypatch)
        sentinel_path = home / ".claude" / "pr-cost-disclosure"
        sentinel_path.write_text("dollars\n")
        sentinel_path.chmod(0o000)
        try:
            value = config_value("pr_cost_disclosure")
        finally:
            sentinel_path.chmod(0o644)
        assert value == "false"

    @pytest.mark.parametrize(
        "enable_dollars_disclosure",
        [
            lambda claude_dir: append_config_rows(claude_dir, 'pr_cost_disclosure = "dollars"\n'),
            lambda claude_dir: (claude_dir / "pr-cost-disclosure").write_text("dollars\n"),
        ],
        ids=["config_row", "legacy_file"],
    )
    def test_home_only_legacy_file_does_not_activate_a_diverged_config_dir(
        self, tmp_path, monkeypatch, enable_dollars_disclosure
    ):
        """pr_cost_disclosure's `resolution` column is `config-dir`, not
        `config-dir-or-home`, so a switch present only at $HOME/.claude
        must never activate it once
        CLAUDE_CONFIG_DIR diverges from $HOME/.claude. This test catches
        reading $HOME/.claude in place of the config dir. It cannot detect a
        union. The union branch in config_value promotes a location only when
        its value is a literal "true". Otherwise it returns the primary
        location's value, so a union on this key would still return "false"
        and this test would still pass. TestSchema's
        test_pr_cost_disclosure_row_is_enum_typed and
        test_every_config_dir_or_home_row_is_bool_typed together keep this key
        out of the union."""
        home = _make_home(tmp_path, monkeypatch)
        enable_dollars_disclosure(home / ".claude")
        assert config_value("pr_cost_disclosure") == "dollars", "a switch nothing reads would read false"
        config_dir = tmp_path / "altconfig"
        config_dir.mkdir()
        monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(config_dir))
        assert config_value("pr_cost_disclosure") == "false"

    def test_malformed_key_shape_is_skipped_like_a_malformed_value(self, tmp_path, monkeypatch, capsys):
        """A line with a valid `=` but a key that fails the
        `[A-Za-z0-9_-]+` grammar (a space, here) is malformed -- distinct
        from a malformed value -- and must be skipped the same way, leaving
        the remaining valid key resolvable. Mirrors _config.sh's own
        test_malformed_key_shape_is_skipped_like_a_malformed_value."""
        home = _make_home(tmp_path, monkeypatch)
        (home / ".claude" / "claude-config.toml").write_text("bad key = true\nhandoff_nudge = false\n")
        assert config_value("handoff_nudge") == "false"
        err = capsys.readouterr().err
        assert "malformed line" in err
        assert "bad key = true" in err


# ---------------------------------------------------------------------------
# A line whose key is grammatically valid but has no row at all in
# config-keys.psv (a case- or spelling-typo'd key) is a distinct case from a
# malformed line -- it parses cleanly and would otherwise sit silently
# ignored forever. Mirrors _config.sh's own TestUnrecognizedKeyWarning.
# ---------------------------------------------------------------------------


class TestUnrecognizedKeyWarning:
    def test_unrecognized_key_line_is_skipped_with_its_own_warning(self, tmp_path, monkeypatch, capsys):
        home = _make_home(tmp_path, monkeypatch)
        (home / ".claude" / "claude-config.toml").write_text("handoff_nudge = false\nWorktree_Required = true\n")
        assert config_value("handoff_nudge") == "false"
        err = capsys.readouterr().err
        assert "unrecognized key" in err
        assert "Worktree_Required = true" in err
        assert "malformed line" not in err

    def test_unrecognized_key_does_not_shadow_a_similarly_named_real_key(self, tmp_path, monkeypatch, capsys):
        home = _make_home(tmp_path, monkeypatch)
        (home / ".claude" / "claude-config.toml").write_text('pr_cost_disclosur = "dollars"\n')
        assert config_value("pr_cost_disclosure") == "false"
        err = capsys.readouterr().err
        assert "unrecognized key" in err
        assert 'pr_cost_disclosur = "dollars"' in err


# ---------------------------------------------------------------------------
# A grammar-conforming but schema-invalid `bool` value must warn and fall
# through to the legacy-file-then-default chain, not resolve as authoritative
# -- otherwise a typo (or a value a hand-editor would believe disables it,
# e.g. "off") on a default-false key would silently enable it, since
# config_enabled treats any value other than the literal "false" as enabled.
# ---------------------------------------------------------------------------


class TestSchemaTypeValidationOnRead:
    def test_worktree_required_non_boolean_value_warns_and_falls_through(self, tmp_path, monkeypatch, capsys):
        """Quoted, not bare: a bare `notabool` would hit the value-subset
        grammar's bareness gate first (`TestEnumValueQuotingGrammar` already
        covers that path), never reaching the schema-type check this test
        targets."""
        home = _make_home(tmp_path, monkeypatch)
        (home / ".claude" / "claude-config.toml").write_text('worktree_required = "notabool"\n')
        assert config_value("worktree_required") == "true"
        assert config_enabled("worktree_required") is True
        err = capsys.readouterr().err
        assert "malformed line" in err
        assert 'worktree_required = "notabool"' in err

    def test_default_false_key_non_boolean_value_stays_disabled(self, tmp_path, monkeypatch, capsys):
        """A malformed row on a default-false key falls through to the default, so it must not enable the key."""
        home = _make_home(tmp_path, monkeypatch)
        (home / ".claude" / "claude-config.toml").write_text('test_selection_tracking = "notabool"\n')
        assert config_value("test_selection_tracking") == "false"
        assert config_enabled("test_selection_tracking") is False
        err = capsys.readouterr().err
        assert "malformed line" in err
        assert 'test_selection_tracking = "notabool"' in err

    @pytest.mark.parametrize(
        "key",
        ["round_consult_gate", "commit_stall_block", "authorization_boundary_restore"],
    )
    def test_presence_disables_key_non_boolean_value_falls_closed_without_legacy_file(
        self, tmp_path, monkeypatch, capsys, key
    ):
        """A malformed row for a presence-disables key is skipped exactly
        like a fully-absent row, falling through to its own legacy-file
        check -- absent here, so it resolves "true" (armed), the same as
        the key's own fail-closed schema default."""
        home = _make_home(tmp_path, monkeypatch)
        (home / ".claude" / "claude-config.toml").write_text(f'{key} = "notabool"\n')
        assert config_value(key) == "true"
        assert config_enabled(key) is True
        err = capsys.readouterr().err
        assert "malformed line" in err
        assert f'{key} = "notabool"' in err

    @pytest.mark.parametrize(
        "key,legacy_filename",
        [
            ("round_consult_gate", ".round-consult-gate-disabled"),
            ("commit_stall_block", ".commit-stall-block-disabled"),
            ("authorization_boundary_restore", ".authorization-boundary-disabled"),
        ],
    )
    def test_presence_disables_key_non_boolean_value_resolves_legacy_opt_out(
        self, tmp_path, monkeypatch, capsys, key, legacy_filename
    ):
        """The same malformed row, with its coexisting legacy opt-out file
        also present, resolves "false" (disarmed) -- the malformed row
        never becomes authoritative just because a legacy file happens to
        coexist with it."""
        home = _make_home(tmp_path, monkeypatch)
        (home / ".claude" / "claude-config.toml").write_text(f'{key} = "notabool"\n')
        (home / ".claude" / legacy_filename).touch()
        assert config_value(key) == "false"
        assert config_enabled(key) is False
        err = capsys.readouterr().err
        assert "malformed line" in err


class TestEnumValueQuotingGrammar:
    """Genuine TOML writes a boolean bare and any other scalar quoted, so
    pr_cost_disclosure's own literal ("dollars") must be quoted to parse;
    a bare literal is malformed, not silently accepted. Mirrors
    _config.sh's own TestEnumValueQuotingGrammar."""

    def test_bare_enum_literal_is_rejected_as_malformed(self, tmp_path, monkeypatch, capsys):
        home = _make_home(tmp_path, monkeypatch)
        (home / ".claude" / "claude-config.toml").write_text("pr_cost_disclosure = dollars\n")
        assert config_value("pr_cost_disclosure") == "false"
        err = capsys.readouterr().err
        assert "malformed line" in err
        assert "pr_cost_disclosure = dollars" in err

    def test_quoted_enum_literal_resolves(self, tmp_path, monkeypatch, capsys):
        home = _make_home(tmp_path, monkeypatch)
        (home / ".claude" / "claude-config.toml").write_text('pr_cost_disclosure = "dollars"\n')
        assert config_value("pr_cost_disclosure") == "dollars"
        assert capsys.readouterr().err == ""

    def test_bare_boolean_value_on_enum_key_is_rejected_as_malformed(self, tmp_path, monkeypatch, capsys):
        """`true`/`false` are always grammar-valid bare tokens, so a bare
        `true` on an enum-typed key passes the bareness gate the sibling
        test above exercises and instead reaches the enum:* schema-type
        check, which must reject it too -- pins today's behavior against a
        future loosening of that case arm that might otherwise accept a
        bare boolean as meaning "enabled"."""
        home = _make_home(tmp_path, monkeypatch)
        (home / ".claude" / "claude-config.toml").write_text("pr_cost_disclosure = true\n")
        assert config_value("pr_cost_disclosure") == "false"
        err = capsys.readouterr().err
        assert "malformed line" in err
        assert "pr_cost_disclosure = true" in err


class TestUnrecognizedLegacyPolarityFallback:
    """An unrecognized config-keys.psv legacy-polarity value (a schema-file
    typo, since this column has no other writer) falls through to the
    key's schema default for three of the four enforcement-critical keys --
    already that key's fail-closed direction, pinned here explicitly.
    worktree_required resolves to "true" here too, but its own arm in
    _location_value returns the same value as its schema default, so the
    arm is redundant and stays, as in _config.sh, until the legacy read tier
    is removed.
    permission_prompt_tracking is not enforcement-critical; it is the
    default-false witness that the fallback to the schema default does not
    force "true" for every key."""

    @pytest.mark.parametrize(
        "key,expected",
        [
            ("worktree_required", "true"),
            ("commit_stall_block", "true"),
            ("round_consult_gate", "true"),
            ("authorization_boundary_restore", "true"),
            ("permission_prompt_tracking", "false"),
        ],
    )
    def test_unrecognized_legacy_polarity_fails_closed_for_critical_and_noncritical_keys(self, tmp_path, key, expected, capsys):
        import dataclasses

        from _config import _location_value

        all_keys = schema()
        row = dataclasses.replace(all_keys[key], legacy_polarity="not-a-real-polarity")
        directory = tmp_path / "cfgdir"
        directory.mkdir()

        assert _location_value(key, row, directory, frozenset(all_keys)) == expected
        err = capsys.readouterr().err
        assert "unrecognized legacy-polarity value" in err

    @pytest.mark.parametrize(
        "key,schema_default",
        [
            ("worktree_required", "true"),
            ("commit_stall_block", "true"),
            ("round_consult_gate", "true"),
            ("authorization_boundary_restore", "true"),
            ("permission_prompt_tracking", "false"),
        ],
    )
    def test_empty_legacy_polarity_falls_through_silently(self, tmp_path, key, schema_default, capsys):
        """An empty legacy-polarity is the pre-existing, tested schema shape
        for a plain key with no legacy file to protect, not a corrupted
        schema value -- it must resolve to the key's own schema default with
        no warning, worktree_required included."""
        import dataclasses

        from _config import _location_value

        all_keys = schema()
        row = dataclasses.replace(all_keys[key], legacy_polarity="")
        directory = tmp_path / "cfgdir"
        directory.mkdir()

        assert _location_value(key, row, directory, frozenset(all_keys)) == schema_default
        assert capsys.readouterr().err == ""


# ---------------------------------------------------------------------------
# opt_in_unusable()
# ---------------------------------------------------------------------------


class TestOptInUnusable:
    @pytest.mark.parametrize("obstruction", ["dangling-link", "directory"])
    def test_reports_a_state_file_that_exists_but_cannot_be_read(self, tmp_path, obstruction):
        state_file = tmp_path / "claude-config.toml"
        if obstruction == "dangling-link":
            state_file.symlink_to(tmp_path / "gone.toml")
        else:
            state_file.mkdir()

        assert opt_in_unusable("pr_cost_recording", tmp_path) is True

    @pytest.mark.parametrize(
        "rows",
        [
            'pr_cost_recording = "false"\n',
            "pr_cost_recording = false  # off\n",
            "pr_cost_recording false\n",
            '# note\n\nworktree_required = true\npr_cost_recording = "dollars"\npr_cost_recording = true\n',
            'pr_cost_recording = true\npr_cost_recording = "false"\n',
            'worktree_required = truepr_cost_recording = false\n',
            'pr_cost_recording = "false"\npr_cost_recording = true\n',
        ],
        ids=[
            "quoted-false", "trailing-comment", "no-equals-sign", "wrong-type", "bad-line-after-a-valid-one",
            "joined-rows", "bad-line-before-a-valid-one",
        ],
    )
    def test_reports_a_line_for_the_key_that_the_reader_cannot_apply(self, tmp_path, rows):
        append_config_rows(tmp_path, rows)

        assert opt_in_unusable("pr_cost_recording", tmp_path) is True

    @pytest.mark.parametrize(
        "rows",
        [
            None,
            "pr_cost_recording = false\n",
            "\ufeffpr_cost_recording = true\n",
            '# pr_cost_recording = "false"\n',
            'worktree_required = "false"\n',
            'pr_cost_recording = true\npr_cost_disclosure = "dollars"\n',
        ],
        ids=[
            "absent-file", "valid-line", "byte-order-mark", "comment-naming-the-key", "bad-line-for-another-key",
            "valid-row-for-another-key",
        ],
    )
    def test_reports_nothing_when_no_line_for_the_key_is_rejected(self, tmp_path, rows):
        if rows is not None:
            append_config_rows(tmp_path, rows)

        assert opt_in_unusable("pr_cost_recording", tmp_path) is False


# ---------------------------------------------------------------------------
# config-get.sh: four-way exit-code contract, no writing verb
# ---------------------------------------------------------------------------


def _run_config_get(args: list[str], env: dict) -> subprocess.CompletedProcess:
    return subprocess.run(
        [str(_CONFIG_GET_SH), *args],
        capture_output=True,
        text=True,
        env={"PATH": os.environ["PATH"], **env},
    )


class TestConfigGetShExitCodes:
    def test_enabled_key_exits_0_and_prints_value(self, tmp_path, monkeypatch):
        home = _make_home(tmp_path, monkeypatch)
        (home / ".claude" / "track-permission-prompts").touch()
        result = _run_config_get(["permission_prompt_tracking"], env={"HOME": str(home)})
        assert result.returncode == 0
        assert result.stdout == "true\n"

    def test_disabled_key_exits_1(self, tmp_path, monkeypatch):
        home = _make_home(tmp_path, monkeypatch)
        result = _run_config_get(["permission_prompt_tracking"], env={"HOME": str(home)})
        assert result.returncode == 1
        assert result.stdout == "false\n"

    def test_unknown_key_exits_2(self, tmp_path, monkeypatch):
        home = _make_home(tmp_path, monkeypatch)
        result = _run_config_get(["not_a_real_key"], env={"HOME": str(home)})
        assert result.returncode == 2

    def test_unresolvable_config_dir_exits_3(self, tmp_path, monkeypatch):
        # No key probes a raw $HOME/.claude fallback on a resolution
        # failure, so round_consult_gate genuinely reaches "unresolvable" here.
        home = _make_home(tmp_path, monkeypatch)
        result = _run_config_get(
            ["round_consult_gate"], env={"HOME": str(home), "CLAUDE_CONFIG_DIR": "relative/not-absolute"},
        )
        assert result.returncode == 3

    def test_missing_schema_file_exits_3_not_2(self, tmp_path, monkeypatch):
        """config-keys.psv itself missing (a partial stow-relink, an
        interrupted `git pull`) must not be misreported as an unknown key --
        both currently return 1 from _config_schema_field, but only the
        schema-unreadable case is an environment failure, matching exit 3's
        other cause (config dir unresolvable). Mirrors
        test_config_parser_parity.py's TestMissingSchemaFile isolation
        technique: config-get.sh's own `$(dirname "$0")/../hooks/_config.sh`
        source path resolves relative to wherever it's invoked from, and
        _config.sh's own BASH_SOURCE-relative schema path resolves the same
        way -- both symlinked into an isolated tree that mirrors the real
        scripts/../hooks layout, with no config-keys.psv alongside them."""
        home = _make_home(tmp_path, monkeypatch)
        isolated_root = tmp_path / "isolated-root"
        (isolated_root / "scripts").mkdir(parents=True)
        (isolated_root / "hooks").mkdir()
        (isolated_root / "scripts" / "config-get.sh").symlink_to(_CONFIG_GET_SH)
        (isolated_root / "hooks" / "_config.sh").symlink_to(_CONFIG_SH)
        result = subprocess.run(
            [str(isolated_root / "scripts" / "config-get.sh"), "worktree_required"],
            capture_output=True,
            text=True,
            env={"HOME": str(home), "PATH": os.environ["PATH"]},
        )
        assert result.returncode == 3
        assert "schema file not found or unreadable" in result.stderr
        assert "unknown key" not in result.stderr

    def test_unknown_key_takes_precedence_over_unresolvable_config_dir(self, tmp_path, monkeypatch):
        """Unknown-key detection always runs first, independent of
        config-dir resolvability -- both failure modes are present here, and
        the unknown-key exit code (2) must win, not the unresolvable one (3)."""
        home = _make_home(tmp_path, monkeypatch)
        result = _run_config_get(
            ["not_a_real_key"], env={"HOME": str(home), "CLAUDE_CONFIG_DIR": "relative/not-absolute"},
        )
        assert result.returncode == 2

    def test_no_set_subcommand(self, tmp_path, monkeypatch):
        home = _make_home(tmp_path, monkeypatch)
        result = _run_config_get(["set"], env={"HOME": str(home)})
        assert result.returncode != 0
        assert "no set subcommand" in result.stderr.lower() or "no writing verb" in result.stderr.lower()

    def test_wrong_argument_count_is_rejected(self, tmp_path, monkeypatch):
        home = _make_home(tmp_path, monkeypatch)
        assert _run_config_get([], env={"HOME": str(home)}).returncode != 0
        assert _run_config_get(["a", "b"], env={"HOME": str(home)}).returncode != 0

    def test_is_executable(self):
        """test_handoff_and_resume_skills.py's test_scripts_are_executable already globs
        SCRIPTS_DIR for the executable bit; this pins the same expectation
        locally so a regression here fails inside this file's own domain."""
        assert os.access(_CONFIG_GET_SH, os.X_OK)
