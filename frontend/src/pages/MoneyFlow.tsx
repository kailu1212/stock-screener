import { useState, useEffect } from 'react';
import { chipsApi, syncApi, type SectorFlow } from '../api/client';

const DAYS_OPTIONS = [
  { label: '今日', value: 1 },
  { label: '近5日', value: 5 },
  { label: '近20日', value: 20 },
];

function fmtNet(v: number): string {
  // 單位：百萬元（NT$ million）
  const abs = Math.abs(v);
  if (abs >= 100) return `${(v / 100).toFixed(1)}億`;
  if (abs >= 1)   return `${Math.round(v)}百萬`;
  return `0`;
}

function NetBar({ value, max }: { value: number; max: number }) {
  const pct = max > 0 ? Math.min(Math.abs(value) / max * 100, 100) : 0;
  const positive = value >= 0;
  return (
    <div className="flex items-center gap-2 w-full">
      <div className="flex-1 h-2 bg-[#0f0f1e] rounded overflow-hidden">
        <div
          className={`h-full rounded transition-all ${positive ? 'bg-green-500' : 'bg-red-500'}`}
          style={{ width: `${pct}%` }}
        />
      </div>
      <span className={`text-xs font-mono w-20 text-right ${positive ? 'text-green-400' : 'text-red-400'}`}>
        {positive ? '+' : ''}{fmtNet(value)}
      </span>
    </div>
  );
}

