"""The `install` command and the checks and helpers it runs."""

import contextlib
import json
import os
import re
import shlex
import stat

from .core import (
    ACCEPTANCE_ONLY_LINE,
    ADAPTER_FILE_NAME,
    AGENTS_DIRECTORY_NAME,
    BASH_FLOOR,
    HOOKS_JSON_NAME,
    HOOKS_JSON_VERSION,
    INSTALL_RECORD_NAME,
    LOAD_FAILURES,
    MANIFEST_NAME,
    PRE_IMAGE_NAME,
    PRE_IMAGE_NONE_NAME,
    RUN_MODE_ACCEPTANCE_LABEL,
    RUN_MODE_LABEL,
    RUN_MODE_LINE,
    SANDBOX_PENDING_NAME,
    SELF_CHECK_FIX_SENTENCE,
    SHIM_FILE_NAME,
    STATE_DIR_NAME,
    STOW_FIX_SENTENCE,
    TOOL_MAP_FILE_NAME,
    VERSION_FIX_SENTENCE,
    WRAPPER_CANDIDATES,
    AdapterError,
    PartialWriteError,
    Unconfirmed,
    adapter_directory,
    checkout_claude_directory,
    checkpoint,
    cursor_directory,
    durable_write,
    json_bytes,
    load_error_name,
    load_shim,
    make_private_directory,
    read_bytes_or_none,
    read_bytes_or_refuse,
    read_json_object,
    read_regular_bytes,
    record_directory,
    stow_adapter_path,
    stow_shim_path,
    sweep_temp_debris,
)
from .hooks_json import (
    bounded_text,
    classify_hooks,
    generate_entries,
    has_current_version,
    hooks_object,
    ownership,
    parse_command,
    pre_image_hooks_of,
    print_set,
    read_live_hooks,
    refuse_unsafe_targets,
)
from .sandbox import (
    engineer_listed_sandbox_directories,
    plan_sandbox_grant,
    recorded_sandbox_paths,
    write_sandbox_file,
    write_sandbox_records,
)
from .tools import (
    bare_python_check,
    bash_floor_status,
    discover_tools,
    find_tool,
    floor_text,
    format_version,
    probe_or_stall,
    record_environment,
    record_or_none,
    run_self_check,
    self_check_failure_lines,
    shim_load_failure_text,
    validate_config_directory,
)

# --- install ---


def desired_record(tool_paths, routed_config_dir, shim, acceptance_only):
    tool_map_path = os.path.join(adapter_directory(), TOOL_MAP_FILE_NAME)
    tool_map = read_json_object(tool_map_path)
    # The shim's own predicate, so install refuses the map the shim would refuse at every call.
    if not shim.tool_map_is_usable(tool_map):
        raise AdapterError(f"{tool_map_path} is not a tool map the shim accepts, so every hook would deny. {STOW_FIX_SENTENCE}")
    record = {
        "routed_config_dir": routed_config_dir,
        "contract_version": shim.CONTRACT_VERSION,
        "tool_paths": tool_paths,
        "tool_map": tool_map,
    }
    if acceptance_only:
        record["acceptance_only"] = True
    return record


# The agent names the table takes: every shipped agent file's name fits, `Explore`'s capital included.
AGENT_NAME_PATTERN = r"[A-Za-z][A-Za-z0-9-]*"
DISALLOWED_TOOLS_KEY = "disallowedTools"
TABLE_KEYS = ("name", "tools")
# The one unindented line shape the reader takes besides a blank line or a comment, so a key YAML would decode to a table key
# in a quoted, escaped, tagged, anchored or `? ` form is refused rather than read as some other key.
FRONTMATTER_KEY_LINE = re.compile(r"([A-Za-z][A-Za-z0-9_-]*):(?: (.*))?")
TOOL_LIST_PATTERN = r"[A-Za-z][A-Za-z0-9_]*(?:[ \t]*,[ \t]*[A-Za-z][A-Za-z0-9_]*)*"


