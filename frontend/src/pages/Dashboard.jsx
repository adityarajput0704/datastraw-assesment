import React, { useEffect } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import Badge from '../components/common/Badge.jsx';
import MonthPicker from '../components/common/MonthPicker.jsx';
import { useDashboard, useGeneratePlan, useJobStatus } from '../api/planHooks.js';
import { useRosterContext } from '../state/RosterContext.jsx';
import { formatMonthLabel, isPastMonth } from '../utils/dateHelpers.js';
import { plainIssueTitle, plainSeverityLabel } from '../utils/issueLabels.js';

export default function Dashboard() {
  const navigate = useNavigate();
  const { state, dispatch, pushToast } = useRosterContext();
  const { data: dash, isLoading } = useDashboard(state.month);
  const generateMut = useGeneratePlan();
  const [jobId, setJobId] = React.useState(null);
  const { data: jobData } = useJobStatus(jobId);

  const activePlan = dash?.active_plan || null;
  const past = isPastMonth(state.month);

  useEffect(() => {
    if (activePlan && state.selectedPlanId !== activePlan.id) {
      dispatch({ type: 'SET_PLAN_ID', planId: activePlan.id });
    }
  }, [activePlan, state.selectedPlanId, dispatch]);

  useEffect(() => {
    if (!jobData) return;
    if (jobData.status === 'DONE' && jobData.plan_id) {
      pushToast(`Created schedule for ${formatMonthLabel(state.month)}!`, 'success');
      dispatch({ type: 'SET_PLAN_ID', planId: jobData.plan_id });
      setJobId(null);
      navigate('/roster');
    } else if (jobData.status === 'FAILED') {
      pushToast(jobData.error || 'Could not generate schedule', 'error');
      setJobId(null);
    }
  }, [jobData, state.month, dispatch, pushToast, navigate]);

  const handleQuickGenerate = async () => {
    try {
      const job = await generateMut.mutateAsync({ month: state.month, options: {} });
      setJobId(job.id);
      pushToast(`Building ${formatMonthLabel(state.month)} schedule...`, 'info');
    } catch (err) {
      pushToast(err.message, 'error');
    }
  };

  const readyToPublish =
    activePlan &&
    activePlan.status === 'DRAFT' &&
    !activePlan.is_stale &&
    activePlan.open_blocker_count === 0;

  return (
    <div className="space-y-6">
      {/* Page Intro & Month Selector */}
      <div className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-[#A5A79B]/50 bg-white p-5 shadow-sm">
        <div>
          <h1 className="text-2xl font-bold text-[#590907]">
            {formatMonthLabel(state.month)} Overview
          </h1>
          <p className="mt-1 text-sm text-[#2A1A19]/80">
            {past
              ? 'This is a past month. You can look at previous schedules, but past months cannot be edited.'
              : 'Plan who works each day, spot missing client coverage, fix problems, and publish the final schedule.'}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <MonthPicker
            value={state.month}
            onChange={(m) => dispatch({ type: 'SET_MONTH', month: m })}
          />
          {!past && !activePlan && (
            <button
              type="button"
              disabled={Boolean(jobId) || generateMut.isPending}
              onClick={handleQuickGenerate}
              className="rounded-lg bg-[#590907] px-4 py-2 text-sm font-semibold text-[#E8D2B5] hover:bg-[#590907]/90 disabled:opacity-50"
            >
              {jobId ? 'Building Schedule...' : `Create ${formatMonthLabel(state.month)} Schedule`}
            </button>
          )}
        </div>
      </div>

      {/* Simple 3-Step How It Works Guide */}
      <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
        <Link
          to="/leaves"
          className="rounded-xl border border-[#A5A79B]/60 bg-[#E8D2B5]/45 p-4 transition hover:bg-[#E8D2B5]/70"
        >
          <div className="text-xs font-bold uppercase tracking-wider text-[#590907]">
            Step 1 · Inputs & Leaves
          </div>
          <div className="mt-1 text-sm font-semibold text-[#2A1A19]">
            Approve time off & check team rules
          </div>
          <p className="mt-1 text-xs text-[#2A1A19]/75">
            {dash ? `${dash.pending_leaves_count} leave request(s) waiting for review.` : 'Manage employee leaves and brand rules.'}
          </p>
        </Link>

        <Link
          to="/roster"
          className="rounded-xl border border-[#A5A79B]/60 bg-[#E8D2B5]/45 p-4 transition hover:bg-[#E8D2B5]/70"
        >
          <div className="text-xs font-bold uppercase tracking-wider text-[#590907]">
            Step 2 · Monthly Schedule
          </div>
          <div className="mt-1 text-sm font-semibold text-[#2A1A19]">
            Review who works and who is off
          </div>
          <p className="mt-1 text-xs text-[#2A1A19]/75">
            Switch between whole company, team, brand, or individual views. Click any shift to adjust it.
          </p>
        </Link>

        <Link
          to="/issues"
          className="rounded-xl border border-[#A5A79B]/60 bg-[#E8D2B5]/45 p-4 transition hover:bg-[#E8D2B5]/70"
        >
          <div className="text-xs font-bold uppercase tracking-wider text-[#590907]">
            Step 3 · Fix Gaps & Publish
          </div>
          <div className="mt-1 text-sm font-semibold text-[#2A1A19]">
            Resolve problems & make it official
          </div>
          <p className="mt-1 text-xs text-[#2A1A19]/75">
            Apply one-click backup suggestions or accept gaps with a reason before publishing.
          </p>
        </Link>
      </div>

      {/* Key Metrics */}
      {dash && (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <div className="rounded-xl border border-[#A5A79B]/50 bg-white p-4 shadow-sm">
            <div className="text-xs font-semibold uppercase text-[#A5A79B]">Team & Clients</div>
            <div className="mt-1 text-2xl font-bold text-[#2A1A19]">
              {dash.staff_count} Staff
            </div>
            <div className="mt-1 text-xs text-[#2A1A19]/70">
              {dash.pod_count} pods · {dash.brand_count} brands · {dash.process_count} processes
            </div>
          </div>

          <div className="rounded-xl border border-[#A5A79B]/50 bg-white p-4 shadow-sm">
            <div className="text-xs font-semibold uppercase text-[#A5A79B]">Client Coverage</div>
            <div className="mt-1 text-2xl font-bold text-[#590907]">
              {dash.coverage_pct !== null ? `${dash.coverage_pct}%` : '—'}
            </div>
            <div className="mt-1 text-xs text-[#2A1A19]/70">
              {activePlan
                ? `${dash.covered_shifts} of ${dash.required_shifts} needed shifts covered`
                : 'No schedule created for this month yet'}
            </div>
          </div>

          <div className="rounded-xl border border-[#A5A79B]/50 bg-white p-4 shadow-sm">
            <div className="text-xs font-semibold uppercase text-[#A5A79B]">Leave Requests</div>
            <div className="mt-1 text-2xl font-bold text-[#2A1A19]">
              {dash.pending_leaves_count} Pending
            </div>
            <Link to="/leaves" className="mt-1 inline-block text-xs font-semibold text-[#590907] hover:underline">
              Review leaves →
            </Link>
          </div>

          <div className="rounded-xl border border-[#A5A79B]/50 bg-white p-4 shadow-sm">
            <div className="text-xs font-semibold uppercase text-[#A5A79B]">Schedule Status</div>
            <div className="mt-1 text-lg font-bold text-[#2A1A19]">
              {!activePlan
                ? 'Not Created'
                : activePlan.status === 'PUBLISHED'
                  ? 'Official & Published'
                  : readyToPublish
                    ? 'Ready to Publish'
                    : `${activePlan.open_blocker_count} Must-Fix Issue(s)`}
            </div>
            <div className="mt-1 text-xs text-[#2A1A19]/70">
              {activePlan
                ? `${activePlan.name} (v${activePlan.version})${activePlan.is_stale ? ' · Needs re-check' : ''}`
                : past
                  ? 'No archived roster for this past month'
                  : 'Click Create Schedule above to build a draft'}
            </div>
          </div>
        </div>
      )}

      {/* Main Status Card or Empty State */}
      {isLoading ? (
        <div className="rounded-xl border border-[#A5A79B]/50 bg-white p-6 text-sm text-[#2A1A19]/70">
          Loading dashboard summary...
        </div>
      ) : !activePlan ? (
        <div className="rounded-xl border border-dashed border-[#A5A79B] bg-white p-8 text-center">
          <h2 className="text-base font-bold text-[#590907]">
            {past
              ? `No past roster stored for ${formatMonthLabel(state.month)}`
              : `Ready to build ${formatMonthLabel(state.month)}`}
          </h2>
          <p className="mt-1 text-sm text-[#2A1A19]/75 max-w-lg mx-auto">
            {past
              ? 'Past months are read-only archives. Use the arrows above to view November 2026 (published) or move to December 2026 and future months to customize schedules.'
              : 'No draft exists for this future month yet. Click below to automatically assign shifts, weekly offs, and backups based on your current team and leave calendar.'}
          </p>
          {!past && (
            <button
              type="button"
              disabled={Boolean(jobId)}
              onClick={handleQuickGenerate}
              className="mt-4 rounded-lg bg-[#590907] px-5 py-2 text-sm font-semibold text-[#E8D2B5] hover:bg-[#590907]/90"
            >
              {jobId ? 'Generating...' : `Generate ${formatMonthLabel(state.month)} Draft`}
            </button>
          )}
        </div>
      ) : (
        <div className="rounded-xl border border-[#A5A79B]/50 bg-white p-5 shadow-sm space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#A5A79B]/30 pb-3">
            <div>
              <h2 className="text-base font-bold text-[#590907]">
                What Needs Your Attention ({formatMonthLabel(state.month)})
              </h2>
              <p className="text-xs text-[#2A1A19]/70">
                &ldquo;Must Fix&rdquo; items stop you from publishing until you assign a backup, edit a shift, or accept them with a reason.
              </p>
            </div>
            <div className="flex items-center gap-2">
              <Link
                to="/roster"
                className="rounded-md border border-[#A5A79B] px-3 py-1.5 text-xs font-semibold text-[#2A1A19] hover:bg-[#E8D2B5]/40"
              >
                Open Full Schedule
              </Link>
              <Link
                to="/issues"
                className="rounded-md bg-[#590907] px-3 py-1.5 text-xs font-semibold text-[#E8D2B5] hover:bg-[#590907]/90"
              >
                Fix All Issues →
              </Link>
            </div>
          </div>

          {dash.top_issues?.length === 0 ? (
            <div className="rounded-lg bg-[#E8D2B5]/40 p-4 text-sm font-medium text-[#590907]">
              All clear! There are no open issues in this schedule.
            </div>
          ) : (
            <div className="space-y-2">
              {dash.top_issues.map((iss) => (
                <div
                  key={iss.id}
                  className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[#A5A79B]/40 bg-[#F8F5F0] px-3.5 py-2.5 text-sm"
                >
                  <div className="flex items-center gap-2.5">
                    <Badge color={iss.severity === 'BLOCKER' ? 'red' : iss.severity === 'WARNING' ? 'amber' : 'gray'}>
                      {plainSeverityLabel(iss.severity)}
                    </Badge>
                    <span className="font-semibold text-[#2A1A19]">
                      {plainIssueTitle(iss.code)}
                    </span>
                    {iss.date && (
                      <span className="text-xs text-[#2A1A19]/60">on {iss.date}</span>
                    )}
                  </div>
                  <span className="text-xs text-[#2A1A19]/80">{iss.message}</span>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
