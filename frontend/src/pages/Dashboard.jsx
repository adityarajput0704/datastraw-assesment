import React, { useEffect } from 'react';
import { Link } from 'react-router-dom';
import Badge from '../components/common/Badge.jsx';
import MonthPicker from '../components/common/MonthPicker.jsx';
import { usePlans } from '../api/planHooks.js';
import { useRosterContext } from '../state/RosterContext.jsx';
import { formatMonthLabel } from '../utils/dateHelpers.js';

export default function Dashboard() {
  const { state, dispatch } = useRosterContext();
  const { data: plans = [], isLoading } = usePlans(state.month);

  const selectedPlan =
    plans.find((p) => p.id === state.selectedPlanId) || plans[0] || null;

  useEffect(() => {
    if (selectedPlan && state.selectedPlanId !== selectedPlan.id) {
      dispatch({ type: 'SET_PLAN_ID', planId: selectedPlan.id });
    }
  }, [selectedPlan, state.selectedPlanId, dispatch]);

  const readyToPublish =
    selectedPlan &&
    selectedPlan.status === 'DRAFT' &&
    !selectedPlan.is_stale &&
    selectedPlan.open_blocker_count === 0;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-bold text-slate-900">
            Dashboard — {formatMonthLabel(state.month)}
          </h1>
          <p className="text-sm text-slate-500">
            Overview of monthly roster versions, rule issues, and publish readiness.
          </p>
        </div>
        <div className="flex items-center gap-3">
          <MonthPicker
            value={state.month}
            onChange={(m) => dispatch({ type: 'SET_MONTH', month: m })}
          />
          <Link
            to="/roster"
            className="rounded-md bg-slate-900 px-3.5 py-1.5 text-sm font-medium text-white hover:bg-slate-800"
          >
            Open Roster
          </Link>
        </div>
      </div>

      {isLoading ? (
        <div className="rounded-lg border border-slate-200 bg-white p-6 text-sm text-slate-500">
          Loading plans...
        </div>
      ) : !selectedPlan ? (
        <div className="rounded-lg border border-dashed border-slate-300 bg-white p-8 text-center">
          <p className="text-sm font-medium text-slate-700">
            No roster plans exist yet for {formatMonthLabel(state.month)}.
          </p>
          <p className="mt-1 text-xs text-slate-500">
            Open the Roster page and click Generate to create a draft plan.
          </p>
          <Link
            to="/roster"
            className="mt-4 inline-block rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white"
          >
            Go to Roster & Generate
          </Link>
        </div>
      ) : (
        <>
          <div className="flex flex-wrap items-center justify-between gap-4 rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
            <div className="space-y-1">
              <div className="flex items-center gap-2">
                <span className="text-base font-bold text-slate-900">
                  {selectedPlan.name} (v{selectedPlan.version})
                </span>
                <Badge
                  color={
                    selectedPlan.status === 'PUBLISHED'
                      ? 'green'
                      : selectedPlan.status === 'DRAFT'
                        ? 'blue'
                        : 'gray'
                  }
                >
                  {selectedPlan.status}
                </Badge>
                {selectedPlan.is_stale && <Badge color="red">STALE</Badge>}
              </div>
              <p className="text-xs text-slate-500">
                Input hash: <code>{selectedPlan.input_hash}</code>
                {selectedPlan.solver_stats?.solve_time_ms !== undefined &&
                  ` · Solved in ${(selectedPlan.solver_stats.solve_time_ms / 1000).toFixed(2)}s (${selectedPlan.solver_stats.status})`}
              </p>
            </div>

            <div className="flex items-center gap-3">
              {selectedPlan.status === 'PUBLISHED' ? (
                <Badge color="green">Official Published Roster</Badge>
              ) : readyToPublish ? (
                <Badge color="green">Ready to publish</Badge>
              ) : (
                <Badge color="red">
                  Not ready ({selectedPlan.is_stale ? 'Stale' : `${selectedPlan.open_blocker_count} open blockers`})
                </Badge>
              )}
            </div>
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            <div className="rounded-lg border border-red-200 bg-red-50 p-4">
              <div className="text-xs font-semibold uppercase text-red-700">Blockers</div>
              <div className="mt-1 text-2xl font-bold text-red-900">
                {selectedPlan.open_blocker_count}{' '}
                <span className="text-xs font-normal text-red-700">
                  open ({selectedPlan.blocker_count} total)
                </span>
              </div>
            </div>
            <div className="rounded-lg border border-amber-200 bg-amber-50 p-4">
              <div className="text-xs font-semibold uppercase text-amber-700">Warnings</div>
              <div className="mt-1 text-2xl font-bold text-amber-900">
                {selectedPlan.warning_count}
              </div>
            </div>
            <div className="rounded-lg border border-blue-200 bg-blue-50 p-4">
              <div className="text-xs font-semibold uppercase text-blue-700">Info Notes</div>
              <div className="mt-1 text-2xl font-bold text-blue-900">
                {selectedPlan.info_count}
              </div>
            </div>
          </div>

          <div className="rounded-lg border border-slate-200 bg-white p-4">
            <h2 className="text-sm font-semibold text-slate-900 mb-3">
              Plans for {formatMonthLabel(state.month)}
            </h2>
            <div className="space-y-2">
              {plans.map((p) => (
                <div
                  key={p.id}
                  className="flex items-center justify-between rounded border border-slate-100 px-3 py-2 text-sm hover:bg-slate-50"
                >
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={() => dispatch({ type: 'SET_PLAN_ID', planId: p.id })}
                      className="font-semibold text-indigo-600 hover:underline"
                    >
                      {p.name} (v{p.version})
                    </button>
                    <Badge color={p.status === 'PUBLISHED' ? 'green' : 'blue'}>
                      {p.status}
                    </Badge>
                    {p.is_stale && <Badge color="red">STALE</Badge>}
                  </div>
                  <div className="text-xs text-slate-500">
                    {p.open_blocker_count} open blockers · {p.warning_count} warnings
                  </div>
                </div>
              ))}
            </div>
          </div>
        </>
      )}
    </div>
  );
}
