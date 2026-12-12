---
paths:
  - ".claude/plans/**"
---

## Plans in this repo affect all stow users

A plan touching anything under `claude/` is not personal-machine tooling — `claude/` installs to every contributor who runs `./install.sh`. When authoring or reviewing such a plan (`/plan-it`, `/plan-review`), frame the user surface and threat model as "every stow consumer," not the session owner alone.

## Gate hooks in a plan

A plan that adds or changes a `hook-class: gate` hook applies `.claude/rules/hook-conventions.md` § "Hook threat model" and `docs/hooks.md` § "Threat-model tiers" when it sets that gate's tier line and when it judges a finding against it.

## New skills in a plan

A new skill that applies to one or a few projects, not broadly to every session, goes under `plugins/<name>/` as a marketplace plugin, per `README.md` § "Plugins (marketplace)".
