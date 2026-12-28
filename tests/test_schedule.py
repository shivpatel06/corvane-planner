"""Small shop fixtures let us check exact minute boundaries by hand."""

import pytest

from backend.data import END, load
from backend.solver import solve
from backend.validation import validate


@pytest.fixture
def shop():
    data = load()
    order = next(o for o in data["orders"] if o["id"] == 4122)
    data["orders"] = [order]
    # One part per minute and no required initial clean for this steel job.
    for machine in data["machines"].values():
        if "primer" in machine["rates"]:
            machine["rates"]["primer"] = 60
            machine["initial"] = {"alloy": "steel", "chemistry": "chrome-free"}
    return data


def op(line, stage, start, length=60):
    return {
        "id": 4122,
        "line": line,
        "stage": stage,
        "start": start,
        "end": start + length,
    }


def route(setup=660, inspection=800):
    return [
        op("P1", "prep", 360),
        op("B1", "setup", setup, 16),
        op("B1", "coat", setup + 16),
        op("I1", "inspect", inspection),
    ]


def test_hold_stops_at_setup(shop):
    assert validate(shop, route())["onTime"] == 1
    with pytest.raises(ValueError, match="Hold"):
        validate(shop, route(setup=661))


def test_drying_and_overtime(shop):
    shop["orders"][0]["dry_hours"] = 2
    assert validate(shop, route(inspection=1800))["onTime"] == 1
    with pytest.raises(ValueError, match="Drying"):
        validate(shop, route(inspection=855))
    assert validate(shop, route(inspection=1260))["overtime"] == 60
    assert validate(shop, route(inspection=1170))["overtime"] == 30
    with pytest.raises(ValueError, match="Outside shift"):
        validate(shop, route(inspection=1261))


def test_cleaning_crew_and_chemistry(shop):
    # Titanium to steel needs 15 minutes. Chromate to chrome-free raises it to 45.
    shop["machines"]["P1"]["initial"] = {"alloy": "titanium", "chemistry": "chromate"}
    shop["machines"]["B1"]["initial"] = {
        "alloy": "titanium",
        "chemistry": "chrome-free",
    }
    steps = route()
    steps[0] = op("P1", "prep", 405)
    with pytest.raises(ValueError, match="Cleaning transition"):
        validate(shop, steps)
    steps.extend([op("P1", "clean", 360, 45), op("B1", "clean", 405, 15)])
    assert validate(shop, steps)["completed"] == 1
    steps[-1] = op("B1", "clean", 404, 15)
    with pytest.raises(ValueError, match="Cleaning crew"):
        validate(shop, steps)


def test_stock_downtime_and_restriction_boundaries(shop):
    order = shop["orders"][0]
    order["ready"] = 361
    with pytest.raises(ValueError, match="Stock"):
        validate(shop, route())
    order["ready"] = 360
    shop["outages"].append({"line": "B1", "start": 600, "end": 661})
    with pytest.raises(ValueError, match="Downtime"):
        validate(shop, route())
    shop["outages"][-1]["end"] = 660
    shop["bans"] = [{"line": "B1", "alloy": "steel", "until": 661}]
    with pytest.raises(ValueError, match="Restricted material"):
        validate(shop, route())
    shop["bans"][0]["until"] = 660
    assert validate(shop, route())["parts"] == 60


def test_incomplete_and_unplaced(shop):
    with pytest.raises(ValueError, match="Incomplete route"):
        validate(shop, route()[:-1])
    shop["orders"].append(dict(shop["orders"][0], id=1))
    result = validate(shop, route())
    assert result["rate"] == 50 and result["unplaced"] == [1]
    assert result["late"] == [] and result["parts"] == 60


def test_mandatory_impossible(shop):
    shop["orders"][0].update(priority="MUST", ready=END)
    assert solve(shop, 2)["status"] == "infeasible"
    with pytest.raises(ValueError, match="Mandatory deadline"):
        validate(shop, [])


