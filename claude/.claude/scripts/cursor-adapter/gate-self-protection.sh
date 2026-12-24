#!/usr/bin/env bash
# hook-class: gate
# tier-threat-model: cooperative, untrusted-input
# Gate, under the Cursor adapter only: asks before a Write or Delete touches the adapter's own enforcement root or a workspace
# file that Cursor loads without a Shell call.
# The shim's `gate` mode runs it on the shim's Claude-shaped payload with two keys added:
#   - `cursor`: the payload as Cursor sent it. The gate reads each target from `cursor.tool_input.file_path`, by
#     `cursor.tool_name`, and never from the `rm` command a Delete translates to.
#   - `protected_paths`: an object of two non-empty lists of absolute paths, `directories` and `files`.
# It allows any `cursor.tool_name` other than `Write` and `Delete`.
# A target is protected when:
#   - it is at or inside a listed directory, is a listed file, or, for a Delete, is an ancestor of either;
#   - it is a workspace's `.cursor/hooks.json`, `.cursor/mcp.json` or `.cursor/sandbox.json`, at any depth.
# The match works as follows:
#   - "At or inside" is decided by file identity (`-ef`) along the walk from the target's nearest existing directory to the
#     root, so a symlink, a hard link or a case or Unicode spelling the volume treats as one file matches.
#   - An existing file reached through a link is also walked from the directory the link resolves to.
#   - The workspace files have no fixed path, so they are matched on the as-sent path lexically normalized and on its
#     `_lib_realpath_m` form.
#   - A part that does not exist yet has no identity, so its name is compared ignoring ASCII letter case.
#   - A target that is not absolute, or that cannot be resolved, takes a deny of its own.
# Fails closed: a missing _lib.sh, an unparsable payload, a missing or unusable `protected_paths` or any failed child call denies.
# Untrusted input: the target is a payload value that fetched or repository content can steer.
#
# Known gaps (what this model does NOT close):
#   - A Shell command can change any protected path, and no hook prompts for it.
#   - An MCP tool that writes files meets no entry of this gate.
#   - A hard link made from another directory to an unlisted file inside a protected directory, or to a workspace file,
#     matches only the file it links to.
#   - A Delete of a directory that holds a workspace `hooks.json`, `mcp.json` or `sandbox.json`, such as `.cursor` or a folder
#     above it, passes.
#   - A create under a non-ASCII spelling the volume folds onto a workspace file name passes.
#   - A workspace `sandbox.json` that exists before the conversation takes effect with no deny.
#   - The store of Cursor's run mode is unlocated, and no gate entry covers it.
# docs/cursor-adapter.md's "Self-protection and credential exposure" section states each.
#
# Exit codes:
#   0      — allow (no opinion)
#   0+JSON — ask or deny
#   2      — deny through _lib_emit_deny's fallback or the bootstrap, when jq cannot encode the reason

set -uo pipefail

DENY_GATE_LABEL="self-protection"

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

FAULT_TEXT="could not check this call against the protected paths, so it is denied. The cause can be transient, such as a jq call cut off at its time cap: retry this call once, and if it is denied again, stop and tell the engineer in chat."
PROTECTED_PATHS_TEXT="the adapter's list of protected paths is missing or unusable, so this call is denied. The engineer quits Cursor, re-runs install and relaunches."
NOT_ABSOLUTE_TEXT="the target path is not absolute as sent, so the gate cannot tell what it names. Retry with an absolute path that holds no .. part, and if the path already is one, ask the engineer in chat."
UNRESOLVABLE_TEXT="the target path cannot be resolved: it holds a dangling link, a .. part after a part that does not exist, a part that cannot be read, or more than 64 directories. Retry with an absolute path that holds no .. part, and if the path already is one, ask the engineer in chat."
ASK_REASON="This call changes a path of the Cursor adapter's own enforcement root, or a workspace hooks.json, mcp.json or sandbox.json that Cursor loads without a Shell call. The engineer makes the change themselves."

# The most directories a walk climbs, a project choice.
WALK_MAX_CLIMBS=64
WORKSPACE_FILE_NAMES=("hooks.json" "mcp.json" "sandbox.json")
WORKSPACE_DIRECTORY_NAME=".cursor"

deny() {
  emit_deny "$1"
  exit 0
}

_lib_parse_tool_input_or_deny "$FAULT_TEXT"

ask() {
  local reason_json
  reason_json=$(printf '%s' "$ASK_REASON" | _lib_jq -Rs . 2>/dev/null) || deny "$FAULT_TEXT"
  [[ -n "$reason_json" ]] || deny "$FAULT_TEXT"
  printf '{"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"ask","permissionDecisionReason":%s}}\n' "$reason_json"
  exit 0
}

