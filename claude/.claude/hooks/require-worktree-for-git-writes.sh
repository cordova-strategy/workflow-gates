#!/usr/bin/env bash
# hook-class: gate
# tier-threat-model: cooperative, irreversible
# Gate: require git write operations to happen inside a linked worktree,
# not the main working tree. Three activation markers:
#   - <repo>/.claude/worktree-required  (committed repo sentinel — opt-out has no effect)
#   - ~/.claude/worktree-required       (machine-level personal default)
#   - <repo>/.claude/worktree-optout    (per-repo opt-out of machine default only)
#
# Motivation: concurrent Claude Code sessions on the same working tree can
# race — e.g. one session's `git reset --hard` silently wipes another's
# uncommitted edits. Working in linked worktrees (`git worktree add`)
# isolates each session's state — but only if each session gets its own
# worktree. `_lib_worktree_collision_guard` (see _lib.sh) judges every
# write the full-parsing path resolves into a linked worktree. On the fast
# path below, it also judges any command, read or write, when the session's
# worktree lock is already present. That function's header states when it
# denies. A read is allowed whatever the guard decides, because a fast-path
# guard deny falls through to full parsing, which allows every read. A read
# the hook cannot judge, for example when python3, the parser or the hook's
# session git-dir query fails, is denied instead.
# The guard taking the lock closes the gap where two sessions independently
# anchor into the identical worktree with no isolation between them at all.
# On the full-parsing path only a write can take it. On the fast path a read
# can take it too, by reclaiming a dead holder's lock, or when the lock is
# cleared between the pre-check and the guard's lock-file create. The Known
# gaps below cover both routes.
#
# Threat model: this is a developer-machine guardrail against *accidental*
# main-tree writes, not an adversarial boundary — the agent is cooperative,
# not attacking the gate. When the hook can tell that a git write's effective
# working directory is ambiguous, it denies rather than guesses;
# the fallback (anchor cwd with a separate `cd` call, or work in a worktree)
# is cheap for a cooperative agent.
# The Known gaps below include git writes this hook allows unchecked.
#
# Mechanism: `parse-git-command.py` (co-located) tokenizes the raw command
# with the stdlib shlex module — quote- and heredoc-aware, unlike a
# regex/sed split on the raw string — into an ordered stream of CD and GIT
# records plus any literal global `-C`. This hook threads cwd across the CD
# records and judges each GIT record:
#   - a read-only subcommand (allowlist) is always allowed — cwd is
#     irrelevant, since a read cannot clobber the working tree or index.
#   - a write subcommand is allowed only when its effective cwd resolves,
#     through a plain literal `cd`/`-C` chain, to a linked worktree of this
#     repo. Anything that keeps that resolution from being clean — a cd/-C
#     target needing shell expansion (~, $VAR, $(...), glob), a write inside
#     a subshell/command-substitution/backtick group, a write reached via
#     `||` or `&`, or more than one global `-C` — denies the write when the
#     command is fully parsed, rather than guessing which cwd it would run in.
#     The fast path below skips that parsing (see the `||`/`&` Known gap).
# See parse-git-command.py's module docstring for the exact record grammar.
#
# python3 is a hard precondition for this hook (present or absent is
# checked explicitly below); any parser invocation failure (missing
# binary, missing script, non-zero exit, timeout) denies — a gate must
# fail closed on its own tooling. A command that mentions "git" only
# inside a heredoc body, a quoted string, or backticked/substituted text
# with no real invocation produces empty parser output, which is a
# legitimate, safe "nothing to judge" result and is allowed.
#
# Rollback: a bad parser could deny every main-tree git write, including
# `git pull` (not on the read-only allowlist) — the fix-forward path is
# itself gated. Escape hatch: write `.claude/worktree-optout` (a file
# write, not a git op) or remove the machine-level sentinel, then pull.
#
# Known gaps (what this model does NOT close):
#   - A `git` reached only through an alias, a wrapper script, or another
#     level of indirection this parser cannot see is undecidable — a
#     command containing no literal `git`/`*/git` token produces no GIT
#     record and is allowed, same as any non-git command. A command word
#     supplied by a `$(...)` or backtick substitution in front of a `git` segment is not seen, so
#     `$(echo rm) git --version` is judged on `git --version` alone and allowed.
#   - A write is judged in the directory given by the session's working
#     directory, a `-C` after the `git` word, and a `cd` that is the first word
#     of the command or of a part after `;`, `&&`, `||`, `|` or `&`. A write the
#     command sends to another tree in any other way, the main working tree
#     included, is allowed whenever the judged directory is a linked worktree
#     the collision guard allows. Shapes that do so include:
#     - A `cd` after `then`, `else`, `do`, `{`, `!`, `builtin`, `command` or a
#       `VAR=` prefix, or after a line break that no `;`, `&&`, `||`, `|` or `&`
#       precedes.
#     - A `cd` that leaves the shell's directory unchanged but is still
#       followed: one that `&&` or `||` skips, one in a pipeline, or one sent to
#       the background with `&`.
#     - `pushd`, `env -C`, `env --chdir=`, or a sourced script that changes
#       directory.
#     - `--git-dir`, `--work-tree`, a `GIT_DIR=` or `GIT_WORK_TREE=` assignment,
#       or `-c core.worktree=`.
#     This is permanent debt until an agent is observed attempting a git write
#     through one of these shapes against a checkout holding real work, not a
#     throwaway test repo (docs/hooks.md § "Threat-model tiers").
#   - When the session's working directory is outside every repository, or in
#     a working tree where enforcement is off (such as a linked worktree
#     checked out before its repository committed the enforcement sentinel),
#     the hook allows before parsing.
#     - So a git write the command sends into any other working tree, a main
#       working tree included, goes unjudged, by `cd`, `-C` or any other shape.
#   - The `cd` builtins below that resolve a directory have no timeout,
#     unlike the `_lib_capped` calls, so a path on a stalled network
#     filesystem can hang the hook.
#     - On Claude Code 2.1.295 or later, this hook's `onFailure: "block"`
#       registration makes such a hang block the call once the harness
#       timeout fires.
#     - This is accepted for a developer-machine guardrail.
#   - A newline does not split segments in the parser, so a command followed
#     by a newline and a git write is judged as one segment. After a
#     read-only subcommand or `cd <dir>` the write is never judged.
#   - A same-line heredoc opener drops the rest of that line from the
#     parser's input, so a git write after the opener is never judged
#     (`echo <<X; <write>`, `<<X <write>`, `git status <<X; <write>`).
#   - No cap on the size of the command string handed to the parser —
#     bounded in practice by the 5s parser timeout, not by an explicit
#     size check.
#   - The _lib_capped-wrapped git/python3 calls in this file run
#     uncapped on a machine lacking both timeout(1) and gtimeout(1), so a
#     stalled call (locked index, network mount) hangs this gate rather than
#     degrading gracefully.
#   - A failed or cap-killed repo-root query at the `REPO_ROOT=` line leaves
#     the root empty, so the hook allows the command as if it ran outside a repo.
#     - This holds for any non-zero exit status.
#     - A timeout kill exits 124, 137 or 143.
#     - GNU timeout's own failure exits 125.
#     - git found but not invocable exits 126.
#     - git missing from the hook's PATH exits 127.
#     - So with git missing from the hook's PATH, this hook allows every git
#       write in every enforced repo.
#   - The collision guard's liveness check (`kill -0` on a stored PID) can
#     rarely false-deny if that PID is reused by an unrelated process after
#     the original session exited. For the guard's own lock, the false deny is
#     bounded and self-clearing once the process holding that PID number exits,
#     not closed outright. The guard never clears a lock Claude Code wrote for
#     an `isolation: worktree` subagent, so a deny on one does not clear when
#     that process exits. `_lib_worktree_lock_is_mine` in `_lib.sh` decides
#     which locks reach that check.
#   - A `locked` file write killed mid-write (the 5s `_lib_capped` timeout)
#     can leave a truncated lock. A truncated lock reason that still matches
#     the guard-format regex in `_lib_worktree_lock_pid` (`_lib.sh`) parses and
#     is judged like any other lock. Any other truncation is unparseable and
#     denied, matching the guard's fail-closed default.
#   - A resumed session can be denied a worktree its own earlier process
#     locked, while that process's PID is a live registered Claude Code
#     process, whatever session it runs. See `_lib.sh`'s
#     `_lib_worktree_collision_guard` known-gaps list.
#   - A process can be allowed into a worktree that another process holds.
#     See `_lib.sh`'s `_lib_worktree_collision_guard` known-gaps list.
#   - A dead-PID lock the collision guard detects gets one claim-gated
#     reclaim attempt (`_lib_worktree_reclaim_dead_lock` in `_lib.sh`) before
#     falling back to a deny.
#     - A claim burnt by an interrupted eviction permanently disables
#       auto-eviction for that one lock identity.
#     - The deny then names the manual `git worktree unlock <path>` remedy
#       only while the lock still holds the guard's own reason for the holder
#       diagnosed dead.
#     - Otherwise it defers to the engineer.
#     - See `_lib.sh`'s own Known-gaps list for the full bound.
#   - No worktree hook judges `git worktree unlock`, `git worktree remove -f -f`
#     or `git worktree move -f -f`, which the read-only allowlist admits, or a
#     write to or removal of `<git-dir>/locked`.
#     - A deny's instruction not to unlock the worktree or edit or remove its
#       lock file is therefore advice only.
#     - Git's own refusal to remove or move a locked worktree advises `-f -f`
#       or an unlock.
#     - This is permanent debt until an agent is observed unlocking, or
#       removing or moving with `-f -f`, a worktree whose lock another live
#       process holds.
#   - On a call whose guard allows a write after the pre-check found the lock
#     file absent, this hook sends its note with an allow for the whole command.
#     - So the permission prompt does not stop any other command on that call,
#       before or after the write, an unlock included.
#     - Deny and ask rules still apply to those commands.
#     - Whether that allow also skips the auto-mode classifier is undocumented
#       (docs/design-decisions/code-writer-self-review-send-back.md § "The `allow` on a spent marker").
#     - So in auto mode such a command may get no review beyond deny and ask
#       rules.
#     - That allow is accepted debt, with no issue filed, until a risky command
#       chained on that call is observed (docs/hooks.md § "Threat-model tiers").
#   - The collision guard's liveness check can't distinguish a dead PID from
#     one owned by a different user on a shared machine — out of scope for
#     this guardrail's single-developer-machine threat model.
#   - A non-contention write failure (a permission error, or `bash` missing
#     from PATH) is diagnosed the same as a transient race and told to
#     "retry", which is permanently wrong advice in that case.
#   - The collision guard makes a write into a linked worktree a
#     conditional allow: it depends on _lib_resolve_claude_pid resolving
#     this session's own live pid. Its header in `_lib.sh` names its two
#     sources: a registered ancestor's session file, and the Cursor adapter's
#     session pair. For Claude Code the session file comes from
#     capture-session-id.sh's SessionStart hook, and SessionStart necessarily
#     precedes any PreToolUse in the same session.
#     Reads stay allowed regardless of collision state, except a read full
#     parsing denies (top of this header).
#     The fast path allows such a read unparsed when the guard allows.
#   - A fast-path collision denial falls through to full parsing rather
#     than denying directly, so a denied write now costs roughly double
#     the collision guard's git-subprocess calls plus a python3 spawn
#     versus a single call. Only the already-rare, already-blocked deny
#     path pays this, not the common allow path.
#   - An absent-lock command falls through to full parsing (python3 spawn)
#     for as long as the lock stays absent. For a write, this cost adds to
#     the guard's own acquisition cost rather than replacing it.
#   - The fresh-lock-acquisition `additionalContext` note's own pre-check
#     has a narrow TOCTOU window against the guard's own O_EXCL write. A
#     foreign session winning that race is still denied by the guard's own
#     session_id/pid re-check, so the cost is a wasted pre-check, not a
#     wrong message. On the fast path, this pre-check gates whether the
#     guard runs at all.
#   - The opposite-direction race also exists: a concurrent
#     `git worktree unlock` between the pre-check and the guard's lock-file
#     create causes a real fresh acquisition that gets no message.
#   - A dead holder's lock that the guard reclaims gets no note on either
#     path, because the lock file was present at the pre-check.
#   - The fast path's guard runs only when the lock file is present, so the
#     concurrent-unlock race above and a reclaim are its only routes to
#     taking the lock, for a read as well as a write.
#   - Two near-simultaneous calls from the SAME session (e.g. two parallel
#     subagents sharing this worktree) can both see "unlocked" before
#     either write lands, firing the note twice for one real acquisition.
#     - This applies to the slow path's own pre-check and to
#       require-worktree-for-file-writes.sh's identical-shaped pre-check.
#     - The fast path above emits no note.
#     - The stakes are low, because both calls belong to the same session and
#       the note stays true when reported twice.
#   - That pre-check is a bash builtin `[ -e ... ]` (a single `stat(2)`),
#     not wrapped in `_lib_capped`, because capping it would add a
#     `timeout`+`test` subprocess spawn to the fast path's steady-state
#     case (an already-self-locked worktree), which must stay
#     subprocess-free. A stalled network-mounted worktree path hangs this
#     stat the same way it hangs `cd`.
#   - The slow path defers its note to a single emit after the record loop
#     (see FRESH_LOCK_CONTEXT below), folded into a later deny's reason
#     instead of dropped when one occurs. So a single fresh acquisition
#     isn't dropped by an unrelated later deny in the same command. A
#     command chaining fresh-lock writes into two DIFFERENT worktrees still
#     reports only the later one on an eventual allow, though —
#     FRESH_LOCK_CONTEXT is overwritten per record, not accumulated across
#     worktrees.
#   - A `||`/`&`-chained git write from a worktree with an absent lock
#     denies until this session's first lock acquisition — see
#     docs/design-decisions.md §32.
#     With a lock present that the guard allows, the fast path allows it
#     unparsed if it has no `cd` word, `-C`, `(` or backtick.
#   - A python3-less machine cannot complete a first git operation, read or
#     write, against a never-locked worktree — see
#     docs/design-decisions.md §32.
#   - A python3-less write against an already foreign-locked worktree
#     denies citing python3 rather than the true foreign-lock holder — see
#     docs/design-decisions.md §32.
#
# Scope boundary: `_lib.sh`'s `_lib_split_fragments`/`_lib_extract_git_subcmd`/
# `_lib_fragment_invokes_git` (used by deny-pii-in-commits.sh,
# deny-private-project-refs.sh, require-ready-for-review.sh,
# deny-reviewer-tree-mutation.sh) are NOT reused here.
# - Those hooks judge commit-message/PR-readiness content, or
#   (deny-reviewer-tree-mutation.sh) whether a git subcommand is read-only.
# - None need a resolved cwd target.
# - The heredoc/quote misparse class COMMAND_UNQUOTED's quote-stripping
#   closes rarely bites any of them.
# - Their boolean-fragment-test shape doesn't fit the cwd-threading records
#   this hook needs.
# Two parsers coexist deliberately — a named exception to
# single-source-of-truth, not an oversight.

