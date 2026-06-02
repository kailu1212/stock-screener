// frontend/src/components/MetricCards.tsx
import type { StockDetail } from '../types/stock';

interface Props { stock: StockDetail }

const Row = ({ label, value, color }: { label: string; value: string; color?: string }) => (
  <div className="flex justify-between items-center text-xs">
    <span className="text-gray-400">{label}</span>
    <span className={color || 'text-white'}>{value}</span>
  </div>
);

const fmt = (v: number | null, digits = 1) => v == null ? '-' : v.toFixed(digits);
const pct = (v: number | null) => v == null ? '-' : `${v >= 0 ? '+' : ''}${v.toFixed(1)}%`;
const color = (v: number | null) => v == null ? '' : v >= 0 ? 'text-green-400' : 'text-red-400';

export function MetricCards({ stock }: Props) {
  return (
    <div className="flex flex-col gap-3">
      <div className="bg-surface border border-border rounded-lg p-3">
        <div className="text-accent text-xs font-bold mb-2">📊 基本面</div>
        <div className="flex flex-col gap-1.5">
          <Row label="預估EPS" value={`${fmt(stock.eps_forecast)}元`} color="text-green-400" />
          <Row label="本益比" value={`${fmt(stock.pe)}x`} />
          <Row label="毛利率" value={`${fmt(stock.gross_margin)}%`} color="text-green-400" />
          <Row label="YoY營收" value={pct(stock.revenue_yoy)} color={color(stock.revenue_yoy)} />
        </div>
      </div>
      <div className="bg-surface border border-border rounded-lg p-3">
        <div className="text-yellow-400 text-xs font-bold mb-2">🏦 籌碼面</div>
        <div className="flex flex-col gap-1.5">
          <Row label="外資(5日)" value={`${(stock.foreign_net_5d || 0).toLocaleString()}張`} color={color(stock.foreign_net_5d)} />
          <Row label="投信(5日)" value={`${(stock.trust_net_5d || 0).toLocaleString()}張`} color={color(stock.trust_net_5d)} />
          <Row label="融資餘額" value={stock.margin_balance?.toLocaleString() ?? '-'} />
          <Row label="券資比" value={`${fmt(stock.margin_ratio)}%`} />
        </div>
      </div>
      <div className="bg-surface border border-border rounded-lg p-3">
        <div className="text-green-400 text-xs font-bold mb-2">📈 技術面</div>
        <div className="flex flex-col gap-1.5">
          <Row label="站上月線" value={stock.above_ma20 ? '✓' : '✗'} color={stock.above_ma20 ? 'text-green-400' : 'text-red-400'} />
          <Row label="KD K值" value={fmt(stock.kd_k)} />
          <Row label="RSI(14)" value={fmt(stock.rsi14)} />
        </div>
      </div>
    </div>
  );
}
