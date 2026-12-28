"""Pins every `iter_sessions` call under transcript_analysis/ to session_scan.iter_root_sessions, the one enumeration of a
single root that also reads the root's transcript archive.

Not covered: a raw `glob`, `iterdir` or `scandir` of a projects root, which this check does not model.
Also not covered: an aliased import of `iter_sessions`, or passing the function as a value, because the check matches
only a call by the bare name or attribute `iter_sessions`.
"""
from __future__ import annotations

import ast

from helpers import REPO_ROOT

PACKAGE_DIR = REPO_ROOT / "claude" / ".claude" / "scripts" / "transcript_analysis"
_MODULE_LEVEL = "<module>"


def _iter_sessions_callers(source: str, file_name: str) -> set[tuple[str, str]]:
    """The (file, enclosing function) of every call to `iter_sessions`, by bare name or as an attribute."""
    callers: set[tuple[str, str]] = set()

    def visit(node: ast.AST, enclosing_function: str) -> None:
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            enclosing_function = node.name
        if isinstance(node, ast.Call):
            called = node.func
            by_bare_name = isinstance(called, ast.Name) and called.id == "iter_sessions"
            by_attribute = isinstance(called, ast.Attribute) and called.attr == "iter_sessions"
            if by_bare_name or by_attribute:
                callers.add((file_name, enclosing_function))
        for child in ast.iter_child_nodes(node):
            visit(child, enclosing_function)

    visit(ast.parse(source), _MODULE_LEVEL)
    return callers


def test_the_only_iter_sessions_caller_in_the_package_is_session_scan_iter_root_sessions():
    callers: set[tuple[str, str]] = set()
    for module_path in sorted(PACKAGE_DIR.glob("*.py")):
        callers |= _iter_sessions_callers(module_path.read_text(), module_path.name)

    assert callers == {("session_scan.py", "iter_root_sessions")}


def test_the_detector_reports_a_seeded_attribute_call_and_a_seeded_bare_call_outside_iter_root_sessions():
    seeded = (
        "def attribute_caller(root):\n"
        "    return corpus.iter_sessions(root)\n"
        "def bare_caller(root):\n"
        "    return iter_sessions(root)\n"
    )

    assert _iter_sessions_callers(seeded, "seeded.py") == {("seeded.py", "attribute_caller"), ("seeded.py", "bare_caller")}
