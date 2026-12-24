"""Arm construction for the review bench: the current-rule and
function-context `bench-<lens>.md` files, snapshotted from
production and installed into a fixture's `.claude/agents/`.
"""
from __future__ import annotations

import re
from pathlib import Path

import run_skill_evals
import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
AGENTS_DIR = REPO_ROOT / "claude" / ".claude" / "agents"

ARM_CURRENT_RULE = "current-rule"
ARM_FUNCTION_CONTEXT = "function-context"
KNOWN_ARMS: frozenset[str] = frozenset({ARM_CURRENT_RULE, ARM_FUNCTION_CONTEXT})

# Every arm's tool allowlist: production's Read/Grep/Glob subset, with Bash
# and Write removed. A `tools:` allowlist withholds an unlisted tool from the
# subagent outright. An arm therefore cannot run Bash or Write regardless of
# ambient CLI permission behavior.
ARM_TOOLS: tuple[str, ...] = ("Read", "Grep", "Glob")

# model: inherit, so that --model <frozen reviewer ID> governs the dispatched
# bench-<lens> subagent -- inherit resolves to the dispatching session's own
# active model as long as the dispatcher's own Agent tool call omits an
# explicit model parameter. Only the judge agent files pin a literal model ID
# instead.
ARM_MODEL_FRONTMATTER_VALUE = "inherit"

# A `tools:` allowlist names tools only. Claude Code ignores `hooks`, `mcpServers` and `permissionMode`
# for plugin subagents alone (https://code.claude.com/docs/en/sub-agents), so a key outside this set is refused.
_ALLOWED_FRONTMATTER_KEYS: frozenset[str] = frozenset({"name", "description", "model", "effort", "tools", "skills"})

# The seven lenses with a read clause to substitute, each mapped to the exact
# clause verified to occur exactly once in that lens's current production
# body. Any other duty in the same sentence as the clause (e.g. staff-sdet's
# "AND the code they test") is not part of the clause, and stays in the body
# untouched after the function-context substitution.
LENS_READ_CLAUSES: dict[str, str] = {
    "staff-backend-engineer": "Read every changed file fully",
    "staff-frontend-engineer": "Read every changed component and hook (or composable / reactive primitive) fully",
    "staff-sdet": "Read changed tests fully",
    "staff-platform-engineer": "Read every changed pipeline/IaC/script file fully",
    "staff-analytics-engineer": "Read every changed model and transformation fully",
    "ciso-reviewer": "Read every changed file fully",
    "comment-discipline-reviewer": "Read every changed file fully",
}

# The function-context arm's read-rule clause -- kept verbatim, character for
# character, wherever it's substituted.
FUNCTION_CONTEXT_CLAUSE = (
    "Read the change through its function-context diff "
    "(`.bench/change-function-context.diff`), not by reading changed files "
    "whole; for any other context you need, locate it with Grep and read "
    "only that range. This read rule overrides any general instruction to "
    "read a whole file when reviewing it."
)


class ArmSnapshotError(ValueError):
    """Raised when a production agent file fails one of the renderers' loud-failure checks.

    The checks are:
    - The file is not valid UTF-8.
    - The frontmatter cannot be split or parsed.
    - The closing `---` is not alone on its line.
    - The production `tools:` lacks an ARM_TOOLS entry.
    - The rendered frontmatter does not read back as the bench's name, model and tools.
    - The rendered frontmatter has a key that is not a scalar tagged as a string.
    - The rendered frontmatter repeats a key, or holds one outside _ALLOWED_FRONTMATTER_KEYS.
    - For the function-context arm, the lens's read clause does not match exactly once.

    Every message is prefixed with the agent name.
    """


def _split_frontmatter(text: str) -> tuple[str, str]:
    """Return (frontmatter_block, body); frontmatter_block excludes the
    delimiting '---' lines. A leading U+FEFF is dropped, so the rendered arm starts with ---.
    Raises ValueError when text has no closed
    leading frontmatter block, or its closer does not start a line."""
    block, body = run_skill_evals.split_agent_frontmatter(text)
    return block.strip("\n"), body


