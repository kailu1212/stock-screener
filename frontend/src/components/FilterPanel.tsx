import { useState } from 'react';
import type { ScreenerParams } from '../types/stock';

const DEFAULT_PARAMS: ScreenerParams = {
  min_eps_forecast: 0,
  min_gross_margin: 15,
  min_revenue_yoy: 0,
  max_pe: 40,
  foreign_days: 5,
  trust_days: 3,
  max_margin_ratio: 30,
  above_ma20: true,
  max_kd_k: 80,
};

interface Props {
  onSubmit: (params: ScreenerParams) => void;
  loading?: boolean;
}

function NumberInput({
  label, value, onChange, min, max, step = 1,
}: { label: string; value: number; onChange: (v: number) => void; min?: number; max?: number; step?: number }) {
  return (
    <div className="flex flex-col gap-1">
      <label className="text-xs text-gray-400">{label}</label>
      <input
        type="number"
        value={value}
        onChange={e => onChange(Number(e.target.value))}
        min={min}
        max={max}
        step={step}
        className="bg-[#0f0f1e] border border-[#2a2a4a] rounded px-2 py-1 text-sm text-white w-24 focus:border-[#7c83fd] outline-none"
      />
    </div>
  );
}

export function FilterPanel({ onSubmit, loading }: Props) {
  const [params, setParams] = useState<ScreenerParams>(DEFAULT_PARAMS);
  const [openStep, setOpenStep] = useState<1 | 2 | 3 | null>(1);

  const setNum = (key: keyof ScreenerParams) => (v: number) =>
    setParams(prev => ({ ...prev, [key]: v }));

  const setBool = (key: keyof ScreenerParams) => (v: boolean) =>
    setParams(prev => ({ ...prev, [key]: v }));

  const StepHeader = ({ step, label }: { step: 1 | 2 | 3; label: string }) => (
    <button
      className="w-full flex items-center justify-between py-2 text-sm font-medium text-left text-gray-300 hover:text-white transition-colors"
      onClick={() => setOpenStep(openStep === step ? null : step)}
    >
      <span>{label}</span>
      <span className="text-gray-500">{openStep === step ? '▲' : '▼'}</span>
    </button>
  );

  return (
    <div className="bg-[#1a1a2e] border border-[#2a2a4a] rounded-lg p-4">
      <StepHeader step={1} label="▸ Step 1：基本面條件" />
      {openStep === 1 && (
        <div className="flex gap-4 flex-wrap pb-3 border-b border-[#2a2a4a]">
          <NumberInput label="預估EPS ≥" value={params.min_eps_forecast} onChange={setNum('min_eps_forecast')} min={0} step={0.5} />
          <NumberInput label="毛利率 ≥ (%)" value={params.min_gross_margin} onChange={setNum('min_gross_margin')} min={0} max={100} />
          <NumberInput label="YoY營收 ≥ (%)" value={params.min_revenue_yoy} onChange={setNum('min_revenue_yoy')} />
          <NumberInput label="PE ≤" value={params.max_pe} onChange={setNum('max_pe')} min={1} max={200} />
        </div>
      )}

      <StepHeader step={2} label="▸ Step 2：籌碼面條件" />
      {openStep === 2 && (
        <div className="flex gap-4 flex-wrap pb-3 border-b border-[#2a2a4a]">
          <NumberInput label="外資連買(天)" value={params.foreign_days} onChange={setNum('foreign_days')} min={0} max={20} />
          <NumberInput label="投信連買(天)" value={params.trust_days} onChange={setNum('trust_days')} min={0} max={20} />
          <NumberInput label="券資比 ≤ (%)" value={params.max_margin_ratio} onChange={setNum('max_margin_ratio')} min={0} max={100} />
        </div>
      )}

      <StepHeader step={3} label="▸ Step 3：技術面條件" />
      {openStep === 3 && (
        <div className="flex gap-4 flex-wrap pb-3 border-b border-[#2a2a4a]">
          <div className="flex flex-col gap-1">
            <label className="text-xs text-gray-400">需站上月線(MA20)</label>
            <label className="flex items-center gap-2 cursor-pointer">
              <input
                type="checkbox"
                checked={params.above_ma20}
                onChange={e => setBool('above_ma20')(e.target.checked)}
                className="accent-[#7c83fd]"
              />
              <span className="text-sm text-white">{params.above_ma20 ? '是' : '否'}</span>
            </label>
          </div>
          <NumberInput label="KD K值 ≤" value={params.max_kd_k} onChange={setNum('max_kd_k')} min={0} max={100} />
        </div>
      )}

      <div className="mt-3">
        <button
          onClick={() => onSubmit(params)}
          disabled={loading}
          className="bg-[#7c83fd] text-white px-6 py-2 rounded-md text-sm hover:opacity-90 disabled:opacity-50 transition-opacity"
        >
          {loading ? '篩選中...' : '🔍 執行篩選'}
        </button>
      </div>
    </div>
  );
}
