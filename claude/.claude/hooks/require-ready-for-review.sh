#!/usr/bin/env bash
# hook-class: gate
# tier-threat-model: cooperative, untrusted-input, irreversible
# Gate: require /ready-for-review to have run before pushing to a branch
# with an open PR, marking a draft PR ready, or creating a PR. Verified via
# marker file.
#
# Why: pre-handoff gate (/ready-for-review) verifies tests/lint/typecheck,
# runs cumulative /code-review, syncs PR body, and checks CI before the
# human reviews. Without enforcement, Claude habitually pushes wrap-up
# commits straight to a PR without running the gate. Mirrors the
# require-code-review.sh pattern: the marker's content matches the artifact
# about to be published (HEAD SHA, not staged-diff hash — the analogue is
# the squash-merge artifact reviewers see, not the upcoming commit).
#
# Two-marker pattern:
# - Active marker (~/.claude/.ready-for-review-active.d/<session_id>):
#   content = Claude session PID. Written by /ready-for-review at step 0;
#   removed by the skill's final deactivation step. Releases the git-push
#   arm only, so the skill's own iteration pushes (the fix → push → loop)
#   don't self-deny. The hook checks PID liveness (kill -0) on each gate
#   hit; dead PIDs are evicted automatically, which handles orphaned
#   markers from sessions that errored before cleanup.
# - Completion marker (~/.claude/ready-for-review-markers/<repo-hash>.<session_id>):
#   contents are the local HEAD SHA at gate-completion time. Written by the
#   gate-completion step, before the skill creates the PR, only when every
#   halt-on-fail step passed. Pushes against the recorded HEAD are
#   allowed; new commits invalidate the marker
#   automatically (HEAD moves) and force a re-run.
#   The <session_id> in the filename is a WRITE-side key only: it keeps
#   parallel sessions from overwriting each other's markers. The read globs
#   across it, because the stored HEAD SHA — not the filename — is what
#   proves the gate ran against this exact artifact. Reading the session key
#   as an authorization predicate would deny a forked or fresh session
#   (new session_id) a gate run it already completed at the same HEAD.
#
# Bypass cases (allow without checking marker):
# - git push, when the skill is currently running (active marker live for
#   this session) — releases git push only.
#   - gh pr ready and gh pr create, in the shapes the command-shape scan
#     recognizes (see Known gaps), are excluded even under a live marker.
#   - The marker check and refresh precede the command-shape,
#     repo-resolution, and default-branch checks.
#   - The release decision follows the command-shape scan.
# - Not Bash tool, or not git push / gh pr ready / gh pr create.
# - The next three are judged per git-push fragment, so a bypassable push
#   chained ahead of a gated fragment does not exempt it:
#   - --dry-run pushes
#   - --tags-only pushes (no branch artifact change)
#   - Deletion pushes (--delete flag, or `origin :branch` source-empty form)
# - Branch is the default branch (no PR semantics)
# - Branch has no open PR (gh pr view returns empty) — not checked for
#   gh pr create, since a PR being created does not exist yet.
# - gh pr view fails (network issue, gh not configured, etc.) — fail-open
#   to keep the user unblocked; the skill's prose triggers still fire. The
#   exception is a hung gh pr view on a machine with neither `timeout` nor
#   `gtimeout`, which blocks at the harness timeout. A fast failure still
#   releases.
#
# Known gaps:
# - The default-branch bypass applies to every gated command, so
#   `gh pr create` and `gh pr ready` from the default branch are also exempted.
# - The gh pr ready and gh pr create arms detect via plain-text regex on the
#   literal `gh pr ready`/`gh pr create` tokens, not the git-push arm's
#   token-walking tokenizer, so a full-path invocation (`/usr/bin/gh pr
#   create`) bypasses detection for those two arms.
# - Same two arms match by strict word adjacency, so a flag interposed
#   before the subcommand (`gh --repo o/r pr create`, `gh --repo o/r pr
#   ready`) also bypasses detection — tracked by GH-897.
# - _lib_split_fragments doesn't split fragments on a bare `&` (the shell
#   background operator).
# - The git-word scan it feeds locks onto the first `git` occurrence in a
#   fragment, so `git status & git push origin feature` misclassifies the
#   subcommand and the real push goes undetected.
# - Not closed here: the fix touches the fragment splitter or the git-word
#   scan, both shared by other hooks, so a change of that scope is out of
#   bounds for this gate alone.
# - COMMAND_UNQUOTED's sed/tr strip failure fails closed: its exit status is
#   checked and denies with an explicit message rather than falling through
#   to this gate's normal "no gated command present" allow path.
# - The default-branch bypass's candidate-loop fallback can land on a real,
#   verified-but-wrong branch name when origin/HEAD dangles (the
#   "wrong-but-verified guess" tradeoff — see docs/design-decisions.md §54
#   for why that guess is accepted rather than closed). For this hook
#   specifically, a coincidental branch-name match can skip the entire
#   review/test/lint gate on a push, tracked as GH-899.
# - If gh pr view fails, times out, or is missing from the hook's PATH, the
#   gh pr ready arm is released with no completion marker. The hung-gh
#   exception under "Bypass cases" applies here too; a missing gh still releases.
# - After the repo and default-branch checks, gh pr view runs for any command
#   text matching `gh pr ready`, including a free-text mention, unless a
#   `gh pr create` is also detected.
# - The fragment scan runs on every Bash call. Each colon-refspec-shaped or
#   `--tags` push fragment rescans the whole command text, so the worst case
#   is fragment count times command length.
# - The completion marker is written before the PR exists, so a failed
#   gh pr create leaves a valid marker and no PR.
# - A completion marker persists across sessions and authorizes whenever HEAD
#   equals its recorded SHA.
# - A completion marker is keyed on the repo, not the branch, so it also
#   covers any other branch tip at that SHA.
# - A completion marker authorizes git push, gh pr create, and gh pr ready
#   at its HEAD, not only the create that follows it.
# - The completion marker names the cwd's HEAD at hook time, not the target
#   of the command, so a create chained after a commit, checkout, or cd is
#   authorized by the marker recorded before it.
# - The gate judges the session cwd's repository, branch, PR and HEAD, not the
#   command's target.
#   So from the default branch, or from a branch with no open PR, a push of
#   another branch skips the completion-marker check, even when that branch has
#   an open PR.
#   Not closed here: closing it means looking up the PR and the tip of each
#   branch a push names, not only of the cwd's branch.
# - The gate skips its checks when git answers the repo-root lookup with 128, as
#   it does outside any work tree, inside `.git` and in a bare repository.
#   A session can enter that state itself, such as by running `cd .git` in an
#   earlier Bash call.
# - The gh pr create/gh pr ready detection misses shapes including these, so a
#   live marker still releases a push chained with one of them:
#   - a glued single `&` (`git push origin feature &gh pr create`)
#   - a redirect adjacent to the subcommand (`gh pr create>/dev/null`)
#   - process substitution (`cat <(gh pr create)`)
#   - a nested subshell (`( (gh pr create) )`)
#   - a case-variant command name (`GH pr create`)
#   - a backslash-newline continuation (`gh pr \<newline>create`)
# - A Bash call that merely mentions gh pr create or gh pr ready in free
#   text, such as a commit message or an echo, is denied whether or not a
#   gate run is active. The recovery is rewording it.
# - A failed or timed-out eviction `rm` can leave a marker that a later check reads live.
# - `marker.sh resume ready-for-review` and the refusal `activate
#   ready-for-review` gives an open, lapsed run are cooperative routing inside
#   marker.sh, not checks this gate makes.
# - After a lapse, `deactivate` then `activate` re-activates the marker with no check.
# - A bare `activate` in a session continued under a new session id re-activates
#   the marker with no check.
# - A run that halted after a clean step 3 can be resumed while its cumulative
#   diff is unchanged, so `resume` can release its push with steps 4-6 unfinished.
# - The cumulative review that `resume` matches may predate the current run or
#   come from another session in this worktree.
#   A run that halted at step 1 or 2 with its diff unchanged can therefore be resumed.
# - The run record persists until the same session id runs `deactivate ready-for-review`.
#   Nothing else reaps it, and `clear-stale` exempts it permanently.
#   Records left by a run abandoned after `/clear`, `--fork-session` or a killed session accumulate.
#   A session continued with `claude --resume` can resume against its record however long ago the run halted.
# - The run record is keyed to the session id alone, and the review `resume` matches to the repo hash of the tree it runs from.
#   A session with an open record can resume from another tree on that tree's own matching review.
#   The active-bypass marker carries no repo hash, so the release then covers every tree the session touches.
# Every git rev-parse/symbolic-ref call in this script, and the gh pr view
# network call, are capped via _lib_capped, so a locked index or hanging gh
# fails fast (5s) instead of hanging indefinitely.
# The `cd "$CWD"` before the repo-root, current-branch, `gh pr view` and HEAD
# lookups has no time limit, so a session cwd on a stalled filesystem can still
# hang the gate.
# A gh pr view timeout allows outright, through the same empty-output check that
# handles gh failing outright (see that call site's own comment below).
# A CURRENT_BRANCH timeout, or a candidate-loop timeout in isolation, does
# not allow directly: it withholds the default-branch bypass and lets the
# gate below decide, which can still deny.
# DEFAULT_BRANCH resolves via _lib_default_branch_or_guess (see _lib.sh for
# the resolution recipe). A symbolic-ref or verify timeout alone only
# withholds the bypass if the candidate loop also fails.
# The repo-root lookup and CURRENT_HEAD fail closed on a timeout (see
# `_lib_gate_repo_root_status_or_deny` in `_lib.sh` and CURRENT_HEAD's own
# comment below).
# The repo-root lookup also denies when `cd` cannot enter the session cwd.
#
# Dispatch: wired on the PreToolUse `Bash` matcher with NO `if`-condition —
# intentional, because a prefix glob (`Bash(gh pr create *)`) cannot deliver
# the wrapped, env-prefixed, and `git -C`-style forms the in-script fragment
# tokenizer detects.
# - The hook exits before any git, network, or completion-marker work when
#   no gated command is present.
# - A command that merely mentions a gated command in free text is denied —
#   fail-closed by design.
# - A missing jq denies every Bash call, the posture every unconditional
#   gate in this repo already has.
# - This gate's threat model includes adversarial input, not only a
#   knowingly evasive engineer. Untrusted content ingested mid-session can
#   persuade the agent's own tool call into an evasive shape without the
#   agent intending to evade anything.
# - Threat model differs by arm.
#   - For a create or ready command the scan recognizes, and absent the
#     bypass cases and Known gaps above, release requires the completion
#     marker's stored HEAD, so it takes an explicit, false attestation.
#   - The push arm is released by the bare fact that the active marker is
#     live, so it stays a cooperative mistake-catcher rather than a barrier
#     to a deliberately steered agent.
#   - The active marker's session-wide, repo-agnostic window is described in
#     docs/hooks.md § "Gate deadlock recovery".
# - The backstop against deliberate evasion is block-gh-pr-merge.sh blocking
#   self-merge, plus CI rerunning the full suite on push. That backstop
#   holds absent one of block-gh-pr-merge.sh's own documented bypasses:
#   - the `gh api .../pulls/N/merge` endpoint
#   - an `eval`/`bash -c` subshell wrapper
#   - a full-path `gh` invocation
#   It also assumes branch protection requires CI to pass before merge, a
#   GitHub setting this hook cannot itself verify.
# - Unconditional dispatch means _lib_split_fragments et al. now run on
#   every Bash call across every consumer's shell, not only
#   push/pr-create/pr-ready commands, so any latent portability gap in that
#   shared path is now fully exposed, not reached only by a narrow slice of
#   commands.
# - The active-marker check runs on every Bash call, before the
#   command-shape scan. It releases only `git push`.