set -uo pipefail

# Minimal bootstrap so a failed `source` of _lib.sh below can still deny.
# Re-pointed at _lib.sh's _lib_emit_deny immediately after a successful
# source — see _lib_parse_tool_input_or_deny's contract comment in _lib.sh
# for why the full jq-encode-or-hard-block body lives there, not here.
DENY_GATE_LABEL="worktree-enforcement"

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

_lib_parse_tool_input_or_deny "could not parse tool-input JSON. Refusing to evaluate git discipline under malformed input."

# Defensive: prevent GIT_DIR / GIT_WORK_TREE env overrides from making the
# main tree impersonate a linked worktree via rev-parse output.
# HOME is not unset: it comes from the OS user session (trusted), unlike git env vars.
unset GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE

[ -z "$CWD" ] && CWD="$PWD"

# Fast-path: commands that don't mention `git` as a word are not our
# concern. A plain `*git*` substring check false-positives on `.github`,
# `.gitignore`, `github.com`, and similar, blocking harmless reads like
# `ls .github/workflows/`. Require a non-alnum boundary (or string edge) on
# both sides so `git` fires only as a command word.
if ! [[ "$COMMAND" =~ (^|[^[:alnum:]])git([^[:alnum:]]|$) ]]; then
  exit 0
fi

