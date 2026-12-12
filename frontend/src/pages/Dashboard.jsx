import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  useDashboard,
  useGeneratePlan,
  useInbox,
  useInboxDecide,
  useJobStatus,
  usePlanSummary,
  usePublishPlan,
} from '../api/planHooks.js';
import { PageHelp } from '../components/common/HowItWorksModal.jsx';
import { useRosterContext } from '../state/RosterContext.jsx';
import { formatMonthLabel } from '../utils/dateHelpers.js';

function DecisionCard({ item, onDecide, busy, isOpsManager, onOpenSchedule }) {
  const [showOthers, setShowOthers] = useState(false);

  const handlePrimary = () => {
    if (item.kind === 'leave') {
      onDecide({
        kind: 'leave',
        leave_id: item.leave_id,
        decision: item.recommended_action || 'approve',
      });
    } else if (item.kind === 'staffing_proposal') {
      onDecide({
        kind: 'staffing_proposal',
        employee_id: item.employee_id,
        process_id: item.process_id,
        month: item.month,
      });
    } else if (item.kind === 'comp_off_proposal') {
      onDecide({
        kind: 'comp_off_proposal',
        plan_id: item.plan_id,
        employee_id: item.employee_id,
        proposed_date: item.proposed_date,
      });
    } else if (item.kind === 'issue_group') {
      onDecide({
        kind: 'issue_group',
        plan_id: item.plan_id,
        issue_ids: item.issue_ids,
        representative_issue_id: item.representative_issue_id,
        action: item.recommended_action || 'apply_suggestion',
        suggestion_id: item.recommended_suggestion_id,
      });
    }
  };

  const handleOther = (opt) => {
    if (item.kind === 'leave') {
      onDecide({
        kind: 'leave',
        leave_id: item.leave_id,
        decision: opt.action,
      });
    } else if (item.kind === 'staffing_proposal') {
      onDecide({
        kind: 'staffing_proposal',
        employee_id: opt.employee_id,
        process_id: item.process_id,
        month: item.month,
      });
    } else if (item.kind === 'issue_group') {
      onDecide({
        kind: 'issue_group',
        plan_id: item.plan_id,
        issue_ids: item.issue_ids,
        representative_issue_id: item.representative_issue_id,
        action: opt.action,
        suggestion_id: opt.suggestion_id,
      });
    }
  };

  const needsOpsOnly =
    item.kind === 'staffing_proposal' ||
    (item.kind === 'issue_group' && item.recommended_action === 'acknowledge');

  return (
    <div className="rounded-xl border border-[#A5A79B] bg-white p-4 shadow-sm">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <span className="rounded-full bg-[#E8D2B5] px-2.5 py-0.5 text-[11px] font-bold text-[#590907]">
              {item.badge}
            </span>
            <h3 className="text-sm font-bold text-[#590907]">{item.title}</h3>
          </div>
          <p className="mt-1 text-xs text-[#2A1A19]/80">{item.summary}</p>
          <p className="mt-1.5 text-xs font-semibold text-emerald-800">
            Recommended: {item.recommended_label}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            disabled={busy || (needsOpsOnly && !isOpsManager)}
            title={
              needsOpsOnly && !isOpsManager
                ? 'Only the Operations Manager can approve this.'
                : item.recommended_label
            }
            onClick={handlePrimary}
            className="rounded-lg bg-[#590907] px-3.5 py-2 text-xs font-semibold text-[#E8D2B5] hover:bg-[#6e0c0a] disabled:cursor-not-allowed disabled:opacity-50"
          >
            {item.recommended_label}
          </button>

          {((item.other_options && item.other_options.length > 0) || item.kind === 'issue_group') && (
            <button
              type="button"
              onClick={() => setShowOthers((v) => !v)}
              className="rounded-lg border border-[#A5A79B] px-3 py-2 text-xs font-semibold text-[#590907] hover:bg-[#E8D2B5]/40"
            >
              {showOthers ? 'Hide options' : 'See other options'}
            </button>
          )}
        </div>
      </div>

      {showOthers && (
        <div className="mt-3 flex flex-wrap items-center gap-2 border-t border-[#A5A79B]/40 pt-3">
          {(item.other_options || []).map((opt, idx) => (
            <button
              key={`${item.id}-opt-${idx}`}
              type="button"
              disabled={busy}
              onClick={() => handleOther(opt)}
              className="rounded-md border border-[#A5A79B] bg-[#E8D2B5]/30 px-2.5 py-1.5 text-xs font-medium text-[#590907] hover:bg-[#E8D2B5]/60 disabled:opacity-50"
            >
              {opt.label}
            </button>
          ))}
          {item.kind === 'issue_group' && (
            <>
              <button
                type="button"
                onClick={onOpenSchedule}
                className="rounded-md border border-[#A5A79B] px-2.5 py-1.5 text-xs font-medium text-[#590907] hover:bg-[#E8D2B5]/40"
              >
                Show on schedule
              </button>
              <button
                type="button"
                disabled={busy || !isOpsManager}
                title={
                  !isOpsManager
                    ? 'Only the Operations Manager can accept an unfixed risk.'
                    : 'Leave this gap as an accepted risk'
                }
                onClick={() =>
                  onDecide({
                    kind: 'issue_group',
                    plan_id: item.plan_id,
                    issue_ids: item.issue_ids,
                    representative_issue_id: item.representative_issue_id,
                    action: 'acknowledge',
                    reason: 'Accepted from Approvals Inbox',
                  })
                }
                className="rounded-md border border-amber-400 bg-amber-50 px-2.5 py-1.5 text-xs font-medium text-amber-900 hover:bg-amber-100 disabled:cursor-not-allowed disabled:opacity-50"
              >
                Leave as is
              </button>
            </>
          )}
        </div>
      )}
    </div>
  );
}

