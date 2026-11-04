import { useMemo, useState } from "react";
import { Area, AreaChart, Bar, BarChart, Brush, CartesianGrid, ComposedChart, Legend, Line, LineChart, Tooltip, XAxis, YAxis } from "recharts";
import { Async, Banner, Card, Kpi, PageHeader } from "../components/ui";
import { Chart, C, axis, grid, tooltipStyle } from "../components/chart";
import { DateInput, Field, FilterBar, Segmented, Select } from "../components/controls";
import { ForecastChart, PriceScatter } from "../components/ForecastChart";
import { qs, useApi } from "../api/client";
import { Analytics, ForecastResponse, HistoricalResponse, ModelMetrics, Summary, WeatherRelationship } from "../api/types";
import { addDays, dateY, inr, longDate, num, pct, shortDate } from "../lib/format";

const WEATHER = [
  { value: "clrsky", label: "Solar", unit: "Clear-sky solar radiation" },
  { value: "t2m", label: "Temperature", unit: "Temperature (°C)" },
  { value: "ws10m", label: "Wind", unit: "Wind speed (m/s)" },
  { value: "qv2m", label: "Humidity", unit: "Specific humidity (g/kg)" },
];

export default function Overview() {
  const summary = useApi<Summary>("/api/dashboard/summary");
  const latestDay = summary.data?.latest_mcp.latest_day.slice(0, 10);
  const [range, setRange] = useState<"30" | "90" | "365" | "all">("90");
  const [custom, setCustom] = useState<{ start: string; end: string }>({ start: "", end: "" });
  const [horizon, setHorizon] = useState(7);
  const [avpHorizon, setAvpHorizon] = useState(1);
  const [blockDay, setBlockDay] = useState("");
  const [wx, setWx] = useState("clrsky");

  const start = custom.start || (latestDay && range !== "all" ? addDays(latestDay, -Number(range)) : "");
  const end = custom.end || latestDay || "";
  const day = blockDay || latestDay || "";
  const ready = !!latestDay;

  const forecast = useApi<ForecastResponse>(`/api/forecast${qs({ frequency: "daily", horizon: 7, include_history: "true" })}`);
  const trend = useApi<HistoricalResponse>(ready ? `/api/market/historical${qs({ frequency: "daily", start, end })}` : null);
  const analytics = useApi<Analytics>(ready ? `/api/market/analytics${qs({ start, end })}` : null);
  const blocks = useApi<HistoricalResponse>(ready ? `/api/market/historical${qs({ frequency: "block", start: day, end: day })}` : null);
  const avp = useApi<ModelMetrics>(`/api/model/metrics${qs({ horizon: avpHorizon })}`);
  const weather = useApi<WeatherRelationship>(ready ? `/api/weather/relationship${qs({ start, end, max_points: 500 })}` : null);

  const s = summary.data;
  const cut = (rows: ForecastResponse["rows"]) => rows.filter((r) => r.days_ahead <= horizon);
  const w = WEATHER.find((x) => x.value === wx)!;

  return (
    <>
      <PageHeader title="Overview" description="Latest prices, the 7-day forecast and how well the model has performed. All numbers come from the trained model and your data, not from samples." />
      <FilterBar>
        <Field label="Period"><Segmented value={range} onChange={(v) => { setRange(v); setCustom({ start: "", end: "" }); }} options={[{ value: "30", label: "30 days" }, { value: "90", label: "90 days" }, { value: "365", label: "1 year" }, { value: "all", label: "All" }]} /></Field>
        <Field label="From"><DateInput value={start} onChange={(v) => setCustom({ ...custom, start: v })} /></Field>
        <Field label="To"><DateInput value={end} onChange={(v) => setCustom({ ...custom, end: v })} /></Field>
        <Field label="Forecast horizon"><Select value={horizon} onChange={(v) => setHorizon(Number(v))} options={[1, 2, 3, 4, 5, 6, 7].map((n) => ({ value: n, label: `${n} day${n > 1 ? "s" : ""} ahead` }))} /></Field>
      </FilterBar>

      {summary.error && <Banner kind="warn">Summary unavailable: {summary.error.message} {summary.error.hint}</Banner>}
      <div className="mb-5 grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Kpi label="Latest MCP (15-minute)" value={inr(s?.latest_mcp.value)} sub={s ? `${longDate(s.latest_mcp.timestamp)}` : ""} />
        <Kpi label="Latest day average" value={inr(s?.latest_mcp.latest_day_average)} trend={s?.latest_mcp.change_vs_previous_day_pct} sub="vs previous day" />
        <Kpi label="Predicted average MCP" value={inr(s?.forecast?.average)} trend={s?.forecast?.average_vs_last_7_days_pct} sub="vs last 7 days" />
        <Kpi label="Lowest predicted" value={inr(s?.forecast?.lowest)} sub={s?.forecast ? shortDate(s.forecast.lowest_day) : ""} />
        <Kpi label="Highest predicted" value={inr(s?.forecast?.highest)} sub={s?.forecast ? shortDate(s.forecast.highest_day) : ""} />
        <Kpi label="Forecast MAE" value={inr(s?.model?.mae)} sub={s?.model ? `day 1: ${inr(s.model.day1_mae)}` : "run compare_models.py"} />
        <Kpi label="Forecast MAPE / WAPE" value={s?.model ? `${pct(s.model.mape)} / ${pct(s.model.wape)}` : "–"} sub={s?.model ? `day 1 MAPE ${pct(s.model.day1_mape)}` : ""} />
        <Kpi label="Potential buying savings" value={pct(s?.savings?.forecast_vs_flat_pct)} tag="SIMULATED" lowerIsBetter={false} sub={s?.savings ? `buy ${s.savings.days_to_buy} of 7 days, vs flat` : ""} />
      </div>

      <div className="grid gap-4 xl:grid-cols-2">
        <Card title="Historical vs predicted prices" subtitle="Daily average MCP. Blue band: where the real price usually lands (8 in 10 past cases)." className="xl:col-span-2">
          <Async q={forecast} empty={(d) => !d.rows.length}>{(d) => <ForecastChart history={d.history} rows={cut(d.rows)} />}</Async>
        </Card>

        <Card title="Daily average MCP trend" subtitle="Drag the handles under the chart to zoom.">
          <Async q={trend} empty={(d) => !d.rows.length}>
            {(d) => (
              <Chart height={300}>
                <AreaChart data={d.rows as any[]} margin={{ left: 4, right: 12 }}>
                  <CartesianGrid {...grid} />
                  <XAxis dataKey="timestamp" {...axis} tickFormatter={(v) => dateY(String(v))} minTickGap={30} />
                  <YAxis {...axis} tickFormatter={(v) => (v / 1000).toFixed(0) + "k"} width={40} />
                  <Tooltip {...tooltipStyle} labelFormatter={(l) => longDate(String(l))} formatter={(v: any) => [inr(Number(v)), "Average MCP"]} />
                  <Area dataKey="mcp" stroke={C.actual} fill={C.actual} fillOpacity={0.15} strokeWidth={2} isAnimationActive={false} />
                  <Brush dataKey="timestamp" height={20} stroke="#1F2F4A" fill="#0A1120" tickFormatter={(v) => shortDate(String(v))} />
                </AreaChart>
              </Chart>
            )}
          </Async>
        </Card>

        <Card title="Hourly price distribution" subtitle="Average price by hour of the day, with the lowest and highest 15-minute price seen in that hour.">
          <Async q={analytics} empty={(d) => !d.by_hour}>
            {(d) => (
              <Chart height={300}>
                <ComposedChart data={d.by_hour} margin={{ left: 4, right: 12 }}>
                  <CartesianGrid {...grid} />
                  <XAxis dataKey="hour" {...axis} />
                  <YAxis {...axis} tickFormatter={(v) => (v / 1000).toFixed(0) + "k"} width={40} />
                  <Tooltip {...tooltipStyle} formatter={(v: any, n: string) => [inr(Number(v)), n]} labelFormatter={(h) => `${h}:00`} />
                  <Legend wrapperStyle={{ fontSize: 12 }} />
                  <Bar dataKey="avg_mcp" name="Average" fill={C.forecast} fillOpacity={0.75} radius={[3, 3, 0, 0]} isAnimationActive={false} />
                  <Line dataKey="max" name="Highest" stroke={C.bad} dot={false} strokeWidth={1.5} isAnimationActive={false} />
                  <Line dataKey="min" name="Lowest" stroke={C.good} dot={false} strokeWidth={1.5} isAnimationActive={false} />
                </ComposedChart>
              </Chart>
            )}
          </Async>
        </Card>

        <Card title="15-minute block price variation" subtitle="Every 15-minute price of one day (96 blocks)." right={<DateInput value={day} max={latestDay} onChange={setBlockDay} />}>
          <Async q={blocks} empty={(d) => !d.rows.length}>
            {(d) => (
              <Chart height={300}>
                <LineChart data={d.rows as any[]} margin={{ left: 4, right: 12 }}>
                  <CartesianGrid {...grid} />
                  <XAxis dataKey="block_number" {...axis} tickFormatter={(b) => `${String(Math.floor((Number(b) - 1) / 4)).padStart(2, "0")}:00`} interval={7} />
                  <YAxis {...axis} tickFormatter={(v) => (v / 1000).toFixed(0) + "k"} width={40} />
                  <Tooltip {...tooltipStyle} labelFormatter={(b) => `Block ${b}`} formatter={(v: any) => [inr(Number(v)), "MCP"]} />
                  <Line dataKey="mcp" stroke={C.violet} dot={false} strokeWidth={2} isAnimationActive={false} />
                </LineChart>
              </Chart>
            )}
          </Async>
        </Card>

        <Card title="Actual vs predicted" subtitle="From the rolling test: the model only saw older data." right={<Select value={avpHorizon} onChange={(v) => setAvpHorizon(Number(v))} options={[1, 2, 3, 4, 5, 6, 7].map((n) => ({ value: n, label: `${n} day${n > 1 ? "s" : ""} ahead` }))} />}>
          <Async q={avp} empty={(d) => !d.actual_vs_predicted.length}>
            {(d) => (
              <Chart height={300}>
                <LineChart data={d.actual_vs_predicted} margin={{ left: 4, right: 12 }}>
                  <CartesianGrid {...grid} />
                  <XAxis dataKey="date" {...axis} tickFormatter={(v) => shortDate(String(v))} minTickGap={30} />
                  <YAxis {...axis} tickFormatter={(v) => (v / 1000).toFixed(0) + "k"} width={40} />
                  <Tooltip {...tooltipStyle} labelFormatter={(l) => longDate(String(l))} formatter={(v: any, n: string) => [inr(Number(v)), n]} />
                  <Legend wrapperStyle={{ fontSize: 12 }} />
                  <Line dataKey="actual" name="Real price" stroke={C.actual} dot={false} strokeWidth={2} isAnimationActive={false} />
                  <Line dataKey="predicted" name="Predicted" stroke={C.forecast} dot={false} strokeWidth={2} isAnimationActive={false} />
                </LineChart>
              </Chart>
            )}
          </Async>
        </Card>

        <Card title="Weather and price" subtitle="Each dot is one day. Correlation: how closely price follows the weather (−1 to +1)." right={<Segmented value={wx} onChange={setWx} options={WEATHER.map((x) => ({ value: x.value, label: x.label }))} />}>
          <Async q={weather} empty={(d) => !d.scatter}>
            {(d) => {
              const key = { clrsky: "Solar radiation", t2m: "Temperature", ws10m: "Wind speed", qv2m: "Specific humidity" }[wx]!;
              return (<><PriceScatter data={d.scatter} x={wx} xLabel={w.unit} /><p className="mt-1 text-xs text-mute">Correlation with price: <b className="text-ink">{num(d.correlation_with_daily_price[key], 2)}</b> over {num(d.days)} days. Recent solar values are filled with monthly averages because NASA publishes them with a delay.</p></>);
            }}
          </Async>
        </Card>
      </div>
    </>
  );
}
