import { useEffect, useState } from 'react';
import { analystRatingsApi, type AnalystRatingSummary } from '../api/client';

function fmtTarget(v: number | null): string {
  if (v === null || v === undefined) return '—';
  return v.toLocaleString('zh-TW', { maximumFractionDigits: 2 });
}

function fmtUpside(v: number | null): { text: string; cls: string } {
  if (v === null || v === undefined) return { text: '—', cls: 'text-gray-500' };
  const text = (v >= 0 ? '+' : '') + v.toFixed(1) + '%';
  let cls = 'text-gray-400';
  if (v >= 20) cls = 'text-green-500 font-bold';
  else if (v >= 10) cls = 'text-green-400';
  else if (v <= -10) cls = 'text-red-400';
  return { text, cls };
}

function ratingColor(rating: string | null): string {
  if (!rating) return 'text-gray-500';
  if (rating === '強力買進') return 'text-green-500 font-bold';
  if (rating === '買進' || rating === '加碼') return 'text-green-400';
  if (rating === '減碼' || rating === '賣出') return 'text-red-400';
  return 'text-gray-400';
}

function actionColor(action: string | null): string {
  if (!action) return 'text-gray-500';
  if (action === '升') return 'text-green-400';
  if (action === '降') return 'text-red-400';
  if (action === '初評') return 'text-blue-400';
  return 'text-gray-400';
}

export function AnalystRatingsBlock({ symbol, singleRow = false }: { symbol: string; singleRow?: boolean }) {
  const [data, setData] = useState<AnalystRatingSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    setLoading(true);
    setErr(null);
    analystRatingsApi.bySymbol(symbol)
      .then(d => setData(d))
      .catch(e => setErr(e?.message || 'failed to load'))
      .finally(() => setLoading(false));
  }, [symbol]);

  if (loading) {
    return (
      <div className="bg-[#1a1a2e] border border-[#2a2a4a] rounded-lg p-4">
        <div className="text-gray-500 text-sm">載入外資評等中…</div>
      </div>
    );
  }
  if (err) {
    return (
      <div className="bg-[#1a1a2e] border border-[#2a2a4a] rounded-lg p-4">
        <div className="text-red-400 text-sm">無法載入外資評等：{err}</div>
      </div>
    );
  }
  if (!data || data.ratings.length === 0) {
    return (
      <div className="bg-[#1a1a2e] border border-[#2a2a4a] rounded-lg p-4">
        <div className="font-semibold mb-1">💼 外資評等（近 180 天）</div>
        <div className="text-gray-500 text-sm">目前無外資評等資料</div>
        <div className="text-gray-600 text-xs mt-1">鉅亨網 QFII 評等近 180 天無此股紀錄</div>
      </div>
    );
  }

  const latest = data.ratings[0];
  const up = fmtUpside(latest?.upside_pct ?? null);

  if (singleRow) {
    return (
      <div className="bg-[#1a1a2e] rounded-xl p-4 space-y-2">
        <div className="text-sm font-semibold text-gray-300">💼 外資評等</div>
        <div className="text-[11px] text-gray-400">
          {latest.rating_date}
          <span className="ml-2 text-gray-500">{latest.analyst_source}</span>
          {latest.action && (
            <span className={`ml-2 font-semibold ${actionColor(latest.action)}`}>{latest.action}</span>
          )}
        </div>
        {latest.new_rating && (
          <div className={`text-sm font-bold ${ratingColor(latest.new_rating)}`}>
            {latest.new_rating}
          </div>
        )}
        <div className="flex items-baseline gap-2 text-[11px]">
          {latest.old_target != null && (
            <span className="text-gray-500">{fmtTarget(latest.old_target)} →</span>
          )}
          <span className="text-white font-semibold">{fmtTarget(latest.new_target)}</span>
          <span className={up.cls}>{up.text}</span>
        </div>
        <div className="text-[10px] text-gray-600">共 {data.ratings.length} 筆評等</div>
      </div>
    );
  }

  const s = data.summary;

  return (
    <div className="bg-[#1a1a2e] border border-[#2a2a4a] rounded-lg p-4">
      <div className="flex items-baseline justify-between mb-2">
        <div className="font-semibold">💼 外資評等（近 180 天）</div>
        <div className="text-xs text-gray-500">{data.ratings.length} 筆事件</div>
      </div>

      <div className="text-sm text-gray-300 mb-1">
        最新目標價：
        <span className="text-white font-semibold">{fmtTarget(s.latest_target)}</span>
        {s.latest_target_date && (
          <span className="text-gray-500 text-xs ml-2">
            ({s.latest_target_date} {latest?.analyst_source})
          </span>
        )}
        <span className={`ml-2 ${up.cls}`}>{up.text}</span>
      </div>

      <div className="text-xs text-gray-400 mb-3">
        180 天統計：
        <span className="text-green-400 ml-1">升評 {s.upgrades_180d}</span>
        <span className="text-red-400 ml-2">降評 {s.downgrades_180d}</span>
        <span className="text-gray-400 ml-2">重申 {s.reaffirms_180d}</span>
        {s.initiations_180d > 0 && (
          <span className="text-blue-400 ml-2">初評 {s.initiations_180d}</span>
        )}
      </div>

      <div className="border-t border-[#2a2a4a] -mx-4" />
      <div className="max-h-64 overflow-y-auto">
        <table className="w-full text-xs">
          <tbody>
            {data.ratings.map((r, i) => (
              <tr key={i} className="border-b border-[#2a2a4a]/40">
                <td className="py-1.5 text-gray-400 w-20">{r.rating_date}</td>
                <td className="py-1.5 text-gray-500 w-16">{r.analyst_source}</td>
                <td className={`py-1.5 w-10 ${actionColor(r.action)}`}>{r.action ?? ''}</td>
                <td className={`py-1.5 ${ratingColor(r.new_rating)}`}>
                  {r.new_rating ?? '—'}
                </td>
                <td className="py-1.5 text-right text-gray-300">
                  {fmtTarget(r.new_target)}
                </td>
                <td className={`py-1.5 text-right pl-2 ${fmtUpside(r.upside_pct).cls}`}>
                  {fmtUpside(r.upside_pct).text}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
