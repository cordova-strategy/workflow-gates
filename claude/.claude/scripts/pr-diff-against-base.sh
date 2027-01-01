#!/usr/bin/env bash
# Prints the cumulative PR-vs-base diff /ready-for-review's step 3
# reviews to stdout: the git diff-tree patch from the merge-base of origin/<base-branch> and HEAD to HEAD.
# <base-branch> is the first of these that applies:
# - The stack base in `git config branch.<branch>.gh-merge-base`, when that key is set.
# - The base of the PR `gh pr view` returns for this branch, merged or closed included.
# - The default branch.
# With the key set, the script uses its value or exits 1 with a stderr line naming the cause.
# Each of these stops exits 1:
# - The value is unusable.
# - No merge-base resolves against origin/<value>.
# - An OPEN PR targets another base.
# - _lib_configured_stack_base returns a status other than 0 and 1, printing
#   its own line. A git read failure is one such stop, and it can fire with no key set.
# On the key path, a `gh pr view` that exits non-zero adds a clause to the
# `using branch.<b>.gh-merge-base` line saying no open-PR base was checked.
# The script never fetches.
# An empty diff exits 0 and prints a DIFF_EMPTY: line on stderr.
# The line reads `no staged changes` under --staged.
# The line reads `no changes against base` otherwise.
# Usage: pr-diff-against-base.sh [--staged] [--record] [--diff-file]
# --staged prints `git diff --cached` instead of the merge-base diff,
# skipping the gh pr view/merge-base resolution entirely.
# --staged cannot combine with --record: the cumulative-review subject
# must be the cumulative diff.
# Combined with --diff-file, --staged writes to its own
# <config-dir>/code-review-diff-markers/<repo-hash>.<session-id>, distinct
# from --diff-file's default directory below.
# --record additionally records the diff as the subject
# `~/.claude/scripts/marker.sh write cumulative-review` later reads, at
# <config-dir>/cumulative-review-subject-markers/<repo-hash>.<session-id> --
# see docs/design-decisions.md §44 and §50.
# --record also keeps one record of the pass per branch and checkout, at
# <config-dir>/cumulative-review-subject-markers/<repo-hash>.<branch-hash>.
# --diff-file additionally writes the diff to
# <config-dir>/cumulative-review-diff-markers/<repo-hash>.<session-id> and
# announces the path on stderr as `DIFF_FILE: <path>`, for a reviewer with
# no Bash to Read directly. See docs/scripts.md for the current caller
# list. Both flags may be combined.
# With both, a non-empty diff also prints a `review scope:` line and then
# `REVIEW_FILE: <path>` or `REVIEW_FILE: none`, naming what still needs review.
# The path is the DIFF_FILE: one, or <repo-hash>.<session-id>.difference beside it.
# `marker.sh deactivate ready-for-review` removes the subject and the diff file.
# It leaves the branch record and the difference file.
set -euo pipefail

# shellcheck source=../hooks/_lib.sh
. "$(dirname "$0")/../hooks/_lib.sh"

STAGED=0
RECORD=0
WRITE_DIFF_FILE=0
TMP_FILE=""
DIFF_TMP=""
DIFFERENCE_TMP=""
RECORD_TMP=""
while [ "$#" -gt 0 ]; do
  case "$1" in
    --staged)
      STAGED=1
      shift
      ;;
    --record)
      RECORD=1
      shift
      ;;
    --diff-file)
      WRITE_DIFF_FILE=1
      shift
      ;;
    *)
      printf 'pr-diff-against-base.sh: unknown argument %s (supports --staged, --record, --diff-file)\n' "$1" >&2
      exit 2
      ;;
  esac
done

if [ "$STAGED" -eq 1 ] && [ "$RECORD" -eq 1 ]; then
  printf 'pr-diff-against-base.sh: --staged cannot be combined with --record (the cumulative-review subject must be the cumulative diff)\n' >&2
  exit 2
fi

