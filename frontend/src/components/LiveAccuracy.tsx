import { CartesianGrid, Line, LineChart, ReferenceLine, Tooltip, XAxis, YAxis } from "recharts";
import { Activity } from "lucide-react";
import { useApi } from "../api/client";
import { Async, Badge, Banner, Card, Kpi, Table } from "./ui";
import { Chart, C, axis, grid, tooltipStyle } from "./chart";
import { inr, longDate, num, pct, shortDate } from "../lib/format";

interface Summary {
  status: "ok" | "degraded" | "not_enough_data" | "no_actuals_yet";
  message: string; retrain_recommended: boolean; forecasts_judged: number; window_days?: number; last_judged_day?: string;
  live_mae?: number; expected_mae?: number; error_ratio?: number | null; live_mape?: number; bias?: number; checked_at?: string; model?: string;
  data_last_day?: string; price_level?: { last_28d_mean: number; previous_90d_mean: number; ratio: number; shifted: boolean } | null;
}
interface Monitoring {
  summary: Summary | null; unit: string; message?: string; forecasts_with_real_price?: number;
  thresholds: { window_days: number; min_forecasts: number; degraded_when_error_ratio_above: number; price_level_ratio_limits: number[] };
  by_day: { date: string; mae: number; mape: number; bias: number; forecasts: number }[];
  by_horizon: { days_ahead: number; mae: number; mape: number; bias: number; forecasts: number }[];
  rows: { date: string; origin_date: string; days_ahead: number; forecast: number; actual: number; error: number }[];
}

const STATUS = {
  ok: { tone: "good", label: "Healthy", kind: "info" },
  degraded: { tone: "bad", label: "Degraded: retraining recommended", kind: "warn" },
  not_enough_data: { tone: "warn", label: "Collecting data", kind: "info" },
  no_actuals_yet: { tone: "neutral", label: "Waiting for real prices", kind: "info" },
} as const;

