import React, { useEffect, useState, useRef, Component, type ReactNode } from 'react';
import { useParams, useNavigate, useLocation } from 'react-router-dom';
import { stocksApi, watchlistApi } from '../api/client';
import { ChartPanel } from '../components/ChartPanel';
import { MetricCards } from '../components/MetricCards';
import { StockEvaluation } from '../components/StockEvaluation';
import { AnalystRatingsBlock } from '../components/AnalystRatingsBlock';
import { SupplyChainPanel } from '../components/stock-detail/SupplyChainPanel';
import { TechnicalScoreCard } from '../components/stock-detail/TechnicalScoreCard';
import { ChipsScoreCard } from '../components/stock-detail/ChipsScoreCard';
import { useStockScores } from '../hooks/useStockScores';
import { SectorRSCard } from '../components/stock-detail/SectorRSCard';
import { useSectorRS } from '../hooks/useSectorRS';
import type { StockDetail as StockDetailType, ChartData } from '../types/stock';

class EvalErrorBoundary extends Component<{ children: ReactNode }, { hasError: boolean }> {
  constructor(props: { children: ReactNode }) {
    super(props);
    this.state = { hasError: false };
  }
  static getDerivedStateFromError() { return { hasError: true }; }
  render() {
    if (this.state.hasError) return <div className="text-xs text-gray-500 p-2">評分卡載入失敗</div>;
    return this.props.children;
  }
}

type MobileTab = 'chart' | 'fundamental' | 'chips' | 'technical' | 'company' | 'analyst' | 'supply';

const MOBILE_TABS: { key: MobileTab; label: string }[] = [
  { key: 'chart',       label: 'K線' },
  { key: 'fundamental', label: '基本面' },
  { key: 'chips',       label: '籌碼' },
  { key: 'technical',   label: '技術' },
  { key: 'supply',      label: '供應鏈' },
  { key: 'company',     label: '公司' },
  { key: 'analyst',     label: '外資' },
];

