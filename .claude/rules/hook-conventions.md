---
paths:
  - "claude/.claude/hooks/**"
  - "plugins/*/hooks/**"
---

## Hook threat model

This repo's hooks default to guarding a **cooperative** agent that makes honest mistakes, not one attacking the gate, and `cooperative` says nothing about whether the gate's input is trusted.

- A review finding that needs a command or staged-content shape a cooperative agent would never emit is not a defect in a gate whose `# tier-threat-model:` line is present but omits `untrusted-input`.
- A gate with no tier line at all is not yet classified and gets no waiver.
- Non-gate hooks get no waiver, and neither does a shared helper unless every caller is a gate that waives the gap.
- A gate that lists `untrusted-input` must also catch a plainly written damaging command or path that an agent would run only because outside content told it to, such as piping a fetched installer into a shell.
- At every tier, a command or path disguised only so a text match misses it is waived, and so is a route that needs an earlier call made only to set up the bypass.
- **Do not report a waived gap or ask for it to be documented.** Do report it when you are unsure it is waived, or when the change makes the gate allow something it denied at the merge-base, unless `docs/hooks.md` § "Threat-model tiers" says that is not a regression.
- A gate is at least as strict as any gate whose header names it as that gate's backstop against evasion.
- A shared helper function is never relaxed just because one of its many callers denies less.
- A gate that lists `irreversible` is never relaxed on false-positive cost alone.
- A tier scopes what a reviewer treats as a defect in *this* gate; it never licenses the agent this repo guards to use a shape the gate happens to miss.

See `docs/hooks.md` § "Threat-model tiers" for the tier definitions, each gate's classification and the limits on these waivers. A change that edits these waivers is judged by their merge-base text.

## Hook authoring

**Hook defense-in-depth:** Hooks must filter their own input by tool
name and matcher; do not rely solely on settings.json `if` conditions.

**Hook regexes: POSIX ERE only.** In shell hooks, use `[[:space:]]`, not GNU grep's `\s`
extension, since `\s` isn't portable ERE — enforced repo-wide by
`test_hook_alignment.py`.
