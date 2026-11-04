import { ReactNode } from "react";
import { ResponsiveContainer } from "recharts";

export const C = { forecast: "#38BDF8", actual: "#F5B84B", good: "#34D399", bad: "#F87171", base: "#7C8DA6", violet: "#A78BFA", grid: "#1F2F4A" };

export const Chart = ({ height = 300, children }: { height?: number; children: ReactNode }) => (
  <div style={{ height }}><ResponsiveContainer width="100%" height="100%">{children as any}</ResponsiveContainer></div>
);

export const tooltipStyle = {
  contentStyle: { background: "#0F1A2E", border: "1px solid #1F2F4A", borderRadius: 8, fontSize: 12 },
  labelStyle: { color: "#E8EEF8", fontWeight: 600 },
  itemStyle: { color: "#E8EEF8" },
  cursor: { stroke: "#5F7391", strokeDasharray: "3 3" },
};
export const axis = { stroke: "#5F7391", fontSize: 11, tickLine: false } as const;
export const grid = { stroke: C.grid, strokeDasharray: "3 3", vertical: false } as const;
