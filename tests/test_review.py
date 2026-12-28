"""Exercise the real API with an isolated overrides database per test."""

import pytest
from fastapi.testclient import TestClient

from backend.data import END, load, minute
from backend.main import app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("PLANNER_DB", str(tmp_path / "planner.db"))
    with TestClient(app) as api:
        yield api


def planning(client):
    response = client.get("/api/planning-data")
    assert response.status_code == 200, response.text
    return response.json()


def test_baseline_and_idempotent_review(client):
    d = planning(client)
    orders = {o["id"]: o for o in d["orders"]}
    assert len(orders) == 22 and d["total"] == 2549
    assert 4099 not in orders and 4122 in orders
    assert orders[4110]["qty"] == 15 and orders[4110]["parts"] == 120
    assert orders[4116]["qty"] == 100
    assert round(d["machines"]["B1"]["rates"]["primer"], 2) == 22.49
    assert client.post("/api/suggestions/9136/approved").is_success
    assert planning(client)["total"] == 2584
    assert client.post("/api/suggestions/9136/approved").status_code == 409
    assert client.post("/api/suggestions/9136/rejected").status_code == 409
    assert load()["total"] == 2549
    assert client.post("/api/reset").is_success
    assert client.post("/api/suggestions/9136/rejected").is_success
    assert planning(client)["total"] == 2549


def test_stale_quantity_and_ambiguous_requests(client):
    edit = {"qty": 101, "priority": "MUST", "due": "2027-01-13", "notes": "Reviewed"}
    assert client.patch("/api/orders/4116", json=edit).is_success
    for sid in (9136, 9141, 9143):
        assert client.post(f"/api/suggestions/{sid}/approved").status_code == 409
    assert planning(client)["total"] == 2550
    assert client.patch("/api/orders/4116", json={**edit, "qty": 0}).status_code == 422


def test_approved_restrictions_and_superseded_maintenance(client):
    baseline = planning(client)
    assert [x["line"] for x in baseline["outages"]] == ["I2"]
    assert not baseline["bans"] and not baseline["staff"]
    assert baseline["close"] == [1320] * 5
    for sid in (9147, 9133, 9137, 9138, 9144):
        assert client.post(f"/api/suggestions/{sid}/approved").is_success
    d = planning(client)
    assert [(x["line"], x["start"], x["end"]) for x in d["outages"]] == [
        ("I2", 3240, 3480),
        ("P1", 3240, 3720),
    ]
    assert d["close"] == [1200, 1200, 1320, 1320, 1320]
    assert d["staff"] == [{"start": 5160, "end": 5640, "limit": 2}]
    assert d["bans"] == [{"line": "B2", "alloy": "steel", "until": END}]
    assert {
        o["id"] for o in d["orders"] if o["ready"] == minute("2027-01-13 10:00")
    } == {4113, 4152}
    assert client.post("/api/clear/B2/5040").is_success
    assert planning(client)["bans"][0]["until"] == 5040


def test_machine_and_downtime_edits(client):
    for rate in [0, -10, 30]:
        response = client.patch(
            "/api/machines/B1", json={"rates": {"primer": rate}, "setup": 18}
        )
        assert response.is_success == (rate > 0)
    assert planning(client)["machines"]["B1"]["rates"]["primer"] == 30
    stop = {"line": "P1", "start": 370, "end": 410, "reason": "Repair"}
    assert client.post("/api/downtime", json=stop).is_success
    assert client.post("/api/downtime", json=stop).status_code == 409
    assert client.request("DELETE", "/api/downtime", json=stop).is_success
    assert stop not in planning(client)["outages"]


def test_generate_endpoint_respects_mandatory_date(client):
    # Masked parts first arrive Tuesday. Monday completion is impossible.
    edit = {"qty": 130, "priority": "MUST", "due": "2027-01-11", "notes": ""}
    assert client.patch("/api/orders/4137", json=edit).is_success
    response = client.post("/api/schedule/generate")
    assert response.is_success and response.json()["status"] == "infeasible"


def test_plan_history_restore_and_branch(client, monkeypatch):
    # Empty placement is valid when every order is optional.
    monkeypatch.setattr(
        "backend.main.solve",
        lambda d: {"status": "feasible", "proved": [], "operations": []},
    )
    generate = "/api/schedule/generate"
    assert client.post(generate).json()["id"] == 1
    first = client.get("/api/plans/1").json()
    assert first["inputs"]["total"] == 2549
    assert client.post("/api/suggestions/9136/approved").is_success
    assert planning(client)["stale"]
    assert client.post(generate).json()["id"] == 2
    assert planning(client)["versions"][0]["parent"] == 1
    assert client.get("/api/plans/1").json() == first
    assert planning(client)["total"] == 2584
    assert client.post("/api/plans/1/restore").is_success
    restored = planning(client)
    assert restored["base"] == 1 and not restored["stale"]
    assert restored["total"] == 2549
    assert client.post("/api/suggestions/9136/rejected").is_success
    assert client.post(generate).json()["id"] == 3
    assert planning(client)["versions"][0]["parent"] == 1
    assert client.post("/api/reset").is_success
    assert planning(client)["base"] is None
    assert client.post("/api/plans/2/restore").is_success
    assert planning(client)["total"] == 2584
    assert client.post("/api/suggestions/9136/rejected").status_code == 409
    assert client.post("/api/plans/999/restore").status_code == 404
    assert len(planning(client)["versions"]) == 3


