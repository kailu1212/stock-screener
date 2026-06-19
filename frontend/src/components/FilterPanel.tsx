import { useState, useEffect } from 'react';
import type { ScreenerParams } from '../types/stock';

// 不設限制時用的放行值
const NO_LIMIT_PE = 9999;
const NO_LIMIT_RATIO = 9999;
const NO_LIMIT_KD = 100;
const NO_LIMIT_PB = 9999;
const NO_LIMIT_MIN = -9999; // min 型欄位的「不限」哨兵值

const SECTORS = [
  "半導體", "電子零組件", "電腦週邊", "光電業", "通信網路", "其他電子",
  "數位雲端", "資訊服務", "電子商務",
  "金融保險", "生技醫療", "航運業", "電機機械", "鋼鐵工業",
  "建材營造", "食品工業", "觀光餐旅", "化學工業", "塑膠工業",
  "居家生活", "綠能環保", "運動休閒",
];

const MARKETS = [
  { value: 'TWSE', label: '上市（TWSE）' },
  { value: 'OTC', label: '上櫃（OTC）' },
];

const EMPTY_PARAMS: ScreenerParams = {
  markets: ['TWSE'],
  sectors: [],
  min_eps_forecast: 0,
  min_gross_margin: 0,
  min_revenue_yoy: 0,
  max_pe: NO_LIMIT_PE,
  min_dividend_yield: 0,
  max_pb: NO_LIMIT_PB,
  foreign_net_positive: false,
  trust_net_positive: false,
  max_margin_ratio: NO_LIMIT_RATIO,
  max_margin_change_pct: NO_LIMIT_PE,
  max_margin_change_pct_5d: NO_LIMIT_PE,
  above_ma20: false,
  above_ma60: false,
  ma20_range_pct: NO_LIMIT_PE,
  ma60_range_pct: NO_LIMIT_PE,
  max_kd_k: NO_LIMIT_KD,
  min_rsi: 0,
  max_rsi: 100,
  rsi_was_oversold: false,
  rsi_rising: false,
  min_quality_score: 0,
  min_activity_score: 0,
  min_revenue_yoy_3m_avg: 0,
  revenue_yoy_12m_high: false,
  trust_net_today_positive: false,
  min_foreign_net_ratio_vs_20d: 0,
  institutional_signal_any: false,
  min_avg_volume: NO_LIMIT_MIN,
  min_volume_ratio_20d: NO_LIMIT_MIN,
};

interface Preset {
  label: string;
  desc: string;
  params: Partial<ScreenerParams>;
  tags: string[];
}