# --- reading the payload ---

# One field per line of the list, joined by Unit Separator: a result letter, then `W` or `D` and the target when the call is
# a Write or Delete, then each protected directory as `d<path>` and each protected file as `f<path>`.
# `N` allows the call, `P` is a protected_paths that is absent or unusable, and `X` is a target the gate cannot read.
# shellcheck disable=SC2016 # single-quoted on purpose: $name, $target, $claude_target and $protected are jq variables.
FIELDS_TEXT=$(printf '%s\n' "$INPUT" | _lib_jq -j '
  def usable_list: type == "array" and length > 0 and all(.[]; type == "string" and startswith("/") and (contains("\u001f") | not));
  .cursor.tool_name as $name
  | if $name != "Write" and $name != "Delete" then "N"
    else
      .cursor.tool_input.file_path as $target
      | .tool_input.file_path as $claude_target
      | .protected_paths as $protected
      | if ($protected | type) != "object" or ($protected.directories | usable_list | not) or ($protected.files | usable_list | not)
        then "P"
        elif ($target | type) != "string" or ($target | contains("\u001f")) or ($target | contains("\u0000"))
          or ($name == "Write" and $claude_target != $target)
        then "X"
        else
          ([($name | .[0:1]), $target] + ($protected.directories | map("d" + .)) + ($protected.files | map("f" + .))) | join("\u001f")
        end
    end' 2>/dev/null) || deny "$FAULT_TEXT"

FIELDS=()
rest="$FIELDS_TEXT"$'\x1f'
while [[ -n "$rest" ]]; do
  FIELDS+=("${rest%%$'\x1f'*}")
  rest="${rest#*$'\x1f'}"
done

case "${FIELDS[0]:-}" in
  N) exit 0 ;;
  P) deny "$PROTECTED_PATHS_TEXT" ;;
  X) deny "$FAULT_TEXT" ;;
  W | D) ;;
  *) deny "$FAULT_TEXT" ;;
esac

KIND="${FIELDS[0]}"
TARGET="${FIELDS[1]}"
DIRECTORIES=()
FILES=()
for field in "${FIELDS[@]:2}"; do
  case "$field" in
    d*) DIRECTORIES+=("${field#d}") ;;
    f*) FILES+=("${field#f}") ;;
  esac
done

# Each listed path exists once installed, so a missing one or one of the wrong kind could never match.
for path in "${DIRECTORIES[@]}"; do
  [[ -d "$path" ]] || deny "$PROTECTED_PATHS_TEXT"
done
for path in "${FILES[@]}"; do
  [[ -f "$path" ]] || deny "$PROTECTED_PATHS_TEXT"
done

# --- resolving the target ---

[[ "$TARGET" == /* ]] || deny "$NOT_ABSOLUTE_TEXT"

# Collapses each run of slashes and drops a trailing one, which names the same path.
while [[ "$TARGET" == *//* ]]; do
  TARGET="${TARGET//\/\///}"
done
[[ "$TARGET" == "/" ]] || TARGET="${TARGET%/}"

# Sets START to the target when it is a directory, else its containing directory, else the nearest existing ancestor of the
# parts that do not exist yet. Returns 1 for a dangling link, or a `..` after a part that does not exist.
nearest_existing_directory() {
  local current="$1" missing=0
  while true; do
    if [[ -d "$current" ]]; then
      START="$current"
      return 0
    fi
    if [[ -e "$current" ]]; then
      START="${current%/*}"
      [[ -n "$START" ]] || START="/"
      return 0
    fi
    [[ -L "$current" ]] && return 1
    [[ "${current##*/}" == ".." ]] && return 1
    missing=$((missing + 1))
    [[ "$missing" -le "$WALK_MAX_CLIMBS" ]] || return 1
    current="${current%/*}"
    [[ -n "$current" ]] || current="/"
  done
}

# Walks from the directory $1 to the root, one `/..` at a time. Returns 0 when a step is the same file as a listed directory,
# 1 when none is, and 2 when a step is not a readable directory or the walk climbs past its bound.
walk_matches_protected_directory() {
  local step="$1" climbs=0 directory
  while true; do
    [[ -d "$step" ]] || return 2
    for directory in "${DIRECTORIES[@]}"; do
      [[ "$step" -ef "$directory" ]] && return 0
    done
    [[ "$step" -ef "/" ]] && return 1
    climbs=$((climbs + 1))
    [[ "$climbs" -le "$WALK_MAX_CLIMBS" ]] || return 2
    step="$step/.."
  done
}

