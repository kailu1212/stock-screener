import type { TechnicalScore } from '../../api/client';

interface Props {
  data: TechnicalScore | null;
  loading: boolean;
}

const MA_TREND_LABEL: Record<string, { text: string; cls: string }> = {
  BULL_ALIGN:    { text: '多頭排列',   cls: 'text-green-400' },
  BULL_PULLBACK: { text: '多頭拉回',   cls: 'text-yellow-400' },
  BEAR_ALIGN:    { text: '空頭排列',   cls: 'text-red-400' },
  CONSOLIDATION: { text: '均線糾結',   cls: 'text-orange-400' },
};

const RSI_LABEL = (rsi: number): { text: string; cls: string } => {
  if (rsi <= 30) return { text: '嚴重超賣', cls: 'text-green-400' };
  if (rsi <= 45) return { text: '偏弱',     cls: 'text-red-400' };
  if (rsi <= 55) return { text: '中性',     cls: 'text-gray-400' };
  if (rsi <= 70) return { text: '偏強',     cls: 'text-yellow-400' };
  return { text: '超買警戒', cls: 'text-red-400' };
};

const RSI_MOMENTUM_ICON: Record<string, string> = {
  RSI_MOMENTUM_UP:   '▲',
  RSI_MOMENTUM_DOWN: '▼',
  RSI_FLAT:          '─',
};

const KD_SIGNAL_BADGE: Record<string, { text: string; cls: string }> = {
  GOLDEN_CROSS: { text: '黃金交叉', cls: 'text-green-400 bg-green-400/10' },
  DEATH_CROSS:  { text: '死亡交叉', cls: 'text-red-400 bg-red-400/10' },
};

export function TechnicalScoreCard({ data, loading }: Props) {
  if (loading) return <div className="h-36 bg-[#1a1a2e] rounded-xl animate-pulse" />;
  if (!data) return null;

  const scoreColor =
    data.score !== null && data.score >= 70 ? 'text-green-400' :
    data.score !== null && data.score >= 40 ? 'text-yellow-400' :
    'text-red-400';

  const ind = data.indicators ?? {};
  const maTrend  = ind.ma_trend  ? MA_TREND_LABEL[ind.ma_trend]  : null;
  const rsiLabel = ind.rsi != null ? RSI_LABEL(ind.rsi)          : null;
  const rsiIcon  = ind.rsi_signal ? RSI_MOMENTUM_ICON[ind.rsi_signal] : '';
  const kdBadge  = ind.kd_signal && ind.kd_signal !== 'NONE' ? KD_SIGNAL_BADGE[ind.kd_signal] : null;

  return (
    <div className="bg-[#1a1a2e] rounded-xl p-5 space-y-3">
      <div className="flex items-center justify-between">
        <span className="text-sm font-semibold text-gray-300">技術面</span>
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

      {data.score !== null && (
        <div className="space-y-1.5 border-t border-[#2a2a4a] pt-2">
          {/* KD */}
          <div className="flex items-center justify-between text-[11px]">
            <span className="text-gray-500">KD</span>
            <div className="flex items-center gap-1.5">
              <span className="text-gray-300 font-mono">{ind.k} / {ind.d}</span>
              {kdBadge && (
                <span className={`px-1.5 py-0.5 rounded text-[10px] font-semibold ${kdBadge.cls}`}>
                  {kdBadge.text}
                </span>
              )}
            </div>
          </div>

          {/* RSI */}
          {rsiLabel && (
            <div className="flex items-center justify-between text-[11px]">
              <span className="text-gray-500">RSI</span>
              <div className="flex items-center gap-1.5">
                <span className="text-gray-300 font-mono">{ind.rsi}</span>
                <span className={`${rsiLabel.cls} font-semibold`}>{rsiLabel.text}</span>
                <span className={
                  rsiIcon === '▲' ? 'text-green-400 text-[10px]' :
                  rsiIcon === '▼' ? 'text-red-400 text-[10px]' :
                  'text-gray-500 text-[10px]'
                }>{rsiIcon}</span>
              </div>
            </div>
          )}

          {/* MA Trend */}
          {maTrend && (
            <div className="flex items-center justify-between text-[11px]">
              <span className="text-gray-500">MA20/60</span>
              <span className={`font-semibold ${maTrend.cls}`}>{maTrend.text}</span>
            </div>
          )}

          {/* Volume */}
          {ind.volume_today != null && (
            <div className="flex items-center justify-between text-[11px]">
              <span className="text-gray-500">成交量</span>
              <span className="text-gray-300 font-mono">{ind.volume_today.toLocaleString()} 張</span>
            </div>
          )}
          {ind.volume_ratio != null && (
            <div className="flex items-center justify-between text-[11px]">
              <span className="text-gray-500">量比</span>
              <span className={`font-mono font-semibold ${
                ind.volume_ratio >= 2 ? 'text-yellow-400' :
                ind.volume_ratio >= 1.5 ? 'text-yellow-300' : 'text-white'
              }`}>{ind.volume_ratio.toFixed(2)}x</span>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
