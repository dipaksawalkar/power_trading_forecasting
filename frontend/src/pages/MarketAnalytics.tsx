import { useState } from "react";
import { Bar, BarChart, CartesianGrid, Cell, ComposedChart, Legend, Line, LineChart, Tooltip, XAxis, YAxis } from "recharts";
import { Async, Card, Kpi, PageHeader } from "../components/ui";
import { Chart, C, axis, grid, tooltipStyle } from "../components/chart";
import { DateInput, Field, FilterBar, NumberInput, Segmented, Select } from "../components/controls";
import { qs, useApi } from "../api/client";
import { Analytics, HistoricalResponse } from "../api/types";
import { dateY, inr, longDate, num, pct } from "../lib/format";

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const k = (v: number) => (v / 1000).toFixed(0) + "k";

export default function MarketAnalytics() {
  const [f, setF] = useState({ start: "", end: "", year: "", month: "", from: 0, to: 23, freq: "daily" });
  const set = (p: Partial<typeof f>) => setF({ ...f, ...p });
  const timeFilter = f.from !== 0 || f.to !== 23;
  const hist = useApi<HistoricalResponse>(`/api/market/historical${qs({ frequency: f.freq, start: f.start, end: f.end, year: f.year, month: f.month, hour_from: timeFilter ? f.from : undefined, hour_to: timeFilter ? f.to : undefined })}`);
  const an = useApi<Analytics>(`/api/market/analytics${qs({ start: f.start, end: f.end })}`);
  const xFmt = (v: any) => (f.freq === "hourly" ? `${dateY(String(v))} ${new Date(v).getHours()}h` : dateY(String(v)));

  return (
    <>
      <PageHeader title="Market Analytics" description="How the IEX day-ahead market has behaved: prices, traded volumes, peak and off-peak hours and volatility." />
      <FilterBar>
        <Field label="From"><DateInput value={f.start} onChange={(v) => set({ start: v })} /></Field>
        <Field label="To"><DateInput value={f.end} onChange={(v) => set({ end: v })} /></Field>
        <Field label="Year"><Select value={f.year} onChange={(v) => set({ year: v })} options={[{ value: "", label: "All" }, ...[2023, 2024, 2025, 2026].map((y) => ({ value: y, label: String(y) }))]} /></Field>
        <Field label="Month"><Select value={f.month} onChange={(v) => set({ month: v })} options={[{ value: "", label: "All" }, ...MONTHS.map((m, i) => ({ value: i + 1, label: m }))]} /></Field>
        <Field label="Hours from"><NumberInput value={f.from} min={0} max={23} onChange={(v) => set({ from: v })} /></Field>
        <Field label="Hours to"><NumberInput value={f.to} min={0} max={23} onChange={(v) => set({ to: v })} /></Field>
        <Field label="Group by"><Segmented value={f.freq} onChange={(v) => set({ freq: v })} options={[{ value: "hourly", label: "Hour" }, { value: "daily", label: "Day" }, { value: "monthly", label: "Month" }]} /></Field>
      </FilterBar>
      <p className="-mt-2 mb-4 text-xs text-dim">Date range also applies to the peak, distribution and volatility panels. Year, month and hour filters apply to the trend charts.</p>

      <div className="mb-4 grid gap-4 xl:grid-cols-2">
        <Card title="Market clearing price (MCP) trend" subtitle="₹ per MWh, average of the 15-minute prices in each group." className="xl:col-span-2">
          <Async q={hist} empty={(d) => !d.rows.length}>
            {(d) => (
              <Chart height={300}>
                <LineChart data={d.rows as any[]} margin={{ left: 4, right: 12 }}>
                  <CartesianGrid {...grid} />
                  <XAxis dataKey="timestamp" {...axis} tickFormatter={xFmt} minTickGap={40} />
                  <YAxis {...axis} tickFormatter={k} width={40} />
                  <Tooltip {...tooltipStyle} labelFormatter={(l) => longDate(String(l))} formatter={(v: any) => [inr(Number(v)), "MCP"]} />
                  <Line dataKey="mcp" stroke={C.actual} dot={false} strokeWidth={2} isAnimationActive={false} />
                </LineChart>
              </Chart>
            )}
          </Async>
        </Card>
        <Card title="Volumes: market clearing volume and final scheduled volume" subtitle="MW, same grouping as above." className="xl:col-span-2">
          <Async q={hist} empty={(d) => !d.rows.length}>
            {(d) => (
              <Chart height={280}>
                <LineChart data={d.rows as any[]} margin={{ left: 4, right: 12 }}>
                  <CartesianGrid {...grid} />
                  <XAxis dataKey="timestamp" {...axis} tickFormatter={xFmt} minTickGap={40} />
                  <YAxis {...axis} tickFormatter={(v) => num(v / 1000, 0) + "k"} width={44} />
                  <Tooltip {...tooltipStyle} labelFormatter={(l) => longDate(String(l))} formatter={(v: any, n: string) => [`${num(Number(v))} MW`, n]} />
                  <Legend wrapperStyle={{ fontSize: 12 }} />
                  <Line dataKey="mcv" name="Market clearing volume" stroke={C.forecast} dot={false} strokeWidth={2} isAnimationActive={false} />
                  <Line dataKey="final_scheduled_volume" name="Final scheduled volume" stroke={C.good} dot={false} strokeWidth={2} isAnimationActive={false} />
                </LineChart>
              </Chart>
            )}
          </Async>
        </Card>
      </div>

      <Async q={an} empty={(d) => !d.by_hour}>
        {(a) => (
          <>
            <div className="mb-4 grid grid-cols-2 gap-3 lg:grid-cols-4">
              <Kpi label="Peak average price" value={inr(a.peak_offpeak.peak_mean)} sub={a.peak_definition} />
              <Kpi label="Off-peak average price" value={inr(a.peak_offpeak.offpeak_mean)} />
              <Kpi label="Peak premium" value={pct(a.peak_offpeak.peak_premium_pct, 0, true)} sub="peak vs off-peak" lowerIsBetter />
              <Kpi label="Time at the ₹10,000 cap" value={pct(a.share_at_price_cap_pct)} sub={`${num(a.range.blocks)} blocks`} />
            </div>
            <div className="grid gap-4 xl:grid-cols-2">
              <Card title="Peak and off-peak: average price by hour" subtitle="Orange bars are peak hours.">
                <Chart height={280}>
                  <BarChart data={a.by_hour} margin={{ left: 4, right: 12 }}>
                    <CartesianGrid {...grid} />
                    <XAxis dataKey="hour" {...axis} />
                    <YAxis {...axis} tickFormatter={k} width={40} />
                    <Tooltip {...tooltipStyle} labelFormatter={(h) => `${h}:00`} formatter={(v: any) => [inr(Number(v)), "Average"]} />
                    <Bar dataKey="avg_mcp" isAnimationActive={false} radius={[3, 3, 0, 0]}>
                      {a.by_hour.map((h) => <Cell key={h.hour} fill={h.hour >= 18 && h.hour <= 22 ? C.actual : C.forecast} fillOpacity={0.8} />)}
                    </Bar>
                  </BarChart>
                </Chart>
              </Card>
              <Card title="Price distribution" subtitle="How many 15-minute blocks fall in each price range.">
                <Chart height={280}>
                  <BarChart data={a.distribution} margin={{ left: 4, right: 12 }}>
                    <CartesianGrid {...grid} />
                    <XAxis dataKey="from" {...axis} tickFormatter={(v) => k(Number(v))} />
                    <YAxis {...axis} width={44} tickFormatter={(v) => num(v)} />
                    <Tooltip {...tooltipStyle} labelFormatter={(v) => `From ${inr(Number(v))}`} formatter={(v: any) => [num(Number(v)), "Blocks"]} />
                    <Bar dataKey="count" fill={C.violet} fillOpacity={0.8} isAnimationActive={false} radius={[3, 3, 0, 0]} />
                  </BarChart>
                </Chart>
              </Card>
              <Card title="Daily average trend (selected range)">
                <Chart height={260}>
                  <LineChart data={a.daily} margin={{ left: 4, right: 12 }}>
                    <CartesianGrid {...grid} />
                    <XAxis dataKey="date" {...axis} tickFormatter={(v) => dateY(String(v))} minTickGap={40} />
                    <YAxis {...axis} tickFormatter={k} width={40} />
                    <Tooltip {...tooltipStyle} labelFormatter={(l) => longDate(String(l))} formatter={(v: any) => [inr(Number(v)), "Average"]} />
                    <Line dataKey="avg_mcp" stroke={C.actual} dot={false} strokeWidth={2} isAnimationActive={false} />
                  </LineChart>
                </Chart>
              </Card>
              <Card title="Monthly trend" subtitle="Average price and volumes by month.">
                <Chart height={260}>
                  <ComposedChart data={a.monthly} margin={{ left: 4, right: 12 }}>
                    <CartesianGrid {...grid} />
                    <XAxis dataKey="month" {...axis} tickFormatter={(v) => new Date(v).toLocaleDateString("en-GB", { month: "short", year: "2-digit" })} minTickGap={20} />
                    <YAxis yAxisId="p" {...axis} tickFormatter={k} width={40} />
                    <YAxis yAxisId="v" orientation="right" {...axis} tickFormatter={(v) => num(v / 1000, 0) + "k"} width={44} />
                    <Tooltip {...tooltipStyle} labelFormatter={(l) => new Date(String(l)).toLocaleDateString("en-GB", { month: "long", year: "numeric" })} formatter={(v: any, n: string) => [n === "Average price" ? inr(Number(v)) : `${num(Number(v))} MW`, n]} />
                    <Legend wrapperStyle={{ fontSize: 12 }} />
                    <Bar yAxisId="p" dataKey="avg_mcp" name="Average price" fill={C.actual} fillOpacity={0.7} isAnimationActive={false} />
                    <Line yAxisId="v" dataKey="avg_mcv" name="Average volume" stroke={C.forecast} dot={false} strokeWidth={2} isAnimationActive={false} />
                  </ComposedChart>
                </Chart>
              </Card>
              <Card title="Price volatility" subtitle="Daily price swing: standard deviation of the 15-minute prices within each day, and its 30-day average." className="xl:col-span-2">
                <Chart height={260}>
                  <LineChart data={a.volatility} margin={{ left: 4, right: 12 }}>
                    <CartesianGrid {...grid} />
                    <XAxis dataKey="date" {...axis} tickFormatter={(v) => dateY(String(v))} minTickGap={40} />
                    <YAxis {...axis} tickFormatter={k} width={40} />
                    <Tooltip {...tooltipStyle} labelFormatter={(l) => longDate(String(l))} formatter={(v: any, n: string) => [inr(Number(v)), n]} />
                    <Legend wrapperStyle={{ fontSize: 12 }} />
                    <Line dataKey="daily_std" name="Daily swing" stroke={C.base} dot={false} strokeWidth={1} isAnimationActive={false} />
                    <Line dataKey="rolling_30d_mean_of_daily_std" name="30-day average swing" stroke={C.bad} dot={false} strokeWidth={2.5} isAnimationActive={false} />
                  </LineChart>
                </Chart>
              </Card>
            </div>
          </>
        )}
      </Async>
    </>
  );
}
