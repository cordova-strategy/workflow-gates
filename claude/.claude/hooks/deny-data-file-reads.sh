#!/usr/bin/env bash
# hook-class: gate
# tier-threat-model: cooperative, irreversible
# Gate: deny Claude's Read tool on data-shaped files before their content
# enters the conversation context. A data dump (CSV export, database
# backup, statistical dataset) read into context is PII/PHI exposure.
#
# Opt-in. Dormant unless ~/.claude/data-file-read-guard.md exists as a
# readable regular file. Every stow user gets this hook disabled by
# default; arming it is a deliberate per-machine action. See
# docs/security-hardening.md.
# Once armed, it sources _data-file-lib.sh and denies every Read when that fails or defines no data_file_shape, or when _lib.sh defines no _lib_file_size.
#
# Built-in rules (active once armed) — deny the Read when the target:
#  - has a data-file extension (.csv .tsv .parquet .avro .xlsx .ndjson
#    .jsonl .dump .bak .sqlite .db .dta .sav .pkl), OR
#  - has a name matching `*.jsonl.<suffix>`, the shape of an archived .jsonl
#    copy, OR
#  - sits under a Downloads/ directory (where data dumps tend to land;
#    matched case-sensitively, the OS-conventional capitalization), OR
#  - exceeds 5 MB (a large file of any extension is likely a data dump;
#    Read truncates at 2000 lines but those lines are still PII).
# Every rule above and every configured glob below also judges a symlink's
# resolved target.
# Repo-relative data directories (data/, exports/, dumps/) are deliberately
# NOT built-in: a path component named `data/` is common in ordinary code
# repos and a blanket block would flood false positives. The adopter names
# the specific data directories in data-file-read-guard.md.
#
# Config-file grammar (~/.claude/data-file-read-guard.md): line-based,
# `#` comments and blank lines ignored. Each non-comment line is a path
# glob — an extension as `*.xlsx`, a directory as `**/patient-exports/**`.
# A glob line gets no tilde, `~user` or environment-variable expansion.
# `~/x/*` therefore matches only a path given in `~/` form.
# `$HOME/x/*` matches nothing Read sends.
# Under Claude Code a glob line starting `~/` matches nothing either, because of the `~` expansion noted below.
# To flag a directory, write an absolute glob such as `/path/to/exports/**`,
# or `**/dir/**`, which matches that directory name anywhere.
# An empty file means built-in rules only.
#
# Deny message names the path and the rule that matched.
# Naming the path as given discloses nothing new, because it is a command
# argument already present verbatim in the Read tool call the agent issued.
# The hook denies before the file's content is ever read.
# A symlink's resolved target is also named, which is acceptable because the
# agent can already run `readlink` through Bash.
# A leading `~/` in the path is expanded to `$HOME/` for every built-in rule probe.
# A configured glob judges both the path as given and the expanded path.
# The deny message shows the path as given.
# Claude Code expands `~` before hooks run (hooks reference, "PreToolUse input" section, https://code.claude.com/docs/en/hooks, fetched 2026-12-19), so the `~/` expansion matters only under a harness that passes `~/` through.
# There is no bypass valve in the hook (matches deny-env-reads.sh's posture):
# patient data should not be on a developer machine, and if a file genuinely
# must be inspected that is a deliberate human action outside Claude.
#
# Known gaps (documented, not closed): Bash-based reads (cat/head/grep) and
# prompt-pasted content do not cross the Read tool boundary; a data file
# just under the 5 MB threshold still carries many records. Text a subagent
# returns to its dispatcher is downstream of an uncovered read, not a gap of
# its own. A dispatched general-purpose subagent's own Read is checked (a
# fork is not verified); scope is in
# docs/security-hardening.md § "Limitations".
# The built-in extension rules miss these names, which only the Downloads/,
# 5 MB and config-glob rules can still deny:
#  - A rotated or suffixed copy other than `.jsonl.<suffix>`, such as
#    `export.csv.1` or `dump.parquet.<stamp>`.
#  - A compressed copy, such as `export.csv.gz`.
#  - An uppercase extension, such as `export.CSV`.
# The symlink arm needs a readlink that supports -f (GNU coreutils; see the
# macOS note in deny-env-reads.sh's header).
# An existing symlink that readlink cannot resolve is denied.
# A symlink that readlink cannot resolve and that does not exist (for example
# a loop) gets no resolved-name judgment and is allowed unless another rule
# matches.
# A symlink in an ancestor directory of the path is not resolved.
# The hook's filesystem probes are uncapped, so a hung mount stalls the Read
# until the harness timeout, which denies.
# When both stat forms and wc -c fail on an existing regular file, only the 5 MB size rule is skipped.
# Closing that needs a deny when the size is unknown.
# This hook is a tripwire against the *accidental* Read of a data
# dump — defense-in-depth, not an airtight gate. The airtight control is
# machine segmentation (no PHI on the box), which is policy — see
# docs/security-hardening.md.
#
# Fail-closed on unparseable hook input.

