import { useState } from 'react';
import { FilterPanel } from '../components/FilterPanel';
import { StepIndicator } from '../components/StepIndicator';
import { StockTable } from '../components/StockTable';
import { screenerApi, watchlistApi } from '../api/client';
import type { ScreenerParams, ScreenerResult } from '../types/stock';

export function Scanner() {
  const [result, setResult] = useState<ScreenerResult | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (params: ScreenerParams) => {
    setLoading(true);
    setError(null);
    try {
      const data = await screenerApi.run(params);
      setResult(data);
    } catch (e) {
      setError('篩選失敗，請確認後端服務是否啟動');
    } finally {
      setLoading(false);
    }
  };

  const handleAddWatchlist = async (symbol: string) => {
    try {
      await watchlistApi.add(symbol);
      alert(`${symbol} 已加入觀察清單`);
    } catch (e) {
      console.error('Add watchlist failed:', e);
      alert('加入失敗（可能已存在）');
    }
  };

  return (
    <div className="flex-1 p-6 overflow-auto">
      <h1 className="text-lg font-bold text-white mb-4">🔍 全市場掃描</h1>

      <FilterPanel onSubmit={handleSubmit} loading={loading} />

      {result && (
        <div className="mt-4 flex flex-col gap-3">
          <StepIndicator
            step1Count={result.step1_count}
            step2Count={result.step2_count}
            step3Count={result.step3_count}
          />
          <div className="bg-surface border border-border rounded-lg overflow-hidden">
            <StockTable data={result.results} onAddWatchlist={handleAddWatchlist} />
          </div>
        </div>
      )}

      {error && (
        <div className="mt-4 text-red-400 bg-red-400/10 border border-red-400/20 rounded-lg p-3 text-sm">
          {error}
        </div>
      )}
    </div>
  );
}
