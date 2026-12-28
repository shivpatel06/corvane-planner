"use client";
import { useState, useEffect } from "react";
import {
  ArrowRight,
  CalendarDays,
  ChevronDown,
  SlidersHorizontal,
  LoaderCircle,
} from "lucide-react";
import { api, Data, Order, Plan, Write, actionable } from "./model";
import { Orders, Machines, Inbox } from "./review";
import { Drawer } from "./drawer";
import { Schedule } from "./schedule";

export default function Page() {
  const [data, setData] = useState<Data>();
  const [plan, setPlan] = useState<Plan | null>(null);
  const [results, showResults] = useState(false);
  const [stale, setStale] = useState(false);
  const [machines, tab] = useState(false);
  const [source, pickSource] = useState<number>();
  const [open, expand] = useState(true);
  const [error, fail] = useState("");
  const [busy, working] = useState("");
  const [view, drawer] = useState("");
  const [order, select] = useState<Order>();
  const load = () => api("planning-data").then(setData);
  useEffect(() => {
    load().catch(() =>
      fail(
        "Cannot reach the planner. Check that FastAPI is running on port 8000.",
      ),
    );
  }, []);
  const close = () => {
    drawer("");
    select(undefined);
    fail("");
  };
  const write: Write = async (url, body, method = "POST") => {
    if (busy) return;
    working("Saving");
    fail("");
    try {
      await api(url, body, method);
      await load();
      pickSource(undefined);
      close();
      showResults(false);
      if (url === "reset") {
        setPlan(null);
        setStale(false);
        expand(true);
        tab(false);
      } else if (plan) {
        setStale(true);
      }
    } catch (e) {
      fail(String(e));
    } finally {
      working("");
    }
  };
  const generate = async () => {
    working("Generating");
    fail("");
    try {
      const p = await api("schedule/generate", undefined, "POST");
      if (!p.operations) {
        fail(
          p.status === "infeasible"
            ? "No feasible schedule. Review mandatory deadlines and availability."
            : "Time limit reached without a plan. Try again or review mandatory deadlines.",
        );
        return;
      }
      setPlan(p);
      showResults(true);
      setStale(false);
      window.scrollTo(0, 0);
    } catch (e) {
      fail(String(e));
    } finally {
      working("");
    }
  };
  if (!data) return <main>{error || "Loading the order book…"}</main>;
  const schedule = results && plan;
  const unresolved = data.suggestions.filter(
    (s) => s.kind === "clarify" && s.status === "pending",
  );
  const pending = data.suggestions.filter(
    (s) => s.status === "pending" && actionable(s),
  );
  return (
    <>
      <header>
        <div className="brand">
          <i />
          <div>
            Corvane<small>Flight Finishing</small>
          </div>
        </div>
        <b>Production planner</b>
        <details className="ml-auto relative">
          <summary>
            <span className="avatar">TM</span>
            <span>Tessa Moreno</span>
            <ChevronDown />
          </summary>
          <button
            onClick={() => {
              if (confirm("Reset all local decisions and edits?"))
                write("reset");
            }}
            className="absolute right-0 top-full z-20 shadow-md"
          >
            Reset local plan
          </button>
        </details>
      </header>
      <main>
        <div className="row hero">
          <div>
            <h1>{schedule ? "Production schedule" : "Weekly review"}</h1>
            <p className="flex gap-3 items-center flex-wrap">
              <CalendarDays /> Jan 11 – 15, 2027 <span>·</span>{" "}
              {data.orders.length} open orders <span>·</span>{" "}
              {Object.keys(data.machines).length} production lines
            </p>
          </div>
          {schedule ? (
            <button className="primary" onClick={() => showResults(false)}>
              <SlidersHorizontal />
              Edit inputs & replan
            </button>
          ) : (
            <div className="flex gap-3 flex-wrap">
              {plan && !stale && (
                <button onClick={() => showResults(true)}>View schedule</button>
              )}
              <button disabled={!!busy} className="primary" onClick={generate}>
                {busy === "Generating" ? (
                  <>
                    <LoaderCircle className="animate-spin" />
                    Generating…
                  </>
                ) : (
                  <>
                    Generate schedule <ArrowRight />
                  </>
                )}
              </button>
            </div>
          )}
        </div>
        {error && !view && (
          <p role="alert" className="alert">
            {error}
          </p>
        )}
        {stale && (
          <p className="alert">
            Inputs changed. Generate a new schedule to update the results.
          </p>
        )}
        {schedule ? (
          <>
            {pending.length > 0 && (
              <p className="alert">
                Provisional plan · {pending.length} pending changes are
                excluded. Review them before releasing work to the floor.
              </p>
            )}
            {unresolved.length > 0 && (
              <p className="muted mb-3">
                Awaiting clarification ·{" "}
                {unresolved.map((s) => s.title).join(" · ")}. Original orders
                retained.
              </p>
            )}
            <Schedule
              data={data}
              plan={schedule}
              inspect={(o) => {
                select(o);
                drawer("detail");
              }}
            />
          </>
        ) : (
          <fieldset disabled={!!busy}>
            <Inbox
              id={source}
              select={pickSource}
              data={data}
              open={open}
              toggle={() => expand(!open)}
              write={write}
            />
            <nav>
              {[
                "Orders (" + data.orders.length + ")",
                "Machines & availability",
              ].map((label, i) => (
                <button
                  key={label}
                  className={machines === !!i ? "active" : ""}
                  onClick={() => {
                    tab(!!i);
                    expand(!i);
                  }}
                >
                  {label}
                </button>
              ))}
            </nav>
            {machines ? (
              <Machines
                data={data}
                edit={drawer}
                review={(id) => {
                  pickSource(id);
                  expand(true);
                  window.scrollTo(0, 0);
                }}
              />
            ) : (
              <Orders
                data={data}
                edit={(o) => {
                  select(o);
                  drawer("order");
                }}
              />
            )}
          </fieldset>
        )}
        {view && (
          <Drawer
            key={view}
            data={data}
            plan={plan}
            view={view}
            order={order}
            close={close}
            edit={() => {
              showResults(false);
              tab(false);
              drawer("order");
            }}
            write={write}
            busy={!!busy}
            error={error}
          />
        )}
      </main>
    </>
  );
}
