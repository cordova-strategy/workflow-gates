#!/usr/bin/env bash
# hook-class: gate
# tier-threat-model: cooperative, untrusted-input, irreversible
# Gate, under the Cursor adapter only: carries the `Bash` entries of `~/.claude/settings.json`'s `permissions.deny` and
# `permissions.ask` on a preToolUse `Shell` call, as Claude Code's permission engine does.
# The shim's `gate` mode runs it on the shim's Claude-shaped payload plus a `cursor` key.
# The `cursor` key holds the payload as Cursor sent it.
# `tool_input.command` has the pin prefix stripped.
# It picks its arm from `cursor.hook_event_name` and `cursor.tool_name` alone:
#   - preToolUse `Shell`: the command is checked.
#   - any other call, a payload whose `cursor` key is absent or JSON `null` included: allowed with exit 0 and no output.
#   - a `cursor` that is neither an object nor JSON `null`: the fault deny.
# A checked call reads `permissions` from `$HOME/.claude/settings.json` on every call, so a change takes effect with no install.
# `settings_permissions_verdict` in hooks/_settings-permissions-lib.sh matches the command against both lists:
#   - a fragment that matches a deny entry is denied, wherever a fragment that matches an ask entry sits.
#   - otherwise a fragment that matches an ask entry gets an `ask` envelope, which the shim turns into the ask-in-chat deny,
#     so the engineer runs that command in a terminal.
# Fails closed: a missing _lib.sh or a lib that serves no verdict denies with a recovery text, and every other fault denies
# with one fixed text, except a payload field that carries a U+001F byte, which `_lib_parse_tool_input_or_deny` denies with its
# own text. The faults include an unparsable payload, a command that is absent or not a string, a failed verdict call,
# and each settings-read cause that `docs/cursor-adapter.md` § "A permissions-deny fault on every Shell call" lists.
# A `permissions`, `deny` or `ask` of JSON `null` or `false` reads as absent and allows.
# Every text it prints is a constant that quotes no part of the payload.
# Untrusted input: the command is a payload value that fetched or repository content can steer.
#
# Known gaps (what this model does NOT close), each accepted:
#   - A command passes whenever its fragment holds text that the entry's pattern does not cover, before the entry's first word
#     or after its last, because the splitter cuts only at `;`, `&&`, `||`, `|`, `$(`, a backtick and a newline,
#     and a fragment matches only as a whole; the items below include examples of that class and other accepted gaps, not a
#     full list.
#   - A command after a lone `&`, `{`, `then`, `do` or `else` passes, because the splitter leaves it joined and a fragment
#     matches only as a whole.
#   - A command after `|&` passes, because the splitter cuts at the `|` and the next fragment starts with `&`.
#   - The first command inside a process substitution, such as `sudo x` in `cat <(sudo x)` or `tee >(sudo x)`, passes,
#     because the splitter does not cut at `<(` or `>(`.
#   - A keyword-led fragment such as `if sudo x`, `while sudo x` or `! sudo x` passes, because a fragment matches only as a whole.
#   - A command inside nested parentheses passes, because the splitter trims one leading `(` and one trailing `)` per fragment.
#   - A tab or a run of spaces between words passes where the entry has one space.
#   - A leading `VAR=value` passes.
#   - A wrapper such as `env`, `command`, `nice` or `time` passes.
#   - A path-qualified command word passes.
#   - An interpreter form passes: `bash -c`, `sh -c`, `eval` and `xargs` start the fragment with their own word.
#   - Shell indirection passes.
#   - A case variant passes on a case-insensitive volume.
#   - A backslash-newline break inside an entry's fixed words passes, the space before a trailing `*` included.
#   - A backslash-newline break after the last word of an entry with no trailing `*`, where the next line starts with an operator
#     or is empty, passes.
#   - A trailing redirect such as `2>&1` on the command of a deny or ask entry with no trailing `*` passes, because the
#     splitter does not cut at `>`.
#   - A trailing lone `&` on the command of a deny or ask entry with no trailing `*` passes, because the fragment keeps the `&`.
#   - Text after the `)` of a command substitution, as in `: $(<command>) x`, passes, because the fragment keeps that text.
#   - An entry whose pattern holds a quote or a backslash passes.
#   - An entry whose pattern holds a splitting operator (`;`, `&&`, `||`, `|`, `$(` or a backtick) passes.
#   - An entry whose pattern starts with `(` or ends in `)` passes.
#   - An entry whose pattern starts with whitespace, or ends with whitespace other than one space, passes.
#   - An entry whose pattern is empty or holds a newline passes.
#   - A bare `Bash` entry never matches.
#   - A legacy `Bash(<command>:*)` entry never matches.
#   - A `Bash` rule is not carried for Cursor's Delete tool, which the adapter also maps to `Bash`, because the entry's matcher
#     is `^Shell$`.
# Over-reach: a line of a heredoc body or a quoted message that starts with an entry's command denies the whole call.
# Coverage: the entry covers a Shell call only where preToolUse(Shell) fires. A call that reaches beforeShellExecution alone
# passes `pin-check` when its command starts with an exact pin prefix the agent wrote, and no sitting has observed whether any
# route does so.
# docs/cursor-adapter.md's "Settings permissions" section states each.
#
# Exit codes:
#   0      — allow (no opinion)
#   0+JSON — deny or ask
#   2      — deny through _lib_emit_deny's fallback or the bootstrap, when jq cannot encode the reason

set -uo pipefail

DENY_GATE_LABEL="settings-permissions"

# Minimal bootstrap so a failed `source` of _lib.sh below can still deny.
emit_deny() {
  printf 'Blocked by %s gate: %s\n' "$DENY_GATE_LABEL" "$1" >&2
  exit 2
}

