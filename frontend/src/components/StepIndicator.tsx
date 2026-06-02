interface Props {
  step1Count: number;
  step2Count: number;
  step3Count: number;
}

export function StepIndicator({ step1Count, step2Count, step3Count }: Props) {
  return (
    <div className="flex items-center gap-2 text-sm flex-wrap">
      <div className="px-3 py-1 rounded-full text-xs font-medium bg-[#7c83fd] text-white">
        Step1 基本面 <span className="font-bold">{step1Count}</span>
      </div>
      <span className="text-gray-600">→</span>
      <div className="px-3 py-1 rounded-full text-xs font-medium bg-[#2a2a4a] text-yellow-400">
        Step2 籌碼面 <span className="font-bold">{step2Count}</span>
      </div>
      <span className="text-gray-600">→</span>
      <div className="px-3 py-1 rounded-full text-xs font-medium bg-[#2a2a4a] text-green-400">
        Step3 技術面 <span className="font-bold">{step3Count}</span>
      </div>
      <span className="ml-auto text-gray-500 text-xs">
        精選 <span className="text-[#7c83fd] font-bold">{step3Count}</span> 檔
      </span>
    </div>
  );
}
