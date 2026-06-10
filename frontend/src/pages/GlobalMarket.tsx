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
  adrPremium5ma?: number | null;
}

function MarketCardItem({ card, fxStale = false, adrPremium5ma }: CardProps) {
  return (
    <div className="bg-[#1e1e36] border border-[#2a2a4a] rounded-xl p-4 flex flex-col gap-1">
      <div className="text-xs text-gray-400">{card.name}</div>
      <div className="text-lg font-bold text-white">
        {card.price !== null ? fmt(card.price) : '--'}
      </div>
      <div className="flex items-center gap-1">
        <span className={`text-sm font-medium ${getChangeColor(card.change_pct)}`}>
          {fmtPct(card.change_pct)}
        </span>
        {card.change_5d != null && (
          <span className="text-[11px] text-gray-500 ml-auto">
            5日 <span className={`font-medium ${getChangeColor(card.change_5d)}`}>{fmtPct(card.change_5d)}</span>
          </span>
        )}
      </div>
      {card.adr_premium != null && (
        <div className="flex items-center gap-1 mt-1 flex-wrap">
          <span className="text-xs text-gray-400">ADR 溢價</span>
          <span className={`text-xs font-semibold ${getChangeColor(card.adr_premium)}`}>
            {fmtPct(card.adr_premium)}
          </span>
          {fxStale && (
            <span className="text-yellow-400 cursor-help text-xs" title="今日匯率取得失敗，沿用昨日">⚠️</span>
          )}
          {adrPremium5ma != null && (
            <span className="text-[11px] text-gray-500 ml-auto">
              5MA <span className={getChangeColor(adrPremium5ma)}>{fmtPct(adrPremium5ma)}</span>
            </span>
          )}
        </div>
      )}
    </div>
  );
}

function LoadingCard() {
  return (
    <div className="bg-[#1e1e36] border border-[#2a2a4a] rounded-xl p-4 flex flex-col gap-2 animate-pulse">
      <div className="h-3 bg-[#2a2a4a] rounded w-16" />
      <div className="h-7 bg-[#2a2a4a] rounded w-24" />
      <div className="h-4 bg-[#2a2a4a] rounded w-14" />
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
        <div className="flex flex-col items-end gap-1">
          <div className="flex items-center gap-2 text-sm">
            {loading ? (
              <span className="text-gray-400">⟳ 更新中...</span>
            ) : data?.snapshot_mode ? (
              <span className="text-blue-400 text-xs">📸 快照模式・昨收盤</span>
            ) : data && !data.indices.length ? (
              <span className="text-yellow-500 text-xs">⏳ 資料建立中，{fmtCountdown(countdown)} 後重試</span>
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
          {data?.fx_usdtwd != null && (
            <div className="flex items-center gap-1">
              <span className="text-xs text-gray-500">USD/TWD（台銀中間價）</span>
              <span className="text-xs font-mono text-gray-300">{fmt(data.fx_usdtwd, 4)}</span>
              {data.fx_stale && (
                <span className="text-yellow-400 text-xs" title="今日匯率取得失敗，沿用昨日">⚠️</span>
              )}
            </div>
          )}
        </div>
      </div>

      {/* Top Row: 三大指數 */}
      <div className="mb-3">
        <div className="text-xs text-gray-500 mb-2 uppercase tracking-wide">美股三大指數</div>
        <div className="grid grid-cols-3 gap-3">
          {data?.indices.length
            ? data.indices.map(c => (
                <MarketCardItem key={c.symbol} card={c} />
              ))
            : [0, 1, 2].map(i => <LoadingCard key={i} />)
          }
        </div>
      </div>

      {/* Middle Row: 半導體 4 格 */}
      <div className="mb-3">
        <div className="text-xs text-gray-500 mb-2 uppercase tracking-wide">半導體觀測</div>
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
          {data?.semis.length
            ? data.semis.map(c => (
                <MarketCardItem
                  key={c.symbol}
                  card={c}
                  fxStale={data.fx_stale}
                  adrPremium5ma={c.symbol === 'TSM' ? data.adr_premium_5ma : undefined}
                />
              ))
            : [0, 1, 2, 3].map(i => <LoadingCard key={i} />)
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