# The stow tree mirrors the checkout, so `../../hooks` from this script's directory is the hooks directory in both.
if ! . "${0%/*}/../../hooks/_lib.sh" 2>/dev/null; then
  # False positive: shellcheck's static pass doesn't model this stub-then-override redefinition, which resolves
  # correctly at call time (see _lib.sh's _lib_emit_deny comment).
  # shellcheck disable=SC2218
  emit_deny "could not source _lib.sh. For the recovery, see docs/hooks.md § \"Gate deadlock recovery\" in the claude-config repository; the user, not the agent, runs ./install.sh from the claude-config checkout in a separate terminal only if that runbook says so."
fi
emit_deny() { _lib_emit_deny "$1"; }

# A library that loads but defines nothing, such as an empty file, sources cleanly, so the function is checked too.
if ! . "${0%/*}/../../hooks/_settings-permissions-lib.sh" 2>/dev/null || ! declare -F settings_permissions_verdict >/dev/null; then
  emit_deny "could not source _settings-permissions-lib.sh, so every Shell call is denied. Stop and tell the engineer in chat. The engineer, not the agent, restores claude/.claude/hooks/_settings-permissions-lib.sh in the claude-config checkout from git, or runs ./install.sh from that checkout when the file is only unlinked, in a separate terminal."
  exit 0
fi

FAULT_TEXT='could not check this call against the permissions in ~/.claude/settings.json, for example because that file is absent, unreadable or not valid JSON, so it is denied. Retry this call once, since a write in progress can cause it. If it is denied again, stop and tell the engineer in chat. The engineer follows Recovery entry "A permissions-deny fault on every Shell call" in docs/cursor-adapter.md of the claude-config repository.'
DENY_TEXT='this command matches a permissions.deny entry of ~/.claude/settings.json, so it is denied. Do not run it or a variant of it. If the task needs the command, the engineer runs it in a separate terminal outside this session. A line of the command text that starts with the command of an entry, such as a message or heredoc body line, is enough to match. Put such text in a file that you write with your file-write tool, and pass the file by path.'
# shellcheck disable=SC2016 # single-quoted on purpose: the text names "$CLAUDE_CONFIG_DIR" literally, which double quotes would expand.
ASK_TEXT='this command matches a permissions.ask entry of ~/.claude/settings.json, which the engineer must approve. The engineer runs the command in a separate terminal outside this session, from the working directory of this session and with the CLAUDE_CONFIG_DIR of this session. Get both values from one Shell call that runs pwd and echo "$CLAUDE_CONFIG_DIR", and give them to the engineer in chat with the command. Do no step that needs the command until the engineer says it ran. Once the engineer says it ran, go on with the task without running the command yourself.'

# The settings file is usable when it holds one JSON object whose `permissions`, when present, is an object whose `deny` and
# `ask`, when present, are lists of strings. docs/cursor-adapter.md's Recovery entry gives it as `jq -e -s '<filter>'`.
SETTINGS_SHAPE_FILTER='length == 1 and (.[0] | type == "object" and ((.permissions // {}) | type == "object" and all((.deny // []), (.ask // []); type == "array" and all(type == "string"))))'

fault() {
  emit_deny "$FAULT_TEXT"
  exit 0
}

_lib_parse_tool_input_or_deny "$FAULT_TEXT"

ask() {
  local reason_json
  reason_json=$(printf '%s' "$ASK_TEXT" | _lib_jq -Rs . 2>/dev/null) || fault
  [[ -n "$reason_json" ]] || fault
  printf '{"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"ask","permissionDecisionReason":%s}}\n' "$reason_json"
  exit 0
}

# One record per line: `D` or `A` for the deny or ask list, then the interior of a `Bash(...)` entry. An interior that is empty
# or holds a newline is skipped, so a record never spans two lines. A file the filter rejects raises a jq error.
# shellcheck disable=SC2016 # single-quoted on purpose: $tag, $list and $permissions are jq variables, which double quotes would expand.
SETTINGS_RECORDS_PROGRAM='
  def records($tag; $list):
    $list[]
    | select(startswith("Bash(") and endswith(")"))
    | .[5:-1]
    | select(length > 0 and (contains("\n") | not))
    | $tag + .;
  if ('"$SETTINGS_SHAPE_FILTER"') then
    (.[0].permissions // {}) as $permissions
    | records("D"; $permissions.deny // []), records("A"; $permissions.ask // [])
  else error("settings.json holds no usable permissions object") end'

shell_arm() {
  local records verdict
  printf '%s\n' "$INPUT" | _lib_jq -e '.tool_input.command | type == "string"' >/dev/null 2>&1 || fault
  records=$(_lib_jq -r -s "$SETTINGS_RECORDS_PROGRAM" "${HOME:-}/.claude/settings.json" 2>/dev/null) || fault
  verdict=$(settings_permissions_verdict "$COMMAND" "$records") || fault
  case "$verdict" in
    deny)
      emit_deny "$DENY_TEXT"
      exit 0
      ;;
    ask) ask ;;
    "") ;;
    *) fault ;;
  esac
}

# shellcheck disable=SC2016 # single-quoted on purpose: $event and $name are jq variables, which double quotes would expand.
ARM=$(printf '%s\n' "$INPUT" | _lib_jq -r '
  .cursor.hook_event_name as $event
  | .cursor.tool_name as $name
  | if $event == "preToolUse" and $name == "Shell" then "shell" else "none" end' 2>/dev/null) || fault

case "$ARM" in
  shell) shell_arm ;;
  none) ;;
  *) fault ;;
esac
exit 0