set -uo pipefail

DENY_GATE_LABEL="data-file read"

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

_lib_parse_tool_input_or_deny "could not parse tool-input JSON. Refusing to evaluate the Read under malformed input."

# Defense-in-depth: only act on Read calls. Edit/Write/MultiEdit also carry
# a file_path field; settings.json matches Read, this re-checks it.
if [ "$TOOL_NAME" != "Read" ]; then
  exit 0
fi

[ -z "$FILE_PATH" ] && exit 0

# Opt-in: dormant unless the user-local config file exists as a readable
# regular file. `[ -f ]` rejects a FIFO or device file that would block
# the line-by-line config read below.
# Union, not swap: $(_lib_config_dir)'s copy wins if present, else the legacy $HOME/.claude location -- keeps an already-armed CLAUDE_CONFIG_DIR user's guard live.
# An unresolvable config dir leaves GUARD_FILE at the legacy path; this is an opt-in guard, not a gate, so resolver failure must not disable it.
GUARD_FILE="${HOME}/.claude/data-file-read-guard.md"
if config_dir=$(_lib_config_dir) && [ -f "$config_dir/data-file-read-guard.md" ]; then
  GUARD_FILE="$config_dir/data-file-read-guard.md"
fi
if [ ! -f "$GUARD_FILE" ] || [ ! -r "$GUARD_FILE" ]; then
  exit 0
fi

# Loaded only once armed, so an unarmed gate never depends on the library file being linked.
# A library that loads but defines nothing, such as an empty file, sources cleanly, so the function is checked too.
if ! . "${0%/*}/_data-file-lib.sh" 2>/dev/null || ! declare -F data_file_shape >/dev/null; then
  emit_deny "could not source _data-file-lib.sh. For the recovery, see docs/hooks.md § \"Gate deadlock recovery\" in the claude-config repository; the user, not the agent, runs ./install.sh from the claude-config checkout in a separate terminal only if that runbook says so. Path tried: ${0%/*}/_data-file-lib.sh."
  exit 0
fi

# A _lib.sh that loads without _lib_file_size would leave FILE_SIZE empty and skip the size rule.
if ! declare -F _lib_file_size >/dev/null; then
  emit_deny "_lib.sh defines no _lib_file_size. For the recovery, see docs/hooks.md § \"Gate deadlock recovery\" in the claude-config repository; the user, not the agent, runs ./install.sh from the claude-config checkout in a separate terminal only if that runbook says so. Path tried: ${0%/*}/_lib.sh."
  exit 0
fi

