import { ReactNode } from "react";
import { AlertTriangle, ArrowDownRight, ArrowUpRight, Clock, Inbox, Loader2, RefreshCw } from "lucide-react";
import { ApiProblem, Query } from "../api/client";

/** A panel with a title; every chart and table sits in one. */
export function Card({ title, subtitle, right, children, className = "" }: { title?: string; subtitle?: string; right?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={`rounded-xl border border-line bg-panel p-4 ${className}`}>
      {(title || right) && (
        <header className="mb-3 flex flex-wrap items-start justify-between gap-2">
          <div>
            {title && <h3 className="text-[15px] font-semibold">{title}</h3>}
            {subtitle && <p className="mt-0.5 text-xs text-mute">{subtitle}</p>}
          </div>
          {right}
        </header>
      )}
      {children}
    </section>
  );
}

export function PageHeader({ title, description, right }: { title: string; description?: string; right?: ReactNode }) {
  return (
    <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">{title}</h1>
        {description && <p className="mt-1 max-w-3xl text-sm text-mute">{description}</p>}
      </div>
      {right}
    </div>
  );
}

/** KPI card. trend: percent change; goodWhen says whether going down is good (prices) or up is good. */
export function Kpi({ label, value, sub, trend, lowerIsBetter = true, tag }: { label: string; value: string; sub?: string; trend?: number | null; lowerIsBetter?: boolean; tag?: string }) {
  const up = (trend ?? 0) > 0;
  const good = trend == null ? true : lowerIsBetter ? !up : up;
  return (
    <div className="rounded-xl border border-line bg-panel p-4">
      <div className="flex items-center justify-between text-xs text-mute">
        <span>{label}</span>
        {tag && <span className="rounded bg-panel2 px-1.5 py-0.5 text-[10px] font-semibold text-actual">{tag}</span>}
      </div>
      <div className="mt-1.5 text-2xl font-bold">{value}</div>
      <div className="mt-1 flex items-center gap-1.5 text-xs text-mute">
        {trend != null && Math.abs(trend) >= 0.05 && (
          <span className={`inline-flex items-center gap-0.5 font-semibold ${good ? "text-good" : "text-bad"}`}>
            {up ? <ArrowUpRight size={14} /> : <ArrowDownRight size={14} />}{Math.abs(trend).toFixed(1)}%
          </span>
        )}
        {sub && <span>{sub}</span>}
      </div>
    </div>
  );
}

export function Banner({ kind = "info", children }: { kind?: "info" | "warn" | "pending"; children: ReactNode }) {
  const style = { info: "border-forecast/40 bg-forecast/10", warn: "border-actual/50 bg-actual/10", pending: "border-violet/40 bg-violet/10" }[kind];
  return <div className={`mb-4 rounded-lg border px-4 py-3 text-sm ${style}`}>{children}</div>;
}

/** Shows loading, error, 'pending integration' and empty states; otherwise renders the data. */
export function Async<T>({ q, children, height = 220, empty }: { q: Query<T>; children: (data: T) => ReactNode; height?: number; empty?: (d: T) => boolean }) {
  if (q.error) return <Problem error={q.error} onRetry={q.reload} height={height} />;
  if (!q.data) return <Loading height={height} />;
  if (empty?.(q.data)) return <Empty height={height} text="No data for these filters." />;
  return <div className={q.loading ? "opacity-60 transition-opacity" : ""}>{children(q.data)}</div>;
}

export const Loading = ({ height = 220 }: { height?: number }) => (
  <div className="flex items-center justify-center gap-2 text-sm text-mute" style={{ height }}><Loader2 className="animate-spin" size={18} />Loading…</div>
);

export const Empty = ({ text, height = 160 }: { text: string; height?: number }) => (
  <div className="flex flex-col items-center justify-center gap-2 text-sm text-mute" style={{ height }}><Inbox size={22} />{text}</div>
);

export function Problem({ error, onRetry, height = 160 }: { error: ApiProblem; onRetry?: () => void; height?: number }) {
  if (error.pending) {
    return (
      <div className="flex flex-col items-center justify-center gap-2 rounded-lg border border-dashed border-violet/50 bg-violet/5 p-4 text-center text-sm" style={{ minHeight: height }}>
        <Clock size={22} className="text-violet" />
        <b className="text-violet">Pending integration</b>
        <span className="max-w-xl text-mute">{error.message}</span>
      </div>
    );
  }
  return (
    <div className="flex flex-col items-center justify-center gap-2 rounded-lg border border-bad/40 bg-bad/5 p-4 text-center text-sm" style={{ minHeight: height }}>
      <AlertTriangle size={22} className="text-bad" />
      <b>{error.message}</b>
      {error.hint && <span className="max-w-xl text-mute">{error.hint}</span>}
      {onRetry && <button onClick={onRetry} className="mt-1 inline-flex items-center gap-1 rounded-md border border-line px-3 py-1 text-xs hover:bg-panel2"><RefreshCw size={12} />Try again</button>}
    </div>
  );
}

export function Table({ columns, rows, empty = "No rows.", rowClass }: { rowClass?: (row: any) => string; columns: { key: string; label: string; align?: "right"; render?: (row: any) => ReactNode }[]; rows: any[]; empty?: string }) {
  if (!rows.length) return <Empty text={empty} />;
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className="border-b border-line text-left text-xs text-mute">
            {columns.map((c) => <th key={c.key} className={`whitespace-nowrap px-3 py-2 font-medium ${c.align === "right" ? "text-right" : ""}`}>{c.label}</th>)}
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i} className={`border-b border-line/60 hover:bg-panel2/60 ${rowClass?.(r) ?? ""}`}>
              {columns.map((c) => <td key={c.key} className={`whitespace-nowrap px-3 py-2 ${c.align === "right" ? "text-right" : ""}`}>{c.render ? c.render(r) : r[c.key]}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export const Badge = ({ children, tone = "neutral" }: { children: ReactNode; tone?: "good" | "bad" | "warn" | "neutral" | "info" }) => {
  const t = { good: "bg-good/15 text-good", bad: "bg-bad/15 text-bad", warn: "bg-actual/15 text-actual", neutral: "bg-panel2 text-mute", info: "bg-forecast/15 text-forecast" }[tone];
  return <span className={`inline-block whitespace-nowrap rounded-full px-2 py-0.5 text-xs font-semibold ${t}`}>{children}</span>;
};
