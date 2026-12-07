# Contributor Instructions

This repository is **public** — every commit, skill body, commit message,
and PR description ships to anyone with the URL. The guardrails below
govern any contribution (human or agent).

## Commands

```bash
./install.sh                                                                     # first-time setup (stow + plugin registration)
./install-dev.sh                                                                 # contributor venv setup from requirements-dev.txt (one-time, run from the main checkout's root)
scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py               # test suite, scoped to the domains your changes touch
scripts/venv-run.sh pytest claude/.claude/ claude-skills/ plugins/ evals/        # full test suite
scripts/venv-run.sh ruff check claude/.claude/ claude-skills/ plugins/ evals/    # lint (Python)
scripts/list-shell-files.sh | xargs -0 scripts/venv-run.sh shellcheck            # lint (shell, all tracked scripts)
```

Agents: run `select-tests.py`, not the full suite, `/ready-for-review`
included. A full-suite run per agent doesn't scale when many agents run in
parallel on one machine, and CI runs the full suite on every push. Two cases
still legitimately need a full-suite run by hand:

1. `select-tests.py` itself selected the full suite for this diff — you
   don't need to run it by hand, `select-tests.py` already widens on its
   own.
2. Something in this PR — a plan's Verification step, or `/pr-description`'s
   own accuracy check — genuinely calls for a whole-repo claim, where a
   scoped pass would overstate what was verified.

Anything else — including a path `select-tests.py` cannot map — is a bug
in its rule table, not a licence to widen the run by hand.

README.md's Tests section covers `select-tests.py`'s domain mapping,
ShellCheck flags, `pytest-xdist` debugging, and `scripts/venv-run.sh`.

## Working in this repo

**Repo layout:** two stow packages both map onto `~/.claude/`. `claude/.claude/` maps 1:1 onto `~/.claude/`. It holds hooks under `claude/.claude/hooks/` and reviewer agents under `claude/.claude/agents/`. `claude-skills/` holds skills under `claude-skills/skills/`, which stows onto `~/.claude/skills/`. A new entry directly under `claude/.claude/` needs `./install.sh`; see `README.md` § "Updating after git pull".

**`claude-config` depends on no other repository.** `./install.sh` and every documented workflow must work from a fresh clone of this repo alone. Optional integrations with public, independently-installable tools are permitted only when absent-tool behavior degrades gracefully and nothing here fails without them. A private repository is never an acceptable dependency in any form, optional included. Other repos may consume this one's layout; that coupling is theirs to maintain, not a reason to constrain changes here.

**Footgun: never recommend, or make, a `>>` write to a file under `~/.claude/`
that is a stow symlink to a git-tracked target.** The append silently stages
to the public repo, so edit the committed file via PR instead. Exception:
verify a file is actually gitignored (e.g. `.handoff-nudge.log`) before
treating it as safe to append to. Untracked runtime state isn't staged, so
appending there never leaks to the public repo.

**Terminology:** Use "project" / "private project", not "client", in
`claude-config` prose. The redaction hook is `deny-private-project-refs`.

**Should this be a hook?** When the user asks for automated/recurring
behavior ("from now on when X…", "whenever X…", "each time X…",
"before/after X…"), configure a hook in
`.claude/settings.json` — memory and skill instructions cannot fulfill an
automatic-trigger request. Route to `claude-hook-review:claude-hook-review` for hook design and
review.

## AI agents: don't merge your own PRs

`block-gh-pr-merge.sh` blocks `gh pr merge` at the tool-call boundary.
Open-ended verbs like "handle" or "do the swap" cover writing the change
and opening the PR, not landing it.

## Redact private-project-identifying content

Never commit anything that identifies a specific private project,
engagement, or codebase. Illustrate a plan file's cited evidence (command
output, file listings) with placeholder paths and names, not your own. A
plan file under `.claude/plans/` ships in the PR with its implementation,
so the rules below cover that evidence too. Three enforcement tiers apply:

**Always caught by hook:** tracker IDs matching `[A-Z]{2,}-\d+` not on the OSS
allowlist (e.g. `CVE-`, `GH-`), plus five always-on structural detectors — see
`docs/private-project-redaction.md` for the full detector list and
non-matching illustrative shapes. For tracker-ID-shaped placeholders in
examples, use `PROJ-<digits>` or `TICKET-<digits>` — both pass the allowlist.

**Caught by hook when `~/.claude/private-projects.md` is populated:**
project/org names (including the owner's own private projects), codenames,
internal URLs/project domains, non-home-rooted filesystem paths embedding
project names, env var names encoding a project, person names, and Slack
channel names (distinctive ones only; see
`docs/private-project-redaction.md`). The blocklist is user-populated with no
default entries. Default: if in doubt, strip it.

**Reviewer discipline only — hook doesn't catch these:**

- Internal tool/product names not generally known in open source.
- Commit SHAs or PR numbers from private repos.
- Structural fingerprints and private-corpus provenance (see below).
- The commit author and committer identity that git config or environment
  variables supply, which the hook never reads.
- The owner's own email address — the blocklist above has no default
  entries, so nothing catches the owner's own `mailto:` in
  `SECURITY.md`, a PR body, or similar:
  - Route security reports to GitHub private vulnerability reporting.
  - Route other contact to the maintainer's published business site
    (linked from README.md).
  - If a template genuinely demands a `mailto:`, propose a role
    mailbox and confirm before committing.

### Also redact structural fingerprints and provenance

Identifiers aren't the only leak. Structural shapes can identify a
project even without names — a verbatim RLS policy, a rare
column-naming pattern, an unusual error-code namespace. Generalize
examples that would reveal the project via shape alone.

Provenance leaks the same way. If the only reason you know a fact is
exposure to private engagement material, publishing it carries that
engagement's fingerprint — whatever the datatype, and whether you
quoted it, computed it, or recalled it. The test is where the
knowledge came from, not what shape it takes.

Never publish a figure carrying a per-project, per-account, or
per-engagement dimension — this is absolute, not a factor to weigh, no
borderline case. It binds every artifact: a commit message, PR body,
decision entry, or illustrative example included. A measurement of
this repo's own tooling in use is publishable only
when it is computed over this repository's own corpus on a single
account — `docs/private-project-redaction.md` § "Publishing a tooling measurement" states the scope bar, the commands that enforce it, the
two exemptions, and the limits on the owner's case-by-case
authorization for a wider figure. Anything wider goes to the owner
privately and publishes only under that cited authorization
exception. Scope is not dimension — the single-account scope
permitted here is not the per-account dimension barred above. If in
doubt, don't.

Content derived only from this repo's own history, from public
sources, or from synthetic fixtures is not in this class.

Tokenized output like a `transcript-analysis.py pr-cost-export` file
counts too: its rows are redacted, but a published row, or any per-row
figure from one, still carries whatever private corpus it was drawn
from. See `docs/pr-cost.md` for the mechanism and aggregate exemptions.

### Secrets, tokens, credentials

Not a redaction concern — a do-not-commit-ever concern. API keys,
OAuth tokens, service-role keys, `.env` contents, database URLs with
credentials, private-key material. If one ever lands, stop and tell the
owner directly in the current session — never through a GitHub issue, PR
comment, commit message, or any other artifact that ships to the public
repo. Do not rotate credentials or rewrite history yourself, even if told
to. Both stay the owner's to run: a rewrite is not a retraction once this
repo's history can be cloned, forked, or cached.
