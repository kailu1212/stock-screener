// frontend/src/App.tsx
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import { Sidebar } from './components/Sidebar';
import { Scanner } from './pages/Scanner';
import { Watchlist } from './pages/Watchlist';
import { StockDetail } from './pages/StockDetail';
import { MoneyFlow } from './pages/MoneyFlow';
import { SectorStrength } from './pages/SectorStrength';

export default function App() {
  return (
    <BrowserRouter>
      <div className="flex min-h-screen bg-bg">
        <Sidebar />
        <main className="flex-1 overflow-hidden">
          <Routes>
            <Route path="/" element={<Navigate to="/scanner" replace />} />
            <Route path="/scanner" element={<Scanner />} />
            <Route path="/flow" element={<MoneyFlow />} />
            <Route path="/sectors" element={<SectorStrength />} />
            <Route path="/watchlist" element={<Watchlist />} />
            <Route path="/stock/:symbol" element={<StockDetail />} />
          </Routes>
        </main>
      </div>
    </BrowserRouter>
  );
}
