import type { StockDetail } from '../types/stock';

interface Props { stock: StockDetail }

const Row = ({ label, value, color, tip }: { label: string; value: string; color?: string; tip?: string }) => (
  <div className="flex justify-between items-center text-xs gap-2">
    <span className="text-gray-400" title={tip}>{label}</span>
    <span className={color || 'text-white'}>{value}</span>
  </div>
);

const fmt = (v: number | null | undefined, digits = 1) =>
  v == null ? <span className="text-gray-600">-</span> : v.toFixed(digits);

const pct = (v: number | null | undefined) =>
  v == null ? <span className="text-gray-600">-</span> : `${v >= 0 ? '+' : ''}${v.toFixed(1)}%`;

const color = (v: number | null | undefined) =>
  v == null ? '' : v >= 0 ? 'text-green-400' : 'text-red-400';

export function MetricCards({ stock }: Props) {
  const hasFundamentals = stock.eps_forecast != null || stock.pe != null;

  return (
    <div className="flex flex-col gap-3">

      <div className="bg-[#1a1a2e] border border-[#2a2a4a] rounded-lg p-3">
        <div className="text-[#7c83fd] text-xs font-bold mb-2">📊 基本面</div>
        {!hasFundamentals && (
          <p className="text-xs text-gray-600 mb-2">此股票暫無基本面資料</p>
        )}
        <div className="flex flex-col gap-1.5">
          <Row
            label="EPS(TTM)"
            tip="過去四季合計每股盈餘，由 TWSE 本益比反推，每日更新"
            value={stock.eps_forecast != null ? `${stock.eps_forecast.toFixed(2)} 元` : '-'}
            color={stock.eps_forecast != null ? (stock.eps_forecast >= 0 ? 'text-green-400' : 'text-red-400') : 'text-gray-600'}
          />
          <Row
            label="本益比(PE)"
            tip="股價 ÷ EPS，越低代表越便宜。一般 < 20 算合理；EPS 為負時無意義"
            value={
              stock.pe == null ? '-' :
              stock.eps_forecast != null && stock.eps_forecast < 0 ? '虧損(-)' :
              `${stock.pe.toFixed(1)} x`
            }
            color={
              stock.pe == null ? 'text-gray-600' :
              stock.eps_forecast != null && stock.eps_forecast < 0 ? 'text-red-400' :
              stock.pe <= 20 ? 'text-green-400' : 'text-white'
            }
          />
          <Row
            label="毛利率"
            tip="(營收 - 成本) / 營收，越高代表產品利潤越高。目前無資料"
            value={stock.gross_margin != null ? `${stock.gross_margin.toFixed(1)}%` : '無資料'}
            color={stock.gross_margin == null ? 'text-gray-600' : 'text-green-400'}
          />
          <Row
            label="YoY 營收"
            tip="與去年同期相比的營收成長率，正數代表成長。目前無資料"
            value={stock.revenue_yoy != null ? `${stock.revenue_yoy >= 0 ? '+' : ''}${stock.revenue_yoy.toFixed(1)}%` : '無資料'}
            color={stock.revenue_yoy == null ? 'text-gray-600' : color(stock.revenue_yoy)}
          />
        </div>
      </div>

      <div className="bg-[#1a1a2e] border border-[#2a2a4a] rounded-lg p-3">
        <div className="text-yellow-400 text-xs font-bold mb-2 flex justify-between items-center">
          <span>🏦 籌碼面</span>
          {stock.chips_date && (
            <span className="text-gray-500 font-normal">{stock.chips_date.slice(5).replace('-', '/')}</span>
          )}
        </div>
        <div className="flex flex-col gap-1.5">
          <Row
            label="外資"
            tip="外資買超（+）或賣超（-）張數，正數代表外資在買"
            value={stock.foreign_net_today != null ? `${Math.round(stock.foreign_net_today / 1000).toLocaleString()} 張` : '-'}
            color={color(stock.foreign_net_today)}
          />
          <Row
            label="投信"
            tip="投信買超（+）或賣超（-）張數"
            value={stock.trust_net_today != null ? `${Math.round(stock.trust_net_today / 1000).toLocaleString()} 張` : '-'}
            color={color(stock.trust_net_today)}
          />
          <Row
            label="自營商"
            tip="證券商用自有資金交易的買賣超張數"
            value={stock.dealer_net_today != null ? `${Math.round(stock.dealer_net_today / 1000).toLocaleString()} 張` : '-'}
            color={color(stock.dealer_net_today)}
          />
          <Row label="融資餘額" tip="融資張數，每日 21:30 後更新（盤後結算完成）" value={stock.margin_balance != null ? `${stock.margin_balance.toLocaleString()} 張` : '-'} />
          <Row label="券資比" tip="融券÷融資，數值越高代表放空籌碼越多" value={stock.margin_ratio != null ? `${stock.margin_ratio.toFixed(1)}%` : '-'} />
        </div>
        <p className="text-xs text-gray-600 mt-2">三大法人 16:00 更新・融資融券 21:30 更新</p>
      </div>

      <div className="bg-[#1a1a2e] border border-[#2a2a4a] rounded-lg p-3">
        <div className="text-green-400 text-xs font-bold mb-2">📈 技術面</div>
        <div className="flex flex-col gap-1.5">
          <Row
            label="站上月線"
            tip="股價是否高於 20 日均線，是代表短期上升趨勢"
            value={stock.above_ma20 ? '✓ 是' : '✗ 否'}
            color={stock.above_ma20 ? 'text-green-400' : 'text-red-400'}
          />
          <Row
            label="成交量"
            tip="今日成交張數（1張=1000股）"
            value={stock.volume_today != null ? `${Math.round(stock.volume_today / 1000).toLocaleString()} 張` : '-'}
          />
          <Row
            label="量比"
            tip="今日成交量 ÷ 5日均量，> 1.5 代表爆量，價量配合更可信"
            value={stock.volume_ratio != null ? `${stock.volume_ratio.toFixed(2)} x` : '-'}
            color={
              stock.volume_ratio == null ? '' :
              stock.volume_ratio >= 2 ? 'text-yellow-400' :
              stock.volume_ratio >= 1.5 ? 'text-yellow-300' : 'text-white'
            }
          />
          <Row
            label="KD K值"
            tip="KD 指標的 K 線，< 20 超賣（可能反彈），> 80 超買（可能回落）"
            value={stock.kd_k != null ? stock.kd_k.toFixed(1) : '-'}
          />
          <Row
            label="RSI(14)"
            tip="相對強弱指標，< 30 超賣，> 70 超買"
            value={stock.rsi14 != null ? stock.rsi14.toFixed(1) : '-'}
          />
        </div>
      </div>

    </div>
  );
}
