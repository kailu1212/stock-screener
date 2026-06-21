import { useState, useEffect } from 'react';
import { useParams, useSearchParams, useNavigate } from 'react-router-dom';
import { PeriodSwitcher, PERIOD_OPTIONS } from '../components/treemap/PeriodSwitcher';
import { TagStocksTable } from '../components/treemap/TagStocksTable';
import { Disclaimer } from '../components/treemap/Disclaimer';
import { treemapApi } from '../api/treemap';
import type { TagStocksResponse } from '../types/treemap';

const VALID_PERIODS = new Set(PERIOD_OPTIONS.map(o => o.value));

export function TagDetail() {
  const { tag = '' } = useParams<{ tag: string }>();
  const [searchParams, setSearchParams] = useSearchParams();
  const navigate = useNavigate();

  const rawPeriod = searchParams.get('period') ?? '1d';
  const period = VALID_PERIODS.has(rawPeriod) ? rawPeriod : '1d';

  const [data, setData] = useState<TagStocksResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!tag) return;
    setData(null);
    setError(null);
    treemapApi
      .getTagStocks(tag, period)
      .then(setData)
      .catch(e => setError(e?.message ?? 'fetch failed'));
  }, [tag, period]);

  return (
    <div className="p-4 h-full overflow-auto">
      <div className="flex items-center justify-between mb-4 flex-wrap gap-2">
        <div className="flex items-center gap-2">
          <button
            onClick={() => navigate(`/market/focus?period=${period}`)}
            className="text-[#7c83fd] hover:underline text-sm"
          >
            ← 回市場焦點
          </button>
          <h1 className="text-xl font-bold text-white ml-2">{tag}</h1>
        </div>
        <PeriodSwitcher value={period} onChange={(p) => setSearchParams({ period: p })} />
      </div>

      {error && <div className="text-red-400 text-sm mb-2">載入失敗：{error}</div>}
      {!data && !error && <div className="text-gray-400 text-sm">載入中…</div>}

      {data && (
        <>
          <div className="text-xs text-gray-500 mb-3">
            as_of: {data.as_of}　成員：{data.stocks.length} 檔
          </div>
          {data.stocks.length === 0 ? (
            <div className="text-gray-400 text-sm">此 tag 沒有成員（可能 tag 不存在或所有成員都缺資料）</div>
          ) : (
            <TagStocksTable stocks={data.stocks} />
          )}
        </>
      )}
      <Disclaimer />
    </div>
  );
}
