import { useState } from 'react';
import { Treemap, ResponsiveContainer } from 'recharts';
import type { TreemapTag } from '../../types/treemap';
import { TagTooltip } from './TagTooltip';

export function pctToColor(pct: number | null): string {
  if (pct == null) return '#36365a';
  if (pct <= -5) return '#1a6b38';
  if (pct <= -2) return '#2d8a52';
  if (pct <  2)  return '#585878';
  if (pct <  5)  return '#b84060';
  return '#d42040';
}

function fmtPct(v: number | null): string {
  if (v == null) return '-';
  return `${v >= 0 ? '+' : ''}${v.toFixed(2)}%`;
}

interface RechartsTreemapNode {
  name: string;
  size: number;
  tag: string;
  return_pct: number | null;
  member_count: number;
  [key: string]: unknown;
}

interface ContentProps {
  x?: number;
  y?: number;
  width?: number;
  height?: number;
  tag?: string;
  return_pct?: number | null;
}

const TEXT_SHADOW = 'drop-shadow(0 1px 3px rgba(0,0,0,0.9))';

function TreemapCell(props: ContentProps) {
  const { x = 0, y = 0, width = 0, height = 0, tag, return_pct } = props;
  const fill = pctToColor(return_pct ?? null);
  const showLabel = width > 52 && height > 26;
  const showPct = width > 72 && height > 44;
  const tagFontSize = Math.min(14, Math.max(10, Math.floor(width / 7)));
  const pctFontSize = Math.min(12, Math.max(9, Math.floor(width / 8)));

  return (
    <g style={{ cursor: 'pointer' }}>
      <rect
        x={x + 0.5} y={y + 0.5}
        width={width - 1} height={height - 1}
        fill={fill}
        stroke="rgba(0,0,0,0.35)"
        strokeWidth={1}
        rx={2}
      />
      {showLabel && (
        <text
          x={x + width / 2}
          y={showPct ? y + height / 2 - 5 : y + height / 2 + 5}
          textAnchor="middle"
          dominantBaseline="middle"
          fill="#ffffff"
          fontSize={tagFontSize}
          fontWeight="600"
          style={{ pointerEvents: 'none', userSelect: 'none', filter: TEXT_SHADOW }}
        >
          {tag}
        </text>
      )}
      {showPct && (
        <text
          x={x + width / 2}
          y={y + height / 2 + pctFontSize + 4}
          textAnchor="middle"
          dominantBaseline="middle"
          fill="rgba(255,255,255,0.85)"
          fontSize={pctFontSize}
          style={{ pointerEvents: 'none', userSelect: 'none', filter: TEXT_SHADOW }}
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

const TOOLTIP_OFFSET = 14;
const TOOLTIP_WIDTH_APPROX = 240;

export function TreemapChart({ tags, onTagClick }: TreemapChartProps) {
  const [hoverTag, setHoverTag] = useState<TreemapTag | null>(null);
  const [pos, setPos] = useState<{ x: number; y: number } | null>(null);

  const data: RechartsTreemapNode[] = tags.map(t => ({
    name: t.tag,
    size: Math.max(t.total_market_cap, 1),
    tag: t.tag,
    return_pct: t.return_pct,
    member_count: t.member_count,
  }));

  const tagByName = new Map(tags.map(t => [t.tag, t]));

  return (
    <div
      className="w-full h-full relative rounded-lg overflow-hidden"
      onMouseMove={(e) => setPos({ x: e.clientX, y: e.clientY })}
      onMouseLeave={() => { setHoverTag(null); setPos(null); }}
    >
      <ResponsiveContainer width="100%" height="100%">
        <Treemap
          data={data}
          dataKey="size"
          nameKey="name"
          stroke="#0f0f1e"
          isAnimationActive={false}
          content={<TreemapCell />}
          onMouseEnter={(node: unknown) => {
            const t = (node as { tag?: string } | undefined)?.tag;
            if (t) {
              const full = tagByName.get(t);
              if (full) setHoverTag(full);
            }
          }}
          onMouseLeave={() => setHoverTag(null)}
          onClick={(node: unknown) => {
            const t = (node as { tag?: string } | undefined)?.tag;
            if (t && onTagClick) onTagClick(t);
          }}
        />
      </ResponsiveContainer>

      {hoverTag && pos && (
        <div
          style={{
            position: 'fixed',
            left:
              pos.x + TOOLTIP_WIDTH_APPROX + TOOLTIP_OFFSET > window.innerWidth
                ? pos.x - TOOLTIP_WIDTH_APPROX - TOOLTIP_OFFSET / 2
                : pos.x + TOOLTIP_OFFSET,
            top: pos.y + TOOLTIP_OFFSET,
            zIndex: 9999,
          }}
        >
          <TagTooltip tag={hoverTag} />
        </div>
      )}
    </div>
  );
}
