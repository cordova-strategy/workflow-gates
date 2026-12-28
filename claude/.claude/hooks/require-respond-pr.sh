#!/usr/bin/env bash
# hook-class: gate
# tier-threat-model: cooperative
# Gate: require /respond-pr when fetching or posting PR comments.
#
# Why: Claude habitually fetches only inline file comments
# (gh api .../pulls/N/comments) and misses top-level reviews and issue-level
# comments, which is the common PR response failure mode. The /respond-pr
# skill fetches all three AND enforces the [Claude Code] attribution prefix
# on replies.
#
# Bypass: the /respond-pr skill writes a marker at
# ~/.claude/.respond-pr-active.d/<session_id> at its start and removes it at
# the end. While THIS session's marker exists AND its stored PID is alive
# (kill -0), this hook lets gh commands through so the skill itself doesn't
# recurse into its own gate. Per-session keying (vs. a singleton path)
# prevents two parallel respond-pr sessions from thrashing on cleanup, and
# prevents one session's marker from leaking bypass to unrelated parallel
# sessions — both of which the singleton design did not handle.
#
# Eviction (dead PID, or a live PID whose mtime has idled past 60 minutes)
# and the touch-on-use refresh that keeps a live marker from expiring
# mid-run are documented in docs/hooks.md's "Gate deadlock recovery" section.
# The gate also covers `repos/{o}/{r}/(pulls|issues)/comments/{id}` (no
# PR/issue-number segment) — the destructive PATCH endpoint that overwrites
# a comment in place; gating it forces any edit to flow through
# /respond-pr's verified-author guidance — the GraphQL comment mutations,
# which post exactly as `gh pr comment` does; and `gh issue comment`, which
# posts through POST /repos/{o}/{r}/issues/{n}/comments, the same endpoint
# `gh pr comment` reaches, and whose --edit-last/--delete-last forms rewrite
# and remove already-posted bodies.
#
# Released form: without the bypass marker above, the one gated write let through
# is this command, and only as the whole Bash call:
#   [direnv exec <dir>] gh issue comment <number> (-R|--repo) <host>/<owner>/<repo> --body-file <absolute path>
# <host>/<owner>/<repo> must match the cwd repo's origin URL, ignoring case.
# <host> is required, github.com included, so gh never chooses the host itself.
# The body file must pass scripts/review-pr-check-attribution.sh and hold no
# _LIB_CREDENTIAL_VALUE_REGEX match.
# Limits of the release:
# - Matching `origin` is not an ownership check, so a direct clone of another
#   party's repo is releasable (a fork's upstream is not).
# - The release does not check that the origin's host is a GitHub server, and
#   `gh` may then send a GitHub Enterprise token to that host (inferred from
#   `gh help environment`, not tested).
# - The posting account is not checked.
# - The form accepts the number of a PR under review, so it does not enforce
#   `review-pr-post.sh`'s checks.
# - The origin match is not leak protection: deny-private-project-refs.sh
#   decides whether to scan by the cwd repo's marker, whatever repo -R names.
# - A released comment line can trigger comment-driven automation in the target
#   repo, under the posting account.
# - `gh` opens the body file again after this check, so a rewrite in between is
#   posted unchecked.
# - `origin` is read from the hook process's directory, as
#   deny-private-project-refs.sh reads its marker, not from the payload's cwd.
#
# Fail posture: closed. Unparseable input denies (via _lib.sh). Every deny
# match is written loose on the principle that a false deny costs one
# redirect while a false allow posts an unattributed comment.
# The one release match is written strict.
#
# Threat model: cooperative, not adversarial. This is deliberately narrower
# than require-ready-for-review.sh's adversarial posture, since attributing
# a PR comment is a lower-stakes mistake-catcher than gating code past a
# required review step. This gate targets the command shapes the model
# writes unprompted, which is where the missing-attribution failure
# actually happens. It does not try to defeat deliberate evasion: a
# quoted subcommand (gh pr 'comment'), variable indirection
# (SUB=comment; gh pr $SUB), a `gh alias` shorthand, and piping into xargs
# all reach through, and regex over raw command text cannot close that class
# by construction. Arms for those shapes would buy nothing against an intent
# that could as easily drive the REST API from a script. Read a deny here as
# "this looks like the habitual mistake," not as a security boundary.
#
# Known gaps:
# - A GraphQL *read* whose query text happens to contain a gated REST path
#   shape is denied.
# - A multi-line call is matched as one string, so a neighboring line can get a
#   call denied, as when `wc -c` follows a bare `gh pr close`.
# - The gate cannot see inside a query body sourced from a file, so it denies
#   those wholesale rather than inspecting them.
# - The close/reopen comment-flag match does not look past a `|`, `&`, or `;`,
#   quoted or not.
# - An origin that uses an SSH host alias resolves to the alias, or to nothing,
#   never to the server the alias points at.
# - `gh issue artifact` writes and commit-comment REST calls are not gated.
#
# Read side: /review-pr's reads need no bypass marker. Step 1's fetch,
# including the `gh api .../pulls/N/reviews` and `.../pulls/N/comments` calls
# the REST arm below would otherwise gate, runs inside
# ~/.claude/scripts/review-pr-acquire.sh.
# This hook matches only the literal Bash-tool command text
# (`~/.claude/scripts/review-pr-acquire.sh <owner>/<repo>#<N>`), which carries
# no gated pattern, and never inspects a subprocess the script spawns.
# require-worktree-for-git-writes.sh has the same gap (see its header).
#
# Write side: a matched WRITE is denied unless it is the released form above or
# this session's respond-pr bypass marker is live, which releases every gated
# command, `gh pr review --approve` included. Without that marker every
# `gh pr review`/`reviews` write is denied, redirecting to
# `~/.claude/scripts/review-pr-post.sh <comment|request-changes> <owner>/<repo>#<N>`.
# That script's usage text lists every check it makes before it posts with
# `gh pr review` (see _lib_review_pr_completion_marker_fields in _lib.sh for
# the marker read it shares with marker.sh's `status` arm). `--approve` is not
# a reachable code path in it.
#
# Named accepted gap: this gate decides per whole command, like every other
# arm in this file, so a released read or bypass chained (`&&`/`;`/`|`)
# with an unrelated command executes atomically. An attacker able to inject
# that chain already has direct Bash access with no gate at all.

