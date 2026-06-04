import React from 'react';
import type { StockDetail } from '../types/stock';

interface Props { stock: StockDetail; mobileOnly?: 'company' }

interface ScoreItem {
  label: string;
  score: number;
  max: number;
  note: string;
}

function calcScores(stock: StockDetail): {
  qualityItems: ScoreItem[]; qualityRaw: number; qualityMax: number; qualityPct: number;
  activityItems: ScoreItem[]; activityRaw: number; activityMax: number; activityPct: number;
} {
  const qualityItems: ScoreItem[] = [];
  const activityItems: ScoreItem[] = [];

  // --- 品質分 (基本面 + 券資比) max raw = 48 ---
  let eps_score = 0, eps_note = '無資料';
  if (stock.eps_forecast != null) {
    if (stock.eps_forecast > 5) { eps_score = 12; eps_note = `EPS ${stock.eps_forecast.toFixed(2)} 元（優）`; }
    else if (stock.eps_forecast > 2) { eps_score = 9; eps_note = `EPS ${stock.eps_forecast.toFixed(2)} 元（良）`; }
    else if (stock.eps_forecast > 0) { eps_score = 5; eps_note = `EPS ${stock.eps_forecast.toFixed(2)} 元（尚可）`; }
    else { eps_note = `EPS ${stock.eps_forecast.toFixed(2)} 元（虧損）`; }
  }
  qualityItems.push({ label: 'EPS(TTM)', score: eps_score, max: 12, note: eps_note });

  let pe_score = 0, pe_note = '無資料';
  if (stock.pe != null && stock.eps_forecast != null && stock.eps_forecast > 0) {
    if (stock.pe <= 12) { pe_score = 10; pe_note = `PE ${stock.pe.toFixed(1)}x（極低估）`; }
    else if (stock.pe <= 20) { pe_score = 8; pe_note = `PE ${stock.pe.toFixed(1)}x（合理）`; }
    else if (stock.pe <= 30) { pe_score = 4; pe_note = `PE ${stock.pe.toFixed(1)}x（偏貴）`; }
    else { pe_note = `PE ${stock.pe.toFixed(1)}x（過高）`; }
  }
  qualityItems.push({ label: '本益比', score: pe_score, max: 10, note: pe_note });

  let gm_score = 0, gm_note = '無資料';
  if (stock.gross_margin != null) {
    if (stock.gross_margin >= 50) { gm_score = 10; gm_note = `毛利率 ${stock.gross_margin.toFixed(1)}%（優）`; }
    else if (stock.gross_margin >= 30) { gm_score = 7; gm_note = `毛利率 ${stock.gross_margin.toFixed(1)}%（良）`; }
    else if (stock.gross_margin >= 15) { gm_score = 4; gm_note = `毛利率 ${stock.gross_margin.toFixed(1)}%（尚可）`; }
    else { gm_score = 1; gm_note = `毛利率 ${stock.gross_margin.toFixed(1)}%（低）`; }
  }
  qualityItems.push({ label: '毛利率', score: gm_score, max: 10, note: gm_note });

  let yoy_score = 0, yoy_note = '無資料';
  if (stock.revenue_yoy != null) {
    if (stock.revenue_yoy >= 20) { yoy_score = 8; yoy_note = `YoY +${stock.revenue_yoy.toFixed(1)}%（高成長）`; }
    else if (stock.revenue_yoy >= 5) { yoy_score = 6; yoy_note = `YoY +${stock.revenue_yoy.toFixed(1)}%（成長）`; }
    else if (stock.revenue_yoy >= 0) { yoy_score = 3; yoy_note = `YoY ${stock.revenue_yoy.toFixed(1)}%（持平）`; }
    else { yoy_note = `YoY ${stock.revenue_yoy.toFixed(1)}%（衰退）`; }
  }
  qualityItems.push({ label: 'YoY 營收', score: yoy_score, max: 8, note: yoy_note });

  let margin_score = 4, margin_note = '無資料';
  if (stock.margin_ratio != null) {
    if (stock.margin_ratio <= 10) { margin_score = 8; margin_note = `券資比 ${stock.margin_ratio.toFixed(1)}%（低，健康）`; }
    else if (stock.margin_ratio <= 25) { margin_score = 5; margin_note = `券資比 ${stock.margin_ratio.toFixed(1)}%（中等）`; }
    else if (stock.margin_ratio <= 50) { margin_score = 2; margin_note = `券資比 ${stock.margin_ratio.toFixed(1)}%（偏高）`; }
    else { margin_score = 0; margin_note = `券資比 ${stock.margin_ratio.toFixed(1)}%（高，風險）`; }
  }
  qualityItems.push({ label: '券資比', score: margin_score, max: 8, note: margin_note });

  const qualityRaw = qualityItems.reduce((s, i) => s + i.score, 0);
  const qualityMax = 48;
  const qualityPct = Math.round(qualityRaw / qualityMax * 100);

  // --- 活躍度分 (外資+投信+量比+月線+RSI) max raw = 52 ---
  let foreign_score = 0, foreign_note = '無資料';
  if (stock.foreign_net_today != null) {
    const lots = Math.round(stock.foreign_net_today / 1000);
    if (lots > 5000) { foreign_score = 12; foreign_note = `外資買超 +${lots.toLocaleString()} 張（大買）`; }
    else if (lots > 0) { foreign_score = 8; foreign_note = `外資買超 +${lots.toLocaleString()} 張`; }
    else if (lots > -1000) { foreign_score = 3; foreign_note = `外資賣超 ${lots.toLocaleString()} 張（小賣）`; }
    else { foreign_note = `外資賣超 ${lots.toLocaleString()} 張（大賣）`; }
  }
  activityItems.push({ label: '外資', score: foreign_score, max: 12, note: foreign_note });

  let trust_score = 0, trust_note = '無資料';
  if (stock.trust_net_today != null) {
    const tlots = Math.round(stock.trust_net_today / 1000);
    if (tlots > 500) { trust_score = 10; trust_note = `投信買超 +${tlots.toLocaleString()} 張`; }
    else if (tlots > 0) { trust_score = 7; trust_note = `投信買超 +${tlots.toLocaleString()} 張`; }
    else if (tlots >= -100) { trust_score = 3; trust_note = `投信賣超 ${tlots.toLocaleString()} 張（小賣）`; }
    else { trust_note = `投信賣超 ${tlots.toLocaleString()} 張`; }
  }
  activityItems.push({ label: '投信', score: trust_score, max: 10, note: trust_note });

  let vol_score = 4, vol_note = '無資料';
  if (stock.volume_ratio != null) {
    if (stock.volume_ratio >= 2) { vol_score = 10; vol_note = `量比 ${stock.volume_ratio.toFixed(2)}x（爆量）`; }
    else if (stock.volume_ratio >= 1.5) { vol_score = 8; vol_note = `量比 ${stock.volume_ratio.toFixed(2)}x（放量）`; }
    else if (stock.volume_ratio >= 0.8) { vol_score = 5; vol_note = `量比 ${stock.volume_ratio.toFixed(2)}x（正常）`; }
    else { vol_score = 2; vol_note = `量比 ${stock.volume_ratio.toFixed(2)}x（縮量）`; }
  }
  activityItems.push({ label: '量比', score: vol_score, max: 10, note: vol_note });

  const ma_score = stock.above_ma20 ? 10 : 2;
  activityItems.push({ label: '站上月線', score: ma_score, max: 10, note: stock.above_ma20 ? '站上 MA20（多方）' : '跌破 MA20（空方）' });

  let rsi_score = 5, rsi_note = '無資料';
  if (stock.rsi14 != null) {
    if (stock.rsi14 < 30) { rsi_score = 8; rsi_note = `RSI ${stock.rsi14.toFixed(1)}（超賣，反彈機會）`; }
    else if (stock.rsi14 <= 70) { rsi_score = 10; rsi_note = `RSI ${stock.rsi14.toFixed(1)}（健康區間）`; }
    else { rsi_score = 3; rsi_note = `RSI ${stock.rsi14.toFixed(1)}（超買，注意回落）`; }
  }
  activityItems.push({ label: 'RSI(14)', score: rsi_score, max: 10, note: rsi_note });

  const activityRaw = activityItems.reduce((s, i) => s + i.score, 0);
  const activityMax = 52;
  const activityPct = Math.round(activityRaw / activityMax * 100);

  return { qualityItems, qualityRaw, qualityMax, qualityPct, activityItems, activityRaw, activityMax, activityPct };
}

