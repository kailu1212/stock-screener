import type { TechnicalScore } from '../../api/client';

interface Props {
  data: TechnicalScore | null;
  loading: boolean;
}

function ScoreRing({ score }: { score: number }) {
  const color =
    score >= 70 ? 'text-green-400' :
    score >= 40 ? 'text-yellow-400' :
    'text-red-400';
  return (
    <div className={`text-3xl font-bold ${color}`}>{score}</div>
  );
}

export function TechnicalScoreCard({ data, loading }: Props) {
  if (loading) return <div className="h-28 bg-[#1a1a2e] rounded-xl animate-pulse" />;
  if (!data) return null;

  return (
    <div className="bg-[#1a1a2e] rounded-xl p-4 space-y-3">
      <div className="flex items-center justify-between">
        <span className="text-sm font-semibold text-gray-300">技術面</span>
        {data.score !== null ? <ScoreRing score={data.score} /> : <span className="text-gray-500 text-sm">—</span>}
      </div>
      {data.reasons.length > 0 && (
        <ul className="space-y-1">
          {data.reasons.map((r, i) => (
            <li key={i} className="text-[11px] text-gray-400 leading-snug">• {r}</li>
          ))}
        </ul>
      )}
      {data.indicators && data.score !== null && (
        <div className="flex gap-3 text-[10px] text-gray-500">
          <span>K {data.indicators.k}</span>
          <span>D {data.indicators.d}</span>
          <span>RSI {data.indicators.rsi}</span>
        </div>
      )}
    </div>
  );
}
