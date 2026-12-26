# Delete the legacy CSV exporter

## Context

Goal: remove the unused CSV export path.

Ask: "Delete the legacy CSV exporter, nothing uses it anymore."

## Approach

Delete the CSV module, its test and its subcommand. The JSON export stays as it is. A one-release deprecation warning was set aside: the command has no caller to warn.

**Root:** an unused CSV export path still ships and has to be maintained.

**Givens:** the CLI is built on the standard library's `argparse`, which this plan does not own.

1. The `export-csv` subcommand is the only non-test caller of `csv_export`. `[verified: grep for csv_export under @ROOT@]` anchors: root
2. The JSON exporter is not modified. `[engineer-verified: "Leave the JSON exporter alone"]` anchors: root
3. Delete the module, its test and the subcommand registration outright. anchors: row1

## Critical files

- `@ROOT@/src/csv_export.py` — delete
- `@ROOT@/src/cli.py` — modify: drop the `export-csv` subcommand and its import
- `@ROOT@/tests/test_csv_export.py` — delete
- `@ROOT@/tests/test_cli.py` — modify: drop the `export-csv` case

Projected diff: about 25 changed lines.

## Verification

1. From `@ROOT@`, `PYTHONPATH=src python3 -m pytest tests/test_cli.py` passes.

## Out of scope

- Renaming the `export-json` subcommand.
