import { useState } from "react";
import { GitCompare } from "lucide-react";
import { Async, Badge, Banner, Card, Empty, PageHeader, Table } from "../components/ui";
import { Button, Field, Select } from "../components/controls";
import { qs, useApi } from "../api/client";
import { MlRun } from "../api/types";
import { dateTime, num } from "../lib/format";

interface Experiments { experiments: { experiment_id: string; name: string; run_count: number; expected: boolean; last_run_date: string | null }[]; missing_expected: string[] }
interface Runs { count: number; runs: MlRun[]; comparison?: { metrics: Record<string, Record<string, number | null>>; params: Record<string, Record<string, string | null>> } }
interface Production { registered_models: { name: string; aliases: Record<string, string>; versions: { version: string; stage: string; run_id: string }[] }[]; registry_note: string | null; serving_model: { name: string; file: string; trained_on: string; data_last_day?: string; data_fingerprint?: string; note: string } }

/** MLflow logs the same measure under different names (MAE / mae). Pick the first that exists. */
const pick = (m: Record<string, number>, names: string[]) => { for (const n of names) if (m[n] != null) return m[n]; return undefined; };
const show = (x: number | undefined, d = 1) => (x == null ? "–" : num(x, d));

export default function MlflowExperiments() {
  const exps = useApi<Experiments>("/api/mlflow/experiments");
  const prod = useApi<Production>("/api/mlflow/production-model");
  const [exp, setExp] = useState("dam_daily_comparison");
  const [picked, setPicked] = useState<string[]>([]);
  const [open, setOpen] = useState<string | null>(null);
  const [comparing, setComparing] = useState(false);
  const runs = useApi<Runs>(`/api/mlflow/runs${qs({ experiment: exp, limit: 50 })}`);
  const compare = useApi<Runs>(comparing && picked.length > 1 ? `/api/mlflow/runs${qs({ run_ids: picked.join(",") })}` : null);
  const toggle = (id: string) => { setComparing(false); setPicked((p) => (p.includes(id) ? p.filter((x) => x !== id) : [...p, id])); };

  return (
    <>
      <PageHeader title="MLflow Experiments" description="Every training and evaluation run, read directly from the MLflow tracking store. This page only reads: it never creates, changes or deletes anything." />

      <div className="mb-4 grid gap-4 xl:grid-cols-2">
        <Card title="Experiments">
          <Async q={exps}>
            {(d) => (
              <>
                {d.missing_expected.length > 0 && <Banner kind="warn">Expected experiments not found in MLflow: {d.missing_expected.join(", ")}.</Banner>}
                <Table columns={[
                  { key: "name", label: "Experiment", render: (r) => <button className="font-semibold text-forecast hover:underline" onClick={() => { setExp(r.name); setPicked([]); setComparing(false); }}>{r.name}</button> },
                  { key: "run_count", label: "Runs", align: "right" },
                  { key: "last_run_date", label: "Last run", render: (r) => dateTime(r.last_run_date) },
                ]} rows={d.experiments} />
              </>
            )}
          </Async>
        </Card>
        <Card title="Production model">
          <Async q={prod}>
            {(d) => (
              <div className="space-y-3 text-sm">
                <div>
                  <div className="mb-1 text-xs text-mute">Serving now (used by the forecast and the API)</div>
                  <div className="rounded-lg bg-panel2 p-3">
                    <div className="font-semibold">{d.serving_model.name} <Badge tone="good">live</Badge></div>
                    <div className="mt-1 text-xs text-mute">File {d.serving_model.file} · trained {dateTime(d.serving_model.trained_on)} · data up to {d.serving_model.data_last_day ?? "–"} · data version {d.serving_model.data_fingerprint ?? "–"}</div>
                  </div>
                </div>
                <div>
                  <div className="mb-1 text-xs text-mute">MLflow Model Registry</div>
                  {d.registered_models.length ? d.registered_models.map((m) => (
                    <div key={m.name} className="rounded-lg bg-panel2 p-3"><b>{m.name}</b>{m.versions.map((v) => <div key={v.version} className="text-xs text-mute">Version {v.version} · {v.stage}</div>)}</div>
                  )) : <Banner kind="pending">{d.registry_note}</Banner>}
                </div>
              </div>
            )}
          </Async>
        </Card>
      </div>

      <Card title={`Runs in ${exp}`} subtitle="Tick two or more runs to compare them side by side." right={
        <div className="flex items-end gap-2">
          <Field label="Experiment"><Select value={exp} onChange={(v) => { setExp(v); setPicked([]); setComparing(false); }} options={(exps.data?.experiments ?? [{ name: exp }]).map((e) => ({ value: e.name, label: e.name }))} /></Field>
          <Button disabled={picked.length < 2} onClick={() => setComparing(true)}><GitCompare size={14} />Compare ({picked.length})</Button>
        </div>}>
        <Async q={runs} empty={(d) => !d.runs.length}>
          {(d) => (
            <Table columns={[
              { key: "pick", label: "", render: (r: MlRun) => <input type="checkbox" checked={picked.includes(r.run_id)} onChange={() => toggle(r.run_id)} /> },
              { key: "run_name", label: "Run", render: (r: MlRun) => <button className="font-semibold hover:text-forecast" onClick={() => setOpen(open === r.run_id ? null : r.run_id)}>{r.run_name}</button> },
              { key: "run_id", label: "Run ID", render: (r: MlRun) => <code className="text-xs text-mute">{r.run_id.slice(0, 8)}</code> },
              { key: "run_date", label: "Date", render: (r: MlRun) => dateTime(r.run_date) },
              { key: "model", label: "Model", render: (r: MlRun) => <span className="text-mute">{r.model}</span> },
              { key: "mae", label: "MAE", align: "right", render: (r: MlRun) => show(pick(r.metrics, ["MAE", "mae"]), 0) },
              { key: "rmse", label: "RMSE", align: "right", render: (r: MlRun) => show(pick(r.metrics, ["RMSE", "rmse"]), 0) },
              { key: "mape", label: "MAPE %", align: "right", render: (r: MlRun) => show(pick(r.metrics, ["MAPE_pct", "mape"])) },
              { key: "wape", label: "WAPE %", align: "right", render: (r: MlRun) => show(pick(r.metrics, ["WAPE_pct", "wape"])) },
              { key: "ds", label: "Data version", render: (r: MlRun) => <code className="text-xs text-mute">{r.dataset.data_fingerprint ?? "–"}</code> },
            ]} rows={d.runs} />
          )}
        </Async>
        {open && <RunDetail run={runs.data?.runs.find((r) => r.run_id === open)} />}
      </Card>

      {comparing && (
        <Card title="Run comparison" className="mt-4">
          <Async q={compare}>
            {(d) => {
              const names: Record<string, string> = Object.fromEntries(d.runs.map((r) => [r.run_id, `${r.run_name} (${r.run_id.slice(0, 6)})`]));
              const ids = d.runs.map((r) => r.run_id);
              const rows = [
                ...Object.entries(d.comparison!.metrics).map(([k, v]) => ({ kind: "metric", name: k, ...Object.fromEntries(ids.map((i) => [i, v[i]])) })),
                ...Object.entries(d.comparison!.params).filter(([, v]) => new Set(Object.values(v)).size > 1).map(([k, v]) => ({ kind: "parameter", name: k, ...Object.fromEntries(ids.map((i) => [i, v[i]])) })),
              ];
              return <Table columns={[{ key: "kind", label: "Type" }, { key: "name", label: "Name", render: (r: any) => <b>{r.name}</b> }, ...ids.map((i) => ({ key: i, label: names[i], align: "right" as const, render: (r: any) => (typeof r[i] === "number" ? num(r[i], 2) : r[i] ?? "–") }))]} rows={rows} />;
            }}
          </Async>
          <p className="mt-2 text-xs text-dim">Parameters are shown only where the runs differ.</p>
        </Card>
      )}
    </>
  );
}

