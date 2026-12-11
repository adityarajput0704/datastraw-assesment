import React from 'react';
import { NavLink, Route, Routes } from 'react-router-dom';
import ToastContainer from './components/common/Toast.jsx';
import Audit from './pages/Audit.jsx';
import Coverage from './pages/Coverage.jsx';
import Dashboard from './pages/Dashboard.jsx';
import Issues from './pages/Issues.jsx';
import Leaves from './pages/Leaves.jsx';
import Roster from './pages/Roster.jsx';
import Setup from './pages/Setup.jsx';
import { RosterProvider, useRosterContext } from './state/RosterContext.jsx';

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

function AppShell() {
  const { state, dispatch } = useRosterContext();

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
          <label className="flex items-center gap-2 text-xs font-medium text-slate-600">
            <span>Role</span>
            <select
              aria-label="Active role"
              value={state.role}
              onChange={(e) => dispatch({ type: 'SET_ROLE', role: e.target.value })}
              className="rounded-full bg-indigo-50 px-2.5 py-1 text-xs font-semibold text-indigo-700 border border-indigo-200"
            >
              <option value="MANAGER">MANAGER</option>
              <option value="POD_LEAD">POD_LEAD</option>
              <option value="AGENT">AGENT</option>
            </select>
          </label>
        </div>
      </header>

      <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-6">
        <Routes>
          <Route path="/" element={<Dashboard />} />
          <Route path="/roster" element={<Roster />} />
          <Route path="/coverage" element={<Coverage />} />
          <Route path="/issues" element={<Issues />} />
          <Route path="/leaves" element={<Leaves />} />
          <Route path="/setup" element={<Setup />} />
          <Route path="/audit" element={<Audit />} />
        </Routes>
      </main>
      <ToastContainer />
    </div>
  );
}

export default function App() {
  return (
    <RosterProvider>
      <AppShell />
    </RosterProvider>
  );
}
