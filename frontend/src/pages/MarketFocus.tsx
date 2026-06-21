import { useState, useEffect } from 'react';
import { useSearchParams, useNavigate } from 'react-router-dom';
import { PeriodSwitcher, PERIOD_OPTIONS } from '../components/treemap/PeriodSwitcher';
import { TreemapChart } from '../components/treemap/TreemapChart';
import { Disclaimer } from '../components/treemap/Disclaimer';
import { treemapApi } from '../api/treemap';
import type { TreemapResponse } from '../types/treemap';

const VALID_PERIODS = new Set(PERIOD_OPTIONS.map(o => o.value));

export function MarketFocus() {
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const rawPeriod = searchParams.get('period') ?? '1d';
  const period = VALID_PERIODS.has(rawPeriod) ? rawPeriod : '1d';

  const [data, setData] = useState<TreemapResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setData(null);
    setError(null);
    treemapApi
      .getTreemap(period)
      .then(setData)
      .catch(e => setError(e?.message ?? 'fetch failed'));
  }, [period]);

  const handlePeriodChange = (next: string) => {
    setSearchParams({ period: next }, { replace: false });
  };

  return (
    <div className="flex flex-col h-full overflow-hidden">
      {/* Header */}
      <div className="flex items-center justify-between px-4 pt-3 pb-2 flex-wrap gap-2 flex-shrink-0">
        <div className="flex items-baseline gap-3">
          <h1 className="text-lg font-bold text-white">市場焦點</h1>
          {data && (
            <span className="text-xs text-gray-500">資料日期：{data.as_of}</span>
          )}
        </div>
        <PeriodSwitcher value={period} onChange={handlePeriodChange} />
      </div>

      {error && <div className="px-4 text-red-400 text-sm mb-2">載入失敗：{error}</div>}
      {!data && !error && <div className="px-4 text-gray-400 text-sm">載入中…</div>}

      {/* Treemap — 填滿剩餘空間 */}
      {data && (
        <div className="flex-1 px-3 pb-1 min-h-0">
          <TreemapChart tags={data.tags} onTagClick={(tag) => {
            navigate(`/market/focus/${encodeURIComponent(tag)}?period=${period}`);
          }} />
        </div>
      )}

      <div className="px-4 flex-shrink-0">
        <Disclaimer />
      </div>
    </div>
  );
}
