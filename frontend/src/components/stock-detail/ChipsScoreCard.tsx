import type { ChipsScore, ChipsDailyEntry } from '../../api/client';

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

function valColor(val: number): string {
  if (val > 0) return 'text-green-400';
  if (val < 0) return 'text-red-400';
  return 'text-gray-500';
}

function MiniBars({ values }: { values: number[] }) {
  const maxAbs = Math.max(1, ...values.map(Math.abs));
  const BAR_W = 5;
  const GAP = 2;
  const MAX_H = 7;
  const totalW = values.length * BAR_W + (values.length - 1) * GAP;
  return (
    <svg width={totalW} height={MAX_H * 2 + 1} className="shrink-0" aria-hidden>
      <line x1={0} y1={MAX_H} x2={totalW} y2={MAX_H} stroke="#374151" strokeWidth={0.5} />
      {values.map((v, i) => {
        const h = Math.max(1, Math.round((Math.abs(v) / maxAbs) * MAX_H));
        const isPos = v > 0;
        const isNeg = v < 0;
        const y = isPos ? MAX_H - h : MAX_H;
        const fill = isPos ? '#4ade80' : isNeg ? '#f87171' : '#6b7280';
        return <rect key={i} x={i * (BAR_W + GAP)} y={y} width={BAR_W} height={isPos || isNeg ? h : 1} fill={fill} />;
      })}
    </svg>
  );
}

function ChipsRow({
  name, today, total5d, daily, dailyKey,
}: {
  name: string;
  today: number;
  total5d: number;
  daily: ChipsDailyEntry[];
  dailyKey: 'foreign' | 'trust' | 'dealer';
}) {
  return (
    <div className="flex items-center gap-2 text-[11px] py-0.5">
      <span className="text-gray-400 w-10 shrink-0">
        {dotColor(total5d)} {name}
      </span>
      <MiniBars values={daily.map(d => d[dailyKey])} />
      <div className="flex-1 flex justify-between font-mono text-[10px]">
        <span className="text-gray-500">
          今日 <span className={valColor(today)}>{fmtLots(today)}</span>
        </span>
        <span className={`font-semibold ${valColor(total5d)}`}>
          5D {fmtLots(total5d)}
        </span>
      </div>
    </div>
  );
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
            📊 三大法人買賣超（今日 / 5日明細）
          </div>
          <div className="border-t border-[#2a2a4a]" />

          {/* 外資 */}
          {ind.foreign_5d != null && ind.daily_breakdown && (
            <ChipsRow
              name="外資"
              today={ind.today_foreign ?? 0}
              total5d={ind.foreign_5d}
              daily={ind.daily_breakdown}
              dailyKey="foreign"
            />
          )}

          {/* 投信 */}
          {ind.trust_5d != null && ind.daily_breakdown && (
            <ChipsRow
              name="投信"
              today={ind.today_trust ?? 0}
              total5d={ind.trust_5d}
              daily={ind.daily_breakdown}
              dailyKey="trust"
            />
          )}

          {/* 自營（純顯示，不計分）*/}
          {ind.dealer_5d != null && ind.daily_breakdown && (
            <ChipsRow
              name="自營"
              today={ind.today_dealer ?? 0}
              total5d={ind.dealer_5d}
              daily={ind.daily_breakdown}
              dailyKey="dealer"
            />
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
