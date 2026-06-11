import { useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { analystRatingsApi, type AnalystRatingListResponse } from '../api/client';

const DAYS_OPTIONS = [1, 7, 14, 30, 90];
const ACTION_OPTIONS = ['', '升', '降', '重申', '初評'];
const RATING_OPTIONS = ['', '強力買進', '買進', '加碼', '觀望', '中立', '減碼', '賣出'];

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
function actionColor(action: string | null): string {
  if (!action) return 'text-gray-500';
  if (action === '升') return 'text-green-400';
  if (action === '降') return 'text-red-400';
  if (action === '初評') return 'text-blue-400';
  return 'text-gray-400';
}
function ratingColor(rating: string | null): string {
  if (!rating) return 'text-gray-500';
  if (rating === '強力買進') return 'text-green-500 font-bold';
  if (rating === '買進' || rating === '加碼') return 'text-green-400';
  if (rating === '減碼' || rating === '賣出') return 'text-red-400';
  return 'text-gray-400';
}

export function ForeignRatings() {
  const navigate = useNavigate();
  const [days, setDays] = useState(7);
  const [action, setAction] = useState('');
  const [newRating, setNewRating] = useState('');
  const [minUpsideInput, setMinUpsideInput] = useState('');
  const [minUpside, setMinUpside] = useState<number | undefined>(undefined);
  const [data, setData] = useState<AnalystRatingListResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    setLoading(true);
    setErr(null);
    analystRatingsApi.list({
      days,
      action: action || undefined,
      new_rating: newRating || undefined,
      min_upside: minUpside,
      limit: 200,
    })
      .then(d => setData(d))
      .catch(e => setErr(e?.message || 'failed to load'))
      .finally(() => setLoading(false));
  }, [days, action, newRating, minUpside]);

  const asOf = useMemo(() => {
    if (!data?.as_of) return '—';
    const d = new Date(data.as_of);
    return isNaN(d.getTime()) ? data.as_of : d.toLocaleString('zh-TW');
  }, [data?.as_of]);

  const summary = data?.summary;
  const avgUpside = summary?.avg_upside_pct;

  return (
    <div className="p-4 md:p-6 max-w-7xl">
      <div className="flex items-baseline justify-between mb-4">
        <h1 className="text-2xl font-bold text-white">💼 外資評等</h1>
        <div className="text-xs text-gray-500">資料更新：{asOf}</div>
      </div>

      {/* 摘要列 */}
      <div className="bg-[#1a1a2e] border border-[#2a2a4a] rounded-lg p-3 mb-4 flex flex-wrap gap-x-6 gap-y-1 text-sm">
        <span className="text-green-400">▲ 升評 {summary?.upgrades ?? 0}</span>
        <span className="text-red-400">▼ 降評 {summary?.downgrades ?? 0}</span>
        <span className="text-gray-400">─ 重申 {summary?.reaffirms ?? 0}</span>
        {(summary?.initiations ?? 0) > 0 && (
          <span className="text-blue-400">★ 初評 {summary?.initiations}</span>
        )}
        <span className="text-gray-300">
          平均漲空間：
          <span className={fmtUpside(avgUpside ?? null).cls}>
            {fmtUpside(avgUpside ?? null).text}
          </span>
        </span>
      </div>

      {/* 篩選器 */}
      <div className="bg-[#1a1a2e] border border-[#2a2a4a] rounded-lg p-3 mb-4 flex flex-wrap gap-3 items-center text-sm">
        <label className="flex items-center gap-1 text-gray-400">
          天數
          <select
            value={days}
            onChange={e => setDays(Number(e.target.value))}
            className="bg-[#2a2a4a] text-white rounded px-2 py-1"
          >
            {DAYS_OPTIONS.map(d => <option key={d} value={d}>{d} 天</option>)}
          </select>
        </label>
        <label className="flex items-center gap-1 text-gray-400">
          動作
          <select
            value={action}
            onChange={e => setAction(e.target.value)}
            className="bg-[#2a2a4a] text-white rounded px-2 py-1"
          >
            {ACTION_OPTIONS.map(a => (
              <option key={a} value={a}>{a || '全部'}</option>
            ))}
          </select>
        </label>
        <label className="flex items-center gap-1 text-gray-400">
          新評等
          <select
            value={newRating}
            onChange={e => setNewRating(e.target.value)}
            className="bg-[#2a2a4a] text-white rounded px-2 py-1"
          >
            {RATING_OPTIONS.map(r => (
              <option key={r} value={r}>{r || '全部'}</option>
            ))}
          </select>
        </label>
        <label className="flex items-center gap-1 text-gray-400">
          漲幅 ≥
          <input
            type="number"
            inputMode="decimal"
            placeholder="%"
            value={minUpsideInput}
            onChange={e => setMinUpsideInput(e.target.value)}
            className="w-20 bg-[#2a2a4a] text-white rounded px-2 py-1"
          />
          <button
            onClick={() => setMinUpside(minUpsideInput === '' ? undefined : Number(minUpsideInput))}
            className="ml-1 px-2 py-1 bg-[#7c83fd] text-white rounded text-xs"
          >
            套用
          </button>
          {minUpside !== undefined && (
            <button
              onClick={() => { setMinUpsideInput(''); setMinUpside(undefined); }}
              className="ml-1 px-2 py-1 bg-[#2a2a4a] text-gray-300 rounded text-xs"
            >
              清除
            </button>
          )}
        </label>
      </div>

      {/* 表格 */}
      <div className="bg-[#1a1a2e] border border-[#2a2a4a] rounded-lg overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="text-gray-400 border-b border-[#2a2a4a]">
              <th className="text-left p-2">評等日</th>
              <th className="text-left p-2">代號-名稱</th>
              <th className="text-left p-2">券商</th>
              <th className="text-left p-2">升降</th>
              <th className="text-left p-2">原評等</th>
              <th className="text-left p-2">新評等</th>
              <th className="text-right p-2">舊目標</th>
              <th className="text-right p-2">新目標</th>
              <th className="text-right p-2">現價</th>
              <th className="text-right p-2">漲幅</th>
            </tr>
          </thead>
          <tbody>
            {loading && (
              <tr><td colSpan={10} className="text-center text-gray-500 p-4">載入中…</td></tr>
            )}
            {err && !loading && (
              <tr><td colSpan={10} className="text-center text-red-400 p-4">{err}</td></tr>
            )}
            {!loading && !err && (data?.rows?.length ?? 0) === 0 && (
              <tr><td colSpan={10} className="text-center text-gray-500 p-4">無符合條件的評等事件</td></tr>
            )}
            {data?.rows?.map((r, i) => {
              const up = fmtUpside(r.upside_pct);
              return (
                <tr key={i} className="border-b border-[#2a2a4a]/40 hover:bg-[#2a2a4a]/30">
                  <td className="p-2 text-gray-300">{r.rating_date}</td>
                  <td
                    className="p-2 text-[#7c83fd] cursor-pointer hover:underline"
                    onClick={() => navigate(`/stock/${r.symbol}`)}
                  >
                    {r.symbol} {r.name}
                  </td>
                  <td className="p-2 text-gray-400">{r.analyst_source}</td>
                  <td className={`p-2 ${actionColor(r.action)}`}>{r.action ?? '—'}</td>
                  <td className="p-2 text-gray-400">{r.old_rating ?? '—'}</td>
                  <td className={`p-2 ${ratingColor(r.new_rating)}`}>{r.new_rating ?? '—'}</td>
                  <td className="p-2 text-right text-gray-400">{fmtTarget(r.old_target)}</td>
                  <td className="p-2 text-right text-white">{fmtTarget(r.new_target)}</td>
                  <td className="p-2 text-right text-gray-300">{fmtTarget(r.current_price)}</td>
                  <td className={`p-2 text-right ${up.cls}`}>{up.text}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      <div className="text-xs text-gray-500 mt-2">
        資料來源：鉅亨網 QFII 評等（Factset 聚合）• 顯示前 {data?.rows?.length ?? 0} / 共 {data?.total ?? 0} 筆
      </div>
    </div>
  );
}
