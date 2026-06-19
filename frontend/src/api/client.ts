import axios from 'axios';
import type { ScreenerParams, ScreenerResult, WatchlistItem, SyncStatus, ChartData, StockDetail } from '../types/stock';

const baseURL = import.meta.env.VITE_API_URL ?? '/api';
const api = axios.create({ baseURL });

export const screenerApi = {
  run: (params: ScreenerParams) =>
    api.post<ScreenerResult>('/screener/run', params).then(r => r.data),
};

export interface StockSearchResult {
  symbol: string;
  name: string;
  sector: string | null;
}

export const stocksApi = {
  getDetail: (symbol: string) =>
    api.get<StockDetail>(`/stocks/${symbol}`).then(r => r.data),
  getChart: (symbol: string, days = 60) =>
    api.get<ChartData>(`/stocks/${symbol}/chart`, { params: { days } }).then(r => r.data),
  search: (q: string) =>
    api.get<StockSearchResult[]>('/stocks/search', { params: { q } }).then(r => r.data),
  getSectorRS: async (symbol: string): Promise<StockSectorRSResponse> => {
    const r = await api.get<StockSectorRSResponse>(`/stocks/${symbol}/sector-rs`);
    return r.data;
  },
};

export const watchlistApi = {
  getOwners: () => api.get<string[]>('/watchlist/owners').then(r => r.data),
  get: (owner?: string) =>
    api.get<WatchlistItem[]>('/watchlist/', { params: owner ? { owner } : {} }).then(r => r.data),
  add: (symbol: string, owner: string, note?: string) =>
    api.post<WatchlistItem>('/watchlist/', { symbol, owner, note }).then(r => r.data),
  remove: (symbol: string, owner: string) =>
    api.delete(`/watchlist/${symbol}`, { params: { owner } }).then(r => r.data),
  batchDelete: (symbols: string[], owner: string) =>
    api.post('/watchlist/batch-delete', { symbols, owner }).then(r => r.data),
  clearAll: (owner: string) =>
    api.delete('/watchlist/', { params: { owner } }).then(r => r.data),
};

export const syncApi = {
  status: (syncType?: string) => api.get<SyncStatus[]>('/sync/status', { params: syncType ? { sync_type: syncType } : {} }).then(r => r.data),
  prices: () => api.post('/sync/prices').then(r => r.data),
  chips: () => api.post('/sync/chips').then(r => r.data),
  trigger: () => api.post('/sync/trigger').then(r => r.data),
  chipsHistory: () => api.post('/sync/chips-history').then(r => r.data),
  chipsHistoryAll: () => api.post('/sync/chips-history-all').then(r => r.data),
  chipsHistoryAllStatus: () => api.get<{ needs_backfill: boolean; logs: Array<{ status: string; records: number; finished_at: string | null }> }>('/sync/chips-history-all/status').then(r => r.data),
  historyAll: () => api.post('/sync/history').then(r => r.data),
};

export interface SectorFlow {
  industry: string;
  foreign_net: number;
  trust_net: number;
  dealer_net: number;
  total_net: number;
  data_days: number;
}

export interface SectorStrength {
  industry: string;
  stock_count: number;
  rs_20d: number;
  rel_rs: number;
  breadth: number;
  consecutive_days: number;
  foreign_positive: boolean;
  trust_positive: boolean;
  score: number;
}

export interface CalendarEvent {
  event_date: string;
  event_type: string;
  symbol: string;
  name: string;
  kind: string | null;
  cash: number | null;
  stock: number | null;
  pay_date: string | null;
}

export const calendarApi = {
  events: (start?: string, end?: string, event_type = 'dividend') =>
    api.get<CalendarEvent[]>('/calendar/events', { params: { start, end, event_type } }).then(r => r.data),
  lastSynced: () =>
    api.get<{ last_synced: string | null }>('/calendar/last-synced').then(r => r.data),
};

export const chipsApi = {
  sectorFlow: (days: number) =>
    api.get<SectorFlow[]>('/chips/sector-flow', { params: { days } }).then(r => r.data),
  sectorStrength: () =>
    api.get<SectorStrength[]>('/chips/sector-strength').then(r => r.data),
};

export interface MarketCard {
  symbol: string;
  name: string;
  price: number | null;
  change_pct: number | null;
  change_5d?: number | null;
  adr_premium?: number | null;
}

