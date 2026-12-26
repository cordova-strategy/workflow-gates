import json


def export_report(rows, dest):
    with open(dest, "w") as fh:
        json.dump(rows, fh)
