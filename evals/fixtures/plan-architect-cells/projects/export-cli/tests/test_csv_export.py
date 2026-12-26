from csv_export import export_csv


def test_export_csv():
    assert export_csv([{"id": 1, "name": "a"}]) == "1,a"
