#!/usr/bin/env bash
# hook-class: gate
# tier-threat-model: cooperative
# Gate: block git commit when a staged CLAUDE.md or AGENTS.md grows past its limit.
#
# Policy: deny when the staged file is over its limit AND longer than the
# previously committed version. This allows reducing an already-over-limit
# file commit by commit without blocking the work, while still catching new
# bloat.
#
# Fail posture: fail-closed — parse errors deny the commit. This gate
# enforces a style rule, not a security boundary, but consistent fail-closed
# posture across all gate hooks prevents a whole class of silent-allow
# regressions.
#
# Default limit is 200 lines, matching the Anthropic-documented threshold for
# CLAUDE.md/AGENTS.md files (Claude Code — memory: "Longer files consume more
# context and reduce adherence"). No per-file overrides exist today; the case
# structure is kept so future exceptions can slot in without touching the
# surrounding logic.
#
# Dispatched on every Bash tool call; the internal commit-shape check below is
# the sole dispatch gate. See require-code-review.sh for the same pattern.
# _lib_staged_length_gate resolves its base the same way
# require-code-review.sh does. For why that base is admissible despite being
# locally forgeable, and its residuals, see:
# `docs/design-decisions/rebase-continue-marker-gate-carveout.md` § "The anchor-admissibility test"
#
# On a machine lacking both timeout(1) and gtimeout(1), _lib_capped runs the
# git calls below uncapped, so a stalled git (locked index, network mount)
# hangs this gate rather than degrading gracefully.
#
# The growth-comparison and deny-message logic is shared with
# check-skill-length.sh via _lib_staged_length_gate in _lib.sh — this file
# supplies the staged-path pattern, limit_for, and (unlike
# check-skill-length.sh) the byte-limit constant below. The commit-shape
# check and REPO_ROOT resolution above are duplicated per file (not inside
# _lib_staged_length_gate), matching require-code-review.sh's own ordering:
# the commit-shape check must run before any git subprocess spawns, and
# _lib_staged_length_gate needs REPO_ROOT already resolved as its own first
# argument.
#
# Known gaps:
# - An over-limit commit can pass with no gate message in these cases.
#   A timeout on a repo check, the staged-file list or a staged-file read skips
#   the checks that need that result.
#   A missing `awk` skips the line check.
#   A missing `grep` skips every file.
#   When a merge, rebase, cherry-pick or revert base is computed, a
#   content-conflicted path's baseline is the merge-tree blob that holds both
#   sides plus conflict-marker lines, so an over-limit resolution that keeps
#   both sides passes.
#   When base resolution fails (for example a timeout, a kill, or a missing
#   binary), the gate falls back to HEAD, which can be looser than the base
#   resolution would have computed.
#   The gate reads the repo of the payload's working directory, not the repo a
#   `git -C <dir> commit` or `cd <dir> && git commit` targets.
#   A staged path with non-ASCII characters, which git prints quoted by
#   default, misses the path pattern.

set -uo pipefail

DENY_GATE_LABEL="CLAUDE.md length"

# Byte limit: 31,872 bytes = 31.125 KiB (binary reading), a repo-owned ceiling
# under the 32 KiB Codex project_doc_max_bytes default
# (claude-skills/skills/ai-instruction-and-memory-files/REFERENCES.md's
# "Cross-vendor size table" and "OpenAI" sections; "OpenAI" quotes the vendor).
# Applies to every stow consumer's CLAUDE.md/AGENTS.md, the same scope the
# 200-line check above already has. The 31,872 figure is checked per file, but
# Codex stops adding files once an AGENTS.md chain's combined size reaches that
# 32 KiB default.
# A raise to 32,768 bytes or more needs a new basis, not only a log line below.
#
# Dated log of prior values (one line per raise: date, old value, new value,
# one-line reason, the global CLAUDE.md's byte size at the raise, the margin
# between that size and the new limit, and the margin between the new limit and
# 32,768); append here on every future change.
# 2026-10-17: 25600 -> 30720; the global CLAUDE.md was already over 25600.
# 2026-11-21: 30720 -> 31744; the global CLAUDE.md needed room to state when a test spells out a value instead of importing it.
# 2026-11-24: 31744 -> 31872; the global CLAUDE.md needed room to say a reader receives only what was sent to it, including a dispatcher receiving only a return; the global CLAUDE.md was 31,808 bytes at the raise; 31,872 leaves 64 bytes above that size and 896 bytes below 32,768.
GLOBAL_CLAUDE_MD_BYTE_LIMIT=31872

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

# Per-file limit override. Listed paths are repo-root-relative.
limit_for() {
  case "$1" in
    *)
      echo 200 ;;
  esac
}

# Matches CLAUDE.md and AGENTS.md at the repo root, inside any .claude/
# directory, or at any depth inside a .claude/ directory. Does NOT match
# files in arbitrary subdirectories (e.g. foo/CLAUDE.md) — only root-level
# and .claude/-scoped files.
_lib_staged_length_gate "$REPO_ROOT" '^(CLAUDE\.md|AGENTS\.md|(.*/)?\.claude/(CLAUDE|AGENTS)\.md)$' "one or more files grew past the 200-line or ${GLOBAL_CLAUDE_MD_BYTE_LIMIT}-byte limit." "$GLOBAL_CLAUDE_MD_BYTE_LIMIT"

exit 0
