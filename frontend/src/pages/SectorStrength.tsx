import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { chipsApi, screenerApi, syncApi, type SectorStrength } from '../api/client';
import type { StockResult } from '../types/stock';

const INDICATORS = [
  {
    key: 'rel_rs',
    label: '相對強度 RS',
    emoji: '📈',
    desc: '族群近20日平均漲幅 vs 全市場平均漲幅的差值。正值代表跑贏大盤，數字越大越強。例如 +8% 代表這族群比大盤多漲了8%。',
    score: '> +5% → 30分　> +2% → 20分　> 0 → 10分',
  },
  {
    key: 'breadth',
    label: '同步上漲比例',
    emoji: '🔢',
    desc: '今日族群內有多少比例的個股是上漲的。70%以上代表族群全面齊漲，不是只有少數龍頭帶動，買任何一支都可能跟上。',
    score: '> 70% → 25分　> 50% → 15分　> 30% → 5分',
  },
  {
    key: 'consecutive_days',
    label: '法人連續買超天數',
    emoji: '📅',
    desc: '外資+投信連續幾個交易日持續買超（合計為正）。連續5天以上代表法人有計畫地在建倉，不是一日行情，趨勢較可靠。',
    score: '≥ 5天 → 25分　≥ 3天 → 15分　≥ 1天 → 5分',
  },
  {
    key: 'consensus',
    label: '外資投信共識',
    emoji: '🤝',
    desc: '近5日外資和投信是否同時買超。外資代表國際資金，投信代表國內法人，兩者同向代表「內外共識」，籌碼支撐較強。',
    score: '兩者同買 → 20分　其中一方 → 10分',
  },
];

const ALL_OPEN_PARAMS = {
  markets: [] as string[],
  sectors: [] as string[],
  min_eps_forecast: -9999,
  min_gross_margin: -9999,
  min_revenue_yoy: -9999,
  max_pe: 9999,
  min_dividend_yield: 0,
  max_pb: 9999,
  foreign_net_positive: false,
  trust_net_positive: false,
  max_margin_ratio: 9999,
  max_margin_change_pct: 9999,
  above_ma20: false,
  above_ma60: false,
  max_kd_k: 100,
  min_rsi: 0,
  max_rsi: 100,
  min_quality_score: 0,
  min_activity_score: 0,
};

function ScoreBar({ score }: { score: number }) {
  const color = score >= 80 ? 'bg-red-500' : score >= 60 ? 'bg-orange-400' : score >= 40 ? 'bg-yellow-500' : 'bg-gray-600';
  return (
    <div className="flex items-center gap-2">
      <div className="w-24 h-2 bg-[#0f0f1e] rounded overflow-hidden">
        <div className={`h-full rounded transition-all ${color}`} style={{ width: `${score}%` }} />
      </div>
      <span className={`text-xs font-mono font-bold ${score >= 80 ? 'text-red-400' : score >= 60 ? 'text-orange-400' : score >= 40 ? 'text-yellow-400' : 'text-gray-500'}`}>
        {score}
      </span>
    </div>
  );
}

function Stars({ score }: { score: number }) {
  const stars = score >= 90 ? 5 : score >= 70 ? 4 : score >= 50 ? 3 : score >= 30 ? 2 : 1;
  return (
    <span className="text-xs">
      {'★'.repeat(stars)}<span className="text-gray-700">{'★'.repeat(5 - stars)}</span>
    </span>
  );
}

function DirectionBadge({ positive, label }: { positive: boolean; label: string }) {
  return (
    <span className={`inline-flex items-center gap-0.5 text-xs px-1.5 py-0.5 rounded font-mono ${
      positive ? 'bg-red-500/20 text-red-400' : 'bg-green-900/30 text-gray-500'
    }`}>
      {positive ? '↑' : '↓'}{label}
    </span>
  );
}

