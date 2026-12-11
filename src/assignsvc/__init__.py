"""Deterministic variant assignment for running experiments.

The shapes below are the frozen contract:

    Record  = {"id": int, "exp": str, "variant": str, "weight": int,
               "status": str}
    Seat    = {"exp": str, "variant": str, "bucket": int}
    Request = {"exp": str, "player": str}

A live experiment spreads its live variants over one integer range: each
variant owns the slice its weight buys, in the order the variant names sort.
A player's bucket is a pure function of the experiment name and the player
handle, so the same pair always lands on the same slice no matter when, where
or in what order the question is asked.

Work is billed to the tally a caller passes; without one the stage bills a
throw-away tally, so no figure survives a call.
"""

from __future__ import annotations

__all__ = ["Tally", "STATUSES", "VARIANTS", "__version__"]

__version__ = "5"

STATUSES = ("live", "paused")
VARIANTS = ("control", "variant-a", "variant-b", "variant-c")


class Tally:
    """Accumulates abstract work units for one call."""

    __slots__ = ("units",)

    def __init__(self):
        self.units = 0

    def add(self, amount=1):
        amount = int(amount)
        if amount > 0:
            self.units += amount

    def reset(self):
        self.units = 0

    def __repr__(self):  # pragma: no cover - debugging aid
        return "Tally(units=%d)" % self.units