function calcScore(stock: StockDetail): { items: ScoreItem[]; total: number; max: number } {
  const items: ScoreItem[] = [];

  // --- 基本面 (40 pts) ---
  let eps_score = 0;
  let eps_note = '無資料';
  if (stock.eps_forecast != null) {
    if (stock.eps_forecast > 5) { eps_score = 12; eps_note = `EPS ${stock.eps_forecast.toFixed(2)} 元（優）`; }
    else if (stock.eps_forecast > 2) { eps_score = 9; eps_note = `EPS ${stock.eps_forecast.toFixed(2)} 元（良）`; }
    else if (stock.eps_forecast > 0) { eps_score = 5; eps_note = `EPS ${stock.eps_forecast.toFixed(2)} 元（尚可）`; }
    else { eps_score = 0; eps_note = `EPS ${stock.eps_forecast.toFixed(2)} 元（虧損）`; }
  }
  items.push({ label: 'EPS(TTM)', score: eps_score, max: 12, note: eps_note });

  let pe_score = 0;
  let pe_note = '無資料';
  if (stock.pe != null && stock.eps_forecast != null && stock.eps_forecast > 0) {
    if (stock.pe <= 12) { pe_score = 10; pe_note = `PE ${stock.pe.toFixed(1)}x（極低估）`; }
    else if (stock.pe <= 20) { pe_score = 8; pe_note = `PE ${stock.pe.toFixed(1)}x（合理）`; }
    else if (stock.pe <= 30) { pe_score = 4; pe_note = `PE ${stock.pe.toFixed(1)}x（偏貴）`; }
    else { pe_score = 0; pe_note = `PE ${stock.pe.toFixed(1)}x（過高）`; }
  }
  items.push({ label: '本益比', score: pe_score, max: 10, note: pe_note });

  let gm_score = 0;
  let gm_note = '無資料';
  if (stock.gross_margin != null) {
    if (stock.gross_margin >= 50) { gm_score = 10; gm_note = `毛利率 ${stock.gross_margin.toFixed(1)}%（優）`; }
    else if (stock.gross_margin >= 30) { gm_score = 7; gm_note = `毛利率 ${stock.gross_margin.toFixed(1)}%（良）`; }
    else if (stock.gross_margin >= 15) { gm_score = 4; gm_note = `毛利率 ${stock.gross_margin.toFixed(1)}%（尚可）`; }
    else { gm_score = 1; gm_note = `毛利率 ${stock.gross_margin.toFixed(1)}%（低）`; }
  }
  items.push({ label: '毛利率', score: gm_score, max: 10, note: gm_note });

  let yoy_score = 0;
  let yoy_note = '無資料';
  if (stock.revenue_yoy != null) {
    if (stock.revenue_yoy >= 20) { yoy_score = 8; yoy_note = `YoY +${stock.revenue_yoy.toFixed(1)}%（高成長）`; }
    else if (stock.revenue_yoy >= 5) { yoy_score = 6; yoy_note = `YoY +${stock.revenue_yoy.toFixed(1)}%（成長）`; }
    else if (stock.revenue_yoy >= 0) { yoy_score = 3; yoy_note = `YoY ${stock.revenue_yoy.toFixed(1)}%（持平）`; }
    else { yoy_score = 0; yoy_note = `YoY ${stock.revenue_yoy.toFixed(1)}%（衰退）`; }
  }
  items.push({ label: 'YoY 營收', score: yoy_score, max: 8, note: yoy_note });

  // --- 籌碼面 (30 pts) ---
  let foreign_score = 0;
  let foreign_note = '無資料';
  if (stock.foreign_net_today != null) {
    const lots = Math.round(stock.foreign_net_today / 1000);
    if (lots > 5000) { foreign_score = 12; foreign_note = `外資買超 +${lots.toLocaleString()} 張（大買）`; }
    else if (lots > 0) { foreign_score = 8; foreign_note = `外資買超 +${lots.toLocaleString()} 張`; }
    else if (lots > -1000) { foreign_score = 3; foreign_note = `外資賣超 ${lots.toLocaleString()} 張（小賣）`; }
    else { foreign_score = 0; foreign_note = `外資賣超 ${lots.toLocaleString()} 張（大賣）`; }
  }
  items.push({ label: '外資動向', score: foreign_score, max: 12, note: foreign_note });

  let trust_score = 0;
  let trust_note = '無資料';
  if (stock.trust_net_today != null) {
    const tlots = Math.round(stock.trust_net_today / 1000);
    if (tlots > 500) { trust_score = 10; trust_note = `投信買超 +${tlots.toLocaleString()} 張`; }
    else if (tlots > 0) { trust_score = 7; trust_note = `投信買超 +${tlots.toLocaleString()} 張`; }
    else if (tlots >= -100) { trust_score = 3; trust_note = `投信賣超 ${tlots.toLocaleString()} 張（小賣）`; }
    else { trust_score = 0; trust_note = `投信賣超 ${tlots.toLocaleString()} 張`; }
  }
  items.push({ label: '投信動向', score: trust_score, max: 10, note: trust_note });

  let margin_score = 5;
  let margin_note = '無資料';
  if (stock.margin_ratio != null) {
    if (stock.margin_ratio <= 10) { margin_score = 8; margin_note = `券資比 ${stock.margin_ratio.toFixed(1)}%（低，健康）`; }
    else if (stock.margin_ratio <= 25) { margin_score = 5; margin_note = `券資比 ${stock.margin_ratio.toFixed(1)}%（中等）`; }
    else if (stock.margin_ratio <= 50) { margin_score = 2; margin_note = `券資比 ${stock.margin_ratio.toFixed(1)}%（偏高）`; }
    else { margin_score = 0; margin_note = `券資比 ${stock.margin_ratio.toFixed(1)}%（高，風險）`; }
  }
  items.push({ label: '券資比', score: margin_score, max: 8, note: margin_note });

  // --- 技術面 (30 pts) ---
  const ma_score = stock.above_ma20 ? 10 : 2;
  items.push({ label: '站上月線', score: ma_score, max: 10, note: stock.above_ma20 ? '站上 MA20（多方）' : '跌破 MA20（空方）' });

  let rsi_score = 0;
  let rsi_note = '無資料';
  if (stock.rsi14 != null) {
    if (stock.rsi14 < 30) { rsi_score = 8; rsi_note = `RSI ${stock.rsi14.toFixed(1)}（超賣，反彈機會）`; }
    else if (stock.rsi14 <= 70) { rsi_score = 10; rsi_note = `RSI ${stock.rsi14.toFixed(1)}（健康區間）`; }
    else { rsi_score = 3; rsi_note = `RSI ${stock.rsi14.toFixed(1)}（超買，注意回落）`; }
  }
  items.push({ label: 'RSI(14)', score: rsi_score, max: 10, note: rsi_note });

  let vol_score = 5;
  let vol_note = '無資料';
  if (stock.volume_ratio != null) {
    if (stock.volume_ratio >= 2) { vol_score = 10; vol_note = `量比 ${stock.volume_ratio.toFixed(2)}x（爆量）`; }
    else if (stock.volume_ratio >= 1.5) { vol_score = 8; vol_note = `量比 ${stock.volume_ratio.toFixed(2)}x（放量）`; }
    else if (stock.volume_ratio >= 0.8) { vol_score = 5; vol_note = `量比 ${stock.volume_ratio.toFixed(2)}x（正常）`; }
    else { vol_score = 2; vol_note = `量比 ${stock.volume_ratio.toFixed(2)}x（縮量）`; }
  }
  items.push({ label: '量比', score: vol_score, max: 10, note: vol_note });

  const total = items.reduce((s, i) => s + i.score, 0);
  const max = items.reduce((s, i) => s + i.max, 0);
  return { items, total, max };
}

