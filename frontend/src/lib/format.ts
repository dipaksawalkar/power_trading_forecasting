/** Number and date formatting. Indian digit grouping (1,23,456). */
export const inr = (x: number | null | undefined, digits = 0) =>
  x == null || Number.isNaN(x) ? "–" : (x < 0 ? "-₹" : "₹") + Math.abs(x).toLocaleString("en-IN", { maximumFractionDigits: digits, minimumFractionDigits: digits });

export const num = (x: number | null | undefined, digits = 0) =>
  x == null || Number.isNaN(x) ? "–" : x.toLocaleString("en-IN", { maximumFractionDigits: digits, minimumFractionDigits: digits });

export const pct = (x: number | null | undefined, digits = 1, sign = false) =>
  x == null || Number.isNaN(x) ? "–" : `${sign && x > 0 ? "+" : ""}${x.toFixed(digits)}%`;

/** ₹ in lakh / crore for big costs. */
export const inrBig = (x: number | null | undefined) => {
  if (x == null || Number.isNaN(x)) return "–";
  const a = Math.abs(x), sign = x < 0 ? "-" : "";
  if (a >= 1e7) return `${sign}₹${(a / 1e7).toFixed(2)} Cr`;
  if (a >= 1e5) return `${sign}₹${(a / 1e5).toFixed(2)} L`;
  return inr(x);
};

export const shortDate = (s?: string | null) => (s ? new Date(s).toLocaleDateString("en-GB", { day: "2-digit", month: "short" }) : "–");
export const dateY = (s?: string | null) => (s ? new Date(s).toLocaleDateString("en-GB", { day: "2-digit", month: "short", year: "2-digit" }) : "–");
export const longDate = (s?: string | null) => (s ? new Date(s).toLocaleDateString("en-GB", { day: "2-digit", month: "short", year: "numeric" }) : "–");
export const weekday = (s?: string | null) => (s ? new Date(s).toLocaleDateString("en-GB", { weekday: "short" }) : "");
export const dateTime = (s?: string | null) =>
  s ? new Date(s).toLocaleString("en-GB", { day: "2-digit", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" }) : "–";
export const isoDay = (d: Date) => d.toISOString().slice(0, 10);
export const addDays = (s: string, n: number) => { const d = new Date(s); d.setDate(d.getDate() + n); return isoDay(d); };
export const toCsv = (rows: Record<string, unknown>[]) => {
  if (!rows.length) return "";
  const keys = Object.keys(rows[0]);
  return [keys.join(","), ...rows.map((r) => keys.map((k) => JSON.stringify(r[k] ?? "")).join(","))].join("\n");
};
