import { useState, useEffect, useRef } from "react";
import {
  ChevronDown,
  Inbox as Mail,
  Package,
  Truck,
  Wrench,
  Clock3,
  Ban,
  ArrowRight,
  Pencil,
  Check,
  Plus,
  Filter,
} from "lucide-react";
import {
  Data,
  Workspace,
  Order,
  Suggestion,
  Write,
  actionable,
  reviewStatus,
  date,
  priority,
  quantity,
  stamp,
  day,
  days,
  time,
} from "./model";

function values(s: Suggestion) {
  switch (s.kind) {
    case "quantity":
      return [s.old + " parts", s.new + " parts"];
    case "stock":
      return [s.old, s.new].map(
        (v) => date(v.slice(0, 10)) + " · " + v.slice(11),
      );
    case "outage":
      return [
        s.old,
        date(s.new.slice(0, 10)) +
          " · " +
          s.new.slice(11, 16) +
          "–" +
          s.new.slice(-5),
      ];
    case "hours":
      return [time(+s.old), time(+s.new)];
    case "staff":
      return [s.old + " lines", s.new + " lines"];
    case "ban":
      return ["Steel allowed", "No steel until sign-off"];
    default:
      return [s.old, s.new];
  }
}
export function Inbox({
  data,
  write,
  open,
  toggle,
  id,
  select,
  follow,
}: {
  follow: (s: Suggestion, order?: Order) => void;
  data: Workspace;
  write: Write;
  open: boolean;
  toggle: () => void;
  id?: number;
  select: (id?: number) => void;
}) {
  const list = useRef<HTMLDivElement>(null);
  const [choosing, choose] = useState<number>();
  const items = data.suggestions;
  const pending = items.filter((s) => s.status === "pending" && actionable(s));
  const s =
    items.find((x) => x.id === id) ??
    pending[0] ??
    items.find((x) => x.status === "pending") ??
    items[0];
  const order = data.orders.find((o) => String(o.id) === s.target);
  useEffect(() => {
    const box = list.current;
    const button = box?.querySelector<HTMLButtonElement>(".selected");
    if (box && button) box.scrollTop = Math.max(0, button.offsetTop - 80);
  }, [s.id, open]);
  const route = data.followUps[s.id];
  const followCount = items.filter(
    (x) => x.status === "pending" && data.followUps[x.id],
  ).length;
  const active = s.status === "pending";
  return (
    <section className="panel">
      <button className="inboxTitle" aria-expanded={open} onClick={toggle}>
        <Mail size={29} />
        <div>
          <h2>
            Inbox changes{" "}
            <span className="tag amber">
              {pending.length
                ? pending.length + " pending review"
                : "No pending changes"}
            </span>
            {followCount > 0 && (
              <span className="tag NORMAL ml-2">
                {followCount} for follow-up
              </span>
            )}
          </h2>
          <p>Only approved changes update the plan.</p>
        </div>
        <ChevronDown className={"ml-auto " + (open ? "rotate-180" : "")} />
      </button>
      {open && (
        <div className="inboxGrid">
          <div className="list relative" ref={list}>
            {items.map((item) => {
              const Icon =
                item.kind === "quantity"
                  ? Package
                  : item.kind === "stock"
                    ? Truck
                    : item.kind === "outage"
                      ? Wrench
                      : Clock3;
              return (
                <button
                  key={item.id}
                  className={s.id === item.id ? "selected" : ""}
                  onClick={() => {
                    choose(undefined);
                    select(item.id);
                  }}
                >
                  <Icon />
                  <span>
                    <strong>{item.title}</strong>
                    <small>
                      {item.status !== "pending"
                        ? reviewStatus(item)
                        : item.messages.at(-1)?.sender}
                    </small>
                  </span>
                </button>
              );
            })}
          </div>
          <article key={s.id}>
            <h3>{order ? "#" + order.id + "  " + order.customer : s.title}</h3>
            {order && <p>{order.name}</p>}
            <div className="values">
              {values(s).map((v, i) => (
                <div key={i}>
                  {i === 1 && <ArrowRight />}
                  <small>
                    {i ? "Proposed" : "Original"}{" "}
                    {s.kind === "quantity" ? "quantity" : ""}
                  </small>
                  <b>{v}</b>
                </div>
              ))}
            </div>
            <p>{s.summary}</p>
            {s.error && (
              <p className="alert">{s.error}. Review the current inputs.</p>
            )}
            <details>
              <summary>
                View source{" "}
                {s.messages.length > 1 ? "messages" : s.messages[0].channel} ↗
              </summary>
              {s.messages.map((msg) => (
                <blockquote key={msg.id}>
                  <b>
                    #{msg.id} · {msg.sender} · {msg.received}
                  </b>
                  <p className="whitespace-pre-line">{msg.body}</p>
                </blockquote>
              ))}
            </details>
            <div className={"actions" + (route ? " followActions" : "")}>
              {active ? (
                <>
                  {actionable(s) ? (
                    <>
                      <button
                        onClick={() =>
                          write("suggestions/" + s.id + "/rejected")
                        }
                      >
                        Reject
                      </button>
                      <button
                        disabled={!!s.error}
                        className="primary"
                        onClick={() =>
                          write("suggestions/" + s.id + "/approved")
                        }
                      >
                        Approve change
                      </button>
                    </>
                  ) : s.kind === "info" ? (
                    <button
                      onClick={() => write("suggestions/" + s.id + "/reviewed")}
                    >
                      Mark as reviewed
                    </button>
                  ) : (
                    <>
                      <button
                        onClick={() =>
                          write("suggestions/" + s.id + "/dismissed")
                        }
                      >
                        Dismiss
                      </button>
                      {route?.action === "select" ? (
                        <button
                          className="primary"
                          aria-expanded={choosing === s.id}
                          onClick={() =>
                            choose(choosing === s.id ? undefined : s.id)
                          }
                        >
                          Select order
                        </button>
                      ) : route?.action === "hours" ? (
                        <button className="primary" onClick={() => follow(s)}>
                          Edit shop hours
                        </button>
                      ) : (
                        order && (
                          <button
                            className="primary"
                            onClick={() => follow(s, order)}
                          >
                            {route?.action === "verify"
                              ? "Review order"
                              : "Edit order"}
                          </button>
                        )
                      )}
                    </>
                  )}
                </>
              ) : (
                <>
                  <b className="capitalize">{reviewStatus(s)}</b>
                  {reviewStatus(s) === "dismissed" && (
                    <button
                      onClick={() => write("suggestions/" + s.id + "/revisit")}
                    >
                      Revisit
                    </button>
                  )}
                </>
              )}
            </div>
            {active && route?.action === "select" && choosing === s.id && (
              <div className="mt-4">
                <p className="muted">
                  Confirm the part with Larkmoor before choosing an order.
                </p>
                {data.orders
                  .filter((o) => route.orders.includes(o.id))
                  .map((o) => (
                    <button
                      key={o.id}
                      className="mt-2 w-full flex-wrap"
                      onClick={() => follow(s, o)}
                    >
                      #{o.id} · {o.name} · Due {date(o.due)}
                    </button>
                  ))}
              </div>
            )}
          </article>
        </div>
      )}
    </section>
  );
}

