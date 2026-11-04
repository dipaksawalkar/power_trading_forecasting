import { useState } from "react";
import { Download, Play, RotateCcw } from "lucide-react";
import { Async, Badge, Banner, Card, Kpi, PageHeader, Table } from "../components/ui";
import { Button, DateInput, Field, FilterBar, NumberInput, Segmented, Select } from "../components/controls";
import { ForecastChart } from "../components/ForecastChart";
import { useNotify } from "../components/Toast";
import { ApiProblem, exportUrl, post, qs, useApi } from "../api/client";
import { ForecastResponse, PredictResponse } from "../api/types";
import { dateTime, inr, longDate, weekday } from "../lib/format";

type Freq = "block" | "hourly" | "daily";
interface History { scheduled_forecasts: { origin_date: string; date: string; days_ahead: number; forecast_avg_price_rs_mwh: number; actual_mcp: number | null; miss: number | null }[]; api_predictions: { created_at: string; origin_date: string; date: string; days_ahead: number; forecast_avg_price_rs_mwh: number; model: string; in_sample: number | boolean }[] }

export default function Forecasting() {
  const notify = useNotify();
  const [freq, setFreq] = useState<Freq>("daily");
  const [horizon, setHorizon] = useState(7);
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [origin, setOrigin] = useState("");
  const [live, setLive] = useState<PredictResponse | null>(null);
  const [running, setRunning] = useState(false);

  const saved = useApi<ForecastResponse>(`/api/forecast${qs({ frequency: freq, horizon, origin_date: origin, start_date: from, end_date: to, include_history: "true" })}`);
  const history = useApi<History>("/api/forecast/history?limit=60");

  const run = async () => {
    setRunning(true);
    try {
      const r = await post<PredictResponse>("/api/forecast/predict", { origin_date: origin || null, horizon });
      setLive(r);
      notify(r.in_sample ? "info" : "success", r.in_sample ? "Prediction made. The model has already seen these days, so it is not a fair test." : "Prediction made by the trained model.");
      history.reload();
    } catch (e) {
      notify("error", e instanceof ApiProblem ? `${e.message} ${e.hint ?? ""}` : String(e));
    } finally { setRunning(false); }
  };

  const showLive = live !== null && freq === "daily";
  const originOptions = [...new Set((history.data?.scheduled_forecasts ?? []).map((r) => r.origin_date.slice(0, 10)))];

  return (
    <>
      <PageHeader title="Price Forecasting" description="Daily average price forecasts from the trained model. Choose how far ahead to look, or run the model for a past date to see how it would have forecast." />
      <FilterBar>
        <Field label="Forecast type">
          <Segmented value={freq} onChange={(v) => { setFreq(v); setLive(null); }} options={[{ value: "block", label: "15-minute blocks" }, { value: "hourly", label: "Hourly average" }, { value: "daily", label: "Daily average" }]} />
        </Field>
        <Field label="Horizon (days)"><NumberInput value={horizon} min={1} max={7} onChange={(v) => setHorizon(Math.min(7, Math.max(1, v || 1)))} /></Field>
        <Field label="Forecast start"><DateInput value={from} onChange={setFrom} /></Field>
        <Field label="Forecast end"><DateInput value={to} onChange={setTo} /></Field>
        <Field label="Made on (origin day)">
          <Select value={origin} onChange={(v) => { setOrigin(v); setLive(null); }} options={[{ value: "", label: "Latest saved" }, ...originOptions.map((o) => ({ value: o, label: longDate(o) }))]} />
        </Field>
        <Button onClick={run} disabled={running || freq !== "daily"}><Play size={14} />{running ? "Running…" : "Run model now"}</Button>
        {showLive && <Button variant="ghost" onClick={() => setLive(null)}><RotateCcw size={14} />Show saved forecast</Button>}
      </FilterBar>

      {showLive && (
        <>
          <Banner kind={live!.in_sample ? "warn" : "info"}>
            Live prediction from <b>{live!.model}</b> (trained {dateTime(live!.model_trained_on)}) for origin day {longDate(live!.origin_date)}.{" "}
            {live!.warning ?? "This uses only data up to that day."}
          </Banner>
          <LiveView data={live!} />
        </>
      )}

      {!showLive && (
        <Async q={saved} height={260}>
          {(d) => (
            <>
              <div className="mb-4 grid grid-cols-2 gap-3 lg:grid-cols-4">
                <Kpi label="Minimum predicted" value={inr(d.summary.minimum)} />
                <Kpi label="Maximum predicted" value={inr(d.summary.maximum)} />
                <Kpi label="Average predicted" value={inr(d.summary.average)} />
                <Kpi label="Made on" value={longDate(d.origin_date)} sub={d.model} />
              </div>
              <Card title="History and forecast" subtitle="Amber: real daily average. Blue: forecast. Band: likely range." className="mb-4"
                right={<div className="no-print flex gap-2">
                  <Button variant="ghost" href={exportUrl("csv", { origin_date: origin, horizon })}><Download size={14} />CSV</Button>
                  <Button variant="ghost" href={exportUrl("xlsx", { origin_date: origin, horizon })}><Download size={14} />Excel</Button>
                </div>}>
                <ForecastChart history={d.history} rows={d.rows} />
                {d.confidence_interval && <p className="mt-2 text-xs text-mute">Range: {d.confidence_interval}.</p>}
              </Card>
              <Card title="Forecast table" subtitle="Each row is the average price of one day (₹ per MWh)." className="mb-4">
                <ForecastTable rows={d.rows} />
              </Card>
            </>
          )}
        </Async>
      )}

      <Card title="Prediction history" subtitle="Saved daily forecasts compared with real prices once the day has passed, and predictions made through this page.">
        <Async q={history} empty={(d) => !d.scheduled_forecasts.length && !d.api_predictions.length}>
          {(d) => (
            <div className="grid gap-6 xl:grid-cols-2">
              <div>
                <h4 className="mb-2 text-xs font-semibold text-mute">Saved by the daily run</h4>
                <Table columns={[
                  { key: "origin_date", label: "Made on", render: (r) => longDate(r.origin_date) },
                  { key: "date", label: "For day", render: (r) => `${weekday(r.date)} ${longDate(r.date)}` },
                  { key: "days_ahead", label: "Ahead", align: "right" },
                  { key: "forecast_avg_price_rs_mwh", label: "Forecast", align: "right", render: (r) => inr(r.forecast_avg_price_rs_mwh) },
                  { key: "actual_mcp", label: "Real", align: "right", render: (r) => (r.actual_mcp == null ? <Badge>pending</Badge> : inr(r.actual_mcp)) },
                  { key: "miss", label: "Miss", align: "right", render: (r) => (r.miss == null ? "–" : inr(r.miss)) },
                ]} rows={d.scheduled_forecasts.slice(0, 14)} />
              </div>
              <div>
                <h4 className="mb-2 text-xs font-semibold text-mute">Made through this page</h4>
                <Table columns={[
                  { key: "created_at", label: "Run at", render: (r) => dateTime(r.created_at) },
                  { key: "origin_date", label: "Origin", render: (r) => longDate(r.origin_date) },
                  { key: "date", label: "For day", render: (r) => longDate(r.date) },
                  { key: "forecast_avg_price_rs_mwh", label: "Forecast", align: "right", render: (r) => inr(r.forecast_avg_price_rs_mwh) },
                  { key: "in_sample", label: "Fair test?", render: (r) => (r.in_sample ? <Badge tone="warn">seen by model</Badge> : <Badge tone="good">yes</Badge>) },
                ]} rows={d.api_predictions.slice(0, 14)} empty="No predictions made through this page yet." />
              </div>
            </div>
          )}
        </Async>
      </Card>
    </>
  );
}

