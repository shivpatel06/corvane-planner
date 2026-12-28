import { History, RotateCcw } from "lucide-react";
import {
  Data,
  SavedPlan,
  Workspace,
  day,
  priority,
  reviewStatus,
  stamp,
  time,
} from "./model";

function inputs(data: Data) {
  const values = new Map<string, string>();
  for (const o of data.orders) {
    values.set(`#${o.id} quantity`, String(o.qty));
    values.set(`#${o.id} deadline`, o.due);
    values.set(`#${o.id} priority`, priority[o.priority]);
    values.set(`#${o.id} notes`, o.notes || "None");
    values.set(
      o.raw_stock + " available",
      o.ready ? stamp(o.ready) : "On site",
    );
  }
  for (const [line, m] of Object.entries(data.machines)) {
    values.set(line + " setup", m.setup + " min");
    for (const [format, rate] of Object.entries(m.rates))
      values.set(line + " " + format, rate + " parts/hr");
  }
  data.close.forEach((end, i) => values.set(day(i) + " close", time(end)));
  for (const o of data.outages)
    values.set(
      `${o.line} downtime · ${stamp(o.start)}`,
      `Until ${stamp(o.end)} (${o.reason})`,
    );
  for (const b of data.bans)
    values.set(b.line + " · " + b.alloy + " hold", "Until " + stamp(b.until));
  for (const s of data.staff)
    values.set(
      `Coating · ${stamp(s.start)}–${stamp(s.end)}`,
      s.limit + " booths",
    );
  for (const s of data.suggestions)
    values.set("Inbox · " + s.title, reviewStatus(s));
  return values;
}

function outcome(p: SavedPlan, id: number) {
  if (p.inputs.cancelled?.some((o) => o.id === id)) return "Cancelled";
  return p.metrics.unplaced.includes(id)
    ? "Unscheduled"
    : p.metrics.late.includes(id)
      ? "Late"
      : "On time";
}

function Comparison({
  before,
  after,
}: {
  before: SavedPlan;
  after: SavedPlan;
}) {
  const a = inputs(before.inputs),
    b = inputs(after.inputs);
  const changes = [...new Set([...a.keys(), ...b.keys()])].filter(
    (k) => a.get(k) !== b.get(k),
  );
  const orders = [
    ...after.inputs.orders,
    ...(after.inputs.cancelled ?? []),
  ].filter((o) => outcome(before, o.id) !== outcome(after, o.id));
  const metrics = [
    ["onTime", "On time"],
    ["parts", "Parts completed"],
    ["late", "Late"],
    ["unplaced", "Unscheduled"],
    ["overtime", "Overtime (machine-min)"],
    ["tardiness", "Tardiness (min)"],
    ["rush", "Rush on time"],
  ] as const;
  return (
    <div className="comparison">
      <div className="deltaGrid">
        {metrics.map(([key, label]) => {
          const total = (p: SavedPlan) => {
            const value = p.metrics[key];
            return typeof value === "number" ? value : value.length;
          };
          const from = total(before),
            to = total(after),
            delta = to - from;
          const better = ["onTime", "parts", "rush"].includes(key)
            ? delta > 0
            : delta < 0;
          return (
            <div key={key}>
              <small>{label}</small>
              <span>
                {from.toLocaleString()} → <b>{to.toLocaleString()}</b>
              </span>{" "}
              {delta !== 0 && (
                <strong className={better ? "gain" : "loss"}>
                  {delta > 0 && "+"}
                  {delta.toLocaleString()}
                </strong>
              )}
            </div>
          );
        })}
      </div>
      <div className="diffs">
        <details open={changes.length > 0 && changes.length <= 4}>
          <summary>
            {changes.length} input {changes.length === 1 ? "change" : "changes"}
          </summary>
          {changes.length === 0 && <p>Both plans use the same inputs.</p>}
          {changes.map((k) => (
            <p key={k}>
              <b>{k}</b> · {a.get(k) ?? "None"} → {b.get(k) ?? "None"}
            </p>
          ))}
        </details>
        <details open={orders.length > 0 && orders.length <= 4}>
          <summary>
            {orders.length} order status{" "}
            {orders.length === 1 ? "change" : "changes"}
          </summary>
          {orders.length === 0 && <p>All order statuses stayed the same.</p>}
          {orders.map((o) => (
            <p key={o.id}>
              <b>#{o.id}</b> · {outcome(before, o.id)} → {outcome(after, o.id)}
            </p>
          ))}
        </details>
      </div>
    </div>
  );
}

export function PlanHistory({
  data,
  plan,
  before,
  choose,
  compare,
  restore,
  busy,
}: {
  data: Workspace;
  plan: SavedPlan | null;
  before: SavedPlan | null;
  choose: (id: number) => void;
  compare: (id: number) => void;
  restore: () => void;
  busy: boolean;
}) {
  const current = data.stale ? null : data.base;
  const options = data.versions.map((v) => (
    <option key={v.id} value={v.id}>
      V{v.id} ·{" "}
      {new Date(v.created).toLocaleString("en-US", {
        month: "short",
        day: "numeric",
        hour: "numeric",
        minute: "2-digit",
      })}
      {v.id === current ? " · Current" : ""}
    </option>
  ));
  return (
    <fieldset className="panel history" disabled={busy}>
      <div className="row">
        <label>
          <History size={19} /> Plan history
          <select
            value={plan?.id ?? ""}
            onChange={(e) => choose(+e.target.value)}
          >
            {!plan && (
              <option value="" disabled>
                View saved plans ({options.length})
              </option>
            )}
            {options}
          </select>
        </label>
        {plan && options.length > 1 && (
          <label>
            Compare with
            <select
              value={before?.id ?? ""}
              onChange={(e) => compare(+e.target.value)}
            >
              <option value="">No comparison</option>
              {options.filter((o) => o.key !== String(plan.id))}
            </select>
          </label>
        )}
        {plan && plan.id !== current && (
          <button onClick={restore}>
            <RotateCcw /> Restore V{plan.id}
          </button>
        )}
        {plan && plan.id === current && (
          <b className="muted">Current plan · V{current}</b>
        )}
        {!plan && current && (
          <button onClick={() => choose(current)}>
            View current plan · V{current}
          </button>
        )}
      </div>
      {plan && plan.id !== current && (
        <p className="muted mt-3">
          Viewing saved V{plan.id}. Restore it to edit its inputs. Your weekly
          review is unchanged.
        </p>
      )}
      {plan && before && (
        <>
          <h3>
            Changes from V{before.id} to V{plan.id}
          </h3>
          <Comparison
            key={before.id + "-" + plan.id}
            before={before}
            after={plan}
          />
        </>
      )}
    </fieldset>
  );
}
