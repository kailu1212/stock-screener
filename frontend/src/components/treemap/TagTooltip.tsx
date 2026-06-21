import type { TreemapTag } from '../../types/treemap';

function fmtPct(v: number | null): string {
  if (v == null) return '-';
  return `${v >= 0 ? '+' : ''}${v.toFixed(2)}%`;
}

function pctColor(v: number | null): string {
  if (v == null) return 'text-gray-500';
  return v >= 0 ? 'text-red-400' : 'text-green-400';
}

function fmtMarketCap(億元: number): string {
  // total_market_cap 後端單位是「億元」（Phase 2 Global Constraint）
  if (億元 >= 10000) return `${(億元 / 10000).toFixed(2)} 兆`;
  return `${億元.toFixed(0)} 億`;
}

interface TagTooltipProps {
  tag: TreemapTag;
}

export function TagTooltip({ tag }: TagTooltipProps) {
  return (
    <div className="bg-[#0f0f1e] border border-[#2a2a4a] rounded-md px-3 py-2 shadow-2xl pointer-events-none min-w-[220px]">
      <div className="text-sm font-semibold text-white mb-1">{tag.tag}</div>
      <div className="text-[11px] text-gray-400 leading-5">
        <div>成員：{tag.member_count} 檔</div>
        <div>市值：{fmtMarketCap(tag.total_market_cap)}</div>
        <div>
          漲跌：<span className={pctColor(tag.return_pct)}>{fmtPct(tag.return_pct)}</span>
        </div>
      </div>
      {tag.top_holdings.length > 0 && (
        <div className="mt-2 pt-2 border-t border-[#2a2a4a]">
          <div className="text-[10px] text-gray-500 mb-1">Top 持股</div>
          {tag.top_holdings.map(h => (
            <div key={h.symbol} className="flex justify-between text-[11px] text-gray-300 leading-5">
              <span>
                <span className="font-mono text-[#7c83fd]">{h.symbol}</span>
                <span className="ml-1">{h.name}</span>
              </span>
              <span className="flex gap-2">
                <span className="text-gray-500">{(h.weight * 100).toFixed(1)}%</span>
                <span className={pctColor(h.return_pct)}>{fmtPct(h.return_pct)}</span>
              </span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
