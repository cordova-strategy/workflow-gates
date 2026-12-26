#!/usr/bin/env bash
# Reports the current branch's divergence from its base in plain text to stdout -- always,
# even when fully in sync. The base is the first of these that applies:
# - origin/<stack base>, when `git config branch.<branch>.gh-merge-base` is set.
# - The base of an open PR for this branch, when no key is set and that base differs from the default branch.
# - origin/<default branch>.
# Shares default-branch resolution, behind-count and the `git merge-tree --write-tree` trial merge with check-branch-divergence.sh's SessionStart hook.
# Both bound their fetch, each with its own cap.
# That hook never reads the key, never reads a PR's base, and fetches and measures through `origin/<default branch>`.
# git-feature-branch-sync/SKILL.md's "Detecting divergence" section holds the canonical recipe.
#
# The gh read:
# - With a key set, the script makes no gh call.
# - With no key set, it makes at most one `gh pr view` call, capped at 10 seconds plus up to 2 seconds of kill grace.
# - It writes no key and no config.
# The fetch writes `refs/remotes/origin/<base>` and FETCH_HEAD.
#
# Name checks:
# - A PR base passes _lib_stack_base_name_shape before it is fetched or printed.
#   That shared check, not prose, keeps remote text out of the commands the agent composes from a printed key or PR base.
#   It rejects a leading `-`, a character outside [A-Za-z0-9._/-], an `origin/` prefix and `HEAD`.
# - The default branch name comes from origin/HEAD unchecked.
#   A name that fails the shape check is printed raw on stdout, and as a fixed placeholder in this script's stderr lines.
#
# With no key set, the default branch is measured in these cases:
# - A merged or closed PR, or a reply the script cannot parse: no notice.
# - A failed or timed-out `gh`, or no PR: one stderr line.
# - A PR base the shape check rejects: one stderr line that does not echo the base.
#
# Stdout starts with `Default branch: <name>` for the default branch and `Base branch: <name>`
# for a stack base or an open PR's other base.
#
# Exit 0: report printed, regardless of divergence state -- divergence is reported in the
# text, never signaled via exit code.
# Exit 1 is a genuine failure, a different class than "divergence exists." Each of these exits 1:
# - The working directory is not inside a git repository.
# - The base could not be resolved.
# - Neither `timeout` nor `gtimeout` is available to bound the fetch.
# - The bounded fetch failed, or left no ref that resolves to a commit.
#   - The stop line names which: a status consistent with a kill at the cap, git's own exit status, or the unresolved ref.
#   - It also gives the `git fetch` to run by hand.
#     For a default branch whose name fails the shape check, that is `git fetch origin`, which names no branch.
#   - A stack base gets the key-fix line only when git's non-zero status is not consistent with a cap kill.
#     That line also gives the `git ls-remote` that tells a base missing from origin apart from any other failure.
# - _lib_configured_stack_base returned a status other than 0 and 1, printing its own line.
#   An unusable stack base is one such stop.
#   A git read failure is another, and it can fire with no key set.
# - The trial merge could not complete (_lib_trial_merge_verdict returned non-zero).

set -euo pipefail

# shellcheck source=../hooks/_lib.sh
. "$(dirname "$0")/../hooks/_lib.sh"

SCRIPT_NAME="branch-divergence-status.sh"

if ! git rev-parse --git-dir >/dev/null 2>&1; then
  echo "$SCRIPT_NAME: not inside a git repository" >&2
  exit 1
fi

# The origin/HEAD pointer only, with no conventional-name fallback: a guessed
# name here would select the branch this fetches and reports divergence
# against. A dangling origin/HEAD whose target is still live on the remote
# is not recovered here either — this script fails outright rather than
# self-healing via its own fetch below, the same tradeoff
# check-branch-divergence.sh's header documents for its hook call site. This
# is the higher-stakes of the two call sites, since it backs
# /ready-for-review and /respond-pr's precheck.
#
# With a stack base configured, the default branch is not consulted at all.
# Empty STACK_BRANCH marks the no-key path.
STACK_BRANCH=""
STACK_STATUS=0
BASE_LABEL="Default branch"
PR_BASE_IN_USE=0
STACK_BASE_INFO=$(_lib_configured_stack_base "$SCRIPT_NAME" "$PWD") || STACK_STATUS=$?
if [[ "$STACK_STATUS" -eq 0 ]]; then
  STACK_BRANCH="${STACK_BASE_INFO%% *}"
  BASE_BRANCH="${STACK_BASE_INFO#* }"
  BASE_LABEL="Base branch"
