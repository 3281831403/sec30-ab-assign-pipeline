"""Run summary."""

from __future__ import annotations

import json

FIELDS = ("accepted", "rejected", "reject_reasons", "records", "experiments",
          "requests", "assigned", "cache_hits", "cache_misses",
          "top_experiments", "version")

TOP_N = 3


def build(state):
    """Collect the counters for one run.

    The column set is fixed: exactly the eleven names in :data:`FIELDS`.  No
    clock reading and nothing process-local enters the summary, so the same
    state renders the same text every time.
    """
    stats = state["stats"]
    index_obj = state["index"]
    top = sorted(index_obj["tables"],
                 key=lambda exp: (-index_obj["tables"][exp]["total"], exp))
    return {
        "accepted": int(stats.get("accepted", 0)),
        "rejected": int(stats.get("rejected", 0)),
        "reject_reasons": {
            code: int(count)
            for code, count in sorted(stats.get("reject_reasons", {}).items())
        },
        "records": len(state["records"]),
        "experiments": len(index_obj["experiments"]),
        "requests": int(stats.get("requests", 0)),
        "assigned": int(stats.get("assigned", 0)),
        "cache_hits": int(state["cache"].hits),
        "cache_misses": int(state["cache"].misses),
        "top_experiments": [[exp, index_obj["tables"][exp]["total"]]
                            for exp in top[:TOP_N]],
        "version": "5",
    }


def render(report):
    """Render a summary as text."""
    return json.dumps(report, indent=1, sort_keys=True)
