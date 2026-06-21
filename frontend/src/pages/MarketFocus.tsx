import { useState, useEffect } from 'react';
import { treemapApi } from '../api/treemap';
import type { TreemapResponse } from '../types/treemap';

export function MarketFocus() {
  const [data, setData] = useState<TreemapResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    treemapApi
      .getTreemap('1d')
      .then(setData)
      .catch(e => setError(e?.message ?? 'fetch failed'));
  }, []);

  if (error) return <div className="p-4 text-red-400">載入失敗：{error}</div>;
  if (!data) return <div className="p-4 text-gray-400">載入中…</div>;

  return (
    <div className="p-4 h-full overflow-auto">
      <h1 className="text-xl font-bold text-white mb-4">市場焦點（骨架版）</h1>
      <div className="text-xs text-gray-500 mb-3">as_of: {data.as_of}　period: {data.period}　tags: {data.tags.length}</div>
      <ul className="space-y-1">
        {data.tags.slice(0, 20).map(t => (
          <li key={t.tag} className="text-sm text-gray-300">
            <span className="font-mono text-[#7c83fd]">{t.tag}</span>
            <span className="text-gray-500 ml-2">成員 {t.member_count}</span>
            <span className={`ml-2 ${t.return_pct == null ? 'text-gray-500' : t.return_pct >= 0 ? 'text-red-400' : 'text-green-400'}`}>
              {t.return_pct == null ? '-' : `${t.return_pct >= 0 ? '+' : ''}${t.return_pct.toFixed(2)}%`}
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}
