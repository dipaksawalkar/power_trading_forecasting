import { useState } from "react";
import { Bar, BarChart, CartesianGrid, Cell, Tooltip, XAxis, YAxis } from "recharts";
import { Play } from "lucide-react";
import { Badge, Banner, Card, Kpi, PageHeader, Problem, Table } from "../components/ui";
import { Button, DateInput, Field, FilterBar, NumberInput, Segmented, Select } from "../components/controls";
import { Chart, C, axis, grid, tooltipStyle } from "../components/chart";
import { useNotify } from "../components/Toast";
import { ApiProblem, post } from "../api/client";
import { SimulationResult } from "../api/types";
import { inr, inrBig, longDate, num, pct, weekday } from "../lib/format";

const NAMES = { flat: "Flat buying", ml_forecast: "ML forecast buying", historical_baseline: "Historical baseline", perfect_forecast_benchmark: "Perfect forecast (backtest only)" } as const;
const COLORS = { flat: C.base, ml_forecast: C.forecast, historical_baseline: C.violet, perfect_forecast_benchmark: C.good };

export default function TradingStrategy() {
  const notify = useNotify();
  const [f, setF] = useState({ requirement: 100, days: 3, reference: "flat", start: "", end: "", granularity: "day" });
  const [result, setResult] = useState<SimulationResult | null>(null);
  const [error, setError] = useState<ApiProblem | null>(null);
  const [busy, setBusy] = useState(false);

  const run = async () => {
    setBusy(true); setError(null);
    try {
      const r = await post<SimulationResult>("/api/trading/simulate", {
        days_to_buy: f.days, daily_requirement_mwh: f.requirement, reference: f.reference, granularity: f.granularity,
        start_date: f.start || null, end_date: f.end || null,
      });
      setResult(r);
      notify("success", `Simulation finished: ${r.windows} seven-day windows.`);
    } catch (e) {
      const p = e instanceof ApiProblem ? e : new ApiProblem(0, String(e));
      setResult(null); setError(p);
      if (!p.pending) notify("error", p.message);
    } finally { setBusy(false); }
  };

  const strategies = result ? (Object.keys(NAMES) as (keyof typeof NAMES)[]).map((k) => ({ key: k, name: NAMES[k], ...result.strategies[k] })) : [];

  return (
    <>
      <PageHeader title="Trading Strategy Simulator" description="Test how much cheaper it would have been to buy power on the days the model forecast as cheapest, compared with buying evenly. Costs use the real prices that were paid." />
      <Banner kind="warn"><b>Simulated, not real savings.</b> This is a backtest on past prices with a simple demand rule. It shows how the strategy would have performed. It is not money actually saved.</Banner>

      <FilterBar>
        <Field label="Daily requirement (MWh)"><NumberInput value={f.requirement} min={1} step={10} onChange={(v) => setF({ ...f, requirement: v })} /></Field>
        <Field label="Buying granularity">
          <Segmented value={f.granularity} onChange={(v) => setF({ ...f, granularity: v })} options={[{ value: "day", label: "Days in a week" }, { value: "block", label: "15-minute blocks" }]} />
        </Field>
        <Field label="Days to buy in each 7 days"><NumberInput value={f.days} min={1} max={6} onChange={(v) => setF({ ...f, days: Math.min(6, Math.max(1, v || 1)) })} /></Field>
        <Field label="Savings measured against"><Select value={f.reference} onChange={(v) => setF({ ...f, reference: v })} options={[{ value: "flat", label: "Flat buying" }, { value: "baseline", label: "Historical baseline" }]} /></Field>
        <Field label="Forecast period from"><DateInput value={f.start} onChange={(v) => setF({ ...f, start: v })} /></Field>
        <Field label="to"><DateInput value={f.end} onChange={(v) => setF({ ...f, end: v })} /></Field>
        <Button onClick={run} disabled={busy}><Play size={14} />{busy ? "Simulating…" : "Run simulation"}</Button>
      </FilterBar>

      {error && <div className="mb-4"><Problem error={error} /></div>}
      {!result && !error && <p className="rounded-xl border border-dashed border-line p-10 text-center text-sm text-mute">Set your assumptions above and click <b>Run simulation</b>.</p>}

      {result && (
        <>
          <div className="mb-4 grid grid-cols-2 gap-3 lg:grid-cols-4">
            <Kpi label="ML forecast saving" value={pct(result.strategies.ml_forecast.savings_pct)} tag="SIMULATED" lowerIsBetter={false} sub={`vs ${result.reference === "flat" ? "flat buying" : "baseline"}`} />
            <Kpi label="Cost reduction" value={inrBig(result.strategies.ml_forecast.savings)} tag="SIMULATED" lowerIsBetter={false} sub={`over ${result.windows} windows`} />
            <Kpi label="Perfect forecast saving" value={pct(result.strategies.perfect_forecast_benchmark.savings_pct)} sub="the most anyone could save" />
            <Kpi label="Worst 10% of weeks" value={pct(result.worst_10_percent.cost_cut_pct, 1, true)} lowerIsBetter={false} sub="change in cost of the dearest weeks" />
          </div>

          <div className="mb-4 grid gap-4 xl:grid-cols-2">
            <Card title="Total purchasing cost by strategy" subtitle={`${longDate(result.period.first_origin)} to ${longDate(result.period.last_origin)}, ${num(f.requirement)} MWh on each bought day.`}>
              <Chart height={260}>
                <BarChart data={strategies} layout="vertical" margin={{ left: 30, right: 20 }}>
                  <CartesianGrid {...grid} horizontal={false} vertical />
                  <XAxis type="number" {...axis} tickFormatter={(v) => inrBig(v)} />
                  <YAxis type="category" dataKey="name" {...axis} width={200} />
                  <Tooltip {...tooltipStyle} formatter={(v: any) => [inrBig(Number(v)), "Total cost"]} />
                  <Bar dataKey="total_cost" isAnimationActive={false} radius={[0, 3, 3, 0]}>{strategies.map((s) => <Cell key={s.key} fill={COLORS[s.key]} />)}</Bar>
                </BarChart>
              </Chart>
            </Card>
            <Card title="Cost and savings" subtitle="Against the chosen reference. The perfect forecast is hindsight and cannot be achieved.">
              <Table columns={[
                { key: "name", label: "Strategy", render: (r) => <b>{r.name}</b> },
                { key: "total_cost", label: "Total cost", align: "right", render: (r) => inrBig(r.total_cost) },
                { key: "savings", label: "Savings", align: "right", render: (r) => inrBig(r.savings) },
                { key: "savings_pct", label: "Savings %", align: "right", render: (r) => pct(r.savings_pct) },
              ]} rows={strategies} />
            </Card>
          </div>

          <div className="grid gap-4 xl:grid-cols-2">
            <Card title="Daily buying recommendation" subtitle={result.daily_recommendation ? `Latest forecast, made ${longDate(result.daily_recommendation.origin_date)}. Highlighted days are the cheapest ${f.days}.` : undefined}>
              {result.daily_recommendation ? (
                <>
                  <Table columns={[
                    { key: "date", label: "Day", render: (r) => `${weekday(r.date)} ${longDate(r.date)}` },
                    { key: "predicted_mcp", label: "Predicted MCP", align: "right", render: (r) => inr(r.predicted_mcp) },
                    { key: "estimated_cost", label: "Est. cost", align: "right", render: (r) => (r.estimated_cost == null ? "–" : inrBig(r.estimated_cost)) },
                    { key: "recommended_to_buy", label: "Action", render: (r) => (r.recommended_to_buy ? <Badge tone="good">Buy</Badge> : <Badge>Skip</Badge>) },
                  ]} rows={result.daily_recommendation.days} rowClass={(r) => (r.recommended_to_buy ? "bg-good/10" : "")} />
                  <p className="mt-2 text-xs text-mute">Estimated cost of the recommended days: <b className="text-ink">{inrBig(result.daily_recommendation.estimated_total_cost)}</b>. Based on forecast prices, so the real cost will differ.</p>
                </>
              ) : <p className="text-sm text-mute">No saved forecast yet. Run the daily pipeline.</p>}
            </Card>
            <Card title="Worst-performing 10% of weeks" subtitle="Weeks where the ML strategy saved least (negative means it cost more than flat buying).">
              <Table columns={[
                { key: "origin", label: "Week starting", render: (r) => longDate(r.origin) },
                { key: "ml_cost", label: "ML cost", align: "right", render: (r) => inrBig(r.ml_cost) },
                { key: "flat_cost", label: "Flat cost", align: "right", render: (r) => inrBig(r.flat_cost) },
                { key: "saving", label: "Saving", align: "right", render: (r) => <span className={r.saving < 0 ? "text-bad" : "text-good"}>{inrBig(r.saving)}</span> },
              ]} rows={result.worst_10_percent.worst_windows} />
            </Card>
          </div>
          <p className="mt-4 text-xs text-dim">{result.disclaimer} Windows overlap (one starts every day), so they are not independent samples. Model: {result.model}.</p>
        </>
      )}
    </>
  );
}
