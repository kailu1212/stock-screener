import { useSupplyChain } from '../../hooks/useSupplyChain';
import { OneLinerCard } from './OneLinerCard';
import { SupplyChainMap } from './SupplyChainMap';
import { HoldingsList } from './HoldingsList';
import { AISummaryCard } from './AISummaryCard';

interface Props {
  symbol: string;
  stockName?: string;
}

function Skeleton() {
  return (
    <div className="space-y-3 animate-pulse">
      <div className="h-12 bg-[#1a1a2e] rounded-xl" />
      <div className="h-32 bg-[#1a1a2e] rounded-xl" />
    </div>
  );
}

export function SupplyChainPanel({ symbol }: Props) {
  const { data, loading } = useSupplyChain(symbol);

  if (loading) return <Skeleton />;
  if (!data?.available) return null;

  return (
    <div className="space-y-4">
      <h3 className="text-sm font-semibold text-gray-300">
        {data.asset_type === 'etf' ? 'ETF 資訊' : 'AI 摘要資訊'}
      </h3>
      <OneLinerCard
        oneLiner={data.one_liner ?? ''}
        tags={data.tags ?? []}
      />
      {data.asset_type === 'stock' ? (
        <>
          <AISummaryCard
            competitiveAdvantage={data.competitive_advantage}
            investmentThesis={data.investment_thesis}
            riskFactor={data.risk_factor}
          />
          <div className="space-y-2">
            <SupplyChainMap
              upstream={data.upstream ?? []}
              midstream={data.midstream ?? []}
              downstream={data.downstream ?? []}
            />
            <p className="text-[10px] text-orange-300/80 italic leading-relaxed">
              以上 AI 推測關聯企業由 AI 根據公開資訊推測，不代表實際商業合作關係。
            </p>
          </div>
        </>
      ) : (
        <HoldingsList holdings={data.holdings ?? []} />
      )}
    </div>
  );
}
