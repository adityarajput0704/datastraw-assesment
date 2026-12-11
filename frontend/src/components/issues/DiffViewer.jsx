import React from 'react';
import PropTypes from 'prop-types';
import Badge from '../common/Badge.jsx';

export default function DiffViewer({ proposal, onApply, onDiscard, applying = false }) {
  if (!proposal) return null;

  const changes = proposal.changed_cells || [];
  const closed = proposal.issues_closed || [];
  const opened = proposal.issues_opened || [];

  return (
    <div className="space-y-4 text-xs">
      <div className="flex flex-wrap items-center gap-2">
        <Badge color="blue">{changes.length} cell(s) changed</Badge>
        <Badge color="green">{closed.length} issue(s) closed</Badge>
        <Badge color={opened.length > 0 ? 'red' : 'gray'}>
          {opened.length} issue(s) opened
        </Badge>
        <Badge color="purple">Fairness delta: {proposal.fairness_delta}</Badge>
      </div>

      {changes.length === 0 ? (
        <div className="rounded border border-slate-200 bg-slate-50 p-3 text-slate-600">
          No cell flips improve the current bounded region without violating locked cells or rest rules.
        </div>
      ) : (
        <div className="max-h-56 overflow-y-auto rounded border border-slate-200">
          <table className="min-w-full text-xs">
            <thead className="bg-slate-50">
              <tr>
                <th className="px-3 py-1.5 text-left font-semibold text-slate-600">Employee</th>
                <th className="px-3 py-1.5 text-left font-semibold text-slate-600">Date</th>
                <th className="px-3 py-1.5 text-left font-semibold text-slate-600">Before</th>
                <th className="px-3 py-1.5 text-left font-semibold text-slate-600">After</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {changes.map((c, idx) => (
                <tr key={idx}>
                  <td className="px-3 py-1.5 font-medium text-slate-800">{c.employee_name}</td>
                  <td className="px-3 py-1.5 text-slate-600">{c.date}</td>
                  <td className="px-3 py-1.5 text-rose-700">{c.old_status}</td>
                  <td className="px-3 py-1.5 font-semibold text-emerald-700">{c.new_status}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <div className="flex justify-end gap-2 pt-2">
        <button
          type="button"
          onClick={onDiscard}
          className="rounded border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-700"
        >
          Discard
        </button>
        <button
          type="button"
          disabled={applying}
          onClick={onApply}
          className="rounded bg-slate-900 px-4 py-1.5 text-xs font-medium text-white hover:bg-slate-800 disabled:opacity-50"
        >
          {applying ? 'Applying...' : 'Apply Repair'}
        </button>
      </div>
    </div>
  );
}

DiffViewer.propTypes = {
  proposal: PropTypes.object,
  onApply: PropTypes.func.isRequired,
  onDiscard: PropTypes.func.isRequired,
  applying: PropTypes.bool,
};
