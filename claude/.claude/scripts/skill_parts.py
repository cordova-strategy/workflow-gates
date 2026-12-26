#!/usr/bin/env python3
"""Writes and removes the credit require-skill-part-read.sh reads: one empty file per skill part a context has Read.

The file is `<config dir>/.skill-part-reads.d/<session id>/<context>/<skill>/<NAME>.md`.
The context is a subagent's `agent_id`, or `main`.
track-skill-part-reads.sh is the caller.

Usage:
    skill_parts.py record --config-dir=<dir> --session=<id> --context=<id or main>    (the hook payload on stdin)
    skill_parts.py clear --config-dir=<dir> --session=<id> [--context=<id or main>]

Each subcommand exits 0, prints nothing to stdout, and logs one stderr line for a failure it detects.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
from pathlib import Path

CREDIT_ROOT_NAME = ".skill-part-reads.d"
MAIN_CONTEXT = "main"

# Mirrors _lib.sh's _LIB_SESSION_ID_COMPONENT_CHAR_REGEX.
_SAFE_COMPONENT = re.compile(r"[-A-Za-z0-9_]+")
_PART_FILE_NAME = re.compile(r"[A-Z][A-Z0-9_]*\.md")


class RefusedCredit(Exception):
    """A credit path this script will not write or remove through."""


def is_safe_component(value: str) -> bool:
    return _SAFE_COMPONENT.fullmatch(value) is not None


def skill_part_of(file_path: str) -> tuple[str, str] | None:
    """The skill and file name of a skill part's path, `skills/<skill>/parts/<NAME>.md`, or None for any other path.

    The split is lexical, so a path through a symlinked directory still counts.
    """
    components = file_path.split("/")[-4:]
    if len(components) < 4:
        return None
    skills_dir, skill, parts_dir, file_name = components
    if skills_dir != "skills" or parts_dir != "parts":
        return None
    if not is_safe_component(skill) or not _PART_FILE_NAME.fullmatch(file_name):
        return None
    return skill, file_name


def _line_count(file_path: str) -> int | None:
    """Newline count plus one, which is the Read tool's `totalLines`. None when the file cannot be read."""
    try:
        return Path(file_path).read_bytes().count(b"\n") + 1
    except (OSError, ValueError):
        return None


def covers_whole_file(tool_input: dict, file_path: str) -> bool:
    """Whether the Read's `offset` and `limit` values span the file. A key's presence alone decides nothing."""
    offset = tool_input.get("offset")
    limit = tool_input.get("limit")
    if offset is not None and not (isinstance(offset, int) and offset <= 1):
        return False
    if limit is None:
        return True
    if not isinstance(limit, int):
        return False
    line_count = _line_count(file_path)
    return line_count is not None and limit >= line_count


def _refuse_symlink(path: Path) -> None:
    if path.is_symlink():
        raise RefusedCredit(f"refusing the symlink at {str(path)!r}")


def record(config_dir: Path, session_id: str, context: str, payload_bytes: bytes) -> None:
    """Credit `context` with the part a Read payload names, when the Read returned the whole file."""
    # json.loads decodes the bytes itself, so the locale never decodes the file text a payload carries.
    payload = json.loads(payload_bytes)
    tool_input = payload.get("tool_input") if isinstance(payload, dict) else None
    file_path = tool_input.get("file_path") if isinstance(tool_input, dict) else None
    if not isinstance(file_path, str):
        return
    part = skill_part_of(file_path)
    if part is None or not covers_whole_file(tool_input, file_path):
        return
    skill, file_name = part

    directory = config_dir
    for component in (CREDIT_ROOT_NAME, session_id, context, skill):
        directory = directory / component
        _refuse_symlink(directory)
        directory.mkdir(parents=True, exist_ok=True)
    credit = directory / file_name
    _refuse_symlink(credit)
    credit.touch()


def clear(config_dir: Path, session_id: str, context: str) -> None:
    """Remove `context`'s credit. Removes nothing when a symlink sits on or under its directory."""
    context_dir = config_dir
    for component in (CREDIT_ROOT_NAME, session_id, context):
        context_dir = context_dir / component
        _refuse_symlink(context_dir)
    if not context_dir.exists():
        return
    for directory, subdirectory_names, file_names in os.walk(context_dir):
        for name in (*subdirectory_names, *file_names):
            _refuse_symlink(Path(directory) / name)
    shutil.rmtree(context_dir)


def _parse_arguments(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="skill_parts.py")
    subcommands = parser.add_subparsers(dest="command", required=True)
    for command in ("record", "clear"):
        subparser = subcommands.add_parser(command)
        subparser.add_argument("--config-dir", required=True, type=Path)
        subparser.add_argument("--session", required=True)
        subparser.add_argument("--context", required=command == "record", default=MAIN_CONTEXT)
    return parser.parse_args(argv)


def main(argv: list[str]) -> int:
    arguments = _parse_arguments(argv)
    try:
        if not (is_safe_component(arguments.session) and is_safe_component(arguments.context)):
            raise RefusedCredit("refusing an unsafe session or context id")
        if arguments.command == "record":
            record(arguments.config_dir, arguments.session, arguments.context, sys.stdin.buffer.read())
        else:
            clear(arguments.config_dir, arguments.session, arguments.context)
    # ValueError covers a payload that is not JSON text, and RecursionError one nested too deeply to decode.
    except (RefusedCredit, OSError, ValueError, RecursionError) as failure:
        print(f"skill_parts.py {arguments.command}: {type(failure).__name__}: {failure}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
