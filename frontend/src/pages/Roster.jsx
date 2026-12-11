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
import { formatMonthLabel, isPastMonth } from '../utils/dateHelpers.js';

export default function Roster() {
  const qc = useQueryClient();
  const { state, dispatch, pushToast } = useRosterContext();
  const [openGen, setOpenGen] = useState(false);
  const [genName, setGenName] = useState('');
  const [restVsCov, setRestVsCov] = useState('');
  const [activeJobId, setActiveJobId] = useState(null);
  const [selectedCell, setSelectedCell] = useState(null);

  const past = isPastMonth(state.month);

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
    if (past) publishFailures.push('Past month cannot be modified');
    if (selectedPlan.status !== 'DRAFT') publishFailures.push(`Status is ${selectedPlan.status}`);
    if (selectedPlan.is_stale) publishFailures.push('Inputs changed — click Re-check first');
    if (selectedPlan.open_blocker_count > 0) {
      publishFailures.push(`${selectedPlan.open_blocker_count} must-fix issue(s) remaining`);
    }
  }
  const canPublish = selectedPlan && publishFailures.length === 0;

  useEffect(() => {
    if (!jobData) return;
    if (jobData.status === 'DONE' && jobData.plan_id) {
      pushToast(`Schedule v${jobData.result?.version || ''} generated!`, 'success');
      dispatch({ type: 'SET_PLAN_ID', planId: jobData.plan_id });
      setActiveJobId(null);
      qc.invalidateQueries({ queryKey: ['plans'] });
      qc.invalidateQueries({ queryKey: ['dashboard'] });
      qc.invalidateQueries({ queryKey: ['roster'] });
      qc.invalidateQueries({ queryKey: ['coverage'] });
    } else if (jobData.status === 'FAILED') {
      pushToast(jobData.error || 'Schedule generation failed', 'error');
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
      pushToast('Building schedule...', 'info');
    } catch (err) {
      pushToast(err.message, 'error');
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[#A5A79B]/50 bg-white p-4 shadow-sm">
        <div>
          <h1 className="text-xl font-bold text-[#590907]">
            Monthly Schedule — {formatMonthLabel(state.month)}
          </h1>
          <p className="text-xs text-[#2A1A19]/75">
            {past
              ? 'Past month archive (read-only). Switch to the current month or later to make changes.'
              : 'Each row is a person and each column is a day. Click any Working (W) or Weekly Off (WO) cell to change it.'}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <MonthPicker
            value={state.month}
            onChange={(m) => dispatch({ type: 'SET_MONTH', month: m })}
          />
          {selectedPlan && (
            <a
              href={`/api/v1/plans/${selectedPlan.id}/export?format=csv`}
              className="rounded-md border border-[#A5A79B] bg-white px-3 py-1.5 text-xs font-semibold text-[#2A1A19] hover:bg-[#E8D2B5]/40"
            >
              Download CSV
            </a>
          )}
          {!past && selectedPlan && selectedPlan.is_stale && selectedPlan.status === 'DRAFT' && (
            <button
              type="button"
              onClick={async () => {
                const res = await recheckMut.mutateAsync();
                pushToast(
                  `Re-checked: ${res.issues_opened.length} opened, ${res.issues_closed.length} closed`,
                  'info',
                );
              }}
              className="rounded-md bg-[#E8D2B5] border border-[#590907]/40 px-3 py-1.5 text-xs font-semibold text-[#590907]"
            >
              Re-check Changes
            </button>
          )}
          {!past && selectedPlan && selectedPlan.status === 'PUBLISHED' && (
            <button
              type="button"
              onClick={async () => {
                const draft = await reviseMut.mutateAsync();
                dispatch({ type: 'SET_PLAN_ID', planId: draft.id });
                pushToast(`Created editable draft v${draft.version}`, 'success');
              }}
              className="rounded-md bg-[#590907] px-3 py-1.5 text-xs font-semibold text-[#E8D2B5]"
            >
              Edit via Revised Draft
            </button>
          )}
          {!past && selectedPlan && selectedPlan.status === 'DRAFT' && (
            <button
              type="button"
              disabled={!canPublish || publishMut.isPending}
              title={canPublish ? 'Publish schedule' : publishFailures.join(' · ')}
              onClick={async () => {
                try {
                  await publishMut.mutateAsync();
                  pushToast('Schedule published!', 'success');
                } catch (err) {
                  pushToast(err.message, 'error');
                }
              }}
              className="rounded-md bg-[#590907] px-3.5 py-1.5 text-xs font-semibold text-[#E8D2B5] disabled:bg-[#A5A79B]/40 disabled:text-[#2A1A19]/60"
            >
              Publish
            </button>
          )}
          {!past && (
            <button
              type="button"
              disabled={Boolean(activeJobId)}
              onClick={() => setOpenGen(true)}
              className="rounded-md bg-[#590907] px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-[#590907]/90 disabled:opacity-50"
            >
              {activeJobId ? 'Generating...' : 'Generate New Draft'}
            </button>
          )}
        </div>
      </div>

      {plans.length > 0 && (
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <select
              aria-label="Select plan version"
              value={selectedPlan?.id || ''}
              onChange={(e) =>
                dispatch({ type: 'SET_PLAN_ID', planId: Number(e.target.value) })
              }
              className="rounded-md border border-[#A5A79B] bg-white px-2.5 py-1.5 text-xs font-semibold text-[#2A1A19]"
            >
              {plans.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name} (v{p.version}) — {p.status}
                </option>
              ))}
            </select>
            {selectedPlan && (
              <>
                <Badge color={selectedPlan.status === 'PUBLISHED' ? 'green' : 'blue'}>
                  {selectedPlan.status}
                </Badge>
                {selectedPlan.is_stale && <Badge color="red">Inputs Changed</Badge>}
              </>
            )}
          </div>
          <Legend />
        </div>
      )}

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

      {!selectedPlan ? (
        <div className="rounded-xl border border-dashed border-[#A5A79B] bg-white p-10 text-center">
          <p className="text-sm font-semibold text-[#590907]">
            {past
              ? `No past schedule found for ${formatMonthLabel(state.month)}.`
              : `No schedule created for ${formatMonthLabel(state.month)} yet.`}
          </p>
          <p className="mt-1 text-xs text-[#2A1A19]/75">
            {past
              ? 'Past months are read-only archives. Select December 2026 or a future month to create a new schedule.'
              : 'Click "Generate New Draft" above to automatically build this month’s schedule.'}
          </p>
        </div>
      ) : loadingRoster ? (
        <div className="rounded-xl border border-[#A5A79B]/50 bg-white p-8 text-center text-sm text-[#2A1A19]/70">
          Loading schedule...
        </div>
      ) : (
        <div className="space-y-4">
          <RosterGrid
            roster={rosterData}
            highlightedCells={state.highlightedCells}
            onCellSelect={(empId, cell) => {
              if (past) {
                pushToast('Past months are read-only.', 'info');
                return;
              }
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

      <Modal open={openGen} title={`Create Schedule (${formatMonthLabel(state.month)})`} onClose={() => setOpenGen(false)}>
        <form onSubmit={handleGenerate} className="space-y-4">
          <div>
            <label className="block text-xs font-semibold uppercase text-[#590907] mb-1">
              Schedule Name (optional)
            </label>
            <input
              type="text"
              value={genName}
              onChange={(e) => setGenName(e.target.value)}
              placeholder={`${formatMonthLabel(state.month)} Draft`}
              className="w-full rounded-md border border-[#A5A79B] px-3 py-1.5 text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold uppercase text-[#590907] mb-1">
              When Rest & Client Coverage Clash
            </label>
            <select
              value={restVsCov}
              onChange={(e) => setRestVsCov(e.target.value)}
              className="w-full rounded-md border border-[#A5A79B] px-3 py-1.5 text-sm"
            >
              <option value="">Protect Weekly Rest First (Recommended)</option>
              <option value="PROTECT_REST">Protect Weekly Rest First</option>
              <option value="COVERAGE_FIRST">Fill Client Coverage First</option>
            </select>
          </div>
          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={() => setOpenGen(false)}
              className="rounded-md border border-[#A5A79B] px-3 py-1.5 text-sm"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={generateMut.isPending}
              className="rounded-md bg-[#590907] px-4 py-1.5 text-sm font-semibold text-[#E8D2B5]"
            >
              Build Schedule
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
