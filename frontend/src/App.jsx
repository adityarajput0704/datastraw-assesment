import React, { useState } from 'react';
import { NavLink, Route, Routes } from 'react-router-dom';
import HowItWorksModal from './components/common/HowItWorksModal.jsx';
import ToastContainer from './components/common/Toast.jsx';
import Audit from './pages/Audit.jsx';
import Coverage from './pages/Coverage.jsx';
import Dashboard from './pages/Dashboard.jsx';
import Issues from './pages/Issues.jsx';
import Leaves from './pages/Leaves.jsx';
import Roster from './pages/Roster.jsx';
import Setup from './pages/Setup.jsx';
import { RosterProvider, useRosterContext } from './state/RosterContext.jsx';

const navItems = [
  { to: '/', label: 'Home', hint: 'Overview and next steps' },
  { to: '/roster', label: 'Schedule', hint: 'See and edit who works each day' },
  { to: '/issues', label: 'Problems', hint: 'Fix gaps and publish the schedule' },
  { to: '/leaves', label: 'Leaves', hint: 'Approve time off' },
  { to: '/coverage', label: 'Client Coverage', hint: 'See if every client has cover each day' },
  { to: '/setup', label: 'Team & Rules', hint: 'Staff, clients, calendars, and rules' },
  { to: '/audit', label: 'History', hint: 'Change log' },
];

function AppShell() {
  const { state, dispatch } = useRosterContext();
  const [openHowItWorks, setOpenHowItWorks] = useState(false);

  return (
    <div className="min-h-screen flex flex-col bg-[#F8F5F0] text-[#2A1A19]">
      <header className="bg-[#590907] text-[#E8D2B5] shadow-md">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-4 py-3">
          <div className="flex flex-wrap items-center gap-5">
            <div className="flex flex-col">
              <span className="text-base font-bold tracking-tight text-white">
                Smart Roster
              </span>
              <span className="text-[11px] text-[#E8D2B5]/80">
                Monthly Shift Planner
              </span>
            </div>
            <nav className="flex flex-wrap items-center gap-1">
              {navItems.map((item) => (
                <NavLink
                  key={item.to}
                  to={item.to}
                  end={item.to === '/'}
                  title={item.hint}
                  className={({ isActive }) =>
                    `rounded-md px-3 py-1.5 text-sm font-medium transition ${
                      isActive
                        ? 'bg-[#E8D2B5] text-[#590907] font-semibold shadow-sm'
                        : 'text-[#E8D2B5]/90 hover:bg-white/10 hover:text-white'
                    }`
                  }
                >
                  {item.label}
                </NavLink>
              ))}
            </nav>
          </div>
          <div className="flex flex-wrap items-center gap-2.5">
            <button
              type="button"
              onClick={() => setOpenHowItWorks(true)}
              className="rounded-md border border-[#E8D2B5]/60 bg-white/10 px-2.5 py-1 text-xs font-semibold text-[#E8D2B5] hover:bg-white/20"
            >
              How this works
            </button>
            <label className="flex items-center gap-2 text-xs font-medium text-[#E8D2B5]">
              <span>Signed in as</span>
              <select
                aria-label="Active role"
                value={state.role}
                onChange={(e) => dispatch({ type: 'SET_ROLE', role: e.target.value })}
                className="rounded-md bg-[#E8D2B5] px-2.5 py-1 text-xs font-bold text-[#590907] border border-[#A5A79B]"
              >
                <option value="MANAGER">Manager</option>
                <option value="POD_LEAD">Team Lead</option>
                <option value="AGENT">Team Member (View Only)</option>
              </select>
            </label>
          </div>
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
      <HowItWorksModal open={openHowItWorks} onClose={() => setOpenHowItWorks(false)} />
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
