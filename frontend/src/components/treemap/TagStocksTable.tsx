import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  useReactTable,
  getCoreRowModel,
  getSortedRowModel,
  flexRender,
  createColumnHelper,
  type SortingState,
} from '@tanstack/react-table';
import type { TagStock } from '../../types/treemap';

const col = createColumnHelper<TagStock>();

function fmtNum(v: number | null, digits = 2): string {
  if (v == null) return '-';
  return v.toLocaleString('en-US', { minimumFractionDigits: digits, maximumFractionDigits: digits });
}

function fmtPct(v: number | null): string {
  if (v == null) return '-';
  return `${v >= 0 ? '+' : ''}${v.toFixed(2)}%`;
}

function pctColorClass(v: number | null): string {
  if (v == null) return 'text-gray-500';
  return v >= 0 ? 'text-red-400' : 'text-green-400';
}

function fmtMarketCap(億元: number | null): string {
  if (億元 == null) return '-';
  if (億元 >= 10000) return `${(億元 / 10000).toFixed(2)} 兆`;
  return `${億元.toFixed(0)} 億`;
}

interface TagStocksTableProps {
  stocks: TagStock[];
}

export function TagStocksTable({ stocks }: TagStocksTableProps) {
  const navigate = useNavigate();
  const [sorting, setSorting] = useState<SortingState>([{ id: 'market_cap', desc: true }]);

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
    col.accessor('close', {
      header: '收盤',
      cell: info => fmtNum(info.getValue(), 2),
    }),
    col.accessor('return_pct', {
      header: '漲跌幅',
      cell: info => (
        <span className={pctColorClass(info.getValue())}>{fmtPct(info.getValue())}</span>
      ),
    }),
    col.accessor('market_cap', {
      header: '市值',
      cell: info => fmtMarketCap(info.getValue()),
      sortingFn: (a, b) => (a.original.market_cap ?? 0) - (b.original.market_cap ?? 0),
    }),
  ];

  const table = useReactTable({
    data: stocks,
    columns,
    state: { sorting },
    onSortingChange: setSorting,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
  });

  return (
    <table className="w-full text-sm">
      <thead className="border-b border-[#2a2a4a] sticky top-0 bg-[#1a1a2e]">
        {table.getHeaderGroups().map(hg => (
          <tr key={hg.id}>
            {hg.headers.map(h => (
              <th
                key={h.id}
                className="text-left px-3 py-2 text-xs text-gray-400 font-normal cursor-pointer select-none"
                onClick={h.column.getToggleSortingHandler()}
              >
                {flexRender(h.column.columnDef.header, h.getContext())}
                {h.column.getIsSorted() === 'asc' && ' ▲'}
                {h.column.getIsSorted() === 'desc' && ' ▼'}
              </th>
            ))}
          </tr>
        ))}
      </thead>
      <tbody>
        {table.getRowModel().rows.map(row => (
          <tr key={row.id} className="border-b border-[#2a2a4a]/40 hover:bg-[#2a2a4a]/30">
            {row.getVisibleCells().map(cell => (
              <td key={cell.id} className="px-3 py-2 text-gray-300">
                {flexRender(cell.column.columnDef.cell, cell.getContext())}
              </td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  );
}
