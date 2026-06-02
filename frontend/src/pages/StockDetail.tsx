// frontend/src/pages/StockDetail.tsx
import { useEffect, useState } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { stocksApi } from '../api/client';
import { ChartPanel } from '../components/ChartPanel';
import { MetricCards } from '../components/MetricCards';
import type { StockDetail as StockDetailType, ChartData } from '../types/stock';

export function StockDetail() {
  const { symbol } = useParams<{ symbol: string }>();
  const navigate = useNavigate();
  const [stock, setStock] = useState<StockDetailType | null>(null);
  const [chart, setChart] = useState<ChartData | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!symbol) return;
    setLoading(true);
    Promise.all([
      stocksApi.getDetail(symbol),
      stocksApi.getChart(symbol),
    ]).then(([s, c]) => {
      setStock(s);
      setChart(c);
    }).finally(() => setLoading(false));
  }, [symbol]);

  if (loading) return <div className="flex-1 p-6 text-gray-400">載入中...</div>;
  if (!stock) return <div className="flex-1 p-6 text-red-400">找不到 {symbol}</div>;

  return (
    <div className="flex-1 p-6 overflow-auto">
      <div className="flex items-center gap-3 mb-4">
        <button onClick={() => navigate(-1)} className="text-gray-400 hover:text-white text-sm">← 返回</button>
        <h1 className="text-lg font-bold text-white">
          <span className="text-accent font-mono">{stock.symbol}</span> {stock.name}
        </h1>
        <span className="text-2xl font-bold text-white ml-2">
          {stock.price?.toLocaleString() ?? '-'}
        </span>
        <a
          href={`https://finance.yahoo.com/quote/${symbol}.TW`}
          target="_blank"
          rel="noreferrer"
          className="ml-auto text-xs text-gray-400 hover:text-accent border border-border px-2 py-1 rounded"
        >
          Yahoo Finance ↗
        </a>
      </div>

      <div className="flex gap-4">
        <div className="flex-1 min-w-0">
          {chart && <ChartPanel data={chart} />}
        </div>
        <div className="w-52 flex-shrink-0">
          <MetricCards stock={stock} />
        </div>
      </div>
    </div>
  );
}
