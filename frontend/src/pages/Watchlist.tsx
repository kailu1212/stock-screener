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

export const ACTIVE_LIST_KEY = 'active_watchlist';
const LISTS_KEY = 'watchlist_lists';

function getStoredLists(): string[] {
  try { return JSON.parse(localStorage.getItem(LISTS_KEY) || '[]'); } catch { return []; }
}
function saveStoredLists(lists: string[]) {
  localStorage.setItem(LISTS_KEY, JSON.stringify(lists));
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

export function Watchlist() {
  const [lists, setLists] = useState<string[]>([]);
  const [activeList, setActiveList] = useState<string>(() => localStorage.getItem(ACTIVE_LIST_KEY) || '預設');
  const [allItems, setAllItems] = useState<WatchlistRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [newListName, setNewListName] = useState('');
  const [showNewList, setShowNewList] = useState(false);
  const [renamingList, setRenamingList] = useState<string | null>(null);
  const [renameValue, setRenameValue] = useState('');
  const newListRef = useRef<HTMLInputElement>(null);
  const navigate = useNavigate();

  const loadAll = async () => {
    setLoading(true);
    try {
      const [items, ownerList] = await Promise.all([
        watchlistApi.get() as Promise<WatchlistRow[]>,
        watchlistApi.getOwners(),
      ]);
      setAllItems(items);
      // 合併 localStorage 清單名稱 + 資料庫中有資料的清單
      const stored = getStoredLists();
      const merged = Array.from(new Set([...stored, ...ownerList]));
      const allLists = merged.length > 0 ? merged : ['預設'];
      saveStoredLists(allLists);
      setLists(allLists);
      setActiveList(prev => {
        const active = localStorage.getItem(ACTIVE_LIST_KEY);
        const target = active && allLists.includes(active) ? active : allLists[0];
        localStorage.setItem(ACTIVE_LIST_KEY, target);
        return target;
      });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { loadAll(); }, []);

  const switchList = (name: string) => {
    setActiveList(name);
    localStorage.setItem(ACTIVE_LIST_KEY, name);
    setSelected(new Set());
  };

  const handleCreateList = async () => {
    const name = newListName.trim();
    if (!name || lists.includes(name)) return;
    const next = [...lists, name];
    setLists(next);
    saveStoredLists(next);
    switchList(name);
    setNewListName('');
    setShowNewList(false);
  };

  const handleDeleteList = async (listName: string) => {
    const count = allItems.filter(i => i.owner === listName).length;
    const msg = count > 0
      ? `確定刪除清單「${listName}」及其 ${count} 支股票？`
      : `確定刪除清單「${listName}」？`;
    if (!confirm(msg)) return;
    if (count > 0) await watchlistApi.clearAll(listName);
    const newLists = lists.filter(l => l !== listName);
    const final = newLists.length > 0 ? newLists : ['預設'];
    setLists(final);
    saveStoredLists(final);
    setAllItems(prev => prev.filter(i => i.owner !== listName));
    switchList(final[0]);
  };

  const handleRenameList = async (oldName: string) => {
    const newName = renameValue.trim();
    if (!newName || newName === oldName) { setRenamingList(null); return; }
    // Rename = re-add all items under new name, delete old
    const items = allItems.filter(i => i.owner === oldName);
    for (const item of items) {
      await watchlistApi.add(item.symbol, newName, item.note ?? undefined).catch(() => {});
    }
    await watchlistApi.clearAll(oldName);
    const next = lists.map(l => l === oldName ? newName : l);
    setLists(next);
    saveStoredLists(next);
    setAllItems(prev => prev.map(i => i.owner === oldName ? { ...i, owner: newName } : i));
    if (activeList === oldName) switchList(newName);
    setRenamingList(null);
  };

  const displayedItems = allItems.filter(i => i.owner === activeList);

  const toggleSelect = (symbol: string) =>
    setSelected(prev => {
      const next = new Set(prev);
      next.has(symbol) ? next.delete(symbol) : next.add(symbol);
      return next;
    });

  const toggleAll = () =>
    setSelected(prev => prev.size === displayedItems.length ? new Set() : new Set(displayedItems.map(i => i.symbol)));

  const handleRemove = async (symbol: string) => {
    await watchlistApi.remove(symbol, activeList);
    setAllItems(prev => prev.filter(i => !(i.symbol === symbol && i.owner === activeList)));
    setSelected(prev => { const n = new Set(prev); n.delete(symbol); return n; });
  };

  const handleBatchDelete = async () => {
    if (selected.size === 0) return;
    if (!confirm(`確定從「${activeList}」移除選取的 ${selected.size} 支股票？`)) return;
    await watchlistApi.batchDelete(Array.from(selected), activeList);
    setAllItems(prev => prev.filter(i => !(selected.has(i.symbol) && i.owner === activeList)));
    setSelected(new Set());
  };

  const allSelected = displayedItems.length > 0 && selected.size === displayedItems.length;

  return (
    <div className="flex-1 p-3 md:p-6 overflow-auto">
      {/* Header */}
      <div className="flex items-center justify-between mb-3 flex-wrap gap-2">
        <h1 className="text-lg font-bold text-white">⭐ 觀察清單</h1>
        <div className="flex gap-2">
          {selected.size > 0 && (
            <button onClick={handleBatchDelete}
              className="text-xs px-3 py-1.5 rounded border border-red-500/50 text-red-400 hover:bg-red-500/10 transition-colors">
              移除選取 ({selected.size})
            </button>
          )}
        </div>
      </div>

      {/* List Tabs */}
      <div className="flex items-center gap-1 mb-3 overflow-x-auto pb-1 flex-wrap">
        {lists.map(listName => (
          <div key={listName} className="flex items-center group">
            {renamingList === listName ? (
              <span className="flex items-center gap-1 bg-[#1a1a2e] border border-[#7c83fd] rounded-full px-2 py-1">
                <input
                  autoFocus
                  value={renameValue}
                  onChange={e => setRenameValue(e.target.value)}
                  onKeyDown={e => e.key === 'Enter' ? handleRenameList(listName) : e.key === 'Escape' && setRenamingList(null)}
                  className="bg-transparent text-white text-xs w-20 focus:outline-none"
                  maxLength={20}
                />
                <button onClick={() => handleRenameList(listName)} className="text-[#7c83fd] text-xs">✓</button>
                <button onClick={() => setRenamingList(null)} className="text-gray-500 text-xs">✕</button>
              </span>
            ) : (
              <button
                onClick={() => switchList(listName)}
                onDoubleClick={() => { setRenamingList(listName); setRenameValue(listName); }}
                title="雙擊改名"
                className={`whitespace-nowrap text-xs px-3 py-1.5 rounded-full transition-colors ${
                  activeList === listName
                    ? 'bg-[#7c83fd] text-white font-medium'
                    : 'bg-[#1a1a2e] border border-[#2a2a4a] text-gray-400 hover:border-[#7c83fd]/50 hover:text-gray-200'
                }`}
              >
                {listName}
                <span className={`ml-1 text-[10px] ${activeList === listName ? 'text-white/60' : 'text-gray-600'}`}>
                  {allItems.filter(i => i.owner === listName).length}
                </span>
              </button>
            )}
            {renamingList !== listName && (
              <button
                onClick={() => handleDeleteList(listName)}
                className="ml-0.5 text-gray-700 hover:text-red-400 text-[10px] opacity-0 group-hover:opacity-100 transition-all px-1"
                title="刪除此清單"
              >✕</button>
            )}
          </div>
        ))}

        {/* New list button */}
        {showNewList ? (
          <span className="flex items-center gap-1 bg-[#1a1a2e] border border-[#7c83fd] rounded-full px-2 py-1">
            <input
              ref={newListRef}
              autoFocus
              value={newListName}
              onChange={e => setNewListName(e.target.value)}
              onKeyDown={e => e.key === 'Enter' ? handleCreateList() : e.key === 'Escape' && setShowNewList(false)}
              placeholder="清單名稱"
              className="bg-transparent text-white text-xs w-20 focus:outline-none placeholder-gray-600"
              maxLength={20}
            />
            <button onClick={handleCreateList} className="text-[#7c83fd] text-xs">✓</button>
            <button onClick={() => setShowNewList(false)} className="text-gray-500 text-xs">✕</button>
          </span>
        ) : (
          <button
            onClick={() => setShowNewList(true)}
            className="text-xs px-3 py-1.5 rounded-full border border-dashed border-[#2a2a4a] text-gray-500 hover:border-[#7c83fd]/50 hover:text-gray-300 transition-colors"
          >
            + 新增清單
          </button>
        )}
      </div>

      {loading ? (
        <div className="text-gray-400 text-sm">載入中...</div>
      ) : displayedItems.length === 0 ? (
        <div className="text-gray-500 text-sm mt-16 text-center">
          <div className="text-4xl mb-3">⭐</div>
          「{activeList}」清單是空的，從掃描頁或個股頁加入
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
              {displayedItems.map(item => (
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
                  <td className="px-3 py-2.5 text-right text-white font-semibold">{item.price ?? '-'}</td>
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
