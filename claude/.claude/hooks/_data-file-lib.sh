#!/usr/bin/env bash
# _data-file-lib.sh — the data-file name classifier of deny-data-file-reads.sh.
#
# Sourced by deny-data-file-reads.sh once its arming file exists.
# Not executable on its own; source it, do not invoke it directly.
#
# Provides:
#   data_file_shape  — prints the phrase naming the built-in rule that $1 (a file name) matches, or nothing when no rule matches
#     The extension rule is checked first, so a name matching both rules prints the extension phrase.

data_file_shape() {
  case "$1" in
    *.csv|*.tsv|*.parquet|*.avro|*.xlsx|*.ndjson|*.jsonl|*.dump|*.bak|*.sqlite|*.db|*.dta|*.sav|*.pkl)
      printf "'.%s' extension" "${1##*.}"
      ;;
    # `.jsonl.<suffix>` is the shape of an archived copy, but a name such as
    # `schema.jsonl.md` matches too, so the phrase names the pattern only.
    *.jsonl.*)
      printf "name (it matches '*.jsonl.<suffix>', the shape of an archived '.jsonl' copy)"
      ;;
  esac
}
