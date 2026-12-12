"""Tests that the design-record headings send-back-skipped-self-review.sh cites in its header exist."""
from __future__ import annotations

import re

from helpers import REPO_ROOT, heading_texts, normalize_heading

from .test_send_back_skipped_self_review import HOOK_PATH

HOOK_CITATION_RE = re.compile(r'^# - `(?P<doc_path>[^`]+\.md)` § "(?P<heading>[^"]+)"$', re.MULTILINE)
CITATION_MARKER = "§"


def test_cited_headings_exist_in_design_record():
    hook_text = HOOK_PATH.read_text()
    citations = [match.groupdict() for match in HOOK_CITATION_RE.finditer(hook_text)]
    assert citations, "no heading citations parsed from the hook header"
    assert len(citations) == hook_text.count(CITATION_MARKER), (
        f"a {CITATION_MARKER} appears in the hook that the header citation parser did not match"
    )
    for citation in citations:
        headings = heading_texts((REPO_ROOT / citation["doc_path"]).read_text())

        assert normalize_heading(citation["heading"]) in headings, (
            f"{citation['doc_path']} has no heading {citation['heading']!r}"
        )
