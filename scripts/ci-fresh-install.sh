#!/usr/bin/env bash
# Installs claude-config on a fresh x86_64 Ubuntu with README.md's own command blocks, then checks the result.
# README.md leaves installing Python to the reader, so this script does that itself.
# Run it only in a throwaway container, or in a WSL distro on a throwaway Windows host, because a WSL distro can write its host's drives by default.
# It adds a passwordless-sudo user and installs into that user's HOME.
#
# Usage:
#   ci-fresh-install.sh create-user <bundle>                              (as root)
#   ci-fresh-install.sh run <sha> <claude-version-or-empty> [extra-dir]   (as that user)
#
# <bundle> is a git bundle whose HEAD is <sha>, at an absolute path the user can read.
# An empty version installs the latest Claude Code.
# [extra-dir] repeats the gate check on a repository under that directory.
# README.md is read from the parent of this script's directory.
set -euo pipefail

SCRIPT_DIR=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
# shellcheck source=_ci-fresh-install-lib.sh
. "$SCRIPT_DIR/_ci-fresh-install-lib.sh"

INSTALL_USER=installer

die() {
  echo "ERROR: $*" >&2
  exit 1
}

usage() {
  die "usage: ci-fresh-install.sh create-user <bundle> | run <sha> <claude-version-or-empty> [extra-dir]"
}

