import React, { useEffect, useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import Badge from '../components/common/Badge.jsx';
import Legend from '../components/common/Legend.jsx';
import Modal from '../components/common/Modal.jsx';
import MonthPicker from '../components/common/MonthPicker.jsx';
import CellPopover from '../components/roster/CellPopover.jsx';
import CoverageStrip from '../components/roster/CoverageStrip.jsx';
import RosterGrid from '../components/roster/RosterGrid.jsx';
import ViewTabs from '../components/roster/ViewTabs.jsx';
import { useAssignments, useBrands, useEmployees, usePods, useProcesses } from '../api/masterHooks.js';
import {
  useGeneratePlan,
  useJobStatus,
  usePlans,
  usePublishPlan,
  useRecheckPlan,
  useRevisePlan,
  useRoster,
} from '../api/planHooks.js';
import { useRosterContext } from '../state/RosterContext.jsx';

export default function Roster() {
  const qc = useQueryClient();
  const { state, dispatch, pushToast } = useRosterContext();
  const [openGen, setOpenGen] = useState(false);
  const [genName, setGenName] = useState('');
  const [restVsCov, setRestVsCov] = useState('');
  const [activeJobId, setActiveJobId] = useState(null);
  const [selectedCell, setSelectedCell] = useState(null); // { employee, cell }

  const { data: pods = [] } = usePods();
  const { data: brands = [] } = useBrands();
  const { data: processes = [] } = useProcesses();
  const { data: employees = [] } = useEmployees();
  const { data: assignments = [] } = useAssignments();
  const { data: plans = [] } = usePlans(state.month);

  const selectedPlan =
    plans.find((p) => p.id === state.selectedPlanId) || plans[0] || null;

  useEffect(() => {
    if (selectedPlan && state.selectedPlanId !== selectedPlan.id) {
      dispatch({ type: 'SET_PLAN_ID', planId: selectedPlan.id });
    }
  }, [selectedPlan, state.selectedPlanId, dispatch]);

  const generateMut = useGeneratePlan();
  const publishMut = usePublishPlan(selectedPlan?.id);
  const recheckMut = useRecheckPlan(selectedPlan?.id);
  const reviseMut = useRevisePlan(selectedPlan?.id);
  const { data: jobData } = useJobStatus(activeJobId);

  const publishFailures = [];
  if (selectedPlan) {
    if (selectedPlan.status !== 'DRAFT') publishFailures.push(`Status is ${selectedPlan.status}`);
    if (selectedPlan.is_stale) publishFailures.push('Plan is stale — run Re-check');
    if (selectedPlan.open_blocker_count > 0) {
      publishFailures.push(`${selectedPlan.open_blocker_count} open BLOCKER(s)`);
    }
  }
  const canPublish = selectedPlan && publishFailures.length === 0;

  useEffect(() => {
    if (!jobData) return;
    if (jobData.status === 'DONE' && jobData.plan_id) {
      pushToast(`Roster v${jobData.result?.version || ''} generated!`, 'success');
      dispatch({ type: 'SET_PLAN_ID', planId: jobData.plan_id });
      setActiveJobId(null);
      qc.invalidateQueries({ queryKey: ['plans'] });
      qc.invalidateQueries({ queryKey: ['roster'] });
      qc.invalidateQueries({ queryKey: ['coverage'] });
    } else if (jobData.status === 'FAILED') {
      pushToast(jobData.error || 'Roster generation failed', 'error');
      setActiveJobId(null);
    }
  }, [jobData, dispatch, pushToast, qc]);

  const rosterParams = {
    view: state.view,
    pod: state.view === 'pod' ? state.filters.podId || pods[0]?.id : undefined,
    brand: state.view === 'brand' ? state.filters.brandId || brands[0]?.id : undefined,
    process: state.view === 'process' ? state.filters.processId || processes[0]?.id : undefined,
    employee: state.view === 'employee' ? state.filters.employeeId || employees[0]?.id : undefined,
  };

  const { data: rosterData, isLoading: loadingRoster } = useRoster(
    selectedPlan?.id,
    rosterParams,
  );

  const handleGenerate = async (e) => {
    e.preventDefault();
    try {
      const options = {};
      if (restVsCov) options.rest_vs_coverage = restVsCov;
      const job = await generateMut.mutateAsync({
        month: state.month,
        name: genName.trim() || undefined,
        options,
      });
      setActiveJobId(job.id);
      setOpenGen(false);
      setGenName('');
      pushToast('Generation job started...', 'info');
    } catch (err) {
      pushToast(err.message, 'error');
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-3">
          <MonthPicker
            value={state.month}
            onChange={(m) => dispatch({ type: 'SET_MONTH', month: m })}
          />
          {plans.length > 0 && (
            <select
              aria-label="Select plan version"
              value={selectedPlan?.id || ''}
              onChange={(e) =>
                dispatch({ type: 'SET_PLAN_ID', planId: Number(e.target.value) })
              }
              className="rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-sm"
            >
              {plans.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name} (v{p.version}) — {p.status}
                </option>
              ))}
            </select>
          )}
          {selectedPlan && (
            <div className="flex items-center gap-2">
              <Badge color={selectedPlan.status === 'PUBLISHED' ? 'green' : 'blue'}>
                {selectedPlan.status}
              </Badge>
              {selectedPlan.is_stale && <Badge color="red">STALE</Badge>}
            </div>
          )}
        </div>

        <div className="flex items-center gap-2">
          {selectedPlan && (
            <a
              href={`/api/v1/plans/${selectedPlan.id}/export?format=csv`}
              className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-50"
            >
              Export CSV
            </a>
          )}
          {selectedPlan && selectedPlan.is_stale && selectedPlan.status === 'DRAFT' && (
            <button
              type="button"
              onClick={async () => {
                const res = await recheckMut.mutateAsync();
                pushToast(
                  `Re-checked: ${res.issues_opened.length} opened, ${res.issues_closed.length} closed`,
                  'info',
                );
              }}
              className="rounded-md bg-amber-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-amber-700"
            >
              Re-check
            </button>
          )}
          {selectedPlan && selectedPlan.status === 'PUBLISHED' && (
            <button
              type="button"
              onClick={async () => {
                const draft = await reviseMut.mutateAsync();
                dispatch({ type: 'SET_PLAN_ID', planId: draft.id });
                pushToast(`Created revised draft v${draft.version}`, 'success');
              }}
              className="rounded-md bg-indigo-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-indigo-700"
            >
              Create Revised Draft
            </button>
          )}
          {activeJobId && (
            <span className="rounded-md bg-indigo-50 px-3 py-1.5 text-xs font-medium text-indigo-700 animate-pulse">
              Generating roster ({jobData?.status || 'QUEUED'})...
            </span>
          )}
          {selectedPlan && selectedPlan.status === 'DRAFT' && (
            <button
              type="button"
              disabled={!canPublish || publishMut.isPending}
              title={canPublish ? 'Publish roster' : publishFailures.join(' · ')}
              onClick={async () => {
                try {
                  await publishMut.mutateAsync();
                  pushToast('Roster published!', 'success');
                } catch (err) {
                  pushToast(err.message, 'error');
                }
              }}
              className="rounded-md bg-emerald-600 px-3.5 py-1.5 text-sm font-medium text-white hover:bg-emerald-700 disabled:bg-slate-300 disabled:text-slate-600"
            >
              Publish
            </button>
          )}
          <button
            type="button"
            disabled={Boolean(activeJobId)}
            onClick={() => setOpenGen(true)}
            className="rounded-md bg-slate-900 px-3.5 py-1.5 text-sm font-medium text-white hover:bg-slate-800 disabled:opacity-50"
          >
            Generate Roster
          </button>
        </div>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3">
        <ViewTabs
          view={state.view}
          onViewChange={(v) => dispatch({ type: 'SET_VIEW', view: v })}
          filters={state.filters}
          onFilterChange={(f) => dispatch({ type: 'SET_FILTERS', filters: f })}
          pods={pods}
          brands={brands}
          processes={processes}
          employees={employees}
        />
        <Legend />
      </div>

      {!selectedPlan ? (
        <div className="rounded-lg border border-dashed border-slate-300 bg-white p-10 text-center">
          <p className="text-sm font-medium text-slate-700">
            No roster plan for {state.month} yet.
          </p>
          <p className="mt-1 text-xs text-slate-500">
            Click Generate Roster to build a draft using OR-Tools CP-SAT.
          </p>
        </div>
      ) : loadingRoster ? (
        <div className="rounded-lg border border-slate-200 bg-white p-8 text-center text-sm text-slate-500">
          Loading roster grid...
        </div>
      ) : (
        <div className="space-y-4">
          <RosterGrid
            roster={rosterData}
            highlightedCells={state.highlightedCells}
            onCellSelect={(empId, cell) => {
              const row = rosterData?.rows?.find((r) => r.employee.id === empId);
              if (row) setSelectedCell({ employee: row.employee, cell });
            }}
          />
          <CoverageStrip
            days={rosterData?.days || []}
            coverage={rosterData?.coverage || []}
          />
          <CellPopover
            plan={selectedPlan}
            employee={selectedCell?.employee}
            cell={selectedCell?.cell}
            assignments={assignments}
            processes={processes}
            onClose={() => setSelectedCell(null)}
          />
        </div>
      )}

      <Modal open={openGen} title={`Generate Roster (${state.month})`} onClose={() => setOpenGen(false)}>
        <form onSubmit={handleGenerate} className="space-y-4">
          <div>
            <label className="block text-xs font-semibold uppercase text-slate-600 mb-1">
              Plan Name (optional)
            </label>
            <input
              type="text"
              value={genName}
              onChange={(e) => setGenName(e.target.value)}
              placeholder={`${state.month} Draft`}
              className="w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold uppercase text-slate-600 mb-1">
              Rule Priority Mode
            </label>
            <select
              value={restVsCov}
              onChange={(e) => setRestVsCov(e.target.value)}
              className="w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm"
            >
              <option value="">Use Global Setting (default PROTECT_REST)</option>
              <option value="PROTECT_REST">PROTECT_REST (Rest above coverage)</option>
              <option value="COVERAGE_FIRST">COVERAGE_FIRST (Coverage above weekly off)</option>
            </select>
          </div>
          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={() => setOpenGen(false)}
              className="rounded-md border border-slate-300 px-3 py-1.5 text-sm"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={generateMut.isPending}
              className="rounded-md bg-slate-900 px-4 py-1.5 text-sm font-medium text-white"
            >
              Start Generation
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
