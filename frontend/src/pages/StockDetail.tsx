import { useEffect, useState, Component, type ReactNode } from 'react';
import { useParams, useNavigate, useLocation } from 'react-router-dom';
import { stocksApi, watchlistApi } from '../api/client';
import { ChartPanel } from '../components/ChartPanel';
import { MetricCards } from '../components/MetricCards';
import { StockEvaluation } from '../components/StockEvaluation';
import type { StockDetail as StockDetailType, ChartData } from '../types/stock';

class EvalErrorBoundary extends Component<{ children: ReactNode }, { hasError: boolean }> {
  constructor(props: { children: ReactNode }) {
    super(props);
    this.state = { hasError: false };
  }
  static getDerivedStateFromError() { return { hasError: true }; }
  render() {
    if (this.state.hasError) return <div className="text-xs text-gray-500 p-2">評分卡載入失敗</div>;
    return this.props.children;
  }
}

export function StockDetail() {
  const { symbol } = useParams<{ symbol: string }>();
  const navigate = useNavigate();
  const location = useLocation();
  const fromSearch = (location.state as { from?: string } | null)?.from === 'search';
  const [stock, setStock] = useState<StockDetailType | null>(null);
  const [chart, setChart] = useState<ChartData | null>(null);
  const [loading, setLoading] = useState(true);
  const [watchlistStatus, setWatchlistStatus] = useState<'idle' | 'adding' | 'added' | 'error'>('idle');

  useEffect(() => {
    if (!symbol) return;
    setLoading(true);
    stocksApi.getDetail(symbol)
      .then(s => setStock(s))
      .finally(() => setLoading(false));
    stocksApi.getChart(symbol)
      .then(c => setChart(c))
      .catch(() => setChart(null));
  }, [symbol]);

  const handleAddWatchlist = async () => {
    if (!symbol || watchlistStatus === 'adding') return;
    setWatchlistStatus('adding');
    try {
      await watchlistApi.add(symbol);
      setWatchlistStatus('added');
    } catch {
      setWatchlistStatus('error');
      setTimeout(() => setWatchlistStatus('idle'), 2000);
    }
  };

  if (loading) return <div className="flex-1 p-6 text-gray-400">載入中...</div>;
  if (!stock) return <div className="flex-1 p-6 text-red-400">找不到 {symbol}</div>;

  const watchlistLabel = {
    idle: '＋ 加入觀察清單',
    adding: '加入中...',
    added: '✓ 已加入',
    error: '已在清單中',
  }[watchlistStatus];

  return (
    <div className="flex-1 p-6 overflow-auto">
      <div className="flex items-center gap-3 mb-4 flex-wrap">
        <button onClick={() => fromSearch ? navigate('/scanner') : navigate(-1)} className="text-gray-400 hover:text-white text-sm">← 返回</button>
        <h1 className="text-lg font-bold text-white">
          <span className="text-[#7c83fd] font-mono">{stock.symbol}</span> {stock.name}
        </h1>
        <span className="text-2xl font-bold text-white ml-1">
          {stock.price?.toLocaleString() ?? '-'}
          <span className="text-sm font-normal text-gray-400 ml-1">元</span>
        </span>

        <div className="ml-auto flex items-center gap-2">
          <button
            onClick={handleAddWatchlist}
            disabled={watchlistStatus === 'adding' || watchlistStatus === 'added'}
            className={`text-sm px-3 py-1.5 rounded border transition-colors ${
              watchlistStatus === 'added'
                ? 'border-green-500 text-green-400 cursor-default'
                : watchlistStatus === 'error'
                ? 'border-red-500 text-red-400 cursor-default'
                : 'border-[#7c83fd] text-[#7c83fd] hover:bg-[#7c83fd] hover:text-white'
            }`}
          >
            {watchlistLabel}
          </button>
          <a
            href={`https://finance.yahoo.com/quote/${symbol}.TW`}
            target="_blank"
            rel="noreferrer"
            className="text-xs text-gray-400 hover:text-[#7c83fd] border border-[#2a2a4a] px-2 py-1.5 rounded"
          >
            Yahoo Finance ↗
          </a>
        </div>
      </div>

      <div className="flex gap-4">
        <div className="flex-1 min-w-0">
          {chart && <ChartPanel data={chart} />}
        </div>
        <div className="w-52 flex-shrink-0 flex flex-col gap-4">
          <EvalErrorBoundary>
            <StockEvaluation stock={stock} />
          </EvalErrorBoundary>
          <MetricCards stock={stock} />
        </div>
      </div>
    </div>
  );
}
