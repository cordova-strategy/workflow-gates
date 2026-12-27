#!/usr/bin/env bash
# _origin-url-lib.sh — the origin URL parser of require-respond-pr.sh.
#
# Sourced by require-respond-pr.sh once a command is a gated write.
# Not executable on its own; source it, do not invoke it directly.
#
# Provides:
#   PATTERN_REPO_HOST, PATTERN_REPO_SLUG  — the host and owner/repo grammars of an accepted origin URL and of the released form's -R value
#   origin_url_host_owner_repo  — prints HOST/OWNER/REPO for the URL $1, or prints nothing and returns 1 for a URL of neither accepted shape
#     Only the host and slug captures are printed, so URL userinfo cannot reach output.

PATTERN_REPO_HOST='[A-Za-z0-9.-]+'
PATTERN_REPO_SLUG='[A-Za-z0-9._-]+/[A-Za-z0-9._-]+'

origin_url_host_owner_repo() {
  local url="${1%.git}"
  # An authority ends at the first `/`, `?` or `#` (RFC 3986 §3.2), so userinfo holds none of them.
  if [[ "$url" =~ ^(https?|ssh)://([^/@?#]*@)?($PATTERN_REPO_HOST)(:[0-9]+)?/($PATTERN_REPO_SLUG)$ ]]; then
    printf '%s/%s' "${BASH_REMATCH[3]}" "${BASH_REMATCH[5]}"
  elif [[ "$url" =~ ^[^/@:[:space:]]+@($PATTERN_REPO_HOST):($PATTERN_REPO_SLUG)$ ]]; then
    printf '%s/%s' "${BASH_REMATCH[1]}" "${BASH_REMATCH[2]}"
  else
    return 1
  fi
}
