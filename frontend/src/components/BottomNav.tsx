import { NavLink } from 'react-router-dom';

const tabs = [
  { to: '/scanner',  icon: '🔍', label: '掃描' },
  { to: '/flow',     icon: '💰', label: '資金' },
  { to: '/sectors',  icon: '🔥', label: '族群' },
  { to: '/watchlist',icon: '⭐', label: '觀察' },
  { to: '/global',   icon: '🌐', label: '全球' },
];

export function BottomNav() {
  return (
    <nav className="fixed bottom-0 left-0 right-0 bg-[#1a1a2e] border-t border-[#2a2a4a] flex z-50">
      {tabs.map(tab => (
        <NavLink
          key={tab.to}
          to={tab.to}
          className={({ isActive }) =>
            `flex-1 flex flex-col items-center justify-center py-2 gap-0.5 text-xs transition-colors ${
              isActive ? 'text-[#7c83fd]' : 'text-gray-500'
            }`
          }
        >
          <span className="text-lg leading-none">{tab.icon}</span>
          <span>{tab.label}</span>
        </NavLink>
      ))}
    </nav>
  );
}
