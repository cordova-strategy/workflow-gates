#!/usr/bin/env bash
# hook-class: gate
# tier-threat-model: cooperative
# Gate: block git commit when a staged SKILL.md or skill part grows past its cap.
#
# Policy: deny when the staged file is over its limit AND longer than the
# previously committed version. This allows reducing an already-over-limit
# file commit by commit without blocking the work, while still catching new
# bloat.
#
# Every gated SKILL.md and skill part has one character cap, which limit_for() holds.
# For why it counts characters and why it has that value, see:
# `docs/design-decisions/skill-character-cap-for-compaction-reinjection.md`
# plan-review/ROUTING.md and pr-description/DEFAULT_TEMPLATE.md keep line caps
# in limit_for(), because their skills Read them at runtime.
#
# Dispatched on every Bash tool call; the internal commit-shape check below is
# the sole dispatch gate. See require-code-review.sh for the same pattern.
# _lib_command_concludes_commit in _lib.sh owns the set of commit verbs that
# arm the gate.
# _lib_staged_length_gate resolves its base the same way
# require-code-review.sh does. For why that base is admissible despite being
# locally forgeable, and its residuals, see:
# `docs/design-decisions/rebase-continue-marker-gate-carveout.md` § "The anchor-admissibility test"
#
# On a machine lacking both timeout(1) and gtimeout(1), _lib_capped runs the
# git calls below uncapped, so a stalled git (locked index, network mount)
# hangs this gate rather than degrading gracefully.
#
# Fail posture: the gate denies when _lib.sh cannot be sourced, when the
# tool-input JSON cannot be parsed, or when the commit shape is undetermined.
# It also denies every commit-concluding call when _lib.sh lacks the character
# unit, since an older _lib.sh would read limit_for()'s character cap as no
# limit and allow every commit.
# It allows when git cannot resolve REPO_ROOT, whether git is absent, errors
# or times out.
#
# Known gap: some git failures or timeouts inside the length check can
# falsely deny a commit that stages an over-limit file.
# A missing awk, grep or wc, or a tr or wc that fails during a character count, makes the check silently allow a commit that grows a file past its limit.
# A stray UTF-8 continuation byte counts as zero characters.
# A commit aimed at another tree with `git -C` or `cd` is length-checked
# against the session's index, so growth in the target tree is silently
# allowed.
# A staged path that git quote-escapes, such as one with non-ASCII
# characters, is silently allowed.
# A symlinked skill part is measured as its link text, not its target's content, and a symlinked `parts/` directory matches no gated path.
# When a merge, rebase, cherry-pick or revert base is computed, a
# content-conflicted path's baseline is the merge-tree blob that holds both
# sides plus conflict-marker lines, so an over-limit resolution that keeps
# both sides can pass.
# When base resolution fails (for example a timeout, a kill, or a missing
# binary), the gate falls back to HEAD, which can be looser than the base
# resolution would have computed.
# _lib_staged_length_gate in _lib.sh owns the failure handling.
#
# The growth-comparison and deny-message logic is shared with
# check-claude-md-length.sh via _lib_staged_length_gate in _lib.sh — this
# file supplies only the staged-path pattern and limit_for.
# The commit-shape check and REPO_ROOT resolution below are duplicated per
# file, not done inside _lib_staged_length_gate.
# For why the commit-shape check stays in the caller, see
# _lib_staged_length_gate's header comment in _lib.sh.

set -uo pipefail

DENY_GATE_LABEL="skill length"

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

# Only gate Bash tool calls.
if [ "$TOOL_NAME" != "Bash" ]; then
  exit 0
fi

# Only gate commands that conclude a commit -- checked here, before
# REPO_ROOT resolution below, so the overwhelming majority of Bash calls
# this hook is dispatched for never spawn a git subprocess at all. Matches
# require-code-review.sh's actual ordering, not just its REPO_ROOT-resolution
# shape. Uses the broad predicate, armed on `git rebase --continue`; see
# `docs/design-decisions/rebase-continue-marker-gate-carveout.md` § "Why `git rebase --continue` is not gated by the marker gates"
# Checked and fail-closed: an undetermined match (sed/tr missing, killed, or
# erroring inside the helper) must not silently let an unscanned commit
# bypass the length check.
_lib_command_concludes_commit "$COMMAND"
GIT_COMMIT_MATCH_STATUS=$?
if [ "$GIT_COMMIT_MATCH_STATUS" -eq 1 ]; then
  exit 0
