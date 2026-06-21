import axios from 'axios';
import type { TreemapResponse, TagStocksResponse } from '../types/treemap';

const baseURL = import.meta.env.VITE_API_URL ?? '/api';
const api = axios.create({ baseURL });

export const treemapApi = {
  getTreemap: (period: string, minMembers = 5) =>
    api
      .get<TreemapResponse>('/market/treemap', { params: { period, min_members: minMembers } })
      .then(r => r.data),
  getTagStocks: (tag: string, period: string) =>
    api
      .get<TagStocksResponse>('/stocks', { params: { tag, period } })
      .then(r => r.data),
};
