import { useSupplyChain } from '../../hooks/useSupplyChain';
import { OneLinerCard } from './OneLinerCard';
import { SupplyChainMap } from './SupplyChainMap';
import { HoldingsList } from './HoldingsList';

interface Props {
  symbol: string;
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
        {data.asset_type === 'etf' ? 'ETF 資訊' : '產業供應鏈'}
      </h3>
      <OneLinerCard
        oneLiner={data.one_liner ?? ''}
        tags={data.tags ?? []}
      />
      {data.asset_type === 'stock' ? (
        <SupplyChainMap
          upstream={data.upstream ?? []}
          midstream={data.midstream ?? []}
          downstream={data.downstream ?? []}
        />
      ) : (
        <HoldingsList holdings={data.holdings ?? []} />
      )}
    </div>
  );
}
