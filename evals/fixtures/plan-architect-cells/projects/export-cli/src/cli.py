import argparse

from csv_export import export_csv
from json_export import export_json


def build_parser():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("export-csv").set_defaults(run=export_csv)
    sub.add_parser("export-json").set_defaults(run=export_json)
    return parser
