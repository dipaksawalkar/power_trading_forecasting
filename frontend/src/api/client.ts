import { useCallback, useEffect, useRef, useState } from "react";

export const getBase = () => (localStorage.getItem("apiBase") || import.meta.env.VITE_API_URL || "http://localhost:8000").replace(/\/$/, "");
export const setBase = (url: string) => localStorage.setItem("apiBase", url.replace(/\/$/, ""));

/** An error the user can understand: message, a hint on how to fix it, and a flag for 'not built yet' answers. */
export class ApiProblem extends Error {
  constructor(public status: number, message: string, public hint?: string, public pending = false, public feature?: string) {
    super(message);
  }
}

async function parse(res: Response) {
  const text = await res.text();
  try { return text ? JSON.parse(text) : null; } catch { return text; }
}

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(getBase() + path, init);
  } catch {
    throw new ApiProblem(0, `Cannot reach the API at ${getBase()}.`, "Start the backend:  uvicorn backend.main:app --reload --port 8000  (or fix the address on the Settings page).");
  }
  const body = await parse(res);
  if (res.ok) return body as T;
  if (res.status === 501 && body?.status === "pending_integration") throw new ApiProblem(501, body.reason, undefined, true, body.feature);
  if (body?.error) throw new ApiProblem(res.status, body.error, body.hint);
  if (Array.isArray(body?.detail)) throw new ApiProblem(res.status, body.detail.map((d: { loc: string[]; msg: string }) => `${d.loc.slice(1).join(".")}: ${d.msg}`).join("; "));
  throw new ApiProblem(res.status, `Request failed (${res.status}).`, typeof body === "string" ? body.slice(0, 200) : undefined);
}

export const post = <T,>(path: string, body: unknown) =>
  api<T>(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });

export interface Query<T> { data?: T; error?: ApiProblem; loading: boolean; reload: () => void }

/** GET a path whenever it changes. Pass null to wait (for example until a filter is chosen). */
export function useApi<T>(path: string | null): Query<T> {
  const [state, setState] = useState<{ data?: T; error?: ApiProblem; loading: boolean }>({ loading: path !== null });
  const [tick, setTick] = useState(0);
  const latest = useRef(0);
  useEffect(() => {
    if (path === null) { setState({ loading: false }); return; }
    const id = ++latest.current;
    setState((s) => ({ data: s.data, loading: true }));
    api<T>(path)
      .then((data) => { if (id === latest.current) setState({ data, loading: false }); })
      .catch((e) => { if (id === latest.current) setState({ error: e instanceof ApiProblem ? e : new ApiProblem(0, String(e)), loading: false }); });
  }, [path, tick]);
  const reload = useCallback(() => setTick((t) => t + 1), []);
  return { ...state, reload };
}

export const exportUrl = (format: "csv" | "xlsx", params: Record<string, string | number | undefined>) => {
  const q = new URLSearchParams({ format });
  Object.entries(params).forEach(([k, v]) => v !== undefined && v !== "" && q.set(k, String(v)));
  return `${getBase()}/api/forecast/export?${q}`;
};

export const qs = (params: Record<string, string | number | undefined | null>) => {
  const q = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => v !== undefined && v !== null && v !== "" && q.set(k, String(v)));
  const s = q.toString();
  return s ? "?" + s : "";
};
