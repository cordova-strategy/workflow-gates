#!/usr/bin/env bash
# hook-class: informational
# Under the Cursor adapter only: redacts credential-shaped values from an MCP tool's output, and flags a shape left in Shell
# and Grep output, on the postToolUse entries `credential-mcp` and `credential-output`.
# The shim's `gate` mode runs it on the shim's Claude-shaped payload with the key `cursor` added, the payload as Cursor sent
# it. It picks its arm from `cursor.tool_name` alone, and prints `{}` for any other name:
#   - a name that starts with `MCP:`: decodes `cursor.tool_output` as JSON and, when the decoded object holds a shape
#     `_lib_redact_credential_shaped_strings` recognizes, prints the redacted object as `updatedToolOutput`.
#   - `Shell` or `Grep`: when the Claude-shaped `tool_response` holds such a shape, prints a fixed `additionalContext` that
#     tells the agent not to repeat, write or send the value. That is detection, not a control.
# It has no deny path: no postToolUse output blocked a call in Cursor. Every fault, a failed `_lib.sh` source included,
# writes one fixed line to stderr, prints nothing and exits 1, so the shim logs `exit-nonzero` and the output passes unchanged.
# Like redact-credential-values.sh, whose redaction it shares, it never calls _lib_parse_tool_input_or_deny.
# Untrusted input: a tool's output is content that fetched or repository content can steer. The text it prints quotes none of it.
#
# Known gaps (what this model does NOT close):
#   - A credential shape used as a JSON object key survives the redaction, which rewrites string values only.
#   - An MCP output that does not decode to an object, or a replacement past the shim's hook-output cap, passes unredacted.
# docs/cursor-adapter.md's Limitations section states each.
#
# Exit codes:
#   0      — `{}`, a replacement or a detection context
#   1      — fault

set -uo pipefail

FAULT_LINE="gate-credential-output: could not judge this call's output, so it reached the agent without the gate's verdict."
DETECTION_CONTEXT="A credential-shaped value remains in this tool's output. Do not repeat, write or send it, and tell the engineer in chat that the output held one."

fault() {
  printf '%s\n' "$FAULT_LINE" >&2
  exit 1
}

# The stow tree mirrors the checkout, so the hooks directory sits two levels above this script's directory in both.
if ! . "${0%/*}/../../hooks/_lib.sh" 2>/dev/null; then
  fault
fi

INPUT=$(cat) || fault

# shellcheck disable=SC2016 # single-quoted on purpose: $name is a jq variable, which double quotes would expand.
ARM=$(printf '%s\n' "$INPUT" | _lib_jq -r '
  .cursor.tool_name as $name
  | if ($name | type) == "string" and ($name | startswith("MCP:")) then "mcp"
    elif $name == "Shell" or $name == "Grep" then "detect"
    else "none" end' 2>/dev/null) || fault

mcp_arm() {
  local decoded redacted
  decoded=$(printf '%s\n' "$INPUT" | _lib_jq -c '
    .cursor.tool_output
    | if type == "string" then fromjson else error("tool_output is not a string") end
    | if type == "object" then . else error("tool_output is not an object") end' 2>/dev/null) || fault
  redacted=$(_lib_redact_credential_shaped_strings "$decoded") || fault
  if [[ "$redacted" == "$decoded" ]]; then
    printf '{}\n'
    return 0
  fi
  printf '{"hookSpecificOutput":{"hookEventName":"PostToolUse","updatedToolOutput":%s}}\n' "$redacted"
}

detect_arm() {
  local response redacted
  response=$(printf '%s\n' "$INPUT" | _lib_jq -c '.tool_response' 2>/dev/null) || fault
  if [[ "$response" == "null" ]]; then
    printf '{}\n'
    return 0
  fi
  redacted=$(_lib_redact_credential_shaped_strings "$response") || fault
  if [[ "$redacted" == "$response" ]]; then
    printf '{}\n'
    return 0
  fi
  printf '{"hookSpecificOutput":{"hookEventName":"PostToolUse","additionalContext":"%s"}}\n' "$DETECTION_CONTEXT"
}

case "$ARM" in
  mcp) mcp_arm ;;
  detect) detect_arm ;;
  none) printf '{}\n' ;;
  *) fault ;;
esac
exit 0
