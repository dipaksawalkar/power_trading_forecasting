import { useState } from "react";
import { Card, PageHeader, Async, Badge } from "../components/ui";
import { Button, Field } from "../components/controls";
import { useNotify } from "../components/Toast";
import { getBase, setBase, useApi } from "../api/client";

export default function SettingsPage() {
  const notify = useNotify();
  const [url, setUrl] = useState(getBase());
  const health = useApi<{ status: string; checks: Record<string, { ok: boolean; detail?: string; path?: string; last_price_day?: string }> }>("/api/health");
  const pending = useApi<{ pending_integration: Record<string, string> }>("/api/pending");

  return (
    <>
      <PageHeader title="Settings" description="Connection to the backend, system health, and the features that are not integrated yet." />
      <div className="grid gap-4 xl:grid-cols-2">
        <Card title="Backend connection">
          <Field label="API address"><input className="h-9 w-full rounded-md border border-line bg-panel2 px-2.5 text-sm outline-none focus:border-forecast" value={url} onChange={(e) => setUrl(e.target.value)} /></Field>
          <div className="mt-3 flex gap-2">
            <Button onClick={() => { setBase(url); notify("success", "Saved. Reloading…"); setTimeout(() => location.reload(), 600); }}>Save and reload</Button>
            <Button variant="ghost" onClick={() => { localStorage.removeItem("apiBase"); location.reload(); }}>Reset</Button>
          </div>
          <p className="mt-3 text-xs text-dim">Start the backend with: uvicorn backend.main:app --reload --port 8000</p>
        </Card>
        <Card title="System health" right={health.data && <Badge tone={health.data.status === "ok" ? "good" : "warn"}>{health.data.status}</Badge>}>
          <Async q={health}>
            {(d) => (
              <ul className="space-y-2 text-sm">
                {Object.entries(d.checks).map(([k, c]) => (
                  <li key={k} className="flex items-center justify-between rounded-lg bg-panel2 px-3 py-2">
                    <span className="font-medium">{k.replace(/_/g, " ")}</span>
                    <span className="flex items-center gap-2 text-xs text-mute">{c.last_price_day ?? c.path ?? c.detail ?? ""}<Badge tone={c.ok ? "good" : "bad"}>{c.ok ? "ok" : "problem"}</Badge></span>
                  </li>
                ))}
              </ul>
            )}
          </Async>
        </Card>
        <Card title="Pending integration" subtitle="Things the application is designed for but that are not built or trained yet." className="xl:col-span-2">
          <Async q={pending}>
            {(d) => <ul className="grid gap-2 md:grid-cols-2">{Object.entries(d.pending_integration).map(([k, t]) => (
              <li key={k} className="rounded-lg border border-violet/30 bg-violet/5 p-3 text-sm"><b className="text-violet">{k.replace(/_/g, " ")}</b><div className="mt-0.5 text-xs text-mute">{t}</div></li>
            ))}</ul>}
          </Async>
        </Card>
      </div>
    </>
  );
}
