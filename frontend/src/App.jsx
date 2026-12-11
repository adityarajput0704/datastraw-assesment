import React from 'react';
import { NavLink, Route, Routes } from 'react-router-dom';

function PlaceholderPage({ title }) {
  return (
    <div className="rounded-lg border border-slate-200 bg-white p-6 shadow-sm">
      <h2 className="text-lg font-semibold text-slate-900">{title}</h2>
      <p className="mt-1 text-sm text-slate-500">Ready for implementation in upcoming phases.</p>
    </div>
  );
}

const navItems = [
  { to: '/', label: 'Dashboard' },
  { to: '/roster', label: 'Roster' },
  { to: '/coverage', label: 'Coverage' },
  { to: '/issues', label: 'Issues' },
  { to: '/leaves', label: 'Leaves' },
  { to: '/setup', label: 'Setup' },
  { to: '/audit', label: 'Audit' },
];

export default function App() {
  return (
    <div className="min-h-screen flex flex-col">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-4 py-3">
          <div className="flex items-center gap-6">
            <span className="text-base font-bold tracking-tight text-slate-900">
              Smart Roster
            </span>
            <nav className="flex items-center gap-1">
              {navItems.map((item) => (
                <NavLink
                  key={item.to}
                  to={item.to}
                  end={item.to === '/'}
                  className={({ isActive }) =>
                    `rounded-md px-3 py-1.5 text-sm font-medium transition ${
                      isActive
                        ? 'bg-slate-900 text-white'
                        : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900'
                    }`
                  }
                >
                  {item.label}
                </NavLink>
              ))}
            </nav>
          </div>
          <span className="rounded-full bg-indigo-50 px-2.5 py-1 text-xs font-medium text-indigo-700">
            MANAGER
          </span>
        </div>
      </header>

      <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-6">
        <Routes>
          <Route path="/" element={<PlaceholderPage title="Dashboard" />} />
          <Route path="/roster" element={<PlaceholderPage title="Roster" />} />
          <Route path="/coverage" element={<PlaceholderPage title="Coverage" />} />
          <Route path="/issues" element={<PlaceholderPage title="Issues" />} />
          <Route path="/leaves" element={<PlaceholderPage title="Leaves" />} />
          <Route path="/setup" element={<PlaceholderPage title="Setup" />} />
          <Route path="/audit" element={<PlaceholderPage title="Audit" />} />
        </Routes>
      </main>
    </div>
  );
}
