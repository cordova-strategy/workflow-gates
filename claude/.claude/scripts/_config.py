"""Shared config-key reader for Python scripts -- the Python-runtime
counterpart to claude/.claude/hooks/_config.sh, pinned to identical
behavior by test_config_parser_parity.py. config-keys.psv is the schema;
claude-config.toml is the state file. Imports config_dir from the existing
_config_dir.py (no rename, no import churn at transcript-analysis.py:33).

config_enabled()/config_value() return None on a config-dir resolution
failure (config_dir()'s ValueError, caught here rather than left to
propagate) -- this module's counterpart to _config.sh's exit code 2. A
genuinely unknown key (not in config-keys.psv) raises KeyError instead: no
legitimate caller in this repo reaches that path (every call site passes a
hardcoded literal key name), so a loud Python exception is preferable to a
third silent-fallback value that a caller might mistake for "disabled" or
"unresolvable".
"""
from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path

from _config_dir import config_dir

# Matches _config_dir.py's own explicit ASCII-only whitespace set -- never
# str.strip(), which also eats NBSP (U+00A0)/ideographic space (U+3000) and
# would silently accept a value _config.sh's [:space:]-based trim rejects.
_ASCII_WHITESPACE = " \t\n\r\x0b\x0c"

_SCHEMA_FILE = Path(__file__).resolve().parent.parent / "hooks" / "config-keys.psv"
_STATE_FILENAME = "claude-config.toml"


@dataclass(frozen=True)
class SchemaRow:
    """One config-keys.psv row -- see that file's header comment for what
    each column means."""

    key: str
    type: str
    default: str
    human_name: str
    docs_anchor: str
    prompt_description: str


def schema() -> dict[str, SchemaRow]:
    """Parse config-keys.psv into {key: SchemaRow}. Skips blank lines,
    leading-'#' comments, and a row whose parsed key field is itself empty
    (e.g. a stray leading pipe), matching _config.sh's _config_schema_field /
    _config_schema_known_keys's `case "$row_key" in ''|'#'*) continue ;;
    esac` / install.sh:479's own IFS='|' read -r idiom. A row with fewer
    than 6 fields is padded with empty strings, and one with more has its
    trailing pipes absorbed into the last field -- the same leniency bash's
    own `IFS='|' read -r` gives a schema row with the wrong field count. A
    duplicate key row keeps its first occurrence, matching
    _config_schema_field's own first-match `return 0` inside its read loop.

    Returns an empty dict, after printing a distinct stderr warning naming
    the schema file, when config-keys.psv itself is missing or unreadable --
    a partial stow-relink or interrupted `git pull` -- rather than letting
    an uncaught OSError propagate with no indication the real cause is
    infrastructure, not a caller's key name. A caller's own `schema()[key]`
    then raises the same KeyError an ordinary unknown key would, but the
    warning above already named the actual cause.
    """
    rows: dict[str, SchemaRow] = {}
    try:
        text = _SCHEMA_FILE.read_text(encoding="utf-8", errors="replace")
    except OSError:
        print(f"_config.py: warning: schema file not found or unreadable: {_SCHEMA_FILE}", file=sys.stderr)
        return rows
    for raw_line in text.split("\n"):
        line = raw_line[:-1] if raw_line.endswith("\r") else raw_line
        if not line or line.startswith("#"):
            continue
        fields = line.split("|", 5)
        while len(fields) < 6:
            fields.append("")
        key, type_, default, human_name, docs_anchor, prompt_description = fields
        if not key or key in rows:
            continue
        rows[key] = SchemaRow(
            key=key,
            type=type_,
            default=default,
            human_name=human_name,
            docs_anchor=docs_anchor,
            prompt_description=prompt_description,
        )
    return rows


class ConfigSchemaEmptyError(KeyError):
    """Raised by config_value()/config_enabled() instead of a plain KeyError
    when config-keys.psv was read successfully but produced zero schema rows
    -- empty, or comments/blank-lines-only content.
    This is the same mid-write-truncation or stow-relink race _config.sh's
    own _config_schema_known_keys names in its matching comment.
    _config.sh's own _config_value degrades identically here: a clean exit
    4, the same code KEY's row being entirely absent from an otherwise
    readable schema gets.
    A readable but momentarily rowless schema is indistinguishable from
    "this key isn't in the schema" at that layer.
    Still a KeyError subtype, so an `except KeyError` catch written before
    this class existed (transcript-analysis.py's two call sites) keeps
    working unchanged."""


class ConfigSchemaRowTruncatedError(KeyError):
    """Raised by config_value()/config_enabled() when KEY's config-keys.psv
    row is present but its `type` is unrecognized, or its `default` is empty
    or not a legal value of that type, as in a row truncated mid-line.
    This is the same interrupted-stow-relink/git-pull race _config.sh's own
    _config_resolve guards against with its own exit 4.
    Still a KeyError subtype, for the same reason ConfigSchemaEmptyError is."""


