"""The label of the declared-roots file and the root-count notes of a resolved-scope header that embed it.

Each value is spelled out, not read from `scope`, so a change to the wording fails the tests that assert it.
"""

CONFIG_DIRS_LABEL = "~/.claude/transcript-config-dirs"
ROOT_NOTE_NO_DECLARED_FILE = f"1 root (no {CONFIG_DIRS_LABEL} declared)"
ROOT_NOTE_UNREADABLE = f"1 root ({CONFIG_DIRS_LABEL} present but unreadable)"
ACTIVE_ACCOUNT_CLAUSE = f"1 root (active account only; --this-repo or --all-accounts also reads {CONFIG_DIRS_LABEL})"
