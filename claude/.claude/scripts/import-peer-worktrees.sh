#!/usr/bin/env bash
# import-peer-worktrees.sh — imports each clean worktree of a second clone of this repository (the peer) into the
# live checkout, with its origin upstream and agent-reviews/, and reports its other worktrees, unpushed branches and stashes.
# It neither carries nor reports local tags or notes, or ignored files other than agent-reviews/.
# docs/scripts.md owns its report, exit codes, and what a rerun cannot finish.
# Assumes standard clones, where git's first `worktree list` record on each side is the main checkout.
# Other layouts are unchecked.
# A bare peer's own record reports as `skipped <path>: detached HEAD`, so no run with one exits 0.
# A bare live checkout's import targets land in its git directory, which is unverified for this script.
#
# Usage, from any tree of the live checkout: ~/.claude/scripts/import-peer-worktrees.sh <peer>
#
# Trust: import only from a clone you trust.
# The status probe may run, as the operator, a clean or process filter that the peer's attributes select.
# That filter may write in the peer when the probe hashes a stat-dirty file.
# gitattributes(5) and git-config(1) document the filter at checkin only, so its run by a status probe is unverified.
# The live checkout's hooks run at the fetch and the add.
# The add runs any smudge or process filter the live config defines for the imported branch's attributes.
# Everything, hooks and filters included, runs under LC_ALL=C.

set -euo pipefail

SCRIPT_NAME="import-peer-worktrees.sh"

# die <token> <message> [exit status] — the only writer of the last stderr line.
die() {
  printf '%s: %s: %s\n' "$SCRIPT_NAME" "$1" "$2" >&2
  exit "${3:-1}"
}

if [ "$#" -ne 1 ] || [[ "$1" == -* ]]; then
  die usage "expected exactly one argument, not an option: import-peer-worktrees.sh <peer>" 2
fi

# git's list of repository-local variables holds GIT_CONFIG_PARAMETERS, which would override the pairs below.
LOCAL_ENV_VARS=$(git rev-parse --local-env-vars) || die no-git "'git rev-parse --local-env-vars' failed"
while IFS= read -r name; do
  [ -n "$name" ] || continue
  unset -v -- "$name"
done <<< "$LOCAL_ENV_VARS"
export GIT_OPTIONAL_LOCKS=0 GIT_CONFIG_COUNT=2 LC_ALL=C
export GIT_CONFIG_KEY_0=status.showUntrackedFiles GIT_CONFIG_VALUE_0=normal
export GIT_CONFIG_KEY_1=core.fsmonitor GIT_CONFIG_VALUE_1=false

LIB_HINT="Ask the user to run ./install.sh from the claude-config checkout."
# shellcheck source=../hooks/_lib.sh
. "$(dirname "$0")/../hooks/_lib.sh" || die no-lib "could not source hooks/_lib.sh. $LIB_HINT"
# shellcheck source=_worktree-lib.sh
. "$(dirname "$0")/_worktree-lib.sh" || die no-lib "could not source _worktree-lib.sh. $LIB_HINT"
# shellcheck source=_branch-records-lib.sh
. "$(dirname "$0")/_branch-records-lib.sh" || die no-lib "could not source _branch-records-lib.sh. $LIB_HINT"

# collect_or_die <token> <message> — refreshes the ALL_WT_* arrays; an empty list means the listing failed.
collect_or_die() {
  collect_all_worktrees
  [ "${#ALL_WT_PATHS[@]}" -ne 0 ] || die "$1" "$2"
}

# config_get <repo> <key> — sets CONFIG_VALUE, empty for an unset key; any other failure dies.
config_get() {
  local get_status=0
  CONFIG_VALUE=$(git -C "$1" config --get "$2") || get_status=$?
  [ "$get_status" -le 1 ] || die config-failed "reading $2 in $1 failed"
}

# live_contains <branch> <tip> — whether the live <branch> exists and <tip> is its ancestor.
# Each probe prints `fatal:` for an absent object or branch, an ordinary answer here.
live_contains() {
  git -C "$LIVE" cat-file -e "$2^{commit}" 2>/dev/null \
    && git -C "$LIVE" merge-base --is-ancestor "$2" "refs/heads/$1" 2>/dev/null
}

# peer_tip <branch> — sets PEER_TIP to the peer's commit for <branch>, returning 1 when the branch has none.
# rev-parse --verify --quiet exits 1 for a name that resolves to no commit, and 128 when git cannot read the repository.
peer_tip() {
  local tip_status=0
  PEER_TIP=$(git -C "$PEER" rev-parse --verify --quiet "refs/heads/$1^{commit}") || tip_status=$?
  [ "$tip_status" -le 1 ] || die peer-read-failed "the peer's branch '$1' cannot be read"
  return "$tip_status"
}

