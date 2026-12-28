import { useEffect, useRef } from "react";
import { X, LockKeyhole, Info } from "lucide-react";
import {
  Data,
  FollowUp,
  Suggestion,
  date,
  quantity,
  Order,
  Plan,
  Write,
  priority,
  days,
  time,
  stamp,
  day,
} from "./model";
import { Detail } from "./schedule";

export function Drawer({
  data,
  request,
  route,
  plan,
  view,
  order,
  close,
  edit,
  write,
  busy,
  error,
}: {
  data: Data;
  request?: Suggestion;
  route?: FollowUp;
  plan: Plan | null;
  view: string;
  order?: Order;
  close: () => void;
  edit?: () => void;
  write: Write;
  busy: boolean;
  error: string;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const dialog = ref.current!;
    dialog.showModal();
    return () => dialog.close();
  }, []);
  const m = data.machines[view];
  const ban = data.bans.find((a) => a.line === view);
  const detail = view === "detail";
  const query = request ? "?sid=" + request.id : "";
  const verifying = route?.action === "verify";
  const title = verifying
    ? "Review order #" + order?.id
    : detail
      ? "Order #" + order?.id
      : order
        ? "Edit order #" + order.id
        : m
          ? m.line + " " + m.name
          : view === "hours"
            ? "Shop hours"
            : "Manage downtime";
  const submit = (f: FormData) => {
    const num = (key: string) => Number(f.get(key));
    if (order)
      return write(
        "orders/" + order.id + query,
        { ...Object.fromEntries(f), qty: num("qty") },
        "PATCH",
      );
    if (m)
      return write(
        "machines/" + view,
        {
          setup: num("setup"),
          rates: Object.fromEntries(
            Object.keys(m.rates).map((k) => [k, num(k)]),
          ),
        },
        "PATCH",
      );
    if (view === "hours")
      return write(
        "hours" + query,
        { close: days.map((x) => num(x)) },
        "PATCH",
      );
    const minute = (k: string) => {
      const [h, t] = String(f.get(k)).split(":").map(Number);
      return num("day") * 1440 + h * 60 + t;
    };
    return write("downtime", {
      line: f.get("line"),
      start: minute("start"),
      end: minute("end"),
      reason: f.get("reason"),
    });
  };
  return (
    <dialog
      ref={ref}
      onCancel={(e) => {
        e.preventDefault();
        if (!busy) close();
      }}
      onClick={(e) => {
        if (e.target === e.currentTarget && !busy) close();
      }}
    >
      <form
        onSubmit={(e) => {
          e.preventDefault();
          if (!detail && !verifying) submit(new FormData(e.currentTarget));
        }}
      >
        <div className="row pad">
          <h2>{title}</h2>
          <button
            type="button"
            className="icon"
            onClick={close}
            disabled={busy}
            aria-label="Close drawer"
          >
            <X />
          </button>
        </div>
        <div className="drawerBody">
          {request && (
            <section className="alert">
              <b>{request.title}</b>
              <p>{request.summary}</p>
              {route && "due" in route && order && (
                <p className="mt-2">
                  Current due date · {date(order.due)}
                  <br />
                  Requested · {date(route.due)}. Save to update this plan.
                </p>
              )}
              {route?.action === "hours" && (
                <p className="mt-2">
                  Saving sets a firm closing time for all lines. Compare the new
                  schedule before committing to an early finish.
                </p>
              )}
            </section>
          )}
          {verifying && order ? (
            <>
              <h3>{order.customer}</h3>
              <p>
                {order.name} · {quantity(order)}
              </p>
              <p>
                Due {date(order.due)} · {priority[order.priority]}
              </p>
              <p className="mt-4">
                Keep this order open unless the customer has confirmed
                cancellation. Cancelling excludes its {order.parts} parts from
                the next schedule.
              </p>
            </>
          ) : detail && plan && order ? (
            <Detail data={data} plan={plan} order={order} />
          ) : order ? (
            <>
              <h3>{order.customer}</h3>
              <p>
                {order.name} · {order.product_code}
              </p>
              <div className="grid grid-cols-2 gap-4">
                <label>
                  Quantity ({order.unit}s)
                  <input
                    required
                    name="qty"
                    type="number"
                    min="1"
                    max="1000000"
                    defaultValue={order.qty}
                  />
                </label>
                <label>
                  Priority
                  <select name="priority" defaultValue={order.priority}>
                    {Object.entries(priority).map(([k, v]) => (
                      <option key={k} value={k}>
                        {v}
                      </option>
                    ))}
                  </select>
                </label>
              </div>
              <label>
                Due date
                <input
                  name="due"
                  type="date"
                  required
                  defaultValue={route && "due" in route ? route.due : order.due}
                />
              </label>
              <label>
                Order notes
                <textarea
                  name="notes"
                  rows={3}
                  maxLength={2000}
                  defaultValue={order.notes}
                />
              </label>
              <section className="requirements">
                <h3>
                  <LockKeyhole />
                  Product requirements
                </h3>
                {Object.entries({
                  Material: order.raw_stock,
                  Process: order.format,
                  "Max wait after prep": order.hold_hours
                    ? order.hold_hours + " hours"
                    : "No specified limit",
                  Drying: order.dry_hours + " hours",
                }).map(([k, v]) => (
                  <div className="row" key={k}>
                    <span>{k}</span>
                    <b>{v}</b>
                  </div>
                ))}
              </section>
            </>
          ) : m ? (
            <>
              <h3>Planning rates</h3>
              <p>Parts per hour · {m.stage}</p>
              {Object.entries(m.rates).map(([k, v]) => (
                <label key={k}>
                  {k} · official {m.official[k]} / hr
                  <input
                    required
                    name={k}
                    type="number"
                    step="any"
                    min="0.001"
                    defaultValue={v}
                  />
                </label>
              ))}
              {m.stage === "coat" && (
                <label>
                  Setup minutes
                  <input
                    required
                    name="setup"
                    type="number"
                    min={0}
                    max={960}
                    defaultValue={m.setup}
                  />
                </label>
              )}
              {m.stage !== "inspect" && (
                <p className="mt-5">
                  Starting state ·{" "}
                  {m.initial
                    ? m.initial.alloy +
                      " / " +
                      m.initial.chemistry +
                      (m.initial.uncertain ? " (uncertain)" : "")
                    : "Clean or unknown"}
                </p>
              )}
              {ban && (
                <section className="requirements">
                  <h3>Quality hold · {ban.alloy}</h3>
                  <p>
                    {ban.until === 7080
                      ? "No clearance recorded."
                      : "Clear from " + stamp(ban.until)}
                  </p>
                  <label>
                    Confirmed clearance day
                    <select id="clearDay" defaultValue="3">
                      {days.map((x, i) => (
                        <option value={i} key={x}>
                          {day(i)}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label>
                    Confirmed time
                    <input type="time" id="clearTime" defaultValue="12:00" />
                  </label>
                  <button
                    type="button"
                    onClick={() => {
                      const i = Number(
                        (
                          document.querySelector(
                            "#clearDay",
                          ) as HTMLSelectElement
                        ).value,
                      );
                      const t =
                        (
                          document.querySelector(
                            "#clearTime",
                          ) as HTMLInputElement
                        ).valueAsNumber / 60000;
                      if (
                        Number.isFinite(t) &&
                        confirm(
                          "Has Quality signed off for " +
                            stamp(i * 1440 + t) +
                            "?",
                        )
                      )
                        write("clear/" + view + "/" + (i * 1440 + t));
                    }}
                  >
                    Record quality sign-off
                  </button>
                </section>
              )}
            </>
          ) : view === "hours" ? (
            <>
              <p>
                All lines open at 06:00. Choose the latest permitted finish.
              </p>
              {days.map((x, i) => (
                <label key={x}>
                  {day(i)}
                  <select
                    name={x}
                    defaultValue={
                      route?.action === "hours" && route.day === i
                        ? route.close
                        : data.close[i]
                    }
                  >
                    {i === 4 && (
                      <option value="1080">18:00 · Early finish</option>
                    )}
                    <option value="1200">20:00 · No overtime</option>
                    <option value="1320">22:00 · Overtime allowed</option>
                  </select>
                </label>
              ))}
            </>
          ) : (
            <>
              {data.outages.map((a) => (
                <div className="row mb-3" key={a.line + a.start}>
                  <div>
                    <b>
                      {a.line} · {a.reason}
                    </b>
                    <small>
                      {stamp(a.start)}–{time(a.end)}
                    </small>
                  </div>
                  <button
                    type="button"
                    onClick={() =>
                      confirm("Remove this downtime from the local plan?") &&
                      write("downtime", a, "DELETE")
                    }
                  >
                    Remove
                  </button>
                </div>
              ))}
              <h3>Add downtime</h3>
              <label>
                Line
                <select name="line">
                  {Object.values(data.machines).map((m) => (
                    <option key={m.line} value={m.line}>
                      {m.line} {m.name}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Day
                <select name="day">
                  {days.map((x, i) => (
                    <option key={x} value={i}>
                      {day(i)}
                    </option>
                  ))}
                </select>
              </label>
              <div className="grid grid-cols-2 gap-4">
                {["start", "end"].map((x, i) => (
                  <label key={x}>
                    {x}
                    <input
                      type="time"
                      required
                      name={x}
                      defaultValue={i ? "14:00" : "06:00"}
                    />
                  </label>
                ))}
              </div>
              <label>
                Reason
                <input required name="reason" maxLength={150} />
              </label>
            </>
          )}
          {!detail && (
            <p className="muted flex gap-2 mt-6">
              <Info />
              Regenerate the schedule to see the impact of your changes.
            </p>
          )}
        </div>
        {error && (
          <p className="alert" role="alert">
            {error}
          </p>
        )}
        <footer>
          <button type="button" onClick={close} disabled={busy}>
            {verifying ? "Keep open" : detail ? "Close" : "Cancel"}
          </button>
          {verifying && order && request ? (
            <button
              type="button"
              className="cancelOrder"
              disabled={busy}
              onClick={() => {
                if (
                  confirm(
                    "Has " +
                      order.customer +
                      " confirmed cancellation of #" +
                      order.id +
                      "? This removes it from active demand until reopened.",
                  )
                )
                  write(
                    "orders/" + order.id + "/cancel" + query + "&confirmed=yes",
                  );
              }}
            >
              Confirm cancellation
            </button>
          ) : detail ? (
            edit && (
              <button type="button" className="primary" onClick={edit}>
                Edit in weekly review
              </button>
            )
          ) : (
            <button disabled={busy} className="primary">
              {view === "downtime" ? "Add downtime" : "Save changes"}
            </button>
          )}
        </footer>
      </form>
    </dialog>
  );
}