# Stays empty under --staged and on a detached HEAD.
BRANCH=""
if [ "$STAGED" -eq 1 ]; then
  DIFF_MARKER_DIR_NAME="code-review-diff-markers"
  if ! DIFF_TEXT=$(_lib_capped git diff --cached 2>/dev/null); then
    printf 'pr-diff-against-base.sh: --staged could not compute the staged diff\n' >&2
    exit 1
  fi
  if [ -z "$DIFF_TEXT" ]; then
    printf 'DIFF_EMPTY: no staged changes\n' >&2
    exit 0
  fi
else
  DIFF_MARKER_DIR_NAME="cumulative-review-diff-markers"
  # Empty STACK_BRANCH marks the no-key path, whose base order the header states.
  STACK_BRANCH=""
  STACK_STATUS=0
  STACK_BASE_INFO=$(_lib_configured_stack_base "pr-diff-against-base.sh" "$PWD") || STACK_STATUS=$?
  if [ "$STACK_STATUS" -eq 0 ]; then
    STACK_BRANCH="${STACK_BASE_INFO%% *}"
    BASE_REF="${STACK_BASE_INFO#* }"
    # A merged or closed PR's base is ignored.
    # Only an OPEN PR can disagree.
    # A gh failure or a reply that is not two lines reads as no open PR.
    # Only a gh failure sets GH_PR_VIEW_FAILED, which the `using` line reports.
    PR_BASE=""
    GH_PR_VIEW_FAILED=0
    if PR_REPLY=$(gh pr view --json state,baseRefName --jq '.state, .baseRefName' 2>/dev/null); then
      PR_BASE=$(_lib_open_pr_base "$PR_REPLY") || PR_BASE=""
    else
      GH_PR_VIEW_FAILED=1
    fi
    if [ -n "$PR_BASE" ] && [ "$PR_BASE" != "$BASE_REF" ]; then
      # %q-quoted because a valid branch name can still hold shell metacharacters,
      # and this text offers a command to copy.
      printf -v PR_BASE_QUOTED '%q' "$PR_BASE"
      printf -v BASE_REF_QUOTED '%q' "$BASE_REF"
      _lib_print_unusable_stack_base "pr-diff-against-base.sh" "$STACK_BRANCH" "$BASE_REF" \
        "the open PR for this branch targets $PR_BASE_QUOTED, not $BASE_REF_QUOTED (to retarget the PR to the key's value instead, the engineer can run: gh pr edit --base $BASE_REF_QUOTED)"
      exit 1
    fi
  elif [ "$STACK_STATUS" -ne 1 ]; then
    # Status 2 is the helper's stop with its line already printed. This
    # script's own exit 2 means a usage error, so every stop exits 1.
    exit 1
  elif ! BASE_REF=$(gh pr view --json baseRefName --jq .baseRefName 2>/dev/null); then
    # gh exits nonzero for "no PR open yet" and for auth/network failure alike.
    if ! BASE_REF=$(_lib_default_branch_or_guess "$PWD"); then
      printf 'pr-diff-against-base.sh: gh pr view failed and no default branch resolved from origin\n' >&2
      exit 1
    fi
    printf 'pr-diff-against-base.sh: gh pr view failed; defaulting base to %s\n' "$BASE_REF" >&2
  fi

  if HEAD_REF=$(git symbolic-ref -q HEAD 2>/dev/null); then
    BRANCH="${HEAD_REF#refs/heads/}"
  fi
  # One commit id serves the merge-base, the diff and the record, so a commit made during the run cannot split them.
  if ! HEAD_COMMIT=$(git rev-parse --verify -q 'HEAD^{commit}' 2>/dev/null) ||
    ! MERGE_BASE=$(git merge-base "refs/remotes/origin/$BASE_REF" "$HEAD_COMMIT" 2>/dev/null); then
    if [ -n "$STACK_BRANCH" ]; then
      _lib_print_unusable_stack_base "pr-diff-against-base.sh" "$STACK_BRANCH" "$BASE_REF" \
        "no merge-base with origin/$BASE_REF (if it was never fetched, run ~/.claude/scripts/branch-divergence-status.sh, which fetches it, before changing the key; otherwise the histories are unrelated)"
    else
      printf 'pr-diff-against-base.sh: could not resolve merge-base against origin/%s\n' "$BASE_REF" >&2
    fi
    exit 1
  fi
  # After the merge-base resolves, so a merge-base stop prints one line.
  if [ -n "$STACK_BRANCH" ]; then
    GH_FAILED_CLAUSE=""
    if [ "$GH_PR_VIEW_FAILED" -eq 1 ]; then
      GH_FAILED_CLAUSE="; gh pr view failed or found no PR, so no open-PR base was checked"
    fi
    printf 'pr-diff-against-base.sh: using branch.%s.gh-merge-base = %s as the base%s\n' "$STACK_BRANCH" "$BASE_REF" "$GH_FAILED_CLAUSE" >&2
  fi

  # The cumulative arm uses plumbing `git diff-tree`, so porcelain-only diff config
  # (e.g. diff.relative, diff.submodule, diff.context) does not change the hashed text.
  # Observed on git 2.56.0, and pinned by the tests in test_pr_diff_against_base.py.
  # See docs/design-decisions/cumulative-review-marker-keyed-on-normalized-diff.md for the residual inputs.
  # GIT_DIFF_OPTS=-u3 fixes the context width at git's default of 3 lines: plumbing still reads GIT_DIFF_OPTS,
  # so only setting the variable itself pins it.
  # --ignore-submodules=none keeps a .gitmodules `ignore` setting from dropping a gitlink change.
  # --no-color and --no-ext-diff are defense in depth: plumbing emits neither color nor external-diff output.
  # The trailing `--` ends revision parsing, so git skips its revision-versus-filename ambiguity check.
  # Without it, a file named `HEAD` in the cwd makes git exit 128 ("ambiguous argument").
  CUMULATIVE_DIFF_TREE_OPTIONS=(-r -p -M --no-color --no-ext-diff --ignore-submodules=none)
  if ! DIFF_TEXT=$(GIT_DIFF_OPTS=-u3 git diff-tree "${CUMULATIVE_DIFF_TREE_OPTIONS[@]}" "$MERGE_BASE" "$HEAD_COMMIT" -- 2>/dev/null); then
    printf 'pr-diff-against-base.sh: could not compute the diff against %s\n' "$MERGE_BASE" >&2
    exit 1
  fi
