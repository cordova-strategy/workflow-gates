#!/usr/bin/env bash
# hook-class: gate
# tier-threat-model: cooperative, untrusted-input, irreversible
# Gate, under the Cursor adapter only: denies a call before it puts a credential in the agent's context, on the routes Cursor
# gives a pre-call event for.
# The shim's `gate` mode runs it on the shim's Claude-shaped payload with the key `cursor` added, the payload as Cursor sent
# it. It picks its arm from `cursor.hook_event_name` and `cursor.tool_name` alone, and allows any other call:
#   - beforeReadFile: denies a read whose `cursor.content` holds a shape `_lib_redact_credential_shaped_strings` recognizes.
#   - preToolUse `Shell`: denies a command that prints the environment or a stored credential: an environment dump,
#     `gh auth token`, `gh auth status` with a show-token flag, `git credential fill`, and a keychain read with `-w`.
#   - preToolUse `Grep`: denies a search that targets a credential path, a credential store's directory, or `$HOME`, an
#     ancestor of it or `$HOME/.config`. A search that names no path is judged by `cursor.workspace_roots`, or `$HOME` with none.
# Fails closed: a missing _lib.sh denies with the bootstrap's recovery text, and every other fault denies with one fixed text.
# The faults are an unparsable payload and a failed call to a `_lib_` function or to `grep`. Two children are unchecked: the
# extraction grep inside `_lib_has_unsafe_ssh_dir_reference` and the here-string redirects.
# Every text it prints is a constant that quotes no part of the payload.
# Untrusted input: file content, a command and a search target are values that fetched or repository content can steer.
#
# Known gaps (what this model does NOT close):
#   - A glob that matches a credential name without spelling it passes.
#   - A search that reaches a credential file only by recursing from a directory none of the checks names passes.
#   - A wrapper that `_lib_fragment_command_word` in `hooks/_lib.sh` does not list passes.
#   - Shell indirection passes.
#   - A credential-printing command outside the Shell arm's list passes.
#   - A trigger split by a backslash-newline continuation passes, which the fragment splitter does not join.
#   - An environment-printing command other than `env` that names no variable (`printenv`, `export -p`, `declare -x`, a bare
#     `set`) passes.
#   - The case folds ignore ASCII letter case only.
#   - A command whose command word is a redirection or absent passes the environment dump when a `gh`, `git` or `security`
#     word, or a path ending in one, comes before its `env`.
# docs/cursor-adapter.md's Limitations section states each.
#
# Exit codes:
#   0      — allow (no opinion)
#   0+JSON — deny
#   2      — deny through _lib_emit_deny's fallback or the bootstrap, when jq cannot encode the reason

set -uo pipefail

DENY_GATE_LABEL="credential-exposure"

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

FAULT_TEXT="could not check this call for credential exposure, so it is denied. The cause can be transient, such as a jq call cut off at its time cap: retry this call once, and if it is denied again, stop and tell the engineer in chat."
READ_DENY_TEXT="the file this call reads holds a credential-shaped value, so the read is denied. Do not read, quote or copy the file. The engineer inspects it in a separate terminal outside this session."
SHELL_DENY_TEXT="this command prints the environment or a stored credential, so it is denied. Do not run it or a variant of it. If the task needs one value, ask the engineer in chat, or the engineer runs it in a separate terminal outside this session."
GREP_DENY_TEXT="this search targets a path where credentials are kept, or a directory that holds one, so it is denied. Search a path inside the project that holds none, or ask the engineer in chat."

# The directories of the regex's directory-qualified stores, which the regex names only joined to their files.
# A path segment sequence holding one of them is denied at any depth.
STORE_DIRECTORY_SEGMENTS=(".aws" ".docker" ".kube" ".config/gh")

fault() {
  emit_deny "$FAULT_TEXT"
  exit 0
}

_lib_parse_tool_input_or_deny "$FAULT_TEXT"

# --- the Shell arm ---

# Sets FRAGMENT_WORDS to the whitespace-separated words of $1.
split_fragment_words() {
  FRAGMENT_WORDS=()
  read -r -a FRAGMENT_WORDS <<< "$1"
}

has_fragment_word() {
  local word
  for word in "${FRAGMENT_WORDS[@]}"; do
    [[ "$word" == "$1" ]] && return 0
  done
  return 1
}

# True when a word is `-` and letters holding the short flag $1, or is the long flag $2 or `$2=value`.
has_fragment_flag() {
  local word
  for word in "${FRAGMENT_WORDS[@]}"; do
    [[ "$word" =~ ^-[A-Za-z]*"$1"[A-Za-z]*$ ]] && return 0
    [[ -n "$2" && ( "$word" == "--$2" || "$word" == "--$2="* ) ]] && return 0
  done
  return 1
}

