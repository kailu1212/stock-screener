import { BrowserRouter, Routes, Route, Navigate, useLocation } from 'react-router-dom';
import { Sidebar } from './components/Sidebar';
import { BottomNav } from './components/BottomNav';
import { StockSearch } from './components/StockSearch';
import { Scanner } from './pages/Scanner';
import { Watchlist } from './pages/Watchlist';
import { StockDetail } from './pages/StockDetail';
import { MoneyFlow } from './pages/MoneyFlow';
import { SectorStrength } from './pages/SectorStrength';
import { CalendarPage } from './pages/CalendarPage';
import { GlobalMarket } from './pages/GlobalMarket';
import { ForeignRatings } from './pages/ForeignRatings';
import { MarketFocus } from './pages/MarketFocus';
import { TagDetail } from './pages/TagDetail';

function MobileSearchBar() {
  const location = useLocation();
  if (location.pathname.startsWith('/stock/')) return null;
  return (
    <div className="md:hidden px-3 py-2 bg-[#1a1a2e] border-b border-[#2a2a4a] sticky top-0 z-30">
      <StockSearch />
    </div>
  );
}

export default function App() {
  return (
    <BrowserRouter>
      <div className="flex min-h-screen bg-bg">
        {/* Desktop sidebar */}
        <div className="hidden md:block">
          <Sidebar />
        </div>
        <main className="flex-1 flex flex-col overflow-hidden pb-14 md:pb-0">
          <MobileSearchBar />
          <div className="flex-1 overflow-hidden">
            <Routes>
              <Route path="/" element={<Navigate to="/scanner" replace />} />
              <Route path="/scanner" element={<Scanner />} />
              <Route path="/flow" element={<MoneyFlow />} />
              <Route path="/sectors" element={<SectorStrength />} />
              <Route path="/watchlist" element={<Watchlist />} />
              <Route path="/stock/:symbol" element={<StockDetail />} />
              <Route path="/calendar" element={<CalendarPage />} />
              <Route path="/global" element={<GlobalMarket />} />
              <Route path="/foreign-ratings" element={<ForeignRatings />} />
              <Route path="/market/focus" element={<MarketFocus />} />
              <Route path="/market/focus/:tag" element={<TagDetail />} />
            </Routes>
          </div>
        </main>
        {/* Mobile bottom nav */}
        <div className="md:hidden">
          <BottomNav />
        </div>
      </div>
    </BrowserRouter>
  );
}
