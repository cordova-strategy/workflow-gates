#!/usr/bin/env bash
# hook-class: informational
# Warns on screen and to the agent when the harness PATH's python3 or shfmt is missing, does not answer or fails its check.
# It also warns on a python3 below _config.sh's floor, a shfmt that reports a version other than the one _config.sh requires, a PATH missing dirname or readlink, and a PATH with neither timeout nor gtimeout.
# SessionStart cannot refuse a session, so this hook only warns.
# Every path exits 0, and the hook prints nothing unless a check reports a cause, dirname or readlink is missing, or neither cap tool resolves.
# The settings.json registration's startup|resume matcher and the in-script .source filter must stay in sync.
# Only _config.sh's version constants, a digit-validated version, a status number and fixed text reach the output, so no path or free text reaches the screen or the model.
# _lib_jq builds the notice, so a quote in its text cannot break the JSON line.
# The agent text limits the agent to reporting, because the fix is the engineer's call.
# python3 is checked first, and a python3 notice ends the check without running shfmt, so one fault yields one notice. A missing dirname also skips the shfmt check.
# A bash below _config.sh's bash floor fails the _lib.sh source, so the hook then exits 0 with no notice.
# A missing or hung jq also ends the hook with no notice.
# The 2-second python3 cap and the shfmt check's 5-second parse and 2-second version caps need timeout or gtimeout on PATH, so the hook warns when neither resolves.
# On a machine with neither, a hung tool stalls session start until the harness cancels the hook, which then prints nothing.
# docs/hooks.md § "Python version" records that delivery in -p mode and to subagents is unverified.
# docs/hooks.md § "Gate deadlock recovery" holds the shfmt recovery.
# The hook may exceed the 100 ms per-fire budget in plugins/claude-hook-review/skills/claude-hook-review/SKILL.md § "7. Performance budget", because it starts jq, python3 twice and shfmt twice, and fires only at session start and resume.
set -uo pipefail
exec 2>/dev/null

INPUT=$(cat) || exit 0

if ! . "${0%/*}/_lib.sh" 2>/dev/null; then
  exit 0
fi

# .claude/rules/hook-conventions.md "Hook defense-in-depth": the hook filters .source itself.
payload_source=$(printf '%s\n' "$INPUT" \
  | _lib_jq -r 'select(.hook_event_name == "SessionStart" and (.source == "startup" or .source == "resume")) | .source') || exit 0
[ -n "$payload_source" ] || exit 0

readme_citation='See README.md § "Requirements" in the claude-config repository.'
recovery_citation='docs/hooks.md § "Gate deadlock recovery" in the claude-config repository'
readme_agent_duty="The agent's only duty is to tell the engineer in its next reply and point them to README.md § \"Requirements\" in the claude-config repository, and it does nothing else about this unless the engineer asks."

# The lookup _lib_capped_for uses. Neither tool resolving leaves every capped call uncapped.
cap_tool_line=""
if ! _lib_resolve_timeout_binary; then
  cap_tool_line="Neither timeout nor gtimeout is on the PATH Claude Code started with, so a hung shfmt or python3 stalls each command a hook parses until the harness's hook timeout, 600 seconds by default, with a deny that names no cause."
fi

# Gates that have loaded call both tools, and some allow or deny on the wrong cause without them.
dirname_found=1
command -v dirname >/dev/null 2>&1 || dirname_found=0
missing_tool_sentence=""
missing_tool_remedy=""
missing_tool_phrase=""
if [ "$dirname_found" -eq 0 ]; then
  missing_tool_phrase="dirname"
fi
if ! command -v readlink >/dev/null 2>&1; then
  missing_tool_phrase="${missing_tool_phrase:+$missing_tool_phrase or }readlink"
fi
if [ -n "$missing_tool_phrase" ]; then
  missing_tool_sentence="The PATH Claude Code started with has no $missing_tool_phrase, so some hooks allow calls they would otherwise check, and others deny calls naming the wrong cause."
  missing_tool_remedy="Put the directory that holds each missing tool on that PATH, and restart Claude Code."
fi

# These three values are chosen ceilings, not measured shim cold starts.
python3_probe_cap_seconds=2
shfmt_parse_cap_seconds=5
shfmt_version_cap_seconds=2

screen_lead=""
screen_citation=""
agent_lead=""
agent_duty=""

