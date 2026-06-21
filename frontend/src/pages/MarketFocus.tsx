import { useState, useEffect } from 'react';
import { useSearchParams } from 'react-router-dom';
import { PeriodSwitcher, PERIOD_OPTIONS } from '../components/treemap/PeriodSwitcher';
import { treemapApi } from '../api/treemap';
import type { TreemapResponse } from '../types/treemap';

const VALID_PERIODS = new Set(PERIOD_OPTIONS.map(o => o.value));

export function MarketFocus() {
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
          <ul className="space-y-1">
            {data.tags.slice(0, 30).map(t => (
              <li key={t.tag} className="text-sm text-gray-300">
                <span className="font-mono text-[#7c83fd]">{t.tag}</span>
                <span className="text-gray-500 ml-2">成員 {t.member_count}</span>
                <span className={`ml-2 ${t.return_pct == null ? 'text-gray-500' : t.return_pct >= 0 ? 'text-red-400' : 'text-green-400'}`}>
                  {t.return_pct == null ? '-' : `${t.return_pct >= 0 ? '+' : ''}${t.return_pct.toFixed(2)}%`}
                </span>
              </li>
            ))}
          </ul>
        </>
      )}
    </div>
  );
}
