#!/usr/bin/env bash
# _resume-continuity-lib.sh — the resume-context and continuity-file helpers.
#
# Its consumers source it after _lib.sh, and _lib.sh never sources it.
# Not executable on its own; source it, do not invoke it directly.

declare -F _lib_capped _lib_jq _lib_passes_path_char_allowlist >/dev/null || {
  printf '_resume-continuity-lib.sh: source _lib.sh first; it defines _lib_capped, _lib_jq and _lib_passes_path_char_allowlist\n' >&2
  return 1
}

# _lib_resume_context_tmpdir_root
# The one home for resume-context.sh's temp-dir-root formula
# (${RESUME_CONTEXT_TMPDIR:-${TMPDIR:-/tmp}}), shared by the move itself and
# by _lib_resume_context_index_dir below -- a second independent copy of
# this formula would silently split the index from the destinations it
# indexes on any future rename.
_lib_resume_context_tmpdir_root() {
  printf '%s\n' "${RESUME_CONTEXT_TMPDIR:-${TMPDIR:-/tmp}}"
}

# _lib_resume_context_index_dir
# Prints the path to the per-uid consumed-continuity-file index directory
# (<tmpdir-root>/resume-context-index-$EUID), creating and
# permission-guarding it first. Rows live in day-files named
# consumed.<UTC YYYY-MM-DD>.tsv inside it:
#   - the writer composes today's name
#   - the reader globs consumed.*.tsv in name order (chronological, since
#     the names are fixed-width ASCII digits)
#   - retention deletes whole files by mtime
# That naming contract is stated once, here, and enforced across the
# writer/reader boundary by their shared end-to-end test rather than by a
# third helper.
# Returns 1, printing nothing, if the directory is a symlink or not owned
# by $EUID. /tmp's predictable per-uid path makes it plantable by another
# local user, so ownership -- not the chmod below -- is the actual control.
# mkdir(2)'s atomicity plus the -O check closes the race. A successful call
# always yields a directory owned by the calling EUID. A failed call is
# caught by `[ -O ]` evaluating false, since forging EUID ownership needs
# privilege an attacker doesn't have. The different-owner pre-creation case
# this closes can't be reproduced in single-uid CI -- see
# TestLibResumeContextIndexDir's docstring in test_resume_continuity_lib.py for
# the full POSIX argument, recorded there rather than as an executable test.
# Also returns 1 if the tmpdir root is other- or group-writable without the
# sticky bit -- see the guard below for why.
_lib_resume_context_index_dir() {
  local dir tmpdir_root
  tmpdir_root="$(_lib_resume_context_tmpdir_root)"
  dir="$tmpdir_root/resume-context-index-$EUID"
  # A world- or group-writable tmpdir root needs the sticky bit to stop
  # another local user from unlinking/renaming our directory entry in the
  # mkdir-to-chmod window below.
  # This is verified here rather than assumed, since
  # RESUME_CONTEXT_TMPDIR/TMPDIR can point anywhere, not only at a sticky
  # production /tmp.
  # A root writable by neither the "other" nor the "group" permission class
  # has no other uid able to race this entry in the first place, sticky bit
  # or not.
  # That is also what keeps this guard from rejecting pytest's private
  # tmp_path fixture, which is writable by neither class.
  if [ -n "$(find "$tmpdir_root" -maxdepth 0 \( -perm -0002 -o -perm -0020 \) 2>/dev/null)" ] && [ ! -k "$tmpdir_root" ]; then
    return 1
  fi
  # EEXIST here is the expected steady state from the second call onward;
  # left unguarded by design — safe under `set -e` only because this
  # function always runs inside a command substitution (`$(...)`), never
  # called directly. A future direct call would need its own `|| true`.
  ( umask 077; mkdir -- "$dir" ) 2>/dev/null
  [ ! -L "$dir" ] && [ -d "$dir" ] && [ -O "$dir" ] || return 1
  # The repair chmod below closes a check-then-act window against another
  # local user racing our directory entry, now that the guard above has
  # confirmed $tmpdir_root is not other- or group-writable without the
  # sticky bit.
  chmod -- 700 "$dir" 2>/dev/null
  printf '%s\n' "$dir"
}

