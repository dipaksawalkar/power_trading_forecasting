import { useState } from "react";
import { NavLink, Outlet } from "react-router-dom";
import { Activity, BarChart3, CloudSun, Database, FlaskConical, Gauge, LineChart, Menu, Settings, Wallet, X, Zap } from "lucide-react";
import { useApi } from "../api/client";

const NAV = [
  { to: "/", label: "Overview", icon: Gauge },
  { to: "/forecast", label: "Price Forecasting", icon: LineChart },
  { to: "/market", label: "Market Analytics", icon: BarChart3 },
  { to: "/weather", label: "Weather Analytics", icon: CloudSun },
  { to: "/model", label: "Model Performance", icon: Activity },
  { to: "/trading", label: "Trading Strategy", icon: Wallet },
  { to: "/mlflow", label: "MLflow Experiments", icon: FlaskConical },
  { to: "/data", label: "Data Management", icon: Database },
  { to: "/settings", label: "Settings", icon: Settings },
];

export default function Layout() {
  const [open, setOpen] = useState(false);
  const health = useApi<{ status: string; checks: Record<string, { ok: boolean; last_price_day?: string }> }>("/api/health");
  const ok = health.data?.status === "ok";
  const dot = health.error ? "bg-bad" : health.data ? (ok ? "bg-good" : "bg-actual") : "bg-dim";
  const label = health.error ? "API offline" : health.data ? (ok ? "All systems ready" : "Some checks failing") : "Checking…";

  return (
    <div className="flex min-h-full">
      <button className="fixed left-3 top-3 z-40 rounded-md border border-line bg-panel p-2 lg:hidden no-print" onClick={() => setOpen(!open)} aria-label="Menu">{open ? <X size={18} /> : <Menu size={18} />}</button>
      <aside className={`fixed inset-y-0 left-0 z-30 flex w-64 flex-col border-r border-line bg-[#0B1424] transition-transform lg:translate-x-0 ${open ? "translate-x-0" : "-translate-x-full"}`}>
        <div className="flex items-center gap-2.5 px-5 py-5">
          <div className="grid h-9 w-9 place-items-center rounded-lg bg-forecast/15 text-forecast"><Zap size={20} /></div>
          <div className="leading-tight"><div className="text-[15px] font-bold">Power Price</div><div className="text-xs text-mute">Intelligence · IEX India</div></div>
        </div>
        <nav className="flex-1 space-y-0.5 overflow-y-auto px-3">
          {NAV.map(({ to, label, icon: Icon }) => (
            <NavLink key={to} to={to} end={to === "/"} onClick={() => setOpen(false)}
              className={({ isActive }) => `flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm transition-colors ${isActive ? "bg-forecast/15 font-semibold text-forecast" : "text-mute hover:bg-panel hover:text-ink"}`}>
              <Icon size={17} />{label}
            </NavLink>
          ))}
        </nav>
        <div className="border-t border-line px-5 py-4 text-xs text-mute">
          <div className="flex items-center gap-2"><span className={`h-2 w-2 rounded-full ${dot}`} />{label}</div>
          {health.data?.checks.database?.last_price_day && <div className="mt-1 text-dim">Data up to {health.data.checks.database.last_price_day}</div>}
        </div>
      </aside>
      <main className="min-w-0 flex-1 px-4 pb-10 pt-14 sm:px-6 lg:ml-64 lg:pt-6"><div className="mx-auto max-w-[1280px]"><Outlet /></div></main>
    </div>
  );
}
