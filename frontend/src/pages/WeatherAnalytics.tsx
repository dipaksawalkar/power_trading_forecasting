import { useState } from "react";
import { Bar, BarChart, CartesianGrid, Cell, ComposedChart, Legend, Line, Tooltip, XAxis, YAxis } from "recharts";
import { Async, Banner, Card, PageHeader } from "../components/ui";
import { Chart, C, axis, grid, tooltipStyle } from "../components/chart";
import { PriceScatter } from "../components/ForecastChart";
import { DateInput, Field, FilterBar, Segmented } from "../components/controls";
import { qs, useApi } from "../api/client";
import { HistoricalResponse, WeatherRelationship } from "../api/types";
import { inr, longDate, num, shortDate } from "../lib/format";

interface WeatherHistory extends HistoricalResponse { variables: Record<string, string>; pending: Record<string, string> }
const VARS = [
  { key: "t2m", label: "Temperature", unit: "°C", color: C.bad, corr: "Temperature" },
  { key: "qv2m", label: "Humidity", unit: "g/kg", color: C.violet, corr: "Specific humidity" },
  { key: "clrsky_sfc_sw_dwn", label: "Solar radiation", unit: "kWh/m²/h", color: C.actual, corr: "Solar radiation" },
  { key: "ws10m", label: "Wind speed", unit: "m/s", color: C.good, corr: "Wind speed" },
];

export default function WeatherAnalytics() {
  const [f, setF] = useState({ start: "", end: "", freq: "daily" });
  const [v, setV] = useState("t2m");
  const hist = useApi<WeatherHistory>(`/api/weather/historical${qs({ start: f.start, end: f.end, frequency: f.freq })}`);
  const rel = useApi<WeatherRelationship>(`/api/weather/relationship${qs({ start: f.start, end: f.end, max_points: 600 })}`);
  const sel = VARS.find((x) => x.key === v)!;

  return (
    <>
      <PageHeader title="Weather Analytics" description="NASA POWER weather averaged over six large cities, and how it relates to the electricity price." />
      <FilterBar>
        <Field label="From"><DateInput value={f.start} onChange={(x) => setF({ ...f, start: x })} /></Field>
        <Field label="To"><DateInput value={f.end} onChange={(x) => setF({ ...f, end: x })} /></Field>
        <Field label="Group by"><Segmented value={f.freq} onChange={(x) => setF({ ...f, freq: x })} options={[{ value: "hourly", label: "Hour" }, { value: "daily", label: "Day" }, { value: "monthly", label: "Month" }]} /></Field>
      </FilterBar>
      {hist.data?.pending && (
        <Banner kind="pending"><b>Pending integration:</b> {Object.values(hist.data.pending).join(" ")}</Banner>
      )}

      <Card title="Weather trend with price" subtitle="Pick a weather variable. The orange line is the average price." className="mb-4"
        right={<Segmented value={v} onChange={setV} options={VARS.map((x) => ({ value: x.key, label: x.label }))} />}>
        <Async q={hist} empty={(d) => !d.rows.length}>
          {(d) => (
            <Chart height={320}>
              <ComposedChart data={d.rows as any[]} margin={{ left: 4, right: 4 }}>
                <CartesianGrid {...grid} />
                <XAxis dataKey="timestamp" {...axis} tickFormatter={(x) => shortDate(String(x))} minTickGap={40} />
                <YAxis yAxisId="w" {...axis} width={44} tickFormatter={(x) => num(x, 0)} label={{ value: sel.unit, angle: -90, position: "insideLeft", fill: "#8EA0BB", fontSize: 11 }} />
                <YAxis yAxisId="p" orientation="right" {...axis} width={44} tickFormatter={(x) => (x / 1000).toFixed(0) + "k"} />
                <Tooltip {...tooltipStyle} labelFormatter={(l) => longDate(String(l))} formatter={(x: any, n: string) => [n === "Price" ? inr(Number(x)) : `${num(Number(x), 2)} ${sel.unit}`, n]} />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Line yAxisId="w" dataKey={sel.key} name={sel.label} stroke={sel.color} dot={false} strokeWidth={2} isAnimationActive={false} />
                <Line yAxisId="p" dataKey="mcp" name="Price" stroke={C.actual} dot={false} strokeWidth={1.5} strokeOpacity={0.7} isAnimationActive={false} />
              </ComposedChart>
            </Chart>
          )}
        </Async>
      </Card>

      <Async q={rel} empty={(d) => !d.scatter}>
        {(d) => (
          <>
            <div className="mb-4 grid gap-4 md:grid-cols-2 xl:grid-cols-2">
              {[{ x: "t2m", l: "Temperature (°C)", c: "Temperature" }, { x: "ws10m", l: "Wind speed (m/s)", c: "Wind speed" }, { x: "clrsky", l: "Solar radiation", c: "Solar radiation" }, { x: "qv2m", l: "Specific humidity (g/kg)", c: "Specific humidity" }].map((p) => (
                <Card key={p.x} title={`${p.l.split(" (")[0]} vs MCP`} subtitle={`Each dot is one day. Correlation ${num(d.correlation_with_daily_price[p.c], 2)}.`}>
                  <PriceScatter data={d.scatter} x={p.x} xLabel={p.l} />
                </Card>
              ))}
            </div>
            <div className="grid gap-4 xl:grid-cols-2">
              <Card title="How closely price follows the weather" subtitle="Correlation of daily weather with daily price (−1 to +1). Correlation is not cause.">
                <Chart height={220}>
                  <BarChart layout="vertical" data={Object.entries(d.correlation_with_daily_price).map(([name, value]) => ({ name, value }))} margin={{ left: 20, right: 20 }}>
                    <CartesianGrid {...grid} horizontal={false} vertical />
                    <XAxis type="number" domain={[-1, 1]} {...axis} />
                    <YAxis type="category" dataKey="name" {...axis} width={110} />
                    <Tooltip {...tooltipStyle} formatter={(x: any) => [num(Number(x), 2), "Correlation"]} />
                    <Bar dataKey="value" isAnimationActive={false}>
                      {Object.values(d.correlation_with_daily_price).map((x, i) => <Cell key={i} fill={x >= 0 ? C.actual : C.forecast} />)}
                    </Bar>
                  </BarChart>
                </Chart>
              </Card>
              <Card title="How much the forecast model relies on weather" subtitle="Share of the model's attention (forecasting 1 day ahead).">
                {d.model_influence.inputs ? (
                  <>
                    <div className="mb-3 text-3xl font-bold">{num(d.model_influence.weather_share_pct, 1)}%<span className="ml-2 text-sm font-normal text-mute">of the model's weight is on weather</span></div>
                    <Chart height={160}>
                      <BarChart layout="vertical" data={d.model_influence.inputs} margin={{ left: 20, right: 20 }}>
                        <CartesianGrid {...grid} horizontal={false} vertical />
                        <XAxis type="number" {...axis} tickFormatter={(x) => `${x}%`} />
                        <YAxis type="category" dataKey="input" {...axis} width={110} />
                        <Tooltip {...tooltipStyle} formatter={(x: any) => [`${num(Number(x), 1)}%`, "Importance"]} />
                        <Bar dataKey="importance_pct" fill={C.forecast} isAnimationActive={false} />
                      </BarChart>
                    </Chart>
                  </>
                ) : <p className="text-sm text-mute">{d.model_influence.message}</p>}
              </Card>
            </div>
          </>
        )}
      </Async>
    </>
  );
}
