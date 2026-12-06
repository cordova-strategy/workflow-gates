#!/usr/bin/env bash
# _branch-records-lib.sh — copies a worktree's agent-reviews/ and session transcripts, or a stale review-ledger file, into the branch-records archive before its remover deletes it.
#
# Sourced by cleanup-merged-branches.sh, cleanup-idle-open-pr-worktrees.sh, review-ledger.sh and import-peer-worktrees.sh, after hooks/_lib.sh.
# Not executable on its own; source it, do not invoke it.
# No archive function depends on the caller's `pipefail`.
# Call the archive functions in the current shell, not in a command substitution or pipeline, because their outputs and the snapshot counter live in the caller's shell.
# Only commands run through `_lib_capped` and `_lib_jq` are capped, so a stall in any other step, a shell test or a redirection included, hangs the caller until interrupted.
# docs/agent-branch-records.md is the home of the archive layout and the reason table.
#
# Provides:
#   branch_records_status              — whether the archive is disabled, ready or unavailable
#   branch_records_archive_worktree    — a verified copy of one worktree's session transcripts and a verified snapshot of its agent-reviews/
#   branch_records_archive_ledger_file — a verified copy of one review-ledger file
#   _branch_records_tree_is_plain      — whether a tree, its root included, holds only regular files and directories

_BRANCH_RECORDS_SENTINEL_NAME='.agent-branch-records-root'
_BRANCH_RECORDS_MANIFEST_SCHEMA_VERSION=1

# One fixed one-line string per refusal cause. The docs' reason table quotes each value in backticks.
_BRANCH_RECORDS_REASON_CONFIG='the config directory or the archive setting could not be resolved'
_BRANCH_RECORDS_REASON_SENTINEL='the archive root is missing its readiness marker'
_BRANCH_RECORDS_REASON_STALLED='a filesystem call under the archive root did not answer in time'
_BRANCH_RECORDS_REASON_ROOT_NOT_WRITABLE='the archive root is not writable'
_BRANCH_RECORDS_REASON_ACCOUNT_NOT_WRITABLE="this account's archive directory is not writable"
_BRANCH_RECORDS_REASON_LEDGER_KEY="the worktree's repository root or ledger key could not be resolved"
_BRANCH_RECORDS_REASON_UNSUPPORTED_ENTRY='agent-reviews is not a plain directory, or holds an entry that is neither a regular file nor a directory'
_BRANCH_RECORDS_REASON_DIRECTORY='an archive directory could not be created'
_BRANCH_RECORDS_REASON_SNAPSHOT_MKDIR='the snapshot directory could not be created'
_BRANCH_RECORDS_REASON_COPY_FAILED='copying agent-reviews failed'
_BRANCH_RECORDS_REASON_COPY_MISMATCH='the snapshot copy of agent-reviews differs from the original'
_BRANCH_RECORDS_REASON_MANIFEST='the snapshot manifest could not be written'
_BRANCH_RECORDS_REASON_KEY_UNREADABLE='the archive setting in claude-config.toml could not be read as true or false'
_BRANCH_RECORDS_REASON_LEDGER_COPY_FAILED='copying a review ledger file failed'
_BRANCH_RECORDS_REASON_LEDGER_COPY_MISMATCH='the archived copy of a review ledger file differs from the original'
_BRANCH_RECORDS_REASON_TRANSCRIPT_COPY_FAILED='copying a session transcript into the archive failed'
_BRANCH_RECORDS_REASON_TRANSCRIPT_COPY_MISMATCH='the archived copy of a session transcript differs from the original'

# The success lines of both cleanup scripts end with this notice.
# shellcheck disable=SC2034 # read by the sourcing scripts, not by this lib; a lib-side reader would exist only to quiet this check.
BRANCH_RECORDS_TRANSCRIPTS_SUFFIX='(persists regardless of cleanupPeriodDays)'

# Outputs, read by the sourcing scripts.
BRANCH_RECORDS_STATE=''
BRANCH_RECORDS_REASON=''
BRANCH_RECORDS_ACCOUNT_DIR=''
BRANCH_RECORDS_SNAPSHOT=''
BRANCH_RECORDS_CONFIG_DIR=''
BRANCH_RECORDS_TRANSCRIPTS=''

# Per-shell counter that keeps two snapshot names apart within one second.
_branch_records_snapshot_seq=0

# _branch_records_canonical_dir DIR
# The cd runs in a subshell so the caller's cwd and CDPATH are untouched.
_branch_records_canonical_dir() {
  local resolved
  resolved=$(CDPATH='' cd -P -- "$1" 2>/dev/null && pwd -P) || return 1
  [ -n "$resolved" ] || return 1
  printf '%s' "$resolved"
}

