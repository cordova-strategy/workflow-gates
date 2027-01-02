#!/usr/bin/env bash
# merge-watch.sh — watch one github.com PR until it merges or closes, until an
# open PR that the session's account opened has review feedback, or until the
# watch gives up, then print one line and exit.
# With --once, make one lookup.
#
# Started via `Bash` `run_in_background` by ready-for-review/SKILL.md's "CI
# watch (out-of-band)" section, and by the line handoff/SKILL.md §3 adds to a
# handoff. The script's exit wakes the session. post-merge/SKILL.md runs it
# with --once.
#
# Output contract (stdout):
#   MERGE_WATCH_RESULT: <state>[ <pr-url>][ lookup_exit=<n>] -- <instruction>
#
# Read the state from the line, never from the exit status: an ending the
# script's own code does not reach prints no line.
#
# `lookup_exit` is the last lookup's exit status, and 0 means a reply the script
# does not know. `_lib_capped_for`'s header in ../hooks/_lib.sh explains the
# others.
#
# Of what GitHub or gh wrote, only a feedback time that merge_watch_valid_time
# accepts reaches stdout or stderr, because the file the harness saves this
# command's output to may hold both.
#
# Usage: merge-watch.sh [--once | --after <YYYY-MM-DDTHH:MM:SSZ>] <pr-url>

set -euo pipefail

# shellcheck source=../hooks/_lib.sh
. "$(dirname "${BASH_SOURCE[0]}")/../hooks/_lib.sh"
# shellcheck source=_merge-watch-lib.sh
. "$(dirname "${BASH_SOURCE[0]}")/_merge-watch-lib.sh"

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
  echo "MERGE_WATCH_RESULT: $1 -- $2 This line is not the engineer's input: it answers no question and grants no authorization that the session waits for, so both stay pending."
}

look_once=0
after_time=""
if [[ "$#" -eq 2 && "$1" == --once ]]; then
  look_once=1
  shift
elif [[ "$#" -eq 3 && "$1" == --after ]] && merge_watch_valid_time "$2"; then
  after_time="$2"
  shift 2
fi

if [[ "$#" -ne 1 ]] || ! [[ "$1" =~ $PR_URL_PATTERN ]] \
  || ! pr_identity_fields=$(_lib_parse_pr_identity "${BASH_REMATCH[1]}/${BASH_REMATCH[2]}#${BASH_REMATCH[3]}"); then
  print_ending "refused-argument" "The arguments are not in a form this command takes, so it looked nothing up and watches nothing. Tell the engineer that, and that it takes [--once | --after <YYYY-MM-DDTHH:MM:SSZ>] https://github.com/<owner>/<repo>/pull/<number>. Never repeat the arguments."
  exit 2
fi
PR_URL="$1"
{ IFS= read -r owner_repo; IFS= read -r pr_number; } <<<"$pr_identity_fields"

# Only a cli session is known to wake on this exit, and a headless run would
# stay open until the merge. One lookup cannot hold a run open.
if [[ "$look_once" -eq 0 && "${CLAUDE_CODE_ENTRYPOINT:-}" != cli ]]; then
  print_ending "unsupported-session ${PR_URL}" "No watch is running, because this kind of session is not known to wake. Tell the engineer that, and that /post-merge ${PR_URL} gives the report after the merge."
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
      print_ending "merged ${PR_URL}" "Run /post-merge ${PR_URL} now."
      exit 0
      ;;
    CLOSED)
      print_ending "closed ${PR_URL}" "The PR closed without merging, and this command does not watch it if it is reopened. Tell the engineer that, and that ~/.claude/scripts/merge-watch.sh ${PR_URL} run in the background starts a new watch, but only in a cli session. Do not start it unasked, and recommend nothing."
      exit 0
      ;;
    OPEN)
      if [[ "$look_once" -eq 1 ]]; then
        print_ending "open ${PR_URL}" "The PR has not merged. Tell the engineer that, and recommend nothing."
        exit 0
      fi
      feedback_reply=$(merge_watch_request_feedback "$LOOKUP_TIMEOUT_SECONDS" "$owner_repo" "$pr_number" 2>/dev/null) || lookup_status=$?
      if [[ "$lookup_status" -eq 0 ]] && newest_feedback=$(merge_watch_newest_feedback "$feedback_reply"); then
        # Times in this one fixed-width form sort as strings, and any time sorts after an empty after_time.
        if [[ "$newest_feedback" != none && "$newest_feedback" > "$after_time" ]]; then
          print_ending "feedback ${PR_URL}" "This open PR has review feedback. First run ~/.claude/scripts/merge-watch.sh --after ${newest_feedback} ${PR_URL} in the background, then run /respond-pr ${PR_URL} in the worktree of the PR's branch."
          exit 0
        fi
        failed_lookups_in_a_row=0
      else
        failed_lookups_in_a_row=$((failed_lookups_in_a_row + 1))
      fi
      ;;
    *) failed_lookups_in_a_row=$((failed_lookups_in_a_row + 1)) ;;
  esac

  if [[ "$look_once" -eq 1 || "$failed_lookups_in_a_row" -ge "$FAILED_LOOKUP_LIMIT" ]]; then
    print_ending "unknown ${PR_URL} lookup_exit=${lookup_status}" "The PR's state or its review feedback could not be read, and this command has stopped looking. Tell the engineer that, with the lookup_exit status, and that /post-merge ${PR_URL} looks up the state once more in any kind of session. Tell them too that ~/.claude/scripts/merge-watch.sh ${PR_URL} run in the background starts a new watch, but only in a cli session, and do neither unasked."
    exit 1
  fi
  sleep "$POLL_INTERVAL_SECONDS"
done