ITEMS=0
# report <0|1> <line> — prints one report line, counting it as an item when the first argument is 1.
report() {
  printf '%s\n' "$2"
  ITEMS=$((ITEMS + $1))
}

# upstream_note <branch> [held] — sets UPSTREAM_NOTE when the live branch has no remote and either:
#   - the peer's remote is set and is not origin
#   - for a held branch, the peer's remote is origin and its merge is set
# Only an import writes the origin pair.
# A branch.<b>.remote can hold a URL with credentials, so the note names only a remote the peer lists.
upstream_note() {
  local listed_remote
  UPSTREAM_NOTE=""
  config_get "$LIVE" "branch.$1.remote"
  [ -z "$CONFIG_VALUE" ] || return 0
  config_get "$PEER" "branch.$1.remote"
  case "$CONFIG_VALUE" in
    '') return 0 ;;
    origin)
      [ "${2-}" = held ] || return 0
      config_get "$PEER" "branch.$1.merge"
      [ -z "$CONFIG_VALUE" ] || UPSTREAM_NOTE="; upstream not carried (origin)"
      return 0 ;;
  esac
  UPSTREAM_NOTE="; upstream not carried"
  while IFS= read -r listed_remote; do
    [ "$listed_remote" != "$CONFIG_VALUE" ] || UPSTREAM_NOTE="; upstream not carried ($CONFIG_VALUE)"
  done <<< "$PEER_REMOTES"
}

# copy_agent_reviews <peer worktree> <target> — sets COPY_NOTE, empty when the peer worktree has no agent-reviews.
# The copy is staged under the live common directory and renamed into place, so a present agent-reviews is a verified copy.
# mv names the target worktree as its last operand, so an entry made at <target>/agent-reviews since the check cannot take the copy inside it.
# The target must be an existing directory, because mv renames onto a missing path instead of moving into it.
# A directory copy replaces an empty agent-reviews directory made there since the check.
copy_agent_reviews() {
  local source="$1/agent-reviews" target="$2" staging=""
  COPY_NOTE=""
  [ -e "$source" ] || [ -L "$source" ] || return 0
  COPY_NOTE="; agent-reviews not copied (not a plain directory)"
  _branch_records_tree_is_plain "$source" || return 0
  COPY_NOTE="; agent-reviews not copied (destination not created)"
  if [ ! -d "$target" ] || [ -e "$target/agent-reviews" ] || [ -L "$target/agent-reviews" ]; then
    return 0
  fi
  COPY_NOTE="; agent-reviews copied"
  # diff -r follows links, so the copy is scanned again before the comparison.
  if ! { staging=$(mktemp -d "$LIVE_COMMON/agent-reviews-import.XXXXXX") \
    && cp -RPp "$source" "$staging/agent-reviews" \
    && _branch_records_tree_is_plain "$staging/agent-reviews" \
    && diff -r "$source" "$staging/agent-reviews" >/dev/null \
    && mv "$staging/agent-reviews" "$target"; }; then
    COPY_NOTE="; agent-reviews not copied (copy failed)"
  fi
  # A failed removal leaves an inert directory that no rerun reads, so it ends nothing.
  [ -z "$staging" ] || rm -rf -- "$staging" || true
}

# report_held <peer path> <branch> <live index> — the held line for PEER_TIP, after the copy into a live worktree at the import path.
report_held() {
  local peer_path="$1" branch="$2" live_index="$3" clean_status=0 uncommitted=no lacks=yes notes="" counted=0
  local live_path="${ALL_WT_PATHS[$3]}" target="$LIVE/.claude/worktrees/$2"
  worktree_is_clean "$peer_path" || clean_status=$?
  case "$clean_status" in
    1) uncommitted=yes ;;
    2) uncommitted=unknown ;;
  esac
  live_contains "$branch" "$PEER_TIP" && lacks=no
  if [ "${ALL_WT_LOCK_REASONS[$live_index]}" = "$WORKTREE_ADD_LOCK_REASON" ]; then
    notes="; live worktree unfinished"
  elif [ "$(worktree_canon_path "$live_path")" = "$target" ] \
    && ! { [ -e "$target/agent-reviews" ] || [ -L "$target/agent-reviews" ]; }; then
    copy_agent_reviews "$peer_path" "$target"
    notes="$COPY_NOTE"
  fi
  upstream_note "$branch" held
  notes="$notes$UPSTREAM_NOTE"
  if [ "$uncommitted" != no ] || [ "$lacks" != no ] || { [ -n "$notes" ] && [ "$notes" != "; agent-reviews copied" ]; }; then
    counted=1
  fi
  report "$counted" "held $branch: $peer_path and $live_path; uncommitted changes: $uncommitted; commits the live branch lacks: $lacks$notes"
}

