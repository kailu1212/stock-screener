export const PERIOD_OPTIONS: Array<{ value: string; label: string }> = [
  { value: '1d',  label: '1天' },
  { value: '1w',  label: '1週' },
  { value: '1m',  label: '1月' },
  { value: '3m',  label: '3月' },
  { value: 'ytd', label: 'YTD' },
  { value: '1y',  label: '1年' },
];

interface PeriodSwitcherProps {
  value: string;
  onChange: (period: string) => void;
}

export function PeriodSwitcher({ value, onChange }: PeriodSwitcherProps) {
  return (
    <div className="inline-flex rounded-md border border-[#2a2a4a] overflow-hidden">
      {PERIOD_OPTIONS.map(opt => (
        <button
          key={opt.value}
          type="button"
          onClick={() => onChange(opt.value)}
          className={`px-3 py-1.5 text-xs transition-colors ${
            value === opt.value
              ? 'bg-[#7c83fd] text-white font-semibold'
              : 'bg-[#1a1a2e] text-gray-400 hover:text-white hover:bg-[#2a2a4a]'
          }`}
        >
          {opt.label}
        </button>
      ))}
    </div>
  );
}
