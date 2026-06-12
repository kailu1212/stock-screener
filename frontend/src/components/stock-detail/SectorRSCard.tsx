// frontend/src/components/stock-detail/SectorRSCard.tsx
import type { StockSectorRSResponse } from '../../api/client';

interface Props {
  data: StockSectorRSResponse | null;
  loading: boolean;
}

function scoreColor(score: number): string {
  if (score >= 75) return 'bg-green-500';
  if (score >= 50) return 'bg-yellow-500';
  return 'bg-red-500';
}

function scoreTextColor(score: number): string {
  if (score >= 75) return 'text-green-400';
  if (score >= 50) return 'text-yellow-400';
  return 'text-red-400';
}

export function SectorRSCard({ data, loading }: Props) {
  if (loading) {
    return <div className="bg-[#1a1a2e] rounded-xl p-4 h-32 animate-pulse" />;
  }
  if (!data || data.sectors.length === 0) {
    return (
      <div className="bg-[#1a1a2e] rounded-xl p-4">
        <div className="text-sm font-semibold text-gray-300 mb-2">族群強弱 RS</div>
        <div className="text-xs text-gray-500">無族群標籤資料</div>
      </div>
    );
  }

  return (
    <div className="bg-[#1a1a2e] rounded-xl p-4 space-y-2">
      <div className="text-sm font-semibold text-gray-300 mb-1">族群強弱 RS</div>
      {data.sectors.map(s => (
        <div key={s.name} className="space-y-0.5">
          <div className="flex justify-between items-center">
            <span className="text-[11px] text-gray-400 truncate max-w-[110px]">{s.name}</span>
            <span className={`text-[11px] font-mono font-bold ${scoreTextColor(s.rs_score)}`}>
              {s.rs_score}
            </span>
          </div>
          <div className="w-full bg-[#2a2a4a] rounded-full h-1.5">
            <div
              className={`h-1.5 rounded-full transition-all ${scoreColor(s.rs_score)}`}
              style={{ width: `${s.rs_score}%` }}
            />
          </div>
        </div>
      ))}
    </div>
  );
}