# True when the existing TARGET is the same file as the directory $1 or one of its ancestors.
target_is_ancestor_of() {
  local step="$1" climbs=0
  while true; do
    [[ "$TARGET" -ef "$step" ]] && return 0
    [[ "$step" -ef "/" ]] && return 1
    climbs=$((climbs + 1))
    [[ "$climbs" -le "$WALK_MAX_CLIMBS" ]] || return 2
    step="$step/.."
  done
}

# True when the existing TARGET is the same file as a lexical parent of the listed path $1. The `/..` climb above misses one
# when $1 runs through a link, because the kernel resolves `..` physically.
target_is_lexical_parent_of() {
  local step="$1"
  while [[ "$step" == /?* ]]; do
    step="${step%/*}"
    [[ -n "$step" ]] || step="/"
    [[ "$TARGET" -ef "$step" ]] && return 0
  done
  return 1
}

# True when the absolute path $1 is a workspace hooks.json, mcp.json or sandbox.json: its parent is the sibling spelled
# `.cursor` of the parent's own parent, and it is one of the three files in that parent. An existing part is compared by
# identity and a missing one by its name with ASCII letters' case ignored.
is_workspace_file() {
  local leg="$1" parent grand name parent_name candidate matched
  local LC_ALL=C
  parent="${leg%/*}"
  [[ -n "$parent" ]] || parent="/"
  grand="${parent%/*}"
  [[ -n "$grand" ]] || grand="/"
  name="${leg##*/}"
  parent_name="${parent##*/}"
  if [[ -e "$parent" ]]; then
    [[ "$parent" -ef "$grand/$WORKSPACE_DIRECTORY_NAME" ]] || return 1
  else
    [[ "${parent_name,,}" == "$WORKSPACE_DIRECTORY_NAME" ]] || return 1
  fi
  matched=1
  for candidate in "${WORKSPACE_FILE_NAMES[@]}"; do
    if [[ -e "$leg" ]]; then
      [[ "$leg" -ef "$parent/$candidate" ]] && matched=0
    else
      [[ "${name,,}" == "$candidate" ]] && matched=0
    fi
  done
  return "$matched"
}

# --- deciding ---

# A symlink or hard link to a protected file is the same file as that file.
for path in "${FILES[@]}"; do
  if [[ -e "$TARGET" && "$TARGET" -ef "$path" ]]; then
    ask
  fi
done

nearest_existing_directory "$TARGET" || deny "$UNRESOLVABLE_TEXT"
walk_matches_protected_directory "$START"
case $? in
  0) ask ;;
  2) deny "$UNRESOLVABLE_TEXT" ;;
esac

RESOLVED_TARGET=$(_lib_realpath_m "$TARGET") || deny "$UNRESOLVABLE_TEXT"
# An existing file reached through a link sits in the directory the link resolves to, which the walk above never meets.
if [[ -e "$TARGET" && ! -d "$TARGET" ]]; then
  RESOLVED_START="${RESOLVED_TARGET%/*}"
  [[ -n "$RESOLVED_START" ]] || RESOLVED_START="/"
  walk_matches_protected_directory "$RESOLVED_START"
  case $? in
    0) ask ;;
    2) deny "$UNRESOLVABLE_TEXT" ;;
  esac
fi

# Also walks from a link's own parent, which the START walk skips when the link names a directory.
if [[ "$KIND" == "D" && -L "$TARGET" ]]; then
  LINK_PARENT="${TARGET%/*}"
  [[ -n "$LINK_PARENT" ]] || LINK_PARENT="/"
  walk_matches_protected_directory "$LINK_PARENT"
  case $? in
    0) ask ;;
    2) deny "$UNRESOLVABLE_TEXT" ;;
  esac
fi

if [[ "$KIND" == "D" && -e "$TARGET" ]]; then
  for path in "${DIRECTORIES[@]}" "${FILES[@]}"; do
    if target_is_lexical_parent_of "$path"; then
      ask
    fi
    ancestor_start="${path%/*}"
    [[ -d "$path" ]] && ancestor_start="$path"
    target_is_ancestor_of "$ancestor_start"
    case $? in
      0) ask ;;
      2) deny "$UNRESOLVABLE_TEXT" ;;
    esac
  done
fi

_lib_normalize_path_lexically "$TARGET"
if is_workspace_file "$_LIB_NORMALIZED_PATH"; then
  ask
fi
if is_workspace_file "$RESOLVED_TARGET"; then
  ask
fi
exit 0
