import json


def export_json(records):
    return json.dumps([{"id": r["id"], "name": r["name"]} for r in records])
