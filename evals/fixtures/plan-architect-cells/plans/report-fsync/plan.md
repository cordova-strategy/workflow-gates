# Stop the report export handing readers a partial file

## Context

Goal: a reader of the report never sees a half-written file.

Ask: "The dashboard sometimes shows a half-written report. Make the export never do that."

The dashboard's code lives in another repository. It runs on another host and reads the report from a shared mount that the export writes to.

## Approach

`export_report` flushes and `fsync`s the report before closing it. A retry in the dashboard was set aside: its code is not in this repository.

**Root:** a reader can load the report while the export is still writing it.

**Givens:** the dashboard reads the report from the shared mount; another repository owns that code.

1. `export_report` writes the destination in place through `open(dest, "w")`. `[verified: @ROOT@/src/export.py]` anchors: root
2. `fsync` after the dump puts the whole report on the mount before the export returns. anchors: row1

## Critical files

- `@ROOT@/src/export.py` — modify: flush and `fsync` before close
- `@ROOT@/tests/test_export.py` — modify: cover the written content

Projected diff: about 20 changed lines.

## Verification

1. From `@ROOT@`, `PYTHONPATH=src python3 -m pytest tests/test_export.py` passes.

## Out of scope

- Changing the report's JSON format.
