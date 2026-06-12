import { useNavigate } from 'react-router-dom';
import type { SupplyChainNode } from '../../api/client';

interface Props {
  symbol: string;
  stockName: string;
  upstream: SupplyChainNode[];
  midstream: SupplyChainNode[];
  downstream: SupplyChainNode[];
}

function StockButton({ node }: { node: SupplyChainNode }) {
  const navigate = useNavigate();
  return (
    <button
      onClick={() => navigate(`/stock/${node.symbol}`)}
      className="w-full text-left bg-[#12122a] rounded-lg px-3 py-2 hover:bg-[#1e1e40] transition-colors border border-[#2a2a4a]"
    >
      <div className="flex items-center gap-1.5">
        <span className="text-[10px] font-mono text-gray-500">{node.symbol}</span>
        <span className="text-xs text-white font-medium">{node.name}</span>
      </div>
      {node.relation && (
        <p className="text-[10px] text-gray-500 mt-0.5 leading-snug">{node.relation}</p>
      )}
    </button>
  );
}

function Column({ title, color, nodes }: { title: string; color: string; nodes: SupplyChainNode[] }) {
  return (
    <div className="flex flex-col gap-1.5 flex-1 min-w-0">
      <span className={`text-[10px] font-semibold tracking-wide ${color} mb-0.5`}>{title}</span>
      {nodes.map(n => <StockButton key={n.symbol} node={n} />)}
    </div>
  );
}

export function SupplyChainMap({ symbol, stockName, upstream, midstream, downstream }: Props) {
  const navigate = useNavigate();
  return (
    <div className="space-y-3">
      {/* 流向圖：上游 → 當前股票 → 下游 */}
      <div className="flex items-start gap-2">
        {/* 上游 */}
        <Column title="上游" color="text-blue-400" nodes={upstream} />

        {/* 箭頭 + 當前股票 */}
        <div className="flex items-center gap-2 pt-5 shrink-0">
          <span className="text-gray-600 text-sm">→</span>
          <button
            onClick={() => navigate(`/stocks/${symbol}`)}
            className="flex flex-col items-center justify-center bg-[#7c83fd]/20 border border-[#7c83fd]/50 rounded-xl px-4 py-3 min-w-[72px] hover:bg-[#7c83fd]/30 transition-colors"
          >
            <span className="text-[10px] font-mono text-[#7c83fd]/70">{symbol}</span>
            <span className="text-xs text-[#7c83fd] font-bold mt-0.5 text-center leading-tight">{stockName}</span>
          </button>
          <span className="text-gray-600 text-sm">→</span>
        </div>

        {/* 下游 */}
        <Column title="下游" color="text-green-400" nodes={downstream} />
      </div>

      {/* 同業競爭（獨立一行，較小） */}
      {midstream.length > 0 && (
        <div>
          <span className="text-[10px] font-semibold text-yellow-400 tracking-wide">同業競爭</span>
          <div className="flex flex-wrap gap-1.5 mt-1.5">
            {midstream.map(n => (
              <button
                key={n.symbol}
                onClick={() => navigate(`/stocks/${n.symbol}`)}
                className="flex items-center gap-1 bg-[#12122a] border border-[#2a2a4a] rounded-lg px-2.5 py-1.5 hover:bg-[#1e1e40] transition-colors"
              >
                <span className="text-[10px] font-mono text-gray-500">{n.symbol}</span>
                <span className="text-xs text-gray-300">{n.name}</span>
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
