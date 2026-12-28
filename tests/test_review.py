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