def _parse_tools_field(frontmatter: str) -> frozenset[str]:
    declared_tools = run_skill_evals.parse_frontmatter_block(frontmatter).get("tools")
    return run_skill_evals.declared_tool_names(declared_tools) or frozenset()


def _replace_frontmatter_field(frontmatter: str, field: str, value: str) -> str:
    """Replace field's value in place when present, else append it as a new
    line -- preserves every other field's byte-identical text and relative
    order (the "arm files differ from production only in name, model,
    tools, and the substituted clause" invariant)."""
    pattern = re.compile(rf"(?m)^{re.escape(field)}:.*$")
    if pattern.search(frontmatter):
        return pattern.sub(f"{field}: {value}", frontmatter, count=1)
    return frontmatter + f"\n{field}: {value}"


def _check_rendered_frontmatter(frontmatter: str, agent_name: str) -> None:
    """Raise ArmSnapshotError unless the rendered frontmatter parses and reads back as the bench's
    name, model and tools."""
    try:
        rendered_fields = run_skill_evals.parse_frontmatter_block(frontmatter)
    except ValueError as exc:
        raise ArmSnapshotError(f"{agent_name}: rendered frontmatter does not read back: {exc}") from exc
    expected_fields = {"name": f"bench-{agent_name}", "model": ARM_MODEL_FRONTMATTER_VALUE, "tools": ", ".join(ARM_TOOLS)}
    differing_fields = [
        f"{field} read back as {rendered_fields.get(field)!r}, expected {expected_value!r}"
        for field, expected_value in expected_fields.items()
        if rendered_fields.get(field) != expected_value
    ]
    if differing_fields:
        raise ArmSnapshotError(
            f"{agent_name}: rendered frontmatter does not read back as the arm's name, model and tools: "
            + "; ".join(differing_fields)
        )


def _check_frontmatter_keys(frontmatter: str, agent_name: str) -> None:
    """`frontmatter` must already load as a mapping."""
    # Read as a node tree because a loaded mapping hides a repeated key. Which of two equal keys
    # Claude Code keeps is unverified, so a repeat is refused.
    key_nodes = [key_node for key_node, _value_node in yaml.compose(frontmatter, Loader=yaml.SafeLoader).value]
    # A key tagged `!!merge` merges its value into the top level on load, whatever the key's text.
    # A mapping tagged `!!str` that holds a `=` key loads as that key's value.
    refused_key_tags = sorted({
        node.tag for node in key_nodes
        if not isinstance(node, yaml.ScalarNode) or node.tag != yaml.resolver.BaseResolver.DEFAULT_SCALAR_TAG
    })
    if refused_key_tags:
        raise ArmSnapshotError(
            f"{agent_name}: rendered frontmatter holds a key that is not a string scalar, tagged {refused_key_tags}"
        )
    keys = [node.value for node in key_nodes]
    repeated_keys = sorted({key for key in keys if keys.count(key) > 1})
    if repeated_keys:
        raise ArmSnapshotError(f"{agent_name}: rendered frontmatter repeats the key(s) {repeated_keys}")
    disallowed_keys = sorted(set(keys) - _ALLOWED_FRONTMATTER_KEYS)
    if disallowed_keys:
        raise ArmSnapshotError(
            f"{agent_name}: rendered frontmatter holds the disallowed key(s) {disallowed_keys}, "
            f"allowed are {sorted(_ALLOWED_FRONTMATTER_KEYS)}"
        )


def _substitute_read_clause(body: str, lens: str) -> str:
    clause = LENS_READ_CLAUSES[lens]
    count = body.count(clause)
    if count != 1:
        raise ArmSnapshotError(
            f"{lens}: expected its read clause {clause!r} to occur exactly once in the "
            f"production agent body, found {count}"
        )
    return body.replace(clause, FUNCTION_CONTEXT_CLAUSE, 1)


def _production_agent_text(lens: str, agents_dir: Path) -> str:
    return (agents_dir / f"{lens}.md").read_text(encoding="utf-8")


def _join_agent_text(frontmatter: str, body: str) -> str:
    # body already retains the closing fence's own trailing newline (see
    # _split_frontmatter) -- no "\n" is inserted here, or the reconstructed
    # text would gain a byte-for-byte extra blank line production never had.
    return f"---\n{frontmatter}\n---{body}"