# _lib_print_recovery_hint DEST
# Prints, to stderr, the reload command a human would run to load a moved
# continuity file back into a session's system prompt. Shared by
# resume-context.sh (after a launch-mode move) and
# find-consumed-continuity-file.sh (after resolving a slug to a still-live
# destination), so the reload string can't drift between the two callers.
# Uses the literal `claude`, not $RESUME_CONTEXT_LAUNCHER: this is a hint
# for a human to run manually, potentially in a later shell/session where
# that override won't be set.
_lib_print_recovery_hint() {
  local dest="$1"
  printf 'reload with: claude --append-system-prompt-file %s\n' "$dest" >&2
}

# _lib_linked_worktree_root DIR
# Prints the root of the linked worktree containing DIR. Three outcomes:
#   - exit 0, root printed: DIR is in a linked worktree and the root passes
#     _lib_passes_path_char_allowlist.
#   - exit 0, empty stdout: git answered "not linked" -- the git dir equals the
#     common dir, or `rev-parse --git-dir` exited 128 (not a repository).
#   - exit 1, empty stdout: unknown -- an empty DIR (no git runs), any other git
#     status (a fired cap, a missing git, a later call failing), a git dir or
#     common dir that is not a single-line absolute path, or a linked root that
#     fails the allowlist.
# 128 is also git's status for other fatal errors, so each of these reads as
# "not linked": a dubious-ownership refusal, a DIR that no longer exists, and a
# linked worktree whose gitdir entry was pruned. A caller then loads a file that
# names no worktree into such a session.
# Callers capture it as `if root=$(...); then ...; else ...; fi`, which is safe
# under `set -euo pipefail`.
_lib_linked_worktree_root() {
  local dir="${1-}" git_dir_status=0 absolute_git_dir common_git_dir root
  [ -n "$dir" ] || return 1
  _lib_capped git -C "$dir" rev-parse --git-dir >/dev/null 2>&1 || git_dir_status=$?
  case "$git_dir_status" in
    0) ;;
    128) return 0 ;;
    *) return 1 ;;
  esac
  absolute_git_dir=$(_lib_capped git -C "$dir" rev-parse --absolute-git-dir 2>/dev/null) || return 1
  common_git_dir=$(_lib_capped git -C "$dir" rev-parse --path-format=absolute --git-common-dir 2>/dev/null) || return 1
  case "$absolute_git_dir" in
    /*) ;;
    *) return 1 ;;
  esac
  case "$common_git_dir" in
    /*) ;;
    *) return 1 ;;
  esac
  case "$absolute_git_dir$common_git_dir" in
    *$'\n'*) return 1 ;;
  esac
  [ "$absolute_git_dir" != "$common_git_dir" ] || return 0
  root=$(_lib_capped git -C "$dir" rev-parse --show-toplevel 2>/dev/null) || return 1
  _lib_passes_path_char_allowlist "$root" || return 1
  printf '%s' "$root"
}

# _lib_transcript_worktree_binding TRANSCRIPT
# Prints the worktree of the session's active EnterWorktree binding, read from the last top-level
# `worktree-state` record in the Claude Code transcript TRANSCRIPT. Three outcomes:
#   - exit 0, path printed: that record's worktreeSession is an object whose worktreePath is a
#     single-line absolute path, holding no JSON-escaped U+0000, that passes _lib_passes_path_char_allowlist.
#   - exit 0, empty stdout: no line of TRANSCRIPT holds the worktree-state type text, or the last
#     top-level worktree-state record's worktreeSession is null.
#   - exit 1, empty stdout, and one stderr line naming the cause, with no path in it:
#     - `_lib_transcript_worktree_binding: transcript unreadable`: TRANSCRIPT is empty, or not a
#       readable, non-empty regular file.
#     - `_lib_transcript_worktree_binding: transcript read failed (status N)`: grep exits with any
#       status but 0 or 1, a fired cap's 124, 137 or 143 included.
#     - `_lib_transcript_worktree_binding: record parse failed (status N)`: jq exits non-zero.
#     - `_lib_transcript_worktree_binding: no top-level worktree-state record parsed`: a line holds the
#       worktree-state type text, but none parses as a top-level worktree-state record.
#     - `_lib_transcript_worktree_binding: last worktree-state record reshaped`: the last record lacks
#       the worktreeSession key, holds a non-null value that is not an object, or names no usable
#       worktreePath.
# Raw NUL bytes in a matching line are removed before the line is parsed, so a raw NUL inside worktreePath drops out of the printed path rather than taking the reshaped exit 1.
# Callers capture it as `if path=$(...); then ...; else ...; fi`, which is safe under
# `set -euo pipefail`.
# Claude Code does not document the worktree-state record format.
_lib_transcript_worktree_binding() {
  local transcript="${1-}" matching_lines parsed grep_status=0 jq_status=0 binding_path
  if [ -z "$transcript" ] \
    || ! _lib_capped test -f "$transcript" 2>/dev/null \
    || ! _lib_capped test -r "$transcript" 2>/dev/null \
    || ! _lib_capped test -s "$transcript" 2>/dev/null; then
    printf '_lib_transcript_worktree_binding: transcript unreadable\n' >&2
    return 1
  fi
  # The group's `2>/dev/null` also silences bash's own notes on the capture, such as an ignored NUL byte or a killed child.
  { matching_lines=$(_lib_capped grep -a -F -e '"type":"worktree-state"' -- "$transcript" 2>/dev/null); } 2>/dev/null \
    || grep_status=$?
  case "$grep_status" in
    0) ;;
    1) return 0 ;;
    *)
      printf '_lib_transcript_worktree_binding: transcript read failed (status %s)\n' "$grep_status" >&2
      return 1
      ;;
  esac
  # The capture above has already removed raw NUL bytes, so a line holding them parses as the line without them.
  # Each matching line parses on its own, so a torn or non-JSON line is skipped rather than failing the whole read.
  # The records are collected into an array, because last/1 on an empty stream yields null on jq 1.7.1 and no output on 1.8.0 (older versions unchecked).
  # A grep hit that parses as no top-level record reads as drift or a forged line, not as no binding.
  { parsed=$(printf '%s\n' "$matching_lines" | _lib_jq -n -R -r '
      [inputs | fromjson? | select(type == "object") | select(.type == "worktree-state")]
      | if length == 0 then "unparsed"
        else last
          | if has("worktreeSession") | not then "reshaped"
            elif .worktreeSession == null then empty
            elif (.worktreeSession | type) == "object"
              and (.worktreeSession.worktreePath | type) == "string"
              and (.worktreeSession.worktreePath | startswith("/"))
              and (.worktreeSession.worktreePath | contains("\n") | not)
              and (.worktreeSession.worktreePath | explode | all(. != 0))
            then "bound:" + .worktreeSession.worktreePath
            else "reshaped" end
        end' 2>/dev/null); } 2>/dev/null || jq_status=$?
  if [ "$jq_status" -ne 0 ]; then
    printf '_lib_transcript_worktree_binding: record parse failed (status %s)\n' "$jq_status" >&2
    return 1
  fi
  case "$parsed" in
    "") return 0 ;;
    unparsed)
      printf '_lib_transcript_worktree_binding: no top-level worktree-state record parsed\n' >&2
      return 1
      ;;
    bound:/*)
      binding_path="${parsed#bound:}"
      if _lib_passes_path_char_allowlist "$binding_path"; then
        printf '%s' "$binding_path"
        return 0
      fi
      ;;
  esac
  printf '_lib_transcript_worktree_binding: last worktree-state record reshaped\n' >&2
  return 1
}

# _lib_continuity_file_resume_cwd FILE
# Prints what FILE's own `resume-context` commands say about --cwd. An own
# command is a line holding a `resume-context` or `*/resume-context` word and a
# word naming FILE's basename anywhere (handoff §7 and brief §7.5 are the last
# numbered sections). On an own line, a `--cwd TOKEN` must be followed directly
# by that basename, or the line's token is unusable. Three answers:
#   - nothing: absent -- FILE holds no `--cwd` text anywhere, so it names no
#     worktree. This is the only answer that rests on a whole-file search.
#   - a path: usable -- FILE holds `--cwd` text and the scanned tail has own
#     commands whose --cwd all name that one absolute path, with backticks and
#     one trailing `/` stripped and the allowlist satisfied.
#   - $_LIB_RESUME_CWD_UNUSABLE: anything else -- an own --cwd that cannot be
#     used (`--cwd=/x`, a missing, quoted, relative, `~`, non-allowlisted or
#     space-split token), two own --cwd tokens that disagree, FILE holds
#     `--cwd` text but the tail has no own command carrying one, or FILE cannot
#     be read or searched.
# An own command without --cwd does not override an own command with one. A
# line ending in a backslash joins the next non-empty line, so a blank line does not end
# the command as it would in a shell; a trailing CR is ignored.
# Only lines containing `resume-context` within the last
# _LIB_RESUME_CWD_TAIL_BYTES of FILE are tokenized, so tokenizing is bounded.
# The whole-file `--cwd` search is linear in the file's size.
# Always exits 0. The body is a subshell so `set -f` (no globbing of the words
# read from FILE) does not leak into the caller.
_LIB_RESUME_CWD_UNUSABLE="unknown"
_LIB_RESUME_CWD_TAIL_BYTES=8192
_LIB_RESUME_CWD_LINE_TOKEN=""
_LIB_RESUME_CWD_NORMALIZED=""
_lib_continuity_file_resume_cwd() (
  set +e
  set -f
  IFS=$' \t\n'
  local file="${1-}" own_basename tail_text raw_line line carried="" backslash=$'\\' cwd_search_status=0
  local file_token="" file_is_unusable=0
  [ -f "$file" ] || { printf '%s' "$_LIB_RESUME_CWD_UNUSABLE"; exit 0; }
  grep -q -F -e --cwd -- "$file" 2>/dev/null || cwd_search_status=$?
  case "$cwd_search_status" in
    0) ;;
    1) exit 0 ;;
    *) printf '%s' "$_LIB_RESUME_CWD_UNUSABLE"; exit 0 ;;
  esac
  own_basename="${file##*/}"
  # Byte semantics, so ${#tail_text} counts bytes against _LIB_RESUME_CWD_TAIL_BYTES.
  LC_ALL=C
  # One byte beyond the window shows the file is longer; the `x` sentinel keeps trailing newlines.
  # The group's `2>/dev/null` silences bash's "ignored null byte in input" warning for a NUL-bearing file.
  { tail_text=$(tail -c "$((_LIB_RESUME_CWD_TAIL_BYTES + 1))" < "$file" 2>/dev/null && printf x); } 2>/dev/null || { printf '%s' "$_LIB_RESUME_CWD_UNUSABLE"; exit 0; }
  tail_text="${tail_text%x}"
  if [ "${#tail_text}" -gt "$_LIB_RESUME_CWD_TAIL_BYTES" ]; then
    # The first line of the window may be cut mid-line, so it is dropped.
    case "$tail_text" in
      *$'\n'*) tail_text="${tail_text#*$'\n'}" ;;
      *) tail_text="" ;;
    esac
  fi
  # Splitting in memory avoids the per-byte reads of a `read` loop; the trailing
  # empty argument flushes a final backslash continuation.
  IFS=$'\n'
  # shellcheck disable=SC2086 # splitting on newlines is intended; globbing is off via set -f.
  set -- $tail_text ""
  IFS=$' \t\n'
  for raw_line; do
    line="$carried${raw_line%$'\r'}"
    carried=""
    case "$line" in
      *\\) carried="${line%"$backslash"} "; continue ;;
      *resume-context*) ;;
      *) continue ;;
    esac
    _lib_resume_cwd_scan_line "$line" "$own_basename" || continue
    case "$_LIB_RESUME_CWD_LINE_TOKEN" in
      "") ;;
      "$_LIB_RESUME_CWD_UNUSABLE") file_is_unusable=1 ;;
      *)
        if [ -z "$file_token" ]; then
          file_token="$_LIB_RESUME_CWD_LINE_TOKEN"
        elif [ "$file_token" != "$_LIB_RESUME_CWD_LINE_TOKEN" ]; then
          file_is_unusable=1
        fi
        ;;
    esac
  done
  if [ "$file_is_unusable" -eq 1 ] || [ -z "$file_token" ]; then
    printf '%s' "$_LIB_RESUME_CWD_UNUSABLE"
  else
    printf '%s' "$file_token"
  fi
)

# _lib_resume_cwd_scan_line LINE OWN_BASENAME
# Exit 0 when LINE is an own command of OWN_BASENAME's file (see
# _lib_continuity_file_resume_cwd), exit 1 otherwise. On exit 0 sets
# _LIB_RESUME_CWD_LINE_TOKEN to "" (no --cwd on the line), to the one usable
# token, or to $_LIB_RESUME_CWD_UNUSABLE. An accepted --cwd token must be
# followed directly by OWN_BASENAME, else the line is unusable. Relies on the
# caller's `set -f` and IFS.
_lib_resume_cwd_scan_line() {
  local line="$1" own_basename="$2" word trimmed backtick='`' previous_was_cwd_flag=0 word_is_own_file
  local expects_own_file=0
  local is_resume_command=0 names_own_file=0 line_token="" line_is_unusable=0
  # shellcheck disable=SC2086 # word splitting is the tokenizer here; globbing is off via the caller's set -f.
  for word in $line; do
    word="${word//$backtick/}"
    trimmed="$word"
    while :; do
      case "$trimmed" in
        '('* | '"'* | "'"*) trimmed="${trimmed#?}" ;;
        *'.' | *',' | *';' | *':' | *')' | *'"' | *"'") trimmed="${trimmed%?}" ;;
        *) break ;;
      esac
    done
    case "$trimmed" in
      resume-context | */resume-context) is_resume_command=1 ;;
    esac
    word_is_own_file=0
    case "$trimmed" in
      "$own_basename" | */"$own_basename") word_is_own_file=1; names_own_file=1 ;;
    esac
    if [ "$expects_own_file" -eq 1 ]; then
      expects_own_file=0
      [ "$word_is_own_file" -eq 1 ] || line_is_unusable=1
    fi
    if [ "$previous_was_cwd_flag" -eq 1 ]; then
      previous_was_cwd_flag=0
      if [ "$word_is_own_file" -eq 0 ] && _lib_normalize_resume_cwd_token "$word"; then
        expects_own_file=1
        if [ -z "$line_token" ]; then
          line_token="$_LIB_RESUME_CWD_NORMALIZED"
        elif [ "$line_token" != "$_LIB_RESUME_CWD_NORMALIZED" ]; then
          line_is_unusable=1
        fi
      else
        line_is_unusable=1
      fi
      continue
    fi
    case "$word" in
      --cwd) previous_was_cwd_flag=1 ;;
      --cwd=*) line_is_unusable=1 ;;
    esac
  done
  [ "$previous_was_cwd_flag" -eq 0 ] && [ "$expects_own_file" -eq 0 ] || line_is_unusable=1
  [ "$is_resume_command" -eq 1 ] && [ "$names_own_file" -eq 1 ] || return 1
  if [ "$line_is_unusable" -eq 1 ]; then
    _LIB_RESUME_CWD_LINE_TOKEN="$_LIB_RESUME_CWD_UNUSABLE"
  else
    _LIB_RESUME_CWD_LINE_TOKEN="$line_token"
  fi
}

