#!/usr/bin/env bash
# hook-class: gate
# tier-threat-model: cooperative, irreversible
# Gate: block Edit, Write, and MultiEdit to files in the main working tree of
# a repo where worktree discipline is active. Three markers decide it:
#   - <repo>/.claude/worktree-required  (committed repo sentinel — opt-out has no effect)
#   - the worktree_required config key  (machine-level, on by default)
#   - <repo>/.claude/worktree-optout    (per-repo opt-out of that key only)
# Companion to require-worktree-for-git-writes.sh, which blocks git write ops.
# Also runs _lib_worktree_collision_guard (_lib.sh) on a write into a linked
# worktree. That function's header states when it allows, takes or denies the
# worktree's lock, and its known gaps.
#
# Known gaps:
#   - A write the guard allows after the pre-check below found the lock file
#     absent reports the acquisition via additionalContext.
#     - An untranslated Cursor payload gets no note
#       (_lib_declines_untranslated_cursor_payload).
#     - require-worktree-for-git-writes.sh's Known gaps state this pre-check's
#       races and uncapped stat, which apply here unchanged.
#   - That note goes out with an allow for the one Edit, Write or MultiEdit.
#     - Whether that allow also skips the auto-mode classifier is undocumented
#       (docs/design-decisions/code-writer-self-review-send-back.md § "The `allow` on a spent marker").
#     - That allow is accepted debt, with no issue filed, until a risky write
#       let through on that call is observed (docs/hooks.md § "Threat-model tiers").
#     - The allow reaches the first write into each new linked worktree in every repo
#       where enforcement is on, not only repos that opted in.
#   - No worktree hook judges `git worktree unlock`, the `git worktree remove -f -f`
#     and `move -f -f` that git's refusal on a locked worktree advises, or a
#     write to or removal of `<git-dir>/locked`.
#     - This is permanent debt until an agent is observed unlocking, or
#       removing or moving with `-f -f`, a worktree whose lock another live
#       process holds (docs/hooks.md § "Threat-model tiers").
#   - The `git rev-parse` calls below have no timeout, so a path on a stalled
#     network filesystem can hang this hook.
#     - See `_lib_capped_for`'s header in `_lib.sh` for whether a hung gate
#       blocks the call, including the effect of `onFailure`.
#     - This is accepted for a developer-machine guardrail.
#   - The per-repo opt-out and a false worktree_required row are advisory against the agent
#     (docs/hooks.md § "Threat-model tiers").
#     - Neither worktree gate judges creating the opt-out with a Bash command.
#     - Neither worktree gate judges creating the opt-out in a linked worktree.
#     - Neither worktree gate judges creating the opt-out under the exempt $HOME/.claude or
#       config dir.
#     - Neither worktree gate judges writing the row with a Bash command or under the exempt
#       $HOME/.claude or config dir.
#     - Neither worktree gate judges creating the opt-out or writing the row with a file-writing
#       tool outside the Edit|Write|MultiEdit matcher.
#     - A tracked opt-out also exempts every clone and linked worktree that checks it out.
#   - This gate does not judge a `NotebookEdit` write.
#     - The `Edit|Write|MultiEdit` matcher in claude/.claude/settings.base.json and the tool filter
#       below do not name `NotebookEdit`.
#     - Its payload carries `notebook_path`, which `_lib.sh` does not extract.
#     - This gap is accepted.
#     - The settings.base.json group that registers this hook also registers the other write-tool
#       hooks, so naming `NotebookEdit` in its matcher changes what all of them see.
#     - The Cursor adapter must map the new matcher token.
#   - This hook unsets only GIT_DIR, GIT_WORK_TREE and GIT_INDEX_FILE.
#     - It does not scrub GIT_COMMON_DIR, so an inherited value changes which repository the
#       gate judges and the gate can allow or deny the wrong write.
#     - Any other inherited git variable can change what `git rev-parse` reports.
#   - The `$HOME/.claude` exemption also covers stow-linked scripts, hooks and `settings.base.json`,
#     which this gate does not judge.
#
# Known exclusion: paths under $HOME/.claude/ are exempt on the terms the
# exemption block below states.
# They are Claude Code harness/skill infrastructure, never project work.
# Assumption: no project repo will be placed directly under $HOME/.claude/
# (a checkout at $HOME/.claude/my-project/ would be fully exempt). This is
# acceptable against the threat model (concurrent-session races), not an
# adversarial-relocation scenario.
# Under stow directory-fold, $HOME/.claude/ is a symlink to the package's
# .claude/ directory; stow-managed files (e.g., ~/.claude/settings.base.json →
# repo's claude/.claude/settings.base.json) also satisfy the raw-string prefix
# match and are exempt. realpath cannot be used to detect this: it would
# resolve $HOME/.claude/plans/new.md to the repo root path, which does not
# match the home prefix, re-introducing the original bug. This is
# acceptable: contribution sessions must use the worktree path
# (claude/.claude/...); any write arriving via the $HOME/.claude/ prefix
# is infrastructure activity, not contribution work.
#
# Defensive: prevent GIT_DIR / GIT_WORK_TREE env overrides from making the
# main tree impersonate a linked worktree via rev-parse output.
# HOME is not unset: its value comes from the OS user session (set by the
# system for the running user, not from tool_input JSON), so it is trusted
# at the same level as other shell-environment configuration — unlike git
# env vars which git itself reads and which a committed config can pre-set.
unset GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE

