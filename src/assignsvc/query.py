"""Request checking and seat assembly.

A request is exactly ``{"exp", "player"}``: an experiment name and a player
handle.  A refused request is not an assignment: it moves no counter and warms
no entry.

A well formed request for an experiment that has no live variant is refused
without a seat, and that refusal moves nothing either.  The seat itself is
decided by the table and the bucket function alone.
"""

from __future__ import annotations

import re

from . import Tally
from .index import bucket_of
from .ingest import _EXP

FIELDS = ("exp", "player")
_PLAYER = re.compile(r"pl-[0-9]{5}\Z")


def check(spec):
    """Return ``(ok, reason)`` for a request; never touches any state."""
    if not isinstance(spec, dict):
        return False, "bad_spec"
    if set(spec) != set(FIELDS):
        return False, "bad_spec"
    exp = spec["exp"]
    player = spec["player"]
    if not isinstance(exp, str) or not _EXP.match(exp):
        return False, "bad_spec"
    if not isinstance(player, str) or not _PLAYER.match(player):
        return False, "bad_spec"
    return True, ""


def pick(index, store, spec, tally=None):
    """Return a seat for an already checked request, or ``None``."""
    tally = tally if tally is not None else Tally()
    exp = spec["exp"]
    player = spec["player"]
    table = index["tables"].get(exp)
    if table is None or table["total"] <= 0:
        return None
    key = (exp, player)
    cached = store.get(key)
    if cached is not None:
        return cached
    bucket = bucket_of(exp, player) % table["total"]
    tally.add(1)
    for variant, edge in table["bounds"]:
        if bucket < edge:
            seat = {"exp": exp, "variant": variant, "bucket": bucket}
            store.put(key, seat)
            return seat
    return None
