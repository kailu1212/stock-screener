import { useNavigate } from 'react-router-dom';
import type { SupplyChainNode } from '../../api/client';

interface Props {
  holdings: SupplyChainNode[];
}

function HoldingRow({ node, rank }: { node: SupplyChainNode; rank: number }) {
  const navigate = useNavigate();
  return (
    <button
      onClick={() => navigate(`/stock/${node.symbol}`)}
      className="flex items-center gap-2 text-left w-full hover:bg-[#252547] rounded-md px-2 py-1.5 transition-colors"
    >
      <span className="text-[11px] text-gray-600 w-4 shrink-0 text-right">{rank}</span>
      <span className="text-[11px] font-mono text-[#7c83fd] shrink-0">{node.symbol}</span>
      <span className="text-[11px] text-gray-200 truncate">{node.name}</span>
    </button>
  );
}

export function HoldingsList({ holdings }: Props) {
  const left  = holdings.slice(0, 5);
  const right = holdings.slice(5, 10);

  return (
    <div className="bg-[#1a1a2e] rounded-xl p-4">
      <h4 className="text-xs font-semibold text-gray-400 mb-3">Top 10 成分股</h4>
      <div className="grid grid-cols-2 gap-x-4">
        <div className="space-y-0.5">
          {left.map((h, i) => <HoldingRow key={h.symbol} node={h} rank={i + 1} />)}
        </div>
        <div className="space-y-0.5">
          {right.map((h, i) => <HoldingRow key={h.symbol} node={h} rank={i + 6} />)}
        </div>
      </div>
    </div>
  );
}