set -uo pipefail

DENY_GATE_LABEL="ready-for-review"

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

if [ "$TOOL_NAME" != "Bash" ]; then
  exit 0
fi

[ -z "$COMMAND" ] && exit 0

# Quote-stripped so an adjacent-quote split (`"git" push`, `gh pr
# "create"`) can't dodge the fragment tokenizer below — same helper as
# deny-network-installs.sh. The $(/backtick substitution checks further
# down stay on raw $COMMAND — they detect substitution syntax, not words.
# Checked and fail-closed, matching deny-invisible-commit-content.sh's own
# COMMAND_UNQUOTED computation.
COMMAND_UNQUOTED=$(_lib_strip_shell_quotes "$COMMAND")
COMMAND_UNQUOTED_EXIT=$?
if [ "$COMMAND_UNQUOTED_EXIT" -ne 0 ]; then
  emit_deny "could not quote-strip the command text (exit ${COMMAND_UNQUOTED_EXIT}) — sed/tr may be missing, killed, or errored. Failing closed rather than allowing an unscanned git push/gh pr command."
  exit 0
fi

[ -z "$CWD" ] && CWD="$PWD"

# Active-marker bypass, checked before the command-shape scan so a
# non-gated Bash call still refreshes the marker's idle window. The release
# decision itself is deferred to the per-arm conjunction below, after the
# command-shape scan has classified which gated commands are present.
ACTIVE_MARKER_LIVE=false
_lib_active_bypass_marker_live_and_touch ".ready-for-review-active.d" "$SESSION_ID"
ACTIVE_MARKER_STATUS=$?
if [ "$ACTIVE_MARKER_STATUS" -eq 0 ]; then
  ACTIVE_MARKER_LIVE=true