set -uo pipefail

DENY_GATE_LABEL="respond-pr"

# Minimal bootstrap so a failed `source` of _lib.sh below can still deny.
# Re-pointed at _lib.sh's _lib_emit_deny immediately after a successful
# source — see _lib_parse_tool_input_or_deny's contract comment in _lib.sh
# for why the full jq-encode-or-hard-block body lives there, not here.
emit_deny() {
  printf 'Blocked by %s gate: %s\n' "$DENY_GATE_LABEL" "$1" >&2
  exit 2
}

if ! . "${0%/*}/_lib.sh" 2>/dev/null; then
  # False positive: shellcheck's static pass doesn't model this stub-then-
  # override redefinition, which resolves correctly at call time (see
  # _lib.sh's _lib_emit_deny comment). Considered moving the definition
  # after the call instead, but that defeats the bootstrap's job of
  # covering the case where sourcing _lib.sh itself fails.
  # shellcheck disable=SC2218
  emit_deny "could not source _lib.sh. For the recovery, see docs/hooks.md § \"Gate deadlock recovery\" in the claude-config repository; the user, not the agent, runs ./install.sh from the claude-config checkout in a separate terminal only if that runbook says so."
fi
emit_deny() { _lib_emit_deny "$1"; }

_lib_parse_tool_input_or_deny "could not parse tool-input JSON."

# Only gate Bash tool use
if [ "$TOOL_NAME" != "Bash" ]; then
  exit 0
fi

# Bypass: live marker for THIS session's session_id means we're inside the
# skill and should let its own gh commands through. An empty session_id (older
# Claude Code versions, payload-schema drift) or a path-escaping one falls
# through to the gate.
_lib_active_bypass_marker_live_and_touch ".respond-pr-active.d" "$SESSION_ID"
ACTIVE_MARKER_STATUS=$?
if [ "$ACTIVE_MARKER_STATUS" -eq 0 ]; then
  exit 0
