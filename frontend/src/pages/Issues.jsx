import React, { useEffect, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import Modal from '../components/common/Modal.jsx';
import MonthPicker from '../components/common/MonthPicker.jsx';
import DiffViewer from '../components/issues/DiffViewer.jsx';
import IssueList from '../components/issues/IssueList.jsx';
import { useBrands, usePods } from '../api/masterHooks.js';
import {
  useApplyRepair,
  useApplySuggestion,
  useGroupAcknowledgeIssue,
  useGroupedIssues,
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
  const [searchParams] = useSearchParams();
  const focusGroupId = searchParams.get('group');
  const { state, dispatch, pushToast } = useRosterContext();

  const [activeTab, setActiveTab] = useState('SCHEDULE');
  const [stateFilter, setStateFilter] = useState('OPEN');
  const [podFilter, setPodFilter] = useState('');
  const [brandFilter, setBrandFilter] = useState('');
  const [showHelp, setShowHelp] = useState(false);
  const [applyingFixId, setApplyingFixId] = useState(null);
  const [repairProposal, setRepairProposal] = useState(null);

  const { data: plans = [] } = usePlans(state.month);
  const { data: brands = [] } = useBrands();
  const { data: pods = [] } = usePods();

  const selectedPlan =
    plans.find((p) => p.id === state.selectedPlanId) || plans[0] || null;

  useEffect(() => {
    if (selectedPlan && state.selectedPlanId !== selectedPlan.id) {
      dispatch({ type: 'SET_PLAN_ID', planId: selectedPlan.id });
    }
  }, [selectedPlan, state.selectedPlanId, dispatch]);

  // If navigated with ?group=... and it is a SETUP group, switch to Setup tab automatically
  useEffect(() => {
    if (focusGroupId && (focusGroupId.includes('UNASSIGNED') || focusGroupId.includes('NO_ASSIGNED_STAFF') || focusGroupId.includes('INSUFFICIENT_ASSIGNMENTS'))) {
      setActiveTab('SETUP');
    }
  }, [focusGroupId]);

  const past = isPastMonth(state.month);
  const monthLabel = formatMonthLabel(state.month);
  const isOpsManager = state.role === 'OPS_MANAGER' || state.role === 'MANAGER';
  const effectivePodFilter = state.role === 'POD_LEAD' && state.podId ? String(state.podId) : podFilter;

  const { data: groupedData, isLoading } = useGroupedIssues(selectedPlan?.id, {
    state: stateFilter,
    pod: effectivePodFilter,
    brand: brandFilter,
  });

  const groupAckMut = useGroupAcknowledgeIssue(selectedPlan?.id);
  const applySugMut = useApplySuggestion(selectedPlan?.id);
  const validateMut = useValidatePlan(selectedPlan?.id);
  const recheckMut = useRecheckPlan(selectedPlan?.id);
  const reviseMut = useRevisePlan(selectedPlan?.id);
  const repairPrevMut = useRepairPreview(selectedPlan?.id);
  const repairApplyMut = useApplyRepair(selectedPlan?.id);
  const publishMut = usePublishPlan(selectedPlan?.id);

  const allGroups = groupedData?.groups || [];
  const setupGroups = allGroups.filter((g) => g.kind === 'SETUP');
  const scheduleGroups = allGroups.filter((g) => g.kind === 'SCHEDULE');
  const visibleGroups = activeTab === 'SETUP' ? setupGroups : scheduleGroups;

  const openBlockerGroupCount = allGroups.filter(
    (g) => g.state === 'OPEN' && g.severity === 'BLOCKER',
  ).length;

  const publishFailures = [];
  if (selectedPlan) {
    if (past) publishFailures.push('Past months cannot be changed');
    if (selectedPlan.status === 'PUBLISHED') publishFailures.push('Already published');
    if (selectedPlan.is_stale) {
      publishFailures.push('Team or leave data changed — click Check again first');
    }
    if (selectedPlan.open_blocker_count > 0) {
      const cnt = stateFilter === 'OPEN' && openBlockerGroupCount > 0 ? openBlockerGroupCount : selectedPlan.open_blocker_count;
      publishFailures.push(`${cnt} problem${cnt === 1 ? ' is' : 's are'} not fixed`);
    }
  }
  const canPublish = selectedPlan && selectedPlan.status === 'DRAFT' && publishFailures.length === 0;

  const handleApplyFix = async (fix, group) => {
    const key = `${fix.issue_id}:${fix.id}`;
    setApplyingFixId(key);
    try {
      const res = await applySugMut.mutateAsync({
        issue_id: fix.issue_id,
        suggestion_id: fix.id,
      });
      const closedCount = res.issues_closed?.length || 1;
      pushToast(
        `Applied "${fix.label}" — ${closedCount} problem day${closedCount === 1 ? '' : 's'} closed`,
        'success',
      );
    } catch (err) {
      pushToast(err.message || `Could not apply fix for ${group.title}`, 'error');
    } finally {
      setApplyingFixId(null);
    }
  };

  const handleAcknowledgeGroup = async (group, reason) => {
    try {
      const res = await groupAckMut.mutateAsync({
        issueIds: group.issue_ids,
        reason,
      });
      pushToast(
        `Left as is (${res.acknowledged_count} day${res.acknowledged_count === 1 ? '' : 's'} noted)`,
        'info',
      );
    } catch (err) {
      pushToast(err.message, 'error');
    }
  };

  const handleHighlight = (group) => {
    const cells = (group.highlight_cells || []).map((c) => ({
      employeeId: c.employee_id,
      date: c.date,
    }));
    dispatch({ type: 'SET_HIGHLIGHT', cells });
    navigate('/roster');
  };

  const handleCheckAgain = async () => {
    if (!selectedPlan) return;
    try {
      const res = selectedPlan.is_stale
        ? await recheckMut.mutateAsync()
        : await validateMut.mutateAsync();
      pushToast(
        `Checked schedule: ${res.issues_opened?.length || 0} new problem(s), ${res.issues_closed?.length || 0} closed`,
        'info',
      );
    } catch (err) {
      pushToast(err.message, 'error');
    }
  };

  const handlePublish = async () => {
    try {
      await publishMut.mutateAsync();
      pushToast(`${monthLabel} schedule is now published!`, 'success');
    } catch (e) {
      pushToast(e.message, 'error');
    }
  };

  const blockedBannerCount =
    openBlockerGroupCount > 0 ? openBlockerGroupCount : selectedPlan?.open_blocker_count || 0;

  return (
    <div className="space-y-4">
      {/* Header + 3 questions */}
      <div className="rounded-xl border border-[#A5A79B]/50 bg-white p-5 shadow-sm space-y-3">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="space-y-1">
            <div className="flex items-center gap-2">
              <h1 className="text-xl font-bold text-[#590907]">
                Problems — {monthLabel}
              </h1>
              <button
                type="button"
                aria-label="Help for Problems page"
                onClick={() => setShowHelp((v) => !v)}
                className="flex h-6 w-6 items-center justify-center rounded-full border border-[#A5A79B] text-xs font-bold text-[#590907] hover:bg-[#E8D2B5]/50"
              >
                ?
              </button>
            </div>
            <p className="text-sm text-[#2A1A19]/80">
              {past
                ? `Past archive for ${monthLabel} (read-only).`
                : 'Fix any uncovered client days or team setup gaps below before publishing the schedule.'}
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <MonthPicker
              value={state.month}
              onChange={(m) => dispatch({ type: 'SET_MONTH', month: m })}
            />
            {!past && selectedPlan && (
              <>
                {selectedPlan.status === 'PUBLISHED' && (
                  <button
                    type="button"
                    disabled={!isOpsManager}
                    title={
                      isOpsManager
                        ? 'Start a new editable draft'
                        : 'Only the Operations Manager can start a revised draft.'
                    }
                    onClick={async () => {
                      const draft = await reviseMut.mutateAsync();
                      dispatch({ type: 'SET_PLAN_ID', planId: draft.id });
                      pushToast(`Started new draft (version ${draft.version})`, 'success');
                    }}
                    className="rounded-md bg-[#E8D2B5] border border-[#590907]/40 px-3 py-1.5 text-xs font-semibold text-[#590907] hover:bg-[#E8D2B5]/80 disabled:opacity-50 disabled:cursor-not-allowed"
                  >
                    Start revised draft
                  </button>
                )}
                {selectedPlan.status === 'DRAFT' && (
                  <button
                    type="button"
                    disabled={repairPrevMut.isPending}
                    title="Re-plans only the people and days around a change. Nothing is saved until you confirm."
                    onClick={async () => {
                      try {
                        const prop = await repairPrevMut.mutateAsync({ employee_ids: [], dates: [] });
                        setRepairProposal(prop);
                      } catch (err) {
                        pushToast(err.message, 'error');
                      }
                    }}
                    className="rounded-md border border-[#A5A79B] bg-white px-3 py-1.5 text-xs font-semibold text-[#2A1A19] hover:bg-[#E8D2B5]/40 disabled:opacity-50"
                  >
                    {repairPrevMut.isPending ? 'Checking nearby shifts...' : 'Auto-fix nearby shifts'}
                  </button>
                )}
                <button
                  type="button"
                  disabled={recheckMut.isPending || validateMut.isPending}
                  onClick={handleCheckAgain}
                  className="rounded-md border border-[#A5A79B] bg-white px-3 py-1.5 text-xs font-semibold text-[#2A1A19] hover:bg-[#E8D2B5]/40"
                >
                  Check again
                </button>
                <button
                  type="button"
                  disabled={!isOpsManager || !canPublish || publishMut.isPending}
                  title={
                    !isOpsManager
                      ? 'Only the Operations Manager can publish.'
                      : canPublish
                        ? 'Make this the official schedule'
                        : publishFailures.join(' · ')
                  }
                  onClick={handlePublish}
                  className="rounded-md bg-[#590907] px-4 py-1.5 text-xs font-semibold text-[#E8D2B5] hover:bg-[#590907]/90 disabled:bg-[#A5A79B]/40 disabled:text-[#2A1A19]/60"
                >
                  {publishMut.isPending ? 'Publishing...' : 'Publish'}
                </button>
              </>
            )}
          </div>
        </div>

        {showHelp && (
          <div className="rounded-lg border border-[#A5A79B]/50 bg-[#F8F5F0] p-3 text-xs text-[#2A1A19]">
            Setup problems mean someone needs to be assigned in Team & Rules. Schedule problems mean a working shift or weekly off left a client uncovered — click Apply this fix or Leave as is with a short reason.
          </div>
        )}

        <div className="grid grid-cols-1 gap-2 border-t border-[#A5A79B]/30 pt-3 text-xs text-[#2A1A19]/80 md:grid-cols-3">
          <div>
            <span className="font-semibold text-[#590907]">What you are looking at: </span>
            Grouped setup and schedule problems for {monthLabel}.
          </div>
          <div>
            <span className="font-semibold text-[#590907]">Is anything wrong? </span>
            {!selectedPlan
              ? 'No draft exists yet for this month.'
              : selectedPlan.open_blocker_count > 0
                ? `${blockedBannerCount} problem${blockedBannerCount === 1 ? '' : 's'} still block publishing.`
                : 'No blocking problems remain.'}
          </div>
          <div>
            <span className="font-semibold text-[#590907]">What to do next: </span>
            {!selectedPlan
              ? 'Go to Home to build a draft first.'
              : canPublish
                ? 'Click Publish to make this the official schedule.'
                : 'Fix Setup problems in Team & Rules, and apply fixes or give reasons below.'}
          </div>
        </div>
      </div>

      {/* Plain-word Publishing status & explanation */}
      {selectedPlan && (
        <div
          role="status"
          className={`rounded-xl border px-4 py-3 text-xs flex flex-wrap items-center justify-between gap-2 ${
            selectedPlan.status === 'PUBLISHED' || canPublish
              ? 'border-emerald-300 bg-emerald-50 text-emerald-950'
              : 'border-amber-300 bg-amber-50 text-amber-950'
          }`}
        >
          <div className="font-semibold">
            {selectedPlan.status === 'PUBLISHED'
              ? `${monthLabel} schedule (version ${selectedPlan.version}) is published and official.`
              : selectedPlan.is_stale
                ? 'Cannot publish yet — team or leave rules changed. Click Check again.'
                : selectedPlan.open_blocker_count > 0
                  ? `Publishing is blocked because ${blockedBannerCount} problem${blockedBannerCount === 1 ? ' is' : 's are'} not fixed.`
                  : 'Ready to publish! All blocking problems have been fixed or explained.'}
          </div>
          <div className="text-[#2A1A19]/75">
            Publishing makes this the official schedule. Problems you left as is will be shown as accepted risks.
          </div>
        </div>
      )}

      {/* Setup vs Schedule Tabs + Simple Filter Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[#A5A79B]/50 bg-white p-3 shadow-sm">
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => setActiveTab('SETUP')}
            className={`rounded-lg px-3.5 py-1.5 text-xs font-semibold transition ${
              activeTab === 'SETUP'
                ? 'bg-[#590907] text-[#E8D2B5]'
                : 'bg-[#F8F5F0] text-[#2A1A19] hover:bg-[#E8D2B5]/50'
            }`}
          >
            {`Setup problems (${groupedData?.setup_count ?? setupGroups.length})`}
          </button>
          <button
            type="button"
            onClick={() => setActiveTab('SCHEDULE')}
            className={`rounded-lg px-3.5 py-1.5 text-xs font-semibold transition ${
              activeTab === 'SCHEDULE'
                ? 'bg-[#590907] text-[#E8D2B5]'
                : 'bg-[#F8F5F0] text-[#2A1A19] hover:bg-[#E8D2B5]/50'
            }`}
          >
            {`Schedule problems (${groupedData?.schedule_count ?? scheduleGroups.length})`}
          </button>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <label className="flex items-center gap-1.5 text-xs font-medium text-[#2A1A19]">
            <span>Show:</span>
            <select
              aria-label="Show status filter"
              value={stateFilter}
              onChange={(e) => setStateFilter(e.target.value)}
              className="rounded border border-[#A5A79B] bg-white px-2.5 py-1 text-xs"
            >
              <option value="OPEN">Not fixed yet</option>
              <option value="RESOLVED">Fixed</option>
              <option value="ACKNOWLEDGED">Left as is</option>
              <option value="">All</option>
            </select>
          </label>

          <select
            aria-label="Filter team"
            value={podFilter}
            onChange={(e) => setPodFilter(e.target.value)}
            className="rounded border border-[#A5A79B] bg-white px-2.5 py-1 text-xs"
          >
            <option value="">All Teams</option>
            {pods.map((p) => (
              <option key={p.id} value={String(p.id)}>
                {p.name}
              </option>
            ))}
          </select>

          <select
            aria-label="Filter client"
            value={brandFilter}
            onChange={(e) => setBrandFilter(e.target.value)}
            className="rounded border border-[#A5A79B] bg-white px-2.5 py-1 text-xs"
          >
            <option value="">All Clients</option>
            {brands.map((b) => (
              <option key={b.id} value={String(b.id)}>
                {b.name}
              </option>
            ))}
          </select>
        </div>
      </div>

      {/* Grouped Problem Cards */}
      {!selectedPlan ? (
        <div className="rounded-xl border border-[#A5A79B]/50 bg-white p-8 text-center text-sm text-[#2A1A19]/75">
          {`No draft exists for ${monthLabel} yet. Go to Home to build a draft first.`}
        </div>
      ) : isLoading ? (
        <div className="rounded-xl border border-[#A5A79B]/50 bg-white p-8 text-center text-sm text-[#2A1A19]/75">
          Checking problems for {monthLabel}...
        </div>
      ) : (
        <IssueList
          groups={visibleGroups}
          onHighlight={handleHighlight}
          onApplyFix={handleApplyFix}
          onAcknowledgeGroup={handleAcknowledgeGroup}
          applyingFixId={applyingFixId}
          readOnly={past || selectedPlan.status !== 'DRAFT'}
          canAcceptRisk={isOpsManager}
          canManageSetup={isOpsManager}
          focusGroupId={focusGroupId}
          emptyMessage={
            stateFilter === 'OPEN'
              ? activeTab === 'SETUP'
                ? 'No setup problems! Every client work type has staff assigned.'
                : 'No schedule problems! Every day is covered.'
              : 'No problems match this filter.'
          }
        />
      )}

      <Modal
        open={Boolean(repairProposal)}
        title="Auto-fix nearby shifts"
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
                `Applied changes: ${res.issues_closed?.length || 0} problem(s) fixed`,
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
