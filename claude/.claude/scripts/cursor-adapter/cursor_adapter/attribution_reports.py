"""The flag and count lines `status` and `check` derive from the attribution registrations' log lines."""

from .core import OTHER_LABEL, capped_lines, load_shim
from .hooks_json import ATTRIBUTE_START_LABEL, ATTRIBUTE_STOP_LABEL, CLASSIFY_LABEL


def attribution_lines_of(lines, label):
    """The log lines of one attribution registration, selected by its label alone because each label is registered on one
    event and a refusal before the event is known logs no `ev`. Another registration on the same event logs the same refusals
    under its own label, so those lines are not counted."""
    return [fields for fields in lines if fields.get("reg") == label]


def failure_token_counts(attribution_lines, successful_entries):
    """Counts per token of the lines whose `entry` is not one of `successful_entries`. A line that logged an `entry` takes
    it with its `cause` as its token, and a line that logged none, such as a refused or faulted call, takes its `out`."""
    tokens = {}
    for fields in attribution_lines:
        entry = fields.get("entry")
        if entry in successful_entries:
            continue
        token = f"{entry} {fields.get('cause', OTHER_LABEL)}" if entry else fields.get("out", OTHER_LABEL)
        tokens[token] = tokens.get(token, 0) + 1
    return tokens


def attribution_log_lines(lines):
    """`status` and `check` lines from the attribution registrations' log lines, all flags or counts and never a finding,
    because the log lines outlive their cause.

    The start flags name every subagentStart that did not add an entry, by its token, and those that carried no
    `parent_agent_id`. The stop flags name every subagentStop that neither removed an entry nor found none, and the count
    line sets stops that removed an entry beside stops that found none."""
    shim = load_shim()
    starts = attribution_lines_of(lines, ATTRIBUTE_START_LABEL)
    start_tokens = failure_token_counts(starts, ("added",))
    flags = capped_lines(
        [
            f"flag: {count} subagentStart call(s) published no active-set entry ({token}); see the Recovery entry "
            f'"{shim.UNATTRIBUTED_HEADING}" in docs/cursor-adapter.md'
            for token, count in sorted(start_tokens.items())
        ],
        "subagentStart flag(s)",
    )
    no_parent = sum(1 for fields in starts if fields.get("out") == "no-parent")
    if no_parent:
        flags.append(
            f"flag: {no_parent} subagentStart call(s) carried no parent_agent_id (log lines with out=no-parent), a sign "
            "that Cursor changed the subagentStart payload. Compare a subagentStart payload with Cursor's hooks reference "
            "for the field that names the parent."
        )
    stops = attribution_lines_of(lines, ATTRIBUTE_STOP_LABEL)
    stop_tokens = failure_token_counts(stops, ("removed", "absent"))
    flags += capped_lines(
        [
            f"flag: {count} subagentStop call(s) could not remove an active-set entry ({token}), so that entry stays; see the "
            f'Recovery entry "{shim.STALE_ENTRY_HEADING}" in docs/cursor-adapter.md'
            for token, count in sorted(stop_tokens.items())
        ],
        "subagentStop flag(s)",
    )
    removed = sum(1 for fields in stops if fields.get("entry") == "removed")
    found_none = sum(1 for fields in stops if fields.get("entry") == "absent")
    if removed or found_none:
        flags.append(
            f"subagentStop calls: {removed} removed an active-set entry, {found_none} found none; see the Recovery entry "
            f'"{shim.STALE_ENTRY_HEADING}" in docs/cursor-adapter.md'
        )
    return flags


def unattributed_deny_count_line(lines):
    """`status`'s count of the calls the `classify` entry denied as unattributed, beside the subagentStarts that added an
    entry, or None when both are zero. It counts no pass, unreadable-entry or stale-install line, and no line of another
    registration on the same event for the same call."""
    denied = sum(1 for fields in lines if fields.get("reg") == CLASSIFY_LABEL and fields.get("out") == "unattributed")
    starts = attribution_lines_of(lines, ATTRIBUTE_START_LABEL)
    added = sum(1 for fields in starts if fields.get("entry") == "added")
    if not (denied or added):
        return None
    return (
        f"unattributed-subagent denies: {denied} call(s) beside {added} subagentStart call(s) that added an entry; see the "
        f'Recovery entry "{load_shim().UNATTRIBUTED_HEADING}" in docs/cursor-adapter.md'
    )
