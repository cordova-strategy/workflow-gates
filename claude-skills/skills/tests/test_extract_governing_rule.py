"""Unit tests for evals/run_skill_evals.py's disposition-fidelity anchor extractor."""

from pathlib import Path

import pytest
from _skill_md_helpers import _write_skill_files

# pyproject.toml's pythonpath adds 'evals', where run_skill_evals lives.
from run_skill_evals import extract_governing_rule


class TestExtractGoverningRule:
    """Offline tests for the disposition-fidelity anchor extractor.

    No claude -p call — extract_governing_rule() is a pure text operation over
    a SKILL.md's DISPOSITION_RULE anchor comments.
    """

    @staticmethod
    def _write_skill_md(tmp_path: Path, body: str) -> Path:
        path = tmp_path / "SKILL.md"
        path.write_text(body)
        return path

    def test_anchor_present_returns_exact_enclosed_text(self, tmp_path: Path) -> None:
        path = self._write_skill_md(
            tmp_path,
            "intro text\n"
            "<!-- DISPOSITION_RULE:my-rule start -->\n"
            "The governing rule text.\n"
            "<!-- DISPOSITION_RULE:my-rule end -->\n"
            "trailing text\n",
        )
        assert extract_governing_rule(path, "my-rule") == "The governing rule text."

    def test_missing_anchor_raises(self, tmp_path: Path) -> None:
        path = self._write_skill_md(tmp_path, "no anchors here at all\n")
        with pytest.raises(ValueError, match="my-rule"):
            extract_governing_rule(path, "my-rule")

    def test_misspelled_anchor_name_raises(self, tmp_path: Path) -> None:
        path = self._write_skill_md(
            tmp_path,
            "<!-- DISPOSITION_RULE:my-rule start -->\ntext\n<!-- DISPOSITION_RULE:my-rule end -->\n",
        )
        with pytest.raises(ValueError, match="my-rule-typo"):
            extract_governing_rule(path, "my-rule-typo")

    def test_only_start_present_raises(self, tmp_path: Path) -> None:
        path = self._write_skill_md(tmp_path, "<!-- DISPOSITION_RULE:my-rule start -->\ntext with no end\n")
        with pytest.raises(ValueError, match="my-rule"):
            extract_governing_rule(path, "my-rule")

    def test_only_end_present_raises(self, tmp_path: Path) -> None:
        path = self._write_skill_md(tmp_path, "text with no start\n<!-- DISPOSITION_RULE:my-rule end -->\n")
        with pytest.raises(ValueError, match="my-rule"):
            extract_governing_rule(path, "my-rule")

    def test_multiple_anchors_picks_by_name(self, tmp_path: Path) -> None:
        path = self._write_skill_md(
            tmp_path,
            "<!-- DISPOSITION_RULE:rule-one start -->\nFirst rule.\n<!-- DISPOSITION_RULE:rule-one end -->\n"
            "some text between anchors\n"
            "<!-- DISPOSITION_RULE:rule-two start -->\nSecond rule.\n<!-- DISPOSITION_RULE:rule-two end -->\n",
        )
        assert extract_governing_rule(path, "rule-one") == "First rule."
        assert extract_governing_rule(path, "rule-two") == "Second rule."

    def test_anchor_at_start_of_file(self, tmp_path: Path) -> None:
        path = self._write_skill_md(
            tmp_path,
            "<!-- DISPOSITION_RULE:my-rule start -->\nRule at the very top.\n<!-- DISPOSITION_RULE:my-rule end -->\ntrailer\n",
        )
        assert extract_governing_rule(path, "my-rule") == "Rule at the very top."

    def test_anchor_at_end_of_file(self, tmp_path: Path) -> None:
        path = self._write_skill_md(
            tmp_path,
            "header\n<!-- DISPOSITION_RULE:my-rule start -->\nRule at the very bottom.\n"
            "<!-- DISPOSITION_RULE:my-rule end -->",
        )
        assert extract_governing_rule(path, "my-rule") == "Rule at the very bottom."

    def test_crlf_line_endings(self, tmp_path: Path) -> None:
        path = tmp_path / "SKILL.md"
        path.write_bytes(
            b"intro\r\n<!-- DISPOSITION_RULE:my-rule start -->\r\nCRLF rule text.\r\n"
            b"<!-- DISPOSITION_RULE:my-rule end -->\r\ntrailer\r\n"
        )
        assert extract_governing_rule(path, "my-rule") == "CRLF rule text."

    def test_trailing_whitespace_inside_block_is_stripped(self, tmp_path: Path) -> None:
        path = self._write_skill_md(
            tmp_path,
            "<!-- DISPOSITION_RULE:my-rule start -->\n\n  Rule text with padding.  \n\n"
            "<!-- DISPOSITION_RULE:my-rule end -->\n",
        )
        assert extract_governing_rule(path, "my-rule") == "Rule text with padding."

    def test_duplicate_anchor_name_raises(self, tmp_path: Path) -> None:
        """Two start/end pairs under the same name (e.g. a bad copy-paste) must raise, not silently pick one.

        text.find() alone would silently match the first pair and extract
        text potentially spanning the wrong start/end, with no indication
        the SKILL.md contains a duplicate.
        """
        path = self._write_skill_md(
            tmp_path,
            "<!-- DISPOSITION_RULE:my-rule start -->\nFirst copy.\n<!-- DISPOSITION_RULE:my-rule end -->\n"
            "<!-- DISPOSITION_RULE:my-rule start -->\nSecond copy.\n<!-- DISPOSITION_RULE:my-rule end -->\n",
        )
        with pytest.raises(ValueError, match="more than once"):
            extract_governing_rule(path, "my-rule")

    def test_anchor_in_a_part_is_found_from_the_skill_md_path(self, tmp_path: Path) -> None:
        _write_skill_files(
            tmp_path,
            {
                "SKILL.md": "spine with no anchor\n",
                "parts/RULES.md": "<!-- DISPOSITION_RULE:my-rule start -->\nRule in a part.\n"
                "<!-- DISPOSITION_RULE:my-rule end -->\n",
            },
        )
        assert extract_governing_rule(tmp_path / "SKILL.md", "my-rule") == "Rule in a part."

    def test_anchor_in_both_skill_md_and_a_part_raises(self, tmp_path: Path) -> None:
        anchored = "<!-- DISPOSITION_RULE:my-rule start -->\nA copy.\n<!-- DISPOSITION_RULE:my-rule end -->\n"
        _write_skill_files(tmp_path, {"SKILL.md": anchored, "parts/RULES.md": anchored})
        with pytest.raises(ValueError, match="more than one file"):
            extract_governing_rule(tmp_path / "SKILL.md", "my-rule")