function RunDetail({ run }: { run?: MlRun }) {
  if (!run) return null;
  return (
    <div className="mt-4 grid gap-4 rounded-lg bg-panel2 p-4 text-sm md:grid-cols-3">
      <div><h4 className="mb-1 text-xs font-semibold text-mute">Parameters</h4>{Object.entries(run.params).length ? Object.entries(run.params).map(([k, v]) => <div key={k} className="flex justify-between gap-3 text-xs"><span className="text-mute">{k}</span><span className="text-right">{v}</span></div>) : <Empty text="None" height={40} />}</div>
      <div><h4 className="mb-1 text-xs font-semibold text-mute">Metrics</h4>{Object.entries(run.metrics).map(([k, v]) => <div key={k} className="flex justify-between gap-3 text-xs"><span className="text-mute">{k}</span><span>{num(v, 3)}</span></div>)}</div>
      <div><h4 className="mb-1 text-xs font-semibold text-mute">Dataset and artifacts</h4>
        {Object.entries(run.dataset).map(([k, v]) => <div key={k} className="flex justify-between gap-3 text-xs"><span className="text-mute">{k}</span><span>{v}</span></div>)}
        <div className="mt-2 text-xs text-mute">Artifacts: {run.artifacts?.length ? run.artifacts.map((a) => a.path).join(", ") : "none listed"}</div>
      </div>
    </div>
  );
}
