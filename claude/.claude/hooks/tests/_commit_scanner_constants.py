"""Constants that the content-scanner test modules share."""
from helpers import HOOKS_DIR

DENY_PII_IN_COMMITS_HOOK = HOOKS_DIR / "deny-pii-in-commits.sh"
DENY_PRIVATE_PROJECT_REFS_HOOK = HOOKS_DIR / "deny-private-project-refs.sh"
CREDENTIAL_DENY_FRAGMENT = "Credential value"
GHP_TOKEN = "ghp_abcdefghijklmnopqrstuvwx1234"