def render_bench_agent(agent_name: str, production_text: str) -> str:
    """Render the bench copy of any agent file, in or outside the lens set, with the body unchanged.

    Every refusal concerns the frontmatter or its closing line, so a caller may change
    the body before or after rendering. Raises ArmSnapshotError for that class's
    frontmatter, tools and closing-line failures.
    """
    try:
        frontmatter, body = _split_frontmatter(production_text)
        declared_tools = _parse_tools_field(frontmatter)
    except ValueError as exc:
        raise ArmSnapshotError(f"{agent_name}: production frontmatter is unreadable: {exc}") from exc
    if body.split("\n", 1)[0].strip():
        raise ArmSnapshotError(f"{agent_name}: production frontmatter's closing --- is not alone on its line")
    missing_tools = set(ARM_TOOLS) - declared_tools
    if missing_tools:
        raise ArmSnapshotError(
            f"{agent_name}: production tools: {sorted(declared_tools)} is missing {sorted(missing_tools)} -- "
            f"an arm can never gain a tool its lens lacks"
        )

    frontmatter = _replace_frontmatter_field(frontmatter, "name", f"bench-{agent_name}")
    frontmatter = _replace_frontmatter_field(frontmatter, "model", ARM_MODEL_FRONTMATTER_VALUE)
    frontmatter = _replace_frontmatter_field(frontmatter, "tools", ", ".join(ARM_TOOLS))
    # The field edits are line-level, so a multi-line, nested or repeated production field
    # can render a value other than the one written.
    _check_rendered_frontmatter(frontmatter, agent_name)
    _check_frontmatter_keys(frontmatter, agent_name)

    return _join_agent_text(frontmatter, body)


def render_arm_agent(arm: str, lens: str, *, agents_dir: Path = AGENTS_DIR) -> str:
    """Render one lens's `bench-<lens>.md` text for `arm` from its
    production agent file under `agents_dir`.

    Raises ArmSnapshotError for the failures that class lists.
    """
    if arm not in KNOWN_ARMS:
        raise ValueError(f"unknown arm {arm!r}, expected one of {sorted(KNOWN_ARMS)}")
    if lens not in LENS_READ_CLAUSES:
        raise ValueError(f"{lens!r} has no known read clause -- not one of the seven lenses the review bench covers")

    try:
        text = _production_agent_text(lens, agents_dir)
    except UnicodeDecodeError as exc:
        raise ArmSnapshotError(f"{lens}: production agent file is not valid UTF-8: {exc}") from exc
    rendered = render_bench_agent(lens, text)

    if arm != ARM_FUNCTION_CONTEXT:
        return rendered
    frontmatter, body = _split_frontmatter(rendered)
    return _join_agent_text(frontmatter, _substitute_read_clause(body, lens))


def snapshot_arm(arm: str, lenses: list[str] | None = None, *, agents_dir: Path = AGENTS_DIR) -> dict[str, str]:
    """Render every lens's `bench-<lens>.md` text for `arm`. Returns
    {lens: rendered_agent_file_text}. See render_arm_agent for the
    per-lens loud-failure checks."""
    lens_names = lenses if lenses is not None else sorted(LENS_READ_CLAUSES)
    return {lens: render_arm_agent(arm, lens, agents_dir=agents_dir) for lens in lens_names}


def install_arm(rendered: dict[str, str], agents_dir: Path) -> None:
    """Write each lens's rendered `bench-<lens>.md` into `agents_dir`. Runs
    copy the snapshot files themselves (runner.build_defect_fixture_spec)."""
    agents_dir.mkdir(parents=True, exist_ok=True)
    for lens, text in rendered.items():
        (agents_dir / f"bench-{lens}.md").write_text(text, encoding="utf-8")


def write_arm_snapshot(arm: str, dest_dir: Path, *, lenses: list[str] | None = None) -> None:
    """`snapshot-arms`' own entry point, run once at freeze time: render and
    write every lens's `bench-<lens>.md` directly under `dest_dir`
    (evals/review_bench/arms/<arm>/), the committed snapshot
    runner.build_defect_fixture_spec copies into each run's fixture."""
    install_arm(snapshot_arm(arm, lenses), dest_dir)
