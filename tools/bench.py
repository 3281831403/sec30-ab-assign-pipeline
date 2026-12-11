"""Print the current value of every counted target next to its threshold.

Run from the repository root::

    python tools/bench.py

The snapshot is generated here, so the numbers move only when the implementation
moves.  Each line is one target: current value, comparison, threshold, verdict.
The last line repeats the readings in machine readable form.
"""

from __future__ import annotations

import json
import random
import re
import sys
import tracemalloc
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from assignsvc import Tally, index, pipeline  # noqa: E402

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
QUERIES = 34
CAPACITY = 8
LARGE_CORPUS = 4000
LARGE_BAD = 160
LARGE_QUERIES = 340

THRESH = {'ACC_MIN': 0.95, 'PICK_MAX': 96, 'PICK_SIX_MAX': 24, 'MISS_MAX': 7, 'WARM_MAX': 0.05, 'BYTES_MAX': 26423, 'INTAKE_MAX': 1999, 'LARGE_PICK_MAX': 1111, 'LARGE_BYTES_MAX': 263717, 'LARGE_PEAK': 3291914}


def measure():
    rows = []
    lines = batch_with_rejects(41, CORPUS, BAD)
    records = parse_reference(lines)

    intake = Tally()
    state = pipeline.build(lines, capacity=CAPACITY, tally=intake)
    report = pipeline.summarize(state)
    rows.append(("intake units", intake.units, "<=", THRESH["INTAKE_MAX"]))
    rows.append(("accepted", report["accepted"], "==", CORPUS - BAD))
    rows.append(("rejected", report["rejected"], "==", BAD))
    rows.append(("payload bytes", len(index.dump(state["index"])), "<=", THRESH["BYTES_MAX"]))

    scored = pipeline.build(lines, capacity=CAPACITY)
    hits = 0
    for spec in make_specs(101, QUERIES):
        if pipeline.assign(scored, spec)["assignment"] == seat_of(records, spec):
            hits += 1
    rows.append(("seat accuracy", round(hits / QUERIES, 4), ">=", THRESH["ACC_MIN"]))

    counted = pipeline.build(lines, capacity=CAPACITY)
    for spec in make_specs(31, QUERIES):
        pipeline.assign(counted, spec)
    rows.append(("assign units", counted["tally"].units, "<=", THRESH["PICK_MAX"]))

    narrow = pipeline.build(lines, capacity=CAPACITY)
    hot = [spec_at(EXPERIMENTS[i], PLAYERS[i]) for i in range(6)]
    for slot in range(QUERIES):
        pipeline.assign(narrow, hot[slot % len(hot)])
    rows.append(("repeat units", narrow["tally"].units, "<=", THRESH["PICK_SIX_MAX"]))

    warm = pipeline.build(lines, capacity=CAPACITY)
    hot = [spec_at(EXPERIMENTS[i], PLAYERS[i]) for i in range(6)]
    before = warm["tally"].units
    first = [pipeline.assign(warm, spec)["assignment"] for spec in hot]
    first_cost = warm["tally"].units - before
    before = warm["tally"].units
    second = [pipeline.assign(warm, spec)["assignment"] for spec in hot]
    second_cost = warm["tally"].units - before
    ratio = 0.0 if not first_cost else second_cost / first_cost
    rows.append(("warm ratio", round(ratio, 4), "<=", THRESH["WARM_MAX"]))
    rows.append(("warm identical", 1 if first == second else 0, "==", 1))

    big_lines = batch_with_rejects(71, LARGE_CORPUS, LARGE_BAD)
    big_records = parse_reference(big_lines)
    big = pipeline.build(big_lines, capacity=CAPACITY)
    big_hits = 0
    for spec in make_specs(201, LARGE_QUERIES):
        if pipeline.assign(big, spec)["assignment"] == seat_of(big_records, spec):
            big_hits += 1
    rows.append(("tenfold seats", round(big_hits / LARGE_QUERIES, 4), ">=", THRESH["ACC_MIN"]))
    rows.append(("tenfold units", big["tally"].units, "<=", THRESH["LARGE_PICK_MAX"]))

    tracemalloc.start()
    heavy = pipeline.build(big_lines, capacity=CAPACITY)
    payload = index.dump(heavy["index"])
    for spec in make_specs(202, 120):
        pipeline.assign(heavy, spec)
    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    rows.append(("tenfold payload", len(payload), "<=", THRESH["LARGE_BYTES_MAX"]))
    rows.append(("tenfold peak", peak, "<=", THRESH["LARGE_PEAK"]))

    faulty = pipeline.build(bad_rows(), capacity=CAPACITY)
    broken = pipeline.summarize(faulty)
    rows.append(("faulty refused", broken["rejected"], "==", 16))

    probe = pipeline.build(make_lines(22, 80), capacity=CAPACITY)
    leaked = 0
    for spec in BAD_SPECS[:12]:
        try:
            if pipeline.assign(probe, spec).get("ok"):
                leaked += 1
        except Exception:
            leaked += 1
    rows.append(("invalid accepted", leaked, "==", 0))

    one = pipeline.build(lines, capacity=CAPACITY)
    two = pipeline.build(lines, capacity=CAPACITY)
    rows.append(("same payload", 1 if index.dump(one["index"]) == index.dump(two["index"]) else 0, "==", 1))
    rows.append(("same summary", 1 if pipeline.text(one) == pipeline.text(two) else 0, "==", 1))
    rows.append(("summary keys", len(pipeline.summarize(one)), "==", 11))
    return rows


def main():
    print("%-20s %14s   %-12s %s" % ("target", "value", "threshold", "verdict"))
    failures = 0
    try:
        measured = measure()
    except Exception as exc:  # pragma: no cover - the shipped build can raise
        print("measurement failed: %r" % (exc,))
        return 1
    metrics = {}
    for name, value, op, limit in measured:
        if op == "<=":
            ok = value <= limit
        elif op == ">=":
            ok = value >= limit
        else:
            ok = value == limit
        failures += 0 if ok else 1
        metrics[name] = value
        print("%-20s %14s   %-12s %s" % (name, value, op + " " + str(limit),
                                         "PASS" if ok else "FAIL"))
    print("\n%d/%d targets met" % (len(measured) - failures, len(measured)))
    print("METRICS " + json.dumps(metrics, sort_keys=True))
    return 0 if not failures else 1


if __name__ == "__main__":
    raise SystemExit(main())
