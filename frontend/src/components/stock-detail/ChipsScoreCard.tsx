import type { ChipsScore } from '../../api/client';

interface Props {
  data: ChipsScore | null;
  loading: boolean;
}

function fmtLots(lots: number): string {
  const sign = lots >= 0 ? '+' : '';
  if (Math.abs(lots) >= 10000) return `${sign}${(lots / 1000).toFixed(1)}k`;
  return `${sign}${lots.toLocaleString()}`;
}

function dotColor(val: number): string {
  if (val > 0) return '🟢';
  if (val < 0) return '🔴';
  return '⚪';
}

function marginDot(pct: number): string {
  if (pct > 5)  return '🔴';
  if (pct < -5) return '🟢';
  return '🟡';
}

function marginLabel(pct: number, signal: string): string {
  if (signal === 'CLEAN_CHIPS')    return '籌碼乾淨';
  if (signal === 'MARGIN_PILE_UP') return '散戶攤平';
  if (pct > 5)  return '過熱';
  if (pct < -5) return '快速去化';
  return '';
}

function marginTrend(pct: number): string {
  if (pct > 0) return '📈';
  if (pct < 0) return '📉';
  return '';
}

export function ChipsScoreCard({ data, loading }: Props) {
  if (loading) return <div className="h-40 bg-[#1a1a2e] rounded-xl animate-pulse" />;
  if (!data) return null;

  const scoreColor =
    data.score !== null && data.score >= 70 ? 'text-green-400' :
    data.score !== null && data.score >= 40 ? 'text-yellow-400' :
    'text-red-400';

  const ind = data.indicators;

  return (
    <div className="bg-[#1a1a2e] rounded-xl p-5 space-y-3">
      {/* Header */}
      <div className="flex items-center justify-between">
        <span className="text-sm font-semibold text-gray-300">籌碼面</span>
        {data.score !== null
          ? <span className={`text-3xl font-bold ${scoreColor}`}>{data.score}</span>
          : <span className="text-gray-500 text-sm">—</span>}
      </div>

      {/* Data rows */}
      {ind && (
        <div className="space-y-1">
          <div className="text-[10px] text-gray-500 font-semibold tracking-wide mb-1">
            📊 5日三大法人鎖碼（本週累積）
          </div>
          <div className="border-t border-[#2a2a4a]" />

          {/* 外資 */}
          {ind.foreign_5d != null && (
            <div className="flex items-center justify-between text-[11px] py-0.5">
              <span className="text-gray-400">
                {dotColor(ind.foreign_5d)} 外資 5D
              </span>
              <span className={`font-mono font-semibold ${ind.foreign_5d >= 0 ? 'text-green-400' : 'text-red-400'}`}>
                {fmtLots(ind.foreign_5d)} 張
              </span>
            </div>
          )}

          {/* 投信 */}
          {ind.trust_5d != null && (
            <div className="flex items-center justify-between text-[11px] py-0.5">
              <span className="text-gray-400">
                {dotColor(ind.trust_5d)} 投信 5D
              </span>
              <span className={`font-mono font-semibold ${ind.trust_5d >= 0 ? 'text-green-400' : 'text-red-400'}`}>
                {fmtLots(ind.trust_5d)} 張
              </span>
            </div>
          )}

          {/* 自營（純顯示，不計分）*/}
          {ind.dealer_5d != null && (
            <div className="flex items-center justify-between text-[11px] py-0.5">
              <span className="text-gray-400">
                {dotColor(ind.dealer_5d)} 自營 5D
              </span>
              <span className={`font-mono font-semibold ${ind.dealer_5d >= 0 ? 'text-green-400' : 'text-red-400'}`}>
                {fmtLots(ind.dealer_5d)} 張
              </span>
            </div>
          )}

          {/* 融資 */}
          {ind.margin_change_pct != null && (
            <div className="flex items-center justify-between text-[11px] py-0.5">
              <span className="text-gray-400">
                {marginDot(ind.margin_change_pct)} 融資 5D
              </span>
              <span className={`font-mono font-semibold flex items-center gap-1 ${
                ind.margin_change_pct > 5 ? 'text-red-400' :
                ind.margin_change_pct < -5 ? 'text-green-400' :
                'text-yellow-400'
              }`}>
                {ind.margin_change_pct > 0 ? '+' : ''}{ind.margin_change_pct}%
                {marginTrend(ind.margin_change_pct)}
                {marginLabel(ind.margin_change_pct, ind.margin_signal ?? '') && (
                  <span className="text-[10px] opacity-80">
                    （{marginLabel(ind.margin_change_pct, ind.margin_signal ?? '')}）
                  </span>
                )}
              </span>
            </div>
          )}

          <div className="border-t border-[#2a2a4a]" />
        </div>
      )}

      {/* Summary reasons */}
      {data.reasons.length > 0 && (
        <div className="text-[10px] text-gray-400 leading-relaxed space-y-0.5">
          <div>💡 {data.reasons.join('；')}</div>
          <div className="text-gray-600">※ 自營商僅供趨勢觀測，不計入分數權重。</div>
        </div>
      )}
    </div>
  );
}
