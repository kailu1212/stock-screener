import { useState, useEffect, useCallback } from 'react';
import { calendarApi, type CalendarEvent } from '../api/client';

const TABS = [
  { id: 'dividend',     label: '除權息', ready: true },
  { id: 'analyst',      label: '法說會', ready: false },
  { id: 'shareholder',  label: '股東會', ready: false },
];

const WEEKDAYS = ['日', '一', '二', '三', '四', '五', '六'];

function fmtDateHeader(iso: string) {
  const d = new Date(iso + 'T00:00:00');
  return `${iso.replace(/-/g, '/')} 週${WEEKDAYS[d.getDay()]}`;
}

function fmtDate(iso: string) {
  return iso.replace(/-/g, '/');
}

function getTaiwanToday() {
  return new Date().toLocaleString('sv', { timeZone: 'Asia/Taipei' }).slice(0, 10);
}

function isToday(iso: string) {
  return iso === getTaiwanToday();
}

function addDays(d: Date, n: number) {
  const r = new Date(d);
  r.setDate(r.getDate() + n);
  return r;
}

function toISO(d: Date) {
  return d.toISOString().slice(0, 10);
}

const RANGE_OPTIONS = [
  { label: '近 7 日', days: 11 },
  { label: '近 30 日', days: 30 },
  { label: '近 60 日', days: 60 },
];

// Fixed column widths shared across all tables
const COL_WIDTHS = 'grid-cols-[minmax(0,2fr)_140px_140px_120px_100px]';
const COL_WIDTHS_MOBILE = 'grid-cols-[minmax(0,2fr)_110px_110px_90px]';

function DividendRow({ e }: { e: CalendarEvent }) {
  return (
    <div className={`hidden md:grid ${COL_WIDTHS} px-4 py-2.5 border-t border-[#2a2a4a]/60 hover:bg-[#2a2a4a]/40 transition-colors items-center`}>
      <div>
        <div className="font-semibold text-[#7c83fd] text-sm leading-tight truncate">{e.name}</div>
        <div className="text-xs text-gray-500 mt-0.5">{e.symbol}</div>
      </div>
      <div className="text-gray-300 text-sm">{fmtDate(e.event_date)}</div>
      <div className="text-gray-400 text-sm">
        {e.pay_date ? fmtDate(e.pay_date) : <span className="text-gray-600">-</span>}
      </div>
      <div className="text-right font-mono text-sm">
        {e.cash != null ? <span className="text-gray-200">{e.cash.toFixed(2)}</span> : <span className="text-gray-600">-</span>}
      </div>
      <div className="text-right font-mono text-sm">
        {e.stock != null && e.stock > 0 ? <span className="text-gray-200">{e.stock.toFixed(2)}</span> : <span className="text-gray-600">-</span>}
      </div>
    </div>
  );
}

function DividendRowMobile({ e }: { e: CalendarEvent }) {
  return (
    <div className={`md:hidden grid ${COL_WIDTHS_MOBILE} px-3 py-2.5 border-t border-[#2a2a4a]/60 hover:bg-[#2a2a4a]/40 transition-colors items-center`}>
      <div>
        <div className="font-semibold text-[#7c83fd] text-sm leading-tight truncate">{e.name}</div>
        <div className="text-xs text-gray-500 mt-0.5">{e.symbol}</div>
      </div>
      <div className="text-gray-300 text-sm">{fmtDate(e.event_date)}</div>
      <div className="text-gray-400 text-sm">
        {e.pay_date ? fmtDate(e.pay_date) : <span className="text-gray-600">-</span>}
      </div>
      <div className="text-right font-mono text-sm">
        {e.cash != null ? <span className="text-gray-200">{e.cash.toFixed(2)}</span> : <span className="text-gray-600">-</span>}
      </div>
    </div>
  );
}

function DateSection({ dateStr, rows, open, onToggle }: { dateStr: string; rows: CalendarEvent[]; open: boolean; onToggle: () => void }) {
  return (
    <div className="bg-[#1a1a2e] border border-[#2a2a4a] rounded-lg overflow-hidden">
      {/* Header — clickable */}
      <button
        onClick={onToggle}
        className="w-full flex items-center gap-2 px-4 py-2.5 bg-[#22223a] hover:bg-[#2a2a4a] transition-colors text-left"
      >
        <span className="text-sm font-bold text-white">{fmtDateHeader(dateStr)}</span>
        {isToday(dateStr) && (
          <span className="px-1.5 py-0.5 text-[11px] bg-[#7c83fd] text-white rounded flex-shrink-0">今天</span>
        )}
        <span className="ml-auto flex items-center gap-2 flex-shrink-0">
          <span className="text-xs text-gray-500">{rows.length} 檔</span>
          <span className="text-gray-500 text-xs">{open ? '▲' : '▼'}</span>
        </span>
      </button>

      {open && (
        <>
          {/* Column header */}
          <div className={`hidden md:grid ${COL_WIDTHS} px-4 py-1.5 bg-[#1e1e34] text-xs text-gray-500`}>
            <div>股名/股號</div>
            <div>除權息日</div>
            <div>發放日期</div>
            <div className="text-right">現金股利</div>
            <div className="text-right">股票股利</div>
          </div>
          <div className={`md:hidden grid ${COL_WIDTHS_MOBILE} px-3 py-1.5 bg-[#1e1e34] text-xs text-gray-500`}>
            <div>股名/股號</div>
            <div>除權息日</div>
            <div>發放日期</div>
            <div className="text-right">現金</div>
          </div>
          {rows.map(e => (
            <span key={e.symbol}>
              <DividendRow e={e} />
              <DividendRowMobile e={e} />
            </span>
          ))}
        </>
      )}
    </div>
  );
}

