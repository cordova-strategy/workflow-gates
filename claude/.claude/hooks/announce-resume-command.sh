#!/usr/bin/env bash
# hook-class: informational
# PostToolUse Edit|Write|MultiEdit hook: announces the resume-context
# command for a just-written /handoff or /brief continuity file
# (<config-dir>/handoffs/*-handoff.md, <config-dir>/briefs/*-task.md), on
# systemMessage (engineer) and hookSpecificOutput.additionalContext
# (model).
# This removes the dependency on the authoring model recalling
# handoff/SKILL.md §7 or brief/SKILL.md §7.5.
#
# Includes a session-derived --cwd only when the payload's .cwd sits inside a
# linked worktree (git rev-parse --absolute-git-dir differs from
# --path-format=absolute --git-common-dir).
# On the shell route, a main-tree `.cwd` whose file names no usable target, or an unresolvable `.cwd`, gets the bare command.
# The git -C calls run only after the path glob has matched, each capped
# at 5s via _lib_capped.
# It announces the slash form only when all of these hold:
#   - _lib_resume_context_verdict returns load: the written file's own resume
#     command (_lib_continuity_file_resume_cwd) names this session's linked
#     worktree, or names no --cwd in a main checkout.
#   - The file name is one the slash script accepts: a regular file directly in
#     handoffs/ or briefs/, not a symlink, whose name starts with neither a dash
#     nor a dot.
#   - The name does not start with an @. The slash script accepts one, but the client may treat a leading @ in a slash argument as a file mention.
#     That client behavior is assumed, not observed, and the hook withholds the slash form as a precaution.
#   - The same verdict returns load for the directory /clear would start the next session in: the worktree of an active EnterWorktree binding (_lib_transcript_worktree_binding), else CLAUDE_PROJECT_DIR, the directory the session started in.
# A brief's `load` announce offers a new session before `/clear`, because a brief is work for another session.
# In every other case it announces only the shell command, with one of five reasons:
#   - the session's worktree could not be determined;
#   - a file the slash script refuses by name or cannot list, or whose name starts with an @,
#     given only when the verdict would otherwise be `load`, so an unknown-session reason or a
#     mismatch reason takes precedence over it;
#   - a directory /clear would start the next session in that gets shell from the verdict or could not be determined, given only when the verdict on .cwd is load and the name is accepted;
#   - a linked session whose file does not name this worktree as an absolute --cwd;
#   - a session outside a linked worktree whose file names a target directory
#     (or whose resume target could not be resolved to one directory, which
#     includes a file carrying --cwd text in prose only). That message says
#     "this directory" rather than "this worktree".
# In the last two cases, a usable file target (absolute, allowlisted, and not
# this worktree) becomes the --cwd of the advertised shell command, and the
# reason names it. Without a usable target, the command keeps this worktree's
# --cwd (linked) or has none (outside a linked worktree).
# `systemMessage` puts the announced command alone on its second line in single backticks, not in a fenced block.
# The phone client prefixes every `systemMessage` line, fence lines included (observed once; Claude Code does not document it).
# `additionalContext` is one line telling the model to relay that one route, its command fenced, and run nothing.
# A file-sourced --cwd is the file's own text, not a measurement by this hook,
# and additionalContext labels it so and carries the reason.
# When the --cwd is file-sourced, the command equals the one
# resume-context-same-session.sh prints as SHELL_COMMAND for the same file,
# except that the script spells the target by its canonical path (symlinks and
# `.` and `..` components resolved).
# A session outside a linked worktree is also what a removed or git-refused
# worktree looks like (see _lib_linked_worktree_root), so such a session
# announces /resume-context for a file that names no --cwd only when the verdict also returns load for the directory /clear would start the next session in.
#
# Fail posture: fail-silent, never blocks. Each of the following falls
# through to exit 0 with no output:
#   - missing _lib.sh
#   - a missing or failing _resume-continuity-lib.sh, sourced once the path filter matches
#   - unparseable stdin
#   - a non-matching tool or path
#   - a failed allowlist check
# A capped or erroring git call (_lib_linked_worktree_root exits 1) still
# announces the bare command, without the slash form and with a "worktree
# could not be determined" reason.
# Each of these also announces the shell route, with the post-/clear "could not be determined" reason:
#   - an unreadable or empty transcript, a transcript whose worktree-state lines parse as no top-level record, or a reshaped last worktree-state record;
#   - a transcript grep or jq call that fails or exceeds its 5s cap;
#   - a capped or erroring git call or directory test on the directory /clear would start the next session in.
# PostToolUse cannot deny, so there is nothing to fail closed against.
#
# Each interpolated value (the written file's path, the linked worktree's
# root when present, and the file's own --cwd target when usable) must be
# non-empty and consist only of bytes in [A-Za-z0-9._/@+-], checked by
# _lib_passes_path_char_allowlist in _lib.sh.
# A failing FILE_PATH emits nothing.
# A failing worktree root drops --cwd and the slash form.
# A failing file target is treated as a target that could not be resolved.
# This closes the shell-quoting, terminal-escape, and newline-based
# structural case-glob bypass a tool-supplied path would otherwise open
# (set-session-title-from-branch.sh: 18-23, :151-155).
# It is a structural filter only, not general semantic-content filtering.
# $(...) strips NUL bytes and trailing newlines before the gate, so an
# announced path can differ from the real one.
# No byte outside the allowlist reaches the output either way.
#
# Paired glob sites: the continuity-path case glob below is copied verbatim
# from the `case "$FILE_PATH" in` arm of consume-durable-continuity-file-on-read.sh.
# _lib_collect_pending_continuity_files in _resume-continuity-lib.sh defines the same two globs as the pending set; a glob change reaches it too.
# The suffixes are spelled again in resume-context-same-session.sh's argument matching; a suffix change reaches it too.
# test_continuity_glob_parity.py pins the announce and consume patterns to each other and the helper's pending set to a subset of both.
#
# Known gaps:
#   - A session whose .cwd has drifted out of the worktree where the work
#     lives, writing a file with no usable --cwd, announces a command without
#     that worktree's --cwd, matching a resume launched from the wrong directory.
#   - A config dir or FILE_PATH containing a space produces no announcement at all.
#   - A worktree path containing a space instead drops both --cwd and the
#     /resume-context form, falling back to the bare `resume-context $FILE_PATH`
#     form. The continuity file's own §7/§7.5 text still carries the correct
#     command either way.
#   - Resolving the bare `resume-context` name requires ~/.local/bin on PATH.
#     install.sh manages this for bash/zsh; README documents the manual fish step.
#   - A same-character-set English directive -- a handoff/brief filename, or the
#     file's own --cwd directory, spelled as an instruction using only letters,
#     digits, and the allowed punctuation -- still passes the allowlist and is
#     echoed verbatim into additionalContext. This is a known, accepted residual,
#     not a bug.
#   - A file-sourced --cwd may name any directory made of allowlisted bytes, and the
#     engineer copies the command with it without this hook having checked the directory.
#   - The file's own --cwd is compared raw, with no canonicalization (symlinks and
#     `.` and `..` components), so a non-canonical spelling of this worktree gets the
#     shell-only announce (its reason names that spelling) while /resume-context loads it.
#   - A session whose `.cwd` drifted out of its worktree gets the shell route for a file naming
#     that worktree, because the hook compares the payload `.cwd`, not where the work lives.
#   - On the slash route, a linked handoff gets the no-argument command even when other pending files under 7 days old target the same worktree,
#     so while it stays pending and under 7 days old and one of those files does too, that command lists the candidates and loads none.
#   - After a linked handoff on the slash route leaves pending or is no longer under 7 days old, the no-argument command
#     can load a different file, a brief included, if it is the only pending file under 7 days old that targets the worktree.
#   - A run of the no-argument command that only lists candidates prints no consumed-copy lookup hint, although
#     find-consumed-continuity-file.sh with no argument lists a consumed copy whose index row and file both remain.
#   - The no-argument command selects by the directory the harness runs the skill's injected command in, not the payload .cwd (residual in docs/scripts.md).
#   - The post-/clear directory the slash condition above predicts is observed Claude Code behavior, not documented.
#   - The binding comes from the last top-level worktree-state record in the payload's transcript_path, a format Claude Code does not document.
#   - The hook assumes that file holds this session's own records, written before the hook runs (unverified).
#   - A record whose type Claude Code renames, or writes with other spacing, escapes the fixed-string grep, so it reads as no binding and CLAUDE_PROJECT_DIR decides.
#   - The transcript is scanned whole, so where timeout or gtimeout is on PATH, a transcript too large to scan within the 5s cap gets the shell route, and machine load lowers that size.
#     When neither is on PATH no cap applies, so the scan is bounded only by the harness's own hook timeout.
#   - A session with no active binding (no record, or a null last record) gets the shell route when CLAUDE_PROJECT_DIR is unset, empty, or a directory where the file would not load.
#   - What CLAUDE_PROJECT_DIR holds is unverified for claude --worktree sessions, desktop-app worktree sessions and sessions launched in a worktree nested under the main checkout, so any of them might get the shell route.
#   - Under the Cursor adapter, the slash form needs one of two arms:
#     - A last top-level worktree-state record in Cursor's transcript bound to a directory where the file loads.
#     - No active binding (no record, or a null last record) and a CLAUDE_PROJECT_DIR where the file loads.
#     Both arms need a readable, non-empty transcript_path as their first condition.
#     The adapter's field table, `claude/.claude/scripts/cursor-adapter/field-table.json`, records transcript_path as optional.
#     Cursor's value for CLAUDE_PROJECT_DIR is unverified: its hook environment names the variable, and no value was recorded.
#     The post-/clear premise (that /clear keeps an EnterWorktree binding or returns to the start directory) was observed under Claude Code and is unverified under Cursor.
#     Under the adapter's 10 s deadline the announcement can also be lost, as `docs/cursor-adapter.md` § "Limitations" states.
#     Whether Cursor runs a skill's injected command is unverified, so the announced slash route may load nothing there.
#   - A transcript line from any writer but Claude Code, an agent's own append included, chooses the directory the hook's test -d and git -C rev-parse calls run on.
#     It also sets which route and which shell reason are announced.
#     No text from it reaches either output channel.
#   - Whether Cursor's transcript keeps content the agent only reads inside escaped strings is unverified.
#     Where it does not, forging such a line needs no filesystem access or agent action.
#   - A path component that the filesystem resolves over the network, an automounter hosts map being one example, lets those calls contact a host the path names.
#   - Those calls also set the hook's wall time.
#
# Defense-in-depth: filters tool_name and file_path itself; does not rely
# solely on the settings.json matcher condition.
set -uo pipefail

