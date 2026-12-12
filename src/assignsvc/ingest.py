"""Intake for experiment configuration rows.

One row declares one variant of one experiment, four pipe separated fields::

    exp|variant|weight|status

The experiment name is ``exp-`` and three digits, the variant a short slug, the
weight an integer from one through a thousand, and the status either live or
paused.  A row is taken whole or refused under the code of the first rule it
broke.

The intake never folds rows together: a configuration snapshot may carry the
same experiment many times, and folding belongs to the table stage.
"""

from __future__ import annotations

import re

from . import STATUSES, Tally

WEIGHT_LO = 1
WEIGHT_MAX = 1000

_EXP = re.compile(r"exp-[0-9]{3}\Z")
_VARIANT = re.compile(r"[a-z][a-z0-9-]{2,15}\Z")


def read(lines, tally=None):
    """Turn raw lines into accepted records; returns ``(records, reasons)``."""
    tally = tally if tally is not None else Tally()
    records = []
    reasons = {}
    for line in lines:
        tally.add(1)
        record, code = judge(line)
        if record is None:
            reasons[code] = reasons.get(code, 0) + 1
            continue
        record["id"] = len(records)
        records.append(record)
        tally.add(1)
    return records, reasons


def judge(line):
    """Read one line; ``(record, "")`` or ``(None, code)``."""
    if not isinstance(line, str):
        return None, "bad_fields"
    parts = line.strip().split("|")
    if len(parts) != 4:
        return None, "bad_fields"
    exp, variant, weight_text, status = [part.strip() for part in parts]
    if not _EXP.match(exp):
        return None, "bad_exp"
    if not _VARIANT.match(variant):
        return None, "bad_variant"
    if not weight_text.isdigit():
        return None, "bad_weight"
    weight = int(weight_text)
    if not WEIGHT_LO <= weight <= WEIGHT_MAX:
        return None, "bad_weight"
    if status not in STATUSES:
        return None, "bad_status"
    return {
        "exp": exp,
        "variant": variant,
        "weight": weight,
        "status": status,
    }, ""
