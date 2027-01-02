"""Finds the test files a changed file leads to: by file name, by import, or by a hand-written override."""
from __future__ import annotations

import ast
import fnmatch
from collections import defaultdict
from collections.abc import Iterable, Mapping
from pathlib import Path, PurePosixPath

from _timing_split import TEST_FILE_PATTERNS

# A module in one of these packages also owns test files that carry the package's test prefix before the module's name.
PACKAGE_TEST_PREFIXES = {
    "claude/.claude/scripts/transcript_analysis": "test_transcript_",
    "evals/review_bench": "test_review_bench_",
    "evals/replay_bench": "test_replay_bench_",
}

# The empty suffix covers extensionless shell scripts.
_SOURCE_SUFFIXES = ("", ".py", ".sh", ".awk")
# conftest.py and helpers.py are imported across whole test trees, and __init__.py is not imported by its file name.
_NO_FAN_OUT_NAMES = frozenset({"conftest.py", "helpers.py", "__init__.py"})

_CLAUDE_TESTS = "claude/.claude/tests"
_HOOKS_TESTS = "claude/.claude/hooks/tests"
_SCRIPTS_TESTS = "claude/.claude/scripts/tests"
_SKILLS_TESTS = "claude-skills/skills/tests"
_CURSOR_ADAPTER = "claude/.claude/scripts/cursor-adapter"
_CURSOR_PACKAGE = f"{_CURSOR_ADAPTER}/cursor_adapter"
_GATES_INVARIANTS_TEST = f"{_SCRIPTS_TESTS}/test_cursor_adapter_gates_invariants.py"

# These pin permission rules or settings keys in both settings.base.json and this repository's own settings.json.
_BOTH_SETTINGS_TESTS = (
    f"{_HOOKS_TESTS}/test_claude_md_excludes.py",
    f"{_HOOKS_TESTS}/test_config_lib.py",
    f"{_HOOKS_TESTS}/test_hook_alignment.py",
    f"{_SCRIPTS_TESTS}/test_review_pr_post.py",
)

# An agent file's frontmatter grants the agent its tools.
_AGENT_NAMES = (
    "Explore",
    "ciso-reviewer",
    "code-writer",
    "comment-discipline-reviewer",
    "plan-architect",
    "review-orchestrator",
    "skill-fidelity-reviewer",
    "staff-analytics-engineer",
    "staff-backend-engineer",
    "staff-data-engineer",
    "staff-frontend-engineer",
    "staff-platform-engineer",
    "staff-product-engineer",
    "staff-sdet",
)
_AGENT_TESTS = (
    f"{_HOOKS_TESTS}/test_agent_roster.py",
    f"{_SKILLS_TESTS}/test_review_dispatch_contracts.py",
    f"{_SCRIPTS_TESTS}/test_cursor_adapter_install_agent_tools_table.py",
)

# The Cursor adapter's JSON tables set how a Cursor tool call reaches the gates and which gaps are excepted.
_CURSOR_TABLE_TESTS = (
    f"{_HOOKS_TESTS}/test_cursor_adapter_gate_matrix_*.py",
    f"{_SCRIPTS_TESTS}/test_cursor_adapter_generate.py",
    f"{_SCRIPTS_TESTS}/test_cursor_adapter_translate.py",
)

# The adapter's shfmt check is spread over check.py, core.py and tools.py, and these tests drive it.
_CURSOR_SHFMT_CHECK_TESTS = (
    f"{_SCRIPTS_TESTS}/test_cursor_adapter_install_prerequisites.py",
    f"{_SCRIPTS_TESTS}/test_cursor_adapter_install_reports.py",
    f"{_SCRIPTS_TESTS}/test_cursor_adapter_install_session_start.py",
)

# Its cases that run each floor-check copy under a bash below the floor skip on the Ubuntu CI job, which has no such bash.
_BASH_FLOOR_TEST = f"{_HOOKS_TESTS}/test_bash_floor.py"

_CI_FRESH_INSTALL_TEST = f"{_CLAUDE_TESTS}/test_ci_fresh_install.py"

