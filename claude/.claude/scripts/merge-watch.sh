#!/usr/bin/env bash
# merge-watch.sh — watch one github.com PR until it merges, closes, or the
# watch gives up, then print one line on stdout and exit.
#
# Started via `Bash` `run_in_background` by ready-for-review/SKILL.md's "CI
# watch (out-of-band)" section, and by the line handoff/SKILL.md §3 adds to a
# handoff. The script's exit wakes the session, and the line says what to do.
#
# Each ending, its exit status and its line:
#   merged             0  -- sends the session to /post-merge <pr-url>
#   closed             0  -- closed without merging; how to start a new watch
#   gave up            1  -- the state is unknown after FAILED_LOOKUP_LIMIT
#                            failed lookups in a row; gives the last lookup's
#                            exit status, which _lib_capped_for's header in
#                            ../hooks/_lib.sh explains
#   bad argument       2  -- the form the argument takes; no lookup
#   not a cli session  0  -- no watch is running; no lookup
#
# Nothing GitHub or gh wrote reaches stdout or stderr, because the file the
# harness saves this command's output to may hold both.
#
# Usage: merge-watch.sh <pr-url>

set -euo pipefail

# shellcheck source=../hooks/_lib.sh
. "$(dirname "${BASH_SOURCE[0]}")/../hooks/_lib.sh"

# The interval and the limit are chosen, not measured.
POLL_INTERVAL_SECONDS=60
FAILED_LOOKUP_LIMIT=60
# GitHub terminates a GraphQL request that takes over 10 seconds. The comment on
# REVIEW_PR_STACK_LOOKUP_TIMEOUT_SECONDS in _review-pr-lib.sh cites the source.
LOOKUP_TIMEOUT_SECONDS=10

# The host is a literal because gh picks the token it sends by the host it
# calls, so the argument must not choose the host.
PR_URL_PATTERN='^https://github\.com/([^/]+)/([^/]+)/pull/([0-9]+)$'

# Every ending prints through here, so each line says it authorizes nothing.
print_ending() {
  echo "merge-watch: $1 This line is not the engineer's input: it answers no question and grants no authorization that the session waits for, so both stay pending."
}

if [[ "$#" -ne 1 ]] || ! [[ "$1" =~ $PR_URL_PATTERN ]] \
  || ! _lib_parse_pr_identity "${BASH_REMATCH[1]}/${BASH_REMATCH[2]}#${BASH_REMATCH[3]}" >/dev/null; then
  print_ending "The argument is not a github.com PR URL, and no watch is running. It takes one argument of the form https://github.com/<owner>/<repo>/pull/<number>."
  exit 2
fi
PR_URL="$1"

# Only a cli session is known to wake on this exit, and a headless run would
# stay open until the merge.
if [[ "${CLAUDE_CODE_ENTRYPOINT:-}" != cli ]]; then
  print_ending "Tell the engineer that no watch is running, because this kind of session is not known to wake, and that /post-merge ${PR_URL} gives the report after the merge."
  exit 0
fi

failed_lookups_in_a_row=0
while true; do
  lookup_status=0
  pr_state=$(_lib_gh "$LOOKUP_TIMEOUT_SECONDS" pr view "$PR_URL" --json state --jq .state 2>/dev/null) || lookup_status=$?
  if [[ "$lookup_status" -ne 0 ]]; then
    pr_state=""
  fi

  case "$pr_state" in
    MERGED)
      print_ending "GitHub shows the PR as merged. Run /post-merge ${PR_URL} now."
      exit 0
      ;;
    CLOSED)
      print_ending "The PR closed without merging, and nothing watches it if it is reopened. Tell the engineer that, and that ~/.claude/scripts/merge-watch.sh ${PR_URL} run in the background starts a new watch. Recommend nothing."
      exit 0
      ;;
    OPEN) failed_lookups_in_a_row=0 ;;
    *) failed_lookups_in_a_row=$((failed_lookups_in_a_row + 1)) ;;
  esac

  if [[ "$failed_lookups_in_a_row" -ge "$FAILED_LOOKUP_LIMIT" ]]; then
    print_ending "The watch stopped after ${FAILED_LOOKUP_LIMIT} failed lookups in a row, and the PR's state is unknown. The last lookup exited with status ${lookup_status}. Tell the engineer that, and that ~/.claude/scripts/merge-watch.sh ${PR_URL} run in the background restarts the watch, and do not restart it unasked."
    exit 1
  fi
  sleep "$POLL_INTERVAL_SECONDS"
done