class _MalformedStateLine(Exception):
    """Raised by _parse_state_line for a non-blank, non-comment line that
    fails claude-config.toml's `key = value` grammar."""


def _parse_state_line(raw_line: str) -> tuple[str, str] | None:
    """Parse one claude-config.toml line, mirroring _config.sh's
    _config_line_key_value exactly: the value subset is exactly `true`,
    `false` (bare only), or a `[a-z0-9_-]+` token wrapped in one matching
    pair of double quotes (e.g. `"dollars"`) -- no escapes, no arrays, no
    tables, so a TOML table/array/multi-line-string line always fails
    rather than being partially understood. Genuine TOML writes a boolean
    bare and any other scalar quoted. `true`/`false` are therefore rejected
    if quoted, and every other value is rejected if bare. config-keys.psv
    holds only `bool` and `enum:X` keys today, so this literal-driven rule
    needs no schema lookup of its own: a `bool` key never accepts anything
    but bare `true`/`false`, and an `enum:X` key's own literal is the only
    bare-alphanumeric value left. A trailing CR (tolerating a CRLF line
    mixed into an otherwise-LF file) is stripped here, not by the caller --
    both readers strip it in the same place.

    Returns None for a blank line or a full-line '#' comment (never
    warned). Raises _MalformedStateLine for anything else that fails the
    grammar -- the caller decides whether/how to warn (a hand-edit typo
    affects only that one key, not the whole document).

    The value is case-folded to lowercase before the subset check (this
    repo's own key names are already lowercase snake_case, so only the
    value needs folding), matching _config.sh's tr-based fold so a
    hand-authored `TRUE`/`True`/`FALSE` still resolves identically in both
    readers.
    """
    line = raw_line[:-1] if raw_line.endswith("\r") else raw_line
    trimmed = line.strip(_ASCII_WHITESPACE)
    if not trimmed or trimmed.startswith("#"):
        return None
    if "=" not in trimmed:
        raise _MalformedStateLine(raw_line)
    key_part, _, value_part = trimmed.partition("=")
    key = key_part.strip(_ASCII_WHITESPACE)
    value = value_part.strip(_ASCII_WHITESPACE).lower()
    if not key or any(ch not in _KEY_CHARS for ch in key):
        raise _MalformedStateLine(raw_line)
    quoted = False
    if len(value) >= 2 and value[0] == '"' and value[-1] == '"':
        value = value[1:-1]
        quoted = True
    if not value or any(ch not in _VALUE_CHARS for ch in value):
        raise _MalformedStateLine(raw_line)
    if value in ("true", "false"):
        if quoted:
            raise _MalformedStateLine(raw_line)
    elif not quoted:
        raise _MalformedStateLine(raw_line)
    return key, value


_KEY_CHARS = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-")
_VALUE_CHARS = frozenset("abcdefghijklmnopqrstuvwxyz0123456789_-")


def _value_matches_schema_type(value: str, type_: str) -> bool:
    """True iff VALUE is a legitimate value for a `bool` or `enum:X`-typed
    key -- mirrors _config.sh's _config_read_key_from_file type-validation
    case statement exactly, using the same TYPE strings _config_set already
    validates against at write time."""
    if type_ == "bool":
        return value in ("true", "false")
    if type_.startswith("enum:"):
        return value in ("false", type_.removeprefix("enum:"))
    return True


def _state_file_lines(state_file: Path) -> list[str]:
    return state_file.read_text(encoding="utf-8", errors="replace").removeprefix("\ufeff").split("\n")


def _read_key_from_file(key: str, type_: str, state_file: Path, known_keys: frozenset[str]) -> str | None:
    """KEY's value from STATE_FILE, or None if the file is absent or has no
    conforming row for KEY. A duplicate KEY row is not rejected -- the LAST
    occurrence wins, matching _config_set's own last-write-wins rewrite
    semantics. Every malformed line is warned once, to stderr, truncated to
    80 chars, mirroring _config_read_key_from_file exactly -- regardless of
    whether that line belongs to KEY or a different key, since this
    function already has to walk the whole file.

    A row for KEY whose value passes the generic grammar check but fails
    TYPE (KEY's own config-keys.psv `type`, e.g. a `bool` key's value being
    neither `true` nor `false`) is warned and skipped the same way, not
    returned as authoritative -- otherwise a hand-edit typo on a bool key
    would resolve as "enabled" under config_enabled's own
    any-value-but-false rule, the wrong direction for a key whose off-state
    contract is security-relevant.

    A line whose key is grammatically valid but not in KNOWN_KEYS (a case-
    or spelling-typo'd key) is a distinct case from a malformed line -- it
    parses cleanly and would otherwise sit silently ignored forever, since
    no lookup ever queries that exact misspelled string. Warned once, to
    stderr, truncated to 80 chars, mirroring
    _config_read_key_from_file's own distinct unrecognized-key warning.
    """
    try:
        lines = _state_file_lines(state_file)
    except OSError:
        return None
    result: str | None = None
    for raw_line in lines:
        try:
            parsed = _parse_state_line(raw_line)
        except _MalformedStateLine:
            truncated = raw_line[:80]
            print(f"_config.py: warning: skipping malformed line in {state_file}: {truncated}", file=sys.stderr)
            continue
        if parsed is None:
            continue
        parsed_key, value = parsed
        if parsed_key not in known_keys:
            truncated = raw_line[:80]
            print(
                f"_config.py: warning: skipping line for unrecognized key in {state_file}: {truncated}",
                file=sys.stderr,
            )
            continue
        if parsed_key == key:
            if not _value_matches_schema_type(value, type_):
                truncated = raw_line[:80]
                print(f"_config.py: warning: skipping malformed line in {state_file}: {truncated}", file=sys.stderr)
                continue
            result = value
    return result


