import { useState, useEffect } from 'react';
import { stockScoresApi } from '../api/client';
import type { StockScores } from '../api/client';

export function useStockScores(symbol: string) {
  const [data, setData] = useState<StockScores | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setLoading(true);
    stockScoresApi.scores(symbol)
      .then(setData)
      .catch(() => setData(null))
      .finally(() => setLoading(false));
  }, [symbol]);

  return { data, loading };
}
