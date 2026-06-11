import { useNavigate } from 'react-router-dom';
import type { SupplyChainNode } from '../../api/client';

interface Props {
  upstream: SupplyChainNode[];
  midstream: SupplyChainNode[];
  downstream: SupplyChainNode[];
}

function NodeList({ title, nodes, color }: { title: string; nodes: SupplyChainNode[]; color: string }) {
  const navigate = useNavigate();
  return (
    <div className="flex-1">
      <h4 className={`text-xs font-semibold mb-2 ${color}`}>{title}</h4>
      <div className="space-y-1.5">
        {nodes.map(n => (
          <button
            key={n.symbol}
            onClick={() => navigate(`/stocks/${n.symbol}`)}
            className="w-full text-left bg-[#1a1a2e] rounded-lg px-3 py-2 hover:bg-[#252547] transition-colors"
          >
            <div className="flex items-center gap-1.5">
              <span className="text-xs font-mono text-gray-400">{n.symbol}</span>
              <span className="text-xs text-white">{n.name}</span>
            </div>
            {n.relation && (
              <p className="text-[10px] text-gray-500 mt-0.5">{n.relation}</p>
            )}
          </button>
        ))}
      </div>
    </div>
  );
}

export function SupplyChainMap({ upstream, midstream, downstream }: Props) {
  return (
    <div className="flex gap-3">
      <NodeList title="上游" nodes={upstream ?? []} color="text-blue-400" />
      <NodeList title="同業" nodes={midstream ?? []} color="text-yellow-400" />
      <NodeList title="下游" nodes={downstream ?? []} color="text-green-400" />
    </div>
  );
}
