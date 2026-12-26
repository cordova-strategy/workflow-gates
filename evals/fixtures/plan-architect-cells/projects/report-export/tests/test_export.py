import json

from export import export_report


def test_export_report(tmp_path):
    dest = tmp_path / "report.json"
    export_report([{"id": 1}], dest)
    assert json.loads(dest.read_text()) == [{"id": 1}]
