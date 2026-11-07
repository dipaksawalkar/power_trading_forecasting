import { useState } from "react";
import { Bar, BarChart, CartesianGrid, Legend, Line, LineChart, Tooltip, XAxis, YAxis } from "recharts";
import { Trophy } from "lucide-react";
import { Async, Badge, Banner, Card, Kpi, PageHeader, Table } from "../components/ui";
import { Chart, C, axis, grid, tooltipStyle } from "../components/chart";
import { Field, FilterBar, Select } from "../components/controls";
import LiveAccuracy from "../components/LiveAccuracy";
import { qs, useApi } from "../api/client";
import { Comparison, ModelMetrics } from "../api/types";
import { inr, longDate, num, pct, shortDate } from "../lib/format";

export default function ModelPerformance() {
  const comparison = useApi<Comparison>("/api/model/comparison");
  const [model, setModel] = useState("");
  const [horizon, setHorizon] = useState("");
  const metrics = useApi<ModelMetrics>(`/api/model/metrics${qs({ model, horizon })}`);

  return (
    <>
      <PageHeader title="Model Performance" description="How each model did on a rolling test: every week the models were rebuilt using only older data, then forecast the following week. Metrics come from MLflow." />

      <Card title="Model comparison" subtitle={comparison.data ? `${comparison.data.test_days} test days, forecast days 1 to 7 together. Lower is better, except R².` : undefined} className="mb-4">
        <Async q={comparison}>
          {(d) => (
            <>
              <Table columns={[
                { key: "label", label: "Model", render: (r) => <span className="flex items-center gap-2">{r.best_performing && <Trophy size={14} className="text-actual" />}<b>{r.label}</b>{r.is_saved_model && <Badge tone="info">serving</Badge>}{r.is_baseline && <Badge>baseline</Badge>}</span> },
                { key: "mae", label: "MAE", align: "right", render: (r) => inr(r.mae) },
                { key: "rmse", label: "RMSE", align: "right", render: (r) => inr(r.rmse) },
                { key: "mape", label: "MAPE", align: "right", render: (r) => pct(r.mape) },
                { key: "wape", label: "WAPE", align: "right", render: (r) => pct(r.wape) },
                { key: "r2", label: "R²", align: "right", render: (r) => num(r.r2, 2) },
                { key: "source", label: "Source", render: (r) => <span className="text-xs text-dim">{r.run_id ? "MLflow" : "test file"}</span> },
              ]} rows={d.models} />
              <p className="mt-3 text-xs text-mute">MAE: average miss in ₹ per MWh. RMSE: like MAE but punishes big misses. MAPE: average miss as % of each day's price. WAPE: total miss ÷ total price. R²: 1 is perfect, 0 is no better than always guessing the average. R² is calculated from the test file because MLflow does not store it.</p>
              {Object.keys(d.not_trained).length > 0 && (
                <Banner kind="pending"><b>Not trained yet:</b> {Object.values(d.not_trained).join(" ")}</Banner>
              )}
              <div className="mt-2"><Chart height={260}>
                <BarChart layout="vertical" data={d.models} margin={{ left: 30, right: 20 }}>
                  <CartesianGrid {...grid} horizontal={false} vertical />
                  <XAxis type="number" {...axis} tickFormatter={(v) => num(v)} />
                  <YAxis type="category" dataKey="label" {...axis} width={190} />
                  <Tooltip {...tooltipStyle} formatter={(v: any) => [inr(Number(v)), "MAE"]} />
                  <Bar dataKey="mae" fill={C.forecast} fillOpacity={0.8} isAnimationActive={false} radius={[0, 3, 3, 0]} />
                </BarChart>
              </Chart></div>
            </>
          )}
        </Async>
      </Card>

      <FilterBar>
        <Field label="Model"><Select value={model} onChange={setModel} options={[{ value: "", label: "Serving model" }, ...(comparison.data?.models ?? []).map((m) => ({ value: m.model, label: m.label }))]} /></Field>
        <Field label="Forecast distance"><Select value={horizon} onChange={setHorizon} options={[{ value: "", label: "All 7 days" }, ...[1, 2, 3, 4, 5, 6, 7].map((n) => ({ value: n, label: `${n} day${n > 1 ? "s" : ""} ahead` }))]} /></Field>
      </FilterBar>

      <Async q={metrics}>
        {(m) => (
          <>
            <div className="mb-4 grid grid-cols-2 gap-3 lg:grid-cols-5">
              <Kpi label="MAE" value={inr(m.metrics.mae)} /><Kpi label="RMSE" value={inr(m.metrics.rmse)} />
              <Kpi label="MAPE" value={pct(m.metrics.mape)} /><Kpi label="WAPE" value={pct(m.metrics.wape)} />
              <Kpi label="R² score" value={num(m.metrics.r2, 2)} lowerIsBetter={false} sub={m.label} />
            </div>
            <div className="grid gap-4 xl:grid-cols-2">
              <Card title="Actual vs predicted" subtitle={`${m.label}${horizon ? `, ${horizon} day(s) ahead` : ", all forecast days"}`} className="xl:col-span-2">
                <Chart height={300}>
                  <LineChart data={m.actual_vs_predicted.filter((r) => !horizon || r.days_ahead === Number(horizon)).filter((r, i, a) => horizon || r.days_ahead === (a[0]?.days_ahead ?? 1))} margin={{ left: 4, right: 12 }}>
                    <CartesianGrid {...grid} />
                    <XAxis dataKey="date" {...axis} tickFormatter={(v) => shortDate(String(v))} minTickGap={30} />
                    <YAxis {...axis} tickFormatter={(v) => (v / 1000).toFixed(0) + "k"} width={40} />
                    <Tooltip {...tooltipStyle} labelFormatter={(l) => longDate(String(l))} formatter={(v: any, n: string) => [inr(Number(v)), n]} />
                    <Legend wrapperStyle={{ fontSize: 12 }} />
                    <Line dataKey="actual" name="Real price" stroke={C.actual} dot={false} strokeWidth={2} isAnimationActive={false} />
                    <Line dataKey="predicted" name="Predicted" stroke={C.forecast} dot={false} strokeWidth={2} isAnimationActive={false} />
                  </LineChart>
                </Chart>
                {!horizon && <p className="mt-1 text-xs text-mute">Showing the 1-day-ahead forecasts. Pick a distance above to see another one.</p>}
              </Card>
              <Card title="Residual distribution" subtitle={`${m.residual_distribution.definition}. Mean ${inr(m.residual_distribution.mean)}, spread ${inr(m.residual_distribution.std)}.`}>
                <Chart height={260}>
                  <BarChart data={m.residual_distribution.bins} margin={{ left: 4, right: 12 }}>
                    <CartesianGrid {...grid} />
                    <XAxis dataKey="from" {...axis} tickFormatter={(v) => num(Number(v) / 1000, 1) + "k"} />
                    <YAxis {...axis} width={36} />
                    <Tooltip {...tooltipStyle} labelFormatter={(v) => `From ${inr(Number(v))}`} formatter={(v: any) => [num(Number(v)), "Days"]} />
                    <Bar dataKey="count" fill={C.violet} fillOpacity={0.8} isAnimationActive={false} />
                  </BarChart>
                </Chart>
              </Card>
              <Card title="Error by forecast distance" subtitle="Average miss for each forecast day, compared with the simple baseline guess.">
                <Chart height={260}>
                  <BarChart data={m.error_by_horizon} margin={{ left: 4, right: 12 }}>
                    <CartesianGrid {...grid} />
                    <XAxis dataKey="days_ahead" {...axis} tickFormatter={(v) => `${v}d`} />
                    <YAxis {...axis} width={44} tickFormatter={(v) => num(v)} />
                    <Tooltip {...tooltipStyle} formatter={(v: any, n: string) => [inr(Number(v)), n]} labelFormatter={(d) => `${d} day(s) ahead`} />
                    <Legend wrapperStyle={{ fontSize: 12 }} />
                    <Bar dataKey="mae" name={m.label} fill={C.forecast} isAnimationActive={false} />
                    <Bar dataKey="baseline_mae" name="Baseline guess" fill={C.base} isAnimationActive={false} />
                  </BarChart>
                </Chart>
              </Card>
            </div>
            <p className="mt-3 text-xs text-dim">Metrics source: {m.metrics_source}. Model file trained {m.model_trained_on}.</p>
          </>
        )}
      </Async>

      <LiveAccuracy />
    </>
  );
}
