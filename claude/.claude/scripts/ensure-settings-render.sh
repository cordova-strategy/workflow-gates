#!/usr/bin/env bash
set -uo pipefail

# Repairs the settings.json of the profile this shell resolves
# ($CLAUDE_CONFIG_DIR, else $HOME/.claude) by running render-settings.sh.
# Its callers are the shell rc block, on every new shell, and
# render-settings-at-session-start.sh. render-settings.sh skips the write when
# the render changes nothing, so an up-to-date profile costs one render pass and
# no file rewrite.
# Deliberately no -e: a failing render is handled inline, as a warning and exit
# 0, rather than aborting the script.
# Exit 0 is not guaranteed: an unset HOME aborts under -u, and a closed stderr
# pipe kills the warning's printf with SIGPIPE. The rc block's `|| :` is what
# keeps a failure from failing a shell start.

render_script="$HOME/.claude/scripts/render-settings.sh"

if [[ ! -x "$render_script" ]]; then
  # Nothing to repair with -- most likely a mid-install or incomplete
  # checkout that install.sh itself will finish; stay silent rather than
  # warn about a state install.sh is already responsible for.
  exit 0
fi

config_dir="${CLAUDE_CONFIG_DIR:-$HOME/.claude}"

# -ef compares the directories themselves, so a trailing slash or a symlink
# that spells the default profile differently is still the default profile.
is_default_profile=false
if [[ "$config_dir" -ef "$HOME/.claude" ]]; then
  is_default_profile=true
fi

# A shell that inherited CLAUDE_CONFIG_DIR for a profile this repo never
# stowed into has nothing to render; stay silent for it.
if [[ "$is_default_profile" == "false" && ! -f "$config_dir/settings.base.json" ]]; then
  exit 0
fi

# render-settings.sh resolves the same profile from the inherited CLAUDE_CONFIG_DIR.
# This probe sources no library, so shell startup parses nothing extra. Its
# order and the -k 2 spelling mirror _lib_capped_for in hooks/_lib.sh, which
# documents both. With neither binary the render runs uncapped and silent,
# since a note printed there would repeat in every new shell.
# The 124|137|143 set below mirrors _lib_status_consistent_with_cap_kill in
# hooks/_lib.sh. A test samples statuses on both sides of each member.
# The cap matches the default cap of _lib_capped in hooks/_lib.sh.
render_cap_seconds=5
render_status=0
if command -v timeout >/dev/null 2>&1; then
  timeout -k 2 "$render_cap_seconds" "$render_script" || render_status=$?
elif command -v gtimeout >/dev/null 2>&1; then
  gtimeout -k 2 "$render_cap_seconds" "$render_script" || render_status=$?
else
  "$render_script" || render_status=$?
fi
if [[ "$render_status" -eq 0 ]]; then
  exit 0
fi

# A cap-kill leaves no error output from the render, so the hint must not
# point at one.
case "$render_status" in
  124 | 137 | 143) failure_detail="most likely did not finish within its ${render_cap_seconds}s cap (exit $render_status)" ;;
  *) failure_detail="failed -- see the error above" ;;
esac

# -f matches install.sh's notice: a missing or dangling settings.json holds no
# rules, so reassuring the user about "previous" ones would be false.
if [[ -f "$config_dir/settings.json" ]]; then
  render_failure_consequence="an existing settings.json keeps its previous deny rules and hooks, and base changes are not delivered until the render succeeds"
else
  render_failure_consequence="settings.json is missing or dangling, so no deny rules or hooks are active until the render succeeds"
fi

if [[ "$is_default_profile" == "true" ]]; then
  repo_dir=""
  if [[ -r "$HOME/.claude-config-source" ]]; then
    repo_dir="$(cat -- "$HOME/.claude-config-source" 2>/dev/null)" || repo_dir=""
  fi
  if [[ -n "$repo_dir" ]]; then
    printf 'ensure-settings-render.sh: render of %s/settings.json %s; %s; if settings.base.json or the stow links are missing, run: cd %q && ./install.sh\n' "$config_dir" "$failure_detail" "$render_failure_consequence" "$repo_dir" >&2
  else
    printf 'ensure-settings-render.sh: render of %s/settings.json %s; %s; if settings.base.json or the stow links are missing, re-run install.sh from your claude-config checkout.\n' "$config_dir" "$failure_detail" "$render_failure_consequence" >&2
  fi
else
  printf 'ensure-settings-render.sh: render of %s/settings.json %s; %s; to re-render this profile, run: CLAUDE_CONFIG_DIR=%q ~/.claude/scripts/render-settings.sh\n' "$config_dir" "$failure_detail" "$render_failure_consequence" "$config_dir" >&2
fi

exit 0