# Find the repo. Outside a git repo, nothing to enforce.
REPO_ROOT=$(cd "$CWD" 2>/dev/null && _lib_capped git rev-parse --show-toplevel 2>/dev/null)
if [ -z "$REPO_ROOT" ]; then
  exit 0
fi

# Three-marker gate: repo sentinel, machine sentinel, per-repo opt-out.
_lib_worktree_enforcement_active "$REPO_ROOT" || exit 0

# "Am I in a linked worktree?" check, and the enforced repo's identity
# anchor for later effective-cwd comparisons. For the main working tree,
# --git-dir and --git-common-dir return the same absolute path. For a
# linked worktree, --git-dir points at <common>/worktrees/<name> while
# --git-common-dir still points at <common> — the same value regardless of
# which worktree of the repo you query it from, which is what makes it a
# reliable identity anchor for "does this other cwd belong to this repo?"
# Both paths come from one rev-parse call (git prints one line per query
# flag, in the order given) rather than two separate subprocess spawns.
{
  read -r SESSION_GIT_DIR_ABS
  read -r REPO_GIT_COMMON_DIR
} < <(cd "$CWD" 2>/dev/null && _lib_capped git rev-parse --absolute-git-dir --path-format=absolute --git-common-dir 2>/dev/null)
if [ -z "${SESSION_GIT_DIR_ABS:-}" ] || [ -z "${REPO_GIT_COMMON_DIR:-}" ]; then
  emit_deny "could not determine git state for the session working directory. Refusing to evaluate git discipline under unresolvable git state."
  exit 0