fi
if [ "$GIT_COMMIT_MATCH_STATUS" -ne 0 ]; then
  emit_deny "could not determine whether this command concludes a commit (status ${GIT_COMMIT_MATCH_STATUS}) — sed/tr may be missing, killed, or errored. Failing closed rather than letting an unscanned git commit bypass the length check."
  exit 0
fi

# Runs before the repo and path filters, so it covers every commit-concluding
# call, including the commit that reverts a mismatched checkout.
# The default expansion keeps a bare read from aborting under `set -u` before the deny.
if [ -z "${_LIB_LENGTH_UNIT_CHARACTERS:-}" ]; then
  emit_deny "_lib.sh does not define the character length unit that limit_for() below uses, so _lib.sh and this hook come from different versions of the checkout. For the recovery, see docs/hooks.md § \"Gate deadlock recovery\" in the claude-config repository; the user, not the agent, pulls a fix or reverts the checkout's change from a separate terminal."
  exit 0
fi

# Resolve the repo from the payload's cwd rather than this hook process's
# ambient cwd, matching require-code-review.sh's shape -- an ambient-cwd
# resolution would let a session whose shell drifted to a different working
# tree of the same repo compare against the wrong tree.
[ -z "$CWD" ] && CWD="$PWD"

REPO_ROOT=$(_lib_capped git -C "$CWD" rev-parse --show-toplevel 2>/dev/null)
if [ -z "$REPO_ROOT" ]; then
  # Not in a git repo — let git surface the error itself
  exit 0
fi

# Each gated path's limit. Listed paths are repo-root-relative.
# A bare number caps lines, and a number plus the unit word caps characters.
limit_for() {
  case "$1" in
    claude-skills/skills/plan-review/ROUTING.md)
      echo 500 ;;
    claude-skills/skills/pr-description/DEFAULT_TEMPLATE.md)
      echo 200 ;;
    *)
      echo "19000 $_LIB_LENGTH_UNIT_CHARACTERS" ;;
  esac
}

# Path prefixes are repo-root-relative:
# - stowed skills: claude-skills/skills/
# - project-scoped plugins: plugins/*/skills/
# - repo-root plugin layouts: skills/*/SKILL.md (marketplace declares "source": "./")
# - project-layer skills: `.claude/skills/**/SKILL.md`, docs/skills.md's
#   documented `<parent>-<project>` composition pattern — live for every
#   stow consumer that adopts it, not a claude-config-internal no-op.
#   Anchored at line start so it cannot also match claude/.claude/skills/
#   (the stowed source tree).
# - stowed skill parts: claude-skills/skills/<skill>/parts/*.md, at the
#   SKILL.md character cap.
# - runtime auxiliary files, matched by exact path in the regex below, each
#   with its line cap in limit_for() above:
#   - plan-review/ROUTING.md
#   - pr-description/DEFAULT_TEMPLATE.md
_lib_staged_length_gate "$REPO_ROOT" '(claude-skills/skills/|plugins/[^/]+/skills/).+/SKILL\.md|^skills/.+/SKILL\.md$|^\.claude/skills/.+/SKILL\.md$|^claude-skills/skills/plan-review/ROUTING\.md$|^claude-skills/skills/pr-description/DEFAULT_TEMPLATE\.md$|^claude-skills/skills/[^/]+/parts/[^/]+\.md$' "one or more skill files grew past their limit. A SKILL.md or skill part is counted in characters over the whole file, frontmatter included. The cap sits a margin below the length at which Claude Code cuts a SKILL.md it re-attaches after a compaction, so a SKILL.md past the cap can lose its later steps."

exit 0