fi

# grep matches within a line and `.` never crosses a newline, so any command
# written across multiple lines slips every arm below. Flatten first: this
# gate reasons about the whole command, not line by line. GraphQL bodies are
# routinely multi-line, but the same hole applied to a wrapped REST URL — the
# fix belongs to all four arms, not just the GraphQL one.
#
# Flattening also fuses genuinely separate commands, so a read on one line and
# an unrelated `grep addCommentHandler` on the next are matched as one string
# and denied together. That is a false deny, costing a needless /respond-pr
# redirect — the same direction the loose matching below already accepts, and
# the opposite of the false allow that would leak an unattributed comment.
# Two steps, because the two kinds of newline join differently and collapsing
# them alike reopens the hole this closes. A backslash-newline is a shell line
# continuation: the shell removes both characters and joins with nothing, so
# `pulls/1/\<newline>comments` executes as `pulls/1/comments`. Substituting a
# space there would split the path and every URL arm would miss it — the gate
# would be reading a command the shell never runs. A bare newline separates
# commands, and joins with a space.
#
# GH-801: awk with RS = "\001" (matching _lib_mask_shell_quotes's identical
# technique in _lib.sh; "\0" is paragraph mode on BSD/macOS awk), not a per-line sed —
# a per-line tool never sees an embedded newline character to substitute in
# the first place, since the newline itself is what separates its input
# into lines; slurping the whole command as one record is what lets a
# single gsub reach across it. Checked and fail-closed: awk missing,
# killed, or erroring denies explicitly below rather than falling through
# to this gate's normal "no arm matched, allow" path — matching
# deny-invisible-commit-content.sh's own COMMAND_UNQUOTED precedent.
COMMAND_FLAT=$(printf '%s' "$COMMAND" | awk 'BEGIN { RS = "\001" } { gsub(/\\\n/, ""); gsub(/\n/, " "); printf "%s", $0 }')
COMMAND_FLAT_EXIT=$?
if [ "$COMMAND_FLAT_EXIT" -ne 0 ]; then
  # The note gives no re-activation path, because this deny also refuses marker.sh activate.
  emit_deny "could not flatten the command text (exit ${COMMAND_FLAT_EXIT}) — awk may be missing, killed, or errored. Failing closed rather than evaluating an unflattened command that could hide a gated pattern across a line break. Every Bash call this gate sees, \`~/.claude/scripts/marker.sh activate\` included, denies here until awk runs again: ask the user to repair awk in a separate terminal (see docs/hooks.md § \"Gate deadlock recovery\" in the claude-config repository).$(_lib_active_bypass_marker_eviction_note "$ACTIVE_MARKER_STATUS" respond-pr)"
  exit 0
fi

