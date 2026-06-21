import { Treemap, ResponsiveContainer } from 'recharts';
import type { TreemapTag } from '../../types/treemap';

export function pctToColor(pct: number | null): string {
  if (pct == null) return '#2a2a4a';
  if (pct <= -5) return '#0a4a2a';
  if (pct <= -2) return '#2a7050';
  if (pct <  2)  return '#3a3a5a';
  if (pct <  5)  return '#a04050';
  return '#c02030';
}

function fmtPct(v: number | null): string {
  if (v == null) return '-';
  return `${v >= 0 ? '+' : ''}${v.toFixed(2)}%`;
}

interface RechartsTreemapNode {
  name: string;
  size: number;
  // 自訂欄位（我們塞給 recharts，再從 content callback 讀回）
  tag: string;
  return_pct: number | null;
  member_count: number;
  // recharts TreemapDataType 要求 index signature
  [key: string]: unknown;
}

interface ContentProps {
  x?: number;
  y?: number;
  width?: number;
  height?: number;
  name?: string;
  // recharts 把整個 data row 的所有 key 都展平傳進來
  tag?: string;
  return_pct?: number | null;
  size?: number;
}

function TreemapCell(props: ContentProps) {
  const { x = 0, y = 0, width = 0, height = 0, tag, return_pct } = props;
  const fill = pctToColor(return_pct ?? null);

  // 太小的格子不畫文字，避免雜訊
  const showLabel = width > 56 && height > 28;
  const showPct = width > 80 && height > 40;

  return (
    <g>
      <rect x={x} y={y} width={width} height={height} fill={fill} stroke="#0f0f1e" strokeWidth={1} />
      {showLabel && (
        <text
          x={x + width / 2}
          y={showPct ? y + height / 2 - 6 : y + height / 2 + 4}
          textAnchor="middle"
          fill="#ffffff"
          fontSize={Math.min(13, Math.floor(width / 6))}
          style={{ pointerEvents: 'none', userSelect: 'none' }}
        >
          {tag}
        </text>
      )}
      {showPct && (
        <text
          x={x + width / 2}
          y={y + height / 2 + 10}
          textAnchor="middle"
          fill="#ffffff"
          fontSize={Math.min(11, Math.floor(width / 7))}
          opacity={0.9}
          style={{ pointerEvents: 'none', userSelect: 'none' }}
        >
          {fmtPct(return_pct ?? null)}
        </text>
      )}
    </g>
  );
}

interface TreemapChartProps {
  tags: TreemapTag[];
  onTagClick?: (tag: string) => void;
}

export function TreemapChart({ tags, onTagClick }: TreemapChartProps) {
  const data: RechartsTreemapNode[] = tags.map(t => ({
    name: t.tag,
    size: Math.max(t.total_market_cap, 1),
    tag: t.tag,
    return_pct: t.return_pct,
    member_count: t.member_count,
  }));

  return (
    <ResponsiveContainer width="100%" height="100%">
      <Treemap
        data={data}
        dataKey="size"
        nameKey="name"
        stroke="#0f0f1e"
        isAnimationActive={false}
        content={<TreemapCell />}
        onClick={(node: unknown) => {
          const tag = (node as { tag?: string } | undefined)?.tag;
          if (tag && onTagClick) onTagClick(tag);
        }}
      />
    </ResponsiveContainer>
  );
}
