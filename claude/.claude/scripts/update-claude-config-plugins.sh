#!/usr/bin/env bash
# update-claude-config-plugins.sh — diff and interactively update @claude-config plugins.
#
# Refreshes the claude-config marketplace, identifies installed plugins whose
# version lags the marketplace's latest, and offers to update them one by one.
# Scope is limited to @claude-config plugins: they carry real semver in plugin.json
# (enforced by the plugin-semver plugin), making the version comparison clean.
# Other marketplaces use sha-pinned refs with no comparable semver — out of scope.
#
# An install that Claude Code reads straight from its marketplace folder is never
# offered for update. If that folder is a git checkout whose current branch tracks
# origin's default branch, the script fast-forwards it without a prompt, even with no
# TTY; on any other branch, or with origin/HEAD unset or dangling, it does not pull and exits 1.
# settings.json makes an agent ask for permission to run this script by command name or
# ~/.claude/scripts/ path. --dry-run skips the fast-forward.
#
# Project- and local-scope plugin entries are filtered to those installed in the
# current project root; user-scope entries are shown regardless of cwd.
# Pass --all-projects to sweep project- and local-scope entries across every repo
# the active account records instead. Either way, a project- or local-scope
# update is applied by cd-ing into the entry's own project root, since the claude
# CLI has no cwd-override flag.
#
# Usage:
#   update-claude-config-plugins.sh
#   update-claude-config-plugins.sh --dry-run
#   update-claude-config-plugins.sh --yes
#   update-claude-config-plugins.sh --dry-run --yes
#   update-claude-config-plugins.sh --all-projects --yes
#
# Exit codes:
#   0  success (including no-op)
#   1  prerequisite error (marketplace not configured, CLI unavailable);
#      also set post-hoc if the folder pull is refused or fails, or any update fails or is skipped
#   2  bad arguments

set -euo pipefail

# shellcheck source=../hooks/_lib.sh
. "$(dirname "${BASH_SOURCE[0]}")/../hooks/_lib.sh"

# ---------------------------------------------------------------------------
# Argument validation
# ---------------------------------------------------------------------------

usage() {
  echo "Usage: $(basename "$0") [--dry-run] [--yes] [--all-projects]" >&2
}

DRY_RUN=0
ASSUME_YES=0
ALL_PROJECTS=0
while [ "$#" -gt 0 ]; do
  case "$1" in
    --dry-run)      DRY_RUN=1 ;;
    --yes)          ASSUME_YES=1 ;;
    --all-projects) ALL_PROJECTS=1 ;;
    *)              usage; exit 2 ;;
  esac
  shift
done

# ---------------------------------------------------------------------------
# Project root — used to filter project- and local-scope entries to the current repo
# ---------------------------------------------------------------------------

PROJECT_ROOT=$(git rev-parse --show-toplevel 2>/dev/null || pwd)

# Project and local entries both carry a projectPath; user entries do not.
is_project_bound_scope() {
  [ "$1" = "project" ] || [ "$1" = "local" ]
}

# ---------------------------------------------------------------------------
# Step 1: Verify claude-config marketplace is configured; capture installLocation
# ---------------------------------------------------------------------------
# Done before the refresh so a missing marketplace reports cleanly rather than
# as a failed marketplace-update call.

MARKETPLACE_LIST_JSON=$(claude plugin marketplace list --json 2>/dev/null) || {
  echo "ERROR: 'claude plugin marketplace list --json' failed. Is the claude CLI available?" >&2
  exit 1
}