# True when the fragment prints the environment or a stored credential. The command word is found on a fragment folded to
# ASCII lower case, because a case-insensitive volume runs `ENV` as `env`. The trigger arguments are read with their case kept.
fragment_prints_credential() {
  local fragment="$1" folded command_word tool word
  local -a folded_words
  local redirection_word_regex='^([0-9]*[<>]|&>)'
  folded="${fragment,,}"
  command_word=$(_lib_fragment_command_word "$folded") || fault
  if [[ -z "$command_word" || "$command_word" =~ $redirection_word_regex ]]; then
    read -r -a folded_words <<< "$folded"
    tool=""
    for word in "${folded_words[@]}"; do
      case "${word##*/}" in
        env) return 0 ;;
        gh | git | security) tool="${word##*/}"; break ;;
      esac
    done
    [[ -n "$tool" ]] || return 1
  else
    tool="${command_word##*/}"
  fi
  split_fragment_words "$fragment"
  case "$tool" in
    gh)
      has_fragment_word auth || return 1
      has_fragment_word token && return 0
      has_fragment_word status && has_fragment_flag t show-token
      ;;
    git) has_fragment_word credential && has_fragment_word fill ;;
    security)
      has_fragment_flag w "" && { has_fragment_word find-generic-password || has_fragment_word find-internet-password; }
      ;;
    *) return 1 ;;
  esac
}

shell_arm() {
  local LC_ALL=C
  local stripped fragments fragment
  # The jq call that reads the command also refuses a command that is not a string, which the library's field read would
  # turn into text.
  printf '%s\n' "$INPUT" | _lib_jq -e '.tool_input.command | type == "string"' >/dev/null 2>&1 || fault
  stripped=$(_lib_strip_shell_quotes "$COMMAND") || fault
  fragments=$(_lib_split_fragments "$stripped") || fault
  # Unconfirmed: a fragment list over roughly 64 KiB may make bash write this here-string to a temp file, and a failed
  # create there is not caught.
  while IFS= read -r fragment; do
    if fragment_prints_credential "$fragment"; then
      emit_deny "$SHELL_DENY_TEXT"
      exit 0
    fi
  done <<< "$fragments"
}

# --- the Read arm ---

read_arm() {
  local content_json redacted
  content_json=$(printf '%s\n' "$INPUT" | _lib_jq -c '.cursor.content | if type == "string" then . else error("content is not a string") end' 2>/dev/null) || fault
  redacted=$(_lib_redact_credential_shaped_strings "$content_json") || fault
  if [[ "$redacted" != "$content_json" ]]; then
    emit_deny "$READ_DENY_TEXT"
    exit 0
  fi
}

# --- the Grep arm ---

