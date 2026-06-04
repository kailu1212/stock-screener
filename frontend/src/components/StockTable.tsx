import {
  useReactTable,
  getCoreRowModel,
  getSortedRowModel,
  flexRender,
  createColumnHelper,
  type SortingState,
} from '@tanstack/react-table';
import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import type { StockResult } from '../types/stock';

const col = createColumnHelper<StockResult>();

interface Props {
  data: StockResult[];
  onAddWatchlist?: (symbol: string) => void;
}

const fmt = (v: number | null, digits = 1) =>
  v == null ? '-' : v.toFixed(digits);

const pctColor = (v: number | null) =>
  v == null ? '' : v >= 0 ? 'text-green-400' : 'text-red-400';

export function StockTable({ data, onAddWatchlist }: Props) {
  const [sorting, setSorting] = useState<SortingState>([]);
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
      cell: info => <span className="font-mono">{fmt(info.getValue(), 1)}</span>,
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
    col.accessor('pe', { header: 'PE', cell: info => fmt(info.getValue()) }),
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
      header: 'PB',
      cell: info => fmt(info.getValue()),
    }),
    col.accessor('margin_change_pct', {
      header: '融資增減%',
      cell: info => {
        const v = info.getValue() as number | null;
        if (v == null) return <span className="text-gray-600">-</span>;
        const color = v <= -5 ? 'text-green-400' : v >= 5 ? 'text-red-400' : 'text-gray-300';
        return <span className={color}>{v > 0 ? '+' : ''}{v}%</span>;
      },
    }),
    col.display({
      id: 'actions',
      header: '操作',
      cell: info => onAddWatchlist ? (
        <button
          className="text-xs bg-[#7c83fd] text-white px-2 py-0.5 rounded hover:opacity-80"
          onClick={() => onAddWatchlist(info.row.original.symbol)}
        >
          ⭐加入
        </button>
      ) : null,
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
        <thead>
          {table.getHeaderGroups().map(hg => (
            <tr key={hg.id} className="bg-[#2a2a4a] text-gray-400 text-xs">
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