fi
SESSION_IS_WORKTREE=false
if [ "$SESSION_GIT_DIR_ABS" != "$REPO_GIT_COMMON_DIR" ]; then
  SESSION_IS_WORKTREE=true
fi

# Relocation-aware fast path: already in a linked worktree, and nothing in
# the command could move a write elsewhere, so it is safe without the
# parser. This guard is load-bearing — a worktree session running
# `cd <main-repo> && git reset --hard` must still be caught, so any hint of
# relocation (a `cd` word, a `-C` flag, or a subshell/substitution/backtick
# group) falls through to full parsing regardless of session cwd. The
# check is a deliberately conservative over-approximation — it may route a
# command with no real relocation risk (e.g. `-C` mentioned only in a
# comment string) to the parser too, which just costs a python3 spawn, not
# a false allow. The collision guard below is called only when this
# worktree's lock is already present. When the lock is absent, the guard
# call is skipped and the command falls through to full parsing, where a
# read is allowed with no guard call at all and only a write record
# re-runs the guard.
if $SESSION_IS_WORKTREE; then
  if ! [[ "$COMMAND" =~ (^|[^[:alnum:]_])cd([^[:alnum:]_]|$) ]] \
     && [[ "$COMMAND" != *'-C'* ]] \
     && [[ "$COMMAND" != *'('* ]] \
     && [[ "$COMMAND" != *'`'* ]]; then
    # See _lib_worktree_lock_absent (_lib.sh) for the pre-check contract.
    if ! _lib_worktree_lock_absent "$SESSION_GIT_DIR_ABS"; then
      _lib_worktree_collision_guard "$CWD" "$REPO_GIT_COMMON_DIR" >/dev/null && exit 0
    fi
    # Collision guard denied, or the lock is absent and acquisition is
    # deferred to the slow path. Neither branch can tell read from write
    # without the git subcommand, so this falls through to full parsing.
    # ALLOWED_RE there re-runs the guard only for an actual write record,
    # exempting reads.
  fi