# Files whose name does not lead to all of their tests, or leads to another file's tests, mapped to test-file patterns.
# An entry replaces the name match. A test that reads the source and is not listed is left to CI.
# Most tests of the hook registrations in settings.base.json are among those left to CI.
# An empty entry says that no test file is the source's own.
TEST_OVERRIDES: dict[str, tuple[str, ...]] = {
    ".claude/claude-config-identity": (f"{_HOOKS_TESTS}/test_require_stow_reminder.py",),
    ".claude/private-projects-optin": (f"{_HOOKS_TESTS}/test_deny_private_project_refs.py",),
    ".claude/settings.json": (*_BOTH_SETTINGS_TESTS, f"{_SCRIPTS_TESTS}/test_select_tests_ask_rules.py"),
    ".github/workflows/fresh-install.yml": (_CI_FRESH_INSTALL_TEST,),
    ".github/workflows/macos-gate-tests.yml": (
        f"{_CLAUDE_TESTS}/test_ci_macos_gate_workflow.py",
        f"{_CLAUDE_TESTS}/test_ci_python_matches_dev_interpreter.py",
        f"{_HOOKS_TESTS}/test_shfmt_version.py",
    ),
    ".github/workflows/tests.yml": (
        _CI_FRESH_INSTALL_TEST,
        f"{_CLAUDE_TESTS}/test_ci_path_filter.py",
        f"{_CLAUDE_TESTS}/test_ci_python_matches_dev_interpreter.py",
        f"{_CLAUDE_TESTS}/test_ci_workflow_gates.py",
        f"{_HOOKS_TESTS}/test_git_floor.py",
        f"{_HOOKS_TESTS}/test_python_floor.py",
        f"{_HOOKS_TESTS}/test_shfmt_version.py",
        f"{_SCRIPTS_TESTS}/test_ci_python_pin_lib.py",
        f"{_SCRIPTS_TESTS}/test_select_tests.py",
    ),
    ".github/workflows/wsl-install.yml": (_CI_FRESH_INSTALL_TEST,),
    **dict.fromkeys((f"claude/.claude/agents/{name}.md" for name in _AGENT_NAMES), _AGENT_TESTS),
    "claude/.claude/hooks/_config.sh": (
        f"{_CLAUDE_TESTS}/test_config_rows.py",
        _BASH_FLOOR_TEST,
        f"{_HOOKS_TESTS}/test_config_lib.py",
        f"{_SCRIPTS_TESTS}/test_config_parser_parity.py",
        f"{_SCRIPTS_TESTS}/test_config_py.py",
        # Each has a case that runs _config.sh under a bash below the floor and skips on the Ubuntu CI job.
        f"{_HOOKS_TESTS}/test_announce_branch_review_history.py",
        f"{_HOOKS_TESTS}/test_check_hook_dependencies.py",
        f"{_HOOKS_TESTS}/test_install_sh_bash_floor.py",
        f"{_HOOKS_TESTS}/test_record_session_config_keys.py",
    ),
    "claude/.claude/hooks/_settings-permissions-lib.sh": (
        f"{_HOOKS_TESTS}/test_settings_permissions_lib.py",
        f"{_SCRIPTS_TESTS}/test_cursor_adapter_gates_permissions.py",
        _GATES_INVARIANTS_TEST,
    ),
    "claude/.claude/hooks/config-keys.psv": (
        f"{_HOOKS_TESTS}/test_config_lib.py",
        f"{_HOOKS_TESTS}/test_lib_config_gates.py",
        f"{_SCRIPTS_TESTS}/test_config_parser_parity.py",
        f"{_SCRIPTS_TESTS}/test_config_py.py",
        f"{_SCRIPTS_TESTS}/test_config_set.py",
    ),
    "claude/.claude/settings.base.json": (
        *_BOTH_SETTINGS_TESTS,
        f"{_HOOKS_TESTS}/test_advance_past_commit_stall.py",
        f"{_HOOKS_TESTS}/test_config_set_doc_call_sites.py",
        f"{_HOOKS_TESTS}/test_doc_counts.py",
        f"{_HOOKS_TESTS}/test_enforce_marker_script_shape.py",
        f"{_HOOKS_TESTS}/test_guard_settings_session_keys.py",
        f"{_HOOKS_TESTS}/test_install_sh_settings_render.py",
        f"{_SCRIPTS_TESTS}/test_claude_enable_tool.py",
        f"{_SCRIPTS_TESTS}/test_cursor_adapter_gates_permissions.py",
        f"{_SCRIPTS_TESTS}/test_cursor_adapter_translate.py",
        f"{_SCRIPTS_TESTS}/test_render_settings.py",
        f"{_SKILLS_TESTS}/test_review_orchestrator_and_review_pr.py",
        f"{_SKILLS_TESTS}/test_skills.py",
    ),
    "claude/.claude/settings.json": (f"{_HOOKS_TESTS}/test_hook_alignment.py",),
    "claude/.claude/hooks/evaluate-code-writer-self-review.py": (
        f"{_HOOKS_TESTS}/test_send_back_skipped_self_review.py",
        f"{_HOOKS_TESTS}/test_shell_syntax_tree_contract.py",
    ),
    "claude/.claude/hooks/parse-manifest-dependencies.py": (f"{_HOOKS_TESTS}/test_ask_new_dependency_disclosure.py",),
    # _lib.sh's _lib_shell_parse runs it as a subprocess no import shows.
    # Editing it selects no test of _lib.sh, so its _lib.sh-level, hook and gate consumers are listed here.
    # test_hook_alignment.py scans its docstring for design-decision citations.
    "claude/.claude/hooks/shell-syntax-tree.py": (
        f"{_HOOKS_TESTS}/test_check_hook_dependencies.py",
        f"{_HOOKS_TESTS}/test_deny_escaped_backticks_in_pr_body.py",
        f"{_HOOKS_TESTS}/test_deny_pii_in_commits*.py",
        f"{_HOOKS_TESTS}/test_deny_private_project_refs*.py",
        f"{_HOOKS_TESTS}/test_hook_alignment.py",
        f"{_HOOKS_TESTS}/test_lib_command_words.py",
        f"{_HOOKS_TESTS}/test_lib_shfmt_dependency_cause.py",
        f"{_HOOKS_TESTS}/test_require_worktree_for_git_writes.py",
        f"{_HOOKS_TESTS}/test_send_back_skipped_self_review.py",
        f"{_HOOKS_TESTS}/test_shell_syntax_tree_*.py",
        *_CURSOR_SHFMT_CHECK_TESTS,
    ),
    "claude/.claude/scripts/_direnv-lib.sh": (f"{_SCRIPTS_TESTS}/test_ci_watch.py",),
    "claude/.claude/scripts/_named_tests.py": (
        f"{_SCRIPTS_TESTS}/test_named_tests.py",
        f"{_SCRIPTS_TESTS}/test_select_tests*.py",
        f"{_SCRIPTS_TESTS}/test_transcript_analysis_module_test_files.py",
    ),
    # Selection follows no import from a source file, so the tests of the scripts that import this module are listed.
    "claude/.claude/scripts/_preflight_common.py": (
        f"{_SCRIPTS_TESTS}/test__preflight_common.py",
        f"{_SCRIPTS_TESTS}/test_plan_push_preflight.py",
        f"{_SCRIPTS_TESTS}/test_plan_shape.py",
        f"{_SCRIPTS_TESTS}/test_pr_create_preflight.py",
        f"{_SCRIPTS_TESTS}/test_ready_for_review_run.py",
    ),
    "claude/.claude/scripts/_plugin-install-lib.sh": (
        f"{_HOOKS_TESTS}/test_install_sh_project_scope_plugins.py",
        f"{_SCRIPTS_TESTS}/test_install_dev.py",
    ),
    # The name match finds only the library's own test file, and the script that sources it has a second one.
    "claude/.claude/scripts/_review-reuse-lib.sh": (
        f"{_SCRIPTS_TESTS}/test_review_reuse_lib.py",
        f"{_SCRIPTS_TESTS}/test_pr_diff_against_base_review_file.py",
    ),
    # test_shfmt_version.py ties the library's amd64 digest to the CI pin.
    "claude/.claude/scripts/_shfmt-install-lib.sh": (
        f"{_HOOKS_TESTS}/test_shfmt_version.py",
        f"{_HOOKS_TESTS}/test_shfmt_install_lib.py",
    ),
    "claude/.claude/scripts/_skill_auxiliary_files.py": (
        f"{_SKILLS_TESTS}/test_skill_citation_grammar.py",
        f"{_SKILLS_TESTS}/test_skill_url_placement.py",
    ),
    # cleanup-merged-branches.sh runs it by path, and its name leads to none of that script's tests.
    "claude/.claude/scripts/classify-branch-prs.py": (
        f"{_SCRIPTS_TESTS}/test_classify_branch_prs.py",
        f"{_SCRIPTS_TESTS}/test_cleanup_merged_branches*.py",
    ),
    "claude/.claude/scripts/ensure-settings-render.sh": (f"{_HOOKS_TESTS}/test_install_sh_ensure_settings_render_rc.py",),
    # cleanup-idle-open-pr-worktrees.sh runs it by path, and its name leads to none of that script's tests.
    "claude/.claude/scripts/pick-open-pr-per-branch.py": (
        f"{_SCRIPTS_TESTS}/test_pick_open_pr_per_branch.py",
        f"{_SCRIPTS_TESTS}/test_cleanup_idle_open_pr_worktrees*.py",
    ),
    # plan-shape.py imports it, and no import is followed from one script to another.
    "claude/.claude/scripts/plan_series.py": (
        f"{_SCRIPTS_TESTS}/test_plan_series.py",
        f"{_SCRIPTS_TESTS}/test_plan_shape.py",
    ),
    # update-claude-config-plugins.sh runs it by path, and its name leads to none of that script's tests.
    "claude/.claude/scripts/read-claude-config-plugins.py": (
        f"{_SCRIPTS_TESTS}/test_read_claude_config_plugins.py",
        f"{_SCRIPTS_TESTS}/test_update_claude_config_plugins*.py",
    ),
    "claude/.claude/scripts/render-settings.sh": (
        f"{_SCRIPTS_TESTS}/test_cursor_adapter_install_settings_render.py",
        f"{_SCRIPTS_TESTS}/test_render_settings.py",
        f"{_HOOKS_TESTS}/test_guard_settings_session_keys.py",
        f"{_HOOKS_TESTS}/test_install_sh_ensure_settings_render_rc.py",
        f"{_HOOKS_TESTS}/test_install_sh_settings_render.py",
    ),
    "claude/.claude/scripts/transcript_analysis/cache_rebuild_rules.py": (
        f"{_SCRIPTS_TESTS}/test_transcript_cache_rebuild_ttl_rules.py",
    ),
    f"{_CURSOR_PACKAGE}/attribution_reports.py": (
        f"{_SCRIPTS_TESTS}/test_cursor_adapter_gates_attribution.py",
        f"{_SCRIPTS_TESTS}/test_cursor_adapter_install_check_state.py",
    ),
    f"{_CURSOR_PACKAGE}/check.py": (
        f"{_SCRIPTS_TESTS}/test_cursor_adapter_install_check_state.py",
        *_CURSOR_SHFMT_CHECK_TESTS,
    ),
    f"{_CURSOR_PACKAGE}/cli.py": (f"{_SCRIPTS_TESTS}/test_cursor_adapter_install_roundtrip.py",),
    f"{_CURSOR_PACKAGE}/core.py": (
        f"{_SCRIPTS_TESTS}/test_cursor_adapter_package.py",
        *_CURSOR_SHFMT_CHECK_TESTS,
    ),
    f"{_CURSOR_PACKAGE}/hooks_json.py": (
        f"{_SCRIPTS_TESTS}/test_cursor_adapter_install_reports.py",
        f"{_SCRIPTS_TESTS}/test_cursor_adapter_install_roundtrip.py",
        f"{_SCRIPTS_TESTS}/test_cursor_adapter_install_settings_render.py",
    ),
    f"{_CURSOR_PACKAGE}/install.py": (f"{_SCRIPTS_TESTS}/test_cursor_adapter_install_*.py",),
    f"{_CURSOR_PACKAGE}/sandbox.py": (f"{_SCRIPTS_TESTS}/test_cursor_adapter_install_sandbox_*.py",),
    f"{_CURSOR_PACKAGE}/tools.py": (
        f"{_SCRIPTS_TESTS}/test_cursor_adapter_generate.py",
        f"{_SCRIPTS_TESTS}/test_cursor_adapter_install_agent_tools_table.py",
        *_CURSOR_SHFMT_CHECK_TESTS,
    ),
    f"{_CURSOR_PACKAGE}/uninstall.py": (f"{_SCRIPTS_TESTS}/test_cursor_adapter_install_uninstall.py",),
    f"{_CURSOR_ADAPTER}/field-table.json": _CURSOR_TABLE_TESTS,
    f"{_CURSOR_ADAPTER}/parity-exceptions.json": _CURSOR_TABLE_TESTS,
    f"{_CURSOR_ADAPTER}/tool-map.json": (
        *_CURSOR_TABLE_TESTS,
        f"{_SCRIPTS_TESTS}/test_cursor_adapter_gates_self_protection.py",
    ),
    f"{_CURSOR_ADAPTER}/gate-agent-tools.sh": (
        f"{_SCRIPTS_TESTS}/test_cursor_adapter_gates_attribution.py",
        _GATES_INVARIANTS_TEST,
    ),
    f"{_CURSOR_ADAPTER}/gate-credential-exposure.sh": (
        f"{_SCRIPTS_TESTS}/test_cursor_adapter_gates_credential.py",
        _GATES_INVARIANTS_TEST,
    ),
    f"{_CURSOR_ADAPTER}/gate-credential-output.sh": (
        f"{_SCRIPTS_TESTS}/test_cursor_adapter_gates_credential.py",
        _GATES_INVARIANTS_TEST,
    ),
    f"{_CURSOR_ADAPTER}/gate-self-protection.sh": (
        f"{_SCRIPTS_TESTS}/test_cursor_adapter_gates_self_protection.py",
        _GATES_INVARIANTS_TEST,
    ),
    f"{_CURSOR_ADAPTER}/gate-settings-permissions.sh": (
        f"{_SCRIPTS_TESTS}/test_cursor_adapter_gates_permissions.py",
        _GATES_INVARIANTS_TEST,
    ),
    f"{_CURSOR_ADAPTER}/hook-shim.py": (
        f"{_SCRIPTS_TESTS}/test_cursor_adapter_shim_*.py",
        f"{_SCRIPTS_TESTS}/test_cursor_adapter_gates_attribution_case.py",
        f"{_SCRIPTS_TESTS}/test_cursor_adapter_install_agent_tools_table.py",
    ),
    # The test pins that this skill grants no tool.
    "claude-skills/skills/durable-text/SKILL.md": (f"{_SKILLS_TESTS}/test_durable_text_skill.py",),
    "claude-skills/skills/resume-context/SKILL.md": (f"{_SKILLS_TESTS}/test_handoff_and_resume_skills.py",),
    "plugins/lovable-cloud/hooks/hooks.json": (f"{_HOOKS_TESTS}/test_hook_alignment.py",),
    "plugins/npm-semver/hooks/hooks.json": (f"{_HOOKS_TESTS}/test_hook_alignment.py",),
    "plugins/plugin-semver/hooks/hooks.json": (f"{_HOOKS_TESTS}/test_hook_alignment.py",),
    "plugins/skill-management/hooks/hooks.json": (
        f"{_HOOKS_TESTS}/test_hook_alignment.py",
        f"{_HOOKS_TESTS}/test_provision_validator_venv.py",
        f"{_HOOKS_TESTS}/test_require_skill_review.py",
    ),
    # Each plugin's _lib.sh shares its name with the hooks' _lib.sh, so a name match would select the hooks library's
    # tests for it.
    "plugins/lovable-cloud/hooks/_lib.sh": ("plugins/lovable-cloud/tests/test_*.py", _BASH_FLOOR_TEST),
    "plugins/npm-semver/hooks/_lib.sh": (f"{_HOOKS_TESTS}/test_require_npm_version_bump.py", _BASH_FLOOR_TEST),
    "plugins/plugin-semver/hooks/_lib.sh": (f"{_HOOKS_TESTS}/test_require_plugin_version_bump.py", _BASH_FLOOR_TEST),
    "plugins/skill-management/hooks/_lib.sh": (
        f"{_HOOKS_TESTS}/test_lib_skill_management_plugin_lib.py",
        f"{_HOOKS_TESTS}/test_require_skill_review.py",
        _BASH_FLOOR_TEST,
    ),
    "plugins/lovable-cloud/lib/token-path.sh": (
        "plugins/lovable-cloud/tests/test_new_migration.py",
        "plugins/lovable-cloud/tests/test_validate_migration_filename.py",
    ),
    "scripts/_ci-fresh-install-lib.sh": (_CI_FRESH_INSTALL_TEST, f"{_CLAUDE_TESTS}/test_ci_fresh_install_lib.py"),
    "scripts/ci-fresh-install.sh": (_CI_FRESH_INSTALL_TEST,),
    "scripts/ci-install-pinned-shfmt.sh": (f"{_HOOKS_TESTS}/test_shfmt_version.py",),
    "scripts/dev/fork-topology-probe.sh": (),
    # test_shellcheck.py runs this script too. It is left to CI because it lints every shell file.
    "scripts/list-shell-files.sh": (
        f"{_HOOKS_TESTS}/test_shell_dialect.py",
        f"{_HOOKS_TESTS}/test_shell_lib_function_liveness.py",
    ),
}