# _branch_records_encode_component PATH
# Prints PATH as one path component. `%` is replaced before `/`, so a literal `%2F` in PATH stays distinct from an encoded slash.
_branch_records_encode_component() {
  local percent='%' slash='/' encoded="$1"
  encoded=${encoded//"$percent"/%25}
  encoded=${encoded//"$slash"/%2F}
  printf '%s' "$encoded"
}

# _branch_records_mark_unavailable REASON
_branch_records_mark_unavailable() {
  BRANCH_RECORDS_STATE=unavailable
  BRANCH_RECORDS_REASON="$1"
}

# _branch_records_toml_confirms_off CONFIG_DIR
# Returns 0 when CONFIG_DIR's claude-config.toml provably does not exist.
# Returns 0 when the file was read and holds no line containing the text agent_branch_records that _config_line_key_value cannot parse, and no line for the key whose value is other than true or false.
# A failed lookup proves absence only when the nearest existing ancestor is a searchable directory, because EACCES, ELOOP and ENOTDIR also fail it.
# Every other outcome returns 1, except these three residuals, which return 0:
# - A stat error such as EIO, ESTALE or ETIMEDOUT under a searchable parent, which reads as absence.
# - A transient read failure inside the config reader's own read, which is not detected here.
# - A misspelled key name, which is not detected.
_branch_records_toml_confirms_off() {
  local state_file="$1/$_CONFIG_STATE_FILENAME" entry="$1/$_CONFIG_STATE_FILENAME" parent
  while [ ! -e "$entry" ] && [ ! -L "$entry" ]; do
    # `${entry%/*}` of `/` is empty and `${parent:-/}` restores `/`, so only this line ends the walk if stat of `/` fails.
    [ "$entry" != / ] || return 1
    parent=${entry%/*}
    [ "$parent" != "$entry" ] || return 1
    entry=${parent:-/}
  done
  if [ "$entry" != "$state_file" ]; then
    [ -d "$entry" ] && [ -x "$entry" ] || return 1
    return 0
  fi
  [ -f "$state_file" ] || return 1

  # Not `$(<file)`, which exits a `set -e` caller on a read failure even inside `||`.
  # The braces let the redirect also hide bash's null-byte warning, which an inline `2>/dev/null` on the assignment does not.
  local content
  { content=$(cat -- "$state_file"); } 2>/dev/null || return 1
  # Same single-BOM strip as _config_file_lines, which cannot report a read failure.
  content="${content#$'\xEF\xBB\xBF'}"

  local line key_out value_out line_status
  while IFS= read -r line || [ -n "$line" ]; do
    line_status=0
    _config_line_key_value "$line" key_out value_out || line_status=$?
    case "$line_status" in
      0)
        if [ "$key_out" = agent_branch_records ] && [ "$value_out" != true ] && [ "$value_out" != false ]; then
          return 1
        fi
        ;;
      1) ;;
      *)
        case "$line" in
          *agent_branch_records*) return 1 ;;
        esac
        ;;
    esac
  done <<< "$content"
  return 0
}

# branch_records_status
# Always returns 0. Sets BRANCH_RECORDS_STATE (disabled, ready or unavailable),
# BRANCH_RECORDS_REASON (unavailable only), and BRANCH_RECORDS_ACCOUNT_DIR and BRANCH_RECORDS_CONFIG_DIR (ready only). Creates nothing.
branch_records_status() {
  BRANCH_RECORDS_STATE=disabled
  BRANCH_RECORDS_REASON=''
  BRANCH_RECORDS_ACCOUNT_DIR=''
  BRANCH_RECORDS_CONFIG_DIR=''

  local key_status=0 config_dir canonical_config_dir
  _config_enabled agent_branch_records || key_status=$?
  if [ "$key_status" -gt 1 ] || ! config_dir=$(_lib_config_dir); then
    _branch_records_mark_unavailable "$_BRANCH_RECORDS_REASON_CONFIG"
    return 0
  fi
  if [ "$key_status" -eq 1 ]; then
    _branch_records_toml_confirms_off "$config_dir" || _branch_records_mark_unavailable "$_BRANCH_RECORDS_REASON_KEY_UNREADABLE"
    return 0
  fi

  canonical_config_dir=$(_branch_records_canonical_dir "$config_dir") || {
    _branch_records_mark_unavailable "$_BRANCH_RECORDS_REASON_CONFIG"
    return 0
  }

  local root="${HOME:-}/.local/state/agent-branch-records"
  local account_dir
  account_dir="$root/$(_branch_records_encode_component "$canonical_config_dir")"

  local probe_status=0
  _lib_capped test -f "$root/$_BRANCH_RECORDS_SENTINEL_NAME" >/dev/null 2>&1 || probe_status=$?
  if [ "$probe_status" -ne 0 ]; then
    if _lib_status_consistent_with_cap_kill "$probe_status"; then
      _branch_records_mark_unavailable "$_BRANCH_RECORDS_REASON_STALLED"
    else
      _branch_records_mark_unavailable "$_BRANCH_RECORDS_REASON_SENTINEL"
    fi
    return 0
  fi

  # Once the account directory exists no step writes the root, so the root is probed only before that.
  local write_target="$root" not_writable_reason="$_BRANCH_RECORDS_REASON_ROOT_NOT_WRITABLE"
  if [ -d "$account_dir" ]; then
    write_target="$account_dir"
    not_writable_reason="$_BRANCH_RECORDS_REASON_ACCOUNT_NOT_WRITABLE"
  fi
  probe_status=0
  _lib_capped test -w "$write_target" >/dev/null 2>&1 || probe_status=$?
  if [ "$probe_status" -ne 0 ]; then
    if _lib_status_consistent_with_cap_kill "$probe_status"; then
      _branch_records_mark_unavailable "$_BRANCH_RECORDS_REASON_STALLED"
    else
      _branch_records_mark_unavailable "$not_writable_reason"
    fi
    return 0
  fi

  BRANCH_RECORDS_STATE=ready
  BRANCH_RECORDS_ACCOUNT_DIR="$account_dir"
  BRANCH_RECORDS_CONFIG_DIR="$canonical_config_dir"
  return 0
}

# _branch_records_abandon_snapshot SNAPSHOT_DIR REASON
# Removes the partial copy this call's mkdir created, ignoring the removal's own status so REASON stands.
# Returns 1.
_branch_records_abandon_snapshot() {
  rm -rf -- "${1:?}" >/dev/null 2>&1 || true
  BRANCH_RECORDS_REASON="$2"
  return 1
}

# _branch_records_tree_is_plain DIR
# Runs without -L, so a symlink is reported as itself and is refused.
_branch_records_tree_is_plain() {
  local scan_status=0 unsupported_entries
  unsupported_entries=$(find "$1" ! -type f ! -type d -print 2>/dev/null) || scan_status=$?
  [ "$scan_status" -eq 0 ] && [ -z "$unsupported_entries" ]
}

# _branch_records_find_reusable_snapshot KEY_DIR TIP_SHA LEDGER_KEY AGENT_REVIEWS SOURCE_DIR
# Prints the newest complete snapshot under KEY_DIR that still matches the worktree.
# Returns 0 on a match, 1 on a miss, and 2 when a capped call was killed at the cap.
_branch_records_find_reusable_snapshot() {
  local key_dir="$1" tip_sha="$2" ledger_key="$3" agent_reviews="$4" source_dir="$5"

  local manifests find_status=0
  manifests=$(_lib_capped find "$key_dir" -mindepth 2 -maxdepth 2 -name manifest.json -type f 2>/dev/null) || find_status=$?
  if [ "$find_status" -ne 0 ]; then
    if _lib_status_consistent_with_cap_kill "$find_status"; then
      return 2
    fi
    return 1
  fi

  local sorted_manifests candidate
  sorted_manifests=$(LC_ALL=C sort <<<"$manifests") || return 1
  candidate=${sorted_manifests##*$'\n'}
  [ -n "$candidate" ] || return 1

  # The selected output is the manifest's stored agent_reviews, which equals the current value whenever the comparison holds.
  local stored_agent_reviews jq_status=0
  # shellcheck disable=SC2016 # single-quoted on purpose: the $names are jq --arg variables, and double quotes would expand them in the shell.
  stored_agent_reviews=$(_lib_jq -e -r --arg tip_sha "$tip_sha" --arg ledger_key "$ledger_key" --arg agent_reviews "$agent_reviews" \
    'select(.tip_sha == $tip_sha and .ledger_key == $ledger_key and .agent_reviews == $agent_reviews) | .agent_reviews' \
    "$candidate" 2>/dev/null) || jq_status=$?
  if [ "$jq_status" -ne 0 ]; then
    if _lib_status_consistent_with_cap_kill "$jq_status"; then
      return 2
    fi
    return 1
  fi

  local snapshot_dir=${candidate%/manifest.json}
  if [ "$stored_agent_reviews" = copied ]; then
    diff -r "$snapshot_dir/agent-reviews" "$source_dir" >/dev/null 2>&1 || return 1
  fi
  printf '%s' "$snapshot_dir"
}

# _branch_records_make_archive_dirs ACCOUNT_DIR [DIR...]
# Creates ACCOUNT_DIR and then each DIR in order, and narrows ACCOUNT_DIR to 0700.
# Returns 1 with BRANCH_RECORDS_REASON set to the directory reason when a directory stays missing.
_branch_records_make_archive_dirs() {
  local account_dir="$1" archive_dir
  shift
  for archive_dir in "$account_dir" "$@"; do
    [ -d "$archive_dir" ] && continue
    # A concurrent first run may have just made it, so a failed mkdir only counts when the directory is still missing.
    ( umask 077; _lib_capped mkdir -- "$archive_dir" ) >/dev/null 2>&1 || [ -d "$archive_dir" ] || {
      BRANCH_RECORDS_REASON="$_BRANCH_RECORDS_REASON_DIRECTORY"
      return 1
    }
  done
  _lib_capped chmod -- 700 "$account_dir" >/dev/null 2>&1 || true
}

# _branch_records_is_byte_prefix SHORT LONG
# Returns 0 when SHORT's bytes are exactly the start of LONG.
# An empty SHORT answers yes before any other call, so a copy of an empty original is replaced once it grows.
# A failed `head` answers no, whether or not the caller set `pipefail`, because each pipeline status is read.
_branch_records_is_byte_prefix() {
  local short="$1" long="$2" size statuses=()
  [ -f "$short" ] && [ ! -s "$short" ] && return 0
  size=$(wc -c 2>/dev/null <"$short") || return 1
  size=${size//[[:space:]]/}
  case "$size" in
    '' | *[!0-9]*) return 1 ;;
  esac
  { head -c "$size" -- "$long" 2>/dev/null | cmp -s - "$short" 2>/dev/null; statuses=("${PIPESTATUS[@]}"); } || true
  [ "${statuses[0]:-1}" -eq 0 ] && [ "${statuses[1]:-1}" -eq 0 ]
}

# _branch_records_beside_name ORIGINAL NAME
# Prints NAME.<UTC stamp of ORIGINAL's last write>, the name a differing generation of NAME is archived under.
# The name no longer ends in `.jsonl`, so a transcript reader that matches `*.jsonl` never counts one session twice.
_branch_records_beside_name() {
  local stamp
  stamp=$(date -u -r "$1" +%Y%m%dT%H%M%SZ 2>/dev/null) || stamp=''
  [ -n "$stamp" ] || return 1
  printf '%s.%s' "$2" "$stamp"
}

# _branch_records_set_failure_reason STATUS FALLBACK_REASON
# Sets BRANCH_RECORDS_REASON to the stalled-call reason when STATUS is a cap kill, and to FALLBACK_REASON otherwise.
_branch_records_set_failure_reason() {
  if _lib_status_consistent_with_cap_kill "$1"; then
    BRANCH_RECORDS_REASON="$_BRANCH_RECORDS_REASON_STALLED"
  else
    BRANCH_RECORDS_REASON="$2"
  fi
}

# _branch_records_place_transcript_copy NAME
# Moves the verified "$staging/copy" to NAME.
# Judges the outcome by what is on disk, because GNU and BSD `mv -n` report a refusal differently.
# Returns 0 when NAME ends as a regular file holding the copy's bytes, 2 when NAME holds other bytes, and 1 with BRANCH_RECORDS_REASON set otherwise.
_branch_records_place_transcript_copy() {
  # Reads `staging`, which _branch_records_archive_transcripts declares local and removes, by bash dynamic scope.
  local name="$1" copy="$staging/copy" judged_after_move=0 move_status
  while :; do
    if [ ! -e "$name" ] && [ "$judged_after_move" -eq 0 ]; then
      move_status=0
      _lib_capped mv -n -- "$copy" "$name" >/dev/null 2>&1 || move_status=$?
      if [ -f "$name" ] && [ ! -e "$copy" ]; then
        return 0
      fi
      if [ -f "$name" ]; then
        # A concurrent run placed NAME first, so NAME is judged as any existing file is.
        judged_after_move=1
        continue
      fi
      _branch_records_set_failure_reason "$move_status" "$_BRANCH_RECORDS_REASON_TRANSCRIPT_COPY_FAILED"
      return 1
    fi
    # The -f test comes before any read, because cmp on a FIFO would hang the run.
    if [ ! -f "$name" ]; then
      BRANCH_RECORDS_REASON="$_BRANCH_RECORDS_REASON_TRANSCRIPT_COPY_FAILED"
      return 1
    fi
    if cmp -s -- "$copy" "$name" >/dev/null 2>&1; then
      return 0
    fi
    if _branch_records_is_byte_prefix "$name" "$copy"; then
      move_status=0
      _lib_capped mv -f -- "$copy" "$name" >/dev/null 2>&1 || move_status=$?
      if [ -f "$name" ] && [ ! -e "$copy" ]; then
        return 0
      fi
      _branch_records_set_failure_reason "$move_status" "$_BRANCH_RECORDS_REASON_TRANSCRIPT_COPY_FAILED"
      return 1
    fi
    return 2
  done
}

# _branch_records_archive_transcript_file ORIGINAL SOURCE_DIR DESTINATION ACCOUNT_DIR
# Archives one regular file of SOURCE_DIR under DESTINATION, at the same relative name.
# Makes the calling step's staging directory at the first file that needs a copy.
# Returns 0 when the file is archived, or 1 with BRANCH_RECORDS_REASON set.
_branch_records_archive_transcript_file() {
  local original="$1" source_dir="$2" destination="$3" account_dir="$4"
  local name="$destination${original#"$source_dir"}" beside='' parent made copy place_status=0 compare_status=0 mkdir_status=0 mktemp_status=0

  if [ -f "$name" ]; then
    if cmp -s -- "$original" "$name" >/dev/null 2>&1; then
      return 0
    fi
    if ! beside=$(_branch_records_beside_name "$original" "$name"); then
      BRANCH_RECORDS_REASON="$_BRANCH_RECORDS_REASON_TRANSCRIPT_COPY_FAILED"
      return 1
    fi
    if [ -f "$beside" ] && cmp -s -- "$original" "$beside" >/dev/null 2>&1; then
      return 0
    fi
  fi

  parent=${name%/*}
  if [ ! -d "$parent" ]; then
    # A concurrent run may have just made it, so a failed mkdir only counts when the directory is still missing.
    ( umask 077; _lib_capped mkdir -p -- "$parent" ) >/dev/null 2>&1 || mkdir_status=$?
    if [ "$mkdir_status" -ne 0 ] && [ ! -d "$parent" ]; then
      _branch_records_set_failure_reason "$mkdir_status" "$_BRANCH_RECORDS_REASON_DIRECTORY"
      return 1
    fi
  fi

  # Reads and sets `staging`, which _branch_records_archive_transcripts declares local and removes, by bash dynamic scope.
  if [ -z "$staging" ]; then
    # `staging` is assigned only once mktemp -d exits 0 with a path, so the caller's cleanup never acts on a failed call's output.
    made=$(_lib_capped mktemp -d "$account_dir/.archiving.XXXXXXXXXX" 2>/dev/null) || mktemp_status=$?
    if [ "$mktemp_status" -ne 0 ] || [ -z "$made" ]; then
      _branch_records_set_failure_reason "$mktemp_status" "$_BRANCH_RECORDS_REASON_TRANSCRIPT_COPY_FAILED"
      return 1
    fi
    staging="$made"
  fi
  copy="$staging/copy"
  # cp runs without -p, which would also copy the owner and a wider mode, so touch -r restores only the mtime.
  if ! ( umask 077; cp -- "$original" "$copy" ) >/dev/null 2>&1 || ! touch -r "$original" -- "$copy" >/dev/null 2>&1; then
    BRANCH_RECORDS_REASON="$_BRANCH_RECORDS_REASON_TRANSCRIPT_COPY_FAILED"
    return 1
  fi
  cmp -s -- "$original" "$copy" >/dev/null 2>&1 || compare_status=$?
  case "$compare_status" in
    0) ;;
    1)
      BRANCH_RECORDS_REASON="$_BRANCH_RECORDS_REASON_TRANSCRIPT_COPY_MISMATCH"
      return 1
      ;;
    *)
      BRANCH_RECORDS_REASON="$_BRANCH_RECORDS_REASON_TRANSCRIPT_COPY_FAILED"
      return 1
      ;;
  esac

  _branch_records_place_transcript_copy "$name" || place_status=$?
  case "$place_status" in
    0) return 0 ;;
    2) ;;
    *) return 1 ;;
  esac
  # NAME holds other bytes, so the copy goes beside it and nothing archived is replaced.
  if [ -z "$beside" ] && ! beside=$(_branch_records_beside_name "$original" "$name"); then
    BRANCH_RECORDS_REASON="$_BRANCH_RECORDS_REASON_TRANSCRIPT_COPY_FAILED"
    return 1
  fi
  place_status=0
  _branch_records_place_transcript_copy "$beside" || place_status=$?
  case "$place_status" in
    0) return 0 ;;
    2) BRANCH_RECORDS_REASON="$_BRANCH_RECORDS_REASON_TRANSCRIPT_COPY_FAILED" ;;
  esac
  return 1
}

# _branch_records_archive_transcripts WORKTREE CONFIG_DIR ACCOUNT_DIR
# Copies every regular file under <CONFIG_DIR>/projects/<slug>/ into <ACCOUNT_DIR>/projects/<slug>/, except the slug directory's own memory/ and every tool-results/ directory.
# A non-ASCII character in WORKTREE becomes one `-` in the slug under Bash 5.2 in a UTF-8 locale, and one per byte in the C locale.
# A missing source directory returns 0 and creates nothing. A link or other non-regular entry is skipped.
# Returns 0 with BRANCH_RECORDS_TRANSCRIPTS naming the destination when at least one file was listed.
# Returns 1 with BRANCH_RECORDS_REASON set at the first file that fails, when the listing itself fails, or when WORKTREE is empty, which would otherwise name every project's transcripts.
# Removes nothing under CONFIG_DIR, and under ACCOUNT_DIR only the staging directory this call made and its one `copy` file.
# The one other change to an archived file is a rename over a file that is a strict byte prefix of the new copy.
# shellcheck disable=SC2034 # read by the sourcing scripts, not by this lib; a lib-side reader would exist only to quiet this check.
_branch_records_archive_transcripts() {
  local worktree="$1" config_dir="$2" account_dir="$3"
  if [ -z "$worktree" ]; then
    BRANCH_RECORDS_REASON="$_BRANCH_RECORDS_REASON_TRANSCRIPT_COPY_FAILED"
    return 1
  fi
  local slug=${worktree//[^A-Za-z0-9]/-}
  local source_dir="$config_dir/projects/$slug" destination="$account_dir/projects/$slug"
  [ -d "$source_dir" ] || return 0

  # Assigned by _branch_records_archive_transcript_file through bash's dynamic scope.
  local staging='' original listed=0 failed=0 find_status=0 loop_status=0
  # The listing is read from fd 3 so that no command in the loop can consume it.
  while IFS= read -r -d '' -u 3 original; do
    listed=1
    if ! _branch_records_archive_transcript_file "$original" "$source_dir" "$destination" "$account_dir"; then
      failed=1
      break
    fi
  done 3< <(find "$source_dir" \( -path "*/projects/$slug/memory" -o -type d -name tool-results \) -prune -o -type f -print0 2>/dev/null) || loop_status=$?
  if [ "$loop_status" -ne 0 ]; then
    # A loop that ran returns 0, so a nonzero status means the listing was never opened, and `$!` is then some other job's pid.
    BRANCH_RECORDS_REASON="$_BRANCH_RECORDS_REASON_TRANSCRIPT_COPY_FAILED"
    failed=1
  elif [ "$failed" -eq 0 ]; then
    # Only a fully read listing carries find's status. After a failed file `find` can still be writing into the closed pipe and exit 141.
    # Reading find's status through `wait "$!"` on the process substitution was verified on bash 5.2 only.
    # No background job may start in the loop body or its callees, because `wait "$!"` reads the process substitution's pid.
    wait "$!" || find_status=$?
    if [ "$find_status" -ne 0 ]; then
      BRANCH_RECORDS_REASON="$_BRANCH_RECORDS_REASON_TRANSCRIPT_COPY_FAILED"
      failed=1
    fi
  fi

  if [ -n "$staging" ]; then
    rm -f -- "$staging/copy" >/dev/null 2>&1 || true
    rmdir -- "$staging" >/dev/null 2>&1 || true
  fi
  [ "$failed" -eq 0 ] || return 1
  if [ "$listed" -eq 1 ]; then
    BRANCH_RECORDS_TRANSCRIPTS="$destination"
  fi
  return 0
}

# branch_records_archive_worktree WORKTREE BRANCH MAIN_WORKTREE TRIGGER
# BRANCH is the name that refs/heads/<BRANCH> resolves, with neither a refs/heads/ nor a heads/ prefix, because the ledger key hashes it verbatim.
# Returns 0 with BRANCH_RECORDS_SNAPSHOT and BRANCH_RECORDS_TRANSCRIPTS empty when the archive is disabled, which means nothing was archived.
# Returns 0 with BRANCH_RECORDS_SNAPSHOT naming a complete snapshot of the worktree's current state when the archive is ready.
# Returns 1 with BRANCH_RECORDS_REASON set otherwise.
# BRANCH_RECORDS_TRANSCRIPTS names the transcripts' destination directory, and stays empty when no transcript file was found.
# The transcripts are copied first, so a reused snapshot never skips the copy and a failed copy leaves no new snapshot.
# A snapshot is complete once its manifest.json exists, which is written last.
# shellcheck disable=SC2034 # BRANCH_RECORDS_REASON, BRANCH_RECORDS_SNAPSHOT and BRANCH_RECORDS_TRANSCRIPTS are read by the sourcing scripts, not by this lib.
branch_records_archive_worktree() {
  local worktree="${1-}" branch="${2-}" main_worktree="${3-}" trigger="${4-}"
  BRANCH_RECORDS_SNAPSHOT=''
  BRANCH_RECORDS_TRANSCRIPTS=''
  BRANCH_RECORDS_REASON=''

  branch_records_status
  case "$BRANCH_RECORDS_STATE" in
    disabled) return 0 ;;
    ready) ;;
    *) return 1 ;;
  esac
  local account_dir="$BRANCH_RECORDS_ACCOUNT_DIR" config_dir="$BRANCH_RECORDS_CONFIG_DIR"

  if [ -z "$worktree" ] || [ -z "$branch" ] || [ -z "$main_worktree" ] || [ -z "$trigger" ]; then
    BRANCH_RECORDS_REASON="$_BRANCH_RECORDS_REASON_LEDGER_KEY"
    return 1
  fi

  local source_dir="$worktree/agent-reviews" agent_reviews
  if [ -L "$source_dir" ]; then
    BRANCH_RECORDS_REASON="$_BRANCH_RECORDS_REASON_UNSUPPORTED_ENTRY"
    return 1
  elif [ -d "$source_dir" ]; then
    agent_reviews=copied
    if ! _branch_records_tree_is_plain "$source_dir"; then
      BRANCH_RECORDS_REASON="$_BRANCH_RECORDS_REASON_UNSUPPORTED_ENTRY"
      return 1
    fi
  elif [ -e "$source_dir" ]; then
    BRANCH_RECORDS_REASON="$_BRANCH_RECORDS_REASON_UNSUPPORTED_ENTRY"
    return 1
  else
    # A failed stat of agent-reviews or .git for want of search permission on the worktree or an ancestor reads as absent.
    # The same permissions stop git worktree remove deleting the entry, so the findings stay on disk.
    # With an unsearchable ancestor git may still unregister the worktree.
    agent_reviews=absent
  fi

  # Without a .git, git would walk up to an enclosing repository and hash the wrong root.
  local ledger_repo_root ledger_key tip_sha
  if [ -e "$worktree/.git" ]; then
    ledger_repo_root=$(_lib_capped git -C "$worktree" rev-parse --show-toplevel 2>/dev/null) || ledger_repo_root=''
    if [ -z "$ledger_repo_root" ]; then
      BRANCH_RECORDS_REASON="$_BRANCH_RECORDS_REASON_LEDGER_KEY"
      return 1
    fi
  else
    ledger_repo_root="$worktree"
  fi
  ledger_key=$(_lib_reviewer_round_state_key_for_branch "$ledger_repo_root" "$branch") || ledger_key=''
  if [ -z "$ledger_key" ]; then
    BRANCH_RECORDS_REASON="$_BRANCH_RECORDS_REASON_LEDGER_KEY"
    return 1
  fi
  tip_sha=$(_lib_capped git -C "$main_worktree" rev-parse --verify -q "refs/heads/$branch^{commit}" 2>/dev/null) || tip_sha=''

  local branches_dir="$account_dir/branches"
  local key_dir="$branches_dir/$ledger_key"
  _branch_records_make_archive_dirs "$account_dir" "$branches_dir" "$key_dir" || return 1
  _branch_records_archive_transcripts "$worktree" "$config_dir" "$account_dir" || return 1

  # Every miss falls through to a fresh copy, so a removal never rests on a doubtful snapshot.
  local reusable_snapshot reuse_status=0
  reusable_snapshot=$(_branch_records_find_reusable_snapshot "$key_dir" "$tip_sha" "$ledger_key" "$agent_reviews" "$source_dir") || reuse_status=$?
  case "$reuse_status" in
    0)
      BRANCH_RECORDS_SNAPSHOT="$reusable_snapshot"
      return 0
      ;;
    1) ;;
    *)
      BRANCH_RECORDS_REASON="$_BRANCH_RECORDS_REASON_STALLED"
      return 1
      ;;
  esac

  local stamp snapshot_dir
  stamp=$(date -u +%Y%m%dT%H%M%SZ) || stamp=''
  if [ -z "$stamp" ]; then
    BRANCH_RECORDS_REASON="$_BRANCH_RECORDS_REASON_SNAPSHOT_MKDIR"
    return 1
  fi
  _branch_records_snapshot_seq=$((_branch_records_snapshot_seq + 1))
  snapshot_dir="$key_dir/$stamp.$$.$_branch_records_snapshot_seq"
  # mkdir without -p creates the path or fails, so exit 0 shows this call owns the directory.
  ( umask 077; _lib_capped mkdir -- "$snapshot_dir" ) >/dev/null 2>&1 || {
    BRANCH_RECORDS_REASON="$_BRANCH_RECORDS_REASON_SNAPSHOT_MKDIR"
    return 1
  }

  if [ "$agent_reviews" = copied ]; then
    cp -RPp "$source_dir" "$snapshot_dir/agent-reviews" >/dev/null 2>&1 \
      || { _branch_records_abandon_snapshot "$snapshot_dir" "$_BRANCH_RECORDS_REASON_COPY_FAILED"; return 1; }
    # An entry added after the first scan is copied as itself, and diff -r follows links, so the copy is scanned again.
    _branch_records_tree_is_plain "$snapshot_dir/agent-reviews" \
      || { _branch_records_abandon_snapshot "$snapshot_dir" "$_BRANCH_RECORDS_REASON_UNSUPPORTED_ENTRY"; return 1; }
    diff -r "$source_dir" "$snapshot_dir/agent-reviews" >/dev/null 2>&1 \
      || { _branch_records_abandon_snapshot "$snapshot_dir" "$_BRANCH_RECORDS_REASON_COPY_MISMATCH"; return 1; }
  fi

  local archived_at manifest_tmp="$snapshot_dir/manifest.json.tmp"
  archived_at=$(date -u +%Y-%m-%dT%H:%M:%SZ) || archived_at=''
  if [ -z "$archived_at" ]; then
    _branch_records_abandon_snapshot "$snapshot_dir" "$_BRANCH_RECORDS_REASON_MANIFEST"
    return 1
  fi
  # A snapshot counts as complete once the manifest is renamed into place, and its content is not read back.
  # shellcheck disable=SC2016 # single-quoted on purpose: the $names are jq --arg variables, and double quotes would expand them in the shell.
  _lib_jq -n \
    --argjson schema_version "$_BRANCH_RECORDS_MANIFEST_SCHEMA_VERSION" \
    --arg archived_at "$archived_at" \
    --arg trigger "$trigger" \
    --arg branch "$branch" \
    --arg tip_sha "$tip_sha" \
    --arg worktree_path "$worktree" \
    --arg main_worktree_path "$main_worktree" \
    --arg ledger_repo_root "$ledger_repo_root" \
    --arg ledger_key "$ledger_key" \
    --arg agent_reviews "$agent_reviews" \
    '{schema_version: $schema_version, archived_at: $archived_at, trigger: $trigger, branch: $branch,
      tip_sha: $tip_sha, worktree_path: $worktree_path, main_worktree_path: $main_worktree_path,
      ledger_repo_root: $ledger_repo_root, ledger_key: $ledger_key, agent_reviews: $agent_reviews}' \
    > "$manifest_tmp" 2>/dev/null \
    || { _branch_records_abandon_snapshot "$snapshot_dir" "$_BRANCH_RECORDS_REASON_MANIFEST"; return 1; }
  _lib_capped chmod -R -- go-rwx "$snapshot_dir" >/dev/null 2>&1 || true
  _lib_capped mv -- "$manifest_tmp" "$snapshot_dir/manifest.json" >/dev/null 2>&1 \
    || { _branch_records_abandon_snapshot "$snapshot_dir" "$_BRANCH_RECORDS_REASON_MANIFEST"; return 1; }

  BRANCH_RECORDS_SNAPSHOT="$snapshot_dir"
  return 0
}

