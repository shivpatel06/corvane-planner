export type Order = {
  id: number;
  customer: string;
  name: string;
  product_code: string;
  qty: number;
  unit: string;
  parts: number;
  due: string;
  priority: string;
  notes: string;
  raw_stock: string;
  format: string;
  alloy: string;
  hold_hours: number | null;
  dry_hours: number;
  ready: number;
};
export type Machine = {
  line: string;
  name: string;
  stage: string;
  rates: Record<string, number>;
  official: Record<string, number>;
  setup: number;
  initial: { alloy: string; chemistry: string; uncertain?: boolean } | null;
};
export type Suggestion = {
  id: number;
  kind: string;
  title: string;
  summary: string;
  old: string;
  new: string;
  target: string;
  status: string;
  error: string | null;
  messages: {
    id: number;
    channel: string;
    sender: string;
    received: string;
    body: string;
  }[];
};
export type Block = {
  line: string;
  start: number;
  end: number;
  reason: string;
};
export type Data = {
  cancelled?: Order[];
  orders: Order[];
  machines: Record<string, Machine>;
  total: number;
  outages: Block[];
  suggestions: Suggestion[];
  close: number[];
  staff: { start: number; end: number; limit: number }[];
  bans: { line: string; alloy: string; until: number }[];
};
export type Op = {
  id: number;
  stage: string;
  start: number;
  end: number;
  line: string;
};
export type Plan = {
  status: string;
  proved: string[];
  operations: Op[];
  metrics: {
    onTime: number;
    rate: number;
    parts: number;
    completed: number;
    late: number[];
    unplaced: number[];
    tardiness: number;
    rush: number;
    overtime: number;
  };
};
export type Write = (
  url: string,
  body?: unknown,
  method?: string,
) => Promise<void>;
export const days = ["Mon", "Tue", "Wed", "Thu", "Fri"];
export const day = (n: number) => days[n] + " " + (11 + n);
export const time = (n: number) =>
  [Math.floor(n / 60) % 24, n % 60]
    .map((x) => String(x).padStart(2, "0"))
    .join(":");
export const stamp = (n: number) => day(Math.floor(n / 1440)) + " · " + time(n);
export const date = (s: string) =>
  new Date(s + "T00:00:00").toLocaleDateString("en-US", {
    weekday: "short",
    month: "short",
    day: "numeric",
  });
export const priority: Record<string, string> = {
  NORMAL: "Normal",
  RUSH: "Rush",
  MUST: "Must meet deadline",
};
export const stageName: Record<string, string> = {
  prep: "Prep",
  coat: "Coating",
  inspect: "Inspection",
  setup: "Setup",
  clean: "Cleaning",
};
export const actionable = (s: Suggestion) =>
  !["info", "request", "clarify"].includes(s.kind);
export const quantity = (o: Order) =>
  o.qty + " " + o.unit + (o.qty === 1 ? "" : "s");
export const api = async (path: string, body?: unknown, method = "GET") => {
  const res = await fetch(
    (process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000") +
      "/api/" +
      path,
    {
      method,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    },
  );
  const data = await res.json();
  if (!res.ok)
    throw Error(
      typeof data.detail === "string"
        ? data.detail
        : "Check the values and try again.",
    );
  return data;
};

export type Version = { id: number; created: string; parent: number | null };
export type FollowUp =
  | { action: "edit" | "select"; orders: number[]; due: string }
  | { action: "verify"; orders: number[] }
  | { action: "hours"; day: number; close: number };
export type Workspace = Data & {
  followUps: Record<number, FollowUp>;
  versions: Version[];
  base: number | null;
  stale: boolean;
};
export type SavedPlan = Plan & { id: number; inputs: Data };

// Preserve stored versions while displaying legacy dismissals accurately.
export const reviewStatus = (s: Suggestion) =>
  !actionable(s) && s.status === "rejected" ? "dismissed" : s.status;
