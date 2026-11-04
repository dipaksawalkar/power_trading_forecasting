import { Area, CartesianGrid, ComposedChart, Legend, Line, Scatter, ScatterChart, Tooltip, XAxis, YAxis } from "recharts";
import { Chart, C, axis, grid, tooltipStyle } from "./chart";
import { inr, longDate, shortDate } from "../lib/format";
import { ForecastRow } from "../api/types";

/** Real prices (amber), forecast (blue) and the likely range (blue band) on one time axis. */
export function ForecastChart({ history, rows, height = 340 }: { history?: { date: string; mcp: number }[]; rows: ForecastRow[]; height?: number }) {
  const points: Record<string, any>[] = (history ?? []).map((h) => ({ date: h.date.slice(0, 10), actual: h.mcp }));
  if (points.length && rows.length) points[points.length - 1].predicted = points[points.length - 1].actual;      // join the two lines
  rows.forEach((r) => points.push({ date: r.date.slice(0, 10), predicted: r.predicted_mcp, band: r.low != null && r.high != null ? [r.low, r.high] : undefined, actual: r.actual_mcp ?? undefined }));
  return (
    <Chart height={height}>
      <ComposedChart data={points} margin={{ left: 4, right: 12, top: 8 }}>
        <CartesianGrid {...grid} />
        <XAxis dataKey="date" {...axis} tickFormatter={shortDate} minTickGap={30} />
        <YAxis {...axis} tickFormatter={(v) => (v / 1000).toFixed(0) + "k"} width={40} domain={["auto", "auto"]} />
        <Tooltip {...tooltipStyle} labelFormatter={(l) => longDate(String(l))}
          formatter={(v: any, name: string) => [Array.isArray(v) ? `${inr(v[0])} to ${inr(v[1])}` : inr(v), name]} />
        <Legend wrapperStyle={{ fontSize: 12 }} />
        <Area dataKey="band" name="Likely range" stroke="none" fill={C.forecast} fillOpacity={0.16} isAnimationActive={false} />
        <Line dataKey="actual" name="Real price" stroke={C.actual} strokeWidth={2} dot={false} connectNulls={false} isAnimationActive={false} />
        <Line dataKey="predicted" name="Forecast" stroke={C.forecast} strokeWidth={2.5} dot={{ r: 3 }} isAnimationActive={false} />
      </ComposedChart>
    </Chart>
  );
}

/** Daily price against one weather variable. */
export function PriceScatter({ data, x, xLabel, height = 260 }: { data: Record<string, any>[]; x: string; xLabel: string; height?: number }) {
  return (
    <Chart height={height}>
      <ScatterChart margin={{ left: 4, right: 12, top: 8 }}>
        <CartesianGrid {...grid} vertical />
        <XAxis type="number" dataKey={x} name={xLabel} {...axis} domain={["auto", "auto"]} tickFormatter={(v) => Number(v).toFixed(1)}
          label={{ value: xLabel, position: "insideBottom", offset: -2, fill: "#8EA0BB", fontSize: 11 }} height={44} />
        <YAxis type="number" dataKey="price" name="Daily average price" {...axis} tickFormatter={(v) => (v / 1000).toFixed(0) + "k"} width={40} />
        <Tooltip {...tooltipStyle} cursor={{ strokeDasharray: "3 3" }} formatter={(v: any, name: string) => [name.startsWith("Daily") ? inr(Number(v)) : Number(v).toFixed(2), name]} />
        <Scatter data={data} fill={C.forecast} fillOpacity={0.55} isAnimationActive={false} />
      </ScatterChart>
    </Chart>
  );
}
