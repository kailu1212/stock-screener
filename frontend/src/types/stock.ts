export interface StockResult {
  symbol: string;
  name: string;
  price: number | null;
  eps_forecast: number | null;
  pe: number | null;
  gross_margin: number | null;
  revenue_yoy: number | null;
  foreign_net_5d: number;
  trust_net_5d: number;
  dealer_net_5d: number;
  margin_ratio: number | null;
  above_ma20: boolean;
  kd_k: number | null;
  rsi14: number | null;
}

export interface ScreenerResult {
  step1_count: number;
  step2_count: number;
  step3_count: number;
  results: StockResult[];
}

export interface ScreenerParams {
  min_eps_forecast: number;
  min_gross_margin: number;
  min_revenue_yoy: number;
  max_pe: number;
  foreign_days: number;
  trust_days: number;
  max_margin_ratio: number;
  above_ma20: boolean;
  max_kd_k: number;
}

export interface WatchlistItem {
  symbol: string;
  note: string | null;
  added_at: string;
}

export interface SyncStatus {
  sync_type: string;
  status: string;
  records: number | null;
  finished_at: string | null;
}

export interface ChartData {
  symbol: string;
  candles: Array<{
    date: string;
    open: number;
    high: number;
    low: number;
    close: number;
    volume: number;
  }>;
  indicators: Array<{
    date: string;
    ma5: number | null;
    ma10: number | null;
    ma20: number | null;
    kd_k: number | null;
    kd_d: number | null;
    rsi14: number | null;
    macd: number | null;
    macd_signal: number | null;
    macd_hist: number | null;
  }>;
}

export interface StockDetail extends StockResult {
  margin_balance: number | null;
  short_balance: number | null;
}
