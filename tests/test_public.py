"""Public checks for sec30-ab-assign-pipeline.

The snapshot is generated here, so a failure is reproducible.  Nothing here
measures a budget; these checks pin the contract every counted target rests on:
what a snapshot reports about itself, what a seat looks like, that a seat agrees
with an independent reading, that a broken row never reaches the tables, and
that the run summary carries every fixed entry.
"""

from __future__ import annotations

import json
import random
import re

from assignsvc import pipeline

STATUSES = ("live", "paused")
VARIANTS = ("control", "variant-a", "variant-b", "variant-c")
EXPERIMENTS = tuple("exp-%03d" % n for n in range(101, 113))
ALL_EXPERIMENTS = tuple("exp-%03d" % n for n in range(1, 1000))
PLAYERS = tuple("pl-%05d" % n for n in (10410, 10422, 10437, 10455,
                                        10468, 10473, 10489, 10496))
BAD_CODES = ("bad_fields", "bad_fields", "bad_fields", "bad_exp", "bad_exp",
             "bad_exp", "bad_variant", "bad_variant", "bad_variant",
             "bad_weight", "bad_weight", "bad_weight", "bad_weight",
             "bad_status", "bad_status", "bad_status")

_EXP = re.compile(r"exp-[0-9]{3}\Z")
_PLAYER = re.compile(r"pl-[0-9]{5}\Z")


def weight_of(exp, index):
    """Weight a variant of an experiment carries."""
    return 10 * (1 + ((int(exp[4:]) + index) % 5))


def status_of(exp, index):
    """Declaration status of one variant."""
    return "paused" if (int(exp[4:]) + index) % 11 == 0 else "live"


def make_lines(seed, n):
    """Deterministic configuration snapshot, one row per declared variant."""
    offset = (seed * 7) % len(ALL_EXPERIMENTS)
    rotated = ALL_EXPERIMENTS[offset:] + ALL_EXPERIMENTS[:offset]
    order = list(EXPERIMENTS) + [exp for exp in rotated if exp not in EXPERIMENTS]
    out = []
    for exp in order:
        for index, variant in enumerate(VARIANTS):
            out.append("%s|%s|%d|%s" % (exp, variant, weight_of(exp, index),
                                        status_of(exp, index)))
        if len(out) >= n:
            break
    return out[:n]


def bad_rows():
    """Sixteen broken rows across the five refusal codes."""
    return [
        "no-pipes-here",
        "exp-101|control|30",
        "exp-101|control|30|live|extra",
        "experiment-1|control|30|live",
        "exp-1|control|30|live",
        "EXP-101|control|30|live",
        "exp-101|Control|30|live",
        "exp-101|v|30|live",
        "exp-101|variant_a|30|live",
        "exp-101|control|0|live",
        "exp-101|control|1001|live",
        "exp-101|control|x|live",
        "exp-101|control|-5|live",
        "exp-101|control|30|Live",
        "exp-101|control|30|pausedd",
        "exp-101|control|30|",
    ]