create_user() {
  local bundle="$1" user_home
  (( EUID == 0 )) || die "create-user must run as root."
  # The path is written into a quoted git config subsection name, and a relative one would resolve against the clone's cwd.
  [[ "$bundle" == /* && "$bundle" != *[\"\\]* ]] || die "the bundle path must be absolute, without quotes or backslashes: $bundle"
  [[ -r "$bundle" ]] || die "cannot read the bundle $bundle."

  # First, so an existing account stops the script before it changes anything.
  useradd --create-home --shell /bin/bash "$INSTALL_USER"

  # What this script needs beyond README.md's package block.
  apt-get update
  DEBIAN_FRONTEND=noninteractive apt-get install -y sudo ca-certificates
  # sudo's env_reset drops DEBIAN_FRONTEND, so README.md's `sudo apt install` is made non-interactive through debconf itself.
  echo 'debconf debconf/frontend select Noninteractive' | debconf-set-selections

  printf '%s ALL=(ALL) NOPASSWD:ALL\n' "$INSTALL_USER" > "/etc/sudoers.d/$INSTALL_USER"
  chmod 0440 "/etc/sudoers.d/$INSTALL_USER"

  user_home=$(getent passwd "$INSTALL_USER" | cut -d: -f6)
  # Written as text because git may not be installed until README.md's package block runs.
  printf '[url "%s"]\n\tinsteadOf = %s\n' "$bundle" "$CI_README_CLONE_URL" > "$user_home/.gitconfig"
  chown "$INSTALL_USER:" "$user_home/.gitconfig"

  # WSL's /etc/wsl.conf `[user] default` makes the distro start as this user after its next restart.
  if ! grep -qx "default=$INSTALL_USER" /etc/wsl.conf 2>/dev/null; then
    printf '\n[user]\ndefault=%s\n' "$INSTALL_USER" >> /etc/wsl.conf
  fi
}

# A login shell re-reads ~/.profile, so it sees what a user sees after signing in again.
run_in_login_shell() {
  bash --login -eo pipefail "$@" </dev/null
}

# Puts python3 in ~/.local/bin, which a login shell's PATH holds ahead of /usr/bin.
install_python() {
  local found
  [[ "$(uname -m)" == x86_64 ]] || die "the pinned uv release is for x86_64 only: $(uname -m)"
  fetch_pinned_uv "$work_dir" || die "could not get uv $CI_UV_VERSION."
  UV_NO_CONFIG=1 "$work_dir/uv" python install "$CI_PYTHON_VERSION"
  ln -s "python$CI_PYTHON_VERSION" "$HOME/.local/bin/python3"
  found=$(run_in_login_shell -c 'python3 --version')
  [[ "$found" == "Python $CI_PYTHON_VERSION."* ]] || die "python3 in a login shell is not Python $CI_PYTHON_VERSION: $found"
}

run_gate_hook() {
  local hook_command="$1" repo="$2" tool_command="$3"
  jq -n --arg command "$tool_command" --arg cwd "$repo" \
    '{hook_event_name: "PreToolUse", session_id: "ci-fresh-install", cwd: $cwd, tool_name: "Bash", tool_input: {command: $command}}' |
    (cd -- "$repo" && bash --login -c "$hook_command")
}

check_gate() {
  local repo="$1" hook_command commit_decision status_decision
  git init --quiet "$repo"
  printf 'first\n' > "$repo/tracked.txt"
  git -C "$repo" add tracked.txt
  git -C "$repo" -c user.name=ci -c user.email=ci@example.invalid commit --quiet -m initial
  printf 'second\n' >> "$repo/tracked.txt"
  git -C "$repo" add tracked.txt
  # The gate allows when git answers its repository-root lookup with 128, so a repository git rejects fails here with git's own message.
  git -C "$repo" status >/dev/null

  hook_command=$(jq -er '.hooks.PreToolUse[] | select(.matcher == "Bash") | .hooks[].command | select(endswith("/require-code-review.sh"))' "$HOME/.claude/settings.json") ||
    die "$HOME/.claude/settings.json registers no require-code-review.sh hook for Bash."

  # A deny exits 0, so the decision is read from stdout.
  commit_decision=$(run_gate_hook "$hook_command" "$repo" 'git commit -m change') || die "the gate hook failed on git commit."
  status_decision=$(run_gate_hook "$hook_command" "$repo" 'git status') || die "the gate hook failed on git status."
  check_gate_decisions "$repo" "$commit_decision" "$status_decision"
}

run_install() {
  local tested_sha="$1" claude_version="$2" extra_dir="$3"
  local readme="$SCRIPT_DIR/../README.md" clone_dir="$HOME/claude-config"
  local head_sha installed_version final_version clone_real linked resolved marketplaces found extra_repo

  (( EUID != 0 )) || die "run must run as the install user, not root."
  [[ "$tested_sha" =~ ^[0-9a-f]{40}$ ]] || die "not a full commit SHA: $tested_sha"
  [[ -z "$claude_version" || "$claude_version" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || die "not a Claude Code version X.Y.Z: $claude_version"
  [[ -z "$extra_dir" || -d "$extra_dir" ]] || die "no such directory: $extra_dir"

  export DISABLE_AUTOUPDATER=1 CLAUDE_CODE_DISABLE_OFFICIAL_MARKETPLACE_AUTOINSTALL=1

  # Not local, because the EXIT trap reads it after this function returns.
  work_dir=$(mktemp -d)
  trap 'rm -rf -- "$work_dir"' EXIT
  # Extracted before anything is installed, so a broken marker fails at once.
  extract_readme_block "$readme" ubuntu-packages > "$work_dir/packages.sh"
  extract_readme_block "$readme" quickstart > "$work_dir/quickstart.sh"

  echo "=== README.md package block ==="
  run_in_login_shell "$work_dir/packages.sh"
  [[ "$(gh pr checks --help)" == *--json* ]] || die "the installed gh has no 'gh pr checks --json', which ci-watch.sh needs: $(gh --version)"

  echo "=== Python $CI_PYTHON_VERSION ==="
  install_python

  echo "=== Claude Code CLI ==="
  curl -fsSL https://claude.ai/install.sh | bash -s -- ${claude_version:+"$claude_version"}
  if [[ -f "$HOME/.claude/settings.json" && ! -L "$HOME/.claude/settings.json" ]]; then
    die "installing Claude Code wrote a real ~/.claude/settings.json, which stow would refuse to replace."
  fi
  installed_version=$(run_in_login_shell -c 'claude --version')
  if [[ -n "$claude_version" && "$installed_version" != "$claude_version "* ]]; then
    die "asked for Claude Code $claude_version, got: $installed_version"
  fi

  echo "=== README.md Quickstart block ==="
  run_in_login_shell "$work_dir/quickstart.sh" 2>&1 | tee "$work_dir/first-install.log"
  head_sha=$(git -C "$clone_dir" rev-parse HEAD)
  [[ "$head_sha" == "$tested_sha" ]] || die "the clone is at $head_sha, not the tested $tested_sha."
  check_install_log_has_no_warning "$work_dir/first-install.log"

  echo "=== Second ./install.sh ==="
  (cd -- "$clone_dir" && run_in_login_shell -c './install.sh') 2>&1 | tee "$work_dir/second-install.log"
  check_second_install_log "$work_dir/second-install.log"

  echo "=== Checks ==="
  clone_real=$(readlink -f -- "$clone_dir")
  for linked in "$HOME/.claude/settings.json" "$HOME/.claude/skills" "$HOME/.local/bin/cleanup-merged-branches"; do
    [[ -e "$linked" ]] || die "$linked does not exist."
    resolved=$(readlink -f -- "$linked")
    [[ "$resolved" == "$clone_real"/* ]] || die "$linked resolves to $resolved, outside $clone_real."
  done

  marketplaces=$(run_in_login_shell -c 'claude plugin marketplace list --json')
  jq -e --arg path "$clone_real" 'any(.[]; .name == "claude-config" and .path == $path)' <<< "$marketplaces" >/dev/null ||
    die "claude-config is not registered at $clone_real: $marketplaces"

  # An empty environment, so only the interactive shell's rc files can put ~/.local/bin on PATH.
  found=$(env -i HOME="$HOME" PATH=/usr/bin:/bin bash -ic 'command -v cleanup-merged-branches' </dev/null) ||
    die "a new interactive shell does not find cleanup-merged-branches."
  [[ "$found" == "$HOME/.local/bin/cleanup-merged-branches" ]] || die "cleanup-merged-branches resolves to: $found"
  # README.md's package block installs no shfmt, so this is the binary install.sh downloaded.
  found=$(env -i HOME="$HOME" PATH=/usr/bin:/bin bash -ic 'command -v shfmt' </dev/null) ||
    die "a new interactive shell does not find shfmt."
  [[ "$found" == "$HOME/.local/bin/shfmt" ]] || die "shfmt resolves to: $found"
  # The gate check below runs no shfmt, so only this parses with the installed binary.
  found=$(run_in_login_shell -c '. ~/.claude/hooks/_lib.sh && _lib_command_words "git status"') ||
    die "the installed hooks cannot parse a command with shfmt (status $?)."
  [[ "$found" == $'git\nstatus' ]] || die "the installed hooks parsed 'git status' as: $found"

  check_gate "$work_dir/gate-repo"
  if [[ -n "$extra_dir" ]]; then
    extra_repo=$(mktemp -d "$extra_dir/ci-gate.XXXXXX")
    : > "$extra_repo/owner-probe"
    [[ -O "$extra_repo/owner-probe" ]] || die "a new file under $extra_dir is not owned by uid $(id -u), so git would reject the repository."
    check_gate "$extra_repo"
  fi

  final_version=$(run_in_login_shell -c 'claude --version')
  [[ "$final_version" == "$installed_version" ]] || die "Claude Code changed during the run: $installed_version, then $final_version"
  echo "Fresh install checks passed with Claude Code $final_version."
}

case "${1:-}" in
  create-user)
    [[ $# -eq 2 ]] || usage
    create_user "$2"
    ;;
  run)
    [[ $# -eq 3 || $# -eq 4 ]] || usage
    run_install "$2" "$3" "${4:-}"
    ;;
  *) usage ;;
esac
