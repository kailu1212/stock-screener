// frontend/src/components/stock-detail/AISummaryCard.tsx
interface Props {
  competitiveAdvantage?: string | null;
  investmentThesis?: string | null;
  riskFactor?: string | null;
}

function Field({ title, value }: { title: string; value: string | null | undefined }) {
  return (
    <div className="space-y-1.5">
      <h4 className="text-xs font-semibold text-sky-400 tracking-wide">{title}</h4>
      {value
        ? <p className="text-sm text-gray-200 leading-relaxed">{value}</p>
        : <p className="text-sm text-gray-500">—</p>}
    </div>
  );
}

export function AISummaryCard({ competitiveAdvantage, investmentThesis, riskFactor }: Props) {
  const allEmpty = !competitiveAdvantage && !investmentThesis && !riskFactor;
  if (allEmpty) {
    return (
      <div className="bg-[#12122a] border border-[#2a2a4a] rounded-xl p-4 space-y-1.5">
        <h4 className="text-xs font-semibold text-sky-400 tracking-wide">AI 分析尚未建立</h4>
        <p className="text-sm text-gray-400 leading-relaxed">
          系統已開始產生分析內容，請稍後重新整理頁面。
        </p>
      </div>
    );
  }
  return (
    <div className="bg-[#12122a] border border-[#2a2a4a] rounded-xl p-4 space-y-4">
      <Field title="核心競爭力" value={competitiveAdvantage} />
      <Field title="投資邏輯" value={investmentThesis} />
      <Field title="風險因素" value={riskFactor} />
    </div>
  );
}