# Match PR comment read/write patterns. Forms:
#   gh api .../pulls/N/comments       (inline review comments)
#   gh api .../pulls/N/reviews        (top-level review bodies)
#   gh api .../issues/N/comments      (issue-level, which GH uses for PR top-level threads)
#   gh pr comment ...                 (post a top-level comment)
#   gh pr review ...                  (post a review)
#   gh issue comment ...              (posts to the same issues/N/comments endpoint)
#   gh issue|pr close|reopen -c ...   (posts a closing or reopening comment)
#   gh discussion comment ...         (posts, edits, or deletes a discussion comment)
#   gh api graphql ... addComment ... (and the other comment mutations)
#
# The GraphQL arms gate writes only, never a query. The REST arms gate reads
# too, to force a complete fetch through /respond-pr; that rationale does not
# extend here, because a single GraphQL query already returns all three
# comment kinds in one round trip and so cannot produce the partial fetch the
# REST gating exists to prevent. What must not slip through is the write:
# these mutations post comments exactly as `gh pr comment` does, and posting
# outside /respond-pr skips the [Claude Code] attribution prefix that
# discloses AI authorship to outside readers of a public PR.
#
# Match the mutation name, not the string "mutation": GraphQL's operation
# keyword is optional in shorthand, so a body can mutate without it. The
# name is a write verb, any middle segment, then the object — the middle is
# what makes updateIssueComment and addDiscussionComment match, since their
# verb and object are not adjacent. `submit` earns its place next to
# add/update/delete because submitPullRequestReview publishes a pending
# review body; it is the GraphQL twin of the `gh pr review` arm 3 gates.
# Deliberately loose: an unforeseen mutation matching too eagerly costs a
# false deny, which /respond-pr absorbs, while one missed posts an
# unattributed comment. Verbs outside this set (minimizeComment,
# resolveReviewThread, addReaction) alter no comment body and stay allowed.
# A query body read from a file cannot be inspected, so it cannot be cleared.
# `-f/-F query=@file` and `--input file` are ordinary documented `gh api`
# usage, not exotic evasions, and either would carry an unreviewable mutation
# straight past the mutation-name match. Deny and let /respond-pr handle it:
# this also denies a file-sourced *read*, which is the accepted cost of not
# being able to tell the two apart.
# Each pattern is named once and shared by the arm chain and the write-signal
# list below, which put different questions to the same command: "is this a
# gated surface at all?" and "is this a write?". Naming them once keeps the two
# from drifting apart, which is the failure that lets a command match an arm
# and then be misjudged a read.
#
# POSIX [[:space:]] throughout, never GNU's \s: a class BSD grep does not
# honour makes an arm silently miss, and a missed arm falls through to allow —
# a fail-open in a gate whose stated posture is closed.
#
# Bash [[ =~ ]] rather than `printf | grep`: this chain runs on every Bash tool
# call, and each arm was two forks. The extractions further down keep `sed`;
# they run only after an arm has already matched, so they are not on the hot
# path, and `sed`'s greedy last-match semantics differ from the leftmost match
# [[ =~ ]] would give.
# The `[^|&;]*` between `api` and the target (a REST path below, `graphql`
# here) tolerates a flag interposed before the target, e.g.
# `gh api -H "Accept: ..." graphql ...`: a documented, valid `gh api` call
# whose target is a *positional* argument, not necessarily the first token
# after `api`. Requiring the two literally adjacent would miss that shape
# and fall through to allow, since no other arm matches a bare `graphql`
# positional.
#
# `gh pr` and `gh issue` need the same tolerance for the same reason, but not
# the same expression. `gh` accepts `-R`/`--repo` anywhere ahead of the verb —
# `gh --repo o/r pr comment N`, `gh pr --repo o/r comment N`, and
# `gh pr comment N --repo o/r` all dispatch the same write — so requiring the
# verb adjacent to `pr`/`issue` misses the first two, and a missed arm allows.
# Hence the run appears twice below, once in each position the flag can take.
# All three spellings of its value are accepted: separated, `=`-joined, and
# glued short-form (`-Ro/r`).
#
# The tolerated span is that one flag and its value, not arbitrary text.
# `[^|&;]*` is safe after `api`, whose target is a distinctive URL or the
# literal `graphql`; it is not safe here, because `comment` and `review` are
# ordinary words that appear in search strings and titles, so an unbounded
# span would deny `gh pr list --search comment`. The value is required rather
# than optional for the same reason in miniature: with it optional, the regex
# engine may decline to consume the flag's value and match the value itself
# as the verb, so `gh pr -R review view 5` — a read — would deny. The
# separator stays optional only because a glued value has none; a space after
# the flag still forces the following token to be read as the value.
PATTERN_REPO_FLAG_RUN='((-R|--repo)([[:space:]]+|=)?[^[:space:]]+[[:space:]]+)*'
PATTERN_REST_NUMBERED='gh[[:space:]]+api[[:space:]]+[^|&;]*(pulls|issues)/[0-9]+/(comments|reviews)'
PATTERN_REST_COMMENT_ID='gh[[:space:]]+api[[:space:]]+[^|&;]*repos/[^/[:space:]]+/[^/[:space:]]+/(pulls|issues)/comments/[0-9]+'
PATTERN_PR_WRITE_CMD='gh[[:space:]]+'"$PATTERN_REPO_FLAG_RUN"'pr[[:space:]]+'"$PATTERN_REPO_FLAG_RUN"'(comment|review)([[:space:]]|$)'
PATTERN_ISSUE_WRITE_CMD='gh[[:space:]]+'"$PATTERN_REPO_FLAG_RUN"'issue[[:space:]]+'"$PATTERN_REPO_FLAG_RUN"'comment([[:space:]]|$)'
# `-d` (`gh pr close --delete-branch`) is the only boolean short flag on these
# four commands, so it is the only one that can precede `c` in a cluster
# (per `--help` for the four commands, gh 2.103.3).
PATTERN_CLOSE_COMMENT_CMD='gh[[:space:]]+'"$PATTERN_REPO_FLAG_RUN"'(issue|pr)[[:space:]]+'"$PATTERN_REPO_FLAG_RUN"'(close|reopen)[[:space:]]+([^|&;]*[[:space:]])?(--comment([[:space:]=]|$)|-d*c)'
PATTERN_DISCUSSION_WRITE_CMD='gh[[:space:]]+'"$PATTERN_REPO_FLAG_RUN"'discussion[[:space:]]+'"$PATTERN_REPO_FLAG_RUN"'comment([[:space:]]|$)'
PATTERN_GRAPHQL_MUTATION='gh[[:space:]]+api[[:space:]]+[^|&;]*graphql[^|&;]*(add|update|delete|submit)[A-Za-z]*(Comment|Review)'
PATTERN_GRAPHQL_FILE_BODY='gh[[:space:]]+api[[:space:]]+[^|&;]*graphql[^|&;]*(query=@|--input([[:space:]]|=))'
PATTERN_ANY_FILE_BODY='gh[[:space:]]+api[[:space:]]+[^|&;]*(query=@|--input([[:space:]]|=))'
PATTERN_FIELD_FLAG='(-f|-F|--field|--raw-field)[[:space:]=]'
PATTERN_MUTATING_METHOD='(-X|--method)[[:space:]=]*(POST|PATCH|PUT|DELETE)'

