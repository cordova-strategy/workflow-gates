# Security

## Scope

The hook system in `claude-config` protects against three failure modes:

1. **Committing project identifiers to a public repo** — an opt-in hook screens some `git` and `gh` commands for tracker IDs and structural shapes. It guards a cooperative agent's honest mistakes and is not a confidentiality control. Whether it runs, which commands it covers, and what it misses are in [Opting in another repository](docs/private-project-redaction.md#opting-in-another-repository).
2. **Claiming work is done before tests pass or code review ran** — `require-code-review` and `require-ready-for-review` gate some commits and pushes on a review marker, to catch a cooperative agent's honest mistakes. Which commands they gate is in [Gate hooks](docs/hooks.md#gate-hooks). Each hook's script header lists known gaps, and neither list is exhaustive.
3. **Two concurrent Claude sessions racing on the same working tree** — a hook, on by default, `require-worktree-for-git-writes`, denies a git write whose working directory it reads as the main working tree. Whether it runs and what it misses are in [Worktree enforcement](README.md#worktree-enforcement).

## Out of scope

The hook system does not protect against a skill or hook script itself being malicious — if an attacker can write to `claude/.claude/`, they can ship a hook that exfiltrates secrets before denying the command. It does not protect against an attacker with write access to `<config-dir>` (`<config-dir>` means `$CLAUDE_CONFIG_DIR` when set, else `~/.claude`): the marker directory, session files, and hook scripts all live there, and tampering with any of them can bypass or forge gate checks. It does not protect against a model that quotes sensitive tool output back to the user in chat — the hooks gate tool calls, not what the model says; if Claude reads a secret from an allowed path and repeats it in conversation, no hook fires.

This repo's threat model does not support shared machines. It assumes that every local account on the machine belongs to the person running it.

This repository has no guardrails for projects that let any contributor in. `/respond-pr` acts on every review comment, and `/post-merge` starts it on the engineer's own merged PR before the engineer has seen the comments. Anyone who can comment on a PR that a run reads can therefore steer what the run does within the session's permissions, including:

- the code the run changes, runs on the engineer's machine and pushes, which CI then runs with whatever access its workflows have;
- the replies it posts under the engineer's account, which can carry anything the session has read;
- which other comments it treats as already answered.

The control is to restrict who can contribute, comments included. Where you cannot do that, as on a public repository that accepts comments from any account or on a PR merged into a repository you do not administer, nothing limits whose comments the run acts on.

## Reporting a vulnerability

To report a security vulnerability privately: [open a GitHub security advisory](https://github.com/cordova-strategy/workflow-gates/security/advisories/new).

For non-security bugs, feature requests, or questions: [GitHub Issues](https://github.com/cordova-strategy/workflow-gates/issues).
