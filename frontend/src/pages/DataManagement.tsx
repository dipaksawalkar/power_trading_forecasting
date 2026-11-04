import { useState } from "react";
import { Eye } from "lucide-react";
import { Async, Badge, Banner, Card, PageHeader, Table } from "../components/ui";
import { useApi } from "../api/client";
import { Dataset } from "../api/types";
import { dateTime, longDate, num } from "../lib/format";

interface Versions { datasets: Dataset[]; data_versions_seen_in_mlflow: { fingerprint: string; data_last_day: string; data_days: string; runs: { run_id: string; run_name: string; run_date: string }[] }[] | null; dvc: { initialised: boolean; lock_file_present: boolean; note: string }; note: string }

export default function DataManagement() {
  const v = useApi<Versions>("/api/datasets/versions");
  const [preview, setPreview] = useState<string | null>(null);
  const prev = useApi<{ rows: Record<string, unknown>[] }>(preview ? `/api/datasets/preview?name=${preview}&rows=15` : null);

  return (
    <>
      <PageHeader title="Data Management" description="The four datasets behind the forecast, their size, quality and versions. This page only reads: it never changes data or DVC files." />
      <Async q={v} height={300}>
        {(d) => (
          <>
            <Banner kind={d.dvc.initialised ? "info" : "pending"}><b>DVC:</b> {d.dvc.initialised ? "initialised. Dataset pointers are shown below." : d.dvc.note}</Banner>
            <div className="mb-4 grid gap-4 xl:grid-cols-2">
              {d.datasets.map((ds) => (
                <Card key={ds.name} title={ds.label} right={ds.available === false ? <Badge tone="warn">not found</Badge> : <Badge tone="info">version {ds.version}</Badge>}>
                  {ds.available === false ? <p className="text-sm text-mute">{ds.message}</p> : (
                    <>
                      <dl className="grid grid-cols-2 gap-x-6 gap-y-2 text-sm">
                        <Item k="Rows" v={num(ds.rows)} /><Item k="Columns" v={num(ds.columns)} />
                        <Item k="Date range" v={`${longDate(ds.date_range?.from)} to ${longDate(ds.date_range?.to)}`} />
                        <Item k="Last updated" v={dateTime(ds.last_updated)} />
                        <Item k="Missing values" v={<span className={ds.missing_values ? "text-actual" : "text-good"}>{num(ds.missing_values)}</span>} />
                        <Item k="Duplicate records" v={<span className={ds.duplicate_records ? "text-actual" : "text-good"}>{num(ds.duplicate_records)}</span>} />
                        <Item k="Fingerprint" v={<code className="text-xs">{ds.fingerprint}</code>} />
                        <Item k="DVC" v={ds.dvc?.tracked ? <Badge tone="good">tracked {ds.dvc.md5?.slice(0, 8)}</Badge> : <Badge>not tracked</Badge>} />
                      </dl>
                      <p className="mt-2 text-xs text-dim">Source: {ds.source}</p>
                      {ds.missing_by_column && Object.keys(ds.missing_by_column).length > 0 && <p className="mt-1 text-xs text-mute">Missing by column: {Object.entries(ds.missing_by_column).map(([k, x]) => `${k} ${x}`).join(", ")}</p>}
                      {ds.note && <p className="mt-1 text-xs text-dim">{ds.note}</p>}
                      {ds.linked_mlflow_runs && ds.linked_mlflow_runs.length > 0 && <p className="mt-2 text-xs text-mute">Used by {ds.linked_mlflow_runs.reduce((n, x) => n + x.runs.length, 0)} MLflow run(s) at this version.</p>}
                      <button onClick={() => setPreview(preview === ds.name ? null : ds.name)} className="mt-3 inline-flex items-center gap-1 text-xs font-semibold text-forecast hover:underline"><Eye size={13} />{preview === ds.name ? "Hide" : "Preview"} first rows</button>
                      {preview === ds.name && (
                        <div className="mt-2"><Async q={prev} height={80}>{(p) => <Table columns={Object.keys(p.rows[0] ?? {}).slice(0, 8).map((k) => ({ key: k, label: k, render: (r: any) => String(r[k] ?? "").slice(0, 22) }))} rows={p.rows} />}</Async></div>
                      )}
                    </>
                  )}
                </Card>
              ))}
            </div>
            <Card title="Data versions used by MLflow runs" subtitle="Each version is a fingerprint of the daily price data at the time of a run. A new version appears whenever the data changes.">
              {d.data_versions_seen_in_mlflow === null ? <p className="text-sm text-mute">MLflow is not reachable.</p> : (
                <Table columns={[
                  { key: "fingerprint", label: "Version", render: (r) => <code>{r.fingerprint}</code> },
                  { key: "data_last_day", label: "Data up to" },
                  { key: "data_days", label: "Days of data", align: "right" },
                  { key: "runs", label: "Runs", render: (r) => `${r.runs.length} (latest ${dateTime(r.runs[0]?.run_date)})` },
                  { key: "names", label: "Run names", render: (r) => <span className="text-xs text-mute">{[...new Set(r.runs.map((x: { run_name: string }) => x.run_name))].slice(0, 5).join(", ")}</span> },
                ]} rows={d.data_versions_seen_in_mlflow} empty="No runs have recorded a data version yet." />
              )}
            </Card>
          </>
        )}
      </Async>
    </>
  );
}
const Item = ({ k, v }: { k: string; v: React.ReactNode }) => <div><dt className="text-xs text-mute">{k}</dt><dd className="font-medium">{v}</dd></div>;