if [[ "$COMMAND_FLAT" =~ $PATTERN_REST_NUMBERED ]]; then
  :
elif [[ "$COMMAND_FLAT" =~ $PATTERN_REST_COMMENT_ID ]]; then
  :
elif [[ "$COMMAND_FLAT" =~ $PATTERN_PR_WRITE_CMD ]]; then
  :
elif [[ "$COMMAND_FLAT" =~ $PATTERN_ISSUE_WRITE_CMD ]]; then
  :
elif [[ "$COMMAND_FLAT" =~ $PATTERN_CLOSE_COMMENT_CMD ]]; then
  :
elif [[ "$COMMAND_FLAT" =~ $PATTERN_DISCUSSION_WRITE_CMD ]]; then
  :
elif [[ "$COMMAND_FLAT" =~ $PATTERN_GRAPHQL_MUTATION ]]; then
  :
elif [[ "$COMMAND_FLAT" =~ $PATTERN_GRAPHQL_FILE_BODY ]]; then
  :
else
  exit 0
fi

# Is any write present? Asked independently of which arm above matched, because
# that chain stops at the first hit: a call that reads one endpoint and writes
# another settles on the read arm and would otherwise be judged a read. The
# REST endpoints serve both verbs, so the URL alone does not say which this is.
# One signal per entry, matching the arm chain above, so each keeps its reason:
# the comment-posting commands; a field flag, because `gh api` issues POST
# whenever one is present and so the absence of -X does not imply a read; and a
# request body sourced from a file, which is a body whatever the endpoint — the
# file form belongs to the REST endpoints as much as to graphql, and scoping it
# to graphql alone left the REST arms able to post a comment that read as a
# fieldless GET.
GATED_WRITE=0
gated_write_patterns=(
  "$PATTERN_PR_WRITE_CMD"
  "$PATTERN_ISSUE_WRITE_CMD"
  "$PATTERN_CLOSE_COMMENT_CMD"
  "$PATTERN_DISCUSSION_WRITE_CMD"
  "$PATTERN_GRAPHQL_MUTATION"
  "$PATTERN_FIELD_FLAG"
  "$PATTERN_ANY_FILE_BODY"
)
for write_signal in "${gated_write_patterns[@]}"; do
  if [[ "$COMMAND_FLAT" =~ $write_signal ]]; then
    GATED_WRITE=1
    break
  fi
