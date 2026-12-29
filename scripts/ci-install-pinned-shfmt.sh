#!/usr/bin/env bash
# Installs the pinned shfmt release binary for a CI job, only after its SHA-256 matches.
# The calling step's env sets CI_SHFMT_VERSION, CI_SHFMT_PLATFORM and CI_SHFMT_SHA256.
# The comment above the `pin-shfmt` step of .github/workflows/tests.yml says what the pin proves and how to bump it.
set -euo pipefail
: "${CI_SHFMT_VERSION:?}"
: "${CI_SHFMT_PLATFORM:?}"
: "${CI_SHFMT_SHA256:?}"

asset="shfmt_v${CI_SHFMT_VERSION}_${CI_SHFMT_PLATFORM}"
url="https://github.com/mvdan/sh/releases/download/v${CI_SHFMT_VERSION}/${asset}"
download_dir="$(mktemp -d)"
# CI_SHFMT_INSTALL_DIR is a test-only seam: this script's test sets it to a stub directory, and no workflow, job or step env sets it, so the runner installs into /usr/local/bin.
install_dir="${CI_SHFMT_INSTALL_DIR:-/usr/local/bin}"

# The curl manual's --retry entry (curl 8.23.0) says curl retries a timeout, an FTP 4xx response code and an HTTP 408, 429, 500, 502, 503, 504, 522 or 524 response code, and an older curl lists fewer.
# A refused or reset connection and a TLS failure are not on that list, so they fail at once. No vendor value applies to the retry count.
fetch_retries=3
# The curl manual's --retry-max-time entry says the retry timer starts before the first attempt and no retry starts once it reaches this many seconds, and an attempt already running may outlast it. No vendor value applies.
# It must exceed fetch_attempt_max_seconds, or an attempt that --max-time ends leaves no retry.
fetch_retry_max_seconds=180
# The curl manual's --max-time entry says it bounds each transfer and its counter resets on each retry. No vendor value applies.
fetch_attempt_max_seconds=60
if ! curl --fail --silent --show-error --location --proto '=https' --proto-redir '=https' \
  --retry "$fetch_retries" --retry-max-time "$fetch_retry_max_seconds" --max-time "$fetch_attempt_max_seconds" \
  --output "${download_dir}/${asset}" "$url"; then
  {
    echo "The fetch of $url failed, so no digest was checked."
    echo "Read curl's error above. A 404 means the pinned version has no such asset, so bump the pin as the comment above the pin-shfmt step in .github/workflows/tests.yml says."
    echo "Any other failure is likely a transient fetch error, so re-run the job first."
  } >&2
  exit 1
fi

if ! (cd "$download_dir" && printf '%s  %s\n' "$CI_SHFMT_SHA256" "$asset" | sha256sum --check --strict -); then
  {
    echo "The SHA-256 of $asset does not match CI_SHFMT_SHA256, so the binary was not installed."
    echo "The digest is the in-repo pin in the calling step's env. Check it against the asset before changing it."
  } >&2
  exit 1
fi

sudo install -m 0755 "${download_dir}/${asset}" "${install_dir}/shfmt"

# The check above covers the downloaded file, so the installed file is checked too.
if ! printf '%s  %s\n' "$CI_SHFMT_SHA256" "${install_dir}/shfmt" | sha256sum --check --strict -; then
  {
    echo "The SHA-256 of the installed ${install_dir}/shfmt does not match CI_SHFMT_SHA256, so the tests would not parse with the pinned build."
    echo "The file changed between the digest check and the install, or the install wrote other bytes."
  } >&2
  exit 1
fi

# A same-version shfmt earlier on PATH would otherwise stand in for the pinned bytes.
resolved_shfmt="$(command -v shfmt || true)"
if [ "$resolved_shfmt" != "${install_dir}/shfmt" ]; then
  {
    echo "shfmt resolves to '${resolved_shfmt:-none found}' on PATH, not the installed ${install_dir}/shfmt, so the tests would not parse with the pinned build."
    echo "The pin is the calling step's env. Find which PATH entry holds the other shfmt."
  } >&2
  exit 1
fi
echo "shfmt resolved on PATH: $resolved_shfmt"
shfmt --version
