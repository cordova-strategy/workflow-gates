#!/usr/bin/env bash
# _merge-watch-lib.sh — merge-watch.sh's lookup of a PR's review feedback.
#
# Sourced after hooks/_lib.sh, whose _lib_gh and _lib_jq it calls; not
# executable on its own.

# shellcheck source=_respond-pr-lib.sh
. "$(dirname "${BASH_SOURCE[0]}")/_respond-pr-lib.sh"

# One line, because test_merge_watch.py's call log holds one argument per line.
# shellcheck disable=SC2016  # The `$` names are GraphQL variables, and double quotes would need each one escaped.
_MERGE_WATCH_FEEDBACK_QUERY='query($owner:String!,$name:String!,$number:Int!){repository(owner:$owner,name:$name){pullRequest(number:$number){viewerDidAuthor reviews(last:100){nodes{viewerDidAuthor body submittedAt comments(first:1){nodes{body}}}} comments(last:100){nodes{viewerDidAuthor body createdAt}}}}}'

# An own reply needs both the marker and the session's account.
# The account's owner also comments under that account, and other people's sessions use the same marker.
# A review with a body counts even when marked, because /review-pr marks its own.
# shellcheck disable=SC2016  # The `$` names are jq variables, and double quotes would need each one escaped.
_MERGE_WATCH_NEWEST_FEEDBACK_FILTER='def is_own_reply($wrote): $wrote == true and (.body | startswith($marker));
.data.repository.pullRequest
| if .viewerDidAuthor == false then "none"
  elif .viewerDidAuthor == true then
    [
      (.reviews.nodes[]
        | .viewerDidAuthor as $wrote
        | select(.submittedAt != null)
        | select(.body != "" or any(.comments.nodes[]; is_own_reply($wrote) | not))
        | .submittedAt),
      (.comments.nodes[] | select(is_own_reply(.viewerDidAuthor) | not) | .createdAt)
    ]
    | if length == 0 then "none" else max end
  else error("no PR in the reply")
  end'

# LC_ALL=C for the reason at respond_pr_valid_comment_id in _respond-pr-lib.sh.
merge_watch_valid_time() (
  LC_ALL=C
  [[ "$1" =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$ ]]
)

# merge_watch_request_feedback SECONDS OWNER/REPO NUMBER
merge_watch_request_feedback() (
  # Either variable makes `gh api` colour its JSON even into a pipe, and jq cannot read that.
  unset CLICOLOR_FORCE GH_FORCE_TTY
  # The host is pinned because `gh api` otherwise follows GH_HOST.
  # -F sends the number as the Int the query takes, and -f keeps an all-digit owner or name a string.
  _lib_gh "$1" api graphql --hostname github.com -f query="$_MERGE_WATCH_FEEDBACK_QUERY" \
    -f owner="${2%/*}" -f name="${2#*/}" -F number="$3"
)

# merge_watch_newest_feedback REPLY
# Prints the time of the newest feedback in REPLY that is not an own reply, or
# `none`, which is also the answer for a PR the session's account did not open.
# Returns 1 and prints nothing when it cannot read REPLY.
merge_watch_newest_feedback() {
  local newest
  newest=$(_lib_jq -r --arg marker "${RESPOND_PR_OWNERSHIP_MARKER:?}" \
    "$_MERGE_WATCH_NEWEST_FEEDBACK_FILTER" <<<"$1" 2>/dev/null) || return 1
  [[ "$newest" == none ]] || merge_watch_valid_time "$newest" || return 1
  printf '%s\n' "$newest"
}
