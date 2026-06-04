import { NavLink, Link, useNavigate } from 'react-router-dom';
import { useState } from 'react';
import { syncApi } from '../api/client';
import { StockSearch } from './StockSearch';

export function Sidebar() {
  const navigate = useNavigate();
  const [syncing, setSyncing] = useState(false);
  const [historysyncing, setHistorysyncing] = useState(false);

  const handleSync = async () => {
    setSyncing(true);
    await syncApi.prices();
    setTimeout(() => setSyncing(false), 5000);
  };

  const handleHistorySync = async () => {
    setHistorysyncing(true);
    await syncApi.historyAll();
    setTimeout(() => setHistorysyncing(false), 3000);
  };

  const linkClass = ({ isActive }: { isActive: boolean }) =>
    `block px-3 py-2 rounded-md text-sm cursor-pointer transition-colors ${
      isActive
        ? 'bg-[#2a2a4a] text-white font-semibold'
        : 'text-gray-400 hover:text-white hover:bg-[#2a2a4a]'
    }`;

  return (
    <aside className="w-44 min-h-screen bg-[#1a1a2e] border-r border-[#2a2a4a] flex flex-col p-4 gap-2 flex-shrink-0">
      <button
        onClick={() => navigate('/scanner', { state: { reset: true } })}
        className="text-[#7c83fd] font-bold text-base mb-4 hover:opacity-80 transition-opacity text-left"
      >
        📈 選股工具
      </button>
      <StockSearch />
      <NavLink to="/scanner" className={linkClass}>🔍 全市場掃描</NavLink>
      <NavLink to="/flow" className={linkClass}>💰 資金流向</NavLink>
      <NavLink to="/sectors" className={linkClass}>🔥 強勢族群</NavLink>
      <NavLink to="/watchlist" className={linkClass}>⭐ 觀察清單</NavLink>
      <div className="mt-auto pt-4 border-t border-[#2a2a4a] flex flex-col gap-2">
        <button
          onClick={handleSync}
          disabled={syncing}
          className="w-full bg-[#7c83fd] text-white text-xs py-1.5 rounded-md hover:opacity-90 disabled:opacity-50 transition-opacity"
        >
          {syncing ? '更新中...' : '🔄 手動刷新'}
        </button>
        <button
          onClick={handleHistorySync}
          disabled={historysyncing}
          className="w-full bg-[#2a2a4a] text-gray-300 text-xs py-1.5 rounded-md hover:bg-[#3a3a6a] disabled:opacity-50 transition-colors"
        >
          {historysyncing ? '排程中...' : '📊 補齊全市場歷史'}
        </button>
      </div>
    </aside>
  );
}
