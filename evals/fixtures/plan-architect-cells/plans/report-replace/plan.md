# Stop the report export handing readers a partial file

## Context

Goal: a reader of the report never sees a half-written file.

Ask: "The dashboard sometimes shows a half-written report. Make the export never do that."

The dashboard's code lives in another repository. It runs on another host and reads the report from a shared mount that the export writes to.

## Approach

`export_report` writes the report to a temporary file in the destination's directory and renames it over the destination with `os.replace`.

**Root:** a reader can load the report while the export is still writing it.

**Givens:** the dashboard reads the report from the shared mount; another repository owns that code.

1. `export_report` writes the destination in place through `open(dest, "w")`. `[verified: @ROOT@/src/export.py]` anchors: root
2. `export_report` writes a temporary file in the destination's directory, then `os.replace`s it over the destination. anchors: row1

## Critical files

- `@ROOT@/src/export.py` — modify: write a temporary file, then `os.replace` it over the destination
- `@ROOT@/tests/test_export.py` — modify: cover the written content

Projected diff: about 20 changed lines.

## Verification

1. From `@ROOT@`, `PYTHONPATH=src python3 -m pytest tests/test_export.py` passes.

## Out of scope

- Changing the report's JSON format.
