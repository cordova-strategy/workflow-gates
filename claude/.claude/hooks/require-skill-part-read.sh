#!/usr/bin/env bash
# hook-class: gate
# tier-threat-model: cooperative
set -uo pipefail
# PreToolUse(Bash): denies a command that records a code-review round until the asking context has Read every
# part file of the code-review skill. track-skill-part-reads.sh records the Reads.
# Rationale and recovery: docs/design-decisions/gated-skill-parts.md.
#
# Gated: `review-ledger.sh append`, and `marker.sh write` of `code-review`, `cumulative-review` or `review-pr`.
# A part is `<config dir>/skills/code-review/parts/<NAME>.md`, with `<NAME>` matching `[A-Z][A-Z0-9_]*`.
# While that directory holds no part, every command passes.
# The skill's parts directory and the four actions are named in this file, so gating another skill edits it.
# Every stow consumer gets this gate and its recorder.
#
# Tier rationale:
# - The gate guards a cooperative agent's skip.
# - A bypass leaves an under-informed review that later rounds can still catch.
# - A `review-pr` pass puts third-party PR content in the agent's context. The gate does not defend against
#   steered input, which is an accepted risk.
# - Findings post only on the human's explicit approval.
#
# Liveness:
# - For a payload parsed with a valid session id and context id, a whole-file Read the recorder observes
#   clears every deny.
# - The `SKILL.md` path a deny names first is advisory. The gate neither credits it nor checks that it exists.
#
# Fail posture:
#   Condition                                                          | Result
#   empty stdin, malformed JSON, non-object tool_input, missing        | deny, as every gate does, naming no file
#     _lib.sh, or a missing or cap-killed jq while parsing             |
#   tool name other than Bash                                          | allow
#   command names neither script                                       | allow
#   config dir unresolvable                                            | allow
#   part file unreadable or not a regular file                         | that part skipped, one stderr line
#   no readable part file                                              | allow
#   every matcher call returns 1                                       | allow
#   no matcher call returns 0 and one or more returns 2                | allow, one stderr line
#   gated command, readable part, unusable session_id or agent_id      | deny: stop and report, naming no file
#   credit dir cannot be created or written, or a symlink on the path  | allow, one stderr line
#     to a listed part's credit file                                   |
#   every part credited                                                | allow
#   otherwise                                                          | deny: SKILL.md, then each unread part
#
# Known gaps:
# - A wrapper such as `bash -c` hides the call, because the command word reads as the wrapper.
# - So does any grouping, brace expansion or indirection that command-text matching misses.
# - A reserved word or `{` ahead of the call hides it (`then`, `do`, `if`, `!`).
# - A call after a bare `&` hides it, because `_lib_split_fragments` leaves `&` unsplit (GH-1063).
# - A wrapped call directly below a line ending in a backslash that does not continue (a comment, or `\\`) passes.
# - A `marker.sh write` that spells a closing name other than literally passes. The marker-script shape gate
#   denies it only in a command starting with the script's path.
# - A round that ends with no ledger append and no marker write is never checked.
# - A fork or nested session whose payload lacks `agent_id` reads as `main`.
# - An agent may Read a part and ignore it.
# - The `SKILL.md` Read the deny asks for is not enforced.
# - A credited Read may have returned no content, an unchanged-file stub included.
# - Any agent can write credit files through Write, Edit or Bash.
# - Credit keys on a path suffix, so a Read of a stale worktree or scratch copy credits.
# - Editing a part does not expire its credit.
# - A compaction whose credit clear failed leaves the credit.
# - A Read result evicted from context without a compaction keeps its credit, because no hook event reports
#   it. Whether eviction follows idle time, or happens past 200,000 tokens or under Cursor, is unmeasured.
# - Accepted: a conversation rewound, or resumed from an earlier message, to before a part's Read keeps that
#   credit where the session id is kept. The cost is the under-informed round the tier already tolerates.
#   Whether either feature keeps the id or fires SessionStart is unmeasured.
# - Compaction, `/clear`, resume and id behavior were measured in headless sessions only.
# - Under Cursor, a call that carries `parent_agent_id` shares its parent's credit.
# - Under Cursor, credit survives a compaction.
# - Under Cursor, a ranged Read credits as whole, because the payload carries neither `offset` nor `limit`.
# - Under Cursor, neither this gate nor the recorder has been seen to receive a payload in a live host.
#   On the one host observed, one session's diagnostic hook and log show how a payload is delivered on
#   `beforeSubmitPrompt`, infer it for `sessionStart` and `preToolUse` (this gate's event), and do not
#   establish it for `postToolUse` (the recorder's).
# - Under Cursor with no adapter installed, every call passes, because the imported copy sees tool name `Shell`.
# - A harness that stops delivering PostToolUse Read events, or sends a `session_id` or non-empty `agent_id`
#   that fails validation, or a recorder that cannot run, denies every gated action until fixed.

DENY_GATE_LABEL="skill-part-read"

# Minimal bootstrap so a failed `source` of _lib.sh below can still deny.
emit_deny() {
  printf 'Blocked by %s gate: %s\n' "$DENY_GATE_LABEL" "$1" >&2
  exit 2
}

if ! . "${0%/*}/_lib.sh" 2>/dev/null; then
  # False positive: shellcheck's static pass doesn't model this stub-then-
  # override redefinition, which resolves correctly at call time (see
  # _lib.sh's _lib_emit_deny comment). Moving the definition after the call
  # would defeat the bootstrap's job of covering a failed source.
  # shellcheck disable=SC2218
  emit_deny "could not source _lib.sh. For the recovery, see docs/hooks.md § \"Gate deadlock recovery\" in the claude-config repository; the user, not the agent, runs ./install.sh from the claude-config checkout in a separate terminal only if that runbook says so."