elif [[ "$STACK_STATUS" -ne 1 ]]; then
  # Status 2 is the helper's stop, with its line already printed.
  exit 1
elif ! BASE_BRANCH=$(_lib_default_branch_from_origin_head "$PWD"); then
  echo "$SCRIPT_NAME: could not resolve origin/HEAD -- no 'origin' remote, or its default branch is unset (try 'git remote set-head origin -a')" >&2
  exit 1
fi

# An unchecked default branch name is remote text, so stderr lines name the base through this.
BASE_FOR_STDERR="$BASE_BRANCH"
if ! _lib_stack_base_name_shape "$BASE_BRANCH"; then
  BASE_FOR_STDERR="<default branch name withheld>"
fi

# This guard must stay before the gh read: _lib_capped_for runs gh uncapped when neither binary exists, and the read's 2>/dev/null discards its note.
if ! _lib_resolve_timeout_binary; then
  echo "$SCRIPT_NAME: neither 'timeout' nor 'gtimeout' is available to bound the fetch" >&2
  exit 1
fi

# The call has no -R, so a fork origin whose PR targets an upstream branch reads that base from the upstream repository.
# pr-diff-against-base.sh reads the PR the same way.
# 10 seconds is the cap review-pr-acquire.sh, review-pr-checkout.sh, review-pr-diff.sh and review-pr-post.sh each set for their own `gh pr view` calls.
# Its vendor-grounded source is the GitHub documentation on the 10-second GraphQL request termination, which _review-pr-lib.sh cites above REVIEW_PR_STACK_LOOKUP_TIMEOUT_SECONDS.
GH_PR_VIEW_TIMEOUT_SECONDS=10
if [[ -z "$STACK_BRANCH" ]]; then
  PR_BASE=""
  if PR_REPLY=$(_lib_gh "$GH_PR_VIEW_TIMEOUT_SECONDS" pr view --json state,baseRefName --jq '.state, .baseRefName' 2>/dev/null); then
    PR_BASE=$(_lib_open_pr_base "$PR_REPLY") || PR_BASE=""
  else
    echo "$SCRIPT_NAME: gh pr view failed or found no PR; will measure against origin/$BASE_FOR_STDERR" >&2
  fi
  # The comparison is byte-exact.
  # On a case-insensitive filesystem, a PR base differing from the default branch only by case would fetch into a colliding remote-tracking ref.
  # That needs a retarget to a case-variant branch that exists on origin, and no check guards it.
  #
  # A base named like `head` passes the shape check, which rejects only the exact name HEAD.
  # On a case-insensitive filesystem, its fetch destination could then resolve to the origin/HEAD symref.
  if [[ -n "$PR_BASE" && "$PR_BASE" != "$BASE_BRANCH" ]]; then
    PR_BASE_SHAPE_STATUS=0
    # A base git rejects as a ref name (for example `a..b` or `x.lock`) passes this check and fails the fetch below with exit 1.
    # GitHub cannot hold such names.
    _lib_stack_base_name_shape "$PR_BASE" || PR_BASE_SHAPE_STATUS=$?
    if [[ "$PR_BASE_SHAPE_STATUS" -eq 0 ]]; then
      BASE_BRANCH="$PR_BASE"
      BASE_FOR_STDERR="$PR_BASE"
      BASE_LABEL="Base branch"
      PR_BASE_IN_USE=1
    else
      # The notice does not echo the base, because the base is remote text.
      echo "$SCRIPT_NAME: the open PR's base is not a usable branch name (it starts with '-', is HEAD, starts with 'origin/', or holds a character outside A-Z, a-z, 0-9, '.', '_', '/' and '-'); will measure against origin/$BASE_FOR_STDERR" >&2
    fi
  fi
fi

# A git fetch is a network transfer. No protocol or vendor limit backs the value.
# It stays under the Bash tool's 120000 ms default timeout (claude-skills/skills/review-pr/REFERENCES.md).
# check-branch-divergence.sh's cap is shorter and independent: that hook runs at session start and falls back to the cached ref, while this script stops its caller.
GIT_FETCH_TIMEOUT_SECONDS=30

