import { useState, useEffect, useRef, useCallback } from 'react';
import { globalApi } from '../api/client';
import type { GlobalSnapshot } from '../api/client';

const POLL_SECONDS = 300;
// 後端 cache 冷啟動時 indices 為空，每 30 秒重試直到資料就緒
const RETRY_SECONDS = 30;

function isDataEmpty(d: GlobalSnapshot) {
  return d.indices.length === 0 && d.semis.length === 0;
}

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

  const startPolling = (seconds: number) => {
    clearTimers();
    setCountdown(seconds);
    countdownRef.current = setInterval(() => {
      setCountdown(prev => (prev > 0 ? prev - 1 : 0));
    }, 1000);
    intervalRef.current = setInterval(() => {
      fetchData();
    }, seconds * 1000);
  };

  const fetchData = useCallback(async () => {
    setLoading(true);
    try {
      const result = await globalApi.snapshot();
      setData(result);
      if (result.snapshot_mode) {
        // 快照模式：停止輪詢
        clearTimers();
      } else if (isDataEmpty(result)) {
        // 後端 cache 建立中（冷啟動）：30 秒後重試
        startPolling(RETRY_SECONDS);
      } else {
        // 美股盤中有資料：重啟 5 分鐘計時
        startPolling(POLL_SECONDS);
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

