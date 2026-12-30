#!/usr/bin/env bash
# hook-class: informational
set -uo pipefail
# Records which skill part files each context has Read, for require-skill-part-read.sh.
# Rationale and recovery: docs/design-decisions/gated-skill-parts.md.
#
# PostToolUse(Read) credits a Read of `skills/<skill>/parts/<NAME>.md` when `offset` is absent or at most 1,
# and `limit` is absent or at least the file's line count.
# The response body is not checked.
# The credit is keyed by the payload's `session_id`, and by `agent_id` or `main`.
#
# SessionStart(compact) removes the credit of the compacted context, because a compaction can leave that context
# without the Read text.
#
# Writes nothing to stdout and always exits 0.
# A `_lib.sh` that does not load, a failed field read, and a failed write or clear each leave a line on stderr.
# A failed field read records and clears nothing.
# A failed clear leaves credit in place.
# An unusable id or an unresolvable config dir writes nothing.

INPUT=$(cat)

# Runs before _lib.sh and jq, so a payload matching no pattern here costs no library load or jq call.
case "$INPUT" in
  */parts/* | *'"compact"'*) ;;
  *) exit 0 ;;
esac

if ! . "${0%/*}/_lib.sh" 2>/dev/null; then
  printf 'track-skill-part-reads: could not source _lib.sh; nothing recorded or cleared\n' >&2
  exit 0
fi

# One checked call, so a failed read is never taken for an absent field.
if ! PAYLOAD_FIELDS=$(printf '%s\n' "$INPUT" |
  _lib_jq -r '[.tool_name, .source, .session_id, .agent_id] | map(. // "" | tostring) | join("\u001f")' 2>/dev/null); then
  printf 'track-skill-part-reads: could not read the payload fields; nothing recorded or cleared\n' >&2
  exit 0
fi
# Unit Separator is not IFS whitespace, so an empty field keeps its place.
IFS=$'\x1f' read -r -d '' TOOL_NAME SOURCE SESSION_ID AGENT_ID < <(printf '%s' "$PAYLOAD_FIELDS")

case "$TOOL_NAME" in
  Read) ACTION=record ;;
  '')
    [ "$SOURCE" = "compact" ] || exit 0
    ACTION=clear
    ;;
  *) exit 0 ;;
esac

CONTEXT_ID="${AGENT_ID:-main}"
# Both ids become path components.
_lib_valid_session_id_component "$SESSION_ID" || exit 0
_lib_valid_session_id_component "$CONTEXT_ID" || exit 0

CONFIG_DIR=$(_lib_config_dir) || exit 0

# A here-string, not a pipe: `clear` never reads stdin, and a writer killed by SIGPIPE would read as its failure.
if ! _lib_capped python3 -I "${0%/*}/../scripts/skill_parts.py" "$ACTION" \
  "--config-dir=$CONFIG_DIR" "--session=$SESSION_ID" "--context=$CONTEXT_ID" <<< "$INPUT"; then
  printf 'track-skill-part-reads: skill_parts.py %s did not complete\n' "$ACTION" >&2
fi

exit 0