# import_record <peer path> <branch>
import_record() {
  local peer_path="$1" branch="$2" target="$LIVE/.claude/worktrees/$2" live_remote notes="" counted=0
  # --no-auto-maintenance: no background maintenance may outlive the run.
  if ! live_contains "$branch" "$PEER_TIP" && ! git -C "$LIVE" fetch --no-tags --no-recurse-submodules \
    --no-auto-maintenance --no-write-fetch-head "$PEER" "refs/heads/$branch:refs/heads/$branch" >&2; then
    report 1 "skipped $peer_path: fetch failed"; return 0
  fi
  config_get "$LIVE" "branch.$branch.remote"
  live_remote="$CONFIG_VALUE"
  config_get "$PEER" "branch.$branch.remote"
  if [ -z "$live_remote" ] && [ "$CONFIG_VALUE" = origin ]; then
    config_get "$PEER" "branch.$branch.merge"
    # The remote key is the one the check above reads, so it is written last.
    if [ -n "$CONFIG_VALUE" ] && ! { git -C "$LIVE" config "branch.$branch.merge" "$CONFIG_VALUE" \
      && git -C "$LIVE" config "branch.$branch.remote" origin; }; then
      report 1 "skipped $peer_path: upstream not written"; return 0
    fi
  fi
  if ! git -C "$LIVE" worktree add "$target" "$branch" >&2; then
    report 1 "skipped $peer_path: add failed"; return 0
  fi
  # A later peer record on the same branch then reads as held, not as a blocked target.
  collect_or_die list-failed "'git worktree list' failed in the live checkout"
  copy_agent_reviews "$peer_path" "$target"
  [ "$COPY_NOTE" = "; agent-reviews copied" ] || notes="$COPY_NOTE"
  upstream_note "$branch"
  notes="$notes$UPSTREAM_NOTE"
  [ -z "$notes" ] || counted=1
  report "$counted" "imported $branch: $peer_path -> $target$notes"
}

