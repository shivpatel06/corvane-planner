"""Factory-local minutes from Monday midnight. Read only the supplied export."""

import sqlite3
from contextlib import closing
from datetime import datetime
from math import ceil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MONDAY = datetime(2027, 1, 11)
DAY = 1440
END = 4 * DAY + 22 * 60


def minute(value):
    return int((datetime.fromisoformat(value) - MONDAY).total_seconds() // 60)


def duration(order, machine):
    return ceil(order["parts"] * 60 / machine["rates"][order["format"]])


def source():
    db = sqlite3.connect((ROOT / "data/corvane.db").as_uri() + "?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    return db


def load():
    with closing(source()) as db:
        orders = [
            dict(r)
            for r in db.execute("""
        SELECT order_id id,customer,qty,unit,priority,due,coalesce(notes,'') notes,
        product_code,name,format,alloy,chemistry,raw_stock,hold_hours,dry_hours,parts_per_kit
        FROM orders JOIN products USING(product_code) WHERE status='open' ORDER BY due,order_id""")
        ]
        machines = {
            r["line"]: dict(
                r, rates={}, official={}, setup=16 if r["stage"] == "coat" else 0
            )
            for r in db.execute("select line,name,stage from lines")
        }
        for line, fmt, rate in db.execute(
            "select line,format,parts_per_hour from rates order by effective"
        ):
            machines[line]["official"][fmt] = rate
            machines[line]["rates"][fmt] = rate
        for line, fmt, rate in db.execute("""
            SELECT line,format,60.0*sum(qty*CASE unit WHEN 'kit' THEN parts_per_kit ELSE 1 END)/sum(minutes)
            FROM machine_log JOIN orders USING(order_id) JOIN products USING(product_code)
            WHERE state='RUN' AND minutes>0 GROUP BY line,format"""):
            if fmt in machines[line]["rates"] and rate > 0:
                machines[line]["rates"][fmt] = rate
        for line, m in machines.items():
            last = db.execute(
                """SELECT ts,alloy,chemistry FROM machine_log JOIN orders USING(order_id)
            JOIN products USING(product_code) WHERE line=? AND state='RUN' ORDER BY ts DESC LIMIT 1""",
                (line,),
            ).fetchone()
            clean = db.execute(
                "select * from cleaning_log where line=? order by started desc limit 1",
                (line,),
            ).fetchone()
            m["initial"] = dict(last) if last else None
            if clean and (not last or clean["started"] > last["ts"]):
                m["initial"] = {
                    "alloy": clean["to_metal"],
                    "chemistry": "chromate",
                    "uncertain": True,
                }
        matrix = {a + ">" + b: n for a, b, n in db.execute("select * from cleandowns")}
        stock = {
            s: minute(t) if t else 0
            for s, t in db.execute("select stock,arrives from stock")
        }
        outages = [
            {
                "line": l,
                "start": max(0, minute(a)),
                "end": min(END, minute(b)),
                "reason": r,
            }
            for l, a, b, r in db.execute("select * from downtime")
            if minute(b) > 0 and minute(a) < END
        ]
    data = {
        "orders": orders,
        "machines": machines,
        "matrix": matrix,
        "stock": stock,
        "outages": outages,
        "close": [1320] * 5,
        "bans": [],
        "staff": [],
    }
    refresh(data)
    return data


def refresh(data):
    for o in data["orders"]:
        o["parts"] = o["qty"] * (o["parts_per_kit"] if o["unit"] == "kit" else 1)
        o["ready"] = data["stock"][o["raw_stock"]]
        o["deadline"] = minute(o["due"]) + DAY
    data["total"] = sum(o["parts"] for o in data["orders"])