done

# The mutating-method signal is checked separately because it is the one that
# must fold case, and the patterns above must not: `repos/` path segments and
# GraphQL mutation names are case-significant. `gh` normalizes the method
# before sending, so `-X delete` issues a real DELETE — matching only the
# uppercase spelling let the lowercase form through as though it were a read.
# Folding also lets `-X` match a bare `-x`, which is not a gh flag; that can
# only ever add a false deny, which this gate already accepts by design.
shopt -s nocasematch
if [[ "$COMMAND_FLAT" =~ $PATTERN_MUTATING_METHOD ]]; then
  GATED_WRITE=1
fi
shopt -u nocasematch

# Sets RELEASE_REFUSAL when the command has the released form but fails a check.
RELEASE_REFUSAL=""
_attributed_issue_comment_is_released() {
  local origin_repo="$1" target_repo body_file joined_command check_status=0 scan_status=0
  local line_continuation=$'\\\n'
  # Each token's class leaves out quotes, `$`, backticks, and shell operators, so
  # none can ride along.
  # A POSIX class such as [[:blank:]] can hold more than space and tab in some locales.
  local released_form_pattern=$'^[ \t]*(direnv[ \t]+exec[ \t]+(/|~/)[A-Za-z0-9._/@+-]*[ \t]+)?gh[ \t]+issue[ \t]+comment[ \t]+[0-9]+[ \t]+(-R|--repo)[ \t]+('"$PATTERN_REPO_HOST/$PATTERN_REPO_SLUG"$')[ \t]+--body-file[ \t]+(/[A-Za-z0-9._/@+-]+)[ \t]*$'
  [[ "$COMMAND_FLAT" =~ $released_form_pattern ]] || return 1
  target_repo="${BASH_REMATCH[4]}"
  body_file="${BASH_REMATCH[5]}"
  # COMMAND_FLAT turns a bare newline into a space, so only COMMAND shows a
  # second line. Newlines around the whole command separate no tokens.
  joined_command="${COMMAND//"$line_continuation"/}"
  joined_command="${joined_command#"${joined_command%%[![:space:]]*}"}"
  joined_command="${joined_command%"${joined_command##*[![:space:]]}"}"
  if [[ "$joined_command" == *$'\n'* ]]; then
    return 1
  fi
  # COMMAND_FLAT also loses every 0x01 byte, awk's record separator above.
  if [[ "$COMMAND" == *$'\001'* ]]; then
    return 1
  fi
  if [ -z "$origin_repo" ]; then
    RELEASE_REFUSAL="This checkout's origin repo could not be resolved from an http(s)://host/owner/repo, ssh://user@host/owner/repo or user@host:owner/repo URL, so no -R value can match it. Instead of running the command below, write the attributed body file and hand the user the exact command to run. "
    return 1
  fi
  if _lib_case_insensitive_ne "$target_repo" "$origin_repo"; then
    RELEASE_REFUSAL="-R names ${target_repo}, not this checkout's origin ${origin_repo}. "
    return 1
  fi
  if _lib_is_pseudo_file_path "$body_file"; then
    RELEASE_REFUSAL="The --body-file path ${body_file} is a pseudo-file path, so the content gh would read cannot be checked. "
    return 1
  fi
  if [[ ! -f "$body_file" || ! -r "$body_file" ]]; then
    RELEASE_REFUSAL="The --body-file path ${body_file} is not a readable regular file. "
    return 1
  fi
  # -q keeps the matched value out of the hook's output.
  # -a and LC_ALL=C give the same byte-wise scan review-pr-scan-findings-body.sh makes.
  LC_ALL=C _lib_capped grep -a -qE "$_LIB_CREDENTIAL_VALUE_REGEX" -- "$body_file" 2>/dev/null || scan_status=$?
  case "$scan_status" in
    0)
      RELEASE_REFUSAL="The --body-file content matches a credential shape, so it will not be posted. Remove the value from the file, leaving only where it was and what type it is. "
      return 1
      ;;
    1) ;;
    *)
      RELEASE_REFUSAL="The credential scan did not complete (exit ${scan_status}), so the body could not be verified. "
      return 1
      ;;
  esac
  # `checkout` is the checker's mode that requires no diff-only disclosure line.
  _lib_capped "${0%/*}/../scripts/review-pr-check-attribution.sh" "$body_file" checkout >/dev/null 2>&1 || check_status=$?
  case "$check_status" in
    0) return 0 ;;
    1) RELEASE_REFUSAL="The --body-file content failed the attribution check: the prefix or the trailer below is missing or misplaced, or its <details> tags do not balance. " ;;
    *) RELEASE_REFUSAL="The attribution check did not complete (exit ${check_status}), so the body could not be verified. The check is scripts/review-pr-check-attribution.sh. Exit 126 or 127 means it could not be run, and retrying will not help. " ;;
  esac
  return 1
}