python3_floor_status=0
python3_found_version=$(_python3_floor_status _lib_capped_for "$python3_probe_cap_seconds") || python3_floor_status=$?
if [ "$python3_floor_status" -ne 0 ]; then
  python_floor="$_PYTHON_FLOOR_MAJOR.$_PYTHON_FLOOR_MINOR"
  if [ "$python3_floor_status" -eq 1 ]; then
    python3_state="is $python3_found_version"
    python3_remedy="Install Python $python_floor or newer, put its python3 first on that PATH, and restart Claude Code."
  else
    python3_state="is missing, reported no version, or did not answer within $python3_probe_cap_seconds seconds"
    python3_remedy="Run \`env python3 --version\` in this directory before installing anything: if it prints Python $python_floor or newer, python3 was only slow to answer and nothing needs installing. Otherwise install Python $python_floor or newer, put its python3 first on that PATH, and restart Claude Code."
  fi

  python3_condition="python3 on the PATH Claude Code started with, in the session's working directory, $python3_state, and claude-config's hooks support Python $python_floor or newer."
  screen_lead="$python3_condition $python3_remedy"
  screen_citation="$readme_citation"
  agent_lead="$python3_condition Hooks that run python3 are unsupported until then, as docs/hooks.md § \"Python version\" in the claude-config repository explains."
  agent_duty="$readme_agent_duty"
# Without dirname the shfmt check would name an unlinked module in place of the real cause unless shfmt reports another version, so it is skipped.
elif [ "$dirname_found" -eq 1 ]; then
  shfmt_cause_status=0
  shfmt_cause=$(_lib_shfmt_dependency_cause "$shfmt_parse_cap_seconds" "$shfmt_version_cap_seconds") || shfmt_cause_status=$?
  if [ "$shfmt_cause_status" -ne 0 ]; then
    shfmt_condition="The shfmt check of claude-config's hooks, run on the PATH Claude Code started with and in the session's working directory, found this: $shfmt_cause."
    screen_lead="$shfmt_condition"
    # Statuses 9 and 10 claim no denial, because no gate runs the probe or compares versions (_lib_shfmt_dependency_cause).
    # The version verdict (10) outranks any probe failure except a cap kill, so another version whose parse fails some other way claims no denial here, because each gate's own deny names the parse failure.
    case "$shfmt_cause_status" in
      "$_LIB_SHELL_PARSE_PROBE_MISMATCH_STATUS" | "$_LIB_SHFMT_WRONG_VERSION_STATUS") ;;
      *) screen_lead="$screen_lead Hooks that parse commands deny a command whose parse fails this way until the cause is fixed." ;;
    esac
    screen_citation="See $recovery_citation."
    agent_lead="$shfmt_condition"
    agent_duty="The agent's only duty is to tell the engineer in its next reply and point them to $recovery_citation, and it does nothing else about this unless the engineer asks."
  fi
fi

screen_tool_lines=""
agent_tool_lines=""
if [ -n "$missing_tool_sentence" ]; then
  screen_tool_lines="$missing_tool_sentence $missing_tool_remedy"
  agent_tool_lines="$missing_tool_sentence"
fi
if [ -n "$cap_tool_line" ]; then
  screen_tool_lines="${screen_tool_lines:+$screen_tool_lines }$cap_tool_line"
  agent_tool_lines="${agent_tool_lines:+$agent_tool_lines }$cap_tool_line"
fi

if [ -z "$screen_lead" ]; then
  [ -n "$screen_tool_lines" ] || exit 0
  agent_duty="$readme_agent_duty"
fi

screen_text="$screen_lead"
agent_text="$agent_lead"
if [ -n "$screen_tool_lines" ]; then
  screen_text="${screen_text:+$screen_text }$screen_tool_lines"
  agent_text="${agent_text:+$agent_text }$agent_tool_lines"
  [ "$screen_citation" = "$readme_citation" ] || screen_text="$screen_text $readme_citation"
fi
[ -z "$screen_citation" ] || screen_text="$screen_text $screen_citation"
agent_text="$agent_text $agent_duty"

# shellcheck disable=SC2016 # single-quoted on purpose: $screen and $agent are jq --arg bindings, not shell variables.
_lib_jq -c -n --arg screen "$screen_text" --arg agent "$agent_text" \
  '{systemMessage: $screen, hookSpecificOutput: {hookEventName: "SessionStart", additionalContext: $agent}}' || true
exit 0
