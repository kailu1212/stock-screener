import React, { useState } from 'react';
import {
  useReactTable,
  getCoreRowModel,
  getSortedRowModel,
  flexRender,
  createColumnHelper,
  type SortingState,
} from '@tanstack/react-table';
import { useNavigate } from 'react-router-dom';
import type { StockResult } from '../types/stock';

const TOOLTIP_W = 176;

function InfoTooltip({ lines }: { lines: string[] }) {
  const [pos, setPos] = useState<{ x: number; y: number } | null>(null);
  return (
    <span
      className="cursor-help inline-flex items-center"
      onMouseEnter={e => setPos({ x: e.clientX, y: e.clientY })}
      onMouseMove={e => setPos({ x: e.clientX, y: e.clientY })}
      onMouseLeave={() => setPos(null)}
    >
      <span className="ml-0.5 text-[10px] text-gray-600 leading-none">ⓘ</span>
      {pos && (
        <span
          style={{
            position: 'fixed',
            left: pos.x + TOOLTIP_W + 14 > window.innerWidth ? pos.x - TOOLTIP_W - 4 : pos.x + 14,
            top: pos.y + 10,
            zIndex: 9999,
            width: TOOLTIP_W,
          }}
          className="bg-[#0f0f1e] border border-[#2a2a4a] rounded-md px-3 py-2 shadow-2xl pointer-events-none"
        >
          {lines.map((line, i) => (
            <span key={i} className="block text-[11px] text-gray-400 leading-5">{line}</span>
          ))}
        </span>
      )}
    </span>
  );
}

const col = createColumnHelper<StockResult>();

interface Props {
  data: StockResult[];
  watchLists?: string[];
  onAddWatchlist?: (symbol: string, listName: string) => void;
}

const fmt = (v: number | null, digits = 1) =>
  v == null ? '-' : v.toFixed(digits);

const pctColor = (v: number | null) =>
  v == null ? '' : v >= 0 ? 'text-green-400' : 'text-red-400';