INSTALL_LOCATION=$(echo "$MARKETPLACE_LIST_JSON" | python3 -I -c "
import json, sys
entries = json.load(sys.stdin)
for e in entries:
    if e.get('name') == 'claude-config':
        loc = e.get('installLocation', '')
        if loc:
            print(loc)
        sys.exit(0)
" 2>/dev/null || true)

if [ -z "$INSTALL_LOCATION" ]; then
  echo "ERROR: The claude-config marketplace is not configured." >&2
  echo "Add it first: claude plugin marketplace add <source> --name claude-config" >&2
  exit 1
fi

# ---------------------------------------------------------------------------
# Step 2: Read installed plugins
# ---------------------------------------------------------------------------

INSTALLED_LIST_JSON=$(claude plugin list --json 2>/dev/null) || {
  echo "ERROR: 'claude plugin list --json' failed." >&2
  exit 1
}

# Counted before the project filter, so the folder is pulled from any directory.
IN_PLACE_COUNT=$(echo "$INSTALLED_LIST_JSON" | python3 -I -c "
import json, sys
entries = json.load(sys.stdin)
print(sum(1 for e in entries if e.get('id','').endswith('@claude-config') and e.get('readFromFolder')))
" 2>/dev/null || echo 0)

# ---------------------------------------------------------------------------
# Step 3: Fast-forward the folder that in-place installs load from
# ---------------------------------------------------------------------------
# Runs before the versions are read, so copied installs compare against the pulled ones.

PULL_FAILED=0

folder_git() {
  git -C "$INSTALL_LOCATION" "$@"
}

# ./install.sh links these directories' entries one at a time.
stowed_entries() {
  folder_git ls-tree --name-only "$1" -- claude/.claude/ claude/.local/bin/ | sort
}

pull_marketplace_folder() {
  local old_head new_head branch default_branch default_ref upstream_ref
  local -a new_entries

  # Inherited repository variables would override `git -C`.
  unset GIT_DIR GIT_WORK_TREE GIT_COMMON_DIR GIT_INDEX_FILE

  # The prefix is empty only at the top level, so an outer repository is never pulled.
  if [ "$(folder_git rev-parse --is-inside-work-tree --show-prefix)" != "true" ] ||
    ! old_head=$(folder_git rev-parse --verify --quiet HEAD); then
    echo "Not pulled: ${INSTALL_LOCATION} could not be confirmed as the top level of a git checkout with a commit; any git error is above. Update it yourself, then restart Claude Code or run /reload-plugins in each open session."
    return 0
  fi
  # Pulling a branch other than the default could put unmerged hooks and settings live.
  default_branch=$(_lib_default_branch_from_origin_head "$INSTALL_LOCATION" || true)
  default_ref=${default_branch:+refs/remotes/origin/${default_branch}}
  upstream_ref=$(folder_git rev-parse --verify --quiet --symbolic-full-name '@{upstream}' || true)
  if [ -z "$default_ref" ] || [ "$upstream_ref" != "$default_ref" ]; then
    echo "ERROR: Not pulled: ${INSTALL_LOCATION}. The checked-out branch's upstream is ${upstream_ref:-missing}; the remote's default branch (origin/HEAD) is ${default_ref:-missing}. Check out a branch that tracks the remote's default branch, or pull by hand." >&2
    if [ -z "$default_ref" ]; then
      echo "To set origin/HEAD, run git remote set-head origin --auto in that folder." >&2
    fi
    PULL_FAILED=1
    return 0
  fi
  if [ "$DRY_RUN" -eq 1 ]; then
    echo "Dry run: would run git pull --ff-only in ${INSTALL_LOCATION}. The versions below are compared against the folder as it is now."
    return 0
  fi

  echo "Pulling ${INSTALL_LOCATION}..." >&2
  # --no-rebase stops pull.rebase from refusing a dirty checkout; --no-autostash stops any stashing.
  # With no TTY, nobody may be there to answer a prompt.
  # An ssh prompt on a controlling terminal and a credential helper's own dialog are not covered.
  if ! (
    if [ ! -t 0 ]; then
      export GIT_TERMINAL_PROMPT=0 SSH_ASKPASS='' GIT_ASKPASS=''
    fi
    folder_git pull --quiet --ff-only --no-rebase --no-autostash
  ); then
    echo "ERROR: git pull --ff-only failed in ${INSTALL_LOCATION}; git's message is above." >&2
    PULL_FAILED=1
    return 0
  fi
  new_head=$(folder_git rev-parse HEAD)
  branch=$(folder_git branch --show-current)

  if [ "$new_head" = "$old_head" ]; then
    echo "${INSTALL_LOCATION} is already current at $(folder_git rev-parse --short HEAD) on branch ${branch}."
    return 0
  fi
  echo "Pulled ${INSTALL_LOCATION} from $(folder_git rev-parse --short "$old_head") to $(folder_git rev-parse --short "$new_head") on branch ${branch}."
  echo "Restart Claude Code or run /reload-plugins in each open session to load plugin changes. README.md \"Updating after git pull\" in that folder lists what else a pull can need."

  mapfile -t new_entries < <(comm -13 <(stowed_entries "$old_head") <(stowed_entries "$new_head"))
  if [ "${#new_entries[@]}" -gt 0 ]; then
    echo "These new entries need ./install.sh run in ${INSTALL_LOCATION}:"
    printf '  %s\n' "${new_entries[@]}"
  fi
}

if [ "$IN_PLACE_COUNT" -gt 0 ]; then
  echo "This account has ${IN_PLACE_COUNT} @claude-config install(s) recorded as loading straight from ${INSTALL_LOCATION}, so they need no plugin update. One pull of that folder serves every account that reads it; other accounts' copied installs need their own run."
  pull_marketplace_folder
fi

# ---------------------------------------------------------------------------
# Step 4: Refresh the marketplace so installLocation reflects the latest
# ---------------------------------------------------------------------------

echo "Refreshing claude-config marketplace..." >&2
claude plugin marketplace update claude-config >/dev/null 2>&1 || {
  echo "WARNING: marketplace refresh failed; version data may be stale." >&2
}

# ---------------------------------------------------------------------------
# Step 5: Build latest-version map from the marketplace's plugin.json files
# ---------------------------------------------------------------------------

MARKETPLACE_MANIFEST="${INSTALL_LOCATION}/.claude-plugin/marketplace.json"

if [ ! -f "$MARKETPLACE_MANIFEST" ]; then
  echo "ERROR: marketplace manifest not found at ${MARKETPLACE_MANIFEST}" >&2
  exit 1
fi

declare -a PLUGIN_NAMES=()
declare -a PLUGIN_LATEST=()
declare -a PLUGIN_DESC=()

while read -r plugin_name plugin_source_rel; do
  [ -z "$plugin_name" ] && continue
  plugin_json="${INSTALL_LOCATION}/${plugin_source_rel}/.claude-plugin/plugin.json"
  if [ ! -f "$plugin_json" ]; then
    continue
  fi
  parsed=$(python3 -I -c "
import json, sys
with open(sys.argv[1]) as f:
    d = json.load(f)
version = d.get('version', '')
desc = d.get('description', '').replace('\n', ' ')
print(version)
print(desc)
" "$plugin_json" 2>/dev/null || true)
  plugin_version=$(printf '%s' "$parsed" | sed -n '1p')
  plugin_desc=$(printf '%s' "$parsed" | sed -n '2p')
  if [ -n "$plugin_version" ]; then
    PLUGIN_NAMES+=("$plugin_name")
    PLUGIN_LATEST+=("$plugin_version")
    PLUGIN_DESC+=("$plugin_desc")
  fi
done < <(python3 -I -c "
import json, re, sys
with open(sys.argv[1]) as f:
    d = json.load(f)
for p in d.get('plugins', []):
    name = p.get('name', '')
    source = p.get('source', '')
    # Normalize ./plugins/foo or /plugins/foo to plugins/foo
    source = re.sub(r'^\.\/', '', source).lstrip('/')
    if name and source:
        print(name, source)
" "$MARKETPLACE_MANIFEST" 2>/dev/null || true)

if [ "${#PLUGIN_NAMES[@]}" -eq 0 ]; then
  echo "No plugins found in the claude-config marketplace manifest." >&2
  exit "$PULL_FAILED"
fi

# ---------------------------------------------------------------------------
# Step 6: Find outdated copied installs, filtering by project root
# ---------------------------------------------------------------------------

declare -a OUTDATED_NAMES=()
declare -a OUTDATED_INSTALLED_VERSIONS=()
declare -a OUTDATED_LATEST_VERSIONS=()
declare -a OUTDATED_SCOPES=()
declare -a OUTDATED_PROJECT_PATHS=()
SKIPPED_OTHER_PROJECT=0

# The path comes last because `read` collapses the empty field between two tabs.
while IFS=$'\t' read -r entry_name installed_version read_from_folder entry_scope entry_project_path; do
  [ -z "$entry_name" ] && continue

  if [ "$read_from_folder" = "1" ]; then
    continue
  fi

  if [ "$ALL_PROJECTS" -eq 0 ] && is_project_bound_scope "$entry_scope" && [ "$entry_project_path" != "$PROJECT_ROOT" ]; then
    SKIPPED_OTHER_PROJECT=1
    continue
  fi

  latest_version=""
  for _pi in "${!PLUGIN_NAMES[@]}"; do
    if [ "${PLUGIN_NAMES[$_pi]}" = "$entry_name" ]; then
      latest_version="${PLUGIN_LATEST[$_pi]}"
      break
    fi
  done
  if [ -z "$latest_version" ]; then
    continue
  fi

  if [ "$installed_version" = "$latest_version" ]; then
    continue
  fi

  # Flag as outdated only when marketplace version sorts strictly higher.
  # A locally-ahead dev copy (installed > latest) is silently skipped.
  lower=$(python3 -I -c "
import sys
a = tuple(int(x) for x in sys.argv[1].split('.') if x.isdigit())
b = tuple(int(x) for x in sys.argv[2].split('.') if x.isdigit())
print(sys.argv[1] if a <= b else sys.argv[2])
" "$installed_version" "$latest_version")
  if [ "$lower" = "$installed_version" ]; then
    OUTDATED_NAMES+=("$entry_name")
    OUTDATED_INSTALLED_VERSIONS+=("$installed_version")
    OUTDATED_LATEST_VERSIONS+=("$latest_version")
    OUTDATED_SCOPES+=("$entry_scope")
    OUTDATED_PROJECT_PATHS+=("$entry_project_path")
  fi

done < <(echo "$INSTALLED_LIST_JSON" | python3 -I -c "
import json, sys
entries = json.load(sys.stdin)
for e in entries:
    plugin_id = e.get('id', '')
    if not plugin_id.endswith('@claude-config'):
        continue
    name = plugin_id.rsplit('@', 1)[0]
    version = e.get('version', '')
    scope = e.get('scope', '')
    project_path = e.get('projectPath', '')
    read_from_folder = 1 if e.get('readFromFolder') else 0
    print(f'{name}\t{version}\t{read_from_folder}\t{scope}\t{project_path}')
" 2>/dev/null || true)

if [ "$SKIPPED_OTHER_PROJECT" -eq 1 ]; then
  echo "Copied installs recorded for other projects were not checked. Pass --all-projects to include them."
fi

# ---------------------------------------------------------------------------
# Early exit when nothing is outdated
# ---------------------------------------------------------------------------

if [ "${#OUTDATED_NAMES[@]}" -eq 0 ]; then
  any_installed=$(echo "$INSTALLED_LIST_JSON" | python3 -I -c "
import json, sys
entries = json.load(sys.stdin)
print(sum(1 for e in entries if e.get('id','').endswith('@claude-config')))
" 2>/dev/null || echo 0)
  if [ "$any_installed" -eq 0 ]; then
    echo "No @claude-config plugins are installed in this project."
  elif [ "$IN_PLACE_COUNT" -eq 0 ] && [ "$SKIPPED_OTHER_PROJECT" -eq 0 ]; then
    echo "All @claude-config plugins with a version in the marketplace are up to date."
  else
    echo "No outdated copied installs found among those checked."
  fi
  exit "$PULL_FAILED"
fi

# ---------------------------------------------------------------------------
# Report outdated plugins
# ---------------------------------------------------------------------------

echo "Outdated @claude-config plugins:"
for i in "${!OUTDATED_NAMES[@]}"; do
  plugin_name="${OUTDATED_NAMES[$i]}"
  entry_scope="${OUTDATED_SCOPES[$i]}"
  entry_project_path="${OUTDATED_PROJECT_PATHS[$i]}"
  installed_ver="${OUTDATED_INSTALLED_VERSIONS[$i]}"
  latest_ver="${OUTDATED_LATEST_VERSIONS[$i]}"
  description=""
  for _pi in "${!PLUGIN_NAMES[@]}"; do
    if [ "${PLUGIN_NAMES[$_pi]}" = "$plugin_name" ]; then
      description="${PLUGIN_DESC[$_pi]}"
      break
    fi
  done

  if is_project_bound_scope "$entry_scope"; then
    echo "  ${plugin_name}  ${installed_ver} → ${latest_ver}  (scope: ${entry_scope}, path: ${entry_project_path})"
  else
    echo "  ${plugin_name}  ${installed_ver} → ${latest_ver}  (scope: ${entry_scope})"
  fi
  if [ -n "$description" ]; then
    echo "    ${description}"
  fi
done

# ---------------------------------------------------------------------------
# Dry-run stops here
# ---------------------------------------------------------------------------

if [ "$DRY_RUN" -eq 1 ]; then
  exit "$PULL_FAILED"
fi

# ---------------------------------------------------------------------------
# Interactive update loop
# ---------------------------------------------------------------------------

if [ ! -t 0 ] && [ "$ASSUME_YES" -eq 0 ]; then
  printf 'Skipped %d update(s) (no TTY for prompt; rerun with --yes or from a terminal)\n' \
    "${#OUTDATED_NAMES[@]}"
  exit "$PULL_FAILED"
fi

UPDATED_COUNT=0
FAILED_COUNT=0

for i in "${!OUTDATED_NAMES[@]}"; do
  plugin_name="${OUTDATED_NAMES[$i]}"
  entry_scope="${OUTDATED_SCOPES[$i]}"
  entry_project_path="${OUTDATED_PROJECT_PATHS[$i]}"
  installed_ver="${OUTDATED_INSTALLED_VERSIONS[$i]}"
  latest_ver="${OUTDATED_LATEST_VERSIONS[$i]}"

  if is_project_bound_scope "$entry_scope"; then
    scope_label="${entry_scope}, path: ${entry_project_path}"
  else
    scope_label="$entry_scope"
  fi

  if [ "$ASSUME_YES" -eq 1 ]; then
    DO_UPDATE=1
  else
    printf "Update %s (%s → %s, scope: %s)? [y/N]: " \
      "$plugin_name" "$installed_ver" "$latest_ver" "$scope_label"
    read -r REPLY
    if [[ "$REPLY" == "y" || "$REPLY" == "Y" ]]; then
      DO_UPDATE=1
    else
      DO_UPDATE=0
    fi
  fi

  if [ "$DO_UPDATE" -eq 1 ]; then
    if is_project_bound_scope "$entry_scope"; then
      if [ ! -d "$entry_project_path" ]; then
        echo "WARNING: project path no longer exists, skipping ${plugin_name}: ${entry_project_path}" >&2
        FAILED_COUNT=$(( FAILED_COUNT + 1 ))
        continue
      fi
      if ! (cd "$entry_project_path" && claude plugin update "${plugin_name}@claude-config" --scope "$entry_scope"); then
        echo "WARNING: update failed for ${plugin_name} in ${entry_project_path}" >&2
        FAILED_COUNT=$(( FAILED_COUNT + 1 ))
        continue
      fi
    else
      if ! claude plugin update "${plugin_name}@claude-config" --scope "$entry_scope"; then
        echo "WARNING: update failed for ${plugin_name}" >&2
        FAILED_COUNT=$(( FAILED_COUNT + 1 ))
        continue
      fi
    fi
    UPDATED_COUNT=$(( UPDATED_COUNT + 1 ))
  fi
done

# ---------------------------------------------------------------------------
# Closing note
# ---------------------------------------------------------------------------

if [ "$UPDATED_COUNT" -gt 0 ]; then
  echo "Restart Claude Code for the updated plugins to take effect."
fi

if [ "$FAILED_COUNT" -gt 0 ]; then
  exit 1
fi
exit "$PULL_FAILED"
