import { useState, useEffect, useRef, useCallback } from 'react';
import { globalApi } from '../api/client';
import type { GlobalSnapshot } from '../api/client';

const POLL_SECONDS = 300;

export function useGlobalMarket() {
  const [data, setData] = useState<GlobalSnapshot | null>(null);
  const [loading, setLoading] = useState(true);
  const [countdown, setCountdown] = useState(POLL_SECONDS);
  const intervalRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const countdownRef = useRef<ReturnType<typeof setInterval> | null>(null);

  const clearTimers = () => {
    if (intervalRef.current) { clearInterval(intervalRef.current); intervalRef.current = null; }
    if (countdownRef.current) { clearInterval(countdownRef.current); countdownRef.current = null; }
  };

  const startPolling = () => {
    clearTimers();
    setCountdown(POLL_SECONDS);
    // 倒數計時（每秒 -1）
    countdownRef.current = setInterval(() => {
      setCountdown(prev => (prev > 0 ? prev - 1 : 0));
    }, 1000);
    // 5 分鐘後 fetch
    intervalRef.current = setInterval(() => {
      fetchData();
    }, POLL_SECONDS * 1000);
  };

  const fetchData = useCallback(async () => {
    setLoading(true);
    try {
      const result = await globalApi.snapshot();
      setData(result);
      if (result.snapshot_mode) {
        // 快照模式：停止輪詢
        clearTimers();
      } else {
        // 美股盤中：重啟 5 分鐘計時
        startPolling();
      }
    } catch {
      // 保留舊資料，不清空
    } finally {
      setLoading(false);
    }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    fetchData();
    return () => clearTimers();
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return { data, loading, countdown, refresh: fetchData };
}