function getVerdict(pct: number): { label: string; color: string; bg: string } {
  if (pct >= 80) return { label: '強力建議買進', color: 'text-green-300', bg: 'bg-green-500/20 border-green-500/40' };
  if (pct >= 65) return { label: '建議買進', color: 'text-green-400', bg: 'bg-green-500/10 border-green-500/30' };
  if (pct >= 50) return { label: '持有觀望', color: 'text-yellow-400', bg: 'bg-yellow-500/10 border-yellow-500/30' };
  if (pct >= 35) return { label: '謹慎操作', color: 'text-orange-400', bg: 'bg-orange-500/10 border-orange-500/30' };
  return { label: '建議避開', color: 'text-red-400', bg: 'bg-red-500/10 border-red-500/30' };
}

const SECTION_LABELS: Record<string, string> = {
  'EPS(TTM)': '基本面',
  '本益比': '',
  '毛利率': '',
  'YoY 營收': '',
  '外資動向': '籌碼面',
  '投信動向': '',
  '券資比': '',
  '站上月線': '技術面',
  'RSI(14)': '',
  '量比': '',
};

export function StockEvaluation({ stock, mobileOnly }: Props) {
  const { qualityItems, qualityPct, activityItems, activityPct } = calcScores(stock);

  // Format listing date
  const listingDisplay = stock.listing_date
    ? new Date(stock.listing_date).toLocaleDateString('zh-TW', { year: 'numeric', month: '2-digit', day: '2-digit' })
    : null;

  if (mobileOnly === 'company') {
    const listingDisplay = stock.listing_date
      ? new Date(stock.listing_date).toLocaleDateString('zh-TW', { year: 'numeric', month: '2-digit', day: '2-digit' })
      : null;
    return <CompanySection stock={stock} listingDisplay={listingDisplay} />;
  }

  return (
    <div className="flex flex-col gap-3">

      {/* 公司資訊 */}
      <div className="bg-[#1a1a2e] border border-[#2a2a4a] rounded-lg p-3">
        <div className="flex items-center justify-between mb-2">
          <div className="text-[#a0a8ff] text-xs font-bold">🏢 公司資訊</div>
          <a
            href={`https://mops.twse.com.tw/mops/web/t05st03?TYPEK=${stock.market === 'OTC' ? 'otc' : 'sii'}&co_id=${stock.symbol}`}
            target="_blank" rel="noreferrer"
            className="text-[10px] text-gray-500 hover:text-[#7c83fd] border border-[#2a2a4a] px-1.5 py-0.5 rounded"
          >
            MOPS ↗
          </a>
        </div>
        <div className="flex flex-col gap-1.5 text-xs">
          {stock.industry && (
            <div className="flex justify-between gap-2">
              <span className="text-gray-400 shrink-0">產業</span>
              <span className="text-white text-right">{stock.industry}</span>
            </div>
          )}
          {stock.market && (
            <div className="flex justify-between gap-2">
              <span className="text-gray-400 shrink-0">市場</span>
              <span className="text-gray-300">{stock.market === 'TWSE' ? '上市（TWSE）' : stock.market === 'OTC' ? '上櫃（OTC）' : stock.market}</span>
            </div>
          )}
          {stock.paid_capital != null && (
            <div className="flex justify-between gap-2">
              <span className="text-gray-400 shrink-0">實收資本額</span>
              <span className="text-gray-300">{stock.paid_capital.toFixed(1)} 億</span>
            </div>
          )}
          {stock.founding_date && (
            <div className="flex justify-between gap-2">
              <span className="text-gray-400 shrink-0">成立日期</span>
              <span className="text-gray-300">{stock.founding_date}</span>
            </div>
          )}
          {listingDisplay && (
            <div className="flex justify-between gap-2">
              <span className="text-gray-400 shrink-0">上市日期</span>
              <span className="text-gray-300">{listingDisplay}</span>
            </div>
          )}
          {stock.chairman && (
            <div className="flex justify-between gap-2">
              <span className="text-gray-400 shrink-0">董事長</span>
              <span className="text-gray-300">{stock.chairman}</span>
            </div>
          )}
          {stock.ceo && stock.ceo !== stock.chairman && (
            <div className="flex justify-between gap-2">
              <span className="text-gray-400 shrink-0">總經理</span>
              <span className="text-gray-300 text-right max-w-[130px] truncate" title={stock.ceo}>{stock.ceo}</span>
            </div>
          )}
          {stock.spokesperson && (
            <div className="flex justify-between gap-2">
              <span className="text-gray-400 shrink-0">發言人</span>
              <span className="text-gray-300">{stock.spokesperson}</span>
            </div>
          )}
          {stock.phone && (
            <div className="flex justify-between gap-2">
              <span className="text-gray-400 shrink-0">電話</span>
              <span className="text-gray-300 font-mono text-[11px]">{stock.phone}</span>
            </div>
          )}
          {stock.address && (
            <div className="flex flex-col gap-0.5">
              <span className="text-gray-400">地址</span>
              <span className="text-gray-500 text-[10px] leading-snug">{stock.address}</span>
            </div>
          )}
          {stock.website && (
            <div className="flex justify-between gap-2">
              <span className="text-gray-400 shrink-0">官網</span>
              <a href={stock.website} target="_blank" rel="noreferrer"
                className="text-[#7c83fd] hover:underline truncate max-w-[130px]">
                {stock.website.replace(/^https?:\/\//, '')}
              </a>
            </div>
          )}
          {!stock.industry && !stock.listing_date && !stock.chairman && (
            <p className="text-gray-600">公司資訊尚未同步</p>
          )}
        </div>
      </div>

      {/* 品質分 */}
      <ScoreCard
        title="📊 基本面品質"
        score={qualityPct}
        items={qualityItems}
        barColor="bg-blue-400"
        scoreColor={qualityPct >= 75 ? 'text-blue-300' : qualityPct >= 55 ? 'text-blue-400' : 'text-gray-400'}
        hint="EPS・PE・毛利率・YoY・券資比"
      />

      {/* 活躍度分 */}
      <ScoreCard
        title="⚡ 市場活躍度"
        score={activityPct}
        items={activityItems}
        barColor="bg-orange-400"
        scoreColor={activityPct >= 75 ? 'text-orange-300' : activityPct >= 55 ? 'text-orange-400' : 'text-gray-400'}
        hint="外資・投信・量比・月線・RSI"
      />
    </div>
  );
}

function ScoreCard({ title, score, items, barColor, scoreColor, hint }: {
  title: string; score: number; items: ScoreItem[];
  barColor: string; scoreColor: string; hint: string;
}) {
  return (
    <div className="bg-[#1a1a2e] border border-[#2a2a4a] rounded-lg p-3">
      <div className="flex items-center justify-between mb-2">
        <div className="text-[#a0a8ff] text-xs font-bold">{title}</div>
        <div className="text-right">
          <span className={`text-xl font-bold font-mono ${scoreColor}`}>{score}</span>
          <span className="text-gray-600 text-xs"> / 100</span>
        </div>
      </div>
      {/* 進度條 */}
      <div className="bg-black/30 rounded-full h-1.5 mb-2">
        <div className={`h-1.5 rounded-full transition-all ${barColor}`} style={{ width: `${score}%` }} />
      </div>
      <div className="text-gray-600 text-[10px] mb-2">{hint}</div>
      {/* 明細 */}
      <div className="flex flex-col gap-1">
        {items.map(item => {
          const itemPct = item.max > 0 ? item.score / item.max : 0;
          return (
            <div key={item.label}>
              <div className="flex items-center gap-2 text-xs">
                <span className="text-gray-400 w-14 shrink-0">{item.label}</span>
                <div className="flex-1 bg-black/30 rounded-full h-1">
                  <div
                    className={`h-1 rounded-full ${itemPct >= 0.7 ? barColor : itemPct >= 0.4 ? 'bg-yellow-400' : 'bg-red-400/60'}`}
                    style={{ width: `${itemPct * 100}%` }}
                  />
                </div>
                <span className="text-gray-500 text-[10px] w-8 text-right">{item.score}/{item.max}</span>
              </div>
              <div className="text-[10px] text-gray-600 ml-16 -mt-0.5">{item.note}</div>
            </div>
          );
        })}
      </div>
    </div>
  );
}

function CompanySection({ stock, listingDisplay }: { stock: StockDetail; listingDisplay: string | null }) {
  const Row = ({ label, value }: { label: string; value: React.ReactNode }) => (
    <div className="flex justify-between items-start gap-2 py-2 border-b border-[#1a1a2e]">
      <span className="text-gray-400 text-sm shrink-0">{label}</span>
      <span className="text-gray-200 text-sm text-right">{value}</span>
    </div>
  );
  return (
    <div className="flex flex-col">
      <div className="flex items-center justify-between mb-2">
        <span className="text-xs text-gray-500 font-semibold uppercase tracking-wide">公司資訊</span>
        <a
          href={`https://mops.twse.com.tw/mops/web/t05st03?TYPEK=${stock.market === 'OTC' ? 'otc' : 'sii'}&co_id=${stock.symbol}`}
          target="_blank" rel="noreferrer"
          className="text-xs text-gray-500 hover:text-[#7c83fd] border border-[#2a2a4a] px-2 py-0.5 rounded"
        >
          MOPS ↗
        </a>
      </div>
      {stock.industry && <Row label="產業" value={stock.industry} />}
      {stock.market && <Row label="市場" value={stock.market === 'TWSE' ? '上市（TWSE）' : '上櫃（OTC）'} />}
      {stock.paid_capital != null && <Row label="實收資本額" value={`${stock.paid_capital.toFixed(1)} 億`} />}
      {listingDisplay && <Row label="上市日期" value={listingDisplay} />}
      {stock.founding_date && <Row label="成立日期" value={stock.founding_date} />}
      {stock.chairman && <Row label="董事長" value={stock.chairman} />}
      {stock.ceo && stock.ceo !== stock.chairman && <Row label="總經理" value={stock.ceo} />}
      {stock.spokesperson && <Row label="發言人" value={stock.spokesperson} />}
      {stock.phone && <Row label="電話" value={<span className="font-mono text-xs">{stock.phone}</span>} />}
      {stock.address && <Row label="地址" value={<span className="text-xs text-gray-400">{stock.address}</span>} />}
      {stock.website && (
        <Row label="官網" value={
          <a href={stock.website} target="_blank" rel="noreferrer" className="text-[#7c83fd] hover:underline text-xs">
            {stock.website.replace(/^https?:\/\//, '')}
          </a>
        } />
      )}
      {!stock.industry && !stock.listing_date && !stock.chairman && (
        <div className="text-gray-600 text-sm py-4 text-center">公司資訊尚未同步</div>
      )}
    </div>
  );
}