fi

# Command substitution strips trailing newlines; the printf below restores exactly one.
# Stdout matches git's own output apart from trailing newlines and NUL bytes, which command substitution drops.
printf '%s\n' "$DIFF_TEXT"

# The lone newline above is stdout for an empty diff, so callers key on this stderr line instead.
# The --staged arm prints its own DIFF_EMPTY: line and exits earlier, so only the cumulative arm reaches here empty.
if [ -z "$DIFF_TEXT" ]; then
  printf 'DIFF_EMPTY: no changes against base\n' >&2
fi

# Everything below writes optional artifacts (--record, --diff-file). All of it
# runs after the diff has already reached stdout, so a
# CONFIG_DIR/REPO_HASH/mkdir failure here never costs the caller the diff it
# asked for, and never changes this script's exit code -- only stderr
# reports it.

# Single combined EXIT trap for every block below: a second `trap ... EXIT`
# call would silently overwrite this one, per
# claude/.claude/rules/shell-script-conventions.md.
# shellcheck disable=SC2329 # invoked indirectly via the trap registered below, which shellcheck's static analysis doesn't follow.
_cleanup_diff_temp_files() {
  # Captures and restores $? explicitly: under `set -e`, an EXIT trap whose
  # last command is a false `[ -n ... ]` test would otherwise overwrite the
  # script's real exit code with that test's own failure status.
  local exit_code=$?
  [ -n "$TMP_FILE" ] && rm -f "$TMP_FILE"
  [ -n "$DIFF_TMP" ] && rm -f "$DIFF_TMP"
  [ -n "$DIFFERENCE_TMP" ] && rm -f "$DIFFERENCE_TMP"
  [ -n "$RECORD_TMP" ] && rm -f "$RECORD_TMP"
  return "$exit_code"
}
trap _cleanup_diff_temp_files EXIT

