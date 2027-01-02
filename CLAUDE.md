# Contributor Instructions

This repository is **public**: every commit, branch name, commit message, PR body, skill body, and plan file under `.claude/plans/` ships to anyone with the URL.

## Commands

```bash
scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py             # only the part of the suite picked from the changed files
scripts/venv-run.sh ruff check claude/.claude/ claude-skills/ plugins/ evals/  # lint (Python)
scripts/list-shell-files.sh | xargs -0 scripts/venv-run.sh shellcheck          # lint (shell)
```

- Run `select-tests.py`, not the full suite, `/ready-for-review` included.
- Cite CI's `tests` check for a whole-repo claim. It runs no test when every changed path matches `SKIP_REGEX` in `.github/workflows/tests.yml`. `SKIP_REGEX` names a few documentation and license files. The check's Linux runners skip the macOS-only and below-floor-bash cases.
- Do not widen the run by hand for a path that `select-tests.py` prints as left to CI.
- Pass `-n 2` or fewer, after the paths, to a direct `pytest` run.

## Working in this repo

- `claude/.claude/` stows onto `~/.claude/`, and `claude-skills/skills/` onto `~/.claude/skills/`. A new entry directly under `claude/.claude/` needs `./install.sh`; see `README.md` § "Updating after git pull". Exception: `settings.json` is generated from `settings.base.json` and does not update on pull; see `docs/scripts.md`'s `render-settings.sh` and `ensure-settings-render.sh` entries for when it renders.
- Never make or recommend a `>>` append to a `~/.claude/` file that links to a tracked file in this repo: it silently modifies this public repo. Edit the committed file in a PR instead. Only a file you have verified is gitignored, such as `.handoff-nudge.log`, is safe to append to.
- `claude-config` depends on no other repository: `./install.sh` and every documented workflow must work from a fresh clone of this repo alone. An optional integration must be a public, independently installable tool whose absence degrades gracefully. A private repository is never acceptable, optional or not. A repo that consumes this one's layout owns that coupling; it does not constrain changes here.
- A request for behavior on a trigger ("from now on when X", "whenever X", "each time X", "before/after X") needs a hook, because memory and skill text cannot fire on a trigger. Put a hook this repo ships in `settings.base.json`, or a project's own in its `.claude/settings.json`. The next render reverts a hook edited only in the user-scope `~/.claude/settings.json`.
- Write skill and agent bodies, hook messages, docs and code comments so they hold under any harness: say "the agent", "the harness" or "the session" for behavior every harness has, and name Claude Code only for behavior specific to it, such as a Claude Code setting, tool name, slash command or file-loading rule. The Cursor adapter runs this repo's hooks under Cursor, with the known differences that `docs/cursor-adapter.md` § "Parity with Claude Code" documents. Apply this to text you add or edit, not as a sweep of existing prose.
- This repo's gates default to guarding a cooperative agent that makes honest mistakes, not one attacking the gate. Before you design a gate or brief a review of one, read `.claude/rules/hook-conventions.md` § "Hook threat model".
- Shared machines are outside this repo's threat model, for every stow consumer (`SECURITY.md` § "Out of scope"). Don't add or remove a permission, file-mode or ownership check against other local accounts, and don't raise a missing one as a finding.

## AI agents: don't merge your own PRs

Never merge a PR, by any route.

## Redact private-project-identifying content

Never commit or publish anything that identifies a specific private project, engagement, or codebase:

- project, organization, and code names, the owner's own private projects included;
- internal URLs and domains, and paths, env var names, or Slack channel names that embed a project;
- person names;
- private tracker IDs (for a tracker-shaped placeholder, use `PROJ-<digits>` or `TICKET-<digits>`);
- internal tool or product names not generally known in open source;
- commit SHAs and PR numbers from private repos;
- the commit author and committer identity git is configured with;
- machine details such as home-directory paths, private IPs, and internal hostnames.

Also:

- Keep the owner's email address out, contact copy included.
- Illustrate a plan's cited evidence (command output, file listings) with placeholder paths and names, not your own.
- For an engagement, write "project" or "private project", never "client".

When in doubt, leave it out. The `deny-private-project-refs` hook is a partial backstop: a commit it passes is not cleared. `docs/private-project-redaction.md` describes it.

### Also redact structural fingerprints and provenance

Generalize an example whose shape alone identifies a project, such as a verbatim RLS policy, a rare column-naming pattern, or an unusual error-code namespace. A fact you know only through private engagement material carries that engagement's fingerprint, whether you quote, compute, or recall it. The test is where the knowledge came from, not what shape it takes.

Never publish a figure carrying a per-project, per-account, or per-engagement dimension, in any artifact, illustrative examples included; this bar is absolute. A measurement of this repo's own tooling is publishable only when computed over this repository's own corpus on a single account, a scope that is not the barred per-account dimension. Anything wider goes to the owner privately, except a pooled review-ledger ratio published under the limits in `docs/private-project-redaction.md` § "Pooled review-ledger ratios". `docs/private-project-redaction.md` § "Publishing a tooling measurement" gives the commands that enforce that scope and the owner's authorization path.

Content derived only from this repo's own history, from public sources, or from synthetic fixtures is not in this class.

### Secrets, tokens, credentials

If a secret (API key, OAuth token, service-role key, `.env` contents, credentialed database URL, private-key material) lands in anything that ships publicly, stop and tell the owner directly in this session, never in an issue, PR comment, commit message, or other public artifact. Do not rotate credentials or rewrite history yourself, even if told to: a rewrite does not retract history already cloned, forked, or cached.