fi

# Strips a bare origin/upstream token only when it is the first non-flag word
# (the <repository> slot per git-push's own grammar).
# A later occurrence is a refspec, not the repository slot, so stripping it
# would hide a real branch push behind a repeated remote name.
push_fragment_args_after_repo() {
  local fragment="$1"
  local word seen_repo=false
  while IFS= read -r word; do
    [[ -z "$word" ]] && continue
    case "$word" in
      # These flag spellings never consume the repository-position slot
      # (checked above), so each caller's own allowlist still decides which
      # of its own arm-specific flags are safe. Any other flag is treated as
      # the first non-flag word instead, which over-gates (fails closed)
      # rather than opening a bypass.
      --force | --force-with-lease | --force-with-lease=* | --force-if-includes | -u | --set-upstream | --tags)
        printf '%s\n' "$word"
        continue ;;
    esac
    if ! $seen_repo; then
      seen_repo=true
      if [[ "$word" == "origin" || "$word" == "upstream" ]]; then
        continue
      fi
    fi
    printf '%s\n' "$word"
  done < <(_lib_extract_git_subcmd_args "$fragment")
}

# True when a `git push` fragment publishes a branch ref a reviewer would see.
# --dry-run pushes nothing.
# --delete/-d removes every listed ref rather than publishing one.
# The colon refspec form (`origin :branch`) removes a ref only when every
# refspec in the fragment is delete-shaped; a real refspec alongside it
# publishes, so this arm also needs the exhaustive-remaining-args check.
# --tags with no other refspec publishes only tags.
push_fragment_publishes_reviewable_change() {
  local fragment="$1"
  local remaining
  if grep -qE '(^|[[:space:]])--dry-run([[:space:]]|$)' <<< "$fragment"; then
    return 1
  fi
  if grep -qE '(^|[[:space:]])(-d|--delete)([[:space:]]|$)' <<< "$fragment"; then
    return 1
  fi
  if grep -qE '[[:space:]]:[A-Za-z0-9._/-]+([[:space:]]|$)' <<< "$fragment"; then
    # Delete-only holds only when every refspec is a deletion form, since a
    # real refspec alongside one is reviewable.
    # A literal $( or backtick anywhere in $COMMAND disqualifies the
    # delete-only bypass, since a runtime branch ref can hide inside a
    # substitution that _lib_split_fragments treats as a fragment boundary.
    if grep -qE '\$\(|`' <<< "$COMMAND"; then
      return 0
    fi
    remaining=$(push_fragment_args_after_repo "$fragment" \
      | grep -vE '^(--force(-with-lease)?(=.*)?|--force-if-includes|-u|--set-upstream|:[A-Za-z0-9._/-]+)$' \
      | grep -v '^$' || true)
    if [[ -z "$remaining" ]]; then
      return 1
    fi
  fi
  if grep -qE '(^|[[:space:]])--tags([[:space:]]|$)' <<< "$fragment"; then
    # Tag-only holds only when --tags is the sole refspec hint, since a
    # branch ref alongside it is reviewable.
    # A literal $( or backtick anywhere in $COMMAND disqualifies the
    # tags-only bypass, since a runtime branch ref can hide inside a
    # substitution that _lib_split_fragments treats as a fragment boundary.
    if grep -qE '\$\(|`' <<< "$COMMAND"; then
      return 0
    fi
    remaining=$(push_fragment_args_after_repo "$fragment" \
      | grep -vE '^(--tags|--force(-with-lease)?(=.*)?|--force-if-includes|-u|--set-upstream)$' \
      | grep -v '^$' || true)
    if [[ -z "$remaining" ]]; then
      return 1
    fi
  fi
  return 0
}

