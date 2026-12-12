"""Bounded store for handed out seats.

Keys are the pair a caller asks with.  A stored seat is never handed out by
reference: the store keeps its own copy and every read returns a fresh one, so
a caller that rewrites what it received cannot change a later answer.  A
capacity of zero keeps nothing.

Eviction is least-recently-used: a read refreshes the entry, and an insert past
capacity drops the entry touched longest ago.  The store never decides a seat;
it only remembers one already decided, so caching can never change an answer.
"""

from __future__ import annotations

from collections import OrderedDict


class Memo:
    """A small least-recently-used store with a resident cap."""

    def __init__(self, capacity=8):
        self.capacity = max(0, int(capacity))
        self._data = OrderedDict()
        self.hits = 0
        self.misses = 0

    def get(self, key):
        if key in self._data:
            self.hits += 1
            seat = self._data.pop(key)
            self._data[key] = seat
            return dict(seat)
        self.misses += 1
        return None

    def put(self, key, seat):
        if self.capacity <= 0:
            return
        if key in self._data:
            self._data.pop(key)
        while len(self._data) >= self.capacity:
            self._data.popitem(last=False)
        self._data[key] = dict(seat)

    def stats(self):
        return {"hits": self.hits, "misses": self.misses, "size": len(self._data)}

    def keys(self):
        return list(self._data)
