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
    <div className="p-4 h-full overflow-auto">
      <div className="flex items-center justify-between mb-4 flex-wrap gap-2">
        <h1 className="text-xl font-bold text-white">市場焦點</h1>
        <PeriodSwitcher value={period} onChange={handlePeriodChange} />
      </div>

      {error && <div className="text-red-400 text-sm mb-2">載入失敗：{error}</div>}
      {!data && !error && <div className="text-gray-400 text-sm">載入中…</div>}

      {data && (
        <>
          <div className="text-xs text-gray-500 mb-3">
            as_of: {data.as_of}　period: {data.period}　tags: {data.tags.length}
          </div>
          <div className="w-full" style={{ height: 'calc(100vh - 200px)', minHeight: 420 }}>
            <TreemapChart tags={data.tags} onTagClick={(tag) => {
              navigate(`/market/focus/${encodeURIComponent(tag)}?period=${period}`);
            }} />
          </div>
        </>
      )}
      <Disclaimer />
    </div>
  );
}
