import React, { useEffect, useMemo, useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import Legend from '../components/common/Legend.jsx';
import Modal from '../components/common/Modal.jsx';
import MonthPicker from '../components/common/MonthPicker.jsx';
import CellPopover from '../components/roster/CellPopover.jsx';
import CoverageStrip from '../components/roster/CoverageStrip.jsx';
import RosterGrid from '../components/roster/RosterGrid.jsx';
import ViewTabs from '../components/roster/ViewTabs.jsx';
import { useAssignments, useBrands, useEmployees, usePods, useProcesses } from '../api/masterHooks.js';
import {
  useApplySuggestion,
  useGeneratePlan,
  useJobStatus,
  usePlans,
  usePublishPlan,
  useRecheckPlan,
  useRevisePlan,
  useRoster,
  useSuggestions,
} from '../api/planHooks.js';
import { useRosterContext } from '../state/RosterContext.jsx';
import { formatMonthLabel, formatPlainDate, isPastMonth } from '../utils/dateHelpers.js';

function ProblemSidePanel({ plan, panelState, onClose, onEditCell, pushToast }) {
  const repIssue = panelState?.issues?.[0] || null;
  const { data: suggestions = [], isFetching } = useSuggestions(
    repIssue?.id,
    Boolean(repIssue && plan?.status === 'DRAFT'),
  );
  const applyMut = useApplySuggestion(plan?.id);

  if (!panelState) return null;
  const { employee, cell, issues } = panelState;
  const actionable = suggestions.filter((s) => s.type !== 'ACCEPT_RISK');
  const recommended = actionable[0] || suggestions[0] || null;

  return (
    <div
      role="dialog"
      aria-label="Problem details"
      className="fixed inset-y-0 right-0 z-40 w-full max-w-md border-l border-[#A5A79B] bg-white shadow-2xl flex flex-col"
    >
      <div className="flex items-center justify-between border-b border-[#A5A79B]/40 bg-[#590907] px-5 py-4 text-[#E8D2B5]">
        <div>
          <div className="text-xs font-medium opacity-85">Problem on this day</div>
          <h3 className="text-base font-bold">
            {employee.name} — {formatPlainDate(cell.date)}
          </h3>
        </div>
        <button
          type="button"
          aria-label="Close problem panel"
          onClick={onClose}
          className="rounded px-2 py-1 text-sm font-bold hover:bg-white/10"
        >
          ✕
        </button>
      </div>

      <div className="flex-1 overflow-y-auto p-5 space-y-4">
        {issues.map((iss) => (
          <div
            key={iss.id}
            className="rounded-lg border border-rose-200 bg-rose-50 p-3.5 space-y-1 text-xs"
          >
            <div className="font-bold text-rose-950">What is wrong</div>
            <p className="text-rose-900">{iss.message}</p>
          </div>
        ))}

        {plan?.status === 'DRAFT' && repIssue && (
          <div className="rounded-lg border border-emerald-200 bg-emerald-50/70 p-4 space-y-3 text-xs">
            <div className="font-bold text-emerald-950">Recommended fix</div>
            {isFetching ? (
              <div className="text-emerald-900/75">Checking who can cover...</div>
            ) : recommended ? (
              <>
                <div>
                  <div className="font-semibold text-emerald-950">{recommended.label}</div>
                  <div className="text-emerald-900/80 mt-0.5">{recommended.description}</div>
                </div>
                <button
                  type="button"
                  disabled={applyMut.isPending}
                  onClick={async () => {
                    try {
                      await applyMut.mutateAsync({
                        issue_id: repIssue.id,
                        suggestion_id: recommended.id,
                      });
                      pushToast(`Applied "${recommended.label}"`, 'success');
                      onClose();
                    } catch (err) {
                      pushToast(err.message, 'error');
                    }
                  }}
                  className="w-full rounded-lg bg-emerald-700 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-800 disabled:opacity-50"
                >
                  {applyMut.isPending ? 'Applying...' : 'Apply this fix'}
                </button>
              </>
            ) : (
              <div className="text-[#2A1A19]/75">
                No automatic fix found. You can edit this day directly below.
              </div>
            )}
          </div>
        )}

        <div className="pt-2 border-t border-[#A5A79B]/30 flex justify-between gap-2">
          <button
            type="button"
            onClick={() => {
              onClose();
              onEditCell(employee, cell);
            }}
            className="rounded-md border border-[#A5A79B] bg-white px-3.5 py-2 text-xs font-semibold text-[#2A1A19] hover:bg-[#E8D2B5]/40"
          >
            Edit this shift manually
          </button>
          <button
            type="button"
            onClick={onClose}
            className="rounded-md bg-[#F8F5F0] px-3.5 py-2 text-xs font-semibold text-[#2A1A19]"
          >
            Close
          </button>
        </div>
      </div>
    </div>
  );
}

export default function Roster() {
  const qc = useQueryClient();
  const { state, dispatch, pushToast } = useRosterContext();
  const [openGen, setOpenGen] = useState(false);
  const [genName, setGenName] = useState('');
  const [restVsCov, setRestVsCov] = useState('');
  const [activeJobId, setActiveJobId] = useState(null);
  const [selectedCell, setSelectedCell] = useState(null);
  const [problemPanel, setProblemPanel] = useState(null);
  const [onlyProblemDays, setOnlyProblemDays] = useState(false);
  const [problemCursor, setProblemCursor] = useState(0);
  const [showHelp, setShowHelp] = useState(false);

  const past = isPastMonth(state.month);
  const monthLabel = formatMonthLabel(state.month);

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

  // Build map of employee_id -> comma-separated client names shown below name
  const employeeClientsMap = useMemo(() => {
    const brandMap = Object.fromEntries(brands.map((b) => [b.id, b.name]));
    const procMap = Object.fromEntries(processes.map((p) => [p.id, p]));
    const map = {};
    for (const a of assignments) {
      if (a.type === 'BACKUP') continue;
      const proc = procMap[a.process_id];
      const bName = proc ? brandMap[proc.brand_id] : null;
      if (!bName) continue;
      if (!map[a.employee_id]) map[a.employee_id] = new Set();
      map[a.employee_id].add(bName);
    }
    const out = {};
    for (const [eid, set] of Object.entries(map)) {
      out[eid] = Array.from(set).join(', ');
    }
    return out;
  }, [assignments, brands, processes]);

  const publishFailures = [];
  if (selectedPlan) {
    if (past) publishFailures.push('Past months cannot be changed');
    if (selectedPlan.status !== 'DRAFT') publishFailures.push('Already published');
    if (selectedPlan.is_stale) {
      publishFailures.push('Team or leave data changed — click Check again first');
    }
    if (selectedPlan.open_blocker_count > 0) {
      publishFailures.push(`${selectedPlan.open_blocker_count} blocking problem(s) left`);
    }
  }
  const canPublish = selectedPlan && publishFailures.length === 0;

  useEffect(() => {
    if (!jobData) return;
    if (jobData.status === 'DONE' && jobData.plan_id) {
      pushToast(`Built ${monthLabel} draft (version ${jobData.result?.version || 1})!`, 'success');
      dispatch({ type: 'SET_PLAN_ID', planId: jobData.plan_id });
      setActiveJobId(null);
      qc.invalidateQueries({ queryKey: ['plans'] });
      qc.invalidateQueries({ queryKey: ['dashboard'] });
      qc.invalidateQueries({ queryKey: ['roster'] });
      qc.invalidateQueries({ queryKey: ['coverage'] });
      qc.invalidateQueries({ queryKey: ['grouped-issues'] });
    } else if (jobData.status === 'FAILED') {
      pushToast(jobData.error || 'Could not build draft', 'error');
      setActiveJobId(null);
    }
  }, [jobData, monthLabel, dispatch, pushToast, qc]);

  const isOpsManager = state.role === 'OPS_MANAGER' || state.role === 'MANAGER';
  const isPodLead = state.role === 'POD_LEAD';
  const isTeamMember = state.role === 'TEAM_MEMBER' || state.role === 'AGENT';

  const scopedPods = isPodLead && state.podId ? pods.filter((p) => p.id === state.podId) : pods;
  const scopedBrands = isPodLead && state.podId ? brands.filter((b) => b.pod_id === state.podId) : brands;
  const scopedEmployees = isPodLead && state.podId ? employees.filter((e) => e.pod_id === state.podId) : employees;

  const rosterParams = isTeamMember
    ? {
        view: 'employee',
        employee: state.employeeId || employees[0]?.id,
      }
    : {
        view: isPodLead && state.view === 'company' ? 'pod' : state.view,
        pod:
          (isPodLead && state.view === 'company' ? 'pod' : state.view) === 'pod'
            ? (isPodLead ? state.podId : state.filters.podId) || scopedPods[0]?.id
            : undefined,
        brand: state.view === 'brand' ? state.filters.brandId || scopedBrands[0]?.id : undefined,
        process: state.view === 'process' ? state.filters.processId || processes[0]?.id : undefined,
        employee: state.view === 'employee' ? state.filters.employeeId || scopedEmployees[0]?.id : undefined,
      };

  const { data: rosterData, isLoading: loadingRoster } = useRoster(
    selectedPlan?.id,
    rosterParams,
  );

  // Collect problem cells in the active view for "N problems. Next problem >"
  const problemCells = useMemo(() => {
    const list = [];
    for (const row of rosterData?.rows || []) {
      for (const cell of row.cells || []) {
        if ((cell.issues || []).some((i) => i.severity === 'BLOCKER')) {
          list.push({
            employeeId: row.employee.id,
            employee: row.employee,
            cell,
            date: cell.date,
          });
        }
      }
    }
    return list;
  }, [rosterData]);

  const handleNextProblem = () => {
    if (problemCells.length === 0) return;
    const idx = problemCursor % problemCells.length;
    const target = problemCells[idx];
    dispatch({
      type: 'SET_HIGHLIGHT',
      cells: [{ employeeId: target.employeeId, date: target.date }],
    });
    setProblemCursor((idx + 1) % problemCells.length);
  };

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
      <div className="rounded-xl border border-[#A5A79B]/50 bg-white p-4 shadow-sm space-y-3">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <div className="flex items-center gap-2">
              <h1 className="text-xl font-bold text-[#590907]">
                Schedule — {monthLabel}
              </h1>
              <button
                type="button"
                aria-label="Help for Schedule page"
                onClick={() => setShowHelp((v) => !v)}
                className="flex h-6 w-6 items-center justify-center rounded-full border border-[#A5A79B] text-xs font-bold text-[#590907] hover:bg-[#E8D2B5]/50"
              >
                ?
              </button>
            </div>
            <p className="mt-1 text-xs text-[#2A1A19]/80">
              {past
                ? `Past month archive for ${monthLabel} (read-only).`
                : 'Each row is a person, each column is a day. Click a W or WO to change it.'}
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <MonthPicker
              value={state.month}
              onChange={(m) => dispatch({ type: 'SET_MONTH', month: m })}
            />
            {selectedPlan && !isTeamMember && (
              <a
                href={`/api/v1/plans/${selectedPlan.id}/export?format=csv`}
                className="rounded-md border border-[#A5A79B] bg-white px-3 py-1.5 text-xs font-semibold text-[#2A1A19] hover:bg-[#E8D2B5]/40"
              >
                Download CSV
              </a>
            )}
            {!past && !isTeamMember && selectedPlan && selectedPlan.is_stale && selectedPlan.status === 'DRAFT' && (
              <button
                type="button"
                onClick={async () => {
                  const res = await recheckMut.mutateAsync();
                  pushToast(
                    `Checked again: ${res.issues_opened.length} opened, ${res.issues_closed.length} closed`,
                    'info',
                  );
                }}
                className="rounded-md bg-[#E8D2B5] border border-[#590907]/40 px-3 py-1.5 text-xs font-semibold text-[#590907]"
              >
                Check again
              </button>
            )}
            {!past && !isTeamMember && selectedPlan && selectedPlan.status === 'PUBLISHED' && (
              <button
                type="button"
                disabled={!isOpsManager}
                title={
                  isOpsManager
                    ? 'Start a new draft revision'
                    : 'Only the Operations Manager can start a revised draft.'
                }
                onClick={async () => {
                  const draft = await reviseMut.mutateAsync();
                  dispatch({ type: 'SET_PLAN_ID', planId: draft.id });
                  pushToast(`Started new draft (version ${draft.version})`, 'success');
                }}
                className="rounded-md bg-[#590907] px-3 py-1.5 text-xs font-semibold text-[#E8D2B5] disabled:opacity-50 disabled:cursor-not-allowed"
              >
                Start revised draft
              </button>
            )}
            {!past && !isTeamMember && selectedPlan && selectedPlan.status === 'DRAFT' && (
              <button
                type="button"
                disabled={!isOpsManager || !canPublish || publishMut.isPending}
                title={
                  !isOpsManager
                    ? 'Only the Operations Manager can publish.'
                    : canPublish
                      ? 'Publish schedule'
                      : publishFailures.join(' · ')
                }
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
            {!past && !isTeamMember && (
              <button
                type="button"
                disabled={!isOpsManager || Boolean(activeJobId)}
                title={
                  isOpsManager
                    ? 'Build a new monthly draft'
                    : 'Only the Operations Manager can build a new schedule draft.'
                }
                onClick={() => setOpenGen(true)}
                className="rounded-md bg-[#590907] px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-[#590907]/90 disabled:opacity-50 disabled:cursor-not-allowed"
              >
                {activeJobId ? 'Building...' : 'Build new draft'}
              </button>
            )}
          </div>
        </div>

        {showHelp && (
          <div className="rounded-lg border border-[#A5A79B]/50 bg-[#F8F5F0] p-3 text-xs text-[#2A1A19]">
            Hover over any box to read a plain sentence about that day. Click any red dot to see what is wrong and fix it in one click, or click a W/WO box to change someone’s shift manually.
          </div>
        )}

        <div className="grid grid-cols-1 gap-2 border-t border-[#A5A79B]/30 pt-2.5 text-xs text-[#2A1A19]/80 md:grid-cols-3">
          <div>
            <span className="font-semibold text-[#590907]">What you are looking at: </span>
            Who works and who is off every day in {monthLabel}.
          </div>
          <div>
            <span className="font-semibold text-[#590907]">Is anything wrong? </span>
            {problemCells.length > 0
              ? `${problemCells.length} problem day${problemCells.length === 1 ? '' : 's'} marked with a red dot.`
              : selectedPlan
                ? 'No problem days marked in this view.'
                : 'No schedule draft built yet.'}
          </div>
          <div>
            <span className="font-semibold text-[#590907]">What to do next: </span>
            Click any red dot to fix a gap, or click W/WO to edit a shift.
          </div>
        </div>
      </div>

      {/* Controls: Version selector + Problem count & Next button + Filter toggle */}
      {plans.length > 0 && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[#A5A79B]/40 bg-white px-4 py-2.5 shadow-sm">
          <div className="flex flex-wrap items-center gap-2.5">
            <select
              aria-label="Select schedule version"
              value={selectedPlan?.id || ''}
              onChange={(e) =>
                dispatch({ type: 'SET_PLAN_ID', planId: Number(e.target.value) })
              }
              className="rounded-md border border-[#A5A79B] bg-white px-2.5 py-1 text-xs font-semibold text-[#2A1A19]"
            >
              {plans.map((p) => (
                <option key={p.id} value={p.id}>
                  {`${formatMonthLabel(p.month)} ${p.status === 'PUBLISHED' ? 'published' : 'draft'}, version ${p.version}`}
                </option>
              ))}
            </select>
            {selectedPlan && (
              <span
                className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                  selectedPlan.status === 'PUBLISHED'
                    ? 'bg-emerald-100 text-emerald-900'
                    : 'bg-[#E8D2B5] text-[#590907]'
                }`}
              >
                {selectedPlan.status === 'PUBLISHED' ? 'Published' : 'Draft'}
              </span>
            )}
            {selectedPlan?.is_stale && (
              <span className="rounded-full bg-amber-100 px-2.5 py-0.5 text-xs font-semibold text-amber-900">
                Needs Check again
              </span>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <div className="flex items-center gap-2 text-xs">
              <span className="font-semibold text-[#590907]">
                {`${problemCells.length} problem${problemCells.length === 1 ? '' : 's'}.`}
              </span>
              {problemCells.length > 0 && (
                <button
                  type="button"
                  onClick={handleNextProblem}
                  className="rounded border border-[#590907]/40 bg-[#E8D2B5]/60 px-2.5 py-1 text-xs font-semibold text-[#590907] hover:bg-[#E8D2B5]"
                >
                  Next problem &gt;
                </button>
              )}
            </div>

            <label className="flex items-center gap-1.5 text-xs font-medium text-[#2A1A19] cursor-pointer">
              <input
                type="checkbox"
                checked={onlyProblemDays}
                onChange={(e) => setOnlyProblemDays(e.target.checked)}
              />
              <span>Show only problem days</span>
            </label>
          </div>
        </div>
      )}

      {/* Always-visible 1-line Legend */}
      <Legend />

      {!isTeamMember && (
        <ViewTabs
          view={rosterParams.view}
          onViewChange={(v) => dispatch({ type: 'SET_VIEW', view: v })}
          filters={state.filters}
          onFilterChange={(f) => dispatch({ type: 'SET_FILTERS', filters: f })}
          pods={scopedPods}
          brands={scopedBrands}
          processes={processes}
          employees={scopedEmployees}
          role={state.role}
        />
      )}

      {!selectedPlan ? (
        <div className="rounded-xl border border-dashed border-[#A5A79B] bg-white p-10 text-center">
          <p className="text-sm font-semibold text-[#590907]">
            {past
              ? `No saved schedule found for ${monthLabel}.`
              : `No draft schedule built for ${monthLabel} yet.`}
          </p>
          <p className="mt-1 text-xs text-[#2A1A19]/75">
            {past
              ? 'Past months cannot be edited. Switch to December 2026 or later.'
              : 'Click Build new draft above to create this month’s schedule.'}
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
            employeeClientsMap={employeeClientsMap}
            onlyProblemDays={onlyProblemDays}
            onCellSelect={(empId, cell) => {
              if (isTeamMember) {
                pushToast('Only Team Leads and Operations Managers can edit shifts.', 'info');
                return;
              }
              if (past) {
                pushToast('Past months are read-only.', 'info');
                return;
              }
              const row = rosterData?.rows?.find((r) => r.employee.id === empId);
              if (row) setSelectedCell({ employee: row.employee, cell });
            }}
            onProblemDotClick={(empId, cell, issues) => {
              if (isTeamMember) return;
              const row = rosterData?.rows?.find((r) => r.employee.id === empId);
              if (row) {
                setProblemPanel({ employee: row.employee, cell, issues });
              }
            }}
          />
          {!isTeamMember && (
            <CoverageStrip
              days={rosterData?.days || []}
              coverage={rosterData?.coverage || []}
            />
          )}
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

      <ProblemSidePanel
        plan={selectedPlan}
        panelState={problemPanel}
        onClose={() => setProblemPanel(null)}
        onEditCell={(emp, cell) => setSelectedCell({ employee: emp, cell })}
        pushToast={pushToast}
      />

      <Modal open={openGen} title={`Build new draft (${monthLabel})`} onClose={() => setOpenGen(false)}>
        <form onSubmit={handleGenerate} className="space-y-4">
          <div>
            <label className="block text-xs font-semibold text-[#590907] mb-1">
              Draft name (optional)
            </label>
            <input
              type="text"
              value={genName}
              onChange={(e) => setGenName(e.target.value)}
              placeholder={`${monthLabel} Draft`}
              className="w-full rounded-md border border-[#A5A79B] px-3 py-1.5 text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-[#590907] mb-1">
              If a weekly off clashes with client cover
            </label>
            <select
              value={restVsCov}
              onChange={(e) => setRestVsCov(e.target.value)}
              className="w-full rounded-md border border-[#A5A79B] px-3 py-1.5 text-sm"
            >
              <option value="">Keep the weekly off and show a gap (recommended)</option>
              <option value="PROTECT_REST">Keep the weekly off and show a gap</option>
              <option value="COVERAGE_FIRST">Cancel the weekly off to cover the client</option>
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
              Build draft
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
