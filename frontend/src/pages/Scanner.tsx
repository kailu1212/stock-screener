import { useState, useEffect } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { FilterPanel } from '../components/FilterPanel';
import { StepIndicator } from '../components/StepIndicator';
import { StockTable } from '../components/StockTable';
import { screenerApi, watchlistApi, syncApi } from '../api/client';
import type { ScreenerParams, ScreenerResult } from '../types/stock';

function useLastUpdated() {
  const [lastUpdated, setLastUpdated] = useState<string | null>(null);

  useEffect(() => {
    syncApi.status().then(logs => {
      const priceLog = logs.find(l => l.sync_type === 'prices' && l.status === 'success');
      if (priceLog?.finished_at) {
        const d = new Date(priceLog.finished_at + 'Z');
        setLastUpdated(d.toLocaleString('zh-TW', {
          timeZone: 'Asia/Taipei',
          year: 'numeric', month: '2-digit', day: '2-digit',
          hour: '2-digit', minute: '2-digit',
        }));
      }
    }).catch(() => {});
  }, []);

  return lastUpdated;
}

const CACHE_KEY = 'scanner_cache_v2';

function loadCache(): { params: ScreenerParams; result: ScreenerResult } | null {
  try {
    const raw = sessionStorage.getItem(CACHE_KEY);
    return raw ? JSON.parse(raw) : null;
  } catch { return null; }
}

export function Scanner() {
  const location = useLocation();
  const navigate = useNavigate();
  const isReset = (location.state as any)?.reset === true;

  const cached = isReset ? null : loadCache();
  const [result, setResult] = useState<ScreenerResult | null>(cached?.result ?? null);
  const [filterKey, setFilterKey] = useState(0);
  const [initParams, setInitParams] = useState<ScreenerParams | undefined>(cached?.params);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const lastUpdated = useLastUpdated();

  const [watchLists, setWatchLists] = useState<string[]>([]);
  const [targetList, setTargetList] = useState<string>(() => localStorage.getItem('active_watchlist') || '預設');
  const [toast, setToast] = useState<string | null>(null);

  useEffect(() => {
    watchlistApi.getOwners().then(lists => {
      if (lists.length > 0) {
        setWatchLists(lists);
        setTargetList(prev => lists.includes(prev) ? prev : lists[0]);
      } else {
        setWatchLists(['預設']);
      }
    }).catch(() => setWatchLists(['預設']));
  }, []);

  useEffect(() => {
    if (isReset) {
      sessionStorage.removeItem(CACHE_KEY);
      setResult(null);
      setInitParams(undefined);
      setFilterKey(k => k + 1);
      navigate('/scanner', { replace: true, state: null });
    }
  }, [isReset]);  // eslint-disable-line react-hooks/exhaustive-deps

  const showToast = (msg: string) => {
    setToast(msg);
    setTimeout(() => setToast(null), 2500);
  };

  const handleSubmit = async (params: ScreenerParams) => {
    setLoading(true);
    setError(null);
    try {
      const data = await screenerApi.run(params);
      setResult(data);
      sessionStorage.setItem(CACHE_KEY, JSON.stringify({ params, result: data }));
    } catch (e: any) {
      console.error('screener error:', e);
      const msg = e?.response?.data?.detail || e?.message || '未知錯誤';
      setError(`篩選失敗：${msg}`);
    } finally {
      setLoading(false);
    }
  };

  const handleAddWatchlist = async (symbol: string) => {
    try {
      await watchlistApi.add(symbol, targetList);
      showToast(`${symbol} 已加入「${targetList}」`);
    } catch (e: any) {
      const is409 = e?.response?.status === 409;
      showToast(is409 ? `${symbol} 已在「${targetList}」清單中` : '加入失敗，請稍後再試');
    }
  };

  return (
    <div className="flex-1 p-3 md:p-6 overflow-auto">
      {/* Toast */}
      {toast && (
        <div className="fixed bottom-20 left-1/2 -translate-x-1/2 z-50 bg-[#1a1a2e] border border-[#2a2a4a] text-white text-xs px-4 py-2 rounded-full shadow-xl pointer-events-none">
          {toast}
        </div>
      )}

      <div className="flex items-baseline gap-3 mb-4 flex-wrap">
        <h1 className="text-lg font-bold text-white">🔍 全市場掃描</h1>
        {lastUpdated && (
          <span className="text-xs text-gray-500">股價更新：{lastUpdated}</span>
        )}
        <span className="text-xs text-gray-600">每日自動更新：股價 13:35・法人籌碼 16:00</span>
      </div>

      <FilterPanel key={filterKey} onSubmit={handleSubmit} loading={loading} initialParams={initParams} />

      {error && (
        <div className="mt-4 text-red-400 bg-red-400/10 border border-red-400/20 rounded-lg p-3 text-sm font-mono">
          {error}
        </div>
      )}

      {result && (
        <div className="mt-4 flex flex-col gap-3">
          <StepIndicator
            step1Count={result.step1_count}
            step2Count={result.step2_count}
            step3Count={result.step3_count}
          />
          {result.results.length === 0 ? (
            <div className="text-gray-400 text-sm bg-[#1a1a2e] border border-[#2a2a4a] rounded-lg p-4">
              沒有符合條件的股票，請放寬篩選條件後再試。
            </div>
          ) : (
            <div className="bg-[#1a1a2e] border border-[#2a2a4a] rounded-lg overflow-hidden">
              <div className="flex items-center gap-2 px-3 py-2 border-b border-[#2a2a4a]">
                <span className="text-xs text-gray-500">⭐ 加入到：</span>
                <select
                  value={targetList}
                  onChange={e => { setTargetList(e.target.value); localStorage.setItem('active_watchlist', e.target.value); }}
                  className="bg-[#0f0f1e] border border-[#2a2a4a] text-white text-xs rounded px-2 py-1 focus:outline-none focus:border-[#7c83fd]"
                >
                  {watchLists.map(l => (
                    <option key={l} value={l}>{l}</option>
                  ))}
                </select>
              </div>
              <StockTable data={result.results} onAddWatchlist={handleAddWatchlist} />
            </div>
          )}
        </div>
      )}
    </div>
  );
}