# _lib_normalize_resume_cwd_token TOKEN
# Sets _LIB_RESUME_CWD_NORMALIZED to TOKEN minus one trailing `/` and exits 0
# when it is an absolute path passing _lib_passes_path_char_allowlist; exits 1
# otherwise. Acceptance is judged after the one trailing `/` is stripped, so `/`
# is rejected and `//` is accepted as `/`.
# Sets a global instead of printing so no command substitution forks.
_lib_normalize_resume_cwd_token() {
  local token="${1%/}"
  _LIB_RESUME_CWD_NORMALIZED=""
  case "$token" in
    /*) ;;
    *) return 1 ;;
  esac
  _lib_passes_path_char_allowlist "$token" || return 1
  _LIB_RESUME_CWD_NORMALIZED="$token"
}

# _lib_resume_context_verdict STATE ROOT FILE_TARGET
# Prints `load` when a continuity file belongs to this session's worktree and
# `shell` when it must be resumed through the shell `resume-context` instead.
# STATE is `linked`, `not-linked` or `unknown` (the three outcomes of
# _lib_linked_worktree_root). ROOT is the linked root, FILE_TARGET the file's
# own --cwd (_lib_continuity_file_resume_cwd, including its
# $_LIB_RESUME_CWD_UNUSABLE answer, which never equals a root).
# The comparison is a literal string equality, so a caller that passes a
# non-canonical spelling of the same directory gets `shell`.
#   - linked: load only when FILE_TARGET equals ROOT.
#   - not-linked: load only when FILE_TARGET is empty.
#   - unknown, or any other STATE: shell.
# Always exits 0.
_lib_resume_context_verdict() {
  local state="${1-}" root="${2-}" file_target="${3-}"
  case "$state" in
    linked)
      if [ -n "$root" ] && [ "$file_target" = "$root" ]; then
        printf 'load\n'
      else
        printf 'shell\n'
      fi
      ;;
    not-linked)
      if [ -z "$file_target" ]; then
        printf 'load\n'
      else
        printf 'shell\n'
      fi
      ;;
    *) printf 'shell\n' ;;
  esac
}

# _lib_collect_pending_continuity_files CONFIG_DIR
# Call it directly in the current shell, not in `$(...)` or a pipeline.
# Sets _LIB_PENDING_CONTINUITY_FILES to the pending /handoff and /brief files, handoffs first.
# This glob is the one definition the slash script and the announce hook's slash-form check consult.
# The same two globs are spelled in announce-resume-command.sh and consume-durable-continuity-file-on-read.sh as `case` patterns, and as suffixes in resume-context-same-session.sh.
# The glob runs in a process substitution that resets the expansion options the result depends on, so the caller's settings neither change the result nor are changed.
# A failure inside that subshell is not reported to the caller.
# Entries are not filtered by the path-character allowlist and may hold any byte except NUL, so callers allowlist before interpolating.
_lib_collect_pending_continuity_files() {
  local config_dir="$1" path
  _LIB_PENDING_CONTINUITY_FILES=()
  while IFS= read -r -d '' path; do
    _LIB_PENDING_CONTINUITY_FILES+=("$path")
  done < <(
    unset GLOBIGNORE
    set +f
    shopt -u dotglob nocaseglob nullglob failglob
    for path in "$config_dir"/handoffs/*-handoff.md "$config_dir"/briefs/*-task.md; do
      if [ -f "$path" ] && [ ! -L "$path" ]; then
        printf '%s\0' "$path"
      fi
    done
  )
}

# _lib_is_pending_continuity_file CONFIG_DIR PATH
# Exits 0 when PATH is, spelled exactly, a member of _lib_collect_pending_continuity_files.
# It overwrites _LIB_PENDING_CONTINUITY_FILES.
# Membership does not imply the slash script lists PATH, because the script also applies the path-character allowlist.
# The caller allowlists PATH before this call.
_lib_is_pending_continuity_file() {
  local pending_path
  _lib_collect_pending_continuity_files "$1"
  for pending_path in "${_LIB_PENDING_CONTINUITY_FILES[@]}"; do
    if [ "$pending_path" = "$2" ]; then
      return 0
    fi
  done
  return 1
}

# _lib_sanitize_for_terminal VALUE
# Prints VALUE with raw control bytes (0x01-0x08, 0x0a-0x1f, 0x7f) stripped.
# Tab (0x09) is preserved: it is a legitimate field separator in at least
# one caller's format, not a byte that caller needs guarding against. See
# docs/scripts.md's find-consumed-continuity-file.sh entry for the shared
# callers, threat model, and the C1/bidi/zero-width residual-scope
# rationale.
# Pure-bash loop, not `tr -d`, so a PATH missing `tr` can't abort this
# always-on-success-path sanitizer.
# `local LC_ALL=C` forces byte-wise indexing (`${value:i:1}`, `${#value}`)
# over VALUE, which need not be valid UTF-8: every UTF-8 continuation and
# lead byte is >=0x80, so this byte-wise indexing never splits a multi-byte
# sequence at a strip point.
_lib_sanitize_for_terminal() {
  local value="$1" out="" i len char
  local LC_ALL=C
  len=${#value}
  for (( i = 0; i < len; i++ )); do
    char="${value:i:1}"
    case "$char" in
      [$'\x01'-$'\x08']|[$'\x0a'-$'\x1f']|$'\x7f') continue ;;
    esac
    out+="$char"
  done
  printf '%s' "$out"
}
