# shellcheck shell=bash
# Sourced by ci-fresh-install.sh.
# Not executable on its own; source it, do not invoke it directly.

# The URL README.md's Quickstart clones, which ci-fresh-install.sh redirects to a bundle of the tested commit.
# shellcheck disable=SC2034 # read by the script that sources this file
CI_README_CLONE_URL="https://github.com/cordova-strategy/workflow-gates.git"

# Text require-code-review.sh's deny reason holds when the staged diff has no review.
CI_GATE_DENY_PHRASE="have not been reviewed"

# Prints the body of the ```bash fence between the "ci-fresh-install: $2" start and end marker lines of the file $1.
# Returns 1 with an "ERROR:" line on stderr unless each marker line appears exactly once, in order, around one non-empty fence and nothing else.
extract_readme_block() {
  local readme="$1" block_name="$2" side marker matches fenced body
  local -A marker_line=()
  if [[ ! -r "$readme" ]]; then
    echo "ERROR: cannot read $readme." >&2
    return 1
  fi
  for side in start end; do
    marker="<!-- ci-fresh-install: $block_name — $side -->"
    matches=$(grep -nFx -- "$marker" "$readme") || matches=""
    if [[ -z "$matches" || "$matches" == *$'\n'* ]]; then
      echo "ERROR: $readme must hold the line '$marker' exactly once." >&2
      return 1
    fi
    marker_line[$side]=${matches%%:*}
  done
  if (( marker_line[start] >= marker_line[end] )); then
    echo "ERROR: in $readme the '$block_name' end marker comes before its start marker." >&2
    return 1
  fi
  fenced=$(sed -n "$(( marker_line[start] + 1 )),$(( marker_line[end] - 1 ))p" "$readme")
  body=${fenced#'```bash'$'\n'}
  body=${body%$'\n''```'}
  if [[ "$fenced" != '```bash'$'\n'*$'\n''```' || "$body" == *'```'* || ! "$body" =~ [^[:space:]] ]]; then
    echo "ERROR: the '$block_name' markers in $readme must wrap one non-empty \`\`\`bash fence and nothing else." >&2
    return 1
  fi
  printf '%s\n' "$body"
}

# Returns 1 when the install log $1 is missing or empty, or holds a warning line.
check_install_log_has_no_warning() {
  local log="$1" warnings
  if [[ ! -s "$log" ]]; then
    echo "ERROR: the install log $log is missing or empty." >&2
    return 1
  fi
  if warnings=$(grep -F -- 'warning:' "$log"); then
    printf 'ERROR: the install log %s holds a warning line:\n%s\n' "$log" "$warnings" >&2
    return 1
  fi
}

# Returns 1 unless the second install's log $1 has no warning, adds or installs nothing,
# and reports both an existing marketplace registration and an installed claude-config plugin.
check_second_install_log() {
  local log="$1" report redone
  check_install_log_has_no_warning "$log" || return 1
  for report in 'already registered' '@claude-config (already installed)'; do
    if ! grep -qF -- "$report" "$log"; then
      echo "ERROR: the second install did not report '$report'." >&2
      return 1
    fi
  done
  if redone=$(grep -F -e '→ adding' -e '→ re-registering' -e '→ installing' "$log"); then
    printf 'ERROR: the second install changed registrations again:\n%s\n' "$redone" >&2
    return 1
  fi
}

# Returns 1 unless the gate hook's stdout $2, for an unreviewed commit in $1, is a deny holding CI_GATE_DENY_PHRASE,
# and its stdout $3, for `git status`, is empty.
check_gate_decisions() {
  local repo="$1" commit_decision="$2" status_decision="$3"
  if [[ -z "$commit_decision" ]]; then
    echo "ERROR: the gate said nothing about an unreviewed git commit in $repo." >&2
    return 1
  fi
  if ! jq -e --arg phrase "$CI_GATE_DENY_PHRASE" \
    '.hookSpecificOutput | .permissionDecision == "deny" and (.permissionDecisionReason | contains($phrase))' \
    <<< "$commit_decision" >/dev/null; then
    echo "ERROR: the gate did not deny the unreviewed commit as expected: $commit_decision" >&2
    return 1
  fi
  if [[ -n "$status_decision" ]]; then
    echo "ERROR: the gate did not stay silent on git status: $status_decision" >&2
    return 1
  fi
}