# branch_records_archive_ledger_file ACCOUNT_DIR FILE
# ACCOUNT_DIR is the BRANCH_RECORDS_ACCOUNT_DIR of a `ready` branch_records_status. FILE is one regular review-ledger file.
# The copy is named <FILE's stem>.<UTC stamp of FILE's mtime>.jsonl, so a repeat call on an unchanged FILE rewrites the same copy.
# Returns 0 with BRANCH_RECORDS_SNAPSHOT naming a copy that compared byte-equal to FILE.
# Returns 1 with BRANCH_RECORDS_REASON set for a failure that belongs to FILE.
# Returns 2 with BRANCH_RECORDS_REASON set for a failure every later file would meet: a stalled call or an uncreatable archive directory.
# Removes nothing under the archive, because a failed call could otherwise delete the copy a concurrent call just verified.
# shellcheck disable=SC2034 # BRANCH_RECORDS_REASON and BRANCH_RECORDS_SNAPSHOT are read by the sourcing scripts, not by this lib.
branch_records_archive_ledger_file() {
  local account_dir="${1-}" ledger_file="${2-}"
  BRANCH_RECORDS_SNAPSHOT=''
  BRANCH_RECORDS_REASON=''

  if [ -z "$account_dir" ] || [ -z "$ledger_file" ] || [ -L "$ledger_file" ] || [ ! -f "$ledger_file" ]; then
    BRANCH_RECORDS_REASON="$_BRANCH_RECORDS_REASON_LEDGER_COPY_FAILED"
    return 1
  fi

  local stamp
  stamp=$(date -u -r "$ledger_file" +%Y%m%dT%H%M%SZ 2>/dev/null) || stamp=''
  if [ -z "$stamp" ]; then
    BRANCH_RECORDS_REASON="$_BRANCH_RECORDS_REASON_LEDGER_COPY_FAILED"
    return 1
  fi

  local ledger_archive_dir="$account_dir/review-narrative-ledger" probe_status=0
  _lib_capped test -d "$ledger_archive_dir" >/dev/null 2>&1 || probe_status=$?
  if [ "$probe_status" -ne 0 ]; then
    if _lib_status_consistent_with_cap_kill "$probe_status"; then
      BRANCH_RECORDS_REASON="$_BRANCH_RECORDS_REASON_STALLED"
      return 2
    fi
    _branch_records_make_archive_dirs "$account_dir" "$ledger_archive_dir" || return 2
  fi

  local ledger_name="${ledger_file##*/}"
  local copy="$ledger_archive_dir/${ledger_name%.jsonl}.$stamp.jsonl" copy_status=0
  ( umask 077; _lib_capped cp -- "$ledger_file" "$copy" ) >/dev/null 2>&1 || copy_status=$?
  if [ "$copy_status" -ne 0 ]; then
    if _lib_status_consistent_with_cap_kill "$copy_status"; then
      BRANCH_RECORDS_REASON="$_BRANCH_RECORDS_REASON_STALLED"
      return 2
    fi
    BRANCH_RECORDS_REASON="$_BRANCH_RECORDS_REASON_LEDGER_COPY_FAILED"
    return 1
  fi

  local compare_status=0
  _lib_capped cmp -s -- "$ledger_file" "$copy" >/dev/null 2>&1 || compare_status=$?
  case "$compare_status" in
    0)
      BRANCH_RECORDS_SNAPSHOT="$copy"
      return 0
      ;;
    1)
      BRANCH_RECORDS_REASON="$_BRANCH_RECORDS_REASON_LEDGER_COPY_MISMATCH"
      return 1
      ;;
  esac
  if _lib_status_consistent_with_cap_kill "$compare_status"; then
    BRANCH_RECORDS_REASON="$_BRANCH_RECORDS_REASON_STALLED"
    return 2
  fi
  BRANCH_RECORDS_REASON="$_BRANCH_RECORDS_REASON_LEDGER_COPY_FAILED"
  return 1
}
