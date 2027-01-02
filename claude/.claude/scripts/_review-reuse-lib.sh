#!/usr/bin/env bash
# _review-reuse-lib.sh — how much of a branch needs review again after its base moved under a clean review.
#
# Sourced by pr-diff-against-base.sh; not executable on its own.
#
# Provides:
#   REVIEW_REUSE_OBJECT_ID_PATTERN — ERE for a full object id, SHA-1 or SHA-256
#   _review_reuse_added_work
#   _review_reuse_compare
#
# Both functions work on the repository at the cwd.
# docs/design-decisions/cumulative-review-survives-base-moves.md records the design and its limits.

REVIEW_REUSE_OBJECT_ID_PATTERN='^([0-9a-f]{40}|[0-9a-f]{64})$'

_review_reuse_unchecked() {
  printf 'git could not check: %s\n' "$1"
}

# _review_reuse_added_work BRANCH BASE_REF REVIEWED_COMMIT CURRENT_COMMIT
# Returns 0 and prints nothing when BRANCH's reflog since REVIEWED_COMMIT passes the check below.
# Returns 1 and prints why the whole diff needs review otherwise, a failed git call included.
# A sync with BASE_REF moves its merge-base with BRANCH and a commit or amend keeps it,
# so the files must match at both ends of every run of reflog entries that share one merge-base.
_review_reuse_added_work() {
  local branch="$1" base_ref="$2" reviewed_commit="$3" current_commit="$4"
  local reflog entry entry_commit entry_base entry_tree reviewed_index=-1 index
  local run_base="" run_newest_tree="" run_oldest_tree=""
  local -a entries=()

  if ! reflog=$(git rev-list -g --no-commit-header --format='%H %T' "refs/heads/$branch" -- 2>/dev/null); then
    _review_reuse_unchecked "the reflog listing failed"
    return 1
  fi
  mapfile -t entries <<< "$reflog"
  # A branch with no reflog lists nothing and exits 0, so this also catches that.
  if [[ ${entries[0]%% *} != "$current_commit" ]]; then
    _review_reuse_unchecked "the newest reflog entry of the branch is not the current commit"
    return 1
  fi
  for index in "${!entries[@]}"; do
    if [[ ${entries[index]%% *} == "$reviewed_commit" ]]; then
      reviewed_index=$index
      break
    fi
  done
  if ((reviewed_index < 0)); then
    printf "the branch's reflog does not hold the reviewed commit\n"
    return 1
  fi

  for entry in "${entries[@]:0:reviewed_index + 1}"; do
    entry_commit=${entry%% *}
    entry_tree=${entry#* }
    if ! entry_base=$(git merge-base "$base_ref" "$entry_commit" 2>/dev/null); then
      _review_reuse_unchecked "a reflog entry has no merge-base with the base"
      return 1
    fi
    if [[ $entry_base != "$run_base" ]]; then
      [[ $run_newest_tree == "$run_oldest_tree" ]] || break
      run_base=$entry_base
      run_newest_tree=$entry_tree
    fi
    run_oldest_tree=$entry_tree
  done
  if [[ $run_newest_tree != "$run_oldest_tree" ]]; then
    printf "the branch's files changed after the reviewed commit while the branch's merge-base with the current base stayed the same\n"
    return 1
  fi
}

# _review_reuse_pinned_git EMPTY_TREE GIT_ARG...
# Runs git with fixed attributes, diff context and merge settings, so local config cannot change those.
# `.git/info/attributes` is not covered, so a caller must rule it out.
# merge.default must be empty, because `text` runs a configured driver named `text`.
# 7000 is git's default merge.renameLimit when neither it nor diff.renameLimit is set (`git help config`).
_review_reuse_pinned_git() {
  local empty_tree="$1"
  shift
  GIT_ATTR_NOSYSTEM=1 GIT_DIFF_OPTS=-u3 git --attr-source="$empty_tree" \
    -c core.attributesFile=/dev/null -c merge.default= -c merge.renormalize=false \
    -c merge.renames=true -c merge.renameLimit=7000 -c merge.directoryRenames=conflict \
    -c merge.conflictStyle=merge "$@"
}

# _review_reuse_compare REVIEWED_BASE REVIEWED_COMMIT CURRENT_BASE CURRENT_COMMIT [DIFF_TREE_OPTION...]
# Re-applies REVIEWED_BASE..REVIEWED_COMMIT to CURRENT_BASE and compares the result with CURRENT_COMMIT.
# The first line printed is the verdict:
#   none        — the trees are equal
#   difference  — the re-apply hit only text conflicts; two diffs to CURRENT_COMMIT follow
#   any other   — why the whole diff needs review
# The first diff starts at the re-apply's tree, conflict markers included.
# The second starts at the same re-apply with every conflict resolved to CURRENT_BASE,
# because a line kept from inside a conflict is unchanged in the first.
_review_reuse_compare() {
  local reviewed_base="$1" reviewed_commit="$2" current_base="$3" current_commit="$4"
  shift 4
  local empty_tree merge_status merged_tree current_tree difference base_side_tree base_side_difference
  local -a fields=()

  if ! empty_tree=$(git hash-object -t tree /dev/null 2>/dev/null); then
    _review_reuse_unchecked "git hash-object failed"
    return 0
  fi
  # The exit status travels as the last NUL-delimited field.
  mapfile -d '' -t fields < <(
    merge_status=0
    _review_reuse_pinned_git "$empty_tree" merge-tree --write-tree -z --merge-base="$reviewed_base" \
      "$current_base" "$reviewed_commit" 2>/dev/null || merge_status=$?
    printf '%s\0' "$merge_status"
  )
  merge_status=${fields[-1]-}
  case "$merge_status" in
    0 | 1) ;;
    *)
      _review_reuse_unchecked "git merge-tree failed"
      return 0
      ;;
  esac
  unset 'fields[-1]'
  merged_tree=${fields[0]-}
  if [[ ! $merged_tree =~ $REVIEW_REUSE_OBJECT_ID_PATTERN ]]; then
    _review_reuse_unchecked "git merge-tree printed no tree id"
    return 0
  fi

  if [[ $merge_status == 0 ]]; then
    if ! current_tree=$(git rev-parse --verify -q "$current_commit^{tree}" 2>/dev/null); then
      _review_reuse_unchecked "the current commit's tree lookup failed"
    elif [[ $current_tree == "$merged_tree" ]]; then
      printf 'none\n'
    else
      printf 'the reviewed change re-applied to the current base differs from the branch\n'
    fi
    return 0
  fi

  # After the tree id come the conflicted file versions, an empty field, then the messages.
  local index=1 version_info mode path path_count conflict_type plain_text=1
  local -A path_modes=()
  while ((index < ${#fields[@]})) && [[ -n ${fields[index]} ]]; do
    version_info=${fields[index]}
    mode=${version_info%% *}
    # The key prefix keeps a file named `@` or `*` from reading as an array-wide subscript.
    path="path:${version_info#*$'\t'}"
    case "$mode" in
      100644 | 100755) ;;
      *) plain_text=0 ;;
    esac
    [[ ${path_modes["$path"]:-$mode} == "$mode" ]] || plain_text=0
    path_modes["$path"]=$mode
    index=$((index + 1))
  done
  if ((${#path_modes[@]} == 0)); then
    _review_reuse_unchecked "git merge-tree reported a conflict and named no conflicted path"
    return 0
  fi

  # Each message is a path count, that many paths, a stable type string and free text.
  index=$((index + 1))
  while ((index < ${#fields[@]})); do
    path_count=${fields[index]}
    # Checked before the arithmetic below, which would evaluate any other text as an expression.
    if [[ ! $path_count =~ ^[0-9]+$ ]]; then
      _review_reuse_unchecked "git merge-tree printed an unreadable message"
      return 0
    fi
    conflict_type=${fields[index + path_count + 1]-}
    case "$conflict_type" in
      "Auto-merging" | "CONFLICT (contents)") ;;
      *) plain_text=0 ;;
    esac
    index=$((index + path_count + 3))
  done
  if ((plain_text == 0)); then
    printf 're-applying the reviewed change hit a conflict that is not plain text\n'
    return 0
  fi

  # Every conflict left here is one in a file's text, which `-X ours` resolves, so a non-zero exit is a failure.
  if ! base_side_tree=$(_review_reuse_pinned_git "$empty_tree" merge-tree --write-tree -X ours \
    --merge-base="$reviewed_base" "$current_base" "$reviewed_commit" 2>/dev/null) ||
    [[ ! $base_side_tree =~ $REVIEW_REUSE_OBJECT_ID_PATTERN ]]; then
    _review_reuse_unchecked "git merge-tree -X ours gave no clean tree"
    return 0
  fi
  if ! difference=$(_review_reuse_pinned_git "$empty_tree" diff-tree "$@" "$merged_tree" "$current_commit" -- 2>/dev/null) ||
    ! base_side_difference=$(_review_reuse_pinned_git "$empty_tree" diff-tree "$@" "$base_side_tree" "$current_commit" -- 2>/dev/null); then
    _review_reuse_unchecked "git diff-tree failed"
    return 0
  fi
  printf 'difference\n%s\n%s\n%s\n' "$difference" \
    "Second comparison: from the same re-apply with every conflict resolved to the current base." \
    "$base_side_difference"
}