def table_fields(path, frontmatter):
    """The `name` and `tools` values of an agent file's frontmatter lines, never a table less restrictive than a YAML read.

    Raises AdapterError naming the file for an unindented line outside FRONTMATTER_KEY_LINE, a `disallowedTools` key, a
    repeated table key, a table key whose value continues on the next line, or a `tools` value that is not TOOL_LIST_PATTERN.
    An indented line is skipped. The instruction comes first because `check` cuts a message at PRINT_VALUE_MAX_CHARS."""
    fields = {}
    for index, line in enumerate(frontmatter):
        if not line or line[0] in " \t#":
            continue
        key_line = FRONTMATTER_KEY_LINE.fullmatch(line)
        if key_line is None:
            raise AdapterError(
                "Write each unindented frontmatter line as `key: value`, a `#` comment or a blank line, then re-run `install`. "
                f"File: {path}"
            )
        key, value = key_line.group(1), (key_line.group(2) or "").strip()
        if key == DISALLOWED_TOOLS_KEY:
            # The table applies no denylist, so the agent would run with more tools than Claude Code gives it.
            raise AdapterError(f"Replace `{DISALLOWED_TOOLS_KEY}` with a `tools:` line, then re-run `install`. File: {path}")
        if key not in TABLE_KEYS:
            continue
        following = frontmatter[index + 1] if index + 1 < len(frontmatter) else ""
        if key in fields or following[:1] in (" ", "\t"):
            raise AdapterError(f"Write `{key}` once, on one line, then re-run `install`. File: {path}")
        if key == "tools" and not re.fullmatch(TOOL_LIST_PATTERN, value):
            raise AdapterError(
                f"Write the `tools` value as a plain comma-separated list of tool names, then re-run `install`. File: {path}"
            )
        fields[key] = value
    return fields


def agent_tools_table(agents_directory):
    """The allowlist table: each agent file's `name` to its `tools:` list, or to None for a file with no `tools:` line.

    Raises AdapterError for a directory with no agent file. It raises, naming the file, for each of these:
    - The file cannot be read.
    - Its frontmatter has no `---` fences.
    - Its frontmatter has no `name`.
    - Its name is outside AGENT_NAME_PATTERN.
    - Its name is one another file has.
    - Its name differs only in letter case from an earlier file's name or from a built-in name the shim lists.
    - `table_fields` refuses it."""
    shim = load_shim()
    table = {}
    path_of_name = {}
    try:
        file_names = sorted(name for name in os.listdir(agents_directory) if name.endswith(".md"))
    except OSError as error:
        raise AdapterError(f"{agents_directory} cannot be listed ({load_error_name(error)}). {STOW_FIX_SENTENCE}") from error
    if not file_names:
        raise AdapterError(
            f"{agents_directory} holds no agent `.md` file, so the allowlist table would limit no agent. {STOW_FIX_SENTENCE}"
        )
    for file_name in file_names:
        path = os.path.join(agents_directory, file_name)
        try:
            lines = read_regular_bytes(path).decode("utf-8", errors="replace").split("\n")
        except OSError as error:
            raise AdapterError(f"{path} cannot be read ({load_error_name(error)}). {STOW_FIX_SENTENCE}") from error
        closing = lines.index("---", 1) if lines[0] == "---" and "---" in lines[1:] else None
        fields = table_fields(path, lines[1:closing] if closing is not None else [])
        name = fields.get("name")
        if not name or name in table:
            raise AdapterError(
                f"{path} has no frontmatter `name`, or another agent file has its name. "
                "Give the file a `name` no other agent file has, then re-run `install`."
            )
        if not re.fullmatch(AGENT_NAME_PATTERN, name):
            raise AdapterError(
                f"{path} has a frontmatter `name` outside the agent-name grammar {AGENT_NAME_PATTERN}. "
                "Rename it to fit the grammar, then re-run `install`."
            )
        target = shim.fold_agent_type(name, table)
        if target != name:
            other = f"{target!r} in {path_of_name[target]}" if target in path_of_name else f"the harness built-in name {target!r}"
            raise AdapterError(
                f"{path} has the frontmatter `name` {name!r}, which differs only in letter case from {other}. Agent names are "
                "compared with letter case ignored. Give the file a `name` that differs otherwise, then re-run `install`."
            )
        path_of_name[name] = path
        tools = fields.get("tools")
        table[name] = None if tools is None else [tool.strip() for tool in tools.split(",")]
    return table