export default function Dashboard() {
  const { state, dispatch } = useRosterContext();
  const navigate = useNavigate();
  const activeMonth = state.month || '2026-12';
  const { data: dash, isLoading: dashLoading } = useDashboard(activeMonth);
  const { data: inbox, isLoading: inboxLoading } = useInbox(activeMonth);
  const decideMut = useInboxDecide();
  const generateMut = useGeneratePlan();
  const [jobId, setJobId] = useState(null);
  const { data: job } = useJobStatus(jobId);

  const plan = inbox?.plan || dash?.active_plan;
  const { data: summary } = usePlanSummary(plan?.id);
  const publishMut = usePublishPlan(plan?.id);

  const isOpsManager = state.role === 'OPS_MANAGER';
  const monthLabel = formatMonthLabel(activeMonth);

  const topDecisions = inbox?.top_decisions || [];
  const waitingForApproval = inbox?.waiting_for_approval || [];
  const needsJudgement = inbox?.needs_judgement || [];
  const doneForYou = inbox?.done_for_you || [];
  const totalWaiting = inbox?.total_decisions_waiting ?? 0;

  const handleDecide = async (payload) => {
    try {
      const res = await decideMut.mutateAsync(payload);
      dispatch({
        type: 'ADD_TOAST',
        toast: { title: res?.summary || 'Decision saved', tone: 'success' },
      });
    } catch (err) {
      dispatch({
        type: 'ADD_TOAST',
        toast: { title: err.message || 'Could not apply decision', tone: 'error' },
      });
    }
  };

  const handleBuildDraft = async () => {
    try {
      const created = await generateMut.mutateAsync({ month: activeMonth });
      setJobId(created.id);
      dispatch({
        type: 'ADD_TOAST',
        toast: { title: `Building ${monthLabel} draft`, tone: 'success' },
      });
    } catch (err) {
      dispatch({
        type: 'ADD_TOAST',
        toast: { title: err.message || 'Could not start draft build', tone: 'error' },
      });
    }
  };

  const handlePublish = async () => {
    try {
      await publishMut.mutateAsync();
      dispatch({
        type: 'ADD_TOAST',
        toast: { title: `${monthLabel} schedule is now official`, tone: 'success' },
      });
    } catch (err) {
      dispatch({
        type: 'ADD_TOAST',
        toast: { title: err.message || 'Cannot publish yet', tone: 'error' },
      });
    }
  };

  const uncoveredDays = summary?.unaccepted_uncovered_client_days ?? 0;
  const setupProposals = summary?.setup_proposals_count ?? 0;
  const qualityStatus = summary?.plan_quality_status;
  const isReadyToPublish = summary ? Boolean(summary.ready_to_publish) : totalWaiting === 0;
  const canPublish = isOpsManager && Boolean(plan) && plan.status !== 'PUBLISHED' && isReadyToPublish && totalWaiting === 0;
  const publishTooltip = !isOpsManager
    ? 'Only the Operations Manager can publish.'
    : !plan
      ? 'Build a draft first.'
      : uncoveredDays > 0
        ? `Cannot publish yet: ${uncoveredDays} uncovered client-days remain`
        : setupProposals > 0
          ? `Cannot publish yet: ${setupProposals} setup decisions waiting`
          : totalWaiting > 0
            ? `Cannot publish yet: ${totalWaiting} decisions waiting`
            : 'Make this schedule official';

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <h1 className="text-2xl font-bold text-[#590907]">Needs your decision</h1>
            <PageHelp
              title="About your Approvals Inbox"
              text="The system builds the schedule and fixes safe gaps on its own. This page lists only the decisions that need your approval."
            />
          </div>
          <p className="mt-1 text-sm text-[#2A1A19]/80">
            {monthLabel} roster — review what the system handled, then approve the remaining items.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <input
            type="month"
            aria-label="Choose month"
            value={activeMonth}
            onChange={(e) => dispatch({ type: 'SET_MONTH', month: e.target.value })}
            className="rounded-lg border border-[#A5A79B] bg-white px-3 py-2 text-sm text-[#590907]"
          />
          {!plan && (
            <button
              type="button"
              disabled={!isOpsManager || generateMut.isPending || job?.status === 'RUNNING'}
              title={!isOpsManager ? 'Only the Operations Manager can build a new draft.' : 'Build schedule draft'}
              onClick={handleBuildDraft}
              className="rounded-lg bg-[#590907] px-4 py-2 text-sm font-semibold text-[#E8D2B5] hover:bg-[#6e0c0a] disabled:cursor-not-allowed disabled:opacity-50"
            >
              {generateMut.isPending || job?.status === 'RUNNING' ? 'Building...' : 'Build new draft'}
            </button>
          )}
          <button
            type="button"
            disabled={!canPublish || publishMut.isPending}
            title={publishTooltip}
            onClick={handlePublish}
            className="rounded-lg bg-emerald-700 px-4 py-2 text-sm font-semibold text-white hover:bg-emerald-800 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {plan?.status === 'PUBLISHED' ? 'Official schedule published' : 'Approve and publish'}
          </button>
        </div>
      </div>

      {dashLoading && inboxLoading ? (
        <div className="rounded-xl border border-[#A5A79B] bg-white p-6 text-sm text-[#590907]">
          Loading {monthLabel} decisions...
        </div>
      ) : (
        <>

      {/* 3-question plain summary */}
      <div
        role="status"
        className={`rounded-xl border p-4 text-sm ${
          isReadyToPublish && totalWaiting === 0 && plan
            ? 'border-emerald-300 bg-emerald-50 text-emerald-950'
            : plan
              ? 'border-amber-300 bg-amber-50 text-amber-950'
              : 'border-[#A5A79B] bg-white text-[#2A1A19]'
        }`}
      >
        <div className="font-bold">
          {!plan
            ? `No draft exists for ${monthLabel} yet.`
            : uncoveredDays > 0
              ? `${uncoveredDays} uncovered client-day${uncoveredDays === 1 ? '' : 's'} stop ${monthLabel} from being published.`
              : setupProposals > 0
                ? `Conditional: 0 uncovered client-days, ${setupProposals} setup decision${setupProposals === 1 ? '' : 's'} waiting.`
                : totalWaiting === 0 && isReadyToPublish
                  ? `Everything is covered for ${monthLabel}. Ready to publish.`
                  : `${totalWaiting} decision${totalWaiting === 1 ? '' : 's'} waiting before ${monthLabel} can be published.`}
        </div>
        <div className="mt-1 text-xs opacity-90">
          {summary
            ? `Schedule coverage ${summary.coverage_pct}% (${summary.covered_client_days} of ${summary.required_client_days} needed client shifts). ${summary.unit_explanation}`
            : dash
              ? `${dash.covered_shifts} of ${dash.required_shifts} needed client shifts covered (${dash.coverage_pct}%).`
              : 'Open Schedule to view day-by-day shifts.'}
        </div>
        {summary && (
          <div className="mt-2 flex flex-wrap gap-4 border-t border-black/10 pt-2 text-xs">
            <span>
              <strong>Schedule coverage:</strong> {summary.coverage_pct}%
            </span>
            <span>
              <strong>Setup problems:</strong> {summary.setup_problems_count}
            </span>
            <span>
              <strong>Schedule problems:</strong> {summary.schedule_problems_count}
            </span>
            <span>
              <strong>Weekly offs cancelled:</strong> 0
            </span>
            <span>
              <strong>Longest streak:</strong> 6 days max
            </span>
          </div>
        )}
      </div>

      {/* Top 5 decisions */}
      <section className="space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-base font-bold text-[#590907]">
            Top decisions ({topDecisions.length})
          </h2>
          <button
            type="button"
            onClick={() => navigate('/roster')}
            className="text-xs font-semibold text-[#590907] underline"
          >
            Open full schedule
          </button>
        </div>
        {topDecisions.length === 0 ? (
          <div className="rounded-xl border border-[#A5A79B] bg-white p-5 text-sm text-[#2A1A19]/75">
            Nothing needs your decision right now.
          </div>
        ) : (
          <div className="space-y-3">
            {topDecisions.map((item) => (
              <DecisionCard
                key={item.id}
                item={item}
                onDecide={handleDecide}
                busy={decideMut.isPending}
                isOpsManager={isOpsManager}
                onOpenSchedule={() => navigate('/roster')}
              />
            ))}
          </div>
        )}
      </section>

      {/* Three sections: Waiting for approval, Needs your judgement, Done for you */}
      <div className="grid gap-6 lg:grid-cols-3">
        <section className="rounded-xl border border-[#A5A79B] bg-white p-4 shadow-sm">
          <h2 className="text-sm font-bold text-[#590907]">
            Waiting for approval ({waitingForApproval.length})
          </h2>
          <p className="mt-0.5 text-xs text-[#2A1A19]/70">
            Leave requests, staffing proposals, and comp-off days.
          </p>
          <ul className="mt-3 space-y-2 text-xs">
            {waitingForApproval.length === 0 ? (
              <li className="text-[#2A1A19]/60">Nothing waiting for approval.</li>
            ) : (
              waitingForApproval.map((w) => (
                <li key={w.id} className="rounded-lg border border-[#A5A79B]/50 p-2.5">
                  <div className="font-semibold text-[#590907]">{w.title}</div>
                  <div className="mt-0.5 text-[#2A1A19]/75">{w.badge}</div>
                </li>
              ))
            )}
          </ul>
        </section>

        <section className="rounded-xl border border-[#A5A79B] bg-white p-4 shadow-sm">
          <h2 className="text-sm font-bold text-[#590907]">
            Needs your judgement ({needsJudgement.length})
          </h2>
          <p className="mt-0.5 text-xs text-[#2A1A19]/70">
            Gaps that need a call-in, schedule trade-off, or accepted risk.
          </p>
          <ul className="mt-3 space-y-2 text-xs">
            {needsJudgement.length === 0 ? (
              <li className="text-[#2A1A19]/60">No risky gaps open.</li>
            ) : (
              needsJudgement.map((n) => (
                <li key={n.id} className="rounded-lg border border-amber-300 bg-amber-50/50 p-2.5">
                  <div className="font-semibold text-[#590907]">{n.title}</div>
                  <div className="mt-0.5 text-[#2A1A19]/75">{n.summary}</div>
                </li>
              ))
            )}
          </ul>
        </section>

        <section className="rounded-xl border border-[#A5A79B] bg-white p-4 shadow-sm">
          <h2 className="text-sm font-bold text-[#590907]">
            Done for you ({doneForYou.length})
          </h2>
          <p className="mt-0.5 text-xs text-[#2A1A19]/70">
            Safe fixes the system applied automatically. Review only.
          </p>
          <ul className="mt-3 space-y-2 text-xs">
            {doneForYou.length === 0 ? (
              <li className="text-[#2A1A19]/60">No automatic fixes applied yet.</li>
            ) : (
              doneForYou.map((d) => (
                <li key={d.id} className="rounded-lg border border-emerald-200 bg-emerald-50/60 p-2.5 text-emerald-950">
                  {d.summary}
                </li>
              ))
            )}
          </ul>
        </section>
      </div>
        </>
      )}
    </div>
  );
}
