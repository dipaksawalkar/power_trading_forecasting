import { ReactNode } from "react";

export const Field = ({ label, children }: { label: string; children: ReactNode }) => (
  <label className="flex flex-col gap-1 text-xs text-mute"><span>{label}</span>{children}</label>
);
const box = "h-9 rounded-md border border-line bg-panel2 px-2.5 text-sm text-ink outline-none focus:border-forecast";

export const DateInput = ({ value, onChange, min, max }: { value: string; onChange: (v: string) => void; min?: string; max?: string }) =>
  <input type="date" className={box} value={value} min={min} max={max} onChange={(e) => onChange(e.target.value)} />;

export const NumberInput = ({ value, onChange, min, max, step }: { value: number; onChange: (v: number) => void; min?: number; max?: number; step?: number }) =>
  <input type="number" className={`${box} w-28`} value={value} min={min} max={max} step={step} onChange={(e) => onChange(Number(e.target.value))} />;

export const Select = ({ value, onChange, options }: { value: string | number; onChange: (v: string) => void; options: { value: string | number; label: string }[] }) => (
  <select className={box} value={value} onChange={(e) => onChange(e.target.value)}>
    {options.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
  </select>
);

export function Segmented<T extends string | number>({ value, onChange, options }: { value: T; onChange: (v: T) => void; options: { value: T; label: string }[] }) {
  return (
    <div className="inline-flex overflow-hidden rounded-md border border-line">
      {options.map((o) => (
        <button key={String(o.value)} onClick={() => onChange(o.value)}
          className={`h-9 px-3 text-sm transition-colors ${o.value === value ? "bg-forecast/20 font-semibold text-forecast" : "bg-panel2 text-mute hover:text-ink"}`}>{o.label}</button>
      ))}
    </div>
  );
}

export function Button({ children, onClick, variant = "primary", disabled, href }: { children: ReactNode; onClick?: () => void; variant?: "primary" | "ghost"; disabled?: boolean; href?: string }) {
  const cls = `inline-flex h-9 items-center gap-1.5 rounded-md px-3.5 text-sm font-semibold transition-colors disabled:opacity-50 ${
    variant === "primary" ? "bg-forecast text-bg hover:bg-forecast/85" : "border border-line bg-panel2 text-ink hover:border-forecast"}`;
  return href ? <a href={href} className={cls} download>{children}</a> : <button className={cls} onClick={onClick} disabled={disabled}>{children}</button>;
}

export const FilterBar = ({ children }: { children: ReactNode }) =>
  <div className="mb-4 flex flex-wrap items-end gap-3 rounded-xl border border-line bg-panel p-3">{children}</div>;
