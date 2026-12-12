import React, { useState } from 'react';
import { useAuditLogs, usePlans } from '../api/planHooks.js';
import { useRosterContext } from '../state/RosterContext.jsx';
import { formatMonthLabel, formatPlainDateTime } from '../utils/dateHelpers.js';

function actorLabel(actor) {
  if (!actor || actor === 'MANAGER' || actor === 'OPS_MANAGER') return 'Operations Manager';
  if (actor === 'POD_LEAD') return 'Team Lead';
  if (actor === 'SYSTEM') return 'System';
  if (actor === 'AGENT' || actor === 'TEAM_MEMBER') return 'Team Member';
  return actor;
}

function buildPlainSentence(row, plansById) {
  const who = actorLabel(row.actor);
  const p = row.payload || {};
  const planObj = row.plan_id ? plansById[row.plan_id] : null;
  const planDesc = planObj
    ? `${formatMonthLabel(planObj.month)} ${planObj.status === 'PUBLISHED' ? 'schedule' : 'draft'} (version ${planObj.version})`
    : p.month
      ? `${formatMonthLabel(p.month)} draft${p.version ? ` (version ${p.version})` : ''}`
      : 'the schedule';

  switch (row.action) {
    case 'plan.generate':
    case 'plan.create':
      return `${who} built ${planDesc}.`;
    case 'plan.publish':
      return `${who} published ${planDesc}.`;
    case 'plan.revise':
      return `${who} started a revised draft${p.version ? ` (version ${p.version})` : ''}.`;
    case 'plan.recheck':
    case 'plan.validate':
      return `${who} ran a fresh problem check on ${planDesc}.`;
    case 'entries.edit': {
      const cnt = Array.isArray(p.edits) ? p.edits.length : 1;
      return `${who} edited ${cnt} shift${cnt === 1 ? '' : 's'} on ${planDesc}.`;
    }
    case 'entries.lock':
      return `${who} ${p.locked ? 'locked' : 'unlocked'} ${p.count || 1} cell(s) on ${planDesc}.`;
    case 'issue.acknowledge':
    case 'issue.group_acknowledge':
      return `${who} left a problem as is${p.reason ? ` ("${p.reason}")` : ''}.`;
    case 'suggestion.apply':
      return `${who} applied a suggested fix${p.type ? ` (${p.type.toLowerCase().replaceAll('_', ' ')})` : ''}.`;
    case 'repair.apply':
      return `${who} applied auto-fixed shifts to nearby days.`;
    case 'leave.create':
      return `${who} added a leave request.`;
    case 'leave.update':
      return `${who} marked a leave request ${(p.status || 'updated').toLowerCase()}.`;
    default:
      return `${who} updated ${row.action.replace('.', ' ').replaceAll('_', ' ')}.`;
  }
}

export default function Audit() {
  const { state } = useRosterContext();
  const { data: logs = [], isLoading } = useAuditLogs();
  const { data: plans = [] } = usePlans(state.month);
  const [openDetails, setOpenDetails] = useState({});
  const [showHelp, setShowHelp] = useState(false);

  const plansById = Object.fromEntries(plans.map((p) => [p.id, p]));

  return (
    <div className="space-y-4">
      <div className="rounded-xl border border-[#A5A79B]/50 bg-white p-4 shadow-sm space-y-3">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <div className="flex items-center gap-2">
              <h1 className="text-xl font-bold text-[#590907]">History</h1>
              <button
                type="button"
                aria-label="Help for History page"
                onClick={() => setShowHelp((v) => !v)}
                className="flex h-6 w-6 items-center justify-center rounded-full border border-[#A5A79B] text-xs font-bold text-[#590907] hover:bg-[#E8D2B5]/50"
              >
                ?
              </button>
            </div>
            <p className="mt-1 text-sm text-[#2A1A19]/80">
              A clear log of who changed what and when — drafts built, leaves approved, manual shift edits, and publishes.
            </p>
          </div>
        </div>

        {showHelp && (
          <div className="rounded-lg border border-[#A5A79B]/50 bg-[#F8F5F0] p-3 text-xs text-[#2A1A19]">
            Click &ldquo;Show details&rdquo; on any item if you need to see the exact numbers or extra data behind that change.
          </div>
        )}

        <div className="grid grid-cols-1 gap-2 border-t border-[#A5A79B]/30 pt-2.5 text-xs text-[#2A1A19]/80 md:grid-cols-3">
          <div>
            <span className="font-semibold text-[#590907]">What you are looking at: </span>
            Recent actions taken across your rosters, leaves, and rules.
          </div>
          <div>
            <span className="font-semibold text-[#590907]">Is anything wrong? </span>
            Nothing requires fixing here — this is a read-only record.
          </div>
          <div>
            <span className="font-semibold text-[#590907]">What to do next: </span>
            Review any recent updates or click Show details for full record fields.
          </div>
        </div>
      </div>

      {isLoading ? (
        <div className="rounded-xl border border-[#A5A79B]/50 bg-white p-6 text-sm text-[#2A1A19]/75">
          Loading history...
        </div>
      ) : logs.length === 0 ? (
        <div className="rounded-xl border border-[#A5A79B]/50 bg-white p-8 text-center text-sm text-[#2A1A19]/75">
          No changes have been recorded yet.
        </div>
      ) : (
        <div className="divide-y divide-[#A5A79B]/30 rounded-xl border border-[#A5A79B]/50 bg-white shadow-sm">
          {logs.map((row) => {
            const expanded = Boolean(openDetails[row.id]);
            return (
              <div key={row.id} className="px-5 py-3.5 text-sm">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="space-y-0.5">
                    <div className="text-xs text-[#2A1A19]/65">
                      {formatPlainDateTime(row.ts)}
                    </div>
                    <div className="font-medium text-[#2A1A19]">
                      {buildPlainSentence(row, plansById)}
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() =>
                      setOpenDetails((prev) => ({ ...prev, [row.id]: !prev[row.id] }))
                    }
                    className="text-xs font-semibold text-[#590907] hover:underline"
                  >
                    {expanded ? 'Hide details' : 'Show details'}
                  </button>
                </div>

                {expanded && (
                  <pre className="mt-2 overflow-x-auto rounded border border-[#A5A79B]/40 bg-[#F8F5F0] p-2.5 text-[11px] text-[#2A1A19]/80">
                    {JSON.stringify(row.payload, null, 2)}
                  </pre>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
