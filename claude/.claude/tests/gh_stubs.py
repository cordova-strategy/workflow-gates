"""Stand-in `gh` source and the open-PR base query's arguments, for tests in more than one test tree."""

from __future__ import annotations

import textwrap

# pr-diff-against-base.sh and branch-divergence-status.sh both pass this query's reply to _lib_open_pr_base.
_OPEN_PR_BASE_QUERY_ARGUMENTS = ["pr", "view", "--json", "state,baseRefName", "--jq", ".state, .baseRefName"]


def _gh_base_ref_shim_source(base_ref: str | None, state_reply: str | None = None) -> str:
    """base_ref=None models `gh pr view` failing (no PR open for this branch, or gh not authenticated),
    exercising pr-diff-against-base.sh's default-branch fallback path when no stack-base key is set.

    state_reply is the raw stdout of the stack-base path's `_OPEN_PR_BASE_QUERY_ARGUMENTS` call, so "" is an
    exit-0 empty reply. Matching the query exactly makes an altered `--jq` filter read as a gh failure.
    """
    body = "sys.exit(1)" if base_ref is None else f"print({base_ref!r})"
    state_body = "sys.exit(1)" if state_reply is None else f"sys.stdout.write({state_reply!r})"
    return textwrap.dedent(f"""\
        #!/usr/bin/env python3
        import sys
        args = sys.argv[1:]
        if args[:2] == ["pr", "view"] and "--json" in args and "baseRefName" in args:
            {body}
        elif args == {_OPEN_PR_BASE_QUERY_ARGUMENTS!r}:
            {state_body}
        else:
            sys.exit(1)
    """)
