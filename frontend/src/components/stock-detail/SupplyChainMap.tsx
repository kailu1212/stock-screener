import { useNavigate } from 'react-router-dom';
import type { SupplyChainNode } from '../../api/client';

interface Props {
  upstream: SupplyChainNode[];
  midstream: SupplyChainNode[];
  downstream: SupplyChainNode[];
}

function StockButton({ node }: { node: SupplyChainNode }) {
  const navigate = useNavigate();
  return (
    <button
      onClick={() => navigate(`/stock/${node.symbol}`)}
      className="w-full text-left bg-[#12122a] rounded-lg px-3 py-2.5 hover:bg-[#1e1e40] transition-colors border border-[#2a2a4a]"
    >
      <div className="flex items-center gap-1.5">
        <span className="text-[10px] font-mono text-gray-500">{node.symbol}</span>
        <span className="text-xs text-white font-semibold">{node.name}</span>
      </div>
      {node.relation && (
        <p className="text-[10px] text-[#64748b] mt-1 leading-snug">{node.relation}</p>
      )}
    </button>
  );
}

function Column({ title, nodes }: { title: string; nodes: SupplyChainNode[] }) {
  return (
    <div className="flex flex-col gap-2.5 flex-1 min-w-0">
      <span className="text-[11px] font-semibold tracking-widest uppercase text-orange-300">{title}</span>
      {nodes.length === 0
        ? <span className="text-xs text-gray-500">—</span>
        : nodes.map(n => <StockButton key={n.symbol} node={n} />)}
    </div>
  );
}

export function SupplyChainMap({ upstream, midstream, downstream }: Props) {
  return (
    <div className="flex items-start gap-3">
      <Column title="可能上游夥伴" nodes={upstream} />
      <Column title="同業" nodes={midstream} />
      <Column title="可能下游客戶" nodes={downstream} />
    </div>
  );
}