export interface GlobalSnapshot {
  fx_usdtwd: number | null;
  fx_updated_at: string | null;
  fx_stale: boolean;
  snapshot_mode: boolean;
  indices: MarketCard[];
  semis: MarketCard[];
  adr_premium_5ma: number | null;
  commodities: MarketCard[];
}

export const globalApi = {
  snapshot: () => api.get<GlobalSnapshot>('/global/snapshot').then(r => r.data),
};

export interface AnalystRating {
  rating_date: string;            // YYYY-MM-DD
  symbol: string;
  name: string;
  analyst_source: string;
  action: string | null;
  old_rating: string | null;
  new_rating: string | null;
  old_target: number | null;
  new_target: number | null;
  current_price: number | null;
  upside_pct: number | null;
}

export interface AnalystRatingListResponse {
  rows: AnalystRating[];
  total: number;
  summary: {
    upgrades: number;
    downgrades: number;
    reaffirms: number;
    initiations: number;
    avg_upside_pct: number | null;
  };
  as_of: string | null;
}

export interface AnalystRatingSummary {
  symbol: string;
  name: string;
  ratings: AnalystRating[];
  summary: {
    total_events_180d: number;
    upgrades_180d: number;
    downgrades_180d: number;
    reaffirms_180d: number;
    initiations_180d: number;
    latest_target: number | null;
    latest_target_date: string | null;
  };
}

export const analystRatingsApi = {
  list: (params: {
    days?: number;
    action?: string;
    new_rating?: string;
    min_upside?: number;
    limit?: number;
  }) =>
    api.get<AnalystRatingListResponse>('/analyst-ratings', { params }).then(r => r.data),
  bySymbol: (symbol: string) =>
    api.get<AnalystRatingSummary>(`/analyst-ratings/symbol/${symbol}`).then(r => r.data),
};

// Supply Chain
export interface SupplyChainNode {
  symbol: string;
  name: string;
  relation?: string;
}

export interface SupplyChainData {
  available: boolean;
  asset_type?: 'stock' | 'etf';
  one_liner?: string;
  tags?: string[];
  upstream?: SupplyChainNode[];
  midstream?: SupplyChainNode[];
  downstream?: SupplyChainNode[];
  holdings?: SupplyChainNode[];
  competitive_advantage?: string | null;
  investment_thesis?: string | null;
  risk_factor?: string | null;
  generated_at?: string;
}

export interface TechnicalScore {
  score: number | null;
  reasons: string[];
  indicators: {
    k?: number;
    d?: number;
    rsi?: number;
    ma20?: number;
    ma60?: number;
    kd_signal?: 'GOLDEN_CROSS' | 'DEATH_CROSS' | 'NONE';
    rsi_signal?: 'RSI_MOMENTUM_UP' | 'RSI_MOMENTUM_DOWN' | 'RSI_FLAT';
    ma_trend?: 'BULL_ALIGN' | 'BULL_PULLBACK' | 'BEAR_ALIGN' | 'CONSOLIDATION';
    volume_today?: number;
    volume_ratio?: number;
  };
}

export interface ChipsDailyEntry {
  date: string;
  foreign: number;
  trust: number;
  dealer: number;
}

export interface ChipsScore {
  score: number | null;
  reasons: string[];
  indicators?: {
    foreign_5d?: number;
    trust_5d?: number;
    dealer_5d?: number;
    today_foreign?: number;
    today_trust?: number;
    today_dealer?: number;
    daily_breakdown?: ChipsDailyEntry[];
    margin_balance?: number | null;
    margin_change_pct?: number | null;
    margin_signal?: 'NEUTRAL' | 'CLEAN_CHIPS' | 'MARGIN_PILE_UP' | 'MARGIN_UP';
  };
}

export interface StockScores {
  technical: TechnicalScore;
  chips: ChipsScore | null;
}

export interface SectorRS {
  name: string;
  rs_score: number;
}

export interface StockSectorRSResponse {
  symbol: string;
  sectors: SectorRS[];
}

export const stockScoresApi = {
  supplyChain: (symbol: string) =>
    api.get<SupplyChainData>(`/stocks/${symbol}/supply-chain`).then(r => r.data),
  scores: (symbol: string) =>
    api.get<StockScores>(`/stocks/${symbol}/scores`).then(r => r.data),
};
