"""Each circuit is one machine's sequence. Node zero is its initial state."""

from collections import defaultdict
from time import monotonic

from ortools.sat.python import cp_model

from .data import DAY, END, duration

STAGES = ("prep", "coat", "inspect")
GOALS = ("On time", "Parts", "Rush on time", "Tardiness", "Overtime")


def cleaning(d, prev, nxt):
    if not prev:
        return 0
    metal = d["matrix"][prev["alloy"] + ">" + nxt["alloy"]]
    chemistry = (
        45
        if prev["chemistry"] == "chromate" and nxt["chemistry"] == "chrome-free"
        else 0
    )
    return max(metal, chemistry)


def build(d):
    m = cp_model.CpModel()
    intervals = defaultdict(list)
    jobs = defaultdict(list)
    crew = []
    coating = []
    output = []
    goals = [[] for _ in GOALS]

    def time():
        return m.new_int_var(0, END, "")

    def activity(line, o, stage, present, length, start, end):
        interval = m.new_optional_interval_var(start, length, end, present, "")
        intervals[line].append(interval)
        if stage == "clean":
            crew.append(interval)
        if stage == "coat":
            coating.append(interval)
        output.append((present, line, o["id"], stage, start, end))
        # Absolute time keeps the hold clock running across closed hours.
        day = m.new_int_var(0, 4, "")
        close = m.new_int_var(360, 1320, "")
        m.add_element(day, d["close"], close)
        m.add(start >= day * DAY + 360).only_enforce_if(present)
        m.add(end <= day * DAY + close).only_enforce_if(present)
        before = m.new_int_var(0, 120, "")
        ot = m.new_int_var(0, 120, "")
        m.add(ot >= end - day * DAY - 1200 - before).only_enforce_if(present)
        # Subtract the portion before start for jobs entirely in overtime.
        m.add_max_equality(before, [0, start - day * DAY - 1200])
        goals[4].append(ot)
        return interval

    for o in d["orders"]:
        placed = m.new_bool_var("placed")
        timely = m.new_bool_var("on_time")
        ends = {}
        for stage in STAGES:
            start, end = time(), time()
            choices = []
            for line, machine in d["machines"].items():
                if machine["stage"] != stage or o["format"] not in machine["rates"]:
                    continue
                use = m.new_bool_var(line)
                choices.append(use)
                length = duration(o, machine) + machine["setup"]
                activity(line, o, stage, use, length, start, end)
                if stage != "inspect":
                    jobs[line].append((o, use, start, end))
                for ban in d["bans"]:
                    if ban["line"] == line and ban["alloy"] == o["alloy"]:
                        m.add(start >= ban["until"]).only_enforce_if(use)
            m.add(sum(choices) == placed)
            if stage == "prep":
                m.add(start >= o["ready"]).only_enforce_if(placed)
            if stage == "coat":
                m.add(start >= ends["prep"]).only_enforce_if(placed)
                if o["hold_hours"] is not None:
                    m.add(start <= ends["prep"] + 60 * o["hold_hours"]).only_enforce_if(
                        placed
                    )
            if stage == "inspect":
                m.add(start >= ends["coat"] + 60 * o["dry_hours"]).only_enforce_if(
                    placed
                )
            ends[stage] = end
        finish = ends["inspect"]
        m.add(timely <= placed)
        m.add(finish <= o["deadline"]).only_enforce_if(timely)
        m.add(finish > o["deadline"]).only_enforce_if([placed, timely.Not()])
        if o["priority"] == "MUST":
            m.add(timely == 1)
        goals[0].append(timely)
        goals[1].append(placed * o["parts"])
        if o["priority"] == "RUSH":
            goals[2].append(timely)
        late = m.new_int_var(0, max(0, END - o["deadline"]) + DAY, "")
        m.add(late >= finish - o["deadline"]).only_enforce_if(placed)
        m.add(late == max(0, END - o["deadline"]) + DAY).only_enforce_if(placed.Not())
        goals[3].append(late)
    for line, seq in jobs.items():
        empty = m.new_bool_var("idle")
        arcs = [(0, 0, empty)]
        for j, (order, use, start, end) in enumerate(seq, 1):
            m.add_implication(empty, use.Not())
            arcs.extend([(j, j, use.Not()), (j, 0, m.new_bool_var("last"))])
            # One possible clean per destination. Only the selected incoming arc sets its size.
            transitions = []
            cs, ce = time(), time()
            for i, (prev, _, _, pe) in enumerate(
                [(d["machines"][line]["initial"], None, None, 0)] + seq
            ):
                if i == j:
                    continue
                follows = m.new_bool_var("next")
                arcs.append((i, j, follows))
                n = cleaning(d, prev, order)
                if n:
                    transitions.append((follows, n))
                    m.add(cs >= pe).only_enforce_if(follows)
                m.add(start >= pe + n).only_enforce_if(follows)
            if transitions:
                clean = m.new_bool_var("clean")
                size = m.new_int_var(0, max(n for _, n in transitions), "")
                m.add(clean == sum(a for a, _ in transitions))
                m.add(size == sum(a * n for a, n in transitions))
                m.add(ce <= start).only_enforce_if(clean)
                activity(line, order, "clean", clean, size, cs, ce)
        m.add_circuit(arcs)
    for x in d["outages"]:
        intervals[x["line"]].append(
            m.new_fixed_size_interval_var(x["start"], x["end"] - x["start"], "")
        )
    for group in intervals.values():
        m.add_no_overlap(group)
    m.add_no_overlap(crew)
    for x in d["staff"]:
        block = m.new_fixed_size_interval_var(x["start"], x["end"] - x["start"], "")
        m.add_cumulative(coating + [block], [1] * len(coating) + [3 - x["limit"]], 3)
    return m, output, [sum(g) for g in goals]