export function StockDetail() {
  const { symbol } = useParams<{ symbol: string }>();
  const navigate = useNavigate();
  const location = useLocation();
  const fromSearch = (location.state as { from?: string } | null)?.from === 'search';
  const [stock, setStock] = useState<StockDetailType | null>(null);
  const [chart, setChart] = useState<ChartData | null>(null);
  const [loading, setLoading] = useState(true);
  const [watchlistStatus, setWatchlistStatus] = useState<'idle' | 'adding' | 'added' | 'error'>('idle');
  const [addedToList, setAddedToList] = useState<string | null>(null);
  const [mobileTab, setMobileTab] = useState<MobileTab>('chart');
  const { data: scores, loading: scoresLoading } = useStockScores(symbol ?? '');
  const [watchLists, setWatchLists] = useState<string[]>([]);
  const [showListPicker, setShowListPicker] = useState(false);
  const [activeSection, setActiveSection] = useState<'industry' | 'quant' | 'ratings' | 'company' | null>(null);
  const leftColRef = useRef<HTMLDivElement>(null);
  const middleColRef = useRef<HTMLDivElement>(null);
  const rightColRef = useRef<HTMLDivElement>(null);
  const companySectionRef = useRef<HTMLDivElement>(null);
  const { data: sectorRSData, loading: sectorRSLoading } = useSectorRS(symbol ?? '');

  useEffect(() => {
    if (!symbol) return;
    setLoading(true);
    stocksApi.getDetail(symbol)
      .then(s => setStock(s))
      .finally(() => setLoading(false));
    stocksApi.getChart(symbol)
      .then(c => setChart(c))
      .catch(() => setChart(null));
  }, [symbol]);

  useEffect(() => {
    watchlistApi.getOwners().then(lists => {
      const stored = (() => { try { return JSON.parse(localStorage.getItem('watchlist_lists') || '[]'); } catch { return []; } })();
      const merged = Array.from(new Set([...stored, ...lists]));
      setWatchLists(merged.length > 0 ? merged : ['預設']);
    }).catch(() => setWatchLists(['預設']));
  }, []);

  const handleAddWatchlist = async (listName: string) => {
    if (!symbol || watchlistStatus === 'adding') return;
    setWatchlistStatus('adding');
    setShowListPicker(false);
    try {
      await watchlistApi.add(symbol, listName);
      setAddedToList(listName);
      setWatchlistStatus('added');
      setTimeout(() => { setWatchlistStatus('idle'); setAddedToList(null); }, 800);
    } catch {
      setWatchlistStatus('error');
      setTimeout(() => setWatchlistStatus('idle'), 1500);
    }
  };

  const ANCHOR_REFS = {
    industry: middleColRef,
    quant: leftColRef,
    ratings: rightColRef,
    company: companySectionRef,
  } as const;

  const handleAnchorClick = (key: 'industry' | 'quant' | 'ratings' | 'company') => {
    setActiveSection(key);
    ANCHOR_REFS[key].current?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  };

  if (loading) return <div className="flex-1 p-6 text-gray-400 text-center pt-20">載入中...</div>;
  if (!stock) return <div className="flex-1 p-6 text-red-400">找不到 {symbol}</div>;

  const pctColor = stock.price_change_pct == null ? 'text-gray-400'
    : stock.price_change_pct > 0 ? 'text-red-400'
    : stock.price_change_pct < 0 ? 'text-green-400'
    : 'text-gray-400';

  const watchlistLabel = watchlistStatus === 'added' && addedToList
    ? `✓ ${addedToList}`
    : { idle: '⭐ 加入清單', adding: '...', added: '✓', error: '已存在' }[watchlistStatus];

  return (
    <div className="flex-1 overflow-auto">

      {/* ── Header ── */}
      <div className="px-3 md:px-6 pt-3 md:pt-5 pb-2 bg-[#0f0f1e] border-b border-[#2a2a4a]">
        <div className="flex items-center gap-2 mb-1">
          <button
            onClick={() => fromSearch ? navigate('/scanner') : navigate(-1)}
            className="text-gray-500 hover:text-white text-sm shrink-0"
          >
            ←
          </button>
          <span className="text-[#7c83fd] font-mono font-bold text-base">{stock.symbol}</span>
          <span className="text-white font-semibold text-sm truncate">{stock.name}</span>
          <div className="ml-auto flex items-center gap-2 shrink-0">
            <div className="relative">
              <button
                onClick={() => {
                  if (watchlistStatus === 'adding' || watchlistStatus === 'added') return;
                  if (watchLists.length <= 1) {
                    handleAddWatchlist(watchLists[0] ?? '預設');
                  } else {
                    setShowListPicker(p => !p);
                  }
                }}
                disabled={watchlistStatus === 'adding' || watchlistStatus === 'added'}
                className={`text-sm px-2.5 py-1 rounded border transition-colors ${
                  watchlistStatus === 'added' ? 'border-green-500 text-green-400'
                  : watchlistStatus === 'error' ? 'border-red-500 text-red-400'
                  : 'border-[#7c83fd] text-[#7c83fd] hover:bg-[#7c83fd] hover:text-white'
                }`}
              >
                {watchlistLabel}
              </button>
              {showListPicker && (
                <div
                  className="absolute right-0 top-9 z-50 bg-[#1a1a2e] border border-[#2a2a4a] rounded-lg shadow-xl py-1 min-w-[110px]"
                  onMouseLeave={() => setShowListPicker(false)}
                >
                  {watchLists.map(l => (
                    <button
                      key={l}
                      onClick={() => handleAddWatchlist(l)}
                      className="block w-full text-left text-xs px-3 py-2 text-gray-300 hover:bg-[#2a2a4a] hover:text-white whitespace-nowrap"
                    >
                      {l}
                    </button>
                  ))}
                </div>
              )}
            </div>
            <a
              href={`https://finance.yahoo.com/quote/${symbol}.TW`}
              target="_blank" rel="noreferrer"
              className="hidden md:block text-xs text-gray-400 hover:text-[#7c83fd] border border-[#2a2a4a] px-2 py-1 rounded"
            >
              Yahoo ↗
            </a>
          </div>
        </div>

        {/* 價格列 */}
        <div className="flex items-baseline gap-2 pl-6">
          <span className="text-2xl font-bold text-white font-mono">
            {stock.price?.toLocaleString() ?? '-'}
          </span>
          <span className="text-xs text-gray-500">元</span>
          {stock.price_change_pct != null && (
            <span className={`text-sm font-mono font-medium ${pctColor}`}>
              {stock.price_change_pct > 0 ? '+' : ''}{stock.price_change_pct.toFixed(2)}%
              {stock.price_change != null && (
                <span className="text-xs ml-1 opacity-70">
                  ({stock.price_change > 0 ? '+' : ''}{stock.price_change})
                </span>
              )}
            </span>
          )}
          {stock.industry && (
            <span className="text-xs text-gray-500 ml-1 hidden md:inline">{stock.industry}</span>
          )}
        </div>
      </div>

      {/* ── Desktop Layout ── */}
      <div className="hidden md:block">

        {/* K 線圖（全寬） */}
        <div className="px-6 pt-4">
          {chart && <ChartPanel data={chart} />}
        </div>

        {/* Anchor Tabs (sticky) */}
        <div className="sticky top-0 z-40 bg-[#0f0f1e] border-b border-[#2a2a4a] flex gap-1 px-6 py-1.5">
          {([
            { key: 'industry', label: '🗺 產業地圖' },
            { key: 'quant',    label: '📊 量化分析' },
            { key: 'ratings',  label: '📋 外資評等' },
            { key: 'company',  label: '📄 公司資訊' },
          ] as const).map(tab => (
            <button
              key={tab.key}
              onClick={() => handleAnchorClick(tab.key)}
              className={`text-xs px-3 py-1.5 rounded transition-colors ${
                activeSection === tab.key
                  ? 'bg-[#2a2a4a] text-[#7c83fd] font-semibold'
                  : 'text-gray-500 hover:text-gray-300'
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>

        {/* 三欄 Grid */}
        <div
          className="grid px-6 py-4 gap-4 items-start"
          style={{ gridTemplateColumns: '188px 1fr 208px' }}
        >
          {/* 左欄：量化評分 */}
          <div
            ref={leftColRef}
            className={`flex flex-col gap-3 transition-all rounded-xl ${
              activeSection === 'quant' ? 'ring-2 ring-[#7c83fd] ring-opacity-60 p-1' : ''
            }`}
          >
            <TechnicalScoreCard data={scores?.technical ?? null} loading={scoresLoading} />
            {scores?.chips !== undefined && (
              <ChipsScoreCard data={scores.chips} loading={scoresLoading} />
            )}
          </div>

          {/* 中欄：產業供應鏈 */}
          <div
            ref={middleColRef}
            className={`min-w-0 transition-all rounded-xl ${
              activeSection === 'industry' ? 'ring-2 ring-[#7c83fd] ring-opacity-60 p-1' : ''
            }`}
          >
            {symbol && <SupplyChainPanel symbol={symbol} stockName={stock?.name} />}
          </div>

          {/* 右欄：族群 RS + 外資評等 */}
          <div
            ref={rightColRef}
            className={`flex flex-col gap-3 transition-all rounded-xl ${
              activeSection === 'ratings' ? 'ring-2 ring-[#7c83fd] ring-opacity-60 p-1' : ''
            }`}
          >
            <SectorRSCard data={sectorRSData} loading={sectorRSLoading} />
            <EvalErrorBoundary>
              <AnalystRatingsBlock symbol={symbol} singleRow />
            </EvalErrorBoundary>
          </div>
        </div>

        {/* 公司資訊 Section */}
        <div
          ref={companySectionRef}
          className={`px-6 pb-6 transition-all ${
            activeSection === 'company' ? 'ring-2 ring-[#7c83fd] ring-opacity-60 mx-6 mb-6 rounded-xl p-2' : ''
          }`}
        >
          <div className="text-xs font-semibold text-gray-500 mb-3 uppercase tracking-wide">公司資訊</div>
          <div className="grid gap-3" style={{ gridTemplateColumns: 'repeat(4, 1fr)' }}>
            {/* 品質評分 */}
            <div className="bg-[#1a1a2e] rounded-xl p-4">
              <div className="text-xs text-gray-500 mb-1">品質評分</div>
              <div className="text-2xl font-bold text-[#7c83fd]">
                {stock.quality_score != null ? stock.quality_score : '—'}
              </div>
            </div>
            {/* 基本面 */}
            <div className="bg-[#1a1a2e] rounded-xl p-4 space-y-1">
              <div className="text-xs text-gray-500 mb-1">基本面</div>
              <div className="text-xs text-gray-400">EPS(TTM) <span className="text-white">{(stock as any).eps_ttm != null ? (stock as any).eps_ttm : '—'}</span></div>
              <div className="text-xs text-gray-400">本益比 <span className="text-white">{stock.pe != null ? stock.pe.toFixed(1) : '—'}</span></div>
              <div className="text-xs text-gray-400">PB 比 <span className="text-white">{stock.pb_ratio != null ? stock.pb_ratio.toFixed(2) : '—'}</span></div>
              <div className="text-xs text-gray-400">殖利率 <span className="text-white">{stock.dividend_yield != null ? stock.dividend_yield.toFixed(2) + '%' : '—'}</span></div>
            </div>
            {/* 財務 */}
            <div className="bg-[#1a1a2e] rounded-xl p-4 space-y-1">
              <div className="text-xs text-gray-500 mb-1">財務</div>
              <div className="text-xs text-gray-400">毛利率 <span className="text-white">{stock.gross_margin != null ? stock.gross_margin.toFixed(1) + '%' : '—'}</span></div>
              <div className="text-xs text-gray-400">YoY 營收 <span className="text-white">{stock.revenue_yoy != null ? (stock.revenue_yoy > 0 ? '+' : '') + stock.revenue_yoy.toFixed(1) + '%' : '—'}</span></div>
              <div className="text-xs text-gray-400">營業利益率 <span className="text-white">{(stock as any).op_margin != null ? (stock as any).op_margin.toFixed(1) + '%' : '—'}</span></div>
              <div className="text-xs text-gray-400">淨利率 <span className="text-white">{(stock as any).net_margin != null ? (stock as any).net_margin.toFixed(1) + '%' : '—'}</span></div>
            </div>
            {/* 公司 */}
            <div className="bg-[#1a1a2e] rounded-xl p-4 space-y-1">
              <div className="text-xs text-gray-500 mb-1">公司</div>
              <div className="text-xs text-gray-400">產業 <span className="text-white">{stock.industry ?? '—'}</span></div>
              <div className="text-xs text-gray-400">市場 <span className="text-white">{stock.market ?? '—'}</span></div>
              <div className="text-xs text-gray-400">上市日 <span className="text-white">{stock.listing_date ?? '—'}</span></div>
              <div className="text-xs text-gray-400">實收資本 <span className="text-white">{stock.paid_capital != null ? (stock.paid_capital / 100000000).toFixed(1) + ' 億' : '—'}</span></div>
            </div>
          </div>
        </div>
      </div>

      {/* ── Mobile Layout ── */}
      <div className="md:hidden">
        {/* Tab bar */}
        <div className="flex border-b border-[#2a2a4a] bg-[#0f0f1e] sticky top-0 z-10">
          {MOBILE_TABS.map(tab => (
            <button
              key={tab.key}
              onClick={() => setMobileTab(tab.key)}
              className={`flex-1 py-2 text-xs font-medium transition-colors ${
                mobileTab === tab.key
                  ? 'text-[#7c83fd] border-b-2 border-[#7c83fd]'
                  : 'text-gray-500 hover:text-gray-300'
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>

        {/* Tab content */}
        <div className="p-3">
          {mobileTab === 'chart' && (
            <div>
              {chart ? <ChartPanel data={chart} /> : (
                <div className="text-gray-500 text-sm text-center py-12">無 K 線資料</div>
              )}
            </div>
          )}

          {mobileTab === 'fundamental' && (
            <MobileFundamental stock={stock} />
          )}

          {mobileTab === 'chips' && (
            <MobileChips stock={stock} />
          )}

          {mobileTab === 'technical' && (
            <MobileTechnical stock={stock} />
          )}

          {mobileTab === 'company' && (
            <EvalErrorBoundary>
              <StockEvaluation stock={stock} mobileOnly="company" />
            </EvalErrorBoundary>
          )}

          {mobileTab === 'supply' && symbol && (
            <SupplyChainPanel symbol={symbol} stockName={stock?.name} />
          )}

          {mobileTab === 'analyst' && (
            <EvalErrorBoundary>
              <AnalystRatingsBlock symbol={symbol} />
            </EvalErrorBoundary>
          )}
        </div>
      </div>

    </div>
  );
}

/* ── Mobile metric sections ── */

const fmt = (v: number | null | undefined, digits = 1) =>
  v == null ? '-' : v.toFixed(digits);

function MetaRow({ label, value, color }: { label: string; value: React.ReactNode; color?: string }) {
  return (
    <div className="flex justify-between items-center py-2 border-b border-[#1a1a2e]">
      <span className="text-gray-400 text-sm">{label}</span>
      <span className={`text-sm font-medium ${color || 'text-white'}`}>{value}</span>
    </div>
  );
}

function SectionTitle({ children }: { children: React.ReactNode }) {
  return <div className="text-xs text-gray-500 font-semibold uppercase tracking-wide pt-3 pb-1">{children}</div>;
}

function MobileFundamental({ stock }: { stock: StockDetailType }) {
  const evalPct = stock.quality_score ?? null;
  return (
    <div className="flex flex-col">
      {evalPct != null && (
        <div className={`mb-3 text-center p-3 rounded-lg border ${
          evalPct >= 75 ? 'bg-blue-500/10 border-blue-500/30' : evalPct >= 50 ? 'bg-yellow-500/10 border-yellow-500/20' : 'bg-[#1a1a2e] border-[#2a2a4a]'
        }`}>
          <div className="text-gray-400 text-xs mb-0.5">品質評分</div>
          <div className={`text-3xl font-bold font-mono ${evalPct >= 75 ? 'text-blue-300' : evalPct >= 55 ? 'text-blue-400' : 'text-gray-400'}`}>
            {evalPct}
          </div>
        </div>
      )}
      <SectionTitle>基本面</SectionTitle>
      <MetaRow label="EPS (TTM)" value={stock.eps_forecast != null ? `${stock.eps_forecast.toFixed(2)} 元` : '-'} color={stock.eps_forecast != null ? (stock.eps_forecast >= 0 ? 'text-green-400' : 'text-red-400') : 'text-gray-500'} />
      <MetaRow label="本益比 PE" value={stock.pe != null ? `${stock.pe.toFixed(1)} x` : '-'} color={stock.pe != null && stock.pe <= 20 ? 'text-green-400' : undefined} />
      <MetaRow label="股價淨值比 PB" value={stock.pb_ratio != null ? `${fmt(stock.pb_ratio)} x` : '-'} />
      <MetaRow label="殖利率" value={stock.dividend_yield != null ? `${fmt(stock.dividend_yield)}%` : '-'} color="text-yellow-400" />
      <SectionTitle>財務</SectionTitle>
      <MetaRow label="毛利率" value={stock.gross_margin != null ? `${fmt(stock.gross_margin)}%` : '無資料'} color={stock.gross_margin != null ? 'text-green-400' : 'text-gray-500'} />
      <MetaRow label="YoY 營收" value={stock.revenue_yoy != null ? `${stock.revenue_yoy >= 0 ? '+' : ''}${fmt(stock.revenue_yoy)}%` : '無資料'} color={stock.revenue_yoy == null ? 'text-gray-500' : stock.revenue_yoy >= 0 ? 'text-green-400' : 'text-red-400'} />
    </div>
  );
}

function MobileChips({ stock }: { stock: StockDetailType }) {
  const evalPct = stock.activity_score ?? null;
  const fmtLots = (v: number | null | undefined) =>
    v == null ? '-' : `${Math.round(v / 1000).toLocaleString()} 張`;
  const netColor = (v: number | null | undefined) =>
    v == null ? 'text-gray-500' : v > 0 ? 'text-red-400' : v < 0 ? 'text-green-400' : 'text-gray-400';
  return (
    <div className="flex flex-col">
      {evalPct != null && (
        <div className={`mb-3 text-center p-3 rounded-lg border ${
          evalPct >= 75 ? 'bg-orange-500/10 border-orange-500/30' : evalPct >= 50 ? 'bg-yellow-500/10 border-yellow-500/20' : 'bg-[#1a1a2e] border-[#2a2a4a]'
        }`}>
          <div className="text-gray-400 text-xs mb-0.5">活躍評分</div>
          <div className={`text-3xl font-bold font-mono ${evalPct >= 75 ? 'text-orange-300' : evalPct >= 55 ? 'text-orange-400' : 'text-gray-400'}`}>
            {evalPct}
          </div>
        </div>
      )}
      <SectionTitle>三大法人 {stock.chips_date && <span className="text-gray-600 normal-case">（{stock.chips_date.slice(5).replace('-', '/')}）</span>}</SectionTitle>
      <MetaRow label="外資" value={fmtLots(stock.foreign_net_today)} color={netColor(stock.foreign_net_today)} />
      <MetaRow label="投信" value={fmtLots(stock.trust_net_today)} color={netColor(stock.trust_net_today)} />
      <MetaRow label="自營商" value={fmtLots(stock.dealer_net_today)} color={netColor(stock.dealer_net_today)} />
      <SectionTitle>融資融券</SectionTitle>
      <MetaRow label="融資餘額" value={stock.margin_balance != null ? `${stock.margin_balance.toLocaleString()} 張` : '-'} />
      <MetaRow label="券資比" value={stock.margin_ratio != null ? `${stock.margin_ratio.toFixed(1)}%` : '-'} />
      <MetaRow label="融資增減%" value={stock.margin_change_pct != null ? `${stock.margin_change_pct > 0 ? '+' : ''}${stock.margin_change_pct}%` : '-'} color={stock.margin_change_pct == null ? undefined : stock.margin_change_pct <= -5 ? 'text-green-400' : stock.margin_change_pct >= 5 ? 'text-red-400' : undefined} />
    </div>
  );
}

function MobileTechnical({ stock }: { stock: StockDetailType }) {
  return (
    <div className="flex flex-col">
      <SectionTitle>均線位置</SectionTitle>
      <MetaRow label="站上月線 MA20" value={stock.above_ma20 ? '✓ 是' : '✗ 否'} color={stock.above_ma20 ? 'text-green-400' : 'text-red-400'} />
      <MetaRow label="站上季線 MA60" value={stock.above_ma60 ? '✓ 是' : '✗ 否'} color={stock.above_ma60 ? 'text-green-400' : 'text-red-400'} />
      <SectionTitle>量能</SectionTitle>
      <MetaRow label="今日成交量" value={stock.volume_today != null ? `${Math.round(stock.volume_today / 1000).toLocaleString()} 張` : '-'} />
      <MetaRow label="量比 (vs MA5)" value={stock.volume_ratio != null ? `${stock.volume_ratio.toFixed(2)} x` : '-'} color={stock.volume_ratio == null ? undefined : stock.volume_ratio >= 2 ? 'text-yellow-400' : stock.volume_ratio >= 1.5 ? 'text-yellow-300' : undefined} />
      <SectionTitle>指標</SectionTitle>
      <MetaRow label="KD（K值）" value={stock.kd_k != null ? stock.kd_k.toFixed(1) : '-'} />
      <MetaRow label="RSI（14日）" value={stock.rsi14 != null ? stock.rsi14.toFixed(1) : '-'} color={stock.rsi14 == null ? undefined : stock.rsi14 >= 70 ? 'text-red-400' : stock.rsi14 <= 30 ? 'text-green-400' : undefined} />
    </div>
  );
}
