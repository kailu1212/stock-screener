// frontend/src/components/ChartPanel.tsx
import { useEffect, useRef, useState } from 'react';
import { createChart, ColorType, CandlestickSeries, LineSeries } from 'lightweight-charts';
import type { ChartData } from '../types/stock';

type Indicator = 'kd' | 'rsi' | 'macd';

interface Props { data: ChartData }

export function ChartPanel({ data }: Props) {
  const chartRef = useRef<HTMLDivElement>(null);
  const [activeIndicator, setActiveIndicator] = useState<Indicator>('kd');

  useEffect(() => {
    if (!chartRef.current || data.candles.length === 0) return;

    const chart = createChart(chartRef.current, {
      layout: {
        background: { type: ColorType.Solid, color: '#1a1a2e' },
        textColor: '#888',
      },
      grid: { vertLines: { color: '#2a2a4a' }, horzLines: { color: '#2a2a4a' } },
      width: chartRef.current.clientWidth,
      height: 300,
    });

    const candleSeries = chart.addSeries(CandlestickSeries, {
      upColor: '#50fa7b', downColor: '#ff5555',
      borderUpColor: '#50fa7b', borderDownColor: '#ff5555',
      wickUpColor: '#50fa7b', wickDownColor: '#ff5555',
    });

    candleSeries.setData(
      data.candles.map(c => ({
        time: c.date as any,
        open: c.open, high: c.high, low: c.low, close: c.close,
      }))
    );

    const ma20Series = chart.addSeries(LineSeries, { color: '#7c83fd', lineWidth: 1 });
    ma20Series.setData(
      data.indicators
        .filter(i => i.ma20 != null)
        .map(i => ({ time: i.date as any, value: i.ma20! }))
    );

    chart.timeScale().fitContent();
    return () => chart.remove();
  }, [data, activeIndicator]);

  return (
    <div className="bg-surface border border-border rounded-lg p-4">
      <div ref={chartRef} className="w-full" />
      <div className="flex gap-2 mt-3">
        {(['kd', 'rsi', 'macd'] as Indicator[]).map(ind => (
          <button
            key={ind}
            onClick={() => setActiveIndicator(ind)}
            className={`text-xs px-3 py-1 rounded-md transition-colors ${
              activeIndicator === ind
                ? 'bg-accent text-white'
                : 'bg-border text-gray-400 hover:text-white'
            }`}
          >
            {ind.toUpperCase()}
          </button>
        ))}
      </div>
    </div>
  );
}