# The shell does not expand a `~/` that arrives inside a quoted argument.
PROBE_PATH="$FILE_PATH"
case "$FILE_PATH" in
  \~/*) PROBE_PATH="${HOME%/}/${FILE_PATH#\~/}" ;;
esac

BASENAME=$(basename -- "$PROBE_PATH")

# --- Leaf symlink resolution ---------------------------------------------
# Resolved once so every rule below judges both the path as given and its
# resolved target. An empty resolution of a nonexistent link (a loop, for
# example) falls through to the rules as a nonexistent path does.
RESOLVED=""
if [ -L "$PROBE_PATH" ]; then
  RESOLVED=$(readlink -f -- "$PROBE_PATH" 2>/dev/null)
  if [ -z "$RESOLVED" ] && [ -e "$PROBE_PATH" ]; then
    emit_deny "Read of '${FILE_PATH}' — the symlink could not be resolved, so its target cannot be judged against the data-file rules. Reading it could pull PII/PHI into Claude's conversation context. (Armed by ~/.claude/data-file-read-guard.md — see docs/security-hardening.md.)"
    exit 0
  fi
fi

JUDGED_PATHS=("$PROBE_PATH")
if [ -n "$RESOLVED" ]; then
  JUDGED_PATHS+=("$RESOLVED")
fi

judged_path_subject() {
  if [ "$1" = "$PROBE_PATH" ] || [ "$1" = "$FILE_PATH" ]; then
    printf '%s' "${2:-the path}"
  else
    printf "the symlink resolves to '%s', which" "$1"
  fi
}

# --- Built-in rule: data-file extension ----------------------------------
DATA_SHAPE=$(data_file_shape "$BASENAME")
DATA_SHAPE_SUBJECT="the ${DATA_SHAPE}"
# A symlink under an innocuous name is judged by its resolved target's name too.
if [ -z "$DATA_SHAPE" ] && [ -n "$RESOLVED" ]; then
  DATA_SHAPE=$(data_file_shape "$(basename -- "$RESOLVED")")
  DATA_SHAPE_SUBJECT="the symlink resolves to '${RESOLVED}', whose ${DATA_SHAPE}"
fi
if [ -n "$DATA_SHAPE" ]; then
  emit_deny "Read of '${FILE_PATH}' — ${DATA_SHAPE_SUBJECT} is a data-file shape that commonly holds PII/PHI. Reading it pulls the records into Claude's conversation context. If a specific file genuinely must be inspected, that is a deliberate human action outside Claude. (Armed by ~/.claude/data-file-read-guard.md — see docs/security-hardening.md.)"
  exit 0
fi

# --- Built-in rule: under a Downloads/ directory -------------------------
for judged_path in "${JUDGED_PATHS[@]}"; do
  case "$judged_path" in
    */Downloads/*)
      emit_deny "Read of '${FILE_PATH}' — $(judged_path_subject "$judged_path") is under a Downloads/ directory, where data dumps and exports tend to land. Reading it risks pulling PII/PHI into Claude's conversation context. (Armed by ~/.claude/data-file-read-guard.md — see docs/security-hardening.md.)"
      exit 0
      ;;
  esac
done

# --- Built-in rule: file size over the threshold -------------------------
# The resolved name is not measured: command substitution strips a trailing
# newline from it, which would name a different file.
if [ -f "$PROBE_PATH" ]; then
  # The resolved target only names the file in the deny message.
  SIZE_JUDGED_PATH="${RESOLVED:-$PROBE_PATH}"
  FILE_SIZE=$(_lib_file_size "$PROBE_PATH")
  if [ -n "$FILE_SIZE" ] && [ "$FILE_SIZE" -gt "$_LIB_SIZE_THRESHOLD_BYTES" ] 2>/dev/null; then
    emit_deny "Read of '${FILE_PATH}' — $(judged_path_subject "$SIZE_JUDGED_PATH" "the file") is ${FILE_SIZE} bytes, over the 5 MB threshold. A large file of any extension is likely a data dump; Read truncates at 2000 lines but those lines are still PII/PHI. (Armed by ~/.claude/data-file-read-guard.md — see docs/security-hardening.md.)"
    exit 0
  fi
fi

# --- Configured path globs from data-file-read-guard.md ------------------
GLOB_JUDGED_PATHS=("${JUDGED_PATHS[@]}")
if [ "$FILE_PATH" != "$PROBE_PATH" ]; then
  GLOB_JUDGED_PATHS+=("$FILE_PATH")
fi

while IFS=$'\t' read -r _lineno line; do
  for judged_path in "${GLOB_JUDGED_PATHS[@]}"; do
    # Each line is a path glob. `case` glob matching treats `*` as matching
    # any character including `/`, so `**` collapses to `*` and a glob like
    # `**/patient-exports/**` matches at any depth.
    # shellcheck disable=SC2254 # $line is an intentional user-authored glob, per
    # the comment directly above. Quoting it forces literal matching and would
    # silently break every wildcard rule in every user's guard file — a false
    # negative on this deny gate. Do not apply ShellCheck's quoting suggestion.
    case "$judged_path" in
      $line)
        emit_deny "Read of '${FILE_PATH}' — $(judged_path_subject "$judged_path") matches the glob '${line}' in ~/.claude/data-file-read-guard.md, a directory or file shape you flagged as holding PII/PHI. (See docs/security-hardening.md.)"
        exit 0
        ;;
    esac
  done
done < <(_lib_config_lines "$GUARD_FILE")

exit 0