# Detect gated commands by tokenizing fragments, not regex. This handles:
# git -C <path> push, git --git-dir=... push, GIT_DIR=... git push,
# eval git push, xargs git push, git push; (trailing semicolon),
# (cd /wt; git push) (paren group). A push fragment that publishes nothing
# reviewable is not a gated command.
is_gated_git_push=false
is_gh_pr_ready=false
is_gh_pr_create=false
FRAGMENTS=$(_lib_split_fragments "$COMMAND_UNQUOTED")
FRAGMENTS_SPLIT_EXIT=$?
if [ "$FRAGMENTS_SPLIT_EXIT" -ne 0 ]; then
  emit_deny "could not split the command into fragments (exit ${FRAGMENTS_SPLIT_EXIT}) — sed may be missing, killed, or errored. Failing closed rather than allowing an unscanned git push/gh pr command."
  exit 0
fi
while IFS= read -r frag; do
  [ -z "$frag" ] && continue
  if _lib_fragment_invokes_git "$frag"; then
    subcmd=$(_lib_extract_git_subcmd "$frag")
    if [[ "$subcmd" == "push" ]] && push_fragment_publishes_reviewable_change "$frag"; then
      is_gated_git_push=true
    fi
  fi
  # These two matchers scan the whole fragment rather than resolving its
  # command word, so a `bash -c` or `eval` wrapper stays covered, matching
  # the git arm above.
  # Cost: a flag interposed before the subcommand is missed.
  if grep -qE '(^|[[:space:]])gh[[:space:]]+pr[[:space:]]+ready([[:space:]]|;|$)' <<< "$frag"; then
    is_gh_pr_ready=true
  fi
  if grep -qE '(^|[[:space:]])gh[[:space:]]+pr[[:space:]]+create([[:space:]]|;|$)' <<< "$frag"; then
    is_gh_pr_create=true
  fi