# Sets LOWERED to $1 in ASCII lower case with each run of slashes collapsed to one and no trailing slash.
lower_with_single_slashes() {
  local LC_ALL=C
  LOWERED="${1,,}"
  while [[ "$LOWERED" == *//* ]]; do
    LOWERED="${LOWERED//\/\///}"
  done
  LOWERED="${LOWERED%/}"
}

names_store_directory() {
  local segment
  lower_with_single_slashes "$1"
  for segment in "${STORE_DIRECTORY_SEGMENTS[@]}"; do
    [[ "/$LOWERED/" == *"/$segment/"* ]] && return 0
  done
  return 1
}

# True when $1 is `$HOME`, an ancestor of it or `$HOME/.config`, each compared with `$HOME`'s resolved form.
reaches_home_or_ancestor() {
  lower_with_single_slashes "$1"
  [[ "$LOWERED" == "$HOME_LOWERED" || "$LOWERED" == "$HOME_LOWERED/.config" || -z "$LOWERED" ]] && return 0
  [[ "$HOME_LOWERED/" == "$LOWERED/"* ]]
}

add_form() {
  TARGETS+=("$1")
  [[ -n "$GLOB" ]] && TARGETS+=("$1/$GLOB")
  return 0
}

add_path_target() {
  local resolved
  resolved=$(_lib_realpath_m "$1") || fault
  add_form "$1"
  add_form "$resolved"
}

add_search_path() {
  local search_path="$1" base
  # shellcheck disable=SC2088 # the literal `~/` is what the call's path spells, and the shell must not expand it.
  case "$search_path" in
    "~") add_path_target "$HOME" ;;
    "~/"*) add_path_target "$HOME/${search_path#\~/}" ;;
    /*) add_path_target "$search_path" ;;
    *)
      for base in "${BASES[@]}"; do
        add_path_target "$base/$search_path"
      done
      ;;
  esac
}

grep_arm() {
  local fields rest field file_path_field path_field glob_field target
  local -a roots_and_tags=() search_paths=()
  [[ "${HOME:-}" == /* ]] || fault
  # shellcheck disable=SC2016 # single-quoted on purpose: $c, $ti, $roots and $key are jq variables, which double quotes would expand.
  fields=$(printf '%s\n' "$INPUT" | _lib_jq -j '
    def tagged($key): .[$key] as $value
      | if $value == null then "N" elif ($value | type) == "string" then "S" + $value else error("not a string") end;
    .cursor as $c
    | $c.tool_input as $ti
    | if ($ti | type) != "object" then error("tool_input is not an object") else . end
    | (if ($c | has("workspace_roots")) then $c.workspace_roots else [] end) as $roots
    | if ($roots | type) != "array" or any($roots[]; type != "string" or (startswith("/") | not)) then error("roots") else . end
    | [($ti | tagged("file_path")), ($ti | tagged("path")), ($ti | tagged("glob"))] + [$roots[] | "R" + .]
    | if any(.[]; contains("\u001f") or contains("\u0000")) then error("separator") else . end
    | join("\u001f")' 2>/dev/null) || fault
  rest="$fields"$'\x1f'
  while [[ -n "$rest" ]]; do
    field="${rest%%$'\x1f'*}"
    rest="${rest#*$'\x1f'}"
    roots_and_tags+=("$field")
  done
  [[ "${#roots_and_tags[@]}" -ge 3 ]] || fault
  file_path_field="${roots_and_tags[0]}"
  path_field="${roots_and_tags[1]}"
  glob_field="${roots_and_tags[2]}"
  GLOB=""
  [[ "$glob_field" == S* ]] && GLOB="${glob_field#S}"
  BASES=()
  for field in "${roots_and_tags[@]:3}"; do
    BASES+=("${field#R}")
  done
  [[ "${#BASES[@]}" -gt 0 ]] || BASES=("$HOME")
  [[ "$file_path_field" == S* ]] && search_paths+=("${file_path_field#S}")
  [[ "$path_field" == S* ]] && search_paths+=("${path_field#S}")
  HOME_LOWERED=$(_lib_realpath_m "$HOME") || fault
  lower_with_single_slashes "$HOME_LOWERED"
  HOME_LOWERED="$LOWERED"

  TARGETS=()
  if [[ "${#search_paths[@]}" -eq 0 ]]; then
    # The search then runs from a directory the call does not name, so every candidate root is judged.
    for target in "${BASES[@]}"; do
      add_path_target "$target"
    done
  else
    for target in "${search_paths[@]}"; do
      add_search_path "$target"
    done
  fi
  [[ -n "$GLOB" ]] && TARGETS+=("$GLOB")

  local targets_text status
  targets_text=$(printf '%s\n' "${TARGETS[@]}")
  # Unconfirmed: target text over roughly 64 KiB may make bash write this here-string to a temp file, and a failed create
  # there is not caught.
  grep -qEi -- "$_LIB_CREDENTIAL_PATH_REGEX" <<< "$targets_text"
  status=$?
  case "$status" in
    0) emit_deny "$GREP_DENY_TEXT"; exit 0 ;;
    1) ;;
    *) fault ;;
  esac
  if _lib_has_unsafe_ssh_dir_reference "$targets_text"; then
    emit_deny "$GREP_DENY_TEXT"
    exit 0
  fi
  for target in "${TARGETS[@]}"; do
    if names_store_directory "$target" || reaches_home_or_ancestor "$target"; then
      emit_deny "$GREP_DENY_TEXT"
      exit 0
    fi
  done
}

# shellcheck disable=SC2016 # single-quoted on purpose: $event and $name are jq variables, which double quotes would expand.
ARM=$(printf '%s\n' "$INPUT" | _lib_jq -r '
  .cursor.hook_event_name as $event
  | .cursor.tool_name as $name
  | if $event == "beforeReadFile" then "read"
    elif $event == "preToolUse" and $name == "Shell" then "shell"
    elif $event == "preToolUse" and $name == "Grep" then "grep"
    else "none" end' 2>/dev/null) || fault

case "$ARM" in
  read) read_arm ;;
  shell) shell_arm ;;
  grep) grep_arm ;;
  none) ;;
  *) fault ;;
esac
exit 0