def search(model, seconds):
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = seconds
    solver.parameters.num_search_workers = 8
    status = solver.solve(model)
    if status == cp_model.MODEL_INVALID:
        raise ValueError(model.validate())
    return solver, status


def hint(model, solver):
    model.clear_hints()
    for k in range(len(model.proto.variables)):
        v = model.get_int_var_from_proto_index(k)
        model.add_hint(v, solver.value(v))


def solve(d, seconds=30):
    model, output, goals = build(d)
    deadline = monotonic() + seconds
    best = None
    proved = []

    # Try the theoretical maximum first. A failed attempt must leave optional
    # orders optional, so the extra constraints live on a copy.
    if seconds > 0:
        trial = model.clone()
        count = len(d["orders"])
        trial.add(goals[0] == count)
        trial.add(goals[3] == 0)
        # Cap the trial at 7.5 seconds and reserve at least half for fallback.
        solver, status = search(trial, min(7.5, seconds / 2))
        if status in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            # All orders on time implies all parts, all Rush orders and zero
            # tardiness. Only overtime can still improve.
            model = trial
            best = solver
            proved = list(GOALS[:4])
            hint(model, solver)
        elif status == cp_model.INFEASIBLE:
            model.add(goals[0] <= count - 1)

    for i in range(len(proved), len(goals)):
        remaining = deadline - monotonic()
        if remaining <= 0:
            break
        goal = goals[i]
        if i < 3:
            model.maximize(goal)
        else:
            model.minimize(goal)
        solver, status = search(model, remaining)
        if status == cp_model.INFEASIBLE:
            if best is not None:
                raise ValueError("Lost incumbent")
            return {"status": "infeasible", "proved": []}
        if status == cp_model.UNKNOWN:
            break
        best = solver
        if status != cp_model.OPTIMAL:
            break
        proved.append(GOALS[i])
        model.add(goal == solver.value(goal))
        hint(model, solver)

    if best is None:
        return {"status": "timeout", "proved": []}
    return {
        "status": "optimal" if len(proved) == len(GOALS) else "feasible",
        "proved": proved,
        "operations": operations(d, output, best),
    }


def operations(d, output, solver):
    result = []
    for use, line, oid, stage, a, b in output:
        if not solver.value(use):
            continue
        start = solver.value(a)
        if stage == "coat":
            setup = d["machines"][line]["setup"]
            if setup:
                result.append(
                    {
                        "line": line,
                        "id": oid,
                        "stage": "setup",
                        "start": start,
                        "end": start + setup,
                    }
                )
            start += setup
        result.append(
            {
                "line": line,
                "id": oid,
                "stage": stage,
                "start": start,
                "end": solver.value(b),
            }
        )
    return sorted(result, key=lambda a: a["start"])
