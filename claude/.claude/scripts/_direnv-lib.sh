#!/usr/bin/env bash
# _direnv-lib.sh — shared direnv-export helpers.
#
# Sourced by cleanup-merged-branches.sh and ci-watch.sh. Not executable on
# its own; source it, do not invoke it directly.
#
# Provides:
#   direnv_export_bash — print the export script direnv's shell hook would
#                         apply on `cd` into the current directory, or
#                         nothing if direnv isn't installed, the call fails,
#                         or it times out. Each consumer decides what to do
#                         with that output (eval it in its own scope, eval
#                         it inside a subshell to contain the exports,
#                         etc.) — this function only resolves the payload.
#   direnv_probe       — report whether that payload leaves one variable set,
#                         and its value.

# shellcheck source=../hooks/_lib.sh
. "$(dirname "${BASH_SOURCE[0]}")/../hooks/_lib.sh"

direnv_export_bash() {
  command -v direnv >/dev/null 2>&1 || return 0
  local direnv_exports
  # </dev/null: an .envrc that reads stdin would otherwise hang, consuming
  # whatever TTY or pipe the caller's own stdin is attached to.
  # 2>/dev/null: direnv's own diagnostic noise (e.g. an un-`allow`ed .envrc
  # warning) must not be mistaken for the export payload.
  # direnv's stdout carries secret values verbatim — never printed here,
  # and callers must not log it either.
  # direnv export bash is a local, normally-instant operation, so a 5s cap
  # only guards against a stalled .envrc. ci-watch.sh runs unattended via
  # Bash run_in_background, sometimes for hours, with nobody watching to
  # notice a hang. The cap only applies when timeout or gtimeout is on
  # PATH — see cleanup-merged-branches.sh's own _lib_capped call site for
  # the same known gap.
  direnv_exports=$(_lib_capped_for 5 direnv export bash </dev/null 2>/dev/null) || return 0
  printf '%s' "$direnv_exports"
}

# direnv_probe VAR_NAME MODE
#   MODE=ambient      -- eval direnv's payload against the ambient environment
#   MODE=unset-first  -- unset VAR_NAME first, then eval
# Prints "1<value>" to stdout when the payload leaves VAR_NAME set, "0" when
# not. Runs in a subshell so direnv's arbitrary export payload (other
# variables, secret values) never reaches the caller's environment — only
# VAR_NAME's own presence and value escape, via stdout.
# VAR_NAME must be a literal variable name, because `unset "$name"` and
# `${!1+x}` evaluate any subscript it holds.
# Callers must assign the result separately (`x=$(direnv_probe ...)`), never
# via `local x=$(direnv_probe ...)` — `local`'s own always-zero exit status
# would mask the command substitution's.
direnv_probe() {
  local name="$1" mode="$2"
  (
    if [[ "$mode" == unset-first ]]; then
      unset "$name"
    fi
    eval "$(direnv_export_bash)"
    status=$?
    [[ $status -eq 0 ]] || exit "$status"
    # Reads $1, not $name: direnv's payload can assign `name`.
    if [[ -n "${!1+x}" ]]; then
      printf '1%s' "${!1}"
    else
      printf '0'
    fi
  )
}
