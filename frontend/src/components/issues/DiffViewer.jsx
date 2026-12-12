import React from 'react';
import PropTypes from 'prop-types';
import Badge from '../common/Badge.jsx';
import { formatPlainDate } from '../../utils/dateHelpers.js';

const PLAIN_STATUS = {
  WORK: 'Working',
  WEEKLY_OFF: 'Weekly off',
  LEAVE: 'Approved leave',
  COMP_OFF: 'Comp-off day',
  HOLIDAY_OFF: 'Public holiday',
  NON_OPERATING_OFF: 'Client closed',
};

export default function DiffViewer({ proposal, onApply, onDiscard, applying = false }) {
  if (!proposal) return null;

  const changes = proposal.changed_cells || [];
  const closed = proposal.issues_closed || [];
  const opened = proposal.issues_opened || [];

  return (
    <div className="space-y-4 text-xs">
      <div className="flex flex-wrap items-center gap-2">
        <Badge color="blue">{changes.length} shift change(s)</Badge>
        <Badge color="green">{closed.length} problem(s) fixed</Badge>
        <Badge color={opened.length > 0 ? 'red' : 'gray'}>
          {opened.length} new problem(s)
        </Badge>
      </div>

      {changes.length === 0 ? (
        <div className="rounded border border-[#A5A79B]/50 bg-[#F8F5F0] p-3 text-[#2A1A19]/80">
          No nearby shift swap improves coverage without breaking weekly rest rules or moving your locked edits.
        </div>
      ) : (
        <div className="max-h-56 overflow-y-auto rounded border border-[#A5A79B]/50">
          <table className="min-w-full text-xs">
            <thead className="bg-[#F8F5F0]">
              <tr>
                <th className="px-3 py-1.5 text-left font-semibold text-[#590907]">Person</th>
                <th className="px-3 py-1.5 text-left font-semibold text-[#590907]">Day</th>
                <th className="px-3 py-1.5 text-left font-semibold text-[#590907]">Before</th>
                <th className="px-3 py-1.5 text-left font-semibold text-[#590907]">After</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#A5A79B]/30">
              {changes.map((c, idx) => (
                <tr key={idx}>
                  <td className="px-3 py-1.5 font-medium text-[#2A1A19]">{c.employee_name}</td>
                  <td className="px-3 py-1.5 text-[#2A1A19]/80">{formatPlainDate(c.date)}</td>
                  <td className="px-3 py-1.5 text-rose-700">
                    {PLAIN_STATUS[c.old_status] || c.old_status}
                  </td>
                  <td className="px-3 py-1.5 font-semibold text-emerald-700">
                    {PLAIN_STATUS[c.new_status] || c.new_status}
                  </td>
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
          className="rounded border border-[#A5A79B] px-3 py-1.5 text-xs font-medium text-[#2A1A19]"
        >
          Cancel
        </button>
        <button
          type="button"
          disabled={applying || changes.length === 0}
          onClick={onApply}
          className="rounded bg-[#590907] px-4 py-1.5 text-xs font-semibold text-[#E8D2B5] hover:bg-[#590907]/90 disabled:opacity-50"
        >
          {applying ? 'Applying...' : 'Apply these changes'}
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
