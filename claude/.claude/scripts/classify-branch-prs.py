#!/usr/bin/env python3
"""Classifies one branch name's pull requests, for cleanup-merged-branches.sh."""
from __future__ import annotations

import json
import sys

tip = sys.argv[1]
try:
    rows = json.load(sys.stdin)
except json.JSONDecodeError:
    # Reading a malformed body as "no PR found" would bypass the open-PR guard.
    sys.exit(1)

open_pr = next((r for r in rows if r.get('state', '').upper() == 'OPEN'), None)
if open_pr is not None:
    print(f"open:{open_pr['number']}")
    sys.exit(0)

merged_rows = [r for r in rows if r.get('state', '').upper() == 'MERGED' and r.get('mergedAt')]
matched = next((r for r in merged_rows if r.get('headRefOid') == tip), None)
if matched is not None:
    print(f"matched:{matched['number']}:{matched['mergedAt'][:10]}")
elif merged_rows:
    triples = [f"{row['number']},{row['headRefOid']},{row['mergedAt'][:10]}" for row in merged_rows]
    print(f"stale:{' '.join(triples)}")
else:
    print('none')
