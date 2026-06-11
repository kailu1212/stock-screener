import { useState, useEffect } from 'react';
import { stockScoresApi } from '../api/client';
import type { SupplyChainData } from '../api/client';

export function useSupplyChain(symbol: string) {
  const [data, setData] = useState<SupplyChainData | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setLoading(true);
    stockScoresApi.supplyChain(symbol)
      .then(setData)
      .catch(() => setData({ available: false }))
      .finally(() => setLoading(false));
  }, [symbol]);

  return { data, loading };
}