# Path of this branch's record. Reads CONFIG_DIR, REPO_HASH and BRANCH.
_branch_record_path() {
  local branch_hash
  branch_hash=$(_lib_hash_diff_text "$BRANCH") || return 1
  printf '%s' "$CONFIG_DIR/cumulative-review-subject-markers/$REPO_HASH.$branch_hash"
}

# Sets REVIEW_SCOPE to `none`, `difference` or why the whole diff needs review.
# Sets REVIEWED_COMMIT once the record is usable, and DIFFERENCE_TEXT for `difference`.
# The record is usable when one of this checkout's clean-review markers holds its value.
_decide_review_scope() {
  local record_path attributes_path added_work_reason comparison line
  local -a record_lines=()
  if [ -z "$BRANCH" ]; then
    REVIEW_SCOPE="HEAD is detached"
    return
  fi
  # shellcheck source=_review-reuse-lib.sh
  if ! . "$(dirname "$0")/_review-reuse-lib.sh" 2>/dev/null; then
    REVIEW_SCOPE="_review-reuse-lib.sh could not be sourced (claude-config's ./install.sh links it)"
    return
  fi
  if ! record_path=$(_branch_record_path) || [ ! -f "$record_path" ]; then
    REVIEW_SCOPE="this branch has no record of an earlier review pass"
    return
  fi
  if ! mapfile -t record_lines 2>/dev/null < "$record_path" || [ "${#record_lines[@]}" -ne 3 ]; then
    REVIEW_SCOPE="the branch's record is not three object ids"
    return
  fi
  for line in "${record_lines[@]}"; do
    if [[ ! $line =~ $REVIEW_REUSE_OBJECT_ID_PATTERN ]]; then
      REVIEW_SCOPE="the branch's record is not three object ids"
      return
    fi
  done
  if ! _lib_marker_value_present "$CONFIG_DIR/cumulative-review-markers" "${record_lines[0]}" "$REPO_HASH."; then
    REVIEW_SCOPE="no cumulative-review marker of this checkout holds the last pass's diff"
    return
  fi
  REVIEWED_COMMIT="${record_lines[1]}"
  if ! attributes_path=$(git rev-parse --git-path info/attributes 2>/dev/null); then
    REVIEW_SCOPE="git could not check: the info/attributes path lookup failed"
    return
  fi
  if [ -s "$attributes_path" ]; then
    REVIEW_SCOPE="the repository's info/attributes file is not empty"
    return
  fi
  if ! added_work_reason=$(_review_reuse_added_work "$BRANCH" "refs/remotes/origin/$BASE_REF" "$REVIEWED_COMMIT" "$HEAD_COMMIT"); then
    REVIEW_SCOPE="${added_work_reason:-git could not check for added work}"
    return
  fi
  comparison=$(_review_reuse_compare "${record_lines[2]}" "$REVIEWED_COMMIT" "$MERGE_BASE" "$HEAD_COMMIT" "${CUMULATIVE_DIFF_TREE_OPTIONS[@]}") || comparison=""
  REVIEW_SCOPE="${comparison%%$'\n'*}"
  REVIEW_SCOPE="${REVIEW_SCOPE:-git could not compare the branch with the reviewed change}"
  if [ "$REVIEW_SCOPE" = difference ]; then
    DIFFERENCE_TEXT="${comparison#difference}"
    DIFFERENCE_TEXT="${DIFFERENCE_TEXT#$'\n'}"
  fi
}

# Writes DIFFERENCE_TEXT to DIFFERENCE_PATH under a line-by-line reading guide.
_write_difference_file() {
  DIFFERENCE_PATH="$DIFF_DIR/$REPO_HASH.$SESSION_ID.difference"
  DIFFERENCE_TMP=$(mktemp "$DIFF_DIR/.$REPO_HASH.$SESSION_ID.difference.XXXXXX" 2>/dev/null) || return 1
  {
    printf '%s\n' \
      "How this branch differs from the change the last clean review pass covered, re-applied to the current base." \
      'A line starting with "-" is in the current base or the reviewed change, and not in the branch.' \
      'Conflict markers show where those two conflicted: the "<<<<<<<" section is the current base, the ">>>>>>>" section the reviewed change.' \
      'A line starting with "+" is in the branch and not in the re-applied change.' \
      "" \
      "$DIFFERENCE_TEXT"
  } > "$DIFFERENCE_TMP" || return 1
  mv "$DIFFERENCE_TMP" "$DIFFERENCE_PATH" || return 1
  DIFFERENCE_TMP=""
}

