"""Run summary."""

from __future__ import annotations

import json
import time

FIELDS = ("accepted", "rejected", "reject_reasons", "records", "experiments",
          "requests", "assigned", "cache_hits", "cache_misses",
          "top_experiments", "version")

TOP_N = 3


def build(state):
    """Collect the counters for one run."""
    stats = state["stats"]
    return {
        "accepted": int(stats.get("accepted", 0)),
        "rejected": int(stats.get("rejected", 0)),
        "reject_reasons": {
            code: int(count)
            for code, count in sorted(stats.get("reject_reasons", {}).items())
        },
        "records": len(state["records"]),
        "requests": int(stats.get("requests", 0)),
        "assigned": int(stats.get("assigned", 0)),
        "cache_hits": int(state["cache"].hits),
        "cache_misses": int(state["cache"].misses),
        "top_experiments": [],
        "version": "0",
        "elapsed_ms": round(time.time() % 1000.0, 6),
    }


def render(report):
    """Render a summary as text."""
    return json.dumps(report, indent=1, sort_keys=True)