fi

# From here on: the session is in the main tree, the command could
# plausibly relocate a write, or the fast path's own collision-guard call
# denied above (it cannot tell read from write on its own). Parse it
# properly.
PARSER="$(dirname "$0")/parse-git-command.py"
if ! command -v python3 >/dev/null 2>&1; then
  emit_deny "python3 is required to parse this command safely and was not found on PATH. Install python3 (see claude-config README) or run this git operation from inside a linked worktree whose lock this session already holds, where the fast path above does not require python3."
  exit 0
fi

# 5s ceiling matches _lib_jq's and require-plan-review.sh's established
# precedent for local, non-network subprocess calls. Parsing a Bash
# command string is a pure in-memory operation with no I/O, so this leaves
# ample headroom; a cap kill here is treated as a parser failure
# and denies, same as any other non-zero exit.
RECORDS=$(printf '%s' "$COMMAND" | _lib_capped python3 "$PARSER" 2>/dev/null)
PARSER_EXIT=$?
if [ "$PARSER_EXIT" -ne 0 ]; then
  emit_deny "the command parser exited abnormally (exit $PARSER_EXIT) or timed out. Refusing to evaluate git discipline under an unparseable command. If this persists, check that claude/.claude/hooks/parse-git-command.py is present and executable with python3."
  exit 0
