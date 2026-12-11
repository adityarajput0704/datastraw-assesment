import React from 'react';
import Badge from '../components/common/Badge.jsx';
import { useAuditLogs } from '../api/planHooks.js';
import { useRosterContext } from '../state/RosterContext.jsx';

export default function Audit() {
  const { state } = useRosterContext();
  const { data: logs = [], isLoading } = useAuditLogs();

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between rounded-xl border border-[#A5A79B]/50 bg-white p-4 shadow-sm">
        <div>
          <h1 className="text-xl font-bold text-[#590907]">Change History</h1>
          <p className="text-sm text-[#2A1A19]/75">
            Every setup update, leave approval, manual shift edit, and schedule publish is recorded here.
          </p>
        </div>
        {state.selectedPlanId && (
          <Badge color="blue">Active Plan #{state.selectedPlanId}</Badge>
        )}
      </div>

      {isLoading ? (
        <div className="rounded-lg border border-slate-200 bg-white p-6 text-sm text-slate-500">
          Loading audit history...
        </div>
      ) : (
        <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white shadow-sm">
          <table className="min-w-full divide-y divide-slate-200 text-xs">
            <thead className="bg-slate-50">
              <tr>
                <th className="px-4 py-2.5 text-left font-semibold uppercase text-slate-500">
                  Timestamp
                </th>
                <th className="px-4 py-2.5 text-left font-semibold uppercase text-slate-500">
                  Actor
                </th>
                <th className="px-4 py-2.5 text-left font-semibold uppercase text-slate-500">
                  Action
                </th>
                <th className="px-4 py-2.5 text-left font-semibold uppercase text-slate-500">
                  Plan
                </th>
                <th className="px-4 py-2.5 text-left font-semibold uppercase text-slate-500">
                  Details
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {logs.length === 0 ? (
                <tr>
                  <td colSpan={5} className="px-4 py-6 text-center text-slate-400">
                    No audit entries yet.
                  </td>
                </tr>
              ) : (
                logs.map((row) => (
                  <tr key={row.id} className="hover:bg-slate-50">
                    <td className="px-4 py-2 text-slate-500 whitespace-nowrap">
                      {new Date(row.ts).toLocaleString()}
                    </td>
                    <td className="px-4 py-2 font-medium text-slate-800">{row.actor}</td>
                    <td className="px-4 py-2">
                      <Badge color="gray">{row.action}</Badge>
                    </td>
                    <td className="px-4 py-2 text-slate-600">
                      {row.plan_id ? `#${row.plan_id}` : '—'}
                    </td>
                    <td className="px-4 py-2 font-mono text-[11px] text-slate-600 max-w-md truncate">
                      {JSON.stringify(row.payload)}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