# The files record-cost-ledgers.py's tests copy, and the files that register the pr-cost flags it passes.
_RECORD_COST_LEDGERS_DEPENDENCIES = (
    "claude/.claude/hooks/config-keys.psv",
    "claude/.claude/scripts/_config.py",
    "claude/.claude/scripts/_config_dir.py",
    "claude/.claude/scripts/transcript_analysis/pr_cost.py",
    "claude/.claude/scripts/transcript_analysis/scope.py",
)

# Tests added to what a matching file's name or override selects.
# test_hook_alignment.py holds each hook gate's bad-input, missing-_lib.sh and missing-jq cases.
ADDED_TESTS: dict[str, tuple[str, ...]] = {
    "claude/.claude/hooks/*.sh": (f"{_HOOKS_TESTS}/test_hook_alignment.py",),
    "plugins/*/hooks/*.sh": (f"{_HOOKS_TESTS}/test_hook_alignment.py",),
    **dict.fromkeys(_RECORD_COST_LEDGERS_DEPENDENCIES, (f"{_SCRIPTS_TESTS}/test_record_cost_ledgers.py",)),
}


def is_test_file(path: str) -> bool:
    parts = PurePosixPath(path).parts
    return "fixtures" not in parts and any(fnmatch.fnmatch(parts[-1], pattern) for pattern in TEST_FILE_PATTERNS)


