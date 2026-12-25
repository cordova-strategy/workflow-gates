---
paths:
  - "**/settings.json"
  - "**/settings.local.json"
  - "**/settings.base.json"
  - "**/settings.overlay.json"
---

## Settings.json conventions

The bullet about `settings.json` and `settings.local.json` scoping and the two bullets about plugin config do not apply to `settings.base.json` or `settings.overlay.json`. claude-config's `docs/auto-mode.md` states what those two files hold.

- `.claude/settings.json` vs `.claude/settings.local.json` scoping: project-shared rules (permissions, hooks, skillOverrides that every engineer on the project needs) go in committed `.claude/settings.json`. Personal-machine-only rules (per-machine tooling, individual preferences) go in gitignored `.claude/settings.local.json`. Before adding a rule, ask: would another engineer on this project need this? If yes → `settings.json`. If no → `settings.local.json`.
- **Plugin config:** `enabledPlugins` only takes effect in
  `settings.json`, not `settings.local.json`.
- **Disabling a plugin: `false` vs. removing the entry.** Use
  `enabledPlugins[name]: false` only for plugins with a genuine
  re-enable case; remove entries with none, rather than leaving a
  `false` placeholder that implies future re-enable.
- Don't add globs (`Bash(pytest *)`, `Bash(npm run *)`) to
  `permissions.allow`. Globs widen the surface to flag injection, command
  chaining, and shell-expansion attacks — see
  `~/.claude/skills/review-permissions/SKILL.md` checklist items 1–9.
  Use exact-match rules (`Bash(pytest)`, `Bash(npm run verify)`) instead.
  In default mode, an exact allow rule for a test command does not cover its
  redirected form (`<command> > <file> 2>&1`). In acceptEdits mode, it does not
  cover that form when `<file>` is outside the working directory. Both were
  probed on one rule on Claude Code 2.1.354. Auto mode was not probed.
- A `permissions.deny` rule blocks only the command or tool-call shape it
  names. Verify each other route to the same capability is closed, or accept
  it as open (e.g. a `Bash(cat X)` deny leaves `Read(X)`, `head X`, and
  `cat ./X` open). Pair a bare deny with prose naming the alternative (see
  the `review-permissions` checklist, item 23).
