#!/usr/bin/env bash
# _settings-permissions-lib.sh — the permissions matcher of the Cursor adapter's gate-settings-permissions.sh.
#
# Sourced by gate-settings-permissions.sh after `_lib.sh`, whose _lib_strip_shell_quotes and _lib_split_fragments it calls.
#
# Provides:
#   settings_permissions_verdict  — takes a command and a newline-separated list of records, one per `Bash(...)` entry of the
#     settings `permissions`, each a tag (`D` for a deny entry, `A` for an ask entry) followed by the entry's interior. Prints
#     `deny` when any fragment of the command matches a deny record, else `ask` when any fragment matches an ask record, else
#     nothing. Returns non-zero when the quote strip or the fragment split fails.
#     A fragment matches when the whole fragment, trimmed or trimmed plus one space, matches the record's pattern with `*` as
#     any run of characters and every other character as itself, letter case kept.

settings_permissions_verdict() (
  # A subshell body, so the options and the IFS below end with the call. `pipefail` is what makes a failed first stage of
  # _lib_split_fragments report a failure.
  set -f -o pipefail
  IFS=$'\n'
  local LC_ALL=C
  local command_text="$1" records="$2"
  local command_unquoted fragments fragment record pattern escaped_pattern character index verdict
  local -a fragment_list=() record_list=() trimmed_fragments=() deny_patterns=() ask_patterns=() matching_patterns=()

  command_unquoted=$(_lib_strip_shell_quotes "$command_text") || return 1
  fragments=$(_lib_split_fragments "$command_unquoted") || return 1

  # Splitting on newlines only, with globbing off, is intended: each fragment and each record is one line.
  # shellcheck disable=SC2206
  fragment_list=($fragments)
  # shellcheck disable=SC2206
  record_list=($records)

  for fragment in "${fragment_list[@]}"; do
    fragment="${fragment#"${fragment%%[![:space:]]*}"}"
    trimmed_fragments+=("${fragment%"${fragment##*[![:space:]]}"}")
  done

  # Escaping every character but `*` leaves `?`, `[` and the extglob forms as literal text in the `[[ == ]]` match.
  for record in "${record_list[@]}"; do
    pattern="${record:1}"
    escaped_pattern=""
    for ((index = 0; index < ${#pattern}; index++)); do
      character="${pattern:index:1}"
      if [[ "$character" == "*" ]]; then
        escaped_pattern+="*"
      else
        escaped_pattern+="\\$character"
      fi
    done
    if [[ "$record" == D* ]]; then
      deny_patterns+=("$escaped_pattern")
    else
      ask_patterns+=("$escaped_pattern")
    fi
  done

  # Every fragment is checked against the deny list before any against the ask list, so deny wins wherever the ask match sits.
  for verdict in deny ask; do
    if [[ "$verdict" == deny ]]; then
      matching_patterns=("${deny_patterns[@]}")
    else
      matching_patterns=("${ask_patterns[@]}")
    fi
    for fragment in "${trimmed_fragments[@]}"; do
      for pattern in "${matching_patterns[@]}"; do
        # The unquoted right-hand side is a glob pattern, the intended match on the escaped pattern. A `[[ =~ ]]` ERE is
        # set aside because it uses the host's regex library, which can differ between Linux and macOS.
        # The fragment plus one space is also tried: the splitter's cut at `$(` or a backtick leaves `brew install` with no space
        # for a `brew install *` entry, and a bare command is denied under a `<command> *` entry.
        # shellcheck disable=SC2053
        if [[ "$fragment" == $pattern || "$fragment " == $pattern ]]; then
          printf '%s\n' "$verdict"
          return 0
        fi
      done
    done
  done
  return 0
)
