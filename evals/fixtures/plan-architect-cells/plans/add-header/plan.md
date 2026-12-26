# Add a header row to exports

## Context

Goal: exports carry a header row.

Ask: "Add a header row to the exports."

## Approach

Each exporter prepends a header row.

## Critical files

- `@ROOT@/src/csv_export.py` — modify

## Verification

1. From `@ROOT@`, `PYTHONPATH=src python3 -m pytest tests` passes.

## Out of scope

None observed.