export function MoneyFlow() {
  const [days, setDays] = useState(5);
  const [data, setData] = useState<SectorFlow[]>([]);
  const [loading, setLoading] = useState(false);
  const [syncing, setSyncing] = useState(false);
  const [lastUpdated, setLastUpdated] = useState<string | null>(null);

  const load = async (d: number) => {
    setLoading(true);
    try {
      const rows = await chipsApi.sectorFlow(d);
      setData(rows);
    } catch {
      setData([]);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load(days);
    syncApi.status().then(logs => {
      const log = logs.find(l => l.sync_type === 'chips' && l.status === 'success');
      if (log?.finished_at) {
        const d = new Date(log.finished_at + 'Z');
        setLastUpdated(d.toLocaleString('zh-TW', {
          timeZone: 'Asia/Taipei',
          month: '2-digit', day: '2-digit',
          hour: '2-digit', minute: '2-digit',
        }));
      }
    }).catch(() => {});
  }, []);

  const handleDaysChange = (d: number) => {
    setDays(d);
    load(d);
  };

  const isBeforeChipsTime = () => {
    const now = new Date();
    const tst = new Date(now.toLocaleString('en-US', { timeZone: 'Asia/Taipei' }));
    return tst.getHours() < 16;
  };

  const handleFillHistory = async () => {
    setSyncing(true);
    await syncApi.chipsHistoryAll();
    // 背景作業約 3-4 小時，僅提示啟動，不等待完成
    setTimeout(() => setSyncing(false), 3000);
  };

  // 用 80 百分位當 Bar 上限，避免極端值把其他族群壓縮到看不見
  const pct80 = (arr: number[]) => {
    if (arr.length === 0) return 1;
    const sorted = [...arr].sort((a, b) => a - b);
    return sorted[Math.floor(sorted.length * 0.8)] || 1;
  };
  const maxAbs = pct80(data.map(r => Math.abs(r.total_net)));
  const foreignMax = pct80(data.map(r => Math.abs(r.foreign_net)));
  const trustMax = pct80(data.map(r => Math.abs(r.trust_net)));

  const topBuy = data.filter(r => r.total_net > 0).slice(0, 5);
  const topSell = [...data].sort((a, b) => a.total_net - b.total_net).filter(r => r.total_net < 0).slice(0, 5);

  return (
    <div className="flex-1 p-3 md:p-6 overflow-auto">
      <div className="flex items-baseline gap-3 mb-4 flex-wrap">
        <h1 className="text-lg font-bold text-white">💰 資金流向</h1>
        {lastUpdated
          ? <span className="text-xs text-gray-500">籌碼更新：{lastUpdated}</span>
          : null
        }
        <span className="text-xs text-gray-600">每日 16:00 更新（16:00 前顯示昨日資料）</span>
      </div>

      {/* 控制列 */}
      <div className="flex items-center gap-3 mb-4 flex-wrap">
        <div className="flex gap-1">
          {DAYS_OPTIONS.map(o => (
            <button
              key={o.value}
              onClick={() => handleDaysChange(o.value)}
              className={`px-3 py-1 text-xs rounded border transition-colors ${
                days === o.value
                  ? 'bg-[#7c83fd] border-[#7c83fd] text-white'
                  : 'border-[#3a3a5a] text-gray-400 hover:border-[#7c83fd] hover:text-white'
              }`}
            >
              {o.label}
            </button>
          ))}
        </div>
        <button
          onClick={handleFillHistory}
          disabled={syncing || isBeforeChipsTime()}
          className="px-3 py-1 text-xs rounded border border-[#3a3a5a] text-gray-400 hover:border-yellow-500 hover:text-yellow-400 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
          title={isBeforeChipsTime() ? '每日 16:00 後才可補歷史（避免抓到不完整資料）' : '補齊全市場近 20 個交易日三大法人資料（背景執行，約 3-4 小時）'}
        >
          {syncing ? '✅ 已送出...' : isBeforeChipsTime() ? '📥 補歷史（16:00 後開放）' : '📥 補歷史'}
        </button>
      </div>

      {loading ? (
        <div className="text-gray-500 text-sm py-8 text-center">載入中...</div>
      ) : data.length === 0 ? (
        <div className="text-gray-500 text-sm py-8 text-center space-y-1">
          <div>尚無籌碼資料</div>
          <div className="text-xs text-gray-600">
            TWSE 三大法人資料每日約 15:30 發布，系統將於 <span className="text-gray-400">16:00</span> 自動更新
          </div>
          <div className="text-xs text-gray-600">首次使用請於 16:00 後點「📥 補歷史」補齊全市場近 20 個交易日資料</div>
        </div>
      ) : (
        <div className="flex flex-col gap-4">

          {/* 快速摘要 */}
          <div className="grid grid-cols-2 gap-3">
            <div className="bg-[#1a1a2e] border border-green-500/30 rounded-lg p-3">
              <p className="text-xs text-green-400 mb-2">▲ 資金流入族群 Top 5</p>
              {topBuy.map(r => (
                <div key={r.industry} className="flex justify-between text-xs py-0.5">
                  <span className="text-gray-300">{r.industry}</span>
                  <span className="text-green-400 font-mono">+{fmtNet(r.total_net)}</span>
                </div>
              ))}
            </div>
            <div className="bg-[#1a1a2e] border border-red-500/30 rounded-lg p-3">
              <p className="text-xs text-red-400 mb-2">▼ 資金流出族群 Top 5</p>
              {topSell.map(r => (
                <div key={r.industry} className="flex justify-between text-xs py-0.5">
                  <span className="text-gray-300">{r.industry}</span>
                  <span className="text-red-400 font-mono">{fmtNet(r.total_net)}</span>
                </div>
              ))}
            </div>
          </div>

          {/* 完整排名表 */}
          <div className="bg-[#1a1a2e] border border-[#2a2a4a] rounded-lg overflow-hidden">
            <table className="w-full text-sm">
              <thead>
                <tr className="bg-[#2a2a4a] text-gray-400 text-xs">
                  <th className="px-3 py-2 text-left">族群</th>
                  <th className="px-3 py-2 text-left">外資</th>
                  <th className="px-3 py-2 text-left">投信</th>
                  <th className="px-3 py-2 text-left hidden md:table-cell">自營</th>
                  <th className="px-3 py-2 text-left w-48">三大法人合計</th>
                </tr>
              </thead>
              <tbody>
                {data.map(row => (
                  <tr key={row.industry} className="border-t border-[#2a2a4a] hover:bg-[#2a2a4a]/50">
                    <td className="px-3 py-2 text-gray-200 whitespace-nowrap">{row.industry}</td>
                    <td className="px-3 py-2">
                      <span className={`text-xs font-mono ${row.foreign_net >= 0 ? 'text-green-400' : 'text-red-400'}`}>
                        {row.foreign_net >= 0 ? '+' : ''}{fmtNet(row.foreign_net)}
                      </span>
                    </td>
                    <td className="px-3 py-2">
                      <span className={`text-xs font-mono ${row.trust_net >= 0 ? 'text-green-400' : 'text-red-400'}`}>
                        {row.trust_net >= 0 ? '+' : ''}{fmtNet(row.trust_net)}
                      </span>
                    </td>
                    <td className="px-3 py-2 hidden md:table-cell">
                      <span className={`text-xs font-mono ${row.dealer_net >= 0 ? 'text-green-400' : 'text-red-400'}`}>
                        {row.dealer_net >= 0 ? '+' : ''}{fmtNet(row.dealer_net)}
                      </span>
                    </td>
                    <td className="px-3 py-2 min-w-[180px]">
                      <NetBar value={row.total_net} max={maxAbs} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