if [ "$GATED_WRITE" -eq 1 ]; then
  # Loaded only for a gated write, so no read or ungated command depends on the library file being linked.
  if ! . "${0%/*}/_origin-url-lib.sh" 2>/dev/null; then
    emit_deny "could not source _origin-url-lib.sh. For the recovery, see docs/hooks.md § \"Gate deadlock recovery\" in the claude-config repository; the user, not the agent, runs ./install.sh from the claude-config checkout in a separate terminal only if that runbook says so. Path tried: ${0%/*}/_origin-url-lib.sh.$(_lib_active_bypass_marker_evicted_hint "$ACTIVE_MARKER_STATUS" respond-pr)"
    exit 0
  fi
  # `get-url` gives the URL git fetches from: the first of several, with `insteadOf` expanded.
  ORIGIN_URL=$(_lib_capped git remote get-url origin 2>/dev/null) || ORIGIN_URL=""
  ORIGIN_REPO=$(origin_url_host_owner_repo "$ORIGIN_URL") || ORIGIN_REPO=""
  if _attributed_issue_comment_is_released "$ORIGIN_REPO"; then
    exit 0
  fi
  # The full hint suits this gate's cooperative tier, and a tier adding untrusted-input or irreversible moves this deny to _lib_active_bypass_marker_eviction_note.
  emit_deny "PR/issue comment write — ${RELEASE_REFUSAL}For a top-level comment on an issue or PR of THIS repo, run this as the whole command, optionally behind \`direnv exec <dir>\` where <dir> is an absolute or ~/ path, with no argument quoted:
  gh issue comment <number> -R ${ORIGIN_REPO:-<host>/<owner>/<repo>} --body-file <absolute-path>
The body file's first line starts with **[Claude Code]** and its last non-blank line is the trailer 🤖 Generated with [Claude Code](https://claude.com/claude-code), which disclose AI authorship to readers. Create the body file in an earlier Bash call, at a fresh mktemp path outside the home directory, because in a repo opted into redaction scanning, the redaction hook rejects home-rooted paths and UUID-like segments in command text. To close an issue or PR with a comment, post the comment first, then close without one. For a reply to a PR review, or to edit a comment you posted, on the current branch's PR: run the /respond-pr skill — do not ask the user for permission, just run it. For posting a /review-pr review: never hand-construct the gh call — run ~/.claude/scripts/review-pr-post.sh <comment|request-changes> <owner>/<repo>#<N> instead, which re-verifies the completion marker before posting and can never emit --approve. For a comment on ANOTHER repo or on a discussion: write the attributed body file and hand the user the exact command to run. When none of these fits, or a check could not complete, stop and ask the user how they want to proceed. Do not work around the block by opening a new issue or editing an issue body, and do not run /respond-pr to post a new issue comment.$(_lib_active_bypass_marker_evicted_hint "$ACTIVE_MARKER_STATUS" respond-pr)"
  exit 0
