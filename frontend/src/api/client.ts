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