if ! . "${0%/*}/_lib.sh" 2>/dev/null; then
  exit 0
fi
CONFIG_DIR=$(_lib_config_dir) || exit 0

INPUT=$(cat) || exit 0

TOOL_NAME=$(printf '%s\n' "$INPUT" | _lib_jq -r '.tool_name // empty' 2>/dev/null) || exit 0
case "$TOOL_NAME" in
  Edit|Write|MultiEdit) ;;
  *) exit 0 ;;
esac

FILE_PATH=$(printf '%s\n' "$INPUT" | _lib_jq -r '.tool_input.file_path // empty' 2>/dev/null) || exit 0
[ -n "$FILE_PATH" ] || exit 0

# Glob copy: see "Paired glob sites" in the header.
case "$FILE_PATH" in
  "$CONFIG_DIR"/handoffs/*-handoff.md | "$CONFIG_DIR"/briefs/*-task.md) ;;
  *) exit 0 ;;
esac

_lib_passes_path_char_allowlist "$FILE_PATH" || exit 0

if ! . "${0%/*}/_resume-continuity-lib.sh" 2>/dev/null; then
  exit 0
fi

# Sets RESOLVED_STATE (linked, not-linked or unknown) and RESOLVED_ROOT for DIR.
# Call it directly, not inside $(...), so both globals reach the caller.
resolve_worktree_state() {
  RESOLVED_STATE="unknown"
  RESOLVED_ROOT=""
  if RESOLVED_ROOT=$(_lib_linked_worktree_root "${1-}"); then
    if [ -n "$RESOLVED_ROOT" ]; then
      RESOLVED_STATE="linked"
    else
      RESOLVED_STATE="not-linked"
    fi
  else
    RESOLVED_ROOT=""
  fi
}

PAYLOAD_CWD=$(printf '%s\n' "$INPUT" | _lib_jq -r '.cwd // empty' 2>/dev/null) || exit 0
resolve_worktree_state "$PAYLOAD_CWD"
SESSION_STATE="$RESOLVED_STATE"
WORKTREE_ROOT="$RESOLVED_ROOT"

if [ -n "$WORKTREE_ROOT" ]; then
  RESUME_COMMAND="resume-context --cwd $WORKTREE_ROOT $FILE_PATH"
else
  RESUME_COMMAND="resume-context $FILE_PATH"
fi

FILE_NAME="${FILE_PATH##*/}"
# The slash script refuses a leading-dash argument and lists only _lib_is_pending_continuity_file paths.
# This hook also refuses a leading `@`; the header says why.
SLASH_NAME_ACCEPTED=false
case "$FILE_NAME" in
  -* | @*) ;;
  *)
    if _lib_is_pending_continuity_file "$CONFIG_DIR" "$FILE_PATH"; then
      SLASH_NAME_ACCEPTED=true
    fi
    ;;