export function CalendarPage() {
  const [activeTab, setActiveTab] = useState('dividend');
  const [range, setRange]         = useState(30);
  const [events, setEvents]       = useState<CalendarEvent[]>([]);
  const [loading, setLoading]     = useState(false);
  const [lastSynced, setLastSynced] = useState<string | null>(null);
  const [openSections, setOpenSections] = useState<Record<string, boolean>>({});

  const toggleSection = (dateStr: string) =>
    setOpenSections(prev => ({ ...prev, [dateStr]: !(prev[dateStr] ?? true) }));

  const toggleAll = (dateList: string[]) => {
    const collapsed = dateList.length > 0 && dateList.every(d => openSections[d] === false);
    setOpenSections(Object.fromEntries(dateList.map(d => [d, collapsed])));
  };

  const load = useCallback(async (days: number) => {
    setLoading(true);
    try {
      const todayStr = getTaiwanToday();
      const endDate = new Date(todayStr + 'T00:00:00');
      const data = await calendarApi.events(todayStr, toISO(addDays(endDate, days)), 'dividend');
      setEvents(data);
    } catch {
      setEvents([]);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load(range);
    calendarApi.lastSynced().then(r => {
      if (r.last_synced) {
        const d = new Date(r.last_synced + 'Z');
        setLastSynced(d.toLocaleString('zh-TW', {
          timeZone: 'Asia/Taipei', month: '2-digit', day: '2-digit',
          hour: '2-digit', minute: '2-digit',
        }));
      }
    }).catch(() => {});
  }, []);

  const grouped = events.reduce<Record<string, CalendarEvent[]>>((acc, e) => {
    (acc[e.event_date] ??= []).push(e);
    return acc;
  }, {});
  const dates = Object.keys(grouped).sort();
  const allCollapsed = dates.length > 0 && dates.every(d => openSections[d] === false);

  return (
    <div className="flex-1 p-3 md:p-6 overflow-auto">
      <div className="flex items-baseline gap-3 mb-4 flex-wrap">
        <h1 className="text-lg font-bold text-white">📅 台股行事歷</h1>
        {lastSynced && <span className="text-xs text-gray-500">更新：{lastSynced}</span>}
      </div>

      {/* Tabs */}
      <div className="flex gap-0 border-b border-[#2a2a4a] mb-5">
        {TABS.map(tab => (
          <button
            key={tab.id}
            disabled={!tab.ready}
            onClick={() => tab.ready && setActiveTab(tab.id)}
            className={`px-4 py-2 text-sm font-medium border-b-2 transition-colors -mb-px ${
              activeTab === tab.id
                ? 'border-[#7c83fd] text-white'
                : tab.ready
                  ? 'border-transparent text-gray-400 hover:text-gray-200'
                  : 'border-transparent text-gray-600 cursor-not-allowed'
            }`}
          >
            {tab.label}
            {!tab.ready && <span className="ml-1 text-[10px] text-gray-600">（即將）</span>}
          </button>
        ))}
        <div className="ml-auto flex items-center gap-2 pb-1">
          {RANGE_OPTIONS.map(o => (
            <button
              key={o.days}
              onClick={() => { setRange(o.days); load(o.days); }}
              className={`px-2.5 py-0.5 text-xs rounded transition-colors ${
                range === o.days ? 'bg-[#7c83fd] text-white' : 'text-gray-500 hover:text-gray-300'
              }`}
            >
              {o.label}
            </button>
          ))}
          {dates.length > 0 && (
            <button
              onClick={() => toggleAll(dates)}
              className="px-2.5 py-0.5 text-xs rounded border border-[#3a3a5a] text-gray-400 hover:border-[#7c83fd] hover:text-white transition-colors"
            >
              {allCollapsed ? '展開全部' : '收合全部'}
            </button>
          )}
        </div>
      </div>

      {/* Content */}
      {activeTab === 'dividend' && (
        loading ? (
          <div className="text-gray-500 text-sm py-12 text-center">載入中...</div>
        ) : dates.length === 0 ? (
          <div className="text-gray-500 text-sm py-12 text-center">查無除權息資料</div>
        ) : (
          <div className="flex flex-col gap-3">
            {dates.map(dateStr => (
              <DateSection
                key={dateStr}
                dateStr={dateStr}
                rows={grouped[dateStr]}
                open={openSections[dateStr] ?? true}
                onToggle={() => toggleSection(dateStr)}
              />
            ))}
          </div>
        )
      )}

      {activeTab === 'analyst' && (
        <div className="text-gray-500 text-sm py-12 text-center">法說會功能即將推出</div>
      )}
      {activeTab === 'shareholder' && (
        <div className="text-gray-500 text-sm py-12 text-center">股東會功能即將推出</div>
      )}
    </div>
  );
}
