# shellcheck shell=bash
# Sourced by install.sh after _config.sh, which holds the required shfmt version and _shfmt_version_status.
# A Linux distro's shfmt can be another version than the required one, so on Linux install.sh can install the required release binary itself.

# The digests `gh release verify v3.14.0 -R mvdan/sh` lists for the linux assets.
# The comment above the `pin-shfmt` step of .github/workflows/tests.yml says how to move them with the required version.
_SHFMT_SHA256_LINUX_AMD64="fe42021c7272ef2d67ea36cbc3031683c625d0badec733ef3a57b567246a0b66"
_SHFMT_SHA256_LINUX_ARM64="8029959a945b5c6f2bc92ce53fca5cf0384c811cc0884b25b196a093a005657a"

# A shfmt that cannot run or prints no readable version does not count, so install.sh's own check reports it.
_shfmt_missing_or_wrong_version() {
  local version_status=0
  # shellcheck disable=SC2119 # the probe runs bare, as install.sh's own does.
  _shfmt_version_status >/dev/null || version_status=$?
  (( version_status == 1 )) || ! command -v shfmt >/dev/null 2>&1
}

_install_shfmt_release() {
  local version="$1" release_arch="$2" expected_digest="$3"
  local asset="shfmt_v${version}_linux_${release_arch}"
  local url="https://github.com/mvdan/sh/releases/download/v${version}/${asset}"
  local install_path="$HOME/.local/bin/shfmt"
  local download_path actual_digest
  # The temp file is beside the destination, so `mv` renames it atomically.
  if ! mkdir -p -- "$HOME/.local/bin" || ! download_path=$(mktemp "$HOME/.local/bin/.shfmt.XXXXXX"); then
    echo "[install] Could not write $install_path." >&2
    return 1
  fi
  echo "Downloading shfmt $version from $url"
  # scripts/ci-install-pinned-shfmt.sh gives the basis for the retry and time limits.
  if ! curl --fail --silent --show-error --location --proto '=https' --proto-redir '=https' \
    --retry 3 --retry-max-time 180 --max-time 60 --output "$download_path" "$url"; then
    echo "[install] The download of $url failed." >&2
  elif ! actual_digest=$(sha256sum < "$download_path") || [ "${actual_digest%% *}" != "$expected_digest" ]; then
    echo "[install] The SHA-256 of the file downloaded from $url is not the pinned $expected_digest." >&2
  elif chmod -- 0755 "$download_path" && mv -f -- "$download_path" "$install_path"; then
    echo "Installed shfmt $version to $install_path from $url, after its SHA-256 matched the pin."
    return 0
  else
    echo "[install] Could not write $install_path." >&2
  fi
  rm -f -- "$download_path"
  return 1
}

# Exits the calling script, rather than returning, when a needed install fails or leaves PATH's shfmt missing or at another version.
install_shfmt_release_if_needed() {
  local version="$1" release_arch expected_digest found_path
  [ "$(uname -s)" = Linux ] || return 0
  case "$(uname -m)" in
    x86_64) release_arch=amd64 expected_digest="$_SHFMT_SHA256_LINUX_AMD64" ;;
    aarch64) release_arch=arm64 expected_digest="$_SHFMT_SHA256_LINUX_ARM64" ;;
    *) return 0 ;;
  esac
  _shfmt_missing_or_wrong_version || return 0
  if ! _install_shfmt_release "$version" "$release_arch" "$expected_digest"; then
    echo "[install] shfmt was not installed. Re-run ./install.sh, or install shfmt $version by a route in README.md § \"Requirements\"." >&2
    exit 1
  fi
  _shfmt_missing_or_wrong_version || return 0
  found_path=$(command -v shfmt) || found_path=""
  printf '%s\n' \
    "[install] $HOME/.local/bin/shfmt is installed, but this shell finds ${found_path:-no shfmt} instead." \
    "Put \`export PATH=\"\$HOME/.local/bin:\$PATH\"\` in a shell startup file after any other PATH line, open a new shell and re-run ./install.sh." >&2
  exit 1
}