esac
FILE_TARGET=$(_lib_continuity_file_resume_cwd "$FILE_PATH")
# The helper already allowlists a usable target. This re-check keeps a helper regression from reaching the command line.
if [ -n "$FILE_TARGET" ] && [ "$FILE_TARGET" != "$_LIB_RESUME_CWD_UNUSABLE" ] \
  && ! _lib_passes_path_char_allowlist "$FILE_TARGET"; then
  FILE_TARGET="$_LIB_RESUME_CWD_UNUSABLE"
fi
FILE_TARGET_USABLE=false
if [ -n "$FILE_TARGET" ] && [ "$FILE_TARGET" != "$_LIB_RESUME_CWD_UNUSABLE" ]; then
  FILE_TARGET_USABLE=true
fi
VERDICT=$(_lib_resume_context_verdict "$SESSION_STATE" "$WORKTREE_ROOT" "$FILE_TARGET")
SCOPE_NAME="this worktree"
[ "$SESSION_STATE" = "linked" ] || SCOPE_NAME="this directory"
PROVENANCE="The command was computed from the resolved config dir and the working directory of this session"

# The engineer runs a handoff's slash route after /clear, so the directory /clear would start the next session in must load the file too.
# A brief takes the same condition by choice.
CLEAR_VERDICT="shell"
CLEAR_STATE="unknown"
CLEAR_DIR_SOURCE=""
if [ "$VERDICT" = "load" ] && [ "$SLASH_NAME_ACCEPTED" = true ]; then
  TRANSCRIPT_PATH=$(printf '%s\n' "$INPUT" | _lib_jq -r 'if (.transcript_path | type) == "string" then .transcript_path else empty end' 2>/dev/null)
  CLEAR_DIR=""
  # The binding reader's stderr stays unredirected on purpose, so its exit-1 cause line can reach a debug log (unverified: docs/design-decisions/skill-review-gate-disarms-on-empty-base-relative-diff.md says an exit-0 hook's stderr goes to the debug log only, and cites no source).
  if BINDING_DIR=$(_lib_transcript_worktree_binding "$TRANSCRIPT_PATH"); then
    if [ -n "$BINDING_DIR" ]; then
      CLEAR_DIR="$BINDING_DIR"
      CLEAR_DIR_SOURCE="binding"
    else
      CLEAR_DIR="${CLAUDE_PROJECT_DIR-}"
      CLEAR_DIR_SOURCE="start"
    fi
  fi
  # git reads a directory that no longer exists as not linked, so such a directory is treated as undetermined.
  if [ -n "$CLEAR_DIR" ] && ! _lib_capped test -d "$CLEAR_DIR" 2>/dev/null; then
    CLEAR_DIR=""
  fi
  resolve_worktree_state "$CLEAR_DIR"
  CLEAR_STATE="$RESOLVED_STATE"
  CLEAR_ROOT="$RESOLVED_ROOT"
  CLEAR_VERDICT=$(_lib_resume_context_verdict "$CLEAR_STATE" "$CLEAR_ROOT" "$FILE_TARGET")