function SectorStocksPanel({ industry, onClose }: { industry: string; onClose: () => void }) {
  const [stocks, setStocks] = useState<StockResult[]>([]);
  const [loading, setLoading] = useState(true);
  const navigate = useNavigate();

  useEffect(() => {
    screenerApi.run({ ...ALL_OPEN_PARAMS, sectors: [industry] })
      .then(r => {
        const sorted = [...r.results].sort((a, b) => (b.activity_score ?? 0) - (a.activity_score ?? 0));
        setStocks(sorted);
      })
      .catch(() => setStocks([]))
      .finally(() => setLoading(false));
  }, [industry]);

  return (
    <tr>
      <td colSpan={7} className="bg-[#0f0f1e] border-t border-[#3a3a5a] px-3 py-3">
        <div className="flex items-center justify-between mb-2">
          <span className="text-xs text-gray-400 font-semibold">{industry} 族群個股（活躍度排序）</span>
          <button onClick={onClose} className="text-gray-600 hover:text-gray-300 text-xs px-2">✕ 收起</button>
        </div>
        {loading ? (
          <div className="text-gray-600 text-xs py-2">載入中...</div>
        ) : stocks.length === 0 ? (
          <div className="text-gray-600 text-xs py-2">無資料</div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr className="text-gray-600 border-b border-[#2a2a4a]">
                  <th className="text-left py-1 pr-3">代號</th>
                  <th className="text-left py-1 pr-3">名稱</th>
                  <th className="text-right py-1 pr-3">股價</th>
                  <th className="text-right py-1 pr-3">今日%</th>
                  <th className="text-center py-1 pr-3" title="站上月線(MA20) / 季線(MA60)">均線位置</th>
                  <th className="text-right py-1 pr-3" title="今日成交量 / 近5日均量">量比</th>
                  <th className="text-right py-1 pr-3" title="RSI 14日">RSI</th>
                  <th className="text-right py-1 pr-3">品質</th>
                  <th className="text-right py-1">活躍</th>
                </tr>
              </thead>
              <tbody>
                {stocks.map(s => {
                  const pct = s.price_change_pct;
                  const pctColor = pct == null ? 'text-gray-500' : pct > 0 ? 'text-red-400' : pct < 0 ? 'text-green-400' : 'text-gray-400';
                  const rsi = s.rsi14;
                  const rsiColor = rsi == null ? 'text-gray-500' : rsi >= 70 ? 'text-red-400' : rsi >= 50 ? 'text-orange-400' : 'text-gray-400';
                  const vr = s.volume_ratio;
                  const vrColor = vr == null ? 'text-gray-500' : vr >= 2 ? 'text-red-400' : vr >= 1.2 ? 'text-orange-400' : 'text-gray-400';
                  return (
                    <tr key={s.symbol}
                      className="border-t border-[#1a1a2e] hover:bg-[#2a2a4a]/40 cursor-pointer"
                      onClick={() => navigate(`/stock/${s.symbol}`)}>
                      <td className="py-1 pr-3 text-[#7c83fd] font-mono font-semibold">{s.symbol}</td>
                      <td className="py-1 pr-3 text-gray-300">{s.name}</td>
                      <td className="py-1 pr-3 text-right font-mono text-white">{s.price ?? '-'}</td>
                      <td className={`py-1 pr-3 text-right font-mono ${pctColor}`}>
                        {pct != null ? `${pct > 0 ? '+' : ''}${pct.toFixed(2)}%` : '-'}
                      </td>
                      <td className="py-1 pr-3">
                        <div className="flex gap-1 justify-center">
                          <span className={`text-[10px] px-1 rounded ${s.above_ma20 ? 'bg-red-500/20 text-red-400' : 'bg-gray-800 text-gray-600'}`}>MA20</span>
                          <span className={`text-[10px] px-1 rounded ${s.above_ma60 ? 'bg-orange-500/20 text-orange-400' : 'bg-gray-800 text-gray-600'}`}>MA60</span>
                        </div>
                      </td>
                      <td className={`py-1 pr-3 text-right font-mono text-xs ${vrColor}`}>
                        {vr != null ? `${vr}x` : '-'}
                      </td>
                      <td className={`py-1 pr-3 text-right font-mono text-xs ${rsiColor}`}>
                        {rsi != null ? rsi.toFixed(0) : '-'}
                      </td>
                      <td className="py-1 pr-3 text-right">
                        <span className={`font-mono ${(s.quality_score ?? 0) >= 70 ? 'text-blue-300 font-bold' : 'text-blue-400'}`}>
                          {s.quality_score ?? '-'}
                        </span>
                      </td>
                      <td className="py-1 text-right">
                        <span className={`font-mono ${(s.activity_score ?? 0) >= 70 ? 'text-orange-300 font-bold' : 'text-orange-400'}`}>
                          {s.activity_score ?? '-'}
                        </span>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </td>
    </tr>
  );
}

export function SectorStrength() {
  const [data, setData] = useState<SectorStrength[]>([]);
  const [loading, setLoading] = useState(true);
  const [showGuide, setShowGuide] = useState(false);
  const [expandedIndustry, setExpandedIndustry] = useState<string | null>(null);
  const [lastUpdated, setLastUpdated] = useState<string | null>(null);

  useEffect(() => {
    chipsApi.sectorStrength()
      .then(setData)
      .catch(() => setData([]))
      .finally(() => setLoading(false));
    syncApi.status().then(logs => {
      const log = logs.find(l => l.sync_type === 'chips' && l.status === 'success');
      if (log?.finished_at) {
        const d = new Date(log.finished_at + 'Z');
        setLastUpdated(d.toLocaleString('zh-TW', {
          timeZone: 'Asia/Taipei',
          month: '2-digit', day: '2-digit',
          hour: '2-digit', minute: '2-digit',
        }));
      }
    }).catch(() => {});
  }, []);

  const top3 = data.slice(0, 3);

  const toggleExpand = (industry: string) => {
    setExpandedIndustry(prev => prev === industry ? null : industry);
  };

  return (
    <div className="flex-1 p-3 md:p-6 overflow-auto">
      <div className="flex items-baseline gap-3 mb-1 flex-wrap">
        <h1 className="text-lg font-bold text-white">🔥 強勢族群</h1>
        <span className="text-xs text-gray-500">綜合 RS × 同步比例 × 法人連買天數 × 共識</span>
        {lastUpdated
          ? <span className="text-xs text-gray-500">籌碼更新：{lastUpdated}</span>
          : null}
        <span className="text-xs text-gray-600">每日 16:00 更新（16:00 前顯示昨日資料）</span>
      </div>

      <button
        onClick={() => setShowGuide(v => !v)}
        className="text-xs text-[#7c83fd] hover:underline mb-3 block"
      >
        {showGuide ? '▲ 收起判斷依據說明' : '▼ 怎麼判斷強勢族群？（點展開）'}
      </button>

      {showGuide && (
        <div className="mb-4 bg-[#1a1a2e] border border-[#2a2a4a] rounded-lg p-4 flex flex-col gap-3">
          <p className="text-xs text-gray-400 leading-relaxed">
            強勢族群 = 「有人在買」+「買了有效」+「不是只買一兩支」+「不是只買一天」。
            以下四個指標各自獨立評分，加總得出 0~100 分的綜合強度。
          </p>
          <div className="grid grid-cols-1 gap-2">
            {INDICATORS.map(ind => (
              <div key={ind.key} className="bg-[#0f0f1e] rounded p-3">
                <div className="flex items-center gap-2 mb-1">
                  <span>{ind.emoji}</span>
                  <span className="text-xs font-semibold text-white">{ind.label}</span>
                  <span className="text-[10px] text-gray-600 ml-auto">{ind.score}</span>
                </div>
                <p className="text-xs text-gray-400 leading-relaxed">{ind.desc}</p>
              </div>
            ))}
          </div>
          <p className="text-[10px] text-gray-600">
            ※ RS 以近20個交易日計算。Breadth 為今日數據。法人連買天數以外資+投信合計為準。
            台灣市場慣例：紅色=上漲/買超（利多），綠色=下跌/賣超（利空）。
          </p>
        </div>
      )}

      {loading ? (
        <div className="text-gray-500 text-sm py-12 text-center">計算中...</div>
      ) : data.length === 0 ? (
        <div className="text-gray-500 text-sm py-12 text-center space-y-1">
          <div>尚無資料</div>
          <div className="text-xs text-gray-600">
            籌碼資料（法人連買、共識）每日約 <span className="text-gray-400">15:35</span> 自動同步
          </div>
        </div>
      ) : (
        <div className="flex flex-col gap-4">

          {/* Top 3 卡片 */}
          <div className="grid grid-cols-3 gap-3">
            {top3.map((item, i) => (
              <div key={item.industry}
                onClick={() => toggleExpand(item.industry)}
                className={`bg-[#1a1a2e] rounded-lg p-3 border cursor-pointer transition-colors hover:brightness-110 ${
                  i === 0 ? 'border-red-500/40' : i === 1 ? 'border-orange-500/30' : 'border-yellow-500/20'
                } ${expandedIndustry === item.industry ? 'ring-1 ring-[#7c83fd]' : ''}`}>
                <div className="flex items-start justify-between mb-2">
                  <span className="text-[10px] text-gray-500">#{i + 1}</span>
                  <Stars score={item.score} />
                </div>
                <p className={`font-bold text-sm mb-1 ${i === 0 ? 'text-red-400' : i === 1 ? 'text-orange-400' : 'text-yellow-400'}`}>
                  {item.industry}
                </p>
                <div className="flex flex-col gap-1 text-[10px] text-gray-400">
                  <span>RS {item.rel_rs >= 0 ? '+' : ''}{item.rel_rs}% vs 大盤</span>
                  <span>同步上漲 {item.breadth}%</span>
                  <span>連買 {item.consecutive_days} 天</span>
                  <div className="flex gap-1 mt-1 flex-wrap">
                    <DirectionBadge positive={item.foreign_positive} label="外資" />
                    <DirectionBadge positive={item.trust_positive} label="投信" />
                  </div>
                </div>
                <div className="mt-2">
                  <ScoreBar score={item.score} />
                </div>
                <p className="text-[10px] text-gray-600 mt-1">點擊看族群個股 →</p>
              </div>
            ))}
          </div>

          {/* 完整排名表 */}
          <div className="bg-[#1a1a2e] border border-[#2a2a4a] rounded-lg overflow-hidden">
            <table className="w-full text-xs">
              <thead>
                <tr className="bg-[#2a2a4a] text-gray-400">
                  <th className="px-3 py-2 text-left w-6">#</th>
                  <th className="px-3 py-2 text-left">族群</th>
                  <th className="px-3 py-2 text-right" title="近20日族群漲幅 vs 大盤差值">RS vs 大盤</th>
                  <th className="px-3 py-2 text-right" title="今日族群內上漲個股比例">同步%</th>
                  <th className="px-3 py-2 text-right" title="外資+投信連續買超天數">連買天</th>
                  <th className="px-3 py-2 text-center" title="近5日外資/投信方向">外資/投信</th>
                  <th className="px-3 py-2 text-left w-36">綜合強度</th>
                </tr>
              </thead>
              <tbody>
                {data.map((row, idx) => (
                  <>
                    <tr key={row.industry}
                      onClick={() => toggleExpand(row.industry)}
                      className={`border-t border-[#2a2a4a] cursor-pointer transition-colors ${
                        expandedIndustry === row.industry
                          ? 'bg-[#7c83fd]/10'
                          : idx < 3 ? 'hover:bg-red-500/5' : 'hover:bg-[#2a2a4a]/50'
                      }`}>
                      <td className="px-3 py-2 text-gray-600">{idx + 1}</td>
                      <td className="px-3 py-2">
                        <span className={`font-medium ${idx < 3 ? 'text-white' : 'text-gray-300'}`}>
                          {row.industry}
                        </span>
                        <span className="text-gray-600 ml-1">({row.stock_count})</span>
                        <span className="text-gray-600 ml-1 text-[10px]">
                          {expandedIndustry === row.industry ? '▲' : '▼'}
                        </span>
                      </td>
                      <td className={`px-3 py-2 text-right font-mono ${row.rel_rs >= 0 ? 'text-red-400' : 'text-green-400'}`}>
                        {row.rel_rs >= 0 ? '+' : ''}{row.rel_rs}%
                      </td>
                      <td className={`px-3 py-2 text-right font-mono ${row.breadth >= 70 ? 'text-red-400' : row.breadth >= 50 ? 'text-orange-400' : 'text-gray-400'}`}>
                        {row.breadth}%
                      </td>
                      <td className={`px-3 py-2 text-right font-mono ${row.consecutive_days >= 5 ? 'text-red-400' : row.consecutive_days >= 3 ? 'text-orange-400' : 'text-gray-400'}`}>
                        {row.consecutive_days}天
                      </td>
                      <td className="px-3 py-2">
                        <div className="flex gap-1 justify-center">
                          <DirectionBadge positive={row.foreign_positive} label="外" />
                          <DirectionBadge positive={row.trust_positive} label="投" />
                        </div>
                      </td>
                      <td className="px-3 py-2">
                        <ScoreBar score={row.score} />
                      </td>
                    </tr>
                    {expandedIndustry === row.industry && (
                      <SectorStocksPanel
                        key={`panel-${row.industry}`}
                        industry={row.industry}
                        onClose={() => setExpandedIndustry(null)}
                      />
                    )}
                  </>
                ))}
              </tbody>
            </table>
          </div>

          <p className="text-[10px] text-gray-700">
            RS = 近20日族群平均漲幅 − 全市場平均漲幅｜同步% = 今日上漲個股比例｜連買天 = 外資+投信合計連續正向天數｜點擊族群列展開個股
          </p>
        </div>
      )}
    </div>
  );
}
