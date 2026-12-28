"""Replay local decisions over the immutable export. Proposals alone never mutate it."""

import json
import os
import sqlite3
from contextlib import closing, contextmanager
from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .data import END, ROOT, load, minute, refresh, source


class Schema(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class OrderEdit(Schema):
    qty: int = Field(gt=0, le=1000000)
    priority: Literal["NORMAL", "RUSH", "MUST"]
    due: date = Field(ge=date(2026, 1, 1), le=date(2028, 12, 31))
    notes: str = Field(max_length=2000)


class MachineEdit(Schema):
    rates: dict[str, float]
    setup: int = Field(ge=0, le=960)


class Outage(Schema):
    line: str
    start: int = Field(ge=0)
    end: int = Field(le=END)
    reason: str = Field(min_length=1, max_length=150)


class Hours(Schema):
    close: list[int] = Field(min_length=5, max_length=5)


class Suggestion(Schema):
    sources: list[int] = Field(min_length=1)
    title: str
    summary: str
    kind: Literal[
        "quantity",
        "stock",
        "outage",
        "ban",
        "hours",
        "staff",
        "clarify",
        "request",
        "info",
    ]
    target: str
    old: str
    new: str


class Cache(Schema):
    origin: str
    items: list[Suggestion]


@contextmanager
def state():
    with (
        closing(sqlite3.connect(os.getenv("PLANNER_DB", ROOT / "planner.db"))) as db,
        db,
    ):
        db.execute("CREATE TABLE IF NOT EXISTS events (payload TEXT NOT NULL)")
        db.execute("""CREATE TABLE IF NOT EXISTS plans (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
            inputs TEXT NOT NULL, result TEXT NOT NULL, decisions TEXT NOT NULL,
            active INTEGER NOT NULL, parent INTEGER
        )""")
        db.execute("BEGIN IMMEDIATE")
        yield db


def save(db, event):
    db.execute("INSERT INTO events VALUES (?)", (json.dumps(event),))


def available(d, x):
    if x["line"] not in d["machines"] or x["start"] >= x["end"]:
        raise ValueError("Invalid downtime")
    if any(
        y["line"] == x["line"] and y["start"] < x["end"] and y["end"] > x["start"]
        for y in d["outages"]
    ):
        raise ValueError("Downtime overlaps another entry")


def proposal(d, s):
    k, t, v = s.kind, s.target, s.new
    if k == "quantity":
        o = next((o for o in d["orders"] if str(o["id"]) == t), None)
        if not o or str(o["qty"]) != s.old or not 0 < int(v) <= 1000000:
            raise ValueError("Quantity changed since extraction")
        return {"kind": "order", "target": t, "value": {"qty": int(v)}}
    if k == "stock":
        if d["stock"].get(t) != minute(s.old):
            raise ValueError("Stock arrival changed")
        return {"kind": k, "target": t, "value": minute(v)}
    if k == "outage":
        a, b = v.split("/")
        x = Outage(line=t, start=minute(a), end=minute(b), reason=s.title).model_dump()
        available(d, x)
        return {"kind": k, "value": x}
    if k == "ban":
        if t not in d["machines"] or v not in {o["alloy"] for o in d["orders"]}:
            raise ValueError("Unknown restriction")
        return {"kind": k, "value": {"line": t, "alloy": v, "until": END}}
    if k == "hours":
        days = [int(i) for i in t.split(",")]
        close = d["close"].copy()
        for i in days:
            if (
                i not in range(5)
                or close[i] != int(s.old)
                or int(v) not in (1200, 1320)
            ):
                raise ValueError("Hours changed")
            close[i] = int(v)
        return {"kind": k, "value": close}
    if k == "staff":
        a, b = t.split("/")
        if not 0 <= minute(a) < minute(b) <= END or not 1 <= int(v) <= 3:
            raise ValueError("Invalid capacity")
        return {
            "kind": k,
            "value": {"start": minute(a), "end": minute(b), "limit": int(v)},
        }
    return None


def apply(d, e):
    k, v, t = e["kind"], e.get("value"), e.get("target")
    if k == "order":
        next(o for o in d["orders"] if str(o["id"]) == t).update(v)
    elif k == "cancel":
        order = next(o for o in d["orders"] if str(o["id"]) == t)
        d["orders"].remove(order)
        d.setdefault("cancelled", []).append(order)
    elif k == "reopen":
        order = next(o for o in d["cancelled"] if str(o["id"]) == t)
        d["cancelled"].remove(order)
        if not d["cancelled"]:
            del d["cancelled"]
        d["orders"].append(order)
        d["orders"].sort(key=lambda o: (o["deadline"], o["id"]))
    elif k == "machine":
        d["machines"][t].update(v)
    elif k == "stock":
        d["stock"][t] = v
    elif k == "hours":
        d["close"] = v
    elif k == "outage":
        d["outages"].append(v)
    elif k == "remove":
        d["outages"].remove(v)
    elif k == "ban":
        d["bans"].append(v)
    elif k == "clear":
        for ban in d["bans"]:
            if ban["line"] == t:
                ban["until"] = v
    elif k == "staff":
        d["staff"].append(v)


def messages():
    with closing(source()) as db:
        return {
            r["id"]: dict(r)
            for r in db.execute("SELECT * FROM inbox ORDER BY received")
        }


def snapshot(db):
    d = load()
    reviewed = {}
    for (payload,) in db.execute("SELECT payload FROM events ORDER BY rowid"):
        e = json.loads(payload)
        if "source" in e:
            reviewed[e["source"]] = e["status"]
        apply(d, e)
    refresh(d)
    cache = Cache.model_validate_json((ROOT / "data/suggestions.json").read_text())
    inbox = messages()
    d.update(origin=cache.origin, suggestions=[])
    for s in cache.items:
        sid = s.sources[-1]
        status = reviewed.get(sid, "pending")
        error = None
        if status == "pending":
            try:
                proposal(d, s)
            except ValueError as exc:
                error = str(exc)
        d["suggestions"].append(
            dict(
                **s.model_dump(),
                id=sid,
                status=status,
                error=error,
                messages=[inbox[i] for i in s.sources],
            )
        )
    return d


def pending_item(d, sid):
    item = next((s for s in d["suggestions"] if s["id"] == sid), None)
    if not item or item["status"] != "pending":
        raise ValueError("Already reviewed or unavailable")
    return Suggestion(**{k: item[k] for k in Suggestion.model_fields})


def review(db, sid, decision):
    d = snapshot(db)
    if decision == "revisit":
        # Earlier demos stored dismissals as rejected. Never reopen an applied change.
        item = next((x for x in d["suggestions"] if x["id"] == sid), None)
        if (
            not item
            or item["kind"] not in ("request", "clarify", "info")
            or item["status"] not in ("dismissed", "rejected")
        ):
            raise ValueError("Only dismissed messages can be revisited")
        save(db, {"kind": "revisit", "source": sid, "status": "pending"})
        return
    s = pending_item(d, sid)
    if s.kind == "info":
        allowed = ("reviewed",)
    elif s.kind in ("request", "clarify"):
        allowed = ("dismissed",)
    else:
        allowed = ("approved", "rejected")
    if decision not in allowed:
        raise ValueError("Choose a valid action for this message")
    change = {"kind": "dismiss"}
    if decision == "approved":
        change = proposal(d, s)
        if not change:
            raise ValueError("Requires clarification or a manual edit")
    save(db, dict(**change, source=sid, status=decision, evidence=s.model_dump()))


# Manual follow-ups for this export. Keep routing metadata outside saved schedules.
FOLLOW_UPS = {
    9143: {"action": "edit", "orders": [4110], "due": "2027-01-12"},
    9141: {"action": "select", "orders": [4131, 4143], "due": "2027-01-14"},
    9140: {"action": "verify", "orders": [4137]},
    9134: {"action": "hours", "day": 4, "close": 1080},
}


def save_edit(db, event, sid=None):
    """Record the manual edit and its source in one transaction."""
    if sid is not None:
        item = pending_item(snapshot(db), sid)
        route = FOLLOW_UPS.get(sid)
        if not route:
            raise ValueError("No manual action for this message")
        if event["kind"] == "hours":
            if route["action"] != "hours":
                raise ValueError("Not an hours request")
        elif int(event["target"]) not in route.get("orders", []):
            raise ValueError("Order does not match this request")
        elif (event["kind"] == "cancel") != (route["action"] == "verify"):
            raise ValueError("Invalid order action")
        event.update(source=sid, status="reviewed", evidence=item.model_dump())
    save(db, event)
