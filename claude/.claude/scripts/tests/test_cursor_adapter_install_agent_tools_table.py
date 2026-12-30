"""`install` reads the allowlist table from the agent files and records it."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from helpers import CLAUDE_DIR, no_gate_release_agents, plan_writer_agents
from validate_skill_structure import parse_frontmatter

from . import _cursor_install_helpers as install_helpers
from ._cursor_gates_helpers import AGENT_TOOLS_RECORD_KEY
from ._cursor_install_helpers import REFUSED_FRONTMATTER, World, agent_file
from ._cursor_shim_helpers import SHIM_MODULE

sys.path.insert(0, str(CLAUDE_DIR))
from hooks.tests._cursor_payloads import (  # noqa: E402 (the import needs the sys.path entry above)
    adapter_under_empty_home,  # noqa: F401 (the `adapter` fixture)
)

# The fixtures live once in the helper module. An import would trip F811 on every test parameter that names one.
world = install_helpers.world
fast_world = install_helpers.fast_world


class TestAgentToolsTable:
    """`install` reads the allowlist table from the agent files, and a value it would misread refuses the install."""

    def test_a_comma_list_with_whitespace_reads_as_its_trimmed_names(self, tmp_path: Path, adapter) -> None:
        agents = tmp_path / "agents"
        agent_file(agents, "spaced.md", "name: spaced\ntools:  Read ,Grep,  Bash  \n")
        assert adapter.agent_tools_table(str(agents)) == {"spaced": ["Read", "Grep", "Bash"]}

    def test_a_file_with_no_tools_line_maps_to_none_and_a_file_not_ending_in_md_is_not_read(
        self, tmp_path: Path, adapter
    ) -> None:
        agents = tmp_path / "agents"
        agent_file(agents, "open.md", "name: open\ndescription: An agent with no tools line.\n")
        (agents / "notes.txt").write_text('---\nname: "never read"\n---\n')
        assert adapter.agent_tools_table(str(agents)) == {"open": None}

    @pytest.mark.parametrize("case", list(REFUSED_FRONTMATTER))
    def test_a_value_the_reader_would_misread_refuses_naming_its_file(self, tmp_path: Path, adapter, case: str) -> None:
        agents = tmp_path / "agents"
        agent_file(agents, "a-valid.md", "name: valid\ntools: Read\n")
        refused = agent_file(agents, f"{case}.md", REFUSED_FRONTMATTER[case])
        with pytest.raises(adapter.AdapterError) as raised:
            adapter.agent_tools_table(str(agents))
        assert str(refused) in str(raised.value)

    @pytest.mark.parametrize(
        "text",
        [
            # No opening fence: the later `---` line is a closing fence the reader would find if it did not first
            # require an opening one.
            "# An agent file with no opening fence\nname: unfenced\ntools: Read\n---\nThe agent's body.\n",
            # No closing fence: every line after the opening fence is a valid `key: value` line, so only the
            # closing-fence requirement refuses it.
            "---\nname: unclosed\ntools: Read\n",
            # No fences: there is no `---` line and every line is a valid `key: value` line, so only the fence
            # requirement refuses it, even for a reader that would read an unfenced file whole.
            "name: unfenced\ntools: Read\n",
        ],
        ids=["no-opening-fence", "no-closing-fence", "no-fences"],
    )
    def test_a_file_whose_frontmatter_is_not_fenced_on_both_sides_refuses_naming_its_file(
        self, tmp_path: Path, adapter, text: str
    ) -> None:
        agents = tmp_path / "agents"
        agent_file(agents, "a-valid.md", "name: valid\ntools: Read\n")
        unfenced = agents / "unfenced.md"
        unfenced.write_text(text)
        with pytest.raises(adapter.AdapterError) as raised:
            adapter.agent_tools_table(str(agents))
        assert str(unfenced) in str(raised.value)

    def test_a_directory_with_no_agent_file_refuses_rather_than_recording_an_empty_table(self, tmp_path: Path, adapter) -> None:
        agents = tmp_path / "agents"
        agents.mkdir()
        (agents / "notes.txt").write_text("not an agent file\n")
        with pytest.raises(adapter.AdapterError, match="holds no agent `.md` file"):
            adapter.agent_tools_table(str(agents))

    def test_an_agent_file_that_cannot_be_read_refuses_naming_it(self, tmp_path: Path, adapter) -> None:
        agents = tmp_path / "agents"
        agent_file(agents, "a-valid.md", "name: valid\ntools: Read\n")
        unreadable = agents / "directory.md"
        unreadable.mkdir()
        with pytest.raises(adapter.AdapterError, match="cannot be read") as raised:
            adapter.agent_tools_table(str(agents))
        assert str(unreadable) in str(raised.value)

    def test_install_records_the_table_its_agents_directory_gives_under_the_record_key(
        self, fast_world: World, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        world = fast_world
        agents = world.tmp_path / "recorded-agents"
        agent_file(agents, "with-tools.md", "name: with-tools\ntools: Read, Grep\n")
        agent_file(agents, "without-tools.md", "name: without-tools\n")
        real_table = world.adapter.agent_tools_table
        requested_directories = []

        def table_of_recorded_agents(agents_directory):
            requested_directories.append(agents_directory)
            return real_table(str(agents))

        monkeypatch.setattr(world.adapter, "agent_tools_table", table_of_recorded_agents)

        assert world.install().status == 0

        assert requested_directories == [str(CLAUDE_DIR / "agents")]
        assert world.install_record()[AGENT_TOOLS_RECORD_KEY] == {"with-tools": ["Read", "Grep"], "without-tools": None}

    @pytest.mark.parametrize("installed_before", [False, True], ids=["first-install", "re-install"])
    def test_a_refused_agent_table_fails_the_install_and_writes_nothing(
        self, fast_world: World, monkeypatch: pytest.MonkeyPatch, installed_before: bool
    ) -> None:
        """`install` reads the table before its first write, so a refusal leaves the record and `hooks.json` as they were."""
        world = fast_world
        if installed_before:
            assert world.install().status == 0
        before = world.snapshot()

        def refusing_table(agents_directory):
            raise world.adapter.AdapterError("an agent file the reader refuses")

        monkeypatch.setattr(world.adapter, "agent_tools_table", refusing_table)

        result = world.install()

        assert result.status != 0
        assert "an agent file the reader refuses" in result.err
        assert world.snapshot() == before

    def test_the_table_equals_a_strict_yaml_read_of_every_agent_files_name_and_tools(self, adapter) -> None:
        agents = CLAUDE_DIR / "agents"
        expected = {}
        for path in sorted(agents.glob("*.md")):
            frontmatter = parse_frontmatter(path)
            tools = frontmatter.get("tools")
            expected[frontmatter["name"]] = None if tools is None else [tool.strip() for tool in tools.split(",") if tool.strip()]
        assert expected
        assert adapter.agent_tools_table(str(agents)) == expected

    def test_every_agent_whose_list_holds_edit_and_not_write_is_a_plan_writer(self, adapter) -> None:
        """A tripwire: the gate's one Write class lets such an agent create a file under Cursor, and only the plan-writer
        agent-keyed hook backstops that. A new such agent outside the roster fails here until the engineer decides its
        backstop."""
        table = adapter.agent_tools_table(str(CLAUDE_DIR / "agents"))
        edit_without_write = {name for name, tools in table.items() if tools and "Edit" in tools and "Write" not in tools}
        assert edit_without_write, "no agent lists Edit without Write, so the roster check below would pass vacuously"
        assert edit_without_write <= set(plan_writer_agents())

    def test_two_agent_names_equal_but_for_letter_case_refuse_naming_both_files(self, tmp_path: Path, adapter) -> None:
        """The file names differ because a case-insensitive volume would make `Explore.md` and `explore.md` one file."""
        agents = tmp_path / "agents"
        first = agent_file(agents, "a-first.md", "name: Explore\ntools: Read\n")
        second = agent_file(agents, "b-second.md", "name: explore\ntools: Read\n")

        with pytest.raises(adapter.AdapterError) as raised:
            adapter.agent_tools_table(str(agents))

        message = str(raised.value)
        assert str(first) in message
        assert str(second) in message
        assert "letter case ignored" in message

    def test_two_agent_names_that_differ_other_than_in_letter_case_record_two_entries(self, tmp_path: Path, adapter) -> None:
        agents = tmp_path / "agents"
        agent_file(agents, "a-first.md", "name: Explore\ntools: Read\n")
        agent_file(agents, "b-second.md", "name: explorer\ntools: Read\n")
        assert adapter.agent_tools_table(str(agents)) == {"Explore": ["Read"], "explorer": ["Read"]}

    def test_an_agent_name_that_differs_from_a_built_in_name_only_in_letter_case_refuses(self, tmp_path: Path, adapter) -> None:
        agents = tmp_path / "agents"
        refused = agent_file(agents, "lowercase-plan.md", "name: plan\ntools: Read\n")

        with pytest.raises(adapter.AdapterError) as raised:
            adapter.agent_tools_table(str(agents))

        message = str(raised.value)
        assert str(refused) in message
        assert "harness built-in name 'Plan'" in message
        assert "letter case ignored" in message

    def test_the_shims_built_in_names_are_the_roster_names_no_agent_file_has(self, adapter) -> None:
        table = adapter.agent_tools_table(str(CLAUDE_DIR / "agents"))
        roster = no_gate_release_agents()

        assert set(SHIM_MODULE.BUILT_IN_AGENT_NAMES) == set(roster) - set(table)
        assert [SHIM_MODULE.fold_agent_type(name, table) for name in roster] == roster
        assert SHIM_MODULE.agent_tools_table_is_usable(table)
        assert not SHIM_MODULE.agent_tools_table_is_usable({**table, "plan": None})
