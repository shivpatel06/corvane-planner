"use client";

import { useState } from "react";
import { Clock3, ArrowUpRight } from "lucide-react";
import {
  Data,
  Plan,
  Order,
  Op,
  stageName,
  quantity,
  date,
  day,
  days,
  time,
  stamp,
} from "./model";
import "./timeline.css";

type Context = { data: Data; plan: Plan };
const range = (op: Op) => stamp(op.start) + "–" + time(op.end);
const labels = { ...stageName, outage: "Unavailable" };

function finish(plan: Plan, order: Order) {
  const end = plan.operations.find(
    (op) => op.id === order.id && op.stage === "inspect",
  )?.end;
  return end ? stamp(end) : "Unscheduled";
}

function constraints(order: Order) {
  const notes = [];
  if (order.ready)
    notes.push(order.raw_stock + " available " + stamp(order.ready));
  if (order.hold_hours != null)
    notes.push(order.hold_hours + "h max wait from prep to setup");
  if (order.dry_hours)
    notes.push(order.dry_hours + "h drying before inspection");
  return notes.join(" · ");
}

export function Schedule({
  data,
  plan,
  inspect,
}: Context & { inspect: (o: Order) => void }) {
  const m = plan.metrics;
  const exceptions = [...m.late, ...m.unplaced];
  const [single, setSingle] = useState(false);
  const [index, setIndex] = useState(0);
  const [selected, select] = useState<number | undefined>(exceptions[0]);
  const [hover, highlight] = useState<Op>();
  const current = hover?.id ?? selected;
  const visible = single ? [index] : days.map((_, i) => i);
  const byId = (id: number) => data.orders.find((o) => o.id === id)!;
  function open(id: number) {
    select(id);
    highlight(undefined);
    inspect(byId(id));
  }
  return (
    <div className="production">
      <section className="panel prodMetrics">
        <div>
          Projected on time
          <b>
            {m.onTime} of {data.orders.length}{" "}
            <span className={"tag " + (m.rate >= 95 ? "hit" : "amber")}>
              {m.rate}%
            </span>
          </b>
        </div>
        <div>
          Parts completed
          <b>
            {m.parts.toLocaleString()} <small>{m.completed} orders</small>
          </b>
        </div>
        <div>
          Late orders<b>{m.late.length}</b>
        </div>
        <div>
          Unscheduled
          <b>
            {m.unplaced.length}{" "}
            {exceptions.length > 0 && <a href="#exceptions">View details ↓</a>}
          </b>
        </div>
      </section>
      <section className="panel">
        <div className="row pad">
          <h2>Machine timeline</h2>
          <div className="prodLegend">
            {Object.entries(labels).map(([key, value]) => (
              <span key={key}>
                <i className={key} />
                {value}
              </span>
            ))}
          </div>
          <div className="prodToggle">
            <button aria-pressed={!single} onClick={() => setSingle(false)}>
              Week
            </button>
            <button aria-pressed={single} onClick={() => setSingle(true)}>
              Day
            </button>
            {single && (
              <select
                aria-label="Day"
                value={index}
                onChange={(e) => setIndex(+e.target.value)}
              >
                {days.map((x, i) => (
                  <option key={x} value={i}>
                    {day(i)}
                  </option>
                ))}
              </select>
            )}
          </div>
        </div>
        <div className="prodScroll">
          <table className={"prodGrid " + (single ? "daily" : "weekly")}>
            <thead>
              <tr>
                <th>Machine</th>
                {visible.map((i) => (
                  <th key={i}>
                    {single ? (
                      <div className="prodScale">
                        {Array.from({ length: 9 }, (_, n) => (
                          <span key={n}>{time(360 + 120 * n)}</span>
                        ))}
                      </div>
                    ) : (
                      day(i)
                    )}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {Object.values(data.machines).map((machine) => (
                <tr key={machine.line}>
                  <th scope="row">
                    {machine.line} {machine.name}
                  </th>
                  {visible.map((i) => {
                    const begin = i * 1440 + 360,
                      end = begin + 960,
                      close = i * 1440 + data.close[i];
                    const position = (start: number, stop: number) => ({
                      left: (Math.max(start, begin) - begin) / 9.6 + "%",
                      width:
                        (Math.min(stop, end) - Math.max(start, begin)) / 9.6 +
                        "%",
                    });
                    return (
                      <td key={i}>
                        <div className="prodCell">
                          <div
                            className="prodClosed"
                            style={position(close, end)}
                          />
                          {data.outages
                            .filter(
                              (x) =>
                                x.line === machine.line &&
                                x.start < end &&
                                x.end > begin,
                            )
                            .map((x) => (
                              <div
                                key={x.start}
                                className="outage"
                                style={position(x.start, x.end)}
                                title={
                                  x.reason +
                                  " · " +
                                  stamp(x.start) +
                                  "–" +
                                  time(x.end)
                                }
                              >
                                {single && x.reason}
                              </div>
                            ))}
                          {plan.operations
                            .filter(
                              (x) =>
                                x.line === machine.line &&
                                x.start >= begin &&
                                x.start < end,
                            )
                            .map((op) => {
                              const label =
                                "#" +
                                op.id +
                                " · " +
                                stageName[op.stage] +
                                " · " +
                                range(op);
                              const width = op.end - op.start;
                              return (
                                <button
                                  key={op.start}
                                  className={
                                    op.stage +
                                    (op.id === current ? " marked" : "")
                                  }
                                  title={label}
                                  aria-label={label}
                                  style={position(op.start, op.end)}
                                  onMouseEnter={() => highlight(op)}
                                  onMouseLeave={() => highlight(undefined)}
                                  onFocus={() => highlight(op)}
                                  onBlur={() => highlight(undefined)}
                                  onClick={() => open(op.id)}
                                >
                                  {width >= (single ? 90 : 315)
                                    ? "#" + op.id
                                    : ""}
                                </button>
                              );
                            })}
                        </div>
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="row pad">
          <span className="muted">
            {hover
              ? "#" +
                hover.id +
                " · " +
                stageName[hover.stage] +
                " · " +
                hover.line +
                " · " +
                range(hover)
              : "06:00–22:00 local time · Select a block to inspect the order."}
          </span>
          <select
            aria-label="Inspect order"
            value=""
            onChange={(e) => open(+e.target.value)}
          >
            <option disabled value="">
              Find order
            </option>
            {data.orders.map((o) => (
              <option key={o.id} value={o.id}>
                #{o.id} · {o.customer}
              </option>
            ))}
          </select>
        </div>
      </section>
      <div id="exceptions">
        {exceptions.map((id) => {
          const o = byId(id);
          return (
            <section
              key={id}
              className="panel row pad prodException"
              onMouseEnter={() => select(id)}
            >
              <Clock3 />
              <div className="grow">
                <h3>
                  #{id}  {o.customer}{" "}
                  <span className="tag amber">
                    {m.late.includes(id) ? "Late" : "Unscheduled"}
                  </span>
                </h3>
                <p>
                  {o.name} · {quantity(o)}
                </p>
                <b>
                  Due {date(o.due)} → {finish(plan, o)}
                </b>
                <small>{constraints(o)}</small>
              </div>
              <button className="link" onClick={() => open(id)}>
                View order <ArrowUpRight />
              </button>
            </section>
          );
        })}
      </div>
      <details className="prodProof">
        <summary>
          Validated · {plan.status === "optimal" ? "Optimal" : "Feasible"} ·{" "}
          {plan.proved.length}/5 objectives proven
        </summary>
        <p>
          {plan.proved.length
            ? "Proven in order — " + plan.proved.join(", ") + ". "
            : ""}
          {plan.status !== "optimal" &&
            "Valid schedule found. Further optimization may improve results."}
        </p>
        <p>
          {m.rush} Rush orders on time · {m.tardiness} minutes late across
          completed orders · {m.overtime} machine-minutes of overtime
        </p>
        <p>
          Readiness means final inspection is complete. All open orders count
          toward the on-time rate.
        </p>
      </details>
    </div>
  );
}

export function Detail({ data, plan, order }: Context & { order: Order }) {
  const steps = plan.operations.filter((op) => op.id === order.id);
  const late = plan.metrics.late.includes(order.id);
  const prep = steps.find((x) => x.stage === "prep");
  const setup =
    steps.find((x) => x.stage === "setup") ??
    steps.find((x) => x.stage === "coat");
  return (
    <div className="prodDetail">
      <section>
        <h2>{order.customer}</h2>
        <p>
          {order.name} · {quantity(order)}
          {order.unit === "kit" && " · " + order.parts + " parts"}
        </p>
      </section>
      <section className="row">
        <div>
          Due<h3>{date(order.due)}</h3>
        </div>
        <div>
          Projected ready<h3>{finish(plan, order)}</h3>
        </div>
      </section>
      <section className={late || !steps.length ? "prodRisk" : ""}>
        <h3>
          {late
            ? "Late in this plan"
            : !steps.length
              ? "Unscheduled in this plan"
              : "On time"}
        </h3>
        <p>{constraints(order) || order.raw_stock + " on site"}</p>
        {prep && setup && (
          <p>{setup.start - prep.end} min from prep finish to coating setup</p>
        )}
      </section>
      {steps.length > 0 && (
        <section>
          <h3>Production steps</h3>
          {steps.map((op) => (
            <div className="prodStep" key={op.stage + op.line}>
              <i className={op.stage} />
              <div>
                <b>
                  {stageName[op.stage]} · {op.line}{" "}
                  {data.machines[op.line].name}
                </b>
                <small>
                  {range(op)} · {op.end - op.start} min
                </small>
              </div>
            </div>
          ))}
        </section>
      )}
      <section>
        <h3>Order notes</h3>
        <p className="whitespace-pre-wrap break-words">
          {order.notes || "No notes"}
        </p>
      </section>
    </div>
  );
}
