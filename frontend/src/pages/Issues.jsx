import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import Badge from '../components/common/Badge.jsx';
import Modal from '../components/common/Modal.jsx';
import MonthPicker from '../components/common/MonthPicker.jsx';
import DiffViewer from '../components/issues/DiffViewer.jsx';
import IssueList from '../components/issues/IssueList.jsx';
import SuggestionList from '../components/issues/SuggestionList.jsx';
import { useBrands, usePods, useProcesses } from '../api/masterHooks.js';
import {
  useAcknowledgeIssue,
  useApplyRepair,
  useIssues,
  usePlans,
  usePublishPlan,
  useRecheckPlan,
  useRepairPreview,
  useRevisePlan,
  useValidatePlan,
} from '../api/planHooks.js';
import { formatMonthLabel, isPastMonth } from '../utils/dateHelpers.js';
import { useRosterContext } from '../state/RosterContext.jsx';

export default function Issues() {
  const navigate = useNavigate();
  const { state, dispatch, pushToast } = useRosterContext();
  const [filters, setFilters] = useState({
    severity: '',
    state: 'OPEN',
    brand: '',
    process: '',
    pod: '',
    level: '',
  });

  const { data: plans = [] } = usePlans(state.month);
  const { data: brands = [] } = useBrands();
  const { data: processes = [] } = useProcesses();
  const { data: pods = [] } = usePods();

  const selectedPlan =
    plans.find((p) => p.id === state.selectedPlanId) || plans[0] || null;

  useEffect(() => {
    if (selectedPlan && state.selectedPlanId !== selectedPlan.id) {
      dispatch({ type: 'SET_PLAN_ID', planId: selectedPlan.id });
    }
  }, [selectedPlan, state.selectedPlanId, dispatch]);

  const { data: issues = [], isLoading } = useIssues(selectedPlan?.id, filters);
  const ackMut = useAcknowledgeIssue(selectedPlan?.id);
  const validateMut = useValidatePlan(selectedPlan?.id);
  const recheckMut = useRecheckPlan(selectedPlan?.id);
  const reviseMut = useRevisePlan(selectedPlan?.id);
  const repairPrevMut = useRepairPreview(selectedPlan?.id);
  const repairApplyMut = useApplyRepair(selectedPlan?.id);
  const publishMut = usePublishPlan(selectedPlan?.id);
  const [repairProposal, setRepairProposal] = useState(null);
  const past = isPastMonth(state.month);

  const publishFailures = [];
  if (selectedPlan) {
    if (past) publishFailures.push('Past month cannot be modified');
    if (selectedPlan.status !== 'DRAFT') publishFailures.push(`Plan status is ${selectedPlan.status}`);
    if (selectedPlan.is_stale) publishFailures.push('Inputs changed — click Re-check first');
    if (selectedPlan.open_blocker_count > 0) {
      publishFailures.push(`${selectedPlan.open_blocker_count} must-fix issue(s) remaining`);
    }
  }
  const canPublish = selectedPlan && publishFailures.length === 0;

  const handleAcknowledge = async (issue, reason) => {
    try {
      await ackMut.mutateAsync({ issueId: issue.id, reason });
      pushToast(`Issue ${issue.code} accepted`, 'success');
    } catch (e) {
      pushToast(e.message, 'error');
    }
  };

  const handleHighlight = (items) => {
    const cells = items
      .filter((i) => i.date && i.employee_id)
      .map((i) => ({ employeeId: i.employee_id, date: i.date }));
    dispatch({ type: 'SET_HIGHLIGHT', cells });
    navigate('/roster');
  };

  const handlePublish = async () => {
    try {
      await publishMut.mutateAsync();
      pushToast('Roster published!', 'success');
    } catch (e) {
      pushToast(e.message, 'error');
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[#A5A79B]/50 bg-white p-4 shadow-sm">
        <div>
          <h1 className="text-xl font-bold text-[#590907]">
            Fix Issues & Publish — {formatMonthLabel(state.month)}
          </h1>
          <p className="text-sm text-[#2A1A19]/75">
            {past
              ? 'Past month archive (read-only). Issues below are historical.'
              : 'Fix "Must Fix" gaps using one-click suggestions or accept them with a written reason before publishing.'}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <MonthPicker
            value={state.month}
            onChange={(m) => dispatch({ type: 'SET_MONTH', month: m })}
          />
          {!past && selectedPlan && (
            <>
              {selectedPlan.is_stale && selectedPlan.status === 'DRAFT' && (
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
                  Re-check Stale Plan
                </button>
              )}
              {selectedPlan.status === 'PUBLISHED' && (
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
              {selectedPlan.status === 'DRAFT' && (
                <button
                  type="button"
                  disabled={repairPrevMut.isPending}
                  onClick={async () => {
                    try {
                      const prop = await repairPrevMut.mutateAsync({ employee_ids: [], dates: [] });
                      setRepairProposal(prop);
                    } catch (err) {
                      pushToast(err.message, 'error');
                    }
                  }}
                  className="rounded-md border border-indigo-300 bg-indigo-50 px-3 py-1.5 text-sm font-medium text-indigo-700 hover:bg-indigo-100"
                >
                  {repairPrevMut.isPending ? 'Repairing...' : 'Repair Locally'}
                </button>
              )}
              <button
                type="button"
                onClick={async () => {
                  const res = await validateMut.mutateAsync();
                  pushToast(
                    `Validated: ${res.issues_opened.length} opened, ${res.issues_closed.length} closed`,
                    'info',
                  );
                }}
                className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-50"
              >
                Re-validate
              </button>
              <button
                type="button"
                disabled={!canPublish || publishMut.isPending}
                title={canPublish ? 'Publish schedule' : publishFailures.join(' · ')}
                onClick={handlePublish}
                className="rounded-md bg-[#590907] px-3.5 py-1.5 text-sm font-semibold text-[#E8D2B5] hover:bg-[#590907]/90 disabled:bg-[#A5A79B]/40 disabled:text-[#2A1A19]/60"
              >
                Publish Schedule
              </button>
            </>
          )}
        </div>
      </div>

      {selectedPlan && publishFailures.length > 0 && (
        <div className="rounded-md border border-amber-200 bg-amber-50 px-4 py-2.5 text-xs text-amber-900 flex flex-wrap items-center gap-2">
          <Badge color="amber">Publish Blocked</Badge>
          <span>{publishFailures.join(' · ')}</span>
        </div>
      )}

      <div className="flex flex-wrap items-center gap-2 rounded-lg border border-slate-200 bg-white p-3">
        <select
          aria-label="Filter severity"
          value={filters.severity}
          onChange={(e) => setFilters({ ...filters, severity: e.target.value })}
          className="rounded border border-slate-300 px-2.5 py-1 text-xs"
        >
          <option value="">All Priorities</option>
          <option value="BLOCKER">Must Fix (Blocker)</option>
          <option value="WARNING">Warning</option>
          <option value="INFO">Info Note</option>
        </select>
        <select
          aria-label="Filter state"
          value={filters.state}
          onChange={(e) => setFilters({ ...filters, state: e.target.value })}
          className="rounded border border-slate-300 px-2.5 py-1 text-xs"
        >
          <option value="">All States</option>
          <option value="OPEN">OPEN</option>
          <option value="ACKNOWLEDGED">ACKNOWLEDGED</option>
          <option value="RESOLVED">RESOLVED</option>
        </select>
        <select
          aria-label="Filter pod"
          value={filters.pod}
          onChange={(e) => setFilters({ ...filters, pod: e.target.value })}
          className="rounded border border-slate-300 px-2.5 py-1 text-xs"
        >
          <option value="">All Pods</option>
          {pods.map((p) => (
            <option key={p.id} value={String(p.id)}>
              {p.name}
            </option>
          ))}
        </select>
        <select
          aria-label="Filter brand"
          value={filters.brand}
          onChange={(e) => setFilters({ ...filters, brand: e.target.value })}
          className="rounded border border-slate-300 px-2.5 py-1 text-xs"
        >
          <option value="">All Brands</option>
          {brands.map((b) => (
            <option key={b.id} value={String(b.id)}>
              {b.name}
            </option>
          ))}
        </select>
        <select
          aria-label="Filter process"
          value={filters.process}
          onChange={(e) => setFilters({ ...filters, process: e.target.value })}
          className="rounded border border-slate-300 px-2.5 py-1 text-xs"
        >
          <option value="">All Processes</option>
          {processes.map((p) => (
            <option key={p.id} value={String(p.id)}>
              {p.name}
            </option>
          ))}
        </select>
        <select
          aria-label="Filter level"
          value={filters.level}
          onChange={(e) => setFilters({ ...filters, level: e.target.value })}
          className="rounded border border-slate-300 px-2.5 py-1 text-xs"
        >
          <option value="">All Levels</option>
          <option value="FIXED">FIXED</option>
          <option value="REST">REST</option>
          <option value="COVERAGE">COVERAGE</option>
          <option value="SOFT">SOFT</option>
          <option value="PLAN">PLAN</option>
        </select>
      </div>

      {!selectedPlan ? (
        <div className="rounded-lg border border-slate-200 bg-white p-6 text-sm text-slate-500">
          No plan selected for {state.month}.
        </div>
      ) : isLoading ? (
        <div className="rounded-lg border border-slate-200 bg-white p-6 text-sm text-slate-500">
          Loading issues...
        </div>
      ) : (
        <IssueList
          issues={issues}
          onHighlight={handleHighlight}
          onAcknowledge={handleAcknowledge}
          renderSuggestions={(iss) =>
            selectedPlan.status === 'DRAFT' ? (
              <SuggestionList planId={selectedPlan.id} issue={iss} />
            ) : null
          }
        />
      )}

      <Modal
        open={Boolean(repairProposal)}
        title="Local Repair Preview (Bounded Region)"
        onClose={() => setRepairProposal(null)}
      >
        <DiffViewer
          proposal={repairProposal}
          applying={repairApplyMut.isPending}
          onDiscard={() => setRepairProposal(null)}
          onApply={async () => {
            try {
              const res = await repairApplyMut.mutateAsync({
                proposed_entries: repairProposal.proposed_entries,
                proposed_coverage: repairProposal.proposed_coverage,
              });
              pushToast(
                `Repair applied: closed ${res.issues_closed?.length || 0} issue(s)`,
                'success',
              );
              setRepairProposal(null);
            } catch (err) {
              pushToast(err.message, 'error');
            }
          }}
        />
      </Modal>
    </div>
  );
}