def batch_with_rejects(seed, total, bad):
    good = make_lines(seed, total - bad)
    half = len(good) // 2
    noisy = [row for row, _ in (list(zip(bad_rows(), BAD_CODES)) * (bad // 16 + 1))[:bad]]
    return good[:half] + noisy + good[half:]


def parse_reference(lines):
    """Independent reading of a snapshot, used as ground truth."""
    records = []
    for line in lines:
        parts = line.strip().split("|")
        if len(parts) != 4:
            continue
        exp, variant, weight_text, status = [part.strip() for part in parts]
        if not _EXP.match(exp):
            continue
        if not re.match(r"[a-z][a-z0-9-]{2,15}\Z", variant):
            continue
        if not weight_text.isdigit():
            continue
        weight = int(weight_text)
        if not 1 <= weight <= 1000:
            continue
        if status not in STATUSES:
            continue
        records.append({"id": len(records), "exp": exp, "variant": variant,
                        "weight": weight, "status": status})
    return records


def reference_tables(records):
    grouped = {}
    for row in records:
        grouped.setdefault(row["exp"], []).append(row)
    tables = {}
    for exp, rows in grouped.items():
        live = sorted((row for row in rows if row["status"] == "live"),
                      key=lambda row: row["variant"])
        total = 0
        bounds = []
        for row in live:
            total += row["weight"]
            bounds.append((row["variant"], total))
        tables[exp] = {"total": total, "bounds": bounds}
    return tables


def bucket_of(exp, player):
    digest = 2166136261
    for byte in (exp + "#" + player).encode("utf-8"):
        digest = ((digest ^ byte) * 16777619) & 0xFFFFFFFF
    return digest


def reference_seat(records, exp, player):
    table = reference_tables(records).get(exp)
    if table is None or table["total"] <= 0:
        return None
    bucket = bucket_of(exp, player) % table["total"]
    for variant, edge in table["bounds"]:
        if bucket < edge:
            return {"exp": exp, "variant": variant, "bucket": bucket}
    return None


def spec_at(exp, player):
    return {"exp": exp, "player": player}


def make_specs(seed, n, players=None):
    rng = random.Random(seed)
    pool = PLAYERS if players is None else players
    return [spec_at(rng.choice(EXPERIMENTS), rng.choice(pool)) for _ in range(n)]


def seat_of(records, spec):
    return reference_seat(records, spec["exp"], spec["player"])


def variant_counts(records, exp, players):
    counts = {}
    for player in players:
        seat = reference_seat(records, exp, player)
        if seat is not None:
            counts[seat["variant"]] = counts.get(seat["variant"], 0) + 1
    return counts


BAD_SPECS = [
    "not a request",
    None,
    17,
    {},
    {"exp": EXPERIMENTS[0]},
    {"exp": EXPERIMENTS[0], "player": PLAYERS[0], "extra": 1},
    {"exp": "", "player": PLAYERS[0]},
    {"exp": "exp-1", "player": PLAYERS[0]},
    {"exp": "exp-050", "player": PLAYERS[0]},
    {"exp": 7, "player": PLAYERS[0]},
    {"exp": EXPERIMENTS[0], "player": ""},
    {"exp": EXPERIMENTS[0], "player": "pl-123"},
    {"exp": EXPERIMENTS[0], "player": "pl-1234567"},
    {"exp": EXPERIMENTS[0], "player": "player-1"},
    {"exp": EXPERIMENTS[0], "player": 42},
    {"exp": EXPERIMENTS[0], "player": PLAYERS[0].upper()},
]


CORPUS = 400
BAD = 16
CAPACITY = 8


def test_snapshot_counts_clean_and_broken_rows():
    lines = make_lines(11, 46) + bad_rows()
    state = pipeline.build(lines)
    report = pipeline.summarize(state)
    assert report["accepted"] == 46
    assert report["rejected"] == 16
    assert report["records"] == 46
    assert sum(report["reject_reasons"].values()) == 16


def test_seat_shape_and_repeatability():
    lines = make_lines(12, 150)
    records = parse_reference(lines)
    state = pipeline.build(lines)
    asks = make_specs(12, 6)
    for spec in asks:
        answer = pipeline.assign(state, spec)
        assert answer["ok"] is True
        seat = answer["assignment"]
        assert set(seat) == {"exp", "variant", "bucket"}
        assert seat["exp"] == spec["exp"]
        assert isinstance(seat["bucket"], int) and not isinstance(seat["bucket"], bool)
        assert seat == seat_of(records, spec)
        assert pipeline.assign(state, spec)["assignment"] == seat


def test_seats_follow_independent_reading():
    lines = make_lines(13, 220)
    records = parse_reference(lines)
    state = pipeline.build(lines)
    for spec in make_specs(13, 12):
        assert pipeline.assign(state, spec)["assignment"] == seat_of(records, spec), spec


def test_broken_rows_stay_out_of_the_payload():
    good = make_lines(14, 24)
    poison = "exp-101|control|30|zzzpoison"
    lines = good[:12] + [poison] + good[12:] + bad_rows()
    state = pipeline.build(lines)
    report = pipeline.summarize(state)
    assert report["accepted"] == 24
    assert report["rejected"] == 17
    assert report["records"] == 24
    from assignsvc import index
    assert "zzzpoison" not in index.dump(state["index"]).decode("utf-8", "replace")


def test_summary_column_set():
    lines = make_lines(15, 60)
    state = pipeline.build(lines)
    report = pipeline.summarize(state)
    assert set(report) == {
        "accepted", "rejected", "reject_reasons", "records", "experiments",
        "requests", "assigned", "cache_hits", "cache_misses", "top_experiments",
        "version",
    }
    assert report["version"] == "5"
    assert report["accepted"] == 60
    assert isinstance(report["top_experiments"], list)
    assert len(report["top_experiments"]) <= 3
    rendered = pipeline.text(state)
    assert json.loads(rendered)["accepted"] == 60
