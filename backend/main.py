from typing import Literal

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .data import END
from .review import (
    Hours,
    MachineEdit,
    OrderEdit,
    Outage,
    available,
    review,
    save,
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
        return snapshot(db)


@app.post("/api/suggestions/{sid}/{decision}")
def decide(sid: int, decision: Literal["approved", "rejected"]):
    with state() as db:
        review(db, sid, decision)


@app.patch("/api/orders/{oid}")
def order(oid: int, edit: OrderEdit):
    with state() as db:
        if not any(o["id"] == oid for o in snapshot(db)["orders"]):
            raise ValueError("Unknown order")
        save(
            db,
            {
                "kind": "order",
                "target": str(oid),
                "value": edit.model_dump(mode="json"),
            },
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
def hours(edit: Hours):
    if any(v not in (1200, 1320) for v in edit.close):
        raise ValueError("Choose 20:00 or 22:00")
    with state() as db:
        save(db, {"kind": "hours", "value": edit.close})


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


@app.post("/api/schedule/generate")
def generate():
    d = planning()
    s = solve(d, 15)
    if "operations" in s:
        try:
            s["metrics"] = validate(d, s["operations"])
        except ValueError as exc:
            raise HTTPException(500, "Schedule failed validation — " + str(exc))
    return s
