"""Experiment tables and the bucket function.

Every accepted row is filed under its experiment name.  A table keeps the live
variants in name order, each with the running edge of the slice its weight buys,
plus the whole weight.  A bucket below the total falls on the first edge it does
not reach, which is the variant the player owns.

The bucket is a pure 32 bit fold of the experiment name, a separator and the
player handle.  It reads nothing from the clock and nothing from the process, so
two builds and two machines agree.

The payload is one compact JSON document with a format tag; the rows travel as
positional arrays and the tables are rebuilt on load.  Nothing volatile is
written, so two dumps of the same rows are byte identical.
"""

from __future__ import annotations

import json

from . import Tally

_MAGIC = "ASN1"
_FOLD = 2166136261
_STEP = 16777619
_MASK = 0xFFFFFFFF


def bucket_of(exp, player):
    """One 32 bit FNV-1a bucket for an experiment and a player handle."""
    digest = _FOLD
    for byte in (exp + "#" + player).encode("utf-8"):
        digest = ((digest ^ byte) * _STEP) & _MASK
    return digest


def _tables(records):
    """Fold rows into one table per experiment, live variants only."""
    grouped = {}
    for record in records:
        grouped.setdefault(record["exp"], []).append(record)
    tables = {}
    for exp, rows in grouped.items():
        live = sorted((row for row in rows if row["status"] == "live"),
                      key=lambda row: row["variant"])
        total = 0
        bounds = []
        for row in live:
            total += row["weight"]
            bounds.append([row["variant"], total])
        tables[exp] = {"total": total, "bounds": bounds}
    return tables


def build(records, tally=None):
    """Fold rows into one table per experiment."""
    tally = tally if tally is not None else Tally()
    for _record in records:
        tally.add(1)
    tables = _tables(records)
    return {
        "records": list(records),
        "tables": tables,
        "experiments": sorted(tables),
    }


def dump(index):
    """Write the index out as bytes; the bytes must not move between runs."""
    payload = {
        "m": _MAGIC,
        "r": [[row["exp"], row["variant"], int(row["weight"]), row["status"]]
              for row in index["records"]],
    }
    return json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")


def load(data):
    """Rebuild an index from :func:`dump` output; reject anything else."""
    try:
        payload = json.loads(bytes(data).decode("utf-8"))
    except Exception:
        raise ValueError("damaged payload")
    if not isinstance(payload, dict) or payload.get("m") != _MAGIC:
        raise ValueError("unknown payload")
    rows = payload.get("r")
    if not isinstance(rows, list):
        raise ValueError("unknown payload")
    records = []
    for pos, row in enumerate(rows):
        if not isinstance(row, list) or len(row) != 4:
            raise ValueError("damaged row")
        records.append({
            "id": pos,
            "exp": row[0],
            "variant": row[1],
            "weight": int(row[2]),
            "status": row[3],
        })
    tables = _tables(records)
    return {
        "records": records,
        "tables": tables,
        "experiments": sorted(tables),
    }
