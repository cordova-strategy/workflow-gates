#!/usr/bin/env bash
# _ascii-blank-lib.sh — ASCII blank stripping for script arguments.
#
# Sourced by resume-context-same-session.sh.
# Not executable on its own; source it, do not invoke it directly.
#
# Provides:
#   strip_ascii_blanks  — trims leading and trailing ASCII blanks (space, tab, newline, carriage return, vertical tab, form feed) from $1 into STRIP_ASCII_BLANKS_RESULT
#     Requires an argument; under set -u a call with none aborts.
#
# The function sets a global instead of printing, so a large argument is never copied through a command substitution.

strip_ascii_blanks() {
  # The set is spelled out, since [[:space:]] follows LC_CTYPE and would give a locale-dependent verdict.
  local ascii_blanks=$' \t\n\r\v\f'
  STRIP_ASCII_BLANKS_RESULT=${1#"${1%%[!"$ascii_blanks"]*}"}
  # The trailing strip costs about the trailing-run length times the total length, so a short body padded with a long run is still slow.
  # The leading strip is quadratic in the leading-run length.
  # A caller accepts that cost unless it bounds the length of each blank run and the total length of the argument.
  # Measured once at about 2 s for 16 KB in total (an 8 KB body plus 8 KB of trailing blanks) under bash 5.3.
  STRIP_ASCII_BLANKS_RESULT=${STRIP_ASCII_BLANKS_RESULT%"${STRIP_ASCII_BLANKS_RESULT##*[!"$ascii_blanks"]}"}
}
