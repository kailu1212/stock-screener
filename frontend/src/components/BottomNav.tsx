import { NavLink } from 'react-router-dom';

const tabs = [
  { to: '/scanner',         icon: '🔍', label: '掃描' },
  { to: '/flow',            icon: '💰', label: '資金' },
  { to: '/foreign-ratings', icon: '💼', label: '外資' },
  { to: '/sectors',         icon: '🔥', label: '族群' },
  { to: '/watchlist',       icon: '⭐', label: '觀察' },
  { to: '/global',          icon: '🌐', label: '全球' },
  { to: '/market/focus',    icon: '🗺️', label: '焦點' },
  { to: '/calendar',        icon: '📅', label: '行事歷' },
];

export function BottomNav() {
  return (
    <nav className="fixed bottom-0 left-0 right-0 bg-[#1a1a2e] border-t border-[#2a2a4a] z-50 overflow-x-auto scrollbar-none">
      <div className="flex min-w-max">
        {tabs.map(tab => (
          <NavLink
            key={tab.to}
            to={tab.to}
            className={({ isActive }) =>
              `flex flex-col items-center justify-center py-2 gap-0.5 transition-colors w-16 shrink-0 ${
                isActive ? 'text-[#7c83fd]' : 'text-gray-500'
              }`
            }
          >
            <span className="text-base leading-none">{tab.icon}</span>
            <span className="text-[9px]">{tab.label}</span>
          </NavLink>
        ))}
      </div>
    </nav>
  );
}