def _is_test_support_module(path: str) -> bool:
    """A module that test files import and pytest does not collect."""
    module_path = PurePosixPath(path)
    return (
        module_path.suffix == ".py"
        and not is_test_file(path)
        and "fixtures" not in module_path.parts
        and ("tests" in module_path.parts or module_path.stem.endswith("_test_helpers"))
    )


def is_named_source(path: str) -> bool:
    source_path = PurePosixPath(path)
    return (
        source_path.suffix in _SOURCE_SUFFIXES
        and not is_test_file(path)
        and not _is_test_support_module(path)
        and not {"tests", "fixtures"} & set(source_path.parts)
        and source_path.name not in ("conftest.py", "__init__.py")
    )


def _name_keys(source: str) -> set[str]:
    source_path = PurePosixPath(source)
    stem = source_path.stem.replace("-", "_")
    keys = {f"test_{stem}", f"test_{stem.lstrip('_')}"}
    package_prefix = PACKAGE_TEST_PREFIXES.get(str(source_path.parent))
    if package_prefix:
        keys.add(f"{package_prefix}{stem.lstrip('_')}")
    return keys


def longest_name_match(test_stem: str, names: Iterable[str]) -> str | None:
    matching_names = [name for name in names if test_stem == name or test_stem.startswith(f"{name}_")]
    return max(matching_names, key=len, default=None)


