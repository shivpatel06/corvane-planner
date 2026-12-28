"""Store validated schedules with the inputs and review decisions that produced them."""

import json

from fastapi import HTTPException

from .review import snapshot


def events(db):
    return [r[0] for r in db.execute("SELECT payload FROM events ORDER BY rowid")]


def history(db):
    rows = db.execute("SELECT id, created, active, parent FROM plans ORDER BY id DESC")
    return [
        {"id": i, "created": created, "active": bool(active), "parent": parent}
        for i, created, active, parent in rows
    ]


def record(db, inputs, plan, parent):
    if snapshot(db) != inputs:
        raise ValueError(
            "Inputs changed during scheduling. Refresh and generate again."
        )
    db.execute("UPDATE plans SET active = 0 WHERE active = 1")
    return db.execute(
        """INSERT INTO plans(inputs, result, decisions, active, parent)
           VALUES (?, ?, ?, 1, ?)""",
        (json.dumps(inputs), json.dumps(plan), json.dumps(events(db)), parent),
    ).lastrowid


def read(db, version):
    row = db.execute(
        "SELECT inputs, result, decisions FROM plans WHERE id = ?", (version,)
    ).fetchone()
    if not row:
        raise HTTPException(404, "Plan version unavailable. Refresh the planner.")
    inputs, result, decisions = map(json.loads, row)
    return dict(result, id=version, inputs=inputs), decisions


def restore(db, version):
    plan, decisions = read(db, version)
    db.execute("DELETE FROM events")
    db.executemany("INSERT INTO events VALUES (?)", [(e,) for e in decisions])
    if snapshot(db) != plan["inputs"]:
        raise ValueError("Factory data changed. This version can only be viewed.")
    db.execute("UPDATE plans SET active = (id = ?)", (version,))
