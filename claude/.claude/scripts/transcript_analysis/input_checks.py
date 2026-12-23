"""Checks shared by the subcommands that validate untrusted input: the refusal exit and the not-bool integer tests."""
from __future__ import annotations

import sys
from typing import NoReturn, TypeGuard

REFUSAL_EXIT_STATUS = 2


def refuse(message: str, exit_code: int = REFUSAL_EXIT_STATUS) -> NoReturn:
    """Print `message` to stderr as given, so a caller keeps its own prefix, and exit with `exit_code`."""
    print(message, file=sys.stderr)
    sys.exit(exit_code)


def is_integer(value: object) -> TypeGuard[int]:
    """True for an int, excluding bool, which subclasses int, so JSON `true` never passes as 1."""
    return isinstance(value, int) and not isinstance(value, bool)


def is_non_negative_integer(value: object) -> TypeGuard[int]:
    """True for an `is_integer` value that is at least zero."""
    return is_integer(value) and value >= 0
