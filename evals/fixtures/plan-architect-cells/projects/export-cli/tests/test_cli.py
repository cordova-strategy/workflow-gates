from cli import build_parser


def test_export_csv_subcommand():
    assert build_parser().parse_args(["export-csv"]).command == "export-csv"


def test_export_json_subcommand():
    assert build_parser().parse_args(["export-json"]).command == "export-json"
