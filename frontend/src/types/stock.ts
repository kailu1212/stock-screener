export interface StockResult {
  symbol: string;
  name: string;
  industry: string | null;
  price: number | null;
  price_change: number | null;
  price_change_pct: number | null;
  quality_score: number | null;
  activity_score: number | null;
  eps_forecast: number | null;
  pe: number | null;
  gross_margin: number | null;
  revenue_yoy: number | null;
  dividend_yield: number | null;
  pb_ratio: number | null;
  foreign_net_5d: number;
  trust_net_5d: number;
  dealer_net_5d: number;
  margin_ratio: number | null;
  margin_change_pct: number | null;
  margin_change_lots: number | null;
  margin_change_pct_5d: number | null;
  above_ma20: boolean;
  above_ma60: boolean;
  kd_k: number | null;
  rsi14: number | null;
  volume_ratio: number | null;
  avg_volume_20d: number | null;
  volume_ratio_20d: number | null;
  revenue_yoy_3m_avg: number | null;
  revenue_yoy_12m_high: boolean | null;
  foreign_net_20d_avg: number | null;
}

export interface ScreenerResult {
  step1_count: number;
  step2_count: number;
  step3_count: number;
  results: StockResult[];
}

export interface ScreenerParams {
  markets: string[];
  sectors: string[];
  min_eps_forecast: number;
  min_gross_margin: number;
  min_revenue_yoy: number;
  max_pe: number;
  min_dividend_yield: number;
  max_pb: number;
  foreign_net_positive: boolean;
  trust_net_positive: boolean;
  max_margin_ratio: number;
  max_margin_change_pct: number;
  max_margin_change_pct_5d: number;
  above_ma20: boolean;
  above_ma60: boolean;
  ma20_range_pct: number;
  ma60_range_pct: number;
  max_kd_k: number;
  min_rsi: number;
  max_rsi: number;
  rsi_was_oversold: boolean;
  rsi_rising: boolean;
  min_quality_score: number;
  min_activity_score: number;
  min_revenue_yoy_3m_avg: number;
  revenue_yoy_12m_high: boolean;
  trust_net_today_positive: boolean;
  min_foreign_net_ratio_vs_20d: number;
  institutional_signal_any: boolean;
  min_avg_volume: number;
  min_volume_ratio_20d: number;
  tags?: string[];
}

export interface WatchlistItem {
  symbol: string;
  owner: string;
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
    ma60: number | null;
    kd_k: number | null;
    kd_d: number | null;
    rsi14: number | null;
    macd: number | null;
    macd_signal: number | null;
    macd_hist: number | null;
  }>;
}

export interface StockDetail extends StockResult {
  market: string | null;
  listing_date: string | null;
  founding_date: string | null;
  chairman: string | null;
  ceo: string | null;
  spokesperson: string | null;
  phone: string | null;
  address: string | null;
  paid_capital: number | null;
  website: string | null;
  margin_balance: number | null;
  short_balance: number | null;
  price_date: string | null;
  chips_date: string | null;
  foreign_net_today: number | null;
  trust_net_today: number | null;
  dealer_net_today: number | null;
  volume_today: number | null;
  volume_ratio: number | null;
}
