"""Constants that the content-scanner test modules share."""
from helpers import HOOKS_DIR

DENY_PII_IN_COMMITS_HOOK = HOOKS_DIR / "deny-pii-in-commits.sh"
DENY_PRIVATE_PROJECT_REFS_HOOK = HOOKS_DIR / "deny-private-project-refs.sh"
# `GIT_LITERAL_PATHSPECS` reads a scanner diff's `:(top)` pathspec magic as a
# literal path name, so an inherited value empties the diff at exit 0. Each
# scanner also unsets `GIT_GLOB_PATHSPECS`, `GIT_NOGLOB_PATHSPECS` and
# `GIT_ICASE_PATHSPECS` as defense, but only the literal variable is exercised.
# With git 2.56.0, `GIT_GLOB_PATHSPECS` and `GIT_ICASE_PATHSPECS` can empty the
# diff only by making an exclude match a path it otherwise would not.
# `GIT_NOGLOB_PATHSPECS` cannot empty it.
STAGED_DIFF_EMPTYING_PATHSPEC_ENV_VARIABLE = "GIT_LITERAL_PATHSPECS"
CREDENTIAL_DENY_FRAGMENT = "Credential value"
GHP_TOKEN = "ghp_abcdefghijklmnopqrstuvwx1234"
