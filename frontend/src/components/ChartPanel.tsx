import { useEffect, useRef, useState } from 'react';
import { createChart, ColorType, CandlestickSeries, LineSeries, HistogramSeries } from 'lightweight-charts';
import type { ChartData } from '../types/stock';

type Indicator = 'kd' | 'rsi' | 'macd';

const MA_CONFIG = [
  { key: 'ma5',  label: 'MA5',  color: '#f1fa8c' },
  { key: 'ma10', label: 'MA10', color: '#ffb86c' },
  { key: 'ma20', label: 'MA20', color: '#7c83fd' },
  { key: 'ma60', label: 'MA60', color: '#ff79c6' },
] as const;

type MaKey = typeof MA_CONFIG[number]['key'];

interface Props { data: ChartData }

export function ChartPanel({ data }: Props) {
  const mainRef = useRef<HTMLDivElement>(null);
  const subRef = useRef<HTMLDivElement>(null);
  const [activeIndicator, setActiveIndicator] = useState<Indicator>('kd');
  const [activeMAs, setActiveMAs] = useState<Set<MaKey>>(new Set(['ma5', 'ma10', 'ma20', 'ma60']));

  const toggleMA = (key: MaKey) => {
    setActiveMAs(prev => {
      const next = new Set(prev);
      next.has(key) ? next.delete(key) : next.add(key);
      return next;
    });
  };

  // 主圖：K線 + MA
  useEffect(() => {
    if (!mainRef.current || data.candles.length === 0) return;
    const chart = createChart(mainRef.current, {
      layout: { background: { type: ColorType.Solid, color: '#1a1a2e' }, textColor: '#888' },
      grid: { vertLines: { color: '#2a2a4a' }, horzLines: { color: '#2a2a4a' } },
      width: mainRef.current.clientWidth,
      height: 300,
      rightPriceScale: { borderColor: '#2a2a4a' },
      timeScale: { borderColor: '#2a2a4a' },
    });

    const candles = chart.addSeries(CandlestickSeries, {
      upColor: '#ff5555', downColor: '#50fa7b',
      borderUpColor: '#ff5555', borderDownColor: '#50fa7b',
      wickUpColor: '#ff5555', wickDownColor: '#50fa7b',
    });
    candles.setData(data.candles.map(c => ({
      time: c.date as any, open: c.open, high: c.high, low: c.low, close: c.close,
    })));

    for (const ma of MA_CONFIG) {
      if (!activeMAs.has(ma.key)) continue;
      const series = chart.addSeries(LineSeries, { color: ma.color, lineWidth: 1, priceLineVisible: false });
      series.setData(
        data.indicators
          .filter(i => i[ma.key] != null)
          .map(i => ({ time: i.date as any, value: i[ma.key]! }))
      );
    }

    chart.timeScale().fitContent();
    const ro = new ResizeObserver(() => chart.applyOptions({ width: mainRef.current!.clientWidth }));
    ro.observe(mainRef.current);
    return () => { chart.remove(); ro.disconnect(); };
  }, [data, activeMAs]);

  // 子圖：KD / RSI / MACD
  useEffect(() => {
    if (!subRef.current || data.indicators.length === 0) return;
    const chart = createChart(subRef.current, {
      layout: { background: { type: ColorType.Solid, color: '#1a1a2e' }, textColor: '#888' },
      grid: { vertLines: { color: '#2a2a4a' }, horzLines: { color: '#2a2a4a' } },
      width: subRef.current.clientWidth,
      height: 120,
      rightPriceScale: { borderColor: '#2a2a4a', scaleMargins: { top: 0.1, bottom: 0.1 } },
      timeScale: { borderColor: '#2a2a4a', visible: false },
    });

    if (activeIndicator === 'kd') {
      const k = chart.addSeries(LineSeries, { color: '#f1fa8c', lineWidth: 1, priceLineVisible: false });
      k.setData(data.indicators.filter(i => i.kd_k != null).map(i => ({ time: i.date as any, value: i.kd_k! })));
      const d = chart.addSeries(LineSeries, { color: '#ff79c6', lineWidth: 1, priceLineVisible: false });
      d.setData(data.indicators.filter(i => i.kd_d != null).map(i => ({ time: i.date as any, value: i.kd_d! })));
    } else if (activeIndicator === 'rsi') {
      const rsi = chart.addSeries(LineSeries, { color: '#8be9fd', lineWidth: 1, priceLineVisible: false });
      rsi.setData(data.indicators.filter(i => i.rsi14 != null).map(i => ({ time: i.date as any, value: i.rsi14! })));
    } else if (activeIndicator === 'macd') {
      const hist = chart.addSeries(HistogramSeries, { priceLineVisible: false });
      hist.setData(data.indicators.filter(i => i.macd_hist != null).map(i => ({
        time: i.date as any, value: i.macd_hist!,
        color: i.macd_hist! >= 0 ? '#ff5555' : '#50fa7b',
      })));
      const sig = chart.addSeries(LineSeries, { color: '#ff79c6', lineWidth: 1, priceLineVisible: false });
      sig.setData(data.indicators.filter(i => i.macd_signal != null).map(i => ({ time: i.date as any, value: i.macd_signal! })));
    }

    chart.timeScale().fitContent();
    const ro = new ResizeObserver(() => chart.applyOptions({ width: subRef.current!.clientWidth }));
    ro.observe(subRef.current);
    return () => { chart.remove(); ro.disconnect(); };
  }, [data, activeIndicator]);

  if (data.candles.length === 0) {
    return (
      <div className="bg-[#1a1a2e] border border-[#2a2a4a] rounded-lg p-4 text-gray-500 text-sm text-center h-40 flex items-center justify-center">
        歷史資料補抓中，請稍後重新整理...
      </div>
    );
  }

  return (
    <div className="bg-[#1a1a2e] border border-[#2a2a4a] rounded-lg p-4">
      {/* MA 切換 */}
      <div className="flex gap-2 mb-2 flex-wrap">
        {MA_CONFIG.map(ma => (
          <button
            key={ma.key}
            onClick={() => toggleMA(ma.key)}
            className={`text-xs px-2.5 py-0.5 rounded border transition-colors font-mono ${
              activeMAs.has(ma.key)
                ? 'text-white border-transparent'
                : 'bg-transparent border-[#3a3a5a] text-gray-600'
            }`}
            style={activeMAs.has(ma.key) ? { backgroundColor: ma.color + '33', borderColor: ma.color, color: ma.color } : {}}
          >
            {ma.label}
          </button>
        ))}
      </div>

      <div ref={mainRef} className="w-full" />

      {/* 副圖切換 */}
      <div className="flex gap-2 mt-3 mb-2">
        {(['kd', 'rsi', 'macd'] as Indicator[]).map(ind => (
          <button
            key={ind}
            onClick={() => setActiveIndicator(ind)}
            className={`text-xs px-3 py-1 rounded-md transition-colors ${
              activeIndicator === ind ? 'bg-[#7c83fd] text-white' : 'bg-[#2a2a4a] text-gray-400 hover:text-white'
            }`}
          >
            {ind.toUpperCase()}
          </button>
        ))}
      </div>
      <div ref={subRef} className="w-full" />
    </div>
  );
}
