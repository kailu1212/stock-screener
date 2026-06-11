import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import { Sidebar } from './components/Sidebar';
import { BottomNav } from './components/BottomNav';
import { Scanner } from './pages/Scanner';
import { Watchlist } from './pages/Watchlist';
import { StockDetail } from './pages/StockDetail';
import { MoneyFlow } from './pages/MoneyFlow';
import { SectorStrength } from './pages/SectorStrength';
import { CalendarPage } from './pages/CalendarPage';
import { GlobalMarket } from './pages/GlobalMarket';
import { ForeignRatings } from './pages/ForeignRatings';

export default function App() {
  return (
    <BrowserRouter>
      <div className="flex min-h-screen bg-bg">
        {/* Desktop sidebar */}
        <div className="hidden md:block">
          <Sidebar />
        </div>
        <main className="flex-1 overflow-hidden pb-14 md:pb-0">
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
          </Routes>
        </main>
        {/* Mobile bottom nav */}
        <div className="md:hidden">
          <BottomNav />
        </div>
      </div>
    </BrowserRouter>
  );
}
