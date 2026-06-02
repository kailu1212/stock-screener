import axios from 'axios';
import type { ScreenerParams, ScreenerResult, WatchlistItem, SyncStatus, ChartData, StockDetail } from '../types/stock';

const api = axios.create({ baseURL: 'http://localhost:8000' });

export const screenerApi = {
  run: (params: ScreenerParams) =>
    api.post<ScreenerResult>('/screener/run', params).then(r => r.data),
};

export const stocksApi = {
  getDetail: (symbol: string) =>
    api.get<StockDetail>(`/stocks/${symbol}`).then(r => r.data),
  getChart: (symbol: string, days = 60) =>
    api.get<ChartData>(`/stocks/${symbol}/chart`, { params: { days } }).then(r => r.data),
};

export const watchlistApi = {
  get: () => api.get<WatchlistItem[]>('/watchlist/').then(r => r.data),
  add: (symbol: string, note?: string) =>
    api.post<WatchlistItem>('/watchlist/', { symbol, note }).then(r => r.data),
  remove: (symbol: string) =>
    api.delete(`/watchlist/${symbol}`).then(r => r.data),
};

export const syncApi = {
  status: () => api.get<SyncStatus[]>('/sync/status').then(r => r.data),
  trigger: () => api.post('/sync/trigger').then(r => r.data),
};
