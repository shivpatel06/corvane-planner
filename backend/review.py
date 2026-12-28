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


def review(db, sid, decision):
    d = snapshot(db)
    item = next((s for s in d["suggestions"] if s["id"] == sid), None)
    if not item or item["status"] != "pending":
        raise ValueError("Already reviewed or unavailable")
    s = Suggestion(**{k: item[k] for k in Suggestion.model_fields})
    change = {"kind": "dismiss"}
    if decision == "approved":
        change = proposal(d, s)
        if not change:
            raise ValueError("Requires clarification or a manual edit")
    save(db, dict(**change, source=sid, status=decision, evidence=s.model_dump()))
