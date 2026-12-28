"use client";
import { useState, useEffect } from "react";
import {
  ArrowRight,
  CalendarDays,
  ChevronDown,
  SlidersHorizontal,
  LoaderCircle,
} from "lucide-react";
import {
  api,
  Suggestion,
  Workspace,
  Order,
  SavedPlan,
  Write,
  actionable,
} from "./model";
import { Orders, Machines, Inbox } from "./review";
import { Drawer } from "./drawer";
import { PlanHistory } from "./history";
import { Schedule } from "./schedule";

function GenerationStatus() {
  const [elapsed, setElapsed] = useState(0);
  useEffect(() => {
    const start = performance.now();
    const timer = window.setInterval(() => {
      setElapsed(Math.floor((performance.now() - start) / 1000));
    }, 1000);
    return () => window.clearInterval(timer);
  }, []);

  return (
    <div className="row mb-4 rounded-lg border border-blue-200 bg-blue-50 px-4 py-3">
      <div role="status">
        <b>Finding a schedule that gets the most orders ready on time</b>
        <p className="muted">
          {elapsed < 30
            ? "The planner searches for up to 30 seconds, then checks the schedule."
            : "Still waiting for the planner to return a result."}
        </p>
      </div>
      <span role="timer" className="tabular-nums">
        {elapsed}s elapsed
      </span>
    </div>
  );
}

export default function Page() {
  const [data, setData] = useState<Workspace>();
  const [plan, setPlan] = useState<SavedPlan | null>(null);
  const [before, setBefore] = useState<SavedPlan | null>(null);

  const [machines, tab] = useState(false);
  const [source, pickSource] = useState<number>();
  const [open, expand] = useState(true);
  const [error, fail] = useState("");
  const [busy, working] = useState("");
  const [view, drawer] = useState("");
  const [request, setRequest] = useState<Suggestion>();
  const [order, select] = useState<Order>();
  const load = async () => {
    const workspace: Workspace = await api("planning-data");
    setData(workspace);
    return workspace;
  };
  const showVersion = async (id: number, workspace: Workspace) => {
    const parent = workspace.versions.find((v) => v.id === id)?.parent;
    const [saved, previous] = await Promise.all([
      api("plans/" + id),
      parent ? api("plans/" + parent) : null,
    ]);
    setPlan(saved);
    setBefore(previous);
    window.scrollTo(0, 0);
  };
  const browse = async (id: number, comparison = false) => {
    if (!data || busy) return;
    working("Loading");
    fail("");
    try {
      if (comparison) setBefore(id ? await api("plans/" + id) : null);
      else await showVersion(id, data);
    } catch (e) {
      fail(String(e));
    } finally {
      working("");
    }
  };
  useEffect(() => {
    load().catch(() =>
      fail(
        "Cannot reach the planner. Check that FastAPI is running on port 8000.",
      ),
    );
  }, []);
  const close = () => {
    setRequest(undefined);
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
      const workspace = await load();
      if (!url.endsWith("/revisit")) pickSource(undefined);
      close();
      setPlan(null);
      setBefore(null);
      if (url === "reset" || url.endsWith("/restore")) {
        expand(true);
        tab(false);
        if (workspace.base) await showVersion(workspace.base, workspace);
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
      await showVersion(p.id, await load());
    } catch (e) {
      fail(String(e));
    } finally {
      working("");
    }
  };
  if (!data) return <main>{error || "Loading the order book…"}</main>;
  const schedule = plan;
  const displayed = plan?.inputs ?? data;
  const historical = plan && (data.stale || plan.id !== data.base);
  const unresolved = displayed.suggestions.filter(
    (s) => s.kind === "clarify" && s.status === "pending",
  );
  const pending = displayed.suggestions.filter(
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
            disabled={!!busy}
            onClick={() => {
              if (
                confirm(
                  "Reset current decisions and edits? Saved versions will remain in plan history.",
                )
              )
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
              {displayed.orders.length} open orders <span>·</span>{" "}
              {Object.keys(data.machines).length} production lines
            </p>
          </div>
          {schedule ? (
            <button
              className="primary"
              disabled={!!busy}
              onClick={() => setPlan(null)}
            >
              <SlidersHorizontal />
              {historical ? "Back to weekly review" : "Edit inputs & replan"}
            </button>
          ) : (
            <div className="flex gap-3 flex-wrap">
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
        {busy === "Generating" ? (
          <GenerationStatus />
        ) : (
          !plan &&
          data.stale && (
            <p className="alert">
              Inputs changed. Generate a new schedule to update the results.
            </p>
          )
        )}
        {data.versions.length > 0 && (
          <PlanHistory
            data={data}
            plan={plan}
            before={before}
            choose={(id) => browse(id)}
            compare={(id) => browse(id, true)}
            busy={!!busy}
            restore={() => {
              if (
                plan &&
                confirm(
                  "Restore V" +
                    plan.id +
                    " including its inputs and inbox decisions? This replaces current edits, including any unscheduled changes. All saved versions will remain.",
                )
              )
                write("plans/" + plan.id + "/restore");
            }}
          />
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
              key={schedule.id}
              data={displayed}
              plan={schedule}
              inspect={(o) => {
                if (busy) return;
                select(o);
                drawer("detail");
              }}
            />
          </>
        ) : (
          <fieldset disabled={!!busy}>
            <Inbox
              follow={(s, o) => {
                setRequest(s);
                select(o);
                drawer(o ? "order" : "hours");
              }}
              id={source}
              select={pickSource}
              data={data}
              open={open}
              toggle={() => expand(!open)}
              write={write}
            />
            {data.cancelled?.map((o) => (
              <div key={o.id} className="row panel pad mt-3">
                <span>
                  <b>
                    #{o.id} · {o.customer}
                  </b>{" "}
                  · Cancelled · {o.parts} parts excluded
                </span>
                <button onClick={() => write("orders/" + o.id + "/reopen")}>
                  Reopen order
                </button>
              </div>
            ))}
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
            request={request}
            route={request ? data.followUps[request.id] : undefined}
            key={view}
            data={displayed}
            plan={plan}
            view={view}
            order={order}
            close={close}
            edit={
              historical
                ? undefined
                : () => {
                    setPlan(null);
                    tab(false);
                    drawer("order");
                  }
            }
            write={write}
            busy={!!busy}
            error={error}
          />
        )}
      </main>
    </>
  );
}