# Replaces this branch's record with the pass this run hands out.
# The old record goes first, so a failed write leaves none for a later run to trust.
_replace_branch_record() {
  local record_path record_value
  if ! record_path=$(_branch_record_path); then
    printf 'pr-diff-against-base.sh: --record could not compute the branch hash; branch record not updated.\n' >&2
    return
  fi
  rm -f "$record_path" 2>/dev/null ||
    printf 'pr-diff-against-base.sh: --record could not remove the old branch record at %s\n' "$record_path" >&2
  if ! record_value=$(_lib_cumulative_review_value "$DIFF_TEXT"); then
    printf 'pr-diff-against-base.sh: --record could not hash the diff; branch record not written.\n' >&2
    return
  fi
  # A marker that already holds this value may come from a review of another commit, which this record would vouch for.
  if _lib_marker_value_present "$CONFIG_DIR/cumulative-review-markers" "$record_value" "$REPO_HASH."; then
    return
  fi
  if mkdir -p "${record_path%/*}" 2>/dev/null &&
    RECORD_TMP=$(mktemp "${record_path%/*}/.${record_path##*/}.XXXXXX" 2>/dev/null) &&
    printf '%s\n' "$record_value" "$HEAD_COMMIT" "$MERGE_BASE" > "$RECORD_TMP" &&
    mv "$RECORD_TMP" "$record_path"; then
    RECORD_TMP=""
  else
    printf 'pr-diff-against-base.sh: --record could not write the branch record at %s\n' "$record_path" >&2
  fi
}

if [ "$RECORD" -eq 1 ]; then
  if REPO_ROOT=$(_lib_repo_root) && CONFIG_DIR=$(_lib_config_dir) && SESSION_ID=$(_lib_resolve_session_id); then
    if REPO_HASH=$(_marker_lib_repo_hash "$REPO_ROOT"); then
      SUBJECT_DIR="$CONFIG_DIR/cumulative-review-subject-markers"
      # Session-id-suffixed, matching every completion marker kind's own
      # <repo-hash>.<session-id> keying, so two sessions recording in the same
      # worktree don't overwrite or consume each other's subject.
      SUBJECT_NAME="$REPO_HASH.$SESSION_ID"
      if mkdir -p "$SUBJECT_DIR" 2>/dev/null; then
        if TMP_FILE=$(mktemp "$SUBJECT_DIR/.$SUBJECT_NAME.XXXXXX" 2>/dev/null); then
          # No trailing newline here (unlike the stdout printf above): marker.sh
          # judges emptiness on this file's canonicalized $(cat ...) text, which
          # strips trailing newlines the same way regardless of what's written.
          if printf '%s' "$DIFF_TEXT" > "$TMP_FILE" && mv "$TMP_FILE" "$SUBJECT_DIR/$SUBJECT_NAME"; then
            TMP_FILE=""
          else
            printf 'pr-diff-against-base.sh: --record could not write the subject file; subject not recorded.\n' >&2
          fi
        else
          printf 'pr-diff-against-base.sh: --record could not create a temp file in %s; subject not recorded.\n' "$SUBJECT_DIR" >&2
        fi
      else
        printf 'pr-diff-against-base.sh: --record could not create %s; subject not recorded.\n' "$SUBJECT_DIR" >&2
      fi
    else
      printf 'pr-diff-against-base.sh: --record could not compute the repo hash; subject not recorded.\n' >&2
    fi
  else
    printf 'pr-diff-against-base.sh: --record could not resolve the repo root, config directory, or session id; subject not recorded.\n' >&2
  fi
fi

