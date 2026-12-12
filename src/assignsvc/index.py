"""Experiment tables and the bucket function.

Every accepted row is filed under its experiment name.  A table keeps only the
live variants in name order, each with the running edge of the slice its weight
buys, plus the whole live weight.  A bucket below the total falls on the first
edge it reaches, which is the variant the player owns.

The bucket is a pure 32 bit FNV-1a fold of the experiment name, a separator and
the player handle, read byte by byte from UTF-8.  It reads nothing from the
clock and nothing from the process, so two builds and two machines agree.

The payload is one compact JSON document with a format tag; the rows travel as
positional arrays.  The tables are not written at all: they are a pure function
of the rows, so :func:`load` folds them again from the restored rows.  That
keeps the archive small and makes a reload and a rebuild agree.
"""

from __future__ import annotations

import json
import sys

from . import Tally

_MAGIC = "ASN1"
_FOLD = 2166136261
_STEP = 16777619
_MASK = 0xFFFFFFFF


def _intern(text):
    return sys.intern(text)


def bucket_of(exp, player):
    """One 32 bit FNV-1a bucket for an experiment and a player handle."""
    digest = _FOLD
    for byte in (exp + "#" + player).encode("utf-8"):
        digest = ((digest ^ byte) * _STEP) & _MASK
    return digest


def build(records, tally=None):
    """Fold rows into one table per experiment."""
    tally = tally if tally is not None else Tally()
    grouped = {}
    for record in records:
        tally.add(1)
        grouped.setdefault(record["exp"], []).append(record)
    tables = {}
    for exp, rows in grouped.items():
        live = [row for row in rows if row["status"] == "live"]
        live.sort(key=lambda row: row["variant"])
        total = 0
        bounds = []
        for row in live:
            total += row["weight"]
            bounds.append((_intern(row["variant"]), total))
            tally.add(1)
        tables[exp] = {
            "total": total,
            "bounds": bounds,
            "variants": [name for name, _edge in bounds],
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
    }
    return json.dumps(payload, separators=(",", ":"), sort_keys=True,
                      ensure_ascii=True).encode("utf-8")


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
        raise ValueError("damaged payload")
    records = []
    for pos, row in enumerate(rows):
        if not isinstance(row, list) or len(row) != 4:
            raise ValueError("damaged row %d" % pos)
        exp, variant, weight, status = row
        if not isinstance(exp, str) or not isinstance(variant, str):
            raise ValueError("damaged row %d" % pos)
        if not isinstance(weight, int) or isinstance(weight, bool):
            raise ValueError("damaged row %d" % pos)
        if status not in ("live", "paused"):
            raise ValueError("damaged row %d" % pos)
        records.append({
            "id": pos,
            "exp": _intern(exp),
            "variant": _intern(variant),
            "weight": weight,
            "status": _intern(status),
        })
    return build(records)
