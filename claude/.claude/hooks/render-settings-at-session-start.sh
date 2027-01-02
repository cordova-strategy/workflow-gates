#!/usr/bin/env bash
# hook-class: informational
# Renders settings.json at session start through ensure-settings-render.sh, which picks the account from CLAUDE_CONFIG_DIR.
# It reaches an account that a tool such as direnv selects after the shell's rc file has run.
# Whatever that script prints on stderr, a failed or refused render included, becomes the screen notice.
# The notice can hold the text of a dropped permissions rule, which the harness then keeps in the session transcript.
# The registration's startup|resume matcher and the in-script .source filter must stay in sync.
# The registration's 10-second timeout covers ensure-settings-render.sh's render cap and kill grace.
# jq reads the notice on stdin, so a quote or newline in it cannot break the JSON line and no argument-length limit applies.
# A bash below _config.sh's bash floor fails the _lib.sh source, and a missing or hung jq stops the payload read, so either one ends the hook with no render.
# The hook may exceed the 100 ms per-fire budget in plugins/claude-hook-review/skills/claude-hook-review/SKILL.md § "7. Performance budget", because it runs the render and fires only at session start and resume.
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

render_notice=$("${0%/*}/../scripts/ensure-settings-render.sh" 2>&1 >/dev/null) || true
[ -n "$render_notice" ] || exit 0

printf '%s' "$render_notice" | _lib_jq -c -Rs '{systemMessage: .}' || true
exit 0
