---
paths:
  - "claude/.claude/hooks/**"
  - "plugins/*/hooks/**"
---

## Hook threat model

This repo's hooks default to guarding a **cooperative** agent that makes honest mistakes, not one attacking the gate, and `cooperative` says nothing about whether the gate's input is trusted.

- A review finding that needs a command or staged-content shape a cooperative agent would never emit is not a defect in a gate whose `# tier-threat-model:` line is present but omits `untrusted-input`.
- A gate with no tier line at all is not yet classified and gets no waiver.
- Non-gate hooks get no waiver from this framework.
- A gap in shared library code is judged as a gap in each gate that calls it.
- A helper that a non-gate script also calls, directly or through a library, or that no gate calls, gets no waiver.
- A review of a gate that lists `untrusted-input` also asks it to catch damaging tool calls, commands and file paths alike, that an agent would make only because content from outside the session told it to, such as a fetched page that says to pipe an installer into a shell.
- No tier asks a gate to catch a command or path spelling that is not ordinary, as `docs/hooks.md` § "Threat-model tiers" defines it.
- A gate is at least as strict as any gate whose header names it as that gate's backstop against evasion.
- A shared helper function is never relaxed just because one of its many callers denies less.
- A gate that lists `irreversible` is never relaxed on false-positive cost alone.
- A tier scopes what a reviewer treats as a defect in *this* gate; it never licenses the agent this repo guards to use a shape the gate happens to miss.

See `docs/hooks.md` § "Threat-model tiers" for the tier definitions and each gate's classification.

## Hook authoring

**Hook defense-in-depth:** Hooks must filter their own input by tool
name and matcher; do not rely solely on settings.json `if` conditions.

**Hook regexes: POSIX ERE only.** In shell hooks, use `[[:space:]]`, not GNU grep's `\s`
extension, since `\s` isn't portable ERE — enforced repo-wide by
`test_hook_alignment.py`.