# classify_record <index> — applies the first matching rule to one peer record.
classify_record() {
  local peer_path="${PEER_PATHS[$1]}" branch="${PEER_BRANCHES[$1]}" canon live_index clean_status=0 verdict
  canon=$(worktree_canon_path "$peer_path")
  if [ -d "$peer_path" ] && [ "$canon" != "$PEER" ] && [[ "$canon" != "$PEER"/* ]]; then
    report 1 "outside $peer_path"
  fi
  if [ -n "${PEER_PRUNABLE_REASONS[$1]}" ]; then
    report 1 "skipped $peer_path: directory gone (${PEER_PRUNABLE_REASONS[$1]})"; return 0
  elif [ -z "$branch" ]; then
    report 1 "skipped $peer_path: detached HEAD"; return 0
  elif [ ! -d "$peer_path" ]; then
    report 1 "skipped $peer_path: directory missing"; return 0
  fi
  peer_tip "$branch" || { report 1 "skipped $peer_path: branch has no commit"; return 0; }
  for live_index in "${!ALL_WT_BRANCHES[@]}"; do
    if [ "${ALL_WT_BRANCHES[$live_index]}" = "$branch" ]; then
      report_held "$peer_path" "$branch" "$live_index"; return 0
    fi
  done
  worktree_is_clean "$peer_path" || clean_status=$?
  case "$clean_status" in
    1) report 1 "skipped $peer_path: uncommitted changes"; return 0 ;;
    2) report 1 "skipped $peer_path: $WORKTREE_PROBE_REASON"; return 0 ;;
  esac
  verdict=$(worktree_ensure_name_check "$branch")
  case "$verdict" in
    ok) ;;
    bad-name) report 1 "skipped $peer_path: branch name not usable"; return 0 ;;
    *) die name-check-failed "git could not run (${verdict#git-failed } is its exit status)" ;;
  esac
  [[ "$branch" != */*/* ]] || { report 1 "skipped $peer_path: branch name has more than one /"; return 0; }
  verdict=$(worktree_ensure_target_check "$LIVE" "$LIVE/.claude/worktrees/$branch")
  [ -z "$verdict" ] || { report 1 "skipped $peer_path: ${verdict#* }"; return 0; }
  import_record "$peer_path" "$branch"
}

collect_or_die no-repo "the working directory is outside any git repository, or 'git worktree list' failed"
LIVE=$(worktree_canon_path "${ALL_WT_PATHS[0]}")

# Refusals, before any write.
PEER_ARG=$(worktree_canon_path "$1")
if [[ "$PEER_ARG" != /* ]] || ! git -C "$PEER_ARG" rev-parse --show-toplevel >/dev/null; then
  die no-peer "$PEER_ARG is not a checkout git can read. If git reports dubious ownership above, import from a clone you own rather than adding a safe.directory exception"
fi
# --path-format=absolute prints each common dir absolute and canonical, so they compare as strings.
COMMON_DIR_ARGS=(rev-parse --path-format=absolute --git-common-dir)
LIVE_COMMON=$(git -C "$LIVE" "${COMMON_DIR_ARGS[@]}") || die no-repo "the live checkout's git directory cannot be read"
PEER_COMMON=$(git -C "$PEER_ARG" "${COMMON_DIR_ARGS[@]}") || die no-peer "the peer's git directory cannot be read"
[ "$PEER_COMMON" != "$LIVE_COMMON" ] || die same-repo "$PEER_ARG is a tree of the live checkout $LIVE"
STOWED_RECORD="${HOME-}/.claude-config-source"
if [ -n "${HOME-}" ] && [ -f "$STOWED_RECORD" ]; then
  STOWED_CHECKOUT=$(head -n 1 -- "$STOWED_RECORD") || die stowed-record "$STOWED_RECORD cannot be read"
  # A path holding no repository is an ordinary answer, so git's fatal: line is discarded.
  if [ -n "$STOWED_CHECKOUT" ] && STOWED_COMMON=$(git -C "$STOWED_CHECKOUT" "${COMMON_DIR_ARGS[@]}" 2>/dev/null) \
    && [ "$STOWED_COMMON" = "$PEER_COMMON" ]; then
    die stowed-peer "$STOWED_RECORD records $STOWED_CHECKOUT, the stowed checkout, and the peer is a tree of it. Run this script from a tree of that checkout with the other clone as the argument, or run ./install.sh from the checkout meant to stay live, which rewrites the file"
  fi
fi
# Neither parsed origin is printed, because the parse can keep a URL's password.
LIVE_ORIGIN=$(_lib_origin_owner_repo "$LIVE") \
  || die origin "the origin URL of the live checkout $LIVE is unset or does not parse as owner/repo"
PEER_ORIGIN=$(_lib_origin_owner_repo "$PEER_ARG") \
  || die origin "the origin URL of the peer $PEER_ARG is unset or does not parse as owner/repo"
if _lib_case_insensitive_ne "$LIVE_ORIGIN" "$PEER_ORIGIN"; then
  die origin "the live checkout $LIVE and the peer $PEER_ARG have different origins"
fi

CDPATH='' cd -- "$PEER_ARG" || die no-peer "cannot enter $PEER_ARG"
collect_or_die list-failed "'git worktree list' failed in the peer"
PEER=$(worktree_canon_path "${ALL_WT_PATHS[0]}")
PEER_PATHS=("${ALL_WT_PATHS[@]}")
PEER_BRANCHES=("${ALL_WT_BRANCHES[@]}")
PEER_PRUNABLE_REASONS=("${ALL_WT_PRUNABLE_REASONS[@]}")
PEER_REMOTES=$(git -C "$PEER" remote) || die peer-read-failed "listing the peer's remotes failed"
CDPATH='' cd -- "$LIVE" || die no-repo "cannot enter $LIVE"
collect_or_die list-failed "'git worktree list' failed in the live checkout"

for RECORD_INDEX in "${!PEER_PATHS[@]}"; do classify_record "$RECORD_INDEX"; done

# A command substitution, unlike a process substitution, lets a failing listing die.
PEER_BRANCH_LIST=$(git -C "$PEER" for-each-ref --format='%(objectname) %(refname:lstrip=2)' refs/heads) \
  || die peer-read-failed "listing the peer's branches failed"
while IFS= read -r ref_line; do
  [ -n "$ref_line" ] || continue
  live_contains "${ref_line#* }" "${ref_line%% *}" && continue
  UNPUSHED_COMMIT=$(git -C "$PEER" rev-list -n1 "${ref_line%% *}" --not --remotes) \
    || die peer-read-failed "checking the peer's branch '${ref_line#* }' against its remotes failed"
  [ -z "$UNPUSHED_COMMIT" ] || report 1 "unpushed ${ref_line#* }"
done <<< "$PEER_BRANCH_LIST"

STASH_COUNT=$(git -C "$PEER" stash list | wc -l) || die peer-read-failed "listing the peer's stashes failed"
STASH_COUNT=$((STASH_COUNT))
report "$((STASH_COUNT > 0))" "stashes $STASH_COUNT"

printf 'Import: complete, %s items\n' "$ITEMS"
[ "$ITEMS" -eq 0 ] || exit 1