const PRESETS: Preset[] = [
  {
    label: '全部顯示',
    desc: '不設任何條件，顯示全市場',
    params: {
      min_eps_forecast: NO_LIMIT_MIN,
      min_gross_margin: NO_LIMIT_MIN,
      min_revenue_yoy: NO_LIMIT_MIN,
    },
    tags: [],
  },
  {
    label: '強勢股',
    desc: '股價同時站上 MA20（月線）與 MA60（季線）＋外資近5日買超，兩線同時站上才算真正多頭排列。強勢趨勢中 KD 長期偏高屬正常，不做限制。',
    params: { above_ma20: true, above_ma60: true, foreign_net_positive: true },
    tags: ['MA20', 'MA60', '外資近5日買超'],
  },
  {
    label: '底部反彈',
    desc: 'KD K 值 ≤ 30（低檔超賣區）＋外資近5日買超（法人開始進場），適合找跌深止跌、醞釀反彈的股票。KD 從低位上翻搭配法人買盤是常見底部訊號。',
    params: { max_kd_k: 30, foreign_net_positive: true },
    tags: ['KD K ≤ 30', '外資近5日買超'],
  },
  {
    label: '低估值',
    desc: '預估 EPS > 5 元（獲利穩定）且 PE ≤ 15（市場給予偏低評價），適合尋找被低估的績優股。',
    params: { min_eps_forecast: 5, max_pe: 15 },
    tags: ['預估EPS ≥ 5元', 'PE ≤ 15'],
  },
  {
    label: '籌碼聚焦',
    desc: '外資與投信同時買超，代表法人共識，籌碼集中度高，較有支撐。',
    params: { foreign_net_positive: true, trust_net_positive: true },
    tags: ['外資近5日買超', '投信近5日買超'],
  },
  {
    label: 'RSI 超賣反彈',
    desc: 'RSI 介於 30~50：低於 30 是超賣區（跌過頭），回升到 30~50 表示開始反彈但尚未超買，是常見的低接切入點。雙重驗證：近10日內曾真實跌破30（確認洗盤）＋今日RSI高於5日前（方向已翻多），精準排除下跌途中路過的假訊號。',
    params: { min_rsi: 30, max_rsi: 50, rsi_was_oversold: true, rsi_rising: true },
    tags: ['RSI 30 ~ 50', '曾觸超賣 <30', 'RSI方向向上'],
  },
  {
    label: '艾蜜莉定存股',
    desc: '艾蜜莉存股策略：殖利率 ≥ 5%（每年配息豐厚）、PE ≤ 20、PB ≤ 1.5（股價沒有高估）、EPS > 0（有實際獲利），適合長期存股。',
    params: { min_dividend_yield: 5, max_pe: 20, max_pb: 1.5, min_eps_forecast: 0.01 },
    tags: ['殖利率 ≥ 5%', 'PE ≤ 20', 'PB ≤ 1.5', 'EPS > 0'],
  },
  {
    label: '主力建倉(短線)',
    desc: '外資 + 投信同步買超、融資單日暴退≥5%（散戶被軋空或單日斷頭），MA20確認趨勢啟動。短線籌碼事件，主力趁亂建倉的訊號。',
    params: { foreign_net_positive: true, trust_net_positive: true, max_margin_change_pct: -5, above_ma20: true },
    tags: ['外資買超', '投信買超', '融資單日退≥5%', 'MA20'],
  },
  {
    label: '主力建倉(中線)',
    desc: '高毛利好股（EPS≥0、毛利≥30%）+ 法人雙買 + 融資5日累積降幅≥3%（中線籌碼穩定去化）+ MA20確認趨勢。基本面護城河 × 籌碼換手，中線波段防禦型佈局。',
    params: { foreign_net_positive: true, trust_net_positive: true, max_margin_change_pct_5d: -3, above_ma20: true, min_eps_forecast: 0, min_gross_margin: 30 },
    tags: ['EPS≥0', '毛利≥30%', '外資買超', '投信買超', '融資5D退≥3%', 'MA20'],
  },
  {
    label: '成長飆股',
    desc: 'YoY 月營收 ≥ 20%（高成長）+ EPS > 3 + MA20 + 外資買超，追蹤基本面加速、法人正在卡位的強勢成長股。',
    params: { min_revenue_yoy: 20, min_eps_forecast: 3, above_ma20: true, foreign_net_positive: true },
    tags: ['YoY ≥ 20%', 'EPS ≥ 3', 'MA20', '外資買超'],
  },
  {
    label: '蓄勢待漲',
    desc: '品質分 ≥ 60（基本面有料）+ 外資今日買超（法人剛開始進場）+ RSI 45~65（尚未超買）+ KD K ≤ 60（未在高檔），鎖定剛開始有動靜但價格尚未大漲、仍在起漲前蓄勢的股票。',
    params: { min_quality_score: 60, foreign_net_positive: true, min_rsi: 45, max_rsi: 65, max_kd_k: 60 },
    tags: ['品質分 ≥ 60', '外資今日買超', 'RSI 45~65', 'KD K ≤ 60'],
  },
  {
    label: '價值防禦 (大盤下跌)',
    desc: '大盤修正期間的防禦性選股：EPS ≥ 8（獲利實力雄厚）、毛利率 ≥ 30%（護城河夠寬）、PE ≤ 18（估值不貴）確保下檔安全；投信近5日買超（內資法人持續撐盤）；MA20 + MA60 均線多頭排列，不因大盤而崩。',
    params: { min_eps_forecast: 8, min_gross_margin: 30, max_pe: 18, trust_net_positive: true, above_ma20: true, above_ma60: true },
    tags: ['EPS ≥ 8', '毛利率 ≥ 30%', 'PE ≤ 18', '投信近5日買超', 'MA20', 'MA60'],
  },
  {
    label: '營收黑馬',
    desc: '最新月營收 YoY ≥ 35% 且創 12 個月新高、近三月均值 ≥ 30%（排除一次性）、毛利率 ≥ 30%、投信今日第一天轉買或外資今日買超 ≥ 20 日均值 2 倍、成交量 > 20 日均量 150% 且日均量 ≥ 1000 張。鎖定基本面突然出現極端利多爆發、法人第一天剛開始認錯回補的強勢瘋狗股。',
    params: {
      min_revenue_yoy: 35,
      min_revenue_yoy_3m_avg: 30,
      revenue_yoy_12m_high: true,
      min_gross_margin: 30,
      trust_net_today_positive: true,
      min_foreign_net_ratio_vs_20d: 2.0,
      institutional_signal_any: true,
      min_avg_volume: 1000,
      min_volume_ratio_20d: 1.5,
    },
    tags: ['YoY ≥ 35%', '近3月均值≥30%', 'YoY 12月新高', '毛利率≥30%', '法人首買', '爆量 >150%', '均量≥1000張'],
  },
];

