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
      <div className="grid grid-cols-2 gap-x-3 gap-y-0.5">
        {holdings.map((h, idx) => (
          <button
            key={h.symbol}
            onClick={() => navigate(`/stock/${h.symbol}`)}
            className="flex items-center gap-2 text-left hover:bg-[#252547] rounded-md px-2 py-1 transition-colors"
          >
            <span className="text-xs text-gray-600 w-4 shrink-0">{idx + 1}</span>
            <span className="text-xs font-mono text-[#7c83fd] shrink-0">{h.symbol}</span>
            <span className="text-xs text-gray-200 truncate">{h.name}</span>
          </button>
        ))}
      </div>
    </div>
  );
}