export function StockTable({ data, watchLists, onAddWatchlist }: Props) {
  const [sorting, setSorting] = useState<SortingState>([]);
  const [pickerSymbol, setPickerSymbol] = useState<string | null>(null);
  const [pickerPos, setPickerPos] = useState<{ x: number; yBottom: number; yTop: number } | null>(null);
  const navigate = useNavigate();

  const columns = [
    col.accessor('symbol', {
      header: '代號',
      cell: info => (
        <button
          className="text-[#7c83fd] hover:underline font-mono"
          onClick={() => navigate(`/stock/${info.getValue()}`)}
        >
          {info.getValue()}
        </button>
      ),
    }),
    col.accessor('name', { header: '名稱' }),
    col.accessor('industry', {
      header: '族群',
      cell: info => <span className="text-xs text-gray-400">{info.getValue() ?? '-'}</span>,
    }),
    col.accessor('price', {
      header: '股價',
      cell: info => <span className="font-mono">{fmt(info.getValue(), 2)}</span>,
    }),
    col.accessor('price_change_pct', {
      header: '漲跌%',
      cell: info => {
        const pct = info.getValue();
        const chg = info.row.original.price_change;
        if (pct == null) return <span className="text-gray-500">-</span>;
        const color = pct > 0 ? 'text-red-400' : pct < 0 ? 'text-green-400' : 'text-gray-400';
        const sign = pct > 0 ? '+' : '';
        const chgStr = chg != null ? ` (${chg > 0 ? '+' : ''}${chg})` : '';
        return (
          <span className={`font-mono font-medium ${color}`}>
            {sign}{pct.toFixed(2)}%
            <span className="text-xs opacity-70">{chgStr}</span>
          </span>
        );
      },
    }),
    col.accessor('quality_score', {
      header: '品質',
      cell: info => {
        const v = info.getValue();
        if (v == null) return <span className="text-gray-500">-</span>;
        const color = v >= 75 ? 'text-blue-300 font-bold' : v >= 55 ? 'text-blue-400' : 'text-gray-400';
        return <span className={`font-mono ${color}`}>{v}</span>;
      },
    }),
    col.accessor('activity_score', {
      header: '活躍',
      cell: info => {
        const v = info.getValue();
        if (v == null) return <span className="text-gray-500">-</span>;
        const color = v >= 75 ? 'text-orange-300 font-bold' : v >= 55 ? 'text-orange-400' : 'text-gray-400';
        return <span className={`font-mono ${color}`}>{v}</span>;
      },
    }),
    col.accessor('eps_forecast', { header: 'EPS(預)', cell: info => fmt(info.getValue()) }),
    col.accessor('pe', {
      header: () => (
        <span className="inline-flex items-center">
          PE
          <InfoTooltip lines={[
            '本益比 = 股價 ÷ EPS',
            '越低代表越便宜',
            '< 15 低估  15~25 合理',
            '> 30 偏貴  虧損時無意義',
          ]} />
        </span>
      ),
      cell: info => fmt(info.getValue()),
    }),
    col.accessor('gross_margin', {
      header: '毛利率%',
      cell: info => <span className="text-green-400">{fmt(info.getValue())}%</span>,
    }),
    col.accessor('revenue_yoy', {
      header: 'YoY%',
      cell: info => {
        const v = info.getValue();
        return (
          <span className={pctColor(v)}>
            {v != null ? `${v >= 0 ? '+' : ''}${fmt(v)}%` : '-'}
          </span>
        );
      },
    }),
    col.accessor('dividend_yield', {
      header: '殖利率%',
      cell: info => {
        const v = info.getValue();
        return <span className="text-yellow-400">{v != null ? `${fmt(v)}%` : '-'}</span>;
      },
    }),
    col.accessor('pb_ratio', {
      header: () => (
        <span className="inline-flex items-center">
          PB
          <InfoTooltip lines={[
            '股價淨值比 = 股價 ÷ 每股淨值',
            '越低代表越接近資產價值',
            '< 1 低於淨值（便宜）',
            '1~3 合理  > 5 偏高',
          ]} />
        </span>
      ),
      cell: info => fmt(info.getValue()),
    }),
    col.accessor('margin_change_pct', {
      header: () => (
        <span className="inline-flex items-center">
          融資增減
          <InfoTooltip lines={[
            '(今日 − 昨日) ÷ 昨日 × 100%',
            '負值 = 融資遞減（籌碼健康）',
            '正值 = 融資遞增（需注意）',
          ]} />
        </span>
      ),
      cell: info => {
        const pct = info.getValue() as number | null;
        const lots = info.row.original.margin_change_lots;
        if (pct == null) return <span className="text-gray-600">-</span>;
        const color = pct < 0 ? 'text-green-400' : pct > 0 ? 'text-red-400' : 'text-gray-400';
        return (
          <span className={`font-mono ${color}`}>
            {pct > 0 ? '+' : ''}{pct}%
            {lots != null && (
              <span className="block text-[10px] opacity-60">
                {lots > 0 ? '+' : ''}{lots.toLocaleString()}張
              </span>
            )}
          </span>
        );
      },
    }),
    col.display({
      id: 'actions',
      header: '操作',
      cell: info => {
        if (!onAddWatchlist) return null;
        const sym = info.row.original.symbol;
        const lists = watchLists ?? [];
        const isOpen = pickerSymbol === sym;

        const handleAdd = (listName: string) => {
          onAddWatchlist(sym, listName);
          setPickerSymbol(null);
        };

        return (
          <div>
            <button
              className="text-xs bg-[#7c83fd] text-white px-2 py-0.5 rounded hover:opacity-80"
              onClick={e => {
                if (lists.length <= 1) {
                  handleAdd(lists[0] ?? '預設');
                } else {
                  const rect = e.currentTarget.getBoundingClientRect();
                  setPickerPos({ x: rect.right, yBottom: rect.bottom, yTop: rect.top });
                  setPickerSymbol(isOpen ? null : sym);
                }
              }}
            >
              ⭐加入
            </button>
            {isOpen && pickerPos && (() => {
              const menuH = lists.length * 32 + 8;
              const openUp = pickerPos.yBottom + menuH > window.innerHeight - 8;
              return (
              <div
                style={{
                  position: 'fixed',
                  left: pickerPos.x,
                  ...(openUp
                    ? { bottom: window.innerHeight - pickerPos.yTop + 4 }
                    : { top: pickerPos.yBottom + 4 }),
                  zIndex: 9999,
                  transform: 'translateX(-100%)',
                }}
                className="bg-[#1a1a2e] border border-[#2a2a4a] rounded-lg shadow-xl py-1 min-w-[100px]"
                onMouseLeave={() => setPickerSymbol(null)}
              >
                {lists.map(l => (
                  <button
                    key={l}
                    onClick={() => handleAdd(l)}
                    className="block w-full text-left text-xs px-3 py-1.5 text-gray-300 hover:bg-[#2a2a4a] hover:text-white whitespace-nowrap"
                  >
                    {l}
                  </button>
                ))}
              </div>
              );
            })()}
          </div>
        );
      },
    }),
  ];

  const table = useReactTable({
    data,
    columns,
    state: { sorting },
    onSortingChange: setSorting,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
  });

  return (
    <div className="overflow-x-auto">
      <table className="w-full text-xs md:text-sm">
        <thead className="overflow-visible">
          {table.getHeaderGroups().map(hg => (
            <tr key={hg.id} className="bg-[#2a2a4a] text-gray-400 text-xs overflow-visible">
              {hg.headers.map(h => (
                <th
                  key={h.id}
                  className="px-2 md:px-3 py-2 text-left cursor-pointer select-none hover:text-white whitespace-nowrap"
                  onClick={h.column.getToggleSortingHandler()}
                >
                  {flexRender(h.column.columnDef.header, h.getContext())}
                  {h.column.getIsSorted() === 'asc' ? ' ↑' : h.column.getIsSorted() === 'desc' ? ' ↓' : ''}
                </th>
              ))}
            </tr>
          ))}
        </thead>
        <tbody>
          {table.getRowModel().rows.map(row => (
            <tr key={row.id} className="border-t border-[#2a2a4a] hover:bg-[#2a2a4a]/50 transition-colors">
              {row.getVisibleCells().map(cell => (
                <td key={cell.id} className="px-2 md:px-3 py-1.5 md:py-2 whitespace-nowrap">
                  {flexRender(cell.column.columnDef.cell, cell.getContext())}
                </td>
              ))}
            </tr>
          ))}
          {data.length === 0 && (
            <tr>
              <td colSpan={11} className="text-center py-8 text-gray-500">
                尚無資料，請先執行篩選
              </td>
            </tr>
          )}
        </tbody>
      </table>
    </div>
  );
}
