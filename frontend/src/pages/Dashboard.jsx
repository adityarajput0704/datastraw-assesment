import React, { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import MonthPicker from '../components/common/MonthPicker.jsx';
import { useDashboard, useGeneratePlan, useJobStatus } from '../api/planHooks.js';
import { useRosterContext } from '../state/RosterContext.jsx';
import { formatMonthLabel, isPastMonth } from '../utils/dateHelpers.js';

export default function Dashboard() {
  const navigate = useNavigate();
  const { state, dispatch, pushToast } = useRosterContext();
  const { data: dash, isLoading } = useDashboard(state.month);
  const generateMut = useGeneratePlan();
  const [jobId, setJobId] = useState(null);
  const { data: jobData } = useJobStatus(jobId);
  const [showHelp, setShowHelp] = useState(false);

  const activePlan = dash?.active_plan || null;
  const past = isPastMonth(state.month);
  const monthLabel = formatMonthLabel(state.month);

  useEffect(() => {
    if (activePlan && state.selectedPlanId !== activePlan.id) {
      dispatch({ type: 'SET_PLAN_ID', planId: activePlan.id });
    }
  }, [activePlan, state.selectedPlanId, dispatch]);

  useEffect(() => {
    if (!jobData) return;
    if (jobData.status === 'DONE' && jobData.plan_id) {
      pushToast(`Created ${monthLabel} draft!`, 'success');
      dispatch({ type: 'SET_PLAN_ID', planId: jobData.plan_id });
      setJobId(null);
      navigate('/roster');
    } else if (jobData.status === 'FAILED') {
      pushToast(jobData.error || 'Could not build draft', 'error');
      setJobId(null);
    }
  }, [jobData, monthLabel, dispatch, pushToast, navigate]);

  const handleQuickGenerate = async () => {
    try {
      const job = await generateMut.mutateAsync({ month: state.month, options: {} });
      setJobId(job.id);
      pushToast(`Building ${monthLabel} draft...`, 'info');
    } catch (err) {
      pushToast(err.message, 'error');
    }
  };

  const setupCount = dash?.setup_problems_count ?? 0;
  const scheduleCount = dash?.schedule_problems_count ?? 0;
  const totalProblemGroups = setupCount + scheduleCount;
  const problemCount =
    activePlan && activePlan.open_blocker_count === 0 ? 0 : totalProblemGroups;
  const pendingLeaves = dash?.pending_leaves_count ?? 0;

  const readyToPublish =
    activePlan &&
    activePlan.status === 'DRAFT' &&
    !activePlan.is_stale &&
    activePlan.open_blocker_count === 0;

  // Status banner styling & copy in plain English
  let bannerTone = 'border-[#A5A79B]/50 bg-[#F8F5F0] text-[#2A1A19]';
  let bannerMessage = past
    ? `No saved schedule was found for ${monthLabel}. Past months are read-only.`
    : 'No draft exists yet. Click Build draft below to create the schedule.';
  let wrongLine = past
    ? 'Past months are archived and cannot be changed.'
    : 'No schedule draft has been built for this month yet.';
  let nextLine = past
    ? 'Switch the month above to December 2026 or later to work on active rosters.'
    : 'Check leaves first, then click Build draft in Step 2.';

  if (activePlan) {
    if (activePlan.status === 'PUBLISHED') {
      bannerTone = 'border-emerald-300 bg-emerald-50 text-emerald-950';
      bannerMessage = `${monthLabel} schedule is published and official (version ${activePlan.version}).`;
      wrongLine = 'Nothing is wrong — this schedule is published and ready for the team.';
      nextLine = 'Open the schedule to view shifts, or make a new draft revision if things change.';
    } else if (activePlan.is_stale) {
      bannerTone = 'border-amber-300 bg-amber-50 text-amber-950';
      bannerMessage =
        'Team, rules, or leaves changed after this draft was built. Click Check again on Problems before publishing.';
      wrongLine = 'The draft needs a fresh check because team or leave records changed.';
      nextLine = 'Open Problems and click Check again.';
    } else if (readyToPublish) {
      bannerTone = 'border-emerald-300 bg-emerald-50 text-emerald-950';
      bannerMessage = `${monthLabel} draft ready (version ${activePlan.version}). All publishing problems are solved — you can publish now.`;
      wrongLine = 'No blocking problems remain.';
      nextLine = 'Open Problems and click Publish to make this the official schedule.';
    } else {
      bannerTone = 'border-amber-300 bg-amber-50 text-amber-950';
      bannerMessage = `Draft ready. ${problemCount} problem${problemCount === 1 ? '' : 's'} stop you from publishing. Fix them, then publish.`;
      wrongLine = `${problemCount} problem${problemCount === 1 ? '' : 's'} currently block publishing${pendingLeaves > 0 ? ` and ${pendingLeaves} leave request${pendingLeaves === 1 ? '' : 's'} are waiting` : ''}.`;
      nextLine = 'Click Fix problems below to review and apply one-click fixes.';
    }
  }

  const step1Done = pendingLeaves === 0 && setupCount === 0;
  const step2Done = Boolean(activePlan);
  const step3Done = activePlan?.status === 'PUBLISHED' || Boolean(readyToPublish);

  const problemGroups = (dash?.problem_groups || []).slice(0, 5);

  return (
    <div className="space-y-6">
      {/* Top header answering: What am I looking at? Is anything wrong? What should I do next? */}
      <div className="rounded-xl border border-[#A5A79B]/50 bg-white p-5 shadow-sm">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="space-y-1">
            <div className="flex items-center gap-2">
              <h1 className="text-2xl font-bold text-[#590907]">
                {monthLabel} roster
              </h1>
              <button
                type="button"
                aria-label="Help for Home page"
                onClick={() => setShowHelp((v) => !v)}
                className="flex h-6 w-6 items-center justify-center rounded-full border border-[#A5A79B] text-xs font-bold text-[#590907] hover:bg-[#E8D2B5]/50"
              >
                ?
              </button>
            </div>
            <p className="text-sm text-[#2A1A19]/85">
              {past
                ? `Past schedule archive for ${monthLabel}. You can look at shifts, but past months cannot be changed.`
                : 'Follow the 3 steps below. The system builds the schedule. You check it and publish it.'}
            </p>
          </div>
          <MonthPicker
            value={state.month}
            onChange={(m) => dispatch({ type: 'SET_MONTH', month: m })}
          />
        </div>

        {showHelp && (
          <div className="mt-3 rounded-lg border border-[#A5A79B]/50 bg-[#F8F5F0] p-3 text-xs text-[#2A1A19]">
            This home checklist guides you from checking leaves and team setup, to building a draft schedule, to fixing any missing client cover before publishing.
          </div>
        )}

        <div className="mt-3 grid grid-cols-1 gap-2 border-t border-[#A5A79B]/30 pt-3 text-xs text-[#2A1A19]/80 md:grid-cols-3">
          <div>
            <span className="font-semibold text-[#590907]">What you are looking at: </span>
            Your 3-step checklist for {monthLabel}.
          </div>
          <div>
            <span className="font-semibold text-[#590907]">Is anything wrong? </span>
            {wrongLine}
          </div>
          <div>
            <span className="font-semibold text-[#590907]">What to do next: </span>
            {nextLine}
          </div>
        </div>
      </div>

      {/* Plain-word Status Banner */}
      <div
        role="status"
        className={`rounded-xl border px-5 py-4 text-sm font-semibold shadow-sm ${bannerTone}`}
      >
        {bannerMessage}
      </div>

      {/* 3 Big Step Cards with number, tick, and ONE button each */}
      <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
        {/* Step 1 */}
        <div className="flex flex-col justify-between rounded-xl border border-[#A5A79B]/60 bg-white p-5 shadow-sm">
          <div>
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2.5">
                <span
                  aria-label={step1Done ? 'Step 1 done' : 'Step 1 pending'}
                  className={`flex h-7 w-7 items-center justify-center rounded-full text-xs font-bold ${
                    step1Done
                      ? 'bg-emerald-600 text-white'
                      : 'bg-[#E8D2B5] text-[#590907]'
                  }`}
                >
                  {step1Done ? '✓' : '1'}
                </span>
                <span className="text-base font-bold text-[#2A1A19]">
                  Check the inputs
                </span>
              </div>
              {step1Done && (
                <span className="text-xs font-semibold text-emerald-700">Done</span>
              )}
            </div>
            <p className="mt-2 text-xs text-[#2A1A19]/80">
              {pendingLeaves > 0
                ? `${pendingLeaves} leave request${pendingLeaves === 1 ? ' is' : 's are'} waiting for your answer.`
                : 'No leave requests waiting.'}{' '}
              {setupCount > 0
                ? `${setupCount} team setup problem${setupCount === 1 ? '' : 's'} need someone assigned.`
                : 'Every needed client work type has someone assigned.'}
            </p>
          </div>
          <div className="mt-4">
            {setupCount > 0 && (state.role === 'OPS_MANAGER' || state.role === 'MANAGER') ? (
              <Link
                to="/setup?tab=Assignments"
                className="inline-flex w-full items-center justify-center rounded-lg bg-[#590907] px-4 py-2 text-sm font-semibold text-[#E8D2B5] hover:bg-[#590907]/90"
              >
                Fix setup
              </Link>
            ) : (
              <Link
                to="/leaves"
                className="inline-flex w-full items-center justify-center rounded-lg bg-[#590907] px-4 py-2 text-sm font-semibold text-[#E8D2B5] hover:bg-[#590907]/90"
              >
                Review leaves
              </Link>
            )}
          </div>
        </div>

        {/* Step 2 */}
        <div className="flex flex-col justify-between rounded-xl border border-[#A5A79B]/60 bg-white p-5 shadow-sm">
          <div>
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2.5">
                <span
                  aria-label={step2Done ? 'Step 2 done' : 'Step 2 pending'}
                  className={`flex h-7 w-7 items-center justify-center rounded-full text-xs font-bold ${
                    step2Done
                      ? 'bg-emerald-600 text-white'
                      : 'bg-[#E8D2B5] text-[#590907]'
                  }`}
                >
                  {step2Done ? '✓' : '2'}
                </span>
                <span className="text-base font-bold text-[#2A1A19]">
                  Build the schedule
                </span>
              </div>
              {step2Done && (
                <span className="text-xs font-semibold text-emerald-700">Done</span>
              )}
            </div>
            <p className="mt-2 text-xs text-[#2A1A19]/80">
              {activePlan
                ? `${monthLabel} ${activePlan.status === 'PUBLISHED' ? 'published' : 'draft'}, version ${activePlan.version} is ready to view.`
                : 'The system assigns daily shifts, weekly offs, and backups automatically.'}
            </p>
          </div>
          <div className="mt-4">
            {activePlan ? (
              <Link
                to="/roster"
                className="inline-flex w-full items-center justify-center rounded-lg border border-[#590907] bg-[#E8D2B5]/50 px-4 py-2 text-sm font-semibold text-[#590907] hover:bg-[#E8D2B5]"
              >
                Open schedule
              </Link>
            ) : (
              <button
                type="button"
                disabled={
                  (state.role !== 'OPS_MANAGER' && state.role !== 'MANAGER') ||
                  past ||
                  Boolean(jobId) ||
                  generateMut.isPending
                }
                title={
                  state.role === 'OPS_MANAGER' || state.role === 'MANAGER'
                    ? 'Build the monthly draft schedule'
                    : 'Only the Operations Manager can build a new schedule draft.'
                }
                onClick={handleQuickGenerate}
                className="inline-flex w-full items-center justify-center rounded-lg bg-[#590907] px-4 py-2 text-sm font-semibold text-[#E8D2B5] hover:bg-[#590907]/90 disabled:opacity-50"
              >
                {jobId ? 'Building draft...' : 'Build draft'}
              </button>
            )}
          </div>
        </div>

        {/* Step 3 */}
        <div className="flex flex-col justify-between rounded-xl border border-[#A5A79B]/60 bg-white p-5 shadow-sm">
          <div>
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2.5">
                <span
                  aria-label={step3Done ? 'Step 3 done' : 'Step 3 pending'}
                  className={`flex h-7 w-7 items-center justify-center rounded-full text-xs font-bold ${
                    step3Done
                      ? 'bg-emerald-600 text-white'
                      : 'bg-[#E8D2B5] text-[#590907]'
                  }`}
                >
                  {step3Done ? '✓' : '3'}
                </span>
                <span className="text-base font-bold text-[#2A1A19]">
                  Fix problems and publish
                </span>
              </div>
              {step3Done && (
                <span className="text-xs font-semibold text-emerald-700">Done</span>
              )}
            </div>
            <p className="mt-2 text-xs text-[#2A1A19]/80">
              {!activePlan
                ? 'Build a draft first to check for missing client coverage.'
                : activePlan.status === 'PUBLISHED'
                  ? 'This schedule is live and official.'
                  : problemCount === 0
                    ? 'Every gap is fixed or explained. Ready to publish.'
                    : `${problemCount} problem${problemCount === 1 ? '' : 's'} still block publishing.`}
            </p>
          </div>
          <div className="mt-4">
            <Link
              to="/issues"
              className="inline-flex w-full items-center justify-center rounded-lg bg-[#590907] px-4 py-2 text-sm font-semibold text-[#E8D2B5] hover:bg-[#590907]/90"
            >
              {`Fix problems (${problemCount})`}
            </Link>
          </div>
        </div>
      </div>

      {/* 4 Small Number Cards */}
      {dash && (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <div className="rounded-xl border border-[#A5A79B]/50 bg-white p-4 shadow-sm">
            <div className="text-lg font-bold text-[#2A1A19]">
              {`Team: ${dash.staff_count} people, ${dash.brand_count} clients`}
            </div>
            <div className="mt-1 text-xs text-[#2A1A19]/70">
              {`${dash.pod_count} teams working across ${dash.process_count} work types`}
            </div>
          </div>

          <div className="rounded-xl border border-[#A5A79B]/50 bg-white p-4 shadow-sm">
            <div className="text-lg font-bold text-[#590907]">
              {`Clients covered: ${dash.coverage_pct !== null ? `${dash.coverage_pct}%` : '—'}`}
            </div>
            <div className="mt-1 text-xs text-[#2A1A19]/75">
              {activePlan
                ? `Clients have someone working on ${dash.covered_shifts} of ${dash.required_shifts} needed days`
                : 'Build a draft to see how many client days are covered.'}
            </div>
          </div>

          <div className="rounded-xl border border-[#A5A79B]/50 bg-white p-4 shadow-sm">
            <div className="text-lg font-bold text-[#2A1A19]">
              {`Leave requests waiting: ${pendingLeaves}`}
            </div>
            <div className="mt-1 text-xs text-[#2A1A19]/70">
              {pendingLeaves > 0
                ? 'Waiting for approval — pending leaves do not change shifts yet.'
                : 'All leave requests have been answered.'}
            </div>
          </div>

          <div className="rounded-xl border border-[#A5A79B]/50 bg-white p-4 shadow-sm">
            <div className="text-lg font-bold text-[#590907]">
              {activePlan
                ? `Problems: ${problemCount} (${problemCount === 0 ? 'ready to publish' : 'block publishing'})`
                : 'Problems: —'}
            </div>
            <div className="mt-1 text-xs text-[#2A1A19]/70">
              {activePlan
                ? `${setupCount} setup · ${scheduleCount} schedule`
                : 'No draft built yet for this month.'}
            </div>
          </div>
        </div>
      )}

      {/* What Needs Your Attention (max 5 grouped problems) */}
      <div className="rounded-xl border border-[#A5A79B]/50 bg-white p-5 shadow-sm space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#A5A79B]/30 pb-3">
          <div>
            <h2 className="text-base font-bold text-[#590907]">
              What needs your attention
            </h2>
            <p className="text-xs text-[#2A1A19]/75">
              Here are the top problems stopping this schedule from being published, explained in plain words.
            </p>
          </div>
          <Link
            to="/issues"
            className="text-sm font-semibold text-[#590907] hover:underline"
          >
            See all problems
          </Link>
        </div>

        {isLoading ? (
          <div className="text-sm text-[#2A1A19]/70">Loading {monthLabel} summary...</div>
        ) : !activePlan ? (
          <div className="rounded-lg bg-[#F8F5F0] p-4 text-sm text-[#2A1A19]/80">
            {past
              ? `No schedule was saved for ${monthLabel}.`
              : `No draft exists for ${monthLabel} yet. Use Build draft above to create one.`}
          </div>
        ) : problemGroups.length === 0 ? (
          <div className="rounded-lg bg-emerald-50 border border-emerald-200 p-4 text-sm font-medium text-emerald-900">
            All clear! Every client has cover and no problems remain.
          </div>
        ) : (
          <div className="space-y-2.5">
            {problemGroups.map((grp) => (
              <div
                key={grp.group_id}
                className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-[#A5A79B]/40 bg-[#F8F5F0] px-4 py-3"
              >
                <div className="space-y-0.5 max-w-3xl">
                  <div className="flex flex-wrap items-center gap-2">
                    <span
                      className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${
                        grp.kind === 'SETUP'
                          ? 'bg-[#E8D2B5] text-[#590907]'
                          : 'bg-[#590907]/10 text-[#590907]'
                      }`}
                    >
                      {grp.kind === 'SETUP' ? 'Setup' : 'Schedule'}
                    </span>
                    <span className="text-sm font-bold text-[#2A1A19]">
                      {grp.title}
                    </span>
                  </div>
                  <p className="text-xs text-[#2A1A19]/80">{grp.explanation}</p>
                </div>
                <Link
                  to={`/issues?group=${encodeURIComponent(grp.group_id)}`}
                  className="shrink-0 rounded-md bg-[#590907] px-3.5 py-1.5 text-xs font-semibold text-[#E8D2B5] hover:bg-[#590907]/90"
                >
                  Fix
                </Link>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