DIFF_FILE_PATH=""
if [ "$WRITE_DIFF_FILE" -eq 1 ]; then
  if REPO_ROOT=$(_lib_repo_root) && CONFIG_DIR=$(_lib_config_dir) && SESSION_ID=$(_lib_resolve_session_id); then
    if REPO_HASH=$(_marker_lib_repo_hash "$REPO_ROOT"); then
      DIFF_DIR="$CONFIG_DIR/$DIFF_MARKER_DIR_NAME"
      DIFF_NAME="$REPO_HASH.$SESSION_ID"
      if mkdir -p "$DIFF_DIR" 2>/dev/null; then
        if DIFF_TMP=$(mktemp "$DIFF_DIR/.$DIFF_NAME.XXXXXX" 2>/dev/null); then
          # Unlike --record's subject, this file keeps stdout's trailing
          # newline: it has no hashing consumer to disagree with.
          # mktemp+mv is atomic for one writer at a time per session; a
          # concurrent --diff-file call within the same session is unsupported,
          # since ready-for-review step 4 calls this once per gate pass.
          if printf '%s\n' "$DIFF_TEXT" > "$DIFF_TMP" && mv "$DIFF_TMP" "$DIFF_DIR/$DIFF_NAME"; then
            DIFF_TMP=""
            DIFF_FILE_PATH="$DIFF_DIR/$DIFF_NAME"
            # Printed only after the mv succeeds, so the line's presence is
            # proof the file exists.
            printf 'DIFF_FILE: %s\n' "$DIFF_FILE_PATH" >&2
          else
            printf 'pr-diff-against-base.sh: --diff-file could not write the diff file; diff file not written.\n' >&2
          fi
        else
          printf 'pr-diff-against-base.sh: --diff-file could not create a temp file in %s; diff file not written.\n' "$DIFF_DIR" >&2
        fi
      else
        printf 'pr-diff-against-base.sh: --diff-file could not create %s; diff file not written.\n' "$DIFF_DIR" >&2
      fi
    else
      printf 'pr-diff-against-base.sh: --diff-file could not compute the repo hash; diff file not written.\n' >&2
    fi
  else
    printf 'pr-diff-against-base.sh: --diff-file could not resolve the repo root, config directory, or session id; diff file not written.\n' >&2
  fi
fi

# Only --record with --diff-file asks what still needs review.
# A non-empty DIFF_FILE_PATH means the --diff-file block resolved CONFIG_DIR, REPO_HASH, SESSION_ID and DIFF_DIR.
REVIEW_SCOPE=""
REVIEWED_COMMIT=""
if [ "$RECORD" -eq 1 ] && [ -n "$DIFF_FILE_PATH" ] && [ -n "$DIFF_TEXT" ]; then
  _decide_review_scope
  if [ "$REVIEW_SCOPE" = difference ] && ! _write_difference_file; then
    REVIEW_SCOPE="the difference file could not be written"
  fi
  case "$REVIEW_SCOPE" in
    none)
      REVIEW_FILE="none"
      SCOPE_LINE="none, the branch is the change reviewed at $REVIEWED_COMMIT re-applied to the current base"
      ;;
    difference)
      REVIEW_FILE="$DIFFERENCE_PATH"
      SCOPE_LINE="only the difference from the change reviewed at $REVIEWED_COMMIT re-applied to the current base"
      ;;
    *)
      REVIEW_FILE="$DIFF_FILE_PATH"
      SCOPE_LINE="the whole diff, because $REVIEW_SCOPE"
      ;;
  esac
  printf 'pr-diff-against-base.sh: review scope: %s\n' "$SCOPE_LINE" >&2
  printf 'REVIEW_FILE: %s\n' "$REVIEW_FILE" >&2
fi

# Last, so the decision above reads the earlier pass's record.
# After `none` the earlier record stays, because no review is handed out.
# A resolution failure here is silent, because the --record block above already reported it.
if [ "$RECORD" -eq 1 ] && [ -n "$DIFF_TEXT" ] && [ -n "$BRANCH" ] && [ "$REVIEW_SCOPE" != none ]; then
  if REPO_ROOT=$(_lib_repo_root) && CONFIG_DIR=$(_lib_config_dir) && SESSION_ID=$(_lib_resolve_session_id) &&
    REPO_HASH=$(_marker_lib_repo_hash "$REPO_ROOT"); then
    _replace_branch_record
  fi
fi

exit 0
