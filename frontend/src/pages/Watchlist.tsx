import { useEffect, useState, useRef } from 'react';
import { useNavigate } from 'react-router-dom';
import { watchlistApi } from '../api/client';

interface WatchlistRow {
  symbol: string;
  owner: string;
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

const OWNER_KEY = 'watchlist_owner';

function getStoredOwner(): string {
  return localStorage.getItem(OWNER_KEY) || '';
}

const pct = (v: number | null) => {
  if (v == null) return <span className="text-gray-600">-</span>;
  const cls = v > 0 ? 'text-red-400' : v < 0 ? 'text-green-400' : 'text-gray-400';
  return <span className={cls}>{v > 0 ? '+' : ''}{v.toFixed(2)}%</span>;
};

const net = (v: number | null) => {
  if (v == null) return <span className="text-gray-600">-</span>;
  const cls = v > 0 ? 'text-green-400' : v < 0 ? 'text-red-400' : 'text-gray-500';
  return <span className={cls}>{v > 0 ? '+' : ''}{v.toLocaleString()}</span>;
};

function OwnerSetupModal({ onSave }: { onSave: (name: string) => void }) {
  const [name, setName] = useState('');
  return (
    <div className="fixed inset-0 bg-black/70 z-50 flex items-center justify-center p-4">
      <div className="bg-[#1a1a2e] border border-[#2a2a4a] rounded-xl p-6 w-full max-w-sm shadow-2xl">
        <h2 className="text-white font-bold text-base mb-1">設定你的名稱</h2>
        <p className="text-gray-400 text-xs mb-4">觀察清單會標記你的名稱，所有人可看到彼此的清單</p>
        <input
          type="text"
          value={name}
          onChange={e => setName(e.target.value)}
          onKeyDown={e => e.key === 'Enter' && name.trim() && onSave(name.trim())}
          placeholder="輸入你的名字…"
          maxLength={20}
          autoFocus
          className="w-full bg-[#0f0f1e] border border-[#2a2a4a] rounded-lg px-3 py-2 text-white text-sm placeholder-gray-600 focus:outline-none focus:border-[#7c83fd] mb-3"
        />
        <div className="flex gap-2">
          <button
            disabled={!name.trim()}
            onClick={() => name.trim() && onSave(name.trim())}
            className="flex-1 bg-[#7c83fd] text-white text-sm py-2 rounded-lg hover:opacity-90 disabled:opacity-30 transition-opacity"
          >
            確定
          </button>
          <button
            onClick={() => onSave('訪客')}
            className="flex-1 border border-[#2a2a4a] text-gray-400 text-sm py-2 rounded-lg hover:bg-[#2a2a4a] transition-colors"
          >
            以訪客身份
          </button>
        </div>
      </div>
    </div>
  );
}

export function Watchlist() {
  const [myOwner, setMyOwner] = useState(getStoredOwner);
  const [showSetup, setShowSetup] = useState(false);
  const [activeTab, setActiveTab] = useState<string | null>(null);
  const [owners, setOwners] = useState<string[]>([]);
  const [allItems, setAllItems] = useState<WatchlistRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [editingOwner, setEditingOwner] = useState(false);
  const [newOwnerName, setNewOwnerName] = useState('');
  const editRef = useRef<HTMLInputElement>(null);
  const navigate = useNavigate();

  useEffect(() => {
    if (!myOwner) setShowSetup(true);
  }, [myOwner]);

  const loadAll = async () => {
    setLoading(true);
    try {
      const [items, ownerList] = await Promise.all([
        watchlistApi.get() as Promise<WatchlistRow[]>,
        watchlistApi.getOwners(),
      ]);
      setAllItems(items);
      setOwners(ownerList);
      if (activeTab === null && ownerList.length > 0) {
        setActiveTab(ownerList.includes(myOwner) ? myOwner : ownerList[0]);
      }
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { if (myOwner) loadAll(); }, [myOwner]);

  const handleSetOwner = (name: string) => {
    localStorage.setItem(OWNER_KEY, name);
    setMyOwner(name);
    setShowSetup(false);
  };

  const handleRenameOwner = () => {
    const n = newOwnerName.trim();
    if (!n || n === myOwner) { setEditingOwner(false); return; }
    localStorage.setItem(OWNER_KEY, n);
    setMyOwner(n);
    setEditingOwner(false);
    loadAll();
  };

  const displayedItems = activeTab
    ? allItems.filter(i => i.owner === activeTab)
    : allItems;

  const isMyTab = activeTab === myOwner;

  const toggleSelect = (symbol: string) =>
    setSelected(prev => {
      const next = new Set(prev);
      next.has(symbol) ? next.delete(symbol) : next.add(symbol);
      return next;
    });

  const toggleAll = () =>
    setSelected(prev => prev.size === displayedItems.length ? new Set() : new Set(displayedItems.map(i => i.symbol)));

  const handleRemove = async (symbol: string) => {
    await watchlistApi.remove(symbol, myOwner);
    setAllItems(prev => prev.filter(i => !(i.symbol === symbol && i.owner === myOwner)));
    setSelected(prev => { const n = new Set(prev); n.delete(symbol); return n; });
  };

  const handleBatchDelete = async () => {
    if (selected.size === 0) return;
    if (!confirm(`確定移除選取的 ${selected.size} 支股票？`)) return;
    await watchlistApi.batchDelete(Array.from(selected), myOwner);
    setAllItems(prev => prev.filter(i => !(selected.has(i.symbol) && i.owner === myOwner)));
    setSelected(new Set());
  };

  const handleClearAll = async () => {
    const count = displayedItems.length;
    if (!confirm(`確定清空「${activeTab}」的 ${count} 支觀察清單？`)) return;
    await watchlistApi.clearAll(myOwner);
    setAllItems(prev => prev.filter(i => i.owner !== myOwner));
    setSelected(new Set());
  };

  const allSelected = displayedItems.length > 0 && selected.size === displayedItems.length;

  const allTabs = ['全部', ...owners];

  return (
    <div className="flex-1 p-3 md:p-6 overflow-auto">
      {showSetup && <OwnerSetupModal onSave={handleSetOwner} />}

      {/* Header */}
      <div className="flex items-center justify-between mb-3 flex-wrap gap-2">
        <div className="flex items-center gap-2 flex-wrap">
          <h1 className="text-lg font-bold text-white">⭐ 觀察清單</h1>
          {myOwner && !editingOwner && (
            <span className="text-xs text-gray-500">
              你好，
              <button
                onClick={() => { setEditingOwner(true); setNewOwnerName(myOwner); setTimeout(() => editRef.current?.focus(), 50); }}
                className="text-[#7c83fd] hover:underline ml-0.5"
              >
                {myOwner}
              </button>
            </span>
          )}
          {editingOwner && (
            <span className="flex items-center gap-1">
              <input
                ref={editRef}
                value={newOwnerName}
                onChange={e => setNewOwnerName(e.target.value)}
                onKeyDown={e => e.key === 'Enter' ? handleRenameOwner() : e.key === 'Escape' && setEditingOwner(false)}
                maxLength={20}
                className="bg-[#0f0f1e] border border-[#7c83fd] rounded px-2 py-0.5 text-white text-xs w-24 focus:outline-none"
              />
              <button onClick={handleRenameOwner} className="text-[#7c83fd] text-xs hover:underline">改名</button>
              <button onClick={() => setEditingOwner(false)} className="text-gray-500 text-xs hover:underline">取消</button>
            </span>
          )}
        </div>
        {isMyTab && displayedItems.length > 0 && (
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

      {/* Tabs */}
      {!loading && owners.length > 0 && (
        <div className="flex gap-1 mb-3 overflow-x-auto pb-1">
          {allTabs.map(tab => {
            const count = tab === '全部'
              ? allItems.length
              : allItems.filter(i => i.owner === tab).length;
            const isActive = (tab === '全部' && activeTab === null) || activeTab === tab;
            return (
              <button
                key={tab}
                onClick={() => { setActiveTab(tab === '全部' ? null : tab); setSelected(new Set()); }}
                className={`whitespace-nowrap text-xs px-3 py-1.5 rounded-full transition-colors ${
                  isActive
                    ? 'bg-[#7c83fd] text-white font-medium'
                    : 'bg-[#1a1a2e] border border-[#2a2a4a] text-gray-400 hover:border-[#7c83fd]/50 hover:text-gray-200'
                }`}
              >
                {tab === myOwner ? `${tab} (我)` : tab}
                <span className={`ml-1 ${isActive ? 'text-white/70' : 'text-gray-600'}`}>{count}</span>
              </button>
            );
          })}
          {myOwner && !owners.includes(myOwner) && (
            <span className="text-xs text-gray-600 self-center ml-1">（你的清單是空的）</span>
          )}
        </div>
      )}

      {loading ? (
        <div className="text-gray-400 text-sm">載入中...</div>
      ) : displayedItems.length === 0 ? (
        <div className="text-gray-500 text-sm mt-16 text-center">
          <div className="text-4xl mb-3">⭐</div>
          {activeTab === myOwner || activeTab === null
            ? '觀察清單為空，請從掃描頁或個股頁加入'
            : `${activeTab} 的觀察清單是空的`}
        </div>
      ) : (
        <div className="bg-[#1a1a2e] border border-[#2a2a4a] rounded-lg overflow-hidden">
          <table className="w-full text-xs">
            <thead>
              <tr className="bg-[#2a2a4a] text-gray-400">
                {isMyTab && (
                  <th className="px-3 py-2.5 w-8">
                    <input type="checkbox" checked={allSelected} onChange={toggleAll}
                      className="accent-[#7c83fd] cursor-pointer" />
                  </th>
                )}
                {activeTab === null && <th className="px-3 py-2.5 text-left">持有人</th>}
                <th className="px-3 py-2.5 text-left">股票</th>
                <th className="px-3 py-2.5 text-left">族群</th>
                <th className="px-3 py-2.5 text-right">股價</th>
                <th className="px-3 py-2.5 text-right">漲跌</th>
                <th className="px-3 py-2.5 text-right">成交(張)</th>
                <th className="px-3 py-2.5 text-right">外資(張)</th>
                <th className="px-3 py-2.5 text-right">投信(張)</th>
                <th className="px-3 py-2.5 text-right">自營商(張)</th>
                <th className="px-3 py-2.5 text-right">加入日</th>
                {isMyTab && <th className="px-3 py-2.5 w-8"></th>}
              </tr>
            </thead>
            <tbody>
              {displayedItems.map(item => (
                <tr key={`${item.owner}-${item.symbol}`}
                  onClick={() => navigate(`/stock/${item.symbol}`)}
                  className={`border-t border-[#2a2a4a] cursor-pointer transition-colors ${
                    selected.has(item.symbol) ? 'bg-[#7c83fd]/10' : 'hover:bg-[#2a2a4a]/60'
                  }`}
                >
                  {isMyTab && (
                    <td className="px-3 py-2.5">
                      <input type="checkbox" checked={selected.has(item.symbol)}
                        onClick={e => e.stopPropagation()}
                        onChange={() => toggleSelect(item.symbol)}
                        className="accent-[#7c83fd] cursor-pointer" />
                    </td>
                  )}
                  {activeTab === null && (
                    <td className="px-3 py-2.5">
                      <span className={`text-xs px-2 py-0.5 rounded-full ${
                        item.owner === myOwner
                          ? 'bg-[#7c83fd]/20 text-[#7c83fd]'
                          : 'bg-[#2a2a4a] text-gray-400'
                      }`}>
                        {item.owner}
                      </span>
                    </td>
                  )}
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
                  {isMyTab && (
                    <td className="px-3 py-2.5" onClick={e => e.stopPropagation()}>
                      <button onClick={() => handleRemove(item.symbol)}
                        className="text-gray-600 hover:text-red-400 transition-colors px-1">✕</button>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
