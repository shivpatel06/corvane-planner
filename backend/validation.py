"""Reconstruct machine and order histories without solver variables or constraints."""

from collections import defaultdict
from math import ceil

from .data import DAY


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def validate(d, operations):
    orders = {o["id"]: o for o in d["orders"]}
    steps = defaultdict(dict)
    lines = defaultdict(list)
    crew = []
    overtime = 0
    for x in sorted(operations, key=lambda x: x["start"]):
        a, b, line, stage = x["start"], x["end"], x["line"], x["stage"]
        o = orders[x["id"]]
        machine = d["machines"][line]
        day = a // DAY
        check(
            0 <= day < 5 and day * DAY + 360 <= a < b <= day * DAY + d["close"][day],
            "Outside shift",
        )
        overtime += max(0, b - max(a, day * DAY + 1200))
        for stop in d["outages"]:
            check(
                line != stop["line"] or b <= stop["start"] or a >= stop["end"],
                "Downtime",
            )
        check(not lines[line] or lines[line][-1]["end"] <= a, "Machine overlap")
        lines[line].append(x)
        if stage == "clean":
            check(
                machine["stage"] != "inspect" and (not crew or crew[-1]["end"] <= a),
                "Cleaning crew",
            )
            crew.append(x)
            continue
        row = steps[o["id"]]
        check(stage not in row, "Duplicate stage")
        row[stage] = x
        check(
            machine["stage"] == ("coat" if stage == "setup" else stage)
            and o["format"] in machine["rates"],
            "Route",
        )
        expected = (
            machine["setup"]
            if stage == "setup"
            else ceil(60 * o["parts"] / machine["rates"][o["format"]])
        )
        check(b - a == expected, "Duration")
        for ban in d["bans"]:
            check(
                line != ban["line"] or o["alloy"] != ban["alloy"] or a >= ban["until"],
                "Restricted material",
            )
    for line, items in lines.items():
        if d["machines"][line]["stage"] == "inspect":
            continue
        prev = d["machines"][line]["initial"]
        clean = None
        for x in items:
            if x["stage"] == "setup":
                continue
            if x["stage"] == "clean":
                check(clean is None, "Extra cleaning")
                clean = x
                continue
            current = orders[x["id"]]
            required = 0
            if prev:
                required = d["matrix"][prev["alloy"] + ">" + current["alloy"]]
                if (
                    prev["chemistry"] == "chromate"
                    and current["chemistry"] == "chrome-free"
                ):
                    required = max(45, required)
            check(
                (clean["end"] - clean["start"] if clean else 0) == required
                and (not clean or clean["id"] == x["id"]),
                "Cleaning transition",
            )
            prev, clean = current, None
        check(clean is None, "Orphan cleaning")
    for cap in d["staff"]:
        active = [x for x in operations if x["stage"] in ("setup", "coat")]
        for t in [cap["start"]] + [
            x["start"] for x in active if cap["start"] <= x["start"] < cap["end"]
        ]:
            check(
                sum(x["start"] <= t < x["end"] for x in active) <= cap["limit"],
                "Coating staffing",
            )
    on_time, late, unplaced = [], [], []
    parts = tardiness = rush = 0
    for oid, o in orders.items():
        row = steps[oid]
        if not row:
            unplaced.append(oid)
        else:
            check({"prep", "coat", "inspect"} <= row.keys(), "Incomplete route")
            prep, coat, inspect = row["prep"], row["coat"], row["inspect"]
            setup = row.get("setup", coat)
            check(
                ("setup" in row) == bool(d["machines"][coat["line"]]["setup"])
                and setup["line"] == coat["line"]
                and ("setup" not in row or setup["end"] == coat["start"]),
                "Setup",
            )
            check(prep["start"] >= o["ready"], "Stock")
            wait = setup["start"] - prep["end"]
            check(
                wait >= 0 and (o["hold_hours"] is None or wait <= 60 * o["hold_hours"]),
                "Hold",
            )
            check(inspect["start"] >= coat["end"] + 60 * o["dry_hours"], "Drying")
            parts += o["parts"]
            if inspect["end"] <= o["deadline"]:
                on_time.append(oid)
                rush += o["priority"] == "RUSH"
            else:
                late.append(oid)
                tardiness += inspect["end"] - o["deadline"]
        check(o["priority"] != "MUST" or oid in on_time, "Mandatory deadline")
    return {
        "onTime": len(on_time),
        "rate": round(100 * len(on_time) / len(orders), 1) if orders else 0,
        "completed": len(on_time) + len(late),
        "parts": parts,
        "late": late,
        "unplaced": unplaced,
        "rush": rush,
        "tardiness": tardiness,
        "overtime": overtime,
    }
