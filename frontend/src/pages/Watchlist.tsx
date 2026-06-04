import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { watchlistApi } from '../api/client';

interface WatchlistRow {
  symbol: string;
  name: string;
  industry: string | null;
  note: string | null;
  added_at: string;
  price: number | null;
  change_pct: number | null;
  volume: number | null;
  foreign_net: number | null;
  trust_net: number | null;
  dealer_net: number | null;
}

const pct = (v: number | null) => {
  if (v == null) return <span className="text-gray-600">-</span>;
  const cls = v > 0 ? 'text-green-400' : v < 0 ? 'text-red-400' : 'text-gray-400';
  return <span className={cls}>{v > 0 ? '+' : ''}{v.toFixed(2)}%</span>;
};

const net = (v: number | null) => {
  if (v == null) return <span className="text-gray-600">-</span>;
  const cls = v > 0 ? 'text-green-400' : v < 0 ? 'text-red-400' : 'text-gray-500';
  return <span className={cls}>{v > 0 ? '+' : ''}{v.toLocaleString()}</span>;
};

export function Watchlist() {
  const [items, setItems] = useState<WatchlistRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const navigate = useNavigate();

  const load = async () => {
    setLoading(true);
    try {
      setItems(await watchlistApi.get() as WatchlistRow[]);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { load(); }, []);

  const toggleSelect = (symbol: string) =>
    setSelected(prev => {
      const next = new Set(prev);
      next.has(symbol) ? next.delete(symbol) : next.add(symbol);
      return next;
    });

  const toggleAll = () =>
    setSelected(prev => prev.size === items.length ? new Set() : new Set(items.map(i => i.symbol)));

  const handleRemove = async (symbol: string) => {
    await watchlistApi.remove(symbol);
    setItems(prev => prev.filter(i => i.symbol !== symbol));
    setSelected(prev => { const n = new Set(prev); n.delete(symbol); return n; });
  };

  const handleBatchDelete = async () => {
    if (selected.size === 0) return;
    if (!confirm(`確定移除選取的 ${selected.size} 支股票？`)) return;
    await watchlistApi.batchDelete(Array.from(selected));
    setItems(prev => prev.filter(i => !selected.has(i.symbol)));
    setSelected(new Set());
  };

  const handleClearAll = async () => {
    if (!confirm(`確定清空全部 ${items.length} 支觀察清單？`)) return;
    await watchlistApi.clearAll();
    setItems([]);
    setSelected(new Set());
  };

  const allSelected = items.length > 0 && selected.size === items.length;

  return (
    <div className="flex-1 p-3 md:p-6 overflow-auto">
      <div className="flex items-center justify-between mb-4 flex-wrap gap-2">
        <h1 className="text-lg font-bold text-white">
          ⭐ 觀察清單
          <span className="ml-2 text-sm font-normal text-gray-400">({items.length} 支)</span>
        </h1>
        {items.length > 0 && (
          <div className="flex gap-2">
            {selected.size > 0 && (
              <button onClick={handleBatchDelete}
                className="text-xs px-3 py-1.5 rounded border border-red-500/50 text-red-400 hover:bg-red-500/10 transition-colors">
                移除選取 ({selected.size})
              </button>
            )}
            <button onClick={handleClearAll}
              className="text-xs px-3 py-1.5 rounded border border-red-500/30 text-red-500 hover:bg-red-500/10 transition-colors">
              全部清空
            </button>
          </div>
        )}
      </div>

      {loading ? (
        <div className="text-gray-400 text-sm">載入中...</div>
      ) : items.length === 0 ? (
        <div className="text-gray-500 text-sm mt-16 text-center">
          <div className="text-4xl mb-3">⭐</div>
          觀察清單為空，請從掃描頁或個股頁加入
        </div>
      ) : (
        <div className="bg-[#1a1a2e] border border-[#2a2a4a] rounded-lg overflow-hidden">
          <table className="w-full text-xs">
            <thead>
              <tr className="bg-[#2a2a4a] text-gray-400">
                <th className="px-3 py-2.5 w-8">
                  <input type="checkbox" checked={allSelected} onChange={toggleAll}
                    className="accent-[#7c83fd] cursor-pointer" />
                </th>
                <th className="px-3 py-2.5 text-left">股票</th>
                <th className="px-3 py-2.5 text-left">族群</th>
                <th className="px-3 py-2.5 text-right">股價</th>
                <th className="px-3 py-2.5 text-right">漲跌</th>
                <th className="px-3 py-2.5 text-right">成交(張)</th>
                <th className="px-3 py-2.5 text-right">外資(張)</th>
                <th className="px-3 py-2.5 text-right">投信(張)</th>
                <th className="px-3 py-2.5 text-right">自營商(張)</th>
                <th className="px-3 py-2.5 text-right">加入日</th>
                <th className="px-3 py-2.5 w-8"></th>
              </tr>
            </thead>
            <tbody>
              {items.map(item => (
                <tr key={item.symbol}
                  onClick={() => navigate(`/stock/${item.symbol}`)}
                  className={`border-t border-[#2a2a4a] cursor-pointer transition-colors ${
                    selected.has(item.symbol) ? 'bg-[#7c83fd]/10' : 'hover:bg-[#2a2a4a]/60'
                  }`}
                >
                  <td className="px-3 py-2.5">
                    <input type="checkbox" checked={selected.has(item.symbol)}
                      onClick={e => e.stopPropagation()}
                      onChange={() => toggleSelect(item.symbol)}
                      className="accent-[#7c83fd] cursor-pointer" />
                  </td>
                  <td className="px-3 py-2.5">
                    <div className="flex flex-col">
                      <span className="text-[#7c83fd] font-mono font-semibold">{item.symbol}</span>
                      <span className="text-gray-300">{item.name}</span>
                    </div>
                  </td>
                  <td className="px-3 py-2.5">
                    <span className="text-xs text-gray-400">{item.industry ?? '-'}</span>
                  </td>
                  <td className="px-3 py-2.5 text-right text-white font-semibold">
                    {item.price ?? '-'}
                  </td>
                  <td className="px-3 py-2.5 text-right">{pct(item.change_pct)}</td>
                  <td className="px-3 py-2.5 text-right text-gray-300">
                    {item.volume != null ? item.volume.toLocaleString() : '-'}
                  </td>
                  <td className="px-3 py-2.5 text-right">{net(item.foreign_net)}</td>
                  <td className="px-3 py-2.5 text-right">{net(item.trust_net)}</td>
                  <td className="px-3 py-2.5 text-right">{net(item.dealer_net)}</td>
                  <td className="px-3 py-2.5 text-right text-gray-500">
                    {new Date(item.added_at).toLocaleDateString('zh-TW', { month: '2-digit', day: '2-digit' })}
                  </td>
                  <td className="px-3 py-2.5" onClick={e => e.stopPropagation()}>
                    <button onClick={() => handleRemove(item.symbol)}
                      className="text-gray-600 hover:text-red-400 transition-colors px-1">✕</button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