fi

# Pulled from _lib.sh.
ALLOWED_SUBCMDS=()
while IFS= read -r subcmd; do
  ALLOWED_SUBCMDS+=("$subcmd")
done < <(_lib_readonly_git_subcmds)
ALLOWED_RE=$(IFS='|'; echo "${ALLOWED_SUBCMDS[*]}")

# Threaded across CD records in order. `resolvable` becomes permanently
# false for the rest of this command once any cd cannot be trusted (an
# in-group cd, or a target needing shell expansion) — a write judged after
# that point is denied regardless of any later cd, since the parser cannot
# tell which cwd it would really run in.
running_cwd="$CWD"
resolvable=true

# Set by the write-allow branch below when its collision-guard call is the
# one that freshly acquired the worktree lock. Deferred to a single emit
# after the loop, not printed inline: a later record in this same command
# can still deny. Interleaving an allow-context payload with a deny
# payload on stdout would produce two concatenated JSON documents instead
# of one parseable envelope.
FRESH_LOCK_CONTEXT=""

# Wraps emit_deny for every call site inside the loop below: a deny here
# exits before the post-loop FRESH_LOCK_CONTEXT emit ever runs, so an
# earlier record's real lock acquisition would otherwise be dropped
# silently. Folds it into the deny reason instead, leaving the reason text
# byte-for-byte unchanged when FRESH_LOCK_CONTEXT is still empty.
emit_deny_folding_fresh_lock_context() {
  local reason="$1"
  if [ -n "$FRESH_LOCK_CONTEXT" ]; then
    reason="$reason $FRESH_LOCK_CONTEXT"
  fi
  emit_deny "$reason"
}