@pytest.mark.parametrize("parts,expected", [(50, 4122), (60, 1)])
def test_throughput_before_rush(shop, parts, expected):
    # Both jobs require the only remaining booth. Only one fits before close.
    normal = shop["orders"][0]
    normal.update(ready=END - 200, deadline=END)
    shop["orders"].append(dict(normal, id=1, parts=parts, qty=parts, priority="RUSH"))
    del shop["machines"]["B2"]
    plan = solve(shop, 3)
    metrics = validate(shop, plan["operations"])
    assert plan["status"] == "optimal"
    assert metrics["onTime"] == 1
    assert {x["id"] for x in plan["operations"]} == {expected}


def test_staffing_counts_in_progress_work_and_setup(shop):
    # Three distinct routes share Thursday's coating staff. The third setup
    # overlaps the other two runs by one minute at the 14:00 boundary.
    shop["staff"] = [{"start": 5160, "end": 5640, "limit": 2}]
    steps = []
    for oid, fmt, prep, booth, bench, setup, inspection in [
        (4122, "primer", "P1", "B1", "I1", 5085, 5300),
        (2, "dry film", "P3", "B2", "I2", 5085, 5300),
        (3, "bond", "P2", "B3", "I1", 5160, 5360),
    ]:
        if oid != 4122:
            shop["orders"].append(dict(shop["orders"][0], id=oid, format=fmt))
        for line in [prep, booth, bench]:
            shop["machines"][line]["rates"][fmt] = 60
            shop["machines"][line]["initial"] = {
                "alloy": "steel",
                "chemistry": "chrome-free",
            }
        steps.extend(
            dict(x, id=oid)
            for x in [
                op(prep, "prep", 4950),
                op(booth, "setup", setup, 16),
                op(booth, "coat", setup + 16),
                op(bench, "inspect", inspection),
            ]
        )
    with pytest.raises(ValueError, match="Coating staffing"):
        validate(shop, steps)
    shop["staff"][0]["start"] += 1
    metrics = validate(shop, steps)
    assert metrics["completed"] == 3 and len(metrics["late"]) == 3


def test_tardiness_then_overtime(shop):
    # Start early enough to fit all 196 minutes including coating setup.
    order = shop["orders"][0]
    order.update(ready=1110, deadline=1200)
    result = solve(shop, 3)
    metrics = validate(shop, result["operations"])
    assert result["status"] == "optimal"
    assert metrics["tardiness"] == 106
    assert metrics["overtime"] == 106
    assert metrics["late"] == [4122]


def test_all_on_time_kept_when_overtime_search_times_out(shop, monkeypatch):
    from backend import solver

    original = solver.search
    budgets = []

    def stop_after_trial(model, seconds):
        budgets.append(seconds)
        if len(budgets) == 1:
            return original(model, seconds)
        return None, solver.cp_model.UNKNOWN

    monkeypatch.setattr(solver, "search", stop_after_trial)
    result = solve(shop)
    assert len(budgets) == 2 and budgets[0] == 7.5
    assert 22 < budgets[1] <= 30
    assert result["status"] == "feasible"
    assert result["proved"] == list(solver.GOALS[:4])
    assert validate(shop, result["operations"])["onTime"] == 1


def test_trial_timeout_does_not_rule_out_all_on_time(shop, monkeypatch):
    from backend import solver

    original = solver.search

    def skip_trial(model, seconds):
        monkeypatch.setattr(solver, "search", original)
        return None, solver.cp_model.UNKNOWN

    monkeypatch.setattr(solver, "search", skip_trial)
    result = solve(shop, 3)
    assert result["status"] == "optimal"
    assert validate(shop, result["operations"])["onTime"] == 1


def test_early_friday_close(shop):
    shop["close"][4] = 1080
    # One minute short of a 196-minute route.
    shop["orders"][0].update(ready=4 * 1440 + 1080 - 195, priority="MUST", deadline=END)
    assert solve(shop, 2)["status"] == "infeasible"
    shop["orders"][0]["ready"] -= 1
    result = solve(shop, 2)
    assert validate(shop, result["operations"])["completed"] == 1
    assert result["operations"][-1]["end"] == 4 * 1440 + 1080
