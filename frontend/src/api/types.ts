export interface Summary {
  latest_mcp: { value: number; timestamp: string; latest_day_average: number; latest_day: string; change_vs_previous_day_pct: number | null };
  forecast: null | { origin_date: string; from: string; to: string; average: number; lowest: number; lowest_day: string; highest: number; highest_day: string; average_vs_last_7_days_pct: number };
  model: null | { name: string; test_days: number; mae: number; mape: number; wape: number; rmse: number; day1_mae: number; day1_mape: number; day1_wape: number; baseline_mae: number; mae_better_than_baseline_pct: number; trained_on: string };
  savings: null | { simulated: boolean; days_to_buy: number; windows: number; forecast_vs_flat_pct: number; baseline_vs_flat_pct: number; perfect_vs_flat_pct: number; note: string };
}
export interface ForecastRow { timestamp: string; date: string; days_ahead: number; predicted_mcp: number; low: number | null; high: number | null; actual_mcp?: number | null }
export interface ForecastResponse {
  frequency: string; model: string; origin_date: string; count: number; rows: ForecastRow[];
  summary: { minimum: number | null; maximum: number | null; average: number | null }; confidence_interval: string | null; history?: { date: string; mcp: number }[];
}
export interface PredictResponse { model: string; model_trained_on: string; origin_date: string; horizon: number; in_sample: boolean; warning: string | null; rows: ForecastRow[] }
export interface HistoricalResponse { frequency: string; count: number; rows: Record<string, number | string>[]; message?: string; note?: string }
export interface Analytics {
  range: { from: string; to: string; blocks: number }; peak_definition: string;
  peak_offpeak: { peak_mean: number; offpeak_mean: number; peak_premium_pct: number };
  by_hour: { hour: number; avg_mcp: number; min: number; max: number }[];
  distribution: { from: number; to: number; count: number }[]; share_at_price_cap_pct: number;
  daily: { date: string; avg_mcp: number; std: number; min: number; max: number }[];
  monthly: { month: string; avg_mcp: number; avg_mcv: number; avg_final_scheduled_volume: number }[];
  volatility: { date: string; daily_std: number | null; rolling_30d_mean_of_daily_std: number | null; daily_range: number }[];
  message?: string;
}
export interface WeatherRelationship {
  days: number; correlation_with_daily_price: Record<string, number>;
  scatter: { date: string; price: number; t2m: number; qv2m: number; clrsky: number; ws10m: number }[];
  model_influence: { model?: string; horizon_days?: number; weather_share_pct?: number; inputs?: { input: string; importance_pct: number }[]; message?: string };
  note: string; message?: string;
}
export interface Scores { mae: number; rmse: number; mape: number; wape: number; r2: number | null; n?: number }
export interface ComparisonRow extends Scores { model: string; label: string; is_baseline: boolean; is_saved_model: boolean; best_performing: boolean; source: string; run_id: string | null }
export interface Comparison { unit: string; test_days: number; best_model: string; saved_model: string; models: ComparisonRow[]; not_trained: Record<string, string> }
export interface ModelMetrics {
  model: string; label: string; is_saved_model: boolean; metrics: Scores; metrics_source: string; model_trained_on: string;
  error_by_horizon: { days_ahead: number; mae: number; baseline_mae: number; mape: number; mae_better_than_baseline_pct: number }[];
  residual_distribution: { mean: number; std: number; definition: string; bins: { from: number; to: number; count: number }[] };
  actual_vs_predicted: { date: string; days_ahead: number; actual: number; predicted: number }[];
}
export interface MlRun {
  run_id: string; run_name: string; experiment: string; status: string; run_date: string; model: string;
  params: Record<string, string>; metrics: Record<string, number>; tags: Record<string, string>; dataset: Record<string, string>;
  artifacts: { path: string; is_dir: boolean; size: number | null }[] | null;
}
export interface Dataset {
  name: string; label: string; available?: boolean; message?: string; version?: string; rows?: number; columns?: number; column_names?: string[];
  date_range?: { from: string | null; to: string | null }; missing_values?: number; missing_by_column?: Record<string, number>; duplicate_records?: number;
  last_updated?: string; fingerprint?: string; source?: string; dvc?: { dvc_initialised?: boolean; tracked: boolean; pointer_file?: string; md5?: string };
  linked_mlflow_runs?: { fingerprint: string; data_last_day: string; runs: { run_id: string; run_name: string; run_date: string }[] }[] | null; note?: string;
}
export interface Strategy { total_cost: number; savings: number; savings_pct: number | null; average_cost_per_window: number; note?: string }
export interface SimulationResult {
  simulated: boolean; disclaimer: string; model: string; windows: number; period: { first_origin: string; last_origin: string }; reference: string;
  strategies: Record<"flat" | "ml_forecast" | "historical_baseline" | "perfect_forecast_benchmark", Strategy>;
  worst_10_percent: { windows: number; ml_cost_at_90th_percentile: number; flat_cost_at_90th_percentile: number; cost_cut_pct: number | null; worst_windows: { origin: string; ml_cost: number; flat_cost: number; saving: number }[] };
  daily_recommendation: null | { origin_date: string; estimated_total_cost: number; days: { date: string; predicted_mcp: number; recommended_to_buy: boolean; estimated_cost: number | null }[] };
}
