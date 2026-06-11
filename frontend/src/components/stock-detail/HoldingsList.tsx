import { useNavigate } from 'react-router-dom';
import type { SupplyChainNode } from '../../api/client';

interface Props {
  holdings: SupplyChainNode[];
}

export function HoldingsList({ holdings }: Props) {
  const navigate = useNavigate();
  return (
    <div className="bg-[#1a1a2e] rounded-xl p-4">
      <h4 className="text-xs font-semibold text-gray-400 mb-3">Top 10 成分股</h4>
      <div className="space-y-1.5">
        {holdings.map((h, idx) => (
          <button
            key={h.symbol}
            onClick={() => navigate(`/stocks/${h.symbol}`)}
            className="w-full flex items-center gap-3 text-left hover:bg-[#252547] rounded-lg px-2 py-1.5 transition-colors"
          >
            <span className="text-xs text-gray-500 w-4">{idx + 1}</span>
            <span className="text-xs font-mono text-gray-400">{h.symbol}</span>
            <span className="text-sm text-white">{h.name}</span>
          </button>
        ))}
      </div>
    </div>
  );
}
