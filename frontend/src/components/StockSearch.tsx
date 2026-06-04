import { useState, useRef, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { stocksApi, type StockSearchResult } from '../api/client';

export function StockSearch() {
  const [query, setQuery] = useState('');
  const [results, setResults] = useState<StockSearchResult[]>([]);
  const [open, setOpen] = useState(false);
  const [loading, setLoading] = useState(false);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const containerRef = useRef<HTMLDivElement>(null);
  const navigate = useNavigate();

  useEffect(() => {
    const handleClick = (e: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    };
    document.addEventListener('mousedown', handleClick);
    return () => document.removeEventListener('mousedown', handleClick);
  }, []);

  const handleChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const q = e.target.value;
    setQuery(q);
    if (timer.current) clearTimeout(timer.current);
    if (!q.trim()) { setResults([]); setOpen(false); return; }
    timer.current = setTimeout(async () => {
      setLoading(true);
      try {
        const data = await stocksApi.search(q.trim());
        setResults(data);
        setOpen(true);
      } finally {
        setLoading(false);
      }
    }, 250);
  };

  const handleSelect = (symbol: string) => {
    setQuery('');
    setResults([]);
    setOpen(false);
    navigate(`/stock/${symbol}`, { state: { from: 'search' } });
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && results.length > 0) {
      handleSelect(results[0].symbol);
    }
  };

  return (
    <div ref={containerRef} className="relative">
      <input
        type="text"
        value={query}
        onChange={handleChange}
        onKeyDown={handleKeyDown}
        placeholder="輸入代碼或名稱..."
        className="w-full bg-[#0f0f1e] border border-[#2a2a4a] rounded px-3 py-1.5 text-xs text-white placeholder-gray-600 focus:outline-none focus:border-[#7c83fd]"
      />
      {loading && (
        <div className="absolute right-2 top-1/2 -translate-y-1/2 text-gray-500 text-xs">⋯</div>
      )}
      {open && results.length > 0 && (
        <div className="absolute top-full left-0 right-0 mt-1 bg-[#1a1a2e] border border-[#2a2a4a] rounded shadow-lg z-50 max-h-60 overflow-y-auto">
          {results.map(r => (
            <button
              key={r.symbol}
              onClick={() => handleSelect(r.symbol)}
              className="w-full text-left px-3 py-2 text-xs hover:bg-[#2a2a4a] flex justify-between items-center gap-2"
            >
              <span className="text-[#7c83fd] font-mono">{r.symbol}</span>
              <span className="text-white flex-1">{r.name}</span>
              {r.sector && <span className="text-gray-500 truncate max-w-[80px]">{r.sector}</span>}
            </button>
          ))}
        </div>
      )}
      {open && results.length === 0 && !loading && query && (
        <div className="absolute top-full left-0 right-0 mt-1 bg-[#1a1a2e] border border-[#2a2a4a] rounded p-2 text-xs text-gray-500 z-50">
          找不到「{query}」
        </div>
      )}
    </div>
  );
}