/** Live accuracy: the forecasts we really made, compared with the real prices that arrived afterwards. */
export default function LiveAccuracy() {
  const q = useApi<Monitoring>("/api/monitoring/accuracy");
  return (
    <section className="mt-8">
      <div className="mb-3 flex items-center gap-2">
        <Activity size={18} className="text-forecast" />
        <h2 className="text-lg font-semibold">Live accuracy</h2>
      </div>
      <p className="mb-4 max-w-3xl text-sm text-mute">
        The tests above are a look back. This part checks the forecasts the model really made, one by one, once the real price of that day is known.
        If the live error gets much worse than the tested error, the model is flagged for retraining.
      </p>
      <Async q={q}>
        {(d) => {
          const s = d.summary;
          const info = s ? STATUS[s.status] : null;
          const limit = d.thresholds.degraded_when_error_ratio_above;
          return (
            <>
              {s && info && (
                <Banner kind={info.kind}>
                  <span className="mr-2"><Badge tone={info.tone}>{info.label}</Badge></span>{s.message}
                  {s.status === "not_enough_data" && <span className="text-mute"> The check starts judging after {d.thresholds.min_forecasts} forecasts have a real price.</span>}
                </Banner>
              )}
              {!s && <Banner kind="pending">The summary file is missing. Run <b>python -m src.monitor.track_errors</b>.</Banner>}
              {d.message && <p className="mb-3 text-sm text-mute">{d.message}</p>}

              {s && s.live_mae != null && (
                <div className="mb-4 grid grid-cols-2 gap-3 lg:grid-cols-5">
                  <Kpi label="Forecasts judged" value={num(s.forecasts_judged)} sub={`last ${s.window_days ?? d.thresholds.window_days} days`} />
                  <Kpi label="Live MAE" value={inr(s.live_mae)} sub={`tested: ${inr(s.expected_mae)}`} />
                  <Kpi label="Live vs tested error" value={s.error_ratio != null ? `${num(s.error_ratio, 2)}x` : "–"} sub={`flag above ${num(limit, 2)}x`} />
                  <Kpi label="Live MAPE" value={pct(s.live_mape)} />
                  <Kpi label="Bias" value={inr(s.bias)} sub={s.bias != null && s.bias < 0 ? "forecasts a bit high" : "forecasts a bit low"} />
                </div>
              )}

              {d.by_day.length > 0 && (
                <div className="grid gap-4 xl:grid-cols-2">
                  <Card title="Error each day" subtitle="Average miss of the forecasts for each day that has happened. Dashed lines: tested error and the flag limit.">
                    <Chart height={260}>
                      <LineChart data={d.by_day} margin={{ left: 4, right: 12 }}>
                        <CartesianGrid {...grid} />
                        <XAxis dataKey="date" {...axis} tickFormatter={(v) => shortDate(String(v))} minTickGap={24} />
                        <YAxis {...axis} width={44} tickFormatter={(v) => num(v)} />
                        <Tooltip {...tooltipStyle} labelFormatter={(l) => longDate(String(l))} formatter={(v: any) => [inr(Number(v)), "Live MAE"]} />
                        {s?.expected_mae != null && <ReferenceLine y={s.expected_mae} stroke={C.good} strokeDasharray="5 4" />}
                        {s?.expected_mae != null && <ReferenceLine y={s.expected_mae * limit} stroke={C.bad} strokeDasharray="5 4" />}
                        <Line dataKey="mae" stroke={C.forecast} strokeWidth={2} dot={{ r: 3 }} isAnimationActive={false} />
                      </LineChart>
                    </Chart>
                  </Card>
                  <Card title="Error by forecast distance" subtitle="Live results so far. Expect the error to grow with distance.">
                    <Table columns={[
                      { key: "days_ahead", label: "Days ahead", render: (r) => `${r.days_ahead} day${r.days_ahead > 1 ? "s" : ""}` },
                      { key: "forecasts", label: "Forecasts", align: "right", render: (r) => num(r.forecasts) },
                      { key: "mae", label: "MAE", align: "right", render: (r) => inr(r.mae) },
                      { key: "mape", label: "MAPE", align: "right", render: (r) => pct(r.mape) },
                      { key: "bias", label: "Bias", align: "right", render: (r) => inr(r.bias) },
                    ]} rows={d.by_horizon} />
                  </Card>
                </div>
              )}

              {s?.price_level && (
                <p className="mt-3 text-sm text-mute">
                  Price level: the last 28 days averaged <b>{inr(s.price_level.last_28d_mean)}</b> against <b>{inr(s.price_level.previous_90d_mean)}</b> in the 90 days before
                  {" "}({num(s.price_level.ratio, 2)}x). {s.price_level.shifted ? <Badge tone="warn">shifted</Badge> : <Badge tone="good">stable</Badge>}
                </p>
              )}

              {d.rows.length > 0 && (
                <Card title="Latest forecasts and what really happened" className="mt-4">
                  <Table columns={[
                    { key: "date", label: "Day", render: (r) => longDate(r.date) },
                    { key: "days_ahead", label: "Made", render: (r) => `${r.days_ahead} day${r.days_ahead > 1 ? "s" : ""} before` },
                    { key: "forecast", label: "Forecast", align: "right", render: (r) => inr(r.forecast) },
                    { key: "actual", label: "Real price", align: "right", render: (r) => inr(r.actual) },
                    { key: "error", label: "Real minus forecast", align: "right", render: (r) => <span className={Math.abs(r.error) > 1500 ? "text-bad" : ""}>{inr(r.error)}</span> },
                  ]} rows={[...d.rows].reverse().slice(0, 15)} />
                </Card>
              )}
              {s?.checked_at && <p className="mt-3 text-xs text-dim">Checked {s.checked_at.replace("T", " ")} for model {s.model}. Data up to {s.data_last_day}.</p>}
            </>
          );
        }}
      </Async>
    </section>
  );
}