def owning_module(test_stem: str, module_names: Iterable[str], *, prefix: str) -> str | None:
    """The module a test file named `<prefix><module>[_<seam>]` belongs to."""
    matched_name = longest_name_match(test_stem, [f"{prefix}{module}" for module in module_names])
    return None if matched_name is None else matched_name.removeprefix(prefix)


def _name_matched_tests(sources: Iterable[str], test_files: Iterable[str]) -> dict[str, set[str]]:
    """Gives each test file to the sources holding the longest name that matches it."""
    sources_by_key: defaultdict[str, set[str]] = defaultdict(set)
    for source in sources:
        for key in _name_keys(source):
            sources_by_key[key].add(source)
    tests_by_source: defaultdict[str, set[str]] = defaultdict(set)
    for test_file in test_files:
        key = longest_name_match(PurePosixPath(test_file).stem, sources_by_key)
        if key is not None:
            for source in sources_by_key[key]:
                tests_by_source[source].add(test_file)
    return tests_by_source


def matching_test_files(patterns: Iterable[str], repo_files: Iterable[str]) -> set[str]:
    patterns = tuple(patterns)
    return {
        path for path in repo_files
        if is_test_file(path) and any(fnmatch.fnmatchcase(path, pattern) for pattern in patterns)
    }


def _imported_module_basenames(source_text: str) -> set[str]:
    basenames: set[str] = set()
    for node in ast.walk(ast.parse(source_text)):
        if isinstance(node, ast.Import):
            basenames.update(alias.name.rsplit(".", 1)[-1] for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                basenames.add(node.module.rsplit(".", 1)[-1])
            basenames.update(alias.name for alias in node.names)
    return basenames


def _read_imports(paths: Iterable[str], *, repo_root: Path) -> dict[str, set[str]]:
    imports_by_path: dict[str, set[str]] = {}
    for path in paths:
        try:
            imports_by_path[path] = _imported_module_basenames((repo_root / path).read_text(encoding="utf-8"))
        except (OSError, SyntaxError, ValueError):
            # pytest reports an unreadable or unparsable module when a test that is that module, or imports it, runs.
            imports_by_path[path] = set()
    return imports_by_path


def _tests_importing(module_stem: str, imports_by_path: Mapping[str, set[str]]) -> set[str]:
    """The test files that import module_stem, directly or through test support modules."""
    importing_tests: set[str] = set()
    seen_stems = {module_stem}
    pending_stems = [module_stem]
    while pending_stems:
        stem = pending_stems.pop()
        for path, imported_basenames in imports_by_path.items():
            if stem not in imported_basenames:
                continue
            importer_stem = PurePosixPath(path).stem
            if is_test_file(path):
                importing_tests.add(path)
            elif importer_stem not in seen_stems:
                seen_stems.add(importer_stem)
                pending_stems.append(importer_stem)
    return importing_tests


def tests_for_changed_paths(
    changed_paths: Iterable[str], repo_files: Iterable[str], *, repo_root: Path,
) -> dict[str, set[str]]:
    """repo_files lists only files that exist."""
    changed_paths = list(changed_paths)
    repo_files = list(repo_files)
    test_files = {path for path in repo_files if is_test_file(path)}
    # A deleted source is absent from repo_files and still has tests to run.
    sources = {path for path in [*repo_files, *changed_paths] if is_named_source(path)}
    tests_by_source = _name_matched_tests(sources, test_files)
    imports_by_path: dict[str, set[str]] | None = None

    selected: dict[str, set[str]] = {}
    for path in changed_paths:
        if path in TEST_OVERRIDES:
            tests = matching_test_files(TEST_OVERRIDES[path], test_files)
        else:
            tests = set(tests_by_source.get(path, ()))
        for pattern, added_tests in ADDED_TESTS.items():
            if fnmatch.fnmatchcase(path, pattern):
                tests |= matching_test_files(added_tests, test_files)
        if path in test_files:
            tests.add(path)
        changed_name = PurePosixPath(path).name
        if (is_test_file(path) or _is_test_support_module(path)) and changed_name not in _NO_FAN_OUT_NAMES:
            if imports_by_path is None:
                imports_by_path = _read_imports(
                    (
                        candidate for candidate in repo_files
                        if (candidate in test_files or _is_test_support_module(candidate))
                        and PurePosixPath(candidate).name not in _NO_FAN_OUT_NAMES
                    ),
                    repo_root=repo_root,
                )
            tests |= _tests_importing(PurePosixPath(path).stem, imports_by_path)
        selected[path] = tests
    return selected