while IFS=$'\x1f' read -r rec_type field1 field2 field3 field4 field5; do
  [ -z "$rec_type" ] && continue
  case "$rec_type" in
    SENTINEL)
      emit_deny_folding_fresh_lock_context "$field1. This is a repo where worktree discipline is active ${_LIB_WORKTREE_REQUIRED_UNION_EXPLANATION}. To exempt this repo from machine-level enforcement, add .claude/worktree-optout. Run git write operations from inside a linked worktree — either change the session cwd into an existing worktree under .claude/worktrees/, or use the EnterWorktree tool."
      exit 0
      ;;
    CD)
      target="$field1"
      in_group="$field3"
      if [ "$in_group" = "1" ] || [ -z "$target" ]; then
        resolvable=false
        continue
      fi
      if $resolvable; then
        # No timeout wrapper here (see header "Known gaps") — cd is a shell
        # builtin, so guarding it would require an extra bash -c layer for a
        # hang scenario (a network-mounted worktree path) this repo's other
        # hooks don't guard against either.
        new_cwd=$(cd "$running_cwd" 2>/dev/null && cd "$target" 2>/dev/null && pwd -P 2>/dev/null)
        if [ -n "$new_cwd" ]; then
          running_cwd="$new_cwd"
        else
          resolvable=false
        fi
      fi
      ;;
    GIT)
      subcmd="$field1"
      c_path="$field2"
      c_status="$field3"
      op="$field4"
      in_group="$field5"

      # Reads are always allowed: they cannot clobber the working tree or
      # index, so cwd, -C, group nesting, and the preceding operator are
      # all irrelevant to the invariant this hook protects.
      if [[ "$subcmd" =~ ^($ALLOWED_RE)$ ]]; then
        continue
      fi

      # Write, and its effective cwd cannot be trusted: a group-scoped
      # write (subshell cd does not affect the parent shell), a write
      # reached only if a preceding command failed (`||`) or backgrounded
      # (`&` — a backgrounded `cd` forks a subshell and never changes the
      # parent shell's cwd either, so a write after `&` cannot trust
      # whatever `running_cwd` currently holds), an unresolved cd earlier
      # in this command, or an unresolved/ambiguous `-C`.
      if [ "$in_group" = "1" ] || [ "$op" = "||" ] || [ "$op" = "&" ] || [ "$c_status" = "UNRESOLVED" ] || ! $resolvable; then
        emit_deny_folding_fresh_lock_context "'git $subcmd' is a write whose effective working directory cannot be safely determined (a cd/-C target needing shell expansion, a write inside a subshell/command-substitution/backtick group, a write reached via '||' or backgrounded with '&', or more than one global -C flag), and this session is running in a repo where worktree discipline is active ${_LIB_WORKTREE_REQUIRED_UNION_EXPLANATION}. To exempt this repo from machine-level enforcement, add .claude/worktree-optout. Run this as a literal 'cd <worktree-path> && git ...' or 'git -C <worktree-path> ...' with a plain path — not a variable, glob, subshell, or backgrounded cd."
        exit 0
      fi

      effective_cwd="$running_cwd"
      case "$c_status" in
        NONE)
          ;;
        LITERAL)
          resolved_c=$(cd "$running_cwd" 2>/dev/null && cd "$c_path" 2>/dev/null && pwd -P 2>/dev/null)
          if [ -z "$resolved_c" ]; then
            emit_deny_folding_fresh_lock_context "'git $subcmd -C $c_path' targets a working directory that does not exist or is unreachable from '$running_cwd'. This is a repo where worktree discipline is active ${_LIB_WORKTREE_REQUIRED_UNION_EXPLANATION}. To exempt this repo from machine-level enforcement, add .claude/worktree-optout."
            exit 0
          fi
          effective_cwd="$resolved_c"
          ;;
        *)
          # UNRESOLVED is already denied above; anything else is a
          # parser/shell contract mismatch this hook has never seen —
          # deny rather than silently treat it as NONE (which would
          # discard a real -C target and judge the write against the
          # wrong cwd).
          emit_deny_folding_fresh_lock_context "'git $subcmd' carries an unrecognized -C status ('$c_status') that this hook does not know how to judge safely. This likely indicates a parser/hook version mismatch. Refusing to evaluate git discipline under an unrecognized record shape."
          exit 0
          ;;
      esac

      # Both queries in one rev-parse call (git prints one line per query
      # flag, in the order given) rather than two separate subprocess spawns.
      eff_git_dir=""
      eff_common_dir=""
      {
        read -r eff_git_dir
        read -r eff_common_dir
      } < <(cd "$effective_cwd" 2>/dev/null && _lib_capped git rev-parse --absolute-git-dir --path-format=absolute --git-common-dir 2>/dev/null)
      if [ -z "$eff_git_dir" ] || [ -z "$eff_common_dir" ] || [ "$eff_common_dir" != "$REPO_GIT_COMMON_DIR" ]; then
        emit_deny_folding_fresh_lock_context "'git $subcmd' targets a working directory outside this repository (or its git state could not be determined), so it cannot be confirmed safe. This is a repo where worktree discipline is active ${_LIB_WORKTREE_REQUIRED_UNION_EXPLANATION}. To exempt this repo from machine-level enforcement, add .claude/worktree-optout."
        exit 0
      fi

      if [ "$eff_git_dir" != "$eff_common_dir" ]; then
        # Linked worktree of this repo — check for a same-worktree
        # collision with another live session before allowing.
        # See _lib_worktree_lock_absent (_lib.sh) for the pre-check contract.
        WAS_UNLOCKED=false
        _lib_worktree_lock_absent "$eff_git_dir" && WAS_UNLOCKED=true
        COLLISION_REASON=$(_lib_worktree_collision_guard "$effective_cwd" "$REPO_GIT_COMMON_DIR") || {
          emit_deny_folding_fresh_lock_context "'git $subcmd' — $COLLISION_REASON. This is a repo where worktree discipline is active ${_LIB_WORKTREE_REQUIRED_UNION_EXPLANATION}."
          exit 0
        }
        if $WAS_UNLOCKED; then
          # Repeats the guard's own root query, so the fallback needs a failure after that query succeeded, such as a cap kill or a worktree removed mid-hook.
          fresh_lock_root=$(_lib_capped git -C "$effective_cwd" rev-parse --show-toplevel 2>/dev/null) || fresh_lock_root="$effective_cwd"
          FRESH_LOCK_CONTEXT=$(_lib_worktree_fresh_lock_note "Running 'git $subcmd'" "$fresh_lock_root")
        fi
        continue
      fi

      emit_deny_folding_fresh_lock_context "'git $subcmd' is not on the read-only allowlist, and this write targets the MAIN working tree of a repo where worktree discipline is active ${_LIB_WORKTREE_REQUIRED_UNION_EXPLANATION}. To exempt this repo from machine-level enforcement, add .claude/worktree-optout. Run git write operations from inside a linked worktree — run ~/.claude/scripts/worktree-ensure.sh '<branch>' as the whole Bash command, with the Bash tool call's timeout parameter set to its maximum, typing the branch name in place of <branch> inside the quotes, and make the step it prints your next call. Branch names use only ASCII letters, digits, ., _, / and -; rewrite a name outside that set instead of quoting around it. If that script does not exist, tell the engineer to re-run ./install.sh. See claude-config README 'Worktree enforcement' for details.$(_lib_stray_marker_hint "$REPO_ROOT")"
      exit 0
      ;;
    *)
      # Unrecognized record type — a future parser change added a record
      # kind this hook doesn't know how to judge, or the wire format got
      # corrupted in transit. Deny rather than silently skip the record:
      # an unjudged record could represent a real git write.
      emit_deny_folding_fresh_lock_context "received an unrecognized record type ('$rec_type') from the command parser. This likely indicates a parser/hook version mismatch. Refusing to evaluate git discipline under an unrecognized record shape."
      exit 0
      ;;
  esac
done <<< "$RECORDS"

if [ -n "$FRESH_LOCK_CONTEXT" ]; then
  _lib_emit_allow_with_context "$FRESH_LOCK_CONTEXT"
fi
exit 0