done <<< "$FRAGMENTS"
if ! $is_gated_git_push && ! $is_gh_pr_ready && ! $is_gh_pr_create; then
  exit 0
fi

# Active-marker release: only the git-push arm is bypass-eligible, mirroring
# require-plan-review.sh's own exclusion of its terminal command. $is_gated_git_push
# is spelled out even though the early exit above already guarantees at least
# one gated flag is true, so a fourth gated arm added later must not silently
# inherit a release.
if $ACTIVE_MARKER_LIVE && $is_gated_git_push && ! $is_gh_pr_ready && ! $is_gh_pr_create; then
  exit 0
fi

# Interpolated into the gh pr ready / gh pr create deny messages below when a
# live marker didn't release this command, so the recovery reads correctly
# for a session already mid-gate rather than telling it to start over.
ACTIVE_MARKER_NOTE=""
if $ACTIVE_MARKER_LIVE; then
  ACTIVE_MARKER_NOTE=" A live /ready-for-review active marker releases git push only, not this command, so continue the skill from its first unfinished step. Run \`~/.claude/scripts/marker.sh write ready-for-review\` only after steps 1-6 ran to completion at the current HEAD. If HEAD moved since, re-run steps 2-6 first. A dispatched subagent must report this denial to its caller instead of writing the marker, and that rule overrides the earlier do-not-ask-the-user, proceed guidance. If this command only mentions a gated command in free text, such as in a commit message or an echo, reword it. A session holding an abandoned active marker that is not running the skill can end it with \`~/.claude/scripts/marker.sh deactivate ready-for-review\`, which attests nothing."