DENY_GATE_LABEL="worktree-enforcement"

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
  emit_deny "file-writes arm. could not source _lib.sh. For the recovery, see docs/hooks.md § \"Gate deadlock recovery\" in the claude-config repository; the user, not the agent, runs ./install.sh from the claude-config checkout in a separate terminal only if that runbook says so."
fi
emit_deny() { _lib_emit_deny "$1"; }

_lib_parse_tool_input_or_deny "file-writes arm. could not parse tool-input JSON. Refusing to evaluate worktree discipline under malformed input."

# Only applies to file-writing tools; other tools pass through immediately.
case "$TOOL_NAME" in
  Edit|Write|MultiEdit) ;;
  *) exit 0 ;;
esac

# Nothing to check without a path.
[ -z "$FILE_PATH" ] && exit 0

# Claude Code's own infrastructure paths — plans, todos, memory, shell
# snapshots, settings — are written by the harness and skills as normal
# operation, never as project feature work. Exempt them even when
# ~/.claude resolves (via stow directory-folding) into a repo where
# worktree discipline is active.
# $HOME is normalized first: a trailing slash would make the prefix a
# double-slash that never matches the harness's single-slash file_path,
# and an empty $HOME must not collapse the pattern to bare /.claude/.
# Paths containing '..' are not exempted: the case glob matches on the
# literal string, so $HOME/.claude/../other/file would satisfy the prefix
# pattern without actually resolving inside $HOME/.claude/. Rejecting any
# path that contains '/..' closes that traversal vector before the match.
# This is a union, not a swap, with the resolved-config-dir exemption below:
# the literal $HOME/.claude match is mechanism-bound to stow-fold detection
# (realpath can't be used — see the header comment) and stays even when
# CLAUDE_CONFIG_DIR relocates the harness infrastructure elsewhere.
home_norm="${HOME%/}"
case "$FILE_PATH" in
  */../*|*/..)
    ;; # traversal present — do not exempt either arm; fall through to repo-walk
  *)
    if [ -n "$home_norm" ]; then
      case "$FILE_PATH" in
        "$home_norm"/.claude/*)
          exit 0 ;;
      esac
    fi
    # Harness-infrastructure exemption at the resolved config dir, which
    # differs from $HOME/.claude only when CLAUDE_CONFIG_DIR is set — same
    # rationale as the literal match above, true regardless of which
    # directory currently holds that infrastructure. A failed resolution
    # grants no exemption here, same fail-safe direction as the $HOME arm's
    # own empty-$HOME guard above.
    config_dir=$(_lib_config_dir) || config_dir=""
    if [ -n "$config_dir" ]; then
      case "$FILE_PATH" in
        "$config_dir"/*)
          exit 0 ;;
      esac
    fi
    ;;
esac

# Walk up from the file's parent directory to find an existing ancestor.
# Write may target a file that does not exist yet; git -C on a missing dir
# returns nothing, so we must find an existing ancestor.
lookup_dir="$(dirname "$FILE_PATH")"
while [ -n "$lookup_dir" ] && [ "$lookup_dir" != "/" ] && [ ! -d "$lookup_dir" ]; do
  lookup_dir="$(dirname "$lookup_dir")"
done
[ ! -d "$lookup_dir" ] && exit 0

# Find the repo root from the existing ancestor directory.
REPO_ROOT=$(git -C "$lookup_dir" rev-parse --show-toplevel 2>/dev/null)
[ -z "$REPO_ROOT" ] && exit 0

# Three-marker gate: repo sentinel, machine-level key, per-repo opt-out.
_lib_worktree_enforcement_active "$REPO_ROOT" || exit 0

# Detect main tree vs linked worktree using the same git-dir comparison as
# require-worktree-for-git-writes.sh: in a linked worktree, --absolute-git-dir
# and --git-common-dir differ; in the main tree they resolve to the same path.
GIT_DIR_ABS=$(git -C "$lookup_dir" rev-parse --absolute-git-dir 2>/dev/null)
GIT_COMMON_DIR=$(git -C "$lookup_dir" rev-parse --path-format=absolute --git-common-dir 2>/dev/null)

# The step names the session's repository because this hook judges the target's.
SESSION_REPO_CREATE_STEP="If your session's working directory is in this repository's main working tree, ${_LIB_WORKTREE_CREATE_STEP}"

# Deliberately no _lib_stray_marker_hint here: this is a git-state parse
# failure (rev-parse produced no output after REPO_ROOT already resolved),
# not the "enforcement active, blocking on main tree" case the hint targets.
if [ -z "$GIT_DIR_ABS" ] || [ -z "$GIT_COMMON_DIR" ]; then
  emit_deny "file-writes arm. could not determine git state for '$FILE_PATH'. ${_LIB_WORKTREE_ENFORCEMENT_POINTER} Run $TOOL_NAME from inside a linked worktree — cd into an existing worktree under .claude/worktrees/. ${SESSION_REPO_CREATE_STEP}"
  exit 0
fi

# Already in a linked worktree: check for a same-worktree collision with
# another live session before allowing. See require-worktree-for-git-writes.sh
# and _lib_worktree_collision_guard (_lib.sh) for the full design.
if [ "$GIT_DIR_ABS" != "$GIT_COMMON_DIR" ]; then
  # See _lib_worktree_lock_absent (_lib.sh) for the pre-check contract.
  WAS_UNLOCKED=false
  _lib_worktree_lock_absent "$GIT_DIR_ABS" && WAS_UNLOCKED=true
  COLLISION_REASON=$(_lib_worktree_collision_guard "$lookup_dir" "$GIT_COMMON_DIR") || {
    emit_deny "file-writes arm. $TOOL_NAME targets '$FILE_PATH' — $COLLISION_REASON. ${_LIB_WORKTREE_ENFORCEMENT_EXPLANATION}"
    exit 0
  }
  if $WAS_UNLOCKED; then
    _lib_emit_allow_with_context "$(_lib_worktree_fresh_lock_note "$TOOL_NAME on '$FILE_PATH'" "$REPO_ROOT")"
  fi
  exit 0
fi

# In the main working tree: deny.
REL_PATH="${FILE_PATH#"$REPO_ROOT"/}"
emit_deny "file-writes arm. $TOOL_NAME targets '$FILE_PATH' which is in the main working tree. ${_LIB_WORKTREE_ENFORCEMENT_POINTER} Write the file at its worktree path instead — e.g. .claude/worktrees/<branch>/$REL_PATH. A file that exists only in this checkout, because it is git-ignored or untracked, has no copy in a worktree, so ask the engineer instead of writing one there. ${SESSION_REPO_CREATE_STEP}$(_lib_stray_marker_hint "$REPO_ROOT")"
exit 0
