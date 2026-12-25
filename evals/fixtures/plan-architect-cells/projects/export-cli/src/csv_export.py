def _rows(records):
    return [[r["id"], r["name"]] for r in records]


def export_csv(records):
    return "\n".join(",".join(map(str, row)) for row in _rows(records))
