import { useGlobalMarket } from '../hooks/useGlobalMarket';
import type { MarketCard } from '../api/client';

function getChangeColor(pct: number | null): string {
  if (pct === null) return 'text-gray-500';
  return pct >= 0 ? 'text-red-400' : 'text-green-400';
}

function fmt(n: number | null, decimals = 2): string {
  if (n === null) return '--';
  return n.toLocaleString('en-US', { minimumFractionDigits: decimals, maximumFractionDigits: decimals });
}

function fmtPct(n: number | null): string {
  if (n === null) return '--';
  return `${n >= 0 ? '+' : ''}${n.toFixed(2)}%`;
}

interface CardProps {
  card: MarketCard;
  fxStale?: boolean;
}

function MarketCardItem({ card, fxStale = false }: CardProps) {
  return (
    <div className="bg-[#1e1e36] border border-[#2a2a4a] rounded-xl p-4 flex flex-col gap-1">
      <div className="text-xs text-gray-400">{card.name}</div>
      <div className="text-lg font-bold text-white">
        {card.price !== null ? fmt(card.price) : '--'}
      </div>
      <div className={`text-sm font-medium ${getChangeColor(card.change_pct)}`}>
        {fmtPct(card.change_pct)}
      </div>
      {card.adr_premium !== undefined && (
        <div className="flex items-center gap-1 mt-1">
          <span className="text-xs text-gray-400">ADR 溢價</span>
          <span className={`text-xs font-semibold ${getChangeColor(card.adr_premium ?? null)}`}>
            {card.adr_premium !== null ? fmtPct(card.adr_premium) : '--'}
          </span>
          {fxStale && card.adr_premium !== null && (
            <span
              className="text-yellow-400 cursor-help text-xs"
              title="今日即時匯率取得失敗，暫時沿用昨日匯率計算，溢價可能略有偏差"
            >
              ⚠️
            </span>
          )}
        </div>
      )}
    </div>
  );
}

function SkeletonCard() {
  return (
    <div className="bg-[#1e1e36] border border-dashed border-[#2a2a4a] rounded-xl p-4 flex flex-col gap-2 items-center justify-center opacity-50">
      <div className="text-xs text-gray-500">即將推出</div>
    </div>
  );
}

export function GlobalMarket() {
  const { data, loading, countdown, refresh } = useGlobalMarket();

  const fmtCountdown = (s: number) => {
    const m = Math.floor(s / 60).toString().padStart(2, '0');
    const sec = (s % 60).toString().padStart(2, '0');
    return `${m}:${sec}`;
  };

  return (
    <div className="p-4 md:p-6 max-w-5xl mx-auto">
      {/* Header */}
      <div className="flex items-center justify-between mb-6">
        <h1 className="text-xl font-bold text-white">🌐 全球觀測</h1>
        <div className="flex items-center gap-2 text-sm">
          {loading ? (
            <span className="text-gray-400">⟳ 更新中...</span>
          ) : data?.snapshot_mode ? (
            <span className="text-blue-400 text-xs">📸 快照模式・昨收盤</span>
          ) : (
            <button
              onClick={refresh}
              className="flex items-center gap-1 text-gray-400 hover:text-white transition-colors"
            >
              <span>🔄</span>
              <span className="text-xs">{fmtCountdown(countdown)} 後自動刷新</span>
            </button>
          )}
        </div>
      </div>

      {/* Top Row: 三大指數 */}
      <div className="mb-3">
        <div className="text-xs text-gray-500 mb-2 uppercase tracking-wide">美股三大指數</div>
        <div className="grid grid-cols-3 gap-3">
          {data
            ? data.indices.map(c => (
                <MarketCardItem key={c.symbol} card={c} />
              ))
            : [0, 1, 2].map(i => <SkeletonCard key={i} />)
          }
        </div>
      </div>

      {/* Middle Row: 半導體 4 格 */}
      <div className="mb-3">
        <div className="text-xs text-gray-500 mb-2 uppercase tracking-wide">半導體觀測</div>
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
          {data
            ? data.semis.map(c => (
                <MarketCardItem
                  key={c.symbol}
                  card={c}
                  fxStale={data.fx_stale}
                />
              ))
            : [0, 1, 2, 3].map(i => <SkeletonCard key={i} />)
          }
        </div>
      </div>

      {/* Bottom Row: 商品 placeholder */}
      <div>
        <div className="text-xs text-gray-500 mb-2 uppercase tracking-wide">商品觀測</div>
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
          {[0, 1, 2, 3].map(i => <SkeletonCard key={i} />)}
        </div>
      </div>
    </div>
  );
}