def config_value(key: str, config_dir_override: Path | str | None = None) -> str | None:
    """KEY's effective value ("true", "false", or an enum literal): KEY's row
    in the one config dir's claude-config.toml, else the schema default.
    None if the config dir could not be resolved -- this module's counterpart
    to _config.sh's exit code 2.

    Raises KeyError if KEY has no schema row (see module docstring).
    Raises ConfigSchemaEmptyError (a KeyError subtype) if config-keys.psv
    was read successfully but produced zero rows at all -- see that
    class's own docstring.
    Raises ConfigSchemaRowTruncatedError (also a KeyError subtype) if
    KEY's own row is present but its `type` or `default` is unusable -- see
    that class's own docstring.

    config_dir_override lets a caller that already has its own config dir
    (e.g. transcript-analysis.py's --all-accounts loop, one
    account_config_dir per iteration) skip re-resolving it -- mirrors
    _config.sh's own CONFIG_DIR_OVERRIDE parameter. An empty-string override
    is treated the same as no override at all, matching _config.sh's `[ -n
    "$config_dir_override" ]` test -- but only for a `str` argument. A
    `Path("")` argument is NOT treated as "no override".
    pathlib normalizes `Path("")` to the truthy `PosixPath('.')`, so the
    `if config_dir_override` check above passes and resolves against cwd.
    This is not currently reachable -- no call site in this repo constructs
    a `Path("")` override. A future caller that does would silently get
    cwd instead of "no override".
    """
    all_rows = schema()
    if not all_rows and os.access(_SCHEMA_FILE, os.R_OK):
        raise ConfigSchemaEmptyError(key)
    row = all_rows[key]
    # A `default` that an interrupted git pull cut mid-word, such as `fal`,
    # would read as enabled. The other tests cover what
    # _value_matches_schema_type accepts: any value for an unrecognized type,
    # and an empty one for a row cut just after `enum:`.
    if (
        not row.default
        or not (row.type == "bool" or row.type.startswith("enum:"))
        or not _value_matches_schema_type(row.default, row.type)
    ):
        raise ConfigSchemaRowTruncatedError(key)

    if config_dir_override:
        directory = Path(config_dir_override)
    else:
        try:
            directory = config_dir()
        except ValueError:
            return None
    value = _read_key_from_file(key, row.type, directory / _STATE_FILENAME, frozenset(all_rows))
    return row.default if value is None else value


def config_enabled(key: str, config_dir_override: Path | str | None = None) -> bool | None:
    """Boolean wrapper over config_value: True (enabled), False (disabled),
    None (config dir unresolvable -- see config_value's own docstring). Any
    resolved value other than the literal "false" counts as enabled -- an
    enum-typed key's only "off" value is "false", so e.g.
    pr_cost_disclosure resolving to "dollars" is enabled.
    """
    value = config_value(key, config_dir_override)
    if value is None:
        return None
    return value != "false"


def opt_in_unusable(key: str, directory: Path) -> bool:
    """True iff DIRECTORY's claude-config.toml exists but cannot be read, or holds a line for KEY that cannot be applied.

    config_value() passes over such a file or line, so its answer can differ from what the file's author meant.
    A line the parser rejects counts as KEY's when it contains KEY's name, because the parser does not say which key it was.
    _config.sh has no counterpart.
    """
    type_ = schema()[key].type
    state_file = directory / _STATE_FILENAME
    try:
        lines = _state_file_lines(state_file)
    except FileNotFoundError:
        # A dangling link is a file that cannot be read, not an absent one.
        return state_file.is_symlink()
    except OSError:
        return True
    for raw_line in lines:
        try:
            parsed = _parse_state_line(raw_line)
        except _MalformedStateLine:
            if key in raw_line:
                return True
            continue
        if parsed is not None and parsed[0] == key and not _value_matches_schema_type(parsed[1], type_):
            return True
    return False
