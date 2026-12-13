import React, { useEffect, useRef, useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { NavLink, Navigate, Route, Routes, useNavigate } from 'react-router-dom';
import { useEmployees, usePods } from './api/masterHooks.js';
import { useMarkNotificationsRead, useNotifications, useStartupStatus } from './api/planHooks.js';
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

const ALL_NAV_ITEMS = [
  {
    to: '/',
    label: 'Home',
    hint: 'Overview and next steps',
    roles: ['OPS_MANAGER', 'POD_LEAD'],
  },
  {
    to: '/roster',
    label: 'Schedule',
    teamLabel: 'My Schedule',
    hint: 'See and edit who works each day',
    roles: ['OPS_MANAGER', 'POD_LEAD', 'TEAM_MEMBER'],
  },
  {
    to: '/issues',
    label: 'Problems',
    hint: 'Fix gaps and publish the schedule',
    roles: ['OPS_MANAGER', 'POD_LEAD'],
  },
  {
    to: '/leaves',
    label: 'Leaves',
    teamLabel: 'My Leaves',
    hint: 'Approve or request time off',
    roles: ['OPS_MANAGER', 'POD_LEAD', 'TEAM_MEMBER'],
  },
  {
    to: '/coverage',
    label: 'Client Coverage',
    hint: 'See if every client has cover each day',
    roles: ['OPS_MANAGER', 'POD_LEAD'],
  },
  {
    to: '/setup',
    label: 'Team & Rules',
    hint: 'Staff, clients, calendars, and rules',
    roles: ['OPS_MANAGER'],
  },
  {
    to: '/audit',
    label: 'History',
    hint: 'Change log',
    roles: ['OPS_MANAGER'],
  },
];

function RestrictedCard({ message }) {
  return (
    <div className="rounded-xl border border-amber-300 bg-amber-50 p-8 text-center text-sm font-medium text-amber-950">
      {message}
    </div>
  );
}

function AppShell() {
  const qc = useQueryClient();
  const navigate = useNavigate();
  const { state, dispatch } = useRosterContext();
  const [openHowItWorks, setOpenHowItWorks] = useState(false);
  const [openNotifs, setOpenNotifs] = useState(false);
  const monthInitialized = useRef(false);

  const startupQuery = useStartupStatus();
  const startup = startupQuery.data;
  const { data: pods = [] } = usePods();
  const { data: employees = [] } = useEmployees();
  const { data: notifData } = useNotifications();
  const markReadMut = useMarkNotificationsRead();
  const notifs = notifData?.items || [];
  const unreadCount = notifData?.unread_count || 0;

  useEffect(() => {
    if (startup?.status === 'ready' && startup.month && !monthInitialized.current) {
      monthInitialized.current = true;
      if (state.month !== startup.month) {
        dispatch({ type: 'SET_MONTH', month: startup.month });
      }
    }
  }, [dispatch, startup, state.month]);

  if (startupQuery.isLoading || startup?.status === 'preparing') {
    return (
      <main className="flex min-h-screen items-center justify-center bg-[#F8F5F0] px-4 text-[#2A1A19]">
        <p role="status" className="text-lg font-semibold text-[#590907]">
          Preparing your roster...
        </p>
      </main>
    );
  }

  const navItems = ALL_NAV_ITEMS.filter((item) => item.roles.includes(state.role));

  const switchViewingAs = (nextRole, nextEmpId = null, nextPodId = null) => {
    dispatch({
      type: 'SET_VIEWING_AS',
      role: nextRole,
      employeeId: nextEmpId,
      podId: nextPodId,
    });
    qc.invalidateQueries();
    if (nextRole === 'TEAM_MEMBER') {
      navigate('/roster');
    } else if (nextRole === 'POD_LEAD') {
      navigate('/');
    }
  };

  const handleRoleChange = (nextRole) => {
    if (nextRole === 'TEAM_MEMBER') {
      const firstEmp =
        employees.find((e) => e.role === 'AGENT') ||
        employees.find((e) => e.id === state.employeeId) ||
        employees[0];
      switchViewingAs(nextRole, firstEmp?.id || 2, firstEmp?.pod_id || 1);
    } else if (nextRole === 'POD_LEAD') {
      const firstPod = pods.find((p) => p.id === state.podId) || pods[0];
      switchViewingAs(nextRole, firstPod?.lead_employee_id || 1, firstPod?.id || 1);
    } else {
      switchViewingAs(nextRole, null, null);
    }
  };

  return (
    <div className="min-h-screen flex flex-col bg-[#F8F5F0] text-[#2A1A19]">
      <header className="app-header bg-[#590907] text-[#E8D2B5] shadow-md">
        <div className="app-header-inner mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-4 py-3">
          <div className="app-header-navigation flex flex-wrap items-center gap-5">
            <div className="flex flex-col">
              <span className="text-base font-bold tracking-tight text-white">
                Smart Roster
              </span>
              <span className="text-[11px] text-[#E8D2B5]/80">
                Monthly Shift Planner
              </span>
            </div>
            <nav className="app-nav flex flex-wrap items-center gap-1">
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
                  {state.role === 'TEAM_MEMBER' && item.teamLabel ? item.teamLabel : item.label}
                </NavLink>
              ))}
            </nav>
          </div>
          <div className="app-header-tools flex flex-wrap items-center gap-2.5">
            <div className="relative">
              <button
                type="button"
                aria-label="Notifications"
                onClick={() => setOpenNotifs((v) => !v)}
                className="relative rounded-md border border-[#E8D2B5]/60 bg-white/10 px-2.5 py-1 text-xs font-semibold text-[#E8D2B5] hover:bg-white/20"
              >
                Alerts
                {unreadCount > 0 && (
                  <span className="ml-1.5 inline-flex items-center justify-center rounded-full bg-amber-400 px-1.5 py-0.5 text-[10px] font-bold text-[#2A1A19]">
                    {unreadCount}
                  </span>
                )}
              </button>
              {openNotifs && (
                <div className="absolute right-0 z-40 mt-2 w-80 rounded-lg border border-[#A5A79B] bg-white p-3 text-[#2A1A19] shadow-lg">
                  <div className="mb-2 flex items-center justify-between border-b border-[#A5A79B]/40 pb-1.5">
                    <span className="text-xs font-bold text-[#590907]">Notifications</span>
                    {unreadCount > 0 && (
                      <button
                        type="button"
                        onClick={() => markReadMut.mutate(null)}
                        className="text-[11px] font-semibold text-[#590907] underline"
                      >
                        Mark all read
                      </button>
                    )}
                  </div>
                  {notifs.length === 0 ? (
                    <p className="text-xs text-[#2A1A19]/70">No notifications yet.</p>
                  ) : (
                    <ul className="max-h-64 space-y-2 overflow-y-auto text-xs">
                      {notifs.map((n) => (
                        <li
                          key={n.id}
                          className={`rounded border p-2 ${
                            n.is_read ? 'border-[#A5A79B]/40 bg-white' : 'border-amber-300 bg-[#E8D2B5]/30'
                          }`}
                        >
                          <div className="font-semibold text-[#590907]">{n.title}</div>
                          <div className="mt-0.5 text-[#2A1A19]/80">{n.message}</div>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              )}
            </div>
            <button
              type="button"
              onClick={() => setOpenHowItWorks(true)}
              className="rounded-md border border-[#E8D2B5]/60 bg-white/10 px-2.5 py-1 text-xs font-semibold text-[#E8D2B5] hover:bg-white/20"
            >
              How this works
            </button>
            <div className="app-role-controls flex flex-wrap items-center gap-1.5 text-xs font-medium text-[#E8D2B5]">
              <span>Viewing as:</span>
              <select
                aria-label="Viewing as role"
                value={state.role}
                onChange={(e) => handleRoleChange(e.target.value)}
                className="rounded-md bg-[#E8D2B5] px-2.5 py-1 text-xs font-bold text-[#590907] border border-[#A5A79B]"
              >
                <option value="OPS_MANAGER">Operations Manager</option>
                <option value="POD_LEAD">Team Lead</option>
                <option value="TEAM_MEMBER">Team Member</option>
              </select>

              {state.role === 'POD_LEAD' && pods.length > 0 && (
                <select
                  aria-label="Viewing as team"
                  value={state.podId || pods[0]?.id || ''}
                  onChange={(e) => {
                    const pid = Number(e.target.value);
                    const pod = pods.find((p) => p.id === pid);
                    switchViewingAs('POD_LEAD', pod?.lead_employee_id || null, pid);
                  }}
                  className="rounded-md bg-[#E8D2B5] px-2 py-1 text-xs font-semibold text-[#590907] border border-[#A5A79B]"
                >
                  {pods.map((p) => (
                    <option key={p.id} value={p.id}>
                      Team {p.name}
                    </option>
                  ))}
                </select>
              )}

              {state.role === 'TEAM_MEMBER' && employees.length > 0 && (
                <select
                  aria-label="Viewing as person"
                  value={state.employeeId || employees[0]?.id || ''}
                  onChange={(e) => {
                    const eid = Number(e.target.value);
                    const emp = employees.find((x) => x.id === eid);
                    switchViewingAs('TEAM_MEMBER', eid, emp?.pod_id || null);
                  }}
                  className="rounded-md bg-[#E8D2B5] px-2 py-1 text-xs font-semibold text-[#590907] border border-[#A5A79B]"
                >
                  {employees.map((e) => (
                    <option key={e.id} value={e.id}>
                      {e.name}
                    </option>
                  ))}
                </select>
              )}
            </div>
          </div>
        </div>
      </header>

      <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-6">
        {(startup?.status === 'failed' || startupQuery.isError) && (
          <div role="alert" className="mb-4 rounded-md border border-amber-400 bg-amber-50 px-4 py-3 text-sm text-amber-950">
            {startup?.message || 'Roster preparation status could not be checked. Retrying automatically.'}
          </div>
        )}
        <Routes>
          <Route
            path="/"
            element={
              state.role === 'TEAM_MEMBER' ? <Navigate to="/roster" replace /> : <Dashboard />
            }
          />
          <Route path="/roster" element={<Roster />} />
          <Route
            path="/coverage"
            element={
              state.role === 'TEAM_MEMBER' ? (
                <RestrictedCard message="Only Team Leads and Operations Managers can view Client Coverage." />
              ) : (
                <Coverage />
              )
            }
          />
          <Route
            path="/issues"
            element={
              state.role === 'TEAM_MEMBER' ? (
                <RestrictedCard message="Only Team Leads and Operations Managers can review schedule problems." />
              ) : (
                <Issues />
              )
            }
          />
          <Route path="/leaves" element={<Leaves />} />
          <Route
            path="/setup"
            element={
              state.role !== 'OPS_MANAGER' ? (
                <RestrictedCard message="Only the Operations Manager can access Team & Rules." />
              ) : (
                <Setup />
              )
            }
          />
          <Route
            path="/audit"
            element={
              state.role !== 'OPS_MANAGER' ? (
                <RestrictedCard message="Only the Operations Manager can view change history." />
              ) : (
                <Audit />
              )
            }
          />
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