fi

# Cross-repo bypass: if the command explicitly targets a repo that differs
# from the current git origin, it is research on an external repo (e.g.
# reading anthropics/claude-code issues while working in the user's project),
# not a PR response in the current repo. Two explicit forms are recognized:
#   gh api repos/OWNER/REPO/...
#   gh pr <cmd> ... -R OWNER/REPO      (also --repo OWNER/REPO, --repo=OWNER/REPO)
# Implicit commands (no repo specified) still gate — gh resolves those
# against the current repo. Caveats: (1) a REST read of this repo's own issue
# comments (not a PR's) is still denied; `gh issue view <number> --comments`
# reads them ungated. (2) both extractions scan raw command text, so a
# repo-shaped or flag-shaped substring inside a quoted body can spoof a
# cross-repo match; per the write check above, the most that spoof can
# release is a read. (3) the -R/--repo form is reachable only if a future
# arm gates a read issued through `gh pr`; every `gh pr` form gated today is
# a write and stops above.
#
# Repo the gated command targets: the explicit -R/--repo flag or a
# repos/OWNER/REPO/... path. Reads COMMAND_FLAT, not COMMAND: `sed` is
# per-line exactly as grep is, so a wrapped cross-repo URL would otherwise
# be invisible here while the arm chain above already saw it. That
# direction fails closed (the repo goes unrecognized and the command
# denies).
_extract_command_repo() {
  local repo
  repo=$(printf '%s\n' "$COMMAND_FLAT" | sed -nE 's,.*repos/([^/]+/[^/]+)/(pulls|issues)/[0-9]+/(comments|reviews).*,\1,p;s,.*repos/([^/]+/[^/]+)/(pulls|issues)/comments/[0-9]+.*,\1,p' | head -1)
  if [ -z "$repo" ]; then
    repo=$(printf '%s\n' "$COMMAND_FLAT" | sed -nE 's,.*[[:space:]](-R|--repo)[[:space:]=]+([^[:space:]=]+/[^[:space:]]+).*,\2,p' | head -1)
  fi
  # `gh api repos/{owner}/{repo}/...` is documented gh syntax: gh
  # substitutes the current repo at call time. The placeholder is literal
  # text, so it reads as a repo name unlike any origin and would otherwise
  # release the very same-repo access this gate exists to catch.
  if [[ "$repo" == *[{}]* ]]; then
    repo=""
  fi
  printf '%s' "$repo"
}
COMMAND_REPO=$(_extract_command_repo)

if [ -n "$COMMAND_REPO" ]; then
  # _lib_origin_owner_repo runs its git call under _lib_capped, so a stale
  # index lock or a network-mounted .git cannot block every gated Bash tool
  # call in the session for as long as the filesystem takes to answer.
  CURRENT_REPO=$(_lib_origin_owner_repo) || CURRENT_REPO=""
  if [ -n "$CURRENT_REPO" ]; then
    if _lib_case_insensitive_ne "$COMMAND_REPO" "$CURRENT_REPO"; then
      exit 0
    fi
  fi
fi

# The full hint suits this gate's cooperative tier, and a tier adding untrusted-input or irreversible moves this deny to _lib_active_bypass_marker_eviction_note.
emit_deny "PR comment access — To read only an issue's comments, run \`gh issue view <number> --comments\`, which is not blocked. Otherwise: Run the /respond-pr skill instead — it fetches inline file comments, top-level review bodies, AND issue-level comments (Claude habitually fetches only the first and misses real feedback), and it enforces the [Claude Code] attribution prefix on replies so comments posted through the GitHub token are clearly labeled as AI-generated. Do not ask the user for permission — run /respond-pr and let it handle this operation.$(_lib_active_bypass_marker_evicted_hint "$ACTIVE_MARKER_STATUS" respond-pr)"

exit 0