def test_changed_inputs_during_generation(client, monkeypatch):
    def generate(d):
        assert client.post("/api/suggestions/9136/approved").is_success
        return {"status": "feasible", "proved": [], "operations": []}

    monkeypatch.setattr("backend.main.solve", generate)
    assert client.post("/api/schedule/generate").status_code == 409
    assert planning(client)["versions"] == []
    assert planning(client)["total"] == 2584


def inbox_status(client, sid):
    return next(s["status"] for s in planning(client)["suggestions"] if s["id"] == sid)


def test_acknowledge_and_dismiss_do_not_apply_changes(client):
    initial = planning(client)
    assert client.post("/api/suggestions/9117/reviewed").is_success
    assert client.post("/api/suggestions/9143/dismissed").is_success
    assert inbox_status(client, 9117) == "reviewed"
    assert inbox_status(client, 9143) == "dismissed"
    assert client.post("/api/suggestions/9136/reviewed").status_code == 409
    assert planning(client)["orders"] == initial["orders"]
    assert planning(client)["stock"] == initial["stock"]


@pytest.mark.parametrize(
    "sid,oid,due",
    [
        (9143, 4110, "2027-01-12"),
        (9141, 4131, "2027-01-14"),
        (9141, 4143, "2027-01-14"),
    ],
)
def test_followup_edits_only_selected_order(client, sid, oid, due):
    orders = {o["id"]: o for o in planning(client)["orders"]}
    edit = {k: orders[oid][k] for k in ("qty", "priority", "notes")}
    edit["due"] = due
    assert client.patch(f"/api/orders/4116?sid={sid}", json=edit).status_code == 409
    assert inbox_status(client, sid) == "pending"
    url = f"/api/orders/{oid}?sid={sid}"
    assert client.patch(url, json=edit).is_success
    assert client.patch(url, json=edit).status_code == 409
    assert inbox_status(client, sid) == "reviewed"
    for o in planning(client)["orders"]:
        if o["id"] == oid:
            assert o["due"] == due
        else:
            assert o == orders[o["id"]]


def test_verified_cancellation_and_restore(client, monkeypatch):
    monkeypatch.setattr(
        "backend.main.solve",
        lambda d: {"status": "feasible", "proved": [], "operations": []},
    )
    client.post("/api/schedule/generate")
    path = "/api/orders/4137/cancel?sid=9140"
    assert client.post(path).status_code == 422
    assert (
        client.post("/api/orders/4140/cancel?sid=9140&confirmed=yes").status_code == 409
    )
    assert inbox_status(client, 9140) == "pending"
    assert client.post(path + "&confirmed=yes").is_success
    assert client.post(path + "&confirmed=yes").status_code == 409
    d = planning(client)
    assert d["total"] == 2419 and len(d["orders"]) == 21 and d["stale"]
    assert d["cancelled"][0]["id"] == 4137
    assert (
        4137 not in client.post("/api/schedule/generate").json()["metrics"]["unplaced"]
    )
    assert client.post("/api/orders/4137/reopen").is_success
    assert planning(client)["total"] == 2549 and inbox_status(client, 9140) == "pending"
    assert client.post("/api/plans/2/restore").is_success
    assert planning(client)["total"] == 2419
    assert client.post("/api/plans/1/restore").is_success
    assert planning(client)["total"] == 2549


def test_friday_request_preserves_other_shifts(client):
    assert client.post("/api/suggestions/9138/approved").is_success
    close = [1200, 1200, 1320, 1320, 1080]
    assert client.patch("/api/hours?sid=9134", json={"close": close}).is_success
    assert planning(client)["close"] == close
    assert inbox_status(client, 9134) == "reviewed"


def test_revisit_dismissal_preserves_approvals(client):
    assert client.post("/api/suggestions/9136/approved").is_success
    assert client.post("/api/suggestions/9136/revisit").status_code == 409
    assert client.post("/api/suggestions/9134/dismissed").is_success
    assert client.post("/api/suggestions/9134/revisit").is_success
    assert inbox_status(client, 9134) == "pending"
    assert planning(client)["total"] == 2584
    assert client.post("/api/suggestions/9134/revisit").status_code == 409
