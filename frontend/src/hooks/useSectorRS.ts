// frontend/src/hooks/useSectorRS.ts
import { useEffect, useState } from 'react';
import { stocksApi, type StockSectorRSResponse } from '../api/client';

export function useSectorRS(symbol: string) {
  const [data, setData] = useState<StockSectorRSResponse | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!symbol) return;
    setLoading(true);
    stocksApi.getSectorRS(symbol)
      .then(d => setData(d))
      .catch(() => setData(null))
      .finally(() => setLoading(false));
  }, [symbol]);

  return { data, loading };
}
