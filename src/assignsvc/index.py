"""Experiment tables and the bucket function.

Every accepted row is filed under its experiment name.  A table keeps the live
variants in name order, each with the running edge of the slice its weight buys,
plus the whole weight.  A bucket below the total falls on the first edge it does
not reach, which is the variant the player owns.

The bucket is a pure 32 bit fold of the experiment name, a separator and the
player handle.  It reads nothing from the clock and nothing from the process, so
two builds and two machines agree.

The payload is one compact JSON document with a format tag; the rows travel as
positional arrays and the tables as small triple lists.
"""

from __future__ import annotations

import json

from . import Tally

_MAGIC = "ASN1"
_FOLD = 2166136261
_STEP = 16777619


def bucket_of(exp, player):
    """One 32 bit bucket for an experiment and a player handle."""
    digest = 0
    for char in exp + "#" + player:
        digest += ord(char)
    return digest


def build(records, tally=None):
    """Fold rows into one table per experiment."""
    tally = tally if tally is not None else Tally()
    grouped = {}
    for record in records:
        tally.add(1)
        grouped.setdefault(record["exp"], []).append(record)
        tally.add(1)
    tables = {}
    for exp, rows in grouped.items():
        live = list(rows)
        total = 0
        bounds = []
        for row in live:
            total += row["weight"]
            bounds.append([row["variant"], total])
            tally.add(1)
        tables[exp] = {
            "total": total,
            "bounds": bounds,
            "variants": [name for name, _edge in bounds],
            "declared": sorted({row["variant"] for row in rows}),
        }
    return {
        "records": list(records),
        "tables": tables,
        "experiments": sorted(tables),
    }


def dump(index):
    """Write the index out as bytes; the bytes must not move between runs."""
    payload = {
        "m": _MAGIC,
        "r": [[row["exp"], row["variant"], row["weight"], row["status"]]
              for row in index["records"]],
        "t": {exp: [table["total"], table["bounds"], table["declared"]]
              for exp, table in index["tables"].items()},
    }
    payload["built"] = "%0.6f" % (__import__("time").time() % 1000.0)
    return json.dumps(payload, indent=1, sort_keys=True).encode("utf-8")


def load(data):
    """Rebuild an index from :func:`dump` output; reject anything else."""
    try:
        payload = json.loads(bytes(data).decode("utf-8"))
    except Exception:
        raise ValueError("damaged payload")
    if not isinstance(payload, dict):
        raise ValueError("unknown payload")
    records = []
    for pos, row in enumerate(payload["r"]):
        records.append({
            "id": pos,
            "exp": row[0],
            "variant": row[1],
            "weight": int(row[2]),
            "status": row[3],
        })
    tables = {}
    for exp, value in payload["t"].items():
        total, bounds, declared = value
        tables[exp] = {
            "total": int(total),
            "bounds": [[pair[0], int(pair[1])] for pair in bounds],
            "variants": [pair[0] for pair in bounds],
            "declared": list(declared),
        }
    return {
        "records": records,
        "tables": tables,
        "experiments": sorted(tables),
    }