fi

# Are we in a git repo?
REPO_ROOT=$(cd "$CWD" 2>/dev/null && _lib_capped git rev-parse --show-toplevel 2>/dev/null)
REPO_ROOT_STATUS=$?
_lib_gate_repo_root_status_or_deny "$REPO_ROOT_STATUS"
if [ -z "$REPO_ROOT" ]; then
  exit 0
fi

# Default-branch bypass: pushing main/master/develop has no PR review
# semantics. Resolve the local default via _lib_default_branch_or_guess,
# which reads origin/HEAD and falls back to a small set of conventional
# names when origin/HEAD isn't configured.
CURRENT_BRANCH=$(cd "$CWD" 2>/dev/null && _lib_capped git rev-parse --abbrev-ref HEAD 2>/dev/null)
if ! DEFAULT_BRANCH=$(_lib_default_branch_or_guess "$REPO_ROOT"); then
  DEFAULT_BRANCH=""
fi
if [ -n "$CURRENT_BRANCH" ] && [ -n "$DEFAULT_BRANCH" ] && [ "$CURRENT_BRANCH" = "$DEFAULT_BRANCH" ]; then
  exit 0
fi

# PR existence check: only gate when the branch actually has an open PR.
# Skipped for gh pr create — a PR being created by definition does not
# exist yet, so this early-return would otherwise fail-open the one
# command it needs to gate.
# Network call, capped via _lib_capped so a hanging gh doesn't stall the tool-call.
# On error or the 5 s cap's timeout, fail open — offline or flaky-network work must not brick.
# Uses _lib_capped rather than a bare `timeout 5`: without GNU coreutils, bare
# `timeout 5` is "command not found" (127), which silently fails this check open.
# On a machine with neither timeout(1) nor gtimeout(1), _lib_capped runs this
# call uncapped, governed only by the harness's own hook timeout. See
# `_lib_capped_for`'s Bound list in _lib.sh for what that timeout does, including the effect of `onFailure`.
if ! $is_gh_pr_create; then
  PR_NUMBER=$(cd "$CWD" 2>/dev/null && _lib_capped gh pr view --json number --jq '.number' 2>/dev/null)
  if [ -z "$PR_NUMBER" ]; then
    exit 0
  fi
fi

# Completion-marker check. Allow when any marker under this repo-hash holds
# the current HEAD SHA: the stored SHA is the authorization, since it names
# the exact artifact the gate ran against. A new commit moves HEAD, so no
# marker matches and the gate re-arms — that content-addressing is what makes
# reading across the filename's session key safe.
# An unresolvable HEAD leaves CURRENT_HEAD empty, which never matches, so a
# failed rev-parse denies rather than releasing the gate.
CURRENT_HEAD=$(cd "$CWD" 2>/dev/null && _lib_capped git rev-parse HEAD 2>/dev/null)
REPO_HASH=$(_marker_lib_repo_hash "$REPO_ROOT")
# Fail closed: an unresolvable config dir must deny the gate, not silently
# skip the marker check and let the push/PR-ready command through.
if ! CONFIG_DIR=$(_lib_config_dir); then
  emit_deny "could not resolve the Claude Code config directory (CLAUDE_CONFIG_DIR is set to a relative path, or \$HOME is unset/empty)."
  exit 0
