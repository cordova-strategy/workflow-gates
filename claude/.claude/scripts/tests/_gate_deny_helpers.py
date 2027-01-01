"""Gate-denial transcript records that several test families share."""
from __future__ import annotations

from transcript_analysis import denials

from .conftest import _hook_deny_current

_ROUTING_DENY_LABEL_TEXT = "review-orchestrator routing"


def _routing_deny_record(
    tool_use_id: str, *, shape: str = "current", branch: str = "feat", ts: str | None = None,
    body: str = "routing sentinel body",
) -> dict:
    """A review-orchestrator routing gate denial in either transcript shape: "current" (an is_error tool_result)
    or "legacy" (a hook_blocking_error attachment).

    The message starts with the gate's own "Blocked by ... gate:" wording. The assertion fails a fixture whose
    wording denials._denial_hook_label no longer labels as the routing gate, so a reworded gate cannot leave
    every deny test passing for the wrong reason.
    """
    message = f"Blocked by {_ROUTING_DENY_LABEL_TEXT} gate: {body}"
    denial_label = denials._denial_hook_label("", message)
    assert denial_label == _ROUTING_DENY_LABEL_TEXT, denial_label
    if shape == "current":
        return _hook_deny_current(message, tool_id=tool_use_id, ts=ts, branch=branch)
    assert shape == "legacy", shape
    record: dict = {
        "type": "attachment",
        "gitBranch": branch,
        "attachment": {
            "type": "hook_blocking_error",
            "hookName": _ROUTING_DENY_LABEL_TEXT,
            "toolUseID": tool_use_id,
            "blockingError": {"blockingError": message, "command": "x"},
        },
    }
    if ts:
        record["timestamp"] = ts
    return record