export function Orders({
  data,
  edit,
}: {
  data: Data;
  edit: (o: Order) => void;
}) {
  const [filter, set] = useState("");
  return (
    <>
      <div className="row mb-3">
        <b>{data.total.toLocaleString()} parts</b>
        <label className="inlineFilter">
          <Filter size={16} />
          <input
            placeholder="Filter orders"
            value={filter}
            onChange={(e) => set(e.target.value)}
          />
        </label>
      </div>
      <div className="panel scroll">
        <table>
          <thead>
            <tr>
              {[
                "Order",
                "Customer",
                "Product",
                "Quantity",
                "Material ready",
                "Due",
                "Priority",
                "",
              ].map((h) => (
                <th key={h}>{h}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {data.orders
              .filter((o) =>
                [o.id, o.name, o.priority, o.customer, o.raw_stock]
                  .join(" ")
                  .toLowerCase()
                  .includes(filter.toLowerCase()),
              )
              .map((o) => (
                <tr key={o.id}>
                  <td>
                    <b>#{o.id}</b>
                  </td>
                  <td>{o.customer}</td>
                  <td>{o.name}</td>
                  <td>
                    {data.suggestions.some(
                      (s) =>
                        s.kind === "quantity" &&
                        s.status === "pending" &&
                        +s.target === o.id,
                    ) && <span className="dot" />}
                    {quantity(o)}
                    {o.unit === "kit" && <small>{o.parts} parts</small>}
                  </td>
                  <td title={o.raw_stock}>
                    {o.ready ? stamp(o.ready) : "On site"}
                  </td>
                  <td>{date(o.due)}</td>
                  <td>
                    <span className={"tag " + o.priority}>
                      {priority[o.priority]}
                    </span>
                  </td>
                  <td>
                    <button
                      className="icon"
                      aria-label={"Edit " + o.id}
                      onClick={() => edit(o)}
                    >
                      <Pencil />
                    </button>
                  </td>
                </tr>
              ))}
          </tbody>
        </table>
      </div>
    </>
  );
}

export function Machines({
  data,
  edit,
  review,
}: {
  data: Data;
  edit: (key: string) => void;
  review: (id?: number) => void;
}) {
  const pending = data.suggestions.filter(
    (s) => s.status === "pending" && !s.error,
  );
  return (
    <>
      <section className="panel scroll">
        <div className="row pad">
          <h2>Line availability</h2>
          <ul className="availabilityLegend" aria-label="Availability key">
            <li>
              <Check className="check" aria-hidden="true" />
              Available
            </li>
            <li>
              <span className="outage" aria-hidden="true" />
              Downtime
            </li>
            <li>
              <Clock3 className="amber" aria-hidden="true" />
              Pending review
            </li>
            <li>
              <Ban className="MUST" aria-hidden="true" />
              Material restriction
            </li>
          </ul>
          <button onClick={() => edit("downtime")}>
            <Plus />
            Add downtime
          </button>
        </div>
        <table className="availability">
          <thead>
            <tr>
              <th>Machine</th>
              {days.map((x, i) => (
                <th key={x}>{day(i)}</th>
              ))}
              <th />
            </tr>
          </thead>
          <tbody>
            {Object.values(data.machines).map((m) => (
              <tr key={m.line}>
                <td>
                  <b className={"tag " + m.stage}>{m.line}</b> <b>{m.name}</b>
                </td>
                {days.map((x, i) => {
                  const stops = data.outages.filter(
                    (a) =>
                      a.line === m.line &&
                      a.start < (i + 1) * 1440 &&
                      a.end > i * 1440,
                  );
                  const ban = data.bans.find(
                    (a) => a.line === m.line && a.until > i * 1440 + 360,
                  );
                  const proposed = pending.filter(
                    (s) =>
                      s.target === m.line &&
                      (s.kind === "ban" ||
                        (s.kind === "outage" &&
                          Number(s.new.slice(8, 10)) === 11 + i)),
                  );
                  return (
                    <td key={x}>
                      {stops.map((a) => (
                        <div
                          key={a.start}
                          className="outage tag"
                          title={a.reason}
                        >
                          {time(a.start)}–{time(a.end)}
                        </div>
                      ))}
                      {ban && (
                        <div className="tag MUST">
                          No {ban.alloy}
                          {ban.until < (i + 1) * 1440
                            ? " until " + time(ban.until)
                            : ""}
                        </div>
                      )}
                      {proposed.map((s) => (
                        <button
                          className="tag amber"
                          key={s.id}
                          onClick={() => review(s.id)}
                        >
                          {s.kind === "ban"
                            ? "Steel hold"
                            : s.new.slice(11, 16) + "–" + s.new.slice(-5)}
                        </button>
                      ))}
                      {!stops.length && !ban && !proposed.length && (
                        <Check className="check" />
                      )}
                    </td>
                  );
                })}
                <td>
                  <button
                    className="icon"
                    aria-label={"Edit " + m.line}
                    onClick={() => edit(m.line)}
                  >
                    <Pencil />
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
      <section className="panel row pad mt-5">
        <div>
          <h3>Shop hours & staffing</h3>
          <button className="mt-3" onClick={() => edit("hours")}>
            Edit hours
          </button>
        </div>
        <div>
          {data.close[4] === 1080
            ? "Mon–Thu · 06:00–20:00"
            : "Mon–Fri · 06:00–20:00"}
          {data.close[4] === 1080 && <small>Fri · 06:00–18:00</small>}
          <small>
            Overtime to 22:00 ·{" "}
            {days.filter((_, i) => data.close[i] > 1200).join(", ") || "None"}
          </small>
        </div>
        <div>
          {data.staff.map((a) => (
            <p key={a.start}>
              {stamp(a.start)}–{time(a.end)} · Max {a.limit} coating lines
            </p>
          ))}
          {pending
            .filter((s) => ["hours", "staff"].includes(s.kind))
            .map((s) => (
              <p className="text-amber-800" key={s.id}>
                {s.title} · Pending
              </p>
            ))}
          <button
            className="link"
            onClick={() =>
              review(
                pending.find((x) => ["hours", "staff"].includes(x.kind))?.id,
              )
            }
          >
            Review changes ↗
          </button>
        </div>
      </section>
    </>
  );
}
