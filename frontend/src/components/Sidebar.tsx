// frontend/src/components/Sidebar.tsx
import { NavLink, useNavigate, useLocation } from 'react-router-dom';
import { useState, useEffect } from 'react';
import { syncApi } from '../api/client';
import { StockSearch } from './StockSearch';

function isAfterClose() {
  const now = new Date();
  const tst = new Date(now.toLocaleString('en-US', { timeZone: 'Asia/Taipei' }));
  return tst.getHours() > 13 || (tst.getHours() === 13 && tst.getMinutes() >= 35);
}

function isAfterChipsRelease() {
  const now = new Date();
  const tst = new Date(now.toLocaleString('en-US', { timeZone: 'Asia/Taipei' }));
  return tst.getHours() >= 16;
}

export function Sidebar() {
  const navigate = useNavigate();
  const location = useLocation();
  const [syncing, setSyncing] = useState(false);
  const [chipsSyncing, setChipsSyncing] = useState(false);
  const [overlayOpen, setOverlayOpen] = useState(false);

  const isStockPage = location.pathname.startsWith('/stock/');

  // 離開 stock 頁面時重置 overlay 狀態
  useEffect(() => {
    if (!isStockPage) setOverlayOpen(false);
  }, [isStockPage]);

  const handleSync = async () => {
    setSyncing(true);
    await syncApi.prices();
    setTimeout(() => setSyncing(false), 5000);
  };

  const handleChipsSync = async () => {
    setChipsSyncing(true);
    await syncApi.chips();
    setTimeout(() => setChipsSyncing(false), 5000);
  };

  const linkClass = ({ isActive }: { isActive: boolean }) =>
    `flex items-center gap-2 px-3 py-2 rounded-md text-sm cursor-pointer transition-colors ${
      isActive
        ? 'bg-[#2a2a4a] text-white font-semibold'
        : 'text-gray-400 hover:text-white hover:bg-[#2a2a4a]'
    }`;

  const NAV_ITEMS = [
    { to: '/scanner',         icon: '🔍', label: '全市場掃描' },
    { to: '/flow',            icon: '💰', label: '資金流向' },
    { to: '/foreign-ratings', icon: '💼', label: '外資評等' },
    { to: '/sectors',         icon: '🔥', label: '強勢族群' },
    { to: '/watchlist',       icon: '⭐', label: '觀察清單' },
    { to: '/global',          icon: '🌐', label: '全球觀測' },
    { to: '/market/focus',    icon: '🗺️', label: '市場焦點' },
    { to: '/calendar',        icon: '📅', label: '台股行事歷' },
  ];

  // ── 收合模式（stock 頁）──
  if (isStockPage) {
    return (
      <>
        {/* 48px icon-only strip */}
        <aside className="w-12 h-screen sticky top-0 bg-[#1a1a2e] border-r border-[#2a2a4a] flex flex-col items-center py-4 gap-3 flex-shrink-0 z-30">
          <button
            onClick={() => setOverlayOpen(true)}
            className="text-gray-400 hover:text-white text-lg leading-none"
            title="展開選單"
          >
            ☰
          </button>
          {NAV_ITEMS.map(item => (
            <NavLink
              key={item.to}
              to={item.to}
              title={item.label}
              className={({ isActive }) =>
                `text-base leading-none ${isActive ? 'text-[#7c83fd]' : 'text-gray-500 hover:text-white'}`
              }
            >
              {item.icon}
            </NavLink>
          ))}
        </aside>

        {/* Overlay backdrop */}
        {overlayOpen && (
          <div
            className="fixed inset-0 z-40"
            onClick={() => setOverlayOpen(false)}
          />
        )}

        {/* Overlay panel */}
        <aside
          aria-hidden={!overlayOpen}
          className="fixed left-0 top-0 h-screen z-50 bg-[#1a1a2e] border-r border-[#2a2a4a] flex flex-col p-4 gap-2 overflow-y-auto"
          style={{
            width: '176px',
            transform: overlayOpen ? 'translateX(0)' : 'translateX(-100%)',
            transition: 'transform 0.22s cubic-bezier(0.4,0,0.2,1)',
          }}
        >
          <div className="flex items-center justify-between mb-2">
            <button
              onClick={() => { navigate('/scanner', { state: { reset: true } }); setOverlayOpen(false); }}
              className="text-[#7c83fd] font-bold text-base hover:opacity-80 transition-opacity text-left"
            >
              📈 選股工具
            </button>
            <button
              onClick={() => setOverlayOpen(false)}
              className="text-gray-500 hover:text-white text-lg leading-none"
            >
              ✕
            </button>
          </div>
          <StockSearch />
          {NAV_ITEMS.map(item => (
            <NavLink
              key={item.to}
              to={item.to}
              onClick={() => setOverlayOpen(false)}
              className={linkClass}
            >
              <span>{item.icon}</span>
              <span>{item.label}</span>
            </NavLink>
          ))}
          <div className="mt-auto pt-4 border-t border-[#2a2a4a] flex flex-col gap-2">
            <button
              onClick={handleSync}
              disabled={syncing || !isAfterClose()}
              title={isAfterClose() ? '立即抓取今日收盤股價（約 30 秒）' : '13:35 收盤後才可手動抓取'}
              className="w-full bg-[#7c83fd] text-white text-xs py-1.5 rounded-md hover:opacity-90 disabled:opacity-50 disabled:cursor-not-allowed transition-opacity"
            >
              {syncing ? '更新中...' : isAfterClose() ? '🔄 手動刷新股價' : '🔄 13:35 後可刷新'}
            </button>
            <button
              onClick={handleChipsSync}
              disabled={chipsSyncing || !isAfterChipsRelease()}
              title={isAfterChipsRelease() ? '立即更新今日三大法人籌碼與資金流向（約 30 秒）' : '16:00 後 TWSE 籌碼才發布，屆時可手動更新'}
              className="w-full bg-[#2a2a4a] text-gray-300 text-xs py-1.5 rounded-md hover:bg-[#3a3a5a] disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
            >
              {chipsSyncing ? '更新中...' : isAfterChipsRelease() ? '📊 手動刷新籌碼' : '📊 16:00 後可刷新籌碼'}
            </button>
          </div>
        </aside>
      </>
    );
  }

  // ── 一般模式（非 stock 頁）—— 原有行為 ──
  return (
    <aside className="w-44 h-screen sticky top-0 bg-[#1a1a2e] border-r border-[#2a2a4a] flex flex-col p-4 gap-2 flex-shrink-0 overflow-y-auto">
      <button
        onClick={() => navigate('/scanner', { state: { reset: true } })}
        className="text-[#7c83fd] font-bold text-base mb-4 hover:opacity-80 transition-opacity text-left"
      >
        📈 選股工具
      </button>
      <StockSearch />
      {NAV_ITEMS.map(item => (
        <NavLink key={item.to} to={item.to} className={linkClass}>
          <span>{item.icon}</span>
          <span>{item.label}</span>
        </NavLink>
      ))}
      <div className="mt-auto pt-4 border-t border-[#2a2a4a] flex flex-col gap-2">
        <button
          onClick={handleSync}
          disabled={syncing || !isAfterClose()}
          title={isAfterClose() ? '立即抓取今日收盤股價（約 30 秒）' : '13:35 收盤後才可手動抓取，排程自動更新於 16:00'}
          className="w-full bg-[#7c83fd] text-white text-xs py-1.5 rounded-md hover:opacity-90 disabled:opacity-50 disabled:cursor-not-allowed transition-opacity"
        >
          {syncing ? '更新中...' : isAfterClose() ? '🔄 手動刷新股價' : '🔄 13:35 後可刷新股價'}
        </button>
        <button
          onClick={handleChipsSync}
          disabled={chipsSyncing || !isAfterChipsRelease()}
          title={isAfterChipsRelease() ? '立即更新今日三大法人籌碼與資金流向（約 30 秒）' : '16:00 後 TWSE 籌碼才發布，屆時可手動更新'}
          className="w-full bg-[#2a2a4a] text-gray-300 text-xs py-1.5 rounded-md hover:bg-[#3a3a5a] disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
        >
          {chipsSyncing ? '更新中...' : isAfterChipsRelease() ? '📊 手動刷新籌碼' : '📊 16:00 後可刷新籌碼'}
        </button>
      </div>
    </aside>
  );
}
