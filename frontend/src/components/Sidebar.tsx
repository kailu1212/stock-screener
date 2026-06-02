import { NavLink } from 'react-router-dom';
import { useState } from 'react';
import { syncApi } from '../api/client';

export function Sidebar() {
  const [syncing, setSyncing] = useState(false);

  const handleSync = async () => {
    setSyncing(true);
    await syncApi.trigger();
    setTimeout(() => setSyncing(false), 3000);
  };

  const linkClass = ({ isActive }: { isActive: boolean }) =>
    `block px-3 py-2 rounded-md text-sm cursor-pointer transition-colors ${
      isActive
        ? 'bg-[#2a2a4a] text-white font-semibold'
        : 'text-gray-400 hover:text-white hover:bg-[#2a2a4a]'
    }`;

  return (
    <aside className="w-44 min-h-screen bg-[#1a1a2e] border-r border-[#2a2a4a] flex flex-col p-4 gap-2 flex-shrink-0">
      <div className="text-[#7c83fd] font-bold text-base mb-4">📈 選股工具</div>
      <NavLink to="/scanner" className={linkClass}>🔍 全市場掃描</NavLink>
      <NavLink to="/watchlist" className={linkClass}>⭐ 觀察清單</NavLink>
      <div className="mt-auto pt-4 border-t border-[#2a2a4a]">
        <button
          onClick={handleSync}
          disabled={syncing}
          className="w-full bg-[#7c83fd] text-white text-xs py-1.5 rounded-md hover:opacity-90 disabled:opacity-50 transition-opacity"
        >
          {syncing ? '更新中...' : '🔄 手動刷新'}
        </button>
      </div>
    </aside>
  );
}
