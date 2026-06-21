export interface TopHolding {
  symbol: string;
  name: string;
  return_pct: number | null;
  weight: number;
}

export interface TreemapTag {
  tag: string;
  member_count: number;
  total_market_cap: number;
  return_pct: number | null;
  top_holdings: TopHolding[];
}

export interface TreemapResponse {
  period: string;
  as_of: string;
  tags: TreemapTag[];
}

export interface TagStock {
  symbol: string;
  name: string;
  close: number | null;
  return_pct: number | null;
  market_cap: number | null;
}

export interface TagStocksResponse {
  tag: string;
  period: string;
  as_of: string;
  stocks: TagStock[];
}
