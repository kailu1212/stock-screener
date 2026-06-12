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

function lotColor(val: number): string {
  if (val > 0) return 'text-green-400';
  if (val < 0) return 'text-red-400';
  return 'text-gray-400';
}

const MARGIN_SIGNAL_BADGE: Record<string, { text: string; cls: string }> = {
  CLEAN_CHIPS:    { text: '籌碼乾淨', cls: 'text-green-400 bg-green-400/10' },
  MARGIN_PILE_UP: { text: '散戶攤平', cls: 'text-red-400 bg-red-400/10' },
};

export function ChipsScoreCard({ data, loading }: Props) {
  if (loading) return <div className="h-32 bg-[#1a1a2e] rounded-xl animate-pulse" />;
  if (!data) return null;

  const scoreColor =
    data.score !== null && data.score >= 70 ? 'text-green-400' :
    data.score !== null && data.score >= 40 ? 'text-yellow-400' :
    'text-red-400';

  const ind = data.indicators;
  const marginBadge = ind?.margin_signal && MARGIN_SIGNAL_BADGE[ind.margin_signal]
    ? MARGIN_SIGNAL_BADGE[ind.margin_signal]
    : null;

  return (
    <div className="bg-[#1a1a2e] rounded-xl p-4 space-y-3">
      <div className="flex items-center justify-between">
        <span className="text-sm font-semibold text-gray-300">籌碼面</span>
        {data.score !== null
          ? <span className={`text-3xl font-bold ${scoreColor}`}>{data.score}</span>
          : <span className="text-gray-500 text-sm">—</span>}
      </div>

      {data.reasons.length > 0 && (
        <ul className="space-y-1">
          {data.reasons.map((r, i) => (
            <li key={i} className="text-[11px] text-gray-400 leading-snug">• {r}</li>
          ))}
        </ul>
      )}

      {ind && (
        <div className="space-y-1.5 border-t border-[#2a2a4a] pt-2">
          {/* 外資 */}
          {ind.foreign_5d != null && (
            <div className="flex items-center justify-between text-[11px]">
              <span className="text-gray-500">外資 5日</span>
              <span className={`font-mono font-semibold ${lotColor(ind.foreign_5d)}`}>
                {fmtLots(ind.foreign_5d)} 張
              </span>
            </div>
          )}

          {/* 投信 */}
          {ind.trust_5d != null && (
            <div className="flex items-center justify-between text-[11px]">
              <span className="text-gray-500">投信 5日</span>
              <span className={`font-mono font-semibold ${lotColor(ind.trust_5d)}`}>
                {fmtLots(ind.trust_5d)} 張
              </span>
            </div>
          )}

          {/* 融資 */}
          {ind.margin_change_pct != null && (
            <div className="flex items-center justify-between text-[11px]">
              <span className="text-gray-500">融資 5日</span>
              <div className="flex items-center gap-1.5">
                <span className={`font-mono font-semibold ${lotColor(-ind.margin_change_pct)}`}>
                  {ind.margin_change_pct > 0 ? '+' : ''}{ind.margin_change_pct}%
                </span>
                {marginBadge && (
                  <span className={`px-1.5 py-0.5 rounded text-[10px] font-semibold ${marginBadge.cls}`}>
                    {marginBadge.text}
                  </span>
                )}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