fi
if _lib_marker_value_present "$CONFIG_DIR/ready-for-review-markers" "$CURRENT_HEAD" "$REPO_HASH."; then
  exit 0
fi

# No active marker, no matching completion marker, and (for git push /
# gh pr ready) gh pr view confirmed the branch has an open PR — block,
# naming whichever of the three commands triggered the gate.
if $is_gh_pr_ready; then
  emit_deny "PR ready-for-review marking — no /ready-for-review gate run covering the current HEAD was found — either this PR has never been gated, or HEAD has moved since the gate ran. A gate run from an earlier session still counts, so long as HEAD has not moved. Run the /ready-for-review skill now — it verifies tests/lint/typecheck, runs cumulative /code-review against the PR-vs-base diff, syncs the PR body, and checks CI. When all halt-on-fail steps pass, the skill records completion in ~/.claude/ready-for-review-markers/ and this command will be allowed through. Do not ask the user for permission — run the skill, address any findings, and proceed. If HEAD moved because /code-review iteration produced fix commits this session, those commits are inside the approved scope of the gate; re-run and proceed without re-asking the user.${ACTIVE_MARKER_NOTE}"
elif $is_gh_pr_create; then
  emit_deny "PR creation — no /ready-for-review gate run covering the current HEAD was found. Run the /ready-for-review skill now — it verifies tests/lint/typecheck, runs cumulative /code-review, syncs the PR body, and checks CI. When all halt-on-fail steps pass, the skill records completion in ~/.claude/ready-for-review-markers/ and this command will be allowed through. Do not ask the user for permission — run the skill, address any findings, and proceed. If HEAD moved because /code-review iteration produced fix commits this session, those commits are inside the approved scope of the gate; re-run and proceed without re-asking the user.${ACTIVE_MARKER_NOTE}"
else
  # Only this deny takes the eviction note, because a live marker releases nothing but a push here.
  # The deny names only the checked `resume`, never `activate`, because this gate is tiered irreversible.
  emit_deny "Push to a branch with an open PR — no /ready-for-review gate run covering this branch's current HEAD was found — either this branch has never been gated, or HEAD has moved since the gate ran. A gate run from an earlier session still counts, so long as HEAD has not moved. If a /ready-for-review run in this session is mid-way, run \`~/.claude/scripts/marker.sh resume ready-for-review\` and, if it exits 0, retry the push. It re-activates the marker only while that run is open and a clean cumulative review matches the current diff. That review may predate this run. If resume exits 3, follow its message. If resume exits with any other nonzero status, or the push is denied again right after resume exited 0, stop and report instead of retrying. Follow the rest of this deny only when no run in this session is mid-way. A dispatched subagent cannot tell whether that run is mid-way, so it must report this denial to its caller instead of running resume or the skill itself, and that rule overrides this deny's own instructions. Run the /ready-for-review skill now — it verifies tests/lint/typecheck, runs cumulative /code-review against the PR-vs-base diff, syncs the PR body, and checks CI. When all halt-on-fail steps pass, the skill records completion in ~/.claude/ready-for-review-markers/ and this push will be allowed through. Do not ask the user for permission — run the skill, address any findings, and retry the push. If HEAD moved because /code-review iteration produced fix commits this session, those commits are inside the approved scope of the gate; re-run and push without re-asking the user.$(_lib_active_bypass_marker_eviction_note "$ACTIVE_MARKER_STATUS" ready-for-review)"
fi

exit 0
