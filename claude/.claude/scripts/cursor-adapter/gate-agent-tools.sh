#!/usr/bin/env bash
# hook-class: gate
# tier-threat-model: cooperative, untrusted-input
# Gate, under the Cursor adapter only: denies a subagent's tool call that the allowlist table does not permit to an
# active subagent of the call's parent conversation.
# The shim's `classify` entry runs it once per call that carries `parent_agent_id`, on the shim's Claude-shaped payload
# with two keys added:
#   - `agents`: every active-set entry of the parent, each an object holding `agent_type` and `agent_id`;
#   - `agent_tools`: the table `install` read from claude/.claude/agents/*.md, an agent name to its `tools:` list, or to
#     null for an agent with no `tools:` line.
# `tool_name` is the Claude name, or the Cursor name for a tool with no Claude equivalent, such as an MCP tool.
# Write, Edit and MultiEdit are one class, and so are Agent and Task.
# An entry whose type the table does not hold meets no limit, which matches Claude Code for a Cursor built-in agent.
# A consuming repo's own agent is the exception: docs/cursor-adapter.md's Limitations section states it.
# The call is denied only when the table denies the tool to every entry, and the deny then names every type in sorted
# order.
# An Agent or Task call is the exception: it is denied when the table denies the class to any entry, and the deny names
# each denying type in sorted order.
# Fails closed: a missing _lib.sh, an unparsable payload, or a malformed active set or table denies.
# Untrusted input: an entry's type and id are payload values a subagent start carried.
#
# Known gaps (what this model does NOT close):
#   - The set holds the entries present, so a subagent whose own entry is missing is checked as a sibling's entries.
#     docs/cursor-adapter.md's Limitations section states that masking.
#   - A restricted subagent passes for any tool outside the Agent class that a running sibling's type permits, and a
#     stale entry lends its type's tools the same way. docs/cursor-adapter.md's Limitations section states both.
#   - A call that carries no `parent_agent_id` is the main agent's and never reaches this gate. A Cursor CLI subagent's
#     calls carry none, so no limit here applies to them (docs/cursor-adapter.md's Limitations section).
#
# Exit codes:
#   0      — allow (no opinion)
#   0+JSON — deny

set -uo pipefail

DENY_GATE_LABEL="agent-tools"

# Minimal bootstrap so a failed `source` of _lib.sh below can still deny.
emit_deny() {
  printf 'Blocked by %s gate: %s\n' "$DENY_GATE_LABEL" "$1" >&2
  exit 2
}

# The stow tree mirrors the checkout, so the hooks directory sits two levels above this script's directory in both.
if ! . "${0%/*}/../../hooks/_lib.sh" 2>/dev/null; then
  # False positive: shellcheck's static pass doesn't model this stub-then-override redefinition, which resolves
  # correctly at call time (see _lib.sh's _lib_emit_deny comment).
  # shellcheck disable=SC2218
  emit_deny "could not source _lib.sh. For the recovery, see docs/hooks.md § \"Gate deadlock recovery\" in the claude-config repository; the user, not the agent, runs ./install.sh from the claude-config checkout in a separate terminal only if that runbook says so."
fi
emit_deny() { _lib_emit_deny "$1"; }

_lib_parse_tool_input_or_deny "could not parse tool-input JSON."

# Nothing when the call passes, else lines of JSON strings: the rule that denied it, `"any"` for the Agent class and
# `"every"` for any other tool, then the tool name, then one line per denying type in sorted order. jq's `-a` escapes every
# non-ASCII character, and its JSON quoting escapes a newline or a quote, so a tool name or a type cannot read as more text
# or carry a bidirectional or invisible character into the deny. `-r` is left out because it re-quotes a string under `-a`.
# jq exits nonzero, so the call denies, when `agents` is not a non-empty array of objects with a string `agent_type` or
# `agent_tools` is not an object whose every value is null or an array of strings.
# shellcheck disable=SC2016 # single-quoted on purpose: $type, $table, $tool, $tool_name, $types and $denying are jq variables, which double quotes would expand.
DENY_LINES=$(printf '%s\n' "$INPUT" | _lib_jq -ac '
  def tool_class: if . == "Write" or . == "Edit" or . == "MultiEdit" then "Write"
    elif . == "Agent" or . == "Task" then "Agent" else . end;
  def permits($table; $tool): . as $type
    | ($table | has($type) | not) or $table[$type] == null or ($table[$type] | map(tool_class) | any(.[]; . == $tool));
  if (.agents | type) != "array" or (.agents | length) == 0 or (.agent_tools | type) != "object"
    or any(.agents[]; type != "object" or (.agent_type | type) != "string")
    or any(.agent_tools[]; . != null and (type != "array" or any(.[]; type != "string")))
  then error("malformed")
  else
    .tool_name as $tool_name
    | ($tool_name | tool_class) as $tool
    | .agent_tools as $table
    | ([ .agents[].agent_type ] | unique) as $types
    | [ $types[] | select(permits($table; $tool) | not) ] as $denying
    | if $tool == "Agent" then
        if ($denying | length) == 0 then empty else "any", $tool_name, $denying[] end
      elif ($denying | length) < ($types | length) then empty
      else "every", $tool_name, $denying[] end
  end' 2>/dev/null)
JQ_STATUS=$?
if [[ "$JQ_STATUS" -ne 0 ]]; then
  emit_deny "could not read the call's active-set entries or the allowlist table from the payload. The cause can be transient, such as a jq call cut off at its time cap: retry this call once, and if it is denied again, stop and tell the engineer in chat."
  exit 0
fi
[[ -n "$DENY_LINES" ]] || exit 0
DENYING_RULE=${DENY_LINES%%$'\n'*}
DENY_DETAIL_LINES=${DENY_LINES#*$'\n'}
TOOL_JSON=${DENY_DETAIL_LINES%%$'\n'*}
DENYING_TYPE_LINES=${DENY_DETAIL_LINES#*$'\n'}
DENYING_TYPES=${DENYING_TYPE_LINES//$'\n'/, }

if [[ "$DENYING_RULE" == '"any"' ]]; then
  # hook-shim.py's AGENT_CLASS_RULE_SENTENCE holds this text, and the shim adds its running-sibling sentence to a deny carrying it.
  RULE_SENTENCE="An Agent or Task call is denied when any active subagent type of this conversation is not permitted it."
else
  RULE_SENTENCE="The call is denied because no active subagent type of this conversation is permitted the tool."
fi
emit_deny "the allowlist table does not permit the tool ${TOOL_JSON} to the active subagent type(s) ${DENYING_TYPES} of this conversation. ${RULE_SENTENCE} If no such subagent is running under this conversation, the entry is stale, and the engineer starts a new conversation (Recovery entry \"A stale active-set entry\" in docs/cursor-adapter.md)."
exit 0