# GIT_TERMINAL_PROMPT=0 suppresses git's own terminal prompt, and the empty SSH_ASKPASS and GIT_ASKPASS give git and ssh no askpass program.
# They do not stop ssh from asking for a passphrase on a terminal, or a credential helper from opening its own dialog; the cap limits how long this script waits on those.
# The named destination keeps a narrowed remote.origin.fetch from leaving the
# ref missing or stale, and the leading + lets a force-pushed base update.
FETCH_STATUS=0
GIT_TERMINAL_PROMPT=0 SSH_ASKPASS='' GIT_ASKPASS='' \
  _lib_capped_for "$GIT_FETCH_TIMEOUT_SECONDS" git fetch --no-tags --quiet origin "+refs/heads/$BASE_BRANCH:refs/remotes/origin/$BASE_BRANCH" \
  >/dev/null 2>&1 || FETCH_STATUS=$?

# The verify confirms the ref resolves to a commit before it is measured.
FETCH_BY_HAND="git fetch origin +refs/heads/$BASE_BRANCH:refs/remotes/origin/$BASE_BRANCH"
FETCH_FAILURE=""
FETCH_HINT=""
GIT_REPORTED_FAILURE=0
if _lib_status_consistent_with_cap_kill "$FETCH_STATUS"; then
  FETCH_FAILURE="exit $FETCH_STATUS is consistent with a kill at the $GIT_FETCH_TIMEOUT_SECONDS-second cap"
  FETCH_HINT="retry, or run \"$FETCH_BY_HAND\" by hand, which runs without this script's cap, then re-run this script"
elif [[ "$FETCH_STATUS" -ne 0 ]]; then
  GIT_REPORTED_FAILURE=1
  FETCH_FAILURE="git exited $FETCH_STATUS"
  FETCH_HINT="retry, or run \"$FETCH_BY_HAND\" by hand to see git's own error"
elif ! git rev-parse --verify --quiet "refs/remotes/origin/$BASE_BRANCH^{commit}" >/dev/null 2>&1; then
  FETCH_FAILURE="git exited 0 but refs/remotes/origin/$BASE_FOR_STDERR does not resolve to a commit"
  FETCH_HINT="retry, or run \"$FETCH_BY_HAND\" by hand, then re-run this script"
fi

if [[ -n "$FETCH_FAILURE" ]]; then
  if [[ -n "$STACK_BRANCH" && "$GIT_REPORTED_FAILURE" -eq 1 ]]; then
    _lib_print_unusable_stack_base "$SCRIPT_NAME" "$STACK_BRANCH" "$BASE_BRANCH" \
      "fetch failed: $FETCH_FAILURE; retry the command before changing the key; if it fails again, run \"git ls-remote origin refs/heads/$BASE_BRANCH\": if it prints nothing, the base is not on origin and the fix that follows applies; otherwise run \"$FETCH_BY_HAND\" by hand to see git's own error, then retry"
  elif [[ -n "$STACK_BRANCH" ]]; then
    echo "$SCRIPT_NAME: fetch of the stack base origin/$BASE_BRANCH failed: $FETCH_FAILURE; $FETCH_HINT" >&2
  elif [[ "$PR_BASE_IN_USE" -eq 1 ]]; then
    echo "$SCRIPT_NAME: fetch of the open PR's base origin/$BASE_BRANCH failed: $FETCH_FAILURE; $FETCH_HINT" >&2
  else
    # git allows `$(...)` in a branch name, so only a name that passes the shape check goes into a command.
    if ! _lib_stack_base_name_shape "$BASE_BRANCH"; then
      FETCH_HINT="retry, or run \"git fetch origin\" by hand, which runs without this script's cap, then re-run this script"
    fi
    echo "$SCRIPT_NAME: fetch of origin/$BASE_FOR_STDERR failed: $FETCH_FAILURE; $FETCH_HINT" >&2
  fi
  exit 1
fi

BEHIND=$(git rev-list --count "HEAD..refs/remotes/origin/$BASE_BRANCH")

if [[ "$BASE_LABEL" == "Base branch" ]]; then
  echo "Base branch: $BASE_BRANCH"
else
  echo "Default branch: $BASE_BRANCH"
fi
echo "Behind: $BEHIND commit(s)"

if [[ "$BEHIND" == "0" ]]; then
  echo "In sync with origin/$BASE_BRANCH."
  exit 0
fi

if verdict=$(_lib_trial_merge_verdict "refs/remotes/origin/$BASE_BRANCH"); then
  echo "$verdict"
else
  echo "$SCRIPT_NAME: trial merge of origin/$BASE_FOR_STDERR into HEAD could not complete" >&2
  exit 1
fi