MISSING_PREREQUISITE_PROBLEM = "is missing"
NOT_EXECUTABLE_FIX_SENTENCE = "Restore the file's execute mode in the checkout."


def prerequisite_fix_sentence(problem):
    """Stowing restores a missing file but not the mode of a file that is present."""
    return STOW_FIX_SENTENCE if problem == MISSING_PREREQUISITE_PROBLEM else NOT_EXECUTABLE_FIX_SENTENCE


def missing_prerequisites(emitted):
    """(path, problem) for each runtime file or hook script an emitted entry runs that is absent, or for a hook script that
    is not executable, sorted by path."""
    needed = {stow_shim_path(), stow_adapter_path()}
    scripts = set()
    for item in emitted:
        parsed = parse_command(item.entry["command"])
        script = parsed.argument_value("--script")
        if script is not None:
            scripts.add(script)
    problems = []
    for path in sorted(needed | scripts):
        if not os.path.isfile(path):
            problems.append((path, MISSING_PREREQUISITE_PROBLEM))
        elif path in scripts and not os.access(path, os.X_OK):
            problems.append((path, "is not executable"))
    return problems


def check_prerequisites(emitted):
    """Refuses, naming the first file, when a runtime file or hook script an emitted entry runs is absent, or a hook script
    is not executable."""
    problems = missing_prerequisites(emitted)
    if problems:
        path, problem = problems[0]
        raise AdapterError(
            f"{path} {problem}, so an entry the install would write could not run. {prerequisite_fix_sentence(problem)}"
        )


def invocation(subcommand):
    """The full command that runs one adapter subcommand from a terminal."""
    return f"python3 {shlex.quote(stow_adapter_path())} {subcommand}"


def step_reached_text(reached):
    """Where a failed command stopped. `reached` is the last step name it recorded, or "none" before its first."""
    return "before its first step finished" if reached == "none" else f"after the step {reached}"


def failing_file_text(error):
    """The file an OSError names, else a general phrase."""
    filename = getattr(error, "filename", None)
    return filename if isinstance(filename, str) else "a file this command writes"


def post_write_failure(error, reached, instruction):
    """The one message for an error after the command's first write."""
    where = failing_file_text(error)
    return PartialWriteError(
        f"{where} failed ({load_error_name(error)}) {step_reached_text(reached)}. hooks.json and the adapter's files "
        f"may be partly written, and the next `uninstall` completes or removes them. {instruction}"
    )


def merge_hooks(document, live_hooks, emitted):
    """The merged document: every non-owned and foreign entry stays in place, and the emitted entries follow them."""
    merged_hooks = {}
    for event, items in live_hooks.items():
        kept = [item for item in items if ownership(item) != "owned"]
        if kept:
            merged_hooks[event] = kept
    for event, items in hooks_object(emitted).items():
        merged_hooks.setdefault(event, []).extend(items)
    merged = dict(document) if document is not None else {"version": HOOKS_JSON_VERSION}
    merged["hooks"] = merged_hooks
    return merged


def has_owned_entry(live_hooks):
    return any(ownership(item) == "owned" for items in live_hooks.values() for item in items)


def pre_image_state(directory):
    """('present', bytes), ('none', None) or (None, None) for the pre-install file the directory holds."""
    present = read_bytes_or_refuse(os.path.join(directory, PRE_IMAGE_NAME))
    if present is not None:
        return "present", present
    if os.path.exists(os.path.join(directory, PRE_IMAGE_NONE_NAME)):
        return "none", None
    return None, None


def load_shim_or_refuse(command_name, fix_sentence=SELF_CHECK_FIX_SENTENCE):
    """The shim, or an AdapterError naming the failed load, for a command that writes nothing before it has the shim."""
    try:
        return load_shim()
    except LOAD_FAILURES as error:
        raise AdapterError(shim_load_failure_text(error, f"`{command_name}` cannot run", fix_sentence)) from error