function ForecastTable({ rows }: { rows: { date: string; days_ahead: number; predicted_mcp: number; low: number | null; high: number | null; actual_mcp?: number | null }[] }) {
  return (
    <Table columns={[
      { key: "date", label: "Forecast date", render: (r) => `${weekday(r.date)} ${longDate(r.date)}` },
      { key: "days_ahead", label: "Days ahead", align: "right" },
      { key: "predicted_mcp", label: "Daily average MCP", align: "right", render: (r) => <b>{inr(r.predicted_mcp)}</b> },
      { key: "low", label: "Likely low", align: "right", render: (r) => inr(r.low) },
      { key: "high", label: "Likely high", align: "right", render: (r) => inr(r.high) },
      { key: "actual_mcp", label: "Real price", align: "right", render: (r) => (r.actual_mcp == null ? "–" : inr(r.actual_mcp)) },
    ]} rows={rows} />
  );
}

function LiveView({ data }: { data: PredictResponse }) {
  const values = data.rows.map((r) => r.predicted_mcp);
  return (
    <>
      <div className="mb-4 grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Kpi label="Minimum predicted" value={inr(Math.min(...values))} />
        <Kpi label="Maximum predicted" value={inr(Math.max(...values))} />
        <Kpi label="Average predicted" value={inr(values.reduce((a, b) => a + b, 0) / values.length)} />
        <Kpi label="Days forecast" value={String(values.length)} />
      </div>
      <Card title="Live prediction" className="mb-4"><ForecastChart rows={data.rows} /></Card>
      <Card title="Prediction table" className="mb-4"><ForecastTable rows={data.rows} /></Card>
    </>
  );
}