interface Props {
  onSubmit: (params: ScreenerParams) => void;
  loading?: boolean;
  initialParams?: ScreenerParams;
}

function NumInput({
  label, hint, value, onChange, noLimitVal,
}: { label: string; hint?: string; value: number; onChange: (v: number) => void; noLimitVal?: number }) {
  const noLimit = noLimitVal ?? (label.includes('≤') ? NO_LIMIT_PE : NO_LIMIT_MIN);
  const isNoLimit = value == null || value >= 9000 || value <= -9000;
  const displayVal = isNoLimit ? '' : String(value);
  const [text, setText] = useState(displayVal);

  useEffect(() => {
    const nl = value == null || value >= 9000 || value <= -9000;
    setText(nl ? '' : String(value));
  }, [value]);

  const commit = (raw: string) => {
    if (raw === '' || raw === '-') {
      onChange(noLimit);
      setText('');
      return;
    }
    const n = parseFloat(raw);
    if (!isNaN(n)) {
      onChange(n);
      setText(String(n));
    } else {
      setText(displayVal);
    }
  };

  return (
    <div className="flex flex-col gap-1 w-28">
      <label className="text-xs text-gray-400 leading-tight">{label}</label>
      <input
        type="text"
        inputMode="decimal"
        value={text}
        placeholder="不限"
        onChange={e => setText(e.target.value)}
        onBlur={e => commit(e.target.value)}
        onKeyDown={e => { if (e.key === 'Enter') commit((e.target as HTMLInputElement).value); }}
        className="bg-[#0f0f1e] border border-[#2a2a4a] rounded px-3 py-1.5 text-sm text-white w-full focus:border-[#7c83fd] outline-none placeholder-gray-600"
      />
      {hint && <span className="text-xs text-gray-600 leading-tight">{hint}</span>}
    </div>
  );
}

function Toggle({ label, checked, onChange }: { label: string; checked: boolean; onChange: (v: boolean) => void }) {
  return (
    <div className="flex flex-col gap-1 w-28">
      <label className="text-xs text-gray-400 leading-tight">{label}</label>
      <button
        onClick={() => onChange(!checked)}
        className={`w-full py-1.5 rounded text-sm font-medium transition-colors ${
          checked ? 'bg-[#7c83fd] text-white' : 'bg-[#0f0f1e] border border-[#2a2a4a] text-gray-400 hover:border-gray-500'
        }`}
      >
        {checked ? '✓ 啟用' : '不限制'}
      </button>
    </div>
  );
}

