import type { ChipsScore } from '../../api/client';

interface Props {
  data: ChipsScore | null;
  loading: boolean;
}

export function ChipsScoreCard({ data, loading }: Props) {
  if (loading) return <div className="h-24 bg-[#1a1a2e] rounded-xl animate-pulse" />;
  if (!data) return null;

  const color =
    data.score !== null && data.score >= 70 ? 'text-green-400' :
    data.score !== null && data.score >= 40 ? 'text-yellow-400' :
    'text-red-400';

  return (
    <div className="bg-[#1a1a2e] rounded-xl p-4 space-y-3">
      <div className="flex items-center justify-between">
        <span className="text-sm font-semibold text-gray-300">籌碼面</span>
        {data.score !== null
          ? <span className={`text-3xl font-bold ${color}`}>{data.score}</span>
          : <span className="text-gray-500 text-sm">—</span>}
      </div>
      {data.reasons.length > 0 && (
        <ul className="space-y-1">
          {data.reasons.map((r, i) => (
            <li key={i} className="text-[11px] text-gray-400 leading-snug">• {r}</li>
          ))}
        </ul>
      )}
    </div>
  );
}