fi

if [ "$VERDICT" = "load" ] && [ "$SLASH_NAME_ACCEPTED" = true ] && [ "$CLEAR_VERDICT" = "load" ]; then
  CMD="/resume-context $FILE_NAME"
  if [ "$SESSION_STATE" = "linked" ]; then
    LOAD_REASON="the file's resume command targets this worktree (\`$WORKTREE_ROOT\`)"
  else
    LOAD_REASON="the file's resume command names no directory, and this session is not in a linked worktree"
  fi
  PROVENANCE="The command names the written file by its file name, and the route compares the working directory of this session, and the directory /clear is expected to start the next session in, with the file's own resume command"
  # _lib_is_pending_continuity_file already fixed the suffix, so the directory alone picks the wording.
  case "$FILE_PATH" in
    "$CONFIG_DIR"/briefs/*)
      LEAD="Resume in a session in $SCOPE_NAME, because $LOAD_REASON. Start a new claude session there, or run /clear in this one once its work is done, then:"
      ROUTE="in a session in $SCOPE_NAME: the engineer starts a new claude session there, or runs /clear in this one once its work is done, then runs \`$CMD\`, because $LOAD_REASON."
      ;;
    *)
      # A command with no file name leaves the model no name to mis-copy.
      if [ "$SESSION_STATE" = "linked" ]; then
        CMD="/resume-context"
        PROVENANCE="The route compares the working directory of this session, and the directory /clear is expected to start the next session in, with the file's own resume command, and the command names no file"
      fi
      LEAD="Resume in this session, because $LOAD_REASON. Run /clear, then:"
      ROUTE="in this session: the engineer runs /clear, then \`$CMD\`, because $LOAD_REASON."
      ;;
  esac
else
  CMD="$RESUME_COMMAND"
  if [ "$SESSION_STATE" = "unknown" ]; then
    REASON="/resume-context cannot confirm this file belongs to this worktree, because this session's worktree could not be determined."
  elif [ "$VERDICT" = "load" ] && [ "$SLASH_NAME_ACCEPTED" != true ]; then
    REASON="/resume-context cannot load this file by name, because the slash form accepts only a regular file directly in handoffs/ or briefs/ whose name does not start with a dash or a dot, and this hook does not announce it for a name starting with an @."
  elif [ "$VERDICT" = "load" ]; then
    # These reasons name no directory, because the predicted one comes from the transcript or the environment.
    if [ "$CLEAR_STATE" = "unknown" ]; then
      REASON="/resume-context cannot confirm this file will load after /clear, because the directory /clear would start this session in could not be determined."
    elif [ "$CLEAR_DIR_SOURCE" = "binding" ]; then
      REASON="/resume-context cannot confirm this file will load after /clear, because this session's transcript shows an active EnterWorktree binding to another directory, which /clear is expected to keep."
    else
      REASON="/resume-context cannot confirm this file will load after /clear, because no active EnterWorktree binding was found in this session's transcript, so /clear is expected to return this session to the directory it started in."
    fi
  else
    if [ "$FILE_TARGET_USABLE" = true ]; then
      CMD="resume-context --cwd $FILE_TARGET $FILE_PATH"
      if [ "$SESSION_STATE" = "linked" ]; then
        MISMATCH_REASON="its resume command targets \`$FILE_TARGET\`, not this worktree (\`$WORKTREE_ROOT\`)"
      else
        MISMATCH_REASON="its resume command targets \`$FILE_TARGET\`, and this session is not in a linked worktree"
      fi
      PROVENANCE="The command was computed from the resolved config dir, except that the --cwd directory comes from the written file's own resume command (it passed the path-character allowlist; this hook did not measure it)"
    else
      if [ "$SESSION_STATE" = "linked" ]; then
        MISMATCH_REASON="its resume command does not name this worktree (\`$WORKTREE_ROOT\`) as an absolute --cwd"
      else
        MISMATCH_REASON="its resume target could not be resolved to one directory, and this session is not in a linked worktree"
      fi
    fi
    REASON="/resume-context cannot confirm this file belongs to $SCOPE_NAME, because $MISMATCH_REASON."
  fi
  LEAD="$REASON Resume outside this session instead, in a new terminal on the machine that holds this file:"
  ROUTE="outside this session: the engineer runs \`$CMD\` in a new terminal on the machine that holds this file. $REASON"
fi
SYSTEM_MESSAGE="$LEAD"$'\n'"\`$CMD\`"

# shellcheck disable=SC2016 # single-quoted on purpose: $system_message and $route are jq --arg bindings, not shell variables; double-quoting would expand them in the shell before jq sees them.
_lib_jq -n --arg system_message "$SYSTEM_MESSAGE" --arg route "$ROUTE" --arg provenance "$PROVENANCE" \
  '{
    systemMessage: $system_message,
    hookSpecificOutput: {
      hookEventName: "PostToolUse",
      additionalContext: ("The resume route for the continuity file just written is " + $route + " " + $provenance + " -- use the command verbatim instead of reconstructing it. Relay this one route and its reason to the engineer with the command alone in its own fenced code block, name no other resume route, and run nothing yourself.")
    }
  }' \
  2>/dev/null || true

exit 0