def refuse_unstowed_adapter():
    """Refuses unless the adapter and shim this run loaded are the stowed files, so no input `install` reads from a
    checkout reaches the record the stowed shim reads.

    Each pair compares as resolved paths and not as inodes, because a hard link to a stowed file shares its inode while its
    sibling files differ. Paths compare as spelled once links resolve, so a case variant of the checkout's path refuses
    too. A path that does not resolve refuses."""
    pairs = (
        (os.path.join(adapter_directory(), ADAPTER_FILE_NAME), stow_adapter_path()),
        (os.path.join(adapter_directory(), SHIM_FILE_NAME), stow_shim_path()),
    )
    for running, stowed in pairs:
        try:
            matches = os.path.realpath(running, strict=True) == os.path.realpath(stowed, strict=True)
        except OSError:
            matches = False
        if not matches:
            raise AdapterError(
                f"`install` refuses to run from {running}, which is not the stowed file {stowed}, because it would record "
                f"that checkout's files for every Cursor session. Nothing was written. Run `{invocation('install')}`, "
                "with the same arguments."
            )


def run_install(arguments):
    shim = load_shim_or_refuse("install")
    routed = validate_config_directory(arguments.config_dir)
    directory = record_directory()
    existing = record_or_none()
    if existing is not None and existing["routed_config_dir"] != routed:
        raise AdapterError(
            f"An install already routes {existing['routed_config_dir']}. `install` with another config dir refuses, "
            "because hooks.json is machine-wide. Run `uninstall` first."
        )
    state_dir = os.path.join(routed, STATE_DIR_NAME)
    if os.path.islink(state_dir) or (os.path.exists(state_dir) and not os.path.isdir(state_dir)):
        raise AdapterError(f"{state_dir} is not a real directory. Remove it, then re-run `install`.")
    refuse_unsafe_targets(state_dir)
    tool_paths = discover_tools()
    cause = bare_python_check(tool_paths, routed)
    if cause is not None:
        raise AdapterError(cause)
    bash_cause = bare_bash_check(tool_paths, routed)
    if bash_cause is not None:
        raise AdapterError(bash_cause)
    record = desired_record(tool_paths, routed, shim, arguments.acceptance_only)
    python_path = tool_paths["python3"]
    wrapper = next(path for name, path in tool_paths.items() if name in WRAPPER_CANDIDATES)
    emitted = generate_entries(python_path=python_path)
    check_prerequisites(emitted)
    record[shim.AGENT_TOOLS_RECORD_KEY] = agent_tools_table(os.path.join(checkout_claude_directory(), AGENTS_DIRECTORY_NAME))
    result = run_self_check(python_path, wrapper)
    if result.failures:
        raise AdapterError("\n".join(self_check_failure_lines(result, python_path, wrapper)))
    refuse_unstowed_adapter()
    hooks_path = os.path.join(cursor_directory(), HOOKS_JSON_NAME)
    refuse_unsafe_targets(cursor_directory(), directory, hooks_path)
    raw, document, live_hooks = read_live_hooks(hooks_path)
    if document is not None and not has_current_version(document):
        found_version = bounded_text(json.dumps(document["version"])) if "version" in document else "absent"
        raise AdapterError(
            f"{hooks_path} has the top-level version {found_version}, and the adapter writes only version "
            f"{HOOKS_JSON_VERSION} files. {VERSION_FIX_SENTENCE} Nothing was written."
        )
    merged = merge_hooks(document, live_hooks, emitted)
    report = classify_hooks(emitted, live_hooks, tolerant=True)
    owned_present = has_owned_entry(live_hooks)
    pre_state, pre_bytes = pre_image_state(directory)
    pre_hooks = pre_image_hooks_of(pre_bytes)
    replacing_pre_image = not owned_present and pre_state is not None
    sandbox_plan = plan_sandbox_grant(routed, directory)
    for line in print_set(report, live_hooks, pre_hooks, replacing_pre_image=replacing_pre_image, comparable=True):
        print(line)
    if sandbox_plan is not None:
        engineers_listed = engineer_listed_sandbox_directories(sandbox_plan, routed)
        if engineers_listed:
            print(
                f"{len(engineers_listed)} of the sandbox grant's directories are already listed in {sandbox_plan.path}, "
                "and are kept as they are."
            )
    # Writes, in order. A crash between two leaves a state the next `uninstall` completes.
    unconfirmed = Unconfirmed()
    progress = ["none"]

    def reach(name):
        progress[0] = name
        checkpoint(name)

    try:
        make_private_directory(cursor_directory())
        make_private_directory(directory)
        sweep_temp_debris(cursor_directory())
        sweep_temp_debris(directory)
        if not owned_present:
            for stale in (PRE_IMAGE_NAME, PRE_IMAGE_NONE_NAME):
                with contextlib.suppress(FileNotFoundError):
                    os.unlink(os.path.join(directory, stale))
            if raw is None:
                unconfirmed.run(durable_write, os.path.join(directory, PRE_IMAGE_NONE_NAME), b"")
            else:
                unconfirmed.run(durable_write, os.path.join(directory, PRE_IMAGE_NAME), raw)
        reach("after-pre-image")
        if sandbox_plan is not None:
            write_sandbox_records(sandbox_plan, directory, unconfirmed)
            reach("after-sandbox-records")
        unconfirmed.run(durable_write, os.path.join(directory, INSTALL_RECORD_NAME), json_bytes(record))
        make_private_directory(state_dir)
        reach("after-install-record")
        manifest_files = write_generated_files()
        reach("after-generated-files")
        if read_bytes_or_none(hooks_path) != raw:
            raise PartialWriteError(
                f"{hooks_path} changed while `install` ran, so it was left as it is, and the install stopped "
                f"{step_reached_text(progress[0])}. The adapter's files may be partly written. "
                "Run `uninstall`, then re-run `install`."
            )
        mode = stat.S_IMODE(os.stat(hooks_path).st_mode) if raw is not None else 0o600
        unconfirmed.run(durable_write, hooks_path, json_bytes(merged), mode)
        reach("after-hooks-json")
        manifest = {"files": manifest_files}
        if sandbox_plan is not None:
            write_sandbox_file(sandbox_plan, routed, unconfirmed)
            reach("after-sandbox-file")
        # A build that writes no grant carries an earlier install's record forward, so `uninstall` still removes those paths.
        owned_paths = sandbox_plan.owned if sandbox_plan is not None else recorded_sandbox_paths(directory)
        if owned_paths:
            manifest["sandbox_paths"] = owned_paths
        unconfirmed.run(durable_write, os.path.join(directory, MANIFEST_NAME), json_bytes(manifest))
        with contextlib.suppress(FileNotFoundError):
            os.unlink(os.path.join(directory, SANDBOX_PENDING_NAME))
        reach("after-manifest")
    except PartialWriteError:
        raise
    except Exception as error:
        raise post_write_failure(
            error, progress[0], "Run `uninstall`, then re-run `install` once the cause is fixed."
        ) from error
    print(f"Installed {len(emitted)} entries into {hooks_path}, routing {routed}.")
    for line in unconfirmed.lines():
        print(line)
    for line in run_mode_lines(record):
        print(line)
    print(f"Relaunch Cursor, then run `{invocation('check')}`.")
    print("Then run check 10 of the Cursor-update regression checklist in docs/cursor-adapter.md.")
    return 0


def bare_bash_check(tool_paths, routed_config_dir):
    environment = record_environment({"tool_paths": tool_paths, "routed_config_dir": routed_config_dir})
    found = find_tool("bash", search_path=environment["PATH"])
    if found is None:
        return (
            "No `bash` resolves on the PATH the hooks run under. "
            f"Put a bash {format_version(BASH_FLOOR)} or later first on PATH, then re-run `install`."
        )
    status, version, start_error = probe_or_stall(bash_floor_status, found, "install", environment=environment)
    if status == "ok":
        return None
    return (
        f"{floor_text('The `bash` the hooks run', found, BASH_FLOOR, status, version, start_error)} "
        f"Put a bash {format_version(BASH_FLOOR)} or later first on PATH, then re-run `install`."
    )


def write_generated_files():
    """Writes the agents and rules this build generates, and returns the manifest's path-to-hash map. This build
    generates none."""
    return {}


def run_mode_lines(record):
    lines = [RUN_MODE_LINE]
    if record.get("acceptance_only") is True:
        lines.append(ACCEPTANCE_ONLY_LINE)
    return lines


def run_mode_label(record):
    return RUN_MODE_ACCEPTANCE_LABEL if record.get("acceptance_only") is True else RUN_MODE_LABEL
