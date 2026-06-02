import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { watchlistApi } from '../api/client';
import type { WatchlistItem } from '../types/stock';

export function Watchlist() {
  const [items, setItems] = useState<WatchlistItem[]>([]);
  const [loading, setLoading] = useState(true);
  const navigate = useNavigate();

  const load = async () => {
    setLoading(true);
    try {
      const data = await watchlistApi.get();
      setItems(data);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { load(); }, []);

  const handleRemove = async (symbol: string) => {
    if (!confirm(`確定移除 ${symbol}？`)) return;
    try {
      await watchlistApi.remove(symbol);
      setItems(prev => prev.filter(i => i.symbol !== symbol));
    } catch {
      alert('移除失敗，請稍後再試');
    }
  };

  return (
    <div className="flex-1 p-6 overflow-auto">
      <h1 className="text-lg font-bold text-white mb-4">⭐ 觀察清單</h1>

      {loading ? (
        <div className="text-gray-400 text-sm">載入中...</div>
      ) : items.length === 0 ? (
        <div className="text-gray-500 text-sm mt-8 text-center">
          觀察清單為空，請從掃描頁加入股票
        </div>
      ) : (
        <div className="bg-surface border border-border rounded-lg overflow-hidden">
          <table className="w-full text-sm">
            <thead>
              <tr className="bg-border text-gray-400 text-xs">
                <th className="px-4 py-2 text-left">代號</th>
                <th className="px-4 py-2 text-left">備註</th>
                <th className="px-4 py-2 text-left">加入時間</th>
                <th className="px-4 py-2 text-left">操作</th>
              </tr>
            </thead>
            <tbody>
              {items.map(item => (
                <tr key={item.symbol} className="border-t border-border hover:bg-border/50 transition-colors">
                  <td className="px-4 py-2">
                    <button
                      className="text-accent hover:underline font-mono"
                      onClick={() => navigate(`/stock/${item.symbol}`)}
                    >
                      {item.symbol}
                    </button>
                  </td>
                  <td className="px-4 py-2 text-gray-400">{item.note || '-'}</td>
                  <td className="px-4 py-2 text-gray-400 text-xs">
                    {new Date(item.added_at).toLocaleDateString('zh-TW')}
                  </td>
                  <td className="px-4 py-2">
                    <button
                      className="text-xs text-red-400 hover:text-red-300 border border-red-400/30 px-2 py-0.5 rounded"
                      onClick={() => handleRemove(item.symbol)}
                    >
                      移除
                    </button>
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