fi
emit_deny() { _lib_emit_deny "$1"; }

_lib_parse_tool_input_or_deny "could not parse tool-input JSON."

[ "$TOOL_NAME" = "Bash" ] || exit 0

# The shell deletes a backslash-newline pair, so a call broken across lines is matched joined.
BACKSLASH_NEWLINE=$'\\\n'
COMMAND_JOINED=${COMMAND//"$BACKSLASH_NEWLINE"/}
case "$COMMAND_JOINED" in
  *marker.sh* | *review-ledger.sh*) ;;
  *) exit 0 ;;
esac

# The parts are listed before any matcher call, so a command costs no matching while no part exists.
CONFIG_DIR=$(_lib_config_dir) || exit 0
# Lexical paths: the deny names them, and the recorder credits by the same suffix.
SKILL_DIR="$CONFIG_DIR/skills/code-review"
PARTS_DIR="$SKILL_DIR/parts"

# Each character is listed, because a range can widen past ASCII under a collating locale.
PART_FILE_NAME_REGEX='^[ABCDEFGHIJKLMNOPQRSTUVWXYZ][ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_]*\.md$'
PART_NAMES=()
for part_path in "$PARTS_DIR"/*.md; do
  part_name="${part_path##*/}"
  [[ "$part_name" =~ $PART_FILE_NAME_REGEX ]] || continue
  if [ ! -f "$part_path" ] || [ ! -r "$part_path" ]; then
    printf 'require-skill-part-read: skipping %s, not a readable regular file\n' "$part_path" >&2
    continue
  fi
  PART_NAMES+=("$part_name")
done
[ "${#PART_NAMES[@]}" -gt 0 ] || exit 0

# The raw text is matched too, because a comment ending in a backslash does not continue onto the next line.
COMMAND_TEXTS=("$COMMAND")
[ "$COMMAND_JOINED" = "$COMMAND" ] || COMMAND_TEXTS+=("$COMMAND_JOINED")

MATCHER_FAILED=false
command_invokes() {
  local command_text status
  for command_text in "${COMMAND_TEXTS[@]}"; do
    _lib_command_invokes_tool_subcmd "$command_text" "$@"
    status=$?
    [ "$status" -ne 0 ] || return 0
    [ "$status" -ne 2 ] || MATCHER_FAILED=true
  done
  return 1
}

if ! command_invokes review-ledger.sh append &&
  ! command_invokes marker.sh write code-review &&
  ! command_invokes marker.sh write cumulative-review &&
  ! command_invokes marker.sh write review-pr; then
  # A failed match allows, because no Read could clear a deny made on it.
  if $MATCHER_FAILED; then
    printf 'require-skill-part-read: command matcher failed (status 2); allowing\n' >&2
  fi
  exit 0
fi

CONTEXT_ID="${AGENT_ID:-main}"
if ! _lib_valid_session_id_component "$SESSION_ID" || ! _lib_valid_session_id_component "$CONTEXT_ID"; then
  emit_deny "the payload carries no usable session or context id, so no Read can be credited; stop and report this deny to the engineer."
  exit 0
fi

CREDIT_ROOT="$CONFIG_DIR/.skill-part-reads.d"
CREDIT_DIR="$CREDIT_ROOT/$SESSION_ID/$CONTEXT_ID/code-review"

# The recorder cannot credit into a directory it cannot write, so no Read could clear a deny here.
allow_unwritable_credit_dir() {
  printf 'require-skill-part-read: %s at %s; allowing\n' "$1" "$CREDIT_DIR" >&2
  exit 0
}

CREDIT_PATH_ENTRIES=("$CREDIT_ROOT" "$CREDIT_ROOT/$SESSION_ID" "$CREDIT_ROOT/$SESSION_ID/$CONTEXT_ID" "$CREDIT_DIR")
for part_name in "${PART_NAMES[@]}"; do
  CREDIT_PATH_ENTRIES+=("$CREDIT_DIR/$part_name")
done
# The recorder refuses to write through a symlink, so the gate applies the same refusal first.
for entry in "${CREDIT_PATH_ENTRIES[@]}"; do
  [ ! -L "$entry" ] || allow_unwritable_credit_dir "symlink on the credit path"
done

mkdir -p "$CREDIT_DIR" 2>/dev/null
if [ ! -d "$CREDIT_DIR" ] || [ ! -w "$CREDIT_DIR" ] || [ ! -x "$CREDIT_DIR" ]; then
  allow_unwritable_credit_dir "cannot create or write the credit directory"
fi

# An entry of the part's name credits it whatever its type, so an entry the recorder cannot write over
# never leaves a part uncreditable.
UNREAD_PART_LINES=""
for part_name in "${PART_NAMES[@]}"; do
  if [ ! -e "$CREDIT_DIR/$part_name" ]; then
    UNREAD_PART_LINES+="- $PARTS_DIR/$part_name"$'\n'
  fi
done
[ -n "$UNREAD_PART_LINES" ] || exit 0

emit_deny "this round's step order is $SKILL_DIR/SKILL.md. Read that file whole first if the skill's step order is not in your context, because the skill's text may no longer be there.
These parts govern this action, and this context has not Read them:
${UNREAD_PART_LINES}
1. Read each listed part now with the Read tool, whole, with no offset or limit, because a Bash read does not count, then retry.
2. If the retry's deny lists the same parts again, the recorder is not crediting, so stop and report this deny to the engineer.
3. Do not write under .skill-part-reads.d, and do not write a marker by hand.
4. A subagent's credit is its own, and its parent's reads do not count."

exit 0
