from typing import Literal

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from . import history
from .data import END
from .review import (
    FOLLOW_UPS,
    Hours,
    MachineEdit,
    OrderEdit,
    Outage,
    available,
    review,
    save,
    save_edit,
    snapshot,
    state,
)
from .solver import solve
from .validation import validate

app = FastAPI(title="Corvane")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_methods=["GET", "POST", "DELETE", "PATCH"],
    allow_headers=["Content-Type"],
)


@app.exception_handler(ValueError)
def invalid(request, exc):
    return JSONResponse(status_code=409, content={"detail": str(exc)})


@app.get("/api/planning-data")
def planning():
    with state() as db:
        d = snapshot(db)
        versions = history.history(db)
        base = next((v["id"] for v in versions if v["active"]), None)
        return dict(
            d,
            followUps=FOLLOW_UPS,
            versions=versions,
            base=base,
            stale=bool(base and history.read(db, base)[0]["inputs"] != d),
        )


@app.get("/api/plans/{version}")
def saved_plan(version: int):
    with state() as db:
        return history.read(db, version)[0]


@app.post("/api/plans/{version}/restore")
def restore_plan(version: int):
    with state() as db:
        history.restore(db, version)


@app.post("/api/suggestions/{sid}/{decision}")
def decide(
    sid: int,
    decision: Literal["approved", "rejected", "reviewed", "dismissed", "revisit"],
):
    with state() as db:
        review(db, sid, decision)


@app.patch("/api/orders/{oid}")
def order(oid: int, edit: OrderEdit, sid: int | None = None):
    with state() as db:
        if not any(o["id"] == oid for o in snapshot(db)["orders"]):
            raise ValueError("Unknown order")
        save_edit(
            db,
            {
                "kind": "order",
                "target": str(oid),
                "value": edit.model_dump(mode="json"),
            },
            sid,
        )


@app.post("/api/orders/{oid}/cancel")
def cancel_order(oid: int, sid: int, confirmed: Literal["yes"]):
    with state() as db:
        if not any(o["id"] == oid for o in snapshot(db)["orders"]):
            raise ValueError("Order is no longer active")
        save_edit(db, {"kind": "cancel", "target": str(oid)}, sid)


@app.post("/api/orders/{oid}/reopen")
def reopen_order(oid: int):
    with state() as db:
        if not any(o["id"] == oid for o in snapshot(db).get("cancelled", [])):
            raise ValueError("Order is not cancelled")
        sid = next(
            k
            for k, route in FOLLOW_UPS.items()
            if route["action"] == "verify" and oid in route["orders"]
        )
        save(
            db,
            {"kind": "reopen", "target": str(oid), "source": sid, "status": "pending"},
        )


@app.patch("/api/machines/{line}")
def machine(line: str, edit: MachineEdit):
    with state() as db:
        m = snapshot(db)["machines"].get(line)
        if (
            not m
            or edit.rates.keys() != m["rates"].keys()
            or any(v < 0.001 for v in edit.rates.values())
            or (m["stage"] != "coat" and edit.setup)
        ):
            raise ValueError("Check compatible formats, positive rates and setup")
        save(db, {"kind": "machine", "target": line, "value": edit.model_dump()})


@app.patch("/api/hours")
def hours(edit: Hours, sid: int | None = None):
    if any(
        v not in (1200, 1320) and not (i == 4 and v == 1080)
        for i, v in enumerate(edit.close)
    ):
        raise ValueError("Choose 20:00 or 22:00, or 18:00 on Friday")
    with state() as db:
        save_edit(db, {"kind": "hours", "value": edit.close}, sid)


@app.post("/api/downtime")
def add(edit: Outage):
    with state() as db:
        available(snapshot(db), edit.model_dump())
        save(db, {"kind": "outage", "value": edit.model_dump()})


@app.delete("/api/downtime")
def remove(edit: Outage):
    with state() as db:
        if edit.model_dump() not in snapshot(db)["outages"]:
            raise ValueError("Downtime has changed")
        save(db, {"kind": "remove", "value": edit.model_dump()})


@app.post("/api/clear/{line}/{at}")
def clear(line: str, at: int):
    with state() as db:
        if not 0 <= at <= END or not any(
            x["line"] == line for x in snapshot(db)["bans"]
        ):
            raise ValueError("Invalid clearance")
        save(db, {"kind": "clear", "target": line, "value": at})


@app.post("/api/reset")
def reset():
    with state() as db:
        db.execute("DELETE FROM events")
        db.execute("UPDATE plans SET active = 0")


@app.post("/api/schedule/generate")
def generate():
    with state() as db:
        d = snapshot(db)
        parent = db.execute("SELECT id FROM plans WHERE active = 1").fetchone()
    s = solve(d)
    if "operations" in s:
        try:
            s["metrics"] = validate(d, s["operations"])
        except ValueError as exc:
            raise HTTPException(500, "Schedule failed validation — " + str(exc))
        with state() as db:
            s["id"] = history.record(db, d, s, parent[0] if parent else None)
    return s