export function FilterPanel({ onSubmit, loading, initialParams }: Props) {
  const [params, setParams] = useState<ScreenerParams>(initialParams ?? EMPTY_PARAMS);
  const [open, setOpen] = useState({ 1: true, 2: true, 3: true });
  const [activePreset, setActivePreset] = useState<string>('全部顯示');
  const [panelOpen, setPanelOpen] = useState(false);

  // 不需要同步 activePreset 到 initialParams — 只影響按鈕高亮，不影響篩選結果
  const activePresetData = PRESETS.find(p => p.label === activePreset);

  const toggle = (step: 1 | 2 | 3) =>
    setOpen(prev => ({ ...prev, [step]: !prev[step] }));

  const setNum = (key: keyof ScreenerParams) => (v: number) => {
    setActivePreset('');
    setParams(prev => ({ ...prev, [key]: v }));
  };
  const setBool = (key: keyof ScreenerParams) => (v: boolean) => {
    setActivePreset('');
    setParams(prev => ({ ...prev, [key]: v }));
  };

  const applyPreset = (preset: Preset) => {
    setActivePreset(preset.label);
    setParams(prev => ({ ...EMPTY_PARAMS, markets: prev.markets, ...preset.params }));
  };

  const toggleMarket = (m: string) => {
    setParams(prev => ({
      ...prev,
      markets: prev.markets.includes(m)
        ? prev.markets.filter(x => x !== m)
        : [...prev.markets, m],
    }));
  };

  const toggleSector = (s: string) => {
    setParams(prev => ({
      ...prev,
      sectors: prev.sectors.includes(s)
        ? prev.sectors.filter(x => x !== s)
        : [...prev.sectors, s],
    }));
  };

  const StepHeader = ({ step, label }: { step: 1 | 2 | 3; label: string }) => (
    <button
      className="w-full flex items-center justify-between py-2 text-sm font-medium text-left text-gray-300 hover:text-white transition-colors"
      onClick={() => toggle(step)}
    >
      <span>{label}</span>
      <span className="text-gray-500 text-xs">{open[step] ? '▲ 收起' : '▼ 展開'}</span>
    </button>
  );

  return (
    <div className="bg-[#1a1a2e] border border-[#2a2a4a] rounded-lg flex flex-col">

      {/* Mobile toggle header */}
      <button
        className="md:hidden flex items-center justify-between px-4 py-3 text-sm text-gray-300"
        onClick={() => setPanelOpen(v => !v)}
      >
        <span className="font-medium">
          {activePreset ? `✓ ${activePreset}` : '篩選條件'}
          {params.sectors.length > 0 && <span className="ml-1.5 text-[#7c83fd] text-xs">+{params.sectors.length}族群</span>}
        </span>
        <span className="text-gray-500 text-xs">{panelOpen ? '▲ 收起' : '▼ 展開'}</span>
      </button>

      <div className={`p-4 flex flex-col gap-3 ${panelOpen ? 'block' : 'hidden'} md:block`}>

      {/* 快速策略 */}
      <div>
        <p className="text-xs text-gray-500 mb-2">快速策略</p>
        <div className="flex gap-2 flex-wrap">
          {PRESETS.map(p => (
            <button
              key={p.label}
              onClick={() => applyPreset(p)}
              title={p.desc}
              className={`px-3 py-1 text-xs rounded border transition-colors ${
                activePreset === p.label
                  ? 'bg-[#7c83fd] border-[#7c83fd] text-white font-medium'
                  : 'border-[#3a3a5a] text-gray-300 hover:border-[#7c83fd] hover:text-white'
              }`}
            >
              {activePreset === p.label ? `✓ ${p.label}` : p.label}
            </button>
          ))}
        </div>

        {/* 策略條件摘要 */}
        {activePresetData && activePresetData.tags.length > 0 && (
          <div className="mt-2 p-2 bg-[#7c83fd]/10 border border-[#7c83fd]/20 rounded text-xs">
            <p className="text-gray-400 mb-1.5">{activePresetData.desc}</p>
            <div className="flex gap-1.5 flex-wrap">
              {activePresetData.tags.map(tag => (
                <span key={tag} className="px-2 py-0.5 bg-[#7c83fd]/20 text-[#a5aaff] rounded-full">{tag}</span>
              ))}
            </div>
          </div>
        )}
      </div>

      <div className="border-t border-[#2a2a4a]" />

      {/* 市場篩選 */}
      <div>
        <p className="text-xs text-gray-500 mb-2">
          市場
          {params.markets.length === 0 && (
            <span className="ml-2 text-yellow-500">（未選 = 全市場，含上市＋上櫃）</span>
          )}
        </p>
        <div className="flex gap-2">
          {MARKETS.map(m => (
            <button
              key={m.value}
              onClick={() => toggleMarket(m.value)}
              className={`px-3 py-1 text-xs rounded border transition-colors ${
                params.markets.includes(m.value)
                  ? 'bg-[#7c83fd] border-[#7c83fd] text-white'
                  : 'border-[#3a3a5a] text-gray-400 hover:border-[#7c83fd] hover:text-white'
              }`}
            >
              {m.label}
            </button>
          ))}
        </div>
      </div>

      <div className="border-t border-[#2a2a4a]" />

      {/* 族群篩選 */}
      <div>
        <p className="text-xs text-gray-500 mb-2">
          族群篩選
          {params.sectors.length > 0 && (
            <button onClick={() => setParams(p => ({ ...p, sectors: [] }))}
              className="ml-2 text-[#7c83fd] hover:underline">清除</button>
          )}
        </p>
        <div className="flex gap-1.5 flex-wrap">
          {SECTORS.map(s => (
            <button
              key={s}
              onClick={() => toggleSector(s)}
              className={`px-2 py-0.5 text-xs rounded transition-colors ${
                params.sectors.includes(s)
                  ? 'bg-[#7c83fd] text-white'
                  : 'border border-[#3a3a5a] text-gray-400 hover:border-[#7c83fd] hover:text-white'
              }`}
            >
              {s}
            </button>
          ))}
        </div>
      </div>

      <div className="border-t border-[#2a2a4a]" />

      {/* Step 1：基本面 */}
      <div>
        <StepHeader step={1} label="▸ Step 1：基本面條件" />
        {open[1] && (
          <div className="flex flex-col gap-2 pt-1">
            <div className="flex gap-4 flex-wrap">
              <NumInput label="預估EPS ≥" hint="元，空白=不限" value={params.min_eps_forecast} onChange={setNum('min_eps_forecast')} />
              <NumInput label="毛利率 ≥ (%)" hint="空白=不限" value={params.min_gross_margin} onChange={setNum('min_gross_margin')} />
              <NumInput label="YoY營收 ≥ (%)" hint="年增率，空白=不限" value={params.min_revenue_yoy} onChange={setNum('min_revenue_yoy')} />
              <NumInput label="PE ≤" hint="本益比，空白=不限" value={params.max_pe} onChange={setNum('max_pe')} />
              <NumInput label="殖利率 ≥ (%)" hint="空白=不限" value={params.min_dividend_yield} onChange={setNum('min_dividend_yield')} />
              <NumInput label="PB ≤" hint="股價淨值比，空白=不限" value={params.max_pb} onChange={setNum('max_pb')} />
            </div>
            {(params.revenue_yoy_12m_high || params.min_revenue_yoy_3m_avg > 0) && (
              <div className="flex gap-1.5 flex-wrap">
                {params.revenue_yoy_12m_high && (
                  <span className="px-2 py-0.5 bg-amber-500/15 text-amber-400 text-xs rounded-full border border-amber-500/25">YoY 創12月新高</span>
                )}
                {params.min_revenue_yoy_3m_avg > 0 && (
                  <span className="px-2 py-0.5 bg-amber-500/15 text-amber-400 text-xs rounded-full border border-amber-500/25">近3月YoY均值 ≥ {params.min_revenue_yoy_3m_avg}%</span>
                )}
              </div>
            )}
          </div>
        )}
      </div>

      {/* Step 2：籌碼面 */}
      <div className="border-t border-[#2a2a4a]">
        <StepHeader step={2} label="▸ Step 2：籌碼面條件" />
        {open[2] && (
          <div className="flex flex-col gap-2 pt-1">
            <div className="flex gap-4 flex-wrap">
              <Toggle label="外資近5日買超" checked={params.foreign_net_positive} onChange={setBool('foreign_net_positive')} />
              <Toggle label="投信近5日買超" checked={params.trust_net_positive} onChange={setBool('trust_net_positive')} />
              <NumInput
                label="融資單日 ≤ (%)"
                hint="單日降幅，-5 = 今日比昨日少5%"
                value={params.max_margin_change_pct}
                onChange={setNum('max_margin_change_pct')}
              />
              <NumInput
                label="融資5日 ≤ (%)"
                hint="5日累積降幅，-3 = 本週比上週少3%"
                value={params.max_margin_change_pct_5d}
                onChange={setNum('max_margin_change_pct_5d')}
              />
            </div>
            <p className="text-xs text-gray-500">⏱ 融資條件以前一交易日資料為基準，每日 21:30 後更新為當日數據</p>
            {params.institutional_signal_any && (
              <div className="flex gap-1.5 flex-wrap">
                <span className="px-2 py-0.5 bg-amber-500/15 text-amber-400 text-xs rounded-full border border-amber-500/25">法人首買：投信今轉買 OR 外資買超 ≥ 近20日均值 2倍</span>
              </div>
            )}
          </div>
        )}
      </div>

      {/* Step 3：技術面 */}
      <div className="border-t border-[#2a2a4a]">
        <StepHeader step={3} label="▸ Step 3：技術面條件" />
        {open[3] && (
          <div className="flex gap-4 flex-wrap pt-1">
            <Toggle label="MA20" checked={params.above_ma20} onChange={setBool('above_ma20')} />
            <Toggle label="MA60" checked={params.above_ma60} onChange={setBool('above_ma60')} />
            <NumInput label="MA20 ± %" value={params.ma20_range_pct} onChange={setNum('ma20_range_pct')} noLimitVal={NO_LIMIT_PE} />
            <NumInput label="MA60 ± %" value={params.ma60_range_pct} onChange={setNum('ma60_range_pct')} noLimitVal={NO_LIMIT_PE} />
            <NumInput label="KD K值 ≤" hint="動能指標 0~100" value={params.max_kd_k} onChange={setNum('max_kd_k')} />
            <NumInput label="RSI ≥" hint="超賣區 < 30" value={params.min_rsi} onChange={setNum('min_rsi')} />
            <NumInput label="RSI ≤" hint="超買區 > 70" value={params.max_rsi} onChange={setNum('max_rsi')} />
            <NumInput label="均量 ≥ (張)" hint="20日均量，空白=不限" value={params.min_avg_volume} onChange={setNum('min_avg_volume')} />
            <NumInput label="量比 ≥" hint="今日量/20日均量，空白=不限" value={params.min_volume_ratio_20d} onChange={setNum('min_volume_ratio_20d')} />
          </div>
        )}
      </div>

      {/* 評分篩選 */}
      <div className="border-t border-[#2a2a4a] pt-3 flex flex-col gap-2">
        <div className="flex items-center gap-2 flex-wrap">
          <span className="text-xs text-gray-400 w-20 shrink-0">📊 品質分 ≥</span>
          <div className="flex gap-1.5 flex-wrap">
            {[0, 50, 60, 70, 80].map(v => (
              <button key={v}
                onClick={() => { setActivePreset(''); setParams(p => ({ ...p, min_quality_score: v })); }}
                className={`px-2.5 py-1 text-xs rounded border transition-colors ${
                  params.min_quality_score === v
                    ? 'bg-blue-500 border-blue-500 text-white font-medium'
                    : 'border-[#3a3a5a] text-gray-400 hover:border-blue-400 hover:text-white'
                }`}
              >
                {v === 0 ? '不限' : `${v}+`}
              </button>
            ))}
          </div>
          <span className="text-[10px] text-gray-600">EPS・PE・毛利率・YoY・券資比</span>
        </div>
        <div className="flex items-center gap-2 flex-wrap">
          <span className="text-xs text-gray-400 w-20 shrink-0">⚡ 活躍度 ≥</span>
          <div className="flex gap-1.5 flex-wrap">
            {[0, 50, 60, 70, 80].map(v => (
              <button key={v}
                onClick={() => { setActivePreset(''); setParams(p => ({ ...p, min_activity_score: v })); }}
                className={`px-2.5 py-1 text-xs rounded border transition-colors ${
                  params.min_activity_score === v
                    ? 'bg-orange-500 border-orange-500 text-white font-medium'
                    : 'border-[#3a3a5a] text-gray-400 hover:border-orange-400 hover:text-white'
                }`}
              >
                {v === 0 ? '不限' : `${v}+`}
              </button>
            ))}
          </div>
          <span className="text-[10px] text-gray-600">外資・投信・量比・月線・RSI</span>
        </div>
        <button
          onClick={() => onSubmit(params)}
          disabled={loading}
          className="self-start mt-1 bg-[#7c83fd] text-white px-6 py-2 rounded-md text-sm hover:opacity-90 disabled:opacity-50 transition-opacity"
        >
          {loading ? '篩選中...' : '🔍 執行篩選'}
        </button>
      </div>

      </div>{/* end collapsible inner */}

      {/* Mobile: quick run button when panel is collapsed */}
      <div className={`md:hidden px-4 pb-3 ${panelOpen ? 'hidden' : 'block'}`}>
        <button
          onClick={() => onSubmit(params)}
          disabled={loading}
          className="w-full bg-[#7c83fd] text-white py-2 rounded-md text-sm hover:opacity-90 disabled:opacity-50 transition-opacity"
        >
          {loading ? '篩選中...' : '🔍 執行篩選'}
        </button>
      </div>
    </div>
  );
}
