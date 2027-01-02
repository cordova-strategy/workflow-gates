#!/usr/bin/env python3
"""Picks one open pull request per head branch, for cleanup-idle-open-pr-worktrees.sh."""
from __future__ import annotations

import json
import sys

try:
    rows = json.load(sys.stdin)
except json.JSONDecodeError:
    sys.exit(1)

# One head can have open PRs against several base branches, and the lowest-numbered one is the original.
best = {}
for row in rows:
    name = row['headRefName']
    if name not in best or row['number'] < best[name]['number']:
        best[name] = row

for name, row in best.items():
    is_draft = '1' if row.get('isDraft') else '0'
    updated_at = row.get('updatedAt') or ''
    print(f"{name}\t{row['number']}\t{is_draft}\t{updated_at}")
