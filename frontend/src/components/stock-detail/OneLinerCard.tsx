import { useNavigate } from 'react-router-dom';

interface Props {
  oneLiner: string;
  tags: string[];
}

export function OneLinerCard({ oneLiner, tags }: Props) {
  const navigate = useNavigate();
  return (
    <div className="bg-[#1a1a2e] rounded-xl p-4 space-y-3">
      <p className="text-sm text-gray-200 leading-relaxed">{oneLiner}</p>
      <div className="flex flex-wrap gap-2">
        {tags.map(tag => (
          <button
            key={tag}
            onClick={() => navigate(`/screener?tags=${encodeURIComponent(tag)}`)}
            className="px-2 py-0.5 rounded-full bg-[#7c83fd]/20 text-[#7c83fd] text-xs hover:bg-[#7c83fd]/30 transition-colors"
          >
            {tag}
          </button>
        ))}
      </div>
    </div>
  );
}
